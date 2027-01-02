package com.gamixtv.MotionMagicAI.ui

import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Base64
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject

@Composable
internal fun AuroraLoader(message: String) {
    Dialog({}, properties = DialogProperties(dismissOnBackPress = false, dismissOnClickOutside = false, usePlatformDefaultWidth = false)) {
        val turn = rememberInfiniteTransition(label = "Aurora")
        val angle by turn.animateFloat(0f, 360f, infiniteRepeatable(tween(3200, easing = LinearEasing)), label = "Orbit")
        Column(Modifier.fillMaxSize().background(Color(0xDE07091E)), horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center) {
            Box(Modifier.size(196.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.fillMaxSize()) {
                    drawCircle(Brush.radialGradient(listOf(Color(0x88552DE9), Color.Transparent)))
                    for(i in 0..1) rotate((if(i == 0) angle else -angle) + 35f) {
                        drawOval(Brush.sweepGradient(listOf(Color.Transparent, Color(0xff63e2ff), Color(0xffe072ff), Color.Transparent)),
                            Offset(size.width*.05f, size.height*.29f), Size(size.width*.9f, size.height*.42f), style = Stroke(2.dp.toPx()))
                        drawCircle(Color.White, 3.dp.toPx(), Offset(size.width*.05f, size.height*.5f))
                    }
                }
                MagicLogo(Modifier.size(70.dp))
            }
            Text(message, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 20.sp,
                modifier = Modifier.padding(horizontal = 24.dp), textAlign = TextAlign.Center)
        }
    }
}

internal data class PhotoFrame(
    val mode: String = "fill", val x: Float = 0f, val y: Float = 0f,
    val zoom: Float = 1f, val rotation: Int = 0
) {
    fun json() = JSONObject().put("mode", mode).put("x", x.toDouble()).put("y", y.toDouble())
        .put("zoom", zoom.toDouble()).put("rotation", rotation)

    companion object {
        fun read(scene: JSONObject): PhotoFrame {
            val raw = scene.optJSONObject("frame") ?: return PhotoFrame()
            return PhotoFrame(raw.getString("mode"), raw.getDouble("x").toFloat(), raw.getDouble("y").toFloat(),
                raw.getDouble("zoom").toFloat(), raw.getInt("rotation"))
        }
    }
}

@Composable
private fun PhotoGestures(index: Int, frame: PhotoFrame, modifier: Modifier, update: (PhotoFrame) -> Unit) {
    val current by rememberUpdatedState(frame)
    val onChange by rememberUpdatedState(update)
    Canvas(modifier.pointerInput(index) {
        awaitEachGesture {
            val start = awaitFirstDown().position
            val edge = 28.dp.toPx()
            val resize = minOf(start.x, size.width-start.x) < edge && minOf(start.y, size.height-start.y) < edge
            val center = Offset(size.width / 2f, size.height / 2f)
            var value = current
            do {
                val event = awaitPointerEvent()
                val pan = event.calculatePan()
                val corner = resize && event.changes.size == 1
                val factor = if(corner) {
                    val point = event.changes.first()
                    (point.position-center).getDistance() / (point.previousPosition-center).getDistance().coerceAtLeast(1f)
                } else event.calculateZoom()
                value = value.copy(
                    x = (value.x + (if(corner) 0f else pan.x / size.width)).coerceIn(-.45f, .45f),
                    y = (value.y + (if(corner) 0f else pan.y / size.height)).coerceIn(-.45f, .45f),
                    zoom = (value.zoom * factor).coerceIn(.5f, 3f))
                event.changes.forEach { it.consume() }
                onChange(value)
            } while(event.changes.any { it.pressed })
        }
    }) {
        val inset = 7.dp.toPx()
        for(x in listOf(inset, size.width-inset)) for(y in listOf(inset, size.height-inset)) {
            val point = Offset(x,y)
            drawLine(Color.White, point, Offset(x + (if(x==inset) 2 else -2)*inset,y), 3.dp.toPx())
            drawLine(Color.White, point, Offset(x,y + (if(y==inset) 2 else -2)*inset), 3.dp.toPx())
        }
    }
}

