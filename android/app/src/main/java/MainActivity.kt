package io.github.wongsir1011.videodownloader

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.BaseAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ListView
import android.widget.ProgressBar
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    private lateinit var urls: EditText
    private lateinit var quality: Spinner
    private lateinit var playlist: CheckBox
    private lateinit var cookies: Button
    private lateinit var update: Button
    private val prefs by lazy { getSharedPreferences("settings", MODE_PRIVATE) }

    private val adapter = object : BaseAdapter() {
        override fun getCount() = Downloads.jobs.size
        override fun getItem(position: Int) = Downloads.jobs[position]
        override fun getItemId(position: Int) = position.toLong()
        override fun getView(position: Int, old: View?, parent: ViewGroup): View {
            val row = old ?: layoutInflater.inflate(R.layout.row, parent, false)
            val job = getItem(position)
            row.findViewById<TextView>(R.id.title).text = job.title
            row.findViewById<TextView>(R.id.status).text = job.status
            row.findViewById<ProgressBar>(R.id.bar).apply {
                progress = job.percent
                visibility = if (job.state == State.RUNNING) View.VISIBLE else View.GONE
            }
            return row
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        setContentView(R.layout.main)
        urls = findViewById(R.id.urls)
        quality = findViewById(R.id.quality)
        playlist = findViewById(R.id.playlist)
        cookies = findViewById(R.id.cookies)
        val names = Rules.qualities.keys.toList()
        quality.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, names)
        quality.setSelection(names.indexOf(prefs.getString("quality", null)).coerceAtLeast(0))
        findViewById<ListView>(R.id.list).apply {
            adapter = this@MainActivity.adapter
            setOnItemClickListener { _, _, position, _ -> onJobClick(Downloads.jobs[position]) }
        }
        findViewById<Button>(R.id.start).setOnClickListener { start() }
        findViewById<Button>(R.id.paste).setOnClickListener {
            val clip = getSystemService(ClipboardManager::class.java).primaryClip
            clip?.getItemAt(0)?.coerceToText(this)?.let { urls.append("$it\n") }
        }
        update = findViewById(R.id.update)
        update.setOnClickListener { button ->
            button.isEnabled = false
            Toast.makeText(this, "正在更新，如有下載會先等它完成…", Toast.LENGTH_LONG).show()
            Downloads.update(this) {
                button.isEnabled = true
                update.text = UPDATE
                checkUpdate()
                Toast.makeText(applicationContext, it, Toast.LENGTH_LONG).show()
            }
        }
        cookies.setOnClickListener { onCookies() }
        showCookies()
        update.text = UPDATE
        checkUpdate()
        if (state == null) receive(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        receive(intent)
    }

    override fun onStart() {
        super.onStart()
        Downloads.listener = { adapter.notifyDataSetChanged() }
        Downloads.onFailed = { checkUpdate(0.2) } // 網站改版是常見原因
        adapter.notifyDataSetChanged()
    }

    override fun onStop() {
        Downloads.listener = null
        Downloads.onFailed = null
        super.onStop()
    }

    private fun checkUpdate(hours: Double = 24.0) = Downloads.checkUpdate(this, (hours * 3600_000).toLong()) { latest -> update.text = "有新版 $latest，按此更新" }

    /** 由 YouTube 等 APP 按「分享」傳來的連結，只填入，不會自動下載。 */
    private fun receive(intent: Intent) {
        if (intent.action != Intent.ACTION_SEND) return
        val shared = Rules.extractUrls(intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty())
        if (shared.isNotEmpty()) urls.append(shared.joinToString("\n", postfix = "\n"))
    }

    private fun start() {
        val list = Rules.extractUrls(urls.text.toString())
        if (list.isEmpty()) {
            Toast.makeText(this, "請先貼上影片連結", Toast.LENGTH_SHORT).show()
            return
        }
        val permission = Manifest.permission.WRITE_EXTERNAL_STORAGE
        if (Build.VERSION.SDK_INT <= 29 && checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(permission), STORAGE)
            return
        }
        if (Build.VERSION.SDK_INT >= 33 && !prefs.getBoolean("askedNotify", false)) {
            prefs.edit().putBoolean("askedNotify", true).apply()
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), NOTIFY)
        }
        val name = quality.selectedItem as String
        prefs.edit().putString("quality", name).apply()
        list.forEach { Downloads.add(this, it, name, playlist.isChecked) }
        urls.text.clear()
    }

    override fun onRequestPermissionsResult(code: Int, permissions: Array<String>, results: IntArray) {
        if (code != STORAGE) return
        if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) start()
        else Toast.makeText(this, "沒有儲存權限，無法下載", Toast.LENGTH_LONG).show()
    }

    private fun onJobClick(job: Job) {
        when (job.state) {
            State.DONE -> play(job.files.first())
            State.QUEUED, State.RUNNING -> AlertDialog.Builder(this).setMessage("取消這個下載？")
                .setPositiveButton("取消下載") { _, _ -> Downloads.cancel(job) }
                .setNegativeButton("繼續下載", null).show()
            State.CANCELLED -> Downloads.retry(this, job)
            State.FAILED -> AlertDialog.Builder(this).setTitle(Rules.explain(job.log)).setMessage(job.log)
                .setPositiveButton("重試") { _, _ -> Downloads.retry(this, job) }
                .setNegativeButton("關閉", null).show()
        }
    }

    private fun play(path: String) {
        MediaScannerConnection.scanFile(applicationContext, arrayOf(path), null) { _, uri ->
            runOnUiThread {
                try {
                    startActivity(Intent(Intent.ACTION_VIEW)
                        .setDataAndType(uri!!, if (path.endsWith(".mp3")) "audio/*" else "video/*")
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                } catch (e: Exception) {
                    Toast.makeText(this, "找不到檔案或播放器：$path", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    private fun showCookies() {
        cookies.text = if (Downloads.cookies(this).exists()) "移除 cookies" else "匯入 cookies"
    }

    private fun onCookies() {
        val file = Downloads.cookies(this)
        if (file.exists()) {
            file.delete()
            showCookies()
            return
        }
        AlertDialog.Builder(this).setTitle("匯入 cookies.txt")
            .setMessage("只在網站要求登入時使用。cookies 等同你的登入憑證，只會存放在這個 APP 內，用來連接影片網站。")
            .setPositiveButton("選擇檔案") { _, _ ->
                @Suppress("DEPRECATION")
                startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), COOKIES)
            }.setNegativeButton("取消", null).show()
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(code: Int, result: Int, data: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(code, result, data)
        val uri = data?.data
        if (code != COOKIES || result != RESULT_OK || uri == null) return
        val text = runCatching {
            contentResolver.openInputStream(uri)!!.use { it.readBytes().decodeToString() }
        }.getOrDefault("")
        if ("\t" in text && (text.startsWith("# ") || text.startsWith("#Http"))) {
            Downloads.cookies(this).writeText(text)
        } else {
            Toast.makeText(this, "這不是有效的 cookies.txt", Toast.LENGTH_LONG).show()
        }
        showCookies()
    }

    private companion object {
        const val UPDATE = "更新 yt-dlp"
        const val STORAGE = 1
        const val NOTIFY = 2
        const val COOKIES = 3
    }
}
