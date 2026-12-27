"""整合測試：開啟真正的視窗，由本機伺服器下載測試影片。
用法：python tests/test_app.py <downloader.py 所在資料夾> [截圖路徑]"""
import functools
import http.server
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, sys.argv[1])
import downloader as d

tmp = Path(tempfile.mkdtemp())
(tmp / "srv").mkdir()
d.SETTINGS_FILE = tmp / "settings.json"
for name in ("測試影片.mp4", "slow.mp4"):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:d=10",
                    "-f", "lavfi", "-i", "sine=d=10", "-c:v", "libx264", "-b:v", "3M",
                    "-c:a", "aac", str(tmp / "srv" / name)], check=True)

assert d.detect_site("https://m.youtube.com/watch?v=a") == "YouTube"
assert d.detect_site("https://notyoutube.com/x") == "其他"
assert d.detect_site("ftp://a") is None
assert d.parse_version("2026.12.12") > d.parse_version("2026.2.4") > d.parse_version("")
if d.IS_WINDOWS:
    # 給 yt-dlp 的憑證清單要有有效的 ISRG Root X2，並且沒有過期憑證
    ca = d.ssl.SSLContext(d.ssl.PROTOCOL_TLS_CLIENT)
    ca.load_verify_locations(d.child_env()["SSL_CERT_FILE"])
    certs = ca.get_ca_certs()
    assert all(d.ssl.cert_time_to_seconds(c["notAfter"]) > time.time() for c in certs)
    assert any("ISRG Root X2" in str(c["subject"]) for c in certs)
    assert d.run_update({**d.child_env(), "HTTPS_PROXY": "http://127.0.0.1:9"})[0] is False
assert d.firefox_state() in ("ready", "unused", "missing")
assert d.extract_urls("看 https://youtu.be/a。 https://youtu.be/a") == ["https://youtu.be/a"]


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def copyfile(self, source, output):
        try:
            while block := source.read(65536):
                output.write(block)
                if "slow" in self.path:
                    time.sleep(0.5)
        except OSError:
            pass


server = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 0), functools.partial(Handler, directory=str(tmp / "srv")))
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}/"
real_version, d.installed_version = d.installed_version, lambda: "2020.01.01"
app = d.App()
app.folder.set(str(tmp / "out"))
qualities = list(d.QUALITIES)


def wait(condition, seconds=60):
    end = time.time() + seconds
    while time.time() < end and not condition():
        app.update()
        time.sleep(0.02)
    assert condition(), [(j.state, j.log) for j in app.jobs.values()]


wait(lambda: "有新版本" in str(app.notice["text"]))  # 舊版會有提示
latest = app.update_info["latest"]
d.installed_version = lambda: latest
app.check_update()
wait(lambda: not str(app.notice["text"]))  # 更新後提示消失
d.installed_version = real_version
assert d.parse_version(d.installed_version())

# 選 Firefox 時，按安裝情況提供下載頁或提示
opened, told = [], []
d.webbrowser.open = opened.append
d.messagebox.askyesno = lambda *a, **k: True
d.messagebox.showinfo = lambda *a, **k: told.append(a)
for state in ("ready", "unused", "missing"):
    d.firefox_state = lambda: state
    app.login.set(d.LOGIN_FIREFOX)
    app.pick_login()
assert opened == ["https://www.firefox.com/"] and len(told) == 1
app.login.set(d.LOGIN_NONE)

for path, quality in ((quote("測試影片.mp4"), 0), (quote("測試影片.mp4"), 4), ("none.mp4", 1), ("slow.mp4", 2)):
    app.quality.set(qualities[quality])
    app.url_box.insert("end", base + path)
    app.add_jobs()
jobs = list(app.jobs.values())
slow = jobs[3]
wait(lambda: getattr(slow, "percent", None))
if len(sys.argv) > 2:
    app.lift()
    end = time.time() + 1
    wait(lambda: time.time() > end)
    subprocess.run(["screencapture", "-x", sys.argv[2]])
app.tree.selection_set(slow.row)
app.cancel_selected()
wait(lambda: all(j.state not in ("queued", "running") for j in jobs))
assert [j.state for j in jobs] == ["done", "done", "failed", "cancelled"], [(j.state, j.log) for j in jobs]
assert slow.process.poll() is not None
assert all(j.temp and not Path(j.temp).exists() for j in jobs), "留下了暫存檔"
names = sorted(p.suffix for p in (tmp / "out").iterdir() if p.suffix != ".part")
assert names == [".mp3", ".mp4"], names
app.on_close()
print("OK", sys.platform)
