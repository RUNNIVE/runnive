# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📤 밖으로 나가는 화면 사진은 어느 길이든 가리기를 거친다(개선_계획_5차.md A2·B3)."""

import io
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image

from backend import notifier, outbound_log, screen_capture


def _white_screen(monkeypatch, origin=(100, 100), size=(200, 200)):
    monkeypatch.setattr(screen_capture, "grab_screen",
                        lambda region=None: (Image.new("RGB", size, "white"), origin))


def test_가릴_영역은_사진_위치에_맞춰_검게_칠한다(monkeypatch):
    _white_screen(monkeypatch)
    image, origin = notifier.masked_grab_screen({"screenshot_masks": [[110, 110, 120, 120]]})
    assert origin == (100, 100)
    assert image.getpixel((15, 15)) == (0, 0, 0)
    assert image.getpixel((50, 50)) == (255, 255, 255)


def test_가릴_프로그램_창도_칠한다(monkeypatch):
    import window_utils
    _white_screen(monkeypatch)
    monkeypatch.setattr(window_utils, "window_rects_of_processes",
                        lambda names: [(130, 130, 140, 140)] if names == ["KakaoTalk.exe"] else [])
    image, _origin = notifier.masked_grab_screen({"screenshot_hide_programs": ["KakaoTalk.exe"]})
    assert image.getpixel((35, 35)) == (0, 0, 0)


def test_판단_사진도_칠해서_나간다(monkeypatch):
    _white_screen(monkeypatch)
    png = notifier.capture_judgment_png({"screenshot_masks": [[110, 110, 120, 120]]})
    assert Image.open(io.BytesIO(png)).convert("RGB").getpixel((15, 15)) == (0, 0, 0)


def test_못_가리면_텔레그램은_사진을_안_보낸다(monkeypatch):
    import window_utils
    import backend.server as server

    def boom(_names):
        raise OSError("창 목록 실패")
    _white_screen(monkeypatch)
    monkeypatch.setattr(window_utils, "window_rects_of_processes", boom)
    monkeypatch.setattr(server, "_load_notify_config", lambda: {})
    assert server._telegram_capture(None) is None


def test_판단_질문과_AI_화면이_가리는_찍기를_쓴다(monkeypatch):
    import backend.server as server
    _white_screen(monkeypatch)
    monkeypatch.setattr(server, "_load_notify_config", lambda: {"screenshot_masks": [[110, 110, 120, 120]]})
    monkeypatch.setattr(server, "_HEADLESS_JUDGE", None)
    assert server._headless_judge().capture is server._judgment_capture
    image, _origin = server._MaskedScreenCapture().grab_screen(None)
    assert image.getpixel((15, 15)) == (0, 0, 0)
    assert server._MaskedScreenCapture().image_png_bytes is screen_capture.image_png_bytes
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        source = handle.read()
    assert "capture=_telegram_capture" in source
    assert "capture_module=_MaskedScreenCapture()" in source


def test_AI가_본_사진도_보낸_기록에_남는다(monkeypatch):
    import backend.server as server
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_out_"), "outbound.jsonl")
    outbound_log.configure(path)
    monkeypatch.setattr(server, "_connection_label", lambda _c: "Claude")
    try:
        server._note_ai_photo_sent(b"12345", None)
    finally:
        outbound_log.configure(None)
    with open(path, encoding="utf-8") as handle:
        item = json.loads(handle.readline())
    assert "Claude" in item["to"] and item["photo"] == "모든 모니터" and item["bytes"] == 5
