#!/usr/bin/env python3
"""GUI for the eclass video downloader.

Tree: term > course > week > video. Tick what you want, press Download.
"Refresh list" re-reads e-class (eclass_refresh.py) and rebuilds the tree.
"""

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk

import requests

import eclass_refresh
from eclass_video_downloader import OUTPUT_DIR, load_videos, open_folder, resolve_url

CHUNK = 1 << 20
UNCHECKED, CHECKED, PARTIAL = "☐", "☑", "▣"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("e-class 영상 다운로더")
        self.geometry("820x720")
        self.minsize(680, 520)

        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.busy = False

        self.videos = []
        self.leaf = {}      # iid -> video
        self.checked = {}   # leaf iid -> bool
        self.name = {}      # iid -> label without checkbox

        self._build()
        self._load()
        self.after(100, self._poll)

    # ---------- layout ----------
    def _build(self):
        pad = {"padx": 10, "pady": 4}

        top = ttk.Frame(self)
        top.pack(fill="x", **pad)
        ttk.Label(top, text="받을 영상을 선택하세요", font=("", 13, "bold")).pack(side="left")
        self.refresh_btn = ttk.Button(top, text="목록 갱신", command=self._refresh)
        self.refresh_btn.pack(side="right")
        ttk.Button(top, text="전체 해제", command=lambda: self._set_all(False)).pack(side="right", padx=4)
        ttk.Button(top, text="전체 선택", command=lambda: self._set_all(True)).pack(side="right")

        bar2 = ttk.Frame(self)
        bar2.pack(fill="x", padx=10)
        ttk.Button(bar2, text="모두 펼치기", command=lambda: self._expand(True)).pack(side="left")
        ttk.Button(bar2, text="모두 접기", command=lambda: self._expand(False)).pack(side="left", padx=4)
        ttk.Label(bar2, text="항목을 클릭하면 선택/해제 (학기·과목·주차를 누르면 하위 전체)", foreground="#666").pack(side="left", padx=8)

        box = ttk.Frame(self)
        box.pack(fill="both", expand=True, **pad)
        self.tree = ttk.Treeview(box, show="tree", selectmode="none")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._on_click)

        self.summary = ttk.Label(self, text="")
        self.summary.pack(anchor="w", **pad)

        self.bar = ttk.Progressbar(self, maximum=100)
        self.bar.pack(fill="x", **pad)
        self.status = ttk.Label(self, text="대기 중")
        self.status.pack(anchor="w", **pad)

        btns = ttk.Frame(self)
        btns.pack(fill="x", **pad)
        self.start_btn = ttk.Button(btns, text="다운로드", command=self._start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(btns, text="중지", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=6)
        ttk.Button(btns, text="폴더 열기", command=self._open_folder).pack(side="right")

        self.log = tk.Text(self, height=6, state="disabled")
        self.log.pack(fill="x", padx=10, pady=(0, 10))

    # ---------- tree ----------
    def _load(self, keep=None):
        """(Re)build the tree from videos.json. `keep` = set of video keys to tick."""
        self.tree.delete(*self.tree.get_children())
        self.leaf.clear()
        self.checked.clear()
        self.name.clear()
        try:
            self.videos = load_videos()
        except FileNotFoundError:
            self.videos = []
            self.status.config(text="영상 목록이 아직 없습니다. 오른쪽 위 [목록 갱신]을 눌러 e-class에서 가져오세요.")
        except (OSError, ValueError) as e:
            self.videos = []
            self._log(f"videos.json을 읽지 못했습니다: {e}")

        nodes = {}
        for v in self.videos:
            term, course, module = v["term"], v["course"], v["module"] or "(주차 없음)"
            t = self._node(nodes, (term,), "", term)
            c = self._node(nodes, (term, course), t, course)
            m = self._node(nodes, (term, course, module), c, module)
            iid = self.tree.insert(m, "end", text="")
            self.leaf[iid] = v
            self.checked[iid] = bool(keep and self._key(v) in keep)
            self.name[iid] = v["title"]

        for iid in self.tree.get_children():
            self.tree.item(iid, open=True)
        for iid in list(self.name):
            self._relabel(iid)
        self._update_summary()

    def _node(self, nodes, key, parent, label):
        if key not in nodes:
            iid = self.tree.insert(parent, "end", text="", open=False)
            nodes[key] = iid
            self.name[iid] = label
        return nodes[key]

    @staticmethod
    def _key(v):
        return (v.get("course_id") or v["course"], v["content_id"])

    def _leaves_under(self, iid):
        if iid in self.leaf:
            return [iid]
        out = []
        for ch in self.tree.get_children(iid):
            out.extend(self._leaves_under(ch))
        return out

    def _relabel(self, iid):
        leaves = self._leaves_under(iid)
        states = [self.checked[x] for x in leaves]
        glyph = CHECKED if all(states) else (PARTIAL if any(states) else UNCHECKED)
        if iid in self.leaf:
            done = os.path.exists(self.leaf[iid]["path"])
            text = f"{glyph} {self.name[iid]}" + ("   ✓ 받음" if done else "")
        else:
            text = f"{glyph} {self.name[iid]}  ({sum(states)}/{len(states)})"
        self.tree.item(iid, text=text)

    def _relabel_path(self, iid):
        """Relabel a node and all of its ancestors and descendants."""
        stack = [iid]
        while stack:
            cur = stack.pop()
            self._relabel(cur)
            stack.extend(self.tree.get_children(cur))
        p = self.tree.parent(iid)
        while p:
            self._relabel(p)
            p = self.tree.parent(p)

    def _on_click(self, event):
        if self.busy:
            return "break"
        iid = self.tree.identify_row(event.y)
        if not iid or "indicator" in self.tree.identify_element(event.x, event.y):
            return None  # let Tk expand/collapse
        leaves = self._leaves_under(iid)
        new = not all(self.checked[x] for x in leaves)
        for x in leaves:
            self.checked[x] = new
        self._relabel_path(iid)
        self._update_summary()
        return "break"

    def _set_all(self, value):
        if self.busy:
            return
        for x in self.checked:
            self.checked[x] = value
        for top in self.tree.get_children():
            self._relabel_path(top)
        self._update_summary()

    def _expand(self, value):
        def walk(iid):
            self.tree.item(iid, open=value)
            for ch in self.tree.get_children(iid):
                walk(ch)
        for top in self.tree.get_children():
            walk(top)
            self.tree.item(top, open=True)

    # ---------- helpers ----------
    def _selected(self):
        return [self.leaf[i] for i in self.leaf if self.checked[i]]

    def _update_summary(self):
        sel = self._selected()
        done = sum(os.path.exists(v["path"]) for v in sel)
        courses = len({(v["term"], v["course"]) for v in sel})
        self.summary.config(text=f"선택: 과목 {courses}개 · 영상 {len(sel)}개 (이미 받은 {done}개는 건너뜀)  /  전체 {len(self.videos)}개")

    def _log(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def _open_folder(self):
        open_folder(OUTPUT_DIR)

    def _set_busy(self, busy, stoppable=False):
        self.busy = busy
        self.start_btn.config(state="disabled" if busy else "normal")
        self.refresh_btn.config(state="disabled" if busy else "normal")
        self.stop_btn.config(state="normal" if stoppable else "disabled")

    # ---------- refresh list ----------
    def _refresh(self):
        self._set_busy(True)
        self.status.config(text="목록을 갱신하는 중... (로그인 창이 뜨면 로그인해 주세요)")
        self._log("목록 갱신 시작")
        threading.Thread(target=self._run_refresh, daemon=True).start()

    def _run_refresh(self):
        try:
            code = eclass_refresh.refresh(
                log=lambda t: self.events.put(("log", t)),
                progress=lambda t: self.events.put(("progress", t)))
        except Exception as e:  # keep the window usable whatever went wrong
            self.events.put(("log", f"갱신 중 오류: {e}"))
            code = -1
        self.events.put(("refreshed", code))

    # ---------- download ----------
    def _start(self):
        sel = self._selected()
        if not sel:
            self._log("선택된 영상이 없습니다.")
            return
        self.cancel.clear()
        self._set_busy(True, stoppable=True)
        self.worker = threading.Thread(target=self._run, args=(sel,), daemon=True)
        self.worker.start()

    def _stop(self):
        self.cancel.set()
        self.status.config(text="중지하는 중...")

    def _run(self, videos):
        session = requests.Session()
        session.headers["User-Agent"] = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
        ok = fail = skipped = 0
        total = len(videos)

        for i, v in enumerate(videos, 1):
            if self.cancel.is_set():
                break
            path = v["path"]
            head = f"[{i}/{total}] {v['filename']}"
            if os.path.exists(path):
                skipped += 1
                self.events.put(("log", f"{head}: 이미 있음"))
                self.events.put(("overall", i, total))
                continue

            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".part"
            try:
                with session.get(resolve_url(session, v["content_id"]), stream=True, timeout=30) as r:
                    r.raise_for_status()
                    size = int(r.headers.get("content-length", 0))
                    got = 0
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_content(chunk_size=CHUNK):
                            if self.cancel.is_set():
                                raise InterruptedError
                            f.write(chunk)
                            got += len(chunk)
                            self.events.put(("file", head, got, size, i - 1, total))
                os.replace(tmp, path)
                ok += 1
                self.events.put(("log", f"{head}: 완료"))
            except InterruptedError:
                self._cleanup(tmp)
                break
            except (requests.RequestException, OSError) as e:
                fail += 1
                self._cleanup(tmp)
                self.events.put(("log", f"{head}: 실패 ({e})"))
            self.events.put(("overall", i, total))

        self.events.put(("done", ok, fail, skipped, self.cancel.is_set()))

    @staticmethod
    def _cleanup(tmp):
        if os.path.exists(tmp):
            os.remove(tmp)

    # ---------- UI updates from worker threads ----------
    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "log":
                    self._log(ev[1])
                elif kind == "progress":
                    self.status.config(text=ev[1])
                elif kind == "file":
                    _, head, got, size, idx, total = ev
                    frac = got / size if size else 0
                    self.bar["value"] = (idx + frac) / total * 100
                    mb = f"{got / 1048576:.0f}/{size / 1048576:.0f}MB" if size else f"{got / 1048576:.0f}MB"
                    self.status.config(text=f"{head}  {frac * 100:.0f}% ({mb})")
                elif kind == "overall":
                    _, i, total = ev
                    self.bar["value"] = i / total * 100
                elif kind == "done":
                    _, ok, fail, skipped, stopped = ev
                    self.status.config(text=("중지됨" if stopped else "완료") + f" · 성공 {ok} · 실패 {fail} · 건너뜀 {skipped}")
                    self._set_busy(False)
                    for top in self.tree.get_children():
                        self._relabel_path(top)
                    self._update_summary()
                elif kind == "refreshed":
                    code = ev[1]
                    keep = {self._key(self.leaf[i]) for i in self.leaf if self.checked[i]}
                    self._load(keep)
                    self._set_busy(False)
                    self.status.config(text="목록 갱신 완료" if code == 0 else f"목록 갱신 실패 (코드 {code}) - 기존 목록 유지")
        except queue.Empty:
            pass
        self.after(100, self._poll)


def selftest():
    """Used by the Windows build: create the window once and check the bundled browser driver."""
    from playwright._impl._driver import compute_driver_executable

    app = App()
    app.update()
    app.destroy()
    driver = compute_driver_executable()
    driver = driver[0] if isinstance(driver, tuple) else driver
    ok = os.path.exists(str(driver))
    with open("selftest.txt", "w", encoding="utf-8") as f:
        f.write("ok\n" if ok else f"driver missing: {driver}\n")


if __name__ == "__main__":
    import sys

    if "--selftest" in sys.argv:
        selftest()
    else:
        App().mainloop()
