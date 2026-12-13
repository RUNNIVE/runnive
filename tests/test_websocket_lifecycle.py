# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""WebSocket disconnect cleanup must be idempotent and leak-free."""

import asyncio

from fastapi import WebSocketDisconnect


class _Socket:
    headers = {}

    def __init__(self, server, *, pre_remove=False, receive_error=None):
        self.server = server
        self.pre_remove = pre_remove
        self.receive_error = receive_error

    async def accept(self):
        pass

    async def send_text(self, _payload):
        pass

    async def receive_text(self):
        if self.pre_remove and self in self.server.active_websockets:
            self.server.active_websockets.remove(self)
        if self.receive_error is not None:
            raise self.receive_error
        raise WebSocketDisconnect()

    async def close(self, **_kwargs):
        pass


def test_disconnect_after_send_callback_cleanup_is_idempotent():
    import backend.server as server

    original = list(server.active_websockets)
    server.active_websockets.clear()
    socket = _Socket(server, pre_remove=True)
    try:
        asyncio.run(server.websocket_endpoint(socket))
        assert socket not in server.active_websockets
    finally:
        server.active_websockets[:] = original


def test_unexpected_receive_failure_also_removes_dead_socket():
    import backend.server as server

    original = list(server.active_websockets)
    server.active_websockets.clear()
    socket = _Socket(server, receive_error=ConnectionResetError("closed"))
    try:
        asyncio.run(server.websocket_endpoint(socket))
        assert socket not in server.active_websockets
    finally:
        server.active_websockets[:] = original
