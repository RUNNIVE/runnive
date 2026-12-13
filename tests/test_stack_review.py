# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""#101~#113을 합치기 전 한 번 더 본 것(2026-11-23 점검).

'창 안에서' 창을 못 찾았을 때 알려 주는 **지금 열린 비슷한 창**(13차)은 다른 창의 제목이다. 실패 기록·실행 로그는
연결된 AI(find_failures·get_run)와 원격 알림으로도 가므로, AI가 만든·시작한 실행이 엉뚱한 제목을 일부러 적어 화면 보기
허락 없이 다른 창(메일 등)의 제목을 알아내는 길이 된다. 앱 화면에서 사람이 시작한 실행만 찾는다.
실제 창·입력은 쓰지 않는다(창 찾기 함수를 바꿔 끼운다).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest

import macro_core
import window_utils
from macro_core import MacroEngine, MacroTriggerException


def _run_bind(monkeypatch, origin):
    asked = []
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda wb: [])
    monkeypatch.setattr(window_utils, "similar_window_titles",
                        lambda *a, **k: asked.append(a) or ["받은편지함 - 비밀 메일"])
    engine = MacroEngine()
    said = []
    engine.update_status = said.append
    engine.run_issues = engine._new_run_issues()
    engine.rehearsal_origin = origin
    engine.is_running = False          # 기다리지 않게(_wait_for_bound_window 건너뜀)
    cycle = {"name": "보고", "window_binding": {"enabled": True, "title_pattern": "없는창 메일"}}
    engine.cycles = [cycle]
    with pytest.raises(MacroTriggerException):
        engine._bind_cycle_window(cycle)
    failure = (engine.run_issues.get("failures") or [None])[-1] if isinstance(engine.run_issues, dict) else None
    return asked, " ".join(said), failure


def test_AI가_시작한_실행은_다른_창_제목을_찾지_않는다(monkeypatch):
    asked, said, _ = _run_bind(monkeypatch, "agent")
    assert asked == [], "AI 실행이 다른 창의 제목을 찾았다"
    assert "비밀 메일" not in said


def test_사람이_시작한_실행은_비슷한_창을_알려_준다(monkeypatch):
    asked, said, _ = _run_bind(monkeypatch, "human")
    assert asked and "받은편지함 - 비밀 메일" in said
