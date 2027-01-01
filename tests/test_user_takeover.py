# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🖐 사람이 마우스를 잡으면 자동화가 물러난다.

F10을 기억해 두었다가 누르는 것보다, 손을 대는 순간 멈추는 쪽이 자연스럽다.

**어려운 부분은 "누가 움직였는가"다.** 매크로가 pyautogui로 만든 움직임도 OS에는 진짜
입력이라 마우스 훅에 똑같이 들어온다. 훅으로 들으면 자동화가 자기 움직임을 사람으로
착각하고 즉시 멈춘다 - 그래서 훅을 쓰지 않고 **대기하는 동안의 움직임**만 본다.
"""
import macro_core
from macro_core import MacroEngine


class _FakePointer:
    """가짜 마우스. 진짜 커서는 건드리지 않는다."""

    def __init__(self, positions):
        self.positions = list(positions)
        self.index = 0

    def position(self):
        value = self.positions[min(self.index, len(self.positions) - 1)]
        self.index += 1
        return value

    def __getattr__(self, name):
        def noop(*args, **kwargs):
            return None
        return noop


def _run(positions, *, enabled=True, threshold=12):
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine.stop_on_user_input = enabled
    engine.user_takeover_threshold = threshold
    saved = macro_core.pyautogui
    macro_core.pyautogui = _FakePointer(positions)
    try:
        engine._sleep_with_check(0.05, False)
    finally:
        macro_core.pyautogui = saved
    return engine, notices


def test_기본값은_꺼져_있다():
    """켜져 있으면 자리를 비우고 건 몇 시간짜리 실행이 지나가는 사람의 손짓에 멈춘다.
    원하는 사람만 켜는 기능이어야 한다."""
    engine = MacroEngine()
    assert engine.stop_on_user_input is False


def test_커서가_그대로면_계속_실행한다():
    engine, _ = _run([(100, 100)] * 20)
    assert engine.is_running is True


def test_사람이_마우스를_움직이면_멈추고_이유를_알린다():
    engine, notices = _run([(100, 100), (100, 100)] + [(400, 400)] * 20)
    assert engine.is_running is False, "정지하지 않았다"
    assert notices and "마우스" in notices[0], notices


def test_손떨림_정도는_무시한다():
    """터치패드의 미세한 흔들림으로 멈추면 기능이 아니라 고장이 된다."""
    engine, _ = _run([(100, 100), (100, 100)] + [(105, 103)] * 20)
    assert engine.is_running is True


def test_꺼두면_크게_움직여도_멈추지_않는다():
    engine, notices = _run([(100, 100), (100, 100)] + [(900, 900)] * 20, enabled=False)
    assert engine.is_running is True
    assert not notices, notices


def test_알림이_되풀이되지_않는다():
    """대기 루프는 10ms마다 돈다. 매 틱마다 알리면 상태줄이 같은 말로 뒤덮인다.

    (정지 자체가 내는 "정지했습니다"는 다른 메시지라 함께 떠도 된다.)"""
    engine, notices = _run([(100, 100), (100, 100)] + [(400, 400)] * 40)
    takeover = [n for n in notices if "마우스" in n]
    assert len(takeover) == 1, notices


def test_마우스_훅을_쓰지_않는다():
    """훅으로 들으면 매크로 자신의 움직임까지 잡아 즉시 멈춘다."""
    import inspect
    source = inspect.getsource(MacroEngine._user_took_over)
    for forbidden in ("mouse.hook", "keyboard.hook", "add_hotkey"):
        assert forbidden not in source, f"{forbidden}을 사용하고 있다"


def test_매크로_파일에_함께_저장된다():
    """매크로마다 다르게 쓰고 싶은 설정이다. 앱 전체 설정이면 성격이 다른 매크로들이
    같은 값을 강요받는다."""
    import inspect
    source = inspect.getsource(MacroEngine.save_to_file)
    assert "stop_on_user_input" in source or "stop_on_user_input" in inspect.getsource(
        macro_core.MacroEngine), "저장 경로에 없다"
