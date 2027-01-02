package com.gamixtv.MotionMagicAI.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.Screen
import kotlin.math.PI
import kotlin.math.sin

internal enum class PhotoTool(val key: String, val prefix: String, val title: String, val description: String) {
    UPSCALE("upscale", "photo-upscale-", "Upscale", "Increase resolution and bring out detail."),
    RESTORE("portrait", "photo-portrait-", "Restore Portrait", "Repair and clarify old portraits."),
    BACKGROUND("background", "photo-background-", "Remove Background", "Separate your subject from its background."),
    FILTERS("filter", "photo-filter-", "AI Filters", "Apply a film-inspired look to your photo."),
    OBJECT_REMOVE("object-remove", "photo-object-remove", "Remove Object", "Erase a distraction from your photo."),
    BACKGROUND_CHANGE("background-change", "photo-background-change", "Change Background", "Give your photo a new setting.")
}

private val photoBackgrounds = listOf(
    "Studio" to "Softly lit photo studio with a neutral backdrop",
    "Beach" to "Tropical beach at sunset with warm light",
    "City" to "Modern city street with soft evening lights",
)

@Composable
internal fun PhotoToolsBanner(open: () -> Unit) {
    Surface(onClick = open, color = Color(0xFF141329), shape = PanelShape, border = studioOutline(),
        modifier = Modifier.padding(horizontal = 16.dp).fillMaxWidth()) {
        Box {
            StudioArtwork("photo-tools-banner.webp", Modifier.matchParentSize(), ContentScale.Crop)
            Box(Modifier.matchParentSize().background(Brush.horizontalGradient(
                listOf(Color(0xE8101029), Color(0xA0101029), Color(0x24101029)))))
            Row(Modifier.fillMaxWidth().heightIn(min = 92.dp).padding(16.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f).padding(end = 24.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(tr("Photo Tools"), Modifier.weight(1f, fill = false),
                            style = MaterialTheme.typography.titleLarge, color = Color.White)
                        NewPhotoToolsBadge()
                    }
                    Text(tr("Enhance and transform your photos"), style = MaterialTheme.typography.bodySmall,
                        color = Color(0xFFE9DCFF))
                }
                Icon(Icons.Rounded.ChevronRight, null, tint = Color.White)
            }
        }
    }
}

