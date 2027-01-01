# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실패 보고서의 "무엇을 하려던 것인가"가 **사람 말인가**.

실패 기록은 액션을 안 받으면 지금 스텝을 쓴다(_record_failure). 사이클 스텝에는 액션
말고도 조건 감시(trigger)·변수 조작 같은 것이 섞이는데, 그 표에 없어서 "trigger"라는
영어 내부 이름이 그대로 보고서에 실렸다 - 사용자가 읽는 자리이자 AI 수리가 읽는 자리다.

모르는 종류도 영어만 내보내지 않는다. 이름은 단서로 남기되 한국어로 감싼다.
"""
import re

import macro_core
from macro_core import MacroEngine


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    return engine


def _이름(step):
    return _engine()._describe_action_intent(step)


def test_스텝에_섞이는_것들도_사람_말로_부른다():
    for 종류 in ("trigger", "variable_edit", "trigger_end",
                "record_group_start", "record_group_end"):
        이름 = _이름({"type": 종류})
        assert 이름 and 이름 != 종류, f"'{종류}'가 영어 그대로입니다: {이름}"
        assert not re.search(r"[A-Za-z_]{4,}", 이름), f"'{종류}' → {이름}"


def test_엔진이_실행할_줄_아는_액션도_모두_사람_말이다():
    """액션 종류가 늘면 여기도 늘어야 한다 - 실행 분기에서 읽어 맞댄다."""
    import inspect
    src = inspect.getsource(MacroEngine._execute_single_action)
    종류 = set(re.findall(r'atype\s*==\s*"([a-z_]+)"', src))
    for m in re.findall(r'atype\s+in\s*\(([^)]*)\)', src):
        종류.update(re.findall(r'"([a-z_]+)"', m))
    assert len(종류) >= 15, f"액션 종류를 거의 못 읽었습니다: {len(종류)}"
    for 하나 in 종류:
        이름 = _이름({"type": 하나})
        assert 이름 and 이름 != 하나, f"'{하나}'가 영어 그대로입니다: {이름}"


def test_모르는_종류도_영어만_내보내지_않는다():
    이름 = _이름({"type": "아직없는종류"})
    assert "알 수 없는" in 이름, 이름
    assert "아직없는종류" in 이름, "단서가 되는 이름까지 삭제하면 수정할 수가 없습니다"


def test_종류가_없으면_그냥_액션이라_부른다():
    assert _이름({"name": "이름만 있는 스텝"}) == "액션"


def test_실패_기록에_영어_내부_이름이_안_실린다():
    """지금 스텝이 조건 감시일 때 실패가 나는 경우."""
    engine = _engine()
    engine._current_step = {"type": "trigger", "cond_index": 0}
    실패 = engine._record_failure("user_failsafe", "긴급 정지했습니다.",
                                outcome="매크로 정지")
    assert 실패["what"] == "조건 감시", 실패["what"]
