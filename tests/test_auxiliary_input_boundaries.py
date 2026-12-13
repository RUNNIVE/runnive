# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Coordinate editor and region capture must own input without racing a macro run."""

import json
import threading


class _Engine:
    def __init__(self):
        self.is_running = False
        self.is_recording = False
        self._record_starting = False
        self.state = "IDLE"
        self.actions = {"a": {"id": "a"}}
        self.logs = []

    def start_macro(self, **_kwargs):
        raise AssertionError("input session conflict must reject before engine start")

    def stop_macro(self):
        self.is_running = False

    def _log_and_notify(self, context, exc, **_kwargs):
        self.logs.append((context, str(exc)))


def _response_body(response):
    return json.loads(response.body)


class _AgentAuthoringInputOwner:
    def has_active_input_session(self):
        return True


def test_AI녹화도_메인입력경계에서_진행중인_녹화로_본다():
    """AI 녹화는 격리 엔진에 있어 메인 engine.is_recording에는 보이지 않는다.
    공용 경계가 이 세션을 빼면 시작 순서에 따라 두 엔진이 전역 입력을 함께 잡는다."""
    import backend.server as server

    real_engine = server.engine
    real_authoring = server.agent_authoring
    server.engine = _Engine()
    server.agent_authoring = _AgentAuthoringInputOwner()
    try:
        assert server._recording_active_or_starting() is True
        assert server._agent_authoring_input_conflict() is None, (
            "AI 녹화가 자기 자신의 입력 점유를 충돌로 오인함")
    finally:
        server.agent_authoring = real_authoring
        server.engine = real_engine


def test_AI녹화중에는_다른_메인입력과_AI실행을_시작하지_않는다():
    """AI 녹화를 먼저 시작한 순서에서도 메인 실행·액션 시험·일반 녹화·좌표
    캡처·다른 AI 실행이 전부 녹화 훅을 건드리기 전에 거절돼야 한다."""
    import backend.server as server

    class Runtime:
        def has_active_run(self):
            return False

        def start_run(self, *_args, **_kwargs):
            raise AssertionError("AI 녹화 중에 다른 AI 실행 엔진을 시작함")

    real_values = (
        server.engine, server.agent_runtime, server.agent_authoring,
        server.webview_window, server.editor_active, server._require_run_approval,
    )
    server.engine = _Engine()
    server.agent_runtime = Runtime()
    server.agent_authoring = _AgentAuthoringInputOwner()
    server.webview_window = None
    server.editor_active = False
    server._require_run_approval = lambda *_args, **_kwargs: "fp"
    try:
        main = server.start_engine(server.EngineStartRequest())
        action = server.test_run_action(server.ActionTestRunRequest(action_id="a"))
        recording = server.toggle_record()
        capture = server.set_engine_state(server.SetStateRequest(state="WAITING_SINGLE"))
        agent = server.agent_start_run(server.AgentRunRequest(macro="current", wait=False))

        assert _response_body(main)["reason"] == "recording_active"
        assert action["reason"] == "recording_active"
        assert recording["reason"] == "recording_active"
        assert _response_body(capture)["reason"] == "recording_active"
        assert _response_body(agent)["code"] == "run_conflict"
    finally:
        (server.engine, server.agent_runtime, server.agent_authoring,
         server.webview_window, server.editor_active,
         server._require_run_approval) = real_values


def test_AI녹화중에는_카탈로그_워크플로실행도_시작하지_않는다():
    """워크플로 검색 후 실행하는 별도 API도 같은 전역 입력 경계를 거쳐야 한다.
    직접 실행 API만 막으면 에이전트가 선택한 도구에 따라 녹화와 실행이 겹친다."""
    import backend.server as server

    class Store:
        def resolve(self, _workflow):
            return {
                "id": "업무.ams", "success_conditions": [], "output_schema": {},
            }

        def validate_inputs(self, _metadata, inputs):
            return dict(inputs or {})

    class Runtime:
        def has_active_run(self):
            return False

        def start_run(self, *_args, **_kwargs):
            raise AssertionError("AI 녹화 중에 카탈로그 워크플로 실행을 시작함")

    real_values = (
        server.engine, server.agent_runtime, server.agent_authoring,
        server.workflow_store,
    )
    server.engine = _Engine()
    server.agent_runtime = Runtime()
    server.agent_authoring = _AgentAuthoringInputOwner()
    server.workflow_store = Store()
    try:
        response = server.agent_run_workflow(
            server.AgentWorkflowRunRequest(workflow="업무", wait=False))
        assert _response_body(response)["code"] == "run_conflict"
    finally:
        (server.engine, server.agent_runtime, server.agent_authoring,
         server.workflow_store) = real_values


