# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 에이전트 실행은 편집 엔진을 보존하고 한 번에 하나만 돌아야 한다."""

import copy
import hashlib
import json
import os
import tempfile
import threading
import time

from backend.agent_runtime import AgentRuntime, AgentRuntimeError


def _macro_data(delay=0.03):
    return {
        "schema_version": 1,
        "actions": {"a1": {"id": "a1", "name": "한 번 클릭", "type": "single", "coords": [[1, 1]]}},
        "action_order": ["a1"],
        "cycles": [{"name": "업무", "actions": [{"action_id": "a1"}]}],
        "conditions": [{"name": "완료", "cond_type": "signal", "signal_name": "작업완료"}],
        "variables": {"횟수": 0},
        "variable_initial": {"횟수": 0},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_cycles": [],
        "global_cycle_order": "1",
        "global_loop_mode": "count",
        "global_loop_count": 1,
        "global_loop_duration": 60,
        "global_loop_duration_unit": "s",
        "_test_delay": delay,
    }


class _MainEngine:
    def __init__(self, data):
        self.data = data
        self.is_running = False
        self.is_recording = False

    def macro_data_dict(self):
        return copy.deepcopy(self.data)

    def macro_fingerprint(self):
        return "fingerprint"

    def is_dirty(self):
        return True


class _FakeRuntimeEngine:
    def __init__(self, update_status_callback=None):
        self.update_status = update_status_callback
        self.is_running = False
        self.macro_thread = None
        self.execution_status_callback = None
        self.agent_checkpoint_callback = None
        self.variables = {}
        self.conditions = []
        self.delay = 0.03
        self.decision_event = threading.Event()
        self.decision = None

    def load_from_file(self, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.loaded_data = data
        self.variables = dict(data.get("variables") or {})
        self.conditions = list(data.get("conditions") or [])
        self.delay = float(data.get("_test_delay", 0.03))
        self.runnable = bool(data.get("global_sequence"))
        return True

    def start_macro(self, dry_run=False):
        if not self.runnable:
            if self.update_status:
                self.update_status("실행할 사이클이 없습니다.")
            return
        self.is_running = True
        if self.update_status:
            self.update_status("실행 중...")

        def work():
            if self.execution_status_callback:
                first_action = next(iter((self.loaded_data.get("actions") or {}).values()), {})
                self.execution_status_callback({
                    "cycle_name": "업무",
                    "curr_action_name": first_action.get("name", "한 번 클릭"),
                })
            checkpoint = next((c for c in self.conditions if c.get("cond_type") == "agent"), None)
            if checkpoint and self.agent_checkpoint_callback:
                self.agent_checkpoint_callback({
                    "checkpoint_id": checkpoint.get("agent_checkpoint_id") or checkpoint["name"],
                    "condition_name": checkpoint["name"],
                    "prompt": checkpoint.get("agent_prompt"),
                    "choices": checkpoint.get("agent_choices") or ["예", "아니오"],
                    "variables": dict(self.variables), "progress": {},
                    "capture_region": checkpoint.get("capture_region"),
                    "capture_regions": checkpoint.get("capture_regions") or [],
                })
                while self.is_running and not self.decision_event.wait(0.01):
                    pass
                self.agent_checkpoint_callback(None)
            time.sleep(self.delay)
            if self.is_running:
                self.variables["횟수"] = self.variables.get("횟수", 0) + 1
                self.is_running = False

        self.macro_thread = threading.Thread(target=work, daemon=True)
        self.macro_thread.start()

    def verify_conditions(self, names):
        conditions = [{"name": name, "passed": name != "실패"} for name in names]
        return {"passed": all(item["passed"] for item in conditions), "conditions": conditions}

    def stop_macro(self):
        self.is_running = False
        self.decision_event.set()
        if self.update_status:
            self.update_status("정지했습니다.")
        if self.macro_thread:
            self.macro_thread.join(timeout=1)

    def receive_signal(self, name, status="ok", message=""):
        return name in {c.get("signal_name") for c in self.conditions}

    def receive_agent_decision(self, checkpoint_id, detected, message="", values=None, **_typed):
        checkpoint = next((c for c in self.conditions if c.get("cond_type") == "agent"), None)
        if not checkpoint:
            return False
        expected = checkpoint.get("agent_checkpoint_id") or checkpoint.get("name")
        if checkpoint_id != expected:
            return False
        self.decision = bool(detected)
        for name, value in (values or {}).items():
            if name in self.variables:
                self.variables[name] = float(value)
        self.decision_event.set()
        return True


class _UserTakeoverRuntimeEngine(_FakeRuntimeEngine):
    def start_macro(self, dry_run=False):
        if not self.runnable:
            return False
        self.is_running = True

        def work():
            self.update_status(
                "마우스를 움직이셔서 자동화를 멈췄습니다. "
                "(설정 → 실행에서 이 동작을 끌 수 있습니다)")
            self.is_running = False

        self.macro_thread = threading.Thread(target=work, daemon=True)
        self.macro_thread.start()
        return True


class _StructuredFailureRuntimeEngine(_FakeRuntimeEngine):
    failure_outcome = "매크로 정지"

    def start_macro(self, dry_run=False):
        if not self.runnable:
            return False
        self.is_running = True

        def work():
            failure = {
                "kind": "target_not_found",
                "why": "저장된 대상을 지금 화면에서 찾지 못했습니다.",
                "outcome": self.failure_outcome,
                "action_name": "다운로드 클릭",
            }
            if self.failure_callback:
                self.failure_callback(failure)
            if self.update_status:
                self.update_status("대상을 화면에서 찾지 못했습니다 (정지).")
            self.is_running = False

        self.macro_thread = threading.Thread(target=work, daemon=True)
        self.macro_thread.start()
        return True


class _ContinuingStructuredFailureRuntimeEngine(_StructuredFailureRuntimeEngine):
    failure_outcome = "계속 진행"


class _TruncatedRehearsalRuntimeEngine(_FakeRuntimeEngine):
    def start_macro(self, dry_run=False):
        if not self.runnable:
            return False
        self.is_running = True

        def work():
            self.dry_run_event_callback({
                "kind": "limit",
                "message": "리허설 최대 300단계에 도달해 자동으로 정지합니다.",
            })
            self.is_running = False

        self.macro_thread = threading.Thread(target=work, daemon=True)
        self.macro_thread.start()
        return True


def _runtime(folder):
    return AgentRuntime(folder, os.path.join(folder, "script_assets"),
                        engine_factory=_FakeRuntimeEngine)


def test_현재편집본의_승인지문과_실행내용은_같은_잠금에서_읽는다():
    """편집본 복사 뒤 지문 계산 전에 사용자가 수정하면 예전 내용을 새 지문으로
    승인한 것처럼 실행할 수 있었다. 잠금 해제 순간 변경되는 경계를 강제로 재현한다."""
    class _MutatingLock:
        def __init__(self, owner):
            self.owner = owner
            self.inner = threading.Lock()
            self.changed = False

        def __enter__(self):
            self.inner.acquire()
            return self

        def __exit__(self, _kind, _value, _traceback):
            self.inner.release()
            if not self.changed:
                self.changed = True
                self.owner.data["_approval_marker"] = "새 지문"

    class _EditingMainEngine(_MainEngine):
        def __init__(self, data):
            super().__init__(data)
            self.lock = _MutatingLock(self)

        def macro_fingerprint(self):
            return self.data["_approval_marker"]

    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data()
        data["_approval_marker"] = "예전 지문"
        runtime = _runtime(folder)
        try:
            runtime.start_run(
                "current", _EditingMainEngine(data), expected_fingerprint="새 지문")
            runtime.stop_active()
            raise AssertionError("예전 실행 내용을 새 지문으로 승인한 것처럼 시작함")
        except AgentRuntimeError as exc:
            assert exc.code == "workflow_changed"


def test_저장파일의_승인지문과_실행내용은_같은_파일바이트에서_나온다():
    """저장 파일은 os.replace로 바뀐다. 본문을 읽은 다음 경로를 다시 열어 해시하면
    교체 전 본문과 교체 후 지문을 한 실행으로 섞을 수 있다."""
    import builtins

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "업무.json")
        old_data = _macro_data()
        old_data["actions"]["a1"]["name"] = "교체 전"
        old_data["_test_delay"] = 0.4
        new_data = _macro_data()
        new_data["actions"]["a1"]["name"] = "교체 후"
        old_raw = json.dumps(old_data, ensure_ascii=False).encode("utf-8")
        new_raw = json.dumps(new_data, ensure_ascii=False).encode("utf-8")
        with open(path, "wb") as file:
            file.write(old_raw)

        real_open = builtins.open
        swapped = False

        class _SwapAfterRead:
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, kind, value, traceback):
                nonlocal swapped
                self.handle.close()
                if not swapped:
                    swapped = True
                    temp_path = path + ".new"
                    with real_open(temp_path, "wb") as file:
                        file.write(new_raw)
                    os.replace(temp_path, path)

            def read(self, *args, **kwargs):
                return self.handle.read(*args, **kwargs)

        def swapping_open(file, mode="r", *args, **kwargs):
            handle = real_open(file, mode, *args, **kwargs)
            if mode == "rb" and os.path.abspath(os.fspath(file)) == os.path.abspath(path):
                return _SwapAfterRead(handle)
            return handle

        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=_FakeRuntimeEngine,
        )
        builtins.open = swapping_open
        try:
            run = runtime.start_run(
                "업무.json", _MainEngine(_macro_data()),
                expected_fingerprint=hashlib.sha256(old_raw).hexdigest(),
            )
        finally:
            builtins.open = real_open

        assert swapped, "파일을 읽은 직후 교체하는 경계를 만들지 못함"
        assert run["workflow_fingerprint"] == hashlib.sha256(old_raw).hexdigest()
        assert runtime._active_engine.loaded_data["actions"]["a1"]["name"] == "교체 전"
        with open(path, "rb") as file:
            assert file.read() == new_raw
        runtime.stop_active()


