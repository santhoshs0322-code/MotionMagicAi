package com.gamixtv.MotionMagicAI.auth

import android.app.Activity
import com.gamixtv.MotionMagicAI.ui.tr
import android.content.Context
import android.content.ContextWrapper
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTag
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.gamixtv.MotionMagicAI.ui.StudioColors
import com.gamixtv.MotionMagicAI.ui.MagicGradient
import com.gamixtv.MotionMagicAI.ui.MagicLogo
import com.gamixtv.MotionMagicAI.ui.LanguageButton
import com.gamixtv.MotionMagicAI.ui.SplashScreen

/** Full-screen gate: no studio content is composed until server sign-in succeeds. */
@Composable
fun LoginGate(auth: AuthViewModel = viewModel(), onExit: () -> Unit = {}, content: @Composable (String) -> Unit) {
    val state by auth.state.collectAsState()
    androidx.compose.runtime.LaunchedEffect(state.status) {
        if (state.status == AuthStatus.GUEST || state.status == AuthStatus.OFFLINE) onExit()
    }
    val accountId = state.user?.id
    when {
        state.status == AuthStatus.SIGNED_IN && accountId != null -> content(accountId)
        state.status == AuthStatus.RESTORING -> SplashScreen("Checking your saved sign-in")
        state.status == AuthStatus.OFFLINE -> SplashScreen(state.message ?: "Could not verify your session", auth::retryRestore)
        else -> LoginScreen(state, auth::signIn, auth::retryRestore, auth::dismissMessage)
    }
}

@Composable
internal fun LoginScreen(state: AuthUiState, signIn: (Activity) -> Unit, retry: () -> Unit, dismiss: () -> Unit) {
    val context = LocalContext.current
    val colors = StudioColors
    val message = state.message?.takeIf { it.isNotBlank() }
    val notice = message ?: if(!state.configured && !state.busy) "Sign-in is being configured. Please try again shortly." else null
    val noticeColor = when {
        message == null -> colors.warning
        state.messageIsError -> colors.error
        else -> colors.primary
    }
    CinematicLoginContent(state, notice, noticeColor,
        signIn = { context.activity()?.let(signIn) }, dismiss = dismiss, retry = retry,
        support = { runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW,
            android.net.Uri.parse("https://gamixtv.in/contact.html"))) } })
}

@Composable
private fun MagicLoginBackdrop(modifier: Modifier = Modifier) {
    Canvas(modifier) {
        drawCircle(Brush.radialGradient(listOf(Color(0x452062FF), Color.Transparent)), radius = size.minDimension * .7f, center = androidx.compose.ui.geometry.Offset(size.width * .96f, size.height * .08f))
        drawCircle(Brush.radialGradient(listOf(Color(0x35E923DC), Color.Transparent)), radius = size.minDimension * .63f, center = androidx.compose.ui.geometry.Offset(size.width * .03f, size.height * .78f))
        val wave = Path().apply {
            moveTo(-20f, size.height * .82f)
            cubicTo(size.width * .28f, size.height * .68f, size.width * .55f, size.height * 1.02f, size.width + 20f, size.height * .77f)
        }
        drawPath(wave, MagicGradient, style = Stroke(width = 2.dp.toPx()))
    }
}

private fun Context.activity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.activity()
    else -> null
}
