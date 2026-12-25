#!/bin/bash
# 開啟影片下載器（macOS）
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$(dirname "$0")" || exit 1
if ! command -v python3.13 >/dev/null || ! python3.13 -c "import tkinter" 2>/dev/null; then
  echo "未安裝所需工具，請先執行 install.command。"
  exit 1
fi
nohup python3.13 downloader.py >/dev/null 2>&1 &
echo "影片下載器已開啟，可以關閉這個視窗。"
