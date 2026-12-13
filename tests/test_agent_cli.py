# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""MCP 표면이 저수준 클릭 대신 완성된 매크로 실행 도구를 노출하는지 확인한다."""

import io
import json
import os

import agent_cli
from agent_cli import MCPServer


class _Client:
    def __init__(self):
        self.recording_payload = None
        self.recovery_recipe_ids = []

    def health(self):
        return {"status": "ready", "engine_ready": True, "session_interactive": True}

    def capabilities(self):
        return {"actions": ["fixed_click"], "local_conditions": ["text"]}

    def authoring_guide(self, section=None):
        return {"section": section or "contents", "guide": "cycle ..."}

    def validate_workflow(self, script):
        return {"valid": True, "script_length": len(script)}

    def create_workflow(
        self, name, script, overwrite=False, metadata=None, expected_fingerprint=None,
    ):
        return {"status": "created", "id": name, "overwrite": overwrite,
                "metadata": metadata, "fingerprint": expected_fingerprint}

    def save_workflow(
        self, name, steps, inputs=None, variables=None, metadata=None,
        overwrite=False, expected_fingerprint=None,
    ):
        return {
            "status": "created", "id": name, "validated": True,
            "authoring_route": "simple_steps", "guide_calls_required": 0,
            "translation_ms": 1.25,
            "quality": {"uses_fixed_coordinates": False},
            "steps": steps, "inputs": inputs, "variables": variables,
            "metadata": metadata, "overwrite": overwrite,
            "fingerprint": expected_fingerprint,
        }

    def find_workflows(self, query="", limit=10):
        return {"query": query, "workflows": [{"id": "업무.ams", "name": "업무"}]}

    def set_workflow_metadata(self, workflow_id, metadata):
        return {"id": workflow_id, **metadata}

    def run_workflow(self, workflow, inputs=None, mode="live", recovery_recipe_id=None):
        self.recovery_recipe_ids.append(recovery_recipe_id)
        return {"run_id": "run-2", "workflow": workflow, "inputs": inputs,
                "mode": mode, "status": "running"}

    def get_workflow_source(self, workflow_id):
        return {"id": workflow_id, "script": "cycle ...", "fingerprint": "fp"}

    def patch_workflow(self, workflow_id, patch, expected_fingerprint=None):
        return {"status": "patched", "id": workflow_id, "fingerprint": expected_fingerprint}

    def list_macros(self):
        return {"macros": [{"id": "업무.json"}]}

    def start_run(
        self, macro, variables, inputs=None, mode="live", success_conditions=None,
        recovery_recipe_id=None,
    ):
        self.recovery_recipe_ids.append(recovery_recipe_id)
        return {"run_id": "run-1", "macro": macro, "input_variables": variables, "status": "running"}

    def wait(self, run_id, timeout):
        return {"run_id": run_id, "status": "completed", "output_variables": {"결과": 1}}

    def get_run(self, run_id):
        return {"run_id": run_id, "status": "running"}

    def checkpoint_view(self, run_id):
        return {"run_id": run_id, "checkpoint_id": "check", "unchanged": True}

    def begin_recording(self, payload):
        self.recording_payload = dict(payload)
        return {"session_id": "record-1", "state": "awaiting_approval"}

    def active(self):
        return {"active_run": None}

    def stop_run(self, run_id):
        return {"run_id": run_id, "status": "stopped"}

    def signal(self, name, status, message):
        return {"name": name, "signal_status": status, "message": message}

    def submit_decision(self, run_id, checkpoint_id, detected, message="", values=None):
        return {"status": "decision_received", "run_id": run_id,
                "checkpoint_id": checkpoint_id, "detected": detected}


def _result_text(response):
    # 바깥 글이 담긴 결과는 앞에 ⟦자료 칸 시작⟧ 표시가 붙는다(4차 점검 E2) - 결과 JSON은 그다음 칸이다.
    blocks = [b for b in response["result"]["content"] if b.get("type") == "text"]
    if blocks and blocks[0]["text"] == agent_cli.UNTRUSTED_TEXT_OPEN:
        blocks = blocks[1:]
    return json.loads(blocks[0]["text"])


