# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI recording is isolated, user-approved, and fingerprint-safe before publication."""

import copy
import json
import os
import tempfile
import threading
import time

import macro_core

from backend.agent_authoring import AgentAuthoringRuntime, AuthoringError
from backend.agent_workflows import WorkflowStoreError


def _data():
    return {
        "actions": {}, "action_order": [],
        "cycles": [{"name": "업무", "actions": []}],
        "conditions": [], "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
    }


class _Store:
    def __init__(self, folder):
        self.saves_dir = folder
        self.data = _data()
        self.fingerprint = "fp-1"

    def get_data(self, workflow_id):
        return {"id": workflow_id, "fingerprint": self.fingerprint,
                "data": copy.deepcopy(self.data)}

    def replace_data(self, workflow_id, data, expected_fingerprint=None):
        assert expected_fingerprint == self.fingerprint
        self.data = copy.deepcopy(data)
        self.fingerprint = "fp-2"
        return {
            "status": "replaced", "id": workflow_id,
            "fingerprint": self.fingerprint, "warnings": [],
        }


class _Engine:
    def __init__(self, update_status_callback=None):
        self.is_recording = False
        self.recorded_steps = []
        self._pending_record_steps = []
        self.actions = {}
        self.action_order = []
        self.cycles = []
        self.current_cycle_idx = 0

    def load_from_file(self, path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        self.data = data
        self.actions = copy.deepcopy(data.get("actions") or {})
        self.action_order = list(data.get("action_order") or [])
        self.cycles = copy.deepcopy(data.get("cycles") or [])
        return True

    def macro_data_dict(self):
        result = copy.deepcopy(self.data)
        result["actions"] = copy.deepcopy(self.actions)
        result["action_order"] = list(self.action_order)
        result["cycles"] = copy.deepcopy(self.cycles)
        return result

    def start_recording(self):
        self.is_recording = True
        self.recorded_steps = [{"type": "click", "x": 10, "y": 20}]
        return True

    def stop_recording(self):
        self.is_recording = False
        self._pending_record_steps = copy.deepcopy(self.recorded_steps)
        return len(self.recorded_steps)

    def get_pending_record_events(self):
        return [{"index": 0, "summary": "왼쪽 클릭 (10, 20)"}]

    def commit_recording(self, drop_indices=None):
        if 0 in set(drop_indices or []):
            return None
        action_id = "recorded-1"
        self.actions[action_id] = {"id": action_id, "name": "녹화 액션", "type": "record"}
        self.action_order.append(action_id)
        self.cycles[self.current_cycle_idx]["actions"].append({"action_id": action_id})
        return action_id

    def discard_recording(self):
        self._pending_record_steps = []


def test_agent_녹화는_사용자승인전에는_시작하지_않고_격리본만_저장한다():
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", "업무", countdown_seconds=0)
        assert session["state"] == "awaiting_approval"
        assert runtime.has_active_input_session() is False
        assert runtime.has_open_session() is True      # 허락 전에도 숨은 실행을 끄면 안 된다
        assert runtime.pending_approval()["session_id"] == session["session_id"]
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)
        assert runtime.has_active_input_session() is True
        preview = runtime.stop_recording(session["session_id"])
        assert preview["state"] == "preview" and preview["event_count"] == 1
        assert runtime.has_active_input_session() is False
        saved = runtime.commit_recording(session["session_id"], action_name="로그인 클릭")
        assert saved["state"] == "committed"
        assert saved["fingerprint"] == "fp-2"
        assert store.data["cycles"][0]["actions"] == [{"action_id": "recorded-1"}]


def test_agent_녹화미리보기_요약실패가_원본녹화를_폐기하지_않는다():
    """입력 훅은 정상 종료되어 원본 이벤트가 남았는데 표시용 요약만 실패한 경우,
    방금 녹화한 입력을 버리지 말고 최소 미리보기로 확정할 수 있어야 한다."""
    class _PreviewFailEngine(_Engine):
        def get_pending_record_events(self):
            raise RuntimeError("미리보기 요약 실패")

    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"),
            engine_factory=_PreviewFailEngine, capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)

        preview = runtime.stop_recording(session["session_id"])

        assert preview["state"] == "preview"
        assert preview["event_count"] == 1
        assert len(preview["events"]) == 1
        assert "미리보기 요약 실패" in preview["error"]
        saved = runtime.commit_recording(session["session_id"], action_name="보존된 녹화")
        assert saved["state"] == "committed"
        assert store.data["cycles"][0]["actions"] == [{"action_id": "recorded-1"}]


