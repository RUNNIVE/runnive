# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 엔진 디버깅(2026-12-31): 정지·시간 초과의 기록, 정체 감시의 시계, 전체 실행 시간, 재시도 횟수, 알림 액션.

이어서 시작은 tests/test_debug_1231_resume.py가 본다."""
import os
import re
import shutil
import subprocess
import time

import pytest

import irreversible
import macro_core
from macro_core import DEFAULT_ACTION_NAMES, MacroEngine

NEVER = {"name": "저장 완료", "cond_type": "variable", "var_name": "n", "var_operator": "==", "var_value": 9,
         "poll_interval": 0.05}


def _wait_step(**more):
    return dict({"type": "trigger", "name": "저장 완료", "cond_index": 0, "timeout": 0.2,
                 "after_trigger": "resume", "not_detected_action": "stop"}, **more)


def _engine(steps, conditions=(NEVER,), seq=None, actions=(), cycles=(), mode="count", count=1, **cycle):
    eng = MacroEngine()
    eng.said = []
    eng.update_status = eng.said.append
    eng.stop_on_user_input = eng.use_antiban = False
    eng.hide_overlay = True
    eng.actions = {a["id"]: a for a in actions}
    eng.action_order = list(eng.actions)
    eng.conditions = [dict(c) for c in conditions]
    eng.cycles = [dict({"name": "저장", "loop_mode": "once", "actions": list(steps)}, **cycle)] + list(cycles)
    eng.variables = {"n": 0.0, "v": ""}
    eng.global_sequence = seq or [{"type": "cycle", "cycle_index": 0, "loop_mode": "once", "interval": 0.0}]
    eng.global_loop_mode, eng.global_loop_count = mode, count
    eng.macro_name = "시험"
    return eng


def _run(eng, seconds=10, **how):
    assert eng.start_macro(**how)
    eng.macro_thread.join(seconds)
    assert not eng.macro_thread.is_alive()
    return eng


def _step(aid, interval=0.0, **more):
    return dict({"action_id": aid, "name": aid, "interval": interval, "loop_mode": "count", "loop_count": 1}, **more)


def _value(aid):
    return {"id": aid, "name": aid, "type": "capture_value", "source": "literal", "value": aid, "var_name": "v"}


@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.server as srv
    from backend.run_journal import RunJournal
    srv.sent, srv.said = [], []
    monkeypatch.setattr(srv, "run_journal", RunJournal(str(tmp_path)))
    monkeypatch.setattr(srv, "broadcast_status", lambda m, *a, **k: srv.said.append(m))
    monkeypatch.setattr(srv, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(srv, "_send_notify_alert", lambda m, *a, **k: srv.sent.append(m))
    monkeypatch.setattr(srv, "_load_notify_config", lambda: {"notify_on_failure": True, "telegram": {"enabled": True}})
    monkeypatch.setattr(srv, "_USER_STOP_AT", 0.0)

    def settle(eng):
        monkeypatch.setattr(srv, "engine", eng)
        srv._settle_run_journal()
        return srv.run_journal.entries(0, 9e12)[-1]
    srv.settle = settle
    return srv


# ── 3. 기다리다 시간이 지나 정지 ───────────────────────────────────────

SAID = "'저장 완료' 조건을 0.2초 기다리다 시간이 지나 정지했습니다"
SEQ_WAIT = {"type": "trigger", "condition_index": 0, "timeout": 0.2, "target_type": "none", "after_trigger": "resume"}


@pytest.mark.parametrize("steps, seq", [
    ([_wait_step()], None),
    ([_wait_step(not_detected_action="stop_after_cycle")], None),
    ([_wait_step(not_detected_action="stop_after_action")], None),
    ([_wait_step(not_detected_action="sequence", nd_sequence_tasks=[], nd_after_sequence="stop")], None),
    ([], [dict(SEQ_WAIT, not_detected_action="stop")]),
    ([], [dict(SEQ_WAIT, not_detected_action="sequence", sequence_tasks=[], after_sequence="stop")]),
], ids=["정지", "이 사이클까지", "이 액션까지", "이어서 실행 뒤 정지", "전체 실행", "전체 실행 이어서 실행 뒤"])
def test_시간이_지나_정지하면_끝까지_돌았다고_적지_않는다(server, steps, seq):
    server.run_journal.begin("시험")
    eng = _run(_engine(steps, seq=seq))
    entry = server.settle(eng)
    assert (entry["outcome"], entry["stopped_by"], entry["why"]) == ("stopped", "대기 시간 초과", SAID)
    assert len(server.sent) == 1 and SAID in server.sent[0] and "실패" not in server.sent[0]
    assert any(SAID in line for line in eng.said)
    assert eng.last_failure is None, "일부러 그렇게 끝나게 짠 매크로도 있다 - 실패로 적지 않는다"


@pytest.mark.parametrize("steps, seq, outcome", [
    ([_wait_step(not_detected_action="skip")], None, "done"),
    ([], [dict(SEQ_WAIT, not_detected_action="skip")], "done"),
    ([_wait_step(check_once=True)], None, "done"),                   # 조건 분기: 정해 둔 갈래를 골랐다
    ([_wait_step(not_detected_action="break_cycle")], None, "done"),
])
def test_정지하지_않은_갈래는_대기_시간_초과로_적지_않는다(server, steps, seq, outcome):
    server.run_journal.begin("시험")
    eng = _run(_engine(steps, seq=seq))
    entry = server.settle(eng)
    assert entry["outcome"] == outcome and "stopped_by" not in entry
    skipped = (seq or steps)[0].get("not_detected_action") == "skip"
    assert eng.run_issue_summary()["skips"] == int(skipped), "전체 실행의 건너뛴 대기도 센다"


def test_기다리는_동안_사용자가_정지하면_직접_정지다(server):
    server.run_journal.begin("시험")
    eng = _engine([_wait_step(timeout=30)])
    assert eng.start_macro()
    time.sleep(0.2)
    server._mark_user_stop("F10")
    eng.stop_macro()
    eng.macro_thread.join(5)
    entry = server.settle(eng)
    assert (entry["outcome"], entry["stopped_by"]) == ("stopped", "F10") and server.sent == []


def _agent_run(data, tmp_path):
    from backend.agent_runtime import AgentRuntime
    from tests.test_agent_runtime import _MainEngine
    done = []
    runtime = AgentRuntime(str(tmp_path), str(tmp_path / "assets"), engine_factory=MacroEngine,
                           lifecycle_callback=lambda event, run: done.append((event, run)))
    run = runtime.start_run("current", _MainEngine(data))
    public = runtime.wait_for_run(run["run_id"], 10)
    end = time.time() + 3
    while time.time() < end and not any(event == "finished" for event, _run in done):
        time.sleep(0.02)
    return public, done[-1][1]


@pytest.mark.parametrize("directive, status", [("stop", "stopped"), ("skip", "completed")])
def test_AI가_시작한_실행에도_같은_사실이_보인다(tmp_path, directive, status):
    public, raw = _agent_run(_engine([_wait_step(not_detected_action=directive)]).macro_data_dict(), tmp_path)
    assert public["status"] == status
    assert (SAID in public["last_message"]) == (directive == "stop"), public["last_message"]
    assert raw.get("stopped_by") == ("대기 시간 초과" if directive == "stop" else None)


def test_단축키_실행의_일지에도_남고_알린다(server):
    entry_run = {"mode": "live", "initiator": "hotkey", "macro": "주문.ams", "status": "stopped", "run_id": "r1",
                 "started_at": time.time() - 5, "finished_at": time.time(),
                 "stopped_by": "대기 시간 초과", "last_message": SAID + "."}
    server._on_agent_lifecycle("finished", entry_run)
    entry = server.run_journal.entries(0, 9e12)[-1]
    assert (entry["outcome"], entry["stopped_by"], entry["why"]) == ("stopped", "대기 시간 초과", SAID + ".")
    assert len(server.sent) == 1 and SAID in server.sent[0]
    assert any("대기 시간 초과로 정지: 주문.ams" in m for m in server.said) and not any("직접 정지" in m for m in server.said)


def test_시간을_넘긴_뒤_다른_까닭으로_멈추면_그_까닭을_말한다():
    """'이 사이클까지 하고 정지'를 정한 뒤 액션이 실패하거나 다른 조건이 감지돼도 '시간이 지나 정지'라고 했다."""
    late = _wait_step(not_detected_action="stop_after_cycle")
    find = {"id": "f", "name": "저장 버튼", "type": "find_click", "texts": ["저장"], "not_found_action": "stop"}
    eng = _engine([late, _step("f")], actions=[find])
    eng._find_all_matches = lambda _action: []
    _run(eng)
    assert eng.last_failure and not eng.stop_note
    seen = dict(NEVER, name="완료", var_value=0)
    eng = _run(_engine([late, _wait_step(cond_index=1, after_trigger="stop")], conditions=[NEVER, seen]))
    assert not eng.stop_note and not any("시간이 지나 정지" in m for m in eng.said)
    assert _run(_engine([late])).stop_note == SAID


def test_정지한_위치_파일이_잠겨_있어도_정지가_두_배로_늦지_않는다(monkeypatch, tmp_path):
    import macro_core
    tried = []

    def busy(_a, _b):
        tried.append(1)
        raise PermissionError("백신이 잡고 있음")
    monkeypatch.setattr(macro_core.os, "replace", busy)
    eng = _engine([_step("a", 0.05)], actions=[_value("a")])
    eng.resume_point_path = str(tmp_path / "r.json")
    eng._is_running_value = False
    calls = []
    monkeypatch.setattr(macro_core.window_utils, "retry_locked", lambda replace, a, b: calls.append(replace))
    eng._write_resume_point({"label": "x"}, checkpoint=True)
    calls[0]("a", "b")                       # 이미 정지했다 - 진행 기록은 파일을 건드리지도 다시 시도하지도 않는다
    assert tried == []


def test_단축키_실행에서_마우스를_잡아_정지하면_일지에_남는다(server, tmp_path):
    from backend.agent_runtime import AgentRuntime
    from tests.test_agent_runtime import _MainEngine, _UserTakeoverRuntimeEngine, _macro_data
    done = []
    runtime = AgentRuntime(str(tmp_path / "a"), str(tmp_path / "b"), engine_factory=_UserTakeoverRuntimeEngine,
                           lifecycle_callback=lambda event, run: done.append(run) if event == "finished" else None)
    runtime.wait_for_run(runtime.start_run("current", _MainEngine(_macro_data()))["run_id"], 5)
    end = time.time() + 3
    while time.time() < end and not done:
        time.sleep(0.02)
    server._on_agent_lifecycle("finished", dict(done[0], initiator="hotkey", mode="live"))
    assert server.run_journal.entries(0, 9e12)[-1]["stopped_by"] == "마우스 잡음"
    assert server.sent == []


def test_시간이_지나_정지한_실행은_복구_성공으로_세지_않는다(server, monkeypatch):
    marks = []
    monkeypatch.setattr(server.recovery_recipe_store, "mark_result", lambda *a: marks.append(a))
    monkeypatch.setattr(server, "_RECIPE_TRIAL", {"recipe_id": "r", "started_at": time.time() - 1})
    monkeypatch.setattr(server, "engine", _run(_engine([_wait_step()])))
    server._settle_recipe_trial()
    assert marks == []


@pytest.mark.parametrize("action, why", [
    ({"id": "c", "name": "클릭", "type": "single", "coords": [[5, 5]], "coord_space": "relative"}, "창 기준(상대) 좌표"),
    ({"id": "c", "name": "클릭", "type": "single", "coords": [[5, 5]], "input_mode": "background"}, "배경 입력 모드"),
])
def test_창이_없어_정지한_실행은_실패로_남는다(server, monkeypatch, action, why):
    """상태줄로만 '정지합니다'라고 하고 실행 기록은 '끝까지'였다. 아무것도 누르지 않는다."""
    sent = []
    for name in ("click", "moveTo", "mouseDown", "mouseUp"):
        monkeypatch.setattr(macro_core.pyautogui, name, lambda *a, **k: sent.append(a))
    server.run_journal.begin("시험")
    eng = _run(_engine([_step("c")], actions=[action]))
    entry = server.settle(eng)
    assert entry["outcome"] == "failed" and why in entry["why"] and sent == []


# ── 7. 기다리는 동안 사용자가 정지한 것은 실패가 아니다 ──────────────────────

def _stop_midway(eng, after=0.25):
    assert eng.start_macro()
    time.sleep(after)
    eng.stop_macro()
    eng.macro_thread.join(5)
    assert not eng.macro_thread.is_alive()
    return eng


def test_창을_기다리다_정지하면_실패로_남기지_않는다(monkeypatch):
    monkeypatch.setattr(macro_core, "BIND_WINDOW_WAIT_SECONDS", 5)
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda _wb: [])
    eng = _engine([_step("v")], actions=[_value("v")], window_binding={"enabled": True, "title_pattern": "없는 창"})
    assert _stop_midway(eng).last_failure is None


@pytest.mark.parametrize("found", [[], [(5, 5, 0.9)]])
def test_화면에서_찾다가_정지하면_실패로_남기지도_누르지도_않는다(monkeypatch, found):
    clicked = []
    eng = _engine([_step("f")], actions=[{"id": "f", "name": "저장", "type": "find_click", "texts": ["저장"],
                                          "not_found_action": "stop"}])
    eng._find_all_matches = lambda _a: time.sleep(0.5) or found
    eng._find_click_do_clicks = lambda *a, **k: clicked.append(1)
    assert _stop_midway(eng).last_failure is None and clicked == []


@pytest.mark.parametrize("backend", ["managed", "cdp"])
@pytest.mark.parametrize("how", ["오류", "못 찾음"])
def test_웹_액션을_하다_정지하면_실패로_남기지_않는다(backend, how):
    eng = _engine([_step("w")], actions=[{"id": "w", "name": "제출", "type": "browser", "op": "click", "backend": backend,
                                          "selector": "#a", "target_kind": "css", "target_value": "#a",
                                          "on_error": "stop"}])

    def slow(*_a, **_k):
        time.sleep(0.5)
        if how == "오류":
            raise RuntimeError("정지해서 닫혔다")
        return False, None
    eng._get_managed_browser_runner = lambda: type("R", (), {"run": staticmethod(slow), "take_downloads": list})()
    eng._report_downloads = lambda _r: None
    eng._close_managed_browser = eng._close_browser_connection = lambda: None
    eng._cdp_connection = lambda *_a: object()
    eng._run_browser_op = slow
    assert _stop_midway(eng).last_failure is None


def test_정지한_뒤에_적힌_실패는_직접_정지로_적는다(server, monkeypatch):
    """마지막 관문: 위에서 놓친 자리가 있어도 F10이 '실패로 정지'가 되지 않게."""
    server.run_journal.begin("시험")
    eng = _run(_engine([]))
    now = time.time()
    monkeypatch.setattr(server, "_USER_STOP_AT", now)
    eng.last_failure = {"outcome": "매크로 정지", "why": "찾지 못함", "at": now + 0.5}
    assert server.settle(eng)["outcome"] == "stopped" and server.sent == []
    server.run_journal.begin("시험")
    eng.last_failure["at"] = time.time() + 1
    monkeypatch.setattr(server, "_USER_STOP_AT", eng.last_failure["at"] + 1)
    assert server.settle(eng)["outcome"] == "failed", "실패한 뒤에 누른 정지는 실패를 지우지 않는다"


# ── 8. 정체 감시 ────────────────────────────────────────────────────

@pytest.fixture
def 감시(monkeypatch):
    class 시계:
        now = 1000.0

        def __getattr__(self, name):
            return (lambda: self.now) if name == "monotonic" else getattr(time, name)
    clock = 시계()
    monkeypatch.setattr(macro_core, "time", clock)
    eng = _engine([])
    alerts = []
    eng.notify_config_callback = lambda: {"stall_watch": {"enabled": True, "var_name": "n", "timeout_minutes": 1}}
    eng.notify_alert_callback = lambda m, *a, **k: alerts.append(m)
    eng._is_running_value = True
    eng._stall_watch_start_mono = clock.now
    return eng, clock, alerts


def test_일시정지한_시간은_정체로_세지_않는다(감시):
    eng, clock, alerts = 감시
    eng._mark_variable_changed("n")
    clock.now += 30
    eng.pause_macro()
    clock.now += 600
    eng._check_variable_stall()
    eng.resume_macro()
    clock.now += 2
    eng._check_variable_stall()
    assert alerts == []
    clock.now += 40
    eng._check_variable_stall()
    assert len(alerts) == 1, "재개한 뒤 남은 시간이 지나면 알린다"


@pytest.mark.parametrize("wait", ["판단", "단계별 실행"])
def test_답이나_다음_버튼을_기다린_시간은_정체로_세지_않는다(감시, wait):
    eng, clock, alerts = 감시
    eng._mark_variable_changed("n")

    class Answer:
        """기다리는 동안 10분이 지나고 답이 온다."""
        done = False

        def wait(self, timeout=None):
            clock.now += 600
            self.done = True
            eng._agent_decisions["c"] = {"status": "decided"}

        def clear(self):
            pass

        def is_set(self):
            return self.done
    if wait == "판단":
        eng._agent_decision_event = Answer()
        eng._publish_agent_checkpoint = lambda *a, **k: None
        assert eng._ask_judgment_executor({"prompt": "?"}, "human", "c", eng._now(), 0.0, None)[0] == "answered"
    else:
        eng.step_mode, eng.step_gate = True, Answer()
        eng._await_step_gate()
    clock.now += 2
    eng._check_variable_stall()
    assert alerts == []
    clock.now += 60
    eng._check_variable_stall()
    assert len(alerts) == 1


# ── 11·12. 소요 시간과 전체 실행 시간 ────────────────────────────────────

def test_도중에_정지한_실행은_소요_시간에_넣지_않는다():
    noted = []
    eng = _engine([_step("r")], actions=[{"id": "r", "name": "r", "type": "single", "coords": [[1, 1]]}])
    eng.action_time_callback = lambda action, seconds: noted.append(action["id"])
    eng.is_running = True
    eng._finish_action_run({"id": "r"}, eng._now(), 0.0)
    eng.is_running = False
    eng._finish_action_run({"id": "r"}, eng._now(), 0.0)
    assert noted == ["r"]


def _timed(seconds, interval, **more):
    eng = _engine([_step("v", interval=interval)], actions=[_value("v")], mode=more.pop("mode", "duration"), **more)
    eng.global_loop_duration, eng.global_loop_duration_unit = seconds, "s"
    return eng


def test_액션_뒤_대기_중에도_전체_실행_시간이_지나면_끝난다(server):
    server.run_journal.begin("시험")
    eng = _timed(0.5, 5.0)
    began = time.time()
    _run(eng)
    assert time.time() - began < 2
    assert any(line.startswith("끝까지 실행됐습니다") for line in eng.said)
    assert eng.valid_stop_point() is None and server.settle(eng)["outcome"] == "done"


@pytest.mark.parametrize("mode", ["count", "duration"])
def test_전체_실행_시간이_짧아도_액션_하나_시험은_끝까지_한다(mode):
    """시험 실행은 전체 실행이 아니다 - '30분 반복' 매크로의 액션이 시험 실행에서 아무것도 안 하고 끝났다."""
    eng = _timed(0.01, 0.0, mode=mode)
    _run(eng)
    eng.variables["v"] = ""
    assert eng.test_run_action("v") == {"status": "ok"} and eng.variables["v"] == "v"


def test_횟수로_도는_매크로의_대기는_그대로다():
    began = time.time()
    eng = _run(_timed(0.05, 0.5, mode="count"))
    assert time.time() - began >= 0.5 and eng.variables["v"] == "v"


# ── 13. 재시도 횟수 ───────────────────────────────────────────────────

@pytest.mark.parametrize("kind, count, times, said, detail", [
    ("paste", 3, 1, "'a' 확인 실패 —", "재시도하지 않음"),
    ("single", 2, 3, "2번 재시도 후에도 실패", "2번 (모두 실패)"),
    ("single", 0, 1, "'a' 확인 실패 —", "재시도하지 않음"),
])
def test_다시_실행한_횟수를_사실대로_말한다(kind, count, times, said, detail):
    eng = _engine([])
    ran = []
    eng._execute_single_action = lambda action: ran.append(1)
    eng.is_running = True
    eng._run_action_with_retry({"id": "a", "name": "a", "type": kind, "retry_enabled": True, "retry_cond_index": 0,
                                "retry_timeout": 0.01, "retry_max": count, "retry_on_fail": "continue"})
    assert len(ran) == times and any(line.startswith("❌") and said in line for line in eng.said), eng.said
    assert eng.last_failure["detail"]["재시도 횟수"] == detail


# ── 2. 되돌릴 수 없는 액션 짐작 ──────────────────────────────────────────

def test_앱이_붙인_기본_이름만으로는_되돌릴_수_없다고_보지_않는다():
    guessed = {kind: irreversible.guess({"type": kind, "name": name}) for kind, name in DEFAULT_ACTION_NAMES.items()}
    assert {kind for kind, why in guessed.items() if why} == {"run_command"}
    numbered = {"type": "notify", "name": DEFAULT_ACTION_NAMES["notify"] + " 1"}
    assert irreversible.reason(numbered) is None
    assert irreversible.reason(dict(numbered, irreversible=True)), "직접 '항상 확인'으로 정한 것은 그대로 묻는다"
    assert irreversible.reason({"type": "single", "name": "메일 전송"})


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_편집_창의_짐작도_기본_이름에_걸리지_않는다():
    import json
    js = open(os.path.join(os.path.dirname(os.path.abspath(macro_core.__file__)), "frontend", "main.js"),
              encoding="utf-8").read().replace("\r\n", "\n")
    start = js.index("    _irreversibleGuess(action, name) {")
    body = js[start:js.index("\n    }\n", start) + 7]
    code = ("const o = {" + body + "};const names = " + json.dumps(DEFAULT_ACTION_NAMES)
            + ";console.log(Object.keys(names).filter(k => o._irreversibleGuess({type: k, name: names[k]})).join())")
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    assert out.stdout.strip() == "run_command", out.stderr


# ── 자리 목록: 새로 정지하는 자리가 생기면 여기서 멈춰 생각하게 한다 ─────────────────

def test_엔진이_스스로_정지하는_자리는_까닭을_남긴다():
    """is_running을 끄고 MacroTriggerException을 던지는 자리마다, 같은 갈래에 실패·까닭 기록이 있거나 아래 목록에 있어야 한다."""
    source = open(macro_core.__file__, encoding="utf-8").read().replace("\r\n", "\n").split("\n")
    known = {
        "_apply_trigger_directive": "사용자가 정한 '정지' - 시간 초과면 _apply_timeout_directive가 적는다",
        "_execute_cycle_logic_body": "'이 액션·사이클까지 하고 정지'",
        "_after_on_error": "부른 자리가 실패를 먼저 적는다",
        "_browser_failed": "리허설",
        "_guard_irreversible": "사용자가 정지를 골랐다",
        "_run_ai_task": "사용자가 정지했다",
    }
    missing, function = [], ""
    for at, line in enumerate(source):
        found = re.match(r"    def (\w+)", line)
        function = found.group(1) if found else function
        if line.strip() != "self.is_running = False":
            continue
        after = "\n".join(source[at:at + 45])
        if "raise MacroTriggerException()" not in after:
            continue
        near = "\n".join(source[max(0, at - 22):at]) + after.split("raise MacroTriggerException()")[0]
        if "_record_failure(" not in near and function not in known:
            missing.append((at + 1, function))
    assert missing == []


# ── 파일로 들어온 사이클 반복 설정 ───────────────────────────────────────

@pytest.mark.parametrize("loop, times", [
    ({"loop_mode": "forever"}, 0), ({"loop_mode": "count", "loop_count": "세번"}, 0),
    ({"loop_mode": "count", "loop_count": float("inf")}, 0), ({"loop_mode": "duration", "loop_duration": None}, 0),
    ({"loop_mode": "count", "loop_count": "3"}, 3), ({"loop_mode": "count", "loop_count": 2}, 2),
    ({"loop_mode": "count", "loop_count": 0}, 0), ({"loop_mode": None}, 1), ({}, 1),
])
def test_파일의_사이클_반복_설정이_이상해도_끝없이_돌거나_오류로_멈추지_않는다(tmp_path, loop, times):
    import json
    data = _engine([_step("v")], actions=[_value("v")], **loop).macro_data_dict()
    path = tmp_path / "m.json"
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    eng = MacroEngine()
    said, ran = [], []
    eng.update_status = said.append
    assert eng.load_from_file(str(path))
    eng._execute_single_action = lambda action: ran.append(1) or len(ran) > 50 and eng.stop_macro()
    _run(eng)
    bad = times == 0 and loop.get("loop_count") != 0
    assert len(ran) == times and eng.last_failure is None
    assert any("반복 설정이 잘못되어" in line for line in said) == bad, said
