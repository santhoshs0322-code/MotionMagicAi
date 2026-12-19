package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.billing.PlayBilling

@Composable
internal fun SquareCreditPack(sku: String, amount: Long, state: CreditPacksState, modifier: Modifier, buy: () -> Unit) {
    val colors = StudioColors
    val popular = sku == PlayBilling.PACK_10000
    val accent = when(sku) {
        PlayBilling.PACK_5000 -> Color(0xFF72A9FF)
        PlayBilling.PACK_10000 -> Color(0xFFE8BD78)
        PlayBilling.PACK_20000 -> Color(0xFF5CD9C5)
        else -> Color(0xFFBE83FF)
    }
    val title = when(sku) { PlayBilling.PACK_2500 -> "Creator"; PlayBilling.PACK_5000 -> "Pro"; PlayBilling.PACK_10000 -> "Studio"; else -> "Ultimate" }
    val count = java.text.NumberFormat.getIntegerInstance().format(amount)
    val price = state.prices[sku]
    val opening = state.openingSku == sku
    val buyDescription = tr("Buy credits")+": "+count
    Box(modifier) {
        Surface(Modifier.fillMaxWidth().testTag("credit-pack-$sku"), color = colors.surface,
            shape = RoundedCornerShape(18.dp), border = BorderStroke(1.dp, accent.copy(alpha = if(popular) .9f else .5f))) {
            Column(Modifier.fillMaxWidth()
                .background(Brush.linearGradient(listOf(accent.copy(alpha = .15f), Color.Transparent)))
                .padding(10.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(tr(if(popular) "Most popular" else "One-time purchase"),
                        Modifier.weight(1f).then(if(popular) Modifier.testTag("popular-$sku") else Modifier),
                        color = if(colors.dark) accent else colors.text, fontSize = 9.sp, lineHeight = 12.sp, fontWeight = FontWeight.Bold)
                }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(tr(title), Modifier.weight(1f), color = colors.text, fontSize = 13.sp, lineHeight = 17.sp, fontWeight = FontWeight.Bold)
                    CreditCoinArtwork(accent, Modifier.size(48.dp, 28.dp))
                }
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    BasicText(count, style = MaterialTheme.typography.headlineLarge.copy(color = colors.text, fontWeight = FontWeight.Bold),
                        maxLines = 1, autoSize = TextAutoSize.StepBased(minFontSize = 20.sp, maxFontSize = 28.sp))
                    Text(tr("AI credits"), color = colors.muted, fontSize = 11.sp, lineHeight = 14.sp)
                }
                Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Text(tr("Credits never expire"), color = colors.muted, fontSize = 11.sp, lineHeight = 14.sp)
                    val purchasable = state.ready && !state.busy && price != null && state.products.any { it.first == sku }
                    Button(buy, enabled = purchasable,
                        modifier = Modifier.fillMaxWidth().heightIn(min = 44.dp).testTag("buy-$sku")
                            .studioAction(RoundedCornerShape(12.dp), purchasable)
                            .semantics { contentDescription = buyDescription },
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent, disabledContainerColor = Color.Transparent,
                            contentColor = Color.White, disabledContentColor = colors.muted)) {
                        if(opening) { CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp); Spacer(Modifier.width(8.dp)) }
                        BasicText(if(opening) tr("Opening Play\u2026") else price ?: tr(if(state.loading) "Loading price\u2026" else "Not available yet"),
                            style = MaterialTheme.typography.labelLarge.copy(color = LocalContentColor.current, fontWeight = FontWeight.Bold),
                            maxLines = 1, autoSize = TextAutoSize.StepBased(minFontSize = 11.sp, maxFontSize = 14.sp))
                    }
                }
            }
        }
    }
}

@Composable
private fun CreditCoinArtwork(accent: Color, modifier: Modifier) {
    val fontScale = LocalDensity.current.fontScale
    Box(modifier.clearAndSetSemantics {}, contentAlignment = Alignment.Center) {
        Canvas(Modifier.matchParentSize()) {
            for((x,y,r) in listOf(Triple(.32f,.58f,.30f), Triple(.65f,.40f,.36f))) {
                val center = Offset(size.width*x,size.height*y)
                val radius = size.height*r
                drawCircle(accent.copy(alpha = .3f), radius, center+Offset(0f,8.dp.toPx()))
                drawCircle(accent.copy(alpha = .6f), radius, center+Offset(0f,4.dp.toPx()))
                drawCircle(Brush.linearGradient(listOf(accent,accent.copy(alpha = .55f))),radius,center)
                drawCircle(Color.White.copy(alpha = .45f),radius,center,style = androidx.compose.ui.graphics.drawscope.Stroke(1.5.dp.toPx()))
                drawCircle(Color.White.copy(alpha = .15f),radius*.8f,center,style = androidx.compose.ui.graphics.drawscope.Stroke(2.dp.toPx()))
            }
        }
        Text("M", Modifier.offset(x = 8.dp,y = (-4).dp), color = Color.White, fontSize = (16 / fontScale).sp, fontWeight = FontWeight.Bold)
        Text("M", Modifier.offset(x = (-10).dp,y = 4.dp), color = Color.White, fontSize = (12 / fontScale).sp, fontWeight = FontWeight.Bold)
    }
}