def test_mcp_초기화와_도구목록():
    server = MCPServer(_Client())
    init = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": "2025-06-18"}})
    assert init["result"]["serverInfo"]["name"] == "ornel"
    assert init["result"]["capabilities"]["prompts"]["listChanged"] is False
    instructions = init["result"]["instructions"]
    assert len(instructions) < 700
    assert all(term in instructions for term in (
        "save_workflow", "test_workflow", "fingerprint", "propose_repair",
        "find_failures", "전송·삭제·구매"))
    listed = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {tool["name"] for tool in listed["result"]["tools"]}
    assert {
        "get_ornel_capabilities", "get_authoring_guide", "get_workflow_source",
        "validate_workflow", "save_workflow", "create_workflow", "patch_workflow", "find_workflows",
        "set_workflow_metadata", "run_workflow", "test_workflow",
        "list_macros", "run_macro", "get_run", "stop_run", "send_signal",
        "submit_decision", "health_check",
        "observe_checkpoint",
    } <= names
    by_name = {tool["name"]: tool for tool in listed["result"]["tools"]}
    step_schema = by_name["save_workflow"]["inputSchema"]["properties"]["steps"]["items"]
    assert "click_text" in step_schema["properties"]["do"]["enum"]
    assert {"retry", "condition", "steps", "variable"} <= set(step_schema["properties"])
    usage_schema = by_name["report_ai_usage"]["inputSchema"]["properties"]
    assert usage_schema["event_id"]["type"] == "string"
    repair_schema = by_name["propose_repair"]["inputSchema"]
    assert "expected_fingerprint" in repair_schema["required"]


def test_mcp_heartbeat는_클라이언트가_응답을_읽은_뒤에만_시작한다():
    """initialize 응답을 상대가 못 읽는 일이 실제로 있었다(안내문 인코딩 사고). 그때
    heartbeat만 계속 나가서 화면은 몇 시간 동안 '사용 가능'이라고 거짓말을 했다.
    그래서 상대가 우리 응답을 읽었다는 증거가 온 뒤에만 heartbeat를 시작한다."""
    server = MCPServer(_Client())
    started = []
    server._start_heartbeat = lambda version: started.append(version)

    server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18"}})
    assert started == []

    server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert started == ["2025-06-18"]

    # 두 번 시작하지 않는다.
    server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert started == ["2025-06-18"]


def test_mcp_initialized를_안_보내는_클라이언트도_도구를_부르면_연결로_친다():
    server = MCPServer(_Client())
    started = []
    server._start_heartbeat = lambda version: started.append(version)
    server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18"}})
    server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert started == ["2025-06-18"]


def test_mcp_계약지문은_프로필별_실제도구와_안내문으로_결정된다():
    full = MCPServer(_Client(), profile="full")
    author = MCPServer(_Client(), profile="author")
    assert full.bridge_fingerprint == agent_cli._mcp_contract_fingerprint(full.tools)
    assert author.bridge_fingerprint == agent_cli._mcp_contract_fingerprint(author.tools)
    assert full.bridge_fingerprint != author.bridge_fingerprint


def test_mcp_지문계산이_실패해도_heartbeat는_계속_보낸다():
    class _HeartbeatClient:
        def __init__(self):
            self.calls = []

        def heartbeat(self, *args):
            self.calls.append(args)
            return {"status": "ok"}

    original = agent_cli._mcp_contract_fingerprint
    old_connection = os.environ.get("ORNEL_CONNECTION_ID")
    agent_cli._mcp_contract_fingerprint = lambda *args, **kwargs: 1 / 0
    os.environ["ORNEL_CONNECTION_ID"] = "codex"
    client = _HeartbeatClient()
    try:
        server = MCPServer(client, profile="full")
        server._heartbeat("2025-06-18")
    finally:
        agent_cli._mcp_contract_fingerprint = original
        if old_connection is None:
            os.environ.pop("ORNEL_CONNECTION_ID", None)
        else:
            os.environ["ORNEL_CONNECTION_ID"] = old_connection
    assert server.bridge_fingerprint is None
    assert len(client.calls) == 1
    assert client.calls[0][3] is None
    assert client.calls[0][4] == "full"


