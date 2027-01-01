# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""홈 한 목록에서 고치기(구조 정리 B 2단계): 사이클 나누기·위 사이클과 합치기·줄을 옆 사이클로 옮기기.

지키는 약속: **나누기와 합치기는 매크로가 도는 순서를 바꾸지 않는다.** 화면에서 사이클 테두리만 바뀌는 일인데 속에서는
사이클을 둘로 쪼개거나 하나로 붙이므로, 진짜 엔진(_macro_loop)을 돌려 앞뒤로 실행된 액션의 순서가 같은지 본다.
순서나 횟수가 달라질 수밖에 없는 경우(반복이 걸린 사이클, 다른 창, 두 군데서 쓰는 사이클)는 고치지 않고 까닭을 말한다.
"""
import copy
import os
import tempfile

from macro_core import MacroEngine

ACTIONS = {k: {"id": k, "name": k, "type": "single", "coords": [[1, 1]]} for k in "abcdef"}
CONDS = [{"cond_type": "variable", "name": "ok", "var_name": "ok", "var_operator": "==", "var_value": 1}]


def step(k):
    return {"action_id": k}


TRIG, END = {"type": "trigger", "cond_index": 0}, {"type": "trigger_end"}


def run(ci, **fields):
    return dict({"type": "cycle", "cycle_index": ci}, **fields)


def _server(cycles, sequence):
    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_test_onelist_")
    import backend.server as srv
    srv.engine = MacroEngine()
    e = srv.engine
    e.update_status = lambda m: None
    e.actions = copy.deepcopy(ACTIONS)
    e.action_order = list(ACTIONS)
    e.conditions = copy.deepcopy(CONDS)
    e.cycles = [dict(srv._blank_cycle(), name=f"사이클 {i + 1}", **copy.deepcopy(c)) for i, c in enumerate(cycles)]
    e.global_sequence = copy.deepcopy(sequence)
    e.global_cycles = []
    e.global_monitors = []
    e.current_cycle_idx = 0
    e.global_loop_mode, e.global_loop_count = "count", 1
    srv.undo_history.clear()
    return srv


def _trace(srv):
    """진짜 _macro_loop가 실행한 것을 순서대로: 액션 id, 사이클 트리거('trig'), 실행 흐름의 기다리기('wait')."""
    src = srv.engine
    engine = MacroEngine(update_status_callback=lambda message: None)
    for name in ("actions", "conditions", "cycles", "global_sequence", "global_cycles"):
        setattr(engine, name, copy.deepcopy(getattr(src, name)))
    engine.global_loop_mode, engine.global_loop_count = "count", 1
    engine.variables = {"ok": 1}
    engine._is_running_value = True
    seen, cur = [], {"cycle": None}
    real_cycle = engine._execute_cycle_logic

    def cycle(index):
        cur["cycle"] = index
        real_cycle(index)
        assert len(seen) < 5000, "끝나지 않는다"

    def raw_step():
        return engine.cycles[cur["cycle"]]["actions"][engine._current_step_raw_index]

    engine._execute_cycle_logic = cycle
    engine._run_action_with_retry = lambda *_a, **_k: seen.append(raw_step()["action_id"])
    engine._execute_trigger_block = lambda *_a, **_k: seen.append("trig")
    engine._apply_var_edit = lambda cfg: None
    engine._execute_sequence_trigger = lambda item: seen.append("wait")
    engine._sleep_with_check = lambda *_a, **_k: None
    engine._check_global_duration = lambda: None
    engine._checkpoint_progress = lambda *_a, **_k: None
    engine._complete_run = lambda _m: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda *_a, **_k: None
    engine._macro_loop()
    return seen


WAIT = {"type": "trigger", "condition_index": 0, "target_type": "none"}
WATCH = {"type": "trigger", "condition_index": 0, "is_background": True, "target_type": "none"}


def _basic():
    return _server([{"actions": [step("a"), TRIG, END, step("b"), step("c")]}, {"actions": [step("d"), step("e")]}],
                   [WAIT, run(0), WATCH, run(1)])


# ── 나누기 ──────────────────────────────────────────────────────────────────

def test_나누면_도는_순서는_그대로이고_사이클만_둘이_된다():
    srv = _basic()
    before = _trace(srv)
    assert before == ["wait", "a", "trig", "b", "c", "d", "e"]
    res = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=3))        # b부터 아래
    # 새 사이클 이름은 첫 줄 이름으로(7차 #9 - '사이클 1 2'는 뜻을 몰랐고 두 번 나누면 화면 순서와 번호가 거꾸로였다)
    assert res["status"] == "split" and res["name"] == "b부터"
    e = srv.engine
    # 새 액션은 나눈 아래 사이클(원래 사이클의 끝)에 붙는다(7차 #11 - 첫 사이클 끝에 남아 되풀이 사이클 앞에 들어갔다)
    assert e.current_cycle_idx == 2
    assert [s.get("action_id") for s in e.cycles[0]["actions"] if s.get("action_id")] == ["a"]
    assert [s.get("action_id") for s in e.cycles[2]["actions"]] == ["b", "c"]
    assert [i.get("cycle_index") for i in e.global_sequence if i.get("type") == "cycle"] == [0, 2, 1], "새 사이클은 바로 다음 줄에 놓인다"
    assert _trace(srv) == before


def test_두_번_나누면_이름이_화면_순서대로_읽히고_겹치면_번호():
    srv = _server([{"actions": [step("a"), step("b"), step("c"), step("b")]}], [run(0)])
    srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=3))              # 마지막 b부터
    srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=1))              # 가운데 b부터
    e = srv.engine
    order = [e.cycles[i["cycle_index"]]["name"] for i in e.global_sequence if i.get("type") == "cycle"]
    assert order == ["사이클 1", "b부터 2", "b부터"]
    assert e.current_cycle_idx == 1, "현재 사이클(맨 끝 사이클)이 아닌 사이클을 분리하면 새 액션 위치는 그대로"


def test_트리거_짝_사이에서_나눠도_짝이_맞는다():
    srv = _server([{"actions": [step("a"), TRIG, step("b"), END, step("c")]}], [run(0)])
    before = _trace(srv)
    res = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=2))        # 짝 사이의 b부터
    assert res["status"] == "split"
    for cyc in srv.engine.cycles:
        kinds = [s.get("type") for s in cyc["actions"]]
        assert kinds.count("trigger") == kinds.count("trigger_end"), kinds
    assert _trace(srv) == before


def test_나눈_새_사이클은_같은_창_안에서를_따라가고_되풀이하는_사이클은_나누지_않는다():
    wb = {"enabled": True, "title_pattern": "메모장", "process_name": ""}
    srv = _server([{"actions": [step("a"), step("b")], "window_binding": wb}], [run(0)])
    res = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=1))
    assert res["status"] == "split"
    e = srv.engine
    assert e.cycles[1]["window_binding"]["title_pattern"] == "메모장" and e.cycles[1]["window_binding"]["enabled"] is True
    # 되풀이하는 사이클을 나누면 a b a b a b가 a a a b가 된다(디버깅 7차 실측) - 예전엔 '반복은 위에만 남는다'며 해 줬다. 이제 거절.
    srv = _server([{"actions": [step("a"), step("b")], "window_binding": wb}], [run(0, loop_mode="count", loop_count=3)])
    snapshot = copy.deepcopy((srv.engine.cycles, srv.engine.global_sequence))
    res = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=1))
    assert res["status"] == "error" and "반복하는 사이클" in res["message"]
    assert (srv.engine.cycles, srv.engine.global_sequence) == snapshot


def test_나눌_수_없는_경우는_아무것도_바꾸지_않고_까닭을_말한다():
    cases = [
        (lambda: _basic(), 0, 0, "둘째 줄부터"),                                              # 첫 줄
        (lambda: _basic(), 0, 2, "둘째 줄부터"),                                              # 구조 표시(trigger_end)
        (lambda: _server([{"actions": [step("a"), step("b")]}], [run(0), run(0)]), 0, 1, "두 곳 이상"),
        (lambda: _server([{"actions": [step("a"), step("b")], "action_order_str": "2-1"}], [run(0)]), 0, 1, "사용자 지정 순서"),
        (lambda: _server([{"actions": [step("a"), step("b")]}, {"actions": [step("c")]}],
                 [run(0), dict(WAIT, target_type="cycle", target_index=0), run(1)]), 0, 1, "두 곳 이상"),
    ]
    for make, ci, si, word in cases:
        srv = make()                                  # 서버 모듈은 하나라 그때그때 만든다
        snapshot = copy.deepcopy((srv.engine.cycles, srv.engine.global_sequence))
        res = srv.split_cycle(srv.CycleSplitRequest(cycle_index=ci, step_index=si))
        assert res["status"] == "error" and word in res["message"], res
        assert (srv.engine.cycles, srv.engine.global_sequence) == snapshot


def test_실행_흐름에_없는_사이클을_나누면_새_것도_넣지_않는다():
    srv = _server([{"actions": [step("a")]}, {"actions": [step("b"), step("c")]}], [run(0)])
    res = srv.split_cycle(srv.CycleSplitRequest(cycle_index=1, step_index=1))
    assert res["status"] == "split" and "실행 순서에 추가하지 않았습니다" in res["note"]
    assert len(srv.engine.global_sequence) == 1


# ── 합치기 ──────────────────────────────────────────────────────────────────

def test_합치면_도는_순서는_그대로이고_번호를_가리키던_곳도_맞는다():
    srv = _server([{"actions": [step("a")]}, {"actions": [step("b"), TRIG, END]}, {"actions": [step("c")]}],
                  [run(0), WATCH, run(1), dict(WAIT, target_type="cycle", target_index=2), run(2)])
    # 사이클 3(번호 2)은 트리거가 따로 실행한다 - 0·1을 합쳐도 그 대상은 같은 사이클을 가리켜야 한다
    srv.engine.global_sequence[4] = run(2)
    srv.engine.global_sequence.pop()                      # 흐름: 0, 감시, 1, 기다리기(→사이클 3 먼저 실행)
    before = _trace(srv)
    res = srv.merge_cycle_into_above(srv.CycleMergeRequest(cycle_index=1))
    assert res == {"status": "merged", "index": 0}
    e = srv.engine
    assert len(e.cycles) == 2 and [s.get("action_id") for s in e.cycles[0]["actions"] if s.get("action_id")] == ["a", "b"]
    assert [i.get("cycle_index") for i in e.global_sequence if i.get("type", "cycle") == "cycle"] == [0]
    wait = [i for i in e.global_sequence if i.get("type") == "trigger" and not i.get("is_background")][0]
    assert wait["target_index"] == 1 and e.cycles[1]["actions"][0]["action_id"] == "c", "트리거 대상 번호가 당겨지지 않았다"
    assert _trace(srv) == before


def test_나눴다가_합치면_원래대로():
    srv = _basic()
    original = copy.deepcopy(srv.engine.cycles[0]["actions"])
    before = _trace(srv)
    new = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=3))["index"]
    res = srv.merge_cycle_into_above(srv.CycleMergeRequest(cycle_index=new))
    assert res["status"] == "merged"
    assert srv.engine.cycles[0]["actions"] == original and len(srv.engine.cycles) == 2
    assert _trace(srv) == before


def test_합치면_횟수나_창이_달라지는_경우는_거절한다():
    wb = {"enabled": True, "title_pattern": "메모장", "process_name": ""}
    two = lambda **second: [{"actions": [step("a")]}, dict({"actions": [step("b")]}, **second)]
    cases = [
        (lambda: _server(two(), [run(0), run(1, loop_mode="count", loop_count=3)]), 1, "반복·대기"),
        (lambda: _server(two(), [run(0, interval=2), run(1)]), 1, "반복·대기"),
        (lambda: _server(two(loop_mode="count", loop_count=2), [run(0), run(1)]), 1, "반복·대기"),
        (lambda: _server(two(window_binding=wb), [run(0), run(1)]), 1, "창 안에서"),
        (lambda: _server(two(), [run(0), WAIT, run(1)]), 1, "바로 위가 사이클이 아니"),
        (lambda: _server(two(), [run(0), run(1)]), 0, "바로 위가 사이클이 아니"),
        (lambda: _server(two(), [run(0), run(1), run(1)]), 1, "한 번만"),
        (lambda: _server(two(), [run(0), run(1), run(0)]), 1, "다른 곳"),
    ]
    for make, ci, word in cases:
        srv = make()
        snapshot = copy.deepcopy((srv.engine.cycles, srv.engine.global_sequence))
        res = srv.merge_cycle_into_above(srv.CycleMergeRequest(cycle_index=ci))
        assert res["status"] == "error" and word in res["message"], res
        assert (srv.engine.cycles, srv.engine.global_sequence) == snapshot


def test_같은_창_안에서끼리는_합친다():
    wb = {"enabled": True, "title_pattern": "메모장", "process_name": ""}
    srv = _server([{"actions": [step("a")], "window_binding": wb}, {"actions": [step("b")], "window_binding": dict(wb)}], [run(0), run(1)])
    assert srv.merge_cycle_into_above(srv.CycleMergeRequest(cycle_index=1))["status"] == "merged"
    assert srv.engine.cycles[0]["window_binding"]["enabled"] is True


def test_새_액션이_들어갈_사이클이_합쳐지면_합쳐진_사이클을_따라간다():
    srv = _server([{"actions": [step("a")]}, {"actions": [step("b")]}, {"actions": [step("c")]}], [run(2), run(0), run(1)])
    srv.engine.current_cycle_idx = 0
    assert srv.merge_cycle_into_above(srv.CycleMergeRequest(cycle_index=0)) == {"status": "merged", "index": 1}
    assert srv.engine.current_cycle_idx == 1 and [s["action_id"] for s in srv.engine.cycles[1]["actions"]] == ["c", "a"]


# ── 옆 사이클로 옮기기 ────────────────────────────────────────────────────────

def test_줄을_옆_사이클의_맨_앞이나_맨_끝으로_옮긴다():
    srv = _basic()
    res = srv.transfer_cycle_step(srv.CycleStepTransferRequest(cycle_index=0, step_index=4, to_cycle_index=1, to_end=False))
    assert res["status"] == "moved"
    assert _trace(srv) == ["wait", "a", "trig", "b", "c", "d", "e"], "마지막 줄을 다음 사이클 맨 앞으로 - 실행되는 순서는 같다"
    assert [s["action_id"] for s in srv.engine.cycles[1]["actions"]] == ["c", "d", "e"]
    srv.transfer_cycle_step(srv.CycleStepTransferRequest(cycle_index=1, step_index=0, to_cycle_index=0, to_end=True))
    assert [s.get("action_id") for s in srv.engine.cycles[0]["actions"] if s.get("action_id")] == ["a", "b", "c"]


def test_트리거는_짝과_함께_옮겨진다():
    srv = _basic()
    res = srv.transfer_cycle_step(srv.CycleStepTransferRequest(cycle_index=0, step_index=1, to_cycle_index=1, to_end=True))
    assert res["status"] == "moved"
    assert [s.get("type") for s in srv.engine.cycles[0]["actions"]] == [None, None, None]
    assert [s.get("type") for s in srv.engine.cycles[1]["actions"]][-2:] == ["trigger", "trigger_end"]


def test_옮길_수_없는_줄은_거절한다():
    srv = _basic()
    T = srv.CycleStepTransferRequest
    assert srv.transfer_cycle_step(T(cycle_index=0, step_index=2, to_cycle_index=1))["status"] == "error"      # trigger_end
    assert srv.transfer_cycle_step(T(cycle_index=0, step_index=9, to_cycle_index=1))["status"] == "error"
    assert srv.transfer_cycle_step(T(cycle_index=0, step_index=0, to_cycle_index=0))["status"] == "error"
    assert srv.transfer_cycle_step(T(cycle_index=0, step_index=0, to_cycle_index=5))["status"] == "error"


# ── 이 줄만 되풀이 ──────────────────────────────────────────────────────────

def test_가운데_줄만_따로_사이클이_되고_도는_순서는_그대로다():
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}, {"actions": [step("d")]}], [run(0), run(1)])
    before = _trace(srv)
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1))
    assert res["status"] == "isolated" and res["changed"] is True
    e = srv.engine
    own = res["cycle_index"]
    assert [s["action_id"] for s in e.cycles[own]["actions"]] == ["b"], "그 줄만 들어 있어야 한다"
    assert e.global_sequence[res["sequence_index"]]["cycle_index"] == own
    order = [i["cycle_index"] for i in e.global_sequence]
    assert [[s["action_id"] for s in e.cycles[ci]["actions"]] for ci in order] == [["a"], ["b"], ["c"], ["d"]]
    assert _trace(srv) == before
    # 그 사이클에만 3번을 주면 그 줄만 3번 돈다
    e.global_sequence[res["sequence_index"]].update(loop_mode="count", loop_count=3)
    assert _trace(srv) == ["a", "b", "b", "b", "c", "d"]


def test_맨_위_맨_아래_혼자_있는_줄():
    srv = _server([{"actions": [step("a"), step("b")]}], [run(0)])
    first = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0))
    assert first["cycle_index"] == 0 and first["sequence_index"] == 0 and len(srv.engine.cycles) == 2
    srv = _server([{"actions": [step("a"), step("b")]}], [run(0)])
    last = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1))
    assert last["cycle_index"] == 1 and last["sequence_index"] == 1 and len(srv.engine.cycles) == 2
    srv = _server([{"actions": [step("a")]}], [run(0)])
    alone = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0))
    assert alone == {"status": "isolated", "cycle_index": 0, "sequence_index": 0, "changed": False, "count": 1}
    assert len(srv.engine.cycles) == 1, "이미 혼자인 줄은 분리하지 않는다"


def test_고른_여러_줄만_따로_사이클이_되고_도는_순서는_그대로다():
    """여러 줄 묶어 되풀이(7차 #8): 이어진 줄들만 한 사이클로. 트리거 짝(구조 표시)은 줄 수에 세지 않는다."""
    srv = _basic()
    before = _trace(srv)
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, end_step_index=3))   # trig ~ b
    assert res["status"] == "isolated" and res["changed"] is True and res["count"] == 2
    e = srv.engine
    own = res["cycle_index"]
    assert [s.get("action_id") or s["type"] for s in e.cycles[own]["actions"]] == ["trigger", "trigger_end", "b"]
    assert _trace(srv) == before
    e.global_sequence[res["sequence_index"]].update(loop_mode="count", loop_count=3)
    assert _trace(srv) == ["wait", "a", "trig", "b", "trig", "b", "trig", "b", "c", "d", "e"]
    # 맨 위부터·맨 아래까지 고르면 나머지 한쪽만 나뉜다
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0)])
    top = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0, end_step_index=1))
    assert top["cycle_index"] == 0 and [s["action_id"] for s in srv.engine.cycles[0]["actions"]] == ["a", "b"]
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0)])
    bottom = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, end_step_index=2))
    assert [s["action_id"] for s in srv.engine.cycles[bottom["cycle_index"]]["actions"]] == ["b", "c"]
    # 사이클 전체를 고르면 아무것도 나누지 않는다
    srv = _server([{"actions": [step("a"), step("b")]}], [run(0)])
    whole = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0, end_step_index=1))
    assert whole["changed"] is False and len(srv.engine.cycles) == 1
    # 거꾸로이거나 구조 표시면 거절하고 아무것도 바꾸지 않는다
    srv = _basic()
    assert srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=3, end_step_index=1))["status"] == "error"
    assert srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0, end_step_index=2))["status"] == "error"
    assert len(srv.engine.cycles) == 2


