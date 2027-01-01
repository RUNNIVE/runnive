# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Isolated recording and visual-authoring sessions for AI clients.

The desktop editor remains the source of truth.  Agent sessions work on a private engine
snapshot and can only publish through ``AgentWorkflowStore.replace_data`` with the fingerprint
captured at session start.
"""

from __future__ import annotations

import base64
import copy
import io
import math
import os
import re
import tempfile
import threading
import time
import uuid
from datetime import date
from collections import OrderedDict
from typing import Any, Callable, Dict, Iterable, Optional

from .agent_workflows import WorkflowStoreError


class AuthoringError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


LABEL_MAX_CHARS = 100


def _clean_label(value: Any) -> str:
    """AI가 붙인 이름은 허락 창·목록에 그대로 보인다 - 한 줄로, 길지 않게(6차 디버깅 D6)."""
    text = " ".join(str(value if value is not None else "").split())
    text = "".join(ch for ch in text if ch.isprintable())
    return text[:LABEL_MAX_CHARS].rstrip()


class AgentAuthoringRuntime:
    """Owns at most one global-input recording and a bounded screenshot cache."""

    TERMINAL_RECORDING_STATES = frozenset({"committed", "discarded", "expired", "failed"})
    MAX_OBSERVATIONS = 12
    MAX_ASSETS = 64
    _ASSET_NAME_RE = re.compile(r"[^0-9A-Za-z가-힣._-]+")

    def __init__(
        self,
        workflow_store,
        assets_dir: str,
        *,
        engine_factory: Optional[Callable[..., Any]] = None,
        capture_module=None,
        conflict_callback: Optional[Callable[[], Optional[str]]] = None,
        session_ttl: float = 900.0,
        history_limit: int = 20,
    ):
        self.workflow_store = workflow_store
        self.assets_dir = os.path.abspath(assets_dir)
        if engine_factory is None:
            from macro_core import MacroEngine
            engine_factory = MacroEngine
        if capture_module is None:
            from . import screen_capture as capture_module
        self.engine_factory = engine_factory
        self.capture = capture_module
        self.conflict_callback = conflict_callback
        self.session_ttl = max(30.0, float(session_ttl))
        self.history_limit = max(2, int(history_limit))
        self._lock = threading.RLock()
        self._sessions: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._active_recording_id: Optional[str] = None
        self._observations: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._assets: Dict[str, Dict[str, Any]] = {}
        # RUNNIVE 본 창을 누른 클릭을 녹화에서 빼는 확인(server가 준다) - 사람 녹화 엔진과 같은 것.
        self.own_window_check: Optional[Callable[..., bool]] = None

    @staticmethod
    def _now() -> float:
        return time.time()

    def _trim(self):
        now = self._now()
        for session_id, session in list(self._sessions.items()):
            if session.get("state") == "recording":
                event_count = len(getattr(session.get("engine"), "recorded_steps", []) or [])
                if event_count != session.get("event_count", 0):
                    session["event_count"] = event_count
                    session["updated_at"] = now
            if (
                session.get("state") not in self.TERMINAL_RECORDING_STATES
                and not session.get("_commit_in_progress")
                and not session.get("_stop_in_progress")
                and now - session.get("updated_at", now) > self.session_ttl
            ):
                self._discard_unlocked(session, "expired")
            if (
                len(self._sessions) > self.history_limit
                and session_id != self._active_recording_id
                and session.get("state") in self.TERMINAL_RECORDING_STATES
            ):
                self._sessions.pop(session_id, None)
        for observation_id, observation in list(self._observations.items()):
            if now - observation.get("created_at", now) > self.session_ttl:
                self._observations.pop(observation_id, None)
        while len(self._observations) > self.MAX_OBSERVATIONS:
            self._observations.popitem(last=False)
        for asset_id, asset in list(self._assets.items()):
            if now - asset.get("created_at", now) > self.session_ttl:
                self._assets.pop(asset_id, None)
        while len(self._assets) > self.MAX_ASSETS:
            self._assets.pop(next(iter(self._assets)), None)

    def _assert_no_input_conflict(self):
        if self.conflict_callback:
            message = self.conflict_callback()
            if message:
                raise AuthoringError("input_conflict", str(message), 409)

    @staticmethod
    def _cleanup_recording_engine(engine):
        """Best-effort cleanup for a start/discard race or a partial hook startup."""
        try:
            if getattr(engine, "is_recording", False):
                engine.stop_recording()
        except Exception:
            pass
        try:
            engine.discard_recording()
        except Exception:
            pass

    @staticmethod
    def _valid_clock(value: Any) -> bool:
        return bool(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d", str(value or "").strip()))

    @staticmethod
    def _valid_date(value: Any) -> bool:
        text = str(value or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False
        try:
            date.fromisoformat(text)
        except ValueError:
            return False
        return True

    @staticmethod
    def _bounded_number(
        value: Any, *, code: str, message: str,
        minimum: Optional[float] = None, maximum: Optional[float] = None,
    ) -> float:
        try:
            parsed = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise AuthoringError(code, message) from exc
        if (
            isinstance(value, bool) or not math.isfinite(parsed)
            or (minimum is not None and parsed < minimum)
            or (maximum is not None and parsed > maximum)
        ):
            raise AuthoringError(code, message)
        return parsed

    @staticmethod
    def _integer_coordinate(
        value: Any, message: str = "검색 영역 좌표는 정수여야 합니다.",
    ) -> int:
        if isinstance(value, bool):
            raise AuthoringError("invalid_region", message)
        if isinstance(value, float) and (
            not math.isfinite(value) or not value.is_integer()
        ):
            raise AuthoringError("invalid_region", message)
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise AuthoringError("invalid_region", message) from exc

    def _build_engine(self, data: Dict[str, Any]):
        engine = self.engine_factory(update_status_callback=lambda _message: None)
        os.makedirs(self.workflow_store.saves_dir, exist_ok=True)
        path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".json",
                prefix="_agent_author_",
                dir=self.workflow_store.saves_dir,
                delete=False,
            ) as file:
                import json
                json.dump(data, file, ensure_ascii=False, default=str)
                path = file.name
            if not engine.load_from_file(path):
                raise AuthoringError("invalid_workflow", "매크로를 녹화용 엔진에 불러오지 못했습니다.")
        finally:
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass
        engine.hide_overlay = False
        return engine

    @staticmethod
    def _cycle_index(data: Dict[str, Any], cycle: Any) -> int:
        cycles = data.get("cycles") or []
        if isinstance(cycle, bool):
            raise AuthoringError("invalid_cycle", "사이클 번호가 올바르지 않습니다.")
        if isinstance(cycle, int):
            index = cycle
        else:
            raw = str(cycle or "").strip()
            matches = [
                index for index, item in enumerate(cycles)
                if str(item.get("name") or "").strip() == raw
            ]
            if not matches:
                raise AuthoringError("cycle_not_found", f"사이클을 찾을 수 없습니다: {raw}", 404)
            if len(matches) > 1:
                raise AuthoringError("cycle_ambiguous", f"같은 이름의 사이클이 여러 개입니다: {raw}", 409)
            index = matches[0]
        if not 0 <= index < len(cycles):
            raise AuthoringError("cycle_not_found", f"사이클 번호가 범위를 벗어났습니다: {index}", 404)
        return index

    @staticmethod
    def _public_session(session: Dict[str, Any]) -> Dict[str, Any]:
        return {
            key: copy.deepcopy(value)
            for key, value in session.items()
            if key not in {
                "engine", "preview_steps", "_commit_in_progress", "_stop_in_progress", "_reviewed",
            }
        }

    def begin_recording(
        self,
        workflow_id: str,
        cycle: Any,
        *,
        countdown_seconds: float = 3.0,
        capture_key_up: bool = False,
        capture_mouse_move: bool = False,
        user_approved: bool = False,
    ) -> Dict[str, Any]:
        with self._lock:
            self._trim()
            if self._active_recording_id:
                active = self._sessions.get(self._active_recording_id)
                if active and active.get("state") not in self.TERMINAL_RECORDING_STATES:
                    raise AuthoringError("recording_conflict", "다른 AI 녹화 세션이 진행 중입니다.", 409)
            snapshot = self.workflow_store.get_data(workflow_id)
            cycle_index = self._cycle_index(snapshot["data"], cycle)
            session_id = str(uuid.uuid4())
            now = self._now()
            session = {
                "session_id": session_id,
                "workflow_id": snapshot["id"],
                "expected_fingerprint": snapshot["fingerprint"],
                "cycle_index": cycle_index,
                "cycle_name": snapshot["data"]["cycles"][cycle_index].get("name") or f"사이클 {cycle_index + 1}",
                "state": "awaiting_approval",
                "countdown_seconds": max(0.0, min(float(countdown_seconds), 10.0)),
                "capture_key_up": bool(capture_key_up),
                "capture_mouse_move": bool(capture_mouse_move),
                "created_at": now,
                "updated_at": now,
                "event_count": 0,
                "events": [],
                "engine": self._build_engine(snapshot["data"]),
                "preview_steps": [],
                "error": None,
            }
            session["engine"].current_cycle_idx = cycle_index
            session["engine"].own_window_cover_callback = self.own_window_check
            self._sessions[session_id] = session
            self._active_recording_id = session_id
        if user_approved:
            return self.approve_recording(session_id, True)
        return self._public_session(session)

    def approve_recording(self, session_id: str, approved: bool) -> Dict[str, Any]:
        with self._lock:
            self._trim()
            session = self._sessions.get(session_id)
            if not session:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            if session.get("state") != "awaiting_approval":
                raise AuthoringError("invalid_recording_state", "승인을 기다리는 녹화 세션이 아닙니다.", 409)
            if not approved:
                self._discard_unlocked(session, "discarded")
                return self._public_session(session)
            self._assert_no_input_conflict()
            session["state"] = "countdown"
            session["updated_at"] = self._now()
            delay = session["countdown_seconds"]
            try:
                thread = threading.Thread(
                    target=self._start_after_countdown,
                    args=(session_id, delay),
                    daemon=True,
                    name=f"ornel-agent-record-{session_id[:8]}",
                )
                thread.start()
            except Exception as exc:
                self._cleanup_recording_engine(session["engine"])
                session["state"] = "failed"
                session["error"] = str(exc)
                session["updated_at"] = self._now()
                if self._active_recording_id == session_id:
                    self._active_recording_id = None
                raise AuthoringError(
                    "recording_thread_start_failed",
                    f"녹화 준비 스레드를 시작하지 못했습니다: {exc}",
                    503,
                ) from exc
            return self._public_session(session)

    def _start_after_countdown(self, session_id: str, delay: float):
        if delay:
            time.sleep(delay)
        with self._lock:
            session = self._sessions.get(session_id)
            if not session or session.get("state") != "countdown":
                return
            engine = session["engine"]
            engine.record_capture_key_up = session["capture_key_up"]
            engine.record_capture_mouse_move = session["capture_mouse_move"]
        try:
            self._assert_no_input_conflict()
            started = engine.start_recording()
            if started is False:
                raise AuthoringError("recording_start_failed", "마우스·키보드 녹화를 시작하지 못했습니다.")
            with self._lock:
                current = self._sessions.get(session_id)
                if current and current.get("state") == "countdown":
                    current["state"] = "recording"
                    current["updated_at"] = self._now()
                    cleanup = False
                else:
                    cleanup = True
            if cleanup:
                # 취소가 start_recording()과 겹치면 세션은 끝났는데 입력 훅만 뒤늦게
                # 켜질 수 있다. 시작 결과를 버릴 때 엔진도 반드시 함께 정리한다.
                self._cleanup_recording_engine(engine)
        except Exception as exc:
            self._cleanup_recording_engine(engine)
            with self._lock:
                current = self._sessions.get(session_id)
                if current:
                    current["state"] = "failed"
                    current["error"] = getattr(exc, "message", None) or str(exc)
                    current["updated_at"] = self._now()
                    if self._active_recording_id == session_id:
                        self._active_recording_id = None

    def get_recording(self, session_id: str) -> Dict[str, Any]:
        with self._lock:
            self._trim()
            session = self._sessions.get(session_id)
            if not session:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            if session.get("state") == "recording":
                session["event_count"] = len(getattr(session["engine"], "recorded_steps", []) or [])
            return self._public_session(session)

    def pending_approval(self) -> Optional[Dict[str, Any]]:
        """Return the one recording request that needs a decision in the desktop UI."""
        with self._lock:
            self._trim()
            if not self._active_recording_id:
                return None
            session = self._sessions.get(self._active_recording_id)
            if not session or session.get("state") != "awaiting_approval":
                return None
            return self._public_session(session)

    def has_active_input_session(self) -> bool:
        """Whether this runtime currently owns or is about to own global input hooks."""
        with self._lock:
            self._trim()
            if not self._active_recording_id:
                return False
            session = self._sessions.get(self._active_recording_id)
            return bool(session and session.get("state") in {"countdown", "recording"})

    def has_open_session(self) -> bool:
        """허락을 기다리거나 아직 저장하지 않은 AI 녹화가 있는가. 메모리에만 있어 앱이 꺼지면 사라진다.
        손대지 않으면 session_ttl 뒤에 _trim이 버리므로 영영 True로 남지 않는다."""
        with self._lock:
            self._trim()
            return any(session.get("state") not in self.TERMINAL_RECORDING_STATES
                       for session in self._sessions.values())

    def end_active_by_user(self) -> Optional[str]:
        """사람이 F8·F10으로 AI가 요청한 녹화를 끝낸다(2026-11-26 디버깅).

        예전엔 허락한 뒤로는 AI가 stop을 부르기 전까지 끝낼 방법이 없었다 - 녹화 안내문은 'F8로 종료'라는데 F8·F10은
        사람 엔진만 봤고, 사용자가 계속 치면 15분 만료도 계속 밀렸다(AI가 대화를 끝내도 친 글자가 계속 쌓였다).
        녹화 중이면 멈춰 미리보기로 둔다(AI가 저장하려면 평소처럼 저장 단계를 거친다). 준비 중이면 버린다.
        끝낸 것: "stopped" / "cancelled" / 없으면 None."""
        with self._lock:
            session = self._sessions.get(self._active_recording_id) if self._active_recording_id else None
            if not session or session.get("_stop_in_progress"):
                return None
            if session.get("state") == "countdown":
                self._discard_unlocked(session, "discarded")
                session["error"] = "사용자가 녹화를 시작 전에 취소했습니다."
                return "cancelled"
            if session.get("state") != "recording":
                return None
            session_id = session["session_id"]
        try:
            self.stop_recording(session_id)
        except AuthoringError:
            return None
        with self._lock:
            current = self._sessions.get(session_id)
            if current is not None:
                current["stopped_by"] = "user"
        return "stopped"

    def toggle_pause_active(self) -> Optional[bool]:
        """사람이 Pause로 AI가 요청한 녹화를 잠깐 멈추거나 이어 간다(2026-11-26 디버깅). 멈췄으면 True, 이었으면 False,
        녹화 중이 아니면 None. 예전엔 Pause가 사람 엔진만 봐서, 멈춘 줄 알고 친 글자·클릭이 그대로 녹화에 남았다.
        멈춘 동안도 F8·F10·AI의 stop으로 평소처럼 끝난다(훅은 그대로)."""
        with self._lock:
            session = self._sessions.get(self._active_recording_id) if self._active_recording_id else None
            if not session or session.get("state") != "recording" or session.get("_stop_in_progress"):
                return None
            engine = session["engine"]
            if not engine.toggle_recording_pause():
                return None
            paused = bool(getattr(engine, "recording_paused", False))
            session["recording_paused"] = paused        # AI가 녹화 상태를 물으면 멈춘 줄 안다(만료 시각은 그대로)
            return paused

    def drop_recorded_hotkey(self, combo: str):
        """'키 하나 더'(ctrl+alt+키)로 멈추거나 끝낼 때 그 조합키가 AI가 요청한 녹화에 남지 않게 한다."""
        with self._lock:
            session = self._sessions.get(self._active_recording_id) if self._active_recording_id else None
            engine = session["engine"] if session and session.get("state") == "recording" else None
        if engine is not None:
            engine.drop_recorded_hotkey(combo)

    def last_recording_notice(self) -> str:
        with self._lock:
            session = self._sessions.get(self._active_recording_id) if self._active_recording_id else None
            return str((session or {}).get("notice") or "")

    def discard_active(self) -> bool:
        """🛑 모든 AI 연결 끊기 - 진행 중인 AI 녹화 요청(허락 대기·준비·녹화·저장 전 미리보기)을 버린다."""
        with self._lock:
            session = self._sessions.get(self._active_recording_id) if self._active_recording_id else None
            if not session or session.get("state") in self.TERMINAL_RECORDING_STATES:
                return False
            self._discard_unlocked(session, "discarded")
            return True

    def stop_recording(self, session_id: str) -> Dict[str, Any]:
        with self._lock:
            self._trim()
            session = self._sessions.get(session_id)
            if not session:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            if session.get("state") != "recording":
                raise AuthoringError("invalid_recording_state", "현재 녹화 중인 세션이 아닙니다.", 409)
            if session.get("_stop_in_progress"):
                raise AuthoringError(
                    "recording_stop_in_progress", "녹화를 이미 중지하고 있습니다.", 409)
            session["_stop_in_progress"] = True
            engine = session["engine"]
        try:
            count = engine.stop_recording()
            preview_steps = copy.deepcopy(getattr(engine, "_pending_record_steps", []) or [])
        except Exception as exc:
            self._cleanup_recording_engine(engine)
            with self._lock:
                current = self._sessions.get(session_id)
                if current:
                    current.pop("_stop_in_progress", None)
                    if current.get("state") == "recording":
                        current["state"] = "failed"
                        current["error"] = str(exc)
                        current["updated_at"] = self._now()
                        if self._active_recording_id == session_id:
                            self._active_recording_id = None
            raise AuthoringError(
                "recording_stop_failed", f"녹화를 중지하지 못했습니다: {exc}", 503) from exc
        preview_warning = None
        try:
            # AI에게 돌려주는 미리보기다 - 사람이 친 글자 키는 가린다(비밀번호가 한 글자씩 새던 길).
            try:
                events = engine.get_pending_record_events(redact_text=True)
            except TypeError:
                events = engine.get_pending_record_events()
        except Exception as exc:
            # 미리보기 문구 생성은 표시용이다. 입력 훅 종료와 원본 보관이 끝난 뒤
            # 이 단계만 실패했다고 사용자의 녹화 데이터를 폐기해서는 안 된다.
            preview_warning = f"미리보기 요약 실패: {exc}"
            events = []
            for index, step in enumerate(preview_steps):
                event_type = str(step.get("type") or "") if isinstance(step, dict) else ""
                raw_duration = step.get("duration_ms", 0.0) if isinstance(step, dict) else 0.0
                try:
                    duration_ms = round(float(raw_duration), 1)
                except (TypeError, ValueError, OverflowError):
                    duration_ms = 0.0
                if not math.isfinite(duration_ms):
                    duration_ms = 0.0
                events.append({
                    "index": index,
                    "type": event_type,
                    "label": f"녹화 이벤트 {index + 1} ({event_type or '알 수 없음'})",
                    "duration_ms": duration_ms,
                })
        with self._lock:
            current = self._sessions.get(session_id)
            if not current:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            current.pop("_stop_in_progress", None)
            if current.get("state") != "recording":
                result = self._public_session(current)
                discarded = True
            else:
                current["state"] = "preview"
                current["event_count"] = int(count)
                current["events"] = copy.deepcopy(events)
                current["preview_steps"] = preview_steps
                current["error"] = preview_warning
                if getattr(engine, "_record_skipped_buttons", False):
                    current["notice"] = "마우스 옆 버튼(뒤로·앞으로)은 녹화할 수 없어 제외했습니다."
                current["updated_at"] = self._now()
                result = self._public_session(current)
                discarded = False
        if discarded:
            try:
                engine.discard_recording()
            except Exception:
                pass
        return result

    @staticmethod
    def _checked_drops(session: Dict[str, Any], drop_indices: Optional[Iterable[int]]) -> List[Any]:
        requested_drops = list(drop_indices or [])
        preview_count = len(session.get("preview_steps") or [])
        invalid_drops = [
            value for value in requested_drops
            if (
                not isinstance(value, int) or isinstance(value, bool)
                or value < 0 or value >= preview_count
            )
        ]
        if invalid_drops:
            raise AuthoringError(
                "invalid_drop_indices",
                "미리보기에 없는 이벤트 번호는 제외할 수 없습니다: "
                + ", ".join(str(value) for value in invalid_drops),
            )
        return requested_drops

    @staticmethod
    def _name_recorded_action(engine: Any, action_id: str, action_name: Optional[str]) -> Any:
        if action_name is None:
            return engine.actions[action_id].get("name")
        requested = _clean_label(action_name)
        if not requested:
            raise AuthoringError("invalid_action_name", "액션 이름은 비어 있을 수 없습니다.")
        existing = {
            str(item.get("name") or "")
            for key, item in engine.actions.items() if key != action_id
        }
        final_name = requested
        suffix = 2
        while final_name in existing:
            final_name = f"{requested} ({suffix})"
            suffix += 1
        engine.actions[action_id]["name"] = final_name
        return final_name

    def review_recording(
        self,
        session_id: str,
        *,
        drop_indices: Optional[Iterable[int]] = None,
        action_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """녹화를 저장하면 매크로가 어떻게 되는지 **쓰지 않고** 미리 만든다(직접 승인 허락 창, 5차 점검 A1).

        세션의 격리 엔진은 건드리지 않는다 - 허락을 기다리는 동안 미리보기가 그대로 남아야 한다."""
        with self._lock:
            self._trim()
            session = self._sessions.get(session_id)
            if not session:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            if session.get("state") != "preview":
                raise AuthoringError("invalid_recording_state", "미리보기 상태에서만 녹화를 적용할 수 있습니다.", 409)
            drops = self._checked_drops(session, drop_indices)
            data = copy.deepcopy(session["engine"].macro_data_dict())
            steps = copy.deepcopy(session["preview_steps"])
            cycle_index = session["cycle_index"]
            expected = session["expected_fingerprint"]
            workflow_id = session["workflow_id"]
        trial = self._build_engine(data)
        trial.current_cycle_idx = cycle_index
        trial._pending_record_steps = steps
        action_id = trial.commit_recording(drop_indices=drops)
        if not action_id:
            raise AuthoringError("empty_recording", "적용할 녹화 이벤트가 없습니다.")
        final_name = self._name_recorded_action(trial, action_id, action_name)
        planned = copy.deepcopy(trial.macro_data_dict())
        review = self.workflow_store.review_data(workflow_id, planned, expected_fingerprint=expected)
        # 허락하면 **본 그대로** 저장한다. 다시 만들면 .json은 액션 번호가 새로 뽑혀 지문이 달라지고,
        # 허락 전에 돌려 본 기록이 저장본에 붙지 않는다(6차 디버깅 D3).
        with self._lock:
            if session.get("state") == "preview":
                session["_reviewed"] = {"key": (tuple(drops), action_name), "data": planned,
                                        "action_id": action_id, "action_name": final_name}
        return review

    def commit_recording(
        self,
        session_id: str,
        *,
        drop_indices: Optional[Iterable[int]] = None,
        action_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            self._trim()
            session = self._sessions.get(session_id)
            if not session:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            if session.get("state") != "preview":
                raise AuthoringError("invalid_recording_state", "미리보기 상태에서만 녹화를 적용할 수 있습니다.", 409)
            if session.get("_commit_in_progress"):
                raise AuthoringError("recording_commit_in_progress", "녹화 내용을 이미 적용하고 있습니다.", 409)
            requested_drops = self._checked_drops(session, drop_indices)
            session["_commit_in_progress"] = True
            engine = session["engine"]
            expected = session["expected_fingerprint"]
            workflow_id = session["workflow_id"]
            cycle_index = session["cycle_index"]
            before_data = copy.deepcopy(engine.macro_data_dict())
        try:
            # Refuse a stale session before mutating even its private engine. replace_data checks
            # again to close the small race between this read and its atomic write.
            current = self.workflow_store.get_data(workflow_id)
            if current["fingerprint"] != expected:
                raise WorkflowStoreError(
                    "fingerprint_conflict",
                    "녹화를 시작한 뒤 매크로가 변경되었습니다. 새 상태에서 다시 녹화하세요.",
                    409,
                )
            reviewed = session.get("_reviewed") or {}
            if reviewed.get("key") == (tuple(requested_drops), action_name):
                action_id, final_name = reviewed["action_id"], reviewed["action_name"]
                to_save = reviewed["data"]
            else:
                action_id = engine.commit_recording(drop_indices=requested_drops)
                if not action_id:
                    raise AuthoringError("empty_recording", "적용할 녹화 이벤트가 없습니다.")
                final_name = self._name_recorded_action(engine, action_id, action_name)
                to_save = engine.macro_data_dict()
            with self._lock:
                # 취소와 저장 중 먼저 이 잠금을 잡은 쪽만 효력이 있다. 취소가 먼저면
                # 격리 엔진에서 만든 액션을 실제 매크로에 절대 게시하지 않는다.
                if session.get("state") != "preview":
                    raise AuthoringError(
                        "recording_cancelled", "녹화 적용 전에 세션이 취소되었습니다.", 409)
                saved = self.workflow_store.replace_data(
                    workflow_id,
                    copy.deepcopy(to_save),
                    expected_fingerprint=expected,
                )
                session["state"] = "committed"
                session["action_id"] = action_id
                session["action_name"] = final_name
                session["fingerprint"] = saved["fingerprint"]
                session["updated_at"] = self._now()
                session["events"] = []
                session["preview_steps"] = []
                session.pop("_commit_in_progress", None)
                if self._active_recording_id == session_id:
                    self._active_recording_id = None
        except Exception:
            # Removing only the action leaves the cycle step that references it behind. Rebuild
            # the isolated engine so a later inspection cannot expose a dangling reference.
            with self._lock:
                try:
                    if session.get("state") == "preview":
                        restored = self._build_engine(before_data)
                        restored.current_cycle_idx = cycle_index
                        restored._pending_record_steps = copy.deepcopy(session["preview_steps"])
                        session["engine"] = restored
                except Exception as recovery_exc:
                    # 복구 실패가 지문 충돌 같은 원래 확정 오류를 덮으면 사용자는
                    # 무엇을 다시 읽어야 하는지 알 수 없다. 원래 오류는 그대로 올리고,
                    # 더 이상 안전하게 재확정할 수 없는 세션만 명시적으로 닫는다.
                    session["state"] = "failed"
                    session["error"] = (
                        "녹화 확정 실패 후 격리 엔진 복구에도 실패했습니다: "
                        f"{recovery_exc}"
                    )
                    session["updated_at"] = self._now()
                    if self._active_recording_id == session_id:
                        self._active_recording_id = None
                finally:
                    session.pop("_commit_in_progress", None)
            raise
        result = self._public_session(session)
        result["save"] = saved
        return result

    def _discard_unlocked(self, session: Dict[str, Any], state: str):
        engine = session.get("engine")
        # commit_recording이 격리 엔진을 수정 중이면 같은 엔진을 여기서 동시에
        # discard하지 않는다. 상태만 먼저 닫아두면 확정 쪽이 저장 직전 이를 보고 멈춘다.
        if (
            engine is not None
            and not session.get("_commit_in_progress")
            and not session.get("_stop_in_progress")
        ):
            self._cleanup_recording_engine(engine)
        session["state"] = state
        session["events"] = []
        session["preview_steps"] = []
        session.pop("_commit_in_progress", None)
        session["updated_at"] = self._now()
        if self._active_recording_id == session.get("session_id"):
            self._active_recording_id = None

    def discard_recording(self, session_id: str) -> Dict[str, Any]:
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise AuthoringError("session_not_found", "녹화 세션을 찾을 수 없습니다.", 404)
            if session.get("state") in self.TERMINAL_RECORDING_STATES:
                return self._public_session(session)
            self._discard_unlocked(session, "discarded")
            return self._public_session(session)

    @staticmethod
    def _hash_distance(first: str, second: str) -> int:
        try:
            return (int(first, 16) ^ int(second, 16)).bit_count()
        except (TypeError, ValueError):
            return 64

    def observe_screen(
        self,
        *,
        region: Optional[Iterable[int]] = None,
        max_width: int = 1280,
        previous_perceptual_hash: Optional[str] = None,
        unchanged_distance: int = 2,
        allow_active_agent_run: bool = False,
        window: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not allow_active_agent_run:
            self._assert_no_input_conflict()
        absolute_region = None
        if region is not None:
            try:
                values = list(region)
            except TypeError as exc:
                raise AuthoringError(
                    "invalid_region", "화면 영역은 left, top, right, bottom 네 값이어야 합니다.") from exc
            if len(values) != 4:
                raise AuthoringError(
                    "invalid_region", "화면 영역은 left, top, right, bottom 네 값이어야 합니다.")
            absolute_region = tuple(
                self._integer_coordinate(value, "화면 영역 좌표는 정수여야 합니다.")
                for value in values
            )
            left, top, right, bottom = absolute_region
            if right <= left or bottom <= top:
                raise AuthoringError(
                    "invalid_region", "화면 영역의 너비와 높이는 1픽셀 이상이어야 합니다.")
        try:
            image, origin = self.capture.grab_screen(absolute_region, **({"window": window} if window else {}))
        except ValueError as exc:
            # 화면 밖 영역은 screen_capture.grab_screen이 막는다(막지 않으면 PIL이
            # 조용히 검은 이미지를 준다). 여기서 AuthoringError로 바꿔야 AI가
            # 500이 아니라 "좌표가 화면 밖이다"라는 답을 받고 고칠 수 있다.
            raise AuthoringError("invalid_region", str(exc)) from exc
        original_width, original_height = image.size
        max_width = max(160, min(int(max_width), 2560))
        scale = min(1.0, max_width / max(1, original_width))
        if scale < 1.0:
            resampling = getattr(getattr(self.capture, "Image", None), "Resampling", None)
            lanczos = resampling.LANCZOS if resampling else 1
            displayed = image.resize(
                (max(1, round(original_width * scale)), max(1, round(original_height * scale))),
                lanczos,
            )
        else:
            displayed = image.copy()
        fingerprints = self.capture.image_fingerprints(displayed)
        unchanged = bool(
            previous_perceptual_hash
            and self._hash_distance(previous_perceptual_hash, fingerprints["perceptual_hash"])
            <= max(0, min(int(unchanged_distance), 16))
        )
        observation_id = str(uuid.uuid4())
        record = {
            "observation_id": observation_id,
            "origin": [int(origin[0]), int(origin[1])],
            "original_size": [original_width, original_height],
            "display_size": list(displayed.size),
            "scale": scale,
            "perceptual_hash": fingerprints["perceptual_hash"],
            "content_hash": fingerprints["content_hash"],
            "unchanged": unchanged,
            "created_at": self._now(),
            "original_image": image,
            "display_png": None if unchanged else fingerprints["png"],
        }
        with self._lock:
            self._trim()
            self._observations[observation_id] = record
            # _trim()은 새 항목을 넣기 전 크기만 본다. 이미 상한에 찬 상태에서
            # 추가하면 매번 한 장씩 초과하므로 삽입 뒤에도 가장 오래된 것을 버린다.
            while len(self._observations) > self.MAX_OBSERVATIONS:
                self._observations.popitem(last=False)
        return {
            key: copy.deepcopy(value)
            for key, value in record.items()
            if key not in {"original_image", "display_png"}
        }

    def observation_png(self, observation_id: str) -> Optional[bytes]:
        with self._lock:
            self._trim()
            observation = self._observations.get(observation_id)
            if not observation:
                raise AuthoringError("observation_not_found", "화면 관찰 결과를 찾을 수 없습니다.", 404)
            return observation.get("display_png")

    @classmethod
    def _safe_asset_name(cls, name: str) -> str:
        stem = os.path.splitext(os.path.basename(str(name or "화면 조건")))[0]
        stem = cls._ASSET_NAME_RE.sub("_", stem).strip("._") or "capture"
        return stem[:80]

    @staticmethod
    def _atomic_write_bytes(path: str, raw: bytes):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", suffix=".tmp", prefix="_agent_asset_",
                dir=os.path.dirname(path), delete=False,
            ) as file:
                file.write(raw)
                # 디스크에 밀어 넣은 뒤 바꿔치기한다. 반쪽만 남은 PNG는 '화면 인식 클릭'이
                # 영영 못 맞추는 조건이 된다 - 사용자에게는 "갑자기 버튼을 못 찾는다"로만 보인다.
                file.flush()
                os.fsync(file.fileno())
                temp_path = file.name
            os.replace(temp_path, path)
            temp_path = None
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    def capture_asset(
        self, observation_id: str, bbox: Iterable[float], *, name: str = "화면 조건",
    ) -> Dict[str, Any]:
        with self._lock:
            self._trim()
            observation = self._observations.get(observation_id)
            if not observation:
                raise AuthoringError("observation_not_found", "화면 관찰 결과를 찾을 수 없습니다.", 404)
            values = list(bbox)
            if len(values) != 4:
                raise AuthoringError("invalid_bbox", "자르기 영역은 x1, y1, x2, y2 네 값이어야 합니다.")
            display_width, display_height = observation["display_size"]
            left, top, right, bottom = (float(value) for value in values)
            if not (0 <= left < right <= display_width and 0 <= top < bottom <= display_height):
                raise AuthoringError("invalid_bbox", "자르기 영역이 관찰 이미지 범위를 벗어났습니다.")
            scale = observation["scale"] or 1.0
            original_size = (
                observation.get("original_size")
                or getattr(observation["original_image"], "size", None)
                or [round(display_width / scale), round(display_height / scale)]
            )
            original_width, original_height = original_size
            # 축소 높이를 반올림한 값을 원본 좌표로 되돌리면 우측·하단이 원본보다
            # 한 픽셀 커질 수 있다. PIL crop의 검은 패딩을 조건 이미지에 넣지 않는다.
            original_box = (
                max(0, min(original_width, int(round(left / scale)))),
                max(0, min(original_height, int(round(top / scale)))),
                max(0, min(original_width, int(round(right / scale)))),
                max(0, min(original_height, int(round(bottom / scale)))),
            )
            if original_box[2] <= original_box[0] or original_box[3] <= original_box[1]:
                raise AuthoringError(
                    "invalid_bbox",
                    "자르기 영역은 원본 이미지에서 너비와 높이가 1픽셀 이상이어야 합니다.",
                )
            cropped = observation["original_image"].crop(original_box)
            origin_x, origin_y = observation["origin"]
            current_screen_region = [
                origin_x + original_box[0], origin_y + original_box[1],
                origin_x + original_box[2], origin_y + original_box[3],
            ]
        fingerprints = self.capture.image_fingerprints(cropped)

        def reused(existing):
            result = {key: value for key, value in existing.items() if key != "base64"}
            # 같은 이미지 조각이어도 화면에서 자른 위치는 매번 다를 수 있다.
            result["screen_region"] = list(current_screen_region)
            result["deduplicated"] = True
            return result

        with self._lock:
            for existing_id, existing in list(self._assets.items()):
                if existing["content_hash"] == fingerprints["content_hash"]:
                    existing["created_at"] = self._now()
                    self._assets.pop(existing_id, None)
                    self._assets[existing_id] = existing
                    return reused(existing)
        asset_id = str(uuid.uuid4())
        filename = f"{self._safe_asset_name(name)}_{fingerprints['content_hash'][:10]}.png"
        path = os.path.join(self.assets_dir, filename)
        self._atomic_write_bytes(path, fingerprints["png"])
        record = {
            "asset_id": asset_id,
            "filename": filename,
            "content_hash": fingerprints["content_hash"],
            "perceptual_hash": fingerprints["perceptual_hash"],
            "size": list(cropped.size),
            "screen_region": list(current_screen_region),
            "base64": base64.b64encode(fingerprints["png"]).decode("ascii"),
            "created_at": self._now(),
        }
        with self._lock:
            # 파일을 쓰는 동안 다른 요청이 같은 이미지를 먼저 등록했을 수 있다.
            for existing_id, existing in list(self._assets.items()):
                if existing["content_hash"] == fingerprints["content_hash"]:
                    if existing.get("filename") != filename:
                        try:
                            os.remove(path)
                        except OSError:
                            pass
                    existing["created_at"] = self._now()
                    self._assets.pop(existing_id, None)
                    self._assets[existing_id] = existing
                    return reused(existing)
            self._assets[asset_id] = record
            while len(self._assets) > self.MAX_ASSETS:
                self._assets.pop(next(iter(self._assets)), None)
        return {key: value for key, value in record.items() if key != "base64"} | {"deduplicated": False}

    @staticmethod
    def _unique_condition_name(conditions: list, requested: str) -> str:
        base = _clean_label(requested) or "조건"
        used = {str(item.get("name") or "") for item in conditions}
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base} ({suffix})"
            suffix += 1
        return candidate

    def create_condition(self, workflow_id: str, **options: Any) -> Dict[str, Any]:
        return self.publish_condition(self.plan_condition(workflow_id, **options))

    def publish_condition(self, plan: Dict[str, Any]) -> Dict[str, Any]:
        saved = self.workflow_store.replace_data(
            plan["workflow_id"], plan["data"], expected_fingerprint=plan["expected_fingerprint"])
        return {**plan["result"], "fingerprint": saved["fingerprint"], "warnings": saved["warnings"]}

    def plan_condition(
        self,
        workflow_id: str,
        *,
        expected_fingerprint: str,
        name: str,
        condition_type: str,
        asset_ids: Optional[Iterable[str]] = None,
        texts: Optional[Iterable[str]] = None,
        search_regions: Optional[Iterable[Iterable[int]]] = None,
        match_mode: str = "any",
        threshold: float = 0.8,
        trigger_mode: str = "always",
        poll_interval: Optional[float] = None,
        variable_name: Optional[str] = None,
        variable_operator: str = "==",
        variable_value: float = 0.0,
        time_mode: str = "once",
        scheduled_date: Optional[str] = None,
        scheduled_time: Optional[str] = None,
        weekdays: Optional[Iterable[Any]] = None,
        attach_to: str = "none",
        cycle: Any = 0,
        is_background: bool = False,
        after_trigger: str = "resume",
        timeout: float = 0.0,
        not_detected_action: str = "skip",
    ) -> Dict[str, Any]:
        snapshot = self.workflow_store.get_data(workflow_id)
        if snapshot["fingerprint"] != expected_fingerprint:
            raise WorkflowStoreError(
                "workflow_conflict", "매크로가 조회 후 변경되었습니다. 다시 읽고 수정해 주세요.", 409)
        data = copy.deepcopy(snapshot["data"])
        conditions = data.setdefault("conditions", [])
        final_name = self._unique_condition_name(conditions, name)
        condition_type = str(condition_type or "").lower()
        condition: Dict[str, Any] = {
            "name": final_name,
            "cond_type": condition_type,
            "trigger_mode": trigger_mode,
        }
        regions = []
        for raw_region in search_regions or []:
            try:
                region = list(raw_region)
            except TypeError as exc:
                raise AuthoringError(
                    "invalid_region", "검색 영역은 left, top, right, bottom 네 값이어야 합니다.") from exc
            if len(region) != 4:
                raise AuthoringError(
                    "invalid_region", "검색 영역은 left, top, right, bottom 네 값이어야 합니다.")
            left, top, right, bottom = (
                self._integer_coordinate(value) for value in region
            )
            if right <= left or bottom <= top:
                raise AuthoringError("invalid_region", "검색 영역의 너비와 높이는 1픽셀 이상이어야 합니다.")
            regions.append([left, top, right, bottom])
        if regions:
            condition["search_regions"] = regions
        if trigger_mode not in {"always", "appear", "disappear"}:
            raise AuthoringError("invalid_trigger_mode", "지원하지 않는 조건 감지 방식입니다.")
        if poll_interval is not None:
            condition["poll_interval"] = self._bounded_number(
                poll_interval, code="invalid_poll_interval",
                message="조건 확인 주기는 0.05초 이상의 유한한 숫자여야 합니다.",
                minimum=0.05,
            )
            condition["poll_interval_unit"] = "s"
        if condition_type in {"image", "text"} and match_mode not in {"any", "all"}:
            raise AuthoringError("invalid_match_mode", "일치 방식은 any 또는 all이어야 합니다.")
        if condition_type == "image":
            images = []
            with self._lock:
                self._trim()
                for asset_id in asset_ids or []:
                    asset = self._assets.get(str(asset_id))
                    if not asset:
                        raise AuthoringError("asset_not_found", f"캡처 자산을 찾을 수 없습니다: {asset_id}", 404)
                    images.append(asset["base64"])
            if not images:
                raise AuthoringError("image_required", "이미지 조건에는 한 개 이상의 캡처 자산이 필요합니다.")
            resolved_threshold = self._bounded_number(
                threshold, code="invalid_threshold",
                message="이미지 유사도는 0.1~1 사이의 유한한 숫자여야 합니다.",
                minimum=0.1, maximum=1.0,
            )
            condition.update({
                "images": images,
                "match_mode": match_mode,
                "threshold": resolved_threshold,
            })
            # 이 PC에서 방금 잡은 그림이다 - 그때 화면 배율을 적어 둔다(배율이 다른 PC에서 크기를 맞춰 찾는다, 3차 점검 F6).
            try:
                import window_utils
                scale = window_utils.scale_percent_for_regions(condition.get("search_regions"))
            except Exception:
                scale = None
            if scale:
                condition["capture_scale"] = scale
        elif condition_type == "text":
            targets = [str(value).strip() for value in (texts or []) if str(value).strip()]
            if not targets:
                raise AuthoringError("text_required", "텍스트 조건에는 찾을 문자가 필요합니다.")
            condition.update({
                "texts": targets,
                "match_mode": match_mode,
                "text_match": "word",      # 새로 만드는 글자 조건은 낱말 시작부터(4차 점검 A3)
            })
        elif condition_type == "variable":
            if variable_operator not in {"==", ">=", "<=", ">", "<"}:
                raise AuthoringError("invalid_operator", "지원하지 않는 변수 비교 연산자입니다.")
            resolved_variable = str(variable_name or "").strip()
            if resolved_variable not in (data.get("variables") or {}):
                raise AuthoringError(
                    "variable_not_found", f"매크로에 없는 변수입니다: {resolved_variable}")
            if isinstance(variable_value, bool):
                raise AuthoringError(
                    "invalid_variable_value", "변수 조건의 비교값은 유한한 숫자여야 합니다.")
            try:
                resolved_value = float(variable_value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise AuthoringError(
                    "invalid_variable_value", "변수 조건의 비교값은 유한한 숫자여야 합니다.") from exc
            if not math.isfinite(resolved_value):
                raise AuthoringError(
                    "invalid_variable_value", "변수 조건의 비교값은 유한한 숫자여야 합니다.")
            condition.update({
                "var_name": resolved_variable,
                "var_operator": variable_operator,
                "var_value": resolved_value,
            })
        elif condition_type == "time":
            resolved_mode = str(time_mode or "once").lower()
            resolved_time = str(scheduled_time or "").strip()
            if resolved_mode not in {"once", "daily"}:
                raise AuthoringError("invalid_time_mode", "시간 조건은 once 또는 daily여야 합니다.")
            if not self._valid_clock(resolved_time):
                raise AuthoringError(
                    "invalid_scheduled_time", "시간 조건에는 00:00:00~23:59:59 범위의 시각이 필요합니다.")
            if resolved_mode == "once" and not self._valid_date(scheduled_date):
                raise AuthoringError(
                    "invalid_scheduled_date", "once 시간 조건에는 유효한 YYYY-MM-DD 날짜가 필요합니다.")
            condition.update({
                "time_mode": resolved_mode,
                "scheduled_date": scheduled_date if resolved_mode == "once" else None,
                "scheduled_time": resolved_time,
            })
            if resolved_mode == "daily" and weekdays:
                from macro_core import parse_weekdays
                try:
                    days = parse_weekdays(list(weekdays))
                except ValueError as exc:
                    raise AuthoringError("invalid_weekdays", f"요일: {exc} (0=월~6=일)")
                if days:
                    condition["weekdays"] = days    # 없으면 매일
        else:
            raise AuthoringError(
                "unsupported_condition", "AI 제작 도구는 image, text, variable, time 조건을 지원합니다.")
        attach_to = str(attach_to or "none").lower()
        allowed_directives = {
            "resume", "stop", "restart", "stop_after_action",
            "stop_after_cycle", "break_cycle",
        }
        if after_trigger not in allowed_directives:
            raise AuthoringError("invalid_after_trigger", "지원하지 않는 감지 후 동작입니다.")
        if not_detected_action not in allowed_directives | {"skip"}:
            raise AuthoringError("invalid_not_detected_action", "지원하지 않는 미감지 동작입니다.")
        if attach_to not in {"none", "cycle", "global"}:
            raise AuthoringError("invalid_attach_target", "attach_to는 none, cycle, global 중 하나여야 합니다.")
        if (attach_to == "global" and not is_background
                and "break_cycle" in (after_trigger, not_detected_action)):
            # 전체 실행의 대기 자리에는 돌고 있는 사이클이 없다 - 화면·서버(update_global_sequence)와 같은 규칙.
            raise AuthoringError(
                "invalid_after_trigger",
                "'이 사이클 중단'(break_cycle)은 전체 실행의 대기(포그라운드) 트리거에서 사용할 수 없습니다.")
        resolved_timeout = 0.0
        if attach_to in {"cycle", "global"}:
            resolved_timeout = self._bounded_number(
                timeout, code="invalid_timeout",
                message="조건 제한 시간은 0 이상의 유한한 숫자여야 합니다.",
                minimum=0.0,
            )

        condition_index = len(conditions)
        conditions.append(condition)
        if attach_to == "cycle":
            cycle_index = self._cycle_index(data, cycle)
            data["cycles"][cycle_index].setdefault("actions", []).append({
                "type": "trigger",
                "cond_index": condition_index,
                "trigger_mode": trigger_mode,
                "after_trigger": after_trigger,
                "timeout": resolved_timeout,
                "timeout_unit": "s",
                "not_detected_action": not_detected_action,
            })
        elif attach_to == "global":
            data.setdefault("global_sequence", []).append({
                "type": "trigger",
                "condition_index": condition_index,
                "is_background": bool(is_background),
                # This authoring path creates a blocking condition checkpoint, not a trigger
                # target. MacroEngine defaults a missing target_type to cycle 0, which would run
                # the first cycle again as soon as the condition became true.
                "target_type": "none",
                "target_index": 0,
                "trigger_mode": trigger_mode,
                "after_trigger": after_trigger,
                "timeout": resolved_timeout,
                "timeout_unit": "s",
                "not_detected_action": not_detected_action,
            })
        return {
            "workflow_id": workflow_id,
            "expected_fingerprint": expected_fingerprint,
            "data": data,
            "result": {
                "status": "created",
                "condition_index": condition_index,
                "condition_name": final_name,
                "condition_type": condition_type,
                "attached_to": attach_to,
            },
        }

    def test_condition(
        self, workflow_id: str, condition_name: str,
    ) -> Dict[str, Any]:
        snapshot = self.workflow_store.get_data(workflow_id)
        matching = [
            item for item in snapshot["data"].get("conditions", [])
            if str(item.get("name") or "") == str(condition_name)
        ]
        if not matching:
            raise AuthoringError("condition_not_found", f"조건을 찾을 수 없습니다: {condition_name}", 404)
        if len(matching) > 1:
            raise AuthoringError("condition_ambiguous", f"같은 이름의 조건이 여러 개입니다: {condition_name}", 409)
        if matching[0].get("cond_type") in {"agent", "signal"}:
            raise AuthoringError("condition_not_local", "agent와 signal 조건은 로컬 화면 검사로 테스트할 수 없습니다.")
        engine = self._build_engine(snapshot["data"])
        started = time.monotonic()
        try:
            result = engine.verify_conditions([condition_name])
        except Exception as exc:
            raise AuthoringError("condition_test_failed", f"조건 테스트에 실패했습니다: {exc}") from exc
        return {
            "status": "tested",
            "workflow_id": snapshot["id"],
            "fingerprint": snapshot["fingerprint"],
            "condition_name": condition_name,
            "detected": bool(result.get("passed")),
            "details": result.get("conditions") or [],
            "elapsed_seconds": round(time.monotonic() - started, 3),
        }
