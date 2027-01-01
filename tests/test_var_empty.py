# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""변수 조건 '비어 있음 / 비어 있지 않음'(2026-11-09 처음 쓰는 사람 시험 r3a#16 - '파일이 없으면'을 견줄 값을 비운 '같다'로
만들어야 했고 목록에는 '최근파일 ='처럼 끝이 비어 보였다).

지키는 것:
  - 견줄 값 없이 묻는다. 띄어쓰기만 있어도 빈 것, 0은 비어 있지 않다, 없는 변수는 예전처럼 거짓 + 알림(오타를 '비어 있음'으로 삼키지 않는다)
  - 서버·.ams 읽기/쓰기가 받는다(왕복), 리허설·목록 설명이 사람 말로
  - 블록 모드는 드롭다운에 없는 비교(!=, 포함, 비어 있음)를 그리지 않고 잠근다 - 예전엔 '같다'로 바뀌어 저장될 수 있었다
"""
import os

import script_format
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
BLOCKS = open(os.path.join(ROOT, "frontend", "blocks.js"), encoding="utf-8").read()


def _eval(op, variables):
    e = MacroEngine()
    warned = []
    e._warn_step = lambda msg, *a, **k: warned.append(msg)
    e.variables = variables
    cond = {"cond_type": "variable", "name": "비었나", "var_name": "최근파일", "var_operator": op, "var_value": ""}
    return e._evaluate_single_condition(cond, None, ""), warned


def test_비어_있음():
    for value, empty in (("", True), ("   ", True), ("C:\\보고서\\a.txt", False), (0, False), ("0", False)):
        assert _eval("empty", {"최근파일": value})[0] is empty, value
        assert _eval("not_empty", {"최근파일": value})[0] is (not empty), value


def test_없는_변수는_예전처럼_거짓과_알림():
    got, warned = _eval("empty", {})
    assert got is False and warned and "없는 변수" in warned[0]


def test_서버와_스크립트가_받는다():
    import backend.server as server
    assert "empty" in server.CONDITION_VAR_OPERATORS and "not_empty" in server.CONDITION_VAR_OPERATORS
    state = {"actions": {}, "action_order": [], "cycles": [{"name": "c", "actions": []}],
             "conditions": [{"name": "비었나", "cond_type": "variable", "var_name": "최근파일", "var_operator": "empty", "var_value": ""},
                            {"name": "있나", "cond_type": "variable", "var_name": "최근파일", "var_operator": "not_empty", "var_value": ""}],
             "global_sequence": [{"type": "cycle", "cycle_index": 0}], "variables": {}, "variable_initial": {}}
    text = script_format.generate_script(state)
    back = script_format.parse_script(text)["conditions"]
    assert [c["var_operator"] for c in back] == ["empty", "not_empty"]


def test_사람_말로_보인다():
    e = MacroEngine()
    assert e._describe_condition_for_dry_run(
        {"cond_type": "variable", "var_name": "최근파일", "var_operator": "empty"}).startswith("🔢 변수 조건: 최근파일이(가) 비어 있음")
    assert '<option value="empty">비어 있음</option>' in HTML and '<option value="not_empty">비어 있지 않음</option>' in HTML
    assert "cond.var_operator === 'empty' ? `${cond.var_name || '?'}이(가) 비어 있음`" in JS
    assert "if (value) value.hidden = op === 'empty' || op === 'not_empty';" in JS
    assert "비어 있음 / 비어 있지 않음</b>은 비교할 값 없이" in HTML


def test_블록_모드는_못_그리는_비교를_잠근다():
    assert "const BLOCK_VAR_OPS = ['==', '>=', '<=', '>', '<'];" in BLOCKS
    assert "if (cond.cond_type === 'variable' && !BLOCK_VAR_OPS.includes(cond.var_operator || '==')) return false;" in BLOCKS
    dropdown = BLOCKS[BLOCKS.index("'VAR_OP')") - 200:BLOCKS.index("'VAR_OP')")]
    for op in ("'=='", "'>='", "'<='", "'>'", "'<'"):
        assert op in dropdown                     # 잠금 목록과 드롭다운이 어긋나지 않게


def test_스크립트_키_조합을_한_글자열로_적어도_나눠_읽는다():
    base = 'version 2\n\ncycle "c":\n    {}\n\nsequence:\n    run cycle "c"\n'
    def key_of(line):
        act = list(script_format.parse_script(base.format(line))["actions"].values())[0]
        return act["key"], act["modifiers"]
    assert key_of('key "저장" "ctrl+s"') == ("s", ["ctrl"])
    assert key_of('key "a" "Ctrl+Shift+A"') == ("A", ["ctrl", "shift"])
    assert key_of('key "저장" s ctrl') == ("s", ["ctrl"])
    assert key_of('key "더하기" "+"') == ("+", [])
    assert key_of('key "확대" "ctrl++"')[0] == "ctrl++"           # 모르는 모양은 손대지 않는다
