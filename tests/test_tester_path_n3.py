# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 N3(2차 검토): 판단 단계에 Claude·Codex(창 없이)를 골랐는데 꺼져 있거나 로그인이 안 됐으면
말없이 다음(보통 사람)에게 갔다. 테스터는 AI에게 맡긴 줄 알았다.

지키는 것:
  - 건너뛸 때 상태 줄에 이유와 켜는 곳을 알리고, 실행 끝의 '확인할 것'(warn)에 남긴다. 같은 판단 자리는 실행마다 한 번.
  - 쓸 수 있으면 아무것도 남기지 않는다. 연결된 AI(기본값)가 없어 사람에게 가는 것은 원래 동작이라 알리지 않는다.
  - 상태 줄의 '🤖 AI 판단 완료:' 모양은 그대로다(값 가리기가 그 모양을 본다).
  - 하나도 쓸 수 없을 때의 멈춤 문구에 켜는 곳이 들어간다.
"""
import os

from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _engine(ready=False):
    e = MacroEngine()
    said = []
    e.update_status = said.append
    e.is_running = True
    e.run_issues = e._new_run_issues()
    e.cli_judgment_callbacks = {"claude_cli": lambda p: None}
    e.cli_judgment_available = lambda name: ready

    def person(p):
        if p:
            e.receive_agent_decision(p["checkpoint_id"], True, "", executor="human")
    e.human_judgment_callback = person
    return e, said


COND = {"name": "환불인가", "cond_type": "agent", "agent_prompt": "환불 요청인가요?",
        "agent_executors": ["claude_cli", "human"]}


def test_쓸_수_없는_AI를_건너뛰면_알리고_남긴다():
    e, said = _engine(ready=False)
    res = e._request_judgment(dict(COND))
    assert res["executor"] == "human" and res["value"] is True
    assert any("Claude Code(창 없이)을(를) 지금 사용할 수 없어 건너뜁니다" in s and "창 없이 질문" in s for s in said)
    assert e.run_issues["warnings"] == 1
    assert e.run_issues["items"][0]["kind"] == "judge_executor_unavailable"
    assert any(s.startswith("🤖 AI 판단 완료: ") for s in said), "값 가리기가 보는 모양은 그대로"


def test_같은_판단은_한_번만_남긴다():
    e, _ = _engine(ready=False)
    for _ in range(3):
        e._request_judgment(dict(COND))
    assert e.run_issues["warnings"] == 1


def test_쓸_수_있으면_남기지_않는다():
    e, said = _engine(ready=True)

    def ai(p):
        if p:
            e.receive_agent_decision(p["checkpoint_id"], False, "", executor="claude_cli")
    e.cli_judgment_callbacks = {"claude_cli": ai}
    res = e._request_judgment(dict(COND))
    assert res["executor"] == "claude_cli" and e.run_issues["warnings"] == 0
    assert not any("건너뜁니다" in s for s in said)


def test_연결된_AI가_없어_사람에게_가는_기본은_알리지_않는다():
    e, said = _engine()
    e._request_judgment(dict(COND, agent_executors=["connected_agent", "human"]))
    assert e.run_issues["warnings"] == 0


def test_하나도_없으면_켜는_곳을_알려_준다():
    e, _ = _engine(ready=False)
    res = e._request_judgment(dict(COND, agent_executors=["claude_cli"]))
    assert res["status"] == "unavailable" and "창 없이 질문에서 켜고" in res["problem"]


def test_실행마다_새로_센다():
    source = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
    assert "self._judge_skip_noted = set()" in source


def test_도움말():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert "건너뛰고 다음 순서의 AI나 사용자에게 질문합니다" in html
