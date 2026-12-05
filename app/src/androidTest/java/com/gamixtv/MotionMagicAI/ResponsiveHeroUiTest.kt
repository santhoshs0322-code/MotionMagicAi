package com.gamixtv.MotionMagicAI

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.data.UiLanguage
import com.gamixtv.MotionMagicAI.ui.*
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class ResponsiveHeroUiTest {
    @get:Rule val ui = createComposeRule()

    @Test fun narrowBannerKeepsEnlargedTranslatedTextAboveCreateButton() {
        ui.setContent {
            val density = LocalDensity.current.density
            CompositionLocalProvider(LocalDensity provides Density(density, fontScale = 2f)) {
                LanguageScope(UiLanguage.TAMIL, {}) {
                    MotionTheme(ThemeMode.DARK) {
                        Box(Modifier.width(320.dp)) { AnimatedHomeHero(active = false) {} }
                    }
                }
            }
        }
        val hero = ui.onNodeWithTag("home-studio-hero").fetchSemanticsNode().boundsInRoot
        val button = ui.onNodeWithTag("home-hero-create").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
        val heading = ui.onNodeWithTag("home-hero-heading").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
        assertTrue("Heading $heading remains above action $button", heading.bottom <= button.top)
        assertTrue("Action stays within the banner", button.bottom <= hero.bottom && button.right <= hero.right)
    }
}
