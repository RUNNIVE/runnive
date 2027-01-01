# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""리허설이 혼자 한쪽 길만 가지 않고, 대기와 창 확인을 기록에 보인다 (처음 쓰는 사람 시험 r3a#34·r3b#23·r4#17).

리허설은 화면 읽기·변수에 값 저장·파일 세기·명령을 실제로 하지 않는다. 그 결과 변수로 갈라지는 곳을 옛 값으로 혼자 정하면
'파일이 있는 날'의 길을 리허설로 볼 방법이 없었다 - 이미지·글자 조건처럼 묻는다. 지키는 것:
  - 리허설이 건너뛴 단계가 채우는 변수의 조건은 묻고, 답한 쪽 길로 간다(예 = 감지, 아니오 = 미감지 쪽 동작)
  - 리허설이 실제로 계산하는 변수(변수 조작 단계 등)는 묻지 않고 진짜 값으로 판단한다
  - 전체 반복 둘째 바퀴부터는 질문에 몇 바퀴째인지 붙는다
  - 스텝 뒤 대기, 사이클 뒤 대기, '창 안에서'(창 바인딩)가 기록에 나온다. 대기는 실제로 기다리지 않는다
"""
import threading
import time

import macro_core
from macro_core import MacroEngine


def _engine(monkeypatch):
    events = []
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.dry_run_event_callback = events.append
    engine.dry_run = True
    engine.is_running = True
    engine._rehearsal_unfilled = set()
    engine._rehearsal_stale_noted = set()
    engine._rehearsal_wait_noted = False
    engine._rehearsal_binding_noted = set()
    engine.variables = {"파일수": 0, "횟수": 0}
    monkeypatch.setattr(macro_core, "DRY_RUN_STEP_DELAY", 0.0)
    return engine, events


def _answer_when_asked(engine, events, answer):
    """질문이 나오면 답한다(화면의 예/아니오 단추 자리)."""
    def run():
        deadline = time.time() + 5
        while time.time() < deadline:
            if any(e.get("kind") == "question" for e in events):
                engine.dry_run_answer = answer
                return
            time.sleep(0.01)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def _messages(events, kind="log"):
    return [e["message"] for e in events if e.get("kind") == kind]


COND = {"cond_type": "variable", "name": "보고서 없음", "var_name": "파일수", "var_operator": "==", "var_value": 0}
COUNT_FILES = {"type": "file_op", "name": "파일 세기", "op": "list", "path": "C:/보고서", "var_name": "파일수", "interval": 0}


def _directives(engine):
    seen = []
    engine._apply_trigger_directive = lambda cfg, directive, **_k: seen.append(directive)
    return seen


def test_건너뛴_단계가_채우는_변수의_갈림은_묻고_답한_쪽으로_간다(monkeypatch):
    for answer, expected in ((True, ["stop"]), (False, ["restart"])):
        engine, events = _engine(monkeypatch)
        seen = _directives(engine)
        engine._dry_run_simulate_action(dict(COUNT_FILES))
        waiter = _answer_when_asked(engine, events, answer)
        engine._dry_run_check_trigger(COND, {"after_trigger": "stop", "not_detected_action": "restart", "timeout": 5})
        waiter.join(timeout=5)
        questions = _messages(events, "question")
        assert len(questions) == 1, events
        assert "파일수 == 0" in questions[0] and "리허설이 건너뛴 액션이 채웁니다" in questions[0] and "현재 값: 0" in questions[0]
        assert seen == expected, f"답 {answer}: {seen}"
        assert any(("감지됨(가정)" if answer else "미감지(가정)") in m for m in _messages(events))


def test_지금_값으로는_맞는_조건도_아니오라고_답하면_다른_길로_간다(monkeypatch):
    """파일수가 0인 채로 남아 있어도(옛 값) '파일이 있는 날'을 볼 수 있어야 한다 - 이게 r3a#34가 못 하던 일."""
    engine, events = _engine(monkeypatch)
    seen = _directives(engine)
    engine._dry_run_simulate_action(dict(COUNT_FILES))
    assert engine._evaluate_single_condition(COND, None, "") is True       # 옛 값으로는 '맞음'
    waiter = _answer_when_asked(engine, events, False)
    engine._dry_run_check_trigger(COND, {"after_trigger": "stop", "not_detected_action": "skip"})
    waiter.join(timeout=5)
    assert seen == [], "아니오라고 했는데 '맞으면' 쪽 동작을 했다"


