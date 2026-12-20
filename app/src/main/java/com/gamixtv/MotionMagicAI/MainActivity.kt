package com.gamixtv.MotionMagicAI

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.SystemBarStyle
import androidx.activity.viewModels
import com.gamixtv.MotionMagicAI.ui.MotionApp
import com.gamixtv.MotionMagicAI.ui.MotionTheme
import com.gamixtv.MotionMagicAI.ui.StudioColors
import com.gamixtv.MotionMagicAI.data.MotionStore
import com.gamixtv.MotionMagicAI.data.ThemeMode
import com.gamixtv.MotionMagicAI.notifications.DailyInspirationRoute
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.graphics.toArgb

class MainActivity : ComponentActivity() {
    private val vm: MotionViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        if(MotionStore(applicationContext).settings().themeMode == ThemeMode.LIGHT) setTheme(R.style.Theme_MotionMagic_Light)
        super.onCreate(savedInstanceState)
        if(savedInstanceState == null || savedInstanceState.getBoolean("daily_inspiration_pending")) routeNotification(intent)
        setContent {
            MotionTheme(vm.settings.themeMode) {
                val colors = StudioColors
                SideEffect {
                    val bars = if(colors.dark) SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
                        else SystemBarStyle.light(android.graphics.Color.TRANSPARENT, android.graphics.Color.BLACK)
                    enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
                    window.decorView.setBackgroundColor(colors.background.toArgb())
                }
                MotionApp(vm)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        routeNotification(intent)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("daily_inspiration_pending", vm.hasPendingDailyInspirationRoute())
        super.onSaveInstanceState(outState)
    }

    private fun routeNotification(intent: Intent) {
        DailyInspirationRoute.from(intent)?.let(vm::openDailyInspiration)
    }
}
