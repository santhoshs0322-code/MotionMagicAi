package com.gamixtv.MotionMagicAI.auth

import android.app.Activity
import android.app.Application
import androidx.credentials.ClearCredentialStateRequest
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.NoCredentialException
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

class AuthViewModel(application: Application) : AndroidViewModel(application) {
    private val config = AuthConfig.fromBuildConfig()
    private val backend = MotionMagicApi(config)
    private val store = EncryptedAuthSessionStore(application, config)
    private val credentials = CredentialManager.create(application)
    private val mutable = MutableStateFlow(AuthUiState(status = AuthStatus.RESTORING, busy = true, configured = config.isConfigured))
    val state = mutable.asStateFlow()
    private val restorer = AuthSessionRestorer(backend, store)
    private var session: AuthSession? = null
    private var operation: Job? = null
    init { retryRestore() }

    fun retryRestore() {
        if (operation?.isActive == true) return
        operation = viewModelScope.launch {
            mutable.value = mutable.value.copy(status = AuthStatus.RESTORING, busy = true, message = null)
            try {
                val saved = withContext(Dispatchers.IO) { store.read() }
                if (saved == null) { mutable.value = AuthUiState(configured = config.isConfigured); return@launch }
                val current = restorer.restore(saved)
                ensureActive()
                session = current
                mutable.value = AuthUiState(AuthStatus.SIGNED_IN, current.user, configured = true)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                val needsSignIn = e is AuthException && e.failure in setOf(AuthFailure.UNAUTHORIZED, AuthFailure.STORAGE)
                if (needsSignIn) {
                    withContext(Dispatchers.IO) { runCatching { store.clear() } }; session = null
                }
                mutable.value = AuthUiState(if (needsSignIn) AuthStatus.GUEST else AuthStatus.OFFLINE,
                    message = safeMessage(e), configured = config.isConfigured)
            }
        }
    }

    fun signIn(activity: Activity) {
        if (operation?.isActive == true || session != null) return
        operation = viewModelScope.launch {
            mutable.value = AuthUiState(AuthStatus.SIGNING_IN, busy = true, configured = config.isConfigured)
            var created: AuthSession? = null
            try {
                val clientId = backend.googleClientId()
                val request = GetCredentialRequest.Builder().addCredentialOption(GetSignInWithGoogleOption.Builder(clientId).build()).build()
                val result = credentials.getCredential(activity, request).credential
                if (result !is CustomCredential || result.type != GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL)
                    throw AuthException(AuthFailure.INVALID_RESPONSE, "Google returned an unexpected sign-in response.")
                val idToken = GoogleIdTokenCredential.createFrom(result.data).idToken
                mutable.value = mutable.value.copy(status = AuthStatus.VERIFYING)
                created = backend.signIn(idToken)
                ensureActive()
                withContext(Dispatchers.IO) { store.write(created) }
                ensureActive()
                session = created
                mutable.value = AuthUiState(AuthStatus.SIGNED_IN, created.user, configured = true)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) {
                created?.let {
                    runCatching { backend.revoke(it.refreshToken) }
                    runCatching { backend.logout(it.token) }
                }
                mutable.value = AuthUiState(message = safeMessage(e), configured = config.isConfigured,
                    recovery = (e as? AuthException)?.recovery, accountDeleted = (e as? AuthException)?.failure == AuthFailure.ACCOUNT_DELETED)
            }
        }
    }

    fun cancelAccountRecovery() {
        if(operation?.isActive == true) return
        mutable.value = AuthUiState(configured = config.isConfigured,
            message = "Your account remains marked for deletion.", messageIsError = false)
        viewModelScope.launch { runCatching { credentials.clearCredentialState(ClearCredentialStateRequest()) } }
    }

    fun restoreDeletedAccount() {
        val recovery = mutable.value.recovery ?: return
        if(operation?.isActive == true) return
        operation = viewModelScope.launch {
            mutable.value = mutable.value.copy(busy = true, message = null)
            var created: AuthSession? = null
            try {
                created = backend.restoreAccount(recovery.token)
                ensureActive()
                withContext(Dispatchers.IO) { store.write(created) }
                ensureActive()
                session = created
                mutable.value = AuthUiState(AuthStatus.SIGNED_IN, created.user, configured = true)
            } catch(e: CancellationException) { throw e }
            catch(e: Exception) {
                created?.let { runCatching { backend.revoke(it.refreshToken) }; runCatching { backend.logout(it.token) } }
                val failure = (e as? AuthException)?.failure
                mutable.value = AuthUiState(configured = config.isConfigured, message = safeMessage(e),
                    accountDeleted = failure == AuthFailure.ACCOUNT_DELETED,
                    recovery = recovery.takeIf { created == null && failure in setOf(AuthFailure.NETWORK, AuthFailure.SERVER, AuthFailure.RATE_LIMIT) })
            }
        }
    }

    fun deleteAccount() {
        val previous = session ?: return
        if(operation?.isActive == true) return
        operation = viewModelScope.launch {
            mutable.value = mutable.value.copy(busy = true, message = null)
            var deleted = false
            try {
                val current = restorer.restore(previous)
                session = current
                backend.deleteAccount(current.token)
                deleted = true
                session = null
                withContext(Dispatchers.IO) { store.clear() }
                runCatching { credentials.clearCredentialState(ClearCredentialStateRequest()) }
                mutable.value = AuthUiState(configured = config.isConfigured,
                    message = "Account marked for deletion. Sign in within 30 days and choose Restore to recover it.", messageIsError = false)
            } catch(e: CancellationException) { throw e }
            catch(e: Exception) {
                if(deleted || (e as? AuthException)?.failure == AuthFailure.UNAUTHORIZED) {
                    session = null
                    withContext(Dispatchers.IO) { runCatching { store.clear() } }
                    mutable.value = AuthUiState(configured = config.isConfigured,
                        message = if(deleted) "Your account is marked for deletion. Its saved sessions have been revoked."
                            else "Your session ended. Sign in again to check your account status.", messageIsError = !deleted)
                } else mutable.value = mutable.value.copy(busy = false, message = "Could not confirm deletion. Check your connection and try again.")
            }
        }
    }

    fun signOut() {
        operation?.cancel()
        val previous = session
        session = null
        mutable.value = AuthUiState(busy = true, configured = config.isConfigured)
        operation = viewModelScope.launch {
            var message = "Signed out. Projects remain on this device."
            var messageIsError = false
            try {
                withContext(Dispatchers.IO) { store.clear() }
                runCatching { credentials.clearCredentialState(ClearCredentialStateRequest()) }
                if (previous != null) try {
                    backend.revoke(previous.refreshToken)
                    if (previous.expiresAtEpochSeconds > System.currentTimeMillis() / 1000) backend.logout(previous.token)
                }
                catch (e: CancellationException) { throw e }
                catch (_: Exception) { message = "Signed out on this device. The server could not be reached to revoke the previous session." }
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { message = safeMessage(e); messageIsError = true }
            mutable.value = AuthUiState(message = message, configured = config.isConfigured, messageIsError = messageIsError)
        }
    }
    fun dismissMessage() { mutable.value = mutable.value.copy(message = null) }
    private fun safeMessage(e: Exception) = when (e) {
        is AuthException -> e.message ?: "Sign-in unavailable. Retry shortly."
        is GetCredentialCancellationException -> "Sign-in cancelled. Please sign in to continue."
        is NoCredentialException -> "Add a Google account to this device and try again."
        else -> "Google sign-in could not finish. Check your connection and the app's Google OAuth registration."
    }
}
