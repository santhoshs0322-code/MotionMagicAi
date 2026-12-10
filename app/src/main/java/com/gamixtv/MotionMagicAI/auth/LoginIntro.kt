package com.gamixtv.MotionMagicAI.auth

import android.content.Context
import android.os.PowerManager
import android.provider.Settings
import android.view.LayoutInflater
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.PlayerView
import com.gamixtv.MotionMagicAI.R
import com.gamixtv.MotionMagicAI.ui.StudioArtwork
import com.gamixtv.MotionMagicAI.ui.StudioColors

/** One local silent clip. No sign-in, network, provider job or per-frame Compose work. */
@androidx.annotation.OptIn(markerClass = [androidx.media3.common.util.UnstableApi::class])
@Composable
internal fun LoginIntro(modifier: Modifier = Modifier, asset: String = "showcase-video.mp4",
    poster: String = "studio-intro-poster.webp", label: String? = "APP INTRO",
    tag: String = "login-intro", controlName: String = "intro", active: Boolean = true,
    controlAlignment: Alignment = Alignment.BottomEnd, showControls: Boolean = true, forceAutoplay: Boolean = false, cinematic: Boolean = false) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var foreground by remember { mutableStateOf(lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) }
    var visible by remember { mutableStateOf(false) }
    var paused by remember { mutableStateOf(false) }
    var manual by remember { mutableStateOf(false) }
    var playing by remember { mutableStateOf(false) }
    var rendered by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    val automatic = remember(context) {
        val reduce = runCatching { Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f }.getOrDefault(false)
        !reduce && (context.getSystemService(Context.POWER_SERVICE) as? PowerManager)?.isPowerSaveMode != true
    }
    val player = remember(context.applicationContext, asset) {
        ExoPlayer.Builder(context.applicationContext)
            .setLoadControl(DefaultLoadControl.Builder().setBufferDurationsMs(1500, 6000, 250, 750).build())
            .build().apply {
                setMediaItem(MediaItem.fromUri("asset:///studio/$asset"))
                repeatMode = Player.REPEAT_MODE_ONE
                volume = 0f
                prepare()
            }
    }
    DisposableEffect(player, lifecycle) {
        val listener = object : Player.Listener {
            override fun onIsPlayingChanged(value: Boolean) { playing = value }
            override fun onRenderedFirstFrame() { rendered = true }
            override fun onPlayerError(error: PlaybackException) { failed = true }
        }
        val observer = LifecycleEventObserver { _, event ->
            if(event == Lifecycle.Event.ON_RESUME) foreground = true
            if(event == Lifecycle.Event.ON_PAUSE || event == Lifecycle.Event.ON_STOP) {
                foreground = false
                player.pause()
            }
        }
        player.addListener(listener)
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer); player.removeListener(listener); player.release() }
    }
    LaunchedEffect(active, visible, foreground, paused, manual, automatic, failed, forceAutoplay) {
        player.playWhenReady = active && visible && foreground && !paused && !failed && (automatic || manual || forceAutoplay)
    }
    Surface(modifier.fillMaxWidth().then(if(cinematic) Modifier else Modifier.aspectRatio(16f/9f)).testTag(tag)
        .onGloballyPositioned { coordinates ->
            val bounds = coordinates.boundsInWindow()
            val height = context.resources.displayMetrics.heightPixels.toFloat()
            visible = bounds.height > 0 && (minOf(bounds.bottom,height)-maxOf(bounds.top,0f)) > bounds.height*.2f
        }, shape = if(cinematic) androidx.compose.ui.graphics.RectangleShape else RoundedCornerShape(20.dp),
        color = Color(0xFF080B19), border = if(cinematic) null else BorderStroke(1.dp, StudioColors.border)) {
        Box {
            AndroidView(factory = { viewContext ->
                (LayoutInflater.from(viewContext).inflate(R.layout.login_intro_player, null, false) as PlayerView).apply {
                    resizeMode = if(cinematic) androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_ZOOM else androidx.media3.ui.AspectRatioFrameLayout.RESIZE_MODE_FIT
                    this.player = player
                    setShutterBackgroundColor(android.graphics.Color.TRANSPARENT)
                }
            }, update = { it.player = player }, modifier = Modifier.fillMaxSize())
            if(!rendered || failed) StudioArtwork(poster, Modifier.fillMaxSize(), if(cinematic) ContentScale.Crop else ContentScale.Fit)
            if(label != null) Text(label, Modifier.align(Alignment.TopStart).padding(10.dp).background(Color(0xCC080B19), RoundedCornerShape(7.dp)).padding(horizontal = 8.dp, vertical = 5.dp),
                color = Color.White, fontSize = 9.sp)
            if(showControls) FilledTonalButton(onClick = { manual = true; paused = playing }, enabled = !failed,
                modifier = Modifier.align(controlAlignment).padding(8.dp).heightIn(min = 44.dp).testTag("$tag-toggle"),
                colors = ButtonDefaults.filledTonalButtonColors(containerColor = Color(0xE611162A), contentColor = Color.White),
                contentPadding = PaddingValues(horizontal = 11.dp, vertical = 7.dp), shape = RoundedCornerShape(12.dp)) {
                Icon(if(playing) Icons.Rounded.Pause else Icons.Rounded.PlayArrow, null, Modifier.size(17.dp))
                Spacer(Modifier.width(5.dp))
                Text(if(failed) "Preview unavailable" else if(playing) "Pause $controlName" else "Play $controlName", fontSize = 10.sp)
            }
        }
    }
}
