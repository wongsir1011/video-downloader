package io.github.wongsir1011.videodownloader

import android.Manifest
import android.content.Intent
import android.os.Build
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** 測試影片由執行測試的電腦提供（10.0.2.2:8791）。 */
@RunWith(AndroidJUnit4::class)
class DownloadTest {
    @get:Rule
    val permission: GrantPermissionRule =
        if (Build.VERSION.SDK_INT <= 29) GrantPermissionRule.grant(Manifest.permission.WRITE_EXTERNAL_STORAGE)
        else GrantPermissionRule.grant()

    private val test = InstrumentationRegistry.getInstrumentation()
    private val base = "http://10.0.2.2:8791/"
    private val names = Rules.qualities.keys.toList()

    private fun waitFor(what: String, seconds: Int, condition: () -> Boolean) {
        val end = System.currentTimeMillis() + seconds * 1000
        while (System.currentTimeMillis() < end) {
            if (condition()) return
            Thread.sleep(100)
        }
        throw AssertionError("$what: " + Downloads.jobs.map { "${it.state} ${it.status} ${it.log} ${it.lines}" })
    }

    @Test
    fun rules() {
        assertEquals(listOf("https://youtu.be/a"), Rules.extractUrls("看 https://youtu.be/a。 https://youtu.be/a"))
        assertTrue(Rules.isYouTube("https://m.youtube.com/watch?v=a"))
        assertTrue(!Rules.isYouTube("https://notyoutube.com/x"))
    }

    @Test
    fun versions() {
        assertTrue(Rules.isNewer("2026.12.12", "2025.11.12"))
        assertTrue(Rules.isNewer("2026.12.12.1", "2026.12.12"))
        assertTrue(!Rules.isNewer("2026.02.04", "2026.02.04"))
        assertTrue(!Rules.isNewer("2026.02.04", "2026.12.12"))
    }

    @Test
    fun downloads() {
        val context = test.targetContext
        test.startActivitySync(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        val jobs = mutableListOf<Job>()
        test.runOnMainSync {
            jobs += Downloads.add(context, base + "clip.mp4", names[0], false)
            jobs += Downloads.add(context, base + "clip.mp4", names[4], false)
            jobs += Downloads.add(context, base + "none.mp4", names[1], false)
            jobs += Downloads.add(context, base + "slow.mp4", names[2], false)
        }
        waitFor("slow progress", 150) { jobs[3].state == State.RUNNING && jobs[3].percent > 0 }
        test.uiAutomation.takeScreenshot()?.let { image ->
            File(context.getExternalFilesDir(null), "screen.png").outputStream()
                .use { image.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        }
        test.runOnMainSync { Downloads.cancel(jobs[3]) }
        waitFor("all finished", 30) { jobs.all { it.state != State.QUEUED && it.state != State.RUNNING } }
        assertEquals(jobs.joinToString { it.log + it.lines },
            listOf(State.DONE, State.DONE, State.FAILED, State.CANCELLED), jobs.map { it.state })
        assertTrue(jobs[0].files.single().endsWith(".mp4") && File(jobs[0].files.single()).length() > 100_000)
        assertTrue(jobs[1].files.single().endsWith(".mp3") && File(jobs[1].files.single()).length() > 10_000)
    }

    @Test
    fun updateThenDownload() {
        val context = test.targetContext
        // 內置版本較舊，應該提示有新版；更新後便不再提示
        var found = ""
        for (attempt in 1..12) { // 模擬器剛開機時，網絡可能未就緒
            Downloads.checkUpdate(context) { found = it }
            Thread.sleep(5000)
            if (found.isNotEmpty()) break
        }
        assertTrue("new version found", found.isNotEmpty())
        var message = ""
        Downloads.update(context) { message = it }
        waitFor("update", 90) { message.isNotEmpty() }
        assertTrue(message, message.startsWith("yt-dlp 已是最新版本"))
        found = ""
        Downloads.checkUpdate(context) { found = it }
        Thread.sleep(3000)
        assertEquals("", found)
        lateinit var job: Job
        test.runOnMainSync { job = Downloads.add(context, base + "clip.mp4", names[3], false) }
        waitFor("download after update", 60) { job.state == State.DONE }
    }
}
