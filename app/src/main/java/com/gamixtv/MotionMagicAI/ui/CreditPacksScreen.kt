package com.gamixtv.MotionMagicAI.ui

import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.TextAutoSize
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.*
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.Screen
import com.gamixtv.MotionMagicAI.billing.PlayBilling
import com.gamixtv.MotionMagicAI.cloud.CloudRate
import com.gamixtv.MotionMagicAI.cloud.credits
import com.gamixtv.MotionMagicAI.data.ImageModelCatalog
import com.gamixtv.MotionMagicAI.data.VideoModelCatalog
import kotlinx.coroutines.CancellationException
import org.json.JSONObject
import java.text.NumberFormat
import java.util.Currency

internal data class CreditPacksState(
    val balance: Long?, val products: List<Pair<String, Long>>, val rates: List<CloudRate>,
    val ready: Boolean = false, val loading: Boolean = false, val busy: Boolean = false,
    val openingSku: String? = null, val error: String? = null,
    val catalogStatus: String = "Loading available models\u2026",
    val prices: Map<String, String> = emptyMap(),
)

@Composable
fun PlansScreen(vm: MotionViewModel, onClose: () -> Unit = vm::back) {
    val activity = LocalActivity.current
    val account = vm.activeAccountId
    var comparison by remember(account) { mutableStateOf<JSONObject?>(null) }
    var retry by remember { mutableStateOf(0) }
    var packs by remember(account) { mutableStateOf(false) }
    var loading by remember(account) { mutableStateOf(account != null) }
    LaunchedEffect(account) {
        vm.refreshCloudCatalog()
        if(!ClassicStudio) vm.refreshBilling()
    }
    LaunchedEffect(account, packs, vm.planRevision, retry) {
        if (!com.gamixtv.MotionMagicAI.BuildConfig.VIDEO_STUDIO_HOME_PREVIEW) {
            loading = false
            return@LaunchedEffect
        }
        if (account == null || packs) return@LaunchedEffect
        loading = true
        try {
            val refreshed = vm.studioRequest(account, "GET", "/plans?usage=1")
            vm.acceptStudioPlans(account, refreshed)
            comparison = refreshed
        } catch (error: CancellationException) {
            throw error
        } catch (_: Exception) {
            comparison = null
        } finally {
            loading = false
        }
    }
    val data = comparison
    if (!packs && loading) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        return
    }
    if (ClassicStudio) {
        val mode = data?.optJSONObject("plan_mode")
        if (mode != null) PlanComparison(mode, vm, onClose)
        else Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement=Arrangement.Center,
            horizontalAlignment=Alignment.CenterHorizontally) {
            Text("Your plan is unavailable",style=MaterialTheme.typography.headlineSmall)
            TextButton(onClick={ retry++ }) { Text("Retry") }
            TextButton(onClick=onClose) { Text("Go back") }
        }
        return
    }
    val returnToPlan = {
        loading = true
        packs = false
    }
    androidx.activity.compose.BackHandler(enabled = packs) { returnToPlan() }
    CreditPacksContent(
        CreditPacksState(vm.walletCredits, vm.creditProducts, vm.cloudRates, vm.billingReady, vm.billingLoading,
            vm.billingBusy, vm.buyingProductId, vm.billingError, vm.cloudCatalogStatus, vm.creditProductPrices),
        onBuy = { sku -> if(activity == null) vm.message("Open the Android app to buy credits.") else vm.buy(activity, sku) },
        onMiniOpened = { vm.trackActivity("mini_pack_open", "credit-packs") },
        onMiniSelected = { sku -> vm.trackActivity("mini_pack_select", "mini-packs", sku) },
        onRetry = { vm.refreshBilling(force = true) }, onBack = if (packs) returnToPlan else onClose,
        onAccount = { vm.tab(Screen.PROFILE) },
        onComparePlans = data?.let { returnToPlan },
    )
}

