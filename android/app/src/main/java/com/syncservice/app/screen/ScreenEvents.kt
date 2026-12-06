package com.syncservice.app.screen

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.PowerManager
import com.syncservice.app.Prefs
import com.syncservice.app.queue.QueueDb
import com.syncservice.app.queue.UploadWorker
import org.json.JSONObject

object ScreenEvents {
    private const val PING_GAP_MS = 15 * 60 * 1000L
    private var receiver: BroadcastReceiver? = null
    private var lastPingAt = 0L

    fun listen(context: Context) {
        if (receiver != null) return
        val app = context.applicationContext
        val filter = IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_SCREEN_OFF)
            addAction(Intent.ACTION_USER_PRESENT)
        }
        val created = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context, intent: Intent?) {
                when (intent?.action) {
                    Intent.ACTION_SCREEN_OFF -> record(ctx, "screen_off", null)
                    Intent.ACTION_SCREEN_ON -> record(ctx, "screen_on", true)
                    Intent.ACTION_USER_PRESENT -> record(ctx, "user_present", true)
                }
            }
        }
        if (Build.VERSION.SDK_INT >= 33) {
            app.registerReceiver(created, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            app.registerReceiver(created, filter)
        }
        receiver = created
    }

    fun ping(context: Context) {
        val now = System.currentTimeMillis()
        if (now - lastPingAt < PING_GAP_MS) return
        lastPingAt = now
        val power = context.getSystemService(PowerManager::class.java)
        val on = power?.isInteractive == true
        record(context, "ping", on)
    }

    fun record(context: Context, event: String, interactive: Boolean?) {
        if (!Prefs(context).screenEnabled) return
        val whenMs = System.currentTimeMillis()
        val bucket = if (event == "ping") whenMs / PING_GAP_MS else whenMs / 1000L
        val payload = JSONObject().put("event", event).put("timestamp", whenMs)
        if (interactive != null) payload.put("interactive", interactive)
        val key = "s:$event:$bucket"
        if (QueueDb.get(context).enqueue("screen", key, payload)) {
            UploadWorker.kick(context)
        }
    }
}
