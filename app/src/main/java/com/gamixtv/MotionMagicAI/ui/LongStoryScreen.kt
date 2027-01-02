package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.data.CreationDraft
import com.gamixtv.MotionMagicAI.data.StoryDurations
import kotlin.math.roundToInt
import com.gamixtv.MotionMagicAI.cloud.CloudRate

@Composable
fun LongStoryScreen(vm: MotionViewModel, pickPhoto: (Int?) -> Unit, pickVideo: () -> Unit) {
    LaunchedEffect(Unit) { vm.refreshCloudCatalog() }
    LongStoryContent(vm.longStoryDraft, vm.referencePhotoPaths, vm.referenceVideoPath, vm.cloudRates,
        vm::updateLongStory, pickPhoto, pickVideo, vm::removeReferencePhoto,
        { vm.removeReferenceVideo(keepPhotos = true) }, vm::prepareCloudGeneration, vm::refreshCloudCatalog)
}

@Composable
internal fun LongStoryContent(draft: CreationDraft, photos: List<String>, video: String?, rates: List<CloudRate>,
    update: (CreationDraft) -> Unit, pickPhoto: (Int?) -> Unit, pickVideo: () -> Unit, removePhoto: (Int) -> Unit,
    removeVideo: () -> Unit, create: () -> Unit, refresh: () -> Unit) {
    val colors = StudioColors
    val rate = rates.firstOrNull { it.matches(draft, false) }
    val price = rate?.priceFor(draft, false)
    val characterCount = photos.size.coerceAtMost(2) + if(video != null) 1 else 0
    val promptCharacters = if(characterCount == 0) "two friends" else (1..characterCount).joinToString(" and ") { "@Element$it" }
    Column(Modifier.fillMaxSize().imePadding().background(colors.background).testTag("long-story-screen")) {
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Box(Modifier.fillMaxWidth().aspectRatio(1.5f).clip(RoundedCornerShape(20.dp))) {
                StudioArtwork("brand-v3-long.webp", Modifier.fillMaxSize(), androidx.compose.ui.layout.ContentScale.Fit)
            }
            Text(tr("One idea. A whole story."), fontSize = 26.sp, fontWeight = FontWeight.Bold)
            Text("1–5 minutes · prompt only, photos, video or both · spoken dialogue", color = colors.muted, fontSize = 13.sp)
            StoryPanel {
                Text("Character photos · optional", fontWeight = FontWeight.Bold)
                Text("Create from your prompt alone, or add one or two photos. Photo 1 is @Element1; photo 2 is @Element2.", color = colors.muted, fontSize = 12.sp)
                photos.take(2).forEachIndexed { index, path ->
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ProjectThumbnail(path, video = false)
                        Text("Character ${index + 1}", Modifier.weight(1f))
                        IconButton(onClick = { pickPhoto(index) }) { Icon(Icons.Rounded.Edit, "Replace character ${index + 1}") }
                        IconButton(onClick = { removePhoto(index) }) { Icon(Icons.Rounded.Close, "Remove character ${index + 1}") }
                    }
                }
                if(photos.size < 2) OutlinedButton(onClick = { pickPhoto(null) }, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Rounded.AddPhotoAlternate, null); Spacer(Modifier.width(8.dp)); Text(tr("Add character photo"))
                }
                if(photos.size > 2) Text("Remove extra photos before creating. Long Story uses up to two.", color = colors.error)
                if(photos.size > 2) TextButton(onClick = { removePhoto(photos.lastIndex) }) { Text("Remove last extra photo") }
            }
            StoryPanel {
                Text("Continue from a character video", fontWeight = FontWeight.Bold)
                Text("Optional MP4, 3–15 seconds. Use a video alone or with photos. It guides a character's identity. Your video is @Element${photos.size.coerceAtMost(2) + 1}.", color = colors.muted, fontSize = 12.sp)
                video?.let { path ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        ProjectThumbnail(path, video = true)
                        Text("Character reference", Modifier.weight(1f).padding(8.dp))
                        IconButton(onClick = removeVideo) { Icon(Icons.Rounded.Close, "Remove video reference") }
                    }
                }
                OutlinedButton(onClick = pickVideo, modifier = Modifier.fillMaxWidth()) { Text(if(video == null) "Add reference video" else "Replace reference video") }
            }
            PromptEditor(draft.prompt, { update(draft.copy(prompt = it)) },
                editorKey = "long-story", longStory = true, title = "Tell your story", tag = "long-story-prompt",
                placeholder = "Tell a story about $promptCharacters discovering a hidden city. Include their dialogue language, voices and how the story ends?")
            StoryPanel {
                Text(tr("Story length"), fontWeight = FontWeight.Bold)
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(StoryDurations.label(draft.duration), Modifier.weight(1f), fontSize = 30.sp, fontWeight = FontWeight.Bold, color = colors.primary)
                    Text("${draft.duration / 15} scenes", color = colors.muted)
                }
                Slider(value = draft.duration.toFloat(), onValueChange = {
                    update(draft.copy(duration = (it / 30f).roundToInt().times(30).coerceIn(60, 300)))
                }, valueRange = 60f..300f, steps = 7, modifier = Modifier.testTag("story-duration-slider"))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("1 min", color = colors.muted, fontSize = 12.sp)
                    Text("30-second precision", color = colors.primary, fontSize = 12.sp)
                    Text("5 min", color = colors.muted, fontSize = 12.sp)
                }
                StoryDurations.seconds.chunked(4).forEach { presets ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        presets.forEach { seconds ->
                            val label = if(seconds % 60 == 0) "${seconds / 60}m" else "${seconds / 60}.5m"
                            val tag = if(seconds % 60 == 0) "story-minutes-${seconds / 60}" else "story-seconds-$seconds"
                            FilterChip(selected = draft.duration == seconds, onClick = { update(draft.copy(duration = seconds)) },
                                label = { Text(label, fontSize = 12.sp) }, modifier = Modifier.weight(1f).testTag(tag))
                        }
                        repeat(4 - presets.size) { Spacer(Modifier.weight(1f)) }
                    }
                }
                Text(tr("Frame"), fontWeight = FontWeight.Bold)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("9:16", "16:9", "1:1").forEach { ratio -> FilterChip(selected = draft.aspect == ratio,
                        onClick = { update(draft.copy(aspect = ratio)) }, label = { Text(ratio) }) }
                }
                Text("Kling O3 Pro · 1080p · ${draft.duration / 15} scenes · native audio and lip sync", fontSize = 13.sp, color = colors.primary)
                Text("AI writes the scenes from your brief. Faces, voices and lip sync can vary between scenes. Generation runs in the cloud; you can leave this page. One finished film appears in My Projects.", color = colors.muted, fontSize = 12.sp)
                if(rate == null) {
                    Text("Long Story is not enabled on this server yet.", color = colors.warning)
                    TextButton(onClick = refresh) { Text(tr("Refresh availability")) }
                }
            }
        }
        Button(onClick = create, enabled = price != null,
            modifier = Modifier.padding(16.dp).fillMaxWidth().heightIn(min = 56.dp).background(if(price != null) MagicGradient else androidx.compose.ui.graphics.Brush.horizontalGradient(listOf(colors.field, colors.field)), RoundedCornerShape(16.dp)).testTag("create-long-story"),
            shape = RoundedCornerShape(16.dp), colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent, disabledContainerColor = Color.Transparent, contentColor = Color.White, disabledContentColor = colors.muted)) {
            Icon(Icons.Rounded.AutoAwesome, null)
            Text(tr("Create Story"), Modifier.weight(1f).padding(start = 8.dp), fontWeight = FontWeight.Bold)
            Icon(Icons.Rounded.Bolt, null)
            Text(if(LocalPlan.current != null) "My Plan" else price?.let { "$it credits" } ?: "Unavailable")
        }
    }
}

@Composable
private fun StoryPanel(content: @Composable ColumnScope.() -> Unit) {
    Surface(color = StudioColors.surface, shape = RoundedCornerShape(20.dp), border = BorderStroke(1.dp, StudioColors.border)) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
    }
}
