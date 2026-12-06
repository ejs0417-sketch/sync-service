package com.syncservice.app

import android.content.Context

class Prefs(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences(NAME, Context.MODE_PRIVATE)

    var baseUrl: String
        get() = prefs.getString(KEY_URL, "") ?: ""
        set(value) = prefs.edit().putString(KEY_URL, value.trim().trimEnd('/')).apply()

    var token: String
        get() = prefs.getString(KEY_TOKEN, "") ?: ""
        set(value) = prefs.edit().putString(KEY_TOKEN, value.trim()).apply()

    var notificationsEnabled: Boolean
        get() = prefs.getBoolean(KEY_NOTES, true)
        set(value) = prefs.edit().putBoolean(KEY_NOTES, value).apply()

    var locationEnabled: Boolean
        get() = prefs.getBoolean(KEY_LOCATION, true)
        set(value) = prefs.edit().putBoolean(KEY_LOCATION, value).apply()

    var callsEnabled: Boolean
        get() = prefs.getBoolean(KEY_CALLS, true)
        set(value) = prefs.edit().putBoolean(KEY_CALLS, value).apply()

    var screenEnabled: Boolean
        get() = prefs.getBoolean(KEY_SCREEN, true)
        set(value) = prefs.edit().putBoolean(KEY_SCREEN, value).apply()

    var callSyncSince: Long
        get() = prefs.getLong(KEY_SINCE, 0L)
        set(value) = prefs.edit().putLong(KEY_SINCE, value).apply()

    fun markCallsEnabledNow() {
        if (callSyncSince == 0L) {
            callSyncSince = System.currentTimeMillis()
        }
    }

    companion object {
        private const val NAME = "sync_service"
        private const val KEY_URL = "base_url"
        private const val KEY_TOKEN = "token"
        private const val KEY_NOTES = "notifications"
        private const val KEY_LOCATION = "location"
        private const val KEY_CALLS = "calls"
        private const val KEY_SCREEN = "screen"
        private const val KEY_SINCE = "call_sync_since"
    }
}
