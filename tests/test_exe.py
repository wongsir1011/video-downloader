"""測試已打包的 EXE：python tests/test_exe.py <EXE> <ffmpeg.exe>
子程序的 PATH 只有 Windows 系統資料夾，模擬沒有安裝任何工具的電腦。"""
import functools
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import downloader

sys.stdout.reconfigure(encoding="utf-8")
exe, ffmpeg = (str(Path(p).resolve()) for p in sys.argv[1:3])
tmp = Path(tempfile.mkdtemp())
(tmp / "srv").mkdir()
subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=5", "-f", "lavfi", "-i",
                "sine=d=5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                str(tmp / "srv/測試.mp4")], check=True)
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
    http.server.SimpleHTTPRequestHandler, directory=str(tmp / "srv")))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/%E6%B8%AC%E8%A9%A6.mp4"
home = tmp / "home"
windows = os.environ["SystemRoot"]
env = {**os.environ, "PATH": f"{windows}\\System32;{windows}", "VIDEO_DOWNLOADER_HOME": str(home)}


def run(name):
    report, out = tmp / f"{name}.json", tmp / name
    started = time.time()
    subprocess.run([exe, "--self-test", url, str(out), str(report)], env=env, timeout=240)
    result = json.loads(report.read_text("utf-8"))
    print(name, f"{time.time() - started:.1f}s", json.dumps(result, ensure_ascii=False)[:1800], flush=True)
    assert "error" not in result and result["ready"]
    assert all(p and Path(p).is_relative_to(home) for p in result["tools"].values()), "用了內置以外的工具"
    assert [j[0] for j in result["jobs"]] == ["done", "done"]
    assert sorted(p.suffix for p in out.iterdir()) == [".mp3", ".mp4"]
    assert "deno" in " ".join(result["verbose"])
    return result


bundled = run("first")["installed"]
run("second")

# 換成舊版 yt-dlp：開啟時應該提示，更新後可以繼續用，也不會被內置版本蓋回舊版
tool = home / "bin/yt-dlp.exe"
subprocess.run([str(tool), "--ignore-config", "--compat-options", "no-certifi",
                "--update-to", "stable@2026.11.23"],
               env={**env, "SSL_CERT_FILE": downloader.child_env()["SSL_CERT_FILE"]}, check=True, timeout=120)
result = run("outdated")
assert result["installed"] == "2026.11.23" and "有新版本" in result["notice"], result
assert result["update"][0], result["update"]  # 程式自己的更新功能
result = run("updated")
assert result["installed"] >= bundled and not result["notice"], result
print("EXE OK")
