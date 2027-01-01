# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏯ 이어서 시작 — 여러 겹에서 멈춰도 한 일을 또 하지 않고, 안 한 일을 건너뛰지 않는다(2026-12-31 디버깅).

멈출 수 있는 겹이 셋이다: 전체 실행 항목의 반복(5회 중 4회째) → 사이클의 줄 반복(200행 중 87행) → 그 줄의 액션.
거기에 트리거가 부른 다른 사이클이 끼어든다. 겹마다 따로 기억하지 않으면 엉뚱한 자리부터 이어 간다.
"""
import copy
import json
import threading
import time

import pytest

import macro_core
from macro_core import MacroEngine


@pytest.fixture(autouse=True)
def _screen_usable(monkeypatch):
    monkeypatch.setattr(macro_core.window_utils, "screen_usable", lambda: True)
    monkeypatch.setattr(macro_core.window_utils, "keep_awake", lambda **_k: False)


def _step(name, **more):
    return dict({"action_id": name, "name": name, "interval": 0.0, "loop_mode": "count", "loop_count": 1}, **more)


def _cycle(name, *steps, rows=False, **more):
    cycle = {"name": name, "loop_mode": "once", "actions": list(steps)}
    if rows:
        cycle.update(loop_mode="for_each", for_each_var="목록", for_each_item_var="항목")
    return dict(cycle, **more)


def _item(index=0, times=1, **more):
    return dict({"type": "cycle", "cycle_index": index, "loop_mode": "count" if times > 1 else "once",
                 "loop_count": times, "interval": 0.0}, **more)


CALL_POPUP = {"type": "trigger", "name": "조건 대기", "cond_index": 0, "timeout": 2, "after_trigger": "sequence",
              "sequence_tasks": [{"target_type": "cycle", "target_id": 1, "loop_mode": "count", "loop_val": 1}],
              "after_sequence": "resume"}
ALWAYS = {"name": "항상", "cond_type": "variable", "var_name": "n", "var_operator": ">=", "var_value": 0}
SIGNAL = {"name": "신호", "cond_type": "variable", "var_name": "n", "var_operator": "==", "var_value": 1,
          "trigger_mode": "appear", "poll_interval": 0.05}
WATCH = {"type": "trigger", "is_background": True, "condition_index": 0, "trigger_mode": "appear",
         "target_type": "cycle", "target_index": 1, "after_trigger": "resume"}


class Run:
    """액션을 '이름(과 지금 항목)'만 적는 가짜로 바꾼 엔진. stop_at과 같은 것을 적는 순간 멈춘다(F10과 같은 길)."""

    def __init__(self, cycles, seq, conditions=(), variables=None, path=None, wait=None):
        self.args = (cycles, seq, conditions, variables, path, wait)
        eng = self.eng = MacroEngine()
        eng.update_status = lambda _m: None
        eng.stop_on_user_input = eng.use_antiban = False
        eng.hide_overlay = True
        names = [s["action_id"] for c in cycles for s in c["actions"] if s.get("action_id")]
        eng.actions = {n: {"id": n, "name": n, "type": "single", "coords": [[1, 1]]} for n in names}
        eng.action_order = list(eng.actions)
        eng.cycles, eng.conditions = copy.deepcopy(list(cycles)), copy.deepcopy(list(conditions))
        eng.variables = dict({"목록": "1행\n2행\n3행", "항목": "", "n": 0.0, "완료수": 0.0}, **(variables or {}))
        eng.global_sequence = copy.deepcopy(list(seq))
        eng.global_loop_mode, eng.global_loop_count = "count", 1
        eng.macro_name = "시험"
        eng.resume_point_path = path
        self.did, self.stop_at, self.wait = [], None, dict(wait or {})
        self.counts = {}
        eng._execute_single_action = self._do

    def _do(self, action):
        name = action["name"]
        what = (name, self.eng.variables["항목"]) if self.eng.cycles[0]["loop_mode"] == "for_each" else name
        self.did.append(what)
        self.counts[what] = self.counts.get(what, 0) + 1
        if self.stop_at in (what, (what, self.counts[what])):
            self.eng.is_running = False
        elif name in self.wait:
            self.eng._sleep_with_check(self.wait[name], False)

    def go(self, stop_at=None, **how):
        self.did, self.counts, self.stop_at = [], {}, stop_at
        assert self.eng.start_macro(**how)
        return self

    def end(self):
        self.eng.macro_thread.join(10)
        assert not self.eng.macro_thread.is_alive()
        return self.did

    def resume(self, at="step"):
        return self.go(resume_from_stop=True, restore_variables=True, resume_at=at).end()

    def app_restarted(self):
        """앱을 껐다 켠 것: 새 엔진이 파일에서 멈춘 자리를 읽는다."""
        again = Run(*self.args)
        assert again.eng.load_resume_point()
        return again


def _until(what, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return
        time.sleep(0.005)
    raise AssertionError("기다리던 일이 일어나지 않았다")


# ── 줄 반복 중 정지 ───────────────────────────────────────────────

def test_멈춘_행을_끝난_행으로_파일에_덮어쓰지_않는다(tmp_path):
    """정지한 뒤 실행 스레드가 '이 행은 끝났다'고 한 번 더 적어, 앱을 다시 켜면 멈춘 행을 건너뛰었다."""
    path = tmp_path / "resume.json"
    run = Run([_cycle("입력", _step("붙여넣기"), _step("전송"), rows=True)], [_item()], path=str(path))
    run.eng.CHECKPOINT_MIN_SECONDS = 0          # 1초에 한 번 제한과 상관없이
    run.go(stop_at=("전송", "2행")).end()
    saved = json.loads(path.read_text("utf-8"))
    assert not saved.get("interrupted") and saved["cycle_run_count"] == 1, saved
    assert run.app_restarted().resume() == [("전송", "2행"), ("붙여넣기", "3행"), ("전송", "3행")]


def test_반복_사이_대기에서_멈추면_다음_행의_첫_액션부터다():
    run = Run([_cycle("입력", _step("붙여넣기"), _step("전송"), rows=True, repeat_wait=5.0)], [_item()])
    run.eng._cycle_repeat_wait = lambda _cycle, _count: 5.0
    run.go()
    _until(lambda: ("전송", "1행") in run.did)
    time.sleep(0.2)
    run.eng.stop_macro()
    run.end()
    run.eng._cycle_repeat_wait = lambda _cycle, _count: 0.0
    assert run.resume() == [("붙여넣기", "2행"), ("전송", "2행"), ("붙여넣기", "3행"), ("전송", "3행")]


# ── 중첩 사이클 안에서 정지 ─────────────────────────────────────────

def test_트리거가_부른_사이클에서_멈추면_그_트리거부터_이어_간다(tmp_path):
    cycles = [_cycle("A", _step("a1"), CALL_POPUP, _step("a3"), rows=True), _cycle("B", _step("b1"), _step("b2"))]
    run = Run(cycles, [_item()], [ALWAYS], path=str(tmp_path / "r.json"))
    run.go(stop_at=("b2", "2행")).end()
    point = run.eng.valid_stop_point()
    assert (point["step_name"], point["step_a_idx"], point["cycle_row"]) == ("조건 대기", 1, 1), point
    rest = [("b1", "2행"), ("b2", "2행"), ("a3", "2행"), ("a1", "3행"), ("b1", "3행"), ("b2", "3행"), ("a3", "3행")]
    assert run.app_restarted().resume() == rest
    assert run.resume() == rest


def test_감시가_부른_사이클이_끝난_뒤_멈추면_하던_액션부터다():
    cycles = [_cycle("A", _step("a1"), _step("a2"), _step("a3")), _cycle("B", _step("b1"))]
    run = Run(cycles, [WATCH, _item()], [SIGNAL], wait={"a3": 5.0})
    run.go()
    _until(lambda: "a3" in run.did)
    run.eng.variables["n"] = 1.0
    _until(lambda: "b1" in run.did)
    time.sleep(0.1)
    run.eng.variables["n"] = 0.0
    run.eng.stop_macro()
    run.end()
    assert run.eng.valid_stop_point()["step_name"] == "a3"
    run.wait.clear()
    assert run.resume() == ["a3"]


def test_부른_사이클이_끝난_뒤의_실패는_바깥_액션의_자리로_적힌다():
    cycles = [_cycle("A", _step("a1"), CALL_POPUP, _step("a3")), _cycle("B", _step("b1"))]
    run = Run(cycles, [_item()], [ALWAYS])
    real = run.eng._apply_trigger_directive

    def then_fail(cfg, *args, **kw):
        real(cfg, *args, **kw)
        run.eng._record_failure("시험", "트리거가 부른 사이클 뒤", outcome="계속")
    run.eng._apply_trigger_directive = then_fail
    run.go().end()
    failure = run.eng.last_failure
    assert (failure["cycle_index"], failure["cycle_name"], failure["action_index"], failure["action_name"]) \
        == (0, "A", 1, "조건 대기"), failure


def test_부른_사이클에서_난_오류는_그_안의_액션으로_적힌다():
    run = Run([_cycle("A", _step("a1"), dict(CALL_POPUP, after_trigger="resume")), _cycle("B", _step("b0"), _step("b1"))],
              [dict(WATCH), _item()], [dict(SIGNAL, var_value=0, trigger_mode="always")])
    real = run.eng._execute_single_action

    def boom(action):
        if action["name"] == "b1":
            raise RuntimeError("시험 오류")
        if action["name"] == "a1":
            run.eng._sleep_with_check(5, False)
        real(action)
    run.eng._execute_single_action = boom
    run.go().end()
    failure = run.eng.last_failure
    assert (failure["cycle_name"], failure["action_name"], failure["action_index"]) == ("B", "b1", 1), failure


# ── 이어 가는 도중 감시가 끼어듦 ─────────────────────────────────────

@pytest.mark.parametrize("at, first", [("row", "a1"), ("step", "a2")])
def test_이어_가기_전에_감시가_먼저_돌아도_멈춘_행을_잃지_않는다(monkeypatch, at, first):
    """창을 기다리는 동안 팝업 닫기 사이클이 돌면, 그 사이클이 '몇 번째 행부터'를 써 버려 1행부터 다시 입력했다."""
    cycles = [_cycle("입력", _step("a1"), _step("a2"), rows=True), _cycle("팝업 닫기", _step("b1"))]
    run = Run(cycles, [WATCH, _item()], [SIGNAL])
    run.go(stop_at=("a2", "2행")).end()

    def bind(self, cycle):                 # 창 기다리기(감시가 끼어들 수 있는 자리)
        if cycle["name"] == "입력":
            self._sleep_with_check(0.6, False)
    monkeypatch.setattr(MacroEngine, "_bind_cycle_window", bind)
    run.eng.last_stop_point["variables"]["n"] = 1.0
    did = run.resume(at)
    assert did[0][0] == "b1", did
    assert did[1] == (first, "2행") and did[-1] == ("a2", "3행") and len(did) == (5 if at == "row" else 4), did


def test_이어_가다_시작하기_전에_또_멈춰도_자리를_잃지_않는다(monkeypatch, tmp_path):
    path = tmp_path / "r.json"
    run = Run([_cycle("입력", _step("a1"), _step("a2"), rows=True)], [_item(times=2)], path=str(path))
    run.go(stop_at=("a2", "2행")).end()
    before = run.eng.valid_stop_point()
    keys = ("sequence_item_index", "cycle_run_count", "cycle_row", "step_a_idx", "step_name")
    monkeypatch.setattr(MacroEngine, "_bind_cycle_window", lambda self, _c: self._sleep_with_check(5, False))
    run.go(resume_from_stop=True, resume_at="step")
    time.sleep(0.3)
    interrupted = json.loads(path.read_text("utf-8"))      # 이때 앱이 꺼지면 남는 것
    assert interrupted["interrupted"] and interrupted["cycle_run_count"] == 1, interrupted
    run.eng.stop_macro()
    run.end()
    after = run.eng.valid_stop_point()
    assert {k: after.get(k) for k in keys} == {k: before.get(k) for k in keys}


# ── 전체 실행 항목의 반복 ────────────────────────────────────────────

def test_항목_반복은_멈춘_회차부터_남은_횟수만_돈다(tmp_path):
    run = Run([_cycle("전송", _step("a1"), _step("a2"))], [_item(times=5)], path=str(tmp_path / "r.json"))
    run.go(stop_at=("a2", 4)).end()
    assert "4/5회" in run.eng.valid_stop_point()["label"]
    assert run.app_restarted().resume() == ["a2", "a1", "a2"]
    assert run.resume("row") == ["a1", "a2", "a1", "a2"]


def test_앱이_꺼져도_끝낸_회차는_다시_하지_않는다(tmp_path):
    path = tmp_path / "r.json"
    run = Run([_cycle("전송", _step("a1"))], [_item(times=5)], path=str(path))
    run.eng.CHECKPOINT_MIN_SECONDS = 0
    kept = []
    real = run.eng._execute_single_action

    def keep(action):
        real(action)
        if run.counts["a1"] == 4:
            kept.append(path.read_text("utf-8"))         # 4회째를 하는 중에 정전
    run.eng._execute_single_action = keep
    run.go().end()
    path.write_text(kept[0], "utf-8")
    assert run.app_restarted().resume("row") == ["a1", "a1"]


def test_짧은_회차_뒤의_긴_대기에서_앱이_꺼져도_또_하지_않는다(tmp_path):
    """1초에 한 번 제한에 걸려 대기 내내 '처리 중'으로 남으면, 그때 꺼졌을 때 끝낸 회차를 또 한다."""
    path = tmp_path / "r.json"
    run = Run([_cycle("전송", _step("a1"))], [_item(times=3, interval=1.5)], path=str(path))
    run.go()
    _until(lambda: run.counts.get("a1") == 2)
    time.sleep(0.4)
    kept = path.read_text("utf-8")
    run.eng.stop_macro()
    run.end()
    assert json.loads(kept)["item_run_count"] == 2, kept


def test_이어서_시작한_자리는_다음_회차에_남지_않는다(tmp_path):
    """목록이 비어 건너뛰면 '3번째 행부터'가 남아, 다음 회차에서 1·2행을 빼먹었다."""
    path = tmp_path / "r.json"
    run = Run([_cycle("입력", _step("a1"), rows=True), _cycle("목록 읽기", _step("읽기"))], [_item(1), _item(0)],
              variables={"목록": ""}, path=str(path))
    run.eng.global_loop_count = 2

    def with_read(target):
        real = target._do

        def do(action):
            real(action)
            if action["name"] == "읽기":
                target.eng.variables["목록"] = "1행\n2행\n3행"
        target.eng._execute_single_action = do
        return target
    with_read(run).go(stop_at=("a1", "3행")).end()
    again = Run(*run.args)
    again.eng.global_loop_count = 2
    assert again.eng.load_resume_point() and again.eng.valid_stop_point()
    did = with_read(again).go(resume_from_stop=True, restore_variables=False, resume_at="step").end()
    assert [d for d in did if d[0] == "a1"] == [("a1", "1행"), ("a1", "2행"), ("a1", "3행")], did


def test_항목_뒤_대기에서_멈추면_마지막_액션을_또_하지_않는다():
    run = Run([_cycle("전송", _step("a1"), _step("a2")), _cycle("다음", _step("b1"))],
              [_item(0, interval=5.0), _item(1)])
    run.go()
    _until(lambda: "a2" in run.did)
    time.sleep(0.2)
    run.eng.stop_macro()
    run.end()
    point = run.eng.valid_stop_point()
    assert "step_a_idx" not in point and point["label"].endswith("모두 실행한 뒤"), point
    run.eng.global_sequence[0]["interval"] = 0.0
    point["structure"] = run.eng._structure_fingerprint()
    assert run.resume() == ["b1"]


def test_모든_행을_끝낸_뒤_멈추면_없는_행_번호를_말하지_않는다():
    run = Run([_cycle("입력", _step("a1"), rows=True), _cycle("다음", _step("b1"))], [_item(0, interval=5.0), _item(1)])
    run.go()
    _until(lambda: ("a1", "3행") in run.did)
    time.sleep(0.2)
    run.eng.stop_macro()
    run.end()
    point = run.eng.valid_stop_point()
    assert "4/3" not in point["label"] and "모두 실행한 뒤" in point["label"] and "cycle_row" not in point, point


@pytest.mark.parametrize("stop_after, count", [("도중", 0.0), ("대기", 1.0)])
def test_멈춘_회차의_변수_조작은_하지_않고_끝난_회차는_한_번만_한다(stop_after, count):
    """사이클 도중에 정지했는데 '완료수 +1'을 하면, 이어서 끝냈을 때 2가 된다."""
    run = Run([_cycle("입력", _step("a1"))],
              [_item(0, interval=5.0 if stop_after == "대기" else 0.0,
                     var_edit_name="완료수", var_edit_operator="+", var_edit_value=1)],
              wait={"a1": 5.0} if stop_after == "도중" else None)
    run.go()
    _until(lambda: "a1" in run.did)
    time.sleep(0.2)
    run.eng.stop_macro()
    run.end()
    assert run.eng.variables["완료수"] == count
    run.wait.clear()
    run.eng._sleep_with_check = lambda *_a: None
    run.resume()
    assert run.eng.variables["완료수"] == 1.0


# ── 네 가지를 섞기 ─────────────────────────────────────────────────

@pytest.mark.parametrize("stop_at", [(("a1", "2행"), 2), (("b1", "2행"), 2), (("a3", "3행"), 1), (("b1", "1행"), 3)])
def test_어디서_멈춰도_파일로_이어_가면_한_번씩만_빠짐없이_한다(tmp_path, stop_at):
    """항목 3회 × 3행 × [a1, 트리거→B(b1), a3]에서 멈추고 앱을 다시 켠다. 멈춘 액션(트리거면 그 트리거)만 다시 한다."""
    cycles = [_cycle("A", _step("a1"), CALL_POPUP, _step("a3"), rows=True), _cycle("B", _step("b1"))]
    seq = [_item(0, times=3, var_edit_name="완료수", var_edit_operator="+", var_edit_value=1)]
    whole = [(a, f"{r}행") for _ in range(3) for r in (1, 2, 3) for a in ("a1", "b1", "a3")]
    run = Run(cycles, seq, [ALWAYS], path=str(tmp_path / "r.json"))
    run.eng.CHECKPOINT_MIN_SECONDS = 0
    first = run.go(stop_at=stop_at).end()
    again = run.app_restarted()
    second = again.resume()
    assert first[:-1] + second == whole, (first, second)
    assert again.eng.variables["완료수"] == 3.0


def test_다시_시작_트리거를_만나면_이어_가던_자리를_버린다(monkeypatch):
    cycles = [_cycle("입력", _step("a1"), rows=True)]
    run = Run(cycles, [_item()], [SIGNAL])
    run.go(stop_at=("a1", "2행")).end()
    once = []

    def bind(self, _cycle):
        if not once:
            once.append(1)
            raise macro_core.RestartException()
    monkeypatch.setattr(MacroEngine, "_bind_cycle_window", bind)
    assert run.resume("step") == [("a1", "1행"), ("a1", "2행"), ("a1", "3행")]


# ── 옛 파일 ───────────────────────────────────────────────────────

def test_옛_모양의_멈춘_자리_파일도_읽는다(tmp_path):
    path = tmp_path / "r.json"
    run = Run([_cycle("입력", _step("a1"), _step("a2"), rows=True)], [_item(times=2)], path=str(path))
    old = {"sequence_item_index": 0, "global_run_count": 0, "variables": dict(run.eng.variables),
           "timestamp": time.time(), "label": "입력 · 2/3번째 항목부터 · 'a2' 액션에서 정지", "macro_name": "시험",
           "structure": run.eng._structure_fingerprint(), "step_a_idx": 1, "step_name": "a2",
           "cycle_row": 1, "cycle_run_count": 1}
    path.write_text(json.dumps(old, ensure_ascii=False), "utf-8")
    did = run.app_restarted().resume()
    assert did[:3] == [("a2", "2행"), ("a1", "3행"), ("a2", "3행")] and len(did) == 3 + 6
    path.write_text(json.dumps({k: old[k] for k in ("sequence_item_index", "variables", "macro_name", "structure")}), "utf-8")
    assert len(run.app_restarted().resume()) == 12


def test_정지와_진행_기록이_겹쳐도_멈춘_자리가_남는다(tmp_path):
    """정지(다른 스레드)와 진행 기록이 같은 파일을 두고 겨룬다 - 이기는 쪽은 늘 멈춘 자리여야 한다."""
    path = tmp_path / "r.json"
    for _ in range(15):
        run = Run([_cycle("입력", _step("a1"), loop_mode="count", loop_count=100000)], [_item()], path=str(path))
        run.eng.CHECKPOINT_MIN_SECONDS = 0
        run.go()
        _until(lambda: len(run.did) > 3)
        threading.Thread(target=run.eng.stop_macro).start()
        _until(lambda: not run.eng.is_running)
        run.end()
        time.sleep(0.02)
        saved = json.loads(path.read_text("utf-8"))
        assert not saved.get("interrupted"), saved
        assert saved["cycle_run_count"] in (len(run.did) - 1, len(run.did)), (saved, len(run.did))
