# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""리허설의 시각 질문이 '예/아니오'의 뜻을 말한다(2026-11-22 처음 쓰는 사람 시험 12차 b - '예 (맞다고 가정)'이 시각에는
무슨 뜻인지 바로 안 들어왔고, 무한 반복이라 끝나지 않아 당황했다)."""
from macro_core import MacroEngine


def _ask(cond, lap=0, note=""):
    engine = MacroEngine.__new__(MacroEngine)
    said = []
    engine._emit_dry_run = lambda kind, text: said.append((kind, text))
    engine.current_global_run_count = lap
    engine.is_running = False          # 답을 기다리지 않고 바로 나온다
    engine.dry_run = True
    engine._dry_run_ask_condition(cond, note)
    return said[0][1]


def test_시각_질문은_예_아니오의_뜻을_말한다():
    cond = {"cond_type": "time", "name": "매일 18:00 예약", "time_mode": "daily", "scheduled_time": "18:00:00"}
    first = _ask(cond)
    assert "예 = 지정한 시각이 됐다고 가정하고" in first and "■ 정지" not in first
    again = _ask(cond, lap=1)
    assert again.startswith("[전체 반복 2회차]") and "■ 정지를 누르세요" in again


def test_다른_조건과_따로_준_말은_그대로():
    assert "그 시각이 됐다고" not in _ask({"cond_type": "variable", "var_name": "x", "var_operator": "==", "var_value": 1})
    assert _ask({"cond_type": "time", "time_mode": "daily", "scheduled_time": "09:00:00"}, note="따로 준 말").endswith("따로 준 말")
