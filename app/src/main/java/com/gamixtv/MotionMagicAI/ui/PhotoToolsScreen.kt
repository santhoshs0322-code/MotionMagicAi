package com.gamixtv.MotionMagicAI.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.Screen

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
                    Text(tr("Photo Tools"), style = MaterialTheme.typography.titleLarge, color = Color.White)
                    Text(tr("Enhance and transform your photos"), style = MaterialTheme.typography.bodySmall,
                        color = Color(0xFFE9DCFF))
                }
                Icon(Icons.Rounded.ChevronRight, null, tint = Color.White)
            }
        }
    }
}

@Composable
internal fun PhotoToolsScreen(vm: MotionViewModel, choosePhoto: () -> Unit) {
    var selection by rememberSaveable { mutableStateOf<String?>(null) }
    var variant by rememberSaveable { mutableStateOf<String?>(null) }
    val tool = PhotoTool.entries.firstOrNull { it.key == selection }
    val back: () -> Unit = { if(tool == null) vm.back() else { selection = null; variant = null } }
    BackHandler(enabled = tool != null && vm.work.collectAsState().value == null, onBack = back)
    val colors = StudioColors
    Column(Modifier.fillMaxSize().background(Ink)) {
        Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = back) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, tr("Back")) }
            Text(tr(tool?.title ?: "Photo Tools"), style = MaterialTheme.typography.titleLarge)
        }
        key(selection) {
            Column(Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if(tool == null) {
                    PhotoTool.entries.forEach { option ->
                        Surface(onClick = { selection = option.key }, shape = PanelShape,
                            color = Panel, border = studioOutline()) {
                            Row(Modifier.fillMaxWidth().background(studioPanelBrush()).padding(10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                PhotoExample(option, Modifier.weight(.95f).heightIn(min = 88.dp).aspectRatio(1.35f), labeled = false)
                                Column(Modifier.weight(1f)) {
                                    Text(tr(option.title), style = MaterialTheme.typography.titleMedium)
                                    Text(tr(option.description), style = MaterialTheme.typography.bodySmall, color = colors.muted)
                                }
                                Icon(Icons.Rounded.ChevronRight, null, tint = colors.primary)
                            }
                        }
                    }
                } else {
                    Text(tr(tool.description), color = colors.muted)
                    PhotoExample(tool, Modifier.fillMaxWidth().aspectRatio(1.35f), labeled = true)
                    Text(tr("Example"), style = MaterialTheme.typography.bodySmall, color = colors.muted)
                    val rates = vm.cloudRates.filter {
                        it.kind == "image" && it.modelId.startsWith(tool.prefix) && it.ratios.isNotEmpty()
                    }
                    val selected = rates.firstOrNull { it.id == variant } ?: rates.firstOrNull()
                    if(rates.size > 1) Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        rates.forEach { rate ->
                            ChoiceChip(rate.title, rate == selected, Modifier.fillMaxWidth()) { variant = rate.id }
                        }
                    }
                    if(selected == null) Text(tr("This tool is currently unavailable."), color = colors.muted)
                    GradientButton(tr("Choose your photo"), onClick = {
                        selected?.let { rate ->
                            vm.updateImageDraft(vm.imageDraft.copy(imageModelId = rate.modelId, imageQuality = rate.size,
                                aspect = rate.ratios.first(), templateId = null, requiresReference = false))
                            vm.go(Screen.CREATE_IMAGE)
                            choosePhoto()
                        }
                    }, enabled = selected != null, icon = Icons.Rounded.Image)
                }
            }
        }
    }
}

@Composable
private fun PhotoExample(tool: PhotoTool, modifier: Modifier, labeled: Boolean) {
    Box(modifier.clip(RoundedCornerShape(13.dp)).background(StudioColors.field)) {
        StudioArtwork("photo-example-${tool.key}.webp", Modifier.matchParentSize(), ContentScale.FillBounds,
            description = "${tool.title} before and after example")
        if(labeled) Row(Modifier.fillMaxWidth().padding(10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            listOf("Before", "After").forEach { label ->
                Text(tr(label), Modifier.background(Color(0xCC131629), RoundedCornerShape(16.dp))
                    .padding(horizontal = 9.dp, vertical = 4.dp), color = Color.White, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}
