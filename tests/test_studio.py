"""Tests for the lecture studio back end. They use a temporary folder and fake jobs:
nothing is downloaded, transcribed or sent anywhere.

    venv/bin/python -m unittest discover -s tests
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "studio"))

import ask  # noqa: E402
import claude_app  # noqa: E402
import server  # noqa: E402

JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffdb004300") + b"\x08" * 64 + bytes.fromhex("ffd9")


def make_library(tmp):
    """Two lectures; the first has a document with two slides."""
    videos = []
    for n in (1, 2):
        rel = os.path.join("2026년 2학기", "컴퓨터통신", "14주차", f"lecture_{n}.mp4")
        videos.append({"course_id": 7, "content_id": f"c{n}", "term": "2026년 2학기", "course": "컴퓨터통신",
                       "module": "14주차", "title": f"4장-{n}", "filename": f"lecture_{n}.mp4", "relpath": rel,
                       "path": os.path.join(tmp, "downloads", rel)})
    folder = os.path.join(tmp, "docs", os.path.splitext(videos[0]["relpath"])[0])
    os.makedirs(os.path.join(folder, "frames"))
    for i in (1, 2):
        with open(os.path.join(folder, "frames", f"00{i}.jpg"), "wb") as f:
            f.write(JPEG)
    doc = {"video": "x.mp4", "duration": 120.0, "partial": False, "hotwords": [], "sections": [
        {"start": 0, "end": 60, "image": "frames/001.jpg", "slide_text": ["Classless 라우팅 (CIDR)"],
         "paragraphs": [{"t": 0.0, "text": "그래서 사이더라고 클래스 리스트로"}, {"t": 30.0, "text": "슈퍼네팅 이야기"}]},
        {"start": 60, "end": 120, "image": "frames/002.jpg",
         "paragraphs": [{"t": 61.5, "text": "NAT 공유기"}]},
    ]}
    with open(os.path.join(folder, "doc.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    return videos, folder


class StudioCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.videos, self.folder = make_library(self.tmp)
        patches = [mock.patch.object(server, "DOCS", os.path.join(self.tmp, "docs")),
                   mock.patch.object(server, "SETTINGS", os.path.join(self.tmp, "settings.json")),
                   mock.patch.object(server.Studio, "videos", lambda _self: self.videos),
                   mock.patch.object(server, "notify", lambda message: None),
                   mock.patch.object(server.Studio, "keep_awake", lambda _self, on: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.studio = server.Studio()
        self.first, self.second = (server.video_id(v) for v in self.videos)


class SearchTests(StudioCase):
    def test_finds_slide_text_and_speech_ignoring_spaces_and_case(self):
        hits = self.studio.search("cidr")
        self.assertEqual([(h["kind"], h["slide"]) for h in hits], [("slide", 1)])
        hits = self.studio.search("클래스리스")
        self.assertEqual(len(hits), 1)
        self.assertEqual((hits[0]["kind"], hits[0]["paragraph"], hits[0]["t"]), ("speech", 0, 0.0))

    def test_course_filter_and_empty_query(self):
        self.assertEqual(self.studio.search("NAT", course="다른 과목"), [])
        self.assertEqual(len(self.studio.search("NAT", course="컴퓨터")), 1)
        with self.assertRaises(ValueError):
            self.studio.search("   ")


class EditTests(StudioCase):
    def read(self):
        with open(os.path.join(self.folder, "doc.json"), encoding="utf-8") as f:
            return json.load(f)["sections"][0]["paragraphs"][0]

    def test_edit_keeps_first_wording_and_can_go_back(self):
        para = self.studio.edit(self.first, 0, 0, "그래서  CIDR라고\n클래스리스로")
        self.assertEqual(para["text"], "그래서 CIDR라고 클래스리스로")   # spaces tidied
        self.assertTrue(self.read()["edited"])
        self.assertEqual(self.read()["asr"], "그래서 사이더라고 클래스 리스트로")
        self.studio.edit(self.first, 0, 0, "다시 고침")
        self.assertEqual(self.read()["asr"], "그래서 사이더라고 클래스 리스트로")   # first wording is kept
        back = self.studio.edit(self.first, 0, 0, "그래서 사이더라고 클래스 리스트로")
        self.assertNotIn("asr", back)
        self.assertNotIn("edited", self.read() if self.read().get("edited") else {})

    def test_rejects_empty_text_and_bad_index(self):
        with self.assertRaises(ValueError):
            self.studio.edit(self.first, 0, 0, "  ")
        with self.assertRaises(IndexError):
            self.studio.edit(self.first, 5, 0, "x")

    def test_refuses_while_this_lecture_is_rebuilt(self):
        self.studio.job = {"kind": "document", "id": self.first, "running": True}
        with self.assertRaises(RuntimeError):
            self.studio.edit(self.first, 0, 0, "고침")


class QueueTests(StudioCase):
    def setUp(self):
        super().setUp()
        self.order = []
        self.release = threading.Event()

        def fake_work(_self, v, hotwords):
            def work():
                self.order.append(v["title"])
                if not self.release.wait(5):
                    raise RuntimeError("test timed out")
                if _self.cancel.is_set():
                    raise server.Cancelled
            return work

        p = mock.patch.object(server.Studio, "_document_work", fake_work)
        p.start()
        self.addCleanup(p.stop)

    def wait_idle(self):
        for _ in range(200):
            if not self.studio.busy() and not self.studio.queue:
                return
            time.sleep(0.02)
        self.fail("jobs did not finish")

    def test_second_request_waits_then_runs(self):
        self.assertEqual(self.studio.start_document(self.first, ""), "started")
        self.assertEqual(self.studio.start_document(self.second, ""), "queued")
        self.assertEqual(self.studio.start_document(self.second, ""), "queued")   # no duplicate
        self.assertEqual(self.studio.state()["queue"], [self.second])
        self.release.set()
        self.wait_idle()
        self.assertEqual(self.order, ["4장-1", "4장-2"])
        self.assertEqual([e["stage"] for e in self.studio.state()["ended"]], ["done", "done"])

    def test_dequeue_and_cancel_clear_the_line(self):
        self.studio.start_document(self.first, "")
        self.studio.start_document(self.second, "")
        self.studio.dequeue(self.second)
        self.assertEqual(self.studio.queue, [])
        self.studio.start_document(self.second, "")
        self.studio.stop()
        self.release.set()
        self.wait_idle()
        self.assertEqual(self.order, ["4장-1"])
        self.assertEqual(self.studio.state()["ended"][-1]["stage"], "cancelled")

    def test_unknown_lecture_is_refused(self):
        with self.assertRaises(KeyError):
            self.studio.start_document("nope", "")


class SettingsTests(StudioCase):
    def test_sizes_are_clamped_and_unknown_keys_dropped(self):
        self.assertEqual(server.clean_sizes({"side": 9999, "split": 0.1, "chat": "350", "evil": 1, "video": None}),
                         {"side": 460, "split": 0.3, "chat": 350.0})
        self.assertEqual(server.clean_sizes("nope"), {})

    def test_layout_defaults_and_theme(self):
        self.assertEqual(server.clean_layout({}), {"doc": "column", "list": "left", "video": "float", "theme": "paper",
                                                       "model": "sonnet"})
        self.assertEqual(server.clean_layout({"theme": "night", "doc": "bad"})["theme"], "night")
        server.save_setting("sizes", {"side": 300})
        server.save_layout({"theme": "forest"})
        self.assertEqual(server.load_settings()["sizes"], {"side": 300})
        self.assertEqual(server.load_layout()["theme"], "forest")

    def test_player_position(self):
        self.assertEqual(server.clean_position({"x": 2, "y": -1}), {"x": 1.0, "y": 0.0})
        self.assertIsNone(server.clean_position({}))


class PrintTests(StudioCase):
    def test_print_page_escapes_text_and_counts_edits(self):
        v = self.videos[0]
        with open(os.path.join(self.folder, "doc.json"), encoding="utf-8") as f:
            doc = json.load(f)
        doc["sections"][0]["paragraphs"][0].update(text="<script>x</script>", edited=True)
        page = server.render_print(v, doc, self.folder)
        self.assertNotIn("<script>x", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("직접 고친 문단 1개", page)
        self.assertEqual(page.count('class="slide"'), 2)


class McpTests(StudioCase):
    def call(self, *messages):
        import mcp_server
        out = []
        for m in messages:
            try:
                out.append(mcp_server.handle(m["method"], m.get("params", {})))
            except Exception as e:  # noqa: BLE001
                out.append(e)
        return out

    def test_tools_read_documents(self):
        init, tools, listed, slide, found = self.call(
            {"method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "tools/list"},
            {"method": "tools/call", "params": {"name": "list_lectures", "arguments": {}}},
            {"method": "tools/call", "params": {"name": "get_slide", "arguments": {"lecture_id": self.first, "slide": 1}}},
            {"method": "tools/call", "params": {"name": "search_lectures", "arguments": {"query": "CIDR"}}})
        self.assertEqual(init["protocolVersion"], "2025-06-18")
        self.assertEqual({t["name"] for t in tools["tools"]}, {"list_lectures", "read_lecture", "get_slide", "search_lectures"})
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools["tools"]))
        self.assertIn(self.first, listed["content"][0]["text"])
        self.assertNotIn(self.second, listed["content"][0]["text"])          # no document yet
        self.assertEqual(slide["content"][0]["type"], "image")
        self.assertIn("Classless", slide["content"][1]["text"])
        self.assertIn("슬라이드 글자", found["content"][0]["text"])

    def test_errors_are_reported_not_raised(self):
        bad_slide, bad_id, unknown = self.call(
            {"method": "tools/call", "params": {"name": "get_slide", "arguments": {"lecture_id": self.first, "slide": 9}}},
            {"method": "tools/call", "params": {"name": "read_lecture", "arguments": {"lecture_id": "nope"}}},
            {"method": "tools/call", "params": {"name": "rm_rf", "arguments": {}}})
        self.assertTrue(bad_slide["isError"])
        self.assertTrue(bad_id["isError"])
        self.assertIsInstance(unknown, LookupError)

    def test_stdio_protocol(self):
        lines = "\n".join(json.dumps(m) for m in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "nope"})) + "\n"
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "studio", "mcp_server.py")], input=lines,
                              capture_output=True, text=True, timeout=30)
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2])               # the notification gets no reply
        self.assertEqual(replies[1]["error"]["code"], -32601)


FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, sys
json.dump(sys.argv[1:], open(sys.argv[0] + ".args", "w"))
def out(o): print(json.dumps(o, ensure_ascii=False), flush=True)
out({"type": "system", "subtype": "init", "session_id": "s-1"})
out({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__lecture-notes__get_slide"}]}})
out({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "CIDR [07:40]"}}})
out({"type": "result", "is_error": "LOGIN" in sys.argv[2], "result": "Invalid API key - please run /login", "session_id": "s-1"})
'''


@unittest.skipIf(os.name == "nt", "the fake claude is a script; tests/smoke_windows.py runs the real one on Windows")
class AskTests(unittest.TestCase):
    def setUp(self):
        self.bin = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.bin, True)
        path = os.path.join(self.bin, "claude")
        with open(path, "w") as f:
            f.write(FAKE_CLAUDE)
        os.chmod(path, 0o755)
        p = mock.patch.dict(os.environ, {"PATH": self.bin + os.pathsep + os.environ.get("PATH", "")})
        p.start()
        self.addCleanup(p.stop)
        self.history = os.path.join(self.bin, "chats.json")
        self.asker = ask.Asker(self.history)

    def args(self):
        with open(os.path.join(self.bin, "claude.args")) as f:
            return json.load(f)

    def finish(self):
        for _ in range(1500):   # up to 30 s: slow CI machines
            state = self.asker.state()
            if not state["running"]:
                return state
            time.sleep(0.02)
        self.fail("answer did not finish")

    def test_streams_answer_with_only_lecture_tools(self):
        self.asker.ask("요약해 줘", lecture="7-c1", slide=2)
        state = self.finish()
        self.assertEqual(state["text"], "CIDR [07:40]")
        self.assertEqual(state["tools"], ["get_slide"])
        self.assertEqual(state["session"], "s-1")
        self.assertIsNone(state["error"])
        with open(os.path.join(self.bin, "claude.args")) as f:
            args = json.load(f)
        self.assertEqual(args[args.index("--tools") + 1], "")                 # no shell, files or web
        self.assertIn("--strict-mcp-config", args)
        allowed = args[args.index("--allowedTools") + 1].split(",")
        self.assertTrue(all(a.startswith("mcp__lecture-notes__") for a in allowed))
        self.assertIn("lecture_id=7-c1", args[args.index("--append-system-prompt") + 1])

    def test_default_model_is_sonnet_and_choice_is_passed(self):
        self.asker.ask("질문")
        self.finish()
        self.assertEqual(self.args()[self.args().index("--model") + 1], "sonnet")
        self.asker.ask("질문", model="opus")
        self.finish()
        self.assertEqual(self.args()[self.args().index("--model") + 1], "opus")
        self.asker.ask("질문", model="gpt")                                  # unknown: back to the default
        self.finish()
        self.assertEqual(self.args()[self.args().index("--model") + 1], "sonnet")

    def test_conversations_are_saved_and_continue(self):
        _, chat = self.asker.ask("CIDR가 뭐야", lecture="7-c1")
        self.finish()
        self.assertNotIn("--resume", self.args())
        rows = self.asker.chats.list()
        self.assertEqual([(r["id"], r["title"], r["lecture"], r["count"]) for r in rows], [(chat, "CIDR가 뭐야", "7-c1", 1)])
        _, again = self.asker.ask("더 짧게", chat=chat)
        self.finish()
        self.assertEqual(again, chat)
        self.assertEqual(self.args()[self.args().index("--resume") + 1], "s-1")
        saved = ask.Asker(self.history).chats.get(chat)                      # survives a restart
        self.assertEqual([t["q"] for t in saved["turns"]], ["CIDR가 뭐야", "더 짧게"])
        self.assertEqual(saved["turns"][0]["a"], "CIDR [07:40]")
        self.asker.chats.delete(chat)
        self.assertEqual(self.asker.chats.list(), [])
        _, fresh = self.asker.ask("다시", chat=chat)                          # deleted: starts a new one
        self.finish()
        self.assertNotIn("--resume", self.args())
        self.assertNotEqual(fresh, chat)

    def test_login_error_is_explained_once(self):
        self.asker.ask("LOGIN 확인")
        state = self.finish()
        self.assertIn("로그인", state["error"])

    def test_refuses_empty_and_missing_install(self):
        with self.assertRaises(ValueError):
            self.asker.ask("   ")
        with mock.patch.object(ask, "find_claude", lambda: None):
            with self.assertRaises(RuntimeError):
                self.asker.ask("질문")


class ClaudeConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.config = os.path.join(self.tmp, "claude_desktop_config.json")
        p = mock.patch.object(claude_app, "CONFIG", self.config)
        p.start()
        self.addCleanup(p.stop)

    def test_connect_keeps_other_servers_and_backs_up(self):
        with open(self.config, "w") as f:
            json.dump({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}, f)
        self.assertEqual(claude_app.connect()["status"], "on")
        with open(self.config) as f:
            data = json.load(f)
        self.assertEqual(set(data["mcpServers"]), {"other", "lecture-notes"})
        self.assertEqual(data["theme"], "dark")
        self.assertTrue(os.path.exists(self.config + ".bak"))
        self.assertEqual(claude_app.disconnect()["status"], "off")

    def test_damaged_file_is_left_alone(self):
        with open(self.config, "w") as f:
            f.write("{not json")
        self.assertEqual(claude_app.status()["status"], "broken")
        with self.assertRaises(RuntimeError):
            claude_app.connect()
        with open(self.config) as f:
            self.assertEqual(f.read(), "{not json")


if __name__ == "__main__":
    unittest.main()
