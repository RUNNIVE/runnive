# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 10차(2026-11-22)에서 나온 것들을 지키는 시험.

- r10b#1 되풀이 사이클 뒤에 줄을 넣을 길: ＋ 이 사이클 뒤에 새 사이클(cycle/add_after) - 도는 순서는 그대로
- r10b#2·3 ⏳ 대기 시간 설정: 더하지 않고 그 시간으로 정한다 / 되풀이가 다 끝난 뒤 한 번(after_loop_wait)
- after_loop_wait는 엔진·리허설·저장(v1·v2)·실행 비교가 모두 안다
"""
import copy
import os
import tempfile

import pytest

import script_format
import script_v2_writer
from macro_core import MacroEngine, after_loop_wait_seconds
from tests.test_one_list_edit import _server, _trace, run, step


def test_이_사이클_뒤에_새_사이클은_바로_뒤에_놓이고_도는_순서는_그대로다():
    srv = _server([{"actions": [step("a"), step("b")]}, {"actions": [step("c")]}],
                  [run(0, loop_mode="count", loop_count=3), run(1)])
    before = _trace(srv)
    res = srv.add_cycle_after(srv.CycleAddAfterRequest(cycle_index=0))
    assert res["status"] == "added"
    new = res["index"]
    seq = [it["cycle_index"] for it in srv.engine.global_sequence]
    assert seq == [0, new, 1], seq
    assert srv.engine.current_cycle_idx == new, "새 액션이 새 사이클로 들어가야 한다"
    assert srv.engine.cycles[new]["name"] == "사이클 1 다음"
    assert _trace(srv) == before == ["a", "b"] * 3 + ["c"]
    # 새 사이클에 넣은 줄은 되풀이 밖이다
    srv.engine.cycles[new]["actions"].append(step("d"))
    assert _trace(srv) == ["a", "b"] * 3 + ["d", "c"]


def test_두_군데서_쓰는_사이클_뒤에는_넣지_않고_까닭을_말한다():
    srv = _server([{"actions": [step("a")]}], [run(0), run(0)])
    n = len(srv.engine.cycles)
    res = srv.add_cycle_after(srv.CycleAddAfterRequest(cycle_index=0))
    assert res["status"] == "error" and "두 곳 이상" in res["message"]
    assert len(srv.engine.cycles) == n


def test_N초_기다리기는_더하지_않고_그_시간으로_정한다():
    srv = _server([{"actions": [step("a"), dict(step("b"), interval=1.0, interval_unit="s")]}], [run(0)])
    res = srv.add_wait_after_last_step(srv.CycleStepAddWaitRequest(cycle_index=0, seconds=2))
    assert res["status"] == "updated" and res["seconds"] == 2 and res["previous_seconds"] == 1
    last = srv.engine.cycles[0]["actions"][-1]
    assert (last["interval"], last["interval_mode"]) == (2, "fixed")
    # 무작위 대기였어도 사용자가 말한 N초로
    srv.engine.cycles[0]["actions"][-1].update(interval_mode="random", interval_min=1, interval_max=3)
    assert srv.add_wait_after_last_step(srv.CycleStepAddWaitRequest(cycle_index=0, seconds=5))["seconds"] == 5
    assert srv.engine.cycles[0]["actions"][-1]["interval_mode"] == "fixed"


def test_되풀이가_다_끝난_뒤_한_번은_실행_순서_줄에_적고_엔진은_한_번만_기다린다():
    srv = _server([{"actions": [step("a")]}, {"actions": [step("b")]}],
                  [run(0, loop_mode="count", loop_count=3), run(1)])
    res = srv.add_wait_after_last_step(srv.CycleStepAddWaitRequest(cycle_index=0, seconds=2, after_repeat=True))
    assert res["status"] == "updated" and res["after_repeat"] is True
    assert srv.engine.global_sequence[0]["after_loop_wait"] == 2
    # 진짜 엔진 루프: 2초 대기는 세 바퀴 뒤 한 번만
    engine = MacroEngine(update_status_callback=lambda m: None)
    for name in ("actions", "conditions", "cycles", "global_sequence", "global_cycles"):
        setattr(engine, name, copy.deepcopy(getattr(srv.engine, name)))
    engine.global_loop_mode, engine.global_loop_count = "count", 1
    engine._is_running_value = True
    events = []
    engine._execute_cycle_logic = lambda ci: events.append(("run", ci))
    engine._apply_var_edit = lambda cfg: None
    engine._sleep_with_check = lambda secs, *_a: events.append(("sleep", secs))
    engine._check_global_duration = lambda: None
    engine._checkpoint_progress = lambda *_a, **_k: None
    engine._complete_run = lambda _m: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda *_a, **_k: None
    engine._macro_loop()
    assert [e for e in events if e[0] != "sleep" or e[1] > 0.06] == [("run", 0)] * 3 + [("sleep", 2.0), ("run", 1)], events


def test_되풀이가_끝난_뒤는_실행_순서에_한_군데만일_때():
    srv = _server([{"actions": [step("a")]}], [])
    res = srv.add_wait_after_last_step(srv.CycleStepAddWaitRequest(cycle_index=0, seconds=2, after_repeat=True))
    assert res["status"] == "error" and "실행 순서에 없어" in res["message"]


def test_잘못된_값은_0으로_본다():
    assert after_loop_wait_seconds({"after_loop_wait": "x"}) == 0
    assert after_loop_wait_seconds({"after_loop_wait": -1}) == 0
    assert after_loop_wait_seconds({"after_loop_wait": float("nan")}) == 0
    assert after_loop_wait_seconds({}) == 0
    assert after_loop_wait_seconds({"after_loop_wait": 1.5}) == 1.5


SRC = ('cycle "c":\n    notify "a" "b" remote=false\n\ncycle "d":\n    notify "e" "f" remote=false\n\n'
       'sequence:\n    run cycle "c" repeat 3 wait 1s then_wait 2s\n    run cycle "d"\n')


def test_저장했다_열어도_남는다_v1():
    data = script_format.parse_script(SRC, assets_dir=None)
    assert data["global_sequence"][0]["after_loop_wait"] == 2
    assert "after_loop_wait" not in data["global_sequence"][1]
    text = script_format.generate_script(data, assets_dir=None, version=1)
    assert "then_wait 2s" in text, text
    again = script_format.parse_script(text, assets_dir=None)
    assert again["global_sequence"][0]["after_loop_wait"] == 2


def test_저장했다_열어도_남는다_v2_그리고_실행_비교가_안다():
    data = script_format.parse_script(SRC, assets_dir=None)
    text = script_v2_writer.render(data, assets_dir=None)
    assert "then_wait 2s" in text, text
    back = script_format.parse_script(text, assets_dir=None)
    assert back["global_sequence"][0]["after_loop_wait"] == 2
    changed = copy.deepcopy(data)
    changed["global_sequence"][0]["after_loop_wait"] = 5
    assert script_v2_writer.runtime_difference(script_v2_writer.runtime_view(data),
                                               script_v2_writer.runtime_view(changed)) is not None


def test_글에서_지우면_옛_값이_되살아나지_않는다():
    data = script_format.parse_script(SRC, assets_dir=None)
    text = script_format.generate_script(data, assets_dir=None, version=1).replace(" then_wait 2s", "")
    back = script_format.parse_script(text, assets_dir=None)
    assert "after_loop_wait" not in back["global_sequence"][0]


def test_리허설은_되풀이가_끝난_뒤_대기를_말한다():
    engine = MacroEngine(update_status_callback=lambda m: None)
    data = script_format.parse_script(SRC, assets_dir=None)
    for name in ("actions", "conditions", "cycles", "global_sequence"):
        setattr(engine, name, copy.deepcopy(data[name]))
    engine.global_loop_mode, engine.global_loop_count = "count", 1
    logs = []
    engine._emit_dry_run = lambda kind, msg=None, *a, **k: logs.append(str(msg))
    engine.dry_run = True
    engine._is_running_value = True
    engine._execute_cycle_logic = lambda ci: None
    engine._apply_var_edit = lambda cfg: None
    engine._check_global_duration = lambda: None
    engine._checkpoint_progress = lambda *_a, **_k: None
    engine._complete_run = lambda _m: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda *_a, **_k: None
    engine._sleep_with_check = lambda *_a, **_k: None
    engine._macro_loop()
    assert any("반복이 다 끝난 뒤 2초 대기" in m for m in logs), logs


def test_실행_순서_편집은_틀린_값을_받지_않는다():
    srv = _server([{"actions": [step("a")]}], [run(0)])
    bad = [dict(run(0), after_loop_wait="많이")]
    res = srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=bad))
    assert res["status"] == "error"


def test_새_요청은_실행_중_편집_잠금에_있다():
    import backend.server as srv
    assert "/api/cycle/add_after" in srv.EDIT_LOCKED_PATHS