def test_이_줄만_되풀이를_못_하는_경우():
    srv = _server([{"actions": [step("a"), step("b")]}], [run(0), run(0)])
    assert "두 곳 이상" in srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1))["message"]
    srv = _server([{"actions": [step("a")]}, {"actions": [step("b"), step("c")]}], [run(0)])
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=1, step_index=1))
    assert res["status"] == "error" and "실행 순서에 없어" in res["message"] and len(srv.engine.cycles) == 2
    srv = _basic()
    assert srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=2))["status"] == "error"     # trigger_end


# ── 녹화 묶음(구조 표시)과 나누기 ─────────────────────────────────────────────
# 묶음 표시는 엔진이 건너뛴다(블록 화면·스크립트만 쓴다). 나눈 조각에 속이 빈 묶음(시작 바로 뒤에 끝)이 남으면 안 되고,
# 나눈 자리를 가로지르는 묶음은 두 조각 모두에 같은 이름으로 남는다. 어느 경우든 도는 순서는 그대로다.

GS = {"type": "record_group_start", "label": "녹화 1"}
GE = {"type": "record_group_end"}


def _kinds(steps):
    return [s.get("type") or s.get("action_id") for s in steps]


def _no_empty_group(steps):
    kinds = [s.get("type") for s in steps]
    assert kinds.count("record_group_start") == kinds.count("record_group_end"), kinds
    assert not any(a == "record_group_start" and b == "record_group_end" for a, b in zip(kinds, kinds[1:])), kinds


