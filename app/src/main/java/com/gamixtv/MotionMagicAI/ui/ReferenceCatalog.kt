package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.ui.layout.ContentScale
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.gamixtv.MotionMagicAI.MotionViewModel
import com.gamixtv.MotionMagicAI.Screen
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.data.HomeBanner
import com.gamixtv.MotionMagicAI.cloud.CloudJob
import com.gamixtv.MotionMagicAI.cloud.CloudRate
import androidx.compose.ui.platform.LocalContext

private data class CatalogTool(val title: String, val subtitle: String, val icon: ImageVector, val destination: Screen, val artwork: Artwork)
private val mainCatalogTools = listOf(
    CatalogTool("Create Image", "Imagine it. Create it.", Icons.Rounded.Image, Screen.CREATE_IMAGE, Artwork.Beach),
    CatalogTool("Image to Video", "Animate your photo", Icons.Rounded.SmartDisplay, Screen.IMAGE, Artwork.Cinematic),
    CatalogTool("Text to Video", "Your words, in motion", Icons.Rounded.Title, Screen.TEXT, Artwork.Anime),
    CatalogTool("Continue Story", "Make the next scene", Icons.Rounded.VideoLibrary, Screen.STORY, Artwork.Love),
)

@Composable
fun ReferenceCatalogScreen(vm: MotionViewModel, templatePage: Boolean) {
    ObserveTemplateCatalogue(vm)
    LaunchedEffect(vm.activeAccountId, templatePage) {
        if(!templatePage) vm.refreshHomeActiveJobs()
    }
    var preview by remember { mutableStateOf<Template?>(null) }
    if(!templatePage) ReviewPromptHost(vm, enabled = preview == null)
    LaunchedEffect(vm.showcaseTemplates) {
        preview?.remoteId?.let { id -> preview = vm.showcaseTemplates.firstOrNull { it.remoteId == id } }
    }
    ReferenceCatalogContent(vm.walletCredits, vm.settings.themeMode, vm.showcaseTemplates,
        templatePage, vm::toggleTheme, { destination -> if(destination == Screen.TEMPLATES) vm.tab(destination) else vm.go(destination) }, { preview = it },
        banners = vm.homeBanners, bannersActive = preview == null,
        activeJobs = vm.cloudJobs.filter { it.isGenerating && it.kind in setOf("image", "video") },
        openProjects = { vm.go(Screen.PROJECTS) }, photoRates = vm.cloudRates,
        openPhotoTool = { rate ->
            vm.updateImageDraft(vm.imageDraft.copy(imageModelId = rate.modelId, imageQuality = rate.size,
                aspect = rate.ratios.first(), templateId = null, requiresReference = false))
            vm.go(Screen.CREATE_IMAGE)
        })
    preview?.let { item -> TemplatePreviewSheet(item, item.mode, { preview = null }) {
        vm.useTemplate(item.art, item.name, item.promptFor(item.mode), item.mode, item.aspect, item.duration,
            item.modelId, item.resolution, item.generatedAudio, item.remoteId, item.requiresReference)
        preview = null
    } }
}

