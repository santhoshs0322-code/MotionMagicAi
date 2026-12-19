package com.gamixtv.MotionMagicAI.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.repeatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.MotionViewModel

internal enum class PhotoTool(val key: String, val prefix: String, val title: String, val description: String) {
    UPSCALE("upscale", "photo-upscale-", "Upscale", "Increase resolution and bring out detail."),
    RESTORE("portrait", "photo-portrait-", "Restore Portrait", "Repair and clarify old portraits."),
    BACKGROUND("background", "photo-background-", "Remove Background", "Separate your subject from its background."),
    FILTERS("filter", "photo-filter-", "AI Filters", "Apply a film-inspired look to your photo.")
}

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
    val pulse = remember { Animatable(1f) }
    LaunchedEffect(Unit) {
        pulse.animateTo(1.10f, repeatable(4, tween(500), RepeatMode.Reverse))
        pulse.snapTo(1f)
    }
    Surface(
        modifier = Modifier.graphicsLayer { scaleX = pulse.value; scaleY = pulse.value },
        color = Color(0xFF6737AC),
        shape = CircleShape,
    ) {
        Text(tr("NEW"), Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            color = Color.White, style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold)
    }
}

@Composable
internal fun PhotoToolsScreen(vm: MotionViewModel, choosePhoto: () -> Unit) {
    var selection by rememberSaveable { mutableStateOf<String?>(null) }
    var variant by rememberSaveable { mutableStateOf<String?>(null) }
    val tool = PhotoTool.entries.firstOrNull { it.key == selection }
    val back: () -> Unit = { if(tool == null) vm.back() else { selection = null; variant = null } }
    val work by vm.work.collectAsState()
    BackHandler(enabled = tool != null && work == null, onBack = back)
    val colors = StudioColors
    Column(Modifier.fillMaxSize().background(Ink)) {
        Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = back, enabled = work == null) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, tr("Back")) }
            Text(tr(tool?.title ?: "Photo Tools"), Modifier.weight(1f, fill = false),
                style = MaterialTheme.typography.titleLarge)
            if(tool == null) {
                Spacer(Modifier.width(9.dp))
                NewPhotoToolsBadge()
            }
        }
        key(selection) {
            Column(Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if(tool == null) {
                    val columns = if(LocalDensity.current.fontScale > 1.25f) 1 else 2
                    PhotoTool.entries.chunked(columns).forEach { row ->
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            row.forEach { option ->
                                Surface(onClick = { selection = option.key }, shape = PanelShape,
                                    modifier = Modifier.weight(1f), color = Panel, border = studioOutline()) {
                                    Column(Modifier.fillMaxWidth().background(studioPanelBrush()).padding(8.dp),
                                        verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        PhotoExample(option, Modifier.fillMaxWidth().aspectRatio(1f), labeled = true, compact = true)
                                        Text(tr(option.title), Modifier.padding(horizontal = 4.dp), minLines = if(columns == 2) 2 else 1,
                                            style = MaterialTheme.typography.titleSmall, color = colors.text)
                                    }
                                }
                            }
                        }
                    }
                } else {
                    Text(tr(tool.description), color = colors.muted)
                    val photo = vm.photo
                    if(photo == null) {
                        PhotoExample(tool, Modifier.fillMaxWidth().aspectRatio(1f), labeled = true)
                        Text(tr("Example"), style = MaterialTheme.typography.bodySmall, color = colors.muted)
                    } else {
                        Image(photo.asImageBitmap(), tr("Selected photo"), Modifier.fillMaxWidth().heightIn(max = 260.dp)
                            .clip(PanelShape).background(colors.field), contentScale = ContentScale.Fit)
                    }
                    OutlinedButton(onClick = choosePhoto, enabled = work == null, modifier = Modifier.fillMaxWidth()) {
                        Text(tr(if(photo == null) "Choose your photo" else "Replace photo"))
                    }
                    val rates = vm.cloudRates.filter {
                        it.kind == "image" && it.modelId.startsWith(tool.prefix) && it.ratios.isNotEmpty()
                    }
                    val selected = rates.firstOrNull { it.id == variant } ?: rates.firstOrNull()
                    if(rates.size > 1) Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(tr(if(tool == PhotoTool.UPSCALE) "Upscale amount" else "Choose a filter"),
                            style = MaterialTheme.typography.titleSmall)
                        rates.forEach { rate ->
                            ChoiceChip(rate.title, rate == selected, Modifier.fillMaxWidth()) { variant = rate.id }
                        }
                    }
                    if(selected == null) Text(tr("This tool is currently unavailable."), color = colors.muted)
                    val credits = selected?.creditPrices?.get(1)
                    GradientButton(credits?.let { "${tr("Generate")} · $it ${tr("credits")}" } ?: tr("Generate"),
                        onClick = { selected?.let { vm.preparePhotoTool(it.id) } },
                        enabled = photo != null && selected != null && work == null, icon = Icons.Rounded.Image)
                }
            }
        }
    }
}

@Composable
private fun PhotoExample(tool: PhotoTool, modifier: Modifier, labeled: Boolean, compact: Boolean = false) {
    Box(modifier.clip(RoundedCornerShape(13.dp)).background(StudioColors.field)) {
        StudioArtwork("photo-example-${tool.key}.webp", Modifier.matchParentSize(), ContentScale.FillBounds,
            description = "${tool.title} before and after example")
        if(labeled) Row(Modifier.fillMaxWidth().padding(if(compact) 4.dp else 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            listOf("Before", "After").forEach { label ->
                Text(tr(label), Modifier.background(Color(0xCC131629), RoundedCornerShape(16.dp))
                    .padding(horizontal = if(compact) 5.dp else 9.dp, vertical = 4.dp), color = Color.White,
                    style = if(compact) MaterialTheme.typography.labelSmall else MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold)
            }
        }
    }
}