def _grouped():
    return _server([{"actions": [step("a"), GS, step("b"), step("c"), GE, step("d")]}], [run(0)])


def test_묶음_시작_바로_뒤에서_나누면_위_조각에_빈_묶음이_남지_않는다():
    srv = _grouped()
    before = _trace(srv)
    assert before == ["a", "b", "c", "d"]
    new = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=2))["index"]       # b부터(묶음 첫 줄)
    e = srv.engine
    assert _kinds(e.cycles[0]["actions"]) == ["a"], "빈 묶음 [시작, 끝]이 남았다"
    assert _kinds(e.cycles[new]["actions"]) == ["record_group_start", "b", "c", "record_group_end", "d"]
    for cyc in e.cycles:
        _no_empty_group(cyc["actions"])
    assert _trace(srv) == before


def test_묶음_끝_바로_앞뒤에서_나누면_묶음은_한쪽에만_있다():
    srv = _grouped()
    before = _trace(srv)
    new = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=5))["index"]       # 묶음 끝 바로 뒤 d부터
    e = srv.engine
    assert _kinds(e.cycles[0]["actions"]) == ["a", "record_group_start", "b", "c", "record_group_end"]
    assert _kinds(e.cycles[new]["actions"]) == ["d"], "아래 조각에 빈 묶음이 붙었다"
    assert _trace(srv) == before
    # 묶음의 마지막 줄(c, 끝 바로 앞)만 혼자 떼어도 어느 조각에도 빈 묶음이 없다
    srv = _grouped()
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=3))
    assert res["status"] == "isolated"
    for cyc in srv.engine.cycles:
        _no_empty_group(cyc["actions"])
    assert _trace(srv) == before


