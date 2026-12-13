# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""단계별 실행은 플로팅 바를 숨겨 두어도 실행 상태 창을 띄운다(2026-11-08 실제 화면).

'⏭ 다음 단계' 단추는 실행 상태 창에만 있다. 실행 설정에서 '플로팅 바 숨기기'를 켠 사람이 🐾 단계별 실행을 누르면
창이 뜨지 않아 다음 단계로 넘길 방법이 없었다 - 본 창엔 '단계별 실행 중'만 보이고 정지밖에 할 수 없었다.
"""
import time

from tests.test_run_cleanup import _engine_with_actions


def _step_engine(hide):
    engine, _ = _engine_with_actions([{"id": "a", "name": "one", "type": "single", "coords": [[1, 1]]}])
    executed, shown, hidden = [], [], []
    engine._execute_single_action = lambda current: executed.append(current["id"])
    engine.overlay_show_callback = lambda: shown.append(True)
    engine.overlay_hide_callback = lambda: hidden.append(True)
    engine.hide_overlay = hide
    return engine, executed, shown, hidden


def _finish(engine):
    engine.stop_macro()
    if engine.macro_thread is not None:
        engine.macro_thread.join(timeout=3)


def test_숨겨_두어도_단계별_실행은_상태_창을_띄운다():
    engine, executed, shown, hidden = _step_engine(hide=True)
    try:
        assert engine.start_macro(step_mode=True) is True
        time.sleep(0.3)
        assert shown == [True] and executed == []          # 첫 단계 앞에서 기다린다 - 넘길 단추가 보여야 한다
        assert engine.pause_macro() is True
        assert engine.resume_macro() is True
        assert hidden == []                                # 일시중지를 풀어도 다시 숨기지 않는다
    finally:
        _finish(engine)
    assert hidden                                          # 끝나면 닫는다


def test_보통_실행은_숨김_설정을_지킨다():
    engine, executed, shown, _hidden = _step_engine(hide=True)
    try:
        assert engine.start_macro() is True
        engine.macro_thread.join(timeout=3)
        assert executed == ["a"] and shown == []
    finally:
        _finish(engine)
