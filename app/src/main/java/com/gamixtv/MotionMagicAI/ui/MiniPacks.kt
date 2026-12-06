package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.gamixtv.MotionMagicAI.billing.PlayBilling

@Composable
internal fun CreditPackTile(sku: String, amount: Long, state: CreditPacksState, modifier: Modifier = Modifier,
    buy: () -> Unit) {
    val colors = StudioColors
    val mini = sku in PlayBilling.miniCreditPacks
    if(!mini) {
        SquareCreditPack(sku, amount, state, modifier, buy)
        return
    }
    val popular = sku == PlayBilling.PACK_10000
    val accent = if(sku in setOf(PlayBilling.MINI_200, PlayBilling.PACK_5000, PlayBilling.PACK_20000)) Color(0xFF64C7FF) else colors.primary
    val title = when(sku) {
        PlayBilling.MINI_80 -> "Image Mini"; PlayBilling.MINI_200 -> "Image Plus"
        PlayBilling.PACK_2500 -> "Creator"; PlayBilling.PACK_5000 -> "Pro"
        PlayBilling.PACK_10000 -> "Studio"; else -> "Ultimate"
    }
    val count = java.text.NumberFormat.getIntegerInstance().format(amount)
    val buyDescription = tr("Buy credits")+": "+count
    val price = state.prices[sku]
    val opening = state.openingSku == sku
    Surface(modifier.testTag("credit-pack-$sku"), color = colors.surface, shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, if(popular) colors.primary else accent.copy(alpha = .4f))) {
        Column(Modifier.background(Brush.linearGradient(listOf(accent.copy(alpha = .12f), Color.Transparent)))
            .padding(14.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
            if(!mini) Box(Modifier.height(28.dp).fillMaxWidth()) {
                if(popular) Text(tr("Most popular"), Modifier.align(Alignment.CenterEnd).testTag("popular-$sku"),
                    color = colors.primary, fontSize = 10.sp, lineHeight = 12.sp, maxLines = 2, fontWeight = FontWeight.Bold)
            }
            Icon(Icons.Rounded.Image, null, Modifier.size(25.dp), tint = accent)
            Text(tr(title), color = colors.text, fontSize = 14.sp, fontWeight = FontWeight.Bold)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.Bolt, null, Modifier.size(20.dp), tint = accent)
                BoxWithConstraints(Modifier.weight(1f)) {
                    val fit = maxWidth.value / (count.length * .75f * LocalDensity.current.fontScale)
                    val size = minOf(if(mini) 30f else 26f, fit)
                    Text(count, Modifier.fillMaxWidth(), color = colors.text, fontSize = size.sp, lineHeight = (size * 1.4f).sp,
                        maxLines = 1, fontWeight = FontWeight.Bold)
                }
            }
            Text(tr("credits"), color = colors.muted, fontSize = 11.sp)
            if(mini) Text(tr(if(amount == 80L) "A small creative boost" else "Room to explore more"), color = colors.muted, fontSize = 10.sp)
            Button(onClick = buy, enabled = state.ready && !state.busy && price != null && state.products.any { it.first == sku },
                modifier = Modifier.fillMaxWidth().heightIn(min = 46.dp).testTag("buy-$sku")
                    .semantics { contentDescription = buyDescription }, shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = Color(0xFF10132B)),
                contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp)) {
                if(opening) {
                    CircularProgressIndicator(Modifier.size(15.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.width(4.dp))
                    Text("Opening Play…", fontSize = 10.sp)
                }
                else Text(if(mini && price != null) tr("Get credits")+" \u00b7 "+price else price ?: tr(if(state.loading) "Loading price\u2026" else "Not available yet"), fontSize = 12.sp, fontWeight = FontWeight.Bold)
            }
            Text(tr("Credits never expire"), color = colors.muted, fontSize = 10.sp)
        }
    }
}

@Composable
internal fun MiniPackDialog(state: CreditPacksState, close: () -> Unit, buy: (String) -> Unit) {
    val colors = StudioColors
    val narrow = LocalConfiguration.current.screenWidthDp < 340 || LocalConfiguration.current.fontScale > 1.3f
    Dialog(onDismissRequest = close, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.widthIn(max = 560.dp).fillMaxWidth().padding(18.dp).testTag("mini-packs-dialog"),
            color = colors.surface, shape = RoundedCornerShape(26.dp), border = BorderStroke(1.dp, colors.primary.copy(alpha = .5f))) {
            Column(Modifier.verticalScroll(rememberScrollState()).padding(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(tr("A little creative boost"), Modifier.weight(1f), color = colors.text, fontSize = 21.sp, fontWeight = FontWeight.Bold)
                    IconButton(close, Modifier.testTag("close-mini-packs")) { Icon(Icons.Rounded.Close, "Close", tint = colors.muted) }
                }
                Text(tr("Small packs for your next image."), color = colors.muted, fontSize = 13.sp)
                val rows = listOf(PlayBilling.MINI_80 to 80L, PlayBilling.MINI_200 to 200L)
                if(narrow) Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    rows.forEach { (sku, amount) -> CreditPackTile(sku, amount, state, Modifier.fillMaxWidth()) { buy(sku) } }
                } else Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    rows.forEach { (sku, amount) -> CreditPackTile(sku, amount, state, Modifier.weight(1f)) { buy(sku) } }
                }
                Text(tr("Ideal for images. Credits also work for videos."), color = colors.text, fontSize = 12.sp)
                Text(tr("Video creation requires enough credits for the selected model."), color = colors.muted, fontSize = 11.sp)
                Text(tr("One-time purchase")+" · "+tr("Credits never expire"), color = colors.primary, fontSize = 11.sp)
            }
        }
    }
}
