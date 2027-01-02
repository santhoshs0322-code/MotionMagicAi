package com.gamixtv.MotionMagicAI.ui

import androidx.activity.compose.LocalActivity
import com.gamixtv.MotionMagicAI.billing.PlayBilling
import com.gamixtv.MotionMagicAI.MotionViewModel
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.semantics.Role
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.launch
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import java.text.NumberFormat
import java.util.Locale
import org.json.JSONObject

internal val LocalPlan = compositionLocalOf<String?> { null }

@Composable
internal fun PlanComparison(plan: JSONObject, vm: MotionViewModel, close: () -> Unit) {
    val tiers = plan.getJSONArray("tiers").let { a -> List(a.length()) { a.getJSONObject(it) } }
    val features = plan.getJSONArray("features").let { a -> List(a.length()) { a.getJSONObject(it) } }
    val current = tiers.first { it.getString("id") == plan.getString("current") }
    val number = NumberFormat.getIntegerInstance(Locale("en", "IN"))
    val activity = LocalActivity.current
    val checkout = plan.optBoolean("play_monthly")
    val previous = plan.optString("play_product")
    val pending = plan.optString("pending_product")
    val renewalDate = if (plan.isNull("reset")) null else LocalDate.parse(plan.getString("reset"))
        .format(DateTimeFormatter.ofPattern("d MMM yyyy", Locale.getDefault()))
    fun price(tier: JSONObject): String = if(checkout && tier.getInt("price") > 0)
        vm.monthlyPrices[tier.optString("product_id")] ?: "—"
    else "₹" + number.format(tier.getInt("price"))
    LaunchedEffect(checkout) { if(checkout) vm.loadMonthlyPrices() }
    val scroll = rememberScrollState()
    var tab by rememberSaveable { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            FilledTonalIconButton(onClick = close) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Back") }
            Text("My Plan", Modifier.padding(start=10.dp), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        }
        Box(Modifier.fillMaxWidth().clip(PanelShape).background(Color(0xff181342))) {
            StudioArtwork("brand-v3-long.webp", Modifier.matchParentSize(), contentScale = ContentScale.Crop)
            Box(Modifier.matchParentSize().background(Brush.horizontalGradient(listOf(
                Color(0xff181342), Color(0xc51e1851), Color.Transparent))))
            Column(Modifier.padding(horizontal=20.dp, vertical=22.dp), verticalArrangement=Arrangement.spacedBy(4.dp)) {
                Text("✦  CURRENT PLAN", color=Color(0xffd6c1ff), style=MaterialTheme.typography.labelSmall)
                Text(current.getString("name"), color=Color.White, style=MaterialTheme.typography.headlineSmall, fontWeight=FontWeight.Bold)
                Text(if(current.getInt("price")==0) "One-time free uses" else price(current) + " / month",
                    color=Color.White, style=MaterialTheme.typography.bodySmall)
            }
        }
        if (pending.isNotBlank()) {
            val next = tiers.firstOrNull { it.optString("product_id") == pending }?.getString("name") ?: "Your new plan"
            Text("$next starts at renewal" + (renewalDate?.let { " on $it IST" } ?: "") +
                ". Your current plan and usage stay in place until then.", color = StudioColors.primary)
        }
        Row(Modifier.fillMaxWidth().selectableGroup().background(StudioColors.surface, RoundedCornerShape(18.dp)).padding(4.dp)) {
            listOf("Upgrade","Compare","Usage").forEachIndexed { i,label ->
                val selected = tab == i
                Box(Modifier.weight(1f).clip(RoundedCornerShape(14.dp))
                    .then(if(selected) Modifier.background(Brush.horizontalGradient(listOf(Color(0xff9145dd),Color(0xff5655e7)))) else Modifier)
                    .selectable(selected,role=Role.Tab,onClick={ tab = i })
                    .heightIn(min=44.dp).padding(6.dp),contentAlignment=Alignment.Center) {
                    Text(label, color=if(selected) Color.White else StudioColors.text, style=MaterialTheme.typography.labelLarge,
                        fontWeight=FontWeight.Bold, textAlign=TextAlign.Center)
                }
            }
        }
        if(tab == 0) {
            val paid = tiers.filter { it.getInt("price") > 0 }
            val recommended = paid.firstOrNull { it.getInt("price") > current.getInt("price") }
            var selectedId by rememberSaveable(current.getString("id")) {
                mutableStateOf((recommended ?: current).getString("id"))
            }
            Text("Monthly plans", style=MaterialTheme.typography.headlineSmall)
            Column(Modifier.selectableGroup(), verticalArrangement=Arrangement.spacedBy(8.dp)) {
                paid.forEach { tier ->
                    val id = tier.getString("id")
                    val selected = selectedId == id
                    val limits = tier.getJSONObject("limits")
                    Surface(shape=PanelShape, color=if(selected) StudioColors.selected else StudioColors.surface,
                        border=androidx.compose.foundation.BorderStroke(if(selected) 2.dp else 1.dp,
                            if(selected) StudioColors.primary else StudioColors.border)) {
                        Row(Modifier.fillMaxWidth().selectable(selected,role=Role.RadioButton,onClick={ selectedId=id })
                            .padding(14.dp), verticalAlignment=Alignment.CenterVertically,
                            horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                            RadioButton(selected,onClick=null)
                            Column(Modifier.weight(1f)) {
                                Text(tier.getString("name") + if(tier == current) " · Current" else "",
                                    style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)
                                Text("${limits.getInt("template_videos")} template videos · ${limits.getInt("motion_seconds")}s GenAI",
                                    style=MaterialTheme.typography.bodySmall,color=Muted)
                            }
                            Text(price(tier),fontWeight=FontWeight.Bold,color=if(selected) StudioColors.primary else StudioColors.text)
                        }
                    }
                }
            }
            Text("Each plan shares a monthly budget across tools. Actual use depends on the model.",
                color=Muted,style=MaterialTheme.typography.bodySmall)
            if(checkout) {
                val tier = paid.firstOrNull { it.getString("id") == selectedId }
                val sku = tier?.optString("product_id").orEmpty()
                val amount = vm.monthlyPrices[sku]
                val downgrade = PlayBilling.isDowngrade(previous, sku)
                val supported = !downgrade || plan.optBoolean("deferred_changes")
                val scheduled = pending.isNotBlank()
                Text(when {
                    scheduled -> "Manage your scheduled change in Google Play."
                    !supported -> "Scheduled downgrades are unavailable. Refresh your plan later."
                    tier == current -> "You already have this plan."
                    downgrade -> "No charge today. Your new plan starts and is billed at the next renewal. It renews monthly until cancelled."
                    else -> "Google Play charges the full price now. Your plan starts immediately and renews monthly until cancelled."
                }, style=MaterialTheme.typography.bodySmall)
                val label = when {
                    scheduled -> "Change scheduled"
                    !supported -> "Downgrade unavailable"
                    tier == current || sku == previous && sku.isNotEmpty() -> "Current plan"
                    amount == null -> "Price unavailable"
                    previous.isEmpty() -> "Subscribe · $amount/month"
                    downgrade -> "Downgrade at renewal · $amount/month"
                    else -> "Upgrade now · $amount/month"
                }
                ClassicAction(label, activity != null && !vm.billingBusy && !amount.isNullOrBlank() &&
                    supported && !scheduled && sku.isNotEmpty() && sku != previous && tier != current) {
                    activity?.let { vm.subscribeMonthly(it, sku, previous) }
                }
                if(paid.any { vm.monthlyPrices[it.optString("product_id")].isNullOrBlank() }) TextButton(onClick = vm::loadMonthlyPrices) { Text("Refresh Google Play prices") }
                TextButton(onClick = { vm.restoreMonthly() }) { Text("Restore purchases") }
                TextButton(onClick = {
                    val url = "https://play.google.com/store/account/subscriptions" +
                        if(previous.isEmpty()) "" else "?sku=$previous&package=${activity?.packageName}"
                    activity?.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                }) { Text("Manage or cancel in Google Play") }
                vm.billingError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            } else Text("Preview only · Checkout is disabled", Modifier.fillMaxWidth(), textAlign=TextAlign.Center, style=MaterialTheme.typography.bodySmall, color = StudioColors.text.copy(alpha=.75f))
            return@Column
        }
        if(tab == 2) {
            Column(Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(if(plan.isNull("reset")) "Free uses" else "Monthly usage", style=MaterialTheme.typography.titleMedium, fontWeight=FontWeight.Bold)
                if(!plan.isNull("reset")) {
                    val reset = LocalDate.parse(plan.getString("reset"))
                    val date = reset.format(DateTimeFormatter.ofPattern("d MMM yyyy", Locale.getDefault()))
                    Text((if(pending.isBlank() && previous.isNotBlank() && !plan.optBoolean("renewing")) "Access ends" else if(pending.isNotBlank()) "Plan changes" else "Next reset") + " · $date IST", style=MaterialTheme.typography.bodySmall)
                }
                features.forEach { feature ->
                    val key = feature.getString("key")
                    val total = current.getJSONObject("limits").getInt(key)
                    val used = feature.getInt("used")
                    val unit = feature.getString("unit").let { if(it.isEmpty()) "" else " $it" }
                    Column(Modifier.fillMaxWidth().background(StudioColors.surface, PanelShape).padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        val preview = key == "image_story_seconds"
                        Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                            Text(feature.getString("label"),Modifier.weight(1f),fontWeight=FontWeight.Bold,style=MaterialTheme.typography.bodyMedium)
                            Text(when {
                                preview -> "Preview only"
                                total == 0 -> "Not included"
                                else -> "${(total-used).coerceAtLeast(0)}$unit left"
                            },color=StudioColors.primary,style=MaterialTheme.typography.labelLarge)
                        }
                        if(!preview && total > 0) {
                            val progress = (used.toFloat()/total).coerceIn(0f,1f)
                            Box(Modifier.fillMaxWidth().height(6.dp).semantics {
                                progressBarRangeInfo = ProgressBarRangeInfo(progress, 0f..1f)
                            }.clip(RoundedCornerShape(4.dp))
                                .background(StudioColors.primary.copy(alpha=.17f))) {
                                Box(Modifier.fillMaxHeight().fillMaxWidth(progress)
                                    .background(Brush.horizontalGradient(listOf(Color(0xffac77ff),Color(0xff56c4ff)))))
                            }
                            Text("$used of $total$unit used",style=MaterialTheme.typography.bodySmall)
                        }
                    }
                }
                Text("Usage includes work in progress. Voiceover time is estimated from script length.")
            }
            return@Column
        }
        Text("Allowances are monthly and share a generation budget.", style=MaterialTheme.typography.bodySmall)
        Column(Modifier.fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val scale = LocalDensity.current.fontScale.coerceAtLeast(1f)
                val labelWidth = (138.dp * scale).coerceAtMost(maxWidth * .46f)
                val available = maxWidth - labelWidth
                val visible = (available / (90.dp * scale)).toInt().coerceIn(1, tiers.size)
                val cellWidth = available / visible
                val ordered = if(visible == tiers.size) tiers else tiers.drop(tiers.indexOf(current)) + tiers.take(tiers.indexOf(current))
                val scope = rememberCoroutineScope()
                val step = with(LocalDensity.current) { cellWidth.roundToPx() }
                Column {
                    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
                        Text("All plans",Modifier.weight(1f),style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)
                        if(visible < tiers.size) for(direction in listOf(-1,1)) {
                            IconButton(onClick = {
                                scope.launch {
                                    val next = scroll.value + direction * step
                                    scroll.animateScrollTo(when {
                                        next < -3 -> scroll.maxValue
                                        next > scroll.maxValue + 3 -> 0
                                        else -> next.coerceIn(0,scroll.maxValue)
                                    })
                                }
                            },colors=IconButtonDefaults.filledTonalIconButtonColors(containerColor=StudioColors.surface)) {
                                Icon(if(direction<0) Icons.AutoMirrored.Rounded.KeyboardArrowLeft else Icons.AutoMirrored.Rounded.KeyboardArrowRight,
                                    if(direction<0) "Previous plan" else "Next plan")
                            }
                        }
                    }
                    Column(Modifier.clip(PanelShape).background(StudioColors.surface)) {
                        for (feature in listOf(null) + features) {
                            val key = feature?.getString("key")
                            val label = feature?.getString("label") ?: "Features"
                            val unit = feature?.getString("unit")?.let { if(it.isEmpty()) "" else " $it" }.orEmpty()
                            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min)
                                .background(StudioColors.primary.copy(alpha=if(key == null) .11f else 0f))) {
                                Column(Modifier.width(labelWidth).padding(9.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(label, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.Bold)
                                    if(key == "image_story_seconds") Text("Preview only", style = MaterialTheme.typography.labelSmall)
                                }
                                Row(Modifier.weight(1f).fillMaxHeight().horizontalScroll(scroll)) {
                                    ordered.forEach { tier ->
                                        val selected = tier == current
                                        val name = tier.getString("name")
                                        val value = if(key == null) {
                                            price(tier)
                                        } else tier.getJSONObject("limits").getInt(key).let { if(it == 0) "—" else "$it$unit" }
                                        val highlighted = selected && key == null
                                        val fill = if(highlighted) Modifier.background(Brush.linearGradient(
                                            listOf(Color(0xff6539ac), Color(0xff3a327e))))
                                        else Modifier.background(StudioColors.primary.copy(alpha = if(selected) .16f else .02f))
                                        Column(Modifier.width(cellWidth).fillMaxHeight().then(fill)
                                            .semantics(mergeDescendants = true) { contentDescription = "$name, $label, $value" }
                                            .padding(4.dp), horizontalAlignment = Alignment.CenterHorizontally,
                                            verticalArrangement = Arrangement.Center) {
                                            if(key == null) Text(if(tier.getString("id") == "pro") "★ $name" else name, color = if(selected) Color.White else StudioColors.primary, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.labelLarge)
                                            Text(value, color = if(highlighted) Color.White else if(selected) StudioColors.primary else StudioColors.text,
                                                style = if(key == null) MaterialTheme.typography.titleMedium else MaterialTheme.typography.bodySmall,
                                                fontWeight = FontWeight.SemiBold)
                                            if(key == null) Text(if(tier.getInt("price")==0) "one time" else "per month",
                                                color = if(selected) Color.White else StudioColors.text, style=MaterialTheme.typography.labelSmall)
                                        }
                                    }
                                }
                            }
                            HorizontalDivider(color = StudioColors.border.copy(alpha=.45f))
                        }
                    }
                }
            }
            var notes by rememberSaveable { mutableStateOf(false) }
            TextButton(onClick={ notes = !notes }) { Text(if(notes) "Hide details" else "How limits work") }
            if(notes) {
                Text("Free uses are one-time. Paid limits reset monthly. A dash means the feature isn’t included.",
                style = MaterialTheme.typography.bodySmall)
                Text("GenAI time covers Image to Video, Text to Video and Continue Story. Voiceover seconds are estimated from script length.",
                style = MaterialTheme.typography.bodySmall)
            }

        }
    }
}
