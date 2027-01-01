# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶️ 프로그램 실행 - 창 표시 대기(2026-11-14, 처음 쓰는 사람 시험 r3b: '메모장을 열고 뜨면 쓰기'에 숨은
설정(창 바인딩)을 켜고 사이클을 둘로 나눠야 했다).

지키는 것:
  - 새 창이 뜨면 바로 넘어가고, 끝내 안 뜨면 그 단계의 실패('실패하면'이 멈추기면 멈춘다)
  - 이미 켜져 있던 프로그램(새 창 없음)은 맨 앞 창이 바뀐 것으로 알아본다
  - 제목을 정했는데 그 창이 실행 전부터 있었으면 잠깐 새 창을 본 뒤 그 창을 쓰되 알린다(다른 문서일 수 있다)
  - 정지하면 바로 끝난다(실패로 세지 않는다), 일시정지한 동안은 시간을 세지 않는 시계(_now)를 쓴다
  - 칸이 없는 옛 실행과 리허설은 기다리지 않는다
  - 서버 만들기·고치기, .ams 왕복, 화면, 도움말
"""
import os

import script_format
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
CORE = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()


class _Windows:
    """가짜 창 목록 - find_windows·foreground_window를 대신한다. 시계도 가짜라 진짜로 기다리지 않는다."""

    def __init__(self, engine, monkeypatch, windows, foreground=None):
        import window_utils
        self.windows = list(windows)
        self.foreground = foreground
        self.clock = 0.0
        self.on_tick = None

        def find(title, process_name=None, exclude_pid=None):
            needle = (title or "").lower()
            return [dict(w) for w in self.windows if needle in w["title"].lower()]
        monkeypatch.setattr(window_utils, "find_windows", find)
        monkeypatch.setattr(window_utils, "foreground_window", lambda: self.foreground)
        engine._now = lambda: self.clock

        def sleep(delay):
            self.clock += delay
            if self.on_tick:
                self.on_tick(self)
        engine._interruptible_poll_sleep = sleep


def _engine(monkeypatch, windows, foreground=None):
    e = MacroEngine()
    e.is_running = True
    e.update_status = lambda *_a, **_k: None
    e.failed, e.warned = [], []
    e._step_failed = lambda action, context, exc, once_key=None: e.failed.append(context)
    e._warn_step = lambda context, exc, once_key=None: e.warned.append(context)
    fake = _Windows(e, monkeypatch, windows, foreground)
    return e, fake


W = lambda hwnd, title: {"hwnd": hwnd, "title": title, "process_name": "x.exe", "pid": 1}


def _run(e, action):
    plan = e._launch_wait_plan(action, "메모장 열기")
    return e._wait_for_launched_window(action, "메모장 열기", plan) if plan else "대기하지 않음"


def test_새_창이_뜨면_바로_넘어간다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "탐색기")])
    fake.on_tick = lambda f: f.windows.append(W(2, "제목 없음 - 메모장")) if f.clock >= 0.6 and len(f.windows) == 1 else None
    found = _run(e, {"wait_window": 10})
    assert found["hwnd"] == 2 and not e.failed and fake.clock < 1.0


def test_끝내_안_뜨면_그_단계의_실패다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "탐색기")], foreground=1)
    assert _run(e, {"wait_window": 3}) is None
    assert e.failed == ["'메모장 열기': 새 창이 3초 안에 표시되지 않았습니다"] and 3.0 <= fake.clock < 3.5


def test_이미_켜져_있던_프로그램은_앞으로_나온_창으로_알아본다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "탐색기"), W(5, "계산기")], foreground=1)
    fake.on_tick = lambda f: setattr(f, "foreground", 5) if f.clock >= 0.4 else None
    assert _run(e, {"wait_window": 10})["hwnd"] == 5 and not e.failed


def test_제목을_정하면_그_글이_든_새_창만_본다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "탐색기")])
    def tick(f):
        if f.clock >= 0.4 and len(f.windows) == 1:
            f.windows.append(W(2, "새 탭 - Edge"))
        if f.clock >= 1.0 and len(f.windows) == 2:
            f.windows.append(W(3, "제목 없음 - 메모장"))
    fake.on_tick = tick
    assert _run(e, {"wait_window": 10, "wait_title": "메모장"})["hwnd"] == 3 and not e.warned


def test_그_제목_창이_전부터_있었으면_쓰되_알린다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(7, "가계부.txt - 메모장")])
    found = _run(e, {"wait_window": 10, "wait_title": "메모장"})
    assert found["hwnd"] == 7 and fake.clock >= MacroEngine.LAUNCH_EXISTING_WINDOW_GRACE_SECONDS
    assert e.warned and "실행 전부터 열려 있었습니다" in e.warned[0] and "가계부.txt" in e.warned[0] and not e.failed


def test_정지하면_실패로_세지_않고_끝난다(monkeypatch):
    e, fake = _engine(monkeypatch, [W(1, "탐색기")], foreground=1)
    fake.on_tick = lambda f: setattr(e, "is_running", False) if f.clock >= 0.4 else None
    assert _run(e, {"wait_window": 10}) is None and not e.failed and fake.clock < 1.0


def test_옛_실행과_리허설은_기다리지_않는다(monkeypatch):
    e, _fake = _engine(monkeypatch, [])
    assert _run(e, {"path": "notepad.exe"}) == "대기하지 않음"
    assert _run(e, {"wait_window": 0}) == "대기하지 않음"
    e.dry_run = True
    assert _run(e, {"wait_window": 10}) == "대기하지 않음"
    line = e._describe_action_for_dry_run({"type": "launch", "path": "notepad.exe", "wait_window": 10, "wait_title": "메모장"})
    assert "‘메모장’ 창이 표시될 때까지 최대 10초 대기" in line


def test_기다리는_동안_정지_일시정지가_먹는_길을_쓴다():
    body = CORE[CORE.index("    def _wait_for_launched_window"):CORE.index("    # ── 🌐 웹페이지 조작 (CDP)")]
    assert "self._interruptible_poll_sleep(" in body and "time.sleep(" not in body
    assert "self._now()" in body and "time.time()" not in body and "time.monotonic()" not in body


def test_서버_만들기와_고치기():
    import backend.server as server
    server.engine = MacroEngine()
    server.engine.update_status = lambda _m: None
    server.undo_history.clear()
    res = server.create_launch(server.LaunchCreateRequest(
        cycle_index=0, path="notepad.exe", wait_window=10, wait_title=" 메모장 ", on_error="stop"))
    act = server.engine.actions[res["action_id"]]
    assert (act["wait_window"], act["wait_title"], act["on_error"]) == (10.0, "메모장", "stop")
    bad = server.create_launch(server.LaunchCreateRequest(cycle_index=0, path="notepad.exe", wait_window=9999))
    assert bad["status"] == "error" and "0~600" in bad["message"]
    old = server.create_launch(server.LaunchCreateRequest(cycle_index=0, path="calc.exe"))
    assert "wait_window" not in server.engine.actions[old["action_id"]]
    server._apply_launch_wait(act, server.LaunchCreateRequest(cycle_index=0, path="x", wait_window=0))
    assert "wait_window" not in act and "wait_title" not in act


def test_스크립트로_쓰고_읽어도_남는다():
    state = {"actions": {"a": {"id": "a", "name": "메모장 열기", "type": "launch", "path": "notepad.exe",
                               "wait_window": 10.0, "wait_title": "메모장", "on_error": "stop"},
                         "b": {"id": "b", "name": "계산기", "type": "launch", "path": "calc.exe"}},
             "action_order": ["a", "b"], "cycles": [{"name": "c", "actions": [{"action_id": "a"}, {"action_id": "b"}]}],
             "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}], "variables": {}, "variable_initial": {}}
    text = script_format.generate_script(state)
    assert 'wait_window=10s wait_title="메모장" on_error=stop' in text
    back = {a["name"]: a for a in script_format.parse_script(text)["actions"].values()}
    assert (back["메모장 열기"]["wait_window"], back["메모장 열기"]["wait_title"], back["메모장 열기"]["on_error"]) == (10.0, "메모장", "stop")
    assert "wait_window" not in back["계산기"]


def test_화면과_도움말():
    assert 'id="launch-wait-on"' in HTML and 'id="launch-wait-title"' in HTML and 'id="launch-on-error"' in HTML
    assert "const waitSeconds = action ? Number(action.wait_window || 0) : 10;" in JS      # 새 실행은 켜진 채, 옛 실행은 저장된 대로
    assert "...waitBody," in JS and "이 표시될 때까지 최대 ${Number(action.wait_window)}초" in JS
    pane = HTML[HTML.index('id="help-toolkit-pane"'):HTML.index('id="help-trouble-pane"')]
    assert "창 표시 대기" in pane and "켜진 채 만들어집니다" in HTML
