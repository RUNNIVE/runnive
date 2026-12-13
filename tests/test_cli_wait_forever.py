# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""밤마다 점검: 복사한 명령은 끝까지 기다려 결과를 종료 코드로 알린다(4차 점검 D5).

예전엔 ⌨ 단추가 `--wait` 없는 명령을 복사해 늘 0(성공)이었고, `--wait`를 붙여도 기본 5분이 지나면 3으로 끝났다.
"""
import os

import agent_cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _client(states):
    client = agent_cli.AgentClient.__new__(agent_cli.AgentClient)
    seq = iter(states)
    last = {"s": states[0]}

    def get_run(run_id):
        last["s"] = next(seq, last["s"])
        return {"run_id": run_id, "status": last["s"]}
    client.get_run = get_run
    return client


def test_시간을_0으로_두면_끝날_때까지_기다린다(monkeypatch):
    monkeypatch.setattr(agent_cli.time, "sleep", lambda s: None)
    client = _client(["running"] * 50 + ["completed"])
    assert client.wait("r1", 0)["status"] == "completed"


def test_시간을_정하면_그만큼만_기다린다(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(agent_cli.time, "monotonic", lambda: clock["t"])

    def sleep(seconds):
        clock["t"] += 10
    monkeypatch.setattr(agent_cli.time, "sleep", sleep)
    client = _client(["running"])
    assert client.wait("r1", 30)["status"] == "running"


def test_복사_명령은_기다리고_끝까지_간다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert '--agent run "${file}" --wait --timeout 0' in js
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert "사용자가 로그온할 때만 실행" in html
