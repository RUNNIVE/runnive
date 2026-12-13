# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""자동 저장본은 어느 파일의 언제 내용인지 안다 (3차 점검 D8).

자동 저장본에 출처가 없어, 비정상 종료 뒤 복구가 그 뒤의 저장·AI 변경보다 옛 내용을 내밀어도 알 수 없었고,
저장에 성공해도 옛 자동 저장본이 남아 다음 비정상 종료 때 방금 저장한 것보다 옛 것을 권했다. 지키는 것:
  - 자동 저장본에 파일 이름·그때의 파일 지문·시각이 들어간다(복구해도 엔진은 그 칸을 무시한다)
  - 그 뒤에 그 파일이 바뀌었으면 복구 질문이 그렇다고 말한다
  - 저장에 성공하면 자동 저장본을 지운다
"""
import json
import os
import tempfile

import pytest

from tests.test_undo_per_tab_http import _post, _server


@pytest.fixture
def srv(monkeypatch):
    s = _server()
    folder = tempfile.mkdtemp(prefix="ornel_autosave_")
    monkeypatch.setattr(s, "SAVES_DIR", folder)
    monkeypatch.setattr(s, "AUTOSAVE_PATH", os.path.join(folder, "_autosave.json"))
    monkeypatch.setattr(s, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(s, "snapshot_version", lambda *a, **k: None)
    monkeypatch.setattr(s, "_OPENED_FILE", {"name": None, "sha": None})
    data = {"actions": {}, "action_order": [], "cycles": [{"name": "A 사이클", "actions": []}],
            "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    with open(os.path.join(folder, "A.json"), "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    s.folder = folder
    return s


def _dirty_autosave(srv):
    assert _post(srv, "/api/engine/load", {"filename": "A.json"})["status"] == "loaded"
    _post(srv, "/api/cycle/add", tab="cycle")
    assert srv.write_autosave() is True


def test_자동_저장본에_출처가_들어가고_복구는_그것을_무시한다(srv):
    _dirty_autosave(srv)
    saved = json.load(open(srv.AUTOSAVE_PATH, encoding="utf-8"))
    meta = saved[srv.AUTOSAVE_META_KEY]
    assert meta["file"] == "A.json" and meta["file_sha"] and meta["saved_at"]
    srv._set_aside_previous_autosave()                      # 비정상 종료 뒤 다시 켰다
    status = srv.autosave_status()
    assert status["found"] and status["file"] == "A.json" and status["file_changed_after"] is False
    assert srv.autosave_recover()["status"] == "recovered"
    assert len(srv.engine.cycles) == 2


def test_그_뒤에_파일이_바뀌었으면_복구_질문이_말한다(srv):
    _dirty_autosave(srv)
    with open(os.path.join(srv.folder, "A.json"), "a", encoding="utf-8") as handle:
        handle.write("\n")                                   # 다른 곳(AI 수정안 등)에서 바뀌었다
    srv._set_aside_previous_autosave()
    assert srv.autosave_status()["file_changed_after"] is True


def test_저장하면_옛_자동_저장본을_지운다(srv):
    _dirty_autosave(srv)
    assert os.path.exists(srv.AUTOSAVE_PATH)
    assert _post(srv, "/api/engine/save", {"filename": "A.json"})["status"] == "saved"
    assert not os.path.exists(srv.AUTOSAVE_PATH)
