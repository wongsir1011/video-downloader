package io.github.wongsir1011.videodownloader

import java.net.URI

/** 連結、格式和錯誤訊息的規則，與桌面版 app/downloader.py 一致。 */
object Rules {
    private fun mp4(sort: String) =
        listOf("-S", "$sort,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4")

    val qualities = linkedMapOf(
        "最佳畫質 (MP4)" to mp4("res,fps"),
        "最高 1080p (MP4)" to mp4("res:1080"),
        "最高 720p (MP4)" to mp4("res:720"),
        "最高 480p (MP4)" to mp4("res:480"),
        "只要聲音 (MP3)" to listOf("-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"),
    )

    private val hints = listOf(
        "private|friends" to "私人影片，需要有權限的帳戶登入",
        "log ?in|cookies|not a bot|empty media response|rate.?limit" to "網站要求登入，請匯入 cookies.txt 後重試",
        "unsupported url|no video|cannot parse" to "找不到影片；請檢查連結，或按「更新 yt-dlp」",
        "unavailable|removed|404" to "影片不存在或在你的地區無法觀看",
        "timed out|getaddrinfo|resolve|connection" to "網絡連線失敗，請重試",
        "403" to "網站拒絕下載，請按「更新 yt-dlp」後重試",
        "permission denied" to "沒有儲存權限，請在系統設定允許",
    )

    fun explain(error: String) =
        hints.firstOrNull { Regex(it.first, RegexOption.IGNORE_CASE).containsMatchIn(error) }?.second
            ?: "下載失敗（點選查看詳情）"

    fun isNewer(latest: String, installed: String): Boolean {
        val (a, b) = listOf(latest, installed).map { v -> Regex("\\d+").findAll(v).map { it.value.toInt() }.toList() }
        for (i in 0 until maxOf(a.size, b.size)) {
            val difference = a.getOrElse(i) { 0 } - b.getOrElse(i) { 0 }
            if (difference != 0) return difference > 0
        }
        return false
    }

    private fun host(url: String) = runCatching { URI(url).host?.lowercase() }.getOrNull()

    fun isYouTube(url: String) = host(url).orEmpty().let { h ->
        listOf("youtube.com", "youtu.be").any { h == it || h.endsWith(".$it") }
    }

    fun extractUrls(text: String) = Regex("https?://[^\\s<>\"']+").findAll(text)
        .map { it.value.trimEnd('.', ',', ';', '，', '。', '；', '、', ')', '）') }
        .filter { host(it) != null }.distinct().toList()

    fun arguments(quality: String, folder: String, playlist: Boolean, youTube: Boolean, cookies: String?): List<String> {
        val format = qualities.getValue(quality)
        // MP3 用另一個檔名，以免轉檔後刪走已下載的 MP4
        val suffix = if ("-x" in format) " (音訊)" else "%(height& {}p|)s"
        return buildList {
            addAll(listOf("--ignore-config", "--no-update", "--newline", "--progress", "--no-mtime", "--windows-filenames"))
            addAll(listOf("-P", folder, "-o", "%(title).80B [%(id)s]$suffix.%(ext)s"))
            addAll(listOf("--print", "before_dl:@@T|%(title)s", "--print", "after_move:@@F|%(filepath)s"))
            addAll(listOf("--progress-template",
                "download:@@P|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|" +
                    "%(progress.total_bytes_estimate)s|%(progress.speed)s"))
            addAll(listOf("--progress-template", "postprocess:@@M|"))
            addAll(format)
            add(if (playlist) "--yes-playlist" else "--no-playlist")
            if (!playlist && youTube) addAll(listOf("--playlist-items", "1"))
            if (cookies != null) addAll(listOf("--cookies", cookies))
            add("--") // 之後只會是連結
        }
    }
}
