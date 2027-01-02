package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog

@Composable
private fun CreationDialogFrame(tag: String, dismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    Dialog(onDismissRequest = dismiss, properties = androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.padding(20.dp).widthIn(max = 440.dp).fillMaxWidth()
            .heightIn(max = LocalConfiguration.current.screenHeightDp.dp * .88f).testTag(tag),
            color = StudioColors.surface, shape = RoundedCornerShape(28.dp), border = BorderStroke(1.dp, StudioColors.border)) {
            Column(Modifier.padding(22.dp), verticalArrangement = Arrangement.spacedBy(16.dp), content = content)
        }
    }
}

@Composable
internal fun CreationReviewDialog(image: Boolean, model: String, details: List<Pair<String, String>>,
    charge: Long, balance: Long, notes: List<String>, warning: String?, dismiss: () -> Unit,
    create: () -> Unit, addCredits: () -> Unit, photoEdit: Boolean = false, showUpgrade: Boolean = false, needsPlan: Boolean = false) {
    val colors = StudioColors
    val enough = !needsPlan && balance >= charge
    CreationDialogFrame("creation-review-dialog", dismiss) {
        Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.size(52.dp).background(MagicGradient, RoundedCornerShape(17.dp)), contentAlignment = Alignment.Center) {
                    Icon(if(image) Icons.Rounded.Image else Icons.Rounded.SmartDisplay, null, Modifier.size(27.dp), tint = Color.White)
                }
                Column(Modifier.weight(1f)) {
                    Text("YOUR NEXT CREATION", color = colors.primary, fontSize = 10.sp, letterSpacing = 1.sp, fontWeight = FontWeight.Bold)
                    Text(tr(if(photoEdit) "Ready to edit your photo?" else "Ready to create?"), color = colors.text, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                }
            }
            Text(model, fontWeight = FontWeight.SemiBold, color = colors.text, fontSize = 16.sp)
            Surface(color = colors.field, shape = RoundedCornerShape(16.dp), border = BorderStroke(1.dp, colors.border)) {
                Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    details.forEach { (label, value) ->
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text(label, Modifier.weight(1f), color = colors.muted, fontSize = 12.sp)
                            Text(value, Modifier.weight(1.3f), color = colors.text, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
            if(needsPlan) Text("Check your plan before creating.") else if(LocalPlan.current != null) Text("Included in your plan") else Surface(color = colors.selected, shape = RoundedCornerShape(18.dp), border = BorderStroke(1.dp, colors.primary.copy(alpha = .3f))) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Text(tr("Maximum credit cost"), color = colors.muted, fontSize = 12.sp)
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Icon(Icons.Rounded.Bolt, null, tint = colors.primary)
                        Text("%,d".format(charge), color = colors.text, fontSize = 30.sp, fontWeight = FontWeight.Bold)
                        Text(tr("credits"), color = colors.muted, fontSize = 13.sp)
                    }
                    Text("Your balance: ${"%,d".format(balance)} credits", color = colors.muted, fontSize = 12.sp)
                }
            }
            if(!enough && !ClassicStudio) Text("Add ${"%,d".format(charge - balance)} credits to continue.", color = colors.warning, fontSize = 13.sp)
            warning?.let { Text(it, color = colors.warning, fontSize = 12.sp, lineHeight = 18.sp) }
            notes.forEach { Text(it, color = colors.muted, fontSize = 12.sp, lineHeight = 18.sp) }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            GradientButton(if(needsPlan) "Check my plan" else if(!enough && (ClassicStudio || showUpgrade)) "Upgrade Plan" else if(!enough) "Add credits" else if(photoEdit) "Generate" else if(image) "Create image" else "Create video",
                { if(enough) create() else addCredits() }, Modifier.testTag("creation-review-confirm"), icon = Icons.Rounded.AutoAwesome)
            TextButton(dismiss, Modifier.fillMaxWidth()) { Text(tr("Keep editing"), color = colors.primary) }
        }
    }
}

@Composable
internal fun GenerationStartedDialog(image: Boolean, viewProject: () -> Unit, dismiss: () -> Unit) {
    val colors = StudioColors
    CreationDialogFrame("generation-started-dialog", dismiss) {
        Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Box(Modifier.size(72.dp).background(Brush.linearGradient(listOf(colors.selected, colors.field)), RoundedCornerShape(24.dp)), contentAlignment = Alignment.Center) {
                Icon(Icons.Rounded.CloudDone, null, Modifier.size(36.dp), tint = colors.primary)
            }
            Text("GENERATION STARTED", color = colors.primary, fontSize = 10.sp, letterSpacing = 1.sp, fontWeight = FontWeight.Bold)
            Text("Your ${if(image) "image" else "video"} is generating", color = colors.text,
                style = MaterialTheme.typography.headlineSmall, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            Text("Follow its progress in My Projects. Your result will appear there when it is ready.", color = colors.muted,
                fontSize = 14.sp, lineHeight = 22.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            Text("You can keep creating while this runs in the cloud.", color = colors.muted, fontSize = 12.sp,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            GradientButton("View Project", viewProject, Modifier.testTag("generation-view-project"), icon = Icons.Rounded.FolderOpen)
            TextButton(dismiss, Modifier.fillMaxWidth()) { Text(tr("Keep creating"), color = colors.primary) }
        }
    }
}
