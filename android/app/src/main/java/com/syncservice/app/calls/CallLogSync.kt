package com.syncservice.app.calls

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.CallLog
import android.provider.ContactsContract
import androidx.core.content.ContextCompat
import com.syncservice.app.Bg
import com.syncservice.app.Prefs
import com.syncservice.app.queue.QueueDb
import com.syncservice.app.queue.UploadWorker
import org.json.JSONObject

object CallLogSync {
    private val lock = Any()

    fun scanAsync(context: Context) {
        val app = context.applicationContext
        Bg.go { scan(app) }
    }

    @SuppressLint("MissingPermission")
    fun scan(context: Context) {
        val prefs = Prefs(context)
        if (!prefs.callsEnabled) return
        if (ContextCompat.checkSelfPermission(context, android.Manifest.permission.READ_CALL_LOG) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val since = prefs.callSyncSince
        if (since == 0L) return
        synchronized(lock) {
            val db = QueueDb.get(context)
            val cursor = context.contentResolver.query(
                CallLog.Calls.CONTENT_URI,
                arrayOf(
                    CallLog.Calls._ID,
                    CallLog.Calls.NUMBER,
                    CallLog.Calls.CACHED_NAME,
                    CallLog.Calls.TYPE,
                    CallLog.Calls.DURATION,
                    CallLog.Calls.DATE
                ),
                "${CallLog.Calls.DATE} >= ?",
                arrayOf(since.toString()),
                "${CallLog.Calls.DATE} ASC"
            ) ?: return
            var queued = false
            cursor.use {
                val idCol = it.getColumnIndexOrThrow(CallLog.Calls._ID)
                val numberCol = it.getColumnIndexOrThrow(CallLog.Calls.NUMBER)
                val nameCol = it.getColumnIndexOrThrow(CallLog.Calls.CACHED_NAME)
                val typeCol = it.getColumnIndexOrThrow(CallLog.Calls.TYPE)
                val durationCol = it.getColumnIndexOrThrow(CallLog.Calls.DURATION)
                val dateCol = it.getColumnIndexOrThrow(CallLog.Calls.DATE)
                while (it.moveToNext()) {
                    val callId = it.getLong(idCol)
                    if (db.hasSeenCall(callId)) continue
                    val number = it.getString(numberCol).orEmpty()
                    val cached = it.getString(nameCol).orEmpty()
                    val name = cached.ifBlank { lookupName(context, number) }
                    val payload = JSONObject()
                        .put("call_log_id", callId.toString())
                        .put("direction", direction(it.getInt(typeCol)))
                        .put("number", number)
                        .put("name", name)
                        .put("duration", it.getLong(durationCol))
                        .put("timestamp", it.getLong(dateCol))
                    if (db.enqueue("call", "call:$callId", payload)) queued = true
                    db.markCallSeen(callId)
                }
            }
            if (queued) UploadWorker.kick(context)
        }
    }

    private fun direction(type: Int): String {
        return when (type) {
            CallLog.Calls.INCOMING_TYPE -> "incoming"
            CallLog.Calls.OUTGOING_TYPE -> "outgoing"
            CallLog.Calls.MISSED_TYPE -> "missed"
            CallLog.Calls.REJECTED_TYPE -> "rejected"
            CallLog.Calls.BLOCKED_TYPE -> "rejected"
            CallLog.Calls.VOICEMAIL_TYPE -> "voicemail"
            CallLog.Calls.ANSWERED_EXTERNALLY_TYPE -> "answered"
            else -> "incoming"
        }
    }

    @SuppressLint("MissingPermission")
    private fun lookupName(context: Context, number: String): String {
        if (number.isBlank()) return ""
        if (ContextCompat.checkSelfPermission(context, android.Manifest.permission.READ_CONTACTS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return ""
        }
        val uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(number))
        context.contentResolver.query(uri, arrayOf(ContactsContract.PhoneLookup.DISPLAY_NAME), null, null, null)
            ?.use { cursor ->
                if (cursor.moveToFirst()) return cursor.getString(0).orEmpty()
            }
        return ""
    }
}
