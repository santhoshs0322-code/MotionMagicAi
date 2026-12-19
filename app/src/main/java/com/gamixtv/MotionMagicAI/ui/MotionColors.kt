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

val DarkMotionColors = MotionColors(true, Color(0xFF080D20), Color(0xFF141C36), Color(0xFF1D2542),
    Color(0xFFF6F3FF), Color(0xFFC0C4DC), Color(0xFF414A72), Color(0xFFD0AEFF), Color(0xFF302553),
    Color(0xFFFFA5B0), Color(0xFFFFD16A))
val LightMotionColors = MotionColors(false, Color(0xFFF8F6FF), Color(0xFFFFFFFF), Color(0xFFF1EDFA),
    Color(0xFF19132E), Color(0xFF625976), Color(0xFFDAD3EA), Color(0xFF7134CC), Color(0xFFEDE2FF),
    Color(0xFFB32146), Color(0xFF805000))
val LocalMotionColors = staticCompositionLocalOf { DarkMotionColors }
val StudioColors: MotionColors @Composable get() = LocalMotionColors.current