@Composable
private fun VideoStudioComparison(data: JSONObject, onClose: () -> Unit, topUp: () -> Unit) {
    var upgrades by remember { mutableStateOf(true) }
    val back = { if (!upgrades) upgrades = true else onClose() }
    androidx.activity.compose.BackHandler { back() }
    val currency = remember { NumberFormat.getCurrencyInstance().apply { currency = Currency.getInstance("INR") } }
    val usage = data.getJSONArray("free_allowances")
    val plans = data.getJSONArray("plans")
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(18.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = back) { Icon(Icons.Rounded.ArrowBack, "Back") }
                Text("My Plan", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            }
        }
        item {
            Column(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(
                StudioColors.primary.copy(alpha = .16f), StudioColors.surface)), PanelShape).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                data.optJSONObject("credit_usage")?.let { CreditUsage(it, compact = upgrades) }
                    ?: Text("Credit breakdown unavailable")
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    GradientButton("Upgrade Plan", onClick = { upgrades = true },
                        modifier = Modifier.weight(1f).semantics { selected = upgrades }, icon = Icons.Rounded.ArrowUpward)
                    TextButton(onClick = { upgrades = false }, modifier = Modifier.semantics { selected = !upgrades }) {
                        Text("Credit usage", fontWeight = if (upgrades) FontWeight.Normal else FontWeight.Bold)
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Prefer a one-time purchase?", Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                    TextButton(onClick = topUp) { Text("Top Up") }
                }
            }
        }
        if (!upgrades) {
            item { Text("Free uses", fontWeight = FontWeight.Bold) }
            item { Text("These one-time limits are separate from credits. Counts include work in progress.", style = MaterialTheme.typography.bodySmall) }
            items(usage.length()) { index ->
                val item = usage.getJSONObject(index)
                val label = when (item.getString("id")) {
                    "template_videos" -> "Template videos"
                    "images" -> "AI images"
                    "motion_seconds" -> "GenAI video seconds"
                    else -> "Avatar videos"
                }
                val total = item.getInt("included")
                val remaining = item.getInt("remaining")
                val status = if(remaining == 0) "None left" else if(item.optBoolean("available")) "$remaining left" else "Unavailable"
                Text(label, fontWeight = FontWeight.SemiBold)
                Text("${total - remaining} of $total used · $status", style = MaterialTheme.typography.bodySmall)
                LinearProgressIndicator(progress = { (total - remaining).toFloat() / total.coerceAtLeast(1) },
                    modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
            }
        } else {
            item { Text("Compare monthly plans", fontWeight = FontWeight.Bold) }
            item { Text("Preview only. Prices may change. To buy credits today, choose Top Up.") }
            items(plans.length()) { index ->
                val plan = plans.getJSONObject(index)
                val price = currency.format(plan.getLong("monthly_price_paise") / 100.0)
                Column(Modifier.fillMaxWidth().background(StudioColors.surface, PanelShape).padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("${plan.getString("name")} · $price/month", fontWeight = FontWeight.SemiBold)
                    Text("${plan.getInt("monthly_credits")} credits/month")
                    val story = plan.getInt("image_story_max_seconds")
                    val motion = plan.getInt("motion_max_seconds")
                    Text("Max length · Image story ${story}s · GenAI ${motion}s")
                    plan.optJSONObject("estimated_outputs")?.let { counts ->
                        HorizontalDivider()
                        Text("Estimates if you spend all credits on one type", style = MaterialTheme.typography.bodySmall)
                        for ((key, label) in listOf(
                            "template_videos" to "Template videos",
                            "images" to "AI images",
                            "image_stories_at_max" to "Image stories · ${story}s each",
                            "motion_videos_at_max" to "GenAI videos · ${motion}s each",
                            "avatar_videos_15_seconds" to "Avatar videos · 15s each"
                        )) {
                            if (counts.isNull(key)) continue
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(label, Modifier.weight(1f))
                                Text(counts.getInt(key).toString(), fontWeight = FontWeight.Bold, color = StudioColors.primary)
                            }
                        }
                    }
                }
            }
            item { Text("Actual costs depend on the model and settings. Check the cost before you create.") }
        }
    }
}

