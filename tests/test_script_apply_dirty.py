# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스크립트를 적용해도 '저장 안 한 변경'은 남는다(2026-11-08 실제 화면).

스크립트 적용·조각 고치기가 load_from_file을 빌려 써서 '방금 연 파일 = 저장됨'으로 표시됐다. 그래서 적용한 내용이
1분 자동 백업에서 빠지고, 저장하지 않고 창을 닫아도 묻지 않아 잃을 수 있었다.
"""
import inspect
import os
import re
import tempfile

import pytest

from tests.test_undo_per_tab_http import _post, _server

SCRIPT = """version 2

cycle "적용한 것" repeat 1:
    key "와이" y

sequence repeat 1:
    run cycle "적용한 것"
"""


@pytest.fixture
def srv(monkeypatch):
    s = _server()
    folder = tempfile.mkdtemp(prefix="ornel_script_dirty_")
    monkeypatch.setattr(s, "SAVES_DIR", folder)
    monkeypatch.setattr(s, "AUTOSAVE_PATH", os.path.join(folder, "_autosave.json"))
    monkeypatch.setattr(s, "_LAST_AUTOSAVE_FP", None)
    monkeypatch.setattr(s, "broadcast_status", lambda *a, **k: None)
    s.engine.mark_saved()                                     # 막 켠 새 매크로 - 저장할 것이 없다
    assert not s.engine.is_dirty()
    return s


def test_스크립트를_적용하면_저장_안_한_변경이고_자동_백업된다(srv):
    assert _post(srv, "/api/script/import", {"script": SCRIPT})["status"] == "imported"
    assert srv.engine.is_dirty()
    assert srv.write_autosave() is True


def test_조각을_고쳐도_저장_안_한_변경이다(srv):
    _post(srv, "/api/script/import", {"script": SCRIPT})
    srv.engine.mark_saved()                                   # 저장했다 치고
    res = _post(srv, "/api/script/patch", {"script": 'cycle "적용한 것" repeat 2:\n    key "와이" y\n'})
    assert res["status"] == "patched", res
    assert srv.engine.is_dirty()


def test_파일을_불러오는_자리는_모두_저장_기준을_정한다():
    # 서버에서 엔진에 파일을 싣는 자리마다 '저장됨' 기준을 일부러 정한다. 새 자리가 생기면 여기서 정해야 한다.
    import backend.server as server
    src = inspect.getsource(server)
    assert len(re.findall(r"\bengine\.load_from_file\(", src)) == 5
    for fn in (server.import_script, server.patch_script):
        assert "_keep_saved_baseline(saved_before)" in inspect.getsource(fn), fn.__name__
    assert "engine.mark_saved()" in inspect.getsource(server.restore_macro_version)
    load = inspect.getsource(server.load_macro)                 # .ams 열기는 스크립트 적용을 빌려 쓰지만 연 것이다
    assert load.index("engine.mark_saved()") < load.index("add_recent_file(filename)")
    assert "engine._saved_fingerprint = None" in inspect.getsource(server.autosave_recover)