@Composable
internal fun ReferenceCatalogContent(credits: Long?, theme: ThemeMode, entries: List<Template>, templatePage: Boolean,
    toggleTheme: () -> Unit, navigate: (Screen) -> Unit, preview: (Template) -> Unit,
    banners: List<HomeBanner>? = null, bannersActive: Boolean = true,
    activeJobs: List<CloudJob> = emptyList(), openProjects: () -> Unit = {},
    photoRates: List<CloudRate> = emptyList(), openPhotoTool: (CloudRate) -> Unit = {}) {
    var homeCategory by rememberSaveable { mutableStateOf("All") }
    var searching by rememberSaveable { mutableStateOf(false) }
    var expanded by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    val colors = StudioColors
    val context = LocalContext.current
    val bannerRows = banners ?: remember { HomeBannerCatalogue.bundled(context) }
    val listState = rememberLazyListState()
    val bannerVisible by remember { derivedStateOf { listState.layoutInfo.visibleItemsInfo.any { it.key == "home-banners" } } }
    Column(Modifier.fillMaxSize().background(colors.background)) {
        CatalogHeader(credits, theme, toggleTheme, { navigate(Screen.PLANS) }) { searching = !searching }
        if(templatePage || searching) OutlinedTextField(query, { query = it }, label = { Text(tr("Search templates")) }, singleLine = true,
            trailingIcon = { IconButton(onClick = { query = ""; searching = false }) { Icon(Icons.Rounded.Close, "Close search") } },
            shape = PanelShape, modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp))
        LazyColumn(Modifier.weight(1f).testTag("home-catalog"), state = listState, contentPadding = PaddingValues(bottom = 20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            if(entries.isEmpty()) item {
                Text("Templates are currently unavailable. Try again shortly.", color = Muted, modifier = Modifier.padding(16.dp))
            }
            if(!templatePage && query.isBlank()) {
                item(key = "home-hero") { StudioHomeHero(bannersActive && !searching) { navigate(Screen.IMAGE) } }

                item {
                    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        mainCatalogTools.chunked(if(LocalConfiguration.current.screenWidthDp >= 700) 4 else 2).forEach { row ->
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                row.forEach { tool -> CatalogCreationCard(tool, Modifier.weight(1f)) { navigate(tool.destination) } }
                            }
                        }
                    }
                }
                if(activeJobs.isNotEmpty()) item(key = "home-active-generation") {
                    ActiveGenerationCard(activeJobs.first(), activeJobs.size, openProjects,
                        Modifier.padding(horizontal = 16.dp))
                }
                item(key = "home-long-story") { LongStoryHomeCard(Modifier.padding(horizontal = 16.dp)) { navigate(Screen.LONG_STORY) } }
                if(photoRates.any { it.kind == "image" && it.modelId.startsWith("photo-") && it.ratios.isNotEmpty() }) {
                    item(key = "home-photo-tools") { PhotoToolsCards(photoRates, openPhotoTool) }
                }
                item {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                        RoundCatalogTool("Voice", Icons.Rounded.Mic) { navigate(Screen.VOICE) }
                        RoundCatalogTool("Templates", Icons.Rounded.Layers) { navigate(Screen.TEMPLATES) }
                        RoundCatalogTool("Projects", Icons.Rounded.AutoAwesome) { navigate(Screen.PROJECTS) }
                        RoundCatalogTool("More", Icons.Rounded.GridView) { expanded = !expanded }
                    }
                }
                if(expanded) item {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        OutlinedButton(onClick = { navigate(Screen.SETTINGS) }, Modifier.weight(1f)) { Text(tr("Settings")) }
                        OutlinedButton(onClick = { navigate(Screen.PLANS) }, Modifier.weight(1f)) { Text(tr("Add credits")) }
                    }
                }
            }
            if(!templatePage && query.isBlank()) {
                val uploaded = bannerRows.filter { it.bundledFile == null && it.imageUrl != null }
                if(uploaded.isNotEmpty()) item(key = "home-banners") { HomeBannerCarousel(uploaded, bannersActive && bannerVisible && !searching, navigate) }
                item(key = "home-inspiration") {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text("Find your next inspiration", Modifier.weight(1f), fontWeight = FontWeight.Bold, fontSize = 19.sp)
                            TextButton(onClick = { navigate(Screen.TEMPLATES) }) { Text(tr("View all")) }
                        }
                        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            items(listOf("All") + entries.map { it.category }.distinct(), key = { it }) { category ->
                                FilterChip(selected = homeCategory == category, onClick = { homeCategory = category }, label = { Text(category) },
                                    modifier = Modifier.heightIn(min = 44.dp))
                            }
                        }
                    }
                }
            }
            val selectedCategory = homeCategory.takeIf { value -> value == "All" || entries.any { it.category == value } } ?: "All"
            val groups = if(query.isNotBlank()) listOf("Search results" to entries.filter { it.name.contains(query, true) || it.category.contains(query, true) })
                else if(templatePage) entries.groupBy { it.category }.toList()
                else listOf("Inspiration" to entries.filter { selectedCategory == "All" || it.category == selectedCategory }.take(10))
            groups.forEach { (title, options) ->
                if(templatePage || query.isNotBlank()) item(key = "heading-$title") {
                    Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(title, Modifier.weight(1f), fontSize = 19.sp, fontWeight = FontWeight.Bold)
                        if(!templatePage) TextButton(onClick = { navigate(Screen.TEMPLATES) }) { Text(tr("View all"), color = colors.primary) }
                    }
                }
                if(options.isEmpty()) item { Text("No templates match your search.", color = Muted, modifier = Modifier.padding(16.dp)) }
                else if(templatePage) {
                    items(options.chunked(2), key = { row -> "$title:${row.first().remoteId ?: row.first().name}" }) { row ->
                        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            row.forEach { entry -> TemplatePosterCard(entry, Modifier.weight(1f).aspectRatio(.78f)) { preview(entry) } }
                            if(row.size == 1) Spacer(Modifier.weight(1f))
                        }
                    }
                } else item {
                    LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        items(options, key = { it.remoteId ?: it.name }) { entry -> TemplatePosterCard(entry, Modifier.width(132.dp).height(174.dp)) { preview(entry) } }
                    }
                }
            }
        }
    }
}

