# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스텝 속성 창이 **말하는 대로** 엔진이 도는가.

속성 창(frontend/main.js describeStepTiming)은 대기·반복 설정을 문장과 실행 흐름으로 풀어 보여
준다. 그 문장들은 여기 적힌 엔진 동작을 근거로 한다 - 엔진이 바뀌어 이 시험이 깨지면 창의
문장도 같이 고쳐야 한다.

  - 한 회차 = 실행 → 대기. 대기는 실행 **뒤**이고, 마지막 실행 뒤에도 한 번 기다린다.
  - 시간 지정은 회차를 시작하기 **전에만** 본다. 진행 중인 회차(실행+대기)는 끝까지 간다.
  - 시간은 실행·대기를 포함한 경과 시간이고, 일시정지한 동안은 세지 않는다.
  - 수열·반복횟수는 스텝이 시작될 때마다 0부터 센다.
  - fx 수식 미리보기는 엔진과 같은 계산(expression_wait_seconds)을 쓴다.
"""
import macro_core
from macro_core import MacroEngine, expression_wait_seconds
from variable_expressions import VariableExpressionError


class _Clock:
    def __init__(self):
        self.t = 0.0


def _engine_with_fake_time(clock, log):
    engine = MacroEngine()
    engine.is_running = True
    engine.dry_run = False
    engine.use_antiban = False
    engine._log_and_notify = lambda *a, **k: None
    engine._check_global_duration = lambda: None
    engine._now = lambda: clock.t
    engine._resolve_action_coords = lambda action: []
    engine._resolve_background_context = lambda action: None
    engine._warn_if_input_blocked = lambda *a, **k: None

    def fake_notify(action):
        log.append(("실행", round(clock.t, 3)))
        clock.t += 0.2                     # 실행 자체에 0.2초 걸린다

    def fake_sleep(seconds, _antiban):
        log.append(("대기", round(seconds, 3)))
        clock.t += seconds

    engine._notify_action = fake_notify
    engine._sleep_with_check = fake_sleep
    return engine


def test_대기는_실행_뒤에_오고_마지막_실행_뒤에도_한번_기다린다():
    clock, log = _Clock(), []
    engine = _engine_with_fake_time(clock, log)
    engine._execute_single_action({"type": "notify", "interval": 1.0, "interval_unit": "s",
                                   "loop_mode": "count", "loop_count": 3})
    assert [kind for kind, _ in log] == ["실행", "대기"] * 3
    assert all(v == 1.0 for kind, v in log if kind == "대기")


def test_시간지정은_회차_시작_전에만_보고_진행중인_회차는_끝까지_간다():
    """60초가 아니라 짧게: 2초 동안, 실행 0.2초 + 대기 1.5초. 1회차 0초 시작, 2회차 1.7초 시작
    (아직 2초 전이라 시작한다), 2회차가 3.4초에 끝난다 - 설정보다 1.4초 길다. 3회차는 없다."""
    clock, log = _Clock(), []
    engine = _engine_with_fake_time(clock, log)
    engine._execute_single_action({"type": "notify", "interval": 1.5, "interval_unit": "s",
                                   "loop_mode": "duration", "loop_duration": 2, "loop_duration_unit": "s"})
    runs = [t for kind, t in log if kind == "실행"]
    assert runs == [0.0, 1.7]
    assert log[-1] == ("대기", 1.5)       # 시간이 지났어도 진행 중인 회차의 대기는 마친다
    assert round(clock.t, 3) == 3.4


def test_시간지정은_대기까지_포함한_경과시간이다():
    """실행 0.2초 + 대기 0.3초 = 회차당 0.5초. 1초 동안이면 2회(0, 0.5초 시작)가 돈다."""
    clock, log = _Clock(), []
    engine = _engine_with_fake_time(clock, log)
    engine._execute_single_action({"type": "notify", "interval": 0.3, "interval_unit": "s",
                                   "loop_mode": "duration", "loop_duration": 1, "loop_duration_unit": "s"})
    assert [t for kind, t in log if kind == "실행"] == [0.0, 0.5]


def test_일시정지한_시간은_경과시간에서_빠진다():
    engine = MacroEngine()
    engine._pause_total = 0.0
    engine.is_paused = False
    engine._paused_since_mono = None
    real = macro_core.time.monotonic
    try:
        macro_core.time.monotonic = lambda: 100.0
        start = engine._now()
        engine._pause_total = 40.0           # 40초 멈춰 있었다
        macro_core.time.monotonic = lambda: 150.0
        assert engine._now() - start == 10.0
    finally:
        macro_core.time.monotonic = real


def test_수열은_스텝이_시작될_때마다_처음부터_다시_센다():
    clock, log = _Clock(), []
    engine = _engine_with_fake_time(clock, log)
    step = {"type": "notify", "interval_mode": "sequence", "interval_unit": "s",
            "sequence_type": "arithmetic", "seq_start": 1.0, "seq_step": 0.5,
            "loop_mode": "count", "loop_count": 3}
    engine._execute_single_action(step)
    engine._execute_single_action(step)       # 사이클이 한 바퀴 더 돌아 같은 스텝에 다시 왔다
    waits = [v for kind, v in log if kind == "대기"]
    assert waits == [1.0, 1.5, 2.0, 1.0, 1.5, 2.0]


def test_등비수열의_배율은_단위를_곱하지_않는다():
    """예전에는 배율에도 단위를 곱해 밀리초에서는 0.002배, 분에서는 120배가 됐다.
    초 단위(곱하는 값 1)에서는 예전과 같다 - 기존 매크로 대부분이 여기에 해당한다."""
    engine = MacroEngine()
    engine._log_and_notify = lambda *a, **k: None
    base = {"interval_mode": "sequence", "sequence_type": "geometric", "seq_start": 100, "seq_step": 2}
    ms = [engine._calculate_action_wait_time({**base, "interval_unit": "ms"}, k) for k in range(3)]
    assert [round(x, 6) for x in ms] == [0.1, 0.2, 0.4]
    minutes = {**base, "seq_start": 1, "interval_unit": "m"}
    assert [engine._calculate_action_wait_time(minutes, k) for k in range(3)] == [60.0, 120.0, 240.0]
    secs = {**base, "seq_start": 1, "interval_unit": "s"}
    assert [engine._calculate_action_wait_time(secs, k) for k in range(3)] == [1.0, 2.0, 4.0]
    # 등차의 증가값은 시간이라 여전히 단위를 따른다.
    arith = {"interval_mode": "sequence", "sequence_type": "arithmetic", "seq_start": 1,
             "seq_step": 0.5, "interval_unit": "m"}
    assert [engine._calculate_action_wait_time(arith, k) for k in range(3)] == [60.0, 90.0, 120.0]


def test_수식_반복횟수는_0부터_세고_엔진과_같은_계산을_쓴다():
    assert expression_wait_seconds("반복횟수 + 1", {}, 0) == 1.0
    assert expression_wait_seconds("반복횟수 + 1", {}, 4) == 5.0
    assert expression_wait_seconds("${기본} * 2", {"기본": 1.5}, 0, "ms") == 0.003
    for bad in ("", "${없는변수} + 1", "-1"):
        try:
            expression_wait_seconds(bad, {}, 0)
        except VariableExpressionError:
            pass
        else:
            raise AssertionError(bad)

    engine = MacroEngine()
    engine._log_and_notify = lambda *a, **k: None
    engine.variables = {"기본": 2}
    step = {"interval_mode": "expr", "interval_expression": "${기본} * (반복횟수 + 1)",
            "interval_expr_unit": "s", "interval": 9, "interval_unit": "s"}
    assert [engine._calculate_action_wait_time(step, k) for k in range(3)] == [2.0, 4.0, 6.0]
    # 계산할 수 없으면 멈추지 않고 "계산 실패 시" 값(고정 대기)으로 물러난다.
    assert engine._calculate_action_wait_time({**step, "interval_expression": "${없음}"}, 0) == 9.0


def test_수식_미리보기는_설정_단계에서_오류와_앞_5회를_알려준다():
    import backend.server as srv
    previous = srv.engine
    srv.engine = MacroEngine()
    srv.engine.variables = {"대기시간": 1}
    try:
        ok = srv.preview_wait_expression(srv.WaitExpressionPreviewRequest(
            expression="min(${대기시간} * 2 ** 반복횟수, 10)", unit="s", runs=5))
        assert ok["status"] == "ok"
        assert [v["seconds"] for v in ok["values"]] == [1.0, 2.0, 4.0, 8.0, 10.0]

        typo = srv.preview_wait_expression(srv.WaitExpressionPreviewRequest(expression="${대기시긴} * 2"))
        assert typo["status"] == "ok" and not typo["values"][0]["ok"]
        assert "대기시긴" in typo["values"][0]["message"]

        syntax = srv.preview_wait_expression(srv.WaitExpressionPreviewRequest(expression="1 +* 2"))
        assert syntax["status"] == "error"
        empty = srv.preview_wait_expression(srv.WaitExpressionPreviewRequest(expression="  "))
        assert empty["status"] == "error"
        unsafe = srv.preview_wait_expression(srv.WaitExpressionPreviewRequest(expression="__import__('os')"))
        assert unsafe["status"] == "error"
    finally:
        srv.engine = previous


def test_스크립트로_내보낼_때도_등비_배율은_단위를_곱하지_않는다():
    import script_format
    step = {"interval_mode": "sequence", "sequence_type": "geometric",
            "seq_start": 1, "seq_step": 2, "interval_unit": "m"}
    line = script_format._format_wait_line(step, "")
    assert line == "wait sequence type=geometric start=60 step=2", line
