package com.syncservice.app

import android.Manifest
import android.app.Application
import android.content.Context
import android.content.pm.PackageManager
import android.database.ContentObserver
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.CallLog
import android.telephony.PhoneStateListener
import android.telephony.TelephonyCallback
import android.telephony.TelephonyManager
import androidx.annotation.RequiresApi
import androidx.core.content.ContextCompat
import com.syncservice.app.calls.CallLogSync
import com.syncservice.app.calls.CallScanWorker
import com.syncservice.app.location.LocationSyncService
import com.syncservice.app.queue.UploadWorker
import com.syncservice.app.screen.ScreenEvents

class SyncApp : Application() {
    private var observer: ContentObserver? = null
    private var phoneHooked = false
    private var idleCallback: TelephonyCallback? = null

    override fun onCreate() {
        super.onCreate()
        UploadWorker.schedulePeriodic(this)
        ScreenEvents.listen(this)
        startEnabled(this)
    }

    fun watchCalls() {
        if (observer == null) {
            observer = object : ContentObserver(Handler(Looper.getMainLooper())) {
                override fun onChange(selfChange: Boolean) {
                    CallLogSync.scanAsync(this@SyncApp)
                }
            }
            contentResolver.registerContentObserver(CallLog.Calls.CONTENT_URI, true, observer!!)
        }
        if (!phoneHooked) {
            phoneHooked = hookPhone()
        }
    }

    private fun hookPhone(): Boolean {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.READ_PHONE_STATE) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return false
        }
        val telephony = getSystemService(TelephonyManager::class.java) ?: return false
        return try {
            if (Build.VERSION.SDK_INT >= 31) {
                val callback = IdleCallback(this)
                idleCallback = callback
                telephony.registerTelephonyCallback(mainExecutor, callback)
            } else {
                @Suppress("DEPRECATION")
                telephony.listen(LegacyListener(this), PhoneStateListener.LISTEN_CALL_STATE)
            }
            true
        } catch (error: SecurityException) {
            false
        }
    }

    companion object {
        fun startEnabled(context: Context) {
            val prefs = Prefs(context)
            UploadWorker.schedulePeriodic(context)
            if (prefs.locationEnabled) {
                LocationSyncService.start(context)
            } else {
                LocationSyncService.stop(context)
            }
            val app = context.applicationContext as SyncApp
            if (prefs.callsEnabled) {
                app.watchCalls()
                CallScanWorker.schedule(context)
                CallScanWorker.kick(context)
            }
            UploadWorker.kick(context)
        }
    }
}

@Suppress("DEPRECATION")
private class LegacyListener(private val app: Context) : PhoneStateListener() {
    override fun onCallStateChanged(state: Int, phoneNumber: String?) {
        if (state == TelephonyManager.CALL_STATE_IDLE) {
            Handler(Looper.getMainLooper()).postDelayed({ CallLogSync.scanAsync(app) }, 1500)
        }
    }
}

@RequiresApi(31)
private class IdleCallback(private val app: Context) : TelephonyCallback(), TelephonyCallback.CallStateListener {
    override fun onCallStateChanged(state: Int) {
        if (state == TelephonyManager.CALL_STATE_IDLE) {
            Handler(Looper.getMainLooper()).postDelayed({ CallLogSync.scanAsync(app) }, 1500)
        }
    }
}
