# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 E그룹 남은 것.

E2 바깥 글이 담긴 도구 결과를 '자료 칸'으로 표시해 나누기 / E4 한도에 걸리면 풀릴 때까지 기다렸다 다시 묻기.
"""
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import agent_cli
from backend import headless_judge as hj


# ---------------------------------------------------------------- E2
def test_바깥_글이_담긴_결과는_자료_칸으로_감싼다():
    src = open(os.path.join(ROOT, "agent_cli.py"), encoding="utf-8").read()
    assert "[{\"type\": \"text\", \"text\": UNTRUSTED_TEXT_OPEN}] + result[\"content\"]" in src
    assert agent_cli.UNTRUSTED_TEXT_OPEN.startswith("⟦자료 칸 시작") and agent_cli.UNTRUSTED_TEXT_CLOSE == "⟦자료 칸 끝⟧"
    assert "observe_screen" in agent_cli.UNTRUSTED_TEXT_TOOLS and "get_failure_context" in agent_cli.UNTRUSTED_TEXT_TOOLS


# ---------------------------------------------------------------- E4
class _Engine:
    def __init__(self):
        self.got = []
        self.done = threading.Event()

    def receive_agent_decision(self, checkpoint_id, **kw):
        self.got.append(kw)
        self.done.set()


def _judge(tmp_path, monkeypatch, answers):
    judge = hj.HeadlessJudge.__new__(hj.HeadlessJudge)
    judge._lock = threading.Lock()
    judge._jobs = {}
    judge._limited_until = {}
    judge.log = None
    calls = []

    def ask(provider, payload, job=None):
        calls.append(time.time())
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            with judge._lock:
                judge._limited_until[provider] = time.time() + 0.2
            raise answer
        return answer
    monkeypatch.setattr(judge, "ask", ask)
    monkeypatch.setattr(hj, "QUOTA_WAIT_SLACK", 0.0)
    return judge, calls


def test_한도에_걸리면_풀릴_때까지_기다렸다_다시_묻는다(tmp_path, monkeypatch):
    judge, calls = _judge(tmp_path, monkeypatch, [hj.QuotaError("claude_cli", "한도"), ("decided", True, "")])
    engine = _Engine()
    judge.publisher(engine, "claude_cli")({"checkpoint_id": "c1", "quota_wait": True})
    assert engine.done.wait(5)
    assert len(calls) == 2 and engine.got[0]["status"] == "decided" and engine.got[0]["value"] is True


def test_기다리기를_안_고르면_예전처럼_바로_실패를_알린다(tmp_path, monkeypatch):
    judge, calls = _judge(tmp_path, monkeypatch, [hj.QuotaError("claude_cli", "한도")])
    engine = _Engine()
    judge.publisher(engine, "claude_cli")({"checkpoint_id": "c1"})
    assert engine.done.wait(5)
    assert len(calls) == 1 and engine.got[0]["status"] != "decided"


def test_판단을_거두면_기다림도_끝난다(tmp_path, monkeypatch):
    judge, calls = _judge(tmp_path, monkeypatch, [hj.QuotaError("claude_cli", "한도")])
    monkeypatch.setattr(judge, "limited_until", lambda provider: time.time() + 60)
    engine = _Engine()
    publish = judge.publisher(engine, "claude_cli")
    publish({"checkpoint_id": "c1", "quota_wait": True})
    time.sleep(0.2)
    publish(None)                              # 엔진이 판단을 거뒀다(시간 끝·정지)
    assert not engine.done.wait(0.5) and len(calls) == 1


def test_조건_설정이_층마다_이어진다(tmp_path):
    import inspect
    import macro_core
    import script_format
    assert 'payload["quota_wait"] = True' in inspect.getsource(macro_core.MacroEngine)
    import backend.server as server
    assert "agent_quota_wait" in inspect.getsource(server)
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.conditions = [{"name": "확인 필요?", "cond_type": "agent", "agent_prompt": "확인이 필요한가?",
                       "agent_choices": ["예", "아니오"], "agent_executors": ["claude_cli", "human"],
                       "agent_quota_wait": True, "agent_checkpoint_id": "확인 필요?"}]
    text = script_format.generate_script(eng.macro_data_dict(), assets_dir=str(tmp_path))
    assert "quota_wait=on" in text
    back = script_format.parse_script(text, assets_dir=str(tmp_path))
    assert back["conditions"][0]["agent_quota_wait"] is True
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert 'id="cond-agent-quota-wait"' in html
