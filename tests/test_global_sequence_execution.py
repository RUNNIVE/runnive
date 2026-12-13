# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
def test_invalid_global_sequence_item_loops_are_skipped_instead_of_running_forever():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.global_sequence = [
        {"type": "cycle", "cycle_index": 0,
         "loop_mode": "not_a_mode", "loop_count": 1},
        {"type": "cycle", "cycle_index": 0,
         "loop_mode": "count", "loop_count": float("nan")},
        {"type": "cycle", "cycle_index": 0,
         "loop_mode": "duration", "loop_duration": float("inf")},
    ]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine._is_running_value = True
    cycle_calls = []
    notices = []
    engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
    engine._check_global_duration = lambda: None
    engine._sleep_with_check = lambda _seconds, _final: None
    engine._now = lambda: 0.0
    engine._complete_run = lambda _message: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._macro_loop()

    assert cycle_calls == []
    assert [item[0] for item in notices] == [
        "전체 실행 항목의 반복 방식이 잘못됐습니다",
        "전체 실행 항목의 반복 횟수가 잘못됐습니다",
        "전체 실행 항목의 반복 시간이 잘못됐습니다",
    ]


def test_invalid_global_sequence_item_shapes_types_and_targets_do_not_run_cycle_zero():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "실행되면 안 됨", "actions": []}]
    engine.global_sequence = [
        None,
        {"type": "unknown"},
        {"type": "cycle", "cycle_index": 99},
        {"type": "cycle", "cycle_index": True},
        {"type": "cycle", "cycle_index": 0.5},
        {"type": "cycle", "cycle_index": float("inf")},
    ]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine._is_running_value = True
    cycle_calls = []
    notices = []
    engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
    engine._check_global_duration = lambda: None
    engine._sleep_with_check = lambda _seconds, _final: None
    engine._now = lambda: 0.0
    engine._complete_run = lambda _message: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._macro_loop()

    assert cycle_calls == []
    assert [item[0] for item in notices] == [
        "전체 실행 항목의 데이터 모양이 잘못됐습니다",
        "전체 실행 항목의 종류가 잘못됐습니다",
        "전체 실행 항목의 사이클 번호가 잘못됐습니다",
        "전체 실행 항목의 사이클 번호가 잘못됐습니다",
        "전체 실행 항목의 사이클 번호가 잘못됐습니다",
        "전체 실행 항목의 사이클 번호가 잘못됐습니다",
    ]


def test_invalid_global_sequence_items_are_safe_during_start_and_stop_bookkeeping():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "정상 사이클", "actions": []}]
    engine.conditions = [{"name": "정상 조건"}]

    assert engine._describe_sequence_item(None) == "알 수 없는 실행 항목"
    assert engine._describe_sequence_item(
        {"type": "cycle", "cycle_index": "wrong"}) == "알 수 없는 사이클"
    assert engine._describe_sequence_item(
        {"type": "trigger", "condition_index": "wrong"}) == "🎯 조건 대기"
    assert engine._describe_sequence_item(
        {"type": "cycle", "cycle_index": 0}) == "정상 사이클"
    assert engine._describe_sequence_item(
        {"type": "trigger", "condition_index": 0}) == "🎯 정상 조건"


def test_invalid_global_sequence_wait_settings_are_skipped_without_stopping_run():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "정상 사이클", "actions": []}]
    engine.global_sequence = [
        {"type": "cycle", "cycle_index": 0,
         "interval_mode": "fixed", "interval": "wrong"},
        {"type": "cycle", "cycle_index": 0,
         "interval_mode": "random", "interval_min": float("nan"), "interval_max": 1},
        {"type": "cycle", "cycle_index": 0,
         "interval_mode": "sequence", "sequence_type": "wrong"},
        {"type": "cycle", "cycle_index": 0,
         "interval_mode": "fixed", "interval": float("inf")},
        {"type": "cycle", "cycle_index": 0,
         "interval_mode": "wrong"},
    ]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine._is_running_value = True
    cycle_calls = []
    notices = []
    engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
    engine._check_global_duration = lambda: None
    engine._sleep_with_check = lambda _seconds, _final: None
    engine._now = lambda: 0.0
    engine._complete_run = lambda _message: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._macro_loop()

    assert cycle_calls == []
    assert len(notices) == 5
    assert all(item[0] == "전체 실행 항목의 대기 설정이 잘못됐습니다"
               for item in notices)


