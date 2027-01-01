# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실패했을 때 엔진이 이미 알고 있던 것을 사람이 읽을 수 있게 남기는지."""

import macro_core


def _engine():
    engine = macro_core.MacroEngine()
    reported = []
    engine.failure_callback = reported.append
    engine.execution_status = {"cycle_name": "로그인", "cycle_index": 0}
    engine._current_step_index = 6
    return engine, reported


def test_찾지_못한_대상은_요구유사도와_최고탐지값을_함께_남긴다():
    """'못 찾았습니다'만으로는 임계값을 낮출지 이미지를 다시 찍을지 알 수 없다.
    matchTemplate이 이미 계산한 최고 유사도를 버리지 않고 같이 보여준다."""
    engine, reported = _engine()
    engine._last_find_diag = {
        "대상": "이미지", "요구 유사도": 90.0, "최고 탐지 유사도": 46.2, "검색 범위": "화면 전체",
    }
    failure = engine._record_failure(
        "target_not_found", "저장된 대상을 현재 화면에서 찾지 못했습니다.",
        detail=engine._last_find_diag, outcome="매크로 정지",
        action={"name": "로그인 버튼 찾기", "type": "find_click"})

    assert failure["action_name"] == "로그인 버튼 찾기"
    assert failure["action_index"] == 6
    assert failure["cycle_name"] == "로그인"
    assert failure["what"] == "화면에서 대상을 찾아 클릭"
    assert failure["detail"]["요구 유사도"] == 90.0
    assert failure["detail"]["최고 탐지 유사도"] == 46.2
    assert failure["outcome"] == "매크로 정지"
    assert engine.last_failure is failure
    assert reported == [failure], "화면으로 밀어주지 않았다"


def test_실패요약은_현재_스텝을_모르면_비워두고_지어내지_않는다():
    """없는 정보를 만들어내면 사용자는 엉뚱한 액션을 고치게 된다."""
    engine = macro_core.MacroEngine()
    failure = engine._record_failure("action_error", "오류가 났습니다.")
    assert failure["action_name"] == ""
    assert failure["action_index"] is None
    assert failure["cycle_name"] is None
    assert failure["detail"] == {}


def test_실패요약의_경과시간은_실행용_단조시계로_계산한다():
    """화면용 벽시계에서 단조 시각을 빼면 정상 실행 중 실패도 항상 0초가 된다.
    _now는 일시중지 시간을 이미 뺀 값이므로 여기서 한 번 더 빼서도 안 된다."""
    engine, _ = _engine()
    engine.global_start_time = 1_700_000_000.0
    engine._global_start_mono = 100.0
    engine._pause_total = 7.0
    engine._now = lambda: 112.5

    failure = engine._record_failure("action_error", "오류")

    assert failure["elapsed_seconds"] == 12.5, failure


def test_새_실행을_시작하면_지난_실패요약이_지워진다():
    """안 지우면 방금 시작한 실행 화면에 어제 실패가 붙어 있어서 방금 실패한 것처럼 보인다."""
    engine, reported = _engine()
    engine._record_failure("action_error", "오류", action={"name": "A", "type": "single"})
    assert engine.last_failure is not None

    engine.actions, engine.cycles = {}, []
    engine.start_macro()          # 돌릴 것이 없으므로 곧바로 끝난다
    assert engine.last_failure is None
    assert reported[-1] is None, "화면에 '실패 없음'을 알리지 않았다"


def test_실패요약은_기술정보를_상세로_밀어두고_본문에는_요약만_둔다():
    """traceback을 기본 화면에 그대로 노출하면 사용자가 할 수 있는 게 없다."""
    engine, _ = _engine()
    failure = engine._record_failure(
        "action_error", "액션을 실행하는 중 오류가 나서 매크로가 정지했습니다.",
        detail={"내부 오류": "IndexError: list index out of range",
                "기술 정보": "Traceback (most recent call last): ..."},
        outcome="매크로 정지", action={"name": "결과 복사", "type": "key_down"})

    assert "Traceback" not in failure["why"]
    assert failure["why"] == "액션을 실행하는 중 오류가 나서 매크로가 정지했습니다."
    assert "기술 정보" in failure["detail"]


