#!/usr/bin/env python3
"""Turn one lecture video into slide sections: 1280x720 keyframe + transcript.

Run with the speech-to-text venv (stt-venv). On a Mac (Apple Silicon) it uses mlx-audio;
on Windows the same model runs on PyTorch through qwen-asr (an NVIDIA GPU when there is
one, otherwise the CPU):

    stt-venv/bin/python studio/pipeline.py VIDEO OUTDIR [--hotwords "a,b"] [--limit SEC]
    stt-venv/bin/python studio/pipeline.py --add-slide-text DOCS   # older documents

Progress is printed as one JSON object per line. The result is OUTDIR/doc.json
and OUTDIR/frames/NNN.jpg. When the system can read text in images (macOS Vision,
Windows OCR), each section also gets the printed text of its slide ("slide_text").
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(HERE, "models", "qwen3_asr_1.7b_ko")
SR = 16000
W, H = 640, 360          # size used to compare frames
INK_MAX = 150            # a pixel is "printed ink" when R, G and B are all below this
LOST = 0.15              # share of a slide's printed ink that must vanish to count as a new slide
                         # (0.40 missed slides that share a title and footer and change one line;
                         #  checked on 4 컴퓨터통신 lectures and a 논리회로 one: no extra slides down to 0.15)
MIN_SLIDE = 6            # seconds; shorter stretches are merged into the neighbour


def emit(**kw):
    sys.stdout.buffer.write((json.dumps(kw, ensure_ascii=False) + "\n").encode("utf-8"))   # utf-8 on Windows too
    sys.stdout.flush()


def tool(name):
    """ffmpeg: the one on PATH or from Homebrew, else the copy that comes with imageio-ffmpeg."""
    for path in (shutil.which(name), f"/opt/homebrew/bin/{name}"):
        if path and os.path.exists(path):
            return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise RuntimeError("ffmpeg를 찾지 못했습니다. 설치 프로그램(setup_studio)을 다시 실행하세요.") from None


def duration(video):
    """Length in seconds, from ffmpeg's own report (no ffprobe needed)."""
    out = subprocess.run([tool("ffmpeg"), "-hide_banner", "-i", video], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", out)
    if not m:
        raise RuntimeError("영상 길이를 읽지 못했습니다. 파일이 손상되었을 수 있습니다.")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def ink_masks(video, limit, total):
    """One printed-ink mask per second. Red/green/blue handwriting is not ink."""
    cmd = [tool("ffmpeg"), "-v", "error", "-i", video, "-t", str(limit),
           "-vf", f"fps=1,scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size, i = W * H * 3, 0
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3).max(axis=2) < INK_MAX
        i += 1
        if i % 30 == 0:
            emit(stage="slides", done=i, total=int(total))
    if proc.wait() != 0:
        raise RuntimeError("영상을 읽지 못했습니다.")


def dilate(m):
    out = m.copy()
    out[1:] |= m[:-1]
    out[:-1] |= m[1:]
    out[:, 1:] |= out[:, :-1].copy()
    out[:, :-1] |= out[:, 1:].copy()
    return out


def changed(ref, cur):
    """True when cur is a different slide from ref (not just ref with additions)."""
    n_ref, n_cur = int(ref.sum()), int(cur.sum())
    floor = W * H * 0.002
    if n_ref < floor:
        return n_cur > floor * 3
    lost = int((ref & ~dilate(cur)).sum()) / n_ref
    return lost > LOST


def find_slides(masks):
    """Return slide start times (seconds). A change must hold for two samples."""
    starts, ref, pending = [0], None, None
    n = 0
    for t, m in enumerate(masks):
        n = t + 1
        if ref is None:
            ref = m
            continue
        if not changed(ref, m):
            ref, pending = m, None    # follow incremental builds on the same slide
        elif pending is not None and not changed(pending[1], m):
            starts.append(pending[0])
            ref, pending = m, None
        else:
            pending = (t, m)
    return starts, n


def merge_short(starts, end):
    out = [starts[0]]
    for s in starts[1:]:
        if s - out[-1] >= MIN_SLIDE:
            out.append(s)
        elif len(out) > 1:
            out[-1] = s   # drop the short stretch: the slide before it runs on to s
    if len(out) > 1 and end - out[-1] < MIN_SLIDE:
        out.pop()
    return out


def read_audio(video, limit):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "a.wav")
        subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", video, "-t", str(limit),
                        "-vn", "-ac", "1", "-ar", str(SR), path], check=True)
        with wave.open(path) as f:
            data = f.readframes(f.getnframes())
    return np.frombuffer(data, np.int16).astype(np.float32) / 32768.0


def quiet_point(audio, t, radius=2.5):
    """The quietest 0.2 s near t, so a cut does not land inside a word."""
    step = SR // 5
    lo = max(0, int((t - radius) * SR))
    hi = min(len(audio) - step, int((t + radius) * SR))
    if hi <= lo:
        return t
    pos = min(range(lo, hi, step // 2), key=lambda i: float(np.mean(audio[i:i + step] ** 2)))
    return (pos + step // 2) / SR


def keyframe(video, t, path):
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                    "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:-1:-1:white",
                    "-q:v", "2", path], check=True)


def slide_text(path):
    """Printed text on a keyframe, or [] when it cannot be read. Never stops the document."""
    if not ocr.available():
        return []
    try:
        return ocr.read_text(path)
    except Exception:
        return []


def add_slide_text(root):
    """Give documents made before slide text existed their slide text. Prints how many it updated."""
    if not ocr.available():
        emit(stage="done", updated=0)
        return
    updated = 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.endswith(".part")]
        if "doc.json" not in files:
            continue
        path = os.path.join(folder, "doc.json")
        try:
            before = os.stat(path).st_mtime_ns
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            if all("slide_text" in s for s in doc["sections"]):
                continue
            for s in doc["sections"]:
                s["slide_text"] = slide_text(os.path.join(folder, s["image"]))
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=1)
            if os.stat(path).st_mtime_ns != before:   # rebuilt meanwhile: keep the new one
                os.remove(path + ".tmp")
                continue
            os.replace(path + ".tmp", path)
            updated += 1
        except (OSError, ValueError, KeyError, TypeError):
            continue
    emit(stage="done", updated=updated)


