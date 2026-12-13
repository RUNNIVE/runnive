# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""대상 프로그램이 **관리자 권한이라 Windows가 입력을 막을 때** 이유를 말해주는가.

Windows는 낮은 권한 프로그램이 관리자 권한 프로그램에 클릭·키 입력을 보내는 것을 **조용히** 막는다
(UIPI). 매크로는 성공한 것처럼 흘러가는데 대상에는 아무 일도 일어나지 않아서, 사용자는 좌표를 다시
찍는 헛수고를 한다. 압축본은 Ornel을 관리자 권한으로 켜서 피할 수 있었지만, 마이크로소프트 스토어판은
그 방법이 없다. 그래서 입력을 보내기 전에 막힐 창인지 알아내 알린다.

알아내는 방법(window_utils.input_blocked_by_privilege)은 실제 PC에서 쟀다: 관리자 권한 작업 관리자는
거절, 일반 창 10개는 통과. 여기서는 그 판단을 바꿔 끼워 "알림이 제대로 나가는가"를 본다.
진짜 마우스·키보드는 쓰지 않는다.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import macro_core
import window_utils
from macro_core import MacroEngine


class _FakeWindows:
    """창 알아내기만 흉내낸다. blocked_hwnds에 든 창이 관리자 권한 창이다."""

    def __init__(self, blocked_hwnds=(), at_point=100, foreground=200, names=None, explode=False):
        self.blocked = set(blocked_hwnds)
        self.at_point = at_point
        self.foreground = foreground
        self.names = names or {100: "game.exe", 200: "erp.exe", 300: "bound.exe"}
        self.explode = explode
        self.probes = []

    def window_from_point(self, x, y):
        return self.at_point

    def foreground_window(self):
        return self.foreground

    def input_blocked_by_privilege(self, hwnd):
        if self.explode:
            raise OSError("probe failed")
        self.probes.append(hwnd)
        return hwnd in self.blocked

    def window_process_name(self, hwnd):
        return self.names.get(hwnd, "")


def _check(action, windows, coords=((10, 20),), bg=None, store=False, engine=None):
    said = []
    engine = engine or MacroEngine(update_status_callback=said.append)
    if engine.update_status is None:
        engine.update_status = said.append
    saved = macro_core.window_utils
    import app_identity
    saved_pkg = app_identity.package_full_name
    macro_core.window_utils = windows
    app_identity.package_full_name = (lambda: "Ornel_1.0.0.0_x64__abc") if store else (lambda: None)
    try:
        engine._warn_if_input_blocked(action, list(coords), bg)
    finally:
        macro_core.window_utils = saved
        app_identity.package_full_name = saved_pkg
    return said, engine


def _blocked_notes(said):
    return [s for s in said if "관리자 권한" in s]


def test_좌표를_누르는_액션은_그_자리의_창이_막히면_알린다():
    said, _ = _check({"type": "single", "name": "시작 버튼"}, _FakeWindows(blocked_hwnds=[100]))
    notes = _blocked_notes(said)
    assert len(notes) == 1, said
    assert "game.exe" in notes[0] and "시작 버튼" in notes[0], notes[0]


def test_막히지_않는_창이면_아무_말도_안_한다():
    said, _ = _check({"type": "single", "name": "x"}, _FakeWindows(blocked_hwnds=[]))
    assert not _blocked_notes(said), said


def test_키보드_액션은_맨_앞_창을_본다():
    """키 입력은 좌표가 아니라 맨 앞 창에 들어간다."""
    windows = _FakeWindows(blocked_hwnds=[200])
    said, _ = _check({"type": "paste", "name": "주문번호 넣기"}, windows, coords=())
    assert windows.probes == [200], windows.probes
    assert "erp.exe" in _blocked_notes(said)[0]


def test_배경_입력은_보낼_창을_본다():
    windows = _FakeWindows(blocked_hwnds=[300])
    said, _ = _check({"type": "single", "name": "x", "input_mode": "background"}, windows, bg=(300, 0, 0))
    assert windows.probes == [300], windows.probes
    assert _blocked_notes(said)


def test_스토어판은_Ornel을_관리자로_켜라고_하지_않는다():
    """스토어판은 관리자 권한으로 켤 수 없다. 못 하는 방법을 안내하면 사용자는 거기서 막힌다."""
    said, _ = _check({"type": "single", "name": "x"}, _FakeWindows(blocked_hwnds=[100]), store=True)
    note = _blocked_notes(said)[0]
    assert "RUNNIVE도 관리자 권한으로" not in note and "스토어판" in note, note
    said, _ = _check({"type": "single", "name": "x"}, _FakeWindows(blocked_hwnds=[100]), store=False)
    assert "RUNNIVE도 관리자 권한으로" in _blocked_notes(said)[0]


def test_같은_프로그램은_실행마다_한_번만_알리고_같은_창을_연달아_묻지_않는다():
    """액션은 1초에도 수십 번 돈다. 매번 알리면 도배, 매번 물으면 대상 창에 신호가 쌓인다."""
    windows = _FakeWindows(blocked_hwnds=[100])
    said, engine = _check({"type": "single", "name": "a"}, windows)
    for _ in range(20):
        _check({"type": "single", "name": "a"}, windows, engine=engine)
    assert len(_blocked_notes(said)) == 1, said
    assert windows.probes == [100], windows.probes


def test_알아내다_실패해도_매크로를_멈추거나_헛경고를_띄우지_않는다():
    said, _ = _check({"type": "single", "name": "x"}, _FakeWindows(explode=True))
    assert not _blocked_notes(said), said


def test_입력과_상관없는_액션은_묻지_않는다():
    windows = _FakeWindows(blocked_hwnds=[100, 200])
    _check({"type": "wait", "name": "x"}, windows)
    assert windows.probes == []


def test_액션을_실행하면_실제로_이_검사를_거친다():
    """검사 함수만 있고 실행 경로에서 안 부르면 없는 것과 같다."""
    import pyautogui
    windows = _FakeWindows(blocked_hwnds=[100])
    said = []
    engine = MacroEngine(update_status_callback=said.append)
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *a, **k: None
    saved = (macro_core.window_utils, macro_core.pyautogui)

    class _NoMouse:
        def click(self, *a, **k):
            pass

        def __getattr__(self, name):
            return getattr(pyautogui, name)
    for name in ("send_background_click",):
        setattr(windows, name, lambda *a, **k: None)
    macro_core.window_utils = windows
    macro_core.pyautogui = _NoMouse()
    try:
        engine._execute_single_action({"type": "single", "name": "시작 버튼", "coords": [[10, 20]]})
    finally:
        macro_core.window_utils, macro_core.pyautogui = saved
    assert _blocked_notes(said), said


# ── 진짜 Windows에 물어보기 ───────────────────────────────────────────────
def test_진짜_판단이_일반_창과_없는_창을_막혔다고_하지_않는다():
    """관리자 권한 창은 시험에서 띄울 수 없다(띄우려면 사용자 승인이 필요하다). 적어도 멀쩡한 창을
    막혔다고 잘못 말하지 않는지는 진짜 API로 본다 - 헛경고는 경고를 무시하는 버릇을 만든다."""
    shell = window_utils.user32.GetShellWindow() if hasattr(window_utils.user32, "GetShellWindow") else 0
    if shell:
        assert window_utils.input_blocked_by_privilege(shell) is False
    assert window_utils.input_blocked_by_privilege(0) is False
    assert window_utils.input_blocked_by_privilege(0x7FFFFFF0) is False   # 없는 창
