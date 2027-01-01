# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-31 디버깅 - 이상한 입력과 처음 쓰는 사용자가 만난 거짓 안내(서버·엔진 쪽)."""
import time

import pytest

import backend.server as server
from backend.crash_log import CrashLog
from macro_core import MacroEngine


@pytest.fixture
def srv(monkeypatch):
    engine = MacroEngine()
    engine.update_status = lambda message: None
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    return server


@pytest.mark.parametrize("name", ["", "   "])
def test_이름을_비운_사이클도_저장되고_지워진다(srv, name):
    assert srv.edit_cycle(srv.CycleEditRequest(cycle_index=0, name=name, loop_mode="count", loop_count=4))["status"] == "updated"
    assert "name" not in srv.engine.cycles[0] and srv.engine.cycles[0]["loop_count"] == 4
    srv.engine.cycles.append(srv._blank_cycle())
    srv._delete_cycle_at(0)
    assert len(srv.engine.cycles) == 1


def test_거절한_사이클_속성은_아무것도_바꾸지_않는다(srv):
    before = dict(srv.engine.cycles[0])
    res = srv.edit_cycle(srv.CycleEditRequest(cycle_index=0, name="새 이름", loop_mode="once",
                                              window_binding={"enabled": True, "title_pattern": " "}))
    assert res["status"] == "error" and srv.engine.cycles[0] == before


@pytest.mark.parametrize("combo", ["ctrl+alt", "ctrl+shift+win", "alt+left shift"])
def test_글자가_없는_단축키는_새로_정할_수_없다(srv, combo):
    assert srv._check_extra_stop_hotkey(combo)[1]
    assert srv._check_extra_stop_hotkey("ctrl+alt+q") == ("ctrl+alt+q", None)


def test_예전에_받은_글자_없는_단축키가_다른_설정_저장을_막지_않는다(srv, monkeypatch):
    saved = {**srv._APP_SETTINGS_DEFAULT, "extra_stop_hotkey": "ctrl+alt"}
    monkeypatch.setattr(srv, "_load_app_settings", lambda **k: dict(saved))
    monkeypatch.setattr(srv, "_save_app_settings", saved.update)
    monkeypatch.setattr(srv, "_apply_app_settings_to_engine", lambda cfg: None)
    res = srv.set_app_settings(srv.AppSettingsRequest(extra_stop_hotkey="ctrl+alt", extra_start_hotkey="", extra_pause_hotkey="",
                                                      record_countdown_sec=5))
    assert res["status"] == "ok" and saved["record_countdown_sec"] == 5 and saved["extra_stop_hotkey"] == "ctrl+alt"
    assert srv.set_app_settings(srv.AppSettingsRequest(extra_start_hotkey="ctrl+shift"))["status"] == "error"


@pytest.mark.parametrize("watch, ok", [
    ({"enabled": True, "var_name": " ", "timeout_minutes": 5}, False),
    ({"enabled": True, "var_name": "횟수", "timeout_minutes": 0}, False),
    ({"enabled": True, "var_name": "횟수", "timeout_minutes": -5}, False),
    ({"enabled": True, "var_name": "아직 없는 변수", "timeout_minutes": 0.5}, True),
    ({"enabled": False, "var_name": "", "timeout_minutes": 0}, True),
])
def test_알림이_갈_수_없는_정체_감시는_저장하지_않는다(srv, monkeypatch, watch, ok):
    stored = []
    monkeypatch.setattr(srv, "_load_notify_config", lambda: {**{k: dict(v) if isinstance(v, dict) else v
                                                                for k, v in srv._NOTIFY_CONFIG_DEFAULT.items()}})
    monkeypatch.setattr(srv, "_save_notify_config", stored.append)
    res = srv.set_notify_config(srv.NotifyConfigRequest(stall_watch=watch), None)
    assert (res["status"] == "saved") is ok and bool(stored) is ok


def test_저장한_적_없는_새_매크로에는_바뀐_규칙을_알리지_않는다():
    said = []
    engine = MacroEngine(update_status_callback=said.append)
    engine.behavior_notice_seen = lambda macro, change: False
    engine.conditions = [{"cond_type": "variable", "var_name": "횟수"}]
    assert engine._note_behavior_changes() == [] and said == []
    engine._behavior_hint_given = False
    assert engine._behavior_change_hints("trigger") == []
    engine.macro_name = "예전 매크로"              # 판 기록이 없는 옛 파일은 그대로 알린다
    assert engine._note_behavior_changes()


def test_켜자마자_강제로_닫혀도_처리된_예외를_충돌이라_하지_않는다(tmp_path):
    first = CrashLog(str(tmp_path))
    first.begin_session()
    first.start_heartbeat(interval=60.0, check=0.05)
    time.sleep(0.1)
    with open(first.native_path, "a", encoding="utf-8") as handle:      # 켤 때 WebView2 안에서 처리된 예외
        handle.write("Windows fatal exception: access violation\n")
    time.sleep(0.4)
    first._ended = True                             # end_session 없이 끝남(강제 종료)
    assert CrashLog(str(tmp_path)).begin_session()["native_crash"] is False


def test_만든_적_없는_변수에_더하기만_하면_검사가_알린다():
    def names(steps, **extra):
        return server._variables_only_changed({"actions": {}, "cycles": [{"name": "가", "actions": steps}], "variables": {}, **extra})
    add = {"type": "variable_edit", "var_edit_name": "횟슈", "var_edit_operator": "+", "var_edit_value": 1}
    assert names([add]) == ["횟슈"]
    assert names([{**add, "var_edit_operator": "expr", "var_edit_expression": "현재값 * 2"}]) == ["횟슈"]
    assert names([{**add, "var_edit_operator": "="}, add]) == []        # 매크로가 처음에 값을 넣는다
    assert names([add], variables={"횟슈": 0}) == []
    assert names([add], inputs=[{"name": "횟슈"}]) == []
    data = {"actions": {}, "cycles": [{"name": "가", "actions": [add]}], "variables": {}, "global_loop_mode": "count"}
    assert any("변수 '횟슈'을(를) 만들지 않고" in line for line in server._check_macro_notices(data))
