# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
def test_invalid_action_loop_settings_fall_back_to_once():
    from macro_core import MacroEngine

    invalid = [
        {"loop_mode": "wrong"},
        {"loop_mode": "count", "loop_count": "wrong"},
        {"loop_mode": "count", "loop_count": 0},
        {"loop_mode": "count", "loop_count": -1},
        {"loop_mode": "count", "loop_count": 1.5},
        {"loop_mode": "count", "loop_count": True},
        {"loop_mode": "count", "loop_count": float("inf")},
        {"loop_mode": "duration", "loop_duration": "wrong"},
        {"loop_mode": "duration", "loop_duration": 0},
        {"loop_mode": "duration", "loop_duration": float("nan")},
        {"loop_mode": "duration", "loop_duration": float("inf")},
    ]

    for action in invalid:
        engine = MacroEngine()
        notices = []
        engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
            (context, str(exc), once_key))

        assert engine._action_loop_settings(action) == ("once", 1, 0.0)
        assert notices, action


def test_numeric_string_action_loop_settings_remain_valid():
    from macro_core import MacroEngine

    engine = MacroEngine()
    assert engine._action_loop_settings({
        "loop_mode": "count", "loop_count": "3",
    }) == ("count", 3, 0.0)
    assert engine._action_loop_settings({
        "loop_mode": "duration", "loop_duration": "500",
        "loop_duration_unit": "ms",
    }) == ("duration", 1, 0.5)


def test_dry_run_uses_same_action_loop_validation_as_real_run():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.is_running = True
    engine.dry_run = True
    emitted = []
    notices = []
    engine._dry_run_tick = lambda: True
    engine._emit_dry_run = lambda kind, message: emitted.append((kind, message))
    engine._sleep_with_check = lambda _seconds, _final: None
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    engine._dry_run_simulate_action({
        "type": "notify", "message": "테스트", "loop_mode": "wrong",
    })

    # 리허설 기록 맨 앞의 "대기는 기다리지 않습니다" 안내(한 번)는 액션 줄이 아니다
    steps = [m for _kind, m in emitted if not m.startswith("⏱ 뒤에 N초 대기는")]
    assert len(steps) == 1
    assert notices and "한 번만 실행" in notices[0][0]


def test_리허설_안전상한은_일반로그가_아니라_중단사건으로_알린다():
    """시간 반복을 전부 흉내 낼 수 없어 안전 상한에서 잘렸다면, 외부 실행기는
    정상 로그와 구분해 완료가 아닌 중단으로 기록할 수 있어야 한다."""
    import macro_core
    from macro_core import MacroEngine

    original_limit = macro_core.DRY_RUN_MAX_STEPS
    macro_core.DRY_RUN_MAX_STEPS = 1
    try:
        engine = MacroEngine()
        engine.is_running = True
        engine.dry_run = True
        engine.dry_run_step_count = 0
        emitted = []
        engine._emit_dry_run = lambda kind, message: emitted.append((kind, message))
        engine._sleep_with_check = lambda _seconds, _final: None

        engine._dry_run_simulate_action({
            "type": "notify", "message": "테스트",
            "loop_mode": "duration", "loop_duration": 60,
            "loop_duration_unit": "s",
        })
    finally:
        macro_core.DRY_RUN_MAX_STEPS = original_limit

    assert emitted[-1][0] == "limit", emitted
    assert "최대 1단계" in emitted[-1][1]
