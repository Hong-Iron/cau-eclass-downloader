"""Tests for slide detection in the transcription pipeline. Needs numpy, so run with the speech venv:

    stt-venv/bin/python -m unittest discover -s tests -p "test_pipeline.py"
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "studio"))

try:
    import numpy as np
    import pipeline
except ImportError:  # the app venv has no numpy
    np = None


def slide(seed):
    """A fake 'printed' slide: a few black text bars at seed-dependent places."""
    m = np.zeros((pipeline.H, pipeline.W), bool)
    rng = np.random.default_rng(seed)
    for _ in range(12):
        y, x = int(rng.integers(20, pipeline.H - 30)), int(rng.integers(20, pipeline.W - 200))
        m[y:y + 8, x:x + int(rng.integers(80, 180))] = True
    return m


@unittest.skipIf(np is None, "numpy is only in stt-venv")
class SlideTests(unittest.TestCase):
    def test_handwriting_added_to_a_slide_is_not_a_change(self):
        a = slide(1)
        b = a.copy()
        b[300:320, 100:400] = True          # ink added on top
        self.assertFalse(pipeline.changed(a, b))
        self.assertTrue(pipeline.changed(a, slide(2)))

    def test_same_title_and_footer_with_new_body_is_a_change(self):
        frame = np.zeros((pipeline.H, pipeline.W), bool)
        frame[10:30, 20:400] = True                     # the title both slides share
        frame[pipeline.H - 14:pipeline.H - 6, 20:620] = True   # and the footer
        a, b = frame.copy(), frame.copy()
        a[80:90, 40:300] = True                         # one bullet line each, in different places
        b[120:130, 40:280] = True
        self.assertTrue(pipeline.changed(a, b))

    def test_change_must_hold_for_two_samples(self):
        a, b = slide(1), slide(2)
        starts, n = pipeline.find_slides([a, a, b, a, a, a, b, b, b])   # one-frame flash at 2 is ignored
        self.assertEqual(starts, [0, 6])
        self.assertEqual(n, 9)

    def test_short_slides_are_merged(self):
        self.assertEqual(pipeline.merge_short([0, 10, 12, 40], 50), [0, 12, 40])
        self.assertEqual(pipeline.merge_short([0, 30, 48], 50), [0, 30])


if __name__ == "__main__":
    unittest.main()
