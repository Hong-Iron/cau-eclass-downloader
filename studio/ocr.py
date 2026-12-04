"""Read the printed text on a slide image, on this computer (no network).

    stt-venv/bin/python studio/ocr.py IMAGE...      # prints the text of each image

macOS: Vision (pyobjc-framework-Vision). Windows: the built-in Windows OCR (winrt
packages); it reads Korean when the Korean OCR language is installed, which comes
with a Korean Windows. Handwriting usually comes out as noise, so short and
doubtful lines are dropped.
"""

import os
import re
import sys

MIN_CONFIDENCE = 0.5
LETTER = re.compile(r"[A-Za-z가-힣]")


def available():
    try:
        if sys.platform == "win32":
            return bool(_windows_engines())
        import Vision  # noqa: F401
        return True
    except Exception:
        return False


def read_text(path):
    """Lines of text on the image, top to bottom."""
    if sys.platform == "win32":
        return _read_windows(path)
    import Vision
    from Foundation import NSURL

    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setRecognitionLanguages_(["ko-KR", "en-US"])
    request.setUsesLanguageCorrection_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(path), None)
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(f"슬라이드 글자를 읽지 못했습니다: {error}")
    lines = []
    for obs in request.results() or []:
        best = obs.topCandidates_(1)
        if not best:
            continue
        cand = best[0]
        text = str(cand.string()).strip()
        # numbers and stray marks are nearly always handwriting
        if len(LETTER.findall(text)) >= 2 and cand.confidence() >= MIN_CONFIDENCE:
            box = obs.boundingBox()   # origin is bottom left
            lines.append((-(box.origin.y + box.size.height), box.origin.x, text))
    return [t for _, _, t in sorted(lines)]


_engines = None


def _windows_engines():
    """Korean first (it reads English too), then English, then the user's own languages."""
    global _engines
    if _engines is None:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        _engines = []
        for tag in ("ko", "en-US"):
            if OcrEngine.is_language_supported(Language(tag)):
                _engines.append(OcrEngine.try_create_from_language(Language(tag)))
        if not _engines:
            engine = OcrEngine.try_create_from_user_profile_languages()
            if engine:
                _engines.append(engine)
    return _engines


def _read_windows(path):
    import asyncio

    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.storage import FileAccessMode, StorageFile

    async def read():
        file = await StorageFile.get_file_from_path_async(os.path.abspath(path))
        stream = await file.open_async(FileAccessMode.READ)
        bitmap = await (await BitmapDecoder.create_async(stream)).get_software_bitmap_async()
        result = await _windows_engines()[0].recognize_async(bitmap)
        lines = []
        for line in result.lines:
            text = str(line.text).strip()
            words = list(line.words)
            if words and len(LETTER.findall(text)) >= 2:
                box = words[0].bounding_rect
                lines.append((round(box.y / 8), box.x, text))   # same row within 8 px
        return [t for _, _, t in sorted(lines)]

    if not _windows_engines():
        raise RuntimeError("Windows 문자 인식(OCR)을 쓸 수 없습니다.")
    return asyncio.run(read())


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(f"== {p}\n" + "\n".join(read_text(p)))
