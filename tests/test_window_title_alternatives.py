# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 제목 후보(`메모장|Notepad`)와 묶은 창 기다리기 (3차 점검 F10·F8).

예전에는 '메모장'에 묶인 매크로가 영어 Windows('Notepad')에서 멈췄고, 앞 사이클에서 켠 프로그램의 창이
조금만 늦게 떠도 다음 사이클이 그 순간 '창을 찾을 수 없습니다'로 멈췄다. 지키는 것:
  - 띄어쓰기 없이 '|'로 이은 후보는 어느 하나만 맞아도 된다
  - 웹 제목의 ' | '(띄어 쓴 것)는 글자 그대로 본다 - 갈라서 엉뚱한 창을 잡지 않는다
  - 묶은 창이 늦게 뜨면 기다렸다가 쓰고, 끝내 없으면 예전처럼 멈춘다
  - 정지하면 기다리지 않는다
"""
import threading
import time

import macro_core
import window_utils
from macro_core import MacroEngine


def test_후보는_어느_하나만_맞아도_된다():
    assert window_utils.title_needles("메모장|Notepad") == ["메모장|notepad", "메모장", "notepad"]
    assert window_utils.title_needles("메모장") == ["메모장"]
    assert window_utils.title_needles("메모장|") == ["메모장|"]


def test_띄어_쓴_세로줄은_제목_글자다():
    assert window_utils.title_needles("GitHub | Home") == ["github | home"]
    assert window_utils.title_needles("a |b") == ["a |b"]


def test_find_windows가_후보로_찾는다(monkeypatch):
    titles = {101: "제목 없음 - Notepad", 102: "GitHub | Home - Edge", 103: "Home Assistant"}
    monkeypatch.setattr(window_utils.user32, "IsWindowVisible", lambda hwnd: True)
    monkeypatch.setattr(window_utils, "_window_title", lambda hwnd: titles[int(hwnd)])
    monkeypatch.setattr(window_utils, "_window_pid", lambda hwnd: int(hwnd))
    monkeypatch.setattr(window_utils, "_process_name", lambda pid: "x.exe")

    def fake_enum(callback, _lparam):
        for hwnd in titles:
            callback(hwnd, 0)
        return True

    monkeypatch.setattr(window_utils.user32, "EnumWindows", fake_enum)
    assert [w["hwnd"] for w in window_utils.find_windows("메모장|Notepad")] == [101]
    # 띄어 쓴 '|'를 갈랐다면 'Home Assistant'(103)도 잡혔다
    assert [w["hwnd"] for w in window_utils.find_windows("GitHub | Home")] == [102]


def _bound_cycle():
    return {"name": "c", "window_binding": {"enabled": True, "title_pattern": "늦게뜨는창", "process_name": ""}}


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda _message: None
    engine.is_running = True
    return engine


def test_늦게_뜨는_창을_기다렸다가_쓴다(monkeypatch):
    calls = {"n": 0}
    info = {"hwnd": 0, "title": "늦게뜨는창", "process_name": "x.exe", "pid": 1}

    def matching(_wb):
        calls["n"] += 1
        return [info] if calls["n"] >= 3 else []

    monkeypatch.setattr(macro_core, "windows_matching_binding", matching)
    monkeypatch.setattr(macro_core, "BIND_WINDOW_POLL_SECONDS", 0.01)
    engine = _engine()
    assert engine._wait_for_bound_window(_bound_cycle()["window_binding"]) == [info]
    assert calls["n"] == 3          # 창이 뜰 때까지 다시 찾았다


def test_끝내_없으면_멈춘다(monkeypatch):
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda _wb: [])
    monkeypatch.setattr(macro_core, "BIND_WINDOW_WAIT_SECONDS", 0.2)
    monkeypatch.setattr(macro_core, "BIND_WINDOW_POLL_SECONDS", 0.02)
    engine = _engine()
    engine._record_failure = lambda *a, **k: None
    started = time.time()
    try:
        engine._bind_cycle_window(_bound_cycle())
        raise AssertionError("창이 없는데 계속 갔다")
    except macro_core.MacroTriggerException:
        pass
    assert 0.15 <= time.time() - started < 2.0
    assert engine.is_running is False


def test_정지하면_기다리지_않는다(monkeypatch):
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda _wb: [])
    monkeypatch.setattr(macro_core, "BIND_WINDOW_WAIT_SECONDS", 30.0)
    monkeypatch.setattr(macro_core, "BIND_WINDOW_POLL_SECONDS", 0.02)
    engine = _engine()
    threading.Timer(0.1, lambda: setattr(engine, "is_running", False)).start()
    started = time.time()
    assert engine._wait_for_bound_window(_bound_cycle()["window_binding"]) == []
    assert time.time() - started < 2.0
