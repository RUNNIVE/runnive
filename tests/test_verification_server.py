# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✅ 확인 기록이 서버에 이어지는 곳 - AI 실 실행 기록, 허락 창의 '지금 버전', 목록 꼬리표(저장 전 실제 확인 1단계)."""

import json
import os
import tempfile

import pytest

from backend.agent_runtime import AgentRuntime
from backend.agent_write_approvals import AgentWriteApprovalStore
from backend.workflow_verifications import WorkflowVerificationStore, behavior_fingerprint

PATCH_ADD_KEY = '''version 2

cycle "저장 작업 1" step_wait=0s:
    key "확인" enter
    key "한 번 더" enter
'''


@pytest.fixture()
def env(monkeypatch):
    import backend.server as server
    from backend.agent_workflows import AgentWorkflowStore

    tmp = tempfile.mkdtemp(prefix="ornel_verify_server_")
    store = AgentWorkflowStore(os.path.join(tmp, "saves"), os.path.join(tmp, "assets"))
    os.makedirs(store.saves_dir, exist_ok=True)
    monkeypatch.setattr(server, "workflow_store", store)
    monkeypatch.setattr(server, "workflow_verification_store",
                        WorkflowVerificationStore(os.path.join(tmp, "workflow_verifications.json")))
    monkeypatch.setattr(server, "agent_write_approvals", AgentWriteApprovalStore())
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    monkeypatch.setattr(server, "_agent_write_mode", lambda: "approve")
    yield server, store


def _run(macro, fingerprint, status, **extra):
    run = {"run_id": "r1", "macro": macro, "mode": "live", "status": status,
           "behavior_fingerprint": fingerprint, "duration_seconds": 12.34,
           "inputs": {"검색어": "비밀스러운 값"},
           "verification": {"passed": status == "succeeded",
                            "conditions": [{"name": "완료 문구", "passed": status == "succeeded"}]}}
    run.update(extra)
    return run


def test_실행기와_서버는_같은_파일에서_같은_동작_지문을_낸다(env):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    runtime = AgentRuntime(store.saves_dir, store.assets_dir)
    data, _file_fp = runtime._read_macro_target("t1.ams")
    assert behavior_fingerprint(data) == server._saved_verification("t1.ams")["fingerprint"]


def test_AI_실제_실행이_결과_조건을_통과하면_지금_버전이_확인됨(env):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    fp = server._saved_verification("t1.ams")["fingerprint"]
    assert server._saved_verification("t1.ams")["state"] == "unverified"
    server._record_run_verification(_run("t1.ams", fp, "succeeded"))
    state = server._saved_verification("t1.ams")
    assert state["state"] == "verified" and state["conditions"] == [{"name": "완료 문구", "passed": True}]
    with open(server.workflow_verification_store.path, encoding="utf-8") as handle:
        assert "비밀스러운 값" not in handle.read()      # 입력값 내용은 남지 않는다


def test_리허설과_편집기_내용과_정지는_기록하지_않는다(env):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    fp = server._saved_verification("t1.ams")["fingerprint"]
    server._record_run_verification(_run("t1.ams", fp, "succeeded", mode="rehearsal"))
    server._record_run_verification(_run("current", None, "succeeded"))
    server._record_run_verification(_run("t1.ams", fp, "stopped"))
    assert server._saved_verification("t1.ams")["state"] == "unverified"
    assert not os.path.exists(server.workflow_verification_store.path)


def test_동작을_바꾸면_확인됨이_사라진다(env):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    before = store.get_source("t1.ams")
    server._record_run_verification(_run("t1.ams", server._saved_verification("t1.ams")["fingerprint"], "succeeded"))
    store.patch("t1.ams", PATCH_ADD_KEY, expected_fingerprint=before["fingerprint"])
    assert server._saved_verification("t1.ams")["state"] == "unverified"


def test_허락_창에_지금_버전의_확인_상태와_결과_조건이_실린다(env):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"},
                             {"do": "wait_for_text", "text": "완료", "success": True}])
    server._record_run_verification(_run("t1.ams", server._saved_verification("t1.ams")["fingerprint"], "succeeded"))
    before = store.get_source("t1.ams")
    door = server._agent_write_door.set(True)
    try:
        response = server.agent_patch_workflow("t1.ams", server.AgentWorkflowPatchRequest(
            patch=PATCH_ADD_KEY, expected_fingerprint=before["fingerprint"]))
    finally:
        server._agent_write_door.reset(door)
    assert getattr(response, "status_code", 200) == 202
    v = server.agent_write_approvals.pending()["summary"]["verification"]
    assert v["current"]["state"] == "verified"
    assert v["success_conditions"], "결과 조건 이름이 허락 창에 보여야 한다"


def test_새_매크로의_허락_창에는_지금_버전이_없다(env):
    server, _store = env
    door = server._agent_write_door.set(True)
    try:
        server.agent_save_simple_workflow(server.AgentSimpleWorkflowSaveRequest(
            name="새것", steps=[{"do": "key", "key": "enter"}]))
    finally:
        server._agent_write_door.reset(door)
    v = server.agent_write_approvals.pending()["summary"]["verification"]
    assert v["current"] is None and v["success_conditions"] == [] and v["trial_inputs"] == []


def test_목록에는_기록이_있는_것만_꼬리표가_붙는다(env, monkeypatch):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    store.save_simple("t2", [{"do": "key", "key": "tab"}])
    monkeypatch.setattr(server, "_list_macro_files", lambda: ["t1.ams", "t2.ams"])
    monkeypatch.setattr(server, "get_recent_files", lambda: [])
    server._record_run_verification(_run("t1.ams", server._saved_verification("t1.ams")["fingerprint"], "completed"))
    result = server.get_recent()
    assert set(result["verification"]) == {"t1.ams"}
    assert result["verification"]["t1.ams"]["label"] == "끝까지만"


def test_AI_작업_찾기와_AI가_저장한_작업에도_실린다(env):
    server, store = env
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    server._record_run_verification(_run("t1.ams", server._saved_verification("t1.ams")["fingerprint"], "verification_failed"))
    found = server.agent_find_workflows("")["workflows"][0]
    assert found["verification"]["state"] == "failed"
    library = server.local_agent_library()["workflows"][0]
    assert library["verification"]["label"] == "최근 실패"
    json.dumps(found, ensure_ascii=False)            # MCP 응답으로 나갈 수 있는 모양
