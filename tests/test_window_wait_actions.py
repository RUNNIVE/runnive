# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏳ 창 표시 대기(window_ctl op=wait) · ⏳ 대기 시간 설정(마지막 줄의 대기에 더하기) - 2026-11-22.

지키는 것:
  - 창이 늦게 뜨면 뜨는 즉시 넘어가고, 이미 떠 있으면 기다리지 않고 그렇다고 남기고, 끝내 안 뜨면 그 단계의 실패('실패하면'을 따른다)
  - 정지는 실패가 아니고, 기다리는 동안 정지·일시정지가 먹는 길(_interruptible_poll_sleep·_now)을 쓴다
  - 리허설은 기다리지 않고 '지금 그 창이 있는지'를 말한다
  - 만들기·고치기·.ams 해석이 같은 것을 거절한다(제목·프로그램 없음, 600초 넘음, 맨 앞 창·연결된 창)
  - .ams로 쓰고 읽어도 남는다, 창 동작 목록은 한 곳(엔진)
  - N초는 새 줄을 만들지 않고 마지막 줄의 대기에 더하며, 줄이 없거나 마지막 줄이 동작이 아니면 거절한다
창이나 프로세스는 하나도 건드리지 않는다 - 창 찾기를 가짜로 바꿔친다.
"""
import os

import pytest

import macro_core
import script_format
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()


class _Windows:
    """가짜 창 목록과 가짜 시계 - 진짜로 기다리지 않는다."""

    def __init__(self, engine, monkeypatch, windows):
        self.windows = list(windows)
        self.clock = 0.0
        self.on_tick = None
        self.asked = []

        def find(title, process_name=None, exclude_pid=None):
            self.asked.append((title, process_name, exclude_pid))
            needle = (title or "").lower()
            return [dict(w) for w in self.windows
                    if needle in w["title"].lower()
                    and (not process_name or w["process_name"].lower() == process_name.lower())]
        monkeypatch.setattr(macro_core.window_utils, "find_windows", find)
        engine._now = lambda: self.clock

        def sleep(delay):
            self.clock += delay
            if self.on_tick:
                self.on_tick(self)
        engine._interruptible_poll_sleep = sleep


W = lambda hwnd, title, proc="notepad.exe": {"hwnd": hwnd, "title": title, "process_name": proc, "pid": 1}


def _engine(monkeypatch, windows):
    e = MacroEngine()
    e.is_running = True
    e.said = []
    e.update_status = e.said.append
    return e, _Windows(e, monkeypatch, windows)


def _wait(**kw):
    return dict({"type": "window_ctl", "op": "wait", "target": "match", "name": "메모장 표시되기",
                 "title_pattern": "메모장", "timeout": 10.0}, **kw)


# ── 엔진 ──────────────────────────────────────────────────────────────
def test_창이_늦게_뜨면_뜨는_즉시_넘어간다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "탐색기", "explorer.exe")])
    fake.on_tick = lambda f: f.windows.append(W(2, "제목 없음 - 메모장")) if f.clock >= 2.0 and len(f.windows) == 1 else None
    e._window_control(_wait())
    assert 2.0 <= fake.clock < 2.5 and e.last_failure is None
    assert any("표시됐습니다" in m for m in e.said), e.said
    assert all(pid == os.getpid() for _t, _p, pid in fake.asked)      # Ornel 자기 창은 보지 않는다


def test_이미_떠_있으면_기다리지_않고_그렇다고_남긴다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(7, "가계부.txt - 메모장")])
    e._window_control(_wait())
    assert fake.clock == 0.0 and e.last_failure is None
    assert any("이미 열려 있어 바로 진행합니다" in m and "가계부.txt" in m for m in e.said), e.said


def test_프로그램_이름으로도_찾는다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(3, "보고서", "excel.exe")])
    e._window_control(_wait(title_pattern="", process_name="excel.exe"))
    assert fake.clock == 0.0 and e.last_failure is None


def test_끝내_안_뜨면_실패로_남기고_계속(monkeypatch):
    e, fake = _engine(monkeypatch, [])
    e._window_control(_wait(timeout=3))
    assert 3.0 <= fake.clock < 3.5 and e.is_running
    assert e.last_failure and "3초 안에 표시되지 않았습니다" in e.last_failure["why"]


def test_끝내_안_뜨면_실패하면_멈추기를_따른다(monkeypatch):
    e, fake = _engine(monkeypatch, [])
    with pytest.raises(macro_core.MacroTriggerException):
        e._window_control(_wait(timeout=2, on_error="stop"))
    assert e.is_running is False and e.last_failure


def test_제한_시간은_600초를_넘지_않고_없으면_10초다():
    e = MacroEngine()
    assert e._window_wait_seconds({"timeout": 9999}) == 600.0
    assert e._window_wait_seconds({}) == 10.0
    assert e._window_wait_seconds({"timeout": "엉터리"}) == 10.0
    assert e._window_wait_seconds({"timeout": 2, "timeout_unit": "m"}) == 120.0


def test_정지하면_실패로_세지_않고_끝난다(monkeypatch):
    e, fake = _engine(monkeypatch, [])
    fake.on_tick = lambda f: setattr(e, "is_running", False) if f.clock >= 0.4 else None
    e._window_control(_wait(on_error="stop"))
    assert fake.clock < 1.0 and e.last_failure is None


def test_대상이_비면_실패다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "메모장")])
    e._window_control(_wait(title_pattern="", process_name=""))
    assert e.last_failure and "비어 있습니다" in e.last_failure["why"] and not fake.asked


def test_기다리는_동안_정지_일시정지가_먹는_길을_쓴다():
    body = CORE[CORE.index("    def _wait_for_window_to_appear"):CORE.index("    def _window_control")]
    assert "self._interruptible_poll_sleep(" in body and "time.sleep(" not in body
    assert "self._now()" in body and "time.time()" not in body


def test_실패_기록의_이름이_하는_일을_말한다():
    assert MacroEngine()._describe_action_intent(_wait()) == "창 표시 대기"


# ── 리허설 ─────────────────────────────────────────────────────────────
def test_리허설은_기다리지_않고_지금_창이_있는지_말한다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "메모장")])
    line = e._describe_action_for_dry_run(_wait(on_error="stop"))
    assert "⏳ ‘메모장’ 창이 표시될 때까지 대기 (최대 10초)" in line
    assert "현재 지정한 창이 있습니다" in line and "리허설은 대기하지 않습니다" in line
    fake.windows.clear()
    line = e._describe_action_for_dry_run(_wait(on_error="stop"))
    assert "현재 지정한 창이 없습니다" in line and "10초 대기한 뒤에도 없을 때 정지합니다" in line
    assert fake.clock == 0.0


# ── 서버: 만들기·고치기 ────────────────────────────────────────────────
@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    engine = MacroEngine(update_status_callback=lambda message: None)
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    return server


def test_창_동작_목록은_엔진_한_곳이다(server):
    assert "wait" in MacroEngine.WINDOW_OPS
    assert server.WINDOW_OPS is MacroEngine.WINDOW_OPS and script_format._WINDOW_OPS is MacroEngine.WINDOW_OPS


def test_서버로_만들면_기본값이_붙는다(server):
    res = server.create_window_ctl(server.WindowCtlCreateRequest(
        cycle_index=0, op="wait", title_pattern=" 메모장 ", on_error="stop"))
    act = server.engine.actions[res["action_id"]]
    assert (act["op"], act["target"], act["title_pattern"], act["timeout"], act["on_error"]) == \
        ("wait", "match", "메모장", 10.0, "stop")
    assert act["name"] == "창 표시 대기"


@pytest.mark.parametrize("kw, words", [
    ({"title_pattern": ""}, "제목이나 프로그램 이름"),
    ({"timeout": 601}, "600초 이하"),
    ({"timeout": 0}, "0보다 크고"),
    ({"target": "foreground"}, "제목이나 프로그램 이름으로 찾습니다"),
    ({"on_error": "폭발"}, "알 수 없는 실패 시 동작"),
])
def test_서버가_말이_안_되는_기다리기를_거절한다(server, kw, words):
    req = dict(cycle_index=0, op="wait", title_pattern="메모장")
    req.update(kw)
    res = server.create_window_ctl(server.WindowCtlCreateRequest(**req))
    assert res["status"] == "error" and words in res["message"], res
    assert not server.engine.actions


def test_고치기도_같은_것을_거절한다(server):
    aid = server.create_window_ctl(server.WindowCtlCreateRequest(
        cycle_index=0, op="focus", target="foreground"))["action_id"]
    bad = server.edit_action(server.ActionEditRequest(action_id=aid, op="wait"))
    assert bad["status"] == "error" and "제목이나 프로그램 이름으로 찾습니다" in bad["message"]
    bad = server.edit_action(server.ActionEditRequest(
        action_id=aid, op="wait", target="match", title_pattern="메모장", timeout=700))
    assert bad["status"] == "error" and "600초 이하" in bad["message"]
    ok = server.edit_action(server.ActionEditRequest(
        action_id=aid, op="wait", target="match", title_pattern="메모장", timeout=30, on_error="stop"))
    assert ok["status"] == "updated"
    act = server.engine.actions[aid]
    assert (act["op"], act["timeout"], act["on_error"]) == ("wait", 30, "stop")


# ── .ams ───────────────────────────────────────────────────────────────
def _state(*actions):
    acts = {f"a{i}": dict(a, id=f"a{i}") for i, a in enumerate(actions)}
    return {"actions": acts, "action_order": list(acts),
            "cycles": [{"name": "c", "actions": [{"action_id": k} for k in acts]}],
            "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}],
            "variables": {}, "variable_initial": {}}


def test_스크립트로_쓰고_읽어도_남는다():
    text = script_format.generate_script(_state(
        _wait(on_error="stop"),
        _wait(name="엑셀 표시되기", title_pattern="", process_name="excel.exe", timeout=120.0),
        {"type": "window_ctl", "op": "focus", "target": "match", "name": "앞으로", "title_pattern": "메모장"}))
    assert 'window "메모장 표시되기" op=wait title="메모장" timeout=10s on_error=stop' in text
    back = {a["name"]: a for a in script_format.parse_script(text)["actions"].values()}
    one = back["메모장 표시되기"]
    assert (one["op"], one["target"], one["title_pattern"], one["timeout"], one["on_error"]) == \
        ("wait", "match", "메모장", 10.0, "stop")
    two = back["엑셀 표시되기"]
    assert (two["process_name"], two["timeout"], two.get("on_error")) == ("excel.exe", 120.0, None)
    assert "timeout" not in back["앞으로"] and back["앞으로"]["op"] == "focus"


def test_승인한_모양을_그대로_읽는다():
    src = 'cycle "c":\n    window "메모장 표시되기" op=wait title="메모장" timeout=10s on_error=stop\n\nsequence:\n    run cycle "c"\n'
    act = next(iter(script_format.parse_script(src)["actions"].values()))
    assert (act["op"], act["title_pattern"], act["timeout"], act["on_error"]) == ("wait", "메모장", 10.0, "stop")
    no_timeout = src.replace(" timeout=10s", "")
    assert next(iter(script_format.parse_script(no_timeout)["actions"].values()))["timeout"] == 10.0


@pytest.mark.parametrize("tail, words", [
    ('op=wait', "title= 또는 process="),
    ('op=wait title="메모장" timeout=601s', "600s 이하"),
    ('op=wait target=foreground', "op=wait는 title= 또는 process="),
    ('op=focus title="메모장" timeout=5s', "op=wait에서만"),
])
def test_스크립트도_같은_것을_거절한다(tail, words):
    src = f'cycle "c":\n    window "x" {tail}\n\nsequence:\n    run cycle "c"\n'
    with pytest.raises(script_format.ScriptParseError) as err:
        script_format.parse_script(src)
    assert words in str(err.value)


# ── ⏳ 대기 시간 설정 ────────────────────────────────────────────────────
def _key(server, name="저장"):
    return server.create_key(server.KeyCreateRequest(cycle_index=0, text="ctrl+s", name=name))


def test_N초는_마지막_줄의_대기를_그_시간으로_정한다(server):
    # 10차 b: 더하던 때는 기본 1초에 2를 넣으면 3초가 됐다 - 이제 넣은 시간 그대로.
    _key(server, "첫 줄")
    _key(server, "마지막 줄")
    before = len(server.engine.cycles[0]["actions"])
    res = server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=3))
    steps = server.engine.cycles[0]["actions"]
    assert res["status"] == "updated" and res["seconds"] == 3.0 and res["action_name"] == "마지막 줄"
    assert res["previous_seconds"] == 1.0
    assert len(steps) == before                                   # 새 줄을 만들지 않는다
    assert (steps[-1]["interval"], steps[-1]["interval_unit"], steps[-1]["interval_mode"]) == (3.0, "s", "fixed")
    assert steps[0]["interval"] == 1.0
    server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=0.5))
    assert steps[-1]["interval"] == 0.5                            # 거듭 넣으면 마지막에 넣은 시간


def test_N초는_그_줄의_단위를_지킨다(server):
    _key(server)
    step = server.engine.cycles[0]["actions"][-1]
    step.update(interval=500, interval_unit="ms")
    res = server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=2))
    assert (step["interval"], step["interval_unit"]) == (2000, "ms") and res["seconds"] == 2.0


def test_N초는_빈_사이클에서_거절한다(server):
    res = server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=3))
    assert res["status"] == "error" and "아직 줄이 없습니다" in res["message"]


def test_N초는_마지막_줄이_동작이_아니면_거절하고_무작위_대기는_N초로_바꾼다(server):
    _key(server)
    server.engine.cycles[0]["actions"].append({"type": "trigger", "cond_index": 0})
    res = server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=3))
    assert res["status"] == "error" and "동작 줄 뒤에만" in res["message"]
    server.engine.cycles[0]["actions"].pop()
    server.engine.cycles[0]["actions"][-1]["interval_mode"] = "random"
    res = server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=3))
    assert res["status"] == "updated" and res["previous_seconds"] is None
    assert server.engine.cycles[0]["actions"][-1]["interval_mode"] == "fixed"


def test_N초는_표시_칸을_건너뛰고_잘못된_시간을_거절한다(server):
    _key(server)
    server.engine.cycles[0]["actions"].append({"type": "record_group_end"})
    res = server.add_wait_after_last_step(server.CycleStepAddWaitRequest(cycle_index=0, seconds=2))
    assert res["status"] == "updated" and server.engine.cycles[0]["actions"][0]["interval"] == 2.0
    for bad in (0, -1, float("inf")):
        assert server.add_wait_after_last_step(
            server.CycleStepAddWaitRequest(cycle_index=0, seconds=bad))["status"] == "error"


def test_N초는_실행_중_편집_잠금에_들어_있다(server):
    assert "/api/cycle/step/add_wait" in server.EDIT_LOCKED_PATHS


# ── 화면·도움말 ───────────────────────────────────────────────────────
def test_홈_타일과_도움말():
    home = HTML[HTML.index('<h4 class="action-group-title">화면·창</h4>'):HTML.index('<h4 class="action-group-title">프로그램·웹</h4>')]
    assert "api.openWindowCtlModal(null, 'wait')" in home and '<span class="ui-icon ui-icon-wait-window" aria-hidden="true"></span> 창 표시 대기</button>' in home
    assert "api.addSecondsWait()" in HTML and '<span class="ui-icon ui-icon-wait" aria-hidden="true"></span> 대기 시간 설정</button>' in HTML
    assert '<option value="wait">창 표시 대기</option>' in HTML and 'id="wc-timeout"' in HTML
    pane = HTML[HTML.index('id="help-toolkit-pane"'):HTML.index('id="help-trouble-pane"')]
    assert '<span class="ui-icon ui-icon-wait" aria-hidden="true"></span> 대기 — 창 표시 대기 · 대기 시간 설정' in pane and "마지막 액션이 끝난 뒤" in pane
