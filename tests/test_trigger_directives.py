# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""트리거 동작 목록이 세 곳에서 어긋나지 않는가.

`macro_core._apply_trigger_directive`는 if/elif 사슬이고 **else가 없다.** 모르는 값이
오면 조용히 "resume"으로 흘러간다 - 즉 "정지"라고 적어둔 트리거가 아무 일도 안 하고
지나간다. 실패 중에 가장 나쁜 종류다(막힌 줄 알았는데 안 막힘).

그래서 값이 들어오는 세 길이 같은 목록을 알아야 한다:
  - 화면: 고정된 선택 목록(index.html)
  - 스크립트(.ams): script_format._TRIGGER_DIRECTIVES가 검사
  - API 직접 호출(AI 에이전트): backend.server.TRIGGER_DIRECTIVES가 검사
"""
import io
import os
import re
import tempfile
import threading
import time

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    return io.open(os.path.join(ROOT, name), encoding="utf-8").read()


def _engine_directives():
    """엔진이 실제로 처리하는 값. 소스에서 직접 읽어 목록과 대조한다."""
    found = set(re.findall(r'directive == "([a-z_]+)"', _read("macro_core.py")))
    # resume은 아무것도 안 하는 기본값이라 비교문이 없다.
    return found | {"resume"}


def test_엔진과_서버가_같은_목록을_안다():
    import backend.server as server
    assert set(server.TRIGGER_DIRECTIVES) == _engine_directives(), (
        "서버가 아는 트리거 동작과 엔진이 처리하는 것이 다릅니다: "
        f"{set(server.TRIGGER_DIRECTIVES) ^ _engine_directives()}")


def test_스크립트도_같은_목록을_안다():
    import script_format
    assert script_format._TRIGGER_DIRECTIVES == _engine_directives(), (
        "스크립트가 받는 트리거 동작과 엔진이 처리하는 것이 다릅니다: "
        f"{script_format._TRIGGER_DIRECTIVES ^ _engine_directives()}")


def test_화면_선택지도_같은_목록이다():
    """화면에만 있는 선택지는 눌러도 아무 일이 안 일어난다."""
    html = _read("frontend/index.html")
    block = html[html.index('id="trigger-after"'):]
    block = block[:block.index("</select>")]
    shown = set(re.findall(r'value="([a-z_]+)"', block))
    assert shown == _engine_directives(), (
        f"화면 선택지와 엔진이 다릅니다: {shown ^ _engine_directives()}")


def test_모르는_동작은_서버가_거절한다():
    """엔진이 조용히 resume으로 흘리기 전에 여기서 막아야 한다."""
    server_src = _read("backend/server.py")
    assert "req.after_trigger not in TRIGGER_DIRECTIVES" in server_src, \
        "트리거 동작을 확인하지 않고 저장합니다."
    assert 'req.not_detected_action not in TRIGGER_DIRECTIVES + ("skip",)' in server_src, \
        "시간 초과 동작을 확인하지 않고 저장합니다."


def test_못_찾았을_때만_skip을_더_받는다():
    """skip은 '그냥 넘어가기'라 not_detected_action에만 뜻이 있다.
    after_trigger에 skip이 오면 엔진에서 조용히 resume이 된다."""
    import backend.server as server
    assert "skip" not in server.TRIGGER_DIRECTIVES, \
        "after_trigger가 skip을 받으면 엔진에서 조용히 resume이 됩니다."


def test_엔진에_else가_없다는_전제가_유지된다():
    """언젠가 else가 생기면 이 시험들의 근거가 달라진다 - 그때 다시 보라는 표시."""
    src = _read("macro_core.py")
    body = src[src.index("def _apply_trigger_directive"):]
    body = body[:body.index("def _execute_trigger_block")]
    assert 'directive == "stop"' in body
    # if/elif 사슬의 마지막에 else가 붙었는지만 본다.
    assert not re.search(r"\n        else:\n", body), (
        "_apply_trigger_directive에 else가 생겼습니다 - 모르는 값 처리 방식이 "
        "바뀌었을 수 있으니 이 파일의 전제를 다시 확인하세요.")


def test_잘못된_실행순서_변경은_무한상태를_만들지_않는다():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "1"}, {"name": "2"}]
    notices = []
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    invalid = [
        {"new_order": None},
        {"new_order": "없는값"},
        {"new_order": "1", "change_order_loop_mode": "wrong"},
        {"new_order": "1", "change_order_loop_mode": "count",
         "change_order_loop_val": float("inf")},
    ]
    for cfg in invalid:
        engine._apply_trigger_directive(cfg, "change_order")

    assert len(notices) == 4


def test_실행순서_변경은_유효한_사이클과_숫자문자열을_정규화한다():
    from macro_core import ChangeOrderException, MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "1"}, {"name": "2"}]

    try:
        engine._apply_trigger_directive({
            "new_order": "1-x-9-2",
            "change_order_loop_mode": "count",
            "change_order_loop_val": "2",
        }, "change_order")
    except ChangeOrderException as exc:
        assert exc.new_order == "1-2"
        assert exc.loop_mode == "count"
        assert exc.loop_val == 2.0
    else:
        raise AssertionError("유효한 실행 순서 변경이 제어 예외를 만들지 않았습니다.")


def test_트리거_참조번호는_손상값을_거부하고_숫자문자열은_허용한다():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.cycles = [{"name": "정상 사이클"}]
    engine.conditions = [{"name": "정상 조건"}]
    engine.actions = {}
    cycle_calls = []
    notices = []
    engine._execute_cycle_logic = lambda index: cycle_calls.append(index)
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    for value in (None, True, 0.5, float("inf"), 99):
        engine._execute_trigger_target({
            "target_type": "cycle", "target_index": value,
        })
    engine._execute_trigger_target({
        "target_type": "cycle", "target_index": "0",
    })

    assert cycle_calls == [0]
    assert len(notices) == 5
    assert engine._background_watch_names() == []

    engine.global_monitors = [
        {"cond_index": "0"},
        {"cond_index": float("inf")},
    ]
    assert engine._background_watch_names() == ["정상 조건", "조건"]

    engine._execute_sequence_trigger({"condition_index": float("inf")})
    engine._execute_trigger_block({"cond_index": float("inf")})
    assert [item[0] for item in notices[-2:]] == [
        "전체 실행 트리거의 조건 번호가 잘못됐습니다",
        "사이클 트리거의 조건 번호가 잘못됐습니다",
    ]


def test_트리거_시간제한은_음수와_비유한값을_거부한다():
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.conditions = [{"name": "조건", "cond_type": "image"}]
    engine.dry_run = False
    notices = []
    engine._log_and_notify = lambda context, exc, once_key=None: notices.append(
        (context, str(exc), once_key))

    assert engine._trigger_timeout_seconds(
        {"timeout": 0}, "오류", "zero") == 0.0
    assert engine._trigger_timeout_seconds(
        {"timeout": "1.5"}, "오류", "numeric") == 1.5
    assert engine._trigger_timeout_seconds(
        {"timeout": "500", "timeout_unit": "ms"}, "오류", "ms") == 0.5

    for value in (-1, "wrong", float("nan"), float("inf")):
        assert engine._trigger_timeout_seconds(
            {"timeout": value}, "시간 제한 오류", f"bad-{value}") is None

    engine._execute_sequence_trigger({
        "condition_index": 0, "timeout": float("inf"),
    })
    engine._execute_trigger_block({
        "cond_index": 0, "timeout": -1,
    })

    assert [item[0] for item in notices[-2:]] == [
        "전체 실행 트리거의 시간 제한이 잘못됐습니다",
        "사이클 트리거의 시간 제한이 잘못됐습니다",
    ]


def test_AI판단_조건도_설정한_시간제한뒤_다음단계로_넘어간다():
    """간단 워크플로는 agent_decision에도 timeout_seconds와 on_timeout을 저장한다.
    엔진이 AI 조건만 별도 분기로 먼저 보내면 연결이 끊긴 순간 제한을 무시하고 영원히 멈춘다."""
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.conditions = [{
        "name": "AI 확인", "cond_type": "agent",
        "agent_prompt": "완료됐나요?", "agent_choices": ["예", "아니오"],
    }]
    engine.dry_run = False
    engine.is_running = True
    checkpoints = []
    engine.agent_checkpoint_callback = lambda payload: checkpoints.append(payload)
    item = {
        "condition_index": 0,
        "timeout": 0.05,
        "timeout_unit": "s",
        "not_detected_action": "skip",
    }
    started = time.monotonic()
    worker = threading.Thread(target=engine._execute_sequence_trigger, args=(item,), daemon=True)
    worker.start()
    worker.join(0.4)
    elapsed = time.monotonic() - started
    finished_in_time = not worker.is_alive()
    if worker.is_alive():
        engine.is_running = False
        engine._agent_decision_event.set()
        worker.join(1)

    assert finished_in_time, f"0.05초 제한을 무시하고 {elapsed:.3f}초 넘게 AI 응답을 기다림"
    assert checkpoints and checkpoints[0]["checkpoint_id"] == "AI 확인"
    assert checkpoints[-1] is None, "시간 초과 뒤 공개 체크포인트를 닫지 않음"