def test_나눈_자리를_가로지르는_묶음은_두_조각_모두에_남는다():
    srv = _grouped()
    before = _trace(srv)
    new = srv.split_cycle(srv.CycleSplitRequest(cycle_index=0, step_index=3))["index"]       # 묶음 가운데 c부터
    e = srv.engine
    assert _kinds(e.cycles[0]["actions"]) == ["a", "record_group_start", "b", "record_group_end"]
    assert _kinds(e.cycles[new]["actions"]) == ["record_group_start", "c", "record_group_end", "d"]
    assert e.cycles[new]["actions"][0]["label"] == "녹화 1", "아래 조각의 묶음도 같은 이름"
    assert e.cycles[new]["actions"][0] is not e.cycles[0]["actions"][1]
    assert _trace(srv) == before


def test_묶음_안의_줄만_되풀이해도_순서는_그대로고_빈_묶음이_없다():
    srv = _grouped()
    before = _trace(srv)
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=2))       # 묶음 첫 줄 b
    assert res["status"] == "isolated"
    e = srv.engine
    order = [e.cycles[i["cycle_index"]]["actions"] for i in e.global_sequence if i.get("type") == "cycle"]
    assert [_kinds(s) for s in order] == [["a"], ["record_group_start", "b", "record_group_end"],
                                         ["record_group_start", "c", "record_group_end", "d"]]
    assert _trace(srv) == before


