# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 지도(frontend/flowchart.js)가 보여 주는 사이클 스텝 순서가 엔진이 실제로 도는 순서와 같은가.

엔진(_execute_cycle_logic_body)은 꺼진 스텝·구조 줄·없는 액션·옛 글자 스텝을 빼고 "실행되는 스텝" 목록을 만든 뒤,
사이클의 사용자 지정 순서(action_order_str, 1부터·"-"로 구분)가 있으면 그 번호대로 돈다 - 같은 스텝이 두 번 올 수도
있고, 맞는 번호가 하나도 없으면 원래 순서다. 꺼짐 판단은 step_is_enabled("false"·0 같은 글자·숫자 거짓도 꺼짐).
진짜 엔진으로 사이클을 한 번 돌려 실행된 스텝의 원래 번호를 적고, 같은 자료로 만든 실행 지도의 순서와 맞댄다.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from macro_core import MacroEngine

ROOT = Path(__file__).resolve().parents[1]

NODE_SCRIPT = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('frontend/main.js', 'utf8');
const ctx = vm.createContext({ console, window: {}, document: { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(src.slice(src.indexOf('const HTML_ESCAPE_MAP'), src.indexOf('\nconst api = new ApiClient();')) + '\nthis.A = ApiClient;', ctx);
const d = Object.create(ctx.A.prototype);
const RM = require('./frontend/flowchart.js');
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(cases.map(st => {
    const m = RM.buildRunMap(st, d);
    return { order: m.flow[0].steps.rows.map(r => r.rawIndex), enabled: st.cycles[0].actions.map(s => RM.stepEnabled(s)) };
})));
"""

ACTIONS = {k: {"id": k, "name": k, "type": "single", "coords": [[1, 1]]} for k in ("a", "b", "c")}
CONDS = [{"cond_type": "variable", "name": "ok", "var_name": "ok", "var_operator": "==", "var_value": 1}]


def _state(steps, order=""):
    cycle = {"name": "시험", "actions": steps}
    if order is not None:
        cycle["action_order_str"] = order
    return {"actions": ACTIONS, "conditions": CONDS, "cycles": [cycle],
            "global_sequence": [{"type": "cycle", "cycle_index": 0}], "global_settings": {"loop_mode": "count", "loop_count": 1}}


def _engine_order(st):
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine.is_running = True
    engine.variables = {"ok": 1}
    engine.actions = json.loads(json.dumps(st["actions"]))
    engine.conditions = json.loads(json.dumps(st["conditions"]))
    engine.cycles = json.loads(json.dumps(st["cycles"]))
    seen = []
    record = lambda *_a, **_k: seen.append(engine._current_step_raw_index)
    engine._run_action_with_retry = record
    engine._execute_trigger_block = record
    engine._apply_var_edit = record
    engine._execute_cycle_logic(0)
    return seen


def _render(states):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없어 실행 지도를 실행할 수 없다")
    out = subprocess.run([node, "-e", NODE_SCRIPT], cwd=ROOT, input=json.dumps(states, ensure_ascii=False), text=True,
                         encoding="utf-8", capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


A, B, C = {"action_id": "a"}, {"action_id": "b"}, {"action_id": "c"}
TRIG = {"type": "trigger", "cond_index": 0}
END = {"type": "trigger_end"}
VAR = {"type": "variable_edit", "var_edit_name": "v", "var_edit_operator": "+", "var_edit_value": 1}
CASES = [
    ([A, B, C], ""),
    ([A, B, C], None),
    ([A, B, C], "3-1-2"),
    ([A, B, C], "3-1-3"),
    ([A, B, C], "2-x-9-0--1"),           # 맞는 번호만
    ([A, B, C], "x-9"),                  # 맞는 번호가 없으면 원래 순서
    ([A, B, C], " 2 - 1 "),
    ([A, B, C], "1_0-2"),                # 파이썬 int("1_0") = 10 → 범위 밖
    ([A, TRIG, END, VAR, B], ""),
    ([A, TRIG, END, VAR, B], "4-2-1"),
    ([A, dict(B, enabled=False), C], ""),
    ([A, dict(B, enabled="false"), C], "2-1"),
    ([A, dict(B, enabled=0), dict(C, enabled="off")], ""),
    ([A, dict(B, enabled="yes"), dict(C, enabled=None)], ""),
    ([A, {"action_id": "gone"}, C], "2-1"),
    (["a", A, {"type": "record_group_start"}, B, {"type": "record_group_end"}], ""),
    ([dict(TRIG, enabled=False), END, A], ""),
    ([], ""),
]


def test_step_order_matches_engine():
    states = [_state(steps, order) for steps, order in CASES]
    # 엔진 기록이 실제로 찍히는지(둘 다 비어서 같아지는 일이 없게)
    assert _engine_order(states[3]) == [2, 0, 2] and _engine_order(states[11]) == [2, 0]
    rendered = _render(states)
    for (steps, order), st, got in zip(CASES, states, rendered):
        expected = _engine_order(st)
        assert got["order"] == expected, f"{order!r} {json.dumps(steps, ensure_ascii=False)}: 지도 {got['order']} / 엔진 {expected}"


def test_enabled_rule_matches_engine():
    from macro_core import step_is_enabled
    values = [True, False, None, 0, 1, 2, "false", "False", " off ", "0", "no", "", "yes", "true", [], [1], {}, {"a": 1}]
    steps = [{"action_id": "a", "enabled": v} for v in values] + [{"action_id": "a"}]
    got = _render([_state(steps)])[0]["enabled"]
    assert got == [step_is_enabled(s) for s in steps]


def test_state_carries_custom_order_to_the_screen():
    """엔진이 따르는 사용자 지정 순서가 화면 상태에도 실린다 - 없으면 실행 지도가 실제와 다른 순서를 보인다."""
    from tests.test_condition_library_delete import _server
    srv = _server()
    srv.engine.cycles[0]["action_order_str"] = "2-1"
    cycles = srv.get_full_state()["cycles"]
    assert cycles[0]["action_order_str"] == "2-1"
    assert all("action_order_str" in c for c in cycles)
