# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 중·녹화 중·녹화 검토 중에 앱을 닫으면 먼저 묻는다(2026-11-26 디버깅).

실측: '실행 중' 질문은 화면이 없을 때 쓰는 기본 확인창(closing_notice)에만 있었다. 평소에는 화면 안 대화상자가
closing_state를 읽는데 거기엔 저장·예약만 있어, 실행 중에 ✕를 누르면 묻지 않고 바로 닫혔다. 녹화 중·녹화 검토 중
(아직 매크로에 넣지 않은 녹화)은 두 길 모두 묻지 않아 녹화가 말없이 사라졌다.
진짜 창·입력은 쓰지 않는다.
"""
import pytest


class _Engine:
    def __init__(self, **state):
        self.is_running = state.get("running", False)
        self.is_recording = state.get("recording", False)
        self._record_starting = False
        self._pending_record_steps = [{"type": "click"}] * state.get("pending", 0)
        self.state = "IDLE"

    def is_dirty(self):
        return False


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "agent_runtime", None)
    monkeypatch.setattr(server, "hybrid_sessions", None)
    monkeypatch.setattr(server, "agent_authoring", None)
    monkeypatch.setattr(server, "pending_prompt_schedules", lambda now=None: [])
    return server


def test_record_draft_checked_even_if_macro_clean(server, monkeypatch):
    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "editor_active", True)
    monkeypatch.setattr(server, "editor_last_action_type", "record")
    assert "녹화 편집" in server.closing_notice()[1]
    monkeypatch.setattr(server, "editor_last_action_type", "click")
    assert server.closing_notice() is None


def test_쉬는_중이면_묻지_않는다(server, monkeypatch):
    monkeypatch.setattr(server, "engine", _Engine())
    assert server.closing_notice() is None
    state = server.closing_state()
    assert not (state["dirty"] or state["relays"] or state["running"] or state["recording"] or state["pending_record"])


@pytest.mark.parametrize("state,key,title,word", [
    ({"running": True}, "running", "매크로가 실행 중입니다", "실행을 정지하고"),
    ({"recording": True}, "recording", "녹화 중입니다", "버립니다"),
    ({"pending": 4}, "pending_record", "녹화한 동작을 아직 추가하지 않았습니다", "4개"),
])
def test_화면_대화상자와_기본_확인창이_같은_것을_묻는다(server, monkeypatch, state, key, title, word):
    monkeypatch.setattr(server, "engine", _Engine(**state))
    assert server.closing_state()[key], "화면 안 대화상자가 읽는 판단에 없다 - 확인하지 않고 닫힌다"
    notice = server.closing_notice()
    assert notice is not None and notice[0] == title and word in notice[1], notice


def test_AI가_요청한_녹화도_녹화_중으로_본다(server, monkeypatch):
    monkeypatch.setattr(server, "engine", _Engine())

    class _Authoring:
        def has_active_input_session(self):
            return True
    monkeypatch.setattr(server, "agent_authoring", _Authoring())
    assert server.closing_state()["recording"] is True


def test_여럿이면_한_창에_같이_적는다(server, monkeypatch):
    monkeypatch.setattr(server, "engine", _Engine(running=True, pending=2))
    title, message = server.closing_notice()
    assert title == "닫기 전에 확인하세요"
    assert "실행 중" in message and "2개" in message


# Claude Code (2026-12-22): 녹화 편집을 연 채 실행이 막히면 '좌표 편집기'가 아니라 '녹화 편집'이라고 알린다.
def test_blocked_start_names_the_recording_editor(monkeypatch):
    from backend import server
    monkeypatch.setattr(server, "editor_active", True)
    for kind, name in (("record", "녹화 편집"), ("click", "좌표 편집기")):
        monkeypatch.setattr(server, "editor_last_action_type", kind)
        assert name in server._input_owner_conflict()[1] and name in server._auxiliary_input_conflict()[1]
