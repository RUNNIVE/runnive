# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""지워진 액션을 가리키는 스텝 — 매크로가 "완료"로 끝나는데 아무 일도 안 한 경우.

사이클 스텝은 액션의 **이름표만** 들고 있다. 그 이름표가 가리키는 액션이 없으면 엔진은
조용히 건너뛴다 — 매크로는 정상 종료하고, 실행 로그에도 아무 말이 없고, 사용자는
"왜 아무 일도 안 하지"만 남는다. 무엇을 의심해야 할지조차 모른다.

손으로 고친 `.json`, AI가 쓴 매크로, 액션을 지우고 스텝을 안 지운 경우에 실제로 난다.

더 나빴던 것은 **엉뚱한 경고**였다. 이런 파일을 검사하면 "액션 '클릭'이 어느 사이클에도
들어 있지 않습니다"만 떴는데, 그건 깨진 쪽이 아니라 **멀쩡한 액션**을 가리킨다 -
사용자는 잘못된 곳을 들여다보게 된다(실측).

그래서 두 곳에서 말한다.
  - **검사할 때**(script_format.check_state) — 고칠 수 있을 때
  - **실행할 때**(macro_core) — 헷갈리는 바로 그때. 다만 "전부 꺼둔" 것과 갈라서 말한다.
    둘 다 "실행할 것이 없음"인데 사용자가 할 일은 정반대이기 때문이다.

실제 입력은 내지 않는다.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import script_format
from macro_core import MacroEngine


def _engine(steps):
    말 = []
    engine = MacroEngine(update_status_callback=lambda m: 말.append(m))
    engine.actions = {"a": {"id": "a", "name": "클릭", "type": "single"}}
    engine.cycles = [{"name": "본문", "loop_mode": "once", "actions": steps}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    engine._execute_single_action = lambda act: 말.append("실행:" + str(act.get("name")))
    engine._report_execution_status = lambda **_k: None
    engine.is_running = True
    return engine, 말


def test_없는_액션만_가리키면_왜_아무_일도_없는지_말한다():
    """**실측으로 잡은 문제.** 매크로가 "완료"로 끝나는데 아무 일도 안 한 것이라,
    말해 주지 않으면 사용자는 무엇을 의심해야 할지도 모른다."""
    engine, 말 = _engine([
        {"action_id": "없는것", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "또없는것", "interval": 0, "interval_mode": "fixed"},
    ])
    engine._execute_cycle_logic_body(0)
    assert 말, "아무 말도 없이 끝났다"
    assert "삭제된 액션" in 말[0] and "2곳" in 말[0], 말
    assert not any(m.startswith("실행:") for m in 말), 말


def test_전부_꺼둔_것은_다르게_말한다():
    """둘 다 "실행할 것이 없음"이지만 사용자가 할 일은 정반대다 - 하나는 스텝을 켜는
    것이고, 하나는 깨진 참조를 고치는 것이다. 같은 말로 뭉치면 도움이 안 된다."""
    engine, 말 = _engine([
        {"action_id": "a", "enabled": False, "interval": 0, "interval_mode": "fixed"},
    ])
    engine._execute_cycle_logic_body(0)
    assert 말 and "꺼진" in 말[0], 말
    assert "삭제된 액션" not in 말[0], 말


def test_멀쩡하면_아무_말도_하지_않는다():
    """멀쩡한 실행에 경고가 끼면 사용자는 경고를 통째로 무시하게 된다."""
    engine, 말 = _engine([{"action_id": "a", "interval": 0, "interval_mode": "fixed"}])
    engine._execute_cycle_logic_body(0)
    assert 말 == ["실행:클릭"], 말


def test_스텝이_아예_없는_빈_사이클에는_잔소리하지_않는다():
    """막 만든 빈 사이클은 잘못이 아니다 - 아직 안 채웠을 뿐이다."""
    engine, 말 = _engine([])
    engine._execute_cycle_logic_body(0)
    assert 말 == [], 말


def _state(steps):
    return {
        "actions": {"a": {"id": "a", "name": "클릭", "type": "single", "coords": [[1, 1]]}},
        "action_order": ["a"],
        "cycles": [{"name": "본문", "loop_mode": "once", "actions": steps}],
        "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "variables": {}, "variable_initial": {},
    }


def test_검사에서도_깨진_참조를_짚어_준다():
    """예전에는 이 파일을 검사하면 "액션 '클릭'이 어느 사이클에도 들어 있지 않습니다"만
    떴다 - 깨진 쪽이 아니라 **멀쩡한 액션**을 가리키는 경고라 사용자를 엉뚱한 곳으로
    보냈다."""
    경고 = script_format.check_state(_state([
        {"action_id": "a", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "없는액션", "interval": 0, "interval_mode": "fixed"},
    ]))
    깨진것 = [w for w in 경고 if "삭제된 액션" in w]
    assert 깨진것, 경고
    assert "본문" in 깨진것[0] and "1곳" in 깨진것[0], 깨진것


def test_멀쩡한_매크로에는_그_경고를_띄우지_않는다():
    경고 = script_format.check_state(_state([
        {"action_id": "a", "interval": 0, "interval_mode": "fixed"}]))
    assert not any("삭제된 액션" in w for w in 경고), 경고


# ── 일부만 끊겼을 때도 말하는가 ─────────────────────────────────────────
#
# 위 시험들은 **전부** 끊겼을 때만 본다. 5개 중 2개가 끊기면 매크로는 3개를 하고
# 정상 종료하는데 실행 로그에는 아무 말이 없었다 - 사용자에게는 "왜 중간이 빠지지"만
# 남는다. 원인도 고칠 곳도 전부 끊긴 경우와 똑같으므로 같이 말해야 한다.
#
# 탭별 되돌리기가 이 상태를 실제로 만든다: 액션을 만들어 사이클에 넣은 뒤 액션 탭에서
# 실행 취소를 누르면 액션만 사라지고 스텝은 남는다.

def test_일부만_끊겨도_건너뛴다고_말한다():
    engine, 말 = _engine([
        {"action_id": "a", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "없는것", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "a", "interval": 0, "interval_mode": "fixed"},
    ])
    engine._execute_cycle_logic_body(0)
    실행 = [m for m in 말 if m.startswith("실행:")]
    경고 = [m for m in 말 if "삭제된 액션" in m]
    assert len(실행) == 2, 말
    assert 경고, "2개만 실행되고 1개는 알림 없이 빠졌다"
    assert "1곳" in 경고[0], 경고


def test_멀쩡한_스텝만_있으면_그_경고를_띄우지_않는다():
    """없는 경고는 없느니만 못하다."""
    engine, 말 = _engine([
        {"action_id": "a", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "a", "interval": 0, "interval_mode": "fixed"},
    ])
    engine._execute_cycle_logic_body(0)
    assert not any("삭제된 액션" in m for m in 말), 말
