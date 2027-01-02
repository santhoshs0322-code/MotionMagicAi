package com.gamixtv.MotionMagicAI.ui

import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.ui.graphics.Brush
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

private data class StudioChoice(val id: String, val title: String, val detail: String, val art: String)
private val studioChoices = listOf(
    StudioChoice("template", "AI Video", "Choose a category and describe your idea", "travel-2.webp"),
    StudioChoice("genai", "GenAI Video", "Create original images or motion from a prompt", "brand-v3-long.webp"),
    StudioChoice("avatar", "Avatar Video", "Make a photo speak with lip sync", "home-v2-image.webp"),
    StudioChoice("song", "AI Song + Video", "Create original music with an animated visualizer", "social-3.webp"),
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
                    StudioArtwork(choice.art, Modifier.size(56.dp).clipForStudio(),ContentScale.Crop)
                    Column(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(choice.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                        Text(choice.detail, style = MaterialTheme.typography.bodySmall, color = Muted)
                    }
                    Icon(Icons.Rounded.ChevronRight, null, Modifier.background(StudioColors.field, androidx.compose.foundation.shape.CircleShape).padding(6.dp).size(18.dp), tint = StudioColors.primary)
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
    val plans = vm.studioPlans
    if(plans == null || (ClassicStudio && plans.optJSONObject("plan_mode") == null)) {
        PlansScreen(vm)
        return
    }
    key(account, vm.studioSession, vm.studioMode, vm.studioSample) { VideoStudioFlow(vm, account, plans) }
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

@Composable
private fun StudioCover(choice: StudioChoice, subtitle: String, reviewing: Boolean, portrait: Uri? = null) {
    Surface(shape = PanelShape, border = BorderStroke(1.dp, StudioColors.border), color = StudioColors.surface) {
        Box(Modifier.fillMaxWidth().heightIn(min = 196.dp)) {
            StudioArtwork(choice.art, Modifier.matchParentSize(), ContentScale.Crop)
            Box(Modifier.matchParentSize().background(Brush.verticalGradient(
                listOf(Color.Transparent, Color(0x550a0b22), Color(0xfa0a0b22)))))
            Column(Modifier.align(Alignment.BottomStart).padding(16.dp).fillMaxWidth(if(portrait != null) .66f else 1f),
                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(if(reviewing) "02   REVIEW" else "01   CREATE", style = MaterialTheme.typography.labelMedium, color = Color(0xffd2acff))
                Text(choice.title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, color = Color.White)
                Text(subtitle, style = MaterialTheme.typography.bodyMedium, color = Color(0xffe2dff7))
            }
            if(portrait != null) CanvasPhoto(portrait, "", Modifier.align(Alignment.CenterEnd).padding(end = 12.dp)
                .width(88.dp).height(120.dp).clipForStudio(), ContentScale.Fit)
        }
    }
}

@Composable
private fun ReviewBlock(label: String, content: String) {
    if(content.isBlank()) return
    Surface(shape = PanelShape, color = StudioColors.surface, border = BorderStroke(1.dp, StudioColors.border)) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(label, color = StudioColors.primary, fontWeight = FontWeight.SemiBold)
            Text(content)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun StudioCost(cost: Long, balance: Long?, usage: String) {
    val summary = when {
        LocalPlan.current != null -> usage.ifBlank { "Included in your plan" }
        cost == 0L -> "Free allowance · No wallet credits required"
        balance == null -> "$cost credits · Confirm to start"
        cost > balance -> "$balance available · " + (cost - balance) + " more credits required"
        else -> "$balance available · " + (balance - cost) + " left after creation"
    }
    Text(summary, color = StudioColors.primary, style = MaterialTheme.typography.bodyMedium,
        fontWeight = FontWeight.SemiBold, modifier = Modifier.fillMaxWidth())
}

@Composable
private fun VideoStudioForm(vm: MotionViewModel, account: String, plans: JSONObject, mode: String, sample: Boolean) {
    val scope = rememberCoroutineScope()
    val choice = studioChoices.first { it.id == mode }
    val gatedFeature = when(mode) { "avatar" -> "avatar_videos"; "song" -> "songs"; else -> null }
    val locked = gatedFeature != null && plans.optJSONObject("plan_mode")?.optJSONArray("features")
        .objects().any { it.optString("key") == gatedFeature && it.optInt("included", -1) == 0 }
    val generation = plans.optJSONObject("generation")
    val genai = generation?.optJSONObject("genai")
    var outputMode by rememberSaveable { mutableStateOf(if(genai?.has("motion") == true) "motion" else "image") }
    var category by rememberSaveable { mutableStateOf(if(sample) "birthday" else "") }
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
    val scenePhotos = remember(analysisText) { mutableStateMapOf<String, Uri>() }
    var lastRequest by rememberSaveable { mutableStateOf("") }
    var reviewText by remember { mutableStateOf<String?>(null) }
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
    val useTrial = (trial || LocalPlan.current == "Free") && freeAvailable
    val durations = if(useTrial) trialOptions?.optJSONArray("motion_seconds").integers()
                    else genai?.optJSONArray("motion").integers()
    val selectedDuration = duration.takeIf { it in durations } ?: durations.firstOrNull()
    val busy = stage.isNotBlank()
    val available = useTrial || if(mode == "genai") genai?.has(outputMode) == true
                    else generation?.optJSONObject("exports")?.optBoolean(mode) == true
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) {
        if(it != null) {
            photo = it
            if(savedEdits.isNotBlank()) {
                val rows = JSONArray(savedEdits)
                rows.optJSONObject(0)?.apply { remove("photo_id"); remove("frame") }
                savedEdits = rows.toString()
            }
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
    if(busy || catalogueLoading) AuroraLoader(stage.ifBlank { "Loading templates" })
    var viewing by remember { mutableStateOf(false) }
    LaunchedEffect(review) {
        if ((review?.optLong("credits") ?: 0L) > 0) vm.refreshWallet()
    }
    var showPlan by remember(account) { mutableStateOf(false) }
    val insufficient = (review?.optLong("credits") ?: 0L) > (vm.walletCredits ?: Long.MAX_VALUE)
    if (showPlan) {
        val closePlan = { showPlan = false; vm.refreshWallet() }
        androidx.compose.ui.window.Dialog(onDismissRequest = closePlan,
            properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false)) {
            Surface(Modifier.fillMaxSize()) { PlansScreen(vm, onClose = closePlan) }
        }
    }
    val canvasQuote = review
    if(mode == "template" && canvasQuote != null) {
        StudioCanvas(canvasQuote, viewing, busy, error, photo, stockSelection, scenePhotos, vm.walletCredits,
            back = { rows ->
                if (viewing) viewing = false else {
                    savedEdits = rows.toString()
                    reviewText = null
                }
                error = ""
            },
            upload = { uri -> vm.uploadStudioPhoto(account, uri) },
            submit = submit@{ rows ->
                if (viewing && insufficient) {
                    showPlan = true
                    return@submit
                }
                error = ""
                stage = if(viewing) "Queueing your creation" else "Preparing preview"
                scope.launch {
                    try {
                        if(viewing) {
                            vm.submitStudioJob(account, canvasQuote.getString("id"), submission)
                            reviewText = null
                        } else {
                            val request = JSONObject(lastRequest).put("scene_edits", rows)
                            val updated = vm.studioRequest(account, "POST", "/quotes?preview=hd", request)
                            lastRequest = request.toString()
                            savedEdits = rows.toString()
                            submission = UUID.randomUUID().toString()
                            reviewText = updated.toString()
                            viewing = true
                        }
                    } catch(cancelled: CancellationException) { throw cancelled }
                    catch(failure: Exception) {
                        if (failure is CloudException && failure.status == 402 && plans.optJSONObject("plan_mode") == null) showPlan = true
                        if (viewing && failure is CloudException && failure.status == 409 &&
                            failure.message?.startsWith("Quote expired") == true) {
                            viewing = false
                            error = "Price expired. Review the video again to check the latest cost."
                        } else error = failure.message ?: "Please try again."
                    }
                    finally { stage = "" }
                }
            })
        return
    }
    val outputLabel = when(mode) {
        "avatar" -> "Talking portrait"
        "song" -> "Original song · Animated waveform"
        else -> if(outputMode == "motion") "Motion video" else "AI image"
    }
    if(review != null) {
        val quote = review
        val edit = { reviewText = null; error = "" }
        BackHandler { if(!busy) edit() }
        val cost = quote.getLong("credits")
        val durationLabel = quote.optInt("duration_seconds").takeIf { it > 0 }?.let { "$it sec" }
        val styleLabel = if(mode == "genai") when(style) {
            "vector" -> "2D Vector"
            "cartoon" -> "Cartoon"
            else -> "Realistic"
        } else null
        val details = listOfNotNull(outputLabel, styleLabel, durationLabel).joinToString(" · ")
        Column(Modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(enabled = !busy, onClick = edit) { Text("← Edit") }
                Text("Review creation", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
            }
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                StudioCover(choice, details, true, photo)
                ReviewBlock(when(mode) { "avatar" -> "Spoken script"; "song" -> "Genre and mood"; else -> "Your prompt" }, prompt)
                if(mode == "song") ReviewBlock("Lyrics", lyrics)
                if(mode == "genai") ReviewBlock("Visual focus", focus)
                val voice = languages?.optString(quote.optString("language_code"))?.takeIf { it.isNotBlank() }
                ReviewBlock("Creation details", listOfNotNull(quote.optString("model").takeIf { it.isNotBlank() },
                    quote.optString("aspect_ratio").takeIf { it.isNotBlank() }, voice?.let { "Voiceover · $it" }).joinToString(" · "))
                if(error.isNotBlank()) Text(error, color = MaterialTheme.colorScheme.error)
            }
            StudioCost(cost, vm.walletCredits, quote.optString("plan_usage"))
            GradientButton(if(LocalPlan.current != null) "Create" else if(insufficient) "Upgrade Plan · $cost credits needed" else if(cost == 0L) "Create · Free allowance" else "Create · $cost credits", enabled = !busy,
                modifier = Modifier.padding(bottom = 8.dp), onClick = {
                    if (insufficient) {
                        showPlan = true
                        return@GradientButton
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
                            if (failure is CloudException && failure.status == 402 && plans.optJSONObject("plan_mode") == null) showPlan = true
                            if (failure is CloudException && failure.status == 409 &&
                                failure.message?.startsWith("Quote expired") == true) {
                                reviewText = null
                                error = "Price expired. Review your creation again to check the latest cost."
                            } else error = failure.message ?: "Could not start this creation. Try again."
                        } finally {
                            stage = ""
                        }
                    }
                })
        }
        return
    }
    Column(Modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp)) {
        Column(
            Modifier.weight(1f).verticalScroll(scroll).padding(vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if(mode == "template") {
                Row(horizontalArrangement=Arrangement.spacedBy(7.dp)) {
                    listOf("Idea","Script","Scenes","Review").forEachIndexed { index, name ->
                        val color=if(index == (if(analyzing) 0 else 1)) Violet else Muted
                        Column(Modifier.weight(1f)) {
                            Spacer(Modifier.fillMaxWidth().height(3.dp).background(color))
                            Text("0${index+1}  $name",Modifier.padding(top=7.dp),style=MaterialTheme.typography.labelMedium,color=color)
                        }
                    }
                }
            } else StudioCover(choice, when(mode) {
                "avatar" -> "A 5-second speaking portrait"
                "song" -> "15 seconds · Original music and animated waveform"
                else -> choice.detail
            }, false)
            if(analyzing) {
                Text("What’s the occasion?",style=MaterialTheme.typography.headlineMedium)
                val categories = templates.map { it.getString("category") }.distinct()
                PictureChoices(categories.map { it to it.replaceFirstChar { c -> c.uppercase() } },category,!busy) { value ->
                    if(category != value) {
                        clearDetails()
                        analysisText = null
                        category = value
                        error = ""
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

                Text("For your own script, start with Script: and enter 4–12 lines.", color = Muted)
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
                    Text(listOf(template.optString("title"), analysis?.optString("language").orEmpty())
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
                            Text(if(prompt.isBlank()) "Sample script" else "Your voiceover", fontWeight = FontWeight.Bold)
                            analysis?.let { plan ->
                                val profile = plan.optJSONObject("voice_profile")
                                val traits = listOf("gender", "texture", "accent", "age")
                                    .mapNotNull { profile?.optString(it)?.takeUnless { v -> v.isBlank() || v == "auto" } }
                                    .map { it.replace('_', ' ') }
                                val delivery = listOf("language", "voice_tone", "voice_pace")
                                    .map { plan.optString(it) }.filter { it.isNotBlank() } + traits
                                if (delivery.isNotEmpty()) Text(delivery.joinToString(" · "), color = StudioColors.primary)
                            }
                            if(savedEdits.isNotEmpty()) {
                                Text(JSONArray(savedEdits).objects().joinToString("\n") { it.optString("narration") })
                                TextButton(enabled = !busy, onClick = { savedEdits = "" }) { Text("Restore original script") }
                            } else Text(if(personalized) draft.replace("[name]", name) else draft)
                            Text("Adjust text, photos and voiceover on the canvas.", color = Muted, style = MaterialTheme.typography.bodySmall)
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
                SectionTitle("Choose an output")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(outputMode == "image", { outputMode = "image" }, { Text("AI image") }, enabled = !busy)
                    FilterChip(outputMode == "motion", { outputMode = "motion" }, { Text("Motion video") }, enabled = !busy)
                }
                SectionTitle("Visual style")
                PictureChoices(listOf("cartoon" to "Cartoon","realistic" to "Realistic","vector" to "2D Vector"),style,!busy) { style=it }
                if(outputMode == "motion") {
                    var expanded by remember { mutableStateOf(false) }
                    Box {
                        Surface(onClick={ expanded=true },enabled=!busy && durations.isNotEmpty(),color=Panel,shape=PanelShape) {
                            Row(Modifier.fillMaxWidth().padding(16.dp),horizontalArrangement=Arrangement.SpaceBetween) {
                                Text("Duration")
                                Text(selectedDuration?.let { "$it sec  ▾" } ?: "Unavailable",color=Violet)
                            }
                        }
                        DropdownMenu(expanded=expanded,onDismissRequest={expanded=false}) {
                            durations.forEach { seconds -> DropdownMenuItem(text={Text("$seconds sec")},onClick={duration=seconds; expanded=false}) }
                        }
                    }
                }
            }
            if((mode == "template" && !skip && photoLabel.isNotBlank()) || mode == "avatar") {
                if(mode == "avatar") SectionTitle("Choose a portrait")
                photo?.let { selected ->
                    CanvasPhoto(selected, "", Modifier.fillMaxWidth().height(180.dp).clipForStudio(),
                        androidx.compose.ui.layout.ContentScale.Fit)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    OutlinedButton(enabled = !busy, onClick = {
                        picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
                    }) { Text(if(photo == null) if(mode == "avatar") "Upload a portrait" else "$photoLabel (optional)" else "Replace photo") }
                    if(photo != null) TextButton(enabled = !busy, onClick = { photo = null; uploadedPhoto = null; consent = false
                        if(savedEdits.isNotBlank()) {
                            val rows = JSONArray(savedEdits)
                            rows.optJSONObject(0)?.put("photo_id", "")
                            savedEdits = rows.toString()
                        } }) {
                        Text("Remove")
                    }
                }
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
                SectionTitle("Lyrics")
                OutlinedTextField(lyrics, { if(it.length <= 600) lyrics = it }, enabled = !busy,
                    label = { Text("Original lyrics (optional)") }, modifier = Modifier.fillMaxWidth(), minLines = 3, shape = PanelShape)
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
            if(LocalPlan.current == null && freeAvailable && !analyzing) StudioOption("Use free allowance", trial, !busy) { trial = it }
            if(!available && !locked) Text("This creation service is unavailable. Check again after it is enabled.", color = Muted)
            if(error.isNotBlank()) Text(error, color = MaterialTheme.colorScheme.error)
        }
        GradientButton(
            text = if(locked) "Unlock ${choice.title}" else if(busy) "Please wait…" else if(analyzing) when {
                category.isBlank() -> "Choose a category"
                prompt.isBlank() -> "Use a sample"
                else -> "Write my script"
            } else if(mode == "template") "Open canvas" else "Review creation →",
            enabled = locked || (available || analyzing) && !busy && when(mode) {
                "template" -> category.isNotBlank() && templates.isNotEmpty() && (analyzing || template != null)
                "avatar" -> photo != null && consent && prompt.isNotBlank()
                "genai" -> prompt.isNotBlank() && (outputMode == "image" || selectedDuration != null)
                else -> prompt.isNotBlank()
            },
            onClick = {
                if(locked) {
                    vm.planLimit = if(mode=="avatar") "Avatar Video starts with Lite. Turn a photo into a 5-second talking portrait."
                        else "AI Song + Video starts with Lite. Create a 15-second music video."
                    return@GradientButton
                }
                stage = if(analyzing) "Planning your scenes and writing the script" else if(photo != null && uploadedPhoto == null) "Saving your reference photo" else "Checking your plan and usage"
                error = ""
                scope.launch {
                    try {
                        val plan = analysis
                        if(analyzing) {
                            val result = templateDraft(templates, category, prompt) {
                                vm.studioRequest(account, "POST", "/templates/analyze", JSONObject().put("category", category).put("prompt", prompt)
                                    .put("canvas", true))
                            }
                            if (prompt.isNotBlank() && result.optString("source") !in setOf("llm", "script")) {
                                error = "Could not write your voiceover. Retry or begin with Script: and paste 4–12 lines."
                                return@launch
                            }
                            templateId = result.getString("template_id")
                            category = templates.first { it.optString("id") == templateId }.getString("category")
                            analysisText = result.toString()
                            return@launch
                        }
                        val draft = plan?.optString("script").orEmpty().ifBlank { prompt }
                        val data = JSONObject().put("kind", mode).put("prompt", draft).put("trial", useTrial)
                        val selectedLanguage = plan?.optString("language_code").orEmpty()
                        plan?.optJSONObject("voice_profile")?.let { data.put("voice_profile", it) }
                        plan?.optString("voice_tone")?.takeIf { it.isNotBlank() }?.let { data.put("voice_tone", it) }
                        plan?.optString("voice_pace")?.takeIf { it.isNotBlank() }?.let { data.put("voice_pace", it) }
                        if(selectedLanguage.isNotBlank()) data.put("language_code", selectedLanguage)
                        photo?.let { selected ->
                            val asset = uploadedPhoto ?: vm.uploadStudioPhoto(account, selected).also { uploadedPhoto = it }
                            data.put("photo_id", asset)
                        }
                        when(mode) {
                            "template" -> data.put("canvas", true).put("template_id", templateId).put("category", category)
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
                        stage = "Checking your plan and usage"
                        if(mode == "template" && stockSelection.isNotEmpty()) {
                            data.put("stock_tokens", JSONArray(stockSelection.map { it.getString("token") }))
                        }
                        if(mode == "template" && savedEdits.isNotBlank()) data.put("scene_edits", JSONArray(savedEdits))
                        val quote = vm.studioRequest(account, "POST", if (mode == "template") "/quotes?preview=hd" else "/quotes", data)
                        submission = UUID.randomUUID().toString()
                        lastRequest = data.toString()
                        viewing = false
                        reviewText = quote.toString()
                    } catch(error: CancellationException) {
                        throw error
                    } catch(failure: Exception) {
                        if (failure is CloudException && failure.status == 402 && plans.optJSONObject("plan_mode") == null) showPlan = true
                        error = failure.message ?: "Could not prepare this creation."
                    } finally {
                        stage = ""
                    }
                }
            },
            modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp).heightIn(min = 48.dp),
        )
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
internal fun StockThumbnail(url: String, frame: Modifier = Modifier.fillMaxWidth().height(92.dp).clipForStudio()) {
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
    bitmap?.let { Image(it.asImageBitmap(), null, frame, contentScale = ContentScale.Crop) } ?: Spacer(frame)
}
