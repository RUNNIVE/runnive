# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화 편집 디버깅 2차(2026-12-25)에서 찾은 서버·AI·비밀 값 쪽 잘못."""
import copy

import pytest

from macro_core import MacroEngine


@pytest.fixture
def desk(monkeypatch):
    from backend import server

    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "broadcast_status", lambda *_a, **_k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *_a, **_k: None)
    return server, engine


# --- 여러 곳 클릭의 점을 줄이고 늘리기 (블록 모드는 좌표와 단추만 보낸다) ---

A, B, C, D = [1, 1], [2, 2], [3, 3], [4, 4]


def _multi(engine, points, **extra):
    n = len(points)
    engine.actions = {"m": {"id": "m", "name": "여러 곳", "type": "multi", "coords": [list(p) for p in points],
                            "buttons": ["left"] * n, "intervals": [0.1 * (i + 1) for i in range(n)],
                            "interval_units": ["ms"] * n, "keys": [""] * n, "paths": [None] * n,
                            "durations": [10.0 * (i + 1) for i in range(n)],
                            "click_snap_slots": [f"slot:{i}" for i in range(n)],
                            "click_snaps": {f"slot:{i}": f"이미지{i}" for i in range(n)}, **extra}}
    engine.action_order = ["m"]
    engine.cycles = [{"name": "c", "actions": [engine._make_cycle_step("m")]}]


def _edit(desk, points, buttons=None, **sent):
    server, engine = desk
    result = server.edit_action(server.ActionEditRequest(
        action_id="m", coords=points, buttons=buttons or ["left"] * len(points), **sent))
    assert result["status"] == "updated", result
    action = engine.actions["m"]
    for field in engine.RECORD_PARALLEL_FIELDS:
        assert len(action.get(field, points)) == len(points), field
    return action


def _whose(action):
    """점마다 (누름 시간으로 본 원래 번호, 붙은 그림). 새 점은 누름이 기본값 100이다."""
    pictures = action["click_snaps"]
    return [(int(d / 10) - 1 if d < 100 else None, pictures.get(key)) for d, key in
            zip(action["durations"], action["click_snap_slots"])]


@pytest.mark.parametrize("points,expected", [
    ([A, C, D], [0, 2, 3]),                    # 가운데를 지움: 뒤 점의 값이 따라온다
    ([B, C, D], [1, 2, 3]),
    ([A, B, C], [0, 1, 2]),
    ([D, A], [3, 0]),                          # 지우고 순서도 바꿈
    ([B, A, C, D], [1, 0, 2, 3]),              # 순서만 바꿈
    ([A, B, [9, 9], C, D], [0, 1, None, 2, 3]),   # 가운데에 넣음
])
def test_점을_지우거나_옮기면_간격_누름_그림이_그_점을_따라간다(desk, points, expected):
    _multi(desk[1], [A, B, C, D])
    action = _edit(desk, points)
    assert _whose(action) == [(i, None if i is None else f"이미지{i}") for i in expected]
    assert [round(v, 1) for v in action["intervals"]] == [desk[1].interval if i is None else round(0.1 * (i + 1), 1)
                                                          for i in expected]
    assert action["interval_units"] == ["s" if i is None else "ms" for i in expected]
    assert set(action["click_snaps"]) == {key for key in action["click_snap_slots"] if key}


def test_자리를_옮긴_점은_간격은_그대로고_그림만_뗀다(desk):
    _multi(desk[1], [A, B, C])
    assert _whose(_edit(desk, [A, [20, 20], C])) == [(0, "이미지0"), (1, None), (2, "이미지2")]


def test_같은_자리를_여러_번_누르면_애매한_그림은_뗀다(desk):
    _multi(desk[1], [A, A, B])
    assert [picture for _who, picture in _whose(_edit(desk, [A, B]))] == [None, "이미지2"]
    _multi(desk[1], [A, B, A])                 # 셋 중 무엇을 옮겼는지 알 수 없다
    assert [picture for _who, picture in _whose(_edit(desk, [B, A, A]))] == ["이미지1", None, None]
    _multi(desk[1], [A, A, B])                 # 수가 그대로면 차례대로 이어진다
    assert _whose(_edit(desk, [A, A, B, C])) == [(0, "이미지0"), (1, "이미지1"), (2, "이미지2"), (None, None)]


def test_같은_자리도_단추가_다르면_그_단추의_값이_남는다(desk):
    _multi(desk[1], [A, A, B], buttons=["left", "right", "left"])
    assert _whose(_edit(desk, [A, B], ["right", "left"]))[0][0] == 1


def test_요청에_온_목록과_짧은_옛_목록은_손대지_않는다(desk):
    server, engine = desk
    _multi(engine, [A, B, C], intervals=[0.5])
    assert engine.actions["m"]["intervals"] == [0.5]
    server.edit_action(server.ActionEditRequest(action_id="m", coords=[A, B, C], buttons=["left"] * 3))
    assert engine.actions["m"]["intervals"] == [0.5]
    assert _edit(desk, [A, C], intervals=[7.0, 8.0])["intervals"] == [7.0, 8.0]
    before = copy.deepcopy(engine.actions)
    assert server.edit_action(server.ActionEditRequest(
        action_id="m", coords=[A], buttons=["left"], intervals=[1.0, 2.0]))["status"] == "error"
    assert engine.actions == before


