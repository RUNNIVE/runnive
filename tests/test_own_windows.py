# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 Ornel 자기 창이 일을 방해하지 않게(4차 점검 A6).

실행 상태 바(560×190, 항상 위, 불투명)가 브라우저 탭·리본을 누르는 클릭을 받아먹고, 화면 캡처에 찍혀
'저장' 화면 인식 클릭이 상태 바의 "'저장' 클릭" 글자를 누르거나 '오류' 감시가 자기 글자에 걸릴 수 있었다.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import window_utils  # noqa: E402
from backend import execution_overlay_window as overlay  # noqa: E402
from macro_core import MacroEngine  # noqa: E402


def test_누르기_전에_그_자리의_상태_바를_비킨다():
    eng = MacroEngine()
    eng.is_running = True
    asked = []
    eng.overlay_avoid_callback = lambda x, y: asked.append((x, y)) or False
    eng._guard_bound_input((812, 33))
    assert asked == [(812, 33)]
    eng.dry_run = True
    eng._guard_bound_input((1, 2))
    assert asked == [(812, 33)], "리허설에서는 창을 이동하지 않는다"
    eng.dry_run = False
    eng._guard_bound_input(None)
    assert asked == [(812, 33)], "키 입력 앞에서는 볼 것이 없다"


def test_비키기는_그_자리에_자기_창이_있을_때만(monkeypatch):
    moved = []
    monkeypatch.setattr(window_utils, "own_floating_window_at", lambda x, y: (123, (100, 20, 660, 210)) if y < 300 else None)
    monkeypatch.setattr(window_utils, "move_window_away", lambda h, r, x, y: moved.append((h, x, y)) or True)
    assert overlay.avoid_point(400, 50) is True and moved == [(123, 400, 50)]
    assert overlay.avoid_point(400, 700) is False and len(moved) == 1


def test_상태_바는_배율_화면에서도_가운데에_뜬다():
    src = open(os.path.join(ROOT, "backend", "execution_overlay_window.py"), encoding="utf-8").read()
    assert "screen.physical_width / scale - OVERLAY_WIDTH" in src
    # 영어 화면이면 제목이 영어다 - 만들 때와 캡처에서 뺄 때 같은 제목(window_utils.OWN_FLOATING_TITLES에 두 언어 다)
    assert "title = tr(\"RUNNIVE 실행 상태\")" in src
    assert "_exclude_own_window_from_capture(title)" in src


def test_자기_창은_화면_캡처에서_빠진다():
    """진짜 창으로 본다(화면 밖에 잠깐 띄운다). 다른 프로그램의 같은 제목 창은 건드리지 않는다."""
    import ctypes
    import tkinter as tk
    from ctypes import wintypes
    root = tk.Tk()
    try:
        root.title("RUNNIVE 실행 상태")
        root.geometry("200x80+-3000+-3000")
        root.update()
        hwnd = window_utils.own_window_by_title("RUNNIVE 실행 상태")
        assert hwnd
        if window_utils.exclude_from_capture(hwnd):       # Windows 10 2004 미만이면 False - 그때는 비키기만 한다
            aff = wintypes.DWORD()
            ctypes.windll.user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(aff))
            assert aff.value == window_utils.WDA_EXCLUDEFROMCAPTURE
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        assert window_utils.own_floating_window_at(rect.left + 10, rect.top + 10)
        assert window_utils.own_floating_window_at(rect.right + 200, rect.top) is None
    finally:
        root.destroy()
