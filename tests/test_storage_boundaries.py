# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사용자 파일은 저장 폴더를 벗어나지 않고, 저장 실패가 기존 설정을 지우지 않아야 한다."""

import os
import tempfile


def _server():
    import backend.server as srv
    return srv


def test_저장이름은_경로와_windows_장치이름을_거부한다():
    srv = _server()
    assert srv._safe_saved_filename(" 내 매크로 ", ".json") == "내 매크로.json"
    assert srv._safe_saved_filename("작업.JSON", ".json") == "작업.JSON"

    invalid = [
        "../escape", "..\\escape", "C:\\escape", "folder/name",
        "CON", "nul.txt", "이름:다른이름", "끝.", ".json",
    ]
    for name in invalid:
        rejected = False
        try:
            srv._safe_saved_filename(name, ".json")
        except ValueError:
            rejected = True
        assert rejected, f"위험한 파일 이름을 허용했다: {name}"


def test_저장과_스크립트_api가_폴더밖_경로를_엔진에_넘기지_않는다():
    srv = _server()
    real_engine = srv.engine

    class GuardEngine:
        def macro_fingerprint(self):
            return "fingerprint"

        def save_to_file(self, path):
            raise AssertionError(f"위험한 저장 경로가 엔진까지 도달했다: {path}")

        def load_from_file(self, path):
            raise AssertionError(f"위험한 불러오기 경로가 엔진까지 도달했다: {path}")

    srv.engine = GuardEngine()
    try:
        assert srv.save_macro(srv.SaveRequest(filename="../outside"))["status"] == "error"
        assert srv.load_macro(srv.SaveRequest(filename="../outside"))["status"] == "error"
        assert srv.import_script(
            srv.ScriptImportRequest(filename="../outside"))["status"] == "error"
        assert srv.export_script_to_file(
            srv.ScriptExportToFileRequest(filename="../outside"))["status"] == "error"
    finally:
        srv.engine = real_engine


def test_설정파일_쓰기가_실패해도_기존_파일이_그대로_남는다():
    srv = _server()
    folder = tempfile.mkdtemp(prefix="ornel_test_atomic_settings_")
    real_dump = srv.json.dump
    real_paths = (srv.APP_SETTINGS_PATH, srv.NOTIFY_CONFIG_PATH, srv.RECENT_FILES_PATH)

    def partial_then_fail(obj, fp, **kwargs):
        fp.write('{"partial":')
        raise OSError(28, "No space left on device")

    cases = []
    try:
        srv.APP_SETTINGS_PATH = os.path.join(folder, "app_settings.json")
        srv.NOTIFY_CONFIG_PATH = os.path.join(folder, "notify_config.json")
        srv.RECENT_FILES_PATH = os.path.join(folder, "recent_files.json")
        cases = [
            (srv.APP_SETTINGS_PATH, lambda: srv._save_app_settings({"show_script_mode": True})),
            (srv.NOTIFY_CONFIG_PATH, lambda: srv._save_notify_config({"discord": {}})),
            (srv.RECENT_FILES_PATH, lambda: srv._atomic_write_json(srv.RECENT_FILES_PATH, ["new.json"])),
        ]

        for path, save in cases:
            with open(path, "w", encoding="utf-8") as f:
                f.write('["old.json"]' if path == srv.RECENT_FILES_PATH else '{"old":true}')
            original = open(path, encoding="utf-8").read()
            srv.json.dump = partial_then_fail
            failed = False
            try:
                save()
            except OSError:
                failed = True
            finally:
                srv.json.dump = real_dump
            assert failed, f"시험 전제가 깨졌다: {path} 저장이 실패하지 않았다"
            assert open(path, encoding="utf-8").read() == original

        leftovers = [name for name in os.listdir(folder) if name.endswith(".tmp")]
        assert not leftovers, f"쓰다 만 설정 임시 파일이 남았다: {leftovers}"
    finally:
        srv.json.dump = real_dump
        srv.APP_SETTINGS_PATH, srv.NOTIFY_CONFIG_PATH, srv.RECENT_FILES_PATH = real_paths


def test_앱설정_저장실패를_성공으로_알리지_않고_엔진에도_반영하지_않는다():
    srv = _server()
    real_save = srv._save_app_settings
    real_engine = srv.engine

    class Engine:
        record_countdown_sec = 3
        record_capture_key_up = False
        record_capture_mouse_move = False
        cycles = []

    def fail(_cfg):
        raise OSError("read only")

    srv.engine = Engine()
    srv._save_app_settings = fail
    try:
        response = srv.set_app_settings(srv.AppSettingsRequest(record_countdown_sec=9))
        assert response["status"] == "error"
        assert srv.engine.record_countdown_sec == 3
    finally:
        srv._save_app_settings = real_save
        srv.engine = real_engine


def test_너무_긴_저장이름은_서버오류_대신_이유를_알려준다():
    """2026-11-05 실측: 260자 이름으로 저장하면 Windows가 거절해 500 오류가 났고, 화면은 "앱을 다시 시작하라"고 했다.
    이름 입력 중 경고(save_exists)와 저장 모두 같은 규칙으로 먼저 거절해야 한다."""
    srv = _server()
    long_name = "가" * 260
    rejected = False
    try:
        srv._saved_macro_filename(long_name)
    except ValueError as exc:
        rejected = "너무 깁니다" in str(exc)
    assert rejected, "Windows가 못 받는 긴 이름을 그대로 넘겼다"
    assert srv.save_exists(long_name)["valid"] is False
    # 보통 길이의 한글 이름은 그대로 통과한다.
    assert srv._saved_macro_filename("가" * 150) == "가" * 150 + ".json"
