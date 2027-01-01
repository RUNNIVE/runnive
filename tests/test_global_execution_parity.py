# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""전체 실행 사이클 줄의 둘째 줄(frontend/main.js globalCycleItemInfo)이 엔진이 실제로 하는 일과 같은가.

엔진(macro_core._macro_loop의 항목 처리)은 사이클 스텝과 규칙이 다르다: 칸이 없으면 1회 실행·대기 0이고,
반복 방식·횟수·시간·대기 값을 읽을 수 없으면 "한 번만"으로 물러나지 않고 **그 항목을 통째로 건너뛴다**.
화면이 "3회 실행"이라고 하는데 엔진이 건너뛰거나, 화면은 멀쩡한데 엔진이 안 돌리면 사용자는 엉뚱한 곳을 의심한다.
같은 항목 묶음을 진짜 _macro_loop(사이클 실행·대기만 가짜 시계로 바꿈)와 화면 규칙에 넣어 비교한다.
"""
import json
import math
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from macro_core import MacroEngine

ROOT = Path(__file__).resolve().parents[1]
MISSING = object()

NODE_SCRIPT = r"""
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync('frontend/main.js', 'utf8');
const ctx = vm.createContext({ console, window: {} });
vm.runInContext(src.slice(src.indexOf('const HTML_ESCAPE_MAP'), src.indexOf('\nconst api = new ApiClient();')) + '\nthis.A = ApiClient;', ctx);
const c = Object.create(ctx.A.prototype);
const SPECIAL = { NaN: NaN, Infinity: Infinity, '-Infinity': -Infinity };
const items = JSON.parse(fs.readFileSync(0, 'utf8'), (k, v) => (v && typeof v === 'object' && '__js__' in v ? SPECIAL[v.__js__] : v));
const state = { cycles: [{ name: '사이클', actions: [] }] };
process.stdout.write(JSON.stringify(items.map(it => c.globalCycleItemInfo(it, state))));
"""


def _js(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return {"__js__": "NaN" if math.isnan(v) else ("Infinity" if v > 0 else "-Infinity")}
    return v


def _item(**fields):
    item = {"type": "cycle", "cycle_index": 0}
    item.update({k: v for k, v in fields.items() if v is not MISSING})
    return item


def _render(items):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없어 화면 규칙을 실행할 수 없다")
    payload = json.dumps([{k: _js(v) for k, v in it.items()} for it in items], ensure_ascii=False)
    out = subprocess.run([node, "-e", NODE_SCRIPT], cwd=ROOT, input=payload, text=True, encoding="utf-8",
                         capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _engine(item):
    """진짜 _macro_loop로 이 항목 하나를 한 바퀴 돌린다. 사이클 실행은 1초, 대기는 그 길이만큼 가짜 시계를 민다."""
    engine = MacroEngine()
    engine.cycles = [{"name": "사이클", "actions": []}]
    engine.global_sequence = [item]
    engine.global_loop_mode, engine.global_loop_count = "count", 1
    engine._is_running_value = True
    clock = {"t": 1000.0}
    runs, waits, notices = [], [], []

    def run_cycle(index):
        runs.append(index)
        clock["t"] += 1.0
        if len(runs) == 1:
            # 한 바퀴가 10ms 안에 끝나면 엔진은 잠깐(0.05초) 쉰다(_macro_loop 끝의 빈 바퀴 보호) - 그건 이 항목의
            # 대기가 아니다. 실제 시간을 조금 써서 그 쉼이 끼지 않게 한다.
            time.sleep(0.012)
        if len(runs) > 20000:
            raise AssertionError("끝나지 않는다")

    def sleep(seconds, _final):
        waits.append(seconds)
        clock["t"] += seconds

    engine._execute_cycle_logic = run_cycle
    engine._sleep_with_check = sleep
    engine._now = lambda: clock["t"]
    engine._check_global_duration = lambda: None
    engine._apply_var_edit = lambda _cfg: None
    engine._complete_run = lambda _m: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(context)
    engine._macro_loop()
    return len(runs), waits, notices


UNIT_SECONDS = {"ms": 0.001, "초": 1, "분": 60, "시간": 3600}


def _seconds(text):
    m = re.fullmatch(r"([\d.]+)(ms|초|분|시간)", text)
    assert m, text
    return float(m.group(1)) * UNIT_SECONDS[m.group(2)]


def _check(item, info):
    runs, waits, notices = _engine(item)
    label = json.dumps({k: (str(v) if isinstance(v, float) and not math.isfinite(v) else v) for k, v in item.items()},
                       ensure_ascii=False, default=str)
    if info["issues"]:
        assert runs == 0 and notices, f"화면은 '건너뜀'인데 엔진이 실행됐다: {label}"
        return
    assert runs > 0, f"엔진은 건너뛰는데({notices}) 화면은 멀쩡하다: {label} → {info['summary']}"
    parts = info["summary"].split(" · ")
    loop, wait = parts[0], parts[1]
    step = 1.0 + (waits[0] if waits else 0.0)
    m = re.fullmatch(r"(\d+)회 실행", loop)
    if m:
        assert runs == int(m.group(1)), f"{label}: 화면 {loop}, 엔진 {runs}번"
    else:
        dm = re.fullmatch(r"(.+) 동안 반복", loop)
        assert dm, loop
        expected = math.ceil(_seconds(dm.group(1)) / step - 1e-9)
        assert runs == expected, f"{label}: 화면 {loop}, 엔진 {runs}번(예상 {expected})"
    if wait == "대기 없음":
        assert all(w <= 0 for w in waits), f"{label}: 화면은 대기 없음, 엔진은 {waits}"
    elif wait.startswith("실행 후 fx"):
        pass
    elif "무작위" in wait:
        lo, hi = (_seconds(x) for x in re.fullmatch(r"실행 후 (.+)~(.+) 무작위 대기", wait).groups())
        # 뽑힌 값이 0 이하이면 엔진은 기다리지 않는다(0으로 깎음) - 그럴 수 있는 범위(최소 0)일 때만 허용.
        assert (waits and all(lo - 1e-9 <= w <= hi + 1e-9 for w in waits)) or (not waits and lo == 0), f"{label}: {wait} / {waits}"
    elif "회차마다" in wait:
        first = _seconds(re.fullmatch(r"실행 후 (.+)부터 회차마다 변경되는 대기", wait).group(1))
        assert (waits[0] if waits else 0.0) == pytest.approx(first), f"{label}: {wait} / {waits}"
    else:
        w = _seconds(re.fullmatch(r"실행 후 (.+) 대기", wait).group(1))
        assert waits and all(x == pytest.approx(w) for x in waits), f"{label}: {wait} / {waits}"


def _run(items):
    infos = _render(items)
    assert len(infos) == len(items)
    for item, info in zip(items, infos):
        _check(item, info)


def test_repeat_count_and_mode_match_engine():
    items = [_item(loop_mode=m) for m in ("once", "weird", None, MISSING)]
    items += [_item(loop_mode="count", loop_count=v) for v in
              (1, 3, 0, -2, 2.5, 2.0, "4", " 3 ", "abc", "", None, True, False, math.nan, math.inf, "1_0", [5], {}, MISSING)]
    _run(items)


def test_repeat_duration_matches_engine():
    items = [_item(loop_mode="duration", loop_duration=v, loop_duration_unit=u)
             for v in (60, 0.5, 2, 0, -5, "2.5", "abc", None, True, False, math.inf, MISSING)
             for u in ("s", "m", "ms", "minutes", "초", None, MISSING)]
    _run(items)


def test_wait_matches_engine():
    items = [_item(interval=v, interval_unit=u)
             for v in (0, 1, 0.5, -3, "2", " 1.5 ", "abc", "", None, True, math.nan, math.inf, MISSING)
             for u in ("s", "ms", "m", "분", None, MISSING)]
    items += [_item(interval_mode=m, interval=1) for m in ("weird", None)]
    items += [_item(interval_mode="random", interval_min=a, interval_max=b)
              for a, b in ((0.5, 1.5), (2, 1), (0, 0), (-1, 1), ("a", 1), (None, 1), (MISSING, MISSING), (1, math.inf))]
    items += [_item(interval_mode="sequence", sequence_type=t, seq_start=s, seq_step=st, seq_custom=cu, interval_unit="s")
              for t, s, st, cu in (("arithmetic", 1, 0.5, ""), ("geometric", 2, 3, ""), ("custom", 0, 0, "0.5, 2"),
                                   ("custom", 1, 0, ""), ("custom", 0, 0, "1, x"), ("weird", 1, 1, ""), ("arithmetic", "x", 1, ""),
                                   ("arithmetic", 1, None, ""))]
    items += [_item(interval_mode="expr", interval_expression="1+1", interval=0.5)]
    items += [_item(loop_mode="count", loop_count=3, interval=2), _item(loop_mode="duration", loop_duration=10, interval=1)]
    _run(items)


def test_missing_cycle_reference_matches_engine():
    items = [_item(cycle_index=v) for v in (0, 1, -1, 99, True, 0.5, "0", "x", None)]
    items.append({"type": "cycle"})       # 칸이 없으면 엔진은 사이클 0번
    _run(items)
