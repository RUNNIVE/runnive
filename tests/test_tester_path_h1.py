# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 H1: '새 매크로'가 없어 예제를 연 채 만든 연습 작업이 예제 파일에 덮어써졌다.

지키는 것:
  - 📄 새 매크로는 빈 매크로로 시작하고, 열린 파일을 비운다(다음 저장이 이름을 묻는다). 실행 취소로 되돌린다.
  - 실행 중에는 새 매크로를 열지 않는다. 실행 중 편집 막기 목록에도 든다.
  - 열린 파일이 앱에 든 예제면 화면 상태에 그렇다고 알린다 - 💾 저장이 예제에 덮어쓰지 않고 이름을 묻는다.
"""
import os

from tests.test_condition_library_delete import _server
from tests.test_undo_per_tab_http import _post

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_새_매크로는_빈_매크로로_시작하고_열린_파일을_비운다():
    srv = _server()
    srv._OPENED_FILE.update(name="예제 - 메모장에 인사하기.ams", sha="x")
    assert srv.engine.actions and srv.engine.conditions
    res = _post(srv, "/api/engine/new", {})
    assert res == {"status": "new"}
    e = srv.engine
    assert e.actions == {} and e.conditions == []
    # 실행 순서에는 '사이클 1'이 한 번 들어 있다 - 액션만 넣으면 바로 돈다(tests/test_new_macro_runs.py, 2026-11-08)
    assert [(i["type"], i["cycle_index"]) for i in e.global_sequence] == [("cycle", 0)]
    assert len(e.cycles) >= 1 and all(not c.get("actions") for c in e.cycles)
    assert srv._OPENED_FILE["name"] is None
    assert e.is_dirty() is False, "빈 새 매크로는 저장할 것이 없다"
    assert srv.get_full_state()["opened_file"] is None


def test_새_매크로는_실행_취소로_되돌린다():
    srv = _server()
    before = set(srv.engine.actions)
    _post(srv, "/api/engine/new", {})
    _post(srv, "/api/engine/undo", {})
    assert set(srv.engine.actions) == before


def test_실행_중에는_새_매크로를_열지_않는다():
    srv = _server()
    srv.engine.is_running = True
    try:
        res = srv.new_macro()
    finally:
        srv.engine.is_running = False
    assert res["status"] == "error" and srv.engine.actions


def test_실행_중_편집_막기에_든다():
    import backend.server as srv
    assert "/api/engine/new" in srv.EDIT_LOCKED_PATHS


def test_열린_파일이_예제면_알린다():
    srv = _server()
    srv._OPENED_FILE.update(name=srv.FIRST_EXAMPLE, sha="x")
    assert srv.get_full_state()["opened_example"] is True
    srv._OPENED_FILE.update(name="연습 주문 처리.ams", sha="x")
    assert srv.get_full_state()["opened_example"] is False
    assert srv._is_example_file(None) is False


def test_화면과_도움말():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert 'onclick="api.newMacro()"' in html and 'ui-icon-file" aria-hidden="true"></span>새 매크로</button>' in html
    assert "예제는 덮어쓰지 않습니다" in html
    assert "if (this.openedExample()) return this.saveMacroAs(true);" in js
