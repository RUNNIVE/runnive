# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""저장된 액션 하나가 **실제 입력 명령으로 어떻게 번역되는가**.

여기가 시험의 빈칸이었다. 다른 시험들은 전부 `_execute_single_action`을 통째로 가짜로
바꿔서 "순서대로 불렸는가"만 봤다. 그래서 그 함수 **안에서** 좌표를 잘못 계산하거나
버튼을 바꿔 보내도 358개가 전부 통과했다. 매크로가 조용히 엉뚱한 곳을 누르는 고장은
바로 여기서 난다 - 오류도 안 나고 로그도 정상으로 보인다.

**진짜 마우스는 움직이지 않는다.** pyautogui/keyboard/window_utils 자리에 "무엇을 보내려
했는지 받아적기만 하는 가짜"를 끼우고, 받아적힌 것을 확인한다.
"""
import macro_core
from macro_core import MacroEngine


class _Recorder:
    """부른 이름과 인자를 순서대로 적어두기만 한다."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return None
        return record

    def names(self):
        return [name for name, _, _ in self.calls]

    def only(self, name):
        return [(a, k) for n, a, k in self.calls if n == name]


class _FakeClipboard:
    def __init__(self):
        self.value = ""

    def copy(self, text):
        self.value = text

    def paste(self):
        return self.value


def _engine(**attrs):
    engine = MacroEngine()
    engine.is_running = True
    engine.use_antiban = False
    for key, value in attrs.items():
        setattr(engine, key, value)
    return engine


def _run(action, engine=None, **attrs):
    """가짜 입력 장치를 끼우고 액션 하나를 실행한 뒤, 받아적힌 것을 돌려준다."""
    engine = engine or _engine(**attrs)
    mouse, key_board, window = _Recorder(), _Recorder(), _Recorder()
    clipboard = _FakeClipboard()
    saved = (macro_core.pyautogui, macro_core.keyboard,
             getattr(macro_core, "window_utils", None))
    saved_clip = getattr(macro_core, "pyperclip", None)
    macro_core.pyautogui = mouse
    macro_core.keyboard = key_board
    macro_core.window_utils = window
    if saved_clip is not None:
        macro_core.pyperclip = clipboard
    # 기다리는 시간은 이 시험의 관심사가 아니다. 안 끄면 시험이 몇 초씩 멈춘다.
    engine._sleep_with_check = lambda *args, **kwargs: None
    try:
        engine._execute_single_action(action)
    finally:
        macro_core.pyautogui, macro_core.keyboard = saved[0], saved[1]
        if saved[2] is not None:
            macro_core.window_utils = saved[2]
        if saved_clip is not None:
            macro_core.pyperclip = saved_clip
    return mouse, key_board, window, clipboard


# ── 클릭 ──────────────────────────────────────────────────────────────────────

def test_좌클릭은_저장된_좌표를_그대로_누른다():
    mouse, _, _, _ = _run({"type": "single", "coords": [(640, 480)]})
    assert mouse.only("click") == [((), {"x": 640, "y": 480, "button": "left"})], mouse.calls


def _recording_clock(monkeypatch, engine):
    clock = 0.0
    real_time = macro_core.time

    class SyntheticTime:
        def __getattr__(self, name):
            return getattr(real_time, name)

        def sleep(self, seconds):
            nonlocal clock
            clock += seconds

    monkeypatch.setattr(macro_core, "time", SyntheticTime())
    monkeypatch.setattr(engine, "_now", lambda: clock)
    return lambda: clock


def test_simple_split_drag_replays_the_intermediate_points_at_the_saved_speed(monkeypatch):
    engine = _engine()
    stroke = [(10, 20), (80, 5), (60, 60)]
    source = engine._create_action_entry("record", [stroke[0], stroke[-1]])
    engine.actions[source].update({
        "buttons": ["drag", "drag_end"], "durations": [125, 0], "paths": [stroke, None],
        "intervals": [0.02, 1.2], "interval_units": ["s", "s"], "playback_speed": 2,
    })
    engine.cycles = [{"actions": [engine._make_cycle_step(source)]}]
    assert engine.split_record_action_simple(0, 0)
    step, = engine.cycles[0]["actions"]
    action = engine.actions[step["action_id"]]
    assert step["interval"] == 0.6
    assert action["intervals"] == [0.02, 0.0]

    elapsed = _recording_clock(monkeypatch, engine)
    mouse, _, _, _ = _run(action, engine=engine)

    assert [args for args, _ in mouse.only("moveTo")] == stroke
    assert len(mouse.only("mouseDown")) == len(mouse.only("mouseUp")) == 1
    assert 0.0625 <= elapsed() < 0.065


