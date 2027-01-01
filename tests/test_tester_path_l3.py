# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 L3: 같은 판단 자리에서 같은 답이 5번 이어지면 '굳히기'를 제안하는데, 판단 대상이 실행마다
바뀌는 판단(연습 메모)에도 뜰 수 있다. 굳히면 그 뒤로 판단 없이 같은 답 → 조용히 다른 결과.

지키는 것: 모든 제안 문구·굳히기 확인 창·도움말이 '대상이 실행마다 바뀌면 굳히지 말라'고 말한다.
제안을 띄우는 조건(5번 이상 모두 같음)은 바꾸지 않았다.
"""
import os

import pytest

from backend import judgment_history as jh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("kind, value, label", [
    ("boolean", True, "예"), ("boolean", False, "아니오"), ("choice", "일반", "일반"), ("text", "x", "x"),
])
def test_모든_제안_끝에_바뀌는_대상_주의가_붙는다(kind, value, label):
    output = {"type": kind}
    if kind == "choice":
        output["options"] = ["환불", "일반"]
    cond = {"cond_type": "agent", "name": "환불인가", "agent_output": output}
    answers = [{"at": float(i), "executor": "human", "kind": kind, "label": label, "value": value}
               for i in range(jh.MIN_FOR_SUGGESTION)]
    summary = jh.summarize(answers, cond)
    assert summary["suggestion"] and summary["suggestion"].endswith(jh.CHANGING_TARGET_NOTE)


def test_답이_섞이면_제안하지_않는다():
    cond = {"cond_type": "agent", "name": "환불인가", "agent_output": {"type": "boolean"}}
    answers = [{"at": float(i), "kind": "boolean", "label": "예" if i % 2 else "아니오", "value": bool(i % 2)}
               for i in range(jh.MIN_FOR_SUGGESTION)]
    assert jh.summarize(answers, cond)["suggestion"] is None


def test_확인_창과_도움말():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert "판단하는 대상(메모·주문 등)이 실행마다 변경된다면 우연히 같은 답이 이어진 것일 수 있습니다." in js
    assert "판단하는 대상이 실행마다 변경되면 고정하지 마세요." in html
