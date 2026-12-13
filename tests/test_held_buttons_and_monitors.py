# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""누른 버튼·백그라운드 감시의 상호작용.

  - 마우스 버튼을 누른 채인 동안(끌기·녹화 누름)은 백그라운드 트리거를 미뤘다가 놓은 직후에 처리한다
    (예전엔 끌기 도중 '팝업 닫기'가 끼어들어 그 클릭이 끌기가 됐다).
  - 버튼은 정지·오류·모서리 비상 정지가 걸려 있어도 반드시 놓는다.
  - '조건 기다리기' 같은 앞 대기 중에도 백그라운드 감시를 처리한다(예전엔 액션 사이 대기에서만).
  - '마우스 잡으면 멈추기'가 트리거가 옮긴 커서를 사람으로 오인하지 않는다.
"""
import ctypes

import pytest

import macro_core
from macro_core import MacroEngine


@pytest.fixture
def eng(monkeypatch):
    e = MacroEngine()
    e.is_running = True
    e.update_status = lambda m: None
    handled = []
    monkeypatch.setattr(e, "_fire_trigger_alert", lambda *a, **k: None)
    monkeypatch.setattr(e, "_execute_trigger_target", lambda cfg: handled.append(cfg["name"]))
    monkeypatch.setattr(e, "_apply_trigger_directive", lambda cfg, d, **k: None)
    ups = []
    monkeypatch.setattr(macro_core.pyautogui, "mouseUp", lambda *a, **k: ups.append(k.get("button", "left")))
    e.handled, e.ups = handled, ups
    return e


def test_누른_동안은_트리거를_미뤘다가_놓은_뒤_처리한다(eng):
    with eng._holding_button("left"):
        eng.triggered_condition = {"name": "팝업 닫기"}
        assert eng._check_and_handle_trigger() is False
        assert eng.handled == []
    assert eng.handled == ["팝업 닫기"] and eng.ups == ["left"]


def test_정지해도_버튼을_놓는다(eng):
    with pytest.raises(RuntimeError):
        with eng._holding_button("right"):
            raise RuntimeError("정지")
    assert eng.ups == ["right"] and eng._held_buttons == {}


def test_모서리_비상_정지가_걸려도_Windows에_직접_놓는다(eng, monkeypatch):
    def failsafe(*a, **k):
        raise macro_core.pyautogui.FailSafeException("corner")
    monkeypatch.setattr(macro_core.pyautogui, "mouseUp", failsafe)
    direct = []
    monkeypatch.setattr(ctypes.windll.user32, "mouse_event", lambda *a: direct.append(a[0]))
    eng._mouse_up_safely("left")
    assert direct == [0x0004]


def test_정리할_때_눌린_버튼도_놓는다(eng):
    eng._held_buttons["left"] = 1
    eng._release_held_inputs()
    assert eng.ups == ["left"] and eng._held_buttons == {}


def test_조건_기다리기_중에도_감시를_처리한다(eng):
    eng.triggered_condition = {"name": "오류 팝업"}
    eng._interruptible_poll_sleep(0.05)
    assert eng.handled == ["오류 팝업"]


def test_트리거가_옮긴_커서는_사람이_아니다(eng, monkeypatch):
    eng.stop_on_user_input = True
    pointer = [(100, 100)]
    monkeypatch.setattr(eng, "_pointer_now", lambda: pointer[0])
    stopped = []
    monkeypatch.setattr(eng, "stop_macro", lambda: stopped.append(True))

    def target(cfg):
        pointer[0] = (700, 400)                    # 트리거가 팝업 닫기를 누르며 커서를 옮겼다
        eng.handled.append(cfg["name"])
    monkeypatch.setattr(eng, "_execute_trigger_target", target)
    eng.triggered_condition = {"name": "팝업 닫기"}
    eng._sleep_with_check(0.15, False)
    assert eng.handled == ["팝업 닫기"] and stopped == []
