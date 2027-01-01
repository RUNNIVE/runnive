# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏯ 이어서 시작: 마친 액션을 두 번 하지 않는다. 했는지 알 수 없으면 사람이 고르게 한다(2027-01-01).

예전엔 '전송'을 마치고 뒤의 3초 대기에서 정지해도 '전송' 액션에서 정지한 것으로 적어, 이어서 하면 메시지가 두 번 나갔다.
프로그램이 확실히 아는 것은 둘뿐이다: 아직 아무것도 내보내지 않았다 / 다 마쳤다. 그 사이는 step_unsure로 남긴다.
"""
import json
import random

import pytest

import macro_core
from macro_core import MacroEngine
from tests.test_debug_1231_resume import ALWAYS, CALL_POPUP, SIGNAL, WATCH, _cycle, _item, _step, _until


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setattr(macro_core.window_utils, "screen_usable", lambda: True)
    monkeypatch.setattr(macro_core.window_utils, "keep_awake", lambda **_k: False)
    monkeypatch.setattr(MacroEngine, "_warn_if_input_blocked", lambda *a, **k: None)
    monkeypatch.setattr(MacroEngine, "_warn_if_coords_offscreen", lambda *a, **k: None)
    monkeypatch.setattr(MacroEngine, "_guard_irreversible", lambda *a, **k: None)
    monkeypatch.setattr(MacroEngine, "_cycle_repeat_wait", lambda *a, **k: 0.0)


class Real:
    """액션을 **진짜 실행 코드**로 돌린다(누르기만 적어 둔다). moment(때, 이름, 몇 번째 누르기)가 참이면 그때 정지한다.
    때: before(보내기 전 창 확인) · sent(보내는 도중, 이미 나감) · cut(보내는 도중, 나가지 않음) · wait(마친 뒤 대기)."""

    def __init__(self, monkeypatch, cycles, seq, conditions=(), kinds=None, path=None):
        self.mp, self.sent, self.moment = monkeypatch, [], lambda *_a: False
        names = [s["action_id"] for c in cycles for s in c["actions"] if s.get("action_id")]
        self.names = list(dict.fromkeys(names))
        eng = self.eng = MacroEngine()
        eng.update_status = lambda _m: None
        eng.stop_on_user_input = eng.use_antiban = False
        eng.hide_overlay = True
        eng.actions = {n: dict({"id": n, "name": n, "type": "single", "coords": [[k, 1]]}, **(kinds or {}).get(n, {}))
                       for k, n in enumerate(self.names)}
        eng.action_order = list(eng.actions)
        eng.cycles, eng.conditions, eng.global_sequence = cycles, list(conditions), list(seq)
        eng.variables = {"목록": "1행\n2행\n3행", "항목": "", "n": 0.0}
        eng.global_loop_mode, eng.global_loop_count, eng.macro_name = "count", 1, "시험"
        eng.resume_point_path = path
        real_sleep, self.now = eng._sleep_with_check, None

        def click(x, y, button="left"):
            name = self.names[int(x)]
            if self.moment("cut", name, len(self.sent)):
                eng.is_running = False
                return
            self.sent.append((eng.variables["항목"], name))
            if self.moment("sent", name, len(self.sent)):
                eng.is_running = False

        def guard(point=None, action=None):
            if point and self.moment("before", self.names[int(point[0])], len(self.sent)):
                eng.is_running = False

        def finish(action, started, interval):
            eng._step_run_done(action)
            if self.moment("wait", action["name"], len(self.sent)):
                eng.is_running = False
        monkeypatch.setattr(macro_core.pyautogui, "click", click)
        eng._guard_bound_input, eng._finish_action_run = guard, finish

    def go(self, **how):
        assert self.eng.start_macro(**how)
        self.eng.macro_thread.join(10)
        assert not self.eng.macro_thread.is_alive()
        return self.eng.valid_stop_point()

    def on(self, *want):
        self.moment = lambda when, name, count: (when, name) == want[:2] and (len(want) < 3 or count == want[2])
        return self


SEND = lambda **more: [_cycle("사이클", _step("입력"), _step("전송"), _step("닫기"), **more)]


def names(run):
    return [n for _row, n in run.sent]


def test_전송을_마치고_대기하는_동안_정지하면_다음_액션부터다(monkeypatch):
    run = Real(monkeypatch, SEND(), [_item()]).on("wait", "전송")
    point = run.go()
    assert (point["step_name"], point["step_done_name"], point.get("step_unsure")) == ("닫기", "전송", None)
    assert point["label"].endswith("'전송' 액션까지 완료")
    run.on(None, None).go(resume_from_stop=True, resume_at="step")
    assert names(run) == ["입력", "전송", "닫기"]


def test_진짜_대기_중에_정지해도_같다(monkeypatch):
    """_finish_action_run을 바꾸지 않은 진짜 대기."""
    run = Real(monkeypatch, SEND(), [_item()])
    del run.eng._finish_action_run
    run.eng.actions["전송"].update(interval=5.0)
    run.eng.cycles[0]["actions"][1]["interval"] = 5.0
    monkeypatch.setattr(MacroEngine, "_calculate_action_wait_time", lambda _s, a, _n: 5.0 if a["name"] == "전송" else 0.0)
    assert run.eng.start_macro()
    _until(lambda: "전송" in names(run))
    import time
    time.sleep(0.2)
    run.eng.stop_macro()
    run.eng.macro_thread.join(10)
    assert run.eng.valid_stop_point()["step_name"] == "닫기"
    run.go(resume_from_stop=True, resume_at="step")
    assert names(run) == ["입력", "전송", "닫기"]


@pytest.mark.parametrize("when, choose", [("sent", "after"), ("cut", "step")])
def test_보내는_도중에_정지하면_사람이_고른다(monkeypatch, when, choose):
    run = Real(monkeypatch, SEND(), [_item()]).on(when, "전송")
    point = run.go()
    assert point["step_unsure"] and point["step_name"] == "전송" and point["step_after"]["name"] == "닫기", point
    run.on(None, None).go(resume_from_stop=True, resume_at=choose)
    assert names(run) == ["입력", "전송", "닫기"]


def test_보내기_전에_정지했으면_묻지_않고_그_액션부터다(monkeypatch):
    run = Real(monkeypatch, SEND(), [_item()]).on("before", "전송")
    point = run.go()
    assert point["step_name"] == "전송" and not point.get("step_unsure") and "step_done_name" not in point
    run.on(None, None).go(resume_from_stop=True, resume_at="step")
    assert names(run) == ["입력", "전송", "닫기"]


def test_성공_확인을_기다리다_정지하면_사람이_고른다(monkeypatch):
    run = Real(monkeypatch, SEND(), [_item()], [ALWAYS])
    run.eng.actions["전송"].update(retry_enabled=True, retry_cond_index=0)
    for step in run.eng.cycles[0]["actions"]:
        if step["name"] == "전송":
            step.update(retry_enabled=True, retry_cond_index=0)

    def confirm(*_a):
        run.eng.is_running = False
        return False
    run.eng._wait_for_retry_success = confirm
    point = run.go()
    assert names(run) == ["입력", "전송"] and point["step_unsure"] and point["step_name"] == "전송", point


@pytest.mark.parametrize("kind, op, asks", [
    ("paste", None, True), ("notify", None, True), ("launch", None, True), ("run_command", None, True), ("file_op", None, True),
    ("ai_task", None, True), ("ui_element", None, True), ("close_window", None, True), ("text_edit", None, True),
    ("screenshot", None, True), ("browser", "click", True), ("browser", None, True), ("browser", "fill", True),
    ("browser", "wait_for", False), ("browser", "read", False), ("window_ctl", "wait", False), ("window_ctl", "minimize", True),
    ("process_ctl", "wait_exit", False), ("process_ctl", "kill", True), ("capture_value", None, False)])
def test_모든_종류가_하는_도중에_정지하면_알린다(monkeypatch, kind, op, asks):
    """새 액션 종류를 넣으면 기본이 '모른다 → 묻는다'다. 묻지 않는 것은 다시 해도 바뀌는 것이 없는 액션뿐이다."""
    run = Real(monkeypatch, SEND(), [_item()], kinds={"전송": {"type": kind, "op": op}})

    def stop(*_a, **_k):
        run.eng.is_running = False
    for method in ("_paste_text", "_capture_value", "_text_edit", "_close_window_action", "_ui_element_action", "_launch_program",
                   "_run_retrying", "_save_screenshot", "_notify_action", "_run_ai_task"):
        assert hasattr(MacroEngine, method), method
        monkeypatch.setattr(run.eng, method, stop, raising=False)
    point = run.go()
    assert point["step_name"] == "전송" and bool(point.get("step_unsure")) is asks, point


def test_여러_번_누르는_액션은_남은_횟수만_누른다(monkeypatch):
    cycles = SEND()
    cycles[0]["actions"][1].update(loop_mode="count", loop_count=5)
    run = Real(monkeypatch, cycles, [_item()], kinds={"전송": {"loop_mode": "count", "loop_count": 5}}).on("wait", "전송", 3)
    point = run.go()
    assert point["step_runs"] == 2 and not point.get("step_unsure"), point
    run.on("sent", "전송", 5)                                       # 4번째를 보내는 도중에 또 정지
    point = run.go(resume_from_stop=True, resume_at="step")
    assert point["step_unsure"] and point["step_after"]["runs"] == 4, point
    run.on(None, None).go(resume_from_stop=True, resume_at="after")
    assert names(run) == ["입력"] + ["전송"] * 5 + ["닫기"]


def test_행의_마지막_액션_뒤에서_정지하면_다음_행부터다(monkeypatch):
    rows = SEND(loop_mode="for_each", for_each_var="목록", for_each_item_var="항목")
    whole = [(r, n) for r in ("1행", "2행", "3행") for n in ("입력", "전송", "닫기")]
    run = Real(monkeypatch, rows, [_item()]).on("wait", "닫기", 6)
    point = run.go()
    assert "step_a_idx" not in point and "3/3번째 항목부터" in point["label"], point
    run.on(None, None).go(resume_from_stop=True, resume_at="row")
    assert run.sent == whole
    run = Real(monkeypatch, rows, [_item()]).on("sent", "닫기", 6)
    assert run.go()["step_after"] is None
    run.on(None, None).go(resume_from_stop=True, resume_at="after")
    assert run.sent == whole


def test_끼어든_감시가_한_일은_하던_액션의_일이_아니다(monkeypatch):
    cycles = SEND() + [_cycle("팝업", _step("팝업"))]
    run = Real(monkeypatch, cycles, [WATCH, _item()], [SIGNAL])
    guard = run.eng._guard_bound_input

    def wait_for_window(point=None, action=None):          # '전송'의 창을 기다리는 동안 감시가 팝업을 닫고, 그 뒤에 정지
        if point and run.names[int(point[0])] == "전송" and not getattr(run.eng, "_is_handling_trigger", False):
            run.eng.variables["n"] = 1.0
            _until(lambda: run.eng.triggered_condition)
            run.eng._check_and_handle_trigger()
            run.eng.is_running = False
        guard(point, action)
    run.eng._guard_bound_input = wait_for_window
    point = run.go()
    assert names(run) == ["입력", "팝업"] and point["step_name"] == "전송" and not point.get("step_unsure"), point


def test_사이클_안_트리거가_부른_사이클에서_정지하면_사람이_고른다(monkeypatch):
    cycles = [_cycle("A", _step("a1"), CALL_POPUP, _step("a3")), _cycle("B", _step("b1"), _step("b2"))]
    run = Real(monkeypatch, cycles, [_item()], [ALWAYS]).on("wait", "b1")
    point = run.go()
    assert point["step_name"] == "조건 대기" and point["step_unsure"] and point["step_after"]["name"] == "a3", point
    run.on(None, None).go(resume_from_stop=True, resume_at="after")
    assert names(run) == ["a1", "b1", "a3"]


@pytest.mark.parametrize("last", [False, True])
def test_실행_순서의_트리거가_부른_사이클에서_정지하면_사람이_고른다(monkeypatch, last):
    cycles = [_cycle("A", _step("a1")), _cycle("B", _step("b1"), _step("b2"))]
    call = {"type": "trigger", "condition_index": 0, "target_type": "cycle", "target_index": 1, "after_trigger": "resume",
            "timeout": 2}
    run = Real(monkeypatch, cycles, [_item(), call] if last else [call, _item()], [ALWAYS]).on("wait", "b1")
    point = run.go()
    assert (point["item_type"], point["check_first"]) == ("trigger", "trigger"), point
    run.on(None, None).go(resume_from_stop=True, resume_at="next")
    assert names(run) == (["a1", "b1"] if last else ["b1", "a1"])


def test_트리거가_아직_아무것도_하지_않았으면_묻지_않는다(monkeypatch):
    call = {"type": "trigger", "condition_index": 0, "target_type": "cycle", "target_index": 0, "after_trigger": "resume", "timeout": 5}
    run = Real(monkeypatch, [_cycle("A", _step("a1"))], [call], [dict(ALWAYS, var_value=9)])
    assert run.eng.start_macro()
    import time
    time.sleep(0.3)
    run.eng.stop_macro()
    run.eng.macro_thread.join(5)
    assert "check_first" not in run.eng.valid_stop_point()


def test_앱이_꺼진_실행은_사람이_고른다(monkeypatch, tmp_path):
    path = tmp_path / "r.json"
    run = Real(monkeypatch, SEND(), [_item()], path=str(path))
    kept = []

    def look(when, name, _count):
        if (when, name) == ("sent", "전송"):
            kept.append(json.loads(path.read_text("utf-8")))
        return False
    run.moment = look
    run.go()
    assert kept[0]["check_first"] == "crash" and kept[0]["interrupted"], kept
    for old in (False, True):                       # 예전 판이 남긴 파일에는 표시가 없다
        if old:
            kept[0].pop("check_first")
        path.write_text(json.dumps(kept[0], ensure_ascii=False), "utf-8")
        assert run.eng.load_resume_point()["check_first"] == "crash"
    run.sent.clear()
    run.go(resume_from_stop=True, resume_at="next")
    assert run.sent == []


def test_예전_판이_남긴_자리는_마쳤는지_모르는_것으로_본다(monkeypatch, tmp_path):
    path = tmp_path / "r.json"
    run = Real(monkeypatch, SEND(), [_item()], path=str(path)).on("wait", "전송")
    point = run.go()
    old = {k: v for k, v in point.items() if k not in MacroEngine.STEP_POINT_KEYS}
    path.write_text(json.dumps(dict(old, step_a_idx=1, step_name="전송"), ensure_ascii=False), "utf-8")
    assert run.eng.load_resume_point()["step_unsure"]


@pytest.mark.parametrize("seed", range(120))
def test_아무_때나_여러_번_정지해도_한_번에_한_실행과_똑같다(monkeypatch, seed):
    """사람이 화면을 보고 바르게 고르면(나갔으면 건너뛰기, 안 나갔으면 다시) 빠지는 것도 두 번 하는 것도 없다."""
    pick = random.Random(seed)

    def build():
        made = random.Random(seed)
        cycles, kinds = [], {}
        for c in range(made.randint(1, 3)):
            steps = []
            for s in range(made.randint(1, 4)):
                name = f"{c}{s}"
                loop = {"loop_mode": "count", "loop_count": made.choice([1, 1, 2, 3])}
                kinds[name] = loop
                steps.append(_step(name, **loop))
            more = made.choice([{}, {"loop_mode": "count", "loop_count": 3},
                                {"loop_mode": "for_each", "for_each_var": "목록", "for_each_item_var": "항목"}])
            if made.random() < .5:
                more = dict(more, action_order_str="-".join(str(made.randint(1, len(steps))) for _ in range(made.randint(1, 5))))
            cycles.append(_cycle(f"C{c}", *steps, **more))
        seq = [_item(made.randrange(len(cycles)), made.choice([1, 1, 2])) for _ in range(made.randint(1, 3))]
        run = Real(monkeypatch, cycles, seq, kinds=kinds)
        run.eng.global_loop_count = made.choice([1, 2])
        return run

    whole = build()
    whole.go()
    run, point, stops = build(), None, 0
    for _ in range(12):
        chance = .15 if stops < 10 else 0
        hit = []

        def moment(when, _name, _count):
            if not hit and pick.random() < chance:
                hit.append(when)
            return bool(hit) and hit[-1] == when and not hit.append("끝")
        run.moment = moment
        how = {}
        if point:
            at = "step" if "step_a_idx" in point else "row"
            if point.get("step_unsure"):
                at = "after" if went else "step"
            how = dict(resume_from_stop=True, restore_variables=True, resume_at=at)
        point = run.go(**how)
        if not point:
            break
        stops += 1
        went = hit[0] == "sent"
        assert bool(point.get("step_unsure")) is (hit[0] in ("sent", "cut")), (hit, point)
    assert run.sent == whole.sent, (stops, run.sent, whole.sent)
