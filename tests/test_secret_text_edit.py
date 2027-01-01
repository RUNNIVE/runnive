# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✂️ 텍스트 가공도 비밀값(${비밀:…}·비밀 입력)을 변수에 담지 않는다(2026-11-28 디버깅 r26).

도움말: "변수에는 담을 수 없습니다 - 변수는 매크로 파일에 저장되고 화면에도 보이는 값이라 …". 변수에 값 저장·변수 조작은 그 액션에서
멈췄는데, 텍스트 가공은 펼친 비밀을 손질해 담았다(실측: 잘라내기 → 'Pa55wo', 대문자 → 'PA55WORD!XYZ'가 변수에, 통째 같은
값만 ●●●●, 상태줄엔 원래 값). 진짜 입력·자격증명 저장소는 쓰지 않는다.
"""
import pytest

from macro_core import MacroEngine, MacroTriggerException

SECRET = "Pa55word!xyz"


def _engine():
    engine = MacroEngine()
    engine.said = []
    engine.update_status = engine.said.append
    engine.secret_resolver = lambda ph: SECRET if ph == "${비밀:회사비번}" else ph
    engine.is_running = True
    return engine


@pytest.mark.parametrize("op,extra", [
    ("substring", {"start": 0, "length": 6}),
    ("split", {"separator": "!", "index": 0}),
    ("extract", {"pattern": "[0-9]+"}),
    ("upper", {}),
    ("trim", {}),
])
def test_비밀이_든_재료는_손질하지_않고_그_액션에서_멈춘다(op, extra):
    engine = _engine()
    action = {"type": "text_edit", "name": "손질", "var_name": "결과", "op": op,
              "source_text": "${비밀:회사비번}", **extra}
    with pytest.raises(MacroTriggerException):
        engine._text_edit(action)
    assert "결과" not in engine.variables, engine.variables
    assert not any(SECRET in m or SECRET.upper() in m or "Pa55wo" in m for m in engine.said), engine.said
    assert any("변수에 저장할 수 없습니다" in m for m in engine.said)


def test_바꿀_글자에_넣어도_막는다():
    engine = _engine()
    action = {"type": "text_edit", "name": "손질", "var_name": "결과", "op": "replace",
              "source_text": "비번: X", "find": "X", "replace_with": "${비밀:회사비번}"}
    with pytest.raises(MacroTriggerException):
        engine._text_edit(action)
    assert "결과" not in engine.variables


def test_비밀_입력도_막는다():
    engine = _engine()
    engine._run_secret_inputs = {"카드번호": "1234-5678"}
    action = {"type": "text_edit", "name": "손질", "var_name": "결과", "op": "trim", "source_text": "${카드번호}"}
    with pytest.raises(MacroTriggerException):
        engine._text_edit(action)
    assert "결과" not in engine.variables


def test_평범한_변수는_그대로_손질한다():
    engine = _engine()
    engine.variables["원문"] = "  합계 12,340원 "
    engine._text_edit({"type": "text_edit", "name": "손질", "var_name": "금액", "op": "number",
                       "source_text": "${원문}"})
    assert engine.variables["금액"] == 12340