def test_실패요약은_액션_딕셔너리를_건드리지_않는다():
    """실행 중 붙인 표시가 저장 파일로 새어 나가면 안 된다."""
    engine, _ = _engine()
    action = {"name": "클릭", "type": "single"}
    before = dict(action)
    engine._record_failure("action_error", "오류", action=action)
    assert action == before


def test_실패요약_전송이_실패해도_실행이_무너지지_않는다():
    """화면이 없거나 WebSocket이 끊겨도 매크로 실행은 계속돼야 한다."""
    engine = macro_core.MacroEngine()

    def _broken(_failure):
        raise RuntimeError("소켓 없음")

    engine.failure_callback = _broken
    failure = engine._record_failure("action_error", "오류")
    assert failure is not None and engine.last_failure is failure


# ── 실제 실행 경로를 그대로 태워서 확인한다 ──────────────────────────────────
# 헬퍼만 검사하면 "엔진이 진짜 저 지점에서 부르는지"는 증명되지 않는다.
# 실제 마우스·키보드 입력과 화면 캡처는 발생하지 않게 막고 돌린다.

def _run_engine(actions, **engine_attrs):
    engine = macro_core.MacroEngine(update_status_callback=lambda _m: None)
    engine.actions = {a["id"]: a for a in actions}
    engine.action_order = [a["id"] for a in actions]
    engine.cycles = [{
        "name": "확인 사이클",
        "actions": [{"action_id": a["id"], "interval": 0} for a in actions],
        "loop_mode": "once",
    }]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0, "interval": 0,
                              "loop_mode": "once", "loop_count": 1}]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine.use_antiban = False
    for key, value in engine_attrs.items():
        setattr(engine, key, value)
    assert engine.start_macro() is True
    engine.macro_thread.join(timeout=5)
    assert not engine.macro_thread.is_alive(), "실행 스레드가 끝나지 않았다"
    return engine


def test_찾아클릭이_대상을_못_찾으면_실행중에_실패요약이_남는다():
    """엔진이 실제로 그 지점에서 실패를 기록하는지. 화면 캡처는 하지 않는다."""
    action = {"id": "fc", "name": "로그인 버튼 찾기", "type": "find_click",
              "target_type": "image", "not_found_action": "stop", "coords": []}
    engine = _run_engine(
        [action],
        # 화면을 건드리지 않고 "못 찾았다"만 돌려준다.
        _find_all_matches=lambda _a: [],
    )
    engine._last_find_diag = None

    failure = engine.last_failure
    assert failure is not None, "실행 경로에서 실패가 기록되지 않았다"
    assert failure["kind"] == "target_not_found"
    assert failure["action_name"] == "로그인 버튼 찾기"
    assert failure["action_index"] == 0
    assert failure["cycle_name"] == "확인 사이클"
    assert failure["outcome"] == "매크로 정지"
    assert failure["what"] == "화면에서 대상을 찾아 클릭"


def test_액션_실행중_오류는_요약으로_남고_예외원문은_상세에만_둔다():
    """파이썬 예외 원문이 기본 화면에 그대로 뜨면 사용자가 할 수 있는 게 없다."""
    action = {"id": "k", "name": "결과 복사", "type": "key_down", "coords": []}

    def _boom(_current):
        raise IndexError("list index out of range")

    engine = _run_engine([action], _execute_single_action=_boom)

    failure = engine.last_failure
    assert failure is not None, "실행 중 오류가 실패 요약으로 남지 않았다"
    assert failure["kind"] == "action_error"
    assert failure["action_name"] == "결과 복사"
    assert "IndexError" not in failure["why"], "예외 원문이 요약 문장에 섞였다"
    assert "IndexError" in failure["detail"]["내부 오류"]
    assert "Traceback" in failure["detail"]["기술 정보"]
