# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""An edit made during disk I/O is not part of the saved file."""
import json
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests.test_atomic_save import _engine


def test_edit_after_serialization_stays_dirty():
    with TemporaryDirectory(prefix="ornel_save_edit_") as folder:
        engine = _engine(folder)
        path = os.path.join(folder, "macro.json")
        original_name = engine.actions["a0"]["name"]
        real_replace = os.replace

        def edit_before_replace(source, target):
            engine.actions["a0"]["name"] = "edited while saving"
            return real_replace(source, target)

        with patch("os.replace", side_effect=edit_before_replace):
            engine.save_to_file(path)
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
        assert saved["actions"]["a0"]["name"] == original_name
        assert engine.is_dirty(), "Unsaved edit was marked saved after disk I/O"


def test_백그라운드_감시를_시작해도_저장된_매크로가_수정되지_않는다():
    """실행용 ID를 만들었다는 이유로 닫을 때 저장 확인을 묻거나 파일에 섞으면 안 된다."""
    class IdleThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def is_alive(self):
            return False

        def join(self, *args, **kwargs):
            pass

    with TemporaryDirectory(prefix="ornel_run_dirty_") as folder:
        engine = _engine(folder)
        engine.conditions = [{
            "name": "감시", "cond_type": "variable", "var_name": "상태",
            "var_operator": "==", "var_value": 1,
        }]
        engine.variables = {"상태": 0.0}
        engine.variable_initial = {"상태": 0.0}
        engine.global_sequence = [
            {"type": "trigger", "condition_index": 0, "is_background": True,
             "after_trigger": "resume"},
            {"type": "cycle", "cycle_index": 0},
        ]
        engine.mark_saved()

        with patch("macro_core.threading.Thread", IdleThread):
            assert engine.start_macro() is True

        assert engine.global_monitors == []
        assert len(engine._active_global_monitors) == 1
        assert engine._background_watch_names() == ["감시"]
        assert engine.is_dirty() is False


def test_반복설정_검증이_저장값의_숫자타입을_바꾸지_않는다():
    """실행 준비 중 `3`을 `3.0`으로 덮어쓰는 것만으로도 저장 지문은 달라진다."""
    with TemporaryDirectory(prefix="ornel_loop_dirty_") as folder:
        for mode, field, value in (
            ("count", "global_loop_count", 3),
            ("duration", "global_loop_duration", 30),
        ):
            engine = _engine(folder)
            engine.global_loop_mode = mode
            setattr(engine, field, value)
            engine.mark_saved()

            state = engine._new_global_execution_state(cycles_to_run=[])

            assert state["loop_val"] == float(value)
            assert getattr(engine, field) == value
            assert type(getattr(engine, field)) is int
            assert engine.is_dirty() is False


def test_이름없는_제어스텝을_실행해도_원본에_표시용_이름을_쓰지_않는다():
    """실행기가 붙이는 '조건 대기/변수 조작' 이름은 저장 데이터가 아니다."""
    with TemporaryDirectory(prefix="ornel_step_dirty_") as folder:
        engine = _engine(folder)
        engine.variables = {"상태": 0.0}
        engine.variable_initial = {"상태": 0.0}
        engine.conditions = [{
            "name": "항상 참", "cond_type": "variable", "var_name": "상태",
            "var_operator": "==", "var_value": 0,
        }]
        engine.cycles[0]["actions"] = [
            {"type": "trigger", "cond_index": 0, "timeout": 0,
             "after_trigger": "resume", "not_detected_action": "skip"},
            {"type": "variable_edit", "var_edit_name": "상태",
             "var_edit_operator": "=", "var_edit_value": 0.0},
        ]
        engine.is_running = True
        engine.mark_saved()

        engine._execute_cycle_logic_body(0)

        assert all("name" not in step for step in engine.cycles[0]["actions"])
        assert engine.is_dirty() is False


