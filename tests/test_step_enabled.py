# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏸ "이 스텝 잠깐 꺼두기"가 정말 꺼지는가.

끄는 것은 **데이터를 지우지 않고 실행만 건너뛰는** 장치다. 그래서 판단이 틀리면
스텝은 그대로 보이는데 동작만 달라진다 — 사용자는 목록에서 꺼진 모양을 보고 있으므로
의심할 거리가 없다. **결제 확인을 누르는 스텝이라면 이 방향의 실수가 훨씬 비싸다.**

원래는 `step.get("enabled") is False`로만 봤다. 화면은 늘 불리언을 쓰니 괜찮았지만,
손으로 고친 `.json`과 AI가 쓴 워크플로는 `"false"`나 `0`으로 적는다 — 그러면 **꺼둔 줄
아는 스텝이 그대로 돌았다**(실측).

그리고 이 판단은 **다섯 군데가 똑같이** 해야 한다: 실행 본문, "특정 액션부터 시작"의
번호 변환표, 녹화 분할 두 곳, AI 런타임의 "실행할 것이 있는가". 한 곳이라도 다르게
보면 화면과 실제가 조용히 갈린다 — 그래서 판단을 한 함수로 모았고, 이 시험은 그것이
흩어지지 않았는지도 함께 본다.

실제 입력은 내지 않는다.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from macro_core import MacroEngine, step_is_enabled


def test_없는_필드는_켜진_것이다():
    """이 문법을 모르는 옛 저장 파일이 그대로 돌아야 한다."""
    assert step_is_enabled({}) is True
    assert step_is_enabled({"action_id": "a"}) is True


def test_글자나_숫자로_적힌_거짓도_끈_것으로_본다():
    """**실측으로 잡은 문제.** `is False`로만 보면 이것들이 전부 "켜짐"이 됐다."""
    for 값 in (False, 0, "false", "False", "FALSE", " false ", "0", "no", "off", ""):
        assert step_is_enabled({"enabled": 값}) is False, 값


def test_켜진_것은_켜진_대로_둔다():
    """끄는 쪽으로 과하게 기울면 멀쩡한 스텝이 조용히 안 돈다 - 반대 방향의 같은 사고다."""
    for 값 in (True, 1, "true", "True", "yes", "on", "1", None):
        assert step_is_enabled({"enabled": 값}) is True, 값


def _engine(steps):
    engine = MacroEngine(update_status_callback=lambda _m: None)
    engine.actions = {"a": {"id": "a", "name": "A", "type": "single"},
                      "b": {"id": "b", "name": "B", "type": "single"}}
    engine.cycles = [{"name": "C", "loop_mode": "once", "actions": steps}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    engine._report_execution_status = lambda **_k: None
    engine.is_running = True
    return engine


def test_끈_스텝은_실제로_실행되지_않는다():
    """함수만 맞고 실행 본문이 딴 길로 가면 아무 소용이 없다."""
    for 값 in (False, "false", 0):
        engine = _engine([
            {"action_id": "a", "enabled": 값, "interval": 0, "interval_mode": "fixed"},
            {"action_id": "b", "interval": 0, "interval_mode": "fixed"},
        ])
        돈것 = []
        engine._execute_single_action = lambda act: 돈것.append(act.get("name"))
        engine._execute_cycle_logic_body(0)
        assert 돈것 == ["B"], (값, 돈것)


def test_끈_스텝은_시작_지점으로도_쓸_수_없다():
    """"여기부터 시작"이 끈 스텝을 가리키면, 실행 본문은 그것을 건너뛰므로 시작점을
    영영 못 만난다. 두 곳의 잣대가 같아야 하는 이유다."""
    engine = _engine([
        {"action_id": "a", "enabled": "false", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "b", "interval": 0, "interval_mode": "fixed"},
    ])
    assert engine._raw_step_index_to_a_idx(engine.cycles[0], 0) is None
    assert engine._raw_step_index_to_a_idx(engine.cycles[0], 1) == 0


def test_AI가_보는_실행_가능_여부도_같은_잣대다():
    """한쪽은 "실행할 것이 있다", 다른 쪽은 "없다"로 갈리면 AI는 돌려도 아무 일이
    없는 워크플로를 계속 고르게 된다."""
    from backend.agent_runtime import AgentRuntime

    data = {
        "actions": {"a": {"id": "a", "name": "A", "type": "single"}},
        "cycles": [{"name": "C", "actions": [
            {"action_id": "a", "enabled": "false", "interval": 0}]}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "conditions": [], "variables": {},
    }
    정보 = AgentRuntime._compact_macro_info("x.ams", data)
    assert 정보.get("runnable") is False, 정보


def test_판단이_다시_흩어지지_않았는지_본다():
    """같은 계산을 두 벌로 두면 언젠가 어긋난다 - 이 프로젝트에서 이미 여러 번 겪었다.
    `enabled`를 직접 들여다보는 새 자리가 생기면 여기서 걸린다."""
    허용 = {
        # 값을 **쓰는** 쪽(녹화를 쪼갤 때 꺼둔 상태를 새 스텝에 물려준다)은 읽기가 아니다.
        'new_step["enabled"] = False',
        # 판단을 모아둔 그 함수 본체. 읽는 자리는 여기 하나뿐이어야 한다.
        'value = step.get("enabled")',
    }
    for 이름 in ("macro_core.py", os.path.join("backend", "agent_runtime.py")):
        본문 = io.open(os.path.join(ROOT, 이름), encoding="utf-8").read()
        for 줄 in 본문.splitlines():
            if 'enabled"' not in 줄 or "step" not in 줄:
                continue
            if any(허용된 in 줄 for 허용된 in 허용):
                continue
            # 스텝의 enabled를 직접 읽는 줄이 남아 있으면 안 된다.
            assert not re.search(r'(step|holder)\w*\.get\(\s*"enabled"', 줄), (이름, 줄.strip())
