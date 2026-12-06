package com.syncservice.app.queue

import android.content.Context
import com.syncservice.app.Prefs
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

object Uploader {
    private val lock = Any()

    fun flush(context: Context): Boolean {
        synchronized(lock) {
            val prefs = Prefs(context)
            val base = prefs.baseUrl
            val token = prefs.token
            if (base.isEmpty() || token.isEmpty()) return true
            val db = QueueDb.get(context)
            var ok = true
            val due = db.due(40)
            if (due.isEmpty()) return true
            for (kind in listOf("notification", "location", "call", "screen")) {
                val rows = due.filter { it.kind == kind }
                if (rows.isEmpty()) continue
                val sent = postItems(base, token, pathFor(kind), rows.map { JSONObject(it.payload) })
                if (sent) {
                    db.deleteIds(rows.map { it.id })
                } else {
                    db.postpone(rows.map { it.id }, rows.associate { it.id to it.attempts })
                    ok = false
                }
            }
            return ok
        }
    }

    fun ping(base: String, token: String): String {
        val root = base.trim().trimEnd('/')
        if (!root.startsWith("http://") && !root.startsWith("https://")) {
            return "주소는 http:// 또는 https:// 로 시작해야 합니다."
        }
        return try {
            val connection = open(URL("$root/api/ping"), token, "GET", null)
            val code = connection.responseCode
            connection.disconnect()
            when (code) {
                in 200..299 -> "연결됨"
                401 -> "토큰이 맞지 않습니다"
                else -> "서버 응답 $code"
            }
        } catch (error: Exception) {
            "연결할 수 없습니다"
        }
    }

    private fun pathFor(kind: String): String {
        return when (kind) {
            "notification" -> "notifications"
            "location" -> "locations"
            "screen" -> "screen"
            else -> "calls"
        }
    }

    private fun postItems(base: String, token: String, path: String, items: List<JSONObject>): Boolean {
        if (items.isEmpty()) return true
        return try {
            val array = JSONArray()
            items.forEach { array.put(it) }
            val body = JSONObject().put("items", array).toString()
            val connection = open(URL("$base/api/$path"), token, "POST", body)
            val code = connection.responseCode
            connection.disconnect()
            code in 200..299
        } catch (error: Exception) {
            false
        }
    }

    private fun open(url: URL, token: String, method: String, body: String?): HttpURLConnection {
        val connection = url.openConnection() as HttpURLConnection
        connection.requestMethod = method
        connection.connectTimeout = 20_000
        connection.readTimeout = 30_000
        connection.setRequestProperty("X-Ingest-Token", token)
        connection.setRequestProperty("Accept", "application/json")
        if (body != null) {
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            connection.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        }
        return connection
    }
}
