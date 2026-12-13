# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 F그룹 - 출시 뒤 운영.

F1 버그를 알 길: 처리 못 한 예외·네이티브 충돌을 logs/에, '지난번 제대로 안 닫힘', 오류 보고 만들기, 안전 모드, 업데이트 전 백업
F2 업데이트가 동작을 바꿈: 매크로에 만든·저장한 판, 이번에 바뀐 것, 옛 매크로에 바뀐 규칙 한 번 알림
"""
import json
import os
import re
import sys
import threading

import pytest

import build_info
import release_notes
from backend.crash_log import CrashLog
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- F1 기록
def test_스레드의_처리_못_한_예외를_가려서_남긴다(tmp_path, monkeypatch):
    saved_thread, saved_sys = threading.excepthook, sys.excepthook
    log = CrashLog(str(tmp_path), scrub=lambda text: text.replace("S3cret", "●●●"), app_version="1.0.0")
    try:
        log.install()
        monkeypatch.setattr(log, "_native_handle", None)

        def boom():
            raise RuntimeError("토큰 S3cret 로 실패")
        worker = threading.Thread(target=boom, name="시험-스레드")
        worker.start()
        worker.join()
    finally:
        threading.excepthook, sys.excepthook = saved_thread, saved_sys
        import faulthandler
        faulthandler.disable()
    entries = log.recent_errors()
    assert entries and entries[-1]["type"] == "RuntimeError" and "시험-스레드" in entries[-1]["where"]
    assert "S3cret" not in json.dumps(entries, ensure_ascii=False) and entries[-1]["version"] == "1.0.0"


def test_제대로_닫으면_다음에_조용하고_안_닫혔으면_알린다(tmp_path):
    clock = {"t": 1000.0}
    first = CrashLog(str(tmp_path), clock=lambda: clock["t"])
    assert first.begin_session() is None
    first.end_session()
    second = CrashLog(str(tmp_path), clock=lambda: clock["t"])
    assert second.begin_session() is None          # 정상 종료 뒤
    clock["t"] = 2000.0
    second.record("주 스레드", ValueError, ValueError("x"), None)
    third = CrashLog(str(tmp_path), clock=lambda: clock["t"])
    previous = third.begin_session()                 # 두 번째가 end_session 없이 끝났다
    assert previous and previous["started_at"] == 1000.0 and len(previous["errors"]) == 1
    assert "제대로 닫히지 않았습니다" in third.report_text(system="Windows 11")


def test_진단_묶음에_오류_기록이_들어간다():
    import backend.server as server
    log = CrashLog("C:/x/logs")
    server_paths = server._diagnostic_log_paths.__code__.co_names
    assert "crash_log" in server_paths
    assert any(p.endswith("ornel-errors.jsonl") for p in log.paths())
    assert any(p.endswith("ornel-native-crash.log") for p in log.paths())


def test_오류_보고는_앱_창에서_만들고_밖으로_보내지_않는다(monkeypatch, tmp_path):
    import backend.server as server
    from backend import file_clipboard
    opened, copied = [], []
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: {"status": "error", "code": "forbidden"})
    assert server.make_error_report(None)["code"] == "forbidden"            # 앱 창에서만
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server.os, "startfile", lambda target: opened.append(target), raising=False)
    monkeypatch.setattr(file_clipboard, "copy_files", lambda paths: copied.append(paths) or True)
    monkeypatch.setattr(server.diagnostics, "build_diagnostic_bundle", lambda **kw: b"zip")
    monkeypatch.setattr(server.diagnostics, "downloads_dir", lambda: str(tmp_path))
    monkeypatch.setattr(server, "crash_log", CrashLog(str(tmp_path / "logs")))
    res = server.make_error_report(None)
    assert res["status"] == "ok" and "오류 보고" in res["text"] and copied and opened == []
    # 보내는 길은 사용자가 고르는 메일·문의 창뿐이다(2026-11-28: 버튼으로 연다 - tests/test_easy_report_and_safe_mode.py).
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    body = src[src.index("def make_error_report"):src.index("class ErrorReportOpenRequest")]
    assert "urlopen" not in body and "requests." not in body


def test_공식_문의_메일은_어디서나_같다():
    """문의 메일이 바뀌면 앱 안 안내·처리방침·사용 조건·사이트가 한꺼번에 따라와야 한다(빠진 곳이 있으면 실패)."""
    email = build_info.SUPPORT_EMAIL
    assert email == "contact@runnive.com" and build_info.CONTACT == email   # 2026-11-25(#123): 문의 창도 메일 하나
    places = ["frontend/index.html", "packaging/PRIVACY.md", "NOTICE.md", "packaging/CERTIFICATION_NOTES.md"]
    site = os.path.join(ROOT, "website", "content", "help-articles.mjs")
    if os.path.exists(site):
        places.append("website/content/help-articles.mjs")
    for rel in places:
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert email in text, f"{rel}에 문의 메일 {email}이 없습니다"
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    trouble = html[html.index('id="help-trouble-pane"'):]
    assert email in trouble[:trouble.index('class="sub-tab-pane help-pane', 30)], "도움말 '문제 해결'에 문의 메일이 없습니다"


def test_안전_모드는_밖으로_닿는_기능을_끈_채_켠다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    for line in ("if not SAFE_MODE:\n            prompt_scheduler.start()",
                 "if not SAFE_MODE:\n        remote_answerer.start()",
                 "if not SAFE_MODE:\n        _register_macro_hotkeys("):
        assert line.replace("\n", "\r\n") in src or line in src, line
    main = open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    assert '"--safe-mode" in sys.argv[1:]' in main and "server.crash_log.end_session()" in main


def test_판이_바뀌면_매크로를_한_벌_남기고_바뀐_것을_띄운다(tmp_path, monkeypatch):
    import backend.server as server
    saves = tmp_path / "saves"
    saves.mkdir()
    (saves / "정산.json").write_text("{}", encoding="utf-8")
    (saves / "app_settings.json").write_text("{}", encoding="utf-8")
    store = {"cfg": {"last_run_version": "0.9.0"}}
    monkeypatch.setattr(server, "SAVES_DIR", str(saves))
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(store["cfg"]))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: store.update(cfg=dict(cfg)))
    monkeypatch.setattr(server, "_WHATS_NEW_PENDING", [])
    server._start_release_bookkeeping()
    backups = os.listdir(tmp_path / "backups")
    assert len(backups) == 1 and os.listdir(tmp_path / "backups" / backups[0]) == ["정산.json"]
    assert server._WHATS_NEW_PENDING and store["cfg"]["last_run_version"] == build_info.APP_VERSION
    monkeypatch.setattr(server, "_WHATS_NEW_PENDING", [])
    server._start_release_bookkeeping()              # 같은 판으로 다시 켜면 아무것도 안 한다
    assert server._WHATS_NEW_PENDING == [] and len(os.listdir(tmp_path / "backups")) == 1


def test_처음_설치면_바뀐_것을_안_띄운다():
    assert release_notes.whats_new_since("", "1.0.0") == []
    assert release_notes.whats_new_since("0.9.0", "1.0.0")[0][0] == "1.0.0"


# ---------------------------------------------------------------- F2
def test_앱_판은_스토어_명세와_같다():
    manifest = open(os.path.join(ROOT, "packaging", "AppxManifest.xml"), encoding="utf-8").read()
    version = re.search(r'<Identity[^>]*Version="(\d+\.\d+\.\d+)\.\d+"', manifest, re.S).group(1)
    assert version == build_info.APP_VERSION
    assert build_info.APP_VERSION in release_notes.WHATS_NEW


def test_저장하면_만든_판과_저장한_판을_적는다(tmp_path):
    eng = MacroEngine()
    path = str(tmp_path / "m.json")
    eng.save_to_file(path)
    data = json.load(open(path, encoding="utf-8"))
    assert data["app_versions"] == {"created": build_info.APP_VERSION, "saved": build_info.APP_VERSION}
    other = MacroEngine()
    assert other.load_from_file(path) and other.saved_with == build_info.APP_VERSION
    assert "app_versions" not in MacroEngine().macro_data_dict()      # 옛 매크로·새 매크로는 저장 전까지 그대로


def test_옛_매크로를_처음_돌리면_바뀐_규칙을_한_번_알린다():
    eng = MacroEngine()
    eng.macro_name = "정산"
    eng.conditions = [{"cond_type": "variable", "var_name": "코드", "var_operator": "==", "var_value": "007"}]
    notes, seen = [], set()
    eng.update_status = notes.append

    def seen_once(macro, change_id):
        key = (macro, change_id)
        if key in seen:
            return True
        seen.add(key)
        return False
    eng.behavior_notice_seen = seen_once
    first = eng._note_behavior_changes()
    assert first and "'정산'을(를) 만든 뒤" in notes[0]
    assert eng._note_behavior_changes() == []                     # 두 번째는 조용하다
    eng.saved_with = build_info.APP_VERSION
    seen.clear()
    assert eng._note_behavior_changes() == []                     # 이 판에서 저장한 매크로는 알릴 것이 없다


def test_판_번호_비교():
    assert release_notes.version_tuple("1.10.0") > release_notes.version_tuple("1.9.9")
    assert release_notes.version_tuple("") == (0,) and release_notes.version_tuple("abc") == (0,)