def test_점_수가_많아도_금방_맞춘다(desk):
    import time
    _multi(desk[1], [A] * 5000)
    start = time.process_time()          # 다른 프로그램이 바쁜 것은 세지 않는다
    _edit(desk, [A] * 4999)
    _multi(desk[1], [[i % 7, 0] for i in range(6000)])
    _edit(desk, [[i % 7, 0] for i in range(5999, 0, -1)])
    assert time.process_time() - start < 10


# --- 스크롤이 든 녹화를 나눈 뒤 글(.ams)로 저장 ---

@pytest.mark.parametrize("simple", [False, True])
@pytest.mark.parametrize("speed", [1.0, 1, None, 2])
def test_스크롤이_든_녹화를_나눠도_글로_저장된다(simple, speed):
    from script_format import generate_script, parse_script

    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    kinds = ["left", "scroll_up", "scroll_up", "scroll_down", "move", "right"]
    engine.actions = {"r": {"id": "r", "name": "녹화", "type": "record", "coords": [[i, i] for i in range(6)],
                            "buttons": kinds, "keys": [""] * 6, "durations": [50.0] * 6, "intervals": [0.2] * 6,
                            "interval_units": ["s"] * 6, "paths": [None] * 6, "playback_speed": speed}}
    engine.action_order = ["r"]
    engine.cycles = [{"name": "c", "actions": [engine._make_cycle_step("r")]}]
    if speed is None:
        del engine.actions["r"]["playback_speed"]
    assert (engine.split_record_action_simple if simple else engine.split_record_action)(0, 0)
    data = parse_script(generate_script(engine.macro_data_dict()))
    speeds = lambda state: [engine._recording_playback_speed(state["actions"][step["action_id"]])
                            for step in state["cycles"][0]["actions"] if step.get("action_id")]
    assert speeds(data) == speeds(engine.macro_data_dict()) and (speed in (1, None) or 2 in speeds(data))


# --- 꺼 둔 녹화를 자르고 사이에 넣은 기다리기 ---

def test_꺼_둔_녹화를_자른_사이에_넣은_기다리기도_꺼져_있다(desk):
    from macro_core import step_is_enabled

    server, engine = desk

    def insert(target, **steps):
        engine.conditions = [{"name": "표시됨", "cond_type": "image", "images": []}]
        engine.actions = {"r": {"id": "r", "name": "녹화", "type": "record", "coords": [[1, 1]] * 4, "buttons": ["left"] * 4},
                          "s": {"id": "s", "name": "클릭", "type": "single", "coords": [[1, 1]]}}
        engine.action_order = ["r", "s"]
        engine.cycles = [{"name": "c", "actions": [{**engine._make_cycle_step("r"), **steps}]}]
        assert engine.split_record_action_at(0, 0, 2)[0]
        engine.cycles[0]["actions"].append({**engine._make_cycle_step("s"), "enabled": False})
        assert server.add_trigger_to_cycle(server.CycleTriggerAddRequest(
            cycle_index=0, condition_index=0, target_step_index=target, after_trigger="resume"))["status"] == "added"
        return [step_is_enabled(step) for step in engine.cycles[0]["actions"] if step.get("type") != "trigger_end"]

    assert insert(1, enabled=False) == [False, False, False, False]
    assert insert(1) == [True, True, True, False]
    assert insert(0, enabled=False) == [True, False, False, False]      # 자른 사이가 아니면 새로 넣은 대기는 켜져 있다
    assert insert(2, enabled=False) == [False, False, True, False]
    assert insert(-1, enabled=False) == [False, False, False, True]


# --- 화면(main.js)이 기대는 서버 칸 두 가지 ---

@pytest.mark.parametrize("before,sent,after", [(True, False, False), (False, True, True), (True, None, True), (None, True, None)])
def test_앞의_한영을_지우면_시작_상태도_뒤집혀_저장된다(desk, before, sent, after):
    server, engine = desk
    _multi(engine, [A, B])
    action = engine.actions["m"]
    action.update(type="record", buttons=["key_tap", "key_tap"], keys=["a", "b"])
    if before is not None:
        action["ime_hangul"] = before
    result = server.edit_action(server.ActionEditRequest(
        action_id="m", coords=[B], buttons=["key_tap"], keys=["b"], intervals=[1.0], interval_units=["s"], durations=[50.0],
        paths=[None], click_snap_slots=[None], original_slots=[1], ime_hangul=sent))
    assert result["status"] == "updated", result
    assert engine.actions["m"].get("ime_hangul") is after


def test_다른_매크로로_넘어가는_되돌리기만_연다고_알린다():
    from backend.undo_history import UndoHistory

    def state(name, x, macro=""):
        return {"actions": {"m": {"type": "single", "coords": [x, 1]}}, "action_order": ["m"], "cycles": [], "conditions": [],
                "opened_file": {"name": name, "sha": str(x), "macro_name": macro}}

    history = UndoHistory()
    history.record(state("a.json", 1), state("b.json", 2), "action")
    top = history.summary()["action"]
    assert top["undo_opens"] is True and top["redo_opens"] is False
    history.record(state("b.json", 2), state("b.json", 3), "action")         # 같은 매크로 안의 편집(저장 지문만 달라짐)
    assert history.summary()["action"]["undo_opens"] is False
    history.undo("action", state("b.json", 3))
    top = history.summary()["action"]
    assert top["undo_opens"] is True and top["redo_opens"] is False
    history.undo("action", state("b.json", 2))
    assert history.summary()["action"]["redo_opens"] is True
    history = UndoHistory()
    history.record(state(None, 1), state("b.json", 2), "action")             # 저장한 적 없는 매크로에서 연 것
    assert history.summary()["action"]["undo_opens"] is True