@Composable
internal fun CanvasPhoto(uri: Uri?, encoded: String, modifier: Modifier, scale: ContentScale = ContentScale.Crop,
                         frame: PhotoFrame? = null) {
    val context = LocalContext.current
    var failed by remember(uri, encoded) { mutableStateOf(false) }
    val art by produceState<ImageBitmap?>(null, uri, encoded) {
        value = null
        value = withContext(Dispatchers.IO) {
            runCatching {
                if(uri != null && android.os.Build.VERSION.SDK_INT >= 28) {
                    val source = android.graphics.ImageDecoder.createSource(context.contentResolver, uri)
                    android.graphics.ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
                        val longest = maxOf(info.size.width, info.size.height)
                        if(longest > 1024) decoder.setTargetSampleSize((longest + 1023) / 1024)
                    }.asImageBitmap()
                } else if(uri != null) {
                    val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true; inSampleSize = 1 }
                    context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }
                    opts.inJustDecodeBounds = false
                    while(maxOf(opts.outWidth, opts.outHeight) / opts.inSampleSize > 1024) opts.inSampleSize *= 2
                    context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }?.asImageBitmap()
                } else {
                    val bytes = Base64.decode(encoded, Base64.DEFAULT)
                    BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
                }
            }.getOrNull()
        }
        failed = value == null
    }
    art?.let { image ->
        if(frame == null) Image(image, if(uri != null) "Selected photo" else null, modifier, contentScale = scale)
        else Canvas(modifier.background(Color(0xff14132e))) {
            val sideways = frame.rotation % 180 != 0
            val sx = size.width / (if(sideways) image.height else image.width)
            val sy = size.height / (if(sideways) image.width else image.height)
            val factor = frame.zoom * if(frame.mode == "fit") minOf(sx,sy) else maxOf(sx,sy)
            withTransform({
                translate(size.width * (.5f + frame.x), size.height * (.5f + frame.y))
                rotate(frame.rotation.toFloat(), Offset.Zero)
                scale(factor, factor, Offset.Zero)
            }) {
                drawImage(image, topLeft = Offset(-image.width / 2f, -image.height / 2f))
            }
        }
    }
        ?: Box(modifier, contentAlignment = Alignment.Center) {
            if(failed) Text(if(uri != null) "Choose the photo again" else "Preview unavailable", fontSize = 12.sp)
        }
}

