package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.cloud.CloudRate
import com.gamixtv.MotionMagicAI.data.CreationDraft
import java.text.NumberFormat

@Composable
internal fun PricedImageModelPicker(
    rates: List<CloudRate>,
    draft: CreationDraft,
    onDismiss: () -> Unit,
    onSelect: (CloudRate) -> Unit,
) {
    val colors = StudioColors
    val models = rates.filter { it.kind == "image" && it.ratios.isNotEmpty() }
        .groupBy { it.modelId }
        .values.map { variants -> variants.firstOrNull { it.size == draft.imageQuality } ?: variants.first() }
    val generators = models.filterNot { it.modelId.startsWith("photo-") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = colors.background,
        title = {
            Column {
                Text(tr("Choose AI model"))
                Text(tr("Estimated credits"), style = MaterialTheme.typography.bodySmall, color = colors.muted)
            }
        },
        text = {
            Column(Modifier.fillMaxWidth().heightIn(max = (LocalConfiguration.current.screenHeightDp * .57f).dp)
                .verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                generators.forEach { rate ->
                    PricedModelRow(rate.title.replace(Regex("\\s+(720p|1080p|1K|2K)$"), ""), rate,
                        rate.modelId == draft.imageModelId, onSelect)
                }
                if(generators.isNotEmpty()) HorizontalDivider(Modifier.padding(vertical = 4.dp), color = colors.border)
                Text(tr("Photo Tools"), color = colors.text, style = MaterialTheme.typography.titleMedium)
                PhotoTool.entries.forEach { tool ->
                    val variants = models.filter { it.modelId.startsWith(tool.prefix) }
                    if(variants.isEmpty()) PricedModelRow(tr(tool.title), null, false, onSelect)
                    else variants.forEach { rate ->
                        PricedModelRow(if(variants.size == 1) tr(tool.title) else rate.title, rate,
                            rate.modelId == draft.imageModelId, onSelect)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text(tr("Close")) } },
    )
}

@Composable
private fun PricedModelRow(title: String, rate: CloudRate?, current: Boolean, onSelect: (CloudRate) -> Unit) {
    val colors = StudioColors
    val price = rate?.creditPrices?.get(1)
    // Compare the actual estimate for the resolution this row selects.
    val tone = when {
        price == null -> colors.border
        price <= 15L -> Color(0xFF2C9C78)
        price <= 40L -> Color(0xFF5184D9)
        else -> Color(0xFFBD843A)
    }
    val edge = lerp(colors.surface, tone, if(colors.dark) .28f else .16f)
    val badge = when {
        rate == null -> tr("Unavailable")
        price == null -> tr("Estimate unavailable")
        else -> "${NumberFormat.getIntegerInstance().format(price)} ${tr("credits")}"
    }
    Surface(onClick = { if(rate != null) onSelect(rate) }, enabled = rate != null,
        shape = RoundedCornerShape(14.dp), color = colors.surface, border = studioOutline(current),
        modifier = Modifier.fillMaxWidth().testTag("model-option-$title").semantics { selected = current }) {
        Row(Modifier.fillMaxWidth().background(Brush.horizontalGradient(
            0f to colors.surface, .55f to colors.surface, 1f to edge)).padding(10.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(if(current) Icons.Rounded.CheckCircle else Icons.Rounded.Image, null,
                modifier = Modifier.size(17.dp), tint = if(current) colors.primary else colors.muted)
            Column(Modifier.weight(1f)) {
                Text(title, color = if(rate != null) colors.text else colors.muted, style = MaterialTheme.typography.titleSmall)
                if(rate != null && !rate.modelId.startsWith("photo-")) {
                    Text(rate.size.uppercase(), color = colors.muted, style = MaterialTheme.typography.bodySmall)
                }
            }
            Surface(color = colors.background.copy(alpha = .72f), shape = RoundedCornerShape(12.dp)) {
                Text(badge, Modifier.widthIn(max = 98.dp).padding(horizontal = 7.dp, vertical = 5.dp),
                    style = MaterialTheme.typography.labelSmall, color = if(rate != null) colors.text else colors.muted)
            }
        }
    }
}