@Composable
private fun PhotoToolsCards(rates: List<CloudRate>, open: (CloudRate) -> Unit) {
    val groups = listOf(
        Triple("photo-upscale-", "Upscale", "brand-v3-photo.webp"),
        Triple("photo-portrait-", "Restore Portrait", "brand-v3-image.webp"),
        Triple("photo-background-", "Remove Background", "brand-v3-story.webp"),
        Triple("photo-filter-", "AI Filters", "brand-v3-text.webp"),
    )
    var options by remember { mutableStateOf<List<CloudRate>>(emptyList()) }
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(tr("Photo Tools"), style = MaterialTheme.typography.titleLarge)
        groups.forEach { (prefix, title, artwork) ->
            val available = rates.filter { it.kind == "image" && it.modelId.startsWith(prefix) && it.ratios.isNotEmpty() }
            if(available.isNotEmpty()) Surface(onClick = {
                if(available.size == 1) open(available.first()) else options = available
            }, shape = PanelShape, border = studioOutline(), color = Panel) {
                Row(Modifier.fillMaxWidth().background(studioPanelBrush()).padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    StudioArtwork(artwork, Modifier.size(width = 72.dp, height = 52.dp).clip(RoundedCornerShape(10.dp)), ContentScale.Crop)
                    Text(tr(title), Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                    Icon(Icons.Rounded.ChevronRight, null, tint = StudioColors.primary)
                }
            }
        }
    }
    if(options.isNotEmpty()) AlertDialog(
        onDismissRequest = { options = emptyList() },
        title = { Text(tr("Choose a photo tool")) },
        text = {
            Column {
                options.forEach { rate ->
                    TextButton(onClick = { options = emptyList(); open(rate) }) { Text(rate.title) }
                }
            }
        },
        confirmButton = { TextButton(onClick = { options = emptyList() }) { Text(tr("Cancel")) } },
    )
}

