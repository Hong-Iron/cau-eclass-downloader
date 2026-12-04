"""End-to-end check of a fresh install, run on Windows by .github/workflows/studio-windows.yml:

    stt-venv\\Scripts\\python.exe tests\\smoke_windows.py

Makes a short two-slide lecture video with a synthetic voice, then checks, the way the app
uses them: slide text (Windows OCR), the document pipeline (slide detection, keyframes,
speech to text with the Korean Qwen3-ASR model), the app server, and asking Claude through
Claude Code up to its sign-in message (the runner has no Claude account).
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "studio"))
import ocr  # noqa: E402
import pipeline  # noqa: E402

APP_PYTHON = os.path.join(ROOT, "venv", "Scripts", "python.exe")
STT_PYTHON = sys.executable
SAY = ("Hello everyone. Today we look at network addresses. "
       "An address has a network part and a host part. "
       "Next, we group several small networks into one larger block. This is called supernetting.")


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what, flush=True)
    if not ok:
        sys.exit(1)


def font(size):
    from PIL import ImageFont
    for name in ("malgun.ttf", "arial.ttf", "segoeui.ttf"):
        try:
            return ImageFont.truetype(os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", name), size)
        except OSError:
            continue
    return ImageFont.load_default()


def slide(path, title, lines):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1280, 720), "white")
    d = ImageDraw.Draw(im)
    d.text((80, 60), title, fill=(20, 20, 20), font=font(64))
    for i, line in enumerate(lines):
        d.text((100, 200 + i * 80), line, fill=(20, 20, 20), font=font(44))
    im.save(path)


def speech(path, text):
    script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.Rate = -1; $s.SetOutputToWaveFile('{path}'); $s.Speak('{text}'); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)


def make_video(work):
    s1, s2, wav, mp4 = (os.path.join(work, n) for n in ("s1.png", "s2.png", "say.wav", "lecture.mp4"))
    slide(s1, "Network Addresses", ["Network part and host part", "Classless addressing"])
    slide(s2, "Supernetting", ["Group small networks into one block", "Shorter routing tables"])
    speech(wav, SAY)
    subprocess.run([pipeline.tool("ffmpeg"), "-v", "error", "-y",
                    "-loop", "1", "-t", "12", "-i", s1, "-loop", "1", "-t", "12", "-i", s2, "-i", wav,
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p[v];[2:a]apad[a]",
                    "-map", "[v]", "-map", "[a]", "-t", "24", "-r", "10", "-c:v", "libx264", "-c:a", "aac", mp4],
                   check=True)
    return s1, mp4


def run_pipeline(mp4, out):
    start = time.time()
    proc = subprocess.run([STT_PYTHON, os.path.join(ROOT, "studio", "pipeline.py"), mp4, out],
                          capture_output=True, timeout=3600)
    lines = proc.stdout.decode("utf-8", "replace").splitlines()
    print("\n".join(lines[-8:]), proc.stderr.decode("utf-8", "replace")[-3000:], sep="\n", flush=True)
    check(proc.returncode == 0, f"pipeline finished ({time.time() - start:.0f} s)")
    with open(os.path.join(out, "doc.json"), encoding="utf-8") as f:
        return json.load(f)


def app_server():
    proc = subprocess.Popen([APP_PYTHON, os.path.join(ROOT, "eclass_studio.py"), "--no-window", "--port", "8790"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=ROOT)
    url = proc.stdout.readline().decode().strip()
    check(url.startswith("http://127.0.0.1:8790/?t="), f"app server started ({url[:26]}...)")
    return proc, url.split("t=", 1)[1]


def api(token, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:8790{path}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main():
    work = tempfile.mkdtemp()
    s1, mp4 = make_video(work)

    check(ocr.available(), "Windows OCR is available")
    text = " ".join(ocr.read_text(s1))
    print("  slide text:", text)
    check("Network" in text and "host" in text, "slide text read from a slide image")

    doc = run_pipeline(mp4, os.path.join(work, "doc"))
    secs = doc["sections"]
    print("  slides at", [s["start"] for s in secs])
    for s in secs:
        print("  slide", s["start"], s["slide_text"], [p["text"] for p in s["paragraphs"]])
    check(len(secs) == 2, "two slides found")
    words = " ".join(p["text"] for s in secs for p in s["paragraphs"])
    check(len(words) > 20, "speech turned into text")

    proc, token = app_server()
    try:
        state = api(token, "/api/state")
        check("version" in state and state["layout"]["model"] == "sonnet", f"app state answers (v{state['version']})")
        code = api(token, "/api/claude")["code"]
        print("  Claude Code installed:", code["installed"])
        if code["installed"]:
            api(token, "/api/ask", {"question": "test"})
            for _ in range(240):
                reply = api(token, "/api/ask")
                if not reply["running"]:
                    break
                time.sleep(0.5)
            print("  Claude reply:", reply)
            check(not reply["running"] and "로그인" in (reply["error"] or ""),
                  "Claude Code runs from the app and asks to sign in")
    finally:
        proc.terminate()
    print("ALL PASSED")


if __name__ == "__main__":
    main()
