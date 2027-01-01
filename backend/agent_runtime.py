# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Isolated macro runs for AI-agent callers.

The desktop editor owns the main ``MacroEngine`` instance.  An agent run must not load a
different save file into that instance: doing so would silently replace unsaved work in the
editor.  This module therefore snapshots the requested macro into a separate engine and keeps a
small, structured run history that REST/MCP callers can poll.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import window_utils
import re
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from typing import Any, Callable, Dict, Optional

import judgment
import workflow_inputs

TERMINAL_STATUSES = frozenset({
    "completed", "succeeded", "verification_failed", "completed_unverified",
    "failed", "stopped",
})
RETURNABLE_STATUSES = TERMINAL_STATUSES | frozenset({"attention_required"})
_NON_MACRO_JSON = frozenset({
    "app_settings.json", "notify_config.json", "recent_files.json",
})
_INPUT_REF_RE = re.compile(r"\$\{([^{}]+)\}")
# 리허설 줄의 글자 키 하나. Ctrl+C 같은 단축키는 무엇을 하는 줄인지 알아야 해서 그대로 둔다.
_TYPED_KEY_LINE = re.compile(r"(키보드 입력: (?:(?:left |right )?shift\+)*).(?=\s|$)")


def _hide_typed_key(match):
    return "".join((match.group(1), "(텍스트 - 가림)"))