def test_agent_저장목록은_매크로만_보여준다():
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "업무.json"), "w", encoding="utf-8") as f:
            json.dump(_macro_data(), f, ensure_ascii=False)
        with open(os.path.join(folder, "app_settings.json"), "w", encoding="utf-8") as f:
            json.dump({"feature": True}, f)
        items = _runtime(folder).list_macros(_MainEngine(_macro_data()))
        ids = [item["id"] for item in items]
        assert ids[0] == "current"
        assert "업무.json" in ids
        assert "app_settings.json" not in ids
        saved = next(item for item in items if item["id"] == "업무.json")
        assert saved["signal_names"] == ["작업완료"]
        assert saved["variable_names"] == ["횟수"]


def test_agent_저장중_사라진_파일하나가_정상매크로_전체를_숨기지_않는다():
    """원자적 저장·임시파일 정리와 listdir/getmtime이 겹칠 수 있다. 한 파일의
    FileNotFoundError를 목록 전체 오류로 처리하면 AI는 저장된 워크플로가 없다고 믿는다."""
    import backend.agent_runtime as runtime_module

    with tempfile.TemporaryDirectory() as folder:
        for name in ("정상1.json", "정상2.json"):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as file:
                json.dump(_macro_data(), file, ensure_ascii=False)
        transient = os.path.join(folder, "_saving.tmp")
        with open(transient, "w", encoding="utf-8") as file:
            file.write("")

        original_getmtime = runtime_module.os.path.getmtime

        def disappearing_getmtime(path):
            if os.path.abspath(path) == os.path.abspath(transient):
                raise FileNotFoundError(path)
            return original_getmtime(path)

        runtime_module.os.path.getmtime = disappearing_getmtime
        try:
            ids = {
                item["id"]
                for item in _runtime(folder).list_macros(_MainEngine(_macro_data()))
            }
        finally:
            runtime_module.os.path.getmtime = original_getmtime

        assert {"정상1.json", "정상2.json"}.issubset(ids), ids


def test_agent_손상된_매크로하나가_정상매크로_목록전체를_깨뜨리지_않는다():
    """actions/cycles 키만 맞고 내부 항목이 null인 JSON도 매크로처럼 통과했다.
    요약 중 AttributeError가 나면 손상 파일 하나 때문에 find_workflows 전체가 실패한다."""
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "정상.json"), "w", encoding="utf-8") as file:
            json.dump(_macro_data(), file, ensure_ascii=False)
        with open(os.path.join(folder, "손상.json"), "w", encoding="utf-8") as file:
            json.dump({
                "actions": {}, "cycles": [None], "conditions": [None],
            }, file, ensure_ascii=False)

        items = _runtime(folder).list_macros(_MainEngine(_macro_data()))
        by_id = {item["id"]: item for item in items}

        assert by_id["정상.json"]["runnable"] is True
        assert by_id["손상.json"]["runnable"] is False
        assert "error" in by_id["손상.json"]


def test_agent_사이클안의_인라인단계도_실행가능한_워크플로로_보여준다():
    """set_variable 같은 단계는 actions 사전에 별도 액션을 만들지 않고 사이클에
    직접 들어간다. 목록이 이를 runnable=false로 보고하면 AI가 실행을 시도하지 않는다."""
    data = _macro_data()
    data["actions"] = {}
    data["action_order"] = []
    data["conditions"] = []
    data["cycles"][0]["actions"] = [{
        "type": "variable_edit", "var_edit_name": "횟수",
        "var_edit_operator": "+", "var_edit_value": 1,
    }]

    info = AgentRuntime._compact_macro_info("변수만.ams", data)

    assert info["sequence_step_count"] == 1
    assert info["runnable"] is True


def test_agent_실행순서에서_닿지않는_액션을_실행가능하다고_속이지_않는다():
    """actions 사전에 미사용 액션이 있어도 선택된 사이클이 비었으면 엔진은 아무것도
    하지 않는다. 목록이 runnable=true라고 하면 AI는 그 무동작 실행을 성공으로 믿는다."""
    data = _macro_data()
    data["cycles"][0]["actions"] = []

    info = AgentRuntime._compact_macro_info("빈사이클.ams", data)

    assert info["action_count"] == 1
    assert info["sequence_step_count"] == 1
    assert info["runnable"] is False


def test_agent_없는조건을_가리키는_트리거만으로_실행가능하다고_속이지_않는다():
    """사이클 안의 trigger는 cond_index가 실제 조건을 가리켜야 실행 의미가 있다.
    잘못된 참조 하나만 있는 매크로는 엔진이 경고 후 끝내므로 runnable이면 안 된다."""
    data = _macro_data()
    data["actions"] = {}
    data["action_order"] = []
    data["conditions"] = []
    data["cycles"][0]["actions"] = [{"type": "trigger", "cond_index": 99}]

    info = AgentRuntime._compact_macro_info("깨진조건.ams", data)

    assert info["runnable"] is False


