# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화를 쪼갤 때 **그 스텝에 걸어둔 설정이 조용히 빠지지 않는가**.

쪼개기는 구조만 바꾸는 일로 보인다. 그런데 "이 녹화를 3번 반복"이 사라지면 쪼갠 것만으로
매크로가 다르게 돌고, 사용자는 그 원인을 이 버튼과 잇지 못한다.

반복은 **옮길 수 있을 때만** 옮긴다. 쪼갠 결과가 여러 덩어리면 3×(가 다음 나)와
3×가 다음 3×나는 서로 다른 일이라, 각 덩어리에 3을 붙이면 틀린 매크로가 된다. 옮길 수
없는 것은 빠뜨리되 **말한다**.
"""
import pytest

from macro_core import MacroEngine


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    return engine


def _녹화액션(engine, *, 점수=2, keys=None):
    aid = engine._create_action_entry("record", [(10, 20)] * 점수)
    action = engine.actions[aid]
    action.update({
        "name": "화면 녹화",
        "buttons": (keys or ["left"] * 점수),
        "intervals": [0.3] * 점수,
        "interval_units": ["s"] * 점수,
        "durations": [0.05] * 점수,
    })
    if keys:
        action["keys"] = ["a"] * 점수
    return aid


def _스텝(aid, **extra):
    step = {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "once", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }
    step.update(extra)
    return step


def _실행스텝(engine):
    return [s for s in engine.cycles[0]["actions"] if s.get("action_id")]


def test_한_덩어리로_쪼개지면_반복을_그대로_옮긴다():
    engine = _engine()
    aid = _녹화액션(engine)
    engine.cycles = [{"name": "사이클1",
                      "actions": [_스텝(aid, loop_mode="count", loop_count=3)]}]

    result = engine.split_record_action(0, 0)
    assert result["group_count"] == 1, result
    assert "3번 반복" in result["carried"], result
    한개 = _실행스텝(engine)
    assert len(한개) == 1
    assert (한개[0]["loop_mode"], 한개[0]["loop_count"]) == ("count", 3)


def test_반복이_없으면_옮길_것도_없다():
    engine = _engine()
    aid = _녹화액션(engine)
    engine.cycles = [{"name": "사이클1", "actions": [_스텝(aid)]}]
    result = engine.split_record_action(0, 0)
    assert result["carried"] == [] and result["dropped"] == [], result


def test_메모는_옮길_자리가_없고_그걸_알린다():
    engine = _engine()
    aid = _녹화액션(engine)
    engine.cycles = [{"name": "사이클1", "actions": [_스텝(aid, memo="3번 돌아야 함")]}]
    result = engine.split_record_action(0, 0)
    assert "메모" in result["dropped"], result


def test_시간만큼_반복은_옮길_자리가_없고_그걸_알린다():
    engine = _engine()
    aid = _녹화액션(engine)
    engine.cycles = [{"name": "사이클1",
                      "actions": [_스텝(aid, loop_mode="duration", loop_duration=30.0)]}]
    result = engine.split_record_action(0, 0)
    assert "시간만큼 반복" in result["dropped"], result


def test_여러_덩어리로_갈라지면_반복을_안_붙이고_알린다():
    """각 덩어리에 3을 붙이면 가·나·가·나·가·나가 아니라 가·가·가·나·나·나가 된다."""
    engine = _engine()
    aid = engine._create_action_entry("record", [(10, 20), (30, 40), (50, 60)])
    engine.actions[aid].update({
        "name": "화면 녹화",
        "buttons": ["left", "scroll_up", "left"],   # 서로 다른 갈래로 갈라진다
        "intervals": [0.3, 0.3, 0.3],
        "interval_units": ["s", "s", "s"],
        "durations": [0.05, 0.05, 0.05],
    })
    engine.cycles = [{"name": "사이클1",
                      "actions": [_스텝(aid, loop_mode="count", loop_count=3)]}]

    result = engine.split_record_action(0, 0)
    assert result["group_count"] > 1, result
    assert "3번 반복" in result["dropped"], result
    assert result["carried"] == [], result
    for step in _실행스텝(engine):
        assert step.get("loop_count", 1) != 3 or step.get("loop_mode") != "count", (
            "여러 덩어리인데 각 덩어리에 반복을 붙였습니다 — 실행 순서가 달라집니다")


def test_이미_제_반복을_쓰는_덩어리에는_덮어쓰지_않는다():
    """키 연타 덩어리는 loop_count를 '몇 번 눌렀는가'로 이미 쓰고 있다."""
    engine = _engine()
    aid = _녹화액션(engine, 점수=3, keys=["key"] * 3)
    engine.cycles = [{"name": "사이클1",
                      "actions": [_스텝(aid, loop_mode="count", loop_count=3)]}]
    result = engine.split_record_action(0, 0)
    한개 = _실행스텝(engine)
    if len(한개) == 1 and (한개[0].get("loop_count") or 1) > 1 and not result["carried"]:
        assert "3번 반복" in result["dropped"], result


def test_창_기준_좌표와_꺼둠은_그대로_유지된다():
    """도움말이 약속하는 것 - 함께 잡아 둔다."""
    engine = _engine()
    aid = _녹화액션(engine)
    engine.actions[aid]["coord_space"] = "relative"
    engine.cycles = [{"name": "사이클1", "actions": [_스텝(aid, enabled=False)]}]

    engine.split_record_action(0, 0)
    for step in engine.cycles[0]["actions"]:
        assert step.get("enabled") is False
    for step in _실행스텝(engine):
        assert engine.actions[step["action_id"]].get("coord_space") == "relative"


def test_manual_record_split_preserves_verification_and_position_scope():
    engine = _engine()
    area = engine._create_action_entry("record", [(10, 20), (30, 40)])
    engine.actions[area].update({
        "buttons": ["left", "left"], "durations": [40, 220], "playback_speed": 2,
        "intervals": [0.5, 0.3], "interval_units": ["s", "s"],
        "click_snaps": {"left@10,20": "sample", "left@100,200": "other"},
        "verify_clicks": False, "verify_on_error": "ask", "snap_scale": 150,
    })
    engine.cycles = [{"actions": [_스텝(area)]}]

    result = engine.split_record_action(0, 0)
    assert result["group_count"] == 1
    step, = _실행스텝(engine)
    split = engine.actions[step["action_id"]]
    assert split["click_snaps"] == {"left@10,20": "sample"}
    assert split["verify_clicks"] is False and split["verify_on_error"] == "ask"
    assert split["playback_speed"] == 2 and split["snap_scale"] == 150
    assert split["durations"] == [40, 220]


@pytest.mark.parametrize("simple", [False, True])
def test_split_uses_live_wait_defaults_for_legacy_recording_values(simple):
    engine = _engine()
    aid = _녹화액션(engine)
    engine.actions[aid].update({
        "intervals": ["250", None], "interval_units": ["ms", "ms"],
    })
    engine.cycles = [{"actions": [_스텝(aid)]}]

    split = engine.split_record_action_simple if simple else engine.split_record_action
    assert split(0, 0)
    steps = _실행스텝(engine)
    if simple:
        waits = [step["interval"] for step in steps]
    else:
        waits = engine.actions[steps[0]["action_id"]]["intervals"]
    assert waits == [0.25, 0.001]


@pytest.mark.parametrize("simple", [False, True])
@pytest.mark.parametrize("first", ["drag", "drag_end"])
def test_split_does_not_discard_a_following_click_when_a_drag_endpoint_is_missing(simple, first):
    engine = _engine()
    aid = _녹화액션(engine, keys=[first, "left"])
    source_step = _스텝(aid)
    engine.cycles = [{"actions": [source_step]}]

    split = engine.split_record_action_simple if simple else engine.split_record_action
    assert split(0, 0) is None
    assert engine.cycles[0]["actions"] == [source_step]
    assert list(engine.actions) == [aid]


@pytest.mark.parametrize("simple", [False, True])
def test_split_keeps_playback_speed_for_clicks_and_pointer_movement(simple):
    engine = _engine()
    aid = _녹화액션(engine, 점수=4, keys=["left", "left", "double", "move"])
    engine.actions[aid].update(intervals=[0.6, 0.8, 0.4, 0.2], playback_speed=2)
    engine.cycles = [{"actions": [_스텝(aid, interval=0)]}]

    split = engine.split_record_action_simple if simple else engine.split_record_action
    assert split(0, 0)
    steps = _실행스텝(engine)
    if simple:
        assert [step["interval"] for step in steps] == pytest.approx([0.3, 0.4, 0.2, 0.1])
    else:
        left, double, move = steps
        clicks = engine.actions[left["action_id"]]
        assert clicks["intervals"] == pytest.approx([0.3, 0.4])
        assert double["interval"] == pytest.approx(0.2)
        assert engine.actions[move["action_id"]]["intervals"] == pytest.approx([0.1])


@pytest.mark.parametrize(("duration_ms", "expected"), [("600", 0.3), (30_000, 10.0), (0, 0.05)])
def test_manual_drag_split_keeps_effective_duration_and_both_saved_waits(duration_ms, expected):
    engine = _engine()
    aid = _녹화액션(engine, keys=["drag", "drag_end"])
    engine.actions[aid].update(coords=[(10, 20), (30, 40)], paths=[[(10, 20), (30, 40)], None],
                              durations=[duration_ms, 0], intervals=[0.2, 0.4], playback_speed=2)
    engine.cycles = [{"actions": [_스텝(aid, interval=0)]}]

    assert engine.split_record_action(0, 0)
    step, = _실행스텝(engine)
    child = engine.actions[step["action_id"]]
    assert child["drag_duration"] == pytest.approx(expected)
    assert step["interval"] == pytest.approx(0.3)


def test_manual_split_keeps_playback_speed_for_held_keys_and_key_runs():
    engine = _engine()
    aid = _녹화액션(engine, 점수=4, keys=["key_down", "key_tap", "key_tap", "key_up"])
    engine.actions[aid].update(keys=["ctrl", "c", "c", "ctrl"], intervals=[0.2, 0.6, 0.6, 0.8],
                              playback_speed=2)
    engine.cycles = [{"actions": [_스텝(aid, interval=0)]}]

    assert engine.split_record_action(0, 0)
    down, taps, up = _실행스텝(engine)
    assert (taps["loop_count"], taps["interval"]) == (2, 0.3)
    for step, wait in ((down, 0.1), (up, 0.4)):
        child = engine.actions[step["action_id"]]
        assert child["intervals"][0] / child.get("playback_speed", 1) == pytest.approx(wait)


@pytest.mark.parametrize("simple", [False, True])
def test_split_keeps_click_pictures_with_numeric_string_coordinates(simple):
    engine = _engine()
    aid = _녹화액션(engine, 점수=1)
    engine.actions[aid].update(coords=[["20.75", "30.25"]], click_snaps={"left@20,30": "sample"})
    engine.cycles = [{"actions": [_스텝(aid, interval=0)]}]

    split = engine.split_record_action_simple if simple else engine.split_record_action
    assert split(0, 0)
    step, = _실행스텝(engine)
    child = engine.actions[step["action_id"]]
    assert child["coords"] == [(20.75, 30.25)]
    assert engine._recorded_click_picture(child, child["coords"][0], "left", 0) == "sample"


@pytest.mark.parametrize("simple", [False, True])
@pytest.mark.parametrize("invalid", [
    {"coords": [(10, 20), ["unknown", 30]]},
    {"paths": [None, [[30]]]},
])
def test_split_leaves_the_original_intact_if_input_geometry_is_invalid(simple, invalid):
    engine = _engine()
    aid = _녹화액션(engine, keys=["left", "right"])
    engine.actions[aid].update(invalid)
    engine.cycles = [{"actions": [_스텝(aid, interval=0)]}]
    before = engine.macro_fingerprint()

    split = engine.split_record_action_simple if simple else engine.split_record_action
    assert split(0, 0) is None
    assert engine.macro_fingerprint() == before
    assert engine.action_order == [aid]


def test_simple_split_exposes_the_wait_after_a_cursor_run_without_an_extra_delay():
    engine = _engine()
    aid = _녹화액션(engine, 점수=3, keys=["move", "move", "left"])
    source = engine.actions[aid]
    source.update(intervals=[0.1, 0.4, 0.6], playback_speed=2)
    engine.cycles = [{"actions": [_스텝(aid)]}]

    assert engine.split_record_action_simple(0, 0)["step_count"] == 2
    move, _ = _실행스텝(engine)
    movement = engine.actions[move["action_id"]]
    assert movement["intervals"] == [0.1, 0.0] and movement["playback_speed"] == 2
    assert (move["interval"], move["interval_unit"]) == (0.2, "s")


def test_manual_split_keeps_the_original_outer_wait_without_adding_it_between_groups():
    engine = _engine()
    aid = _녹화액션(engine, 점수=3, keys=["left", "left", "scroll_up"])
    engine.actions[aid]["intervals"] = [0.1, 0.4, 0.6]
    engine.cycles = [{"actions": [_스텝(aid, interval=250, interval_unit="ms")]}]

    assert engine.split_record_action(0, 0)["group_count"] == 2
    click, scroll = _실행스텝(engine)
    assert engine.actions[click["action_id"]]["intervals"] == [0.1, 0.4]
    assert click["interval"] == 0
    assert (scroll["interval"], scroll["interval_unit"]) == (0.85, "s")


def test_manual_split_can_keep_a_random_wait_after_a_recorded_group():
    engine = _engine()
    aid = _녹화액션(engine, keys=["left", "left"])
    engine.cycles = [{"actions": [_스텝(aid, interval_mode="random", interval_min=10,
                                  interval_max=20, interval_min_unit="ms", interval_max_unit="ms")]}]

    assert engine.split_record_action(0, 0)["dropped"] == []
    step, = _실행스텝(engine)
    assert engine.actions[step["action_id"]]["intervals"] == [0.3, 0.3]
    assert (step["interval_mode"], step["interval_min"], step["interval_max"]) == ("random", 10, 20)
    assert (step["interval_min_unit"], step["interval_max_unit"]) == ("ms", "ms")


def test_manual_split_reports_an_outer_wait_it_cannot_attach_to_repeated_keys():
    engine = _engine()
    aid = _녹화액션(engine, keys=["key_tap", "key_tap"])
    engine.cycles = [{"actions": [_스텝(aid, interval=5)]}]

    result = engine.split_record_action(0, 0)
    assert "액션 뒤 대기" in result["dropped"]
    step, = _실행스텝(engine)
    assert step["loop_count"] == 2 and step["interval"] == 0.3
