"""Register the lecture server (mcp_server.py) with the Claude desktop app.

Only our own entry in the app's config file is added or removed. Everything else
in that file is kept as it was, and the previous file is copied to *.bak first.
"""

import json
import os
import shutil
import sys

NAME = "lecture-notes"
if sys.platform == "win32":
    CONFIG = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~/AppData/Roaming")), "Claude",
                          "claude_desktop_config.json")
else:
    CONFIG = os.path.expanduser("~/Library/Application Support/Claude/claude_desktop_config.json")
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp_server.py")


def entry():
    return {"command": sys.executable, "args": [SERVER]}


def read():
    """The whole config, {} if there is none yet. Raises rather than guessing at a damaged file."""
    try:
        with open(CONFIG, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(text) if text.strip() else {}
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            raise ValueError
    except ValueError:
        raise RuntimeError(f"Claude 설정 파일의 형식이 잘못되어 건드리지 않았습니다: {CONFIG}") from None
    return data


def status():
    if not os.path.isdir(os.path.dirname(CONFIG)):
        return {"status": "no-app"}
    try:
        found = read().get("mcpServers", {}).get(NAME)
    except (RuntimeError, OSError):
        return {"status": "broken", "path": CONFIG}
    if found is None:
        return {"status": "off"}
    return {"status": "on" if found == entry() else "stale"}


def write(data):
    mode = 0o600
    if os.path.exists(CONFIG):
        mode = os.stat(CONFIG).st_mode & 0o777
        shutil.copy2(CONFIG, CONFIG + ".bak")
    tmp = CONFIG + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, mode)
    os.replace(tmp, CONFIG)


def connect():
    if not os.path.isdir(os.path.dirname(CONFIG)):
        raise RuntimeError("Claude 데스크톱 앱을 찾지 못했습니다. 설치하고 한 번 연 뒤 다시 눌러 주세요.")
    data = read()
    data.setdefault("mcpServers", {})[NAME] = entry()
    write(data)
    return status()


def disconnect():
    data = read()
    if data.get("mcpServers", {}).pop(NAME, None) is not None:
        write(data)
    return status()
