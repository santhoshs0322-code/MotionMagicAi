package com.gamixtv.MotionMagicAI.reviews

import android.content.Context
import android.content.SharedPreferences
import java.security.MessageDigest

/** Completed creations are tracked per account. The cooldown applies across accounts on this device. */
internal class ReviewStore(
    private val preferences: SharedPreferences,
    private val now: () -> Long = System::currentTimeMillis,
) {
    constructor(context: Context) : this(context.applicationContext.getSharedPreferences("motion_reviews_v1", Context.MODE_PRIVATE))

    private fun accountKey(account: String): String = MessageDigest.getInstance("SHA-256")
        .digest(account.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }

    private fun completed(key: String): Set<String> =
        preferences.getStringSet("completed_$key", emptySet()).orEmpty()

    /** Call on IO. An empty batch checks a saved milestone after an app restart. */
    fun recordCompleted(account: String, creationIds: List<String>): Boolean = synchronized(lock) {
        require(account.isNotBlank())
        val key = accountKey(account)
        if(preferences.getBoolean("attempted_$key", false)) return@synchronized false
        val previous = completed(key)
        val updated = creationIds.fold(previous, ReviewPolicy::recordCompleted)
        if(updated != previous && !preferences.edit().putStringSet("completed_$key", updated).commit()) return@synchronized false
        ReviewPolicy.eligible(updated, preferences.getLong(LAST_ATTEMPT, 0L), now())
    }

    /** Persist before contacting Play. A crash, rotation or another account cannot retry immediately. */
    fun claimAttempt(account: String): Boolean = synchronized(lock) {
        val key = accountKey(account)
        val timestamp = now()
        if(preferences.getBoolean("attempted_$key", false) ||
            !ReviewPolicy.eligible(completed(key), preferences.getLong(LAST_ATTEMPT, 0L), timestamp)) return@synchronized false
        preferences.edit().putLong(LAST_ATTEMPT, timestamp).putBoolean("attempted_$key", true).commit()
    }

    fun recordStoreVisit() = synchronized(lock) {
        preferences.edit().putLong(LAST_ATTEMPT, now()).commit()
    }

    private companion object {
        const val LAST_ATTEMPT = "last_attempt"
        val lock = Any()
    }
}
