# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""비어 있는 새 매크로의 자동 저장본은 복구하자고 묻지 않는다(2026-11-07 실제 화면).

'새 매크로'만 눌러 둔 채 Ornel이 꺼지면(강제 종료·정전) 다음에 켤 때 '저장하지 않은 새 매크로 · 사이클 1개 · 액션 0개'를
복구할지 물었다 - 되살릴 내용이 없다. 저장된 매크로에서 다 지운 것은 진짜 변경이라 여전히 묻는다.
"""
import json
import os
import tempfile

import pytest

import backend.server as server


@pytest.fixture
def place(monkeypatch):
    folder = tempfile.mkdtemp(prefix="ornel_autosave_empty_")
    monkeypatch.setattr(server, "SAVES_DIR", folder)
    monkeypatch.setattr(server, "AUTOSAVE_PATH", os.path.join(folder, "_autosave.json"))
    return folder


def _write(place, data, source=None):
    meta = {"saved_at": 1.0}
    if source:
        meta.update(file=source, file_sha="x")
        with open(os.path.join(place, source), "w", encoding="utf-8") as handle:
            json.dump({"actions": {}}, handle)
    data = dict(data, **{server.AUTOSAVE_META_KEY: meta})
    with open(server._previous_autosave_path(), "w", encoding="utf-8") as handle:   # 지난번이 남겨 켤 때 옮겨 둔 것
        json.dump(data, handle, ensure_ascii=False)


EMPTY = {"actions": {}, "action_order": [], "cycles": [{"name": "사이클 1", "actions": []}], "conditions": [],
         "variables": {}}


def test_비어_있는_새_매크로는_묻지_않고_자동_저장본을_치운다(place):
    _write(place, EMPTY)
    assert server.autosave_status() == {"found": False}
    assert not os.path.exists(server._previous_autosave_path())


def test_무엇이든_들어_있으면_묻는다(place):
    for extra in ({"actions": {"a": {"type": "single"}}}, {"variables": {"횟수": 3.0}},
                  {"conditions": [{"cond_type": "text"}]},
                  {"cycles": [{"name": "사이클 1", "actions": [{"type": "var_edit"}]}]},
                  {"cycles": [{"name": "사이클 1", "actions": []}, {"name": "로그인", "actions": ["a"]}]}):
        _write(place, dict(EMPTY, **extra))
        assert server.autosave_status()["found"] is True, extra


def test_저장된_매크로를_비운_것은_묻는다(place):
    _write(place, EMPTY, source="정산.json")
    status = server.autosave_status()
    assert status["found"] is True and status["file"] == "정산.json"
