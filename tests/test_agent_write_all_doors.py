# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✍️ 직접 승인은 AI가 매크로를 바꾸는 **모든 길**에 걸린다(개선_계획_5차.md A1).

조건 추가·녹화 저장·안전 설정 낮추기가 허락 없이 파일을 바꾸던 빈틈을 막고, 새 길이 생겨도 잊지 않게 소스까지 본다.
"""

import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

from backend.agent_authoring import AgentAuthoringRuntime
from backend.agent_workflows import AgentWorkflowStore
from backend.agent_write_approvals import AgentWriteApprovalStore

SCRIPT = 'version 2\n\ncycle "c":\n    key "k" enter\n\nsequence repeat 1:\n    run cycle "c"\n'


@pytest.fixture()
def env(monkeypatch):
    import backend.server as server
    tmp = tempfile.mkdtemp(prefix="ornel_doors_")
    store = AgentWorkflowStore(os.path.join(tmp, "saves"), os.path.join(tmp, "assets"),
                               catalog_path=os.path.join(tmp, "catalog.json"))
    authoring = AgentAuthoringRuntime(store, os.path.join(tmp, "assets"))
    monkeypatch.setattr(server, "workflow_store", store)
    monkeypatch.setattr(server, "agent_authoring", authoring)
    monkeypatch.setattr(server, "agent_write_approvals", AgentWriteApprovalStore())
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    mode = {"value": "approve"}
    monkeypatch.setattr(server, "_agent_write_mode", lambda: mode["value"])
    monkeypatch.setattr(server, "_note_ai_change_unseen", lambda *a, **k: None)
    store.create("t.ams", SCRIPT)
    door = server._agent_write_door.set(True)
    try:
        yield server, store, mode
    finally:
        server._agent_write_door.reset(door)


def _fingerprint(store):
    return store.get_data("t.ams")["fingerprint"]


def _condition(server, store):
    return server.agent_create_condition(server.AgentConditionCreateRequest(
        workflow_id="t.ams", expected_fingerprint=_fingerprint(store), name="AI 조건",
        condition_type="text", texts=["확인"]))


def test_조건_추가는_허락_전까지_파일을_안_바꾼다(env):
    server, store, _mode = env
    before = _fingerprint(store)
    response = _condition(server, store)
    assert response.status_code == 202
    assert _fingerprint(store) == before
    pending = server.agent_write_approvals.pending()
    assert pending["summary"]["kind"] == "condition"
    assert pending["summary"]["diff"], "허락 창에 무엇이 추가되는지 보여야 한다"
    done = server.agent_write_approvals.answer(pending["request_id"], True)
    assert done["status"] == "applied" and done["result"]["condition_name"] == "AI 조건"
    assert any(c["name"] == "AI 조건" for c in store.get_data("t.ams")["data"]["conditions"])


def test_조건_추가를_거절하면_아무것도_안_바뀐다(env):
    server, store, _mode = env
    before = _fingerprint(store)
    response = _condition(server, store)
    rid = server.agent_write_approvals.pending()["request_id"]
    assert response.status_code == 202
    assert server.agent_write_approvals.answer(rid, False)["status"] == "denied"
    assert _fingerprint(store) == before


def test_틀린_조건은_묻지_않고_돌려보낸다(env):
    server, store, _mode = env
    response = server.agent_create_condition(server.AgentConditionCreateRequest(
        workflow_id="t.ams", expected_fingerprint="옛 지문", name="x", condition_type="text", texts=["확인"]))
    assert response.status_code == 409
    assert server.agent_write_approvals.pending() is None


def test_오토면_조건을_바로_넣는다(env):
    server, store, mode = env
    mode["value"] = "auto"
    result = _condition(server, store)
    assert result["status"] == "created"
    assert server.agent_write_approvals.pending() is None


def test_녹화_저장도_허락을_거친다(env, monkeypatch):
    server, store, _mode = env
    calls = []
    authoring = server.agent_authoring
    monkeypatch.setattr(authoring, "review_recording",
                        lambda sid, **k: store.review_data("t.ams", store.get_data("t.ams")["data"],
                                                           expected_fingerprint=_fingerprint(store)))
    monkeypatch.setattr(authoring, "commit_recording",
                        lambda sid, **k: calls.append(sid) or {"status": "committed"})
    response = server.agent_commit_recording("s1", server.AgentRecordingCommitRequest())
    assert response.status_code == 202 and calls == []
    rid = server.agent_write_approvals.pending()["request_id"]
    assert server.agent_write_approvals.pending()["summary"]["kind"] == "recording"
    server.agent_write_approvals.answer(rid, True)
    assert calls == ["s1"]


def test_녹화_미리_만들기는_세션의_미리보기를_건드리지_않는다():
    tmp = tempfile.mkdtemp(prefix="ornel_doors_")
    store = AgentWorkflowStore(os.path.join(tmp, "saves"), os.path.join(tmp, "assets"),
                               catalog_path=os.path.join(tmp, "catalog.json"))
    store.create("t.ams", SCRIPT)
    authoring = AgentAuthoringRuntime(store, os.path.join(tmp, "assets"))
    session_engine = authoring._build_engine(store.get_data("t.ams")["data"])
    step = {"type": "left", "x": 10, "y": 20, "duration_ms": 10.0, "path": None, "timestamp": 0.0}
    session_engine._pending_record_steps = [dict(step)]
    authoring._sessions["s"] = {
        "state": "preview", "engine": session_engine, "preview_steps": [dict(step)], "cycle_index": 0,
        "expected_fingerprint": store.get_data("t.ams")["fingerprint"], "workflow_id": "t.ams",
        "updated_at": authoring._now(),
    }
    before = store.get_data("t.ams")["fingerprint"]
    actions_before = dict(session_engine.actions)
    review = authoring.review_recording("s", action_name="녹화 1")
    assert review["id"] == "t.ams" and review["exists"]
    assert session_engine.actions == actions_before and len(authoring._sessions["s"]["preview_steps"]) == 1
    assert store.get_data("t.ams")["fingerprint"] == before


def test_안전_설정을_낮추면_허락을_받는다(env):
    server, store, _mode = env
    store.set_metadata("t.ams", {"name": "t", "safety": "confirmation_required"})
    response = server.agent_set_workflow_metadata(
        "t.ams", server.AgentWorkflowMetadataRequest(metadata={"name": "t", "safety": "normal"}))
    assert response.status_code == 202
    assert store.metadata_for("t.ams")["safety"] == "confirmation_required"
    pending = server.agent_write_approvals.pending()
    assert pending["summary"]["kind"] == "safety" and pending["summary"]["verification"] is None
    assert any("확인" in line for line in pending["summary"]["diff"]["전역설정"])
    server.agent_write_approvals.answer(pending["request_id"], True)
    assert store.metadata_for("t.ams")["safety"] == "normal"


def test_설명만_고치면_묻지_않고_안전_설정도_그대로다(env):
    server, store, _mode = env
    store.set_metadata("t.ams", {"name": "t", "safety": "confirmation_required"})
    result = server.agent_set_workflow_metadata(
        "t.ams", server.AgentWorkflowMetadataRequest(metadata={"name": "t", "description": "새 설명"}))
    assert result["description"] == "새 설명" and result["safety"] == "confirmation_required"
    assert server.agent_write_approvals.pending() is None


def test_안전_설정을_높이는_것은_묻지_않는다(env):
    server, store, _mode = env
    result = server.agent_set_workflow_metadata(
        "t.ams", server.AgentWorkflowMetadataRequest(metadata={"name": "t", "safety": "confirmation_required"}))
    assert result["safety"] == "confirmation_required"
    assert server.agent_write_approvals.pending() is None


def test_대문자_이름으로_불러도_안전_설정을_못_피한다(env):
    server, store, _mode = env
    store.set_metadata("t.ams", {"name": "t", "safety": "confirmation_required"})
    assert store.metadata_for("T.AMS")["safety"] == "confirmation_required"
    response = server.agent_set_workflow_metadata(
        "T.AMS", server.AgentWorkflowMetadataRequest(metadata={"name": "t", "safety": "normal"}))
    assert response.status_code == 202
    assert server.agent_write_approvals.pending()["workflow"] == "t.ams"


def test_오토로_안전_설정을_낮추면_처음_실행_안내에_그대로_보인다():
    import backend.server as server
    lines = server._ai_change_lines({"diff": {"전역설정": ["🔒 낮춥니다"]}, "exists": True})
    assert lines == ["⚙️ 🔒 낮춥니다"]


def test_json_매크로의_녹화는_허락_전에_본_그대로_저장한다():
    import json
    from backend.workflow_verifications import behavior_fingerprint
    from macro_core import MacroEngine
    tmp = tempfile.mkdtemp(prefix="ornel_doors_")
    saves = os.path.join(tmp, "saves")
    store = AgentWorkflowStore(saves, os.path.join(tmp, "assets"), catalog_path=os.path.join(tmp, "catalog.json"))
    os.makedirs(saves, exist_ok=True)
    seed = MacroEngine()
    seed.add_action("single", [(1, 1)])
    with open(os.path.join(saves, "옛.json"), "w", encoding="utf-8") as handle:
        json.dump(seed.macro_data_dict(), handle, ensure_ascii=False)
    authoring = AgentAuthoringRuntime(store, os.path.join(tmp, "assets"))
    data = store.get_data("옛.json")
    engine = authoring._build_engine(data["data"])
    step = {"type": "left", "x": 10, "y": 20, "duration_ms": 10.0, "path": None, "timestamp": 0.0}
    engine._pending_record_steps = [dict(step)]
    authoring._sessions["s"] = {
        "state": "preview", "engine": engine, "preview_steps": [dict(step)], "cycle_index": 0,
        "expected_fingerprint": data["fingerprint"], "workflow_id": "옛.json", "updated_at": authoring._now(),
    }
    review = authoring.review_recording("s", action_name="녹화 1")
    saved = authoring.commit_recording("s", action_name="녹화 1")
    assert saved["state"] == "committed" and saved["action_name"] == "녹화 1"
    assert behavior_fingerprint(review["after"]) == behavior_fingerprint(store.get_data("옛.json")["data"])


def test_AI_문의_모든_쓰기는_게이트를_지난다():
    """새 AI 쓰기 길이 생겨도 잊지 않게: 저장소를 바꾸는 호출이 있는 /api/agent/ 라우트는 게이트를 불러야 한다."""
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        source = handle.read()
    routes = re.split(r'(?=^@app\.(?:post|put|delete|patch)\()', source, flags=re.M)
    writers = re.compile(
        r"\.(?:create|patch|save_simple|replace_data|publish_condition|commit_recording)\(|compiler\.save\(")
    checked = 0
    for route in routes:
        if not route.startswith('@app.') or '"/api/agent/' not in route.split("\n", 1)[0]:
            continue
        body = re.split(r"^(?:def |class |@app\.get)", route.split("\n", 2)[2], maxsplit=1, flags=re.M)[0]
        if writers.search(body):
            checked += 1
            assert "_gate_agent_write(" in body, route.split("\n", 1)[0]
    assert checked >= 6, "시험이 라우트를 제대로 찾지 못한다"