@Composable
private fun CreditUsage(usage: JSONObject, compact: Boolean) {
    val numbers = remember { NumberFormat.getIntegerInstance() }
    fun count(key: String) = numbers.format(usage.getLong(key))
    val status = usage.optString("status")
    val expiry = if(usage.isNull("expires_at")) null else runCatching {
        java.time.Instant.parse(usage.getString("expires_at")).atZone(java.time.ZoneId.systemDefault())
            .format(java.time.format.DateTimeFormatter.ofLocalizedDate(java.time.format.FormatStyle.MEDIUM))
    }.getOrNull()
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(listOf(usage.getString("plan"), status).filter { it.isNotBlank() }.joinToString(" · "),
            fontWeight = FontWeight.Bold, color = StudioColors.primary)
        Text("${count("available")} credits available", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
        if (compact) return@Column
        if(expiry != null) Text("Billing period ends $expiry")
        if(usage.has("monthly_granted")) {
            Text("${count("monthly_used")} of ${count("monthly_granted")} monthly credits used")
            LinearProgressIndicator(
                progress = { (usage.getLong("monthly_used").toFloat() / usage.getLong("monthly_granted").coerceAtLeast(1)).coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth()
            )
            Text("${count("monthly_reserved")} monthly credits on hold", style = MaterialTheme.typography.bodySmall)
        }
        for((label, key) in listOf("Monthly credits left" to "monthly", "Free credits left" to "free", "Top-up credits left" to "purchased")) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(label)
                Text(count(key), fontWeight = FontWeight.Bold)
            }
        }
        Text("${count("reserved")} credits on hold for work in progress. Your available balance already excludes them.",
            style = MaterialTheme.typography.bodySmall)
        Text("We use monthly credits first, then free credits, then top-ups.", style = MaterialTheme.typography.bodySmall)
        HorizontalDivider()
    }
}

private data class PackColors(val start: Color, val end: Color, val accent: Color, val buttonStart: Color, val buttonEnd: Color)
private fun packColors(sku: String, dark: Boolean): PackColors {
    val accent = when(sku) {
        PlayBilling.PACK_2500 -> Color(0xFFB66AF2)
        PlayBilling.PACK_5000 -> Color(0xFF559CFF)
        PlayBilling.PACK_10000 -> Color(0xFFFFCD65)
        else -> Color(0xFF9F8BFF)
    }
    val start = if(dark) Color(0xFF11162A) else Color(0xFFFFFFFF)
    val end = if(dark) Color(0xFF191F36) else Color(0xFFF1EDFA)
    return PackColors(start, end, accent, Color(0xFFD688FF), Color(0xFFB66AF2))
}

