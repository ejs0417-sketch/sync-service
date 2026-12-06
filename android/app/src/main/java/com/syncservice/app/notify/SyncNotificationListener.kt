package com.syncservice.app.notify

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import com.syncservice.app.Bg
import com.syncservice.app.Prefs
import com.syncservice.app.queue.QueueDb
import com.syncservice.app.queue.UploadWorker
import org.json.JSONObject
import java.security.MessageDigest

class SyncNotificationListener : NotificationListenerService() {
    override fun onNotificationPosted(sbn: StatusBarNotification) {
        if (!Prefs(this).notificationsEnabled) return
        if (sbn.packageName == packageName) return
        if (sbn.notification.flags and Notification.FLAG_GROUP_SUMMARY != 0) return
        if (sbn.isOngoing) return
        val extras = sbn.notification.extras
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty()
        val big = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString().orEmpty()
        val body = if (big.length > text.length) big else text
        if (title.isBlank() && body.isBlank()) return
        val appName = labelFor(sbn.packageName)
        val payload = JSONObject()
            .put("app", appName)
            .put("package", sbn.packageName)
            .put("title", title)
            .put("text", body)
            .put("timestamp", sbn.postTime)
        val key = "n:" + digest("$appName|${sbn.packageName}|$title|$body|${sbn.postTime}")
        Bg.go {
            if (QueueDb.get(this).enqueue("notification", key, payload)) {
                UploadWorker.kick(this)
            }
        }
    }

    private fun labelFor(packageName: String): String {
        return try {
            val info = packageManager.getApplicationInfo(packageName, 0)
            packageManager.getApplicationLabel(info).toString()
        } catch (error: Exception) {
            packageName
        }
    }

    private fun digest(raw: String): String {
        val bytes = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray(Charsets.UTF_8))
        return bytes.take(8).joinToString("") { "%02x".format(it) }
    }
}
