# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔀 조건 분기 - 사이클 트리거를 '지금 한 번만 확인하고 갈라지기'로(2026-11-08 처음 쓰는 사람 시험).

'링크가 있으면 누르고, 없으면 알림을 보내고 이번 사이클을 끝내기'를 만들려고 짧은 최대 대기·시간 초과·같은 조건의 트리거
두 개를 엮어야 했다. 이제 트리거 하나에 check_once를 켜면 기다리지 않고 지금 한 번 확인해 맞으면 '맞으면' 할 일, 아니면
'아니면' 할 일(액션 하나 실행 + 실행한 뒤 계속/빠져나가기/정지)을 한다. 지키는 것:
  - 엔진: 기다리지 않는다, 맞으면/아니면 갈라진다, '사라질 때' 조건은 지금 안 보이면 맞은 것
  - 서버·스크립트(v2 왕복)·블록 모드(그릴 수 없으면 그 사이클을 잠근다)가 이 표시를 잃지 않는다
  - 화면: 확인 방식을 고르면 말이 '맞으면 / 아니면'으로 바뀌고 최대 대기가 사라진다
"""
import os
import time

import script_format
from tests.test_run_cleanup import _engine_with_actions

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
BLOCKS = open(os.path.join(ROOT, "frontend", "blocks.js"), encoding="utf-8").read()


def _branch_engine(x):
    actions = [{"id": i, "name": i, "type": "single", "coords": [[1, 1]]} for i in ("a", "b", "c")]
    engine, _ = _engine_with_actions(actions)
    engine.conditions = [{"name": "있음", "cond_type": "variable", "var_name": "x", "var_operator": "==", "var_value": 1}]
    engine.variables = {"x": x}
    engine.cycles[0]["actions"] = [
        {"type": "trigger", "cond_index": 0, "check_once": True, "timeout": 0,
         "after_trigger": "sequence",
         "sequence_tasks": [{"target_type": "action", "target_id": "a", "loop_mode": "count", "loop_val": 1}],
         "after_sequence": "resume",
         "not_detected_action": "sequence",
         "nd_sequence_tasks": [{"target_type": "action", "target_id": "c", "loop_mode": "count", "loop_val": 1}],
         "nd_after_sequence": "break_cycle"},
        {"type": "trigger_end"},
        {"action_id": "b", "interval": 0},
    ]
    ran = []
    engine._execute_single_action = lambda current: ran.append(current["id"])
    return engine, ran


def _run(engine):
    started = time.monotonic()
    assert engine.start_macro() is True
    engine.macro_thread.join(timeout=5)
    return time.monotonic() - started


def test_맞으면_그_할_일을_하고_이어간다():
    engine, ran = _branch_engine(1)
    _run(engine)
    assert ran == ["a", "b"]


def test_아니면_그_할_일을_하고_사이클을_빠져나간다_기다리지_않는다():
    engine, ran = _branch_engine(0)
    took = _run(engine)
    assert ran == ["c"]                       # '아니면' 액션 뒤 이 사이클을 빠져나가 b는 안 한다
    assert took < 3                           # 최대 대기 0인데도 끝없이 기다리지 않는다


def test_사라질_때_조건은_지금_안_보이면_맞은_것():
    engine, ran = _branch_engine(0)
    engine.conditions[0]["trigger_mode"] = "disappear"
    _run(engine)
    assert ran == ["a", "b"]


def test_서버가_표시를_받고_되돌리면_지운다():
    import backend.server as server
    step = {}
    req = server.CycleTriggerEditRequest(cycle_index=0, step_index=0, after_trigger="resume", not_detected_action="sequence",
                                         timeout=0, check_once=True, nd_after_sequence="break_cycle",
                                         nd_sequence_tasks=[{"target_type": "action", "target_id": "c"}])
    assert server._cycle_trigger_settings_error(req) is None
    server._apply_cycle_trigger_settings(step, req)
    assert step["check_once"] is True and step["nd_after_sequence"] == "break_cycle" and step["nd_sequence_tasks"]
    server._apply_cycle_trigger_settings(step, server.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, after_trigger="resume", not_detected_action="skip", timeout=5, check_once=False))
    assert "check_once" not in step
    bad = server.CycleTriggerEditRequest(cycle_index=0, step_index=0, after_trigger="resume",
                                         not_detected_action="skip", timeout=0, nd_after_sequence="엉뚱")
    assert server._cycle_trigger_settings_error(bad)["status"] == "error"


def test_스크립트로_쓰고_읽어도_남는다():
    state = {"actions": {"a": {"id": "a", "name": "알림", "type": "notify", "message": "없음"},
                         "b": {"id": "b", "name": "누르기", "type": "key_down", "key": "enter", "coords": [(0, 0)]}},
             "action_order": ["a", "b"],
             "cycles": [{"name": "사이클 1", "actions": [
                 {"type": "trigger", "cond_index": 0, "check_once": True, "after_trigger": "resume",
                  "not_detected_action": "sequence",
                  "nd_sequence_tasks": [{"target_type": "action", "target_id": "a", "loop_mode": "count", "loop_val": 1}],
                  "nd_after_sequence": "break_cycle", "timeout": 0, "timeout_unit": "s"},
                 {"type": "trigger_end"}, {"action_id": "b"}]}],
             "conditions": [{"name": "링크 있음", "cond_type": "variable", "var_name": "링크", "var_operator": "==", "var_value": 1}],
             "global_sequence": [{"type": "cycle", "cycle_index": 0}], "variables": {}, "variable_initial": {}}
    text = script_format.generate_script(state)
    assert "check=once" in text
    trig = next(s for s in script_format.parse_script(text)["cycles"][0]["actions"]
                if isinstance(s, dict) and s.get("type") == "trigger")
    assert trig["check_once"] is True and trig["nd_after_sequence"] == "break_cycle"
    trig2 = next(s for s in script_format.parse_script(text.replace(" check=once", ""))["cycles"][0]["actions"]
                 if isinstance(s, dict) and s.get("type") == "trigger")
    assert "check_once" not in trig2


def test_블록_모드는_그릴_수_없으면_잠근다():
    assert "if (step.check_once) return false;" in BLOCKS
    assert "(step.after_sequence || 'resume') !== 'resume') return false;" in BLOCKS


def test_화면은_맞으면_아니면으로_바뀐다():
    assert 'id="trigger-check-mode"' in HTML and 'value="once"' in HTML[HTML.index('id="trigger-check-mode"'):][:600]
    assert 'id="trigger-nd-sequence-row"' in HTML
    nd = HTML[HTML.index('id="trigger-not-detected"'):]
    assert '<option value="sequence">액션 하나 실행</option>' in nd[:nd.index("</select>")]
    assert "body.check_once = checkOnce;" in JS and "body.nd_sequence_tasks" in JS
    assert "text('cycle-trigger-hit-title', once ? '맞으면' : '감지되면');" in JS
    assert "🔀 한 번 확인: 맞으면" in JS
    assert "text('cycle-trigger-desc', once" in JS
