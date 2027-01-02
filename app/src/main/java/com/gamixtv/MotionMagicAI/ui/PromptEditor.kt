package com.gamixtv.MotionMagicAI.ui

import android.app.Activity
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.gamixtv.MotionMagicAI.data.CreationValidation

/** One draft and selection for both sizes. Expanding never copies or submits the prompt. */
@Composable
internal fun PromptEditor(value: String, onValueChange: (String) -> Unit, editorKey: String,
    placeholder: String, longStory: Boolean = false, title: String = "Your prompt",
    maxLength: Int = CreationValidation.MAX_PROMPT_LENGTH, onInspire: (() -> Unit)? = null,
    tag: String = "creation-prompt") {
    val colors = StudioColors
    var field by rememberSaveable(editorKey, stateSaver = TextFieldValue.Saver) { mutableStateOf(TextFieldValue(value)) }
    var expanded by rememberSaveable(editorKey) { mutableStateOf(false) }
    var voiceError by remember(editorKey) { mutableStateOf<String?>(null) }
    // Draft can also change through templates, account switching or voice input.
    val current = if(field.text == value) field else TextFieldValue(value,
        TextRange(field.selection.start.coerceAtMost(value.length), field.selection.end.coerceAtMost(value.length)))
    val change: (TextFieldValue) -> Unit = { next ->
        val text = next.text.take(maxLength)
        field = next.copy(text = text, selection = TextRange(next.selection.start.coerceAtMost(text.length), next.selection.end.coerceAtMost(text.length)))
        onValueChange(text)
    }
    val currentValue by rememberUpdatedState(value)
    val currentChange by rememberUpdatedState(onValueChange)
    val speech = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if(result.resultCode == Activity.RESULT_OK) result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let { words ->
            val text = (currentValue.trimEnd() + " " + words).trim().take(maxLength)
            field = TextFieldValue(text, TextRange(text.length)); currentChange(text)
        }
    }
    val speak = {
        try {
            voiceError = null
            speech.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM))
        } catch(_: Exception) { voiceError = "Voice input is unavailable on this device." }
    }
    val clear = { field = TextFieldValue(""); onValueChange("") }
    val actions: @Composable () -> Unit = {
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically) {
            if(onInspire != null) TextButton(onClick = onInspire) { Icon(Icons.Rounded.AutoAwesome, null, Modifier.size(17.dp)); Spacer(Modifier.width(5.dp)); Text(tr("Inspire")) }
            TextButton(onClick = speak) { Icon(Icons.Rounded.Mic, null, Modifier.size(17.dp)); Spacer(Modifier.width(5.dp)); Text(tr("Voice input")) }
            TextButton(onClick = clear) { Icon(Icons.Rounded.Close, null, Modifier.size(17.dp)); Spacer(Modifier.width(5.dp)); Text(tr("Clear")) }
        }
        voiceError?.let { Text(it, color = colors.error, fontSize = 12.sp) }
    }
    Surface(color = colors.surface, shape = PanelShape, border = BorderStroke(1.dp, colors.border)) {
        Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(title, Modifier.weight(1f), fontWeight = FontWeight.Bold)
                Text("${value.length}/$maxLength", fontSize = 11.sp, color = colors.muted)
                IconButton(onClick = { expanded = true }, modifier = Modifier.testTag("$tag-expand")) {
                    Icon(Icons.Rounded.OpenInFull, "Expand prompt", tint = colors.primary)
                }
            }
            if(!expanded) OutlinedTextField(current, change,
                modifier = Modifier.fillMaxWidth().testTag(tag), minLines = if(longStory) 8 else 6,
                maxLines = (LocalConfiguration.current.screenHeightDp / 70).coerceIn(if(longStory) 8 else 6, 12),
                placeholder = { Text(placeholder, color = colors.muted) }, shape = RoundedCornerShape(14.dp),
                textStyle = MaterialTheme.typography.bodyMedium,
                colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = colors.field, unfocusedContainerColor = colors.field))
            else Text("Editing in full screen", color = colors.muted, modifier = Modifier.padding(vertical = 16.dp))
            if(!expanded) actions()
        }
    }
    if(expanded) Dialog(onDismissRequest = { expanded = false }, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        val focus = remember { FocusRequester() }
        Surface(Modifier.fillMaxSize(), color = colors.background) {
            Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    StudioBackButton(onClick = { expanded = false }) { Icon(Icons.Rounded.ArrowBack, "Close prompt editor") }
                    Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
                    TextButton(onClick = { expanded = false }, modifier = Modifier.testTag("$tag-done")) { Text(tr("Done"), fontWeight = FontWeight.Bold) }
                }
                OutlinedTextField(current, change, modifier = Modifier.fillMaxWidth().weight(1f).focusRequester(focus).testTag("$tag-fullscreen"),
                    placeholder = { Text(placeholder) }, shape = PanelShape, textStyle = MaterialTheme.typography.bodyLarge,
                    colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = colors.field, unfocusedContainerColor = colors.field))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("Saved to this draft as you type", color = colors.muted, fontSize = 11.sp)
                    Text("${value.length}/$maxLength", color = colors.muted, fontSize = 11.sp)
                }
                actions()
            }
        }
        LaunchedEffect(Unit) { focus.requestFocus() }
    }
}
