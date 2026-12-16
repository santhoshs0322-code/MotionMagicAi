package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
internal fun LongStoryHomeCard(modifier: Modifier = Modifier, open: () -> Unit) {
    Surface(onClick = open, modifier = modifier.fillMaxWidth().testTag("home-long-story"),
        color = Color(0xFF11162A), shape = RoundedCornerShape(22.dp), border = BorderStroke(1.dp, StudioColors.border)) {
        Box(Modifier.heightIn(min = 190.dp)) {
            StudioArtwork("brand-v3-long.webp", Modifier.matchParentSize(), ContentScale.Crop,
                description = "A floating city above violet clouds")
            Box(Modifier.matchParentSize().background(Brush.horizontalGradient(listOf(Color(0xFF11162A), Color(0xFF11162A).copy(alpha = .82f), Color(0xFF11162A).copy(alpha = .15f)))))
            Column(Modifier.widthIn(max = 280.dp).padding(20.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                Text("LONG STORY", color = Color(0xFFD9BCFF), fontSize = 10.sp, letterSpacing = 1.5.sp, fontWeight = FontWeight.Bold)
                Text(tr("One idea. A whole story."), color = Color.White, fontSize = 22.sp, lineHeight = 27.sp, fontWeight = FontWeight.Bold)
                Text("1–5 minutes · Speaking characters", color = Color(0xFFE0D9ED), fontSize = 12.sp, lineHeight = 18.sp)
                OutlinedButton(open, modifier = Modifier.heightIn(min = 44.dp).testTag("home-long-story-create"),
                    shape = RoundedCornerShape(12.dp), border = BorderStroke(1.dp, Color.White.copy(alpha = .5f)),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White, containerColor = Color(0xFF11162A).copy(alpha = .55f)),
                    contentPadding = PaddingValues(horizontal = 13.dp, vertical = 8.dp)) {
                    Text(tr("Create story"), fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    Spacer(Modifier.width(8.dp))
                    Icon(Icons.Rounded.ArrowForward, null, Modifier.size(16.dp))
                }
            }
        }
    }
}
