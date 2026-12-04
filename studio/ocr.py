"""Read the printed text on a slide image with macOS Vision (on-device, no network).

    stt-venv/bin/python studio/ocr.py IMAGE...      # prints the text of each image

Needs pyobjc-framework-Vision. Handwriting is read too but usually comes out as
noise, so only confident lines are kept.
"""

import re
import sys

MIN_CONFIDENCE = 0.5
LETTER = re.compile(r"[A-Za-z가-힣]")


def available():
    try:
        import Vision  # noqa: F401
        return True
    except ImportError:
        return False


def read_text(path):
    """Lines of text on the image, top to bottom."""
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


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(f"== {p}\n" + "\n".join(read_text(p)))
