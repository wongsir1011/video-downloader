"""把 app/ 打包成網站提供的 zip。"""
import zipfile
from pathlib import Path

root = Path(__file__).parent
with zipfile.ZipFile(root / "site/download/video-downloader.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("downloader.py", "install.bat", "start.bat"):
        z.write(root / "app" / name, f"video-downloader/{name}")
