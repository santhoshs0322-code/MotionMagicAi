package com.gamixtv.MotionMagicAI.ui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowForward
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.gamixtv.MotionMagicAI.MotionViewModel

@Composable
internal fun StudioBackButton(onClick: () -> Unit, enabled: Boolean = true, content: @Composable () -> Unit) {
    if(ClassicStudio) FilledTonalIconButton(onClick=onClick, enabled=enabled, content=content)
    else IconButton(onClick=onClick, enabled=enabled, content=content)
}

@Composable
internal fun ClassicAction(label: String, enabled: Boolean, modifier: Modifier = Modifier, click: () -> Unit) {
    val dark = Color(0xff211833)
    val shape = RoundedCornerShape(18.dp)
    Surface(onClick=click,enabled=enabled,modifier=modifier.fillMaxWidth(),shape=shape,color=StudioColors.field) {
        Row(Modifier.then(if(enabled) Modifier.background(ClassicGradient) else Modifier)
            .heightIn(min=56.dp).padding(start=19.dp,end=11.dp,top=9.dp,bottom=9.dp),
            verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            Text(label.removeSuffix(" →"),Modifier.weight(1f),color=if(enabled) dark else Muted,
                fontWeight=FontWeight.Bold,style=MaterialTheme.typography.bodyLarge)
            Box(Modifier.size(34.dp).background(dark,CircleShape),contentAlignment=Alignment.Center) {
                Icon(Icons.AutoMirrored.Rounded.ArrowForward,null,Modifier.size(20.dp),tint=Color.White)
            }
        }
    }
}

@Composable
internal fun PlanBadge(open: () -> Unit) {
    Surface(onClick=open,shape=CircleShape,color=StudioColors.selected,border=BorderStroke(1.dp,StudioColors.border)) {
        Row(Modifier.heightIn(min=42.dp).padding(horizontal=12.dp),verticalAlignment=Alignment.CenterVertically) {
            Text(when(val tier=LocalPlan.current) { null -> "My Plan"; "Free" -> "Free plan"; else -> tier },
                style=MaterialTheme.typography.labelLarge,color=Violet)
            Icon(Icons.Rounded.ChevronRight,null,Modifier.size(18.dp),tint=Violet)
        }
    }
}

@Composable
internal fun PremiumUpgrade(vm: MotionViewModel, reason: String, highest: Boolean, dismiss: () -> Unit, plans: () -> Unit) {
    val avatar = reason.contains("Avatar Video",true)
    val song = reason.contains("Song",true)
    val free = LocalPlan.current == "Free"
    val tiers = vm.studioPlans?.optJSONObject("plan_mode")?.optJSONArray("tiers")
    val feature = if(avatar) "avatar_videos" else "songs"
    val entry = tiers?.let { list -> (0 until list.length()).map { list.getJSONObject(it) }
        .firstOrNull { it.getJSONObject("limits").optInt(feature) > 0 } }
    val lite = entry?.let { vm.monthlyPrices[it.optString("product_id")] }
    Dialog(onDismissRequest=dismiss) {
        Surface(shape=RoundedCornerShape(26.dp),border=BorderStroke(1.dp,StudioColors.border),color=Panel) {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
                horizontalAlignment=Alignment.CenterHorizontally) {
                Box(Modifier.fillMaxWidth().height(176.dp)) {
                    StudioArtwork(when { avatar -> "home-v2-image.webp"; song -> "social-3.webp"; else -> "brand-v3-long.webp" },
                        Modifier.matchParentSize(), ContentScale.Crop)
                    Box(Modifier.matchParentSize().background(Brush.verticalGradient(listOf(Color.Transparent,Color.Transparent,Panel))))
                    IconButton(onClick=dismiss,modifier=Modifier.align(Alignment.TopEnd).padding(8.dp).background(Color.Black.copy(.55f),CircleShape)) {
                        Icon(Icons.Rounded.Close,"Close",tint=Color.White)
                    }
                }
                Column(Modifier.padding(start=18.dp,end=18.dp,bottom=12.dp),horizontalAlignment=Alignment.CenterHorizontally,
                    verticalArrangement=Arrangement.spacedBy(12.dp)) {
                    Text(when { avatar -> "✦  AVATAR VIDEO"; song -> "✦  AI SONG + VIDEO"; else -> "✦  MY PLAN" },
                        color=StudioColors.warning,style=MaterialTheme.typography.labelLarge)
                    Text(when { highest -> "Your plan limit"; avatar -> "Give your portrait a voice."
                        song -> "Turn lyrics into music."; else -> "Upgrade your plan" },
                        textAlign=TextAlign.Center,style=MaterialTheme.typography.headlineMedium)
                    Text(reason,color=Muted,textAlign=TextAlign.Center)
                    if(free && entry != null && (avatar || song)) {
                        val name = entry.getString("name")
                        val limits = entry.getJSONObject("limits")
                        Column(Modifier.fillMaxWidth().background(StudioColors.field,PanelShape).padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
                            Text(if(lite == null) name else "$name · $lite/month",color=Violet,fontWeight=FontWeight.Bold)
                            Text("Monthly ${if(avatar) "avatar" else "song"} videos · ${limits.getInt(feature)}")
                            Text("Up to ${limits.getInt("template_videos")} template videos and ${limits.getInt("images")} images",style=MaterialTheme.typography.bodySmall)
                            Text("All uses share a monthly budget.",color=Muted,style=MaterialTheme.typography.bodySmall)
                        }
                    }
                    ClassicAction(if(highest) "View my plan" else "View monthly plans",true,click=plans)
                    TextButton(onClick=dismiss) { Text("Maybe later") }
                }
            }
        }
    }
}

@Composable
internal fun PictureChoices(options: List<Pair<String,String>>, selected: String, enabled: Boolean, choose: (String)->Unit) {
    val pictures = mapOf("birthday" to "birthday-1", "travel" to "travel-2", "corporate" to "corporate-0",
        "social" to "social-2", "training" to "training-0", "celebration" to "celebration-1",
        "cartoon" to "brand-v3-text", "realistic" to "travel-1", "vector" to "brand-v3-story")
    Column(verticalArrangement=Arrangement.spacedBy(10.dp)) {
        options.chunked(3).forEach { row ->
            Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min),horizontalArrangement=Arrangement.spacedBy(10.dp)) {
                row.forEach { (id,label) ->
                    val active = selected == id
                    Surface(selected=active,onClick={ choose(id) },enabled=enabled,modifier=Modifier.weight(1f).fillMaxHeight(),
                        shape=RoundedCornerShape(15.dp),border=studioOutline(active),color=if(active) StudioColors.selected else Panel) {
                        Column {
                            Box {
                                StudioArtwork((pictures[id] ?: "brand-v3-long")+".webp",Modifier.fillMaxWidth().height(86.dp),ContentScale.Crop)
                                if(active) Icon(Icons.Rounded.Check,null,Modifier.align(Alignment.TopEnd).padding(6.dp)
                                    .background(Color(0xffdfc4ff),CircleShape).padding(3.dp).size(16.dp),tint=Color.Black)
                            }
                            Text(label,Modifier.fillMaxWidth().padding(vertical=9.dp),textAlign=TextAlign.Center,
                                style=MaterialTheme.typography.labelLarge,fontWeight=FontWeight.Bold)
                        }
                    }
                }
                repeat(3-row.size){ Spacer(Modifier.weight(1f)) }
            }
        }
    }
}
