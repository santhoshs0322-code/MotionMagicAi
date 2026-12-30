package com.gamixtv.MotionMagicAI.ui

import android.net.Uri
import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.cloud.CloudException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

internal suspend fun templateDraft(
    templates: List<JSONObject>, category: String, prompt: String,
    analyze: suspend () -> JSONObject,
): JSONObject = try {
    analyze()
} catch (failure: CloudException) {
    // Older deployments support the catalogue and quotes without the planning route.
    if (failure.status != 404) throw failure
    val presets = templates.filter { it.optString("category") == category }
    val first = presets.firstOrNull() ?: throw failure
    val inputs = JSONObject()
    for (preset in presets) {
        inputs.put(preset.getString("id"), JSONObject()
            .put("questions", preset.optJSONArray("questions") ?: JSONArray())
            .put("photo_label", "Add a photo"))
    }
    JSONObject().put("source", "catalogue").put("template_id", first.getString("id"))
        .put("script", prompt).put("inputs", inputs)
}

private data class StudioChoice(val id: String, val title: String, val detail: String, val art: Artwork)
private val studioChoices = listOf(
    StudioChoice("template", "AI Video", "Choose a category and describe your idea", Artwork.Cinematic),
    StudioChoice("genai", "GenAI Video", "Create original images or motion from a prompt", Artwork.Anime),
    StudioChoice("avatar", "Avatar Video", "Make a photo speak with lip sync", Artwork.Beach),
    StudioChoice("song", "AI Song + Video", "Create original music with an animated visualizer", Artwork.Love),
)

@Composable
internal fun VideoStudioList(onSelect: (String) -> Unit) {
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Create", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        for(choice in studioChoices) {
            Surface(
                Modifier.fillMaxWidth().clipForStudio().clickable { onSelect(choice.id) },
                shape = PanelShape, color = StudioColors.surface, border = BorderStroke(1.dp, StudioColors.border),
            ) {
                Row(Modifier.padding(10.dp).heightIn(min = 56.dp), verticalAlignment = Alignment.CenterVertically) {
                    Art(choice.art, Modifier.size(56.dp).clipForStudio())
                    Column(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(choice.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                        Text(choice.detail, style = MaterialTheme.typography.bodySmall, color = Muted)
                    }
                    Icon(Icons.Rounded.ChevronRight, null, tint = StudioColors.primary)
                }
            }
        }
    }
}

private fun Modifier.clipForStudio(): Modifier = clip(PanelShape)

private fun JSONArray?.objects(): List<JSONObject> =
    if(this == null) emptyList() else List(length()) { optJSONObject(it) }.filterNotNull()

private fun JSONArray?.integers(): List<Int> =
    if(this == null) emptyList() else List(length()) { optInt(it) }.filter { it > 0 }

@Composable
internal fun VideoStudioScreen(vm: MotionViewModel) {
    val account = vm.activeAccountId ?: return
    val plans = vm.studioPlans ?: return
    key(account, vm.studioMode, vm.studioSample) { VideoStudioFlow(vm, account, plans) }
}