def test_agent_녹화확정은_미리보기에_없는_제외번호를_조용히_무시하지_않는다():
    """미리보기 번호가 낡거나 틀렸는데 무시하면 사용자가 제거했다고 생각한 클릭이
    실제 매크로에 남는다. 확정 대신 현재 미리보기를 유지하고 다시 선택하게 해야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)
        runtime.stop_recording(session["session_id"])

        try:
            runtime.commit_recording(session["session_id"], drop_indices=[99])
            raise AssertionError("없는 이벤트 번호를 무시하고 녹화가 저장됨")
        except AuthoringError as exc:
            assert exc.code == "invalid_drop_indices"

        assert runtime.get_recording(session["session_id"])["state"] == "preview"
        assert store.fingerprint == "fp-1"
        assert store.data["cycles"][0]["actions"] == []


def test_agent_녹화확정은_명시적으로_보낸_빈_액션이름을_자동이름으로_바꾸지_않는다():
    """action_name을 생략한 것과 빈 문자열을 보낸 것은 다르다. 빈 값을 자동 이름으로
    저장하면 에이전트는 자신이 지정한 이름이 적용됐다고 믿고 이후 이름 기반 패치를 틀린다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)
        runtime.stop_recording(session["session_id"])

        try:
            runtime.commit_recording(session["session_id"], action_name="")
            raise AssertionError("빈 액션 이름을 자동 이름으로 변경해 저장함")
        except AuthoringError as exc:
            assert exc.code == "invalid_action_name"

        assert runtime.get_recording(session["session_id"])["state"] == "preview"
        assert store.fingerprint == "fp-1"
        assert store.data["actions"] == {}


