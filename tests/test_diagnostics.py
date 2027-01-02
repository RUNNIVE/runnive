# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Regression tests for privacy-aware problem-report bundles."""

import io
import json
import os
import sys
import tempfile
import threading
import zipfile

from PIL import Image

from backend import diagnostics


class _FakeEngine:
    def __init__(self):
        self.actions = {
            "a1": {"id": "a1", "name": "private action", "type": "single",
                   "coords": [[123, 456]]},
        }
        self.conditions = [{"name": "condition", "cond_type": "image"}]
        self.cycles = [{"name": "cycle", "actions": [{"action_id": "a1"}]}]
        self.global_sequence = [{"type": "cycle", "cycle_index": 0}]
        self.variables = {"count": 1}
        self.current_cycle_idx = 0
        self.is_running = False
        self.is_recording = False

    def _grab_screen(self):
        return Image.new("RGB", (8, 6), "red"), -20, 10

    def macro_data_dict(self):
        return {"actions": self.actions, "cycles": self.cycles,
                "private_marker": "MACRO_PRIVATE_MARKER"}

    def is_dirty(self):
        return True


def _build_bundle(**kwargs):
    originals = {
        "_self_checks": diagnostics._self_checks,
        "_display_info": diagnostics._display_info,
        "_dpi_awareness": diagnostics._dpi_awareness,
        "_component_versions": diagnostics._component_versions,
        "_is_admin": diagnostics._is_admin,
    }
    diagnostics._self_checks = lambda engine, _data_dir: (
        {"screen_capture": {"ok": True, "width": 8, "height": 6}},
        engine._grab_screen()[0],
    )
    diagnostics._display_info = lambda: {
        "virtual_screen": {"left": -20, "top": 10, "width": 8, "height": 6},
        "cursor": {"x": 1, "y": 2},
        "monitors": [],
    }
    diagnostics._dpi_awareness = lambda: {"level": 2, "name": "per-monitor"}
    diagnostics._component_versions = lambda: {"fastapi": "test"}
    diagnostics._is_admin = lambda: False
    try:
        return diagnostics.build_diagnostic_bundle(engine=_FakeEngine(), **kwargs)
    finally:
        for name, value in originals.items():
            setattr(diagnostics, name, value)


def test_default_bundle_excludes_macro_and_screen_and_redacts_identity():
    old_env = {name: os.environ.get(name) for name in (
        "USERPROFILE", "LOCALAPPDATA", "USERNAME", "COMPUTERNAME")}
    os.environ["USERPROFILE"] = r"C:\Users\Alice"
    os.environ["LOCALAPPDATA"] = r"C:\Users\Alice\AppData\Local"
    os.environ["USERNAME"] = "Alice"
    os.environ["COMPUTERNAME"] = "Deskbox"
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = os.path.join(temp_dir, "ornel-status.jsonl")
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({
                    "message": r"C:\Users\Alice failed on Deskbox for Alice",
                }) + "\n")
            bundle = _build_bundle(
                execution_log=[{
                    "message": r"C:\Users\Alice failed on Deskbox for Alice",
                }],
                data_dir=temp_dir,
                persistent_log_paths=[log_path],
                extra_text_files={
                    "selftest.txt": r"C:\Users\Alice selftest on Deskbox for Alice",
                },
            )
    finally:
        for name, value in old_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        names = set(archive.namelist())
        assert "diagnostic_report.json" in names
        assert "diagnostic_report.txt" in names
        assert "execution_log.json" in names
        assert "logs/ornel-status.jsonl" in names
        assert "selftest.txt" in names
        assert "current_macro.json" not in names
        assert "screen.png" not in names
        combined = b"\n".join(archive.read(name) for name in names).decode(
            "utf-8-sig", errors="replace")
        assert "C:\\Users\\Alice" not in combined
        assert "Deskbox" not in combined
        assert " for Alice" not in combined
        assert "%USERPROFILE%" in combined or "%LOCALAPPDATA%" in combined
        assert "%COMPUTERNAME%" in combined


