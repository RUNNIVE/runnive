# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 창에 묶인 사이클의 입력은 정말 그 창으로 가야 한다.

창 묶기는 좌표의 기준점만 정했고, 보통 입력은 Windows가 정한 곳(키=맨 앞 창, 클릭=그 자리의 창)으로 갔다.
묶은 창이 뒤에 있으면 글자·Enter·비밀번호가 AI 대화창·메신저로 들어갔다.

지키는 것:
  - 키·붙여넣기 전에는 맨 앞 창, 클릭 전에는 그 자리의 창이 묶은 창(또는 같은 프로그램의 대화상자)인지 본다.
  - 아니면 묶은 창을 한 번 앞으로 불러 보고, 그래도 아니면 입력하지 않고 멈춘다(실패 기록).
  - 엉뚱한 창이면 붙여넣을 글(비밀값)을 클립보드에 올리지도 않는다.
  - 묶지 않은 사이클·배경 입력·리허설은 그대로.
"""
import pytest

import macro_core
import window_utils
from macro_core import MacroEngine, MacroTriggerException


class _Screen:
    """가짜 화면: 맨 앞 창과 좌표별 창, 앞으로 가져오기 요청을 기록한다."""

    def __init__(self, front, at_point=None, focus_works=False, bound=100):
        self.front = front
        self.at_point = at_point if at_point is not None else front
        self.focus_works = focus_works
        self.bound = bound
        self.focused = []

    def install(self, monkeypatch):
        monkeypatch.setattr(window_utils, "foreground_window", lambda: self.front)
        monkeypatch.setattr(window_utils, "window_from_point", lambda x, y: self.at_point)
        monkeypatch.setattr(window_utils, "same_program_window", lambda hwnd, target: hwnd == target)
        monkeypatch.setattr(window_utils, "window_title", lambda hwnd: {100: "메모장", 200: "Claude"}.get(hwnd, ""))

        def focus(hwnd):
            self.focused.append(hwnd)
            if self.focus_works:
                self.front = self.at_point = hwnd
            return self.focus_works
        monkeypatch.setattr(window_utils, "focus_window", focus)


@pytest.fixture
def engine(monkeypatch):
    eng = MacroEngine()
    eng.update_status = lambda m: None
    eng.is_running = True
    eng._current_bound_hwnd = 100
    eng._current_bound_window_rect = (0, 0, 800, 600)
    eng.BOUND_FOCUS_SETTLE_SECONDS = 0
    sent = []
    monkeypatch.setattr(macro_core.keyboard, "press_and_release", lambda combo: sent.append(("key", combo)))
    monkeypatch.setattr(macro_core.keyboard, "press", lambda key: sent.append(("press", key)))
    monkeypatch.setattr(macro_core.pyautogui, "click", lambda *a, **k: sent.append(("click", a, k)))
    monkeypatch.setattr(macro_core.pyautogui, "mouseDown", lambda *a, **k: sent.append(("down", a, k)))
    monkeypatch.setattr(macro_core.pyautogui, "mouseUp", lambda *a, **k: sent.append(("up", a, k)))
    monkeypatch.setattr(macro_core.pyautogui, "moveTo", lambda *a, **k: None)
    failures = []
    monkeypatch.setattr(eng, "_record_failure", lambda kind, why, **kw: failures.append((kind, why)))
    clip = []
    monkeypatch.setattr(eng, "_set_clipboard_text", lambda text, **_k: clip.append(text))
    eng.sent, eng.failures, eng.clip = sent, failures, clip
    return eng


def test_묶은_창이_뒤에_있으면_키를_보내지_않고_멈춘다(engine, monkeypatch):
    screen = _Screen(front=200)
    screen.install(monkeypatch)
    with pytest.raises(MacroTriggerException):
        engine._guard_bound_input()
    assert screen.focused == [100]                    # 한 번은 앞으로 불러 본다
    assert engine.is_running is False
    (kind, why), = engine.failures
    assert kind == "bound_window_not_target" and "메모장" in why and "Claude" in why


def test_앞으로_불러와_맞으면_그대로_간다(engine, monkeypatch):
    _Screen(front=200, focus_works=True).install(monkeypatch)
    engine._guard_bound_input()
    engine._guard_bound_input((10, 10))
    assert engine.is_running and engine.failures == []


def test_엉뚱한_창이면_비밀값을_클립보드에_올리지도_않는다(engine, monkeypatch):
    _Screen(front=200).install(monkeypatch)
    with pytest.raises(MacroTriggerException):
        engine._paste_text({"type": "paste", "name": "비번", "source": "text", "text": "hunter2"}, None)
    assert engine.clip == [] and engine.sent == []


def test_가린_자리는_클릭하지_않는다(engine, monkeypatch):
    _Screen(front=100, at_point=200).install(monkeypatch)
    with pytest.raises(MacroTriggerException):
        engine._perform_click(10, 10, False)
    assert engine.sent == []
    assert "가리고" in engine.failures[0][1]


def test_키_액션과_녹화_키도_확인한다(engine, monkeypatch):
    _Screen(front=200).install(monkeypatch)
    with pytest.raises(MacroTriggerException):
        engine._execute_single_action({"type": "key_down", "key": "enter", "name": "보내기"})
    engine.is_running = True
    with pytest.raises(MacroTriggerException):
        engine._press_replay_key("a")
    assert engine.sent == []


@pytest.mark.parametrize("setup", ["unbound", "dry_run"])
def test_묶지_않았거나_리허설이면_보지_않는다(engine, monkeypatch, setup):
    screen = _Screen(front=200)
    screen.install(monkeypatch)
    if setup == "unbound":
        engine._current_bound_hwnd = None
    else:
        engine.dry_run = True
    engine._guard_bound_input()
    engine._guard_bound_input((5, 5))
    assert screen.focused == [] and engine.failures == []


def test_같은_프로그램의_대화상자와_다른_프로그램을_가른다(monkeypatch):
    # 100 = 메모장 본 창(pid 1), 150 = 메모장의 '다른 이름으로 저장'(주인 100), 160 = 메모장 자식 컨트롤,
    # 300 = 다른 프로그램(pid 2)
    ancestors = {(150, 2): 150, (150, 3): 100, (160, 2): 100, (160, 3): 100, (300, 2): 300, (300, 3): 300}

    class _User32:
        @staticmethod
        def GetAncestor(hwnd, flag):
            return ancestors.get((int(hwnd), flag), hwnd)

    monkeypatch.setattr(window_utils, "user32", _User32)
    monkeypatch.setattr(window_utils, "_window_pid", lambda h: {100: 1, 150: 1, 160: 1, 300: 2}.get(int(h), 0))
    assert window_utils.same_program_window(100, 100)
    assert window_utils.same_program_window(150, 100)
    assert window_utils.same_program_window(160, 100)
    assert not window_utils.same_program_window(300, 100)
    assert not window_utils.same_program_window(None, 100)


# ---------------------------------------------------------------- 🔐 비밀값은 묶지 않은 사이클에서도 맨 앞 창을 본다(2026-11-30)
# 묶지 않은 사이클은 맨 앞 창을 보지 않아, 그 순간 메신저 대화창이 앞에 있으면 비밀번호가 그대로 그 창에 붙여넣어졌다.
SECRET_PASTE = {"type": "paste", "name": "비번", "source": "text", "text": "${비밀:회사비번}"}
PLAIN_PASTE = {"type": "paste", "name": "인사", "source": "text", "text": "안녕하세요"}
PROGRAMS = {100: "erp.exe", 101: "erp.exe", 200: "kakaotalk.exe", 300: "explorer.exe"}


@pytest.fixture
def unbound(engine, monkeypatch):
    engine._current_bound_hwnd = None
    engine._current_bound_window_rect = None
    monkeypatch.setattr(engine, "_save_user_clipboard", lambda: None)
    monkeypatch.setattr(window_utils, "window_process_name", lambda hwnd: PROGRAMS.get(hwnd, ""))
    return engine


def test_묶지_않은_사이클도_메신저가_앞에_오면_비밀값을_붙여넣지_않는다(unbound, monkeypatch):
    screen = _Screen(front=100)
    screen.install(monkeypatch)
    unbound._guard_bound_input((10, 10))          # ERP 입력 칸을 누른다
    screen.front = 200                            # 그사이 메신저 대화창이 앞으로 나왔다
    with pytest.raises(MacroTriggerException):
        unbound._paste_text(SECRET_PASTE, None)
    assert unbound.clip == [] and unbound.sent == []
    (kind, why), = unbound.failures
    assert kind == "secret_target_not_front" and "Claude" in why


def test_같은_창이나_같은_프로그램의_다른_창이면_그대로_붙여넣는다(unbound, monkeypatch):
    screen = _Screen(front=100)
    screen.install(monkeypatch)
    unbound._guard_bound_input((10, 10))
    unbound._paste_text(SECRET_PASTE, None)
    screen.front = screen.at_point = 101          # 같은 ERP의 로그인 창
    unbound._paste_text(SECRET_PASTE, None)
    assert len(unbound.clip) == 2 and unbound.failures == []


def test_비밀값이_아니면_예전처럼_보지_않는다(unbound, monkeypatch):
    screen = _Screen(front=100)
    screen.install(monkeypatch)
    unbound._guard_bound_input((10, 10))
    screen.front = 200
    unbound._paste_text(PLAIN_PASTE, None)
    assert unbound.clip == ["안녕하세요"] and unbound.failures == []


def test_앞에서_입력받은_창이_없으면_맞댈_것이_없어_그대로_간다(unbound, monkeypatch):
    _Screen(front=200).install(monkeypatch)
    unbound._paste_text(SECRET_PASTE, None)
    assert len(unbound.clip) == 1 and unbound.failures == []


def test_바탕화면을_누른_것은_입력받은_창으로_치지_않는다(unbound, monkeypatch):
    screen = _Screen(front=100)
    screen.install(monkeypatch)
    unbound._guard_bound_input((10, 10))          # ERP를 눌렀다가
    screen.front = screen.at_point = 300
    unbound._guard_bound_input((5, 5))            # 바탕화면 바로가기를 누르고
    screen.front = 200                            # 새로 뜬 프로그램(여기선 다른 프로그램)에 넣는다
    unbound._paste_text(SECRET_PASTE, None)
    assert len(unbound.clip) == 1 and unbound.failures == []


def test_창_다루기_앞으로는_그_창을_입력받을_창으로_적는다(unbound, monkeypatch):
    _Screen(front=200).install(monkeypatch)
    unbound._note_last_input_window(seen=100)
    assert unbound._last_input_window == (100, "erp.exe")


def test_맨_앞_창을_못_읽으면_비밀값은_붙여넣지_않는다(unbound, monkeypatch):
    _Screen(front=100).install(monkeypatch)
    unbound._guard_bound_input((10, 10))

    def broken():
        raise OSError("읽기 실패")
    monkeypatch.setattr(window_utils, "foreground_window", broken)
    with pytest.raises(MacroTriggerException):
        unbound._paste_text(SECRET_PASTE, None)
    assert unbound.clip == []
    assert unbound.failures[-1][0] == "secret_target_not_front"


def test_묶은_사이클도_창_확인이_실패하면_비밀값만_멈춘다(engine, monkeypatch):
    _Screen(front=100).install(monkeypatch)
    monkeypatch.setattr(engine, "_save_user_clipboard", lambda: None)
    monkeypatch.setattr(window_utils, "window_process_name", lambda hwnd: PROGRAMS.get(hwnd, ""))

    def broken():
        raise OSError("읽기 실패")
    monkeypatch.setattr(window_utils, "foreground_window", broken)
    engine._paste_text(PLAIN_PASTE, None)          # 보통 글은 예전처럼 간다(확인 실패 = 막을 근거 없음)
    with pytest.raises(MacroTriggerException):
        engine._paste_text(SECRET_PASTE, None)
    assert engine.clip == ["안녕하세요"]


def test_배경_입력과_리허설은_보지_않는다(unbound, monkeypatch):
    _Screen(front=200).install(monkeypatch)
    unbound._last_input_window = (100, "erp.exe")
    sent = []
    monkeypatch.setattr(window_utils, "send_background_key", lambda *a: sent.append(a) or True)
    unbound._paste_text(SECRET_PASTE, (100, 0, 0))
    unbound.dry_run = True
    unbound._guard_secret_paste()
    assert unbound.failures == [] and len(unbound.clip) == 1
