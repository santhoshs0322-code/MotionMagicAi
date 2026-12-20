package com.gamixtv.MotionMagicAI.reviews

import org.junit.Assert.*
import org.junit.Test

class ReviewPolicyTest {
    private val now = 1_800_000_000_000L
    private val two = setOf("one", "two")

    @Test fun waitsForTwoDistinctCompletedCreations() {
        var completed = emptySet<String>()
        repeat(2) {
            completed = ReviewPolicy.recordCompleted(completed, "one")
            assertFalse(ReviewPolicy.eligible(completed, 0, now))
        }
        completed = ReviewPolicy.recordCompleted(completed, "two")
        assertTrue(ReviewPolicy.eligible(completed, 0, now))
    }

    @Test fun downloadingThenOpeningTheSameCloudResultDoesNotCountTwice() {
        val completed = ReviewPolicy.recordCompleted(setOf("job-one"), "cloud_job-one")
        assertEquals(setOf("job-one"), completed)
        assertFalse(ReviewPolicy.eligible(completed, 0, now))
    }

    @Test fun historyRemainsBoundedRegardlessOfNumberOfCreations() {
        var completed = emptySet<String>()
        repeat(10_000) { completed = ReviewPolicy.recordCompleted(completed, "result-$it") }
        assertEquals(setOf("result-0", "result-1"), completed)
    }

    @Test fun allowsAnotherAttemptOnlyAtNinetyDayBoundary() {
        assertFalse(ReviewPolicy.eligible(two, now, now + ReviewPolicy.COOLDOWN_MILLIS - 1))
        assertTrue(ReviewPolicy.eligible(two, now, now + ReviewPolicy.COOLDOWN_MILLIS))
    }

    @Test fun clockMovingBackOrInvalidTimestampsCannotBypassCooldown() {
        assertFalse(ReviewPolicy.eligible(two, now, now - 1))
        assertFalse(ReviewPolicy.eligible(two, -1, now))
        assertFalse(ReviewPolicy.eligible(two, 0, 0))
    }

    @Test fun emptyCreationIdsAreNotProgress() {
        assertEquals(emptySet<String>(), ReviewPolicy.recordCompleted(emptySet(), "cloud_"))
        assertEquals(emptySet<String>(), ReviewPolicy.recordCompleted(emptySet(), ""))
    }
}
