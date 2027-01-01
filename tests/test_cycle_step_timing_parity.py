# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클 액션 줄의 "반복" 문장이 엔진이 실제로 하는 일과 같은가 (frontend/main.js cycleStepTimingText).

엔진(macro_core _action_loop_settings)은 반복 횟수가 1 이상의 정수가 아니거나, 반복 시간을 초로 바꾼 값이
유한한 양수가 아니면 경고를 남기고 **한 번만** 실행한다. 줄이 "반복: 0회"·"반복: 0s"처럼 저장된 값을 그대로
보이면 사용자는 엔진이 하지 않는 일을 믿게 된다. 같은 값 묶음을 엔진과 화면 규칙에 똑같이 넣어 비교한다.
"""
import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from macro_core import MacroEngine, unit_to_seconds_multiplier

ROOT = Path(__file__).resolve().parents[1]
MISSING = object()

COUNTS = [1, 3, 0, -2, 2.5, 2.0, True, False, None, math.nan, math.inf, "abc", "2.0", "4", " 3 ", "+3",
          "-0", "", "1_0", "1__0", {}, [5], MISSING]
DURATIONS = [60, 0.5, 0, -5, True, False, None, math.nan, math.inf, -math.inf, "2.5", " 3 ", "1e2", "1_0.5",
             "abc", "", "0x10", "inf", "nan", ".5", "1.", {}, [5], 1e306, MISSING]
UNITS = ["s", "m", "h", "ms", "분", "MINUTES", None, MISSING]

# 화면 규칙만 떼어 돌린다(액션 줄 그리기와 같은 함수). 특수한 수는 JSON에 못 실어 표시로 넘긴다.
NODE_SCRIPT = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('frontend/main.js', 'utf8');
const ctx = vm.createContext({ console, window: {} });
vm.runInContext(src.slice(src.indexOf('function esc('), src.indexOf('\nconst api = new ApiClient();')) + '\nthis.A = ApiClient;', ctx);
const c = Object.create(ctx.A.prototype);
const SPECIAL = { NaN: NaN, Infinity: Infinity, '-Infinity': -Infinity };
const steps = JSON.parse(fs.readFileSync(0, 'utf8'), (k, v) => (v && typeof v === 'object' && '__js__' in v ? SPECIAL[v.__js__] : v));
process.stdout.write(JSON.stringify(steps.map(s => c.cycleStepTimingText(s))));
"""


def _js_value(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return {"__js__": "NaN" if math.isnan(v) else ("Infinity" if v > 0 else "-Infinity")}
    return v


def _step(**fields):
    step = {"action_id": "a1", "interval": 1, "interval_unit": "s"}
    step.update({k: v for k, v in fields.items() if v is not MISSING})
    return step


def _engine(step):
    """엔진이 사이클 스텝을 실행할 때와 같은 기본값으로 합친 뒤(_execute_cycle_logic_body) 판정한다."""
    engine = MacroEngine.__new__(MacroEngine)
    engine._log_and_notify = lambda *a, **k: None
    act = {
        "loop_mode": step.get("loop_mode", "count"),
        "loop_count": step.get("loop_count", 1),
        "loop_duration": step.get("loop_duration", 60.0),
        "loop_duration_unit": step.get("loop_duration_unit", "s"),
    }
    return engine._action_loop_settings(act)


def _render(steps):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없어 화면 규칙을 실행할 수 없다")
    payload = json.dumps([{k: _js_value(v) for k, v in s.items()} for s in steps], ensure_ascii=False)
    result = subprocess.run([node, "-e", NODE_SCRIPT], cwd=ROOT, input=payload, text=True, encoding="utf-8",
                            capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _loop_part(text):
    assert "반복: " in text, text
    return text.split("반복: ", 1)[1]


def test_count_rows_match_engine():
    steps = [_step(loop_mode="count", loop_count=v) for v in COUNTS]
    for step, text in zip(steps, _render(steps)):
        mode, count, _ = _engine(step)
        expected = f"{count}회" if mode == "count" else "1회"
        assert _loop_part(text) == expected, (step.get("loop_count", "(없음)"), text)


def test_duration_rows_match_engine():
    steps = [_step(loop_mode="duration", loop_duration=v, loop_duration_unit=u) for v in DURATIONS for u in UNITS]
    for step, text in zip(steps, _render(steps)):
        mode, _, seconds = _engine(step)
        part = _loop_part(text)
        if mode != "duration":
            assert part == "1회", (step, text)
            continue
        unit = step.get("loop_duration_unit")
        shown_unit = unit if isinstance(unit, str) and unit.strip() else "s"
        assert part.endswith(shown_unit) and not part.endswith("회"), (step, text)
        shown = float(part[: -len(shown_unit)])
        assert math.isclose(shown * unit_to_seconds_multiplier(unit), seconds, rel_tol=1e-9), (step, text, seconds)


def test_wait_zero_is_kept_apart_from_invalid_repeat():
    steps = [_step(interval=0, loop_mode="duration", loop_duration=0),
             _step(interval=0, loop_mode="count", loop_count=0)]
    assert _render(steps) == [" | 대기: 0s | 반복: 1회", " | 대기: 0s | 반복: 1회"]
