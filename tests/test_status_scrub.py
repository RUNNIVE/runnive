# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""상태 메시지가 **화면으로도** 가려져 나가는가.

가리기(scrub)는 원래 실행 로그에만 걸려 있었다. broadcast_status는 로그에는 가린
문구를 넣으면서, WebSocket으로는 원문 msg를 그대로 실어 보냈다. 그래서:

    로그  : 📥 토큰 := "••••••••"
    화면  : 📥 토큰 := "S3cretPassw0rd-abc123"   ← 상태 표시줄에 평문

도움말이 "저장한 값은 다시 보여주지 않습니다 — 화면에 띄우는 순간 스크린샷이나
화면 공유로 새기 때문입니다"라고 약속한 바로 그 경로다. 로그만 막고 화면을 열어두면
가리기의 목적 자체가 없어진다("변수에 값 저장"은 담은 값을 상태 메시지에 그대로 적는다).
"""

import asyncio
import json
import threading

from backend import server

SECRET = "S3cretPassw0rd-abc123"


class _RecordingSocket:
    def __init__(self):
        self.sent = []

    async def send_text(self, payload):
        self.sent.append(payload)


def _capture_broadcast(message):
    """broadcast_status를 실제로 돌려, 로그와 WebSocket에 각각 무엇이 갔는지 돌려준다."""
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()

    socket = _RecordingSocket()
    saved_loop = server._loop
    saved_sockets = list(server.active_websockets)
    log_before = len(server.execution_log)
    try:
        server._loop = loop
        server.active_websockets.clear()
        server.active_websockets.append(socket)
        server.broadcast_status(message)
        # 전송은 이벤트 루프에 예약된다. 실제로 돌 시간을 준다.
        done = threading.Event()
        loop.call_soon_threadsafe(done.set)
        done.wait(timeout=5)
    finally:
        server._loop = saved_loop
        server.active_websockets.clear()
        server.active_websockets.extend(saved_sockets)
        loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout=5)

    logged = [entry["message"] for entry in list(server.execution_log)[log_before:]]
    screen = [json.loads(payload)["message"] for payload in socket.sent]
    return logged, screen


def test_화면에도_가린_문구가_간다():
    store = server.credentials
    store.set("시험토큰", SECRET)
    try:
        logged, screen = _capture_broadcast(f'📥 토큰 := "{SECRET}"')
        assert logged and SECRET not in logged[0], f"로그에 평문이 남았습니다: {logged}"
        assert screen, "WebSocket으로 아무것도 안 갔습니다 - 시험이 헛돕니다"
        assert SECRET not in screen[0], \
            f"상태 표시줄로 평문이 나갔습니다: {screen[0]}"
    finally:
        store.delete("시험토큰")


def test_보통_메시지는_그대로_간다():
    """가리느라 멀쩡한 상태 메시지를 망가뜨리지 않았는지."""
    logged, screen = _capture_broadcast("▶️ 실행: notepad.exe")
    assert logged[0] == "▶️ 실행: notepad.exe"
    assert screen[0] == "▶️ 실행: notepad.exe"


def test_로그와_화면이_같은_문구를_본다():
    """둘이 어긋나면 사용자가 화면에서 본 줄을 로그에서 못 찾는다."""
    store = server.credentials
    store.set("시험토큰2", SECRET)
    try:
        logged, screen = _capture_broadcast(f"클릭 실패 — {SECRET} 근처")
        assert logged[0] == screen[0], f"로그={logged[0]!r} 화면={screen[0]!r}"
    finally:
        store.delete("시험토큰2")
