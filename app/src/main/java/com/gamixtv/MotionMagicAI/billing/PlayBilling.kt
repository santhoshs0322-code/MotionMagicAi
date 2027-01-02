package com.gamixtv.MotionMagicAI.billing

import android.app.Activity
import android.content.Context
import android.os.Handler
import android.os.Looper
import com.android.billingclient.api.BillingClient
import com.android.billingclient.api.BillingClientStateListener
import com.android.billingclient.api.BillingFlowParams
import com.android.billingclient.api.BillingResult
import com.android.billingclient.api.PendingPurchasesParams
import com.android.billingclient.api.ProductDetails
import com.android.billingclient.api.Purchase
import com.android.billingclient.api.PurchasesUpdatedListener
import com.android.billingclient.api.QueryProductDetailsParams
import com.android.billingclient.api.QueryPurchasesParams

/** Play only collects payment. The Django server verifies every token and grants credits. */
class PlayBilling(context: Context, private val onPurchased: (String, String) -> Unit, private val onMessage: (String) -> Unit) : PurchasesUpdatedListener {
    companion object {
        const val CREATOR = "motion_creator_monthly"
        // Fixed entitlement order. Localized Play prices may vary by country.
        val monthlyProducts = listOf("motion_starter_monthly", CREATOR, "motion_pro_monthly",
            "motion_studio_monthly", "motion_max_monthly")
        internal fun isDowngrade(previous: String, target: String): Boolean =
            target in monthlyProducts && monthlyProducts.indexOf(previous) > monthlyProducts.indexOf(target)

        const val LEGEND = "motion_legend_monthly"
        const val TOPUP_500 = "motion_credits_500_k7p4"
        const val PACK_2500 = "motion_pack_2500"
        const val PACK_5000 = "motion_pack_5000"
        const val PACK_10000 = "motion_pack_10000"
        const val PACK_20000 = "motion_pack_20000"
        const val MINI_80 = "motion_mini_80"
        const val MINI_200 = "motion_mini_200"
        val mainCreditPacks = setOf(PACK_2500, PACK_5000, PACK_10000, PACK_20000)
        val miniCreditPacks = setOf(MINI_80, MINI_200)
        val creditPacks = mainCreditPacks + miniCreditPacks
        val recoverableCreditPacks = creditPacks + setOf(TOPUP_500, "motion_topup_500")
        private fun type(sku: String) = if (sku in creditPacks) BillingClient.ProductType.INAPP else BillingClient.ProductType.SUBS
    }

    private val main = Handler(Looper.getMainLooper())
    private var pendingPrices: Pair<Set<String>, (Map<String, String>) -> Unit>? = null
    private var connecting = true
    private var onReady: (() -> Unit)? = null
    private val client = BillingClient.newBuilder(context.applicationContext)
        .setListener(this)
        .enablePendingPurchases(PendingPurchasesParams.newBuilder().enableOneTimeProducts().build())
        .enableAutoServiceReconnection()
        .build()

    init {
        client.startConnection(object : BillingClientStateListener {
            override fun onBillingSetupFinished(result: BillingResult) {
                main.post {
                    connecting = false
                    onReady?.invoke()
                    onReady = null
                    val pending = pendingPrices
                    pendingPrices = null
                    if(pending != null) {
                        if(result.responseCode == BillingClient.BillingResponseCode.OK) loadPrices(pending.first, pending.second)
                        else pending.second(emptyMap())
                    }
                }
            }
            override fun onBillingServiceDisconnected() = Unit // Auto reconnection handles the next request.
        })
    }

    /** Display-only prices; checkout still requests fresh, eligible product details. */
    fun loadPrices(products: Set<String>, loaded: (Map<String, String>) -> Unit) {
        val allowed = products.intersect(creditPacks)
        if(allowed.isEmpty()) { loaded(emptyMap()); return }
        if(!client.isReady && connecting) { pendingPrices = allowed to loaded; return }
        val request = QueryProductDetailsParams.newBuilder().setProductList(allowed.map {
            QueryProductDetailsParams.Product.newBuilder().setProductId(it).setProductType(BillingClient.ProductType.INAPP).build()
        }).build()
        client.queryProductDetailsAsync(request) { result, details ->
            val prices = if(result.responseCode != BillingClient.BillingResponseCode.OK) emptyMap() else
                details.productDetailsList.filter { it.productId in allowed }.mapNotNull { item ->
                    val offer = buyOffer(item)
                    offer?.formattedPrice?.takeIf { it.isNotBlank() }?.let { item.productId to it }
                }.toMap()
            main.post { loaded(prices) }
        }
    }

