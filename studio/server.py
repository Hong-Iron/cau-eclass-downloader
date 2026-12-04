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
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import requests

STUDIO = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(STUDIO)
sys.path.insert(0, ROOT)

import ask  # noqa: E402
import claude_app  # noqa: E402
import eclass_refresh  # noqa: E402
import updates  # noqa: E402
from eclass_video_downloader import MANIFEST, load_videos, resolve_url, safe  # noqa: E402,F401

WEB = os.path.join(STUDIO, "web")
DOCS = os.path.join(ROOT, "eclass_documents")
STT_PYTHON = (os.path.join(ROOT, "stt-venv", "Scripts", "python.exe") if os.name == "nt"
              else os.path.join(ROOT, "stt-venv", "bin", "python"))
SETTINGS = os.path.join(ROOT, "studio_settings.json")
CHATS = os.path.join(ROOT, "ask_history.json")   # past questions to Claude; personal, never committed
LAYOUTS = {"doc": ("column", "auto", "row", "slides", "text"),    # first value is the default
           "list": ("left", "right", "hidden"),
           "video": ("float", "side", "top"),
           "theme": ("paper", "lilac", "forest", "night"),
           "model": ask.MODELS}   # the model "Claude에게 묻기" uses
SIZES = {"side": (220, 460), "video": (300, 900), "player": (280, 1100), "chat": (300, 700),
         "split": (0.3, 0.7)}  # allowed ranges
STATIC = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"),
          "/app.js": ("app.js", "text/javascript"),
          "/logo.svg": ("logo.svg", "image/svg+xml")}  # print.css is read by render_print


def video_id(v):
    return f"{v.get('course_id', 0)}-{v['content_id']}"


def doc_dir(v):
    return os.path.join(DOCS, os.path.splitext(v["relpath"])[0])


def clean_layout(data):
    data = data if isinstance(data, dict) else {}
    return {key: data.get(key) if data.get(key) in values else values[0] for key, values in LAYOUTS.items()}


