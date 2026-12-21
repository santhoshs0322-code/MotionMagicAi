package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Flag
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.MotionViewModel
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

internal data class ContentReportTarget(val field: String, val id: String) {
    companion object {
        fun fromProjectId(id: String): ContentReportTarget? = when {
            id.startsWith("cloud_") -> ContentReportTarget("job_id", id.removePrefix("cloud_"))
            id.startsWith("shared_") -> ContentReportTarget("shared_asset_id", id.removePrefix("shared_"))
            else -> null
        }
    }
}

private val reportReasons = listOf(
    "sexual" to "Sexual or exploitative content",
    "violence" to "Violence or dangerous content",
    "hate" to "Hate or harassment",
    "deceptive" to "Deceptive or impersonating content",
    "other" to "Other offensive content",
)

@Composable
internal fun ContentReportAction(onClick: () -> Unit) {
    TextButton(onClick = onClick) {
        Icon(Icons.Rounded.Flag, contentDescription = null, modifier = Modifier.size(18.dp))
        Spacer(Modifier.width(8.dp))
        Text("Report AI content")
    }
}

@Composable
internal fun ContentReportDialog(vm: MotionViewModel, target: ContentReportTarget, onDismiss: () -> Unit) {
    val account = vm.activeAccountId ?: return
    val scope = rememberCoroutineScope()
    var reason by remember(account, target) { mutableStateOf<String?>(null) }
    var details by remember(account, target) { mutableStateOf("") }
    var submitting by remember(account, target) { mutableStateOf(false) }
    var submitted by remember(account, target) { mutableStateOf(false) }
    var error by remember(account, target) { mutableStateOf<String?>(null) }

    AlertDialog(
        onDismissRequest = { if(!submitting) onDismiss() },
        icon = { Icon(Icons.Rounded.Flag, contentDescription = null) },
        title = { Text(if(submitted) "Report sent" else "Report AI content") },
        text = {
            if(submitted) Text("Thanks. The MotionMagic team will review this creation.")
            else Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
                Text("Choose why you’re reporting this creation.")
                Column(Modifier.selectableGroup()) {
                    reportReasons.forEach { (value, label) ->
                        Row(
                            Modifier.fillMaxWidth().heightIn(min = 48.dp).selectable(
                                selected = reason == value, enabled = !submitting, role = Role.RadioButton,
                                onClick = { reason = value },
                            ),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(selected = reason == value, onClick = null, enabled = !submitting)
                            Text(label, Modifier.padding(start = 10.dp))
                        }
                    }
                }
                OutlinedTextField(details, { details = it.take(1000) }, Modifier.fillMaxWidth(),
                    enabled = !submitting, label = { Text("Details (optional)") }, maxLines = 3)
                error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(top = 8.dp)) }
            }
        },
        confirmButton = {
            if(submitted) TextButton(onClick = onDismiss) { Text("Done") }
            else Button(enabled = reason != null && !submitting, onClick = {
                val selected = reason ?: return@Button
                submitting = true
                error = null
                scope.launch {
                    try {
                        vm.accountRequest(account, "POST", "/content-reports", JSONObject()
                            .put(target.field, target.id).put("reason", selected).put("details", details))
                        submitted = true
                    } catch(cancelled: CancellationException) {
                        throw cancelled
                    } catch(failure: Exception) {
                        error = failure.message ?: "Could not send the report. Try again."
                    } finally {
                        submitting = false
                    }
                }
            }) { Text(if(submitting) "Sending…" else "Send report") }
        },
        dismissButton = {
            if(!submitted) TextButton(onClick = onDismiss, enabled = !submitting) { Text("Cancel") }
        },
    )
}