def test_startup_failure_records_environment_and_falls_back_to_temp():
    real_gettempdir = diagnostics.tempfile.gettempdir
    real_port_owner = diagnostics._port_owner
    real_webview = diagnostics._webview2_version
    with tempfile.TemporaryDirectory() as temp_dir:
        blocked_data_dir = os.path.join(temp_dir, "not-a-directory")
        with open(blocked_data_dir, "w", encoding="utf-8") as handle:
            handle.write("blocked")
        fallback = os.path.join(temp_dir, "fallback")
        os.makedirs(fallback)
        diagnostics.tempfile.gettempdir = lambda: fallback
        diagnostics._port_owner = lambda _port: "사용 중 - PID 4321, tester.exe"
        diagnostics._webview2_version = lambda: None
        try:
            path = diagnostics.write_startup_failure(
                "시작 실패", "WebView2가 없습니다", data_dir=blocked_data_dir, port=8000)
        finally:
            diagnostics.tempfile.gettempdir = real_gettempdir
            diagnostics._port_owner = real_port_owner
            diagnostics._webview2_version = real_webview

        assert path == os.path.join(fallback, "Ornel-startup-failure.txt")
        with open(path, "r", encoding="utf-8-sig") as handle:
            report = handle.read()
        assert "WebView2: 설치되지 않음" in report
        assert "8000번 포트: 사용 중 - PID 4321, tester.exe" in report
        assert "Windows:" in report
        assert "자동 전송되지 않습니다" in report


def test_frozen_console_output_accepts_cp949_without_breaking_korean():
    message = "모두 정상입니다."
    assert diagnostics.decode_console_output(message.encode("cp949")) == message
    assert diagnostics.decode_console_output(message.encode("utf-8")) == message


def test_diagnostic_zip_file_falls_back_when_data_directory_is_unusable():
    real_gettempdir = diagnostics.tempfile.gettempdir
    with tempfile.TemporaryDirectory() as temp_dir:
        blocked_data_dir = os.path.join(temp_dir, "not-a-directory")
        with open(blocked_data_dir, "w", encoding="utf-8") as handle:
            handle.write("blocked")
        fallback = os.path.join(temp_dir, "fallback")
        os.makedirs(fallback)
        diagnostics.tempfile.gettempdir = lambda: fallback
        try:
            path = diagnostics.write_diagnostic_bundle_file(
                b"PK\x03\x04test", data_dir=blocked_data_dir)
        finally:
            diagnostics.tempfile.gettempdir = real_gettempdir
        assert path and os.path.dirname(path) == fallback
        with open(path, "rb") as handle:
            assert handle.read() == b"PK\x03\x04test"


def test_opt_in_bundle_contains_macro_and_screen():
    with tempfile.TemporaryDirectory() as temp_dir:
        bundle = _build_bundle(
            execution_log=[], data_dir=temp_dir,
            include_macro=True, include_screenshot=True)
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        assert "current_macro.json" in archive.namelist()
        assert "screen.png" in archive.namelist()
        macro = json.loads(archive.read("current_macro.json"))
        assert macro["private_marker"] == "MACRO_PRIVATE_MARKER"
        image = Image.open(io.BytesIO(archive.read("screen.png")))
        assert image.size == (8, 6)
        report = json.loads(archive.read("diagnostic_report.json"))
        assert report["privacy"]["macro_included"] is True
        assert report["privacy"]["screenshot_included"] is True


def test_rotating_jsonl_keeps_bounded_parseable_backups():
    with tempfile.TemporaryDirectory() as temp_dir:
        path = os.path.join(temp_dir, "status.jsonl")
        for index in range(20):
            diagnostics.append_rotating_jsonl(
                path, {"index": index, "message": "x" * 25},
                max_bytes=120, backups=2)
        assert os.path.isfile(path)
        assert os.path.isfile(path + ".1")
        assert os.path.isfile(path + ".2")
        assert not os.path.exists(path + ".3")
        values = []
        for candidate in (path, path + ".1", path + ".2"):
            with open(candidate, encoding="utf-8") as handle:
                values.extend(json.loads(line)["index"] for line in handle if line.strip())
        assert values
        assert max(values) == 19


def test_download_endpoint_forwards_options_and_returns_zip():
    from backend import server

    captured = {}
    real_builder = server.diagnostics.build_diagnostic_bundle
    real_broadcast = server.broadcast_status

    def fake_builder(**kwargs):
        captured.update(kwargs)
        return b"PK\x03\x04diagnostic"

    server.diagnostics.build_diagnostic_bundle = fake_builder
    server.broadcast_status = lambda _message: None
    try:
        response = server.download_diagnostics(server.DiagnosticBundleRequest(
            include_macro=True, include_screenshot=False))
    finally:
        server.diagnostics.build_diagnostic_bundle = real_builder
        server.broadcast_status = real_broadcast

    assert response.status_code == 200
    assert response.media_type == "application/zip"
    assert response.body.startswith(b"PK\x03\x04")
    assert "RUNNIVE-diagnostics-" in response.headers["content-disposition"]
    assert captured["include_macro"] is True
    assert captured["include_screenshot"] is False


