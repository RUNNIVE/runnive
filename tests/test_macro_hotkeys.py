# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎹 매크로마다 단축키(4차 점검 D4).

예전엔 전역 키가 F7~F10·Pause뿐이라, 상용구 8개를 쓰는 사람은 매번 Ornel을 열어 파일을 고르고 ▶를 눌렀다.
"""
import backend.server as server


class _Req:
    """앱 창에서 온 요청처럼 보이게 - _not_desktop_window가 None을 돌려주는 쪽."""


def _settings(monkeypatch, start=None):
    store = {"cfg": dict(server._APP_SETTINGS_DEFAULT, **(start or {}))}
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(store["cfg"]))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: store.update(cfg=dict(cfg)))
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    registered = []
    monkeypatch.setattr(server, "_register_macro_hotkeys", lambda mapping: registered.append(dict(mapping)))
    return store, registered


def test_정하고_바꾸고_지운다(monkeypatch):
    store, registered = _settings(monkeypatch)
    ok = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="상용구1.ams", combo="Ctrl + Alt + 1"), _Req())
    assert ok["status"] == "ok" and ok["combo"] == "ctrl+alt+1"
    assert store["cfg"]["macro_hotkeys"] == {"ctrl+alt+1": "상용구1.ams"} and registered[-1] == {"ctrl+alt+1": "상용구1.ams"}
    server.set_macro_hotkey(server.MacroHotkeyRequest(macro="상용구1.ams", combo="ctrl+alt+2"), _Req())
    assert store["cfg"]["macro_hotkeys"] == {"ctrl+alt+2": "상용구1.ams"}       # 매크로 하나에 키 하나
    server.set_macro_hotkey(server.MacroHotkeyRequest(macro="상용구1.ams", combo=""), _Req())
    assert store["cfg"]["macro_hotkeys"] == {}


def test_겹치거나_쓸_수_없는_키는_거절한다(monkeypatch):
    store, _registered = _settings(monkeypatch, {"macro_hotkeys": {"ctrl+alt+1": "a.ams"}, "extra_stop_hotkey": "ctrl+alt+q"})
    for combo, why in (("ctrl+alt+1", "이미"), ("ctrl+alt+q", "정지 키"), ("f10", "RUNNIVE 단축키"), ("q", "조합")):
        res = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="b.ams", combo=combo), _Req())
        assert res["status"] == "error" and why in res["message"], (combo, res)
    bad = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="../x.txt", combo="ctrl+alt+3"), _Req())
    assert bad["status"] == "error"


def test_AI는_사용자_키에_매크로를_걸_수_없다(monkeypatch):
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: {"status": "error", "code": "desktop_only"})
    res = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="a.ams", combo="ctrl+alt+1"), _Req())
    assert res["code"] == "desktop_only"
    assert "macro_hotkeys" in server._DESKTOP_ONLY_APP_SETTINGS


def test_누르면_사본_엔진으로_돌리고_바쁘면_알린다(monkeypatch):
    statuses, started = [], []

    class _Runtime:
        active = False

        def has_active_run(self):
            return self.active

        def start_run(self, macro, engine, initiator=None):
            started.append((macro, initiator))
            return {"run_id": "r"}

    class _Engine:
        is_running = False
    runtime = _Runtime()
    monkeypatch.setattr(server, "agent_runtime", runtime)
    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "hybrid_sessions", None)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "_recording_active_or_starting", lambda: False)
    monkeypatch.setattr(server, "_coordinate_capture_active", lambda: False)
    monkeypatch.setattr(server, "_agent_runtime_or_error", lambda: runtime)
    monkeypatch.setattr(server, "broadcast_status", statuses.append)
    server._start_hotkey_macro("상용구1.ams", "ctrl+alt+1")
    assert started == [("상용구1.ams", "hotkey")] and "시작" in statuses[-1]
    runtime.active = True
    server._start_hotkey_macro("상용구1.ams", "ctrl+alt+1")
    assert len(started) == 1 and "시작하지 않았습니다" in statuses[-1]


def test_단축키_실행은_AI_실행으로_보이지_않는다():
    import inspect
    from backend.agent_runtime import AgentRuntime
    assert '"hotkey": "사용자(단축키)"' in inspect.getsource(AgentRuntime._make_engine)


def test_순서나_이름만_다른_같은_키도_겹친다고_본다(monkeypatch):
    """r21(2026-11-27): 글자로만 견줘 'ctrl+alt+q'·'alt+ctrl+q'·'control+alt+q'에 매크로 셋이 함께 걸렸고,
    정지 키(ctrl+shift+s)와 같은 키를 'shift+ctrl+s'로 적으면 매크로 시작 키로 받아 한 번에 정지·시작이 일어났다."""
    store, _registered = _settings(monkeypatch, {"macro_hotkeys": {"ctrl+alt+q": "a.ams"},
                                                 "extra_stop_hotkey": "ctrl+shift+s"})
    for combo, why in (("alt+ctrl+q", "a.ams"), ("control+alt+q", "a.ams"), ("shift+ctrl+s", "정지 키")):
        res = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="b.ams", combo=combo), _Req())
        assert res["status"] == "error" and why in res["message"], (combo, res)
    assert store["cfg"]["macro_hotkeys"] == {"ctrl+alt+q": "a.ams"}
    again = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="a.ams", combo="alt+ctrl+q"), _Req())
    assert again["status"] == "ok", "자기 키를 같은 키로 다시 정하는 것은 겹침이 아니다"


def test_정지_키도_매크로_단축키와_같은_키면_받지_않는다(monkeypatch):
    """예전엔 정지 키를 정할 때 매크로 단축키를 아예 보지 않았다 - 글자까지 똑같아도 받았다."""
    store, _registered = _settings(monkeypatch, {"macro_hotkeys": {"ctrl+alt+q": "a.ams"}})
    monkeypatch.setattr(server, "_register_extra_stop_hotkey", lambda combo: None)
    for combo in ("ctrl+alt+q", "alt+ctrl+q"):
        res = server.set_app_settings(server.AppSettingsRequest(extra_stop_hotkey=combo))
        assert res["status"] == "error" and "a.ams" in res["message"], (combo, res)
    assert not store["cfg"].get("extra_stop_hotkey")
    ok = server.set_app_settings(server.AppSettingsRequest(extra_stop_hotkey="ctrl+alt+w"))
    assert ok.get("status") != "error", ok


def test_정지_키가_들어_있는_조합은_매크로_키로_받지_않는다(monkeypatch):
    """r17~21 재검토: 정지 키는 다른 조합키가 더 눌려 있어도 멈춘다(RawStopKeys). 그래서 'shift+f10'·(정지 키 ctrl+alt+q일 때)
    'ctrl+alt+shift+q'를 받으면 누를 때마다 매크로 대신 정지만 일어났다."""
    store, _registered = _settings(monkeypatch, {"extra_stop_hotkey": "ctrl+alt+q"})
    for combo, why in (("shift+f10", "F10"), ("ctrl+alt+shift+q", "정지 키 하나 더")):
        res = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="b.ams", combo=combo), _Req())
        assert res["status"] == "error" and why in res["message"], (combo, res)
    ok = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="b.ams", combo="ctrl+shift+q"), _Req())
    assert ok["status"] == "ok", ok


def test_매크로_키에_들어_있는_조합을_정지_키로_정하지_않는다(monkeypatch):
    store, _registered = _settings(monkeypatch, {"macro_hotkeys": {"ctrl+alt+shift+q": "a.ams"}})
    monkeypatch.setattr(server, "_register_extra_stop_hotkey", lambda combo: None)
    res = server.set_app_settings(server.AppSettingsRequest(extra_stop_hotkey="ctrl+alt+q"))
    assert res["status"] == "error" and "a.ams" in res["message"], res