@Composable
private fun NewPhotoToolsBadge() {
    val progress = rememberInfiniteTransition(label = "Photo Tools new badge").animateFloat(
        initialValue = 0f, targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(2000, easing = LinearEasing)), label = "Badge glow")
    Box(Modifier.graphicsLayer {
        val glow = sin(PI * progress.value).toFloat()
        val scale = 1f + .12f * glow
        scaleX = scale
        scaleY = scale
    }.background(Brush.horizontalGradient(listOf(Color(0xFF8429C6), Color(0xFF414BAF))), CircleShape)
        .drawWithContent {
            drawRoundRect(
                color = Color(0xFFDEA5FF),
                cornerRadius = CornerRadius(size.height / 2f),
                alpha = .30f * sin(PI * progress.value).toFloat(),
            )
            drawContent()
        }
        .border(1.dp, Color(0xFFDCC4FF).copy(alpha = .68f), CircleShape)) {
        Text("✦ " + tr("NEW"), Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            color = Color.White, style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun PhotoToolsShowcase(back: () -> Unit) {
    Surface(shape = PanelShape, color = Color(0xFF0C1026), border = studioOutline()) {
        Box(Modifier.fillMaxWidth().heightIn(min = 76.dp), contentAlignment = Alignment.CenterStart) {
            StudioArtwork("photo-tools-hero.webp", Modifier.matchParentSize(), ContentScale.Crop,
                alignment = Alignment.CenterEnd)
            Box(Modifier.matchParentSize().background(Brush.horizontalGradient(
                listOf(Color(0xE60C1026), Color(0xA00C1026), Color(0x140C1026)))))
            Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 12.dp, top = 8.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                IconButton(onClick = back) {
                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, tr("Back"), tint = Color.White)
                }
                Text(tr("Photo Tools"), Modifier.weight(1f, fill = false), color = Color.White,
                    style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                NewPhotoToolsBadge()
            }
        }
    }
}

@Composable
internal fun PhotoToolsScreen(vm: MotionViewModel, choosePhoto: () -> Unit) {
    var selection by rememberSaveable { mutableStateOf<String?>(null) }
    var variant by rememberSaveable { mutableStateOf<String?>(null) }
    var editPrompt by rememberSaveable { mutableStateOf("") }
    var background by rememberSaveable { mutableStateOf(photoBackgrounds.first().second) }
    LaunchedEffect(vm.dailyInspirationPhotoTool) {
        val key = vm.dailyInspirationPhotoTool ?: return@LaunchedEffect
        if(key != selection) {
            selection = PhotoTool.entries.firstOrNull { it.key == key }?.key
            variant = null
            editPrompt = ""
            background = photoBackgrounds.first().second
        }
        vm.consumeDailyInspirationPhotoTool()
    }
    val tool = PhotoTool.entries.firstOrNull { it.key == selection }
    val back: () -> Unit = { if(tool == null) vm.back() else { selection = null; variant = null } }
    val work by vm.work.collectAsState()
    BackHandler(enabled = tool != null && work == null, onBack = back)
    val colors = StudioColors
    val photo = vm.photo
    val rates = if(tool == null) emptyList() else vm.cloudRates.filter {
        it.kind == "image" && it.modelId.startsWith(tool.prefix) && it.ratios.isNotEmpty()
    }
    val selected = rates.firstOrNull { it.id == variant } ?: rates.firstOrNull()
    val prompt = when(tool) {
        PhotoTool.OBJECT_REMOVE -> editPrompt
        PhotoTool.BACKGROUND_CHANGE -> background
        else -> ""
    }
    Column(Modifier.fillMaxSize().imePadding().background(Ink), horizontalAlignment = Alignment.CenterHorizontally) {
        CatalogHeader(vm.walletCredits, vm.settings.themeMode, vm::toggleTheme, addCredits = {
            if(work == null) vm.go(Screen.PLANS)
        })
        if(tool != null) Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            StudioBackButton(onClick = back, enabled = work == null) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, tr("Back")) }
            Text(tr(tool.title), style = MaterialTheme.typography.titleLarge)
        }
        key(selection) {
            Column(Modifier.widthIn(max = 560.dp).fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())
                .padding(start = 16.dp, top = if(tool == null) 6.dp else 0.dp, end = 16.dp, bottom = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if(tool == null) {
                    PhotoToolsShowcase(back)
                    val columns = if(LocalDensity.current.fontScale > 1.25f) 1 else 2
                    PhotoTool.entries.chunked(columns).forEach { row ->
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            row.forEach { option ->
                                Surface(onClick = { selection = option.key; editPrompt = ""; background = photoBackgrounds.first().second }, shape = PanelShape,
                                    modifier = Modifier.weight(1f), color = Panel, border = studioOutline()) {
                                    Box(Modifier.fillMaxWidth().aspectRatio(if(columns == 2) 1.12f else 2f),
                                        contentAlignment = Alignment.BottomStart) {
                                        StudioArtwork("photo-example-${option.key}.webp", Modifier.matchParentSize(),
                                            ContentScale.Crop, alignment = Alignment.TopCenter)
                                        Box(Modifier.matchParentSize().background(Brush.verticalGradient(
                                            0.34f to Color.Transparent, 1f to Color(0xF5080B1D))))
                                        Text(tr(option.title), Modifier.fillMaxWidth()
                                            .padding(horizontal = 10.dp, vertical = 10.dp),
                                            style = MaterialTheme.typography.titleSmall,
                                            fontWeight = FontWeight.Bold, color = Color.White)
                                    }
                                }
                            }
                        }
                    }
                } else {
                    Text(tr(tool.description), color = colors.muted)
                    if(photo == null) {
                        PhotoExample(tool, Modifier.fillMaxWidth().aspectRatio(1f))
                        Text(tr("Example"), style = MaterialTheme.typography.bodySmall, color = colors.muted)
                    } else {
                        Image(photo.asImageBitmap(), tr("Selected photo"), Modifier.fillMaxWidth().heightIn(max = 260.dp)
                            .clip(PanelShape).background(colors.field), contentScale = ContentScale.Fit)
                    }
                    OutlinedButton(onClick = choosePhoto, enabled = work == null, modifier = Modifier.fillMaxWidth()) {
                        Text(tr(if(photo == null) "Choose your photo" else "Replace photo"))
                    }
                    if(rates.size > 1) Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(tr(if(tool == PhotoTool.UPSCALE) "Upscale amount" else "Choose a filter"),
                            style = MaterialTheme.typography.titleSmall)
                        rates.forEach { rate ->
                            ChoiceChip(rate.title, rate == selected, Modifier.fillMaxWidth()) { variant = rate.id }
                        }
                    }
                    if(selected == null) Text(tr("This tool is currently unavailable."), color = colors.muted)
                    if(tool == PhotoTool.OBJECT_REMOVE) OutlinedTextField(editPrompt, { editPrompt = it.take(1000) },
                        label = { Text(tr("What should we remove?")) },
                        placeholder = { Text(tr("For example, the orange traffic cone")) },
                        modifier = Modifier.fillMaxWidth(), maxLines = 3, enabled = work == null)
                    if(tool == PhotoTool.BACKGROUND_CHANGE) {
                        Text(tr("Choose a background"), style = MaterialTheme.typography.titleSmall)
                        photoBackgrounds.forEach { (name, prompt) ->
                            ChoiceChip(name, background == prompt, Modifier.fillMaxWidth()) { background = prompt }
                        }
                    }
                }
            }
        }
        if(tool != null) {
            HorizontalDivider(color = colors.border)
            val credits = selected?.creditPrices?.get(1)
            GradientButton(
                if(LocalPlan.current != null) tr("Generate") else credits?.let { "${tr("Generate")} · $it ${tr("credits")}" } ?: tr("Generate"),
                onClick = { selected?.let { vm.preparePhotoTool(it.id, prompt) } },
                modifier = Modifier.widthIn(max = 560.dp).padding(horizontal = 16.dp, vertical = 10.dp),
                enabled = photo != null && selected != null && work == null &&
                    (tool != PhotoTool.OBJECT_REMOVE || prompt.isNotBlank()),
                icon = Icons.Rounded.Image,
                keepDisabledAccent = true,
            )
        }
    }
}

