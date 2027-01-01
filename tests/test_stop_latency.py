# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""정지를 누르면 **바로** 멈추는가.

예전에는 정지를 눌러도 0.5초쯤 더 돌다가 멈췄다. 원인은 두 가지였다.
  1. 정지가 플로팅 바 창부터 닫았다. 그 창을 닫는 데 0.1~0.2초가 걸리고(WebView2 창 정리),
     그동안 is_running이 아직 켜져 있어 매크로가 계속 클릭했다.
  2. 드래그 액션이 pyautogui.dragTo(duration=0.5)를 썼다. 그 호출은 끝날 때까지 안 돌아와서,
     끄는 도중 정지를 누르면 0.5초를 다 채운 뒤에야 멈췄다.
실제 마우스는 움직이지 않는다 - 입력은 가짜로 바꿔 시각만 기록한다.
"""
import threading
import time

import macro_core


class _FakeGui:
    def __init__(self):
        self.events = []

    def moveTo(self, *a, **k):
        self.events.append(("move", time.perf_counter()))

    def mouseDown(self, *a, **k):
        self.events.append(("down", time.perf_counter()))

    def mouseUp(self, *a, **k):
        self.events.append(("up", time.perf_counter()))

    def dragTo(self, *a, **k):
        raise AssertionError("dragTo는 중간에 정지할 수 없어 사용하지 않습니다")


def test_정지는_플로팅_바를_닫기_전에_매크로부터_멈춘다():
    engine = macro_core.MacroEngine(update_status_callback=lambda _m: None)
    engine.is_running = True
    seen = []

    def slow_hide():
        seen.append(engine.is_running)
        time.sleep(0.2)                    # 실제 플로팅 바 창을 닫는 데 걸리는 시간
    engine.overlay_hide_callback = slow_hide
    engine.stop_macro()
    assert seen == [False], "플로팅 바를 닫는 동안에도 매크로가 실행되고 있었습니다"


def test_드래그는_도중에_정지하면_바로_멈추고_버튼을_놓는다():
    fake = _FakeGui()
    real = macro_core.pyautogui
    macro_core.pyautogui = fake
    try:
        engine = macro_core.MacroEngine(update_status_callback=lambda _m: None)
        engine.is_running = True
        threading.Timer(0.1, lambda: setattr(engine, "is_running", False)).start()
        t0 = time.perf_counter()
        engine._drag_interruptible((0, 0), (300, 0), 0.5)
        took = time.perf_counter() - t0
    finally:
        macro_core.pyautogui = real
    assert took < 0.2, f"정지하고도 {took:.2f}초 더 끌었습니다"
    kinds = [k for k, _ in fake.events]
    assert kinds[0] == "move" and kinds[1] == "down" and kinds[-1] == "up", kinds
    assert kinds.count("up") == 1


def test_드래그는_끝까지_가면_끝점에서_놓는다():
    fake = _FakeGui()
    moves = []
    fake.moveTo = lambda *a, **k: moves.append(a)
    real = macro_core.pyautogui
    macro_core.pyautogui = fake
    try:
        engine = macro_core.MacroEngine(update_status_callback=lambda _m: None)
        engine.is_running = True
        t0 = time.perf_counter()
        engine._drag_interruptible((10, 20), (110, 220), 0.15)
        took = time.perf_counter() - t0
    finally:
        macro_core.pyautogui = real
    assert 0.14 <= took < 0.4, took
    assert moves[0] == (10, 20) and moves[-1] == (110, 220), (moves[0], moves[-1])
    assert len(moves) > 3, "한 번에 순간이동하지 않고 조금씩 움직여야 합니다"
    assert [k for k, _ in fake.events][-1] == "up"


def test_드래그_액션은_멈출_수_있는_드래그를_쓴다():
    import inspect
    source = inspect.getsource(macro_core.MacroEngine._execute_single_action)
    assert "self._drag_interruptible(" in source
    assert "pyautogui.dragTo(" not in source


def _slow_trigger_engine(check_seconds, background):
    """조건 확인 한 번에 check_seconds가 걸리는 매크로(전체 화면 글자 읽기처럼). 입력은 없다."""
    engine = macro_core.MacroEngine(update_status_callback=lambda _m: None)
    engine.actions = {"t": {"id": "t", "name": "틱", "type": "text_edit", "op": "trim",
                            "source_text": "a", "var_name": "v"}}
    engine.action_order = ["t"]
    engine.cycles = [{"name": "c", "loop_mode": "once", "actions": [
        {"action_id": "t", "interval": 0.05, "interval_unit": "s", "loop_mode": "once"}]}]
    engine.conditions = [{"name": "텍스트", "cond_type": "text", "text": "HP",
                          "search_regions": [[0, 0, 10, 10]]}]
    trigger = {"type": "trigger", "condition_index": 0, "is_background": background,
               "after_trigger": "resume", "timeout": 30, "not_detected_action": "resume"}
    engine.global_sequence = ([{"type": "cycle", "cycle_index": 0, "interval": 0,
                                "loop_mode": "once", "loop_count": 1}, trigger] if background
                              else [trigger])
    engine.global_loop_mode = "infinite"
    engine.use_antiban = False
    engine._log_and_notify = lambda *a, **k: None
    engine._capture_for_conditions = lambda *a, **k: (None, None, (0, 0))
    checks = []

    def slow_check(*_a, **_k):
        checks.append(time.perf_counter())
        time.sleep(check_seconds)
        return True                    # 확인이 끝나면 "찾았다" - 정지 뒤라면 버려야 한다
    engine._evaluate_single_condition = slow_check
    calls = []
    engine.on_stop_callback = lambda: calls.append(bool(getattr(engine, "stop_already_shown", False)))
    return engine, checks, calls


def test_조건_확인_도중_정지해도_화면은_곧바로_정지됨이_된다():
    engine, checks, calls = _slow_trigger_engine(1.0, background=False)
    assert engine.start_macro() is True
    deadline = time.time() + 3
    while not checks and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.1)                     # 확인 한가운데
    t0 = time.perf_counter()
    engine.stop_macro()
    took = time.perf_counter() - t0
    assert took < 0.5, f"정지가 조건 확인이 끝나기를 {took:.2f}초 대기했습니다"
    assert calls == [False], "정지하자마자 본 창 복원(정지 콜백)이 불려야 합니다"
    engine.macro_thread.join(3)
    assert not engine.macro_thread.is_alive()
    assert calls == [False, True], "스레드가 끝날 때는 창을 다시 끌어오지 않게 알려야 합니다"
    assert engine.start_macro() is True, "정지가 다 끝난 뒤에는 다시 시작할 수 있어야 합니다"
    engine.stop_macro()
    engine.macro_thread.join(3)


def test_정지_뒤에_끝난_배경_확인은_결과를_버린다():
    engine, checks, _calls = _slow_trigger_engine(0.6, background=True)
    assert engine.start_macro() is True
    deadline = time.time() + 3
    while not checks and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.05)
    t0 = time.perf_counter()
    engine.stop_macro()
    assert time.perf_counter() - t0 < 0.5
    engine.condition_states.clear()     # 다음 실행이 막 시작해 상태를 비운 순간이라고 치자
    engine.condition_thread.join(3)
    assert engine.condition_states == {}, "정지 뒤에 끝난 확인이 다음 실행의 상태를 덮어썼습니다"
    assert engine.triggered_condition is None


def test_사람처럼_켜도_녹화의_지점_사이_간격은_늘리지_않는다():
    """'매번 조금씩 다르게'가 지점마다 0~0.2초를 붙여, 지점 100개짜리 녹화가 두 배 느리게
    재생됐다(할 일 목록 5번 "녹화보다 훨씬 느리게 동작"). 액션 끝의 대기에만 붙어야 한다."""
    fake = _FakeGui()
    real = macro_core.pyautogui
    macro_core.pyautogui = fake
    try:
        engine = macro_core.MacroEngine(update_status_callback=lambda _m: None)
        engine.is_running = True
        engine.use_antiban = True
        engine.stop_on_user_input = False
        engine._log_and_notify = lambda *a, **k: None
        engine._check_global_duration = lambda: None
        engine._resolve_background_context = lambda _a: None
        engine._warn_if_input_blocked = lambda *a, **k: None
        engine._warn_if_coords_offscreen = lambda *a, **k: None
        engine._perform_click = lambda *a, **k: fake.events.append(("click", time.perf_counter()))
        points = 30
        action = {"type": "record", "name": "녹화", "coords": [[10, 10]] * points,
                  "buttons": ["move"] * points, "intervals": [0.01] * points,
                  "interval_units": ["s"] * points, "durations": [0] * points,
                  "interval": 0, "interval_unit": "s", "loop_mode": "once"}
        t0 = time.perf_counter()
        engine._execute_single_action(action)
        took = time.perf_counter() - t0
    finally:
        macro_core.pyautogui = real
    # 녹화 간격 합 0.3초 + 액션 끝 대기의 흔들기(최대 0.2초). 예전에는 평균 3.3초였다.
    assert took < 0.8, f"녹화 {points}개 지점(간격 합 0.3초)을 {took:.2f}초에 재생했습니다"
