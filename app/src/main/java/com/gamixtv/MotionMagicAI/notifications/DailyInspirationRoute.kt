package com.gamixtv.MotionMagicAI.notifications

import android.content.Intent
import com.gamixtv.MotionMagicAI.Screen

internal data class DailyInspirationRoute(
    val screen: Screen,
    val templateId: String? = null,
    val photoTool: String? = null,
) {
    companion object {
        const val ACTION = "com.gamixtv.MotionMagicAI.OPEN_DAILY_INSPIRATION"
        const val DESTINATION = "daily_inspiration_destination"
        const val TEMPLATE_ID = "daily_inspiration_template"
        private val uuid = Regex("[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
        private val photoTools = mapOf(
            "tool_upscale" to "upscale", "tool_portrait" to "portrait", "tool_background" to "background",
            "tool_filter" to "filter", "tool_object_remove" to "object-remove", "tool_background_change" to "background-change",
        )

        fun validId(value: String?): String? = value?.takeIf(uuid::matches)

        fun from(intent: Intent): DailyInspirationRoute? {
            if(intent.action != ACTION) return null
            return from(intent.getStringExtra(DESTINATION), intent.getStringExtra(TEMPLATE_ID))
        }

        fun from(destination: String?, templateId: String?): DailyInspirationRoute = when(destination) {
            "template" -> DailyInspirationRoute(Screen.TEMPLATES, validId(templateId))
            "templates" -> DailyInspirationRoute(Screen.TEMPLATES)
            "projects" -> DailyInspirationRoute(Screen.PROJECTS)
            "create_image" -> DailyInspirationRoute(Screen.CREATE_IMAGE)
            "image_to_video" -> DailyInspirationRoute(Screen.IMAGE)
            "text_to_video" -> DailyInspirationRoute(Screen.TEXT)
            "continue_story" -> DailyInspirationRoute(Screen.STORY)
            "long_story" -> DailyInspirationRoute(Screen.LONG_STORY)
            "photo_tools" -> DailyInspirationRoute(Screen.PHOTO_TOOLS, photoTool = "list")
            in photoTools -> DailyInspirationRoute(Screen.PHOTO_TOOLS, photoTool = photoTools[destination])
            else -> DailyInspirationRoute(Screen.HOME)
        }
    }
}
