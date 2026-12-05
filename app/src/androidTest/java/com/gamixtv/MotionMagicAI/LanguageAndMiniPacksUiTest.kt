package com.gamixtv.MotionMagicAI

import android.graphics.Bitmap
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.gamixtv.MotionMagicAI.auth.AuthUiState
import com.gamixtv.MotionMagicAI.auth.LoginScreen
import com.gamixtv.MotionMagicAI.billing.PlayBilling
import com.gamixtv.MotionMagicAI.data.MotionStore
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.data.UiLanguage
import com.gamixtv.MotionMagicAI.ui.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import java.io.File

class LanguageAndMiniPacksUiTest {
    @get:Rule val ui = createComposeRule()

    @Test fun onlyMainPacksAreDefaultAndMiniPurchaseUsesStorePrice() {
        val products = listOf(PlayBilling.PACK_2500 to 2500L, PlayBilling.PACK_5000 to 5000L,
            PlayBilling.PACK_10000 to 10000L, PlayBilling.PACK_20000 to 20000L,
            PlayBilling.MINI_80 to 80L, PlayBilling.MINI_200 to 200L)
        var bought: String? = null
        ui.setContent { MotionTheme(ThemeMode.DARK) {
            CreditPacksContent(CreditPacksState(300, products, emptyList(), ready=true,
                prices=products.associate { it.first to if(it.second==200L) "US$1.29" else "US$0.59" }),
                { bought=it }, {}, {})
        } }
        ui.onNodeWithTag("mini-packs-dialog").assertDoesNotExist()
        ui.onNodeWithTag("credit-pack-${PlayBilling.MINI_200}").assertDoesNotExist()
        ui.onNodeWithTag("explore-mini-packs").performScrollTo().performClick()
        ui.onNodeWithTag("mini-packs-dialog").assertIsDisplayed()
        ui.onNodeWithText("200", substring=false).assertIsDisplayed()
        ui.onNodeWithText("165", substring=false).assertDoesNotExist()
        ui.onNodeWithText("Get credits · US$1.29").assertIsDisplayed()
        screenshot("mini-packs-android.png")
        ui.onNodeWithTag("buy-${PlayBilling.MINI_200}").performClick()
        assertEquals(PlayBilling.MINI_200,bought)
        ui.onNodeWithTag("mini-packs-dialog").assertDoesNotExist()
    }

    @Test fun switchingAllLanguagesPreservesTypedPrompt() {
        val language=mutableStateOf(UiLanguage.ENGLISH)
        val prompt=mutableStateOf("My original story: Home / Create / 200")
        ui.setContent { LanguageScope(language.value, { language.value=it }) { MotionTheme(ThemeMode.DARK) {
            Column { LanguageButton();Text(tr("Home"));OutlinedTextField(prompt.value,{prompt.value=it},Modifier.testTag("preserved-prompt")) }
        } } }
        var previous="English"
        for((choice,label) in listOf(UiLanguage.HINDI to "होम",UiLanguage.TAMIL to "முகப்பு",UiLanguage.TELUGU to "హోమ్",UiLanguage.ENGLISH to "Home")) {
            ui.onNodeWithText(previous,substring=false).performClick()
            ui.onNodeWithText(choice.label,substring=false).performClick()
            ui.onNodeWithText(label,substring=false).assertIsDisplayed()
            ui.onNodeWithTag("preserved-prompt").assertTextEquals("My original story: Home / Create / 200")
            previous=choice.label
        }
    }

    @Test fun localizedLoginRetainsActivityAndLanguagePreferencePersists() {
        var clicks=0
        ui.setContent { LanguageScope(UiLanguage.HINDI,{}) { MotionTheme(ThemeMode.DARK) {
            LoginScreen(AuthUiState(configured=true),{clicks++},{},{})
        } } }
        ui.onNodeWithTag("google-sign-in").performScrollTo().assertIsEnabled().performClick()
        assertEquals(1,clicks)
        screenshot("login-hindi.png")
        val store=MotionStore(InstrumentationRegistry.getInstrumentation().targetContext)
        val original=store.settings()
        try {
            store.saveSettings(original.copy(language=UiLanguage.TELUGU))
            assertEquals(UiLanguage.TELUGU,MotionStore(InstrumentationRegistry.getInstrumentation().targetContext).settings().language)
        } finally { store.saveSettings(original) }
    }

    private fun screenshot(name:String) {
        ui.waitForIdle()
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val bitmap=instrumentation.uiAutomation.takeScreenshot()
        File(instrumentation.targetContext.filesDir,name).outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG,100,it) }
        bitmap.recycle()
    }
}