def test_agent_녹화확정실패뒤_격리엔진복구도_실패해도_원인과_세션을_잃지_않는다():
    """지문 충돌 뒤 롤백 엔진 생성까지 실패하면 두 번째 오류가 원래 충돌을
    덮고, 확정 중 표시가 남아 같은 세션을 영구 점유해서는 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        session_id = session["session_id"]
        runtime._sessions[session_id]["state"] = "preview"
        runtime._sessions[session_id]["preview_steps"] = [{"type": "click"}]
        store.fingerprint = "fp-2"

        def broken_engine(*_args, **_kwargs):
            raise RuntimeError("격리 엔진 복구 실패")

        runtime.engine_factory = broken_engine
        try:
            runtime.commit_recording(session_id)
            raise AssertionError("낡은 녹화 확정이 성공함")
        except WorkflowStoreError as exc:
            assert exc.code == "fingerprint_conflict"

        current = runtime._sessions[session_id]
        assert current["state"] == "failed", current
        assert "_commit_in_progress" not in current
        assert "격리 엔진 복구 실패" in current["error"]
        assert runtime._active_recording_id is None


def test_agent_녹화거부는_전역입력훅을_시작하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        rejected = runtime.approve_recording(session["session_id"], False)
        assert rejected["state"] == "discarded"
        assert runtime.pending_approval() is None


def test_agent_만료된_녹화승인과_미리보기는_실행하거나_게시하지_않는다():
    """TTL은 목록 조회에만 쓰는 표시값이 아니다. 화면을 오래 열어 둔 사용자가
    예전 승인·확정 버튼을 눌러도 낡은 스냅샷이 입력 훅을 켜거나 저장되면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(), session_ttl=30,
        )
        stale_approval = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        approval_id = stale_approval["session_id"]
        runtime._sessions[approval_id]["updated_at"] -= 31
        try:
            runtime.approve_recording(approval_id, True)
            raise AssertionError("만료된 승인 요청이 입력 녹화를 시작함")
        except AuthoringError as exc:
            assert exc.code == "invalid_recording_state"
        assert runtime._sessions[approval_id]["state"] == "expired"
        assert runtime._sessions[approval_id]["engine"].is_recording is False

        preview = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        preview_id = preview["session_id"]
        runtime.approve_recording(preview_id, True)
        deadline = time.time() + 1
        while runtime.get_recording(preview_id)["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)
        runtime.stop_recording(preview_id)
        runtime._sessions[preview_id]["updated_at"] -= 31
        try:
            runtime.commit_recording(preview_id)
            raise AssertionError("만료된 녹화 미리보기가 실제 매크로에 게시됨")
        except AuthoringError as exc:
            assert exc.code == "invalid_recording_state"
        assert runtime._sessions[preview_id]["state"] == "expired"
        assert store.data["actions"] == {}


def test_agent_장시간_진행중인_녹화를_ttl로_폐기하지_않는다():
    """실제 녹화 중에는 updated_at이 입력 이벤트마다 갱신되지 않는다. 따라서 TTL을
    그대로 적용하면 기본 15분을 넘긴 정상 녹화가 다음 조회에서 통째로 폐기된다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(), session_ttl=30,
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        session_id = session["session_id"]
        current = runtime._sessions[session_id]
        current["state"] = "recording"
        current["engine"].is_recording = True
        current["engine"].recorded_steps = [{"type": "click", "x": 10, "y": 20}]
        current["updated_at"] -= 31

        observed = runtime.get_recording(session_id)

        assert observed["state"] == "recording"
        assert observed["event_count"] == 1
        assert current["engine"].is_recording is True
        runtime.discard_recording(session_id)


def test_agent_만료직전_시작한_녹화확정은_도중에_만료처리하지_않는다():
    """확정 시작 때 최신이었다면 저장 작업 중 TTL이 지났다고 다른 상태 조회가
    세션을 expired로 바꿔, 이미 시작한 정상 확정을 취소해서는 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"), engine_factory=_Engine,
            capture_module=object(), session_ttl=30,
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        session_id = session["session_id"]
        current = runtime._sessions[session_id]
        current["state"] = "preview"
        current["_commit_in_progress"] = True
        current["updated_at"] -= 31

        observed = runtime.get_recording(session_id)

        assert observed["state"] == "preview"
        assert runtime._sessions[session_id]["state"] == "preview"


def test_agent_녹화시작_스레드를_못_만들어도_세션을_영구점유하지_않는다():
    """승인 뒤 thread.start가 실패하면 countdown 세션이 활성 상태로 남아 이후
    녹화를 15분 동안 막았다. 실패 상태로 닫고 바로 다시 요청할 수 있어야 한다."""
    import backend.agent_authoring as authoring_module

    class _BrokenThread:
        def start(self):
            raise RuntimeError("thread unavailable")

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        real_thread = authoring_module.threading.Thread
        authoring_module.threading.Thread = lambda *args, **kwargs: _BrokenThread()
        try:
            try:
                runtime.approve_recording(session["session_id"], True)
                raise AssertionError("스레드 없이 녹화 승인이 성공함")
            except AuthoringError as exc:
                assert exc.code == "recording_thread_start_failed"
        finally:
            authoring_module.threading.Thread = real_thread

        failed = runtime.get_recording(session["session_id"])
        assert failed["state"] == "failed"
        assert runtime._active_recording_id is None
        again = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        assert again["state"] == "awaiting_approval"


def test_agent_녹화시작과_취소가_겹쳐도_뒤늦게_입력훅이_남지_않는다():
    """start_recording이 잠깐 지연된 사이 취소하면 세션은 discarded인데,
    시작 호출이 돌아온 뒤 전역 입력 훅만 살아 있던 경합을 재현한다."""
    entered = threading.Event()
    release = threading.Event()
    hook_started = threading.Event()

    class _BlockingEngine(_Engine):
        def start_recording(self):
            entered.set()
            release.wait(2)
            self.is_recording = True
            self.recorded_steps = [{"type": "click", "x": 1, "y": 2}]
            hook_started.set()
            return True

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_BlockingEngine, capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        assert entered.wait(1), "녹화 시작 지점에 도달하지 못함"

        runtime.discard_recording(session["session_id"])
        release.set()
        assert hook_started.wait(1), "취소와 겹친 녹화 시작 호출이 돌아오지 않음"
        deadline = time.time() + 1
        engine = runtime._sessions[session["session_id"]]["engine"]
        while engine.is_recording and time.time() < deadline:
            time.sleep(0.01)

        assert runtime.get_recording(session["session_id"])["state"] == "discarded"
        assert engine.is_recording is False, "취소된 세션이 뒤늦게 전역 입력 훅을 켰다"


def test_agent_녹화중지에_실패해도_세션과_입력점유를_남기지_않는다():
    """운영체제 입력 훅을 떼는 중 예외가 나면 raw 예외와 recording 세션이
    그대로 남았다. 실패는 알려야 하지만 이후 녹화까지 계속 막으면 안 된다."""
    class _StopFailEngine(_Engine):
        def stop_recording(self):
            self.is_recording = False
            raise RuntimeError("hook removal failed")

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_StopFailEngine, capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)

        try:
            runtime.stop_recording(session["session_id"])
            raise AssertionError("입력 훅 중지 실패가 성공으로 처리됨")
        except AuthoringError as exc:
            assert exc.code == "recording_stop_failed"

        failed = runtime.get_recording(session["session_id"])
        assert failed["state"] == "failed"
        assert runtime._active_recording_id is None
        again = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        assert again["state"] == "awaiting_approval"


def test_agent_녹화중지와_취소가_겹치면_취소된_세션을_미리보기로_되살리지_않는다():
    """입력 훅 정리가 느린 동안 취소한 세션을, 늦게 끝난 stop_recording이
    preview로 덮어쓰면 사용자가 버린 녹화가 다시 적용 가능한 것처럼 보인다."""
    stop_entered = threading.Event()
    release_stop = threading.Event()

    class _BlockingStopEngine(_Engine):
        def stop_recording(self):
            stop_entered.set()
            release_stop.wait(2)
            return super().stop_recording()

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_BlockingStopEngine, capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)

        result = {}

        def stop():
            try:
                result["value"] = runtime.stop_recording(session["session_id"])
            except Exception as exc:
                result["error"] = exc

        worker = threading.Thread(target=stop)
        worker.start()
        assert stop_entered.wait(1), "녹화 중지 지점에 도달하지 못함"
        cancelled = runtime.discard_recording(session["session_id"])
        release_stop.set()
        worker.join(2)

        assert cancelled["state"] == "discarded"
        assert "_stop_in_progress" not in cancelled
        assert runtime.get_recording(session["session_id"])["state"] == "discarded"
        assert "value" not in result or result["value"]["state"] == "discarded"


