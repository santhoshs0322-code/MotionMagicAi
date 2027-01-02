package com.gamixtv.MotionMagicAI.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.R
import com.gamixtv.MotionMagicAI.data.ThemeMode
import androidx.compose.ui.graphics.lerp

internal const val ClassicStudio = com.gamixtv.MotionMagicAI.BuildConfig.VIDEO_STUDIO_HOME_PREVIEW
internal val ClassicGradient = Brush.horizontalGradient(listOf(Color(0xFFEAD4FF), Color(0xFFB39AFF)))
val Ink: Color @Composable get() = StudioColors.background
val Panel: Color @Composable get() = StudioColors.surface
val Muted: Color @Composable get() = StudioColors.muted
val Violet: Color @Composable get() = StudioColors.primary
val Pink: Color @Composable get() = StudioColors.primary
val Blue = Color(0xFF198DFF)
// White labels retain contrast across every stop in both themes.
val MagicGradient = Brush.horizontalGradient(listOf(Color(0xFFA51FC7), Color(0xFF6337C8), Color(0xFF006D99)))
val PanelShape = RoundedCornerShape(20.dp)

@Composable
internal fun studioPanelBrush(selected: Boolean = false): Brush {
    val colors = StudioColors
    if(ClassicStudio) return Brush.horizontalGradient(listOf(if(selected) colors.selected else colors.surface, colors.field))
    return Brush.linearGradient(listOf(
        if(selected) colors.selected else lerp(colors.surface, colors.primary, if(colors.dark) .09f else .035f),
        colors.surface,
        lerp(colors.surface, Color(0xFF269CC8), if(colors.dark) .12f else .045f),
    ))
}

@Composable
internal fun studioOutline(selected: Boolean = false): BorderStroke {
    val colors = StudioColors
    return if(selected && colors.dark) BorderStroke(1.5.dp, Brush.linearGradient(listOf(colors.primary, Color(0xFF61D5F4))))
    else BorderStroke(1.dp, if(selected) colors.primary else colors.border)
}

@Composable
internal fun Modifier.studioAction(shape: RoundedCornerShape, enabled: Boolean = true, keepDisabledAccent: Boolean = false): Modifier =
    clip(shape).background(when {
        enabled -> MagicGradient
        keepDisabledAccent -> Brush.linearGradient(listOf(Color(0xFF512586), Color(0xFF23457D)))
        else -> Brush.linearGradient(listOf(StudioColors.field, StudioColors.field))
    }).border(BorderStroke(1.dp, if(enabled || keepDisabledAccent) Color.White.copy(alpha = .28f) else StudioColors.border), shape)

data class StudioTone(val start: Color, val end: Color, val accent: Color) {
    val gradient: Brush get() = Brush.linearGradient(listOf(start, end))
}

@Composable
fun studioTone(title: String): StudioTone {
    val original = when {
    title.contains("Image to Video") || title.contains("Kling") -> StudioTone(Color(0xFFC52F95), Color(0xFF6428C4), Color(0xFFFFB3E6))
    title.contains("Create Image") || title.contains("Nano") -> StudioTone(Color(0xFF7A37E8), Color(0xFF3332AD), Color(0xFFD8C1FF))
    title.contains("Text to Video") || title.contains("Gemini") -> StudioTone(Color(0xFF245FD5), Color(0xFF3E26A7), Color(0xFFABDFFF))
    title.contains("Voice", true) || title.contains("Audio") -> StudioTone(Color(0xFF087D91), Color(0xFF2442A0), Color(0xFF99F4EC))
    else -> StudioTone(Color(0xFF8B39C6), Color(0xFF472799), Color(0xFFE8BDFF))
    }
    val colors = StudioColors
    return StudioTone(lerp(colors.surface, original.start, if(colors.dark) .12f else .035f),
        lerp(colors.field, original.end, if(colors.dark) .1f else .025f), colors.primary)
}

// Bundled static weights keep the same typography offline on every supported Android version.
private val MotionFontFamily = FontFamily(
    Font(R.font.plus_jakarta_sans_regular, FontWeight.Normal),
    Font(R.font.plus_jakarta_sans_medium, FontWeight.Medium),
    Font(R.font.plus_jakarta_sans_semibold, FontWeight.SemiBold),
    Font(R.font.plus_jakarta_sans_bold, FontWeight.Bold),
)

