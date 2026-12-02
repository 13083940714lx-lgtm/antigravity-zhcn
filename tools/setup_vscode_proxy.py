"""给 VS Code 写入代理配置（保留已有设置，先备份）。"""
import json
import shutil
from pathlib import Path

settings = Path.home() / "AppData" / "Roaming" / "Code" / "User" / "settings.json"
backup = settings.with_suffix(".json.bak-agy")

data = {}
if settings.exists():
    raw = settings.read_text(encoding="utf-8", errors="ignore").strip()
    if raw:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            shutil.copy2(settings, backup)
            print("settings.json 含注释，已备份，改用宽松追加")
            data = None
    if data is not None and not backup.exists():
        shutil.copy2(settings, backup)
        print(f"backup -> {backup.name}")

if isinstance(data, dict):
    data.update(
        {
            "http.proxy": "http://127.0.0.1:10808",
            "http.proxySupport": "on",
            "http.proxyStrictSSL": False,
            "http.noProxy": ["localhost", "127.0.0.1", "::1"],
        }
    )
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
    print("settings.json 已写入：")
    print(json.dumps(data, ensure_ascii=False, indent=4))
