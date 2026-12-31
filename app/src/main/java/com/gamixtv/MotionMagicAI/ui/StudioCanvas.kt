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

@Composable
private fun CanvasPhoto(uri: Uri?, encoded: String, modifier: Modifier) {
    val context = LocalContext.current
    val art by produceState<ImageBitmap?>(null, uri, encoded) {
        value = withContext(Dispatchers.IO) {
            runCatching {
                if(uri != null) {
                    val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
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
    }
    art?.let { Image(it, null, modifier, contentScale = ContentScale.Crop) } ?: Spacer(modifier)
}

@Composable
internal fun StudioCanvas(quote: JSONObject, viewing: Boolean, busy: Boolean, error: String, original: Uri?,
                          stock: List<JSONObject>, back: () -> Unit, upload: suspend (Uri) -> String, submit: (JSONArray) -> Unit) {
    val scenes = quote.getJSONArray("scenes")
    val rows = remember(quote) { mutableStateListOf<JSONObject>().apply {
        repeat(scenes.length()) { add(JSONObject(scenes.getJSONObject(it).toString())) }
    } }
    var index by remember(viewing) { mutableIntStateOf(0) }
    var tab by remember { mutableStateOf("Text") }
    var playing by remember(viewing) { mutableStateOf(false) }
    var saving by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    val photos = remember { mutableStateMapOf<Int, Uri>() }
    val row = rows[index]
    val disabled = busy || saving
    BackHandler { if(!disabled) back() }
    fun change(field: String, value: String) { rows[index] = JSONObject(rows[index].toString()).put(field, value) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if(uri != null) scope.launch {
            saving = true
            try {
                change("photo_id", upload(uri))
                photos[index] = uri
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
    val count = rows.joinToString(" ") { it.optString("narration") }.length
    val valid = count <= 330 && rows.all { it.optString("title").isNotBlank() && it.optString("narration").isNotBlank() }
    @Composable fun picture(i: Int, modifier: Modifier) {
        val item = rows[i]
        val uri = if(item.optString("photo_id").isNotBlank()) photos[i] ?: original else null
        if(uri == null && stock.getOrNull(i) != null) StockThumbnail(stock[i].getString("thumbnail"), modifier)
        else CanvasPhoto(uri, quote.optJSONObject("artwork")?.optString(item.optString("picture")).orEmpty(), modifier)
    }
    Column(Modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(enabled = !disabled, onClick = back) { Text("←", fontSize = 24.sp) }
            Text(if(viewing) "Review video" else "Edit on canvas", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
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
            }
            if(viewing) {
                TextButton(onClick = { if(!playing && index == rows.lastIndex) index = 0; playing = !playing }) {
                    Text(if(playing) "Pause preview" else "▶  Preview scenes")
                }
                Text("${rows.size} scenes · ~${quote.optInt("duration_seconds")} sec · ${quote.optString("aspect_ratio")}", fontWeight = FontWeight.Bold)
                Text(quote.optString("selection"), color = StudioColors.primary)
                Text(row.optString("narration"), textAlign = TextAlign.Center)
                TextButton(enabled = !disabled, onClick = back) { Text("Edit canvas") }
            } else {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    for(label in listOf("Text","Photo","Voice")) FilterChip(tab == label, { tab = label }, { Text(label) }, Modifier.weight(1f), enabled = !disabled)
                }
                if(tab == "Photo") {
                    OutlinedButton(onClick = { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) { Text("Replace scene photo") }
                    if(row.optString("photo_id").isNotBlank()) TextButton(onClick = { change("photo_id", ""); photos.remove(index) }) { Text("Restore artwork") }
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
            LazyRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(rows.size) { i ->
                    Box(Modifier.size(96.dp, 64.dp).clip(shape).border(if(i==index) 3.dp else 0.dp, StudioColors.primary, shape)
                        .clickable(enabled = !disabled) { index = i; playing = false }) { picture(i, Modifier.matchParentSize()) }
                }
            }
        }
        if(!valid || error.isNotBlank() || problem.isNotBlank()) Text(error.ifBlank { problem.ifBlank { "Fill each scene and keep narration within 330 characters." } }, color = MaterialTheme.colorScheme.error)
        val cost = quote.optLong("credits")
        Button(onClick = { playing = false; submit(JSONArray(rows.toList())) }, enabled = !disabled && valid, modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp).heightIn(min = 50.dp)) {
            Text(if(!viewing) "Review video →" else if(cost == 0L) "Create video · Free allowance" else "Create video · $cost credits")
        }
    }
}
