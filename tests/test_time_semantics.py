# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 시간 제한과 일시중지는 Windows 벽시계 변경에 흔들리지 않아야 한다."""


class _Clock:
    def __init__(self, wall=1000.0, mono=100.0):
        self.wall = wall
        self.mono = mono

    def time(self):
        return self.wall

    def monotonic(self):
        return self.mono


def _with_fake_clock(run):
    import macro_core

    clock = _Clock()
    real_time = macro_core.time.time
    real_monotonic = macro_core.time.monotonic
    macro_core.time.time = clock.time
    macro_core.time.monotonic = clock.monotonic
    try:
        run(macro_core, clock)
    finally:
        macro_core.time.time = real_time
        macro_core.time.monotonic = real_monotonic


def test_실행경과시간은_시스템시계가_바뀌어도_건너뛰지_않는다():
    def check(macro_core, clock):
        engine = macro_core.MacroEngine()
        started = engine._now()
        clock.wall += 60 * 60 * 24
        clock.mono += 4.0
        assert engine._now() - started == 4.0

    _with_fake_clock(check)


def test_일시중지시간은_monotonic_시계로만_정산한다():
    def check(macro_core, clock):
        engine = macro_core.MacroEngine()
        engine._is_running_value = True
        started = engine._now()

        assert engine.pause_macro() is True
        clock.wall -= 60 * 60
        clock.mono += 3.0
        assert engine._now() == started, "정지해 있는 동안 실행 시계가 흘렀다"

        assert engine.resume_macro() is True
        assert engine._pause_total == 3.0
        clock.mono += 2.0
        assert engine._now() - started == 2.0

    _with_fake_clock(check)


def test_전체시간제한은_벽시계점프가_아닌_실제경과시간만_본다():
    def check(macro_core, clock):
        engine = macro_core.MacroEngine()
        engine._is_running_value = True
        engine.global_loop_mode = "duration"
        engine.global_loop_duration = 10
        engine.global_loop_duration_unit = "s"
        engine._global_start_mono = engine._now()
        engine._check_variable_stall = lambda: None

        clock.wall += 60 * 60 * 24
        clock.mono += 9.0
        engine._check_global_duration()
        assert engine.is_running is True

        clock.mono += 2.0
        expired = False
        try:
            engine._check_global_duration()
        except macro_core.MacroTriggerException:
            expired = True
        assert expired is True
        assert engine.is_running is False

    _with_fake_clock(check)
