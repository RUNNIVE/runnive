# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차(개선 라운드 4): 멈추기를 누른 뒤에는 마우스·키보드 입력이 하나도 나가지 않는다.

멈추기는 is_running만 끄고 실행 스레드를 0.1초만 기다린 뒤 '정지했습니다'를 띄운다. 예전엔 입력 직전의 창 확인
(_guard_bound_input - 창에 묶었으면 0.15초 넘게) 도중에 멈추면 그 뒤 클릭·키·붙여넣기가 하나 더 나갔다(11가지 모두,
실측). 끌기는 '옮기기' 직후에 멈추면 누르기 뒤 바로 놓아 클릭 한 번이 됐다. 관리형 브라우저의 글자 넣기는 칸이 풀릴
때까지 제한 시간 내내 기다리다 멈춘 뒤에도 넣었다. 입력은 이제 전부 MacroEngine._send_input 하나를 지난다.
"""
import pytest

import macro_core
import window_utils
from macro_core import MacroEngine, MacroTriggerException

SENT = []


@pytest.fixture
def engine(monkeypatch):
    SENT.clear()
    state = {"stop_on_first": False}
    eng = MacroEngine()
    eng.update_status = lambda _m: None
    eng.is_running = True
    eng.run_issues = eng._new_run_issues()
    eng.failure_callback = lambda *_: None

    def recorder(name, release=False):
        def send(*_a, **_k):
            SENT.append((name, eng.is_running, release))
            if state["stop_on_first"] and not release:
                eng.is_running = False
            return True
        return send

    for name in ("click", "moveTo", "mouseDown", "scroll", "dragTo"):
        monkeypatch.setattr(macro_core.pyautogui, name, recorder(name))
    monkeypatch.setattr(macro_core.pyautogui, "mouseUp", recorder("mouseUp", release=True))
    for name in ("press_and_release", "write", "press"):
        monkeypatch.setattr(macro_core.keyboard, name, recorder(name))
    monkeypatch.setattr(macro_core.keyboard, "release", recorder("release", release=True))
    for name in dir(window_utils):
        if name.startswith("send_background"):
            monkeypatch.setattr(window_utils, name, recorder(name, release=name.endswith("mouse_up")))
    monkeypatch.setattr(MacroEngine, "_find_all_matches", lambda self, action: [(100, 100, 0.99), (300, 300, 0.9)])
    monkeypatch.setattr(MacroEngine, "_set_clipboard_text", lambda self, *a, **k: 7)
    monkeypatch.setattr(MacroEngine, "_save_user_clipboard", lambda self, *a, **k: None)
    monkeypatch.setattr(MacroEngine, "_match_recorded_ime", lambda self, *a, **k: None)
    eng._probe = state
    return eng


def _stop_in_guard(monkeypatch, eng):
    """입력 직전의 창 확인 도중에 멈추기를 누른 것과 같다."""
    def guard(self, point=None, action=None):
        self.is_running = False
    monkeypatch.setattr(MacroEngine, "_guard_bound_input", guard)


def _run(eng, coords, **fields):
    aid = eng._create_action_entry("single", coords)
    eng.actions[aid].update(fields, wait_time=0)
    eng._execute_single_action(eng.actions[aid])


def _sent_after_stop():
    return [name for (name, running, release) in SENT if not running and not release]


CASES = {
    "클릭": ([(10, 10)], dict(type="single")),
    "오른쪽 클릭": ([(10, 10)], dict(type="right")),
    "여러 번 클릭": ([(10, 10), (20, 20)], dict(type="multi", buttons=["left", "left"], intervals=[0, 0])),
    "녹화 재생": ([(10, 10), (0, 0)], dict(type="record", buttons=["left", "key_tap"], keys=["", "a"],
                                          intervals=[0, 0], durations=[1, 1])),
    "끌기": ([(10, 10), (200, 200)], dict(type="drag", drag_duration=0.1)),
    "스크롤": ([(10, 10)], dict(type="scroll_down", scroll_amount=3)),
    "키": ([(0, 0)], dict(type="key_down", key="a")),
    "키 조합": ([(0, 0)], dict(type="key_down", key="v", modifiers=["ctrl"])),
    "붙여넣기": ([(0, 0)], dict(type="paste", text="안녕")),
    "화면 인식 클릭(전부)": ([(0, 0)], dict(type="find_click", click_mode="all")),
}


@pytest.mark.parametrize("label", list(CASES))
def test_입력_직전_창_확인_중에_멈추면_입력이_나가지_않는다(engine, monkeypatch, label):
    coords, fields = CASES[label]
    _stop_in_guard(monkeypatch, engine)
    with pytest.raises(MacroTriggerException):
        _run(engine, coords, **fields)
    assert _sent_after_stop() == [], SENT


def test_끌기는_옮긴_직후에_멈추면_누르지_않는다(engine):
    """예전엔 옮기기 → (정지) → 누르기 → 놓기로 시작점에 클릭 한 번이 나갔다."""
    engine._probe["stop_on_first"] = True
    with pytest.raises(MacroTriggerException):
        _run(engine, [(10, 10), (200, 200)], type="drag", drag_duration=0.1)
    assert [name for (name, _r, release) in SENT if not release] == ["moveTo"]


def test_여러_번_클릭은_첫_클릭_뒤_멈추면_더_누르지_않는다(engine):
    engine._probe["stop_on_first"] = True
    _run(engine, [(10, 10), (20, 20), (30, 30)], type="multi", buttons=["left"] * 3, intervals=[0, 0, 0])
    assert _sent_after_stop() == []


def test_배경_입력도_멈춘_뒤에는_보내지_않는다(engine):
    engine.is_running = False
    with pytest.raises(MacroTriggerException):
        engine._paste_text({"type": "paste", "text": "안녕"}, (1234, 0, 0))
    assert SENT == []


def test_붙여넣기_직전에_멈춰도_클립보드의_비밀값은_지운다(engine, monkeypatch):
    forgotten = []
    monkeypatch.setattr(MacroEngine, "_mentions_secret", lambda self, text: True)
    monkeypatch.setattr(MacroEngine, "_forget_secret_clipboard", lambda self, seq: forgotten.append(seq))
    _stop_in_guard(monkeypatch, engine)
    with pytest.raises(MacroTriggerException):
        _run(engine, [(0, 0)], type="paste", text="비밀")
    assert SENT == [] and forgotten == [7]


def test_실행_중이면_입력_문은_그대로_보내고_답을_돌려준다(engine):
    assert engine._send_input(lambda a, b=0: a + b, 2, b=3) == 5


# ---------------------------------------------------------------- 관리형 브라우저

class _Locator:
    def __init__(self, stop):
        self.stop = stop
        self.filled = []
        self.checks = 0

    def is_editable(self):
        self.checks += 1
        if self.checks == 2:
            self.stop["now"] = True          # 칸이 아직 잠겨 있는 동안 정지를 눌렀다
        return self.checks >= 3

    def fill(self, value, timeout=None):
        self.filled.append(value)


def test_브라우저_글자_넣기는_칸을_기다리는_중에_멈추면_넣지_않는다(monkeypatch):
    from backend import managed_browser

    stop = {"now": False}
    locator = _Locator(stop)
    runner = managed_browser.ManagedBrowserRunner
    browser = runner.__new__(runner)
    monkeypatch.setattr(runner, "WAIT_SLICE_MS", 1)
    monkeypatch.setattr(browser, "_drain_downloads", lambda: None, raising=False)
    monkeypatch.setattr(browser, "_page", lambda: None, raising=False)
    monkeypatch.setattr(browser, "_locator", lambda *a, **k: locator, raising=False)
    monkeypatch.setattr(browser, "_find_one", lambda *a, **k: locator, raising=False)
    with pytest.raises(RuntimeError):
        browser.run(op="fill", target_kind="label", target_value="이름", value="홍길동", timeout=5,
                    should_continue=lambda: not stop["now"])
    assert locator.filled == []