    private fun buyOffer(item: ProductDetails) =
        item.oneTimePurchaseOfferDetailsList.orEmpty().firstOrNull { it.rentalDetails == null && it.offerId == null }
            ?: item.oneTimePurchaseOfferDetails?.takeIf { it.rentalDetails == null && it.offerId == null }

    fun buy(activity: Activity, sku: String, accountId: String, onFinished: () -> Unit) {
        if (sku !in creditPacks) {
            onMessage("This credit pack is not available.")
            onFinished()
            return
        }
        val request = QueryProductDetailsParams.newBuilder().setProductList(listOf(
            QueryProductDetailsParams.Product.newBuilder().setProductId(sku).setProductType(type(sku)).build()
        )).build()
        client.queryProductDetailsAsync(request) { result, details ->
            activity.runOnUiThread {
                try {
                    if (result.responseCode != BillingClient.BillingResponseCode.OK) {
                        onMessage("Google Play is unavailable. Please try again.")
                        return@runOnUiThread
                    }
                    val item = details.productDetailsList.firstOrNull { it.productId == sku }
                    if (item == null) {
                        onMessage("This credit pack is not active in Google Play yet.")
                        return@runOnUiThread
                    }
                    // Credit packs use a standard outright buy, never a rental or pre-order.
                    val offer = buyOffer(item)
                    val offerToken = offer?.offerToken?.takeIf { it.isNotBlank() }
                    if(offerToken == null) {
                        onMessage("This credit pack has no available buy option in Google Play yet.")
                        return@runOnUiThread
                    }
                    val detail = BillingFlowParams.ProductDetailsParams.newBuilder().setProductDetails(item).setOfferToken(offerToken).build()
                    val params = BillingFlowParams.newBuilder().setProductDetailsParamsList(listOf(detail))
                        .setObfuscatedAccountId(accountId).build()
                    val launched = client.launchBillingFlow(activity, params)
                    if (launched.responseCode != BillingClient.BillingResponseCode.OK) {
                        onMessage("Google Play could not open payment. Please try again.")
                    }
                } finally {
                    onFinished()
                }
            }
        }
    }

    private fun monthlyOffer(item: ProductDetails) = item.subscriptionOfferDetails?.firstOrNull {
        it.basePlanId == "monthly" && it.offerId == null &&
            it.pricingPhases.pricingPhaseList.singleOrNull()?.billingPeriod == "P1M"
    }

    private fun monthlyDetails(loaded: (List<ProductDetails>) -> Unit) {
        if(connecting) { onReady = { monthlyDetails(loaded) }; return }
        val query = QueryProductDetailsParams.newBuilder().setProductList(monthlyProducts.map {
            QueryProductDetailsParams.Product.newBuilder().setProductId(it)
                .setProductType(BillingClient.ProductType.SUBS).build()
        }).build()
        client.queryProductDetailsAsync(query) { result, data ->
            main.post { loaded(if(result.responseCode == BillingClient.BillingResponseCode.OK)
                data.productDetailsList.filter { it.productId in monthlyProducts && monthlyOffer(it) != null }
                else emptyList()) }
        }
    }

    fun monthlyPrices(loaded: (Map<String,String>) -> Unit) = monthlyDetails { items ->
        loaded(items.associate { it.productId to monthlyOffer(it)!!.pricingPhases.pricingPhaseList.single().formattedPrice })
    }

