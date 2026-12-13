# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶ 전체 실행 순서가 **실제로 무언가를 하는지** 시작 단계에서 확인한다.

실행 루프(_macro_loop)는 순서의 항목마다 모양·종류·번호·반복 설정을 보고, 어긋나면
`continue`로 건너뛴다. 그래서 **항목이 전부 어긋나 있으면** 루프는 아무 일도 안 하면서
계속 돈다 — 화면엔 "실행 중"만 남고 클릭은 한 번도 안 나간다. 사용자는 원인을 알 수 없다.

시작 단계는 이미 "순서가 **비었으면** 막는다"를 하고 있었고, 그 옆 주석이 정확히 이
증상("화면엔 '실행 중'만 뜨고 사용자는 원인을 알 수 없다")을 막으려고 적혀 있었다.
그런데 순서에 항목은 있고 그 항목이 **없는 사이클을 가리키면** 그대로 통과시켰다
(실측: 사이클 5번·-1번 -> 1초 뒤에도 계속 돌고 클릭 0번, 콘솔 경고 21번).
손으로 고친 .json, AI가 쓴 워크플로, 사이클을 지운 뒤에 실제로 난다.

**판단은 두 곳이 같아야 한다** — 시작 단계의 `_sequence_item_problem`과 루프의 건너뛰기.
한쪽만 고치면 시작은 막는데 루프는 돌리거나 그 반대가 된다. 이 파일의 마지막 시험이
두 쪽을 실제로 맞대어 본다.

실제 입력은 내지 않는다.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from macro_core import MacroEngine


def _engine(sequence, mode="count"):
    말 = []
    engine = MacroEngine(update_status_callback=lambda m: 말.append(m))
    engine.actions = {"a": {"id": "a", "name": "클릭", "type": "single", "coords": [[1, 1]]}}
    engine.action_order = ["a"]
    # 사이클을 **둘** 둔다. 하나뿐이면 `cycle_index: True`(=1)가 어차피 범위 밖이라
    # "불리언 번호는 받지 않는다"는 규칙을 빼도 결과가 같아서 그 규칙을 못 지킨다(실측).
    engine.cycles = [
        {"name": "본문", "loop_mode": "once",
         "actions": [{"action_id": "a", "interval": 0, "interval_mode": "fixed"}]},
        {"name": "둘째", "loop_mode": "once",
         "actions": [{"action_id": "a", "interval": 0, "interval_mode": "fixed"}]},
    ]
    engine.conditions = [{"name": "조건", "cond_type": "variable", "var_name": "x",
                          "var_operator": "==", "var_value": 1}]
    engine.global_sequence = sequence
    engine.global_loop_mode = mode
    engine.global_loop_count = 1
    engine.hide_overlay = True
    돈것 = []
    engine._execute_single_action = lambda act: 돈것.append(act.get("name"))
    return engine, 말, 돈것


def _stop(engine):
    try:
        engine.stop_macro()
    except Exception:
        pass
    time.sleep(0.2)


# ── 시작 단계가 막는가 ─────────────────────────────────────────────────────
def test_없는_사이클만_가리키면_시작하지_않는다():
    """**실측으로 잡은 문제.** 시작은 됐는데 1초 뒤에도 계속 돌았고 클릭은 0번이었다."""
    for 번호 in (5, -1, 99):
        engine, 말, 돈것 = _engine([{"type": "cycle", "cycle_index": 번호}], mode="infinite")
        시작됨 = engine.start_macro()
        try:
            assert 시작됨 is False, f"{번호}번 사이클을 가리키는데 시작됐다"
            assert engine.is_running is False
            assert any("실행할 수 있는 항목이 없습니다" in m and str(번호) in m for m in 말), 말
        finally:
            _stop(engine)


def test_무엇이_잘못됐는지_짚어_준다():
    """"시작할 수 없습니다"만 띄우면 사용자는 어디를 고칠지 모른다."""
    engine, 말, _ = _engine([{"type": "cycle", "cycle_index": 7}])
    engine.start_macro()
    _stop(engine)
    안내 = [m for m in 말 if "실행할 수 있는 항목이 없습니다" in m]
    assert 안내 and "없는 사이클(7번)" in 안내[0] and "전체 실행 관리" in 안내[0], 말