@Composable
private fun VideoStudioFlow(vm: MotionViewModel, account: String, plans: JSONObject) {
    var mode by rememberSaveable { mutableStateOf(vm.studioMode) }
    if(mode.isBlank()) {
        LazyColumn(contentPadding = PaddingValues(vertical = 12.dp)) {
            item { VideoStudioList { mode = it } }
        }
        return
    }
    key(mode) { VideoStudioForm(vm, account, plans, mode, vm.studioSample) }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun VideoStudioForm(vm: MotionViewModel, account: String, plans: JSONObject, mode: String, sample: Boolean) {
    val scope = rememberCoroutineScope()
    val choice = studioChoices.first { it.id == mode }
    val generation = plans.optJSONObject("generation")
    val genai = generation?.optJSONObject("genai")
    var outputMode by rememberSaveable { mutableStateOf(if(genai?.has("motion") == true) "motion" else "image") }
    var category by rememberSaveable { mutableStateOf(if(sample) "birthday" else "") }
    var languageCode by rememberSaveable { mutableStateOf("") }
    val languages = plans.optJSONObject("languages")
    var analysisText by rememberSaveable { mutableStateOf<String?>(null) }
    val analysis = remember(analysisText) { analysisText?.let { JSONObject(it) } }
    var templateId by rememberSaveable { mutableStateOf(if(sample) "party-surprise" else "auto") }
    var prompt by rememberSaveable { mutableStateOf("") }
    var focus by rememberSaveable { mutableStateOf("") }
    var lyrics by rememberSaveable { mutableStateOf("") }
    var style by rememberSaveable { mutableStateOf("cartoon") }
    var duration by rememberSaveable { mutableIntStateOf(0) }
    var aspectRatio by rememberSaveable { mutableStateOf("9:16") }
    var subtitles by rememberSaveable { mutableStateOf(true) }
    var consent by rememberSaveable { mutableStateOf(false) }
    var trial by rememberSaveable { mutableStateOf(sample) }
    var photo by remember { mutableStateOf<Uri?>(null) }
    var uploadedPhoto by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf("") }
    var stage by remember { mutableStateOf("") }
    var templates by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var catalogueLoading by remember { mutableStateOf(mode == "template") }
    var savedEdits by rememberSaveable(analysisText) { mutableStateOf("") }
    var lastRequest by rememberSaveable { mutableStateOf("") }
    var reviewText by rememberSaveable { mutableStateOf<String?>(null) }
    val review = remember(reviewText) { reviewText?.let { JSONObject(it) } }
    var submission by rememberSaveable { mutableStateOf("") }
    var pixabay by remember { mutableStateOf(false) }
    val stockSelection = remember(templateId, analysisText) { mutableStateListOf<JSONObject>() }
    val answers = remember(templateId) { mutableStateMapOf<String, String>() }
    val template = templates.firstOrNull { it.optString("id") == templateId }
    val inputs = analysis?.optJSONObject("inputs")?.optJSONObject(templateId)
    val photoLabel = inputs?.optString("photo_label").orEmpty()
    val questions = inputs?.optJSONArray("questions").objects()
    var skip by remember(templateId, analysisText) { mutableStateOf(false) }
    fun clearDetails() {
        answers.clear()
        photo = null
        uploadedPhoto = null
    }
    val analyzing = mode == "template" && analysis == null
    var advanced by rememberSaveable(analysisText) { mutableStateOf(false) }
    val scroll = rememberScrollState()
    LaunchedEffect(analysisText) { scroll.scrollTo(0) }
    val trialKey = when(mode) {
        "template" -> "template_videos"
        "avatar" -> "avatar_videos"
        "genai" -> if(outputMode == "image") "images" else "motion_seconds"
        else -> ""
    }
    val trialOptions = plans.optJSONObject("trial_options")
    val freeAvailable = trialOptions?.optJSONArray(trialKey).integers().isNotEmpty()
    val useTrial = trial && freeAvailable
    val durations = if(useTrial) trialOptions?.optJSONArray("motion_seconds").integers()
                    else genai?.optJSONArray("motion").integers()
    val selectedDuration = duration.takeIf { it in durations } ?: durations.firstOrNull()
    val busy = stage.isNotBlank()
    val available = useTrial || if(mode == "genai") genai?.has(outputMode) == true
                    else generation?.optJSONObject("exports")?.optBoolean(mode) == true
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) {
        if(it != null) {
            photo = it
            uploadedPhoto = null
            consent = false
        }
    }
    LaunchedEffect(account, mode) {
        if(mode != "template") return@LaunchedEffect
        try {
            val catalogue = vm.studioRequest(account, "GET", "/templates")
            pixabay = catalogue.optBoolean("pixabay")
            templates = catalogue.optJSONArray("templates").objects()
        } catch(error: CancellationException) {
            throw error
        } catch (_: Exception) {
            error = "Could not load templates. Open AI Video again to retry."
        } finally {
            catalogueLoading = false
        }
    }
    Column(Modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp)) {
        Column(
            Modifier.weight(1f).verticalScroll(scroll).padding(vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Art(choice.art, Modifier.fillMaxWidth().height(118.dp).clipForStudio())
            Text(choice.title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            if(mode == "template") {
                Text(if(analyzing) "01   Idea     /     02   Script     /     03   Review"
                     else "02   Personalise your script", color = StudioColors.primary, fontWeight = FontWeight.Bold)
                if(analyzing) Text("Write in your language or choose the language for your script, subtitles and voiceover.", color = Muted)
            } else Text(choice.detail, color = Muted)
            if(analyzing) {
                if(catalogueLoading) LinearProgressIndicator(Modifier.fillMaxWidth())
                Text("Choose a category", fontWeight = FontWeight.Bold)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for(value in templates.map { it.getString("category") }.distinct()) {
                        FilterChip(category == value, {
                            if(category != value) {
                                clearDetails()
                                analysisText = null
                                category = value
                                error = ""
                            }
                        }, { Text(value.replaceFirstChar { it.uppercase() }) }, enabled = !busy)
                    }
                }
                if(category.isNotBlank()) {
                OutlinedTextField(prompt, {
                    if(it.length <= 330) {
                        prompt = it
                        analysisText = null
                        clearDetails()
                        error = ""
                    }
                }, label = { Text("Describe your idea") },
                    placeholder = { Text("Describe the occasion, names and mood") },
                    enabled = !busy, modifier = Modifier.fillMaxWidth(), minLines = 3, maxLines = 6, shape = PanelShape)
                if(languages != null) StudioLanguagePicker(languages, languageCode, !busy) { languageCode = it }
                Text("Leave blank for a sample. Your idea is sent to OpenAI for planning when configured.", color = Muted)
                }
            }
            if(mode == "template" && !analyzing) {
                TextButton(enabled = !busy, onClick = {
                    clearDetails()
                    analysisText = null
                    error = ""
                }) {
                    Text("Edit idea")
                }
                if(template != null) {
                    Text(listOf(template.optString("title"), analysis?.optString("language").orEmpty(), "6 scenes")
                        .filter { it.isNotBlank() }.joinToString(" · "), fontWeight = FontWeight.Bold, color = StudioColors.primary)
                    val name = answers["recipient"]?.trim().orEmpty().ifBlank { analysis?.optString("recipient").orEmpty().ifBlank {
                        when(templateId) {
                            "birthday-for-mom" -> "Mom"
                            "birthday-for-dad" -> "Dad"
                            else -> "Maya"
                        }
                    } }
                    val personalized = category == "birthday" && analysis?.optString("source") != "catalogue"
                    val draft = analysis?.optString("script").orEmpty().ifBlank { template.optString("default_prompt") }
                    Surface(color = StudioColors.selected, shape = PanelShape) {
                        Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(if(analysis?.optString("source") == "llm") "Your AI script" else "Sample script", fontWeight = FontWeight.Bold)
                            if(savedEdits.isNotEmpty()) {
                                Text(JSONArray(savedEdits).objects().joinToString("\n") { it.optString("narration") })
                                TextButton(enabled = !busy, onClick = { savedEdits = "" }) { Text("Restore original script") }
                            } else Text(if(personalized) draft.replace("[name]", name) else draft)
                            Text("Edit each title and voiceover in Review.", color = Muted, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                    if(savedEdits.isNotEmpty()) Text("Scene edits override optional text. Restore the original script to change those answers.", color = Muted)
                    if(questions.isNotEmpty() || photoLabel.isNotBlank()) {
                        TextButton(enabled = !busy, onClick = {
                            if(!skip) clearDetails()
                            skip = !skip
                        }) { Text(if(skip) "Personalise this video" else "Skip optional details") }
                    }
                    if(!skip && savedEdits.isEmpty() && questions.isNotEmpty()) {
                        Text("Optional on-screen details", color = Muted)
                        for(question in questions) {
                            val id = question.optString("id")
                            OutlinedTextField(answers[id].orEmpty(), { if(it.length <= 48) answers[id] = it },
                                label = { Text(question.optString("label")) }, enabled = !busy,
                                modifier = Modifier.fillMaxWidth())
                        }
                    }
                }
            }
            if(mode == "genai") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(outputMode == "image", { outputMode = "image" }, { Text("AI image") }, enabled = !busy)
                    FilterChip(outputMode == "motion", { outputMode = "motion" }, { Text("Motion video") }, enabled = !busy)
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for((id, label) in listOf("cartoon" to "Cartoon", "realistic" to "Realistic", "vector" to "2D Vector")) {
                        FilterChip(style == id, { style = id }, { Text(label) }, enabled = !busy)
                    }
                }
                if(outputMode == "motion") FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for(seconds in durations) FilterChip(selectedDuration == seconds, { duration = seconds }, { Text("$seconds s") }, enabled = !busy)
                }
            }
            if((mode == "template" && !skip && photoLabel.isNotBlank()) || mode == "avatar") {
                if(mode == "avatar") Text("Example · A portrait speaks your script in a 5-second clip.", color = Muted)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    OutlinedButton(enabled = !busy, onClick = {
                        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    }) { Text(if(photo == null) if(mode == "avatar") "Upload a portrait" else "$photoLabel (optional)" else "Replace photo") }
                    if(photo != null) TextButton(enabled = !busy, onClick = { photo = null; uploadedPhoto = null; consent = false }) {
                        Text("Remove")
                    }
                }
            }
            if(mode == "avatar" && languages != null) {
                StudioLanguagePicker(languages, languageCode, !busy) { languageCode = it }
                Text("Enter the exact words in the selected language.", color = Muted)
            }
            if(mode != "template") {
                val maximum = when(mode) { "avatar" -> 100; "song" -> 300; else -> 500 }
                OutlinedTextField(
                    prompt, { if(it.length <= maximum) prompt = it }, enabled = !busy,
                    label = { Text(when(mode) { "avatar" -> "What should they say?"; "song" -> "Genre and mood"; else -> "Describe what you want to create" }) },
                    modifier = Modifier.fillMaxWidth(), minLines = 3, maxLines = 6, shape = PanelShape,
                )
            }
            var showQuestions by rememberSaveable { mutableStateOf(false) }
            if(mode == "genai") {
                TextButton(enabled = !busy, onClick = { showQuestions = !showQuestions }) {
                    Text(if(showQuestions) "Hide optional details" else "Add optional details")
                }
            }
            if(showQuestions && mode == "genai") OutlinedTextField(focus, { if(it.length <= 120) focus = it },
                label = { Text("What should viewers notice first?") }, enabled = !busy, modifier = Modifier.fillMaxWidth())
            if(mode == "song") {
                Text("15 seconds · Original song and animated waveform", color = Muted)
                OutlinedTextField(lyrics, { if(it.length <= 600) lyrics = it }, enabled = !busy,
                    label = { Text("Original lyrics (optional)") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
            }
            if(mode == "template" && !analyzing) {
                TextButton(enabled = !busy, onClick = { advanced = !advanced }) {
                    Text(if(advanced) "Hide video options" else "Video options · $aspectRatio")
                }
                if(advanced) {
                if(pixabay) key(templateId, analysisText) {
                    StockPicker(templateId, stockSelection, busy) { query ->
                        vm.studioRequest(account, "POST", "/stock/search", JSONObject().put("query", query))
                            .optJSONArray("results").objects()
                    }
                }
                Text("Video format", fontWeight = FontWeight.Bold)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(listOf("Portrait 9:16", "Landscape 16:9", "Square 1:1")) { label ->
                        val ratio = label.substringAfter(" ")
                        FilterChip(aspectRatio == ratio, { aspectRatio = ratio }, { Text(label) }, enabled = !busy)
                    }
                }
                StudioOption("Show subtitles", subtitles, !busy) { subtitles = it }
                }
            }
            if(mode == "avatar") StudioOption("I have permission to animate this portrait", consent, !busy) { consent = it }
            if(freeAvailable && !analyzing) StudioOption("Use free allowance", trial, !busy) { trial = it }
            if(!available) Text("This creation service is unavailable. Check again after it is enabled.", color = Muted)
            if(error.isNotBlank()) Text(error, color = MaterialTheme.colorScheme.error)
        }
        if(busy && review == null) {
            Surface(color = StudioColors.selected, shape = PanelShape) {
                Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    CircularProgressIndicator(Modifier.size(24.dp), color = StudioColors.primary, strokeWidth = 3.dp)
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(stage, fontWeight = FontWeight.Bold)
                        LinearProgressIndicator(Modifier.fillMaxWidth())
                    }
                }
            }
        }
        Button(
            enabled = (available || analyzing) && !busy && when(mode) {
                "template" -> category.isNotBlank() && templates.isNotEmpty() && (analyzing || template != null)
                "avatar" -> photo != null && consent && prompt.isNotBlank()
                "genai" -> prompt.isNotBlank() && (outputMode == "image" || selectedDuration != null)
                else -> prompt.isNotBlank()
            },
            onClick = {
                stage = if(analyzing) "Planning your scenes and writing the script" else if(photo != null && uploadedPhoto == null) "Saving your reference photo" else "Getting the credit cost"
                error = ""
                scope.launch {
                    try {
                        val plan = analysis
                        if(analyzing) {
                            val result = templateDraft(templates, category, prompt) {
                                vm.studioRequest(account, "POST", "/templates/analyze", JSONObject().put("category", category).put("prompt", prompt)
                                    .apply { if(languageCode.isNotBlank()) put("language_code", languageCode) })
                            }
                            templateId = result.getString("template_id")
                            category = templates.first { it.optString("id") == templateId }.getString("category")
                            analysisText = result.toString()
                            return@launch
                        }
                        val draft = plan?.optString("script").orEmpty().ifBlank { prompt }
                        val data = JSONObject().put("kind", mode).put("prompt", draft).put("trial", useTrial)
                        val selectedLanguage = plan?.optString("language_code").orEmpty().ifBlank { languageCode }
                        if(selectedLanguage.isNotBlank()) data.put("language_code", selectedLanguage)
                        photo?.let { selected ->
                            val asset = uploadedPhoto ?: vm.uploadStudioPhoto(account, selected).also { uploadedPhoto = it }
                            data.put("photo_id", asset)
                        }
                        when(mode) {
                            "template" -> data.put("template_id", templateId).put("category", category)
                                .apply { plan?.optJSONArray("titles")?.let { put("titles", it) } }
                                .put("answers", JSONObject(answers.toMap()).apply {
                                    val name = plan?.optString("recipient").orEmpty()
                                    if(category == "birthday" && name.isNotBlank()) put("recipient", name)
                                })
                                .put("aspect_ratio", aspectRatio).put("subtitles", subtitles).put("sample", sample && photo == null)
                            "genai" -> data.put("mode", outputMode).put("style", style).put("duration_seconds", selectedDuration).put("focus", focus)
                            "avatar" -> data.put("consent", consent)
                            "song" -> data.put("lyrics", lyrics)
                        }
                        stage = "Getting the credit cost"
                        if(mode == "template" && stockSelection.isNotEmpty()) {
                            data.put("stock_tokens", JSONArray(stockSelection.map { it.getString("token") }))
                        }
                        if(mode == "template" && savedEdits.isNotBlank()) data.put("scene_edits", JSONArray(savedEdits))
                        val quote = vm.studioRequest(account, "POST", "/quotes", data)
                        submission = UUID.randomUUID().toString()
                        lastRequest = data.toString()
                        reviewText = quote.toString()
                    } catch(error: CancellationException) {
                        throw error
                    } catch(failure: Exception) {
                        error = failure.message ?: "Could not prepare this creation."
                    } finally {
                        stage = ""
                    }
                }
            },
            modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp).heightIn(min = 48.dp),
        ) { Text(if(busy) "Please wait…" else if(analyzing) when {
            category.isBlank() -> "Choose a category"
            prompt.isBlank() -> "Use a sample"
            else -> "Write my script"
        } else "Review creation") }
    }
    review?.let { quote ->
        val scenes = quote.optJSONArray("scenes").objects()
        var editing by rememberSaveable(submission) { mutableStateOf(false) }
        var edits by rememberSaveable(submission) { mutableStateOf(
            JSONArray(scenes.map { JSONObject().put("title", it.optString("title")).put("narration", it.optString("narration")) }).toString()
        ) }
        val rows = remember(edits) { JSONArray(edits).objects() }
        val count = rows.joinToString(" ") { it.optString("narration").trim() }.length
        val valid = count <= 330 && rows.all { it.optString("title").isNotBlank() && it.optString("narration").isNotBlank() }
        val reviewScroll = rememberScrollState()
        LaunchedEffect(editing, submission) { reviewScroll.scrollTo(0) }
        AlertDialog(
            onDismissRequest = { if(!busy) reviewText = null }, title = {
                Column {
                    Text(when {
                        busy -> stage
                        editing -> "Edit scenes"
                        scenes.isNotEmpty() -> "03   Review video"
                        else -> "Review creation"
                    })
                    if(busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            },
            text = {
                Column(Modifier.heightIn(max = 460.dp).verticalScroll(reviewScroll), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    val cost = quote.optLong("credits")
                    Surface(color = StudioColors.selected, shape = PanelShape) {
                        Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            quote.optString("selection").takeIf { it.isNotBlank() }?.let { Text(it, color = StudioColors.primary) }
                            languages?.optString(quote.optString("language_code"))?.takeIf { it.isNotBlank() }?.let {
                                Text("Voiceover · $it", color = StudioColors.primary)
                            }
                            Text(quote.optString("model"), fontWeight = FontWeight.Bold)
                            quote.optString("aspect_ratio").takeIf { it.isNotBlank() }?.let { Text(it, color = Muted) }
                            quote.optInt("duration_seconds").takeIf { it > 0 }?.let {
                                Text(if(mode == "template") "About $it seconds · Timed to the voiceover" else "$it seconds", color = Muted)
                            }
                            Text(if(cost == 0L) "Uses your free allowance" else "$cost credits", color = StudioColors.primary)
                        }
                    }
                    if(scenes.isNotEmpty()) {
                        if(!editing) {
                            TextButton(enabled = !busy, onClick = { editing = true; error = "" }) {
                                Text("Edit titles & voiceover")
                            }
                            scenes.forEachIndexed { index, scene -> StudioSceneCard(index, scene) }
                        } else {
                            Text("Voiceover · $count / 330 characters", color = if(valid) Muted else MaterialTheme.colorScheme.error)
                            rows.forEachIndexed { index, scene ->
                                Text("Scene ${index + 1}", color = sceneAccents[index % sceneAccents.size])
                                for(field in listOf("title", "narration")) {
                                    OutlinedTextField(scene.optString(field), { value ->
                                        if(value.length <= (if(field == "title") 96 else 330)) {
                                            val next = JSONArray(edits)
                                            next.getJSONObject(index).put(field, value)
                                            edits = next.toString()
                                        }
                                    }, enabled = !busy, modifier = Modifier.fillMaxWidth(),
                                        label = { Text(if(field == "title") "On-screen title" else "Voiceover") },
                                        minLines = if(field == "title") 1 else 2, shape = PanelShape)
                                }
                            }
                        }
                    }
                    if(error.isNotBlank()) Text(error, color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = { TextButton(enabled = !busy, onClick = {
                if(editing) editing = false else reviewText = null
                error = ""
            }) { Text(if(editing) "Cancel" else "Back") } },
            confirmButton = {
                Button(enabled = !busy && (!editing || valid), onClick = {
                    if(editing) {
                        stage = "Updating your storyboard"
                        error = ""
                        scope.launch {
                            try {
                                val data = JSONObject(lastRequest).put("scene_edits", JSONArray(edits))
                                val updated = vm.studioRequest(account, "POST", "/quotes", data)
                                savedEdits = edits
                                lastRequest = data.toString()
                                submission = UUID.randomUUID().toString()
                                reviewText = updated.toString()
                                editing = false
                            } catch(cancelled: CancellationException) {
                                throw cancelled
                            } catch(failure: Exception) {
                                error = failure.message ?: "Could not update the storyboard."
                                reviewScroll.scrollTo(reviewScroll.maxValue)
                            } finally { stage = "" }
                        }
                        return@Button
                    }
                    stage = "Queueing your creation"
                    error = ""
                    scope.launch {
                        try {
                            vm.submitStudioJob(account, quote.getString("id"), submission)
                            reviewText = null
                        } catch(error: CancellationException) {
                            throw error
                        } catch(failure: Exception) {
                            error = failure.message ?: "Could not start this creation. Try again."
                        } finally {
                            stage = ""
                        }
                    }
                }) { Text(if(editing) "Review edits" else "Create") }
            },
        )
    }
}

@Composable
private fun StudioLanguagePicker(languages: JSONObject, code: String, enabled: Boolean, onChoose: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    var search by remember { mutableStateOf("") }
    val codes = remember(languages) { languages.keys().asSequence().toList().sortedBy { languages.optString(it) } }
    OutlinedButton(enabled = enabled, onClick = { search = ""; open = true }, modifier = Modifier.fillMaxWidth()) {
        Text("Language · " + languages.optString(code, "Auto-detect"))
    }
    if(open) AlertDialog(
        onDismissRequest = { open = false },
        title = { Text("Video language") },
        text = {
            Column {
                OutlinedTextField(search, { search = it }, label = { Text("Search languages") }, singleLine = true)
                LazyColumn(Modifier.fillMaxWidth().heightIn(max = 330.dp)) {
                    items(listOf("") + codes.filter {
                        it.contains(search.trim(), true) || languages.optString(it).contains(search.trim(), true)
                    }) { id ->
                        TextButton(onClick = { onChoose(id); open = false }, modifier = Modifier.fillMaxWidth()) {
                            Text(languages.optString(id, "Auto-detect"), modifier = Modifier.weight(1f))
                            if(code == id) Text("✓")
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { open = false }) { Text("Close") } }
    )
}

private val sceneAccents = listOf(Color(0xFFFFAA62), Color(0xFFEF8FCC), Color(0xFF52D9D8), Color(0xFFAC91FF), Color(0xFFFFCD70))

@Composable
private fun StudioSceneCard(index: Int, scene: JSONObject) {
    val accent = sceneAccents[index % sceneAccents.size]
    Surface(color = StudioColors.surface, border = BorderStroke(1.dp, accent.copy(alpha = .65f)), shape = PanelShape) {
        Column(Modifier.fillMaxWidth().padding(10.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text("Scene ${index + 1} · ${scene.optInt("duration_seconds")} s", color = Muted,
                style = MaterialTheme.typography.labelMedium)
            Text(scene.optString("title"), fontWeight = FontWeight.Bold)
            scene.optString("narration").takeIf { it.isNotBlank() }?.let {
                Text(it, color = Muted, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun StudioOption(label: String, checked: Boolean, enabled: Boolean, change: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked, change, enabled = enabled)
    }
}

@Composable
private fun StockPicker(
    template: String,
    picks: MutableList<JSONObject>,
    busy: Boolean,
    search: suspend (String) -> List<JSONObject>,
) {
    var expanded by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf(template.replace('-', ' ')) }
    var results by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var note by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val links = LocalUriHandler.current
    OutlinedButton(enabled = !busy, onClick = { expanded = !expanded }) {
        Text("Video backgrounds (" + picks.size + "/6)")
    }
    if(!expanded) return
    Text("Only search terms go to Pixabay. Leave out personal details. Other scenes use default backgrounds.", color = Muted)
    OutlinedTextField(query, { if(it.length <= 80) query = it }, enabled = !busy && !loading,
        label = { Text("Search videos") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    Button(enabled = !busy && !loading && query.trim().length >= 2, onClick = {
        loading = true
        results = emptyList()
        note = ""
        scope.launch {
            try {
                results = search(query.trim())
                note = if(results.isEmpty()) "No clips found. Try another search." else "Choose clips in scene order."
            } catch(e: CancellationException) {
                throw e
            } catch(_: Exception) {
                note = "Pixabay unavailable. Retry or use default backgrounds."
            } finally { loading = false }
        }
    }) { Text(if(loading) "Searching..." else "Search Pixabay") }
    TextButton(onClick = { links.openUri("https://pixabay.com/") }) { Text("Videos by Pixabay") }
    if(note.isNotBlank()) Text(note, color = Muted)
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(results, key = { it.getLong("id") }) { clip ->
            val index = picks.indexOfFirst { it.getLong("id") == clip.getLong("id") }
            Column(Modifier.width(144.dp).clipForStudio().clickable(enabled = !busy) {
                if(index >= 0) picks.removeAt(index)
                else if(picks.size < 6) picks.add(clip)
                else note = "Remove a clip to change your selection."
            }.padding(5.dp)) {
                StockThumbnail(clip.getString("thumbnail"))
                Text(clip.optString("author") + " / " + clip.optInt("duration") + "s", maxLines = 1)
                Text(if(index < 0) "Select" else "Scene " + (index+1), color = StudioColors.primary)
            }
        }
    }
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(picks.size) { i ->
            OutlinedButton(enabled = !busy, onClick = { if(i in picks.indices) picks.removeAt(i) }) {
                Text("Scene " + (i+1) + " / Remove")
            }
        }
    }
}

@Composable
private fun StockThumbnail(url: String) {
    val bitmap by produceState<android.graphics.Bitmap?>(null, url) {
        value = withContext(Dispatchers.IO) {
            val uri = Uri.parse(url)
            if(uri.scheme != "https" || uri.authority != "cdn.pixabay.com") return@withContext null
            try {
                val connection = java.net.URL(url).openConnection() as javax.net.ssl.HttpsURLConnection
                try {
                    connection.instanceFollowRedirects = false
                    connection.connectTimeout = 4000
                    connection.readTimeout = 5000
                    if(connection.responseCode != 200) return@withContext null
                    connection.inputStream.use { input ->
                        val buffer = ByteArray(512 * 1024)
                        var length = 0
                        while(length < buffer.size) {
                            val n = input.read(buffer, length, buffer.size-length)
                            if(n <= 0) break
                            length += n
                        }
                        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                        BitmapFactory.decodeByteArray(buffer, 0, length, options)
                        if(options.outWidth !in 1..960 || options.outHeight !in 1..960) null
                        else BitmapFactory.decodeByteArray(buffer, 0, length)
                    }
                } finally { connection.disconnect() }
            } catch(_: java.io.IOException) { null }
        }
    }
    val frame = Modifier.fillMaxWidth().height(92.dp).clipForStudio()
    bitmap?.let { Image(it.asImageBitmap(), null, frame, contentScale = ContentScale.Crop) } ?: Spacer(frame)
}
