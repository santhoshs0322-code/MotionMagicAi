package com.gamixtv.MotionMagicAI

import androidx.compose.runtime.*
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import com.gamixtv.MotionMagicAI.auth.AccountRecovery
import com.gamixtv.MotionMagicAI.auth.AuthUiState
import com.gamixtv.MotionMagicAI.auth.DeleteAccountDialog
import com.gamixtv.MotionMagicAI.auth.LoginScreen
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.ui.MotionTheme
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class AccountLifecycleUiTest {
    @get:Rule val ui = createComposeRule()

    @Test fun deletionRequiresTypedConfirmationAndCancelDoesNotRequestIt() {
        var requests = 0
        var cancelled = false
        ui.setContent {
            var value by remember { mutableStateOf("") }
            MotionTheme { DeleteAccountDialog(value, { value = it }, { cancelled = true }, { requests++ }) }
        }
        ui.onNodeWithText("Delete account", substring = false).assertIsNotEnabled()
        ui.onNode(hasSetTextAction()).performScrollTo().performTextInput("DELETE")
        ui.onNodeWithText("Delete account", substring = false).assertIsEnabled()
        ui.onNodeWithText("Keep account").performClick()
        assertTrue(cancelled); assertEquals(0, requests)
        ui.onNodeWithText("Delete account", substring = false).performClick()
        assertEquals(1, requests)
    }

    @Test fun deletedAccountShowsExplicitRestoreAndBusyStatePreventsDuplicateConfirmation() {
        var requests = 0
        val state = mutableStateOf(AuthUiState(configured = true,
            recovery = AccountRecovery("fixture-not-an-access-token", "2026-12-31T00:00:00Z", false)))
        ui.setContent { MotionTheme(ThemeMode.LIGHT) {
            LoginScreen(state.value, {}, {}, {}, restore = { requests++; state.value = state.value.copy(busy = true) }, cancelRecovery = {})
        } }
        ui.onNodeWithText("Restore your account?").assertIsDisplayed()
        ui.onNodeWithText("Restore account").performClick()
        ui.onNodeWithText("Restore account").assertIsNotEnabled()
        ui.onNodeWithText("Not now").assertIsNotEnabled()
        assertEquals(1, requests)
    }

    @Test fun expiredAccountOffersAnotherGoogleAccountAndSupport() {
        ui.setContent { MotionTheme {
            LoginScreen(AuthUiState(configured = true, accountDeleted = true,
                message = "Your recovery period has ended. Contact support."), {}, {}, {})
        } }
        ui.onNodeWithText("Use a different Google account").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Contact support").performScrollTo().assertIsDisplayed()
        ui.onNodeWithText("Restore account").assertDoesNotExist()
    }
}
