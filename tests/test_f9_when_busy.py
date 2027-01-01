# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""다른 일이 입력을 쥐고 있을 때 F9는 창을 띄우지 않는다(2026-11-26 디버깅).

실측: F9는 '사람 ▶ 실행 중'만 보고 나머지는 몰랐다 - 녹화 중·🎹 단축키·AI 실행 중·AI가 요청한 녹화 중·좌표 잡는 중에
F9를 누르면 Ornel 창을 **맨 앞으로** 가져와 '어떻게 실행할까요?' 창을 열었다. 녹화 중이면 그 뒤의 클릭이 Ornel 창에
녹화되고, 실행 중이면 매크로가 누를 자리를 Ornel 창이 가렸다(도움말: F7·F8·F9·F10·Pause는 Ornel이 가로챈다).
이제 ▶ 시작 주소와 같은 판단(_input_owner_conflict·_auxiliary_input_conflict)으로 거르고 상태 줄에만 까닭을 적는다.
on_f9는 앱 시작 함수 안에 있어 그 부분만 떼어 서버 이름공간에서 돌린다. 진짜 창·입력은 쓰지 않는다.
"""
import ast
import os
import textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Eng:
    is_running = False
    is_recording = False
    _record_starting = False
    state = "IDLE"
    inputs = []
    skip_run_options_prompt = False

    def valid_stop_point(self):
        return None


class _Run:
    def has_active_run(self):
        return True


class _Authoring:
    def has_active_input_session(self):
        return True


@pytest.fixture
def f9(monkeypatch):
    import backend.server as server
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        src = handle.read()
    fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "on_f9")
    code = textwrap.dedent(ast.get_source_segment(src, fn)).replace("global webview_window", "pass")
    space = dict(server.__dict__)
    exec(code, space)
    calls = []
    monkeypatch.setattr(server, "_show_window_for_hotkey_question", lambda: calls.append("창을 앞으로"))
    monkeypatch.setattr(server, "broadcast_ui_command", lambda cmd, **k: calls.append(cmd))
    monkeypatch.setattr(server, "broadcast_status", lambda m: calls.append(f"상태:{m}"))
    monkeypatch.setattr(server, "_load_app_settings", lambda: {})
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "agent_runtime", None)
    monkeypatch.setattr(server, "agent_authoring", None, raising=False)
    monkeypatch.setattr(server, "hybrid_sessions", None)
    # 떼어 낸 함수는 서버의 전역을 보도록 같은 사전을 쓴다
    on_f9 = space["on_f9"]
    on_f9.__globals__.update(server.__dict__)

    def press(**patch):
        for name, value in patch.items():
            monkeypatch.setattr(server, name, value, raising=False)
        on_f9.__globals__.update(server.__dict__)
        calls.clear()
        on_f9()
        return list(calls)
    return press


@pytest.mark.parametrize("what,patch", [
    ("사용자 녹화 중", {"engine": type("E", (_Eng,), {"is_recording": True, "state": "RECORDING"})()}),
    ("🎹 단축키·AI 실행 중", {"engine": _Eng(), "agent_runtime": _Run()}),
    ("AI가 요청한 녹화 중", {"engine": _Eng(), "agent_authoring": _Authoring()}),
    ("좌표 지정하는 중", {"engine": type("E", (_Eng,), {"state": "WAITING_SINGLE"})()}),
])
def test_다른_일이_입력을_쥐면_창을_띄우지_않는다(f9, what, patch):
    calls = f9(**patch)
    assert "창을 앞으로" not in calls and "open_run_options" not in calls, f"{what}: {calls}"
    assert any(c.startswith("상태:") and "F9" in c for c in calls), f"{what}: 이유를 알리지 않았다 {calls}"


def test_쉬는_중이면_예전처럼_묻는다(f9):
    assert f9(engine=_Eng()) == ["창을 앞으로", "open_run_options"]


def test_F9를_꺼_두었으면_바빠도_조용하다(f9, monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "_load_app_settings", lambda: {"f9_starts": False})
    assert f9(engine=_Eng(), agent_runtime=_Run()) == []