private val StudioTypography = Typography(
    displayLarge = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Bold, fontSize = 48.sp, lineHeight = 58.sp, letterSpacing = (-1.5).sp),
    displayMedium = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Bold, fontSize = 42.sp, lineHeight = 50.sp, letterSpacing = (-1).sp),
    displaySmall = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Bold, fontSize = 36.sp, lineHeight = 44.sp, letterSpacing = (-.8).sp),
    headlineLarge = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Bold, fontSize = 30.sp, lineHeight = 38.sp, letterSpacing = (-.8).sp),
    headlineMedium = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Bold, fontSize = 26.sp, lineHeight = 34.sp, letterSpacing = (-.6).sp),
    headlineSmall = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.SemiBold, fontSize = 22.sp, lineHeight = 30.sp, letterSpacing = (-.4).sp),
    titleLarge = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.SemiBold, fontSize = 20.sp, lineHeight = 28.sp, letterSpacing = (-.4).sp),
    titleMedium = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, lineHeight = 23.sp, letterSpacing = (-.2).sp),
    titleSmall = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, lineHeight = 21.sp),
    bodyLarge = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Normal, fontSize = 16.sp, lineHeight = 25.sp),
    bodyMedium = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Normal, fontSize = 14.sp, lineHeight = 22.sp),
    bodySmall = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Normal, fontSize = 12.sp, lineHeight = 19.sp, letterSpacing = .1.sp),
    labelLarge = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, lineHeight = 21.sp),
    labelMedium = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Medium, fontSize = 12.sp, lineHeight = 18.sp, letterSpacing = .1.sp),
    labelSmall = TextStyle(fontFamily = MotionFontFamily, fontWeight = FontWeight.Medium, fontSize = 10.sp, lineHeight = 15.sp, letterSpacing = .2.sp),
)

private val ClassicType = StudioTypography.copy(
    displayLarge = StudioTypography.displayLarge.copy(fontFamily = FontFamily.Serif),
    displayMedium = StudioTypography.displayMedium.copy(fontFamily = FontFamily.Serif),
    displaySmall = StudioTypography.displaySmall.copy(fontFamily = FontFamily.Serif),
    headlineLarge = StudioTypography.headlineLarge.copy(fontFamily = FontFamily.Serif),
    headlineMedium = StudioTypography.headlineMedium.copy(fontFamily = FontFamily.Serif),
    headlineSmall = StudioTypography.headlineSmall.copy(fontFamily = FontFamily.Serif),
    titleLarge = StudioTypography.titleLarge.copy(fontFamily = FontFamily.Serif),
)

@Composable
fun MotionTheme(themeMode: ThemeMode = ThemeMode.DARK, content: @Composable () -> Unit) {
    val colors = when {
        themeMode != ThemeMode.DARK -> LightMotionColors
        ClassicStudio -> DarkMotionColors.copy(background=Color(0xFF0C0D19), surface=Color(0xFF171827),
            field=Color(0xFF202033), border=Color(0xFF39374E), selected=Color(0xFF392658),
            primary=Color(0xFFD6BAFF), muted=Color(0xFFBDBAD1))
        else -> DarkMotionColors
    }
    val scheme = if(colors.dark) darkColorScheme() else lightColorScheme()
    CompositionLocalProvider(LocalMotionColors provides colors) {
        MaterialTheme(colorScheme = scheme.copy(
            primary = colors.primary, onPrimary = if(colors.dark) Color(0xFF19132E) else Color.White,
            primaryContainer = colors.selected, onPrimaryContainer = colors.text,
            secondary = colors.primary, onSecondary = if(colors.dark) Color(0xFF19132E) else Color.White,
            secondaryContainer = colors.selected, onSecondaryContainer = colors.text,
            tertiary = colors.primary, onTertiary = if(colors.dark) Color(0xFF19132E) else Color.White,
            tertiaryContainer = colors.selected, onTertiaryContainer = colors.text,
            background = colors.background, surface = colors.surface,
            surfaceVariant = colors.field, surfaceContainer = colors.surface,
            surfaceContainerLow = colors.surface, surfaceContainerHigh = colors.field,
            surfaceContainerHighest = colors.field, surfaceContainerLowest = colors.background,
            inverseSurface = colors.text, inverseOnSurface = colors.background, surfaceTint = colors.primary,
            onBackground = colors.text, onSurface = colors.text, onSurfaceVariant = colors.muted,
            outline = colors.border, outlineVariant = colors.border, error = colors.error,
        ), typography = if(ClassicStudio) ClassicType else StudioTypography,
            shapes = if(ClassicStudio) Shapes(small=RoundedCornerShape(12.dp),medium=RoundedCornerShape(17.dp),
                large=RoundedCornerShape(22.dp),extraLarge=RoundedCornerShape(26.dp)) else Shapes()) {
            CompositionLocalProvider(LocalContentColor provides colors.text, content = content)
        }
    }
}

enum class Artwork(val x: Int, val y: Int, val width: Int, val height: Int) {
    Portrait(1280, 90, 220, 338),
    Garden(664, 89, 246, 139),
    Cinematic(337, 762, 87, 91),
    Anime(438, 762, 86, 91),
    Love(537, 762, 82, 91),
    Travel(337, 891, 85, 89),
    Birthday(438, 891, 85, 89),
    Cartoon(537, 891, 81, 89),
    Fantasy(1172, 255, 51, 66),
    Beach(962, 255, 55, 66),
    Banner(308, 88, 314, 140)
}

