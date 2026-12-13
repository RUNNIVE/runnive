# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""변수 조건이 **화면에서 만들 수 있는 모양 그대로** 저장되고 다시 열리는가.

화면의 변수 조건 고르개는 같다·다르다·포함한다·크기 비교를 내주고 엔진도 전부 지원하는데,
.ams 파서만 `==`, `>=`, `<=`, `>`, `<`를 알았다. 그래서 `!=`나 `포함한다` 조건이 하나라도
든 매크로는 내보낸 뒤 **파일이 통째로 안 열렸다** — 조건 하나가 빠지는 것이 아니라
그 매크로 전부를 못 쓰게 되는 종류의 일이다.

견줄 값도 같은 문제였다. 글자를 따옴표 없이 적어서, 띄어쓰기가 든 값은 낱말이 쪼개지고
"007"은 숫자 7로 읽혔다.
"""
import macro_core
import script_format


def _state(op, value):
    return {
        "schema_version": 0,
        "variables": {"상태": ""}, "variable_initial": {"상태": ""},
        "actions": {}, "action_order": [], "cycles": [],
        "conditions": [{"cond_type": "variable", "name": "조건A", "var_name": "상태",
                        "var_operator": op, "var_value": value}],
        "global_sequence": [], "global_cycles": [],
    }


def _roundtrip(op, value):
    text = script_format.generate_script(_state(op, value), assets_dir=None)
    back = script_format.parse_script(text, assets_dir=None)
    cond = (back.get("conditions") or [{}])[0]
    return cond.get("var_operator"), cond.get("var_value")


# 화면의 고르개가 내주는 것 전부. 하나라도 빠지면 그 조건을 쓴 파일이 안 열린다.
연산자들 = ["==", "!=", ">=", "<=", ">", "<", "contains"]


def test_화면이_내주는_연산자가_모두_왕복한다():
    for op in 연산자들:
        got_op, _ = _roundtrip(op, 5)
        assert got_op == op, f"{op} → {got_op}"


def test_글자_견줄_값이_왕복한다():
    for value in ("확인", "주문 완료", "007", "", "따옴표\"섞인 값"):
        _, got = _roundtrip("==", value)
        assert got == value, f"{value!r} → {got!r}"


def test_숫자_견줄_값은_숫자로_남는다():
    for value in (5, -3, 1.5, 0):
        _, got = _roundtrip(">=", value)
        assert isinstance(got, (int, float)) and float(got) == float(value), (
            f"{value!r} → {got!r}")


def test_따옴표_없이_적힌_옛_파일도_열린다():
    """예전 버전이 내보낸 파일에는 글자가 따옴표 없이 적혀 있다. 거절하면 그 파일이
    통째로 안 열린다 - 글자로 받아 두는 편이 낫다."""
    src = 'condition "조건A" variable 상태 == 확인\n'
    data = script_format.parse_script(src, assets_dir=None)
    cond = data["conditions"][0]
    assert cond["var_value"] == "확인"
    assert cond["var_operator"] == "=="


# ── 엔진 쪽: 견주기가 사람이 기대하는 답을 내는가 ────────────────────────
def _판정(현재, 연산, 견줄값):
    engine = macro_core.MacroEngine()
    engine.variables = {"V": 현재}
    engine.update_status = lambda *_a, **_k: None
    engine._log_and_notify = lambda *a, **k: None
    return engine._evaluate_single_condition(
        {"cond_type": "variable", "name": "조건", "var_name": "V",
         "var_operator": 연산, "var_value": 견줄값}, None, "")


def test_포함_비교는_양쪽이_숫자여도_통한다():
    """주문번호 1234에 '23'이 들어 있는지 묻는 평범한 조건이다. 예전에는 양쪽이 다
    숫자면 숫자 갈래로 내려가 포함 갈래가 없었고, **아무 말도 없이 거짓**이었다."""
    assert _판정(1234.0, "contains", 23) is True
    assert _판정(1234.0, "contains", "23") is True
    assert _판정("1234", "contains", 23) is True
    assert _판정(1234.0, "contains", 99) is False


def test_포함_비교는_소수점_없는_모양으로_견준다():
    """str(1234.0)은 "1234.0"이라 "23"을 못 찾는다. 사용자가 적은 모양으로 견줘야 한다."""
    assert _판정(3.0, "contains", 3) is True
    assert _판정(1234.0, "contains", "34") is True


def test_글자_비교는_그대로_통한다():
    assert _판정("확인", "==", "확인") is True
    assert _판정("확인", "!=", "취소") is True
    assert _판정("주문 A-1234", "contains", "A-12") is True
    assert _판정("확인", "contains", "취소") is False


def test_숫자_비교는_그대로_통한다():
    assert _판정(7.0, "==", "7") is True
    assert _판정("7", ">=", 5) is True
    assert _판정(3.0, "<", 5) is True


def test_글자에_크기_비교는_거짓이고_이유를_남긴다():
    남긴말 = []
    engine = macro_core.MacroEngine()
    engine.variables = {"V": "확인"}
    engine.update_status = lambda *_a, **_k: None
    engine._log_and_notify = lambda msg, *a, **k: 남긴말.append(msg)
    got = engine._evaluate_single_condition(
        {"cond_type": "variable", "name": "조건", "var_name": "V",
         "var_operator": ">=", "var_value": "가"}, None, "")
    assert got is False
    assert 남긴말, "왜 안 걸리는지 아무 말도 안 했습니다"