def test_agent_대상변수없는_변수조작만으로_실행가능하다고_속이지_않는다():
    """var_edit_name이 빈 variable_edit는 엔진의 _apply_var_edit가 곧바로 반환한다.
    이런 무동작 단계 하나만 있는 매크로를 runnable=true로 안내하면 안 된다."""
    data = _macro_data()
    data["actions"] = {}
    data["action_order"] = []
    data["cycles"][0]["actions"] = [{
        "type": "variable_edit", "var_edit_name": "",
        "var_edit_operator": "+", "var_edit_value": 1,
    }]

    info = AgentRuntime._compact_macro_info("빈변수조작.ams", data)

    assert info["runnable"] is False


def test_agent_중지요청이_실패하면_자연종료를_중지성공으로_기록하지_않는다():
    """stop_macro가 예외를 냈는데 stop_requested가 남으면, 엔진이 나중에 정상
    종료했을 때 실제로는 중지하지 못했는데도 최종 상태가 stopped가 된다."""
    runtime = AgentRuntime(".", ".", engine_factory=_FakeRuntimeEngine)
    engine = _FakeRuntimeEngine()
    engine.is_running = True
    run_id = "stop-failed"
    runtime._runs[run_id] = {
        "run_id": run_id, "macro": "업무.ams", "mode": "live",
        "status": "running", "created_at": time.time(), "started_at": time.time(),
        "success_conditions": [], "output_schema": {}, "logs": [],
        "last_message": "실행 중...", "failure_message": None, "failure": None,
        "metrics": {}, "stop_requested": False,
    }
    runtime._active_run_id = run_id
    runtime._active_engine = engine

    def fail_stop():
        raise RuntimeError("stop hook failed")

    engine.stop_macro = fail_stop
    try:
        runtime.stop_run(run_id)
        raise AssertionError("실패한 중지 요청이 성공함")
    except AgentRuntimeError as exc:
        assert exc.code == "stop_failed"

    assert runtime._runs[run_id]["stop_requested"] is False
    engine.is_running = False
    runtime._monitor_run(run_id, engine)
    assert runtime.get_run(run_id)["status"] == "completed"


def test_agent_사용자가_중지한_뒤에는_성공조건으로_화면을_다시_읽지_않는다():
    """중지된 실행은 업무 성공 여부를 확인할 대상이 아니다. 그런데 감시기가
    stopped 판정 전에 verify_conditions를 불러 중지 뒤 OCR·캡처가 더 실행됐다."""
    runtime = AgentRuntime(".", ".", engine_factory=_FakeRuntimeEngine)
    engine = _FakeRuntimeEngine()
    verified = []

    def verify(names):
        verified.append(list(names))
        return {"passed": True, "conditions": []}

    engine.verify_conditions = verify
    run_id = "already-stopped"
    runtime._runs[run_id] = {
        "run_id": run_id, "macro": "업무.ams", "mode": "live",
        "status": "running", "created_at": time.time(), "started_at": time.time(),
        "success_conditions": ["완료 화면"], "output_schema": {}, "logs": [],
        "last_message": "실행 중...", "failure_message": None, "failure": None,
        "metrics": {}, "stop_requested": True,
    }
    runtime._active_run_id = run_id
    runtime._active_engine = engine

    runtime._monitor_run(run_id, engine)

    assert runtime.get_run(run_id)["status"] == "stopped"
    assert verified == [], "중지 뒤 성공 조건 화면 검증이 실행됨"


def test_agent_별도엔진으로_실행하고_결과변수를_돌려준다():
    with tempfile.TemporaryDirectory() as folder:
        original = _macro_data()
        main = _MainEngine(original)
        runtime = _runtime(folder)
        run = runtime.start_run("current", main, variables={"횟수": 7})
        done = runtime.wait_for_run(run["run_id"], 2)
        assert done["status"] == "completed", done
        assert done["output_variables"]["횟수"] == 8
        assert done["progress"]["curr_action_name"] == "한 번 클릭"
        assert main.data["variables"]["횟수"] == 0  # 편집 엔진은 바뀌지 않는다


