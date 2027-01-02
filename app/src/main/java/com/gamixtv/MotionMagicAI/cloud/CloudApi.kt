package com.gamixtv.MotionMagicAI.cloud

import android.content.Context
import com.gamixtv.MotionMagicAI.BuildConfig
import com.gamixtv.MotionMagicAI.auth.AuthConfig
import com.gamixtv.MotionMagicAI.auth.AuthSession
import com.gamixtv.MotionMagicAI.auth.EncryptedAuthSessionStore
import com.gamixtv.MotionMagicAI.auth.MotionMagicApi
import com.gamixtv.MotionMagicAI.data.PlanTier
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.URL
import java.util.UUID
import javax.net.ssl.HttpsURLConnection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** Authenticated Django API only. Provider credentials never enter the Android application. */
class CloudApi(context: Context, private val config: AuthConfig = AuthConfig.fromBuildConfig(),
               private val onPlanLimit: (String, String) -> Unit = { _, _ -> }) {
    companion object { private val renewalLock = Mutex() }
    var deferredInputQuotes: Boolean = false; private set
    private val sessions = EncryptedAuthSessionStore(context, config)
    suspend fun session(): AuthSession = renewalLock.withLock {
        val saved = sessions.read() ?: throw CloudException(401, "Sign in to create with AI.")
        if (saved.expiresAtEpochSeconds > System.currentTimeMillis() / 1000 + 3600) return@withLock saved
        val renewed = MotionMagicApi(config).refresh(saved.refreshToken)
        if (renewed.user.id != saved.user.id) throw CloudException(401, "Account changed. Sign in again.")
        sessions.write(renewed)
        renewed
    }

    suspend fun catalog(): List<CloudRate> {
        val response = request("GET", "/capabilities")
        deferredInputQuotes = response.optBoolean("deferred_input_quotes")
        val rows = response.getJSONArray("cloud")
        return (0 until rows.length()).map { i ->
            val row = rows.getJSONObject(i); val settings = row.getJSONObject("config")
            val ratios = settings.optJSONArray("aspect_ratios")
            val durations = settings.optJSONArray("durations")
            val prices = row.optJSONObject("credit_prices")
            val creditPrices = mutableMapOf<Int, Long>()
            if (prices != null) {
                val keys = prices.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    key.toIntOrNull()?.let { creditPrices[it] = prices.getLong(key) }
                }
            }
            CloudRate(row.getString("id"), row.getString("title"), settings.optString("app_model_id"), row.getString("kind"),
                settings.optString("image_size", settings.optString("resolution")),
                (0 until (ratios?.length() ?: 0)).map { ratios!!.getString(it) },
                (0 until (durations?.length() ?: 0)).map { durations!!.getInt(it) },
                if(settings.optString("provider") == "fal" && settings.has("generated_audio")) settings.getBoolean("generated_audio") else null,
                settings.optString("image_aspect_ratio") == "source", row.optLong("minimum_charge_paise"), row.optInt("minimum_units", 1),
                creditPrices, if (row.optString("required_plan") == "free") PlanTier.FREE else PlanTier.PRO,
                settings.optInt("max_reference_images").coerceIn(0, 4), settings.optBoolean("duration_from_source"))
        }
    }

    suspend fun request(method: String, path: String, session: AuthSession? = null, body: JSONObject? = null, key: String? = null, version: Int = 1): JSONObject = withContext(Dispatchers.IO) {
        config.validationError()?.let { throw CloudException(0, it) }
        require(path.startsWith("/") && !path.contains(".."))
        require(version == 1 || version == 2)
        val connection = connection(config.normalizedBaseUrl + "/api/v$version" + path)
        withCancellableConnection(connection) {
        try {
            connection.requestMethod = method
            if (BuildConfig.VIDEO_STUDIO_HOME_PREVIEW) {
                connection.setRequestProperty("X-Motion-Flow", "studio-monthly-v1")
            }
            connection.setRequestProperty("Accept", "application/json")
            session?.let { connection.setRequestProperty("Authorization", "Bearer ${it.token}") }
            key?.let { connection.setRequestProperty("Idempotency-Key", it) }
            if(body != null) {
                val bytes = body.toString().toByteArray(Charsets.UTF_8)
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.setFixedLengthStreamingMode(bytes.size)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            if(status !in 200..299) {
                val problem = runCatching { connection.errorStream?.use { JSONObject(readBounded(it, 32 * 1024)) } }.getOrNull()
                val message = problem?.optString("message")
                if(status == 402 && problem?.optString("code") == "plan_limit" && session != null) {
                    val reason = message?.take(250).orEmpty().ifBlank { "Your plan limit has been reached." }
                    onPlanLimit(session.user.id, reason)
                    throw CloudException(status, reason)
                }
                throw CloudException(status, when(status) {
                    401 -> "Your session expired. Sign in from My Account and check your generation again."
                    402 -> "You do not have enough generation credits. No new generation was started."
                    429 -> message?.take(250)?.takeIf { it.isNotBlank() } ?: "Generation capacity is busy. Wait a moment and try again."
                    else -> message?.take(250)?.takeIf { it.isNotBlank() } ?: "The generation server is unavailable. Please retry."
                })
            }
            val limit = if (version == 2 && path == "/video-studio/quotes?preview=hd") 2 * 1024 * 1024 else 512 * 1024
            val result = connection.inputStream.use { JSONObject(readBounded(it, limit)) }
            if(!result.optBoolean("ok")) throw CloudException(0, "The server could not complete this request.")
            result
        } catch(e: IOException) {
            currentCoroutineContext().ensureActive()
            throw CloudException(0, "Connection interrupted. Open My Projects and tap Refresh projects to recover a submitted job.")
        }
        }
    }

    suspend fun uploadImage(file: File, session: AuthSession, kind: String, onProgress: suspend (Long, Long) -> Unit = { _, _ -> }): String =
        uploadMedia(file, session, kind, "image/png", onProgress)

    suspend fun uploadReferenceVideo(file: File, session: AuthSession, onProgress: suspend (Long, Long) -> Unit = { _, _ -> }): String =
        uploadMedia(file, session, "video", "video/mp4", onProgress)

    private suspend fun uploadMedia(file: File, session: AuthSession, kind: String, mime: String, onProgress: suspend (Long, Long) -> Unit): String {
        val limit = if(mime == "video/mp4") 200L * 1024 * 1024 else 10L * 1024 * 1024
        val size = file.length()
        require(size in 1..limit) { if(mime == "video/mp4") "Choose an MP4 video under 200 MB." else "Choose a photo smaller than 10 MB." }
        require(kind == "image" || kind == "video")
        val prepared = request("POST", "/assets", session, JSONObject().put("mime", mime).put("size", size).put("kind", kind))
        val id = prepared.getJSONObject("asset").getString("id")
        val upload = prepared.getJSONObject("upload")
        withContext(Dispatchers.IO) {
            val boundary = "MotionMagic" + UUID.randomUUID().toString().replace("-", "")
            val fields = upload.getJSONObject("fields")
            val prefix = buildString {
                fields.keys().forEach { name ->
                    require(!name.contains('"') && !name.contains('\r') && !name.contains('\n'))
                    append("--$boundary\r\nContent-Disposition: form-data; name=\"$name\"\r\n\r\n${fields.getString(name)}\r\n")
                }
                append("--$boundary\r\nContent-Disposition: form-data; name=\"file\"; filename=\"${if(mime == "video/mp4") "reference.mp4" else "source.png"}\"\r\nContent-Type: $mime\r\n\r\n")
            }.toByteArray(Charsets.UTF_8)
            val suffix = "\r\n--$boundary--\r\n".toByteArray()
            val connection = storageConnection(upload.getString("url"))
            withCancellableConnection(connection) {
            try {
                connection.requestMethod = "POST"; connection.doOutput = true
                connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
                connection.setFixedLengthStreamingMode(prefix.size + size + suffix.size)
                connection.outputStream.use { output ->
                    output.write(prefix)
                    file.inputStream().use { input ->
                        val buffer = ByteArray(64 * 1024); var sent = 0L; var reportedPercent = -1
                        while(true) {
                            currentCoroutineContext().ensureActive()
                            val count = input.read(buffer); if(count < 0) break
                            output.write(buffer, 0, count)
                            sent += count
                            val percent = (sent * 100 / size).toInt()
                            if(percent != reportedPercent) { reportedPercent = percent; onProgress(sent, size) }
                        }
                    }
                    output.write(suffix)
                }
                if(connection.responseCode !in 200..299) throw CloudException(0, "Media upload failed. Try again.")
            } catch(e: IOException) {
                currentCoroutineContext().ensureActive()
                throw CloudException(0, "Media upload was interrupted. Please retry.")
            }
            }
        }
        request("POST", "/assets/$id", session, JSONObject())
        return id
    }

    suspend fun download(assetId: String, session: AuthSession, destination: File, onProgress: suspend (Long, Long) -> Unit = { _, _ -> }): String {
        val result = request("GET", "/assets/$assetId", session)
        val asset = result.getJSONObject("asset")
        val mime = asset.getString("mime"); val size = asset.getLong("size")
        require(mime in listOf("video/mp4", "image/png", "image/jpeg", "image/webp") && size in 1..512L * 1024 * 1024) { "Unsupported generated media." }
        withContext(Dispatchers.IO) {
            require(destination.parentFile!!.usableSpace > size + 20 * 1024 * 1024) { "Free some storage before downloading your creation." }
            val connection = storageConnection(result.getString("url"))
            withCancellableConnection(connection) {
            try {
                if(connection.responseCode != 200) throw CloudException(0, "Download expired. Check your cloud generation to try again.")
                connection.inputStream.use { input -> destination.outputStream().use { output ->
                    val buffer = ByteArray(64 * 1024); var total = 0L; var reportedPercent = -1
                    while(true) {
                        currentCoroutineContext().ensureActive()
                        val count = input.read(buffer); if(count < 0) break
                        total += count; require(total <= size) { "Downloaded media exceeds its declared size." }
                        output.write(buffer, 0, count)
                        val percent = (total * 100 / size).toInt()
                        if(percent != reportedPercent) { reportedPercent = percent; onProgress(total, size) }
                    }
                    require(total == size) { "Download was incomplete. Check your cloud generation to retry." }
                } }
            } catch(e: IOException) {
                currentCoroutineContext().ensureActive()
                throw CloudException(0, "Download interrupted. Your creation is saved on the server; check it again to download.")
            }
            finally { connection.disconnect() }
            }
        }
        return mime
    }

    private fun connection(address: String): HttpsURLConnection {
        val url = URL(address)
        require(url.protocol == "https" && url.userInfo == null && url.port in listOf(-1, 443))
        return (url.openConnection() as HttpsURLConnection).apply {
            connectTimeout = 15_000; readTimeout = 60_000; instanceFollowRedirects = false; useCaches = false
        }
    }

    suspend fun thumbnail(assetId: String, accountId: String, hint: String?): ByteArray {
        val id = UUID.fromString(assetId).toString()
        suspend fun freshUrl(): String {
            val session = session()
            require(session.user.id == accountId) { "Account changed." }
            return request("GET", "/assets/$id/thumbnail", session).getString("url")
        }
        var address = hint ?: freshUrl()
        repeat(2) { attempt ->
            val bytes = withContext(Dispatchers.IO) {
                val socket = storageConnection(address).apply { readTimeout = 15_000; connectTimeout = 8_000 }
                withCancellableConnection(socket) {
                    try {
                        if(socket.responseCode == 403 && hint != null && attempt == 0) return@withCancellableConnection null
                        require(socket.responseCode == 200) { "Preview is unavailable." }
                        val result = ByteArrayOutputStream()
                        socket.inputStream.use { input ->
                            val buffer = ByteArray(8192)
                            while(true) {
                                currentCoroutineContext().ensureActive()
                                val count = input.read(buffer); if(count < 0) break
                                require(result.size() + count <= 256 * 1024) { "Preview exceeded its limit." }
                                result.write(buffer, 0, count)
                            }
                        }
                        result.toByteArray()
                    } finally { socket.disconnect() }
                }
            }
            if(bytes != null) return bytes
            address = freshUrl()
        }
        throw CloudException(0, "Preview is unavailable.")
    }
    private fun storageConnection(address: String): HttpsURLConnection {
        val host = URL(address).host.lowercase()
        require(host.endsWith(".amazonaws.com")) { "Unsupported media storage address." }
        return connection(address) // Never attach app or provider authorization to S3.
    }
    private suspend fun readBounded(input: java.io.InputStream, limit: Int): String {
        val bytes = ByteArrayOutputStream(); val buffer = ByteArray(8192)
        while(true) {
            currentCoroutineContext().ensureActive()
            val count = input.read(buffer); if(count < 0) break
            require(bytes.size() + count <= limit) { "Server response exceeded its limit." }
            bytes.write(buffer, 0, count)
        }
        return bytes.toString("UTF-8")
    }
}
