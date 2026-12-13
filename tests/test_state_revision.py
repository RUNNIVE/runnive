# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""HTTP and WebSocket state snapshots must have one monotonic ordering."""

import threading


def test_state_broadcast_advances_revision_without_connected_websocket():
    import backend.server as server
    from macro_core import MacroEngine

    old_loop = server._loop
    old_engine = server.engine
    server._loop = None
    server.engine = MacroEngine()
    try:
        before = server.get_full_state()["state_revision"]
        server.broadcast_state_update()
        after = server.get_full_state()["state_revision"]
    finally:
        server._loop = old_loop
        server.engine = old_engine

    assert after > before


def test_state_revision_is_unique_across_worker_threads():
    import backend.server as server

    before = server._current_state_revision()
    results = []
    results_lock = threading.Lock()

    def advance():
        revision = server._advance_state_revision()
        with results_lock:
            results.append(revision)

    threads = [threading.Thread(target=advance) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(results) == 20
    assert len(set(results)) == 20
    assert min(results) > before
