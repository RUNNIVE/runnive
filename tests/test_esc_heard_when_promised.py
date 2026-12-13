# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면이 'ESC로 …'라고 약속하는 동안에는 ESC를 실제로 듣는다(2026-11-27 디버깅 r19).

쉬는 중엔 키보드 훅을 떼고(4차 점검 B4) 원시 입력이 F7·F8·F9·Pause·F10만 받는다. ESC는 keyboard.add_hotkey로만
듣기 때문에, 훅을 켜 둘지 정하는 _keyboard_hook_needed가 그 상태를 모르면 ESC가 먹지 않는다.
실측: 녹화 편집기의 '실제 화면에서 확인'(안내문 'ESC: 편집 창으로 돌아가기')이 그랬다.
진짜 키·훅은 쓰지 않는다.
"""
import ast
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Engine:
    is_running = False
    is_recording = False
    _record_starting = False
    state = "IDLE"


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "agent_runtime", None)
    monkeypatch.setattr(server, "hybrid_sessions", None)
    monkeypatch.setattr(server, "agent_authoring", None)
    monkeypatch.setattr(server, "editor_screen_check", False)
    return server


def test_쉬는_중에는_훅을_뗀다(server):
    assert server._keyboard_hook_needed() is False


def test_녹화_편집기_실제_화면_확인_중에는_훅을_켜_둔다(server, monkeypatch):
    monkeypatch.setattr(server, "editor_active", True)
    monkeypatch.setattr(server, "editor_screen_check", True)
    assert server._keyboard_hook_needed() is True, "안내문은 ESC로 돌아가라는데 ESC를 듣지 않는다"


@pytest.mark.parametrize("state", ["WAITING_SINGLE", "WAITING_RIGHT_CLICK", "WAITING_MIDDLE_CLICK", "WAITING_MULTI",
                                   "WAITING_DRAG_START", "WAITING_DRAG_END", "WAITING_SCROLL", "WAITING_KEY"])
def test_ESC로_끝내는_캡처_중에는_훅을_켜_둔다(server, state):
    server.engine.state = state
    assert server._keyboard_hook_needed() is True


def test_ESC가_하는_일마다_훅을_켜_두는_판단이_그_상태를_본다():
    """on_esc_pressed가 갈래로 나누는 상태(맨 위 if/elif의 조건에 나오는 이름)는 _keyboard_hook_needed도 봐야 한다.
    ESC로 무엇을 하는 새 상태를 넣으면서 훅 판단을 잊으면 실패한다."""
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    needed = ast.unparse(funcs["_keyboard_hook_needed"])
    esc = funcs["_on_esc_pressed_locked"]
    seen = set()
    for node in esc.body:
        while isinstance(node, ast.If):
            for name in ast.walk(node.test):
                if isinstance(name, ast.Name):
                    seen.add(name.id)
            node = node.orelse[0] if len(node.orelse) == 1 else None
    seen -= {"state"}           # state는 'IDLE이 아니면 켠다'로 이미 본다
    seen -= {"webview_window"}  # 맨 앞의 창 찾아 두기 - ESC가 하는 일이 아니다
    assert "state" in needed and "!= 'IDLE'" in needed
    missing = sorted(name for name in seen if name not in needed)
    assert not missing, "ESC가 무엇을 하는데 그동안 키보드 훅이 떼일 수 있는 상태: " + ", ".join(missing)