def test_리허설의_가상_변수계산이_실제_저장값으로_남지_않는다():
    """분기 확인용 계산은 필요하지만 리허설 뒤 변수와 저장 지문은 시작 전 그대로여야 한다."""
    with TemporaryDirectory(prefix="ornel_rehearsal_variables_") as folder:
        engine = _engine(folder)
        engine.update_status = lambda _message: None
        engine.variables = {"횟수": 1.0}
        engine.variable_initial = {"횟수": 1.0}
        engine.cycles = [{
            "name": "변수 계산",
            "loop_mode": "once",
            "actions": [{
                "type": "variable_edit", "var_edit_name": "횟수",
                "var_edit_operator": "+", "var_edit_value": 1.0,
            }],
        }]
        engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
        engine.global_loop_mode = "count"
        engine.global_loop_count = 1
        engine.mark_saved()
        before = engine.macro_fingerprint()

        assert engine.start_macro(dry_run=True) is True
        engine.macro_thread.join(timeout=3.0)

        assert engine.macro_thread.is_alive() is False
        assert engine.variables == {"횟수": 1.0}
        assert engine.macro_fingerprint() == before
        assert engine.is_dirty() is False


def test_리허설_도중_저장용_상태에는_가상_변수값이_보이지_않는다():
    """긴 리허설 사이에 자동저장이 돌아도 분기 계산값을 실제 매크로로 저장하면 안 된다."""
    with TemporaryDirectory(prefix="ornel_rehearsal_persistence_") as folder:
        engine = _engine(folder)
        engine.variables = {"횟수": 1.0}
        engine.variable_initial = {"횟수": 1.0}
        engine.mark_saved()
        engine.dry_run = True
        engine._dry_run_variable_originals = dict(engine.variables)
        engine._dry_run_variable_outputs = {}

        engine._apply_var_edit({
            "var_edit_name": "횟수", "var_edit_operator": "+", "var_edit_value": 1.0,
        })

        assert engine.variables["횟수"] == 2.0
        assert engine.macro_data_dict()["variables"] == {"횟수": 1.0}
        assert engine.is_dirty() is False


def test_리허설_도중_사용자가_고친_변수는_종료해도_보존된다():
    """가상 계산 복원이 변수 탭에서 명시적으로 입력한 새 값을 함께 되돌리면 안 된다."""
    import backend.server as server

    previous_engine = server.engine
    try:
        with TemporaryDirectory(prefix="ornel_rehearsal_manual_") as folder:
            engine = _engine(folder)
            engine.variables = {"횟수": 1.0}
            engine.variable_initial = {"횟수": 1.0}
            engine.dry_run = True
            engine._dry_run_variable_originals = dict(engine.variables)
            engine._dry_run_variable_outputs = {}
            engine._run_finalized = False
            engine._apply_var_edit({
                "var_edit_name": "횟수", "var_edit_operator": "+", "var_edit_value": 1.0,
            })
            server.engine = engine
            server.undo_history.clear()

            result = server.add_variable(server.VariableRequest(name="횟수", value=9.0))
            engine._finalize_started_run()

            assert result["status"] == "success"
            # 되돌리기가 기억한 "편집 직전" 변수는 리허설의 가상 계산값(2)이 아니라 진짜 값(1)이다.
            server._settle_undo_for_display()
            entry = server.undo_history.entries("condition")[-1]
            assert entry.before_fields["variables"] == {"횟수": 1.0}, entry.before_fields
            assert engine.variables == {"횟수": 9.0}
    finally:
        server.engine = previous_engine
        server.undo_history.clear()


def test_리허설이_임시로_만든_변수를_사용자가_저장하면_초기값도_생긴다():
    """가상 목록 변수를 이미 등록된 변수로 오인하면 종료 뒤 초기값 열만 빠진다."""
    import backend.server as server

    previous_engine = server.engine
    try:
        with TemporaryDirectory(prefix="ornel_rehearsal_new_manual_") as folder:
            engine = _engine(folder)
            engine.variables = {}
            engine.variable_initial = {}
            engine.dry_run = True
            engine._dry_run_variable_originals = {}
            engine._dry_run_variable_outputs = {}
            engine._run_finalized = False
            engine.variables["항목"] = "가상값"
            engine._remember_dry_run_variable_output("항목")
            server.engine = engine
            server.undo_history.clear()

            result = server.add_variable(server.VariableRequest(name="항목", text="사용자값"))
            engine._finalize_started_run()

            assert result["status"] == "success"
            assert engine.variables == {"항목": "사용자값"}
            assert engine.variable_initial == {"항목": "사용자값"}
    finally:
        server.engine = previous_engine
        server.undo_history.clear()
