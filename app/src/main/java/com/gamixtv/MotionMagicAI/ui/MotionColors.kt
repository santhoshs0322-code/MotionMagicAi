package com.gamixtv.MotionMagicAI.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

@Immutable
data class MotionColors(
    val dark: Boolean,
    val background: Color,
    val surface: Color,
    val field: Color,
    val text: Color,
    val muted: Color,
    val border: Color,
    val primary: Color,
    val selected: Color,
    val error: Color,
    val warning: Color,
)

val DarkMotionColors = MotionColors(true, Color(0xFF080B19), Color(0xFF11162A), Color(0xFF191F36),
    Color(0xFFF6F3FF), Color(0xFFB8B9D0), Color(0xFF343C5D), Color(0xFFC6A4FF), Color(0xFF30204D),
    Color(0xFFFFA5B0), Color(0xFFFFD16A))
val LightMotionColors = MotionColors(false, Color(0xFFF8F6FF), Color(0xFFFFFFFF), Color(0xFFF1EDFA),
    Color(0xFF19132E), Color(0xFF625976), Color(0xFFDAD3EA), Color(0xFF7134CC), Color(0xFFEDE2FF),
    Color(0xFFB32146), Color(0xFF805000))
val LocalMotionColors = staticCompositionLocalOf { DarkMotionColors }
val StudioColors: MotionColors @Composable get() = LocalMotionColors.current
