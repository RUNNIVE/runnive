# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧯 오류 보고를 버튼 한 번으로, 🛟 안전 모드를 명령 프롬프트 없이(2026-11-28 사용자 요청).

예전에는 오류 보고를 만들면 저장 폴더 깊숙이 ZIP을 두고 그 폴더와 메일 창을 한꺼번에 열어, 사용자가 파일을 다시 찾아
첨부해야 했다. 켜자마자 문제가 날 때는 명령 프롬프트에서 `Ornel.exe --safe-mode`를 쳐야만 안전 모드로 켤 수 있었다.
"""
import os
import struct
import sys

import pytest

from backend import file_clipboard, launch_guard


# ---------------------------------------------------------------- 켜자마자 꺼짐 세기
def test_켤_때마다_세고_1분_버티거나_정상으로_닫으면_0(tmp_path):
    data = str(tmp_path)
    assert launch_guard.note_launch(data) == 0          # 처음
    assert launch_guard.note_launch(data) == 1          # 지난번이 켜자마자 꺼졌다
    assert not launch_guard.should_offer(1)
    assert launch_guard.note_launch(data) == 2 and launch_guard.should_offer(2)
    launch_guard.mark_healthy(data)
    assert launch_guard.read_streak(data) == 0 and launch_guard.note_launch(data) == 0


def test_세는_파일이_망가져도_켜는_것을_막지_않는다(tmp_path):
    os.makedirs(tmp_path / "logs")
    (tmp_path / "logs" / launch_guard.FILE).write_text("{망가짐", encoding="utf-8")
    assert launch_guard.note_launch(str(tmp_path)) == 0


@pytest.fixture
def chooser(monkeypatch, tmp_path):
    import main_app
    asked = []
    monkeypatch.setattr(main_app, "_data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(main_app, "_ctrl_held", lambda: False)
    monkeypatch.setattr(main_app, "_CTRL_AT_LAUNCH", False, raising=False)
    monkeypatch.setattr(main_app, "LAUNCHED_BY_AGENT", False, raising=False)
    monkeypatch.setattr(main_app, "LAUNCHED_QUIETLY", None, raising=False)
    for name in ("ORNEL_SAFE_MODE", "ORNEL_SAFE_MODE_REASON"):
        monkeypatch.delenv(name, raising=False)
    import ctypes

    class _User32:
        answer = 6

        def MessageBoxW(self, hwnd, text, title, flags):
            asked.append(text)
            return self.answer

    user32 = _User32()
    monkeypatch.setattr(ctypes, "windll", type("W", (), {"user32": user32})(), raising=False)
    return main_app, asked, user32, tmp_path


def test_연달아_두_번_켜자마자_꺼졌으면_켤_때_묻는다(chooser):
    main_app, asked, user32, data = chooser
    main_app._choose_safe_mode()
    main_app._choose_safe_mode()
    assert asked == [] and os.environ.get("ORNEL_SAFE_MODE") is None     # 한 번은 강제 종료·정전일 수 있다
    main_app._choose_safe_mode()                                          # 앞의 두 번이 1분을 못 버텼다
    assert len(asked) == 1 and "연속으로" in asked[0] and "이번 한 번만" in asked[0]
    assert os.environ.get("ORNEL_SAFE_MODE") == "1" and os.environ.get("ORNEL_SAFE_MODE_REASON") == "crash_loop"


def test_아니요를_고르면_보통으로_켠다(chooser):
    main_app, asked, user32, data = chooser
    user32.answer = 7   # IDNO
    for _ in range(3):
        main_app._choose_safe_mode()
    assert len(asked) == 1 and os.environ.get("ORNEL_SAFE_MODE") is None


def test_Ctrl을_누른_채_켜면_묻는다(chooser, monkeypatch):
    main_app, asked, user32, data = chooser
    monkeypatch.setattr(main_app, "_CTRL_AT_LAUNCH", True, raising=False)
    main_app._choose_safe_mode()
    assert len(asked) == 1 and "Ctrl" in asked[0]
    assert os.environ.get("ORNEL_SAFE_MODE_REASON") == "ctrl"


def test_사람_없는_실행은_묻지_않고_연달아_꺼졌을_때만_안전_모드(chooser, monkeypatch):
    main_app, asked, user32, data = chooser
    monkeypatch.setattr(main_app, "LAUNCHED_BY_AGENT", True, raising=False)
    monkeypatch.setattr(main_app, "_CTRL_AT_LAUNCH", True, raising=False)   # AI가 부를 때 우연히 눌린 Ctrl은 묻지 않는다
    main_app._choose_safe_mode()
    main_app._choose_safe_mode()
    assert os.environ.get("ORNEL_SAFE_MODE") is None
    main_app._choose_safe_mode()
    assert asked == [] and os.environ.get("ORNEL_SAFE_MODE") == "1"


def test_안전_모드를_고르는_것은_자물쇠_뒤_서버_앞이다():
    src = open(os.path.join(os.path.dirname(__file__), "..", "main_app.py"), encoding="utf-8").read()
    main = src[src.index("    if not _claim_single_instance() and not _wait_for_running_instance():"):]
    assert main.index("_choose_safe_mode()") < main.index("target=start_server")
    assert "launch_guard.mark_healthy(_data_dir())" in src          # 정상으로 닫으면 세지 않는다


def test_서버는_1분_버티거나_닫히면_0으로_돌린다():
    import backend.server as server
    src = open(server.__file__, encoding="utf-8").read()
    assert "_start_launch_health_timer()" in src and "launch_guard.mark_healthy(DATA_DIR)" in src


# ---------------------------------------------------------------- 오류 보고
@pytest.fixture
def report(monkeypatch, tmp_path):
    import backend.server as server
    import build_info
    from backend.crash_log import CrashLog
    from macro_core import MacroEngine
    opened, popen, copied, clips = [], [], [], []
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server.os, "startfile", lambda target: opened.append(target), raising=False)
    monkeypatch.setattr(server.diagnostics, "build_diagnostic_bundle", lambda **kw: b"zip")
    monkeypatch.setattr(server.diagnostics, "downloads_dir", lambda: str(downloads))
    monkeypatch.setattr(file_clipboard, "copy_files", lambda paths: copied.append(list(paths)) or True)
    monkeypatch.setattr(MacroEngine, "_set_clipboard_text", staticmethod(lambda text, **k: clips.append(text)))
    import subprocess
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: popen.append(a[0]))
    monkeypatch.setattr(server, "crash_log", CrashLog(str(tmp_path / "logs")))
    monkeypatch.setattr(server, "_mail_app_name", lambda: "Outlook")
    monkeypatch.setattr(build_info, "SUPPORT_EMAIL", "help@example.com", raising=False)
    return server, build_info, downloads, opened, popen, copied, clips


def test_오류_보고는_다운로드_폴더에_만들고_파일을_복사해_두며_아무것도_저절로_열지_않는다(report):
    server, build_info, downloads, opened, popen, copied, clips = report
    res = server.make_error_report(None)
    assert res["status"] == "ok" and res["where"] == "downloads" and res["copied"] is True
    assert os.path.dirname(res["path"]) == str(downloads) and res["file_name"].startswith("RUNNIVE-error-report-")
    assert open(res["path"], "rb").read() == b"zip"
    assert copied == [[res["path"]]] and clips == []          # 클립보드에는 글이 아니라 파일
    assert opened == [] and popen == []                       # 폴더·메일 창이 앱 안내를 가리지 않는다
    assert res["mail_to"] == "help@example.com" and res["mail_app"] == "Outlook"


def test_메일_쓰기는_받는_사람_제목_내용을_채우고_파일_붙이는_법을_적는다(report):
    server, build_info, downloads, opened, popen, copied, clips = report
    res = server.make_error_report(None)
    assert server.open_error_report(server.ErrorReportOpenRequest(target="mail"), None)["status"] == "ok"
    from urllib.parse import unquote
    mail = unquote(opened[-1])
    assert mail.startswith("mailto:help@example.com?subject=RUNNIVE ") and res["file_name"] in mail and "Ctrl+V" in mail


def test_파일_보기는_그_파일을_골라_둔_채_탐색기를_연다(report):
    server, build_info, downloads, opened, popen, copied, clips = report
    res = server.make_error_report(None)
    assert server.open_error_report(server.ErrorReportOpenRequest(target="folder"), None)["status"] == "ok"
    assert popen and "/select," in popen[-1] and res["path"] in popen[-1]


def test_화면이_준_경로가_아니라_방금_만든_파일만_다룬다(report):
    server, build_info, downloads, opened, popen, copied, clips = report
    server._LAST_ERROR_REPORT.update(path=None, text="")
    res = server.open_error_report(server.ErrorReportOpenRequest(target="folder"), None)
    assert res["status"] == "error" and popen == []
    assert "path" not in server.ErrorReportOpenRequest.model_fields


def test_메일_주소가_없고_문의_창만_있으면_보고_글을_복사하고_연다(report, monkeypatch):
    server, build_info, downloads, opened, popen, copied, clips = report
    monkeypatch.setattr(build_info, "SUPPORT_EMAIL", "", raising=False)
    monkeypatch.setattr(build_info, "CONTACT", "https://example.com/help", raising=False)
    res = server.make_error_report(None)
    assert res["mail_to"] == "" and res["contact_url"] == "https://example.com/help"
    assert server.open_error_report(server.ErrorReportOpenRequest(target="contact"), None)["status"] == "ok"
    assert opened[-1] == "https://example.com/help" and clips and "오류 보고" in clips[-1]


def test_연락처가_메일_주소면_메일로_받는다(report, monkeypatch):
    server, build_info, *_ = report
    monkeypatch.setattr(build_info, "SUPPORT_EMAIL", "", raising=False)
    monkeypatch.setattr(build_info, "CONTACT", "contact@example.com", raising=False)
    assert server._support_mail_address() == "contact@example.com" and server._support_contact_url() == ""


def test_다운로드_폴더에_못_쓰면_예전_자리에_둔다(report, monkeypatch, tmp_path):
    server, build_info, downloads, opened, popen, copied, clips = report
    monkeypatch.setattr(server.diagnostics, "downloads_dir", lambda: None)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path / "data"))
    res = server.make_error_report(None)
    assert res["where"] == "data" and res["path"] and os.path.isfile(res["path"])


def test_긴_보고_글도_메일_본문은_짧게_자르되_끝의_물음은_남긴다():
    import backend.server as server
    text = "RUNNIVE 1.0 오류 보고\n" + "\n".join(f"- 오류 {i} " + "가" * 80 for i in range(60)) \
        + "\n\n무엇을 하던 중이었는지 한두 줄 입력해 주세요:"
    body = server._error_report_mail_body(text, "RUNNIVE-error-report-1.zip")
    assert len(body) <= server.ERROR_REPORT_MAIL_LIMIT
    assert "무엇을 하던 중이었는지" in body and body.endswith("Ctrl+V)") and body.startswith("RUNNIVE 1.0")


def test_파일_복사_내용은_탐색기의_복사와_같은_모양이다(tmp_path):
    path = tmp_path / "보고.zip"
    path.write_bytes(b"x")
    payload = file_clipboard.drop_files_payload([str(path)])
    offset, x, y, nc, wide = struct.unpack("<Iiiii", payload[:20])
    assert (offset, wide) == (20, 1)
    assert payload[20:].decode("utf-16-le") == str(path) + "\0\0"
    assert file_clipboard.copy_files([str(tmp_path / "없는파일.zip")]) is False


# ---------------------------------------------------------------- 앱 안에서 다시 켜기
@pytest.fixture
def relaunch(monkeypatch):
    import backend.server as server
    import subprocess
    launched, destroyed = [], []
    window = type("W", (), {"destroy": lambda self: destroyed.append(1)})()
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "webview_window", window)
    monkeypatch.setattr(server, "app_closing", False)
    monkeypatch.setattr(server, "_close_confirmed", False)
    monkeypatch.setattr(server, "closing_state", lambda now=None: {
        "dirty": False, "relays": 0, "running": False, "recording": False, "pending_record": 0})
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: launched.append((cmd, kw)))
    monkeypatch.setenv("ORNEL_LAUNCHED_BY_AGENT", "1")
    import threading

    class _Now:
        def __init__(self, target=None, daemon=None, **_k):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(threading, "Thread", _Now)
    return server, launched, destroyed


def test_안전_모드로_다시_켜기는_새_실행을_띄우고_이_창을_닫는다(relaunch):
    server, launched, destroyed = relaunch
    res = server.relaunch_app(server.RelaunchRequest(safe_mode=True), None)
    assert res["status"] == "ok" and destroyed == [1]
    cmd, kw = launched[0]
    assert cmd[-1] == "--safe-mode" and kw["env"]["ORNEL_SAFE_MODE_REASON"] == "manual"
    assert "ORNEL_LAUNCHED_BY_AGENT" not in kw["env"]           # 사람이 누른 실행이다 - 숨은 실행으로 켜지 않는다
    assert server.app_closing is True                           # 새 실행이 '창 보이기'로 물러나지 않게


def test_보통으로_다시_켜기는_안전_모드_표시를_물려주지_않는다(relaunch, monkeypatch):
    server, launched, destroyed = relaunch
    monkeypatch.setenv("ORNEL_SAFE_MODE", "1")
    monkeypatch.setenv("ORNEL_SAFE_MODE_REASON", "ctrl")
    assert server.relaunch_app(server.RelaunchRequest(safe_mode=False), None)["status"] == "ok"
    cmd, kw = launched[0]
    assert "--safe-mode" not in cmd and "ORNEL_SAFE_MODE" not in kw["env"] and "ORNEL_SAFE_MODE_REASON" not in kw["env"]


@pytest.mark.parametrize("busy, code", [({"running": True}, "busy"), ({"recording": True}, "busy"),
                                        ({"pending_record": 3}, "busy"), ({"dirty": True}, "dirty"),
                                        ({"ai_running": 1}, "ai_running")])
def test_실행_녹화_중이거나_저장_안_한_변경이_있으면_다시_켜지_않는다(relaunch, monkeypatch, busy, code):
    server, launched, destroyed = relaunch
    state = {"dirty": False, "relays": 0, "running": False, "recording": False, "pending_record": 0, "ai_running": 0}
    state.update(busy)
    monkeypatch.setattr(server, "closing_state", lambda now=None: state)
    res = server.relaunch_app(server.RelaunchRequest(safe_mode=True), None)
    assert res["code"] == code and launched == [] and destroyed == [] and server.app_closing is False


def test_다시_켜기는_X_닫기가_묻는_칸을_전부_본다(relaunch, monkeypatch):
    """다시 켜기는 닫기 확인을 건너뛴다 - ✕가 묻는 칸(closing_state)이 새로 생기면 여기서도 거절해야 한다(r27: ai_running을
    빠뜨려 터미널 AI 일을 말없이 끊었다). 예약(relays)만 예외: 곧 다시 켜지니 그대로 나간다."""
    server, launched, destroyed = relaunch
    monkeypatch.undo()                                    # 진짜 closing_state로 칸 이름을 읽는다
    import backend.server as real
    keys = set(real.closing_state())
    assert {"running", "recording", "pending_record", "dirty", "ai_running"} <= keys
    for key in sorted(keys - {"relays"}):
        launched.clear(), destroyed.clear()
        state = {k: 0 for k in keys}
        state[key] = 1
        monkeypatch.setattr(real, "_not_desktop_window", lambda request: None)
        monkeypatch.setattr(real, "webview_window", type("W", (), {"destroy": lambda self: destroyed.append(1)})())
        monkeypatch.setattr(real, "closing_state", lambda now=None, s=state: s)
        import subprocess
        monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: launched.append(cmd))
        res = real.relaunch_app(real.RelaunchRequest(safe_mode=True), None)
        assert res["status"] == "error" and launched == [], f"{key}가 켜져 있는데 다시 켰다"
        monkeypatch.undo()


def test_새_실행을_못_띄우면_닫지_않는다(relaunch, monkeypatch):
    server, launched, destroyed = relaunch
    import subprocess

    def fail(*a, **k):
        raise OSError("차단됨")
    monkeypatch.setattr(subprocess, "Popen", fail)
    res = server.relaunch_app(server.RelaunchRequest(safe_mode=True), None)
    assert res["code"] == "launch_failed" and destroyed == [] and server.app_closing is False


def test_다시_켜는_명령은_exe면_자기_자신_소스면_main_app(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert server._self_launch_command(True) == [sys.executable, "--safe-mode"]
    monkeypatch.delattr(sys, "frozen")
    cmd = server._self_launch_command(False)
    assert cmd[0] == sys.executable and cmd[1].endswith("main_app.py") and len(cmd) == 2


# ---------------------------------------------------------------- 화면·도움말
def _read(*parts):
    return open(os.path.join(os.path.dirname(__file__), "..", *parts), encoding="utf-8").read()


def test_화면은_명령_프롬프트_대신_쉬운_길을_알린다():
    main_js, html = _read("frontend", "main.js"), _read("frontend", "index.html")
    assert "명령 프롬프트에서 Ornel.exe --safe-mode" not in main_js
    assert "renderSafeModeBanner(s)" in main_js and "relaunchApp(true)" in main_js
    assert 'id="safe-mode-banner"' in html and 'onclick="api.relaunchApp(false)"' in html
    assert "safe-mode-relaunch-btn" in html
    help_text = html[html.index('id="help-tab"'):]
    assert "Ctrl 키를 누른 채" in help_text and '<span class="ui-icon ui-icon-shield" aria-hidden="true"></span> 안전 모드로 다시 켜기' in help_text and "Ctrl+V" in help_text
