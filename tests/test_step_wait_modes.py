# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스텝에 건 대기 설정이 **실행할 때 진짜로 쓰이는가**.

대기 설정(고정·랜덤·수열·fx 수식)은 사이클 **스텝**에 저장되는데, 계산하는 함수는
**액션**에서 읽는다. 그 사이를 실행 직전에 옮겨 주는 코드가 한 줄이라도 빠지면 그 설정은
조용히 기본값으로 떨어진다 - 수열 대기가 매번 0초가 되거나, fx 수식이 매번 고정 대기로
물러나는 식이다. 둘 다 화면에는 아무 표시가 없다(예전에 실제로 그랬고, 버려질 뻔한
worktree 커밋에서 겨우 발견됐다).

여기 시험은 **옮겨 주는 목록**을 지킨다. 새 대기 설정이 생기면 여기도 같이 늘어나야 한다.
"""
import macro_core
from macro_core import MacroEngine


def _engine(**variables):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine._log_and_notify = lambda *a, **k: None
    engine.variables = dict(variables)
    return engine


def _스텝(aid, **extra):
    step = {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }
    step.update(extra)
    return step


def _실행용_액션(engine, step):
    """실행 경로가 스텝에서 액션으로 옮기는 칸들을 그대로 옮긴다.

    옮기는 코드 자체(_execute_cycle_logic_body)는 사이클을 돌려야 해서 여기서 직접 못 부른다.
    대신 **옮겨야 하는 칸 목록**을 여기 적어 두고, 아래 시험이 그 목록이 실제 코드와
    같은지 확인한다."""
    act = dict(engine.actions[step["action_id"]])
    for field, default in _옮기는_칸:
        act[field] = step.get(field, default)
    return act


_옮기는_칸 = [
    ("interval", 1.0), ("interval_unit", "s"), ("interval_mode", "fixed"),
    ("interval_min", 0.5), ("interval_max", 2.0),
    ("interval_min_unit", "s"), ("interval_max_unit", "s"),
    ("loop_mode", "count"), ("loop_count", 1),
    ("loop_duration", 60.0), ("loop_duration_unit", "s"),
    ("sequence_type", "arithmetic"), ("seq_start", 0.0), ("seq_step", 0.0),
    ("seq_custom", ""), ("interval_expression", ""), ("interval_expr_unit", None),
]


def test_옮기는_칸_목록이_실제_코드와_같다():
    """이 시험의 전제. 코드가 칸을 하나 더 옮기기 시작했는데 여기가 모르면, 아래 시험들이
    실제와 다른 것을 재게 된다."""
    import inspect
    src = inspect.getsource(MacroEngine._execute_cycle_logic_body)
    시작 = src.index('act = dict(self.actions[aid])')
    끝 = src.index('current_actions.append(act)', 시작)
    본문 = src[시작:끝]
    for field, _default in _옮기는_칸:
        assert f'act["{field}"]' in 본문, (
            f"'{field}'를 이 시험은 이동한다고 아는데 실제 코드는 안 이동합니다")


# ── 대기 방식마다 ────────────────────────────────────────────────────────
def test_고정_대기는_적은_그대로다():
    engine = _engine()
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(aid, interval=2.5, interval_unit="s"))
    assert engine._calculate_action_wait_time(act, 0) == 2.5


def test_고정_대기의_단위가_통한다():
    engine = _engine()
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(aid, interval=2.0, interval_unit="m"))
    assert engine._calculate_action_wait_time(act, 0) == 120.0


def test_수열_대기가_회차마다_늘어난다():
    """옛날에 이 칸들이 안 옮겨져서 수열 대기가 매번 0초였다."""
    engine = _engine()
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(
        aid, interval_mode="sequence", sequence_type="arithmetic",
        seq_start=2.0, seq_step=0.5))
    assert [engine._calculate_action_wait_time(act, i) for i in range(4)] == [
        2.0, 2.5, 3.0, 3.5]


def test_사용자_지정_수열은_돌아가며_쓴다():
    engine = _engine()
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(
        aid, interval_mode="sequence", sequence_type="custom", seq_custom="1, 2, 5"))
    assert [engine._calculate_action_wait_time(act, i) for i in range(4)] == [
        1.0, 2.0, 5.0, 1.0]


def test_수식_대기가_변수를_읽어_계산한다():
    engine = _engine(지연=3)
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(
        aid, interval_mode="expr", interval_expression="${지연} * 2",
        interval_expr_unit="s"))
    assert engine._calculate_action_wait_time(act, 0) == 6.0


def test_수식_단위는_고정_대기_단위와_따로_간다():
    """한 칸을 나눠 쓰면 fx를 '분'으로 두는 순간 물러날 고정 대기 3초가 3분이 된다."""
    engine = _engine(지연=3)
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(
        aid, interval=3.0, interval_unit="s", interval_mode="expr",
        interval_expression="2", interval_expr_unit="m"))
    assert engine._calculate_action_wait_time(act, 0) == 120.0


def test_랜덤_대기는_적은_범위_안에서_나온다():
    engine = _engine()
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(
        aid, interval_mode="random", interval_min=1.0, interval_max=2.0))
    값들 = [engine._calculate_action_wait_time(act, i) for i in range(50)]
    assert all(1.0 <= v <= 2.0 for v in 값들), 값들


def test_잘못된_설정은_고정_대기로_물러난다():
    """수식 오타 하나로 매크로 전체가 죽으면 안 된다."""
    engine = _engine()
    aid = engine._create_action_entry("single", [(1, 2)])
    act = _실행용_액션(engine, _스텝(
        aid, interval=1.5, interval_mode="expr", interval_expression="((("))
    assert engine._calculate_action_wait_time(act, 0) == 1.5

    act2 = _실행용_액션(engine, _스텝(
        aid, interval=1.5, interval_mode="sequence", sequence_type="없는방식"))
    assert engine._calculate_action_wait_time(act2, 0) == 1.5
