# 影片下載器

Windows、macOS 和 Android 程式，下載 YouTube、Facebook 及 Instagram 影片。桌面版以 Python tkinter 編寫，Android 版以 Kotlin 編寫，下載由 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 負責。

## Windows 10／11：單一 EXE

在 [Releases](https://github.com/wongsir1011/video-downloader/releases/latest) 下載 `VideoDownloader.exe`，雙擊即可，不用安裝其他工具。內置元件和設定放在 `%LOCALAPPDATA%\VideoDownloader`，令 yt-dlp 可以自行更新。

## Windows 10／11：ZIP 版

1. 下載並解壓 `site/download/video-downloader.zip`。
2. 執行 `install.bat`，經 winget 安裝 Python、yt-dlp、FFmpeg 和 Deno（已有的會略過）。
3. 執行 `start.bat`。

## 安裝（macOS）

1. 安裝 [Homebrew](https://brew.sh)，再解壓 `site/download/video-downloader-mac.zip`。
2. 在終端機執行 `bash install.command`。
3. 在終端機執行 `bash start.command`。

## 安裝（Android 7 或以上）

在 [Releases](https://github.com/wongsir1011/video-downloader/releases/latest) 下載 APK。推送 `v*` 標籤會由 GitHub Actions 建置、簽署並發佈。

## 需要登入的影片

YouTube 經常要求登入。先在 [Firefox](https://www.firefox.com/) 普通視窗登入，再在「登入資料」選「Firefox 的登入狀態」；也可用 cookies.txt。cookies 等同登入憑證，切勿分享。

## 資料夾

- `app/`：桌面版原始碼（Windows 和 macOS）
- `android/`：Android 版原始碼，以 GPL-3.0 授權，因為使用了 GPL-3.0 的 [youtubedl-android](https://github.com/yausername/youtubedl-android)
- `exe/`：製作單一 EXE。內置元件的版本、來源和 SHA-256 在 `tools.json`，授權說明在 `THIRD_PARTY.txt`
- `tests/`：整合測試，由 GitHub Actions 在雲端 Windows、Mac 和 Android 模擬器執行
- `site/`：下載網站（靜態），由 Vercel 部署
- `build.py`：修改 `app/` 後執行，重新打包 zip

請只下載你擁有或已獲授權的影片，並遵守各平台條款。本程式與 YouTube、Meta 無關。
