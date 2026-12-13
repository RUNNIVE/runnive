# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""명령줄로 기다린 실행의 종료 코드 - 작업 스케줄러의 '마지막 실행 결과'가 이것을 보여 준다.

예전엔 매크로가 실패해도 늘 0(성공)이었다. 0 = 끝까지 돌았다, 1 = 실패·정지, 3 = 아직 안 끝남,
4 = 끝났지만 확인 필요(성공 여부를 확인 못 함 등, 4차 점검 A2).
"""
from types import SimpleNamespace

import pytest

import agent_cli


@pytest.mark.parametrize("status, code", [
    ("succeeded", 0), ("completed", 0), ("completed_unverified", 4),
    ("failed", 1), ("stopped", 1), ("verification_failed", 1),
    ("running", 3), ("attention_required", 3),
])
def test_기다린_실행은_결과대로_끝난다(status, code):
    args = SimpleNamespace(command="workflow-run", no_wait=False)
    assert agent_cli.run_exit_code(args, {"status": status}) == code
    args = SimpleNamespace(command="run", wait=True)
    assert agent_cli.run_exit_code(args, {"status": status}) == code


def test_기다리지_않은_명령은_0():
    assert agent_cli.run_exit_code(SimpleNamespace(command="workflow-run", no_wait=True), {"status": "running"}) == 0
    assert agent_cli.run_exit_code(SimpleNamespace(command="status"), {"status": "failed"}) == 0


def test_답을_기다리는_AI_실행은_예약을_막지_않는다(monkeypatch):
    import backend.server as srv
    monkeypatch.setattr(srv, "_input_owner_conflict", lambda: ("macro_running", "실행 중"))
    monkeypatch.setattr(srv, "engine", SimpleNamespace(is_running=False))
    monkeypatch.setattr(srv, "hybrid_sessions", None)
    monkeypatch.setattr(srv, "agent_runtime", SimpleNamespace(get_active_run=lambda: {"status": "attention_required"}))
    assert srv._scheduler_busy() is None
    monkeypatch.setattr(srv, "agent_runtime", SimpleNamespace(get_active_run=lambda: {"status": "running"}))
    assert srv._scheduler_busy() == "실행 중"
    monkeypatch.setattr(srv, "engine", SimpleNamespace(is_running=True))
    monkeypatch.setattr(srv, "agent_runtime", SimpleNamespace(get_active_run=lambda: {"status": "attention_required"}))
    assert srv._scheduler_busy() == "실행 중"                      # 사람 ▶ 실행 중이면 여전히 보내지 않는다
