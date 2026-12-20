package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.NotificationsNone
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

@Composable
internal fun DailyInspirationOfferDialog(onEnable: () -> Unit, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        icon = {
            Box(Modifier.size(56.dp).background(ReferenceGradient, RoundedCornerShape(18.dp)),
                contentAlignment = Alignment.Center) {
                Icon(Icons.Rounded.NotificationsNone, contentDescription = null, tint = Color.White)
            }
        },
        title = { Text(tr("Get one creative idea each day"), fontWeight = FontWeight.Bold) },
        text = { Text(tr("Get a daily prompt or idea from MotionMagic AI. You can turn off Daily inspiration in Settings."), color = StudioColors.muted) },
        confirmButton = {
            Button(onClick = onEnable,
                modifier = Modifier.background(ReferenceGradient, RoundedCornerShape(12.dp)),
                colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent)) {
                Text(tr("Enable"), color = Color.White, fontWeight = FontWeight.Bold)
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(tr("Not now"), color = StudioColors.primary) } },
        shape = RoundedCornerShape(24.dp),
        containerColor = Panel,
    )
}