def test_clear_execution_log_removes_persistent_diagnostic_logs():
    from backend import server

    old_path = server.STATUS_LOG_PATH
    with tempfile.TemporaryDirectory() as temp_dir:
        server.STATUS_LOG_PATH = os.path.join(temp_dir, "status.jsonl")
        try:
            for path in server._diagnostic_log_paths():
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write("{}\n")
            server.execution_log.append({"message": "test"})
            result = server.clear_execution_log()
            assert result == {"status": "cleared"}
            assert not server.execution_log
            # 앱이 열어 둔 충돌 기록은 지울 수 없어 비운다
            assert all(not os.path.exists(path) or os.path.getsize(path) == 0 for path in server._diagnostic_log_paths())
        finally:
            server.STATUS_LOG_PATH = old_path


def test_앱이_열어_둔_충돌_기록도_로그_삭제로_비워지고_뒤의_기록은_남는다(tmp_path, monkeypatch):
    import faulthandler
    from backend import crash_log, server
    monkeypatch.setattr("faulthandler.enable", lambda **kwargs: None)     # 이 시험 프로세스의 실제 처리기는 건드리지 않는다
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    log = crash_log.CrashLog(str(tmp_path))
    log.install()
    monkeypatch.setattr(server, "crash_log", log)
    monkeypatch.setattr(server, "STATUS_LOG_PATH", str(tmp_path / "status.jsonl"))
    native = tmp_path / crash_log.NATIVE_FILE
    try:
        faulthandler.dump_traceback(file=log._native_handle)
        assert native.stat().st_size > 0
        assert server.clear_execution_log() == {"status": "cleared"}
        assert native.stat().st_size == 0
        faulthandler.dump_traceback(file=log._native_handle)
        after = native.read_bytes()
        assert after and not after.startswith(b"\0")
    finally:
        log._native_handle.close()


# ── 진단 묶음에서 **여기만** 가리기를 안 거치고 있었다 ────────────────────────
#
# 도움말: "사용자 이름과 홈 폴더 경로는 자동으로 가려집니다. 보고서를 남에게
# 보내도 됩니다" / "실수로 값을 매크로에 직접 적었더라도 실패 자료에서 자동으로
# 가려집니다". diagnostic_report·execution_log·logs·extra_text_files는 전부
# _sanitize_value나 _sanitize_text를 거쳤는데, current_macro.json만 engine의
# 원본 딕셔너리를 그대로 json.dumps 했다. 매크로 상태에는 액션의 경로·인자·입력
# 글자가 들어 있고, variables에는 실행 중에 담긴 값이 들어 있다.
def test_묶음에_넣는_매크로도_자격증명을_가린다():
    with tempfile.TemporaryDirectory() as temp_dir:
        bundle = _build_bundle(
            execution_log=[], data_dir=temp_dir, include_macro=True,
            scrub=lambda value: json.loads(
                json.dumps(value).replace("MACRO_PRIVATE_MARKER", "••••")),
        )
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        text = archive.read("current_macro.json").decode("utf-8")
        assert "MACRO_PRIVATE_MARKER" not in text, \
            "진단 묶음의 매크로 상태가 가리기를 거치지 않습니다"


def test_묶음에_넣는_매크로도_사용자_이름을_가린다():
    """_sanitize_value가 다른 파일에는 걸려 있었는데 여기만 빠져 있었다."""
    home = os.path.expanduser("~")
    original = _FakeEngine.macro_data_dict
    _FakeEngine.macro_data_dict = lambda self: {"actions": {
        "a1": {"path": os.path.join(home, "비밀문서", "app.exe")}}}
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle = _build_bundle(
                execution_log=[], data_dir=temp_dir, include_macro=True)
    finally:
        _FakeEngine.macro_data_dict = original
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        text = archive.read("current_macro.json").decode("utf-8")
        assert home.replace("\\", "\\\\") not in text and home not in text, \
            "진단 묶음의 매크로 상태에 홈 폴더 경로가 그대로 남습니다"


# ── 사용자 이름·홈 폴더 가리기 ──────────────────────────────────────────────
#
# 도움말은 "사용자 이름과 홈 폴더 경로는 자동으로 가려집니다. 보고서를 남에게
# 보내도 됩니다"라고 약속한다. 그 약속이 경로의 **여러 모양**에서 다 지켜지는지를
# 여기서 못 박는다.
import contextlib


