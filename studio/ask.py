"""Ask Claude about the lectures from inside the app, through the user's own Claude Code.

No API key: the app runs the Claude Code command line (`claude -p`) that the user
installed and signed in to, so questions count against their own Claude plan.
Claude gets only the read-only lecture tools from mcp_server.py: no shell, no
file access, no web.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

STUDIO = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(STUDIO, "mcp_server.py")
TOOLS = ("list_lectures", "read_lecture", "get_slide", "search_lectures")
PLACES = ("~/.local/bin", "~/.claude/local", "/opt/homebrew/bin", "/usr/local/bin", "~/.npm-global/bin",
          "~/.bun/bin", "~/.volta/bin", "~/AppData/Roaming/npm")   # the last one: Windows npm installs
INSTALL = "https://docs.claude.com/en/docs/claude-code/setup"
MODELS = ("sonnet", "opus", "haiku")   # Claude Code model aliases; the first is the default
KEEP = 200                             # past conversations kept on disk


def find_claude():
    path = os.pathsep.join([os.environ.get("PATH", "")] + [os.path.expanduser(p) for p in PLACES])
    return shutil.which("claude", path=path)


def guide(lecture=None, slide=None):
    lines = [
        "너는 '강의 노트' 앱 안에서 대학생의 강의 복습을 돕는다. 한국어로 짧고 정확하게 답한다.",
        "강의 내용은 lecture-notes 도구로만 읽는다. 받아 적은 글은 음성 인식 결과라 전공 용어가 자주 틀린다"
        " (예: CIDR가 '사이더'로 적힘). 슬라이드 글자(slide_text)와 get_slide 이미지를 함께 보고 바로잡아 설명한다.",
        "근거가 된 시각을 [12:34] 꼴로 붙인다. 앱이 그 시각을 눌러 영상을 재생하게 해 준다.",
        "강의에 없는 내용을 보탤 때는 강의에 없는 설명이라고 밝힌다.",
    ]
    if lecture:
        lines.append(f"사용자는 지금 lecture_id={lecture} 강의를 보고 있다. 특별히 다른 강의를 말하지 않으면 이 강의를 기준으로 답한다.")
    if slide:
        lines.append(f"사용자가 보고 있는 슬라이드는 {slide}번이다.")
    return "\n".join(lines)


class Chats:
    """Past conversations, kept in one JSON file on this Mac (never in git: the allow-list leaves it out)."""

    def __init__(self, path=None):
        self.path = path
        self.lock = threading.Lock()

    def _load(self):
        if not self.path:
            return {}
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        if not self.path:
            return
        if len(data) > KEEP:
            data = dict(sorted(data.items(), key=lambda kv: kv[1].get("updated", 0))[-KEEP:])
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(self.path + ".tmp", self.path)

    def list(self):
        with self.lock:
            data = self._load()
        rows = [{"id": cid, "title": c.get("title", ""), "lecture": c.get("lecture"), "updated": c.get("updated", 0),
                 "count": len(c.get("turns", []))} for cid, c in data.items()]
        return sorted(rows, key=lambda r: r["updated"], reverse=True)

    def get(self, cid):
        with self.lock:
            chat = self._load().get(str(cid))
        if not chat:
            raise KeyError("지난 대화를 찾지 못했습니다.")
        return {"id": str(cid), **chat}

    def delete(self, cid):
        with self.lock:
            data = self._load()
            data.pop(str(cid), None)
            self._save(data)

    def record(self, cid, turn, session):
        with self.lock:
            data = self._load()
            chat = data.get(cid) or {"title": turn["q"][:80], "lecture": turn.get("lecture"), "created": turn["at"],
                                     "turns": []}
            chat["turns"].append(turn)
            chat.update(updated=turn["at"], session=session or chat.get("session"))
            data[cid] = chat
            self._save(data)


class Asker:
    """One question at a time. The window polls `state()` for the growing answer."""

    def __init__(self, history=None):
        self.lock = threading.Lock()
        self.proc = None
        self.seq = 0
        self.reply = {"seq": 0, "running": False, "text": "", "tools": [], "error": None, "session": None,
                      "chat": None}
        self.chats = Chats(history)
        self.workdir = tempfile.mkdtemp(prefix="lecture-ask-")   # Claude Code finds no project files here

    def status(self):
        path = find_claude()
        return {"installed": bool(path), "install": INSTALL}

    def state(self):
        with self.lock:
            return {**self.reply, "tools": list(self.reply["tools"])}

    def stop(self):
        proc = self.proc
        if proc and proc.poll() is None:
            proc.terminate()

    def ask(self, question, lecture=None, slide=None, chat=None, model=None):
        """Start an answer. `chat` continues a saved conversation; returns (seq, chat id)."""
        question = str(question).strip()
        if not question:
            raise ValueError("물어볼 내용을 적어 주세요.")
        claude = find_claude()
        if not claude:
            raise RuntimeError("Claude Code가 설치되어 있지 않습니다. 설정 화면의 안내를 따라 설치하고 로그인해 주세요.")
        with self.lock:
            if self.reply["running"]:
                raise RuntimeError("앞의 질문에 답하는 중입니다.")
        session = None
        if chat:
            try:
                session = self.chats.get(chat).get("session")
            except KeyError:
                chat = None
        chat = str(chat or uuid.uuid4().hex[:12])
        with self.lock:
            if self.reply["running"]:
                raise RuntimeError("앞의 질문에 답하는 중입니다.")
            self.seq += 1
            self.reply = {"seq": self.seq, "running": True, "text": "", "tools": [], "error": None,
                          "session": session, "chat": chat}
        config = {"mcpServers": {"lecture-notes": {"command": sys.executable, "args": [SERVER]}}}
        cmd = [claude, "-p", question[:4000], "--output-format", "stream-json", "--verbose",
               "--include-partial-messages", "--tools", "", "--strict-mcp-config",
               "--mcp-config", json.dumps(config),
               "--allowedTools", ",".join(f"mcp__lecture-notes__{t}" for t in TOOLS),
               "--append-system-prompt", guide(lecture, slide)]
        if session:
            cmd += ["--resume", str(session)]
        cmd += ["--model", model if model in MODELS else MODELS[0]]
        env = {**os.environ, "PATH": os.pathsep.join([os.environ.get("PATH", "")] +
                                                     [os.path.expanduser(p) for p in PLACES])}
        try:
            self.proc = subprocess.Popen(cmd, cwd=self.workdir, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                         encoding="utf-8", errors="replace",
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            self._set(running=False, error=f"Claude Code를 실행하지 못했습니다: {e}")
            raise RuntimeError(self.reply["error"]) from None
        turn = {"q": question[:4000], "lecture": lecture, "model": model if model in MODELS else MODELS[0]}
        threading.Thread(target=self._read, args=(self.proc, self.seq, chat, turn), daemon=True).start()
        return self.seq, chat

    def _set(self, **kw):
        with self.lock:
            self.reply.update(kw)

    def _read(self, proc, seq, chat=None, turn=None):
        final, streamed = None, False
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            kind = ev.get("type")
            if ev.get("session_id"):
                self._set(session=ev["session_id"])
            if kind == "stream_event":
                delta = (ev.get("event") or {}).get("delta") or {}
                if delta.get("type") == "text_delta":
                    streamed = True
                    with self.lock:
                        self.reply["text"] += delta.get("text", "")
            elif kind == "assistant":
                for block in (ev.get("message") or {}).get("content") or []:
                    if block.get("type") == "tool_use":
                        with self.lock:
                            self.reply["tools"].append(str(block.get("name", "")).split("__")[-1])
                    elif block.get("type") == "text" and not streamed:
                        with self.lock:
                            self.reply["text"] += block.get("text", "")
                # a new turn after tool use: keep the paragraphs apart
                with self.lock:
                    if self.reply["text"] and not self.reply["text"].endswith("\n\n"):
                        self.reply["text"] += "\n\n"
            elif kind == "result":
                final = ev
        err = proc.stderr.read()
        code = proc.wait()
        proc.stdout.close()
        proc.stderr.close()
        error = None
        if final and final.get("is_error"):
            error = str(final.get("result") or "Claude가 답하지 못했습니다.")
        elif final is None:
            error = (err.strip().splitlines() or ["Claude Code가 답을 주지 못했습니다."])[-1][:300]
            if code and code < 0:
                error = "중지했습니다."
        if error and ("login" in error.lower() or "api key" in error.lower()):
            error = "Claude Code에 로그인되어 있지 않습니다. 터미널에서 claude를 한 번 실행해 로그인해 주세요."
        with self.lock:
            if self.reply["seq"] == seq:
                self.reply["text"] = self.reply["text"].strip()
                if final and final.get("is_error") and self.reply["text"] == str(final.get("result") or "").strip():
                    self.reply["text"] = ""   # the error line itself; shown once as the error
                if final and not final.get("is_error") and not self.reply["text"]:
                    self.reply["text"] = str(final.get("result") or "").strip()
                self.reply.update(running=False, error=error)
                done = dict(self.reply)
            else:
                done = None
        if done and chat and turn and (done["text"] or done["error"]):
            try:
                self.chats.record(chat, {**turn, "a": done["text"], "tools": done["tools"], "error": done["error"],
                                         "at": time.time()}, done["session"])
            except OSError:
                pass   # the answer is still on screen; only the saved copy is missing
        if self.proc is proc:
            self.proc = None
