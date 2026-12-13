# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""An explicit search region covering the screen still requires OCR."""
from PIL import Image
from macro_core import MacroEngine


def test_explicit_full_screen_text_region_can_match():
    engine = MacroEngine()
    screen = Image.new("RGB", (20, 10), "white")
    engine._grab_screen = lambda: (screen, -20, 30)
    engine._ocr_full_screen = lambda image: "ready"
    condition = {"cond_type": "text", "texts": ["Ready"],
                 "search_regions": [[-20, 30, 0, 40]]}
    # This is the capture contract used by retry and trigger polling.
    shot, text, origin = engine._capture_for_conditions(True, False)
    assert engine._evaluate_single_condition(condition, shot, text, origin), \
        "Explicit full-screen region reused an OCR result that was never captured"


def test_implicit_full_screen_reuses_captured_ocr():
    engine = MacroEngine()
    screen = Image.new("RGB", (20, 10), "white")
    engine._grab_screen = lambda: (screen, -20, 30)
    calls = []

    def ocr(image):
        calls.append(image.size)
        return "ready"

    engine._ocr_full_screen = ocr
    shot, text, origin = engine._capture_for_conditions(True, True)
    assert engine._evaluate_single_condition(
        {"cond_type": "text", "texts": ["Ready"]}, shot, text, origin)
    assert not engine._evaluate_single_condition(
        {"cond_type": "text", "texts": ["Missing"]}, shot, text, origin)
    assert len(calls) == 1, "Implicit full-screen conditions repeated expensive OCR"