def test_체크포인트_화면캡처가_예상밖예외로_실패해도_다시_볼수있다():
    """캡처 드라이버가 일반 예외를 내면 응답은 실패한다. 이때 전달 예약까지
    남겨두면 다음 요청은 already_delivered가 되어 화면을 영원히 다시 못 받는다."""
    import backend.server as server

    class Runtime:
        released = []

        def claim_checkpoint_view(self, run_id):
            return {
                "run_id": run_id, "checkpoint_id": "cp-1",
                "already_delivered": False, "region": None,
                "capture_regions": [],
            }

        def release_checkpoint_view(self, run_id, checkpoint_id):
            self.released.append((run_id, checkpoint_id))

    class Authoring:
        def observe_screen(self, **_kwargs):
            raise RuntimeError("화면 드라이버 실패")

    runtime = Runtime()
    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_authoring = server.agent_authoring
    server.engine = object()
    server.agent_runtime = runtime
    server.agent_authoring = Authoring()
    server._SCREEN_CAPTURE_ACTIVE.clear()
    try:
        try:
            server.agent_checkpoint_view("run-1")
        except RuntimeError:
            pass
        else:
            raise AssertionError("예상 밖 캡처 실패를 성공으로 보고함")
        assert runtime.released == [("run-1", "cp-1")]
        assert not server._SCREEN_CAPTURE_ACTIVE.is_set()
    finally:
        server._SCREEN_CAPTURE_ACTIVE.clear()
        server.agent_authoring = real_authoring
        server.agent_runtime = real_runtime
        server.engine = real_engine


def test_active_coordinate_editor_blocks_main_macro_start():
    import backend.server as server

    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    real_editor_active = server.editor_active
    server.engine = _Engine()
    server.agent_runtime = None
    server.webview_window = None
    server.editor_active = True
    try:
        response = server.start_engine(server.EngineStartRequest())
        assert response.status_code == 409
        assert _response_body(response)["reason"] == "editor_active"
    finally:
        server.editor_active = real_editor_active
        server.webview_window = real_window
        server.agent_runtime = real_runtime
        server.engine = real_engine


def test_active_coordinate_editor_blocks_other_manual_input_entry_points():
    import backend.server as server

    real_engine = server.engine
    real_window = server.webview_window
    real_editor_active = server.editor_active
    server.engine = _Engine()
    server.webview_window = None
    server.editor_active = True
    try:
        action_result = server.test_run_action(
            server.ActionTestRunRequest(action_id="a"))
        record_result = server.toggle_record()
        capture_result = server.set_engine_state(
            server.SetStateRequest(state="WAITING_SINGLE"))

        assert action_result["reason"] == "editor_active"
        assert record_result["reason"] == "editor_active"
        assert capture_result.status_code == 409
        assert _response_body(capture_result)["reason"] == "editor_active"
    finally:
        server.editor_active = real_editor_active
        server.webview_window = real_window
        server.engine = real_engine


def test_coordinate_editor_cannot_start_during_macro_run():
    import backend.server as server

    class Overlay:
        is_running = True

        def update_points(self, *_args, **_kwargs):
            raise AssertionError("busy editor request must not touch the overlay")

    real_engine = server.engine
    old_editor = (
        server.editor_overlay_instance, server.editor_mouse_hook_handler,
        server.editor_active, server.editor_current_points,
    )
    engine = _Engine()
    engine.is_running = True
    server.engine = engine
    server.editor_overlay_instance = Overlay()
    server.editor_mouse_hook_handler = object()
    server.editor_active = False
    server.editor_current_points = []
    try:
        response = server.start_editor(server.EditorStartRequest(
            action_type="single", points=[[1, 2]]))
        assert response["status"] == "error"
        assert response["reason"] == "macro_running"
    finally:
        server.engine = real_engine
        (server.editor_overlay_instance, server.editor_mouse_hook_handler,
         server.editor_active, server.editor_current_points) = old_editor


