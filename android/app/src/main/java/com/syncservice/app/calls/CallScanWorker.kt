package com.syncservice.app.calls

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequest
import androidx.work.PeriodicWorkRequest
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import com.syncservice.app.queue.Uploader
import java.util.concurrent.TimeUnit

class CallScanWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        CallLogSync.scan(applicationContext)
        Uploader.flush(applicationContext)
        return Result.success()
    }

    companion object {
        fun kick(context: Context) {
            val request = OneTimeWorkRequest.Builder(CallScanWorker::class.java)
                .setConstraints(
                    Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniqueWork("call-scan-now", ExistingWorkPolicy.KEEP, request)
        }

        fun schedule(context: Context) {
            val request = PeriodicWorkRequest.Builder(CallScanWorker::class.java, 15, TimeUnit.MINUTES)
                .setConstraints(
                    Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "call-scan",
                ExistingPeriodicWorkPolicy.KEEP,
                request
            )
        }
    }
}