def test_묶음의_마지막_줄을_옆_사이클로_옮기면_빈_묶음을_남기지_않는다():
    srv = _server([{"actions": [step("a"), GS, step("b"), GE]}, {"actions": [step("c")]}], [run(0), run(1)])
    before = _trace(srv)
    res = srv.transfer_cycle_step(srv.CycleStepTransferRequest(cycle_index=0, step_index=2, to_cycle_index=1, to_end=False))
    assert res["status"] == "moved"
    assert _kinds(srv.engine.cycles[0]["actions"]) == ["a"]
    assert _trace(srv) == before


def test_짝_맞추기는_빈_묶음만_빼고_트리거_짝은_그대로_둔다():
    srv = _server([{"actions": [step("a")]}], [run(0)])
    r = srv._rebalance_step_markers
    assert _kinds(r([step("a"), GS, GS, GE, GE])) == ["a"], "겹친 빈 묶음도 제외한다"
    assert _kinds(r([GE, step("c")])) == ["c"], "시작 없는 끝은 제외한다"
    assert _kinds(r([step("a"), GS])) == ["a"]
    assert _kinds(r([step("a"), TRIG])) == ["a", "trigger", "trigger_end"], "트리거는 보이는 줄 - 빈 짝도 남는다"
    assert _kinds(r([GS, TRIG, END, GE])) == ["record_group_start", "trigger", "trigger_end", "record_group_end"]


