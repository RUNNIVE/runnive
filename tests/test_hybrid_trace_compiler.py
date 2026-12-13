# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""성공 Trace만 기존 .ams 워크플로로 변환한다."""

import os
import tempfile

import script_format
from backend.agent_workflows import AgentWorkflowStore
from backend.hybrid_trace import TraceStore
from backend.hybrid_trace_compiler import TraceCompiler, TraceCompileError


def _trace(store):
    trace_id = store.start(owner="agent-1")["trace_id"]
    for index, intent in enumerate((
        {"op": "goto", "backend": "managed", "url": "https://example.test/"},
        {"op": "fill", "backend": "managed", "by": "label", "target": "검색어",
         "value_ref": "검색어"},
        {"op": "click", "backend": "managed", "by": "role", "role": "button",
         "target": "검색"},
    )):
        store.append(trace_id, {
            "kind": "action", "step_id": f"step-{index}",
            "before_id": f"obs-{index}", "after_id": f"obs-{index + 1}",
            "intent": intent,
            "result": {"status": "completed", "backend": "managed"},
        })
    store.finish(trace_id)
    return trace_id


def test_성공_trace를_미리보고_일반_ams로_저장한다():
    with tempfile.TemporaryDirectory() as root:
        traces = TraceStore(os.path.join(root, "traces"))
        store = AgentWorkflowStore(
            os.path.join(root, "saves"), os.path.join(root, "saves", "script_assets"),
            script_module=script_format)
        trace_id = _trace(traces)
        compiler = TraceCompiler(traces, store)
        preview = compiler.preview(trace_id, "검색 재사용")
        assert "backend=managed" in preview["script"]
        assert "${검색어}" in preview["script"]
        assert preview["metadata"]["input_schema"]["검색어"]["required"] is True
        saved = compiler.save(trace_id, "검색 재사용", preview_token=preview["preview_token"])
        assert saved["id"] == "검색 재사용.ams"
        assert store.get_source(saved["id"])["script"] == preview["script"]
        assert store.metadata_for(saved["id"])["input_schema"]["검색어"]["required"] is True


def test_미리보기_지문이_없거나_틀리면_저장하지_않는다():
    with tempfile.TemporaryDirectory() as root:
        traces = TraceStore(os.path.join(root, "traces"))
        store = AgentWorkflowStore(
            os.path.join(root, "saves"), os.path.join(root, "saves", "script_assets"),
            script_module=script_format)
        trace_id = _trace(traces)
        compiler = TraceCompiler(traces, store)
        try:
            compiler.save(trace_id, "저장 금지", preview_token="stale")
        except TraceCompileError as exc:
            assert exc.code == "trace_changed"
        else:
            raise AssertionError("미리보지 않은 Trace가 저장됐습니다")
        assert not os.path.exists(os.path.join(root, "saves", "저장 금지.ams"))


def test_실패한_행동이_있는_trace를_완성된_매크로로_속이지_않는다():
    with tempfile.TemporaryDirectory() as root:
        traces = TraceStore(os.path.join(root, "traces"))
        store = AgentWorkflowStore(
            os.path.join(root, "saves"), os.path.join(root, "saves", "script_assets"),
            script_module=script_format)
        trace_id = traces.start(owner="agent-1")["trace_id"]
        traces.append(trace_id, {
            "kind": "action", "step_id": "step-1", "intent": {
                "op": "click", "backend": "managed", "by": "text", "target": "전송"},
            "result": {"status": "failed", "backend": "managed", "code": "target_missing"},
        })
        traces.finish(trace_id)
        try:
            TraceCompiler(traces, store).preview(trace_id, "실패 기록")
        except TraceCompileError as exc:
            assert exc.code == "trace_failed"
        else:
            raise AssertionError("실패한 Trace가 재생 가능한 것으로 표시됐습니다")


def test_읽기_결과_변수도_미리보기와_실제_저장에서_같이_남는다():
    with tempfile.TemporaryDirectory() as root:
        traces = TraceStore(os.path.join(root, "traces"))
        store = AgentWorkflowStore(
            os.path.join(root, "saves"), os.path.join(root, "saves", "script_assets"),
            script_module=script_format)
        trace_id = traces.start(owner="agent-1")["trace_id"]
        traces.append(trace_id, {
            "kind": "action", "step_id": "step-1", "intent": {
                "op": "read", "backend": "managed", "by": "text", "target": "결과",
                "into": "결과값"},
            "result": {"status": "completed", "backend": "managed"},
        })
        traces.finish(trace_id)
        compiler = TraceCompiler(traces, store)
        preview = compiler.preview(trace_id, "결과 읽기")
        saved = compiler.save(trace_id, "결과 읽기", preview_token=preview["preview_token"])
        state = store.get_data(saved["id"])["data"]
        assert state["variables"]["결과값"] == 0
        assert list(state["actions"].values())[0]["var_name"] == "결과값"


def test_판단이_들어간_trace를_조건없는_직선_매크로로_조용히_저장하지_않는다():
    with tempfile.TemporaryDirectory() as root:
        traces = TraceStore(os.path.join(root, "traces"))
        store = AgentWorkflowStore(
            os.path.join(root, "saves"), os.path.join(root, "saves", "script_assets"),
            script_module=script_format)
        trace_id = traces.start(owner="agent-1")["trace_id"]
        traces.append(trace_id, {
            "kind": "decision", "step_id": "decision-1", "checkpoint_id": "check-1",
            "observation_id": "obs-1", "choice": "전송", "provider": "connected_agent",
            "status": "decided",
        })
        traces.append(trace_id, {
            "kind": "action", "step_id": "action-1", "before_id": "obs-1",
            "after_id": "obs-2", "intent": {"op": "click", "backend": "managed",
                                            "by": "role", "role": "button", "target": "전송"},
            "result": {"status": "completed", "backend": "managed"},
        })
        traces.finish(trace_id)
        compiler = TraceCompiler(traces, store)
        preview = compiler.preview(trace_id, "판단 포함")
        assert preview["requires_linear_replay_ack"] is True
        assert any("판단" in warning for warning in preview["warnings"])
        try:
            compiler.save(trace_id, "판단 포함", preview_token=preview["preview_token"])
        except TraceCompileError as exc:
            assert exc.code == "linear_replay_ack_required"
        else:
            raise AssertionError("판단이 빠진 매크로를 확인 없이 저장했습니다")
        assert not os.path.exists(os.path.join(root, "saves", "판단 포함.ams"))
        saved = compiler.save(trace_id, "판단 포함", preview_token=preview["preview_token"],
                              acknowledge_linear_replay=True)
        assert saved["id"] == "판단 포함.ams"
