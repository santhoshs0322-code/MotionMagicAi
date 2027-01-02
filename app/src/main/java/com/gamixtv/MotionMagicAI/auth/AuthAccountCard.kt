package com.gamixtv.MotionMagicAI.auth

import com.gamixtv.MotionMagicAI.ui.tr
import com.gamixtv.MotionMagicAI.ui.Panel
import com.gamixtv.MotionMagicAI.ui.PanelShape
import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel

@Composable
fun AuthAccountCard(auth: AuthViewModel = viewModel()) {
    val state by auth.state.collectAsState()
    val context = LocalContext.current
    var confirmSignOut by remember { mutableStateOf(false) }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(state.user?.name ?: "Your MotionMagic account", style = MaterialTheme.typography.titleMedium)
            state.user?.email?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
            Text(when (state.status) {
                AuthStatus.RESTORING -> "Checking saved sign-in…"
                AuthStatus.SIGNING_IN -> "Connecting to Google…"
                AuthStatus.VERIFYING -> "Verifying your account…"
                AuthStatus.SIGNED_IN -> "Signed in with Google"
                AuthStatus.OFFLINE -> "Verification unavailable. Sign in again to use MotionMagic."
                AuthStatus.GUEST -> "Sign in with Google to use MotionMagic."
            })
            if (state.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (state.status == AuthStatus.GUEST) {
                OutlinedButton(onClick = { context.activity()?.let(auth::signIn) }, enabled = !state.busy,
                    modifier = Modifier.fillMaxWidth()) { Text("Sign in with Google") }
            } else if (!state.busy) {
                if (state.status == AuthStatus.OFFLINE)
                    OutlinedButton(onClick = auth::retryRestore) { Text("Retry verification") }
                TextButton(onClick = { confirmSignOut = true }) { Text(tr("Sign out")) }
            }
            Text(if(com.gamixtv.MotionMagicAI.ui.ClassicStudio) "Your Google account keeps your cloud creations and plan together. Device-only files stay on this device." else "Cloud creations and credits belong to your Google account. Device-only files stay on this device.",
                style = MaterialTheme.typography.bodySmall)
            state.message?.let { message ->
                Text(message, style = MaterialTheme.typography.bodyMedium)
                TextButton(onClick = auth::dismissMessage) { Text(tr("Dismiss")) }
            }
        }
    }
    if (confirmSignOut) AlertDialog(onDismissRequest = { confirmSignOut = false }, title = { Text("Sign out?") },
        text = { Text("Your local projects stay on this device. Your account's projects are hidden when you sign out.") },
        confirmButton = { TextButton(onClick = { confirmSignOut = false; auth.signOut() }) { Text(tr("Sign out")) } },
        dismissButton = { TextButton(onClick = { confirmSignOut = false }) { Text(tr("Cancel")) } })
}

@Composable
internal fun AccountDeletionSettings(auth: AuthViewModel = viewModel()) {
    val state by auth.state.collectAsState()
    var confirming by remember { mutableStateOf(false) }
    var attempted by remember { mutableStateOf(false) }
    var deletionText by remember { mutableStateOf("") }
    if(!state.isSignedIn) return

    Surface(Modifier.fillMaxWidth(), shape = PanelShape, color = Panel) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(tr("Account controls"), style = MaterialTheme.typography.titleMedium)
            TextButton(enabled = !state.busy, onClick = {
                deletionText = ""
                confirming = true
            }) { Text(tr("Delete account"), color = MaterialTheme.colorScheme.error) }
            if(attempted && state.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            if(attempted && !state.busy) state.message?.let { message ->
                Text(message, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            }
        }
    }
    if(confirming && !state.busy) DeleteAccountDialog(deletionText, { deletionText = it }, { confirming = false }, {
        confirming = false
        attempted = true
        auth.deleteAccount()
    })
}

@Composable
internal fun DeleteAccountDialog(value: String, change: (String) -> Unit, dismiss: () -> Unit, confirm: () -> Unit) {
    AlertDialog(onDismissRequest = dismiss, title = { Text("Delete your account?") },
        text = { Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("You will be signed out on all devices. Your account is marked for deletion and access is blocked immediately.")
            Text(if(com.gamixtv.MotionMagicAI.ui.ClassicStudio) "Sign in with the same Google account within 30 days and choose Restore to recover your account and projects. After 30 days, recovery needs support approval." else "Sign in with the same Google account within 30 days and choose Restore to recover your credits and projects. After 30 days, recovery needs support approval.")
            Text("Queued creations are cancelled. Work already sent to an AI provider may still finish. Files already downloaded to your device remain there.")
            OutlinedTextField(value, { change(it.take(6)) }, singleLine = true, label = { Text("Type DELETE to confirm") }, modifier = Modifier.fillMaxWidth())
        } },
        confirmButton = { TextButton(onClick = confirm, enabled = value == "DELETE") { Text(tr("Delete account")) } },
        dismissButton = { TextButton(onClick = dismiss) { Text("Keep account") } })
}

private fun Context.activity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.activity()
    else -> null
}
