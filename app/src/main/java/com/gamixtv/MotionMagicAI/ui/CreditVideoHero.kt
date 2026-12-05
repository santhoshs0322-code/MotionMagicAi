package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.auth.LoginIntro

@Composable
internal fun CreditVideoHero() {
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp).testTag("credit-shop-hero"),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(tr("Fuel your creativity."), color = StudioColors.text, fontSize = 26.sp, fontWeight = FontWeight.Bold)
        Text(tr("Your next creation starts here."), color = StudioColors.muted, fontSize = 13.sp)
        LoginIntro(Modifier.fillMaxWidth(), asset = "showcase-video.mp4", label = "AI VIDEO EXAMPLE",
            tag = "pricing-preview-video", controlName = "video")
    }
}
