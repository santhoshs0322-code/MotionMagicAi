package com.gamixtv.MotionMagicAI.ui

import android.content.Context
import android.content.res.Configuration
import android.view.ContextThemeWrapper
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.auth.AuthConfig
import com.gamixtv.MotionMagicAI.data.UiLanguage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.URL
import java.util.Locale
import javax.net.ssl.HttpsURLConnection

internal val LocalLanguageChoice = staticCompositionLocalOf { UiLanguage.AUTOMATIC }
private val LocalLanguageChange = staticCompositionLocalOf<(UiLanguage) -> Unit> { {} }

@Composable
internal fun tr(source: String): String = UiStringKeys.values[source]?.let { stringResource(it) } ?: source

@Composable
internal fun LanguageScope(choice: UiLanguage, change: (UiLanguage) -> Unit, content: @Composable () -> Unit) {
    val base = LocalContext.current
    val configuration = LocalConfiguration.current
    val tags = configuration.locales.toLanguageTags()
    val device = tags.split(',').map { it.substringBefore('-') }.firstOrNull { it in listOf("en", "hi", "ta", "te") } ?: "en"
    val suggested by produceState("", choice, tags) {
        if(choice == UiLanguage.AUTOMATIC) value = withContext(Dispatchers.IO) { suggestedLanguage(base.applicationContext, tags) }
    }
    val code = if(choice == UiLanguage.AUTOMATIC) suggested.ifBlank { device } else choice.code
    val config = remember(configuration, code) { Configuration(configuration).apply { setLocale(Locale.forLanguageTag(code)) } }
    // A ContextWrapper retains the Activity chain needed by Google sign-in and Play Billing.
    val localized = remember(base, config) { ContextThemeWrapper(base, 0).apply { applyOverrideConfiguration(config) } }
    CompositionLocalProvider(LocalContext provides localized, LocalConfiguration provides config,
        LocalLanguageChoice provides choice, LocalLanguageChange provides change, content = content)
}

private fun suggestedLanguage(context: Context, tags: String): String {
    val store = context.getSharedPreferences("motion-ui-locale", Context.MODE_PRIVATE)
    val prefix = "suggested-$tags"
    if(System.currentTimeMillis()-store.getLong("$prefix-time", 0) < 6*60*60*1000L) return store.getString(prefix, "").orEmpty()
    return runCatching {
        val config = AuthConfig.fromBuildConfig()
        if(!config.isConfigured) return ""
        val connection = URL(config.normalizedBaseUrl+"/api/v1/experience").openConnection() as HttpsURLConnection
        try {
            connection.connectTimeout = 2000; connection.readTimeout = 2000; connection.instanceFollowRedirects = false
            connection.setRequestProperty("Accept-Language", tags)
            if(connection.responseCode != 200) return ""
            val bytes = ByteArray(16384)
            var used = 0
            connection.inputStream.use { input ->
                while(used < bytes.size) {
                    val count = input.read(bytes, used, bytes.size-used)
                    if(count < 0) break
                    used += count
                }
            }
            val code = JSONObject(String(bytes, 0, used, Charsets.UTF_8)).optString("language").takeIf { it in listOf("en", "hi", "ta", "te") }.orEmpty()
            store.edit().putString(prefix, code).putLong("$prefix-time", System.currentTimeMillis()).apply()
            code
        } finally { connection.disconnect() }
    }.getOrDefault("")
}

@Composable
internal fun LanguageButton(modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    TextButton(onClick = { open = true }, modifier = modifier.heightIn(min = 44.dp)) {
        Text(if(LocalLanguageChoice.current == UiLanguage.AUTOMATIC) tr("Language") else LocalLanguageChoice.current.label)
    }
    if(open) LanguageDialog { open = false }
}

@Composable
internal fun LanguageDialog(close: () -> Unit) {
    val selected = LocalLanguageChoice.current
    val change = LocalLanguageChange.current
    AlertDialog(onDismissRequest = close, title = { Text(tr("Language")) },
        text = { Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            UiLanguage.entries.forEach { choice ->
                TextButton(onClick = { change(choice); close() }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                    RadioButton(selected == choice, onClick = null)
                    Spacer(Modifier.width(10.dp))
                    Text(if(choice == UiLanguage.AUTOMATIC) tr("Automatic") else choice.label)
                }
            }
        } }, confirmButton = { TextButton(close) { Text(tr("Close")) } }, containerColor = StudioColors.surface)
}
