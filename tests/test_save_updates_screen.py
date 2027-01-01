# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""저장·열기 뒤 화면이 '저장됨'과 열린 파일을 바로 안다(2026-11-08 실제 화면).

다른 이름으로 저장한 바로 뒤 📄 새 매크로를 누르자 '현재 작업 중인 내용이 있습니다. 저장하시겠습니까?'를 물었다 -
서버는 저장됨인데 화면이 가진 상태는 '저장 안 함·열린 파일 없음'이었다(저장이 화면에 상태를 보내지 않았다).
.ams로 저장하면 서버도 '저장됨'으로 표시하지 않았고, .ams를 열면 '저장됨'을 정하기 전 상태만 화면에 갔다.
"""
import ast
import inspect
import os
import tempfile

import pytest

from tests.test_undo_per_tab_http import _post, _server


@pytest.fixture
def srv(monkeypatch):
    s = _server()
    folder = tempfile.mkdtemp(prefix="ornel_save_screen_")
    monkeypatch.setattr(s, "SAVES_DIR", folder)
    monkeypatch.setattr(s, "AUTOSAVE_PATH", os.path.join(folder, "_autosave.json"))
    monkeypatch.setattr(s, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(s, "snapshot_version", lambda *a, **k: None)
    monkeypatch.setattr(s, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(s, "broadcast_status", lambda *a, **k: None)
    seen = []
    monkeypatch.setattr(s, "broadcast_state_update",
                        lambda *a, **k: seen.append((s.engine.is_dirty(), s._OPENED_FILE.get("name"))))
    s.seen = seen
    _post(s, "/api/script/import", {"script": 'version 2\n\ncycle "가" repeat 1:\n    key "엔터" enter\n'})
    assert s.engine.is_dirty()
    seen.clear()
    return s


def test_저장하면_화면에_저장됨과_파일을_알린다(srv):
    assert srv.save_macro(srv.SaveRequest(filename="엔터 시험"))["status"] == "saved"
    assert srv.seen and srv.seen[-1] == (False, "엔터 시험.json")


def test_ams로_저장해도_저장됨이다(srv):
    res = srv.export_script_to_file(srv.ScriptExportToFileRequest(filename="엔터 시험"))
    assert res["status"] == "saved", res
    assert not srv.engine.is_dirty()
    assert srv.seen and srv.seen[-1] == (False, "엔터 시험.ams")


def test_ams를_열면_저장됨을_정한_뒤에_알린다(srv):
    srv.export_script_to_file(srv.ScriptExportToFileRequest(filename="열기 시험"))
    srv.new_macro()
    srv.seen.clear()
    assert srv.load_macro(srv.SaveRequest(filename="열기 시험.ams"))["status"] == "loaded"
    assert srv.seen[-1] == (False, "열기 시험.ams")


def test_저장_상태를_바꾸는_자리는_모두_화면에_알린다():
    # 열린 파일이나 '저장됨'을 바꾸는 서버 함수가 새로 생기면 여기서 정해야 한다.
    import backend.server as server
    tree = ast.parse(inspect.getsource(server))
    marks = ("_remember_opened_file(", "mark_saved()", "_OPENED_FILE.update(")
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name != "_remember_opened_file":
            body = ast.unparse(node)
            if any(m in body for m in marks):
                found[node.name] = "broadcast_state_update()" in body
    # 스스로 알리지 않아도 되는 자리: 부르는 쪽이 알린다(실행 취소·불러오기) / 켤 때는 화면이 아직 없다.
    callers_broadcast = {"_restore_snapshot", "_adopt_legacy_catalog_inputs"}
    assert set(found) == {"_restore_snapshot", "startup_event", "prepare_simple_mode", "new_macro", "save_macro",
                          "load_macro", "_adopt_legacy_catalog_inputs", "restore_macro_version",
                          "export_script_to_file", "autosave_recover"}, found
    assert all(ok for name, ok in found.items() if name not in callers_broadcast), found
