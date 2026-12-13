# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""홈 한 목록의 사이클 나누기·합치기·이 줄만 떼기는 **실제로 도는 순서를 바꾸지 않는다**(도움말의 약속) - 바꿀 수밖에 없으면 거절한다.

디버깅 7차(2026-11-16)에 엔진을 돌려 재 보니 여섯 경우에 순서가 달라졌다: 되풀이하는 사이클(사이클 반복·실행 흐름 줄 반복·목록마다)를
나누면 a b c a b c → a a b c, '이 사이클 빠져나가기' 갈림길이 든 사이클을 나누면 아래 사이클이 그래도 돌고 합치면 아래 사이클까지 건너뛰었다,
'실행 후 대기·변수 조작'은 나눈 자리로 당겨졌다. 여기서는 그 여섯 경우와, 무작위로 만든 평범한 매크로에서 나누기·합치기 전후의
실행 순서가 같은지를 엔진으로 직접 잰다.
"""
import copy
import random

import backend.server as server
from macro_core import MacroEngine

IDS = ["a", "b", "c", "d", "e"]


def _engine(cycles, sequence, conditions=None, variables=None):
    e = MacroEngine(update_status_callback=lambda *_: None)
    e.actions = {i: {"id": i, "name": i, "type": "single", "coords": [[1, 1]]} for i in IDS + ["n"]}
    e.action_order = IDS + ["n"]
    e.cycles = copy.deepcopy(cycles)
    e.global_sequence = copy.deepcopy(sequence)
    e.conditions = conditions or []
    e.variables = dict(variables or {})
    e.global_loop_mode, e.global_loop_count = "count", 1
    e.use_antiban = False
    return e


def _ran(cycles, sequence, conditions=None, variables=None):
    e = _engine(cycles, sequence, conditions, variables)
    ran = []
    e._execute_single_action = lambda cur: ran.append(cur["id"])
    e._sleep_with_check = lambda *a, **k: None
    assert e.start_macro() is True
    e.macro_thread.join(timeout=10)
    assert not e.macro_thread.is_alive()
    return ran


def _apply(cycles, sequence, op, conditions=None, variables=None):
    server.engine = _engine(cycles, sequence, conditions, variables)
    server.engine.update_status = lambda *_: None
    server.undo_history.clear()
    res = op(server)
    return res, server.engine.cycles, server.engine.global_sequence


S = lambda *ids: [{"action_id": i, "interval": 0} for i in ids]
ITEM = lambda ci, **kw: dict({"type": "cycle", "cycle_index": ci, "interval": 0, "loop_mode": "once", "loop_count": 1}, **kw)
SPLIT = lambda ci, si: (lambda s: s.split_cycle(s.CycleSplitRequest(cycle_index=ci, step_index=si)))
MERGE = lambda ci: (lambda s: s.merge_cycle_into_above(s.CycleMergeRequest(cycle_index=ci)))
ISOLATE = lambda ci, si: (lambda s: s.isolate_cycle_step(s.CycleIsolateRequest(cycle_index=ci, step_index=si)))


def _kept_or_refused(cycles, sequence, op, conditions=None, variables=None):
    before = _ran(cycles, sequence, conditions, variables)
    res, c2, s2 = _apply(cycles, sequence, op, conditions, variables)
    if res.get("status") == "error":
        return "refused", res
    assert _ran(c2, s2, conditions, variables) == before, (res, before)
    return "kept", res


def test_되풀이하는_사이클은_나누지_않는다():
    for cyc, item in (({"loop_mode": "count", "loop_count": 2}, {}),
                      ({"loop_mode": "once"}, {"loop_mode": "count", "loop_count": 2}),
                      ({"loop_mode": "for_each", "for_each_var": "목록", "for_each_item_var": "항목"}, {})):
        cycles = [dict({"name": "A", "actions": S("a", "b", "c")}, **cyc)]
        for op in (SPLIT(0, 1), ISOLATE(0, 1)):
            got, res = _kept_or_refused(cycles, [ITEM(0, **item)], op, variables={"목록": "1\n2\n3"})
            assert got == "refused" and "되풀이하는 사이클" in res["message"]


COND = [{"name": "있음", "cond_type": "variable", "var_name": "v", "var_operator": "==", "var_value": 1}]
EXIT = {"type": "trigger", "cond_index": 0, "check_once": True, "timeout": 0, "after_trigger": "resume",
        "not_detected_action": "sequence", "nd_sequence_tasks": [{"target_type": "action", "target_id": "n", "loop_mode": "count", "loop_val": 1}],
        "nd_after_sequence": "break_cycle"}


def test_빠져나가기가_든_사이클은_나누지도_합치지도_않는다():
    one = [{"name": "A", "actions": [EXIT, {"type": "trigger_end"}] + S("a", "b")}]
    assert _kept_or_refused(one, [ITEM(0)], SPLIT(0, 3), COND, {"v": 0})[0] == "refused"
    two = [{"name": "A", "actions": [EXIT, {"type": "trigger_end"}] + S("a")}, {"name": "B", "actions": S("b")}]
    got, res = _kept_or_refused(two, [ITEM(0), ITEM(1)], MERGE(1), COND, {"v": 0})
    assert got == "refused" and "빠져나가기" in res["message"]


def test_실행_후_대기와_변수_조작은_맨_아래_사이클로_간다():
    res, _c, seq = _apply([{"name": "A", "actions": S("a", "b")}],
                          [ITEM(0, interval=1, var_edit_name="회차", var_edit_operator="+", var_edit_value=1)], SPLIT(0, 1))
    assert res["status"] == "split"
    assert (seq[0].get("interval", 0), seq[0].get("var_edit_name")) == (0, None)
    assert (seq[1]["interval"], seq[1]["var_edit_name"]) == (1, "회차")


def test_평범한_매크로에서는_나누고_합쳐도_순서가_같다():
    rng = random.Random(20261116)
    kept = 0
    for _ in range(60):
        n_cycles = rng.randint(1, 3)
        cycles, pool = [], list(IDS)
        for k in range(n_cycles):
            steps = [rng.choice(pool) for _ in range(rng.randint(1, 4))]
            cycles.append({"name": f"C{k}", "actions": S(*steps)})
        sequence = [ITEM(k) for k in range(n_cycles)]
        ci = rng.randrange(n_cycles)
        size = len(cycles[ci]["actions"])
        ops = [MERGE(ci)] + ([SPLIT(ci, rng.randrange(1, size)), ISOLATE(ci, rng.randrange(size))] if size > 1 else [])
        for op in ops:
            got, _res = _kept_or_refused(cycles, sequence, op)
            kept += got == "kept"
    assert kept > 60          # 평범한 경우는 대부분 실제로 해 준다(거절만 해서 통과하지 않게)
