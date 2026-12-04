#!/usr/bin/env python3
"""MCP server (stdio) that lets the Claude desktop app read the lecture documents.

Read-only: it lists the documents made by the studio and returns their text and
slide images. It never touches e-class, videos or the login session.
"""

import base64
import json
import os
import sys

from server import Studio, clock, doc_dir, video_id
from server import updates

VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
INSTRUCTIONS = (
    "사용자가 e-class 강의 영상으로 만든 강의 문서를 읽는 도구입니다. 먼저 list_lectures로 강의 id를 찾으세요. "
    "받아 적은 글은 음성 인식 결과라 전공 용어가 틀리는 일이 잦습니다. 용어가 이상하거나 설명에 그림·수식·손글씨가 "
    "필요하면 get_slide로 슬라이드를 직접 보세요. 답할 때는 근거가 된 시각(mm:ss)을 함께 알려 주세요. "
    "강의 자료는 개인 학습용입니다."
)


def documents():
    """(video, doc) for every lecture that has a document."""
    return Studio().documents()


def load(lecture_id):
    studio = Studio()
    try:
        return studio.load_doc(lecture_id)
    except (KeyError, OSError):
        raise ValueError(f"문서가 없는 강의 id입니다: {lecture_id}. list_lectures로 확인하세요.") from None


def name(v):
    return f"{v['course']} / {v['module']} / {v['title']} ({v['term']})"


def slide_text(i, s):
    lines = [f"## 슬라이드 {i + 1} ({clock(s['start'])}–{clock(s['end'])})"]
    if s.get("slide_text"):
        lines.append("슬라이드 글자(기계 판독, 손글씨는 빠짐): " + " / ".join(s["slide_text"]))
    lines += [f"[{clock(p['t'])}]{' (사용자가 고침)' if p.get('edited') else ''} {p['text']}"
              for p in s["paragraphs"]] or ["(이 구간에는 말이 없습니다)"]
    return "\n".join(lines)


def text(value):
    return [{"type": "text", "text": value}]


def list_lectures(course=""):
    rows = [f"- id={video_id(v)} | {name(v)} | {clock(doc['duration'])} | 슬라이드 {len(doc['sections'])}장"
            + (" | 일부만 옮김" if doc.get("partial") else "")
            for v, doc in documents() if course.lower() in v["course"].lower()]
    return text("\n".join(rows) if rows else "문서가 있는 강의가 없습니다. 강의 노트 앱에서 먼저 '문서 만들기'를 하세요.")


def read_lecture(lecture_id):
    v, doc = load(lecture_id)
    body = "\n\n".join(slide_text(i, s) for i, s in enumerate(doc["sections"]))
    return text(f"# {name(v)}\n음성 인식 결과라 틀린 단어가 있을 수 있습니다.\n\n{body}")


def get_slide(lecture_id, slide):
    v, doc = load(lecture_id)
    i = int(slide) - 1
    if not 0 <= i < len(doc["sections"]):
        raise ValueError(f"슬라이드 번호는 1부터 {len(doc['sections'])}까지입니다.")
    with open(os.path.join(doc_dir(v), doc["sections"][i]["image"]), "rb") as f:
        data = base64.b64encode(f.read()).decode()
    return [{"type": "image", "data": data, "mimeType": "image/jpeg"},
            {"type": "text", "text": f"{name(v)}\n{slide_text(i, doc['sections'][i])}"}]


def search_lectures(query, course=""):
    hits = Studio().search(query, course)
    if not hits:
        return text(f"'{query}'를 찾지 못했습니다. 음성 인식이 다르게 적었을 수 있으니 한글 발음 표기 등으로도 찾아 보세요.")
    rows = [f"- id={h['id']} | {h['course']} {h['title']} | 슬라이드 {h['slide']} | "
            + (f"슬라이드 글자: {h['text']}" if h["kind"] == "slide" else f"[{clock(h['t'])}] {h['text']}")
            for h in hits[:30]]
    more = f"\n(모두 {len(hits)}곳 중 30곳)" if len(hits) > 30 else ""
    return text("\n".join(rows) + more)


def tool(fn, title, description, properties=None, required=()):
    return {"fn": fn, "spec": {
        "name": fn.__name__, "title": title, "description": description,
        "inputSchema": {"type": "object", "properties": properties or {}, "required": list(required)},
        "annotations": {"readOnlyHint": True, "openWorldHint": False}}}


ID = {"type": "string", "description": "list_lectures가 알려 준 강의 id"}
COURSE = {"type": "string", "description": "과목 이름의 일부 (선택)"}
TOOLS = {t["spec"]["name"]: t for t in (
    tool(list_lectures, "강의 목록", "문서가 만들어진 강의의 id, 과목, 제목, 길이를 알려 줍니다.", {"course": COURSE}),
    tool(read_lecture, "강의 읽기", "강의 하나의 받아 적은 글 전체를 슬라이드별, 시각과 함께 돌려줍니다.",
         {"lecture_id": ID}, ["lecture_id"]),
    tool(get_slide, "슬라이드 보기", "슬라이드 한 장의 화면(손글씨 포함, 1280×720)과 그때 한 말을 돌려줍니다.",
         {"lecture_id": ID, "slide": {"type": "integer", "minimum": 1, "description": "1부터 시작하는 슬라이드 번호"}},
         ["lecture_id", "slide"]),
    tool(search_lectures, "강의에서 찾기", "모든 강의의 받아 적은 글과 슬라이드 글자에서 말을 찾습니다. 띄어쓰기는 무시합니다.",
         {"query": {"type": "string"}, "course": COURSE}, ["query"]),
)}


def handle(method, params):
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in VERSIONS else "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "lecture-notes", "title": "강의 노트", "version": updates.VERSION},
                "instructions": INSTRUCTIONS}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [t["spec"] for t in TOOLS.values()]}
    if method == "tools/call":
        t = TOOLS.get(params.get("name"))
        if not t:
            raise LookupError(f"Unknown tool: {params.get('name')}")
        try:
            return {"content": t["fn"](**(params.get("arguments") or {}))}
        except Exception as e:  # reported to the model so it can correct itself
            return {"content": text(str(e)), "isError": True}
    raise NotImplementedError(method)


def main():
    out = sys.stdout.buffer
    sys.stdout = sys.stderr  # stdout carries protocol messages only
    for line in sys.stdin.buffer:
        try:
            msg = json.loads(line)
            method, mid = msg.get("method"), msg.get("id")
        except (ValueError, AttributeError):
            continue
        if mid is None or method is None:
            continue  # notifications and responses need no answer
        reply = {"jsonrpc": "2.0", "id": mid}
        try:
            reply["result"] = handle(method, msg.get("params") or {})
        except NotImplementedError:
            reply["error"] = {"code": -32601, "message": f"Method not found: {method}"}
        except LookupError as e:
            reply["error"] = {"code": -32602, "message": str(e)}
        except Exception as e:
            reply["error"] = {"code": -32603, "message": str(e)}
        out.write(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
        out.flush()


if __name__ == "__main__":
    main()
