# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""트리거 설정에 말이 안 되는 값을 넣으면 **저장 자리에서** 거절하는가.

실행 중에야 알게 되면 그때는 매크로가 이미 돌고 있고, 사용자는 멈추고 창을 다시 열어
어디가 틀렸는지 찾아야 한다 - 액션 만들기가 정규식을 만드는 자리에서 거르는 것과 같은
이유다.

특히 감지 후 동작은 **아무 말 없이** 지나간다. 엔진은 모르는 지시를 만나면 어느 갈래에도
안 걸려 그냥 넘어가고 로그에도 한 줄 안 남는다. "정지"로 설정한 줄 아는 사용자는 매크로가
왜 계속 도는지 알 길이 없다.

사이클 안 트리거(/api/cycle/trigger/edit)는 이미 검사하고 있었고, 전체 실행 순서
(/api/settings/global_sequence)만 빠져 있었다 - 같은 것을 다루는 형제 둘 중 하나만.
"""
import os
import sys
import tempfile


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    srv.engine.cycles = [{"name": "사이클1", "actions": [
        {"type": "trigger", "cond_index": 0, "after_trigger": "resume",
         "not_detected_action": "skip", "timeout": 5, "timeout_unit": "s"}]}]
    srv.engine.conditions = [{"cond_type": "variable", "name": "조건",
                              "var_name": "v", "var_operator": ">=", "var_value": 1}]
    srv.engine.variables = {"v": 0}
    srv.engine.variable_initial = {"v": 0}
    srv.engine.global_sequence = []
    return srv


def _순서저장(srv, **extra):
    item = {"type": "trigger", "condition_index": 0, "timeout": 1.0}
    item.update(extra)
    return srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=[item]))


# ── 전체 실행 순서(빠져 있던 쪽) ────────────────────────────────────────
def test_전체_실행_순서가_모르는_감지후_동작을_거절한다():
    srv = _srv()
    out = _순서저장(srv, after_trigger="폭발")
    assert out.get("status") == "error", out
    assert "폭발" in out.get("message", "")
    assert not srv.engine.global_sequence, "거절했는데 저장됐습니다"


def test_전체_실행_순서가_모르는_시간초과_동작을_거절한다():
    srv = _srv()
    out = _순서저장(srv, not_detected_action="폭발")
    assert out.get("status") == "error", out


def test_전체_실행_순서가_모르는_시퀀스후_동작을_거절한다():
    srv = _srv()
    out = _순서저장(srv, after_trigger="sequence", after_sequence="폭발")
    assert out.get("status") == "error", out


def test_전체_실행_순서가_모르는_변수_연산자를_거절한다():
    srv = _srv()
    out = _순서저장(srv, after_trigger="variable_edit",
                 var_edit_name="v", var_edit_operator="↑", var_edit_value=1)
    assert out.get("status") == "error", out


def test_제대로_된_값은_그대로_저장된다():
    """검사를 더했다고 평범한 저장까지 막히면 안 된다."""
    srv = _srv()
    for directive in srv.TRIGGER_DIRECTIVES:
        # '현재 사이클 중단'은 대기(포그라운드) 자리에 끊을 사이클이 없어 막는다(Step A) -
        # 백그라운드에서는 그대로 저장된다. tests/test_trigger_runtime_cleanup.py 참고.
        background = directive == "break_cycle"
        out = _순서저장(srv, after_trigger=directive, not_detected_action="skip", is_background=background)
        assert out.get("status") == "updated", (directive, out)
        assert srv.engine.global_sequence[0]["after_trigger"] == directive
    for operator in srv.VAR_EDIT_OPERATORS:
        out = _순서저장(srv, after_trigger="variable_edit", var_edit_name="v",
                     var_edit_operator=operator,
                     var_edit_expression="현재값 + 1" if operator == "expr" else None,
                     var_edit_value=1)
        assert out.get("status") == "updated", (operator, out)


# ── 사이클 안 트리거(원래 검사하던 쪽) ──────────────────────────────────
def test_사이클_트리거도_모르는_변수_연산자를_거절한다():
    srv = _srv()
    out = srv.edit_cycle_trigger(srv.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, timeout=5.0,
        after_trigger="variable_edit", not_detected_action="skip",
        var_edit_name="v", var_edit_operator="↑", var_edit_value=1))
    assert out.get("status") == "error", out
    assert srv.engine.cycles[0]["actions"][0].get("var_edit_operator") != "↑"


def test_사이클_트리거의_제대로_된_연산자는_통한다():
    srv = _srv()
    out = srv.edit_cycle_trigger(srv.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, timeout=5.0,
        after_trigger="variable_edit", not_detected_action="skip",
        var_edit_name="v", var_edit_operator="+", var_edit_value=2))
    assert out.get("status") in ("edited", "updated"), out
    assert srv.engine.cycles[0]["actions"][0]["var_edit_operator"] == "+"


def test_글자_담기_연산자도_받아준다():
    """settext는 화면 고르개에는 없지만 .ams와 AI가 쓴다. 거절하면 그 매크로를 못 고친다."""
    srv = _srv()
    assert srv._var_edit_operator_error("settext") is None