def test_agent_저장된_파일을_돌리면_확인_기록용_동작_지문을_남긴다():
    """✅ 확인 기록(backend/workflow_verifications.py)은 이 지문에 붙는다 - 저장된 파일일 때만, 입력값과 상관없이."""
    from backend.workflow_verifications import behavior_fingerprint
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data()
        with open(os.path.join(folder, "업무.json"), "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)
        runtime = _runtime(folder)
        run = runtime.start_run("업무.json", _MainEngine(_macro_data()), variables={"횟수": 7})
        done = runtime.wait_for_run(run["run_id"], 2)
        assert done["behavior_fingerprint"] == behavior_fingerprint(data)
        current = runtime.start_run("current", _MainEngine(_macro_data()))
        assert runtime.wait_for_run(current["run_id"], 2)["behavior_fingerprint"] is None


def test_agent_동시실행을_막고_F10용_정지가_된다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        main = _MainEngine(_macro_data(delay=0.4))
        run = runtime.start_run("current", main)
        try:
            runtime.start_run("current", main)
            assert False, "동시 실행이 허용됨"
        except AgentRuntimeError as exc:
            assert exc.code == "run_conflict"
        stopped = runtime.stop_active()
        assert stopped["run_id"] == run["run_id"]
        assert stopped["status"] == "stopped"


def test_agent_정의되지_않은_변수는_조용히_만들지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        try:
            _runtime(folder).start_run(
                "current", _MainEngine(_macro_data()), variables={"없는값": 1})
            assert False, "없는 변수가 허용됨"
        except AgentRuntimeError as exc:
            assert exc.code == "unknown_variables"


def test_agent_옛_숫자변수_인자는_NaN과_Infinity를_실행에_넣지_않는다():
    """레거시 variables 인자는 숫자 전용이다. 비유한 값이 들어가면 조건과 반복이
    조용히 틀어지므로 실행 엔진을 만들기 전에 거부해야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        for value in (float("nan"), float("inf"), float("-inf"), True):
            try:
                runtime.start_run(
                    "current", _MainEngine(_macro_data()), variables={"횟수": value})
                assert False, f"비유한 숫자 변수가 실행에 들어감: {value!r}"
            except AgentRuntimeError as exc:
                assert exc.code == "invalid_variables"


def test_agent_새_입력도_NaN과_Infinity를_완료결과로_내보내지_않는다():
    """inputs는 문자열·경로를 받기 위해 Any이지만 숫자 입력의 NaN까지 통과시키면
    실행은 completed가 되고 결과 JSON을 만드는 마지막 단계에서야 실패한다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        for value in (float("nan"), float("inf"), float("-inf")):
            try:
                runtime.start_run(
                    "current", _MainEngine(_macro_data()),
                    inputs={"횟수": value}, output_schema={"결과": "횟수"},
                )
                raise AssertionError(f"비유한 입력이 완료 결과에 들어감: {value!r}")
            except AgentRuntimeError as exc:
                assert exc.code == "invalid_inputs"
        assert runtime.get_active_run() is None


def test_agent_실행중인_스냅샷에만_정의된_신호를_보낸다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        run = runtime.start_run("current", _MainEngine(_macro_data(delay=0.4)))
        received = runtime.send_signal("작업완료", "ok", "판단 완료")
        assert received == {
            "status": "received", "run_id": run["run_id"],
            "name": "작업완료", "signal_status": "ok",
        }
        try:
            runtime.send_signal("없는신호")
            assert False, "스냅샷에 없는 신호가 허용됨"
        except AgentRuntimeError as exc:
            assert exc.code == "unknown_signal"
        runtime.stop_active()


def test_agent_이미_끝난_실행에_신호를_받았다고_거짓응답하지_않는다():
    """실행 스레드가 끝나고 감시 스레드가 상태를 정리하기 전에는 active ID가
    잠깐 남는다. 이때 받은 신호는 소비할 실행이 없으므로 성공으로 답하면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        main = _MainEngine(_macro_data(delay=0.0))
        monitor_reached = threading.Event()
        release_monitor = threading.Event()
        original_monitor = runtime._monitor_run_guarded

        def delayed_monitor(run_id, engine):
            engine.macro_thread.join(timeout=1)
            monitor_reached.set()
            release_monitor.wait(timeout=1)
            original_monitor(run_id, engine)

        runtime._monitor_run_guarded = delayed_monitor
        run = runtime.start_run("current", main)
        assert monitor_reached.wait(timeout=1), "실행 종료와 상태 정리 사이를 재현하지 못함"
        assert runtime._active_engine.is_running is False
        try:
            runtime.send_signal("작업완료")
            assert False, "이미 끝난 실행이 신호를 받았다고 응답함"
        except AgentRuntimeError as exc:
            assert exc.code == "no_active_run"
        finally:
            release_monitor.set()
        assert runtime.wait_for_run(run["run_id"], 1)["status"] == "completed"


def test_agent_이미_자연종료한_실행을_늦은_중지로_바꾸지_않는다():
    """실행 스레드는 끝났지만 감시 정리가 늦은 순간 중지를 누르면, 실제 완료한
    실행을 사용자가 중단한 것으로 기록해서 성공 통계까지 틀어지면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        main = _MainEngine(_macro_data(delay=0.0))
        monitor_reached = threading.Event()
        release_monitor = threading.Event()
        original_monitor = runtime._monitor_run_guarded

        def delayed_monitor(run_id, engine):
            engine.macro_thread.join(timeout=1)
            monitor_reached.set()
            release_monitor.wait(timeout=1)
            original_monitor(run_id, engine)

        runtime._monitor_run_guarded = delayed_monitor
        run = runtime.start_run("current", main)
        assert monitor_reached.wait(timeout=1), "실행 종료와 상태 정리 사이를 재현하지 못함"
        assert runtime._active_engine.is_running is False
        threading.Timer(0.05, release_monitor.set).start()

        stopped = runtime.stop_run(run["run_id"])

        assert stopped["status"] == "completed", stopped


def test_agent_AI판단이_필요하면_명시적으로_멈췄다가_답을_받고_재개한다():
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data(delay=0.02)
        data["conditions"] = [{
            "name": "승인 판단", "cond_type": "agent",
            "agent_checkpoint_id": "approve", "agent_prompt": "이 항목을 승인할까요?",
            "agent_choices": ["승인", "거절"],
        }]
        runtime = _runtime(folder)
        run = runtime.start_run("current", _MainEngine(data))
        waiting = runtime.wait_for_run(run["run_id"], 1)
        assert waiting["status"] == "attention_required"
        assert waiting["checkpoint"]["checkpoint_id"] == "approve"
        accepted = runtime.submit_decision(
            run["run_id"], "approve", True, "기준 충족", {"횟수": 9})
        assert accepted["status"] == "decision_received"
        done = runtime.wait_for_run(run["run_id"], 1)
        assert done["status"] == "completed"
        assert done["output_variables"]["횟수"] == 10


def test_agent_AI판단의_변수오타와_비유한값을_반영했다고_거짓응답하지_않는다():
    """엔진은 없는 변수와 숫자로 바꿀 수 없는 값을 조용히 건너뛴다. 런타임이
    decision_received를 반환하면 에이전트는 값이 반영됐다고 믿으므로 그 전에 막아야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data(delay=0.02)
        data["conditions"] = [{
            "name": "값 판단", "cond_type": "agent",
            "agent_checkpoint_id": "value", "agent_prompt": "값을 정했나요?",
            "agent_choices": ["예", "아니오"],
        }]
        runtime = _runtime(folder)
        run = runtime.start_run("current", _MainEngine(data))
        assert runtime.wait_for_run(run["run_id"], 1)["status"] == "attention_required"

        bad_values = [
            ({"없는값": 9}, "unknown_decision_variables"),
            ({"횟수": float("nan")}, "invalid_decision_values"),
            ({"횟수": True}, "invalid_decision_values"),
        ]
        for values, code in bad_values:
            try:
                runtime.submit_decision(run["run_id"], "value", True, values=values)
                raise AssertionError(f"반영되지 않을 체크포인트 값이 성공 처리됨: {values!r}")
            except AgentRuntimeError as exc:
                assert exc.code == code
            assert runtime.get_run(run["run_id"])["status"] == "attention_required"

        runtime.submit_decision(run["run_id"], "value", True, values={"횟수": 9})
        done = runtime.wait_for_run(run["run_id"], 1)
        assert done["output_variables"]["횟수"] == 10


def test_agent_리허설판단은_적용하지않을_변수값을_받았다고_거짓응답하지_않는다():
    """리허설 질문은 조건의 참·거짓만 가정하고 변수는 바꾸지 않는다. 그런데 빈
    variables를 엔진 전체 변수로 대체하면 값 검사는 통과한 뒤 실제 적용 없이 성공했다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        engine = _FakeRuntimeEngine()
        engine.variables = {"횟수": 0}
        run_id = "rehearsal-values"
        runtime._active_run_id = run_id
        runtime._active_engine = engine
        runtime._runs[run_id] = {
            "run_id": run_id,
            "status": "attention_required",
            "checkpoint": {
                "kind": "rehearsal_condition",
                "checkpoint_id": "rehearsal-1",
                "variables": {},
            },
            "metrics": {},
        }

        try:
            runtime.submit_decision(
                run_id, "rehearsal-1", True, values={"횟수": 9})
            raise AssertionError("적용하지 않은 리허설 변수값을 성공으로 응답함")
        except AgentRuntimeError as exc:
            assert exc.code == "invalid_decision_values"

        assert engine.variables["횟수"] == 0
        assert runtime.get_run(run_id)["status"] == "attention_required"


def test_agent_사용자가_마우스를_잡아_중단한_실행을_완료로_보고하지_않는다():
    """사용자 개입 시 정지는 정상 종료 예외를 던지지 않는다. 상태 문구를 런타임이
    구분하지 않으면 실제 작업은 중간에 끊겼는데 completed로 기록된다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=_UserTakeoverRuntimeEngine,
        )
        run = runtime.start_run("current", _MainEngine(_macro_data()))
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "stopped", done
        assert "마우스를 움직이셔서" in done["last_message"]


def test_agent_엔진이_구조화된_실패로_정지하면_완료로_보고하지_않는다():
    """찾아 클릭·명령·파일 액션은 예외 대신 failure_callback으로 실패를 알리고
    스스로 멈춘다. 상태 문구 몇 개만 검사하면 실제 작업이 중단돼도 completed가 된다."""
    reported = []
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=_StructuredFailureRuntimeEngine,
        )
        runtime.failure_callback = lambda failure, _engine: reported.append(failure)
        run = runtime.start_run("current", _MainEngine(_macro_data()))
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "failed", done
        assert done["failure"]["kind"] == "target_not_found"
        assert "찾지 못했습니다" in done["last_message"]
        assert len(reported) == 1, "기존 실패 패키지 콜백도 그대로 전달되어야 함"


def test_agent_계속진행으로_처리한_액션실패는_전체실패로_바꾸지_않는다():
    """액션별 실패 정책이 계속 진행이면 전체 매크로는 의도대로 다음 단계로 간다.
    구조화된 실패가 있었다는 이유만으로 실행 전체를 실패 처리하면 설정을 뒤집는다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=_ContinuingStructuredFailureRuntimeEngine,
        )
        run = runtime.start_run("current", _MainEngine(_macro_data()))
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "completed", done
        assert done["failure"] is None