def test_agent_녹화확정과_취소가_겹치면_취소뒤에_저장하지_않는다():
    """확정이 격리 엔진을 수정하는 동안 사용자가 취소했다면, 취소 응답 뒤에
    녹화 내용이 매크로에 저장되어서는 안 된다."""
    commit_entered = threading.Event()
    release_commit = threading.Event()

    class _BlockingCommitEngine(_Engine):
        def commit_recording(self, drop_indices=None):
            commit_entered.set()
            release_commit.wait(2)
            return super().commit_recording(drop_indices=drop_indices)

    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"),
            engine_factory=_BlockingCommitEngine, capture_module=object(),
        )
        session = runtime.begin_recording("업무.ams", 0, countdown_seconds=0)
        runtime.approve_recording(session["session_id"], True)
        deadline = time.time() + 1
        while runtime.get_recording(session["session_id"])["state"] != "recording":
            assert time.time() < deadline
            time.sleep(0.01)
        runtime.stop_recording(session["session_id"])

        result = {}

        def commit():
            try:
                result["value"] = runtime.commit_recording(session["session_id"])
            except Exception as exc:
                result["error"] = exc

        worker = threading.Thread(target=commit)
        worker.start()
        assert commit_entered.wait(1), "확정 지점에 도달하지 못함"
        cancelled = runtime.discard_recording(session["session_id"])
        release_commit.set()
        worker.join(2)

        assert cancelled["state"] == "discarded"
        assert "recorded-1" not in store.data["actions"], (
            "사용자가 취소했는데 녹화 액션이 뒤늦게 저장됨")
        assert runtime.get_recording(session["session_id"])["state"] == "discarded"


def test_agent_작성도구는_실행불가능한_시간조건을_저장하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=object(),
        )
        for scheduled_date, scheduled_time in ((None, "09:00:00"), ("2030-01-01", "25:61:00")):
            try:
                runtime.create_condition(
                    "업무.ams", expected_fingerprint="fp-1", name="예약",
                    condition_type="time", time_mode="once",
                    scheduled_date=scheduled_date, scheduled_time=scheduled_time,
                )
                assert False, "실행 목표가 없는 시간 조건이 저장됨"
            except AuthoringError as exc:
                assert exc.code in {"invalid_scheduled_date", "invalid_scheduled_time"}


def test_agent_작성도구는_NaN_변수조건을_저장하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        store.data["variables"]["횟수"] = 0
        store.data["variable_initial"]["횟수"] = 0
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=object(),
        )
        try:
            runtime.create_condition(
                "업무.ams", expected_fingerprint="fp-1", name="횟수 확인",
                condition_type="variable", variable_name="횟수",
                variable_operator=">=", variable_value=float("nan"),
            )
            assert False, "NaN 변수 조건이 저장됨"
        except AuthoringError as exc:
            assert exc.code == "invalid_variable_value"


