package com.gamixtv.MotionMagicAI.ui

import com.gamixtv.MotionMagicAI.cloud.CloudException
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class VideoStudioDraftTest {
    private val catalogue = listOf(
        JSONObject("""{"id":"trip","category":"travel"}"""),
        JSONObject("""{"id":"party-surprise","category":"birthday","questions":[{"id":"recipient"}]}"""),
    )

    @Test fun missingPlannerUsesOnlySelectedCategory() = runBlocking {
        for (prompt in listOf("", "Happy birthday, Arun!")) {
            val draft = templateDraft(catalogue, "birthday", prompt) { throw CloudException(404, "missing") }
            assertEquals("party-surprise", draft.getString("template_id"))
            assertEquals(prompt, draft.getString("script"))
            assertFalse(draft.has("titles"))
            val inputs = draft.getJSONObject("inputs")
            assertFalse(inputs.has("trip"))
            assertEquals("recipient", inputs.getJSONObject("party-surprise")
                .getJSONArray("questions").getJSONObject(0).getString("id"))
        }
    }

    @Test fun preservesServerPlan() = runBlocking {
        val plan = JSONObject("""{"template_id":"trip","titles":["Go"]}""")
        assertSame(plan, templateDraft(catalogue, "travel", "") { plan })
    }

    @Test fun propagatesOtherFailuresAndMissingCategory() = runBlocking {
        for (status in listOf(0, 401, 403, 404, 429, 500)) {
            val failure = CloudException(status, "failed")
            val category = if (status == 404) "missing" else "travel"
            assertSame(failure, runCatching { templateDraft(catalogue, category, "") { throw failure } }.exceptionOrNull())
        }
    }
}