def test_하나라도_도는_항목이_있으면_막지_않는다():
    """잘못된 항목이 섞여 있어도 도는 것이 하나라도 있으면 사용자가 원한 실행이다.
    통째로 막으면 멀쩡한 매크로가 사소한 찌꺼기 하나 때문에 영영 못 돈다."""
    engine, 말, 돈것 = _engine([
        {"type": "cycle", "cycle_index": 5},        # 없는 사이클
        {"type": "cycle", "cycle_index": 0},        # 멀쩡함
    ])
    시작됨 = engine.start_macro()
    try:
        assert 시작됨 is True, 말
        for _ in range(40):
            if not engine.is_running:
                break
            time.sleep(0.05)
        assert 돈것 == ["클릭"], (돈것, 말)
    finally:
        _stop(engine)


def test_순서가_비었을_때의_안내는_그대로다():
    """원래 있던 안내를 덮어쓰지 않는다 - 빈 순서는 "추가하세요"가 맞는 말이다."""
    engine, 말, _ = _engine([])
    assert engine.start_macro() is False
    _stop(engine)
    assert any("실행 순서에 사이클을 추가하세요" in m for m in 말), 말


# ── 판단 함수 하나하나 ───────────────────────────────────────────────────────
def test_판단_함수가_루프의_건너뛰기_조건을_모두_안다():
    engine, _, _ = _engine([])
    나쁜것 = {
        "모양": "이건 딕셔너리가 아니다",
        "종류": {"type": "무엇인지모름"},
        "없는 사이클": {"type": "cycle", "cycle_index": 3},
        "음수 사이클": {"type": "cycle", "cycle_index": -1},
        "불리언 번호": {"type": "cycle", "cycle_index": True},
        "소수 번호": {"type": "cycle", "cycle_index": 0.5},
        "반복 방식": {"type": "cycle", "cycle_index": 0, "loop_mode": "영원히"},
        "반복 횟수 0": {"type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 0},
        "반복 시간 음수": {"type": "cycle", "cycle_index": 0, "loop_mode": "duration",
                       "loop_duration": -3},
        "없는 조건": {"type": "trigger", "condition_index": 9},
    }
    for 설명, 항목 in 나쁜것.items():
        assert engine._sequence_item_problem(항목), f"{설명}: 문제를 못 알아봤다"

    좋은것 = [
        {"type": "cycle", "cycle_index": 0},
        {"type": "cycle", "cycle_index": "0"},     # 숫자 글자는 받는다(_reference_index와 같다)
        {"type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 3},
        {"type": "cycle", "cycle_index": 0, "loop_mode": "duration", "loop_duration": 5},
        {"type": "trigger", "condition_index": 0},
        {"type": "trigger", "condition_index": 0, "is_background": True},
    ]
    for 항목 in 좋은것:
        assert engine._sequence_item_problem(항목) is None, 항목


def test_시작_판단과_실제_루프가_같은_결론을_낸다():
    """**두 쪽을 실제로 맞대어 본다.** 판단 함수가 "실행 가능"이라고 한 항목은 루프가
    정말로 그 사이클을 돌려야 하고, "문제 있음"이라고 한 항목은 루프가 건너뛰어야 한다.
    한쪽만 고치면 여기서 걸린다."""
    확인할것 = [
        {"type": "cycle", "cycle_index": 0},
        {"type": "cycle", "cycle_index": 3},
        {"type": "cycle", "cycle_index": True},
        {"type": "cycle", "cycle_index": 0, "loop_mode": "영원히"},
        {"type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 0},
    ]
    for 항목 in 확인할것:
        engine, 말, 돈것 = _engine([항목, {"type": "cycle", "cycle_index": 0}])
        판단 = engine._sequence_item_problem(항목)
        # 멀쩡한 항목을 하나 뒤에 붙여 시작 단계를 통과시키고, 루프가 앞 항목을
        # 몇 번 돌렸는지로 루프의 판단을 읽는다.
        assert engine.start_macro() is True, 말
        try:
            for _ in range(60):
                if not engine.is_running:
                    break
                time.sleep(0.05)
        finally:
            _stop(engine)
        루프가_돌린_횟수 = len(돈것)
        if 판단 is None:
            assert 루프가_돌린_횟수 == 2, (항목, 판단, 돈것)
        else:
            assert 루프가_돌린_횟수 == 1, (항목, 판단, 돈것)
