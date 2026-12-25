package io.github.wongsir1011.videodownloader

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.media.MediaScannerConnection
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.yausername.ffmpeg.FFmpeg
import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.util.concurrent.Executors
import kotlin.concurrent.thread

enum class State { QUEUED, RUNNING, DONE, FAILED, CANCELLED }

class Job(val url: String, val quality: String, val playlist: Boolean) {
    val id: String = UUID.randomUUID().toString()
    @Volatile var cancelled = false
    @Volatile var state = State.QUEUED
    var title = url
    var status = "等候中"
    var percent = 0
    var log = ""
    @Volatile var lines = ""
    val files = mutableListOf<String>()
}

/** 下載隊列。工作在單一背景執行緒進行，畫面資料只在主執行緒更改。 */
@SuppressLint("StaticFieldLeak") // 只保存 application context
object Downloads {
    val jobs = mutableListOf<Job>()
    var listener: (() -> Unit)? = null
    var onFailed: (() -> Unit)? = null
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var context: Context

    val folder: File
        get() = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "影片下載器")

    fun cookies(context: Context) = File(context.filesDir, "cookies.txt")

    fun add(context: Context, url: String, quality: String, playlist: Boolean): Job {
        val job = Job(url, quality, playlist)
        jobs.add(0, job)
        submit(context, job)
        return job
    }

    private fun submit(context: Context, job: Job) {
        this.context = context.applicationContext
        this.context.startService(Intent(this.context, DownloadService::class.java))
        worker.execute { run(job) }
        listener?.invoke()
    }

    fun retry(context: Context, old: Job) {
        val job = Job(old.url, old.quality, old.playlist)
        jobs[jobs.indexOf(old)] = job
        submit(context, job)
    }

    fun cancel(job: Job) {
        job.cancelled = true
        if (job.state == State.QUEUED) {
            job.state = State.CANCELLED
            job.status = "已取消"
        } else if (job.state == State.RUNNING) {
            job.status = "取消中…"
            YoutubeDL.getInstance().destroyProcessById(job.id)
        }
        listener?.invoke()
    }

    fun update(context: Context, done: (String) -> Unit) {
        val app = context.applicationContext
        worker.execute {
            val text = try {
                prepare(app)
                YoutubeDL.getInstance().updateYoutubeDL(app)
                "yt-dlp 已是最新版本：" + (YoutubeDL.getInstance().versionName(app) ?: "")
            } catch (e: Exception) {
                "更新失敗，請檢查網絡後再試。\n" + e.message
            }
            main.post { done(text) }
        }
    }

    /** 背景檢查有沒有新版 yt-dlp，maxAge 毫秒內不會重複上網查；有新版才呼叫 found。 */
    fun checkUpdate(context: Context, maxAge: Long = DAY, found: (String) -> Unit) {
        val app = context.applicationContext
        val prefs = app.getSharedPreferences("settings", Context.MODE_PRIVATE)
        thread {
            try {
                val now = System.currentTimeMillis()
                var latest = prefs.getString("latest", null)
                if (latest == null || now - prefs.getLong("checked", 0) !in 0 until maxAge) {
                    val connection = URL("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest")
                        .openConnection() as HttpURLConnection
                    connection.connectTimeout = 15000
                    connection.readTimeout = 15000
                    latest = connection.inputStream.use { JSONObject(it.reader().readText()).getString("tag_name") }
                    prefs.edit().putString("latest", latest).putLong("checked", now).apply()
                }
                val installed = YoutubeDL.getInstance().version(app) ?: BUNDLED
                if (latest != null && Rules.isNewer(latest, installed)) main.post { found(latest) }
            } catch (e: Exception) {
                Log.w("VideoDownloader", "update check failed", e) // 沒有網絡時不打擾用戶
            }
        }
    }

    private const val DAY = 24 * 60 * 60 * 1000L
    private const val BUNDLED = "2025.11.12" // youtubedl-android 0.18.1 內置的 yt-dlp

    private fun prepare(app: Context) {
        YoutubeDL.getInstance().init(app)
        FFmpeg.getInstance().init(app)
    }

    private fun change(action: () -> Unit) = main.post { action(); listener?.invoke() }

    private fun run(job: Job) {
        if (!job.cancelled) {
            job.state = State.RUNNING
            change { job.status = "準備中…" }
            try {
                prepare(context)
                folder.mkdirs()
                val cookies = cookies(context).takeIf { it.exists() }?.path
                val request = YoutubeDLRequest(job.url).addCommands(
                    Rules.arguments(job.quality, folder.path, job.playlist, Rules.isYouTube(job.url), cookies))
                if (!job.cancelled) {
                    YoutubeDL.getInstance().execute(request, job.id, true) { _, _, line -> onLine(job, line) }
                }
                finish(job, if (job.files.isEmpty()) State.FAILED else State.DONE)
            } catch (e: Exception) {
                job.log = e.message.orEmpty()
                finish(job, State.FAILED)
            }
        }
        main.post {
            if (jobs.none { it.state == State.QUEUED || it.state == State.RUNNING }) {
                context.stopService(Intent(context, DownloadService::class.java))
            }
        }
    }

    private fun finish(job: Job, result: State) {
        val state = if (job.cancelled) State.CANCELLED else result
        if (state == State.DONE) {
            MediaScannerConnection.scanFile(context, job.files.toTypedArray(), null, null)
        }
        if (state == State.FAILED) {
            // stdout 與 stderr 合併，錯誤原因在 ERROR 行
            job.log = Regex("ERROR:.*").findAll(job.lines + job.log).lastOrNull()?.value ?: job.log.takeLast(1500)
        }
        job.state = state
        change {
            job.percent = if (state == State.DONE) 100 else 0
            job.status = when (state) {
                State.DONE -> "✔ 完成"
                State.CANCELLED -> "已取消"
                else -> "✘ " + Rules.explain(job.log)
            }
            if (state == State.FAILED) onFailed?.invoke()
        }
    }

    private fun onLine(job: Job, line: String) {
        // 剛啟動時按取消，程序可能未登記，所以在這裡再停一次
        if (job.cancelled) {
            YoutubeDL.getInstance().destroyProcessById(job.id)
            return
        }
        when {
            line.startsWith("@@F|") -> job.files.add(line.drop(4))
            line.startsWith("@@T|") -> change { job.title = line.drop(4) }
            line.startsWith("@@M|") -> change { job.status = "合併／轉檔中…" }
            line.startsWith("@@P|") -> {
                val n = line.split("|").drop(1).map { it.toDoubleOrNull() }
                val total = n[1] ?: n[2]
                val percent = if (n[0] != null && total != null && total > 0) (n[0]!! / total * 100).toInt().coerceAtMost(100) else null
                val speed = n[3]?.let { "  %.1f MB/s".format(it / 1048576) }.orEmpty()
                change {
                    if (job.state == State.RUNNING && !job.cancelled) {
                        job.percent = percent ?: 0
                        job.status = (percent?.let { "$it%" } ?: "%.1f MB".format((n[0] ?: 0.0) / 1048576)) + speed
                    }
                }
            }
            line.isNotBlank() -> job.lines = (job.lines + line + "\n").takeLast(3000)
        }
    }
}
