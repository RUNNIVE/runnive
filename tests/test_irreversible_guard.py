# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 길을 정한 뒤 되돌릴 수 없는 액션 앞에서 멈춘다(2026-12-12, 사용자와 정한 규칙).

지키는 것:
  - 평소 실행(AI가 끼어들지 않음)은 묻지 않는다
  - 이번 실행에서 AI가 판단·실패 처리에 답했으면, 보내기·삭제·결제·명령 실행 같은 액션 앞에서 사람에게 묻는다
  - 사람이 없으면 하지 않고 멈추고 실패 기록에 까닭을 남긴다. 휴대폰으로는 '진행'을 고를 수 없다
  - '이번 실행은 모두 진행'이면 그 실행에서 다시 묻지 않는다. 새 실행·시험 실행은 처음부터
  - 되돌릴 수 없는 액션이 실패하면 실패 처리는 AI에게 묻지 않는다
  - 짐작은 사용자가 편집 창에서 예/아니오로 덮는다
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

import irreversible
import judgment
from macro_core import MacroEngine, MacroTriggerException

SEND = {"type": "browser", "op": "click", "name": "메일 보내기", "target_value": "보내기"}
PLAIN = {"type": "browser", "op": "click", "name": "목록 열기", "target_value": "받은편지함"}


# ---------------------------------------------------------------- 짐작
@pytest.mark.parametrize("action, hit", [
    ({"type": "single", "name": "메일 보내기"}, True),
    ({"type": "browser", "name": "웹", "target_value": "결제하기"}, True),
    ({"type": "find_click", "name": "찾기", "texts": ["Submit"]}, True),
    ({"type": "ui_element", "name": "요소", "element_name": "Delete"}, True),
    ({"type": "run_command", "name": "백업"}, True),
    ({"type": "file_op", "op": "delete", "permanent": True, "name": "정리"}, True),
    ({"type": "file_op", "op": "delete", "name": "정리"}, False),       # 휴지통으로 가면 되돌릴 수 있다
    ({"type": "single", "name": "목록 열기"}, False),
    ({"type": "browser", "name": "주문 목록 보기", "target_value": "Order history"}, False),
])
def test_이름과_종류로_짐작한다(action, hit):
    assert bool(irreversible.guess(action)) is hit


def test_사용자_설정이_짐작보다_먼저다():
    action = {"type": "single", "name": "메일 보내기"}
    irreversible.apply_setting(action, "no")
    assert action["irreversible"] is False and irreversible.reason(action) is None
    irreversible.apply_setting(action, "yes")
    assert irreversible.reason({"type": "single", "name": "열기", "irreversible": True}) == "직접 표시함"
    irreversible.apply_setting(action, "auto")
    assert "irreversible" not in action and irreversible.reason(action)
    with pytest.raises(ValueError):
        irreversible.apply_setting(action, "maybe")


def test_화면_짐작은_엔진과_같은_낱말을_쓴다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    body = js[js.index("_irreversibleGuess(action, name) {"):]
    body = body[:body.index("\n    }\n") if "\n    }\n" in body else body.index("\r\n    }\r\n")]
    ko = re.search(r"const WORDS_KO = \[(.*?)\];", body, re.S).group(1)
    assert tuple(re.findall(r"'([^']+)'", ko)) == irreversible.WORDS_KO
    en = re.search(r"const WORDS_EN = /(.*?)/i;", body).group(1)
    assert en == irreversible.WORDS_EN.pattern


# ---------------------------------------------------------------- 관문
def _engine(*, human=True, answer=None):
    eng = MacroEngine()
    said = []
    eng.update_status = said.append
    eng.is_running = True
    eng.dry_run = False
    eng.human_judgment_callback = (lambda payload: None) if human else None
    asked = []

    def fake(cond, timeout=0.0, *, internal_output=None):
        asked.append((cond, internal_output))
        if answer is None:
            return judgment.result("unavailable", problem="없음")
        return judgment.result("decided", value=answer, executor="human")

    eng._request_judgment = fake
    return eng, asked, said


def test_AI가_끼어들지_않은_실행은_묻지_않는다():
    eng, asked, _ = _engine(answer="진행")
    eng._guard_irreversible(SEND)
    assert asked == [] and eng.is_running


