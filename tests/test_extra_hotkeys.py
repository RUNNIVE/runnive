# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶ 시작·⏸ 일시정지 키 하나 더(2026-12-05, 출시_전_할일 1-4).

노트북은 F9·F10이 음량·밝기 키라 Fn을 같이 눌러야 하고 Pause 키가 아예 없는 것이 많다. 예전엔 '정지 키 하나 더'만 있어
일시정지를 키로 할 방법이 없었다. 시작·일시정지도 정지와 같은 규칙으로 하나씩 더 정한다:
  - 단독 글자 키·RUNNIVE 고정 키는 받지 않는다(이름표는 그 키의 이름으로 알린다)
  - 서로 같은 키, 🎹 매크로 단축키와 같은 키, 정지 키가 들어 있는 조합은 받지 않는다 - 한 번 누르면 두 일이 일어난다
  - 녹화 중에 누른 그 조합은 녹화에 남지 않는다(ctrl·alt는 평소 기록해야 하는 키라 미리 뺄 수 없다)
"""
import threading
import time

import backend.server as server
import macro_core


def _settings(monkeypatch, start=None):
    store = {"cfg": dict(server._APP_SETTINGS_DEFAULT, **(start or {}))}
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(store["cfg"]))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: store.update(cfg=dict(cfg)))
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    return store


def _save(**kw):
    return server.set_app_settings(server.AppSettingsRequest(**kw))


def test_시작_일시정지_키를_정하고_정리해_저장한다(monkeypatch):
    store = _settings(monkeypatch)
    res = _save(extra_start_hotkey="Ctrl + Alt + S", extra_pause_hotkey="ctrl+alt+p")
    assert res.get("status") != "error", res
    assert store["cfg"]["extra_start_hotkey"] == "ctrl+alt+s"
    assert store["cfg"]["extra_pause_hotkey"] == "ctrl+alt+p"
    assert _save(extra_pause_hotkey="").get("status") != "error"
    assert store["cfg"]["extra_pause_hotkey"] == ""


def test_쓸_수_없는_키는_그_키의_이름으로_알린다(monkeypatch):
    store = _settings(monkeypatch)
    for field, label in (("extra_start_hotkey", "시작 키는"), ("extra_pause_hotkey", "일시정지 키는")):
        res = _save(**{field: "p"})
        assert res["status"] == "error" and label in res["message"], res
        res = _save(**{field: "pause"})
        assert res["status"] == "error" and "이미 RUNNIVE 단축키" in res["message"], res
    assert not store["cfg"]["extra_start_hotkey"] and not store["cfg"]["extra_pause_hotkey"]


def test_서로_같거나_정지가_섞인_키는_받지_않는다(monkeypatch):
    store = _settings(monkeypatch, {"extra_stop_hotkey": "ctrl+alt+q", "extra_pause_hotkey": "ctrl+alt+p",
                                    "macro_hotkeys": {"ctrl+alt+1": "a.ams"}})
    for combo, why in (("alt+ctrl+q", "정지 키 하나 더"), ("ctrl+alt+shift+q", "정지"), ("shift+f10", "F10"),
                       ("alt+ctrl+p", "일시정지 키 하나 더"), ("ctrl+alt+1", "a.ams")):
        res = _save(extra_start_hotkey=combo)
        assert res["status"] == "error" and why in res["message"], (combo, res)
    assert not store["cfg"]["extra_start_hotkey"]
    # 정지 키를 새로 정할 때 그 키가 들어 있는 시작·일시정지 키가 있으면 막는다 - 그 키를 누르면 정지가 먼저 먹는다.
    res = _save(extra_stop_hotkey="ctrl+p")
    assert res["status"] == "error" and "일시정지 키 하나 더" in res["message"], res
    assert store["cfg"]["extra_stop_hotkey"] == "ctrl+alt+q"


def test_한_번에_함께_바뀌는_칸끼리도_견준다(monkeypatch):
    store = _settings(monkeypatch)
    res = _save(extra_start_hotkey="ctrl+alt+k", extra_pause_hotkey="alt+ctrl+k")
    assert res["status"] == "error", res
    assert not store["cfg"]["extra_start_hotkey"] and not store["cfg"]["extra_pause_hotkey"]


def test_바꾸지_않은_칸은_다시_검사하지_않는다(monkeypatch):
    """설정 창은 저장할 때마다 세 칸을 다 보낸다. 다른 칸을 고칠 때 이미 받은 키 때문에 저장이 막히면 안 된다."""
    store = _settings(monkeypatch, {"extra_start_hotkey": "ctrl+alt+s"})
    res = _save(extra_start_hotkey="ctrl+alt+s", extra_stop_hotkey="", extra_pause_hotkey="ctrl+alt+p")
    assert res.get("status") != "error", res
    assert store["cfg"]["extra_pause_hotkey"] == "ctrl+alt+p"


def test_매크로_단축키도_시작_일시정지_키와_같으면_받지_않는다(monkeypatch):
    store = _settings(monkeypatch, {"extra_start_hotkey": "ctrl+alt+s", "extra_pause_hotkey": "ctrl+alt+p"})
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "_register_macro_hotkeys", lambda mapping: None)
    for combo, why in (("alt+ctrl+s", "시작 키 하나 더"), ("ctrl+alt+p", "일시정지 키 하나 더")):
        res = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="b.ams", combo=combo), object())
        assert res["status"] == "error" and why in res["message"], (combo, res)
    assert store["cfg"]["macro_hotkeys"] == {}


class _FakeKeyboard:
    def __init__(self):
        self.added, self.removed = {}, []

    def add_hotkey(self, combo, fn):
        handle = object()
        self.added[handle] = (combo, fn)
        return handle

    def remove_hotkey(self, handle):
        self.removed.append(handle)
        self.added.pop(handle, None)


def test_키를_걸고_바꾸면_예전_것을_떼고_쉬는_중_단축키에도_넣는다(monkeypatch):
    import sys
    fake = _FakeKeyboard()
    monkeypatch.setitem(sys.modules, "keyboard", fake)
    calls = []
    monkeypatch.setitem(server._HOTKEY_HANDLERS, "pause", lambda: calls.append("pause"))
    monkeypatch.setattr(server, "_EXTRA_HOTKEYS", {k: {"combo": None, "handle": None, "wrapped": None}
                                                  for k in server.EXTRA_HOTKEY_LABELS})
    monkeypatch.setattr(server, "_IDLE_HOTKEYS", {"app": {}, "macro": {}, "extra": {}})
    monkeypatch.setattr(server, "engine", None)
    server._register_extra_hotkey("pause", "ctrl+alt+p")
    (combo, fn), = fake.added.values()
    assert combo == "ctrl+alt+p" and "ctrl+alt+p" in server._IDLE_HOTKEYS["extra"]
    monkeypatch.setattr(macro_core, "hotkey_injected_recently", lambda c: False)
    fn()
    assert calls == ["pause"]
    monkeypatch.setattr(macro_core, "hotkey_injected_recently", lambda c: True)
    fn()
    assert calls == ["pause"], "매크로가 전송한 키로는 일시정지하지 않는다"
    server._register_extra_hotkey("pause", "ctrl+alt+o")
    assert len(fake.removed) == 1 and [c for c, _f in fake.added.values()] == ["ctrl+alt+o"]
    assert list(server._IDLE_HOTKEYS["extra"]) == ["ctrl+alt+o"]
    server._register_extra_hotkey("pause", "")
    assert not fake.added and server._IDLE_HOTKEYS["extra"] == {}


def test_녹화_중에_누른_조합은_녹화에서_걷어낸다(monkeypatch):
    class _Rec:
        is_recording = True
        recording_paused = False
        _record_event_lock = threading.Lock()
        _record_blocked_keys = set()

        def _record_start_was_cancelled(self):
            return False
    rec = _Rec()
    now = time.time()
    rec.recorded_steps = [
        {"type": "key_tap", "key": "a", "timestamp": now - 5},                # 사람이 친 글자 - 남는다
        {"type": "key_tap", "key": "ctrl", "timestamp": now - 0.2},
        {"type": "key_tap", "key": "left alt", "timestamp": now - 0.1},
    ]
    rec._pending_key_downs = {"left ctrl": [1], "left alt": [2]}     # 키 → 이벤트 자리 목록(#145 녹화 개편)
    macro_core.MacroEngine.drop_recorded_hotkey(rec, "ctrl+alt+p")
    assert [s["key"] for s in rec.recorded_steps] == ["a"]
    assert rec._pending_key_downs == {}

    class _Event:
        name = "p"
        event_type = "down"
        time = now
    # 단축키 처리보다 늦게 들어온 'p'도 남기지 않는다(곧바로 return - 마우스 위치도 읽지 않는다).
    assert macro_core.MacroEngine._on_keyboard_recorded_event_locked(rec, _Event(), False) is None
    assert [s["key"] for s in rec.recorded_steps] == ["a"]


def test_시작_키_하나_더는_F9_설정을_따르지_않는다():
    """F9가 엑셀과 겹쳐 꺼 둔 사람이 대신 쓰라고 만든 키다 - 'F9로 매크로 시작'을 꺼도, 'RUNNIVE 창이 앞일 때만'이어도 먹는다."""
    import inspect
    src = inspect.getsource(server)
    assert 'if not by_extra and settings.get("f9_starts", True) is False:' in src
    assert 'if not by_extra and settings.get("f9_scope") == "ornel_front"' in src
    assert '_HOTKEY_HANDLERS["start"] = lambda: on_f9(by_extra=True)' in src
    assert '_HOTKEY_HANDLERS["pause"] = on_pause_key' in src
