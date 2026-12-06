package com.syncservice.app.location

import android.annotation.SuppressLint
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.BatteryManager
import android.os.Build
import android.os.IBinder
import android.os.Looper
import androidx.core.content.ContextCompat
import com.google.android.gms.location.LocationCallback
import com.google.android.gms.location.LocationRequest
import com.google.android.gms.location.LocationResult
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import com.syncservice.app.Bg
import com.syncservice.app.Prefs
import com.syncservice.app.SyncNotifier
import com.syncservice.app.queue.QueueDb
import com.syncservice.app.queue.UploadWorker
import com.syncservice.app.screen.ScreenEvents
import org.json.JSONObject
import java.util.Locale

class LocationSyncService : Service() {
    private val fused by lazy { LocationServices.getFusedLocationProviderClient(this) }
    private val callback = object : LocationCallback() {
        override fun onLocationResult(result: LocationResult) {
            val location = result.lastLocation ?: return
            publish(location.latitude, location.longitude, location.accuracy, location.time)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val notification = SyncNotifier.foreground(this)
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(SyncNotifier.NOTICE_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION)
        } else {
            startForeground(SyncNotifier.NOTICE_ID, notification)
        }
        if (!Prefs(this).locationEnabled || !fineGranted()) {
            stopSelf()
            return START_NOT_STICKY
        }
        requestUpdates()
        requestSingleFix()
        LocationAlarm.schedule(this)
        ScreenEvents.ping(this)
        return START_STICKY
    }

    override fun onDestroy() {
        try {
            fused.removeLocationUpdates(callback)
        } catch (error: Exception) {
            // Play services may be missing.
        }
        super.onDestroy()
    }

    @SuppressLint("MissingPermission")
    private fun requestUpdates() {
        val request = LocationRequest.Builder(INTERVAL)
            .setMinUpdateIntervalMillis(INTERVAL - 60_000L)
            .setPriority(Priority.PRIORITY_HIGH_ACCURACY)
            .setWaitForAccurateLocation(false)
            .build()
        try {
            fused.requestLocationUpdates(request, callback, Looper.getMainLooper())
        } catch (error: Exception) {
            stopSelf()
        }
    }

    @SuppressLint("MissingPermission")
    private fun requestSingleFix() {
        try {
            fused.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, CancellationTokenSource().token)
                .addOnSuccessListener { location ->
                    if (location != null) {
                        publish(location.latitude, location.longitude, location.accuracy, location.time)
                    }
                }
        } catch (error: Exception) {
            // The interval request still runs when Play services recover.
        }
    }

    private fun publish(lat: Double, lng: Double, accuracy: Float, time: Long) {
        val whenMs = if (time > 0) time else System.currentTimeMillis()
        val bucket = whenMs / (4 * 60 * 1000L)
        val payload = JSONObject()
            .put("lat", lat)
            .put("lng", lng)
            .put("accuracy", accuracy)
            .put("timestamp", whenMs)
        val level = batteryPercent()
        if (level in 0..100) payload.put("battery", level)
        val key = "l:$bucket:${String.format(Locale.US, "%.4f", lat)}:${String.format(Locale.US, "%.4f", lng)}"
        Bg.go {
            if (QueueDb.get(this).enqueue("location", key, payload)) {
                UploadWorker.kick(this)
            }
        }
    }

    private fun batteryPercent(): Int {
        val manager = getSystemService(BatteryManager::class.java) ?: return -1
        val level = manager.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        return if (level in 0..100) level else -1
    }

    private fun fineGranted(): Boolean {
        return ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
    }

    companion object {
        private const val INTERVAL = 5 * 60 * 1000L

        fun start(context: Context) {
            if (ContextCompat.checkSelfPermission(context, android.Manifest.permission.ACCESS_FINE_LOCATION) !=
                PackageManager.PERMISSION_GRANTED
            ) {
                return
            }
            val intent = Intent(context, LocationSyncService::class.java)
            try {
                ContextCompat.startForegroundService(context, intent)
            } catch (error: Exception) {
                // Android 12+ refuses a foreground start from the background. The alarm retries.
            }
        }

        fun stop(context: Context) {
            LocationAlarm.cancel(context)
            context.stopService(Intent(context, LocationSyncService::class.java))
        }
    }
}