def test_pathless_recorded_drag_reaches_its_saved_endpoint_before_releasing(monkeypatch):
    engine = _engine(_virtual_screen_rect=lambda: (0, 0, 400, 300))
    elapsed = _recording_clock(monkeypatch, engine)
    action = {
        "type": "record", "coords": [(115, 120), (155, 178)], "buttons": ["drag", "drag_end"],
        "durations": [80, 0], "intervals": [0, 0],
    }

    mouse, _, _, _ = _run(action, engine=engine)

    assert mouse.only("moveTo")[-1:] == [((155, 178), {})]
    assert mouse.names().index("mouseDown") < mouse.names().index("mouseUp")
    assert mouse.names()[-2:] == ["moveTo", "mouseUp"]
    assert 0.08 <= elapsed() < 0.083


def test_pathless_recorded_background_drag_sends_both_saved_client_endpoints():
    engine = _engine(_current_bound_hwnd=1234, _current_bound_window_rect=(100, 100, 400, 300))
    action = {
        "type": "record", "coord_space": "relative", "input_mode": "background",
        "coords": [(15, 20), (55, 78)], "buttons": ["drag", "drag_end"],
        "paths": [[], None], "intervals": [0, 0],
    }

    mouse, _, window, _ = _run(action, engine=engine)

    assert not mouse.calls
    assert window.only("send_background_drag") == [((1234, (15, 20), (55, 78)), {})]


def test_simple_split_preserves_raw_key_taps_and_applies_ime_only_before_the_first_key():
    engine = _engine()
    aid = engine._create_action_entry("record", [(1, 2), (1, 2), (1, 2)])
    engine.actions[aid].update({
        "buttons": ["left", "key_tap", "key_tap"], "keys": ["", "a", "b"],
        "durations": [80, 64, 75], "intervals": [0.2, 0.4, 0.6], "interval_units": ["s"] * 3,
        "ime_hangul": True, "keyboard_layout": "ko",
    })
    engine.cycles = [{"actions": [engine._make_cycle_step(aid)]}]

    assert engine.split_record_action_simple(0, 0)["step_count"] == 3
    _, first_step, second_step = engine.cycles[0]["actions"]
    first, second = (engine.actions[step["action_id"]] for step in (first_step, second_step))
    assert first["buttons"] == second["buttons"] == ["key_tap"]
    assert first["durations"] == [64] and second["durations"] == [75]
    assert first_step["interval"] == 0.4 and second_step["interval"] == 0.6
    assert first["ime_hangul"] is True and first["keyboard_layout"] == "ko"
    assert "ime_hangul" not in second and "keyboard_layout" not in second

    for step, key in zip((first, second), ("a", "b")):
        _, keys, _, _ = _run(step, engine=engine)
        assert keys.only("press") == [((key,), {})]
        assert keys.only("release") == [((key,), {})]
        assert not keys.only("write")


