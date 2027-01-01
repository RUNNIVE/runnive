# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 M2: 🔪 나누기의 '몇 번째 조각'만 0부터 세서, 두 번째 조각을 꺼내려고 2를 적으면 범위 밖이 됐다.

지키는 것: 칸 이름에 '(첫 조각 = 0)'이 있고, 화면 미리 보기(tests/test_tester_path_m2_frontend.js)가 고르는 조각이
엔진이 실제로 고르는 조각과 같다 - 같은 예시 표(fixtures/split_preview_cases.json)를 양쪽이 쓴다.
"""
import json
import os

import pytest

from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = json.load(open(os.path.join(ROOT, "tests", "fixtures", "split_preview_cases.json"), encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[f"{c['sample']}|{c['separator']}|{c['index']}" for c in CASES])
def test_엔진이_예시_표대로_조각을_고른다(case):
    value, found = MacroEngine()._apply_text_op(
        "split", case["sample"], {"separator": case["separator"], "index": case["index"]})
    if case["picked"] is None:
        assert found is False
    else:
        assert found is True and value == case["picked"]


def test_칸_이름과_도움말():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert "몇 번째 조각 (첫 조각 = 0):" in html and 'id="te-split-sample"' in html
    assert "분리한 값의 번호는 0부터" in html
