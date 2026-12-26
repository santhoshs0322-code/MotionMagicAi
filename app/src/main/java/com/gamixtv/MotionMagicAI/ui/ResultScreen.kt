package com.gamixtv.MotionMagicAI.ui

import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.OptIn
import androidx.compose.foundation.background
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.Screen
import com.gamixtv.MotionMagicAI.data.MediaKind
import com.gamixtv.MotionMagicAI.data.Project
import java.io.File

@OptIn(UnstableApi::class)
@Composable
fun MediaPreview(project: Project, modifier: Modifier = Modifier, onError: (String) -> Unit = {}) {
    if(project.kind == MediaKind.IMAGE) {
        val bitmap by produceState<android.graphics.Bitmap?>(null, project.path) {
            value = withContext(Dispatchers.IO) {
                val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
                android.graphics.BitmapFactory.decodeFile(project.path, bounds)
                var sample = 1
                while(bounds.outWidth / sample > 2048 || bounds.outHeight / sample > 2048) sample *= 2
                android.graphics.BitmapFactory.decodeFile(project.path, android.graphics.BitmapFactory.Options().apply { inSampleSize = sample })
            }
        }
        Box(modifier.clip(PanelShape), contentAlignment = Alignment.Center) {
            bitmap?.let { Image(it.asImageBitmap(), project.title, Modifier.fillMaxSize(), contentScale = ContentScale.Fit) }
                ?: Text("Opening image…")
        }
        return
    }
    VideoPreview(com.gamixtv.MotionMagicAI.media.MediaAccess.uri(project.path), modifier, onError)
}

@OptIn(UnstableApi::class)
@Composable
internal fun VideoPreview(uri: android.net.Uri, modifier: Modifier = Modifier, onError: (String) -> Unit = {}) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val currentError by rememberUpdatedState(onError)
    val player = remember(uri) {
        ExoPlayer.Builder(context).build().apply {
            setMediaItem(MediaItem.fromUri(uri))
            addListener(object : Player.Listener {
                override fun onPlayerError(error: PlaybackException) { currentError("This file could not be played. It may be missing, corrupt or use an unsupported format.") }
            })
            prepare()
        }
    }
    DisposableEffect(player, lifecycle) {
        val observer = LifecycleEventObserver { _, event -> if(event == Lifecycle.Event.ON_STOP) player.pause() }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer); player.release() }
    }
    AndroidView(factory = { PlayerView(it).apply {
        this.player = player
        useController = true
        controllerAutoShow = true
        controllerShowTimeoutMs = 0
        resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
        setShowNextButton(false)
        setShowPreviousButton(false)
        setBackgroundColor(android.graphics.Color.BLACK)
    } }, update = { it.player = player }, modifier = modifier.clip(PanelShape))
}

@Composable
fun ResultScreen(vm: MotionViewModel, onDownload: (Project) -> Unit, onShare: (Project) -> Unit) {
    val project = vm.selectedProject
    var deleting by remember { mutableStateOf(false) }
    var sharing by remember(vm.activeAccountId, project?.id) { mutableStateOf(false) }
    var reporting by remember(vm.activeAccountId, project?.id) { mutableStateOf(false) }
    var playbackError by remember(project?.id) { mutableStateOf<String?>(null) }
    if(project == null) {
        EmptyState(Icons.Rounded.MovieCreation, "Nothing to preview yet", "Create or open a project to see it here.", "Open projects") { vm.tab(Screen.PROJECTS) }
        return
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp), verticalArrangement = Arrangement.spacedBy(17.dp)) {
        if(project.kind == MediaKind.AUDIO) {
            Box(Modifier.fillMaxWidth().height(180.dp).clip(PanelShape).background(MagicGradient), contentAlignment = Alignment.Center) {
                Icon(Icons.Rounded.GraphicEq, null, Modifier.size(100.dp), tint = Color.White)
            }
        }
        ContentReportTarget.fromProjectId(project.id)?.let { target ->
            ContentReportAction { reporting = true }
            if(reporting) ContentReportDialog(vm, target) { reporting = false }
        }
        MediaPreview(project, Modifier.fillMaxWidth().height(if(project.kind == MediaKind.AUDIO) 110.dp else if(project.aspect == "9:16") 400.dp else 230.dp)) { playbackError = it }
        playbackError?.let { Text(it, color = MaterialTheme.colorScheme.error, fontSize = 13.sp) }
        Text(project.title, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
        Text(if(project.kind == MediaKind.IMAGE) "Saved image · ${project.mimeType.substringAfter('/').uppercase()}" else if(project.kind == MediaKind.AUDIO) "Audio · ${if(project.mimeType == "audio/mp4") "AAC / M4A" else project.mimeType.substringAfter('/')}" else "${project.duration}s · ${project.aspect} · ${if(project.title.endsWith("· edited")) "Edited video" else "Saved video"}",
            color = Muted, fontSize = 12.sp)
        Surface(color = StudioColors.selected, shape = RoundedCornerShape(12.dp)) {
            Row(Modifier.padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.CheckCircle, null, tint = StudioColors.primary, modifier = Modifier.size(18.dp))
                Text("Saved to your projects", Modifier.padding(start = 7.dp), fontSize = 12.sp)
            }
        }
        GradientButton("Download to device", { onDownload(project) }, icon = Icons.Rounded.Download)
        OutlinedButton(onClick = { onShare(project) }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
            Icon(Icons.Rounded.Share, null, Modifier.size(20.dp)); Spacer(Modifier.width(8.dp)); Text(tr("Share"))
        }
        if(project.id.startsWith("cloud_")) {
            OutlinedButton(onClick = { sharing = true }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                Text("Share to MotionMagic")
            }
        }
        if(project.kind == MediaKind.VIDEO) OutlinedButton(onClick = { vm.continueStory(project) }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
            Icon(Icons.Rounded.VideoLibrary, null, Modifier.size(20.dp)); Spacer(Modifier.width(8.dp)); Text(tr("Continue story"))
        }
        TextButton(onClick = { deleting = true }, modifier = Modifier.align(Alignment.CenterHorizontally)) {
            Icon(Icons.Rounded.DeleteOutline, null, Modifier.size(18.dp)); Spacer(Modifier.width(7.dp)); Text(tr("Delete local copy"), color = StudioColors.error)
        }
        OutlinedButton(onClick = { vm.tab(Screen.PROJECTS) }, Modifier.fillMaxWidth()) { Text(tr("My Projects")) }
        if(sharing) SendCreationDialog(vm, project.id.removePrefix("cloud_"), dismiss = { sharing = false })
    }
    if(deleting) DeleteDialog(project.title, { deleting = false }) { deleting = false; vm.delete(project) }
}

