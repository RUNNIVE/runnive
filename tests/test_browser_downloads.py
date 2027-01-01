# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📥 Ornel이 여는 Edge에서 파일을 받는다(4차 점검 A9).

예전엔 받기를 막아(accept_downloads=False) '정산 엑셀 받기' 클릭이 성공으로 남고 파일은 어디에도 없었다.
진짜 Edge를 **화면 없이**(headless) 띄워 이 PC 안의 시험 페이지에서 받아 본다 - Edge·Playwright가 없으면 건너뛴다.
"""
import http.server
import os
import tempfile
import threading

import pytest

from backend.managed_browser import ManagedBrowserRunner


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/file"):
            body = "이름,금액\n홍길동,1000\n".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''%EC%A0%95%EC%82%B0.csv")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        page = b'<html><body><a id="dl" href="/file">download</a></body></html>'
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *args):
        pass


def test_관리형_Edge에서_받은_파일이_원래_이름으로_남는다():
    try:
        import playwright  # noqa: F401
    except ImportError:
        pytest.skip("Playwright가 없다")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    folder = tempfile.mkdtemp(prefix="ornel_dl_")
    runner = ManagedBrowserRunner(profile_dir=os.path.join(folder, "profile"), headless=True)
    runner.download_dir = os.path.join(folder, "받은 곳")
    try:
        try:
            runner.run(op="goto", url=f"http://127.0.0.1:{server.server_port}/", timeout=20)
        except Exception as exc:     # Edge가 없는 PC(시험 환경)
            pytest.skip(f"Edge를 표시할 수 없다: {exc}")
        runner.run(op="click", target_kind="text", target_value="download", timeout=20)
        runner.run(op="exists", target_kind="text", target_value="download", timeout=5)   # 다음 단계에서 저장된다
        runner.close()
        saved = runner.pop_saved_downloads()
        assert saved and saved[0].endswith("정산.csv"), saved
        with open(saved[0], encoding="utf-8") as handle:
            assert "홍길동" in handle.read()
    finally:
        try:
            runner.close()
        except Exception:
            pass
        server.shutdown()


def test_엔진은_받은_파일을_알리고_경로를_변수에_넣는다():
    from macro_core import MacroEngine
    notes = []
    eng = MacroEngine(update_status_callback=notes.append)
    eng.run_issues = eng._new_run_issues()

    class _Runner:
        def __init__(self, items):
            self.items = items

        def pop_saved_downloads(self):
            items, self.items = self.items, []
            return items
    eng._report_downloads(_Runner([r"C:\Users\me\Downloads\정산.csv"]))
    assert eng.variables["받은 파일"].endswith("정산.csv")
    assert any("파일을 받았습니다" in n for n in notes)
    eng._report_downloads(_Runner(["(받지 못함: 네트워크 끊김)"]))
    assert eng.run_issue_summary()["errors"] == 1