@Composable
internal fun CreditPacksContent(state: CreditPacksState, onBuy: (String) -> Unit, onRetry: () -> Unit,
    onBack: () -> Unit, onAccount: () -> Unit = {}, onMiniOpened: () -> Unit = {}, onMiniSelected: (String) -> Unit = {},
    onComparePlans: (() -> Unit)? = null) {
    val colors = StudioColors
    val products = remember(state.products) { state.products.filter { it.first in PlayBilling.mainCreditPacks }.sortedBy { it.second } }
    val models = remember(state.rates) { state.rates.groupBy { it.modelId }.values.toList() }
    var showCosts by rememberSaveable { mutableStateOf(false) }
    var showMini by rememberSaveable { mutableStateOf(false) }
    val packColumns = if(LocalConfiguration.current.screenWidthDp < 340 || LocalConfiguration.current.fontScale > 1.3f) 1 else 2
    val page = colors.background
    LazyColumn(Modifier.fillMaxSize().background(page).testTag("credit-packs-page"),
        contentPadding = PaddingValues(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { CreditShopHeader(onBack, onAccount) }
        item { CreditBalanceBanner(state.balance, Modifier.padding(horizontal = 14.dp)) }
        if(onComparePlans != null) item {
            OutlinedButton(onClick = onComparePlans, modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp)) {
                Text("My Plan & Usage")
            }
        }
        item {
            Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(tr("Choose a Credit Pack"), color = colors.text, fontSize = 21.sp, fontWeight = FontWeight.Bold, letterSpacing = (-.5).sp)
                Text(tr("More credits. More possibilities."), color = colors.muted, fontSize = 13.sp)
            }
        }
        item {
            OutlinedButton(onClick = { showMini = true; onMiniOpened() }, enabled = !state.busy,
                modifier = Modifier.padding(horizontal = 18.dp).testTag("explore-mini-packs"), shape = RoundedCornerShape(24.dp)) {
                Icon(Icons.Rounded.AutoAwesome, null, Modifier.size(16.dp)); Spacer(Modifier.width(7.dp)); Text(tr("Explore Mini Packs"))
            }
        }
        items(products.chunked(packColumns), key = { it.first().first }) { row ->
            Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                row.forEach { (sku, amount) -> CreditPackTile(sku, amount, state, Modifier.weight(1f)) { onBuy(sku) } }
                if(row.size == 1 && packColumns == 2) Spacer(Modifier.weight(1f))
            }
        }
        if(state.loading && products.isEmpty()) item {
            Row(Modifier.padding(18.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp, color = colors.primary)
                Text(tr("Loading credit packs\u2026"), color = colors.muted, fontSize = 12.sp)
            }
        }
        state.error?.let { error -> item {
            Surface(Modifier.padding(horizontal = 16.dp), color = colors.surface, shape = RoundedCornerShape(18.dp),
                border = BorderStroke(1.dp, colors.error.copy(alpha = .4f))) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(error, color = colors.text, fontSize = 13.sp)
                    OutlinedButton(onRetry, enabled = !state.loading, modifier = Modifier.testTag("credit-packs-retry")) {
                        Icon(Icons.Rounded.Refresh, null, Modifier.size(17.dp)); Spacer(Modifier.width(7.dp)); Text(tr("Try again"))
                    }
                }
            }
        } }
        if(state.ready && products.isEmpty() && !state.loading) item {
            Surface(Modifier.fillMaxWidth().padding(horizontal = 16.dp), color = colors.surface, shape = RoundedCornerShape(18.dp), border = BorderStroke(1.dp, colors.border)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Credit packs are currently unavailable.", color = colors.text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                    Text("We couldn't find any available packs. Refresh the list or try again later.", color = colors.muted, fontSize = 12.sp)
                    OutlinedButton(onRetry, modifier = Modifier.testTag("credit-packs-empty-retry")) {
                        Icon(Icons.Rounded.Refresh, null, Modifier.size(17.dp)); Spacer(Modifier.width(7.dp)); Text(tr("Refresh packs"))
                    }
                }
            }
        }
        item {
            TextButton(onRetry, enabled = !state.loading && !state.busy,
                modifier = Modifier.padding(horizontal = 16.dp).testTag("restore-purchases")) {
                Icon(Icons.Rounded.Restore, null, Modifier.size(17.dp))
                Spacer(Modifier.width(7.dp))
                Text(tr("Restore purchases"))
            }
        }
        item { CreditTrustStrip() }
        item {
            Column(Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("One-time purchases. Credits never expire. Google Play confirms the final price before payment.",
                    color = colors.muted, fontSize = 11.sp, lineHeight = 17.sp)
                TextButton(onClick = { showCosts = !showCosts }, modifier = Modifier.testTag("credit-cost-toggle")) {
                    Text(if(showCosts) "Hide model credit costs" else "View model credit costs", color = colors.primary)
                    Icon(if(showCosts) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore, null)
                }
            }
        }
        if(showCosts) {
            item { Text(tr("Available AI models"), Modifier.padding(horizontal = 18.dp), color = colors.text, fontSize = 20.sp, fontWeight = FontWeight.Bold) }
            if(models.isEmpty()) item { Text(state.catalogStatus, Modifier.padding(horizontal = 18.dp), color = colors.muted, fontSize = 12.sp) }
            items(models, key = { it.first().modelId }) { variants -> Box(Modifier.padding(horizontal = 16.dp)) { ModelCreditCard(variants) } }
            item { Text("Model, resolution, duration and sound determine the final quote. Review it before Create.", Modifier.padding(horizontal = 18.dp), color = colors.muted, fontSize = 12.sp) }
        }
    }
    if(showMini) MiniPackDialog(state, { showMini = false }) { sku -> onMiniSelected(sku); showMini = false; onBuy(sku) }
}

