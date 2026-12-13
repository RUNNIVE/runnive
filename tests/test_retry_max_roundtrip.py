# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""재시도 0번짜리 매크로가 .ams로 내보낸 뒤 **파일이 통째로 안 열리던** 문제.

재시도 횟수 0에는 뜻이 있다 - "한 번만 해보고 확인은 하되 다시 하지는 않는다". 실패하면
'실패하면 무엇을 할까'가 그대로 동작하므로, "주문이 안 됐으면 즉시 정지"를 재시도 없이
쓰는 설정이다. 엔진과 API 둘 다 0을 받고 제대로 처리한다.

그런데 **.ams 파서만 1 이상을 요구했다.** 내보내기는 `max=0`을 그대로 적으므로, 그런
매크로는 내보낸 뒤 다시 못 연다 - 액션 하나가 아니라 **매크로 전부를 잃는다.**

같은 파일 바로 아래에 똑같은 사고가 주석으로 남아 있다: 변수 조건의 `!=`와 `contains`가
파서 목록에 없어서, 그 조건이 든 매크로가 .ams로 내보내진 뒤 안 열렸다.

화면 고르개의 최솟값은 1이라 여기서는 0이 안 나온다. 0을 만드는 길은 API와 AI다 -
이 제품이 "AI 에이전트의 부품"인 이상 그쪽이 주된 입구다.
"""
import os
import tempfile

import script_format
from macro_core import MacroEngine


def _왕복(retry_max, on_fail="stop"):
    e = MacroEngine()
    e.actions = {"A0": {"id": "A0", "name": "주문버튼", "type": "single", "coords": [(5, 5)],
                        "retry_enabled": True, "retry_cond_index": 0,
                        "retry_expect": "appear", "retry_timeout": 3.0,
                        "retry_timeout_unit": "s", "retry_max": retry_max,
                        "retry_on_fail": on_fail}}
    e.action_order = ["A0"]
    e.cycles = [{"name": "사이클", "actions": [e._make_cycle_step("A0")]}]
    e.conditions = [{"name": "성공표시", "cond_type": "image", "images": []}]
    e.variables = {}
    e.variable_initial = {}
    e.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    자산 = tempfile.mkdtemp(prefix="ornel_t_")
    글 = script_format.generate_script(e.macro_data_dict(), assets_dir=자산)
    다시 = script_format.parse_script(글, assets_dir=자산)
    액션 = 다시["actions"][list(다시["actions"])[0]]
    return 글, 액션


def test_재시도_0번도_다시_열린다():
    _글, 액션 = _왕복(0)
    assert 액션.get("retry_max") == 0, 액션
    assert 액션.get("retry_enabled") is True, 액션
    assert 액션.get("retry_on_fail") == "stop", (
        "실패 동작까지 잃으면 '주문이 안 됐으면 정지'가 조용히 '계속'이 됩니다: %s" % 액션)


def test_보통_값은_예전처럼():
    for n in (1, 3, 20):
        _글, 액션 = _왕복(n)
        assert 액션.get("retry_max") == n, (n, 액션)


def test_음수는_여전히_거절한다():
    """0은 뜻이 있지만 음수는 없다 - 방어를 없애는 것이 아니라 경계를 옮기는 것이다."""
    try:
        _왕복(-1)
        raise AssertionError("음수를 그냥 받았습니다")
    except AssertionError:
        raise
    except Exception as exc:
        assert "0 이상" in str(exc), exc


def test_엔진은_0을_재시도_없음으로_다룬다():
    """파서만 고치고 엔진이 다르게 굴면 왕복은 되는데 동작이 달라진다."""
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e.is_running = True
    e.dry_run = False
    e.conditions = [{"name": "성공표시", "cond_type": "image"}]
    실행 = []
    e._execute_single_action = lambda a: 실행.append(1)
    e._wait_for_retry_success = lambda c, t, g=False: False      # 언제나 실패
    e._run_action_with_retry({
        "id": "A", "name": "주문버튼", "type": "single", "coords": [(1, 1)],
        "retry_enabled": True, "retry_cond_index": 0, "retry_expect": "appear",
        "retry_timeout": 0.01, "retry_timeout_unit": "s", "retry_max": 0,
        "retry_on_fail": "continue"})
    assert len(실행) == 1, "재시도 0번인데 %d번 실행했습니다" % len(실행)
    assert [m for m in 말 if "실패" in m], "실패했는데 아무 말도 안 했습니다: %s" % 말