def test_agent_작성도구는_불리언_변수조건을_숫자로_바꾸지_않는다():
    """작성 API에 true가 들어왔을 때 비교값 1로 저장하면 AI가 요청한 조건과
    실행되는 조건이 달라진다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        store.data["variables"]["횟수"] = 0
        store.data["variable_initial"]["횟수"] = 0
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=object(),
        )
        try:
            runtime.create_condition(
                "업무.ams", expected_fingerprint="fp-1", name="횟수 확인",
                condition_type="variable", variable_name="횟수",
                variable_operator="==", variable_value=True,
            )
            raise AssertionError("불리언 변수 조건이 숫자 1로 저장됨")
        except AuthoringError as exc:
            assert exc.code == "invalid_variable_value"
        assert store.data["conditions"] == []


def test_agent_작성도구는_조건숫자를_조용히_범위안으로_바꾸지_않는다():
    """간단 컴파일러는 잘못된 주기·유사도·제한시간을 거부하는데 작성 API는
    clamp해 성공했다. 같은 설정을 두 입구가 다르게 해석하면 AI가 고친 값과 실제
    저장값이 달라진다."""
    cases = [
        ({"condition_type": "text", "texts": ["완료"], "poll_interval": -1},
         "invalid_poll_interval"),
        ({"condition_type": "text", "texts": ["완료"], "poll_interval": float("inf")},
         "invalid_poll_interval"),
        ({"condition_type": "image", "asset_ids": ["asset"], "threshold": 2},
         "invalid_threshold"),
        ({"condition_type": "text", "texts": ["완료"], "attach_to": "global",
          "timeout": float("nan")}, "invalid_timeout"),
    ]
    with tempfile.TemporaryDirectory() as folder:
        for kwargs, expected_code in cases:
            runtime = AgentAuthoringRuntime(
                _Store(folder), os.path.join(folder, "assets"),
                engine_factory=_Engine, capture_module=object(),
            )
            runtime._assets["asset"] = {"base64": "aW1hZ2U="}
            try:
                runtime.create_condition(
                    "업무.ams", expected_fingerprint="fp-1", name="검사", **kwargs)
                raise AssertionError(f"잘못된 조건 숫자가 저장됨: {kwargs}")
            except AuthoringError as exc:
                assert exc.code == expected_code


def test_agent_작성도구는_검색영역의_불리언과_소수를_정수좌표로_바꾸지_않는다():
    """조건 제작 API의 검색 영역도 픽셀 정수 계약이다. true를 1로, 10.7을 10으로
    바꾸면 저장은 성공하지만 AI가 지정한 곳과 실제 감시하는 곳이 조용히 달라진다."""
    cases = (
        [[True, 20, 100, 200]],
        [[10.7, 20, 100, 200]],
        [[10, 20, float("inf"), 200]],
    )
    with tempfile.TemporaryDirectory() as folder:
        for search_regions in cases:
            store = _Store(folder)
            runtime = AgentAuthoringRuntime(
                store, os.path.join(folder, "assets"),
                engine_factory=_Engine, capture_module=object(),
            )
            try:
                runtime.create_condition(
                    "업무.ams", expected_fingerprint="fp-1", name="영역 확인",
                    condition_type="text", texts=["완료"],
                    search_regions=search_regions,
                )
                raise AssertionError(f"검색 영역이 정수로 알림 없이 변경돼 저장됨: {search_regions!r}")
            except AuthoringError as exc:
                assert exc.code == "invalid_region", (search_regions, exc.code)

            assert store.fingerprint == "fp-1"
            assert store.data["conditions"] == []


def test_agent_API가_불리언을_좌표_변수값_이벤트번호로_바꾸지_않는다():
    """런타임은 bool을 거절해도 Pydantic이 먼저 1/1.0으로 바꾸면 MCP 경로에서는
    방어가 사라진다. 특히 drop_indices의 true는 두 번째 녹화 이벤트를 삭제한다."""
    import backend.server as server

    cases = [
        (server.AgentRunRequest, {"variables": {"횟수": True}}),
        (server.AgentRecordingBeginRequest, {
            "workflow_id": "업무.ams", "countdown_seconds": True,
        }),
        (server.AgentRecordingCommitRequest, {"drop_indices": [True]}),
        (server.AgentObserveRequest, {"region": [True, 0, 10, 10]}),
        (server.AgentCaptureAssetRequest, {
            "observation_id": "obs", "bbox": [False, 0, 10, 10],
        }),
        (server.AgentConditionCreateRequest, {
            "workflow_id": "업무.ams", "expected_fingerprint": "fp",
            "name": "변수", "condition_type": "variable", "variable_value": True,
        }),
        (server.AgentConditionCreateRequest, {
            "workflow_id": "업무.ams", "expected_fingerprint": "fp",
            "name": "화면", "condition_type": "text",
            "search_regions": [[False, 0, 10, 10]],
        }),
    ]
    for model, values in cases:
        try:
            model(**values)
        except Exception:
            pass
        else:
            raise AssertionError(f"{model.__name__}가 bool을 숫자로 알림 없이 변환함: {values}")

    valid = server.AgentConditionCreateRequest(
        workflow_id="업무.ams", expected_fingerprint="fp",
        name="화면", condition_type="text",
        threshold=0.8, search_regions=[[-100, 0, 10, 10]], is_background=False,
    )
    assert valid.threshold == 0.8
    assert valid.search_regions == [[-100, 0, 10, 10]]


def test_agent_API가_스키마_범위밖숫자를_조용히_보정하지_않는다():
    """MCP 도구 설명의 min/max와 서버가 다르면 에이전트는 잘못 쓴 요청도 성공한
    것으로 믿는다. 음수 대기를 0초로, 작은 이미지를 160px로 바꾸지 말고 거절한다."""
    import backend.server as server

    cases = [
        (server.AgentRunRequest, {"timeout_seconds": -1}),
        (server.AgentWorkflowRunRequest, {"workflow": "업무.ams", "timeout_seconds": 3601}),
        (server.AgentRecordingBeginRequest, {
            "workflow_id": "업무.ams", "countdown_seconds": 11,
        }),
        (server.AgentRecordingCommitRequest, {"drop_indices": [-1]}),
        (server.AgentObserveRequest, {"max_width": 159}),
        (server.AgentObserveRequest, {"unchanged_distance": 17}),
        (server.AgentCaptureAssetRequest, {
            "observation_id": "obs", "bbox": [0, 0, 10],
        }),
        (server.AgentConditionCreateRequest, {
            "workflow_id": "업무.ams", "expected_fingerprint": "fp",
            "name": "화면", "condition_type": "image", "threshold": 0.05,
        }),
        (server.AgentConditionCreateRequest, {
            "workflow_id": "업무.ams", "expected_fingerprint": "fp",
            "name": "화면", "condition_type": "text", "poll_interval": 0.01,
        }),
        (server.AgentConditionCreateRequest, {
            "workflow_id": "업무.ams", "expected_fingerprint": "fp",
            "name": "화면", "condition_type": "text", "timeout": -1,
        }),
    ]
    for model, values in cases:
        try:
            model(**values)
        except Exception:
            pass
        else:
            raise AssertionError(f"{model.__name__}가 범위 밖 값을 정상 요청으로 받음: {values}")


def test_agent_작성도구는_공백_OCR대상과_잘못된_일치방식을_조용히_바꾸지_않는다():
    """공백 텍스트는 항상 감지되는 빈 대상이 되고, all 오타를 any로 바꾸면 조건의
    의미가 반대로 느슨해진다. 둘 다 성공 저장보다 명시적 오류가 안전하다."""
    with tempfile.TemporaryDirectory() as folder:
        for texts, match_mode, expected_code in (
            (["  "], "any", "text_required"),
            (["완료", "성공"], "al", "invalid_match_mode"),
        ):
            runtime = AgentAuthoringRuntime(
                _Store(folder), os.path.join(folder, "assets"),
                engine_factory=_Engine, capture_module=object(),
            )
            try:
                runtime.create_condition(
                    "업무.ams", expected_fingerprint="fp-1", name="OCR 확인",
                    condition_type="text", texts=texts, match_mode=match_mode,
                )
                raise AssertionError("의미가 달라지는 OCR 조건이 저장됨")
            except AuthoringError as exc:
                assert exc.code == expected_code


def test_agent_전체실행_조건대기는_조건충족때_첫사이클을_멋대로_재실행하지_않는다():
    """전체 실행 trigger는 target_type이 없으면 엔진에서 cycle 0을 기본 대상으로 삼는다.
    AI가 단순 대기 조건을 붙였을 뿐인데 조건 충족 순간 첫 사이클이 한 번 더 돌면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        runtime = AgentAuthoringRuntime(
            store, os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=object(),
        )
        runtime.create_condition(
            "업무.ams", expected_fingerprint="fp-1", name="완료 대기",
            condition_type="text", texts=["완료"], attach_to="global",
            timeout=10,
        )
        trigger = store.data["global_sequence"][-1]

        assert trigger["target_type"] == "none", trigger
        engine = macro_core.MacroEngine()
        engine.cycles = [{"name": "첫 사이클", "actions": []}]
        executed = []
        engine._execute_cycle_logic = executed.append
        engine._execute_trigger_target(trigger)
        assert executed == [], "조건 대기가 첫 사이클을 뜻하지 않게 다시 실행함"