def test_numeric_strings_remain_valid_for_global_sequence_wait_settings():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "정상 사이클", "actions": []}]
    engine.global_sequence = [{
        "type": "cycle", "cycle_index": "0",
        "interval_mode": "fixed", "interval": "1.5",
    }]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine._is_running_value = True
    cycle_calls = []
    waits = []
    engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
    engine._check_global_duration = lambda: None
    engine._sleep_with_check = lambda seconds, _final: waits.append(seconds)
    engine._now = lambda: 0.0
    engine._complete_run = lambda _message: setattr(engine, "_is_running_value", False)

    engine._macro_loop()

    assert cycle_calls == [0]
    assert waits and waits[0] == 1.5


def test_invalid_top_level_loop_settings_stop_before_any_cycle_runs():
    from macro_core import MacroEngine

    cases = [
        ("wrong", 1, 60, "전체 반복 방식이 잘못됐습니다"),
        ("count", float("nan"), 60, "전체 반복 횟수가 잘못됐습니다"),
        ("count", 0, 60, "전체 반복 횟수가 잘못됐습니다"),
        ("duration", 1, float("inf"), "전체 반복 시간이 잘못됐습니다"),
        ("duration", 1, "wrong", "전체 반복 시간이 잘못됐습니다"),
    ]

    for mode, count, duration, expected_notice in cases:
        engine = MacroEngine()
        engine.cycles = [{"name": "실행되면 안 됨", "actions": []}]
        engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
        engine.global_loop_mode = mode
        engine.global_loop_count = count
        engine.global_loop_duration = duration
        engine._is_running_value = True
        cycle_calls = []
        notices = []
        engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
        engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
            (context, str(exc), once_key))

        engine._macro_loop()

        assert cycle_calls == [], (mode, count, duration)
        assert notices and notices[0][0] == expected_notice
        assert engine.is_running is False


def test_numeric_string_top_level_loop_settings_are_normalized_and_run():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "정상 사이클", "actions": []}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    engine.global_loop_mode = "count"
    engine.global_loop_count = "1"
    engine._is_running_value = True
    cycle_calls = []
    engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
    engine._check_global_duration = lambda: None
    engine._sleep_with_check = lambda _seconds, _final: None
    engine._now = lambda: 0.0
    engine._complete_run = lambda _message: setattr(engine, "_is_running_value", False)

    engine._macro_loop()

    assert cycle_calls == [0]
    assert engine.global_loop_count == 1.0


def test_invalid_global_trigger_condition_references_are_skipped_before_execution():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.conditions = [{"name": "정상 조건"}]
    engine.global_sequence = [
        {"type": "trigger", "condition_index": None},
        {"type": "trigger", "condition_index": True},
        {"type": "trigger", "condition_index": 0.5},
        {"type": "trigger", "condition_index": float("inf")},
        {"type": "trigger", "condition_index": 99},
        {"type": "trigger", "condition_index": "0"},
    ]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine._is_running_value = True
    trigger_calls = []
    notices = []
    engine._execute_sequence_trigger = lambda item: trigger_calls.append(item)
    engine._check_global_duration = lambda: None
    engine._sleep_with_check = lambda _seconds, _final: None
    engine._now = lambda: 0.0
    engine._complete_run = lambda _message: setattr(engine, "_is_running_value", False)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._macro_loop()

    assert [item["condition_index"] for item in trigger_calls] == [0]
    assert len(notices) == 5
    assert all(item[0] == "전체 실행 트리거의 조건 번호가 잘못됐습니다"
               for item in notices)
