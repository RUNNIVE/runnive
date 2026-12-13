# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 로그인 뒤 예약 다시 켜기(2026-11-22, 처음 쓰는 사람 시험 11차 뒤 사용자 요청).

사람이 없을 때 매크로가 스스로 시작하는 유일한 길이라, 안전 장치(backend/server.py `_schedule_resume_*` 위 주석)를 하나씩 시험한다.
"""
import ast
import json
import os
import threading

import pytest

import backend.server as server


class _Req:
    """앱 창에서 온 요청처럼 보이게(_not_desktop_window를 바꿔 끼운다)."""


def _sched_data(loop="infinite", time_mode="daily", check_once=False, front="trigger"):
    trigger = {"type": "trigger", "condition_index": 0, "is_background": False, "target_type": "none",
               "after_trigger": "resume", "timeout": 0}
    if check_once:
        trigger["check_once"] = True
    seq = [trigger, {"type": "cycle", "cycle_index": 0}] if front == "trigger" else [{"type": "cycle", "cycle_index": 0}, trigger]
    return {"conditions": [{"cond_type": "time", "name": "평일 09:00 예약", "time_mode": time_mode, "scheduled_time": "09:00:00",
                            "weekdays": [0, 1, 2, 3, 4]}],
            "cycles": [{"name": "a", "actions": []}], "global_sequence": seq, "global_loop_mode": loop}


def test_모양이_맨_앞_매일_기다리기와_무한_반복일_때만_켠다():
    assert server._schedule_resume_shape_problem(_sched_data()) is None
    assert "기다리기" in server._schedule_resume_shape_problem(_sched_data(front="cycle"))       # 켜자마자 누른다
    assert "기다리기" in server._schedule_resume_shape_problem(_sched_data(check_once=True))     # 기다리지 않고 한 번 확인
    assert "기다리기" in server._schedule_resume_shape_problem(_sched_data(time_mode="once"))
    assert "중지할 때까지" in server._schedule_resume_shape_problem(_sched_data(loop="count"))
    assert server._schedule_resume_shape_problem(None)
    # 백그라운드 감시는 건너뛰고 본다
    data = _sched_data()
    data["global_sequence"].insert(0, {"type": "trigger", "condition_index": 0, "is_background": True})
    assert server._schedule_resume_shape_problem(data) is None


@pytest.fixture
def saves(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_ai_changes_unseen", lambda name, sha=None: [])

    class _Runtime:
        def __init__(self):
            self.active = False
            self.started = []

        def describe_run_target(self, macro, engine):
            with open(os.path.join(str(tmp_path), macro), encoding="utf-8") as handle:
                return {"data": json.load(handle)}

        def has_active_run(self):
            return self.active

        def start_run(self, macro, engine, initiator=None):
            self.started.append((macro, initiator))
            return {"run_id": "r"}

    runtime = _Runtime()
    monkeypatch.setattr(server, "agent_runtime", runtime)
    monkeypatch.setattr(server, "_agent_runtime_or_error", lambda: runtime)
    (tmp_path / "아침.json").write_text(json.dumps(_sched_data(), ensure_ascii=False), encoding="utf-8")
    (tmp_path / "바로.json").write_text(json.dumps(_sched_data(front="cycle"), ensure_ascii=False), encoding="utf-8")
    return runtime


def test_켜면_안_되는_까닭(saves, monkeypatch):
    assert server._schedule_resume_problem("아침.json") is None
    assert "없습니다" in server._schedule_resume_problem("없음.json")
    assert server._schedule_resume_problem("../아침.json")
    assert server._schedule_resume_problem("아침.txt")
    assert "기다리기" in server._schedule_resume_problem("바로.json")
    monkeypatch.setattr(server, "_ai_changes_unseen", lambda name, sha=None: [{"sha": "x"}])
    assert "AI가 바꾼 뒤" in server._schedule_resume_problem("아침.json")


def _settings(monkeypatch, start=None):
    store = {"cfg": dict(server._APP_SETTINGS_DEFAULT, **(start or {}))}
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(store["cfg"]))
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: store.update(cfg=dict(cfg)))
    return store


def test_앱_창에서만_켜고_그_자리에서_모양을_본다(saves, monkeypatch):
    store = _settings(monkeypatch)
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: {"status": "error", "code": "desktop_only"})
    assert server.set_schedule_resume(server.ScheduleResumeRequest(macro="아침.json"), _Req())["code"] == "desktop_only"
    assert server.cancel_schedule_resume(_Req())["code"] == "desktop_only"
    assert store["cfg"]["schedule_resume"] == ""
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    bad = server.set_schedule_resume(server.ScheduleResumeRequest(macro="바로.json"), _Req())
    assert bad["status"] == "error" and "기다리기" in bad["message"] and store["cfg"]["schedule_resume"] == ""
    ok = server.set_schedule_resume(server.ScheduleResumeRequest(macro="아침.json"), _Req())
    assert ok["status"] == "ok" and ok["macro"] == "아침.json" and store["cfg"]["schedule_resume"] == "아침.json"
    # 다른 매크로를 끄라고 해도 정해 둔 것은 그대로, 비우거나 같은 이름이면 끈다
    server.set_schedule_resume(server.ScheduleResumeRequest(macro="다른.json", enabled=False), _Req())
    assert store["cfg"]["schedule_resume"] == "아침.json"
    server.set_schedule_resume(server.ScheduleResumeRequest(macro="", enabled=False), _Req())
    assert store["cfg"]["schedule_resume"] == ""


def test_일반_설정_요청과_백업_복원으로는_켜지지_않는다():
    from backend import data_backup
    assert "schedule_resume" in server._DESKTOP_ONLY_APP_SETTINGS
    assert "schedule_resume" not in server.AppSettingsRequest.model_fields
    assert data_backup.DESKTOP_ONLY_DEFAULTS["schedule_resume"] == ""


@pytest.mark.parametrize("reason,by_agent,hidden,armed,expected", [
    ("startup", None, False, "아침.json", True),
    ("after-update", None, False, "아침.json", True),
    (None, None, False, "아침.json", False),            # 사람이 연 Ornel
    ("startup", "1", False, "아침.json", False),        # AI가 켠 Ornel
    ("startup", None, True, "아침.json", False),        # 사용자에게 숨긴 창
    ("startup", None, False, "", False),                # 켜 두지 않았다
])
def test_Windows가_켠_때만_준비한다(monkeypatch, reason, by_agent, hidden, armed, expected):
    _settings(monkeypatch, {"schedule_resume": armed})
    for name, value in (("ORNEL_LAUNCH_REASON", reason), ("ORNEL_LAUNCHED_BY_AGENT", by_agent)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    monkeypatch.setattr(server, "window_hidden_from_user", hidden)
    began = []

    class _Thread:
        def __init__(self, target=None, args=(), **_kw):
            self.target, self.args = target, args

        def start(self):
            began.append(self.args)
    monkeypatch.setattr(server.threading, "Thread", _Thread)
    server._schedule_resume_after_launch()
    assert bool(began) == expected
    if expected:
        assert began[0] == ("아침.json", server.SCHEDULE_RESUME_DELAY_SECONDS)


@pytest.fixture
def quiet(monkeypatch):
    statuses, toasts = [], []
    monkeypatch.setattr(server, "broadcast_status", statuses.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    monkeypatch.setattr(server, "_show_desktop_notification", lambda title, message: toasts.append((title, message)))
    monkeypatch.setattr(server, "_SCHEDULE_RESUME", {"macro": None, "at": None, "cancel": threading.Event()})
    return statuses, toasts


def _free(monkeypatch):
    class _Engine:
        is_running = False
    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "hybrid_sessions", None)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "_recording_active_or_starting", lambda: False)
    monkeypatch.setattr(server, "_coordinate_capture_active", lambda: False)
    monkeypatch.setattr(server, "_auxiliary_input_conflict", lambda: None)
    server._ACTION_TEST_ACTIVE.clear()


def test_알리고_기다린_뒤_사본_엔진으로_켠다(saves, quiet, monkeypatch):
    statuses, toasts = quiet
    _settings(monkeypatch, {"schedule_resume": "아침.json"})
    _free(monkeypatch)
    seen = {}
    real_wait = server._SCHEDULE_RESUME["cancel"].wait

    def wait(delay):
        seen["pending"] = server._SCHEDULE_RESUME["macro"]       # 기다리는 동안 화면이 [이번엔 켜지 않기]를 보인다
        seen["delay"] = delay
        return real_wait(0)
    monkeypatch.setattr(server._SCHEDULE_RESUME["cancel"], "wait", wait)
    server._schedule_resume_worker("아침.json", 60)
    assert seen == {"pending": "아침.json", "delay": 60}
    assert any("60초 뒤 '아침' 예약을 다시 켜 둡니다" in s for s in statuses)
    assert toasts and "다시 켜 둡니다" in toasts[0][0]
    assert saves.started == [("아침.json", "schedule_resume")]
    assert server._SCHEDULE_RESUME["macro"] is None


def test_이번엔_켜지_않기를_누르면_켜지_않는다(saves, quiet, monkeypatch):
    statuses, _toasts = quiet
    _settings(monkeypatch, {"schedule_resume": "아침.json"})
    _free(monkeypatch)
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    cancel = server._SCHEDULE_RESUME["cancel"]
    real_wait = cancel.wait

    def wait(delay):
        assert server.cancel_schedule_resume(_Req())["cancelled"] is True
        return real_wait(0)
    monkeypatch.setattr(cancel, "wait", wait)
    server._schedule_resume_worker("아침.json", 60)
    assert saves.started == [] and "이번엔 다시 켜지 않았습니다" in statuses[-1]


def test_기다리는_사이_끄면_켜지_않는다(saves, quiet, monkeypatch):
    store = _settings(monkeypatch, {"schedule_resume": "아침.json"})
    _free(monkeypatch)
    cancel = server._SCHEDULE_RESUME["cancel"]
    monkeypatch.setattr(cancel, "wait", lambda delay: (store["cfg"].update(schedule_resume=""), False)[1])
    server._schedule_resume_worker("아침.json", 60)
    assert saves.started == []


def test_못_켜면_까닭을_알리고_켜지_않는다(saves, quiet, monkeypatch):
    statuses, toasts = quiet
    _settings(monkeypatch, {"schedule_resume": "바로.json"})
    _free(monkeypatch)
    server._schedule_resume_worker("바로.json", 60)          # 모양이 안 맞으면 알리지도 기다리지도 않는다
    assert saves.started == [] and "다시 켜지 않았습니다" in statuses[-1] and "다시 켜지 않았습니다" in toasts[-1][0]
    # 켜기 직전의 충돌: 다른 실행·녹화·AI가 바꾼 뒤
    for setup, word in (
            (lambda: setattr(saves, "active", True), "이미 돌고"),
            (lambda: monkeypatch.setattr(server, "_recording_active_or_starting", lambda: True), "녹화"),
            (lambda: monkeypatch.setattr(server, "_ai_changes_unseen", lambda n, sha=None: [{}]), "AI가 바꾼 뒤")):
        _free(monkeypatch)
        saves.active = False
        monkeypatch.setattr(server, "_ai_changes_unseen", lambda n, sha=None: [])
        setup()
        assert server._start_schedule_resume("아침.json") is False
        assert word in statuses[-1], (word, statuses[-1])
    assert saves.started == []
    # 숨은 Ornel(AI가 켬)이면 아무것도 하지 않는다
    _free(monkeypatch)
    monkeypatch.setattr(server, "window_hidden_from_user", True)
    assert server._start_schedule_resume("아침.json") is False and saves.started == []


def test_켠_실행은_사람_실행으로_일지에_남고_F10_안내를_한다(monkeypatch):
    statuses, journal, toasts = [], [], []
    monkeypatch.setattr(server, "broadcast_status", statuses.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    monkeypatch.setattr(server, "_show_desktop_notification", lambda t, m: toasts.append(t))
    monkeypatch.setattr(server, "_journal_engine_copy_run", lambda run, who: journal.append(who) or {"outcome": "done"})
    monkeypatch.setattr(server, "_resume_yielded_watch", lambda: None)
    run = {"initiator": "schedule_resume", "macro": "아침.json", "status": "completed", "mode": "live"}
    server._on_agent_lifecycle("started", run)
    assert "다시 켜 두었습니다" in statuses[-1] and "F10" in statuses[-1] and toasts
    server._on_agent_lifecycle("finished", run)
    assert journal == ["사람(로그인 뒤 예약 다시 켜기)"] and "다시 켜 둔 예약" in statuses[-1]
    import inspect
    from backend.agent_runtime import AgentRuntime
    assert '"schedule_resume": "사용자(로그인 뒤 예약 다시 켜기)"' in inspect.getsource(AgentRuntime._make_engine)


def test_저절로_켜는_길은_한_곳뿐이고_관문을_지난다():
    """약속 자리 목록(CLAUDE.md '제품의 약속을 건드릴 때'): 사람 없이 매크로를 켜는 길이 늘면 여기서 실패한다."""
    with open(os.path.join(os.path.dirname(server.__file__), "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def callers(name):
        return sorted(f.name for f in funcs.values()
                      if any(isinstance(c, ast.Call) and ast.unparse(c.func).endswith(name) for c in ast.walk(f))
                      or any(isinstance(c, ast.keyword) and ast.unparse(c.value) == name for c in ast.walk(f)))
    starts = [f.name for f in funcs.values() for c in ast.walk(f)
              if isinstance(c, ast.Call) and ast.unparse(c.func).endswith("start_run")
              and any(k.arg == "initiator" and isinstance(k.value, ast.Constant) and k.value.value == "schedule_resume"
                      for k in c.keywords)]
    assert starts == ["_start_schedule_resume"]
    assert callers("_start_schedule_resume") == ["_schedule_resume_worker"]
    assert callers("_schedule_resume_worker") == ["_schedule_resume_after_launch"]
    assert callers("_schedule_resume_after_launch") == ["startup_event"]
    start = ast.unparse(funcs["_start_schedule_resume"])
    for gate in ("window_hidden_from_user", "_schedule_resume_problem", "_auxiliary_input_conflict",
                 "has_active_run", "_RUN_START_LOCK"):
        assert gate in start, gate
    launch = ast.unparse(funcs["_schedule_resume_after_launch"])
    assert "ORNEL_LAUNCH_REASON" in launch and "ORNEL_LAUNCHED_BY_AGENT" in launch
    assert set(server._SCHEDULE_RESUME_REASONS) == {"startup", "after-update"}
    problem = ast.unparse(funcs["_schedule_resume_problem"])
    assert "_ai_changes_unseen" in problem and "_schedule_resume_shape_problem" in problem