def test_advanced_split_keeps_recorded_key_input_and_applies_the_initial_keyboard_state_once(monkeypatch):
    engine = _engine()
    aid = engine._create_action_entry("record", [(1, 2)] * 4)
    engine.actions[aid].update({
        "buttons": ["left", "key_tap", "key_tap", "key_tap"], "keys": ["", "a", "a", "!"],
        "durations": [80, 64, 75, 42], "intervals": [0.2, 0.4, 0.4, 0.6],
        "ime_hangul": True, "keyboard_layout": "ko",
    })
    engine.cycles = [{"actions": [{**engine._make_cycle_step(aid), "interval": 0}]}]

    assert engine.split_record_action(0, 0)["group_count"] == 3
    steps = [step for step in engine.cycles[0]["actions"] if "action_id" in step]
    first, second = (engine.actions[step["action_id"]] for step in steps[1:])
    assert first["type"] == second["type"] == "key_down"

    ime, layouts = [], []
    monkeypatch.setattr(engine, "_match_recorded_ime", lambda action: ime.append(action.get("ime_hangul")))
    monkeypatch.setattr(engine, "_note_layout_change", lambda action: layouts.append(action.get("keyboard_layout")))
    for action, step, key, count in ((first, steps[1], "a", 2), (second, steps[2], "!", 1)):
        _, sent, _, _ = _run({**action, **step}, engine=engine)
        assert sent.only("press_and_release") == [((key,), {})] * count
        assert not sent.only("write")
    assert ime == [True] and layouts == ["ko"]
    _, manual, _, _ = _run({"type": "key_down", "key": "!"})
    assert manual.only("write") == [(("!",), {"exact": True})]

    from script_format import generate_script, parse_script

    restored = parse_script(generate_script(engine.macro_data_dict()))
    restored_first = next(action for action in restored["actions"].values() if action["name"] == first["name"])
    restored_second = next(action for action in restored["actions"].values() if action["name"] == second["name"])
    assert restored_first["ime_hangul"] is True
    assert restored_first["recorded_key_input"] is True and restored_second["recorded_key_input"] is True


def test_recorded_scroll_moves_to_the_saved_monitor_point_before_sending_one_notch():
    engine = _engine(_virtual_screen_rect=lambda: (-900, 0, 1200, 800))
    action = {
        "type": "record", "coords": [(-150, 80)], "buttons": ["scroll_down"], "intervals": [0],
    }
    mouse, _, _, _ = _run(action, engine=engine)
    assert mouse.only("moveTo") == [((-150, 80), {})]
    assert mouse.only("scroll") == [((-120,), {})]
    assert mouse.names().index("moveTo") < mouse.names().index("scroll")


def test_single_scroll_splits_reuse_recorded_wheel_playback():
    for method in ("split_record_action", "split_record_action_simple"):
        engine = _engine(_virtual_screen_rect=lambda: (-900, 0, 1200, 800))
        aid = engine._create_action_entry("record", [(-150, 80)])
        engine.actions[aid].update({
            "buttons": ["scroll_up"], "intervals": [0.4], "interval_units": ["s"],
            "playback_speed": 2,
        })
        engine.cycles = [{"actions": [{**engine._make_cycle_step(aid), "interval": 0}]}]
        assert getattr(engine, method)(0, 0)
        step, = [s for s in engine.cycles[0]["actions"] if "action_id" in s]
        child = engine.actions[step["action_id"]]
        assert child["buttons"] == ["scroll_up"]
        assert child["intervals"] == [0.0] and step["interval"] == 0.2
        mouse, _, _, _ = _run(child, engine=engine)
        assert mouse.only("moveTo") == [((-150, 80), {})]
        assert mouse.only("scroll") == [((120,), {})]


def test_replay_checks_the_picture_for_the_current_click_even_at_identical_coordinates(monkeypatch):
    engine = _engine(_virtual_screen_rect=lambda: (0, 0, 1200, 800))
    heard = []
    action = {
        "type": "record", "coords": [(100, 80)] * 3, "buttons": ["left"] * 3,
        "intervals": [0, 0, 0], "durations": [0, 0, 0],
        "click_snap_slots": ["slot:0", None, "slot:2"],
        "click_snaps": {"slot:0": "first", "slot:2": "third"},
    }

    def verify(source, point, button, x, y, *, slot):
        heard.append(engine._recorded_click_picture(source, point, button, slot))
        return x, y

    monkeypatch.setattr(engine, "_verify_recorded_click", verify)
    _run(action, engine=engine)
    assert heard == ["first", None, "third"]


