# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""MCP 다리가 **스키마에 광고한 제약을 스스로 지키는가**.

AI는 tools/list로 받은 스키마를 믿고 값을 만든다. 다리가 그 제약을 안 지키면 AI는
스키마대로 보냈다고 믿었다가 **서버에서 거절당하고**, 오류도 이 다리가 아니라 저쪽에서
온다 - 왕복 한 번이 더 들고 어디가 문제인지도 헷갈린다. 이 파일의 minLength/
exclusiveMinimum 주석이 이미 그 이유를 적어 두었다.

그런데 JSON Schema의 흔한 두 모양을 못 읽고 있었다:

    type: ["number", "string", "boolean"]   여러 종류 중 하나 (save_workflow의 value)
    oneOf: [...]                             여러 모양 중 하나 (save_workflow의 repeat)

둘 다 아래 갈래를 전부 빗나가 **검사를 하나도 안 받았다.** 스키마에는 제약이 적혀
있는데도 그랬다.
"""
import agent_cli
from agent_cli import _validate_mcp_value

_여러종류 = {"type": ["number", "string", "boolean"]}
_하나만 = {"oneOf": [{"type": "integer", "minimum": 1},
                  {"type": "object",
                   "properties": {"seconds": {"type": "number"}},
                   "required": ["seconds"]}]}


def _받나(값, 스키마):
    try:
        _validate_mcp_value(값, 스키마, "arg")
        return True, ""
    except ValueError as exc:
        return False, str(exc)


def test_여러_종류_중_하나는_그_중_하나여야_한다():
    for 값 in (3, 2.5, "가나다", True, False):
        받음, _ = _받나(값, _여러종류)
        assert 받음, "스키마가 허용하는 %r 을(를) 거절합니다" % (값,)
    for 값 in ({"a": 1}, [1, 2], None):
        받음, _말 = _받나(값, _여러종류)
        assert not 받음, "스키마에 없는 %r 을(를) 그냥 통과시킵니다" % (값,)


def test_여러_종류_거절_문구가_무엇을_허용하는지_말한다():
    """마지막 갈래의 오류를 그대로 내보내면, 사전을 보낸 AI가 "must be a boolean"을
    받고 엉뚱한 곳을 고친다."""
    _받음, 말 = _받나({"a": 1}, _여러종류)
    for 종류 in ("number", "string", "boolean"):
        assert 종류 in 말, "허용되는 종류를 안 알려줍니다: %s" % 말


def test_oneOf도_지킨다():
    받음, _ = _받나(3, _하나만)
    assert 받음
    받음, _ = _받나({"seconds": 2}, _하나만)
    assert 받음
    for 값 in (0, "다섯번", {}, [1]):
        받음, _말 = _받나(값, _하나만)
        assert not 받음, "oneOf에 안 맞는 %r 을(를) 통과시킵니다" % (값,)


def test_oneOf_거절_문구도_모양을_말한다():
    _받음, 말 = _받나("다섯번", _하나만)
    assert "integer" in 말 and "object" in 말, 말


def test_실제_도구_스키마에_검사_못_하는_칸이_없다():
    """**이 시험이 본체다.** 새 도구를 더하면서 검사기가 모르는 모양을 쓰면, 그 칸은
    조용히 아무 검사도 안 받는다 - 스키마에는 제약이 적혀 있는 채로.
    """
    아는것 = ("object", "string", "boolean", "integer", "number", "array")
    구멍 = []

    def 훑는다(schema, 길):
        if not isinstance(schema, dict):
            return
        t = schema.get("type")
        읽을수있나 = (
            t in 아는것
            or (isinstance(t, list) and all(x in 아는것 for x in t))
            or (t is None and isinstance(schema.get("oneOf"), list)))
        제약 = [k for k in schema
                if k not in ("description", "type", "properties", "items", "title")]
        if not 읽을수있나 and 제약:
            구멍.append("%s (type=%r, 광고한 제약=%s)" % (길, t, sorted(제약)))
        for 이름, 하위 in (schema.get("properties") or {}).items():
            훑는다(하위, "%s.%s" % (길, 이름))
        if isinstance(schema.get("items"), dict):
            훑는다(schema["items"], 길 + "[]")
        if isinstance(schema.get("additionalProperties"), dict):
            훑는다(schema["additionalProperties"], 길 + ".*")
        for 하나 in (schema.get("oneOf") or []):
            훑는다(하나, 길 + "|")

    for 도구 in agent_cli.TOOLS:
        훑는다(도구.get("inputSchema") or {}, 도구["name"])

    assert not 구멍, (
        "스키마가 제약을 광고하는데 다리가 검사할 수 없는 칸입니다:\n  "
        + "\n  ".join(구멍)
        + "\n(AI는 이 스키마를 믿고 값을 만듭니다 - 다리가 안 보면 서버까지 가서야 거절됩니다)")


def test_평범한_종류는_예전처럼():
    """새 길을 내느라 원래 검사가 느슨해지면 개악이다."""
    assert _받나("가", {"type": "string"})[0]
    assert not _받나(3, {"type": "string"})[0]
    assert not _받나("", {"type": "string", "minLength": 1})[0]
    assert not _받나(0, {"type": "number", "exclusiveMinimum": 0})[0]
    assert not _받나(True, {"type": "integer"})[0]
    assert not _받나("없는값", {"type": "string", "enum": ["a", "b"]})[0]
