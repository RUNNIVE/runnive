# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""👁 녹화한 클릭은 누르기 전에 그 자리를 확인한다(4차 점검 D8).

녹화 클릭은 좌표만 저장해, 창 안 배치가 조금 바뀌거나 앱이 느린 날 엉뚱한 곳을 누르고도 '끝까지 돎'이었다.
"""
import base64
import io
import threading

import pytest
from PIL import Image, ImageDraw

import macro_core
from macro_core import MacroEngine


def _scene(button_at):
    """회색 바탕에 '버튼'(테두리 있는 상자와 글자 모양) 하나를 그린 화면."""
    img = Image.new("L", (400, 300), 200)
    draw = ImageDraw.Draw(img)
    x, y = button_at
    draw.rectangle([x - 20, y - 12, x + 20, y + 12], outline=40, fill=230)
    draw.line([x - 12, y, x + 12, y], fill=20, width=3)
    draw.line([x - 6, y - 6, x - 6, y + 6], fill=20, width=2)
    return img


def _snap_of(img, x, y):
    half = MacroEngine.CLICK_SNAP_HALF
    buf = io.BytesIO()
    img.crop((x - half, y - half, x + half, y + half)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _engine(monkeypatch, screens):
    eng = MacroEngine()
    eng.is_running = True
    eng.dry_run = False
    eng._pause_gate.set()
    eng.macro_thread = threading.current_thread()
    eng.run_issues = eng._new_run_issues()
    notes, failures = [], []
    eng.update_status = notes.append
    monkeypatch.setattr(macro_core.pyautogui, "moveTo", lambda *a, **k: None)
    monkeypatch.setattr(eng, "_sleep_with_check", lambda *a, **k: None)
    monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 0.2)
    state = {"i": 0}

    def grab(bbox=None, all_screens=True):
        screen = screens[min(state["i"], len(screens) - 1)]
        state["i"] += 1
        return screen.crop(bbox).convert("RGB")
    import PIL.ImageGrab
    monkeypatch.setattr(PIL.ImageGrab, "grab", grab)
    monkeypatch.setattr(eng, "_record_failure", lambda kind, why, **kw: failures.append((kind, why)))
    monkeypatch.setattr(eng, "_after_on_error", lambda choice: setattr(eng, "is_running", choice != "stop"))
    monkeypatch.setattr(eng, "_on_error_choice", lambda action, why, **kw: action.get("on_error") or "stop")
    return eng, notes, failures


def _action(snap):
    return {"name": "녹화", "click_snaps": {"left@200,150": snap}, "verify_clicks": True}


def test_그_자리에_있으면_그대로_누른다(monkeypatch):
    shot = _scene((200, 150))
    eng, _notes, failures = _engine(monkeypatch, [shot])
    assert eng._verify_recorded_click(_action(_snap_of(shot, 200, 150)), (200, 150), "left", 200, 150) == (200, 150)
    assert failures == []


def test_옆으로_밀렸으면_그_자리를_누른다(monkeypatch):
    then = _scene((200, 150))
    now = _scene((220, 140))
    eng, notes, _failures = _engine(monkeypatch, [now])
    x, y = eng._verify_recorded_click(_action(_snap_of(then, 200, 150)), (200, 150), "left", 200, 150)
    assert (x, y) == (220, 140) and any("조금 옆" in n for n in notes)


def test_아직_안_보이면_기다렸다가_누른다(monkeypatch):
    then = _scene((200, 150))
    blank = Image.new("L", (400, 300), 200)
    eng, _notes, failures = _engine(monkeypatch, [blank, blank, then])
    monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 5.0)
    assert eng._verify_recorded_click(_action(_snap_of(then, 200, 150)), (200, 150), "left", 200, 150) == (200, 150)
    assert failures == []


def test_끝내_없으면_누르지_않고_멈춘다(monkeypatch):
    then = _scene((200, 150))
    eng, _notes, failures = _engine(monkeypatch, [Image.new("L", (400, 300), 200)])
    eng._verify_recorded_click(_action(_snap_of(then, 200, 150)), (200, 150), "left", 200, 150)
    assert failures and failures[0][0] == "record_click_missing" and "보이지 않습니다" in failures[0][1]
    assert eng.is_running is False


@pytest.mark.parametrize("failure", ["broken_picture", "flat_picture", "screen_unavailable"])
def test_unavailable_click_check_uses_the_stop_policy(monkeypatch, failure):
    original = _scene((200, 150))
    engine, _notes, failures = _engine(monkeypatch, [original])
    picture = _snap_of(original, 200, 150)
    if failure == "broken_picture":
        picture = "AAAA"
    elif failure == "flat_picture":
        picture = _snap_of(Image.new("L", (400, 300), 200), 200, 150)
    else:
        import PIL.ImageGrab

        def unavailable(**_kwargs):
            raise OSError("synthetic display unavailable")

        monkeypatch.setattr(PIL.ImageGrab, "grab", unavailable)
        monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 0)

    engine._verify_recorded_click(_action(picture), (200, 150), "left", 200, 150)
    assert not engine.is_running
    assert failures and failures[-1][0] == "record_click_unavailable"


def test_click_check_retries_a_temporary_screen_read_failure(monkeypatch):
    import PIL.ImageGrab

    then = _scene((200, 150))
    now = _scene((210, 150))
    engine, _notes, failures = _engine(monkeypatch, [now])
    good_capture = PIL.ImageGrab.grab
    calls = []

    def transient(**kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("synthetic temporary failure")
        return good_capture(**kwargs)

    monkeypatch.setattr(PIL.ImageGrab, "grab", transient)
    monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 3)
    assert engine._verify_recorded_click(
        _action(_snap_of(then, 200, 150)), (200, 150), "left", 200, 150,
    ) == (210, 150)
    assert len(calls) == 2 and not failures


def test_click_check_checks_the_bound_window_before_hovering_or_capturing(monkeypatch):
    import PIL.ImageGrab

    image = _scene((200, 150))
    engine, _notes, _failures = _engine(monkeypatch, [image])
    input_or_capture = []
    checked = []

    def unavailable(point):
        checked.append(point)
        raise macro_core.MacroTriggerException()

    monkeypatch.setattr(engine, "_guard_bound_input", unavailable)
    monkeypatch.setattr(macro_core.pyautogui, "moveTo", lambda *_: input_or_capture.append("hover"))
    monkeypatch.setattr(PIL.ImageGrab, "grab", lambda **kw: input_or_capture.append("capture") or image)
    with pytest.raises(macro_core.MacroTriggerException):
        engine._verify_recorded_click(_action(_snap_of(image, 200, 150)), (200, 150), "left", 200, 150)
    assert checked == [(200, 150)] and not input_or_capture


def test_unavailable_click_picture_is_reported_if_the_action_is_set_to_continue(monkeypatch):
    engine, _notes, failures = _engine(monkeypatch, [_scene((200, 150))])
    action = dict(_action("AAAA"), verify_on_error="continue")

    assert engine._verify_recorded_click(action, (200, 150), "left", 200, 150) == (200, 150)
    assert engine.is_running and failures[-1][0] == "record_click_unavailable"


def test_그림이_없거나_끈_녹화는_예전처럼(monkeypatch):
    eng, _notes, failures = _engine(monkeypatch, [_scene((10, 10))])
    assert eng._verify_recorded_click({"name": "옛 녹화"}, (200, 150), "left", 200, 150) == (200, 150)
    off = dict(_action("AAAA"), verify_clicks=False)
    assert eng._verify_recorded_click(off, (200, 150), "left", 200, 150) == (200, 150)
    assert failures == []


def test_녹화가_누른_자리_그림을_좌표_이름으로_남긴다(monkeypatch):
    eng = MacroEngine()
    monkeypatch.setattr(macro_core.window_utils, "scale_percent_for_regions", lambda regions: 100)
    steps = [{"type": "left", "x": 200, "y": 150, "duration_ms": 50, "path": None, "timestamp": 1.0, "snap": "S1"},
             {"type": "key_tap", "x": 0, "y": 0, "duration_ms": 30, "path": None, "timestamp": 2.0, "key": "a"},
             {"type": "right", "x": 50, "y": 60, "duration_ms": 50, "path": None, "timestamp": 3.0}]
    aid = eng._build_record_action_from_steps(steps)
    action = eng.actions[aid]
    assert action["click_snaps"] == {"left@200,150": "S1"}
    assert action["verify_clicks"] is True and action["verify_on_error"] == "stop" and action["snap_scale"] == 100


def test_legacy_fractional_string_coordinates_find_the_original_click_picture(monkeypatch):
    then = _scene((200, 150))
    now = _scene((220, 140))
    eng, notes, failures = _engine(monkeypatch, [now])
    raw = ["200.75", "150.25"]
    action = {**_action(_snap_of(then, 200, 150)), "type": "record", "coords": [raw]}
    point, = eng._resolve_action_coords(action)

    assert eng._verify_recorded_click(action, raw, "left", *point, slot=0) == (220, 140)
    assert not failures
    assert any("조금 옆" in note for note in notes)


def _replay_recorded_clicks(monkeypatch, engine, action, *, desktop=(0, 0, 400, 300)):
    from contextlib import nullcontext

    engine.use_antiban = False
    monkeypatch.setattr(engine, "_virtual_screen_rect", lambda: desktop)
    monkeypatch.setattr(engine, "_timer_resolution_boost", nullcontext)
    monkeypatch.setattr(macro_core.window_utils, "window_from_point", lambda *_: None)
    pressed = []

    def press(x, y, *, button):
        pressed.append((int(x), int(y), button))

    monkeypatch.setattr(macro_core.pyautogui, "mouseDown", press)
    monkeypatch.setattr(macro_core.pyautogui, "mouseUp", lambda **_kwargs: None)
    engine._execute_single_action(action)
    return pressed


@pytest.mark.parametrize(
    ("raw", "original", "target"),
    [(("4.75", "-4.25"), (4, -4), (-16, 14)), (("-4.75", "4.25"), (-4, 4), (16, -14))],
)
def test_recorded_click_replays_the_matched_pixel_across_the_screen_origin(monkeypatch, raw, original, target):
    import PIL.ImageGrab

    original_image = _scene((original[0] + 200, original[1] + 150))
    current_image = _scene((target[0] + 200, target[1] + 150))
    engine, _notes, failures = _engine(monkeypatch, [current_image])

    def grab(bbox, *, all_screens):
        left, top, right, bottom = bbox
        return current_image.crop((left + 200, top + 150, right + 200, bottom + 150))

    monkeypatch.setattr(PIL.ImageGrab, "grab", grab)
    picture = _snap_of(original_image, original[0] + 200, original[1] + 150)
    action = {
        "name": "녹화", "type": "record", "coords": [raw], "buttons": ["left"],
        "intervals": [0], "durations": [0], "click_snaps": {f"left@{original[0]},{original[1]}": picture},
    }

    pressed = _replay_recorded_clicks(
        monkeypatch, engine, action, desktop=(-200, -150, 200, 150),
    )

    assert not failures
    assert pressed == [(*target, "left")]


@pytest.mark.parametrize("kind", ["record", "multi"])
@pytest.mark.parametrize("keep_picture, first", [(False, (220, 150)), (True, (200, 150))])
def test_a_click_moved_in_the_editor_presses_its_new_spot(monkeypatch, kind, keep_picture, first):
    """편집 창에서 클릭을 옮겨 저장한 뒤 재생까지 이어서 본다. 옛 그림은 옛 자리에 그대로 보인다.
    화면(main.js _recClickPicture)이 옮긴 클릭의 그림을 null로 보낸다 - 그대로 보내면(keep_picture) 옛 자리를 누른다."""
    from backend import server

    shot = _scene((200, 150))
    eng, _notes, failures = _engine(monkeypatch, [shot])
    picture, old = _snap_of(shot, 200, 150), "left@200,150"
    aid = eng._create_action_entry(kind, [(200, 150), (200, 150)])
    eng.actions[aid].update(buttons=["left", "left"], intervals=[0, 0], durations=[0, 0], verify_clicks=True,
                            click_snaps={old: picture}, click_snap_slots=[old, old])
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    monkeypatch.setattr(server, "_loop", None)
    eng.is_running = False
    saved = server.edit_action(server.ActionEditRequest(
        action_id=aid, coords=[[220, 150], [200, 150]], buttons=["left", "left"],
        click_snap_slots=[old if keep_picture else None, old]))
    assert saved["status"] == "updated", saved
    eng.is_running = True

    pressed = _replay_recorded_clicks(monkeypatch, eng, eng.actions[aid])

    assert not failures
    assert pressed == [(*first, "left"), (200, 150, "left")]


def _answer_recorded_click_failure(monkeypatch, engine, answer):
    monkeypatch.setattr(engine, "_on_error_choice", MacroEngine._on_error_choice.__get__(engine))
    monkeypatch.setattr(engine, "_after_on_error", MacroEngine._after_on_error.__get__(engine))
    monkeypatch.setattr(engine, "_request_judgment", answer)


@pytest.mark.parametrize(
    ("decision", "expected"),
    [
        ("건너뛰기", [(100, 80, "left"), (300, 210, "left")]),
        ("다시 시도", [(100, 80, "left"), (220, 140, "left"), (300, 210, "left")]),
    ],
)
def test_recorded_click_verification_honors_the_failure_prompt(monkeypatch, decision, expected):
    original = _scene((200, 150))
    missing = Image.new("L", (400, 300), 200)
    recovered = _scene((220, 140))
    engine, _notes, failures = _engine(monkeypatch, [missing, recovered])
    action = {
        **_action(_snap_of(original, 200, 150)),
        "type": "record", "coords": [(100, 80), (200, 150), (300, 210)],
        "buttons": ["left"] * 3, "durations": [0] * 3, "intervals": [0, 0.23, 0],
        "verify_on_error": "ask",
    }

    prompts = []

    def answer(_condition, _timeout, *, internal_output):
        assert decision in internal_output["options"]
        prompts.append(decision)
        return {"status": "decided", "value": decision}

    monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 0)
    _answer_recorded_click_failure(monkeypatch, engine, answer)
    waits = []
    monkeypatch.setattr(engine, "_sleep_with_check", lambda seconds, *_: waits.append(seconds))

    pressed = _replay_recorded_clicks(monkeypatch, engine, action)

    assert pressed == expected
    assert prompts == [decision]
    assert [kind for kind, _ in failures] == ["record_click_missing"]
    assert waits.count(0.23) == 1


def test_trigger_action_does_not_restart_the_recorded_click_retry_limit(monkeypatch):
    original = _scene((200, 150))
    engine, _notes, failures = _engine(monkeypatch, [Image.new("L", (400, 300), 200)])
    action = {
        **_action(_snap_of(original, 200, 150)),
        "type": "record", "coords": [(200, 150)], "buttons": ["left"],
        "durations": [0], "intervals": [0], "interval": 0, "verify_on_error": "ask",
    }
    engine.actions["triggered"] = {"type": "file_op", "op": "exists"}
    trigger = {"target_type": "action", "action_id": "triggered", "after_trigger": "resume"}
    nested_attempts = []
    monkeypatch.setattr(engine, "_file_operation", lambda _action: nested_attempts.append(engine._on_error_attempt))
    monkeypatch.setattr(engine, "_fire_trigger_alert", lambda *_args, **_kwargs: None)

    clock = 0.0

    def wait(seconds, _use_antiban):
        nonlocal clock
        if seconds > 0:
            engine.triggered_condition = trigger
            engine._check_and_handle_trigger()
        clock += seconds

    monkeypatch.setattr(engine, "_now", lambda: clock)
    monkeypatch.setattr(engine, "_sleep_with_check", wait)
    monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 0.1)
    previous_options = []

    def answer(_condition, _timeout, *, internal_output):
        options = internal_output["options"]
        previous_options.append(options)
        retry = "다시 시도" in options and len(previous_options) <= engine.ON_ERROR_RETRY_MAX
        return {"status": "decided", "value": "다시 시도" if retry else "건너뛰기"}

    _answer_recorded_click_failure(monkeypatch, engine, answer)

    assert _replay_recorded_clicks(monkeypatch, engine, action) == []
    retry_limit = engine.ON_ERROR_RETRY_MAX
    assert nested_attempts == [0] * (retry_limit + 1)
    assert [kind for kind, _ in failures] == ["record_click_missing"] * (retry_limit + 1)
    assert ["다시 시도" in options for options in previous_options] == [True] * retry_limit + [False]
    assert engine._on_error_attempt == 0 and not engine._on_error_retry


def test_click_pictures_at_the_same_position_keep_their_own_recorded_slot(monkeypatch):
    engine = MacroEngine()
    monkeypatch.setattr(macro_core.window_utils, "scale_percent_for_regions", lambda _regions: 100)
    click = {"type": "left", "x": 200, "y": 150, "duration_ms": 50, "path": None}
    aid = engine._build_record_action_from_steps([
        {**click, "timestamp": 1, "snap": "first-screen"},
        {**click, "timestamp": 2},
        {**click, "timestamp": 3, "snap": "third-screen"},
    ])
    action = engine.actions[aid]
    assert len(action["click_snaps"]) == 2
    assert [action["click_snaps"].get(key) for key in action["click_snap_slots"]] == [
        "first-screen", None, "third-screen",
    ]

    engine.cycles = [{"actions": [engine._make_cycle_step(aid)]}]
    assert engine.split_record_action(0, 0)
    step = next(row for row in engine.cycles[0]["actions"] if row.get("action_id"))
    child = engine.actions[step["action_id"]]
    assert [child["click_snaps"].get(key) for key in child["click_snap_slots"]] == [
        "first-screen", None, "third-screen",
    ]

    from script_format import generate_script, parse_script

    restored = parse_script(generate_script(engine.macro_data_dict()))
    restored_child = next(row for row in restored["actions"].values() if row.get("name") == child["name"])
    assert restored_child["click_snap_slots"] == child["click_snap_slots"]
    assert restored_child["click_snaps"] == child["click_snaps"]


def test_민무늬_자리는_그림을_남기지_않는다(monkeypatch):
    import PIL.ImageGrab
    monkeypatch.setattr(PIL.ImageGrab, "grab", lambda bbox=None, all_screens=True: Image.new("RGB", (48, 48), (240, 240, 240)))
    assert MacroEngine._grab_click_snap(100, 100) is None


def _drawn(draw, back=18):
    image = Image.new("L", (48, 48), back)
    draw(ImageDraw.Draw(image))
    return image


PLAIN = {
    "빈 검색창의 테두리 한 줄": _drawn(lambda d: (d.rectangle((0, 35, 47, 47), fill=15), d.line((0, 35, 47, 35), fill=48))),
    "세로 경계 하나": _drawn(lambda d: d.rectangle((0, 0, 10, 47), fill=59), back=73),
    "점 하나": _drawn(lambda d: d.point((0, 33), fill=94), back=63),
    "깜빡이는 텍스트 커서": _drawn(lambda d: d.line((24, 16, 24, 32), fill=240)),
    "흐릿한 바탕": Image.linear_gradient("L").resize((48, 48)).point(lambda v: 28 + v // 7),
}


@pytest.mark.parametrize("name", PLAIN)
def test_알아볼_것이_없는_그림은_남기지도_따지지도_않는다(monkeypatch, name):
    """2026-12-25 실제 녹화: 빈 검색창을 누른 클릭이 '71%'로 멈춰 그 뒤에 칠 글자가 하나도 안 들어갔다."""
    import PIL.ImageGrab
    monkeypatch.setattr(PIL.ImageGrab, "grab", lambda bbox=None, all_screens=True: PLAIN[name].convert("RGB"))
    assert MacroEngine._grab_click_snap(100, 100) is None
    buf = io.BytesIO()
    PLAIN[name].save(buf, format="PNG")
    old = base64.b64encode(buf.getvalue()).decode("ascii")           # 예전 판이 저장한 녹화
    eng, _notes, failures = _engine(monkeypatch, [_scene((400, 300))])
    assert eng._verify_recorded_click(_action(old), (200, 150), "left", 200, 150) == (200, 150)
    assert failures == []


@pytest.mark.parametrize("draw", [
    lambda d: d.text((12, 18), "OK", fill=220), lambda d: d.rectangle((17, 17, 30, 30), outline=120),
    lambda d: d.ellipse((12, 12, 34, 34), fill=200)], ids=["텍스트", "체크칸", "아이콘"])
def test_글자나_아이콘이_있으면_계속_확인한다(monkeypatch, draw):
    import PIL.ImageGrab
    monkeypatch.setattr(PIL.ImageGrab, "grab", lambda bbox=None, all_screens=True: _drawn(draw).convert("RGB"))
    assert MacroEngine._grab_click_snap(100, 100)


def test_꾸러미_안전_요약에_그림_수(monkeypatch):
    from backend import workflow_bundle
    data = {"actions": {"a": {"type": "record", "click_snaps": {"left@1,1": "x", "left@2,2": "y"}}},
            "cycles": [], "conditions": [], "variables": {}}
    assert workflow_bundle.safety_summary(data)["record_snaps"] == 2


# ── 녹화 자리를 벗어난 곳을 누를 때는 확실할 때만(2026-12-05 실물에서 발견) ──────────────

def _tiles(seed, size=(520, 420), cell=20):
    """칸마다 색이 다른 무늬. 칸 몇 개짜리 그림은 모양만 비슷한 곳이 근처에 쉽게 생긴다."""
    import random
    rng = random.Random(seed)
    img = Image.new("L", size, 128)
    draw = ImageDraw.Draw(img)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=rng.randrange(256))
    return img


def _locate(then, now, x, y):
    import numpy as np
    half, radius = MacroEngine.CLICK_SNAP_HALF, MacroEngine.CLICK_VERIFY_RADIUS
    template = np.array(then.crop((x - half, y - half, x + half, y + half)))
    area = np.array(now.crop((x - half - radius, y - half - radius, x + half + radius, y + half + radius)))
    return MacroEngine._locate_click_picture(area, template, radius)


def test_무늬가_전혀_다른_화면에서는_옆자리를_누르지_않는다():
    """예전에는 이런 자리의 약 4분의 1을 '조금 옆'으로 보고 엉뚱한 곳을 눌렀다(기준 0.75만 봤다)."""
    then, now = _tiles(7), _tiles(99)
    shifted = []
    for y in range(80, 340, 9):
        for x in range(80, 440, 9):
            shift, _best, _look_alike = _locate(then, now, x, y)
            if shift not in (None, (0, 0)):
                shifted.append((x, y, shift))
    assert shifted == []


def test_진짜로_밀린_무늬는_그_자리를_찾는다():
    then = _tiles(7)
    now = Image.new("L", then.size, 128)
    now.paste(then, (13, -9))
    for y in range(90, 330, 13):
        for x in range(90, 430, 13):
            shift, _best, _look_alike = _locate(then, now, x, y)
            assert shift == (13, -9), (x, y, shift)


def test_밝기만_다른_닮은꼴은_누르지_않고_색이_달라_멈춘다(monkeypatch):
    then = _scene((200, 150))
    # 모양은 같고 밝기만 다른 단추가 20px 옆에 있다. 모양만 보는 점수는 거의 100%다.
    look_alike = _scene((220, 140)).point(lambda v: v // 2 + 20)
    eng, _notes, failures = _engine(monkeypatch, [look_alike])
    eng._verify_recorded_click(_action(_snap_of(then, 200, 150)), (200, 150), "left", 200, 150)
    assert failures and failures[0][0] == "record_click_missing"
    assert "색이 달라 누르지 않음" in failures[0][1]
    assert eng.is_running is False


def test_같은_모양이_여럿이면_녹화_자리의_것을_누른다(monkeypatch):
    """세로 줄무늬처럼 같은 모양이 되풀이되면 왼쪽 위의 다른 줄이 먼저 뽑혀 옆을 눌렀다."""
    stripes = Image.new("L", (400, 300), 220)
    draw = ImageDraw.Draw(stripes)
    for x in range(0, 400, 16):
        draw.rectangle([x, 0, x + 5, 299], fill=30)
    eng, notes, failures = _engine(monkeypatch, [stripes])
    assert eng._verify_recorded_click(_action(_snap_of(stripes, 200, 150)), (200, 150), "left", 200, 150) == (200, 150)
    assert failures == [] and not any("조금 옆" in n for n in notes)