def test_agent_이전_체크포인트의_늦은응답이_같은조건의_다음판단을_대신하지_않는다():
    """반복 안의 같은 AI 조건은 정의 ID가 같다. 각 발생을 구분하지 않으면 첫 요청의
    네트워크 재전송이 두 번째 체크포인트에 대한 새 판단처럼 받아들여진다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        engine = _FakeRuntimeEngine()
        engine.conditions = [{
            "name": "같은 판단", "cond_type": "agent",
            "agent_checkpoint_id": "same",
        }]
        run_id = "repeated-checkpoint"
        runtime._active_run_id = run_id
        runtime._active_engine = engine
        runtime._runs[run_id] = {
            "run_id": run_id,
            "status": "running",
            "checkpoint": None,
            "metrics": {},
        }
        payload = {
            "checkpoint_id": "same", "condition_name": "같은 판단",
            "variables": {}, "progress": {},
        }

        runtime._set_checkpoint(run_id, payload)
        first_id = runtime.get_run(run_id)["checkpoint"]["checkpoint_id"]
        runtime.submit_decision(run_id, first_id, True)

        runtime._set_checkpoint(run_id, payload)
        second_id = runtime.get_run(run_id)["checkpoint"]["checkpoint_id"]
        assert second_id != first_id, "서로 다른 판단 발생이 같은 응답 ID를 사용함"
        try:
            runtime.submit_decision(run_id, first_id, False)
            raise AssertionError("첫 체크포인트의 늦은 응답이 두 번째 판단으로 받아들여짐")
        except AgentRuntimeError as exc:
            assert exc.code == "checkpoint_mismatch"

        accepted = runtime.submit_decision(run_id, second_id, False)
        assert accepted["status"] == "decision_received"


def test_agent_같은_체크포인트의_동시응답은_하나만_엔진에_전달한다():
    """판단 응답은 엔진의 checkpoint_id 한 슬롯에 저장된다. 같은 질문에 True와
    False가 겹쳐 들어오면 뒤 응답이 앞 응답을 덮어 결과가 스레드 순서에 따라 바뀐다."""
    first_entered = threading.Event()
    second_entered = threading.Event()
    release_first = threading.Event()

    class _BlockingDecisionEngine(_FakeRuntimeEngine):
        def __init__(self):
            super().__init__()
            self.calls = []
            self._calls_lock = threading.Lock()

        def receive_agent_decision(self, checkpoint_id, detected, message="", values=None, **_typed):
            with self._calls_lock:
                self.calls.append(bool(detected))
                call_number = len(self.calls)
            if call_number == 1:
                first_entered.set()
                release_first.wait(2)
            else:
                second_entered.set()
            return True

    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        engine = _BlockingDecisionEngine()
        run_id = "concurrent-decision"
        runtime._active_run_id = run_id
        runtime._active_engine = engine
        runtime._runs[run_id] = {
            "run_id": run_id,
            "status": "attention_required",
            "checkpoint": {
                "checkpoint_id": "approval", "variables": {},
            },
            "metrics": {},
        }
        results = []
        errors = []

        def answer(detected):
            try:
                results.append(runtime.submit_decision(
                    run_id, "approval", detected))
            except AgentRuntimeError as exc:
                errors.append(exc.code)

        first = threading.Thread(target=answer, args=(True,))
        second = threading.Thread(target=answer, args=(False,))
        first.start()
        assert first_entered.wait(1), "첫 판단이 엔진 전달 지점에 도달하지 못함"
        second.start()
        overlapped = second_entered.wait(0.2)
        release_first.set()
        first.join(timeout=2)
        second.join(timeout=2)

        assert not overlapped, "두 판단이 같은 활성 체크포인트를 동시에 통과함"
        assert len(engine.calls) == 1, engine.calls
        assert len(results) == 1 and errors == ["no_checkpoint"], (results, errors)


def test_agent_AI체크포인트_화면은_한번만_전달하고_실패때만_재시도한다():
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data(delay=0.02)
        data["conditions"] = [{
            "name": "화면 판단", "cond_type": "agent",
            "agent_checkpoint_id": "visual", "agent_prompt": "준비됐나요?",
            "capture_region": [10, 20, 110, 220],
            "capture_regions": [[10, 20, 110, 220]],
        }]
        runtime = _runtime(folder)
        run = runtime.start_run("current", _MainEngine(data))
        waiting = runtime.wait_for_run(run["run_id"], 1)
        assert waiting["status"] == "attention_required"
        first = runtime.claim_checkpoint_view(run["run_id"])
        assert first["region"] == [10, 20, 110, 220]
        assert first["already_delivered"] is False
        second = runtime.claim_checkpoint_view(run["run_id"])
        assert second["already_delivered"] is True
        runtime.release_checkpoint_view(run["run_id"], "visual")
        retry = runtime.claim_checkpoint_view(run["run_id"])
        assert retry["already_delivered"] is False
        runtime.submit_decision(run["run_id"], "visual", True)
        runtime.wait_for_run(run["run_id"], 1)


def test_agent_성공_응답은_짧고_실패_응답에는_로그가_남는다():
    success = {
        "run_id": "ok", "status": "completed", "logs": [{"message": "완료"}],
        "output_variables": {}, "failure": None, "verification": None,
    }
    failure = {
        "run_id": "bad", "status": "failed", "logs": [{"message": "실패 원인"}],
        "output_variables": {}, "failure": {"recoverable": False},
    }
    assert "logs" not in AgentRuntime._public_record(success, detail="compact")
    assert AgentRuntime._public_record(failure, detail="compact")["logs"][0]["message"] == "실패 원인"


def test_agent_상한에서_잘린_리허설을_완료로_보고하지_않는다():
    """반복이 많은 리허설은 300단계에서 안전 정지한다. 끝까지 검증하지 못했는데
    completed로 돌려주면 AI와 활동 통계가 불완전한 검증을 성공으로 믿는다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=_TruncatedRehearsalRuntimeEngine,
        )

        run = runtime.start_run("current", _MainEngine(_macro_data()), mode="rehearsal")
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "stopped", done
        assert "300단계" in done["last_message"]


