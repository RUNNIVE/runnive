# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""18차 뒤 작은 묶음(2026-11-23): 데이터 폴더 열기·경로 복사(15차 남김), 리허설의 '⏱ 뒤에 N초 대기' 설명(17·18차).
실제 탐색기는 열지 않는다(os.startfile을 바꿔 끼운다).
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class _FakeRequest:
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin is not None else {}


def test_데이터_폴더_경로와_열기는_앱_창에서만(monkeypatch):
    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_small_r18_")
    import backend.server as srv
    assert srv.get_data_folder() == {"status": "ok", "path": srv.DATA_DIR}
    opened = []
    monkeypatch.setattr(srv.os, "startfile", lambda p: opened.append(p), raising=False)
    blocked = srv.open_data_folder(_FakeRequest("https://evil.example"))
    assert opened == [] and not (isinstance(blocked, dict) and blocked.get("status") == "ok")
    res = srv.open_data_folder(_FakeRequest("http://127.0.0.1:8000"))
    assert res["status"] == "ok" and opened == [srv.DATA_DIR]


def test_리허설_대기_안내는_무엇이고_어디서_바꾸는지_말한다():
    from macro_core import MacroEngine
    engine = MacroEngine()
    events = []
    engine.dry_run_event_callback = events.append
    engine.dry_run = True
    engine._rehearsal_wait_noted = False
    note = engine._dry_run_wait_note({"interval_mode": "fixed", "interval": 1, "interval_unit": "s"})
    assert note == " · ⏱ 뒤에 1초 대기"
    said = " ".join(str(e.get("message")) for e in events)
    assert "액션을 실행한 뒤 대기하는 시간" in said and "기본 1초" in said and "'실행 후 대기'" in said
