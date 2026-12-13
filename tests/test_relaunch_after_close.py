# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창을 닫자마자 다시 켜도 Ornel이 뜬다(2026-11-07 실제 앱으로 재현).

앞의 Ornel이 꺼지는 데 8초쯤 걸린다. 그 사이 다시 켜면 예전에는:
  - 꺼지는 중인 쪽이 '창을 보였다'고 답해 새로 켠 쪽이 조용히 물러났다 → 곧 앞의 것도 꺼져 **아무것도 안 남음**.
  - 아니면 30초 동안 창 보이기만 부탁하다(그 사이 앞의 것은 이미 꺼짐) "이미 켜져 있습니다"라는 사실 아닌 오류.
"""
import pytest

import main_app


@pytest.fixture
def launcher(monkeypatch):
    calls = {"show": 0, "claim": 0, "fatal": [], "clock": [0.0]}
    monkeypatch.setattr(main_app, "_read_runtime_port", lambda: 8000)
    monkeypatch.setattr(main_app, "_close_splash", lambda: None)
    monkeypatch.setattr(main_app, "_fatal", lambda title, message: calls["fatal"].append(title))

    import time as real_time

    monkeypatch.setattr(real_time, "monotonic", lambda: calls["clock"][0])
    monkeypatch.setattr(real_time, "sleep", lambda s: calls["clock"].__setitem__(0, calls["clock"][0] + s))
    return calls


def test_앞의_Ornel이_다_꺼지면_내가_켠다(launcher, monkeypatch):
    def show(port=None, **_k):
        launcher["show"] += 1
        return False                      # 꺼지는 중 - 보이기를 거절한다
    def claim():
        launcher["claim"] += 1
        return launcher["claim"] >= 20     # 8초쯤 뒤 자물쇠가 풀린다
    monkeypatch.setattr(main_app, "_show_running_instance", show)
    monkeypatch.setattr(main_app, "_claim_single_instance", claim)
    assert main_app._wait_for_running_instance() is True
    assert launcher["fatal"] == []


def test_떠_있는_Ornel이_창을_보이면_물러난다(launcher, monkeypatch):
    monkeypatch.setattr(main_app, "_show_running_instance", lambda port=None, **_k: True)
    monkeypatch.setattr(main_app, "_claim_single_instance", lambda: False)
    assert main_app._wait_for_running_instance() is False
    assert launcher["fatal"] == []


def test_끝까지_안_풀리고_답도_없으면_알린다(launcher, monkeypatch):
    monkeypatch.setattr(main_app, "_show_running_instance", lambda port=None, **_k: False)
    monkeypatch.setattr(main_app, "_claim_single_instance", lambda: False)
    with pytest.raises(SystemExit) as stop:
        main_app._wait_for_running_instance()
    assert stop.value.code == 1 and launcher["fatal"] == ["RUNNIVE가 이미 실행 중입니다"]


def test_닫는_중인_Ornel은_창을_보였다고_답하지_않는다(monkeypatch):
    import backend.server as server
    shown = []
    monkeypatch.setattr(server, "webview_window", type("W", (), {"show": lambda self: shown.append(1),
                                                                  "restore": lambda self: None})())
    monkeypatch.setattr(server, "app_closing", True)
    res = server.local_show_app_window()
    assert res["status"] == "error" and res["code"] == "closing" and shown == []


def test_닫기를_시작하면_표시를_켠다():
    src = open(main_app.__file__, encoding="utf-8").read().replace("\r\n", "\n")
    body = src[src.index("    def _close_cleanup():"):src.index("server.hide_tray()", src.index("    def _close_cleanup():"))]
    assert "server.app_closing = True" in body
