# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Browser/file errors carry text details and must still produce a report."""
from pathlib import Path
from tempfile import TemporaryDirectory

from backend import failure_package
from tests.test_browser_navigation_failure import NavigationConnection
from tests.test_browser import _engine, _run
from tests.test_failure_package import _FakeEngine


def test_real_browser_failure_builds_readable_report():
    engine = _engine(NavigationConnection())
    _run(engine, op="goto", url="http://127.0.0.1:1")
    with TemporaryDirectory(prefix="ornel_failure_text_") as folder:
        result = failure_package.build(engine.last_failure, engine=_FakeEngine(),
                                       execution_log=[], data_dir=folder)
        assert result is not None, "Text error prevented failure report creation"
        report = Path(result["report"]).read_text(encoding="utf-8")
        assert "net::ERR_CONNECTION_REFUSED" in report