def test_AI가_길을_정한_뒤_보내기_앞에서_사람에게_묻는다():
    eng, asked, _ = _engine(answer="진행")
    eng._ai_steered = {"what": "스팸인가?", "by": "연결된 AI"}
    eng._guard_irreversible(PLAIN)
    assert asked == [], "되돌릴 수 있는 액션은 묻지 않는다"
    eng._guard_irreversible(SEND)
    cond, output = asked[0]
    assert cond["agent_executors"] == ["human"]
    assert set(cond["remote_exclude"]) == {"진행", "이번 실행은 모두 진행"}, "휴대폰으로는 멈추기만"
    assert output["options"] == ["진행", "이번 실행은 모두 진행", "멈추기"]
    assert "스팸인가?" in cond["agent_prompt"] and eng.is_running


def test_이번_실행은_모두_진행이면_다시_묻지_않는다():
    eng, asked, _ = _engine(answer="이번 실행은 모두 진행")
    eng._ai_steered = {"what": "판단", "by": "연결된 AI"}
    eng._guard_irreversible(SEND)
    eng._guard_irreversible(SEND)
    assert len(asked) == 1


@pytest.mark.parametrize("human, answer", [(True, "멈추기"), (True, None), (False, None)])
def test_멈추기를_고르거나_물을_사람이_없으면_하지_않고_멈춘다(human, answer):
    eng, asked, said = _engine(human=human, answer=answer)
    eng._ai_steered = {"what": "판단", "by": "Claude Code"}
    with pytest.raises(MacroTriggerException):
        eng._guard_irreversible(SEND)
    assert eng.is_running is False
    assert eng.last_failure and eng.last_failure.get("kind") == "irreversible_hold"
    if not human:
        assert asked == [], "사람이 없으면 묻지 않고 바로 멈춘다"


def test_리허설은_묻지_않는다():
    eng, asked, _ = _engine(answer="멈추기")
    eng._ai_steered = {"what": "판단", "by": "연결된 AI"}
    eng.dry_run = True
    eng._guard_irreversible(SEND)
    assert asked == []


def test_액션_실행은_관문을_지난다(monkeypatch):
    eng, _, _ = _engine(human=False)
    eng._ai_steered = {"what": "판단", "by": "연결된 AI"}
    with pytest.raises(MacroTriggerException):
        eng._execute_single_action(dict(SEND))


# ---------------------------------------------------------------- AI가 길을 정했다는 표시
def _judging_engine(executor):
    eng = MacroEngine()
    eng.update_status = None
    eng.is_running = True
    eng.dry_run = False
    eng.agent_checkpoint_callback = lambda payload: None
    eng.connected_agent_available = lambda: True
    eng.human_judgment_callback = lambda payload: None
    eng._ask_judgment_executor = lambda payload, ex, *a: (
        "answered", {"status": "decided", "value": "건너뛰기", "executor": executor})
    return eng


@pytest.mark.parametrize("executor, steered", [("connected_agent", True), ("human", False)])
def test_AI가_답하면_길을_정했다고_적는다(executor, steered):
    eng = _judging_engine(executor)
    res = eng._request_judgment({"name": "실패 처리: 보내기", "agent_executors": [executor]}, 0.0,
                                internal_output={"type": "choice", "options": ["다시 시도", "건너뛰기", "멈추기"]})
    assert res["status"] == "decided"
    assert bool(eng._ai_steered) is steered


def test_굳힌_답은_AI가_정한_것이_아니다():
    eng = _judging_engine("connected_agent")
    eng._request_judgment({"name": "굳힘", "agent_fixed": {"value": True}})
    assert eng._ai_steered is None


def test_되돌릴_수_없는_액션의_실패는_AI에게_묻지_않는다(monkeypatch):
    eng = MacroEngine()
    eng.update_status = None
    eng.is_running = True
    eng.dry_run = False
    eng._on_error_attempt = 0
    eng.human_judgment_callback = lambda payload: None
    asked = []
    monkeypatch.setattr(eng, "_request_judgment", lambda cond, wait, internal_output=None:
                        asked.append(cond) or {"status": "decided", "value": "멈추기"})
    eng._on_error_choice(dict(SEND, on_error="ask"), "실패")
    eng._on_error_choice(dict(PLAIN, on_error="ask"), "실패")
    assert asked[0]["agent_executors"] == ["human"]
    assert asked[1]["agent_executors"] == ["connected_agent", "human"]


def test_실행을_새로_시작하면_표시를_지운다():
    src = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
    start = src.index("# 🧮 이번 실행에서 AI에게 물은 횟수")
    assert "self._ai_steered = None" in src[start:start + 400], "실행마다 새로"
    test_run = src[src.index("# 여기만 일부러 _run_action_with_retry가 아니다.") - 300:]
    assert "self._ai_steered = None" in test_run[:400], "시험 실행은 지난 실행의 표시를 끌고 오지 않는다"
