# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""A stopped flag does not mean an input worker has actually exited."""
import os
import threading
from tempfile import TemporaryDirectory

from backend.agent_runtime import AgentRuntime, AgentRuntimeError
from tests.test_agent_runtime import _FakeRuntimeEngine, _MainEngine, _macro_data


def test_partial_start_retains_input_ownership_until_worker_exits():
    release = threading.Event()
    engines = []

    class DelayedCleanupEngine(_FakeRuntimeEngine):
        def start_macro(self, dry_run=False):
            self.is_running = True
            self.macro_thread = threading.Thread(target=lambda: release.wait(5), daemon=True)
            self.macro_thread.start()
            engines.append(self)
            raise RuntimeError("failure after worker start")

        def stop_macro(self):
            # Real stop_macro also returns after its bounded join times out.
            self.is_running = False

    with TemporaryDirectory(prefix="ornel_cleanup_") as folder:
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"),
                               engine_factory=DelayedCleanupEngine)
        main = _MainEngine(_macro_data())
        try:
            try:
                runtime.start_run("current", main)
            except AgentRuntimeError as exc:
                assert exc.code == "start_failed"
            assert engines[0].macro_thread.is_alive()
            assert runtime.has_active_run(), "Live input worker lost ownership after failed start"
            try:
                runtime.start_run("current", main)
            except AgentRuntimeError as exc:
                assert exc.code == "run_conflict", exc.code
            else:
                assert False, "Another input engine started during cleanup"
        finally:
            release.set()
            for engine in engines:
                engine.macro_thread.join(1)
        assert not runtime.has_active_run(), "Exited worker permanently held the input slot"