# ── 묶기 한 번에 횟수까지(2026-11-21 9차, "B + N1") ─────────────────────────────
# 예전엔 나누기(기록 1) → 창에서 횟수(기록 2)라, 창을 취소하면 나눈 것만 남고 ↩를 두 번 눌러야 원래대로였다.

def _undo_entries(srv):
    srv._settle_undo_for_display()
    return sum(len(srv.undo_history.entries(scope, "undo")) for scope in srv.UNDO_SCOPES)


def _shape(srv):
    e = srv.engine
    return copy.deepcopy((e.cycles, e.global_sequence, e.current_cycle_idx))


def test_틀린_횟수는_아무것도_바꾸지_않고_까닭을_말한다():
    for bad in (1, 0, -3, 2.5, "abc", "", True, 10000, "٣"):
        srv = _basic()
        srv._undo_loose_pending = None
        before = _shape(srv)
        res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, end_step_index=3, loop_count=bad))
        assert res["status"] == "error" and "2부터 9999" in res["message"], (bad, res)
        assert _shape(srv) == before, f"{bad!r}: 거절했는데 무언가 변경됐다"
        assert _undo_entries(srv) == 0, f"{bad!r}: 거절했는데 실행 취소 기록이 생겼다"
    # 다른 까닭의 거절(되풀이하는 사이클)도 횟수와 상관없이 아무것도 바꾸지 않는다
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0, loop_mode="count", loop_count=2)])
    before = _shape(srv)
    assert srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, loop_count=3))["status"] == "error"
    assert _shape(srv) == before
    # '목록의 항목마다'(For Each)로 도는 사이클도 마찬가지 - 나누면 바퀴마다 도는 줄이 달라진다
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0)])
    srv.engine.cycles[0].update(loop_mode="for_each", for_each_var="목록")
    before = _shape(srv)
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, loop_count=3))
    assert res["status"] == "error" and "반복하는 사이클" in res["message"]
    assert _shape(srv) == before


