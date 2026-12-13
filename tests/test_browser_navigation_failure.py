# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Page.navigate reports network failures inside result, not protocol error."""
import json

from macro_core import MacroTriggerException
from tests.test_browser import _FakeConnection, _engine, _run


class NavigationConnection(_FakeConnection):
    def send(self, raw):
        super().send(raw)
        request = json.loads(raw)
        if request["method"] == "Page.navigate":
            self._queue[-1] = json.dumps({
                "id": request["id"], "result": {
                    "frameId": "test-frame", "loaderId": "test-loader",
                    "errorText": "net::ERR_CONNECTION_REFUSED",
                },
            })


def test_navigation_network_failure_is_recorded():
    engine = _engine(NavigationConnection())
    _run(engine, op="goto", url="http://127.0.0.1:1", on_error="continue")
    assert engine.last_failure is not None, "Navigation failure was reported as success"
    assert engine.last_failure["kind"] == "browser_failed"
    assert "ERR_CONNECTION_REFUSED" in engine.last_failure["detail"]
    assert engine.is_running


def test_navigation_network_failure_honors_stop_policy():
    engine = _engine(NavigationConnection())
    try:
        _run(engine, op="goto", url="http://127.0.0.1:1", on_error="stop")
    except MacroTriggerException:
        pass
    assert not engine.is_running, "Failed navigation ignored on_error=stop"
    assert engine.last_failure["kind"] == "browser_failed"
