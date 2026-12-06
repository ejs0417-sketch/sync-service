package com.syncservice.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.syncservice.app.databinding.ActivityMainBinding
import com.syncservice.app.queue.QueueDb
import com.syncservice.app.queue.Uploader

class MainActivity : AppCompatActivity() {
    private lateinit var binding: ActivityMainBinding
    private val severalPermissions = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { refresh() }
    private val onePermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { refresh() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        val prefs = Prefs(this)
        binding.serverUrl.setText(prefs.baseUrl)
        binding.token.setText(prefs.token)
        binding.toggleNotifications.isChecked = prefs.notificationsEnabled
        binding.toggleLocation.isChecked = prefs.locationEnabled
        binding.toggleCalls.isChecked = prefs.callsEnabled
        binding.toggleScreen.isChecked = prefs.screenEnabled

        binding.testButton.setOnClickListener { testConnection() }
        binding.saveButton.setOnClickListener { save() }
        binding.permNotifications.setOnClickListener {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }
        binding.permPost.setOnClickListener {
            if (Build.VERSION.SDK_INT >= 33) {
                onePermission.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
        binding.permLocation.setOnClickListener {
            severalPermissions.launch(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
            )
        }
        binding.permBackground.setOnClickListener { requestAlwaysLocation() }
        binding.permPhone.setOnClickListener {
            severalPermissions.launch(
                arrayOf(
                    Manifest.permission.READ_CALL_LOG,
                    Manifest.permission.READ_PHONE_STATE,
                    Manifest.permission.READ_CONTACTS
                )
            )
        }
        binding.permBattery.setOnClickListener { requestBatteryExemption() }
        binding.permAlarm.setOnClickListener { requestExactAlarm() }
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun save() {
        val base = binding.serverUrl.text?.toString()?.trim()?.trimEnd('/').orEmpty()
        val token = binding.token.text?.toString()?.trim().orEmpty()
        if (!base.startsWith("http://") && !base.startsWith("https://")) {
            binding.testResult.text = "주소는 http:// 또는 https:// 로 시작해야 합니다."
            return
        }
        if (token.isEmpty()) {
            binding.testResult.text = "수집 토큰을 입력하세요."
            return
        }
        val prefs = Prefs(this)
        val callsTurnedOn = binding.toggleCalls.isChecked && !prefs.callsEnabled
        prefs.baseUrl = base
        prefs.token = token
        prefs.notificationsEnabled = binding.toggleNotifications.isChecked
        prefs.locationEnabled = binding.toggleLocation.isChecked
        prefs.callsEnabled = binding.toggleCalls.isChecked
        prefs.screenEnabled = binding.toggleScreen.isChecked
        if (prefs.callsEnabled && (prefs.callSyncSince == 0L || callsTurnedOn)) {
            prefs.callSyncSince = System.currentTimeMillis()
        }
        SyncApp.startEnabled(this)
        binding.testResult.text = "저장했습니다."
        refresh()
    }

    private fun testConnection() {
        val base = binding.serverUrl.text?.toString()?.trim().orEmpty()
        val token = binding.token.text?.toString()?.trim().orEmpty()
        binding.testResult.text = "확인하는 중…"
        Thread {
            val message = Uploader.ping(base, token)
            runOnUiThread { binding.testResult.text = message }
        }.start()
    }

    private fun requestAlwaysLocation() {
        val fine = granted(Manifest.permission.ACCESS_FINE_LOCATION)
        if (!fine) {
            severalPermissions.launch(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)
            )
            return
        }
        if (Build.VERSION.SDK_INT < 29) return
        if (Build.VERSION.SDK_INT >= 30) {
            Toast.makeText(this, "권한 → 위치 → 항상 허용을 선택하세요.", Toast.LENGTH_LONG).show()
            startActivity(
                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))
            )
        } else {
            onePermission.launch(Manifest.permission.ACCESS_BACKGROUND_LOCATION)
        }
    }

    private fun requestBatteryExemption() {
        val manager = getSystemService(PowerManager::class.java)
        if (manager != null && manager.isIgnoringBatteryOptimizations(packageName)) return
        startActivity(
            Intent(
                Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                Uri.parse("package:$packageName")
            )
        )
    }

    private fun requestExactAlarm() {
        if (Build.VERSION.SDK_INT < 31) return
        val manager = getSystemService(android.app.AlarmManager::class.java) ?: return
        if (manager.canScheduleExactAlarms()) return
        startActivity(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:$packageName")))
    }

    private fun refresh() {
        mark(binding.permNotifications, notificationAccess())
        mark(binding.permPost, Build.VERSION.SDK_INT < 33 || granted(Manifest.permission.POST_NOTIFICATIONS))
        mark(binding.permLocation, granted(Manifest.permission.ACCESS_FINE_LOCATION))
        val always = Build.VERSION.SDK_INT < 29 || granted(Manifest.permission.ACCESS_BACKGROUND_LOCATION)
        mark(binding.permBackground, always && granted(Manifest.permission.ACCESS_FINE_LOCATION))
        mark(
            binding.permPhone,
            granted(Manifest.permission.READ_CALL_LOG) &&
                granted(Manifest.permission.READ_PHONE_STATE) &&
                granted(Manifest.permission.READ_CONTACTS)
        )
        val power = getSystemService(PowerManager::class.java)
        mark(binding.permBattery, power?.isIgnoringBatteryOptimizations(packageName) == true)
        val alarms = if (Build.VERSION.SDK_INT < 31) {
            true
        } else {
            getSystemService(android.app.AlarmManager::class.java)?.canScheduleExactAlarms() == true
        }
        mark(binding.permAlarm, alarms)
        val waiting = QueueDb.get(this).pendingCount()
        binding.queueStatus.text = "대기 중인 전송 ${waiting}건"
    }

    private fun mark(button: com.google.android.material.button.MaterialButton, ok: Boolean) {
        val base = button.text.toString().substringBefore(" ·")
        button.text = if (ok) "$base · 허용됨" else "$base · 필요"
    }

    private fun granted(permission: String): Boolean {
        return ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED
    }

    private fun notificationAccess(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return enabled.contains(packageName)
    }
}