def test_agent_문자열입력을_매크로_플레이스홀더에_주입한다():
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data()
        data["actions"]["a1"]["name"] = "${거래처} 보고서 내려받기"
        runtime = _runtime(folder)
        run = runtime.start_run(
            "current", _MainEngine(data), inputs={"거래처": "오픈AI"})
        done = runtime.wait_for_run(run["run_id"], 1)
        assert done["status"] == "completed"
        assert done["progress"]["curr_action_name"] == "오픈AI 보고서 내려받기"
        assert done["inputs"] == {"거래처": "오픈AI"}


def test_agent_입력값속_플레이스홀더문구를_다른입력으로_재치환하지_않는다():
    """사용자가 넣은 프롬프트 본문에도 ${이름} 문법이 문자 그대로 들어갈 수 있다.
    원문 치환 뒤 결과 전체를 다시 replace하면 입력값의 내용까지 뜻밖에 바뀐다."""
    data = _macro_data()
    data["actions"]["a1"].update({
        "type": "paste",
        "source": "text",
        "text": "앞=${첫째}, 뒤=${둘째}",
    })

    transformed, variables = AgentRuntime._inject_inputs(
        data, {"첫째": "${둘째}", "둘째": "실제값"})

    assert variables == {}
    assert transformed["actions"]["a1"]["text"] == "앞=${둘째}, 뒤=실제값"


def test_agent_플레이스홀더_안쪽공백은_입력변수이름에_포함하지_않는다():
    """MacroEngine은 플레이스홀더 이름의 앞뒤 공백을 제거한다. AI 실행기만 공백을
    이름 일부로 보면 정상 입력을 missing_inputs로 거부해 앱 실행과 결과가 달라진다."""
    data = _macro_data()
    data["actions"]["a1"]["name"] = "${ 거래처 } 보고서"

    transformed, variable_values = AgentRuntime._inject_inputs(
        data, {"거래처": "오픈AI"})

    assert variable_values == {}
    assert transformed["actions"]["a1"]["name"] == "오픈AI 보고서"

    try:
        AgentRuntime._inject_inputs(
            data, {"거래처": "첫째", " 거래처 ": "둘째"})
        raise AssertionError("공백만 다른 두 입력 중 하나를 조용히 덮어씀")
    except AgentRuntimeError as exc:
        assert exc.code == "ambiguous_inputs"


def _macro_filling_its_own_variable():
    """화면을 읽어 담고(capture) 그 값을 다음 액션이 꺼내 쓰는 매크로.
    SCRIPT_FORMAT.md가 "이 문법의 본래 쓰임"이라고 적어둔 바로 그 모양이다."""
    data = _macro_data()
    data["actions"] = {
        "a1": {"id": "a1", "name": "주문번호 읽기", "type": "capture_value",
               "source": "screen_text", "var_name": "주문번호"},
        "a2": {"id": "a2", "name": "적기", "type": "paste", "source": "text",
               "text": "주문 ${주문번호} 처리 완료"},
    }
    data["action_order"] = ["a1", "a2"]
    data["cycles"][0]["actions"] = [
        {"action_id": "a1", "interval": 0, "interval_mode": "fixed"},
        {"action_id": "a2", "interval": 0, "interval_mode": "fixed"},
    ]
    data["variables"] = {}
    return data


def test_agent_매크로가_스스로_채우는_변수를_입력으로_요구하지_않는다():
    """**실측으로 잡은 문제.** 화면을 읽어 담고 그 값을 다음 액션이 쓰는 것은 이 문법의
    본래 쓰임인데, 그 변수를 "호출자가 넘겨야 할 입력"으로 오해해서 AI가 그런 매크로를
    **하나도 못 돌렸다**("매크로에 필요한 입력값이 없습니다: 주문번호").

    더 나쁜 것은 그 오류가 시키는 대로 값을 넘기면 `${주문번호}`가 넘긴 글자로 굳어져,
    화면에서 읽은 값 대신 그것이 쓰인다는 점이다 - **오류를 따르면 조용히 틀리게 되는
    길**이었다. 아래 시험이 그 뒷면도 함께 못 박는다."""
    data = _macro_filling_its_own_variable()
    transformed, variable_values = AgentRuntime._inject_inputs(data, {})
    assert transformed["actions"]["a2"]["text"] == "주문 ${주문번호} 처리 완료"
    assert variable_values == {}


def test_agent_스스로_채우는_변수에_값을_넘겨도_참조를_굳히지_않는다():
    """시작값으로 쓰는 것은 괜찮지만, 참조 자체를 그 글자로 바꿔 버리면 실행 중에
    화면에서 읽어온 값이 무시된다 - 선언된 내부 변수와 같은 규칙이어야 한다."""
    data = _macro_filling_its_own_variable()
    transformed, variable_values = AgentRuntime._inject_inputs(
        data, {"주문번호": "AI가 지어낸 값"})
    assert transformed["actions"]["a2"]["text"] == "주문 ${주문번호} 처리 완료"
    assert variable_values == {"주문번호": "AI가 지어낸 값"}


def test_agent_목록마다_반복의_항목변수도_입력으로_요구하지_않는다():
    """항목·번호 변수는 엔진이 바퀴마다 채운다. as=를 안 적으면 이름은 "항목"이 기본이라,
    기본값을 안 세면 가장 흔한 모양이 그대로 막힌다."""
    for 필드, 이름 in ((None, "항목"), ("for_each_item_var", "줄")):
        data = _macro_data()
        data["actions"]["a1"] = {"id": "a1", "name": "적기", "type": "paste",
                                 "source": "text", "text": "${%s}" % 이름}
        data["cycles"][0].update({"loop_mode": "for_each", "for_each_var": "목록"})
        if 필드:
            data["cycles"][0][필드] = 이름
        data["variables"] = {"목록": "a" + chr(10) + "b"}
        transformed, _값 = AgentRuntime._inject_inputs(data, {})
        assert transformed["actions"]["a1"]["text"] == "${%s}" % 이름

    # 번호 변수도 마찬가지다.
    data = _macro_data()
    data["actions"]["a1"] = {"id": "a1", "name": "적기", "type": "paste",
                             "source": "text", "text": "${번호}번째"}
    data["cycles"][0].update({"loop_mode": "for_each", "for_each_var": "목록",
                              "for_each_index_var": "번호"})
    data["variables"] = {"목록": "a"}
    AgentRuntime._inject_inputs(data, {})


