# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶ 시작이 거절되면 '실행 시작 실패' 창에 진짜 까닭을 보여 준다(2026-11-08 실제 화면).

실행 순서가 빈 매크로를 F9로 돌리자 창에는 '매크로를 시작하지 못했습니다. 화면의 안내를 확인하세요.'만 떴고,
까닭('실행할 사이클이 없습니다…')은 그 창 뒤의 실행 로그에 있었다. 엔진이 거절한 까닭을 기억해 두고 창이 그대로 쓴다.
"""
import ast
import inspect
import textwrap

from macro_core import MacroEngine


def test_실행_순서가_비면_그_까닭을_기억한다():
    e = MacroEngine()
    said = []
    e.update_status = said.append
    e.cycles[0]["actions"] = ["a1"]
    e.actions = {"a1": {"id": "a1", "type": "key_down", "key": "x", "coords": [(0, 0)]}}
    e.global_sequence = []
    assert e.start_macro() is False
    assert "실행할 사이클이 없습니다" in (e.last_start_refusal or "")
    assert said and said[-1] == e.last_start_refusal          # 실행 로그에도 같은 문구


def test_다음_시작은_지난_까닭을_끌고_오지_않는다():
    e = MacroEngine()
    e.last_start_refusal = "지난번 까닭"
    e.is_running = True                                       # 이미 도는 중 - 조용히 거절하는 길
    assert e.start_macro() is False
    assert e.last_start_refusal is None


def test_엔진이_시작을_거절하는_자리는_모두_까닭을_남긴다():
    # 새 거절 자리(return False)를 만들며 update_status만 부르면 창은 다시 뭉뚱그린 문구로 돌아간다 - 그러면 실패한다.
    # 예외: 이미 도는 중(서버가 먼저 '이미 실행 중' 까닭을 돌려준다), 입력 확인(_prepare_run_inputs가 까닭을 남긴다).
    tree = ast.parse(textwrap.dedent(inspect.getsource(MacroEngine._start_macro_locked)))
    silent = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        refuses = any(isinstance(st, ast.Return) and isinstance(st.value, ast.Constant) and st.value.value is False
                      for st in node.body)
        if refuses and not any("_refuse_start" in ast.unparse(st) for st in node.body):
            silent.append(ast.unparse(node.test))
    assert sorted(silent) == ["prepared_inputs is None", "self.is_running"]
    assert "self.update_status(" not in inspect.getsource(MacroEngine._prepare_run_inputs)


def test_화면은_엔진이_남긴_까닭을_그대로_쓴다():
    import backend.server as server
    src = inspect.getsource(server.start_engine)
    assert 'getattr(engine, "last_start_refusal", None)' in src
    assert "화면의 안내를 확인하세요" not in src
