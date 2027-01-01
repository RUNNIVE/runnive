# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💾 실행 로그 저장(2026-11-07 사용자 요청).

실행 로그는 최근 500건까지만 남는다. 지키는 것:
  - 💾 저장: 고른 곳에 지금 남은 기록을 오래된 것부터 글 파일로 쓴다(메모장이 바로 읽게 BOM).
  - 자동 저장이 꺼져 있으면, 저장하지 않은 기록이 500건이 되는 순간 화면에 한 번 묻는다(그 뒤로 500건마다).
  - 자동 저장을 켜 두면 500건이 되는 순간(다음 한 건이 저장 안 한 기록을 밀어내기 직전) 저장한다 - 빠지는 기록이 없다.
  - 자동 저장 파일은 최근 EXECUTION_LOG_KEEP_FILES개만 두고 오래된 것은 휴지통으로.
"""
import os

import pytest

import backend.server as server


@pytest.fixture
def log(monkeypatch, tmp_path):
    asked = []
    recycled = []
    monkeypatch.setattr(server, "EXECUTION_LOG_DIR", str(tmp_path / "실행 로그"))
    monkeypatch.setattr(server, "broadcast_ui_command", lambda command: asked.append(command))
    monkeypatch.setattr(server.MacroEngine, "_send_to_recycle_bin",
                        staticmethod(lambda path: (recycled.append(os.path.basename(path)), os.remove(path))))
    monkeypatch.setattr(server.diagnostics, "append_rotating_jsonl", lambda *a, **k: None)
    monkeypatch.setattr(server, "_loop", None)
    server.execution_log.clear()
    server._mark_execution_log_saved()
    monkeypatch.setattr(server, "_log_auto_save", [False])
    yield {"asked": asked, "recycled": recycled, "dir": tmp_path / "실행 로그", "tmp": tmp_path}
    server.execution_log.clear()
    server._mark_execution_log_saved()


def _add(n, start=0):
    for i in range(start, start + n):
        server._append_execution_log(f"단계 {i}")


def _auto_files(log):
    return sorted(os.listdir(log["dir"])) if log["dir"].exists() else []


def test_500건이_되면_한_번_묻고_그_뒤로는_500건마다(log):
    _add(499)
    assert log["asked"] == []
    _add(1, 499)
    assert log["asked"] == ["execution_log_full"]
    _add(499, 500)
    assert log["asked"] == ["execution_log_full"]              # 매 건마다 묻지 않는다
    _add(1, 999)
    assert log["asked"] == ["execution_log_full"] * 2
    assert _auto_files(log) == []                              # 꺼져 있으면 저절로 쓰지 않는다


def test_자동_저장을_켜면_묻지_않고_빠짐없이_저장한다(log):
    server._log_auto_save[0] = True
    _add(1200)
    assert log["asked"] == []
    files = _auto_files(log)
    assert len(files) == 2                                     # 500·1000번째에서 저장(1001번째 '자동 저장' 안내 포함)
    saved = []
    for name in files:
        text = (log["dir"] / name).read_text(encoding="utf-8-sig")
        saved += [line.split("  ", 1)[1] for line in text.splitlines()[2:] if "  " in line]
    numbers = [int(m.split()[1]) for m in saved if m.startswith("단계 ")]
    assert numbers == list(range(len(numbers))) and numbers[-1] >= 990    # 처음부터 이어서, 빠진 줄 없음


def test_저장_글은_오래된_것부터_접은_횟수와_함께(log):
    server._append_execution_log("시작")
    for _ in range(3):
        server._append_execution_log("같은 말")
    server._append_execution_log("끝")
    path = log["tmp"] / "나.txt"
    server._write_execution_log(str(path), list(server.execution_log))
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")                     # 메모장이 한글을 바로 읽게
    lines = raw.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("RUNNIVE 실행 로그") and "3건" in lines[0]
    assert lines[2].endswith("시작") and lines[3].endswith("같은 말  (×3)") and lines[4].endswith("끝")


def test_저장_단추는_고른_곳에_쓰고_다시_500건을_센다(log, monkeypatch):
    target = log["tmp"] / "내가 선택한 곳"
    monkeypatch.setattr(server, "_pick_path", lambda kind, **k: str(target))
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    _add(10)
    res = server.save_execution_log(None)
    assert res["status"] == "saved" and res["path"].endswith(".txt") and res["count"] == 10
    assert os.path.isfile(res["path"])
    assert server._log_unsaved[0] == 0
    monkeypatch.setattr(server, "_pick_path", lambda kind, **k: None)
    assert server.save_execution_log(None)["status"] == "cancelled"


def test_빈_로그는_저장하지_않는다(log, monkeypatch):
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "_pick_path", lambda kind, **k: pytest.fail("저장 창을 표시했다"))
    assert server.save_execution_log(None)["code"] == "empty"


def test_자동_저장_파일은_정해진_수만_남긴다(log, monkeypatch):
    monkeypatch.setattr(server, "EXECUTION_LOG_KEEP_FILES", 2)
    server._log_auto_save[0] = True
    log["dir"].mkdir()
    for name in ("실행로그-20260101-000000-001.txt", "실행로그-20260102-000000-001.txt"):
        (log["dir"] / name).write_text("옛것", encoding="utf-8")
    _add(500)
    assert len(_auto_files(log)) == 2 and log["recycled"] == ["실행로그-20260101-000000-001.txt"]


def test_설정과_화면이_이어져_있다():
    assert server._APP_SETTINGS_DEFAULT["auto_save_execution_log"] is False
    assert "auto_save_execution_log" in server.AppSettingsRequest.model_fields
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    html = open(os.path.join(root, "frontend", "index.html"), encoding="utf-8").read()
    js = open(os.path.join(root, "frontend", "main.js"), encoding="utf-8").read()
    assert 'id="exec-log-autosave"' in html and 'id="exec-log-full-modal"' in html
    assert 'id="set-exec-log-autosave"' in html and "'set-exec-log-autosave'" in js   # 설정 검색에서도 찾게
    assert "api.saveExecutionLog()" in html
    assert "data.command === 'execution_log_full'" in js
    for name in ("saveExecutionLog", "setExecutionLogAutoSave", "showExecutionLogFull", "closeExecutionLogFull",
                 "openExecutionLogFolder"):
        assert f"    async {name}(" in js or f"    {name}(" in js, name

def test_묻는_창에서_자동_저장을_켜도_첫_기록이_빠지지_않는다(log):
    """500건에서 물었고, 그 창에서 자동 저장을 켠 뒤 다음 기록이 왔다 - 가장 오래된 것이 밀려나기 전에 저장한다."""
    _add(500)
    assert log["asked"] == ["execution_log_full"]
    server._log_auto_save[0] = True
    _add(1, 500)
    files = _auto_files(log)
    assert len(files) == 1
    lines = (log["dir"] / files[0]).read_text(encoding="utf-8-sig").splitlines()
    assert lines[2].endswith("단계 0") and lines[-1].endswith("단계 499")
