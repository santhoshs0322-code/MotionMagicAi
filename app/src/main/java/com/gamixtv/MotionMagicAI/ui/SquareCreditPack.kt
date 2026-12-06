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
    BoxWithConstraints(modifier) {
        Surface(Modifier.fillMaxWidth().testTag("credit-pack-$sku"), color = colors.surface,
            shape = RoundedCornerShape(24.dp), border = BorderStroke(1.dp, accent.copy(alpha = if(popular) .9f else .5f))) {
            Column(Modifier.fillMaxWidth().heightIn(min = maxWidth)
                .background(Brush.linearGradient(listOf(accent.copy(alpha = .22f), Color.Transparent)))
                .padding(18.dp), verticalArrangement = Arrangement.SpaceBetween) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(tr(if(popular) "Most popular" else "One-time purchase"),
                        Modifier.weight(1f).then(if(popular) Modifier.testTag("popular-$sku") else Modifier),
                        color = if(colors.dark) accent else colors.text, fontSize = 10.sp, lineHeight = 13.sp, fontWeight = FontWeight.Bold)
                    MagicLogo(Modifier.size(25.dp))
                }
                Row(Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(tr(title), Modifier.weight(1f), color = colors.text, fontSize = 16.sp, lineHeight = 20.sp, fontWeight = FontWeight.Bold)
                    CreditCoinArtwork(accent, Modifier.size(108.dp, 52.dp))
                }
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    BasicText(count, style = MaterialTheme.typography.headlineLarge.copy(color = colors.text, fontWeight = FontWeight.Bold),
                        maxLines = 1, autoSize = TextAutoSize.StepBased(minFontSize = 26.sp, maxFontSize = 42.sp))
                    Text(tr("AI credits"), color = colors.muted, fontSize = 11.sp, lineHeight = 14.sp)
                }
                Column(Modifier.padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    HorizontalDivider(color = accent.copy(alpha = .25f))
                    Text(tr("Credits never expire"), color = colors.muted, fontSize = 11.sp, lineHeight = 14.sp)
                    BasicText(price ?: tr(if(state.loading) "Loading price\u2026" else "Not available yet"),
                        style = MaterialTheme.typography.titleLarge.copy(color = colors.text, fontWeight = FontWeight.Bold),
                        maxLines = 1, autoSize = TextAutoSize.StepBased(minFontSize = 14.sp, maxFontSize = 24.sp))
                    Button(buy, enabled = state.ready && !state.busy && price != null && state.products.any { it.first == sku },
                        modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("buy-$sku")
                            .semantics { contentDescription = buyDescription },
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = Color(0xFF18182A))) {
                        if(opening) { CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp); Spacer(Modifier.width(8.dp)) }
                        Text(if(opening) tr("Opening Play\u2026") else tr("Buy credits"), fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}

@Composable
private fun CreditCoinArtwork(accent: Color, modifier: Modifier) {
    Box(modifier, contentAlignment = Alignment.Center) {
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
        Text("M", Modifier.offset(x = 16.dp,y = (-7).dp), color = Color.White, fontSize = 25.sp, fontWeight = FontWeight.Bold)
        Text("M", Modifier.offset(x = (-19).dp,y = 7.dp), color = Color.White, fontSize = 20.sp, fontWeight = FontWeight.Bold)
    }
}
