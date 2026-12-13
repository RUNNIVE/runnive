# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""로컬 규칙의 '아니오'와 판단 불가를 혼동하지 않는다."""

from backend.hybrid_decision import DecisionRouter, DecisionError


def test_로컬_규칙이_맞으면_에이전트_호출_없이_결정한다():
    router = DecisionRouter()
    result = router.choose(
        choices=["완료", "대기"],
        observation={"observation_id": "obs-1", "data": {"text": "생성 완료", "elements": []}},
        rules=[{"field": "text", "contains": "생성 완료", "choice": "완료"}],
        providers=["rule", "connected_agent"],
    )
    assert result["status"] == "decided"
    assert result["choice"] == "완료"
    assert result["provider"] == "rule"
    assert result["evidence_ids"] == ["obs-1"]


def test_명시적_부정은_판단_불가가_아니다():
    router = DecisionRouter()
    result = router.choose(
        choices=["예", "아니오"],
        observation={"observation_id": "obs-1", "data": {"text": "실패", "elements": []}},
        rules=[{"field": "text", "contains": "실패", "choice": "아니오"}],
        providers=["rule", "connected_agent"],
    )
    assert result["status"] == "decided"
    assert result["choice"] == "아니오"


def test_규칙으로_판단_못하면_연결된_에이전트에게_넘긴다():
    router = DecisionRouter()
    result = router.choose(
        choices=["완료", "대기"],
        observation={"observation_id": "obs-1", "data": {"text": "처리 중", "elements": []}},
        rules=[{"field": "text", "contains": "생성 완료", "choice": "완료"}],
        providers=["rule", "connected_agent"],
    )
    assert result["status"] == "attention_required"
    assert result["provider"] == "connected_agent"
    assert result["choice"] is None


def test_명시적_규칙_선택은_다른_제공자로_몰래_넘기지_않는다():
    router = DecisionRouter()
    result = router.choose(
        choices=["완료", "대기"],
        observation={"observation_id": "obs-1", "data": {"text": "처리 중", "elements": []}},
        rules=[], providers=["rule"],
    )
    assert result["status"] == "unknown"
    assert result["provider"] == "rule"


def test_규칙이_없는_선택지를_가리키면_명확히_거부한다():
    try:
        DecisionRouter().choose(
            choices=["예", "아니오"],
            observation={"observation_id": "obs-1", "data": {"text": "완료", "elements": []}},
            rules=[{"field": "text", "contains": "완료", "choice": "다시"}],
            providers=["rule"],
        )
    except DecisionError as exc:
        assert exc.code == "invalid_choice"
    else:
        raise AssertionError("존재하지 않는 선택지가 통과했습니다")