def _strings_in(value):
    """값 안의 글자들(사전·목록 안까지)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings_in(item)


def _step_is_enabled(step):
    """macro_core의 판단을 그대로 쓴다. 늦게 불러오는 이유는 _script_format과 같다 -
    작은 MCP/CLI 표면과 격리된 시험이 윈도우 입력 후크까지 끌어오지 않게 하려는 것이다."""
    from macro_core import step_is_enabled
    return step_is_enabled(step)


class AgentRuntimeError(RuntimeError):
    """A caller-facing error with a stable machine-readable code."""

    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class AgentRuntime:
    """Runs one isolated agent macro at a time and retains recent run summaries."""

    # 앱 엔진이 '비켜 주는 감시'를 돌리고 있으면 일시정지시키고 True(4차 점검 D1) - 서버가 넣는다.
    yield_gate = None
    # AI 브라우저 작업(hybrid)이 진행 중이면 그 까닭을, 아니면 None을 돌려주는 함수 - 서버가 넣는다(2026-11-27 디버깅).
    # 단축키·로그인 뒤 예약·▶ 시작은 저마다 보던 것을 AI·허락 전 시험 실행은 안 봐서, 같은 Edge 저장소와
    # 화면을 두 쪽이 함께 썼다. 엔진 사본 실행은 모두 여기를 지나므로 마지막 관문에서 한 번 막는다.
    browser_session_gate = None
    preview_gate = None  # 감시를 양보시키기 전에 확인

    def __init__(
        self,
        saves_dir: str,
        script_assets_dir: str,
        *,
        engine_factory: Optional[Callable[..., Any]] = None,
        lifecycle_callback: Optional[Callable[[str, Dict[str, Any]], None]] = None,
        history_limit: int = 50,
    ):
        self.saves_dir = os.path.abspath(saves_dir)
        self.script_assets_dir = os.path.abspath(script_assets_dir)
        if engine_factory is None:
            # Keep this module importable by the lightweight CLI/test path without importing
            # PyAutoGUI and Windows hooks. The desktop server already has those dependencies.
            from macro_core import MacroEngine
            engine_factory = MacroEngine
        self.engine_factory = engine_factory
        self.lifecycle_callback = lifecycle_callback
        # 서버가 채워준다(backend/server.py). CLI/테스트 경로에서는 비어 있고, 그러면
        # AI 실행의 실패 패키지만 안 만들어질 뿐 실행 자체는 그대로 돈다.
        self.failure_callback = None
        self.secret_resolver = None
        # 🔐 밖으로 나가는 실행 기록을 가리는 함수(서버가 scrub_secrets를 채운다). AI의 결과 읽기·진행 중
        # 실행·생명주기 알림이 모두 _public을 지난다. 비어 있으면 secret_resolver도 엔진에 주지 않는다 -
        # 자격증명을 풀 수 있는데 가릴 수 없는 상태를 만들지 않는다(라운드 5).
        self.scrub = None
        self.secret_gap = None      # 보안 키를 가릴 수 없는 까닭(credentials.scrub_gap) - 있으면 연결된 AI 대신 사용자에게 묻는다
        self.desktop_notify = None      # 💻 PC 화면 알림 - 서버가 넣는다(_show_desktop_notification, 띄우기 전에 가린다)
        self.action_time_note = None    # 액션이 실제로 걸린 시간 - 서버가 넣는다(action_times.note, 화면의 '소요 시간')
        self.remote_alert = None        # 📱 휴대폰 알림 - 서버가 넣는다(_send_notify_alert: 가리기·밖으로 보낸 기록 포함)
        self.notify_config = None       # 알림 설정 읽기(_load_notify_config) - 변수 멈춤 감시가 쓴다
        # 🤖 AI 판단의 '사람' 판단 실행기(backend.judgment_desk). 서버가 채운다. 비어 있으면 AI 실행의
        # 판단은 연결된 AI(MCP 체크포인트)에게만 물을 수 있다.
        self.judgment_desk = None
        # 창 없는 터미널 AI 판단 실행기(backend/headless_judge.HeadlessJudge). 서버가 채운다.
        self.headless_judge = None
        # 지금 Ornel에 연결된 AI가 있는가(서버가 채운다). AI 실행 엔진도 사람 실행 엔진과 같은 이 함수로
        # connected_agent 판단 실행기를 쓸 수 있는지 정한다. 비어 있으면 창구가 붙은 것으로 충분하다.
        self.agent_presence = None
        # 사람이 시작한 실행(기본 엔진)이 connected_agent에게 낸 판단. run_id -> 그 엔진.
        # 기록은 self._runs에 함께 두어 get_run·observe_checkpoint·submit_decision이 같은 길로 다룬다.
        # AI 실행 슬롯(_active_run_id)과는 섞지 않는다 - 사람 ▶ 시작을 막는 판정이 이것을 보면 안 된다.
        self._external: Dict[str, Any] = {}
        # 저장된 매크로의 실행 입력 이름(카탈로그 input_schema)을 알려 주는 함수. 서버가 채운다.
        # 구성 점검이 그 `${입력}`을 "아무도 안 채우는 변수"로 잘못 알리지 않게 하는 데만 쓴다.
        self.workflow_input_names = None
        # 🔐 자격증명에 등록된 이름 목록을 돌려주는 함수(값은 안 준다). 서버가 채운다.
        self.secret_names = None
        # 그중 이 PC에서 풀 수 없는 이름들(다른 PC·계정에서 저장). 서버가 채운다.
        self.secret_locked_names = None
        # 🪟 앱 안 브라우저와 리허설 설정. 서버가 채워 준다(없으면 backend="app" 단계만 실패한다).
        self.app_browser = None
        self.rehearsal_browser_mode_getter = None
        self.rehearsal_web_in_app_getter = None     # 앱 설정 '다른 브라우저 방식도 Ornel 브라우저로 리허설'(기본 켜짐)
        self.judgment_record_callback = None        # AI 판단 기록(backend/judgment_history.py) - AI가 시킨 실행의 판단도 남긴다
        # 🧮 AI 질문 상한(backend/ai_call_budget.py) - 서버가 채운다. 엔진 사본도 사람 실행과 같은 하루 몫을 쓴다.
        self.ai_call_limits = None
        self.ai_call_budget = None
        # 🤖 AI 실행 중 상태 바(4차 점검 B2). 서버가 {"show", "hide", "avoid"} 함수와 진행을 상태 바로 보낼 함수를 채운다.
        # 비어 있으면(시험·명령줄) 예전처럼 상태 바 없이 돈다.
        self.overlay_callbacks = None
        self.progress_broadcast = None
        self.behavior_notice_seen = None     # 📰 바뀐 규칙을 매크로마다 한 번 알렸나(4차 점검 F2) - 서버가 채운다
        self.history_limit = max(1, int(history_limit))
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._runs: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._active_run_id: Optional[str] = None
        self._active_engine: Optional[Any] = None

    def set_lifecycle_callback(self, callback):
        self.lifecycle_callback = callback

    @staticmethod
    def _is_macro_data(data: Any) -> bool:
        if not (
            isinstance(data, dict)
            and isinstance(data.get("actions"), dict)
            and isinstance(data.get("cycles"), list)
            and isinstance(data.get("conditions", []), list)
            and isinstance(data.get("variables", {}), dict)
        ):
            return False
        if any(not isinstance(action, dict) for action in data["actions"].values()):
            return False
        if any(not isinstance(cycle, dict) for cycle in data["cycles"]):
            return False
        if any(not isinstance(condition, dict) for condition in data.get("conditions", [])):
            return False
        return True

    @staticmethod
    def _script_format():
        # script_format imports macro_core for shared unit conversion. Delay it so the tiny
        # MCP/CLI surface and isolated tests do not load Windows input hooks unnecessarily.
        import script_format
        return script_format

    def _read_macro_target(self, filename: str) -> tuple[Dict[str, Any], str]:
        """Read one immutable file payload and derive both data and its fingerprint from it.

        Reading the parsed data and hashing the path in two separate operations leaves a race:
        an atomic save can replace the file between them.  The caller would then execute the old
        body while presenting the new fingerprint as the approved target.
        """
        safe_name = os.path.basename((filename or "").strip())
        if not safe_name or safe_name != filename:
            raise AgentRuntimeError("invalid_macro", "매크로 이름에는 파일명만 사용할 수 있습니다.")
        path = os.path.join(self.saves_dir, safe_name)
        if not os.path.isfile(path):
            raise AgentRuntimeError("macro_not_found", f"매크로를 찾을 수 없습니다: {safe_name}", 404)
        try:
            with open(path, "rb") as file:
                raw = file.read()
            text = raw.decode("utf-8-sig")      # 메모장·PowerShell 5가 붙이는 BOM도 받는다(6차 디버깅 D5)
            if safe_name.lower().endswith(".ams"):
                data = self._script_format().parse_script(
                    text, assets_dir=self.script_assets_dir)
            elif safe_name.lower().endswith(".json"):
                data = json.loads(text)
            else:
                raise AgentRuntimeError("unsupported_macro", "실행 가능한 형식은 .json 또는 .ams입니다.")
        except AgentRuntimeError:
            raise
        except Exception as exc:
            raise AgentRuntimeError("invalid_macro", f"매크로를 읽을 수 없습니다: {exc}") from exc
        if not self._is_macro_data(data):
            raise AgentRuntimeError("invalid_macro", f"RUNNIVE 매크로 파일이 아닙니다: {safe_name}")
        return data, hashlib.sha256(raw).hexdigest()

    def _read_macro_file(self, filename: str) -> Dict[str, Any]:
        return self._read_macro_target(filename)[0]

    def _workflow_fingerprint(self, macro_id: str, current_engine, data: Dict[str, Any]) -> str:
        if macro_id == "current":
            value = getattr(current_engine, "macro_fingerprint", lambda: None)()
            if value:
                return str(value)
        else:
            path = os.path.join(self.saves_dir, os.path.basename(macro_id))
            try:
                with open(path, "rb") as file:
                    return hashlib.sha256(file.read()).hexdigest()
            except OSError:
                pass
        blob = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()

    def _canonical_macro(self, macro_id):
        """디스크의 진짜 이름으로('T.AMS' → 't.ams', 뒤 공백 없이). 허락·확인 기록이 이름 표기마다 갈라지지 않게(6차 디버깅 D1)."""
        name = macro_id.strip() if isinstance(macro_id, str) else macro_id
        if name == "current":
            return name             # 뒤 공백이 붙은 'current '도 편집기에 열린 매크로다(_load_requested_target)
        if not name or not isinstance(name, str) or os.path.basename(name) != name:
            return macro_id
        if not os.path.isfile(os.path.join(self.saves_dir, name)):
            return macro_id
        return window_utils.real_file_name(self.saves_dir, name)

    def describe_run_target(self, macro_id: str, current_engine) -> Dict[str, Any]:
        """실행하지 않고 "무엇이 돌아갈지"만 미리 읽는다.

        연결된 AI가 처음 돌리는 매크로를 사람에게 보여주고 허락을 받기 위한 것이다
        (backend/agent_run_approvals.py). 지문은 실행 지표가 쓰는 것과 **같은 값**이라야
        허락과 실행이 같은 내용을 가리킨다."""
        macro_id = self._canonical_macro(macro_id)
        with self._lock:
            data, fingerprint = self._load_requested_target(
                macro_id or "current", current_engine)
            return {
                "macro": macro_id or "current",
                "fingerprint": fingerprint,
                "data": data,
            }

    @staticmethod
    def _compact_macro_info(macro_id: str, data: Dict[str, Any], *, runtime_inputs=None,
                            known_secrets=None, locked_secrets=None, **extra) -> Dict[str, Any]:
        conditions = data.get("conditions") or []
        variables = data.get("variables") or {}
        actions = data.get("actions") or {}
        signals = sorted({
            str(item.get("signal_name"))
            for item in conditions
            if item.get("cond_type") == "signal" and item.get("signal_name")
        })
        cycles = data.get("cycles") or []
        sequence = data.get("global_sequence") or data.get("global_cycles") or []
        if not sequence and str(data.get("global_cycle_order") or "").strip():
            sequence = [part for part in str(data.get("global_cycle_order")).split("-") if part.strip()]

        def valid_index(value, size):
            try:
                index = int(value)
            except (TypeError, ValueError, OverflowError):
                return None
            if (isinstance(value, bool)
                    or (isinstance(value, float) and value != index)
                    or not 0 <= index < size):
                return None
            return index

        def cycle_has_executable_step(cycle_index):
            index = valid_index(cycle_index, len(cycles))
            if index is None or not isinstance(cycles[index], dict):
                return False
            for step in cycles[index].get("actions") or []:
                # 끈 스텝인지는 엔진과 **같은 잣대**로 본다. 여기만 `is False`로 보면
                # `"enabled": "false"`인 매크로를 두고 한쪽은 "실행할 것이 있다",
                # 다른 쪽은 "없다"로 갈린다(macro_core.step_is_enabled 주석 참고).
                if not isinstance(step, dict) or not _step_is_enabled(step):
                    continue
                step_type = step.get("type")
                if step_type in ("trigger_end", "record_group_start", "record_group_end"):
                    continue
                # variable_edit와 trigger는 actions 사전을 거치지 않는 인라인 단계지만,
                # 이름·조건 참조가 깨졌으면 엔진도 경고하거나 그대로 반환할 뿐이다.
                if step_type == "trigger":
                    if valid_index(step.get("cond_index"), len(conditions)) is not None:
                        return True
                    continue
                if step_type == "variable_edit":
                    if str(step.get("var_edit_name") or "").strip():
                        return True
                    continue
                if step.get("action_id") in actions:
                    return True
            return False

        def sequence_item_is_executable(item):
            if isinstance(item, str):
                # global_cycle_order는 사람이 보는 1부터 시작하는 번호다.
                try:
                    return cycle_has_executable_step(int(item.strip()) - 1)
                except (TypeError, ValueError, OverflowError):
                    return False
            if not isinstance(item, dict):
                return False
            item_type = item.get("type", "cycle")
            if item_type == "trigger":
                return valid_index(item.get("condition_index"), len(conditions)) is not None
            if item_type == "cycle":
                return cycle_has_executable_step(item.get("cycle_index", 0))
            return False

        # 전역 actions 사전에 항목이 있다는 사실만으로는 실행할 수 없다. 실행 순서에서
        # 실제로 도달 가능한 사이클 단계나 조건 트리거가 하나는 있어야 한다.
        runnable = any(sequence_item_is_executable(item) for item in sequence)
        info = {
            "id": macro_id,
            "label": "현재 편집 중인 매크로" if macro_id == "current" else os.path.splitext(macro_id)[0],
            "format": "current" if macro_id == "current" else os.path.splitext(macro_id)[1].lstrip(".").lower(),
            "runnable": runnable,
            "action_count": len(actions),
            "cycle_count": len(cycles),
            "cycle_names": [c.get("name", f"사이클 {i + 1}") for i, c in enumerate(cycles)],
            "condition_count": len(conditions),
            "variable_names": sorted(str(name) for name in variables),
            "signal_names": signals,
            "sequence_step_count": len(sequence),
            "warnings": [],
        }
        try:
            info["warnings"] = AgentRuntime._script_format().check_state(
                data, runtime_inputs=runtime_inputs, known_secrets=known_secrets,
                locked_secrets=locked_secrets)
        except ImportError:
            # Metadata remains useful in a lightweight environment that only has JSON support.
            # The real desktop build always has macro_core and therefore performs this check.
            pass
        except Exception as exc:
            info["warnings"] = [f"구성 점검 실패: {exc}"]
        info.update(extra)
        return info

    @staticmethod
    def _snapshot_current(current_engine) -> Dict[str, Any]:
        lock = getattr(current_engine, "lock", None)
        if lock is None:
            return copy.deepcopy(current_engine.macro_data_dict())
        with lock:
            return copy.deepcopy(current_engine.macro_data_dict())

    def _runtime_input_names(self, macro_id: str):
        """저장된 매크로의 실행 입력 이름. 알려 줄 함수가 없거나 실패하면 없는 것으로 본다
        (그러면 점검은 예전과 같다 - 입력을 몰라서 경고가 남는 쪽이 조용히 빠지는 쪽보다 낫다)."""
        if self.workflow_input_names is None:
            return None
        try:
            return list(self.workflow_input_names(macro_id) or [])
        except Exception:
            return None

    def _known_secret_names(self):
        """🔐 자격증명에 등록된 이름들. 모르면 None(점검이 추측하지 않는다)."""
        if self.secret_names is None:
            return None
        try:
            return [str(name) for name in (self.secret_names() or [])]
        except Exception:
            return None

    def _locked_secret_names(self):
        if self.secret_locked_names is None:
            return None
        try:
            return [str(name) for name in (self.secret_locked_names() or [])]
        except Exception:
            return None

    def list_macros(self, current_engine) -> list[Dict[str, Any]]:
        """Return compact metadata only; agents should not spend context on full macro bodies."""
        items = []
        known_secrets = self._known_secret_names()
        locked_secrets = self._locked_secret_names()
        if current_engine is not None:
            try:
                current, current_fingerprint = self._snapshot_current_target(current_engine)
                items.append(self._compact_macro_info(
                    "current", current,
                    known_secrets=known_secrets,
                    locked_secrets=locked_secrets,
                    fingerprint=current_fingerprint,
                    is_dirty=bool(current_engine.is_dirty()),
                ))
            except Exception as exc:
                items.append({"id": "current", "label": "현재 편집 중인 매크로",
                              "runnable": False, "error": str(exc)})

        try:
            names = os.listdir(self.saves_dir)
        except OSError:
            names = []
        dated_names = []
        for name in names:
            try:
                modified_at = os.path.getmtime(os.path.join(self.saves_dir, name))
            except OSError:
                # Atomic saves and cleanup can remove one temporary file between listdir and
                # getmtime. One disappearing entry must not hide every otherwise valid macro.
                continue
            dated_names.append((modified_at, name))
        for modified_at, name in sorted(dated_names, reverse=True):
            lower = name.lower()
            if name.startswith("_") or lower in _NON_MACRO_JSON:
                continue
            if not lower.endswith((".json", ".ams")):
                continue
            try:
                data, fingerprint = self._read_macro_target(name)
                items.append(self._compact_macro_info(
                    name, data,
                    runtime_inputs=self._runtime_input_names(name),
                    known_secrets=known_secrets,
                    locked_secrets=locked_secrets,
                    fingerprint=fingerprint,
                    modified_at=modified_at))
            except AgentRuntimeError as exc:
                # A broken user macro should remain discoverable so the agent can explain why it
                # cannot run, while app settings/internal files stay filtered above.
                items.append({"id": name, "label": os.path.splitext(name)[0],
                              "runnable": False, "error": exc.message})
        return items

    def _load_requested_data(self, macro_id: str, current_engine) -> Dict[str, Any]:
        return self._load_requested_target(macro_id, current_engine)[0]

    def _load_requested_target(
        self, macro_id: str, current_engine,
    ) -> tuple[Dict[str, Any], str]:
        macro_id = (macro_id or "current").strip()
        if macro_id == "current":
            if current_engine is None:
                raise AgentRuntimeError("not_ready", "RUNNIVE 편집 엔진이 아직 준비되지 않았습니다.", 503)
            return self._snapshot_current_target(current_engine)
        return self._read_macro_target(macro_id)

    @staticmethod
    def _snapshot_current_target(current_engine) -> tuple[Dict[str, Any], str]:
        """Take the editor body and its native fingerprint under the same editor lock."""

        def snapshot_unlocked():
            data = copy.deepcopy(current_engine.macro_data_dict())
            value = getattr(current_engine, "macro_fingerprint", lambda: None)()
            if value:
                return data, str(value)
            blob = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
            return data, hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()

        lock = getattr(current_engine, "lock", None)
        if lock is None:
            return snapshot_unlocked()
        with lock:
            return snapshot_unlocked()

    @staticmethod
    def _declared_run_inputs(data: Dict[str, Any], supplied: Dict[str, Any], mode: str):
        """선언이 있으면 (확정한 값, 비밀 입력 이름들). 없으면 받은 값 그대로와 빈 목록(옛 동작).
        맞지 않으면 시작하지 않는다 - 오류를 한 번에 모두 알린다."""
        declarations = data.get("inputs") or []
        if not declarations:
            return dict(supplied or {}), []
        values, secret_names, errors = workflow_inputs.resolve_run_inputs(
            declarations, supplied, mode=mode)
        if errors:
            raise AgentRuntimeError(
                errors[0]["code"], "; ".join(error["message"] for error in errors))
        return values, secret_names

    def approval_inputs(self, data: Dict[str, Any], inputs: Optional[Dict[str, Any]],
                        variables: Optional[Dict[str, Any]] = None, mode: str = "live"):
        """승인 창에 보일 입력값 → (이번 실행에 들어갈 값, 비밀 입력 이름들). 시작하지 않는다.
        start_run과 같은 규칙(선언이 있으면 선언으로 기본값까지 채움)으로 본다 - 사람이 본 값과
        실제로 들어가는 값이 달라지면 승인 창이 거짓말을 하게 된다."""
        all_inputs = dict(inputs or {})
        all_inputs.update(dict(variables or {}))
        run_inputs, secret_names = self._declared_run_inputs(
            data, all_inputs, str(mode or "live").strip().lower())
        declared = data.get("inputs") or []
        if not declared:
            # 글자로 끼워 넣는 옛 길은 시작할 때와 같은 검사(자격증명 참조 만들기·빠진 입력)를 먼저 한다 -
            # 시작할 수 없는 실행에 사람의 허락을 받을 필요가 없다.
            self._inject_inputs(data, all_inputs, passthrough=secret_names)
            # 시작할 때처럼 이름의 앞뒤 공백을 뗀다 - 안 떼면 " 명령 "으로 보낸 값이 승인 창과 셸 판정에서 빠진 채 실행됐다.
            all_inputs = self._trimmed_inputs(all_inputs)
        return (run_inputs if declared else all_inputs), list(secret_names)

    def check_run_inputs(self, macro_id: str, current_engine, inputs: Optional[Dict[str, Any]],
                         mode: str = "live"):
        """시작하지 않고 입력만 미리 본다. 사람에게 실행 허락을 묻기 **전에** 부른다 -
        시작할 수 없는 실행에 허락을 받을 필요가 없다."""
        data, _fingerprint = self._load_requested_target(macro_id or "current", current_engine)
        self._declared_run_inputs(data, dict(inputs or {}), str(mode or "live").strip().lower())

    @staticmethod
    def _trimmed_inputs(inputs: Dict[str, Any]) -> Dict[str, Any]:
        """입력 이름의 앞뒤 공백을 뗀 것. 떼면 같은 이름이 둘이 되는 입력은 거절한다."""
        normalized_inputs = {}
        original_input_names = {}
        for raw_name, value in inputs.items():
            name = str(raw_name).strip()
            if name in normalized_inputs and original_input_names[name] != raw_name:
                raise AgentRuntimeError(
                    "ambiguous_inputs",
                    f"앞뒤 공백을 제외하면 같은 입력 이름이 여러 개입니다: {name}",
                )
            normalized_inputs[name] = value
            original_input_names[name] = raw_name
        return normalized_inputs

    @staticmethod
    def _inject_inputs(data: Dict[str, Any], inputs: Dict[str, Any], passthrough=()):
        passthrough_names = {str(name).strip() for name in (passthrough or ())}
        inputs = AgentRuntime._trimmed_inputs(inputs)
        referenced = set()
        # **매크로가 스스로 채우는 변수는 호출자가 넘길 입력이 아니다.**
        # 화면을 읽어 담고(capture) 그 값을 다음 액션이 `${변수}`로 꺼내 쓰는 것은
        # SCRIPT_FORMAT.md가 "이 문법의 본래 쓰임"이라고 적어둔 바로 그 모양인데,
        # 이것을 세지 않던 탓에 그런 평범한 매크로를 AI가 하나도 못 돌렸다
        # ("매크로에 필요한 입력값이 없습니다: 읽은값"). 더 나쁜 건 그 오류가 시키는 대로
        # 값을 넘기면 `${읽은값}`이 **넘긴 글자로 굳어져**, 화면에서 읽은 값 대신 그것이
        # 쓰였다는 점이다 - 오류를 따르면 조용히 틀리게 되는 길이었다(실측).
        # 세는 일은 script_format이 이미 하고 있다. 여기서 또 세면 언젠가 어긋난다.
        variable_names = set((data.get("variables") or {}).keys())
        # 엔진이 실행 중에 넣어 주는 이름(반복횟수·현재값)도 호출자가 넘길 입력이 아니다.
        # 빠뜨리면 `${반복횟수} * 0.5`로 대기를 늘리는 평범한 매크로가 "필요한 입력값이
        # 없습니다: 반복횟수"로 막힌다. 더 나쁜 것은 그 오류가 시키는 대로 값을 넘기면
        # `${반복횟수}`가 **넘긴 숫자로 굳어져** 회차마다 늘어나는 대기가 사라진다는
        # 점이다 - 위 변수에 값 저장과 똑같이, 오류를 따르면 조용히 틀리게 되는 길이다.
        try:
            from macro_core import ENGINE_PROVIDED_VARIABLES
            variable_names |= set(ENGINE_PROVIDED_VARIABLES)
        except Exception:
            pass
        try:
            variable_names |= AgentRuntime._script_format().macro_filled_variable_names(data)
        except Exception:
            # 이 목록을 못 구해도 실행을 막지는 않는다. 예전과 같은 판단으로 물러설 뿐이다.
            pass

        def secret_refs(text):
            """글 속 🔐 자격증명 참조 이름들 - 엔진(_expand_placeholders)이 비밀로 푸는 것과 같은 규칙."""
            return {m.group(1).strip() for m in _INPUT_REF_RE.finditer(text)
                    if m.group(1).strip().startswith("비밀:")}

        def guarded(original, result):
            # **끼워 넣은 결과에 원래 없던 자격증명 참조가 생기면 받지 않는다.** 이 길은 값을 매크로 글에
            # 그대로 끼워 넣으므로, 넣은 `${비밀:은행}`(또는 두 입력을 이어 붙여 만든 것)은 원래 적힌 참조와
            # 구별되지 않고 실행 순간 진짜 자격증명으로 풀린다(실측). 그러면 AI가 비밀번호를 메모장 같은
            # 곳에 치게 한 뒤 화면을 보고 읽을 수 있다. 선언한 입력(4.0b)은 이 길을 타지 않는다.
            texts = list(_strings_in(result))
            new = set().union(*(secret_refs(t) for t in texts)) - secret_refs(original)
            if new:
                raise AgentRuntimeError(
                    "input_secret_reference",
                    "입력값으로 🔐 보안 키 보관함 참조(" + ", ".join(sorted(f"${{{n}}}" for n in new))
                    + ")를 만들 수 없습니다. 보안 키 보관함은 매크로에 직접 적힌 ${비밀:이름}으로만 사용할 수 있습니다.")
            return result

        def visit(value):
            if isinstance(value, dict):
                return {key: visit(item) for key, item in value.items()}
            if isinstance(value, list):
                return [visit(item) for item in value]
            if not isinstance(value, str):
                return value
            return guarded(value, substitute(value))

        def substitute(value):
            matches = list(_INPUT_REF_RE.finditer(value))
            # 비밀값은 호출자가 매번 넘기는 매크로 입력이 아니다. 플레이스홀더를
            # 그대로 둬야 MacroEngine.secret_resolver가 실행 순간에 안전하게 푼다.
            # 비밀 입력(passthrough)도 같다 - 사본에 값을 치환하지 않고 엔진이 실행 순간에 푼다.
            input_matches = [
                match for match in matches
                if not match.group(1).strip().startswith("비밀:")
                and match.group(1).strip() not in passthrough_names
            ]
            referenced.update(match.group(1).strip() for match in input_matches)
            if len(matches) == 1 and matches[0].span() == (0, len(value)):
                name = matches[0].group(1).strip()
                # 선언된 내부 변수는 입력값으로 시작값만 바꾼다. 참조 자체를 그 값으로
                # 굳히면 뒤 단계에서 변수를 갱신해도 이후 액션은 계속 시작값만 본다.
                if name not in variable_names and name in inputs:
                    return copy.deepcopy(inputs[name])
                return value

            def replace_input(match):
                name = match.group(1).strip()
                if name.startswith("비밀:") or name in variable_names or name not in inputs:
                    return match.group(0)
                return str(inputs[name])

            # 원문 매치만 한 번 치환한다. 순차 str.replace를 쓰면 먼저 삽입한 사용자
            # 문자열 안의 `${다른입력}`까지 다음 차례에 다시 해석되어 내용이 변한다.
            return _INPUT_REF_RE.sub(replace_input, value)

        transformed = visit(copy.deepcopy(data))
        # `${이름}`은 외부 입력 문법인 동시에 엔진의 내부 변수 참조 문법이다.
        # 내부 변수는 호출자가 넘기지 않아도 엔진이 실행 중 현재값으로 해석한다.
        missing = sorted(referenced - set(inputs) - variable_names)
        if missing:
            raise AgentRuntimeError("missing_inputs", "매크로에 필요한 입력값이 없습니다: " + ", ".join(missing))
        unknown = sorted(set(inputs) - referenced - variable_names)
        if unknown:
            raise AgentRuntimeError("unknown_inputs", "매크로에서 사용하지 않는 입력값입니다: " + ", ".join(unknown))
        variable_values = {name: value for name, value in inputs.items() if name in variable_names}
        return transformed, variable_values

    def _notify(self, event: str, record: Dict[str, Any]):
        callback = self.lifecycle_callback
        if not callback:
            return
        try:
            callback(event, self._public(record))
        except Exception as exc:
            print(f"[Ornel] 에이전트 실행 알림 실패: {exc}")

    @staticmethod
    def _failure_details(message: Any, *, category: Optional[str] = None,
                         failure: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """실패 하나의 분류와 지문. 지문은 복구 방법을 찾는 열쇠다.

        failure(엔진의 실패 기록)가 있으면 지문을 **안내 문구와 상관없이** 실패 종류(kind)와 대상(mark - 없으면 액션
        종류·이름)으로 만든다. 문구로 만들면 안내 글을 다듬을 때마다 저장해 둔 복구 방법이 안 나왔다(2026-12-31).
        예전 방식으로 만든 지문은 legacy_signature로 함께 준다 - 전에 저장한 복구 방법도 계속 찾는다."""
        text = str(message or "실행이 완료되지 않았습니다.").strip()
        lower = text.casefold()
        if category:
            resolved = category
        elif any(token in lower for token in ("permission", "access denied", "권한")):
            resolved = "permission"
        elif any(token in lower for token in ("window", "창을 찾", "윈도우")):
            resolved = "window_missing"
        elif any(token in lower for token in ("condition", "verification", "조건", "감지")):
            resolved = "screen_state"
        elif any(token in lower for token in ("conflict", "already running", "진행 중")):
            resolved = "input_conflict"
        elif any(token in lower for token in ("timeout", "timed out", "시간 초과")):
            resolved = "timeout"
        else:
            resolved = "runtime"
        recoverable = resolved in {"window_missing", "screen_state", "timeout"}
        normalized = re.sub(r"\b\d+(?:\.\d+)?\b", "#", lower)
        normalized = re.sub(r"\s+", " ", normalized)[:500]
        signature = hashlib.sha256(
            f"{resolved}:{normalized}".encode("utf-8", "replace")).hexdigest()[:24]
        details = {
            "category": resolved,
            "signature": signature,
            "recoverable": recoverable,
            "message": text,
        }
        kind = str((failure or {}).get("kind") or "")
        if kind:
            mark = failure.get("mark")
            if mark is None:
                mark = [failure.get("action_type"), failure.get("action_name")]
            basis = "\x1f".join([kind, *(str(part or "").strip().casefold() for part in mark)])
            details["signature"] = hashlib.sha256(basis.encode("utf-8", "replace")).hexdigest()[:24]
            details["legacy_signature"] = signature
        return details

    def legacy_signatures(self, signature: str) -> list:
        """이 지문의 실패가 예전 방식으로는 어떤 지문이었나(최근 실행 기록에서). AI가 지문만 들고 복구 방법을 찾을 때 쓴다."""
        with self._lock:
            failures = [run.get("failure") or {} for run in self._runs.values()]
        return sorted({f["legacy_signature"] for f in failures
                       if f.get("signature") == signature and f.get("legacy_signature")})

    def _handle_engine_failure(self, run_id: str, failure: Any, runtime_engine):
        """Keep terminal engine failures attached to the agent run, then forward them.

        MacroEngine reports expected action failures through ``failure_callback`` instead of
        raising.  Only outcomes that explicitly stop the whole macro make the run fail; configured
        skips and continue-on-error failures remain non-terminal.
        """
        payload = copy.deepcopy(failure) if isinstance(failure, dict) else {}
        outcome = str(payload.get("outcome") or "").strip()
        terminal = outcome in {"매크로 정지", "매크로를 정지합니다"}
        if terminal:
            message = str(payload.get("why") or "매크로 실행이 중단되었습니다.").strip()
            structured = self._failure_details(message, failure=payload)
            structured.update(payload)
            structured.setdefault("message", message)
            with self._lock:
                record = self._runs.get(run_id)
                if record and record.get("status") not in TERMINAL_STATUSES:
                    record["failure_message"] = message
                    record["failure"] = structured
                    record["last_message"] = message
                    self._changed.notify_all()

        callback = self.failure_callback
        if callback is not None:
            callback(failure, runtime_engine)

    def _record_metric(self, run_id: str, name: str, amount: int = 1):
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return
            metrics = record.setdefault("metrics", {})
            metrics[str(name)] = int(metrics.get(str(name)) or 0) + max(0, int(amount or 0))
            self._changed.notify_all()

    @staticmethod
    def _elapsed_duration(record: Dict[str, Any]) -> float:
        started_mono = record.get("_duration_started_monotonic")
        if (
            isinstance(started_mono, (int, float))
            and not isinstance(started_mono, bool)
            and math.isfinite(float(started_mono))
        ):
            return max(0.0, round(time.monotonic() - float(started_mono), 3))
        started = record.get("started_at") or record.get("created_at") or time.time()
        return max(0.0, round(time.time() - started, 3))

    def _fail_run_monitor(self, run_id: str, runtime_engine, exc: Exception):
        """Stop an unmonitored engine and release the active-run slot after monitor failure."""
        message = f"실행 상태 감시가 중단되었습니다: {exc}"
        try:
            runtime_engine.stop_macro()
        except Exception as stop_exc:
            message += f" (매크로 정지 처리도 실패: {stop_exc})"
            try:
                runtime_engine.is_running = False
            except Exception:
                pass

        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return
            record["status"] = "failed"
            record["finished_at"] = time.time()
            record["duration_seconds"] = self._elapsed_duration(record)
            record["failure_message"] = message
            record["last_message"] = message
            record["failure"] = self._failure_details(message, category="runtime")
            record["checkpoint"] = None
            record["output_variables"] = copy.deepcopy(
                getattr(runtime_engine, "variables", {}))
            if self._active_run_id == run_id and not self._engine_still_active(runtime_engine):
                self._active_run_id = None
                self._active_engine = None
            self._changed.notify_all()
            snapshot = copy.deepcopy(record)
        print(f"[Ornel] {message}")
        self._notify("finished", snapshot)

    def active_secret_values(self) -> list:
        """지금 도는 실행의 비밀 입력 값들 - 밖으로 나가는 글을 가리는 쪽(server.scrub_secrets)이 쓴다."""
        return list((self._runs.get(self._active_run_id) or {}).get("_secret_values") or [])

    def _append_status(self, run_id: str, message: Any):
        text = str(message or "")
        if not text:
            return
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return
            # 마지막 그물. 엔진은 비밀 입력을 문구에 넣지 않는다(펼친 값 대신 이름·종류만 쓴다).
            # 그래도 바깥에서 온 글자(대상 프로그램의 출력 등)에 섞일 수 있어 4자 이상인 값만 가린다 -
            # 1~3자 값을 문구 전체에서 바꿔치기하면 평범한 글자까지 망가진다.
            for secret in sorted(record.get("_secret_values") or [], key=len, reverse=True):
                if len(secret) >= 4 and secret in text:
                    text = text.replace(secret, workflow_inputs.MASK)
            record["last_message"] = text
            logs = record.setdefault("logs", [])
            if logs and logs[-1]["message"] == text:
                logs[-1]["count"] += 1
                logs[-1]["time"] = time.time()
            else:
                logs.append({"time": time.time(), "message": text, "count": 1})
                if len(logs) > 200:
                    del logs[:-200]
            if "오류가 발생해 정지했습니다" in text or "긴급 정지됨" in text:
                record["failure_message"] = text
                record["failure"] = self._failure_details(text)
            if "마우스를 움직이셔서 자동화를 정지했습니다" in text:
                # 사용자 개입 정지는 엔진 예외가 아니라 정상적인 stop_macro 경로라서
                # 별도로 기억하지 않으면 감시 스레드가 중간 종료를 completed로 기록한다.
                record["stop_requested"] = True
                record["_stop_reason"] = text
                record["stopped_by"] = "마우스 잡음"       # 사람 실행의 실행 일지와 같은 말(MacroEngine.stop_cause)
            self._changed.notify_all()

    def _set_progress(self, run_id: str, progress: Dict[str, Any]):
        with self._lock:
            record = self._runs.get(run_id)
            if record:
                record["progress"] = copy.deepcopy(progress or {})
                self._changed.notify_all()

    def _set_checkpoint(self, run_id: str, checkpoint: Optional[Dict[str, Any]]):
        with self._lock:
            record = self._runs.get(run_id)
            if not record or record.get("status") in TERMINAL_STATUSES:
                return
            public_checkpoint = copy.deepcopy(checkpoint) if checkpoint else None
            if public_checkpoint:
                engine_checkpoint_id = str(
                    public_checkpoint.get("checkpoint_id") or "agent")
                occurrences = record.setdefault("_checkpoint_occurrences", {})
                occurrence = int(occurrences.get(engine_checkpoint_id) or 0) + 1
                occurrences[engine_checkpoint_id] = occurrence
                public_checkpoint["_engine_checkpoint_id"] = engine_checkpoint_id
                if occurrence > 1:
                    # 반복 안의 같은 조건은 정의 ID가 같다. 두 번째부터 발생별 ID를
                    # 발급해야 첫 요청의 늦은 재전송이 다음 판단을 대신하지 못한다.
                    public_checkpoint["checkpoint_id"] = (
                        f"{engine_checkpoint_id}::{uuid.uuid4().hex}")
            record["checkpoint"] = public_checkpoint
            record["status"] = "attention_required" if checkpoint else "running"
            if checkpoint:
                record["checkpoint"]["_view_delivered"] = False
                record["last_message"] = "AI 판단을 기다리고 있습니다."
                metrics = record.setdefault("metrics", {})
                metrics["agent_checkpoints"] = int(metrics.get("agent_checkpoints") or 0) + 1
            self._changed.notify_all()

    def _note_human_wait(self, run_id: str, payload: Optional[Dict[str, Any]]):
        """AI가 시작한 실행이 앱 질문 창에서 사람의 답을 기다리는 중인가를 실행 기록에 적는다. 예전엔
        '실행 중'으로만 보여서, AI는 사람을 기다리는지 매크로가 도는지 알 수 없었다."""
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return
            if payload:
                record["waiting_for"] = {"executor": "human", "since": time.time(),
                                         "question": str(payload.get("prompt") or "")[:300]}
                record["last_message"] = "앱 질문 창에서 사용자의 답을 기다립니다: " + record["waiting_for"]["question"]
            else:
                record.pop("waiting_for", None)
            self._changed.notify_all()

    # 한 판단 지점에서 화면을 새로 받을 수 있는 횟수(처음 1번 + 다시 보기). 화면이 아직 뜨는 중이었을 때
    # 다시 볼 길이 없으면 AI는 낡은 그림으로 답하거나 '판단 못 함'으로 멈출 수밖에 없었다.
    CHECKPOINT_VIEW_MAX = 3

    def claim_checkpoint_view(self, run_id: str, refresh: bool = False) -> Dict[str, Any]:
        """Reserve the active checkpoint's visual payload for one MCP response.
        refresh=True: 이미 받은 체크포인트도 새 화면을 한 번 더(최대 CHECKPOINT_VIEW_MAX번까지)."""
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                raise AgentRuntimeError("run_not_found", f"실행 기록을 찾을 수 없습니다: {run_id}", 404)
            checkpoint = record.get("checkpoint")
            if record.get("status") != "attention_required" or not checkpoint:
                raise AgentRuntimeError("checkpoint_not_active", "현재 화면 판단 체크포인트가 없습니다.", 409)
            views = int(checkpoint.get("_view_count") or 0)
            if checkpoint.get("_view_delivered") and not (refresh and views < self.CHECKPOINT_VIEW_MAX):
                return {
                    "run_id": run_id,
                    "checkpoint_id": checkpoint.get("checkpoint_id"),
                    "unchanged": True,
                    "already_delivered": True,
                    "views_left": max(0, self.CHECKPOINT_VIEW_MAX - views),
                    "hint": ("화면이 변경되는 중이었다면 refresh=true로 새 화면을 다시 받을 수 있습니다."
                             if views < self.CHECKPOINT_VIEW_MAX else "이 판단 지점의 화면 다시 보기를 다 사용했습니다."),
                }
            checkpoint["_view_delivered"] = True
            checkpoint["_view_count"] = views + 1
            return {
                "run_id": run_id,
                "checkpoint_id": checkpoint.get("checkpoint_id"),
                "region": copy.deepcopy(checkpoint.get("capture_region")),
                "window": checkpoint.get("capture_window"),
                "capture_regions": copy.deepcopy(checkpoint.get("capture_regions") or []),
                "unchanged": False,
                "already_delivered": False,
            }

    def release_checkpoint_view(self, run_id: str, checkpoint_id: str):
        """Allow one retry when the reserved screen capture itself failed."""
        with self._lock:
            record = self._runs.get(run_id)
            checkpoint = record.get("checkpoint") if record else None
            if checkpoint and checkpoint.get("checkpoint_id") == checkpoint_id:
                checkpoint["_view_delivered"] = False
                checkpoint["_view_count"] = max(0, int(checkpoint.get("_view_count") or 1) - 1)

    def record_external_metric(self, run_id: str, name: str, amount: int = 1):
        self._record_metric(run_id, name, amount)

    def _set_rehearsal_event(self, run_id: str, event: Dict[str, Any]):
        kind = (event or {}).get("kind")
        # 글자 키는 무엇인지 적지 않는다(녹화 미리보기 get_pending_record_events와 같은 규칙). 나눈 녹화는 비밀번호가
        # 한 줄에 한 글자씩 순서대로 남는데, 나가는 문의 거르기는 문자열 하나씩만 봐서 한 글자를 못 알아본다.
        message = _TYPED_KEY_LINE.sub(_hide_typed_key, str((event or {}).get("message") or ""))
        if kind != "question":
            self._append_status(run_id, message)
            if kind == "limit":
                # 엔진은 안전 상한에서 실제로 리허설을 중지한다. 이를 completed로
                # 확정하면 뒤쪽 흐름을 검증하지 못한 실행이 성공 통계에 섞인다.
                with self._lock:
                    record = self._runs.get(run_id)
                    if record and record.get("status") not in TERMINAL_STATUSES:
                        record["stop_requested"] = True
                        record["_stop_reason"] = message
                        self._changed.notify_all()
            return
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return
            seq = int(record.get("_rehearsal_question_seq", 0)) + 1
            record["_rehearsal_question_seq"] = seq
        self._set_checkpoint(run_id, {
            "kind": "rehearsal_condition",
            "checkpoint_id": f"rehearsal-{seq}",
            "condition_name": message,
            "prompt": f"리허설에서 다음 조건이 감지되었다고 가정할까요? {message}",
            "choices": ["감지됨", "감지되지 않음"],
            "variables": {}, "progress": {},
        })

    def _make_engine(
        self, run_id: str, data: Dict[str, Any], variables: Dict[str, Any], mode: str,
    ):
        runtime_engine = self.engine_factory(
            update_status_callback=lambda message: self._append_status(run_id, message))
        def _progress(progress, _run_id=run_id):
            self._set_progress(_run_id, progress)
            if self.progress_broadcast is not None:
                try:
                    self.progress_broadcast(progress)
                except Exception:
                    pass
        runtime_engine.execution_status_callback = _progress
        runtime_engine.agent_checkpoint_callback = (
            lambda checkpoint: self._set_checkpoint(run_id, checkpoint))
        if self.judgment_desk is not None:
            publish_human = self.judgment_desk.publisher(runtime_engine, source="AI 실행")

            def human_window(payload, _publish=publish_human, _run_id=run_id):
                _publish(payload)
                self._note_human_wait(_run_id, payload)
            runtime_engine.human_judgment_callback = human_window
        runtime_engine.connected_agent_available = self.agent_presence
        # 창 없이 터미널 AI에게 묻는 실행기(claude_cli·codex_cli). 사람 실행 엔진과 같은 창구를 붙인다.
        if self.headless_judge is not None:
            self.headless_judge.attach(runtime_engine)
        runtime_engine.dry_run_event_callback = (
            lambda event: self._set_rehearsal_event(run_id, event))
        if self.desktop_notify is not None:
            runtime_engine.desktop_notify_callback = self.desktop_notify
        # 📱 사본에도 휴대폰 알림(Discord·Telegram)을 붙인다. 예전엔 사람 ▶ 엔진에만 붙어 있어, ⌨ 단축키·⏰ 로그인 뒤
        # 예약·🤖 AI로 돈 매크로의 🔔 알림 액션·🚨 트리거 알림·변수 멈춤 감시·🔒 화면 잠김 알림이
        # **아무 말 없이** 안 갔다(2026-11-26 디버깅 실측: ▶ 1건, 사본 0건). 리허설은 엔진이 스스로 보내지 않는다.
        if self.remote_alert is not None:
            runtime_engine.notify_alert_callback = self.remote_alert
            runtime_engine.notify_config_callback = self.notify_config
        runtime_engine.action_time_callback = self.action_time_note
        runtime_engine.metric_callback = (
            lambda name, amount=1: self._record_metric(run_id, name, amount))
        if mode == "rehearsal" and hasattr(runtime_engine, "_retain_dry_run_variable_outputs"):
            # This engine is an isolated disposable copy. Its simulated variable results are part
            # of the rehearsal report, unlike the main editor engine where they must be restored.
            runtime_engine._retain_dry_run_variable_outputs = True
        # AI가 돌린 실행도 실패하면 같은 패키지를 남긴다. 사람이 안 보고 있던 실행일수록
        # 나중에 들여다볼 자료가 필요하다. 콜백을 안 걸면 이 엔진의 실패는 통째로 사라진다.
        runtime_engine.failure_callback = (
            lambda failure, _e=runtime_engine: self._handle_engine_failure(
                run_id, failure, _e))
        # AI가 돌리는 실행에서도 `${비밀:이름}`이 풀려야 한다. 단 실행 기록을 가릴 수 있을 때만 -
        # 엔진은 실패 문구(없는 경로·명령)와 알림에 펼친 값을 그대로 쓰고, 그 기록이 AI에게 간다.
        if self.secret_resolver is not None and self.scrub is not None:
            runtime_engine.secret_resolver = self.secret_resolver
        # 🪟 앱 안 브라우저는 하나뿐이고 사용자가 보는 화면이다 - AI 실행도 같은 브라우저를 쓴다.
        if self.app_browser is not None:
            runtime_engine.app_browser = self.app_browser
        if self.rehearsal_browser_mode_getter is not None:
            runtime_engine.rehearsal_browser_mode = self.rehearsal_browser_mode_getter()
        if self.rehearsal_web_in_app_getter is not None:
            runtime_engine.rehearsal_web_in_app = bool(self.rehearsal_web_in_app_getter())
        runtime_engine.judgment_record_callback = self.judgment_record_callback
        runtime_engine.ai_call_limits = self.ai_call_limits
        runtime_engine.ai_call_budget = self.ai_call_budget
        runtime_engine.secret_gap_callback = self.secret_gap
        runtime_engine.judgment_macro_key = (self._runs.get(run_id) or {}).get("_history_macro") or None
        runtime_engine.run_id = run_id
        runtime_engine.behavior_notice_seen = self.behavior_notice_seen
        runtime_engine.macro_name = str((self._runs.get(run_id) or {}).get("macro") or "")
        # 새 엔진 사본의 기본은 'AI가 시작한 리허설'(웹 단계를 건너뜀)이다. 사람이 시작한 것만 바꾼다.
        runtime_engine.rehearsal_origin = (self._runs.get(run_id) or {}).get("_rehearsal_origin") or "agent"
        started_by = (self._runs.get(run_id) or {}).get("initiator")
        # ⌨ 매크로 단축키로 사람이 시작한 것은 AI 실행이 아니다 - 상태 바에 'AI 조작 중'을 붙이지 않는다(4차 점검 D4).
        runtime_engine.run_initiator = {"hotkey": "사용자(단축키)",
                                        "write_trial": "사용자(승인 전 시험)",
                                        "schedule_resume": "사용자(로그인 뒤 예약 다시 켜기)"}.get(started_by, "AI 에이전트")

        os.makedirs(self.saves_dir, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".json", prefix="_agent_run_",
                dir=self.saves_dir, delete=False,
            ) as f:
                json.dump(data, f, ensure_ascii=False, default=str)
                temp_path = f.name
            if not runtime_engine.load_from_file(temp_path):
                raise AgentRuntimeError("invalid_macro", "매크로 스냅샷을 실행 엔진에 적용하지 못했습니다.")
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

        # load_from_file() restores the user's saved overlay preference too. AI가 이 PC의 마우스·키보드를 움직이는 동안은
        # 그 설정과 상관없이 상태 바("🤖 AI 조작 중 · ⏹ 정지")를 띄운다(4차 점검 B2) - 예전엔 아무 표시가 없어 사람은
        # F10을 알아야만 멈출 수 있었다. 서버가 상태 바를 연결하지 않았으면(시험·명령줄) 예전처럼 띄우지 않는다.
        overlay = self.overlay_callbacks or {}
        if overlay.get("show") and overlay.get("hide"):
            runtime_engine.overlay_show_callback = overlay["show"]
            runtime_engine.overlay_hide_callback = overlay["hide"]
            runtime_engine.overlay_avoid_callback = overlay.get("avoid")
            runtime_engine.own_window_cover_callback = overlay.get("own_window")
            runtime_engine.hide_overlay = False
        else:
            runtime_engine.hide_overlay = True

        unknown = sorted(set(variables) - set(getattr(runtime_engine, "variables", {})))
        if unknown:
            raise AgentRuntimeError(
                "unknown_variables",
                "매크로에 정의되지 않은 변수입니다: " + ", ".join(unknown),
            )
        for name, value in variables.items():
            # 입력 스키마는 문자열·경로·날짜 변수도 허용한다. 여기서 무조건 float로
            # 바꾸면 정상적인 텍스트 입력이 실행 시작 전에 실패한다.
            runtime_engine.variables[name] = copy.deepcopy(value)
        return runtime_engine

    def _trim_history(self):
        while len(self._runs) > self.history_limit:
            first_id = next(iter(self._runs))
            if first_id == self._active_run_id:
                break
            self._runs.pop(first_id, None)

    def start_run(
        self,
        macro_id: str,
        current_engine,
        *,
        variables: Optional[Dict[str, float]] = None,
        inputs: Optional[Dict[str, Any]] = None,
        mode: str = "live",
        success_conditions: Optional[list[str]] = None,
        output_schema: Optional[Dict[str, Any]] = None,
        recovery_recipe_id: Optional[str] = None,
        expected_fingerprint: Optional[str] = None,
        inline_target: Optional[Dict[str, Any]] = None,
        rehearsal_origin: str = "agent",
        initiator: Optional[str] = None,
        owner: Optional[str] = None,
        human_trial: bool = False,
        secret_input_names=(),
    ) -> Dict[str, Any]:
        """secret_input_names: 본문이 아니라 매크로 목록(카탈로그)에 비밀로 적힌 입력 이름들 - 실행 기록에서 가린다.
        inline_target: 아직 파일이 없는 매크로 데이터(4.3 AI 기록 승격 검토). **리허설에서만** 받는다 -
        저장 전·승인 전 내용을 실제로 실행하는 길을 만들지 않는다.
        rehearsal_origin: 리허설을 누가 시작했나. "human"은 앱 창에서 사람이 누른 리허설뿐이다(서버가 확인한다) -
        그때만 웹 단계를 Ornel 브라우저에서 설정한 만큼 해 본다(macro_core._rehearsal_web_plan). 기본은 AI.
        initiator: 실행 기록에 남길 시작 주체("hotkey" = 🎹 단축키 등). 비우면 예전처럼 AI 에이전트.
        human_trial: ✍️ AI 저장 허락 창에서 **사람이** [허락 전에 한 번 돌려 보기]를 눌렀다(서버가 앱 창인지
        확인한 뒤에만 켠다). 이때만 inline_target을 실제로 돌린다 - 사람이 바뀔 내용을 이미 보고 직접 누른
        실행이라서다. AI가 이 길로 승인 전 내용을 돌릴 수는 없다(/api/agent/*에는 이 길이 없다)."""
        start_error = None
        runtime_engine = None
        monitor = None
        mode = str(mode or "live").strip().lower()
        if mode not in ("live", "rehearsal"):
            raise AgentRuntimeError("invalid_run_mode", "실행 모드는 live 또는 rehearsal이어야 합니다.")
        macro_id = self._canonical_macro(macro_id)
        if inline_target is not None and mode != "rehearsal" and not human_trial:
            raise AgentRuntimeError("inline_live", "저장하지 않은 매크로는 리허설로만 실행할 수 있습니다.")
        if human_trial and (inline_target is None or mode != "live"):
            raise AgentRuntimeError("invalid_trial", "승인 전 시험 실행은 저장 전 내용을 실제로 실행할 때만 사용합니다.")
        legacy_variables = dict(variables or {})
        normalized_legacy = {}
        for name, value in legacy_variables.items():
            try:
                parsed = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise AgentRuntimeError(
                    "invalid_variables", f"변수 '{name}'에는 유한한 숫자가 필요합니다.") from exc
            if isinstance(value, bool) or not math.isfinite(parsed):
                raise AgentRuntimeError(
                    "invalid_variables", f"변수 '{name}'에는 유한한 숫자가 필요합니다.")
            normalized_legacy[name] = parsed
        legacy_variables = normalized_legacy
        all_inputs = dict(inputs or {})
        all_inputs.update(legacy_variables)  # legacy numeric-variable argument wins
        for name, value in all_inputs.items():
            if isinstance(value, float) and not math.isfinite(value):
                raise AgentRuntimeError(
                    "invalid_inputs", f"입력 '{name}'에는 NaN이나 Infinity를 사용할 수 없습니다.")
        with self._lock:
            if self.get_active_run() is not None:
                raise AgentRuntimeError(
                    "run_conflict", "다른 에이전트 매크로가 실행 중이거나 정리 중입니다.", 409)
            if current_engine is None:
                raise AgentRuntimeError("not_ready", "RUNNIVE가 아직 준비되지 않았습니다.", 503)
            # 리허설은 입력도 브라우저도 쓰지 않으므로 실제 실행만 막는다. 비켜 주기(yield_gate)보다 먼저 - 어차피
            # 거절할 실행 때문에 앱의 감시를 일시정지시키지 않는다.
            if self.preview_gate and self.preview_gate():
                # keep the public refusal generic.
                error = AgentRuntimeError("run_conflict", "다른 작업이 진행 중입니다. 끝난 뒤 다시 시도하세요.", 409)
                error.preview_blocked = True
                raise error
            browser_busy = (self.browser_session_gate() if mode == "live" and self.browser_session_gate
                            else None)
            if browser_busy:
                raise AgentRuntimeError("hybrid_active", str(browser_busy), 409)
            if getattr(current_engine, "is_running", False) and not (
                    self.yield_gate is not None and self.yield_gate()):
                raise AgentRuntimeError("run_conflict", "앱에서 매크로가 이미 실행 중입니다.", 409)
            if (getattr(current_engine, "is_recording", False)
                    or getattr(current_engine, "_record_starting", False)):
                raise AgentRuntimeError(
                    "recording", "화면 녹화 준비 또는 녹화 중에는 에이전트 매크로를 실행할 수 없습니다.", 409)
            if str(getattr(current_engine, "state", "IDLE")).startswith("WAITING_"):
                raise AgentRuntimeError(
                    "capture_active",
                    "좌표·키 입력 캡처 중에는 에이전트 매크로를 실행할 수 없습니다. ESC로 캡처를 종료하세요.",
                    409,
                )

            if inline_target is not None:
                data = copy.deepcopy(inline_target)
                blob = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
                workflow_fingerprint = "inline:" + hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()
            else:
                data, workflow_fingerprint = self._load_requested_target(
                    macro_id or "current", current_engine)
            # 사람이 허락을 내준 뒤 실제로 시작하기까지 사이에 매크로가 바뀌었으면 멈춘다.
            # 안 그러면 "이름은 그대로 두고 내용만 바꿔치기"로 허락을 우회할 수 있다.
            if expected_fingerprint and expected_fingerprint != workflow_fingerprint:
                raise AgentRuntimeError(
                    "workflow_changed",
                    "확인한 뒤 매크로가 변경됐습니다. 다시 확인이 필요합니다.", 409)
            # ✅ 확인 기록(backend/workflow_verifications.py)이 붙을 동작 지문 - 저장된 파일을 돌릴 때만.
            # 편집기에 열린 것(current)·저장 전 내용(inline)은 저장된 버전이 아니라 남기지 않는다.
            # 입력값을 넣기 전에 잰다 - 같은 버전이면 넣은 값과 상관없이 같은 지문이어야 한다.
            # 허락 전 시험 실행은 저장될 모습(review_write의 after) 그대로이므로, 저장 뒤 그 파일의 지문과 같다.
            behavior_fp = None
            if human_trial or (inline_target is None and (macro_id or "current") != "current"):
                from .workflow_verifications import behavior_fingerprint
                behavior_fp = behavior_fingerprint(data)
            unknown_legacy = sorted(set(legacy_variables) - set((data.get("variables") or {}).keys()))
            if unknown_legacy:
                raise AgentRuntimeError(
                    "unknown_variables",
                    "매크로에 정의되지 않은 변수입니다: " + ", ".join(unknown_legacy),
                )
            # 매크로가 입력을 선언했으면(4.0b) 그 선언이 기준이다 - 본문 참조로 추측하지 않는다.
            # 사람 실행(/api/engine/start)과 같은 함수(workflow_inputs.resolve_run_inputs)로 본다.
            run_inputs, secret_names = self._declared_run_inputs(data, all_inputs, mode)
            # 선언한 입력은 사본에 글자로 치환하지 않는다 - 엔진의 공용 값 조회기가 사람 실행과 같은
            # 규칙·형식으로 푼다(치환하면 10.0·True처럼 표기가 실행 경로마다 달라진다).
            # 같은 이름 변수의 시작값도 엔진이 넣는다. 선언이 없는 옛 매크로만 예전처럼 치환한다.
            declared_names = [d["name"] for d in (data.get("inputs") or [])]
            data, variable_values = self._inject_inputs(
                data, {} if declared_names else all_inputs,
                passthrough=declared_names or secret_names)
            secret_names = set(secret_names) | {str(name).strip() for name in secret_input_names}
            secret_values = [value for name, value in run_inputs.items()
                             if str(name).strip() in secret_names and isinstance(value, str) and value
                             and value != workflow_inputs.MASK]
            run_id = str(uuid.uuid4())
            now = time.time()
            record = {
                "run_id": run_id,
                "macro": macro_id or "current",
                "workflow_fingerprint": workflow_fingerprint,
                "behavior_fingerprint": behavior_fp,
                "recovery_recipe_id": str(recovery_recipe_id or "") or None,
                "mode": mode,
                "status": "starting",
                "created_at": now,
                "_duration_started_monotonic": time.monotonic(),
                "started_at": None,
                "finished_at": None,
                "duration_seconds": None,
                # 비밀 입력은 받았다는 사실만 남긴다(get_run·MCP 응답으로 되돌아가지 않게).
                "inputs": {name: (workflow_inputs.MASK if str(name).strip() in secret_names else copy.deepcopy(value))
                           for name, value in all_inputs.items()},
                "input_variables": {name: (workflow_inputs.MASK if name in secret_names else copy.deepcopy(value))
                                    for name, value in variable_values.items()},
                # 이 실행의 로그에서 가릴 비밀 입력 값. 공개 기록에서는 뺀다(_public_record).
                "_secret_values": secret_values,
                "output_variables": None,
                "outputs": {},
                "output_errors": [],
                "output_schema": copy.deepcopy(output_schema or {}),
                # A rehearsal simulates actions and asks assumptions for screen conditions; it
                # must not inspect the real post-run screen and pretend that is a live verdict.
                "success_conditions": list(success_conditions or []) if mode == "live" else [],
                "verification": None,
                "available_signals": sorted({
                    str(item.get("signal_name"))
                    for item in (data.get("conditions") or [])
                    if item.get("cond_type") == "signal" and item.get("signal_name")
                }),
                "available_checkpoints": [
                    {
                        "checkpoint_id": str(item.get("agent_checkpoint_id") or item.get("name") or "agent"),
                        "prompt": item.get("agent_prompt") or "이 조건이 충족되었습니까?",
                        "choices": item.get("agent_choices") or ["예", "아니오"],
                        "output": judgment.public_output(judgment.output_of(item)),
                        "executors": judgment.executors_of(item),
                    }
                    for item in (data.get("conditions") or [])
                    if item.get("cond_type") == "agent"
                ],
                "checkpoint": None,
                "progress": {},
                "logs": [],
                "last_message": "실행 준비 중",
                "failure_message": None,
                "failure": None,
                "metrics": {
                    "agent_checkpoints": 0,
                    "agent_decisions": 0,
                    "screen_captures": 0,
                    "condition_image": 0,
                    "condition_text": 0,
                    "condition_variable": 0,
                    "condition_time": 0,
                    "ocr_calls": 0,
                    "ocr_cache_hits": 0,
                    "ocr_cache_misses": 0,
                    "retry_attempts": 0,
                },
                "stop_requested": False,
                "_rehearsal_question_seq": 0,
                "_rehearsal_origin": "human" if mode == "rehearsal" and rehearsal_origin == "human" else "agent",
                # 판단 기록(졸업 제안)에 쓸 매크로 이름 - '지금 열린 매크로'면 앱에 열린 파일 이름
                "_history_macro": (str(getattr(current_engine, "macro_name", "") or "")
                                   if (macro_id or "current") == "current" else str(macro_id)),
            }
            if initiator:
                record["initiator"] = str(initiator)
            # 이 실행을 시작한 AI 연결. 판단 답·정지는 그 연결(또는 로컬)만 한다 - AI가 여럿 연결돼 있으면
            # 다른 AI가 남의 실행에 끼어들어 답하거나 멈출 수 있었다.
            if owner and owner != "local":
                record["_owner"] = str(owner)
            self._runs[run_id] = record
            self._trim_history()

            try:
                runtime_engine = self._make_engine(run_id, data, variable_values, mode)
                monitor = threading.Thread(
                    target=self._monitor_run_guarded, args=(run_id, runtime_engine), daemon=True,
                    name=f"ornel-agent-run-{run_id[:8]}",
                )
                self._active_run_id = run_id
                self._active_engine = runtime_engine
                record["status"] = "running"
                record["started_at"] = time.time()
                record["_duration_started_monotonic"] = time.monotonic()
                if data.get("inputs"):
                    started = runtime_engine.start_macro(
                        dry_run=(mode == "rehearsal"), run_inputs=run_inputs)
                else:
                    started = runtime_engine.start_macro(dry_run=(mode == "rehearsal"))
                # A very short macro can finish between start_macro() returning and this check.
                # macro_thread=None means it was rejected before a run began; a finished thread
                # means it genuinely ran and the monitor below should record it as completed.
                if (started is False or
                        (not runtime_engine.is_running
                         and getattr(runtime_engine, "macro_thread", None) is None)):
                    raise AgentRuntimeError(
                        "not_runnable",
                        record.get("last_message") or "실행할 수 있는 사이클이 없습니다.",
                    )
            except Exception as exc:
                # start_macro can raise after enabling hooks or launching its worker. Do not mark
                # the run terminal until that partially started engine has actually been stopped.
                # stop_macro may join a worker that calls back into this runtime, so it must run
                # outside self._lock.
                start_error = exc
                record["status"] = "start_cleanup"
                record["last_message"] = "실행 시작 실패 후 입력 엔진을 정리하고 있습니다."

            if start_error is None:
                public = self._public(record)
        if start_error is not None:
            cleanup_error = None
            if runtime_engine is not None:
                try:
                    runtime_engine.stop_macro()
                except Exception as exc:
                    cleanup_error = exc
                    try:
                        runtime_engine.is_running = False
                    except Exception:
                        pass
            original_message = (
                start_error.message if isinstance(start_error, AgentRuntimeError)
                else str(start_error)
            )
            failure_message = original_message
            if cleanup_error is not None:
                failure_message += f" (부분 시작 엔진 정리도 실패: {cleanup_error})"
            with self._lock:
                current = self._runs.get(run_id)
                if current is not None:
                    current["status"] = "failed"
                    current["finished_at"] = time.time()
                    current["duration_seconds"] = self._elapsed_duration(current)
                    current["failure_message"] = failure_message
                    current["last_message"] = failure_message
                    current["failure"] = self._failure_details(failure_message)
                    current["checkpoint"] = None
                if self._active_run_id == run_id and not self._engine_still_active(runtime_engine):
                    self._active_run_id = None
                    self._active_engine = None
                self._changed.notify_all()
                failed_snapshot = copy.deepcopy(current or record)
            self._notify("finished", failed_snapshot)
            if isinstance(start_error, AgentRuntimeError):
                raise start_error
            raise AgentRuntimeError(
                "start_failed", f"매크로 실행을 시작하지 못했습니다: {start_error}") from start_error
        self._notify("started", record)
        # Notify the app before the monitor can publish a very short run's completion; otherwise
        # the UI log could say "완료" and then "시작" in reverse order.
        try:
            monitor.start()
        except Exception as exc:
            self._fail_run_monitor(run_id, runtime_engine, exc)
            raise AgentRuntimeError(
                "monitor_start_failed", f"매크로 실행 상태 감시를 시작하지 못했습니다: {exc}") from exc
        return public

    def _monitor_run_guarded(self, run_id: str, runtime_engine):
        try:
            self._monitor_run(run_id, runtime_engine)
        except Exception as exc:
            self._fail_run_monitor(run_id, runtime_engine, exc)

    @staticmethod
    def _apply_success_trigger_modes(runtime_engine, verification):
        """Turn raw condition detection into the state each success trigger expects."""
        if not isinstance(verification, dict):
            return verification
        results = verification.get("conditions")
        if not isinstance(results, list):
            return verification
        modes = {
            str(condition.get("name", "")): condition.get("trigger_mode", "always")
            for condition in (getattr(runtime_engine, "conditions", None) or [])
            if isinstance(condition, dict)
        }
        adjusted = copy.deepcopy(verification)
        adjusted_results = adjusted["conditions"]
        changed = False
        for result in adjusted_results:
            if not isinstance(result, dict) or result.get("error"):
                continue
            if modes.get(str(result.get("name", ""))) != "disappear":
                continue
            if isinstance(result.get("passed"), bool):
                result["passed"] = not result["passed"]
                changed = True
        if changed:
            adjusted["passed"] = bool(adjusted_results) and all(
                isinstance(result, dict) and result.get("passed") is True
                for result in adjusted_results
            )
        return adjusted

    def _monitor_run(self, run_id: str, runtime_engine):
        thread = getattr(runtime_engine, "macro_thread", None)
        if thread is not None:
            thread.join()
        else:
            while getattr(runtime_engine, "is_running", False):
                time.sleep(0.05)

        with self._changed:
            pending_record = self._runs.get(run_id)
            while pending_record and pending_record.get("_stop_in_progress"):
                self._changed.wait(timeout=0.1)
                pending_record = self._runs.get(run_id)
            stopped = bool((pending_record or {}).get("stop_requested"))
            success_conditions = (
                [] if stopped
                else list((pending_record or {}).get("success_conditions") or [])
            )

        verification = None
        verification_error = None
        if success_conditions:
            try:
                verifier = getattr(runtime_engine, "verify_conditions", None)
                if verifier is None:
                    raise RuntimeError("이 실행 엔진은 종료 조건 검증을 지원하지 않습니다.")
                verification = verifier(success_conditions)
                verification = self._apply_success_trigger_modes(runtime_engine, verification)
            except Exception as exc:
                verification_error = str(exc)

        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return
            stop_note = getattr(runtime_engine, "stop_note", "")
            if record.get("stop_requested"):
                status = "stopped"
            elif record.get("failure_message"):
                status = "failed"
            elif success_conditions and verification_error:
                status = "completed_unverified"
            elif success_conditions and verification and verification.get("passed"):
                status = "succeeded"
            elif success_conditions:
                status = "verification_failed"
            elif stop_note:
                # 실패도 끝까지 한 것도 아니다 - 조건을 기다리다 시간이 지나 정지했다(사람 실행의 실행 기록과 같은 말).
                status = "stopped"
                record["_stop_reason"] = f"{stop_note}."
                record["stopped_by"] = runtime_engine.STOP_BY_TIMEOUT
            else:
                status = "completed"
            record["status"] = status
            record["finished_at"] = time.time()
            record["duration_seconds"] = self._elapsed_duration(record)
            record["output_variables"] = copy.deepcopy(getattr(runtime_engine, "variables", {}))
            output_values = {}
            output_errors = []
            for output_name, rule in (record.get("output_schema") or {}).items():
                rule = rule if isinstance(rule, dict) else {"variable": str(rule)}
                source = rule.get("source", "variable")
                if source != "variable":
                    output_errors.append({
                        "name": output_name, "error": f"지원하지 않는 출력 source입니다: {source}"})
                    continue
                variable_name = rule.get("variable") or output_name
                if variable_name not in getattr(runtime_engine, "variables", {}):
                    output_errors.append({
                        "name": output_name, "error": f"결과 변수를 찾을 수 없습니다: {variable_name}"})
                    continue
                output_values[output_name] = copy.deepcopy(runtime_engine.variables[variable_name])
            record["outputs"] = output_values
            record["output_errors"] = output_errors
            if output_errors and status in ("completed", "succeeded"):
                # 출력 스키마는 호출자가 요구한 결과 계약이다. 실행 동작만 끝났다고
                # 결과가 비어 있는 응답까지 성공으로 보내면 에이전트가 틀린 값을 믿는다.
                status = "failed"
                record["status"] = status
                names = ", ".join(str(item.get("name") or "결과") for item in output_errors)
                record["failure_message"] = f"요청한 실행 결과를 만들지 못했습니다: {names}"
                record["last_message"] = record["failure_message"]
            record["verification"] = copy.deepcopy(verification)
            if verification_error:
                record["verification"] = {"passed": None, "error": verification_error}
            record["checkpoint"] = None
            if status == "stopped" and record.get("_stop_reason"):
                record["last_message"] = record["_stop_reason"]
            if status in ("completed", "succeeded") and record.get("last_message") in ("실행 중", "실행 준비 중"):
                record["last_message"] = "매크로 실행이 완료되었습니다."
            elif status == "verification_failed":
                record["last_message"] = "매크로 실행은 끝났지만 성공 조건을 통과하지 못했습니다."
            elif status == "completed_unverified":
                record["last_message"] = "매크로 실행은 끝났지만 성공 여부를 확인하지 못했습니다."
            if stop_note and status in ("succeeded", "verification_failed", "completed_unverified"):
                record["last_message"] = f"{stop_note}. {record.get('last_message') or ''}".strip()
            # ⚠️ 멈추지 않은 문제(실패했지만 계속 간 단계·시간이 지나 넘어간 기다리기, 4차 점검 A2). 상태는 그대로 두고
            # 결과에 붙여 AI·명령줄이 '그냥 성공'으로 받아들이지 않게 한다.
            summary = getattr(runtime_engine, "run_issue_summary", None)
            issues = summary() if callable(summary) else None
            if isinstance(issues, dict) and (issues.get("errors") or issues.get("skips") or issues.get("warnings")):
                record["issues"] = issues
                if status in ("completed", "succeeded", "completed_unverified"):
                    from backend.run_journal import issue_parts
                    parts = issue_parts(issues)
                    record["last_message"] = f"{record.get('last_message') or '매크로 실행이 끝났습니다.'} 확인할 것: {' · '.join(parts)}"
            if status == "verification_failed":
                record["failure"] = self._failure_details(
                    record["last_message"], category="screen_state",
                    failure={"kind": "verification_failed", "mark": []})
            elif status == "completed_unverified":
                record["failure"] = self._failure_details(
                    verification_error or record["last_message"], category="runtime")
            elif status == "failed" and not record.get("failure"):
                record["failure"] = self._failure_details(
                    record.get("failure_message") or record.get("last_message"))
            if self._active_run_id == run_id:
                self._active_run_id = None
                self._active_engine = None
            self._changed.notify_all()
            snapshot = copy.deepcopy(record)
        self._notify("finished", snapshot)

    def _public(self, record: Dict[str, Any], log_limit: int = 80, detail: str = "full") -> Dict[str, Any]:
        """밖으로 나가는 실행 기록의 **유일한 문**. 저장한 자격증명·비밀 입력 값을 가린다(라운드 5).

        예전엔 AI가 시작한 실행에서 '알림' 문구나 '없는 프로그램 실행'의 실패 자세히에 펼친 `${비밀:이름}`
        값이 그대로 남아, 실행이 실패하면 기본 읽기(compact)로도 AI에게 갔다(실측). 사람 실행은 서버가
        상태줄·실패 자료에서 가렸지만 이 길만 빠져 있었다. 가리다 터지면 글 기록을 빼고 보낸다."""
        public = self._public_record(record, log_limit, detail)
        scrub = self.scrub
        if scrub is None:
            return public
        try:
            return scrub(public)
        except Exception:
            for key in ("logs", "failure", "issues", "checkpoint", "verification"):
                public.pop(key, None)
            public["last_message"] = "기록을 가리지 못해 내용을 전송하지 않습니다."
            return public

    @staticmethod
    def _public_record(
        record: Dict[str, Any], log_limit: int = 80, detail: str = "full",
    ) -> Dict[str, Any]:
        public = copy.deepcopy(record)
        public.pop("_secret_values", None)
        public.pop("stop_requested", None)
        public.pop("_stop_in_progress", None)
        public.pop("failure_message", None)
        public.pop("_rehearsal_question_seq", None)
        public.pop("_rehearsal_origin", None)
        public.pop("_history_macro", None)
        public.pop("_owner", None)
        public.pop("_checkpoint_occurrences", None)
        public.pop("_duration_started_monotonic", None)
        public.pop("_stop_reason", None)
        if isinstance(public.get("checkpoint"), dict):
            public["checkpoint"].pop("_view_delivered", None)
            public["checkpoint"].pop("capture_window", None)
            public["checkpoint"].pop("_view_count", None)
            public["checkpoint"].pop("_engine_checkpoint_id", None)
        logs = public.get("logs") or []
        public["logs"] = logs[-max(1, min(int(log_limit), 200)):]
        if detail == "compact" and public.get("status") in TERMINAL_STATUSES:
            succeeded = public.get("status") in {"completed", "succeeded"}
            keep = {
                "run_id", "macro", "workflow_fingerprint", "mode", "status",
                "recovery_recipe_id",
                "duration_seconds", "outputs", "output_errors", "output_variables",
                "verification", "failure", "metrics", "last_message", "finished_at", "issues",
            }
            if not succeeded:
                keep.add("logs")
            public = {key: value for key, value in public.items() if key in keep}
            if succeeded:
                for noisy in ("failure", "verification", "output_errors"):
                    if not public.get(noisy):
                        public.pop(noisy, None)
        return public

    def get_run(self, run_id: str, log_limit: int = 80, detail: str = "full") -> Dict[str, Any]:
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                raise AgentRuntimeError("run_not_found", f"실행 기록을 찾을 수 없습니다: {run_id}", 404)
            engine = self._external.get(run_id)
            if (engine is not None and record.get("status") == "running"
                    and not getattr(engine, "is_running", False)):
                # 사람이 시작한 실행은 이 기록이 끝을 모른다. 판단 뒤 실행이 이어지다 끝났으면 여기서 닫는다.
                record["status"] = "stopped"
                record["last_message"] = "사용자가 시작한 실행이 끝났습니다."
            return self._public(record, log_limit, detail)

    @staticmethod
    def _engine_still_active(engine) -> bool:
        if engine is None:
            return False
        if getattr(engine, "is_running", False):
            return True
        return any(thread is not None and thread.is_alive()
                   for thread in (getattr(engine, "macro_thread", None),
                                  getattr(engine, "condition_thread", None)))

    def external_judgment_publisher(self, engine):
        """사람이 시작한 실행의 엔진에 connected_agent 창구로 붙일 함수.

        판단이 나면 그 실행의 기록(시작한 쪽: 사용자)을 attention_required로 올려, 연결된 AI가
        get_active_run → get_run/observe_checkpoint → submit_decision으로 답하게 한다. AI 실행과 같은 도구다."""
        def publish(checkpoint):
            run_id = str(getattr(engine, "run_id", "") or "")
            if not run_id:
                return
            with self._lock:
                if run_id not in self._runs:
                    if checkpoint is None:
                        return
                    self._runs[run_id] = {
                        "run_id": run_id, "macro": str(getattr(engine, "macro_name", "") or ""),
                        "mode": "live", "status": "running", "initiator": "사용자",
                        "started_at": time.time(), "checkpoint": None, "progress": {}, "logs": [],
                        "last_message": "사용자가 시작한 실행입니다.", "failure": None,
                        "outputs": {}, "output_variables": None, "available_signals": [],
                        "available_checkpoints": [],
                        "metrics": {"agent_checkpoints": 0, "agent_decisions": 0, "screen_captures": 0},
                    }
                    while len(self._runs) > self.history_limit:
                        oldest = next(iter(self._runs))
                        if oldest == self._active_run_id or oldest == run_id:
                            break
                        self._runs.pop(oldest, None)
                        self._external.pop(oldest, None)
                self._external[run_id] = engine
            self._set_checkpoint(run_id, checkpoint)
            if checkpoint is None:
                with self._lock:
                    record = self._runs.get(run_id)
                    if record and not getattr(engine, "is_running", False):
                        record["status"] = "stopped"
                        record["last_message"] = "사용자가 시작한 실행이 끝났습니다."
                    self._changed.notify_all()
        return publish

    def _active_external_record(self):
        for run_id in reversed(list(self._external)):
            record = self._runs.get(run_id)
            engine = self._external.get(run_id)
            if (record and record.get("status") == "attention_required"
                    and getattr(engine, "is_running", False)):
                return record
        return None

    def get_active_run(self, include_external: bool = False) -> Optional[Dict[str, Any]]:
        """include_external=True(AI가 부르는 조회): AI 실행이 없으면 사람 실행이 연결된 AI에게 낸 판단도 돌려준다."""
        with self._lock:
            if not self._active_run_id:
                external = self._active_external_record() if include_external else None
                return self._public(external, 20) if external else None
            record = self._runs.get(self._active_run_id)
            if (record and record.get("status") in TERMINAL_STATUSES
                    and not self._engine_still_active(self._active_engine)):
                self._active_run_id = None
                self._active_engine = None
                return None
            return self._public(record, 20) if record else None

    def has_active_run(self) -> bool:
        return self.get_active_run() is not None

    def wait_for_run(self, run_id: str, timeout: float, detail: str = "full") -> Dict[str, Any]:
        deadline = time.monotonic() + max(0.0, float(timeout))
        with self._changed:
            while True:
                record = self._runs.get(run_id)
                if not record:
                    raise AgentRuntimeError("run_not_found", f"실행 기록을 찾을 수 없습니다: {run_id}", 404)
                if record.get("status") in RETURNABLE_STATUSES:
                    return self._public(record, detail=detail)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return self._public(record, detail=detail)
                self._changed.wait(timeout=min(remaining, 1.0))

    def stop_run(self, run_id: str, caller: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                raise AgentRuntimeError("run_not_found", f"실행 기록을 찾을 수 없습니다: {run_id}", 404)
            self._check_owner(record, caller)
            if record.get("status") in TERMINAL_STATUSES:
                return self._public(record)
            if run_id != self._active_run_id or self._active_engine is None:
                raise AgentRuntimeError("run_not_active", "이 실행은 현재 활성 상태가 아닙니다.", 409)
            if record.get("_stop_in_progress"):
                raise AgentRuntimeError("stop_in_progress", "이 실행을 이미 중지하고 있습니다.", 409)
            runtime_engine = self._active_engine
            if not getattr(runtime_engine, "is_running", False):
                # 실행 스레드는 이미 자연 종료했고 감시 스레드가 최종 상태를 기록하는
                # 짧은 구간이다. 여기서 stop_requested를 세우면 실제 완료를 사용자 중지로
                # 뒤집어 실행 이력과 성공 통계가 거짓이 된다.
                runtime_engine = None
            else:
                record["_stop_in_progress"] = True
        if runtime_engine is None:
            return self.wait_for_run(run_id, 5.5)
        try:
            runtime_engine.stop_macro()
        except Exception as exc:
            with self._lock:
                current = self._runs.get(run_id)
                if current:
                    current.pop("_stop_in_progress", None)
                    current["stop_requested"] = False
                    current["last_message"] = f"중지 요청에 실패해 실행 상태를 계속 확인합니다: {exc}"
                    self._changed.notify_all()
            raise AgentRuntimeError(
                "stop_failed", f"매크로를 중지하지 못했습니다: {exc}", 503) from exc
        with self._lock:
            current = self._runs.get(run_id)
            if current:
                current["stop_requested"] = True
                current.pop("_stop_in_progress", None)
                self._changed.notify_all()
        return self.wait_for_run(run_id, 5.5)

    def stop_active(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            run_id = self._active_run_id
        return self.stop_run(run_id) if run_id else None

    def _active_control(self, method_name: str) -> bool:
        with self._lock:
            runtime_engine = self._active_engine
        if runtime_engine is None:
            return False
        method = getattr(runtime_engine, method_name, None)
        return bool(method()) if method else False

    def pause_active(self) -> bool:
        return self._active_control("pause_macro")

    def resume_active(self) -> bool:
        return self._active_control("resume_macro")

    def toggle_pause_active(self) -> bool:
        return self._active_control("toggle_pause")

    def send_signal(self, name: str, status: str = "ok", message: str = "") -> Dict[str, Any]:
        with self._lock:
            run_id = self._active_run_id
            runtime_engine = self._active_engine
            engine_running = bool(
                runtime_engine is not None
                and getattr(runtime_engine, "is_running", False)
            )
        if not run_id or runtime_engine is None or not engine_running:
            raise AgentRuntimeError("no_active_run", "신호를 받을 에이전트 매크로가 실행 중이 아닙니다.", 409)
        accepted = runtime_engine.receive_signal(name, status or "ok", message or "")
        if not accepted:
            raise AgentRuntimeError(
                "unknown_signal", f"현재 매크로에 정의되지 않은 신호입니다: {name}", 400)
        return {"status": "received", "run_id": run_id, "name": name,
                "signal_status": status or "ok"}

    def _check_owner(self, record: Dict[str, Any], caller: Optional[str]):
        owner = record.get("_owner")
        if owner and caller and caller != "local" and caller != owner:
            raise AgentRuntimeError(
                "run_owner_mismatch", "이 실행은 다른 AI 연결이 시작했습니다. 실행을 시작한 AI나 사용자만 답하거나 정지할 수 있습니다.", 403)

    def submit_decision(
        self, run_id: str, checkpoint_id: str, detected: Optional[bool] = None, message: str = "",
        values: Optional[Dict[str, Any]] = None, *, value: Any = None, cannot_decide: bool = False,
        caller: Optional[str] = None,
    ) -> Dict[str, Any]:
        """연결된 AI의 판단 답. boolean 판단은 detected(예전 그대로), 다른 형식은 value.
        cannot_decide=True는 '판단할 수 없음' - 실행은 '아니오'로 가지 않고 판단 실패로 멈춘다."""
        typed_value = value      # 아래의 values 검사 반복문이 value라는 이름을 다시 쓴다
        with self._lock:
            record = self._runs.get(run_id)
            if not record:
                raise AgentRuntimeError("run_not_found", f"실행 기록을 찾을 수 없습니다: {run_id}", 404)
            external_engine = self._external.get(run_id)
            self._check_owner(record, caller)
            if external_engine is None and (run_id != self._active_run_id or self._active_engine is None):
                raise AgentRuntimeError("run_not_active", "이 실행은 현재 활성 상태가 아닙니다.", 409)
            checkpoint = record.get("checkpoint")
            if not checkpoint or record.get("status") != "attention_required":
                raise AgentRuntimeError("no_checkpoint", "이 실행은 AI 판단을 기다리고 있지 않습니다.", 409)
            if checkpoint.get("checkpoint_id") != checkpoint_id:
                raise AgentRuntimeError(
                    "checkpoint_mismatch", "현재 대기 중인 체크포인트 ID와 일치하지 않습니다.", 409)
            runtime_engine = external_engine if external_engine is not None else self._active_engine
            engine_checkpoint_id = checkpoint.get("_engine_checkpoint_id") or checkpoint_id
            names = checkpoint.get("variable_names")
            available_variables = set(names) if isinstance(names, list) else set(
                (checkpoint.get("variables") or getattr(runtime_engine, "variables", {}) or {}).keys())
            # 검사와 엔진 전달 사이에 잠금을 놓으면 같은 체크포인트에 대한 두 응답이
            # 모두 통과해 엔진의 단일 판단 슬롯을 덮어쓸 수 있다. 공개 상태를 해제할
            # 때까지 한 임계 구역으로 묶어 첫 응답만 효력이 있게 한다.
            if values is not None and not isinstance(values, dict):
                raise AgentRuntimeError(
                    "invalid_decision_values", "체크포인트 변수 값은 이름:숫자 객체여야 합니다.")
            if checkpoint.get("kind") == "rehearsal_condition" and values:
                raise AgentRuntimeError(
                    "invalid_decision_values", "리허설 조건 응답에는 변수 값을 적용할 수 없습니다.")
            normalized_values = {}
            unknown_values = sorted(set(values or {}) - available_variables)
            if unknown_values:
                raise AgentRuntimeError(
                    "unknown_decision_variables",
                    "현재 체크포인트에 없는 변수입니다: " + ", ".join(unknown_values),
                )
            for name, value in (values or {}).items():
                try:
                    parsed = float(value)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise AgentRuntimeError(
                        "invalid_decision_values", f"변수 '{name}'에는 유한한 숫자가 필요합니다.") from exc
                if isinstance(value, bool) or not math.isfinite(parsed):
                    raise AgentRuntimeError(
                        "invalid_decision_values", f"변수 '{name}'에는 유한한 숫자가 필요합니다.")
                normalized_values[name] = parsed
            output = checkpoint.get("output") or {"type": "boolean"}
            answer = None
            if checkpoint.get("kind") == "rehearsal_condition":
                if not isinstance(detected, bool):
                    raise AgentRuntimeError("invalid_decision_value", "리허설 조건에는 detected(참/거짓)로 답하세요.")
            elif not cannot_decide:
                if output.get("type", "boolean") == "boolean":
                    if typed_value is not None and detected is not None and typed_value != detected:
                        raise AgentRuntimeError("invalid_decision_value", "detected와 value가 서로 다릅니다.")
                    raw = detected if detected is not None else typed_value
                else:
                    if detected is not None:
                        raise AgentRuntimeError(
                            "invalid_decision_value",
                            f"이 판단은 {output.get('type')} 형식입니다 - detected가 아니라 value로 답하세요.")
                    raw = typed_value
                answer, problem = judgment.validate_answer(output, raw)
                if problem:
                    # 형식이 틀린 답은 받지 않고 돌려보낸다(판단은 아직 열려 있다 - AI가 고쳐 다시 보낼 수 있다).
                    raise AgentRuntimeError("invalid_decision_value", problem)
            if checkpoint.get("kind") == "rehearsal_condition":
                runtime_engine.dry_run_answer = bool(detected)
                accepted = True
            else:
                accepted = runtime_engine.receive_agent_decision(
                    engine_checkpoint_id, answer if isinstance(answer, bool) else None,
                    message or "", normalized_values, value=answer,
                    status="cannot_decide" if cannot_decide else "decided", executor="connected_agent")
            if not accepted:
                raise AgentRuntimeError(
                    "checkpoint_rejected", "AI 판단을 실행 엔진이 받지 못했습니다.", 409)
            # 엔진도 깨어나면서 None을 발행하지만, 제출 직후 조회가 이미 답한 질문을
            # 다시 보지 않도록 여기서 동기적으로 공개 대기 상태를 해제한다.
            current = self._runs.get(run_id)
            if current and current.get("status") == "attention_required":
                current["checkpoint"] = None
                current["status"] = "running"
                metrics = current.setdefault("metrics", {})
                metrics["agent_decisions"] = int(metrics.get("agent_decisions") or 0) + 1
                self._changed.notify_all()
        received = {
            "status": "decision_received", "run_id": run_id, "checkpoint_id": checkpoint_id,
            "result": "cannot_decide" if cannot_decide else "decided",
        }
        if (checkpoint.get("output") or {}).get("type", "boolean") == "boolean" and not cannot_decide:
            received["detected"] = bool(answer if checkpoint.get("kind") != "rehearsal_condition" else detected)
        elif not cannot_decide:
            received["value"] = answer
        return received
