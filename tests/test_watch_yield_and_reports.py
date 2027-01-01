# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 D그룹 남은 것.

D1 하루 종일 켜 두는 감시 매크로가 다른 실행에 비켜 주기(일시정지했다가 끝나면 이어 가기) /
D5 차례 실행 보고 - 확인할 것까지 한 줄에, 걸린 시간, .csv 보고.
"""
import csv
import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest


class _Engine:
    def __init__(self, yield_to_others=True):
        self.is_running = True
        self.is_paused = False
        self.yield_to_others = yield_to_others
        self.macro_name = "주문 감시"
        self.calls = []

    def pause_macro(self):
        self.calls.append("pause")
        self.is_paused = True
        return True

    def resume_macro(self):
        self.calls.append("resume")
        self.is_paused = False
        return True


@pytest.fixture()
def srv(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "_WATCH_YIELD", {"active": False, "macro": ""})
    monkeypatch.setattr(server, "WATCH_YIELD_GRACE_SECONDS", 0.1)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    return server


def test_비켜_주는_감시는_일시정지했다가_끝나면_이어_간다(srv, monkeypatch):
    eng = _Engine()
    monkeypatch.setattr(srv, "engine", eng)
    monkeypatch.setattr(srv, "agent_runtime", types.SimpleNamespace(has_active_run=lambda: True))
    assert srv._yield_watch() is True and eng.calls == ["pause"]
    assert srv._yield_watch() is True and eng.calls == ["pause"]          # 두 번 불러도 한 번
    srv._resume_yielded_watch()
    assert eng.calls == ["pause", "resume"] and not srv._WATCH_YIELD["active"]


def test_켜지_않은_감시는_예전처럼_거절한다(srv, monkeypatch):
    eng = _Engine(yield_to_others=False)
    monkeypatch.setattr(srv, "engine", eng)
    assert srv._yield_watch() is False and eng.calls == []


def test_비켜_준_뒤_실행이_시작도_못_했으면_다시_이어_간다(srv, monkeypatch):
    eng = _Engine()
    monkeypatch.setattr(srv, "engine", eng)
    monkeypatch.setattr(srv, "agent_runtime", types.SimpleNamespace(has_active_run=lambda: False))
    srv._yield_watch()
    deadline = time.time() + 2
    while time.time() < deadline and eng.calls[-1] != "resume":
        time.sleep(0.05)
    assert eng.calls == ["pause", "resume"]


def test_AI_실행은_비켜_주는_감시를_거절하지_않는다():
    from backend.agent_runtime import AgentRuntime, AgentRuntimeError
    import inspect
    src = inspect.getsource(AgentRuntime.start_run)
    assert "self.yield_gate is not None and self.yield_gate()" in src
    import backend.server as server
    assert "agent_runtime.yield_gate = _yield_watch" in inspect.getsource(server)
    assert "_resume_yielded_watch()" in inspect.getsource(server._on_agent_lifecycle)


def test_비켜_주기는_매크로_파일과_스크립트로_오간다(tmp_path):
    from macro_core import MacroEngine
    import script_format
    eng = MacroEngine()
    eng.yield_to_others = True
    data = eng.macro_data_dict()
    assert data["yield_to_others"] is True
    text = script_format.generate_script(data, assets_dir=str(tmp_path))
    assert "yield_to_others=on" in text
    assert script_format.parse_script(text, assets_dir=str(tmp_path))["yield_to_others"] is True


# ---------------------------------------------------------------- D5
def test_확인할_것이_있으면_무엇인지_한_줄에():
    import agent_cli
    line = agent_cli.run_summary_line("정산", {"status": "completed", "issues": {"errors": 2, "skips": 1}},
                                      agent_cli.RUN_NEEDS_CHECK, 75)
    assert "실패했지만 계속 실행한 액션 2번" in line and "시간이 지나 건너뛴 대기 1번" in line and "1분 15초" in line


def test_차례_실행_보고는_csv로도(tmp_path):
    import agent_cli
    report = tmp_path / "밤점검.csv"
    runs = [{"macro": "정리", "exit_code": 0, "line": "✅ 정리: 끝까지 실행됨(3초)", "seconds": 3.0, "why": ""},
            {"macro": "보고", "exit_code": 1, "line": "❌ 보고: 실패(9초) - 창 없음", "seconds": 9.0, "why": "창 없음"}]
    agent_cli.write_run_report(str(report), "요약", runs)
    agent_cli.write_run_report(str(report), "요약", runs[:1])
    with open(report, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["시각", "매크로", "결과", "걸린 초", "종료 코드", "이유"]
    assert [r[1] for r in rows[1:]] == ["정리", "보고", "정리"] and rows[2][5] == "창 없음"


def test_차례_실행_머리줄에_모두_걸린_시간():
    import agent_cli

    class _Client:
        def start_run(self, macro):
            return {"run_id": macro}

        def wait(self, run_id, timeout):
            return {"status": "completed", "run_id": run_id}
    clock = {"t": 0.0}

    def tick():
        clock["t"] += 30.0
        return clock["t"]
    result = agent_cli.run_all(_Client(), ["가", "나"], sleep=lambda s: None, clock=tick)
    head = result["summary"].splitlines()[0]
    total = sum(r["seconds"] for r in result["runs"])
    assert head == f"RUNNIVE 차례 실행: 2개 중 2개 끝까지 · 모두 {agent_cli._duration_text(total)}" and total >= 60


def test_화면_문구():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert "global-yield-to-others" in html and "다른 실행에 비켜 주기" in html and ".csv" in html
