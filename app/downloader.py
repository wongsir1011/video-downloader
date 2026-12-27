"""影片下載器：YouTube / Facebook / Instagram（介面用 tkinter，下載由 yt-dlp 負責）。"""
import json
import os
import queue
import re
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
import webbrowser
import zipfile
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlparse

MAX_PARALLEL = 2
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IS_WINDOWS, IS_MAC = os.name == "nt", sys.platform == "darwin"
FONT = ("PingFang TC", 13) if IS_MAC else ("Microsoft JhengHei UI", 10)
FROZEN = getattr(sys, "frozen", False)  # 單一 EXE 版
if FROZEN:
    DATA_DIR = Path(os.environ.get("VIDEO_DOWNLOADER_HOME")
                    or Path(os.environ["LOCALAPPDATA"]) / "VideoDownloader")
    TOOLS_DIR = DATA_DIR / "bin"
    os.environ["PATH"] = f"{TOOLS_DIR}{os.pathsep}{os.environ.get('PATH', '')}"
else:
    DATA_DIR = Path(__file__).parent
SETTINGS_FILE = DATA_DIR / "settings.json"
FIREFOX_URL = "https://www.firefox.com/"
CHECK_INTERVAL = 24 * 60 * 60
INSTALLER = "install.command" if IS_MAC else "install.bat"
if IS_MAC:  # 由 Finder 開啟時，PATH 未必包括 Homebrew
    os.environ["PATH"] = os.pathsep.join(
        ["/opt/homebrew/bin", "/usr/local/bin", os.environ.get("PATH", "")])

SITES = {
    "YouTube": ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    "Facebook": ("facebook.com", "fb.watch", "fb.com"),
    "Instagram": ("instagram.com",),
}

# 先按解像度挑選，同解像度優先 H.264 + AAC，方便在各種播放器播放
QUALITIES = {
    "最佳畫質 (MP4)": ["-S", "res,fps,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"],
    "最高 1080p (MP4)": ["-S", "res:1080,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"],
    "最高 720p (MP4)": ["-S", "res:720,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"],
    "最高 480p (MP4)": ["-S", "res:480,vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"],
    "只要聲音 (MP3)": ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"],
}

# 使用 Windows 憑證庫：Norton 等防毒軟件會重新簽發 HTTPS 憑證，yt-dlp 自帶的清單不認得
BASE_COMMAND = ["yt-dlp", "--ignore-config", "--compat-options", "no-certifi"]

# Let's Encrypt 的根憑證（2040 年到期）。不少 Windows 只存有它在 2025 年過期的舊版，
# OpenSSL 會優先選用而驗證失敗，所以要補上有效的一張。來源：https://letsencrypt.org/certificates/
ISRG_ROOT_X2 = """\
-----BEGIN CERTIFICATE-----
MIICGzCCAaGgAwIBAgIQQdKd0XLq7qeAwSxs6S+HUjAKBggqhkjOPQQDAzBPMQsw
CQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJuZXQgU2VjdXJpdHkgUmVzZWFyY2gg
R3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBYMjAeFw0yMDA5MDQwMDAwMDBaFw00
MDA5MTcxNjAwMDBaME8xCzAJBgNVBAYTAlVTMSkwJwYDVQQKEyBJbnRlcm5ldCBT
ZWN1cml0eSBSZXNlYXJjaCBHcm91cDEVMBMGA1UEAxMMSVNSRyBSb290IFgyMHYw
EAYHKoZIzj0CAQYFK4EEACIDYgAEzZvVn4CDCuwJSvMWSj5cz3es3mcFDR0HttwW
+1qLFNvicWDEukWVEYmO6gbf9yoWHKS5xcUy4APgHoIYOIvXRdgKam7mAHf7AlF9
ItgKbppbd9/w+kHsOdx1ymgHDB/qo0IwQDAOBgNVHQ8BAf8EBAMCAQYwDwYDVR0T
AQH/BAUwAwEB/zAdBgNVHQ4EFgQUfEKWrt5LSDv6kviejM9ti6lyN5UwCgYIKoZI
zj0EAwMDaAAwZQIwe3lORlCEwkSHRhtFcP9Ymd70/aTSVaYgLXTWNLxBo1BfASdW
tL4ndQavEi51mI38AjEAi/V3bNTIZargCyzuFJ0nN6T5U6VR5CmD1/iQMVtCnwr1
/q4AaOeMSQ+2b1tbFfLn
-----END CERTIFICATE-----
"""