@Composable
internal fun CatalogHeader(credits: Long?, theme: ThemeMode, toggleTheme: () -> Unit, addCredits: () -> Unit, search: () -> Unit) {
    val colors = StudioColors
    Row(Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(horizontal = 12.dp), verticalAlignment = Alignment.CenterVertically) {

        Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            MagicLogo(Modifier.size(34.dp))
            Text("MotionMagic AI", fontSize = 13.sp, fontWeight = FontWeight.Bold, letterSpacing = (-.5).sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Surface(onClick = addCredits, color = colors.field, shape = CircleShape, border = BorderStroke(1.dp, colors.border), modifier = Modifier.testTag("credit-balance")) {
            Row(Modifier.heightIn(min = 44.dp).padding(start = 8.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.Bolt, null, tint = Color(0xFFFFBD32), modifier = Modifier.size(18.dp))
                Text(credits?.let { "%,d".format(it) } ?: "…", color = colors.text, fontSize = 11.sp,
                    fontWeight = FontWeight.Bold, modifier = Modifier.padding(end = 5.dp).widthIn(max = 92.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Box(Modifier.size(28.dp).background(MagicGradient, CircleShape), contentAlignment = Alignment.Center) {
                    Icon(Icons.Rounded.Add, "Add credits", Modifier.size(21.dp), tint = Color.White)
                }
            }
        }
        IconButton(onClick = toggleTheme, modifier = Modifier.size(44.dp).testTag("theme-toggle")) {
            Icon(if(theme == ThemeMode.DARK) Icons.Rounded.LightMode else Icons.Rounded.DarkMode,
                if(theme == ThemeMode.DARK) "Switch to light mode" else "Switch to dark mode", Modifier.size(22.dp), tint = colors.primary)
        }
    }
}


@Composable
private fun RoundCatalogTool(title: String, icon: ImageVector, action: () -> Unit) {
    val colors = StudioColors
    Column(Modifier.width(66.dp).clickable(onClick = action), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(5.dp)) {
        Surface(color = colors.surface, shape = CircleShape, border = BorderStroke(1.dp, colors.border), shadowElevation = if(colors.dark) 0.dp else 2.dp, modifier = Modifier.size(46.dp)) {
            Box(contentAlignment = Alignment.Center) { Icon(icon, null, Modifier.size(23.dp), tint = if(title == "Projects") colors.primary else colors.text) }
        }
        Text(title, color = colors.text, fontSize = 11.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun ActiveGenerationCard(job: CloudJob, activeCount: Int, openProjects: () -> Unit, modifier: Modifier = Modifier) {
    val colors = StudioColors
    Surface(onClick = openProjects, color = colors.surface, shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, colors.border), modifier = modifier.fillMaxWidth().testTag("home-active-generation")) {
        Column(Modifier.fillMaxWidth().background(studioPanelBrush()).padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(Modifier.size(29.dp).clip(RoundedCornerShape(9.dp)).background(colors.selected), contentAlignment = Alignment.Center) {
                    Icon(Icons.Rounded.AutoAwesome, null, tint = colors.primary, modifier = Modifier.size(17.dp))
                }
                Text("CREATING NOW", color = colors.primary, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                Spacer(Modifier.weight(1f))
                if(activeCount > 1) Text("${activeCount} active", color = colors.muted, fontSize = 10.sp)
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                ProjectThumbnail(job.previewPath, job.kind == "video", modifier = Modifier.size(76.dp))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(job.title.ifBlank { if(job.kind == "image") "Your image" else "Your video" },
                        fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(job.statusLabel, color = colors.muted, fontSize = 11.sp, lineHeight = 15.sp,
                        maxLines = 2, overflow = TextOverflow.Ellipsis)
                    Text(if(job.kind == "image") "AI image" else "AI video", color = colors.primary, fontSize = 10.sp, fontWeight = FontWeight.Medium)
                }
            }
            if(job.storyScenesTotal > 0) {
                LinearProgressIndicator(progress = { job.storyScenesDone.toFloat() / job.storyScenesTotal.coerceAtLeast(1) },
                    modifier = Modifier.fillMaxWidth().height(4.dp), color = colors.primary, trackColor = colors.border)
            } else {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth().height(4.dp), color = colors.primary, trackColor = colors.border)
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if(job.storyScenesTotal > 0) "${job.storyScenesDone} of ${job.storyScenesTotal} scenes ready" else "You can keep creating while this runs",
                    Modifier.weight(1f), color = colors.muted, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("View projects", color = colors.primary, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                Icon(Icons.Rounded.ChevronRight, null, tint = colors.primary, modifier = Modifier.size(18.dp))
            }
        }
    }
}

@Composable
private fun CatalogCreationCard(tool: CatalogTool, modifier: Modifier, action: () -> Unit) {
    val colors = StudioColors
    Surface(onClick = action, color = colors.surface, shape = RoundedCornerShape(20.dp),
        border = BorderStroke(1.dp, colors.border), modifier = modifier) {
        Box {
            val image = when(tool.destination) { Screen.CREATE_IMAGE -> "image"; Screen.IMAGE -> "photo"; Screen.TEXT -> "text"; else -> "story" }
            StudioArtwork("brand-v3-$image.webp", Modifier.fillMaxWidth().aspectRatio(1.5f), ContentScale.Fit, description = tool.title)
            Box(Modifier.matchParentSize().background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xEE080B19)))))
            Column(Modifier.align(Alignment.BottomStart).padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Icon(tool.icon, null, Modifier.size(18.dp), tint = Color.White)
                    Text(tr(tool.title), color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

@Composable
private fun StudioHomeHero(active: Boolean = true, open: () -> Unit) { AnimatedHomeHero(active, open) }

@Composable
fun TemplatePosterCard(template: Template, modifier: Modifier = Modifier, action: () -> Unit) {
    Box(modifier.clip(RoundedCornerShape(13.dp)).clickable(onClick = action)) {
        ShowcasePoster(template, Modifier.fillMaxSize(), "${template.name} template")
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = .82f)))))
        Text(template.name, color = Color.White, fontSize = 11.sp, lineHeight = 15.sp, fontWeight = FontWeight.SemiBold, maxLines = 2,
            modifier = Modifier.align(Alignment.BottomStart).padding(horizontal = 8.dp, vertical = 10.dp))
    }
}
