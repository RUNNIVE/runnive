# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🖤 모든 모니터가 검게 찍히면 판정하지 않고 기다린다(4차 점검 C1).

화면 보안 제품이 캡처를 막거나 원격 데스크톱 창이 최소화되면 캡처는 오류 없이 검은 그림을 준다. 그대로 판정하면
그림·글자 조건은 '못 찾음', '사라지면'은 곧바로 참이 되어 조용히 틀린 길로 갔다.
"""
import threading

from PIL import Image

import macro_core
from macro_core import MacroEngine


def test_검은_그림만_빈_화면으로_본다():
    assert MacroEngine._capture_is_blank(Image.new("RGB", (40, 30), (0, 0, 0)))
    assert MacroEngine._capture_is_blank(Image.new("RGB", (40, 30), (1, 2, 1)))
    assert not MacroEngine._capture_is_blank(Image.new("RGB", (40, 30), (255, 255, 255)))   # 흰 화면은 진짜일 수 있다
    dark = Image.new("RGB", (40, 30), (0, 0, 0))
    dark.putpixel((5, 5), (200, 200, 200))
    assert not MacroEngine._capture_is_blank(dark)


def _running(monkeypatch):
    eng = MacroEngine()
    eng.is_running = True
    eng.dry_run = False
    eng._pause_gate.set()
    eng.macro_thread = threading.current_thread()
    eng.run_issues = eng._new_run_issues()
    notes = []
    eng.update_status = notes.append
    monkeypatch.setattr(MacroEngine, "BLANK_SCREEN_POLL_SECONDS", 0.01)
    monkeypatch.setattr(eng, "_check_global_duration", lambda: None)
    return eng, notes


def test_실행_중이면_화면이_보일_때까지_기다렸다가_그_그림을_쓴다(monkeypatch):
    eng, notes = _running(monkeypatch)
    black = Image.new("RGB", (10, 10))
    shown = Image.new("RGB", (10, 10), (30, 120, 200))
    shots = iter([black, black, shown])
    got = eng._wait_for_readable_screen(black, lambda: next(shots))
    assert got is shown
    assert any("화면을 읽을 수 없어" in n for n in notes) and any("다시 보여" in n for n in notes)
    assert eng.run_issue_summary()["warnings"] == 1


def test_리허설과_실행_밖에서는_기다리지_않는다(monkeypatch):
    eng, _notes = _running(monkeypatch)
    black = Image.new("RGB", (10, 10))
    eng.dry_run = True
    assert eng._wait_for_readable_screen(black, lambda: 1 / 0) is black
    eng.dry_run, eng.is_running = False, False
    assert eng._wait_for_readable_screen(black, lambda: 1 / 0) is black


def test_정지하면_기다림을_끝낸다(monkeypatch):
    eng, _notes = _running(monkeypatch)
    black = Image.new("RGB", (10, 10))

    def grab():
        eng.is_running = False
        return black
    assert eng._wait_for_readable_screen(black, grab) is black


def test_화면_캡처가_검으면_기다리는_길을_지난다(monkeypatch):
    import inspect
    src = inspect.getsource(MacroEngine._grab_screen)
    assert "self._capture_is_blank(img)" in src and "_wait_for_readable_screen" in src
    assert macro_core.MacroEngine.BLANK_SCREEN_POLL_SECONDS >= 2      # 보안 제품 감사 기록에 캡처가 쌓이지 않게
