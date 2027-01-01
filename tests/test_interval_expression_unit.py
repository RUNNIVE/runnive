# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""**수식의 단위와 물러날 값의 단위는 서로 다른 칸이다.**

화면에는 대기 단위 선택칸이 두 개 있다. fx 수식 줄에 하나, 그 위 고정 대기 줄에 하나.
고정 대기는 "수식 계산이 실패했을 때 대신 기다릴 시간"이다.

예전에는 둘이 `interval_unit` 한 칸을 나눠 썼다. fx를 "분"으로 두는 순간 물러날 값
3초가 조용히 3분이 됐고, 화면을 다시 열면 고정 단위 칸까지 "분"으로 바뀌어 있었다.
수식이 성공하는 동안에는 아무 일도 없다가, 오타 하나에 60배 멈춘다 - 원인을 짐작할
방법이 없는 종류의 고장이다.
"""
import math
import macro_core
import script_format
from macro_core import MacroEngine


def _engine():
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    return engine, notices


def _wait(step, run_count=0):
    engine, notices = _engine()
    return engine._calculate_action_wait_time(step, run_count), notices


def test_수식은_수식_단위로_계산한다():
    seconds, _ = _wait({
        "interval_mode": "expr", "interval_expression": "2",
        "interval_expr_unit": "m",          # 수식은 분
        "interval": 3.0, "interval_unit": "s",
    })
    assert seconds == 120.0, seconds


def test_수식이_실패하면_고정_대기는_자기_단위를_지킨다():
    """여기가 진짜 고장 지점이다. 3초라고 적은 대비책이 3분이 되면 안 된다."""
    seconds, notices = _wait({
        "interval_mode": "expr", "interval_expression": "없는변수 * 2",
        "interval_expr_unit": "m",          # 수식은 분
        "interval": 3.0, "interval_unit": "s",   # 물러날 값은 3초
    })
    assert seconds == 3.0, f"3초로 물러나야 하는데 {seconds}초를 기다린다"
    assert any("수식" in n for n in notices), "알림 없이 넘어갔다"


def test_옛_매크로는_예전처럼_읽는다():
    """수식 단위 칸이 없던 시절 저장한 매크로. 동작이 갑자기 달라지면 그게 더 나쁘다."""
    seconds, _ = _wait({
        "interval_mode": "expr", "interval_expression": "2",
        "interval": 3.0, "interval_unit": "m",   # 그때는 이 칸이 수식 단위였다
    })
    assert seconds == 120.0, seconds


def test_저장했다_열어도_수식_단위와_물러날_값이_남는다():
    step = {
        "interval_mode": "expr", "interval_expression": "0.5 * 반복횟수 + 2",
        "interval_expr_unit": "m", "interval": 3.0, "interval_unit": "s",
    }
    line = script_format._format_wait_line(step, "")
    assert "unit=m" in line, line
    assert "fallback=3s" in line, line

    class _Node:
        text = line
        line_no = 1
        children = []
    back = script_format._parse_wait(_Node())
    assert back["interval_expr_unit"] == "m", back
    assert back["interval"] == 3.0 and back["interval_unit"] == "s", back
    assert back["interval_expression"] == "0.5 * 반복횟수 + 2", back


def test_물러날_값이_없으면_그_말도_적지_않는다():
    line = script_format._format_wait_line(
        {"interval_mode": "expr", "interval_expression": "1", "interval": 0.0}, "")
    assert "fallback" not in line, line


def test_물러날_값이_달라지면_같은_대기로_묶지_않는다():
    """서명이 같으면 스크립트가 두 단계를 한 줄로 합친다. 대비책이 다르면 다른 동작이다."""
    a = {"interval_mode": "expr", "interval_expression": "1", "interval": 3.0, "interval_unit": "s"}
    b = {"interval_mode": "expr", "interval_expression": "1", "interval": 9.0, "interval_unit": "s"}
    assert script_format._wait_signature(a) != script_format._wait_signature(b)


def test_사이클_실행이_수식과_전용_단위를_실행_액션에_전달한다():
    """계산기만 맞아도 소용없다. 사이클 조립 단계가 스텝 값을 실행 액션에 옮겨야 한다."""
    engine, _ = _engine()
    engine.actions = {
        "a1": {"id": "a1", "type": "single", "name": "클릭", "coords": [[1, 2]]}
    }
    engine.cycles = [{
        "name": "수식 대기", "loop_mode": "once",
        "actions": [{
            "action_id": "a1", "interval_mode": "expr",
            "interval_expression": "2", "interval_expr_unit": "m",
            "interval": 3.0, "interval_unit": "s",
        }],
    }]
    executed = []
    engine._run_action_with_retry = lambda action: executed.append(dict(action))
    engine.is_running = True

    engine._execute_cycle_logic_body(0)

    assert len(executed) == 1, executed
    assert executed[0]["interval_expression"] == "2", executed[0]
    assert executed[0]["interval_expr_unit"] == "m", executed[0]
    assert engine._calculate_action_wait_time(executed[0], 0) == 120.0


def test_전체_실행의_사이클_항목도_수식_대기를_적용한다():
    engine, _ = _engine()
    engine.cycles = [{"name": "빈 사이클", "actions": [], "loop_mode": "once"}]
    engine.global_sequence = [{
        "type": "cycle", "cycle_index": 0,
        "interval_mode": "expr", "interval_expression": "2",
        "interval_expr_unit": "m", "interval": 3.0, "interval_unit": "s",
    }]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    waits = []
    engine._execute_cycle_logic = lambda _idx: None
    engine._sleep_with_check = lambda seconds, *_args: waits.append(seconds)
    engine.is_running = True

    engine._macro_loop()

    assert waits and waits[0] == 120.0, waits


def test_손상된_액션_대기는_유한한_고정값으로_복구한다():
    invalid_steps = [
        {"interval_mode": "fixed", "interval": "wrong"},
        {"interval_mode": "fixed", "interval": float("nan")},
        {"interval_mode": "fixed", "interval": float("inf")},
        {"interval_mode": "fixed", "interval": -1},
        {"interval_mode": "random", "interval": 2,
         "interval_min": float("nan"), "interval_max": 3},
        {"interval_mode": "sequence", "interval": 2,
         "sequence_type": "arithmetic", "seq_start": "wrong", "seq_step": 1},
        {"interval_mode": "sequence", "interval": 2,
         "sequence_type": "custom", "seq_custom": [1, 2]},
        {"interval_mode": "sequence", "interval": 2,
         "sequence_type": "unknown", "seq_start": 1, "seq_step": 1},
        {"interval_mode": "unknown", "interval": 2},
    ]

    for step in invalid_steps:
        seconds, notices = _wait(step)
        expected = 1.0 if step.get("interval") in ("wrong", -1) else step.get("interval", 1.0)
        if not isinstance(expected, (int, float)) or not math.isfinite(expected):
            expected = 1.0
        assert seconds == expected, (step, seconds, expected)
        assert notices, f"잘못된 대기 설정을 알림 없이 넘겼습니다: {step}"


def test_액션_대기의_숫자문자열_호환성은_유지한다():
    assert _wait({"interval_mode": "fixed", "interval": "1.5"})[0] == 1.5
    assert _wait({
        "interval_mode": "random", "interval_min": "2", "interval_max": "2",
    })[0] == 2.0
    assert _wait({
        "interval_mode": "sequence", "sequence_type": "arithmetic",
        "seq_start": "1", "seq_step": "2",
    }, run_count=3)[0] == 7.0