def test_agent_변수를_채우는_액션은_종류마다_빠짐없이_세어진다():
    """한 종류만 시험하면 목록이 조용히 줄어도 못 잡는다. 실제로 명령 실행의 결과
    변수(output_var·exit_code_var)를 빼도 다른 시험은 전부 통과했다.

    여기 있는 것들은 모두 **액션이 실행 중에 만들어 내는** 값이다 - 호출자가 미리
    넘길 수 있는 것이 아니므로 입력으로 요구하면 그 매크로는 영영 못 돈다."""
    채우는것들 = [
        ("화면 읽어 담기", {"type": "capture_value", "source": "screen_text",
                       "var_name": "읽은값"}, "읽은값"),
        ("글자 손질", {"type": "text_edit", "op": "trim", "source_text": " a ",
                    "var_name": "손질됨"}, "손질됨"),
        ("파일 작업", {"type": "file_op", "op": "exists", "path": "C:/x",
                    "var_name": "있나"}, "있나"),
        ("화면 저장", {"type": "screenshot", "path": "C:/a.png",
                    "var_name": "저장경로"}, "저장경로"),
        ("프로그램 확인·종료", {"type": "process_ctl", "op": "exists",
                       "process_name": "x.exe", "var_name": "돌고있나"}, "돌고있나"),
        ("웹페이지 조작", {"type": "browser", "op": "text", "selector": "#a",
                       "var_name": "웹글자"}, "웹글자"),
        ("명령 결과", {"type": "run_command", "command": "echo hi",
                    "output_var": "명령결과"}, "명령결과"),
        ("명령 종료 코드", {"type": "run_command", "command": "echo hi",
                      "exit_code_var": "종료코드"}, "종료코드"),
    ]
    for 설명, 액션, 변수 in 채우는것들:
        data = _macro_data()
        data["actions"] = {
            "a1": dict(액션, id="a1", name="채우기"),
            "a2": {"id": "a2", "name": "쓰기", "type": "paste", "source": "text",
                   "text": "${%s}" % 변수},
        }
        data["action_order"] = ["a1", "a2"]
        data["cycles"][0]["actions"] = [
            {"action_id": "a1", "interval": 0, "interval_mode": "fixed"},
            {"action_id": "a2", "interval": 0, "interval_mode": "fixed"},
        ]
        data["variables"] = {}
        transformed, _값 = AgentRuntime._inject_inputs(data, {})
        assert transformed["actions"]["a2"]["text"] == "${%s}" % 변수, 설명


def test_agent_변수_조작_액션이_만든_변수도_입력으로_요구하지_않는다():
    """블록 모드의 "변수 설정/증감"은 액션이 아니라 사이클 스텝으로도 들어간다.
    스텝 쪽을 빠뜨리면 블록으로 만든 매크로만 조용히 막힌다."""
    data = _macro_data()
    data["actions"]["a1"] = {"id": "a1", "name": "쓰기", "type": "paste",
                             "source": "text", "text": "${센값}"}
    data["cycles"][0]["actions"] = [
        {"type": "variable_edit", "var_edit_name": "센값", "var_edit_op": "set",
         "var_edit_value": 1},
        {"action_id": "a1", "interval": 0, "interval_mode": "fixed"},
    ]
    data["variables"] = {}
    transformed, _값 = AgentRuntime._inject_inputs(data, {})
    assert transformed["actions"]["a1"]["text"] == "${센값}"


def test_agent_진짜로_없는_입력은_그대로_막는다():
    """느슨하게 고치다가 진짜 빠진 입력까지 통과시키면, 매크로가 `${...}`를 글자 그대로
    타이핑하며 조용히 엉뚱한 일을 한다 - 이 검사가 있는 이유가 그것이다."""
    data = _macro_data()
    data["actions"]["a1"] = {"id": "a1", "name": "적기", "type": "paste",
                             "source": "text", "text": "${아무도_안_채우는것}"}
    data["variables"] = {}
    try:
        AgentRuntime._inject_inputs(data, {})
        raise AssertionError("아무도 안 채우는 변수를 그냥 통과시켰다")
    except AgentRuntimeError as exc:
        assert exc.code == "missing_inputs", exc.code
        assert "아무도_안_채우는것" in exc.message


def test_agent_채우는_변수_목록은_script_format과_같은_곳에서_온다():
    """같은 계산을 두 곳에서 따로 하면 언젠가 어긋난다 - 실제로 어긋나 있었다.
    (macro_core의 시작 지점 변환표에서 배운 것과 같은 교훈이다.)"""
    import script_format
    data = _macro_filling_its_own_variable()
    assert script_format.macro_filled_variable_names(data) == {"주문번호"}
    # 경고 쪽도 같은 목록을 쓰므로, 채우는 변수를 "아무도 안 채운다"고 하지 않는다.
    경고 = script_format.check_state(data)
    assert not any("주문번호" in w and "만들어 두지 않았" in w for w in 경고), 경고


def test_agent_비밀값_플레이스홀더를_일반입력으로_요구하지_않는다():
    """비밀값은 실행 엔진의 resolver가 푼다. AI 실행기가 이를 누락 입력으로
    막으면 자격증명을 쓴 워크플로는 앱에서는 되지만 AI에서는 한 번도 못 돈다."""
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data()
        data["actions"]["a1"]["name"] = "${거래처}-${비밀:API키}"
        runtime = _runtime(folder)
        runtime.secret_resolver = lambda name: "해석된-" + name

        run = runtime.start_run(
            "current", _MainEngine(data), inputs={"거래처": "오픈AI"})
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "completed", done
        assert done["progress"]["curr_action_name"] == "오픈AI-${비밀:API키}"
        assert done["inputs"] == {"거래처": "오픈AI"}


def test_agent_문자열형_워크플로_변수는_숫자로_강제변환하지_않는다():
    """입력 스키마가 string/path/date를 허용하는데 실행 직전에 float로 바꾸면
    정상 문자열 입력도 start_failed가 되어 저장한 워크플로를 한 번도 못 돌린다."""
    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data()
        data["variables"]["지역"] = ""
        data["variable_initial"]["지역"] = ""
        runtime = _runtime(folder)

        run = runtime.start_run(
            "current", _MainEngine(data), inputs={"지역": "서울"})
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "completed", done
        assert done["output_variables"]["지역"] == "서울"


def test_agent_입력으로_초기화한_내부변수_참조는_실행중_현재값을_계속본다():
    """워크플로 입력으로 내부 변수의 시작값을 바꿀 수 있지만, `${변수}` 참조까지
    그 시작값 문자열로 치환하면 뒤 단계가 변수를 갱신해도 액션은 옛 값만 사용한다."""
    data = _macro_data()
    data["actions"]["a1"]["name"] = "현재 횟수 ${횟수}"

    transformed, variable_values = AgentRuntime._inject_inputs(data, {"횟수": 7})

    assert variable_values == {"횟수": 7}
    assert transformed["actions"]["a1"]["name"] == "현재 횟수 ${횟수}", (
        "실행 중 다시 읽어야 할 내부 변수 참조가 시작값 7로 굳어버림")


