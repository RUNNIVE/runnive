# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 G그룹 - 큰 매크로에서도 가볍게.

G1 편집 한 번에 매크로 전체를 여러 번 복사 / G2 실행 취소가 칸 전체를 두 벌 / G3 모든 창에 매크로 전체 /
G4 바뀐 게 없어도 1분마다 자동 저장 / G5 버전 30벌 무압축 / G6 시작 때 requests / G7 녹화 중 이벤트마다 상태
"""
import gzip
import json
import os
import time

import backend.server as server
from backend.undo_history import UndoHistory
from backend.workflow_versions import VersionStore


def _big_state(n):
    return {"actions": {f"a{i}": {"type": "single", "name": f"클릭 {i}", "coords": [[i, i]]} for i in range(n)},
            "cycles": [], "conditions": []}


# ---------------------------------------------------------------- G2
def test_실행_취소_기록은_칸을_압축해_들고_되돌리기는_그대로():
    history = UndoHistory()
    before = _big_state(2000)
    after = json.loads(json.dumps(before))
    after["actions"]["a5"]["name"] = "변경됨"
    entry = history.record(before, after, "action")
    raw = len(json.dumps(before["actions"], ensure_ascii=False)) * 2
    assert entry.size < raw / 4                                   # 칸 두 벌을 그대로 들고 있지 않는다
    assert entry.before_fields["actions"]["a5"]["name"] == "클릭 5"   # 강제 되돌리기에 쓸 원래 칸은 그대로 꺼낸다
    result = history.undo("action", after)
    assert result["status"] == "ok" and result["state"]["actions"]["a5"]["name"] == "클릭 5"


def test_기록_전체에_크기_상한이_있다():
    history = UndoHistory(max_entries=1000, max_bytes=200_000)
    state = _big_state(1500)
    for i in range(40):
        nxt = json.loads(json.dumps(state))
        nxt["actions"][f"a{i}"]["name"] = f"수정함 {i}"
        history.record(state, nxt, "action")
        state = nxt
    assert history.total_bytes() <= 200_000
    assert history.can_undo("action")                            # 방금 것은 남는다


# ---------------------------------------------------------------- G1
def test_요청_끝에서_바뀐_게_없으면_다시_찍지_않는다():
    import inspect
    src = inspect.getsource(server._track_undo_per_request)
    assert 'holder.get("settled_rev") != _current_state_revision()' in src
    assert 'holder["settled_rev"] = _current_state_revision()' in inspect.getsource(server._settle_undo_for_display)
    full = inspect.getsource(server.get_full_state)
    assert full.count("engine.macro_fingerprint()") == 1 and "engine.is_dirty()" not in full


# ---------------------------------------------------------------- G3
def test_상태_바_창에는_매크로_전체를_보내지_않는다(monkeypatch):
    built = []
    monkeypatch.setattr(server, "_loop", object())
    monkeypatch.setattr(server, "get_full_state", lambda: built.append(1) or {})

    class _Overlay:
        async def send_text(self, _payload):
            return None
    overlay = _Overlay()
    monkeypatch.setattr(server, "active_websockets", [overlay])
    monkeypatch.setattr(server, "_LITE_WEBSOCKETS", {overlay})
    server.broadcast_state_update()
    assert built == []                                          # 받을 화면이 상태 바뿐이면 상태를 만들지도 않는다
    js = open(os.path.join(os.path.dirname(server.__file__), "..", "frontend", "overlay.js"), encoding="utf-8").read()
    assert "/ws?client=overlay" in js


# ---------------------------------------------------------------- G4
def test_자동_저장은_바뀐_게_없으면_다시_쓰지_않는다(tmp_path, monkeypatch):
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng._saved_fingerprint = "옛것"
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "AUTOSAVE_PATH", str(tmp_path / "autosave.json"))
    monkeypatch.setattr(server, "_LAST_AUTOSAVE_FP", None)
    writes = []
    real = server._atomic_write_json
    monkeypatch.setattr(server, "_atomic_write_json",
                        lambda path, data, **kw: writes.append(kw) or real(path, data, **kw))
    assert server.write_autosave() is True
    assert server.write_autosave() is False and len(writes) == 1
    assert writes[0].get("indent") is None                        # 들여쓰기 없이
    eng.variables["새"] = 1.0
    assert server.write_autosave() is True and len(writes) == 2


# ---------------------------------------------------------------- G5
def test_버전은_압축해_두고_옛_버전도_읽는다(tmp_path):
    store = VersionStore(str(tmp_path / "versions"))
    text = "action 클릭\n" * 5000
    entry = store.snapshot("w.ams", text=text)
    folder = store._dir("w.ams")
    path = os.path.join(folder, entry["id"] + ".ams.gz")
    assert os.path.isfile(path) and os.path.getsize(path) < len(text.encode("utf-8")) / 10
    assert store.read("w.ams", entry["id"]) == text and gzip.decompress(open(path, "rb").read()).decode() == text


# ---------------------------------------------------------------- G6
def test_requests는_실제로_보낼_때_불러온다():
    import backend.notifier as notifier
    assert type(notifier.requests).__name__ == "_LazyRequests"
    assert callable(notifier.requests.post)


# ---------------------------------------------------------------- G7
def test_녹화_중_상태는_초당_4번까지만(monkeypatch):
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.recorded_steps = []
    sent = []
    eng.update_status = sent.append
    clock = {"t": 100.0}
    monkeypatch.setattr("macro_core.time.monotonic", lambda: clock["t"])
    for i in range(20):
        eng.recorded_steps.append({})
        eng._recording_progress_status()
        clock["t"] += 0.02
    assert len(sent) == 2                                         # 0.4초 동안 20개 이벤트 → 2번


def test_두번째_방송부터는_바뀐_칸과_바뀐_액션만_보낸다(monkeypatch):
    import asyncio as _asyncio
    sent = []

    class _Main:
        async def send_text(self, payload):
            sent.append(json.loads(payload))
    main = _Main()
    loop = _asyncio.new_event_loop()
    import threading as _threading
    _threading.Thread(target=loop.run_forever, daemon=True).start()
    states = iter([
        {"state_revision": 1, "actions": {f"a{i}": {"name": f"클릭 {i}"} for i in range(3)}, "variables": {"x": 1}},
        {"state_revision": 2, "actions": {"a0": {"name": "변경됨"}, "a1": {"name": "클릭 1"}}, "variables": {"x": 1}},
    ])
    monkeypatch.setattr(server, "_loop", loop)
    monkeypatch.setattr(server, "get_full_state", lambda: next(states))
    monkeypatch.setattr(server, "active_websockets", [main])
    monkeypatch.setattr(server, "_LITE_WEBSOCKETS", set())
    monkeypatch.setattr(server, "_SENT_STATE", {"parts": None, "revision": None})
    server.broadcast_state_update()
    server.broadcast_state_update()
    deadline = time.time() + 3
    while len(sent) < 2 and time.time() < deadline:
        time.sleep(0.02)
    loop.call_soon_threadsafe(loop.stop)
    assert sent[0]["type"] == "state_update"
    patch = sent[1]
    assert patch["type"] == "state_patch" and patch["base_revision"] == 1 and patch["state_revision"] == 2
    assert patch["actions"] == {"set": {"a0": {"name": "변경됨"}}, "delete": ["a2"]}
    assert "variables" not in patch["data"] and patch["data"]["state_revision"] == 2