def test_나누기와_되풀이가_한_기록이고_고른_줄만_N번_돈다():
    srv = _basic()
    srv._undo_loose_pending = None
    before_shape, before_trace = _shape(srv), _trace(srv)
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, end_step_index=3, loop_count=3))   # trig ~ b
    assert res["status"] == "isolated" and res["changed"] is True and res["count"] == 2 and res["loop_count"] == 3
    e = srv.engine
    item = e.global_sequence[res["sequence_index"]]
    assert item["cycle_index"] == res["cycle_index"] and item["loop_mode"] == "count" and item["loop_count"] == 3
    # 순서는 그대로, 고른 줄(기다리기+b)만 세 번
    assert _trace(srv) == ["wait", "a", "trig", "b", "trig", "b", "trig", "b", "c", "d", "e"]
    assert _undo_entries(srv) == 1, "분리와 횟수는 실행 취소 한 번으로 돌아가야 한다"
    assert srv.undo_action()["status"] == "undone"
    assert _shape(srv) == before_shape, "↩ 한 번에 원래대로 돌아가지 않았다"
    assert _trace(srv) == before_trace


def test_이미_사이클_전체면_나누지_않고_되풀이만_한_기록으로():
    srv = _server([{"actions": [step("a"), step("b")]}, {"actions": [step("c")]}], [run(0), run(1)])
    srv._undo_loose_pending = None
    before = _shape(srv)
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0, end_step_index=1, loop_count=2))
    assert res["status"] == "isolated" and res["cycle_index"] == 0 and len(srv.engine.cycles) == 2
    assert srv.engine.cycles[0]["name"] == "사이클 1", "분리하지 않았으면 이름도 그대로"
    assert _trace(srv) == ["a", "b", "a", "b", "c"]
    assert _undo_entries(srv) == 1
    srv.undo_action()
    assert _shape(srv) == before


