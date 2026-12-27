"""單一 EXE 的入口。另有 --self-test，供自動測試檢查已打包的程式。"""
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

import downloader

try:
    import pyi_splash  # 開啟畫面，只在打包後存在
except ImportError:
    pyi_splash = None

# PyInstaller 會改動 DLL 搜尋路徑，還原後才開啟 yt-dlp 等外部程式
ctypes.windll.kernel32.SetDllDirectoryW(None)


def close_splash():
    if pyi_splash:
        pyi_splash.close()


def self_test(url, folder, report):
    """用真正的視窗下載 MP4 和 MP3，把結果寫入 report。"""
    result = {}
    try:
        started = time.time()
        app = downloader.App()
        close_splash()

        def wait(condition, seconds):
            end = time.time() + seconds
            while time.time() < end and not condition():
                app.update()
                time.sleep(0.02)
            return condition()

        result["ready"] = wait(lambda: app.ready, 90)
        result["prepare_seconds"] = round(time.time() - started, 1)
        result["tools"] = {t: downloader.shutil.which(t) for t in ("yt-dlp", "ffmpeg", "ffprobe", "deno")}
        app.folder.set(folder)
        for quality in (list(downloader.QUALITIES)[0], list(downloader.QUALITIES)[4]):
            app.quality.set(quality)
            app.url_box.insert("end", url)
            app.add_jobs()
        jobs = list(app.jobs.values())
        wait(lambda: all(j.state not in ("queued", "running") for j in jobs), 90)
        result["jobs"] = [(j.state, j.files, j.log) for j in jobs]
        wait(lambda: str(app.notice["text"]), 8)
        result["notice"] = str(app.notice["text"])
        verbose = subprocess.run(["yt-dlp", "--ignore-config", "-v"], capture_output=True, text=True,
                                 errors="replace", creationflags=downloader.NO_WINDOW)
        result["verbose"] = [line for line in verbose.stderr.splitlines()
                             if "exe versions" in line or "JS runtimes" in line]
        result["installed"] = downloader.installed_version()
        if result["notice"]:
            result["update"] = downloader.run_update(app.child_env)
        app.on_close()
    except Exception as exc:
        result["error"] = repr(exc)
    Path(report).write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--self-test":
        self_test(*sys.argv[2:])
    else:
        app = downloader.App()
        app.update()
        close_splash()
        app.mainloop()
