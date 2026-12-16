package com.gamixtv.MotionMagicAI

import androidx.compose.runtime.*
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.text.TextRange
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.ui.MotionTheme
import com.gamixtv.MotionMagicAI.ui.PromptEditor
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

@OptIn(ExperimentalTestApi::class)
class PromptEditorUiTest {
    @get:Rule val ui = createComposeRule()

    @Test fun fullScreenEditsKeepTextAndCursorWhenReturningToInline() {
        var saved = "A long story"
        ui.setContent {
            var draft by remember { mutableStateOf(saved) }
            MotionTheme { PromptEditor(draft, { draft = it; saved = it }, "test", "Describe a scene") }
        }
        ui.onNodeWithTag("creation-prompt-expand").performClick()
        val script = "A traveller arrives.\nShe says hello.\nThe journey begins."
        ui.onNodeWithTag("creation-prompt-fullscreen").performTextReplacement(script)
        ui.onNodeWithTag("creation-prompt-fullscreen").performTextInputSelection(TextRange(2))
        ui.onNodeWithTag("creation-prompt-done").performClick()
        ui.onNodeWithTag("creation-prompt").assertTextContains(script)
        ui.onNodeWithTag("creation-prompt-expand").performClick()
        ui.onNodeWithTag("creation-prompt-fullscreen").performTextInput("brave ")
        assertEquals(script.substring(0, 2) + "brave " + script.substring(2), saved)
    }

    @Test fun promptLimitAndNewAccountDoNotLeakThePreviousDraft() {
        var saved = ""
        var account by mutableStateOf("account-a")
        var draft by mutableStateOf("")
        ui.setContent { MotionTheme(ThemeMode.LIGHT) {
            PromptEditor(draft, { draft = it; saved = it }, account, "Your story", longStory = true)
        } }
        ui.onNodeWithTag("creation-prompt").performTextReplacement("x".repeat(1200))
        assertEquals(1000, saved.length)
        ui.onNodeWithTag("creation-prompt-expand").performClick()
        ui.runOnIdle { account = "account-b"; draft = "A different account's story" }
        ui.onNodeWithTag("creation-prompt-fullscreen").assertDoesNotExist()
        ui.onNodeWithTag("creation-prompt").assertTextContains("A different account's story")
    }
}
