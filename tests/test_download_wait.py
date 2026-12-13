# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📥 파일 받기 기다리기와 폴더의 '가장 최근 파일'(개선_계획_4차.md A9 남은 것).

'보고서 받기' 클릭은 받기가 끝나길 기다리지 않는다 - 그다음 '파일 열기'가 아직 없는 파일을 찾았다.
이제 웹 단계 '📥 파일 받기 기다리기'가 다 받은 파일을 기다려 경로를 `${받은 파일}`에 넣는다.
"""
import http.server
import os
import tempfile
import threading
import time

import pytest

import script_format
from macro_core import MacroEngine


def _engine(**kw):
    notes = []
    eng = MacroEngine(update_status_callback=notes.append, **kw)
    eng.run_issues = eng._new_run_issues()
    eng.is_running = True
    return eng, notes


# ---------------------------------------------------------------- 폴더의 가장 최근 파일
def test_가장_최근_파일_하나의_전체_경로(tmp_path):
    for i, name in enumerate(["어제.csv", "오늘.csv", "받는중.csv.crdownload", "메모.txt"]):
        p = tmp_path / name
        p.write_text("x", encoding="utf-8")
        os.utime(p, (1000 + i * 10, 1000 + i * 10))
    eng, _ = _engine()
    found = eng._list_folder(str(tmp_path), {"list_kind": "newest", "name_pattern": "*.csv*"})
    assert found == [str(tmp_path / "오늘.csv")]                     # 받는 중인 파일은 뺀다
    assert eng._list_folder(str(tmp_path), {"list_kind": "newest", "name_pattern": "*.pdf"}) == []


def test_가장_최근_파일과_받기_기다리기는_스크립트_검사를_지난다():
    assert "newest" in script_format._FILE_LIST_KINDS
    assert script_format._BROWSER_OP_FIELDS["wait_download"] == ("timeout", "var_name")


# ---------------------------------------------------------------- 다 받은 파일 기다리기
def test_앞_단계_뒤로_생긴_다_받은_파일을_기다린다(tmp_path):
    eng, _ = _engine()
    old = tmp_path / "옛것.csv"                 # 앞 웹 단계 전부터 있던 파일 - 보지 않는다
    old.write_text("old", encoding="utf-8")
    time.sleep(1.2)
    since = time.time()

    def arrive():
        time.sleep(0.3)
        partial = tmp_path / "정산.csv.crdownload"
        partial.write_text("반쯤", encoding="utf-8")
        time.sleep(0.6)
        os.replace(partial, tmp_path / "정산.csv")
    threading.Thread(target=arrive, daemon=True).start()
    path = eng._wait_new_file(str(tmp_path), since, 10)
    assert path == str(tmp_path / "정산.csv")


def test_시간_안에_없으면_실패로_남긴다(tmp_path, monkeypatch):
    eng, _ = _engine()
    monkeypatch.setattr(eng, "_downloads_folder", lambda: str(tmp_path))
    failed = []
    monkeypatch.setattr(eng, "_browser_failed", lambda action, label, op, exc: failed.append((op, str(exc))))
    eng._last_browser_op_at = time.time()
    eng._browser_wait_download({"op": "wait_download", "timeout": 1, "timeout_unit": "s"}, "받기", "app")
    assert failed and failed[0][0] == "wait_download" and "받은 파일이 없습니다" in failed[0][1]


def test_받은_경로를_받은_파일과_고른_변수에(tmp_path, monkeypatch):
    eng, notes = _engine()
    monkeypatch.setattr(eng, "_downloads_folder", lambda: str(tmp_path))
    eng._last_browser_op_at = time.time() - 0.5
    (tmp_path / "보고서.xlsx").write_bytes(b"PK")
    eng._browser_wait_download({"op": "wait_download", "timeout": 5, "var_name": "보고서"}, "받기", "app")
    assert eng.variables["받은 파일"] == str(tmp_path / "보고서.xlsx") == eng.variables["보고서"]
    assert any("받은 파일" in n for n in notes)


def test_앞_웹_단계가_이미_저장했으면_바로(monkeypatch):
    eng, _ = _engine()
    eng._last_browser_op_at = time.time() - 1
    eng._last_download = (time.time(), r"C:\Users\me\Downloads\정산.csv")
    monkeypatch.setattr(eng, "_wait_new_file", lambda *a: pytest.fail("기다릴 필요가 없다"))
    eng._browser_wait_download({"op": "wait_download"}, "받기", "managed")
    assert eng.variables["받은 파일"].endswith("정산.csv")


def test_층마다_같은_동작_이름():
    import backend.server as server
    from backend import managed_browser, simple_workflows  # noqa: F401
    assert "wait_download" in MacroEngine.BROWSER_OPS and "wait_download" in MacroEngine.BROWSER_OPS_RETURN_VALUE
    assert "wait_download" in server.BROWSER_OPS and "wait_download" in managed_browser.OPS
    assert "wait_download" in script_format._BROWSER_OPS and "wait_download" in script_format._MANAGED_BROWSER_OPS
    assert "newest" in server.FILE_LIST_KINDS
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(root, "frontend", "index.html"), encoding="utf-8").read()
    assert 'value="wait_download"' in html and 'value="newest"' in html and "파일 받기 기다리기" in html
    js = open(os.path.join(root, "frontend", "main.js"), encoding="utf-8").read()
    assert "wait_download: ['br-timeout-row'" in js


def test_리허설은_받기_기다리기를_건너뛴다():
    import inspect
    src = inspect.getsource(MacroEngine._dry_run_browser_step)
    assert 'if op == "wait_download" and mode != "all":' in src


# ---------------------------------------------------------------- 진짜 Edge(화면 없이)
class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/file"):
            body = "이름,금액\n홍길동,1000\n".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''%EB%B3%B4%EA%B3%A0%EC%84%9C.csv")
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


def test_관리형_Edge에서_클릭_뒤_받기를_기다린다():
    try:
        import playwright  # noqa: F401
    except ImportError:
        pytest.skip("Playwright가 없다")
    from backend.managed_browser import ManagedBrowserRunner
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    folder = tempfile.mkdtemp(prefix="ornel_dlwait_")
    runner = ManagedBrowserRunner(profile_dir=os.path.join(folder, "profile"), headless=True)
    runner.download_dir = os.path.join(folder, "받은 곳")
    try:
        try:
            runner.run(op="goto", url=f"http://127.0.0.1:{server.server_port}/", timeout=20)
        except Exception as exc:
            pytest.skip(f"Edge를 띄울 수 없다: {exc}")
        runner.run(op="click", target_kind="text", target_value="download", timeout=20)
        found, path = runner.run(op="wait_download", timeout=20)
        assert found and path and path.endswith("보고서.csv"), path
        with open(path, encoding="utf-8") as handle:
            assert "홍길동" in handle.read()
    finally:
        try:
            runner.close()
        except Exception:
            pass
        server.shutdown()
