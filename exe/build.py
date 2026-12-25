"""製作 dist/VideoDownloader.exe（在 Windows 執行）。
先安裝：pip install -r exe/requirements.txt"""
import hashlib
import io
import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

import PyInstaller.__main__
from PIL import Image, ImageDraw

HERE = Path(__file__).parent.resolve()
ROOT, BUILD = HERE.parent, HERE / "build"
SOURCES = json.loads((HERE / "tools.json").read_text("utf-8"))
VERSION = (HERE / "VERSION").read_text("utf-8").strip()


def fetch(name):
    tool = SOURCES[name]
    with urllib.request.urlopen(tool["url"], timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != tool["sha256"]:
        raise SystemExit(f"{name}: SHA-256 不符，停止製作")
    return data


shutil.rmtree(BUILD, ignore_errors=True)
tools = BUILD / "tools"
tools.mkdir(parents=True)
(tools / "yt-dlp.exe").write_bytes(fetch("yt-dlp"))
with zipfile.ZipFile(io.BytesIO(fetch("deno"))) as z:
    (tools / "deno.exe").write_bytes(z.read("deno.exe"))
with zipfile.ZipFile(io.BytesIO(fetch("ffmpeg"))) as z:
    for item in z.namelist():
        name = item.rsplit("/", 1)[-1]
        if "/bin/" in item and name and name != "ffplay.exe":
            (tools / name).write_bytes(z.read(item))
        elif name == "LICENSE.txt":
            (tools / "FFMPEG_LICENSE.txt").write_bytes(z.read(item))
shutil.copy(HERE / "THIRD_PARTY.txt", tools)
shutil.copy(HERE / "tools.json", tools / "bundle-sources.json")
with zipfile.ZipFile(BUILD / "tools.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for file in sorted(tools.iterdir()):
        z.write(file, file.name)
(BUILD / "bundle.json").write_text(
    json.dumps({name: tool["version"] for name, tool in SOURCES.items()}), "utf-8")

icon = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(icon)
draw.rounded_rectangle((0, 0, 255, 255), 56, fill="#0b5d63")
draw.line((128, 52, 128, 152), fill="white", width=24)
draw.line((78, 108, 128, 158, 178, 108), fill="white", width=24, joint="curve")
draw.line((68, 202, 188, 202), fill="white", width=24)
icon.save(BUILD / "icon.ico", sizes=[(n, n) for n in (16, 32, 48, 64, 128, 256)])

numbers = tuple([*map(int, VERSION.split(".")), 0, 0, 0][:4])
(BUILD / "version.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[StringFileInfo([StringTable('040404B0', [
    StringStruct('FileDescription', '影片下載器'), StringStruct('ProductName', '影片下載器'),
    StringStruct('FileVersion', '{VERSION}'), StringStruct('ProductVersion', '{VERSION}'),
    StringStruct('OriginalFilename', 'VideoDownloader.exe')])]),
    VarFileInfo([VarStruct('Translation', [0x0404, 1200])])])
""", "utf-8")

PyInstaller.__main__.run([
    str(HERE / "main.py"), "--name", "VideoDownloader", "--onefile", "--windowed", "--noconfirm", "--noupx",
    "--paths", str(ROOT / "app"), "--add-data", f"{BUILD / 'tools.zip'};.",
    "--add-data", f"{BUILD / 'bundle.json'};.", "--splash", str(HERE / "splash.png"), "--icon", str(BUILD / "icon.ico"),
    "--version-file", str(BUILD / "version.txt"), "--distpath", str(ROOT / "dist"),
    "--workpath", str(BUILD / "work"), "--specpath", str(BUILD)])
exe = ROOT / "dist/VideoDownloader.exe"
print(exe, f"{exe.stat().st_size / 1048576:.0f} MB", hashlib.sha256(exe.read_bytes()).hexdigest())
