# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🗂 저장 폴더 지켜보기(처음 쓰는 사람 시험 9차).

왼쪽 '최근 작업' 목록은 화면에서 저장·열기 할 때만 다시 읽어, AI 저장·탐색기 복사·글 형식 '파일로 저장' 같은 화면 밖 저장은
'저장된 파일이 없습니다 / 전체 보기 (0)'으로 남았다. 쓰는 자리마다 알리게 하지 않고 서버가 폴더 자체를 보고, 바뀌었을 때만
'saves_changed'를 보낸다 - 그래서 새로 생기는 저장 자리도 따로 연결할 필요가 없다.
"""
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def watch(monkeypatch, tmp_path):
    import backend.server as server

    saves = tmp_path / "saves"
    saves.mkdir()
    sent = []
    monkeypatch.setattr(server, "SAVES_DIR", str(saves))
    monkeypatch.setattr(server, "RECENT_FILES_PATH", str(saves / "recent_files.json"))
    monkeypatch.setattr(server, "broadcast_event", lambda evt: sent.append(evt))
    monkeypatch.setitem(server._SAVES_WATCH, "signature", None)
    server._saves_watch_tick()             # 첫 번은 기준만 잡는다
    assert sent == []
    return server, saves, sent


def test_바뀐_것이_없으면_보내지_않는다(watch):
    server, _saves, sent = watch
    assert server._saves_watch_tick() is False
    assert sent == []


def test_새_매크로가_생기면_한_번만_알린다(watch):
    server, saves, sent = watch
    (saves / "새 매크로.ams").write_text("version 2\n", encoding="utf-8")
    assert server._saves_watch_tick() is True
    assert sent == [{"type": "saves_changed"}]
    assert server._saves_watch_tick() is False
    assert len(sent) == 1


def test_고쳐_쓰면_알린다(watch):
    server, saves, sent = watch
    path = saves / "작업.json"
    path.write_text("{}", encoding="utf-8")
    server._saves_watch_tick()
    path.write_text('{"cycles": []}', encoding="utf-8")       # 크기가 바뀐다
    assert server._saves_watch_tick() is True
    assert len(sent) == 2


def test_매크로가_아닌_파일과_일_파일은_알리지_않는다(watch):
    server, saves, sent = watch
    (saves / "_autosave.json").write_text("{}", encoding="utf-8")
    (saves / "app_settings.json").write_text("{}", encoding="utf-8")
    (saves / "_agent_run_abc.json").write_text("{}", encoding="utf-8")     # AI 실행 스냅샷 - 곧 지워진다
    (saves / "x.ams.tmp").write_text("", encoding="utf-8")                # 원자적 저장의 임시 파일
    assert server._saves_watch_tick() is False
    assert sent == []
    assert server._list_macro_files() == []


def test_지우면_알린다(watch):
    server, saves, sent = watch
    path = saves / "삭제할 것.ams"
    path.write_text("version 2\n", encoding="utf-8")
    server._saves_watch_tick()
    path.unlink()
    assert server._saves_watch_tick() is True
    assert len(sent) == 2


def test_최근_순서가_바뀌면_알린다(watch):
    server, saves, sent = watch
    (saves / "a.ams").write_text("version 2\n", encoding="utf-8")
    server._saves_watch_tick()
    (saves / "recent_files.json").write_text(json.dumps(["a.ams"]), encoding="utf-8")
    assert server._saves_watch_tick() is True
    assert len(sent) == 2


def test_폴더가_없어도_조용히_넘어간다(watch, monkeypatch):
    server, saves, sent = watch
    monkeypatch.setattr(server, "SAVES_DIR", str(saves / "없는 폴더"))
    monkeypatch.setattr(server, "RECENT_FILES_PATH", str(saves / "없는 폴더" / "recent_files.json"))
    server._saves_watch_tick()               # 목록이 비었다 - 한 번 알릴 수는 있어도 터지지 않는다
    assert server._saves_watch_tick() is False


def test_앱이_켜질_때_폴더_지켜보기를_시작한다():
    """마지막 관문은 폴더다 - 시작에 연결돼 있지 않으면 어느 저장 자리도 목록을 새로 고치지 않는다."""
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        src = handle.read()
    start = src.index("async def startup_event")
    body = src[start:src.index("\n@app.", start)]
    assert "_start_saves_watch()" in body


def test_화면은_saves_changed와_다시_연결될_때_목록을_다시_읽는다():
    with open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8") as handle:
        js = handle.read()
    branch = re.search(r"data\.type === 'saves_changed'\) \{(.*?)\} else if", js, re.S)
    assert branch and "this.refreshRecentFiles()" in branch.group(1)
    onopen = js[js.index("this.ws.onopen"):js.index("this.ws.onmessage")]
    assert "this.refreshRecentFiles()" in onopen