@Composable
private fun CreditShopHeader(back: () -> Unit, account: () -> Unit) {
    val colors = StudioColors
    Row(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 6.dp).heightIn(min = 48.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        IconButton(back, Modifier.size(44.dp).background(colors.primary.copy(alpha = .09f), CircleShape)) {
            Icon(Icons.Rounded.ArrowBack, "Back to studio", tint = colors.text, modifier = Modifier.size(22.dp))
        }
        MagicLogo(Modifier.size(30.dp))
        Text("MotionMagic AI", Modifier.weight(1f), color = colors.text, fontWeight = FontWeight.Bold,
            fontSize = 13.sp, letterSpacing = (-.5).sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Surface(onClick = account, shape = CircleShape, color = colors.primary.copy(alpha = .12f),
            border = BorderStroke(1.dp, colors.primary.copy(alpha = .45f)), modifier = Modifier.testTag("credit-shop-account")) {
            Row(Modifier.heightIn(min = 44.dp).padding(horizontal = 10.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                Icon(Icons.Rounded.AccountCircle, null, Modifier.size(18.dp), tint = colors.primary)
                Text(tr("My Account"), color = colors.text, fontSize = 10.sp, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

@Composable
private fun CreditStudioHero() {
    Column(Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 6.dp).testTag("credit-shop-hero"), verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Text("Create something great.", color = StudioColors.text, fontSize = 27.sp, lineHeight = 33.sp, fontWeight = FontWeight.Bold)
        Text("Pick your credits. Make it yours.", color = StudioColors.muted, fontSize = 14.sp)
    }
}

@Composable
private fun CreditBalanceBanner(balance: Long?, modifier: Modifier = Modifier) {
    val colors = StudioColors
    Surface(modifier, color = colors.surface, shape = PanelShape, border = BorderStroke(1.dp, colors.border)) {
        Row(Modifier.fillMaxWidth().padding(18.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Icons.Rounded.Bolt, null, tint = Color(0xFFFFCD65), modifier = Modifier.size(32.dp))
            BasicText(balance?.let { "%,d".format(it) } ?: "…", Modifier.weight(1f).testTag("pricing-credit-balance"),
                style = MaterialTheme.typography.headlineMedium.copy(color = colors.text, fontWeight = FontWeight.Bold),
                maxLines = 1, autoSize = TextAutoSize.StepBased(minFontSize = 14.sp, maxFontSize = 30.sp))
            Text(tr("Your balance"), color = colors.muted, fontSize = 13.sp)
        }
    }
}

@Composable
private fun CreditPackCard(sku: String, amount: Long, price: String?, enabled: Boolean, opening: Boolean, modifier: Modifier, buy: () -> Unit) {
    val colors = StudioColors
    val popular = sku == PlayBilling.PACK_10000
    val count = "%,d".format(amount)
    val title = when(sku) { PlayBilling.PACK_2500 -> "Creator"; PlayBilling.PACK_5000 -> "Pro"; PlayBilling.PACK_10000 -> "Studio"; else -> "Ultimate" }
    val stacked = LocalConfiguration.current.fontScale > 1.2f || LocalConfiguration.current.screenWidthDp < 340
    Surface(modifier.testTag("credit-pack-$sku"), color = if(popular) colors.selected else colors.surface,
        shape = RoundedCornerShape(20.dp), border = BorderStroke(1.dp, if(popular) colors.primary else colors.border)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(title + " Pack", Modifier.weight(1f), color = colors.muted, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                if(popular) Surface(Modifier.testTag("popular-$sku"), color = colors.primary, shape = CircleShape) {
                    Text(tr("Most popular"), Modifier.padding(horizontal = 9.dp, vertical = 5.dp),
                        color = if(colors.dark) Color(0xFF19132E) else Color.White, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                }
            }
            @Composable fun PackAmount(modifier: Modifier) {
                Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                        BasicText(count, style = MaterialTheme.typography.headlineMedium.copy(color = colors.text, fontWeight = FontWeight.Bold), maxLines = 1,
                            autoSize = TextAutoSize.StepBased(minFontSize = 18.sp, maxFontSize = 28.sp))
                        Text(tr("credits"), color = colors.muted, fontSize = 11.sp)
                    }
                    Text(tr("Never expires"), color = colors.muted, fontSize = 11.sp)
                }
            }
            @Composable fun PurchaseButton(modifier: Modifier) {
                Button(buy, enabled = enabled && price != null, shape = RoundedCornerShape(13.dp),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 10.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = colors.primary, contentColor = if(colors.dark) Color(0xFF19132E) else Color.White),
                    modifier = modifier.heightIn(min = 48.dp).testTag("buy-$sku").semantics { contentDescription = "Buy $count credits" }) {
                    if(opening) { CircularProgressIndicator(Modifier.size(14.dp), strokeWidth = 2.dp, color = colors.primary); Spacer(Modifier.width(6.dp)) }
                    Text(if(opening) "Opening Play…" else price ?: "Loading price…", fontSize = 13.sp, fontWeight = FontWeight.Bold)
                }
            }
            if(stacked) { PackAmount(Modifier.fillMaxWidth()); PurchaseButton(Modifier.fillMaxWidth()) }
            else Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                PackAmount(Modifier.weight(1f)); PurchaseButton(Modifier)
            }
        }
    }
}

@Composable
private fun CreditTrustStrip() {
    val dark = StudioColors.dark
    Surface(Modifier.padding(horizontal = 14.dp), color = StudioColors.surface,
        shape = RoundedCornerShape(18.dp), border = BorderStroke(1.dp, StudioColors.primary.copy(alpha=.2f))) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 13.dp), verticalAlignment = Alignment.CenterVertically) {
            listOf(Triple(Icons.Rounded.Bolt, "Instant\naccess", Color(0xFFFFD03C)),
                Triple(Icons.Rounded.VerifiedUser, "Verified\npurchases", Color(0xFFD688FF)),
                Triple(Icons.Rounded.PlayArrow, "Payments via\nGoogle Play", Color(0xFF41D7B1)),
                Triple(Icons.Rounded.AllInclusive, "Never\nexpires", Color(0xFF9F8BFF))).forEachIndexed { index, (icon, label, accent) ->
                if(index > 0) Box(Modifier.width(1.dp).height(26.dp).background(StudioColors.primary.copy(alpha=.23f)))
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Icon(icon, null, Modifier.size(21.dp), tint = accent)
                    Text(label, color = StudioColors.text, fontSize = 8.sp, lineHeight = 11.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                }
            }
        }
    }
}

