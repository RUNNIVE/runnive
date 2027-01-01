# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💾 저장은 '지금 화면의 내용이 속한 파일'에 써야 한다.

예전엔 화면에 다른 파일의 내용이 올라와도 저장 대상은 그대로였다:
  - 🕘 다른 파일의 버전을 되돌리면 그 내용이 편집기에 실리는데 저장 대상은 지금 열린 파일 → 💾가 덮었다.
  - B를 연 뒤 Ctrl+Z로 불러오기를 되돌리면 A 내용이 돌아오는데 저장 대상은 B → 💾가 B를 A 내용으로 덮었다.
  - '정산.ams'를 다른 이름으로 저장할 때 같은 이름 검사가 '정산.ams.json'을 찾아 '없음'이라 했다.
"""
import json
import os
import tempfile

import pytest

from tests.test_undo_per_tab_http import _call, _post, _server


def _write(folder, name, cycle_name):
    data = {"actions": {}, "action_order": [], "cycles": [{"name": cycle_name, "actions": []}],
            "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)


@pytest.fixture
def srv(monkeypatch):
    s = _server()
    folder = tempfile.mkdtemp(prefix="ornel_identity_")
    monkeypatch.setattr(s, "SAVES_DIR", folder)
    monkeypatch.setattr(s, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(s, "snapshot_version", lambda *a, **k: None)
    monkeypatch.setattr(s, "_OPENED_FILE", {"name": None, "sha": None})
    _write(folder, "A.json", "A 사이클")
    _write(folder, "B.json", "B 사이클")
    s.folder = folder
    return s


def test_불러오기를_실행_취소하면_저장_대상도_앞_파일로_돌아간다(srv):
    assert _post(srv, "/api/engine/load", {"filename": "A.json"})["status"] == "loaded"
    _post(srv, "/api/cycle/add", tab="cycle")                         # A에 저장 안 한 편집
    assert _post(srv, "/api/engine/load", {"filename": "B.json"})["status"] == "loaded"
    assert srv._OPENED_FILE["name"] == "B.json"
    res = _post(srv, "/api/engine/undo", {})
    assert res.get("status") not in ("error", "conflict"), res
    assert srv.engine.cycles[0]["name"] == "A 사이클"
    assert srv._OPENED_FILE["name"] == "A.json" and srv.engine.macro_name == "A"
    assert srv.get_full_state()["opened_file"] == "A.json"           # 화면도 A로 따라간다
    _post(srv, "/api/engine/redo", {})
    assert srv._OPENED_FILE["name"] == "B.json" and srv.engine.cycles[0]["name"] == "B 사이클"


def test_다른_파일의_버전을_되돌리면_그_파일이_열린_파일이_된다(srv, monkeypatch):
    _post(srv, "/api/engine/load", {"filename": "A.json"})
    monkeypatch.setattr(srv.workflow_versions, "entry", lambda name, vid: {"id": vid, "at": 0})
    with open(os.path.join(srv.folder, "B.json"), encoding="utf-8") as handle:
        old_b = handle.read().replace("B 사이클", "B 옛 사이클")
    monkeypatch.setattr(srv.workflow_versions, "read", lambda name, vid: old_b)
    res = srv.restore_macro_version(srv.VersionRestoreRequest(filename="B.json", version_id="v1"))
    assert res["status"] == "restored", res
    assert srv.engine.cycles[0]["name"] == "B 옛 사이클"
    assert srv._OPENED_FILE["name"] == "B.json" and srv.engine.macro_name == "B"
    assert srv._changed_on_disk("B.json") is None                       # 거짓 '밖에서 바뀜' 경고가 없다
    assert not srv.engine.is_dirty()


def test_ams_이름도_같은_이름_검사가_찾는다(srv):
    with open(os.path.join(srv.folder, "정산.ams"), "w", encoding="utf-8") as handle:
        handle.write("version 2\n")
    assert srv.save_exists("정산.ams")["exists"] is True
    assert srv.save_exists("정산")["filename"] == "정산.json"


def test_다른_매크로를_열면_앞_매크로의_실패_카드를_내린다(srv):
    """3차 점검 D11: 실패 카드가 남아 방금 연 매크로가 실패한 것처럼 보였고, 🩹는 새 파일 이름으로 찾았다."""
    assert _post(srv, "/api/engine/load", {"filename": "A.json"})["status"] == "loaded"
    srv.engine.last_failure = {"macro_name": "A", "why": "창을 찾지 못함", "outcome": "매크로 정지"}
    assert _post(srv, "/api/engine/load", {"filename": "A.json"})["status"] == "loaded"
    assert srv.engine.last_failure is not None              # 같은 매크로를 다시 열면 그대로
    assert _post(srv, "/api/engine/load", {"filename": "B.json"})["status"] == "loaded"
    assert srv.engine.last_failure is None
