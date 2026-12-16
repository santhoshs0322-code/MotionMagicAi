package com.gamixtv.MotionMagicAI

import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.ui.*
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class CreationDialogsUiTest {
    @get:Rule val ui = createComposeRule()

    @Test fun creditReviewRoutesInsufficientBalanceToCreditsAndKeepsTheDraftEditable() {
        val theme = mutableStateOf(ThemeMode.DARK)
        val balance = mutableStateOf(100L)
        var creates = 0; var topups = 0; var editing = 0
        ui.setContent {
            MotionTheme(theme.value) {
                CreationReviewDialog(false, "Kling O3 Story Reference", listOf("Quality" to "1080P", "Duration" to "10 seconds", "Audio" to "Keep reference audio"),
                    450, balance.value, listOf("Credits are charged only on success."), "A silent reference stays silent.",
                    { editing++ }, { creates++ }, { topups++ })
            }
        }
        ui.onNodeWithTag("creation-review-dialog").assertIsDisplayed()
        ui.onNodeWithText("450", useUnmergedTree = true).assertIsDisplayed()
        ui.onNodeWithText("A silent reference stays silent.").performScrollTo().assertIsDisplayed()
        save("review-dark.png", "creation-review-dialog")
        ui.onNodeWithTag("creation-review-confirm").performClick()
        assertEquals(0, creates); assertEquals(1, topups)
        ui.runOnIdle { balance.value = 1000; theme.value = ThemeMode.LIGHT }
        ui.onNodeWithText("Create video").assertIsDisplayed()
        save("review-light.png", "creation-review-dialog")
        ui.onNodeWithTag("creation-review-confirm").performClick()
        assertEquals(1, creates)
        ui.onNodeWithText("Keep editing").performClick(); assertEquals(1, editing)
    }

    @Test fun acceptedImageAndVideoExplainWhereToTrackProgress() {
        val image = mutableStateOf(true)
        val theme = mutableStateOf(ThemeMode.DARK)
        var views = 0; var dismisses = 0
        ui.setContent { MotionTheme(theme.value) { GenerationStartedDialog(image.value, { views++ }, { dismisses++ }) } }
        ui.onNodeWithText("Your image is generating").assertIsDisplayed()
        save("generation-started-dark.png", "generation-started-dialog")
        ui.onNodeWithTag("generation-view-project").performClick(); assertEquals(1, views)
        ui.runOnIdle { image.value = false; theme.value = ThemeMode.LIGHT }
        ui.onNodeWithText("Your video is generating").assertIsDisplayed()
        save("generation-started-light.png", "generation-started-dialog")
        ui.onNodeWithText("Keep creating").performClick(); assertEquals(1, dismisses)
    }

    private fun save(name: String, tag: String) {
        val bitmap = ui.onNodeWithTag(tag).captureToImage().asAndroidBitmap()
        val root = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
        File(root, name).outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        bitmap.recycle()
    }
}
