# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""충돌 기록은 끝없이 커지지 않고, '충돌로 멈췄다'는 정말 멈춘 순간의 기록일 때만 말한다(2026-11-07 실제 앱 확인).

Windows의 faulthandler는 앱 안에서 **처리된** 예외(.NET·WebView2·COM의 접근 위반 등)도 '치명적 예외'로 적는다 -
실제 앱이 멀쩡히 돈 2시간에 14번(한 번에 약 10KB). 예전에는 그 기록이 덧붙기만 해서 끝없이 커졌고, 다음에 켤 때
지난번이 제대로 안 닫혔으면(강제 종료·정전·업데이트) 그 기록만 보고 "프로그램이 통째로 멈춘(충돌) 기록이
있습니다"라고 했다 - 충돌이 아니었는데도.
"""
import json
import os

from backend import crash_log as cl
from backend.crash_log import CrashLog


def _dump(log, mtime):
    with open(log.native_path, "a", encoding="utf-8") as handle:
        handle.write("Windows fatal exception: access violation\n\nThread 0x1 (most recent call first):\n")
    os.utime(log.native_path, (mtime, mtime))


def test_처리된_예외_기록_뒤에도_살아_있었으면_충돌이라_하지_않는다(tmp_path):
    clock = {"t": 1000.0}
    first = CrashLog(str(tmp_path), clock=lambda: clock["t"])
    first.begin_session()
    _dump(first, 1100.0)                 # 도는 중에 처리된 예외가 적혔다
    clock["t"] = 1500.0
    first.heartbeat()                    # 그 뒤로도 살아 있었다
    # end_session 없이 끝남(강제 종료·정전)
    second = CrashLog(str(tmp_path), clock=lambda: 2000.0)
    previous = second.begin_session()
    assert previous and previous["started_at"] == 1000.0
    assert previous["native_crash"] is False


def test_마지막_표시_뒤에_쓰인_기록은_충돌로_알린다(tmp_path):
    clock = {"t": 1000.0}
    first = CrashLog(str(tmp_path), clock=lambda: clock["t"])
    first.begin_session()
    clock["t"] = 1500.0
    first.heartbeat()
    _dump(first, 1530.0)                 # 마지막 표시 뒤에 쓰고 멈췄다
    second = CrashLog(str(tmp_path), clock=lambda: 2000.0)
    assert second.begin_session()["native_crash"] is True


def test_정상으로_닫은_뒤에는_표시를_다시_만들지_않는다(tmp_path):
    log = CrashLog(str(tmp_path), clock=lambda: 1000.0)
    log.begin_session()
    log.end_session()
    log.heartbeat()                      # 닫힌 뒤 늦게 도착한 표시
    assert not os.path.exists(log.marker_path)


def test_표시_파일에는_살아_있던_때가_남는다(tmp_path):
    clock = {"t": 1000.0}
    log = CrashLog(str(tmp_path), clock=lambda: clock["t"])
    log.begin_session()
    clock["t"] = 1060.0
    log.heartbeat()
    with open(log.marker_path, encoding="utf-8") as handle:
        marker = json.load(handle)
    assert marker["started_at"] == 1000.0 and marker["alive_at"] == 1060.0


def test_너무_커진_기록은_켤_때_뒤쪽만_남긴다(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "NATIVE_MAX_BYTES", 4000)
    monkeypatch.setattr(cl, "NATIVE_KEEP_BYTES", 1000)
    log = CrashLog(str(tmp_path))
    os.makedirs(log.logs_dir, exist_ok=True)
    with open(log.native_path, "w", encoding="utf-8") as handle:
        for i in range(600):
            handle.write(f"줄 {i:04d}\n")
    monkeypatch.setattr("faulthandler.enable", lambda **kwargs: None)   # 이 시험 프로세스의 실제 처리기는 건드리지 않는다
    log.install()
    log._native_handle.close()
    data = open(log.native_path, encoding="utf-8").read()
    assert os.path.getsize(log.native_path) < 1200
    assert data.startswith("(오래된 앞부분은 크기 제한으로 삭제했습니다)") and "줄 0599" in data and "줄 0000" not in data


def test_서버가_켤_때_살아_있다는_표시를_시작한다():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "server.py"),
               encoding="utf-8").read()
    assert "crash_log.begin_session()\n        crash_log.start_heartbeat()" in src.replace("\r\n", "\n")
