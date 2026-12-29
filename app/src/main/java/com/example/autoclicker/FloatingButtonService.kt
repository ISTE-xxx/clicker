package com.example.autoclicker

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.os.Build
import android.os.IBinder
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat

class FloatingButtonService : Service() {
    private lateinit var windowManager: WindowManager
    private var panelView: View? = null
    private var pointSelectionView: View? = null
    private var panelParams: WindowManager.LayoutParams? = null
    private var intervalMs = DEFAULT_INTERVAL_MS
    private var startButton: Button? = null

    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
        startAsForegroundService()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M &&
            !Settings.canDrawOverlays(this)
        ) {
            Toast.makeText(this, R.string.overlay_required, Toast.LENGTH_LONG).show()
            stopSelf()
            return
        }

        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        showFloatingPanel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        intervalMs = intent?.getLongExtra(EXTRA_INTERVAL_MS, intervalMs)
            ?.takeIf { it > 0L }
            ?: intervalMs
        return START_NOT_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        AutoClickService.instance?.stop()
        removeOverlay(pointSelectionView)
        removeOverlay(panelView)
        pointSelectionView = null
        panelView = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        super.onDestroy()
    }

    private fun startAsForegroundService() {
        val notification = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }

    private fun buildNotification(): Notification {
        val openAppIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(R.string.service_notification))
            .setContentIntent(openAppIntent)
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                getString(R.string.app_name),
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    private fun showFloatingPanel() {
        val density = resources.displayMetrics.density
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8), dp(6), dp(8), dp(8))
            setBackgroundColor(Color.rgb(35, 40, 54))
        }

        val handle = TextView(this).apply {
            text = getString(R.string.floating_panel_title)
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setPadding(dp(6), dp(4), dp(6), dp(8))
            setOnTouchListener(PanelDragListener(panel))
        }
        startButton = Button(this).apply {
            text = getString(R.string.start_clicking)
            setOnClickListener { toggleClicking(this) }
        }
        val pointButton = Button(this).apply {
            text = getString(R.string.choose_point)
            setOnClickListener { showPointSelector() }
        }
        panel.addView(handle)
        panel.addView(startButton)
        panel.addView(pointButton)

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            overlayWindowType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = (16 * density).toInt()
            y = (96 * density).toInt()
        }

        panelParams = params
        panelView = panel
        windowManager.addView(panel, params)
    }

    private fun toggleClicking(button: Button) {
        val clickService = AutoClickService.instance
        if (clickService == null) {
            Toast.makeText(this, R.string.accessibility_required, Toast.LENGTH_LONG).show()
            return
        }

        if (clickService.isClicking()) {
            clickService.stop()
            button.setText(R.string.start_clicking)
        } else {
            clickService.start(intervalMs)
            button.setText(R.string.stop_clicking)
        }
    }

    private fun showPointSelector() {
        if (pointSelectionView != null) return

        val selector = PointSelectionView(this).apply {
            setOnTouchListener { view, event ->
                if (event.action == MotionEvent.ACTION_UP) {
                    val clickService = AutoClickService.instance
                    if (clickService == null) {
                        Toast.makeText(
                            this@FloatingButtonService,
                            R.string.accessibility_required,
                            Toast.LENGTH_LONG
                        ).show()
                    } else {
                        clickService.setPoint(event.rawX, event.rawY)
                        Toast.makeText(
                            this@FloatingButtonService,
                            R.string.point_selected,
                            Toast.LENGTH_SHORT
                        ).show()
                    }
                    removeOverlay(view)
                    pointSelectionView = null
                    true
                } else {
                    true
                }
            }
        }
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            overlayWindowType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT
        )
        pointSelectionView = selector
        windowManager.addView(selector, params)
    }

    private fun overlayWindowType(): Int =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

    private fun removeOverlay(view: View?) {
        if (view != null && ::windowManager.isInitialized) {
            if (view.isAttachedToWindow) {
                windowManager.removeView(view)
            }
        }
    }

    private fun dp(value: Int): Int =
        (value * resources.displayMetrics.density).toInt()

    private inner class PanelDragListener(private val panel: View) : View.OnTouchListener {
        private var startX = 0
        private var startY = 0
        private var touchX = 0f
        private var touchY = 0f

        override fun onTouch(view: View, event: MotionEvent): Boolean {
            val params = panelParams ?: return false
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    startX = params.x
                    startY = params.y
                    touchX = event.rawX
                    touchY = event.rawY
                    return true
                }

                MotionEvent.ACTION_MOVE -> {
                    params.x = startX + (event.rawX - touchX).toInt()
                    params.y = startY + (event.rawY - touchY).toInt()
                    windowManager.updateViewLayout(panel, params)
                    return true
                }

                MotionEvent.ACTION_UP -> return true
            }
            return false
        }
    }

    private class PointSelectionView(context: Context) : View(context) {
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            textSize = 18f * resources.displayMetrics.density
            textAlign = Paint.Align.CENTER
        }

        init {
            setBackgroundColor(0x66000000)
        }

        override fun onDraw(canvas: Canvas) {
            super.onDraw(canvas)
            canvas.drawText(
                context.getString(R.string.point_hint),
                width / 2f,
                height / 2f,
                paint
            )
        }
    }

    companion object {
        const val EXTRA_INTERVAL_MS = "interval_ms"
        private const val CHANNEL_ID = "autoclicker_controls"
        private const val NOTIFICATION_ID = 1001
        private const val DEFAULT_INTERVAL_MS = 1_000L
    }
}