@Composable
internal fun StudioCanvas(quote: JSONObject, viewing: Boolean, busy: Boolean, error: String, original: Uri?,
                          stock: List<JSONObject>, photos: MutableMap<String, Uri>, balance: Long?, back: (JSONArray) -> Unit, upload: suspend (Uri) -> String, submit: (JSONArray) -> Unit) {
    val scenes = quote.getJSONArray("scenes")
    val cost = quote.optLong("credits")
    val insufficient = balance != null && cost > balance
    val rows = remember(quote) { mutableStateListOf<JSONObject>().apply {
        repeat(scenes.length()) { add(JSONObject(scenes.getJSONObject(it).toString())) }
    } }
    var index by remember(viewing) { mutableIntStateOf(0) }
    var tab by remember { mutableStateOf(if(rows.first().has("photo_id")) "Photo" else "Text") }
    var playing by remember(viewing) { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val row = rows[index]
    val frame = PhotoFrame.read(row)
    val hasPhoto = row.optString("photo_id").isNotBlank()
    fun updateFrame(next: PhotoFrame) {
        rows[index] = JSONObject(rows[index].toString()).put("frame", next.json())
    }
    val disabled = busy || saving
    fun snapshot() = JSONArray(rows.map { scene ->
        JSONObject(scene.toString()).apply { if (!has("photo_id")) put("photo_id", "") }
    })
    val count = rows.joinToString(" ") { it.optString("narration") }.length
    val valid = count <= 330 && rows.all { it.optString("title").isNotBlank() && it.optString("narration").isNotBlank() }
    var discard by remember { mutableStateOf(false) }
    fun leave() {
        playing = false
        if (valid || viewing) back(snapshot()) else discard = true
    }
    if (discard) AlertDialog(
        onDismissRequest = { discard = false },
        title = { Text("Leave the storyboard?") },
        text = { Text("Your incomplete edits will be discarded. You can keep editing to finish the scene.") },
        confirmButton = { TextButton(onClick = { back(scenes) }) { Text("Discard edits") } },
        dismissButton = { TextButton(onClick = { discard = false }) { Text("Keep editing") } },
    )
    BackHandler { if(!disabled) leave() }
    fun moveScene(to: Int) {
        if (disabled || to !in rows.indices) return
        rows.add(to, rows.removeAt(index))
        index = to
    }
    var removing by remember { mutableStateOf(false) }
    if (removing) AlertDialog(
        onDismissRequest = { removing = false },
        title = { Text("Remove scene " + (index + 1) + "?") },
        text = { Text(row.optString("title").ifBlank { "This removes the scene and its voiceover." }) },
        confirmButton = { TextButton(onClick = {
            rows.removeAt(index)
            index = index.coerceAtMost(rows.lastIndex)
            removing = false
        }) { Text("Remove") } },
        dismissButton = { TextButton(onClick = { removing = false }) { Text("Keep") } },
    )
    fun change(field: String, value: String) { rows[index] = JSONObject(rows[index].toString()).put(field, value) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if(uri != null) scope.launch {
            saving = true
            try {
                val id = upload(uri)
                photos[id] = uri
                change("photo_id", id)
                updateFrame(PhotoFrame())
                problem = ""
            } catch(e: CancellationException) { throw e }
            catch(e: Exception) { problem = e.message ?: "Photo upload failed" }
            finally { saving = false }
        }
    }
    if(saving) AuroraLoader("Saving your photo")
    LaunchedEffect(playing, index) {
        if(playing) {
            delay(row.getInt("duration_seconds") * 1000L)
            if(index == rows.lastIndex) playing = false else index++
        }
    }
    val shape = RoundedCornerShape(18.dp)
    val ratio = when(quote.optString("aspect_ratio")) { "16:9" -> 16f/9; "1:1" -> 1f; else -> 9f/16 }
    @Composable fun picture(i: Int, modifier: Modifier) {
        val item = rows[i]
        val uri = if(item.optString("photo_id").isNotBlank()) photos[item.optString("photo_id")] ?: original else null
        val clip = stock.getOrNull(item.optInt("stock_index", i))
        if(uri == null && clip != null) StockThumbnail(clip.getString("thumbnail"), modifier)
        else if (uri == null && !item.has("picture")) Box(modifier.background(StudioColors.surface))
        else CanvasPhoto(uri, quote.optJSONObject("artwork")?.optString(item.optString("picture")).orEmpty(), modifier, frame = if(uri != null) PhotoFrame.read(item) else null)
    }
    Column(Modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(enabled = !disabled, onClick = ::leave) { Text("←", fontSize = 24.sp) }
            Text(if(viewing) "04   Review video" else "03   Storyboard", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        }
        Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Box(Modifier.heightIn(max = if(viewing) 440.dp else 340.dp).aspectRatio(ratio).clip(shape).background(Color(0xff14132e))) {
                picture(index, Modifier.matchParentSize())
                Box(Modifier.matchParentSize().background(Color(0x48000000)))
                val anchor = when(row.optString("position")) { "Bottom" -> Alignment.BottomCenter; "Middle" -> Alignment.Center; else -> Alignment.TopCenter }
                val ink = when(row.optString("colour")) { "White" -> Color.White; "Pink" -> Color(0xffffabd5); else -> Color(0xffffe1a0) }
                Text(row.getString("title"), Modifier.align(anchor).padding(horizontal = 10.dp, vertical = 32.dp)
                    .then(if(!viewing && tab == "Text") Modifier.border(1.dp, Color(0xffcd98ff)) else Modifier)
                    .clickable(enabled = !viewing) { tab = "Text" }.padding(5.dp), color = ink, textAlign = TextAlign.Center,
                    fontFamily = if(row.optString("font") == "Elegant") FontFamily.Cursive else FontFamily.SansSerif,
                    fontWeight = FontWeight.Bold, fontSize = if(row.optString("title").length > 36) 16.sp else 22.sp)
                val timing = if(viewing) " · ~${row.getInt("duration_seconds")}s" else ""
                Text("${index+1} / ${rows.size}$timing", Modifier.align(Alignment.TopEnd).padding(6.dp).background(Color(0xaa000000), shape).padding(6.dp), color = Color.White)
                if(!viewing && !disabled && tab == "Photo" && hasPhoto)
                    PhotoGestures(index, frame, Modifier.matchParentSize(), ::updateFrame)
            }
            if(!viewing && tab == "Photo" && hasPhoto)
                Text("Drag to move · Pinch or drag corners to resize", fontSize = 12.sp, color = StudioColors.primary)
            SceneStrip(rows.size, index, ratio, disabled, { index = it; playing = false }) { i, modifier -> picture(i, modifier) }
            if(viewing) {
                TextButton(onClick = { if(!playing && index == rows.lastIndex) index = 0; playing = !playing }) {
                    Text(if(playing) "Pause preview" else "▶  Preview scenes")
                }
                Text("${rows.size} scenes · ~${quote.optInt("duration_seconds")} sec · ${quote.optString("aspect_ratio")}", fontWeight = FontWeight.Bold)
                Text(quote.optString("selection"), color = StudioColors.primary)
                Text(row.optString("narration"), textAlign = TextAlign.Center)
                Text("Scene preview is silent. Your final video includes the voiceover.", color = Muted, style = MaterialTheme.typography.bodySmall)
                TextButton(enabled = !disabled, onClick = ::leave) { Text("Edit canvas") }
            } else {
                Text("Scene " + (index + 1) + " of " + rows.size + "  ·  4–12 scenes", color = StudioColors.primary)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    item { TextButton(enabled = !disabled && index > 0, onClick = { moveScene(index - 1) }) { Text("← Earlier") } }
                    item { TextButton(enabled = !disabled && index < rows.lastIndex, onClick = { moveScene(index + 1) }) { Text("Later →") } }
                    item { TextButton(enabled = !disabled && rows.size < 12, onClick = {
                        rows.add(index + 1, JSONObject().put("title", "").put("narration", "")
                            .put("photo_id", "").put("stock_index", -1).put("position", "Middle")
                            .put("font", "Bold").put("colour", "White"))
                        index++
                        tab = "Text"
                    }) { Text("+ Scene") } }
                    item { TextButton(enabled = !disabled && rows.size > 4, onClick = { removing = true }) { Text("Remove") } }
                }
                if (!row.has("picture") && !hasPhoto) Text("Add a title and voiceover. Artwork appears at review.", color = Muted)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for(label in listOf("Text","Photo","Voice")) FilterChip(tab == label, { tab = label }, { Text(label) }, Modifier.weight(1f), enabled = !disabled)
                }
                if(tab == "Photo") {
                    if(hasPhoto) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                            for(mode in listOf("fit", "fill")) FilterChip(frame.mode == mode,
                                { updateFrame(PhotoFrame(mode = mode, rotation = frame.rotation)) },
                                { Text(mode.replaceFirstChar { it.uppercase() }) })
                            TextButton(onClick = { updateFrame(frame.copy(rotation = (frame.rotation + 90) % 360)) }) { Text("Rotate") }
                            TextButton(onClick = { updateFrame(PhotoFrame()) }) { Text("Reset") }
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Slider(frame.zoom, { updateFrame(frame.copy(zoom = it)) }, Modifier.weight(1f), valueRange = .5f..3f)
                            Text("${(frame.zoom*100).toInt()}%")
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        OutlinedButton(onClick = { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) {
                            Text(if(hasPhoto) "Replace photo" else "Add photo")
                        }
                        if(hasPhoto) TextButton(onClick = { change("photo_id", ""); updateFrame(PhotoFrame()) }) { Text("Remove") }
                    }
                } else {
                    val field = if(tab == "Text") "title" else "narration"
                    OutlinedTextField(row.optString(field), { if(it.length <= (if(tab == "Text") 96 else 330)) change(field, it) },
                        label = { Text(if(tab == "Text") "On-screen title" else "Voiceover · $count / 330") }, modifier = Modifier.fillMaxWidth(), shape = shape)
                    if(tab == "Text") LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        for((key, choices) in mapOf("font" to listOf("Elegant","Bold"), "colour" to listOf("Gold","White","Pink"), "position" to listOf("Top","Middle","Bottom"))) {
                            item { OutlinedButton(onClick = { change(key, choices[(choices.indexOf(row.optString(key))+1)%choices.size]) }) { Text(row.optString(key)) } }
                        }
                    }
                }
            }
        }
        if(!valid || error.isNotBlank() || problem.isNotBlank()) Text(error.ifBlank { problem.ifBlank { "Fill each scene and keep narration within 330 characters." } }, color = MaterialTheme.colorScheme.error)
        if (viewing) StudioCost(cost, balance, quote.optString("plan_usage"))
        Button(onClick = { playing = false; submit(snapshot()) }, enabled = !disabled && valid, modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp).heightIn(min = 50.dp)) {
            Text(if(!viewing) "Review video →" else if(LocalPlan.current != null) "Create video" else if(insufficient) "Upgrade Plan · $cost credits needed" else if(cost == 0L) "Create video · Free allowance" else "Create video · $cost credits")
        }
    }
}

@Composable
private fun SceneStrip(count: Int, selected: Int, ratio: Float, disabled: Boolean, select: (Int) -> Unit,
                       picture: @Composable (Int, Modifier) -> Unit) {
    val state = androidx.compose.foundation.lazy.rememberLazyListState()
    LaunchedEffect(selected) {
        if(state.layoutInfo.visibleItemsInfo.none { it.index == selected }) state.scrollToItem(selected)
    }
    val shape = RoundedCornerShape(10.dp)
    LazyRow(Modifier.fillMaxWidth(), state = state,
        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)) {
        items(count) { i ->
            Box(Modifier.height(if(ratio < 1f) 88.dp else 52.dp).aspectRatio(ratio).clip(shape)
                .border(if(i == selected) 3.dp else 0.dp, StudioColors.primary, shape)
                .clickable(enabled = !disabled) { select(i) }) {
                picture(i, Modifier.matchParentSize())
            }
        }
    }
}
