# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""새로 만든 빈 매크로는 액션만 넣으면 바로 돈다(2026-11-08 실제 화면·사용자 실측).

예전엔 빈 새 매크로의 실행 순서가 비어 있어, 홈에서 액션을 넣고 ▶·단계별 실행을 누르면 '실행할 사이클이 없습니다.
전체 실행 관리 탭에서 실행 시퀀스에 사이클을 추가하세요'가 떴다. 이제 '사이클 1'이 처음부터 한 번 들어 있다.
"""
import pytest

import backend.server as server
from backend import simple_mode
from macro_core import MacroEngine


def _fresh():
    e = MacroEngine()
    server._apply_new_macro_defaults(e)
    return e


def test_켤_때의_빈_매크로는_사이클_1이_실행_순서에_한_번():
    e = _fresh()
    assert e.global_sequence == [{
        "type": "cycle", "cycle_index": 0, "interval_mode": "fixed", "interval": 0.0, "interval_unit": "s",
        "loop_mode": "once", "loop_count": 1, "loop_duration": 60.0}]
    assert e.global_loop_mode == "count" and e.global_loop_count == 1


def test_액션을_넣으면_실행_순서_문제가_없다():
    e = _fresh()
    e.actions = {"a": {"id": "a", "type": "key_down", "key": "x", "coords": [(0, 0)]}}
    e.cycles[0]["actions"] = [{"action_id": "a"}]
    seq = e._get_sequence_to_run()
    assert seq and e._sequence_item_problem(seq[0]) is None


def test_간단_모드가_같은_항목을_또_넣지_않는다():
    e = _fresh()
    before = list(e.global_sequence)
    simple_mode.prepare_flow(e)
    assert [i for i in e.global_sequence if i.get("type") == "cycle"] == before


def test_새_매크로_단추도_같다(monkeypatch):
    monkeypatch.setattr(server, "engine", MacroEngine())
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    server.engine.global_sequence = []
    assert server.new_macro()["status"] == "new"
    assert len(server.engine.global_sequence) == 1 and not server.engine.is_dirty()


def test_불러온_매크로나_사이클이_여럿이면_건드리지_않는다():
    e = MacroEngine()
    e.cycles.append(dict(e.cycles[0], name="사이클 2"))
    server._apply_new_macro_defaults(e)
    assert e.global_sequence == []                     # 어느 사이클을 넣을지 Ornel이 고르지 않는다
    e = MacroEngine()
    e.global_sequence = [{"type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 5}]
    server._apply_new_macro_defaults(e)
    assert e.global_sequence[0]["loop_count"] == 5
