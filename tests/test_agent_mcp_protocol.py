# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 Ornel에 붙는 다리의 규약을 지키는가.

MCP는 JSON-RPC 2.0을 stdout으로 주고받는다. 여기서 한 줄만 어긋나도 **특정 AI
앱에서만** 연결이 안 되는데, 그런 고장은 원인을 찾기가 아주 어렵다. 실제로 이
프로젝트에서 한 번 겪었다 - 안내문이 cp949로 나가는 바람에 Codex가 응답을
파싱하지 못하고 서버를 통째로 버렸는데, 하트비트는 계속 나가서 Ornel 화면은 몇
시간 동안 "사용 가능"이라고 말했다(agent_cli의 initialize 주석).

이 파일은 그 규약을 못으로 박아둔다. agent_cli.py는 함수 72개 중 20개만 시험이
부르던 파일이라(27%), 여기가 비어 있었다.
"""
import json

import agent_cli
from agent_cli import _validate_mcp_value


class _Dummy:
    def health(self):
        return {"status": "ready"}


def _server():
    return agent_cli.MCPServer(client=_Dummy())


# ── 알림(id 없는 메시지)에는 응답하지 않는다 ─────────────────────────────────
def test_알림에는_응답하지_않는다():
    """JSON-RPC에서 id 없는 메시지는 알림이다. 여기에 답을 보내면 클라이언트가
    짝이 안 맞는 응답을 받고 연결을 버릴 수 있다."""
    server = _server()
    for method in ("notifications/initialized", "notifications/알수없음", "tools/list"):
        assert server.handle({"jsonrpc": "2.0", "method": method}) is None, method


# ── 요청에는 같은 id로 답한다 ────────────────────────────────────────────────
def test_요청에는_받은_id_그대로_답한다():
    server = _server()
    for request_id in (7, "abc", 0):
        response = server.handle(
            {"jsonrpc": "2.0", "id": request_id, "method": "tools/list"})
        assert response is not None, request_id
        assert response["id"] == request_id, f"{request_id!r} → {response['id']!r}"
        assert response.get("jsonrpc") == "2.0"


# ── 잘못된 메시지는 규약이 정한 번호로 거절한다 ──────────────────────────────
def _error_code(server, message):
    response = (server.handle(message) if isinstance(message, dict)
                else server._handle_raw_message(message))
    assert response is not None and "error" in response, response
    return response["error"]["code"]


def test_잘못된_메시지를_규약대로_거절한다():
    server = _server()
    cases = {
        -32600: [                                   # Invalid Request
            {"id": 1, "method": "tools/list"},                       # jsonrpc 빠짐
            {"jsonrpc": "1.0", "id": 1, "method": "tools/list"},     # 옛 버전
            {"jsonrpc": "2.0", "id": 1, "method": 123},              # method가 글자 아님
            {"jsonrpc": "2.0", "id": True, "method": "tools/list"},  # id가 참거짓
            {},
            b"[1,2,3]",                                              # JSON이지만 객체 아님
        ],
        -32601: [{"jsonrpc": "2.0", "id": 1, "method": "없는method"}],   # Method not found
        -32602: [{"jsonrpc": "2.0", "id": 1, "method": "tools/list",
                  "params": [1]}],                                   # Invalid params
        -32700: [b'{"jsonrpc": "2.0", '],                            # Parse error
    }
    for expected, messages in cases.items():
        for message in messages:
            got = _error_code(server, message)
            assert got == expected, f"{message!r} → {got} (기대 {expected})"


def test_도구_호출의_잘못된_인자를_거절한다():
    server = _server()
    assert _error_code(server, {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "없는도구", "arguments": {}}}) == -32602
    assert _error_code(server, {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "health_check", "arguments": []}}) == -32602


def test_정상_도구_호출은_결과와_구조화된_내용을_함께_준다():
    """글자 요약은 몇몇 열쇠만 남기지만, structuredContent에는 전체가 실려야 한다.
    요약만 보고 필요한 값이 사라졌다고 오해하면 안 된다."""
    server = _server()
    response = server.handle({
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "health_check", "arguments": {}}})
    result = response["result"]
    assert result["isError"] is False
    assert result["structuredContent"] == {"status": "ready"}
    assert json.loads(result["content"][0]["text"]) == {"status": "ready"}


# ── 인자 검증기 ─────────────────────────────────────────────────────────────
def _all_tools():
    tools = []
    for group in ("TOOLS", "AUTHORING_TOOLS", "MEASUREMENT_RECOVERY_TOOLS"):
        tools += getattr(agent_cli, group, [])
    return tools


def _minimal_arguments(schema):
    """스키마가 요구하는 최소한의 올바른 값."""
    kind = schema.get("type")
    if schema.get("enum"):
        return schema["enum"][0]
    if kind == "object":
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        return {name: _minimal_arguments(properties[name])
                for name in required if name in properties}
    if kind == "array":
        item = schema.get("items")
        count = max(1, int(schema.get("minItems", 1)))
        return [_minimal_arguments(item) if isinstance(item, dict) else "x"
                for _ in range(count)]
    if kind == "integer":
        return int(schema.get("minimum", 1))
    if kind == "number":
        return float(schema.get("minimum", 1))
    if kind == "boolean":
        return True
    return "값"


def test_모든_도구가_필수_인자만으로_통과한다():
    """검증기가 너무 빡빡하면 AI는 그 도구를 아예 못 쓴다. 거절당하는 쪽보다
    이쪽이 알아채기 어렵다 - AI는 그냥 다른 방법을 찾아 헤맨다."""
    rejected = []
    for tool in _all_tools():
        schema = tool.get("inputSchema") or {}
        try:
            _validate_mcp_value(_minimal_arguments(schema), schema)
        except ValueError as exc:
            rejected.append(f"{tool['name']}: {exc}")
    assert not rejected, "정상 호출을 거절하는 도구: " + "; ".join(rejected)


def test_스키마가_말하는_제약을_실제로_지킨다():
    """광고한 제약을 안 지키면, 다음에 추가되는 제약도 아무도 안 지킨다."""
    cases = [
        ({"type": "string", "minLength": 1}, ""),
        ({"type": "string", "maxLength": 3}, "너무긴값"),
        ({"type": "integer", "minimum": 1}, 0),
        ({"type": "integer", "maximum": 10}, 99),
        ({"type": "array", "minItems": 2, "items": {"type": "string"}}, ["하나"]),
        ({"type": "string", "enum": ["a", "b"]}, "c"),
        ({"type": "integer"}, "숫자아님"),
        ({"type": "number"}, float("inf")),
        ({"type": "boolean"}, 1),
        ({"type": "object", "properties": {"a": {"type": "string"}},
          "required": ["a"]}, {}),
        ({"type": "object", "properties": {"a": {"type": "string"}},
          "additionalProperties": False}, {"b": "x"}),
    ]
    for schema, value in cases:
        try:
            _validate_mcp_value(value, schema)
        except ValueError:
            continue
        assert False, f"{schema}에 어긋나는 {value!r}를 통과시켰습니다"


def test_값의_범위를_말하는_제약은_모두_지킨다():
    """이 검증기는 **빠른 사전 검사**지 최종 판정이 아니다 - 서버와 컴파일러가
    같은 것을 다시 본다. 그래도 값 하나의 범위를 말하는 제약은 여기서 지킨다.
    왕복 한 번을 아끼고, 오류가 저쪽이 아니라 이 다리에서 나오기 때문이다.

    스키마의 **구조**를 고르는 제약(oneOf/anyOf 등)은 일부러 보지 않는다. 어설프게
    흉내내면 멀쩡한 호출을 거절하게 되는데(AI는 그 도구를 아예 못 쓰게 된다) 그쪽이
    한 번 더 왕복하는 것보다 훨씬 나쁘다. 실제로 repeat 스키마가 oneOf를 쓴다."""
    scalar_keywords = ("minLength", "maxLength", "minimum", "maximum",
                       "exclusiveMinimum", "exclusiveMaximum", "minItems",
                       "maxItems", "enum")
    blob = json.dumps(_all_tools(), ensure_ascii=False)
    used = [name for name in scalar_keywords if f'"{name}"' in blob]
    assert used, "스키마에 제약이 하나도 없습니다 - 시험이 헛돕니다"

    probes = {
        "minLength": ({"type": "string", "minLength": 2}, "x"),
        "maxLength": ({"type": "string", "maxLength": 2}, "xxx"),
        "minimum": ({"type": "number", "minimum": 1}, 0.5),
        "maximum": ({"type": "number", "maximum": 1}, 1.5),
        "exclusiveMinimum": ({"type": "number", "exclusiveMinimum": 0}, 0),
        "exclusiveMaximum": ({"type": "number", "exclusiveMaximum": 1}, 1),
        "minItems": ({"type": "array", "minItems": 2, "items": {"type": "string"}}, ["x"]),
        "maxItems": ({"type": "array", "maxItems": 1, "items": {"type": "string"}},
                     ["x", "y"]),
        "enum": ({"type": "string", "enum": ["a"]}, "b"),
    }
    ignored = []
    for name in used:
        schema, bad_value = probes[name]
        try:
            _validate_mcp_value(bad_value, schema)
        except ValueError:
            continue
        ignored.append(name)
    assert not ignored, (
        f"스키마가 사용하는데 검증기가 안 보는 제약: {ignored} — "
        "AI에게 광고만 하고 지키지는 않는 상태입니다.")
