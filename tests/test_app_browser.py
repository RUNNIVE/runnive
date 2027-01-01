# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 Ornel 앱 브라우저 (backend/app_browser.py) - 가짜 창 프로세스·가짜 Playwright·가짜 Win32로 확인한다.

지켜야 할 것:
  - 진짜 WebView2 창(별도 프로세스)을 "Ornel 안에 붙이기" ↔ "창으로 분리"로 **켜 둔 채** 오간다.
  - 붙어 있으면 화면이 알려 준 칸 위에 앉고, 칸이 안 보여야 하면(다른 탭·Ornel 창이 뜸) 숨는다.
  - Ornel 본창을 못 찾으면(창 없는 실행) 붙이지 않고 보통 창으로 띄운다.
  - 사용자가 창을 X로 닫으면 다음에 쓸 때 다시 띄운다.
  - Playwright는 만든 스레드에서만 쓸 수 있다 → 브라우저 조종은 **한 일꾼 스레드**에서만.
  - 리허설은 사용자가 고른 만큼만 실제로 한다.
"""
import copy
import tempfile
import threading

import pytest

import script_format
from backend.app_browser import AppBrowser, AppBrowserError


class FakeProc:
    def __init__(self):
        self.killed = False

    def poll(self):
        return 0 if self.killed else None

    def kill(self):
        self.killed = True


class FakeLauncher:
    def __init__(self):
        self.launches = []
        self.procs = []

    def launch(self, port, storage):
        self.launches.append(port)
        proc = FakeProc()
        self.procs.append(proc)
        return proc, 1000 + len(self.launches)

    commands = None
    command_reply = {"ok": True}

    def command(self, proc, name, timeout=90.0, **args):
        self.commands = (self.commands or []) + [(proc, name)]
        self.command_args = (getattr(self, "command_args", None) or []) + [dict(args, timeout=timeout)]
        return dict(self.command_reply)


class FakePage:
    def __init__(self, log, threads):
        self.log, self.threads = log, threads
        self.url = "about:blank"

    def title(self):
        self.threads.add(threading.get_ident())
        return "시험 페이지"

    def goto(self, url, **_kw):
        self.threads.add(threading.get_ident())
        self.url = url
        self.log.append(("goto", url))

    def go_back(self, **_kw):
        self.log.append(("back",))

    def go_forward(self, **_kw):
        self.log.append(("forward",))

    def reload(self, **_kw):
        self.log.append(("reload",))


class FakeCdp:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakeWindows:
    def __init__(self, host=1):
        self.host = host
        self.calls = []
        self.dead = set()
        self.minimized = False

    def is_window(self, hwnd):
        return bool(hwnd) and hwnd not in self.dead

    def is_minimized(self, hwnd):
        return self.minimized

    def embed(self, child, host):
        self.calls.append(("embed", child, host))
        return 0x14CF0000

    def detach(self, child, style, near=None):
        self.calls.append(("detach", child, style))

    def place(self, child, x, y, w, h):
        self.calls.append(("place", child, x, y, w, h))

    def hide(self, child):
        self.calls.append(("hide", child))

    def bring_front(self, child):
        self.calls.append(("front", child))


def _browser(host=1):
    log, threads = [], set()
    windows = FakeWindows(host)
    launcher = FakeLauncher()
    connects = []

    def connector(port):
        threads.add(threading.get_ident())
        connects.append(port)
        return FakeCdp(), FakePage(log, threads)

    browser = AppBrowser(profile_dir=tempfile.mkdtemp(prefix="ornel_app_browser_"), launcher=launcher,
                         connector=connector, windows=windows,
                         host_hwnd_provider=(lambda: windows.host) if host else None)
    return browser, windows, launcher, log, threads


def test_꺼져_있으면_아무것도_띄우지_않는다():
    browser, windows, launcher, *_ = _browser()
    browser.place(10, 20, 800, 600, True)
    status = browser.status()
    assert status["open"] is False and launcher.launches == [] and windows.calls == []
    browser.shutdown()


def test_켜면_Ornel_창에_붙이고_칸_위에_앉힌다():
    browser, windows, launcher, *_ = _browser()
    browser.place(240, 90, 900, 600, True)
    status = browser.open()
    assert status["open"] and status["embedded"] and status["mode"] == "embedded"
    hwnd = 1001
    assert windows.calls[0] == ("embed", hwnd, 1)
    assert ("place", hwnd, 240, 90, 900, 600) in windows.calls
    browser.shutdown()


def test_칸이_안_보여야_하면_숨고_다시_보이면_돌아온다():
    browser, windows, *_ = _browser()
    browser.place(240, 90, 900, 600, True)
    browser.open()
    windows.calls.clear()
    browser.place(240, 90, 900, 600, False)      # 다른 탭·설정 창
    assert windows.calls == [("hide", 1001)]
    browser.place(250, 100, 880, 580, True)
    assert windows.calls[-1] == ("place", 1001, 250, 100, 880, 580)
    windows.minimized = True                     # 본창을 최소화하면 안 그린다(전기 낭비)
    browser.place(250, 100, 880, 580, True)
    assert windows.calls[-1] == ("hide", 1001)
    browser.shutdown()


def test_켜_둔_채로_분리했다가_다시_붙인다():
    browser, windows, launcher, log, _ = _browser()
    browser.place(240, 90, 900, 600, True)
    browser.open()
    browser.navigate("goto", "example.com")
    status = browser.set_mode("window")
    assert status["mode"] == "window" and not status["embedded"]
    assert ("detach", 1001, 0x14CF0000) in windows.calls, "붙일 때의 원래 모양으로 복원해야 합니다"
    assert ("front", 1001) in windows.calls
    status = browser.set_mode("embedded")
    assert status["embedded"] and windows.calls[-2][0] == "embed"
    assert len(launcher.launches) == 1, "모드를 변경한다고 브라우저를 다시 켜면 페이지·로그인이 날아갑니다"
    assert ("goto", "https://example.com") in log
    browser.shutdown()


def test_Ornel_창이_없으면_보통_창으로_띄운다():
    browser, windows, *_ = _browser(host=None)
    status = browser.open()
    assert status["open"] and not status["embedded"] and status["embed_available"] is False
    assert windows.calls[0][0] == "detach" and not any(c[0] == "embed" for c in windows.calls)
    browser.shutdown()


def test_사용자가_창을_닫으면_다음에_다시_띄운다():
    browser, windows, launcher, *_ = _browser()
    browser.open()
    windows.dead.add(1001)                       # 창 모드에서 X를 눌렀다
    launcher.procs[0].killed = True
    assert browser.status()["open"] is False
    browser.run(op="goto", url="https://example.com")
    assert len(launcher.launches) == 2, "닫힌 창을 다시 표시하지 않았습니다"
    assert browser.status()["open"] is True
    browser.shutdown()


def test_켤_때마다_조종_통로_번호를_새로_고른다():
    browser, windows, launcher, *_ = _browser()
    browser.open()
    browser.close()
    browser.open()
    assert len(launcher.launches) == 2
    assert all(1024 < p < 65536 for p in launcher.launches)
    browser.shutdown()


def test_조종은_한_일꾼_스레드에서만_일어난다():
    browser, _windows, _launcher, _log, threads = _browser()
    browser.open()
    workers = [threading.Thread(target=lambda: browser.run(op="goto", url="https://a.example"))
               for _ in range(5)]
    for t in workers:
        t.start()
    for t in workers:
        t.join()
    browser.navigate("reload")
    assert len(threads) == 1, threads
    assert threading.get_ident() not in threads
    browser.shutdown()


def test_모르는_모드는_거절한다():
    browser, *_ = _browser()
    with pytest.raises(AppBrowserError):
        browser.set_mode("floating")
    browser.shutdown()


def test_끄면_프로세스를_끝내고_연결을_끊는다():
    browser, _windows, launcher, *_ = _browser()
    browser.open()
    cdp = browser._cdp
    assert browser.close()["open"] is False
    assert launcher.procs[0].killed and cdp.closed
    browser.shutdown()


# ── 엔진: 실제 실행과 리허설 ──────────────────────────────────────────────────────

class FakeAppBrowser:
    def __init__(self):
        self.runs, self.highlights, self.run_args = [], [], []
        self.fail_with = None        # run()이 이 예외를 던진다(대상 없음·이동 실패 흉내)
        self.highlight_count = 1

    def run(self, **kw):
        self.runs.append(kw["op"])
        self.run_args.append(kw)
        if self.fail_with is not None:
            raise self.fail_with
        return True, ("12,340원" if kw["op"] == "read" else None)

    def highlight(self, **kw):
        self.highlights.append((kw["target_value"], kw.get("op")))
        return self.highlight_count


def _engine(mode="read_only", origin="human"):
    from macro_core import MacroEngine
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.app_browser = FakeAppBrowser()
    engine.rehearsal_browser_mode = mode
    engine.rehearsal_origin = origin       # 서버가 앱 창의 🔍 리허설에서만 "human"으로 정한다
    engine._log_and_notify = lambda *a, **k: None
    events = []
    engine.dry_run_event_callback = events.append
    engine.is_running = True
    return engine, events


def _action(op, **kw):
    action = {"type": "browser", "name": "웹", "backend": "app", "op": op,
              "target_kind": "role", "target_role": "button", "target_value": "주문",
              "loop_mode": "once"}
    action.update(kw)
    return action


def _results(events):
    """웹 단계 리허설 결과만 (상태, 실제 실행 브라우저, 같은 브라우저인가)로."""
    return [(e["browser"]["status"], e["browser"]["actual_backend"], e["browser"]["same_browser"])
            for e in events if e.get("browser")]


def test_실제_실행은_앱_브라우저에서_돈다():
    engine, _ = _engine()
    engine._browser_control(_action("click"))
    engine._browser_control(_action("read", var_name="가격", target_kind="css", target_value=".price"))
    assert engine.app_browser.runs == ["click", "read"]
    assert engine.variables["가격"] == "12,340원"


def _rehearsing(mode="read_only", web_in_app=True, origin="human"):
    engine, events = _engine(mode, origin)
    engine.rehearsal_web_in_app = web_in_app
    engine.dry_run = True
    engine._dry_run_variable_originals = {}
    return engine, events


def test_조회는_실제_확인됨_클릭_입력은_시뮬레이션됨():
    engine, events = _rehearsing("read_only")
    engine._dry_run_simulate_action(_action("click"))
    engine._dry_run_simulate_action(_action("fill", value="x"))
    engine._dry_run_simulate_action(_action("read", var_name="가격", target_kind="css", target_value=".price"))
    engine._dry_run_simulate_action(_action("goto", url="https://example.com"))
    assert engine.app_browser.runs == ["read", "goto"], "클릭·입력을 실제로 했습니다"
    assert engine.app_browser.highlights == [("주문", "click"), ("주문", "fill")]
    assert [s for s, *_ in _results(events)] == ["simulated", "simulated", "verified", "verified"]
    text = " ".join(e["message"] for e in events)
    assert "✅ 실제 확인됨" in text and "🟦 시뮬레이션됨" in text
    assert "실제로 누르지 않았습니다" in text and "실제로 입력하지 않았습니다" in text
    assert "실제 실행과 같은 RUNNIVE 브라우저에서 확인" in text


def test_전부_실제로면_클릭도_한다():
    engine, events = _rehearsing("all")
    engine._dry_run_simulate_action(_action("click"))
    assert engine.app_browser.runs == ["click"] and engine.app_browser.highlights == []
    assert _results(events) == [("verified", "app", True)]
    assert "실제로 눌렀습니다" in events[-1]["message"]


def test_리허설에서_읽은_값은_끝나면_원래대로_돌아간다():
    engine, _ = _rehearsing("read_only")
    engine.variables = {"가격": "원래값"}
    engine._dry_run_variable_originals = dict(engine.variables)
    engine._dry_run_simulate_action(_action("read", var_name="가격", target_kind="css", target_value=".price"))
    assert engine.variables["가격"] == "12,340원"
    engine._restore_dry_run_variables()
    assert engine.variables["가격"] == "원래값"


def test_관리형_Edge_단계는_대체_브라우저에서_확인했다고_남긴다():
    engine, events = _rehearsing("read_only")
    engine._dry_run_simulate_action(_action("click", backend="managed"))
    engine._dry_run_simulate_action(_action("goto", backend="managed", url="https://example.com"))
    assert engine.app_browser.highlights == [("주문", "click")], "조회·이동만 실제로인데 클릭을 했습니다"
    assert engine.app_browser.runs == ["goto"]
    assert _results(events) == [("simulated", "managed", False), ("verified", "managed", False)]
    text = events[-1]["message"]
    assert "대체 브라우저(RUNNIVE 브라우저)에서 확인" in text and "실제 실행은 RUNNIVE가 여는 Edge 창에서" in text
    assert "그 브라우저 자체는 확인하지 않았습니다" in text


def test_디버깅_브라우저의_선택자는_처음_맞는_하나로_대신_한다():
    engine, events = _rehearsing("read_only")
    shown = []
    engine.update_status = shown.append
    engine._dry_run_simulate_action(
        {"type": "browser", "name": "가격", "backend": "cdp", "op": "read", "selector": ".price",
         "var_name": "가격", "port": 9222, "loop_mode": "once"})
    (kw,) = engine.app_browser.run_args
    # CDP는 querySelector(처음 맞는 하나)다 - Playwright가 "여러 개라 실패"로 보지 않게 한다.
    assert kw["target_kind"] == "css" and kw["target_value"] == "css=.price >> nth=0"
    assert engine.variables["가격"] == "12,340원"
    assert _results(events) == [("verified", "cdp", False)]
    assert "실제 실행은 디버깅 브라우저에서" in events[0]["message"]
    assert shown and ".price" in shown[-1] and "nth=0" not in shown[-1], "내부 선택자가 상태줄에 보입니다"


def test_대상을_못_찾으면_확인하지_못함():
    engine, events = _rehearsing("read_only")
    engine.app_browser.highlight_count = 0
    engine._dry_run_simulate_action(_action("click", backend="managed"))
    engine._dry_run_simulate_action(_action("click"))
    assert [s for s, *_ in _results(events)] == ["failed", "failed"]
    # 대신 해 보는 중이면 "실제 실행이면 실패"라고 단정하지 않는다.
    assert "실제 실행 때 열려 있을 페이지와 같은지" in events[0]["message"]
    assert "실제 실행이면 여기서 실패합니다" in events[1]["message"]


def test_조회가_실패하면_확인하지_못함이고_성공이라고_하지_않는다():
    engine, events = _rehearsing("read_only")
    engine.app_browser.fail_with = LookupError("'#없는것'에 맞는 대상이 없습니다.")
    engine._dry_run_simulate_action(
        {"type": "browser", "name": "읽기", "backend": "cdp", "op": "read", "selector": "#없는것",
         "loop_mode": "once"})
    assert _results(events) == [("failed", "cdp", False)]
    assert "#없는것" in events[-1]["message"] and "✅" not in events[-1]["message"]


def test_리허설에서_못_한_것은_실행_실패로_기록하지_않는다():
    """실패 카드가 뜨면 대신 해 본 단계의 실제 브라우저까지 실패한 것처럼 보인다."""
    from macro_core import MacroTriggerException
    engine, events = _rehearsing("read_only")
    recorded = []
    engine._record_failure = lambda *a, **k: recorded.append(a)
    engine.app_browser.fail_with = LookupError("없습니다")
    engine._dry_run_simulate_action(_action("read", backend="managed"))
    assert recorded == [] and _results(events) == [("failed", "managed", False)]
    assert engine.is_running, "'계속 진행' 단계인데 리허설이 정지했습니다"
    with pytest.raises(MacroTriggerException):
        engine._dry_run_simulate_action(_action("read", backend="managed", on_error="stop"))
    assert recorded == [] and not engine.is_running
    assert "리허설도 여기서 정지합니다" in events[-1]["message"]


def test_확인하지_못한_까닭은_개발자_말이_아니라_쉬운_말로():
    engine, events = _rehearsing("read_only")
    engine.app_browser.fail_with = TimeoutError(
        'Locator.wait_for: Timeout 2000ms exceeded.\nCall log:\n  - waiting for locator("#submit").first')
    engine._dry_run_simulate_action(_action("read", target_kind="css", target_value="#submit"))
    message = events[-1]["message"]
    assert "제한 시간(10초) 안에 대상이 나타나지 않았거나 누를 수 있는 상태가 되지 않았습니다" in message
    assert "Locator" not in message and "Call log" not in message
    engine.app_browser.fail_with = RuntimeError("Page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:1/")
    engine._dry_run_simulate_action(_action("goto", url="http://127.0.0.1:1/"))
    assert "페이지를 열지 못했습니다 (ERR_CONNECTION_REFUSED)" in events[-1]["message"]


def test_스크립트_실행은_미지원으로_건너뜀():
    engine, events = _rehearsing("all")
    engine._dry_run_simulate_action(
        {"type": "browser", "name": "s", "backend": "cdp", "op": "eval", "script": "1", "loop_mode": "once"})
    assert engine.app_browser.runs == []
    assert _results(events) == [("skipped", "cdp", False)]
    assert "지원하지 않습니다" in events[-1]["message"]


def test_설정을_끄면_다른_방식은_건너뛰고_Ornel_브라우저_단계는_그대로():
    engine, events = _rehearsing("all", web_in_app=False)
    engine._dry_run_simulate_action(_action("click", backend="managed"))
    engine._dry_run_simulate_action(_action("click"))
    assert engine.app_browser.runs == ["click"]
    assert [s for s, *_ in _results(events)] == ["skipped", "verified"]


def test_AI_리허설은_웹_단계를_모두_건너뛰고_브라우저를_건드리지_않는다():
    from macro_core import MacroEngine
    assert MacroEngine().rehearsal_origin == "agent", "시작 경로가 정하지 않으면 AI로 본다"
    engine, events = _rehearsing("all", origin="agent")
    for backend in ("app", "managed", "cdp"):
        engine._dry_run_simulate_action(_action("click", backend=backend, selector="#x"))
        engine._dry_run_simulate_action(_action("goto", backend=backend, url="https://example.com"))
    assert engine.app_browser.runs == [] and engine.app_browser.highlights == [], \
        "AI 리허설이 사용자가 보는 RUNNIVE 브라우저를 움직였습니다"
    assert {s for s, *_ in _results(events)} == {"skipped"}
    assert all("AI 리허설에서는 사용자가 보는 RUNNIVE 브라우저를 조작하지 않습니다" in e["message"]
               for e in events if e.get("browser"))


def test_Ornel_브라우저가_없으면_건너뜀():
    engine, events = _rehearsing("all")
    engine.app_browser = None
    engine._dry_run_simulate_action(_action("click", backend="managed"))
    assert _results(events) == [("skipped", "managed", False)]


def test_리허설_시작_경로가_사람과_AI를_가른다(monkeypatch):
    """앱 창(Origin 있음)에서 누른 🔍 리허설만 사람이다. 같은 주소를 부르는 AI·명령줄은 아니다."""
    server = _fresh_server()
    seen = []
    monkeypatch.setattr(server.engine, "start_macro", lambda **kw: seen.append(server.engine.rehearsal_origin) or True)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)

    class Req:
        def __init__(self, origin=None):
            self.headers = {"origin": origin} if origin else {}
    server.start_engine(server.EngineStartRequest(dry_run=True), Req(next(iter(server.LOCAL_ORIGINS))))
    server.engine.is_running = False
    server.start_engine(server.EngineStartRequest(dry_run=True), Req())
    server.engine.is_running = False
    server.start_engine(server.EngineStartRequest(dry_run=True))
    assert seen == ["human", "agent", "agent"]


def test_매크로가_쓰면_화면이_패널을_열_수_있게_횟수를_센다():
    browser, *_ = _browser()
    assert browser.status()["macro_uses"] == 0
    browser.open()
    assert browser.status()["macro_uses"] == 0, "사용자가 연 것까지 세면 패널이 엉뚱할 때 열립니다"
    browser.run(op="goto", url="https://example.com")
    assert browser.status()["macro_uses"] == 1
    browser.shutdown()


def test_앱_브라우저가_없는_실행은_실패로_알린다():
    engine, _ = _engine()
    engine.app_browser = None
    failures = []
    engine._browser_failed = lambda action, label, op, exc: failures.append(str(exc))
    engine._browser_control(_action("click"))
    assert failures and "RUNNIVE 안 브라우저" in failures[0]


# ── 스크립트와 서버 ───────────────────────────────────────────────────────────────

def test_backend_app은_스크립트를_다녀와도_같다():
    state = {"actions": {"a": {"id": "a", **_action("click"), "timeout": 5, "timeout_unit": "s"}},
             "action_order": ["a"], "cycles": [{"name": "c", "actions": [{"action_id": "a"}]}],
             "conditions": [], "variables": {}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    assets = tempfile.mkdtemp(prefix="ornel_app_rt_")
    text = script_format.generate_script(copy.deepcopy(state), assets_dir=assets)
    assert "backend=app" in text
    (action,) = script_format.parse_script(text, assets_dir=assets)["actions"].values()
    assert action["backend"] == "app" and action["target_value"] == "주문"
    with pytest.raises(script_format.ScriptParseError):
        script_format.parse_script(
            'cycle "c":\n    browser "x" op=eval backend=app script="1" into="v"\n', assets_dir=assets)


def _fresh_server():
    import backend.server as server
    from macro_core import MacroEngine
    server.engine = MacroEngine()
    server.engine.update_status = lambda _m: None
    server.undo_history.clear()
    server._undo_loose_pending = None
    return server


def test_창에서_앱_브라우저_액션을_만들고_방식을_바꾼다():
    server = _fresh_server()
    res = server.create_browser(server.BrowserCreateRequest(
        cycle_index=0, op="click", backend="app", target_kind="text", target_value="로그인", port=9333))
    assert res["status"] == "created", res
    aid = res["action_id"]
    action = server.engine.actions[aid]
    assert action["backend"] == "app" and "port" not in action
    res = server.edit_action(server.ActionEditRequest(action_id=aid, backend="managed",
                                                      target_kind="text", target_value="로그인"))
    assert res["status"] == "updated" and server.engine.actions[aid]["backend"] == "managed"


def test_리허설_방식_설정은_두_값만_받는다(monkeypatch):
    server = _fresh_server()
    saved = {}
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, **saved))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: saved.update(cfg))
    assert server.set_app_settings(server.AppSettingsRequest(rehearsal_browser_mode="all"))["status"] == "ok"
    assert server.engine.rehearsal_browser_mode == "all"
    bad = server.set_app_settings(server.AppSettingsRequest(rehearsal_browser_mode="everything"))
    assert bad["status"] == "error" and saved["rehearsal_browser_mode"] == "all"


def test_다른_방식_대신_해_보기는_기본_켜짐이고_끌_수_있다(monkeypatch):
    server = _fresh_server()
    saved = {}
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, **saved))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: saved.update(cfg))
    assert server.set_app_settings(server.AppSettingsRequest())["status"] == "ok"
    assert server.engine.rehearsal_web_in_app is True
    assert server.set_app_settings(server.AppSettingsRequest(rehearsal_web_in_app=False))["status"] == "ok"
    assert server.engine.rehearsal_web_in_app is False and saved["rehearsal_web_in_app"] is False


def test_서버의_모드_바꾸기는_기억되고_칸_위치를_넘긴다(monkeypatch):
    server = _fresh_server()
    browser, windows, *_ = _browser()
    monkeypatch.setattr(server, "app_browser", browser)
    saved = {}
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, **saved))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: saved.update(cfg))
    assert server.app_browser_mode(server.AppBrowserModeRequest(mode="window"))["mode"] == "window"
    assert saved["app_browser_mode"] == "window"
    assert server.app_browser_mode(server.AppBrowserModeRequest(mode="x"))["status"] == "error"
    assert saved["app_browser_mode"] == "window"
    res = server.app_browser_place(server.AppBrowserPlaceRequest(x=1, y=2, w=300, h=200, visible=True))
    assert res["status"] == "ok"
    browser.shutdown()


# ── 🧹 브라우저 데이터 지우기 ───────────────────────────────────────────────────────

def test_데이터_지우기는_창_프로세스의_공식_기능을_부르고_보던_페이지를_새로_읽는다():
    browser, _windows, launcher, log, _ = _browser()
    browser.navigate("goto", "https://example.com/login")
    browser.clear_data()
    assert launcher.commands == [(launcher.procs[0], "clear-browsing-data")]
    assert log[-1] == ("reload",), "삭제한 뒤 로그아웃된 모습을 표시하지 않았습니다"
    assert browser.status()["open"] and len(launcher.launches) == 1
    browser.shutdown()


def test_꺼져_있으면_잠깐_켜서_지우고_다시_끈다():
    browser, _windows, launcher, _log, _ = _browser()
    status = browser.clear_data()
    assert launcher.commands and len(launcher.launches) == 1
    assert status["open"] is False and launcher.procs[0].killed
    browser.shutdown()


def test_지우기에_실패하면_성공이라고_하지_않는다():
    browser, _windows, launcher, _log, _ = _browser()
    launcher.command_reply = {"ok": False, "error": "프로필을 사용할 수 없습니다"}
    with pytest.raises(AppBrowserError) as caught:
        browser.clear_data()
    assert "프로필을 사용할 수 없습니다" in caught.value.message
    browser.shutdown()


def test_명령_통로는_보낸_명령의_답만_받는다():
    import io
    import json
    import queue
    from backend.app_browser import ProcessLauncher

    class Stdin(io.StringIO):
        def flush(self):
            sent = json.loads(self.getvalue().splitlines()[-1])
            proc.ornel_replies.put({"id": "남의-답", "ok": False})
            proc.ornel_replies.put({"id": sent["id"], "ok": True, "cmd": sent["cmd"]})

    class Proc:
        stdin = Stdin()
        ornel_replies = queue.Queue()

        def poll(self):
            return None
    proc = Proc()
    reply = ProcessLauncher().command(proc, "clear-browsing-data", timeout=3)
    assert reply["ok"] and reply["cmd"] == "clear-browsing-data"


def test_데이터_지우기는_Ornel_화면에서만(monkeypatch):
    import backend.server as server
    called = []
    monkeypatch.setattr(server.app_browser, "clear_data", lambda: called.append(1) or {"open": False})

    class Req:
        def __init__(self, origin=None):
            self.headers = {"origin": origin} if origin else {}
    assert server.app_browser_clear_data(Req()).status_code == 403 and called == []
    assert server.app_browser_clear_data(Req(next(iter(server.LOCAL_ORIGINS))))["status"] == "ok"


# ── 클릭·입력 리허설은 실제 실행과 같은 제한 시간으로 기다린다 ─────────────────────────────

def test_클릭_리허설은_단계의_제한_시간을_넘겨_기다린다():
    engine, events = _rehearsing("read_only")
    seen = []
    engine.app_browser.highlight = lambda **kw: seen.append(kw["timeout"]) or 1
    engine._dry_run_simulate_action(_action("click", timeout=3, timeout_unit="s"))
    engine._dry_run_simulate_action(_action("fill", value="x", timeout=500, timeout_unit="ms"))
    assert seen == [3.0, 0.5]
    assert [s for s, *_ in _results(events)] == ["simulated", "simulated"]


def test_시간_안에_안_뜨면_확인하지_못함과_쉬운_까닭():
    engine, events = _rehearsing("read_only")

    def late(**kw):
        raise TimeoutError("'구매'이(가) 2초 안에 나타나지 않았습니다.")
    engine.app_browser.highlight = late
    engine._dry_run_simulate_action(_action("click", target_value="구매", timeout=2))
    assert _results(events) == [("failed", "app", True)]
    assert "'구매'이(가) 2초 안에 나타나지 않았습니다" in events[-1]["message"]


def test_스크립트_단계는_이름으로_보이고_스크립트_글은_안_보인다():
    engine, events = _rehearsing("read_only")
    secret_script = "document.querySelector('#pw').value"
    for action in (
            {"type": "browser", "name": "로그인 상태 확인", "backend": "cdp", "op": "eval",
             "script": secret_script, "loop_mode": "once"},
            {"type": "browser", "backend": "cdp", "op": "eval", "script": secret_script,
             "var_name": "상태", "loop_mode": "once"},
            {"type": "browser", "backend": "cdp", "op": "eval", "script": secret_script, "loop_mode": "once"}):
        engine._dry_run_simulate_action(action)
    texts = [e["message"] for e in events if e.get("browser")]
    assert "스크립트 실행: 로그인 상태 확인" in texts[0] and "— 로그인 상태 확인" not in texts[0]
    assert '스크립트 실행: 결과를 변수 "상태"에 저장하는 스크립트' in texts[1]
    assert "스크립트 실행: 이름 없는 스크립트" in texts[2]
    assert all(secret_script not in t for t in texts)
    assert all("지원하지 않습니다" in t for t in texts)


# ── "로그인 유지: Ornel 끌 때까지" ────────────────────────────────────────────────

import os as _os
from backend.app_browser import SESSION_MARKER


def test_Ornel_끌_때까지면_닫기_전에_사이트_세션만_지운다():
    browser, _windows, launcher, _log, _ = _browser()
    browser.keep_cookies = False
    browser.navigate("goto", "https://example.com/login")
    marker = _os.path.join(browser._storage, SESSION_MARKER)
    assert _os.path.exists(marker), "삭제할 것이 생겼는데 표시가 없습니다(갑자기 꺼지면 다음에 못 삭제합니다)"
    browser.shutdown()
    assert launcher.commands == [(launcher.procs[0], "clear-browsing-data")]
    assert launcher.command_args[0]["kinds"] == "site-session", "수동 전체 삭제와 같은 범위를 사용했습니다"
    assert launcher.command_args[0]["timeout"] <= 10, "앱 종료를 오래 차단할 수 있습니다"
    assert launcher.procs[0].killed and not _os.path.exists(marker)


def test_계속이면_닫을_때_아무것도_지우지_않는다():
    browser, _windows, launcher, _log, _ = _browser()
    browser.navigate("goto", "https://example.com/login")
    browser.shutdown()
    assert not launcher.commands


def test_못_지우면_표시를_남기고_다음에_켤_때_먼저_지운다():
    browser, _windows, launcher, _log, _ = _browser()
    logged = []
    browser.log = logged.append
    browser.keep_cookies = False
    browser.navigate("goto", "https://example.com")
    launcher.command_reply = {"ok": False, "error": "프로필이 바쁩니다"}
    browser.close()
    marker = _os.path.join(browser._storage, SESSION_MARKER)
    assert _os.path.exists(marker) and any("프로필이 바쁩니다" in m for m in logged)
    assert launcher.procs[0].killed, "삭제에 실패해도 창은 닫혀야 합니다(종료를 차단하지 않음)"
    launcher.command_reply = {"ok": True}
    browser.navigate("goto", "https://example.com")       # 다시 켠다
    assert launcher.commands[-1] == (launcher.procs[1], "clear-browsing-data")
    assert launcher.command_args[-1]["kinds"] == "site-session"
    browser.keep_cookies = True                             # "계속"으로 바꾸면 예약도 거둔다
    assert not _os.path.exists(marker)
    browser.shutdown()


def test_수동_전체_지우기는_범위를_좁히지_않는다():
    browser, _windows, launcher, _log, _ = _browser()
    browser.clear_data()
    assert "kinds" not in launcher.command_args[0], "수동 삭제가 사이트 세션만 삭제했습니다"
    browser.shutdown()


def test_일이_TimeoutError로_끝나면_기다리지_않고_바로_올린다():
    """파이썬 3.11부터 "아직 안 끝남"과 내장 TimeoutError가 같다 - 섞으면 상한(수십 초)까지 멈춘다."""
    import time
    browser, *_ = _browser()

    def late():
        raise TimeoutError("'구매'이(가) 3초 안에 나타나지 않았습니다.")
    started = time.monotonic()
    with pytest.raises(TimeoutError, match="3초 안에"):
        browser._call(late, timeout=30)
    assert time.monotonic() - started < 2
    browser.shutdown()


def test_정지_직후_다시_시작해도_앞_실행의_기다림은_되살아나지_않는다():
    """브라우저 일꾼은 하나다. 앞 실행의 기다림이 새 실행의 is_running=True를 보고 계속 기다리면
    다음 실행의 첫 단계가 그 뒤에 줄을 선다(실측 29.5초)."""
    engine, _ = _rehearsing("read_only")
    checks = []
    engine.app_browser.highlight = lambda **kw: checks.append(kw["should_continue"]) or 1
    engine._dry_run_simulate_action(_action("click"))
    old_check = checks[-1]
    assert old_check() is True
    engine.is_running = False                       # 정지
    engine._run_generation += 1                     # 곧바로 다음 실행 시작(start_macro가 하는 일)
    engine.is_running = True
    assert old_check() is False, "앞 실행의 기다림이 새 실행을 보고 되살아납니다"
    seen = []
    engine.app_browser.run = lambda **kw: seen.append(kw["should_continue"]) or (True, None)
    engine._browser_control(_action("click"))       # 실제 실행 쪽도 같은 규칙
    assert seen[-1]() is True
    engine._run_generation += 1
    assert seen[-1]() is False


def test_꺼_두면_창도_조종_통로도_열지_않는다():
    """보안 점검 3번(2026-11-29): 이 브라우저의 조종 통로(디버깅 포트)에는 같은 PC의 다른 Windows 계정도 붙을 수 있다.
    ⚙️ 설정 → 실행 → RUNNIVE 브라우저 쓰기를 끄면 창(=통로)을 아예 띄우지 않고 까닭을 말한다."""
    browser, _windows, launcher, _log, _threads = _browser()
    browser.enabled = False
    with pytest.raises(AppBrowserError) as caught:
        browser.open("https://example.com")
    assert caught.value.code == "app_browser_disabled"
    assert launcher.launches == [], "꺼 두었는데 브라우저 창을 표시했다"
    assert browser.status()["enabled"] is False
    browser.enabled = True
    browser.open()
    assert len(launcher.launches) == 1


def test_설정을_끄면_켜져_있던_브라우저를_닫고_다시_열지_않는다(monkeypatch):
    import backend.server as srv
    closed = []
    monkeypatch.setattr(srv.app_browser, "close", lambda clear_session=True: closed.append(clear_session))
    monkeypatch.setattr(srv.app_browser, "enabled", True)
    cfg = dict(srv._APP_SETTINGS_DEFAULT)
    assert cfg["app_browser_enabled"] is True, "기본은 켜짐"
    cfg["app_browser_enabled"] = False
    srv._apply_app_settings_to_engine(cfg)
    assert closed == [False], "로그인은 삭제하지 않고 창만 닫는다"
    assert srv.app_browser.enabled is False
    if srv.engine is not None:
        assert srv.engine.rehearsal_web_in_app is False, "꺼 두면 리허설에서도 이 브라우저를 대신 사용하지 않는다"
    cfg["app_browser_enabled"] = True
    srv._apply_app_settings_to_engine(cfg)
    assert srv.app_browser.enabled is True and closed == [False]
