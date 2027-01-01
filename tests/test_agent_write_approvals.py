# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✍️ 직접 승인 모드 - AI가 저장된 매크로를 만들거나 고칠 때 사람이 먼저 본다(backend/agent_write_approvals.py).

개선_계획_4차.md A1: AI가 화면 속 글을 지시로 잘못 읽어 patch_workflow로 명령 단계를 넣으면, 다음 날 사람이 ▶를 누를 때
아무 확인 없이 돌았다. 직접 승인(기본)이면 AI 문으로 온 쓰기는 대기열로 가고, 앱 창에서 허락해야 그 내용 그대로 쓴다.
"""

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

from backend.agent_write_approvals import (
    AgentWriteApprovalStore, WriteApprovalError, build_summary, new_risks, normalize_mode)


# ---------------------------------------------------------------- 대기열
def test_허락하면_그_요청_그대로_쓰고_결과를_남긴다():
    store = AgentWriteApprovalStore()
    calls = []
    entry = store.request(kind="patch", workflow="a.ams", connection="claude",
                          summary={"kind": "patch"}, perform=lambda: calls.append(1) or {"status": "patched"})
    assert calls == [], "승인 전에 사용하면 안 된다"
    assert store.pending()["request_id"] == entry["request_id"]
    done = store.answer(entry["request_id"], True)
    assert calls == [1]
    assert done["status"] == "applied" and done["result"] == {"status": "patched"}
    assert store.pending() is None
    assert store.status(entry["request_id"], "claude")["status"] == "applied"


def test_거절하면_아무것도_쓰지_않는다():
    store = AgentWriteApprovalStore()
    calls = []
    entry = store.request(kind="create", workflow="a.ams", connection="claude", summary={},
                          perform=lambda: calls.append(1))
    assert store.answer(entry["request_id"], False)["status"] == "denied"
    assert calls == []


def test_쓰다가_실패하면_실패로_남기고_오류를_보여준다():
    class Conflict(Exception):
        code = "workflow_conflict"
        message = "그사이 변경됨"

    store = AgentWriteApprovalStore()

    def boom():
        raise Conflict()
    entry = store.request(kind="patch", workflow="a.ams", connection="c", summary={}, perform=boom)
    done = store.answer(entry["request_id"], True)
    assert done["status"] == "failed"
    assert done["error"] == {"code": "workflow_conflict", "message": "그사이 변경됨"}


def test_줄이_꽉_차면_새_요청을_거절한다():
    store = AgentWriteApprovalStore()
    first = store.request(kind="create", workflow="0", connection="c", summary={}, perform=dict)
    for i in range(store.MAX_PENDING - 1):
        store.request(kind="create", workflow=str(i + 1), connection="c", summary={}, perform=dict)
    with pytest.raises(WriteApprovalError) as info:
        store.request(kind="create", workflow="넘침", connection="c", summary={}, perform=dict)
    assert info.value.http_status == 429
    # 사람이 보고 있는 요청(가장 오래된 것)은 그대로다.
    assert store.pending()["request_id"] == first["request_id"]


def test_오래_둔_요청은_사라지고_AI는_expired를_본다():
    now = [1000.0]
    store = AgentWriteApprovalStore(clock=lambda: now[0])
    entry = store.request(kind="create", workflow="a", connection="c", summary={}, perform=dict)
    now[0] += store.REQUEST_TTL_SECONDS + 1
    assert store.pending() is None
    assert store.status(entry["request_id"], "c")["status"] == "expired"
    with pytest.raises(WriteApprovalError):
        store.answer(entry["request_id"], True)


def test_남의_연결이_만든_요청은_보이지_않는다():
    store = AgentWriteApprovalStore()
    entry = store.request(kind="create", workflow="a", connection="claude", summary={}, perform=dict)
    with pytest.raises(WriteApprovalError):
        store.status(entry["request_id"], "codex")
    assert store.status(entry["request_id"], "local")["status"] == "pending"   # 로컬 열쇠(명령줄)는 본다


def test_모르는_방식은_직접_승인으로():
    assert normalize_mode("auto") == "auto"
    assert normalize_mode("approve") == "approve"
    assert normalize_mode(None) == "approve"
    assert normalize_mode("whatever") == "approve"


def test_새로_생긴_위험_단계만_따로_보인다():
    before = {"commands": ["dir"], "launch_paths": []}
    after = {"commands": ["dir", "del *.*"], "launch_paths": ["mshta.exe"], "file_ops": []}
    assert new_risks(before, after) == {"commands": ["del *.*"], "launch_paths": ["mshta.exe"]}
    assert new_risks(None, {"commands": ["dir"]}) == {"commands": ["dir"]}


def test_있던_파일을_만들기로_쓰면_덮어쓰기라고_말한다():
    summary = build_summary("create", {"id": "a.ams", "exists": True, "base": {}, "after": {}, "diff": None})
    assert summary["kind"] == "overwrite" and summary["kind_label"] == "덮어쓰기"


# ---------------------------------------------------------------- 서버 경로
SCRIPT_WITH_COMMAND = '''version 2

cycle "저장 작업 1" step_wait=0s:
    command "정리" "del *.tmp" shell=cmd
'''


@pytest.fixture()
def server_env(monkeypatch):
    import backend.server as server
    from backend.agent_workflows import AgentWorkflowStore

    tmp = tempfile.mkdtemp(prefix="ornel_write_gate_")
    store = AgentWorkflowStore(os.path.join(tmp, "saves"), os.path.join(tmp, "assets"))
    os.makedirs(store.saves_dir, exist_ok=True)
    monkeypatch.setattr(server, "workflow_store", store)
    monkeypatch.setattr(server, "agent_write_approvals", AgentWriteApprovalStore())
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    mode = {"value": "approve"}
    monkeypatch.setattr(server, "_agent_write_mode", lambda: mode["value"])
    door = server._agent_write_door.set(True)       # AI 문(/api/agent/*)을 지나 온 요청처럼
    try:
        yield server, store, mode
    finally:
        server._agent_write_door.reset(door)


def _body(response):
    import json
    return json.loads(response.body.decode("utf-8")) if hasattr(response, "body") else response


def test_직접_승인이면_AI의_고치기는_허락_전까지_파일을_안_바꾼다(server_env):
    server, store, _mode = server_env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    before = store.get_source("t1.ams")
    response = server.agent_patch_workflow("t1.ams", server.AgentWorkflowPatchRequest(
        patch=SCRIPT_WITH_COMMAND, expected_fingerprint=before["fingerprint"]))
    assert getattr(response, "status_code", 200) == 202
    body = _body(response)
    assert body["status"] == "approval_required" and body["write_request_id"]
    assert store.get_source("t1.ams")["fingerprint"] == before["fingerprint"], "승인 전에 변경됐다"

    pending = server.agent_write_approvals.pending()
    assert pending["summary"]["new_risks"].get("commands"), "새로 생기는 명령이 승인 창에 보여야 한다"

    done = server.agent_write_approvals.answer(body["write_request_id"], True)
    assert done["status"] == "applied"
    after = store.get_source("t1.ams")
    assert after["fingerprint"] != before["fingerprint"] and "del *.tmp" in after["script"]
    assert server.agent_get_workflow_write(body["write_request_id"])["status"] == "applied"


def test_직접_승인이면_새_매크로도_허락해야_생긴다(server_env):
    server, store, _mode = server_env
    response = server.agent_save_simple_workflow(server.AgentSimpleWorkflowSaveRequest(
        name="새것", steps=[{"do": "key", "key": "enter"}]))
    assert getattr(response, "status_code", 200) == 202
    assert not os.path.exists(os.path.join(store.saves_dir, "새것.ams"))
    rid = _body(response)["write_request_id"]
    assert server.agent_write_approvals.answer(rid, False)["status"] == "denied"
    assert not os.path.exists(os.path.join(store.saves_dir, "새것.ams"))


def test_뻔히_실패할_요청은_묻지_않고_바로_돌려보낸다(server_env):
    server, store, _mode = server_env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    response = server.agent_patch_workflow("t1.ams", server.AgentWorkflowPatchRequest(
        patch=SCRIPT_WITH_COMMAND, expected_fingerprint="옛지문"))
    assert response.status_code == 409
    assert server.agent_write_approvals.pending() is None


def test_오토면_예전처럼_바로_쓴다(server_env):
    server, store, mode = server_env
    mode["value"] = "auto"
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    before = store.get_source("t1.ams")
    result = server.agent_patch_workflow("t1.ams", server.AgentWorkflowPatchRequest(
        patch=SCRIPT_WITH_COMMAND, expected_fingerprint=before["fingerprint"]))
    assert result["status"] == "patched"
    assert server.agent_write_approvals.pending() is None


def test_AI_문으로_오지_않은_호출은_막지_않는다(server_env):
    """앱 안·시험에서 함수를 직접 부르는 길은 사람이 이미 보고 누른 것이다."""
    server, store, _mode = server_env
    door = server._agent_write_door.set(False)
    try:
        result = server.agent_save_simple_workflow(server.AgentSimpleWorkflowSaveRequest(
            name="앱에서", steps=[{"do": "key", "key": "enter"}]))
    finally:
        server._agent_write_door.reset(door)
    assert result["status"] == "created"


def test_허락해서_쓸_때도_버전_기록의_누가는_요청한_AI다(server_env):
    server, _store, _mode = server_env
    token = server._agent_connection_context.set("claude")
    try:
        seen = []
        response = server._gate_agent_write(
            "create", lambda: {"id": "a.ams", "exists": False, "base": None, "after": {}, "diff": None},
            lambda: seen.append(server.edit_author()) or {"status": "created"})
    finally:
        server._agent_connection_context.reset(token)
    rid = _body(response)["write_request_id"]
    server.agent_write_approvals.answer(rid, True)       # 앱 창에서 누른 것처럼 - 연결은 'local'
    assert seen == ["AI (claude)"], seen


def test_방식은_앱_창에서만_바꾼다():
    import backend.server as server

    class _Req:
        headers = {}
    blocked = server.local_set_agent_write_mode(server.AgentWriteModeRequest(mode="auto"), _Req())
    assert blocked.status_code == 403


def test_허락_답도_앱_창에서만_한다():
    import backend.server as server

    class _Req:
        headers = {}
    blocked = server.local_answer_agent_write_approval(
        "아무거나", server.AgentWriteApprovalAnswerRequest(approved=True), _Req())
    assert blocked.status_code == 403


def test_기본값은_직접_승인이다():
    import backend.server as server
    assert server._APP_SETTINGS_DEFAULT["agent_write_mode"] == "approve"


def test_AI_도구와_지시문이_허락_대기를_안다():
    import agent_cli
    names = {tool["name"] for tool in agent_cli.TOOLS}
    assert "get_workflow_write" in names
    assert "get_workflow_write" in agent_cli.AUTHORING_TOOL_NAMES
    # 상시 지시문은 700자 상한이라 여기 적지 않고, 도구 설명과 202 응답의 message가 할 일을 알려 준다.
    description = next(t["description"] for t in agent_cli.TOOLS if t["name"] == "get_workflow_write")
    assert "approval_required" in description