LOGIN_NONE, LOGIN_FIREFOX, LOGIN_FILE = "不使用", "Firefox 的登入狀態", "cookies.txt 檔案"

ERROR_HINTS = [
    (r"CERTIFICATE_VERIFY|SSL certificate", "SSL 憑證驗證失敗，請檢查防毒軟件或網絡設定"),
    (r"cookies database|decrypt", "讀不到 Firefox 登入狀態，請先用 Firefox 登入該網站"),
    (r"private|friends", "私人影片，需要有權限的帳戶登入"),
    (r"log ?in|login|cookies|not a bot|empty media response|rate.?limit",
     "網站要求登入，請設定「登入資料」後重試"),
    (r"unsupported url|no video|cannot parse", "找不到影片；請檢查連結，或按「更新 yt-dlp」"),
    (r"unavailable|removed|404", "影片不存在或在你的地區無法觀看"),
    (r"timed out|getaddrinfo|connection", "網絡連線失敗，請重試"),
    (r"403", "網站拒絕下載，請按「更新 yt-dlp」後重試"),
]


def parse_version(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or "")[:4])


def installed_version():
    result = subprocess.run(["yt-dlp", "--ignore-config", "--version"], capture_output=True,
                            text=True, timeout=60, creationflags=NO_WINDOW)
    return result.stdout.strip()


def ssl_context():
    context = ssl.create_default_context()
    context.load_verify_locations(cadata=ISRG_ROOT_X2)
    return context


def latest_version():
    """查詢最新版本；Mac 版由 Homebrew 更新，所以查 Homebrew 的版本。"""
    url = ("https://formulae.brew.sh/api/formula/yt-dlp.json" if IS_MAC else
           "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest")
    request = urllib.request.Request(url, headers={"User-Agent": "video-downloader"})
    with urllib.request.urlopen(request, timeout=15, context=ssl_context()) as response:
        data = json.load(response)
    return data["versions"]["stable"] if IS_MAC else data["tag_name"]


def firefox_state():
    """傳回 "ready"（有設定檔）、"unused"（已安裝但未開啟過）或 "missing"。"""
    home = Path.home()
    if IS_WINDOWS:
        roaming, local = Path(os.environ["APPDATA"]), Path(os.environ["LOCALAPPDATA"])
        profiles = [roaming / "Mozilla/Firefox/Profiles", *local.glob(
            "Packages/Mozilla.Firefox_*/LocalCache/Roaming/Mozilla/Firefox/Profiles")]
        programs = [Path(os.environ[v]) / "Mozilla Firefox/firefox.exe"
                    for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if v in os.environ]
        programs += local.glob("Packages/Mozilla.Firefox_*")
    elif IS_MAC:
        profiles = [home / "Library/Application Support/Firefox/Profiles"]
        programs = [Path("/Applications/Firefox.app"), home / "Applications/Firefox.app"]
    else:
        profiles = [home / ".mozilla/firefox"]
        programs = [Path(p) for p in [shutil.which("firefox")] if p]
    if any(True for folder in profiles for _ in folder.glob("*/cookies.sqlite")):
        return "ready"
    return "unused" if any(p.exists() for p in programs) else "missing"


def prepare_tools():
    """EXE 版：把內置元件放到可寫入的資料夾，令 yt-dlp 可以自行更新。"""
    if not FROZEN:
        return
    source = zipfile.ZipFile(Path(sys._MEIPASS) / "tools.zip")
    names = source.namelist()
    bundle = (Path(sys._MEIPASS) / "bundle.json").read_text("utf-8")
    marker = TOOLS_DIR / "bundle.json"
    if marker.exists() and marker.read_text("utf-8") == bundle and all(
            (TOOLS_DIR / name).exists() for name in names):
        return
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    keep = False  # 用戶已更新到較新的 yt-dlp 時，不要換回舊版
    if (TOOLS_DIR / "yt-dlp.exe").exists():
        try:
            keep = parse_version(installed_version()) > parse_version(json.loads(bundle)["yt-dlp"])
        except (OSError, subprocess.SubprocessError):
            pass
    for name in names:
        if not (keep and name == "yt-dlp.exe"):
            temporary = TOOLS_DIR / (name + ".new")
            with source.open(name) as packed, open(temporary, "wb") as output:
                shutil.copyfileobj(packed, output, 1 << 20)
            os.replace(temporary, TOOLS_DIR / name)
    marker.write_text(bundle, "utf-8")  # 最後才寫，中途中斷時下次會重做


