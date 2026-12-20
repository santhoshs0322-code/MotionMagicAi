package com.gamixtv.MotionMagicAI.notifications

import com.gamixtv.MotionMagicAI.Screen
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class DailyInspirationRouteTest {
    @Test fun mapsSupportedPagesAndPhotoTools() {
        val screens = mapOf(
            "home" to Screen.HOME, "templates" to Screen.TEMPLATES, "projects" to Screen.PROJECTS,
            "create_image" to Screen.CREATE_IMAGE, "image_to_video" to Screen.IMAGE, "text_to_video" to Screen.TEXT,
            "continue_story" to Screen.STORY, "long_story" to Screen.LONG_STORY, "photo_tools" to Screen.PHOTO_TOOLS,
        )
        screens.forEach { (name, screen) -> assertEquals(screen, DailyInspirationRoute.from(name, null).screen) }
        assertEquals(DailyInspirationRoute(Screen.PHOTO_TOOLS, photoTool = "object-remove"),
            DailyInspirationRoute.from("tool_object_remove", null))
        assertEquals("list", DailyInspirationRoute.from("photo_tools", null).photoTool)
    }

    @Test fun templateDestinationOnlyAcceptsAnIdentifier() {
        val identifier = "01a29299-708c-76e0-b7f1-afbbacbf65b1"
        assertEquals(DailyInspirationRoute(Screen.TEMPLATES, identifier), DailyInspirationRoute.from("template", identifier))
        assertEquals(Screen.TEMPLATES, DailyInspirationRoute.from("template", "../assets").screen)
        assertNull(DailyInspirationRoute.from("template", "../assets").templateId)
        assertNull(DailyInspirationRoute.from("projects", identifier).templateId)
        assertEquals(Screen.HOME, DailyInspirationRoute.from("https://example.com/", identifier).screen)
    }
}
