# 影片下載器

Windows 桌面程式，下載 YouTube、Facebook 及 Instagram 影片。介面以 Python tkinter 編寫，下載由 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 負責。

## 安裝（Windows 10／11）

1. 下載並解壓 `site/download/video-downloader.zip`。
2. 執行 `install.bat`，經 winget 安裝 Python、yt-dlp、FFmpeg 和 Deno（已有的會略過）。
3. 執行 `start.bat`。

## 需要登入的影片

YouTube 經常要求登入。先在 Firefox 普通視窗登入，再在「登入資料」選「Firefox 的登入狀態」；也可用 cookies.txt。cookies 等同登入憑證，切勿分享。

## 資料夾

- `app/`：程式原始碼
- `site/`：下載網站（靜態），由 Vercel 部署
- `build.py`：修改 `app/` 後執行，重新打包 zip

請只下載你擁有或已獲授權的影片，並遵守各平台條款。本程式與 YouTube、Meta 無關。
