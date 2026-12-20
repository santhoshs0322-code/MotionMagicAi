package com.gamixtv.MotionMagicAI.notifications

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.gamixtv.MotionMagicAI.MainActivity
import com.google.firebase.FirebaseApp
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import java.time.LocalDate
import java.time.ZoneId

internal object DailyInspiration {
    private const val CHANNEL = "daily_inspiration"
    private const val TOPIC = "motionmagic_daily_inspiration_v1"
    private val scheduleZone = ZoneId.of("Asia/Kolkata")

    private fun prefs(context: Context) = context.getSharedPreferences(CHANNEL, Context.MODE_PRIVATE)
    fun available(context: Context) = FirebaseApp.getApps(context).any { it.name == FirebaseApp.DEFAULT_APP_NAME }
    fun enabled(context: Context) = prefs(context).getBoolean("enabled", false)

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

    @Synchronized
    fun show(context: Context, data: Map<String, String>) {
        if(!enabled(context)) return
        if(Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val manager = context.getSystemService(NotificationManager::class.java)
        if(!manager.areNotificationsEnabled()) return
        val day = LocalDate.now(scheduleZone).toString()
        if(data["type"] != CHANNEL || data["date"] != day || prefs(context).getString("last_shown", null) == day) return
        val title = data["title"]?.take(80)?.takeIf { it.isNotBlank() } ?: return
        val message = data["body"]?.take(180)?.takeIf { it.isNotBlank() } ?: return
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Daily inspiration", NotificationManager.IMPORTANCE_DEFAULT))
        if(manager.getNotificationChannel(CHANNEL)?.importance == NotificationManager.IMPORTANCE_NONE) return
        val intent = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val open = PendingIntent.getActivity(context, 401, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val notice = NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_menu_slideshow)
            .setContentTitle(title)
            .setContentText(message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(message))
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        if(prefs(context).edit().putString("last_shown", day).commit()) manager.notify(CHANNEL, 401, notice)
    }
}

class DailyInspirationService : FirebaseMessagingService() {
    override fun onMessageReceived(message: RemoteMessage) = DailyInspiration.show(this, message.data)

    override fun onNewToken(token: String) {
        if(DailyInspiration.enabled(this)) DailyInspiration.sync(this)
    }
}
