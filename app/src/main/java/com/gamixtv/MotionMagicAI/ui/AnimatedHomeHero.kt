package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.auth.LoginIntro

@Composable
internal fun AnimatedHomeHero(active: Boolean = true, sample: (() -> Unit)? = null, open: () -> Unit) {
    val minimumHeight = if(LocalDensity.current.fontScale > 1.2f) 300.dp else 215.dp
    Surface(color = Color(0xFF080B19), shape = RoundedCornerShape(22.dp),
        border = BorderStroke(1.dp, StudioColors.border),
        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp).testTag("home-studio-hero")) {
        // Let translated or enlarged text grow the banner instead of overlapping
        // the bottom action inside a fixed video aspect ratio.
        Box(Modifier.fillMaxWidth().heightIn(min = minimumHeight)) {
            LoginIntro(Modifier.matchParentSize(), asset = "home-banner.mp4", poster = "home-banner-poster.webp",
                label = null, tag = "home-banner-video", controlName = "video", active = active, controlAlignment = Alignment.TopEnd, showControls = false, forceAutoplay = true)
            Box(Modifier.matchParentSize().background(Brush.horizontalGradient(listOf(
                Color(0xD9080B19), Color(0x55080B19), Color.Transparent))))
            Column(Modifier.fillMaxWidth().heightIn(min = minimumHeight).padding(14.dp),
                verticalArrangement = Arrangement.SpaceBetween) {
              Column(Modifier.fillMaxWidth(.85f).padding(start = 4.dp, top = 4.dp, bottom = 20.dp),
                  verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("IMAGINE. CREATE.", color = Color(0xFFD0AEFF), fontSize = 9.sp,
                    letterSpacing = 1.sp, fontWeight = FontWeight.Bold)
                Text(if(sample == null) tr("Your ideas.\nMade magical.") else "Turn ideas into\nAI videos.", modifier = Modifier.testTag("home-hero-heading"), color = Color.White, fontSize = 22.sp,
                    lineHeight = 27.sp, fontFamily = if(ClassicStudio) androidx.compose.ui.text.font.FontFamily.Serif else null, fontWeight = FontWeight.Bold)
              }
              Column(Modifier.align(Alignment.Start)) {
              Button(onClick = open, modifier = Modifier
                .heightIn(min = 44.dp).then(if(ClassicStudio) Modifier.background(ClassicGradient, RoundedCornerShape(13.dp)) else Modifier.studioAction(RoundedCornerShape(13.dp))).testTag("home-hero-create"), shape = RoundedCornerShape(13.dp),
                contentPadding = PaddingValues(horizontal = 13.dp, vertical = 8.dp),
                colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent, contentColor = if(ClassicStudio) Color(0xff211833) else Color.White)) {
                Text(if(sample == null) tr("Start creating") else "Create your first video", fontSize = 12.sp, fontWeight = FontWeight.Bold)
              }
              if(sample != null) TextButton(onClick = sample) { Text("Try a sample", color = Color.White) }
              }
            }
        }
    }
}