    fun subscribe(activity: Activity, sku: String, shownPrice: String, previous: String, accountId: String,
                  stillCurrent: () -> Boolean, finished: () -> Unit) {
        monthlyDetails { items ->
            val item = items.firstOrNull { it.productId == sku }
            val offer = item?.let(::monthlyOffer)
            if(item == null || offer == null || offer.pricingPhases.pricingPhaseList.single().formattedPrice != shownPrice) {
                onMessage("Monthly price unavailable or changed. Refresh plans before continuing.")
                finished()
                return@monthlyDetails
            }
            val query = QueryPurchasesParams.newBuilder().setProductType(BillingClient.ProductType.SUBS).build()
            client.queryPurchasesAsync(query) { result, owned ->
                main.post {
                    try {
                        if(!stillCurrent() || activity.isFinishing || activity.isDestroyed) return@post
                        val existing = owned.filter { p -> p.products.any { it in monthlyProducts || it == LEGEND } }
                        val old = existing.singleOrNull()
                        if(result.responseCode != BillingClient.BillingResponseCode.OK ||
                            (previous.isEmpty() && existing.isNotEmpty()) ||
                            (previous.isNotEmpty() && (old == null || previous !in old.products ||
                                old.purchaseState != Purchase.PurchaseState.PURCHASED ||
                                old.accountIdentifiers?.obfuscatedAccountId != accountId || previous == sku))) {
                            onMessage("Check your current subscription in Google Play and restore purchases first.")
                            return@post
                        }
                        val detail = BillingFlowParams.ProductDetailsParams.newBuilder().setProductDetails(item)
                            .setOfferToken(offer.offerToken).build()
                        val flow = BillingFlowParams.newBuilder().setProductDetailsParamsList(listOf(detail))
                            .setObfuscatedAccountId(accountId)
                        if(old != null) flow.setSubscriptionUpdateParams(
                            BillingFlowParams.SubscriptionUpdateParams.newBuilder().setOldPurchaseToken(old.purchaseToken)
                                .setSubscriptionReplacementMode(
                                    if (isDowngrade(previous, sku))
                                        BillingFlowParams.SubscriptionUpdateParams.ReplacementMode.DEFERRED
                                    else BillingFlowParams.SubscriptionUpdateParams.ReplacementMode.CHARGE_FULL_PRICE
                                )
                                .build())
                        if(client.launchBillingFlow(activity, flow.build()).responseCode != BillingClient.BillingResponseCode.OK)
                            onMessage("Google Play could not start the subscription. Please retry.")
                    } finally { finished() }
                }
            }
        }
    }

    fun restoreMonthly(accountId: String, complete: (Boolean) -> Unit) {
        val query = QueryPurchasesParams.newBuilder().setProductType(BillingClient.ProductType.SUBS).build()
        client.queryPurchasesAsync(query) { result, purchases ->
            main.post {
                val matching = purchases.filter { p -> p.products.any { it in monthlyProducts } &&
                    p.accountIdentifiers?.obfuscatedAccountId == accountId }
                if(result.responseCode == BillingClient.BillingResponseCode.OK) matching.forEach(::deliver)
                complete(result.responseCode == BillingClient.BillingResponseCode.OK && matching.isNotEmpty())
            }
        }
    }

    /** Call after sign-in too: a completed purchase is recoverable after an app restart. */
    fun recover() {
        listOf(BillingClient.ProductType.INAPP).forEach { productType ->
            client.queryPurchasesAsync(QueryPurchasesParams.newBuilder().setProductType(productType).build()) { result, purchases ->
                if (result.responseCode == BillingClient.BillingResponseCode.OK) purchases.forEach(::deliver)
            }
        }
    }

    override fun onPurchasesUpdated(result: BillingResult, purchases: MutableList<Purchase>?) {
        when (result.responseCode) {
            BillingClient.BillingResponseCode.OK -> purchases.orEmpty().forEach(::deliver)
            BillingClient.BillingResponseCode.USER_CANCELED -> Unit
            BillingClient.BillingResponseCode.ITEM_ALREADY_OWNED -> recover()
            else -> onMessage("Google Play purchase did not finish. Please try again.")
        }
    }

    private fun deliver(purchase: Purchase) {
        if (purchase.purchaseState == Purchase.PurchaseState.PURCHASED) {
            purchase.products.forEach { onPurchased(it, purchase.purchaseToken) }
        } else if (purchase.purchaseState == Purchase.PurchaseState.PENDING) {
            onMessage("Payment is pending. Access updates after Google Play confirms it.")
        }
    }

    fun close() {
        pendingPrices = null
        onReady = null
        client.endConnection()
    }
}
