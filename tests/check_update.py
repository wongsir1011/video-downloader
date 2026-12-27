"""用 GitHub 的真憑證檢查更新連線；先不用修正，再用修正，方便比較。"""
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import downloader as d

for info in d.ssl.create_default_context().get_ca_certs():
    if "ISRG Root X2" in str(info["subject"]):
        print("store has ISRG Root X2 until", info["notAfter"])
outputs = {}
for name, env in (("before", None), ("after", d.child_env())):
    result = subprocess.run([*d.BASE_COMMAND, "--update-to", "stable@2026.12.12"], env=env,
                            capture_output=True, text=True, errors="replace")
    text = outputs[name] = result.stdout + result.stderr
    print(name, "expired" if "certificate has expired" in text else "connected", "|", text.strip().splitlines()[-1])
if "--expect-expired" in sys.argv:
    assert "certificate has expired" in outputs["before"], "未能重現過期憑證的問題"
assert "CERTIFICATE_VERIFY_FAILED" not in text, text
print("latest", d.latest_version())
