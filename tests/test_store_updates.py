# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🛒 조용한 업데이트와 업데이트로 닫힐 때(4차 점검 A8).

실물 스토어는 스토어에서 받은 앱으로만 확인된다 - 여기서는 스토어에 묻는 함수를 바꿔 끼워 규칙을 본다.
"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend import store_updates as su


def test_압축본에서는_스토어에_묻지도_않는다(monkeypatch):
    import app_identity
    monkeypatch.setattr(app_identity, "package_full_name", lambda: None)
    assert su.check_updates() == 0 and su.install_updates_silently() == "not_packaged"


# ---------------------------------------------------------------- 업데이트
def test_업데이트는_하루_한_번_묻고_쉬는_때만_받는다():
    clock = {"t": 10_000.0}
    idle = {"v": False}
    calls = {"check": 0, "install": 0}

    def check(_h):
        calls["check"] += 1
        return 1

    def install(_h):
        calls["install"] += 1
        return "completed"
    up = su.StoreUpdater(is_idle=lambda: idle["v"], check=check, install=install, clock=lambda: clock["t"])
    assert up.tick() == "waiting_idle" and calls == {"check": 1, "install": 0}
    clock["t"] += 600
    assert up.tick() == "waiting_idle" and calls["check"] == 1       # 하루 안엔 다시 묻지 않는다
    idle["v"] = True
    assert up.tick() == "installing" and calls["install"] == 1


def test_설치가_실패하면_다음_날_다시():
    clock = {"t": 10_000.0}

    def install(_h):
        raise RuntimeError("스토어 오류")
    up = su.StoreUpdater(is_idle=lambda: True, check=lambda _h: 1, install=install, clock=lambda: clock["t"])
    assert up.tick() == "install_failed" and up.pending == 0
    clock["t"] += 600
    assert up.tick() == "none"


# ---------------------------------------------------------------- 업데이트·Windows 종료로 닫힐 때
def test_닫힐_때_묻지_않고_자동_저장본과_일지를_남긴다(monkeypatch, tmp_path):
    import backend.server as server
    saved, ended = [], []
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_dirty=lambda: True, macro_name="정산"))
    monkeypatch.setattr(server, "write_autosave", lambda: saved.append(1) or True)
    monkeypatch.setattr(server, "SESSION_END_NOTE_PATH", str(tmp_path / "note.json"))

    class _Journal:
        def started_at(self):
            return 1.0

        def end(self, outcome, **kw):
            ended.append((outcome, kw.get("why")))
    monkeypatch.setattr(server, "run_journal", _Journal())
    monkeypatch.setattr(server, "_SESSION_ENDING", server.threading.Event())
    server.prepare_for_session_end("스토어 업데이트")
    assert server.session_ending() and saved == [1]
    assert ended == [("interrupted", "스토어 업데이트로 앱이 닫혀 정지했습니다")]
    said = []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setenv("ORNEL_LAUNCH_REASON", "after-update")
    server._announce_quiet_launch()
    assert "정산" in said[0] and "업데이트 뒤" in said[1]
    assert not os.path.exists(str(tmp_path / "note.json"))


def test_일지는_끝나지_못한_이유를_남긴다(tmp_path):
    from backend.run_journal import RunJournal
    journal = RunJournal(str(tmp_path))
    journal.begin("정산")
    entry = journal.end("interrupted", why="스토어 업데이트로 앱이 닫혀 정지했습니다")
    assert entry["why"].startswith("스토어 업데이트")


def test_본_앱은_다시_켜기를_등록하고_닫기는_종료를_알아본다():
    src = open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    assert 'RegisterApplicationRestart("--after-update", 1 | 2)' in src
    assert "CloseReason.WindowsShutDown" in src and "server.prepare_for_session_end()" in src
    assert "if server.session_ending():" in src and "minimized=LAUNCHED_QUIETLY" in src
    assert "if not server.session_ending():" in src            # 자동 저장본을 지우지 않는다


def test_문서와_부품():
    privacy = open(os.path.join(ROOT, "packaging", "PRIVACY.md"), encoding="utf-8").read()
    assert "자동 업데이트 확인 및 버전 조회" not in privacy and "Microsoft Store에만" in privacy
    notes = open(os.path.join(ROOT, "packaging", "CERTIFICATION_NOTES.md"), encoding="utf-8").read()
    assert "no update checks" not in notes and "11.16" in notes
    assert "winrt-Windows.Services.Store" in open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8").read()
