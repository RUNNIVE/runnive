# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✅ 저장 전 실제 확인 2단계 - ✍️ 허락 창의 [▶ 허락 전에 한 번 돌려 보기].

사람이 허락 창에서 누르면 저장될 모습 그대로를 실제로 한 번 돌리고, 그 결과를 허락 창과 확인 기록에 남긴다.
허락해서 저장하면 같은 동작 지문이라 그 기록이 저장된 버전의 상태로 보인다."""

import os
import tempfile
import time

import pytest

from backend.agent_runtime import AgentRuntime, AgentRuntimeError
from backend.agent_write_approvals import AgentWriteApprovalStore, WriteApprovalError
from backend.workflow_verifications import WorkflowVerificationStore
from tests.test_agent_runtime import _FakeRuntimeEngine, _MainEngine, _macro_data

PATCH = '''version 2

cycle "저장 작업 1" step_wait=0s:
    key "확인" enter
    key "한 번 더" enter
'''


# ---------------------------------------------------------------- 허락 대기열
def _queue(clock):
    store = AgentWriteApprovalStore(clock=lambda: clock["now"])
    entry = store.request(kind="patch", workflow="t1.ams", connection="local", summary={},
                          perform=lambda: {"status": "patched"},
                          trial_target={"workflow": "t1.ams", "data": {"x": 1}, "fingerprint": "b:1",
                                        "success_conditions": ["완료"]})
    return store, entry["request_id"]


def test_돌려_볼_대상은_화면에_나가지_않는다():
    store, rid = _queue({"now": 0.0})
    public = store.pending()
    assert public["trial_available"] is True and public["trial"] is None
    assert "{'x': 1}" not in str(public)                          # 매크로 데이터는 허락 창·AI 응답에 실리지 않는다
    assert store.trial_target(rid)["data"] == {"x": 1}


def test_시험_중에는_사라지지_않고_답할_수도_없다():
    clock = {"now": 0.0}
    store, rid = _queue(clock)
    store.start_trial(rid, "run-1")
    clock["now"] = store.REQUEST_TTL_SECONDS + 100
    assert store.pending()["trial"]["state"] == "running"        # 30분이 지나도 시험 중이면 남는다
    with pytest.raises(WriteApprovalError) as exc:
        store.answer(rid, True)
    assert exc.value.code == "trial_running"
    with pytest.raises(WriteApprovalError) as exc:
        store.trial_target(rid)
    assert exc.value.code == "trial_running"


def test_시험이_끝나면_결과가_붙고_30분은_그때부터_센다():
    clock = {"now": 0.0}
    store, rid = _queue(clock)
    store.start_trial(rid, "run-1")
    clock["now"] = 1000.0
    done = store.finish_trial("run-1", {"status": "succeeded", "result_state": "verified"})
    assert done["trial"]["state"] == "done" and done["trial"]["result_state"] == "verified"
    clock["now"] = 1000.0 + store.REQUEST_TTL_SECONDS - 1
    assert store.pending() is not None
    clock["now"] = 1000.0 + store.REQUEST_TTL_SECONDS + 1
    assert store.pending() is None
    assert store.finish_trial("run-1", {}) is None                # 이미 사라진 요청에는 붙지 않는다


def test_돌려_볼_대상이_없는_요청():
    store = AgentWriteApprovalStore()
    rid = store.request(kind="patch", workflow="t1.ams", connection="local", summary={},
                        perform=lambda: {})["request_id"]
    assert store.pending()["trial_available"] is False
    with pytest.raises(WriteApprovalError) as exc:
        store.trial_target(rid)
    assert exc.value.code == "trial_unavailable"


# ---------------------------------------------------------------- 실행기
def test_저장_전_내용의_실제_실행은_사람의_시험만():
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(folder, os.path.join(folder, "a"), engine_factory=_FakeRuntimeEngine)
        with pytest.raises(AgentRuntimeError) as exc:
            runtime.start_run("x", _MainEngine(_macro_data()), mode="live", inline_target=_macro_data())
        assert exc.value.code == "inline_live"
        with pytest.raises(AgentRuntimeError) as exc:
            runtime.start_run("x", _MainEngine(_macro_data()), mode="rehearsal",
                              inline_target=_macro_data(), human_trial=True)
        assert exc.value.code == "invalid_trial"


# ---------------------------------------------------------------- 서버 전체 흐름
@pytest.fixture()
def env(monkeypatch):
    import backend.server as server
    from backend.agent_workflows import AgentWorkflowStore

    tmp = tempfile.mkdtemp(prefix="ornel_verify_trial_")
    store = AgentWorkflowStore(os.path.join(tmp, "saves"), os.path.join(tmp, "assets"),
                               catalog_path=os.path.join(tmp, "agent_workflows.json"))
    os.makedirs(store.saves_dir, exist_ok=True)
    runtime = AgentRuntime(store.saves_dir, store.assets_dir, engine_factory=_FakeRuntimeEngine,
                           lifecycle_callback=server._on_agent_lifecycle)
    monkeypatch.setattr(server, "workflow_store", store)
    monkeypatch.setattr(server, "agent_runtime", runtime)
    monkeypatch.setattr(server, "engine", _MainEngine(_macro_data()))
    monkeypatch.setattr(server, "workflow_verification_store",
                        WorkflowVerificationStore(os.path.join(tmp, "workflow_verifications.json")))
    monkeypatch.setattr(server, "agent_write_approvals", AgentWriteApprovalStore())
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    monkeypatch.setattr(server, "_agent_write_mode", lambda: "approve")
    yield server, store, runtime


class _AppWindow:
    def __init__(self, server):
        self.headers = {"origin": next(iter(server.LOCAL_ORIGINS))}


class _NotAppWindow:
    headers = {}


def _wait_trial(server, runtime, run_id):
    """실행이 끝났다는 표시와 '끝남' 알림(_on_agent_lifecycle)은 조금 어긋나 온다 - 화면처럼 결과가 붙을 때까지 본다."""
    runtime.wait_for_run(run_id, 3)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        pending = server.agent_write_approvals.pending()
        if pending and (pending.get("trial") or {}).get("state") == "done":
            return pending["trial"]
        time.sleep(0.02)
    return (server.agent_write_approvals.pending() or {}).get("trial")


def _ask_patch(server, store):
    store.save_simple("t1", [{"do": "key", "key": "enter"},
                             {"do": "wait_for_text", "text": "완료", "success": True}])
    before = store.get_source("t1.ams")
    door = server._agent_write_door.set(True)
    try:
        response = server.agent_patch_workflow("t1.ams", server.AgentWorkflowPatchRequest(
            patch=PATCH, expected_fingerprint=before["fingerprint"]))
    finally:
        server._agent_write_door.reset(door)
    assert getattr(response, "status_code", 200) == 202
    return server.agent_write_approvals.pending()["request_id"]


def _start(server, rid):
    return server.local_start_agent_write_trial(rid, server.AgentWriteTrialRequest(), _AppWindow(server))


def test_허락_전에_돌려_보고_허락하면_그_버전이_확인됨(env):
    server, store, runtime = env
    rid = _ask_patch(server, store)
    pending = server.agent_write_approvals.pending()
    assert pending["trial_available"] is True
    assert pending["summary"]["verification"]["success_conditions"], "변경될 버전의 결과 조건이 보여야 한다"

    started = _start(server, rid)
    assert started["status"] == "trial_started", started
    trial = _wait_trial(server, runtime, started["run_id"])
    assert trial["state"] == "done" and trial["result_state"] == "verified", trial
    assert all(c["passed"] for c in trial["conditions"]) and trial["conditions"]
    assert server._saved_verification("t1.ams")["state"] == "unverified"   # 허락 전 - 파일은 아직 옛 버전

    done = server.local_answer_agent_write_approval(
        rid, server.AgentWriteApprovalAnswerRequest(approved=True), _AppWindow(server))
    assert done["status"] == "applied"
    assert done["verification"]["state"] == "verified" and done["verification"]["kind"] == "trial"
    assert server._saved_verification("t1.ams")["state"] == "verified"


def test_시험_실행은_AI_활동_통계에_넣지_않는다(env, monkeypatch):
    server, store, runtime = env
    recorded = []
    monkeypatch.setattr(server.agent_metrics_store, "record_run", lambda run: recorded.append(run))
    rid = _ask_patch(server, store)
    started = _start(server, rid)
    _wait_trial(server, runtime, started["run_id"])
    assert recorded == []


def test_앱_창이_아니면_돌려_볼_수_없다(env):
    server, store, _runtime = env
    rid = _ask_patch(server, store)
    blocked = server.local_start_agent_write_trial(rid, server.AgentWriteTrialRequest(), _NotAppWindow())
    assert blocked.status_code == 403
    assert server.agent_write_approvals.pending()["trial"] is None


def test_거절하면_시험_결과는_확인_기록에만_남고_파일은_그대로(env):
    server, store, runtime = env
    rid = _ask_patch(server, store)
    before = store.get_source("t1.ams")["fingerprint"]
    started = _start(server, rid)
    _wait_trial(server, runtime, started["run_id"])
    server.local_answer_agent_write_approval(
        rid, server.AgentWriteApprovalAnswerRequest(approved=False), _AppWindow(server))
    assert store.get_source("t1.ams")["fingerprint"] == before
    assert server._saved_verification("t1.ams")["state"] == "unverified"


class _FakeWindow:
    def __init__(self, log):
        self.log = log

    def minimize(self):
        self.log.append("minimize")

    def restore(self):
        self.log.append("restore")

    def show(self):
        self.log.append("show")


def test_시험_중에는_본_창을_내리고_끝나면_되살린다(env, monkeypatch):
    """본 창이 대상 프로그램을 가리면 매크로가 Ornel 창을 누른다 - 평소 ▶ 실행과 똑같이 비켜 준다."""
    server, store, runtime = env
    rid = _ask_patch(server, store)
    log = []
    real_start = runtime.start_run

    def spying_start(*args, **kwargs):
        log.append("start_run")
        return real_start(*args, **kwargs)

    monkeypatch.setattr(runtime, "start_run", spying_start)
    monkeypatch.setattr(server, "webview_window", _FakeWindow(log))
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "_WINDOW_MINIMIZED_BY_ORNEL", False)
    started = _start(server, rid)
    _wait_trial(server, runtime, started["run_id"])
    deadline = time.monotonic() + 3
    while "restore" not in log and time.monotonic() < deadline:
        time.sleep(0.02)
    assert log[:2] == ["minimize", "start_run"], log       # 입력이 나가기 전에 내린다
    assert "restore" in log and server._WINDOW_MINIMIZED_BY_ORNEL is False


def test_시작하지_못하면_내린_창을_바로_되살린다(env, monkeypatch):
    server, store, runtime = env
    rid = _ask_patch(server, store)
    log = []

    def refuse(*args, **kwargs):
        raise AgentRuntimeError("run_conflict", "이미 실행 중입니다.", 409)

    monkeypatch.setattr(runtime, "start_run", refuse)
    monkeypatch.setattr(server, "webview_window", _FakeWindow(log))
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "_WINDOW_MINIMIZED_BY_ORNEL", False)
    response = _start(server, rid)
    assert getattr(response, "status_code", 200) == 409
    assert log[0] == "minimize" and "restore" in log
    assert server.agent_write_approvals.pending()["trial"] is None


def test_숨은_채_켜진_앱은_창을_건드리지_않는다(env, monkeypatch):
    server, store, runtime = env
    rid = _ask_patch(server, store)
    log = []
    monkeypatch.setattr(server, "webview_window", _FakeWindow(log))
    monkeypatch.setattr(server, "window_hidden_from_user", True)
    monkeypatch.setattr(server, "_WINDOW_MINIMIZED_BY_ORNEL", False)
    started = _start(server, rid)
    _wait_trial(server, runtime, started["run_id"])
    assert log == []


def test_시험_결과_요약():
    import backend.server as server
    failed = server._write_trial_result({
        "status": "verification_failed", "duration_seconds": 3.2,
        "verification": {"passed": False, "conditions": [{"name": "완료", "passed": False, "error": "원문"}]}})
    assert failed["result_state"] == "failed" and failed["conditions"] == [{"name": "완료", "passed": False}]
    stopped = server._write_trial_result({"status": "stopped"})
    assert stopped["result_state"] == "stopped" and stopped["why"] == ""
    crashed = server._write_trial_result({"status": "failed", "failure": {"message": "창을 찾지 못했습니다" * 30}})
    assert crashed["result_state"] == "failed" and len(crashed["why"]) == 200