def test_mcp_실행용과_제작용_도구목록을_분리한다():
    execute = {tool["name"] for tool in MCPServer(_Client(), profile="execute").tools}
    author = {tool["name"] for tool in MCPServer(_Client(), profile="author").tools}
    assert "run_workflow" in execute and "start_action_recording" not in execute
    assert "start_action_recording" in author and "create_visual_condition" in author
    assert "save_workflow" in author and "save_workflow" not in execute
    assert "observe_checkpoint" in execute and "observe_checkpoint" in author


def test_mcp_하이브리드_관찰_행동과_trace_저장을_권한별로_노출한다():
    class HybridClient(_Client):
        def __init__(self):
            super().__init__()
            self.calls = []

        def hybrid_request(self, method, path, payload=None):
            self.calls.append((method, path, payload))
            return {"status": "ok", "method": method, "path": path, "payload": payload}

    client = HybridClient()
    execute = MCPServer(client, profile="execute")
    author = MCPServer(client, profile="author")
    execute_names = {tool["name"] for tool in execute.tools}
    author_names = {tool["name"] for tool in author.tools}
    assert {"start_browser_trace", "observe_browser", "decide_browser",
            "browser_action", "finish_browser_trace"} <= execute_names
    assert {"preview_trace_workflow", "save_trace_workflow"} <= author_names
    assert "save_trace_workflow" not in execute_names

    response = execute.handle({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "browser_action", "arguments": {
            "session_id": "sess-1", "command_id": "click-1", "op": "click",
            "by": "role", "role": "button", "target": "검색",
            "expected_observation_id": "obs-1",
        }},
    })
    assert _result_text(response)["status"] == "ok"
    assert client.calls[-1][0] == "POST"
    assert client.calls[-1][1] == "/api/agent/hybrid/sessions/sess-1/actions"
    assert client.calls[-1][2]["command_id"] == "click-1"

    response = author.handle({
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "save_trace_workflow", "arguments": {
            "trace_id": "trace-1", "name": "검색", "preview_token": "digest",
            "acknowledge_linear_replay": True,
        }},
    })
    assert _result_text(response)["status"] == "ok"
    assert client.calls[-1][1] == "/api/agent/hybrid/traces/trace-1/save"
    assert client.calls[-1][2]["acknowledge_linear_replay"] is True


def test_mcp_체크포인트_화면은_전용도구로_한번만_요청한다():
    server = MCPServer(_Client(), profile="execute")
    response = server.handle({
        "jsonrpc": "2.0", "id": 20, "method": "tools/call",
        "params": {"name": "observe_checkpoint", "arguments": {"run_id": "run-1"}},
    })
    result = _result_text(response)
    assert result["run_id"] == "run-1"
    assert result["unchanged"] is True


def test_mcp_에이전트는_녹화를_스스로_승인할수없다():
    client = _Client()
    server = MCPServer(client, profile="author")
    response = server.handle({
        "jsonrpc": "2.0", "id": 21, "method": "tools/call",
        "params": {"name": "start_action_recording", "arguments": {
            "workflow_id": "업무.ams", "cycle": 0,
        }},
    })
    assert _result_text(response)["state"] == "awaiting_approval"
    assert client.recording_payload["user_approved"] is False


def test_mcp_run_macro_한번으로_완료까지_기다린다():
    server = MCPServer(_Client())
    response = server.handle({
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "run_macro", "arguments": {
            "macro": "업무.json", "variables": {"시작": 3}, "wait": True,
        }},
    })
    result = _result_text(response)
    assert result["status"] == "completed"
    assert result["output_variables"]["결과"] == 1