def test_region_capture_reservation_blocks_macro_start_until_capture_finishes():
    import backend.screen_capture as screen_capture
    import backend.server as server

    entered = threading.Event()
    release = threading.Event()
    result = {}

    def capture():
        entered.set()
        release.wait(timeout=3)
        return "image-data"

    real_capture = screen_capture.capture_region_base64
    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    real_broadcast = server.broadcast_state_update
    server.engine = _Engine()
    server.agent_runtime = None
    server.webview_window = None
    server.broadcast_state_update = lambda: None
    screen_capture.capture_region_base64 = capture

    thread = threading.Thread(
        target=lambda: result.setdefault("response", server.api_capture_screen_region()),
        daemon=True,
    )
    try:
        thread.start()
        assert entered.wait(timeout=2)
        response = server.start_engine(server.EngineStartRequest())
        assert response.status_code == 409
        assert _response_body(response)["reason"] == "screen_capture_active"
    finally:
        release.set()
        thread.join(timeout=3)
        screen_capture.capture_region_base64 = real_capture
        server.broadcast_state_update = real_broadcast
        server.webview_window = real_window
        server.agent_runtime = real_runtime
        server.engine = real_engine

    assert result["response"]["status"] == "success"


def test_region_capture_reservation_blocks_other_manual_input_entry_points():
    import backend.server as server

    real_engine = server.engine
    real_window = server.webview_window
    server.engine = _Engine()
    server.webview_window = None
    server._SCREEN_CAPTURE_ACTIVE.set()
    try:
        action_result = server.test_run_action(
            server.ActionTestRunRequest(action_id="a"))
        record_result = server.toggle_record()
        coordinate_result = server.set_engine_state(
            server.SetStateRequest(state="WAITING_SINGLE"))
        editor_result = server.start_editor(server.EditorStartRequest(
            action_type="single", points=[[1, 2]]))

        assert action_result["reason"] == "screen_capture_active"
        assert record_result["reason"] == "screen_capture_active"
        assert coordinate_result.status_code == 409
        assert _response_body(coordinate_result)["reason"] == "screen_capture_active"
        assert editor_result["reason"] == "screen_capture_active"
    finally:
        server._SCREEN_CAPTURE_ACTIVE.clear()
        server.webview_window = real_window
        server.engine = real_engine


def test_region_capture_is_rejected_while_coordinate_editor_is_active():
    import backend.screen_capture as screen_capture
    import backend.server as server

    real_capture = screen_capture.capture_region_base64
    real_editor_active = server.editor_active
    screen_capture.capture_region_base64 = lambda: (_ for _ in ()).throw(
        AssertionError("busy capture must not open the capture tool"))
    server.editor_active = True
    try:
        response = server.api_capture_screen_region()
        assert response["status"] == "error"
        assert response["reason"] == "editor_active"
    finally:
        server.editor_active = real_editor_active
        screen_capture.capture_region_base64 = real_capture


def test_stopping_editor_clears_an_in_progress_drag_index():
    import backend.server as server

    old_editor = (
        server.editor_overlay_instance, server.editor_mouse_hook_handler,
        server.editor_active, server.editor_current_points, server.editor_drag_index,
    )
    server.editor_overlay_instance = None
    server.editor_mouse_hook_handler = None
    server.editor_active = True
    server.editor_current_points = [[1, 2], [3, 4]]
    server.editor_drag_index = 1
    try:
        server.stop_editor()
        assert server.editor_drag_index == -1
    finally:
        (server.editor_overlay_instance, server.editor_mouse_hook_handler,
         server.editor_active, server.editor_current_points,
         server.editor_drag_index) = old_editor


def test_selected_region_grab_failure_is_not_reported_as_user_cancel():
    import backend.screen_capture as screen_capture

    class Tool:
        def run(self):
            return (0, 0, 20, 20)

    real_tool = screen_capture.ScreenCaptureTool
    real_grab = screen_capture.ImageGrab.grab
    screen_capture.ScreenCaptureTool = Tool
    screen_capture.ImageGrab.grab = lambda **_kwargs: (_ for _ in ()).throw(
        OSError("desktop capture unavailable"))
    raised = None
    try:
        try:
            screen_capture.capture_region_base64()
        except Exception as exc:
            raised = exc
    finally:
        screen_capture.ImageGrab.grab = real_grab
        screen_capture.ScreenCaptureTool = real_tool

    assert raised is not None
    assert "desktop capture unavailable" in str(raised)


def test_capture_tool_destroys_window_when_event_loop_fails():
    import backend.screen_capture as screen_capture

    class Root:
        destroyed = False

        def mainloop(self):
            raise RuntimeError("event loop failed")

        def destroy(self):
            self.destroyed = True

    tool = object.__new__(screen_capture.ScreenCaptureTool)
    tool.root = Root()
    tool.captured_bbox = None
    raised = None
    try:
        tool.run()
    except Exception as exc:
        raised = exc

    assert raised is not None
    assert tool.root.destroyed is True