def test_agent_같은_이미지를_다른_위치에서_자르면_현재_화면좌표를_돌려준다():
    """내용 해시는 같아도 화면 위치는 관찰마다 다르다. 자산을 재사용하면서 최초
    screen_region까지 돌려주면 AI가 두 번째 버튼 대신 첫 번째 위치를 감시한다."""
    class _CroppedImage:
        def __init__(self, size):
            self.size = size

    class _ObservationImage:
        size = (100, 100)

        def crop(self, box):
            return _CroppedImage((box[2] - box[0], box[3] - box[1]))

    class _Capture:
        @staticmethod
        def image_fingerprints(_image):
            return {
                "content_hash": "a" * 64,
                "perceptual_hash": "0" * 16,
                "png": b"same-image",
            }

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=_Capture,
        )
        image = _ObservationImage()
        common = {
            "display_size": [100, 100], "scale": 1.0,
            "original_image": image, "created_at": time.time(),
        }
        runtime._observations["first"] = {**common, "origin": [0, 0]}
        runtime._observations["second"] = {**common, "origin": [500, 200]}

        first = runtime.capture_asset("first", [10, 20, 30, 40], name="확인")
        second = runtime.capture_asset("second", [10, 20, 30, 40], name="확인")

        assert first["screen_region"] == [10, 20, 30, 40]
        assert second["deduplicated"] is True
        assert second["asset_id"] == first["asset_id"]
        assert second["screen_region"] == [510, 220, 530, 240]


