package com.syncservice.app

import java.util.concurrent.Executors

object Bg {
    private val executor = Executors.newSingleThreadExecutor()

    fun go(block: () -> Unit) {
        executor.execute(block)
    }
}
