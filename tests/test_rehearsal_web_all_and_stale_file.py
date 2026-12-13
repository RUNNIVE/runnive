# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실사용 검토(2026-12-01)에서 나온 두 가지.

1. 🔍 리허설 '전부 실제로'는 앱 전체 설정이라, 지난주 시험하려고 켜 둔 것이 삭제·제출이 든 다른 매크로의 리허설에서도
   웹을 실제로 눌렀다. 앱 창은 시작 전에 묻고(main.js startEngine), 엔진은 리허설 첫머리 로그에 다시 적는다.
2. 📂 폴더 목록의 '가장 최근 파일'은 언제 생긴 파일인지 따지지 않아, 보고서가 없는 날 지난주 파일이 이번 주 파일처럼
   옮겨지고 실행은 '끝까지 돎'이었다. 이번 실행 전 파일이면 실행 결과의 '주의'로 센다(멈추지는 않는다).
"""
import os
import time

import pytest

from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def engine():
    eng = MacroEngine()
    eng.update_status = lambda m: None
    eng.logs = []
    eng._emit_dry_run = lambda kind, message, **_k: eng.logs.append(message)
    eng.actions = {
        "a1": {"type": "browser", "op": "goto", "url": "https://example.com"},
        "a2": {"type": "browser", "op": "click", "target_value": "제출"},
        "a3": {"type": "browser", "op": "fill", "target_value": "메모"},
        "a4": {"type": "click", "x": 1, "y": 1},
    }
    return eng


def test_사람이_시작한_리허설이_전부_실제로면_첫머리에_적는다(engine):
    engine.rehearsal_origin = "human"
    engine.rehearsal_browser_mode = "all"
    engine._note_rehearsal_web_all()
    (line,) = engine.logs
    assert "전부 실제로" in line and "2곳" in line


@pytest.mark.parametrize("origin, mode", [("human", "read_only"), ("agent", "all")])
def test_조회만이거나_AI가_시작한_리허설이면_적지_않는다(engine, origin, mode):
    engine.rehearsal_origin = origin
    engine.rehearsal_browser_mode = mode
    engine._note_rehearsal_web_all()
    assert engine.logs == []


def test_누를_웹_단계가_없으면_적지_않는다(engine):
    engine.rehearsal_origin, engine.rehearsal_browser_mode = "human", "all"
    engine.actions = {"a1": {"type": "browser", "op": "read"}}
    engine._note_rehearsal_web_all()
    assert engine.logs == []


def test_앱_창은_리허설_시작_전에_묻는다():
    with open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8") as handle:
        js = handle.read()
    start = js.index("    startEngine(dryRun = false")
    body = js[start:js.index("_archiveDryRunLog()", start)]
    assert "_rehearsalRealWebClicks()" in body and "_openCommonModal" in body
    # 앱 창의 셈과 엔진의 셈은 같은 '읽기 전용' 목록을 쓴다
    from backend.app_browser import READ_ONLY_OPS
    helper = js[js.index("    _rehearsalRealWebClicks() {"):]
    helper = helper[:helper.index("\n    }")]
    for op in READ_ONLY_OPS:
        assert f"'{op}'" in helper


def _folder_with(tmp_path, age_seconds):
    path = tmp_path / "주간보고.csv"
    path.write_text("a,b\n", encoding="utf-8")
    when = time.time() - age_seconds
    os.utime(path, (when, when))
    return str(tmp_path)


def test_가장_최근_파일이_이번_실행_전_것이면_주의로_센다(engine, tmp_path):
    folder = _folder_with(tmp_path, 7 * 24 * 3600)      # 지난주 파일뿐
    engine._run_started_wall = time.time()
    found = engine._list_folder(folder, {"list_kind": "newest", "name": "이번 주 보고서", "full_path": True})
    assert found and found[0].endswith("주간보고.csv")   # 고르는 것은 예전과 같다 - 멈추지 않는다
    assert engine.run_issues["warnings"] == 1
    assert "이번 실행 전" in engine.run_issues["items"][0]["why"]


def test_이번_실행_중에_생긴_파일이면_조용히_간다(engine, tmp_path):
    engine._run_started_wall = time.time() - 60
    folder = _folder_with(tmp_path, 5)
    engine._list_folder(folder, {"list_kind": "newest"})
    assert not getattr(engine, "run_issues", None) or engine.run_issues.get("warnings", 0) == 0


def test_확인창에서_조회만으로_바꿔_리허설할_수_있다():
    with open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8") as handle:
        js = handle.read()
    start = js.index("    startEngine(dryRun = false")
    body = js[start:js.index("_archiveDryRunLog()", start)]
    assert "extraValue: 'read_only'" in body
    assert "rehearsal_browser_mode: 'read_only'" in body      # 설정을 기본값으로 되돌린 뒤 시작한다


def test_지난_파일_주의는_원격_알림도_보낸다(monkeypatch):
    import backend.server as server
    said, sent = [], []
    monkeypatch.setattr(server, "broadcast_status", lambda m: said.append(m))
    monkeypatch.setattr(server, "_load_notify_config", lambda: {
        "notify_on_failure": True, "telegram": {"enabled": True}, "discord": {"enabled": False}})
    monkeypatch.setattr(server, "_send_notify_alert",
                        lambda m, include_screenshot=None: sent.append(m))
    other = {"severity": "warn", "kind": "ambiguous_click", "why": "같은 대상이 여러 곳"}
    stale = {"severity": "warn", "kind": "stale_newest_file", "why": "가장 최근 파일 '주간보고.csv'은 이번 실행 전"}
    server._report_run_issues({}, {"errors": 0, "skips": 0, "warnings": 1, "items": [other]})
    assert sent == [], "보통 경고는 예전처럼 알리지 않는다"
    server._report_run_issues({}, {"errors": 0, "skips": 0, "warnings": 2, "items": [other, stale]})
    assert len(sent) == 1 and "주간보고.csv" in sent[0], "알림에는 알리게 된 까닭(지난 파일)을 적는다"