def child_env():
    """讓 yt-dlp 信任 Windows 憑證庫中有效的憑證，再加上 ISRG_ROOT_X2；驗證仍然開啟。
    CURL_CA_BUNDLE 供它的 curl 連線使用（Instagram 會用到），SSL_CERT_FILE 供其他連線使用。"""
    env = os.environ.copy()
    if not IS_WINDOWS:
        return env
    try:
        context = ssl_context()
        certs = [der for der, info in zip(context.get_ca_certs(binary_form=True), context.get_ca_certs())
                 if ssl.cert_time_to_seconds(info["notAfter"]) > time.time()]
        if certs:
            # 每個程序各用一個檔案，避免同時寫入
            path = Path(tempfile.gettempdir()) / f"video-downloader-ca-{os.getpid()}.pem"
            if not path.exists():
                path.write_text("".join(map(ssl.DER_cert_to_PEM_cert, certs)), "ascii")
            env.setdefault("CURL_CA_BUNDLE", str(path))
            env.setdefault("SSL_CERT_FILE", str(path))
    except (OSError, ssl.SSLError):
        pass
    return env


def detect_site(url):
    """傳回網站名稱；不是有效的 http(s) 連結則傳回 None。"""
    try:
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    for name, domains in SITES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return "其他"


def extract_urls(text):
    """由任意文字抽出連結，去除重複並保持次序。"""
    urls = (u.rstrip(".,;，。；、)）") for u in re.findall(r"https?://[^\s<>\"']+", text))
    return [u for u in dict.fromkeys(urls) if detect_site(u)]


def build_command(url, folder, quality, playlist=False, login=LOGIN_NONE, cookie_file=""):
    # 檔名要分開：轉 MP3 後 yt-dlp 會刪除來源檔，同名的話會刪走已下載的 MP4
    suffix = " (音訊)" if "-x" in QUALITIES[quality] else "%(height& {}p|)s"
    cmd = [
        *BASE_COMMAND, "--no-update", "--encoding", "utf-8", "--color", "never",
        "--newline", "--progress", "--windows-filenames",
        "-P", folder, "-o", f"%(title).100B [%(id)s]{suffix}.%(ext)s",
        "--print", "before_dl:@@T|%(title)s",
        "--print", "after_move:@@F|%(filepath)s",
        "--progress-template",
        "download:@@P|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
        "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s",
        "--progress-template", "postprocess:@@M|",
        *QUALITIES[quality],
    ]
    if playlist:
        cmd.append("--yes-playlist")
    else:
        cmd.append("--no-playlist")
        # 純播放清單／頻道連結不受 --no-playlist 影響，所以只取第一條。
        # IG 多影片貼文也算「清單」，但應該整份下載，故只限 YouTube。
        if detect_site(url) == "YouTube":
            cmd += ["--playlist-items", "1"]
    if login == LOGIN_FIREFOX:
        cmd += ["--cookies-from-browser", "firefox"]
    elif login == LOGIN_FILE and cookie_file:
        cmd += ["--cookies", cookie_file]
    return cmd + ["--", url]


def _number(text):
    try:
        return float(text)
    except ValueError:
        return None


def parse_progress(line):
    """把 @@P 行轉為 (百分比或 None, 顯示文字)。"""
    done, total, estimate, speed, eta = (_number(x) for x in line.split("|")[1:6])
    total = total or estimate
    percent = min(100.0, done / total * 100) if done is not None and total else None
    bits = [f"{percent:.0f}%" if percent is not None else f"{(done or 0) / 1048576:.1f} MB"]
    if speed:
        bits.append(f"{speed / 1048576:.1f} MB/s")
    if eta is not None:
        bits.append(f"剩 {int(eta) // 60}:{int(eta) % 60:02d}")
    return percent, "  ".join(bits)


