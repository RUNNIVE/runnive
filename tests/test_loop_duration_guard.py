# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""전체 실행 시간이 0이나 음수면 매크로가 **시작하자마자 멈춘다**.

경과 시간이 이미 그 값을 넘기 때문이다. 그런데 화면에는 "시간 지정"이라고 떠 있고,
멈추면서 하는 말은 "설정한 전체 실행 시간에 도달"이라 더 헷갈린다. 사용자가 원인을
찾을 단서가 없다.

화면 입력칸은 이제 0을 안 보내지만, 스크립트 모드·AI 에이전트·예전에 저장해 둔 파일은
그 칸을 거치지 않는다. 값이 실제로 저장되는 자리에서 막는다(_loop_count_or_1과 같은 이유).
"""
import os
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

import backend.server as server


def test_0이나_음수는_기본값으로_되돌린다():
    for bad in (0, 0.0, -1, -30.5):
        got = server._loop_duration_or_default(bad)
        assert got == 60.0, f"{bad!r} -> {got!r}"


def test_숫자가_아니면_기본값으로_되돌린다():
    for bad in (None, "", "삼십분", [], {}):
        assert server._loop_duration_or_default(bad) == 60.0, bad


def test_제대로_된_값은_그대로_둔다():
    for good in (0.5, 1, 30, 60.0, 3600):
        assert server._loop_duration_or_default(good) == float(good), good


def test_글자로_적힌_숫자도_받아준다():
    """스크립트나 에이전트 payload는 손으로 적는다 - "30"이 문자열로 올 수 있다."""
    assert server._loop_duration_or_default("30") == 30.0


def test_0초짜리_실행은_시작하자마자_멈춘다():
    """왜 막아야 하는지를 엔진 쪽에서 못박는다. 이 시험이 깨지면 위 기본값은 의미가 없다."""
    import macro_core
    from macro_core import MacroEngine

    def _run_with(duration):
        notices = []
        engine = MacroEngine(update_status_callback=notices.append)
        engine.is_running = True
        engine.global_loop_mode = "duration"
        engine.global_loop_duration = duration
        engine.global_loop_duration_unit = "s"
        engine._global_start_mono = engine._now()
        engine._wait_while_paused = lambda *a, **k: None
        engine._check_variable_stall = lambda *a, **k: None
        engine._complete_run = lambda message: notices.append(message)
        stopped = False
        try:
            engine._check_global_duration()
        except macro_core.MacroTriggerException:
            stopped = True
        return stopped, notices

    stopped, notices = _run_with(0.0)
    assert stopped, "0초로 두면 시작하자마자 정지한다 - 그래서 0을 저장하면 안 된다"
    assert any("시간" in n for n in notices), notices

    stopped, _ = _run_with(-30.0)
    assert stopped, "음수도 마찬가지다"

    stopped, _ = _run_with(600.0)
    assert not stopped, "제대로 된 값인데 곧바로 정지했다"
