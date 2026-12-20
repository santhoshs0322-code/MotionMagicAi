package com.gamixtv.MotionMagicAI.notifications

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Notification
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.workDataOf
import com.gamixtv.MotionMagicAI.MainActivity
import com.google.firebase.FirebaseApp
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID

internal object DailyInspiration {
    private const val CHANNEL = "daily_inspiration"
    private const val TOPIC = "motionmagic_daily_inspiration_v1"
    private const val NOTIFICATION_ID = 401
    private const val REPORT_INTERVAL_MS = 24 * 60 * 60 * 1_000L
    private val scheduleZone = ZoneId.of("Asia/Kolkata")

    data class Registration(val installationId: String, val enabled: Boolean, val revision: Long)

    private fun prefs(context: Context) = context.getSharedPreferences(CHANNEL, Context.MODE_PRIVATE)
    fun available(context: Context) = FirebaseApp.getApps(context).any { it.name == FirebaseApp.DEFAULT_APP_NAME }
    fun enabled(context: Context) = prefs(context).getBoolean("enabled", false)

    private fun canOffer(context: Context): Boolean =
        !prefs(context).getBoolean("offer_answered", false) && !enabled(context) && available(context)

    fun hasPendingOffer(context: Context, accountKey: String): Boolean =
        canOffer(context) && prefs(context).getBoolean("offer_pending_$accountKey", false)

    fun recordSuccessfulCreation(context: Context, accountKey: String): Boolean {
        if(!canOffer(context)) return false
        val key = "offer_pending_$accountKey"
        if(!prefs(context).getBoolean(key, false)) prefs(context).edit().putBoolean(key, true).apply()
        return true
    }

    fun dismissOffer(context: Context) {
        prefs(context).edit().putBoolean("offer_answered", true).apply()
    }

    fun setEnabled(context: Context, enabled: Boolean) {
        if(!available(context)) return
        prefs(context).edit().putBoolean("enabled", enabled).apply()
        sync(context)
    }

    fun sync(context: Context) {
        if(!available(context)) return
        val firebase = FirebaseMessaging.getInstance()
        if(enabled(context)) {
            firebase.isAutoInitEnabled = true
            firebase.subscribeToTopic(TOPIC)
        } else {
            firebase.isAutoInitEnabled = false
            firebase.unsubscribeFromTopic(TOPIC)
        }
    }

