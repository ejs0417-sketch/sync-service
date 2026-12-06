package com.syncservice.app.queue

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONObject

class QueueDb(context: Context) : SQLiteOpenHelper(context.applicationContext, "sync_queue.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                client_key TEXT NOT NULL UNIQUE,
                payload TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt_at INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
            """.trimIndent()
        )
        db.execSQL("CREATE TABLE seen_calls (call_id INTEGER PRIMARY KEY)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    fun enqueue(kind: String, clientKey: String, payload: JSONObject): Boolean {
        payload.put("client_id", clientKey)
        val values = ContentValues().apply {
            put("kind", kind)
            put("client_key", clientKey)
            put("payload", payload.toString())
            put("attempts", 0)
            put("next_attempt_at", System.currentTimeMillis())
            put("created_at", System.currentTimeMillis())
        }
        val id = writableDatabase.insertWithOnConflict("outbox", null, values, SQLiteDatabase.CONFLICT_IGNORE)
        return id != -1L
    }

    fun due(limit: Int): List<Queued> {
        val now = System.currentTimeMillis()
        val rows = mutableListOf<Queued>()
        writableDatabase.query(
            "outbox",
            arrayOf("id", "kind", "payload", "attempts"),
            "next_attempt_at <= ?",
            arrayOf(now.toString()),
            null,
            null,
            "id ASC",
            limit.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                rows.add(
                    Queued(
                        id = cursor.getLong(0),
                        kind = cursor.getString(1),
                        payload = cursor.getString(2),
                        attempts = cursor.getInt(3)
                    )
                )
            }
        }
        return rows
    }

    fun deleteIds(ids: List<Long>) {
        if (ids.isEmpty()) return
        val marks = ids.joinToString(",") { "?" }
        writableDatabase.delete("outbox", "id IN ($marks)", ids.map { it.toString() }.toTypedArray())
    }

    fun postpone(ids: List<Long>, attempts: Map<Long, Int>) {
        val now = System.currentTimeMillis()
        for (id in ids) {
            val nextAttempts = (attempts[id] ?: 0) + 1
            val shift = 15_000L shl nextAttempts.coerceAtMost(10)
            val delay = shift.coerceAtMost(60L * 60L * 1000L)
            val values = ContentValues().apply {
                put("attempts", nextAttempts)
                put("next_attempt_at", now + delay)
            }
            writableDatabase.update("outbox", values, "id = ?", arrayOf(id.toString()))
        }
    }

    fun pendingCount(): Int {
        writableDatabase.rawQuery("SELECT COUNT(*) FROM outbox", null).use { cursor ->
            cursor.moveToFirst()
            return cursor.getInt(0)
        }
    }

    fun hasSeenCall(callId: Long): Boolean {
        readableDatabase.query(
            "seen_calls",
            arrayOf("call_id"),
            "call_id = ?",
            arrayOf(callId.toString()),
            null,
            null,
            null
        ).use { return it.moveToFirst() }
    }

    fun markCallSeen(callId: Long) {
        val values = ContentValues().apply { put("call_id", callId) }
        writableDatabase.insertWithOnConflict("seen_calls", null, values, SQLiteDatabase.CONFLICT_IGNORE)
    }

    data class Queued(val id: Long, val kind: String, val payload: String, val attempts: Int)

    companion object {
        @Volatile
        private var instance: QueueDb? = null

        fun get(context: Context): QueueDb {
            return instance ?: synchronized(this) {
                instance ?: QueueDb(context).also { instance = it }
            }
        }
    }
}
