# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 B그룹 남은 것 - 사람과 같은 PC.

B2 화면 권한은 첫 요청 때 앱에서 묻고, 영역 없이 보면 맨 앞 창만 / B3 실행 일지에 누가 멈췄는지 /
B6 잡으면 '일시정지'와 키보드 알아채기 / B7 숨은 Ornel의 트레이 아이콘·로그인하면 켜기.
"""
import json
import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest


def _req(origin=None, app=False):
    from starlette.requests import Request
    headers = [(b"origin", origin.encode())] if origin else []
    if app:
        headers.append((b"x-ornel-app", b"1"))
    return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})


# ---------------------------------------------------------------- B2
def test_새_연결은_화면_권한이_꺼진_채_시작한다(tmp_path):
    from backend.agent_connections import AgentConnectionManager
    store = AgentConnectionManager(str(tmp_path), ROOT)
    record = store._ensure_record("claude")
    assert "capture" not in record["permissions"] and "run" in record["permissions"]


def test_화면을_보려_하면_묻고_허락하면_권한을_켠다(tmp_path, monkeypatch):
    import backend.server as server
    from backend.agent_connections import AgentConnectionManager
    store = AgentConnectionManager(str(tmp_path), ROOT)
    store._ensure_record("claude")
    monkeypatch.setattr(server, "agent_connections", store)
    monkeypatch.setattr(server, "_CAPTURE_REQUESTS", {})
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    res = server._request_capture_permission("claude")
    body = json.loads(res.body)
    assert res.status_code == 403 and body["code"] == "capture_permission_requested"
    pending = server.local_pending_capture_request(_req(app=True))["pending"]
    assert pending == {"connection": "claude", "label": "Claude Desktop"}
    blocked = server.local_answer_capture_request(
        server.CaptureRequestAnswer(connection="claude", approved=True), _req())
    assert getattr(blocked, "status_code", 200) == 403                 # AI가 스스로 허락하지 못한다
    origin = sorted(server.LOCAL_ORIGINS)[0]
    done = server.local_answer_capture_request(
        server.CaptureRequestAnswer(connection="claude", approved=True), _req(origin))
    assert done["status"] == "approved" and "capture" in store.permissions_for_client("claude")
    assert server.local_pending_capture_request(_req(app=True))["pending"] is None


def test_거절하면_권한은_그대로(tmp_path, monkeypatch):
    import backend.server as server
    from backend.agent_connections import AgentConnectionManager
    store = AgentConnectionManager(str(tmp_path), ROOT)
    store._ensure_record("codex")
    monkeypatch.setattr(server, "agent_connections", store)
    monkeypatch.setattr(server, "_CAPTURE_REQUESTS", {"codex": {"at": time.time()}})
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    origin = sorted(server.LOCAL_ORIGINS)[0]
    assert server.local_answer_capture_request(
        server.CaptureRequestAnswer(connection="codex", approved=False), _req(origin))["status"] == "denied"
    assert "capture" not in store.permissions_for_client("codex")


def test_영역_없이_보면_맨_앞_창만(monkeypatch):
    import backend.server as server
    import window_utils
    monkeypatch.setattr(server, "_load_app_settings", lambda: {"agent_observe_scope": "front"})
    monkeypatch.setattr(window_utils, "foreground_window_rect", lambda: (-8, -8, 500, 400))
    monkeypatch.setattr(window_utils, "virtual_screen_origin", lambda: (0, 0))
    region, where = server._agent_observe_region(None)
    assert where == "맨 앞 창" and region[0] == 0 and region[1] == 0 and region[2:] == [500, 400]
    assert server._agent_observe_region([1, 2, 3, 4]) == ([1, 2, 3, 4], "선택한 영역")
    monkeypatch.setattr(server, "_load_app_settings", lambda: {"agent_observe_scope": "all"})
    assert server._agent_observe_region(None) == (None, "모든 모니터")


def test_범위는_앱_창에서만_바꾼다(monkeypatch):
    import backend.server as server
    res = server.local_set_agent_observe_scope(server.AgentObserveScopeRequest(scope="all"), _req())
    assert getattr(res, "status_code", 200) == 403
    assert "agent_observe_scope" in server._DESKTOP_ONLY_APP_SETTINGS
    assert server._APP_SETTINGS_DEFAULT["agent_observe_scope"] == "front"


def test_미들웨어가_화면_권한이_없으면_묻는다():
    import inspect
    import backend.server as server
    src = inspect.getsource(server._protect_agent_api)
    # 명령줄 열쇠(local)도 묻는다(2026-12-01 보안 검토 - tests/test_security_round2.py)
    assert 'if required == "capture" and required not in permissions:' in src


# ---------------------------------------------------------------- B3
def test_일지에_누가_멈췄는지(tmp_path):
    from backend.run_journal import RunJournal, build_digest, digest_text
    journal = RunJournal(str(tmp_path))
    for who in ("F10", "텔레그램 ⏹", "F10"):
        journal.begin("정산")
        journal.end("stopped", stopped_by=who)
    entries = journal.entries(0, time.time() + 10)
    assert [e["stopped_by"] for e in entries] == ["F10", "텔레그램 ⏹", "F10"]
    digest = build_digest(start=0, end=time.time() + 10, human_runs=entries)
    assert digest["runs"]["stopped_by"] == {"F10": 2, "텔레그램 ⏹": 1}
    assert "(F10 2, 텔레그램 ⏹ 1)" in digest_text(digest)


def test_서버의_정지_길마다_누가를_남긴다(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "_USER_STOP_BY", {"who": "", "next": ""})
    server._mark_user_stop("■ 정지")
    assert server._USER_STOP_BY["who"] == "■ 정지"
    called = []
    monkeypatch.setitem(server._HOTKEY_HANDLERS, "stop", lambda: (called.append(1), server._mark_user_stop("F10")))
    server._stop_by("텔레그램 ⏹")
    assert called and server._USER_STOP_BY["who"] == "텔레그램 ⏹"
    ended = []

    class _Journal:
        def started_at(self):
            return 1.0

        def end(self, outcome, **kw):
            ended.append((outcome, kw.get("stopped_by")))
    monkeypatch.setattr(server, "run_journal", _Journal())
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=False, last_failure=None,
                                                                 stop_cause="마우스 잡음"))
    monkeypatch.setattr(server, "_USER_STOP_AT", 0.0)
    server._settle_run_journal()
    assert ended == [("stopped", "마우스 잡음")]


# ---------------------------------------------------------------- B6
@pytest.fixture(autouse=True)
def _no_key_held_on_this_pc(monkeypatch):
    # 시험 돌리는 동안 이 PC에서 사람이 키를 누르고 있어도 결과가 흔들리지 않게(실측: 전체 시험 중 한 번 실패).
    import window_utils
    monkeypatch.setattr(window_utils, "keys_held", lambda: set())


def _engine(**kw):
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.stop_on_user_input = True
    for k, v in kw.items():
        setattr(eng, k, v)
    return eng


def test_잡으면_일시정지를_고르면_멈추지_않는다(monkeypatch):
    eng = _engine(takeover_pause=True)
    calls = []
    monkeypatch.setattr(eng, "pause_macro", lambda: calls.append("pause"))
    monkeypatch.setattr(eng, "stop_macro", lambda: calls.append("stop"))
    assert eng._stop_for_user_takeover() is False and calls == ["pause"]
    eng.takeover_pause = False
    assert eng._stop_for_user_takeover() is True and calls[-1] == "stop" and eng.stop_cause == "마우스 잡음"


def test_커서가_그대로인데_키를_치면_0_5초_뒤에_잡은_것으로(monkeypatch):
    import window_utils
    eng = _engine(is_running=True)
    eng._pause_gate.set()
    tick = {"v": 1000}
    monkeypatch.setattr(window_utils, "last_input_tick", lambda: tick["v"])
    monkeypatch.setattr(eng, "_pointer_now", lambda: (100, 100))
    clock = {"t": 50.0}
    monkeypatch.setattr("macro_core.time.monotonic", lambda: clock["t"])
    anchor = eng._takeover_anchor()
    assert eng._user_took_over(anchor) is False
    tick["v"] = 1500                                        # 키보드를 쳤다
    assert eng._user_took_over(anchor) is False             # 바로는 아니다(Pause·F10일 수 있다)
    clock["t"] += 0.6
    assert eng._user_took_over(anchor) is True


def test_일시정지_직후_키는_잡은_게_아니다(monkeypatch):
    import window_utils
    eng = _engine(is_running=True)
    eng._pause_gate.set()
    tick = {"v": 1000}
    monkeypatch.setattr(window_utils, "last_input_tick", lambda: tick["v"])
    monkeypatch.setattr(eng, "_pointer_now", lambda: (100, 100))
    clock = {"t": 50.0}
    monkeypatch.setattr("macro_core.time.monotonic", lambda: clock["t"])
    anchor = eng._takeover_anchor()
    eng._pause_changed_mono = clock["t"]                    # Pause로 이어 하기를 막 눌렀다
    tick["v"] = 1200                                        # 그 Pause 키를 뗀 입력
    assert eng._user_took_over(anchor) is False
    clock["t"] += 0.7
    assert eng._user_took_over(anchor) is False
    clock["t"] += 0.7
    assert eng._user_took_over(anchor) is False             # 그 입력은 기준이 됐다 - 새 입력이 없다


def test_손떨림으로_조금_움직였을_땐_키_기준을_옮긴다(monkeypatch):
    import window_utils
    eng = _engine(is_running=True)
    eng._pause_gate.set()
    tick = {"v": 1000}
    pos = {"v": (100, 100)}
    monkeypatch.setattr(window_utils, "last_input_tick", lambda: tick["v"])
    monkeypatch.setattr(eng, "_pointer_now", lambda: pos["v"])
    clock = {"t": 50.0}
    monkeypatch.setattr("macro_core.time.monotonic", lambda: clock["t"])
    anchor = eng._takeover_anchor()
    pos["v"], tick["v"] = (103, 101), 1100                  # 3px 흔들림 - 마우스 입력
    assert eng._user_took_over(anchor) is False
    clock["t"] += 1.0
    assert eng._user_took_over(anchor) is False


def test_잡으면_일시정지는_매크로_파일에_남고_스크립트로_오간다(tmp_path):
    from macro_core import MacroEngine
    import script_format
    eng = MacroEngine()
    eng.stop_on_user_input = True
    eng.takeover_pause = True
    data = eng.macro_data_dict()
    assert data["takeover_pause"] is True
    text = script_format.generate_script(data, assets_dir=str(tmp_path))
    assert "takeover_pause=on" in text
    back = script_format.parse_script(text, assets_dir=str(tmp_path))
    assert back["takeover_pause"] is True and back["stop_on_user_input"] is True


# ---------------------------------------------------------------- B7
def test_로그인하면_켜기_압축본은_레지스트리_Run(monkeypatch):
    from backend import startup_launch
    store = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER=1, REG_SZ=1,
        OpenKey=lambda root, path: _Key() if startup_launch.RUN_VALUE in store or True else None,
        CreateKey=lambda root, path: _Key(),
        QueryValueEx=lambda key, name: (store[name], 1) if name in store else (_ for _ in ()).throw(FileNotFoundError()),
        SetValueEx=lambda key, name, _r, _t, value: store.__setitem__(name, value),
        DeleteValue=lambda key, name: store.pop(name) if name in store else (_ for _ in ()).throw(FileNotFoundError()))
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(startup_launch, "_packaged", lambda: False)
    monkeypatch.delenv("ORNEL_DATA_DIR", raising=False)
    assert startup_launch.state(ROOT)["enabled"] is False
    on = startup_launch.set_enabled(ROOT, True)
    assert on["enabled"] is True and store["Ornel"].endswith("--startup")
    assert startup_launch.set_enabled(ROOT, False)["enabled"] is False and "Ornel" not in store
    # 다른 데이터 폴더로 켠 Ornel(시험 앱)은 진짜 시작 프로그램을 건드리지 않는다 - 켜기도 끄기도(2026-11-22 12차 시험이 실제로 남겼다)
    store["Ornel"] = "사용자의 진짜 Ornel"
    monkeypatch.setenv("ORNEL_DATA_DIR", "C:/temp/시험")
    for enabled in (True, False):
        result = startup_launch.set_enabled(ROOT, enabled)
        assert result["enabled"] is False and "시험용" in result["message"]
        assert store["Ornel"] == "사용자의 진짜 Ornel"


def test_스토어판은_사용자가_끈_것을_대신_켜지_않고_안내한다(monkeypatch):
    from backend import startup_launch

    class _Task:
        state = 1

        def request_enable_async(self):
            async def _done():
                return 1
            return _done()

        def disable(self):
            self.state = 0
    monkeypatch.setattr(startup_launch, "_packaged", lambda: True)
    monkeypatch.setattr(startup_launch, "_store_task", lambda: _Task())
    result = startup_launch.set_enabled(ROOT, True)
    assert result["enabled"] is False and "시작 프로그램" in result["message"]


def test_로그인_때_켜졌는지(monkeypatch):
    from backend import startup_launch
    assert startup_launch.launched_at_sign_in(["--startup"]) is True
    monkeypatch.setattr(startup_launch, "_packaged", lambda: False)
    assert startup_launch.launched_at_sign_in([]) is False


def test_로그인하면_켜기는_앱_창에서만():
    import backend.server as server
    res = server.set_start_at_signin(server.StartAtSignInRequest(enabled=True), _req())
    assert getattr(res, "status_code", 200) == 403


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 알림 영역")
def test_트레이_아이콘을_진짜로_올리고_내린다():
    from backend.tray_icon import TrayIcon
    tray = TrayIcon(on_open=lambda: None, on_quit=lambda: None, tooltip="Ornel 시험")
    try:
        assert tray.show() is True and tray.visible
    finally:
        tray.hide()
    assert not tray.visible


def test_숨어_있을_때만_트레이를_두고_창을_열면_내린다(monkeypatch):
    import inspect
    import backend.server as server
    shown = []
    monkeypatch.setattr(server.TRAY, "show", lambda: shown.append(1) or True)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    server.show_tray_while_hidden()
    assert shown == []
    monkeypatch.setattr(server, "window_hidden_from_user", True)
    server.show_tray_while_hidden()
    assert shown == [1]
    assert "hide_tray()" in inspect.getsource(server.local_show_app_window)
    main_src = open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    assert "server.show_tray_while_hidden()" in main_src and "server.hide_tray()" in main_src


def test_화면_문구():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    for text in ("set-start-at-signin", "global-takeover-action", "ro-takeover-action",
                 'name="agent-observe-scope"', "AI가 화면을 보려고 합니다", "정지한 방법(F10"):
        assert text in html
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "pollCaptureRequest" in js and "settings/start-at-signin" in js and "stopped_by" in js
