# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
def test_unknown_sequence_task_loop_mode_is_skipped_instead_of_running_forever():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine._is_running_value = True
    engine.cycles = [{"name": "실행되면 안 됨", "actions": []}]
    calls = []
    notices = []
    engine._execute_cycle_logic = lambda index: calls.append(index)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._execute_sequence_tasks([{
        "target_type": "cycle", "target_id": 0,
        "loop_mode": "not_a_mode", "loop_val": 1,
    }])

    assert calls == []
    assert notices == [(
        "시퀀스 작업의 반복 방식이 잘못됐습니다",
        "not_a_mode", "seqtask_badmode_not_a_mode",
    )]


def test_non_finite_or_non_numeric_sequence_task_values_are_skipped():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine._is_running_value = True
    engine.cycles = [{"name": "실행되면 안 됨", "actions": []}]
    calls = []
    notices = []
    engine._execute_cycle_logic = lambda index: calls.append(index)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._execute_sequence_tasks([
        {"target_type": "cycle", "target_id": 0,
         "loop_mode": "count", "loop_val": float("nan")},
        {"target_type": "cycle", "target_id": 0,
         "loop_mode": "duration", "loop_val": float("inf")},
        {"target_type": "cycle", "target_id": 0,
         "loop_mode": "count", "loop_val": "not-a-number"},
    ])

    assert calls == []
    assert len(notices) == 3
    assert all(item[0] == "시퀀스 작업의 반복 값이 잘못됐습니다" for item in notices)

    engine._now = lambda: 0.0
    engine._execute_sequence_tasks([{
        "target_type": "cycle", "target_id": 0,
        "loop_mode": "count", "loop_val": "2",
    }])
    assert calls == [0, 0]


def test_missing_or_unknown_sequence_task_targets_are_rejected_before_looping():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine._is_running_value = True
    engine.cycles = [{"name": "존재", "actions": []}]
    engine.actions = {}
    notices = []
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))
    engine._now = lambda: (_ for _ in ()).throw(
        AssertionError("invalid targets must be rejected before the timed loop starts"))

    engine._execute_sequence_tasks([
        {"target_type": "cycle", "target_id": 99,
         "loop_mode": "duration", "loop_val": 3600},
        {"target_type": "action", "target_id": "missing",
         "loop_mode": "duration", "loop_val": 3600},
        {"target_type": "unknown", "target_id": "anything",
         "loop_mode": "duration", "loop_val": 3600},
        {"target_type": "cycle", "target_id": float("inf"),
         "loop_mode": "duration", "loop_val": 3600},
    ])

    assert [item[0] for item in notices] == [
        "시퀀스 작업의 사이클 번호가 잘못됐습니다",
        "시퀀스 작업의 액션을 찾을 수 없습니다",
        "시퀀스 작업의 대상 종류가 잘못됐습니다",
        "시퀀스 작업의 사이클 번호가 잘못됐습니다",
    ]