def run_update(env=None):
    """更新 yt-dlp，傳回 (是否成功, 說明)。"""
    # Mac 版由 Homebrew 安裝，yt-dlp 不能自行更新
    command = ["brew", "upgrade", "yt-dlp"] if IS_MAC else [*BASE_COMMAND, "-U"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace",
                                env=env, creationflags=NO_WINDOW)
    except OSError as exc:
        return False, str(exc)
    text = (result.stdout + result.stderr).strip()[-800:] or "完成"
    if result.returncode == 0:
        return True, text
    hint = next((h for p, h in ERROR_HINTS if "憑證" in h and re.search(p, text, re.I)), "請稍後再試")
    return False, f"更新失敗：{hint}。\n\n{text}"


def explain_error(raw):
    for pattern, hint in ERROR_HINTS:
        if re.search(pattern, raw, re.I):
            return hint
    return "下載失敗（雙擊查看詳情）"


class Job:
    def __init__(self, row, url, command):
        self.row, self.url, self.command = row, url, command
        self.process = None
        self.temp = None
        self.cancelled = False
        self.state = "queued"  # queued / running / done / failed / cancelled
        self.files, self.log = [], ""


def run_job(job, emit, env=None):
    """在背景執行緒執行；emit(kind, job, value) 必須可跨執行緒使用。"""
    errors, tail = [], deque(maxlen=30)
    try:
        # 取消時 yt-dlp 來不及清理自己的暫存檔，所以給它獨立資料夾，完結後整個刪除
        job.temp = tempfile.mkdtemp(prefix="video-downloader-")
        env = {**(env or os.environ), "TEMP": job.temp, "TMP": job.temp, "TMPDIR": job.temp}
        job.process = subprocess.Popen(
            job.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            env=env, creationflags=NO_WINDOW,
            start_new_session=not IS_WINDOWS)
        if job.cancelled:  # 剛好在啟動一刻按了取消
            kill_tree(job.process)
        for line in job.process.stdout:
            line = line.strip()
            if line.startswith("@@P|"):
                emit("progress", job, parse_progress(line))
            elif line.startswith("@@M|"):
                emit("status", job, "合併／轉檔中…")
            elif line.startswith("@@T|"):
                emit("title", job, line[4:])
            elif line.startswith("@@F|"):
                job.files.append(line[4:])
            elif line:
                tail.append(line)
                if line.startswith("ERROR"):
                    errors.append(line)
        code = job.process.wait()
    except OSError as exc:
        errors.append(str(exc))
        code = -1
    remove_temp(job)
    job.log = "\n".join(errors or tail)
    if job.cancelled:
        emit("end", job, "cancelled")
    elif code == 0 and job.files:
        emit("end", job, "done")
    else:
        emit("end", job, "failed")


def remove_temp(job):
    for _ in range(10):  # 程序剛結束時，檔案可能仍被鎖住片刻
        if not job.temp or not os.path.exists(job.temp):
            return
        shutil.rmtree(job.temp, ignore_errors=True)
        if os.path.exists(job.temp):
            time.sleep(0.2)


def kill_tree(process):
    if process and process.poll() is None:
        if IS_WINDOWS:  # 連同 yt-dlp 開啟的 ffmpeg 一併結束
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           capture_output=True, creationflags=NO_WINDOW)
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass


