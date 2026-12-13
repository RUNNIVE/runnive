# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 M1: 목록 변수가 없거나 비면 반복 사이클을 상태줄 한 줄만 남기고 건너뛰어,
실행 끝의 '확인할 것'에 나오지 않고 일지는 '끝까지 돎'이었다(파일 읽기 경로가 틀리면 0건 처리).

지키는 것: 세 경우(목록 변수 이름 없음 · 변수 없음 · 빈 목록) 모두 '확인할 것'(warn)에 한 줄씩 남는다.
목록이 있으면 예전처럼 아무것도 남기지 않는다.
"""
import os

import pytest

from tests.test_for_each import _engine_with_cycle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(engine):
    engine.run_issues = engine._new_run_issues()
    engine._execute_cycle_logic_body(0)
    return engine.run_issues


@pytest.mark.parametrize("list_value, fields, word", [
    (None, {}, "변수가 없어"),
    ("", {}, "비어 있어"),
    ("\n\n", {}, "비어 있어"),
    ("사과", {"for_each_var": ""}, "지정되지 않았습니다"),
])
def test_반복을_건너뛰면_확인할_것에_남긴다(list_value, fields, word):
    engine, ran = _engine_with_cycle(list_value, **fields)
    issues = _run(engine)
    assert ran == []
    assert issues["warnings"] == 1
    (item,) = issues["items"]
    assert item["kind"] == "for_each_skipped" and word in item["why"] and "각항목처리" in item["why"]


def test_목록이_있으면_남기지_않는다():
    engine, ran = _engine_with_cycle("사과\n바나나")
    issues = _run(engine)
    assert len(ran) == 2 and issues["warnings"] == 0 and issues["items"] == []


def test_도움말():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert "목록 변수가 없거나 비어 있으면 이 사이클을 건너뛰고" in html
