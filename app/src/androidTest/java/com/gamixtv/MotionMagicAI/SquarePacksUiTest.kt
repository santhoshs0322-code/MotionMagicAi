package com.gamixtv.MotionMagicAI

import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.unit.Density
import com.gamixtv.MotionMagicAI.billing.PlayBilling
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.data.UiLanguage
import com.gamixtv.MotionMagicAI.ui.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import kotlin.math.abs

class SquarePacksUiTest {
    @get:Rule val ui = createComposeRule()
    private val products = listOf(PlayBilling.PACK_2500 to 2500L, PlayBilling.PACK_5000 to 5000L,
        PlayBilling.PACK_10000 to 10000L, PlayBilling.PACK_20000 to 20000L)

    @Test fun compactCardsUseTwoColumnsAndKeepPurchaseIdentity() {
        var bought: String? = null
        ui.setContent { MotionTheme(ThemeMode.DARK) {
            CreditPacksContent(CreditPacksState(300,products,emptyList(),ready=true,
                prices=products.associate { it.first to "US$19.99" }),{ bought=it },{},{})
        } }
        val card = ui.onNodeWithTag("credit-pack-${PlayBilling.PACK_2500}").performScrollTo().fetchSemanticsNode().boundsInRoot
        val next = ui.onNodeWithTag("credit-pack-${PlayBilling.PACK_5000}").fetchSemanticsNode().boundsInRoot
        assertTrue("Two packs share the row", abs(card.top-next.top)<4f && next.left>card.left)
        assertTrue("Compact row stays below 300dp",card.height<300f*androidx.test.platform.app.InstrumentationRegistry.getInstrumentation().targetContext.resources.displayMetrics.density)
        ui.onNodeWithTag("buy-${PlayBilling.PACK_2500}").performScrollTo().assertIsEnabled().performClick()
        assertEquals(PlayBilling.PACK_2500,bought)
        val instrumentation=androidx.test.platform.app.InstrumentationRegistry.getInstrumentation()
        ui.waitForIdle()
        val image=ui.onNodeWithTag("credit-packs-page").captureToImage().asAndroidBitmap()
        java.io.File(instrumentation.targetContext.filesDir,"compact-pricing.png").outputStream().use { image.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it) }
        image.recycle()
        ui.onNodeWithTag("credit-packs-page").performScrollToNode(hasTestTag("popular-${PlayBilling.PACK_10000}"))
        ui.onNodeWithTag("popular-${PlayBilling.PACK_10000}").assertIsDisplayed()
    }

    @Test fun restorePurchasesRetriesWithoutOpeningANewPurchase() {
        var retries = 0
        var purchases = 0
        ui.setContent { MotionTheme(ThemeMode.DARK) {
            CreditPacksContent(CreditPacksState(300,products,emptyList(),ready=true),
                { purchases++ }, { retries++ }, {})
        } }
        ui.onNodeWithTag("restore-purchases").performScrollTo().performClick()
        assertEquals(1,retries)
        assertEquals(0,purchases)
    }

    @Test fun enlargedTranslatedCardKeepsPriceAndPurchaseAccessible() {
        ui.setContent {
            val density = LocalDensity.current.density
            CompositionLocalProvider(LocalDensity provides Density(density,2f)) {
                LanguageScope(UiLanguage.TAMIL,{}) { MotionTheme(ThemeMode.LIGHT) {
                    CreditPacksContent(CreditPacksState(300,products,emptyList(),ready=true,
                        prices=products.associate { it.first to "JPY 12,345,678" }),{},{},{})
                } }
            }
        }
        val buy = ui.onNodeWithTag("buy-${PlayBilling.PACK_2500}").performScrollTo().assertIsDisplayed().assertIsEnabled().fetchSemanticsNode().boundsInRoot
        val card = ui.onNodeWithTag("credit-pack-${PlayBilling.PACK_2500}").fetchSemanticsNode().boundsInRoot
        assertTrue("Purchase remains inside the card",buy.bottom<=card.bottom && buy.right<=card.right)
        ui.onAllNodesWithText("JPY 12,345,678").onFirst().performScrollTo().assertIsDisplayed()
    }
}
