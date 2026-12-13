# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱에서 저장할 때 AI 작업 계약(성공 확인 조건·결과 변수)이 깨지면 알린다 (3차 점검 D7).

앱 저장은 이 검사를 안 해서, 사람이 결과 변수 이름 하나를 바꾸면 다음 AI 실행이 메일까지 다 보낸 뒤 '실패'로 끝났고
AI가 다시 돌려 두 번 보낼 수 있었다. 지키는 것:
  - 계약이 그대로면 아무 말 없고, 깨지면 저장은 하되(사람의 저장을 막지 않는다) 이유를 돌려주고 알린다
  - 등록되지 않은 매크로는 보지 않는다
  - 화면의 저장이 그 안내를 띄운다
"""
import json
import os
import tempfile

import pytest

from backend.agent_workflows import AgentWorkflowStore
from tests.test_undo_per_tab_http import _post, _server


def _macro(var="주문수", cond="완료 표시"):
    return {"actions": {}, "action_order": [], "cycles": [{"name": "c", "actions": []}],
            "conditions": [{"cond_type": "image", "name": cond, "images": []}],
            "global_sequence": [{"type": "cycle", "cycle_index": 0}], "variables": {var: 0}}


@pytest.fixture
def srv(monkeypatch):
    s = _server()
    folder = tempfile.mkdtemp(prefix="ornel_contract_")
    with open(os.path.join(folder, "주문.json"), "w", encoding="utf-8") as handle:
        json.dump(_macro(), handle, ensure_ascii=False)
    with open(os.path.join(folder, "그냥.json"), "w", encoding="utf-8") as handle:
        json.dump(_macro(), handle, ensure_ascii=False)
    store = AgentWorkflowStore(folder, os.path.join(folder, "assets"), catalog_path=os.path.join(folder, "c.json"))
    store.set_metadata("주문.json", {"success_conditions": ["완료 표시"], "output_schema": {"주문 수": "주문수"}})
    monkeypatch.setattr(s, "SAVES_DIR", folder)
    monkeypatch.setattr(s, "workflow_store", store)
    monkeypatch.setattr(s, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(s, "snapshot_version", lambda *a, **k: None)
    monkeypatch.setattr(s, "_OPENED_FILE", {"name": None, "sha": None})
    return s


def test_계약이_그대로면_조용하다(srv):
    assert _post(srv, "/api/engine/load", {"filename": "주문.json"})["status"] == "loaded"
    res = _post(srv, "/api/engine/save", {"filename": "주문.json"})
    assert res["status"] == "saved" and "contract_warning" not in res


def test_결과_변수를_바꾸면_저장은_하고_알린다(srv):
    assert _post(srv, "/api/engine/load", {"filename": "주문.json"})["status"] == "loaded"
    srv.engine.variables = {"주문_개수": 0}                # 이름을 바꿨다
    res = _post(srv, "/api/engine/save", {"filename": "주문.json"})
    assert res["status"] == "saved"
    assert "주문수" in res["contract_warning"] and "AI" in res["contract_warning"]
    saved = json.load(open(os.path.join(srv.SAVES_DIR, "주문.json"), encoding="utf-8"))
    assert "주문_개수" in saved["variables"]                # 막지 않았다


def test_성공_조건을_지워도_알리고_등록_안_된_매크로는_보지_않는다(srv):
    assert _post(srv, "/api/engine/load", {"filename": "주문.json"})["status"] == "loaded"
    srv.engine.conditions = []
    assert "완료 표시" in _post(srv, "/api/engine/save", {"filename": "주문.json"})["contract_warning"]
    assert _post(srv, "/api/engine/load", {"filename": "그냥.json"})["status"] == "loaded"
    srv.engine.variables = {}
    srv.engine.conditions = []
    assert "contract_warning" not in _post(srv, "/api/engine/save", {"filename": "그냥.json"})


def test_화면의_저장이_안내를_띄운다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(root, "frontend", "main.js"), encoding="utf-8").read()
    body = js[js.index("    async postSave(endpoint, body) {"):]
    body = body[:body.index("\n    }\n") if "\n    }\n" in body else body.index("\r\n    }\r\n")]
    assert "res.contract_warning" in body and "this.notify(res.contract_warning" in body