def test_리허설이_실제로_아는_변수는_묻지_않는다(monkeypatch):
    engine, events = _engine(monkeypatch)
    seen = _directives(engine)
    engine.variables["횟수"] = 3
    cond = {"cond_type": "variable", "name": "세 번 됨", "var_name": "횟수", "var_operator": ">=", "var_value": 3}
    engine._dry_run_check_trigger(cond, {"after_trigger": "stop"})
    assert _messages(events, "question") == [] and seen == ["stop"]


def test_질문_도중에_멈추면_어느_쪽_동작도_하지_않는다(monkeypatch):
    engine, events = _engine(monkeypatch)
    seen = _directives(engine)
    engine._dry_run_simulate_action(dict(COUNT_FILES))
    threading.Timer(0.2, lambda: setattr(engine, "is_running", False)).start()
    engine._dry_run_check_trigger(COND, {"after_trigger": "stop", "not_detected_action": "restart"})
    assert seen == []


def test_둘째_바퀴부터는_질문에_몇_바퀴째인지_붙는다(monkeypatch):
    engine, events = _engine(monkeypatch)
    _directives(engine)
    image = {"cond_type": "image", "name": "버튼 보임", "images": []}
    for lap in (0, 1):
        engine.current_global_run_count = lap
        events.clear()
        waiter = _answer_when_asked(engine, events, True)
        engine._dry_run_check_trigger(image, {})
        waiter.join(timeout=5)
        question = _messages(events, "question")[0]
        assert question.startswith("[전체 반복 2회차] ") if lap else not question.startswith("["), question


def test_스텝_뒤_대기가_줄에_나오고_실제로_기다리지는_않는다(monkeypatch):
    engine, events = _engine(monkeypatch)
    slept = []
    engine._sleep_with_check = lambda seconds, _final: slept.append(seconds)
    click = {"type": "single", "name": "누르기", "coords": [[10, 10]]}
    engine._dry_run_simulate_action(dict(click, interval=2, interval_unit="s"))
    engine._dry_run_simulate_action(dict(click, interval=500, interval_unit="ms"))
    engine._dry_run_simulate_action(dict(click, interval_mode="random", interval_min=1, interval_max=3))
    engine._dry_run_simulate_action(dict(click, interval=0))
    logs = _messages(events)
    assert sum("대기하지 않고 바로 진행합니다" in m for m in logs) == 1, "대기를 건너뛴다는 안내는 한 번만"
    lines = [m for m in logs if "누르기" in m]
    assert lines[0].endswith("⏱ 뒤에 2초 대기") and lines[1].endswith("⏱ 뒤에 0.5초 대기")
    assert lines[2].endswith("⏱ 뒤에 1~3초 무작위 대기") and "⏱" not in lines[3]
    assert all(s == 0.0 for s in slept), f"리허설이 진짜로 대기했다: {slept}"


def test_사이클_뒤_대기가_기록에_나온다(monkeypatch):
    engine, events = _engine(monkeypatch)
    engine.cycles = [{"name": "메모 사용", "actions": []}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 2, "interval": 2}]
    engine.global_loop_mode, engine.global_loop_count = "count", 1
    slept = []
    engine._sleep_with_check = lambda seconds, _final: slept.append(seconds)
    engine._complete_run = lambda _m: setattr(engine, "is_running", False)
    engine._macro_loop()
    assert sum("사이클 '메모 사용' 뒤에 2초 대기" in m for m in _messages(events)) == 2
    assert 2 not in slept and 2.0 not in slept


def test_창_안에서_사이클은_어느_창인지와_지금_있는지를_말한다(monkeypatch):
    engine, events = _engine(monkeypatch)
    cycle = {"name": "메모 사용", "window_binding": {"enabled": True, "title_pattern": "메모장"}}
    for found, word in (([], "현재 지정한 창이 없습니다"), ([object()], "현재 지정한 창이 있습니다"), ([1, 2], "맞는 창이 2개")):
        engine._rehearsal_binding_noted = set()
        events.clear()
        monkeypatch.setattr(macro_core, "windows_matching_binding", lambda wb, found=found: found)
        engine._bind_cycle_window(cycle)
        engine._bind_cycle_window(cycle)                       # 같은 사이클은 한 번만 말한다
        lines = [m for m in _messages(events) if "창 안에서" in m]
        assert len(lines) == 1 and "'메모장'" in lines[0] and word in lines[0], lines
        assert engine._current_bound_hwnd is None, "리허설이 창을 잡았다"
    # 창 안에서가 꺼진 사이클과 실제 실행 준비 단계에서는 말하지 않는다
    events.clear()
    engine._bind_cycle_window({"name": "그냥", "window_binding": {"enabled": False}})
    assert _messages(events) == []
