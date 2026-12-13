# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 바인딩 사이클에서 **창을 찾았지만 위치를 못 읽으면** 실패로 남기고 멈추는가.

창을 못 찾을 때와 최소화 복원이 안 될 때는 이미 실패 기록을 남기고 있었다. 위치를 못 읽는
경우만 상태줄 문장만 흘리고 멈춰서, 실행 기록과 AI 실행 결과에는 아무것도 누르지 않은
실행이 '완료'로 보였다(옛 PR #23에서 빠졌던 나머지 절반).
"""
import pytest

import macro_core
from macro_core import MacroEngine, MacroTriggerException

_바인딩 = {"enabled": True, "title_pattern": "메모장", "process_name": "",
          "align_enabled": False, "align_x": 0, "align_y": 0,
          "align_width": 1280, "align_height": 720}


def test_창_위치를_못_읽으면_실패를_남기고_멈춘다(monkeypatch):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.is_running = True
    남긴것 = []
    monkeypatch.setattr(engine, "_record_failure",
                        lambda kind, why, **kw: 남긴것.append((kind, why, kw)))
    wu = macro_core.window_utils
    monkeypatch.setattr(wu, "find_windows", lambda *a, **k: [
        {"hwnd": 7, "title": "가 - 메모장", "process_name": "notepad.exe", "pid": 1}])
    monkeypatch.setattr(wu, "is_minimized", lambda _h: False)
    monkeypatch.setattr(wu, "get_client_rect_on_screen", lambda _h: None)

    with pytest.raises(MacroTriggerException):
        engine._bind_cycle_window({"name": "c", "window_binding": dict(_바인딩)})

    assert engine.is_running is False
    assert [k for k, _w, _kw in 남긴것] == ["window_rect_unavailable"], 남긴것
    kind, why, kw = 남긴것[0]
    assert "메모장" in why
    assert kw.get("outcome") == "매크로 정지"
