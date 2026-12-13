# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔁 '사라지면 성공' 재시도가 거꾸로 판정하던 문제.

예전 구조: `_wait_for_retry_success`는 "조건이 **나타나면** True"만 답하고, 부르는 쪽이
`if expect_gone: ok = not ok`로 뒤집었다. 그러면 사라지길 기다리는 경우가 정확히 거꾸로
판정된다 - 조건이 보이는 순간 True가 돌아오고, 뒤집혀서 "실패"가 되기 때문이다.

도움말의 예시가 바로 그 경우였다: **"로딩중"이 사라지면 성공.** 버튼을 누르면 로딩이
잠깐 뜨는 것이 정상인데, 그 순간을 실패로 보고 버튼을 다시 눌렀다(실측 3회). 주문·전송
같은 액션이면 여러 번 실행되는 사고가 된다.
"""
import os
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

from macro_core import MacroEngine

RETRY_MAX = 3


def _run(detections, expect):
    """detections: 확인할 때마다 조건이 감지되는지. 반환: (액션 실행 횟수, 알림들)."""
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine.conditions = [{"cond_type": "variable", "name": "로딩중"}]
    engine._capture_for_conditions = lambda *a, **k: (None, "", (0, 0))
    engine._check_global_duration = lambda: None
    engine._interruptible_poll_sleep = lambda d: None
    engine._next_poll_delay = lambda c, default=None: 0
    runs = []
    engine._execute_single_action = lambda a: runs.append(1)
    seq = iter(detections)
    engine._evaluate_single_condition = lambda *a, **k: next(seq, False)
    ticks = iter([i * 0.2 for i in range(600)])
    engine._now = lambda: next(ticks, 99999.0)
    engine._run_action_with_retry({
        "name": "버튼 누르기", "retry_enabled": True, "retry_cond_index": 0,
        "retry_expect": expect, "retry_timeout": 2.0, "retry_max": RETRY_MAX,
    })
    return len(runs), notices


def test_로딩이_잠깐_떴다_사라지면_성공이다():
    """도움말이 드는 바로 그 예시. 고치기 전에는 3번 눌렀다."""
    runs, notices = _run([True, True, False, False, False], "disappear")
    assert runs == 1, f"정상인데 {runs}번 실행했다 - 주문·전송이면 여러 번 하는 사고다"
    assert not any("확인 실패" in n for n in notices), notices


def test_로딩이_아예_안_떠도_성공이다():
    """더 빠른 정상 동작. 확인하는 순간 이미 원하는 상태면 성공이 맞다."""
    runs, _ = _run([False, False, False], "disappear")
    assert runs == 1, runs


def test_이미_사라진_상태면_기다리지_않는다():
    """뒤집는 방식일 때는 '없음'을 확인하려고 제한 시간을 끝까지 썼다."""
    engine = MacroEngine(update_status_callback=lambda m: None)
    engine.is_running = True
    engine._capture_for_conditions = lambda *a, **k: (None, "", (0, 0))
    engine._check_global_duration = lambda: None
    engine._interruptible_poll_sleep = lambda d: None
    engine._next_poll_delay = lambda c, default=None: 0
    engine._evaluate_single_condition = lambda *a, **k: False
    polls = []
    ticks = iter([i * 0.2 for i in range(600)])
    engine._now = lambda: (polls.append(1), next(ticks, 99999.0))[1]
    assert engine._wait_for_retry_success({"cond_type": "variable"}, 10.0, expect_gone=True) is True
    assert len(polls) <= 3, f"첫 확인에 끝나야 하는데 {len(polls)}번 봤다"


def test_나타나면_성공은_그대로_동작한다():
    runs, _ = _run([False, False, True, True], "appear")
    assert runs == 1, runs


def test_끝내_안_사라지면_재시도한다():
    """고친 것이 '무조건 성공'이 되면 안 된다 - 진짜 실패는 여전히 잡아야 한다."""
    runs, notices = _run([True] * 200, "disappear")
    assert runs == RETRY_MAX + 1, f"처음 1회 + 재시도 {RETRY_MAX}회여야 하는데 {runs}회"
    assert any("안 사라짐" in n for n in notices), notices


def test_끝내_안_나타나면_재시도한다():
    runs, notices = _run([False] * 200, "appear")
    assert runs == RETRY_MAX + 1, runs
    assert any("안 나타남" in n for n in notices), notices


def test_뒤집는_방식으로_돌아가지_않는다():
    """`ok = not ok`가 되살아나면 같은 고장이 그대로 돌아온다."""
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(MacroEngine._run_action_with_retry))
    assert "ok = not ok" not in src, "성공 판정을 다시 뒤집고 있습니다."
    assert "expect_gone)" in src, "기다림에 무엇을 기다리는지 넘기지 않습니다."
