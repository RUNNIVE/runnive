# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""리허설이 건너뛴 단계의 결과 변수로 분기를 정할 때 알린다 (3차 점검 D12).

리허설은 화면 읽기·변수에 값 저장·명령 같은 단계를 실제로 하지 않는다. 그 결과 변수는 옛 값 그대로라, 뒤 조건이 그 값으로
분기를 정하면 리허설이 보여 준 길이 실제 실행과 달라진다 - 예전엔 아무 말이 없었다. 지키는 것:
  - 건너뛴 단계가 채울 변수로 조건을 판단하면 리허설 기록에 한 번 남긴다(지금 값과 함께)
  - 리허설이 건드리지 않은 변수나 실제 실행에서는 말하지 않는다
"""
import macro_core
from macro_core import MacroEngine


def _engine(monkeypatch):
    events = []
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.dry_run_event_callback = events.append
    engine.dry_run = True
    engine.is_running = True
    engine._rehearsal_unfilled = set()
    engine._rehearsal_stale_noted = set()
    engine.variables = {"주문수": 3, "횟수": 0}
    monkeypatch.setattr(macro_core, "DRY_RUN_STEP_DELAY", 0.0)
    return engine, events


def _cond(var):
    return {"cond_type": "variable", "name": f"{var} 확인", "var_name": var, "var_operator": ">=", "var_value": 1}


def _stale(events):
    return [e["message"] for e in events if "리허설에서 건너뛴 액션" in e.get("message", "")]


def test_건너뛴_단계의_결과_변수로_판단하면_한_번_알린다(monkeypatch):
    engine, events = _engine(monkeypatch)
    engine._dry_run_simulate_action({"type": "capture_value", "name": "주문 수 읽기", "source": "clipboard",
                                     "var_name": "주문수"})
    engine._evaluate_single_condition(_cond("주문수"), None, "")
    engine._evaluate_single_condition(_cond("주문수"), None, "")
    messages = _stale(events)
    assert len(messages) == 1 and "'주문수'" in messages[0] and "현재 값(3)" in messages[0], events


def test_건드리지_않은_변수와_실제_실행은_말하지_않는다(monkeypatch):
    engine, events = _engine(monkeypatch)
    engine._dry_run_simulate_action({"type": "capture_value", "name": "읽기", "source": "clipboard", "var_name": "주문수"})
    engine._evaluate_single_condition(_cond("횟수"), None, "")
    assert _stale(events) == []
    engine.dry_run = False
    engine._evaluate_single_condition(_cond("주문수"), None, "")
    assert _stale(events) == []


def test_명령의_출력_변수도_센다(monkeypatch):
    engine, events = _engine(monkeypatch)
    engine.variables["결과"] = "옛 출력"
    engine._dry_run_simulate_action({"type": "command", "name": "명령", "command": "echo hi", "shell": "cmd",
                                     "output_var": "결과"})
    cond = {"cond_type": "variable", "name": "결과 확인", "var_name": "결과", "var_operator": "contains",
            "var_value": "hi"}
    engine._evaluate_single_condition(cond, None, "")
    assert len(_stale(events)) == 1
