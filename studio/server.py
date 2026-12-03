"""Local-only HTTP server behind the lecture studio window."""

import base64
import html
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import requests

STUDIO = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(STUDIO)
sys.path.insert(0, ROOT)

import eclass_refresh  # noqa: E402
from eclass_video_downloader import MANIFEST, load_videos, resolve_url, safe  # noqa: E402,F401

WEB = os.path.join(STUDIO, "web")
DOCS = os.path.join(ROOT, "eclass_documents")
STT_PYTHON = os.path.join(ROOT, "stt-venv", "bin", "python")
STATIC = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"),
          "/app.js": ("app.js", "text/javascript"),
          "/logo.svg": ("logo.svg", "image/svg+xml")}


def video_id(v):
    return f"{v.get('course_id', 0)}-{v['content_id']}"


def doc_dir(v):
    return os.path.join(DOCS, os.path.splitext(v["relpath"])[0])


class Cancelled(Exception):
    pass


class Studio:
    """State shared between the window and the one background job."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.proc = None
        self.login = "unknown"   # unknown | checking | in | out
        self.job = None          # {kind, id, stage, done, total, message, running, error}

    # ---------- library ----------
    def videos(self):
        try:
            return load_videos()
        except (OSError, ValueError):
            return []

    def find(self, vid):
        for v in self.videos():
            if video_id(v) == vid:
                return v
        raise KeyError("목록에 없는 강의입니다.")

    def state(self):
        items = [{"id": video_id(v), "term": v["term"], "course": v["course"], "module": v["module"] or "주차 없음",
                  "title": v["title"], "downloaded": os.path.exists(v["path"]),
                  "documented": os.path.exists(os.path.join(doc_dir(v), "doc.json"))} for v in self.videos()]
        updated = os.path.getmtime(MANIFEST) if os.path.exists(MANIFEST) else None
        with self.lock:
            job = dict(self.job) if self.job else None
        return {"login": self.login, "videos": items, "job": job, "listUpdated": updated}

    # ---------- jobs ----------
    def busy(self):
        return bool(self.job and self.job["running"])

    def start(self, kind, vid, fn):
        with self.lock:
            if self.busy():
                raise RuntimeError("다른 작업이 끝난 뒤에 시작할 수 있습니다.")
            self.cancel.clear()
            self.job = {"kind": kind, "id": vid, "stage": "start", "done": 0, "total": 0,
                        "message": "", "running": True, "error": None}
        threading.Thread(target=self._run, args=(fn,), daemon=True).start()

    def _run(self, fn):
        try:
            fn()
            self.update(running=False, stage="done")
        except Cancelled:
            self.update(running=False, stage="cancelled", message="중지했습니다.")
        except Exception as e:  # shown in the window; the app stays usable
            self.update(running=False, stage="error", error=str(e))

    def update(self, **kw):
        with self.lock:
            if self.job:
                self.job.update(kw)

    def stop(self):
        self.cancel.set()
        proc = self.proc
        if proc and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)

    # ---------- login ----------
    def check_login(self):
        if self.busy() or self.login == "checking":
            return
        self.login = "checking"

        def work():
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    ctx = eclass_refresh.open_context(p, headless=True)
                    ok = eclass_refresh.session_ok(ctx)
                    ctx.close()
                self.login = "in" if ok else "out"
            except Exception:
                self.login = "unknown"

        threading.Thread(target=work, daemon=True).start()

    def refresh(self):
        if self.login == "checking":
            raise RuntimeError("로그인 상태를 확인하는 중입니다. 잠시 뒤 다시 눌러 주세요.")

        def work():
            lines = []

            def log(text):
                lines.append(text)
                if text.startswith("로그인 확인") or text.startswith("로그인이 확인"):
                    self.login = "in"
                self.update(message=text)

            code = eclass_refresh.refresh(log=log, progress=lambda t: self.update(message=t))
            if code != 0:
                raise RuntimeError(lines[-1] if lines else "목록을 가져오지 못했습니다.")
            self.login = "in"

        self.start("login", None, work)

    # ---------- download and document ----------
    def download(self, v):
        path = v["path"]
        if os.path.exists(path):
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".part"
        session = requests.Session()
        session.headers["User-Agent"] = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
        try:
            self.update(stage="download", done=0, total=0)
            with session.get(resolve_url(session, v["content_id"]), stream=True, timeout=30) as r:
                r.raise_for_status()
                size, got = int(r.headers.get("content-length", 0)), 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        if self.cancel.is_set():
                            raise Cancelled
                        f.write(chunk)
                        got += len(chunk)
                        self.update(stage="download", done=got, total=size)
            os.replace(tmp, path)
        except requests.RequestException as e:
            raise RuntimeError(f"영상을 받지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요. ({e})") from e
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def document(self, v, hotwords):
        if not os.path.exists(STT_PYTHON):
            raise RuntimeError(f"전사 환경이 없습니다: {STT_PYTHON}")
        out = doc_dir(v)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        last = ""
        self.proc = subprocess.Popen(
            [STT_PYTHON, os.path.join(STUDIO, "pipeline.py"), v["path"], out, "--hotwords", hotwords],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            error = None
            for line in self.proc.stdout:
                try:
                    ev = json.loads(line)
                    stage = ev["stage"]
                except (ValueError, KeyError, TypeError):
                    last = line.strip() or last
                    continue
                if stage == "error":
                    error = ev["message"]
                elif stage != "done":
                    self.update(stage=stage, done=ev.get("done", 0), total=ev.get("total", 0))
            code = self.proc.wait()
            if self.cancel.is_set():
                raise Cancelled
            if error or code != 0:
                raise RuntimeError(error or f"문서를 만들지 못했습니다. ({last[:160]})")
        finally:
            self.proc = None
            shutil.rmtree(out + ".part", ignore_errors=True)

    def start_download(self, vid):
        v = self.find(vid)
        self.start("download", vid, lambda: self.download(v))

    def start_document(self, vid, hotwords):
        v = self.find(vid)

        def work():
            self.download(v)
            if self.cancel.is_set():
                raise Cancelled
            self.document(v, hotwords)

        self.start("document", vid, work)

    def load_doc(self, vid):
        v = self.find(vid)
        with open(os.path.join(doc_dir(v), "doc.json"), encoding="utf-8") as f:
            doc = json.load(f)
        return v, doc

    def export(self, vid):
        v, doc = self.load_doc(vid)
        path = os.path.join(doc_dir(v), os.path.splitext(v["filename"])[0] + ".html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(render_html(v, doc, doc_dir(v)))
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", path], check=False)
        return path


def clock(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def render_html(v, doc, folder):
    """A single self-contained file that reads like the in-app document."""
    with open(os.path.join(WEB, "app.css"), encoding="utf-8") as f:
        css = f.read()
    e = html.escape
    blocks = []
    for i, s in enumerate(doc["sections"]):
        with open(os.path.join(folder, s["image"]), "rb") as f:
            data = base64.b64encode(f.read()).decode()
        paras = "".join(f'<p><time>{clock(p["t"])}</time>{e(p["text"])}</p>' for p in s["paragraphs"]) \
            or '<p class="quiet">이 구간에는 옮길 말이 없습니다.</p>'
        blocks.append(
            f'<section class="slide tone-{i % 5}"><div class="rail"><span class="when">{clock(s["start"])}</span></div>'
            f'<div class="card"><figure><img width="1280" height="720" alt="{clock(s["start"])} 슬라이드" '
            f'src="data:image/jpeg;base64,{data}"><figcaption>{clock(s["start"])}부터 {clock(s["end"])}까지</figcaption>'
            f'</figure><div class="speech">{paras}</div></div></section>')
    title = f'{v["course"]} {v["module"]}'
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)}</title><style>{css}</style></head><body class="export"><article class="doc">'
            f'<header><h1>{e(title)}</h1><p class="quiet">{e(v["title"])} · 음성 인식 결과라 틀린 단어가 있을 수 있습니다. '
            f'개인 학습용입니다.</p></header>{"".join(blocks)}</article></body></html>')


def serve(studio, port=0):
    """Start the server on a local port (0 = any free one). Returns (server, url)."""
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype != "image/jpeg" else ""))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, query):
            host = self.headers.get("Host", "")
            if host != f"127.0.0.1:{self.server.server_port}":
                return False
            given = self.headers.get("X-Token") or query.get("t", [""])[0]
            return secrets.compare_digest(given, token)

        def send_video(self, path):
            """Serve an mp4 with byte ranges, which the player needs in order to seek."""
            size = os.path.getsize(path)
            start, end, code = 0, size - 1, 200
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if m and any(m.groups()):
                first, last = m.groups()
                if first:
                    start, end = int(first), min(int(last), size - 1) if last else size - 1
                else:
                    start = max(0, size - int(last))
                code = 206
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            self.send_response(code)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            try:
                with open(path, "rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = f.read(min(left, 1 << 18))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the player drops a request whenever the user seeks

        def do_GET(self):
            url = urlparse(self.path)
            query = parse_qs(url.query)
            if url.path in STATIC:
                name, ctype = STATIC[url.path]
                with open(os.path.join(WEB, name), "rb") as f:
                    return self.reply(200, f.read(), ctype)
            if not self.allowed(query):
                return self.reply(403, {"error": "forbidden"})
            try:
                if url.path == "/api/state":
                    return self.reply(200, studio.state())
                if url.path == "/api/doc":
                    return self.reply(200, studio.load_doc(query["id"][0])[1])
                if url.path == "/api/video":
                    return self.send_video(studio.find(query["id"][0])["path"])
                if url.path == "/api/frame":
                    v, doc = studio.load_doc(query["id"][0])
                    image = doc["sections"][int(query["n"][0])]["image"]
                    with open(os.path.join(doc_dir(v), image), "rb") as f:
                        return self.reply(200, f.read(), "image/jpeg")
            except (KeyError, IndexError, OSError, ValueError) as e:
                return self.reply(404, {"error": str(e)})
            return self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed({}):
                return self.reply(403, {"error": "forbidden"})
            try:
                n = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(n) or b"{}")
                if self.path == "/api/login":
                    studio.refresh()
                elif self.path == "/api/download":
                    studio.start_download(data["id"])
                elif self.path == "/api/document":
                    studio.start_document(data["id"], str(data.get("hotwords", ""))[:500])
                elif self.path == "/api/cancel":
                    studio.stop()
                elif self.path == "/api/export":
                    return self.reply(200, {"path": studio.export(data["id"])})
                else:
                    return self.reply(404, {"error": "not found"})
                return self.reply(200, {"ok": True})
            except Exception as e:
                return self.reply(400, {"error": str(e).strip("'")})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/?t={token}"


def shutdown(studio, server):
    studio.stop()
    deadline = time.time() + 5
    while studio.busy() and time.time() < deadline:
        time.sleep(0.1)
    server.shutdown()