@contextlib.contextmanager
def _fake_account(home, username):
    """홈 폴더와 계정 이름이 다른 PC를 흉내낸다(이름 바꾼 계정·도메인 계정)."""
    saved = {name: os.environ.get(name)
             for name in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME",
                          "USERNAME", "COMPUTERNAME")}
    try:
        for name in saved:
            os.environ.pop(name, None)
        os.environ["USERPROFILE"] = home
        os.environ["USERNAME"] = username
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


_BACKSLASH = chr(92)
_HOME = "C:" + _BACKSLASH + "Users" + _BACKSLASH + "jdoe"


def test_경로가_어떤_모양이든_홈_폴더를_가린다():
    """환경변수의 홈 폴더는 역슬래시로 적혀 있지만 실제 글에는 슬래시로도 나온다.
    한 가지 모양만 등록하면 다른 모양이 그대로 남는다.

    이 PC에서는 폴더 이름과 계정 이름이 같아 계정 이름 규칙이 대신 걸러줘 티가 안
    난다. **이름을 바꾼 계정이나 도메인 계정에서는 다르다** - 실측(고치기 전):
    홈이 Users\jdoe이고 계정이 john.doe일 때 "C:/Users/jdoe/Desktop/a.txt"가
    폴더 이름째 그대로 남았다."""
    with _fake_account(_HOME, "john.doe"):
        shapes = [
            _HOME + _BACKSLASH + "Desktop",                      # 역슬래시
            _HOME.replace(_BACKSLASH, "/") + "/Desktop",         # 슬래시
            _HOME + "/Desktop",                                  # 섞임
            _HOME.upper() + _BACKSLASH + "DESKTOP",              # 대문자
        ]
        for text in shapes:
            cleaned = diagnostics._sanitize_text(text)
            assert "jdoe" not in cleaned.casefold(), f"{text} → {cleaned}"


def test_계정_이름은_낱말로_있을_때만_가린다():
    with _fake_account(_HOME, "john.doe"):
        assert "john.doe" not in diagnostics._sanitize_text("사용자 john.doe 설정")
        # 계정 이름을 **품고 있을 뿐인** 낱말까지 바꾸면 멀쩡한 글이 망가진다.
        # (john.doeXY는 john.doe를 통째로 담고 있지만 다른 낱말이다.)
        assert diagnostics._sanitize_text("john.doeXY") == "john.doeXY"
        assert diagnostics._sanitize_text("Xjohn.doe") == "Xjohn.doe"


def test_가릴_것이_없으면_글을_건드리지_않는다():
    with _fake_account(_HOME, "john.doe"):
        plain = "클릭했습니다 (1200, 800) — 정상"
        assert diagnostics._sanitize_text(plain) == plain


def test_로그_파일도_같은_규칙으로_가린다():
    """진단 묶음의 logs/ 폴더에 그대로 들어가는 파일이다."""
    with _fake_account(_HOME, "john.doe"):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "status.log")
            diagnostics.append_rotating_jsonl(
                path, {"id": 1, "time": 0,
                       "message": "저장: " + _HOME.replace(_BACKSLASH, "/") + "/a.txt"})
            cleaned = diagnostics._sanitized_log_bytes(path).decode("utf-8", "replace")
            assert "jdoe" not in cleaned.casefold(), cleaned


# ── 로그 돌려막기 ───────────────────────────────────────────────────────────
def test_로그가_상한을_넘기면_오래된_것부터_지운다():
    """상한이 없으면 밤새 돌린 매크로의 로그가 조용히 수백 MB가 된다."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "s.log")
        for index in range(400):
            diagnostics.append_rotating_jsonl(
                path, {"id": index, "time": 0, "message": "x" * 200},
                max_bytes=8 * 1024, backups=3)
        files = sorted(name for name in os.listdir(folder) if name.startswith("s.log"))
        assert files == ["s.log", "s.log.1", "s.log.2", "s.log.3"], files
        for name in files:
            assert os.path.getsize(os.path.join(folder, name)) <= 12 * 1024, name
        # 가장 오래된 것이 실제로 지워졌는지 - 안 지우면 백업이 무한히 쌓인다
        assert not os.path.exists(os.path.join(folder, "s.log.4")), "s.log.4가 남았습니다"


def test_돌려막아도_가장_최근_기록은_본체에_남는다():
    """오래된 것을 지우다가 방금 것을 잃으면 실패 직전 단계를 못 본다."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "s.log")
        for index in range(400):
            diagnostics.append_rotating_jsonl(
                path, {"id": index, "time": 0, "message": "x" * 200},
                max_bytes=8 * 1024, backups=3)
        with open(path, encoding="utf-8") as handle:
            entries = [json.loads(line) for line in handle if line.strip()]
        assert entries[-1]["id"] == 399, entries[-1]