    private fun notificationsAllowed(context: Context): Boolean {
        if(Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return false
        val manager = context.getSystemService(NotificationManager::class.java)
        return manager.areNotificationsEnabled() &&
            manager.getNotificationChannel(CHANNEL)?.importance != NotificationManager.IMPORTANCE_NONE
    }

    @Synchronized
    fun pendingRegistration(context: Context, accountKey: String): Registration? {
        val state = prefs(context)
        val enabled = enabled(context) && available(context) && notificationsAllowed(context)
        val existingId = state.getString("registration_id", null)
        if(existingId == null && !enabled) return null
        val now = System.currentTimeMillis()
        val last = state.getLong("registration_reported_at", 0L)
        val revision = state.getLong("registration_revision", 0L)
        if(state.getString("registration_account", null) == accountKey &&
            state.getBoolean("registration_enabled", false) == enabled &&
            state.getLong("registration_reported_revision", 0L) == revision &&
            (!enabled || now - last in 0 until REPORT_INTERVAL_MS)) return null

        val id = existingId ?: UUID.randomUUID().toString()
        val nextRevision = revision + 1
        if(!state.edit().putString("registration_id", id).putLong("registration_revision", nextRevision).commit()) return null
        return Registration(id, enabled, nextRevision)
    }

    @Synchronized
    fun recordRegistrationSent(context: Context, accountKey: String, report: Registration) {
        val state = prefs(context)
        if(report.revision <= state.getLong("registration_reported_revision", 0L)) return
        state.edit().putString("registration_account", accountKey)
            .putBoolean("registration_enabled", report.enabled)
            .putLong("registration_reported_revision", report.revision)
            .putLong("registration_reported_at", System.currentTimeMillis()).apply()
    }

    @Synchronized
    fun show(context: Context, data: Map<String, String>) {
        if(!enabled(context) || !notificationsAllowed(context)) return
        val manager = context.getSystemService(NotificationManager::class.java)
        val day = LocalDate.now(scheduleZone).toString()
        if(data["type"] != CHANNEL || data["date"] != day || prefs(context).getString("last_shown", null) == day) return
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Daily inspiration", NotificationManager.IMPORTANCE_DEFAULT))
        if(manager.getNotificationChannel(CHANNEL)?.importance == NotificationManager.IMPORTANCE_NONE) return
        val notification = buildNotification(context, data) ?: return
        if(!prefs(context).edit().putString("last_shown", day).commit()) return
        manager.notify(CHANNEL, NOTIFICATION_ID, notification)

        val artwork = DailyInspirationRoute.validId(data["artwork_id"]) ?: return
        val inputs = workDataOf(
            "artwork_id" to artwork, "date" to day, "title" to data["title"]?.take(80),
            "body" to data["body"]?.take(180), "destination" to data["destination"]?.take(30),
            "template_id" to DailyInspirationRoute.validId(data["template_id"]),
        )
        runCatching {
            val task = OneTimeWorkRequestBuilder<DailyInspirationArtworkWorker>().setInputData(inputs).build()
            WorkManager.getInstance(context).enqueueUniqueWork("daily-inspiration-artwork", ExistingWorkPolicy.REPLACE, task)
        }
    }

    fun canUpdateArtwork(context: Context, day: String?): Boolean =
        enabled(context) && notificationsAllowed(context) && day != null &&
            day == LocalDate.now(scheduleZone).toString() && prefs(context).getString("last_shown", null) == day &&
            context.getSystemService(NotificationManager::class.java).activeNotifications.any {
                it.tag == CHANNEL && it.id == NOTIFICATION_ID
            }

    @Synchronized
    fun updateArtwork(context: Context, data: Map<String, String>, image: Bitmap) {
        if(!canUpdateArtwork(context, data["date"])) return
        val notification = buildNotification(context, data, image) ?: return
        context.getSystemService(NotificationManager::class.java).notify(CHANNEL, NOTIFICATION_ID, notification)
    }

    private fun buildNotification(context: Context, data: Map<String, String>, image: Bitmap? = null): Notification? {
        val title = data["title"]?.take(80)?.takeIf { it.isNotBlank() } ?: return null
        val message = data["body"]?.take(180)?.takeIf { it.isNotBlank() } ?: return null
        val intent = Intent(context, MainActivity::class.java)
            .setAction(DailyInspirationRoute.ACTION)
            .putExtra(DailyInspirationRoute.DESTINATION, data["destination"]?.take(30))
            .putExtra(DailyInspirationRoute.TEMPLATE_ID, DailyInspirationRoute.validId(data["template_id"]))
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val open = PendingIntent.getActivity(context, NOTIFICATION_ID, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val builder = NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_menu_slideshow)
            .setContentTitle(title)
            .setContentText(message)
            .setContentIntent(open)
            .setOnlyAlertOnce(true)
            .setAutoCancel(true)
        if(image == null) builder.setStyle(NotificationCompat.BigTextStyle().bigText(message))
        else builder.setLargeIcon(image).setStyle(
            NotificationCompat.BigPictureStyle().bigPicture(image).bigLargeIcon(null as Bitmap?).setSummaryText(message),
        )
        return builder.build()
    }
}

class DailyInspirationService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) = DailyInspiration.show(this, message.data)

    override fun onNewToken(token: String) {
        if(DailyInspiration.enabled(this)) DailyInspiration.sync(this)
    }
}