def test_agent_같은_이미지를_동시에_저장해도_참조없는_PNG를_남기지_않는다():
    """서로 다른 이름으로 같은 조각을 동시에 캡처하면 둘 다 파일을 쓴 뒤 하나만
    자산으로 등록될 수 있다. 중복 요청의 파일까지 남으면 앱에서는 지울 수도 쓸 수도 없다."""
    import threading

    class _CroppedImage:
        size = (20, 20)

    class _ObservationImage:
        def crop(self, _box):
            return _CroppedImage()

    class _Capture:
        @staticmethod
        def image_fingerprints(_image):
            return {
                "content_hash": "b" * 64,
                "perceptual_hash": "1" * 16,
                "png": b"same-concurrent-image",
            }

    with tempfile.TemporaryDirectory() as folder:
        assets_dir = os.path.join(folder, "assets")
        runtime = AgentAuthoringRuntime(
            _Store(folder), assets_dir,
            engine_factory=_Engine, capture_module=_Capture,
        )
        runtime._observations["obs"] = {
            "display_size": [100, 100], "scale": 1.0,
            "original_image": _ObservationImage(), "origin": [0, 0],
            "created_at": time.time(),
        }
        original_write = runtime._atomic_write_bytes
        both_written = threading.Barrier(2)

        def write_together(path, raw):
            original_write(path, raw)
            both_written.wait(timeout=5)

        runtime._atomic_write_bytes = write_together
        results = []
        errors = []

        def capture(name):
            try:
                results.append(runtime.capture_asset("obs", [10, 10, 30, 30], name=name))
            except Exception as exc:  # noqa: BLE001 - 스레드 안의 모든 실패를 본 시험에서 확인한다
                errors.append(exc)

        workers = [
            threading.Thread(target=capture, args=("첫번째",)),
            threading.Thread(target=capture, args=("두번째",)),
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=10)

        assert not errors, errors
        assert len(results) == 2
        assert len({result["asset_id"] for result in results}) == 1, results
        assert len(os.listdir(assets_dir)) == 1, os.listdir(assets_dir)


def test_agent_반올림뒤_0픽셀이되는_자산영역은_내부이미지오류전에_거절한다():
    """표시 좌표에서는 폭이 양수여도 원본 픽셀로 반올림하면 양 끝이 같아질 수 있다.
    0픽셀 이미지를 PNG로 만들다 죽지 말고 에이전트가 고칠 수 있는 bbox 오류를 준다."""
    class _CroppedImage:
        def __init__(self, size):
            self.size = size

    class _ObservationImage:
        def crop(self, box):
            return _CroppedImage((box[2] - box[0], box[3] - box[1]))

    class _Capture:
        @staticmethod
        def image_fingerprints(image):
            assert image.size[0] > 0 and image.size[1] > 0, "0픽셀 이미지가 내부 처리까지 도달함"
            return {"content_hash": "a" * 64, "perceptual_hash": "0" * 16, "png": b"x"}

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=_Capture,
        )
        runtime._observations["obs"] = {
            "display_size": [100, 100], "scale": 1.0,
            "original_image": _ObservationImage(), "origin": [0, 0],
            "created_at": time.time(),
        }
        try:
            runtime.capture_asset("obs", [10.1, 10, 10.2, 20])
        except AuthoringError as exc:
            assert exc.code == "invalid_bbox"
        else:
            raise AssertionError("반올림 뒤 폭 0인 캡처 자산을 성공 저장함")


def test_agent_축소화면의_끝을_자르면_원본밖_검은테두리를_포함하지_않는다():
    """홀수 너비 화면을 축소하면 표시 높이를 반올림한 뒤 원본 좌표로 되돌릴 때
    하단이 1픽셀 커질 수 있다. PIL crop은 그 부분을 검게 채우므로 조건 이미지가 달라진다."""
    class _ObservationImage:
        size = (1281, 1921)
        cropped_box = None

        def crop(self, box):
            self.cropped_box = box
            return type("Cropped", (), {
                "size": (box[2] - box[0], box[3] - box[1]),
            })()

    class _Capture:
        @staticmethod
        def image_fingerprints(image):
            assert image.size == (1281, 1921), "원본 밖 패딩까지 조건 이미지에 포함됨"
            return {
                "content_hash": "c" * 64,
                "perceptual_hash": "2" * 16,
                "png": b"edge-image",
            }

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=_Capture,
        )
        image = _ObservationImage()
        runtime._observations["obs"] = {
            "display_size": [1280, 1920], "scale": 1280 / 1281,
            "original_image": image, "origin": [100, 200],
            "created_at": time.time(),
        }

        result = runtime.capture_asset("obs", [0, 0, 1280, 1920], name="화면끝")

        assert image.cropped_box == (0, 0, 1281, 1921)
        assert result["screen_region"] == [100, 200, 1381, 2121]


