#!/bin/bash
# 安裝影片下載器所需的工具（macOS）
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v brew >/dev/null; then
  echo "找不到 Homebrew。請先到 https://brew.sh 按官方步驟安裝，再執行這個檔案。"
  exit 1
fi
echo "將經 Homebrew 安裝 Python、yt-dlp、FFmpeg 和 Deno…"
if brew install python@3.13 python-tk@3.13 yt-dlp ffmpeg deno; then
  echo "完成。現在可以開啟 start.command。"
else
  echo "安裝未完成，請查看上面的錯誤。"
  exit 1
fi