object ArtRepository {
    private var sheet: Bitmap? = null
    private val cache = mutableMapOf<Artwork, Bitmap>()
    @Synchronized fun bitmap(context: Context, artwork: Artwork): Bitmap = cache.getOrPut(artwork) {
        val source = sheet ?: context.assets.open("showcase.png").use { BitmapFactory.decodeStream(it) }.also { sheet = it }
        Bitmap.createBitmap(source, artwork.x, artwork.y, artwork.width, artwork.height)
    }
}

@Composable
fun Art(artwork: Artwork, modifier: Modifier = Modifier, description: String? = null) {
    val context = LocalContext.current
    val bitmap = remember(artwork) { ArtRepository.bitmap(context, artwork).asImageBitmap() }
    Image(bitmap, description, modifier.clip(RoundedCornerShape(13.dp)), contentScale = ContentScale.Crop)
}

@Composable
fun GradientButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier,
                   enabled: Boolean = true, icon: ImageVector = Icons.Rounded.AutoFixHigh, keepDisabledAccent: Boolean = false) {
    if(ClassicStudio) {
        ClassicAction(text, enabled, modifier, onClick)
        return
    }
    Button(onClick = onClick, enabled = enabled,
        modifier = modifier.fillMaxWidth().heightIn(min = 56.dp).studioAction(RoundedCornerShape(16.dp), enabled, keepDisabledAccent),
        shape = RoundedCornerShape(16.dp),
        colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent, disabledContainerColor = Color.Transparent,
            contentColor = Color.White, disabledContentColor = if(keepDisabledAccent) Color(0xFFF2E8FF) else StudioColors.muted),
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 15.dp)) {
        Icon(icon, null, Modifier.size(22.dp))
        Spacer(Modifier.width(10.dp))
        Text(text, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
    }
}

@Composable
fun SectionTitle(title: String, action: String? = null, onAction: () -> Unit = {}) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween) {
        if(ClassicStudio) Text(title, style=MaterialTheme.typography.titleLarge)
        else Text(title, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
        if (action != null) TextButton(onClick = onAction, contentPadding = PaddingValues(horizontal = 4.dp)) {
            Text(action, color = StudioColors.primary, fontSize = 12.sp)
        }
    }
}

@Composable
fun ChoiceChip(label: String, selected: Boolean, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Surface(onClick = onClick, modifier = modifier.heightIn(min = 46.dp), shape = RoundedCornerShape(13.dp),
        color = if (selected) StudioColors.selected else Panel,
        border = BorderStroke(1.dp, if (selected) StudioColors.primary else StudioColors.border)) {
        Box(Modifier.padding(horizontal = 12.dp, vertical = 10.dp), contentAlignment = Alignment.Center) {
            Text(tr(label), fontSize = 13.sp, fontWeight = if(selected) FontWeight.SemiBold else FontWeight.Normal)
        }
    }
}

@Composable
fun TestNotice(text: String = "Free local tools · AI creation uses generation credits", modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(StudioColors.selected)
        .padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Rounded.Science, null, Modifier.size(18.dp), tint = StudioColors.primary)
        Spacer(Modifier.width(9.dp))
        Text(text, color = StudioColors.text, fontSize = 12.sp, lineHeight = 17.sp)
    }
}

@Composable
fun SettingRow(icon: ImageVector, title: String, subtitle: String? = null,
               onClick: () -> Unit = {}, trailing: @Composable (() -> Unit)? = null,
               tint: Color = StudioColors.text) {
    Row(Modifier.fillMaxWidth().heightIn(min = 72.dp).clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, Modifier.size(21.dp), tint = tint)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(tr(title), fontSize = 14.sp, fontWeight = FontWeight.Medium, color = tint)
            if (subtitle != null) Text(tr(subtitle), fontSize = 11.sp, color = Muted)
        }
        if (trailing != null) trailing() else Icon(Icons.Rounded.ChevronRight, null, Modifier.size(18.dp), tint = Muted)
    }
}

@Composable
fun EmptyState(icon: ImageVector, title: String, body: String, action: String, onAction: () -> Unit) {
    Column(Modifier.fillMaxWidth().padding(vertical = 48.dp, horizontal = 16.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(15.dp)) {
        Box(Modifier.size(86.dp).clip(RoundedCornerShape(25.dp)).background(StudioColors.selected), contentAlignment = Alignment.Center) {
            Icon(icon, null, Modifier.size(39.dp), tint = Violet)
        }
        Text(title, fontSize = 21.sp, fontWeight = FontWeight.Bold)
        Text(body, color = Muted, fontSize = 14.sp, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        GradientButton(action, onAction, Modifier.padding(top = 8.dp))
    }
}
