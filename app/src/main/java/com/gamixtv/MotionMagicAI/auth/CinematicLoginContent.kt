package com.gamixtv.MotionMagicAI.auth

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.border
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CardGiftcard
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.produceState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.R
import org.json.JSONObject
import java.net.URL
import javax.net.ssl.HttpsURLConnection
import com.gamixtv.MotionMagicAI.ui.*

/** Local video and native controls; authentication remains owned by LoginScreen. */
@Composable
internal fun CinematicLoginContent(state: AuthUiState, notice: String?, noticeColor: Color,
    signIn: () -> Unit, dismiss: () -> Unit, retry: () -> Unit, support: () -> Unit, accountDeleted: Boolean = false) {
    val colors = StudioColors
    val context = androidx.compose.ui.platform.LocalContext.current
    val welcomeCredits by produceState<Int?>(initialValue = null, state.configured) {
        if(com.gamixtv.MotionMagicAI.ui.ClassicStudio || !state.configured) return@produceState
        value = withContext(Dispatchers.IO) {
            runCatching {
                val config = AuthConfig.fromBuildConfig()
                if(!config.isConfigured) return@runCatching null
                val connection = URL(config.normalizedBaseUrl + "/api/v1/experience").openConnection() as HttpsURLConnection
                try {
                    connection.connectTimeout = 3000
                    connection.readTimeout = 3000
                    connection.instanceFollowRedirects = false
                    connection.setRequestProperty("Accept", "application/json")
                    if(connection.responseCode != 200) return@runCatching null
                    val body = connection.inputStream.bufferedReader().use { it.readText() }
                    JSONObject(body).optInt("welcome_credits", -1).takeIf { it in 0..10000 }
                } finally { connection.disconnect() }
            }.getOrNull()
        }
    }
    BoxWithConstraints(Modifier.fillMaxSize().background(colors.background)
        .testTag("login-screen").windowInsetsPadding(WindowInsets.safeDrawing)) {
        val viewportHeight = maxHeight
        val heroHeight = (viewportHeight * .66f).coerceIn(280.dp, 560.dp)
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
            .heightIn(min = viewportHeight), horizontalAlignment = Alignment.CenterHorizontally) {
            Box(Modifier.fillMaxWidth().heightIn(min = heroHeight).clipToBounds().testTag("login-cinematic-hero")) {
                LoginIntro(Modifier.matchParentSize(), label = null, showControls = false,
                    active = !state.busy, cinematic = true)
                Box(Modifier.matchParentSize().background(Brush.verticalGradient(
                    0f to Color(0x8C080B19), .18f to Color.Transparent,
                    .48f to Color.Transparent, .77f to colors.background.copy(alpha = .75f),
                    1f to colors.background)))
                Column(Modifier.fillMaxWidth().heightIn(min = heroHeight)
                    .padding(horizontal = 24.dp), verticalArrangement = Arrangement.SpaceBetween) {
                    Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(Modifier.weight(1f).testTag("login-brand"),
                            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            MagicLogo(Modifier.size(30.dp))
                            Text("MotionMagic AI", color = Color.White, fontSize = 14.sp,
                                lineHeight = 18.sp, fontWeight = FontWeight.Bold)
                        }
                        LanguageButton(Modifier.testTag("login-language"))
                    }
                    Column(Modifier.widthIn(max = 440.dp).fillMaxWidth().align(Alignment.CenterHorizontally)
                        .padding(top = 190.dp, bottom = 4.dp),
                        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(buildAnnotatedString {
                            append(tr("Your ideas.")); append(" ")
                            withStyle(SpanStyle(brush = Brush.linearGradient(listOf(Color(0xFF86CBFF), colors.primary)),
                                fontWeight = FontWeight.Bold, fontStyle = FontStyle.Italic)) { append(tr("In motion.")) }
                        }, Modifier.fillMaxWidth().testTag("login-heading"), color = colors.text,
                            fontSize = 28.sp, lineHeight = 35.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                        Text(tr("Create images, videos and stories."), color = colors.muted,
                            fontSize = 14.sp, lineHeight = 21.sp, textAlign = TextAlign.Center)
                    }
                }
                // Cover fractional texture-view edges so there is no separator at the fade.
                Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(2.dp).background(colors.background))
            }
            val signInShape = RoundedCornerShape(24.dp)
            Column(Modifier.widthIn(max = 440.dp).fillMaxWidth().padding(horizontal = 16.dp, vertical = 16.dp)
                .background(studioPanelBrush(), signInShape).border(studioOutline(), signInShape)
                .padding(horizontal = 16.dp, vertical = 22.dp).testTag("login-card"),
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(18.dp)) {
                Surface(onClick = signIn, enabled = state.configured && !state.busy,
                    modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp).testTag("google-sign-in"),
                    shape = CircleShape, color = Color(0xFFFAF9FD),
                    border = BorderStroke(1.dp, Color(0xFFE4E0EB))) {
                    Row(Modifier.padding(horizontal = 20.dp, vertical = 16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterHorizontally),
                        verticalAlignment = Alignment.CenterVertically) {
                        if(state.busy) CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp,
                            color = Color(0xFF7134CC))
                        else Image(painterResource(R.drawable.ic_google_sign_in), null, Modifier.size(22.dp))
                        Text(tr(when {
                            state.status == AuthStatus.SIGNING_IN -> "Opening Google sign-in…"
                            state.busy -> "Signing you in…"
                            accountDeleted -> "Use a different Google account"
                            else -> "Continue with Google"
                        }), color = Color(0xFF171525), fontWeight = FontWeight.SemiBold,
                            fontSize = 14.sp, lineHeight = 20.sp, textAlign = TextAlign.Center,
                            modifier = Modifier.weight(1f, fill = false))
                    }
                }
                Surface(color = colors.selected.copy(alpha = .75f), shape = CircleShape,
                    modifier = Modifier.testTag("login-welcome-credits")) {
                    Row(Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(9.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.CardGiftcard, null, Modifier.size(20.dp), tint = colors.primary)
                        Text(if(com.gamixtv.MotionMagicAI.ui.ClassicStudio) "Start with the Free plan" else welcomeCredits?.let { tr("Welcome credits · {count}").replace("{count}", it.toString()) }
                            ?: tr("Welcome credits for new accounts"), color = colors.text,
                            fontSize = 11.sp, lineHeight = 17.sp, textAlign = TextAlign.Center)
                    }
                }
                if(notice != null) Surface(Modifier.fillMaxWidth().testTag("login-notice")
                    .semantics { liveRegion = LiveRegionMode.Polite }, shape = RoundedCornerShape(14.dp),
                    color = noticeColor.copy(alpha = .08f)) {
                    Column(Modifier.fillMaxWidth().padding(12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(notice, Modifier.fillMaxWidth().testTag("login-message"), color = noticeColor,
                            fontSize = 12.sp, lineHeight = 19.sp, textAlign = TextAlign.Center)
                        if(!state.message.isNullOrBlank()) TextButton(dismiss) { Text(tr("Dismiss"), color = noticeColor) }
                    }
                }
                if(accountDeleted) TextButton(support) { Text(tr("Contact support")) }
                if(!state.busy && state.status != AuthStatus.GUEST) TextButton(retry) { Text(tr("Try again")) }
                Text(buildAnnotatedString {
                    append(tr("By continuing, you agree to our")); append(" ")
                    val links = TextLinkStyles(SpanStyle(color = colors.primary, textDecoration = TextDecoration.Underline))
                    withLink(LinkAnnotation.Url("https://gamixtv.in/terms", links)) { append(tr("Terms")) }
                    append(" "); append(tr("and")); append(" ")
                    withLink(LinkAnnotation.Url("https://gamixtv.in/privacy", links)) { append(tr("Privacy Policy")) }
                    append(".")
                }, Modifier.fillMaxWidth().padding(top = 8.dp).testTag("login-footer"),
                    color = colors.muted, fontSize = 10.sp, lineHeight = 17.sp, textAlign = TextAlign.Center)
            }
        }
    }
}
