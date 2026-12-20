package com.gamixtv.MotionMagicAI.notifications

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.SystemClock
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.gamixtv.MotionMagicAI.BuildConfig
import java.io.ByteArrayOutputStream
import java.net.URL
import javax.net.ssl.HttpsURLConnection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class DailyInspirationArtworkWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        val data = inputData.keyValueMap.mapNotNull { (key, value) ->
            (value as? String)?.let { key to it }
        }.toMap()
        if(DailyInspiration.canUpdateArtwork(applicationContext, data["date"])) {
            val identifier = DailyInspirationRoute.validId(data["artwork_id"])
            val image = identifier?.let(::download)
            if(image != null) DailyInspiration.updateArtwork(applicationContext, data, image)
        }
        Result.success()
    }

    private fun download(identifier: String): Bitmap? = runCatching {
        val address = "${BuildConfig.AUTH_BASE_URL}/api/v1/daily-inspiration/artwork/$identifier"
        val connection = (URL(address).openConnection() as HttpsURLConnection).apply {
            instanceFollowRedirects = false
            connectTimeout = 4_000
            readTimeout = 5_000
        }
        try {
            val maximumBytes = 300 * 1024
            val deadline = SystemClock.elapsedRealtime() + 12_000L
            if(connection.responseCode != 200 || connection.contentType?.substringBefore(';') != "image/webp" ||
                connection.contentLength > maximumBytes) return null
            val bytes = connection.inputStream.use { input ->
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(8 * 1024)
                while(true) {
                    val count = input.read(buffer)
                    if(count < 0) break
                    if(output.size() + count > maximumBytes || SystemClock.elapsedRealtime() > deadline) return null
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            }
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
            if(bounds.outWidth !in 1..1200 || bounds.outHeight !in 1..900) return null
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
        } finally {
            connection.disconnect()
        }
    }.getOrNull()
}
