# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-31 디버깅 - 블록 모드에서 한 칸을 고쳐 저장해도 블록에 칸이 없는 설정(원격 알림, 끝난 뒤 한 번 대기 등)이 남는가.

매크로 파일이 아는 칸을 script_known_fields에서 모두 뽑아 행마다 넣어 보고, 고친 칸만 달라지는지 본다. 새 칸이 생기면 저절로 함께 본다.
"""
import copy
import json

import pytest

from script_known_fields import KNOWN_FIELDS
from tests.test_debug_1231_screen import App, browser  # noqa: F401 - 화면과 서버를 잇는 시험대


@pytest.fixture(scope="module")
def app(browser):  # noqa: F811
    app = App(browser)
    yield app
    app.close()

# 다른 자리를 가리키는 칸. 저장할 때마다 다시 찾는다.
LINKS = {"type", "action_id", "cond_index", "condition_index", "cycle_index", "target_index"}
# 켜져 있으면 블록으로 그리지 않고 회색으로 잠근다(아래 test_못_그리는).
LOCKING = {"check_once"}


def with_every_field(row):
    """화면이 읽는 칸은 준 값 그대로, 나머지 아는 칸은 모두 표시값으로 채운 행."""
    return {**{name: "표시값" for name in KNOWN_FIELDS - LINKS - LOCKING - {"enabled"}}, "loop_count": 3, **row}     # 서버가 횟수를 1 이상의 정수로 맞춘다


WAIT = {"loop_mode": "count", "loop_count": 3, "interval_mode": "fixed", "interval": 0, "interval_unit": "s"}
TRIGGER = {"type": "trigger", "after_trigger": "resume", "timeout": 30, "timeout_unit": "s", "not_detected_action": "stop"}


def diffs(got, want, path=""):
    if isinstance(got, dict) and isinstance(want, dict):
        return [d for key in sorted({*got, *want}) for d in diffs(got.get(key, "(없음)"), want.get(key, "(없음)"), f"{path}.{key}")]
    if isinstance(got, list) and isinstance(want, list) and len(got) == len(want):
        return [d for i, pair in enumerate(zip(got, want)) for d in diffs(*pair, f"{path}[{i}]")]
    return [] if got == want else [f"{path}: {want!r} -> {got!r}"]


def redraw(app):
    app.page.evaluate("async () => { await window.OrnelBlocks?.flush?.(); await api.setUiMode('advanced'); await api.getAppState(); await api.setUiMode('block'); }")
    app.page.wait_for_function("window.OrnelBlocks?.getWorkspace()")
    app.page.wait_for_timeout(100)


def load(app, cycles, sequence, conditions):
    engine = app.server.engine
    engine.actions = {"a": {"id": "a", "name": "누름", "type": "single", "coords": [[10, 20]], "memo": "메모", "retry_max": 4,
                            "input_mode": "background"}}
    engine.action_order = ["a"]
    engine.cycles, engine.global_sequence, engine.conditions = cycles, sequence, conditions
    redraw(app)


def locked(app):
    return app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_locked').length")


def edit(app, kind, field, value, nth=0):
    app.page.evaluate("([k, f, v, n]) => OrnelBlocks.getWorkspace().getBlocksByType(k, true)[n].setFieldValue(v, f)",
                      [kind, field, value, nth])


def save(app, refused=""):
    app.page.wait_for_timeout(100)                 # Blockly는 신호를 모아 두었다가 보낸다
    app.page.evaluate("() => { document.querySelectorAll('.toast').forEach(el => el.remove()); return OrnelBlocks.flush(); }")
    said = [text for text in app.toasts() if "저장하지 못한" in text]
    assert (refused in said[0]) if refused else not said, said
    engine = app.server.engine
    return json.loads(json.dumps([engine.cycles, engine.global_sequence, engine.conditions, engine.actions]))


def condition(**extra):
    return {"cond_type": "variable", "name": "c", "trigger_mode": "always", "var_name": "횟수", "var_operator": "==",
            "var_value": "주문 완료", "poll_interval": 3, "poll_interval_unit": "m", **extra}


def test_블록에서_한_칸을_고쳐도_아는_칸이_모두_남는다(app):
    var = {"var_edit_name": "v", "var_edit_value": "${a}"}
    steps = [
        with_every_field({"action_id": "a", **WAIT}),
        with_every_field({**TRIGGER, "cond_index": 0}),
        with_every_field({"type": "variable_edit", "var_edit_operator": "=", **var}),
        with_every_field({"type": "trigger_end"}),
        with_every_field({"type": "record_group_start", "label": "녹화"}),
        with_every_field({"type": "variable_edit", "var_edit_operator": "+", **var, "enabled": False}),
        with_every_field({"type": "variable_edit", "var_edit_operator": "expr", "var_edit_name": "v", "var_edit_expression": "1+1"}),
        with_every_field({"type": "record_group_end"}),
    ]
    row = {"type": "cycle", "cycle_index": 0, "interval_mode": "fixed", "interval": 0, "interval_unit": "s",
           "loop_mode": "once", "loop_count": 5, "var_edit_name": "", "var_edit_operator": "=", "after_loop_wait": 5}
    seq_trigger = {**TRIGGER, "condition_index": 0, "trigger_mode": "always", "target_type": "none", "after_sequence": "stop", "var_edit_operator": "=", "loop_count": 3}
    sequence = [with_every_field(row), with_every_field({**seq_trigger, "is_background": False}),
                with_every_field({**seq_trigger, "is_background": True})]
    cycles = [{"name": "사이클 1", "loop_mode": "once", "loop_count": 7, "memo": "사이클 메모", "actions": steps}]
    load(app, cycles, sequence, [condition()])
    assert locked(app) == 0
    want = json.loads(json.dumps([cycles, sequence, [condition()], app.server.engine.actions]))

    edit(app, "automouse_click", "X", "99")
    edit(app, "automouse_seq_cycle", "WAIT", "4")
    want[3]["a"]["coords"] = [[99, 20]]
    want[1][0]["interval"] = 4
    assert diffs(save(app), want) == []

    edit(app, "automouse_trigger", "TIMEOUT", "8")
    edit(app, "automouse_var_change", "VALUE", "2")
    edit(app, "automouse_cycle_start", "NAME", "새 이름")
    want[0][0]["actions"][1]["timeout"] = 8
    want[0][0]["actions"][5]["var_edit_value"] = 2
    want[0][0]["name"] = "새 이름"
    assert diffs(save(app), want) == []


def test_원격_알림과_끝난_뒤_한_번_대기가_남는다(app):
    step = {**TRIGGER, "cond_index": 0, "remote_alert_on_trigger": True}
    item = {**TRIGGER, "condition_index": 0, "trigger_mode": "always", "target_type": "none", "is_background": False,
            "remote_alert_on_trigger": True}
    load(app, [{"name": "사이클 1", "loop_mode": "once", "actions": [{"action_id": "a", **WAIT}, step, {"type": "trigger_end"}]}],
         [{"type": "cycle", "cycle_index": 0, "loop_mode": "once", "after_loop_wait": 5}, item],
         [condition(var_value=5)])
    edit(app, "automouse_click", "X", "99")
    cycles, sequence, _conditions, actions = save(app)
    assert actions["a"]["coords"] == [[99, 20]]
    assert cycles[0]["actions"][1]["remote_alert_on_trigger"] is True
    assert sequence[0]["after_loop_wait"] == 5
    assert sequence[1]["remote_alert_on_trigger"] is True


def test_고쳤다가_되돌린_값과_떼어_낸_대기도_그대로_저장된다(app):
    load(app, [{"name": "사이클 1", "loop_mode": "once", "actions": [{"action_id": "a", **WAIT, "interval": 3}]}],
         [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [])
    edit(app, "automouse_click", "X", "99")
    assert save(app)[3]["a"]["coords"] == [[99, 20]]
    edit(app, "automouse_click", "X", "10")
    assert save(app)[3]["a"]["coords"] == [[10, 20]]
    app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_wait')[0].dispose(true)")
    assert save(app)[0][0]["actions"][0]["interval"] == 1       # 대기 블록이 없는 새 액션과 같다
    app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_step_repeat')[0].dispose(true)")
    assert save(app)[0][0]["actions"][0]["loop_mode"] == "once"
    edit(app, "automouse_sequence", "MODE", "count")
    save(app)
    assert app.page.evaluate("api.appState.global_settings.loop_mode") == "count"


def test_블록에서_사이클_이름을_바꿔도_실행_순서에_남는다(app):
    rows = [{"type": "cycle", "cycle_index": i, "loop_mode": "once"} for i in (1, 0)]
    load(app, [{"name": name, "loop_mode": "once", "actions": []} for name in ("가", "나")], rows, [])
    edit(app, "automouse_cycle_start", "NAME", "다")
    edit(app, "automouse_cycle_start", "NAME", "라", 1)
    for _ in range(2):
        cycles, sequence, *_rest = save(app)
        assert [cycles[row["cycle_index"]]["name"] for row in sequence] == ["라", "다"]
        edit(app, "automouse_seq_cycle", "WAIT", "4")
    for name in ("라", "마"):                                  # 겹치는 이름에는 서버가 번호를 붙인다
        edit(app, "automouse_cycle_start", "NAME", name)
        cycles, sequence, *_rest = save(app)
        assert [row["cycle_index"] for row in sequence] == [1, 0]
    assert [cycle["name"] for cycle in cycles] == ["마", "라"]


@pytest.mark.parametrize("cycles, sequence", [
    ([{"name": "같음", "actions": []}, {"name": "같음", "actions": []}], True),             # 이름으로 고르므로 다른 사이클이 된다
    ([{"name": "옛 행", "loop_mode": "once", "actions": ["a", {"action_id": "a", **WAIT}]}], False),   # 글자 하나로 적힌 옛 행
    ([{"name": "갈래", "actions": [{**TRIGGER, "cond_index": 0, "check_once": True}, {"type": "trigger_end"}]}], False),
])
def test_못_그리는_것은_잠겨서_그대로_남는다(app, cycles, sequence):
    rows = [{"type": "cycle", "cycle_index": i, "loop_mode": "once"} for i in range(len(cycles))]
    before = copy.deepcopy([cycles, rows])
    load(app, cycles, rows, [condition(var_value=5)])
    assert locked(app) == 1
    if sequence:
        edit(app, "automouse_cycle_start", "NAME", "새 이름")
        before[0][0]["name"] = "새 이름"
    else:
        edit(app, "automouse_seq_cycle", "WAIT", "4")
        before[1][0]["interval"] = 4
    got = save(app)
    assert got[0] == before[0]
    assert [r["cycle_index"] for r in got[1]] == [r["cycle_index"] for r in before[1]]


# ---- 대기·반복 블록: 저장된 줄은 언제나 '블록에 보이는 것'과 같다 ----
HIDDEN = {"interval": 30, "interval_unit": "s", "interval_min": 7, "interval_max": 9, "interval_min_unit": "m", "interval_max_unit": "h",
          "sequence_type": "arithmetic", "seq_start": 5, "seq_step": 6, "seq_custom": "9, 9", "interval_expression": "1+1",
          "interval_expr_unit": "m", "loop_mode": "once", "loop_count": 7, "loop_duration": 12, "loop_duration_unit": "h"}
NEW_WAIT = {"interval_mode": "fixed", "interval": 1.0, "interval_unit": "s"}          # 대기 블록이 없는 새 액션
NEW_LOOP = {"loop_mode": "once", "loop_count": 1}
WAITS = {       # 방식: (저장된 칸, 블록을 그 방식으로 바꾸는 순서, 그때 블록에 보이는 값)
    "고정": ({"interval_mode": "fixed", "interval": 30, "interval_unit": "m"}, [("MODE", "fixed")], {"interval_mode": "fixed", "interval": 1, "interval_unit": "ms"}),
    "랜덤": ({"interval_mode": "random", "interval_min": 1, "interval_max": 2, "interval_min_unit": "s", "interval_max_unit": "m"}, [("MODE", "random")],
           {"interval_mode": "random", "interval_min": 0.5, "interval_max": 2, "interval_min_unit": "ms", "interval_max_unit": "ms"}),
    "등차": ({"interval_mode": "sequence", "sequence_type": "arithmetic", "seq_start": 3, "seq_step": 4, "interval_unit": "s"},
           [("MODE", "sequence"), ("SEQ_TYPE", "arithmetic")],
           {"interval_mode": "sequence", "sequence_type": "arithmetic", "seq_start": 1, "seq_step": 0.5, "interval_unit": "s"}),
    "직접 입력": ({"interval_mode": "sequence", "sequence_type": "custom", "seq_custom": "1, 2, 3", "interval_unit": "s"},
              [("MODE", "sequence"), ("SEQ_TYPE", "custom")],
              {"interval_mode": "sequence", "sequence_type": "custom", "seq_custom": "1.0, 2.0, 0.5", "interval_unit": "s"}),
}
WAIT_ZERO = {"고정": {"SECONDS": "interval"}, "랜덤": {"MIN": "interval_min", "MAX": "interval_max"},
             "등차": {"SEQ_START": "seq_start", "SEQ_STEP": "seq_step"}, "직접 입력": {}}
LOOPS = {
    "횟수": ({"loop_mode": "count", "loop_count": 3}, [("REPEAT_MODE", "count")], {"loop_mode": "count", "loop_count": 1}),
    "시간": ({"loop_mode": "duration", "loop_duration": 5, "loop_duration_unit": "m"}, [("REPEAT_MODE", "duration")],
           {"loop_mode": "duration", "loop_duration": 10, "loop_duration_unit": "ms"}),
}
LOOP_ZERO = {"횟수": {"COUNT": "loop_count"}, "시간": {"DURATION": "loop_duration"}}
GROUPS = {"automouse_wait": (WAITS, NEW_WAIT, WAIT_ZERO, ("interval", "seq")), "automouse_step_repeat": (LOOPS, NEW_LOOP, LOOP_ZERO, ("loop_",))}
CHANGES = [(kind, before, after) for kind, (modes, *_rest) in GROUPS.items() for before in modes for after in ["지우기", *modes] if before != after]


def remove(app, kind, nth=0, heal=True):
    """블록을 눌러 Delete - 이어진 블록을 붙이는 일까지 한 번의 편집이다."""
    app.page.evaluate("""([k, n, heal]) => { Blockly.Events.setGroup(true);
        OrnelBlocks.getWorkspace().getBlocksByType(k, true)[n].dispose(heal); Blockly.Events.setGroup(false); }""", [kind, nth, heal])


def owned(row, kind):
    return {key: value for key, value in row.items() if key.startswith(GROUPS[kind][3])}


def open_row(app, kind, mode):
    row = {"action_id": "a", "zz": "모르는 칸", **HIDDEN, "interval_mode": "fixed", **GROUPS[kind][0][mode][0]}
    load(app, [{"name": "사이클 1", "loop_mode": "once", "actions": [row]}], [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [])
    assert locked(app) == 0
    return row


def shows(app, kind, want):
    """다시 그린 블록이 같은 값을 보이는가 - 숨은 옛 값이 남았으면 여기서 드러난다."""
    app.server.engine.cycles[0]["name"] += "!"                 # 밖에서 바뀌어야 다시 그린다
    redraw(app)
    blocks = app.page.evaluate("k => OrnelBlocks.getWorkspace().getBlocksByType(k).length", kind)
    return blocks == want


@pytest.mark.parametrize("kind, before, after", CHANGES)
def test_대기와_반복은_블록에_보이는_대로_저장된다(app, kind, before, after):
    modes, new, _zero, _keys = GROUPS[kind]
    row = open_row(app, kind, before)
    if after == "지우기":
        remove(app, kind)
        shown = new
    else:
        for field, value in modes[after][1]:
            edit(app, kind, field, value)
            app.page.wait_for_timeout(50)
        shown = modes[after][2]
    saved = save(app)[0][0]["actions"][0]
    got = owned(saved, kind)
    assert {key: got.get(key) for key in shown} == shown
    # 안 보이는 칸에는 옛 값이 하나도 없다. 다른 묶음의 칸과 모르는 칸은 그대로다.
    fresh = {"interval": 1.0, "interval_unit": "s", "interval_min": 0.5, "interval_max": 2.0, "interval_min_unit": "s", "interval_max_unit": "s",
             "loop_count": 1, "loop_duration": 60.0, "loop_duration_unit": "s"}
    assert {key: value for key, value in got.items() if key not in shown and value != fresh.get(key)} == {}
    assert {k: v for k, v in saved.items() if k not in got} == {k: v for k, v in row.items() if k not in owned(row, kind)}
    if after == "지우기":                                       # Ctrl+Z
        app.page.evaluate("OrnelBlocks.undo()")
        assert save(app)[0][0]["actions"][0] == row
    else:
        assert shows(app, kind, 0 if shown == {"loop_mode": "count", "loop_count": 1} else 1)


@pytest.mark.parametrize("kind, before, after", [c for c in CHANGES if c[2] != "지우기"])
def test_방식을_바꾼_뒤_적은_0도_저장된다(app, kind, before, after):
    """지금 보이는 칸에 0을 적으면 0이다(횟수처럼 0이 없는 칸은 블록이 1로 고쳐 보인다)."""
    open_row(app, kind, before)
    for field, value in GROUPS[kind][0][after][1]:
        edit(app, kind, field, value)
        app.page.wait_for_timeout(50)
    save(app)
    fields = GROUPS[kind][2][after]
    for field in fields:
        edit(app, kind, field, "0")
    shown = app.page.evaluate("([k, fs]) => fs.map(f => OrnelBlocks.getWorkspace().getBlocksByType(k)[0].getFieldValue(f))", [kind, list(fields)])
    row = save(app)[0][0]["actions"][0]
    assert [row[key] for key in fields.values()] == shown
    assert all(value == (1 if field == "COUNT" else 0) for field, value in zip(fields, shown))


@pytest.mark.parametrize("kind, mode", [(kind, mode) for kind, (modes, *_rest) in GROUPS.items() for mode in modes])
def test_방식을_그대로_두고_0을_적으면_그_칸만_바뀐다(app, kind, mode):
    row = open_row(app, kind, mode)
    for field, key in GROUPS[kind][2][mode].items():
        edit(app, kind, field, "0")
        row[key] = 1 if field == "COUNT" else 0
    assert save(app)[0][0]["actions"][0] == row


def test_수식_대기가_있는_사이클은_잠겨서_바뀌지_않는다(app):
    row = {"action_id": "a", **HIDDEN, "interval_mode": "expr"}
    cycles = [{"name": "수식", "loop_mode": "once", "actions": [dict(row)]}, {"name": "나", "loop_mode": "once", "actions": []}]
    load(app, cycles, [{"type": "cycle", "cycle_index": 1, "loop_mode": "once"}], [])
    assert locked(app) == 1
    edit(app, "automouse_cycle_start", "NAME", "다")
    assert save(app)[0][0]["actions"] == [row]


CYCLE_LOOPS = {"횟수": ("count", {"COUNT": "loop_count"}), "시간": ("duration", {"DURATION": "loop_duration"})}


@pytest.mark.parametrize("before", ["횟수", "시간"])
@pytest.mark.parametrize("after", ["지우기", "횟수", "시간"])
@pytest.mark.parametrize("kind", ["automouse_repeat", "automouse_sequence"])
def test_사이클과_전체_반복도_블록에_보이는_대로_저장된다(app, kind, before, after):
    whole = kind == "automouse_sequence"
    if whole and after == "지우기":
        after = "무한"
    loop = {"loop_mode": CYCLE_LOOPS[before][0], "loop_count": 7, "loop_duration": 12.0, "loop_duration_unit": "m"}
    engine = app.server.engine
    engine.global_loop_mode, engine.global_loop_count, engine.global_loop_duration, engine.global_loop_duration_unit = (
        loop.values() if whole else ("infinite", 1, 60.0, "s"))
    load(app, [{"name": "가", **({} if whole else loop), "actions": [{"action_id": "a", **WAIT}]}], [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [])

    def stored():
        save(app)
        return ([engine.global_loop_mode, engine.global_loop_count, engine.global_loop_duration, engine.global_loop_duration_unit] if whole
                else [engine.cycles[0].get(key) for key in loop])
    if after in CYCLE_LOOPS:
        edit(app, kind, "MODE" if whole else "REPEAT_MODE", CYCLE_LOOPS[after][0])
        app.page.wait_for_timeout(50)
        field, = CYCLE_LOOPS[after][1]
        for typed in (None, "3", "2.5", "0"):
            if typed is not None:
                edit(app, kind, field, typed)
            shown = app.page.evaluate("([k, f]) => OrnelBlocks.getWorkspace().getBlocksByType(k)[0].getFieldValue(f)", [kind, field])
            mode, count, duration, unit = stored()
            assert mode == CYCLE_LOOPS[after][0] and shown == (count if after == "횟수" else duration)
            assert after == "횟수" or unit == app.page.evaluate("k => OrnelBlocks.getWorkspace().getBlocksByType(k)[0].getFieldValue('DURATION_UNIT')", kind)
    elif whole:
        edit(app, kind, "MODE", "infinite")
        assert stored()[0] == "infinite"
    else:
        app.page.evaluate("""k => { const b = OrnelBlocks.getWorkspace().getBlocksByType(k)[0], up = b.getParent(), inside = b.getInputTargetBlock('DO');
            inside.previousConnection.disconnect(); b.dispose(); up.getInput('BODY').connection.connect(inside.previousConnection); }""", kind)
        assert stored()[0] == "once"


def test_고른_종류가_저장된다(app):
    load(app, [{"name": "가", "loop_mode": "once", "actions": [{"action_id": "a", **WAIT}, {"action_id": "s", **WAIT}]}],
         [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [])
    app.server.engine.actions["a"]["name"] = "좌클릭 3"
    app.server.engine.actions["s"] = {"id": "s", "name": "내 스크롤", "type": "scroll_up", "coords": [[1, 2]], "scroll_amount": 4, "memo": "메모"}
    redraw(app)
    edit(app, "automouse_click", "BTN", "right")
    edit(app, "automouse_scroll", "DIR", "scroll_down")
    actions = save(app)[3]
    assert (actions["a"]["type"], actions["a"]["name"], actions["a"]["memo"]) == ("right", "우클릭", "메모")     # 자동 이름만 따라간다
    assert (actions["s"]["type"], actions["s"]["name"], actions["s"]["scroll_amount"], actions["s"]["memo"]) == ("scroll_down", "내 스크롤", 4, "메모")
    refused = app.server.edit_action(app.server.ActionEditRequest(action_id="a", action_type="drag", memo="바뀌면 안 됨"))
    assert refused["status"] == "error" and app.server.engine.actions["a"]["memo"] == "메모"


def test_지운_사이클을_되살리면_모든_설정이_돌아온다(app):
    binding = {"enabled": True, "title_pattern": "메모장", "process_name": "", "align_enabled": False}
    second = {"name": "나", "loop_mode": "once", "loop_count": 7, "repeat_interval_mode": "random", "repeat_interval_min": 1, "repeat_interval_max": 2,
              "window_binding": binding, "action_order_str": "", "zz": "모르는 칸", "actions": [{"action_id": "a", **WAIT, "zz": 1}]}
    cycles = [{"name": name, "loop_mode": "once", "actions": []} for name in ("가", "다")]
    watch = {**TRIGGER, "condition_index": 0, "trigger_mode": "always", "target_type": "cycle", "target_index": 1, "is_background": True}
    for others in (cycles, cycles[:1], []):         # 마지막 하나였을 때는 지워지지 않고 연결이 남는다
        load(app, [*copy.deepcopy(others[:1]), copy.deepcopy(second), *copy.deepcopy(others[1:])],
             [dict(watch, target_index=min(1, len(others)))], [condition(var_value=5)])
        nth = min(1, len(others))
        remove(app, "automouse_cycle_start", nth, heal=False)
        cycles_now, sequence, *_rest = save(app, "" if others else "최소 1개의 사이클")
        assert [c["name"] for c in cycles_now] == ([c["name"] for c in others] or ["나"])
        if others:
            assert sequence[0]["target_type"] == "none"          # 첫 사이클을 대신 실행하지 않는다
        app.page.evaluate("OrnelBlocks.undo()")
        cycles_now, sequence, *_rest = save(app)
        back = next(c for c in cycles_now if c["name"] == "나")
        assert diffs(back, second) == []
        assert (sequence[0]["target_type"], cycles_now[sequence[0]["target_index"]]["name"]) == ("cycle", "나")


def test_같은_액션을_쓰는_블록은_서로의_값을_되돌리지_않는다(app):
    rows = [{"name": name, "loop_mode": "once", "actions": [{"action_id": "a", **WAIT}]} for name in ("가", "나")]
    load(app, rows, [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [])

    def shown(field):
        return app.page.evaluate("f => OrnelBlocks.getWorkspace().getBlocksByType('automouse_click', true).map(b => b.getFieldValue(f))", field)
    edit(app, "automouse_click", "X", "55")
    assert save(app)[3]["a"]["coords"] == [[55, 20]] and shown("X") == [55, 55]
    edit(app, "automouse_click", "Y", "66", 1)
    assert save(app)[3]["a"]["coords"] == [[55, 66]] and shown("Y") == [66, 66]
    edit(app, "automouse_click", "X", "77")                # 저장하기 전에 두 블록을 고쳐도 둘 다 남는다
    edit(app, "automouse_click", "Y", "88", 1)
    assert save(app)[3]["a"]["coords"] == [[77, 88]] and (shown("X"), shown("Y")) == ([77, 77], [88, 88])
    edit(app, "automouse_click", "BTN", "right", 1)
    assert save(app)[3]["a"]["type"] == "right" and shown("BTN") == ["right", "right"]
    app.page.evaluate("OrnelBlocks.undo()")
    assert save(app)[3]["a"]["type"] == "single" and shown("BTN") == ["single", "single"]


def test_같은_조건을_쓰는_블록은_서로의_값을_되돌리지_않는다(app):
    steps = [{**TRIGGER, "cond_index": 0}, {"type": "trigger_end"}]
    load(app, [{"name": name, "loop_mode": "once", "actions": copy.deepcopy(steps)} for name in ("가", "나")],
         [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [condition(var_value=5)])
    edit(app, "automouse_condition", "VAR_NAME", "합계")
    save(app)
    edit(app, "automouse_condition", "VAR_VALUE", "9", 1)
    cond = save(app)[2][0]
    assert (cond["var_name"], cond["var_value"]) == ("합계", 9)
    edit(app, "automouse_condition", "COND_TYPE", "time")
    app.page.wait_for_timeout(50)
    edit(app, "automouse_condition", "TIME_MODE", "daily")
    app.page.wait_for_timeout(50)
    edit(app, "automouse_condition", "TIME_CLOCK", "09:00:00")
    save(app)
    kinds = app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_condition', true).map(b => [b.getFieldValue('COND_TYPE'), b.getFieldValue('TIME_CLOCK')])")
    assert kinds == [["time", "09:00:00"]] * 2


def test_글자를_둘로_늘리면_보이는_판정_방식이_저장된다(app):
    text = {"cond_type": "text", "name": "글자", "trigger_mode": "always", "texts": ["가"], "match_mode": "all"}
    load(app, [{"name": "가", "loop_mode": "once", "actions": [{**TRIGGER, "cond_index": 0}, {"type": "trigger_end"}]}],
         [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [text])
    edit(app, "automouse_condition", "TEXT_TARGET", "나")
    assert save(app)[2][0]["match_mode"] == "all"               # 보이지 않는 칸은 그대로 둔다
    app.page.evaluate("""() => { const b = OrnelBlocks.getWorkspace().getBlocksByType('automouse_condition')[0];
        b.textsData_ = ['가', '나']; b.updateShape_('text'); b.setFieldValue('appear', 'TRIGGER_MODE'); }""")
    shown = app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_condition')[0].getFieldValue('MATCH_MODE')")
    cond = save(app)[2][0]
    assert cond["texts"] == ["가", "나"] and cond["match_mode"] == shown == "any"


def test_숨어_있던_순서_칸을_다시_보이면_보이는_값이_저장된다(app):
    step = {**TRIGGER, "cond_index": 0, "not_detected_action": "change_order", "new_order": "3-2", "change_order_loop_mode": "count", "change_order_loop_val": 2}
    load(app, [{"name": "가", "loop_mode": "once", "actions": [step, {"type": "trigger_end"}]}],
         [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}], [condition(var_value=5)])
    edit(app, "automouse_trigger", "TIMEOUT", "8")
    assert save(app)[0][0]["actions"][0] == {**step, "timeout": 8}
    edit(app, "automouse_trigger", "AFTER", "change_order")
    app.page.wait_for_timeout(50)
    row = save(app)[0][0]["actions"][0]
    assert [row["new_order"], row["change_order_loop_mode"], row["change_order_loop_val"]] == app.page.evaluate(
        "['NEW_ORDER', 'CHANGE_ORDER_MODE', 'CHANGE_ORDER_VAL'].map(f => OrnelBlocks.getWorkspace().getBlocksByType('automouse_trigger')[0].getFieldValue(f))")
