"""把 app/ 打包成網站提供的 Windows 和 macOS zip。"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
PACKAGES = {
    "video-downloader.zip": ("install.bat", "start.bat"),
    "video-downloader-mac.zip": ("install.command", "start.command"),
}

for package, scripts in PACKAGES.items():
    with zipfile.ZipFile(ROOT / "site/download" / package, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("downloader.py", *scripts):
            newline = b"\r\n" if name.endswith(".bat") else b"\n"
            data = (ROOT / "app" / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline)
            info = zipfile.ZipInfo(f"video-downloader/{name}", (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # 保留 Mac 所需的執行權限
            info.external_attr = (0o100755 if name.endswith(".command") else 0o100644) << 16
            z.writestr(info, data)