def test_되풀이로_묶은_사이클과_남은_사이클의_이름():
    # 가운데: 원래 이름은 위에 남고, 묶은 사이클은 "되풀이: <첫 줄>", 아래는 "<원래 이름> 이어서"
    srv = _server([{"actions": [step("a"), step("b"), step("c"), step("d")]}], [run(0)])
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, end_step_index=2, loop_count=4))
    e = srv.engine
    assert [e.cycles[i["cycle_index"]]["name"] for i in e.global_sequence] == ["사이클 1", "반복: b", "사이클 1 이어서"]
    assert res["name"] == "반복: b" and res["rest_name"] == "사이클 1 이어서"
    assert _trace(srv) == ["a", "b", "c", "b", "c", "b", "c", "b", "c", "d"]
    # 맨 위부터: 묶은 사이클이 원래 사이클이라도 이름은 같은 규칙, 아래는 "이어서"
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0)])
    srv.engine.cycles[0]["name"] = "아침"
    srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0, end_step_index=1, loop_count=2))
    e = srv.engine
    assert [e.cycles[i["cycle_index"]]["name"] for i in e.global_sequence] == ["반복: a", "아침 이어서"]
    # 겹치면 번호, 이름을 주면 그 이름(겹치면 그 이름에 번호)
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}, {"actions": [step("d")]}, {"actions": [step("e")]}],
                  [run(0), run(1), run(2)])
    srv.engine.cycles[1]["name"], srv.engine.cycles[2]["name"] = "반복: b", "사이클 1 이어서"
    srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, loop_count=2))
    e = srv.engine
    assert [e.cycles[i["cycle_index"]]["name"] for i in e.global_sequence] == \
        ["사이클 1", "반복: b 2", "사이클 1 이어서 2", "반복: b", "사이클 1 이어서"]
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}, {"actions": [step("d")]}], [run(0), run(1)])
    srv.engine.cycles[1]["name"] = "메일 세 번"
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, loop_count=3, name="  메일 세 번 "))
    assert res["name"] == "메일 세 번 2"
    # 이름을 주면 사이클 전체여도 그 이름으로
    srv = _server([{"actions": [step("a")]}], [run(0)])
    assert srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=0, loop_count=2, name="한 줄"))["name"] == "한 줄"
    # ✂ 나누기와 횟수 없는 떼어 내기는 예전 이름 그대로("<첫 줄>부터")
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0)])
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1))
    assert srv.engine.cycles[res["cycle_index"]]["name"] == "b부터"


def test_맨_아래까지_묶으면_실행_후_대기와_변수_조작도_바퀴마다라고_알린다():
    srv = _server([{"actions": [step("a"), step("b")]}], [run(0, interval=2, var_edit_name="n", var_edit_op="+", var_edit_value=1)])
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, loop_count=3))
    assert "실행 후 대기" in res["note"] and "변수 조작" in res["note"]
    # 아래에 남은 줄이 있으면 그것들은 남은 사이클로 가므로 알릴 것이 없다
    srv = _server([{"actions": [step("a"), step("b"), step("c")]}], [run(0, interval=2)])
    res = srv.isolate_cycle_step(srv.CycleIsolateRequest(cycle_index=0, step_index=1, loop_count=3))
    assert res["note"] == ""
    assert srv.engine.global_sequence[-1].get("interval") == 2
