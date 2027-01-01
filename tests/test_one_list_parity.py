# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""홈의 한 목록(frontend/onelist.js)이 보여 주는 순서가 엔진이 실제로 도는 순서와 같은가.

한 목록은 매크로 전체를 위에서 아래로 그린다: 실행 흐름의 기다리기 → 사이클(사이클) 안의 스텝 → 다음 사이클…,
사이클의 '이 부분 반복'은 전체 실행 줄의 반복 × 사이클 속성 반복, 맨 위는 전체 반복. 화면이 "이 순서로 이만큼 돈다"고
하는데 엔진이 다르게 돌면 사용자는 목록을 믿고 틀린 매크로를 돌린다.
진짜 _macro_loop를 돌려(스텝 실행·기다리기·대기만 기록으로 바꿈) 실행된 순서를 적고, 같은 자료로 만든 한 목록을
납작하게 편 것(flatOrder) × 전체 반복 횟수와 맞댄다. 한 목록으로 못 그리는 매크로는 drawable=false여야 한다.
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
const OL = require('./frontend/onelist.js');
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(cases.map(st => {
    const m = OL.buildOneList(st, d);
    return { drawable: m.drawable, reasons: m.reasons, flat: OL.flatOrder(m), html: OL.renderOneListHtml(m, { placing: true }) };
})));
"""

ACTIONS = {k: {"id": k, "name": k, "type": "single", "coords": [[1, 1]]} for k in ("a", "b", "c")}
CONDS = [{"cond_type": "variable", "name": "ok", "var_name": "ok", "var_operator": "==", "var_value": 1}]
A, B, C = {"action_id": "a"}, {"action_id": "b"}, {"action_id": "c"}
TRIG = {"type": "trigger", "cond_index": 0}
END = {"type": "trigger_end"}
VAR = {"type": "variable_edit", "var_edit_name": "v", "var_edit_operator": "+", "var_edit_value": 1}
WAIT = {"type": "trigger", "condition_index": 0, "target_type": "none"}
WATCH = {"type": "trigger", "condition_index": 0, "is_background": True, "target_type": "none"}


def _state(cycles, sequence, repeat=1, legacy=None):
    return {"actions": ACTIONS, "conditions": CONDS, "current_cycle_idx": 0,
            "cycles": [dict({"name": f"사이클 {i + 1}"}, **c) for i, c in enumerate(cycles)],
            "global_sequence": sequence, "global_cycles": legacy or [],
            "global_settings": {"loop_mode": "count", "loop_count": repeat}}


def run(ci, **fields):
    return dict({"type": "cycle", "cycle_index": ci}, **fields)


# (이름, 상태, 전체 반복 횟수)
DRAWABLE = [
    ("사이클 하나", _state([{"actions": [A, B, C]}], [run(0)]), 1),
    ("대기 + 세 사이클 + 부분 반복", _state(
        [{"actions": [A, TRIG, END, B]}, {"actions": [B, C], "loop_mode": "count", "loop_count": 2}, {"actions": [C]}],
        [WAIT, run(0), run(1, loop_mode="count", loop_count=3), run(2)], repeat=2), 2),
    ("감시가 사이에 끼어도 순서는 그대로", _state([{"actions": [A]}, {"actions": [B]}], [run(0), WATCH, run(1)]), 1),
    ("꺼진 스텝·변수·녹화 묶음·없는 액션", _state(
        [{"actions": [A, dict(B, enabled=False), VAR, {"type": "record_group_start"}, C, {"type": "record_group_end"},
                      {"action_id": "gone"}, "a"]}], [run(0)]), 1),
    ("엔진이 건너뛰는 줄(반복 횟수 0)", _state([{"actions": [A]}, {"actions": [B]}],
                                  [run(0, loop_mode="count", loop_count=0), run(1)]), 1),
    ("없는 사이클을 가리키는 줄", _state([{"actions": [A]}], [run(5), run(0)]), 1),
    ("없는 조건을 기다리는 줄", _state([{"actions": [A]}], [dict(WAIT, condition_index=7), run(0)]), 1),
    ("옛 형식(global_cycles)", _state([{"actions": [A, B]}], [],
                                 legacy=[{"cycle_index": 0, "loop_mode": "count", "loop_count": 2}]), 1),
    ("실행 흐름에 없는 사이클은 실행되지 않는다", _state([{"actions": [A]}, {"actions": [B]}], [run(0)]), 1),
    ("순서 텍스트가 있어도 원래 순서면 그린다", _state([{"actions": [A, B, C], "action_order_str": "1-2-3"}], [run(0)]), 1),
]

NOT_DRAWABLE = [
    ("같은 사이클을 두 번", _state([{"actions": [A]}, {"actions": [B]}], [run(0), run(1), run(0)])),
    ("사용자 지정 순서", _state([{"actions": [A, B, C], "action_order_str": "3-1-2"}], [run(0)])),
    ("순서에서 스텝을 뺌", _state([{"actions": [A, B, C], "action_order_str": "1-3"}], [run(0)])),
    ("트리거가 실행 흐름의 사이클을 또 실행", _state(
        [{"actions": [A]}, {"actions": [B]}],
        [run(0), dict(WAIT, target_type="cycle", target_index=1), run(1)])),
]


def _engine_trace(st):
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine.actions = json.loads(json.dumps(st["actions"]))
    engine.conditions = json.loads(json.dumps(st["conditions"]))
    engine.cycles = json.loads(json.dumps(st["cycles"]))
    engine.global_sequence = json.loads(json.dumps(st["global_sequence"]))
    engine.global_cycles = json.loads(json.dumps(st["global_cycles"]))
    engine.global_loop_mode = st["global_settings"]["loop_mode"]
    engine.global_loop_count = st["global_settings"]["loop_count"]
    engine.variables = {"ok": 1}
    engine._is_running_value = True
    seen, cur = [], {"cycle": None}
    real_cycle = engine._execute_cycle_logic

    def cycle(index):
        cur["cycle"] = index
        real_cycle(index)
        assert len(seen) < 5000, "끝나지 않는다"

    def step(*_a, **_k):
        seen.append(["step", cur["cycle"], engine._current_step_raw_index])

    engine._execute_cycle_logic = cycle
    engine._run_action_with_retry = step
    engine._execute_trigger_block = step
    engine._apply_var_edit = lambda cfg: step() if isinstance(cfg, dict) and cfg.get("type") == "variable_edit" else None
    engine._execute_sequence_trigger = lambda item: seen.append(["wait", engine._current_seq_item_index])
    engine._sleep_with_check = lambda *_a, **_k: None
    engine._check_global_duration = lambda: None
    engine._checkpoint_progress = lambda *_a, **_k: None
    engine._complete_run = lambda _m: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda *_a, **_k: None
    engine._macro_loop()
    return seen


def _render(states):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없어 한 목록을 실행할 수 없다")
    out = subprocess.run([node, "-e", NODE_SCRIPT], cwd=ROOT, input=json.dumps(states, ensure_ascii=False), text=True,
                         encoding="utf-8", capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_list_order_matches_engine():
    rendered = _render([st for _n, st, _r in DRAWABLE])
    # 엔진 기록이 실제로 찍히는지(둘 다 비어서 같아지는 일이 없게)
    assert _engine_trace(DRAWABLE[0][1]) == [["step", 0, 0], ["step", 0, 1], ["step", 0, 2]]
    assert len(_engine_trace(DRAWABLE[1][1])) == 2 * (1 + 3 + 3 * 2 * 2 + 1)
    for (name, st, repeat), got in zip(DRAWABLE, rendered):
        assert got["drawable"], f"{name}: 그릴 수 있는데 못 그린다고 했다 - {got['reasons']}"
        expected = _engine_trace(st)
        assert got["flat"] * repeat == expected, f"{name}: 목록 {got['flat']} × {repeat} / 엔진 {expected}"
        assert "undefined" not in got["html"] and "NaN" not in got["html"] and "[object" not in got["html"], name


def test_macros_the_list_cannot_draw_say_so():
    """한 목록으로 못 그리는 매크로를 틀리게 그리지 않는다 - 까닭을 말하고 고급 보기로 보낸다."""
    for (name, _st), got in zip(NOT_DRAWABLE, _render([st for _n, st in NOT_DRAWABLE])):
        assert not got["drawable"] and got["reasons"], name
        assert "고급 보기에서 편집" in got["html"] and "내용은 변경되지 않았고" in got["html"], name
        assert "ol-row" not in got["html"], f"{name}: 못 그린다면서 줄을 그렸다"
