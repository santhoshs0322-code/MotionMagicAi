package com.gamixtv.MotionMagicAI.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.cloud.CloudThumbnailSource
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
internal fun SendCreationDialog(vm: MotionViewModel, jobId: String, dismiss: () -> Unit) {
    val account = vm.activeAccountId ?: return
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var code by remember(account, jobId) { mutableStateOf("") }
    var status by remember(account, jobId) { mutableStateOf("") }
    var busy by remember(account, jobId) { mutableStateOf(false) }
    fun send(toAccount: Boolean) {
        busy = true
        status = ""
        scope.launch {
            try {
                val body = JSONObject().put("job_id", jobId)
                if(toAccount) body.put("recipient_code", code.trim())
                val result = vm.accountRequest(account, "POST", "/shares", body)
                if(toAccount) {
                    status = "Invitation sent to Shared with me."
                    code = ""
                } else {
                    val link = result.getString("link")
                    val intent = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, link)
                    context.startActivity(Intent.createChooser(intent, "Share creation link"))
                    dismiss()
                }
            } catch(e: CancellationException) {
                throw e
            } catch(e: Exception) {
                status = e.message ?: "Could not share this creation."
            } finally { busy = false }
        }
    }
    AlertDialog(
        onDismissRequest = { if(!busy) dismiss() },
        title = { Text("Share to MotionMagic") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Ask the recipient for the share code in My Projects → Shared with me, or send a link from your preferred app.")
                OutlinedTextField(code, { code = it.take(40) }, singleLine = true, enabled = !busy,
                    modifier = Modifier.fillMaxWidth(), label = { Text("Recipient share code") })
                OutlinedButton(onClick = { send(false) }, enabled = !busy, modifier = Modifier.fillMaxWidth()) {
                    Text("Share link")
                }
                if(busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                if(status.isNotBlank()) Text(status)
            }
        },
        confirmButton = { TextButton(onClick = { send(true) }, enabled = !busy && code.isNotBlank()) { Text("Send invitation") } },
        dismissButton = { TextButton(onClick = dismiss, enabled = !busy) { Text("Close") } },
    )
}

@Composable
internal fun SharedCreationsDialog(vm: MotionViewModel, dismiss: () -> Unit) {
    val account = vm.activeAccountId ?: return
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var rows by remember(account) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var nextCursor by remember(account) { mutableStateOf<String?>(null) }
    var personalCode by remember(account) { mutableStateOf("") }
    var pastedLink by remember(account) { mutableStateOf("") }
    var status by remember(account) { mutableStateOf("") }
    var busy by remember(account) { mutableStateOf(false) }
    var reportTarget by remember(account) { mutableStateOf<ContentReportTarget?>(null) }

    suspend fun refresh(cursor: String? = null) {
        val path = if(cursor == null) "/shares" else "/shares?cursor=${Uri.encode(cursor)}"
        val data = vm.accountRequest(account, "GET", path)
        val results = data.getJSONArray("results")
        val page = List(results.length()) { results.getJSONObject(it) }
        rows = if(cursor == null) page else (rows + page).distinctBy { it.getString("id") }
        nextCursor = data.optString("next").takeUnless { it.isBlank() || it == "null" }
            ?.let { Uri.parse(it).getQueryParameter("cursor") }
        personalCode = data.getString("share_code")
    }

    fun update(action: suspend () -> Unit) {
        if(busy) return
        busy = true
        status = ""
        scope.launch {
            try { action() }
            catch(e: CancellationException) { throw e }
            catch(e: Exception) { status = e.message ?: "Could not load shared creations." }
            finally { busy = false }
        }
    }

    suspend fun accept(code: String) {
        vm.accountRequest(account, "POST", "/shares/accept", JSONObject().put("code", code))
        pastedLink = ""
        refresh()
        status = "Creation saved to Shared with me."
    }

    LaunchedEffect(account) { update { refresh() } }

    AlertDialog(
        onDismissRequest = { if(!busy) dismiss() },
        title = { Text("Shared with me") },
        text = {
            LazyColumn(Modifier.heightIn(max = 480.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                item {
                    Text("Give your share code to someone so they can send you a creation.")
                    OutlinedButton(onClick = {
                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        clipboard.setPrimaryClip(ClipData.newPlainText("MotionMagic share code", personalCode))
                        status = "Share code copied."
                    }, enabled = personalCode.isNotBlank()) { Text("Copy my share code") }
                }
                item {
                    OutlinedTextField(pastedLink, { pastedLink = it.take(512) }, enabled = !busy, singleLine = true,
                        modifier = Modifier.fillMaxWidth(), label = { Text("Paste an invitation link") })
                    TextButton(onClick = { update {
                        val link = pastedLink.trim()
                        accept(link.substringAfter("#share=", link))
                    } }, enabled = !busy && pastedLink.isNotBlank()) { Text("Accept link") }
                    if(busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                    if(status.isNotBlank()) Text(status)
                }
                items(rows, key = { it.getString("id") }) { row ->
                    val identifier = row.getString("id")
                    val asset = row.optString("asset_id").takeUnless { it.isBlank() || it == "null" }
                    val video = row.getString("kind") == "video"
                    val kind = if(video) "Video" else "Image"
                    val sender = row.getString("sender")
                    HorizontalDivider()
                    Text("$kind from $sender", style = MaterialTheme.typography.titleSmall)
                    if(asset != null) {
                        ProjectThumbnail(null, video, modifier = Modifier.fillMaxWidth().height(105.dp),
                            remote = CloudThumbnailSource(asset, account, null, row.getString("thumbnail_state")))
                        TextButton(onClick = {
                            dismiss()
                            vm.downloadSharedCreation(asset, "Shared $kind")
                        }, enabled = !busy) { Text("Open creation") }
                        ContentReportAction { reportTarget = ContentReportTarget("shared_asset_id", asset) }
                    } else {
                        Row {
                            TextButton(onClick = { update { accept(identifier) } }, enabled = !busy) { Text("Accept") }
                            TextButton(onClick = { update {
                                vm.accountRequest(account, "DELETE", "/shares/$identifier")
                                refresh()
                            } }, enabled = !busy) { Text("Decline") }
                        }
                    }
                }
                if(rows.isEmpty() && !busy) item { Text("No shared creations yet.") }
                nextCursor?.let { cursor ->
                    item { TextButton(onClick = { update { refresh(cursor) } }, enabled = !busy) { Text("Load more") } }
                }
            }
        },
        confirmButton = { TextButton(onClick = dismiss, enabled = !busy) { Text("Close") } },
        dismissButton = { TextButton(onClick = { update { refresh() } }, enabled = !busy) { Text("Refresh") } },
    )
    reportTarget?.let { ContentReportDialog(vm, it) { reportTarget = null } }
}