@Composable
internal fun PhotoToolsWelcomeDialog(dismiss: () -> Unit, explore: () -> Unit) {
    val colors = StudioColors
    val shape = RoundedCornerShape(26.dp)
    Dialog(onDismissRequest = dismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.padding(horizontal = 20.dp, vertical = 16.dp).widthIn(max = 440.dp).fillMaxWidth(),
            shape = shape, color = colors.surface, border = studioOutline(selected = true)) {
            Column(Modifier.background(studioPanelBrush()).verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 14.dp),
                horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                    Surface(Modifier.align(Alignment.Center).padding(horizontal = 48.dp),
                        color = colors.selected, shape = CircleShape, border = studioOutline(selected = true)) {
                        Text(tr("NEW ARRIVAL") + " ✦", Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                            style = MaterialTheme.typography.labelMedium, color = colors.text,
                            fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                    }
                    IconButton(onClick = dismiss, modifier = Modifier.align(Alignment.CenterEnd)) {
                        Icon(Icons.Rounded.Close, tr("Close"))
                    }
                }
                StudioArtwork("photo-tools-welcome.webp", Modifier.fillMaxWidth().aspectRatio(782f / 498f)
                    .clip(RoundedCornerShape(16.dp)), ContentScale.Fit,
                    description = tr("Before and after rooftop photo"))
                Text(tr("Meet Photo Tools"), style = MaterialTheme.typography.headlineSmall,
                    fontWeight = FontWeight.Bold, textAlign = TextAlign.Center)
                Text(tr("Sharpen, restore, and transform your photos."), color = colors.muted,
                    style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center)
                GradientButton(tr("Explore Photo Tools"), explore, icon = Icons.Rounded.Image)
                TextButton(onClick = dismiss, modifier = Modifier.fillMaxWidth()) { Text(tr("Not now")) }
            }
        }
    }
}

@Composable
private fun PhotoExample(tool: PhotoTool, modifier: Modifier) {
    Box(modifier.clip(RoundedCornerShape(13.dp)).background(StudioColors.field)) {
        StudioArtwork("photo-example-${tool.key}.webp", Modifier.matchParentSize(), ContentScale.FillBounds,
            description = "${tool.title} before and after example")
        Row(Modifier.fillMaxWidth().padding(10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            listOf("Before", "After").forEach { label ->
                Text(tr(label), Modifier.background(Color(0xCC131629), RoundedCornerShape(16.dp))
                    .padding(horizontal = 9.dp, vertical = 4.dp), color = Color.White,
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold)
            }
        }
    }
}
