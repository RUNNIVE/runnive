# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""`Ornel.exe --agent signal 이름`(/api/agent/signals)이 사람이 ▶로 시작한 실행에도 닿는가.

예전엔 AI가 시작한 실행에만 전달돼서, 배치 파일 끝에 신호 명령을 넣어도 직접 돌린 매크로는
영영 기다렸다(/api/signal은 둘 다 됐다). 조건 창이 이제 이 명령을 복사해 주므로 둘이 같아야 한다.
"""
import json


def _fresh_server():
    import backend.server as server
    from macro_core import MacroEngine

    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    server.engine.conditions = [{"cond_type": "signal", "name": "c", "signal_name": "백업완료",
                                 "signal_expect": "ok"}]
    return server


def _body(res):
    return json.loads(res.body) if hasattr(res, "body") else res


def test_직접_실행_중이면_신호가_들어간다(monkeypatch):
    server = _fresh_server()
    monkeypatch.setattr(server, "agent_runtime", None)
    server.engine.is_running = True
    res = _body(server.agent_send_signal(server.AgentSignalRequest(name="백업완료")))
    assert res["status"] == "received", res
    assert "백업완료" in server.engine._signal_inbox


def test_아무것도_안_돌면_알려준다(monkeypatch):
    server = _fresh_server()
    monkeypatch.setattr(server, "agent_runtime", None)
    server.engine.is_running = False
    res = _body(server.agent_send_signal(server.AgentSignalRequest(name="백업완료")))
    assert res["code"] == "no_active_run", res
    assert server.engine._signal_inbox == {}


def test_모르는_신호_이름은_거절한다(monkeypatch):
    server = _fresh_server()
    monkeypatch.setattr(server, "agent_runtime", None)
    server.engine.is_running = True
    res = _body(server.agent_send_signal(server.AgentSignalRequest(name="딴이름")))
    assert res["code"] == "unknown_signal", res


def test_AI_실행이_있으면_그쪽으로_보낸다(monkeypatch):
    server = _fresh_server()
    sent = []

    class FakeRuntime:
        def has_active_run(self):
            return True

        def send_signal(self, name, status, message):
            sent.append(name)
            return {"status": "received", "run_id": "r1", "name": name}

    monkeypatch.setattr(server, "agent_runtime", FakeRuntime())
    server.engine.is_running = True
    res = _body(server.agent_send_signal(server.AgentSignalRequest(name="백업완료")))
    assert res["run_id"] == "r1" and sent == ["백업완료"]
    assert server.engine._signal_inbox == {}, "일반 엔진에도 같이 추가했습니다"
