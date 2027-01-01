# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""연산자와 수식이 **함께 있을 때** 어느 쪽이 도는지 알려주는가.

변수 조작의 계산은 `연산자 == "expr" 이거나 수식 칸이 비어 있지 않으면` 수식을 쓴다.
즉 **수식 칸에 글자가 남아 있기만 하면 고른 연산자는 무시된다.** "+1"을 시켰는데 예전
수식이 도는 셈이라, 값이 조용히 엉뚱해진다.

화면과 .ams는 둘을 동시에 못 만든다 - 모드를 바꾸면 수식 칸을 지우고, 파서는
var_expr= 아니면 var_op=/var_val= 둘 중 하나만 받는다. 그런데 **API는 둘 다 받는다.**
AI 에이전트가 앞선 수식을 안 지우고 연산자만 바꾸면 그대로 들어온다.

어느 쪽이 맞는지는 알 수 없으므로 동작은 예전 그대로 두고(수식이 이긴다), 대신
모순을 알린다. 조용히 틀린 값이 되는 것이 가장 나쁘다.
"""
from macro_core import MacroEngine


def _돌린다(cfg, 시작=10.0):
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e.variables = {"점수": 시작}
    e._apply_var_edit(dict(cfg, var_edit_name="점수"))
    return e.variables["점수"], [m for m in 말 if "함께 있어" in m]


def test_둘_다_있으면_알려준다():
    값, 안내 = _돌린다({"var_edit_operator": "+", "var_edit_value": 1,
                    "var_edit_expression": "현재값 * 2"})
    assert 안내, "'+1'을 시켰는데 수식이 실행됐고 아무 말도 안 했습니다 (결과 %s)" % 값
    assert "수식 입력란을 비우세요" in 안내[0], "무엇을 해야 하는지 안 알려줍니다: %s" % 안내[0]


def test_동작은_예전_그대로_수식이_이긴다():
    """옛 저장 파일 중에 이 모양에 기대는 것이 있을 수 있어 동작은 안 바꾼다."""
    값, _ = _돌린다({"var_edit_operator": "+", "var_edit_value": 1,
                  "var_edit_expression": "현재값 * 2"})
    assert 값 == 20.0, 값


def test_수식_칸이_비면_연산자가_제대로_돈다():
    값, 안내 = _돌린다({"var_edit_operator": "+", "var_edit_value": 1,
                    "var_edit_expression": ""})
    assert 값 == 11.0, 값
    assert not 안내, 안내


def test_수식_모드에서는_헛경고가_없다():
    값, 안내 = _돌린다({"var_edit_operator": "expr", "var_edit_expression": "현재값 * 2"})
    assert 값 == 20.0
    assert not 안내, "수식 모드인데 경고가 붙습니다: %s" % 안내


def test_기본값_등호는_헛경고를_안_낸다():
    """"="는 기본값이라 옛 저장 파일에 그냥 붙어 있는 경우가 많다 - 여기서 알리면 도배가 된다."""
    값, 안내 = _돌린다({"var_edit_operator": "=", "var_edit_value": 99,
                    "var_edit_expression": "현재값 * 2"})
    assert not 안내, 안내


def test_같은_변수는_한_번만_알린다():
    """변수 조작은 반복 안에서 돌기 쉽다 - 매번 알리면 실행 로그가 덮인다."""
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e.variables = {"점수": 1.0}
    for _ in range(6):
        e._apply_var_edit({"var_edit_name": "점수", "var_edit_operator": "*",
                           "var_edit_value": 2, "var_edit_expression": "현재값 + 1"})
    assert len([m for m in 말 if "함께 있어" in m]) == 1, 말
