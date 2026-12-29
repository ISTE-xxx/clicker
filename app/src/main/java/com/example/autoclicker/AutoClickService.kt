package com.example.autoclicker

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Intent
import android.graphics.Path
import android.media.MediaPlayer
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.util.DisplayMetrics
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent

class AutoClickService : AccessibilityService() {
    private val handler = Handler(Looper.getMainLooper())
    private var intervalMs = DEFAULT_INTERVAL_MS
    private var clicking = false
    private var pointX = 0f
    private var pointY = 0f
    private var hasCustomPoint = false
    private var clickCount = 0L

    private val clickRunnable = object : Runnable {
        override fun run() {
            if (!clicking) return

            val path = Path().apply {
                moveTo(pointX, pointY)
            }
            val gesture = GestureDescription.Builder()
                .addStroke(GestureDescription.StrokeDescription(path, 0L, GESTURE_DURATION_MS))
                .build()
            val accepted = dispatchGesture(
                gesture,
                object : GestureResultCallback() {
                    override fun onCompleted(gestureDescription: GestureDescription?) {
                        clickCount += 1
                        getSharedPreferences(PREFERENCES_NAME, MODE_PRIVATE)
                            .edit()
                            .putLong(PREF_CLICK_COUNT, clickCount)
                            .apply()
                        FloatingButtonService.onClickCountChanged?.invoke(clickCount)
                        if (clickCount % SOUND_EVERY_CLICKS == 0L) {
                            val soundEnabled = getSharedPreferences(PREFERENCES_NAME, MODE_PRIVATE)
                                .getBoolean(PREF_SOUND_ENABLED, true)
                            if (soundEnabled) playClickMilestoneSound()
                        }
                    }
                },
                handler
            )
            if (!accepted) {
                Log.w(TAG, "The system rejected the click gesture.")
            }
            if (clicking) handler.postDelayed(this, intervalMs)
        }
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        clickCount = getSharedPreferences(PREFERENCES_NAME, MODE_PRIVATE)
            .getLong(PREF_CLICK_COUNT, 0L)
        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        (getSystemService(WINDOW_SERVICE) as WindowManager).defaultDisplay.getRealMetrics(metrics)
        if (!hasCustomPoint) {
            pointX = metrics.widthPixels / 2f
            pointY = metrics.heightPixels / 2f
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) = Unit

    override fun onInterrupt() {
        stop()
    }

    override fun onUnbind(intent: Intent?): Boolean {
        stop()
        if (instance === this) instance = null
        return super.onUnbind(intent)
    }

    fun start(interval: Long) {
        if (interval <= 0L) {
            Log.e(TAG, "Click interval must be greater than zero.")
            return
        }
        intervalMs = interval
        clicking = true
        handler.removeCallbacks(clickRunnable)
        handler.post(clickRunnable)
    }

    fun stop() {
        clicking = false
        handler.removeCallbacks(clickRunnable)
    }

    fun setPoint(x: Float, y: Float) {
        pointX = x
        pointY = y
        hasCustomPoint = true
    }

    fun isClicking(): Boolean = clicking

    private fun playClickMilestoneSound() {
        val player = MediaPlayer.create(this, R.raw.suuu)
        if (player == null) {
            Log.e(TAG, "Could not load the click milestone sound.")
            return
        }
        player.setOnCompletionListener { it.release() }
        player.setOnErrorListener { mediaPlayer, what, extra ->
            Log.e(TAG, "Click milestone sound failed (what=$what, extra=$extra).")
            mediaPlayer.release()
            true
        }
        player.start()
    }

    companion object {
        private const val TAG = "AutoClickService"
        private const val DEFAULT_INTERVAL_MS = 1_000L
        private const val GESTURE_DURATION_MS = 1L
        private const val SOUND_EVERY_CLICKS = 100L

        const val PREFERENCES_NAME = "autoclicker_settings"
        const val PREF_INTERVAL_MS = "interval_ms"
        const val PREF_CLICK_COUNT = "click_count"
        const val PREF_SOUND_ENABLED = "sound_enabled"

        @Volatile
        @JvmField
        var instance: AutoClickService? = null
    }
}