def test_agent_뒤집힌_화면영역은_캡처내부오류가_아니라_요청오류로_알린다():
    """region은 JSON 형식상 정상이어도 right/bottom이 작을 수 있다. 화면 모듈의
    ValueError가 그대로 새면 MCP에는 내부 오류만 보여서 에이전트가 고칠 위치를 모른다."""
    class _Capture:
        @staticmethod
        def grab_screen(_region):
            raise ValueError("캡처 영역의 너비와 높이는 1픽셀 이상이어야 합니다.")

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=_Capture,
        )
        try:
            runtime.observe_screen(region=[100, 100, 50, 200])
            raise AssertionError("뒤집힌 화면 영역으로 캡처를 시작함")
        except AuthoringError as exc:
            assert exc.code == "invalid_region"


def test_agent_화면관찰은_소수좌표를_버린_다른영역을_캡처하지_않는다():
    """관찰 영역의 10.7을 10으로 줄이면 요청은 성공하지만 AI가 보려던 경계와
    다른 픽셀을 보게 된다. 잘못된 좌표는 화면 캡처 전에 거부해야 한다."""
    class _Capture:
        calls = []

        @classmethod
        def grab_screen(cls, region):
            cls.calls.append(region)
            raise AssertionError("잘못된 영역으로 실제 캡처까지 진행함")

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=_Capture,
        )
        try:
            runtime.observe_screen(region=[10.7, 20, 100, 200])
            raise AssertionError("소수 화면 영역이 정수로 알림 없이 변경됨")
        except AuthoringError as exc:
            assert exc.code == "invalid_region"
        assert _Capture.calls == []


def test_agent_화면캡처_임시자산은_만료되고_메모리상한을_지킨다():
    """각 자산은 PNG base64까지 메모리에 보관한다. 세션을 계속 만들 때 한 번도
    정리하지 않으면 장시간 실행한 앱의 메모리가 캡처 수에 비례해 계속 증가한다."""
    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=object(), session_ttl=30,
        )
        stale_at = time.time() - 31
        runtime._observations["old-observation"] = {
            "created_at": stale_at, "original_image": object(),
            "display_size": [10, 10], "scale": 1.0, "origin": [0, 0],
            "display_png": b"old-screen",
        }
        runtime._assets["old-asset"] = {
            "asset_id": "old-asset", "content_hash": "old", "base64": "eA==",
            "created_at": stale_at,
        }

        try:
            runtime.observation_png("old-observation")
            raise AssertionError("만료된 화면 이미지를 현재 관찰처럼 다시 전달함")
        except AuthoringError as exc:
            assert exc.code == "observation_not_found"
        try:
            runtime.capture_asset("old-observation", [0, 0, 1, 1])
            raise AssertionError("만료된 화면 관찰을 계속 사용함")
        except AuthoringError as exc:
            assert exc.code == "observation_not_found"
        try:
            runtime.create_condition(
                "업무.ams", expected_fingerprint="fp-1", name="오래된 이미지",
                condition_type="image", asset_ids=["old-asset"],
            )
            raise AssertionError("만료된 base64 자산을 새 조건에 사용함")
        except AuthoringError as exc:
            assert exc.code == "asset_not_found"

        now = time.time()
        for index in range(runtime.MAX_ASSETS + 10):
            asset_id = f"asset-{index}"
            runtime._assets[asset_id] = {
                "asset_id": asset_id, "content_hash": asset_id, "base64": "eA==",
                "created_at": now,
            }
        with runtime._lock:
            runtime._trim()

        assert len(runtime._assets) == runtime.MAX_ASSETS
        assert "asset-0" not in runtime._assets
        assert f"asset-{runtime.MAX_ASSETS + 9}" in runtime._assets


def test_agent_화면관찰을_계속해도_원본이미지가_상한보다_하나_더_남지않는다():
    """observe_screen은 정리한 다음 새 원본 이미지를 넣는다. 캐시가 이미 가득 찼을
    때 삽입 뒤 상한을 다시 확인하지 않으면 항상 13번째 전체 화면이 메모리에 남는다."""
    class _Image:
        size = (10, 10)

        def copy(self):
            return self

    class _Capture:
        sequence = 0

        @staticmethod
        def grab_screen(_region):
            return _Image(), (0, 0)

        @classmethod
        def image_fingerprints(cls, _image):
            cls.sequence += 1
            return {
                "content_hash": f"content-{cls.sequence}",
                "perceptual_hash": f"{cls.sequence:016x}",
                "png": b"screen",
            }

    with tempfile.TemporaryDirectory() as folder:
        runtime = AgentAuthoringRuntime(
            _Store(folder), os.path.join(folder, "assets"),
            engine_factory=_Engine, capture_module=_Capture,
        )

        ids = [
            runtime.observe_screen()["observation_id"]
            for _ in range(runtime.MAX_OBSERVATIONS + 5)
        ]

        assert len(runtime._observations) == runtime.MAX_OBSERVATIONS
        assert ids[0] not in runtime._observations
        assert ids[-1] in runtime._observations