def open_path(path):
    if IS_WINDOWS:
        os.startfile(path)
    else:
        subprocess.Popen(["open" if IS_MAC else "xdg-open", path])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.child_env = child_env()
        self.title("影片下載器 – YouTube / Facebook / Instagram")
        self.geometry("900x620")
        self.minsize(760, 520)
        self.option_add("*Font", FONT)
        style = ttk.Style(self)
        style.configure(".", font=FONT)
        style.configure("Treeview", rowheight=28)

        self.events = queue.Queue()
        self.jobs = {}
        saved = self.load_settings()
        self.update_info = saved.get("update") if isinstance(saved.get("update"), dict) else {}
        self.last_check = 0
        self.ready = False
        self.folder = tk.StringVar(value=saved.get("folder") or str(Path.home() / "Downloads"))
        quality = saved.get("quality")
        self.quality = tk.StringVar(value=quality if quality in QUALITIES else next(iter(QUALITIES)))
        self.playlist = tk.BooleanVar(value=False)
        self.login = tk.StringVar(value=LOGIN_NONE)
        self.cookie_file = ""
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self.pump)
        self.notice.config(text="正在準備內置元件，首次開啟需時較長…" if FROZEN else "")
        threading.Thread(target=self.prepare, daemon=True).start()

    # ---------- 介面 ----------
    def build_ui(self):
        root = ttk.Frame(self, padding=14)
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(4, weight=1)

        ttk.Label(root, text="貼上影片連結（可一次貼多條，每行一條）").grid(sticky="w")
        self.url_box = tk.Text(root, height=4, wrap="none", relief="solid", borderwidth=1,
                               padx=6, pady=6)
        self.url_box.grid(row=1, sticky="ew", pady=(4, 10))
        self.url_box.focus_set()

        options = ttk.Frame(root)
        options.grid(row=2, sticky="ew")
        options.columnconfigure(1, weight=1)
        ttk.Label(options, text="儲存位置").grid(row=0, column=0, sticky="w")
        ttk.Entry(options, textvariable=self.folder).grid(row=0, column=1, columnspan=3,
                                                          sticky="ew", padx=8)
        ttk.Button(options, text="瀏覽…", command=self.pick_folder).grid(row=0, column=4)

        ttk.Label(options, text="格式").grid(row=1, column=0, sticky="w", pady=8)
        ttk.Combobox(options, textvariable=self.quality, values=list(QUALITIES),
                     state="readonly", width=20).grid(row=1, column=1, sticky="w", padx=8)
        ttk.Label(options, text="登入資料").grid(row=1, column=2)
        box = ttk.Combobox(options, textvariable=self.login, state="readonly", width=20,
                           values=[LOGIN_NONE, LOGIN_FIREFOX, LOGIN_FILE])
        box.grid(row=1, column=3, padx=8)
        box.bind("<<ComboboxSelected>>", self.pick_login)
        ttk.Checkbutton(options, text="下載整個播放清單",
                        variable=self.playlist).grid(row=1, column=4)

        actions = ttk.Frame(root)
        actions.grid(row=3, sticky="ew", pady=(4, 10))
        ttk.Button(actions, text="⬇ 開始下載", command=self.add_jobs).pack(side="left")
        ttk.Button(actions, text="貼上", command=self.paste).pack(side="left", padx=6)
        self.update_button = ttk.Button(actions, text="更新 yt-dlp", command=self.update_ytdlp)
        self.update_button.pack(side="right")
        self.notice = ttk.Label(actions, foreground="#b45309")
        self.notice.pack(side="right", padx=10)

        table = ttk.Frame(root)
        table.grid(row=4, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=("site", "title", "status"), show="headings")
        for name, text, width, stretch in (("site", "網站", 90, False), ("title", "影片", 430, True),
                                           ("status", "狀態", 300, False)):
            self.tree.heading(name, text=text, anchor="w")
            self.tree.column(name, width=width, stretch=stretch)
        self.tree.tag_configure("done", foreground="#15803d")
        self.tree.tag_configure("failed", foreground="#b91c1c")
        self.tree.tag_configure("cancelled", foreground="#6b7280")
        scroll = ttk.Scrollbar(table, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show_progress())
        self.tree.bind("<Double-1>", self.on_double_click)

        self.bar = ttk.Progressbar(root, maximum=100)
        self.bar.grid(row=5, sticky="ew", pady=8)
        bottom = ttk.Frame(root)
        bottom.grid(row=6, sticky="ew")
        ttk.Button(bottom, text="取消所選", command=self.cancel_selected).pack(side="left")
        ttk.Button(bottom, text="重試所選", command=self.retry_selected).pack(side="left", padx=6)
        ttk.Button(bottom, text="清除已結束", command=self.clear_finished).pack(side="left")
        ttk.Button(bottom, text="開啟資料夾", command=self.open_folder).pack(side="right")

    # ---------- 設定 ----------
    @staticmethod
    def load_settings():
        try:
            data = json.loads(SETTINGS_FILE.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_settings(self):
        try:
            SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps(
                {"folder": self.folder.get(), "quality": self.quality.get(),
                 "update": self.update_info},
                ensure_ascii=False, indent=2), "utf-8")
        except OSError:
            pass

    def prepare(self):
        """背景執行：準備元件，然後檢查更新。"""
        error = ""
        try:
            prepare_tools()
        except (OSError, ValueError) as exc:
            error = str(exc)
        self.emit("ready", None, error)
        if not error:
            self.check_update()

    def check_update(self, force=False):
        """背景執行：每日最多上網檢查一次；下載失敗時可提早再查。"""
        try:
            now = time.time()
            latest = self.update_info.get("latest")
            stale = not 0 <= now - self.update_info.get("time", 0) < CHECK_INTERVAL
            if stale or not latest or (force and now - self.last_check > 600):
                self.last_check = now
                latest = latest_version()
                self.update_info = {"time": now, "latest": latest}
            if parse_version(latest) > parse_version(installed_version()):
                self.emit("outdated", None, latest)
            else:
                self.emit("current", None, latest)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            pass  # 沒有網絡時不打擾用戶

    def check_tools(self):
        missing = [t for t in ("yt-dlp", "ffmpeg") if not shutil.which(t)]
        if missing:
            messagebox.showwarning("缺少工具", "找不到：" + "、".join(missing) +
                                   f"\n\n請先執行同一資料夾內的 {INSTALLER}，然後重新開啟程式。")

    def pick_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.folder.get())
        if chosen:
            self.folder.set(os.path.normpath(chosen))

    def pick_login(self, _event=None):
        if self.login.get() == LOGIN_FILE:
            self.cookie_file = filedialog.askopenfilename(
                title="選擇 cookies.txt", filetypes=[("cookies.txt", "*.txt"), ("所有檔案", "*.*")])
            if not self.cookie_file:
                self.login.set(LOGIN_NONE)
        elif self.login.get() == LOGIN_FIREFOX:
            state = firefox_state()
            if state == "missing" and messagebox.askyesno(
                    "找不到 Firefox", "這個選項要先安裝 Firefox，並用它登入影片網站。\n\n"
                    "開啟 Firefox 官方下載頁？"):
                webbrowser.open(FIREFOX_URL)
            elif state == "unused":
                messagebox.showinfo("Firefox 未有登入資料", "請先開啟 Firefox，在普通視窗登入影片網站，再回來下載。")

    def paste(self):
        try:
            self.url_box.insert("end", self.clipboard_get().strip() + "\n")
        except tk.TclError:
            pass

    # ---------- 下載工作 ----------
    def add_jobs(self):
        urls = extract_urls(self.url_box.get("1.0", "end"))
        if not urls:
            messagebox.showinfo("沒有連結", "請先貼上以 http:// 或 https:// 開頭的影片連結。")
            return
        folder = self.folder.get().strip()
        try:
            if not folder:
                raise OSError("未選擇資料夾")
            os.makedirs(folder, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("無法使用儲存位置", str(exc))
            return
        for url in urls:
            command = build_command(url, folder, self.quality.get(), self.playlist.get(),
                                    self.login.get(), self.cookie_file)
            row = self.tree.insert("", "end", values=(detect_site(url), url, "等候中"))
            self.jobs[row] = Job(row, url, command)
        self.url_box.delete("1.0", "end")
        self.save_settings()
        self.start_waiting()

    def start_waiting(self):
        if not self.ready:
            return
        running = sum(j.state == "running" for j in self.jobs.values())
        # 同一連結不同時下載，避免兩個程序寫入同一個暫存檔
        busy = {j.url for j in self.jobs.values() if j.state == "running"}
        for job in self.jobs.values():
            if running >= MAX_PARALLEL:
                break
            if job.state == "queued" and job.url not in busy:
                job.state = "running"
                busy.add(job.url)
                running += 1
                self.tree.set(job.row, "status", "讀取影片資料…")
                threading.Thread(target=run_job, args=(job, self.emit, self.child_env),
                                 daemon=True).start()

    def emit(self, kind, job, value):
        self.events.put((kind, job, value))

    def pump(self):
        """tkinter 只可由主執行緒更新，所以背景事件都在這裡處理。"""
        while True:
            try:
                kind, job, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "ready":
                self.ready = True
                self.notice.config(text="")
                if value:
                    messagebox.showerror("無法準備內置元件", value)
                self.check_tools()
                self.start_waiting()
            elif kind == "outdated":
                self.notice.config(text=f"yt-dlp 有新版本 {value}，請按 →")
            elif kind == "current":
                self.notice.config(text="")
            elif kind == "updated":
                self.update_button.config(state="normal")
                threading.Thread(target=self.check_update, daemon=True).start()
                ok, text = value
                (messagebox.showinfo if ok else messagebox.showerror)("更新 yt-dlp", text)
            elif kind == "title":
                self.tree.set(job.row, "title", value)
            elif kind == "status":
                self.tree.set(job.row, "status", value)
            elif kind == "progress":
                job.percent = value[0]
                self.tree.set(job.row, "status", value[1])
            elif kind == "end":
                job.state = value
                job.percent = 100 if value == "done" else 0
                text = {"done": "✔ 完成", "cancelled": "已取消"}.get(value) or \
                    "✘ " + explain_error(job.log)
                self.tree.set(job.row, "status", text)
                self.tree.item(job.row, tags=(value,))
                if value == "failed":  # 網站改版是常見原因，看看有沒有新版 yt-dlp
                    threading.Thread(target=self.check_update, args=(True,), daemon=True).start()
                self.start_waiting()
            self.show_progress()
        self.after(100, self.pump)

    def show_progress(self):
        selected = [self.jobs[r] for r in self.tree.selection()]
        running = [j for j in self.jobs.values() if j.state == "running"]
        job = (selected or running or [None])[0]
        self.bar["value"] = getattr(job, "percent", None) or 0

    def cancel_selected(self):
        for row in self.tree.selection():
            job = self.jobs[row]
            if job.state == "queued":
                job.state = "cancelled"
                self.tree.set(row, "status", "已取消")
                self.tree.item(row, tags=("cancelled",))
            elif job.state == "running":
                job.cancelled = True
                self.tree.set(row, "status", "取消中…")
                kill_tree(job.process)

    def retry_selected(self):
        for row in self.tree.selection():
            old = self.jobs[row]
            if old.state in ("failed", "cancelled"):
                # 套用現時的登入／格式設定，例如補回 cookies 後重試
                self.jobs[row] = Job(row, old.url, build_command(
                    old.url, self.folder.get(), self.quality.get(), self.playlist.get(),
                    self.login.get(), self.cookie_file))
                self.tree.set(row, "status", "等候中")
                self.tree.item(row, tags=())
        self.start_waiting()

    def clear_finished(self):
        for row, job in list(self.jobs.items()):
            if job.state in ("done", "failed", "cancelled"):
                self.tree.delete(row)
                del self.jobs[row]

    def on_double_click(self, event):
        job = self.jobs.get(self.tree.identify_row(event.y))
        if not job:
            return
        if job.state == "done" and os.path.exists(job.files[0]):
            open_path(job.files[0])
        elif job.state == "failed":
            messagebox.showerror("錯誤詳情", job.log[-1500:] or "沒有詳細資料")

    def open_folder(self):
        if os.path.isdir(self.folder.get()):
            open_path(self.folder.get())

    def update_ytdlp(self):
        if any(j.state == "running" for j in self.jobs.values()):
            messagebox.showinfo("更新 yt-dlp", "請等下載完成後再更新。")
            return
        self.update_button.config(state="disabled")

        threading.Thread(target=lambda: self.emit("updated", None, run_update(self.child_env)),
                         daemon=True).start()

    def on_close(self):
        running = [j for j in self.jobs.values() if j.state == "running"]
        if running and not messagebox.askyesno("離開", "仍有影片下載中，確定要離開？"):
            return
        for job in running:
            job.cancelled = True
            kill_tree(job.process)
            remove_temp(job)
        self.save_settings()
        (Path(tempfile.gettempdir()) / f"video-downloader-ca-{os.getpid()}.pem").unlink(missing_ok=True)
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
