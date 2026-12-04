"""Version number, version history and the GitHub release check."""

import os
import re

import requests

VERSION = "0.3.0"
REPO = "Hong-Iron/cau-eclass-downloader"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
AUTHOR = "hong-iron"
AUTHOR_PAGE = "https://github.com/Hong-Iron"
REPO_PAGE = f"https://github.com/{REPO}"
CHANGELOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CHANGELOG.md")


def parse(tag):
    """"v1.2.3" -> (1, 2, 3). None for anything else."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag).strip())
    return tuple(int(x) for x in m.groups()) if m else None


def history():
    """CHANGELOG.md as [{version, date, items}], newest first as written."""
    out = []
    try:
        with open(CHANGELOG, encoding="utf-8") as f:
            for line in f:
                head = re.match(r"## (\S+)(?: \((.+)\))?", line)
                if head:
                    out.append({"version": head[1], "date": head[2] or "", "items": []})
                elif line.startswith("- ") and out:
                    out[-1]["items"].append(line[2:].strip())
    except OSError:
        pass
    return out


def check():
    """Ask GitHub for the latest release. Sends nothing about the user.

    Returns {status: "available" | "latest" | "error", latest, url, message}.
    """
    try:
        r = requests.get(LATEST_API, timeout=8,
                         headers={"Accept": "application/vnd.github+json", "User-Agent": "lecture-studio"})
        r.raise_for_status()
        tag = r.json()["tag_name"]
        latest = parse(tag)
        if latest is None:
            raise ValueError(f"버전 번호를 읽을 수 없습니다: {str(tag)[:30]}")
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        return {"status": "error", "latest": None, "url": RELEASES_PAGE, "message": str(e)[:200]}
    return {"status": "available" if latest > parse(VERSION) else "latest",
            "latest": ".".join(map(str, latest)), "url": f"{RELEASES_PAGE}/tag/{tag.strip()}", "message": ""}