def split_chunks(audio, sr, chunk_duration=30.0):
    """About chunk_duration seconds at a time, each cut at the quietest moment of its last 5 s."""
    out, start, size = [], 0, int(chunk_duration * sr)
    while start < len(audio):
        end = min(len(audio), start + size)
        if end < len(audio):
            lo = max(start + size - 5 * sr, start + sr)
            win = sr // 10
            end = min(range(lo, end - win, win), key=lambda i: float(np.mean(audio[i:i + win] ** 2)), default=end)
        out.append((audio[start:end], start / sr))
        start = end
    return out


def load_engine():
    """(transcribe(chunk, hotwords) -> text, splitter) for this computer."""
    if sys.platform == "darwin" and os.environ.get("LECTURE_ASR") != "torch":
        from mlx_audio.stt.utils import load
        from mlx_audio.stt.models.qwen3_asr.qwen3_asr import split_audio_into_chunks
        model = load(MODEL)

        def transcribe(chunk, hotwords):
            kw = {"language": "Korean", **({"hotwords": hotwords} if hotwords else {})}
            return model.generate(chunk, **kw).text
        return transcribe, split_audio_into_chunks

    import torch
    from qwen_asr import Qwen3ASRModel
    gpu = torch.cuda.is_available()
    if not gpu:
        torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))   # leave one core for the window
    model = Qwen3ASRModel.from_pretrained(MODEL, dtype=torch.bfloat16, device_map="cuda:0" if gpu else "cpu",
                                          max_inference_batch_size=1, max_new_tokens=512)

    def transcribe(chunk, hotwords):
        with torch.inference_mode():
            return model.transcribe(audio=(chunk, SR), context=hotwords or "", language="Korean")[0].text
    return transcribe, split_chunks


def run(video, outdir, hotwords, limit):
    if not os.path.exists(os.path.join(MODEL, "model.safetensors")):
        raise RuntimeError(f"전사 모델이 없습니다: {MODEL}")
    total = min(duration(video), limit or float("inf"))
    work = outdir + ".part"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "frames"))

    emit(stage="slides", done=0, total=int(total))
    starts, _ = find_slides(ink_masks(video, total, total))
    starts = merge_short(starts, total)

    emit(stage="frames", done=0, total=len(starts))
    ends = starts[1:] + [total]
    texts = []
    for i, (a, b) in enumerate(zip(starts, ends)):
        # The last moment of a slide carries all of the handwriting.
        image = os.path.join(work, "frames", f"{i + 1:03d}.jpg")
        keyframe(video, max(a, b - 1.5), image)
        texts.append(slide_text(image))
        emit(stage="frames", done=i + 1, total=len(starts))

    emit(stage="load")
    audio = read_audio(video, total)
    transcribe, split_audio_into_chunks = load_engine()

    cuts = [0.0] + [quiet_point(audio, s) for s in starts[1:]] + [len(audio) / SR]
    sections = []
    emit(stage="text", done=0, total=int(total))
    for i, (a, b) in enumerate(zip(starts, ends)):
        piece = audio[int(cuts[i] * SR):int(cuts[i + 1] * SR)]
        parts = []
        # About 30 s at a time, cut at quiet points: each becomes one timed paragraph.
        for chunk, offset in split_audio_into_chunks(piece, SR, chunk_duration=30.0) if len(piece) >= SR else []:
            chunk = np.asarray(chunk, dtype=np.float32)
            if float(np.sqrt(np.mean(chunk ** 2))) > 0.003:
                text = transcribe(chunk, hotwords).strip()
                if text:
                    parts.append({"t": cuts[i] + offset, "text": text})
            emit(stage="text", done=int(min(total, cuts[i] + offset + len(chunk) / SR)), total=int(total))
        sections.append({"start": a, "end": b, "image": f"frames/{i + 1:03d}.jpg", "slide_text": texts[i],
                         "paragraphs": parts})

    with open(os.path.join(work, "doc.json"), "w", encoding="utf-8") as f:
        json.dump({"video": video, "duration": total, "partial": bool(limit), "hotwords": hotwords,
                   "sections": sections}, f, ensure_ascii=False, indent=1)
    shutil.rmtree(outdir, ignore_errors=True)
    os.replace(work, outdir)
    emit(stage="done", sections=len(sections))


def main():
    if sys.argv[1:2] == ["--add-slide-text"] and len(sys.argv) == 3:
        add_slide_text(sys.argv[2])
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("outdir")
    ap.add_argument("--hotwords", default="")
    ap.add_argument("--limit", type=float, default=0, help="only the first SEC seconds")
    args = ap.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # 중지: let temporary audio be removed
    words = [w.strip() for w in args.hotwords.split(",") if w.strip()]
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        run(args.video, args.outdir, words, args.limit)
    except Exception as e:
        shutil.rmtree(args.outdir + ".part", ignore_errors=True)
        emit(stage="error", message=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
