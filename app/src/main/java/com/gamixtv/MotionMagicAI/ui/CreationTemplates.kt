package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.data.CreationMode
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.layout.ContentScale

@Composable
fun TemplateMiniCard(template: Template, onClick: () -> Unit) {
    Box(Modifier.width(116.dp).height(142.dp).clip(RoundedCornerShape(15.dp)).clickable(onClick = onClick)) {
        ShowcasePoster(template, Modifier.fillMaxSize(), "${template.name} template")
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = .8f)))))
        Column(Modifier.align(Alignment.BottomStart).padding(10.dp)) {
            Text(template.name, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = Color.White)
            Text(tr("Try this look"), color = Color(0xFFD9C4F0), fontSize = 9.sp)
        }
        Icon(Icons.Rounded.AutoAwesome, null, tint = Color.White, modifier = Modifier.align(Alignment.TopEnd).padding(9.dp).size(14.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TemplatePreviewSheet(template: Template, mode: CreationMode, onDismiss: () -> Unit, onApply: () -> Unit) {
    val clipboard = LocalClipboardManager.current
    var copied by remember(template.prompt) { mutableStateOf(false) }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = Ink, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 22.dp),
            verticalArrangement = Arrangement.spacedBy(15.dp)) {
            Box(Modifier.fillMaxWidth().height(if(mode == CreationMode.CREATE_IMAGE) 380.dp else if(template.videoUrl != null) 340.dp else 225.dp).clip(RoundedCornerShape(20.dp))) {
                ShowcasePoster(template, Modifier.fillMaxSize(), "${template.name} preview", if(mode == CreationMode.CREATE_IMAGE) ContentScale.Fit else ContentScale.Crop)
                if(template.videoUrl != null) ShowcaseVideo(template, Modifier.fillMaxSize())
                Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = .8f)))))
                Text("LOOK PREVIEW", fontSize = 9.sp, color = Color.White, modifier = Modifier.align(Alignment.TopStart).padding(12.dp).background(Color.Black.copy(alpha = .5f), RoundedCornerShape(7.dp)).padding(7.dp))
                Text(template.name, fontSize = 26.sp, lineHeight = 32.sp, fontWeight = FontWeight.Bold, color = Color.White, modifier = Modifier.align(Alignment.BottomStart).padding(18.dp))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                AssistChip(onClick = {}, label = { Text(mode.title, fontSize = 11.sp) })
                AssistChip(onClick = {}, label = { Text(template.aspect, fontSize = 11.sp) })
                if(mode != CreationMode.CREATE_IMAGE) AssistChip(onClick = {}, label = { Text("${template.duration}s", fontSize = 11.sp) })
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("The starting prompt", Modifier.weight(1f), fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                TextButton(onClick = { clipboard.setText(AnnotatedString(template.promptFor(mode))); copied = true }) {
                    Icon(Icons.Rounded.ContentCopy, null, Modifier.size(16.dp)); Spacer(Modifier.width(5.dp)); Text(if(copied) "Copied" else "Copy prompt", fontSize = 11.sp)
                }
            }
            Text(template.promptFor(mode), color = Muted, fontSize = 13.sp, lineHeight = 21.sp)
            if(template.exampleInputUrl?.isNotBlank() == true) {
                Text("Example reference image", color = Muted, fontSize = 11.sp)
                ShowcasePoster(template.copy(posterUrl = template.exampleInputUrl, remoteId = "${template.remoteId}:example"),
                    Modifier.fillMaxWidth().height(90.dp).clip(RoundedCornerShape(12.dp)), "Example reference image")
            }
            Text(if(template.requiresReference) "Upload your own photo to recreate this look. The example artwork is a preview; your photo is used for generation. You can edit the prompt and settings. Facial resemblance depends on the model and photo."
                else if(mode == CreationMode.IMAGE_TO_VIDEO) "Use your own photo as the first frame. This template applies the prompt and settings; you can change everything before generating."
                else "This template applies a prompt and aspect ratio. You can edit everything before generating.", color = Muted, fontSize = 11.sp, lineHeight = 18.sp)
            GradientButton("Use template", onApply, icon = Icons.Rounded.AutoAwesome)
        }
    }
}