def test_agent_요청한_출력을_못_만들면_실행만_끝났어도_성공이_아니다():
    """outputs={}와 오류를 함께 주면서 completed라 하면 에이전트는 빈 결과를
    정상 결과로 믿는다. 출력 스키마도 실행 성공 계약의 일부여야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        run = runtime.start_run(
            "current", _MainEngine(_macro_data()),
            output_schema={"파일경로": {"source": "variable", "variable": "없는변수"}},
        )

        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "failed", done
        assert done["outputs"] == {}
        assert done["output_errors"][0]["name"] == "파일경로"
        assert done["failure"]["category"] == "runtime"


def test_agent_종료후_성공조건을_검증해_실행종료와_업무성공을_구분한다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        main = _MainEngine(_macro_data())
        good = runtime.start_run(
            "current", main, success_conditions=["완료화면"],
            output_schema={"처리건수": {"source": "variable", "variable": "횟수"}},
        )
        succeeded = runtime.wait_for_run(good["run_id"], 1)
        assert succeeded["status"] == "succeeded"
        assert succeeded["verification"]["passed"] is True
        assert succeeded["outputs"] == {"처리건수": 1}
        bad = runtime.start_run("current", main, success_conditions=["실패"])
        failed = runtime.wait_for_run(bad["run_id"], 1)
        assert failed["status"] == "verification_failed"
        assert failed["verification"]["passed"] is False


def test_agent_사라짐_성공조건은_종료시_대상이_없어야_통과한다():
    """실행 중 '사라짐'을 기다려 정상 통과했는데 종료 검증이 현재 감지값 False를
    그대로 실패로 쓰면 성공한 워크플로가 verification_failed로 뒤집힌다."""
    class DisappearVerificationEngine(_FakeRuntimeEngine):
        def verify_conditions(self, names):
            return {
                "passed": False,
                "conditions": [
                    {"name": name, "type": "text", "passed": False}
                    for name in names
                ],
            }

    with tempfile.TemporaryDirectory() as folder:
        data = _macro_data()
        data["conditions"] = [{
            "name": "로딩 사라짐",
            "cond_type": "text",
            "texts": ["처리 중"],
            "trigger_mode": "disappear",
        }]
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=DisappearVerificationEngine,
        )

        run = runtime.start_run(
            "current", _MainEngine(data), success_conditions=["로딩 사라짐"])
        done = runtime.wait_for_run(run["run_id"], 1)

        assert done["status"] == "succeeded", done
        assert done["verification"]["passed"] is True
        assert done["verification"]["conditions"][0]["passed"] is True


def test_agent_시작이_지연된뒤_실패해도_실행시간을_0초로_기록하지_않는다():
    """엔진 준비·시작 실패도 실제 실행 사건이다. 몇 초 뒤 실패했는데 duration=0이면
    활동 화면과 비용 비교에서 실패 작업 시간이 조용히 사라진다."""
    class SlowStartFailure(_FakeRuntimeEngine):
        def start_macro(self, dry_run=False):
            time.sleep(0.03)
            raise RuntimeError("시작 실패")

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=SlowStartFailure,
        )
        try:
            runtime.start_run("current", _MainEngine(_macro_data()))
            raise AssertionError("시작 실패가 성공으로 처리됨")
        except AgentRuntimeError as exc:
            assert exc.code == "start_failed"

        record = next(reversed(runtime._runs.values()))
        assert record["status"] == "failed"
        assert record["duration_seconds"] >= 0.02, record


def test_agent_입력엔진이_부분시작후_예외를내면_실패기록만남기고_계속돌지_않는다():
    """start_macro가 입력 스레드를 켠 뒤 예외를 내면 런타임은 실패로 답했지만 엔진을
    정지하지 않았다. 화면에는 끝났다고 나오는데 뒤에서 입력이 계속되면 가장 위험하다."""
    engines = []

    class PartialStartFailure(_FakeRuntimeEngine):
        def __init__(self, update_status_callback=None):
            super().__init__(update_status_callback)
            self.stop_calls = 0
            engines.append(self)

        def start_macro(self, dry_run=False):
            self.is_running = True
            raise RuntimeError("입력 스레드 시작 뒤 실패")

        def stop_macro(self):
            self.stop_calls += 1
            self.is_running = False

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=PartialStartFailure,
        )
        try:
            runtime.start_run("current", _MainEngine(_macro_data()))
            raise AssertionError("부분 시작 실패가 성공 처리됨")
        except AgentRuntimeError as exc:
            assert exc.code == "start_failed"

        assert len(engines) == 1
        assert engines[0].stop_calls == 1, "실패한 입력 엔진에 정지 요청을 보내지 않음"
        assert engines[0].is_running is False, "실패 응답 뒤에도 입력 엔진이 계속 실행 중임"
        assert runtime.has_active_run() is False


def test_agent_실행시간은_시스템시계가_뒤로가도_음수가_되지_않는다():
    """started_at/finished_at은 표시용 벽시계지만 경과시간까지 그 차이로 계산하면
    Windows 시간 동기화 뒤 활동 통계에 음수 실행시간이 저장된다."""
    import backend.agent_runtime as runtime_module

    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        engine = _FakeRuntimeEngine()
        runtime._runs["clock-jump"] = {
            "run_id": "clock-jump", "status": "running",
            "created_at": 1000.0, "started_at": 1000.0,
            "_duration_started_monotonic": time.monotonic() - 0.03,
            "success_conditions": [], "output_schema": {},
            "failure_message": None, "stop_requested": False,
            "last_message": "실행 중...", "logs": [], "metrics": {},
        }
        original_time = runtime_module.time.time
        runtime_module.time.time = lambda: 100.0
        try:
            runtime._monitor_run("clock-jump", engine)
        finally:
            runtime_module.time.time = original_time

        record = runtime._runs["clock-jump"]
        assert record["finished_at"] == 100.0
        assert record["duration_seconds"] >= 0.02, record
        assert "_duration_started_monotonic" not in runtime.get_run("clock-jump")


def test_agent_감시스레드_시작실패가_실행을_고립시키지_않는다():
    import backend.agent_runtime as agent_runtime_module

    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        real_thread = agent_runtime_module.threading.Thread

        class BrokenMonitor:
            def start(self):
                raise RuntimeError("monitor unavailable")

        def thread_factory(*args, **kwargs):
            if str(kwargs.get("name", "")).startswith("ornel-agent-run-"):
                return BrokenMonitor()
            return real_thread(*args, **kwargs)

        agent_runtime_module.threading.Thread = thread_factory
        try:
            try:
                runtime.start_run("current", _MainEngine(_macro_data(delay=0.2)))
                assert False, "감시 스레드 없이 실행이 성공 처리됨"
            except AgentRuntimeError as exc:
                assert exc.code == "monitor_start_failed"
        finally:
            agent_runtime_module.threading.Thread = real_thread

        assert runtime.has_active_run() is False
        record = next(reversed(runtime._runs.values()))
        assert record["status"] == "failed"
        assert "감시" in record["failure_message"]


def test_agent_감시중_예외가_활성실행을_영구점유하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)

        def broken_monitor(*args, **kwargs):
            raise RuntimeError("monitor crashed")

        runtime._monitor_run = broken_monitor
        run = runtime.start_run("current", _MainEngine(_macro_data(delay=0.2)))
        failed = runtime.wait_for_run(run["run_id"], 1)
        assert failed["status"] == "failed"
        assert runtime.has_active_run() is False


class _IssueCountingRuntimeEngine(_ContinuingStructuredFailureRuntimeEngine):
    """엔진이 센 '멈추지 않은 문제'(run_issue_summary)를 돌려준다 - 4차 점검 A2."""

    def run_issue_summary(self):
        return {"errors": 1, "skips": 2, "items": [{"severity": "error", "why": "저장된 대상을 찾지 못함"}]}


def test_agent_끝까지_돌았지만_문제가_있었으면_결과에_싣고_말한다():
    """상태는 그대로 completed지만 AI·명령줄이 '그냥 성공'으로 받아들이지 않게 issues를 붙인다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentRuntime(
            folder, os.path.join(folder, "script_assets"),
            engine_factory=_IssueCountingRuntimeEngine,
        )
        run = runtime.start_run("current", _MainEngine(_macro_data()))
        done = runtime.wait_for_run(run["run_id"], 1)
        assert done["status"] == "completed", done
        assert done["issues"]["errors"] == 1 and done["issues"]["skips"] == 2
        assert "확인할 것" in done["last_message"]
        compact = runtime.get_run(run["run_id"], detail="compact")
        assert compact["issues"]["errors"] == 1
