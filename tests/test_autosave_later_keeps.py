# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""복구 창의 '나중에'는 정말로 지난번 백업을 남겨 둔다(2026-11-08 실제 화면).

도움말: "'나중에'를 고르면 백업본을 그대로 두므로 다음에 켤 때 다시 물어봅니다." 그런데 복구 창도 이번 실행의 자동
저장도 같은 파일을 써서, '나중에' 뒤에 무엇이든 고치면 1분 안에 이번 내용이 지난번 백업을 덮었고, 저장하거나 앱을
정상으로 끄면 지웠다. 앱 안에서 화면만 다시 읽어도 이번 실행의 자동 저장본을 '비정상 종료로 남은 것'이라며 물었다.
"""
import inspect
import json
import os
import tempfile

import pytest

import backend.server as server
from macro_core import MacroEngine

OLD = {"actions": {"a": {"id": "a", "type": "single", "coords": [[1, 1]]}}, "action_order": ["a"],
       "cycles": [{"name": "지난번", "actions": ["a"]}], "conditions": [],
       "global_sequence": [{"type": "cycle", "cycle_index": 0}]}


@pytest.fixture
def place(monkeypatch):
    folder = tempfile.mkdtemp(prefix="ornel_autosave_later_")
    monkeypatch.setattr(server, "SAVES_DIR", folder)
    monkeypatch.setattr(server, "AUTOSAVE_PATH", os.path.join(folder, "_autosave.json"))
    monkeypatch.setattr(server, "_LAST_AUTOSAVE_FP", None)
    trashed = []
    monkeypatch.setattr(MacroEngine, "_send_to_recycle_bin", staticmethod(lambda p: (trashed.append(p), os.remove(p))))
    folder_info = type("P", (), {})()
    folder_info.dir, folder_info.trashed = folder, trashed
    return folder_info


def _write_current(data):
    data = dict(data, **{server.AUTOSAVE_META_KEY: {"saved_at": 1.0}})
    with open(server.AUTOSAVE_PATH, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)


def test_켤_때_옮겨_두면_이번_실행의_자동_저장_저장_정상_종료가_건드리지_않는다(place):
    _write_current(OLD)                                     # 지난번이 비정상 종료로 남긴 것
    server._set_aside_previous_autosave()
    assert not os.path.exists(server.AUTOSAVE_PATH)
    assert server.autosave_status()["found"] is True        # 복구 창 - 사용자가 '나중에'
    _write_current({"actions": {}, "cycles": [{"name": "이번", "actions": ["b"]}]})   # 이번 실행의 자동 저장
    server.clear_autosave()                                  # 저장하거나 정상으로 끄면
    status = server.autosave_status()
    assert status["found"] is True and status["action_count"] == 1      # 지난번 것이 그대로 남아 다음에 또 묻는다
    previous = json.load(open(server._previous_autosave_path(), encoding="utf-8"))
    assert previous["cycles"][0]["name"] == "지난번"


def test_지난번이_정상으로_닫혔으면_화면을_다시_읽어도_묻지_않는다(place):
    _write_current(OLD)                                      # 이번 실행이 방금 쓴 자동 저장본
    assert server.autosave_status() == {"found": False}
    assert os.path.exists(server.AUTOSAVE_PATH)              # 이번 실행의 백업은 그대로 둔다


def test_나중에로_남긴_것이_있는데_또_비정상_종료되면_옛것은_휴지통으로(place):
    _write_current(OLD)
    server._set_aside_previous_autosave()
    older = server._previous_autosave_path()
    _write_current({"actions": {"b": {"type": "single"}}, "cycles": [{"name": "더 새것", "actions": ["b"]}]})
    server._set_aside_previous_autosave()
    assert place.trashed == [older]
    assert json.load(open(older, encoding="utf-8"))["cycles"][0]["name"] == "더 새것"


def test_빈_새_매크로가_남았으면_옛_백업을_밀어내지_않는다(place):
    _write_current(OLD)
    server._set_aside_previous_autosave()
    _write_current({"actions": {}, "cycles": [{"name": "사이클 1", "actions": []}], "conditions": []})
    server._set_aside_previous_autosave()
    assert place.trashed == [] and not os.path.exists(server.AUTOSAVE_PATH)
    assert json.load(open(server._previous_autosave_path(), encoding="utf-8"))["cycles"][0]["name"] == "지난번"


def test_복구와_버리기는_옮겨_둔_것만_다룬다(place, monkeypatch):
    _write_current(OLD)
    server._set_aside_previous_autosave()
    _write_current({"actions": {}, "cycles": []})                       # 이번 실행의 자동 저장본
    assert server.autosave_discard()["status"] == "discarded"
    assert not os.path.exists(server._previous_autosave_path()) and os.path.exists(server.AUTOSAVE_PATH)


def test_복구_창이_쓰는_자리와_켤_때_옮기는_순서():
    # 복구 창(묻기·복구·버리기)이 이번 실행의 자동 저장 파일을 다시 직접 쓰면 '나중에'가 또 깨진다.
    for fn in (server.autosave_status, server.autosave_recover, server.autosave_discard):
        src = inspect.getsource(fn)
        assert "AUTOSAVE_PATH" not in src and "clear_autosave" not in src, fn.__name__
    start = inspect.getsource(server.startup_event)
    assert start.index("_set_aside_previous_autosave()") < start.index("target=_autosave_loop")
    import backend.data_backup as data_backup
    assert "_autosave_previous.json" in data_backup.EXCLUDE_NAMES       # 다른 PC로 옮겨 가 거짓으로 묻지 않게
