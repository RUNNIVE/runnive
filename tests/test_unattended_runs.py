# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""무인·장시간 실행의 바닥: 절전 막기, 화면 잠금 기다리기, 실패로 멈추면 알림.

  - 실제 실행이 도는 동안은 PC가 잠들지 않게 하고(화면도 켜 둠), 끝나면 거둔다. 리허설은 걸지 않는다.
  - 화면이 잠겨 있거나 UAC 보안 화면이면 입력하지 않고 풀릴 때까지 기다린다. 알림은 한 번.
  - 실제 실행이 실패로 멈추면 켜 둔 알림 채널로 알린다(끌 수 있다).
  - AI 이어가기 예약이 12시간 안에 있으면 PC가 잠들지 않게 한다.
"""
import datetime as dt

import pytest

import macro_core
import window_utils
from macro_core import MacroEngine


def test_실행_중에는_잠들지_않게_하고_끝나면_거둔다(monkeypatch):
    calls = []
    monkeypatch.setattr(window_utils, "keep_awake", lambda display=False: calls.append(("awake", display)) or True)
    monkeypatch.setattr(window_utils, "allow_sleep", lambda: calls.append(("sleep",)))
    eng = MacroEngine()
    eng._macro_loop = lambda: None
    eng._macro_thread_entry()
    assert calls == [("awake", True), ("sleep",)]
    calls.clear()
    eng.dry_run = True
    eng._macro_thread_entry()
    assert calls == []                                     # 리허설은 걸지 않는다


def test_화면이_잠겨_있으면_입력하지_않고_기다린다(monkeypatch):
    states = iter([False, False, False, True, True, True])
    monkeypatch.setattr(window_utils, "screen_usable", lambda: next(states))
    eng = MacroEngine()
    eng.SCREEN_LOCK_POLL_SECONDS = 0
    eng.is_running = True
    eng.macro_thread = __import__("threading").current_thread()
    said, alerts, sent = [], [], []
    eng.update_status = said.append
    eng.notify_alert_callback = lambda message, shot=None: alerts.append((message, shot))
    eng._dry_run_simulate_action = lambda a: None
    monkeypatch.setattr(eng, "_check_global_duration", lambda: None)
    monkeypatch.setattr(macro_core.keyboard, "press_and_release", lambda combo: sent.append(combo))
    eng._execute_single_action({"type": "key_down", "key": "a", "name": "키"})
    assert sent == ["a"]                                   # 풀린 뒤에 보냈다
    assert any("잠겨" in m for m in said) and any("풀려" in m for m in said)
    assert len(alerts) == 1 and alerts[0][1] is False     # 알림은 한 번, 화면 사진 없이


def test_잠긴_채_정지하면_보내지_않는다(monkeypatch):
    monkeypatch.setattr(window_utils, "screen_usable", lambda: False)
    eng = MacroEngine()
    eng.is_running = True
    eng.update_status = lambda m: None
    sent = []
    monkeypatch.setattr(macro_core.keyboard, "press_and_release", lambda combo: sent.append(combo))

    def stop_soon():
        eng.is_running = False
    monkeypatch.setattr(eng, "_check_global_duration", stop_soon)
    eng.SCREEN_LOCK_POLL_SECONDS = 0
    eng._execute_single_action({"type": "key_down", "key": "a"})
    assert sent == []


@pytest.mark.parametrize("enabled, flag, expect", [(True, True, 1), (True, False, 0), (False, True, 0)])
def test_실패로_멈추면_알린다(monkeypatch, enabled, flag, expect):
    import backend.server as srv
    sent = []
    monkeypatch.setattr(srv, "_load_notify_config", lambda: {
        "telegram": {"enabled": enabled}, "discord": {"enabled": False}, "notify_on_failure": flag})
    monkeypatch.setattr(srv, "_send_notify_alert", lambda message, include_screenshot=None, **_kw: sent.append(message))
    monkeypatch.setattr(srv, "engine", MacroEngine())
    srv.engine.macro_name = "정산"
    srv._alert_run_failure({"started_at": 0, "ended_at": 600},
                           {"why": "창을 찾지 못했습니다", "action_name": "저장 누르기", "outcome": "매크로 정지"})
    assert len(sent) == expect
    if expect:
        assert "정산" in sent[0] and "10분" in sent[0] and "저장 누르기" in sent[0] and "창을 찾지 못했습니다" in sent[0]


def test_가까운_예약이_있으면_잠들지_않게_한다(monkeypatch):
    from backend.prompt_scheduler import PromptScheduler
    calls = []
    monkeypatch.setattr(PromptScheduler, "_set_awake", staticmethod(lambda on: calls.append(on)))

    class _Store:
        def __init__(self, items):
            self.items = items

        def list(self):
            return self.items
    now = dt.datetime(2026, 10, 17, 22, 0)
    soon = PromptScheduler(_Store([{"enabled": True, "time": "00:03", "repeat": "daily"}]), now_callback=lambda: now)
    assert soon._hold_awake(False) is True and calls == [True]
    none = PromptScheduler(_Store([{"enabled": False, "time": "00:03", "repeat": "daily"}]), now_callback=lambda: now)
    assert none._hold_awake(True) is False and calls == [True, False]
