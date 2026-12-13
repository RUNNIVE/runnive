# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""켤 때의 빈 매크로와 📄 새 매크로는 같다: 저장할 것이 없고(닫을 때 묻지 않음), 한 번만 돈다(2026-11-07 실제 화면).

- 켜자마자 X를 눌러도 '저장하지 않은 변경사항이 있습니다'를 물었다 - 켤 때의 빈 매크로를 '저장된 상태'로 두지 않았다.
- 📄 새 매크로는 엔진 기본값(끝없이 반복)이라, 켤 때의 빈 매크로(한 번만 돎)와 달랐다.
"""
import os

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_켤_때_빈_매크로를_저장된_상태로_둔다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    start = src[src.index("async def startup_event():"):]
    body = start[:start.index("engine.resume_point_path")]
    assert "_apply_new_macro_defaults(engine)" in body and "engine.mark_saved()" in body
    assert body.index("_apply_new_macro_defaults(engine)") < body.index("engine.mark_saved()")


def test_새_매크로는_한_번만_돌고_저장할_것이_없다(monkeypatch):
    from macro_core import MacroEngine
    eng = MacroEngine(update_status_callback=lambda m: None)
    eng.global_loop_mode = "infinite"
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    assert server.new_macro()["status"] == "new"
    assert (eng.global_loop_mode, eng.global_loop_count) == ("count", 1)
    assert eng.is_dirty() is False
    assert server.closing_state()["dirty"] is False