@Composable
private fun CreditShopFooter() {
    val colors = StudioColors
    Box(Modifier.fillMaxWidth().height(85.dp).drawBehind {
        for(side in 0..1) for(i in 0..2) {
            val path=Path().apply {
                moveTo(if(side==0) 0f else size.width, size.height*(.12f+i*.12f))
                cubicTo(size.width*(if(side==0) .22f else .78f), size.height*.4f,
                    size.width*(if(side==0) .1f else .9f), size.height*.95f, size.width*.5f, size.height*1.1f)
            }
            drawPath(path, if(side==0) Color(0xFFB66AF2).copy(alpha=.45f-i*.1f) else Color(0xFF559CFF).copy(alpha=.45f-i*.1f),
                style=androidx.compose.ui.graphics.drawscope.Stroke(width=6.dp.toPx()-i*1.dp.toPx()))
        }
    }, contentAlignment = Alignment.Center) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            MagicLogo(Modifier.size(39.dp))
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("MotionMagic AI", color = colors.text, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Text("Create more. Imagine more.", color = colors.muted, fontSize = 10.sp)
            }
        }
    }
}

@Composable
private fun ModelCreditCard(variants: List<CloudRate>) {
    val colors = StudioColors
    val cheapest = variants.minBy { it.minimumPricePaise }
    val image = cheapest.kind == "image"
    val title = if(image) ImageModelCatalog.models.firstOrNull { it.id == cheapest.modelId }?.title
        else VideoModelCatalog.models.firstOrNull { it.id == cheapest.modelId }?.title
    val palette = packColors(if(image) PlayBilling.PACK_20000 else PlayBilling.PACK_2500, colors.dark)
    val accent = if(colors.dark) palette.accent else colors.primary
    Surface(color = palette.start, shape = RoundedCornerShape(20.dp), border = BorderStroke(1.dp, palette.accent.copy(alpha = .3f))) {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Surface(color = palette.accent.copy(alpha = .12f), shape = RoundedCornerShape(11.dp)) {
                    Icon(if(image) Icons.Rounded.Image else Icons.Rounded.SmartDisplay, null, Modifier.padding(9.dp).size(19.dp), tint = accent)
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(title ?: cheapest.title,
                        color = colors.text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                    Text(variants.map { it.size.uppercase() }.distinct().joinToString(" · "), color = colors.muted, fontSize = 11.sp)
                }
            }
            Text("From ${credits(cheapest.minimumPricePaise)} ${if(image) "per image" else "per ${cheapest.minimumUnits}s video"}",
                color = accent, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
        }
    }
}