def test_mcp_성공조건의_최종상태는_제한시간까지_헛되이_기다리지_않는다():
    """성공 조건이 있으면 런타임은 completed 대신 succeeded/verification_failed/
    completed_unverified로 끝난다. 이 상태를 모르면 이미 끝난 작업을 기본 5분간 폴링한다."""
    original_monotonic = agent_cli.time.monotonic
    original_sleep = agent_cli.time.sleep
    try:
        agent_cli.time.sleep = lambda _seconds: None
        for status in ("succeeded", "verification_failed", "completed_unverified"):
            ticks = iter((0.0, 1.0, 301.0))
            agent_cli.time.monotonic = lambda: next(ticks)
            client = agent_cli.AgentClient.__new__(agent_cli.AgentClient)
            calls = []
            client.get_run = lambda run_id, _status=status: (
                calls.append(run_id) or {"run_id": run_id, "status": _status}
            )

            result = client.wait("run-success-condition", 300)

            assert result["status"] == status
            assert calls == ["run-success-condition"], (
                f"이미 끝난 {status} 상태를 {len(calls)}번 조회함")
    finally:
        agent_cli.time.monotonic = original_monotonic
        agent_cli.time.sleep = original_sleep


def test_mcp_복구방법을_사용한_실행은_결과집계용_id를_서버에_전달한다():
    """복구 패치를 적용한 뒤 recipe id를 실행에 연결하지 않으면 성공·실패 횟수가
    영원히 0이라서, 같은 실패가 반복되어도 검증된 복구법을 우선할 수 없다."""
    client = _Client()
    server = MCPServer(client)
    listed = server.handle({"jsonrpc": "2.0", "id": 30, "method": "tools/list"})
    schemas = {tool["name"]: tool["inputSchema"] for tool in listed["result"]["tools"]}
    assert "recovery_recipe_id" in schemas["run_macro"]["properties"]
    assert "recovery_recipe_id" in schemas["run_workflow"]["properties"]

    for request_id, name, arguments in (
        (31, "run_macro", {"macro": "업무.json", "recovery_recipe_id": "recipe-macro"}),
        (32, "run_workflow", {"workflow": "업무", "recovery_recipe_id": "recipe-workflow"}),
    ):
        response = server.handle({
            "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        })
        assert "error" not in response

    assert client.recovery_recipe_ids == ["recipe-macro", "recipe-workflow"]


def test_mcp_워크플로를_검증하고_편집화면과_분리해_저장한다():
    server = MCPServer(_Client())
    checked = server.handle({
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "validate_workflow", "arguments": {"script": "cycle ..."}},
    })
    assert _result_text(checked)["valid"] is True
    created = server.handle({
        "jsonrpc": "2.0", "id": 5, "method": "tools/call",
        "params": {"name": "create_workflow", "arguments": {
            "name": "반복업무", "script": "cycle ...",
        }},
    })
    assert _result_text(created)["status"] == "created"


def test_mcp_간단단계는_가이드없이_한번에_저장한다():
    server = MCPServer(_Client(), profile="author")
    response = server.handle({
        "jsonrpc": "2.0", "id": 51, "method": "tools/call",
        "params": {"name": "save_workflow", "arguments": {
            "name": "이미지 생성",
            "inputs": {"프롬프트파일": {"type": "path", "default": "C:\\prompt.txt"}},
            "steps": [
                {"do": "open_url", "url": "https://chatgpt.com/"},
                {"do": "wait_for_text", "text": "ChatGPT에게 물어보세요"},
                {"do": "type", "file": "${프롬프트파일}"},
                {"do": "key", "key": "enter"},
            ],
        }},
    })
    result = _result_text(response)
    assert result["status"] == "created" and result["validated"] is True
    assert result["guide_calls_required"] == 0
    assert result["quality"]["uses_fixed_coordinates"] is False


def test_mcp_반복업무_구축프롬프트를_제공한다():
    server = MCPServer(_Client())
    listed = server.handle({"jsonrpc": "2.0", "id": 6, "method": "prompts/list"})
    assert listed["result"]["prompts"][0]["name"] == "build_recurring_workflow"
    prompt = server.handle({
        "jsonrpc": "2.0", "id": 7, "method": "prompts/get",
        "params": {"name": "build_recurring_workflow", "arguments": {"task": "보고서 작업"}},
    })
    text = prompt["result"]["messages"][0]["content"]["text"]
    assert "보고서 작업" in text and "find_workflows" in text and "test_workflow" in text


def test_mcp_깨진_json에도_parse_error로_응답한다():
    server = MCPServer(_Client())
    response = server._handle_raw_message(b'{"jsonrpc":"2.0","id":8,')
    assert response["id"] is None
    assert response["error"]["code"] == -32700


def test_mcp_json이_객체가_아니면_invalid_request로_응답한다():
    server = MCPServer(_Client())
    response = server._handle_raw_message(b'[]')
    assert response["id"] is None
    assert response["error"]["code"] == -32600


def test_mcp_예상하지_못한_도구오류_뒤에도_다음_요청을_받는다():
    class BrokenClient(_Client):
        def health(self):
            raise RuntimeError("unexpected")

    server = MCPServer(BrokenClient())
    failed = server._handle_raw_message(json.dumps({
        "jsonrpc": "2.0", "id": 9, "method": "tools/call",
        "params": {"name": "health_check", "arguments": {}},
    }).encode("utf-8"))
    assert failed["id"] == 9
    assert failed["error"]["code"] == -32603

    ping = server._handle_raw_message(
        b'{"jsonrpc":"2.0","id":10,"method":"ping"}')
    assert ping == {"jsonrpc": "2.0", "id": 10, "result": {}}


def test_mcp_지원하지_않는_버전을_그대로_동의하지_않는다():
    server = MCPServer(_Client())
    response = server.handle({
        "jsonrpc": "2.0", "id": 11, "method": "initialize",
        "params": {"protocolVersion": "2099-01-01"},
    })
    assert response["result"]["protocolVersion"] == "2025-06-18"


def test_mcp_잘못된_id와_params는_표준오류로_응답한다():
    server = MCPServer(_Client())
    null_id = server.handle({"jsonrpc": "2.0", "id": None, "method": "ping"})
    assert null_id["error"]["code"] == -32600

    bad_params = server.handle({
        "jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": [],
    })
    assert bad_params["id"] == 12
    assert bad_params["error"]["code"] == -32602


def test_mcp_없는_도구와_객체가_아닌_인자는_invalid_params다():
    server = MCPServer(_Client())
    unknown = server.handle({
        "jsonrpc": "2.0", "id": 13, "method": "tools/call",
        "params": {"name": "does_not_exist", "arguments": {}},
    })
    assert unknown["error"]["code"] == -32602

    bad_arguments = server.handle({
        "jsonrpc": "2.0", "id": 14, "method": "tools/call",
        "params": {"name": "health_check", "arguments": []},
    })
    assert bad_arguments["error"]["code"] == -32602

    unknown_field = server.handle({
        "jsonrpc": "2.0", "id": 17, "method": "tools/call",
        "params": {"name": "health_check", "arguments": {"ignored": True}},
    })
    assert unknown_field["error"]["code"] == -32602

    out_of_range = server.handle({
        "jsonrpc": "2.0", "id": 18, "method": "tools/call",
        "params": {"name": "find_workflows", "arguments": {
            "query": "업무", "limit": 999,
        }},
    })
    assert out_of_range["error"]["code"] == -32602

    wrong_nested_type = server.handle({
        "jsonrpc": "2.0", "id": 19, "method": "tools/call",
        "params": {"name": "run_macro", "arguments": {
            "variables": {"횟수": "셋"},
        }},
    })
    assert wrong_nested_type["error"]["code"] == -32602


def test_mcp_필수_프롬프트_인자가_없으면_invalid_params다():
    server = MCPServer(_Client())
    response = server.handle({
        "jsonrpc": "2.0", "id": 15, "method": "prompts/get",
        "params": {"name": "build_recurring_workflow", "arguments": {}},
    })
    assert response["error"]["code"] == -32602


def test_mcp_stdio가_알림에는_응답하지_않고_eof에서_정상종료한다():
    import agent_cli

    class Input:
        buffer = io.BytesIO(
            b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
            b'{"jsonrpc":"2.0","id":16,"method":"ping"}\n')

    output = io.StringIO()
    real_stdin = agent_cli.sys.stdin
    real_stdout = agent_cli.sys.stdout
    agent_cli.sys.stdin = Input()
    agent_cli.sys.stdout = output
    try:
        assert MCPServer(_Client()).run() == 0
    finally:
        agent_cli.sys.stdin = real_stdin
        agent_cli.sys.stdout = real_stdout

    lines = [json.loads(line) for line in output.getvalue().splitlines()]
    assert lines == [{"jsonrpc": "2.0", "id": 16, "result": {}}]


# ── AI가 시키지도 않은 일에 Ornel을 부르지 않는가 ──────────────────────
#
# **사용자 신고**: AI 에이전트가 Ornel을 쓰라고 하지 않은 작업에도 Ornel을 호출해서
# 갑자기 Ornel이 켜졌다. 원인은 상시 지시문의 첫 문장이었다 — "반복 업무는 health_check
# 후 find_workflows로 먼저 찾고…"에는 **조건이 없어서**, AI는 파일 이름 바꾸기처럼 자기가
# 직접 하면 되는 일도 "반복적"이라는 이유로 Ornel을 불렀다. health_check는 앱을 자동
# 실행하므로 그 순간 사용자 화면에 Ornel이 켜졌다.

def test_지시문은_언제_쓰는지를_먼저_말한다():
    """상시 지시문의 **첫 문장**이 곧 "언제 이 도구를 쓰는가"의 답이 된다.
    사용법으로 시작하면 AI는 "쓸지 말지"를 이미 정한 뒤로 읽는다."""
    import agent_cli

    first = agent_cli.AGENT_INSTRUCTIONS.split(". ")[0]
    assert "사용자가" in first and "때만" in first, first


def test_지시문은_반복적이라는_이유만으로_부르지_말라고_말한다():
    """예전 지시문이 정확히 그 반대를 시켰다."""
    import agent_cli

    text = agent_cli.AGENT_INSTRUCTIONS
    assert "반복적이라는" in text and "이유가 되지 않습니다" in text
    # 예전의 무조건 지시가 되살아나지 않게 못을 박는다.
    assert not text.startswith("반복 업무는"), "조건 없는 옛 첫 문장이 돌아왔다"


def test_지시문은_도구를_부르면_앱이_켜진다는_사실을_알린다():
    """이걸 모르면 "일단 확인만 해보자"가 되고, 그게 사용자 화면에 창을 띄운다."""
    import agent_cli

    text = agent_cli.AGENT_INSTRUCTIONS
    assert "RUNNIVE 앱이 실행됩니다" in text
    assert "health_check" in text


def test_앱을_켜는_도구는_설명에도_그_사실을_적는다():
    """지시문을 흘려 읽은 AI가 도구 목록만 보고 고를 수도 있다. 두 곳 다 적혀 있어야 한다."""
    import agent_cli

    tools = {tool["name"]: tool["description"] for tool in agent_cli.TOOLS}
    assert "실행시킵니다" in tools["health_check"], tools["health_check"]
    assert "화면 자동화" in tools["health_check"]
    # 능력 조회도 "반복 업무"만 보고 부르지 않게 조건을 붙였다.
    assert "화면 자동화" in tools["get_ornel_capabilities"]


def test_자동_실행을_꺼두면_그_사실을_그대로_알린다():
    """자동 실행을 끈 것은 고장이 아니라 사용자의 선택이다. 두 상태를 같은 문장으로
    알리면 "왜 안 되지"를 찾다가 멀쩡한 설정을 의심하게 된다."""
    import agent_cli

    client = agent_cli.AgentClient(base_url="http://127.0.0.1:59998",
                                   token="x", auto_start=False)
    try:
        client.request("GET", "/api/agent/health")
        raise AssertionError("연결되면 안 되는 주소인데 성공했다")
    except agent_cli.AgentClientError as exc:
        assert "ORNEL_AUTO_START=0" in str(exc), exc
        assert "직접 실행한 뒤" in str(exc), exc


def test_자동_실행은_기본으로_켜져_있다():
    """끄는 것은 사용자의 선택이고, 기본 동작을 이번 수정이 바꾸지는 않는다."""
    import agent_cli
    import os

    saved = os.environ.pop("ORNEL_AUTO_START", None)
    try:
        assert agent_cli.AgentClient(base_url="http://x", token="x").auto_start is True
    finally:
        if saved is not None:
            os.environ["ORNEL_AUTO_START"] = saved
