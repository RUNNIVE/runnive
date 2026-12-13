# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""'특정 액션부터 시작'이 찍은 자리와 실제로 도는 자리가 같아야 한다.

사이클의 저장 배열에는 **실행 의미가 없는 표시**가 섞여 있다 - 녹화 묶음 표시,
조건 끝 표시, 잠깐 꺼둔 스텝, 액션 풀에서 사라진 스텝. 실행할 때는 이것들을 걸러낸
배열로 돌지만, 화면은 걸러내기 전 배열의 번호를 보낸다. 그래서 번호를 옮겨주는 표가
따로 있는데, 거르는 기준이 두 곳에 따로 적혀 있다.

**한쪽만 고치면 오류 없이 조용히 어긋난다** - 사용자가 5번째 스텝을 찍었는데 3번째
액션부터 돌기 시작한다. macro_core에도 "한쪽만 고치면 조용히 어긋난다"는 경고가
적혀 있지만, 정작 그것을 지켜보는 시험이 없었다.
"""
from macro_core import MacroEngine

# 걸러지는 것들을 일부러 골고루 섞었다. 0-실행, 1-묶음표시, 2-꺼둠, 3-변수조작,
# 4-묶음끝, 5-조건대기, 6-조건끝, 7-옛날 문자열, 8-사라진 액션, 9-실행
STEPS = [
    {"action_id": "a1"},
    {"type": "record_group_start"},
    {"action_id": "a2", "enabled": False},
    {"type": "variable_edit", "var_name": "x", "var_op": "set", "var_value": 1},
    {"type": "record_group_end"},
    {"type": "trigger", "cond_index": 0, "after_trigger": "continue"},
    {"type": "trigger_end"},
    "옛날 저장 파일의 문자열",
    {"action_id": "사라진액션"},
    {"action_id": "a3"},
]
EXECUTABLE_RAW = [0, 3, 5, 9]   # 실제로 도는 스텝의 원본 번호


def _engine():
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine.is_running = True
    engine.actions = {name: {"id": name, "name": name, "type": "single"}
                      for name in ("a1", "a2", "a3")}
    engine.cycles = [{"name": "섞인 사이클", "loop_mode": "once",
                      "actions": [dict(s) if isinstance(s, dict) else s for s in STEPS]}]
    return engine


def _run_and_collect(engine):
    """실제로 실행된 스텝의 **원본 배열 번호**를 순서대로 모은다."""
    ran = []
    record = lambda *a, **k: ran.append(engine._current_step_raw_index)
    engine._execute_single_action = record
    engine._apply_var_edit = record
    engine._execute_trigger_block = record
    engine._execute_cycle_logic(0)
    return ran


def test_변환표가_실제_실행_순서와_한_칸도_어긋나지_않는다():
    """번호표와 실제 실행을 맞대어 본다. 거르는 기준이 갈라지면 여기서 어긋난다."""
    ran = _run_and_collect(_engine())
    assert ran == EXECUTABLE_RAW, ran

    engine = _engine()
    cycle = engine.cycles[0]
    for expected_order, raw in enumerate(ran):
        got = engine._raw_step_index_to_a_idx(cycle, raw)
        assert got == expected_order, f"원본 {raw}번 -> {got} (기대 {expected_order})"


def test_구조_표시나_꺼둔_스텝은_시작점이_될_수_없다():
    """실행되지 않는 자리를 찍으면 "시작점 없음"이어야 한다. 여기서 아무 번호나
    돌려주면 엉뚱한 액션부터 시작하면서도 아무 말이 없다."""
    engine = _engine()
    cycle = engine.cycles[0]
    for raw in range(len(STEPS)):
        if raw in EXECUTABLE_RAW:
            continue
        assert engine._raw_step_index_to_a_idx(cycle, raw) is None, raw
    # 배열 밖도 마찬가지다
    assert engine._raw_step_index_to_a_idx(cycle, 99) is None
    assert engine._raw_step_index_to_a_idx(cycle, -1) is None


def test_찍은_자리부터_실제로_시작한다():
    """표를 믿고 실행까지 가 본다. 마지막 실행 스텝(원본 9번)을 찍으면 그것 하나만
    돌아야 한다 - 앞의 세 개가 함께 돌면 "여기부터"가 거짓말이 된다."""
    engine = _engine()
    a_idx = engine._raw_step_index_to_a_idx(engine.cycles[0], 9)
    engine._start_action_cycle_index = 0
    engine._start_action_a_idx = a_idx
    assert _run_and_collect(engine) == [9]


def test_시작점은_한_번만_쓰고_버린다():
    """사이클이 두 바퀴 돌면 두 번째 바퀴는 처음부터여야 한다. 매 바퀴 건너뛰면
    사용자는 앞쪽 액션이 영영 안 도는 이유를 알 수 없다."""
    engine = _engine()
    engine.cycles[0]["loop_mode"] = "count"
    engine.cycles[0]["loop_count"] = 2
    engine._start_action_cycle_index = 0
    engine._start_action_a_idx = engine._raw_step_index_to_a_idx(engine.cycles[0], 9)
    assert _run_and_collect(engine) == [9] + EXECUTABLE_RAW
