#!/usr/bin/env python3
"""
eclass3.cau.ac.kr video downloader.

The video list (videos.json) is exported from the logged-in browser; the CDN
serves the mp4 files without authentication, so no cookies are needed here.

Usage:
    python eclass_video_downloader.py            # download everything
    python eclass_video_downloader.py --check    # only HEAD-check every URL
"""

import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import requests

CDN_BASE = "https://cau-cms-object.cdn.gov-ntruss.com"


def app_dir():
    """Folder that holds the user's data (video list, downloads, browser profile).

    Next to the .exe for a packaged build, otherwise next to this script."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


HERE = app_dir()
OUTPUT_DIR = os.path.join(HERE, "eclass_downloads")
MANIFEST = os.path.join(HERE, "videos.json")

_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe(text, limit=60):
    """Make text usable as a file/folder name on macOS and Windows."""
    s = re.sub(r"[^\w\s\-.()]", "", text, flags=re.UNICODE).strip()[:limit].strip(" .")
    if s.upper() in _WIN_RESERVED:
        s = "_" + s
    return s or "untitled"


def open_folder(path):
    """Show a folder in Finder / Explorer / the default file manager."""
    os.makedirs(path, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 - opens the folder in Explorer
    elif sys.platform == "darwin":
        subprocess.run(["open", path], check=False)
    else:
        subprocess.run(["xdg-open", path], check=False)


def video_url(content_id):
    """Guessed URL; only a fallback (older content lives under other paths)."""
    return f"{CDN_BASE}/contents_new/cau1000001/{content_id}/contents/media_files/screen.mp4"


CONTENT_API = "https://ocs.cau.ac.kr/viewer/ssplayer/uniplayer_support/content.php?content_id={}"


def resolve_url(session, content_id):
    """Ask the player's content.php (no login needed) where the mp4 really is."""
    try:
        r = session.get(CONTENT_API.format(content_id), timeout=20)
        r.raise_for_status()
        root = ET.fromstring(r.content)

        # Old-style content: the player xml names the file directly.
        uri = root.findtext(".//main_media/desktop/html5/media_uri")
        if uri:
            return uri.strip()

        # New-style content: <media_uri>.../[MEDIA_FILE]</media_uri> + file name.
        template = None
        for m in root.findall(".//service_root/media[@type='default']/media_uri"):
            if m.get("method") == "progressive" and m.get("target") == "all":
                template = (m.text or "").strip()
                break
        name = root.findtext(".//story_list/story/main_media_list/main_media")
        if template and name:
            return template.replace("[MEDIA_FILE]", name.strip())
    except (requests.RequestException, ET.ParseError):
        pass
    return video_url(content_id)


VIDEO_TYPES = {"mp4", "movie", "everlec"}  # everything else ("file") is an attachment


def term_sort_key(term):
    """Newest term first ("2026년 2학기" before "2026년 1학기"); non-semester groups last."""
    m = re.match(r"(\d{4})년\s*(\d)학기", term)
    return (0, -int(m.group(1)), -int(m.group(2)), "") if m else (1, 0, 0, term)


def load_videos():
    """Read videos.json (video types only) and work out where each video is saved.

    Layout:  eclass_downloads/<term>/<course>/<week>/<course>_<week>[_n].mp4
    "_n" is added only when a course/week has several videos (e-class order).
    Each video gets: filename, relpath, path.
    """
    with open(MANIFEST, encoding="utf-8") as f:
        videos = [v for v in json.load(f) if v.get("type") in VIDEO_TYPES]

    for v in videos:
        v.setdefault("term", "기타")
        v.setdefault("module", "")
        v["module_pos"] = v.get("module_pos") or 0
        v["item_pos"] = v.get("item_pos") or 0

    groups = {}
    for v in videos:
        groups.setdefault((v["term"], v["course"], v["module"]), []).append(v)
    for (term, course, module), group in groups.items():
        group.sort(key=lambda v: (v["item_pos"], v["title"]))
        base = f"{safe(course, 40)}_{safe(module, 40)}"
        for n, v in enumerate(group, 1):
            suffix = f"_{n}.mp4" if len(group) > 1 else ".mp4"
            folder = os.path.join(safe(term, 30), safe(course, 40), safe(module, 40))
            # Windows limits full paths to ~260 characters: shorten the file name if needed.
            room = 245 - len(OUTPUT_DIR) - len(folder) - len(suffix) - 2
            stem = base if len(base) <= room or room < 20 else base[:room].rstrip(" .")
            v["filename"] = stem + suffix
            v["relpath"] = os.path.join(folder, v["filename"])
            v["path"] = os.path.join(OUTPUT_DIR, v["relpath"])

    videos.sort(key=lambda v: (term_sort_key(v["term"]), v["course"], v["module_pos"], v["module"], v["item_pos"], v["title"]))
    return videos


def main():
    check_only = "--check" in sys.argv
    videos = load_videos()
    print(f"{len(videos)} videos in manifest")

    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
    ok = fail = skipped = 0

    for i, v in enumerate(videos, 1):
        cid = v["content_id"]
        url = resolve_url(session, cid)
        path = v["path"]
        folder = os.path.dirname(path)
        label = f"[{i}/{len(videos)}] {v['relpath']}  <- {v['title']}"

        if check_only:
            try:
                r = session.head(url, timeout=20, allow_redirects=True)
                size = int(r.headers.get("content-length", 0)) / 1024 / 1024
                print(f"{label}: HTTP {r.status_code} {size:.1f}MB")
                ok += r.status_code == 200
                fail += r.status_code != 200
            except requests.RequestException as e:
                print(f"{label}: ERROR {e}")
                fail += 1
            continue

        if os.path.exists(path):
            print(f"{label}: already downloaded")
            skipped += 1
            continue

        os.makedirs(folder, exist_ok=True)
        tmp = path + ".part"
        print(label)
        try:
            with session.get(url, stream=True, timeout=30) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length", 0))
                done = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            print(f"\r    {done / total * 100:5.1f}% ({done / 1048576:.0f}/{total / 1048576:.0f}MB)", end="", flush=True)
            os.replace(tmp, path)
            print(f"\n    saved: {path}")
            ok += 1
        except (requests.RequestException, OSError) as e:
            print(f"\n    FAILED: {e}")
            if os.path.exists(tmp):
                os.remove(tmp)
            fail += 1
        time.sleep(0.5)

    print(f"\nDone. ok={ok} failed={fail} skipped={skipped}")


if __name__ == "__main__":
    main()
