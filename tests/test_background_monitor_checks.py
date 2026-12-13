# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""백그라운드 감시(반사 동작)에 적힌 것도 검사가 훑는가.

백그라운드 감시는 트리거와 **같은 모양**이고 같은 정리를 받는다(사이클을 지우면 감시의
대상 번호도 같이 맞춰진다). 그런데 검사 쪽 훑는 목록에서만 빠져 있었다. 그래서 감시에만
적힌 것은 아무 말 없이 지나갔다:

  - 모르는 시간 단위 → 초로 읽히는데 경고가 안 뜬다("5 분간"이 5초가 된다)
  - 감시가 읽는 변수 → "아무 데서도 안 쓰는 변수"라는 거짓 경고
  - 감시가 **채우는** 변수 → "읽기만 하고 아무도 안 채운다"는 거짓 경고. 이게 제일 나쁘다:
    AI 실행 경로가 그 목록을 "호출자가 넘겨야 하는 입력"과 가려내는 데 쓰기 때문에,
    반사 동작으로 값을 채우는 평범한 매크로를 AI가 못 돌리게 된다.
"""
import script_format


def _state(**parts):
    base = {"schema_version": 0, "actions": {}, "action_order": [], "cycles": [],
            "conditions": [], "variables": {}, "variable_initial": {},
            "global_sequence": [], "global_cycles": [], "global_monitors": []}
    base.update(parts)
    return base


def _감시(**extra):
    return dict({"type": "trigger", "cond_index": 0, "name": "반사동작"}, **extra)


def test_감시에_적힌_모르는_시간_단위를_알려준다():
    경고 = script_format.check_state(
        _state(global_monitors=[_감시(timeout=5, timeout_unit="분간")]))
    assert [w for w in 경고 if "시간 단위" in w and "분간" in w], 경고


def test_아는_단위에는_경고하지_않는다():
    """없는 경고는 없느니만 못하다 - 사용자가 경고를 안 읽게 된다."""
    for unit in ("s", "m", "h", "ms", "minutes", "초"):
        경고 = script_format.check_state(
            _state(global_monitors=[_감시(timeout=5, timeout_unit=unit)]))
        assert not [w for w in 경고 if "시간 단위" in w], f"{unit}: {경고}"


def test_감시가_읽는_변수를_쓰는_것으로_센다():
    경고 = script_format.check_state(_state(
        variables={"기준": 0}, variable_initial={"기준": 0},
        global_monitors=[_감시(var_edit_name="횟수",
                             var_edit_expression="${기준} + 1")]))
    assert not [w for w in 경고 if "기준" in w and "아무 데서도" in w], 경고


def test_감시가_채우는_변수를_채우는_것으로_센다():
    state = _state(global_monitors=[_감시(var_edit_name="횟수")])
    assert "횟수" in script_format.macro_filled_variable_names(state)


def test_감시만_채우는_변수는_안_채운다고_하지_않는다():
    """AI 실행 경로가 이 목록으로 "호출자가 넘겨야 하는 입력"을 가려낸다."""
    경고 = script_format.check_state(_state(
        conditions=[{"cond_type": "variable", "name": "많이돌았나",
                     "var_name": "횟수", "var_operator": ">=", "var_value": 5}],
        global_monitors=[_감시(var_edit_name="횟수")]))
    assert not [w for w in 경고 if "횟수" in w and "읽기만" in w], 경고