def test_recorded_double_click_reuses_the_selected_input_mode():
    for action_type in ("record", "multi"):
        action = {
            "type": action_type, "coords": [[640, 480]], "buttons": ["double"],
            "durations": [750], "intervals": [0],
        }
        mouse, _, _, _ = _run(action)
        assert mouse.only("doubleClick") == [((), {"x": 640, "y": 480})], mouse.calls
        assert not mouse.only("click")

        engine = _engine(_current_bound_hwnd=1234, _current_bound_window_rect=(100, 50, 900, 700))
        mouse, _, window, _ = _run({**action, "input_mode": "background"}, engine=engine)
        assert window.only("send_background_double_click") == [((1234, 540, 430), {})], window.calls
        assert not mouse.calls, mouse.calls


def test_splitting_recorded_double_click_keeps_the_button_and_count():
    for method in ("split_record_action", "split_record_action_simple"):
        for count in (1, 2):
            engine = _engine()
            action = {
                "id": "record", "name": "Double click", "type": "record",
                "coords": [[640, 480]] * count, "buttons": ["double"] * count,
                "intervals": [0] * count,
            }
            engine.actions["record"] = action
            engine.action_order = ["record"]
            engine.cycles[0]["actions"] = [engine._make_cycle_step("record")]
            assert getattr(engine, method)(0, 0)
            entries = [engine.actions[step["action_id"]] for step in engine.cycles[0]["actions"]
                       if "action_id" in step]
            assert entries
            seen = []
            for entry in entries:
                mouse, _, _, _ = _run(entry, engine=engine)
                assert not mouse.only("click"), (method, count, mouse.calls)
                seen.extend(mouse.only("doubleClick"))
            assert seen == [((), {"x": 640, "y": 480})] * count, (method, count, seen)


def test_splitting_recorded_input_keeps_background_to_the_same_window():
    for method in ("split_record_action", "split_record_action_simple"):
        engine = _engine(_current_bound_hwnd=1234, _current_bound_window_rect=(100, 50, 900, 700))
        engine._create_action_entry("record", [[20, 30]])
        source = engine.action_order[0]
        engine.actions[source].update({
            "coord_space": "relative", "input_mode": "background", "buttons": ["double"],
            "intervals": [0],
        })
        engine.cycles[0]["actions"] = [engine._make_cycle_step(source)]
        assert getattr(engine, method)(0, 0)
        steps = [step for step in engine.cycles[0]["actions"] if "action_id" in step]
        assert len(steps) == 1
        mouse, _, window, _ = _run(engine.actions[steps[0]["action_id"]], engine=engine)
        assert not mouse.calls, (method, mouse.calls)
        assert window.only("send_background_double_click") == [((1234, 20, 30), {})], (method, window.calls)


def test_우클릭과_가운데클릭은_버튼만_다르다():
    for atype, button in (("right", "right"), ("middle", "middle")):
        mouse, _, _, _ = _run({"type": atype, "coords": [(10, 20)]})
        args, kwargs = mouse.only("click")[0]
        assert kwargs["button"] == button, f"{atype} -> {kwargs}"
        assert (kwargs["x"], kwargs["y"]) == (10, 20)


def test_좌표가_없으면_아무것도_누르지_않는다():
    """빈 좌표로 클릭이 나가면 커서가 있던 자리를 누른다 - 어디가 눌릴지 아무도 모른다."""
    mouse, _, _, _ = _run({"type": "single", "coords": []})
    assert mouse.calls == [], mouse.calls


def test_손상된_좌표는_아무것도_누르지_않는다():
    mouse, _, _, _ = _run({"id": "bad", "type": "single", "coords": [[float("inf"), 2]]})
    assert mouse.calls == [], mouse.calls


def test_손상된_녹화_드래그_경로는_마우스를_누르기_전에_중단한다():
    mouse, _, _, _ = _run({
        "id": "bad-record", "type": "record", "coords": [(10, 20)],
        "buttons": ["drag"], "paths": [[[float("inf"), 20]]],
        "durations": [100], "intervals": [0], "interval_units": ["s"],
    })
    assert mouse.calls == [], mouse.calls


# ── 흔들기(antiban) ───────────────────────────────────────────────────────────

def test_흔들기를_끄면_좌표가_한_픽셀도_안_움직인다():
    for _ in range(20):
        mouse, _, _, _ = _run({"type": "single", "coords": [(300, 300)]}, use_antiban=False)
        _, kwargs = mouse.only("click")[0]
        assert (kwargs["x"], kwargs["y"]) == (300, 300), kwargs


