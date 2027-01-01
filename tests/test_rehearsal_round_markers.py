# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔍 리허설 기록에 반복의 회차 구분 줄이 나온다 (처음 쓰는 사람 시험 2026-11-21, 두 사람 모두).

여러 번 도는 사이클의 줄이 구분 없이 이어 붙어, "이 줄들이 4번 돌았나"를 줄 수를 세어 확인해야 했다. 지키는 것:
  - 사이클 자체 반복(N번)·전체 실행 항목의 반복·전체 반복은 회차마다 '— 이름 N번 · k/N회차 —'가 먼저 나온다
  - 실제로 한 번만 도는 것(한 번·1번)에는 붙지 않는다
  - 실제 리허설 길(start_macro(dry_run=True))에서 엔진이 실제로 도는 순서와 맞는다
  - 지난 회차에 아무 줄도 안 나왔으면 구분 줄만 쌓이지 않는다
"""
import json
import os
import tempfile
import time

import macro_core
import script_format as sf
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _rehearse(script, monkeypatch, stop_when=None):
    monkeypatch.setattr(macro_core, "DRY_RUN_STEP_DELAY", 0.0)
    data = sf.parse_script(script)
    folder = tempfile.mkdtemp(prefix="ornel_round_markers_")
    path = os.path.join(folder, "m.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    engine = MacroEngine(update_status_callback=lambda _m: None)
    assert engine.load_from_file(path)
    engine.stop_on_user_input = False
    events = []
    engine.dry_run_event_callback = events.append
    assert engine.start_macro(dry_run=True) is not False
    if stop_when is not None:
        deadline = time.time() + 10
        while time.time() < deadline and not stop_when(events):
            time.sleep(0.02)
        engine.stop_macro()
    engine.macro_thread.join(timeout=10)
    assert not engine.macro_thread.is_alive()
    return [e["message"] for e in events if e.get("kind") == "log"], events


def _without_notes(lines):
    """대기 안내 같은 덧붙는 줄은 빼고 본다."""
    return [m for m in lines if not m.startswith("⏱")]


SCRIPT = (
    "version 2\n"
    'cycle "날짜" repeat 3 step_wait=0s:\n'
    '    key "엔터" enter\n'
    'cycle "한번" step_wait=0s:\n'
    '    key "탭" tab\n'
    "sequence repeat 2:\n"
    '    run cycle "날짜"\n'
    '    run cycle "한번" repeat 2\n'
)


def test_반복마다_회차_구분_줄이_엔진이_도는_순서대로_나온다(monkeypatch):
    lines, events = _rehearse(SCRIPT, monkeypatch)
    lines = _without_notes(lines)
    key_enter = [m for m in lines if "엔터" in m and not m.startswith("—")]
    key_tab = [m for m in lines if "탭" in m and not m.startswith("—")]
    assert len(key_enter) == 6 and len(key_tab) == 4, lines
    shape = ["E" if m in key_enter else "T" if m in key_tab else m for m in lines]
    one_pass = lambda lap: [
        f"— 전체 반복 2번 · {lap}/2회차 —",
        "— 날짜 3번 · 1/3회차 —", "E",
        "— 날짜 3번 · 2/3회차 —", "E",
        "— 날짜 3번 · 3/3회차 —", "E",
        "— 전체 실행: 한번 2번 · 1/2회차 —", "T",
        "— 전체 실행: 한번 2번 · 2/2회차 —", "T",
    ]
    assert shape == one_pass(1) + one_pass(2), shape
    # 화면이 구분 줄로 그리도록 표시가 붙는다(글자만으로도 뜻이 통한다).
    markers = [e for e in events if str(e.get("message", "")).startswith("— ")]
    assert markers and all(e.get("round") is True for e in markers)
    assert not any(e.get("round") for e in events if not str(e.get("message", "")).startswith("— "))


def test_한_번만_도는_것에는_구분_줄이_없다(monkeypatch):
    lines, _ = _rehearse(
        "version 2\n"
        'cycle "한번" step_wait=0s:\n'
        '    key "엔터" enter\n'
        "sequence repeat 1:\n"
        '    run cycle "한번"\n', monkeypatch)
    assert lines and not any(m.startswith("—") for m in lines), lines


def test_무한_반복은_전체_횟수_없이_회차만_붙는다(monkeypatch):
    def three_rounds(events):
        return sum(1 for e in events if e.get("round")) >= 3
    lines, _ = _rehearse(
        "version 2\n"
        'cycle "돌기" step_wait=0s:\n'
        '    key "엔터" enter\n'
        "sequence repeat infinite:\n"
        '    run cycle "돌기"\n', monkeypatch, stop_when=three_rounds)
    markers = [m for m in lines if m.startswith("—")]
    assert markers[:3] == ["— 전체 반복 · 1회차 —", "— 전체 반복 · 2회차 —", "— 전체 반복 · 3회차 —"], markers
    assert len([m for m in lines if "엔터" in m]) >= 2


def test_지난_회차에_아무_줄도_없으면_구분_줄만_쌓이지_않는다():
    engine = MacroEngine()
    events = []
    engine.dry_run_event_callback = events.append
    engine.dry_run = True
    for done in range(5):
        engine._dry_run_round_marker(("global", 0), "전체 반복", "infinite", done)
    assert [e["message"] for e in events] == ["— 전체 반복 · 1회차 —"]
    engine._emit_dry_run("log", "한 줄")
    engine._dry_run_round_marker(("global", 0), "전체 반복", "infinite", 5)
    assert events[-1]["message"] == "— 전체 반복 · 6회차 —"
    engine.dry_run = False
    engine._dry_run_round_marker(("cycle", 0), "날짜", "count", 0, 4)
    assert len(events) == 3, "실제 실행에는 구분 줄을 전송하지 않는다"


def test_화면이_구분_줄을_나누어_그리고_리허설을_시작하면_결과_칸으로_간다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "frontend", "style.css"), encoding="utf-8").read()
    handler = js[js.index("    handleDryRunEvent(data) {"):js.index("    _renderBrowserRehearsal(entry, b) {")]
    assert "data.round ? ' is-round' : ''" in handler and ".dryrun-log-entry.is-round" in css
    start = js[js.index("    startEngine(dryRun = false"):js.index("    stopEngine() {")]
    assert "this._revealRehearsalLog()" in start and "res?.status === 'started'" in start


def test_실행_로그_저장_단추는_매크로_저장과_헷갈리지_않는다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    i = html.index('onclick="api.saveExecutionLog()"')
    button = html[html.rindex("<button", 0, i):html.index("</button>", i)]
    assert '<span class="ui-icon ui-icon-save" aria-hidden="true"></span> 로그 저장' in button and "매크로 저장" in button   # 글자와 풍선 도움말
    assert ">💾 저장</button>" not in button