settings_lock = threading.Lock()


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_setting(key, value):
    with settings_lock:
        data = {**load_settings(), key: value}
        with open(SETTINGS + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(SETTINGS + ".tmp", SETTINGS)
    return value


def load_layout():
    return clean_layout(load_settings().get("layout"))


def save_layout(data):
    return save_setting("layout", clean_layout(data))


def clean_sizes(data):
    """Pane sizes the user dragged to, kept inside sensible limits. Missing ones use the CSS default."""
    data = data if isinstance(data, dict) else {}
    out = {}
    for key, (low, high) in SIZES.items():
        try:
            out[key] = min(high, max(low, float(data[key])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def clean_position(data):
    """Where the floating video sits, as a share of the free space (0..1). None = bottom right."""
    try:
        return {key: min(1.0, max(0.0, float(data[key]))) for key in ("x", "y")}
    except (KeyError, TypeError, ValueError):
        return None


class Cancelled(Exception):
    pass


def squash(text):
    """Lower case without spaces: speech recognition splits Korean words at random."""
    return re.sub(r"\s+", "", str(text)).lower()


def notify(message):
    """A macOS notification, for jobs that finish while the window is in the background."""
    if sys.platform != "darwin":
        return
    script = ['-e', 'on run argv', '-e', 'display notification (item 1 of argv) with title "강의 노트"', '-e', 'end run']
    try:
        subprocess.Popen(["osascript", *script, message], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


class Studio:
    """State shared between the window and the one background job."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.proc = None
        self.login = "unknown"   # unknown | checking | in | out
        self.job = None          # {kind, id, stage, done, total, message, running, error}
        self.queue = []          # [{kind, id, hotwords}] waiting for the current job
        self.ended = []          # [{seq, kind, id, stage, error}] so the window hears of every finished job
        self.seq = 0
        self.awake = None        # caffeinate, while jobs run
        self.update_info = {"status": "unknown", "latest": None, "url": updates.RELEASES_PAGE, "message": ""}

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
            queue = [q["id"] for q in self.queue]
            ended = list(self.ended)
        return {"login": self.login, "videos": items, "job": job, "queue": queue, "ended": ended,
                "listUpdated": updated,
                "version": updates.VERSION, "update": self.update_info, "layout": load_layout(),
                "player": clean_position(load_settings().get("player")),
                "sizes": clean_sizes(load_settings().get("sizes"))}

    # ---------- updates ----------
    def check_update(self):
        if self.update_info["status"] == "checking":
            return
        self.update_info = {**self.update_info, "status": "checking"}

        def work():
            self.update_info = updates.check()

        threading.Thread(target=work, daemon=True).start()

    # ---------- jobs ----------
    def busy(self):
        return bool(self.job and self.job["running"])

    def start(self, kind, vid, fn):
        with self.lock:
            if self.busy():
                raise RuntimeError("다른 작업이 끝난 뒤에 시작할 수 있습니다.")
            self._begin(kind, vid, fn)

    def _begin(self, kind, vid, fn):
        """Start a job. Call with self.lock held and nothing running."""
        self.cancel.clear()
        self.job = {"kind": kind, "id": vid, "stage": "start", "done": 0, "total": 0,
                    "message": "", "running": True, "error": None}
        self.keep_awake(True)
        threading.Thread(target=self._run, args=(fn,), daemon=True).start()

    def _run(self, fn):
        try:
            fn()
            self.update(running=False, stage="done")
        except Cancelled:
            self.update(running=False, stage="cancelled", message="중지했습니다.")
        except Exception as e:  # shown in the window; the app stays usable
            self.update(running=False, stage="error", error=str(e))
        with self.lock:
            job = self.job
            self.seq += 1
            self.ended = (self.ended + [{"seq": self.seq, "kind": job["kind"], "id": job["id"],
                                         "stage": job["stage"], "error": job["error"]}])[-20:]
            if job["stage"] == "cancelled":
                self.queue.clear()
            self._next()
        if job["kind"] == "document" and job["stage"] in ("done", "error"):
            self._tell(job)

    def _tell(self, job):
        try:
            v = self.find(job["id"])
            what = f"{v['module']} {v['title']}"
        except KeyError:
            what = "강의"
        left = f" 남은 강의 {len(self.queue)}개." if self.queue else ""
        notify(f"{what} 문서를 만들었습니다.{left}" if job["stage"] == "done"
               else f"{what} 문서를 만들지 못했습니다.{left}")

    def _next(self):
        """Start the next queued job. Call with self.lock held."""
        while self.queue and not self.busy():
            item = self.queue.pop(0)
            try:
                v = self.find(item["id"])
            except KeyError:
                continue
            if item["kind"] == "download":
                self._begin("download", item["id"], lambda: self.download(v))
            else:
                self._begin("document", item["id"], self._document_work(v, item["hotwords"]))
        if not self.busy():
            self.keep_awake(False)

    def enqueue(self, kind, vid, hotwords=""):
        """Run now when idle, otherwise wait in line. Returns "started" or "queued"."""
        self.find(vid)
        with self.lock:
            if self.busy() and self.job["kind"] == "login":
                raise RuntimeError("강의 목록을 받는 중입니다. 끝난 뒤에 다시 눌러 주세요.")
            if (self.busy() and self.job["id"] == vid) or any(q["id"] == vid for q in self.queue):
                return "queued"
            self.queue.append({"kind": kind, "id": vid, "hotwords": hotwords})
            if self.busy():
                return "queued"
            self._next()
            return "started"

    def dequeue(self, vid):
        with self.lock:
            self.queue = [q for q in self.queue if q["id"] != vid]

    def keep_awake(self, on):
        """Stop the computer from sleeping mid-job (the screen may still turn off)."""
        if sys.platform == "win32":
            return self._keep_awake_windows(on)
        if sys.platform != "darwin":
            return
        if on and (self.awake is None or self.awake.poll() is not None):
            try:
                self.awake = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
            except OSError:
                self.awake = None
        elif not on and self.awake is not None:
            self.awake.terminate()
            self.awake = None

    def _keep_awake_windows(self, on):
        """SetThreadExecutionState holds only while its thread lives, so one thread holds it per job."""
        if on and self.awake is None:
            release = threading.Event()

            def hold():
                import ctypes
                ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
                release.wait()
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)

            threading.Thread(target=hold, daemon=True).start()
            self.awake = release
        elif not on and self.awake is not None:
            self.awake.set()
            self.awake = None

    def update(self, **kw):
        with self.lock:
            if self.job:
                self.job.update(kw)

    def stop(self):
        """Stop the running job; the queue is dropped with it."""
        with self.lock:
            self.queue.clear()
        self.cancel.set()
        proc = self.proc
        if proc and proc.poll() is None:
            if os.name == "nt":
                proc.terminate()
            else:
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
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            start_new_session=os.name != "nt", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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

    def _document_work(self, v, hotwords):
        def work():
            self.download(v)
            if self.cancel.is_set():
                raise Cancelled
            self.document(v, hotwords)
        return work

    def start_download(self, vid):
        return self.enqueue("download", vid)

    def start_document(self, vid, hotwords):
        return self.enqueue("document", vid, hotwords)

    def add_slide_text(self):
        """Read the slide text of documents made before 0.3.0, in the background."""
        if not os.path.exists(STT_PYTHON) or not os.path.isdir(DOCS):
            return

        def work():
            low = ([] if os.name == "nt" else ["nice"])
            flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run([*low, STT_PYTHON, os.path.join(STUDIO, "pipeline.py"), "--add-slide-text", DOCS],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, creationflags=flags)

        threading.Thread(target=work, daemon=True).start()

    def documents(self):
        """(video, doc) for every lecture that has a document."""
        for v in self.videos():
            if os.path.exists(os.path.join(doc_dir(v), "doc.json")):
                try:
                    yield self.load_doc(video_id(v))
                except (KeyError, OSError, ValueError):
                    continue

    def search(self, query, course=""):
        """Every place a lecture said, or a slide showed, the query. Spaces are ignored."""
        needle = squash(query)
        if not needle:
            raise ValueError("찾을 말을 넣어 주세요.")
        hits = []
        for v, doc in self.documents():
            if squash(course) not in squash(v["course"]):
                continue
            where = {"id": video_id(v), "course": v["course"], "module": v["module"] or "주차 없음",
                     "title": v["title"], "term": v["term"]}
            for i, s in enumerate(doc["sections"]):
                shown = [line for line in s.get("slide_text", []) if needle in squash(line)]
                if shown:
                    hits.append({**where, "kind": "slide", "slide": i + 1, "t": s["start"], "text": " · ".join(shown)})
                hits += [{**where, "kind": "speech", "slide": i + 1, "paragraph": j, "t": p["t"], "text": p["text"]}
                         for j, p in enumerate(s["paragraphs"]) if needle in squash(p["text"])]
        return hits

    def load_doc(self, vid):
        v = self.find(vid)
        with open(os.path.join(doc_dir(v), "doc.json"), encoding="utf-8") as f:
            doc = json.load(f)
        return v, doc

    def edit(self, vid, section, paragraph, text):
        """Replace one transcribed paragraph with the user's correction. The first wording is kept as "asr"."""
        text = re.sub(r"\s+", " ", str(text)).strip()
        if not text:
            raise ValueError("빈 문단으로는 바꿀 수 없습니다.")
        with self.lock:
            if self.busy() and self.job["id"] == vid and self.job["kind"] == "document":
                raise RuntimeError("이 강의의 문서를 새로 만드는 중이라 고칠 수 없습니다.")
            v, doc = self.load_doc(vid)
            para = doc["sections"][int(section)]["paragraphs"][int(paragraph)]
            if text != para["text"]:
                para.setdefault("asr", para["text"])
                para["text"] = text
                para["edited"] = text != para["asr"]
                if not para["edited"]:
                    del para["asr"]
                path = os.path.join(doc_dir(v), "doc.json")
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False, indent=1)
                os.replace(path + ".tmp", path)
        return para

    def export_pdf(self, vid):
        """A print-ready PDF: each slide on a new page with its transcript under it."""
        v, doc = self.load_doc(vid)
        path = os.path.join(doc_dir(v), os.path.splitext(v["filename"])[0] + ".pdf")
        page_html = render_print(v, doc, doc_dir(v))
        from playwright.sync_api import sync_playwright
        footer = ('<div style="width:100%;font-size:8px;color:#8a877f;padding:0 14mm;display:flex;'
                  "font-family:'Apple SD Gothic Neo','Malgun Gothic',-apple-system,sans-serif;"
                  'justify-content:space-between">'
                  f'<span>{html.escape(v["course"])} · {html.escape(v["module"] or "")}</span>'
                  '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')
        last = None
        with sync_playwright() as p:
            for channel in ("chrome", "msedge", None):
                try:
                    browser = p.chromium.launch(channel=channel, headless=True) if channel else p.chromium.launch()
                    break
                except Exception as e:  # that browser is not installed
                    last = e
            else:
                raise RuntimeError(f"PDF를 만들려면 Chrome이 필요합니다. ({str(last).splitlines()[0][:100]})")
            try:
                page = browser.new_page()
                page.set_content(page_html, wait_until="load")
                page.pdf(path=path + ".part", format="A4", print_background=True, display_header_footer=True,
                         header_template="<span></span>", footer_template=footer,
                         margin={"top": "14mm", "bottom": "16mm", "left": "14mm", "right": "14mm"})
            finally:
                browser.close()
        os.replace(path + ".part", path)
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", path], check=False)
        elif os.name == "nt":
            subprocess.run(["explorer", "/select,", path], check=False)
        return path


def clock(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def render_print(v, doc, folder):
    """The PDF page: a cover line, then one slide per page with its words."""
    with open(os.path.join(WEB, "print.css"), encoding="utf-8") as f:
        css = f.read()
    e = html.escape
    blocks = []
    for i, s in enumerate(doc["sections"]):
        with open(os.path.join(folder, s["image"]), "rb") as f:
            data = base64.b64encode(f.read()).decode()
        paras = "".join(f'<p><time>{clock(p["t"])}</time><span>{e(p["text"])}</span></p>' for p in s["paragraphs"]) \
            or '<p class="none">이 구간에는 옮길 말이 없습니다.</p>'
        blocks.append(
            f'<section class="slide"><h2><b>슬라이드 {i + 1}</b> <span>{clock(s["start"])} – {clock(s["end"])}</span></h2>'
            f'<img src="data:image/jpeg;base64,{data}" alt="슬라이드 {i + 1}">'
            f'<div class="speech">{paras}</div></section>')
    edited = sum(p.get("edited", False) for s in doc["sections"] for p in s["paragraphs"])
    title = f'{v["course"]} {v["module"]}'
    note = "음성 인식으로 받아 적은 글이라 틀린 단어가 있을 수 있습니다."
    if edited:
        note += f" 직접 고친 문단 {edited}개가 들어 있습니다."
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            f'<title>{e(title)}</title><style>{css}</style></head><body>'
            f'<header class="cover"><h1>{e(title)}</h1>'
            f'<p class="sub">{e(v["title"])} · {e(v["term"])} · {clock(doc["duration"])} · 슬라이드 {len(doc["sections"])}장</p>'
            f'<p class="note">{note} 개인 학습용입니다.</p></header>{"".join(blocks)}</body></html>')


def serve(studio, port=0):
    """Start the server on a local port (0 = any free one). Returns (server, url)."""
    token = secrets.token_urlsafe(24)
    asker = ask.Asker(CHATS)
    studio.asker = asker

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
                if url.path == "/api/history":
                    return self.reply(200, updates.history())
                if url.path == "/api/claude":
                    return self.reply(200, {**claude_app.status(), "code": asker.status()})
                if url.path == "/api/ask":
                    return self.reply(200, asker.state())
                if url.path == "/api/chats":
                    return self.reply(200, {"chats": asker.chats.list()})
                if url.path == "/api/chat":
                    return self.reply(200, asker.chats.get(query["id"][0]))
                if url.path == "/api/state":
                    return self.reply(200, studio.state())
                if url.path == "/api/search":
                    hits = studio.search(query.get("q", [""])[0][:200])
                    return self.reply(200, {"total": len(hits), "hits": hits[:300]})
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
                    return self.reply(200, {"result": studio.start_download(data["id"])})
                elif self.path == "/api/document":
                    return self.reply(200, {"result": studio.start_document(data["id"], str(data.get("hotwords", ""))[:500])})
                elif self.path == "/api/document-many":
                    ids = [str(i) for i in data["ids"]][:300]
                    return self.reply(200, {"result": [studio.start_document(i, "") for i in ids]})
                elif self.path == "/api/dequeue":
                    studio.dequeue(data["id"])
                elif self.path == "/api/layout":
                    return self.reply(200, save_layout(data))
                elif self.path == "/api/sizes":
                    return self.reply(200, save_setting("sizes", clean_sizes(data)))
                elif self.path == "/api/edit":
                    return self.reply(200, studio.edit(data["id"], data["section"], data["paragraph"], data["text"]))
                elif self.path == "/api/ask":
                    seq, chat = asker.ask(data.get("question", ""), data.get("id"), data.get("slide"),
                                          data.get("chat"), load_layout()["model"])
                    return self.reply(200, {"seq": seq, "chat": chat})
                elif self.path == "/api/chat-delete":
                    asker.chats.delete(data["id"])
                elif self.path == "/api/ask-stop":
                    asker.stop()
                elif self.path == "/api/player":
                    return self.reply(200, {"player": save_setting("player", clean_position(data))})
                elif self.path == "/api/claude-connect":
                    return self.reply(200, claude_app.connect())
                elif self.path == "/api/claude-disconnect":
                    return self.reply(200, claude_app.disconnect())
                elif self.path == "/api/check-update":
                    studio.check_update()
                elif self.path == "/api/open-page":   # only our own fixed addresses, never one from the window
                    webbrowser.open({"author": updates.AUTHOR_PAGE, "repo": updates.REPO_PAGE}[data["page"]])
                elif self.path == "/api/open-release":
                    webbrowser.open(studio.update_info["url"])  # built from our own repo address
                elif self.path == "/api/cancel":
                    studio.stop()
                elif self.path == "/api/export":
                    return self.reply(200, {"path": studio.export_pdf(data["id"])})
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
    if getattr(studio, "asker", None):
        studio.asker.stop()
    studio.keep_awake(False)
    deadline = time.time() + 5
    while studio.busy() and time.time() < deadline:
        time.sleep(0.1)
    server.shutdown()