def test_흔들기를_켜면_좌표가_5픽셀_안에서만_흔들린다():
    """범위가 넓어지면 버튼 밖을 누른다. 아예 안 흔들리면 기능이 죽은 것이다."""
    seen = set()
    for _ in range(60):
        mouse, _, _, _ = _run({"type": "single", "coords": [(300, 300)]}, use_antiban=True)
        _, kwargs = mouse.only("click")[0]
        assert abs(kwargs["x"] - 300) <= 5 and abs(kwargs["y"] - 300) <= 5, kwargs
        seen.add((kwargs["x"], kwargs["y"]))
    assert len(seen) > 1, "흔들기를 켰는데 좌표가 한 자리에 고정돼 있다"


# ── 배경 입력 ─────────────────────────────────────────────────────────────────

def test_배경입력은_화면좌표를_창_안쪽_좌표로_바꿔_보낸다():
    """(cl, ct)를 빼는 계산이 틀리면 창 안의 엉뚱한 곳을 누른다. 화면에는 아무 일도
    일어나지 않아서 사용자는 원인을 못 찾는다."""
    engine = _engine(_current_bound_hwnd=1234, _current_bound_window_rect=(100, 50, 900, 700))
    _, _, window, _ = _run(
        {"type": "single", "coords": [(640, 480)], "input_mode": "background"}, engine=engine)
    assert window.only("send_background_click"), window.calls
    args, kwargs = window.only("send_background_click")[0]
    assert args[0] == 1234
    assert (args[1], args[2]) == (640 - 100, 480 - 50), args
    assert kwargs.get("button") == "left"


def test_배경입력인데_창이_없으면_실제_커서로_대신_누르지_않는다():
    """조용히 진짜 클릭으로 바꿔치기하면 커서가 튀며 아무 데나 눌린다. 멈추는 게 맞다."""
    engine = _engine(_current_bound_hwnd=None, _current_bound_window_rect=None)
    try:
        mouse, _, window, _ = _run(
            {"type": "single", "coords": [(640, 480)], "input_mode": "background"}, engine=engine)
    except Exception:
        return                      # 예외로 멈추는 것도 정답이다
    assert mouse.calls == [], f"실제 커서로 눌러버렸다: {mouse.calls}"
    assert window.calls == [], window.calls
    assert engine.is_running is False, "멈추지도 않고 그냥 지나갔다"


# ── 창 기준(상대) 좌표 ────────────────────────────────────────────────────────

def test_창기준_좌표는_창_위치를_더해_화면좌표로_바뀐다():
    engine = _engine(_current_bound_window_rect=(200, 100, 1000, 800))
    mouse, _, _, _ = _run(
        {"type": "single", "coords": [(50, 80)], "coord_space": "relative"}, engine=engine)
    _, kwargs = mouse.only("click")[0]
    assert (kwargs["x"], kwargs["y"]) == (250, 180), kwargs


def test_창기준_좌표인데_창이_없으면_화면_왼쪽위를_누르지_않는다():
    """(50, 80)을 그대로 쓰면 화면 맨 왼쪽 위가 눌린다 - 이 기능이 막으려던 바로 그 사고다."""
    engine = _engine(_current_bound_window_rect=None)
    try:
        mouse, _, _, _ = _run(
            {"type": "single", "coords": [(50, 80)], "coord_space": "relative"}, engine=engine)
    except Exception:
        return
    assert mouse.calls == [], f"창도 모르면서 눌렀다: {mouse.calls}"


# ── 스크롤 ────────────────────────────────────────────────────────────────────

def test_위아래_스크롤의_방향이_서로_반대다():
    up, _, _, _ = _run({"type": "scroll_up", "coords": [(500, 500)], "scroll_amount": 3})
    down, _, _, _ = _run({"type": "scroll_down", "coords": [(500, 500)], "scroll_amount": 3})
    up_clicks = up.only("scroll")[0][0][0]
    down_clicks = down.only("scroll")[0][0][0]
    assert up_clicks > 0 > down_clicks, f"위={up_clicks}, 아래={down_clicks}"
    assert abs(up_clicks) == abs(down_clicks), "같은 양이어야 한다"


