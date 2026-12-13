# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💻 PC 화면 알림 (🔔 알림 액션의 desktop, 2026-11-22).

대리 사용자 9차 a: 알림이 휴대폰(Discord·Telegram)뿐이라 연결하지 않은 사람에게는 로그에만 남았다.
지키는 선:
  - desktop을 켠 액션만 띄운다(예전 파일은 칸이 없으니 안 띄운다)
  - 못 띄워도 매크로는 계속 가고, 까닭은 한 번만 말한다
  - **띄우기 전에 가린다** - 알림 센터에 남은 글은 이 PC를 쓰는 누구나 본다
  - 리허설에서는 띄우지 않는다
  - 저장했다 열어도 남는다(.ams 왕복)
"""
import ast
import asyncio
import pathlib

import script_format
from macro_core import MacroEngine

ROOT = pathlib.Path(__file__).resolve().parents[1]
SECRET = "S3cretDesk-xyz789"


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    return engine


def test_켠_액션만_PC_화면에_띄운다():
    engine = _engine()
    shown = []
    engine.desktop_notify_callback = lambda title, msg: shown.append((title, msg)) or True
    engine._notify_action({"type": "notify", "name": "끝", "message": "백업 완료", "remote": False,
                           "desktop": True})
    engine._notify_action({"type": "notify", "name": "조용", "message": "로그만", "remote": False})
    assert shown == [("끝", "백업 완료")], shown


def test_원격과_PC_화면을_함께_켜면_둘_다_간다():
    engine = _engine()
    shown, sent = [], []
    engine.desktop_notify_callback = lambda title, msg: shown.append(msg) or True
    engine.notify_alert_callback = lambda msg, shot=None: sent.append(msg)
    engine._notify_action({"type": "notify", "name": "a", "message": "둘 다", "desktop": True})
    assert shown == ["둘 다"] and sent == ["둘 다"], (shown, sent)


def test_못_띄우면_한_번만_알리고_계속_간다():
    engine = _engine()
    warned = []
    engine._warn_step = lambda context, exc, once_key=None: warned.append((context, once_key))
    engine.desktop_notify_callback = lambda title, msg: False
    for _ in range(2):
        engine._notify_action({"type": "notify", "name": "끝", "message": "x", "remote": False, "desktop": True})
    assert warned and all("PC 화면 알림" in c for c, _ in warned), warned
    assert len({k for _, k in warned}) == 1, "같은 액션의 경고는 한 열쇠로 묶여야 한 번만 센다"


def test_콜백이_없거나_터져도_매크로를_멈추지_않는다():
    engine = _engine()
    warned = []
    engine._warn_step = lambda context, exc, once_key=None: warned.append(context)
    engine._notify_action({"type": "notify", "name": "a", "message": "x", "remote": False, "desktop": True})

    def boom(title, msg):
        raise OSError("no shell")
    engine.desktop_notify_callback = boom
    engine._notify_action({"type": "notify", "name": "b", "message": "y", "remote": False, "desktop": True})
    assert len(warned) == 2, warned


def test_리허설에서는_띄우지_않는다():
    engine = _engine()
    shown = []
    engine.desktop_notify_callback = lambda title, msg: shown.append(msg) or True
    engine.dry_run = True
    action = {"type": "notify", "name": "a", "message": "끝", "desktop": True}
    label = engine._describe_action_for_dry_run(action)
    assert "[PC 화면]" in label and "보내지 않습니다" in label, label
    engine._dry_run_simulate_action(action)
    assert shown == []


def test_저장했다_열어도_남는다():
    src = ('cycle "c":\n'
           '    notify "끝" "완료" remote=false desktop\n'
           '    notify "옛" "예전"\n\n'
           'sequence:\n    run cycle "c"\n')
    first = script_format.parse_script(src, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    assert 'notify "끝" "완료" remote=false desktop' in text, text
    back = script_format.parse_script(text, assets_dir=None)
    by_name = {a["name"]: a for a in back["actions"].values()}
    assert by_name["끝"]["desktop"] is True
    assert by_name["옛"]["desktop"] is False


def test_서버는_띄우기_전에_가린다(monkeypatch):
    import backend.server as server
    if server.engine is None:
        asyncio.run(server.startup_event())
    shown = []
    monkeypatch.setattr(server.NOTIFY_TRAY, "balloon", lambda title, text: shown.append((title, text)) or True)
    server.credentials.set("시험용데스크토큰", SECRET)
    try:
        assert server._show_desktop_notification(f"제목 {SECRET}", f"토큰: {SECRET}") is True
        assert shown and all(SECRET not in part for part in shown[0]), shown
        # 다른 시험이 server.engine을 새 엔진으로 바꿔 두기도 해서, 연결은 시작 코드에서 본다.
        src = (ROOT / "backend" / "server.py").read_text(encoding="utf-8")
        assert "engine.desktop_notify_callback = _show_desktop_notification" in src
        assert "agent_runtime.desktop_notify = _show_desktop_notification" in src
    finally:
        server.credentials.delete("시험용데스크토큰")


def test_AI_실행_엔진에도_PC_화면_알림이_붙는다():
    src = (ROOT / "backend" / "agent_runtime.py").read_text(encoding="utf-8")
    assert "runtime_engine.desktop_notify_callback = self.desktop_notify" in src


def test_PC_화면에_글을_띄우는_자리는_가리는_한_곳뿐이다():
    """balloon(...)을 부르는 자리가 늘면 그 자리도 가리는지 따져야 한다(CLAUDE.md '제품의 약속')."""
    callers = []
    for path in list(ROOT.glob("*.py")) + list((ROOT / "backend").rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for node in ast.walk(fn):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "balloon"):
                    names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
                    callers.append((path.name, fn.name, "scrub_secrets" in names))
    assert callers == [("server.py", "_show_desktop_notification", True)], callers


def test_알림_창에_PC_화면_칸이_있고_새로_만들면_켜져_있다():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend" / "main.js").read_text(encoding="utf-8")
    assert 'id="nt-desktop" checked' in html
    assert "check('nt-desktop', action ? action.desktop === true : true);" in js
    assert "desktop: !!document.getElementById('nt-desktop').checked," in js
    assert "if (action.desktop) ways.push('PC 화면');" in js
    help_pane = html[html.index('id="help-toolkit-pane"'):] if 'id="help-toolkit-pane"' in html else html
    assert '<span class="ui-icon ui-icon-notify" aria-hidden="true"></span> PC 화면 알림' in help_pane
