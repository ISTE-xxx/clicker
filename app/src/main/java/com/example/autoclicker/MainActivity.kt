package com.example.autoclicker

import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.provider.Settings.Secure
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import java.text.NumberFormat

class MainActivity : AppCompatActivity() {
    private lateinit var intervalInput: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        val preferences = getSharedPreferences(AutoClickService.PREFERENCES_NAME, MODE_PRIVATE)
        intervalInput = findViewById(R.id.etInterval)
        intervalInput.setText(
            preferences.getLong(AutoClickService.PREF_INTERVAL_MS, DEFAULT_INTERVAL_MS)
                .toString()
        )

        findViewById<SwitchCompat>(R.id.switchSound).apply {
            isChecked = preferences.getBoolean(AutoClickService.PREF_SOUND_ENABLED, true)
            setOnCheckedChangeListener { _, isChecked ->
                preferences.edit().putBoolean(AutoClickService.PREF_SOUND_ENABLED, isChecked).apply()
            }
        }

        findViewById<Button>(R.id.btnSlow).setOnClickListener { setIntervalPreset(2_000L) }
        findViewById<Button>(R.id.btnNormal).setOnClickListener { setIntervalPreset(1_000L) }
        findViewById<Button>(R.id.btnFast).setOnClickListener { setIntervalPreset(250L) }

        findViewById<Button>(R.id.btnAccessibility).setOnClickListener {
            showAccessibilitySetupDialog()
        }
        findViewById<Button>(R.id.btnOverlay).setOnClickListener {
            openOverlaySettings()
        }
        findViewById<Button>(R.id.btnStart).setOnClickListener {
            startFloatingPanel()
        }
    }

    override fun onResume() {
        super.onResume()
        refreshStatus()
    }

    private fun setIntervalPreset(interval: Long) {
        intervalInput.setText(interval.toString())
    }

    private fun startFloatingPanel() {
        val intervalMs = intervalInput.text.toString().toLongOrNull()
        if (intervalMs == null || intervalMs !in MIN_INTERVAL_MS..MAX_INTERVAL_MS) {
            intervalInput.error = getString(R.string.interval_error)
            return
        }

        val preferences = getSharedPreferences(AutoClickService.PREFERENCES_NAME, MODE_PRIVATE)
        preferences.edit().putLong(AutoClickService.PREF_INTERVAL_MS, intervalMs).apply()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(this)) {
            Toast.makeText(this, R.string.overlay_required, Toast.LENGTH_LONG).show()
            openOverlaySettings()
            return
        }

        val serviceIntent = Intent(this, FloatingButtonService::class.java)
            .putExtra(FloatingButtonService.EXTRA_INTERVAL_MS, intervalMs)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(serviceIntent)
        } else {
            startService(serviceIntent)
        }
    }

    private fun openOverlaySettings() {
        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:$packageName")
            )
        } else {
            Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION)
        }
        startActivity(intent)
    }

    private fun showAccessibilitySetupDialog() {
        val message = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            R.string.accessibility_setup_android_13
        } else {
            R.string.accessibility_setup_general
        }

        AlertDialog.Builder(this)
            .setTitle(R.string.accessibility_setup_title)
            .setMessage(message)
            .setPositiveButton(R.string.open_accessibility_settings) { _, _ ->
                startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            }
            .setNeutralButton(R.string.open_app_info) { _, _ ->
                val intent = Intent(
                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:$packageName")
                )
                startActivity(intent)
            }
            .setNegativeButton(android.R.string.cancel, null)
            .show()
    }

    private fun refreshStatus() {
        val overlayAllowed =
            Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(this)
        val accessibilityEnabled = isAutoClickServiceEnabled()
        val preferences = getSharedPreferences(AutoClickService.PREFERENCES_NAME, MODE_PRIVATE)

        findViewById<TextView>(R.id.tvServiceStatus).setText(
            if (overlayAllowed && accessibilityEnabled) {
                R.string.status_ready
            } else {
                R.string.status_setup
            }
        )
        findViewById<TextView>(R.id.tvPermissionStatus).setText(
            if (overlayAllowed && accessibilityEnabled) {
                R.string.permissions_ready
            } else if (!overlayAllowed && !accessibilityEnabled) {
                R.string.permissions_pending
            } else if (!overlayAllowed) {
                R.string.permissions_missing_overlay
            } else {
                R.string.permissions_missing_accessibility
            }
        )
        findViewById<TextView>(R.id.tvClickCount).text = NumberFormat.getIntegerInstance()
            .format(preferences.getLong(AutoClickService.PREF_CLICK_COUNT, 0L))
    }

    private fun isAutoClickServiceEnabled(): Boolean {
        val enabledServices = Secure.getString(
            contentResolver,
            Secure.ENABLED_ACCESSIBILITY_SERVICES
        ) ?: return false
        val serviceName = ComponentName(this, AutoClickService::class.java).flattenToString()
        return enabledServices.split(':').any { it.equals(serviceName, ignoreCase = true) }
    }

    companion object {
        private const val DEFAULT_INTERVAL_MS = 1_000L
        private const val MIN_INTERVAL_MS = 1L
        private const val MAX_INTERVAL_MS = 600_000L
    }
}