# ── 키보드 ────────────────────────────────────────────────────────────────────

def test_키_입력은_저장된_키를_그대로_보낸다():
    _, key_board, _, _ = _run({"type": "key_down", "key": "enter"})
    sent = key_board.only("press_and_release")
    assert sent, key_board.calls
    assert sent[0][0][0] == "enter", sent


def test_조합키는_보조키를_앞에_붙여_하나로_보낸다():
    """ctrl과 c를 따로 보내면 복사가 안 된다. 하나의 조합으로 나가야 한다."""
    _, key_board, _, _ = _run({"type": "key_down", "key": "c", "modifiers": ["ctrl"]})
    assert key_board.only("press_and_release")[0][0][0] == "ctrl+c", key_board.calls
    _, key_board, _, _ = _run({"type": "key_down", "key": "s",
                               "modifiers": ["ctrl", "shift"]})
    assert key_board.only("press_and_release")[0][0][0] == "ctrl+shift+s", key_board.calls


def test_배경입력_키는_보조키를_따로_넘긴다():
    """창에 직접 보낼 때는 조합 문자열이 아니라 (키, 보조키) 형태여야 한다."""
    engine = _engine(_current_bound_hwnd=77, _current_bound_window_rect=(0, 0, 800, 600))
    _, key_board, window, _ = _run(
        {"type": "key_down", "key": "c", "modifiers": ["ctrl"], "input_mode": "background"},
        engine=engine)
    assert key_board.calls == [], f"배경 입력인데 실제 키보드로 보냈다: {key_board.calls}"
    args, _ = window.only("send_background_key")[0]
    assert args[0] == 77 and args[1] == "c" and list(args[2]) == ["ctrl"], args


# ── 반복 ──────────────────────────────────────────────────────────────────────

def test_횟수_반복은_그_횟수만큼_누른다():
    mouse, _, _, _ = _run({"type": "single", "coords": [(1, 2)],
                           "loop_mode": "count", "loop_count": 4})
    assert len(mouse.only("click")) == 4, mouse.names()


def test_한번_모드는_한_번만_누른다():
    mouse, _, _, _ = _run({"type": "single", "coords": [(1, 2)], "loop_mode": "once"})
    assert len(mouse.only("click")) == 1, mouse.names()


def test_실행이_멈추면_반복_도중에도_더_누르지_않는다():
    """정지(F10)를 눌렀는데 남은 반복이 계속 나가면, 멈춘 뒤에도 클릭이 이어진다."""
    engine2 = _engine()
    clicks = {"n": 0}

    class _StoppingRecorder(_Recorder):
        def __getattr__(self, name):
            base = super().__getattr__(name)

            def wrapped(*args, **kwargs):
                result = base(*args, **kwargs)
                if name == "click":
                    clicks["n"] += 1
                    if clicks["n"] == 2:
                        engine2.is_running = False
                return result
            return wrapped

    saved = macro_core.pyautogui
    stopper = _StoppingRecorder()
    macro_core.pyautogui = stopper
    engine2._sleep_with_check = lambda *a, **k: None
    try:
        engine2._execute_single_action({"type": "single", "coords": [(1, 2)],
                                        "loop_mode": "count", "loop_count": 50})
    finally:
        macro_core.pyautogui = saved
    assert len(stopper.only("click")) == 2, f"멈춘 뒤에도 눌렀다: {len(stopper.only('click'))}번"


# ── 리허설 ────────────────────────────────────────────────────────────────────

def test_리허설은_입력을_하나도_내보내지_않는다():
    """리허설의 존재 이유가 이것 하나다. 여기서 새면 '안전하게 확인'이 거짓말이 된다."""
    engine = _engine(dry_run=True)
    engine._dry_run_simulate_action = lambda action: None
    mouse, key_board, window, _ = _run(
        {"type": "single", "coords": [(640, 480)]}, engine=engine)
    assert mouse.calls == [] and key_board.calls == [] and window.calls == [], (
        mouse.calls, key_board.calls, window.calls)
