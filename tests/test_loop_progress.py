# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📊 큰 목록·반복에 진행률과 남은 시간(4차 점검 D7).

3,000개를 도는 동안 상태 바엔 사이클 번호와 경과 시간뿐이었다 - 엔진은 몇 번째인지 아는데 보여 주지 않았다.
"""
import os
import subprocess

from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _engine(now):
    eng = MacroEngine()
    eng._now = lambda: now["t"]
    return eng


def test_몇_번째인지와_남은_시간을_낸다():
    now = {"t": 100.0}
    eng = _engine(now)
    eng._loop_progress_now = {"done": 0, "total": 3000, "t0": 100.0, "n0": 0, "unit": "항목"}
    first = eng._loop_progress_view()
    assert first == {"index": 1, "total": 3000, "unit": "항목", "eta_seconds": None}   # 하나 끝나기 전엔 모른다
    now["t"] = 100.0 + 1233 * 2.0
    eng._loop_progress_now["done"] = 1233
    view = eng._loop_progress_view()
    assert view["index"] == 1234 and round(view["eta_seconds"]) == (3000 - 1233) * 2


def test_이어_간_자리부터_잰다():
    now = {"t": 50.0}
    eng = _engine(now)
    eng._loop_progress_now = {"done": 500, "total": 1000, "t0": 50.0, "n0": 500, "unit": "바퀴"}
    assert eng._loop_progress_view()["eta_seconds"] is None
    now["t"] = 60.0
    eng._loop_progress_now["done"] = 510
    assert round(eng._loop_progress_view()["eta_seconds"]) == 490


def test_반복이_없으면_없다():
    assert MacroEngine()._loop_progress_view() is None


def test_실행_상태에_실린다():
    eng = MacroEngine()
    eng._loop_progress_now = {"done": 2, "total": 10, "t0": eng._now(), "n0": 0, "unit": "항목"}
    eng._report_execution_status("업무", 0, 1, "", "클릭", "", "")
    assert eng.execution_status["loop_progress"]["index"] == 3


def test_상태_바가_천_단위와_남은_시간을_그린다():
    script = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const start = src.indexOf('function fmtRemaining');
const end = src.indexOf('function render()');
const fns = new Function(src.slice(start, end) + '; return {fmtRemaining, loopProgressText};')();
const out = [
  fns.loopProgressText({index: 1234, total: 3000, eta_seconds: 3120}),
  fns.loopProgressText({index: 1, total: 3000, eta_seconds: null}),
  fns.fmtRemaining(30), fns.fmtRemaining(3900), fns.loopProgressText(null),
];
console.log(JSON.stringify(out));
"""
    result = subprocess.run(["node", "-e", script, os.path.join(ROOT, "frontend", "overlay.js")],
                            capture_output=True, text=True, encoding="utf-8", timeout=30,
                            stdin=subprocess.DEVNULL)      # 전체 시험 중엔 이어받은 입력이 없어 WinError 50이 났다
    assert result.returncode == 0, result.stderr
    import json
    texts = json.loads(result.stdout)
    assert texts[0] == " · 1,234 / 3,000 · 남은 시간 약 52분"
    assert texts[1] == " · 1 / 3,000"
    assert texts[2] == "1분 안" and texts[3] == "약 1시간 5분" and texts[4] == ""
