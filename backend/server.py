# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import asyncio
import hashlib
import sys
import json
import copy
import contextvars
import uuid
import collections
import threading
import time
import tempfile
import ctypes   # 창 스타일 조작(오버레이·마커)에 쓴다. 예전에는 필요한 함수 안에서만
               # import해서, 다른 함수의 ctypes 사용이 NameError로 죽고 except에 삼켜졌다.
import secrets
from datetime import datetime
from functools import wraps
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, PlainTextResponse, JSONResponse, Response
from pydantic import BaseModel, Field, StrictBool, StrictFloat, StrictInt, StrictStr
from typing import Annotated, List, Dict, Any, Optional, Union
import os

_StrictNumber = Union[StrictInt, StrictFloat]
_NonNegativeStrictInt = Annotated[StrictInt, Field(ge=0)]
_NonNegativeStrictNumber = Annotated[_StrictNumber, Field(ge=0)]
_AgentWaitSeconds = Annotated[_StrictNumber, Field(ge=0, le=3600)]
_RecordingCountdownSeconds = Annotated[_StrictNumber, Field(ge=0, le=10)]
_ObserveWidth = Annotated[StrictInt, Field(ge=160, le=2560)]
_HashDistance = Annotated[StrictInt, Field(ge=0, le=16)]
_ConditionThreshold = Annotated[_StrictNumber, Field(ge=0.1, le=1)]
_ConditionPollSeconds = Annotated[_StrictNumber, Field(ge=0.05)]

from macro_core import MacroEngine, KEY_CAPTURE_RESERVED_KEYS, normalize_key_name
from macro_core import expression_wait_seconds, mouse_event_point
from macro_core import DEFAULT_ACTION_NAMES, OCR_LAYOUTS
from macro_core import unit_to_seconds_multiplier
from macro_core import parse_weekdays, weekday_label
from macro_core import condition_needs_full_ocr
import macro_core as _macro_core   # 실행 중 동작 기본값(set_run_defaults·run_overrides_from)
import script_format
import workflow_inputs
import window_utils
import irreversible
from variable_expressions import VariableExpressionError, validate_variable_expression
from .agent_runtime import AgentRuntime, AgentRuntimeError
from .agent_workflows import AgentWorkflowStore, MASKED_COPY_NOTE, WorkflowStoreError, metadata_safety_lowered
# Playwright는 실제로 브라우저를 열 때만 불러온다(managed_browser._start_playwright) - 이 줄은 목록만 읽는다.
from .managed_browser import OPS as MANAGED_BROWSER_OPS, TARGET_KINDS as MANAGED_TARGET_KINDS
from .managed_browser import name_optional as managed_name_optional
from .app_browser import AppBrowser, AppBrowserError, REHEARSAL_MODES
from .web_servers import WebServerManager, WebServerError
from .agent_authoring import AgentAuthoringRuntime, AuthoringError
from .hybrid_sessions import HybridSessionManager, HybridSessionError
from .hybrid_trace import TraceStore, TraceError
from .judgment_desk import HumanJudgmentDesk, JudgmentDeskError
from .remote_answer import TelegramAnswerer
from . import input_watch
from . import ai_call_budget
from . import ui_language
from . import native_text
from . import ai_app_restart
from .crash_log import CrashLog
from . import launch_guard
import release_notes
from . import workflow_bundle
from .computer_use.library import CULibrary
from .simple_workflows import SimpleWorkflowCompileError
from .computer_use import fragment as cu_fragment
from .computer_use.review import ReviewError as CUReviewError
from .computer_use import review as cu_review_mod
from . import trace_conversion as cu_trace_conversion
from .hybrid_trace_compiler import TraceCompiler, TraceCompileError
from .hybrid_observation import redact_text as _hybrid_redact_text, safe_url as _hybrid_safe_url
from .agent_connections import (AgentConnectionManager, AgentConnectionError,
                                _tokens_match as _agent_tokens_match)
from .agent_metrics import AgentMetricsStore
from .agent_recovery import RecoveryRecipeStore, RecoveryRecipeError
from .workflow_verifications import (
    BehaviorFingerprintCache, WorkflowVerificationError, WorkflowVerificationStore, behavior_fingerprint,
)
from .prompt_scheduler import (
    PromptScheduleStore, PromptScheduler, PromptScheduleError, next_run_at)
from .agent_run_approvals import (
    AgentRunApprovalStore, RunApprovalError, fill_inputs_for_display, input_bound_steps, inputs_digest,
    is_shell_action, summarize_macro)
from .agent_write_approvals import (
    AgentWriteApprovalStore, WriteApprovalError, MODES as AGENT_WRITE_MODES,
    build_summary as _write_review_summary, normalize_mode as _normalize_write_mode)
from . import execution_overlay_window
from . import notifier
from . import app_notifier
from . import outbound_log
from . import store_updates
from . import startup_launch
from . import tray_icon
from . import diagnostics
from . import failure_package
from . import simple_mode
from .workflow_versions import VersionStore, VersionError
from .agent_repair import RepairStore, RepairError
from . import session_secret, recording_media, recording_video
_scenes = recording_media.library
from . import data_backup
from .credentials import CredentialStore, CredentialError, MaskedValueError, has_masked_keys, restore_masked
from .headless_judge import HeadlessJudge, JudgeError, PROVIDERS as HEADLESS_PROVIDERS, LABELS as HEADLESS_LABELS
from .undo_history import (
    UndoHistory, SCOPES as UNDO_SCOPES, SCOPE_LABELS as UNDO_SCOPE_LABELS,
    TAB_SCOPES as UNDO_TAB_SCOPES, _changed_regions)

app = FastAPI()

# 경로는 두 종류로 나뉜다. 예전에는 BASE_DIR 하나가 둘 다 겸했는데, 패키징하면 설치 폴더가
# 읽기 전용이 되어 저장이 통째로 실패한다(MSIX는 패키지 안 쓰기를 금지하고, PyInstaller
# onefile은 매 실행마다 지워지는 임시 폴더에 풀린다). 그래서:
#
#   BASE_DIR  - 읽기 전용. 프로그램이 들고 다니는 파일(frontend/, SCRIPT_FORMAT.md).
#               패키징되면 PyInstaller가 풀어놓은 위치(sys._MEIPASS)를 가리킨다.
#   DATA_DIR  - 쓰기. 사용자가 만든 것(매크로, 설정, 자동저장). 설치 폴더 바깥이라
#               프로그램을 지우거나 업데이트해도 남는다.
#
# 새 코드에서 경로를 만들 때는 "이건 프로그램 파일인가, 사용자 것인가"만 판단하면 된다.
if getattr(sys, 'frozen', False):
    # PyInstaller. onefile이면 _MEIPASS(임시 해제 폴더), onedir이면 exe 옆.
    BASE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(sys.executable)))
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FRONTEND_DIR = os.path.join(BASE_DIR, 'frontend')


APP_NAME = "Ornel"   # 제품명. 창 제목·로그·저장 폴더가 전부 이걸 따른다.

# 예전에 쓰던 제품명들. 저장 폴더가 %LOCALAPPDATA%\<제품명>이므로, 이름을 바꾸면
# 사용자가 만들어 둔 매크로가 예전 이름 폴더에 남는다 - _migrate_legacy_saves가
# 여기 적힌 이름들을 찾아 한 번 복사해 온다. 이름을 또 바꾸면 여기에 추가하면 된다.
# **APP_NAME과 같은 이름을 넣으면 안 된다** - 같은 경로가 되어 복사가 통째로 건너뛰어진다.
LEGACY_APP_NAMES = ("AutoMouse",)

# 개발할 때 쓰라고 열어둔 문. 이걸 켜두면 테스트 매크로가 실제 사용 폴더에 섞이지 않는다.
# 이름을 바꾼 뒤에도 예전 변수명을 계속 받는다 - 이미 그걸 써오던 스크립트를 깨지 않는다.
_DATA_DIR_OVERRIDE = os.environ.get('ORNEL_DATA_DIR') or os.environ.get('AUTOMOUSE_DATA_DIR')


def _resolve_data_dir():
    """사용자 데이터를 둘 곳을 정한다. 우선순위는 개발용 지정 > OS 표준 위치 > 예전 위치."""
    if _DATA_DIR_OVERRIDE:
        return os.path.abspath(_DATA_DIR_OVERRIDE)

    # Windows 표준 위치. LOCALAPPDATA는 로밍되지 않으므로 PC에 묶인 데이터에 맞다.
    local_appdata = os.environ.get('LOCALAPPDATA')
    if local_appdata and os.path.isdir(local_appdata):
        return os.path.join(local_appdata, APP_NAME)

    # 둘 다 없으면(비Windows 등) 예전처럼 소스 폴더 옆에 둔다. 동작이 바뀌지 않는 쪽으로.
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


DATA_DIR = _resolve_data_dir()
SAVES_DIR = os.path.join(DATA_DIR, 'saves')
os.makedirs(SAVES_DIR, exist_ok=True)
LOGS_DIR = os.path.join(DATA_DIR, 'logs')
# 🛟 안전 모드(`Ornel.exe --safe-mode`, 4차 점검 F1) - 예약·텔레그램·매크로 단축키·브라우저 미리 켜기를 끈 채 켠다.
# 명령 프롬프트 없이도 켤 수 있다(2026-11-28): Ctrl을 누른 채 켜기(ctrl), 연달아 켜자마자 꺼진 뒤(crash_loop),
# 앱 안의 '🛟 안전 모드로 다시 켜기'(manual). 어느 길로 켰는지는 화면의 안전 모드 띠가 알린다.
SAFE_MODE = os.environ.get("ORNEL_SAFE_MODE") == "1"
SAFE_MODE_REASON = (os.environ.get("ORNEL_SAFE_MODE_REASON") or "arg") if SAFE_MODE else ""
STATUS_LOG_PATH = os.path.join(LOGS_DIR, 'ornel-status.jsonl')


def _atomic_write_json(path, data, *, indent=None, default=None):
    """Write JSON beside its destination, then replace the old file in one operation."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            fd = -1  # fdopen owns it from here
            json.dump(data, f, ensure_ascii=False, indent=indent, default=default)
            f.flush()
            os.fsync(f.fileno())
        window_utils.retry_locked(os.replace, tmp_path, path)
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _atomic_write_text(path, text):
    """Write UTF-8 text completely before replacing an existing destination."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        window_utils.retry_locked(os.replace, tmp_path, path)
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _legacy_saves_candidates(here=None, local_appdata=None):
    """저장 파일을 찾아볼 예전 위치들을 앞쪽 우선순위로 돌려준다.

    인자는 시험에서 임시 폴더를 넣어보려고 열어둔 것이다 - 실제 실행에서는 둘 다
    생략하고 지금 실행 위치와 %LOCALAPPDATA%를 쓴다."""
    if here is None:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if local_appdata is None:
        local_appdata = os.environ.get('LOCALAPPDATA')
    candidates = [os.path.join(here, 'saves')]
    if local_appdata:
        for legacy_name in LEGACY_APP_NAMES:
            candidates.append(os.path.join(local_appdata, legacy_name, 'saves'))
    return candidates


def _migrate_legacy_saves():
    """예전 위치에 있던 저장 파일을 새 위치로 한 번 복사한다.

    찾아보는 곳이 둘이다.
      1) 소스 폴더 옆 `saves/`             - 설치 폴더에 저장하던 시절
      2) `%LOCALAPPDATA%\\<옛 제품명>`      - 제품 이름을 바꾸기 전
    **2번이 특히 중요하다.** 이름을 바꿨다고 사용자가 만들어 둔 매크로가 사라진 것처럼
    보이면 그건 이름 변경이 아니라 데이터 손실이다.

    2번 후보는 반드시 **옛** 이름이어야 한다. 예전에는 여기서 APP_NAME과 같은 이름을
    적어 두는 바람에 후보 경로가 지금 폴더와 완전히 같아졌고, 바로 아래 "같은 경로면
    건너뛴다" 검사에 걸려 **이름 변경 마이그레이션이 한 번도 실행되지 않았다.**
    옛 이름으로 쓰던 사용자는 새 버전을 켜면 매크로 목록이 텅 빈 채로 보였다.

    옮기지 않고 **복사**한다 - 실패했을 때 원본이 남아 있어야 하고, 아직 예전 버전을
    실행할 수도 있기 때문이다. 새 위치가 이미 쓰이고 있으면(파일이 하나라도 있으면)
    아무것도 하지 않는다. 사용자가 새로 만든 것을 옛 파일로 덮는 일은 없어야 한다.
    """
    candidates = _legacy_saves_candidates()

    try:
        if os.listdir(SAVES_DIR):
            return  # 새 위치에 이미 뭔가 있다. 건드리지 않는다.
    except OSError:
        return

    for legacy_dir in candidates:
        if os.path.abspath(legacy_dir) == os.path.abspath(SAVES_DIR):
            continue   # 예전 위치를 그대로 쓰는 경우(폴백 경로). 옮길 것이 없다.
        if not os.path.isdir(legacy_dir):
            continue
        try:
            import shutil
            shutil.copytree(legacy_dir, SAVES_DIR, dirs_exist_ok=True)
            print(f"[{APP_NAME}] 저장 폴더를 이동했습니다: {legacy_dir} -> {SAVES_DIR}"
                  f" (원본은 삭제하지 않았습니다)")
            return   # 한 곳만 가져온다. 여러 곳을 섞으면 어느 것이 최신인지 알 수 없다.
        except Exception as e:
            # 복사에 실패해도 앱은 떠야 한다. 다음 후보를 시도하고, 없으면 빈 폴더로 시작한다.
            print(f"[{APP_NAME}] 기존 저장 폴더 복사 실패({legacy_dir}: {e})")


# 데이터 폴더를 따로 정한 실행(시험·개발)에는 사용자의 옛 매크로를 복사하지 않는다.
if not _DATA_DIR_OVERRIDE:
    _migrate_legacy_saves()

RECENT_FILES_PATH = os.path.join(SAVES_DIR, 'recent_files.json')

# AI 에이전트 전용 API는 localhost에만 열려 있어도 별도 인증을 둔다. 브라우저의 악성 페이지가
# CORS 우회나 로컬 요청을 통해 실제 마우스/키보드를 움직이는 것은 피해가 너무 크기 때문이다.
# MCP/CLI 브리지는 같은 Windows 사용자 계정의 이 파일을 읽어 Bearer 토큰으로 사용한다.
AGENT_TOKEN_PATH = os.path.join(DATA_DIR, 'agent_token')

def _load_or_create_agent_token():
    env_token = (os.environ.get('ORNEL_AGENT_TOKEN') or '').strip()
    if env_token:
        return env_token
    try:
        with open(AGENT_TOKEN_PATH, 'r', encoding='utf-8') as f:
            token = f.read().strip()
        if token:
            return token
    except OSError:
        pass
    token = secrets.token_urlsafe(32)
    _write_agent_token(token)
    return token


def _write_agent_token(token):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = AGENT_TOKEN_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(token)
        # 이 토큰이 반쪽만 남으면 다음 실행에서 빈 값으로 읽혀 새 토큰이 생기고,
        # 이미 연결해 둔 AI는 전부 401로 떨어진다.
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, AGENT_TOKEN_PATH)


def _rotate_agent_token():
    """🛑 전부 끊기 때 명령줄 열쇠를 새로 만든다(2026-12-02 보안 검토 보완) - 로그·복사본 등으로 새어 나간 옛 열쇠는
    다시 열어도 통하지 않는다. 같은 계정의 프로그램은 새 열쇠도 파일에서 읽을 수 있어 잠금(local_key_locked)이 함께 간다.
    환경 변수로 받은 열쇠면 파일을 건드리지 않고 이 실행 동안만 바꾼다."""
    global _AGENT_TOKEN
    token = secrets.token_urlsafe(32)
    if not (os.environ.get('ORNEL_AGENT_TOKEN') or '').strip():
        _write_agent_token(token)
    _AGENT_TOKEN = token

_AGENT_TOKEN = _load_or_create_agent_token()
agent_connections = AgentConnectionManager(DATA_DIR, BASE_DIR)
agent_metrics_store = AgentMetricsStore(os.path.join(DATA_DIR, "agent_metrics.sqlite3"))
recovery_recipe_store = RecoveryRecipeStore(os.path.join(DATA_DIR, "agent_recovery_recipes.json"))
# ✅ 버전마다 "실제로 돌려서 결과까지 확인했나"(backend/workflow_verifications.py). 쓸 때만 파일이 생긴다.
workflow_verification_store = WorkflowVerificationStore(os.path.join(DATA_DIR, "workflow_verifications.json"))
# 🪟 Ornel 창 안의 브라우저(backend/app_browser.py). 하나뿐이다 - 사용자가 보는 칸도, 매크로의
# backend="app" 단계도, AI 실행도 같은 페이지를 쓴다. 만들 때는 Edge를 켜지 않는다.
app_browser = AppBrowser(profile_dir=os.path.join(DATA_DIR, "app_browser_webview"))


def _main_window_hwnd():
    """앱 브라우저를 끼워 넣을 Ornel 본창. 창이 없는 실행(시험 서버 등)이면 None - 그때는 창으로 띄운다."""
    win = globals().get("webview_window")
    if win is None:
        return None
    try:
        return int(win.native.Handle.ToInt64())
    except Exception:
        return None


app_browser.host_hwnd_provider = _main_window_hwnd
# 🌐 브라우저 패널의 서버 목록(backend/web_servers.py). 명령은 앱을 끌 때 함께 끈다.
web_servers = WebServerManager(os.path.join(DATA_DIR, "web_servers.json"))
# 연결된 AI가 처음 돌리는 매크로는 사람이 한 번 보고 허락해야 한다
# (backend/agent_run_approvals.py의 설명 참고). 파일은 첫 허락 때 생긴다.
agent_run_approvals = AgentRunApprovalStore(
    os.path.join(DATA_DIR, "agent_run_approvals.json"))
# ⏰ 정해둔 시각에 다른 프로그램 창으로 프롬프트를 보내는 예약
# (backend/prompt_scheduler.py의 설명 참고). 파일은 첫 예약을 만들 때 생긴다.
prompt_schedules = PromptScheduleStore(
    os.path.join(DATA_DIR, "prompt_schedules.json"))
prompt_scheduler = PromptScheduler(
    prompt_schedules,
    # 남의 창에 글을 넣는 일이라, 지금 입력을 쓰는 주인이 있으면 절대 끼어들지 않는다.
    busy_callback=lambda: _scheduler_claim_input(),
    release_callback=lambda: _PROMPT_SEND_ACTIVE.clear(),
    status_callback=lambda message: broadcast_status(message),
    terminal_sender=lambda schedule, job: _send_schedule_by_terminal(schedule, job))
_AGENT_ALL_PERMISSIONS = frozenset({
    "read", "author", "run", "capture", "record", "usage", "recovery",
})
_agent_connection_context = contextvars.ContextVar("agent_connection", default="local")
_agent_permissions_context = contextvars.ContextVar(
    "agent_permissions", default=_AGENT_ALL_PERMISSIONS)
# 이 요청이 AI 문(/api/agent/*)을 지나 왔나. ✍️ 직접 승인 모드(backend/agent_write_approvals.py)는 이 문으로 온
# 쓰기만 붙잡는다 - 앱 화면·말로 만들기·사람이 누른 🩹 적용은 사람이 이미 보고 누른 것이다.
_agent_write_door = contextvars.ContextVar("agent_write_door", default=False)
agent_write_approvals = AgentWriteApprovalStore()


def _is_bridge_heartbeat(path: str) -> bool:
    """브리지가 살아 있다고 알리는 신호인가(= AI가 Ornel을 쓴 것이 아닌가)."""
    return path == "/api/agent/connections/heartbeat"


def _required_agent_permission(path: str, method: str) -> Optional[str]:
    """이 경로에 필요한 권한. **경로 앞부분(고정된 자리)으로 가른다** - 경로 어디에나 있는 글자로 가르면 매크로 이름이
    'usage'·'metrics'·'recovery'·'runs'일 때 수정 요청이 다른 권한으로 통과한다. 경로마다의 권한은
    tests/test_promises_hold.py의 표와 같아야 한다. 권한이 하나 더 필요한 자리는 _also_needs_author가 본다."""
    if _is_bridge_heartbeat(path):
        return None
    head, _, rest = path.removeprefix("/api/agent/").partition("/")
    if head == "hybrid":
        if path.endswith("/observe") or path.endswith("/decide"):
            return "capture"
        if (path.endswith("/actions") or path.endswith("/answer")
                or path.endswith("/stop") or path.endswith("/sessions")):
            return "run"
        if method.upper() in {"GET", "HEAD"}:
            return "read"
        return "author"
    if head == "authoring":
        part = rest.partition("/")[0]
        if part == "recordings":
            return "record"
        if part in {"observe", "assets"} or rest == "conditions/test":
            return "capture"
    if head == "runs":
        return "capture" if rest.endswith("/checkpoint-view") else "run"
    if head == "usage" or (head == "workflows" and rest.endswith("/metrics")):
        return "usage"
    if head == "recovery":
        return "recovery"
    if head in {"signals", "notify"} or (head == "workflows" and rest == "run"):
        return "run"
    if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        return "author"
    return "read"


def _also_needs_author():
    """저장된 매크로를 바꾸는데 경로의 권한은 author가 아닌 자리(🔧 복구 방법 적용·🎥 녹화 저장)가 부른다.
    '매크로 만들기·수정'을 끈 AI 연결이면 거절 응답, 아니면 None."""
    if "author" in _agent_permissions_context.get():
        return None
    return JSONResponse(status_code=403, content={
        "status": "error", "code": "permission_denied",
        "message": "이 AI 연결에는 'author' 권한이 없습니다."})

class _NoCacheStaticFiles(StaticFiles):
    """앱 화면 파일은 **매번 확인하고** 준다.

    이게 없으면 브라우저가 알아서 "이 정도면 안 바뀌었겠지" 하고 캐시된 파일을 쓴다
    (Cache-Control이 없을 때의 기본 동작이다). 그래서 Ornel을 새 버전으로 바꿔도
    **화면만 옛날 것**으로 도는 일이 생긴다 - 새 서버에 옛 화면이 붙으면 버튼이
    안 먹거나 방금 고친 버그가 그대로 남아 있는 것처럼 보인다.

    실제로 그렇게 당했다: main.js를 고쳐 서버가 새 파일을 주고 있는데도 화면은
    옛 코드를 돌리고 있었다. index.html의 `?v=` 숫자로 막는 방식이었는데, main.js가
    바뀐 커밋 72개 중 그 숫자를 올린 것은 1개뿐이었다. 사람이 매번 기억해야 하는
    방식은 결국 잊는다.

    localhost에서 같은 디스크의 파일을 읽는 것이라 아낄 통신량도 없다. no-cache는
    "쓰지 말라"가 아니라 "쓰기 전에 물어보라"라서, 안 바뀌었으면 304로 끝난다."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response


app.mount('/static', _NoCacheStaticFiles(directory=FRONTEND_DIR), name='static')

@app.get('/')
def serve_frontend():
    """🌙 어두운 화면을 고른 사람에게는 html에 그 값을 넣어 보낸다 - 화면 저장소는 끌 때 비워져(pywebview 비공개 모드)
    index.html 머리의 localStorage 읽기만으로는 켤 때마다 흰 화면이 번쩍였다."""
    path = os.path.join(FRONTEND_DIR, 'index.html')
    headers = {"Cache-Control": "no-cache, must-revalidate"}
    theme, lang = None, "ko"
    try:
        cfg = _load_app_settings()
        theme = cfg.get("theme")
        lang = ui_language.resolve(cfg.get("ui_language"))   # 🌐 화면 번역은 frontend/i18n.js가 이 값을 읽어 한다
    except Exception:
        pass
    if theme in ("dark", "system") or lang != "ko":
        lang_attr = "" if lang == "ko" else f' data-lang="{lang}"'   # 한국어는 번역하지 않는다
        theme_attr = theme if theme in ("dark", "system") else "light"
        with open(path, encoding='utf-8') as handle:
            html = handle.read().replace(
                '<html lang="ko" data-theme="light">', f'<html lang="{lang}"{lang_attr} data-theme="{theme_attr}">', 1)
        return Response(html, media_type="text/html; charset=utf-8", headers=headers)
    return FileResponse(path, headers=headers)

# ── 이 앱의 화면들이 쓰는 오리진만 허용한다 ────────────────────────────────────────
# 예전에는 allow_origins=["*"] + allow_credentials=True였다. 이 서버는 127.0.0.1에만
# 열려 있어 안전해 보이지만, **브라우저는 사용자 대신 로컬 주소로 요청을 보낼 수 있다.**
# 즉 Ornel이 켜져 있는 동안 사용자가 아무 웹사이트나 방문하면, 그 사이트의 스크립트가
#   - 매크로를 실행시키고
#   - 임의 좌표를 클릭하는 액션을 만들어 실행시키고
#   - 저장된 매크로를 읽어갈
# 수 있었다. 실제로 Origin: https://evil.example.com으로 요청해 액션 생성이 200으로
# 통과하는 것을 확인했다. 토큰 검사는 /api/agent/*에만 걸려 있어 나머지를 못 막았다.
#
# 이 앱의 화면(메인 창·오버레이 창)은 전부 아래 주소에서 로드되므로 좁혀도 문제가 없다.
# agent_cli 같은 비브라우저 클라이언트는 Origin 헤더를 안 보내므로 영향받지 않는다.
# 앱이 실제로 연 포트. main_app.py가 서버를 띄우기 전에 ORNEL_PORT로 알려준다.
# **박아두면 안 된다.** 예전에는 8000만 허용해서, 8000을 다른 프로그램이 쓰는 PC에서
# 다른 포트로 열면 화면은 뜨는데 모든 POST가 forbidden_origin으로 막혔다.
def _local_port():
    try:
        port = int(os.environ.get("ORNEL_PORT") or 8000)
    except (TypeError, ValueError):
        return 8000
    return port if 1 <= port <= 65535 else 8000


APP_PORT = _local_port()
LOCAL_ORIGINS = [
    f"http://127.0.0.1:{APP_PORT}",
    f"http://localhost:{APP_PORT}",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=LOCAL_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_LOCAL_HOSTNAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})


@app.middleware("http")
async def _block_foreign_host(request, call_next):
    """이 PC 주소로 온 요청만 받는다(DNS 리바인딩 막기).

    악성 사이트가 자기 주소(`evil.example:8000`)를 127.0.0.1로 바꿔 치면 브라우저는 그 페이지를 **같은 출처**로
    보고 Origin 없이 GET을 보내고 응답까지 읽게 한다 - Origin 검사로는 못 막는다. 그때도 Host 헤더는 공격 사이트의
    이름이라, 여기서 이 PC 이름(127.0.0.1·localhost·[::1])이 아니면 끊는다. Host가 없는 요청(브라우저가 아닌
    도구)은 그대로 둔다 - 브라우저는 늘 Host를 보낸다."""
    host = request.headers.get("host")
    if host:
        name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        if name.lower() not in _LOCAL_HOSTNAMES:
            return JSONResponse(status_code=421, content={
                "status": "error", "code": "forbidden_host",
                "message": "이 주소로는 RUNNIVE API를 사용할 수 없습니다."})
    return await call_next(request)


# 세션 비밀값 없이도 받는 곳(backend/session_secret.py). AI 연결(/api/agent/*)은 자기 토큰으로 따로 지키고,
# 신호(/api/signal)는 사용자의 다른 프로그램이 보내는 창구이며, 창 보이기(/api/app/show)는 두 번째로 켠
# Ornel이 첫 Ornel의 창을 앞으로 부르는 데 쓴다(창을 보이게 할 뿐 아무것도 바꾸지 않는다).
_SESSION_EXEMPT_PREFIXES = ("/api/agent/",)
_SESSION_EXEMPT_PATHS = frozenset({"/api/signal", "/api/app/show"})


@app.middleware("http")
async def _require_session(request, call_next):
    """앱 창에서 온 요청만 받는다(같은 PC의 다른 Windows 계정 막기, 3차 점검 S1).

    데스크톱 앱이 비밀값을 켰을 때만 건다 - 시험과 개발 미리보기는 예전처럼 열려 있다. 화면 파일(/·/static)은
    비밀이 아니라 그대로 주고, `/api/`만 본다."""
    if session_secret.enforced() and request.method != "OPTIONS":
        path = request.url.path
        if (path.startswith("/api/") and path not in _SESSION_EXEMPT_PATHS
                and not path.startswith(_SESSION_EXEMPT_PREFIXES)
                and not session_secret.matches(request.headers.get(session_secret.HEADER))):
            return JSONResponse(status_code=403, content={
                "status": "error", "code": "session_required",
                "message": "RUNNIVE 앱 화면에서만 사용할 수 있습니다. 앱 창을 닫았다가 다시 열어 주세요."})
    return await call_next(request)


@app.middleware("http")
async def _block_foreign_origin(request, call_next):
    """다른 사이트가 보낸 요청을 거부한다.

    CORSMiddleware만으로는 부족하다. CORS는 **응답을 읽는 것**과 프리플라이트가 필요한
    요청을 막을 뿐, "단순 요청"(예: Content-Type: text/plain인 POST)은 프리플라이트 없이
    **그대로 서버에 도착해 실행된다.** 읽지만 못할 뿐 부작용은 이미 일어난 뒤다.

    브라우저는 교차 출처 요청에 Origin 헤더를 반드시 붙이므로, 우리 것이 아닌 Origin이면
    여기서 끊는다. curl·agent_cli 같은 비브라우저 클라이언트는 Origin을 안 보내고, 그건
    이 서버가 127.0.0.1에만 열려 있다는 기존 전제 그대로다."""
    origin = request.headers.get("origin")
    if origin and origin not in LOCAL_ORIGINS:
        return JSONResponse(
            status_code=403,
            content={"status": "error", "code": "forbidden_origin",
                     "message": "이 주소에서는 RUNNIVE API를 사용할 수 없습니다."},
        )
    return await call_next(request)

@app.middleware("http")
async def _no_framing(request, call_next):
    """다른 웹사이트가 RUNNIVE 화면을 <iframe>으로 몰래 띄워 단추를 누르게 하지 못하게 한다(2026-12-02 보안 검토).
    RUNNIVE는 자기 화면을 틀 안에 넣지 않는다. nosniff는 넣지 않았다 - Windows 레지스트리가 .js를 text/plain으로 알려
    주는 PC가 있어, 그 PC에서 화면 스크립트가 막힐 수 있다."""
    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
    return response


# 🔐 연결된 AI·명령줄에게 가는 답의 마지막 관문. 보관함 파일을 읽지 못해 보안 키를 가릴 수 없으면 AI 요청은 아무 일도 하지 않고
# 오류로 끝난다. 아래 것만 그대로 처리한다 - 실행을 시작·정지하고 상태를 묻는 길이 막히면 예약 작업과 진행 중인 실행이 망가진다.
# 그 답에서는 내용을 모두 빼고 번호와 상태만 남긴다. 새 경로는 저절로 막힌다.
_WITHHELD_TEXT = ("보안 키 보관함을 읽지 못해 보안 키를 가릴 수 없으므로 내용을 전송하지 않았습니다. 사용자에게 RUNNIVE를 다시 실행하고 "
                  "⚙️ 설정 → 보안 키 보관함을 확인하라고 알려 주세요.")
_WITHHELD_ERROR = {"status": "error", "code": "secret_masking_failed", "message": _WITHHELD_TEXT}
_ANSWERS_WITHOUT_USER_TEXT = frozenset({"/health", "/info", "/capabilities", "/authoring-guide", "/connections/heartbeat",
                                        "/usage", "/runs/active"})     # 정해진 글뿐이다(active_run만 줄인다)
_WITHHELD_KEEPS = ("status", "code", "run_id", "mode", "session_id")


def _answers_without_vault(path, method):
    if path in _ANSWERS_WITHOUT_USER_TEXT or path in ("/notify", "/signals", "/runs", "/workflows/run"):
        return True
    head, _, rest = path.strip("/").partition("/")
    if head == "runs":
        return not rest.endswith("/checkpoint-view")
    return path.endswith("/stop") or (method.upper() == "DELETE" and path.startswith("/authoring/recordings/"))


def _can_hide_secrets():
    try:
        scrub_outgoing("")
        return True
    except CredentialError:
        return False


async def _withhold_agent_answer(path, response):
    """처리는 끝났다 - 결과(성공·실패, 번호, 상태)는 그대로 알리고 내용만 뺀다."""
    def short(data):
        kept = {key: data[key] for key in _WITHHELD_KEEPS if key in data}
        return dict(kept, message=_WITHHELD_TEXT, last_message=_WITHHELD_TEXT, content_withheld=True)
    try:
        data = json.loads(b"".join([chunk async for chunk in response.body_iterator]))
        if path in _ANSWERS_WITHOUT_USER_TEXT and response.status_code < 400:
            if data.get("active_run"):
                data["active_run"] = short(data["active_run"])
        else:
            data = short(data)
    except (ValueError, AttributeError, TypeError):
        data = _WITHHELD_ERROR
    return JSONResponse(status_code=response.status_code, content=data)


@app.middleware("http")
async def _protect_agent_api(request, call_next):
    """Require the private local token for every state-changing/read agent endpoint."""
    if request.url.path.startswith('/api/agent/') and request.method != 'OPTIONS':
        supplied = request.headers.get('authorization', '')
        expected = f'Bearer {_AGENT_TOKEN}'
        # 헤더에는 아무 글자나 들어올 수 있다. secrets.compare_digest는 str끼리
        # 비교할 때 양쪽이 ASCII가 아니면 TypeError를 내므로, 예전에는 토큰에 한글이
        # 한 글자만 섞여도 401이 아니라 **500 Internal Server Error**가 났다
        # (실측: curl -H "Authorization: Bearer 한글토큰" → HTTP 500).
        is_master = _agent_tokens_match(supplied, expected)
        candidate = supplied[len('Bearer '):] if supplied.startswith('Bearer ') else ''
        connection_id = "local" if is_master else (
            agent_connections.connection_for_token(candidate) or "")
        permissions = set(_AGENT_ALL_PERMISSIONS) if is_master else (
            agent_connections.permissions_for_token(candidate))
        if not connection_id:
            return JSONResponse(
                status_code=401,
                content={"status": "error", "code": "unauthorized",
                         "message": "유효한 RUNNIVE 에이전트 토큰이 필요합니다."},
            )
        if is_master:
            local_key = _local_key_state()
            if local_key["locked"]:
                return JSONResponse(status_code=403, content={
                    "status": "error", "code": "local_key_locked",
                    "message": ("🛑 전체 연결 해제로 이 PC의 명령줄 연결 키를 잠갔습니다. 사용자가 RUNNIVE ⚙️ 설정 → AI 연결에서 "
                                "다시 열어야 사용합니다. 다시 요청하지 말고 사용자에게 알려 주세요.")})
            if not local_key["capture"]:
                permissions.discard("capture")
        # url.path는 이름 속 '?'에서 잘린다 - 실제로 부를 경로와 같은 scope의 경로로 본다.
        required = _required_agent_permission(request.scope["path"], request.method)
        # 명령줄 열쇠(local)도 화면 보기는 처음에 묻는다(2026-12-01 보안 검토) - 예전엔 이 열쇠만 묻지 않고 봤다.
        if required == "capture" and required not in permissions:
            return _request_capture_permission(connection_id)
        if required and required not in permissions:
            return JSONResponse(
                status_code=403,
                content={
                    "status": "error", "code": "permission_denied",
                    "message": f"이 AI 연결에는 '{required}' 권한이 없습니다.",
                },
            )
        # 이 요청이 언제 왔는지 남긴다. MCP 브리지는 따로 heartbeat를 보내므로, 이쪽만
        # 최근이고 heartbeat는 오래됐으면 "AI 앱에 Ornel 도구가 안 떠서 우회 중"이라는 뜻이다.
        # 실제로 그런 일이 있었다: 에이전트가 도구 대신 소스코드를 역공학하느라 18분을 썼는데,
        # 화면에는 여전히 '사용 가능'이라고만 떠 있어서 아무도 원인을 알 수 없었다.
        #
        # heartbeat 자신은 빼야 한다. 브리지가 30초마다 보내는 신호까지 세면 이 시각은
        # 항상 "30초 전"이 되어, 우회 판정도 못 하고 "마지막 사용"도 거짓말이 된다.
        if connection_id != "local" and not _is_bridge_heartbeat(request.url.path):
            try:
                agent_connections.note_direct_call(connection_id)
            except Exception:
                pass
        # "지금 연결된 AI가 있나"(AI 판단의 connected_agent)에는 **AI 연결의 요청만** 센다. 명령줄
        # (로컬 열쇠)은 실행 상태를 0.25초마다 묻는데, 그것까지 세면 예약 작업으로 돌린 매크로의
        # AI 판단이 있지도 않은 AI에게 가서 아무도 답하지 않았다.
        global _LAST_AGENT_API_AT, _LAST_AGENT_WORK_AT
        if connection_id != "local":
            _LAST_AGENT_API_AT = time.time()
            if not _is_bridge_heartbeat(request.url.path):
                _LAST_AGENT_WORK_AT = _LAST_AGENT_API_AT
        path = request.scope["path"].removeprefix("/api/agent")
        if not _answers_without_vault(path, request.method) and not _can_hide_secrets():
            return JSONResponse(status_code=503, content=_WITHHELD_ERROR)       # 아무 일도 하기 전에 - 다시 보내도 된다
        connection_token = _agent_connection_context.set(connection_id)
        permission_token = _agent_permissions_context.set(frozenset(permissions))
        door_token = _agent_write_door.set(True)
        try:
            response = await call_next(request)
            return response if _can_hide_secrets() else await _withhold_agent_answer(path, response)
        finally:
            _agent_connection_context.reset(connection_token)
            _agent_permissions_context.reset(permission_token)
            _agent_write_door.reset(door_token)
    return await call_next(request)

# Which client's block-mode sync (if any) caused the request currently being handled.
# The block canvas in frontend/blocks.js pushes its edits as a burst of ordinary mutation
# POSTs (its runSync), and every mutation endpoint broadcasts a state_update - so without
# some origin marker, the canvas's own pushes bounce straight back at it looking like
# external changes and force a pointless (and destructive: block positions reset, blocks
# not yet connected to a cycle get wiped) full canvas rebuild after every edit. main.js
# attaches an X-Block-Sync header (a random per-page-load client id) to exactly those sync
# POSTs; this middleware captures it, and broadcast_state_update() stamps it onto the
# broadcast as block_sync_origin so the originating client can recognize its own echo.
# A ContextVar (not a plain global) so concurrent requests can't bleed into each other -
# it propagates into the threadpool FastAPI runs sync endpoints on.
_block_sync_origin = contextvars.ContextVar('block_sync_origin', default=None)

@app.middleware("http")
async def _capture_block_sync_origin(request, call_next):
    token = _block_sync_origin.set(request.headers.get('x-block-sync'))
    try:
        return await call_next(request)
    finally:
        _block_sync_origin.reset(token)


# ── 실행 중 구조 편집 차단 ────────────────────────────────────────────────────────
# 매크로가 도는 동안 액션/사이클/조건을 고쳐도 크래시는 나지 않는다 - 곳곳의 방어적 인덱스
# 검사가 버텨준다. 문제는 결과가 조용히 예측 불가능해진다는 것이다:
#   - 실행 직전 액션을 지우면 아무 말 없이 건너뛴다 (왜 빠졌는지 알 길이 없다)
#   - 전체 삭제를 해도 매크로는 텅 빈 채 "실행 중"으로 남는다
#   - 되돌리기는 engine.cycles를 통째로 갈아끼우므로 언제 반영될지 알 수 없다
# 그래서 구조를 바꾸는 요청만 실행 중에 거부한다. 엔드포인트마다 가드를 흩뿌리는 대신
# 한 곳에 목록으로 모아둔다 - 무엇이 막히는지 한눈에 보이고, 새 엔드포인트를 추가할 때
# 여기만 보면 되기 때문이다. 목록의 오타·이름 변경은 아래 _assert_edit_locked_paths_exist()가
# 시작 시점에 잡는다.
#
# 일부러 뺀 것들:
#   - 실행 제어(start/stop/pause/resume/step)와 test_run, preview_coords: 실행 중에 쓰라고 있다
#   - /api/variables/add: 변수 "값" 수정 경로를 겸한다(생성과 값 편집이 한 엔드포인트다).
#     실행 중 변수를 손보는 건 정당한 사용법이라 막지 않는다. 반면 delete는 실행 중인
#     매크로가 참조하는 변수를 없애버리므로 막는다.
#   - /api/cycle/select: 편집이 아니라 UI 선택 상태(current_cycle_idx)일 뿐이다
#   - /api/editor/*: 좌표 편집기 오버레이의 표시 상태만 만진다. 실제 저장은
#     /api/action/edit으로 가고 그건 막혀 있다
#   - 저장/내보내기, 앱 설정, 알림 설정, 로그: 매크로 구조를 안 건드린다
EDIT_LOCKED_PATHS = frozenset({
    "/api/judgment/fix",                  # 📌 판단 굳히기 - 조건을 고쳐 저장한다
    "/api/engine/failure/recovery",       # 🩹 복구 방법 적용 - 매크로를 고쳐 다시 연다(미리 보기도 같은 길)
    "/api/engine/set_state",
    "/api/engine/clear_all",
    "/api/engine/new",
    # 처음 안내의 '예제로 돌려 보기'도 예제를 **불러온다**(load_macro). 자기 안에서는 실행 중만 봐서, 녹화·좌표 캡처 중에
    # 누르면 열린 매크로가 바뀌고 녹화가 예제에 붙었다(라운드 10).
    "/api/onboarding/example",
    "/api/engine/clear_scope",
    "/api/engine/undo",
    "/api/engine/redo",
    "/api/engine/load",
    # 버전 되돌리기도 **파일을 통째로 불러온다**(안에서 load_from_file / import_script를
    # 부른다). 같은 일을 하는 위의 load는 막혀 있는데 이쪽만 열려 있어서, 매크로가 도는
    # 중에 액션·사이클·조건이 통째로 다른 것으로 바뀔 수 있었다 - 엔진이 지금 읽고 있는
    # 목록이 발밑에서 갈리므로, 도는 매크로가 다른 매크로의 자리를 누르게 된다.
    "/api/engine/versions/restore",
    "/api/macro/autosave_recover",
    "/api/script/import",
    "/api/script/patch",
    # AI 작업 기록을 열린 매크로에 사이클·액션으로 넣는다(4.3) - 도는 매크로의 목록을 바꾸는 일이다.
    # (새 파일로 저장하는 경우도 같은 길이라 함께 막는다. 실행을 멈춘 뒤 다시 누르면 된다.)
    # 경로 매칭이 글자 그대로라 기록 ID는 경로가 아니라 본문으로 받는다({record_id}가 든 경로는 안 막힌다).
    "/api/cu/review/promote",
    # 녹화 자체는 실행 중에 시작되지 않지만(start_recording이 막는다), 녹화를 멈춰 대기
    # 상태로 둔 뒤 매크로를 시작하고 나서 커밋하면 실행 중에 액션이 생긴다. 대기분은
    # 그대로 보존되므로 정지 후 커밋하면 된다.
    "/api/record/commit",
    "/api/simple/prepare",
    "/api/simple/record/commit",
    "/api/simple/step/duplicate",
    "/api/simple/step/remove",
    "/api/simple/step/move",
    "/api/simple/step/wait",
    "/api/simple/trigger/add",
    "/api/simple/trigger/remove",
    "/api/action/create",
    "/api/action/create_find_click",
    "/api/action/create_capture_value",
    "/api/action/create_text_edit",
    "/api/action/create_launch",
    "/api/action/create_run_command",
    "/api/action/create_file_op",
    "/api/action/create_screenshot",
    "/api/action/create_notify",
    "/api/action/create_window_ctl",
    "/api/action/create_process_ctl",
    "/api/action/create_browser",
    "/api/action/create_close_window",
    "/api/action/create_paste",
    "/api/action/create_key",
    "/api/action/create_ui_element",
    "/api/action/edit_ui_element",
    "/api/action/edit",
    "/api/action/delete",
    "/api/action/duplicate",
    "/api/action/reorder",
    "/api/action/split_recording",
    "/api/action/split_recording_at",
    "/api/cycle/add",
    "/api/cycle/edit",
    "/api/cycle/delete",
    "/api/cycle/duplicate",
    "/api/cycle/split",
    "/api/cycle/add_after",
    "/api/schedule/quick",
    "/api/cycle/isolate",
    "/api/cycle/merge",
    "/api/cycle/step/transfer",
    "/api/rehearsal/apply",
    "/api/cycle/step/occurrence",
    "/api/cycle/window_binding/convert",
    "/api/cycle/action/add",
    "/api/cycle/action/remove",
    "/api/cycle/action/move",
    "/api/cycle/trigger/add",
    "/api/cycle/var_step/add",
    "/api/cycle/var_step/edit",
    "/api/cycle/step/edit",
    "/api/cycle/step/add_wait",
    "/api/cycle/step/set_enabled",
    "/api/cycle/trigger/edit",
    "/api/cycle/steps/replace",
    "/api/condition/add",
    "/api/condition/edit",
    "/api/condition/agent-executors",
    "/api/condition/delete",
    "/api/global_monitors/edit",
    "/api/global/cycle/add",
    "/api/global/cycle/remove",
    "/api/global/cycle/move",
    "/api/global/cycle/edit",
    "/api/settings/global",
    "/api/settings/run-behavior",   # 실행 중 동작 이 매크로만/모든 매크로에(2026-12-17) - 실행 중엔 settings/global처럼 막는다
    "/api/settings/global_sequence",
    "/api/variables/delete",
    "/api/variables/per_pc",
})

EDIT_LOCKED_MESSAGE = "매크로 실행 중에는 수정할 수 없습니다. 정지(F10) 후 편집하세요."


def _passes_front_door(request) -> bool:
    """이 요청이 위의 문지기(주소·출처·세션 비밀값)를 모두 통과할 요청인가.

    Starlette는 **나중에 등록한 미들웨어가 바깥**에서 먼저 돈다. 그래서 아래 '실행 중 편집 막기'는 문지기보다 먼저 돌아,
    아무 사이트의 요청에도 409와 그 사이트 출처를 허락하는 CORS 머리를 돌려줬다(지금 실행 중인지 엿볼 수 있었고, 앱 화면에
    안내 문구를 띄울 수 있었다 - 2026-11-29 보안 점검 4번). 문지기를 통과하지 못할 요청은 여기서 답하지 않고 안으로 흘려
    문지기가 거절하게 한다."""
    host = request.headers.get("host")
    if host:
        name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        if name.lower() not in _LOCAL_HOSTNAMES:
            return False
    origin = request.headers.get("origin")
    if origin and origin not in LOCAL_ORIGINS:
        return False
    if (session_secret.enforced()
            and not session_secret.matches(request.headers.get(session_secret.HEADER))):
        return False
    return True


@app.middleware("http")
async def _block_structural_edits_while_running(request, call_next):
    # OPTIONS는 브라우저의 CORS 프리플라이트다. 여기서 409로 막아버리면 본 요청은 보내지지도
    # 않고 fetch가 "Failed to fetch"로 죽어, 정작 안내 문구는 화면에 못 뜬다(실제로 그렇게
    # 재현됐다). 프리플라이트는 CORSMiddleware가 처리하도록 그냥 흘려보낸다.
    if (request.method == "POST"
            and request.url.path in EDIT_LOCKED_PATHS
            and _passes_front_door(request)
            and _structural_edit_is_locked(request.url.path)):
        reason, message = _edit_lock_response()
        broadcast_status(message)
        # 409 Conflict: 요청 자체는 멀쩡하고 지금 상태와 충돌할 뿐이다. main.js의 api.post는
        # 상태 코드와 무관하게 본문을 파싱하므로 프론트가 reason을 보고 안내를 띄울 수 있다.
        #
        # CORS 헤더를 직접 붙이는 이유: 이 미들웨어는 CORSMiddleware보다 나중에 등록돼
        # 바깥에 있으므로, 여기서 call_next를 안 거치고 곧장 응답하면 CORS를 건너뛴다.
        # 그러면 프론트의 fetch가 "Failed to fetch"로 죽어버려 안내 문구가 아예 안 뜬다
        # (main.js의 baseUrl은 127.0.0.1 절대 주소라, 페이지를 localhost로 열면 교차
        # 출처가 된다 - 실제로 그렇게 재현됐다). 위 add_middleware와 같은 허용 범위.
        headers = {}
        origin = request.headers.get("origin")
        if origin in LOCAL_ORIGINS:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Credentials"] = "true"
        return JSONResponse(
            status_code=409,
            content={"status": "error", "reason": reason, "message": message},
            headers=headers,
        )
    return await call_next(request)


def _assert_edit_locked_paths_exist():
    """EDIT_LOCKED_PATHS의 경로가 실제 라우트와 일치하는지 확인한다.

    미들웨어가 경로를 문자열로 매칭하기 때문에, 엔드포인트 이름을 바꾸거나 오타가 나면
    가드가 조용히 사라진다 - 막힌 줄 알았는데 안 막히는 게 가장 나쁜 실패다. 그래서
    시작 시점에 터뜨린다."""
    routes = {getattr(r, "path", None) for r in app.routes}
    missing = sorted(EDIT_LOCKED_PATHS - routes)
    if missing:
        raise RuntimeError(f"EDIT_LOCKED_PATHS에 존재하지 않는 경로가 있습니다: {missing}")


# Global engine instance
engine = None
agent_runtime = None
workflow_store = None
agent_authoring = None
hybrid_sessions = None
# 🤖 AI 판단 단계의 '사람' 판단 실행기(앱 질문 창). 사람 실행·AI 실행 엔진 모두 여기에 묻는다.
judgment_desk = None
# 📱 밖에서 답하기 - 사람에게 묻는 판단 질문을 텔레그램 버튼으로도 받는다(backend/remote_answer.py). 켜야 돈다.
remote_answerer = None
# 🤖 AI 판단 기록 - 늘 같은 답이면 AI 없이 굳힐 수 있다고 알린다(backend/judgment_history.py). 쓸 때만 파일이 생긴다.
from .judgment_history import JudgmentHistory as _JudgmentHistory
judgment_history = _JudgmentHistory(DATA_DIR)
# 📅 사람 실행 일지(실제 실행만, 짧게) - 주간 일지가 읽는다(backend/run_journal.py). 쓸 때만 파일이 생긴다.
from .run_journal import RunJournal as _RunJournal
from . import run_journal as _run_journal_mod
run_journal = _RunJournal(DATA_DIR, scrub=lambda value: scrub_secrets(value))
# ⏱ 실행할 때마다 달라지는 액션이 실제로 걸린 시간의 평균(backend/action_times.py) - 화면의 '소요 시간'이 쓴다.
from .action_times import ActionTimes as _ActionTimes
action_times = _ActionTimes(DATA_DIR)
# 🤖 AI Computer Use 기록 라이브러리(Phase 4.1). 처음에는 꺼져 있다 - 탭의 안내 카드에서 켠다.
cu_library = None
# 마지막으로 인증된 AI API 요청이 온 시각(_protect_agent_api). 앱 화면은 /api/agent/*를 부르지 않는다.
_LAST_AGENT_API_AT = 0.0
# 그중 AI가 **실제로 무언가 시킨** 시각(30초마다 오는 heartbeat 제외). 숨은 실행을 끌 때는 이쪽을 본다 - Claude·Codex가
# 켜져 있기만 해도 heartbeat가 계속 와서, 예전엔 숨은 앱이 영영 꺼지지 않았다(2026-12-13).
_LAST_AGENT_WORK_AT = 0.0


def _connected_agent_present():
    """지금 Ornel에 연결된 AI가 있는가 - AI 판단의 connected_agent 실행기를 쓸 수 있는지의 기준(4.0c).
    실행을 누가 시작했는지와 무관하다: MCP 브리지가 살아 있거나(heartbeat), AI가 방금 API를 불렀으면 연결됨."""
    from backend.agent_connections import _BRIDGE_HEARTBEAT_ACTIVE_SECONDS as window
    if time.time() - _LAST_AGENT_API_AT <= window:
        return True
    try:
        return any(client.get("connected") for client in agent_connections.list().get("clients") or [])
    except Exception:
        return False
active_websockets: List[WebSocket] = []
_loop = None  # asyncio event loop reference
# Main-window starts and agent starts arrive on different FastAPI worker threads. Serialize the
# check-and-start section so two near-simultaneous requests can never both take control of the
# real mouse and keyboard.
_RUN_START_LOCK = threading.Lock()
# Stop can cancel preparation without waiting for the overlay or input hooks.
_RECORD_START_STATE_LOCK = threading.Lock()
# ⏰ AI 이어가기가 남의 창에 글을 넣는 중(창을 앞으로 가져와 붙여넣고 Enter). 이것도 키보드의 주인이다(라운드 9) -
# 예전엔 어떤 시작도 이것을 보지 않아, 같은 시각의 ▶·단축키·예약 작업이 그 사이에 시작해 겹쳐 쳤다.
_PROMPT_SEND_ACTIVE = threading.Event()
# Action tests run on a helper thread and do not set engine.is_running until that thread gets CPU.
# Reserve input ownership before Thread.start() so a simultaneous main/agent start cannot slip
# through that scheduling gap.
_ACTION_TEST_ACTIVE = threading.Event()
# The full-screen region selector owns the physical display/input while its blocking Tk
# session is open. Reserve that ownership before opening the selector so a macro start on
# another FastAPI worker cannot slip into the same interval.
_SCREEN_CAPTURE_ACTIVE = threading.Event()

# Undo/Redo - 탭(범위)마다 따로 도는 기록. 자세한 이유는 backend/undo_history.py 머리말.
#
# 편집 한 번 = "요청 하나". 엔드포인트는 예전처럼 바꾸기 전에 save_snapshot()만 부르고,
# 바뀐 뒤 모습은 요청이 끝날 때(_track_undo_per_request) 잡아 차이를 기록한다. 그래서 51곳의
# 편집 엔드포인트를 하나도 고치지 않고 차이 기록으로 바꿀 수 있었다.
#   - 어느 탭에서 한 일인지는 화면이 X-Ornel-Tab 헤더로 알려준다.
#   - F8 캡처처럼 요청 없이 일어나는 편집은 다음 화면 갱신 때 기록한다(_undo_loose_pending).
# 한 요청에서 save_snapshot을 여러 번 불러도 첫 번째만 "전" 모습이다 - 사용자에겐 한 번의 편집이다.
undo_history = None  # MAX_SNAPSHOTS 아래에서 만든다
_UNDO_REQUEST = contextvars.ContextVar("ornel_undo_request", default=None)
_undo_loose_pending = None
# 되돌리기 스택을 건드리는 세 곳(save_snapshot/undo/redo)을 묶는 잠금.
#
# FastAPI는 동기 엔드포인트를 **스레드풀**에서 돌리므로 두 요청이 겹칠 수 있다. 예전에는
# undo/redo가 `if not stack: return` 뒤에 `stack.pop()`을 하는 확인-후-행동 구조라, 둘이
# 동시에 확인을 통과하면 나중 쪽이 빈 리스트에서 pop해 IndexError로 죽었다(동시 접근
# 스트레스에서 실제로 재현됨 - 되돌리기 135회 중 2회). 되돌리기 버튼 연타, 또는 블록 모드
# 동기화가 POST를 몰아 보내는 동안 겹치면 닿는 경로다.
_UNDO_LOCK = threading.RLock()
MAX_SNAPSHOTS = 30
undo_history = UndoHistory(max_entries=MAX_SNAPSHOTS)

def _any_macro_running():
    return bool(
        getattr(engine, "is_running", False)
        or _ACTION_TEST_ACTIVE.is_set()
        or (agent_runtime is not None and agent_runtime.has_active_run())
        or (hybrid_sessions is not None and hybrid_sessions.has_active_session())
    )


def _browser_session_refusal():
    """AI 브라우저 작업(hybrid)이 진행 중이면 엔진 사본 실행을 거절할 까닭. ▶ 시작(hybrid_active)과 같은 말."""
    if hybrid_sessions is not None and hybrid_sessions.has_active_session():
        return "AI가 이 PC의 브라우저로 작업하는 중입니다. 종료한 뒤 시작하세요(F10으로 종료할 수 있습니다)."
    return None


def _agent_authoring_input_active():
    owner = globals().get("agent_authoring")
    checker = getattr(owner, "has_active_input_session", None)
    return bool(checker()) if checker else False


def _end_agent_recording(who):
    """AI가 요청한 동작 녹화를 사람이 끝낸다(F8·F10, 2026-11-26 디버깅). 끝낸 것이 있으면 True.
    예전엔 허락한 뒤로 사용자가 끝낼 길이 없었다 - 녹화 안내문은 'F8로 종료'인데 F8·F10이 사람 엔진만 봤다."""
    ender = getattr(globals().get("agent_authoring"), "end_active_by_user", None)
    if ender is None:
        return False
    try:
        ended = ender()
    except Exception as exc:
        print(f"[Ornel] AI 녹화 종료 실패: {type(exc).__name__}: {exc}")
        return False
    if ended == "stopped" and agent_authoring.last_recording_notice():
        broadcast_status(f"🎥 AI가 요청한 녹화를 종료했습니다({who}). 마우스 옆 버튼(뒤로·앞으로)은 녹화할 수 없어 제외했습니다. "
                         "녹화한 내용은 아직 어느 매크로에도 저장되지 않았습니다.")
    elif ended == "stopped":
        broadcast_status(f"🎥 AI가 요청한 녹화를 종료했습니다({who}). 녹화한 내용은 아직 어느 매크로에도 저장되지 않았습니다.")
    elif ended == "cancelled":
        broadcast_status(f"🎥 AI가 요청한 녹화를 시작 전에 취소했습니다({who}).")
    if ended:
        broadcast_state_update()
    return bool(ended)


def _end_human_input_session(who):
    """F10·■ 정지가 사람이 하는 🔴 녹화·좌표 잡기도 끝낸다(r26 2026-11-28). 끝낸 것('recording'·'capture') 또는 None.

    도움말 단축키 표는 'F10 - 실행·녹화·캡처 중에만 멈추며'인데, 정지 길은 stop_macro만 불러 녹화·잡기는 그대로 둔 채
    Ornel이 내린 창만 되살렸다(실측) - 녹화 중이면 그 뒤 클릭이 Ornel 창 위에 녹화되고, 잡기 중이면 F8이 계속 찍혔다.
    AI가 요청한 녹화는 이미 F10으로 끝난다(_end_agent_recording). 녹화는 F8과 같이 끝내 미리보기에서 넣을지 고르고(버리지
    않는다), 잡기는 ESC와 같이 끝낸다(다중 클릭에 모은 좌표는 넣는다)."""
    try:
        owner = engine
        if getattr(owner, "is_recording", False):
            steps = getattr(owner, "recorded_steps", None)
            with _RUN_START_LOCK:
                if (engine is not owner or not getattr(owner, "is_recording", False)
                        or getattr(owner, "recorded_steps", None) is not steps):
                    return None
                if _toggle_record_locked().get("status") == "stopped":
                    broadcast_status(f"🔴 녹화를 종료했습니다({who}). 녹화한 동작은 미리보기에서 추가하거나 버릴 수 있습니다.")
                    return "recording"
            return None
        if _coordinate_capture_active():
            on_esc_pressed()
            return "capture"
    except Exception as exc:
        print(f"[Ornel] {who}: 녹화·좌표 지정 종료 실패: {type(exc).__name__}: {exc}")
    return None


def _recording_active_or_starting(*, include_agent_authoring=True):
    main_recording = bool(
        getattr(engine, "is_recording", False)
        or getattr(engine, "_record_starting", False)
    )
    return bool(
        main_recording
        or (include_agent_authoring and _agent_authoring_input_active())
    )


def _coordinate_capture_active():
    return str(getattr(engine, "state", "IDLE")) in _COORDINATE_CAPTURE_STATES


def _editor_session_active():
    # Editor globals are initialized later in this module; endpoint calls only happen after
    # module import has completed, so a globals lookup keeps this helper near the other guards.
    return bool(globals().get("editor_active", False))


def _editor_conflict_text(short=False):
    # Claude Code: 녹화 편집(최소화 포함)을 연 채 F9를 누르면 "좌표 편집기"라고 떠서 무엇을 닫아야
    # 할지 몰랐다(2026-12-20 실사용 시험). 녹화 편집이면 그 이름으로 알린다.
    if globals().get("editor_last_action_type") == "record":
        return ("녹화 편집을 먼저 저장하거나 닫으세요." if short else
                "녹화 편집이 열려 있습니다. 맨 위 '녹화 편집 중'에서 다시 열어 저장하거나 닫은 뒤 실행하세요.")
    return "좌표 편집기를 먼저 닫으세요." if short else "좌표 편집기가 열려 있습니다. 편집기를 먼저 닫으세요."


# 🧭 "Ornel Edge에 로그인해 두기" 창. 매크로가 쓰는 전용 Edge(관리형 브라우저)와 같은 저장소를 쓰므로, 이 창이
# 떠 있는 동안 실행이 시작되면 둘이 같은 저장소를 붙잡아 실패한다 - 열려 있으면 실행을 막는다.
_LOGIN_BROWSER: Dict[str, Any] = {"thread": None, "stop": None, "error": ""}


def _login_browser_active() -> bool:
    thread = _LOGIN_BROWSER.get("thread")
    return bool(thread is not None and thread.is_alive())


def _auxiliary_input_conflict():
    """Return a conflict owned by a full-screen editor/capture session, if any."""
    if _web_pick_active():
        return (
            "web_pick_open",
            "🎯 웹 대상을 선택하는 중입니다. 열린 브라우저에서 선택하거나 Esc로 취소한 뒤 실행하세요.",
        )
    if _login_browser_active():
        return (
            "login_browser_open",
            "로그인용 RUNNIVE Edge 창이 열려 있습니다. 로그인을 완료하고 로그인 창을 닫은 뒤 실행하세요.",
        )
    if _editor_session_active():
        return ("editor_active", _editor_conflict_text())
    if _SCREEN_CAPTURE_ACTIVE.is_set():
        return (
            "screen_capture_active",
            "화면 영역을 선택하는 중입니다. 선택을 종료하거나 ESC로 취소하세요.",
        )
    if _PROMPT_SEND_ACTIVE.is_set():
        return ("prompt_sending", "⏰ AI 이어가기 프롬프트를 다른 창에 입력하는 중입니다. 몇 초 뒤 다시 하세요.")
    return None


def _input_owner_conflict(
    *, include_editor=True, include_screen_capture=True,
    include_agent_authoring=True,
):
    """Return the active physical-input owner that blocks a new auxiliary session."""
    if _any_macro_running():
        return "macro_running", "매크로 또는 액션 시험 실행을 먼저 종료하세요."
    if _recording_active_or_starting(
        include_agent_authoring=include_agent_authoring
    ):
        return "recording_active", "화면 녹화 준비 또는 녹화를 먼저 종료하세요."
    if _coordinate_capture_active():
        return "capture_active", "좌표·키 입력 캡처를 ESC로 먼저 종료하세요."
    if include_editor and _editor_session_active():
        return "editor_active", _editor_conflict_text(short=True)
    if include_screen_capture and _SCREEN_CAPTURE_ACTIVE.is_set():
        return "screen_capture_active", "화면 영역 선택을 먼저 종료하거나 ESC로 취소하세요."
    if _PROMPT_SEND_ACTIVE.is_set():
        return "prompt_sending", "⏰ AI 이어가기 프롬프트를 다른 창에 입력하는 중입니다. 몇 초 뒤 다시 하세요."
    return None


def _scheduler_claim_input():
    """⏰ AI 이어가기를 보내도 되면 **키보드를 잡고** None, 안 되면 까닭(라운드 9). 확인과 잡기를 실행 시작 잠금 안에서
    한 번에 한다 - 예전엔 확인만 하고 잡지 않아, 확인과 붙여넣기 사이에 시작한 실행과 겹쳐 쳤다."""
    with _RUN_START_LOCK:
        why = _scheduler_busy()
        if why:
            return why
        _PROMPT_SEND_ACTIVE.set()
        return None


def _scheduler_busy():
    """⏰ AI 이어가기를 지금 보내면 안 되는 까닭(없으면 None).

    입력을 쓰는 주인이 있으면 끼어들지 않는다. 다만 **AI 실행 하나가 사람·AI의 답을 기다리며 멈춰 있을 뿐**이면
    그 실행은 마우스·키보드를 쓰지 않는다 - 밤에 AI 실행이 그 AI의 판단 답을 기다리는 동안 "이어서 해줘"가
    나가지 못해 아침까지 서로 기다렸다. 그때는 보낸다(사람 ▶ 실행·녹화·캡처 중에는 여전히 보내지 않는다)."""
    conflict = _input_owner_conflict()
    if not conflict:
        return None
    if (conflict[0] == "macro_running" and not getattr(engine, "is_running", False)
            and not _ACTION_TEST_ACTIVE.is_set()
            and not (hybrid_sessions is not None and hybrid_sessions.has_active_session())):
        try:
            active = agent_runtime.get_active_run() if agent_runtime is not None else None
        except Exception:
            active = None
        if isinstance(active, dict) and active.get("status") == "attention_required":
            return None
    return conflict[1]


def _agent_authoring_input_conflict():
    # The authoring countdown/recording is asking whether some *other* input owner exists.
    # Including itself here would make every approved recording reject its own startup.
    conflict = _input_owner_conflict(
        include_screen_capture=False, include_agent_authoring=False)
    return conflict[1] if conflict else None


def _structural_edit_is_locked(path):
    if _any_macro_running() or _recording_active_or_starting():
        return True
    # set_state is the control used to finish or switch a coordinate-capture session. Blocking
    # that one request would trap the user in the current capture mode; every other structural
    # edit must wait so the capture callback cannot append into a concurrently replaced model.
    return _coordinate_capture_active() and path != "/api/engine/set_state"


def _edit_lock_response():
    if _any_macro_running():
        return "macro_running", EDIT_LOCKED_MESSAGE
    if _recording_active_or_starting():
        return "recording_active", "녹화 준비 또는 녹화 중에는 매크로를 편집할 수 없습니다. 먼저 녹화를 종료하세요."
    return "capture_active", "좌표·키 입력을 캡처하는 동안에는 매크로를 편집할 수 없습니다. ESC로 캡처를 종료하세요."

def _capture_snapshot():
    """Full-state snapshot used by undo/redo. Previously this only covered
    actions/action_order/cycles, so edits to conditions, variables, or global settings
    (global_cycles/global_sequence/global_loop_*) couldn't be undone - see ROADMAP.md P1-4."""
    return {
        "actions": json.loads(json.dumps(engine.actions)),
        "action_order": list(engine.action_order),
        "cycles": json.loads(json.dumps(engine.cycles)),
        "conditions": json.loads(json.dumps(engine.conditions)),
        "variables": json.loads(json.dumps(
            engine._variables_for_persistence()
            if hasattr(engine, "_variables_for_persistence")
            else getattr(engine, "variables", {}))),
        "variable_initial": json.loads(json.dumps(getattr(engine, "variable_initial", {}))),
        "global_monitors": json.loads(json.dumps(getattr(engine, "global_monitors", []))),
        "global_cycles": json.loads(json.dumps(getattr(engine, "global_cycles", []))),
        "global_sequence": json.loads(json.dumps(getattr(engine, "global_sequence", []))),
        "global_cycle_order": engine.global_cycle_order,
        "global_loop_mode": engine.global_loop_mode,
        "global_loop_count": engine.global_loop_count,
        "global_loop_duration": engine.global_loop_duration,
        "global_loop_duration_unit": getattr(engine, "global_loop_duration_unit", "s"),
        "hide_overlay": getattr(engine, "hide_overlay", False),
        "use_antiban": getattr(engine, "use_antiban", True),
        # 🖐 사람이 마우스를 잡으면 물러나기. 매크로마다 다르게 쓰고 싶은 설정이라
        # 앱 설정이 아니라 매크로 파일에 담는다(use_antiban과 같은 취급).
        "stop_on_user_input": getattr(engine, "stop_on_user_input", False),
        "takeover_pause": getattr(engine, "takeover_pause", False),
        "yield_to_others": getattr(engine, "yield_to_others", False),
        "skip_run_options_prompt": getattr(engine, "skip_run_options_prompt", False),
        "run_overrides": engine.current_run_overrides(),
        # 매크로 실행 입력 선언(4.0b). 스크립트 모드에서 고친 것도 되돌릴 수 있어야 한다.
        "inputs": json.loads(json.dumps(getattr(engine, "inputs", []) or [])),
        # 선택된 사이클 탭도 담는다. 저장 파일(macro_data_dict)에는 원래 들어 있는데
        # 여기만 빠져 있어서 두 가지가 어긋났다:
        #   - 사이클 추가는 이 값을 새 사이클로 옮긴다. 되돌리기가 목록만 되돌리면
        #     인덱스가 범위 밖으로 남아, F8 좌표 캡처가 액션을 만들고도 어느 사이클에도
        #     못 붙이고(_append_action_to_current_cycle이 False를 돌려준다) 창 바인딩도
        #     안 보여서 창 기준 좌표가 절대 좌표로 조용히 저장된다.
        #   - 이 값이 지문에도 들어가므로, 되돌려서 내용이 원래대로여도 "저장 안 한 변경"이
        #     남아 종료할 때마다 확인창이 뜬다.
        "current_cycle_idx": getattr(engine, "current_cycle_idx", 0),
        # 이 내용이 **어느 파일의 것인가**. 불러오기는 실행 취소로 되돌릴 수 있는데(불러오기 전 작업 살리기),
        # 예전엔 내용만 되돌아오고 파일 이름은 새로 연 파일 그대로라 💾 저장이 앞 매크로 내용을 새 파일에 썼다.
        # 그때의 디스크 지문도 함께 둔다 - 그 사이 밖(AI)에서 그 파일을 바꿨으면 저장할 때 알아챈다.
        "opened_file": {"name": _OPENED_FILE.get("name"), "sha": _OPENED_FILE.get("sha"),
                        "macro_name": getattr(engine, "macro_name", "") or ""},
    }

def _restore_snapshot(state):
    engine.actions = state["actions"]
    engine.action_order = state["action_order"]
    engine.cycles = state["cycles"]
    engine.conditions = state.get("conditions", engine.conditions)
    engine.variables = state.get("variables", getattr(engine, "variables", {}))
    engine.variable_initial = state.get("variable_initial", getattr(engine, "variable_initial", {}))
    engine.global_monitors = state.get("global_monitors", getattr(engine, "global_monitors", []))
    engine.global_cycles = state.get("global_cycles", getattr(engine, "global_cycles", []))
    engine.global_sequence = state.get("global_sequence", getattr(engine, "global_sequence", []))
    engine.global_cycle_order = state.get("global_cycle_order", engine.global_cycle_order)
    engine.global_loop_mode = state.get("global_loop_mode", engine.global_loop_mode)
    engine.global_loop_count = state.get("global_loop_count", engine.global_loop_count)
    engine.global_loop_duration = state.get("global_loop_duration", engine.global_loop_duration)
    engine.global_loop_duration_unit = state.get("global_loop_duration_unit", getattr(engine, "global_loop_duration_unit", "s"))
    engine.apply_run_behavior(state)   # 실행 중 동작: 그때의 이 매크로만 칸 + 지금 모든 매크로 기본값
    engine.inputs = state.get("inputs", getattr(engine, "inputs", []))
    # 범위 확인은 그대로 둔다(delete_cycle과 load_from_file도 같은 확인을 한다).
    # 스냅샷을 만든 뒤 사이클이 줄어드는 경로가 또 생기더라도 여기서 걸린다.
    idx = state.get("current_cycle_idx", getattr(engine, "current_cycle_idx", 0))
    engine.current_cycle_idx = idx if 0 <= idx < len(engine.cycles) else 0
    opened = state.get("opened_file")
    if isinstance(opened, dict):
        if opened.get("name") != _OPENED_FILE.get("name"):
            _count_opened()              # 불러오기·새 매크로를 되돌렸다 = 다른 매크로가 열렸다
        _OPENED_FILE.update(name=opened.get("name"), sha=opened.get("sha"))
        engine.macro_name = opened.get("macro_name") or ""
    engine.invalidate_action_name_cache()

def save_snapshot(state=None):
    """편집 직전 모습을 잡아 둔다. state를 주면 그것이 "직전" 모습이다(이미 잡아 둔 경우).

    기록 자체는 편집이 끝난 뒤 차이로 남는다 - 아무것도 안 바뀌면(실패한 요청) 기록도 없다."""
    global _undo_loose_pending
    if state is None:                  # state를 준 경우는 이미 고친 뒤라 지금 연결이 그때 것이 아닐 수 있다
        _scenes.note(engine.actions)
    holder = _UNDO_REQUEST.get()
    if holder is not None:
        if holder["before"] is None:
            holder["before"] = _capture_snapshot() if state is None else state
        return
    with _UNDO_LOCK:
        # 요청 밖 편집(F8 캡처 등): 앞의 편집이 아직 기록 전이면 지금 모습으로 마무리한다.
        # state를 준 경우엔 그게 앞 편집이 끝난 모습이다(그 뒤에 이번 편집이 이미 일어났다).
        _settle_loose_undo_locked(after=state)
        _undo_loose_pending = _capture_snapshot() if state is None else state


def _settle_loose_undo_locked(after=None):
    global _undo_loose_pending
    if _undo_loose_pending is None:
        return
    before, _undo_loose_pending = _undo_loose_pending, None
    undo_history.record(before, _capture_snapshot() if after is None else after, None)


def _settle_undo_for_display():
    """화면에 되돌리기 버튼 상태를 보내기 직전에 부른다. 지금까지의 편집을 기록에 반영한다."""
    holder = _UNDO_REQUEST.get()
    with _UNDO_LOCK:
        _settle_loose_undo_locked()
        if holder is not None and holder["before"] is not None:
            after = _capture_snapshot()
            if holder["entry"] is None:
                holder["entry"] = undo_history.record(holder["before"], after, holder["scope"])
            else:
                holder["entry"] = undo_history.refresh(holder["entry"], holder["before"], after, holder["scope"])
            # 이 모습으로 기록을 맞췄다 - 요청 끝에서 그 뒤로 바뀐 게 없으면 다시 찍지 않는다(4차 점검 G1).
            holder["settled_rev"] = _current_state_revision()


def _undo_scope_for_tab(tab):
    return UNDO_TAB_SCOPES.get((tab or "").strip().lower())


@app.middleware("http")
async def _track_undo_per_request(request, call_next):
    holder = {"before": None, "entry": None,
              "scope": _undo_scope_for_tab(request.headers.get("x-ornel-tab"))}
    token = _UNDO_REQUEST.set(holder)
    try:
        return await call_next(request)
    finally:
        _UNDO_REQUEST.reset(token)
        # 화면 갱신(broadcast_state_update)이 이미 마지막 모습으로 기록을 맞췄고 그 뒤 바뀐 게 없으면 건너뛴다 -
        # 예전엔 요청 끝마다 스냅샷·diff·깊은 복사를 또 해서 5,000단계 편집 1회에 1.15초를 더 썼다(4차 점검 G1).
        if holder["before"] is not None and holder.get("settled_rev") != _current_state_revision():
            try:
                with _UNDO_LOCK:
                    after = _capture_snapshot()
                    if holder["entry"] is None:
                        undo_history.record(holder["before"], after, holder["scope"])
                    else:
                        undo_history.refresh(holder["entry"], holder["before"], after, holder["scope"])
            except Exception as e:  # 기록 실패가 편집 자체를 실패로 만들면 안 된다
                print(f"[Ornel] 실행 취소 기록 실패: {e}")


def _undo_state_fields():
    summary = undo_history.summary()
    return {
        "undo_scopes": summary,
        # 예전 화면·도구와의 호환: 어느 범위든 되돌릴 것이 있는가.
        "can_undo": any(v["can_undo"] for v in summary.values()),
        "can_redo": any(v["can_redo"] for v in summary.values()),
    }

def _handle_ws_send_result(fut, ws):
    """Done-callback for a scheduled WebSocket send. run_coroutine_threadsafe only reports
    scheduling errors synchronously - the actual send happens later on the event loop, so
    without this callback a broken connection fails completely silently (see ROADMAP.md P0-4)
    and the dead socket is never removed from active_websockets."""
    try:
        fut.result()
    except Exception as e:
        print(f"[Ornel] WebSocket 전송 실패, 연결을 제거합니다: {e}")
        if ws in active_websockets:
            active_websockets.remove(ws)

# --- 실행 로그 (C-5) ---
#
# 예전엔 상태 메시지가 WebSocket으로 흘러가고 사라질 뿐이라 "밤새 돌렸는데 3시간 만에
# 멈췄다, 왜?"에 답할 방법이 없었다. 원격 알림이 들어온 뒤로는 더 필요해졌다 - 알림은
# 받는데 정작 무슨 일이었는지 확인할 곳이 없었기 때문.
#
# 별도 이벤트 체계를 새로 만들지 않고 broadcast_status 한 지점에서 모은다. 실행 시작/정지
# 사유·오류·트리거 알림·변수 정체 경고가 이미 전부 이 길을 지나가기 때문이다.
EXECUTION_LOG_MAX = 500
execution_log = collections.deque(maxlen=EXECUTION_LOG_MAX)
_log_seq = [0]
# 💾 실행 로그 저장(2026-11-07 사용자 요청). 500건을 넘으면 오래된 것부터 밀려나므로, 저장하지 않은 기록이 500건이
# 되는 순간(다음 한 건이 저장 안 한 기록을 밀어내기 직전) 자동 저장을 켰으면 저장하고, 껐으면 한 번 묻는다.
EXECUTION_LOG_DIR = os.path.join(LOGS_DIR, "실행 로그")
EXECUTION_LOG_KEEP_FILES = 100          # 자동 저장 파일은 이만큼만 두고 오래된 것은 휴지통으로(오래 켜 두기)
_log_unsaved = [0]                      # 마지막 저장(또는 지우기) 뒤 새로 쌓인 기록 수
_log_prompted_at = [0]                  # 마지막으로 '저장할까요?'를 물은 때의 _log_seq
_log_auto_save = [False]                # 앱 설정 auto_save_execution_log - 기록마다 설정 파일을 읽지 않게 들고 있는다
_DIAGNOSTIC_LOG_LOCK = threading.Lock()
_diagnostic_log_failed = False

# Full-state responses travel over both HTTP and WebSocket. Those channels can complete in a
# different order, so the frontend needs a server-issued monotonic revision to reject an older
# response that happens to arrive last. A list keeps mutation local without another global
# declaration at every call site, matching the nearby _log_seq pattern.
_STATE_REVISION = [0]
_STATE_REVISION_LOCK = threading.Lock()


def _advance_state_revision():
    with _STATE_REVISION_LOCK:
        _STATE_REVISION[0] += 1
        return _STATE_REVISION[0]


def _current_state_revision():
    with _STATE_REVISION_LOCK:
        return _STATE_REVISION[0]


def _diagnostic_log_paths():
    extra = crash_log.paths() if crash_log is not None else []
    return [STATUS_LOG_PATH] + [f"{STATUS_LOG_PATH}.{index}" for index in range(1, 4)] + extra


# 🧯 처리하지 못한 예외·네이티브 충돌·제대로 안 닫힌 실행(4차 점검 F1). startup_event가 만든다.
crash_log = None
# 📰 업데이트 뒤 처음 켤 때 보여 줄 '이번에 바뀐 것'(4차 점검 F2) - 사용자가 닫을 때까지.
_WHATS_NEW_PENDING = []
BEHAVIOR_NOTICES_PATH = os.path.join(DATA_DIR, "behavior_notices.json")
_BEHAVIOR_LOCK = threading.Lock()


def _app_version():
    try:
        import build_info
        return str(getattr(build_info, "APP_VERSION", "") or "")
    except Exception:
        return ""


def _version_label():
    """⚙️ 설정에 보이는 버전. 바탕화면 'RUNNIVE 최신판'으로 열면 그 커밋의 시각, 배포판이면 만든 커밋 번호가 붙는다."""
    import build_info
    built = os.environ.get("ORNEL_BUILD_LABEL", "").strip() or str(getattr(build_info, "SOURCE_REVISION", "") or "")
    return " · ".join(part for part in (_app_version(), built[:60]) if part)


def _behavior_notice_seen(macro, change_id):
    """이 매크로에 이 규칙 변경을 이미 알렸나. 처음이면 '알렸음'으로 적고 False(그래서 한 번만 알린다)."""
    key = f"{macro}\u241f{change_id}"
    with _BEHAVIOR_LOCK:
        try:
            with open(BEHAVIOR_NOTICES_PATH, encoding="utf-8") as handle:
                seen = set(json.load(handle) or [])
        except (OSError, ValueError, TypeError):
            seen = set()
        if key in seen:
            return True
        seen.add(key)
        try:
            os.makedirs(os.path.dirname(BEHAVIOR_NOTICES_PATH), exist_ok=True)
            tmp = BEHAVIOR_NOTICES_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(sorted(seen)[-2000:], handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, BEHAVIOR_NOTICES_PATH)
        except OSError:
            pass
    return False


def _backup_saves_before_update(old_version, new_version):
    """판이 바뀐 뒤 처음 켤 때 저장한 매크로를 한 벌 남긴다(4차 점검 F1 - 새 판이 저장 형식을 바꿔도 되돌릴 수 있게).
    최근 3벌만 둔다. 실패해도 켜기는 계속한다."""
    import shutil
    try:
        from backend.data_backup import _direct_entry
        names = [n for n in os.listdir(SAVES_DIR) if n.lower().endswith((".json", ".ams"))
                 and not n.startswith(("app_settings", "notify_config", "recent_files"))
                 and _direct_entry(SAVES_DIR, n)]
    except OSError:
        return None
    if not names:
        return None
    root = os.path.join(DATA_DIR, "backups")
    target = os.path.join(root, f"before-{new_version}-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        os.makedirs(target, exist_ok=True)
        for name in names:
            shutil.copy2(os.path.join(SAVES_DIR, name), os.path.join(target, name))
        old = sorted(d for d in os.listdir(root) if d.startswith("before-"))
        for stale in old[:-3]:
            MacroEngine._send_to_recycle_bin(os.path.join(root, stale))     # 지우기는 휴지통으로
    except Exception as exc:
        print(f"[Ornel] 업데이트 전 백업 실패: {exc}")
        return None
    return target


def _start_release_bookkeeping():
    """켤 때 한 번: 판이 바뀌었으면 매크로를 백업하고 '이번에 바뀐 것'을 화면에 띄울 준비를 한다(4차 점검 F1·F2)."""
    global _WHATS_NEW_PENDING
    current = _app_version()
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        last = str(cfg.get("last_run_version") or "")
        if not current or last == current:
            return
        if last:
            _backup_saves_before_update(last, current)
            _WHATS_NEW_PENDING = release_notes.whats_new_since(last, current)
        cfg["last_run_version"] = current
        try:
            _save_app_settings(cfg)
        except Exception:
            pass

def _append_execution_log(msg: str):
    """상태 메시지 하나를 로그에 쌓는다. 초당 여러 번 갱신되는 진행 표시는 로그로서 가치가
    없고 링버퍼만 밀어내므로 걸러낸다(녹화 이벤트 카운터, 녹화 준비 카운트다운)."""
    if not msg:
        return
    # 부르는 쪽(broadcast_status)이 이미 가렸다. 여기서 또 부르면 자격증명 수만큼
    # 파일을 다시 읽는 값을 두 배로 낸다.
    text = str(msg)
    if text.startswith("🔴 녹화 중") or ("초 후 녹화를 시작합니다" in text):
        return
    prev = execution_log[-1] if execution_log else None
    if prev and prev.get("message") == text:
        prev["count"] = prev.get("count", 1) + 1      # 같은 말이 연달아 오면 접어서 센다
        prev["time"] = time.time()
        return
    if (_log_auto_save[0] and len(execution_log) >= EXECUTION_LOG_MAX
            and _log_unsaved[0] >= EXECUTION_LOG_MAX):
        # 저장 안 한 기록으로 가득 찬 채 자동 저장이 켜졌다(묻는 창에서 켠 경우) - 이번 한 건이 가장 오래된 것을
        # 밀어내기 **전에** 저장한다. 예전 순서(쌓은 뒤 저장)로는 첫 기록 하나가 빠졌다(실제 앱 확인).
        _execution_log_full()
    _log_seq[0] += 1
    entry = {"id": _log_seq[0], "time": time.time(), "message": text, "count": 1}
    execution_log.append(entry)
    _log_unsaved[0] += 1
    if _log_unsaved[0] >= EXECUTION_LOG_MAX:
        _execution_log_full()
    global _diagnostic_log_failed
    try:
        with _DIAGNOSTIC_LOG_LOCK:
            diagnostics.append_rotating_jsonl(STATUS_LOG_PATH, entry)
        if _diagnostic_log_failed:
            _diagnostic_log_failed = False
            print("[Ornel] 진단 로그 저장이 다시 정상 동작합니다.")
    except Exception as exc:
        if not _diagnostic_log_failed:
            _diagnostic_log_failed = True
            print(f"[Ornel] 진단 로그 저장 실패: {type(exc).__name__}: {exc}")

def _execution_log_text(entries):
    """저장할 글: 머리 한 줄 + 오래된 것부터 '날짜 시각  내용 (×N)'. 메시지는 쌓을 때 이미 가렸다(broadcast_status)."""
    lines = [f"RUNNIVE 실행 로그 - {time.strftime('%Y-%m-%d %H:%M:%S')}에 저장, {len(entries)}건", ""]
    for item in entries:
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(item.get("time") or 0))
        count = int(item.get("count") or 1)
        lines.append(f"{when}  {item.get('message', '')}" + (f"  (×{count})" if count > 1 else ""))
    return "\n".join(lines) + "\n"


def _write_execution_log(path, entries):
    """임시 파일에 쓴 뒤 바꾼다 - 쓰다 끊겨도 반쪽 파일이 남지 않는다. 메모장이 한글을 바로 읽게 BOM을 붙인다."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="\r\n") as handle:
        handle.write(_execution_log_text(entries))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    return path


def _mark_execution_log_saved():
    _log_unsaved[0] = 0
    _log_prompted_at[0] = _log_seq[0]


def _auto_save_execution_log():
    """자동 저장: 데이터 폴더의 '실행 로그' 폴더에 시각 이름으로. 오래된 파일은 EXECUTION_LOG_KEEP_FILES개만 남긴다."""
    entries = list(execution_log)
    # 이름 끝 번호는 늘 세 자리로 붙인다 - 같은 초에 두 번 저장하면 '…-2.txt'가 '….txt'보다 앞에 정렬돼,
    # 이름순으로 오래된 것을 고르는 정리가 새 파일을 지웠다(시험으로 찾음).
    stamp = time.strftime("%Y%m%d-%H%M%S")
    n = 1
    path = os.path.join(EXECUTION_LOG_DIR, f"실행로그-{stamp}-{n:03d}.txt")
    while os.path.exists(path):
        n += 1
        path = os.path.join(EXECUTION_LOG_DIR, f"실행로그-{stamp}-{n:03d}.txt")
    _write_execution_log(path, entries)
    _mark_execution_log_saved()
    try:
        old = sorted(name for name in os.listdir(EXECUTION_LOG_DIR)
                     if name.startswith("실행로그-") and name.endswith(".txt"))
        for stale in old[:-EXECUTION_LOG_KEEP_FILES]:
            MacroEngine._send_to_recycle_bin(os.path.join(EXECUTION_LOG_DIR, stale))   # 지우기는 휴지통으로
    except Exception as exc:
        print(f"[Ornel] 오래된 실행 로그 정리 실패: {exc}")
    return path, len(entries)


def _execution_log_full():
    """저장하지 않은 기록이 500건이 됐다 - 다음 한 건부터 저장 안 한 기록이 밀려난다."""
    if _log_auto_save[0]:
        try:
            path, count = _auto_save_execution_log()
        except Exception as exc:
            _log_unsaved[0] = 0          # 실패해도 매 건마다 다시 시도하지 않는다 - 다음 500건에 다시
            print(f"[Ornel] 실행 로그 자동 저장 실패: {exc}")
            broadcast_status(f"⚠️ 실행 로그를 자동 저장하지 못했습니다: {exc}")
            return
        broadcast_status(f"💾 실행 로그 {count}건을 자동 저장했습니다: {path}")
        return
    if _log_seq[0] - _log_prompted_at[0] >= EXECUTION_LOG_MAX:     # 500건마다 한 번만 묻는다
        _log_prompted_at[0] = _log_seq[0]
        broadcast_ui_command("execution_log_full")


def broadcast_status(msg: str):
    """Callback passed to MacroEngine to push updates to the UI via WebSocket.

    **가린 문구를 화면에도 그대로 보낸다.** 예전에는 로그에만 scrub을 걸고 WebSocket에는
    원문 msg를 실어 보냈다. 그래서 클립보드에 복사해둔 비밀번호를 "변수에 값 저장"으로 담으면
    실행 로그에는 ●●●●로 남는데 **상태 표시줄에는 평문이 그대로 떴다** - 도움말이
    "저장한 값은 다시 보여주지 않습니다, 화면에 띄우는 순간 스크린샷이나 화면 공유로
    새기 때문입니다"라고 약속한 바로 그 경로다. 한 번만 가리고 둘 다 그것을 쓴다."""
    text = scrub_secrets(str(msg))
    _append_execution_log(text)
    if _loop is None: return
    payload = json.dumps({"type": "status", "message": text}, ensure_ascii=False)
    for ws in list(active_websockets):
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send_text(payload), _loop)
            fut.add_done_callback(lambda f, ws=ws: _handle_ws_send_result(f, ws))
        except Exception as e:
            print(f"[Ornel] WebSocket 전송 예약 실패: {e}")

# 상태 전체가 필요 없는 창(상태 바)의 소켓 - broadcast_state_update가 건너뛴다(4차 점검 G3).
_LITE_WEBSOCKETS = set()


# 🧩 바뀐 칸만 보내기(4차 점검 G3). 직전에 보낸 상태를 칸별 JSON으로 기억했다가, 다음엔 달라진 칸만(액션은 바뀐 것만) 보낸다.
# 화면은 base_revision이 자기 것과 같을 때만 덧붙이고, 어긋나면 전체를 다시 받는다(GET /api/state).
_SENT_STATE = {"parts": None, "revision": None}
_SENT_STATE_LOCK = threading.Lock()


def _state_parts(state):
    parts = {}
    for key, value in state.items():
        if key == "actions" and isinstance(value, dict):
            parts[key] = {aid: json.dumps(item, ensure_ascii=False, default=str, sort_keys=True)
                          for aid, item in value.items()}
        else:
            parts[key] = json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)
    return parts


def _state_patch(previous, parts, state):
    """(바뀐 최상위 칸, 액션 바꿈 {"set", "delete"} 또는 None, 없어진 칸)."""
    changed, actions = {}, None
    for key, part in parts.items():
        old = previous.get(key)
        if key == "actions" and isinstance(part, dict) and isinstance(old, dict):
            updated = {aid: state["actions"][aid] for aid, text in part.items() if old.get(aid) != text}
            removed = [aid for aid in old if aid not in part]
            if updated or removed:
                actions = {"set": updated, "delete": removed}
        elif old != part:
            changed[key] = state[key]
    return changed, actions, [key for key in previous if key not in parts]


def broadcast_state_update():
    """Push the full state to all connected clients after any change. block_sync_origin
    identifies the client whose block-canvas sync caused this change (None for everything
    else) - see the _block_sync_origin ContextVar above."""
    # Advance even with no connected event loop. A later HTTP /api/state response must still be
    # newer than a state fetched before this mutation.
    _advance_state_revision()
    _settle_undo_for_display()
    if _loop is None: return
    # 상태 바(overlay)·알림 창은 상태 전체를 쓰지 않는다 - 매크로 전체(5,000단계면 4MB)를 그 창들에까지 보내지 않는다(4차 점검 G3).
    targets = [ws for ws in list(active_websockets) if ws not in _LITE_WEBSOCKETS]
    if not targets:
        return
    state = get_full_state()
    origin = _block_sync_origin.get()
    parts = _state_parts(state)
    with _SENT_STATE_LOCK:
        previous, base = _SENT_STATE["parts"], _SENT_STATE["revision"]
        _SENT_STATE.update(parts=parts, revision=state.get("state_revision"))
    if previous is None:
        payload = json.dumps({"type": "state_update", "data": state, "block_sync_origin": origin},
                             ensure_ascii=False, default=str)
    else:
        changed, actions, removed = _state_patch(previous, parts, state)
        payload = json.dumps({"type": "state_patch", "data": changed, "actions": actions, "removed": removed,
                              "base_revision": base, "state_revision": state.get("state_revision"),
                              "block_sync_origin": origin}, ensure_ascii=False, default=str)
    for ws in targets:
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send_text(payload), _loop)
            fut.add_done_callback(lambda f, ws=ws: _handle_ws_send_result(f, ws))
        except Exception as e:
            print(f"[Ornel] WebSocket 전송 예약 실패: {e}")

def broadcast_dry_run_event(payload: dict):
    """Callback passed to MacroEngine (engine.dry_run_event_callback) to push rehearsal log
    lines and "assume true/false?" questions to the UI. Same pattern as broadcast_status, but a
    distinct message type so the frontend can accumulate these into a log instead of overwriting
    the single status line."""
    if _loop is None: return
    msg = json.dumps({"type": "dryrun_event", **payload}, ensure_ascii=False, default=str)
    for ws in list(active_websockets):
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send_text(msg), _loop)
            fut.add_done_callback(lambda f, ws=ws: _handle_ws_send_result(f, ws))
        except Exception as e:
            print(f"[Ornel] WebSocket 전송 예약 실패: {e}")

def broadcast_execution_status(data: dict, kind: str = "execution_status"):
    """Callback passed to MacroEngine (engine.execution_status_callback) to push live
    cycle/action progress to the floating overlay window (frontend/overlay.html) - and to the
    main window too, since both share this one WebSocket. Same pattern as broadcast_dry_run_event.

    AI 실행의 진행은 kind="agent_execution_status"로 보낸다 - 상태 바만 받는다. 본 창이 받으면 지금 열린
    (다른) 매크로의 순서도에 AI 매크로의 단계 번호를 칠한다."""
    if _loop is None: return
    msg = json.dumps({"type": kind, "data": data}, ensure_ascii=False, default=str)
    for ws in list(active_websockets):
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send_text(msg), _loop)
            fut.add_done_callback(lambda f, ws=ws: _handle_ws_send_result(f, ws))
        except Exception as e:
            print(f"[Ornel] WebSocket 전송 예약 실패: {e}")

# 👁 연결된 AI가 이 PC 화면을 본 것을 상태 바에 몇 초 띄운다(4차 점검 B2). 연달아 보면 표시 시간만 늘어난다.
_AI_LOOK_NOTICE = {"text": "", "until": 0.0}
_AI_LOOK_NOTICE_SECONDS = 4.0
_AI_LOOK_LOCK = threading.Lock()


def _app_window_exists():
    """pywebview 본 창이 있나(숨은 창 포함). 창 없이 서버만 띄운 실행(시험·명령줄)에서 상태 바를 만들면
    pywebview가 돌지 않아 닫기(destroy)가 끝나지 않고, 실행 정리가 거기서 멈춰 다음 실행이 막혔다."""
    try:
        import webview
        return bool(getattr(webview, "windows", None))
    except Exception:
        return False


def _show_overlay_if_app_window():
    if _app_window_exists():
        execution_overlay_window.show_overlay()


def _overlay_notice_now():
    """상태 바가 지금 보여 줄 알림(없으면 None) - 막 뜬 상태 바가 /api/state로 읽는다."""
    if time.time() >= _AI_LOOK_NOTICE["until"]:
        return None
    return dict(_AI_LOOK_NOTICE)


def _run_in_progress():
    return bool(getattr(engine, "is_running", False)) or (
        agent_runtime is not None and agent_runtime.has_active_run())


# 🖼 화면 보기 권한을 첫 요청 때 묻는다(4차 점검 B2) - {연결: {"at": 시각}}. 앱 창의 질문 창이 답한다.
_CAPTURE_REQUESTS = {}
# 거절한 연결은 잠시 다시 묻지 않는다(5차 점검 C2) - AI가 다시 시도할 때마다 창이 뜨지 않게. {연결: 거절한 시각}
_CAPTURE_DENIED = {}
CAPTURE_DENIED_QUIET_SECONDS = 600
_CAPTURE_REQUEST_TTL = 30 * 60


def _request_capture_permission(connection_id):
    """화면 권한이 꺼진 연결이 화면을 보려 했다 - 앱에서 켤지 묻고, AI에게는 '물었으니 허락 뒤 다시'라고 답한다."""
    now = time.time()
    if now - _CAPTURE_DENIED.get(connection_id, -1e12) < CAPTURE_DENIED_QUIET_SECONDS:
        return JSONResponse(status_code=403, content={
            "status": "error", "code": "capture_permission_denied",
            "message": "사용자가 이 AI 연결의 화면 보기를 거절했습니다. 다시 요청하지 말고 화면 없이 할 수 있는 방법을 사용하세요."})
    fresh = connection_id not in _CAPTURE_REQUESTS
    _CAPTURE_REQUESTS[connection_id] = {"at": now}
    if fresh:
        broadcast_status(f"🖼 AI 연결 '{_connection_label(connection_id)}'이(가) 화면을 보려고 합니다 - 앱에서 승인할지 선택해 주세요.")
        threading.Thread(target=app_notifier.show_approval_notice, daemon=True).start()
    return JSONResponse(status_code=403, content={
        "status": "error", "code": "capture_permission_requested",
        "message": ("이 AI 연결은 아직 화면을 볼 수 없습니다. 사용자에게 RUNNIVE 화면에서 '화면 보기'를 승인해 달라고 요청했습니다. "
                    "사용자가 승인한 뒤 같은 요청을 다시 전송하세요. 거절하면 화면 없이 할 수 있는 방법을 사용하세요."),
    })


def _local_key_state():
    """🔑 명령줄 열쇠(agent_token)의 잠김·화면 보기 허락. 설정을 못 읽으면 잠긴 쪽·화면 끈 쪽으로 본다."""
    try:
        cfg = _load_app_settings()
    except Exception:
        return {"locked": True, "capture": False}
    return {"locked": cfg.get("local_key_locked") is True, "capture": cfg.get("local_key_capture") is True}


def _set_local_key(**changes):
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        for key, value in changes.items():
            cfg[f"local_key_{key}"] = bool(value)
        _save_app_settings(cfg)


LOCAL_KEY_LABEL = "명령줄(이 PC의 로컬 연결 키)"


def _connection_label(connection_id):
    if connection_id == "local":
        return LOCAL_KEY_LABEL
    try:
        return agent_connections.label_for(connection_id) or connection_id
    except Exception:
        return connection_id


@app.get("/api/settings/agent-capture-requests/pending")
def local_pending_capture_request(request: Request):
    denied = _not_app_read(request)
    if denied:
        return denied
    now = time.time()
    for connection_id, item in list(_CAPTURE_REQUESTS.items()):
        if now - item["at"] > _CAPTURE_REQUEST_TTL:
            _CAPTURE_REQUESTS.pop(connection_id, None)
    if not _CAPTURE_REQUESTS:
        return {"pending": None}
    connection_id = min(_CAPTURE_REQUESTS, key=lambda key: _CAPTURE_REQUESTS[key]["at"])
    return {"pending": {"connection": connection_id, "label": _connection_label(connection_id)}}


class CaptureRequestAnswer(BaseModel):
    connection: str
    approved: bool


@app.post("/api/settings/agent-capture-requests/answer")
def local_answer_capture_request(req: CaptureRequestAnswer, request: Request):
    """허락하면 그 연결의 '화면 보기' 권한을 켠다(⚙️ AI 연결에서 다시 끌 수 있다). 앱 창에서만 - AI가 스스로 못 켜게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if _CAPTURE_REQUESTS.pop(req.connection, None) is None:
        return {"status": "noop"}
    if not req.approved:
        _CAPTURE_DENIED[req.connection] = time.time()
        broadcast_status(f"🖼 '{_connection_label(req.connection)}'의 화면 보기를 승인하지 않았습니다.")
        return {"status": "denied"}
    if req.connection == "local":
        try:
            _set_local_key(capture=True)
        except Exception:
            return JSONResponse(status_code=500, content={
                "status": "error", "code": "save_failed", "message": "설정을 저장하지 못했습니다."})
        broadcast_status(f"🖼 '{LOCAL_KEY_LABEL}'이(가) 화면을 볼 수 있게 했습니다(⚙️ AI 연결에서 취소할 수 있습니다).")
        return {"status": "approved"}
    try:
        current = sorted(agent_connections.permissions_for_client(req.connection))
        agent_connections.update_permissions(req.connection, sorted(set(current) | {"capture"}))
    except AgentConnectionError as exc:
        return _connection_error(exc)
    broadcast_status(f"🖼 '{_connection_label(req.connection)}'이(가) 화면을 볼 수 있게 했습니다(⚙️ AI 연결에서 끌 수 있습니다).")
    return {"status": "approved"}


def _agent_observe_region(region):
    """영역 없이 보면 기본은 **맨 앞 창만**(4차 점검 B2). 모든 모니터에는 다른 창의 메신저·고객 정보도 담긴다.
    맨 앞 창을 모르면 마우스가 있는 모니터 한 대. 돌려주는 값: (영역, 사람에게 보일 이름)."""
    if region:
        return region, "선택한 영역"
    if _load_app_settings().get("agent_observe_scope") == "all":
        return None, "모든 모니터"
    try:
        for rect, label in ((window_utils.foreground_window_rect(), "맨 앞 창"),
                            (window_utils.monitor_rect_at_cursor(), "모니터 한 대")):
            clipped = _clip_to_screens(rect)
            if clipped:
                return clipped, label
    except Exception:
        pass
    return None, "모든 모니터"


def _clip_to_screens(rect):
    """최대화한 창은 화면 밖으로 몇 픽셀 나간다(-8 등) - 모든 모니터를 합친 사각형 안으로 자른다."""
    if not rect:
        return None
    try:
        left0, top0 = window_utils.virtual_screen_origin()
        import ctypes as _ct
        width, height = _ct.windll.user32.GetSystemMetrics(78), _ct.windll.user32.GetSystemMetrics(79)
    except Exception:
        return list(rect)
    left, top = max(int(rect[0]), left0), max(int(rect[1]), top0)
    right, bottom = min(int(rect[2]), left0 + width), min(int(rect[3]), top0 + height)
    return [left, top, right, bottom] if right > left and bottom > top else None


class AgentObserveScopeRequest(BaseModel):
    scope: str


def _ai_call_limits():
    try:
        return ai_call_budget.limits_from_settings(_load_app_settings())
    except Exception:
        return {"per_run": ai_call_budget.DEFAULT_PER_RUN, "per_day": ai_call_budget.DEFAULT_PER_DAY}


_ai_call_daily = ai_call_budget.DailyBudget(os.path.join(DATA_DIR, "ai_call_budget.json"),
                                            lambda: _ai_call_limits()["per_day"])


class AiCallLimitsRequest(BaseModel):
    per_run: Optional[int] = None
    per_day: Optional[int] = None


@app.get("/api/settings/ai-call-limits")
def get_ai_call_limits():
    """🧮 AI 질문 상한과 오늘 쓴 횟수(⚙️ 설정 → AI 연결)."""
    return {"status": "ok", **_ai_call_limits(), "today": _ai_call_daily.status()}


@app.post("/api/settings/ai-call-limits")
def local_set_ai_call_limits(req: AiCallLimitsRequest, request: Request):
    """🧮 AI 질문 상한 바꾸기. 앱 창에서만 - 연결된 AI가 제 상한을 올리지 못하게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        for field, key in (("per_run", "ai_calls_per_run"), ("per_day", "ai_calls_per_day")):
            value = getattr(req, field)
            if value is None:
                continue
            if not ai_call_budget.LIMIT_MIN <= int(value) <= ai_call_budget.LIMIT_MAX:
                return {"status": "error", "message": f"상한은 {ai_call_budget.LIMIT_MIN}~{ai_call_budget.LIMIT_MAX}번으로 입력해 주세요."}
            cfg[key] = int(value)
        try:
            _save_app_settings(cfg)
        except Exception:
            return JSONResponse(status_code=500, content={
                "status": "error", "code": "save_failed", "message": "설정을 저장하지 못했습니다."})
    return {"status": "ok", **_ai_call_limits(), "today": _ai_call_daily.status()}


@app.post("/api/settings/agent-observe-scope")
def local_set_agent_observe_scope(req: AgentObserveScopeRequest, request: Request):
    """👁 AI가 영역 없이 볼 때의 범위. 앱 창에서만 - AI가 스스로 넓히지 못하게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if req.scope not in ("front", "all"):
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "invalid_scope", "message": f"알 수 없는 범위입니다: {req.scope}"})
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        cfg["agent_observe_scope"] = req.scope
        try:
            _save_app_settings(cfg)
        except Exception:
            return JSONResponse(status_code=500, content={
                "status": "error", "code": "save_failed", "message": "설정을 저장하지 못했습니다."})
    return {"status": "ok", "scope": req.scope}


def _note_ai_screen_look(region=None, where=None):
    """연결된 AI가 화면을 봤다 - 실행 로그·상태줄에 남기고 상태 바에 잠깐 띄운다. 예전엔 기록도 표시도 없었다.
    상태 바를 이 알림 때문에 띄웠으면 몇 초 뒤 내린다(그 사이 실행이 시작됐으면 그대로 둔다)."""
    where = where or ("선택한 영역" if region else "모든 모니터")
    text = f"👁 연결된 AI가 화면을 봤습니다({where})"
    broadcast_status(text)
    with _AI_LOOK_LOCK:
        _AI_LOOK_NOTICE["text"] = text
        _AI_LOOK_NOTICE["until"] = time.time() + _AI_LOOK_NOTICE_SECONDS
        notice = dict(_AI_LOOK_NOTICE)
    broadcast_event({"type": "overlay_notice", "data": notice})
    if _run_in_progress():
        return                      # 실행 중이면 상태 바가 이미 떠 있다 - 알림 줄에만 보인다
    try:
        if not _app_window_exists():
            return                  # 창이 없는 실행(시험·서버만) - 띄울 곳이 없다
        if execution_overlay_window._overlay_window is not None:
            return
        execution_overlay_window.show_overlay()
    except Exception:
        return

    def _hide_when_quiet():
        while True:
            left = _AI_LOOK_NOTICE["until"] - time.time()
            if left <= 0:
                break
            time.sleep(min(left, 1.0) + 0.05)
        if not _run_in_progress():
            execution_overlay_window.hide_overlay()
    threading.Thread(target=_hide_when_quiet, daemon=True).start()


_PACKAGED_FAILURES: Dict[str, set] = {}


def _repeat_failure(data, owner) -> bool:
    """이 실행에서 같은 단계·같은 종류의 '멈추지 않은' 실패 자료를 이미 만들었나(그러면 또 만들지 않는다)."""
    if data.get("outcome") == "매크로 정지":
        return False
    run_key = str(data.get("run_id") or f"engine:{id(owner)}:{getattr(owner, '_global_start_mono', 0)}")
    key = (str(data.get("action_name") or ""), str(data.get("action_index")), str(data.get("kind") or ""))
    seen = _PACKAGED_FAILURES.setdefault(run_key, set())
    if key in seen:
        return True
    seen.add(key)
    while len(_PACKAGED_FAILURES) > 50:
        _PACKAGED_FAILURES.pop(next(iter(_PACKAGED_FAILURES)))
    return False


def broadcast_execution_failure(data, source_engine=None):
    """실패 요약을 화면으로 밀어준다(engine.failure_callback). data가 None이면 '실패 없음'.

    실행 로그를 대체하는 것이 아니라, 로그 수백 줄 위에 "어느 액션에서 왜 멈췄는지"를
    먼저 보여주기 위한 상위 알림이다. 로그는 그대로 남는다.

    같은 자리에서 실패 분석 패키지도 만든다. 화면은 창을 닫으면 사라지지만, 나중에
    "어젯밤에 왜 멈췄지"를 보려면 그때의 화면과 직전 단계가 파일로 남아 있어야 한다.
    리허설(dry_run)에는 만들지 않는다 - 실제로 실패한 실행이 아니다.

    **같은 실행에서 같은 단계가 같은 이유로 되풀이해 실패하면 자료는 처음 한 번만 만든다**(실행을 멈추게
    한 실패는 늘 만든다). 예전엔 '계속 진행' 단계가 반복 중에 실패하거나 '다시 시도'할 때마다 화면 사진까지
    한 벌씩 생겨, 최근 20건 한도가 차서 정작 중요한 실패 자료가 밀려 지워졌다."""
    if data and not data.get("dry_run"):
        owner = source_engine if source_engine is not None else engine
        package = None
        if not _repeat_failure(data, owner):
            package = failure_package.build(
                data, engine=owner, execution_log=execution_log, data_dir=DATA_DIR,
                scrub=scrub_secrets)
        if package:
            # 화면이 [열기] 버튼을 걸 수 있게 요약에 붙여준다. /api/engine/failure도 같이 본다.
            data["package"] = package
            if owner is not None:
                owner.last_failure = data
            broadcast_status(f"🧾 실패 분석 패키지를 저장했습니다: {package['folder']}")
    if _loop is None: return
    # 화면의 실패 카드도 가린다(라운드 5). 실패 자료 파일은 가렸지만 카드의 '자세히'에는 '없는 경로'처럼 펼친
    # ${비밀:이름} 값이 그대로 떴다 - 도움말의 "저장한 값은 다시 보여주지 않습니다"가 깨진 자리였다.
    msg = json.dumps({"type": "execution_failure", "data": scrub_secrets(data)}, ensure_ascii=False, default=str)
    for ws in list(active_websockets):
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send_text(msg), _loop)
            fut.add_done_callback(lambda f, ws=ws: _handle_ws_send_result(f, ws))
        except Exception as e:
            print(f"[Ornel] WebSocket 전송 예약 실패: {e}")

def broadcast_ui_command(command: str, **extra):
    """백엔드에서 프론트의 UI 동작을 하나 트리거한다. 지금은 전역 핫키(F9)가 "중단 지점부터
    재개" 확인창을 띄우는 데만 쓴다 - 그 확인창은 사용자가 골라야 하는 질문이라 백엔드가 대신
    결정할 수 없고, 모달 자체는 프론트에만 있기 때문이다. 같은 broadcast 패턴."""
    if _loop is None: return
    msg = json.dumps({"type": "ui_command", "command": command, **extra}, ensure_ascii=False)
    for ws in list(active_websockets):
        try:
            fut = asyncio.run_coroutine_threadsafe(ws.send_text(msg), _loop)
            fut.add_done_callback(lambda f, ws=ws: _handle_ws_send_result(f, ws))
        except Exception as e:
            print(f"[Ornel] WebSocket 전송 예약 실패: {e}")

def _parse_macro_bytes(filename: str, raw: bytes):
    """실행기(agent_runtime._read_macro_target)와 같은 방법으로 읽는다 - 같은 파일이면 같은 동작 지문이 나와야 한다."""
    text = raw.decode("utf-8")
    if filename.lower().endswith(".ams"):
        import script_format
        return script_format.parse_script(text, assets_dir=_verification_dirs()[1])
    return json.loads(text)


def _verification_dirs():
    """매크로 폴더와 그림 폴더 - 매크로 저장소가 쓰는 곳(앱에서는 SAVES_DIR·SCRIPT_ASSETS_DIR과 같다)."""
    store = workflow_store
    return (getattr(store, "saves_dir", None) or SAVES_DIR,
            getattr(store, "assets_dir", None) or SCRIPT_ASSETS_DIR)


_behavior_fp_cache = BehaviorFingerprintCache(_parse_macro_bytes)


def _saved_verification(filename: str):
    """저장된 매크로 파일의 **지금 버전** 확인 상태(확인됨·최근 실패·끝까지만·확인 전). 파일이 없거나 못 읽으면 None."""
    name = os.path.basename(str(filename or ""))
    path = os.path.join(_verification_dirs()[0], name)
    if not name or not os.path.isfile(path):
        return None
    fingerprint = _behavior_fp_cache.for_file(path)
    if fingerprint is None:
        return None
    try:
        return workflow_verification_store.state_for(name, fingerprint)
    except WorkflowVerificationError:
        return None


def _record_run_verification(run: dict):
    """✅ AI가 저장된 매크로를 실제로 돌린 결과를 그 버전의 확인 기록에 남긴다(리허설·편집기 내용·정지는 남기지 않는다)."""
    fingerprint = run.get("behavior_fingerprint")
    if not fingerprint or run.get("mode", "live") != "live":
        return
    verification = run.get("verification") if isinstance(run.get("verification"), dict) else {}
    kind = "trial" if run.get("initiator") == "write_trial" else "ai_live"
    try:
        workflow_verification_store.record(
            str(run.get("macro") or ""), fingerprint, status=str(run.get("status") or ""), kind=kind,
            conditions=verification.get("conditions") or [],
            duration_seconds=run.get("duration_seconds"),
            input_names=list((run.get("inputs") or {}).keys()),
            run_id=str(run.get("run_id") or ""))
    except (WorkflowVerificationError, OSError) as exc:
        print(f"[Ornel] 확인 기록 저장 실패: {exc}")


# ✅ 허락 전 시험 실행(✍️ 허락 창의 [▶ 허락 전에 한 번 돌려 보기]). 아주 짧은 실행은 허락 대기열에 실행 번호를
# 적기 전에 끝날 수 있다 - 그 결과는 잠시 여기 두었다가 번호를 적을 때 붙인다.
_WRITE_TRIAL_LOCK = threading.Lock()
_WRITE_TRIAL_EARLY: Dict[str, dict] = {}


def _write_trial_result(run: dict) -> dict:
    """허락 창에 보일 시험 실행 결과(조건은 이름과 통과 여부만, 실패 이유는 짧게)."""
    from .workflow_verifications import STATUS_TO_STATE
    status = str(run.get("status") or "")
    verification = run.get("verification") if isinstance(run.get("verification"), dict) else {}
    failure = run.get("failure") if isinstance(run.get("failure"), dict) else {}
    return {
        "status": status,
        "result_state": STATUS_TO_STATE.get(status) or ("stopped" if status == "stopped" else "failed"),
        "conditions": [{"name": str(c.get("name") or ""), "passed": bool(c.get("passed"))}
                       for c in (verification.get("conditions") or []) if isinstance(c, dict)],
        "duration_seconds": run.get("duration_seconds"),
        "why": (str(failure.get("why") or failure.get("message") or "")[:200] if status == "failed" else ""),
    }


def _settle_write_trial(run: dict):
    run_id = str(run.get("run_id") or "")
    result = _write_trial_result(run)
    with _WRITE_TRIAL_LOCK:
        if agent_write_approvals.finish_trial(run_id, result) is None:
            _WRITE_TRIAL_EARLY[run_id] = result
            while len(_WRITE_TRIAL_EARLY) > 20:
                _WRITE_TRIAL_EARLY.pop(next(iter(_WRITE_TRIAL_EARLY)))
    labels = {"verified": "결과 조건까지 통과", "failed": "실패", "completed_only": "끝까지 실행됨(결과 조건 없음)",
              "stopped": "대기 시간 초과로 정지" if run.get("stopped_by") == MacroEngine.STOP_BY_TIMEOUT else "직접 정지"}
    broadcast_status(f"✍️ 승인 전 시험 실행 끝 - {labels.get(result['result_state'], result['status'])}: "
                     f"{run.get('macro', '')}. 승인 창에서 결과를 보고 정하세요.")


# AI가 🩹 복구 방법을 쓴 실행의 결과 → 성적(True 통함 / False 안 통함). 도움말 규칙 그대로: 끝까지 돌면 통함
# (결과 조건을 확인하다 오류가 난 '검증 불가'도 끝까지는 돌았다), 다시 실패하면 안 통함, 직접 정지는 세지 않는다.
_RECIPE_RUN_VERDICT = {"completed": True, "succeeded": True, "completed_unverified": True,
                       "failed": False, "verification_failed": False}


def _journal_engine_copy_run(run: dict, initiator: str):
    """엔진 사본에서 돈 사람 실행을 실행 일지에 한 줄(라운드 8). 리허설은 남기지 않는다(▶와 같다)."""
    if run.get("mode", "live") != "live":
        return None
    status = str(run.get("status") or "")
    failure = run.get("failure") if isinstance(run.get("failure"), dict) else {}
    why, stopped_by = "", ""
    if status in ("completed", "succeeded", "completed_unverified"):
        outcome = "done"
    elif status in ("failed", "verification_failed"):
        outcome = "failed"
        why = str(failure.get("why") or failure.get("message") or run.get("last_message") or "")
    elif status == "stopped":
        outcome = "stopped"
        started = float(run.get("started_at") or 0)
        stopped_by = (_USER_STOP_BY.get("who") if _USER_STOP_AT >= started else "") \
            or str(run.get("stopped_by") or "")
        why = str(run.get("last_message") or "") if stopped_by == MacroEngine.STOP_BY_TIMEOUT else ""
    else:
        outcome = ""        # 모르는 결과 - 줄은 남기지 않지만 '도는 중' 표시는 지운다(다음에 켤 때 거짓 '끝나지 못함'이 안 되게)
    try:
        return run_journal.record_finished(
            run.get("macro", ""), initiator=initiator, started_at=run.get("started_at") or run.get("created_at"),
            ended_at=run.get("finished_at"), outcome=outcome, why=why, stopped_by=stopped_by,
            issues=run.get("issues") if isinstance(run.get("issues"), dict) else None,
            run_id=str(run.get("run_id") or "") or None)
    except OSError as exc:
        print(f"[Ornel] 실행 일지 저장 실패: {exc}")
        return None


def _journal_engine_copy_begin(run: dict, initiator: str):
    """엔진 사본 실행이 시작됐다고 디스크에 적는다(2026-11-26 디버깅) - 도는 중에 앱이 꺼져도 다음에 켤 때 '끝나지 못함'으로
    남고, Windows 종료·업데이트로 닫히면 '직접 정지'가 아니라 '끝나지 못함'으로 남는다(▶ 실행과 같다). 리허설은 남기지 않는다."""
    if run.get("mode", "live") != "live":
        return
    try:
        run_journal.begin_copy(str(run.get("run_id") or ""), run.get("macro", ""), initiator=initiator,
                               started_at=run.get("started_at") or run.get("created_at"))
    except Exception as exc:
        print(f"[Ornel] 실행 일지 저장 실패: {exc}")


def _on_agent_lifecycle(event: str, run: dict):
    """Reflect external agent runs in the ordinary app log/state so they are never invisible."""
    if event == "finished":
        _resume_yielded_watch()          # 🕊 비켜 줬던 감시를 이어 간다(4차 점검 D1)
    if run.get("initiator") == "write_trial":
        # 사람이 허락 창에서 누른 실제 실행 - AI 활동 통계에는 넣지 않고, 결과는 확인 기록과 허락 창에 남긴다.
        if event == "started":
            broadcast_status(f"✍️ 승인 전 시험 실행을 시작했습니다: {run.get('macro', '')} — 정지하려면 F10 또는 ■ 정지")
        elif event == "finished":
            _record_run_verification(run)
            _settle_write_trial(run)
            # 시작할 때 내린 본 창을 되살린다 - 허락 창의 결과를 봐야 저장할지 정할 수 있다.
            if _WINDOW_MINIMIZED_BY_ORNEL:
                _restore_user_window("승인 전 시험 실행")
        broadcast_state_update()
        return
    if run.get("initiator") == "hotkey" or run.get("initiator") == "schedule_resume":
        # ⌨ 매크로 단축키는 **사람이 시작한 실행**이다(라운드 8). 예전엔 아래 AI 갈래로 떨어져 상태줄에 'AI 에이전트가
        # 매크로를 시작했습니다'가 뜨고, AI 활동 통계·주간 일지의 AI 실행으로 세였으며, 실행 일지·실패 알림에서는 빠졌다.
        # ⏰ 로그인 뒤 예약 다시 켜기도 사람이 앱에서 켜 둔 것이라 같은 갈래다(AI 통계 아님, 일지·실패 알림은 남김).
        name = run.get("macro", "")
        resumed = run.get("initiator") == "schedule_resume"
        if event == "started":
            _journal_engine_copy_begin(run, "사용자(로그인 뒤 예약 다시 켜기)" if resumed else "사용자(단축키)")
            stop_keys = _stop_keys_text()
            broadcast_status(f"⏰ 로그인 뒤 예약을 다시 켜 두었습니다: {name} — 지정한 시각까지 대기합니다. 정지하려면 {stop_keys} 또는 ■ 정지"
                             if resumed else f"🎹 단축키로 시작했습니다: {name} — 정지하려면 {stop_keys} 또는 ■ 정지")
            if resumed:
                _show_desktop_notification("RUNNIVE ⏰ 예약을 다시 켜 두었습니다",
                                           f"'{os.path.splitext(name)[0]}' — 지정한 시각까지 대기합니다. 정지하려면 F10.")
        elif event == "finished":
            entry = _journal_engine_copy_run(run, "사용자(로그인 뒤 예약 다시 켜기)" if resumed else "사용자(단축키)")
            outcome = (entry or {}).get("outcome")
            what = "⏰ 다시 켜 둔 예약" if resumed else "🎹 단축키 실행"
            timed_out = (entry or {}).get("stopped_by") == MacroEngine.STOP_BY_TIMEOUT
            label = "대기 시간 초과로 정지" if timed_out else _run_journal_mod.OUTCOME_LABELS.get(outcome, run.get("status", "종료"))
            broadcast_status(f"{what} {label}: {name}")
            failure = run.get("failure") if isinstance(run.get("failure"), dict) else {}
            if outcome == "failed":
                _alert_run_failure(entry, {**failure, "why": (entry or {}).get("why") or failure.get("message")},
                                   name=name)
            elif timed_out:
                _alert_timeout_stop(entry, str(run.get("last_message") or ""), name=name)
            elif outcome == "done" and isinstance(run.get("issues"), dict):
                _report_run_issues(entry, run["issues"], name=name)
        broadcast_state_update()
        return
    if event == "finished":
        # 리허설은 실제 입력을 내지 않는다. 이를 완료된 업무로 저장하면 활동 화면의
        # 실행 횟수와 성공률이 실제보다 높아진다. mode가 없던 옛 호출만 live로 본다.
        if run.get("mode", "live") == "live":
            try:
                agent_metrics_store.record_run(run)
            except Exception as exc:
                print(f"[Ornel] 에이전트 실행 통계 저장 실패: {exc}")
            _record_run_verification(run)
        recipe_id = run.get("recovery_recipe_id")
        # 🩹 성적은 사람 실행(_settle_recipe_trial)과 같은 규칙으로 센다. 예전엔 사람이 멈춘 실행(■·F10·마우스
        # 움직임)과 끝까지 돌았지만 확인을 못 한 실행(검증 불가)까지 '안 통함 +1'이 돼, 멀쩡한 복구 방법이 AI가 고를
        # 때 뒤로 밀렸다(2026-11-26 디버깅 실측). 도움말: "직접 정지한 실행은 세지 않습니다".
        verdict = _RECIPE_RUN_VERDICT.get(str(run.get("status") or ""))
        # **그 복구 방법을 적용해 만든 파일로 돈 실행만** 센다(r25). 예전엔 AI가 실행에 recovery_recipe_id를 붙이기만 하면
        # 적용한 적 없는 복구 방법도 '통함 +1'이 됐다 - 이미 허락된 매크로를 세 번 돌리면 사람의 실패 카드에 '통함 3회'로 떴다.
        if recipe_id and run.get("mode") == "live" and verdict is not None:
            try:
                if recovery_recipe_store.was_applied(recipe_id, run.get("workflow_fingerprint")):
                    recovery_recipe_store.mark_result(recipe_id, verdict)
            except Exception as exc:
                print(f"[Ornel] 복구 방법 결과 저장 실패: {exc}")
    macro_name = run.get("macro", "current")
    short_id = str(run.get("run_id", ""))[:8]
    if event == "started":
        broadcast_status(f"🤖 AI 에이전트가 매크로를 시작했습니다: {macro_name} ({short_id})")
    elif event == "finished":
        labels = {
            "completed": "완료", "succeeded": "성공 확인 완료",
            "verification_failed": "성공 조건 미충족",
            "completed_unverified": "검증 불가", "failed": "오류", "stopped": "정지",
        }
        status = labels.get(run.get("status"), run.get("status", "종료"))
        broadcast_status(f"🤖 AI 에이전트 매크로 {status}: {macro_name} ({short_id})")
    broadcast_state_update()

import re

def process_name_collision(base_name: str, get_items_fn) -> str:
    # existing_names is a set (not a list) - see macro_core.py's _get_unique_action_name for why
    # list-based membership checks here made this effectively O(n^3) in the item count when many
    # items share one base_name.
    if not base_name:
        return base_name

    items = get_items_fn()
    existing_names = set()
    exact_matches = []
    pattern = re.compile(f"^{re.escape(base_name)} (\\d+)$")
    has_numbered = False
    for item in items:
        name = item.get("name")
        if not name:
            continue
        existing_names.add(name)
        if name == base_name:
            exact_matches.append(item)
        elif pattern.match(name):
            has_numbered = True

    if not exact_matches and not has_numbered:
        return base_name

    if exact_matches:
        for item in exact_matches:
            counter = 1
            while f"{base_name} {counter}" in existing_names:
                counter += 1
            new_name_for_old = f"{base_name} {counter}"
            item["name"] = new_name_for_old
            existing_names.add(new_name_for_old)
            existing_names.discard(base_name)

    counter = 1
    while f"{base_name} {counter}" in existing_names:
        counter += 1

    return f"{base_name} {counter}"

def _free_user_name(new_name, existing_names):
    """사용자가 정한 이름(만들 때 적은 이름·이름 바꾸기). **다른 사이클·액션의 이름은 절대 바꾸지 않는다** - 비어
    있으면 적은 그대로, 이미 있으면 이쪽에만 번호를 붙인다('로그인 2'). 예전에는 process_name_collision이 같은 이름의
    **원래 항목**을 '로그인 1'로 바꿨고(사용자가 손대지 않은 사이클이 말없이 바뀜), '로그인 1'만 있어도 비어 있는
    '로그인'을 못 쓰게 했다(2026-11-07 실제 앱 확인). 캡처할 때 붙는 자동 이름은 엔진의 _get_unique_action_name이
    따로 정한다."""
    if not new_name or new_name not in existing_names:
        return new_name
    counter = 2
    while f"{new_name} {counter}" in existing_names:
        counter += 1
    return f"{new_name} {counter}"


def get_unique_cycle_name(new_name: str, cycle_index: int = -1) -> str:
    return _free_user_name(new_name, {cyc.get("name") for i, cyc in enumerate(engine.cycles) if i != cycle_index})


def _next_cycle_name():
    """+ 사이클의 이름 - 비어 있는 다음 '사이클 N'. 지운 뒤에 더해도 있는 사이클 이름을 바꾸지 않는다."""
    names = {cyc.get("name") for cyc in engine.cycles}
    number = len(engine.cycles) + 1
    while f"사이클 {number}" in names:
        number += 1
    return f"사이클 {number}"

def make_copy_name(base_name: str, existing_names) -> str:
    """복제본 이름. **기존 항목의 이름은 절대 건드리지 않는다.**

    기존 두 헬퍼(_get_unique_action_name / process_name_collision)는 "첫 번째는 두 번째가
    생길 때까지 번호 없이" 규칙 때문에 같은 이름이 있으면 **원본을 개명한다**(좌클릭 ->
    좌클릭 1, 새것 -> 좌클릭 2). 캡처에는 맞는 규칙이지만 복제에는 아니다 - "물약 먹기"를
    복제했더니 원본이 "물약 먹기 1"로 바뀌면 사용자가 당황한다.
    "사본"을 붙이는 것이 번호보다 무엇인지도 분명하다."""
    base = (base_name or "").strip() or "이름 없음"
    cand = f"{base} 사본"
    if cand not in existing_names:
        return cand
    n = 2
    while f"{base} 사본 {n}" in existing_names:
        n += 1
    return f"{base} 사본 {n}"

def get_unique_action_name(new_name: str, action_id: str) -> str:
    return _free_user_name(new_name, {a.get("name") for aid, a in engine.actions.items() if aid != action_id})

def _dirty_from(fingerprint):
    """지문 하나로 '저장 안 한 변경'까지 가른다(engine.is_dirty와 같은 규칙) - 상태를 만들 때 지문을 두 번 재지 않게(4차 점검 G1)."""
    if not hasattr(engine, "macro_fingerprint"):
        return False
    saved = getattr(engine, "_saved_fingerprint", None)
    return fingerprint is None or saved is None or fingerprint != saved


def _scene_rehearsal_snapshot(*, stable=False, locked=False):
    from contextlib import nullcontext
    from backend.rehearsal_model import MacroSnapshot
    from macro_core import step_is_enabled

    with _RECORD_REVIEW_DOCUMENT_LOCK, (nullcontext() if locked else engine.lock):
        actions = copy.deepcopy(engine.actions)
        cycles = tuple(copy.deepcopy(engine.cycles))
        conditions = copy.deepcopy(engine.conditions)
        wait = engine.interval
        document = None if stable else (_OPENED_SEQ[0], dict(_OPENED_FILE))
    identity = json.dumps((document, actions, cycles, conditions, wait), sort_keys=True, default=str)
    revision = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    # Keep the raw revision while using the engine's enable rules on the copied steps.
    for cycle in cycles:
        steps = cycle.get("actions") if isinstance(cycle, dict) else None
        if isinstance(steps, (list, tuple)):
            for step in steps:
                if isinstance(step, dict) and "enabled" in step:
                    step["enabled"] = step_is_enabled(step)
    # Readiness can stand in for a visible image/text condition that detects its target.
    ready_conditions = frozenset(
        index for index, condition in enumerate(conditions)
        if isinstance(condition, dict)
        and condition.get("cond_type", "image") in ("image", "text")
        and condition.get("trigger_mode", "always") in ("always", "appear")
        and _saved_screen_condition_target_error(condition, default_type="image") is None
    )
    return MacroSnapshot(revision, actions, cycles, wait, ready_condition_indices=ready_conditions)


from backend.rehearsal_workspace import create_scene_router as _create_scene_router
app.include_router(_create_scene_router(_scene_rehearsal_snapshot, lambda: LOCAL_ORIGINS))
def _generation_document():
    """Called under the editor lock. Cover non-timeline edits and opening identical documents."""
    digest = engine.macro_fingerprint()
    if not digest:
        raise ValueError
    return _OPENED_SEQ[0], digest


from backend.rehearsal_api import desktop_router
app.include_router(desktop_router(sys.modules[__name__]))


def get_full_state():
    """Build the complete state object for the frontend."""
    active_agent_run = agent_runtime.get_active_run() if agent_runtime is not None else None
    # 지문은 한 번만 잰다 - 예전엔 is_dirty()와 macro_fingerprint()가 같은 지문을 두 번 쟀다(4차 점검 G1).
    _state_fp = engine.macro_fingerprint() if hasattr(engine, "macro_fingerprint") else None
    cycles_data = []
    for i, cyc in enumerate(engine.cycles):
        cycles_data.append({
            "index": i,
            "name": cyc.get("name", f"사이클 {i+1}"),
            "actions": cyc.get("actions", []),
            "loop_mode": cyc.get("loop_mode", "once"),
            "loop_count": cyc.get("loop_count", 1),
            # 사용자 지정 실행 순서(옛 파일·스크립트에 남아 있을 수 있다). 엔진은 이 순서대로 돈다
            # (_execute_cycle_logic_body) - 실행 지도가 실제 순서를 보이려면 화면에도 와야 한다. 읽기만 한다.
            "action_order_str": cyc.get("action_order_str", ""),
            "loop_duration": cyc.get("loop_duration", 1.0),
            "loop_duration_unit": cyc.get("loop_duration_unit", "초"),
            "interval_type": cyc.get("interval_type", "uniform"),
            "intervals": cyc.get("intervals", [{"min": 1.0, "max": 1.0, "unit": "초", "raw": "1.0"}]),
            # 사이클 반복 사이 대기(실제로 엔진이 읽는 값). 기본 0 = 대기 없음이라
            # 이 필드가 없는 기존 매크로는 예전과 똑같이 쉬지 않고 이어서 돈다.
            "repeat_interval_mode": cyc.get("repeat_interval_mode", "fixed"),
            "repeat_interval": cyc.get("repeat_interval", 0.0),
            "repeat_interval_unit": cyc.get("repeat_interval_unit", "s"),
            "repeat_interval_min": cyc.get("repeat_interval_min", 0.0),
            "repeat_interval_min_unit": cyc.get("repeat_interval_min_unit", "s"),
            "repeat_interval_max": cyc.get("repeat_interval_max", 0.0),
            "repeat_interval_max_unit": cyc.get("repeat_interval_max_unit", "s"),
            "repeat_sequence_type": cyc.get("repeat_sequence_type", "arithmetic"),
            "repeat_seq_start": cyc.get("repeat_seq_start", 0.0),
            "repeat_seq_step": cyc.get("repeat_seq_step", 0.0),
            "repeat_seq_custom": cyc.get("repeat_seq_custom", ""),
            # 🔁 목록마다 반복(loop_mode="for_each"). 안 쓰면 빈 값이라 이 설정을 모르는
            # 옛 매크로도 예전과 똑같이 동작한다.
            "for_each_var": cyc.get("for_each_var", ""),
            "for_each_item_var": cyc.get("for_each_item_var", ""),
            "for_each_index_var": cyc.get("for_each_index_var", ""),
            # 이 목록은 필드별 명시 투영이라(그대로 통과가 아님) 새 필드는 반드시 여기 추가해야
            # 프론트엔드에 도달한다 - 빠뜨리면 백엔드엔 저장되는데 UI엔 영원히 안 보인다.
            "window_binding": cyc.get("window_binding") or {
                "enabled": False, "title_pattern": "", "process_name": "",
                "align_enabled": False, "align_x": 0, "align_y": 0,
                "align_width": 1280, "align_height": 720,
            },
        })
    return {
        "state_revision": _current_state_revision(),
        "state": engine.state if hasattr(engine, 'state') else "IDLE",
        # 외부 에이전트 실행도 메인 창에서 보이고 F10/정지 버튼으로 끊을 수 있어야 한다.
        "is_running": bool(engine.is_running or _ACTION_TEST_ACTIVE.is_set() or active_agent_run),
        # 예약만 기다리는 리허설은 실행 상태(execution_status)를 한 번도 보내지 않는다 - 화면이 여기서 안다.
        "is_dry_run": bool(engine.is_running and engine.dry_run),
        "current_cycle_idx": engine.current_cycle_idx,
        "actions": getattr(engine, "actions", {}),
        "action_order": getattr(engine, "action_order", []),
        "action_times": action_times.summary(getattr(engine, "actions", {}) or {}),
        "cycles": cycles_data,
        "conditions": engine.conditions,
        "global_monitors": getattr(engine, "global_monitors", []),
        "global_cycles": getattr(engine, "global_cycles", []),
        "global_sequence": getattr(engine, "global_sequence", []),

        "global_settings": {
            "cycle_order": engine.global_cycle_order,
            "loop_mode": engine.global_loop_mode,
            "loop_count": engine.global_loop_count,
            "loop_duration": engine.global_loop_duration,
            "loop_duration_unit": getattr(engine, "global_loop_duration_unit", "s"),
        },
        "hide_overlay": getattr(engine, "hide_overlay", False),
        "place_new_actions": engine.should_place_new_action(),
        "use_antiban": getattr(engine, "use_antiban", True),
        # 🖐 사람이 마우스를 잡으면 물러나기. 매크로마다 다르게 쓰고 싶은 설정이라
        # 앱 설정이 아니라 매크로 파일에 담는다(use_antiban과 같은 취급).
        "stop_on_user_input": getattr(engine, "stop_on_user_input", False),
        "takeover_pause": getattr(engine, "takeover_pause", False),
        "yield_to_others": getattr(engine, "yield_to_others", False),
        # ▶ 시작할 때 위 실행 설정을 묻지 않는가(매크로 파일에 저장).
        "skip_run_options_prompt": getattr(engine, "skip_run_options_prompt", False),
        # 🆕 위 여섯 칸 중 이 매크로만 다르게 한 칸과 모든 매크로 기본값(설정 › 실행이 줄마다 보여 준다).
        "run_overrides": engine.current_run_overrides(),
        "run_defaults": _macro_core.run_defaults(),
        # 실행할 때마다 받아야 하는 입력 선언(4.0b). 값은 없다 - 시작 창이 이것으로 칸을 만든다.
        "inputs": getattr(engine, "inputs", []) or [],
        # 화면 녹화 상태 - 홈 탭 버튼 문구와 미리보기 모달이 쓴다.
        **engine.get_recording_progress(),
        "record_countdown_sec": getattr(engine, "record_countdown_sec", 3),
        "record_capture_key_up": getattr(engine, "record_capture_key_up", False),
        "record_capture_mouse_move": getattr(engine, "record_capture_mouse_move", False),
        "record_starting": getattr(engine, "_record_starting", False),
        "pending_record_count": len(getattr(engine, "_pending_record_steps", []) or []),
        # 간단 모드는 별도 데이터를 저장하지 않는다. 이 값은 현재 고급 모델을 안전하게
        # 한 줄로 표현할 수 있는지 매 상태 응답마다 다시 계산한 읽기 전용 투영이다.
        "simple_mode": simple_mode.inspect_engine(engine),
        "variables": getattr(engine, "variables", {}),
        "variable_initial": getattr(engine, "variable_initial", {}),
        "per_pc_variables": list(getattr(engine, "per_pc_variables", None) or []),
        "execution_status": (active_agent_run.get("progress", {}) if active_agent_run and not engine.is_running
                             else getattr(engine, "execution_status", {})),
        "agent_run": active_agent_run,
        "overlay_notice": _overlay_notice_now(),
        # 🧯 지난번 실행이 제대로 안 닫혔다 / 📰 업데이트 뒤 처음 - 화면이 한 번 알린다(4차 점검 F1·F2).
        "previous_crash": (None if crash_log is None or not crash_log.previous else {
            "started_at": crash_log.previous.get("started_at"),
            "native_crash": bool(crash_log.previous.get("native_crash")),
            "error_count": len(crash_log.previous.get("errors") or [])}),
        "version_label": _version_label(),
        "whats_new": [{"version": v, "lines": lines} for v, lines in _WHATS_NEW_PENDING],
        "safe_mode": SAFE_MODE,
        "safe_mode_reason": SAFE_MODE_REASON,
        # 중단 지점부터 재개 - 있으면 프론트가 "▶ 매크로 시작" 전에 이어서 할지 물어본다.
        # 지금 열린 매크로에 쓸 수 있는 자리만(다른 매크로·고친 매크로의 자리로 '이어서'를 묻지 않는다).
        "last_stop_point": engine.valid_stop_point() if hasattr(engine, "valid_stop_point") else None,
        # 저장 안 한 변경이 있는지 (종료 확인창·자동 저장의 기준). 편집 지점마다 플래그를
        # 세우는 대신 내용 지문을 비교하므로 엔드포인트를 빠뜨려 어긋날 일이 없다.
        "is_dirty": _dirty_from(_state_fp),
        # 💾 저장이 쓸 파일. 화면은 이 값을 따른다(실행 취소·버전 되돌리기로 바뀔 수 있다).
        "opened_file": _OPENED_FILE.get("name"),
        "opened_seq": _OPENED_SEQ[0],    # 열 때만 오른다(저장은 아님) - 홈 '액션 추가' 접기
        # ⏰ 로그인 뒤 예약 다시 켜기를 알리고 기다리는 중이면 그 매크로 - 화면이 [이번엔 켜지 않기]를 보인다.
        "schedule_resume_pending": _SCHEDULE_RESUME.get("macro"),
        # 열린 파일이 앱에 들어 있는 예제인가 - 💾 저장이 예제에 덮어쓰지 않고 이름을 묻게(테스터 점검 H1).
        "opened_example": _is_example_file(_OPENED_FILE.get("name")),
        "macro_fingerprint": _state_fp,
        **_undo_state_fields(),
    }

# 창이 여럿 맞을 때의 판단은 엔진과 나눠 쓴다(macro_core) - 같은 빠짐을 네 곳에서
# 따로 고치다 보면 반드시 하나가 남는다.
from macro_core import windows_matching_binding as _matching_windows
from macro_core import ambiguous_window_note as _ambiguous_window_message


def _resolve_capture_coord_space(x_abs, y_abs):
    """F8/스크롤 캡처 좌표를 현재 선택된 사이클의 창 바인딩에 맞춰 저장용 좌표로 바꾼다.
    반환: ((x, y), "absolute"|"relative"), 또는 (None, None) = 바인딩이 켜져 있는데 창을
    지금 찾을 수 없음. 이때 캡처는 반드시 차단한다 - 절대 좌표로 조용히 저장해버리면 그
    액션은 나중에 창 기준으로 번역되지 않는 채 섞여서, 바인딩이 주는 "엉뚱한 곳을 클릭하지
    않는다"는 보장이 깨진다."""
    idx = getattr(engine, "current_cycle_idx", 0)
    cyc = engine.cycles[idx] if 0 <= idx < len(engine.cycles) else {}
    wb = cyc.get("window_binding") or {}
    if not wb.get("enabled"):
        return (x_abs, y_abs), "absolute"
    맞는창 = _matching_windows(wb)
    # 여럿일 때는 맨 앞 창을 쓴다 - 사용자가 방금 그 창을 보며 F8을 눌렀으므로 맨 앞이
    # 곧 그 창일 가능성이 높다. 다만 **조용히는 안 간다**: 아니었다면 이 좌표는 엉뚱한
    # 원점으로 계산되어 **영구히 잘못 저장된다**(창을 못 찾을 때 캡처를 아예 막는 것과
    # 같은 이유다).
    말 = _ambiguous_window_message(wb, 맞는창, "잡을지")
    if 말:
        broadcast_status(f"⚠️ {말} (지금은 맨 앞 창을 기준으로 잡았습니다)")
    info = 맞는창[0] if 맞는창 else None
    # 최소화된 창의 자리는 (-32000, -32000) 근처의 쓰레기값이라 좌표가 32000씩 틀어진 채 저장된다.
    if info and window_utils.is_minimized(info["hwnd"]):
        return None, None
    rect = window_utils.get_client_rect_on_screen(info["hwnd"]) if info else None
    if not rect:
        return None, None
    return (x_abs - rect[0], y_abs - rect[1]), "relative"

def _capture_blocked_status():
    broadcast_status("⚠️ '창 안에서' 창이 최소화됐거나 찾을 수 없어 좌표를 캡처할 수 없습니다. "
                     "대상 프로그램을 화면에 열거나, 사이클 설정에서 ‘창 안에서’를 끄세요.")


# Global input callbacks run on the mouse/keyboard libraries' listener threads while capture
# start/stop requests run in FastAPI workers. Keep state changes and event commits in one order so
# an action can never appear after the API has already reported that capture ended.
_CAPTURE_EVENT_LOCK = threading.Lock()


def on_f8_capture(pos):
    with _CAPTURE_EVENT_LOCK:
        return _on_f8_capture_locked(pos)


def _on_f8_capture_locked(pos):
    """Called when F8 is pressed. pos is a pyautogui.Point(x, y).

    창 바인딩이 켜진 사이클이 선택돼 있으면 좌표를 창 기준(상대)으로 변환해 저장한다.
    화면 오버레이 마커와 상태 문구는 항상 원래 화면 좌표(x, y)를 쓴다 - 마커는 화면에
    그려지는 것이므로."""
    state = getattr(engine, 'state', 'IDLE')
    x, y = int(pos[0]), int(pos[1])

    if state == "WAITING_SINGLE":
        stored, space = _resolve_capture_coord_space(x, y)
        if stored is None:
            _capture_blocked_status()
            return
        save_snapshot()
        engine.add_action("single", [stored], coord_space=space)
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.add_marker(x, y, "좌클릭")
        broadcast_status(f"좌클릭 추가됨: ({x}, {y}){' [창 기준]' if space == 'relative' else ''} — F8로 계속 추가하거나 ESC로 완료")
        broadcast_state_update()
    elif state == "WAITING_RIGHT_CLICK":
        stored, space = _resolve_capture_coord_space(x, y)
        if stored is None:
            _capture_blocked_status()
            return
        save_snapshot()
        engine.add_action("right", [stored], coord_space=space)
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.add_marker(x, y, "우클릭")
        broadcast_status(f"우클릭 추가됨: ({x}, {y}){' [창 기준]' if space == 'relative' else ''} — F8로 계속 추가하거나 ESC로 완료")
        broadcast_state_update()
    elif state == "WAITING_MIDDLE_CLICK":
        # 🖱 휠 클릭(가운데 버튼). 엔진과 .ams(middle_click)에는 처음부터 있었는데 홈에 만들
        # 버튼이 없어서 스크립트로만 만들 수 있었다. 좌/우클릭과 같은 길을 탄다.
        stored, space = _resolve_capture_coord_space(x, y)
        if stored is None:
            _capture_blocked_status()
            return
        save_snapshot()
        engine.add_action("middle", [stored], coord_space=space)
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.add_marker(x, y, "휠 클릭")
        broadcast_status(f"휠 클릭 추가됨: ({x}, {y}){' [창 기준]' if space == 'relative' else ''} — F8로 계속 추가하거나 ESC로 완료")
        broadcast_state_update()
    elif state == "WAITING_MULTI":
        if not hasattr(engine, '_temp_multi_coords'):
            engine._temp_multi_coords = []
        # 한 다중 클릭 액션 안에 절대/상대 좌표가 섞이면 안 되므로, 좌표계는 첫 점을 찍는
        # 순간의 바인딩 상태로 고정한다 (캡처 도중 설정을 바꾸는 경우 대비).
        if not engine._temp_multi_coords:
            stored, space = _resolve_capture_coord_space(x, y)
            if stored is None:
                _capture_blocked_status()
                return
            engine._temp_capture_relative = (space == "relative")
        elif getattr(engine, "_temp_capture_relative", False):
            stored, space = _resolve_capture_coord_space(x, y)
            if stored is None or space != "relative":
                _capture_blocked_status()
                return
        else:
            stored = (x, y)
        engine._temp_multi_coords.append(stored)
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.add_marker(x, y, f"다중 클릭 {len(engine._temp_multi_coords)}")
        broadcast_status(f"다중 클릭 {len(engine._temp_multi_coords)}번째 좌표 등록: ({x}, {y}) — F8: 계속 추가 / ESC: 완료")
        broadcast_state_update()
    elif state == "WAITING_DRAG_START":
        stored, space = _resolve_capture_coord_space(x, y)
        if stored is None:
            _capture_blocked_status()
            return
        engine._temp_drag_start = stored
        engine._temp_drag_start_screen = (x, y)  # 오버레이 경로/상태 문구용 (화면 좌표)
        engine._temp_drag_relative = (space == "relative")
        engine.state = "WAITING_DRAG_END"
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.add_marker(x, y, "드래그 시작")
        broadcast_status(f"드래그 시작점: ({x}, {y}) — 드래그를 끝낼 위치로 마우스를 이동한 후 F8을 누르세요 (취소: ESC)")
    elif state == "WAITING_DRAG_END":
        drag_relative = getattr(engine, "_temp_drag_relative", False)
        if drag_relative:
            stored, space = _resolve_capture_coord_space(x, y)
            if stored is None or space != "relative":
                _capture_blocked_status()
                return
        else:
            stored = (x, y)
        save_snapshot()
        start = engine._temp_drag_start
        start_screen = getattr(engine, "_temp_drag_start_screen", start)
        engine.add_action("drag", [start, stored], coord_space="relative" if drag_relative else "absolute")
        engine.state = "WAITING_DRAG_START"
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.add_marker(x, y, "드래그 끝")
            engine._recording_overlay.draw_path([start_screen, (x, y)])
        broadcast_status(f"드래그 추가됨: ({start_screen[0]},{start_screen[1]}) → ({x},{y}){' [창 기준]' if drag_relative else ''} — 새 시작점을 F8로 잡거나 ESC로 완료")
        broadcast_state_update()

def on_esc_pressed():
    with _CAPTURE_EVENT_LOCK:
        return _on_esc_pressed_locked()


def _on_esc_pressed_locked():
    """Called when ESC is pressed during multi-click mode to finish."""
    global webview_window
    if webview_window is None:
        webview_window = getattr(sys.modules.get('backend.server'), 'webview_window', None)
        
    # 녹화 편집기의 "실제 화면에서 확인" 중이면 ESC는 "편집 창으로 돌아가기"다(화면 위 안내문이
    # 그렇게 말한다). 캡처 대기와 동시에 켜질 수 없으므로(편집기가 열려 있으면 캡처를 못 시작한다)
    # 먼저 보고 끝낸다.
    if editor_screen_check:
        _end_editor_screen_check(restore=True)
        return
    state = getattr(engine, 'state', 'IDLE')
    if state == "WAITING_MULTI":
        coords = getattr(engine, '_temp_multi_coords', [])
        if coords:
            save_snapshot()
            was_relative = getattr(engine, "_temp_capture_relative", False)
            engine.add_action("multi", coords, coord_space="relative" if was_relative else "absolute")
            broadcast_status(f"다중 클릭 추가됨: {len(coords)}개 좌표" + (" [창 기준]" if was_relative else ""))
        else:
            broadcast_status("좌표 없이 취소됨")
        engine._temp_multi_coords = []
        engine._temp_capture_relative = False
        engine.state = "IDLE"
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.close()
            engine._recording_overlay = None
        broadcast_state_update()
        _restore_user_window()
    elif state in ("WAITING_SINGLE", "WAITING_RIGHT_CLICK", "WAITING_MIDDLE_CLICK", "WAITING_DRAG_START", "WAITING_DRAG_END", "WAITING_SCROLL", "WAITING_KEY"):
        engine.state = "IDLE"
        _sync_capture_hooks("IDLE")
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.close()
            engine._recording_overlay = None
        broadcast_status("입력 완료됨 (ESC)")
        broadcast_state_update()
        _restore_user_window()

# --- WAITING_SCROLL / WAITING_KEY capture hooks ---
# These used to be installed once in startup_event() and left running for the whole process
# lifetime (each internally gated by an `if engine.state == "WAITING_..."` check) - meaning every
# real mouse-wheel and key event system-wide was routed through Python for the entire session,
# even outside these two specific capture states. Under GIL contention from a running macro's
# execution/polling threads, that constant low-level hook delivery is what caused real mouse
# movement to visibly stutter while a macro was executing. Now hooked/unhooked reactively by
# _sync_capture_hooks, called from every place engine.state changes into or out of these two
# states (set_engine_state, and on_esc_pressed's WAITING_*-cancel branch).
_capture_mouse_hook = None
_capture_keyboard_hook = None

def _on_mouse_scroll_capture(event):
    with _CAPTURE_EVENT_LOCK:
        return _on_mouse_scroll_capture_locked(event)


def _on_mouse_scroll_capture_locked(event):
    import mouse
    if getattr(engine, "state", "IDLE") == "WAITING_SCROLL":
        if isinstance(event, mouse.WheelEvent):
            x, y = mouse.get_position()
            stored, space = _resolve_capture_coord_space(x, y)
            if stored is None:
                _capture_blocked_status()
                return
            save_snapshot()
            lbl = "스크롤 위로" if event.delta > 0 else "스크롤 아래로"
            engine.add_action("scroll_up" if event.delta > 0 else "scroll_down", [stored], coord_space=space)
            if getattr(engine, "_recording_overlay", None):
                engine._recording_overlay.add_marker(x, y, lbl)
            broadcast_status(f"스크롤 추가됨: ({x}, {y}){' [창 기준]' if space == 'relative' else ''} — 계속 스크롤하거나, 완료했으면 ESC를 누르세요")
            broadcast_state_update()

def _on_key_press_capture(event):
    with _CAPTURE_EVENT_LOCK:
        return _on_key_press_capture_locked(event)


# ⌨ 키보드 잡기의 조합키(2026-11-07 실제 화면). 예전엔 키가 내려갈 때마다 따로 넣어, Ctrl+C를 누르면 'ctrl'과 'c'
# 두 액션이 생겼다 - 돌리면 Ctrl을 눌렀다 뗀 뒤 C를 쳐서 복사가 안 됐다(홈 화면은 'Ctrl+C 같은 키는 키보드'라고 안내한다).
# 꾹 누르면 자동 반복으로 액션이 수십 개 생기기도 했다.
_KEY_CAPTURE_MODIFIERS = {
    "ctrl": "ctrl", "left ctrl": "ctrl", "right ctrl": "ctrl",
    "shift": "shift", "left shift": "shift", "right shift": "shift",
    "alt": "alt", "left alt": "alt", "right alt": "alt", "alt gr": "alt",
    "windows": "windows", "left windows": "windows", "right windows": "windows",
}
_KEY_CAPTURE_HELD = {"mods": [], "used": False, "down": set()}


def _reset_key_capture_held():
    _KEY_CAPTURE_HELD.update(mods=[], used=False, down=set())


def _key_capture_step(event):
    """이 키 신호로 액션을 하나 넣을지 → (키, 조합키 목록) 또는 None.
    조합키가 눌린 채 다른 키가 내려가면 그 키에 조합키를 붙여 하나로, 조합키만 눌렀다 떼면 그 조합키 하나로.
    꾹 눌러 반복해서 오는 내려감은 한 번만."""
    name = str(event.name or "").lower()
    mod = _KEY_CAPTURE_MODIFIERS.get(name)
    if mod and window_utils.is_hangul_toggle_key(name):
        mod = None                       # 한국어 자판의 오른쪽 Alt는 한/영 키다 - Alt 조합키로 잡지 않는다
    held = _KEY_CAPTURE_HELD
    if event.event_type == "down":
        if mod:
            if mod not in held["mods"]:
                if not held["mods"]:
                    held["used"] = False
                held["mods"].append(mod)
            return None
        if name in held["down"]:
            return None                                  # 꾹 누르고 있어 반복해서 오는 것
        held["down"].add(name)
        held["used"] = True                              # 다른 키와 함께 눌린 조합키는 '혼자 누름'이 아니다
        if name in KEY_CAPTURE_RESERVED_KEYS:
            return None
        return event.name, list(held["mods"])
    # 뗌
    if mod:
        if mod in held["mods"]:
            held["mods"].remove(mod)
            if not held["mods"] and not held["used"]:
                return mod, []                            # 조합키만 눌렀다 뗐다 - 그 키 하나(예: Win으로 시작 메뉴)
        return None
    held["down"].discard(name)
    return None


def _on_key_press_capture_locked(event):
    import mouse
    if getattr(engine, "state", "IDLE") == "WAITING_KEY":
        # 앱 단축키와 ESC(캡처 끝내기)는 액션으로 넣지 않는다 - macro_core.KEY_CAPTURE_RESERVED_KEYS 설명 참고.
        step = _key_capture_step(event)
        if step is not None:
            key_name, modifiers = step
            label = "+".join(modifiers + [key_name])
            save_snapshot()
            x, y = mouse.get_position()
            import uuid
            aid = str(uuid.uuid4())
            action = {
                "id": aid,
                "type": "key_down",
                "key": key_name,
                **({"modifiers": modifiers} if modifiers else {}),
                "coords": [(x, y)],
                "interval": 1.0,
                "interval_unit": "초",
                "loop_mode": "once",
                "loop_count": 1,
                "loop_duration": 1.0,
                "loop_duration_unit": "초",
                "durations": [0.0],
                "paths": [None]
            }
            engine.actions[aid] = action
            engine.action_order.append(aid)
            if not engine.should_place_new_action():
                # '새 액션을 사이클에 넣기'를 끈 동안 - 액션 탭에만 만든다.
                broadcast_status(f"키보드 액션을 만들었습니다(사이클에 추가하지 않음): {label} — 계속 누르거나 완료시 ESC")
                broadcast_state_update()
                return
            # **붙이지 못했으면 붙였다고 말하지 않는다.** 이 함수만 결과를 안 보고 있었다
            # (add_action과 녹화 커밋은 먼저 번호가 맞는지 확인하고 부른다). 못 붙이면
            # 액션은 풀에만 남아 어느 사이클에도 안 들어가는데, 화면에는 "키보드 추가됨"이
            # 떠서 사용자는 넣은 줄 알고 계속 누른다.
            붙었나 = engine._append_action_to_current_cycle(aid)
            if not 붙었나:
                engine.actions.pop(aid, None)
                if aid in engine.action_order:
                    engine.action_order.remove(aid)
                broadcast_status(
                    "⚠️ 지금 선택된 사이클이 없어 키보드 액션을 추가하지 못했습니다. "
                    "왼쪽 '세부 편집'의 사이클 관리 탭에서 사이클을 하나 선택한 뒤 다시 지정해 주세요.")
                return

            if getattr(engine, "_recording_overlay", None):
                engine._recording_overlay.add_marker(x, y, f"키보드 ({label})")
            broadcast_status(f"키보드 추가됨: {label} — 계속 누르거나 완료시 ESC")
            broadcast_state_update()

def _sync_capture_hooks(new_state):
    """Installs the scroll/key hook only while new_state is the matching WAITING_* state, and
    removes it otherwise.

    Install the next state's hook before removing the previous one. If installation fails, the
    caller can leave engine.state unchanged and the old capture session still works. Removal
    failures are logged but do not trap the UI in a hidden capture state: callbacks are gated by
    engine.state, and the retained handle lets a later transition retry the unhook."""
    global _capture_mouse_hook, _capture_keyboard_hook
    import mouse, keyboard

    if new_state == "WAITING_SCROLL":
        if _capture_mouse_hook is None:
            try:
                handler = mouse.hook(_on_mouse_scroll_capture)
                if handler is None:
                    raise RuntimeError("mouse hook returned no handler")
                _capture_mouse_hook = handler
            except Exception as e:
                raise RuntimeError("스크롤 입력 훅을 연결하지 못했습니다.") from e

    if new_state == "WAITING_KEY":
        if _capture_keyboard_hook is None:
            _reset_key_capture_held()            # 지난 잡기에서 눌린 채 끝난 조합키를 끌고 오지 않는다
            try:
                handler = keyboard.hook(_on_key_press_capture)
                if handler is None:
                    raise RuntimeError("keyboard hook returned no handler")
                _capture_keyboard_hook = handler
            except Exception as e:
                raise RuntimeError("키보드 입력 훅을 연결하지 못했습니다.") from e

    if new_state != "WAITING_SCROLL" and _capture_mouse_hook is not None:
        handler = _capture_mouse_hook
        try:
            mouse.unhook(handler)
        except Exception as e:
            engine._log_and_notify("스크롤 캡처 훅 해제 실패", e)
        else:
            _capture_mouse_hook = None

    if new_state != "WAITING_KEY" and _capture_keyboard_hook is not None:
        handler = _capture_keyboard_hook
        try:
            keyboard.unhook(handler)
        except Exception as e:
            engine._log_and_notify("키보드 캡처 훅 해제 실패", e)
        else:
            _capture_keyboard_hook = None

_HOTKEY_HANDLERS = {}
# ⌨ 기본 키(F10·F9·Pause) 말고 하나 더 쓸 키(2026-12-05, 출시_전_할일 1-4). 노트북은 F키가 음량·밝기 키라 Fn이 있어야 하고
# Pause 키가 아예 없는 것이 많다 - 그래서 정지뿐 아니라 시작·일시정지도 바로 누를 수 있는 조합을 하나씩 더 정한다.
EXTRA_HOTKEY_LABELS = {"stop": "정지 키 하나 더", "start": "시작 키 하나 더", "pause": "일시정지 키 하나 더"}
_EXTRA_HOTKEYS = {kind: {"combo": None, "handle": None, "wrapped": None} for kind in EXTRA_HOTKEY_LABELS}
_EXTRA_STOP_HOTKEY = _EXTRA_HOTKEYS["stop"]


def _unless_injected(combo, handler):
    """매크로(엔진)가 방금 보낸 키로 눌린 단축키는 무시한다 - 사람이 누른 것만 받는다."""
    def run():
        from macro_core import hotkey_injected_recently
        if hotkey_injected_recently(combo):
            return
        handler()
    return run


def _forget_recorded_combo(combo, handler):
    """녹화 중에 '키 하나 더'를 누르면 그 조합의 키(ctrl·alt·글자)가 녹화에 남지 않게 먼저 걷어낸 뒤 부른다."""
    def run():
        try:
            if engine is not None and getattr(engine, "is_recording", False):
                engine.drop_recorded_hotkey(combo)
            if agent_authoring is not None:
                agent_authoring.drop_recorded_hotkey(combo)
        except Exception as exc:
            print(f"[Ornel] 녹화에서 단축키 '{combo}'를 걷어내지 못했습니다: {exc}")
        handler()
    return run


def _register_extra_hotkey(kind, combo):
    """설정의 '정지/시작/일시정지 키 하나 더'를 건다(바뀌면 예전 것을 떼고 새로). 실패해도 F10·F9·Pause는 그대로다.
    정지 키는 원시 입력(RawStopKeys)도 듣는다 - 훅이 떼여도 멈춘다. 시작·일시정지 키는 쉬는 중엔 원시 입력의 쉬는 중 단축키로 받는다."""
    slot = _EXTRA_HOTKEYS[kind]
    combo = combo or None
    if combo == slot["combo"]:
        return
    try:
        import keyboard
        if slot["handle"] is not None:
            try:
                keyboard.remove_hotkey(slot["handle"])
            except (KeyError, ValueError):
                pass
        slot.update(combo=None, handle=None, wrapped=None)
        handler = _HOTKEY_HANDLERS.get(kind)
        if combo and handler is not None:
            wrapped = _unless_injected(combo, _forget_recorded_combo(combo, handler))
            slot.update(combo=combo, handle=keyboard.add_hotkey(combo, wrapped), wrapped=wrapped)
    except Exception as exc:
        print(f"[Ornel] {EXTRA_HOTKEY_LABELS[kind]} '{combo}'를 등록하지 못했습니다: {exc}")
    if kind == "stop":
        if _INPUT_WATCH["raw"] is not None:
            _INPUT_WATCH["raw"].set_keys(["f10"] + ([combo] if combo else []))
        return
    _IDLE_HOTKEYS["extra"] = {s["combo"]: s["wrapped"] for k, s in _EXTRA_HOTKEYS.items()
                              if k != "stop" and s["combo"] and s["wrapped"]}
    _sync_idle_hotkeys()


def _register_extra_stop_hotkey(combo):
    _register_extra_hotkey("stop", combo)


# ⌨ 쉬는 중 원시 입력이 받을 단축키(4차 점검 B4) - 조합 -> 부를 함수(_unless_injected로 감싼 것).
_IDLE_HOTKEYS = {"app": {}, "macro": {}, "extra": {}}


def _sync_idle_hotkeys():
    raw = _INPUT_WATCH.get("raw")
    if raw is not None:
        raw.set_idle_handlers({**_IDLE_HOTKEYS["app"], **_IDLE_HOTKEYS["extra"], **_IDLE_HOTKEYS["macro"]})


def _add_app_hotkey(combo, handler):
    """앱 단축키를 훅에 걸고, 쉬는 중엔 원시 입력이 받도록 같은 함수를 적어 둔다."""
    import keyboard
    wrapped = _unless_injected(combo, handler)
    keyboard.add_hotkey(combo, wrapped)
    _IDLE_HOTKEYS["app"][combo] = wrapped
    return wrapped


# ⌨ 매크로 단축키(4차 점검 D4) - 등록한 조합 -> keyboard 핸들.
_MACRO_HOTKEYS = {"handles": {}, "mapping": {}}
MACRO_HOTKEYS_MAX = 20


def _register_macro_hotkeys(mapping):
    """설정의 매크로 단축키를 건다(바뀌면 예전 것을 떼고 새로). 하나가 실패해도 나머지와 F10은 그대로다."""
    mapping = {str(k): str(v) for k, v in (mapping or {}).items() if k and v}
    if mapping == _MACRO_HOTKEYS["mapping"]:
        return
    try:
        import keyboard
    except Exception:
        return
    for handle in list(_MACRO_HOTKEYS["handles"].values()):
        try:
            keyboard.remove_hotkey(handle)
        except (KeyError, ValueError):
            pass
    _MACRO_HOTKEYS["handles"] = {}
    _IDLE_HOTKEYS["macro"] = {}
    for combo, macro in mapping.items():
        def fire(_macro=macro, _combo=combo):
            # 단축키 처리 스레드는 짧게 - 시작은 다른 스레드에서(B4의 F10 지연과 같은 까닭).
            threading.Thread(target=_start_hotkey_macro, args=(_macro, _combo), daemon=True).start()
        try:
            wrapped = _unless_injected(combo, fire)
            _MACRO_HOTKEYS["handles"][combo] = keyboard.add_hotkey(combo, wrapped)
            _IDLE_HOTKEYS["macro"][combo] = wrapped
        except Exception as exc:
            print(f"[Ornel] 매크로 단축키 '{combo}'를 등록하지 못했습니다: {exc}")
    _MACRO_HOTKEYS["mapping"] = mapping
    _sync_idle_hotkeys()


def _start_hotkey_macro(macro, combo=""):
    """⌨ 단축키로 저장된 매크로를 사본 엔진으로 바로 돌린다. 다른 실행이 돌면 작게 알리고 시작하지 않는다.
    사람이 앱에서 정해 두고 직접 누른 것이라 AI·명령줄의 실행 허락은 묻지 않는다."""
    if window_hidden_from_user:
        return              # AI가 켠 숨은 Ornel - 사용자가 연 적 없는 앱이 단축키로 매크로를 돌리지 않는다
    label = f"⌨ {combo} → '{macro}'"
    with _RUN_START_LOCK:
        conflict = None
        if (getattr(engine, "is_running", False) and not getattr(engine, "yield_to_others", False)) \
                or _ACTION_TEST_ACTIVE.is_set():
            conflict = "다른 매크로가 실행 중"     # 비켜 주는 감시면 start_run이 일시정지시킨다(D1)
        elif agent_runtime is not None and agent_runtime.has_active_run():
            conflict = "AI·단축키 실행이 이미 진행 중"
        elif _recording_active_or_starting():
            conflict = "녹화 중"
        elif hybrid_sessions is not None and hybrid_sessions.has_active_session():
            conflict = "AI 브라우저 작업 중"
        elif _coordinate_capture_active():
            conflict = "좌표 캡처 중"
        elif _auxiliary_input_conflict():
            # 좌표 편집기·화면 영역 선택·로그인 Edge 창·AI 이어가기 보내기(라운드 9). ▶·AI는 이미 보던 것을
            # 단축키만 안 봐서, 편집기를 연 채 단축키를 누르면 매크로가 편집기 위를 눌렀다.
            conflict = _auxiliary_input_conflict()[1].rstrip(".")
            broadcast_status(f"{label}: 시작하지 않았습니다 - {conflict}.")
            return
        elif _ai_changes_unseen(macro):
            conflict = "AI가 변경한 뒤 아직 확인하지 않은 매크로(앱에서 열어 ▶로 한 번 확인하세요)"
        if conflict:
            broadcast_status(f"{label}: {conflict}이라 시작하지 않았습니다.")
            return
        try:
            _agent_runtime_or_error().start_run(macro, engine, initiator="hotkey")
        except AgentRuntimeError as exc:
            broadcast_status(f"{label}: 시작하지 못했습니다 - {exc.message}")
            return
        except Exception as exc:
            broadcast_status(f"{label}: 시작하지 못했습니다 - {exc}")
            return
    broadcast_status(f"{label} 시작")


# ⏰ 로그인 뒤 예약 다시 켜기(2026-11-22, 처음 쓰는 사람 시험 11차 뒤 사용자 요청). 재부팅되면 ▶로 켜 둔 예약이 꺼진 채
# 남았다. 사람이 없을 때 매크로가 스스로 시작하는 유일한 길이라 안전 장치를 겹겹이 둔다:
#   1. 사람이 앱 창에서 매크로 하나를 골라 켠다(/api/settings/schedule-resume, 앱 창 전용 - AI·명령줄은 못 켠다).
#      일반 설정 요청·백업 복원으로는 켜지지 않는다(_DESKTOP_ONLY_APP_SETTINGS, data_backup.DESKTOP_ONLY_DEFAULTS).
#   2. Windows가 켠 때(로그인·업데이트 뒤)만. 사람이 연 Ornel·AI가 켠 숨은 Ornel·🛟 안전 모드에서는 하지 않는다.
#   3. 저장된 파일이 '맨 앞에서 매일(요일) 시각까지 기다리기 + 전체 반복 무한' 모양일 때만 - 켜자마자 무엇을 누르지 않는다.
#      켠 때 이미 지난 오늘 회차는 늦게 잡지 않는다(엔진 _time_catch_up: 그 시각 전부터 지켜본 실행만).
#   4. AI가 바꾼 뒤 사람이 확인하지 않은 매크로는 켜지 않는다(단축키와 같다).
#   5. 바로 켜지 않고 SCHEDULE_RESUME_DELAY_SECONDS 동안 PC 화면 알림·상태줄·앱 안내로 알리고 [이번엔 켜지 않기]를 받는다.
#   6. 켤 때 다른 실행·녹화·캡처·편집기가 있으면 켜지 않는다. 켠 실행은 단축키처럼 사본 엔진 - F10으로 멈추고 실행 일지에 남는다.
#   못 켰으면 까닭을 상태줄과 PC 화면 알림으로 남긴다(말없이 안 켜지 않는다).
SCHEDULE_RESUME_DELAY_SECONDS = 60
_SCHEDULE_RESUME = {"macro": None, "at": None, "cancel": threading.Event()}
_SCHEDULE_RESUME_REASONS = ("startup", "after-update")


def _schedule_resume_shape_problem(data):
    """저절로 켜도 되는 모양인가 - 맨 앞이 매일(요일) 시각까지 **기다리기**이고 전체 반복이 무한. 아니면 까닭."""
    if not isinstance(data, dict):
        return "매크로를 읽지 못했습니다"
    seq = data.get("global_sequence") or []
    slot = _quick_schedule_slot(seq, data.get("conditions") or [])
    if slot is None or seq[slot].get("check_once"):
        return "맨 앞이 '지정한 시각까지 대기'가 아닙니다(⏰ 예약 실행으로 맞춘 매크로만 다시 켭니다)"
    if data.get("global_loop_mode") != "infinite":
        return "전체 반복이 '중지할 때까지'가 아닙니다"
    return None


def _schedule_resume_problem(macro):
    """이 매크로를 지금 저절로 다시 켜면 안 되는 까닭(없으면 None). 알리기 전과 켜기 직전에 두 번 본다."""
    if not macro or os.path.basename(macro) != macro or not macro.lower().endswith((".json", ".ams")):
        return "저장된 매크로 파일 이름이 아닙니다"
    if not os.path.isfile(os.path.join(SAVES_DIR, macro)):
        return "그 파일이 저장 폴더에 없습니다"
    if _ai_changes_unseen(macro):
        return "AI가 변경한 뒤 아직 사용자가 확인하지 않았습니다(앱에서 열어 ▶로 한 번 확인하세요)"
    if agent_runtime is None:
        return "RUNNIVE가 아직 준비되지 않았습니다"
    try:
        data = agent_runtime.describe_run_target(macro, engine).get("data")
    except AgentRuntimeError as exc:
        return f"매크로를 읽지 못했습니다 - {exc.message}"
    except Exception as exc:
        return f"매크로를 읽지 못했습니다 - {exc}"
    return _schedule_resume_shape_problem(data)


def _schedule_resume_failed(macro, why, *, preview=False):
    if preview:
        broadcast_ui_command("scene_schedule_blocked")
    name = os.path.splitext(macro or "")[0] or "예약"
    broadcast_status(f"⏰ '{name}' 예약을 다시 켜지 않았습니다 - {why}. 열어서 ▶ 매크로 시작으로 켜 두세요.")
    _show_desktop_notification("RUNNIVE ⏰ 예약을 다시 켜지 않았습니다", f"'{name}': {why}")


def _start_schedule_resume(macro):
    """기다림이 끝난 뒤 실제로 켠다 - 단축키와 같은 사본 엔진 실행. 켰으면 True."""
    if window_hidden_from_user:
        return False        # AI가 켠 숨은 Ornel - 사용자가 연 적 없는 앱이 매크로를 돌리지 않는다
    with _RUN_START_LOCK:
        conflict = None
        if getattr(engine, "is_running", False) or _ACTION_TEST_ACTIVE.is_set():
            conflict = "다른 매크로가 실행 중입니다"
        elif agent_runtime is not None and agent_runtime.has_active_run():
            conflict = "AI·단축키 실행이 이미 진행 중입니다"
        elif _recording_active_or_starting():
            conflict = "녹화 중입니다"
        elif hybrid_sessions is not None and hybrid_sessions.has_active_session():
            conflict = "AI 브라우저 작업 중입니다"
        elif _coordinate_capture_active():
            conflict = "좌표 캡처 중입니다"
        elif _auxiliary_input_conflict():
            conflict = _auxiliary_input_conflict()[1].rstrip(".")
        else:
            conflict = _schedule_resume_problem(macro)
        if conflict:
            _schedule_resume_failed(macro, conflict)
            return False
        try:
            _agent_runtime_or_error().start_run(macro, engine, initiator="schedule_resume")
        except AgentRuntimeError as exc:
            _schedule_resume_failed(macro, f"시작하지 못했습니다 - {exc.message}",
                                    preview=getattr(exc, "preview_blocked", False))
            return False
        except Exception as exc:
            _schedule_resume_failed(macro, f"시작하지 못했습니다 - {exc}")
            return False
    return True


def _schedule_resume_worker(macro, delay):
    cancel = _SCHEDULE_RESUME["cancel"]
    problem = _schedule_resume_problem(macro)
    if problem:
        _schedule_resume_failed(macro, problem)
        return
    name = os.path.splitext(macro)[0]
    _SCHEDULE_RESUME.update(macro=macro, at=time.time() + delay)
    broadcast_state_update()
    broadcast_status(f"⏰ 로그인할 때 RUNNIVE가 켜졌습니다 — {delay:g}초 뒤 '{name}' 예약을 다시 켜 둡니다(지정한 시각까지 대기하기만 "
                     "합니다). 이번엔 켜지 않으려면 RUNNIVE 창의 [이번엔 켜지 않기]를 누르세요.")
    _show_desktop_notification("RUNNIVE ⏰ 예약을 다시 켜 둡니다",
                               f"{delay:g}초 뒤 '{name}' 예약을 다시 켜 둡니다. 취소하려면 RUNNIVE 창에서 [이번엔 켜지 않기].")
    cancelled = cancel.wait(delay)
    _SCHEDULE_RESUME.update(macro=None, at=None)
    broadcast_state_update()
    if cancelled:
        broadcast_status(f"⏰ '{name}' 예약을 이번엔 다시 켜지 않았습니다. 켜려면 열어서 ▶ 매크로 시작.")
        return
    if _SESSION_ENDING.is_set():
        return
    if str(_load_app_settings().get("schedule_resume") or "") != macro:
        broadcast_status(f"⏰ 대기하는 사이 '{name}' 다시 켜기를 껐습니다 - 켜지 않습니다.")
        return
    _start_schedule_resume(macro)


def _schedule_resume_after_launch():
    """켤 때 한 번. Windows가 켠 때(로그인·업데이트 뒤)만 - 부르는 쪽이 🛟 안전 모드가 아닐 때만 부른다."""
    if os.environ.get("ORNEL_LAUNCH_REASON") not in _SCHEDULE_RESUME_REASONS:
        return
    if os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1" or window_hidden_from_user:
        return
    macro = str(_load_app_settings().get("schedule_resume") or "")
    if macro:
        threading.Thread(target=_schedule_resume_worker, args=(macro, SCHEDULE_RESUME_DELAY_SECONDS),
                         daemon=True, name="ornel-schedule-resume").start()


# ⌨️ 예비 정지 키(원시 입력)·떼인 키보드 훅 다시 걸기·안 쓰는 마우스 훅 떼기(4차 점검 B4, backend/input_watch.py).
_INPUT_WATCH = {"raw": None, "watchdog": None, "janitor": None, "switch": None}


def _keyboard_hook_needed():
    """키보드 훅이 있어야 하는 때 - 실행·녹화·좌표/키 캡처·액션 시험·AI 실행·AI 브라우저 작업·녹화 편집기 실제 화면 확인."""
    if engine is None:
        return True
    if getattr(engine, "is_running", False) or getattr(engine, "is_recording", False) \
            or getattr(engine, "_record_starting", False) or _ACTION_TEST_ACTIVE.is_set():
        return True
    if str(getattr(engine, "state", "IDLE") or "IDLE") != "IDLE":
        return True
    if agent_runtime is not None and agent_runtime.has_active_run():
        return True
    if hybrid_sessions is not None and hybrid_sessions.has_active_session():
        return True
    # 녹화 편집기의 '실제 화면에서 확인' - 화면 위 안내문이 'ESC: 편집 창으로 돌아가기'라고 약속하는데, ESC는 키보드 훅으로만
    # 듣는다(원시 입력의 쉬는 중 단축키에 없다). 예전엔 여기 없어서 확인을 켜고 1초 뒤 훅이 떼여 ESC가 먹지 않았다(r19).
    if globals().get("editor_screen_check"):
        return True
    return bool(_coordinate_capture_active() or _recording_active_or_starting())


def _start_input_watch():
    """훅이 Windows에 떼여도 F10이 먹게 한다. 하나라도 못 켜면 그것만 빠진다 - 기존 단축키 감시는 그대로다."""
    try:
        import keyboard
        from macro_core import hotkey_injected_recently
        # 알림은 실행 로그에만 - 관리자 창 때문일 수도 있어 상태줄에 경고로 띄울 일은 아니다.
        watchdog = input_watch.HookWatchdog(input_watch.rearm_keyboard_hook, report=_append_execution_log)
        keyboard.hook(watchdog.hook_saw_key)
        raw = input_watch.RawStopKeys(
            # 이 귀가 훅보다 먼저 녹화를 끝낼 수도 있다 - 여기서도 조합키를 걷어낸 뒤 끝낸다.
            lambda: _forget_recorded_combo(_EXTRA_STOP_HOTKEY["combo"], _HOTKEY_HANDLERS["stop"])(),
            keys=["f10"] + ([_EXTRA_STOP_HOTKEY["combo"]] if _EXTRA_STOP_HOTKEY["combo"] else []),
            is_injected=hotkey_injected_recently, on_physical_key=watchdog.physical_key)
        _INPUT_WATCH.update(raw=raw, watchdog=watchdog)
        if not raw.start():
            print("[Ornel] 예비 정지 키를 켜지 못했습니다(F10은 단축키 감시로 그대로 듣습니다).")
        else:
            _sync_idle_hotkeys()
            # 쉬는 중엔 키보드 훅을 떼고 원시 입력이 단축키를 받는다(4차 점검 B4). ORNEL_KEEP_KEYBOARD_HOOK=1이면 예전처럼.
            if os.environ.get("ORNEL_KEEP_KEYBOARD_HOOK") != "1":
                switch = input_watch.KeyboardHookSwitch(raw, watchdog, _keyboard_hook_needed)
                if switch.install():
                    _INPUT_WATCH["switch"] = switch
                    switch.start()
    except Exception as exc:
        print(f"[Ornel] 예비 정지 키 준비 실패: {exc}")
    try:
        if input_watch.guard_mouse_listener():
            janitor = input_watch.MouseHookJanitor()
            janitor.start()
            _INPUT_WATCH["janitor"] = janitor
    except Exception as exc:
        print(f"[Ornel] 마우스 훅 정리 준비 실패: {exc}")


# 🆕 '실행 중 동작'(설정 › 실행)의 모든 매크로 기본값(학교 규칙). 매크로마다 다르게 한 칸은 파일의 run_overrides.
RUN_BEHAVIOR_KEYS = _macro_core.RUN_BEHAVIOR_KEYS


def _saved_macro_run_defaults(cfg=None):
    """앱 설정에 저장한 기본값 중 알아듣는 칸(참·거짓)만. 파일이 망가졌거나 비었으면 빈 사전(= 처음 값)."""
    raw = (cfg if cfg is not None else _load_app_settings()).get("macro_run_defaults")
    if not isinstance(raw, dict):
        return {}
    return {key: raw[key] for key in RUN_BEHAVIOR_KEYS if isinstance(raw.get(key), bool)}


def _install_macro_run_defaults(cfg=None):
    """저장한 기본값을 엔진 쪽에 꽂는다 - 어느 엔진(AI 실행·예약·시험 포함)이 여는 매크로든 따른다."""
    try:
        return _macro_core.set_run_defaults(_saved_macro_run_defaults(cfg))
    except Exception as exc:                         # 설정 파일을 못 읽으면 처음 값으로 돈다
        print(f"[Ornel] 실행 중 동작 기본값을 읽지 못했습니다: {exc}")
        return _macro_core.set_run_defaults({})


def _apply_new_macro_defaults(target):
    """앱을 켜서 **새로 만드는** 매크로는 한 번만 돈다. 엔진 기본값(무한 반복)은 옛 파일 읽기와 시험이 기대는 값이라
    그대로 두고, 사람이 처음 보는 빈 매크로에만 건다 - 처음 만든 매크로가 멈추는 법을 모르는 사람 앞에서 끝없이
    돌면, 마우스를 빼앗긴 채 F10을 찾아야 한다. 불러온 파일은 저장된 반복 설정을 그대로 쓴다.
    실행 중 동작은 모두 '모든 매크로 기본값'을 따르게 둔다(불러온 파일은 run_overrides의 칸만 다르다)."""
    target.global_loop_mode = "count"
    target.global_loop_count = 1
    target.apply_run_behavior({})                    # 실행 중 동작은 모두 모든 매크로 기본값을 따른다
    # 빈 새 매크로는 '사이클 1'이 실행 순서에 한 번 들어 있다(간단 모드가 스스로 채우는 것과 같은 항목). 예전엔 비어 있어,
    # 홈에서 액션을 넣고 ▶·단계별 실행을 누르면 '실행할 사이클이 없습니다'가 떴다 - 처음 쓰는 사람이 실제로 막혔다
    # (2026-11-08 실제 화면·사용자 실측). 사이클을 더 만들면 전체 실행 관리에서 순서를 정한다.
    if not target.global_sequence and not getattr(target, "global_cycles", None) and len(target.cycles) == 1:
        target.global_sequence = [{
            "type": "cycle", "cycle_index": 0,
            "interval_mode": "fixed", "interval": 0.0, "interval_unit": "s",
            "loop_mode": "once", "loop_count": 1, "loop_duration": 60.0,
        }]


@app.on_event("startup")
async def startup_event():
    global engine, agent_runtime, workflow_store, agent_authoring, hybrid_sessions, judgment_desk, cu_library, _loop
    global remote_answerer
    _assert_edit_locked_paths_exist()
    _loop = asyncio.get_running_loop()
    outbound_log.configure(os.path.join(LOGS_DIR, "outbound_log.jsonl"))   # 📤 밖으로 보낸 기록(4차 점검 A7)
    # 🔁 로그인하면 켜기가 지워진 옛 폴더를 가리키면 지금 경로로. 응답 없는 드라이브를 기다리느라 시작이 늦지 않게 따로 돈다.
    threading.Thread(target=startup_launch.fix_missing_target, args=(_APP_ROOT,), daemon=True).start()
    _install_macro_run_defaults()   # 엔진보다 먼저 - 빈 매크로·자동 저장 되살리기가 기본값을 따른다
    engine = MacroEngine(update_status_callback=broadcast_status)
    engine._human_review = True
    if os.path.isdir(os.path.join(DATA_DIR, "recording_video")):
        try:
            _scenes.ensure(DATA_DIR)
        except Exception:
            _scenes.failed = True
    # 🛒 업데이트 확인(4차 점검 A8). 안전 모드에선 업데이트를 받지 않는다(문제가 난 판을 고치러 켠 것이다).
    global STORE_UPDATER
    if not SAFE_MODE:
        STORE_UPDATER = store_updates.StoreUpdater(is_idle=_store_update_idle, log=broadcast_status)
    threading.Thread(target=_store_watch_loop, name="ornel-store-watch", daemon=True).start()
    _start_saves_watch()     # 🗂 AI·탐색기 등 화면 밖에서 저장해도 '최근 작업' 목록이 따라온다
    _announce_quiet_launch()
    _apply_new_macro_defaults(engine)
    # 켤 때의 빈 매크로에는 저장할 것이 없다(📄 새 매크로와 같게). 예전엔 켜자마자 X를 눌러도 '저장하지 않은 변경사항이
    # 있습니다'를 물었고, 자동 저장본도 남아 다음에 켤 때 빈 매크로를 복구할지 물었다(2026-11-07 실제 화면).
    engine.mark_saved()
    # 앱이 꺼져도 남는 멈춘 자리(4차 점검 A4) - 지난번 실행이 끝나지 못했으면 일지에 남기고 알린다.
    engine.resume_point_path = os.path.join(DATA_DIR, "resume_point.json")
    _recover_interrupted_run(engine)
    engine.on_stop_callback = on_engine_stopped
    engine.dry_run_event_callback = broadcast_dry_run_event
    engine.execution_status_callback = broadcast_execution_status
    engine.failure_callback = broadcast_execution_failure
    engine.secret_resolver = credentials.resolve
    engine.overlay_show_callback = execution_overlay_window.show_overlay
    engine.overlay_hide_callback = execution_overlay_window.hide_overlay
    engine.own_window_cover_callback = _own_main_window_at       # 누를 자리를 본 창이 가리면 멈춘다(테스터 점검 C1)
    engine.overlay_avoid_callback = execution_overlay_window.avoid_point   # 누를 자리의 상태 바를 비킨다(4차 점검 A6)
    engine.step_highlight_callback = _show_step_highlight
    engine.step_hide_highlight_callback = _hide_step_highlight
    engine.notify_alert_callback = _send_notify_alert
    engine.notify_config_callback = _load_notify_config
    engine.desktop_notify_callback = _show_desktop_notification
    engine.state = "IDLE"
    engine._temp_multi_coords = []
    engine._temp_drag_start = None
    # AI 판단은 실행을 누가 시작했든 단계에 적힌 판단 실행기에게 묻는다(4.0c). 사람 실행 엔진에는
    # '사람' 창구가 붙고, AI 실행 엔진 사본에는 MCP 체크포인트 창구와 같은 '사람' 창구가 함께 붙는다.
    def _judgment_desk_changed():
        broadcast_event({"type": "judgment_changed"})
        # 본 창이 뒤에 있으면 질문 창을 아무도 못 본다 - 구석 알림을 띄운다(이미 떠 있으면 그대로).
        # 알림 창은 스스로 대기 목록을 보고, 답이 끝나면 저절로 닫힌다.
        try:
            if judgment_desk is not None and judgment_desk.pending() is not None:
                app_notifier.show_approval_notice(urgent=True)    # 실행이 이 답을 기다린다 - 미루지 않는다
        except Exception:
            pass
        if remote_answerer is not None:
            remote_answerer.poke()

    judgment_desk = HumanJudgmentDesk(on_change=_judgment_desk_changed)
    remote_answerer = TelegramAnswerer(judgment_desk, _load_notify_config, capture=_telegram_capture, scrub=scrub_outgoing,
                                       log=broadcast_status, run_key=_current_run_key,
                                       stop_run=lambda: _stop_by("텔레그램 ⏹"))
    if not SAFE_MODE:
        remote_answerer.start()
    engine.human_judgment_callback = judgment_desk.publisher(engine, source="사용자 실행")
    engine.judgment_record_callback = judgment_history.record
    engine.action_time_callback = action_times.note
    # 🧮 AI 질문 상한 - 사람 실행 엔진과 AI·단축키 실행 엔진 사본이 같은 하루 몫을 쓴다.
    engine.ai_call_limits = _ai_call_limits
    engine.ai_call_budget = _ai_call_daily
    engine.secret_gap_callback = credentials.scrub_gap
    # 🤖 창 없이 터미널 AI(Claude Code·Codex CLI)에게 묻는 판단 실행기. 설정에서 켠 것만 쓴다.
    engine_judge = _headless_judge()
    engine_judge.attach(engine)
    agent_runtime = AgentRuntime(
        SAVES_DIR, SCRIPT_ASSETS_DIR, lifecycle_callback=_on_agent_lifecycle)
    agent_runtime.judgment_desk = judgment_desk
    agent_runtime.judgment_record_callback = judgment_history.record
    agent_runtime.ai_call_limits = _ai_call_limits
    agent_runtime.ai_call_budget = _ai_call_daily
    agent_runtime.headless_judge = engine_judge
    # connected_agent는 '이 실행을 시작한 AI'가 아니라 '지금 연결된 AI'다. 사람 실행의 판단도 연결된 AI가
    # get_active_run → submit_decision으로 받는다. 두 엔진이 같은 연결 판정을 쓴다.
    agent_runtime.agent_presence = _connected_agent_present
    engine.connected_agent_available = _connected_agent_present
    engine.agent_checkpoint_callback = agent_runtime.external_judgment_publisher(engine)
    agent_runtime.failure_callback = broadcast_execution_failure
    agent_runtime.yield_gate = _yield_watch
    agent_runtime.browser_session_gate = _browser_session_refusal
    agent_runtime.preview_gate = recording_media.preview_open
    agent_runtime.secret_gap = credentials.scrub_gap
    agent_runtime.scrub = scrub_secrets          # 먼저 - 가리기가 없으면 secret_resolver를 엔진에 주지 않는다
    agent_runtime.secret_resolver = credentials.resolve
    agent_runtime.desktop_notify = _show_desktop_notification   # 💻 AI·단축키 실행의 🔔 알림도 PC 화면에 뜬다
    agent_runtime.action_time_note = action_times.note          # 단축키·예약·AI로 실행해도 소요 시간을 잰다
    agent_runtime.remote_alert = _send_notify_alert             # 📱 휴대폰 알림도 사람 ▶ 엔진과 같은 창구로
    agent_runtime.notify_config = _load_notify_config
    # 🪟 앱 안 브라우저. 여기서는 만들기만 하고, 실제 Edge는 처음 쓸 때 켜진다.
    engine.app_browser = app_browser
    agent_runtime.app_browser = app_browser
    # 🤖 AI 실행도 상태 바를 띄운다(4차 점검 B2) - 숨은 Ornel이어도. 정지·일시정지 단추는 사람 실행과 같은 주소를 쓰고,
    # 그 주소들이 이미 AI 실행을 먼저 멈춘다(stop_engine·toggle_pause_engine).
    agent_runtime.overlay_callbacks = {"show": _show_overlay_if_app_window,
                                       "hide": execution_overlay_window.hide_overlay,
                                       "avoid": execution_overlay_window.avoid_point,
                                       "own_window": _own_main_window_at}
    agent_runtime.progress_broadcast = lambda progress: broadcast_execution_status(
        progress, kind="agent_execution_status")
    app_browser.log = _append_execution_log   # "Ornel 끌 때까지" 정리 실패 같은 것을 실행·진단 로그에 남긴다
    agent_runtime.rehearsal_browser_mode_getter = _rehearsal_browser_mode
    # 사람 엔진과 같은 설정을 엔진 사본에도(4.3 AI 기록 리허설). AI가 시작한 리허설은 이 값과 상관없이 웹 단계를 건너뛴다.
    agent_runtime.rehearsal_web_in_app_getter = lambda: _load_app_settings().get("rehearsal_web_in_app") is not False
    workflow_store = AgentWorkflowStore(
        SAVES_DIR, SCRIPT_ASSETS_DIR,
        catalog_path=os.path.join(DATA_DIR, "agent_workflows.json"),
    )
    # AI가 매크로를 고치기 직전에도 되돌릴 자리를 남긴다. 사용자가 저장할 때와
    # 같은 기록에 쌓이므로, 버전 목록에서 둘이 시간순으로 나란히 보인다.
    workflow_store.before_write = lambda name: snapshot_version(
        name, author=edit_author(), note="변경 전")
    workflow_store.write_guard = _guard_agent_store_write
    workflow_store.after_rewrite = lambda path, old, new, actions: _scenes.carry(DATA_DIR, path, old, new, actions)
    agent_runtime.workflow_input_names = workflow_store.runtime_input_names
    # 구성 점검은 자격증명의 **이름**만 본다(값은 풀지 않는다 - names()는 복호화하지 않는다).
    agent_runtime.secret_names = credentials.names
    workflow_store.secret_names = credentials.names
    # 이름은 있는데 이 PC에서 풀 수 없는 것(다른 PC·계정에서 저장) - 점검이 '없음'과 따로 말한다.
    agent_runtime.secret_locked_names = credentials.locked_names
    workflow_store.secret_locked_names = credentials.locked_names
    # AI가 읽는 원문(get_source)에서 자격증명 값을 가린다 - 직접 적은 값과 녹화로 한 글자씩 저장된 값 둘 다.
    workflow_store.source_masker = credentials.mask_typed
    workflow_store.source_scrub = scrub_outgoing        # 보관함을 못 읽으면 원문도 바뀐 점도 주지 않는다
    agent_authoring = AgentAuthoringRuntime(
        workflow_store, SCRIPT_ASSETS_DIR, capture_module=_MaskedScreenCapture(),
        conflict_callback=_agent_authoring_input_conflict,
    )
    agent_authoring.own_window_check = _own_main_window_at     # 본 엔진과 같이 - AI가 시작한 녹화에도 RUNNIVE 창 클릭은 안 넣는다
    hybrid_sessions = HybridSessionManager(
        TraceStore(os.path.join(DATA_DIR, "hybrid_traces")),
        redactor=scrub_secrets,
    )
    # 매크로·AI 실행 중에는 기록 찾기를 미룬다(디스크·CPU를 뺏지 않는다).
    cu_library = CULibrary(
        DATA_DIR,
        busy=lambda: bool(getattr(engine, "is_running", False))
        or (agent_runtime is not None and agent_runtime.has_active_run()),
        on_change=lambda: broadcast_event({"type": "cu_changed"}))
    cu_library.start_background()

    import keyboard

    # F8은 평소엔 좌표 캡처, 녹화 중일 때는 녹화 종료로 동작한다(이전엔 F10이 이 역할이었음 -
    # 녹화 중엔 좌표 캡처 자체가 의미 없는 상태(engine.state=="RECORDING")라 on_f8_capture는
    # 어차피 아무 분기에도 안 걸려 조용히 무시되므로, 이 위치에서 가로채도 기존 캡처 동작과
    # 충돌하지 않는다.
    def on_f8():
        if getattr(engine, 'is_recording', False):
            toggle_record()
        elif _agent_authoring_input_active():
            _end_agent_recording("F8")      # AI가 요청한 녹화도 안내문대로 F8로 끝난다
        else:
            on_f8_capture(__import__('pyautogui').position())

    _add_app_hotkey('f8', on_f8)
    keyboard.add_hotkey('escape', on_esc_pressed)

    # 🔎 대상 탐색기 고정. **전역 단축키여야 한다** - 사용자는 다른 프로그램 위에 마우스를
    # 올려둔 채로 누른다. 마우스를 Ornel 창으로 옮기는 순간 가리키던 대상이 바뀌므로,
    # 그 전에 값을 멈출 방법이 없으면 이 도구는 쓸모가 없다.
    def on_f7():
        broadcast_ui_command("inspector_freeze")

    _add_app_hotkey('f7', on_f7)

    _f10_stopping = threading.Event()

    def on_f10():
        """정지 **요청만** 하고 곧바로 돌아온다. 기다리는 일은 별도 스레드가 한다.

        keyboard 라이브러리는 핫키 콜백을 **하나의 처리 스레드**에서 순서대로 부른다
        (_generic.py의 process/invoke_handlers). 그래서 이 콜백이 오래 걸리면 그동안
        누른 다른 핫키가 전부 그 뒤에 줄을 선다.

        예전에는 여기서 최대 ~10초를 기다렸다:
          - agent_runtime.stop_active() -> stop_run()이 wait_for_run(5.5초)
          - engine.stop_macro()이 실행 스레드를 join(5.0초)
        그 동안 F8·F9·Pause는 물론 **F10을 한 번 더 눌러도 아무 반응이 없어서**, 정지가
        안 먹는 것처럼 보였다. 정지를 '요청'하는 데는 기다릴 이유가 없다."""
        global webview_window
        if _f10_stopping.is_set():
            return          # 이미 정지 처리 중 - 연타해도 스레드를 더 만들지 않는다
        _f10_stopping.set()

        def _do_stop():
            global _USER_STOP_AT
            try:
                # 쉬는 중 F10은 아무것도 하지 않는다(4차 점검 B1). 키는 삼키지 않아 엑셀·ERP에도 그대로 가는데,
                # 예전엔 거기서 F10을 누를 때마다 Ornel 창이 최대화가 풀리며 앞으로 튀어나왔다.
                if not _something_to_stop():
                    _USER_STOP_BY["next"] = ""
                    return
                _mark_user_stop("F10")
                recording_start_cancelled = _cancel_recording_start()
                if agent_runtime is not None:
                    try:
                        agent_runtime.stop_active()
                    except Exception as e:
                        print(f"[Ornel] 에이전트 실행 정지 실패: {e}")
                _end_agent_recording("F10")
                _end_human_input_session("F10")     # 사람 🔴 녹화·좌표 잡기도(r26) - 예전엔 창만 되살렸다
                # AI 브라우저 작업(hybrid)도 F10으로 끝난다 - 예전엔 편집·캡처·예약을 막으면서 F10에는 안 멈췄다.
                if hybrid_sessions is not None and hybrid_sessions.has_active_session():
                    try:
                        hybrid_sessions.stop_active()
                        broadcast_status("🌐 AI 브라우저 작업을 종료했습니다(F10).")
                    except Exception as e:
                        print(f"[Ornel] AI 브라우저 작업 정지 실패: {e}")
                engine.stop_macro()
                if recording_start_cancelled:
                    broadcast_state_update()
                # 되살리는 건 Ornel이 스스로 내린 창뿐이다 - AI 실행처럼 창을 건드리지 않은 실행을 멈출 때
                # 사용자가 앞에 둔 다른 프로그램을 Ornel이 가리지 않는다.
                if _WINDOW_MINIMIZED_BY_ORNEL:
                    _restore_user_window()

            finally:
                _f10_stopping.clear()

        threading.Thread(target=_do_stop, daemon=True).start()

    def on_f9(by_extra=False):
        global webview_window
        # "▶ 매크로 시작" 버튼과 완전히 같은 경로를 타도록 /api/engine/start에 위임한다.
        # 예전엔 여기서 engine.start_macro()를 직접 불러서 두 가지가 빠졌다:
        #   ① engine.on_stop_callback = on_engine_stopped 연결 (엔드포인트에서만 설정)
        #   ② "중단 지점부터 재개" 확인창 (프론트 startEngine에만 있음)
        # ②는 백엔드가 대신 고를 수 없는 질문이므로, 물어볼 게 있으면 창을 되살리고 프론트에
        # 확인창을 열게 한 뒤 여기서 멈춘다(사용자가 고르면 프론트가 다시 start를 호출한다).
        if getattr(engine, "is_running", False):
            return
        if window_hidden_from_user:
            return          # AI가 켠 숨은 Ornel - 보이지 않는 창에 '실행 설정'을 열지 않는다(4차 점검 B7)
        settings = _load_app_settings()
        # '시작 키 하나 더'는 사용자가 고른 조합이라 F9 설정(끄기·받는 곳)과 상관없이 먹는다 - F9가 엑셀과 겹쳐 꺼 둔 사람이
        # 대신 쓰라고 만든 키다(2026-12-05).
        key_name = (_EXTRA_HOTKEYS["start"]["combo"] or "시작 키") if by_extra else "F9"
        if not by_extra and settings.get("f9_starts", True) is False:
            return          # 설정에서 F9 시작을 껐다(다른 프로그램의 F9와 겹쳐서)
        if not by_extra and settings.get("f9_scope") == "ornel_front" and not window_utils.own_process_is_foreground():
            return          # 'Ornel 창이 앞에 있을 때만' - 엑셀에서 누른 F9(다시 계산)로는 시작하지 않는다(4차 점검 B1)
        # 다른 일이 마우스·키보드를 쥐고 있으면 창을 띄우지 않는다(2026-11-26 디버깅). 예전엔 위의 '사람 ▶ 실행 중'만 봐서,
        # 녹화·🎹 단축키·AI 실행·AI가 요청한 녹화·좌표 잡기 중에 누른 F9가 Ornel 창을 맨 앞으로 가져왔다 - 녹화 중이면 그 뒤
        # 클릭이 Ornel 창에 녹화되고, 실행 중이면 매크로가 누를 자리를 가렸다. ▶ 시작(start_engine)이 거절하는 것과 같은 판단.
        busy = _input_owner_conflict() or _auxiliary_input_conflict()
        if busy:
            broadcast_status(f"{key_name}: 지금은 시작하지 않았습니다 - {busy[1]}")
            return
        # ▶ 버튼과 같이, 실행 설정을 아직 "묻지 않음"으로 두지 않았으면 먼저 창을 되살려 묻는다.
        # 사용자가 고르고 시작을 누르면 프론트가 이어서 재개 확인·시작을 한다.
        # 입력을 선언한 매크로는 "묻지 않음" 설정과 관계없이 물어야 한다 - 입력은 실행마다 다른 값이다.
        if getattr(engine, "inputs", None):
            _show_window_for_hotkey_question()
            broadcast_ui_command("open_run_options")
            return
        if not getattr(engine, "skip_run_options_prompt", False):
            _show_window_for_hotkey_question()
            broadcast_ui_command("open_run_options")
            return
        if engine.valid_stop_point():
            _show_window_for_hotkey_question()
            broadcast_ui_command("open_resume_confirm")
            return
        _report_hotkey_start_failure(start_engine(EngineStartRequest()))


    def on_pause_key():
        # 일시중지↔재개 토글. 녹화 중이면 engine.toggle_pause()가 "녹화 일시정지"로 분기한다
        # (녹화 중엔 매크로가 돌 수 없으므로 - start_macro의 is_recording 가드 - 충돌하지 않는다).
        # 실행 중도 녹화 중도 아니면 알아서 무시한다.
        # 'pause'(Pause/Break) 키를 고른 이유: 이름 그대로 일시중지용이고 다른 프로그램이
        # 거의 안 쓰는 키라, 전역 후킹해도 평소 작업을 방해하지 않는다.
        # 누구를 멈출지는 ⏸ 단추와 같은 한 길(_toggle_pause_for_owner)이 정한다 - AI가 요청한 녹화 포함.
        try:
            changed, _paused = _toggle_pause_for_owner()
            if changed:
                # 녹화 일시정지는 상태를 바꾸므로 홈 탭 버튼 문구가 따라오도록 알린다.
                broadcast_state_update()
        except Exception:
            pass

    _HOTKEY_HANDLERS["stop"] = on_f10
    _HOTKEY_HANDLERS["start"] = lambda: on_f9(by_extra=True)
    _HOTKEY_HANDLERS["pause"] = on_pause_key
    keyboard.add_hotkey('f10', _unless_injected('f10', on_f10))
    _add_app_hotkey('f9', on_f9)
    _add_app_hotkey('pause', on_pause_key)
    _start_input_watch()

    # 저장된 앱 설정을 엔진에 반영한다. 이게 없으면 녹화 옵션이 앱을 켤 때마다 기본값으로
    # 돌아간다(예전엔 엔진 속성으로만 살아서 실제로 그랬다).
    try:
        _cfg = _load_app_settings()
        _apply_app_settings_to_engine(_cfg)
        if _cfg.get("app_browser_prewarm") is True and not SAFE_MODE:
            threading.Thread(target=_prewarm_app_browser, daemon=True).start()
    except Exception as e:
        print(f"[Ornel] 앱 설정 적용 실패: {e}")

    # 작업 중인 매크로 자동 저장(크래시 복구용) 시작. daemon이라 앱이 닫힐 때 같이 끝난다.
    # 그 전에 지난번이 남긴 자동 저장본을 옆으로 옮긴다 - 이번 실행의 자동 저장·저장·정상 종료가 덮거나 지우지 않게.
    _set_aside_previous_autosave()
    import threading as _threading
    _threading.Thread(target=_autosave_loop, daemon=True).start()
    _threading.Thread(target=_hidden_idle_loop, daemon=True, name="ornel-hidden-idle").start()

    # ⏰ 프롬프트 예약 시작. 앱이 켜져 있는 동안만 산다 - "매크로 시작"과는 무관하다.
    try:
        if not SAFE_MODE:
            prompt_scheduler.start()
    except Exception as e:
        print(f"[Ornel] 프롬프트 예약을 시작하지 못했습니다: {e}")

    # ⏰ 로그인 뒤 예약 다시 켜기 - Windows가 켠 때만, 알리고 기다렸다가(_schedule_resume_worker).
    try:
        if not SAFE_MODE:
            _schedule_resume_after_launch()
    except Exception as e:
        print(f"[Ornel] 예약 다시 켜기를 준비하지 못했습니다: {e}")

    # 🧯 오류·충돌 기록과 '지난번 제대로 안 닫힘' 확인, 📰 판이 바뀌었는지(4차 점검 F1·F2).
    global crash_log
    try:
        crash_log = CrashLog(LOGS_DIR, scrub=scrub_secrets, app_version=_app_version())
        crash_log.install()
        crash_log.begin_session()
        crash_log.start_heartbeat()
    except Exception as e:
        print(f"[Ornel] 오류 기록을 준비하지 못했습니다: {e}")
    _start_launch_health_timer()
    try:
        _start_release_bookkeeping()
    except Exception as e:
        print(f"[Ornel] 판 확인 실패: {e}")
    engine.behavior_notice_seen = _behavior_notice_seen
    if agent_runtime is not None:
        agent_runtime.behavior_notice_seen = _behavior_notice_seen
    if SAFE_MODE:
        broadcast_status("🛟 안전 모드로 켰습니다 - AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기를 "
                         "끈 채 시작했습니다. 이번 한 번만이고, 다시 켜면 원래대로입니다.")


def _start_launch_health_timer():
    """🛟 1분을 버티면 '켜자마자 꺼짐' 수를 0으로 돌린다(backend/launch_guard.py). 정상으로 닫혀도 돌린다(shutdown)."""
    def mark():
        time.sleep(launch_guard.HEALTHY_AFTER_SECONDS)
        launch_guard.mark_healthy(DATA_DIR)
    threading.Thread(target=mark, name="ornel-launch-health", daemon=True).start()


@app.on_event("shutdown")
async def shutdown_event():
    global _capture_mouse_hook, _capture_keyboard_hook
    _scenes.close()
    if crash_log is not None:
        crash_log.end_session()          # 정상 종료 - 다음에 켤 때 '제대로 안 닫힘'으로 보지 않는다
    launch_guard.mark_healthy(DATA_DIR)  # 정상으로 닫았다 - 켜자마자 꺼진 것으로 세지 않는다
    if remote_answerer is not None:
        remote_answerer.stop()
    prompt_scheduler.stop()          # 터미널로 돌던 ⏰ 일도 끝낸다 - 앱을 닫았는데 AI가 혼자 계속 돌면 안 된다
    if _INPUT_WATCH.get("switch") is not None:
        _INPUT_WATCH["switch"].stop()
    if _INPUT_WATCH["raw"] is not None:
        _INPUT_WATCH["raw"].stop()
    if _INPUT_WATCH["janitor"] is not None:
        _INPUT_WATCH["janitor"].stop()
    # 말로 만들기가 돌고 있으면 AI 프로그램까지 끝낸다(앱이 꺼진 뒤에도 몇 분 더 돌지 않게).
    if _NL_BUILDER is not None:
        try:
            _NL_BUILDER.cancel()
        except Exception:
            pass

    # Set the countdown cancellation event before waiting for any runtime shutdown. Otherwise
    # the countdown can finish while stop_active/stop_macro is waiting and install fresh hooks
    # after the blanket unhook below.
    if engine:
        _cancel_recording_start()

    if agent_runtime is not None:
        try:
            agent_runtime.stop_active()
        except Exception:
            pass
    if hybrid_sessions is not None:
        hybrid_sessions.shutdown()
    # 앱 브라우저 창과, 브라우저 패널에서 켠 서버들도 같이 끈다(안 끄면 주인 없이 남는다).
    app_browser.shutdown()
    web_servers.shutdown()
    if engine:
        # Serialize against the countdown worker's start_recording section. If it had already
        # crossed the cancellation check, wait for it to finish registering and then stop it.
        with _RUN_START_LOCK:
            if getattr(engine, "is_recording", False):
                try:
                    engine.stop_recording()
                except Exception as e:
                    engine._log_and_notify("종료 중 화면 녹화 정리 실패", e)
        try:
            engine.stop_macro()
        except Exception as e:
            engine._log_and_notify("종료 중 매크로 정리 실패", e)

        with _CAPTURE_EVENT_LOCK:
            engine.state = "IDLE"
            engine._temp_multi_coords = []
            engine._temp_drag_start = None
            overlay = getattr(engine, "_recording_overlay", None)
            engine._recording_overlay = None
            if overlay is not None:
                try:
                    overlay.close()
                except Exception as e:
                    engine._log_and_notify("종료 중 입력 오버레이 정리 실패", e)

    try:
        with _RUN_START_LOCK:
            _stop_editor_locked()
    except Exception as e:
        if engine:
            engine._log_and_notify("종료 중 좌표 편집기 정리 실패", e)
    try:
        _destroy_step_highlight()
    except Exception as e:
        if engine:
            engine._log_and_notify("종료 중 단계 표시 정리 실패", e)

    # A blocking region selector cannot be meaningfully resumed once the server is shutting
    # down. Clear its reservation so a lifespan restart in the same process starts cleanly.
    _SCREEN_CAPTURE_ACTIVE.clear()
    try:
        import mouse
        mouse.unhook_all()
    except Exception:
        pass
    finally:
        _capture_mouse_hook = None
    try:
        import keyboard
        keyboard.unhook_all()
    except Exception:
        pass
    finally:
        _capture_keyboard_hook = None

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # 다른 사이트가 연 소켓을 거부한다.
    #
    # HTTP 쪽은 _block_foreign_origin이 막지만 **그 미들웨어는 여기 안 걸린다** -
    # @app.middleware("http")는 scope["type"]가 "http"인 요청에만 적용되고, WebSocket은
    # "websocket"이라 그대로 통과한다. 게다가 브라우저는 WebSocket에 CORS를 적용하지
    # 않으므로(교차 출처라도 그냥 보낸다) 서버가 직접 Origin을 봐야 한다.
    #
    # 안 막으면 사용자가 아무 웹사이트나 방문하는 것만으로 그 사이트가 이 소켓을 열어
    # 접속 즉시 get_full_state()를 받는다. 매크로 구조와 좌표뿐 아니라 **조건에 저장된
    # 화면 캡처 이미지**까지 나가고, 이후 state_update·status도 계속 흘러간다.
    #
    # Origin이 아예 없는 클라이언트(비브라우저)는 통과시킨다 - HTTP 가드와 같은 기준이고,
    # 이 서버가 127.0.0.1에만 열려 있다는 기존 전제 그대로다.
    origin = websocket.headers.get("origin")
    if origin and origin not in LOCAL_ORIGINS:
        await websocket.close(code=1008)   # 1008 = 정책 위반
        return
    # 앱 창만 연다(3차 점검 S1). 브라우저 소켓은 헤더를 못 달아서 비밀값을 하위 프로토콜로 받는다.
    offered = websocket.headers.get("sec-websocket-protocol")
    if not session_secret.ws_allowed(offered):
        await websocket.close(code=1008)
        return

    if session_secret.WS_PROTOCOL in session_secret.ws_protocols(offered):
        await websocket.accept(subprotocol=session_secret.WS_PROTOCOL)
    else:
        await websocket.accept()
    active_websockets.append(websocket)
    params = getattr(websocket, "query_params", None) or {}
    lite = params.get("client") == "overlay"
    if lite:
        _LITE_WEBSOCKETS.add(websocket)
    # Send initial state immediately upon connection
    try:
        if not lite:
            state = get_full_state()
            await websocket.send_text(json.dumps({"type": "state_update", "data": state}, ensure_ascii=False, default=str))
    except:
        pass
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        print(f"[Ornel] WebSocket 수신 연결 종료: {type(exc).__name__}: {exc}")
    finally:
        # A failed scheduled send may already have removed this socket in
        # _handle_ws_send_result. Disconnect cleanup therefore has to be idempotent.
        if websocket in active_websockets:
            active_websockets.remove(websocket)
        _LITE_WEBSOCKETS.discard(websocket)

# ====================================================
# REST API Endpoints
# ====================================================

@app.get("/api/state")
def api_get_state():
    return get_full_state()

# --- Engine Control ---

class SetStateRequest(BaseModel):
    state: str


_CAPTURE_REQUEST_STATES = frozenset({
    "IDLE", "WAITING_SINGLE", "WAITING_RIGHT_CLICK", "WAITING_MIDDLE_CLICK", "WAITING_MULTI",
    "WAITING_DRAG_START", "WAITING_SCROLL", "WAITING_KEY",
})
_COORDINATE_CAPTURE_STATES = _CAPTURE_REQUEST_STATES - {"IDLE"} | {"WAITING_DRAG_END"}

@app.post("/api/engine/set_state")
def set_engine_state(req: SetStateRequest):
    with _RUN_START_LOCK:
        return _set_engine_state_locked(req)


def _set_engine_state_locked(req: SetStateRequest):
    with _CAPTURE_EVENT_LOCK:
        return _set_engine_capture_state_locked(req)


def _set_engine_capture_state_locked(req: SetStateRequest):
    global webview_window
    if webview_window is None:
        webview_window = getattr(sys.modules.get('backend.server'), 'webview_window', None)
        
    requested_state = req.state
    if requested_state not in _CAPTURE_REQUEST_STATES:
        return JSONResponse(status_code=400, content={
            "status": "error", "reason": "invalid_capture_state",
            "message": "지원하지 않는 입력 캡처 상태입니다.",
        })

    current_state = getattr(engine, "state", "IDLE")
    # Pressing the already-active capture button is a toggle-off request. Work with this
    # effective target from the beginning so WAITING_MULTI can commit its accumulated points.
    new_state = "IDLE" if current_state == requested_state else requested_state

    if new_state != "IDLE":
        if _any_macro_running():
            reason, message = "macro_running", "매크로 또는 액션 시험 실행을 먼저 종료하세요."
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": reason, "message": message,
            })
        if _recording_active_or_starting():
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": "recording_active",
                "message": "화면 녹화 준비 또는 녹화를 먼저 종료하세요.",
            })
        auxiliary_conflict = _auxiliary_input_conflict()
        if auxiliary_conflict:
            reason, message = auxiliary_conflict
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": reason, "message": message,
            })

    try:
        _sync_capture_hooks(new_state)
    except Exception as e:
        engine._log_and_notify("입력 캡처 시작 실패", e)
        return JSONResponse(status_code=503, content={
            "status": "error", "reason": "capture_hook_failed",
            "message": "입력 캡처를 시작하지 못했습니다. 앱을 다시 시작한 뒤 재시도하세요.",
        })

    # Save pending multi-clicks if transitioning away from WAITING_MULTI.
    if current_state == "WAITING_MULTI" and new_state != "WAITING_MULTI":
        coords = getattr(engine, '_temp_multi_coords', [])
        try:
            if coords:
                save_snapshot()
                # on_esc_pressed의 마무리와 같은 규칙: 이 캡처 세션이 창 기준이었으면 액션도
                # 창 기준으로 - 여길 빼먹으면 상태 전환으로 마무리된 다중 클릭만 절대 좌표가 된다.
                engine.add_action(
                    "multi", coords,
                    coord_space=("relative" if getattr(
                        engine, "_temp_capture_relative", False) else "absolute"),
                )
        except Exception:
            # Hook preparation happened first so a failed mutation must restore the previous
            # capture owner before propagating the data error.
            try:
                _sync_capture_hooks(current_state)
            except Exception as rollback_error:
                engine._log_and_notify("입력 캡처 훅 복구 실패", rollback_error)
            raise
        finally:
            engine._temp_capture_relative = False

    if new_state == "IDLE":
        engine.state = "IDLE"
        engine._temp_multi_coords = []
        engine._temp_drag_start = None
        _restore_user_window()
    else:
        engine.state = new_state
        engine._temp_multi_coords = []
        engine._temp_drag_start = None
        if new_state.startswith("WAITING_"):
            if webview_window:
                try: _minimize_user_window()
                except: pass

    messages = {
        "WAITING_SINGLE": "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (좌클릭)",
        "WAITING_RIGHT_CLICK": "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (우클릭)",
        "WAITING_MIDDLE_CLICK": "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (휠 클릭)",
        "WAITING_SCROLL": "마우스 휠을 위아래로 스크롤하면 즉시 추가됩니다. (취소: ESC)",
        "WAITING_KEY": "키보드에서 원하는 키를 누르면 즉시 추가됩니다. (취소: ESC)",
        "WAITING_MULTI": "클릭할 위치마다 F8을 누르세요. 모두 지정했으면 ESC를 누르세요 (다중 클릭)",
        "WAITING_DRAG_START": "드래그를 시작할 위치로 마우스를 이동한 후 F8을 누르세요",
        "IDLE": "대기중",
    }
    
    prompt_text = "🔵 " + messages.get(new_state, new_state)

    import backend.recording_overlay as ro
    if new_state != "IDLE":
        if not getattr(engine, "_recording_overlay", None):
            try: engine._recording_overlay = ro.RecordingOverlay(prompt_text)
            except: pass
        else:
            try: engine._recording_overlay.update_prompt(prompt_text)
            except: pass
    else:
        if getattr(engine, "_recording_overlay", None):
            engine._recording_overlay.close()
            engine._recording_overlay = None

    broadcast_status(messages.get(new_state, new_state))
    broadcast_state_update()
    return {"status": "success", "state": new_state}

# Step mode's "where will the next click land?" marker. Reuses editor_overlay.EditorOverlay's
# point-drawing (a click-through, always-on-top, transparent full-screen canvas) but NOT its
# drag-detection global mouse hook - step mode only ever shows a marker, never edits a coordinate.
# Deliberately its own instance rather than sharing the coordinate editor's: the two are unrelated
# sessions and sharing one canvas would let either wipe the other's markers.
_step_highlight_overlay = None

def _show_step_highlight(x, y, label):
    """Draws a single labelled marker at (x, y). Kept alive between steps (only the markers are
    cleared in _hide_step_highlight) - tearing the Tk window down and back up on every step would
    flicker and cost a window creation per click."""
    global _step_highlight_overlay
    try:
        if _step_highlight_overlay is None:
            from backend.editor_overlay import EditorOverlay
            _step_highlight_overlay = EditorOverlay()
        _step_highlight_overlay.update_points([(x, y)], "single", [label])
    except Exception as e:
        print(f"[Ornel] 단계 하이라이트 표시 실패: {e}")

def _hide_step_highlight():
    global _step_highlight_overlay
    if _step_highlight_overlay:
        try:
            _step_highlight_overlay.update_points([], "single", hide_markers=True)
        except Exception:
            pass

def _destroy_step_highlight():
    """Full teardown - only on run end, not between steps."""
    global _step_highlight_overlay
    if _step_highlight_overlay:
        try:
            _step_highlight_overlay.stop()
        except Exception:
            pass
        _step_highlight_overlay = None

def on_engine_stopped():
    global webview_window
    _destroy_step_highlight()
    _settle_recipe_trial()
    _settle_run_journal()
    # 정지가 느린 조건 확인 도중이면 엔진이 화면을 먼저 '정지됨'으로 돌리고(창 복원) 스레드가
    # 끝날 때 한 번 더 부른다. 그 두 번째에 창을 또 앞으로 끌어오면, 그 사이 다른 프로그램으로
    # 옮겨 간 사용자의 화면을 Ornel이 다시 가린다(macro_core._show_stopped_early).
    # 되살리는 건 Ornel이 스스로 내린 창뿐이다(F10과 같은 규칙) - 리허설·단계별 실행·AI 실행처럼 창을 내리지 않은
    # 실행이 끝날 때 창을 건드리면, 최대화를 풀거나 사용자가 앞에 둔 다른 프로그램을 가렸다.
    if not getattr(engine, "stop_already_shown", False) and _WINDOW_MINIMIZED_BY_ORNEL:
        _restore_user_window()
    broadcast_state_update()
    try:
        app_notifier.flush_deferred_notice()     # 사람 실행 중에 미뤄 둔 승인 알림(4차 점검 A6)
    except Exception:
        pass


# 🛒 조용한 업데이트(4차 점검 A8, backend/store_updates.py). 스토어에 묻는 것은 시작 뒤 백그라운드 스레드가 한다(_store_watch_loop).
STORE_UPDATER = None
_SESSION_ENDING = threading.Event()


def _schedule_due_within(seconds):
    now = datetime.now()
    for schedule in prompt_schedules.list():
        when = next_run_at(schedule, now) if schedule.get("enabled", True) else None
        if when is not None and (when - now).total_seconds() <= seconds:
            return True
    return False


def _store_update_idle():
    """조용히 새 판을 받아도 되는 때: 아무것도 안 돌고, 녹화·캡처가 없고, 저장 안 한 편집이 없고, 30분 안에 예약이 없다."""
    try:
        if _input_owner_conflict() or getattr(engine, "is_running", False) or _ACTION_TEST_ACTIVE.is_set():
            return False
        if agent_runtime is not None and agent_runtime.has_active_run():
            return False
        if engine is not None and engine.is_dirty():
            return False
        return not _schedule_due_within(30 * 60)
    except Exception:
        return False


def _window_handle():
    try:
        return int(webview_window.native.Handle.ToInt64()) if webview_window is not None else None
    except Exception:
        return None


def _store_watch_loop():
    """업데이트를 하루 한 번 묻는다. 스토어판이 아니면 바로 끝난다."""
    import app_identity
    if not app_identity.package_full_name():
        return                           # 압축본·소스 실행 - 스토어에 물을 것이 없다
    while not _SESSION_ENDING.is_set():
        try:
            if STORE_UPDATER is not None:
                STORE_UPDATER.tick(_window_handle())
        except Exception as exc:
            print(f"[Ornel] 스토어 확인 실패: {exc}")
        _SESSION_ENDING.wait(600)


_APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@app.get("/api/settings/start-at-signin")
def get_start_at_signin(request: Request):
    """🔁 로그인하면 켜기(4차 점검 B7) - 스토어판은 StartupTask, 압축본은 레지스트리 Run."""
    denied = _not_app_read(request)
    if denied:
        return denied
    return startup_launch.state(_APP_ROOT)


class StartAtSignInRequest(BaseModel):
    enabled: bool


@app.post("/api/settings/start-at-signin")
def set_start_at_signin(req: StartAtSignInRequest, request: Request):
    """앱 창에서만 - 연결된 AI가 사용자 몰래 로그인 때 켜지게 하지 못하게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    result = startup_launch.set_enabled(_APP_ROOT, bool(req.enabled))
    return dict(result, status="ok" if result.get("enabled") == bool(req.enabled) else "error")


@app.get("/api/settings/command-line")
def get_command_line():
    """📋 명령·신호 명령을 복사할 때 앞에 붙일 실행 명령(전체 경로). 이름만 적은 Ornel.exe는 압축본에서 실행되지 않는다."""
    import app_identity
    return {"command": app_identity.shell_command(_APP_ROOT)}


def session_ending():
    return _SESSION_ENDING.is_set()


def prepare_for_session_end(reason="Windows 종료·업데이트"):
    """스토어 업데이트·Windows 종료가 앱을 닫는다(4차 점검 A8) - **묻지 않고** 정리한다. 30초 안에 닫지 않으면
    강제로 끝나 키·훅이 남는다. 저장 안 한 편집은 자동 저장본으로 남기고(다음에 켜면 복구를 권한다), 돌던 실행은
    일지에 '끝나지 못함'으로 남긴다. 실행 정지·키 놓기·훅 해제는 main_app의 닫기 정리가 이어서 한다."""
    _SESSION_ENDING.set()
    try:
        if engine is not None and engine.is_dirty():
            write_autosave()
    except Exception:
        pass
    try:
        macro = None
        if run_journal.started_at() is not None:
            macro = getattr(engine, "macro_name", "") or "매크로"
            run_journal.end("interrupted", why=f"{reason}로 앱이 닫혀 정지했습니다")
        # ⌨ 단축키·⏰·🏢로 돌던 실행도(2026-11-26 디버깅) - 예전엔 뒤이은 닫기 정리가 멈춰 '직접 정지'로 남았다.
        # 이 실행들은 멈춘 자리를 남기지 않으니 다음에 켤 때 '▶로 이어 가기'는 권하지 않는다.
        # 따로 감싼다 - 여기서 실패해도 ▶ 실행의 '끝나지 못함' 안내(아래 note)는 남아야 한다.
        try:
            copies = run_journal.interrupt_copies(f"{reason}로 앱이 닫혀 정지했습니다")
        except Exception:
            copies = []
        if macro is not None or copies:
            _atomic_write_json(SESSION_END_NOTE_PATH, {
                "macro": macro if macro is not None else str(copies[0].get("macro") or "매크로"),
                "reason": reason, "at": time.time(), "resumable": macro is not None})
    except Exception:
        pass


SESSION_END_NOTE_PATH = os.path.join(DATA_DIR, "session_end_note.json")


def _announce_quiet_launch():
    """켤 때 한 번: 업데이트·Windows 종료로 멈춘 실행이 있었는지, 사람이 누르지 않고 켜졌는지(4차 점검 A8·B7)."""
    try:
        with open(SESSION_END_NOTE_PATH, encoding="utf-8") as handle:
            note = json.load(handle)
        os.remove(SESSION_END_NOTE_PATH)
        when = time.strftime("%m-%d %H:%M", time.localtime(float(note.get("at") or time.time())))
        tail = (" 그 매크로를 열고 ▶를 누르면 정지한 위치부터 계속할 수 있습니다." if note.get("resumable", True)
                else " 단축키로 시작한 실행은 정지한 위치를 저장하지 않습니다. 실행된 내용을 화면에서 확인하세요.")
        broadcast_status(f"⚠️ {when}에 {note.get('reason') or 'Windows 종료·업데이트'}로 RUNNIVE가 닫혀 "
                         f"'{note.get('macro') or '매크로'}' 실행이 정지했습니다.{tail}")
    except (OSError, ValueError):
        pass
    reason = os.environ.get("ORNEL_LAUNCH_REASON")
    if reason == "after-update":
        broadcast_status(f"🔁 Windows 재시작 또는 업데이트 뒤 RUNNIVE({_app_version()})를 다시 켰습니다. 예약·단축키는 그대로 실행됩니다.")
    elif reason == "startup":
        broadcast_status("🔁 로그인할 때 켜기로 RUNNIVE를 켰습니다(작업 표시줄에 있습니다).")


# 🕊 비켜 주는 감시(4차 점검 D1) - 앱 엔진의 감시 매크로를 다른 실행 때문에 일시정지했으면 그 실행이 끝날 때 이어 간다.
_WATCH_YIELD = {"active": False, "macro": ""}
WATCH_YIELD_GRACE_SECONDS = 5.0


def _yield_watch():
    """앱 엔진이 '다른 실행에 비켜 주기'를 켠 매크로를 돌리는 중이면 일시정지하고 True. 아니면 False(예전처럼 거절)."""
    if engine is None or not getattr(engine, "is_running", False) or not getattr(engine, "yield_to_others", False):
        return False
    if _WATCH_YIELD["active"]:
        return True
    if getattr(engine, "is_paused", False):
        return True         # 사람이 이미 멈춰 뒀다 - 다른 실행이 끝나도 사람이 풀 때까지 그대로 둔다(5차 점검 B2)
    if not engine.pause_macro():
        return False
    _WATCH_YIELD.update(active=True, macro=getattr(engine, "macro_name", "") or "감시")
    broadcast_status(f"🕊 '{_WATCH_YIELD['macro']}' 감시를 잠시 정지합니다 - 다른 실행이 끝나면 자동으로 계속합니다.")

    def _resume_if_nothing_started():
        # 비켜 준 뒤 그 실행이 시작도 못 했으면(입력 틀림·허락 기다림 등) 감시를 그대로 이어 간다 - 영영 쉬지 않게.
        time.sleep(WATCH_YIELD_GRACE_SECONDS)
        if _WATCH_YIELD["active"] and not (agent_runtime is not None and agent_runtime.has_active_run()):
            _resume_yielded_watch()
    threading.Thread(target=_resume_if_nothing_started, daemon=True).start()
    return True


def _resume_yielded_watch():
    if not _WATCH_YIELD["active"]:
        return
    _WATCH_YIELD["active"] = False
    if engine is not None and getattr(engine, "is_running", False) and getattr(engine, "is_paused", False):
        engine.resume_macro()
        broadcast_status(f"🕊 다른 실행이 끝나 '{_WATCH_YIELD['macro']}' 감시를 계속합니다.")


def _human_run_active():
    return bool(getattr(engine, "is_running", False)) and         str(getattr(engine, "run_initiator", "") or "").startswith("사용자")


app_notifier.human_run_active = _human_run_active

class EngineStartRequest(BaseModel):
    dry_run: bool = False
    step_mode: bool = False  # real execution, paused before each step - see _await_step_gate
    resume_from_stop: bool = False   # 중단 지점부터 이어서 시작 (engine.last_stop_point 사용)
    restore_variables: bool = False  # resume_from_stop일 때, 멈춘 시점의 변수 값도 복원할지
    # resume_from_stop일 때 어디부터: row(멈춘 행 처음부터) / step(멈춘 단계부터) / after(실행 도중에 멈춘 단계를 건너뛰고) / next(다음 행부터)
    resume_at: str = "row"
    start_cycle_index: Optional[int] = None  # 특정 사이클부터 시작 (전역 실행 시퀀스 기준)
    start_step_index: Optional[int] = None   # 그 사이클 안에서 몇 번째 액션(원본 actions[] 인덱스)부터
    # 이번 실행에 넣을 입력 값(매크로가 input을 선언했을 때). 매크로·앱 상태에는 저장하지 않는다.
    inputs: Optional[Dict[str, Any]] = None
    ai_change_seen: bool = False     # 'AI가 바꾼 매크로' 창에서 [확인했고 실행]을 눌렀다(4차 점검 A1)

@app.post("/api/engine/start")
def start_engine(req: EngineStartRequest = EngineStartRequest(), request: Request = None):
    global webview_window
    with _RUN_START_LOCK:
        if recording_media.preview_open():
            return {"status": "error", "reason": "input_busy",
                    "message": "장면 미리보기를 닫은 뒤 매크로를 실행하세요."}
        if agent_runtime is not None and agent_runtime.has_active_run():
            active = agent_runtime.get_active_run() or {}
            who = active.get("initiator")
            messages = {
                "hotkey": f"🎹 단축키로 시작한 '{active.get('macro', '')}'이(가) 실행 중입니다. ■ 정지({_stop_keys_text()})로 정지한 뒤 시작하세요.",
                "schedule_resume": f"⏰ 로그인 뒤 다시 켜 둔 예약 '{active.get('macro', '')}'이(가) 지정한 시각을 기다리는 중입니다. "
                                   "■ 정지(F10)로 정지한 뒤 시작하세요.",
            }
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": "agent_run_active",
                "message": messages.get(who, "AI 에이전트가 매크로를 실행 중입니다. 먼저 정지한 뒤 시작하세요."),
            })
        if _recording_active_or_starting():
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": "recording_active",
                "message": "화면 녹화 준비 또는 녹화 중에는 매크로를 시작할 수 없습니다.",
            })
        browser_busy = _browser_session_refusal()
        if browser_busy:
            # AI 브라우저 작업은 같은 Edge 저장소를 쓴다 - 겹쳐 시작하면 서로의 창을 건드린다(3차 점검 D6).
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": "hybrid_active", "message": browser_busy,
            })
        if _coordinate_capture_active():
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": "capture_active",
                "message": "좌표·키 입력 캡처 중에는 매크로를 시작할 수 없습니다. ESC로 캡처를 종료하세요.",
            })
        auxiliary_conflict = _auxiliary_input_conflict()
        if auxiliary_conflict:
            reason, message = auxiliary_conflict
            return JSONResponse(status_code=409, content={
                "status": "error", "reason": reason, "message": message,
            })
        if engine.is_running or _ACTION_TEST_ACTIVE.is_set():
            return {"status": "error", "reason": "already_running",
                    "message": "매크로 또는 액션 테스트가 이미 실행 중입니다."}
        # 오토 모드에서 AI가 바꾼 뒤 사람이 처음 돌린다 - 무엇이 바뀌었는지 먼저 한 번 보여 준다(A1).
        # 리허설은 실제로 누르지 않으니 묻지 않는다(살펴보는 방법 중 하나다).
        if not req.dry_run:
            opened = _OPENED_FILE.get("name")
            unseen = _ai_changes_unseen(opened, _OPENED_FILE.get("sha")) if opened else []
            if unseen and not req.ai_change_seen:
                return JSONResponse(status_code=409, content={
                    "status": "error", "reason": "ai_change_unseen", "workflow": opened, "changes": unseen,
                    "message": (f"'{opened}'은(는) AI가 질문하지 않고 변경한 뒤(⚙️ 설정 → AI 연결 → 오토) 아직 사용자가 "
                                "실행해 본 적이 없습니다. 변경된 내용을 확인하세요(🕘 버전에서 변경하기 전 모습도 볼 수 있습니다)."),
                })
            if unseen:
                _mark_ai_change_seen(opened, _OPENED_FILE.get("sha"))
        # 입력을 선언한 매크로는 **아무것도 시작하기 전에**(창 최소화 포함) 값을 확인한다.
        # AI 실행(AgentRuntime.start_run)과 같은 함수다. 빠진 필수 입력을 빈 값으로 대신하지 않는다.
        declared_inputs = getattr(engine, "inputs", None) or []
        if declared_inputs:
            _values, _secrets, input_errors = workflow_inputs.resolve_run_inputs(
                declared_inputs, req.inputs or {}, mode="rehearsal" if req.dry_run else "live")
            if input_errors:
                return JSONResponse(status_code=400, content={
                    "status": "error", "reason": "inputs_required",
                    "message": "실행에 필요한 입력을 확인해 주세요: "
                               + "; ".join(e["message"] for e in input_errors),
                    "errors": input_errors, "inputs": declared_inputs,
                })
        # Rehearsal mode is meant to be watched in the app window (log panel, question modal), so
        # skip the auto-minimize that real runs use to get out of the way of the target app. Step
        # mode skips it for the same reason and one more: its whole point is watching the 변수 관리
        # table update step by step, which lives in this window (not the floating overlay).
        if webview_window and not req.dry_run and not req.step_mode:
            try: _minimize_user_window()
            except: pass
        engine.on_stop_callback = on_engine_stopped
        engine.run_initiator = "사용자"
        engine.run_id = uuid.uuid4().hex
        # 리허설의 웹 단계가 사용자가 보는 Ornel 브라우저를 써도 되는가를 **여기서 한 번** 정한다.
        # 앱 창(🔍 리허설 버튼)에서 온 요청만 사람이다 - 같은 주소를 부르는 AI·명령줄은 Origin을
        # 붙이지 않는다(_not_desktop_window). 엔진은 이 값만 보고 브라우저 단계를 건너뛴다.
        engine.rehearsal_origin = ("human" if request is not None and _not_desktop_window(request) is None
                                   else "agent")
        if not req.dry_run:
            run_journal.begin(getattr(engine, "macro_name", "") or "이름 없는 매크로")
        _arm_recipe_trial(req.dry_run)
        started = engine.start_macro(
            dry_run=req.dry_run, step_mode=req.step_mode,
            resume_from_stop=req.resume_from_stop, restore_variables=req.restore_variables,
            start_cycle_index=req.start_cycle_index, start_step_index=req.start_step_index,
            run_inputs=req.inputs or {}, resume_at=req.resume_at,
        )
        if not started and _RECIPE_TRIAL:
            _RECIPE_TRIAL.pop("started_at", None)
        if not started:
            run_journal.discard()
        if not started:
            # A normal run may already have minimized the window before the engine discovers an
            # invalid/empty sequence. Restore it and report the real outcome to the caller.
            on_engine_stopped()
            return {"status": "error", "reason": "not_started",
                    "message": (getattr(engine, "last_start_refusal", None)
                                or "매크로를 시작하지 못했습니다. 실행 로그를 확인하세요.")}
    broadcast_state_update()
    return {"status": "started"}

class DryRunAnswerRequest(BaseModel):
    detected: bool

@app.post("/api/engine/dry_run_answer")
def dry_run_answer(req: DryRunAnswerRequest):
    """Answers a pending "assume this condition is detected?" question raised by
    MacroEngine._dry_run_ask_condition while a rehearsal is blocked waiting."""
    engine.dry_run_answer = req.detected
    return {"status": "ok"}

@app.post("/api/engine/step_next")
def step_next():
    """Advances a step-mode run by exactly one step (the "⏭ 다음 단계" button)."""
    engine.step_next()
    return {"status": "ok"}

class StepModeToggleRequest(BaseModel):
    enabled: bool

@app.post("/api/engine/step_toggle")
def step_toggle(req: StepModeToggleRequest):
    """Turns step mode on/off mid-run without stopping the macro - "▶ 연속 실행 전환" releases
    the currently-blocked gate so the run continues at full speed from wherever it was paused."""
    engine.step_mode = req.enabled
    if not req.enabled:
        engine.step_gate.set()
    return {"status": "ok"}

@app.post("/api/engine/pause")
def pause_engine():
    """일시중지. 멈춘 동안 "시간 지정" 반복/트리거 타임아웃 타이머도 함께 멈추고,
    숨겨져 있던 플로팅 바가 떠서 지금 어디까지 진행됐는지 볼 수 있다."""
    from .rehearsal_assets import pause_review
    pause_review()
    if agent_runtime is not None and agent_runtime.has_active_run():
        ok = agent_runtime.pause_active()
        active = agent_runtime.get_active_run() or {}
        paused = bool((active.get("progress") or {}).get("is_paused"))
    else:
        ok = engine.pause_macro()
        paused = engine.is_paused
    return {"status": "paused" if ok else "noop", "is_paused": paused}

@app.post("/api/engine/resume")
def resume_engine():
    """멈춘 지점부터 이어서 실행."""
    if agent_runtime is not None and agent_runtime.has_active_run():
        ok = agent_runtime.resume_active()
        active = agent_runtime.get_active_run() or {}
        paused = bool((active.get("progress") or {}).get("is_paused"))
    else:
        ok = engine.resume_macro()
        paused = engine.is_paused
    return {"status": "resumed" if ok else "noop", "is_paused": paused}

def _toggle_pause_for_owner():
    """Pause 키와 ⏸·플로팅 바 단추가 쓰는 **한 길** - 지금 입력을 쥔 주인을 멈추거나 잇는다. (바뀌었나, 멈춤인가).

    AI 실행 → AI가 요청한 🎥 동작 녹화 → 사람 엔진(실행이면 일시중지, 녹화면 녹화 일시정지) 순서. 예전엔 Pause 키와 이
    주소가 같은 판단을 따로 적었고, 둘 다 AI가 요청한 녹화(따로 만든 녹화 엔진)를 몰라 Pause가 아무 일도 안 했다 -
    화면 위 안내는 사람 녹화와 같은 '녹화 중'이고 도움말은 'Pause = 기록만 잠깐 멈춤'이라, 멈춘 줄 알고 친 것이 그대로
    녹화됐다(2026-11-26 디버깅). AI 브라우저 작업(hybrid_sessions)은 일시정지가 없다 - F10·■로 멈춘다."""
    from .rehearsal_assets import pause_review
    pause_review()
    if agent_runtime is not None and agent_runtime.has_active_run():
        ok = agent_runtime.toggle_pause_active()
        active = agent_runtime.get_active_run() or {}
        return ok, bool((active.get("progress") or {}).get("is_paused"))
    if not getattr(engine, "is_recording", False) and _agent_authoring_input_active():
        toggler = getattr(globals().get("agent_authoring"), "toggle_pause_active", None)
        try:
            paused = toggler() if toggler else None
        except Exception as exc:
            print(f"[Ornel] AI 녹화 일시정지 실패: {type(exc).__name__}: {exc}")
            paused = None
        if paused is not None:
            # 녹화 엔진의 상태 글은 아무 데도 안 가므로(agent_authoring이 버린다) 여기서 알린다.
            broadcast_status("⏸ AI가 요청한 녹화를 잠시 정지했습니다. 지금 하는 동작은 기록되지 않습니다 — Pause로 이어서 녹화 / F8로 종료"
                             if paused else "🔴 AI가 요청한 녹화를 다시 계속합니다.")
            return True, paused
        return False, False
    ok = engine.toggle_pause()
    field = "recording_paused" if getattr(engine, "is_recording", False) else "is_paused"
    return ok, bool(getattr(engine, field, False))


@app.post("/api/engine/toggle_pause")
def toggle_pause_engine():
    """Pause 키와 플로팅 바 버튼이 쓰는 단일 토글."""
    ok, paused = _toggle_pause_for_owner()
    if ok and getattr(engine, "is_recording", False):
        broadcast_state_update()
    return {"status": "ok" if ok else "noop", "is_paused": paused}

@app.post("/api/engine/stop")
def stop_engine():
    _mark_user_stop("■ 정지")
    # Set the Event before waiting on any startup lock. If the countdown worker is already
    # registering hooks, it will see this request immediately after start_recording returns and
    # tear those hooks back down instead of leaving a recording alive after the user pressed stop.
    recording_start_cancelled = _cancel_recording_start()
    agent_stopped = False
    if agent_runtime is not None and agent_runtime.has_active_run():
        agent_runtime.stop_active()
        agent_stopped = True
    _end_agent_recording("■ 정지")          # AI가 요청한 녹화도 F10과 같이 끝난다
    _end_human_input_session("■ 정지")      # 사람 🔴 녹화·좌표 잡기도(r26)
    engine.stop_macro()
    if recording_start_cancelled:
        _restore_window_after_record_cancel()
        broadcast_state_update()
    return {"status": "stopped", "agent_run_stopped": agent_stopped,
            "recording_start_cancelled": recording_start_cancelled}

webview_window = None

# AI가 불러서 켜진 실행이면 본 창은 **만들어지되 숨어 있다**(main_app.py의
# `hidden=LAUNCHED_BY_AGENT`). 사용자는 Ornel을 연 적이 없다.
#
# 이 플래그가 없던 동안 실제로 일어난 사고: 아래의 "창 복원" 코드들은 전부 *우리가
# 잠깐 숨긴 사용자의 창을 제자리로 돌린다*는 뜻인데(좌표 캡처·녹화 중), 백그라운드
# 실행에서는 같은 코드가 **한 번도 연 적 없는 창을 사용자 화면에 내밀었다.** AI가
# 매크로를 돌리고 끝나는 순간(on_engine_stopped)이 가장 잦은 경로였다.
#
# main_app.py가 창을 넘겨줄 때 함께 세우고, 사용자가 직접 열면(/api/app/show) 꺼진다.
window_hidden_from_user = False


# Ornel이 스스로 창을 내렸는지(실행 시작·녹화·캡처). F10은 이때만 창을 되살린다(4차 점검 B1).
_WINDOW_MINIMIZED_BY_ORNEL = False
# 내릴 때 창이 최대화돼 있었나. pywebview의 되살리기(restore)는 창을 늘 '보통 크기'로 돌려, 최대화해 두고 ▶ 실행·좌표
# 잡기·녹화를 하면 끝난 뒤 창이 작아졌다(2026-11-07 실제 화면). 되살린 뒤 다시 최대화한다.
_WINDOW_WAS_MAXIMIZED = False


def _minimize_user_window():
    """본 창을 내린다. 실패는 부르는 쪽이 다룬다(예외를 그대로 올린다)."""
    global _WINDOW_MINIMIZED_BY_ORNEL, _WINDOW_WAS_MAXIMIZED
    if not _WINDOW_MINIMIZED_BY_ORNEL:          # 이미 내렸으면(캡처 중 다시 내리기) 처음 모습을 덮어쓰지 않는다
        hwnd = _main_window_hwnd()
        try:
            _WINDOW_WAS_MAXIMIZED = bool(hwnd) and window_utils.is_maximized(hwnd) and not window_utils.is_minimized(hwnd)
        except Exception:
            _WINDOW_WAS_MAXIMIZED = False
    _WINDOW_MINIMIZED_BY_ORNEL = True
    webview_window.minimize()


def _something_to_stop():
    """F10이 멈출 것이 있나 - 실행·녹화(준비 포함)·좌표 캡처 대기·AI 실행·AI 브라우저 작업."""
    if getattr(engine, "is_running", False) or getattr(engine, "is_recording", False):
        return True
    if getattr(engine, "_record_starting", False):
        return True
    if str(getattr(engine, "state", "IDLE") or "IDLE") != "IDLE":
        return True
    if agent_runtime is not None and agent_runtime.has_active_run():
        return True
    if _agent_authoring_input_active():      # AI가 요청한 동작 녹화(준비 포함)
        return True
    return hybrid_sessions is not None and hybrid_sessions.has_active_session()


def _show_window_for_hotkey_question():
    """사용자가 F9를 눌렀고 Ornel이 물어야 한다 - 창을 되살리고 **앞으로** 가져온다(window_utils.bring_own_window_front).
    되살리기만 하면 다른 프로그램을 쓰던 중엔 질문이 그 창 뒤에 숨어 F9가 안 먹는 것처럼 보였다(2026-11-07 실제 화면)."""
    if not _restore_user_window("단축키 질문 창 표시"):
        return False
    hwnd = _main_window_hwnd()
    try:
        return bool(hwnd) and window_utils.bring_own_window_front(hwnd)
    except Exception:
        return False


def _report_hotkey_start_failure(result):
    """F9로 바로 시작하려다 거절되면 창을 앞으로 가져와 까닭을 보여 준다(2026-11-08 실제 화면).
    실행 설정을 '묻지 않음'으로 둔 매크로는 F9가 바로 시작하는데, 실행 순서가 비어 있는 등으로 거절되면 까닭이
    아래 상태 줄에만 남아 - 다른 프로그램을 쓰던 사용자 눈엔 F9가 안 먹은 것으로 보였다. 보여 줬으면 True."""
    body = result
    if isinstance(result, JSONResponse):
        try:
            body = json.loads(result.body.decode("utf-8"))
        except Exception:
            body = {"status": "error"}
    if not isinstance(body, dict) or body.get("status") != "error":
        return False
    _show_window_for_hotkey_question()
    broadcast_ui_command("start_failed",
                         message=str(body.get("message") or "매크로를 시작하지 못했습니다. 실행 로그를 확인하세요."))
    return True


def _window_needs_restore():
    """본 창이 최소화돼 있나. Windows의 '되살리기'(restore)는 **최대화된 창에 부르면 최대화를 푼다** - 최대화해 두고
    리허설을 돌리면 끝날 때 창이 작아졌다(2026-11-07 실제 화면). 창 핸들을 모르면(시험의 가짜 창) 예전처럼 되살린다."""
    hwnd = _main_window_hwnd()
    if hwnd is None:
        return True
    try:
        return window_utils.is_minimized(hwnd)
    except Exception:
        return True


def _restore_user_window(context="창 복원"):
    """사용자가 보고 있던 본 창을 제자리로 되돌린다.

    좌표 캡처·녹화처럼 **우리가 잠깐 숨긴** 창을 돌려놓는 용도다. 창을 되살리는
    경로는 전부 여기 하나를 지난다 - 직접 `webview_window.show()`를 부르면 백그라운드
    실행에서 없던 창이 튀어나오고, 그건 사용자가 하던 일을 가리는 사고다
    (tests/test_agent_background_launch.py가 직접 호출을 막는다).

    **실패하면 반드시 말한다.** 창이 안 돌아온 채로 조용히 넘어가면 사용자에게는
    "녹화를 끝냈는데 Ornel이 사라졌다"로만 보이고, 어디를 봐야 할지 알 수가 없다
    (이 프로젝트의 '조용히 틀리지 않는다' 원칙 - tests/test_silent_failures.py).
    다만 부르는 쪽(녹화 종료·캡처 종료)을 실패시키지는 않는다.
    """
    global _WINDOW_MINIMIZED_BY_ORNEL, _WINDOW_WAS_MAXIMIZED
    if window_hidden_from_user or not webview_window:
        return False
    try:
        if _window_needs_restore():
            webview_window.restore()
            if _WINDOW_MINIMIZED_BY_ORNEL and _WINDOW_WAS_MAXIMIZED:
                webview_window.maximize()
        webview_window.show()
        _WINDOW_MINIMIZED_BY_ORNEL = False
        _WINDOW_WAS_MAXIMIZED = False
        return True
    except Exception as exc:
        engine._log_and_notify(f"{context} 실패 (RUNNIVE 창이 계속 숨겨져 있습니다)", exc,
                               once_key="restore_user_window")
        return False


# 🤖 AI가 켠 숨은 Ornel은 할 일이 없으면 10분 뒤 스스로 꺼진다(4차 점검 B7). 사용자는 연 적이 없는 프로그램이 전역 단축키
# 감시를 건 채 트레이도 없이 계속 떠 있었다. 다음에 AI가 부르면 연결 도구가 다시 켠다.
HIDDEN_IDLE_EXIT_SECONDS = 600.0
HIDDEN_IDLE_CHECK_SECONDS = 60.0
_PROCESS_STARTED_AT = time.time()


def _hidden_instance_busy_reason(now=None):
    """숨은 Ornel이 아직 켜져 있어야 할 까닭(없으면 None). 확인하다 오류가 나면 '켜 둔다' 쪽으로 답한다."""
    now = time.time() if now is None else now
    if not window_hidden_from_user:
        return "창이 보입니다"
    checks = (
        ("실행 중", _any_macro_running),
        ("녹화·캡처 중", lambda: getattr(engine, "is_recording", False) or getattr(engine, "_record_starting", False)
         or str(getattr(engine, "state", "IDLE") or "IDLE") != "IDLE"),
        ("AI 녹화 중", _agent_authoring_input_active),
        ("AI 녹화 승인·저장 대기", lambda: agent_authoring is not None and agent_authoring.has_open_session()),
        ("승인 대기", app_notifier.notice_visible),
        ("저장 승인 대기", lambda: agent_write_approvals.pending_count() > 0),
        ("판단 질문 대기", lambda: judgment_desk is not None and judgment_desk.pending() is not None),
        ("실행 승인 대기", lambda: agent_run_approvals.pending() is not None),
        ("AI 이어가기 예약", lambda: bool(pending_prompt_schedules())),
        ("닫기 전 확인 사항", lambda: closing_notice() is not None),
    )
    for reason, busy in checks:
        try:
            if busy():
                return reason
        except Exception:
            return reason
    if now - max(_LAST_AGENT_WORK_AT or 0.0, _PROCESS_STARTED_AT) < HIDDEN_IDLE_EXIT_SECONDS:
        return "AI 연결이 최근에 사용했습니다"
    return None


def _hidden_idle_tick(state, now=None):
    """두 번 연달아 할 일이 없으면 끈다. 껐으면 True."""
    if _hidden_instance_busy_reason(now) is not None:
        state["idle"] = False
        return False
    if not state.get("idle"):
        state["idle"] = True
        return False
    window = webview_window
    if window is None:
        return False
    _append_execution_log("🤖 AI가 시작한 RUNNIVE가 10분 동안 작업이 없어 자동으로 종료됐습니다. 다음에 AI가 요청하면 다시 켜집니다.")
    print("[Ornel] 숨은 실행이 할 일이 없어 끕니다.")
    try:
        window.destroy()          # 보통 닫기와 같은 길(main_app.on_closing이 훅·떠 있는 창을 정리한다)
    except Exception as exc:
        print(f"[Ornel] 숨은 실행을 끄지 못했습니다: {exc}")
        return False
    return True


# 🟦 숨은 Ornel의 알림 영역 아이콘(4차 점검 B7) - 숨어 있는 동안만. 누르면 본 창을 연다.
def _quit_from_tray():
    if _hidden_instance_busy_reason() is not None:
        broadcast_status("🟦 RUNNIVE가 아직 일하는 중이라 끄지 않고 창을 엽니다(■ 정지 뒤 끄세요).")
        local_show_app_window()
        return
    window = webview_window
    if window is not None:
        window.destroy()


TRAY = tray_icon.TrayIcon(on_open=lambda: local_show_app_window(), on_quit=_quit_from_tray,
                          tooltip="RUNNIVE - AI가 켜 둔 채 백그라운드에서 대기하는 중(눌러서 열기)")


def show_tray_while_hidden():
    """main_app이 숨은 채 켰을 때 부른다. 창이 보이면(local_show_app_window) 내린다."""
    if window_hidden_from_user:
        try:
            TRAY.show()
        except Exception as exc:
            print(f"[Ornel] 트레이 아이콘을 표시하지 못했습니다: {exc}")


def hide_tray():
    try:
        TRAY.hide()
    except Exception:
        pass


# 💻 PC 화면 알림(🔔 알림 액션의 desktop) - 숨은 실행용 아이콘(TRAY)과 따로 둔다. 그 아이콘은 창이 보이면 내리는데,
# 알림 아이콘을 같이 내리면 알림 센터에 남은 알림도 함께 사라질 수 있다. 앱을 닫을 때만 내린다(main_app).
NOTIFY_TRAY = tray_icon.TrayIcon(on_open=lambda: local_show_app_window(), on_quit=None,
                                 tooltip="RUNNIVE - 매크로 알림(눌러서 열기)")


def _show_desktop_notification(title, message):
    """engine.desktop_notify_callback(사람 실행·AI 실행 엔진 모두). **띄우기 전에 가린다** - `${비밀:이름}`이
    풀린 문구가 Windows 알림 센터에 남으면 이 PC를 쓰는 누구나 본다(원격 알림 _send_notify_alert와 같은 약속)."""
    try:
        return NOTIFY_TRAY.balloon(scrub_secrets(str(title or "RUNNIVE")), scrub_secrets(str(message or "")))
    except Exception as exc:
        print(f"[Ornel] PC 화면 알림을 표시하지 못했습니다: {exc}")
        return False


def hide_notify_tray():
    try:
        NOTIFY_TRAY.hide()
    except Exception:
        pass


def _hidden_idle_loop():
    state = {"idle": False}
    while True:
        time.sleep(HIDDEN_IDLE_CHECK_SECONDS)
        try:
            if _hidden_idle_tick(state):
                return
        except Exception:
            pass


def _cancel_recording_start():
    with _RECORD_START_STATE_LOCK:
        if not getattr(engine, "_record_starting", False):
            return False
        cancel_event = getattr(engine, "_record_cancel_event", None)
        if cancel_event is not None:
            cancel_event.set()
        engine._record_starting = False
        if not getattr(engine, "is_recording", False):
            engine.state = "IDLE"
        return True


def _restore_window_after_record_cancel():
    _restore_user_window("녹화 준비 취소 후 창 복원")


def _begin_record_after_countdown(cancel_event=None):
    """녹화 시작 전 준비 시간을 세고 실제로 녹화를 시작한다.

    **반드시 별도 스레드에서 돈다.** toggle_record는 F8 핫키(키보드 훅 콜백 스레드)에서도
    호출되는데, 거기서 몇 초를 자면 훅이 그동안 메시지를 못 펌프해서 시스템 전체 키 입력이
    밀린다(main_app.py의 훅 관련 주석들이 다루는 바로 그 부류의 문제).

    이 함수가 도는 동안은 아직 훅이 걸리기 전이라 사용자의 이동 동작이 기록되지 않는다."""
    if cancel_event is None:
        cancel_event = getattr(engine, "_record_cancel_event", None) or threading.Event()
    try:
        try:
            secs = int(getattr(engine, "record_countdown_sec", 3) or 0)
        except Exception:
            secs = 3
        for remaining in range(secs, 0, -1):
            broadcast_status(f"🔴 {remaining}초 후 녹화를 시작합니다. (지금 대상 창으로 이동하세요)")
            if cancel_event.wait(timeout=1.0):
                return
        with _RUN_START_LOCK:
            if (cancel_event.is_set()
                    or getattr(engine, "_record_cancel_event", cancel_event) is not cancel_event):
                return
            started = engine.start_recording()
            with _RECORD_START_STATE_LOCK:
                cancelled = cancel_event.is_set()
                if not cancelled and started is not False:
                    engine._record_starting = False
                    engine._record_cancel_event = None
                    if getattr(cancel_event, "scene_choice", None):
                        with engine._record_event_lock:
                            _start_scenes(cancel_event.scene_choice)
                    return
            if cancelled:
                if getattr(engine, "is_recording", False):
                    engine.stop_recording()
                engine.state = "IDLE"
                return
            raise RuntimeError("input hooks unavailable")
    except Exception as e:
        # The desktop was minimized before this worker started. A failed hook/engine startup must
        # not leave the app hidden or `_record_starting` stuck forever.
        with _RUN_START_LOCK:
            owns_session = getattr(engine, "_record_cancel_event", cancel_event) is cancel_event
            if owns_session and getattr(engine, "is_recording", False):
                try:
                    engine.stop_recording()
                except Exception:
                    pass
            if owns_session:
                engine.state = "IDLE"
                if not cancel_event.is_set():
                    engine._log_and_notify("녹화 시작 실패", e)
                    _restore_user_window("녹화 시작 실패 후 창 복원")
    finally:
        with _RECORD_START_STATE_LOCK:
            if getattr(engine, "_record_cancel_event", cancel_event) is cancel_event:
                engine._record_starting = False
                engine._record_cancel_event = None
        broadcast_state_update()

@app.post("/api/engine/toggle_record")
def toggle_record():
    with _RUN_START_LOCK:
        return _toggle_record_locked()


def _toggle_record_locked(scene_choice=None):
    """F8/녹화 버튼의 진입점. 녹화 중이 아니면 준비 시간을 센 뒤 시작하고, 녹화 중이면
    멈춰서 미리보기를 띄운다.

    예전에는 이 함수 전체가 `with open('debug_record.log','a')`로 감싸여 있었다. 개발 중
    붙여둔 추적용 스캐폴드인데, ① 로테이션이 없어 파일이 무한히 자라고 ② 마지막 except가
    스택 트레이스를 그 파일에만 적고 삼켜서, 녹화가 실패해도 사용자는 "F8을 눌렀는데
    아무 일도 안 난다"만 겪었다(H-2에서 고친 배경 감시와 같은 부류). 단순 추적 줄은
    버리고, 의미 있는 실패만 실행 로그로 보낸다."""
    global webview_window
    try:
        if webview_window is None:
            webview_window = getattr(sys.modules.get('backend.server'), 'webview_window', None)

        is_rec = getattr(engine, 'is_recording', False)
        agent_is_running = bool(agent_runtime is not None and agent_runtime.has_active_run())
        if not is_rec and (getattr(engine, 'is_running', False) or agent_is_running
                           or _ACTION_TEST_ACTIVE.is_set()):
            message = "매크로 실행 중에는 녹화를 시작할 수 없습니다. 먼저 실행을 정지하세요."
            broadcast_status(message)
            return {"status": "error", "reason": "macro_running", "message": message}
        if not is_rec and _agent_authoring_input_active():
            message = "AI 녹화가 진행 중입니다. 먼저 녹화를 종료하거나 취소하세요."
            broadcast_status(message)
            return {"status": "error", "reason": "recording_active", "message": message}
        if not is_rec and _coordinate_capture_active():
            message = "좌표·키 입력 캡처 중에는 화면 녹화를 시작할 수 없습니다. ESC로 캡처를 종료하세요."
            broadcast_status(message)
            return {"status": "error", "reason": "capture_active", "message": message}
        if not is_rec:
            auxiliary_conflict = _auxiliary_input_conflict()
            if auxiliary_conflict:
                reason, message = auxiliary_conflict
                broadcast_status(message)
                return {"status": "error", "reason": reason, "message": message}
        if getattr(engine, '_record_starting', False):
            # 카운트다운이 이미 돌고 있다. 이때는 is_recording이 아직 False라 가드가 없으면
            # F8/버튼을 또 누를 때마다 카운트다운 스레드가 겹쳐 쌓인다.
            return {"status": "starting"}
        if not is_rec:
            engine.state = "RECORDING"
            _scenes.choice = None
            if webview_window:
                try: _minimize_user_window()
                except Exception as e: engine._log_and_notify("녹화 시작 중 창 최소화 실패", e)
            # 준비 시간을 센 뒤 시작한다. 버튼을 누른 직후 대상 창으로 옮겨가는 동작이 첫
            # 스텝으로 잡히던 문제를 막고, 창 최소화가 끝날 시간도 같이 벌어준다.
            # 별도 스레드인 이유는 _begin_record_after_countdown의 주석 참고.
            import threading as _th
            cancel_event = _th.Event()
            cancel_event.scene_choice = scene_choice
            with _RECORD_START_STATE_LOCK:
                engine._record_cancel_event = cancel_event
                engine._record_starting = True
            _th.Thread(target=_begin_record_after_countdown, args=(cancel_event,), daemon=True).start()
            broadcast_state_update()
            return {"status": "starting"}
        else:
            engine.state = "IDLE"
            # 더 이상 여기서 액션을 확정하지 않는다 - 캡처된 이벤트는 대기 상태로 남고,
            # 프론트가 미리보기를 띄워 저장/폐기를 고르게 한다(engine.commit_recording).
            captured = engine.stop_recording()
            _restore_user_window("녹화 종료 후 창 복원")
            if captured or getattr(engine, "_pending_record_steps", None):
                broadcast_ui_command("open_record_preview")
        broadcast_state_update()
    except Exception as e:
        # 삼키기는 계속한다 - 이 함수는 키보드 훅 콜백에서도 불리므로 예외를 위로 던지면
        # 훅 자체가 망가진다. 다만 이제는 조용히 사라지지 않고 사용자에게 보인다.
        with _RECORD_START_STATE_LOCK:
            engine._record_starting = False
            cancel_event = getattr(engine, "_record_cancel_event", None)
            if cancel_event is not None:
                cancel_event.set()
            engine._record_cancel_event = None
        if not getattr(engine, 'is_recording', False):
            engine.state = "IDLE"
            _restore_user_window("녹화 전환 실패 후 창 복원")
        engine._log_and_notify("녹화 전환 중 오류", e)
        broadcast_state_update()
        return {"status": "error", "message": "녹화를 시작하거나 종료하지 못했습니다. 화면의 안내를 확인하세요."}
    return {"status": "recording" if getattr(engine, 'is_recording', False) else "stopped"}

# Opening an .ams delegates to script import on the same thread.
_RECORD_REVIEW_DOCUMENT_LOCK = threading.RLock()


def _record_review_document_change(*successful_statuses):
    """Serialize destination changes with commits. Listed statuses force a new review."""
    def decorate(handler):
        @wraps(handler)
        def update(*args, **kwargs):
            with _RECORD_REVIEW_DOCUMENT_LOCK:
                before = dict(getattr(engine, "actions", None) or {})
                result = handler(*args, **kwargs)
                if isinstance(result, dict) and result.get("status") in ("imported", "patched"):
                    _scenes.follow(engine.actions, before, other_file=any(getattr(arg, "filename", None) for arg in (*args, *kwargs.values())))
                if (isinstance(result, dict) and result.get("status") in successful_statuses
                        and getattr(engine, "_pending_record_review", None) is not None):
                    engine._pending_record_review = None
                return result
        return update
    return decorate


def _pending_record_review_id(owner):
    # The caller holds the document and recording event locks for the buffer and its ID.
    if not owner._pending_record_steps:
        return None
    cycles = owner.cycles

    def cycle_at(index):
        return cycles[index] if isinstance(index, int) and 0 <= index < len(cycles) else None

    advanced_cycle = cycle_at(owner.current_cycle_idx) if owner.should_place_new_action() else None
    simple_cycle = cycle_at(simple_mode.inspect_engine(owner)["cycle_index"])
    # Retain the cycle objects so replacing one at the same index changes the review ID.
    if owner._pending_record_review is not None:
        review_id, reviewed_advanced, reviewed_simple = owner._pending_record_review
        if reviewed_advanced is advanced_cycle and reviewed_simple is simple_cycle:
            return review_id
    review_id = uuid.uuid4().hex
    owner._pending_record_review = (review_id, advanced_cycle, simple_cycle)
    return review_id


def _record_review_conflict(owner, review_id=None, *, committing=False):
    if committing and _structural_edit_is_locked("/api/record/commit"):
        reason, message = _edit_lock_response()
    elif _recording_active_or_starting(include_agent_authoring=False):
        reason = "recording_active"
        message = "녹화 준비 또는 녹화 중에는 녹화를 검토할 수 없습니다. 먼저 녹화를 종료하세요."
    elif review_id is not None and review_id != _pending_record_review_id(owner):
        reason = "record_review_changed"
        message = "열린 매크로, 녹화 또는 액션을 추가할 곳이 변경됐습니다. 새 검토를 확인하세요."
    else:
        return None
    return JSONResponse(status_code=409, content={"status": "error", "reason": reason, "message": message})


def _visible_scene_window():
    import ctypes
    hwnd = _main_window_hwnd()
    return (hwnd and ctypes.windll.user32.IsWindowVisible(ctypes.c_void_p(hwnd))
            and not window_utils.is_minimized(hwnd) and window_utils.foreground_window() == hwnd)


def _scene_session(request):
    return (not app_closing and webview_window is not None and session_secret.enforced()
            and session_secret.matches(request.headers.get(session_secret.HEADER))
            and request.headers.get("origin") in LOCAL_ORIGINS
            and request.headers.get("origin") == "http://" + request.headers.get("host", "")
            and request.headers.get("sec-fetch-site", "same-origin") == "same-origin")


@app.post("/api/record/scenes")
def desktop_scenes(request: Request, body: dict):
    headers = {"Cache-Control": "no-store, private", "X-Content-Type-Options": "nosniff",
               "Cross-Origin-Resource-Policy": "same-origin"}
    if not _scene_session(request):
        return Response(status_code=403, headers=headers)
    try:
        from contextlib import nullcontext
        event_lock = engine._record_event_lock if body.get("review") and body.get("op") in ("check", "read", "info") else nullcontext()
        with _RECORD_REVIEW_DOCUMENT_LOCK, _RUN_START_LOCK, event_lock, _scenes.lock:
            result = _scene_command(body)
        if isinstance(result, bytes):
            return Response(result, media_type="application/octet-stream", headers=headers)
        return JSONResponse(result, headers=headers)
    except Exception:
        return JSONResponse({"status": "unavailable"}, headers=headers)


def _scene_command(body):
    op = body.get("op")
    if op == "page":
        return {"status": "ok", "page": recording_media.reset_viewers(fresh_page=True)}
    if op == "close":
        recording_media.viewer(body["ticket"], False)
        return {"status": "closed"}
    # Closing an existing preview must work even when editing has become locked.
    if op == "cancel":
        if _scenes.choice and _scenes.choice[0] == body.get("token"):
            _scenes.choice = None
        return {"status": "closed"}
    if op in ("read", "check", "info", "linked") and _any_macro_running():
        return {"status": "running"}
    if _structural_edit_is_locked("/api/record/scenes"):
        return {"status": "unavailable"}
    if op in ("choose", "identify", "start"):
        if (not _visible_scene_window() or engine.is_recording or getattr(engine, "_record_starting", False)
                or _agent_authoring_input_active() or engine.is_running or _coordinate_capture_active()
                or recording_media.preview_open()):
            return {"status": "unavailable"}
        layout = recording_media.displays()
        if op == "choose":
            nonce = recording_media.secrets.token_hex(24)
            _scenes.choice = (nonce, _main_window_hwnd(), time.monotonic() + 60, layout)
            return {"status": "ok", "token": nonce, "screens": [rect for _, _, rect in layout],
                    "video": bool(recording_video.approved_worker())}
        choice = _scenes.choice
        if (not choice or choice[0] != body.get("token") or choice[1] != _main_window_hwnd()
                or choice[2] < time.monotonic() or choice[3] != layout):
            return {"status": "expired"}
        if op == "identify":
            recording_media.identify(layout)
            return {"status": "identified"}
        _scenes.choice = None
        index = body["index"]
        if (type(index) is not int or not 0 <= index < len(layout)
                or body.get("kind") not in ("photo", "video") or body.get("confirm") is not True
                or body["kind"] == "video" and not recording_video.approved_worker()):
            return {"status": "unavailable"}
        if not _scenes.ensure(DATA_DIR).has_room():
            return {"status": "no_space"}
        return _toggle_record_locked((layout, index, body["kind"], _scenes.generation))
    if op == "list":
        store = _scenes.ensure(DATA_DIR)
        store.retry()
        return {"status": "ok", "clips": store.list(), "used": store.usage(), "limit": recording_media.TOTAL}
    if op == "delete":
        store = _scenes.ensure(DATA_DIR)
        keys = set(body["keys"])
        if not keys or keys - {item["key"] for item in store.list()}:
            raise ValueError
        store.delete(keys)
        if _scenes.pending and _scenes.pending[0] in keys:
            _scenes.pending = None
        _scenes.forget(keys)
        return {"status": "pending" if any(row["key"] in keys for row in store.list()) else "deleted"}
    if body.get("review"):
        if body["review"] != _pending_record_review_id(engine):
            return {"status": "expired"}
        link = _scenes.pending
    else:
        if body.get("seq") != _OPENED_SEQ[0]:
            return {"status": "expired"}
        if op == "linked":
            return {"status": "ok", "actions": [aid for aid in _scenes.links if aid in engine.actions],
                    "failed": _scenes.failed}
        aid = body.get("action")
        link = _scenes.links.get(aid) if aid in engine.actions else None
        if link and link[2] != recording_media.signature(engine.actions[aid]):
            link = [link[0], [], link[2]]
    if not link:
        return {"status": "failed" if _scenes.failed else "empty"}
    key, marks, _ = link
    info = _scenes.store.read(key)
    if op == "info":
        return {"status": "ok", "key": key, "marks": marks, "geometry": info.get("geometry", {}),
                **{k: info[k] for k in ("times", "breaks", "duration", "kind")}}
    if body.get("key") != key:
        return {"status": "expired"}
    if op == "check":
        if not body.get("page") or not recording_media.viewer(
                body.get("ticket"), True, page=body["page"], renew=True):
            return {"status": "expired"}
        return {"status": "ok"}
    if op == "read" and not engine.is_recording and not getattr(engine, "_record_starting", False):
        index = body["index"]
        if type(index) is not int or not 0 <= index < len(info["times"]):
            raise ValueError
        ticket = body["ticket"]
        if not isinstance(ticket, str) or len(ticket) != 32:
            raise ValueError
        data = _scenes.store.read(key, index)
        hwnd = _main_window_hwnd()
        if not hwnd or not body.get("page") or not recording_media.viewer(
                ticket, True, page=body["page"], hwnd=hwnd):
            return {"status": "expired"}
        return data
    raise ValueError


def _start_scenes(choice):
    overlay = engine._recording_overlay
    try:
        layout, index, kind, generation = choice
        with _scenes.lock:
            if app_closing or not overlay or generation != _scenes.generation or recording_media.preview_open():
                raise PermissionError
            capture = recording_video.Video if kind == "video" else recording_media.Photos
            current = capture(_scenes.store, layout, index, overlay)
            current.secret_on_clipboard = engine._clipboard_holds_secret
            engine._scene_capture = current
            current.resume()
    except Exception:
        _scenes.failed = True
        if overlay:
            overlay.set_prompt(native_text.tr("장면을 저장하지 못했습니다 · 동작 녹화 중 · F8 / F10"))


@app.get("/api/record/pending")
def get_pending_record():
    """녹화 종료 후 아직 확정하지 않은 이벤트 목록. 미리보기 모달이 읽는다.

    검토 화면이 묶어 보이고 위치판에 찍을 좌표·시각(get_pending_record_timeline)을 같은
    줄에 붙인다. 그건 보기 좋게 하는 값일 뿐이라, 거기서 실패해도 목록은 그대로 준다 -
    방금 녹화한 것을 확정할 수 없게 되는 것이 훨씬 나쁘다."""
    with _RECORD_REVIEW_DOCUMENT_LOCK, _RUN_START_LOCK, engine._record_event_lock:
        conflict = _record_review_conflict(engine)
        if conflict is not None:
            return conflict
        review_id = _pending_record_review_id(engine)
        events = engine.get_pending_record_events()
        try:
            extra = {item.get("index"): item for item in engine.get_pending_record_timeline()}
            for event in events:
                for key, value in (extra.get(event.get("index")) or {}).items():
                    event.setdefault(key, value)
        except Exception as e:
            engine._log_and_notify("녹화 검토용 위치·시간 정리 실패 (목록은 그대로 표시합니다)", e)
        # 위치와 입력 정보는 같은 녹화의 대기 버퍼를 읽는 동안 함께 가져온다.
        countdown_sec = getattr(engine, "record_countdown_sec", 3)
        input_context = engine.get_pending_record_input_context()
        keyboard_layout = input_context["keyboard_layout"]
        ime_start = input_context["ime_hangul"]

    screen = None
    try:
        from backend.screen_capture import virtual_screen_rect
        rect = virtual_screen_rect()
        if rect:
            screen = {"x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3]}
    except Exception:
        screen = None
    return {"review_id": review_id, "events": events, "screen": screen,
            "countdown_sec": countdown_sec, "keyboard_layout": keyboard_layout,
            "ime_hangul": ime_start if isinstance(ime_start, bool) else None}


class RecordReviewRequest(BaseModel):
    review_id: Optional[str] = None


class RecordCommitRequest(RecordReviewRequest):
    keep_scenes: bool = False
    drop_indices: Optional[List[int]] = None   # 미리보기에서 제외한 이벤트들


@app.post("/api/record/commit")
def commit_record(req: RecordCommitRequest = RecordCommitRequest()):
    with _RECORD_REVIEW_DOCUMENT_LOCK:
        with _RUN_START_LOCK, engine._record_event_lock:
            conflict = _record_review_conflict(engine, req.review_id, committing=True)
            if conflict is not None:
                return conflict
            before = _capture_snapshot()
            steps = engine._pending_record_steps
            kept = engine._pending_record_steps_after_exclusion(req.drop_indices)
            aid = engine.commit_recording(req.drop_indices or [])
            _scenes.commit(steps, kept, engine.actions, [aid] if aid else [], req.keep_scenes and req.review_id)
            if aid:
                save_snapshot(before)
        # State publication settles undo against the same document that received the action.
        broadcast_state_update()
    return {"status": "committed" if aid else "empty", "action_id": aid}


class SimpleStepRequest(BaseModel):
    step_index: int


class SimpleMoveRequest(BaseModel):
    from_index: int
    to_index: int


class SimpleWaitRequest(BaseModel):
    step_index: int
    interval: float
    interval_unit: str = "s"


class SimpleTriggerRequest(BaseModel):
    condition_index: Optional[int] = None
    sequence_index: Optional[int] = None


@app.post("/api/simple/prepare")
@_record_review_document_change()
def prepare_simple_mode():
    before = _capture_snapshot()
    was_clean = not engine.is_dirty()
    result = simple_mode.prepare_flow(engine)
    if not result.get("compatible"):
        return JSONResponse(status_code=409, content={
            "status": "incompatible", "message": "간단 모드에서 안전하게 편집할 수 없는 구조입니다.",
            **result,
        })
    if result.get("changed"):
        save_snapshot(before)
        # 간단 모드로 들어가며 Ornel이 스스로 채운 실행 순서는 사용자의 편집이 아니다 - 예전엔 빈 새 매크로에서 간단 모드로
        # 바꾸기만 해도 닫을 때 '저장하지 않은 변경사항이 있습니다'를 물었다(2026-11-07 실제 화면). 다시 들어가면 또 채운다.
        if was_clean:
            engine.mark_saved()
        broadcast_status("간단 실행 순서를 준비했습니다.")
    broadcast_state_update()
    return {"status": "ready", **result}


@app.post("/api/simple/record/commit")
def commit_simple_recording(req: RecordCommitRequest = RecordCommitRequest()):
    with _RECORD_REVIEW_DOCUMENT_LOCK:
        with _RUN_START_LOCK, engine._record_event_lock:
            conflict = _record_review_conflict(engine, req.review_id, committing=True)
            if conflict is not None:
                return conflict
            before = _capture_snapshot()
            steps = engine._pending_record_steps
            kept = engine._pending_record_steps_after_exclusion(req.drop_indices)
            ids = []
            result = simple_mode.commit_recording(engine, req.drop_indices or [], committed_ids=ids)
            if result is None:
                return JSONResponse(status_code=409, content={
                    "status": "incompatible", "message": "고급 실행 구조에는 간단 녹화를 추가할 수 없습니다.",
                })
            _scenes.commit(steps, kept, engine.actions, ids, req.keep_scenes and req.review_id)
            if result.get("action_id"):
                save_snapshot(before)
        if result.get("action_id"):
            broadcast_status("녹화한 동작을 간단 실행 순서에 추가했습니다.")
        broadcast_state_update()
    return {"status": "committed" if result.get("action_id") else "empty", **result}


@app.post("/api/simple/step/duplicate")
def duplicate_simple_step(req: SimpleStepRequest):
    before = _capture_snapshot()
    result = simple_mode.duplicate_step(engine, req.step_index)
    if result is None:
        return {"status": "error", "message": "복제할 동작을 찾지 못했거나 간단 모드에서 편집할 수 없습니다."}
    _scenes.share(result["source_id"], result["action_id"], engine.actions[result["action_id"]])
    save_snapshot(before)
    broadcast_status("동작을 복제했습니다.")
    broadcast_state_update()
    return {"status": "duplicated", **result}


@app.post("/api/simple/step/remove")
def remove_simple_step(req: SimpleStepRequest):
    before = _capture_snapshot()
    result = simple_mode.remove_step(engine, req.step_index)
    if result is None:
        return {"status": "error", "message": "삭제할 동작을 찾지 못했거나 간단 모드에서 편집할 수 없습니다."}
    save_snapshot(before)
    broadcast_status("간단 실행 순서에서 동작을 삭제했습니다.")
    broadcast_state_update()
    return {"status": "removed", **result}


@app.post("/api/simple/step/move")
def move_simple_step(req: SimpleMoveRequest):
    before = _capture_snapshot()
    result = simple_mode.move_visible_step(engine, req.from_index, req.to_index)
    if result is None:
        return {"status": "error", "message": "동작 순서를 변경하지 못했습니다."}
    save_snapshot(before)
    broadcast_state_update()
    return {"status": "moved", **result}


@app.post("/api/simple/step/wait")
def update_simple_step_wait(req: SimpleWaitRequest):
    before = _capture_snapshot()
    result = simple_mode.update_wait(engine, req.step_index, req.interval, req.interval_unit)
    if result is None:
        return {"status": "error", "message": "대기 시간을 변경하지 못했습니다."}
    save_snapshot(before)
    broadcast_state_update()
    return {"status": "updated", **result}


@app.post("/api/simple/trigger/add")
@_record_review_document_change()
def add_simple_trigger(req: SimpleTriggerRequest):
    if req.condition_index is None:
        return {"status": "error", "message": "조건을 선택하세요."}
    before = _capture_snapshot()
    result = simple_mode.add_trigger(engine, req.condition_index)
    if result is None:
        return {"status": "error", "message": "실행 전 대기 조건을 추가하지 못했습니다."}
    save_snapshot(before)
    broadcast_status("실행 전 대기 조건을 추가했습니다.")
    broadcast_state_update()
    return {"status": "added", **result}


@app.post("/api/simple/trigger/remove")
def remove_simple_trigger(req: SimpleTriggerRequest):
    if req.sequence_index is None:
        return {"status": "error", "message": "삭제할 조건을 선택하세요."}
    before = _capture_snapshot()
    result = simple_mode.remove_trigger(engine, req.sequence_index)
    if result is None:
        return {"status": "error", "message": "실행 전 대기 조건을 삭제하지 못했습니다."}
    save_snapshot(before)
    broadcast_status("실행 전 대기 조건을 삭제했습니다.")
    broadcast_state_update()
    return {"status": "removed", **result}

@app.post("/api/record/discard")
def discard_record(req: RecordReviewRequest = RecordReviewRequest()):
    with _RECORD_REVIEW_DOCUMENT_LOCK:
        with _RUN_START_LOCK, engine._record_event_lock:
            conflict = _record_review_conflict(engine, req.review_id)
            if conflict is not None:
                return conflict
            n = engine.discard_recording()
            _scenes.commit([], [], {}, [], False)
        broadcast_state_update()
    return {"status": "discarded", "dropped": n}

class RecordSettingsRequest(BaseModel):
    countdown_sec: Optional[int] = None
    capture_key_up: Optional[bool] = None      # True면 키 누름/뗌을 따로 기록(조합키 원형)
    capture_mouse_move: Optional[bool] = None  # 버튼 없이 움직인 마우스 이동도 기록

@app.post("/api/record/settings")
def set_record_settings(req: RecordSettingsRequest):
    if req.countdown_sec is not None:
        engine.record_countdown_sec = max(0, min(10, int(req.countdown_sec)))
    if req.capture_key_up is not None:
        engine.record_capture_key_up = bool(req.capture_key_up)
    if req.capture_mouse_move is not None:
        engine.record_capture_mouse_move = bool(req.capture_mouse_move)
    broadcast_state_update()
    return {"status": "ok",
            "countdown_sec": getattr(engine, "record_countdown_sec", 3),
            "capture_key_up": getattr(engine, "record_capture_key_up", False),
            "capture_mouse_move": getattr(engine, "record_capture_mouse_move", False)}

class ActionDuplicateRequest(BaseModel):
    action_id: str


class CycleIndexRequest(BaseModel):
    cycle_index: int


@app.post("/api/action/duplicate")
def duplicate_action(req: ActionDuplicateRequest):
    """액션을 액션 풀에 하나 복사한다. 비슷한 액션 여러 개를 만들려고 매번 다시 캡처하지
    않아도 되게 하는 용도. 사이클에는 붙이지 않는다 - 어디에 넣을지는 사용자가 정한다."""
    src = engine.actions.get(req.action_id)
    if not src:
        return {"status": "error", "message": "액션을 찾을 수 없습니다."}
    save_snapshot()
    new = copy.deepcopy(src)
    new_id = str(uuid.uuid4())
    new["id"] = new_id
    existing = {a.get("name") for a in engine.actions.values()}
    new["name"] = make_copy_name(src.get("name") or "액션", existing)
    engine.actions[new_id] = new
    _scenes.share(req.action_id, new_id, new)
    # 이름을 엔진의 캐시를 거치지 않고 직접 넣었으므로 캐시를 무효화한다
    # (액션 개수가 바뀌어 자동으로 self-heal 되지만 명시적으로 맞춰둔다).
    engine.invalidate_action_name_cache()
    # 원본 바로 뒤에 꽂아 목록에서 나란히 보이게 한다(맨 끝에 붙으면 찾아 헤매게 된다).
    try:
        engine.action_order.insert(engine.action_order.index(req.action_id) + 1, new_id)
    except ValueError:
        engine.action_order.append(new_id)
    broadcast_status(f"액션을 복제했습니다: {new['name']}")
    broadcast_state_update()
    return {"status": "duplicated", "action_id": new_id, "name": new["name"]}

@app.post("/api/cycle/duplicate")
@_record_review_document_change()
def duplicate_cycle(req: CycleIndexRequest):
    """사이클을 통째로 복사한다. 스텝은 **같은 액션을 계속 가리킨다**(액션까지 복사하지
    않는다) - 액션 풀은 공유 자원이고, 액션도 같이 늘리면 풀이 순식간에 지저분해진다.
    복사된 사이클은 전체 실행 시퀀스에 자동으로 들어가지 않는다(사이클 요약 표에
    "⚠ 미배치"로 뜬다) - 어디에 끼울지는 사용자가 정할 몫이다."""
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    save_snapshot()
    new = copy.deepcopy(engine.cycles[req.cycle_index])
    base = new.get("name") or f"사이클 {req.cycle_index + 1}"
    new["name"] = make_copy_name(base, {c.get("name") for c in engine.cycles})
    engine.cycles.append(new)
    engine.current_cycle_idx = len(engine.cycles) - 1
    broadcast_status(f"사이클을 복제했습니다: {new['name']}")
    broadcast_state_update()
    return {"status": "duplicated", "index": len(engine.cycles) - 1, "name": new["name"]}

class ActionReorderRequest(BaseModel):
    from_index: int
    to_index: int

@app.post("/api/action/reorder")
def reorder_action(req: ActionReorderRequest):
    """액션 풀의 표시 순서(action_order)를 바꾼다. 사이클 목록은 예전부터 드래그로 정렬할 수
    있었는데 풀 목록만 안 됐다 - action_order 필드는 있었지만 사용자가 바꿀 방법이 없었다.
    실행 순서와는 무관하다(실행 순서는 사이클/전체 실행 시퀀스가 정한다)."""
    order = engine.action_order
    if not (0 <= req.from_index < len(order) and 0 <= req.to_index < len(order)):
        return {"status": "error", "message": "잘못된 인덱스"}
    save_snapshot()
    order.insert(req.to_index, order.pop(req.from_index))
    broadcast_state_update()
    return {"status": "reordered"}

def _blank_cycle():
    return {
        "name": "사이클 1",
        "actions": [],
        "loop_mode": "once",
        "loop_count": 1,
        "loop_duration": 1.0,
        "loop_duration_unit": "초",
        "interval_type": "uniform",
        "intervals": [{"min": 1.0, "max": 1.0, "unit": "초", "raw": "1.0"}],
        "window_binding": {"enabled": False, "title_pattern": "", "process_name": "",
                           "align_enabled": False, "align_x": 0, "align_y": 0,
                           "align_width": 1280, "align_height": 720}
    }


@app.post("/api/engine/clear_all")
@_record_review_document_change()
def clear_all():
    """매크로 전체 삭제. 화면에서는 탭별 전체 삭제(clear_scope)로 바뀌었고, 예전 API로 남긴다."""
    save_snapshot()
    engine.cycles = [_blank_cycle()]
    engine.current_cycle_idx = 0
    engine.conditions = []
    engine.actions = {}
    engine.action_order = []
    broadcast_status("모든 액션이 삭제되었습니다")
    broadcast_state_update()
    return {"status": "cleared"}

@app.post("/api/engine/new")
@_record_review_document_change("new")
def new_macro():
    """📄 새 매크로 - 빈 매크로로 시작한다(테스터 점검 H1). 예전엔 이 길이 없어 예제를 연 채 만들기 시작하면
    연습 작업이 예제 파일 안에 쌓였다. 지금 내용은 실행 취소로 되돌릴 수 있다. 저장 여부는 화면이 먼저 묻는다.
    (탭별 전체 삭제 clear_scope와 같은 편집이라 같은 문을 쓴다.)"""
    if getattr(engine, "is_running", False):
        return {"status": "error", "message": "매크로가 실행 중입니다. 끝난 뒤 다시 눌러 주세요."}
    save_snapshot()
    engine._restore_macro_data(MacroEngine().macro_data_dict())
    # 켤 때의 빈 매크로와 같은 기본값(한 번만 돈다) - 예전엔 📄 새 매크로만 엔진 기본값(끝없이 반복)이라, 처음 만든
    # 매크로가 멈추는 법을 모르는 사람 앞에서 끝없이 돌 수 있었다(2026-11-07, _apply_new_macro_defaults 주석의 바로 그 사고).
    _apply_new_macro_defaults(engine)
    engine.invalidate_action_name_cache()
    engine.mark_saved()              # 빈 새 매크로에는 저장할 것이 없다
    _remember_opened_file(None)
    engine.last_failure = None       # 앞 매크로의 실패다(_drop_failure_of_other_macro는 이름이 둘 다 비면 같은 매크로로 본다)
    _count_opened()
    broadcast_status("📄 새 매크로를 열었습니다. 저장할 때 이름을 정합니다.")
    broadcast_state_update()
    return {"status": "new"}


class ClearScopeRequest(BaseModel):
    scope: str


@app.post("/api/engine/clear_scope")
@_record_review_document_change()
def clear_scope(req: ClearScopeRequest):
    """🗑 전체 삭제 - **그 탭이 다루는 것만** 지운다.

    하나씩 지울 때와 같은 정리 함수를 쓴다. 통째로 비우면(예: actions = {}) 사이클 스텝·트리거가
    없는 것을 가리킨 채 남는다. 실행 취소는 그 탭의 기록에 한 번으로 남는다."""
    scope = req.scope
    if scope == "action":
        count = len(engine.actions)
        if not count:
            return {"status": "empty", "message": "삭제할 액션이 없습니다."}
        if refusal := _custom_order_refusal(_steps_without_actions(engine.actions)):
            return refusal
        save_snapshot()
        for aid in list(engine.actions):
            _delete_action_everywhere(aid)
        message = f"액션 {count}개를 모두 삭제했습니다"
    elif scope == "cycle":
        count = len(engine.cycles)
        blank = _blank_cycle()
        if count == 1 and not engine.cycles[0].get("actions") and engine.cycles[0].get("name") == blank["name"]:
            return {"status": "empty", "message": "삭제할 사이클 내용이 없습니다."}
        save_snapshot()
        while len(engine.cycles) > 1:
            _delete_cycle_at(len(engine.cycles) - 1)
        # 마지막 하나는 지우지 않고 비운다 - 사이클이 0개면 캡처한 액션을 붙일 곳이 없다.
        engine.cycles[0] = blank
        engine.current_cycle_idx = 0
        message = f"사이클 {count}개를 모두 삭제하고 빈 '사이클 1'만 남겼습니다"
    elif scope == "condition":
        conditions = len(engine.conditions)
        variables = len(getattr(engine, "variables", {}) or {})
        if not conditions and not variables:
            return {"status": "empty", "message": "삭제할 조건·변수가 없습니다."}
        if refusal := _custom_order_refusal(_steps_without_conditions(range(conditions))):
            return refusal
        save_snapshot()
        for index in range(len(engine.conditions) - 1, -1, -1):
            _delete_condition_at(index)
        engine.variables = {}
        engine.variable_initial = {}
        message = f"조건 {conditions}개와 변수 {variables}개를 모두 삭제했습니다"
    elif scope == "global":
        count = len(getattr(engine, "global_sequence", []) or [])
        if not count and not getattr(engine, "global_cycles", []):
            return {"status": "empty", "message": "실행 순서가 이미 비어 있습니다."}
        save_snapshot()
        engine.global_sequence = []
        # 옛 형식 목록도 비운다 - 남겨 두면 불러올 때 시퀀스로 되살아난다(macro_core의 마이그레이션).
        engine.global_cycles = []
        engine.global_cycle_order = ""
        message = f"실행 순서 {count}개 항목을 모두 삭제했습니다(반복 설정은 그대로)"
    else:
        return {"status": "error", "message": f"알 수 없는 탭입니다: {scope}"}
    engine.invalidate_action_name_cache()
    broadcast_status(message)
    broadcast_state_update()
    return {"status": "cleared", "scope": scope, "message": message}

# --- Undo / Redo ---

class UndoRequest(BaseModel):
    # 어느 탭의 기록인가. 비우면 가장 최근 편집의 탭(예전 API와 같은 느낌).
    scope: Optional[str] = None
    # 그 뒤에 다른 탭이 같은 자리를 바꿨어도 되돌린다(사용자가 확인한 뒤에만).
    force: bool = False


@_record_review_document_change("undone", "redone")
def _undo_or_redo(req, backwards):
    req = req or UndoRequest()
    with _UNDO_LOCK:
        _settle_loose_undo_locked()
        scope = req.scope or undo_history.latest_scope("undo" if backwards else "redo")
        if scope is None:
            return {"status": "nothing_to_undo" if backwards else "nothing_to_redo"}
        if scope not in UNDO_SCOPES:
            return {"status": "error", "message": f"알 수 없는 탭입니다: {scope}"}
        mover = undo_history.undo if backwards else undo_history.redo
        result = mover(scope, _capture_snapshot(), force=req.force)
        if result["status"] == "ok":
            was, opened = engine.actions, _scenes.generation
            _scenes.note(was)
            _restore_snapshot(result["state"])
            # 다른 매크로가 열렸으면 연결이 모두 비었으니 모습이 그대로인 녹화도 다시 이어야 한다.
            _scenes.sync_undo(engine.actions, backwards, was if opened == _scenes.generation else None)
    label = UNDO_SCOPE_LABELS.get(scope, scope)
    verb = "실행 취소" if backwards else "다시 실행"
    if result["status"] == "nothing":
        return {"status": "nothing_to_undo" if backwards else "nothing_to_redo", "scope": scope}
    if result["status"] == "conflict":
        later = [UNDO_SCOPE_LABELS.get(s, s) for s in result["later_scopes"]]
        where = f"{'·'.join(later)} 탭에서" if later else "다른 곳(홈·스크립트·AI 등)에서"
        if result.get("reason") == "orphan":
            # 같은 칸을 겹쳐 고친 것이 아니라, **나중에 그것을 쓰기 시작한** 경우다.
            # 위 문구("같은 부분을 바꿨습니다")를 그대로 쓰면 무슨 말인지 알 수 없다.
            개수 = len(result.get("orphans") or [])
            return {"status": "conflict", "scope": scope,
                    "later_scopes": result["later_scopes"], "reason": "orphan",
                    "message": (
                        f"{verb}하면 삭제되는 액션을 사이클 {개수}곳에서 사용하고 있습니다"
                        f"({where} 추가했습니다). 계속하면 사이클에 '실행 안 됨'으로 표시되고 실행할 때 건너뜁니다. "
                        f"왼쪽 '세부 편집'의 사이클 관리 탭에서 해당 액션을 제외하세요.")}
        if result.get("reason") == "condition_orphan":
            # 조건은 번호로 가리키므로 "사라지는 조건을 쓰는 곳"을 센다(트리거·성공 확인·감시).
            개수 = len(result.get("orphans") or [])
            return {"status": "conflict", "scope": scope,
                    "later_scopes": result["later_scopes"], "reason": "condition_orphan",
                    "message": (
                        f"{verb}하면 삭제되는 조건을 트리거·성공 확인·감시 {개수}곳에서 사용하고 있습니다"
                        f"({where} 추가했습니다). 먼저 트리거를 제외하거나 다른 조건으로 변경하세요.")}
        if result.get("reason") == "cycle_orphan":
            개수 = len(result.get("orphans") or [])
            return {"status": "conflict", "scope": scope,
                    "later_scopes": result["later_scopes"], "reason": "cycle_orphan",
                    "message": (
                        f"{verb}하면 삭제되는 사이클을 전체 실행 순서의 {개수}곳에서 사용하고 있습니다"
                        f"({where} 추가했습니다). 먼저 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 사이클을 제외하세요.")}
        return {"status": "conflict", "scope": scope, "later_scopes": result["later_scopes"],
                "message": (f"이 편집 뒤에 {where} 같은 부분을 변경했습니다. "
                            f"그래도 {verb}하면 그 변경 중 겹치는 부분도 함께 되돌립니다.")}
    if result["status"] != "ok":
        return result
    broadcast_status(f"{verb}됨 ({label})")
    broadcast_state_update()
    return {"status": "undone" if backwards else "redone", "scope": scope,
            "forced_fields": result.get("forced_fields", [])}


@app.post("/api/engine/undo")
def undo_action(req: Optional[UndoRequest] = None):
    return _undo_or_redo(req, backwards=True)

@app.post("/api/engine/redo")
def redo_action(req: Optional[UndoRequest] = None):
    return _undo_or_redo(req, backwards=False)

# --- Cycle Management ---

class CycleAddRequest(BaseModel):
    # 블록 모드에서 지운 사이클을 Ctrl+Z로 되살릴 때, cycle/delete가 돌려준 사이클('창 안에서'·반복 간 대기 등).
    restore: Optional[Dict[str, Any]] = None


@app.post("/api/cycle/add")
@_record_review_document_change()
def add_cycle(req: Optional[CycleAddRequest] = None):
    save_snapshot()
    new_cycle = {
        "name": _next_cycle_name(),
        "actions": [],
        "loop_mode": "once",
        "loop_count": 1,
        "loop_duration": 1.0,
        "loop_duration_unit": "초",
        "interval_type": "uniform",
        "intervals": [{"min": 1.0, "max": 1.0, "unit": "초", "raw": "1.0"}],
        "window_binding": {"enabled": False, "title_pattern": "", "process_name": "",
                           "align_enabled": False, "align_x": 0, "align_y": 0,
                           "align_width": 1280, "align_height": 720}
    }
    if req is not None and req.restore:
        new_cycle = {**req.restore, "name": new_cycle["name"], "actions": []}
    engine.cycles.append(new_cycle)
    engine.current_cycle_idx = len(engine.cycles) - 1
    broadcast_status(f"새 사이클 추가됨: {new_cycle['name']}")
    broadcast_state_update()
    return {"status": "added", "index": len(engine.cycles) - 1}


def _shift_cycle_reference(value, removed):
    """Return (recognized, shifted); shifted=None means the referenced cycle was removed."""
    if isinstance(value, bool):
        return False, value
    if isinstance(value, int):
        index = value
        as_text = False
    elif isinstance(value, str):
        try:
            index = int(value.strip())
        except ValueError:
            return False, value
        as_text = True
    else:
        return False, value
    if index == removed:
        return True, None
    shifted = index - 1 if index > removed else index
    return True, str(shifted) if as_text else shifted


def _reindex_cycle_order_string(value, removed):
    """Reindex a one-based `1-3-2` change-order string after deleting a cycle."""
    if not isinstance(value, str):
        return value, False, 0
    kept = []
    changed = False
    valid_count = 0
    for raw in value.split("-"):
        token = raw.strip()
        if not token:
            continue
        try:
            one_based = int(token)
        except ValueError:
            kept.append(token)
            continue
        index = one_based - 1
        if index == removed:
            changed = True
            continue
        if index > removed:
            one_based -= 1
            changed = True
        kept.append(str(one_based))
        if one_based > 0:
            valid_count += 1
    return "-".join(kept), changed, valid_count


def _reindex_trigger_cycle_references(config, removed):
    """Keep direct and chained cycle targets stable after a cycle-list deletion."""
    if not isinstance(config, dict):
        return

    if config.get("target_type") == "cycle":
        recognized, shifted = _shift_cycle_reference(config.get("target_index", 0), removed)
        if recognized and shifted is None:
            config["target_type"] = "none"
            config["target_index"] = 0
        elif recognized:
            config["target_index"] = shifted

    for key in ("sequence_tasks", "nd_sequence_tasks"):
        tasks = config.get(key)
        if not isinstance(tasks, list):
            continue
        kept = []
        for task in tasks:
            if not isinstance(task, dict) or task.get("target_type") != "cycle":
                kept.append(task)
                continue
            recognized, shifted = _shift_cycle_reference(task.get("target_id"), removed)
            if recognized and shifted is None:
                continue
            if recognized:
                task["target_id"] = shifted
            kept.append(task)
        config[key] = kept

    if "new_order" in config:
        order, changed, valid_count = _reindex_cycle_order_string(
            config.get("new_order"), removed)
        config["new_order"] = order
        if changed and valid_count == 0:
            if config.get("after_trigger") == "change_order":
                config["after_trigger"] = "resume"
            if config.get("not_detected_action") == "change_order":
                config["not_detected_action"] = "skip"


def _remove_trigger_action_references(config, removed_action_id):
    """Clear trigger targets that point at an action being deleted."""
    if not isinstance(config, dict):
        return
    if (config.get("target_type") == "action"
            and config.get("action_id") == removed_action_id):
        config["target_type"] = "none"
        config.pop("action_id", None)

    for key in ("sequence_tasks", "nd_sequence_tasks"):
        tasks = config.get(key)
        if not isinstance(tasks, list):
            continue
        config[key] = [
            task for task in tasks
            if not (isinstance(task, dict)
                    and task.get("target_type") == "action"
                    and task.get("target_id") == removed_action_id)
        ]


@app.post("/api/cycle/delete")
@_record_review_document_change()
def delete_cycle(req: CycleIndexRequest):
    if len(engine.cycles) <= 1:
        return {"status": "error", "message": "최소 1개의 사이클이 필요합니다"}
    if 0 <= req.cycle_index < len(engine.cycles):
        save_snapshot()
        gone = {key: value for key, value in engine.cycles[req.cycle_index].items() if key != "actions"}
        name = _delete_cycle_at(req.cycle_index)
        broadcast_status(f"사이클 삭제됨: {name}")
        broadcast_state_update()
        return {"status": "deleted", "cycle": gone}
    return {"status": "error", "message": "잘못된 인덱스"}


def _delete_cycle_at(cycle_index):
    """사이클 하나를 지우고, 그 사이클을 번호로 가리키던 곳(전체 실행 순서·트리거)을 맞춘다.
    사이클 탭의 🗑 삭제와 🗑 전체 삭제가 같이 쓴다 - 둘이 따로 정리하면 언젠가 어긋난다."""
    name = engine.cycles[cycle_index].get("name") or f"사이클 {cycle_index + 1}"
    engine.cycles.pop(cycle_index)
    if engine.current_cycle_idx > cycle_index:
        # Keep the same logical cycle selected when an earlier sibling is removed.
        # Otherwise its index now points at the following cycle, so captures and newly
        # added actions unexpectedly land in a different cycle.
        engine.current_cycle_idx -= 1
    elif engine.current_cycle_idx >= len(engine.cycles):
        engine.current_cycle_idx = len(engine.cycles) - 1
        
    # Update references in global_cycles
    new_global_cycles = []
    for gc in getattr(engine, "global_cycles", []):
        if gc["cycle_index"] == cycle_index:
            continue
        if gc["cycle_index"] > cycle_index:
            gc["cycle_index"] -= 1
        new_global_cycles.append(gc)
    engine.global_cycles = new_global_cycles
    engine.global_cycle_order = "-".join([str(gc["cycle_index"] + 1) for gc in engine.global_cycles])

    # Same re-indexing for global_sequence - this is the list _macro_loop actually
    # executes, so stale indices here would make the macro run the wrong cycles.
    new_sequence = []
    for item in getattr(engine, "global_sequence", []):
        if item.get("type") == "cycle":
            ci = item.get("cycle_index", 0)
            if ci == cycle_index:
                continue  # drop sequence entries pointing at the deleted cycle
            if ci > cycle_index:
                item["cycle_index"] = ci - 1
        elif item.get("type") == "trigger":
            _reindex_trigger_cycle_references(item, cycle_index)
        new_sequence.append(item)
    engine.global_sequence = new_sequence

    for cycle in engine.cycles:
        for step in cycle.get("actions", []):
            if isinstance(step, dict) and step.get("type") == "trigger":
                _reindex_trigger_cycle_references(step, cycle_index)
    for monitor in getattr(engine, "global_monitors", []):
        _reindex_trigger_cycle_references(monitor, cycle_index)
    return name

# --- 홈 한 목록에서 고치기(구조 정리 B 2단계, 2026-11-15) ---------------------------------
# 목록의 테두리 하나 = 사이클 하나. '사이클 나누기'는 사이클을 둘로, '위 사이클과 합치기'는 두 사이클을 하나로,
# '옆 사이클로 옮기기'는 스텝을 이웃 사이클로 보낸다. 저장 모양은 그대로다 - 새 개념을 만들지 않고 있는 사이클을 고친다.
# 실행 순서가 바뀌면 안 되는 일(나누기·합치기)은 **앞뒤가 같은 순서로 도는 경우에만** 해 준다. 아니면 까닭을 말하고 거절한다.

def _plain_run_item(item):
    """전체 실행 줄이 '한 번 실행 · 대기 없음 · 변수 조작 없음'인가(합쳐도 도는 모양이 안 바뀌는 줄)."""
    if item.get("loop_mode", "once") != "once":
        return False
    mode = item.get("interval_mode", "fixed")
    if mode == "fixed":
        try:
            if float(item.get("interval", 0.0) or 0.0) != 0.0:
                return False
        except (TypeError, ValueError):
            return False
    elif mode == "random":
        try:
            if float(item.get("interval_min", 0.0) or 0.0) != 0.0 or float(item.get("interval_max", 0.0) or 0.0) != 0.0:
                return False
        except (TypeError, ValueError):
            return False
    else:
        return False
    return not str(item.get("var_edit_name") or "").strip()


def _cycle_runs_once_in_order(cycle):
    return cycle.get("loop_mode", "once") == "once" and not str(cycle.get("action_order_str") or "").strip()


def _binding_key(cycle):
    wb = cycle.get("window_binding") or {}
    if not wb.get("enabled"):
        return None
    return (str(wb.get("title_pattern") or ""), str(wb.get("process_name") or ""), bool(wb.get("align_enabled")),
            wb.get("align_x"), wb.get("align_y"), wb.get("align_width"), wb.get("align_height"))


def _sequence_positions_of_cycle(cycle_index):
    """실행 흐름(global_sequence)에서 이 사이클을 돌리는 줄의 자리들."""
    return [i for i, item in enumerate(engine.global_sequence)
            if isinstance(item, dict) and item.get("type", "cycle") == "cycle" and item.get("cycle_index", 0) == cycle_index]


def _cycle_is_called_by_trigger(cycle_index):
    """트리거·감시가 이 사이클을 따로 실행하는가(먼저 실행 대상·작업 목록)."""
    def calls(config):
        if not isinstance(config, dict):
            return False
        if config.get("target_type") == "cycle" and config.get("target_index", 0) == cycle_index:
            return True
        for key in ("sequence_tasks", "nd_sequence_tasks"):
            for task in config.get(key) or []:
                if isinstance(task, dict) and task.get("target_type") == "cycle" and str(task.get("target_id")) == str(cycle_index):
                    return True
        return False
    for item in engine.global_sequence:
        if isinstance(item, dict) and item.get("type") == "trigger" and calls(item):
            return True
    for cycle in engine.cycles:
        for step in cycle.get("actions", []):
            if isinstance(step, dict) and step.get("type") == "trigger" and calls(step):
                return True
    return any(calls(m) for m in getattr(engine, "global_monitors", []))


def _rebalance_step_markers(steps):
    """나눈 조각에서 짝 잃은 구조 표시를 맞춘다: 끝이 없는 트리거·녹화 묶음에는 끝을 붙이고, 시작 없는 끝은 뺀다.
    구조 표시는 실행과 무관하다(엔진은 건너뛴다) - 블록 화면·스크립트가 짝을 기대할 뿐이다."""
    out, open_triggers, open_groups = [], [], 0
    for step in steps:
        kind = _step_kind(step)
        if kind == "trigger":
            open_triggers.append(len(out))
        elif kind == "trigger_end":
            if not open_triggers:
                continue
            open_triggers.pop()
        elif kind == "record_group_start":
            open_groups += 1
        elif kind == "record_group_end":
            if open_groups == 0:
                continue
            open_groups -= 1
        out.append(step)
    # 끝이 없는 트리거는 바로 뒤에 끝을 붙인다(뒤에서부터 넣어야 앞 자리가 안 밀린다)
    for at in reversed(open_triggers):
        out.insert(at + 1, {"type": "trigger_end"})
    out.extend({"type": "record_group_end"} for _ in range(open_groups))
    return _drop_empty_record_groups(out)


def _drop_empty_record_groups(steps):
    """속이 빈 녹화 묶음(시작 바로 뒤에 그 끝)을 뺀다 - 묶음 바로 뒤에서 나누거나 묶음의 마지막 줄을 옮기면 빈 테두리만 남았다.
    짝이 맞는 목록을 받는다(맞지 않는 끝은 건드리지 않는다). 트리거는 그 자체가 보이는 줄이라 빈 트리거 짝은 그대로 둔다."""
    out = []
    for step in steps:
        if _step_kind(step) == "record_group_end" and out and _step_kind(out[-1]) == "record_group_start":
            out.pop()
            continue
        out.append(step)
    return out


def _open_record_groups(steps):
    """steps 끝에서 아직 닫히지 않은 녹화 묶음 시작들(바깥 것부터)."""
    stack = []
    for step in steps:
        kind = _step_kind(step)
        if kind == "record_group_start":
            stack.append(step)
        elif kind == "record_group_end" and stack:
            stack.pop()
    return stack


def _visible_step_indices(steps):
    return [i for i, st in enumerate(steps) if _step_kind(st) not in _STEP_MARKERS]


# 사이클을 통째로 끝내는 지시 - 나누거나 합치면 '끝나는 범위'가 바뀐다(나누면 아래 사이클이 그래도 돌고, 합치면 위 사이클의
# 빠져나가기가 아래 사이클까지 건너뛴다). 디버깅 7차(2026-11-16)에 엔진으로 재 보니 실제로 도는 줄이 달라졌다.
_CYCLE_SCOPED_DIRECTIVES = ("break_cycle", "stop_after_cycle")
_DIRECTIVE_KEYS = ("after_trigger", "not_detected_action", "after_sequence", "nd_after_sequence")


def _cycle_has_scoped_exit(cycle):
    return any(isinstance(st, dict) and st.get("type") == "trigger"
               and any(st.get(k) in _CYCLE_SCOPED_DIRECTIVES for k in _DIRECTIVE_KEYS)
               for st in cycle.get("actions", []))


def _macro_uses_change_order():
    """'사이클 실행 순서 바꾸기' 지시가 어디든 있으면 사이클 번호를 늘리거나 줄이는 일을 하지 않는다(그 순서 글이 번호를 가리킨다)."""
    configs = [st for c in engine.cycles for st in c.get("actions", []) if isinstance(st, dict)]
    configs += [it for it in engine.global_sequence if isinstance(it, dict)]
    configs += [m for m in getattr(engine, "global_monitors", []) if isinstance(m, dict)]
    return any(cfg.get(k) == "change_order" for cfg in configs for k in ("after_trigger", "not_detected_action"))


def _order_change_refusal(cycle_indexes):
    """나누기·합치기를 해도 **실제로 도는 순서가 그대로인지**. 아니면 까닭(사용자에게 그대로 보일 말)."""
    if _macro_uses_change_order():
        return ("이 매크로는 '사이클 실행 순서 변경'을 사용해서 사이클을 분리하거나 병합하면 변경된 순서가 어긋납니다. "
                "왼쪽 '세부 편집'의 사이클·전체 실행 관리 탭에서 수정하세요.")
    for ci in cycle_indexes:
        cycle = engine.cycles[ci]
        if cycle.get("loop_mode", "once") != "once":
            return ("반복하는 사이클은 분리하거나 병합하면 실행되는 순서가 변경됩니다(예: a b c a b c → a a b c). "
                    "먼저 '반복·대기 수정'에서 1회 실행으로 변경한 뒤 분리하고, 반복은 원하는 사이클에 다시 설정하세요.")
        for place in _sequence_positions_of_cycle(ci):
            if engine.global_sequence[place].get("loop_mode", "once") != "once":
                return ("반복하는 사이클은 분리하거나 병합하면 실행되는 순서가 변경됩니다(예: a b c a b c → a a b c). "
                        "먼저 '반복·대기 수정'에서 1회 실행으로 변경한 뒤 분리하고, 반복은 원하는 사이클에 다시 설정하세요.")
        if _cycle_has_scoped_exit(cycle):
            return ("이 사이클에는 '이 사이클 중단'·'현재 사이클을 마치고 정지'가 있어, 분리하거나 병합하면 건너뛰는 줄이 달라집니다. "
                    "왼쪽 '세부 편집'의 사이클 관리 탭에서 수정하세요.")
    return None


def _split_refusal(cycle_index):
    """이 사이클을 홈 목록에서 나눌 수 없는 까닭(나눌 수 있으면 None)."""
    if not (0 <= cycle_index < len(engine.cycles)):
        return "잘못된 사이클 인덱스"
    if not engine.global_sequence and getattr(engine, "global_cycles", []):
        return "이 매크로는 이전 형식의 실행 순서를 사용해서 여기서 분리할 수 없습니다. 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 사이클을 추가해 주세요."
    if len(_sequence_positions_of_cycle(cycle_index)) > 1 or _cycle_is_called_by_trigger(cycle_index):
        return "이 사이클은 두 곳 이상에서 사용되어 여기서 분리할 수 없습니다. 왼쪽 '세부 편집'의 사이클·전체 실행 관리 탭에서 수정하세요."
    if str(engine.cycles[cycle_index].get("action_order_str") or "").strip():
        return engine.CUSTOM_ORDER_REFUSAL
    return _order_change_refusal([cycle_index])


def _split_cycle_at(cycle_index, step_index):
    """step_index부터 아래를 새 사이클로 떼어 실행 흐름의 바로 다음 줄에 놓고, 새 사이클 번호를 돌려준다.
    거절할 경우는 부르는 쪽이 먼저 걸러야 한다(_split_refusal). 기록(save_snapshot)·화면 알림도 부르는 쪽 몫이다."""
    cycle = engine.cycles[cycle_index]
    steps = cycle.get("actions", [])
    head, tail = steps[:step_index], steps[step_index:]
    # 나눈 자리를 가로지르는 녹화 묶음은 아래 조각에서도 같은 묶음으로 이어진다(같은 이름의 시작을 앞에 붙인다).
    # 예전엔 아래 조각의 끝만 버려져 묶음이 위 조각에만 남았다. 속이 빈 쪽은 _rebalance_step_markers가 뺀다.
    tail = [copy.deepcopy(st) for st in _open_record_groups(head)] + tail
    cycle["actions"] = _rebalance_step_markers(head)
    new = _blank_cycle()
    # 새 사이클 이름은 그 첫 줄의 이름으로("메일 확인부터"). 예전엔 '사이클 1 2'처럼 번호를 붙여, 두 번 나누면 화면 순서가
    # '사이클 1 → 사이클 1 3 → 사이클 1 2'로 거꾸로였고 '1 2'의 뜻도 몰랐다(2026-11-17 처음 쓰는 사람 시험 7차 #9).
    first = next((engine.actions.get(s.get("action_id"), {}).get("name") for s in tail if s.get("action_id") in engine.actions), None)
    base = f"{first}부터" if first else f"{cycle.get('name') or f'사이클 {cycle_index + 1}'} 다음"
    names = {c.get("name") for c in engine.cycles}
    name, n = base, 2
    while name in names:
        name, n = f"{base} {n}", n + 1
    new["name"] = name
    new["actions"] = _rebalance_step_markers(tail)
    new["window_binding"] = copy.deepcopy(cycle.get("window_binding") or new["window_binding"])
    engine.cycles.append(new)
    new_index = len(engine.cycles) - 1
    # 새 액션은 '지금 사이클 맨 끝'에 붙는다 - 나눈 사이클이 지금 사이클이면 그 끝은 이제 아래 사이클에 있다. 그대로 두면 나눈 뒤에
    # 만든 액션이 되풀이 사이클보다 **앞**에 들어갔다(7차 #11 - '새로 만든 액션은 여기에'가 첫 사이클 끝에 남음).
    if getattr(engine, "current_cycle_idx", None) == cycle_index:
        engine.current_cycle_idx = new_index
    places = _sequence_positions_of_cycle(cycle_index)
    if places:
        # 실행 흐름 줄의 '실행 후 대기'와 '변수 조작'은 사이클을 **다 돈 뒤**의 일이다 - 위 조각에 남기면 나눈 자리(위·아래 사이)로
        # 당겨진다(디버깅 7차 실측). 아래 조각(마지막)의 줄로 옮기고, 위 조각의 줄은 한 번 실행·대기 없음으로.
        upper = engine.global_sequence[places[0]]
        lower = {"type": "cycle", "cycle_index": new_index}
        for key in [k for k in upper if k.startswith(("interval", "var_edit"))]:
            lower[key] = upper.pop(key)
        engine.global_sequence.insert(places[0] + 1, lower)
    return new_index


class CycleAddAfterRequest(BaseModel):
    cycle_index: int


@app.post("/api/cycle/add_after")
@_record_review_document_change()
def add_cycle_after(req: CycleAddAfterRequest):
    """＋ 다음 사이클 추가: 빈 사이클을 만들어 실행 흐름에서 그 사이클 **바로 뒤**에 놓고, 새 액션이 그리로 들어가게 한다.
    되풀이 사이클 뒤에 줄을 넣을 길이 없어, 새 액션이 되풀이 안으로 들어가고 ✂ 나누기는 막혀 1회로 바꿨다 되돌려야 했다
    (2026-11-22 처음 쓰는 사람 시험 10차 b). 도는 순서는 그대로다(빈 사이클은 아무것도 안 한다)."""
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if not engine.global_sequence and getattr(engine, "global_cycles", []):
        return {"status": "error", "message": "이 매크로는 이전 형식의 실행 순서를 사용해서 여기서 사이클을 추가할 수 없습니다. "
                                              "왼쪽 '세부 편집'의 전체 실행 관리 탭에서 사이클을 추가해 주세요."}
    places = _sequence_positions_of_cycle(req.cycle_index)
    if len(places) > 1:
        return {"status": "error", "message": "이 사이클은 실행 순서의 두 곳 이상에 있어 추가할 위치를 정할 수 없습니다. "
                                              "왼쪽 '세부 편집'의 전체 실행 관리 탭에서 추가해 주세요."}
    save_snapshot()
    cycle = engine.cycles[req.cycle_index]
    new = _blank_cycle()
    base = f"{cycle.get('name') or f'사이클 {req.cycle_index + 1}'} 다음"
    names = {c.get("name") for c in engine.cycles}
    name, n = base, 2
    while name in names:
        name, n = f"{base} {n}", n + 1
    new["name"] = name
    engine.cycles.append(new)
    new_index = len(engine.cycles) - 1
    item = {"type": "cycle", "cycle_index": new_index}
    if places:
        engine.global_sequence.insert(places[0] + 1, item)
    else:
        engine.global_sequence.append(item)
    engine.current_cycle_idx = new_index
    broadcast_status(f"새 사이클 '{name}'을(를) '{cycle.get('name') or ''}' 뒤에 만들었습니다. 새 액션은 이 사이클에 추가됩니다.")
    broadcast_state_update()
    return {"status": "added", "index": new_index, "name": name}


class QuickScheduleRequest(BaseModel):
    time: str                                        # "HH:MM" 또는 "HH:MM:SS"
    weekdays: Optional[List[Union[int, str]]] = None  # 없음·빈 목록 = 매일


_QUICK_SCHEDULE_NAME = re.compile(r"(매일|평일|주말|[월화수목금토일](·[월화수목금토일])*) \d{2}:\d{2}(:\d{2})? 예약( \d+)?")


def _unique_condition_name(base, skip=None):
    names = {c.get("name") for c in engine.conditions if c is not skip}
    name, n = base, 2
    while name in names:
        name, n = f"{base} {n}", n + 1
    return name


def _quick_schedule_slot(seq, conditions=None):
    """실행 흐름 맨 앞의 '시각까지 기다리기'(대기 트리거 + 매일 시간 조건)의 자리. 없으면 None.
    conditions를 주면 그 목록으로(저장된 파일을 볼 때 - 로그인 뒤 예약 다시 켜기), 없으면 지금 편집 중인 매크로."""
    conds = engine.conditions if conditions is None else conditions
    for i, item in enumerate(seq):
        if not isinstance(item, dict) or item.get("is_background"):
            continue
        if item.get("type") != "trigger":
            return None
        ci = item.get("condition_index")
        if isinstance(ci, int) and not isinstance(ci, bool) and 0 <= ci < len(conds):
            cond = conds[ci]
            if isinstance(cond, dict) and cond.get("cond_type") == "time" and cond.get("time_mode") == "daily":
                return i
        return None
    return None


@app.post("/api/schedule/quick")
def quick_schedule(req: QuickScheduleRequest):
    """⏰ 예약 실행: '평일 9시마다'를 한 번에 맞춘다 - 매일(요일) 시간 조건 + 실행 흐름 맨 앞의 기다리기 +
    전체 반복 무한. 예전엔 설정 켜기 → 전체 실행 관리의 대기 트리거 → 무한 반복 → ▶ 시작, 네 군데를 알아야 했다
    (2026-11-22 처음 쓰는 사람 시험 10차 a, 9차 a). 맨 앞에 이미 '시각까지 기다리기'가 있으면 새로 넣지 않고 그 시각만 바꾼다."""
    raw = (req.time or "").strip()
    try:
        parts = [int(p) for p in raw.split(":")]
        if not 2 <= len(parts) <= 3:
            raise ValueError
        while len(parts) < 3:
            parts.append(0)
        h, m, s = parts
        if not (0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59):
            raise ValueError
    except ValueError:
        return {"status": "error", "message": f"시각 '{raw}'을(를) 읽을 수 없습니다 (예: 09:00)"}
    try:
        days = parse_weekdays(req.weekdays) if req.weekdays else []
    except ValueError as exc:
        return {"status": "error", "message": f"요일: {exc}"}
    hhmm = f"{h:02d}:{m:02d}" + (f":{s:02d}" if s else "")
    label = f"{weekday_label(days)} {hhmm}"
    save_snapshot()
    # 옛 파일(global_cycles만 있음)이면 지금 실제로 도는 순서를 새 형식으로 옮겨 그 앞에 넣는다 - 화면의 트리거 추가와 같다.
    seq = [dict(it) if isinstance(it, dict) else it for it in engine._get_sequence_to_run()]
    if not seq and engine.cycles:
        seq = [{"type": "cycle", "cycle_index": engine.current_cycle_idx
                if 0 <= engine.current_cycle_idx < len(engine.cycles) else 0}]
    slot = _quick_schedule_slot(seq)
    if slot is not None:
        cond = engine.conditions[seq[slot]["condition_index"]]
        cond["scheduled_time"] = f"{h:02d}:{m:02d}:{s:02d}"
        if days:
            cond["weekdays"] = days
        else:
            cond.pop("weekdays", None)
        # 이 단추가 지은 이름('평일 09:00 예약')이면 새 시각에 맞춘다 - '매일 18:30'으로 바꿨는데 이름이 '평일 09:00'으로
        # 남으면 🧪 검사·조건 목록이 틀린 시각을 말한다. 사용자가 지은 이름은 그대로 둔다.
        if _QUICK_SCHEDULE_NAME.fullmatch(str(cond.get("name") or "")):
            cond["name"] = _unique_condition_name(f"{label} 예약", skip=cond)
        created = False
    else:
        name = _unique_condition_name(f"{label} 예약")
        cond = {"cond_type": "time", "name": name, "trigger_mode": "always", "time_mode": "daily",
                "scheduled_date": None, "scheduled_time": f"{h:02d}:{m:02d}:{s:02d}", "sync_url": None}
        if days:
            cond["weekdays"] = days
        engine.conditions.append(cond)
        # 실행 흐름(global_sequence)의 대기 항목이다 - 사이클 스텝이 아니라 짝 표시(trigger_end)가 없다
        # (사이클 스텝의 짝 표시는 tests/test_trigger_end_marker.py가 지킨다).
        seq.insert(0, dict(type="trigger", condition_index=len(engine.conditions) - 1, is_background=False,
                           target_type="none", after_trigger="resume", timeout=0, timeout_unit="s",
                           not_detected_action="skip"))
        created = True
    engine.global_sequence = seq
    engine.global_loop_mode = "infinite"
    broadcast_status(f"⏰ {label}마다 실행하도록 맞췄습니다. ▶ 시작을 눌러 켜 두세요(RUNNIVE가 켜져 있어야 합니다).")
    broadcast_state_update()
    return {"status": "added" if created else "updated", "label": label, "condition_name": cond.get("name")}


class CycleSplitRequest(BaseModel):
    cycle_index: int
    step_index: int          # 이 스텝부터 아래가 새 사이클이 된다


@app.post("/api/cycle/split")
@_record_review_document_change()
def split_cycle(req: CycleSplitRequest):
    """사이클 나누기: 사이클의 step_index부터 아래를 새 사이클로 떼어, 실행 흐름에서 바로 다음 줄에 놓는다.
    새 사이클은 한 번 실행·대기 없음으로 시작하고, '창 안에서'(창 바인딩)는 원래 것과 같게 따라간다."""
    why = _split_refusal(req.cycle_index)
    if why:
        return {"status": "error", "message": why}
    cycle = engine.cycles[req.cycle_index]
    visible = _visible_step_indices(cycle.get("actions", []))
    if req.step_index not in visible or req.step_index == visible[0]:
        return {"status": "error", "message": "분리할 수 없는 위치입니다. 둘째 줄부터 분리할 수 있습니다."}
    save_snapshot()
    base = cycle.get("name") or f"사이클 {req.cycle_index + 1}"
    places = _sequence_positions_of_cycle(req.cycle_index)
    had_after = bool(places) and not _plain_run_item(engine.global_sequence[places[0]])
    new_index = _split_cycle_at(req.cycle_index, req.step_index)
    new = engine.cycles[new_index]
    # 되풀이하는 사이클은 _split_refusal이 거절한다 - 여기 오는 것은 한 번 도는 사이클뿐이다. 실행 후 대기·변수 조작은 아래 사이클로 갔다.
    note = " 실행 후 대기·변수 조작은 아래 사이클로 이동해 원래처럼 모두 실행한 뒤에 합니다." if had_after else ""
    if not places:
        note += " 원래 사이클이 실행 순서에 없어 새 사이클도 실행 순서에 추가하지 않았습니다."
    broadcast_status(f"사이클을 분리했습니다: '{base}' / '{new['name']}'.{note}")
    broadcast_state_update()
    return {"status": "split", "index": new_index, "name": new["name"], "note": note.strip()}


class CycleIsolateRequest(BaseModel):
    cycle_index: int
    step_index: int          # 이 줄(부터)을 따로 사이클로
    end_step_index: Optional[int] = None   # 여러 줄이면 여기까지(이 줄 포함). 없으면 step_index 한 줄
    # 주면 나누기와 **같은 한 번(되돌리기 한 번)**에 그 사이클을 N번 되풀이로 정한다. 없으면 예전처럼 나누기만 하고 화면이 창을 연다.
    loop_count: Optional[Any] = None
    name: Optional[str] = None               # 되풀이할 사이클의 이름(비우면 "되풀이: <첫 줄>")


_REPEAT_COUNT_MAX = 9999


def _repeat_count_or_why(value):
    """'몇 번 되풀이'로 받은 값 → (횟수, None) 또는 (None, 까닭). 2 이상 _REPEAT_COUNT_MAX 이하의 정수만 받는다."""
    n = None
    if isinstance(value, bool):
        n = None
    elif isinstance(value, int):
        n = value
    elif isinstance(value, float) and value.is_integer():
        n = int(value)
    elif isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        n = int(value.strip())
    if n is None or not 2 <= n <= _REPEAT_COUNT_MAX:
        return None, f"반복 횟수는 2부터 {_REPEAT_COUNT_MAX} 사이의 정수로 입력해 주세요."
    return n, None


@app.post("/api/cycle/isolate")
@_record_review_document_change()
def isolate_cycle_step(req: CycleIsolateRequest):
    """이 줄만(또는 고른 여러 줄만) 되풀이: 이어진 줄들(트리거면 짝째)을 자기만의 사이클로 떼어 낸다 - 위·아래 줄은 각각의
    사이클로 남는다. 도는 순서는 그대로다. 고른 줄이 이미 사이클 전체면 아무것도 나누지 않고 그 사이클을 알려 준다.
    여러 줄은 ✂를 위·아래로 두 번 눌러야 했다(2026-11-17 처음 쓰는 사람 시험 7차 #8).
    loop_count를 주면 나누기와 그 사이클의 'N번 되풀이'를 한 기록으로 함께 한다 - 예전엔 나눈 뒤 창을 따로 열어, 창을 취소하면
    나눈 것만 남고 ↩를 두 번 눌러야 원래대로였다(2026-11-21 9차). 이때 사이클 이름은 "되풀이: <첫 줄>", 그 아래 남은 줄은
    "<원래 이름> 이어서"(✂ 나누기의 "<첫 줄>부터"는 무엇을 되풀이하는지 알 수 없었다). loop_count가 없으면 예전 그대로."""
    why = _split_refusal(req.cycle_index)
    if why:
        return {"status": "error", "message": why}
    loop_count = None
    if req.loop_count is not None:
        loop_count, why = _repeat_count_or_why(req.loop_count)
        if why:
            return {"status": "error", "message": why}
    wanted_name = str(req.name or "").strip()[:60] or None
    steps = engine.cycles[req.cycle_index].get("actions", [])
    visible = _visible_step_indices(steps)
    end_step = req.step_index if req.end_step_index is None else req.end_step_index
    if req.step_index not in visible or end_step not in visible:
        return {"status": "error", "message": "따로 분리할 수 없는 줄입니다."}
    if end_step < req.step_index:
        return {"status": "error", "message": "선택한 줄의 처음과 끝이 거꾸로입니다."}
    if not _sequence_positions_of_cycle(req.cycle_index):
        return {"status": "error", "message": "이 사이클은 실행 순서에 없어 반복을 정할 수 없습니다. 먼저 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 실행 순서에 추가하세요."}
    at, end = visible.index(req.step_index), visible.index(end_step)
    count = end - at + 1                                              # 떼어 낼 줄 수(구조 표시는 세지 않는다)
    original_name = engine.cycles[req.cycle_index].get("name") or f"사이클 {req.cycle_index + 1}"
    first_name = next((engine.actions[s["action_id"]].get("name") for s in steps[req.step_index:end_step + 1]
                       if isinstance(s, dict) and s.get("action_id") in engine.actions
                       and engine.actions[s["action_id"]].get("name")), None)
    own, remainder = req.cycle_index, None
    if at > 0 or end < len(visible) - 1 or loop_count is not None:
        save_snapshot()                                               # 나누기와 되풀이 정하기가 한 기록이다(↩ 한 번)
    if at > 0:
        own = _split_cycle_at(req.cycle_index, req.step_index)        # 첫 줄부터 아래가 새 사이클(own)
    rest = _visible_step_indices(engine.cycles[own].get("actions", []))
    if len(rest) > count:
        remainder = _split_cycle_at(own, rest[count])                 # 고른 줄 다음부터는 또 다른 사이클로
    place = _sequence_positions_of_cycle(own)[0]
    changed = own != req.cycle_index or remainder is not None
    if loop_count is None:
        if changed:
            what = "이 줄을" if count == 1 else f"선택한 {count}줄을"
            broadcast_status(f"{what} 따로 사이클로 분리했습니다. 반복 횟수를 정하세요.")
            broadcast_state_update()
        return {"status": "isolated", "cycle_index": own, "sequence_index": place, "changed": changed, "count": count}
    # ── 횟수까지 받은 경우: 이름을 붙이고 그 사이클의 실행 흐름 줄을 N번 되풀이로(위 save_snapshot 한 기록 안에서) ──
    if wanted_name:
        engine.cycles[own]["name"] = get_unique_cycle_name(wanted_name, own)
    elif changed:
        engine.cycles[own]["name"] = get_unique_cycle_name(f"반복: {first_name or original_name}", own)
    if remainder is not None:
        engine.cycles[remainder]["name"] = get_unique_cycle_name(f"{original_name} 이어서", remainder)
    item = engine.global_sequence[place]
    # 원래 사이클의 '실행 후 대기'·'변수 조작'은 _split_cycle_at이 맨 아래 조각으로 옮긴다. 고른 줄이 맨 아래까지면 그 조각이 이
    # 사이클이라, 되풀이하면 그것도 바퀴마다 한다 - 말없이 넘기지 않고 알려 준다(바꾸려면 '자세히'). 여기 오면 아직 '한 번 실행'이다.
    after = []
    if not _plain_run_item(dict(item, var_edit_name="")):
        after.append("실행 후 대기")
    if str(item.get("var_edit_name") or "").strip():
        after.append("변수 조작")
    item["loop_mode"] = "count"
    item["loop_count"] = loop_count
    note = f"이 사이클의 {'·'.join(after)}도 반복할 때마다 합니다 — 변경하려면 ‘자세히’." if after else ""
    what = "이 줄을" if count == 1 else f"선택한 {count}줄을"
    broadcast_status(f"{what} {loop_count}번 반복합니다.")
    broadcast_state_update()
    return {"status": "isolated", "cycle_index": own, "sequence_index": place, "changed": True, "count": count,
            "loop_count": loop_count, "name": engine.cycles[own].get("name"),
            "rest_name": engine.cycles[remainder].get("name") if remainder is not None else None, "note": note}


class CycleMergeRequest(BaseModel):
    cycle_index: int         # 이 사이클을 실행 흐름에서 바로 위에 있는 사이클에 합친다


def _merge_target(cycle_index):
    """합칠 수 있으면 (None, 위 사이클 번호, 이 사이클의 실행 흐름 자리), 없으면 (까닭, None, None)."""
    if not (0 <= cycle_index < len(engine.cycles)):
        return "잘못된 사이클 인덱스", None, None
    places = _sequence_positions_of_cycle(cycle_index)
    if len(places) != 1:
        return "이 사이클은 실행 순서에 한 번만 놓여 있어야 병합할 수 있습니다.", None, None
    at = places[0]
    above = at - 1
    while above >= 0 and isinstance(engine.global_sequence[above], dict) \
            and engine.global_sequence[above].get("type") == "trigger" and engine.global_sequence[above].get("is_background"):
        above -= 1                                   # 백그라운드 감시는 실행 흐름의 줄이 아니다
    upper = engine.global_sequence[above] if above >= 0 else None
    if not isinstance(upper, dict) or upper.get("type", "cycle") != "cycle":
        return "바로 위가 사이클이 아니라서(대기 항목이거나 맨 위) 병합할 수 없습니다.", None, None
    upper_index = upper.get("cycle_index", 0)
    if not (isinstance(upper_index, int) and 0 <= upper_index < len(engine.cycles)) or upper_index == cycle_index:
        return "바로 위 사이클을 찾을 수 없습니다.", None, None
    if len(_sequence_positions_of_cycle(upper_index)) != 1 or _cycle_is_called_by_trigger(upper_index) \
            or _cycle_is_called_by_trigger(cycle_index):
        return "두 사이클 중 하나가 다른 곳에서도 사용돼 병합할 수 없습니다. 왼쪽 '세부 편집'의 사이클·전체 실행 관리 탭에서 수정하세요.", None, None
    a, b = engine.cycles[upper_index], engine.cycles[cycle_index]
    if not (_plain_run_item(upper) and _plain_run_item(engine.global_sequence[at])
            and _cycle_runs_once_in_order(a) and _cycle_runs_once_in_order(b)):
        return ("반복·대기가 있는 사이클은 병합하면 실행되는 횟수가 달라져 병합할 수 없습니다. "
                "먼저 두 사이클의 '반복·대기 수정'에서 한 번 실행·대기 없음으로 변경하세요."), None, None
    if _binding_key(a) != _binding_key(b):
        return "두 사이클의 '창 안에서' 설정이 달라 병합할 수 없습니다. 같은 창으로 맞추거나 둘 다 끄세요.", None, None
    why = _order_change_refusal([upper_index, cycle_index])
    if why:
        return why, None, None
    return None, upper_index, at


@app.post("/api/cycle/merge")
@_record_review_document_change()
def merge_cycle_into_above(req: CycleMergeRequest):
    """위 사이클과 합치기: 이 사이클의 스텝을 실행 흐름에서 바로 위 사이클 끝에 붙이고 이 사이클을 없앤다.
    합친 뒤에도 **도는 순서와 횟수가 같을 때만** 한다(둘 다 한 번 실행·대기 없음, 같은 '창 안에서')."""
    why, upper_index, _at = _merge_target(req.cycle_index)
    if why:
        return {"status": "error", "message": why}
    save_snapshot()
    a, b = engine.cycles[upper_index], engine.cycles[req.cycle_index]
    a["actions"] = list(a.get("actions", [])) + list(b.get("actions", []))
    b_name = b.get("name") or f"사이클 {req.cycle_index + 1}"
    was_current = engine.current_cycle_idx == req.cycle_index
    _delete_cycle_at(req.cycle_index)                # 실행 흐름의 그 줄도 함께 빠지고 번호가 맞춰진다
    merged_index = upper_index - 1 if upper_index > req.cycle_index else upper_index
    if was_current:
        engine.current_cycle_idx = merged_index      # 새 액션은 합쳐진 사이클 끝에 들어간다
    broadcast_status(f"사이클을 병합했습니다: '{b_name}'의 줄이 '{a.get('name', '')}' 끝으로 갔습니다.")
    broadcast_state_update()
    return {"status": "merged", "index": merged_index}


class CycleStepTransferRequest(BaseModel):
    cycle_index: int
    step_index: int
    to_cycle_index: int
    to_end: bool = True      # True: 받는 사이클 맨 끝, False: 맨 앞


@app.post("/api/cycle/step/transfer")
def transfer_cycle_step(req: CycleStepTransferRequest):
    """스텝 하나를 다른 사이클의 맨 앞이나 맨 끝으로 옮긴다(홈 한 목록에서 사이클 경계를 넘는 ↑↓).
    트리거는 짝 trigger_end와 함께 간다."""
    n = len(engine.cycles)
    if not (0 <= req.cycle_index < n and 0 <= req.to_cycle_index < n) or req.cycle_index == req.to_cycle_index:
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    src = engine.cycles[req.cycle_index].get("actions", [])
    if not (0 <= req.step_index < len(src)) or _step_kind(src[req.step_index]) in _STEP_MARKERS:
        return {"status": "error", "message": "이동할 수 없는 줄입니다."}
    for ci in (req.cycle_index, req.to_cycle_index):
        if str(engine.cycles[ci].get("action_order_str") or "").strip():
            return {"status": "error", "message": "사용자 지정 순서로 실행되는 사이클이라 여기서 이동할 수 없습니다. 스크립트 모드에서 그 사이클의 order=를 삭제한 뒤 이동하세요."}
    save_snapshot()
    moving = sorted(_trigger_pair_indices(src, req.step_index)) if _step_kind(src[req.step_index]) == "trigger" else [req.step_index]
    block = [src[i] for i in moving]
    # 묶음의 마지막 줄을 옮기면 빈 녹화 묶음만 남는다 - 뺀다(짝 맞추기 전체는 하지 않는다: 짝 없는 옛 트리거에 짝을 지어내지 않게)
    engine.cycles[req.cycle_index]["actions"] = _drop_empty_record_groups([st for i, st in enumerate(src) if i not in moving])
    dst = engine.cycles[req.to_cycle_index].setdefault("actions", [])
    if req.to_end:
        dst.extend(block)
    else:
        dst[0:0] = block
    broadcast_state_update()
    return {"status": "moved", "cycle_index": req.to_cycle_index}


def _threshold_or_default(value, default=0.8):
    """이미지 유사도로 쓸 수 있는 값(0.1~1.0)만 통과시킨다.

    이 값이 범위를 벗어나면 조건이 **조용히 거짓말을 한다**. 실측:
      - 0 이하: 화면에 없는 그림도 "찾았다"고 한다(모든 점수가 임계값 이상이라서).
        "버튼이 뜨면 누르기" 트리거가 버튼이 없어도 매번 즉시 발동한다.
      - 1 초과: 화면에 **분명히 있는** 그림도 못 찾는다(유사도 최대가 1.0이라서).
        매크로가 영원히 기다린다.
    둘 다 화면에는 아무 표시가 없어서, 사용자는 이미지를 다시 찍고 각도를 바꿔가며
    시간을 쓴다 - 정작 원인은 숫자 한 칸이다.

    화면 입력칸은 이미 0.1~1.0으로 막지만, 스크립트 모드·AI 에이전트·예전에 저장해 둔
    파일은 그 칸을 거치지 않는다(_loop_count_or_1과 같은 자리, 같은 이유)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:          # NaN
        return default
    return min(1.0, max(0.1, number))


def _loop_duration_or_default(value, default=60.0):
    """전체 실행 시간으로 쓸 수 있는 값(0보다 큰 수)만 통과시킨다.

    0이나 음수면 매크로가 **첫 검사에서 곧바로 멈춘다** - 경과 시간이 이미 그 값을 넘기
    때문이다. 그런데 화면에는 "시간 지정"이라고 떠 있어서, 사용자 눈에는 "시작하자마자
    끝남"으로만 보이고 이유를 알 단서가 없다. 게다가 멈추면서 하는 말이
    "설정한 전체 실행 시간에 도달"이라 더 헷갈린다.

    _loop_count_or_1과 같은 자리, 같은 이유다 - 화면 입력칸은 막지만 스크립트 모드·
    AI 에이전트·예전 파일은 그 칸을 거치지 않는다."""
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return seconds if _is_nonnegative_finite_number(seconds) and seconds > 0 else default


def _loop_count_or_1(value):
    """반복 횟수로 쓸 수 있는 값(1 이상)만 통과시키고, 아니면 1로 되돌린다.

    0이나 음수가 들어오면 그 액션·사이클은 **한 번도 실행되지 않는다**(반복 루프가 첫
    바퀴에서 그냥 빠져나온다). 그런데 화면에는 카드가 그대로 남아 있어서, 사용자 눈에는
    "왜 이 액션만 안 눌리지"로만 보인다 - 원인을 찾을 단서가 없다.
    게다가 그렇게 저장된 매크로는 스크립트로 내보내면 앱이 자기 스크립트를 못 읽었다.

    화면 입력칸은 이미 1 미만을 막지만, 스크립트 모드·AI 에이전트·예전에 저장해 둔 파일은
    그 칸을 거치지 않는다. 값이 실제로 저장되는 이 자리에서 막는 것이 맞다."""
    try:
        count = int(value)
    except (TypeError, ValueError, OverflowError):
        return 1
    if isinstance(value, bool):
        return 1
    if isinstance(value, float) and value != count:
        return 1
    return count if count >= 1 else 1


def _is_nonnegative_finite_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return False
    return number >= 0 and number != float("inf")


def _fix_loop_counts(items):
    """스텝/시퀀스 목록을 통째로 받는 엔드포인트용. 목록 안의 반복 횟수를 한 번에 훑어
    1 미만을 되돌린다(_loop_count_or_1 참고). 블록 모드와 전체 실행 순서 편집은 한 항목씩이
    아니라 목록 전체를 보내므로, 개별 편집 엔드포인트의 검사만으로는 이 길이 비어 있었다."""
    for item in items:
        if isinstance(item, dict) and item.get("loop_count") is not None:
            item["loop_count"] = _loop_count_or_1(item["loop_count"])
    return items


class CycleEditRequest(BaseModel):
    cycle_index: int
    name: Optional[str] = None
    loop_mode: Optional[str] = None
    loop_count: Optional[int] = None
    loop_duration: Optional[float] = None
    loop_duration_unit: Optional[str] = None
    interval_type: Optional[str] = None
    intervals: Optional[list] = None      # 레거시(엔진이 읽지 않음) - 아래 repeat_* 가 실제로 동작하는 값
    window_binding: Optional[Dict[str, Any]] = None
    # 사이클이 스스로 반복할 때 바퀴 사이 대기. 액션 스텝의 대기 설정과 같은 모양이라
    # 엔진이 _calculate_action_wait_time을 그대로 재사용한다 (_cycle_repeat_wait 참고).
    repeat_interval_mode: Optional[str] = None      # fixed | random | sequence
    repeat_interval: Optional[float] = None
    repeat_interval_unit: Optional[str] = None
    repeat_interval_min: Optional[float] = None
    repeat_interval_min_unit: Optional[str] = None
    repeat_interval_max: Optional[float] = None
    repeat_interval_max_unit: Optional[str] = None
    repeat_sequence_type: Optional[str] = None
    repeat_seq_start: Optional[float] = None
    repeat_seq_step: Optional[float] = None
    repeat_seq_custom: Optional[str] = None
    # 🔁 목록마다 반복 (loop_mode="for_each"). 목록은 줄바꿈으로 나눈 글자다
    # (macro_core._for_each_items 주석 참고 - 새 변수 종류를 만들지 않는다).
    for_each_var: Optional[str] = None        # 돌 목록이 든 변수
    for_each_item_var: Optional[str] = None   # 이번 항목이 담길 변수 (기본 "항목")
    for_each_index_var: Optional[str] = None  # 몇 번째인지 담길 변수 (1부터, 선택)


CYCLE_LOOP_MODES = ("once", "count", "duration", "for_each")
GLOBAL_LOOP_MODES = ("infinite", "count", "duration")
SEQUENCE_ITEM_LOOP_MODES = ("once", "count", "duration")


@app.post("/api/cycle/edit")
def edit_cycle(req: CycleEditRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        cycle = engine.cycles[req.cycle_index]
        if req.loop_mode is not None:
            if req.loop_mode not in CYCLE_LOOP_MODES:
                return {"status": "error",
                        "message": f"알 수 없는 반복 방식입니다: {req.loop_mode}"}
            # 목록마다 반복은 어느 목록을 돌지가 없으면 실행할 때 통째로 건너뛴다.
            if req.loop_mode == "for_each":
                wanted = (req.for_each_var if req.for_each_var is not None
                          else cycle.get("for_each_var"))
                if not (wanted or "").strip():
                    return {"status": "error",
                            "message": "목록마다 반복하려면 반복할 목록이 저장된 변수를 정해야 합니다."}
                # **세 변수가 겹치면 조용히 엉뚱해진다.** 실행 중에 서로 덮어쓰기 때문이다.
                def _정해질값(필드):
                    새것 = getattr(req, 필드, None)
                    return ((새것 if 새것 is not None else cycle.get(필드)) or "").strip()

                목록 = _정해질값("for_each_var")
                항목 = _정해질값("for_each_item_var") or "항목"
                번호 = _정해질값("for_each_index_var")
                if 항목 == 목록:
                    return {"status": "error",
                            "message": f"목록 변수와 항목 변수가 둘 다 '{목록}'입니다. "
                                       f"실행하는 동안 항목이 목록을 덮어쓰므로, "
                                       f"항목 변수에 다른 이름을 사용하세요."}
                if 번호 and 번호 == 항목:
                    return {"status": "error",
                            "message": f"항목 변수와 번호 변수가 둘 다 '{번호}'입니다. "
                                       f"번호가 항목을 덮어써서 ${{{번호}}}에는 항상 숫자만 "
                                       f"저장됩니다. 둘 중 하나에 다른 이름을 사용하세요."}
                if 번호 and 번호 == 목록:
                    return {"status": "error",
                            "message": f"목록 변수와 번호 변수가 둘 다 '{목록}'입니다. "
                                       f"번호가 목록을 덮어써서 이 사이클을 두 번째로 실행할 때 "
                                       f"목록을 잃습니다. 번호 변수에 다른 이름을 사용하세요."}
        if req.window_binding is not None:      # 바꾸기 전에 본다 - 거절한 요청의 이름·반복만 바뀌지 않게
            # 켜둔 바인딩에 창 제목이 없으면 **실행 시점에 절대 풀리지 않는다.**
            # window_utils.resolve_window는 빈 제목을 "아무 창이나"로 읽는 것이 위험해서
            # 아예 거절하는데(그 함수 주석 참고), 저장은 그대로 받아줬다. 그러면 실행할 때
            # "바인딩된 창을 찾을 수 없습니다: ''"만 뜬다 - 프로그램은 멀쩡히 열려 있는데
            # 따옴표 안이 비어 있어서 무엇이 잘못됐는지 알 길이 없다.
            # 프로그램 이름은 같은 제목이 여럿일 때 좁히는 용도라 그것만으로는 부족하다
            # (도움말: "창 제목(과 선택한 프로세스명)으로 창을 찾아").
            _wb = req.window_binding or {}
            if _wb.get("enabled") and not str(_wb.get("title_pattern") or "").strip():
                return {"status": "error", "code": "window_binding_needs_title",
                        "message": "‘창 안에서’를 켜려면 창 제목이 필요합니다. "
                                   "프로그램 이름만으로는 창을 정할 수 없습니다 "
                                   "(같은 프로그램의 창이 여러 개일 수 있습니다)."}
        save_snapshot()
        if req.name is not None:
            if not req.name.strip():
                cycle.pop("name", None)
            else:
                cycle["name"] = get_unique_cycle_name(req.name.strip(), req.cycle_index)
        if req.loop_mode is not None:
            cycle["loop_mode"] = req.loop_mode
        for _f in ("for_each_var", "for_each_item_var", "for_each_index_var"):
            _v = getattr(req, _f, None)
            if _v is None:
                continue
            if _v.strip():
                cycle[_f] = _v.strip()
            else:
                cycle.pop(_f, None)
        # 담을 변수를 미리 만들어 둔다 - 변수에 값 저장·텍스트 가공·명령 실행이 하는 것과 같다.
        # 안 만들어 두면 매크로를 한 번 돌리기 전까지 변수 관리 탭에 안 보여서,
        # `${항목}`을 액션에 적으려는 사용자가 그런 변수가 있는지 알 길이 없다.
        if cycle.get("loop_mode") == "for_each":
            for _f, _initial in (("for_each_item_var", ""), ("for_each_index_var", 0.0)):
                _name = (cycle.get(_f) or "").strip()
                if _name and _name not in engine.variables:
                    engine.variables[_name] = _initial
                    engine.variable_initial.setdefault(_name, _initial)
        if req.loop_count is not None: cycle["loop_count"] = _loop_count_or_1(req.loop_count)
        if req.loop_duration is not None: cycle["loop_duration"] = req.loop_duration
        if req.loop_duration_unit is not None: cycle["loop_duration_unit"] = req.loop_duration_unit
        if req.interval_type is not None: cycle["interval_type"] = req.interval_type
        if req.intervals is not None: cycle["intervals"] = req.intervals
        if req.window_binding is not None:
            cycle["window_binding"] = req.window_binding
        for _f in ("repeat_interval_mode", "repeat_interval", "repeat_interval_unit",
                   "repeat_interval_min", "repeat_interval_min_unit",
                   "repeat_interval_max", "repeat_interval_max_unit",
                   "repeat_sequence_type", "repeat_seq_start", "repeat_seq_step", "repeat_seq_custom"):
            _v = getattr(req, _f, None)
            if _v is not None:
                cycle[_f] = _v
        broadcast_status(f"사이클 수정됨: {cycle.get('name') or f'사이클 {req.cycle_index + 1}'}")
        broadcast_state_update()
        return {"status": "updated"}
    return {"status": "error", "message": "잘못된 인덱스"}

# --- 창 바인딩 (Window Binding) ---

class ConvertToRelativeRequest(BaseModel):
    cycle_index: int

@app.post("/api/cycle/window_binding/convert")
@_record_review_document_change()
def convert_cycle_to_relative(req: ConvertToRelativeRequest):
    """이 사이클이 참조하는 절대 좌표 액션들을, 바인딩된 창의 '지금' 위치를 원점 삼아 창
    기준(상대) 좌표로 일괄 변환한다. 명시적 1회성 마이그레이션이고 자동 변환은 어디에도
    없다. 되돌리기는 기존 실행취소(undo)가 담당한다 (save_snapshot이 안전망).

    액션 풀은 여러 사이클이 공유하므로, 다른 사이클도 참조하는 액션은 변환하되 이름을
    응답에 실어 경고한다 - 그 사이클들에서도 의미가 바뀌기 때문이다."""
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    cycle = engine.cycles[req.cycle_index]
    wb = cycle.get("window_binding") or {}
    if not wb.get("enabled"):
        return {"status": "error", "message": "먼저 이 사이클의 ‘창 안에서’를 켜고 저장하세요."}
    맞는창 = _matching_windows(wb)
    # **여럿이면 거절한다.** 이 변환은 지금 창 위치를 원점 삼아 좌표를 통째로 다시
    # 계산해 **저장**한다. 엉뚱한 창을 기준으로 잡으면 그 사이클의 좌표가 전부 어긋난
    # 채로 굳고, 되돌릴 길은 실행 취소뿐이다. F8 캡처와 달리 사용자가 대상 창을 보며
    # 누르는 것도 아니라 "맨 앞 창"이라는 근거도 없다. 제목을 좁히면 바로 풀린다.
    말 = _ambiguous_window_message(wb, 맞는창, "변경할지")
    if 말:
        return {"status": "error", "message": 말}
    info = 맞는창[0] if 맞는창 else None
    if info and window_utils.is_minimized(info["hwnd"]):       # 자리가 (-32000, -32000)로 나온다
        return {"status": "error",
                "message": f"'창 안에서' 창 '{wb.get('title_pattern', '')}'이(가) 최소화돼 있어 좌표를 변환할 수 없습니다. 창을 연 뒤 다시 변환하세요."}
    rect = window_utils.get_client_rect_on_screen(info["hwnd"]) if info else None
    if not rect:
        return {"status": "error",
                "message": f"'창 안에서' 창 '{wb.get('title_pattern', '')}'을(를) 찾을 수 없습니다. 대상 프로그램을 먼저 열어주세요."}
    left, top = rect[0], rect[1]

    ids = []
    for step in cycle.get("actions", []):
        if isinstance(step, dict):
            aid = step.get("action_id")
            if aid and aid not in ids:
                ids.append(aid)

    shared = set()
    for other_i, other in enumerate(engine.cycles):
        if other_i == req.cycle_index:
            continue
        for step in other.get("actions", []):
            if isinstance(step, dict) and step.get("action_id") in ids:
                act = engine.actions.get(step.get("action_id"))
                if act:
                    shared.add(act.get("name") or act.get("type", "?"))

    def relative_points(points, label):
        if not isinstance(points, (list, tuple)):
            raise ValueError(label)
        shifted = []
        for point in points:
            pair = engine._saved_coordinate_pair(point)
            if pair is None:
                raise ValueError(label)
            x, y = pair
            shifted.append((int(x) - left, int(y) - top))
        return shifted

    updates = []
    for aid in ids:
        act = engine.actions.get(aid)
        if not act or act.get("coord_space") == "relative":
            continue
        coords = act.get("coords")
        if not coords:
            continue
        try:
            changes = {"coords": relative_points(coords, "좌표"), "coord_space": "relative"}
            if act.get("type") in ("record", "multi"):
                paths = act.get("paths")
                if paths is not None:
                    if not isinstance(paths, (list, tuple)):
                        raise ValueError("드래그 경로")
                    changes["paths"] = [
                        relative_points(path, "드래그 경로") if path is not None else None
                        for path in paths
                    ]
                snaps = act.get("click_snaps")
                if snaps and not isinstance(snaps, dict):
                    raise ValueError("클릭 확인 이미지")
                if snaps and not isinstance(act.get("click_snap_slots"), (list, tuple)):
                    shifted_snaps = {}
                    for key, picture in snaps.items():
                        match = re.fullmatch(r"([^@]+)@(-?[0-9]+),(-?[0-9]+)", key) if isinstance(key, str) else None
                        if match:
                            button, x_text, y_text = match.groups()
                            try:
                                x, y = int(x_text), int(y_text)
                            except ValueError:
                                raise ValueError("클릭 확인 이미지") from None
                            if key == engine._click_snap_key(button, x, y):
                                key = engine._click_snap_key(button, x - left, y - top)
                        shifted_snaps[key] = picture
                    changes["click_snaps"] = shifted_snaps
        except ValueError as exc:
            name = act.get("name") or "액션"
            return {"status": "error", "message": f"‘{name}’의 {exc}을(를) 확인한 뒤 다시 변환하세요."}
        updates.append((aid, act, changes))

    if updates:
        save_snapshot()
        for aid, act, changes in updates:
            act.update(changes)
            _scenes.edit(aid, act, None)
    converted = len(updates)

    broadcast_status(f"{converted}개 액션을 창 기준 좌표로 변환했습니다")
    broadcast_state_update()
    return {"status": "ok", "converted_count": converted,
            "shared_with_other_cycles": sorted(shared)}

@app.get("/api/window/list")
def list_windows():
    """보이는+제목 있는 모든 최상위 창 (창 선택 드롭다운 폴백용 - 완전히 가려졌거나 최소화된
    창은 클릭으로 고를 수 없어서 목록이 필요하다). Ornel 자신은 뺀다: 자기 자신에게
    바인딩하는 건 의미가 없고, 자동 정렬이 앱 창을 끌고 다니는 사고만 만든다."""
    wins = window_utils.find_windows("", exclude_pid=os.getpid())
    return {"windows": [{"title": w["title"], "process_name": w["process_name"]} for w in wins]}

@app.get("/api/inspect/point")
def inspect_point(x: Optional[int] = None, y: Optional[int] = None,
                  ocr: bool = True, ocr_radius: int = 60):
    """🔎 대상 탐색기 - 화면의 한 지점에 **무엇이 있는지** 한 번에 모아 돌려준다.

    좌표 편집기가 "어디인가?"를 다룬다면 이쪽은 "거기에 뭐가 있는가?"를 다룬다. 자동화가
    실패했을 때 사용자가 알아야 하는 것은 좌표가 아니라 그 자리에 있는 것의 정체다 -
    창 제목이 바뀐 것인지, 컨트롤이 다른 것인지, 색이 달라진 것인지.

    **새로 만든 것이 거의 없다.** 창 정보(window_utils), 화면 캡처(engine._grab_screen),
    OCR(perform_ocr)은 이미 다 있었고 서로 이어져 있지 않았을 뿐이다.
    """
    # x/y를 안 주면 **지금 마우스가 있는 곳**을 본다. 화면(브라우저)은 자기 창 밖의 포인터
    # 위치를 알 수 없으므로, 포인터를 따라다니는 탐색은 이쪽에서 읽어야 한다
    # (F8 좌표 캡처가 서버 훅으로 도는 것과 같은 이유다).
    if x is None or y is None:
        try:
            import mouse
            x, y = mouse.get_position()
        except Exception as exc:
            return {"status": "error",
                    "message": f"마우스 위치를 읽지 못했습니다: {type(exc).__name__}: {exc}"}

    result = {"status": "ok", "point": {"x": int(x), "y": int(y)}}

    try:
        top_hwnd = window_utils.window_from_point(x, y)
        info = window_utils.get_window_info(top_hwnd) if top_hwnd else None
        if info:
            info["class_name"] = window_utils.window_class(top_hwnd)
            rect = window_utils.get_client_rect_on_screen(top_hwnd)
            if rect:
                info["client_rect"] = list(rect)
                # 창 기준(상대) 좌표. 창이 움직여도 같은 곳을 가리키는 값이라,
                # 사용자가 좌표를 고를 때 절대 좌표보다 이쪽이 나은 경우가 많다.
                info["client_point"] = [int(x) - rect[0], int(y) - rect[1]]
            result["window"] = info
    except Exception as exc:
        result["window_error"] = f"{type(exc).__name__}: {exc}"

    try:
        result["control"] = window_utils.control_from_point(x, y)
    except Exception as exc:
        result["control_error"] = f"{type(exc).__name__}: {exc}"

    # 픽셀 색과 주변 글자. 화면을 한 번만 캡처해 둘 다에 쓴다.
    try:
        screenshot, ox, oy = engine._grab_screen()
        px, py = int(x) - ox, int(y) - oy
        if 0 <= px < screenshot.width and 0 <= py < screenshot.height:
            pixel = screenshot.convert("RGB").getpixel((px, py))
            result["pixel"] = {
                "rgb": list(pixel),
                "hex": "#%02X%02X%02X" % pixel,
            }
        if ocr:
            radius = max(10, min(int(ocr_radius), 400))
            box = (max(0, px - radius), max(0, py - radius // 2),
                   min(screenshot.width, px + radius),
                   min(screenshot.height, py + radius // 2))
            if box[2] > box[0] and box[3] > box[1]:
                from macro_core import perform_ocr
                text = (perform_ocr(screenshot.crop(box)) or "").strip()
                result["ocr"] = {"text": text, "radius": radius}
    except Exception as exc:
        result["screen_error"] = f"{type(exc).__name__}: {exc}"

    return result


@app.get("/api/ocr/languages")
def ocr_languages():
    """이 PC가 화면의 한글을 읽을 수 있는지. 조건·화면 인식 클릭·변수에 값 저장 창이 **만들 때**
    미리 경고하려고 부른다 - 실행해 보고 안 걸린 뒤에 알면 이미 헛수고를 한 뒤다.
    판단은 macro_core.ocr_language_status 한 곳에서 한다(실행 중 안내와 같은 답).

    GET이라 데스크톱 창 확인을 걸지 않는다 - 브라우저는 같은 출처 GET에 Origin을
    안 붙여서, 걸면 앱 화면 자신이 막힌다(prompt-schedules 목록과 같은 이유)."""
    from macro_core import ocr_language_status
    return ocr_language_status()


@app.get("/api/window/pick")
def pick_window(timeout: float = 15.0, request: Request = None):
    """클릭으로 창 선택: 메인 창을 최소화하고, 다음 좌클릭이 떨어진 창의 제목/프로세스명을
    돌려준다 (ESC 또는 timeout초 경과 시 취소). 이 앱의 기존 '화면에서 직접 지정' 흐름
    (F8 캡처, 드래그 영역 캡처)과 같은 상호작용 언어다.

    임시 훅은 어떤 경로로 끝나든 finally에서 반드시 해제한다 - 남은 저수준 훅이 시스템
    입력 전체를 막는 사고를 이 프로젝트에서 이미 겪었다. 동기 def 엔드포인트라 FastAPI
    스레드풀에서 블록해도 이벤트 루프는 멀쩡하다."""
    # 창을 최소화하고 전역 마우스·키보드 훅을 거는 조회 - 앱 화면 표식이 있어야 하고, 대기는 30초까지만.
    denied = _not_app_read(request) if request is not None else None
    if denied:
        return denied
    timeout = max(1.0, min(float(timeout or 15.0), 30.0))
    global webview_window
    import threading
    import mouse, keyboard
    result = {}
    done = threading.Event()

    def _on_mouse(event):
        if isinstance(event, mouse.ButtonEvent) and event.button == mouse.LEFT and event.event_type == mouse.DOWN:
            try:
                mx, my = mouse_event_point(event, mouse)
                hwnd = window_utils.window_from_point(mx, my)
                info = window_utils.get_window_info(hwnd) if hwnd else None
                if info:
                    result.update(info)
            finally:
                done.set()

    def _on_key(event):
        if getattr(event, "event_type", "") == "down" and str(getattr(event, "name", "")).lower() in ("esc", "escape"):
            done.set()

    if webview_window:
        try: _minimize_user_window()
        except Exception: pass
    broadcast_status("바인딩할 프로그램 창을 클릭하세요 (취소: ESC)")

    mh = mouse.hook(_on_mouse)
    kh = keyboard.hook(_on_key)
    try:
        done.wait(timeout=timeout)
    finally:
        try: mouse.unhook(mh)
        except Exception: pass
        try: keyboard.unhook(kh)
        except Exception: pass
        _restore_user_window()

    if result.get("title"):
        broadcast_status(f"창 선택됨: {result['title']}")
        return {"status": "ok", "title": result["title"], "process_name": result.get("process_name", "")}
    broadcast_status("창 선택이 취소되었습니다")
    return {"status": "cancelled"}

class SelectCycleRequest(BaseModel):
    cycle_index: int

@app.post("/api/cycle/select")
def select_cycle(req: SelectCycleRequest):
    with _RECORD_REVIEW_DOCUMENT_LOCK:
        if not 0 <= req.cycle_index < len(engine.cycles):
            return {"status": "error"}
        if engine.current_cycle_idx != req.cycle_index:
            engine.current_cycle_idx = req.cycle_index
            if getattr(engine, "_pending_record_review", None) is not None:
                engine._pending_record_review = None
        broadcast_state_update()
        return {"status": "selected"}

class CycleActionAddRequest(BaseModel):
    cycle_index: int
    action_id: str

@app.post("/api/cycle/action/add")
def add_action_to_cycle(req: CycleActionAddRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        if req.action_id in engine.actions:
            save_snapshot()
            cyc = engine.cycles[req.cycle_index]
            if "actions" not in cyc:
                cyc["actions"] = []
            
            step = {
                "action_id": req.action_id,
                "interval": 1.0,
                "interval_unit": "s",
                "interval_mode": "fixed",
                "interval_min": 0.5,
                "interval_max": 2.0,
                "interval_min_unit": "s",
                "interval_max_unit": "s",
                "loop_mode": "count",
                "loop_count": 1,
                "loop_duration": 60.0,
                "loop_duration_unit": "s"
            }
            cyc["actions"].append(step)
            broadcast_status("사이클에 액션 조립됨")
            broadcast_state_update()
            return {"status": "added"}
    return {"status": "error"}

class CycleTriggerAddRequest(BaseModel):
    cycle_index: int
    condition_index: int
    # 트리거 설정 창에서 만들 때는 설정과 위치를 **같은 요청**으로 보낸다 - 추가와 설정을 두 번에
    # 나눠 보내면 실행 취소가 두 번 필요하고(첫 번째는 설정만 되돌린다), 설정이 거절되면 기본값
    # 트리거가 남는다. after_trigger를 안 보내면 예전과 똑같이 맨 끝에 기본값으로 붙인다.
    target_step_index: int = -1
    timeout: Optional[float] = None
    timeout_unit: str = "s"
    after_trigger: Optional[str] = None
    not_detected_action: Optional[str] = None
    var_edit_name: Optional[str] = None
    var_edit_operator: Optional[str] = None
    var_edit_value: Optional[float] = None
    var_edit_expression: Optional[str] = None
    var_edit_text: Optional[str] = None      # 텍스트 저장(settext)의 글자
    new_order: Optional[str] = None
    change_order_loop_mode: Optional[str] = None
    change_order_loop_val: Optional[float] = None    # '시간 지정(초)'는 2.5초도 된다(엔진·실행 순서 트리거와 같다)
    sequence_tasks: Optional[List[Dict[str, Any]]] = None
    after_sequence: Optional[str] = None     # 액션 하나 실행 뒤: resume | break_cycle | stop
    check_once: Optional[bool] = None        # 🔀 조건 분기: 기다리지 않고 한 번만 확인(맞으면/아니면)
    nd_sequence_tasks: Optional[List[Dict[str, Any]]] = None   # '아니면 → 액션 하나 실행'
    nd_after_sequence: Optional[str] = None
    remote_alert_on_trigger: Optional[bool] = None


# ── 사이클 트리거와 짝 trigger_end ────────────────────────────────────────────────
# 트리거 스텝 뒤에는 구조용 trigger_end가 짝으로 붙는다(엔진은 건너뛰고, 블록 모드와 .ams가
# 트리거의 몸통이 어디서 끝나는지 아는 데 쓴다). 짝은 블록 모드(blocks.js buildBlockChain)와
# **같은 규칙**으로 찾는다: 트리거부터 앞으로 세며 trigger면 +1, trigger_end면 -1, 0이 되는
# trigger_end. 짝이 없는 옛 트리거는 트리거 하나만 다룬다(없는 짝을 지어내지 않는다).
# 트리거만 옮기거나 지우면 짝이 엉뚱한 자리에 남아, 블록 모드·스크립트가 실제와 다른 묶음을 그린다.
_STEP_MARKERS = ("trigger_end", "record_group_start", "record_group_end")


def _step_kind(step):
    return step.get("type") if isinstance(step, dict) else None


def _trigger_end_index(steps, trigger_index):
    depth = 0
    for j in range(trigger_index, len(steps)):
        kind = _step_kind(steps[j])
        if kind == "trigger":
            depth += 1
        elif kind == "trigger_end":
            depth -= 1
            if depth == 0:
                return j
    return None


def _trigger_pair_indices(steps, trigger_index):
    end = _trigger_end_index(steps, trigger_index)
    return {trigger_index} if end is None else {trigger_index, end}


def _move_trigger_pair(steps, trigger_index, before_index):
    """트리거(와 짝 trigger_end)를 before_index 자리 스텝 **앞**으로 옮긴다(len이면 맨 끝).
    짝은 트리거 바로 뒤에 붙여 함께 옮긴다 - 옛 몸통에 있던 스텝은 제자리에 남는다(엔진에게 그것들은
    원래부터 트리거와 무관하게 도는 형제다). 옮겼으면 True."""
    moving = _trigger_pair_indices(steps, trigger_index)
    before_index = max(0, min(int(before_index), len(steps)))
    if before_index in moving:
        return False
    block = [steps[i] for i in sorted(moving)]
    rest = [s for i, s in enumerate(steps) if i not in moving]
    pos = sum(1 for i in range(before_index) if i not in moving)
    steps[:] = rest[:pos] + block + rest[pos:]
    return True

def _custom_order_refusal(after_by_cycle):
    """order="1-3"처럼 **줄 번호**로 순서를 정한 사이클의 줄을 바꾸면 번호가 다른 액션을 가리키는가. 그러면 거절할 답, 아니면 None.

    after_by_cycle: {사이클 번호: 바꾼 뒤의 줄 목록}. 번호는 켜진 줄만 센 것이라 앞줄을 빼거나 끄기만 해도 밀린다.
    남은 줄이 원래 순서대로 돌면(맨 끝에 추가, 마지막 줄 빼기·끄기·다시 켜기, 줄 설정만 바꾸기) 막지 않는다."""
    from script_v2_writer import _effective_order, _runtime_steps

    def kind(step):
        return step.get("type") or "action", step.get("action_id")

    def plain(step):
        return {key: value for key, value in step.items() if key != "enabled"}

    for index, after in after_by_cycle.items():
        cycle = engine.cycles[index]
        order = str(cycle.get("action_order_str") or "").strip()
        if not order:
            continue
        was = _runtime_steps(cycle.get("actions") or [], engine.actions)
        now = _runtime_steps(after, engine.actions)
        source, left = [None] * len(now), list(range(len(was)))      # 바꾼 뒤의 줄마다 원래 몇 번째 줄이었는지
        for same in (lambda a, b: plain(a) == plain(b), lambda a, b: kind(a) == kind(b)):
            for j, step in enumerate(now):
                found = next((i for i in left if same(was[i], step)), None) if source[j] is None else None
                if found is not None:
                    source[j] = found
                    left.remove(found)
        wanted = [i for i in _effective_order(order, len(was)) if i in source]
        # 새로 들어온 줄(None)은 빼고 본다 - 순서의 마지막 줄을 껐다가 다시 켜는 것까지 막지 않게.
        if [source[j] for j in _effective_order(order, len(now)) if source[j] is not None] != wanted:
            name = cycle.get("name") or f"사이클 {index + 1}"
            return {"status": "error", "reason": "custom_order",
                    "message": f"'{name}' 사이클은 사용자 지정 순서로 실행되므로, 이렇게 변경하면 다른 액션이 실행됩니다. "
                               "스크립트 모드에서 그 사이클의 order=를 삭제한 뒤 다시 시도하세요."}
    return None


@app.post("/api/cycle/trigger/add")
def add_trigger_to_cycle(req: CycleTriggerAddRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        if 0 <= req.condition_index < len(engine.conditions):
            with_settings = req.after_trigger is not None
            if with_settings:
                if req.timeout is None:
                    req.timeout = 0.0
                if req.not_detected_action is None:
                    req.not_detected_action = "skip"
                settings_error = _cycle_trigger_settings_error(req)
                if settings_error is not None:
                    return settings_error
            cyc = engine.cycles[req.cycle_index]
            after = [*(cyc.get("actions") or []), {"type": "trigger"}, {"type": "trigger_end"}]
            if 0 <= req.target_step_index < len(after) - 2:
                _move_trigger_pair(after, len(after) - 2, req.target_step_index)
            if refusal := _custom_order_refusal({req.cycle_index: after}):
                return refusal
            save_snapshot()
            if "actions" not in cyc:
                cyc["actions"] = []

            step = {
                "type": "trigger",
                "cond_index": req.condition_index  # execution reads "cond_index" (see _execute_trigger_block)
            }
            if with_settings:
                _apply_cycle_trigger_settings(step, req)
            cyc["actions"].append(step)
            # 짝이 되는 끝 표시. 엔진은 이것을 그냥 건너뛰지만(순수 구조 표시),
            # **블록 모드는 이것으로 트리거의 몸통이 어디서 끝나는지 안다.**
            # 없으면 blocks.js의 buildBlockChain이 짝을 못 찾아 j가 끝까지 가고,
            # **뒤따르는 모든 스텝이 트리거 안에 들어간 것처럼 그려진다** - 실제로는
            # 조건과 무관하게 늘 도는 액션들인데 화면은 반대로 말한다.
            # 블록 모드(flattenBodyToSteps)와 .ams 파서는 처음부터 이 짝을 넣고 있었다.
            cyc["actions"].append({"type": "trigger_end"})
            # 위치를 골라 만들었으면 그 스텝 앞으로 짝째 옮긴다(수정과 같은 규칙, -1 = 맨 끝 그대로).
            steps = cyc["actions"]
            new_index = len(steps) - 2
            if req.target_step_index != -1 and req.target_step_index != new_index:
                if 0 <= req.target_step_index < new_index:
                    _move_trigger_pair(steps, new_index, req.target_step_index)
                    # 꺼 둔 녹화를 자르고 그 사이에 넣었으면 대기도 끈다 - 대기만 켜져 있으면 꺼 둔 자리에서 그림을 기다린다.
                    around = steps[max(req.target_step_index - 1, 0):req.target_step_index] \
                        + steps[req.target_step_index + 2:req.target_step_index + 3]
                    if len(around) == 2 and all(
                            isinstance(near, dict) and not _macro_core.step_is_enabled(near)
                            and (engine.actions.get(near.get("action_id")) or {}).get("type") == "record" for near in around):
                        step["enabled"] = False
            broadcast_status("사이클에 트리거 조립됨")
            broadcast_state_update()
            return {"status": "added"}
    return {"status": "error"}


# 🔢 변수 조작 스텝(type: "variable_edit"). 엔진·블록 모드·.ams에는 처음부터 있었는데
# 고급 모드에는 만들 곳도, 보이는 곳도 없었다 - 블록이나 스크립트로 넣은 스텝이 사이클
# 목록에 한 줄도 안 그려진 채 실행만 됐다. 연산자는 .ams의 `var` 문과 같은 목록이다
# (script_format._VAR_STMT_OPERATORS + ":=" 수식). 다른 값을 받으면 저장은 되는데
# 스크립트로 내보낼 때 조용히 "="로 바뀌므로 여기서 막는다.
VAR_STEP_OPERATORS = ("=", "+", "-", "*", "/", "%", "expr", "settext")


class CycleVarStepRequest(BaseModel):
    cycle_index: int
    step_index: Optional[int] = None   # edit에서만 쓴다
    var_edit_name: str
    var_edit_operator: str = "="
    var_edit_value: Optional[float] = 0
    var_edit_expression: Optional[str] = None
    var_edit_text: Optional[str] = None


def _build_var_step(req: CycleVarStepRequest):
    name = (req.var_edit_name or "").strip()
    if not name:
        return None, "변경할 변수 이름을 입력해 주세요."
    if any(ch.isspace() for ch in name):
        return None, "변수 이름에는 공백을 사용할 수 없습니다."
    op = req.var_edit_operator
    if op not in VAR_STEP_OPERATORS:
        return None, f"알 수 없는 변수 연산입니다: {op}"
    step = {"type": "variable_edit", "var_edit_name": name, "var_edit_operator": op}
    if op == "expr":
        expression = (req.var_edit_expression or "").strip()
        if not expression:
            return None, "수식을 입력해 주세요. 예: ${횟수} + 1"
        try:
            validate_variable_expression(expression)
        except VariableExpressionError as exc:
            return None, f"수식이 올바르지 않습니다: {exc}"
        step["var_edit_expression"] = expression
    elif op == "settext":
        step["var_edit_text"] = req.var_edit_text or ""
    else:
        value = req.var_edit_value if req.var_edit_value is not None else 0
        if op in ("/", "%") and float(value) == 0:
            return None, "0으로 나눌 수 없습니다."
        step["var_edit_value"] = float(value)
    return step, None


@app.post("/api/cycle/var_step/add")
def add_var_step_to_cycle(req: CycleVarStepRequest):
    if not 0 <= req.cycle_index < len(engine.cycles):
        return {"status": "error", "message": "사이클을 찾을 수 없습니다."}
    step, error = _build_var_step(req)
    if error:
        return {"status": "error", "message": error}
    save_snapshot()
    engine.cycles[req.cycle_index].setdefault("actions", []).append(step)
    broadcast_status("사이클에 변수 조작 액션을 추가했습니다.")
    broadcast_state_update()
    return {"status": "added"}


@app.post("/api/cycle/var_step/edit")
def edit_var_step_in_cycle(req: CycleVarStepRequest):
    if not 0 <= req.cycle_index < len(engine.cycles):
        return {"status": "error", "message": "사이클을 찾을 수 없습니다."}
    steps = engine.cycles[req.cycle_index].get("actions", [])
    if req.step_index is None or not 0 <= req.step_index < len(steps):
        return {"status": "error", "message": "액션을 찾을 수 없습니다."}
    old = steps[req.step_index]
    if not isinstance(old, dict) or old.get("type") != "variable_edit":
        return {"status": "error", "message": "변수 조작 액션이 아닙니다."}
    step, error = _build_var_step(req)
    if error:
        return {"status": "error", "message": error}
    # 꺼둔 상태와 블록 모드가 붙여 둔 이름표는 이 창이 다루지 않으므로 그대로 옮긴다.
    for key in ("enabled", "name"):
        if key in old:
            step[key] = old[key]
    save_snapshot()
    steps[req.step_index] = step
    broadcast_status("변수 조작 액션을 수정했습니다.")
    broadcast_state_update()
    return {"status": "edited"}

class CycleActionRemoveRequest(BaseModel):
    cycle_index: int
    action_index_in_cycle: int

@app.post("/api/cycle/action/remove")
def remove_action_from_cycle(req: CycleActionRemoveRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        a_ids = engine.cycles[req.cycle_index].get("actions", [])
        if 0 <= req.action_index_in_cycle < len(a_ids):
            # 트리거를 빼면 짝 trigger_end도 같이 뺀다(고아로 남지 않게).
            removing = ({req.action_index_in_cycle}
                        if _step_kind(a_ids[req.action_index_in_cycle]) != "trigger"
                        else _trigger_pair_indices(a_ids, req.action_index_in_cycle))
            after = [s for i, s in enumerate(a_ids) if i not in removing]
            if refusal := _custom_order_refusal({req.cycle_index: after}):
                return refusal
            save_snapshot()
            a_ids[:] = after
            broadcast_status("사이클에서 액션 제외됨")
            broadcast_state_update()
            return {"status": "removed"}
    return {"status": "error"}

class CycleStepEnabledRequest(BaseModel):
    cycle_index: int
    step_index: int
    enabled: bool

@app.post("/api/cycle/step/set_enabled")
def set_cycle_step_enabled(req: CycleStepEnabledRequest):
    """스텝을 삭제하지 않고 "잠깐 꺼두기". 블록 모드에만 있던 비활성화를 고급/스크립트에서도
    쓸 수 있게 한 것이고, 무엇보다 이제 그 상태가 저장 파일까지 왕복한다(예전엔 블록에서 끄면
    동기화 때 스텝이 통째로 사라졌다). 활성이 기본이라 enabled=True면 필드를 아예 지운다 -
    이 필드를 모르는 옛 파일/코드와 구조적으로 같은 모양을 유지하기 위해서다."""
    if 0 <= req.cycle_index < len(engine.cycles):
        steps = engine.cycles[req.cycle_index].get("actions", [])
        if 0 <= req.step_index < len(steps):
            step = steps[req.step_index]
            if not isinstance(step, dict):
                return {"status": "error", "message": "이 액션은 켜고 끌 수 없는 이전 형식입니다."}
            after = [*steps[:req.step_index], dict(step, enabled=req.enabled), *steps[req.step_index + 1:]]
            if refusal := _custom_order_refusal({req.cycle_index: after}):
                return refusal
            save_snapshot()
            if req.enabled:
                step.pop("enabled", None)
            else:
                step["enabled"] = False
            broadcast_status("액션을 다시 켰습니다." if req.enabled else "액션을 껐습니다(삭제되지 않음).")
            broadcast_state_update()
            return {"status": "ok", "enabled": req.enabled}
    return {"status": "error"}

class CycleActionMoveRequest(BaseModel):
    cycle_index: int
    from_index: int
    to_index: int

@app.post("/api/cycle/action/move")
def move_action_in_cycle(req: CycleActionMoveRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        a_ids = engine.cycles[req.cycle_index].get("actions", [])
        if 0 <= req.from_index < len(a_ids) and 0 <= req.to_index < len(a_ids):
            after = list(a_ids)
            if _step_kind(a_ids[req.from_index]) == "trigger" and req.from_index != req.to_index:
                # 트리거는 짝 trigger_end와 함께 옮긴다. 화면에 안 보이는 구조 표시(짝 자신·다른
                # 트리거의 끝·녹화 묶음)를 기준으로 삼으면 눈에 보이는 순서가 안 바뀌므로 건너뛴다.
                pair = _trigger_pair_indices(after, req.from_index)
                if req.to_index > req.from_index:
                    anchor = req.to_index if req.to_index not in pair else max(pair) + 1
                    while anchor < len(a_ids) and _step_kind(a_ids[anchor]) in _STEP_MARKERS:
                        anchor += 1
                    before = min(anchor + 1, len(a_ids))
                else:
                    before = req.to_index
                    while before > 0 and _step_kind(a_ids[before]) in _STEP_MARKERS:
                        before -= 1
                _move_trigger_pair(after, req.from_index, before)
            else:
                after.insert(req.to_index, after.pop(req.from_index))
            if refusal := _custom_order_refusal({req.cycle_index: after}):
                return refusal
            save_snapshot()
            a_ids[:] = after
            broadcast_state_update()
            return {"status": "moved"}
    return {"status": "error"}

class CycleStepsReplaceRequest(BaseModel):
    cycle_index: int
    steps: List[Dict[str, Any]]

@app.post("/api/cycle/steps/replace")
def replace_cycle_steps(req: CycleStepsReplaceRequest):
    """Replaces a cycle's entire step list in one call (mirrors the
    /api/settings/global_sequence pattern). Used by block mode, which rebuilds a
    cycle's whole step order/settings client-side from the block tree rather than
    issuing one add/remove/move call per change."""
    if 0 <= req.cycle_index < len(engine.cycles):
        for step in req.steps:
            if isinstance(step, dict) and step.get("var_edit_operator") == "expr":
                try:
                    validate_variable_expression(step.get("var_edit_expression") or "")
                except VariableExpressionError as exc:
                    return JSONResponse(status_code=400, content={
                        "status": "error", "reason": "invalid_variable_expression",
                        "message": str(exc),
                    })
        if refusal := _custom_order_refusal({req.cycle_index: req.steps}):
            return refusal
        save_snapshot()
        engine.cycles[req.cycle_index]["actions"] = _fix_loop_counts(req.steps)
        broadcast_state_update()
        return {"status": "replaced"}
    return {"status": "error"}

class ActionSplitRecordingRequest(BaseModel):
    cycle_index: int
    step_index: int
    # 보냈을 때만 견준다 - 누르는 사이 줄이 밀렸거나 다른 매크로가 열렸으면 자리 번호가 다른 녹화를 가리킨다.
    action_id: Optional[str] = None
    opened_seq: Optional[StrictInt] = None


def _split_row_changed(req):
    """나누려던 그 녹화가 그 자리에 없으면 사용자에게 보일 답, 맞으면 None."""
    steps = engine.cycles[req.cycle_index].get("actions", []) if 0 <= req.cycle_index < len(engine.cycles) else []
    step = steps[req.step_index] if 0 <= req.step_index < len(steps) else None
    there = step.get("action_id") if isinstance(step, dict) else step
    if (req.opened_seq in (None, _OPENED_SEQ[0])) and req.action_id in (None, there):
        return None
    return {"status": "error", "message": "분리하려던 녹화의 위치가 변경됐습니다. 목록을 확인하고 다시 분리하세요."}

@app.post("/api/action/split_recording")
@_record_review_document_change()
def split_recording(req: ActionSplitRecordingRequest):
    """Splits a screen-recorded ("record" type) action step into an ordered run of homogeneous,
    block/script-mode-compatible actions wrapped in a record_group marker pair - see
    MacroEngine.split_record_action. Opt-in (a button next to the step, not automatic on
    recording stop) so it never changes existing recording behavior unless the user asks for it;
    undo/redo (save_snapshot) covers reversibility."""
    if changed := _split_row_changed(req):
        return changed
    if engine._runs_in_custom_order(req.cycle_index):
        return {"status": "error", "message": engine.CUSTOM_ORDER_REFUSAL}
    before = _capture_snapshot()
    result = engine.split_record_action(req.cycle_index, req.step_index)
    if not result:
        return {"status": "error", "message": "분할할 수 없습니다. 녹화 편집에서 입력 좌표와 드래그 경로를 확인하세요. 각 드래그에는 시작과 끝이 필요합니다."}
    save_snapshot(before)
    # 옮긴 것과 못 옮긴 것을 함께 말한다. 쪼개기는 구조만 바꾸는 일로 보이는데 스텝에
    # 걸어 둔 설정이 조용히 빠지면, 사용자는 쪼갠 것만으로 매크로가 다르게 도는 것을
    # 보고도 원인을 이 버튼과 잇지 못한다.
    꼬리 = ""
    if result.get("carried"):
        꼬리 += f" ({', '.join(result['carried'])}은(는) 그대로 이동했습니다)"
    if result.get("dropped"):
        꼬리 += f" — {', '.join(result['dropped'])}은(는) 이동할 위치가 없어 빠졌습니다"
    broadcast_status(
        f"화면 녹화가 {result['group_count']}개 동작으로 분할됨: {result['label']}{꼬리}")
    broadcast_state_update()
    return {"status": "split", **result}

class ActionSplitRecordingAtRequest(ActionSplitRecordingRequest):
    at: int


@app.post("/api/action/split_recording_at")
@_record_review_document_change()
def split_recording_at(req: ActionSplitRecordingAtRequest):
    """녹화 편집기의 '지운 자리'에서 녹화를 앞뒤 둘로 나눈다(MacroEngine.split_record_action_at).
    사용자가 그 사이에 기다리기·AI 판단을 넣을 수 있게 하는 것이 목적이다. 되돌리기(save_snapshot)로 돌아간다."""
    if changed := _split_row_changed(req):
        return changed
    before = _capture_snapshot()
    result, refusal = engine.split_record_action_at(req.cycle_index, req.step_index, req.at)
    if not result:
        return {"status": "error", "message": refusal or "녹화를 분리하지 못했습니다."}
    # 장면 사진도 앞뒤 녹화에 나눠 잇는다(2026-12-22). 빠져 있어서 자르기만 하면 뒤 녹화의 장면이 사라졌다.
    aid = result["source_id"]
    _scenes.split_wait_links(aid, before["actions"][aid], result, req.at, engine.actions)
    save_snapshot(before)
    if result["retry_moved"]:
        broadcast_status(f"녹화를 분리함: '{result['head_name']}' / '{result['tail_name']}' (성공 확인은 뒤 녹화에 남겼습니다)")
    else:
        broadcast_status(f"녹화를 분리함: '{result['head_name']}' / '{result['tail_name']}'")
    broadcast_state_update()
    return {"status": "split", **result}

# --- Action Management ---

class ActionDeleteRequest(BaseModel):
    action_id: str

class ActionTestRunRequest(BaseModel):
    action_id: str
    cycle_index: Optional[int] = None   # 창 바인딩 문맥을 쓸 사이클(상대 좌표 액션용)

@app.post("/api/action/test_run")
def test_run_action(req: ActionTestRunRequest):
    """액션 하나만 1회 실행. 실제 입력이 나가므로 별도 스레드에서 돌린다 - 화면 녹화처럼
    긴 액션이면 HTTP 요청이 그 시간만큼 붙잡히기 때문. 결과는 상태 메시지로 알린다."""
    with _RUN_START_LOCK:
        if recording_media.preview_open():
            return {"status": "error", "reason": "input_busy",
                    "message": "장면 미리보기를 닫은 뒤 매크로를 실행하세요."}
        if _any_macro_running():
            return {"status": "error", "reason": "input_busy",
                    "message": "매크로 또는 다른 액션 테스트가 실행 중입니다."}
        if _recording_active_or_starting():
            return {"status": "error", "reason": "recording_active",
                    "message": "녹화 준비 또는 녹화 중에는 테스트할 수 없습니다."}
        if _coordinate_capture_active():
            return {"status": "error", "reason": "capture_active",
                    "message": "좌표·키 입력 캡처 중에는 액션을 테스트할 수 없습니다. ESC로 캡처를 종료하세요."}
        auxiliary_conflict = _auxiliary_input_conflict()
        if auxiliary_conflict:
            reason, message = auxiliary_conflict
            return {"status": "error", "reason": reason, "message": message}
        if req.action_id not in engine.actions:
            return {"status": "error", "message": "액션을 찾을 수 없습니다."}
        _ACTION_TEST_ACTIVE.set()

    def _run():
        try:
            engine.test_run_action(req.action_id, req.cycle_index)
        finally:
            _ACTION_TEST_ACTIVE.clear()
            broadcast_state_update()

    import threading as _th
    try:
        _th.Thread(target=_run, daemon=True).start()
    except Exception as e:
        _ACTION_TEST_ACTIVE.clear()
        engine._log_and_notify("액션 테스트 스레드 시작 실패", e)
        return {"status": "error", "reason": "thread_start_failed",
                "message": "액션 테스트를 시작하지 못했습니다."}
    return {"status": "started"}

@app.post("/api/action/delete")
@_record_review_document_change()
def delete_action(req: ActionDeleteRequest):
    aid = req.action_id
    if aid not in engine.actions:
        return {"status": "error", "message": "액션을 찾을 수 없습니다."}
    if refusal := _custom_order_refusal(_steps_without_actions({aid})):
        return refusal
    save_snapshot()
    _delete_action_everywhere(aid)
    broadcast_status("액션 삭제됨")
    broadcast_state_update()
    return {"status": "deleted"}


def _steps_without_actions(ids):
    """그 액션들을 지우면 남을 사이클별 줄 목록."""
    return {i: [s for s in cyc.get("actions") or [] if not (isinstance(s, dict) and s.get("action_id") in ids)]
            for i, cyc in enumerate(engine.cycles)}


def _steps_without_conditions(indices):
    """그 조건들을 지우면 남을 사이클별 줄 목록(그 조건의 트리거가 빠진다)."""
    return {i: [s for s in cyc.get("actions") or []
                if not (_step_kind(s) == "trigger" and s.get("cond_index") in indices)]
            for i, cyc in enumerate(engine.cycles)}


def _delete_action_everywhere(aid):
    """액션 하나를 풀에서 지우고, 그 액션을 쓰던 사이클 스텝·트리거 참조도 걷어낸다.
    액션 탭의 🗑와 🗑 전체 삭제가 같이 쓴다."""
    del engine.actions[aid]
    if aid in engine.action_order:
        engine.action_order.remove(aid)
    for cyc in engine.cycles:
        if "actions" in cyc:
            for step in cyc["actions"]:
                if isinstance(step, dict) and step.get("type") == "trigger":
                    _remove_trigger_action_references(step, aid)
            # Old save files may still store a cycle action as its bare action-id string.
            # Markers and newer steps are dictionaries, so handle both shapes without calling
            # .get() on a string halfway through an otherwise successful deletion.
            cyc["actions"] = [
                step for step in cyc["actions"]
                if not (step == aid if isinstance(step, str)
                        else isinstance(step, dict) and step.get("action_id") == aid)
            ]
    for item in getattr(engine, "global_sequence", []):
        if isinstance(item, dict) and item.get("type") == "trigger":
            _remove_trigger_action_references(item, aid)
    for monitor in getattr(engine, "global_monitors", []):
        _remove_trigger_action_references(monitor, aid)


class ActionCreateRequest(BaseModel):
    action_type: str  # single/right/multi/drag/scroll_up/scroll_down/key_down
    coords: list      # list of [x, y] pairs
    cycle_index: Optional[int] = None  # if given, also appended as a step to this cycle
    key: Optional[str] = None
    modifiers: Optional[list] = None
    drag_duration: Optional[float] = None
    scroll_amount: Optional[int] = None
    use_fixed_position: Optional[bool] = None
    buttons: Optional[list] = None  # per-point button for a "multi" action (block mode's BTN field)
    input_mode: Optional[str] = None  # "background" = 창에 직접 메시지 전송 (기능 #2)
    # "화면 인식 클릭"(find_click): 실행 시점에 화면에서 이미지/텍스트를 찾아 그 위치를 클릭.
    target_type: Optional[str] = None       # "image" | "text"
    images: Optional[List[str]] = None      # base64 PNG 목록(조건과 동일 형식)
    texts: Optional[List[str]] = None
    threshold: Optional[float] = None
    search_regions: Optional[List[List[int]]] = None
    click_mode: Optional[str] = None        # "best" | "all"
    click_button: Optional[str] = None      # "left" | "right" | "middle"
    not_found_action: Optional[str] = None  # "skip" | "stop"
    # 지정 시간 반복: repeat_mode="duration"이면 repeat_duration 동안 계속 스캔하며 클릭.
    repeat_mode: Optional[str] = None        # "once" | "duration"
    repeat_duration: Optional[float] = None
    repeat_duration_unit: Optional[str] = None  # "ms" | "s" | "m" | "h"
    scan_interval: Optional[float] = None    # 반복 모드에서 재스캔 간격(초)
    # ▶️ 프로그램 실행 액션(type="launch")
    path: Optional[str] = None
    args: Optional[str] = None
    # 🔁 실패하면 다시 시도 (_apply_retry_fields로 반영)
    retry_enabled: Optional[bool] = None
    retry_cond_index: Optional[int] = None
    retry_expect: Optional[str] = None       # "appear"(나타나면 성공) | "disappear"(사라지면 성공)
    retry_timeout: Optional[float] = None
    retry_timeout_unit: Optional[str] = None
    retry_max: Optional[int] = None
    retry_on_fail: Optional[str] = None      # "continue" | "stop" | "break_cycle"


def _validated_request_coords(raw_coords):
    """Normalize API coordinate pairs while preserving negative multi-monitor coordinates."""
    if not isinstance(raw_coords, (list, tuple)):
        return None
    result = []
    for coord in raw_coords:
        if not isinstance(coord, (list, tuple)) or len(coord) != 2:
            return None
        x, y = coord
        if (isinstance(x, bool) or isinstance(y, bool)
                or not isinstance(x, (int, float)) or not isinstance(y, (int, float))):
            return None
        if (x != x or y != y or x in (float("inf"), float("-inf"))
                or y in (float("inf"), float("-inf"))):
            return None
        result.append((x, y))
    return result


def _coords_from_text(points):
    """글자로 적힌 숫자 좌표("10")를 숫자로 바꾼다. 옛 파일의 그런 좌표도 재생은 하는데 편집한 뒤 저장이 늘 거절됐다."""
    result = []
    for point in points:
        written = isinstance(point, (list, tuple)) and any(isinstance(n, str) for n in point)
        pair = MacroEngine._saved_coordinate_pair(point) if written else None
        result.append([int(n) if n.is_integer() else n for n in pair] if pair else point)
    return result


def _bad_input_number(values, validate):
    """validate가 거절한 목록에서 처음 틀린 것이 몇 번째 입력인지. 입력이 하나뿐이면 0(자리를 말하지 않는다)."""
    return next((i for i, value in enumerate(values, 1) if validate([value]) is None), 0) if len(values) > 1 else 0


def _validated_request_paths(raw_paths):
    if not isinstance(raw_paths, (list, tuple)):
        return None
    result = []
    for path in raw_paths:
        if path is None:
            result.append(None)
            continue
        normalized = _validated_request_coords(path)
        if normalized is None:
            return None
        result.append(normalized)
    return result

def _stamp_image_scale(item):
    """그림을 잡은 화면 배율을 함께 적는다(3차 점검 F6). 배율이 다른 PC에서 엔진이 그림 크기를 맞춰 찾는다
    (macro_core._scale_template). 검색 영역이 있으면 그 가운데, 없으면 주 모니터 - 찾을 때와 같은 규칙이다."""
    if not (item.get("images") or []):
        item.pop("capture_scale", None)
        item.pop("capture_look", None)
        return
    scale = window_utils.scale_percent_for_regions(item.get("search_regions"))
    if scale:
        item["capture_scale"] = scale
    # 다크 모드·고대비·텍스트 크기도 그림 모양을 바꾼다 - 다르면 엔진이 찾을 때 알린다(4차 점검 C6).
    try:
        item["capture_look"] = window_utils.display_look()
    except Exception:
        item.pop("capture_look", None)


def _apply_find_click_fields(action, req):
    """find_click 액션의 대상/모드 필드를 요청에서 액션 dict으로 옮긴다(생성/수정 공용).
    None인 필드는 건드리지 않아, 부분 수정 시 저장된 값이 지워지지 않는다."""
    if req.target_type is not None: action["target_type"] = req.target_type
    if req.images is not None:
        # 그림이 바뀔 때만 배율을 새로 적는다 - 다른 PC에서 가져온 그림의 배율을 이 PC 값으로 덮지 않는다.
        changed = list(req.images) != list(action.get("images") or [])
        action["images"] = req.images
        if changed:
            _stamp_image_scale(action)
    if req.texts is not None: action["texts"] = req.texts
    if req.threshold is not None: action["threshold"] = _threshold_or_default(req.threshold)
    if req.search_regions is not None: action["search_regions"] = req.search_regions
    if req.click_mode is not None: action["click_mode"] = req.click_mode
    if req.click_button is not None: action["click_button"] = req.click_button
    if req.not_found_action is not None: action["not_found_action"] = req.not_found_action
    if req.repeat_mode is not None: action["repeat_mode"] = req.repeat_mode
    if req.repeat_duration is not None:
        action["repeat_duration"] = _loop_duration_or_default(req.repeat_duration, 10.0)
    if req.repeat_duration_unit is not None: action["repeat_duration_unit"] = req.repeat_duration_unit
    if req.scan_interval is not None:
        action["scan_interval"] = _loop_duration_or_default(req.scan_interval, 0.3)


FIND_CLICK_OPTIONS = {
    "target_type": (("image", "text"), "대상 종류"),
    "click_mode": (("best", "all"), "클릭 방식"),
    "click_button": (("left", "right", "middle"), "마우스 버튼"),
    "not_found_action": (("skip", "stop"), "찾지 못했을 때 동작"),
    "repeat_mode": (("once", "duration"), "반복 방식"),
}


def _find_click_settings_error(req):
    """Reject option spellings that the engine would otherwise reinterpret silently."""
    for field, (allowed, label) in FIND_CLICK_OPTIONS.items():
        value = getattr(req, field, None)
        if value is not None and value not in allowed:
            return f"알 수 없는 {label}입니다: {value}"
    return None


def _apply_retry_fields(action, req):
    """🔁 실패하면 다시 시도 설정을 요청에서 액션 dict으로 옮긴다.

    끄면(`retry_enabled=False`) 나머지 값은 **지우지 않고 남겨둔다** - 잠깐 껐다가 다시 켤 때
    조건과 횟수를 처음부터 다시 고르게 하면 짜증스럽다. 엔진은 retry_enabled만 보므로
    남은 값이 실행에 영향을 주지 않는다.
    """
    if getattr(req, "retry_enabled", None) is not None:
        action["retry_enabled"] = req.retry_enabled
    # 조건 선택만 "비움 = 지움"이다. 위 모델 주석 참고.
    if "retry_cond_index" in getattr(req, "model_fields_set", set()):
        idx = req.retry_cond_index
        if idx is None or idx < 0:
            action.pop("retry_cond_index", None)
        else:
            action["retry_cond_index"] = idx
    for f in ("retry_expect", "retry_timeout", "retry_timeout_unit", "retry_max", "retry_on_fail"):
        v = getattr(req, f, None)
        if v is not None:
            action[f] = v
    # ▶️ 프로그램 실행 액션의 경로/인자도 같은 자리에서 옮긴다.
    for f in ("path", "args"):
        v = getattr(req, f, None)
        if v is not None:
            action[f] = v


RETRY_EXPECT_VALUES = ("appear", "disappear")
RETRY_ON_FAIL_VALUES = ("continue", "stop", "break_cycle")


def _retry_settings_error(req):
    fields_set = getattr(req, "model_fields_set", set())
    cond_index = getattr(req, "retry_cond_index", None)
    if ("retry_cond_index" in fields_set and cond_index is not None
            and cond_index >= 0 and cond_index >= len(engine.conditions)):
        return f"성공 확인 조건 번호가 올바르지 않습니다: {cond_index}"
    if ("retry_cond_index" in fields_set and cond_index is not None and 0 <= cond_index < len(engine.conditions)
            and (engine.conditions[cond_index] or {}).get("cond_type") == "agent"):
        # 재시도는 조건을 되풀이해 살펴본다. AI 판단은 그렇게 쓸 수 없어 늘 '못 찾음'이 되고,
        # 그러면 액션을 최대 횟수만큼 되풀이한다(보내기·결제라면 사고다).
        return ("AI 판단 조건은 재시도의 성공 확인에 사용할 수 없습니다 - 화면에서 확인할 수 있는 "
                "이미지·텍스트·변수 조건을 선택하세요.")
    retry_expect = getattr(req, "retry_expect", None)
    if retry_expect is not None and retry_expect not in RETRY_EXPECT_VALUES:
        return f"알 수 없는 성공 확인 방식입니다: {retry_expect}"
    retry_timeout = getattr(req, "retry_timeout", None)
    if (retry_timeout is not None
            and not _is_nonnegative_finite_number(retry_timeout)):
        return f"재시도 제한 시간이 올바르지 않습니다: {retry_timeout}"
    retry_max = getattr(req, "retry_max", None)
    if (retry_max is not None
            and (isinstance(retry_max, bool) or retry_max < 0)):
        return f"최대 재시도 횟수가 올바르지 않습니다: {retry_max}"
    retry_on_fail = getattr(req, "retry_on_fail", None)
    if retry_on_fail is not None and retry_on_fail not in RETRY_ON_FAIL_VALUES:
        return f"알 수 없는 재시도 실패 동작입니다: {retry_on_fail}"
    return None


KEY_MODIFIERS = ("ctrl", "shift", "alt")


def _key_input_error(req):
    """키 입력·스크롤의 값 검사. 화면(고급·블록 모드)·AI 간단 단계·.ams가 모두 쓰는 범위만 받는다.

    - 보조키는 ctrl/shift/alt뿐이다. 예전에는 API가 아무 목록이나 받아서(`win` 등) 실행은 되는 듯해도
      화면에서 고칠 수 없고 .ams로 저장할 수도 없는 액션이 생겼다. 대소문자는 맞춰 준다.
    - 스크롤 양은 1 이상이다(방향은 위/아래 종류가 정한다). 0이면 아무 일도 안 하고, 음수면 적힌 것과
      반대 방향으로 굴렀다."""
    if req.modifiers is not None:
        if not isinstance(req.modifiers, list) or not all(isinstance(m, str) for m in req.modifiers):
            return "보조키는 텍스트 목록이어야 합니다(예: [\"ctrl\", \"shift\"])."
        bad = [m for m in req.modifiers if m.strip().lower() not in KEY_MODIFIERS]
        if bad:
            return f"보조키는 ctrl/shift/alt만 사용할 수 있습니다: {', '.join(bad)}"
    if req.scroll_amount is not None and req.scroll_amount < 1:
        return f"스크롤 양은 1 이상이어야 합니다(방향은 위/아래로 정합니다): {req.scroll_amount}"
    return None


def _clean_modifiers(modifiers):
    return [m.strip().lower() for m in modifiers]


@app.post("/api/action/create")
def create_action(req: ActionCreateRequest):
    """Creates a brand-new action directly from a spec (type + coords + extra fields),
    optionally placing it into a specific cycle in the same call. Used by block mode,
    where coordinates are typed into a block field rather than captured via F8."""
    if req.cycle_index is not None and not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    key_error = _key_input_error(req)
    if key_error:
        return {"status": "error", "message": key_error}
    coords = _validated_request_coords(req.coords)
    if coords is None:
        return {"status": "error", "message": "좌표는 [x, y] 목록이어야 합니다."}
    if req.action_type == "find_click":
        find_click_error = _find_click_settings_error(req)
        if find_click_error:
            return {"status": "error", "message": find_click_error}
    retry_error = _retry_settings_error(req)
    if retry_error:
        return {"status": "error", "message": retry_error}
    save_snapshot()
    if req.cycle_index is not None:
        aid = engine.add_action_to_cycle(req.action_type, coords, req.cycle_index)
    else:
        aid = engine._create_action_entry(req.action_type, coords)
    if aid is None:
        return {"status": "error", "message": "잘못된 사이클 인덱스"}

    action = engine.actions[aid]
    if req.key is not None: action["key"] = normalize_key_name(req.key)
    if req.modifiers is not None: action["modifiers"] = _clean_modifiers(req.modifiers)
    if req.drag_duration is not None: action["drag_duration"] = req.drag_duration
    if req.scroll_amount is not None: action["scroll_amount"] = req.scroll_amount
    if req.use_fixed_position is not None: action["use_fixed_position"] = req.use_fixed_position
    if req.input_mode is not None: action["input_mode"] = req.input_mode
    if req.buttons is not None: action["buttons"] = req.buttons
    _apply_find_click_fields(action, req)
    _apply_retry_fields(action, req)

    broadcast_status("블록에서 액션 생성됨")
    broadcast_state_update()
    return {"status": "created", "action_id": aid}

class NewActionRequest(BaseModel):
    """설정 창으로 만드는 새 액션(action/create_*)의 공통 칸. place=False면 홈의 '새 액션을 사이클에 넣기'와 상관없이
    이번 하나만 사이클에 넣지 않는다 - 트리거 창의 '＋ 새 액션 만들기'가 쓴다(그 액션은 트리거가 부를 때만 실행된다).
    스위치를 잠깐 끄고 켜는 대신 요청에 싣는다: 실패하거나 창을 닫아도 사용자 설정이 꺼진 채 남지 않는다."""
    place: bool = True


class FindClickCreateRequest(NewActionRequest):
    """"화면 인식 클릭" 액션을 사이클에 만든다. attach_trigger가 True면, 같은 대상을 감시하는
    조건+트리거 스텝을 액션 바로 앞에 함께 만들어 "화면에 뜰 때까지 대기 → 클릭"이 기본으로
    동작하게 한다(사용자 설계). 트리거의 대상과 클릭의 대상은 별개 필드라, 나중에 '다른 게
    뜨면 → 이걸 클릭'처럼 분리해 쓸 수도 있다."""
    cycle_index: int
    target_type: str = "image"          # image | text
    images: Optional[List[str]] = None
    texts: Optional[List[str]] = None
    threshold: Optional[float] = 0.8
    search_regions: Optional[List[List[int]]] = None
    click_mode: Optional[str] = "best"      # best | all
    click_button: Optional[str] = "left"
    not_found_action: Optional[str] = "skip"  # skip | stop
    repeat_mode: Optional[str] = "once"       # once | duration
    repeat_duration: Optional[float] = 10.0
    repeat_duration_unit: Optional[str] = "s"
    scan_interval: Optional[float] = 0.3
    attach_trigger: Optional[bool] = True
    name: Optional[str] = None

# 트리거가 발동했을 때/못 찾았을 때 할 수 있는 일. macro_core._apply_trigger_directive가
# 아는 것과 같아야 한다 - 거기에는 else가 없어서, 모르는 값이 오면 조용히 "resume"으로
# 흘러간다. 즉 "정지"라고 적어둔 트리거가 아무 일도 안 하고 지나간다.
# 화면은 고정된 선택 목록이고 스크립트 모드도 이미 검사한다(script_format._TRIGGER_DIRECTIVES).
# 남은 길은 이 API를 직접 부르는 경우(AI 에이전트)뿐이라 여기서 막는다.
TRIGGER_DIRECTIVES = ("resume", "stop", "restart", "stop_after_action", "stop_after_cycle",
                      "break_cycle", "variable_edit", "change_order", "sequence")
# 변수 조작의 연산자. 화면 고르개가 내주는 일곱에 더해, 글자를 담는 settext는 .ams와 AI만
# 쓴다(macro_core._apply_var_edit). 엔진은 모르는 연산자를 만나면 값을 안 건드리고 이유를
# 남기지만, **실행 중에야 알게 되면** 사용자는 매크로를 멈추고 창을 다시 열어야 한다.
VAR_EDIT_OPERATORS = ("=", "+", "-", "*", "/", "%", "expr", "settext")


def _var_edit_operator_error(operator):
    if operator is not None and operator not in VAR_EDIT_OPERATORS:
        return f"알 수 없는 변수 연산자입니다: {operator}"
    return None


PASTE_SOURCES = ("text", "file")
PASTE_ENCODINGS = ("utf-8-sig", "utf-8", "cp949", "euc-kr", "cp932", "utf-16")


class PasteCreateRequest(NewActionRequest):
    """📋 글자를 붙여넣는 액션을 사이클에 만든다.

    **왜 키보드 액션과 따로인가**: 키보드 액션은 키 하나(또는 조합)를 누르는 것이지
    글자를 치는 것이 아니다. 그리고 한글은 키 전송으로 입력되지 않는다 - 입력기(IME)를
    거쳐야 해서 'ㅇ','ㅏ','ㄴ'을 순서대로 눌러도 대상 프로그램에 '안'이 들어가지 않는다.
    클립보드에 넣고 Ctrl+V를 보내는 것이 한글을 확실히 넣는 방법이라, 그 길을 액션으로
    만들어 둔다(엔진 쪽은 macro_core._paste_text에 이미 있었다)."""
    cycle_index: int
    source: str = "text"
    name: Optional[str] = None
    text: Optional[str] = None          # source=text
    path: Optional[str] = None          # source=file
    encoding: Optional[str] = None      # source=file


def _place_new_action_step(cycle_index, step, place=True):
    """설정 창으로 만든 새 액션의 스텝을 사이클 끝에 붙이는 **한 곳**. 홈의 '새 액션을 사이클에 넣기'를 끈 동안은
    붙이지 않는다 - 트리거의 '액션 하나 실행'이나 재시도에서만 부를 액션(예: 알림)이 실행 순서에도 끼어 두 번
    실행됐다(2026-11-08 처음 쓰는 사람 시험). 붙였으면 True. 좌표 캡처·녹화·키 캡처는 엔진의
    should_place_new_action을 본다(tests/test_no_place_actions.py가 자리를 센다). place=False(요청의 NewActionRequest.place)면
    스위치와 상관없이 붙이지 않는다."""
    if not place or not engine.should_place_new_action():
        return False
    engine.cycles[cycle_index].setdefault("actions", []).append(step)
    return True


class ActionPlacementRequest(BaseModel):
    place: bool


@app.post("/api/actions/placement")
@_record_review_document_change()
def set_action_placement(req: ActionPlacementRequest):
    """새 액션을 지금 사이클에 넣을지(기본 넣음). 저장 파일에 남지 않는 이번 실행만의 설정이다."""
    engine.place_new_actions = bool(req.place)
    broadcast_status("새 액션을 현재 사이클 끝에 추가합니다" if req.place
                     else "새 액션은 사이클에 추가하지 않고 액션 탭에만 만듭니다")
    broadcast_state_update()
    return {"status": "ok", "place": engine.place_new_actions}


class KeyCreateRequest(NewActionRequest):
    """⌨️ 키를 **글로** 적어 만든다("ctrl+s", "enter"). 예전엔 키를 진짜로 눌러 잡는 길뿐이라, 잡기 상태가 말없이 켜져
    다른 편집이 다 막혔고 원격·AI 화면에서는 Ctrl+S를 넣을 수 없었다(2026-11-09 처음 쓰는 사람 시험 3차)."""
    cycle_index: int
    text: str
    name: Optional[str] = None


_KEY_WORD_ALIASES = {"control": "ctrl", "컨트롤": "ctrl", "쉬프트": "shift", "시프트": "shift", "알트": "alt",
                     "엔터": "enter", "return": "enter", "이스케이프": "esc", "탭": "tab", "스페이스": "space",
                     "백스페이스": "backspace", "삭제": "delete", "del": "delete"}


def parse_key_text(text):
    """'ctrl+s' → ('s', ['ctrl'], None). 문제가 있으면 (None, None, 사람이 읽을 까닭)."""
    raw = " ".join(str(text or "").split()).lower().replace(" + ", "+")
    parts = [_KEY_WORD_ALIASES.get(p.strip(), p.strip()) for p in raw.split("+") if p.strip()]
    if not parts:
        return None, None, "누를 키를 입력해 주세요. 예: ctrl+s, enter, f5"
    *mods, key = parts
    bad = [m for m in mods if m not in KEY_MODIFIERS]
    if bad:
        return None, None, f"함께 누르는 키는 ctrl·shift·alt만 사용할 수 있습니다: {', '.join(bad)}"
    if key in KEY_MODIFIERS:
        return None, None, "ctrl·shift·alt만 적었습니다 - 함께 누를 키도 입력해 주세요(예: ctrl+s)."
    key = normalize_key_name(key)
    try:
        import keyboard
        keyboard.parse_hotkey(key)
    except Exception:
        return None, None, f"'{key}'는 알 수 없는 키 이름입니다. 예: enter, tab, esc, f5, a, ctrl+s"
    return key, list(dict.fromkeys(mods)), None


@app.post("/api/action/create_key")
def create_key(req: KeyCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    key, mods, problem = parse_key_text(req.text)
    if problem:
        return {"status": "error", "message": problem}
    save_snapshot()
    aid = engine._create_action_entry("key_down", [(0, 0)])
    action = engine.actions[aid]
    action["key"] = key
    if mods:
        action["modifiers"] = mods
    # 이름을 비우면 '키보드'가 아니라 누르는 키 그대로("Ctrl+S") - 목록에서 무슨 키인지 보이게.
    label = "+".join([m.capitalize() for m in mods] + [key.upper() if len(key) == 1 else key.capitalize()])
    action["name"] = get_unique_action_name(req.name or label, aid)
    engine.invalidate_action_name_cache()
    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    # 실제 이름으로 알린다("Enter 2") - 같은 키를 두 번 만들면 같은 문장이 둘이라 기록이 'Enter ×2'로 합쳐 보여, Enter를 두 번
    # 누르는 줄로 읽혔다(7차 #7).
    broadcast_status(f"키보드 액션을 만들었습니다: {action['name']}")
    broadcast_state_update()
    return {"status": "created", "action_id": aid, "key": key, "modifiers": mods}


@app.post("/api/action/create_paste")
def create_paste(req: PasteCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if req.source not in PASTE_SOURCES:
        return {"status": "error", "message": f"알 수 없는 붙여넣기 원본입니다: {req.source}"}
    text = req.text if req.text is not None else ""
    path = (req.path or "").strip()
    if req.source == "file" and not path:
        return {"status": "error", "message": "붙여넣을 파일 경로가 필요합니다."}
    if req.source == "text" and not text:
        return {"status": "error", "message": "붙여넣을 텍스트가 필요합니다."}
    encoding = (req.encoding or "utf-8-sig").strip()
    if encoding not in PASTE_ENCODINGS:
        return {"status": "error",
                "message": f"지원하지 않는 인코딩입니다: {encoding}"}
    save_snapshot()

    aid = engine._create_action_entry("paste", [])
    action = engine.actions[aid]
    action["source"] = req.source
    if req.source == "text":
        action["text"] = text
    else:
        action["path"] = path
        action["encoding"] = encoding
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


CLOSE_WINDOW_TARGETS = ("foreground", "bound", "match")


class CloseWindowCreateRequest(NewActionRequest):
    """🪟 창을 닫는 액션을 사이클에 만든다.

    프로세스를 죽이지 않고 WM_CLOSE를 보낸다(window_utils.close_window 참고) - 저장하지
    않은 내용이 있으면 그 프로그램이 평소처럼 물어볼 수 있어야 한다."""
    cycle_index: int
    target: str = "match"
    name: Optional[str] = None
    title_pattern: Optional[str] = None
    process_name: Optional[str] = None


@app.post("/api/action/create_close_window")
def create_close_window(req: CloseWindowCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if req.target not in CLOSE_WINDOW_TARGETS:
        return {"status": "error", "message": f"알 수 없는 대상입니다: {req.target}"}
    title = (req.title_pattern or "").strip()
    process = (req.process_name or "").strip()
    if req.target == "match" and not title and not process:
        return {"status": "error",
                "message": "닫을 창의 제목이나 프로그램 이름 중 하나는 필요합니다."}
    save_snapshot()

    aid = engine._create_action_entry("close_window", [])
    action = engine.actions[aid]
    action["target"] = req.target
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    if req.target == "match":
        if title:
            action["title_pattern"] = title
        if process:
            action["process_name"] = process

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


UI_ELEMENT_OPS = ("click", "set_value")
UI_ELEMENT_NOT_FOUND = ("stop", "skip")


class UiElementRequest(NewActionRequest):
    """🧩 앱 화면 요소를 종류·이름으로 찾아 누르거나 값을 넣는 액션(ui_elements·macro_core._ui_element_action).

    만들기(cycle_index)와 고치기(action_id)가 같은 칸을 쓴다. 칸 이름을 다른 액션과 나눠 쓰지 않으려고
    action/edit에 끼우지 않고 따로 둔다(op·value·timeout은 다른 액션에서 뜻과 허용값이 다르다)."""
    cycle_index: Optional[int] = None
    action_id: Optional[str] = None
    name: Optional[str] = None
    op: str = "click"
    element_role: str = ""
    element_name: str = ""
    element_id: str = ""
    value: Optional[str] = None
    timeout: float = 10.0
    not_found_action: str = "stop"


def _ui_element_fields(req: UiElementRequest):
    """요청 → (액션 칸, 오류 문구)."""
    role, name, element_id = req.element_role.strip(), req.element_name.strip(), req.element_id.strip()
    if req.op not in UI_ELEMENT_OPS:
        return None, f"알 수 없는 동작입니다: {req.op}"
    if not role:
        return None, "요소 종류(예: 단추, 편집)를 입력해 주세요."
    if not name and not element_id:
        return None, "요소 이름을 입력해 주세요. 이름이 없는 요소만 ID로 찾을 수 있습니다."
    if req.not_found_action not in UI_ELEMENT_NOT_FOUND:
        return None, f"알 수 없는 '찾지 못하면' 설정입니다: {req.not_found_action}"
    if not (0 < req.timeout <= 120):
        return None, "대기 시간은 0초보다 크고 120초 이하여야 합니다."
    fields = {"op": req.op, "element_role": role, "element_name": name, "element_id": element_id,
              "timeout": float(req.timeout), "timeout_unit": "s", "not_found_action": req.not_found_action,
              "value": (req.value or "") if req.op == "set_value" else None}
    return fields, None


def _apply_ui_element_fields(action, fields):
    for key, value in fields.items():
        if value in (None, "") and key in ("element_id", "value"):
            action.pop(key, None)       # 지운 칸이 파일에 남아 다음에 열 때 되살아나지 않게
        else:
            action[key] = value


@app.post("/api/action/create_ui_element")
def create_ui_element(req: UiElementRequest):
    if req.cycle_index is None or not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    fields, error = _ui_element_fields(req)
    if error:
        return {"status": "error", "message": error}
    save_snapshot()
    aid = engine._create_action_entry("ui_element", [])
    action = engine.actions[aid]
    _apply_ui_element_fields(action, fields)
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


@app.post("/api/action/edit_ui_element")
def edit_ui_element(req: UiElementRequest):
    action = engine.actions.get(req.action_id or "")
    if not action or action.get("type") != "ui_element":
        return {"status": "error", "message": "수정할 앱 요소 액션을 찾지 못했습니다."}
    fields, error = _ui_element_fields(req)
    if error:
        return {"status": "error", "message": error}
    save_snapshot()
    _apply_ui_element_fields(action, fields)
    if req.name is not None:
        if req.name.strip():
            action["name"] = get_unique_action_name(req.name.strip(), req.action_id)
        else:
            action.pop("name", None)            # 다른 액션 수정(edit_action)과 같이 비우면 지운다
        engine.invalidate_action_name_cache()
    broadcast_state_update()
    return {"status": "updated", "action_id": req.action_id}


CAPTURE_SOURCES = ("clipboard", "screen_text", "timestamp", "literal", "qr", "barcode")


class CaptureValueCreateRequest(NewActionRequest):
    """📥 값을 변수에 담는 액션을 사이클에 만든다.

    출처를 액션 종류로 쪼개지 않고 source로 고르게 한 이유는 macro_core._capture_value의
    주석에 적어 두었다 - 하는 일이 넷 다 "가져와서 변수에 넣는다"로 같다."""
    cycle_index: int
    var_name: str
    source: str = "clipboard"
    name: Optional[str] = None
    value: Optional[str] = None                       # source=literal
    format: Optional[str] = None                      # source=timestamp
    search_regions: Optional[List[List[int]]] = None  # screen_text / qr / barcode
    on_multiple: Optional[str] = None                 # qr / barcode: first | all
    # 못 읽으면: stop(새 변수에 값 저장의 기본 - 앞 행 값으로 입력하지 않게, 4차 점검 A5) | continue | ask
    on_error: Optional[str] = None
    # 화면 글자의 줄: lines(새 변수에 값 저장의 기본) | joined(한 줄로) | table(칸은 탭) - 4차 점검 D2
    ocr_layout: Optional[str] = None


@app.post("/api/action/create_capture_value")
def create_capture_value(req: CaptureValueCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    var_name = (req.var_name or "").strip()
    if not var_name:
        return {"status": "error", "message": "값을 저장할 변수 이름이 필요합니다."}
    if req.source not in CAPTURE_SOURCES:
        return {"status": "error",
                "message": f"알 수 없는 값 출처입니다: {req.source}"}
    save_snapshot()

    aid = engine._create_action_entry("capture_value", [])
    action = engine.actions[aid]
    action["var_name"] = var_name
    action["source"] = req.source
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    if req.source == "literal":
        action["value"] = req.value or ""
    if req.source == "timestamp" and req.format:
        action["format"] = req.format
    if req.source in ("screen_text", "qr", "barcode") and req.search_regions:
        action["search_regions"] = req.search_regions
    if req.source in ("qr", "barcode") and req.on_multiple in ("first", "all"):
        action["on_multiple"] = req.on_multiple
    action["on_error"] = req.on_error if req.on_error in COMMAND_ON_ERROR else "stop"
    if req.source == "screen_text":
        action["ocr_layout"] = req.ocr_layout if req.ocr_layout in OCR_LAYOUTS else "lines"

    # 담을 변수가 아직 없으면 만들어 둔다. 없는 변수에 담는 액션만 덩그러니 있으면
    # 변수 탭에서 보이지 않아 "값이 어디 갔지"가 된다.
    if var_name not in engine.variables:
        engine.variables[var_name] = ""
        engine.variable_initial.setdefault(var_name, "")

    # 사이클 스텝은 대기/반복 설정을 함께 갖는다. 빠뜨리면 화면에 "대기: undefined"가 뜨고,
    # 스텝 편집 창에서도 값이 비어 보인다(/api/cycle/action/add와 같은 기본값이어야 한다).
    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid, "var_name": var_name}


class LaunchCreateRequest(NewActionRequest):
    """▶️ 프로그램/문서/폴더 열기.

    엔진과 .ams에는 처음부터 있었지만 **화면에서 만들 방법이 없었다** - 스크립트를
    직접 쓰거나 AI에게 시켜야만 만들어지는 액션이었다. 자동화의 시작(프로그램 켜기)을
    UI로 못 만드는 것은 큰 구멍이라 창을 붙였다."""
    cycle_index: int
    path: str
    args: Optional[str] = None
    name: Optional[str] = None
    # 🪟 창 표시 대기(초, 0·없음 = 기다리지 않음), 기다릴 창 제목에 든 글(비우면 새로 뜬 창), 안 뜨면
    wait_window: Optional[float] = None
    wait_title: Optional[str] = None
    on_error: Optional[str] = None


LAUNCH_WAIT_MAX_SECONDS = 600.0


def _launch_wait_error(req):
    """프로그램 실행의 창 기다리기 값 검사 - 만들기와 수정이 함께 쓴다."""
    wait = getattr(req, "wait_window", None)
    if wait is not None and not (0 <= wait <= LAUNCH_WAIT_MAX_SECONDS):
        return f"창을 기다릴 시간은 0~{LAUNCH_WAIT_MAX_SECONDS:g}초로 입력해 주세요: {wait:g}"
    return None


def _apply_launch_wait(action, req):
    """창 기다리기 칸을 액션에 적는다. 0이면 칸을 지운다(옛 실행처럼 켜기만)."""
    if req.wait_window is not None:
        if req.wait_window > 0:
            action["wait_window"] = float(req.wait_window)
        else:
            action.pop("wait_window", None)
            action.pop("wait_title", None)
    if req.wait_title is not None and action.get("wait_window"):
        title = req.wait_title.strip()
        if title:
            action["wait_title"] = title
        else:
            action.pop("wait_title", None)


@app.post("/api/action/create_launch")
def create_launch(req: LaunchCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    path = (req.path or "").strip()
    if not path:
        return {"status": "error", "message": "실행할 프로그램이나 파일의 경로가 필요합니다."}
    problem = _launch_wait_error(req)
    if problem:
        return {"status": "error", "message": problem}
    if req.on_error and req.on_error not in COMMAND_ON_ERROR:
        return {"status": "error", "message": f"알 수 없는 실패 시 동작입니다: {req.on_error}"}
    save_snapshot()

    aid = engine._create_action_entry("launch", [])
    action = engine.actions[aid]
    action["path"] = path
    if req.args:
        action["args"] = req.args
    _apply_launch_wait(action, req)
    if req.on_error:
        action["on_error"] = req.on_error
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


BROWSER_OPS = ("goto", "click", "fill", "read", "wait_for", "exists", "eval", "wait_download")
BROWSER_OPS_NEED_SELECTOR = ("click", "fill", "read", "wait_for", "exists")
BROWSER_OPS_RETURN_VALUE = MacroEngine.BROWSER_OPS_RETURN_VALUE
# 관리형 브라우저(backend="managed"): Ornel이 전용 프로필로 Edge를 따로 연다. 예전엔 .ams로만
# 만들 수 있었다. 동작·대상 방식 목록은 실행하는 쪽(backend/managed_browser.py)에서 가져온다.
BROWSER_BACKENDS = ("cdp", "managed", "app")
# 선택자 대신 "보이는 이름"으로 찾는 방식들. 관리형(따로 뜨는 Edge 창)과 앱 안 브라우저(Ornel 창 안의
# Edge)는 창이 어디 뜨느냐만 다르고 칸·규칙은 같다.
SEMANTIC_BROWSER_BACKENDS = ("managed", "app")
# 방식마다 **그 방식에서만 뜻이 있는 칸**. 방식을 바꿔 고칠 때 다른 쪽 칸을 지운다 - 남겨 두면
# 창을 다시 열 때 옛 선택자가 되살아나 어느 쪽으로 도는 액션인지 헷갈린다.
BROWSER_CDP_ONLY_FIELDS = ("selector", "port", "url_filter", "script")
BROWSER_MANAGED_ONLY_FIELDS = ("backend", "target_kind", "target_value", "target_role")


def _managed_browser_target_error(op, kind, value, role):
    if op not in BROWSER_OPS_NEED_SELECTOR:
        return None
    if kind not in MANAGED_TARGET_KINDS:
        return "대상을 찾는 방법을 선택해 주세요."
    if not str(value or "").strip() and not managed_name_optional(op, kind):
        return "찾을 대상(버튼 이름·텍스트 등)을 입력해 주세요."
    if kind == "role" and not str(role or "").strip():
        return "무엇인지(버튼·링크·입력란 등)를 선택해 주세요."
    return None


class BrowserCreateRequest(NewActionRequest):
    """🌐 브라우저에게 직접 물어본다.

    cdp(기본): **이미 열려 있는 디버깅 브라우저에 붙기만 한다.** 사용자의 평소 크롬을 디버깅
    모드로 몰래 여는 경로는 두지 않는다 - 그런 브라우저는 그 PC의 아무 프로그램이나
    붙어서 로그인된 세션과 쿠키를 읽을 수 있다(macro_core 주석 참고).
    managed: Ornel이 **자기 전용 프로필**로 Edge를 따로 연다(backend/managed_browser.py).
    평소 프로필에는 손대지 않고, 디버깅 포트도 열지 않는다."""
    cycle_index: int
    op: str
    name: Optional[str] = None
    selector: Optional[str] = None
    url: Optional[str] = None
    value: Optional[str] = None
    script: Optional[str] = None
    var_name: Optional[str] = None
    port: Optional[int] = None
    url_filter: Optional[str] = None
    timeout: Optional[float] = None
    timeout_unit: Optional[str] = None
    on_error: Optional[str] = None
    # 관리형 브라우저. backend를 안 보내면 예전과 같은 cdp다.
    backend: Optional[str] = None
    target_kind: Optional[str] = None
    target_value: Optional[str] = None
    target_role: Optional[str] = None


def _validate_browser(req):
    if req.op not in BROWSER_OPS:
        return f"알 수 없는 브라우저 동작입니다: {req.op}"
    backend = req.backend or "cdp"
    if backend not in BROWSER_BACKENDS:
        return f"알 수 없는 브라우저 방식입니다: {backend}"
    if backend in SEMANTIC_BROWSER_BACKENDS:
        if req.op not in MANAGED_BROWSER_OPS:
            return "RUNNIVE가 여는 브라우저에서는 자바스크립트 실행을 사용할 수 없습니다."
        problem = _managed_browser_target_error(req.op, req.target_kind, req.target_value, req.target_role)
        if problem:
            return problem
    elif req.op in BROWSER_OPS_NEED_SELECTOR and not (req.selector or "").strip():
        return "다룰 대상의 선택자(CSS)가 필요합니다."
    if req.op == "goto" and not (req.url or "").strip():
        return "이동할 주소가 필요합니다."
    if req.op == "eval" and not (req.script or "").strip():
        return "실행할 스크립트가 필요합니다."
    if req.op in ("read", "exists", "eval") and not (req.var_name or "").strip():
        return "결과를 저장할 변수 이름이 필요합니다."
    if req.port is not None and not (1 <= req.port <= 65535):
        return f"디버깅 포트가 올바르지 않습니다: {req.port}"
    if req.timeout is not None and req.timeout <= 0:
        return "제한 시간은 0보다 커야 합니다."
    if req.on_error and req.on_error not in COMMAND_ON_ERROR:
        return f"알 수 없는 실패 시 동작입니다: {req.on_error}"
    return None


@app.post("/api/action/create_browser")
def create_browser(req: BrowserCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    problem = _validate_browser(req)
    if problem:
        return {"status": "error", "message": problem}
    save_snapshot()

    aid = engine._create_action_entry("browser", [])
    action = engine.actions[aid]
    action["op"] = req.op
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    managed = (req.backend or "cdp") in SEMANTIC_BROWSER_BACKENDS
    for field in ("selector", "url", "value", "script", "url_filter",
                  "port", "timeout", "timeout_unit", "on_error"):
        if managed and field in BROWSER_CDP_ONLY_FIELDS:
            continue
        value = getattr(req, field)
        if value not in (None, ""):
            action[field] = value
    if managed:
        action["backend"] = req.backend
        if req.op in BROWSER_OPS_NEED_SELECTOR:
            action["target_kind"] = req.target_kind
            action["target_value"] = req.target_value
            if req.target_kind == "role":
                action["target_role"] = req.target_role

    var_name = (req.var_name or "").strip()
    if var_name and req.op in BROWSER_OPS_RETURN_VALUE:
        action["var_name"] = var_name
        if var_name not in engine.variables:
            # 있는지 확인은 숫자(1/0)로 담기므로 숫자로 시작해야 조건 비교가 처음부터 통한다.
            initial = 0.0 if req.op == "exists" else ""
            engine.variables[var_name] = initial
            engine.variable_initial.setdefault(var_name, initial)

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


# 창 동작 목록은 엔진의 것 하나를 쓴다(.ams 해석기도 같다) - 예전엔 세 곳에 따로 적혀 있었다.
WINDOW_OPS = MacroEngine.WINDOW_OPS
# ⏳ 창 표시 대기의 제한 시간(초) - 프로그램 실행의 창 기다리기와 같은 끝(600초).
WINDOW_WAIT_DEFAULT_SECONDS = MacroEngine.WINDOW_WAIT_DEFAULT_SECONDS
PROCESS_OPS = ("running", "wait_exit", "kill")
# 결과를 변수에 담는 동작. 강제 종료는 담을 것이 없다.
PROCESS_OPS_RETURN_VALUE = MacroEngine.PROCESS_OPS_RETURN_VALUE


class WindowCtlCreateRequest(NewActionRequest):
    """🪟 창을 치우고 부르고 놓는다. 창 닫기(없애기)와 나란한 짝이다."""
    cycle_index: int
    op: str
    target: str = "match"
    name: Optional[str] = None
    title_pattern: Optional[str] = None
    process_name: Optional[str] = None
    x: Optional[int] = None
    y: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    # ⏳ op=wait(창 표시 대기): 제한 시간(초, 기본 10·최대 600)과 끝내 안 뜨면 어떻게 할지.
    timeout: Optional[float] = None
    on_error: Optional[str] = None


def _window_wait_error(timeout):
    """창 기다리기 제한 시간 검사 - 만들기와 고치기가 같은 말을 쓴다."""
    if timeout is not None and not (0 < timeout <= LAUNCH_WAIT_MAX_SECONDS):
        return f"창을 기다릴 시간은 0보다 크고 {LAUNCH_WAIT_MAX_SECONDS:g}초 이하로 입력해 주세요: {timeout:g}"
    return None


@app.post("/api/action/create_window_ctl")
def create_window_ctl(req: WindowCtlCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if req.op not in WINDOW_OPS:
        return {"status": "error", "message": f"알 수 없는 창 동작입니다: {req.op}"}
    if req.target not in CLOSE_WINDOW_TARGETS:
        return {"status": "error", "message": f"알 수 없는 대상입니다: {req.target}"}
    title = (req.title_pattern or "").strip()
    process = (req.process_name or "").strip()
    if req.op == "wait":
        if req.target != "match":
            return {"status": "error",
                    "message": "창 표시 대기는 창 제목이나 프로그램 이름으로 찾습니다."}
        if not title and not process:
            return {"status": "error",
                    "message": "기다릴 창의 제목이나 프로그램 이름 중 하나는 필요합니다."}
        problem = _window_wait_error(req.timeout)
        if problem:
            return {"status": "error", "message": problem}
        if req.on_error and req.on_error not in COMMAND_ON_ERROR:
            return {"status": "error", "message": f"알 수 없는 실패 시 동작입니다: {req.on_error}"}
    if req.target == "match" and not title and not process:
        return {"status": "error",
                "message": "다룰 창의 제목이나 프로그램 이름 중 하나는 필요합니다."}
    save_snapshot()

    aid = engine._create_action_entry("window_ctl", [])
    action = engine.actions[aid]
    action["op"] = req.op
    action["target"] = req.target
    if req.name or req.op == "wait":
        # 기다리기는 '창 크기·위치 조절 3'이 아니라 하는 일을 이름으로 단다(목록·실행 기록에 보이는 이름).
        action["name"] = get_unique_action_name(req.name or "창 표시 대기", aid)
        engine.invalidate_action_name_cache()
    if req.op == "wait":
        action["timeout"] = float(req.timeout) if req.timeout is not None else WINDOW_WAIT_DEFAULT_SECONDS
        if req.on_error:
            action["on_error"] = req.on_error
    if req.target == "match":
        if title:
            action["title_pattern"] = title
        if process:
            action["process_name"] = process
    if req.op == "move":
        action["x"] = req.x or 0
        action["y"] = req.y or 0
        action["width"] = req.width or 1280
        action["height"] = req.height or 720

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


class ProcessCtlCreateRequest(NewActionRequest):
    """⚙️ 프로그램(프로세스)을 본다. **창이 없는 것까지 본다** - 백그라운드 도구나
    창을 아직 안 띄운 시작 직후는 창 목록으로 안 잡힌다."""
    cycle_index: int
    op: str
    process_name: str
    name: Optional[str] = None
    var_name: Optional[str] = None
    timeout: Optional[float] = None
    timeout_unit: Optional[str] = None
    on_error: Optional[str] = None


@app.post("/api/action/create_process_ctl")
def create_process_ctl(req: ProcessCtlCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if req.op not in PROCESS_OPS:
        return {"status": "error", "message": f"알 수 없는 프로그램 동작입니다: {req.op}"}
    if not (req.process_name or "").strip():
        return {"status": "error", "message": "프로그램 이름이 필요합니다 (예: notepad.exe)."}
    if req.op == "running" and not (req.var_name or "").strip():
        return {"status": "error", "message": "결과를 저장할 변수 이름이 필요합니다."}
    if req.timeout is not None and req.timeout <= 0:
        return {"status": "error", "message": "제한 시간은 0보다 커야 합니다."}
    if req.on_error and req.on_error not in COMMAND_ON_ERROR:
        return {"status": "error", "message": f"알 수 없는 실패 시 동작입니다: {req.on_error}"}
    save_snapshot()

    aid = engine._create_action_entry("process_ctl", [])
    action = engine.actions[aid]
    action["op"] = req.op
    action["process_name"] = req.process_name.strip()
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    for field in ("timeout", "timeout_unit", "on_error"):
        value = getattr(req, field)
        if value not in (None, ""):
            action[field] = value
    var_name = (req.var_name or "").strip()
    if var_name and req.op in PROCESS_OPS_RETURN_VALUE:
        action["var_name"] = var_name
        if var_name not in engine.variables:
            engine.variables[var_name] = 0.0
            engine.variable_initial.setdefault(var_name, 0.0)

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


SCREENSHOT_AREAS = ("screen", "region", "window")


class ScreenshotCreateRequest(NewActionRequest):
    """📸 지금 화면을 파일로 남긴다. 밤새 돌린 자동화의 증거·오류 기록용."""
    cycle_index: int
    path: str
    area: str = "screen"
    name: Optional[str] = None
    var_name: Optional[str] = None
    search_regions: Optional[List[List[int]]] = None


@app.post("/api/action/create_screenshot")
def create_screenshot(req: ScreenshotCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if not (req.path or "").strip():
        return {"status": "error", "message": "저장할 파일 경로가 필요합니다."}
    if req.area not in SCREENSHOT_AREAS:
        return {"status": "error", "message": f"알 수 없는 저장 범위입니다: {req.area}"}
    if req.area == "region" and not req.search_regions:
        # 영역을 고르고 안 지정하면 실행할 때에야 실패한다.
        return {"status": "error", "message": "저장할 영역을 지정해 주세요."}
    save_snapshot()

    aid = engine._create_action_entry("screenshot", [])
    action = engine.actions[aid]
    action["path"] = req.path.strip()
    action["area"] = req.area
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    if req.area == "region" and req.search_regions:
        action["search_regions"] = req.search_regions
    var_name = (req.var_name or "").strip()
    if var_name:
        action["var_name"] = var_name
        if var_name not in engine.variables:
            engine.variables[var_name] = ""
            engine.variable_initial.setdefault(var_name, "")

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


class NotifyCreateRequest(NewActionRequest):
    """🔔 원하는 시점에 원하는 문구로 알린다.

    알림 자체는 처음부터 있었지만 **보내는 시점을 시스템이 정했다**(트리거 발동·변수 정체·
    실패 요약). 두 시간짜리 자동화가 끝났는지 알려면 화면을 봐야 했다."""
    cycle_index: int
    message: str
    name: Optional[str] = None
    remote: bool = True
    screenshot: bool = False
    sound: bool = False
    desktop: bool = False


@app.post("/api/action/create_notify")
def create_notify(req: NotifyCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if not (req.message or "").strip():
        return {"status": "error", "message": "전송할 문구가 필요합니다."}
    save_snapshot()

    aid = engine._create_action_entry("notify", [])
    action = engine.actions[aid]
    action["message"] = req.message
    action["remote"] = bool(req.remote)
    action["screenshot"] = bool(req.screenshot)
    action["sound"] = bool(req.sound)
    action["desktop"] = bool(req.desktop)
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


FILE_OPS = ("exists", "copy", "move", "delete", "mkdir", "read", "write",
            "append", "append_row", "replace", "list", "size")
FILE_LIST_KINDS = ("files", "folders", "both", "newest")
FILE_ON_ERROR = ("continue", "stop", "ask")
# 목적지가 있어야 뜻이 통하는 작업. 없이 만들면 실행할 때에야 실패한다.
FILE_OPS_NEED_TARGET = ("copy", "move")
# 결과를 변수에 담는 작업. 나머지는 var_name을 받아도 담을 것이 없다.
FILE_OPS_RETURN_VALUE = MacroEngine.FILE_OPS_RETURN_VALUE


class FileOpCreateRequest(NewActionRequest):
    """📁 파일·폴더 작업.

    삭제 기본값이 휴지통인 이유는 macro_core._file_operation 주석에 적어 두었다."""
    cycle_index: int
    op: str
    path: str
    name: Optional[str] = None
    # 목적지는 `dest`다. `target`(창 닫기의 대상 종류)이나 `pattern`(텍스트 가공의
    # 정규식)과 칸을 나눠 쓰면 액션을 고칠 때 한쪽 검사가 다른 쪽에 걸린다.
    dest: Optional[str] = None
    var_name: Optional[str] = None
    content: Optional[str] = None
    encoding: Optional[str] = None
    overwrite: Optional[bool] = None
    permanent: Optional[bool] = None
    recursive: Optional[bool] = None
    name_pattern: Optional[str] = None
    list_kind: Optional[str] = None
    full_path: Optional[bool] = None
    on_error: Optional[str] = None
    csv_header: Optional[str] = None      # 표에 한 줄 더하기: 파일이 없을 때 먼저 쓸 머리글(한 줄에 한 칸) - 4차 점검 D3
    find: Optional[str] = None            # 글자 바꾸기: 찾을 글자(새 글자는 content)
    replace_all: Optional[bool] = None


def _validate_file_op(req):
    """만들기와 수정이 함께 쓰는 검사. 실행할 때에야 알게 되면 그때는 이미 매크로가
    돌고 있고, 사용자는 창을 다시 열어 어디가 틀렸는지 찾아야 한다."""
    if req.op not in FILE_OPS:
        return f"알 수 없는 파일 작업입니다: {req.op}"
    if not (req.path or "").strip():
        return "대상 경로가 필요합니다."
    if req.op in FILE_OPS_NEED_TARGET and not (req.dest or "").strip():
        return "복사·이동에는 목적지 경로가 필요합니다."
    if req.op in FILE_OPS_RETURN_VALUE and not (req.var_name or "").strip():
        return "결과를 저장할 변수 이름이 필요합니다."
    if req.encoding and req.encoding not in MacroEngine.FILE_ENCODINGS:
        return f"알 수 없는 인코딩입니다: {req.encoding}"
    if req.list_kind and req.list_kind not in FILE_LIST_KINDS:
        return f"알 수 없는 목록 종류입니다: {req.list_kind}"
    if req.on_error and req.on_error not in FILE_ON_ERROR:
        return f"알 수 없는 실패 시 동작입니다: {req.on_error}"
    if req.op == "replace" and not req.find:
        return "파일에서 찾을 텍스트가 필요합니다."
    if req.op == "append_row" and not (req.content or "").strip():
        return "추가할 열을 입력해 주세요(한 줄에 한 열)."
    # 전체 경로가 아니면 실행할 때 엉뚱한 폴더 기준이 된다 - 만들 때 알린다(${변수}가 든 경로는 실행 때 본다).
    for value, what in ((req.path, "대상"), (req.dest, "목적지")):
        text = (value or "").strip()
        if text and "${" not in text and not os.path.isabs(MacroEngine.resolve_user_path(text)):
            return (f"{what} 경로 '{text}'는 전체 경로가 아닙니다. '바탕화면\\보고서'처럼 바탕화면·문서·다운로드로 "
                    f"시작하거나 'C:\\작업\\보고서.xlsx'처럼 드라이브부터 입력하세요.")
    return None


@app.post("/api/action/create_file_op")
def create_file_op(req: FileOpCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    problem = _validate_file_op(req)
    if problem:
        return {"status": "error", "message": problem}
    save_snapshot()

    aid = engine._create_action_entry("file_op", [])
    action = engine.actions[aid]
    action["op"] = req.op
    action["path"] = req.path.strip()
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    for field in ("dest", "content", "encoding", "overwrite", "permanent",
                  "recursive", "name_pattern", "list_kind", "full_path", "on_error", "csv_header",
                  "find", "replace_all"):
        value = getattr(req, field)
        if value not in (None, ""):
            action[field] = value

    var_name = (req.var_name or "").strip()
    if var_name and req.op in FILE_OPS_RETURN_VALUE:
        action["var_name"] = var_name
        if var_name not in engine.variables:
            # 숫자를 담는 작업은 숫자로 시작해야 조건의 크기 비교가 처음부터 통한다.
            initial = 0.0 if req.op in ("exists", "size") else ""
            engine.variables[var_name] = initial
            engine.variable_initial.setdefault(var_name, initial)

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


COMMAND_SHELLS = MacroEngine.COMMAND_SHELLS
COMMAND_ON_ERROR = ("continue", "stop", "ask")


class RunCommandCreateRequest(NewActionRequest):
    """🖥 명령을 실행하고 **결과를 받아온다.**

    ▶️ 프로그램 실행과 일부러 다른 액션이다 - 그쪽은 켜고 잊는다. 이쪽은 기다렸다가
    화면에 찍힌 글자와 종료 코드를 변수에 담는다(macro_core._run_command 주석 참고)."""
    cycle_index: int
    command: str
    shell: str = "powershell"
    name: Optional[str] = None
    working_dir: Optional[str] = None
    wait: bool = True
    timeout: Optional[float] = None
    timeout_unit: Optional[str] = None
    output_var: Optional[str] = None
    exit_code_var: Optional[str] = None
    on_error: Optional[str] = None


@app.post("/api/action/create_run_command")
def create_run_command(req: RunCommandCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    command = (req.command or "").strip()
    if not command:
        return {"status": "error", "message": "실행할 명령이 필요합니다."}
    if req.shell not in COMMAND_SHELLS:
        return {"status": "error", "message": f"알 수 없는 셸입니다: {req.shell}"}
    if req.on_error and req.on_error not in COMMAND_ON_ERROR:
        return {"status": "error", "message": f"알 수 없는 실패 시 동작입니다: {req.on_error}"}
    if req.timeout is not None and req.timeout <= 0:
        # 0이나 음수를 받아주면 "제한 없음"처럼 보이는데, 실제로는 시작하자마자 강제
        # 종료된다. 무제한을 아예 두지 않는 이유는 매달린 명령이 F10도 막기 때문이다.
        return {"status": "error", "message": "제한 시간은 0보다 커야 합니다."}
    save_snapshot()

    aid = engine._create_action_entry("run_command", [])
    action = engine.actions[aid]
    action["command"] = command
    action["shell"] = req.shell
    action["wait"] = bool(req.wait)
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    for field in ("working_dir", "timeout", "timeout_unit", "on_error"):
        value = getattr(req, field)
        if value not in (None, ""):
            action[field] = value
    # 결과를 담을 변수는 **기다릴 때만** 뜻이 있다. 안 기다리면 담을 결과가 없는데
    # 변수만 만들어지면 사용자는 값이 안 채워지는 이유를 알 수 없다.
    for field in ("output_var", "exit_code_var"):
        name = (getattr(req, field) or "").strip()
        if not name or not req.wait:
            continue
        action[field] = name
        if name not in engine.variables:
            engine.variables[name] = "" if field == "output_var" else 0.0
            engine.variable_initial.setdefault(name, engine.variables[name])

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid}


TEXT_EDIT_OPS = ("trim", "upper", "lower", "replace", "extract", "number",
                 "substring", "split", "length", "count")
TEXT_EDIT_NO_MATCH = ("keep", "empty", "stop")


class TextEditCreateRequest(NewActionRequest):
    """✂️ 이미 가진 글자를 손봐서 변수에 담는 액션.

    변수에 값 저장(CaptureValueCreateRequest)과 나란한 짝이라 모양도 같게 두었다 - 그쪽은
    바깥에서 가져오고 이쪽은 가진 것을 손본다. 연산을 액션 종류로 쪼개지 않고 op로
    고르게 한 이유도 같다(macro_core._capture_value 주석 참고)."""
    cycle_index: int
    var_name: str
    op: str = "trim"
    source_text: str = ""
    name: Optional[str] = None
    on_no_match: Optional[str] = None
    find: Optional[str] = None            # replace / count
    replace_with: Optional[str] = None    # replace
    use_regex: Optional[bool] = None      # replace
    case_sensitive: Optional[bool] = None # replace(정규식) / extract
    pattern: Optional[str] = None         # extract
    group: Optional[int] = None           # extract
    extract_all: Optional[bool] = None    # extract
    start: Optional[int] = None           # substring
    length: Optional[int] = None          # substring
    separator: Optional[str] = None       # split
    index: Optional[str] = None           # split ("all" 또는 숫자)


@app.post("/api/action/create_text_edit")
def create_text_edit(req: TextEditCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    var_name = (req.var_name or "").strip()
    if not var_name:
        return {"status": "error", "message": "결과를 저장할 변수 이름이 필요합니다."}
    if req.op not in TEXT_EDIT_OPS:
        return {"status": "error", "message": f"알 수 없는 텍스트 연산입니다: {req.op}"}
    if req.on_no_match and req.on_no_match not in TEXT_EDIT_NO_MATCH:
        return {"status": "error",
                "message": f"알 수 없는 '찾지 못했을 때' 동작입니다: {req.on_no_match}"}
    if req.op in ("replace", "count") and not req.find:      # 공백도 찾을 수 있는 텍스트다
        return {"status": "error", "message": "찾을 텍스트가 필요합니다."}
    if req.op == "extract" and not (req.pattern or "").strip():
        return {"status": "error", "message": "추출할 정규식이 필요합니다."}
    if req.op == "split" and req.index and str(req.index).lower() != "all":
        try:
            int(req.index)
        except (TypeError, ValueError):
            return {"status": "error",
                    "message": "몇 번째 조각인지는 숫자이거나 '전부'여야 합니다."}

    # 정규식은 **만드는 자리에서** 걸러야 한다. 실행 중에야 알게 되면 그때는 매크로가
    # 이미 돌고 있고, 사용자는 창을 다시 열어 어디가 틀렸는지 찾아야 한다.
    for raw in ((req.pattern,) if req.op == "extract"
                else (req.find,) if (req.op == "replace" and req.use_regex) else ()):
        try:
            engine._compile_user_pattern(raw or "", {"case_sensitive": req.case_sensitive})
        except ValueError as exc:
            return {"status": "error", "message": str(exc)}

    save_snapshot()

    aid = engine._create_action_entry("text_edit", [])
    action = engine.actions[aid]
    action["var_name"] = var_name
    action["op"] = req.op
    action["source_text"] = req.source_text or ""
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    if req.on_no_match:
        action["on_no_match"] = req.on_no_match
    for field in ("find", "replace_with", "use_regex", "case_sensitive", "pattern",
                  "group", "extract_all", "start", "length", "separator", "index"):
        value = getattr(req, field)
        if value is not None:
            action[field] = value

    # 담을 변수가 아직 없으면 만들어 둔다(변수에 값 저장과 같은 이유 - 변수 탭에서 안 보이면
    # "값이 어디 갔지"가 된다).
    if var_name not in engine.variables:
        engine.variables[var_name] = ""
        engine.variable_initial.setdefault(var_name, "")

    _place_new_action_step(req.cycle_index, {
        "action_id": aid,
        "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0,
        "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)
    broadcast_state_update()
    return {"status": "created", "action_id": aid, "var_name": var_name}


# 새로 만드는 '나타날 때까지 기다리기'의 최대 대기(초). 화면(main.js)과 같은 값이다(테스터 점검 H3·H4).
NEW_TRIGGER_TIMEOUT_SECONDS = 30


@app.post("/api/action/create_find_click")
def create_find_click(req: FindClickCreateRequest):
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    find_click_error = _find_click_settings_error(req)
    if find_click_error:
        return {"status": "error", "message": find_click_error}

    has_target = bool(req.images) if req.target_type == "image" else bool(req.texts)
    if not has_target:
        # 대상 없는 "화면 인식 클릭"은 만들 수 있어도 쓸모가 없고, **내보냈다 다시 읽을 수도
        # 없다**: .ams 파서가 "찾을 이미지 파일 이름이 필요합니다"로 거절해 그 매크로
        # 파일 전체가 안 열린다. 여기서 has_target을 이미 계산해 트리거를 건너뛰면서도
        # 액션은 그대로 만들고 있었다 - 없다는 것을 알면서 만든 셈이다.
        return {"status": "error", "code": "missing_target",
                "message": "찾을 이미지 또는 텍스트를 하나 이상 지정하세요."}
    save_snapshot()
    cyc = engine.cycles[req.cycle_index]
    cyc.setdefault("actions", [])
    cond_index = None
    placing = req.place and engine.should_place_new_action()
    if req.attach_trigger and has_target and placing:
        # 클릭 대상과 동일한 조건을 만들어 "뜰 때까지 대기"(trigger_mode=always) 트리거로 건다.
        cond = {
            "cond_type": req.target_type,
            "name": (req.name or "찾을 대상") + " 감시",
            "trigger_mode": "always",   # 화면에 존재하는 즉시 통과(등장 대기)
            "search_regions": req.search_regions,
            "match_mode": "any",
        }
        if req.target_type == "text":
            cond["text_match"] = "word"     # 새로 만드는 글자 감시는 낱말 시작부터(4차 점검 A3)
        if req.target_type == "image":
            cond["images"] = req.images or []
            cond["threshold"] = _threshold_or_default(req.threshold)
            _stamp_image_scale(cond)
        else:
            cond["texts"] = req.texts or []
        engine.conditions.append(cond)
        cond_index = len(engine.conditions) - 1
        # 끝없이 기다리지 않게 30초 뒤 정지(테스터 점검 H4) - 2일차처럼 화면이 바뀌면 실패 화면이 떠야 고칠 수 있다.
        cyc["actions"].append({"type": "trigger", "cond_index": cond_index,
                               "timeout": NEW_TRIGGER_TIMEOUT_SECONDS, "timeout_unit": "s",
                               "not_detected_action": "stop"})
        # 짝이 되는 끝 표시 - 없으면 블록 모드가 뒤따르는 액션을 전부 이 트리거
        # 안에 넣어 그린다(add_trigger_to_cycle의 주석 참고).
        cyc["actions"].append({"type": "trigger_end"})

    aid = engine._create_action_entry("find_click", [])
    action = engine.actions[aid]
    if req.name:
        action["name"] = get_unique_action_name(req.name, aid)
        engine.invalidate_action_name_cache()
    action["target_type"] = req.target_type
    if req.target_type == "image":
        action["images"] = req.images or []
        action["threshold"] = _threshold_or_default(req.threshold)
    else:
        action["texts"] = req.texts or []
    if req.search_regions is not None: action["search_regions"] = req.search_regions
    if req.target_type == "image":
        _stamp_image_scale(action)
    action["click_mode"] = req.click_mode or "best"
    action["click_button"] = req.click_button or "left"
    action["not_found_action"] = req.not_found_action or "skip"
    action["repeat_mode"] = req.repeat_mode or "once"
    if req.repeat_mode == "duration":
        action["repeat_duration"] = _loop_duration_or_default(req.repeat_duration, 10.0)
        action["repeat_duration_unit"] = req.repeat_duration_unit or "s"
        action["scan_interval"] = _loop_duration_or_default(req.scan_interval, 0.3)

    _place_new_action_step(req.cycle_index, {
        "action_id": aid, "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
        "interval_min": 0.5, "interval_max": 2.0, "interval_min_unit": "s", "interval_max_unit": "s",
        "loop_mode": "count", "loop_count": 1, "loop_duration": 60.0, "loop_duration_unit": "s",
    }, place=req.place)

    broadcast_status("화면 인식 클릭 액션 생성됨" + ("  (등장 대기 트리거 포함)" if cond_index is not None else "")
                     + ("" if placing else "  (사이클에 추가하지 않음)"))
    broadcast_state_update()
    return {"status": "created", "action_id": aid, "cond_index": cond_index}

class RecordEditContext(BaseModel):
    opened_seq: StrictInt
    macro_fingerprint: str


class CycleOccurrenceEdit(RecordEditContext):
    cycle_index: StrictInt = Field(ge=0)
    step_index: StrictInt = Field(ge=0)
    destination: StrictInt = Field(ge=0)
    wait_ms: float = Field(ge=0, le=86_400_000, allow_inf_nan=False)


@app.post("/api/cycle/step/occurrence")
@_record_review_document_change()
def edit_cycle_occurrence(req: CycleOccurrenceEdit):
    """Change just this use of an action. Never cross a condition or group boundary."""
    if (req.opened_seq != _OPENED_SEQ[0] or req.macro_fingerprint != engine.macro_fingerprint()
            or req.cycle_index >= len(engine.cycles)):
        return {"status": "changed"}
    cycle = engine.cycles[req.cycle_index]
    steps = cycle.get("actions", [])
    lo, hi = sorted((req.step_index, req.destination))
    if (hi >= len(steps) or cycle.get("action_order_str")
            or any(not isinstance(item, dict) or not item.get("action_id")
                   or _step_kind(item) not in (None, "", "action") for item in steps[lo:hi+1])):
        return {"status": "error"}
    step = steps[req.step_index]
    if step.get("interval_mode", "fixed") != "fixed" or step.get("interval_expression") or step.get("interval_expr"):
        return {"status": "error"}
    save_snapshot()
    step.update(interval=req.wait_ms, interval_unit="ms")
    steps.insert(req.destination, steps.pop(req.step_index))
    broadcast_state_update()
    return {"status": "updated"}


# 칸이 같아 종류만 바꿀 수 있는 짝(블록 모드의 좌클릭/우클릭, 위로/아래로).
ACTION_TYPE_SWAPS = (frozenset(("single", "right")), frozenset(("scroll_up", "scroll_down")))


class ActionEditRequest(BaseModel):
    action_id: str
    action_type: Optional[str] = None
    record_edit_context: Optional[RecordEditContext] = None
    name: Optional[str] = None
    # 사람이 남기는 메모. 실행에는 아무 영향이 없고, **왜 이 액션이 여기 있는지**를
    # 나중에(또는 다른 사람이) 읽기 위한 것이다. 사이클 100개짜리 매크로에서는
    # 이름만으로는 "이건 왜 있지"에 답할 수 없다.
    memo: Optional[str] = None
    # 되돌릴 수 없는 액션인가: auto(이름으로 짐작) | yes | no. AI가 길을 정한 실행에서 이 액션 앞에서 사람에게 묻는다.
    irreversible: Optional[str] = None
    # 📥 변수에 값 저장 / 🪟 창 닫기의 편집용 필드. 없으면 ✏️로 열어도 이름과 메모만 고칠 수 있고,
    # 정작 바꾸고 싶은 것(어느 변수에, 어느 창을)은 손댈 수 없다.
    var_name: Optional[str] = None
    source: Optional[str] = None
    format: Optional[str] = None
    on_multiple: Optional[str] = None
    ocr_layout: Optional[str] = None
    target: Optional[str] = None
    title_pattern: Optional[str] = None
    process_name: Optional[str] = None
    coords: Optional[list] = None
    buttons: Optional[list] = None
    keys: Optional[list] = None
    intervals: Optional[list] = None
    interval_units: Optional[list] = None
    durations: Optional[list] = None
    paths: Optional[list] = None
    click_snap_slots: Optional[List[Optional[StrictStr]]] = None
    original_slots: Optional[List[Optional[StrictInt]]] = None
    ime_hangul: Optional[StrictBool] = None     # 녹화 앞의 한/영을 지워 시작 상태가 바뀌었을 때만 온다
    key: Optional[str] = None
    modifiers: Optional[list] = None
    drag_duration: Optional[float] = None
    playback_speed: Optional[float] = None
    scroll_amount: Optional[int] = None
    use_fixed_position: Optional[bool] = None
    input_mode: Optional[str] = None
    # "화면 인식 클릭"(find_click) 필드 - _apply_find_click_fields로 반영
    target_type: Optional[str] = None
    images: Optional[List[str]] = None
    texts: Optional[List[str]] = None
    threshold: Optional[float] = None
    search_regions: Optional[List[List[int]]] = None
    click_mode: Optional[str] = None
    click_button: Optional[str] = None
    not_found_action: Optional[str] = None
    repeat_mode: Optional[str] = None
    repeat_duration: Optional[float] = None
    repeat_duration_unit: Optional[str] = None
    scan_interval: Optional[float] = None
    # ▶️ 프로그램 실행 액션(type="launch")과 📋 붙여넣기의 파일 모드가 함께 쓴다.
    path: Optional[str] = None
    args: Optional[str] = None
    wait_window: Optional[float] = None          # ▶️ 프로그램 실행: 창 표시 대기(초)
    wait_title: Optional[str] = None
    # 📋 붙여넣기(type="paste"). source는 위 capture_value와 같은 칸을 쓰되,
    # 허용값이 다르므로 액션 종류를 보고 가른다(아래 적용부 참고).
    text: Optional[str] = None
    encoding: Optional[str] = None
    # 🌐 웹페이지 조작(type="browser"). url/value/var_name/timeout은 위와 같은 칸을 쓴다.
    selector: Optional[str] = None
    script: Optional[str] = None
    url: Optional[str] = None
    url_filter: Optional[str] = None
    port: Optional[int] = None
    value: Optional[str] = None
    # 🌐 관리형 브라우저. backend를 보내면 방식을 바꾸는 것이고, 다른 방식의 칸은 지워진다.
    backend: Optional[str] = None
    target_kind: Optional[str] = None
    target_value: Optional[str] = None
    target_role: Optional[str] = None
    # 🪟 창 크기·위치 조절(type="window_ctl"). target/title_pattern/process_name은 창 닫기와
    # 같은 칸을 쓴다(뜻도 같다). op는 아래 적용부에서 액션 종류로 허용값을 가른다.
    x: Optional[int] = None
    y: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    # 📸 화면 저장(type="screenshot") / 🔔 알림(type="notify").
    # path·var_name·search_regions는 위와 같은 칸을 나눠 쓴다.
    area: Optional[str] = None
    message: Optional[str] = None
    remote: Optional[bool] = None
    screenshot: Optional[bool] = None
    sound: Optional[bool] = None
    desktop: Optional[bool] = None
    # 📁 파일·폴더 작업(type="file_op"). 만들기(create_file_op)와 같은 칸들이다.
    # op는 텍스트 가공과 칸을 나눠 쓰므로 **액션 종류를 보고 허용값을 가른다**(아래 적용부).
    dest: Optional[str] = None
    content: Optional[str] = None
    name_pattern: Optional[str] = None
    overwrite: Optional[bool] = None
    permanent: Optional[bool] = None
    recursive: Optional[bool] = None
    list_kind: Optional[str] = None
    full_path: Optional[bool] = None
    csv_header: Optional[str] = None
    replace_all: Optional[bool] = None      # 📁 글자 바꾸기(찾을 글자는 텍스트 가공과 같은 find 칸)
    # 🖥 명령 실행(type="run_command"). 만들기(create_run_command)와 같은 칸들이다.
    command: Optional[str] = None
    shell: Optional[str] = None
    working_dir: Optional[str] = None
    wait: Optional[bool] = None
    timeout: Optional[float] = None
    timeout_unit: Optional[str] = None
    output_var: Optional[str] = None
    exit_code_var: Optional[str] = None
    on_error: Optional[str] = None
    # 🤖 AI에게 일 시키기(type="ai_task"). 폴더·제한 시간·답 변수는 위 명령 실행 칸을 같이 쓴다.
    provider: Optional[str] = None
    prompt: Optional[str] = None
    allow_edits: Optional[bool] = None
    # ✂️ 텍스트 가공(type="text_edit"). 만들기(create_text_edit)와 같은 칸들이다.
    op: Optional[str] = None
    source_text: Optional[str] = None
    on_no_match: Optional[str] = None
    find: Optional[str] = None
    replace_with: Optional[str] = None
    use_regex: Optional[bool] = None
    case_sensitive: Optional[bool] = None
    pattern: Optional[str] = None
    group: Optional[int] = None
    extract_all: Optional[bool] = None
    start: Optional[int] = None
    length: Optional[int] = None
    separator: Optional[str] = None
    index: Optional[str] = None
    # 🔁 실패하면 다시 시도 - macro_core._run_action_with_retry가 읽는다.
    # retry_cond_index만 "None = 안 건드림" 규약에서 빠진다. 조건 선택을 비우는 것이 곧
    # "성공 확인을 지운다"는 뜻이라, None을 안 건드림으로 처리하면 지웠는데 옛 조건이
    # 그대로 남는다(조건 편집의 poll_interval과 같은 사정).
    retry_enabled: Optional[bool] = None
    retry_cond_index: Optional[int] = None
    retry_expect: Optional[str] = None
    retry_timeout: Optional[float] = None
    retry_timeout_unit: Optional[str] = None
    retry_max: Optional[int] = None
    retry_on_fail: Optional[str] = None

def _apply_action_memo(action, memo):
    """액션에 사람 메모를 넣거나 지운다.

    빈 문자열은 "지웠다"는 뜻이라 키 자체를 없앤다. 남겨두면 저장 파일과 .ams에 빈
    메모가 계속 따라다녀, 메모를 한 번도 안 쓴 파일과 모양이 달라진다."""
    text = (memo or "").strip()
    if text:
        action["memo"] = text
    else:
        action.pop("memo", None)
    return action


# 결과를 담을 변수는 액션 종류·연산마다 "처음 값"이 다르다. 만들기 엔드포인트들이
# 각자 쓰던 규칙을 한곳에 모은 것이다 - 숫자를 담는 자리는 숫자로 시작해야 조건의
# 크기 비교가 첫 실행 전부터 통한다.
_RESULT_VAR_OPS = {
    # 액션 종류 : (그 연산일 때만 담긴다 / None이면 언제나, 숫자로 시작할 연산들)
    "file_op": (FILE_OPS_RETURN_VALUE, ("exists", "size")),
    "browser": (BROWSER_OPS_RETURN_VALUE, ("exists",)),
    "process_ctl": (PROCESS_OPS_RETURN_VALUE, PROCESS_OPS_RETURN_VALUE),
    "text_edit": (None, ()),
    "screenshot": (None, ()),
    "capture_value": (None, ()),
    "run_command": (None, ()),
    "ai_task": (None, ()),
}


def _ensure_result_variable(action, field):
    """액션이 결과를 담을 변수를 **변수 관리 탭에 미리 만들어 둔다.**

    만들기는 전부 이렇게 하는데 수정은 안 했다. 그래서 액션을 고쳐 담을 변수 이름을
    바꾸면 그 변수는 **한 번 돌려 보기 전까지 아무 데도 안 보였다** - 변수 탭에 없으니
    처음 값을 정할 수도, 조건에 걸 수도, `${이름}`으로 쓸 수 있는지 확인할 수도 없다.
    사이클의 for_each 변수도 같은 이유로 edit_cycle에서 만들어 두고 있다.

    **담길 일이 없는 자리에는 만들지 않는다.** 예를 들어 안 기다리는 명령 실행은 받아올
    결과가 없는데 변수만 생기면, 사용자는 값이 안 채워지는 이유를 알 수 없다.
    """
    atype = action.get("type")
    rule = _RESULT_VAR_OPS.get(atype)
    if rule is None:
        return
    allowed_ops, numeric_ops = rule
    op = action.get("op")
    if allowed_ops is not None and op not in allowed_ops:
        return
    if atype == "run_command" and not action.get("wait", True):
        return

    name = str(action.get(field) or "").strip()
    if not name or name in engine.variables:
        return
    initial = 0.0 if (field == "exit_code_var" or op in numeric_ops) else ""
    engine.variables[name] = initial
    engine.variable_initial.setdefault(name, initial)


def _fit_multi_rows(action, points, sent_buttons):
    """여러 곳 클릭의 나란한 목록을 새 좌표에 맞춘다 - 블록 모드는 좌표와 단추만 보낸다.

    뒤를 자르기만 하면 가운데 점을 지웠을 때 다른 점의 간격·확인 그림이 붙는다. 옛 점과 새 점을 견주어 값이
    그 점을 따라가게 하고, 자리가 바뀌었거나 어느 점이었는지 애매하면 확인 그림은 뗀다(옮긴 클릭은 옮긴 자리를 누른다)."""
    rows = {field: action[field] for field in engine.RECORD_PARALLEL_FIELDS
            if isinstance(action.get(field), (list, tuple))}
    was = [engine._saved_coordinate_pair(point) for point in rows.get("coords", ())]
    now = [engine._saved_coordinate_pair(point) for point in points]
    old, new = was, now
    if sent_buttons is not None:
        old, new = ([(spot, names[i] if i < len(names) else "left") for i, spot in enumerate(spots)]
                    for spots, names in ((was, rows.get("buttons", ())), (now, sent_buttons)))
    regions = _changed_regions(old, new)
    if regions is None:                    # 견줄 것이 너무 많다 - 아래에서 같은 자리끼리 차례대로 잇는다
        regions = [(0, len(old), 0, len(new))]
    source, i, j = [None] * len(new), 0, 0     # 새 점마다 옛 점의 번호
    for a, b, c, d in [*regions, (len(old), len(old), len(new), len(new))]:
        source[j:c] = range(i, a)
        i, j = b, d
    left = dict.fromkeys(i for a, b, _c, _d in regions for i in range(a, b))
    for before, after in ((old, new), (was, now)):             # 차례를 옮긴 점, 단추만 바꾼 점
        waiting = {}
        for i in left:
            waiting.setdefault(before[i], []).append(i)
        for j, spot in enumerate(after):
            if source[j] is None and waiting.get(spot):
                source[j] = waiting[spot].pop(0)
                del left[source[j]]
    for a, b, c, d in regions:                                 # 제자리에서 좌표만 바뀐 점
        for j, i in zip([j for j in range(c, d) if source[j] is None], [i for i in range(a, b) if i in left]):
            source[j] = i

    if source != list(range(len(old))):
        defaults = {"buttons": "left", "intervals": engine.interval, "interval_units": "s", "keys": "",
                    "durations": 100.0, "paths": None, "click_snap_slots": None}
        for field, default in defaults.items():
            if field in rows:
                action[field] = [rows[field][i] if i is not None and i < len(rows[field]) else default for i in source]
    if "click_snap_slots" in rows:
        pictures = [rows["click_snap_slots"][i] if i < len(rows["click_snap_slots"]) else None for i in range(len(was))]
        same_spot, now_spot = {}, {}
        for i, spot in enumerate(was):
            same_spot.setdefault(spot, []).append(i)
        for spot, i in zip(now, source):
            now_spot.setdefault(spot, []).append(i)
        kept = [i for i in source if i is not None]
        in_order = kept == sorted(kept)                        # 차례가 바뀌었으면 같은 자리 중 어느 것인지 모른다
        action["click_snap_slots"] = [
            pictures[i] if i is not None and spot == was[i]
            and (in_order and now_spot[spot] == same_spot[spot] or len({pictures[k] for k in same_spot[spot]}) == 1) else None
            for spot, i in zip(now, source)]


def _recording_rows_error(action):
    """녹화·다중 클릭의 나란한 목록이 말이 되는지 본다. 좌표보다 짧은 목록은 옛 녹화에 있어 막지 않는다."""
    if action.get("type") not in ("record", "multi"):
        return None
    unknown = engine.unknown_recording_input(action)
    if unknown is not None:
        return f"{unknown + 1}번째 입력의 종류를 알 수 없습니다. 클릭·키·스크롤·드래그 중에서 선택해 주세요."
    count = len(action.get("coords") or [])
    if any(isinstance(action.get(field), list) and len(action[field]) > count
           for field in engine.RECORD_PARALLEL_FIELDS):
        return "녹화의 입력 수와 좌표 수가 맞지 않습니다. 편집 창을 다시 열어 주세요."
    return None


def _action_settings_error(action):
    """액션 **한 벌 전체**가 말이 되는지 본다.

    만들 때 거절하는 설정은 고칠 때도 거절해야 한다. 만들기 검사는 요청 하나만 보면 됐지만,
    고치기는 **보내온 칸과 이미 저장돼 있던 칸이 섞여** 결과가 정해진다. 그래서 칸을 하나씩
    따로 보면 "주소를 지운 웹 이동"이나 "영역을 안 고른 영역 저장"처럼 **둘이 함께여야만
    말이 되는** 조합을 놓친다. 그대로 저장되면 사용자는 성공한 줄 알고 매크로를 돌리고,
    실행 중에야 실패한다 - 그때는 창을 다시 열어 어디가 틀렸는지 찾아야 한다.

    메시지는 만들기 쪽과 같은 문장을 쓴다. 같은 잘못에 다른 말이 나오면 사용자는 다른
    문제로 읽는다."""
    atype = action.get("type")
    op = action.get("op")

    def 빈칸(key):
        return not str(action.get(key) or "").strip()

    if atype == "browser":
        backend = action.get("backend") or "cdp"
        if backend not in BROWSER_BACKENDS:
            return f"알 수 없는 브라우저 방식입니다: {backend}"
        if backend in SEMANTIC_BROWSER_BACKENDS:
            if op not in MANAGED_BROWSER_OPS:
                return "RUNNIVE가 여는 브라우저에서는 자바스크립트 실행을 사용할 수 없습니다."
            problem = _managed_browser_target_error(
                op, action.get("target_kind"), action.get("target_value"), action.get("target_role"))
            if problem:
                return problem
        elif op in BROWSER_OPS_NEED_SELECTOR and 빈칸("selector"):
            return "다룰 대상의 선택자(CSS)가 필요합니다."
        if op == "goto" and 빈칸("url"):
            return "이동할 주소가 필요합니다."
        if op == "eval" and 빈칸("script"):
            return "실행할 스크립트가 필요합니다."
        if op in BROWSER_OPS_RETURN_VALUE and op != "wait_download" and 빈칸("var_name"):
            return "결과를 저장할 변수 이름이 필요합니다."
    elif atype == "file_op":
        if 빈칸("path"):
            return "대상 경로가 필요합니다."
        if op == "replace" and not action.get("find"):
            return "파일에서 찾을 텍스트가 필요합니다."
        if op in FILE_OPS_NEED_TARGET and 빈칸("dest"):
            return "복사·이동에는 목적지 경로가 필요합니다."
        if op in FILE_OPS_RETURN_VALUE and 빈칸("var_name"):
            return "결과를 저장할 변수 이름이 필요합니다."
        encoding = action.get("encoding")
        if encoding and encoding not in MacroEngine.FILE_ENCODINGS:
            return f"알 수 없는 인코딩입니다: {encoding}"
    elif atype == "run_command":
        if 빈칸("command"):
            return "실행할 명령이 필요합니다."
    elif atype == "ai_task":
        if action.get("provider") not in MacroEngine.AI_TASK_PROVIDERS:
            return "작업을 요청할 AI는 Claude Code 또는 Codex입니다."
        if 빈칸("prompt"):
            return "AI에게 전송할 프롬프트가 필요합니다."
        if re.search(r"\$\{\s*비밀\s*:", str(action.get("prompt") or "")):
            return "저장한 보안 키는 AI에게 전송하지 않습니다. 글에서 ${비밀:…}을 제외하세요."
        if 빈칸("working_dir"):
            return "AI가 일할 폴더가 필요합니다."
    elif atype == "process_ctl":
        if 빈칸("process_name"):
            return "프로그램 이름이 필요합니다 (예: notepad.exe)."
        if op == "running" and 빈칸("var_name"):
            return "결과를 저장할 변수 이름이 필요합니다."
    elif atype in ("window_ctl", "close_window"):
        if atype == "window_ctl" and op == "wait":
            if (action.get("target") or "match") != "match":
                return "창 표시 대기는 창 제목이나 프로그램 이름으로 찾습니다."
            if 빈칸("title_pattern") and 빈칸("process_name"):
                return "기다릴 창의 제목이나 프로그램 이름 중 하나는 필요합니다."
            if action.get("timeout") is not None:
                try:
                    seconds = float(action["timeout"]) * unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
                except (TypeError, ValueError, OverflowError):
                    return "창을 기다릴 시간이 숫자가 아닙니다."
                problem = _window_wait_error(seconds)
                if problem:
                    return problem
        if action.get("target") == "match" and 빈칸("title_pattern") and 빈칸("process_name"):
            무엇 = "닫을" if atype == "close_window" else "다룰"
            return f"{무엇} 창의 제목이나 프로그램 이름 중 하나는 필요합니다."
    elif atype == "screenshot":
        if 빈칸("path"):
            return "저장할 파일 경로가 필요합니다."
        if action.get("area") == "region" and not action.get("search_regions"):
            return "저장할 영역을 지정해 주세요."
    elif atype == "notify":
        if 빈칸("message"):
            return "전송할 문구가 필요합니다."
    elif atype == "text_edit":
        if 빈칸("var_name"):
            return "결과를 저장할 변수 이름이 필요합니다."
        if op in ("replace", "count") and not action.get("find"):
            return "찾을 텍스트가 필요합니다."
        if op == "extract" and 빈칸("pattern"):
            return "추출할 정규식이 필요합니다."
        index = action.get("index")
        if op == "split" and index not in (None, "") and str(index).lower() != "all":
            try:
                int(index)
            except (TypeError, ValueError):
                return "몇 번째 조각인지는 숫자이거나 '전부'여야 합니다."
    return None


@app.post("/api/action/edit")
@_record_review_document_change()
def edit_action(req: ActionEditRequest):
    context = req.record_edit_context
    if context is not None and (
        context.opened_seq != _OPENED_SEQ[0]
        or context.macro_fingerprint != engine.macro_fingerprint()
    ):
        return JSONResponse(status_code=409, content={
            "status": "error",
            "reason": "record_edit_changed",
            "message": "편집하는 동안 매크로가 변경됐습니다. 녹화 편집 창을 다시 열어 최신 입력을 확인하세요.",
        })
    if req.action_id in engine.actions:
        action = engine.actions[req.action_id]
        # 아래 필드들은 잘못되면 요청 전체를 거절한다. 이름·메모 등 앞쪽 필드를 바꾼 뒤
        # 검사하면 응답은 실패인데 일부 변경과 undo만 남으므로, 모든 검증을 먼저 끝낸다.
        key_error = _key_input_error(req)
        if key_error:
            return {"status": "error", "message": key_error}
        if (req.action_type is not None and req.action_type != action.get("type")
                and frozenset((req.action_type, action.get("type"))) not in ACTION_TYPE_SWAPS):
            return {"status": "error", "message": "액션의 종류는 변경할 수 없습니다. 새 액션을 만드세요."}
        if req.shell is not None and req.shell not in COMMAND_SHELLS:
            return {"status": "error", "message": f"알 수 없는 셸입니다: {req.shell}"}
        _launch_problem = _launch_wait_error(req)
        if _launch_problem:
            return {"status": "error", "message": _launch_problem}
        if req.on_error is not None and req.on_error not in COMMAND_ON_ERROR:
            return {"status": "error",
                    "message": f"알 수 없는 실패 시 동작입니다: {req.on_error}"}
        if req.timeout is not None and req.timeout <= 0:
            return {"status": "error", "message": "제한 시간은 0보다 커야 합니다."}
        if req.area is not None and req.area not in SCREENSHOT_AREAS:
            return {"status": "error", "message": f"알 수 없는 저장 범위입니다: {req.area}"}
        if req.list_kind is not None and req.list_kind not in FILE_LIST_KINDS:
            return {"status": "error",
                    "message": f"알 수 없는 목록 종류입니다: {req.list_kind}"}
        if req.port is not None and not (1 <= req.port <= 65535):
            return {"status": "error",
                    "message": f"디버깅 포트가 올바르지 않습니다: {req.port}"}
        if (req.playback_speed is not None
                and (not _is_nonnegative_finite_number(req.playback_speed)
                     or req.playback_speed <= 0)):
            return {"status": "error", "message": "녹화 재생 배속은 0보다 큰 유한한 숫자여야 합니다."}
        for values, label in ((req.durations, "녹화 누름 시간"),
                              (req.intervals, "녹화 지점 간격")):
            if values is not None and any(
                    isinstance(value, bool) or not _is_nonnegative_finite_number(value)
                    for value in values):
                return {"status": "error", "message": f"{label}은 0 이상의 유한한 숫자여야 합니다."}
        validated_coords = None
        if req.coords is not None:
            coords = _coords_from_text(req.coords)
            validated_coords = _validated_request_coords(coords)
            if validated_coords is None:
                n = _bad_input_number(coords, _validated_request_coords)
                return {"status": "error", "message": f"{n}번째 입력의 좌표는 유한한 숫자 [x, y] 목록이어야 합니다."
                        if n else "좌표는 유한한 숫자 [x, y] 목록이어야 합니다."}
        validated_paths = None
        if req.paths is not None:
            paths = [_coords_from_text(path) if isinstance(path, list) else path for path in req.paths]
            validated_paths = _validated_request_paths(paths)
            if validated_paths is None:
                n = _bad_input_number(paths, _validated_request_paths)
                return {"status": "error", "message": f"{n}번째 입력의 드래그 경로는 유한한 숫자 [x, y] 목록이어야 합니다."
                        if n else "드래그 경로는 유한한 숫자 [x, y] 목록이어야 합니다."}
        if req.click_snap_slots is not None:
            coords = validated_coords if validated_coords is not None else action.get("coords")
            pictures = action.get("click_snaps") or {}
            if (action.get("type") not in ("record", "multi") or not isinstance(coords, (list, tuple))
                    or len(req.click_snap_slots) != len(coords)
                    or not isinstance(pictures, dict)
                    or any(key is not None and key not in pictures for key in req.click_snap_slots)):
                return {"status": "error", "message": "녹화의 클릭 확인 이미지가 변경됐습니다. 편집 창을 다시 열어 주세요."}
        ops_by_type = {
            "file_op": (FILE_OPS, "파일 작업"),
            "window_ctl": (WINDOW_OPS, "창 동작"),
            "process_ctl": (PROCESS_OPS, "프로그램 동작"),
            "browser": (BROWSER_OPS, "브라우저 동작"),
        }
        if req.op is not None:
            allowed_ops, what = ops_by_type.get(
                action.get("type"), (TEXT_EDIT_OPS, "텍스트 연산"))
            if req.op not in allowed_ops:
                return {"status": "error",
                        "message": f"알 수 없는 {what}입니다: {req.op}"}
        if req.on_no_match is not None and req.on_no_match not in TEXT_EDIT_NO_MATCH:
            return {"status": "error",
                    "message": f"알 수 없는 '찾지 못했을 때' 동작입니다: {req.on_no_match}"}
        if req.pattern is not None or (req.find is not None and req.use_regex):
            try:
                engine._compile_user_pattern(
                    (req.pattern if req.pattern is not None else req.find) or "",
                    {"case_sensitive": req.case_sensitive})
            except ValueError as exc:
                return {"status": "error", "message": str(exc)}
        retry_error = _retry_settings_error(req)
        if retry_error:
            return {"status": "error", "message": retry_error}
        if action.get("type") == "find_click":
            find_click_error = _find_click_settings_error(req)
            if find_click_error:
                return {"status": "error", "message": find_click_error}

        save_snapshot()
        # 아래 편집은 **사본에 먼저** 적용한다. 칸이 여럿 섞여야 비로소 말이 되는지
        # 알 수 있는 설정이 있어서(_action_settings_error 참고), 다 적용해 본 뒤에야
        # 검사할 수 있기 때문이다. 검사에서 걸리면 진짜 액션은 손도 안 댄 채 돌려보낸다.
        살아있는_액션, action = action, copy.deepcopy(action)
        if req.name is not None:
            if req.name == "":
                action.pop("name", None)
            else:
                action["name"] = get_unique_action_name(req.name, req.action_id)
            # Renaming here doesn't change len(engine.actions), so _get_unique_action_name's
            # size-based self-heal check wouldn't otherwise notice this name changed.
            engine.invalidate_action_name_cache()
        if req.action_type is not None:
            before, action["type"] = action.get("type"), req.action_type
            if req.action_type != before and req.name is None and re.fullmatch(
                    re.escape(DEFAULT_ACTION_NAMES[before]) + r"( ?\d+)?", str(action.get("name") or "")):
                action["name"] = get_unique_action_name(DEFAULT_ACTION_NAMES[req.action_type], req.action_id)
                engine.invalidate_action_name_cache()
        if req.memo is not None:
            _apply_action_memo(action, req.memo)
        if req.irreversible is not None:
            try:
                irreversible.apply_setting(action, req.irreversible)
            except ValueError as exc:
                return {"status": "error", "message": str(exc)}

        if req.var_name is not None and req.var_name.strip():
            action["var_name"] = req.var_name.strip()
        elif req.var_name is not None and (action.get("type") == "screenshot" or action.get("type") == "process_ctl"
                                           and (req.op or action.get("op")) == "wait_exit"):
            action.pop("var_name", None)        # 비워도 되는 칸이다 - 비우면 지운다
        # source는 변수에 값 저장과 붙여넣기가 같은 칸을 쓰지만 허용값이 다르다. 액션 종류를
        # 보지 않고 한쪽 목록으로만 검사하면 다른 쪽 편집이 조용히 무시된다.
        if req.source is not None:
            allowed = PASTE_SOURCES if action.get("type") == "paste" else CAPTURE_SOURCES
            if req.source in allowed:
                action["source"] = req.source
        if req.format is not None:
            action["format"] = req.format
        if req.on_multiple is not None and req.on_multiple in ("first", "all"):
            action["on_multiple"] = req.on_multiple
        if req.ocr_layout is not None and req.ocr_layout in OCR_LAYOUTS and action.get("type") == "capture_value":
            action["ocr_layout"] = req.ocr_layout
        if req.target is not None and req.target in CLOSE_WINDOW_TARGETS:
            action["target"] = req.target
        # 창 닫기의 대상 조건은 **빈 값이 지운다는 뜻**이다. 제목을 지우고 프로세스만
        # 남기는 편집이 안 되면 사용자는 액션을 지우고 다시 만들어야 한다.
        for field, value in (("title_pattern", req.title_pattern),
                             ("process_name", req.process_name)):
            if value is None:
                continue
            if value.strip():
                action[field] = value.strip()
            else:
                action.pop(field, None)
        # 📋 붙여넣기 / ▶️ 프로그램 실행. 예전에는 path와 args가 요청 모델에만 있고
        # 여기서 아무 데도 안 쓰여서, 보내도 조용히 버려졌다.
        if req.text is not None: action["text"] = req.text
        if req.path is not None: action["path"] = req.path.strip()
        if req.args is not None: action["args"] = req.args
        if action.get("type") == "launch":
            _apply_launch_wait(action, req)
        if req.encoding is not None and req.encoding in PASTE_ENCODINGS:
            action["encoding"] = req.encoding
        # 🖥 명령 실행.
        if req.shell is not None: action["shell"] = req.shell
        if req.on_error is not None: action["on_error"] = req.on_error
        if req.timeout is not None: action["timeout"] = req.timeout
        for field in ("command", "working_dir", "wait", "timeout_unit",
                      "output_var", "exit_code_var"):
            value = getattr(req, field)
            if value is not None:
                action[field] = value
        # 🤖 AI에게 일 시키기(그 액션에만 - provider·prompt는 다른 요청에서 다른 뜻으로 쓰일 수 있다).
        if action.get("type") == "ai_task":
            for field in ("provider", "prompt", "allow_edits"):
                value = getattr(req, field)
                if value is not None:
                    action[field] = value
        # 📸 화면 저장 / 🔔 알림.
        if req.area is not None: action["area"] = req.area
        for field in ("message", "remote", "screenshot", "sound", "desktop"):
            value = getattr(req, field)
            if value is not None:
                action[field] = value
        # 📁 파일·폴더 작업.
        for field in ("dest", "content", "name_pattern", "overwrite", "permanent",
                      "recursive", "full_path", "csv_header", "replace_all"):
            value = getattr(req, field)
            if value is not None:
                action[field] = value
        if req.list_kind is not None: action["list_kind"] = req.list_kind
        # 🌐 웹페이지 조작.
        if req.port is not None: action["port"] = req.port
        for field in ("selector", "script", "url", "url_filter", "value"):
            value = getattr(req, field)
            if value is not None:
                action[field] = value
        if action.get("type") == "browser" and req.backend is not None:
            if req.backend in SEMANTIC_BROWSER_BACKENDS:
                for field in BROWSER_CDP_ONLY_FIELDS:
                    action.pop(field, None)
                action["backend"] = req.backend
                for field in ("target_kind", "target_value", "target_role"):
                    value = getattr(req, field)
                    if value is not None:
                        action[field] = value
                if action.get("target_kind") != "role":
                    action.pop("target_role", None)
            else:
                # cdp가 기본값이라 칸을 아예 지운다(이 칸을 모르는 옛 파일과 같은 모양).
                for field in BROWSER_MANAGED_ONLY_FIELDS:
                    action.pop(field, None)
                if req.backend != "cdp":
                    action["backend"] = req.backend   # 아래 검사가 거절한다
        # 🪟 창 크기·위치 조절의 위치·크기.
        for field in ("x", "y", "width", "height"):
            value = getattr(req, field)
            if value is not None:
                action[field] = value
        # `op` 칸은 네 액션이 나눠 쓰되 허용값이 다르므로 **액션 종류를 보고 가른다**
        # (source 칸을 변수에 값 저장과 붙여넣기가 나눠 쓰는 것과 같다). 잘못된 연산을 여기서
        # 막는다 - 통과시키면 실행 중에야 알게 되고, 그때는 왜 안 되는지 찾기 어렵다.
        if req.op is not None: action["op"] = req.op
        if action.get("type") == "browser" and req.op is not None:
            # 동작을 바꾸면 그 동작이 쓰지 않는 입력값·결과 변수를 지운다(남은 변수는 실행마다 경고를 냈다).
            if req.op != "fill":
                action.pop("value", None)
            if req.op not in BROWSER_OPS_RETURN_VALUE:
                action.pop("var_name", None)
        if req.on_no_match is not None: action["on_no_match"] = req.on_no_match
        for field in ("source_text", "find", "replace_with", "use_regex", "case_sensitive",
                      "pattern", "group", "extract_all", "start", "length",
                      "separator", "index"):
            value = getattr(req, field)
            if value is not None:
                action[field] = value
        if req.coords is not None:
            if action.get("type") == "multi":
                _fit_multi_rows(action, validated_coords, req.buttons)
            action["coords"] = validated_coords
        if req.buttons is not None: action["buttons"] = req.buttons
        if req.keys is not None: action["keys"] = [normalize_key_name(k) for k in req.keys]
        if req.ime_hangul is not None and isinstance(action.get("ime_hangul"), bool): action["ime_hangul"] = req.ime_hangul
        if req.intervals is not None: action["intervals"] = req.intervals
        if req.interval_units is not None: action["interval_units"] = req.interval_units
        if req.durations is not None: action["durations"] = req.durations
        if req.paths is not None: action["paths"] = validated_paths
        if req.click_snap_slots is not None:
            buttons = engine._recording_list(action, "buttons")
            references = [
                key if (buttons[i] if i < len(buttons) else "left") in ("left", "right", "middle") else None
                for i, key in enumerate(req.click_snap_slots)
            ]
            pictures = action.get("click_snaps") or {}
            action["click_snap_slots"] = references
            action["click_snaps"] = {key: pictures[key] for key in references if key is not None}
        elif req.coords is not None and action.get("type") == "multi":
            engine._prune_record_click_pictures(action)
        if req.key is not None: action["key"] = normalize_key_name(req.key)
        if req.modifiers is not None: action["modifiers"] = _clean_modifiers(req.modifiers)
        if req.drag_duration is not None: action["drag_duration"] = req.drag_duration
        if req.playback_speed is not None: action["playback_speed"] = req.playback_speed
        if req.scroll_amount is not None: action["scroll_amount"] = req.scroll_amount
        if req.use_fixed_position is not None: action["use_fixed_position"] = req.use_fixed_position
        if req.input_mode is not None: action["input_mode"] = req.input_mode
        _apply_find_click_fields(action, req)
        _apply_retry_fields(action, req)

        # **이미 망가져 있던 액션은 막지 않는다.** 예전 파일에서 읽어 온 액션이 이 검사에
        # 걸리면, 메모 한 줄 고치려던 사용자가 아무것도 저장 못 하게 된다. 막는 것은
        # "멀쩡하던 것을 망가뜨리는 편집"뿐이다.
        for 검사 in (_action_settings_error, _recording_rows_error):
            문제 = 검사(action)
            if 문제 and not 검사(살아있는_액션):
                return {"status": "error", "message": 문제}

        살아있는_액션.clear()
        살아있는_액션.update(action)
        action = 살아있는_액션
        _scenes.edit(req.action_id, action, req.original_slots if context else None)
        # 담을 변수는 **op를 반영한 뒤에** 만든다 - 같은 편집에서 연산까지 바뀌면
        # 처음 값이 숫자여야 하는지 글자여야 하는지가 그 연산에 달려 있다.
        for _var_field in ("var_name", "output_var", "exit_code_var"):
            if getattr(req, _var_field, None) is not None:
                _ensure_result_variable(action, _var_field)
        broadcast_status("액션 수정됨")
        broadcast_state_update()
        return {"status": "updated"}
    return {"status": "error", "message": "잘못된 액션 ID"}

class BackgroundInputTestRequest(BaseModel):
    action_id: str

@app.post("/api/action/test_background_input")
def test_background_input(req: BackgroundInputTestRequest):
    """지금 당장 실제 메시지 한 번을 현재 선택된 사이클의 바인딩 창에 보낸다. 배경 입력은
    대상 앱마다 되고 안 되고가 갈려 자동 판별이 불가능하므로, 사용자가 눈으로 확인하는
    용도다(계획서: DirectX/Chromium 등은 원천적으로 안 됨). 실제 실행과 같은 창 해석
    경로를 쓰되, 좌표는 액션의 좌표를 창 기준으로 번역해 한 번만 보낸다."""
    if req.action_id not in engine.actions:
        return {"status": "error", "message": "잘못된 액션 ID"}
    action = engine.actions[req.action_id]

    idx = getattr(engine, "current_cycle_idx", 0)
    cyc = engine.cycles[idx] if 0 <= idx < len(engine.cycles) else {}
    wb = cyc.get("window_binding") or {}
    if not wb.get("enabled"):
        return {"status": "error", "message": "먼저 이 사이클의 ‘창 안에서’를 켜고 창을 지정하세요. (배경 입력은 어느 창에 전송할지가 필요합니다)"}
    info = window_utils.resolve_window(wb.get("title_pattern", ""), wb.get("process_name") or None)
    rect = window_utils.get_client_rect_on_screen(info["hwnd"]) if info else None
    if not rect:
        return {"status": "error", "message": f"'창 안에서' 창 '{wb.get('title_pattern', '')}'을(를) 찾을 수 없습니다. 대상 프로그램을 먼저 여세요."}

    hwnd, left, top = info["hwnd"], rect[0], rect[1]
    coords = action.get("coords") or []
    # 좌표를 화면 절대값으로 만든 뒤 창 원점을 빼 client로 (실행 경로와 동일한 변환).
    if coords:
        if action.get("coord_space") == "relative":
            sx, sy = int(coords[0][0]) + left, int(coords[0][1]) + top
        else:
            sx, sy = int(coords[0][0]), int(coords[0][1])
        cx, cy = sx - left, sy - top
    else:
        cx, cy = 10, 10

    atype = action.get("type")
    with _RUN_START_LOCK:
        if (_any_macro_running() or _recording_active_or_starting()
                or _coordinate_capture_active() or _editor_session_active()
                or _SCREEN_CAPTURE_ACTIVE.is_set()):
            return {"status": "error", "reason": "input_busy",
                    "message": "다른 입력 작업이 진행 중에는 배경 입력을 시험할 수 없습니다."}
        try:
            if atype == "single" and action.get("double") is True:
                window_utils.send_background_double_click(hwnd, cx, cy)     # 실제 실행과 같은 길(macro_core)
            elif atype in ("single", "right", "middle"):
                window_utils.send_background_click(hwnd, cx, cy, "left" if atype == "single" else atype)
            elif atype in ("scroll_up", "scroll_down"):
                window_utils.send_background_scroll(hwnd, left + cx, top + cy, 1 if atype == "scroll_up" else -1)
            elif atype == "key_down":
                # **이 버튼이 존재하는 이유가 "정말 닿았나"를 확인하는 것이다.**
                # 배경 입력이 모르는 키 이름이면 아무것도 안 보내고 False를 돌려주는데,
                # 예전에는 그 값을 버리고 "보냈습니다"라고 답했다. 사용자는 대상 창을
                # 보고 아무 반응이 없으니 **"이 앱에는 배경 입력이 안 되는구나"**라고
                # 결론 내린다 - 실제로는 키 이름만 고치면 될 일이었다.
                # 진단 도구가 틀린 진단을 내리는 것이 가장 나쁘다.
                if not window_utils.send_background_key(
                        hwnd, action.get("key", ""), action.get("modifiers", [])):
                    키 = "+".join(list(action.get("modifiers") or [])
                                 + [str(action.get("key") or "")])
                    return {"status": "error", "reason": "unknown_key",
                            "message": f"배경 입력이 모르는 키 이름이라 아무것도 전송하지 "
                                       f"않았습니다: '{키}'. 키를 다시 선택해 주세요 "
                                       f"(이 창이 배경 입력을 받는지와는 별개 문제입니다)."}
            elif atype == "drag" and len(coords) >= 2:
                e = coords[1]
                ex, ey = ((int(e[0]) + left, int(e[1]) + top)
                          if action.get("coord_space") == "relative"
                          else (int(e[0]), int(e[1])))
                window_utils.send_background_drag(hwnd, (cx, cy), (ex - left, ey - top))
            else:
                window_utils.send_background_click(hwnd, cx, cy, "left")
        except Exception as e:
            return {"status": "error", "message": f"전송 중 오류: {e}"}
    return {"status": "sent", "window_title": info["title"]}

class CycleStepEditRequest(BaseModel):
    cycle_index: int
    step_index: int
    interval: float
    interval_unit: str
    interval_mode: str
    interval_min: float
    interval_max: float
    interval_min_unit: str
    interval_max_unit: str
    loop_mode: str
    # 반복 '횟수'와 '시간'은 화면에서 입력칸 하나를 나눠 쓴다. 그래서 화면은 **지금 고른
    # 모드의 값만** 보내고, 나머지는 아예 안 보낸다. 둘 다 필수로 두면 안 보낸 쪽이 기본값
    # (1회 / 60초)으로 채워져 저장되어, 모드를 바꾸는 것만으로 다른 쪽 값이 지워진다.
    loop_count: Optional[int] = None
    loop_duration: Optional[float] = None
    loop_duration_unit: str
    sequence_type: Optional[str] = None
    seq_start: Optional[float] = None
    seq_step: Optional[float] = None
    seq_custom: Optional[str] = None
    # fx 수식 대기. 계산에 실패하면 엔진이 위의 고정 interval로 물러난다
    # (macro_core._calculate_action_wait_time 참고).
    interval_expression: Optional[str] = None
    # 수식의 단위는 고정 대기의 단위와 **따로** 간다. 한 칸을 나눠 쓰면 fx를 "분"으로
    # 두는 순간 물러날 고정 대기 3초가 조용히 3분이 된다.
    interval_expr_unit: Optional[str] = None

@app.post("/api/cycle/step/edit")
def edit_cycle_step(req: CycleStepEditRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        cyc = engine.cycles[req.cycle_index]
        steps = cyc.get("actions", [])
        if 0 <= req.step_index < len(steps):
            if req.loop_mode not in SEQUENCE_ITEM_LOOP_MODES:
                return {"status": "error",
                        "message": f"알 수 없는 액션 반복 방식입니다: {req.loop_mode}"}
            save_snapshot()
            step = steps[req.step_index]
            step["interval"] = req.interval
            step["interval_unit"] = req.interval_unit
            step["interval_mode"] = req.interval_mode
            step["interval_min"] = req.interval_min
            step["interval_max"] = req.interval_max
            step["interval_min_unit"] = req.interval_min_unit
            step["interval_max_unit"] = req.interval_max_unit
            step["loop_mode"] = req.loop_mode
            if req.loop_count is not None:
                step["loop_count"] = _loop_count_or_1(req.loop_count)
            if req.loop_duration is not None:
                step["loop_duration"] = _loop_duration_or_default(req.loop_duration)
            step["loop_duration_unit"] = req.loop_duration_unit
            
            if req.interval_expression is not None:
                text = req.interval_expression.strip()
                if text:
                    step["interval_expression"] = text
                else:
                    step.pop("interval_expression", None)
            if req.interval_expr_unit in ("ms", "s", "m", "h"):
                step["interval_expr_unit"] = req.interval_expr_unit
            if req.sequence_type is not None: step["sequence_type"] = req.sequence_type
            if req.seq_start is not None: step["seq_start"] = req.seq_start
            if req.seq_step is not None: step["seq_step"] = req.seq_step
            if req.seq_custom is not None: step["seq_custom"] = req.seq_custom
            broadcast_status("사이클 액션 수정됨")
            broadcast_state_update()
            return {"status": "edited"}
    return {"status": "error"}

class CycleStepAddWaitRequest(BaseModel):
    cycle_index: int
    seconds: float
    # True면 마지막 줄이 아니라 실행 순서 줄의 '되풀이가 다 끝난 뒤 한 번 기다리기'(after_loop_wait)를 정한다(10차 b).
    after_repeat: bool = False


# 줄 사이의 표시일 뿐 동작이 아닌 칸(홈 목록에도 안 보인다).
_STEP_MARKER_TYPES = ("trigger_end", "record_group_start", "record_group_end")


@app.post("/api/cycle/step/add_wait")
def add_wait_after_last_step(req: CycleStepAddWaitRequest):
    """⏳ 대기 시간 설정 - 새 줄을 만들지 않고 그 사이클 **마지막 줄의 '그다음 대기'에 더한다.** AI 간단 단계의 wait
    (backend/simple_workflows.py)와 간단 모드의 기다리기와 같은 규칙이다 - 대기는 앞 줄에 붙어 있어 줄을 옮기면
    함께 옮겨진다. 저장 모양은 그대로다(새 액션 종류가 없다). 마지막 줄이 없거나 동작이 아니면 거절한다."""
    if not (0 <= req.cycle_index < len(engine.cycles)):
        return {"status": "error", "message": "잘못된 사이클 인덱스"}
    if not _is_nonnegative_finite_number(req.seconds) or float(req.seconds) <= 0:
        return {"status": "error", "message": "대기 시간은 0보다 큰 숫자(초)로 입력해 주세요."}
    if req.after_repeat:
        places = _sequence_positions_of_cycle(req.cycle_index)
        if len(places) != 1:
            return {"status": "error", "message": ("이 사이클은 실행 순서에 없어 '반복이 끝난 뒤'를 정할 수 없습니다." if not places else
                                                   "이 사이클은 실행 순서의 두 곳 이상에 있어 추가할 위치를 정할 수 없습니다. 전체 실행 관리 탭에서 정하세요.")}
        save_snapshot()
        item = engine.global_sequence[places[0]]
        item["after_loop_wait"] = round(float(req.seconds), 6)
        name = engine.cycles[req.cycle_index].get("name") or ""
        broadcast_status(f"'{name}' 반복이 다 끝난 뒤 {float(req.seconds):g}초 대기합니다.")
        broadcast_state_update()
        return {"status": "updated", "after_repeat": True, "seconds": item["after_loop_wait"], "cycle_name": name}
    steps = engine.cycles[req.cycle_index].get("actions") or []
    index = next((i for i in range(len(steps) - 1, -1, -1)
                  if not (isinstance(steps[i], dict) and steps[i].get("type") in _STEP_MARKER_TYPES)), None)
    if index is None:
        return {"status": "error", "message": "아직 줄이 없습니다. 대기는 바로 앞 줄 뒤에 붙으니 먼저 동작을 하나 추가하세요."}
    step = steps[index]
    if not isinstance(step, dict) or not step.get("action_id"):
        return {"status": "error",
                "message": "마지막 줄이 동작이 아니라(⏳ 조건 대기·🔀 조건 분기·🔢 변수 줄) 시간을 붙일 수 없습니다. 동작 줄 뒤에만 붙습니다."}
    # 더하지 않고 **그 시간으로 정한다** - 줄마다 숨은 기본 1초에 더해져 2를 넣었더니 3초가 됐다(2026-11-22 10차 b).
    # 무작위·수열·수식 대기였어도 고정 N초로 바꾼다(사용자가 이 줄 뒤에 N초라고 분명히 말했다).
    unit = step.get("interval_unit") or "s"
    multiplier = unit_to_seconds_multiplier(unit) or 1.0
    try:
        previous = float(step.get("interval", engine.interval)) * multiplier if (step.get("interval_mode") or "fixed") == "fixed" else None
    except (TypeError, ValueError, OverflowError):
        previous = None
    save_snapshot()
    step["interval_mode"] = "fixed"
    step["interval"] = round(float(req.seconds) / multiplier, 6)
    step["interval_unit"] = unit
    total = step["interval"] * multiplier
    action = engine.actions.get(step.get("action_id")) or {}
    broadcast_status(f"'{action.get('name') or '마지막 줄'}' 뒤에 {total:g}초 대기합니다.")
    broadcast_state_update()
    return {"status": "updated", "step_index": index, "seconds": total, "action_name": action.get("name") or "",
            "previous_seconds": previous}


class WaitExpressionPreviewRequest(BaseModel):
    expression: str = ""
    unit: str = "s"
    runs: int = 5


# fx 수식 대기를 **설정하는 중에** 확인한다. 실행 중에 틀리면 엔진은 멈추지 않고 고정 대기로
# 물러나는데(그게 안전하다), 사용자는 그 사실을 상태줄 한 줄로만 안다. 여기서 먼저 걸러 준다.
# 계산은 엔진과 같은 함수(expression_wait_seconds)로 한다 - 따로 흉내 내면 둘이 어긋난다.
# 읽기만 하므로 되돌리기 기록도, 편집 잠금도 없다.
@app.post("/api/wait/expression/preview")
def preview_wait_expression(req: WaitExpressionPreviewRequest):
    text = (req.expression or "").strip()
    if not text:
        return {"status": "error", "reason": "empty", "message": "수식이 비어 있습니다."}
    try:
        validate_variable_expression(text)
    except VariableExpressionError as exc:
        return {"status": "error", "reason": "syntax", "message": str(exc)}
    unit = req.unit if req.unit in ("ms", "s", "m", "h") else "s"
    runs = max(1, min(int(req.runs or 5), 10))
    variables = dict(getattr(engine, "variables", {}) or {})
    values = []
    for run in range(runs):
        try:
            values.append({"run": run, "ok": True,
                           "seconds": expression_wait_seconds(text, variables, run, unit)})
        except VariableExpressionError as exc:
            values.append({"run": run, "ok": False, "message": str(exc)})
    return {"status": "ok", "values": values}


class CycleTriggerEditRequest(BaseModel):
    cycle_index: int
    step_index: int
    target_step_index: int = -1
    timeout: float
    timeout_unit: str = "s"
    after_trigger: str
    not_detected_action: str
    # Added for ROADMAP.md P1-1 (trigger system parity): cycle-internal triggers previously
    # could only resume/stop/stop_after_action/stop_after_cycle/break_cycle/sequence. These let
    # them also restart, jump to a different cycle order, or edit a variable - the same option
    # set global triggers already had.
    var_edit_name: Optional[str] = None
    var_edit_operator: Optional[str] = None
    var_edit_value: Optional[float] = None
    var_edit_expression: Optional[str] = None
    new_order: Optional[str] = None
    change_order_loop_mode: Optional[str] = None
    change_order_loop_val: Optional[float] = None
    sequence_tasks: Optional[List[Dict[str, Any]]] = None
    after_sequence: Optional[str] = None     # 액션 하나 실행 뒤: resume | break_cycle | stop
    check_once: Optional[bool] = None        # 🔀 조건 분기: 기다리지 않고 한 번만 확인(맞으면/아니면)
    nd_sequence_tasks: Optional[List[Dict[str, Any]]] = None   # '아니면 → 액션 하나 실행'
    nd_after_sequence: Optional[str] = None
    remote_alert_on_trigger: Optional[bool] = None
    var_edit_text: Optional[str] = None      # 텍스트 저장(settext)의 글자
    # 감시할 조건을 바꾼다(트리거 설정 창의 "감시할 조건"). 없으면 그대로 둔다. 조건은 번호로 가리키므로
    # 저장되는 모양(cond_index)은 트리거를 처음 넣을 때와 같다 - 새 필드가 아니다.
    condition_index: Optional[int] = None


def _cycle_trigger_condition_error(condition_index):
    if condition_index is None:
        return None
    if (isinstance(condition_index, bool) or not isinstance(condition_index, int)
            or not 0 <= condition_index < len(engine.conditions)):
        return f"트리거에 연결된 조건이 없습니다: {condition_index}"
    return None


# 사이클 트리거의 '액션 하나 실행' 뒤에 할 일(2026-11-08 처음 쓰는 사람 시험: '알림 보내고 이 사이클 끝내기'를 하려고
# 같은 조건의 트리거를 두 개 겹쳐야 했다). break_cycle은 사이클 안에서만 뜻이 있어 전체 실행의 트리거에는 없다.
CYCLE_AFTER_SEQUENCE = ("resume", "break_cycle", "stop")


def _cycle_trigger_settings_error(req):
    """사이클 트리거 설정 값 검사(수정과 "설정을 함께 보내는 추가"가 같이 쓴다). 괜찮으면 None."""
    if req.var_edit_operator == "expr":
        try:
            validate_variable_expression(req.var_edit_expression or "")
        except VariableExpressionError as exc:
            return JSONResponse(status_code=400, content={
                "status": "error", "reason": "invalid_variable_expression",
                "message": str(exc),
            })
    if req.after_trigger not in TRIGGER_DIRECTIVES:
        return {"status": "error",
                "message": f"알 수 없는 트리거 동작입니다: {req.after_trigger}"}
    # 못 찾았을 때는 "그냥 넘어가기"(skip)가 추가로 허용된다.
    if req.not_detected_action not in TRIGGER_DIRECTIVES + ("skip",):
        return {"status": "error",
                "message": f"알 수 없는 시간 초과 동작입니다: {req.not_detected_action}"}
    for after_seq in (req.after_sequence, req.nd_after_sequence):
        if after_seq is not None and after_seq not in CYCLE_AFTER_SEQUENCE:
            return {"status": "error",
                    "message": f"알 수 없는 '실행한 뒤' 동작입니다: {after_seq}"}
    if not _is_nonnegative_finite_number(req.timeout):
        return {"status": "error",
                "message": f"트리거의 시간 제한이 올바르지 않습니다: {req.timeout}"}
    if (req.change_order_loop_mode is not None
            and req.change_order_loop_mode not in GLOBAL_LOOP_MODES):
        return {"status": "error",
                "message": f"알 수 없는 실행 순서 반복 방식입니다: {req.change_order_loop_mode}"}
    var_op_error = _var_edit_operator_error(req.var_edit_operator)
    if var_op_error:
        return {"status": "error", "message": var_op_error}
    return None


def _apply_cycle_trigger_settings(step, req):
    step["timeout"] = req.timeout
    step["timeout_unit"] = req.timeout_unit
    step["after_trigger"] = req.after_trigger
    step["not_detected_action"] = req.not_detected_action
    if req.var_edit_name is not None: step["var_edit_name"] = req.var_edit_name
    if req.var_edit_operator is not None: step["var_edit_operator"] = req.var_edit_operator
    if req.var_edit_value is not None: step["var_edit_value"] = req.var_edit_value
    if req.var_edit_expression is not None:
        step["var_edit_expression"] = req.var_edit_expression.strip()
    elif req.var_edit_operator is not None and req.var_edit_operator != "expr":
        step.pop("var_edit_expression", None)
    if req.var_edit_text is not None:
        step["var_edit_text"] = req.var_edit_text
    elif req.var_edit_operator is not None and req.var_edit_operator != "settext":
        step.pop("var_edit_text", None)
    if req.new_order is not None: step["new_order"] = req.new_order
    if req.change_order_loop_mode is not None: step["change_order_loop_mode"] = req.change_order_loop_mode
    if req.change_order_loop_val is not None: step["change_order_loop_val"] = req.change_order_loop_val
    if req.sequence_tasks is not None: step["sequence_tasks"] = req.sequence_tasks
    if req.after_sequence is not None: step["after_sequence"] = req.after_sequence
    if req.nd_sequence_tasks is not None: step["nd_sequence_tasks"] = req.nd_sequence_tasks
    if req.nd_after_sequence is not None: step["nd_after_sequence"] = req.nd_after_sequence
    if req.check_once is not None:
        if req.check_once:
            step["check_once"] = True
        else:
            step.pop("check_once", None)          # 기다리는 트리거로 되돌리면 표시를 남기지 않는다(옛 파일 모양 그대로)
    if req.remote_alert_on_trigger is not None: step["remote_alert_on_trigger"] = req.remote_alert_on_trigger


@app.post("/api/cycle/trigger/edit")
def edit_cycle_trigger(req: CycleTriggerEditRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        cyc = engine.cycles[req.cycle_index]
        steps = cyc.get("actions", [])
        if 0 <= req.step_index < len(steps):
            step = steps[req.step_index]
            if not isinstance(step, dict) or step.get("type") != "trigger":
                return {"status": "error"}
            cond_error = _cycle_trigger_condition_error(req.condition_index)
            if cond_error:
                return {"status": "error", "message": cond_error}
            settings_error = _cycle_trigger_settings_error(req)
            if settings_error is not None:
                return settings_error
            if req.target_step_index not in (-1, req.step_index) and 0 <= req.target_step_index <= len(steps):
                after = list(steps)
                _move_trigger_pair(after, req.step_index, req.target_step_index)
                if refusal := _custom_order_refusal({req.cycle_index: after}):
                    return refusal
            save_snapshot()
            if req.condition_index is not None:
                step["cond_index"] = req.condition_index
            _apply_cycle_trigger_settings(step, req)

            # 위치는 화면이 "사용자가 위치를 바꿨다"고 보낼 때만 옮긴다(-1 = 그대로). 예전에는 설정
            # 창의 기본 선택이 짝 trigger_end 자리를 가리켜 선택지에 없으면 첫 액션으로 떨어졌고,
            # 시간 제한만 고쳐 저장해도 트리거가 사이클 맨 앞으로 옮겨졌다.
            if req.target_step_index != -1 and req.target_step_index != req.step_index:
                if 0 <= req.target_step_index <= len(steps):
                    _move_trigger_pair(steps, req.step_index, req.target_step_index)

            broadcast_status("사이클 트리거 설정 수정됨")
            broadcast_state_update()
            return {"status": "edited"}
    return {"status": "error"}

class PreviewCoordsRequest(BaseModel):
    x: int
    y: int


# ── 좌표 미리보기 마커 ──────────────────────────────────────────────────────────
# 예전에는 호출마다 **새 스레드에서 새 tk.Tk()**를 만들고 1.5초 뒤 destroy했다. 재보니
# 창 하나당 GDI 객체 1개와 커널 핸들 1개가 **영구히** 샜다(gc.collect()로도 회수 안 됨,
# 120회 반복 실측 +1.18/회). Windows의 프로세스당 GDI 상한이 10,000이라 약 8,400번이면
# 고갈되고, 그 뒤로는 이 앱이 어떤 창도 못 띄운다. 앱을 며칠씩 켜두는 사용 방식에서
# 좌표를 계속 확인하다 보면 도달 못 할 숫자가 아니다.
#
# 게다가 1.5초 안에 두 번 누르면 **Tcl 인터프리터 두 개가 서로 다른 스레드에서 동시에**
# 살아 있게 된다. Tcl은 그렇게 쓰라고 만든 물건이 아니고, 실제로 겹쳐 띄우는 스트레스
# 테스트에서 응답이 멈췄다.
#
# 그래서 **하나를 만들어 계속 재사용**한다. 전용 스레드 하나가 Tk를 소유하고, 요청이 오면
# 그 스레드에서 위치만 옮겨 다시 보여준다(RecordingOverlay/EditorOverlay와 같은 구조).
_preview_marker = None
_preview_marker_lock = threading.Lock()


class _PreviewMarker:
    """좌표 미리보기용 파란 원 마커. Tk 하나를 만들어 두고 위치만 바꿔 재사용한다."""

    def __init__(self):
        self._ready = threading.Event()
        self._root = None
        self._hide_job = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3.0)

    def _run(self):
        import tkinter as tk
        try:
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-transparentcolor", "black")
            root.config(bg="black")
            root.geometry("60x60+-200+-200")     # 처음엔 화면 밖에 숨겨둔다
            canvas = tk.Canvas(root, width=60, height=60, bg="black", highlightthickness=0)
            canvas.pack()
            canvas.create_oval(10, 10, 50, 50, outline="#007AFF", width=4)
            canvas.create_oval(25, 25, 35, 35, fill="#FF3B30", outline="")
            root.update()
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            # WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
            ctypes.windll.user32.SetWindowLongW(
                hwnd, -20, style | 0x00000020 | 0x00080000 | 0x08000000 | 0x00000080)
            root.withdraw()
            self._root = root
            self._ready.set()
            root.mainloop()
        except Exception as e:
            self._ready.set()
            print(f"[Ornel] 좌표 미리보기 마커 생성 실패: {e}")

    def show(self, x, y, ms=1500):
        """마커를 (x, y)에 ms 동안 보여준다. Tk 조작은 반드시 소유 스레드에서 해야 하므로
        after(0, ...)로 넘긴다 - 여기서 직접 만지면 Tcl이 스레드 경계를 넘어 깨진다."""
        root = self._root
        if root is None:
            return False

        def _do():
            try:
                px, py = x - 30, y - 30
                root.geometry(f"60x60{'+' if px >= 0 else ''}{px}{'+' if py >= 0 else ''}{py}")
                root.deiconify()
                root.lift()
                if self._hide_job is not None:
                    # 연속으로 눌렀으면 이전 숨김 예약을 취소한다 - 안 그러면 방금 띄운
                    # 마커를 옛 예약이 곧바로 숨겨버린다.
                    try: root.after_cancel(self._hide_job)
                    except Exception: pass
                self._hide_job = root.after(ms, root.withdraw)
            except Exception as e:
                print(f"[Ornel] 좌표 미리보기 표시 실패: {e}")

        try:
            root.after(0, _do)
            return True
        except Exception:
            return False


def _get_preview_marker():
    global _preview_marker
    with _preview_marker_lock:
        if _preview_marker is None or _preview_marker._root is None:
            _preview_marker = _PreviewMarker()
        return _preview_marker


@app.post("/api/engine/preview_coords")
def preview_coords(req: PreviewCoordsRequest):
    marker = _get_preview_marker()
    if marker.show(req.x, req.y):
        return {"status": "ok"}
    # 마커를 못 띄워도 좌표 확인 말고는 잃는 게 없으므로, 실패를 알리되 요청은 성공 처리한다.
    broadcast_status("좌표 미리보기 표시에 실패했습니다 (좌표 자체에는 영향 없음)")
    return {"status": "ok", "marker": "unavailable"}



# --- Condition Management ---

webview_window = None  # Injected by main_app.py


def _run_capture_with_window_hidden(capture_fn):
    """Run a blocking Tk capture and always restore the main window afterwards."""
    import time

    try:
        if webview_window:
            try:
                _minimize_user_window()
                time.sleep(0.3)  # Wait for the minimize animation.
            except Exception as e:
                engine._log_and_notify("화면 캡처 전 창 최소화 실패", e)
        return capture_fn(), None
    except Exception as e:
        engine._log_and_notify("화면 영역 캡처 실패", e)
        return None, e
    finally:
        _restore_user_window("화면 캡처 후 창 복원")


def _run_reserved_screen_capture(capture_fn):
    """Reserve the selector atomically, then keep the reservation until Tk closes."""
    with _RUN_START_LOCK:
        conflict = _input_owner_conflict()
        if conflict:
            return None, None, conflict
        _SCREEN_CAPTURE_ACTIVE.set()

    try:
        result, error = _run_capture_with_window_hidden(capture_fn)
        return result, error, None
    finally:
        _SCREEN_CAPTURE_ACTIVE.clear()
        broadcast_state_update()

class ConditionTryRequest(BaseModel):
    condition_index: int


TRYABLE_CONDITION_TYPES = ("image", "text")


@app.post("/api/condition/try")
def try_condition_now(req: ConditionTryRequest, request: Request = None):
    """🔍 지금 화면에서 찾아보기 - 매크로를 돌리지 않고 **지금 화면**에서 그림·글자 조건을 한 번 찾아본다.

    같은 기능이 AI에게만 열려 있었다(/api/agent/authoring/conditions/test). 사람은 매크로를 돌려 봐야 "아직
    찾히나"를 알 수 있었다. Ornel 창이 화면을 가리므로 잠깐 내렸다가 다시 올린다(영역 캡처와 같은 길) - 녹화·
    다른 캡처·실행과 겹치면 하지 않는다."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    conditions = getattr(engine, "conditions", None) or []
    if not (0 <= req.condition_index < len(conditions)):
        return JSONResponse(status_code=404, content={
            "status": "error", "code": "condition_not_found", "message": "조건을 찾을 수 없습니다."})
    if engine.is_running:
        return JSONResponse(status_code=409, content={
            "status": "error", "code": "run_active", "message": "매크로가 실행되는 동안에는 찾아볼 수 없습니다."})
    cond = conditions[req.condition_index]
    ctype = cond.get("cond_type")
    if ctype not in TRYABLE_CONDITION_TYPES:
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "condition_not_tryable",
            "message": "이미지·텍스트 조건만 현재 화면에서 찾아볼 수 있습니다."})

    def probe():
        started = time.monotonic()
        needs_ocr_full = condition_needs_full_ocr(cond)
        shot, text_full, origin = engine._capture_for_conditions(True, needs_ocr_full)
        if shot is None:
            raise RuntimeError("화면을 캡처하지 못했습니다")
        detected = bool(engine._evaluate_single_condition(cond, shot, text_full, origin))
        looks = [] if detected or ctype != "image" else engine._look_hints(cond)
        return {"detected": detected, "elapsed_seconds": round(time.monotonic() - started, 2), "look_hints": looks}

    result, error, conflict = _run_reserved_screen_capture(probe)
    if conflict:
        reason, message = conflict
        return JSONResponse(status_code=409, content={"status": "error", "code": reason, "message": message})
    if error is not None or result is None:
        return JSONResponse(status_code=500, content={
            "status": "error", "code": "condition_try_failed",
            "message": f"현재 화면에서 찾아보지 못했습니다: {error}" if error else "현재 화면에서 찾아보지 못했습니다."})
    return {"status": "ok", "name": cond.get("name") or "", "type": ctype, **result}


@app.get("/api/browser/edge-policy")
def get_edge_policy(request: Request):
    """🧭 Ornel이 여는 Edge를 고를 때 미리 알린다(4차 점검 C4) - 회사 정책이 원격 디버깅을 끄면 그 방식은 못 쓴다. 읽기만."""
    denied = _not_app_read(request)
    if denied:
        return denied
    from .managed_browser import edge_remote_debugging_blocked
    return {"remote_debugging_blocked": bool(edge_remote_debugging_blocked())}


@app.get("/api/capture_screen_region")
def api_capture_screen_region(request: Request = None):
    # 창을 내리고 전체 화면 선택 창을 띄우는 '하는 일이 있는' 조회다. 남의 웹페이지가 <img> 한 줄로 부르지 못하게
    # 앱 화면 표식(X-Ornel-App - 브라우저는 교차 출처 그림 요청에 이런 머리글을 못 붙인다)을 요구한다.
    denied = _not_app_read(request) if request is not None else None
    if denied:
        return denied
    import backend.screen_capture as sc
    img_b64, error, conflict = _run_reserved_screen_capture(sc.capture_region_base64)
    if conflict:
        reason, message = conflict
        return {"status": "error", "reason": reason, "message": message}
    if error is not None:
        return {"status": "error", "reason": "screen_capture_failed",
                "message": "화면 영역을 이미지로 가져오지 못했습니다."}
    if img_b64:
        return {"status": "success", "image_b64": img_b64}
    return {"status": "cancelled"}

@app.get("/api/capture_search_region")
def api_capture_search_region(request: Request = None):
    denied = _not_app_read(request) if request is not None else None
    if denied:
        return denied
    import backend.screen_capture as sc
    bbox, error, conflict = _run_reserved_screen_capture(sc.capture_region_coords)
    if conflict:
        reason, message = conflict
        return {"status": "error", "reason": reason, "message": message}
    if error is not None:
        return {"status": "error", "reason": "screen_capture_failed",
                "message": "검색 영역을 가져오지 못했습니다."}
    if bbox:
        return {"status": "success", "region": list(bbox)}
    return {"status": "cancelled"}

from pydantic import BaseModel
from typing import List, Dict, Any

class GlobalMonitorsUpdateRequest(BaseModel):
    monitors: List[Dict[str, Any]]

@app.post("/api/global_monitors/edit")
def edit_global_monitors(req: GlobalMonitorsUpdateRequest):
    save_snapshot()
    engine.global_monitors = req.monitors
    broadcast_status(f"글로벌 백그라운드 트리거 업데이트 됨")
    broadcast_state_update()

# transient destination, never part of a saved condition.
class RecordingWaitTarget(RecordEditContext):
    action_id: str
    cycle_index: StrictInt = Field(ge=0)
    step_index: StrictInt = Field(ge=0)
    at: StrictInt = Field(ge=0)


class ConditionAddRequest(BaseModel):
    record_wait: Optional[RecordingWaitTarget] = None

    cond_type: str  # "image" | "text" | "variable" | "time" | "signal"
    # 📨 프로그램 신호 조건 - 다른 프로그램이 /api/signal로 알려온 것을 기다린다.
    signal_name: Optional[str] = None
    signal_expect: Optional[str] = None   # "ok"(완료) | "error"(오류) | "any"(둘 다)
    name: Optional[str] = None  # display/reference name (script mode references conditions by this)
    image_b64: Optional[str] = None  # legacy single-image field - new conditions use `images` instead
    text_target: Optional[str] = None  # legacy single-text field - new conditions use `texts` instead
    images: Optional[List[str]] = None  # multi-image condition support (base64 PNGs)
    texts: Optional[List[str]] = None  # multi-text condition support
    match_mode: Optional[str] = "any"  # "any" (OR - any one element detected) or "all" (AND)
    # 글자 조건: "word"(낱말 시작부터 - 새 조건의 기본, '완료'가 '미완료'에 안 걸림) / "contains"(어디든 포함, 옛 방식)
    text_match: Optional[str] = None
    threshold: Optional[float] = 0.8
    var_name: Optional[str] = None
    var_operator: Optional[str] = None
    # 숫자만 받으면 글자 변수를 견줄 수 없다. 화면이 숫자로 읽히는 값은 숫자로,
    # 아니면 글자 그대로 보낸다(main.js의 saveCondition 참고).
    var_value: Optional[Union[float, str]] = 0.0
    trigger_mode: Optional[str] = "always"  # "always", "appear", "disappear"
    target_type: Optional[str] = "cycle"  # "cycle" or "action"
    target_index: Optional[int] = 0
    cycle_index: Optional[int] = 0
    action_index: Optional[int] = 0
    after_trigger: Optional[str] = "resume"  # "resume", "stop", "restart", "change_order", "sequence"
    new_order: Optional[str] = "1"
    change_order_loop_mode: Optional[str] = "infinite"
    change_order_loop_val: Optional[float] = 0
    sequence_tasks: Optional[List[Dict[str, Any]]] = None
    after_sequence: Optional[str] = "resume"
    search_regions: Optional[List[List[int]]] = None
    # 🪟 그림·글자 조건을 그 창 안에서만 찾기 {"title_pattern", "process_name"}. 없거나 제목이 비면 화면 전체.
    search_window: Optional[Dict[str, Optional[str]]] = None
    # 이 조건을 얼마나 자주 확인할지. None이면 엔진 기본값(0.5초). 전체 화면 OCR처럼 비싼
    # 조건은 늘리고, 잠깐 스쳐가는 표시는 줄이라고 둔 값이다.
    poll_interval: Optional[float] = None
    poll_interval_unit: Optional[str] = "s"
    time_mode: Optional[str] = "once"  # "once" or "daily" - only used when cond_type == "time"
    scheduled_date: Optional[str] = None  # "YYYY-MM-DD", used when time_mode == "once"
    scheduled_time: Optional[str] = "00:00:00"  # "HH:MM:SS", the time-of-day component
    sync_url: Optional[str] = None  # empty/None = use local system clock
    # '매일'의 요일(0=월~6=일, 또는 '월'/'mon'/'평일'). 없음·빈 목록 = 매일.
    weekdays: Optional[List[Union[int, str]]] = None
    # 🤖 AI 판단 조건(cond_type == "agent").
    agent_prompt: Optional[str] = None
    agent_choices: Optional[List[str]] = None
    # 4.0c: 출력 형식({type, into, options|min|max|max_length})과 판단 실행기 순서. 안 보내면 그대로 둔다.
    agent_output: Optional[Dict[str, Any]] = None
    agent_executors: Optional[List[str]] = None
    agent_quota_wait: Optional[bool] = None    # 💳 한도에 걸리면 풀릴 때까지 기다렸다 다시 묻기(4차 점검 E4)


def _condition_type_error(cond_type):
    """조건 종류가 엔진이 아는 것인가. 괜찮으면 None, 아니면 사용자에게 할 말.

    **목록은 엔진에서 가져온다**(macro_core.CONDITION_TYPES) - 실제로 판정하는 쪽이
    엔진이라, 여기 따로 베껴 두면 언젠가 한쪽이 뒤처진다.

    화면은 고정된 고르개라 여기 걸릴 일이 없다. 막는 대상은 **AI 에이전트가 이 API를
    직접 부르는 경우**다 - 예전에는 "이미지"나 "img" 같은 값도 그대로 받아 조건을
    만들고 "조건 추가됨"이라고 답했다. 그렇게 생긴 조건은 종류에 맞는 칸이 하나도 없어서
    **영영 안 걸리는데**, 화면의 조건 목록에는 멀쩡히 보인다."""
    import macro_core
    allowed = macro_core.CONDITION_TYPES + AUTHORED_ONLY_CONDITION_TYPES
    if cond_type in allowed:
        return None
    return (f"알 수 없는 조건 종류입니다: {cond_type}"
            f" (사용할 수 있는 값: {', '.join(allowed)})")


# 🤖 AI 판단(agent)은 엔진이 **되풀이해 판정하는** 종류(CONDITION_TYPES)가 아니다 - 트리거가
# 한 번 묻고 답을 기다린다(macro_core._execute_agent_checkpoint_trigger). 그래서 엔진 목록에는
# 없지만 만들 수는 있어야 한다. 예전엔 .ams로만 만들 수 있어서 이 API가 거절했다.
AUTHORED_ONLY_CONDITION_TYPES = ("agent",)


def _agent_condition_fields(prompt, choices, output=None, executors=None):
    """AI 판단 조건의 질문·선택지·출력 형식·판단 실행기를 .ams 파서(script_format)와 같은 규칙으로
    맞춘다. 판단 규칙은 judgment 모듈 하나가 정한다. output/executors가 None이면 '안 바꿈'.
    돌려주는 칸의 값이 None이면 그 칸을 지운다(기본값 = 칸 없음, 저장 파일이 예전 그대로)."""
    import judgment
    prompt = (prompt or "").strip()
    if not prompt:
        return None, "AI에게 할 질문이 필요합니다."
    choices = [str(value).strip() for value in (choices or ["예", "아니오"])]
    if len(choices) != 2 or not all(choices) or choices[0] == choices[1]:
        return None, "AI 판단의 답은 서로 다른 두 가지여야 합니다."
    fields = {"agent_prompt": prompt, "agent_choices": choices}
    try:
        if output is not None:
            normalized = judgment.normalize_output(output)
            problem = judgment.store_problem(normalized, engine.variables if engine else {})
            if problem:
                return None, problem
            fields["agent_output"] = None if normalized == {"type": "boolean"} else normalized
        if executors is not None:
            names = judgment.normalize_executors(executors)
            fields["agent_executors"] = None if names == list(judgment.DEFAULT_EXECUTORS) else names
    except judgment.JudgmentSpecError as exc:
        return None, str(exc)
    return fields, None


def _apply_quota_wait(cond, value):
    if value is None:
        return
    if value:
        cond["agent_quota_wait"] = True
    else:
        cond.pop("agent_quota_wait", None)


def _apply_agent_fields(cond, fields):
    import judgment
    before =(cond.get("agent_prompt"), judgment.output_of(cond), judgment.choices_of(cond))
    cond.update(fields)
    for key in ("agent_output", "agent_executors"):
        if key in cond and cond[key] is None:
            cond.pop(key)
    # 질문·답 형식이 바뀌면 📌 굳힌 답의 근거(그 질문에 늘 같았던 기록)가 없어진다 - 다시 묻게 한다.
    if before != (cond.get("agent_prompt"), judgment.output_of(cond), judgment.choices_of(cond)):
        cond.pop("agent_fixed", None)


def _unique_agent_checkpoint_id(name, conditions, skip=None):
    """AI가 답을 돌려줄 때 쓰는 이름. 두 조건이 같은 이름이면 한쪽 답이 다른 쪽으로 간다."""
    base = (name or "").strip() or "AI 판단"
    used = {str(c.get("agent_checkpoint_id") or "") for c in conditions
            if c is not skip and c.get("cond_type") == "agent"}
    candidate, n = base, 2
    while candidate in used:
        candidate, n = f"{base} {n}", n + 1
    return candidate


def _screen_condition_target_error(req, current=None):
    """Validate the effective image/text target without mutating the live condition."""
    candidate = dict(current or {})
    if getattr(req, "cond_type", None) is not None:
        candidate["cond_type"] = req.cond_type
    for scalar, multiple in (("image_b64", "images"), ("text_target", "texts")):
        scalar_value = getattr(req, scalar, None)
        multiple_value = getattr(req, multiple, None)
        if scalar_value is not None:
            candidate[scalar] = scalar_value
            candidate.pop(multiple, None)
        if multiple_value is not None:
            candidate[multiple] = multiple_value
            candidate.pop(scalar, None)

    return _saved_screen_condition_target_error(candidate)


def _saved_screen_condition_target_error(condition, *, default_type=None):
    cond_type = condition.get("cond_type", default_type)
    if cond_type == "image":
        multiple, scalar = "images", "image_b64"
        message = "이미지 조건에는 찾을 이미지가 하나 이상 필요합니다."
    elif cond_type == "text":
        # A placeholder such as `${검색어}` can receive a value when the macro runs.
        multiple, scalar = "texts", "text_target"
        message = "텍스트 조건에는 찾을 텍스트가 하나 이상 필요합니다."
    else:
        return None
    targets = condition.get(multiple) or [condition.get(scalar)]
    if not isinstance(targets, (list, tuple)) or not any(isinstance(value, str) and value.strip() for value in targets):
        return message
    return None

CONDITION_TRIGGER_MODES = ("always", "appear", "disappear")
CONDITION_MATCH_MODES = ("any", "all")
# 글자 조건의 비교 방식(macro_core.text_appears). 칸이 없는 옛 조건은 contains로 돈다.
CONDITION_TEXT_MATCH = ("contains", "word")
CONDITION_VAR_OPERATORS = ("==", "!=", ">=", "<=", ">", "<", "contains", "empty", "not_empty")


def _condition_choice_error(cond_type, req):
    """정해진 값 중 하나여야 하는 조건 칸. 화면은 고르개라 늘 맞는 값을 보내지만 API는 아무 글자나
    받았다 - 엔진은 모르는 값을 조용히 기본값처럼 다루고, .ams로는 적을 수조차 없어 저장이 막혔다."""
    if req.trigger_mode is not None and req.trigger_mode not in CONDITION_TRIGGER_MODES:
        return f"감지 방식은 always/appear/disappear 중 하나여야 합니다: {req.trigger_mode}"
    if getattr(req, "match_mode", None) is not None and req.match_mode not in CONDITION_MATCH_MODES:
        return f"여러 대상 판정은 any/all 중 하나여야 합니다: {req.match_mode}"
    if getattr(req, "text_match", None) is not None and req.text_match not in CONDITION_TEXT_MATCH:
        return f"텍스트 비교 방식은 word/contains 중 하나여야 합니다: {req.text_match}"
    if (cond_type == "variable" and getattr(req, "var_operator", None) is not None
            and req.var_operator not in CONDITION_VAR_OPERATORS):
        return f"변수 비교 연산자는 {', '.join(CONDITION_VAR_OPERATORS)} 중 하나여야 합니다: {req.var_operator}"
    return None


@app.post("/api/condition/add")
def add_condition(req: ConditionAddRequest):
    type_error = _condition_type_error(req.cond_type)
    if type_error:
        return {"status": "error", "message": type_error}
    choice_error = _condition_choice_error(req.cond_type, req)
    if choice_error:
        return {"status": "error", "message": choice_error}
    target_error = _screen_condition_target_error(req)
    if target_error:
        return {"status": "error", "message": target_error}
    agent_fields = None
    if req.cond_type == "agent":
        agent_fields, agent_error = _agent_condition_fields(
            req.agent_prompt, req.agent_choices, req.agent_output, req.agent_executors)
        if agent_error:
            return {"status": "error", "message": agent_error}
    weekdays = []
    if req.cond_type == "time" and req.time_mode == "daily" and req.weekdays:
        try:
            weekdays = parse_weekdays(req.weekdays)
        except ValueError as exc:
            return {"status": "error", "message": f"요일: {exc}"}
    if req.record_wait is None:
        save_snapshot()
    # Built as a sparse, cond_type-appropriate dict (like create_action) rather than a blind
    # req.dict() dump: most of ConditionAddRequest's fields (target_type/cycle_index/action_index/
    # after_trigger/new_order/change_order_loop_mode/sequence_tasks/after_sequence) actually belong
    # to trigger STEPS (cycle/sequence items), never to the condition itself - nothing anywhere
    # reads them back off engine.conditions[i]. Dumping them there was harmless (never read) but
    # polluted every condition with irrelevant defaulted noise, which script_format.py's
    # generate_script/parse_script round trip (correctly) doesn't reproduce.
    cond = {
        "cond_type": req.cond_type,
        "name": req.name,
        "trigger_mode": req.trigger_mode,
        "search_regions": req.search_regions,
    }
    # 지정했을 때만 넣는다. 안 넣으면 엔진이 기본 0.5초를 쓰므로, 굳이 기본값을 박아서
    # 모든 조건을 지저분하게 만들 이유가 없다(위 주석의 sparse-dict 방침과 같다).
    if req.poll_interval is not None:
        cond["poll_interval"] = req.poll_interval
        cond["poll_interval_unit"] = req.poll_interval_unit or "s"
    if req.cond_type == "signal":
        # 📨 신호 조건은 화면을 안 보므로 이미지·범위·유사도 같은 필드가 아예 필요 없다.
        cond["signal_name"] = (req.signal_name or "").strip()
        cond["signal_expect"] = req.signal_expect or "ok"
        cond.pop("search_regions", None)
    if req.cond_type == "variable":
        # 🔢 변수 비교는 화면을 안 본다 - 예전엔 화면의 공통 칸에서 그린 범위가 그대로 저장됐다.
        cond.pop("search_regions", None)
    if req.cond_type == "image":
        # New conditions are always born list-shaped - `image_b64` only survives on conditions
        # saved before multi-image support (read back via engine._get_condition_images).
        cond["images"] = req.images if req.images else ([req.image_b64] if req.image_b64 else [])
        cond["match_mode"] = req.match_mode or "any"
        cond["threshold"] = _threshold_or_default(req.threshold)
        _stamp_image_scale(cond)
    elif req.cond_type == "text":
        cond["texts"] = req.texts if req.texts else ([req.text_target] if req.text_target else [])
        cond["match_mode"] = req.match_mode or "any"
        cond["text_match"] = req.text_match or "word"     # 새 조건은 낱말 시작부터(4차 점검 A3)
    elif req.cond_type == "variable":
        cond["var_name"] = req.var_name
        # 연산자를 안 보내면 엔진의 기본값(==)을 적어 둔다 - 비워 두면(None) 엔진이 어느 비교에도 걸리지
        # 않아 이 조건은 영영 안 걸리고, .ams로도 적을 수 없었다.
        cond["var_operator"] = req.var_operator or "=="
        cond["var_value"] = req.var_value if req.var_value is not None else 0.0   # 엔진 기본값(0)
    elif req.cond_type == "time":
        cond["time_mode"] = req.time_mode
        cond["scheduled_date"] = req.scheduled_date
        cond["scheduled_time"] = req.scheduled_time
        cond["sync_url"] = req.sync_url
        if weekdays:
            cond["weekdays"] = weekdays      # 없으면 매일(옛 조건과 같은 모양)
    elif req.cond_type == "agent":
        # 한 번 묻고 답을 기다리므로 확인 주기·나타남/사라짐이 뜻이 없다(.ams 파서도 안 만든다).
        _apply_agent_fields(cond, agent_fields)
        _apply_quota_wait(cond, req.agent_quota_wait)
        cond.pop("trigger_mode", None)
        cond.pop("poll_interval", None)
        cond.pop("poll_interval_unit", None)
        cond["agent_checkpoint_id"] = _unique_agent_checkpoint_id(req.name, engine.conditions)
    _apply_search_window(cond, req.search_window)
    if req.record_wait is not None:
        return _insert_recording_wait(req.record_wait, cond)
    engine.conditions.append(cond)
    broadcast_status(f"조건 추가됨 ({req.cond_type})")
    broadcast_state_update()
    return {"status": "added", "index": len(engine.conditions) - 1}

@_record_review_document_change()
def _insert_recording_wait(target, cond):
    """Commit a validated image condition and its trigger pair in one undo step."""
    # split_record_action_at acquires the non-reentrant engine lock itself.
    ci, si, aid, at = target.cycle_index, target.step_index, target.action_id, target.at
    changed = {"status": "error", "message": "녹화가 변경됐습니다. 편집 창을 다시 열어 주세요."}
    if (cond.get("cond_type") != "image" or not cond.get("images")
            or target.opened_seq != _OPENED_SEQ[0] or ci >= len(engine.cycles)
            or target.macro_fingerprint != engine.macro_fingerprint()):
        return changed
    steps = engine.cycles[ci].get("actions", [])
    action = engine.actions.get(aid, {})
    if (si >= len(steps) or action.get("type") != "record"
            or at >= len(action.get("coords") or [])):
        return changed
    step = steps[si]
    if (step.get("action_id") if isinstance(step, dict) else step) != aid:
        return changed
    if engine._runs_in_custom_order(ci):       # 녹화 앞에 넣기만 해도(at=0) 줄 번호가 밀린다
        return {"status": "error", "message": engine.CUSTOM_ORDER_REFUSAL}
    if isinstance(step, dict) and engine._step_repeats(step):       # 대기는 줄 앞에 한 번뿐이라 첫 바퀴만 기다린다
        return {"status": "error", "message": engine.REPEAT_REFUSAL}
    before = _capture_snapshot()
    if at:
        result, refusal = engine.split_record_action_at(ci, si, at)
        if not result:
            return {"status": "error", "message": refusal}
        _scenes.split_wait_links(aid, before["actions"][aid], result, at, engine.actions)
        si = result["step_index"] + 1
    index = len(engine.conditions)
    engine.conditions.append(cond)
    wait = {"type": "trigger", "cond_index": index, "after_trigger": "resume",
            "timeout": 0, "timeout_unit": "s"}
    if not _macro_core.step_is_enabled(step):       # 꺼 둔 녹화의 대기만 켜져 있으면 그림을 끝없이 기다린다
        wait["enabled"] = False
    steps[si:si] = [wait, {"type": "trigger_end"}]
    save_snapshot(before)
    broadcast_state_update()
    return {"status": "added", "index": index}


def _apply_search_window(cond, raw):
    """🪟 '이 창 안에서만 찾기'를 조건에 적는다. 그림·글자 조건만 - 화면을 안 보는 조건(변수·시간·신호·AI 판단)에는
    남기지 않는다(엔진도 안 본다). 제목이 비면 지운다 = 화면 전체."""
    title = str((raw or {}).get("title_pattern") or "").strip() if isinstance(raw, dict) else ""
    if cond.get("cond_type", "image") not in ("image", "text") or not title:
        cond.pop("search_window", None)
        return
    process = str((raw or {}).get("process_name") or "").strip()
    cond["search_window"] = {"title_pattern": title, "process_name": process}


class ConditionEditRequest(BaseModel):
    index: int
    name: Optional[str] = None
    cond_type: Optional[str] = None
    image_b64: Optional[str] = None
    text_target: Optional[str] = None
    images: Optional[List[str]] = None
    texts: Optional[List[str]] = None
    # None here (unlike ConditionAddRequest's "any" default) means "field not provided, leave the
    # condition's existing match_mode alone" - the same not-provided-vs-explicit-value semantics
    # every other field in this endpoint already uses (see search_regions below). A shared "any"
    # default here would make an edit that only touches trigger_mode silently reset an existing
    # "all" condition back to "any" - the main regression risk this feature introduces.
    match_mode: Optional[str] = None
    text_match: Optional[str] = None     # None = 그대로 둔다
    threshold: Optional[float] = None
    var_name: Optional[str] = None
    var_operator: Optional[str] = None
    # 숫자만 받으면 글자 변수를 견줄 수 없다. 화면이 숫자로 읽히는 값은 숫자로,
    # 아니면 글자 그대로 보낸다(main.js의 saveCondition 참고).
    var_value: Optional[Union[float, str]] = None
    search_regions: Optional[List[List[int]]] = None
    # None = 그대로 둔다, {} 또는 제목 빈 값 = 화면 전체로 되돌린다(_apply_search_window).
    search_window: Optional[Dict[str, Optional[str]]] = None
    # 다른 필드와 달리 None이 "안 건드림"이 아니다 - 아래 edit_condition의 주석 참고.
    poll_interval: Optional[float] = None
    poll_interval_unit: Optional[str] = None
    trigger_mode: Optional[str] = None
    time_mode: Optional[str] = None
    scheduled_date: Optional[str] = None
    scheduled_time: Optional[str] = None
    sync_url: Optional[str] = None
    # '매일'의 요일. 보냈을 때만 바꾼다 - 빈 목록이면 매일로 되돌린다.
    weekdays: Optional[List[Union[int, str]]] = None
    # 📨 프로그램 신호 조건의 두 필드. 예전에는 여기 없어서 **만들 수는 있어도 고칠 수는
    # 없었다** - 화면은 기존 값을 불러와 보여주고 main.js도 새 값을 보내는데, Pydantic이
    # 모르는 필드라 조용히 버렸다. 사용자는 "조건 수정됨"을 보고 이름을 고쳤다고 믿지만
    # 매크로는 영영 옛 신호 이름을 기다렸다(macro_core가 cond["signal_name"]을 읽는다).
    signal_name: Optional[str] = None
    signal_expect: Optional[str] = None
    agent_prompt: Optional[str] = None
    agent_choices: Optional[List[str]] = None
    # 4.0c: 출력 형식({type, into, options|min|max|max_length})과 판단 실행기 순서. 안 보내면 그대로 둔다.
    agent_output: Optional[Dict[str, Any]] = None
    agent_executors: Optional[List[str]] = None
    agent_quota_wait: Optional[bool] = None

@app.post("/api/condition/edit")
def edit_condition(req: ConditionEditRequest):
    """Edits a condition in place (conditions are referenced by list index from
    trigger steps, so delete+recreate would silently break other triggers pointing
    at later indices - this is why /api/condition/add has no matching edit call and
    block mode needed one)."""
    if 0 <= req.index < len(engine.conditions):
        cond = engine.conditions[req.index]
        if req.cond_type is not None:
            type_error = _condition_type_error(req.cond_type)
            if type_error:
                return {"status": "error", "message": type_error}
        choice_error = _condition_choice_error(req.cond_type or cond.get("cond_type"), req)
        if choice_error:
            return {"status": "error", "message": choice_error}
        target_error = _screen_condition_target_error(req, cond)
        if target_error:
            return {"status": "error", "message": target_error}
        weekdays = []
        if "weekdays" in req.model_fields_set and req.weekdays:
            try:
                weekdays = parse_weekdays(req.weekdays)
            except ValueError as exc:
                return {"status": "error", "message": f"요일: {exc}"}
        agent_fields = None
        becomes_agent = (req.cond_type or cond.get("cond_type")) == "agent"
        if becomes_agent and (req.agent_prompt is not None or req.agent_choices is not None
                              or req.agent_output is not None or req.agent_executors is not None
                              or cond.get("cond_type") != "agent"):
            agent_fields, agent_error = _agent_condition_fields(
                req.agent_prompt if req.agent_prompt is not None else cond.get("agent_prompt"),
                req.agent_choices if req.agent_choices is not None else cond.get("agent_choices"),
                req.agent_output, req.agent_executors)
            if agent_error:
                return {"status": "error", "message": agent_error}
        if becomes_agent and cond.get("cond_type") != "agent" and any(
                isinstance(item, dict) and item.get("type") == "trigger" and item.get("is_background")
                and item.get("condition_index") == req.index for item in (engine.global_sequence or [])):
            return {"status": "error",
                    "message": "이 조건은 백그라운드 감시에 사용되고 있어 AI 판단으로 변경할 수 없습니다 - "
                               "AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다."}
        save_snapshot()
        if becomes_agent:
            _apply_quota_wait(cond, req.agent_quota_wait)
        if agent_fields:
            _apply_agent_fields(cond, agent_fields)
            if not cond.get("agent_checkpoint_id"):
                cond["agent_checkpoint_id"] = _unique_agent_checkpoint_id(
                    req.name if req.name is not None else cond.get("name"), engine.conditions, skip=cond)
        if req.name is not None: cond["name"] = req.name
        if req.cond_type is not None: cond["cond_type"] = req.cond_type
        if req.image_b64 is not None:
            cond["image_b64"] = req.image_b64
            cond.pop("images", None)
        if req.text_target is not None:
            cond["text_target"] = req.text_target
            cond.pop("texts", None)
        if req.images is not None:
            changed = list(req.images) != list(engine._get_condition_images(cond))
            cond["images"] = req.images
            cond.pop("image_b64", None)
            if changed:
                _stamp_image_scale(cond)
        if req.texts is not None:
            cond["texts"] = req.texts
            cond.pop("text_target", None)
        if req.match_mode is not None: cond["match_mode"] = req.match_mode
        if req.text_match is not None: cond["text_match"] = req.text_match
        if req.threshold is not None: cond["threshold"] = _threshold_or_default(req.threshold)
        if req.var_name is not None: cond["var_name"] = req.var_name
        if req.var_operator is not None: cond["var_operator"] = req.var_operator
        if req.var_value is not None: cond["var_value"] = req.var_value
        if req.search_regions is not None: cond["search_regions"] = req.search_regions
        if cond.get("cond_type") == "variable":
            cond.pop("search_regions", None)   # 변수 비교는 화면을 안 본다(add_condition과 같게)
        if req.search_window is not None or cond.get("cond_type") not in ("image", "text"):
            _apply_search_window(cond, req.search_window)
        # 확인 주기만 "None = 안 건드림" 규약에서 빠진다. 입력칸을 비우는 것이 곧
        # "기본값(0.5초)으로 되돌린다"는 뜻이라, None을 안 건드림으로 처리하면 주기를
        # 지웠는데 옛 값이 그대로 남는다. 보내지 않은 것과 null로 보낸 것을 구분해야 하므로
        # pydantic의 model_fields_set(실제로 넘어온 필드 목록)을 본다.
        if "poll_interval" in req.model_fields_set:
            if req.poll_interval is None:
                cond.pop("poll_interval", None)
                cond.pop("poll_interval_unit", None)
            else:
                cond["poll_interval"] = req.poll_interval
                cond["poll_interval_unit"] = req.poll_interval_unit or "s"
        if req.trigger_mode is not None: cond["trigger_mode"] = req.trigger_mode
        if req.time_mode is not None: cond["time_mode"] = req.time_mode
        if req.scheduled_date is not None: cond["scheduled_date"] = req.scheduled_date
        if req.scheduled_time is not None: cond["scheduled_time"] = req.scheduled_time
        if req.sync_url is not None: cond["sync_url"] = req.sync_url
        if "weekdays" in req.model_fields_set:
            if weekdays:
                cond["weekdays"] = weekdays
            else:
                cond.pop("weekdays", None)
        if cond.get("cond_type") != "time" or cond.get("time_mode") != "daily":
            cond.pop("weekdays", None)       # 요일은 '매일'에만 뜻이 있다
        # 앞뒤 공백을 떼는 것은 add_condition과 같게 맞춘 것이다 - 만들 때와 고칠 때
        # 저장되는 모양이 다르면 "왜 이 신호만 안 잡히지"가 된다.
        if req.signal_name is not None: cond["signal_name"] = req.signal_name.strip()
        if req.signal_expect is not None: cond["signal_expect"] = req.signal_expect
        broadcast_status("조건 수정됨")
        broadcast_state_update()
        return {"status": "updated"}
    return {"status": "error", "message": "잘못된 인덱스"}

class ConditionExecutorsRequest(BaseModel):
    executors: List[str]


@app.post("/api/condition/agent-executors")
def set_all_agent_executors(req: ConditionExecutorsRequest, request: Request):
    """이 매크로의 AI 판단을 한꺼번에 다른 AI에게 맡긴다. 화면 사진이 가는 곳이 바뀌는 일이라 앱 화면에서만 받는다.
    '사람에게만' 묻는 판단은 건드리지 않는다 - 사람이 보려고 일부러 그렇게 둔 것을 AI 회사로 보내면 안 된다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    import judgment
    try:
        executors = judgment.normalize_executors(req.executors)
    except judgment.JudgmentSpecError as exc:
        return {"status": "error", "message": str(exc)}
    if executors == ["human"]:
        return {"status": "error", "message": "AI에게 요청할 때만 사용하는 기능입니다."}
    agent = [c for c in engine.conditions if isinstance(c, dict) and c.get("cond_type") == "agent"]
    human_only = [c for c in agent if judgment.executors_of(c) == ["human"]]
    targets = [c for c in agent if judgment.executors_of(c) != ["human"] and judgment.executors_of(c) != executors]
    if targets:
        save_snapshot()
        for cond in targets:
            cond["agent_executors"] = list(executors)
        broadcast_status(f"🤖 AI 판단 {len(targets)}개의 질문 위치를 변경했습니다.")
        broadcast_state_update()
    return {"status": "updated", "changed": len(targets), "human_only": len(human_only)}


def _delete_condition_at(index):
    """조건 하나를 지우고 번호로 가리키던 트리거·재시도를 맞춘다(조건 탭 🗑와 🗑 전체 삭제가 같이 쓴다)."""
    name = engine.conditions[index].get("name") or f"조건 {index + 1}"
    engine.conditions.pop(index)
    지운_트리거, 지운_재시도 = _reindex_after_condition_delete(index)
    return name, 지운_트리거, 지운_재시도


class ConditionDeleteRequest(BaseModel):
    index: int

def _reindex_after_condition_delete(removed):
    """조건 하나를 지운 뒤, 조건을 **번호로** 가리키는 모든 참조를 맞춰준다.

    조건은 번호로만 참조된다(액션처럼 id가 없다). 그래서 목록 중간에서 하나가 빠지면
    뒤쪽 번호가 전부 하나씩 밀린다. 예전에는 conditions.pop() 한 줄이 전부라서:
      - '체력낮음'(1번)을 기다리던 트리거가 그 자리에 올라온 '보스등장'을 기다리게 됐다.
        조용히 **다른 조건**으로 바뀐다 - 실행해 보기 전엔 알 방법이 없다.
      - 마지막 조건을 가리키던 트리거는 범위를 벗어나, 엔진이 그냥 넘어가서
        (_execute_trigger_block의 범위 확인) 영영 발동하지 않는다.
    사이클 삭제(delete_cycle)는 원래부터 이 정리를 하고 있었다 - 조건만 빠져 있었다.

    지워진 조건을 가리키던 트리거 스텝·순서 항목은 남겨둘 수가 없다. 가리킬 조건이
    없는 트리거는 엔진이 어차피 건너뛰므로, 화면에만 남아 "왜 안 걸리지"가 된다.
    몇 개를 지웠는지는 호출한 쪽이 사용자에게 알린다.
    """
    지운_트리거 = 0

    def 새번호(idx):
        """지워진 조건이면 None, 아니면 밀린 만큼 당긴 번호."""
        if not isinstance(idx, bool) and isinstance(idx, int):
            if idx == removed:
                return None
            if idx > removed:
                return idx - 1
        return idx

    for cyc in engine.cycles:
        steps = cyc.get("actions", [])
        버릴 = set()
        for i, step in enumerate(steps):
            if isinstance(step, dict) and step.get("type") == "trigger":
                옮긴 = 새번호(step.get("cond_index"))
                if 옮긴 is None:
                    지운_트리거 += 1
                    버릴 |= _trigger_pair_indices(steps, i)   # 짝 trigger_end도 함께
                    continue
                step["cond_index"] = 옮긴
        if "actions" in cyc:
            cyc["actions"] = [s for i, s in enumerate(steps) if i not in 버릴]

    남길_순서 = []
    for item in getattr(engine, "global_sequence", []):
        if item.get("type") == "trigger":
            옮긴 = 새번호(item.get("condition_index"))
            if 옮긴 is None:
                지운_트리거 += 1
                continue
            item["condition_index"] = 옮긴
        남길_순서.append(item)
    engine.global_sequence = 남길_순서

    # 백그라운드 감시 목록은 실행을 시작할 때 global_sequence로부터 다시 만들어지지만,
    # 저장 파일과 지문에도 들어가므로 여기서 같이 맞춰 둔다.
    남길_감시 = []
    for mon in getattr(engine, "global_monitors", []):
        옮긴 = 새번호(mon.get("cond_index"))
        if 옮긴 is None:
            continue
        mon["cond_index"] = 옮긴
        if "condition_index" in mon:
            mon["condition_index"] = 옮긴
        남길_감시.append(mon)
    engine.global_monitors = 남길_감시

    # 액션의 "성공 확인 조건"(재시도). 지워진 조건을 가리켰으면 선택을 비운다 -
    # 액션 자체는 그대로 두고 재시도만 꺼지는 것이 사용자가 잃는 것이 가장 적다.
    지운_재시도 = 0
    for act in engine.actions.values():
        if "retry_cond_index" not in act:
            continue
        옮긴 = 새번호(act.get("retry_cond_index"))
        if 옮긴 is None:
            act.pop("retry_cond_index", None)
            act["retry_enabled"] = False
            지운_재시도 += 1
        else:
            act["retry_cond_index"] = 옮긴
    return 지운_트리거, 지운_재시도


@app.post("/api/condition/delete")
def delete_condition(req: ConditionDeleteRequest):
    if 0 <= req.index < len(engine.conditions):
        if refusal := _custom_order_refusal(_steps_without_conditions((req.index,))):
            return refusal
        save_snapshot()
        name, 지운_트리거, 지운_재시도 = _delete_condition_at(req.index)
        따라감 = []
        if 지운_트리거:
            따라감.append(f"트리거 {지운_트리거}개")
        if 지운_재시도:
            따라감.append(f"액션 재시도 {지운_재시도}개")
        broadcast_status(
            f"조건 삭제됨: {name}"
            + (f" (이 조건을 사용하던 {', '.join(따라감)}도 함께 정리했습니다)" if 따라감 else ""))
        broadcast_state_update()
        return {"status": "deleted", "removed_triggers": 지운_트리거,
                "disabled_retries": 지운_재시도}
    return {"status": "error", "message": "잘못된 인덱스"}

# --- Global Settings ---

class GlobalSequenceRequest(BaseModel):
    sequence: List[Dict[str, Any]]

def _global_trigger_combo_error(item):
    """전체 실행 트리거에서 **새로 만들 수 없는** 조합이면 사용자에게 할 말, 아니면 None.

    - 포그라운드(대기) + "이 사이클 중단": 그 자리에는 돌고 있는 사이클이 없다. 예전에는 이 효과가
      매크로 전체 정지로 바뀌어 버렸다(엔진은 이제 건너뛰고 로그를 남긴다).
    - 백그라운드 + AI 판단 조건: AI 판단은 한 번 묻고 답을 기다리는 길이라 배경 감시로는 돌 수 없다.

    **이미 저장돼 있던 같은 조합은 그대로 둔다** - 옛 파일을 연 사용자가 다른 항목을 고치려고
    저장할 때마다 막히면 안 된다. 엔진이 실행할 때 안전하게 건너뛴다."""
    def 옛것에도_있다(predicate):
        return any(isinstance(old, dict) and old.get("type") == "trigger" and predicate(old)
                   for old in (engine.global_sequence or []))

    ci = item.get("condition_index")
    if not item.get("is_background"):
        for field in ("after_trigger", "not_detected_action"):
            if item.get(field) == "break_cycle" and not 옛것에도_있다(
                    lambda old: (not old.get("is_background") and old.get("condition_index") == ci
                                 and old.get(field) == "break_cycle")):
                return ("'이 사이클 중단'은 전체 실행의 대기(포그라운드) 트리거에서 사용할 수 없습니다 - "
                        "대기 트리거의 위치에는 실행 중인 사이클이 없습니다. 다른 동작을 선택해 주세요.")
    elif (engine.conditions[ci].get("cond_type") == "agent"
          and not 옛것에도_있다(lambda old: old.get("is_background") and old.get("condition_index") == ci)):
        return "AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다."
    return None


@app.post("/api/settings/global_sequence")
@_record_review_document_change()
def update_global_sequence(req: GlobalSequenceRequest):
    for item in req.sequence:
        item_type = item.get("type", "cycle")
        if item_type not in ("cycle", "trigger"):
            return {"status": "error",
                    "message": f"알 수 없는 전체 실행 항목 종류입니다: {item_type}"}
        if item_type == "cycle":
            cycle_index = item.get("cycle_index")
            if (isinstance(cycle_index, bool) or not isinstance(cycle_index, int)
                    or not 0 <= cycle_index < len(engine.cycles)):
                return {"status": "error",
                        "message": f"전체 실행 항목의 사이클 번호가 올바르지 않습니다: {cycle_index}"}
            if "after_loop_wait" in item and not _is_nonnegative_finite_number(item.get("after_loop_wait") or 0):
                return {"status": "error",
                        "message": f"반복이 끝난 뒤 대기 시간이 올바르지 않습니다: {item.get('after_loop_wait')}"}
        else:
            condition_index = item.get("condition_index")
            if (isinstance(condition_index, bool) or not isinstance(condition_index, int)
                    or not 0 <= condition_index < len(engine.conditions)):
                return {"status": "error",
                        "message": f"전체 실행 트리거의 조건 번호가 올바르지 않습니다: {condition_index}"}
            if not _is_nonnegative_finite_number(item.get("timeout", 0.0)):
                return {"status": "error",
                        "message": f"전체 실행 트리거의 시간 제한이 올바르지 않습니다: {item.get('timeout')}"}
            # 감지 후 동작·못 찾았을 때 동작. 사이클 안 트리거(edit_cycle_trigger)는 이미
            # 검사하는데 여기만 빠져 있었다. 모르는 값이 저장되면 엔진은 아무 갈래에도
            # 안 걸려 **그냥 넘어간다** - 로그에도 한 줄 안 남아서, "정지"로 설정한 줄
            # 아는 사용자는 매크로가 왜 계속 도는지 알 길이 없다.
            after = item.get("after_trigger")
            if after is not None and after not in TRIGGER_DIRECTIVES:
                return {"status": "error",
                        "message": f"알 수 없는 트리거 동작입니다: {after}"}
            # 못 찾았을 때는 "그냥 넘어가기"(skip)가 추가로 허용된다.
            not_detected = item.get("not_detected_action")
            if not_detected is not None and not_detected not in TRIGGER_DIRECTIVES + ("skip",):
                return {"status": "error",
                        "message": f"알 수 없는 시간 초과 동작입니다: {not_detected}"}
            after_seq = item.get("after_sequence")
            if after_seq is not None and after_seq not in ("resume", "stop", "restart"):
                return {"status": "error",
                        "message": f"알 수 없는 시퀀스 후 동작입니다: {after_seq}"}
            combo_error = _global_trigger_combo_error(item)
            if combo_error:
                return {"status": "error", "message": combo_error}
        var_op_error = _var_edit_operator_error(item.get("var_edit_operator"))
        if var_op_error:
            return {"status": "error", "message": var_op_error}
        if (item_type == "cycle" and item.get("loop_mode") is not None
                and item.get("loop_mode") not in SEQUENCE_ITEM_LOOP_MODES):
            return {"status": "error",
                    "message": f"알 수 없는 전체 실행 항목 반복 방식입니다: {item.get('loop_mode')}"}
        if item.get("var_edit_operator") == "expr":
            try:
                validate_variable_expression(item.get("var_edit_expression") or "")
            except VariableExpressionError as exc:
                return JSONResponse(status_code=400, content={
                    "status": "error", "reason": "invalid_variable_expression",
                    "message": str(exc),
                })
    save_snapshot()
    engine.global_sequence = _fix_loop_counts(req.sequence)
    # '저장했습니다'는 파일에 저장된 줄로 읽혔다(2026-11-17 처음 쓰는 사람 시험 7차 #13) - 편집기 안에서 바뀐 것뿐이다.
    broadcast_status("실행 순서를 변경했습니다 (파일에 저장하려면 💾 매크로 저장)")
    broadcast_state_update()
    return {"status": "updated"}

class GlobalSettingsRequest(BaseModel):
    cycle_order: Optional[str] = None
    loop_mode: Optional[str] = None
    loop_count: Optional[int] = None
    loop_duration: Optional[float] = None
    loop_duration_unit: Optional[str] = None
    hide_overlay: Optional[bool] = None  # 실행 중 플로팅 바(오버레이 창) 숨기기
    use_antiban: Optional[bool] = None   # 매번 조금씩 다르게 움직이기 (대기 +0~0.2초, 클릭 ±3px)
    stop_on_user_input: Optional[bool] = None  # 🖐 사람이 마우스를 움직이면 자동화 정지
    takeover_pause: Optional[bool] = None      # 🖐 그때 멈추지 않고 일시정지(4차 점검 B6)
    yield_to_others: Optional[bool] = None     # 🕊 상시 감시 - 다른 실행에 비켜 주기(4차 점검 D1)
    # ▶ 시작할 때 위 세 설정을 묻지 않는가("다음부터는 이 설정을 따르고 묻지 않음").
    skip_run_options_prompt: Optional[bool] = None

@app.post("/api/settings/global")
@_record_review_document_change()
def update_global_settings(req: GlobalSettingsRequest):
    if req.loop_mode is not None and req.loop_mode not in GLOBAL_LOOP_MODES:
        return {"status": "error",
                "message": f"알 수 없는 전체 반복 방식입니다: {req.loop_mode}"}
    save_snapshot()
    if req.cycle_order is not None:
        engine.global_cycle_order = req.cycle_order
        # Backward compatibility sync
        engine.global_cycles = []
        order_parts = [x.strip() for x in req.cycle_order.split('-') if x.strip()]
        for part in order_parts:
            try:
                idx = int(part) - 1
                if idx >= 0:
                    engine.global_cycles.append({
                        "cycle_index": idx,
                        "interval_mode": "fixed",
                        "interval": 0.0,
                        "loop_mode": "once",
                        "loop_count": 1
                    })
            except:
                pass

    if req.loop_mode is not None: engine.global_loop_mode = req.loop_mode
    if req.loop_count is not None: engine.global_loop_count = _loop_count_or_1(req.loop_count)
    if req.loop_duration is not None:
        engine.global_loop_duration = _loop_duration_or_default(req.loop_duration)
    if req.loop_duration_unit is not None: engine.global_loop_duration_unit = req.loop_duration_unit
    # 실행 중 동작(▶ 시작 창 등에서 바꿈)은 '이 매크로만'. 값이 그대로인 칸은 건드리지 않는다 - 시작 창은 여섯 칸을 다 보내는데,
    # 그대로인 칸까지 이 매크로만으로 묶으면 모든 매크로 기본값을 바꿔도 따라오지 않는다.
    for key in RUN_BEHAVIOR_KEYS:
        value = getattr(req, key, None)
        if value is not None and bool(value) != bool(getattr(engine, key, False)):
            engine.set_run_override(key, bool(value))
    broadcast_status("실행 설정을 저장했습니다")
    broadcast_state_update()
    return {"status": "success"}

# --- Global Cycles (Phase 1) ---

class GlobalCycleAddRequest(BaseModel):
    cycle_index: int

@app.post("/api/global/cycle/add")
@_record_review_document_change()
def add_global_cycle(req: GlobalCycleAddRequest):
    if 0 <= req.cycle_index < len(engine.cycles):
        save_snapshot()
        engine.global_cycles.append({
            "cycle_index": req.cycle_index,
            "interval_mode": "fixed",
            "interval": 0.0,
            "interval_unit": "s",
            "loop_mode": "once",
            "loop_count": 1
        })
        # Sync old string for frontend compatibility if needed
        engine.global_cycle_order = "-".join([str(gc["cycle_index"] + 1) for gc in engine.global_cycles])
        broadcast_state_update()
        return {"status": "success"}
    return {"status": "error"}

class GlobalCycleRemoveRequest(BaseModel):
    index: int

@app.post("/api/global/cycle/remove")
@_record_review_document_change()
def remove_global_cycle(req: GlobalCycleRemoveRequest):
    if 0 <= req.index < len(engine.global_cycles):
        save_snapshot()
        engine.global_cycles.pop(req.index)
        engine.global_cycle_order = "-".join([str(gc["cycle_index"] + 1) for gc in engine.global_cycles])
        broadcast_state_update()
        return {"status": "success"}
    return {"status": "error"}

class GlobalCycleMoveRequest(BaseModel):
    from_index: int
    to_index: int

@app.post("/api/global/cycle/move")
def move_global_cycle(req: GlobalCycleMoveRequest):
    if 0 <= req.from_index < len(engine.global_cycles) and 0 <= req.to_index < len(engine.global_cycles):
        save_snapshot()
        item = engine.global_cycles.pop(req.from_index)
        engine.global_cycles.insert(req.to_index, item)
        engine.global_cycle_order = "-".join([str(gc["cycle_index"] + 1) for gc in engine.global_cycles])
        broadcast_state_update()
        return {"status": "success"}
    return {"status": "error"}

class GlobalCycleEditRequest(BaseModel):
    index: int
    interval_mode: Optional[str] = None
    interval: Optional[float] = None
    interval_unit: Optional[str] = None
    interval_min: Optional[float] = None
    interval_max: Optional[float] = None
    loop_mode: Optional[str] = None
    loop_count: Optional[int] = None
    loop_duration: Optional[float] = None
    sequence_type: Optional[str] = None
    seq_start: Optional[float] = None
    seq_step: Optional[float] = None
    seq_custom: Optional[str] = None
    var_edit_name: Optional[str] = None
    var_edit_operator: Optional[str] = None
    var_edit_value: Optional[float] = None
    var_edit_expression: Optional[str] = None

@app.post("/api/global/cycle/edit")
def edit_global_cycle(req: GlobalCycleEditRequest):
    if 0 <= req.index < len(engine.global_cycles):
        if req.var_edit_operator == "expr":
            try:
                validate_variable_expression(req.var_edit_expression or "")
            except VariableExpressionError as exc:
                return JSONResponse(status_code=400, content={
                    "status": "error", "reason": "invalid_variable_expression",
                    "message": str(exc),
                })
        save_snapshot()
        gc = engine.global_cycles[req.index]
        if req.interval_mode is not None: gc["interval_mode"] = req.interval_mode
        if req.interval is not None: gc["interval"] = req.interval
        if req.interval_unit is not None: gc["interval_unit"] = req.interval_unit
        if req.interval_min is not None: gc["interval_min"] = req.interval_min
        if req.interval_max is not None: gc["interval_max"] = req.interval_max
        if req.loop_mode is not None: gc["loop_mode"] = req.loop_mode
        if req.loop_count is not None: gc["loop_count"] = _loop_count_or_1(req.loop_count)
        if req.loop_duration is not None: gc["loop_duration"] = req.loop_duration
        if req.sequence_type is not None: gc["sequence_type"] = req.sequence_type
        if req.seq_start is not None: gc["seq_start"] = req.seq_start
        if req.seq_step is not None: gc["seq_step"] = req.seq_step
        if req.seq_custom is not None: gc["seq_custom"] = req.seq_custom
        if req.var_edit_name is not None: gc["var_edit_name"] = req.var_edit_name
        if req.var_edit_operator is not None: gc["var_edit_operator"] = req.var_edit_operator
        if req.var_edit_value is not None: gc["var_edit_value"] = req.var_edit_value
        if req.var_edit_expression is not None:
            gc["var_edit_expression"] = req.var_edit_expression.strip()
        elif req.var_edit_operator is not None and req.var_edit_operator != "expr":
            gc.pop("var_edit_expression", None)
        broadcast_state_update()
        return {"status": "success"}
    return {"status": "error"}

# --- Variables ---

class VariableRequest(BaseModel):
    """변수 하나 만들기/값 고치기.

    숫자는 `value=`, 글자는 `text=`로 받는다(.ams의 variable 문장과 같은 갈래다).
    합치지 않은 이유도 같다 - `"123"`이 숫자인지 글자인지 추측하기 시작하면
    전화번호 앞의 0이 언젠가 사라진다.

    글자 쪽이 없던 동안 화면에서는 **글자 변수의 값을 고칠 수가 없었다.** OCR·파일
    내용·명령 출력·웹 페이지 글자가 전부 글자 변수로 들어오는데, 변수 관리 탭의
    수정 버튼은 숫자만 받았다."""
    name: str
    value: Optional[float] = None
    text: Optional[str] = None

@app.post("/api/variables/add")
def add_variable(req: VariableRequest):
    if req.text is None and req.value is None:
        return {"status": "error", "message": "value=(숫자) 또는 text=(텍스트)가 필요합니다."}
    persisted_variables = (
        engine._variables_for_persistence()
        if hasattr(engine, "_variables_for_persistence")
        else getattr(engine, "variables", {}))
    save_snapshot()
    if not hasattr(engine, "variables"):
        engine.variables = {}
    if not hasattr(engine, "variable_initial"):
        engine.variable_initial = {}
    new_value = req.text if req.text is not None else req.value
    if req.name not in persisted_variables:
        # First time this name is created - remember its starting value for display
        # (변수 관리 tab's 초기값 column). Re-adding an existing name is a value edit,
        # not a re-creation, so the initial value is left untouched.
        engine.variable_initial[req.name] = new_value
    engine.variables[req.name] = new_value
    if hasattr(engine, "preserve_variable_edit_during_dry_run"):
        engine.preserve_variable_edit_during_dry_run(req.name)
    # engine.variables를 바꾸는 두 번째 경로다 (첫 번째는 엔진 내부의 _apply_var_edit). 여기서
    # 안 찍으면 사용자가 변수 탭에서 손으로 값을 고쳐도 정체 감시 타이머가 리셋되지 않아,
    # 멀쩡히 조작 중인데도 "N분째 안 변함" 알림이 날아간다.
    engine._mark_variable_changed(req.name)
    broadcast_status(f"변수 업데이트됨: {req.name} = {new_value}")
    broadcast_state_update()
    return {"status": "success"}

class VariableDeleteRequest(BaseModel):
    name: str

@app.get("/api/variables/usage")
def variable_usage(name: str):
    """이 변수를 쓰고 있는 곳. 지우기 전에 물어보려고 화면이 먼저 읽는다."""
    if not hasattr(engine, "variables"):
        return {"status": "ok", "used_by": []}
    return {"status": "ok",
            "used_by": script_format.variable_usage_places(engine.macro_data_dict(), name)}


class VariablePerPcRequest(BaseModel):
    name: str
    on: bool


@app.post("/api/variables/per_pc")
def set_variable_per_pc(req: VariablePerPcRequest):
    """📍 이 변수는 PC마다 다른 값 - 꾸러미 새 판으로 바꿔도 이 PC의 값을 지킨다(4차 점검 D6)."""
    if req.name not in getattr(engine, "variables", {}):
        return {"status": "error", "message": "변수를 찾을 수 없습니다"}
    save_snapshot()
    names = [n for n in (getattr(engine, "per_pc_variables", None) or []) if n != req.name]
    if req.on:
        names.append(req.name)
    engine.per_pc_variables = names
    broadcast_state_update()
    return {"status": "ok", "per_pc_variables": names}


@app.post("/api/variables/delete")
def delete_variable(req: VariableDeleteRequest):
    if not hasattr(engine, "variables") or req.name not in engine.variables:
        return {"status": "error", "message": "변수를 찾을 수 없습니다"}

    # **무엇이 이 변수를 쓰고 있는지 먼저 말한다.** 조건·사이클·액션을 지울 때는 딸려
    # 가는 것을 알려주는데(delete_condition의 "이 조건을 쓰던 트리거도 정리했습니다")
    # 변수만 아무 말이 없었다. 변수는 딸려 지울 수가 없어서 - 변수가 없다고 조건을
    # 지울 수는 없다 - 대신 **무엇이 조용히 멈출지** 미리 알려주는 것이 할 수 있는 최선이다.
    # 안 알려주면 사용자는 안 쓰는 줄 알고 지우고, 그 조건은 실행할 때마다 거짓이 되어
    # 트리거가 영영 안 걸린다. 화면에는 아무 표시도 없다.
    쓰는곳 = script_format.variable_usage_places(engine.macro_data_dict(), req.name)

    save_snapshot()
    del engine.variables[req.name]
    if hasattr(engine, "variable_initial"):
        engine.variable_initial.pop(req.name, None)
    engine.per_pc_variables = [n for n in (getattr(engine, "per_pc_variables", None) or []) if n != req.name]
    broadcast_status(
        f"변수 삭제됨: {req.name}"
        + (f" (아직 {len(쓰는곳)}곳에서 사용하고 있습니다: {', '.join(쓰는곳[:3])})"
           if 쓰는곳 else ""))
    broadcast_state_update()
    return {"status": "success", "used_by": 쓰는곳}

# --- Save / Load / Recent ---

def get_recent_files():
    if os.path.exists(RECENT_FILES_PATH):
        try:
            with open(RECENT_FILES_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            return []
        # 깨진 JSON은 위에서 걸리지만, **문법은 맞고 모양만 다른** 경우가 남는다
        # (예: 손으로 고쳐 `{}`가 된 파일). 그대로 돌려주면 add_recent_file이
        # dict에 insert를 시도해 터지고, 저장 버튼이 500으로 죽는다.
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, str)]
    return []

def add_recent_file(filename):
    # 최근 순서는 파일이 많아져도 유지한다. 예전 10개 제한은 열한 번째부터 과거 작업의
    # 순서를 잃게 만들어, 전체 목록에서 오래된 파일이 이름순으로 섞이는 원인이었다.
    # 없어진 파일은 여기서 함께 걷어내 최근 기록 한도를 낭비하지 않게 한다.
    recent = [item for item in get_recent_files()
              if item != filename and os.path.isfile(os.path.join(SAVES_DIR, item))]
    recent.insert(0, filename)
    try:
        _atomic_write_json(RECENT_FILES_PATH, recent)
    except OSError as exc:            # 매크로는 이미 저장했다 - 순서를 못 적었다고 저장·열기를 실패로 알리지 않는다
        print(f"[Ornel] 최근 매크로 순서 저장 실패: {exc}")


_WINDOWS_RESERVED_FILENAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


# 저장 이름의 최대 글자 수(확장자 빼고). Windows는 이름 한 칸을 255자까지 받지만, 저장할 때 옆에 쓰는 임시 파일
# 이름은 앞뒤로 14자쯤 더 길고, 스토어판은 데이터 폴더 경로부터 길어서(Packages\...\LocalCache) 전체 경로 한도에
# 먼저 걸린다. 예전엔 길이를 안 봐서 긴 이름은 처리하지 못한 오류로 끝났고 화면에는 '서버 응답을 읽지 못했습니다.
# 앱을 다시 시작한 뒤 재시도하세요'라는 엉뚱한 안내가 떴다(2026-11-07 실측: 300자).
SAVED_NAME_MAX_CHARS = 100
_MAX_SAVED_FILENAME_LEN = 255


def _safe_saved_filename(filename, extension):
    """Return one plain filename that cannot escape SAVES_DIR or target a device."""
    raw = str(filename or "").strip()
    if not raw:
        raise ValueError("파일 이름을 입력하세요.")
    if any(ord(ch) < 32 for ch in raw) or any(ch in '<>:"/\\|?*' for ch in raw):
        raise ValueError('파일 이름에는 경로 또는 \\/:*?"<>| 문자를 사용할 수 없습니다.')
    if raw.endswith((" ", ".")):
        raise ValueError("파일 이름은 공백이나 마침표로 끝날 수 없습니다.")

    ext = "." + str(extension).lstrip(".")
    name = raw if raw.lower().endswith(ext.lower()) else raw + ext
    stem = name[:-len(ext)]
    if not stem or stem.split(".", 1)[0].upper() in _WINDOWS_RESERVED_FILENAMES:
        raise ValueError("Windows에서 사용할 수 없는 파일 이름입니다.")
    # Windows는 이름 한 칸을 255자까지만 받는다 - 그보다 긴 이름은 있을 수도 없으니 열기·저장 모두 먼저 거절한다.
    # 안 끊으면 저장이 서버 오류(500)로 끝나 화면에는 "앱을 다시 시작하라"는 엉뚱한 안내가 떴다(2026-11-05 실측).
    # 새로 만드는 이름은 _new_saved_name_problem이 더 짧게(SAVED_NAME_MAX_CHARS) 막는다.
    if len(name) > _MAX_SAVED_FILENAME_LEN:
        raise ValueError(f"파일 이름이 너무 깁니다. 확장자까지 {_MAX_SAVED_FILENAME_LEN}자 안으로 줄여 주세요.")
    return name


def _new_saved_name_problem(filename):
    """**새로 만들** 저장 이름이 너무 길거나 앱이 쓰는 파일 이름이면 안내 문구, 아니면 None. 이미 있는 파일(예전에 긴 이름으로 저장해 둔 것)은
    그대로 열고 다시 저장할 수 있어야 하므로 묻지 않는다 - 그래서 _safe_saved_filename(열기에도 쓴다)과 따로 둔다."""
    stem = os.path.splitext(filename)[0]
    # 저장 폴더에 함께 있는 앱 파일(설정·자동 저장본 등). 덮어쓰면 설정이 사라지고, 매크로는 목록에 안 보인 채 지워진다.
    if filename.lower() in _NON_MACRO_SAVES or filename.startswith(_TRANSIENT_SAVE_PREFIXES):
        return f"'{stem}'은(는) RUNNIVE가 사용하는 파일 이름입니다. 다른 이름을 입력하세요."
    if len(stem) <= SAVED_NAME_MAX_CHARS or os.path.isfile(os.path.join(SAVES_DIR, filename)):
        return None
    return f"파일 이름이 너무 깁니다({len(stem)}자). {SAVED_NAME_MAX_CHARS}자 이하로 줄여 주세요."

# 사용자가 만든 매크로는 .json, AI가 만든 매크로는 .ams로 저장된다. 하지만 사용자에게는
# 둘 다 그냥 "내 매크로"다 - 목록에서 고를 때 형식을 알아야 할 이유가 없다.
MACRO_FILE_EXTENSIONS = (".json", ".ams")
# saves 폴더에 있지만 매크로가 아닌 것들. 목록에 섞이면 사용자가 열려다 실패한다.
_NON_MACRO_SAVES = {
    "recent_files.json", "_autosave.json", "_autosave_previous.json", "app_settings.json",
    "notify_config.json", "_agent_workflows.json",
}
# saves 폴더에 잠깐 생겼다 지워지는 일 파일(AI 실행 스냅샷·글 형식 가져오기·고치기). 목록과 폴더 지켜보기에서 뺀다.
_TRANSIENT_SAVE_PREFIXES = ("_agent_run_", "_script_import_tmp", "_script_patch_tmp")


def _saved_macro_filename(filename):
    """확장자가 이미 매크로 형식이면 그대로 두고, 없으면 .json을 붙인다.

    예전에는 무조건 .json을 강제해서 `보고서.ams`가 `보고서.ams.json`이 됐고, 그래서
    AI가 만든 매크로는 일반 불러오기로 아예 열리지 않았다."""
    raw = str(filename or "").strip()
    ext = ".json"
    for candidate in MACRO_FILE_EXTENSIONS:
        if raw.lower().endswith(candidate):
            ext = candidate
            break
    return _safe_saved_filename(raw, ext)


def _list_macro_files():
    """saves 폴더에 실제로 있는 매크로 파일 이름들(형식 구분 없이)."""
    try:
        names = os.listdir(SAVES_DIR)
    except OSError:
        return []
    return sorted(
        n for n in names
        if n.lower().endswith(MACRO_FILE_EXTENSIONS)
        and n not in _NON_MACRO_SAVES
        and not n.startswith(_TRANSIENT_SAVE_PREFIXES)
        and os.path.isfile(os.path.join(SAVES_DIR, n))
    )


# 🗂 저장 폴더 지켜보기(처음 쓰는 사람 시험 9차). 왼쪽 '최근 작업' 목록은 화면이 GET /api/engine/recent로 읽는데,
# 예전엔 켤 때·창으로 돌아올 때·화면에서 저장/열기 할 때만 다시 읽었다. 그래서 AI 저장(save_workflow 등)·앱 안의 AI 쓰기
# 허락·AI 녹화 저장·글 형식 '파일로 저장'·AI 기록 '새 매크로'·탐색기 복사/삭제는 목록을 낡게 남겨, 매크로가 있는데도
# '저장된 파일이 없습니다 / 전체 보기 (0)'이 떴다. 쓰는 자리마다 알리게 하면 새 자리를 또 잊는다 - 대신 **폴더 자체**를
# 2초마다 보고(이름·수정 시각·크기 + recent_files.json 시각), 바뀌었을 때만 화면에 'saves_changed'를 보낸다.
_SAVES_WATCH_INTERVAL = 2.0
_SAVES_WATCH = {"signature": None, "thread": None}


def _saves_signature():
    """목록에 뜨는 매크로 파일들의 (이름, 수정 시각, 크기)와 최근 순서 파일의 수정 시각. 폴더가 없으면 빈 목록."""
    entries = []
    for name in _list_macro_files():
        try:
            st = os.stat(os.path.join(SAVES_DIR, name))
        except OSError:
            continue                     # listdir과 stat 사이에 지워졌다 - 다음 번에 따라잡는다
        entries.append((name, st.st_mtime_ns, st.st_size))
    try:
        recent_mtime = os.stat(RECENT_FILES_PATH).st_mtime_ns
    except OSError:
        recent_mtime = None
    return (tuple(entries), recent_mtime)


def _saves_watch_tick():
    """한 번 보고, 직전과 다르면 'saves_changed'를 보낸다. 첫 번은 기준만 잡는다. 보냈으면 True."""
    try:
        signature = _saves_signature()
        previous = _SAVES_WATCH["signature"]
        _SAVES_WATCH["signature"] = signature
        if previous is None or previous == signature:
            return False
        broadcast_event({"type": "saves_changed"})
        return True
    except Exception as exc:
        print(f"[Ornel] 저장 폴더 확인 실패: {exc}")
        return False


def _saves_watch_loop():
    while not _SESSION_ENDING.is_set():
        _saves_watch_tick()
        _SESSION_ENDING.wait(_SAVES_WATCH_INTERVAL)


def _start_saves_watch():
    """앱마다 한 줄기만 - 시험에서 시작 이벤트가 여러 번 돌아도 늘지 않는다."""
    thread = _SAVES_WATCH.get("thread")
    if thread is not None and thread.is_alive():
        return
    _SAVES_WATCH["signature"] = None
    thread = threading.Thread(target=_saves_watch_loop, name="ornel-saves-watch", daemon=True)
    _SAVES_WATCH["thread"] = thread
    thread.start()


class SaveRequest(BaseModel):
    filename: str
    force: bool = False      # 연 뒤 다른 곳에서 바뀐 파일이어도 덮어쓴다(사람이 확인한 뒤에만)


# 편집기에 지금 열린 파일과, 열거나 저장한 순간의 내용 지문. AI 수정안 적용·말로 고치기·AI의 직접 수정은
# 파일을 바꾸지만 편집기의 열린 내용은 그대로라, 그 뒤 편집기에서 저장하면 **AI가 고친 것을 말없이**
# 덮어썼다. 저장할 때 지문이 달라졌으면 먼저 묻는다(_changed_on_disk).
_OPENED_FILE = {"name": None, "sha": None}
# 매크로를 **열** 때마다 1씩 오른다(불러오기·예제·새 매크로·버전 되돌리기·자동 저장본 복구·여는 것을 되돌린 실행 취소). 저장은 세지 않는다 -
# 화면은 열린 파일 이름만으로는 '다른 매크로를 열었다'와 '새로 만든 것을 처음 저장했다'를 가르지 못한다(.ams 불러오기는
# 내용과 파일 이름이 두 번에 나뉘어 온다). 홈 '액션 추가' 접기가 쓴다(구조 B 3단계, 2026-11-17).
_OPENED_SEQ = [0]


def _count_opened():
    _OPENED_SEQ[0] += 1
    _scenes.reset()


def _file_sha(path):
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


def _remember_opened_file(filename):
    """열린 파일과 매크로 이름은 여기서 **함께** 바뀐다(None = 아직 파일이 없는 매크로). 자리마다 따로 적던 때는 📄 새 매크로·
    자동 저장본 복구·.ams 저장이 이름을 잊어, 새 매크로의 실행 기록·알림·내보낸 파일에 앞 매크로 이름이 들어갔다(2026-12-31)."""
    _OPENED_FILE.update(name=filename or None,
                        sha=_file_sha(os.path.join(SAVES_DIR, filename)) if filename else None)
    engine.macro_name = os.path.splitext(filename)[0] if filename else ""


def _changed_on_disk(filename, force=False):
    if force or not filename or _OPENED_FILE.get("name") != filename:
        return None
    current = _file_sha(os.path.join(SAVES_DIR, filename))
    if current is None or _OPENED_FILE.get("sha") in (None, current):
        return None
    return {"status": "error", "code": "changed_on_disk", "filename": filename,
            "message": f"'{filename}'은(는) 연 뒤에 다른 곳(AI 수정안·말로 수정 등)에서 변경됐습니다. "
                       "지금 편집기 내용으로 저장하면 그 변경이 사라집니다(🕘 버전 기록에는 저장됩니다)."}


# 🤖 오토 모드에서 AI가 바꾼 매크로 - 사람이 처음 ▶할 때 무엇이 바뀌었는지 한 번 보여 준다(4차 점검 A1).
# 직접 승인 모드는 허락 창에서 이미 봤으니 남기지 않는다. 사람이 💾 저장·🕘 되돌리기를 하면 지운다.
AI_UNSEEN_CHANGES_PATH = os.path.join(DATA_DIR, "ai_changes_unseen.json")     # saves에 두면 매크로 목록에 뜬다(5차 점검 B6)
AI_UNSEEN_KEEP_CHANGES = 5
_AI_UNSEEN_LOCK = threading.Lock()


def _load_ai_unseen():
    try:
        with open(AI_UNSEEN_CHANGES_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_ai_unseen(data):
    try:
        _atomic_write_json(AI_UNSEEN_CHANGES_PATH, data)
    except OSError as exc:
        print(f"[Ornel] AI 변경 기록 저장 실패: {exc}")


def _ai_change_lines(summary):
    """허락 창과 같은 내용을 글 줄로: 추가·변경·삭제와 새로 생기는 위험 단계."""
    lines = []
    diff = summary.get("diff") or {}
    for label, key in (("➕ 추가", "추가됨"), ("✏️ 변경", "바뀜"), ("🗑 삭제", "삭제됨")):
        for kind, items in (diff.get(key) or {}).items():
            for item in items or []:
                name = item if isinstance(item, str) else (item or {}).get("이름", "")
                lines.append(f"{label}: {kind} '{name}'")
    if diff.get("실행순서") == "바뀜":
        lines.append("🔁 실행 순서가 변경됨")
    lines += [f"⚙️ {line}" for line in diff.get("전역설정") or []]
    labels = summary.get("risk_labels") or {}
    for field, risky in (summary.get("new_risks") or {}).items():
        for line in risky or []:
            lines.append(f"⚠ 새로 생긴 {labels.get(field, field)}: {line}")
    if not lines:
        after = summary.get("after") or {}
        lines.append(("새로 만듦" if not summary.get("exists") else "내용이 변경됨")
                     + f" - 사이클 {after.get('cycle_count', 0)}개 · 액션 {after.get('action_count', 0)}개")
    return lines


def _note_ai_change_unseen(summary, connection):
    filename = (summary or {}).get("workflow")
    sha = _file_sha(os.path.join(SAVES_DIR, filename)) if filename else None
    if sha is None:
        return              # 사용자 저장 폴더의 파일이 아니다 - ▶로 열 일이 없다
    change = {"at": datetime.now().isoformat(timespec="seconds"), "connection": str(connection or ""),
              "kind_label": summary.get("kind_label") or "", "lines": _ai_change_lines(summary), "sha": sha}
    with _AI_UNSEEN_LOCK:
        data = _load_ai_unseen()
        changes = ((data.get(filename) or {}).get("changes") or []) + [change]
        data[filename] = {"changes": changes[-AI_UNSEEN_KEEP_CHANGES:]}
        _save_ai_unseen(data)


def _ai_changes_unseen(filename, loaded_sha=None):
    """loaded_sha를 주면 그 내용까지의 변경만 - 연 뒤에 AI가 또 바꿨다면 지금 실행엔 그 뒤 변경이 없다."""
    if not filename:
        return []
    with _AI_UNSEEN_LOCK:
        changes = list((_load_ai_unseen().get(filename) or {}).get("changes") or [])
    if loaded_sha is None:
        return changes
    upto = next((i for i in range(len(changes) - 1, -1, -1) if changes[i].get("sha") == loaded_sha), None)
    return [] if upto is None else changes[:upto + 1]


def _mark_ai_change_seen(filename, upto_sha=None):
    """upto_sha까지 본 것으로. 없으면 그 파일의 기록을 모두 지운다(사람이 저장·되돌리기 함)."""
    if not filename:
        return
    with _AI_UNSEEN_LOCK:
        data = _load_ai_unseen()
        changes = (data.get(filename) or {}).get("changes")
        if not changes:
            return
        if upto_sha is not None:
            upto = next((i for i in range(len(changes) - 1, -1, -1) if changes[i].get("sha") == upto_sha), None)
            if upto is None:
                return
            changes = changes[upto + 1:]
        else:
            changes = []
        if changes:
            data[filename] = {"changes": changes}
        else:
            data.pop(filename, None)
        _save_ai_unseen(data)

@app.post("/api/engine/save")
@_record_review_document_change()
def save_macro(req: SaveRequest):
    try:
        filename = _saved_macro_filename(req.filename)
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    too_long = _new_saved_name_problem(filename)
    if too_long:
        return {"status": "error", "message": too_long}
    # .ams를 열어 고쳤으면 .ams로 되돌려준다. 여기서 .json으로 바꿔 저장하면 AI가 보던
    # 매크로는 옛날 내용에 멈춰 있고, 사용자는 자기가 고친 것이 반영된 줄 안다.
    if filename.lower().endswith(".ams"):
        return export_script_to_file(ScriptExportToFileRequest(filename=filename, force=req.force))
    conflict = _changed_on_disk(filename, req.force)
    if conflict:
        return conflict
    filepath = os.path.join(SAVES_DIR, filename)
    # 덮어쓰기 전에 지금 파일을 한 벌 남긴다. 저장한 뒤에 남기면 방금 덮어쓴 것이
    # 이미 사라진 뒤라 되돌릴 것이 없다.
    snapshot_version(filename, author=edit_author(), note="저장 전")
    try:
        saved = engine.save_to_file(filepath)
        if saved:
            _scenes.document(DATA_DIR, filepath, *saved, saving=True)
    except OSError as exc:
        # 디스크가 찼거나, 백신·동기화 프로그램이 붙잡았거나, 경로가 너무 길다. 처리하지 못한 오류로 두면 화면에는
        # '서버 응답을 읽지 못했습니다'만 떠서 무엇이 잘못됐는지 알 수 없다. 원래 파일은 그대로다(임시 파일에 쓴 뒤 바꾼다).
        return {"status": "error", "message": f"저장하지 못했습니다(원래 파일은 그대로입니다): {exc}"}
    add_recent_file(filename)
    _remember_opened_file(filename)
    _mark_ai_change_seen(filename)
    # 저장했으니 그 전의 자동 저장본은 옛것이다 - 남기면 다음 비정상 종료 때 방금 저장한 것보다 옛 내용을 복구하라고 권한다.
    clear_autosave()
    broadcast_status(f"저장 완료: {filename}")
    # 화면에도 '저장됨'과 열린 파일을 알린다. 예전엔 알리지 않아, 저장한 바로 뒤에 📄 새 매크로를 누르면 '현재 작업 중인
    # 내용이 있습니다. 저장하시겠습니까?'를 또 물었다(2026-11-08 실제 화면).
    broadcast_state_update()
    warning = _ai_contract_warning(filename)
    return {"status": "saved", "filename": filename, **({"contract_warning": warning} if warning else {})}


def _ai_contract_warning(filename):
    """사람이 앱에서 저장한 내용이 이 매크로의 AI 작업 계약(성공 확인 조건·결과 변수)을 깨는가 → 안내, 아니면 None.

    3차 점검 D7: 앱 저장은 이 검사를 안 해서, 사람이 변수 이름 하나를 바꾸면 다음 AI 실행이 메일까지 다 보낸 뒤
    '실패'로 끝났고 AI가 다시 돌려 두 번 보낼 수 있었다. 사람의 저장은 막지 않고 알린다."""
    store = globals().get("workflow_store")
    if store is None or engine is None:
        return None
    try:
        problem = store.contract_problem(filename, engine.macro_data_dict())
    except Exception:
        return None
    if not problem:
        return None
    message = (f"⚠️ '{filename}'은(는) AI 작업으로 등록돼 있는데, 저장한 내용이 AI가 기대하는 것과 맞지 않습니다 — "
               f"{problem}. 이대로면 AI 실행은 끝까지 돈 뒤 실패로 끝나고, AI가 다시 실행해 같은 일을 두 번 할 수 있습니다. "
               f"이름을 복원하거나 AI에게 작업 정보(성공 조건·결과)를 수정해 달라고 하세요.")
    broadcast_status(message)
    return message

EXAMPLES_DIR = os.path.join(BASE_DIR, "examples")
FIRST_EXAMPLE = "예제 - 메모장에 인사하기.ams"
# 🌐 영어 화면에서는 영어 예제(이름·액션·인사말이 영어, 창 제목은 'Notepad|메모장')를 연다(2026-12-07, 출시_전_할일 §1-1 ④).
# 두 파일은 같은 일을 한다 - 하나를 고치면 다른 하나도 고친다(tests/test_first_run_example.py가 모양을 견준다).
FIRST_EXAMPLE_EN = "Example - Say hello in Notepad.ams"


def first_example_name():
    """지금 화면 언어에 맞는 첫 예제 파일 이름."""
    try:
        lang = ui_language.resolve(_load_app_settings().get("ui_language"))
    except Exception:
        lang = "ko"
    return FIRST_EXAMPLE_EN if lang == "en" else FIRST_EXAMPLE
# 예전에 앱에 들어 있던 예제 판(줄바꿈을 LF로 맞춘 sha256). 저장 폴더의 예제가 이 중 하나와 똑같으면
# 사용자가 손대지 않은 것이라 새 판으로 바꿔 놓는다(예: 인사말 'Ornel이' → 'RUNNIVE가'). 하나라도 다르면 그대로 둔다.
_OLD_FIRST_EXAMPLES = {
    "ec6f0bd3bfe1e111f067fad214bd9d452edcb8c4f79920cf7701fa61da4f7103",
    "2cf34dd3381ef77b046db0d5c654159d550a29692413715b91d1a6c970280c99",
    "c6302a6213b442bf0362a1557f3c62730eca472ce93b5db38d477174823ecb21",      # 1.0.0-rc4까지(클립보드 설명이 틀림)
    "2c807940d6674f93f86628da5f51ff90897005f7c05ad8f07cdf4c7c882d686b",      # 영어판도
}


def _is_old_untouched_example(path):
    import hashlib
    try:
        with open(path, "rb") as handle:
            data = handle.read().replace(b"\r\n", b"\n")
    except OSError:
        return False
    return hashlib.sha256(data).hexdigest() in _OLD_FIRST_EXAMPLES


def _is_example_file(name):
    """name이 앱에 들어 있는 예제 파일 이름인가(저장 폴더에 놓인 사본도 같은 이름이다)."""
    if not name:
        return False
    try:
        return os.path.basename(str(name)) in set(os.listdir(EXAMPLES_DIR))
    except OSError:
        return False


@app.post("/api/onboarding/example")
def open_first_example(request: Request):
    """처음 안내의 '예제로 돌려 보기'. 앱에 들어 있는 안전한 예제(메모장을 열고 인사말을 붙여넣기 -
    메모장 창에 묶여 있어 그 창이 없으면 멈춘다)를 저장 폴더에 놓고 연다. 같은 이름이 이미 있으면
    **덮어쓰지 않고** 그것을 연다(사용자가 고쳤을 수 있다).
    예전 판 그대로(손대지 않은 것)일 때만 새 판으로 바꾼다."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    if getattr(engine, "is_running", False):
        return {"status": "error", "message": "매크로가 실행 중입니다. 끝난 뒤 다시 눌러 주세요."}
    import shutil
    name = first_example_name()
    source = os.path.join(EXAMPLES_DIR, name)
    target = os.path.join(SAVES_DIR, name)
    try:
        os.makedirs(SAVES_DIR, exist_ok=True)
        if not os.path.isfile(target) or _is_old_untouched_example(target):
            shutil.copyfile(source, target)
    except OSError as exc:
        return {"status": "error", "message": f"예제를 준비하지 못했습니다: {exc}"}
    result = load_macro(SaveRequest(filename=name))
    if isinstance(result, dict) and result.get("status") == "loaded":
        result["example"] = True
    return result


# --- 📦 작업 꾸러미 내보내기·가져오기 (backend/workflow_bundle.py) ---
_BUNDLE_PENDING: Dict[str, Dict[str, Any]] = {}     # 가져오기 전 살펴본 꾸러미(앱 화면이 저장을 누를 때까지)
_BUNDLE_TTL = 600.0
# 내보낸 작업의 번호·판, 가져온 파일이 어느 작업의 몇 판인지(4차 점검 D6). 이 PC에만 있다.
BUNDLE_REGISTRY_PATH = os.path.join(DATA_DIR, "bundle_registry.json")
_BUNDLE_REGISTRY_LOCK = threading.Lock()


def _bundle_registry():
    try:
        with open(BUNDLE_REGISTRY_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("exported", {})
    data.setdefault("imported", {})
    return data


def _save_bundle_registry(data):
    os.makedirs(os.path.dirname(BUNDLE_REGISTRY_PATH), exist_ok=True)
    tmp = BUNDLE_REGISTRY_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.flush()
        os.fsync(handle.fileno())        # 전원이 끊겨도 빈 파일이 옛 기록을 덮지 않게
    os.replace(tmp, BUNDLE_REGISTRY_PATH)


def _keep_per_pc_values(new_data, old_data):
    """📍 PC마다 다른 값인 변수는 새 판으로 바꿔도 이 PC의 값을 지킨다(4차 점검 D6). 지킨 이름 목록을 돌려준다."""
    names = set(old_data.get("per_pc_variables") or []) | set(new_data.get("per_pc_variables") or [])
    kept = []
    for name in sorted(names):
        if name in (old_data.get("variables") or {}) and name in (new_data.get("variables") or {}):
            new_data["variables"][name] = old_data["variables"][name]
            if name in (old_data.get("variable_initial") or {}):
                new_data.setdefault("variable_initial", {})[name] = old_data["variable_initial"][name]
            kept.append(name)
    if kept:
        new_data["per_pc_variables"] = sorted(set(new_data.get("per_pc_variables") or []) | set(kept))
    return kept


def _save_bytes_via_dialog(content, filename, file_types):
    """앱 창의 저장 창으로 위치를 골라 content를 쓴다 → saved/cancelled/error.

    앱 창(pywebview)은 내려받기를 조용히 취소한다(ALLOW_DOWNLOADS 기본값 꺼짐. 켜면 모든 창에 걸려 🌐 앱 브라우저의
    아무 사이트나 내려받기를 띄울 수 있어 여기서 켜지 않는다). 그래서 화면의 <a download>는 "내려받았습니다"라고만 하고 파일은 어디에도
    없었다(2026-11-05 실측: 📦 내보내기·진단 ZIP). 저장 창을 못 띄우는 곳(개발 미리보기)은 code=dialog_failed로
    알려 화면이 예전 브라우저 내려받기로 넘어가게 한다."""
    try:
        path = _pick_path("save", save_filename=filename, file_types=file_types)
    except Exception as exc:
        return {"status": "error", "code": "dialog_failed", "message": str(exc)}
    if not path:
        return {"status": "cancelled"}
    path = str(path)
    ext = os.path.splitext(filename)[1]
    if ext and not path.lower().endswith(ext.lower()):
        path = f"{path}{ext}"
    try:
        with open(path, "wb") as handle:
            handle.write(content)
    except OSError as exc:
        return {"status": "error", "code": "write_failed", "message": f"파일을 저장하지 못했습니다: {exc}"}
    return {"status": "saved", "path": path, "filename": os.path.basename(path)}


@app.post("/api/bundle/export")
def bundle_export(request: Request, save_dialog: bool = False):
    """지금 열린 매크로를 .ornel 파일 하나로. 자격증명 값·알림 설정·기록은 담지 않는다. 앱 화면에서만."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    name = (getattr(engine, "macro_name", "") or "").strip() or "작업"
    try:
        scrub_outgoing("")      # 가릴 수 없으면 만들지 않는다
        # 녹화로 한 글자씩 저장된 비밀번호도 가린다(글자 그대로 찾는 scrub_secrets는 그것을 못 본다).
        state, typed_masked = credentials.mask_typed(_engine_state_for_script())
        # 내보낼 때마다 같은 작업 번호에 판을 하나 올린다 - 받는 쪽이 같은 작업의 새 판인지 안다(4차 점검 D6).
        with _BUNDLE_REGISTRY_LOCK:
            registry = _bundle_registry()
            mine = registry["exported"].get(name) or {"id": uuid.uuid4().hex, "version": 0}
            mine["version"] = int(mine.get("version") or 0) + 1
            registry["exported"][name] = mine
        blob, info = workflow_bundle.build(state, name=name, scrub=scrub_outgoing,
                                           bundle_id=mine["id"], bundle_version=mine["version"])
        try:
            with _BUNDLE_REGISTRY_LOCK:
                _save_bundle_registry(registry)
        except OSError:
            pass
        info["masked"] = bool(info["masked"] or typed_masked)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"status": "error", "message": f"패키지를 만들지 못했습니다: {exc}"})
    from urllib.parse import quote
    filename = f"{name}{workflow_bundle.EXT}"
    if save_dialog:
        saved = _save_bytes_via_dialog(blob, filename, (f"RUNNIVE 패키지 (*{workflow_bundle.EXT})",))
        if saved["status"] == "saved":
            saved["masked"] = bool(info["masked"])
            broadcast_status(f"📦 패키지를 저장했습니다: {saved['filename']}"
                             + (" (저장한 보안 키와 같은 텍스트는 가렸습니다)" if info["masked"] else ""))
        return saved
    headers = {"Content-Disposition": f"attachment; filename=\"bundle{workflow_bundle.EXT}\"; "
                                      f"filename*=UTF-8''{quote(filename)}",
               "X-Ornel-Masked": "1" if info["masked"] else "0"}
    broadcast_status(f"📦 패키지를 만들었습니다: {filename}"
                     + (" (저장한 보안 키와 같은 텍스트는 가렸습니다)" if info["masked"] else ""))
    return Response(content=blob, media_type="application/octet-stream", headers=headers)


class BundleInspectRequest(BaseModel):
    data_b64: str


@app.post("/api/bundle/inspect")
def bundle_inspect(req: BundleInspectRequest, request: Request):
    """가져오기 1단계: 꾸러미를 열어 보고 안전 요약을 돌려준다. 아무것도 저장하지 않는다."""
    import base64
    import binascii
    denied = _not_desktop_window(request)
    if denied:
        return denied
    now = time.time()
    for token in [t for t, item in _BUNDLE_PENDING.items() if now - item["at"] > _BUNDLE_TTL]:
        _BUNDLE_PENDING.pop(token, None)
    try:
        blob = base64.b64decode(req.data_b64, validate=True)
        bundle = workflow_bundle.read(blob)
        data = workflow_bundle.parse(bundle)
    except (binascii.Error, ValueError) as exc:
        message = exc.message if isinstance(exc, workflow_bundle.BundleError) else "파일을 읽지 못했습니다."
        code = exc.code if isinstance(exc, workflow_bundle.BundleError) else "not_a_bundle"
        return {"status": "error", "code": code, "message": message}
    token = uuid.uuid4().hex
    manifest = bundle.get("manifest") or {}
    _BUNDLE_PENDING[token] = {"data": data, "name": bundle["name"], "at": now,
                              "bundle_id": str(manifest.get("bundle_id") or ""),
                              "bundle_version": int(manifest.get("bundle_version") or 0)}
    while len(_BUNDLE_PENDING) > 5:
        _BUNDLE_PENDING.pop(min(_BUNDLE_PENDING, key=lambda t: _BUNDLE_PENDING[t]["at"]), None)
    suggested = bundle["name"]
    try:
        exists = os.path.isfile(os.path.join(SAVES_DIR, _safe_saved_filename(suggested, ".ams")))
    except ValueError:
        suggested, exists = "가져온 작업", False
    # 같은 작업을 예전에 받아 둔 파일이 있으면 '새 판으로 바꾸기'를 권한다(4차 점검 D6).
    same = None
    bundle_id = _BUNDLE_PENDING[token]["bundle_id"]
    if bundle_id:
        for filename, info in _bundle_registry()["imported"].items():
            if info.get("id") == bundle_id and os.path.isfile(os.path.join(SAVES_DIR, filename)):
                same = {"filename": filename, "have": int(info.get("version") or 0),
                        "new": _BUNDLE_PENDING[token]["bundle_version"]}
                break
    return {"status": "ok", "token": token, "name": bundle["name"], "suggested_name": suggested, "exists": exists,
            "same_bundle": same,
            "summary": workflow_bundle.safety_summary(data, usable_secret_names())}


class BundleImportRequest(BaseModel):
    token: str
    name: str
    replace: bool = False      # 같은 작업의 예전 판을 새 판으로 바꾼다(지금 것은 🕘 버전에 남긴다) - 4차 점검 D6


@app.post("/api/bundle/import")
def bundle_import(req: BundleImportRequest, request: Request):
    """가져오기 2단계: 살펴본 꾸러미를 저장 폴더에 .ams로 저장한다. **실행하지 않고, 덮어쓰지 않는다.**"""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    item = _BUNDLE_PENDING.get(req.token)
    if not item:
        return {"status": "error", "code": "bundle_expired", "message": "확인한 패키지가 없습니다. 파일을 다시 선택해 주세요."}
    try:
        filename = _safe_saved_filename(req.name, ".ams")
    except ValueError as exc:
        return {"status": "error", "code": "invalid_name", "message": str(exc)}
    too_long = _new_saved_name_problem(filename)
    if too_long:
        return {"status": "error", "code": "invalid_name", "message": too_long}
    path = os.path.join(SAVES_DIR, filename)
    kept = []
    replaced = False
    data = item["data"]
    if os.path.exists(path):
        registry = _bundle_registry()
        mine = registry["imported"].get(filename) or {}
        same_work = bool(item.get("bundle_id")) and mine.get("id") == item.get("bundle_id")
        if not (req.replace and same_work):
            return {"status": "error", "code": "exists", "message": f"'{filename}'이(가) 이미 있습니다. 다른 이름을 입력해 주세요."}
        if getattr(engine, "is_running", False):
            return {"status": "error", "code": "running", "message": "매크로가 실행 중입니다. 끝난 뒤 변경해 주세요."}
        try:
            with open(path, encoding="utf-8-sig") as handle:
                old_data = script_format.parse_script(handle.read(), assets_dir=SCRIPT_ASSETS_DIR)
        except Exception:
            old_data = {}
        data = copy.deepcopy(data)
        kept = _keep_per_pc_values(data, old_data)
        replaced = True
        snapshot_version(filename, note=f"패키지 버전 {item.get('bundle_version') or '새'}(으)로 변경하기 전")
    try:
        os.makedirs(SCRIPT_ASSETS_DIR, exist_ok=True)
        text = script_format.generate_script(data, assets_dir=SCRIPT_ASSETS_DIR)
        tmp_out = path + ".tmp"
        with open(tmp_out, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        _scenes.invalidate(DATA_DIR, path)
        window_utils.retry_locked(os.replace, tmp_out, path)
    except Exception as exc:
        return {"status": "error", "message": f"저장하지 못했습니다: {exc}"}
    _BUNDLE_PENDING.pop(req.token, None)
    add_recent_file(filename)
    if item.get("bundle_id"):
        try:
            with _BUNDLE_REGISTRY_LOCK:
                registry = _bundle_registry()
                registry["imported"][filename] = {"id": item["bundle_id"], "version": item.get("bundle_version") or 0}
                _save_bundle_registry(registry)
        except OSError:
            pass
    note = (f" 📍 이 PC 값을 유지한 변수: {', '.join(kept)}." if kept else "")
    version = int(item.get("bundle_version") or 0)
    broadcast_status((f"📥 '{filename}'을(를) 패키지의 {f'버전 {version}' if version else '버전'}(으)로 변경했습니다. 변경 전 매크로는 🕘 버전에서 복원할 수 있습니다." if replaced else
                      f"📥 패키지를 '{filename}'(으)로 저장했습니다.") + note + " 실행하기 전에 열어서 확인하세요.")
    if replaced:
        return {"status": "imported", "filename": filename, "replaced": True, "kept_per_pc": kept, "version": version}
    return {"status": "imported", "filename": filename}


@app.get("/api/engine/save_exists")
def save_exists(filename: str):
    """저장 이름 입력창이 "이미 있는 이름입니다(덮어씁니다)"를 실시간으로 알려주기 위한 확인.
    최근 목록만 보고 판단하면 목록에 없는 기존 파일을 놓치므로 실제 파일 존재를 본다.
    경로 조작 방지: 디렉터리 성분이나 Windows에서 위험한 이름은 저장 전에 거부한다."""
    try:
        # 저장(save_macro)과 같은 이름 규칙 - 예전엔 늘 .json을 붙여 '정산.ams'를 '정산.ams.json'으로 찾았고,
        # 있는데도 없다고 해서 .ams 작업을 말없이 덮었다.
        name = _saved_macro_filename(filename)
    except ValueError as e:
        return {"exists": False, "valid": False, "message": str(e)}
    problem = _new_saved_name_problem(name)
    if problem:
        return {"exists": False, "valid": False, "message": problem}
    return {"exists": os.path.isfile(os.path.join(SAVES_DIR, name)), "filename": name}

def _drop_failure_of_other_macro():
    """다른 매크로를 열면 앞 매크로의 실패 카드를 내린다(3차 점검 D11). 남겨 두면 화면은 방금 연 매크로가 실패한
    것처럼 보이고, 🩹 복구 방법은 새 파일 이름으로 찾아 엉뚱한 매크로에 고치기를 권했다. 같은 매크로를 다시 열면
    (복구 적용 뒤 다시 열기 포함) 그대로 둔다."""
    failure = getattr(engine, "last_failure", None)
    if isinstance(failure, dict) and (failure.get("macro_name") or "") != (getattr(engine, "macro_name", "") or ""):
        engine.last_failure = None


@app.post("/api/engine/load")
@_record_review_document_change("loaded")
def load_macro(req: SaveRequest):
    try:
        filename = _saved_macro_filename(req.filename)
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    # AI가 만든 .ams는 텍스트라 엔진이 직접 못 읽는다. 사용자에게는 같은 "불러오기"여야
    # 하므로 여기서 스크립트 경로로 넘겨준다 - 형식 차이를 사용자가 알 이유가 없다.
    # 응답 모양도 .json 때와 같게 맞춘다(프론트가 status == "loaded"만 본다).
    if filename.lower().endswith(".ams"):
        result = import_script(ScriptImportRequest(filename=filename))
        if isinstance(result, dict) and result.get("status") == "imported":
            engine.mark_saved()          # 파일을 연 것이다 - 스크립트 적용과 달리 디스크와 같은 내용이다
            add_recent_file(filename)
            _remember_opened_file(filename)
            _count_opened()
            _drop_failure_of_other_macro()
            input_note = _adopt_legacy_catalog_inputs(filename)
            broadcast_status(f"불러오기 완료: {filename}")
            # 스크립트 적용(import_script)이 보낸 상태는 '저장됨'·열린 파일을 정하기 전 것이다 - 정한 뒤 다시 알린다.
            broadcast_state_update()
            return {"status": "loaded", "filename": filename,
                    "fingerprint": result.get("fingerprint"), **(input_note or {})}
        return result
    filepath = os.path.join(SAVES_DIR, filename)
    before = _capture_snapshot()
    try:
        loaded = engine.load_from_file(filepath)
    except Exception as e:
        print(f"[Ornel] 매크로 불러오기 실패 ({filename}): {type(e).__name__}: {e}")
        return {"status": "error", "message": f"파일을 불러오지 못했습니다: {e}"}
    if loaded:
        save_snapshot(before)
        add_recent_file(filename)
        _remember_opened_file(filename)
        _count_opened()
        _scenes.document(DATA_DIR, filepath, getattr(engine, "_loaded_file_digest", None), engine.actions, False)
        _drop_failure_of_other_macro()
        input_note = _adopt_legacy_catalog_inputs(filename)
        broadcast_status(f"불러오기 완료: {filename}")
        broadcast_state_update()
        return {"status": "loaded", "filename": filename, **(input_note or {})}
    return {"status": "error", "message": "File not found"}


def _adopt_legacy_catalog_inputs(filename):
    """옛 카탈로그 전용 매크로를 앱에서 열었을 때(4.0b): 파일에 input 선언이 없고 카탈로그
    input_schema만 있으면, 손실 없이 옮길 수 있을 때만 **메모리에** 선언으로 싣는다.

    - 파일에 선언이 있으면 그것이 정답이다(아무것도 안 한다).
    - 파일은 건드리지 않는다. 열었다 닫기만 하면 그대로이고, "저장 안 한 변경"으로도 안 잡힌다.
      사용자가 💾 저장할 때 Script v2 input 줄로 기록된다(macro_data_dict에 실려 있으므로).
    - integer·date·path·enum처럼 손실 없이 옮길 수 없는 규칙은 바꾸지 않는다. text로 낮추지 않고,
      카탈로그 규칙(AI 실행 경로)은 예전처럼 그대로 쓰인다."""
    if getattr(engine, "inputs", None) or workflow_store is None:
        return None
    try:
        schema = (workflow_store.metadata_for(filename) or {}).get("input_schema") or {}
    except Exception:
        return None
    if not schema:
        return None
    declarations, reason = workflow_inputs.schema_to_declarations(schema)
    if declarations is not None:
        from macro_core import ENGINE_PROVIDED_VARIABLES
        clashes = workflow_inputs.conflicts(
            declarations, variables=dict(engine.variables),
            filled_names=script_format.macro_filled_variable_names(engine.macro_data_dict()),
            engine_names=ENGINE_PROVIDED_VARIABLES)
        if clashes:
            declarations, reason = None, clashes[0][1]
    if declarations is None:
        return {"input_migration": "catalog_only", "input_migration_reason": reason}
    was_clean = not engine.is_dirty()
    engine.inputs = declarations
    if was_clean:
        engine.mark_saved()      # 메모리에 실은 것만으로 "저장 안 한 변경"이 되지 않게
    return {"input_migration": "pending_save"}

@app.get("/api/engine/log")
def get_execution_log(limit: int = 200):
    """실행 로그를 최신순으로 돌려준다."""
    items = list(execution_log)[-max(1, min(limit, EXECUTION_LOG_MAX)):]
    return {"entries": list(reversed(items)), "total": len(execution_log), "max": EXECUTION_LOG_MAX,
            "unsaved": _log_unsaved[0], "auto_dir": EXECUTION_LOG_DIR}


@app.post("/api/engine/log/save")
def save_execution_log(request: Request = None):
    """💾 실행 로그 저장 - 저장할 곳은 본창의 저장 창으로 고른다(백업과 같은 길). 앱 화면에서만."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    entries = list(execution_log)
    if not entries:
        return {"status": "error", "code": "empty", "message": "저장할 실행 로그가 없습니다."}
    try:
        path = _pick_path("save", save_filename=f"RUNNIVE-실행로그-{time.strftime('%Y%m%d-%H%M%S')}.txt",
                          file_types=("텍스트 파일 (*.txt)",))
    except Exception as exc:
        return {"status": "error", "code": "dialog_failed", "message": str(exc)}
    if not path:
        return {"status": "cancelled"}
    if not str(path).lower().endswith(".txt"):
        path = f"{path}.txt"
    try:
        _write_execution_log(path, entries)
    except OSError as exc:
        return {"status": "error", "code": "write_failed", "message": f"실행 로그를 저장하지 못했습니다: {exc}"}
    _mark_execution_log_saved()
    return {"status": "saved", "path": path, "count": len(entries)}


# ⚖️ 설정 → 라이선스에서 보는 글. 이름으로만 고르게 해 아무 파일이나 읽지 못한다.
LICENSE_DOCS = {"notice": "NOTICE.md", "gpl": "LICENSE", "parts": "THIRD_PARTY_NOTICES.md",
                "parts-full": "THIRD_PARTY_LICENSES.txt"}


@app.get("/api/app/license/{name}")
def get_license_text(name: str):
    """GPL은 화면 있는 프로그램이 저작권·보증 없음·원문 보는 법을 알려 주라고 한다(제5조 d). 인터넷 없이도 보이게 앱 안 파일을 준다."""
    filename = LICENSE_DOCS.get(name)
    path = os.path.join(BASE_DIR, filename) if filename else ""
    if not filename or not os.path.exists(path):
        return JSONResponse(status_code=404, content={"status": "error", "message": "라이선스 파일을 찾을 수 없습니다."})
    with open(path, encoding="utf-8") as handle:
        return {"status": "ok", "text": handle.read()}


@app.get("/api/app/data-folder")
def get_data_folder():
    """💼 저장 위치·백업의 데이터 폴더 - 실제 경로(시험용 ORNEL_DATA_DIR이면 그 폴더). 화면은 '%LOCALAPPDATA%\\Ornel'만 적어
    두어 어디인지 직접 찾아야 했다(2026-11-23 15차 남김). 스토어판도 같은 진짜 경로다(packaging/README.md - win32App이라 가상화 안 됨)."""
    return {"status": "ok", "path": DATA_DIR}


@app.post("/api/app/data-folder/open")
def open_data_folder(request: Request = None):
    """데이터 폴더를 탐색기로 연다. 앱 화면에서만(다른 프로그램·AI가 사용자 화면에 창을 띄우지 못하게)."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        os.startfile(DATA_DIR)   # noqa: S606 - Windows 전용 앱이고 경로는 우리가 정한 것이다
    except Exception as exc:
        return {"status": "error", "code": "open_failed", "message": str(exc)}
    return {"status": "ok", "opened": DATA_DIR}


@app.post("/api/engine/log/open_folder")
def open_execution_log_folder(request: Request = None):
    """자동 저장 폴더를 탐색기로 연다(없으면 만든다). 앱 화면에서만."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    try:
        os.makedirs(EXECUTION_LOG_DIR, exist_ok=True)
        os.startfile(EXECUTION_LOG_DIR)   # noqa: S606 - Windows 전용 앱이고 경로는 우리가 만든 것이다
    except Exception as exc:
        return {"status": "error", "code": "open_failed", "message": str(exc)}
    return {"status": "ok", "opened": EXECUTION_LOG_DIR}

def _version_error(exc: VersionError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message})


@app.get("/api/engine/versions")
def list_macro_versions(filename: str):
    """이 매크로가 바뀌기 전 모습들. 최신이 위."""
    try:
        name = _saved_macro_filename(filename)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    try:
        from .workflow_versions import MAX_VERSIONS
        return {"filename": name, "versions": workflow_versions.list(name),
                "max": MAX_VERSIONS}
    except VersionError as exc:
        return _version_error(exc)


def _macro_data_from_text(name, text):
    """저장 파일 글 → 매크로 데이터(.ams는 스크립트 읽기, 나머지는 JSON)."""
    text = text.removeprefix("\ufeff")          # 예전에 BOM째 남긴 버전
    if name.lower().endswith(".ams"):
        return script_format.parse_script(text, assets_dir=SCRIPT_ASSETS_DIR)
    return json.loads(text)


@app.get("/api/engine/versions/preview")
def preview_macro_version(filename: str, version_id: str):
    """🕘 이 판으로 되돌리면 지금과 무엇이 달라지는가 - 판마다 '저장 전 · 233줄'만 보여 어느 판이 원래 것인지 모르고
    눌렀다(2026-11-22 처음 쓰는 사람 시험 13차 b). 한 줄 요약(📄 전체 보기와 같은 것)과 달라지는 줄들."""
    try:
        name = _saved_macro_filename(filename)
        old = _macro_data_from_text(name, workflow_versions.read(name, version_id))
    except VersionError as exc:
        return _version_error(exc)
    except Exception as exc:
        return {"status": "error", "message": f"이 버전을 읽지 못했습니다: {exc}"}
    try:
        with open(os.path.join(SAVES_DIR, name), encoding="utf-8-sig") as handle:
            now = _macro_data_from_text(name, handle.read())
    except Exception:
        now = {}
    diff = script_format.diff_states(now, old)
    lines = []
    # 이름만 바꾼 액션은 같은 id다 - diff_states는 이름으로 짝지어 '없어짐 + 되살아남'으로 보였다(2026-11-23 19차 b:
    # '메모장 열기' → '워드패드 열기'). 같은 id끼리 묶어 "이름 'A' → 'B' · 프로그램 … → …"으로 쓴다. diff_states는 AI 저장
    # 허락 창도 쓰므로(.ams는 이름이 식별자) 고치지 않고 여기서만 묶는다.
    revived = list(((diff.get("추가됨") or {}).get("액션")) or [])
    gone = list(((diff.get("삭제됨") or {}).get("액션")) or [])
    now_acts, old_acts = (now.get("actions") or {}), (old.get("actions") or {})
    for aid, was in old_acts.items():
        cur = now_acts.get(aid)
        if not cur or (cur.get("name") or "") == (was.get("name") or ""):
            continue
        if (was.get("name") or "") in revived and (cur.get("name") or "") in gone:
            revived.remove(was.get("name") or "")
            gone.remove(cur.get("name") or "")
            what = script_format._describe_action_change({**cur, "name": ""}, {**was, "name": ""})   # 이름은 앞에서 따로 쓴다
            lines.append(f"✏️ 이름 '{cur.get('name')}' → '{was.get('name')}'" + (f" · {what}" if what else ""))
    for item in (diff.get("바뀜") or {}).get("액션") or []:
        lines.append(f"✏️ {item.get('이름')}: {item.get('무엇')}")
    for kind, names in (diff.get("추가됨") or {}).items():
        lines += [f"➕ 되살아남: {kind} '{n}'" for n in (revived if kind == "액션" else names)]
    for kind, names in (diff.get("삭제됨") or {}).items():
        lines += [f"🗑 없어짐: {kind} '{n}'" for n in (gone if kind == "액션" else names)]
    for kind in ("사이클", "조건"):
        lines += [f"✏️ {kind} '{item.get('이름')}': {item.get('무엇')}" for item in (diff.get("바뀜") or {}).get(kind) or []]
    if diff.get("실행순서") == "바뀜":
        lines.append("🔁 실행 순서·전체 반복이 달라짐")
    lines += [f"⚙️ {label}이(가) 달라짐" for label in diff.get("전역설정") or [] if label != "현재 사이클"]
    return {"status": "ok", "summary": macro_summary(old), "lines": lines[:20], "same": not lines}


class VersionRestoreRequest(BaseModel):
    filename: str
    version_id: str


@app.post("/api/engine/versions/restore")
@_record_review_document_change("restored")
def restore_macro_version(req: VersionRestoreRequest):
    """이전 버전으로 되돌린다.

    **되돌리기 전에 지금 상태를 먼저 버전으로 남긴다.** 복원이 마지막 문이면
    잘못 눌렀을 때 갈 곳이 없어서 아무도 못 누른다. 남겨두면 복원 자체를 다시
    되돌릴 수 있다.

    되돌린 뒤에는 지금 화면에도 반영한다 - 파일만 바뀌고 화면은 옛날 것을 들고
    있으면, 다음 저장에 방금 되돌린 내용이 도로 덮인다."""
    try:
        name = _saved_macro_filename(req.filename)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    path = os.path.join(SAVES_DIR, name)
    try:
        entry = workflow_versions.entry(name, req.version_id)
        text = workflow_versions.read(name, req.version_id)
    except VersionError as exc:
        return _version_error(exc)
    if name.lower().endswith(".ams"):
        # 되돌리기도 다시 저장하는 것이다 - 옛 판이 v1 글이어도 v2 정식 모양으로 쓴다(주석은 옮긴다).
        try:
            text = script_format.canonical_for_storage(text, assets_dir=SCRIPT_ASSETS_DIR)
        except script_format.ScriptParseError:
            # 읽을 수 없는 판은 그대로 둔다 - 아래에서 다시 불러오기가 실패하면 지금 파일로 되돌린다.
            pass
        except script_format.ScriptExportError as exc:
            return {"status": "error", "code": "restore_unwritable",
                    "message": f"복원할 버전을 v2 형식으로 변환하지 못해 되돌리지 않았습니다: {exc}"}

    had_original = os.path.isfile(path)
    if had_original and not name.lower().endswith(".ams"):
        _scenes.note(engine.actions)
        _scenes.remember(DATA_DIR, path)
    original_text = None
    if had_original:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                original_text = handle.read()
        except (OSError, UnicodeDecodeError) as exc:
            return {"status": "error", "code": "restore_source_unreadable",
                    "message": f"현재 매크로를 안전하게 보관할 수 없어 되돌리지 않았습니다: {exc}"}
    before = _capture_snapshot()
    snapshot_version(name, author=edit_author(), note="복원 전")
    try:
        # 장면 연결은 파일 지문으로 묶여 있어 글이 바뀌는 순간 저절로 끊긴다. 여기서 미리 지우면, 아래에서 되돌리기에
        # 실패해 원래 글로 돌아갔을 때도 사진이 사라진다.
        _atomic_write_text(path, text)
    except OSError as exc:
        return {"status": "error", "code": "restore_write_failed",
                "message": f"되돌리지 못했습니다: {exc}"}
    undo_to = before
    if _OPENED_FILE.get("name") == name:
        # 파일을 바꾼 것은 우리다 - 실행 취소로 편집기만 돌아간 뒤 저장할 때 '다른 곳에서 변경됐습니다'로 묻지 않게,
        # 되돌아갈 모습에도 지금 디스크의 지문을 적는다(그 뒤 밖에서 바뀐 것은 여전히 알아챈다).
        _OPENED_FILE["sha"] = _file_sha(path)
        undo_to = dict(before, opened_file=dict(before["opened_file"], sha=_OPENED_FILE["sha"]))

    reloaded = False
    reload_message = "되돌린 매크로를 불러오지 못했습니다."
    if name.lower().endswith(".ams"):
        result = import_script(ScriptImportRequest(filename=name))
        reloaded = isinstance(result, dict) and result.get("status") == "imported"
        if isinstance(result, dict) and result.get("message"):
            reload_message = str(result["message"])
    else:
        try:
            reloaded = bool(engine.load_from_file(path))
        except Exception as exc:
            reload_message = str(exc) or reload_message
            print(f"[Ornel] 되돌린 매크로를 불러오지 못했습니다: {type(exc).__name__}: {exc}")
        if reloaded:
            save_snapshot(undo_to)
    if not reloaded:
        rollback_errors = []
        try:
            if had_original:
                _atomic_write_text(path, original_text)
            elif os.path.exists(path):
                os.remove(path)
        except OSError as exc:
            rollback_errors.append(f"파일 복구 실패: {exc}")
        try:
            _restore_snapshot(before)
        except Exception as exc:
            rollback_errors.append(f"화면 상태 복구 실패: {exc}")
        message = f"버전을 불러오지 못해 현재 매크로로 되돌렸습니다: {reload_message}"
        if rollback_errors:
            message += " (" + "; ".join(rollback_errors) + ")"
        return {"status": "error", "code": "restore_reload_failed", "message": message}
    # 되돌린 파일이 **지금 열린 파일이 된다.** 예전엔 내용만 편집기에 싣고 열린 파일 정보는 그대로라,
    # '보고서'를 연 채 '정산'을 되돌리면 💾 저장이 보고서에 정산 내용을 썼다(같은 파일이면 지문을 안 새로 잡아
    # 거짓 '밖에서 바뀜' 경고가 떴다).
    _remember_opened_file(name)
    _count_opened()
    _drop_failure_of_other_macro()
    if not name.lower().endswith(".ams"):
        # 되돌린 판에서도 녹화가 그대로면 같은 장면을 본다. 저장하지 않고 닫아도 남게 새 지문에 바로 잇는다.
        _scenes.sync_undo(engine.actions)
        _scenes.document(DATA_DIR, path, _file_sha(path), engine.actions, saving=True)
    _mark_ai_change_seen(name)
    add_recent_file(name)
    try:
        engine.mark_saved()
    except Exception:
        pass
    stamp = time.strftime("%m-%d %H:%M", time.localtime(entry.get("at") or time.time()))
    broadcast_status(f"↩ '{name}'을(를) {stamp} 시점으로 복원했습니다.")
    broadcast_state_update()
    return {"status": "restored", "filename": name, "version": entry, "reloaded": reloaded}


@app.get("/api/engine/failure")
def get_last_failure():
    """마지막 실패 요약. 화면을 새로 열어도 방금 왜 멈췄는지 다시 볼 수 있게 한다.

    WebSocket 알림만 있으면 창을 닫았다 열거나 새로고침한 사용자는 실패를 통째로
    놓친다 - 정작 자리를 비웠던 사람이 가장 필요로 하는 정보다."""
    return {"failure": scrub_secrets(getattr(engine, "last_failure", None)) if engine else None}


class FailureOpenRequest(BaseModel):
    what: str = "report"   # "report" = 사람용 HTML, "folder" = 패키지 폴더


@app.post("/api/engine/failure/open")
def open_failure_package(req: FailureOpenRequest):
    """실패 패키지의 사람용 보고서나 폴더를 Windows 기본 연결 프로그램으로 연다.

    특정 브라우저를 강제하지 않는다 - 사용자가 쓰는 기본 브라우저에서 열려야
    Ornel에서 매크로를 고치면서 보고서를 옆에 띄워둘 수 있다."""
    package = (getattr(engine, "last_failure", None) or {}).get("package") or {}
    target = package.get("report" if req.what == "report" else "folder")
    if not target or not os.path.exists(target):
        return {"status": "error", "code": "package_missing",
                "message": "실패 분석 패키지를 찾을 수 없습니다. 폴더가 삭제됐을 수 있습니다."}
    try:
        os.startfile(target)   # noqa: S606 - Windows 전용 앱이고 경로는 우리가 만든 것이다
    except Exception as exc:
        return {"status": "error", "code": "open_failed", "message": str(exc)}
    return {"status": "ok", "opened": target}


@app.post("/api/engine/failure/dismiss")
def dismiss_last_failure():
    """실패 요약만 닫는다. 실행 로그의 해당 기록은 그대로 남는다."""
    if engine is not None:
        engine.last_failure = None
    return {"status": "dismissed"}


@app.post("/api/engine/log/clear")
def clear_execution_log():
    execution_log.clear()
    _mark_execution_log_saved()      # 비운 뒤 다시 500건이 쌓이면 묻는다
    with _DIAGNOSTIC_LOG_LOCK:
        emptied = crash_log.native_path if crash_log is not None and crash_log.clear_native() else None
        for path in _diagnostic_log_paths():
            if path == emptied:
                continue
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
            except OSError as exc:
                print(f"[Ornel] 진단 로그 삭제 실패 ({path}): {exc}")
    return {"status": "cleared"}


class DiagnosticBundleRequest(BaseModel):
    include_macro: bool = False
    include_screenshot: bool = False


def _pick_path(kind, **options):
    """본창(pywebview)의 파일 고르기·저장 창 → 경로, 취소면 None. 창이 없으면(개발 미리보기) 오류."""
    win = globals().get("webview_window")
    if win is None:
        raise RuntimeError("파일을 선택할 창을 열 수 없습니다(RUNNIVE 앱 창에서 눌러 주세요).")
    import webview
    # 🌐 파일 종류·기본 파일 이름은 Windows 창이 그대로 보여 준다 - 화면 언어로(backend/native_text.py).
    if options.get("file_types"):
        options["file_types"] = native_text.tr_types(options["file_types"])
    if options.get("save_filename"):
        options["save_filename"] = native_text.tr(options["save_filename"])
    picked = win.create_file_dialog(webview.SAVE_DIALOG if kind == "save" else webview.OPEN_DIALOG, **options)
    if not picked:
        return None
    return picked[0] if isinstance(picked, (list, tuple)) else picked


class PickFileRequest(BaseModel):
    kind: str = "program"


# 📂 찾아보기가 고르게 하는 파일 종류. 고른 경로만 화면에 돌려준다(파일을 열거나 읽지 않는다).
# 이름에는 글자·숫자·빈칸만 쓴다 - pywebview가 '·' 같은 기호가 든 이름을 'is not a valid file filter'로 거절했다(실측).
_PICK_FILE_TYPES = {
    "program": ("프로그램 (*.exe;*.lnk;*.bat;*.cmd)", "모든 파일 (*.*)"),
}


@app.post("/api/pick/file")
def pick_file(req: PickFileRequest, request: Request = None):
    """📂 찾아보기 - 본창의 파일 고르기 창으로 경로 하나를 고른다(▶️ 프로그램 실행의 '열 경로'). 예전엔 전체 경로를
    손으로 적어야만 했다(2026-11-08 실제 화면). 앱 창에서 누른 것만 받는다 - 남의 웹페이지가 창을 띄우지 못하게."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    types = _PICK_FILE_TYPES.get(req.kind)
    if types is None:
        return {"status": "error", "message": f"알 수 없는 종류입니다: {req.kind}"}
    try:
        path = _pick_path("open", allow_multiple=False, file_types=types)
    except Exception as exc:
        return {"status": "error", "code": "dialog_failed", "message": str(exc)}
    if not path:
        return {"status": "cancelled"}
    return {"status": "ok", "path": str(path)}


@app.post("/api/backup/create")
def backup_create(request: Request = None):
    """💼 전체 백업(3차 점검 A2) - 데이터 폴더를 zip 하나로. 자격증명·AI 연결 토큰·브라우저 로그인·로그는 넣지 않고
    원격 알림 비밀은 비운다(backend/data_backup.py). 저장할 곳은 본창의 저장 창으로 고른다."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    try:
        path = _pick_path("save", save_filename=f"RUNNIVE-백업-{time.strftime('%Y%m%d')}.zip",
                          file_types=("ZIP 파일 (*.zip)",))
    except Exception as exc:
        return {"status": "error", "code": "dialog_failed", "message": str(exc)}
    if not path:
        return {"status": "cancelled"}
    if not str(path).lower().endswith(".zip"):
        path = f"{path}.zip"
    try:
        result = data_backup.build(DATA_DIR, path, app_label=APP_NAME)
    except data_backup.BackupError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}
    except Exception as exc:
        return {"status": "error", "code": "backup_failed", "message": f"백업을 만들지 못했습니다: {exc}"}
    broadcast_status(f"💼 전체 백업을 만들었습니다(파일 {result['files']}개).")
    return {"status": "ok", **result}


@app.post("/api/backup/restore")
def backup_restore(request: Request = None):
    """💼 전체 백업 되살리기. **이미 있는 파일은 덮어쓰지 않는다**(건너뛴 것을 알려 준다)."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    if engine is not None and engine.is_running:
        return {"status": "error", "code": "run_active", "message": "매크로가 실행되는 동안에는 복원할 수 없습니다."}
    try:
        path = _pick_path("open", allow_multiple=False, file_types=("ZIP 파일 (*.zip)", "모든 파일 (*.*)"))
    except Exception as exc:
        return {"status": "error", "code": "dialog_failed", "message": str(exc)}
    if not path:
        return {"status": "cancelled"}
    try:
        # 복원은 앱 설정 파일을 읽어 합친 뒤 다시 쓴다 - 같은 순간의 설정 저장과 섞이지 않게 같은 잠금 안에서(r24).
        with _APP_SETTINGS_LOCK, _NOTIFY_CONFIG_LOCK:
            result = data_backup.restore(path, DATA_DIR, app_defaults=_APP_SETTINGS_DEFAULT)
    except data_backup.BackupError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}
    except Exception as exc:
        return {"status": "error", "code": "restore_failed", "message": f"복원하지 못했습니다: {exc}"}
    if result.get("merged"):
        _apply_app_settings_to_engine(_load_app_settings())      # 합친 녹화 설정이 껐다 켜기 전에도 먹게
        _install_macro_run_defaults()                            # 실행 중 동작 기본값은 백업이 처음 값으로 돌린다
        engine.follow_run_defaults()
    broadcast_status(f"💼 백업에서 파일 {result['restored']}개를 복원했습니다"
                     + (f" (이미 있던 {result['kept_existing']}개는 그대로 둠)" if result["kept_existing"] else ""))
    return {"status": "ok", **result}


def _forget_notify_secrets():
    with _NOTIFY_CONFIG_LOCK:
        cfg = _load_notify_config()
        cfg["discord"].update(enabled=False, webhook_url="")
        cfg["telegram"].update(enabled=False, bot_token="", answer_questions=False)
        _save_notify_config(cfg)
    return "삭제했습니다"


def _remove_all_agent_skills():
    skills = _agent_skills()
    removed = 0
    for workflow_id, per_target in (skills.status().get("installed") or {}).items():
        result = skills.uninstall([workflow_id], list(per_target))
        removed += len(result.get("removed") or [])
    return f"{removed}개"


def _forget_managed_edge_logins():
    """🧹 'Ornel Edge에 로그인해 두기'로 만든 관리형 Edge 프로필(로그인 쿠키·저장된 비밀번호)을 휴지통으로(라운드 12).
    예전 정리는 앱 안 브라우저 로그인만 지워서, 앱을 지운 뒤에도 이 프로필의 사이트 로그인이 데이터 폴더에 남았다.
    지우기는 휴지통으로 - 휴지통을 비우면 완전히 지워진다."""
    if _login_browser_active():
        raise RuntimeError("로그인용 RUNNIVE Edge 창이 열려 있습니다. 열려 있는 창을 닫은 뒤 다시 정리하세요.")
    from .managed_browser import _profile_dir
    path = _profile_dir()
    if not os.path.isdir(path):
        return "남은 로그인이 없습니다"
    MacroEngine._send_to_recycle_bin(path)
    return "휴지통으로 이동했습니다(휴지통을 비우면 완전히 삭제됩니다)"


@app.post("/api/settings/cleanup-before-uninstall")
def cleanup_before_uninstall(request: Request = None):
    """🧹 Ornel을 지우기 전 정리(3차 점검 A4).

    스토어판은 지울 때 앱 코드를 돌리지 않고, 데이터 폴더는 실제 사용자 폴더라 남는다. 그래서 다른 앱(Claude·Codex)
    설정에 넣은 Ornel 항목, AI용 작업 설명서, 연결 토큰, 원격 알림 봇 토큰, 앱 브라우저 로그인이 PC에 그대로 남았다.
    그것들을 한 번에 치운다. **매크로·버전·자격증명이 든 데이터 폴더는 지우지 않는다** - 위치를 알려 주고 사용자가 정한다.
    한 단계가 실패해도 나머지는 끝까지 한다(비상 차단과 같은 원칙)."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    if engine is not None and engine.is_running:
        return {"status": "error", "code": "run_active", "message": "매크로가 실행되는 동안에는 정리할 수 없습니다."}
    steps = []

    def step(what, fn):
        try:
            steps.append({"what": what, "ok": True, "detail": fn() or ""})
        except Exception as exc:
            steps.append({"what": what, "ok": False, "detail": str(exc)})

    step("AI 연결 끊기(연결 토큰 폐기, Claude·Codex 설정의 RUNNIVE 항목 삭제)",
         lambda: f"{agent_connections.disconnect_all().get('count', 0)}개")

    def _turn_off_sign_in_launch():
        # 지운 뒤에도 로그인할 때마다 없는 파일을 켜려 하지 않게 한다(보안 점검 L2).
        result = startup_launch.set_enabled(_APP_ROOT, False)
        if result.get("message"):
            raise RuntimeError(result["message"])
        return "껐습니다"
    step("로그인하면 켜기 끄기", _turn_off_sign_in_launch)
    step("AI용 작업 설명서(SKILL) 휴지통으로", _remove_all_agent_skills)
    step("원격 알림 웹훅 주소·봇 토큰 삭제", _forget_notify_secrets)
    step("앱 브라우저 로그인·사이트 데이터 삭제", lambda: (app_browser.clear_data(), "삭제했습니다")[1])
    step("RUNNIVE Edge 로그인(쿠키·저장된 비밀번호) 휴지통으로", _forget_managed_edge_logins)
    broadcast_status("🧹 삭제하기 전 정리를 마쳤습니다. 남은 데이터 폴더는 직접 정하세요.")
    return {"status": "ok", "steps": steps, "data_dir": DATA_DIR}


class AppNoticeDismissRequest(BaseModel):
    kind: str


@app.post("/api/app/notice/dismiss")
def dismiss_app_notice(req: AppNoticeDismissRequest):
    """🧯 '지난번 제대로 안 닫힘'·📰 '이번에 바뀐 것' 알림을 닫는다(한 번 보면 다시 안 띄운다)."""
    global _WHATS_NEW_PENDING
    if req.kind == "crash" and crash_log is not None:
        crash_log.dismiss_previous()
    elif req.kind == "whats_new":
        _WHATS_NEW_PENDING = []
    else:
        return {"status": "error", "message": f"알 수 없는 알림입니다: {req.kind}"}
    broadcast_state_update()
    return {"status": "ok"}


@app.get("/api/diagnostics/outbound-log")
def get_outbound_log(request: Request, limit: int = 200):
    """📤 밖으로 보낸 기록(4차 점검 A7) - 시각·받는 곳·종류·사진 종류·크기. 내용은 처음부터 남기지 않는다."""
    denied = _not_app_read(request)
    if denied:
        return denied
    return {"entries": outbound_log.recent(max(1, min(int(limit or 200), 1000)))}


_LAST_ERROR_REPORT = {"path": None, "text": ""}
ERROR_REPORT_MAIL_LIMIT = 1500       # mailto 본문이 너무 길면 메일 프로그램이 창을 못 연다


def _support_mail_address():
    """오류 보고를 받을 메일 주소 - SUPPORT_EMAIL, 없으면 메일 주소로 적힌 CONTACT. 없으면 ''."""
    import build_info
    email = str(getattr(build_info, "SUPPORT_EMAIL", "") or "").strip()
    contact = str(getattr(build_info, "CONTACT", "") or "").strip()
    if not email and contact and "://" not in contact:
        email = contact[len("mailto:"):] if contact.startswith("mailto:") else contact
    return email if "@" in email else ""


def _support_contact_url():
    """메일이 아닌 문의 창(웹 주소). 없으면 ''."""
    import build_info
    contact = str(getattr(build_info, "CONTACT", "") or "").strip()
    return contact if "://" in contact else ""


def _mail_app_name():
    """이 PC에서 mailto를 여는 메일 앱 이름(예: Outlook). 정해진 앱이 없으면 '' - 그때 mailto를 열면
    Windows가 '어떤 앱으로 열까요?'를 띄워 사람을 더 헤매게 하므로 메일 단추를 내놓지 않는다."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(512)
        size = ctypes.c_ulong(512)
        # ASSOCF_IS_PROTOCOL, ASSOCSTR_FRIENDLYAPPNAME - 새 Outlook·메일 앱 같은 스토어 앱도 이름이 나온다(실측)
        if ctypes.windll.shlwapi.AssocQueryStringW(0x1000, 4, "mailto", "open", buf, ctypes.byref(size)) == 0:
            return buf.value.strip()
    except Exception:
        pass
    return ""


def _error_report_mail_body(text, file_name, limit=ERROR_REPORT_MAIL_LIMIT):
    """메일 본문 - 보고 글 + '파일을 붙여 주세요'. 길면 가운데(최근 오류)를 줄이고 끝의 '무엇을 하던 중이었는지'는 남긴다."""
    tail = f"\n\n(보고 파일 {file_name}을 붙여 주세요 - 메일 쓰는 칸에서 Ctrl+V)" if file_name else ""
    if len(text) + len(tail) > limit:
        head, sep, ask = text.rpartition("\n\n")
        keep = max(0, limit - len(tail) - len(sep) - len(ask) - 2)
        text = head[:keep].rstrip() + "\n…" + sep + ask
    return text + tail


@app.post("/api/diagnostics/report")
def make_error_report(request: Request):
    """🧯 오류 보고 만들기(4차 점검 F1, 2026-11-28 간단하게). 진단 ZIP(매크로·화면 없이)을 **다운로드 폴더**에 만들고
    **파일 자체를 클립보드에 복사**해 둔다 - 메일 쓰는 칸에서 Ctrl+V 하면 첨부된다. 폴더·메일 창은 여기서 열지 않는다:
    화면의 안내 창이 [📧 메일 쓰기]·[📂 파일 보기]로 연다(/api/diagnostics/report/open). 예전에는 폴더와 메일 창이 한꺼번에
    튀어나와 앱의 안내가 그 뒤에 가렸고, 파일을 다시 찾아 첨부해야 했다.
    **보내는 것은 사용자가 직접** - RUNNIVE는 아무것도 밖으로 보내지 않는다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    import platform
    from . import file_clipboard
    text = (crash_log.report_text(system=f"{platform.system()} {platform.release()} {platform.version()}")
            if crash_log is not None else f"RUNNIVE {_app_version()} 오류 보고")
    path, where = None, ""
    try:
        bundle = diagnostics.build_diagnostic_bundle(
            engine=engine, execution_log=list(execution_log), data_dir=DATA_DIR,
            persistent_log_paths=_diagnostic_log_paths(), include_macro=False, include_screenshot=False,
            scrub=scrub_secrets)
        path, where = diagnostics.write_error_report_file(bundle, data_dir=DATA_DIR)
    except Exception as exc:
        print(f"[Ornel] 오류 보고용 진단 파일 실패: {exc}")
    copied = False
    if path:
        try:
            copied = file_clipboard.copy_files([path])
        except Exception:
            copied = False
    _LAST_ERROR_REPORT.update(path=path, text=text)
    email = _support_mail_address()
    return {"status": "ok", "path": path, "file_name": os.path.basename(path) if path else "",
            "where": where, "copied": copied, "text": text,
            "mail_to": email, "mail_app": _mail_app_name() if email else "",
            "contact_url": "" if email else _support_contact_url()}


class ErrorReportOpenRequest(BaseModel):
    target: str     # mail | folder | contact


@app.post("/api/diagnostics/report/open")
def open_error_report(req: ErrorReportOpenRequest, request: Request):
    """🧯 오류 보고 안내 창의 단추. **방금 만든** 보고 파일만 다룬다(화면이 경로를 주지 않는다)."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    import subprocess
    import urllib.parse
    path, text = _LAST_ERROR_REPORT.get("path"), _LAST_ERROR_REPORT.get("text") or ""
    target = str(req.target or "")
    try:
        if target == "folder":
            if not path or not os.path.isfile(path):
                return {"status": "error", "code": "no_report", "message": "보고 파일이 없습니다. 오류 보고를 다시 만들어 주세요."}
            # 파일을 골라 둔 채로 연다 - 폴더 안에서 다시 찾지 않아도 된다.
            subprocess.Popen(f'explorer.exe /select,"{os.path.abspath(path)}"')
            return {"status": "ok"}
        if target == "mail":
            email = _support_mail_address()
            if not email:
                return {"status": "error", "code": "no_mail", "message": "보고를 받을 메일 주소가 정해져 있지 않습니다."}
            subject = urllib.parse.quote(f"RUNNIVE {_app_version()} 오류 보고")
            body = urllib.parse.quote(_error_report_mail_body(text, os.path.basename(path) if path else ""))
            os.startfile(f"mailto:{email}?subject={subject}&body={body}")
            return {"status": "ok"}
        if target == "contact":
            url = _support_contact_url()
            if not url:
                return {"status": "error", "code": "no_contact", "message": "문의 창 주소가 정해져 있지 않습니다."}
            # 문의 창(채팅 등)에는 글을 붙여 넣는다 - 이때는 보고 글을 복사해 둔다(파일은 [📂 파일 보기]로).
            MacroEngine._set_clipboard_text(_error_report_mail_body(text, os.path.basename(path) if path else ""),
                                            private=True)
            os.startfile(url)
            return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "code": "open_failed", "message": f"열지 못했습니다: {exc}"}
    return {"status": "error", "code": "bad_target", "message": "알 수 없는 버튼입니다."}


@app.post("/api/diagnostics/download")
def download_diagnostics(req: DiagnosticBundleRequest, save_dialog: bool = False):
    """Create a support ZIP. Macro state and screen pixels are explicit opt-ins."""
    try:
        bundle = diagnostics.build_diagnostic_bundle(
            engine=engine,
            execution_log=list(execution_log),
            data_dir=DATA_DIR,
            persistent_log_paths=_diagnostic_log_paths(),
            include_macro=req.include_macro,
            include_screenshot=req.include_screenshot,
            scrub=scrub_secrets,
        )
    except Exception as exc:
        print(f"[Ornel] 진단 파일 생성 실패: {type(exc).__name__}: {exc}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": f"진단 파일을 만들지 못했습니다: {exc}"})

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    filename = f"RUNNIVE-diagnostics-{timestamp}.zip"     # 저장 창에 보이는 이름 - 화면 글은 RUNNIVE
    if save_dialog:
        saved = _save_bytes_via_dialog(bundle, filename, ("ZIP 파일 (*.zip)",))
        if saved["status"] == "saved":
            broadcast_status("문제 보고용 진단 파일을 저장했습니다.")
        return saved
    broadcast_status("문제 보고용 진단 파일을 만들었습니다.")
    return Response(
        content=bundle,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )

@app.get("/api/engine/recent")
def get_recent():
    """최근에 연 것 먼저, 그 뒤에 saves 폴더의 나머지 매크로.

    예전에는 최근 목록만 돌려줬다. 그러면 **AI가 만든 매크로는 목록에 아예 안 뜬다** -
    사용자가 한 번도 연 적이 없으니까. "AI한테 만들라고 했는데 불러오기에 없다"가 된다.
    그리고 지워진 파일이 목록에 남아 있으면 눌렀을 때 실패하므로 함께 걸러낸다."""
    존재 = set(_list_macro_files())
    최근 = [f for f in get_recent_files() if f in 존재]
    나머지 = [f for f in _list_macro_files() if f not in set(최근)]
    # ✅ 실제로 돌려 본 기록이 있는 파일만 라벨을 준다. 사람이 만든 매크로는 아직 기록하지 않으므로(사람 ▶ 실행은
    # 결과 조건을 보지 않는다) '확인 전'을 전부 붙이면 목록이 회색 딱지로 뒤덮일 뿐 아무것도 알려 주지 않는다.
    verification = {}
    for name in 최근 + 나머지:
        state = _saved_verification(name)
        if state and state.get("state") != "unverified":
            verification[name] = state
    return {"recent_files": 최근 + 나머지, "recent_count": len(최근), "verification": verification}


# 📄 '전체 보기' 줄마다 한 줄 요약 - 작업이 무엇을 하는지 보려면 하나씩 열어야 했다(2026-11-22 처음 쓰는 사람 시험 13차 b).
# 파일을 바꾼 시각·크기가 같으면 다시 읽지 않는다.
_MACRO_SUMMARY_CACHE = {}
_SUMMARY_STEPS = 4


def macro_summary(data):
    """저장된 매크로 내용으로 한 줄 요약: '평일 07:50 · 메모장 열기 → 출근 적기 → 출근 알림'. 실행 흐름 순서로 줄 이름을 앞에서
    몇 개(이름이 없으면 종류), 정한 시각을 기다리면 그 시각을 앞에, 시각 없이 무한 반복이면 뒤에 붙인다."""
    if not isinstance(data, dict):
        return ""
    conditions = data.get("conditions") or []
    actions = data.get("actions") or {}
    cycles = data.get("cycles") or []
    seq = data.get("global_sequence") or [{"type": "cycle", "cycle_index": c.get("cycle_index")}
                                          for c in (data.get("global_cycles") or []) if isinstance(c, dict)]
    head = ""
    slot = _quick_schedule_slot(seq, conditions)
    if slot is not None:
        cond = conditions[seq[slot].get("condition_index")]
        when = weekday_label(cond.get("weekdays")) if cond.get("weekdays") else "매일"
        head = f"{when} {str(cond.get('scheduled_time') or '')[:5]}"
    names = []
    for item in seq:
        if not isinstance(item, dict) or item.get("is_background") or item.get("type") != "cycle":
            continue
        ci = item.get("cycle_index")
        if not isinstance(ci, int) or not 0 <= ci < len(cycles):
            continue
        for step in cycles[ci].get("actions") or []:
            if isinstance(step, dict) and step.get("var_edit_name") and step.get("enabled") is not False \
                    and step.get("type") == "variable_edit":
                names.append(f"변수 '{step['var_edit_name']}' 변경")
                continue
            if isinstance(step, dict) and step.get("type") == "trigger" and step.get("enabled") is not False:
                # 조건 대기만 있는 매크로에 '없습니다'라고 했다(2026-12-31).
                at = step.get("cond_index")
                cond = conditions[at] if type(at) is int and 0 <= at < len(conditions) else None
                names.append(f"조건 '{(cond or {}).get('name') or '이름 없음'}' 대기")
                continue
            aid = step if isinstance(step, str) else (step or {}).get("action_id")
            action = actions.get(aid) if aid else None
            if not action or (isinstance(step, dict) and step.get("enabled") is False):
                continue
            names.append(str(action.get("name") or ACTION_TYPE_WORDS.get(action.get("type"), action.get("type") or "동작")))
    body = " → ".join(names[:_SUMMARY_STEPS]) + (f" 외 {len(names) - _SUMMARY_STEPS}개" if len(names) > _SUMMARY_STEPS else "")
    tail = "중지할 때까지 반복" if data.get("global_loop_mode") == "infinite" and not head else ""
    return " · ".join(p for p in (head, body or "추가한 액션이 없습니다", tail) if p)


ACTION_TYPE_WORDS = {"single": "좌클릭", "right_click": "우클릭", "key_down": "키보드", "paste": "텍스트 붙여넣기", "notify": "알림 전송",
                     "launch": "프로그램 실행", "run_command": "명령 실행", "file_op": "파일·폴더 작업", "browser": "웹페이지 조작", "find_click": "화면 인식 클릭",
                     "screenshot": "화면 저장", "window_ctl": "창 크기·위치 조절", "record": "화면 녹화", "drag": "드래그", "scroll": "스크롤"}


@app.get("/api/engine/recent/summaries")
def recent_summaries():
    """저장된 매크로마다 한 줄 요약(📄 전체 보기). 읽지 못한 파일은 빈 글 - 목록은 그대로 보인다."""
    out = {}
    for name in _list_macro_files():
        path = os.path.join(SAVES_DIR, name)
        try:
            stat = os.stat(path)
        except OSError:
            continue
        key = (stat.st_mtime_ns, stat.st_size)
        cached = _MACRO_SUMMARY_CACHE.get(name)
        if cached and cached[0] == key:
            out[name] = cached[1]
            continue
        try:
            text = macro_summary(agent_runtime.describe_run_target(name, engine).get("data")) if agent_runtime else ""
        except Exception:
            text = ""
        _MACRO_SUMMARY_CACHE[name] = (key, text)
        out[name] = text
    return {"summaries": out}

# --- 작업 중인 매크로 자동 저장 (크래시 복구용) ---
#
# 이것은 "사용자가 지금 만들고 있는 매크로 데이터" 백업이다. 실행 도중 프로세스가 죽거나 창을
# 잘못 닫으면 몇 시간치 작업이 그냥 사라지던 문제(ROADMAP P2)를 막는다.
# (소스 코드 쪽 백업이던 auto_backup.py는 2026-09-06에 지웠다 - git이 같은 일을 더 잘한다.
#  이 자동 저장은 git이 대신할 수 없는 것이라 그대로 둔다.)
#
# 동작: 60초마다 저장 안 한 변경이 있으면 이 파일에 덤프한다. **정상 종료 시에는 지운다**
# (main_app.py의 on_closing). 그래서 앱을 켰을 때 이 파일이 남아 있다 = 지난번이 비정상
# 종료였다는 뜻이고, 그때만 복구를 제안한다.
AUTOSAVE_PATH = os.path.join(SAVES_DIR, '_autosave.json')

# 매크로가 바뀌기 직전 모습을 보관한다(backend/workflow_versions.py).
workflow_versions = VersionStore(os.path.join(DATA_DIR, 'versions'))

# 연결된 AI가 실패를 읽고 수정안을 내는 자리(backend/agent_repair.py).
# 적용은 여기서 하지 않는다 - 사람이 앱 화면에서 누른다.
agent_repair = RepairStore(os.path.join(DATA_DIR, 'Failures'))

# 비밀번호·API 키. 매크로에는 이름만 들어가고 값은 여기에만 있다(backend/credentials.py).
credentials = CredentialStore(os.path.join(DATA_DIR, 'credentials.json'))


def known_secret_names():
    """구성 점검용: 🔐 자격증명에 등록된 **이름**만(값은 풀지 않는다). 읽지 못하면 None -
    점검이 있는지 없는지 추측하지 않게 한다."""
    try:
        return credentials.names()
    except Exception:
        return None


def locked_secret_names():
    """구성 점검용: 이름은 있는데 **이 PC에서 풀 수 없는** 자격증명(다른 PC·계정에서 저장). 모르면 빈 목록."""
    try:
        return credentials.locked_names()
    except Exception:
        return []


def usable_secret_names():
    """꾸러미 가져오기처럼 '이 PC에서 쓸 수 있나'를 묻는 곳: 풀 수 없는 이름은 없는 것과 같다."""
    names = known_secret_names()
    if names is None:
        return None
    locked = set(locked_secret_names())
    return [name for name in names if name not in locked]


def scrub_secrets(value):
    """자격증명 값이 섞여 나가는 것을 마지막으로 한 번 더 막는다.

    참조(${비밀:이름})만 쓰면 애초에 샐 일이 없다. 이 함수가 잡는 것은 사용자가
    실수로 값을 매크로에 직접 적었거나, 녹화한 키 입력에 섞인 경우다.

    자격증명 파일이 깨진 경우는 CredentialStore.scrub이 안에서 처리한다(마지막으로
    알던 값들로라도 가린다). 여기 try는 그 뒤의 마지막 그물일 뿐이다 - 거르기가
    터져서 로그가 아예 안 남는 것도 그것대로 문제라서 삼킨다."""
    try:
        value = credentials.scrub(value)
    except Exception:
        pass
    # 지금 실행 중인 매크로의 **비밀 입력** 값(4.0b). 보관함에 없는 값이라 위에서 안 걸린다.
    # 짧은 값(인증번호 4자리 등)도 가리되, 너무 짧으면(3자 이하) 평범한 글자를 망가뜨리므로 뺀다.
    try:
        from .credentials import _scrub_value
        run_secrets = []
        for holder in (engine, getattr(agent_runtime, "_active_engine", None)):
            if holder is not None and hasattr(holder, "run_secret_values"):
                run_secrets.extend(s for s in holder.run_secret_values() if len(s) >= 4)
        if agent_runtime is not None and hasattr(agent_runtime, "active_secret_values"):
            run_secrets.extend(s for s in agent_runtime.active_secret_values() if len(s) >= 4)
        if run_secrets:
            value = _scrub_value(value, sorted(set(run_secrets), key=len, reverse=True))
    except Exception:
        pass
    return value


def scrub_outgoing(value):
    """AI 회사·메신저·꾸러미처럼 **이 PC 밖으로 나가는 글**의 가리기. 보관함 파일이 있는데 읽지 못하면 CredentialError -
    부르는 쪽은 보내지 않고 이유를 알린다. 로그는 scrub_secrets를 쓴다(기록이 끊기면 안 된다)."""
    gap = credentials.scrub_gap()
    if gap:
        raise CredentialError("credentials_unreadable", gap)
    return scrub_secrets(value)


def edit_author() -> str:
    """이 변경을 누가 했는지. 버전 목록에서 "내가 고친 것"과 "AI가 고친 것"을
    구분하려면 필요하다 - 되돌릴지 말지의 판단이 대개 여기서 갈린다."""
    connection = _agent_connection_context.get()
    if not connection or connection == "local":
        return "사용자"
    return f"AI ({connection})"


def snapshot_version(filename: str, *, author: str = "사용자", note: str = ""):
    """덮어쓰기 **직전**에 부른다. 실패해도 저장은 계속된다.

    버전을 못 남기는 것보다 사용자가 방금 한 편집을 잃는 것이 훨씬 나쁘다.
    그래서 여기서 나는 오류는 삼키고 콘솔에만 남긴다."""
    if not filename:
        return None
    try:
        return workflow_versions.snapshot(
            filename, path=os.path.join(SAVES_DIR, filename), author=author, note=note)
    except Exception as exc:
        print(f"[Ornel] 버전 기록 실패 ({filename}): {type(exc).__name__}: {exc}")
        return None
AUTOSAVE_INTERVAL_SEC = 60
# 자동 저장이 실패 중인지. 상태가 바뀔 때만 알리려고 둔다(1분마다 같은 경고를 도배하지 않게).
_autosave_failed = False

def write_autosave():
    """지금 상태를 자동 저장 파일에 쓴다. 저장 안 한 변경이 없으면 아무것도 안 한다."""
    global _autosave_failed
    global _LAST_AUTOSAVE_FP
    try:
        if not engine:
            return False
        fingerprint = engine.macro_fingerprint()
        if not _dirty_from(fingerprint):
            return False
        # 직전 자동 저장과 같으면 다시 쓰지 않는다(4차 점검 G4) - 기준이 '마지막 파일 저장'이라 바뀐 게 없어도
        # 1분마다 매크로 전체를 들여쓰기 JSON + fsync로 다시 써서, 5,000단계를 8시간 두면 하루 수 GB를 썼다.
        if fingerprint is not None and fingerprint == _LAST_AUTOSAVE_FP and os.path.exists(AUTOSAVE_PATH):
            return False
        data = dict(engine.macro_data_dict())
        # 어느 파일의 언제 내용인지 함께 적는다(3차 점검 D8). 없으면 복구가 그 뒤의 저장·AI 변경보다 옛 내용을
        # 내밀어도 사용자가 알 수 없다. 엔진이 읽을 때는 모르는 맨 위 칸이라 무시된다.
        data[AUTOSAVE_META_KEY] = {"file": _OPENED_FILE.get("name"), "file_sha": _OPENED_FILE.get("sha"),
                                   "saved_at": time.time()}
        _atomic_write_json(AUTOSAVE_PATH, data, default=str)
        _scenes.autosave(DATA_DIR, _file_sha(AUTOSAVE_PATH), data["actions"], _file_sha(_previous_autosave_path()))
        _LAST_AUTOSAVE_FP = fingerprint
        if _autosave_failed:
            _autosave_failed = False
            broadcast_status("자동 저장이 다시 정상 동작합니다.")
        return True
    except Exception as e:
        # 콘솔에만 적으면 패키징된 앱에서는 아무 데도 안 남는다. 디스크가 찼거나 권한이
        # 막힌 경우 자동 저장은 계속 실패하는데, 사용자는 보호받고 있다고 믿는다 -
        # 비정상 종료 때 잃는 것이 바로 그 믿음이다. 그래서 화면에도 알린다.
        # 1분마다 도배하지 않도록 상태가 바뀔 때만 알린다.
        print(f"[Ornel] 자동 저장 실패: {e}")
        if not _autosave_failed:
            _autosave_failed = True
            broadcast_status(f"⚠️ 자동 저장에 실패하고 있습니다 ({type(e).__name__}) — "
                             f"지금 '💾 매크로 저장'으로 직접 저장해두세요.")
        return False

AUTOSAVE_META_KEY = "_autosave"
_LAST_AUTOSAVE_FP = None


def clear_autosave():
    """정상 종료/복구 완료 시 호출. 남아 있으면 다음 실행 때 크래시로 오해한다."""
    global _LAST_AUTOSAVE_FP
    _LAST_AUTOSAVE_FP = None
    try:
        if os.path.exists(AUTOSAVE_PATH):
            os.remove(AUTOSAVE_PATH)
    except Exception as e:
        print(f"[Ornel] 자동 저장본 삭제 실패: {e}")

def _previous_autosave_path():
    """지난번 실행이 남긴 자동 저장본을 앱이 켜질 때 옮겨 두는 곳. 복구 창은 이것만 다룬다.

    예전엔 복구 창도 이번 실행의 자동 저장도 같은 파일을 썼다(2026-11-08 실제 화면). 그래서 '나중에'를 고른 뒤
    무엇이든 고치면 1분 안에 이번 내용이 지난번 백업을 덮었고, 저장하거나 앱을 정상으로 끄면 지웠다 - 도움말은
    '나중에'를 고르면 백업본을 그대로 두고 다음에 켤 때 다시 묻는다고 약속한다. 앱 안에서 화면만 다시 읽어도
    지금 실행의 자동 저장본을 '비정상 종료로 남은 것'이라며 복구하자고 했다."""
    return os.path.join(os.path.dirname(AUTOSAVE_PATH), "_autosave_previous.json")


def _set_aside_previous_autosave():
    """앱이 켜질 때 한 번: 남아 있는 자동 저장본(= 지난번이 정상으로 닫히지 않았다)을 옆으로 옮긴다.
    되살릴 것이 없는 빈 새 매크로면 그냥 치우고, 이미 '나중에'로 남겨 둔 것이 있으면 그것은 휴지통으로 보낸 뒤 바꾼다
    (더 새 비정상 종료의 내용이 앞선다 - 옛것도 휴지통에서 되살릴 수 있다)."""
    global _LAST_AUTOSAVE_FP
    if not os.path.exists(AUTOSAVE_PATH):
        return
    previous = _previous_autosave_path()
    try:
        with open(AUTOSAVE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        meta = data.get(AUTOSAVE_META_KEY) if isinstance(data.get(AUTOSAVE_META_KEY), dict) else {}
        source = meta.get("file") if isinstance(meta.get("file"), str) else None
        empty = _autosave_has_nothing(data, source)
    except Exception:
        empty = False                     # 못 읽는 것도 복구 창에서 '읽을 수 없다'고 알릴 수 있게 옮긴다
    try:
        if empty:
            os.remove(AUTOSAVE_PATH)
        else:
            if os.path.exists(previous):
                MacroEngine._send_to_recycle_bin(previous)
            os.replace(AUTOSAVE_PATH, previous)
        _LAST_AUTOSAVE_FP = None
    except Exception as e:
        print(f"[Ornel] 지난 자동 저장본을 이동하지 못했습니다: {e}")


def _autosave_loop():
    import time as _time
    while True:
        _time.sleep(AUTOSAVE_INTERVAL_SEC)
        write_autosave()

def _autosave_has_nothing(data, source):
    """저장한 적 없는 새 매크로가 비어 있는 채였나(액션·조건·변수 없음, 사이클에 단계 없음). 그러면 되살릴 것이 없다 -
    예전엔 '새 매크로'만 눌러 둔 채 꺼져도 다음에 켤 때 '액션 0개'를 복구할지 물었다(2026-11-07 실제 화면).
    저장된 매크로에서 액션을 다 지운 것은 진짜 변경이라 여전히 묻는다(source가 있다)."""
    if source:
        return False
    if data.get("actions") or data.get("conditions") or data.get("variables") or data.get("global_monitors"):
        return False
    return not any(isinstance(c, dict) and c.get("actions") for c in data.get("cycles") or [])


@app.get("/api/macro/autosave_status")
def autosave_status():
    """앱 시작 시 프론트가 한 번 물어본다. found=True면 지난번이 비정상 종료였다는 뜻."""
    path = _previous_autosave_path()
    if not os.path.exists(path):
        return {"found": False}
    try:
        stat = os.stat(path)
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        meta = data.get(AUTOSAVE_META_KEY) if isinstance(data.get(AUTOSAVE_META_KEY), dict) else {}
        source = meta.get("file") if isinstance(meta.get("file"), str) else None
        newer = False
        if source:
            try:
                current = _file_sha(os.path.join(SAVES_DIR, _saved_macro_filename(source)))
            except ValueError:
                current = None
            # 자동 저장한 뒤에 그 파일이 다시 저장됐거나 AI가 바꿨다 - 복구하면 그 내용보다 옛것이 열린다.
            newer = bool(current and meta.get("file_sha") and current != meta.get("file_sha"))
        if _autosave_has_nothing(data, source):
            os.remove(path)
            return {"found": False}
        return {
            "found": True,
            "timestamp": meta.get("saved_at") or stat.st_mtime,
            "cycle_count": len(data.get("cycles", [])),
            "action_count": len(data.get("actions", {})),
            "file": source,
            "file_changed_after": newer,
        }
    except Exception as e:
        return {"found": False, "message": f"자동 저장본을 읽을 수 없습니다: {e}"}

def _autosave_source(path):
    """자동 저장본이 고치던 .json 파일과 그때 디스크의 지문. 저장한 적 없거나 장면을 잇지 않는 .ams면 (None, None)."""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            meta = json.load(f).get(AUTOSAVE_META_KEY) or {}
        name = _saved_macro_filename(meta["file"])
        return (None, None) if name.lower().endswith(".ams") else (os.path.join(SAVES_DIR, name), meta.get("file_sha"))
    except Exception:
        return None, None


@app.post("/api/macro/autosave_recover")
@_record_review_document_change("recovered")
def autosave_recover():
    path = _previous_autosave_path()
    if not os.path.exists(path):
        return {"status": "error", "message": "복구할 자동 저장본이 없습니다."}
    before = _capture_snapshot()
    sha = _file_sha(path)
    source = _autosave_source(path)
    try:
        loaded = engine.load_from_file(path)
    except Exception as e:
        print(f"[Ornel] 자동 저장본 복구 실패: {type(e).__name__}: {e}")
        return {"status": "error", "message": f"자동 저장본을 불러오지 못했습니다: {e}"}
    if loaded:
        save_snapshot(before)
        _remember_opened_file(None)       # 아직 어느 파일도 아니다 - 앞에 열려 있던 매크로 이름으로 저장·실행되지 않게
        engine.last_failure = None
        _count_opened()                   # 되살린 매크로를 연 것 - 내용이 있으면 홈 '액션 추가'를 접는다
        # 자동 저장본에는 장면 사진 연결이 없다. 장면 목록에 따로 적어 둔 그때의 연결을 다시 잇는다 -
        # 안 그러면 되살린 뒤 같은 이름으로 저장할 때 디스크의 연결까지 지워진다.
        _scenes.recover(DATA_DIR, sha, engine.actions, *source)
        # 복구된 내용은 "아직 어느 파일에도 저장되지 않은" 상태다. load_from_file이 방금
        # 저장됨으로 표시해버렸으니 되돌려서, 사용자가 진짜 파일로 저장하도록 유도한다.
        engine._saved_fingerprint = None
        try:
            os.remove(path)               # 되살렸다 - 이제 화면의 내용이고, 이번 실행의 자동 저장이 지킨다
        except OSError:
            pass
        broadcast_status("자동 저장본을 복구했습니다. 원하는 이름으로 저장하세요.")
        broadcast_state_update()
        return {"status": "recovered"}
    return {"status": "error", "message": "자동 저장본을 불러오지 못했습니다."}

@app.post("/api/macro/autosave_discard")
def autosave_discard():
    try:
        os.remove(_previous_autosave_path())
    except FileNotFoundError:
        pass
    except OSError as e:
        return {"status": "error", "message": f"자동 저장본을 삭제하지 못했습니다: {e}"}
    return {"status": "discarded"}

# --- 앱 전역 설정 (설정 창) ---
#
# 매크로 데이터가 아니라 "이 앱을 어떻게 쓸지"에 해당하는 값들. 그래서 매크로 저장 파일이
# 아니라 여기에 따로 둔다 - 남의 매크로를 열었다고 내 UI 구성이 바뀌면 안 되기 때문이다.
# (notify_config.json과 같은 이유·같은 패턴. 자격 증명은 그쪽에 계속 둔다.)
#
# 녹화 옵션이 여기 들어온 덕에 부수 효과가 하나 있다: 예전엔 엔진 속성으로만 살아서
# 앱을 껐다 켜면 매번 초기화됐는데, 이제 유지된다.
APP_SETTINGS_PATH = os.path.join(SAVES_DIR, 'app_settings.json')

# 선택 기능은 전부 **기본 꺼짐**이다(`제품_개선_로드맵.md` §1).
#
# 이유: 처음 켠 사람이 봐야 하는 것은 "이 프로그램으로 무엇을 하는가"이지 "이 많은 게 다
# 뭔가"가 아니다. 켜지지 않은 기능은 화면에 흔적도 남기지 않고, 필요한 사람이 설정에서
# 찾아 켜면 그때 나타난다.
#
# 여기 없는 것 = 항상 보이는 것이고, 그건 의도다. 녹화·저장·실행·반복과 리허설·단계별
# 실행은 우리가 다른 이유(로드맵 §1.4)라 숨기지 않는다.
#
# **토글 상한은 12개다**(로드맵 §1.2). 넘어가면 "숨길 게 많다"가 아니라 "기능이 너무
# 많다"는 신호로 읽고, 토글을 늘리는 대신 기능을 줄이거나 기본 동작으로 흡수한다.
_APP_SETTINGS_DEFAULT = {
    # -- 편집 방식 (고급 모드는 끌 수 없다. 그것마저 끄면 편집할 방법이 사라진다) --
    "show_block_mode": False,
    "show_script_mode": False,
    # ▶ 간단 모드 - 홈의 한 목록(구조 B)이 같은 일을 해서 기본으로 숨긴다(2026-11-17 사용자 결정). 마지막으로 간단 모드를 쓰던
    # 사람은 켜진 것으로 본다(_load_app_settings) - 켰는데 그 모드가 사라져 있으면 안 된다.
    "show_simple_mode": False,
    # -- 선택 기능 --
    # 창 바인딩(상대 좌표). 끄면 사이클 속성에서 그 칸이 사라지고 새로 켤 수 없게 된다.
    # **이미 상대 좌표로 저장된 액션의 실행 동작은 바꾸지 않는다** - 원점을 무시하고 절대
    # 좌표로 쓰면 화면 왼쪽 위를 클릭하는, 그 기능이 애초에 막으려던 사고가 난다.
    "enable_window_binding": False,
    "enable_variables": False,      # 변수 탭 전체
    "enable_schedule": False,       # 조건 종류 중 ⏰ 시간(예약)
    "enable_background_input": False,  # 액션 편집의 입력 방식(활성/배경) 선택
    "enable_remote_notify": False,  # Discord/Telegram 알림
    "enable_signal": False,         # ▶️ 프로그램 실행 액션 + 📨 프로그램 신호 조건
    # -- 녹화 옵션 (기능 토글이 아니라 취향. 엔진의 record_* 속성으로 반영된다) --
    "record_countdown_sec": 3,
    "record_capture_key_up": False,
    "record_capture_mouse_move": False,
    "record_click_snaps": True,     # 👁 누른 자리 그림을 남겨 재생 때 확인(4차 점검 D8)
    # -- 화면 --
    "hide_first_run_guide": False,  # 홈 탭 "처음이신가요?" 안내의 "다시 보지 않기"
    # -- 리허설 (기능 토글이 아니라 안전 수준 선택이라 토글 상한에 세지 않는다) --
    # 🪟 앱 안 브라우저의 웹 단계를 리허설에서 어디까지 실제로 할지. 기본은 사이트에 아무것도
    # 보내지 않는 "read_only"다(backend/app_browser.READ_ONLY_OPS).
    "rehearsal_browser_mode": "read_only",
    # 관리형 Edge·디버깅 브라우저 방식의 웹 단계도 리허설에서는 🌐 Ornel 브라우저로 대신 해 볼지.
    # 끄면 예전처럼 그 단계를 건너뛴다(macro_core._rehearsal_web_plan).
    "rehearsal_web_in_app": True,
    # 🪟 앱 브라우저를 Ornel 안에 붙여 쓸지(embedded), 별도 창으로 쓸지(window). 패널의 버튼으로 바꾼다.
    "app_browser_mode": "embedded",
    # 🌐 브라우저 패널 ⋮ 메뉴의 선택들.
    "app_browser_links_here": True,    # 새 창 링크도 이 브라우저에서 열기
    "app_browser_keep_cookies": True,  # 로그인 유지(끄면 Ornel을 끌 때 쿠키를 지운다)
    "app_browser_prewarm": False,      # Ornel 켤 때 브라우저를 뒤에서 미리 켜 두기(켜는 5~6초를 없앤다)
    # 🌐 RUNNIVE 브라우저 쓰기. 끄면 그 브라우저(=127.0.0.1의 조종 통로)를 아예 열지 않는다 - 공용 PC에서 다른 Windows
    # 계정이 그 통로로 로그인된 사이트를 쓰지 못하게(2026-11-29 보안 점검 3번, backend/app_browser.py AppBrowser.enabled).
    "app_browser_enabled": True,
    # -- 단축키 (앱 전체) --
    # F10 말고 하나 더 쓸 정지 키(예: ctrl+alt+q). 노트북은 F10이 음량·밝기 키라 Fn 없이 안 먹는다. 비우면 F10만.
    "extra_stop_hotkey": "",
    # F9·Pause 말고 하나 더 쓸 시작·일시정지 키(2026-12-05). 노트북은 Pause 키가 없는 것이 많다. 비우면 F9·Pause만.
    "extra_start_hotkey": "",
    "extra_pause_hotkey": "",
    # F9로 매크로 시작하기. 엑셀의 F9(다시 계산)처럼 다른 프로그램의 F9와 겹치면 끈다(▶ 버튼은 그대로).
    "f9_starts": True,
    # F9를 어디서 받나: "anywhere"(어디서나, 기본) / "ornel_front"(Ornel 창이 맨 앞일 때만). 끄기·켜기 토글이 아니라 범위라 상한에 세지 않는다.
    "f9_scope": "anywhere",
    # -- AI (기능 토글이 아니라 안전 수준 선택이라 토글 상한에 세지 않는다) --
    # AI가 저장된 매크로를 만들거나 고칠 때: "approve" = 내가 앱에서 보고 허락해야 저장(직접 승인, 기본),
    # "auto" = 바로 저장(오토). 바꾸는 길은 앱 창 전용 /api/settings/agent-write-mode 하나뿐이다(AI가 못 바꾼다).
    "agent_write_mode": "approve",
    # 🧰 연결된 AI에게 보일 도구: "core"(핵심 13개, 기본) / "full"(녹화·브라우저 추적·지표 등 전부). 4차 점검 E1.
    # 연결 도구(agent_cli, ORNEL_MCP_PROFILE=auto)가 켜질 때 이 파일을 직접 읽는다 - 앱 창 전용으로만 바꾼다.
    "agent_tool_profile": "core",
    # 👁 연결된 AI가 영역 없이 화면을 볼 때: "front" = 맨 앞 창만(기본, 4차 점검 B2) / "all" = 모든 모니터. 앱 창에서만 바꾼다.
    "agent_observe_scope": "front",
    # 마지막으로 쓴 편집 방식(간단·고급·블록·스크립트) - 다음에 켤 때 그대로 연다(2026-11-07 사용자 요청). 화면 취향이라
    # 토글 상한에 세지 않는다. 블록·스크립트를 설정에서 껐으면 고급으로 연다(화면이 판단한다).
    "ui_mode": "advanced",
    # 🌙 화면 밝기(2026-11-22, 출시_전_할일 1-2): light(기본) / dark / system(Windows 설정 따르기). 화면 취향이라 토글 상한에 세지 않는다.
    "theme": "light",
    # 🌐 화면 언어(2026-11-24): auto(기본 - Windows 언어를 따름) / ko / en. 화면 취향이라 토글 상한에 세지 않는다(backend/ui_language.py).
    "ui_language": "auto",
    # 💾 실행 로그가 500건을 넘으면 자동 저장(2026-11-07). 기능 토글이 아니라 기록 취향이라 토글 상한에 세지 않는다.
    "auto_save_execution_log": False,
    # 왼쪽 메뉴 '세부 편집' 묶음(액션·사이클·조건·전체 실행 관리·실행 지도)을 펼쳐 둘지 - 구조 B 3단계(2026-11-17).
    # 화면 취향이라 토글 상한에 세지 않는다. 그 안의 탭으로 가면(목록 줄 누르기 등) 화면이 저절로 펼친다.
    "timeline_labels": False,
    "timeline_editor": False,
    "timeline_height": 36,
    "detail_nav_open": False,
    # 예전부터 쓰던 사람에게 '탭을 세부 편집 안으로 옮겼다'를 한 번 알리고 한 번 펼쳐 줬는지(새로 쓰는 사람은 알리지 않고 표시만).
    "detail_nav_intro_done": False,
    # 내용이 있는 매크로에서도 홈의 '액션 추가' 단추들을 펼쳐 둘지. 빈 매크로는 늘 펼친다(만들 것이 그것뿐이라).
    "home_add_open": False,
    # ⌨ 매크로 단축키 {"ctrl+alt+1": "상용구1.ams"} - 누르면 그 파일을 사본 엔진으로 바로 돌린다(4차 점검 D4). 앱 창에서만 바꾼다.
    "macro_hotkeys": {},
    # 🆕 '실행 중 동작' 모든 매크로 기본값(학교 규칙). 비어 있으면 처음 값. 칸은 macro_core.RUN_BEHAVIOR_KEYS.
    # 매크로마다 다르게 한 칸은 매크로 파일의 run_overrides. 앱 창에서만 바꾼다(AI가 '잡으면 멈추기'를 모두 끄지 못하게).
    "macro_run_defaults": {},
    # ⏰ 로그인 뒤 다시 켜 둘 예약 매크로 파일 이름(비우면 끔). 앱 창에서만 바꾼다 - _schedule_resume_after_launch.
    "schedule_resume": "",
    # 🧮 매크로가 실행 중에 AI(연결된 AI 앱·창 없이 묻는 Claude Code·Codex)에게 묻는 횟수 상한 - 실행 한 번에·하루에
    # (backend/ai_call_budget.py, 2026-11-24). 닿으면 멈춰서 사람에게 'N번 더/멈추기'를 묻는다. 앱 창에서만 바꾼다(AI가 제 상한을 못 올리게).
    "ai_calls_per_run": 20,
    "ai_calls_per_day": 100,
    # 🔑 이 PC의 명령줄 열쇠(agent_token - Ornel.exe --agent·같은 계정의 프로그램이 파일에서 읽어 쓰는 열쇠, 2026-12-01 보안 검토).
    # 예전엔 이 열쇠가 화면 보기 허락도, 🛑 전부 끊기도 건너뛰었다. 이제 화면 보기는 처음 볼 때 묻고(허락하면 켜짐),
    # 전부 끊기는 이 열쇠를 잠근다(앱 창에서 다시 열 때까지 401·403). 둘 다 앱 창에서만 바꾼다.
    "local_key_capture": False,
    "local_key_locked": False,
}

# /api/settings/app(일반 설정 저장)으로는 바꿀 수 없는 칸 - 앱 창 전용 경로만 바꾼다(AI가 못 바꾸게).
# AppSettingsRequest에 일부러 없다(tests/test_first_run_guide_setting.py가 이 목록만 예외로 둔다).
_DESKTOP_ONLY_APP_SETTINGS = frozenset({"agent_write_mode", "macro_hotkeys", "schedule_resume", "macro_run_defaults",
                                        "agent_tool_profile", "agent_observe_scope", "ai_calls_per_run", "ai_calls_per_day",
                                        "local_key_capture", "local_key_locked"})


# 앱 설정 파일을 읽고-고치고-쓰는 모든 길이 함께 쓰는 잠금(r24, 2026-11-28). 예전엔 잠금이 없어 ⚙️ 설정 저장과 🎹 단축키
# 저장이 동시에 오면 한쪽이 사라졌다(실측 100번 중 46번). 게다가 Windows에서는 다른 스레드가 파일을 갈아끼우는 순간 읽으면
# PermissionError가 나는데, 그때 기본값을 돌려받은 쪽이 저장하면 **사용자 설정 전체가 기본값으로 덮였다**.
# 고치는 곳은 `with _APP_SETTINGS_LOCK:` 안에서 _load_app_settings() → 고치기 → _save_app_settings.
# tests/test_settings_lost_update.py가 잠금 밖에서 쓰는 새 자리를 잡는다.
class _HeldLock:
    """다시 들어갈 수 있는 잠금 + '지금 이 스레드가 잡고 있나'(r24). 잡은 채 읽으면 읽고-고치고-쓰는 중이라는 뜻이라,
    파일이 잠겨 못 읽을 때 기본값 대신 오류를 올린다(기본값을 저장해 사용자 설정을 지우지 않게)."""

    def __init__(self):
        self._lock = threading.RLock()
        self._local = threading.local()

    def __enter__(self):
        self._lock.acquire()
        self._local.depth = getattr(self._local, "depth", 0) + 1
        return self

    def __exit__(self, *exc):
        self._local.depth -= 1
        self._lock.release()
        return False

    def held(self):
        return getattr(self._local, "depth", 0) > 0


_APP_SETTINGS_LOCK = _HeldLock()


def _read_json_retrying(path):
    """JSON 파일을 읽는다. 없으면 None. 백신·검색 색인·다른 프로그램이 잠깐 잡고 있으면(PermissionError) 조금 있다
    다시 읽고, 끝내 못 읽으면 그 오류를 올린다(부르는 쪽이 '못 읽음'과 '없음'을 구별하게)."""
    for delay in (0.05, 0.1, 0.2, 0.4, None):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except PermissionError:
            if delay is None:
                raise
            time.sleep(delay)


def _load_app_settings(*, strict=None):
    """항상 기본값과 병합해 돌려준다(구버전 파일·손으로 고치다 깨진 파일 대비).

    strict=True면 파일이 있는데 **잠겨서** 못 읽을 때 기본값 대신 PermissionError를 올린다 - 읽고-고치고-쓰는 곳이
    기본값을 받아 저장하면 사용자 설정 전체가 기본값으로 덮인다(r24). 깨진 파일은 예전처럼 기본값이다.
    strict를 주지 않으면 '_APP_SETTINGS_LOCK을 잡은 채 읽는가'로 정한다(잡았으면 고치려고 읽는 것)."""
    if strict is None:
        strict = _APP_SETTINGS_LOCK.held()
    cfg = copy.deepcopy(_APP_SETTINGS_DEFAULT)
    try:
        with _APP_SETTINGS_LOCK:
            saved = _read_json_retrying(APP_SETTINGS_PATH)
    except PermissionError:
        if strict:
            raise
        return cfg
    except Exception:
        return cfg
    if saved is None:
        return cfg
    if isinstance(saved, dict):
        for k in _APP_SETTINGS_DEFAULT:
            if k in saved:
                cfg[k] = saved[k]
        # 간단 모드를 기본으로 숨기기 전부터 간단 모드로 쓰던 사람은 그대로 보인다(한 번 저장하면 그 값을 따른다).
        if "show_simple_mode" not in saved and saved.get("ui_mode") == "simple":
            cfg["show_simple_mode"] = True
    return cfg

def _save_app_settings(cfg):
    with _APP_SETTINGS_LOCK:
        _atomic_write_json(APP_SETTINGS_PATH, cfg, indent=2)

def _apply_app_settings_to_engine(cfg):
    """녹화 옵션은 엔진이 실제로 읽는 속성이라 반영해줘야 한다."""
    _log_auto_save[0] = cfg.get("auto_save_execution_log") is True       # 엔진이 없어도(켜는 중) 실행 로그는 쌓인다
    # RUNNIVE 브라우저 끄기도 엔진과 상관없이 먼저 - 켜는 중(엔진 전)에 미리 켜기가 창을 띄우지 않게(보안 점검 3번).
    browser_on = cfg.get("app_browser_enabled") is not False
    if app_browser.enabled and not browser_on:
        try:
            app_browser.close(clear_session=False)     # 켜져 있던 창(=조종 통로)을 바로 닫는다
        except Exception as exc:
            print(f"[Ornel] RUNNIVE 브라우저 닫기 실패: {exc}")
    app_browser.enabled = browser_on
    if not engine:
        return
    engine.record_countdown_sec = max(0, min(10, int(cfg.get("record_countdown_sec", 3))))
    engine.record_capture_key_up = bool(cfg.get("record_capture_key_up", False))
    engine.record_capture_mouse_move = bool(cfg.get("record_capture_mouse_move", False))
    engine.record_click_snaps = cfg.get("record_click_snaps") is not False
    engine.rehearsal_browser_mode = _rehearsal_browser_mode(cfg)
    # 꺼 두면 리허설에서 다른 방식의 웹 단계를 RUNNIVE 브라우저로 대신 해 보는 것도 하지 않는다(예전처럼 건너뛴다).
    engine.rehearsal_web_in_app = cfg.get("rehearsal_web_in_app") is not False and browser_on
    _register_extra_stop_hotkey(cfg.get("extra_stop_hotkey") or None)
    for _kind in ("start", "pause"):
        _register_extra_hotkey(_kind, cfg.get(f"extra_{_kind}_hotkey") or None)
    if not SAFE_MODE:
        _register_macro_hotkeys(cfg.get("macro_hotkeys") or {})
    if cfg.get("app_browser_mode") in ("embedded", "window"):
        try:
            app_browser.set_mode(cfg["app_browser_mode"])   # 켜 두지는 않는다 - 방식만 기억해 둔다
        except Exception:
            pass
    app_browser.keep_cookies = cfg.get("app_browser_keep_cookies") is not False
    links_here = cfg.get("app_browser_links_here") is not False
    if links_here != app_browser.links_here:
        app_browser.set_links_here(links_here)


def _prewarm_app_browser():
    """"Ornel 켤 때 미리 켜 두기". 본창이 생긴 **뒤에** 켠다 - 먼저 켜면 끼울 곳이 없어 브라우저가
    별도 창으로 튀어나온다. 창으로 쓰는 방식이면 미리 켜지 않는다(사용자 눈앞에 창이 뜬다)."""
    deadline = time.time() + 90
    while time.time() < deadline:
        if _main_window_hwnd():
            break
        time.sleep(0.5)
    else:
        return
    if app_browser.status().get("mode") != "embedded" or not app_browser.enabled:
        return
    try:
        app_browser.open()
    except Exception as exc:
        print(f"[Ornel] 앱 브라우저 미리 켜기 실패: {exc}")


def _rehearsal_browser_mode(cfg=None):
    mode = (cfg if cfg is not None else _load_app_settings()).get("rehearsal_browser_mode")
    return mode if mode in REHEARSAL_MODES else "read_only"

def _cycles_using_window_binding():
    """창 바인딩을 켜둔 사이클 이름 목록. 기능을 끄려 할 때 "이미 쓰는 게 있다"를 알려주는 데 쓴다."""
    out = []
    for i, cyc in enumerate(getattr(engine, "cycles", [])):
        if (cyc.get("window_binding") or {}).get("enabled"):
            out.append(cyc.get("name") or f"사이클 {i + 1}")
    return out

@app.get("/api/settings/app")
def get_app_settings():
    cfg = _load_app_settings()
    # 🌐 영어 화면이 다 옮겨지기 전에는 언어 고르는 칸을 숨긴다(심사관·처음 쓰는 사람이 반쪽 영어를 누르지 않게).
    return {"settings": cfg, "cycles_using_window_binding": _cycles_using_window_binding(),
            "ui_language_choosable": ui_language.AUTO_ENGLISH_READY}

class AppSettingsRequest(BaseModel):
    show_block_mode: Optional[bool] = None
    show_simple_mode: Optional[bool] = None
    show_script_mode: Optional[bool] = None
    enable_window_binding: Optional[bool] = None
    enable_variables: Optional[bool] = None
    enable_schedule: Optional[bool] = None
    enable_background_input: Optional[bool] = None
    enable_remote_notify: Optional[bool] = None
    enable_signal: Optional[bool] = None
    record_countdown_sec: Optional[int] = None
    record_capture_key_up: Optional[bool] = None
    record_capture_mouse_move: Optional[bool] = None
    record_click_snaps: Optional[bool] = None
    hide_first_run_guide: Optional[bool] = None
    rehearsal_browser_mode: Optional[str] = None
    rehearsal_web_in_app: Optional[bool] = None
    app_browser_mode: Optional[str] = None
    app_browser_links_here: Optional[bool] = None
    app_browser_keep_cookies: Optional[bool] = None
    app_browser_prewarm: Optional[bool] = None
    app_browser_enabled: Optional[bool] = None
    extra_stop_hotkey: Optional[str] = None
    extra_start_hotkey: Optional[str] = None
    extra_pause_hotkey: Optional[str] = None
    f9_starts: Optional[bool] = None
    f9_scope: Optional[str] = None
    auto_save_execution_log: Optional[bool] = None
    ui_mode: Optional[str] = None
    timeline_height: Optional[int] = None
    timeline_labels: Optional[bool] = None
    timeline_editor: Optional[bool] = None
    detail_nav_open: Optional[bool] = None
    detail_nav_intro_done: Optional[bool] = None
    home_add_open: Optional[bool] = None
    theme: Optional[str] = None
    ui_language: Optional[str] = None


UI_MODES = ("simple", "advanced", "block", "script")
THEMES = ("light", "dark", "system")
_RESERVED_HOTKEYS = {"f7", "f8", "f9", "f10", "pause", "escape", "esc"}
_HOTKEY_MODIFIERS = {"ctrl", "alt", "shift", "windows", "win", "left windows", "right windows"}


def _stop_keys_text():
    """사람에게 알리는 정지 키 - 'F10' 또는 'F10 또는 ctrl+alt+q'(⚙️ 설정의 정지 키 하나 더). 설정을 못 읽으면 F10만."""
    try:
        extra = str(_load_app_settings().get("extra_stop_hotkey") or "").strip()
    except Exception:
        extra = ""
    return f"F10 또는 {extra}" if extra else "F10"


def _check_extra_stop_hotkey(value, label="정지 키"):
    """(정리한 값, 문제). 빈 값은 '안 씀'. 단독 글자 키는 평소 타자에 걸려 받지 않는다. label은 알림에 쓰는 이름('시작 키' 등)."""
    text = " ".join(str(value or "").lower().split()).replace(" + ", "+")
    if not text:
        return "", None
    parts = [p.strip() for p in text.split("+") if p.strip()]
    if text in _RESERVED_HOTKEYS:
        return None, f"'{text}'은(는) 이미 RUNNIVE 단축키입니다."
    is_function = len(parts) == 1 and parts[0].startswith("f") and parts[0][1:].isdigit()
    if not is_function and not (len(parts) >= 2 and any(p in _HOTKEY_MODIFIERS for p in parts[:-1])
                                and parts[-1].removeprefix("left ").removeprefix("right ") not in _HOTKEY_MODIFIERS):
        return None, f"{label}는 ctrl·alt·shift를 섞은 조합(예: ctrl+alt+q)이나 F11·F12 같은 기능 키로 정해 주세요."
    try:
        import keyboard
        keyboard.parse_hotkey(text)
    except Exception:
        return None, f"'{text}'은(는) 알 수 없는 키 이름입니다. 예: ctrl+alt+q"
    return text, None


def _same_hotkey(a, b):
    """두 조합이 **같은 키**인가 - 'ctrl+alt+q'와 'alt+ctrl+q', 'control+alt+q'는 글자는 달라도 같은 키다(r21).
    예전엔 글자로만 견줘, 같은 키에 매크로 여럿이 걸리거나 정지 키와 매크로 시작 키가 한 번에 눌렸다."""
    if not a or not b:
        return False
    if a == b:
        return True
    try:
        import keyboard
        def key_of(text):
            return tuple(frozenset(frozenset(part) for part in step) for step in keyboard.parse_hotkey(text))
        return key_of(a) == key_of(b)
    except Exception:
        return False


def _hotkey_contains(big, small):
    """big을 누르면 small도 눌린 것인가 - small의 키가 모두 big 안에 있다(같은 키 포함). 모르는 이름이면 False.
    정지 키는 다른 조합키가 더 눌려 있어도 멈춘다(input_watch.RawStopKeys - 정지는 약하게 만들지 않는다). 그래서
    'shift+f10'·(정지 키가 ctrl+alt+q일 때) 'ctrl+alt+shift+q'를 매크로 키로 받으면 누를 때마다 정지만 일어났다(r17~21 재검토)."""
    if not big or not small:
        return False
    try:
        import keyboard
        def parts(text):
            steps = keyboard.parse_hotkey(text)
            return frozenset(frozenset(part) for part in steps[0]) if len(steps) == 1 else None
        b, s = parts(big), parts(small)
        return bool(b is not None and s is not None and s <= b)
    except Exception:
        return False


def _hotkey_taken_by(combo, cfg, *, except_macro=None, check_stop=True, except_kind=None):
    """combo와 같은 키를 이미 쓰는 곳의 설명(없으면 None) - 정지 키(F10·정지 키 하나 더)·다른 매크로의 단축키.

    check_stop: 매크로 키를 정할 때 - 정지 키가 들어 있는 조합도 막는다(누르면 정지가 먼저 먹는다).
    check_stop=False: 정지 키를 정할 때 - 그 정지 키가 들어 있는 매크로 키가 있으면 막는다(같은 까닭).
    except_kind: 시작·일시정지 키 하나 더를 정할 때 자기 칸은 견주지 않는다."""
    stop = cfg.get("extra_stop_hotkey") or ""
    if check_stop:
        if _same_hotkey(combo, stop):
            return f"'{combo}'은(는) '정지 키 하나 더'({stop})와 같은 키입니다."
        for stop_key, label in (("f10", "정지 키 F10"), (stop, f"'정지 키 하나 더'({stop})")):
            if _hotkey_contains(combo, stop_key):
                return f"'{combo}'에는 {label}가 들어 있어, 누르면 매크로 대신 정지가 일어납니다."
    for kind in ("start", "pause"):
        other = cfg.get(f"extra_{kind}_hotkey") or ""
        if kind == except_kind or not other:
            continue
        if _same_hotkey(combo, other):
            return f"'{combo}'은(는) '{EXTRA_HOTKEY_LABELS[kind]}'({other})와 같은 키입니다."
        if not check_stop and _hotkey_contains(other, combo):
            return f"'{EXTRA_HOTKEY_LABELS[kind]}'({other})에 '{combo}'가 들어 있어, 그 키를 누르면 정지가 일어납니다."
    for other, macro in dict(cfg.get("macro_hotkeys") or {}).items():
        if macro == except_macro:
            continue
        if _same_hotkey(combo, other):
            return f"'{combo}'은(는) 이미 '{macro}'의 단축키({other})와 같은 키입니다."
        if not check_stop and _hotkey_contains(other, combo):
            return f"'{macro}'의 단축키({other})에 '{combo}'가 들어 있어, 그 매크로 키를 누르면 정지가 일어납니다."
    return None


@app.post("/api/settings/app")
def set_app_settings(req: AppSettingsRequest):
    if req.rehearsal_browser_mode is not None and req.rehearsal_browser_mode not in REHEARSAL_MODES:
        return {"status": "error",
                "message": f"알 수 없는 리허설 방식입니다: {req.rehearsal_browser_mode}"}
    if req.app_browser_mode is not None and req.app_browser_mode not in ("embedded", "window"):
        return {"status": "error",
                "message": f"알 수 없는 앱 브라우저 방식입니다: {req.app_browser_mode}"}
    if req.f9_scope is not None and req.f9_scope not in ("anywhere", "ornel_front"):
        return {"status": "error", "message": f"알 수 없는 F9 범위입니다: {req.f9_scope}"}
    if req.ui_mode is not None and req.ui_mode not in UI_MODES:
        return {"status": "error", "message": f"알 수 없는 편집 방식입니다: {req.ui_mode}"}
    if req.theme is not None and req.theme not in THEMES:
        return {"status": "error", "message": f"알 수 없는 화면 모드입니다: {req.theme}"}
    if req.ui_language is not None and req.ui_language not in ui_language.CHOICES:
        return {"status": "error", "message": f"알 수 없는 화면 언어입니다: {req.ui_language}"}
    extras = {}
    for kind, label in EXTRA_HOTKEY_LABELS.items():
        value = getattr(req, f"extra_{kind}_hotkey", None)
        if value is None:
            continue
        normalized, problem = _check_extra_stop_hotkey(value, label.replace(" 하나 더", ""))
        if problem:
            # 화면은 저장할 때마다 세 칸을 모두 보낸다. 규칙이 엄격해지기 전에 받은 키는 바꾸지 않았으면 그대로 둔다.
            if value == str(_load_app_settings().get(f"extra_{kind}_hotkey") or ""):
                continue
            return {"status": "error", "message": problem}
        setattr(req, f"extra_{kind}_hotkey", normalized)
        extras[kind] = normalized
    # 읽고-고치고-쓰기는 한 잠금 안에서(r24) - 같은 순간의 🎹 단축키·로그인 뒤 예약 저장을 덮어 지우지 않는다.
    with _APP_SETTINGS_LOCK:
        try:
            cfg = _load_app_settings()
        except PermissionError:
            return {"status": "error", "message": "앱 설정 파일을 읽지 못했습니다(다른 프로그램이 잡고 있음). 잠시 뒤 다시 하세요."}
        # 매크로 단축키·다른 '하나 더' 키와 같은 키면 받지 않는다 - 한 번 누르면 두 일이 함께 일어난다(r21).
        # 바뀐 칸만 본다 - 예전에 받은 키는 그때 검사했다. 견줄 때는 이번에 함께 바뀌는 칸까지 넣은 설정으로 본다.
        merged = dict(cfg, **{f"extra_{k}_hotkey": v for k, v in extras.items()})
        for kind, combo in extras.items():
            if not combo or combo == (cfg.get(f"extra_{kind}_hotkey") or ""):
                continue
            taken = _hotkey_taken_by(combo, merged, check_stop=(kind != "stop"), except_kind=kind)
            if taken:
                tail = f" {EXTRA_HOTKEY_LABELS[kind].replace(' 하나 더', '')}는 다른 키로 정해 주세요."
                return {"status": "error", "message": taken + tail}
        for k in _APP_SETTINGS_DEFAULT:
            v = getattr(req, k, None)
            if v is not None:
                cfg[k] = v
        cfg["record_countdown_sec"] = max(0, min(10, int(cfg.get("record_countdown_sec", 3))))
        try:
            _save_app_settings(cfg)
        except Exception as e:
            print(f"[Ornel] 앱 설정 저장 실패: {e}")
            return {"status": "error", "message": "앱 설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다."}
    _apply_app_settings_to_engine(cfg)
    broadcast_state_update()
    return {"status": "ok", "settings": cfg,
            "cycles_using_window_binding": _cycles_using_window_binding()}

# --- 원격 알림 설정 (Discord / Telegram) ---

# 자격 증명은 매크로 저장 파일과 물리적으로 분리된 이 파일에만 산다. engine은 이 값을 속성으로
# 아예 들고 있지 않으므로 save_to_file/스크립트 익스포트에 새어나갈 경로가 없다 (backend/notifier.py
# 첫 주석 참고). 이 디렉터리를 훑어서 목록을 만드는 파일 피커는 지금 이 앱에 없고(불러오기는
# recent_files.json 명시 목록으로만 동작한다) 그래서 이 파일이 "매크로 불러오기"에 뜰 일도 없다 -
# 나중에 디렉터리 스캔형 피커를 추가한다면 이 파일과 script_assets/, recent_files.json을 반드시
# 목록에서 빼야 한다.
NOTIFY_CONFIG_PATH = os.path.join(SAVES_DIR, 'notify_config.json')

_NOTIFY_CONFIG_DEFAULT = {
    "discord": {"enabled": False, "webhook_url": ""},
    # answer_questions: 📱 사람에게 묻는 판단 질문을 이 채팅에도 보내고 버튼 답을 받는다(backend/remote_answer.py).
    "telegram": {"enabled": False, "bot_token": "", "chat_id": "", "answer_questions": False},
    "stall_watch": {"enabled": False, "var_name": "", "timeout_minutes": 30, "direction": "any"},
    # 알림에 화면 사진을 붙일지. 새로 켜는 사람은 **꺼짐**이 기본이다 - 붙이면 보내는 순간의 모든 모니터가
    # 텔레그램·디스코드(해외 서버)에 남는다(고객 관리 화면·메신저 포함, 4차 점검 A7). 예전에 저장한 값은 그대로.
    "include_screenshot": False,
    # 사진 범위(4차 점검 A7): focus = 실패한 단계가 검색 영역·연결된 창(모르면 마우스가 있는 모니터 한 대), all = 모든 모니터.
    "screenshot_scope": "focus",
    # 사진에서 늘 검게 칠할 프로그램(실행 파일 이름)과 영역(화면 좌표 [왼, 위, 오른, 아래]).
    "screenshot_hide_programs": [],
    "screenshot_masks": [],
    # 실제 실행이 실패로 멈추면 켜 둔 채널로 알린다(밤새 돌리다 멈춘 것을 아침까지 모르지 않게).
    "notify_on_failure": True,
}

# 알림 설정도 앱 설정과 같은 까닭으로 잠금 하나를 함께 쓴다(r24). 갈아끼우는 순간 읽어 기본값(가릴 곳 없음·사진 범위 기본)을
# 받은 쪽이 저장하면 사진 가림 설정이 사라지고, AI 요청이 가릴 곳을 빼도 '넓히기'로 보이지 않았다.
_NOTIFY_CONFIG_LOCK = _HeldLock()


def _load_notify_config(*, strict=None):
    """항상 기본값과 병합해서 돌려준다 - 구버전이 쓴 파일이나 손으로 고치다 깨진 파일이
    호출부에서 KeyError를 내지 않게. strict=True면 잠겨서 못 읽을 때 기본값 대신 PermissionError(r24).
    평문을 잠가 다시 쓰는 일까지 잠금 안에서 한다 - 읽은 뒤 다른 저장이 끼어들면 옛 내용으로 덮는다."""
    if strict is None:
        strict = _NOTIFY_CONFIG_LOCK.held()     # 잠금을 잡은 채 읽으면 고치려고 읽는 것
    with _NOTIFY_CONFIG_LOCK:
        return _load_notify_config_locked(strict)


def _load_notify_config_locked(strict):
    cfg = copy.deepcopy(_NOTIFY_CONFIG_DEFAULT)
    try:
        with _NOTIFY_CONFIG_LOCK:
            saved = _read_json_retrying(NOTIFY_CONFIG_PATH)
    except PermissionError:
        if strict:
            raise
        return cfg
    except Exception:
        return cfg
    if not isinstance(saved, dict):
        return cfg
    for key, default_val in _NOTIFY_CONFIG_DEFAULT.items():
        if key not in saved:
            continue
        if isinstance(default_val, dict) and isinstance(saved[key], dict):
            cfg[key].update(saved[key])
        elif not isinstance(default_val, dict):
            cfg[key] = saved[key]
    plain_on_disk = False
    from .credentials import _unprotect
    for section, field in _NOTIFY_SECRET_FIELDS:
        block = cfg.get(section)
        if not isinstance(block, dict):
            continue
        locked = block.pop(field + "_protected", None)
        if locked:
            value = _unprotect(str(locked))
            block[field] = value or ""
            if value is None:
                # 다른 PC·계정에서 잠근 값이다 - 이 PC에서는 다시 넣어야 한다.
                block[field + "_unreadable"] = True
        elif block.get(field):
            plain_on_disk = True
    if plain_on_disk:
        # 예전 판이 평문으로 저장한 파일 - 읽은 김에 잠가 다시 쓴다(지우기 전 정리를 안 해도 평문이 오래 남지 않게).
        try:
            _save_notify_config(cfg)
        except Exception as exc:
            print(f"[Ornel] 원격 알림 설정을 잠가 다시 사용하지 못했습니다: {exc}")
    return cfg


# 원격 알림의 비밀(웹훅 주소·봇 토큰)은 파일에 **잠가서**(DPAPI, 이 Windows 계정만 풂) 쓴다(3차 점검 A4).
# 예전엔 평문이라 앱을 지운 뒤에도, 데이터 폴더를 복사해 간 사람에게도 그대로 보였다.
_NOTIFY_SECRET_FIELDS = (("discord", "webhook_url"), ("telegram", "bot_token"))


def _save_notify_config(cfg):
    from .credentials import _protect
    stored = copy.deepcopy(cfg)
    for section, field in _NOTIFY_SECRET_FIELDS:
        block = stored.get(section)
        if not isinstance(block, dict):
            continue
        block.pop(field + "_unreadable", None)
        value = str(block.get(field) or "")
        if value:
            locked = _protect(value)
            if locked:            # DPAPI를 못 쓰는 환경이면 예전처럼 둔다(저장 자체를 막지 않는다)
                block[field] = ""
                block[field + "_protected"] = locked
    with _NOTIFY_CONFIG_LOCK:
        _atomic_write_json(NOTIFY_CONFIG_PATH, stored, indent=2)

class NotifyConfigRequest(BaseModel):
    discord: Optional[Dict[str, Any]] = None
    telegram: Optional[Dict[str, Any]] = None
    stall_watch: Optional[Dict[str, Any]] = None
    include_screenshot: Optional[bool] = None
    screenshot_scope: Optional[str] = None
    screenshot_hide_programs: Optional[List[str]] = None
    screenshot_masks: Optional[List[List[int]]] = None
    notify_on_failure: Optional[bool] = None


_BAD_NAME_CHARS = set(chr(c) for c in (92, 47, 58, 42, 63, 34, 60, 62, 124))   # 파일 이름에 못 쓰는 글자


def _clean_hide_programs(names):
    cleaned = []
    for name in names or []:
        name = os.path.basename(str(name or "").strip().strip('"'))
        if name and not name.lower().endswith(".exe"):
            name += ".exe"
        if 4 < len(name) <= 80 and not (_BAD_NAME_CHARS & set(name)) \
                and name.lower() not in [n.lower() for n in cleaned]:
            cleaned.append(name)
    return cleaned[:30]


def _clean_masks(masks):
    cleaned = []
    for rect in masks or []:
        try:
            left, top, right, bottom = (int(v) for v in rect)
        except (TypeError, ValueError):
            continue
        if right > left and bottom > top:
            cleaned.append([left, top, right, bottom])
    return cleaned[:30]

def _secret_hint(value):
    text = str(value or "")
    return ("●●●●" + text[-4:]) if len(text) > 8 else ("●●●●" if text else "")


@app.get("/api/notify/config")
def get_notify_config():
    """알림 설정. **웹훅 주소와 봇 토큰은 돌려주지 않는다**(있는지와 끝 네 글자만) - 아는 사람은 누구나 그 채널에
    글을 쓰고 Ornel인 척할 수 있는 값이다. 화면은 새로 입력했을 때만 바꾼다(비워 두면 그대로)."""
    cfg = copy.deepcopy(_load_notify_config())
    discord, telegram = cfg["discord"], cfg["telegram"]
    url, token = discord.get("webhook_url") or "", telegram.get("bot_token") or ""
    discord.update(webhook_url="", webhook_set=bool(url), webhook_hint=_secret_hint(url))
    telegram.update(bot_token="", bot_token_set=bool(token), bot_token_hint=_secret_hint(token))
    return cfg

@app.post("/api/notify/config")
def set_notify_config(req: NotifyConfigRequest, request: Request):
    with _NOTIFY_CONFIG_LOCK:
        cfg = _load_notify_config()

        # 각 섹션은 "합친 뒤에 검사"한다. 순서를 뒤집으면 {"discord": {"enabled": true}}처럼 URL을
        # 뺀 부분 수정이 저장돼 있던 웹훅을 빈 문자열로 덮어쓰고, 그 빈 값 때문에 검사에도 걸린다.
        if req.discord is not None:
            merged = dict(cfg["discord"])
            merged.update(req.discord)
            merged["webhook_url"] = (merged.get("webhook_url") or "").strip()
            # 알림에는 화면 스크린샷이 딸려 나간다. 오타난 URL로 사용자 화면이 통째로 날아가는 걸
            # 막는 건 저장 시점 검사뿐이다 (보낼 때도 notifier가 한 번 더 확인한다).
            if merged.get("enabled") and not notifier.DISCORD_WEBHOOK_RE.match(merged["webhook_url"]):
                return {"status": "error",
                        "message": "Discord 웹훅 URL이 올바르지 않습니다. "
                                   "https://discord.com/api/webhooks/... 형태여야 합니다."}
            if merged["webhook_url"] != (cfg["discord"].get("webhook_url") or ""):
                # 알림이 **어디로** 가는지는 사용자만 바꾼다 - 실패 알림엔 화면 사진이 붙는다. 다른 프로그램이나 AI가
                # 조용히 자기 웹훅으로 돌리지 못하게 앱 화면에서만.
                blocked = _not_desktop_window(request)
                if blocked:
                    return blocked
            cfg["discord"] = merged
        if req.telegram is not None:
            merged = dict(cfg["telegram"])
            merged.update(req.telegram)
            merged["bot_token"] = (merged.get("bot_token") or "").strip()
            merged["chat_id"] = str(merged.get("chat_id") or "").strip()
            if merged.get("enabled") and not (merged["bot_token"] and merged["chat_id"]):
                return {"status": "error", "message": "Telegram은 봇 토큰과 chat id가 모두 필요합니다."}
            merged["answer_questions"] = bool(merged.get("answer_questions"))
            if merged["answer_questions"] and merged["chat_id"].startswith("-"):
                return {"status": "error",
                        "message": "밖에서 답하기는 봇과의 1:1 대화에서만 됩니다. chat id가 -로 시작하면 단체방이라 "
                                   "방 안 누구나 답할 수 있어 차단했습니다. 봇과 1:1 대화의 chat id를 입력해 주세요."}
            old = cfg["telegram"]
            moved = merged["bot_token"] != (old.get("bot_token") or "") or merged["chat_id"] != (old.get("chat_id") or "")
            if moved or (merged["answer_questions"] and not old.get("answer_questions")):
                # 알림·질문이 가는 곳을 바꾸거나 밖에서 답하기를 켜는 것은 사용자만 한다 - 연결된 AI가 자기 채팅으로 돌려
                # 화면 사진을 받거나 질문에 답하지 못하게.
                blocked = _not_desktop_window(request)
                if blocked:
                    return blocked
            cfg["telegram"] = merged
        if req.stall_watch is not None:
            merged = {**cfg["stall_watch"], **req.stall_watch}
            if merged.get("enabled"):       # 이름이 없거나 시간이 0이면 엔진은 아무 알림도 보내지 않는다
                if not str(merged.get("var_name") or "").strip():
                    return {"status": "error", "message": "변수 정체 감시를 사용하려면 감시할 변수 이름을 입력하세요."}
                if not (_is_nonnegative_finite_number(minutes := merged.get("timeout_minutes")) and float(minutes) > 0):
                    return {"status": "error", "message": "변수 정체 감시의 시간은 0보다 큰 숫자(분)로 입력하세요."}
            cfg["stall_watch"] = merged
        if req.include_screenshot is not None:
            cfg["include_screenshot"] = req.include_screenshot
        # 사진을 넓히거나(모든 모니터) 가릴 곳을 빼는 것은 사용자만 한다 - 연결된 AI가 가림을 풀어 사진을 받지 못하게(A7).
        widen = False
        if req.screenshot_scope is not None:
            scope = req.screenshot_scope if req.screenshot_scope in notifier.SCREENSHOT_SCOPES else "focus"
            widen |= scope == "all" and cfg.get("screenshot_scope") != "all"
            cfg["screenshot_scope"] = scope
        if req.screenshot_hide_programs is not None:
            programs = _clean_hide_programs(req.screenshot_hide_programs)
            widen |= any(p.lower() not in [q.lower() for q in programs] for p in cfg.get("screenshot_hide_programs") or [])
            cfg["screenshot_hide_programs"] = programs
        if req.screenshot_masks is not None:
            masks = _clean_masks(req.screenshot_masks)
            widen |= any(m not in masks for m in cfg.get("screenshot_masks") or [])
            cfg["screenshot_masks"] = masks
        if widen:
            blocked = _not_desktop_window(request)
            if blocked:
                return blocked
        if req.notify_on_failure is not None:
            cfg["notify_on_failure"] = bool(req.notify_on_failure)

        try:
            _save_notify_config(cfg)
        except Exception as e:
            print(f"[Ornel] 알림 설정 저장 실패: {e}")
            return {"status": "error", "message": "알림 설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다."}
    if remote_answerer is not None:
        remote_answerer.poke()
    return {"status": "saved"}

class TelegramChatIdRequest(BaseModel):
    bot_token: Optional[str] = None


@app.post("/api/notify/telegram-chat-id")
def find_telegram_chat_id(req: TelegramChatIdRequest, request: Request):
    """봇 토큰으로 chat id를 찾아 준다 - 'chat id'가 무엇이고 어디서 알아내는지 몰라 텔레그램을 포기했다
    (2026-11-23 처음 쓰는 사람 시험 17차 b). 봇에게 온 최근 메시지의 대화방 번호와 이름만 돌려주고 글은 돌려주지 않는다.

    - 앱 창에서만(알림이 가는 곳을 정하는 일이라 AI·다른 프로그램이 못 하게 - set_notify_config와 같은 관문).
    - 텔레그램에 토큰을 보내므로 📤 밖으로 보낸 기록에 남긴다(받기만 하고 아무것도 보내지 않는다).
    - offset 없이 읽어 '읽음' 처리하지 않는다 - 📱 밖에서 답하기가 받을 버튼 누름을 빼앗지 않는다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    token = (req.bot_token or "").strip() or (_load_notify_config().get("telegram", {}).get("bot_token") or "")
    if not token:
        return {"status": "error", "message": "먼저 봇 토큰을 입력하세요(@BotFather가 준 123456:ABC… 형식)."}
    from . import outbound_log
    from .remote_answer import _telegram_call, RemoteError
    try:
        updates = _telegram_call(token, "getUpdates", {"timeout": 0, "limit": 50}) or []
        ok = True
    except RemoteError as exc:
        updates, ok = None, False
        problem = notifier._scrub(str(exc), token)
    outbound_log.record("Telegram", "chat id 찾기(받기만)", ok=ok)
    if updates is None:
        return {"status": "error", "message": f"텔레그램에서 조회하지 못했습니다: {problem}. 봇 토큰이 맞는지 확인하세요."}
    chats = {}
    for update in updates:
        if not isinstance(update, dict):
            continue
        for key in ("message", "edited_message", "channel_post", "my_chat_member"):
            chat = (update.get(key) or {}).get("chat") if isinstance(update.get(key), dict) else None
            if isinstance(chat, dict) and chat.get("id") is not None:
                name = chat.get("title") or " ".join(
                    str(chat.get(k)) for k in ("first_name", "last_name") if chat.get(k)) or chat.get("username") or ""
                chats[str(chat["id"])] = {"id": str(chat["id"]), "name": str(name)[:60],
                                          "private": chat.get("type") == "private"}
    found = sorted(chats.values(), key=lambda c: (not c["private"], c["name"]))
    if not found:
        return {"status": "ok", "chats": [], "message": "아직 봇에게 온 메시지가 없습니다. 휴대폰 텔레그램에서 그 봇을 찾아 "
                "아무 말이나(예: 안녕) 전송한 뒤 다시 누르세요."}
    return {"status": "ok", "chats": found}


@app.post("/api/notify/test")
def test_notify():
    """켜져 있는 채널로 실제 알림을 지금 한 번 보낸다. 엔진 경로와 달리 동기로 보내고 채널별
    결과를 그대로 돌려준다 - 테스트 버튼이 "보냈습니다"만 말하고 끝나면 테스트할 이유가 없다."""
    cfg = _load_notify_config()
    results = notifier.send_all_configured_alerts_sync(cfg, native_text.tr("🧪 RUNNIVE 알림 테스트 메시지입니다."))
    if not results:
        return {"status": "error", "message": "활성화된 알림 채널이 없습니다. Discord나 Telegram을 켜고 저장하세요."}
    return {"status": "ok" if all(r["ok"] for r in results) else "error", "results": results}

# 채널별로 "지금 실패 중이라고 이미 알렸는가". 죽은 웹훅은 알림마다 실패하므로, 매번
# 알리면 실행 로그가 그 한 줄로 덮인다. 그래서 **처음 실패할 때 한 번** 알리고, 그
# 채널이 다시 성공하면 잊는다 - 나중에 또 끊기면 그때 다시 알린다.
# 알림 결과는 여러 전송 스레드(동시 최대 3개)에서 돌아오므로 자물쇠로 묶는다.
_notify_failed_channels = {}
_notify_failed_lock = threading.Lock()
_NOTIFY_CHANNEL_LABELS = {"discord": "Discord", "telegram": "Telegram"}


def _report_notify_results(results):
    """전송 스레드가 끝나면서 부른다(notifier.send_all_configured_alerts의 on_results).

    **즉시 실패를 사용자에게 말한다.** 밀려서 건너뛴 알림은 아래 _send_notify_alert가
    이미 알리는데, 웹훅이 곧바로 404를 돌려주는 경우(채널 삭제·웹훅 재발급)나
    텔레그램이 "chat not found"를 돌려주는 경우는 밀리지 않으니 그 경고조차 안 떴다.
    "밤새 돌리고 끝나면 알려줘"라고 걸어 둔 사람이 오지 않는 알림을 계속 기다린다.

    결과 문구는 notifier가 이미 비밀을 가려 두었고(오류 속 웹훅 토큰), broadcast_status가
    한 번 더 가린다."""
    알릴것 = []
    with _notify_failed_lock:
        for r in results or []:
            채널 = r.get("channel")
            if r.get("ok"):
                _notify_failed_channels.pop(채널, None)       # 다시 되면 잊는다
            elif 채널 not in _notify_failed_channels:
                _notify_failed_channels[채널] = r.get("detail")
                알릴것.append(r)
    for r in 알릴것:
        broadcast_status(
            f"⚠️ {_NOTIFY_CHANNEL_LABELS.get(r.get('channel'), r.get('channel'))} 알림을 "
            f"전송하지 못했습니다: {r.get('detail')}. ⚙️ 설정 → 알림에서 주소를 확인하고 "
            f"'테스트'로 전송해 보세요. (다시 성공할 때까지 이 안내는 한 번만 표시됩니다)")


def _current_run_key():
    """지금 도는 실행의 이름표 - 텔레그램 '⏹ 실행 정지' 버튼이 그 실행에만 듣게 한다(4차 점검 B3). 없으면 None."""
    if agent_runtime is not None and agent_runtime.has_active_run():
        active = agent_runtime.get_active_run() or {}
        return f"agent:{active.get('run_id') or ''}"
    if getattr(engine, "is_running", False):
        return f"engine:{getattr(engine, 'run_id', '') or id(engine)}"
    return None


_NOTICE_WITHOUT_CONTENT = ("매크로 실행 알림이 있습니다. 보안 키 보관함을 읽지 못해 내용을 전송하지 않았습니다. "
                           "RUNNIVE에서 확인하세요.")


def _send_notify_alert(message, include_screenshot=None, focus=None, kind="알림", user_text=False):
    """engine.notify_alert_callback에 연결된다 (startup_event). 설정 파일을 그때그때 새로 읽으므로
    사용자가 실행 도중 웹훅을 바꿔도 다음 알림부터 바로 반영된다. 전송은 notifier가 데몬
    스레드로 넘기므로 이 호출은 매크로 실행 스레드를 붙잡지 않는다.

    include_screenshot이 오면 **이 한 번만** 설정을 덮어쓴다(🔔 알림 액션이 쓴다).
    저장된 설정 파일은 건드리지 않는다 - 액션 하나 때문에 사용자의 기본값이 바뀌면 안 된다.

    **문구는 나가기 직전에 반드시 가린다.** 이 경로는 지금까지 가리기가 안 걸려 있던
    유일한 출구였고, 하필 **PC 밖으로 나가는** 출구다. 🔔 알림 액션의 문구는
    _notify_action에서 _expand_placeholders를 거치므로 `${비밀:이름}`이 실제 값으로
    바뀐 뒤 여기 도착한다. 실측: 문구를 "백업 끝났습니다. 토큰: ${비밀:회사토큰}"으로
    두면 화면·로그에는 ●●●●로 남는데(broadcast_status가 가린다) Discord/Telegram에는
    평문이 그대로 갔다. 로그 유출은 이 PC 안에 머물지만 이것은 남의 서버에 영구히
    남는다 - 지운다고 지워진다는 보장도 없다.
    (`${변수}`가 화면·클립보드에서 읽어온 값을 담고 있는 경우도 같은 그물에 걸린다.)

    🌐 RUNNIVE가 만든 알림(실패·문제·거절·트리거)은 **가린 뒤** 화면 언어로 옮긴다(backend/native_text.py) - 옮긴 글에
    비밀값이 다시 생길 수는 없다. user_text=True(🔔 알림 액션의 사용자 문구)는 옮기지 않는다."""
    config = dict(_load_notify_config() or {}, screenshot_focus=focus, send_kind=kind)
    if include_screenshot is not None:
        config["include_screenshot"] = bool(include_screenshot)
    # ⏹ 실행 중 알림에는 텔레그램 '실행 정지' 버튼을 단다(📱 버튼으로 답하기를 켠 1:1 대화만 - 4차 점검 B3).
    markup = remote_answerer.stop_button_markup() if remote_answerer is not None else None
    if markup:
        config = dict(config or {})
        config["telegram"] = dict(config.get("telegram") or {}, reply_markup=markup)
    try:
        text = scrub_outgoing(str(message))
    except CredentialError as exc:
        # 아무것도 안 보내면 매크로가 멈춘 것도 모른다 - 내용과 사진을 빼고 정해진 글만 보낸다.
        broadcast_status(f"⚠️ 알림의 내용을 전송하지 않았습니다. {exc}")
        text, user_text = _NOTICE_WITHOUT_CONTENT, False
        config["include_screenshot"] = False
    if not user_text:
        text = native_text.tr(text)
    보냈나 = notifier.send_all_configured_alerts(config, text, on_results=_report_notify_results)
    if 보냈나 is False:
        # **건너뛴 것을 사용자에게 말한다.** 알림이 밀리는 것은 웹훅이 느리거나 죽었을
        # 때뿐인데(앞선 전송 세 건이 아직 안 끝난 상태), 하필 그때가 알림이 가장
        # 필요한 순간이다. 지금까지는 콘솔에만 찍혀서, 사용자는 오지 않는 알림을
        # 계속 기다렸다. 매크로는 그대로 간다 - 알림 하나 때문에 멈출 일은 아니다.
        broadcast_status(
            "⚠️ 앞선 알림 전송이 아직 끝나지 않아 이번 알림은 건너뛰었습니다. "
            "웹훅 주소가 살아 있는지 확인해 주세요(⚙️ 설정 → 알림).")

# --- Script Mode (텍스트 스크립트 <-> 엔진 상태, 사람/AI 에이전트 공용) ---

# Image conditions' base64 blob is written out here as a real .png file (referenced from the
# script text via `ref="name.png"`) instead of being inlined - see the approved Script Mode plan.
SCRIPT_ASSETS_DIR = os.path.join(SAVES_DIR, 'script_assets')
_SCRIPT_SOURCE_CACHE = collections.OrderedDict()
_SCRIPT_SOURCE_CACHE_LIMIT = 8
_SCRIPT_APPLY_LOCK = threading.Lock()


# --- AI Agent Bridge (authenticated local REST; MCP/CLI lives in agent_cli.py) ---

def _agent_runtime_or_error():
    if agent_runtime is None or engine is None:
        raise AgentRuntimeError("not_ready", "RUNNIVE가 아직 준비되지 않았습니다.", 503)
    return agent_runtime

def _workflow_store_or_error():
    if workflow_store is None:
        raise WorkflowStoreError("not_ready", "RUNNIVE 매크로 저장소가 아직 준비되지 않았습니다.", 503)
    return workflow_store

def _authoring_or_error():
    if agent_authoring is None:
        raise AuthoringError("not_ready", "RUNNIVE AI 제작 도구가 아직 준비되지 않았습니다.", 503)
    return agent_authoring

def _note_refused_start(macro, exc):
    """명령줄(예약 작업)로 시작하려던 실행이 다른 실행 때문에 거절됐다 - 일지·실행 로그·원격 알림에 남긴다(4차 점검 D1).
    AI 연결이 부른 것은 AI가 거절 답을 받으므로 남기지 않는다. 남기다 실패해도 거절 답은 그대로 간다."""
    if getattr(exc, "code", "") != "run_conflict" or _agent_connection_context.get() != "local":
        return
    if getattr(exc, "preview_blocked", False):
        broadcast_ui_command("scene_schedule_blocked")
    name = str(macro or "현재 열린 매크로")
    message = f"⏰ 명령줄·예약 작업으로 시작하려던 '{name}'을(를) 시작하지 못했습니다 - {exc.message}"
    try:
        run_journal.record_refused(name, exc.message)
    except Exception:
        pass
    try:
        broadcast_status(message)
        _send_notify_alert(message, include_screenshot=False)
    except Exception:
        pass


def _agent_error(exc: AgentRuntimeError):
    failure = AgentRuntime._failure_details(exc.message)
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "status": "error", "code": exc.code, "message": exc.message,
            "failure": failure,
            "ai_intervention_recommended": bool(failure.get("recoverable")),
        },
    )

def _workflow_error(exc: WorkflowStoreError):
    content = {"status": "error", "code": exc.code, "message": exc.message}
    if getattr(exc, "details", None):
        content["errors"] = exc.details
    return JSONResponse(
        status_code=exc.http_status,
        content=content,
    )

def _authoring_error(exc: AuthoringError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )

def _hybrid_error(exc):
    code = getattr(exc, "code", "hybrid_error")
    status = getattr(exc, "http_status", None)
    if status is None:
        status = 404 if code == "trace_not_found" else (
            409 if code in {"trace_changed", "session_conflict", "trace_not_closed"} else 400)
    return JSONResponse(
        status_code=status,
        content={"status": "error", "code": code,
                 "message": _hybrid_redact_text(scrub_secrets(str(exc)))[:400]},
    )

def _hybrid_or_error():
    if hybrid_sessions is None:
        raise HybridSessionError("not_ready", "관리형 브라우저가 아직 준비되지 않았습니다.", 503)
    return hybrid_sessions

def _trace_compiler_or_error():
    return TraceCompiler(_hybrid_or_error().traces, _workflow_store_or_error())

def _connection_error(exc: AgentConnectionError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )

def _not_desktop_window(request: Request):
    """승인 창을 대신 눌러줄 수 없게 한다. 앱 창에서 온 요청이 아니면 응답을 돌려준다.

    승인 경로는 `/api/settings/*`라 `_protect_agent_api`(= `/api/agent/*`만 본다)를
    거치지 않는다. 그래서 **토큰 하나 없이도 핸들러까지 도달한다** - 실제로 확인했다:

        POST /api/settings/agent-authoring/<세션>/approval   (인증 헤더 없음)
        -> 404 session_not_found      즉, 진짜 세션이었다면 승인됐다는 뜻이다

    연결된 AI의 프로세스도 127.0.0.1로 이 주소를 부를 수 있으므로, 사람에게 묻는 창을
    자기가 눌러버릴 수 있었다. 승인 절차가 있는데 승인을 요청한 쪽이 답할 수 있으면
    절차 자체가 의미를 잃는다.

    앱 창(WebView)은 브라우저라 **상태를 바꾸는 요청(POST)에 Origin을 반드시 붙이고**,
    HTTP 라이브러리로 부르는 에이전트·CLI는 안 붙인다. 그 차이로 가른다.

    **GET에는 걸면 안 된다.** 브라우저는 동일 출처 GET에는 Origin을 붙이지 않아서
    앱 화면 자신이 막힌다(실제로 그렇게 만들었다가 승인 대기 조회가 403이 됐다).
    막아야 하는 것은 조회가 아니라 승인을 누르는 행위이므로 POST에만 건다.

    **한계**: 로컬의 악의적인 프로그램은 Origin 헤더를 위조할 수 있다. 이 검사는 그런
    상대를 막지 못한다(애초에 그 정도 권한이면 마우스를 직접 움직이면 된다). 막는 대상은
    "API를 정직하게 호출하는 에이전트"다.
    """
    origin = request.headers.get("origin")
    if origin in LOCAL_ORIGINS:
        return None
    return JSONResponse(
        status_code=403,
        content={
            "status": "error", "code": "desktop_approval_required",
            "message": "이 승인은 RUNNIVE 앱 화면에서 사용자가 직접 해야 합니다.",
        },
    )


def _run_approval_error(exc: RunApprovalError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )


_ONE_TIME_USED = contextvars.ContextVar("one_time_approval_used", default=None)


def _schema_secret_names(schema):
    """매크로 목록(카탈로그)의 입력 규칙에서 비밀로 적은 입력 이름들."""
    return {name for name, rule in (schema or {}).items()
            if isinstance(rule, dict) and rule.get("type") == "secret"}


def _run_metadata(macro_id):
    """AI가 실행하려는 매크로에 적힌 설정(안전 설정·입력 규칙). 없으면 None, 읽을 수 없으면 실행을 막는다.
    편집기에 열린 매크로(current)는 앱에서 연 파일의 설정을 따른다 - 같은 매크로를 current로 부르면 '매번 확인'이 풀렸다."""
    current = macro_id == "current"
    name = _OPENED_FILE.get("name") if current else macro_id
    if not name or workflow_store is None:
        return None                 # 저장한 적 없는 새 매크로는 따를 파일이 없다
    try:
        return workflow_store.metadata_for(name)
    except WorkflowStoreError as exc:
        if current and exc.code == "invalid_workflow_name":
            return None             # AI 저장소가 다루지 않는 이름(_로 시작)은 적힌 설정이 있을 수 없다
        raise AgentRuntimeError(
            "workflow_metadata_unavailable",
            f"매크로 안전 설정을 확인할 수 없어 실행을 중단했습니다: {exc.message}", 500) from exc


def _catalog_secret_names(macro_id):
    """run_macro로 부른 매크로(또는 편집기에 열린 파일)의 비밀 입력 이름들 - 실행 기록에서 값을 가리는 데 쓴다."""
    return _schema_secret_names((_run_metadata(str(macro_id or "current").strip()) or {}).get("input_schema"))


def _start_run_keeping_approval(runtime, *args, **kwargs):
    """시작 못 한 실행(다른 실행이 도는 중 등)은 방금 쓴 일회성 허락을 돌려준다(6차 디버깅 D7)."""
    try:
        return runtime.start_run(*args, **kwargs)
    except Exception:
        used = _ONE_TIME_USED.get()
        if used:
            agent_run_approvals.give_back_one_time_approval(*used)
        raise
    finally:
        _ONE_TIME_USED.set(None)


def _require_run_approval(runtime, macro_id: str, *, inputs=None, variables=None, mode="live",
                          catalog_schema=None):
    """연결된 AI가 이 매크로를 돌려도 되는지 확인한다. 되면 승인된 지문을 돌려준다.

    inputs·variables: 이번 실행에 AI가 넣을 값. 승인 창은 `${입력}` 자리를 이 값으로 채운 명령·경로를
    보여 주고(비밀 입력은 가림), 실행마다 확인하는 매크로의 허락은 이 값에만 통한다.

    허락이 없으면 사람에게 물어볼 요청을 하나 만들어 두고 409로 막는다. 에이전트는
    사용자가 Ornel 화면에서 답한 뒤 다시 시도하면 된다.

    **명령줄(`Ornel.exe --agent …`, 로컬 열쇠)도 묻는다.** 예전엔 "사람이 직접 돌린 것"으로 보고
    통과시켰는데, Claude Code·Codex는 셸로 그 명령을 마음대로 부를 수 있어 허락 절차를 통째로
    건너뛰는 길이 됐다. 대신 명령줄은 같은 내용·같은 입력값이면 한 번 허락으로 계속 통한다
    (예약 실행처럼 사람이 같은 일을 되풀이하는 쓰임). 앱의 시작 버튼은 이 엔드포인트를 거치지 않는다.
    """
    connection = _agent_connection_context.get()
    from_cli = connection == "local"
    if from_cli:
        connection = "명령줄 (Ornel.exe --agent)"
    target = runtime.describe_run_target(macro_id, engine)
    fingerprint = target["fingerprint"]
    metadata = _run_metadata(target["macro"])
    safety = str((metadata or {}).get("safety") or "normal")
    actions = (target.get("data") or {}).get("actions") or {}

    def _is_permanent_delete(action):
        """🗑 영구 삭제인가. 이것도 셸과 같이 **실행할 때마다** 사람이 확인해야 한다.

        휴지통으로 보내는 삭제는 되돌릴 수 있어서 한 번 허락으로 충분하다. 하지만
        영구 삭제는 되돌릴 방법이 없다 - 셸 명령과 피해의 성격이 같다. 게다가 지울
        경로가 ${변수}면 허락할 때 본 경로와 실제로 지우는 경로가 다를 수 있어서,
        "한 번 허락하면 그 뒤로 계속"이 특히 위험하다."""
        if not isinstance(action, dict):
            return False
        return (str(action.get("type") or "") == "file_op"
                and str(action.get("op") or "") == "delete"
                and bool(action.get("permanent")))

    # 이번 실행에 들어갈 값. 사람이 보는 승인 창과 실제 실행이 같은 규칙으로 본다(AgentRuntime.approval_inputs).
    values, secret_names = runtime.approval_inputs(
        target.get("data") or {}, inputs, variables, mode)
    # 셸 판정은 **이번 값을 채운 모습으로도** 한다 - `${프로그램}`에 cmd.exe·wscript.exe를 넣으면 셸이다(보안 점검 H1).
    # 채운 사본은 판정에만 쓰고 보여 주지 않는다(비밀 입력의 실제 값이 들어 있을 수 있다).
    # 변수의 초기값도 채운다 - `${프로그램}`의 초기값이 cmd.exe여도 셸이다.
    initial = {str(name): "" if value is None else str(value)
               for name, value in ((target.get("data") or {}).get("variables") or {}).items()}
    filled_actions = (fill_inputs_for_display(
        target.get("data") or {},
        {**initial, **{name: "" if value is None else str(value) for name, value in values.items()}}
        ).get("actions") or {})
    contains_shell = any(is_shell_action(action)
                         for action in list(actions.values()) + list(filled_actions.values()))
    contains_permanent_delete = any(
        _is_permanent_delete(action) for action in actions.values())
    confirmation_required = (safety == "confirmation_required"
                             or contains_shell or contains_permanent_delete)
    # 실행마다 묻는 매크로가 아니어도, 위험한 자리에 입력값이 들어가면 허락을 **그 값에 묶는다**(같은 값이면 계속, 바뀌면 다시).
    bound_steps = [] if confirmation_required else input_bound_steps(actions)
    input_bound = bool(bound_steps)
    schema = catalog_schema if isinstance(catalog_schema, dict) else (
        (metadata or {}).get("input_schema") or {})
    secret_names = set(secret_names) | _schema_secret_names(schema)
    shown = {}
    for name, value in values.items():
        text = "" if value is None else str(value)
        shown[name] = "●●●● (비밀 입력 - 표시하지 않음)" if name in secret_names else text
    # 입력으로 받지 않는 변수는 초기값을 이름과 함께 보인다(실행 중에 바뀔 수 있어 값만 적지 않는다).
    shown_variables = {name: f"${{{name}}} (초기값: {text})" for name, text in initial.items()
                       if name not in shown and name not in secret_names and text}
    digest = inputs_digest(values)
    try:
        if confirmation_required and from_cli:
            if agent_run_approvals.is_approved(target["macro"], fingerprint, digest):
                return fingerprint
        elif confirmation_required:
            if agent_run_approvals.consume_one_time_approval(target["macro"], fingerprint, digest):
                _ONE_TIME_USED.set((target["macro"], fingerprint, digest))
                return fingerprint
        elif input_bound:
            if agent_run_approvals.is_approved(target["macro"], fingerprint, digest):
                return fingerprint
        elif agent_run_approvals.is_approved(target["macro"], fingerprint):
            return fingerprint
        summary = summarize_macro(fill_inputs_for_display(
            target.get("data") or {}, {**shown_variables, **shown}))
        summary["safety"] = "confirmation_required" if confirmation_required else safety
        summary["inputs"] = [{"name": name, "value": shown[name], "secret": name in secret_names}
                             for name in sorted(shown)]
        # 실행마다 확인하는 매크로는 이 값에만 허락이 묶인다. 한 번 허락하는 매크로는 다음에 값이
        # 달라져도 다시 묻지 않는다 - 화면에 그 사실을 같이 보여 준다.
        summary["inputs_bound"] = bool(confirmation_required or input_bound)
        # 값에 묶되 같은 값이면 계속 통하는 허락(명령줄, 또는 위험한 자리에 입력이 들어가는 매크로).
        summary["remember_for_inputs"] = bool(input_bound or (confirmation_required and from_cli))
        summary["input_bound_steps"] = bound_steps
        summary["from_cli"] = from_cli
        agent_run_approvals.request(
            target["macro"], fingerprint,
            connection=connection,
            summary=summary,
            # 저장소에는 '값에 묶인 허락'으로 넘긴다 - remember와 함께면 같은 값의 실행에 계속 통한다.
            confirmation_required=confirmation_required or input_bound,
            inputs_digest=digest,
            remember=from_cli or input_bound,
        )
    except RunApprovalError as exc:
        # 승인 저장소 쪽 오류(허락 기록 파일이 깨졌거나, 대기줄이 꽉 찼거나)도 **에이전트가
        # 읽을 수 있는 말**로 나가야 한다. 이 자리를 안 감싸면 바깥에서 AgentRuntimeError만
        # 잡으므로 그대로 500 + 스택 추적이 된다 - AI는 다시 시도해야 할지 포기해야 할지
        # 모르고, 사용자는 "AI가 갑자기 안 된다"만 보게 된다.
        raise AgentRuntimeError(exc.code, exc.message, exc.http_status) from exc
    broadcast_status(
        f"🤖 AI가 '{target['macro']}' 실행 승인을 요청했습니다. 설정 화면에서 확인하세요.")
    # 백그라운드로 켜져 있으면 상태 표시줄은 아무도 못 본다. 구석에 작은 알림만 띄운다 -
    # 본 창을 사용자 앞으로 들이밀지 않는다. 알림이 못 떠도 요청은 그대로 남는다.
    app_notifier.show_approval_notice()
    approval_message = (
        "이 매크로는 실행할 때마다 사용자 확인이 필요합니다. "
        if confirmation_required else
        "이 매크로는 프로그램·파일 경로 같은 위치에 입력값이 들어가 값마다 사용자 확인이 필요합니다. "
        if input_bound else "이 매크로를 처음 실행합니다. "
    )
    raise AgentRuntimeError(
        "user_approval_required",
        approval_message + "RUNNIVE 화면에서 사용자가 확인해야 시작할 수 있습니다. "
        "사용자가 승인한 뒤 다시 시도하세요.",
        409,
    )


def _recovery_error(exc: RecoveryRecipeError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )


def _validate_recovery_recipe_for_run(recipe_id: Optional[str], workflow_id: str):
    if not recipe_id:
        return
    try:
        recipe = recovery_recipe_store.get(recipe_id, include_patch=False)
    except RecoveryRecipeError as exc:
        raise AgentRuntimeError(exc.code, exc.message, exc.http_status) from exc
    recipe_workflow = str(recipe.get("workflow_id") or "").strip()
    if recipe_workflow and recipe_workflow.casefold() != str(workflow_id or "").strip().casefold():
        raise AgentRuntimeError(
            "recovery_workflow_mismatch", "이 복구 방법은 다른 매크로용입니다.", 409)


# --- 🩹 실패 복구 한 번에 (AI 없이) ---
#
# 사람이 ▶로 돌린 실행이 실패하면, 같은 실패(같은 지문)에 저장해 둔 복구 방법을 실패 카드에서 바로 쓴다:
# 바뀔 내용 보기 → 적용(🕘 버전에 직전 모습) → 🔍 리허설 → ▶ 다시 실행. 그 다시 실행의 결과를 복구 방법의
# 성적(통함/안 통함)에 남긴다. 사용자가 세운 실행은 세지 않는다.
_RECIPE_TRIAL: Dict[str, Any] = {}
_USER_STOP_AT = 0.0
# 직접 정지를 누가 했나(4차 점검 B3) - 실행 일지 'stopped_by'. 정지 경로마다 _mark_user_stop(누가)를 부른다.
_USER_STOP_BY = {"who": "", "next": ""}


def _mark_user_stop(who):
    global _USER_STOP_AT
    _USER_STOP_AT = time.time()
    _USER_STOP_BY["who"] = _USER_STOP_BY.pop("next", "") or who
    _USER_STOP_BY["next"] = ""


def _stop_by(who):
    """F10과 같은 정지 길을 부르되 일지엔 who로 남긴다(텔레그램 ⏹ 등)."""
    _USER_STOP_BY["next"] = who
    _HOTKEY_HANDLERS["stop"]()
_TERMINAL_OUTCOMES = ("매크로 정지", "매크로를 정지합니다")


def _current_failure_for_recovery():
    """(실패, 열린 파일, 지문 정보) 또는 (None, None, None). 리허설 실패는 고칠 대상이 아니다."""
    failure = getattr(engine, "last_failure", None) if engine is not None else None
    filename = _OPENED_FILE.get("name")
    if not isinstance(failure, dict) or failure.get("dry_run") or not filename:
        return None, None, None
    return failure, filename, AgentRuntime._failure_details(failure.get("why"), failure=failure)


def _alert_run_failure(entry, failure, name=None):
    """실제 실행이 실패로 멈췄다 - 켜 둔 원격 알림 채널로 한 번 알린다(설정에서 끌 수 있다).
    name: 엔진 사본에서 돈 실행(⌨ 단축키)의 매크로 이름 - 없으면 앱에 열린 매크로."""
    try:
        cfg = _load_notify_config()
        if not cfg.get("notify_on_failure", True):
            return
        if not ((cfg.get("discord") or {}).get("enabled") or (cfg.get("telegram") or {}).get("enabled")):
            return
        minutes = 0
        if entry:
            minutes = int(max(0.0, float(entry.get("ended_at") or 0) - float(entry.get("started_at") or 0)) // 60)
        where = failure.get("action_name") or failure.get("what") or ""
        message = (f"⚠️ '{name or getattr(engine, 'macro_name', '') or '매크로'}' 실행이 실패로 정지했습니다"
                   + (f" (시작 후 {minutes}분)" if minutes else "") + "\n"
                   + (f"액션: {where}\n" if where else "")
                   + f"이유: {failure.get('why') or '알 수 없음'}")
        _send_notify_alert(message, focus=failure.get("focus_rect"), kind="실패 알림")
    except Exception as exc:
        print(f"[Ornel] 실패 알림을 전송하지 못했습니다: {exc}")


def _settle_run_journal():
    """실제 실행이 끝났다 - 실행 일지에 한 줄. 실패로 멈췄는지·사용자가 세웠는지·끝까지 돌았는지."""
    started = run_journal.started_at()
    if started is None or engine is None or getattr(engine, "is_running", False):
        return
    failure = getattr(engine, "last_failure", None)
    stopped_first = started <= _USER_STOP_AT <= float((failure or {}).get("at") or 0)   # 정지한 뒤에 적힌 실패는 정지 때문이다
    if (isinstance(failure, dict) and not failure.get("dry_run") and failure.get("outcome") in _TERMINAL_OUTCOMES
            and not stopped_first):
        entry = run_journal.end("failed", why=failure.get("why") or "")
        _alert_run_failure(entry, failure)
    elif _USER_STOP_AT >= started:
        run_journal.end("stopped", stopped_by=_USER_STOP_BY.get("who") or "")
    elif getattr(engine, "stop_cause", None):
        run_journal.end("stopped", stopped_by=engine.stop_cause)
    elif getattr(engine, "stop_note", ""):
        entry = run_journal.end("stopped", stopped_by=engine.STOP_BY_TIMEOUT, why=engine.stop_note,
                                issues=engine.run_issue_summary())
        point = engine.valid_stop_point() or {}
        _alert_timeout_stop(entry, engine.stop_note,
                            where=point.get("label") or "" if float(point.get("timestamp") or 0) >= started else "")
    else:
        issues = engine.run_issue_summary() if hasattr(engine, "run_issue_summary") else {}
        entry = run_journal.end("done", issues=issues)
        if issues.get("errors") or issues.get("skips") or issues.get("warnings"):
            _report_run_issues(entry, issues)


def _alert_timeout_stop(entry, note, name=None, where=""):
    """⏱ 조건을 기다리다 시간이 지나 정지했다 - 일부러 그렇게 짠 매크로도 있으니 실패라고 하지 않고 사실만 알린다.
    '실행이 실패로 정지하면 알림'을 켜 두었을 때만. name: 엔진 사본에서 돈 실행의 매크로 이름."""
    try:
        cfg = _load_notify_config()
        if not cfg.get("notify_on_failure", True):
            return
        if not ((cfg.get("discord") or {}).get("enabled") or (cfg.get("telegram") or {}).get("enabled")):
            return
        message = (f"⏱ '{name or getattr(engine, 'macro_name', '') or '매크로'}': {note}"
                   + (f"\n정지한 위치: {where}" if where else ""))
        _send_notify_alert(message, kind="정지 알림")
    except Exception as exc:
        print(f"[Ornel] 정지 알림을 전송하지 못했습니다: {exc}")


def _recover_interrupted_run(eng):
    """앱을 켤 때 지난 실행이 끝나지 못했는지 본다(재부팅·정전·강제 종료·스토어 업데이트로 앱이 꺼진 경우)."""
    try:
        for copy_entry in run_journal.recover_interrupted_copies():
            when = time.strftime("%m-%d %H:%M", time.localtime(float(copy_entry.get("started_at") or time.time())))
            broadcast_status(f"⚠️ 지난번 {copy_entry.get('initiator') or '단축키'}로 {when}에 시작한 "
                             f"'{copy_entry.get('macro') or '매크로'}' 실행이 끝나지 못했습니다. 앱이 꺼졌습니다"
                             "(재부팅·정전·강제 종료·업데이트 등). 이 실행은 정지한 위치를 저장하지 않으니 어디까지 했는지 화면을 보고 확인하세요.")
    except Exception:
        pass
    try:
        point = eng.load_resume_point()
    except Exception:
        point = None
    last_seen = (point or {}).get("timestamp") if (point or {}).get("interrupted") else None
    try:
        entry = run_journal.recover_interrupted(last_seen=last_seen)
    except Exception:
        entry = None
    if not entry and not (point or {}).get("interrupted"):
        return
    name = (point or {}).get("macro_name") or (entry or {}).get("macro") or "매크로"
    when = time.strftime("%m-%d %H:%M", time.localtime(float(last_seen or (entry or {}).get("started_at") or time.time())))
    where = f" ({point.get('label')})" if (point or {}).get("interrupted") and point.get("label") else ""
    broadcast_status(f"⚠️ 지난번 '{name}' 실행이 끝나지 못했습니다{where} - 마지막 기록 {when}. 앱이 꺼졌습니다"
                     "(재부팅·정전·강제 종료·업데이트 등). 그 매크로를 열고 ▶를 누르면 정지한 행부터 계속할 수 있습니다.")


def _run_issue_text(issues):
    return " · ".join(_run_journal_mod.issue_parts(issues))


# 끝까지 돌았지만 **결과가 틀렸을 수 있는** 주의 - '실패했지만 계속'처럼 원격 알림도 보낸다. 예약 실행으로 자리를 비운 날,
# 보고서가 없어 지난주 파일이 이번 주 파일처럼 옮겨져도 휴대폰으로는 몰랐다(실사용 검토 2026-12-01).
RUN_ISSUE_ALERT_KINDS = frozenset({"stale_newest_file"})


def _report_run_issues(entry, issues, name=None):
    """⚠️ 끝까지 돌았지만 문제가 있었다(4차 점검 A2) - 상태줄에 남기고, '실패했지만 계속'이나 결과가 틀렸을 수 있는
    주의(RUN_ISSUE_ALERT_KINDS)가 있었으면 원격 알림도. 시간이 지나 넘어간 기다리기만 있으면 알림은 보내지 않는다
    (일부러 '안 뜨면 넘어가기'로 짠 매크로도 많다)."""
    items = [item for item in issues.get("items") or [] if isinstance(item, dict)]
    first = next(iter(items), {})
    where = f" 첫 번째: {first.get('action_name') + ' - ' if first.get('action_name') else ''}{first.get('why', '')}" if first else ""
    broadcast_status(f"⚠️ 끝까지 실행됐지만 확인할 것이 있습니다: {_run_issue_text(issues)}.{where}")
    alerting = [item for item in items if item.get("severity") == "error" or item.get("kind") in RUN_ISSUE_ALERT_KINDS]
    if not issues.get("errors") and not any(item.get("kind") in RUN_ISSUE_ALERT_KINDS for item in items):
        return
    first = next(iter(alerting), first)     # 알림에는 알리게 된 까닭을 적는다
    try:
        cfg = _load_notify_config()
        if not cfg.get("notify_on_failure", True):
            return
        if not ((cfg.get("discord") or {}).get("enabled") or (cfg.get("telegram") or {}).get("enabled")):
            return
        message = (f"⚠️ '{name or getattr(engine, 'macro_name', '') or '매크로'}'은(는) 끝까지 실행됐지만 확인할 것이 있습니다\n"
                   f"{_run_issue_text(issues)}" + (f"\n첫 번째: {first.get('why')}" if first.get("why") else ""))
        _send_notify_alert(message, include_screenshot=False)   # 끝난 뒤의 화면은 그 문제와 상관없다
    except Exception as exc:
        print(f"[Ornel] 문제 알림을 전송하지 못했습니다: {exc}")


def _arm_recipe_trial(dry_run):
    """🩹 복구 방법을 적용한 뒤의 첫 실제 실행이 시작된다 - 그 결과를 성적에 남기도록 시각을 적는다."""
    trial = _RECIPE_TRIAL
    if not trial or dry_run or trial.get("started_at") or _OPENED_FILE.get("name") != trial.get("filename"):
        return
    if trial.get("fingerprint") and engine.macro_fingerprint() != trial["fingerprint"]:
        # 복구를 적용한 뒤 매크로가 바뀌었다(실행 취소·🕘 되돌리기·다른 편집, 3차 점검 D9) - 이 실행의 결과는
        # 그 복구 방법의 성적이 아니다. 세지 않는다.
        _RECIPE_TRIAL.clear()
        return
    trial["started_at"] = time.time()     # 시작 전에 적는다 - 아주 짧은 실행이 먼저 끝나도 셀 수 있게


def _settle_recipe_trial():
    """복구 방법을 적용한 뒤의 첫 실제 실행이 끝났다 - 결과를 그 복구 방법의 성적에 남긴다."""
    global _RECIPE_TRIAL
    trial = _RECIPE_TRIAL
    if not trial.get("started_at") or engine is None or getattr(engine, "is_running", False):
        return
    failure = getattr(engine, "last_failure", None)
    if isinstance(failure, dict) and not failure.get("dry_run") and failure.get("outcome") in _TERMINAL_OUTCOMES:
        succeeded = False
    elif not failure and _USER_STOP_AT < trial["started_at"] and not (
            getattr(engine, "stop_cause", None) or getattr(engine, "stop_note", "")):
        succeeded = True
    else:
        _RECIPE_TRIAL = {}            # 사용자가 세웠거나 멈추지 않는 실패만 났다 - 세지 않는다
        return
    _RECIPE_TRIAL = {}
    try:
        recovery_recipe_store.mark_result(trial["recipe_id"], succeeded)
    except RecoveryRecipeError:
        return
    broadcast_status(f"🩹 복구 방법 '{trial.get('title') or ''}'을(를) 사용한 실행이 "
                     + ("끝까지 실행됐습니다(성공 +1)." if succeeded else "다시 실패했습니다(실패 +1)."))


@app.get("/api/digest/weekly")
def weekly_digest(weeks_ago: int = 0):
    """📅 주간 일지(이 PC 시각 월요일부터 7일). 숫자와 짧은 이유만 - 화면·입력 글자는 없다."""
    import judgment
    start, end = _run_journal_mod.week_range(time.time(), weeks_ago)
    try:
        agent_runs = agent_metrics_store.recent_runs(500)
    except Exception:
        agent_runs = []
    try:
        slots = judgment_history.slots()
    except Exception:
        slots = []
    digest = _run_journal_mod.build_digest(
        start=start, end=end, human_runs=run_journal.entries(start, end), agent_runs=agent_runs,
        judgment_slots=slots, executor_labels=judgment.EXECUTOR_LABELS)
    digest["text"] = _run_journal_mod.digest_text(digest)
    return digest


class DigestSendRequest(BaseModel):
    weeks_ago: int = 0


@app.post("/api/digest/weekly/send")
def weekly_digest_send(req: DigestSendRequest, request: Request):
    """주간 일지를 켜 둔 원격 알림(디스코드·텔레그램)으로 글만 보낸다(화면 사진 없음). 앱 화면에서만."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    cfg = dict(_load_notify_config(), include_screenshot=False)
    # 일지에 적을 때도 가리지만, 그 뒤에 등록한 보안 키는 여기서 처음 걸린다 - 나가기 직전에 한 번 더.
    try:
        text = native_text.tr(scrub_outgoing(weekly_digest(req.weeks_ago)["text"]))
    except CredentialError as exc:
        return {"status": "error", "message": f"주간 일지를 전송하지 않았습니다. {exc}"}
    results = notifier.send_all_configured_alerts_sync(cfg, text)
    if not results:
        return {"status": "error", "message": "켜 둔 알림 채널이 없습니다. ⚙️ 설정 → 원격 알림에서 켜 주세요."}
    return {"status": "ok" if all(r["ok"] for r in results) else "error", "results": results}


@app.get("/api/engine/failure/recovery")
def failure_recovery_options():
    """지금 실패 카드의 실패와 같은 지문으로 저장된 복구 방법(성적 좋은 것부터). 패치 본문은 빼고."""
    failure, filename, details = _current_failure_for_recovery()
    if failure is None:
        return {"recipes": [], "count": 0}
    try:
        found = recovery_recipe_store.find(details["signature"], filename, 5,
                                           legacy=[details.get("legacy_signature")])
    except RecoveryRecipeError as exc:
        return _recovery_error(exc)
    return {"recipes": found["recipes"], "count": found["count"], "filename": filename,
            "signature": details["signature"]}


class FailureRecoveryRequest(BaseModel):
    recipe_id: str
    action: str = "preview"        # "preview" | "apply"


@app.post("/api/engine/failure/recovery")
def failure_recovery(req: FailureRecoveryRequest, request: Request):
    """저장된 복구 방법을 지금 열린 매크로에 미리 보기·적용한다(AI를 부르지 않는다). 앱 화면에서만."""
    global _RECIPE_TRIAL
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if getattr(engine, "is_running", False):
        return {"status": "error", "message": "매크로가 실행 중입니다. 끝난 뒤 다시 눌러 주세요."}
    failure, filename, details = _current_failure_for_recovery()
    if failure is None:
        return {"status": "error", "code": "no_failure", "message": "수정할 실패가 없습니다(저장한 매크로의 실제 실행 실패만)."}
    try:
        recipe = recovery_recipe_store.get(req.recipe_id, include_patch=True)
    except RecoveryRecipeError as exc:
        return _recovery_error(exc)
    recipe_workflow = str(recipe.get("workflow_id") or "").strip()
    if recipe.get("failure_signature") not in (details["signature"], details.get("legacy_signature")) or (
            recipe_workflow and recipe_workflow.casefold() != filename.casefold()):
        return {"status": "error", "code": "recipe_mismatch", "message": "이 복구 방법은 지금 실패와 맞지 않습니다."}
    if req.action not in ("preview", "apply"):
        return {"status": "error", "code": "unknown_action", "message": f"알 수 없는 동작입니다: {req.action}"}
    try:
        preview = _workflow_store_or_error().preview_patch(filename, recipe["patch"])
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    public = {k: recipe.get(k) for k in ("recipe_id", "title", "description", "success_count", "failure_count")}
    if req.action == "preview" or not preview.get("valid"):
        return {"status": "preview", "recipe": public, "valid": bool(preview.get("valid")),
                "errors": preview.get("errors") or [], "summary": preview.get("summary"),
                "warnings": preview.get("warnings") or []}
    if engine.is_dirty():
        return {"status": "error", "code": "unsaved_changes",
                "message": "저장하지 않은 변경이 있습니다. 먼저 저장한 뒤 다시 눌러 주세요."}
    conflict = _changed_on_disk(filename)
    if conflict:
        return conflict
    try:
        patched = _workflow_store_or_error().patch(filename, recipe["patch"], expected_fingerprint=preview["fingerprint"])
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    try:
        recovery_recipe_store.note_applied(recipe["recipe_id"], (patched or {}).get("fingerprint"))
    except Exception as exc:
        print(f"[Ornel] 복구 방법 적용 기록 실패: {exc}")
    loaded = load_macro(SaveRequest(filename=filename))
    if not isinstance(loaded, dict) or loaded.get("status") != "loaded":
        return loaded
    engine.last_failure = failure          # 다시 연 뒤에도 실패 카드는 그대로 둔다(다음 할 일을 보여 준다)
    _RECIPE_TRIAL = {"recipe_id": recipe["recipe_id"], "filename": filename, "title": recipe.get("title") or "",
                     "fingerprint": engine.macro_fingerprint()}
    broadcast_status(f"🩹 복구 방법 '{recipe.get('title') or ''}'을(를) 적용했습니다. 🕘에서 되돌릴 수 있습니다.")
    broadcast_state_update()
    return {"status": "applied", "recipe": public, "summary": preview.get("summary"), "filename": filename}


def _with_recovery_suggestions(run: Dict[str, Any]) -> Dict[str, Any]:
    failure = run.get("failure") if isinstance(run, dict) else None
    if not isinstance(failure, dict) or not failure.get("recoverable"):
        return run
    suggestions = recovery_recipe_store.find(
        failure.get("signature") or "", str(run.get("macro") or ""), 3, legacy=[failure.get("legacy_signature")])
    run["recovery"] = {
        "ai_intervention_recommended": not bool(suggestions.get("recipes")),
        "recipes": suggestions.get("recipes") or [],
        "rule": "저장된 복구 방법이 없고 recoverable=true일 때만 AI 복구를 요청하세요.",
    }
    return run

class AgentRunRequest(BaseModel):
    macro: str = "current"
    variables: Optional[Dict[str, _StrictNumber]] = None
    inputs: Optional[Dict[str, Any]] = None
    mode: str = "live"
    success_conditions: Optional[List[str]] = None
    output_schema: Optional[Dict[str, Any]] = None
    wait: StrictBool = False
    timeout_seconds: _AgentWaitSeconds = 300.0
    detail: str = "compact"
    recovery_recipe_id: Optional[str] = None

class AgentSignalRequest(BaseModel):
    name: str
    status: str = "ok"
    message: str = ""

class AgentDecisionRequest(BaseModel):
    checkpoint_id: str
    # boolean 판단의 답(예전 그대로). number/text/choice 판단은 value로 답한다(4.0c).
    detected: Optional[StrictBool] = None
    value: Optional[Union[StrictBool, StrictInt, StrictFloat, StrictStr]] = None
    # 판단할 수 없으면 true - '아니오'가 아니라 판단 실패로 처리된다.
    cannot_decide: StrictBool = False
    message: str = ""
    values: Optional[Dict[str, Any]] = None

class AgentWorkflowValidateRequest(BaseModel):
    script: str

class AgentWorkflowCreateRequest(BaseModel):
    name: str
    script: str
    overwrite: StrictBool = False
    metadata: Optional[Dict[str, Any]] = None
    expected_fingerprint: Optional[str] = None

class AgentSimpleWorkflowSaveRequest(BaseModel):
    name: str
    steps: List[Dict[str, Any]]
    inputs: Optional[Dict[str, Any]] = None
    variables: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None
    overwrite: StrictBool = False
    expected_fingerprint: Optional[str] = None

class AgentWorkflowPatchRequest(BaseModel):
    patch: str
    expected_fingerprint: str

class AgentWorkflowMetadataRequest(BaseModel):
    metadata: Dict[str, Any]

class AgentWorkflowRunRequest(BaseModel):
    workflow: str
    inputs: Optional[Dict[str, Any]] = None
    wait: StrictBool = True
    timeout_seconds: _AgentWaitSeconds = 300.0
    mode: str = "live"
    detail: str = "compact"
    recovery_recipe_id: Optional[str] = None

class AgentHeartbeatRequest(BaseModel):
    client_id: str
    protocol_version: str = "2025-03-26"
    tool_count: _NonNegativeStrictInt = 0
    bridge_fingerprint: Optional[str] = None
    bridge_profile: str = "full"

class AgentUsageRequest(BaseModel):
    event_id: Optional[str] = None
    workflow_id: str
    workflow_fingerprint: Optional[str] = None
    run_id: Optional[str] = None
    session_id: Optional[str] = None
    phase: str
    provider: Optional[str] = None
    model: Optional[str] = None
    input_tokens: int = Field(default=0, ge=0, strict=True)
    output_tokens: int = Field(default=0, ge=0, strict=True)
    cached_input_tokens: int = Field(default=0, ge=0, strict=True)
    image_count: int = Field(default=0, ge=0, strict=True)
    image_pixels: int = Field(default=0, ge=0, strict=True)
    image_tokens: int = Field(default=0, ge=0, strict=True)
    agent_turns: int = Field(default=0, ge=0, strict=True)
    ai_calls: int = Field(default=0, ge=0, strict=True)
    recovery_calls: int = Field(default=0, ge=0, strict=True)
    estimated: bool = Field(default=False, strict=True)
    metadata: Optional[Dict[str, Any]] = None

class AgentRecordingBeginRequest(BaseModel):
    workflow_id: str
    cycle: Any = 0
    countdown_seconds: _RecordingCountdownSeconds = 3.0
    capture_key_up: StrictBool = False
    capture_mouse_move: StrictBool = False
    user_approved: StrictBool = False

class AgentRecordingApprovalRequest(BaseModel):
    approved: StrictBool

class AgentRecordingCommitRequest(BaseModel):
    drop_indices: Optional[List[_NonNegativeStrictInt]] = None
    action_name: Optional[str] = None

class AgentObserveRequest(BaseModel):
    region: Optional[List[StrictInt]] = None
    max_width: _ObserveWidth = 1280
    previous_perceptual_hash: Optional[str] = None
    unchanged_distance: _HashDistance = 2

class AgentHybridDecideRequest(BaseModel):
    question: str
    choices: List[str] = Field(min_length=2, max_length=8)
    expected_observation_id: str
    rules: Optional[List[Dict[str, Any]]] = None
    providers: Optional[List[str]] = None
    deadline_seconds: _StrictNumber = 120

class AgentHybridAnswerRequest(BaseModel):
    checkpoint_id: str
    choice: str

class AgentHybridActionRequest(BaseModel):
    command_id: str
    op: str
    expected_observation_id: Optional[str] = None
    by: Optional[str] = None
    role: Optional[str] = None
    target: Optional[str] = None
    target_ref: Optional[str] = None
    value: str = ""
    value_ref: Optional[str] = None
    url: str = ""
    url_ref: Optional[str] = None
    into: Optional[str] = None
    timeout_seconds: _StrictNumber = 10

class AgentHybridTracePreviewRequest(BaseModel):
    name: str

class AgentHybridTraceSaveRequest(BaseModel):
    name: str
    preview_token: str
    overwrite: StrictBool = False
    expected_fingerprint: Optional[str] = None
    acknowledge_linear_replay: StrictBool = False

class AgentCaptureAssetRequest(BaseModel):
    observation_id: str
    bbox: List[_StrictNumber] = Field(min_length=4, max_length=4)
    name: str = "화면 조건"

class AgentConditionCreateRequest(BaseModel):
    workflow_id: str
    expected_fingerprint: str
    name: str
    condition_type: str
    asset_ids: Optional[List[str]] = None
    texts: Optional[List[str]] = None
    search_regions: Optional[List[List[StrictInt]]] = None
    match_mode: str = "any"
    threshold: _ConditionThreshold = 0.8
    trigger_mode: str = "always"
    poll_interval: Optional[_ConditionPollSeconds] = None
    variable_name: Optional[str] = None
    variable_operator: str = "=="
    variable_value: _StrictNumber = 0.0
    time_mode: str = "once"
    scheduled_date: Optional[str] = None
    scheduled_time: Optional[str] = None
    weekdays: Optional[List[Union[StrictInt, str]]] = None   # daily의 요일(0=월~6=일). 없음 = 매일
    attach_to: str = "none"
    cycle: Any = 0
    is_background: StrictBool = False
    after_trigger: str = "resume"
    timeout: _NonNegativeStrictNumber = 0.0
    not_detected_action: str = "skip"

class AgentConditionTestRequest(BaseModel):
    workflow_id: str
    condition_name: str

class AgentRecoverySaveRequest(BaseModel):
    failure_signature: str
    workflow_id: str
    patch: str
    title: str = ""
    description: str = ""
    expected_fingerprint: str

class AgentRecoveryApplyRequest(BaseModel):
    workflow_id: str
    expected_fingerprint: str
    preview: StrictBool = True

class AgentConnectionPermissionsRequest(BaseModel):
    permissions: List[str]

def _best_heading(lines, needle):
    """`needle`이 들어간 제목 중 **설명하는 절**을 고른다. 없으면 None.

    이름 하나가 여러 제목에 나온다. `find_click`은 "좌표를 지어내지 마세요 —
    `find_click`을 쓰세요"(조언)와 "`find_click` — 🔍 화면 인식 클릭"(문법) 둘 다에
    나오는데, 위에서부터 찾으면 조언 쪽이 걸린다. 실제로 에이전트가 문법을 물었다가
    조언을 받고 "원하는 절이 아니었다"고 보고했다.

    제목이 그 이름으로 **시작하면** 그건 그 이름을 설명하는 절이다. 그걸 먼저 고른다."""
    folded = needle.casefold()
    best, best_score = None, -1
    for index, line in enumerate(lines):
        if not line.startswith("#") or folded not in line.casefold():
            continue
        title = line.lstrip("#").strip().lstrip("`").casefold()
        # 이름으로 시작 > 이름이 따옴표로 감싸여 등장 > 그냥 등장
        score = 2 if title.startswith(folded) else (1 if f"`{folded}`" in line.casefold() else 0)
        if score > best_score:
            best, best_score = index, score
    return best


def _workflow_metadata_guide():
    """create_workflow / set_workflow_metadata에 넘기는 형식.

    SCRIPT_FORMAT.md는 .ams 스크립트 문법만 다루므로 이 형식은 거기에 없다. 예전에는
    에이전트가 이걸 알아내려고 backend와 tests를 뒤졌다 - 문서에 없으니 소스가 유일한
    답이었다. 실제 정규화 코드(_normalize_metadata)와 같은 자리에서 유지해야 어긋나지
    않으므로, 필드 목록은 여기 한 곳에만 적는다."""
    return """# 매크로 메타데이터 (create_workflow / set_workflow_metadata)

`.ams` 스크립트와 **별개**로 넘기는 정보입니다. 전부 선택 항목이고, 빠뜨리면 기본값이 들어갑니다.

| 필드 | 형식 | 뜻 |
|---|---|---|
| `name` | 문자열 | 사용자가 부르는 이름. 없으면 파일 이름을 사용합니다 |
| `description` | 문자열 | 이 매크로가 무엇을 하는지 한두 문장 |
| `aliases` | 문자열 배열 | 사용자가 달리 부를 법한 이름들. `find_workflows` 검색에 쓰입니다 |
| `input_schema` | 객체 | 실행할 때 받을 입력. `{"파일경로": {"type": "path", "required": false, "default": "..."}}` |
| `output_schema` | 객체 | 실행 결과로 돌려줄 값의 형태 |
| `prerequisites` | 문자열 배열 | 실행 전에 갖춰져 있어야 하는 것 (예: "Chrome 로그인") |
| `ai_sections` | 배열 | AI 판단이 필요한 구간 표시 |
| `success_conditions` | 문자열 배열 | 성공 판정에 사용할 **조건 이름**. 스크립트에 실제로 있는 조건이어야 하고, `agent`/`signal` 종류는 사용할 수 없습니다 |
| `safety` | 문자열 | `normal` 또는 `confirmation_required`. 낮추거나 `success_conditions`에서 제외하면 직접 승인 모드에서는 사용자 승인을 기다립니다 |

주의: `success_conditions`에 스크립트에 없는 조건 이름을 입력하면 저장이 거부됩니다.
먼저 `validate_workflow`로 조건 이름을 확인하세요.
"""


def _agent_guide_section(section: Optional[str]):
    try:
        with open(SCRIPT_FORMAT_MD_PATH, 'r', encoding='utf-8') as f:
            text = f.read()
    except OSError as exc:
        raise WorkflowStoreError("guide_not_found", f"스크립트 가이드를 읽을 수 없습니다: {exc}", 404)
    requested = (section or "").strip().lower()
    if requested in ("full", "all", "전체"):
        return text
    lines_all = text.splitlines()
    headings = [line for line in lines_all if line.startswith("#")]
    contents = (
        "# RUNNIVE Script 가이드 목차\n\n"
        "section에 아래 제목 중 하나를 추가하면 그 절만 반환합니다.\n"
        "`full`을 추가하면 전체를 반환합니다.\n\n"
        "**개별 문법을 찾을 때는 제목이 아니라 이름을 그대로 입력하세요.** "
        "`find_click`, `wait`, `retry`, `key`, `launch`처럼 표 안에 있는 항목도 "
        "그 항목이 들어 있는 절을 찾아 반환합니다.\n\n"
        "매크로 메타데이터(create_workflow에 넘기는 형식)는 `metadata`를 추가하세요.\n\n"
        + "\n".join(headings)
    )
    if not requested or requested in ("contents", "toc", "목차"):
        return contents
    if requested in ("metadata", "메타데이터", "workflow_metadata"):
        return _workflow_metadata_guide()
    aliases = {
        "quick": "빠른 시작", "action": "액션", "actions": "액션",
        "cycle": "사이클", "cycles": "사이클", "condition": "조건",
        "conditions": "조건", "trigger": "트리거", "triggers": "트리거",
        "variable": "변수", "variables": "변수", "sequence": "전체 실행",
        "syntax": "문법 기본",
    }
    needle = aliases.get(requested, requested)
    lines = text.splitlines()
    approximate = False
    start = _best_heading(lines, needle)
    if start is None:
        # 제목을 첫 낱말로 다시 찾아본다. "wait — 액션"처럼 있지도 않은 제목을 지어내
        # 물어보는 경우가 많은데, 실제로 알고 싶은 건 "wait"다.
        head_word = re.split(r"[\s—\-:·,/(]+", needle.strip(), maxsplit=1)[0]
        if head_word and head_word != needle:
            start = _best_heading(lines, head_word)
            approximate = start is not None
    if start is None:
        # 제목에 없다고 포기하지 않는다. `find_click`이나 `retry` 같은 개별 문법은 제목이
        # 아니라 표 한 줄로만 존재하므로, 본문 어디든 그 이름이 나오면 그 줄이 속한 절을
        # 돌려준다. 예전에는 여기서 404가 났고, 에이전트는 이름을 열세 번 찍어보다
        # 포기하고 SCRIPT_FORMAT.md를 통째로 읽었다.
        # 제목에 없다고 포기하지 않는다. `find_click`이나 `retry` 같은 개별 문법은 제목이
        # 아니라 표 한 줄로만 존재하므로, 본문 어디든 그 이름이 나오면 그 줄이 속한 절을
        # 돌려준다. 예전에는 여기서 404가 났고, 에이전트는 이름을 열세 번 찍어보다
        # 포기하고 SCRIPT_FORMAT.md를 통째로 읽었다.
        # 그냥 처음 나오는 줄을 잡으면 엉뚱한 곳이 걸린다. `key`처럼 흔한 낱말은
        # 아무 문장에나 나오는데, 문법을 설명하는 자리에서는 언제나 코드로 적혀 있다
        # (표의 `key "이름" <키>` 처럼). 그래서 백틱이 붙은 쪽을 먼저 찾는다.
        # 좁은 것부터 넓은 것 순으로 찾는다.
        #   `key "이름" ...`  <- 문장 문법. 이걸 원한 것이다
        #   `key=value`       <- 옵션 설명. 이름만 같을 뿐 다른 이야기다
        #   그냥 key          <- 아무 문장
        folded = needle.casefold()
        hit = None
        for pattern in (f"`{folded} ", f"`{folded}", folded):
            hit = next((i for i, line in enumerate(lines)
                        if pattern in line.casefold()), None)
            if hit is not None:
                break
        if hit is not None:
            start = next((i for i in range(hit, -1, -1) if lines[i].startswith("#")), None)
            approximate = start is not None
    if start is None:
        # 목차를 함께 준다. 못 찾았다고 돌려보내면 왕복이 한 번 더 늘 뿐이다.
        raise WorkflowStoreError(
            "guide_section_not_found",
            f"가이드 항목을 찾을 수 없습니다: {section}\n\n{contents}", 404)
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("#"):
            next_level = len(lines[i]) - len(lines[i].lstrip("#"))
            if next_level <= level:
                end = i
                break
    body = "\n".join(lines[start:end]).rstrip() + "\n"
    if approximate:
        # 정확히 일치하는 제목이 아니었다는 사실을 숨기면 안 된다. 엉뚱한 절을 받고도
        # 맞는 줄 알면 그걸 근거로 잘못된 스크립트를 쓴다.
        body = (f"> 참고: '{section}'과 정확히 일치하는 제목이 없어, 그 이름이 나오는 "
                f"아래 절을 대신 반환합니다. 원하는 내용이 아니면 section 없이 "
                f"목차를 조회하세요.\n\n") + body
    return body

@app.get("/api/agent/capabilities")
def agent_capabilities():
    try:
        return _workflow_store_or_error().capabilities()
    except WorkflowStoreError as exc:
        return _workflow_error(exc)

@app.get("/api/agent/authoring-guide")
def agent_authoring_guide(section: Optional[str] = None):
    try:
        return {"section": section or "contents", "guide": _agent_guide_section(section)}
    except WorkflowStoreError as exc:
        return _workflow_error(exc)


@app.get("/api/settings/agent-connections")
def list_agent_connections():
    try:
        result = agent_connections.list()
    except AgentConnectionError as exc:
        return _connection_error(exc)
    # 🔄 Ornel이 대신 껐다 켜 줄 수 있는 AI 앱(Claude Desktop·Codex 앱)이 지금 켜져 있는가 - 켜져 있을 때만
    # 줄에 다시 시작 단추를 보이고, 꺼져 있으면 "켜기만 하면 된다"고 말한다(backend/ai_app_restart.py).
    try:
        apps = ai_app_restart.running_apps()
    except Exception:
        apps = {}
    for client in result.get("clients") or []:
        app = apps.get(client.get("client_id"))
        if app:
            client["app_restart"] = app
    result["local_key"] = _local_key_state()
    return result


class LocalKeyRequest(BaseModel):
    unlock: bool = False
    capture: Optional[bool] = None


@app.post("/api/settings/local-key")
def update_local_key(req: LocalKeyRequest, request: Request):
    """🔑 명령줄 열쇠를 다시 열거나(전부 끊기 뒤) 화면 보기 허락을 거둔다. 앱 창에서만 - 열쇠를 가진 AI가 스스로 못 연다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    changes = {}
    if req.unlock:
        changes["locked"] = False
    if req.capture is not None:
        changes["capture"] = bool(req.capture)
    try:
        if changes:
            _set_local_key(**changes)
    except Exception:
        return JSONResponse(status_code=500, content={
            "status": "error", "code": "save_failed", "message": "설정을 저장하지 못했습니다."})
    return {"status": "ok", "local_key": _local_key_state()}


@app.post("/api/settings/agent-connections/{client_id}/connect")
def connect_agent(client_id: str, request: Request):
    # 연결을 만들고 열쇠를 내주는 일 - 비상 차단 뒤 셸이 있는 AI가 curl로 스스로 다시 연결하지 못하게 앱 화면에서만.
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return agent_connections.connect(client_id)
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.post("/api/settings/agent-connections/{client_id}/restart-app")
def restart_agent_app(client_id: str, request: Request):
    """🔄 AI 앱을 완전히 껐다 켠다(backend/ai_app_restart.py). Claude Desktop·Codex 앱은 창을 닫아도 트레이에 남아,
    '다시 시작하세요'를 따라 창만 닫았다 열면 새 연결을 읽지 않았다(2026-11-25 사용자 제보).
    앱 창에서만 - AI가 자기가 돌고 있는 앱을 끄거나, 원격에서 남의 작업을 멈추지 못하게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if client_id not in ai_app_restart.APPS:
        return {"status": "error", "message": "이 AI 앱은 직접 완전히 끄고 다시 켜 주세요."}
    return ai_app_restart.restart_app(client_id)


@app.delete("/api/settings/agent-connections/{client_id}")
def disconnect_agent(client_id: str):
    try:
        return agent_connections.disconnect(client_id)
    except AgentConnectionError as exc:
        return _connection_error(exc)
    except (OSError, ValueError) as exc:
        return _connection_error(AgentConnectionError("disconnect_failed", str(exc)))


@app.post("/api/settings/agent-hybrid/stop")
def local_stop_hybrid_session(request: Request = None):
    """🌐 AI 브라우저 작업을 사람이 끝낸다(앱 화면에서만, 3차 점검 D6)."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    if hybrid_sessions is None or not hybrid_sessions.has_active_session():
        return {"status": "ok", "stopped": False}
    try:
        result = hybrid_sessions.stop_active()
    except HybridSessionError as exc:
        return _hybrid_error(exc)
    broadcast_status("🌐 AI 브라우저 작업을 종료했습니다.")
    broadcast_state_update()
    return {"status": "ok", "stopped": True, "result": result}


@app.post("/api/settings/agent-connections/disconnect-all")
def disconnect_all_agent_connections(request: Request):
    """비상 차단: 연결된 AI를 하나씩 끊는 대신 한 번에 전부 끊는다.

    AI가 뭔가 이상하게 굴 때 사용자에게 필요한 건 "지금 당장 전부 멈추는 동작"이지,
    설정을 열어 연결마다 해제를 누르는 절차가 아니다. 두 가지를 함께 한다:
      1) 모든 연결 토큰 폐기 - 이후 요청은 재연결 전까지 전부 401로 막힌다.
      2) 지금 도는 AI 실행이 있으면 즉시 정지.
    승인 창(녹화·실행)과 같은 이유로 데스크톱 화면에서만 누를 수 있다 - 연결된 AI
    자신이 스스로를 다시 연결하려고 이 버튼을 흉내 낼 수 있으면 차단이 아니게 된다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        result = agent_connections.disconnect_all()
    except AgentConnectionError as exc:
        return _connection_error(exc)
    # 명령줄 열쇠도 잠근다(2026-12-01 보안 검토) - 예전엔 이 열쇠가 남아 '전부 끊기' 뒤에도 같은 계정의 AI가 파일에서
    # 읽어 계속 썼다. 화면 보기 허락도 거둔다. 다시 여는 길은 앱 창의 ⚙️ AI 연결뿐이다.
    try:
        _set_local_key(locked=True, capture=False)
        _rotate_agent_token()
        result["local_key_locked"] = True
    except Exception as exc:
        result.setdefault("failed", []).append({"client_id": "local", "message": f"명령줄 연결 키를 잠그지 못했습니다: {exc}"})
    stopped_run = False
    if agent_runtime is not None:
        try:
            stopped_run = bool(agent_runtime.stop_active())
        except Exception as exc:
            print(f"[Ornel] 비상 차단 중 실행 정지 실패: {type(exc).__name__}: {exc}")
    # AI가 시작한 다른 일도 함께 끝낸다(2026-11-26 디버깅) - 예전엔 실행만 멈춰, AI가 요청한 동작 녹화는 사용자가 치는
    # 글자를 계속 모았고 AI 브라우저 작업은 15분 동안 편집·캡처·예약을 막은 채 남았다.
    dropped_recording = stopped_browser = False
    try:
        dropped_recording = bool(agent_authoring is not None and agent_authoring.discard_active())
    except Exception as exc:
        print(f"[Ornel] 비상 차단 중 AI 녹화 버리기 실패: {type(exc).__name__}: {exc}")
    if hybrid_sessions is not None and hybrid_sessions.has_active_session():
        try:
            hybrid_sessions.stop_active()
            stopped_browser = True
        except Exception as exc:
            print(f"[Ornel] 비상 차단 중 AI 브라우저 작업 정지 실패: {type(exc).__name__}: {exc}")
    result["stopped_run"] = stopped_run
    result["dropped_recording"] = dropped_recording
    result["stopped_browser"] = stopped_browser
    also = [label for done, label in ((stopped_run, "실행 중이던 매크로"), (dropped_recording, "AI 녹화"),
                                      (stopped_browser, "AI 브라우저 작업")) if done]
    broadcast_status(
        f"🛑 AI 연결 {result['count']}개를 모두 해제했습니다"
        + (f" ({'·'.join(also)}도 종료했습니다)" if also else ""))
    if dropped_recording or stopped_browser:
        broadcast_state_update()
    return result


@app.post("/api/settings/agent-connections/{client_id}/test")
def test_agent_connection(client_id: str):
    try:
        return agent_connections.test(client_id)
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.post("/api/settings/agent-connections/{client_id}/permissions")
def set_agent_connection_permissions(client_id: str, req: AgentConnectionPermissionsRequest, request: Request):
    # 꺼 둔 권한(화면 확인 등)을 AI가 스스로 다시 켜지 못하게 앱 화면에서만.
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return agent_connections.update_permissions(client_id, req.permissions)
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.post("/api/settings/agent-connections/{client_id}/rotate-token")
def rotate_agent_connection_token(client_id: str, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return agent_connections.rotate_token(client_id)
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.get("/api/settings/agent-connections/diagnostics")
def agent_connection_diagnostics():
    try:
        return agent_connections.diagnostic_summary()
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.post("/api/settings/agent-connections/diagnostics/repair")
def repair_agent_connections(request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return agent_connections.repair()
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.get("/api/settings/agent-connections/config")
def generic_agent_connection_config():
    try:
        return agent_connections.configuration("generic")
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.get("/api/settings/agent-authoring/pending")
def local_pending_agent_recording():
    """Expose a consent request only to the trusted desktop settings surface."""
    try:
        return {"pending": _authoring_or_error().pending_approval()}
    except AuthoringError as exc:
        return _authoring_error(exc)


@app.post("/api/settings/agent-authoring/{session_id}/approval")
def local_approve_agent_recording(session_id: str, req: AgentRecordingApprovalRequest,
                                  request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        with _RUN_START_LOCK:
            return _authoring_or_error().approve_recording(session_id, req.approved)
    except AuthoringError as exc:
        return _authoring_error(exc)


@app.get("/api/settings/agent-run-approvals/pending")
def local_pending_agent_run_approval():
    """사람이 답해야 할 실행 요청. 조회에는 문을 걸지 않는다 - 브라우저가 동일 출처 GET에
    Origin을 붙이지 않아 앱 화면 자신이 막힌다. 막아야 하는 것은 조회가 아니라
    **승인을 누르는 행위**이고 그건 아래 POST에서 막는다."""
    try:
        return {"pending": agent_run_approvals.pending(),
                "count": agent_run_approvals.pending_count()}
    except RunApprovalError as exc:
        return _run_approval_error(exc)


class AgentRunApprovalAnswerRequest(BaseModel):
    approved: bool


@app.post("/api/settings/agent-run-approvals/{request_id}/approval")
def local_answer_agent_run_approval(request_id: str, req: AgentRunApprovalAnswerRequest,
                                    request: Request):
    """사용자의 답. 이 경로에는 연결별 토큰이 붙지 않으므로(/api/agent/* 가 아니다)
    연결된 AI가 자기 요청을 스스로 승인할 수 없다 - 녹화 승인과 같은 구조다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return agent_run_approvals.answer(request_id, bool(req.approved))
    except RunApprovalError as exc:
        return _run_approval_error(exc)


def _write_approval_error(exc: WriteApprovalError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )


def _agent_write_mode() -> str:
    return _normalize_write_mode(_load_app_settings().get("agent_write_mode"))


@app.get("/api/settings/agent-write-mode")
def local_get_agent_write_mode():
    return {"mode": _agent_write_mode(), "modes": list(AGENT_WRITE_MODES)}


class AgentWriteModeRequest(BaseModel):
    mode: str


@app.post("/api/settings/agent-write-mode")
def local_set_agent_write_mode(req: AgentWriteModeRequest, request: Request):
    """✍️ 직접 승인 / 오토. **앱 창에서만** 바꾼다 - AI가 이 값을 바꿀 수 있으면 승인 장치가 의미를 잃는다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if req.mode not in AGENT_WRITE_MODES:
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "invalid_mode", "message": f"알 수 없는 방식입니다: {req.mode}"})
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        cfg["agent_write_mode"] = req.mode
        try:
            _save_app_settings(cfg)
        except Exception as exc:
            print(f"[Ornel] AI 저장 방식 저장 실패: {exc}")
            return JSONResponse(status_code=500, content={
                "status": "error", "code": "save_failed",
                "message": "설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다."})
    broadcast_status("✍️ AI가 매크로를 저장·수정할 때: "
                     + ("내가 먼저 보고 승인합니다(직접 승인)." if req.mode == "approve" else "바로 저장합니다(오토)."))
    return {"status": "ok", "mode": req.mode}


class AgentToolProfileRequest(BaseModel):
    profile: str


@app.post("/api/settings/agent-tool-profile")
def local_set_agent_tool_profile(req: AgentToolProfileRequest, request: Request):
    """🧰 연결된 AI에게 보일 도구 범위(4차 점검 E1). **앱 창에서만** - AI가 자기 도구를 넓히지 못하게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if req.profile not in ("core", "full"):
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "invalid_profile", "message": f"알 수 없는 도구 범위입니다: {req.profile}"})
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        cfg["agent_tool_profile"] = req.profile
        try:
            _save_app_settings(cfg)
        except Exception:
            return JSONResponse(status_code=500, content={
                "status": "error", "code": "save_failed", "message": "설정을 저장하지 못했습니다."})
    broadcast_status("🧰 AI에게 표시할 도구: " + ("핵심만(가볍게)" if req.profile == "core" else "모든 도구")
                     + " - AI 앱(Claude 등)을 다시 켜면 적용됩니다.")
    return {"status": "ok", "profile": req.profile}


@app.get("/api/settings/agent-write-approvals/pending")
def local_pending_agent_write_approval():
    return {"pending": agent_write_approvals.pending(), "count": agent_write_approvals.pending_count()}


class AgentWriteApprovalAnswerRequest(BaseModel):
    approved: bool


@app.post("/api/settings/agent-write-approvals/{request_id}/approval")
def local_answer_agent_write_approval(request_id: str, req: AgentWriteApprovalAnswerRequest,
                                      request: Request):
    """사람의 답. 허락이면 AI가 보낸 그 요청 그대로 쓴다(그사이 파일이 바뀌었으면 쓰지 않는다)."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        entry = agent_write_approvals.answer(request_id, bool(req.approved))
    except WriteApprovalError as exc:
        return _write_approval_error(exc)
    name = entry.get("workflow") or ""
    if entry["status"] == "applied":
        # ✅ 허락 전에 돌려 본 실행은 저장될 모습의 동작 지문에 기록됐다. 저장된 파일이 정말 그 모습이면
        # 지금 버전의 상태로 그대로 보이고, 다르면(드문 경우) '확인 전'이다 - 거짓 '확인됨'은 생기지 않는다.
        entry["verification"] = _saved_verification(name)
        broadcast_status(f"✍️ AI가 요청한 '{name}' 저장을 승인해 저장했습니다(직전 모습은 🕘 버전에 남음).")
    elif entry["status"] == "failed":
        broadcast_status(f"✍️ '{name}'을(를) 저장하지 못했습니다: {(entry.get('error') or {}).get('message', '')}")
    else:
        broadcast_status(f"✍️ AI가 요청한 '{name}' 저장을 거절했습니다.")
    return entry


class AgentWriteTrialRequest(BaseModel):
    inputs: Dict[str, Any] = {}


@app.post("/api/settings/agent-write-approvals/{request_id}/trial")
def local_start_agent_write_trial(request_id: str, req: AgentWriteTrialRequest, request: Request):
    """✅ [▶ 허락 전에 한 번 돌려 보기] - 저장될 모습 그대로를 **실제로** 한 번 돌린다(마우스·키보드가 움직인다).

    앱 창에서 사람이 누른 것만 받는다. AI가 쓰는 /api/agent/*에는 이 길이 없다 - 허락 창은 AI가 몰래 넣은 명령이
    돌지 않게 하려고 있는 것이라, 승인 전 내용을 AI가 실제로 돌리면 그 문이 무너진다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if agent_runtime is None:
        return {"status": "error", "code": "not_ready", "message": "RUNNIVE가 아직 준비되지 않았습니다."}
    try:
        target = agent_write_approvals.trial_target(request_id)
        with _RUN_START_LOCK:
            if _ACTION_TEST_ACTIVE.is_set():
                raise AgentRuntimeError("run_conflict", "액션 테스트가 실행 중입니다. 끝난 뒤 다시 시도하세요.", 409)
            if _recording_active_or_starting():
                raise AgentRuntimeError("run_conflict", "화면 녹화 준비 또는 녹화 중에는 실행할 수 없습니다.", 409)
            auxiliary_conflict = _auxiliary_input_conflict()
            if auxiliary_conflict:
                raise AgentRuntimeError("run_conflict", auxiliary_conflict[1], 409)
            # 평소 ▶ 실행(start_engine)과 같다 - 본 창이 대상 프로그램을 가리면 매크로가 Ornel 창을 누른다.
            # 끝나면 _on_agent_lifecycle이 되살린다. 숨은 채 켜진 앱은 내릴 창이 없다.
            minimized = False
            if webview_window and not window_hidden_from_user:
                try:
                    _minimize_user_window()
                    minimized = True
                except Exception as exc:
                    print(f"[Ornel] 시험 실행 전 창 내리기 실패: {exc}")
            try:
                run = agent_runtime.start_run(
                    target["workflow"], engine, inputs=dict(req.inputs or {}), mode="live",
                    success_conditions=target["success_conditions"], inline_target=target["data"],
                    initiator="write_trial", human_trial=True)
            except Exception:
                if minimized:
                    _restore_user_window("승인 전 시험 실행")
                raise
            with _WRITE_TRIAL_LOCK:
                agent_write_approvals.start_trial(request_id, run["run_id"])
                early = _WRITE_TRIAL_EARLY.pop(run["run_id"], None)
                if early is not None:
                    agent_write_approvals.finish_trial(run["run_id"], early)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)
    except AgentRuntimeError as exc:
        return _agent_error(exc)
    return {"status": "trial_started", "run_id": run["run_id"]}


# 본 창을 닫기 시작했다(main_app._close_cleanup이 켠다). 그 뒤로는 창 보이기 부탁을 거절한다.
app_closing = False


@app.post("/api/app/show")
def local_show_app_window():
    """백그라운드로 떠 있는 본 창을 사용자 앞으로 가져온다.

    부르는 곳은 둘이다. 승인 알림 창의 [검토] 버튼과, 이미 Ornel이 떠 있는 상태에서
    사용자가 Ornel을 한 번 더 실행했을 때의 두 번째 프로세스(main_app.py). 뒤쪽은
    HTTP 라이브러리로 부르므로 Origin이 없다 - 그래서 여기에는 `_not_desktop_window`를
    걸지 않는다.

    걸지 않아도 되는 이유: 이 호출이 하는 일은 창을 보이게 하는 것뿐이고, 매크로·녹화·
    승인 어느 것에도 손대지 않는다. 연결된 AI가 이걸 불러봐야 얻는 것은 "사용자 화면에
    Ornel 창이 뜬다"뿐이라, 감출 정보도 넘길 권한도 없다. 승인을 대신 눌러주는 경로는
    지금도 `_not_desktop_window`가 막고 있고 그 경계는 그대로다."""
    global window_hidden_from_user
    if app_closing:
        # 닫는 중이다 - 창을 보였다고 답하면 새로 켠 Ornel이 물러나고 곧 이쪽도 꺼져 아무것도 안 남는다.
        return {"status": "error", "code": "closing", "message": "RUNNIVE를 닫는 중입니다."}
    window = webview_window or getattr(sys.modules.get('backend.server'), 'webview_window', None)
    app_notifier.hide_approval_notice()
    if window is None:
        return {"status": "error", "code": "no_window", "message": "표시할 창이 없습니다."}
    try:
        window.show()
        if _window_needs_restore():      # 떠 있는 최대화 창을 다시 열 때 최대화를 풀지 않는다
            window.restore()
    except Exception as exc:
        return {"status": "error", "code": "show_failed", "message": str(exc)}
    # 사용자가 창을 직접 열었다 - 이제부터는 백그라운드가 아니다. 이걸 안 끄면 녹화나
    # 좌표 캡처가 끝난 뒤 창이 돌아오지 않아, 이번엔 반대 방향의 고장이 된다.
    window_hidden_from_user = False
    hide_tray()                   # 창이 보이니 알림 영역 아이콘은 내린다(4차 점검 B7)
    return {"status": "ok", "shown": True}


@app.post("/api/app/approval-notice/close")
def local_close_approval_notice():
    """승인 알림 창을 닫는다. 알림 창 자신이 부른다(답을 했거나 대기가 사라졌을 때).

    알림을 닫는 것은 승인이 아니다. 대기 중인 요청은 Ornel 안에 그대로 남고, 사용자가
    나중에 창을 직접 열면 다시 보인다."""
    return {"status": "ok", "closed": app_notifier.hide_approval_notice()}


def _credential_error(exc: CredentialError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message})


class CredentialSaveRequest(BaseModel):
    name: str
    secret: str
    note: str = ""


@app.get("/api/settings/credentials")
def list_credentials():
    """이름과 설명만. **값은 어떤 경로로도 나가지 않는다.**

    저장한 본인에게도 다시 안 보여준다 - 화면에 띄우는 순간 스크린샷·화면 공유·
    어깨 너머로 새고, 그렇게 새는 것을 막으려고 여기 넣은 것이기 때문이다.
    잊어버렸으면 새 값으로 덮어쓰면 된다."""
    from .credentials import dpapi_available
    try:
        return {"credentials": credentials.list(), "encrypted": dpapi_available()}
    except CredentialError as exc:
        return _credential_error(exc)


@app.post("/api/settings/credentials")
def save_credential(req: CredentialSaveRequest, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return {"status": "saved", "credential": credentials.set(
            req.name, req.secret, note=req.note)}
    except CredentialError as exc:
        return _credential_error(exc)


@app.delete("/api/settings/credentials/{name:path}")     # 이름에 /를 쓸 수 있다('회사/메일') - path가 없으면 그 키만 삭제되지 않았다
def delete_credential(name: str, request: Request):
    # DELETE에는 브라우저가 Origin을 붙이므로 승인 경로와 같은 잣대를 쓸 수 있다.
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return {"status": "deleted" if credentials.delete(name) else "not_found"}
    except CredentialError as exc:
        return _credential_error(exc)


class MacroHotkeyRequest(BaseModel):
    macro: str
    combo: str = ""          # 비우면 그 매크로의 단축키를 지운다


class RunBehaviorRequest(BaseModel):
    key: str                      # macro_core.RUN_BEHAVIOR_KEYS 중 하나
    scope: str                    # "macro" = 이 매크로만, "all" = 모든 매크로 기본값, "follow" = 이 매크로만을 풀고 기본값 따르기
    value: Optional[bool] = None  # macro·all에서 새 값


def _macro_files_following(key):
    """저장한 매크로 가운데 key를 '모든 매크로 기본값'으로 따르는 것의 수(이 매크로만으로 바꾼 것은 빼고). 못 읽는 파일은 세지 않는다."""
    count = 0
    for name in _list_macro_files():
        path = os.path.join(SAVES_DIR, name)
        try:
            with open(path, encoding="utf-8-sig") as handle:
                text = handle.read()
            data = json.loads(text) if name.lower().endswith(".json") else script_format.parse_script(text)
        except Exception:
            continue
        if isinstance(data, dict) and key not in _macro_core.run_overrides_from(data):
            count += 1
    return count


@app.get("/api/settings/run-behavior")
def get_run_behavior(key: Optional[str] = None):
    """🆕 실행 중 동작: 모든 매크로 기본값과 지금 매크로의 '이 매크로만' 칸. key를 주면 그 칸을 따르는 저장된 매크로 수도."""
    result = {"defaults": _macro_core.run_defaults(), "overrides": engine.current_run_overrides(),
              "keys": list(RUN_BEHAVIOR_KEYS)}
    if key in RUN_BEHAVIOR_KEYS:
        result["following"] = _macro_files_following(key)
    return result


@app.post("/api/settings/run-behavior")
@_record_review_document_change()
def set_run_behavior(req: RunBehaviorRequest, request: Request):
    """🆕 실행 중 동작 한 칸을 이 매크로만 / 모든 매크로에 / 기본값 따르기로. 모든 매크로 기본값은 **앱 창에서만** -
    AI가 '잡으면 멈추기' 같은 안전 설정을 모든 매크로에서 몰래 끄지 못하게. 매크로 파일은 하나도 고치지 않는다
    (따르는 매크로는 열 때 새 기본값을 쓴다)."""
    if req.key not in RUN_BEHAVIOR_KEYS:
        return {"status": "error", "message": "알 수 없는 설정입니다."}
    if req.scope not in ("macro", "all", "follow") or (req.scope != "follow" and req.value is None):
        return {"status": "error", "message": "알 수 없는 요청입니다."}
    if req.scope == "all":
        blocked = _not_desktop_window(request)
        if blocked:
            return blocked
        with _APP_SETTINGS_LOCK:
            cfg = _load_app_settings()
            defaults = _saved_macro_run_defaults(cfg)
            defaults[req.key] = bool(req.value)
            cfg["macro_run_defaults"] = defaults
            try:
                _save_app_settings(cfg)
            except Exception:
                return {"status": "error", "message": "기본값을 저장하지 못했습니다."}
        _macro_core.set_run_defaults(defaults)
        save_snapshot()
        engine.clear_run_override(req.key)          # 열린 매크로도 새 기본값을 따른다
        message = "모든 매크로의 기본값을 변경했습니다"
    elif req.scope == "macro":
        save_snapshot()
        engine.set_run_override(req.key, bool(req.value))
        message = "이 매크로에만 적용했습니다"
    else:
        save_snapshot()
        engine.clear_run_override(req.key)
        message = "모든 매크로 기본값을 따릅니다"
    broadcast_status(message)
    broadcast_state_update()
    return {"status": "ok", "defaults": _macro_core.run_defaults(), "overrides": engine.current_run_overrides()}


@app.get("/api/settings/macro-hotkeys")
def get_macro_hotkeys():
    return {"hotkeys": dict(_load_app_settings().get("macro_hotkeys") or {})}


@app.post("/api/settings/macro-hotkeys")
def set_macro_hotkey(req: MacroHotkeyRequest, request: Request):
    """⌨ 매크로 하나에 단축키를 정하거나 지운다(4차 점검 D4). **앱 창에서만** - AI가 사용자 키에 매크로를 걸지 못하게."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    macro = os.path.basename(str(req.macro or "").strip())
    if not macro or not macro.lower().endswith((".json", ".ams")):
        return {"status": "error", "message": "저장된 매크로 파일 이름이 필요합니다."}
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        mapping = {k: v for k, v in dict(cfg.get("macro_hotkeys") or {}).items() if v != macro}
        combo = ""
        if (req.combo or "").strip():
            combo, problem = _check_extra_stop_hotkey(req.combo)
            if problem:
                return {"status": "error", "message": problem.replace("정지 키는", "단축키는")}
            taken = _hotkey_taken_by(combo, cfg, except_macro=macro)
            if taken:
                return {"status": "error", "message": taken}
            if len(mapping) >= MACRO_HOTKEYS_MAX:
                return {"status": "error", "message": f"매크로 단축키는 {MACRO_HOTKEYS_MAX}개까지 정할 수 있습니다."}
            mapping[combo] = macro
        cfg["macro_hotkeys"] = mapping
        try:
            _save_app_settings(cfg)
        except Exception:
            return {"status": "error", "message": "단축키를 저장하지 못했습니다."}
    if not SAFE_MODE:
        _register_macro_hotkeys(mapping)
        return {"status": "ok", "combo": combo, "hotkeys": mapping}
    # 🛟 안전 모드는 매크로 단축키를 끈 채 켠다(라운드 10). 예전엔 하나를 정하거나 지우면 **모든** 단축키가 다시 걸렸다.
    return {"status": "ok", "combo": combo, "hotkeys": mapping,
            "message": "안전 모드라 단축키는 저장만 했습니다. 다음에 일반 모드로 시작하면 적용됩니다."}


class ScheduleResumeRequest(BaseModel):
    macro: str = ""
    enabled: bool = True


def _schedule_resume_state():
    pending = _SCHEDULE_RESUME.get("macro")
    at = _SCHEDULE_RESUME.get("at")
    return {"macro": str(_load_app_settings().get("schedule_resume") or ""),
            "pending": pending, "seconds_left": max(0, int(round(at - time.time()))) if pending and at else None}


@app.get("/api/settings/schedule-resume")
def get_schedule_resume():
    return _schedule_resume_state()


@app.post("/api/settings/schedule-resume")
def set_schedule_resume(req: ScheduleResumeRequest, request: Request):
    """⏰ 로그인 뒤 예약 다시 켜기를 켜고 끈다. **앱 창에서만** - AI가 사람 없는 때 매크로가 저절로 돌게 하지 못하게.
    켤 때는 그 파일이 지금 저절로 켜도 되는 모양인지 바로 본다(안 되면 까닭을 돌려주고 켜지 않는다). 한 번에 매크로 하나."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    macro = os.path.basename(str(req.macro or "").strip())
    with _APP_SETTINGS_LOCK:
        cfg = _load_app_settings()
        if req.enabled:
            problem = _schedule_resume_problem(macro)
            if problem:
                return {"status": "error", "message": f"로그인 뒤 다시 켜기를 켜지 못했습니다 - {problem}."}
            cfg["schedule_resume"] = macro
        elif not macro or cfg.get("schedule_resume") == macro:
            cfg["schedule_resume"] = ""
            _SCHEDULE_RESUME["cancel"].set()          # 알리고 기다리는 중이면 그것도 그만둔다
        try:
            _save_app_settings(cfg)
        except Exception:
            return {"status": "error", "message": "설정을 저장하지 못했습니다."}
    return {"status": "ok", **_schedule_resume_state()}


@app.post("/api/schedule/resume/cancel")
def cancel_schedule_resume(request: Request):
    """[이번엔 켜지 않기] - 알리고 기다리는 중인 이번 다시 켜기만 그만둔다(설정은 그대로, 다음 로그인 때 다시)."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if not _SCHEDULE_RESUME.get("macro"):
        return {"status": "ok", "cancelled": False}
    _SCHEDULE_RESUME["cancel"].set()
    return {"status": "ok", "cancelled": True}


# --- 🤖 창 없이 묻는 AI 판단 (backend/headless_judge.py) ---
#
# 설정은 앱 설정과 따로 headless_judge.json에 둔다: {claude_cli: {enabled, path, model}, codex_cli: {...},
# local_ai: {enabled, url, model}, timeout_seconds}. 처음엔 모두 꺼져 있다 - CLI는 켜는 순간부터 판단 화면이 그 AI
# 회사로 나가고, PC 안 AI는 이 PC 주소로만 보낸다.

HEADLESS_JUDGE_PATH = os.path.join(DATA_DIR, "headless_judge.json")
_HEADLESS_JUDGE = None


def _load_headless_judge_settings():
    try:
        with open(HEADLESS_JUDGE_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _judgment_capture(region=None, **options):
    """판단 질문 사진 - 알림과 같은 가리기를 거친다(5차 점검 A2)."""
    from .notifier import capture_judgment_png
    return capture_judgment_png(_load_notify_config(), region, **options)


def _mask_failure_screenshot(image):
    from .notifier import masked_copy_of_full_screen
    return masked_copy_of_full_screen(image, _load_notify_config())


failure_package.screenshot_masker = _mask_failure_screenshot


def _telegram_capture(region=None):
    # 못 찍거나 못 가리면 사진 없이 글만 보낸다 - 안 가린 사진을 내보내지 않는다.
    try:
        return _judgment_capture(region, messenger=True)
    except Exception:
        return None


class _MaskedScreenCapture:
    """AI가 보는 화면(observe_screen·체크포인트)도 가리기를 거치게 끼우는 자리. 나머지는 screen_capture 그대로."""

    def __getattr__(self, name):
        from . import screen_capture
        return getattr(screen_capture, name)

    def grab_screen(self, region=None, window=None):
        from .notifier import masked_grab_judgment
        return masked_grab_judgment(_load_notify_config(), region, window)


def _note_ai_photo_sent(raw, region, window=None):
    """📤 연결된 AI에게 간 화면 사진도 밖으로 보낸 기록에 남긴다(5차 점검 B3) - 내용 없이."""
    from . import outbound_log
    import judgment
    outbound_log.record(f"연결된 AI({_connection_label(_agent_connection_context.get())})", "AI가 본 화면",
                        photo=judgment.photo_label({"capture_region": region, "capture_window": window}),
                        size=len(raw), ok=True)


def _headless_judge():
    global _HEADLESS_JUDGE
    if _HEADLESS_JUDGE is None:
        _HEADLESS_JUDGE = HeadlessJudge(_load_headless_judge_settings, capture=_judgment_capture, scrub=scrub_outgoing, log=broadcast_status)
    return _HEADLESS_JUDGE


class HeadlessJudgeSettingsRequest(BaseModel):
    provider: Optional[str] = None
    enabled: Optional[bool] = None
    path: Optional[str] = None
    model: Optional[str] = None
    url: Optional[str] = None
    timeout_seconds: Optional[float] = None


class HeadlessJudgeTestRequest(BaseModel):
    provider: str


@app.get("/api/settings/headless-judge")
def headless_judge_status(refresh: bool = False):
    return _headless_judge().status(refresh=refresh)


@app.post("/api/settings/headless-judge")
def headless_judge_save(req: HeadlessJudgeSettingsRequest, request: Request):
    # 화면을 AI 회사로 보내는 길을 켜는 것은 사용자만 한다(연결된 AI가 대신 켜지 못하게).
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    settings = _load_headless_judge_settings()
    if req.provider is not None:
        if req.provider not in HEADLESS_PROVIDERS:
            return JSONResponse(status_code=400, content={"status": "error", "code": "unknown_provider",
                                                          "message": "알 수 없는 실행기입니다."})
        item = dict(settings.get(req.provider) or {})
        if req.enabled is not None:
            item["enabled"] = bool(req.enabled)
        if req.path is not None:
            path = req.path.strip().strip('"')
            if path and not os.path.isfile(path):
                return JSONResponse(status_code=400, content={"status": "error", "code": "path_not_found",
                                                              "message": "그 경로에 실행 파일이 없습니다."})
            item["path"] = path
        if req.model is not None:
            item["model"] = req.model.strip()[:80]
        if req.url is not None:
            if req.provider != "local_ai":
                return JSONResponse(status_code=400, content={"status": "error", "code": "bad_field",
                                                              "message": "주소는 PC 안 AI에만 입력합니다."})
            try:
                from .headless_judge import local_base_url
                item["url"] = local_base_url(req.url) if req.url.strip() else ""
            except JudgeError as exc:
                return JSONResponse(status_code=400, content={"status": "error", "code": "bad_url",
                                                              "message": exc.message})
        settings[req.provider] = item
    if req.timeout_seconds is not None:
        settings["timeout_seconds"] = max(15.0, min(float(req.timeout_seconds), 600.0))
    try:
        _atomic_write_json(HEADLESS_JUDGE_PATH, settings, indent=1)
    except OSError as exc:
        print(f"[Ornel] 창 없이 질문 설정 저장 실패: {exc}")
        return {"status": "error", "code": "settings_write_failed",
                "message": "설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다."}
    _headless_judge().forget_status()
    return _headless_judge().status(refresh=True)


@app.post("/api/settings/headless-judge/test")
def headless_judge_test(req: HeadlessJudgeTestRequest, request: Request):
    """설정 화면의 '시험 질문'. **실제 화면 대신 Ornel이 그린 시험 그림**을 보낸다(4 + 3 = ?).
    시험하려고 사용자의 화면을 밖으로 보내지 않는다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    if req.provider not in HEADLESS_PROVIDERS:
        return JSONResponse(status_code=400, content={"status": "error", "code": "unknown_provider",
                                                      "message": "알 수 없는 실행기입니다."})

    def sample_image(_region):
        from PIL import Image, ImageDraw, ImageFont
        image = Image.new("RGB", (460, 160), "white")
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 40)
        except OSError:
            font = ImageFont.load_default()
        draw.text((24, 50), "RUNNIVE 시험: 4 + 3 = ?", fill="black", font=font)
        import io
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    judge = _headless_judge()
    probe = HeadlessJudge(judge.settings_getter, capture=sample_image, scrub=scrub_outgoing)
    payload = {"checkpoint_id": "test", "prompt": "이미지 속 계산의 답은 얼마입니까?",
               "output": {"type": "number"}, "choices": ["예", "아니오"], "variables": {}}
    started = time.monotonic()
    try:
        status, value, reason = probe.ask(req.provider, payload)
    except JudgeError as exc:
        return {"ok": False, "status": exc.status, "message": exc.message,
                "seconds": round(time.monotonic() - started, 1)}
    ok = status == "decided" and isinstance(value, (int, float)) and float(value) == 7.0
    return {"ok": ok, "status": status, "value": value, "message": reason,
            "seconds": round(time.monotonic() - started, 1)}


@app.get("/api/settings/agent-repair/pending")
def local_pending_repair():
    """사람이 답해야 할 AI 수정안. 조회는 막지 않는다(앱 화면 자신이 읽는다)."""
    try:
        return {"pending": agent_repair.pending(), "count": agent_repair.pending_count()}
    except RepairError as exc:
        return _repair_error(exc)


class RepairAnswerRequest(BaseModel):
    proposal_id: str
    action: str          # "rehearse" | "apply" | "cancel"


@app.post("/api/settings/agent-repair/answer")
def local_answer_repair(req: RepairAnswerRequest, request: Request):
    """수정안에 답한다. **이 경로는 앱 화면에서만 부를 수 있다.**

    AI가 낸 수정안을 AI가 승인할 수 있으면 확인 절차가 아니다 - 녹화 승인,
    첫 실행 승인과 같은 구조다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        with agent_repair.answering(req.proposal_id) as proposal:
            return _answer_agent_repair(req, proposal)
    except RepairError as exc:
        return _repair_error(exc)


def _answer_agent_repair(req: RepairAnswerRequest, proposal: dict):
    """Apply one already-claimed repair response while its store lock remains held."""
    workflow_id = proposal.get("workflow_id") or ""
    common = {"agent": proposal.get("connection") or "AI", "mode": proposal.get("mode"),
              "reason": proposal.get("reason"), "target": proposal.get("target"),
              "before": proposal.get("before"), "after": proposal.get("after"),
              "workflow_id": workflow_id}

    if req.action == "cancel":
        agent_repair.close(req.proposal_id, "cancelled")
        # 취소한 수정안이 '해결됨'으로 보이면 안 된다. 그래서 취소도 기록한다.
        warning = _record_agent_repair_history(
            proposal["failure_id"], dict(common, state="cancelled"))
        message = "AI 수정안을 취소했습니다. 매크로는 그대로입니다."
        if warning:
            message += " " + warning
        broadcast_status(message)
        result = {"status": "cancelled"}
        if warning:
            result["warning"] = warning
        return result

    if req.action == "rehearse":
        # 실제로 마우스를 움직이지 않고 흐름만 확인한다. 기존 리허설을 그대로 쓴다.
        try:
            preview = _workflow_store_or_error().preview_patch(
                workflow_id, proposal["patch"],
                expected_fingerprint=proposal["expected_fingerprint"])
        except WorkflowStoreError as exc:
            return _workflow_error(exc)
        result = {"at": time.time(), "preview": preview}
        agent_repair.note_rehearsal(req.proposal_id, result)
        return {"status": "rehearsed", "preview": preview}

    if req.action != "apply":
        return {"status": "error", "code": "unknown_action",
                "message": f"알 수 없는 동작입니다: {req.action}"}

    # 적용. 버전은 workflow_store.before_write가 알아서 남긴다(프롬프트 3에서 연결됨).
    try:
        applied = _workflow_store_or_error().patch(
            workflow_id, proposal["patch"],
            expected_fingerprint=proposal["expected_fingerprint"])
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    agent_repair.close(req.proposal_id, "applied")
    versions = []
    try:
        versions = workflow_versions.list(workflow_id)
    except VersionError:
        pass
    warning = _record_agent_repair_history(proposal["failure_id"], dict(
        common, state="applied", rehearsal=proposal.get("rehearsal"),
        version_id=versions[0]["id"] if versions else ""))
    message = f"🤖 AI 수정안을 '{workflow_id}'에 적용했습니다. 🕘에서 되돌릴 수 있습니다."
    if warning:
        message += " " + warning
    broadcast_status(message)
    broadcast_state_update()
    result = {"status": "applied", "workflow_id": workflow_id,
              "fingerprint": applied.get("fingerprint"),
              "restore_hint": "되돌리려면 저장 목록의 🕘를 누르세요."}
    if warning:
        result["warning"] = warning
    return result


def _record_agent_repair_history(failure_id: str, entry: dict) -> Optional[str]:
    """Keep an auxiliary history failure from contradicting an already-finished response."""
    try:
        # 최초 실패 패키지와 같은 마스킹 계약을 적용한다. AI가 사유·전후 값에
        # 사용자 경로나 저장된 자격증명을 되풀이해도 진단 파일에 원문을 남기지 않는다.
        safe_entry = diagnostics._sanitize_value(scrub_secrets(entry))
        agent_repair.record(failure_id, safe_entry)
        return None
    except Exception as exc:
        warning = f"실패 분석 이력은 저장하지 못했습니다: {exc}"
        print(f"[Ornel] {warning}")
        return warning


@app.get("/api/settings/agent-activity")
def local_agent_activity(runs: int = 50, workflows: int = 30):
    """AI가 무엇을 했는지 되돌아보는 화면이 읽는다.

    지표는 진작부터 쌓이고 있었는데(agent_metrics.sqlite3) 볼 방법이 없었다. 상태
    표시줄 메시지는 흘러가고 실행 로그는 글줄이라, "어젯밤에 AI가 뭘 했지"에 답할
    수 없었다. AI를 한 번도 안 썼으면 DB 파일 자체가 없으므로 has_data=False만 돌아온다."""
    try:
        return agent_metrics_store.overview(run_limit=runs, workflow_limit=workflows)
    except Exception as exc:
        print(f"[Ornel] AI 활동 조회 실패: {type(exc).__name__}: {exc}")
        return {"status": "error", "code": "activity_read_failed",
                "message": f"AI 활동 기록을 읽을 수 없습니다: {exc}"}


# ── 🪟 Ornel 창 안의 브라우저 ────────────────────────────────────────────────────
# 화면(도구 → 🪟 앱 브라우저 탭)이 부른다. 매크로 구조를 건드리지 않으므로 실행 중 편집 잠금
# (EDIT_LOCKED_PATHS)에 넣지 않는다 - 매크로가 도는 동안에도 사용자는 그 페이지를 보고 만질 수 있다.

def _app_browser_error(exc):
    if isinstance(exc, AppBrowserError):
        return {"status": "error", "code": exc.code, "message": exc.message}
    message = str(exc) or type(exc).__name__
    return {"status": "error", "code": "app_browser_failed",
            "message": f"RUNNIVE 안 브라우저 작업에 실패했습니다: {message}"}


@app.get("/api/app-browser/status")
def app_browser_status():
    return {"status": "ok", **app_browser.status(), "other_users_signed_in": _other_windows_users_signed_in()}


def _other_windows_users_signed_in() -> int:
    """이 PC에 **나 말고** 로그인해 있는 Windows 사용자 수(연결 끊김 포함). 공용 PC·원격 데스크톱 서버면 1 이상.

    RUNNIVE 브라우저의 조종 통로는 그 사람들의 프로그램도 붙을 수 있어(보안 점검 3번), 패널을 열 때 한 줄 알린다.
    모르면 0 - 알림만 빠질 뿐 아무것도 막지 않는다."""
    if os.name != "nt":
        return 0
    try:
        import ctypes
        from ctypes import wintypes
        wtsapi = ctypes.WinDLL("wtsapi32")

        class _SessionInfo(ctypes.Structure):
            _fields_ = [("SessionId", wintypes.DWORD), ("pWinStationName", wintypes.LPWSTR),
                        ("State", ctypes.c_int)]

        sessions = ctypes.POINTER(_SessionInfo)()
        count = wintypes.DWORD()
        if not wtsapi.WTSEnumerateSessionsW(None, 0, 1, ctypes.byref(sessions), ctypes.byref(count)):
            return 0
        me = (os.environ.get("USERNAME") or "").casefold()
        mine = ctypes.windll.kernel32.ProcessIdToSessionId
        my_session = wintypes.DWORD()
        mine(os.getpid(), ctypes.byref(my_session))
        others = set()
        try:
            for i in range(count.value):
                info = sessions[i]
                if info.SessionId in (0, my_session.value) or info.State not in (0, 4):   # 0 Active · 4 Disconnected
                    continue
                buf, size = wintypes.LPWSTR(), wintypes.DWORD()
                if wtsapi.WTSQuerySessionInformationW(None, info.SessionId, 5, ctypes.byref(buf), ctypes.byref(size)):
                    user = (buf.value or "").casefold()
                    wtsapi.WTSFreeMemory(buf)
                    if user and user != me:
                        others.add(user)
        finally:
            wtsapi.WTSFreeMemory(sessions)
        return len(others)
    except Exception:
        return 0


class AppBrowserOpenRequest(BaseModel):
    url: Optional[str] = ""


@app.post("/api/app-browser/open")
def app_browser_open(req: AppBrowserOpenRequest):
    try:
        return {"status": "ok", **app_browser.open(req.url or "")}
    except Exception as exc:
        return _app_browser_error(exc)


@app.post("/api/app-browser/close")
def app_browser_close():
    try:
        return {"status": "ok", **app_browser.close()}
    except Exception as exc:
        return _app_browser_error(exc)


class AppBrowserPlaceRequest(BaseModel):
    # 앱 브라우저 탭의 칸 위치(본창 기준 **물리 픽셀** - 화면이 devicePixelRatio를 곱해 보낸다)
    x: int = 0
    y: int = 0
    w: int = 0
    h: int = 0
    visible: bool = False   # 탭을 보고 있고, 그 위에 뜬 창(설정·확인 창)이 없을 때만 True


@app.post("/api/app-browser/place")
def app_browser_place(req: AppBrowserPlaceRequest):
    """Ornel 안에 붙어 있는 브라우저를 칸 위에 맞춘다. Ornel 화면의 창(설정·확인 창)은 브라우저
    **밑에** 그려지므로(진짜 창이 HTML보다 늘 위다), 그런 창이 뜨면 화면이 visible=False를 보낸다."""
    try:
        return {"status": "ok", **app_browser.place(req.x, req.y, req.w, req.h, req.visible)}
    except Exception as exc:
        return _app_browser_error(exc)


class AppBrowserModeRequest(BaseModel):
    mode: str   # embedded | window


@app.post("/api/app-browser/mode")
def app_browser_mode(req: AppBrowserModeRequest):
    """"Ornel 안에 붙이기" ↔ "창으로 분리". 다음에 켤 때도 쓰도록 앱 설정에 기억한다."""
    try:
        status = app_browser.set_mode(req.mode)
    except Exception as exc:
        return _app_browser_error(exc)
    with _APP_SETTINGS_LOCK:
        try:
            cfg = _load_app_settings()
            cfg["app_browser_mode"] = req.mode
            _save_app_settings(cfg)
        except Exception as exc:
            print(f"[Ornel] 앱 브라우저 방식 저장 실패: {exc}")
    return {"status": "ok", **status}


@app.post("/api/app-browser/front")
def app_browser_front():
    app_browser.bring_to_front()
    return {"status": "ok", **app_browser.status()}


# ── ⋮ 메뉴 ──────────────────────────────────────────────────────────────────
# 사람이 패널 메뉴로 하는 일이라 Ornel 화면에서만 받는다(_not_desktop_window).

@app.post("/api/app-browser/external")
def app_browser_external(request: Request):
    """지금 페이지를 사용자의 기본 브라우저로 연다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    url = app_browser.current_url()
    if not url.startswith(("http://", "https://", "file:///")):
        return {"status": "error", "code": "no_page", "message": "기본 브라우저로 열 페이지가 없습니다."}
    try:
        os.startfile(url)
    except OSError as exc:
        return {"status": "error", "code": "open_failed", "message": f"기본 브라우저를 열지 못했습니다: {exc}"}
    return {"status": "ok", "url": url}


@app.post("/api/app-browser/screenshot")
def app_browser_screenshot(request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return {"status": "ok", "path": app_browser.screenshot()}
    except Exception as exc:
        return _app_browser_error(exc)


@app.post("/api/app-browser/open-file")
def app_browser_open_file(request: Request):
    """HTML 파일을 골라 앱 브라우저로 연다. 파일 고르기 창은 Ornel 본창(pywebview)이 띄운다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    win = globals().get("webview_window")
    if win is None:
        return {"status": "error", "code": "no_window", "message": "파일을 선택할 창을 열 수 없습니다."}
    try:
        import webview
        picked = win.create_file_dialog(
            webview.OPEN_DIALOG, allow_multiple=False,
            file_types=native_text.tr_types(("HTML 파일 (*.html;*.htm)", "모든 파일 (*.*)")))
    except Exception as exc:
        return {"status": "error", "code": "dialog_failed", "message": f"파일 선택 창을 열지 못했습니다: {exc}"}
    if not picked:
        return {"status": "ok", "cancelled": True, **app_browser.status()}
    path = picked[0] if isinstance(picked, (list, tuple)) else picked
    try:
        from pathlib import Path
        return {"status": "ok", **app_browser.open_local_file(Path(path).resolve().as_uri())}
    except Exception as exc:
        return _app_browser_error(exc)


class AppBrowserViewportRequest(BaseModel):
    preset: str   # responsive | mobile | tablet


@app.post("/api/app-browser/viewport")
def app_browser_viewport(req: AppBrowserViewportRequest):
    try:
        return {"status": "ok", **app_browser.set_viewport(req.preset)}
    except Exception as exc:
        return _app_browser_error(exc)


@app.post("/api/app-browser/clear-data")
def app_browser_clear_data(request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return {"status": "ok", **app_browser.clear_data()}
    except Exception as exc:
        return _app_browser_error(exc)


# ── 🌐 브라우저 패널의 서버 목록 ─────────────────────────────────────────────────
# 명령을 실행하는 기능이다. 목록을 고치고 켜는 것은 **Ornel 화면에서만**(_not_desktop_window) -
# 연결된 AI가 목록에 명령을 넣고 스스로 켜는 길을 막는다. 끄기는 해가 없어서 막지 않는다.

def _web_server_error(exc):
    if isinstance(exc, WebServerError):
        return {"status": "error", "code": exc.code, "message": exc.message}
    return {"status": "error", "code": "web_server_failed", "message": f"서버 작업에 실패했습니다: {exc}"}


@app.get("/api/web-servers")
def web_servers_list():
    try:
        return {"status": "ok", "servers": web_servers.list(), "notice": web_servers.notice}
    except WebServerError as exc:
        return _web_server_error(exc)


class WebServerSaveRequest(BaseModel):
    id: Optional[str] = None
    name: str
    url: str
    command: Optional[str] = ""
    cwd: Optional[str] = ""


@app.post("/api/web-servers/save")
def web_servers_save(req: WebServerSaveRequest, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return {"status": "ok", "server": web_servers.save(req.model_dump())}
    except Exception as exc:
        return _web_server_error(exc)


class WebServerIdRequest(BaseModel):
    id: str


@app.post("/api/web-servers/delete")
def web_servers_delete(req: WebServerIdRequest, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        web_servers.delete(req.id)
        return {"status": "ok"}
    except Exception as exc:
        return _web_server_error(exc)


@app.post("/api/web-servers/start")
def web_servers_start(req: WebServerIdRequest, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return {"status": "ok", "server": web_servers.start(req.id)}
    except Exception as exc:
        return _web_server_error(exc)


@app.post("/api/web-servers/stop")
def web_servers_stop(req: WebServerIdRequest):
    try:
        return {"status": "ok", "server": web_servers.stop(req.id)}
    except Exception as exc:
        return _web_server_error(exc)


class AppBrowserNavigateRequest(BaseModel):
    action: str = "goto"   # goto | back | forward | reload
    url: Optional[str] = ""


@app.post("/api/app-browser/navigate")
def app_browser_navigate(req: AppBrowserNavigateRequest):
    try:
        return {"status": "ok", **app_browser.navigate(req.action, req.url or "")}
    except Exception as exc:
        return _app_browser_error(exc)


@app.get("/api/settings/agent-library")
def local_agent_library(limit: int = 50):
    """AI가 만들어 둔 것을 **사람이** 훑어보는 목록 - 작업(설명·부르는 말·입력값)과 복구 방법.

    둘 다 AI 도구(find_workflows / find_recovery_recipes)로만 읽혔다. 사용자는 AI가 무엇을
    저장해 뒀는지, "○○ 해줘"라고 하면 어느 작업이 불리는지 확인할 방법이 없었다.
    읽기만 한다 - 고치기·지우기는 AI 도구와 스크립트 모드 몫이다."""
    result = {"workflows": [], "recipes": [], "recipe_count": 0}
    errors = []
    if workflow_store is not None:
        try:
            for item in workflow_store.find("", limit)["workflows"]:
                schema = item.get("input_schema") or {}
                result["workflows"].append({
                    "id": item.get("id"), "name": item.get("name"),
                    "description": item.get("description") or "",
                    "aliases": list(item.get("aliases") or [])[:6],
                    "inputs": sorted(schema) if isinstance(schema, dict) else [],
                    "safety": item.get("safety") or "normal",
                    "updated_at": item.get("updated_at"),
                    # ✅ 지금 버전이 실제 실행에서 결과 조건까지 통과했나(확인됨·최근 실패·끝까지만·확인 전)
                    "verification": _saved_verification(item.get("id")),
                })
        except WorkflowStoreError as exc:
            errors.append(exc.message)
    try:
        recent = recovery_recipe_store.recent(limit)
        result["recipe_count"] = recent["count"]
        for recipe in recent["recipes"]:
            result["recipes"].append({
                key: recipe.get(key) for key in (
                    "recipe_id", "title", "description", "workflow_id", "failure_signature",
                    "success_count", "failure_count", "last_applied_at", "updated_at")})
    except RecoveryRecipeError as exc:
        errors.append(exc.message)
    if errors:
        result["errors"] = errors
    return result


# ── 에이전트 설명서(Agent Skills) ─────────────────────────────────────────────
# Ornel 매크로를 Claude Code·Codex가 읽는 SKILL.md로 알려 둔다(backend/agent_skills.py). 다른 AI 앱의 폴더에
# 쓰므로 앱 창에서 사람이 누른 요청만 받는다(_not_desktop_window). 설명서 글은 AI 회사 모델에 들어가니 미리 보여 준다.
class AgentSkillsRequest(BaseModel):
    workflow_ids: List[StrictStr] = []
    targets: List[StrictStr] = []


class AgentSkillPreviewRequest(BaseModel):
    workflow_id: StrictStr


def _agent_skills():
    from app_identity import stable_launch_command
    from .agent_skills import AgentSkillManager
    return AgentSkillManager(_workflow_store_or_error(), lambda: stable_launch_command(BASE_DIR))


def _agent_skills_call(fn, *args):
    from .agent_skills import AgentSkillError
    try:
        return dict(fn(*args), status="ok")
    except AgentSkillError as exc:
        return {"status": "error", "code": exc.code, "message": exc.message}
    except OSError as exc:
        return {"status": "error", "code": "write_failed", "message": f"설명서 폴더에 쓰지 못했습니다: {exc}"}


@app.post("/api/settings/agent-skills")
def local_agent_skills_status(request: Request):
    denied = _not_desktop_window(request)
    return denied or _agent_skills_call(lambda: _agent_skills().status())


@app.post("/api/settings/agent-skills/preview")
def local_agent_skills_preview(req: AgentSkillPreviewRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _agent_skills_call(lambda: _agent_skills().preview(req.workflow_id))


@app.post("/api/settings/agent-skills/install")
def local_agent_skills_install(req: AgentSkillsRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _agent_skills_call(lambda: _agent_skills().install(req.workflow_ids, req.targets))


@app.post("/api/settings/agent-skills/uninstall")
def local_agent_skills_uninstall(req: AgentSkillsRequest, request: Request):
    """Ornel이 만든 설명서 폴더만 휴지통으로 보낸다(표식 파일로 확인)."""
    denied = _not_desktop_window(request)
    return denied or _agent_skills_call(lambda: _agent_skills().uninstall(req.workflow_ids, req.targets))


# ── 💬 말로 작업 만들기·고치기 (backend/nl_builder.py) ─────────────────────────
# 켜 둔 창 없는 AI(Claude Code·Codex)에게 글만 보내 초안을 받고, 사람이 미리보기 뒤 저장·적용한다.
# 글이 AI 회사로 나가고 파일을 쓰므로 앱 창에서 사람이 누른 요청만 받는다.
_NL_BUILDER = None


def _nl_builder():
    global _NL_BUILDER
    if _NL_BUILDER is None:
        from .nl_builder import NaturalLanguageBuilder
        _NL_BUILDER = NaturalLanguageBuilder(
            _headless_judge(), _workflow_store_or_error,
            guide_getter=lambda: _agent_guide_section("full"), scrub=scrub_secrets)
    return _NL_BUILDER


class NlDraftRequest(BaseModel):
    provider: StrictStr
    request: StrictStr
    workflow_id: Optional[StrictStr] = None      # 있으면 고치기, 없으면 새로 만들기


class NlDraftActionRequest(BaseModel):
    draft_id: StrictStr
    name: Optional[StrictStr] = None


def _nl_call(fn):
    from .nl_builder import BuilderError
    try:
        return dict(fn(), status="ok")
    except BuilderError as exc:
        return dict({"status": "error", "code": exc.code, "message": exc.message}, **exc.extra)
    except WorkflowStoreError as exc:
        content = {"status": "error", "code": exc.code, "message": exc.message}
        if getattr(exc, "details", None):
            content["errors"] = exc.details
        return content


@app.post("/api/settings/nl-builder")
def local_nl_builder_status(request: Request):
    denied = _not_desktop_window(request)
    return denied or _nl_call(lambda: {"providers": _nl_builder().providers()})


@app.post("/api/settings/nl-builder/draft")
def local_nl_builder_draft(req: NlDraftRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    builder = _nl_builder()
    if req.workflow_id:
        return _nl_call(lambda: builder.draft_edit(req.provider, req.workflow_id, req.request))
    return _nl_call(lambda: builder.draft_create(req.provider, req.request))


@app.post("/api/settings/nl-builder/save")
def local_nl_builder_save(req: NlDraftActionRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    result = _nl_call(lambda: _nl_builder().save_create(req.draft_id, req.name))
    if result.get("status") == "ok":
        broadcast_status(f"💬 말로 만든 작업 '{result.get('id', '')}'을(를) 저장했습니다.")
    return result


@app.post("/api/settings/nl-builder/apply")
def local_nl_builder_apply(req: NlDraftActionRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    result = _nl_call(lambda: _nl_builder().apply_edit(req.draft_id))
    if result.get("status") == "ok":
        broadcast_status(f"💬 '{result.get('id', '')}'을(를) 수정했습니다. 🕘에서 되돌릴 수 있습니다.")
        broadcast_state_update()
    return result


class ManagedLoginRequest(BaseModel):
    url: str = ""


@app.post("/api/settings/managed-browser/login")
def local_managed_browser_login(req: ManagedLoginRequest, request: Request):
    """🧭 Ornel이 여는 Edge를 매크로 없이 열어, 사람이 로그인해 둘 수 있게 한다. 로그인은 그 전용 Edge 저장소에
    남아 다음 실행부터 유지된다. 예전엔 실행 중에만 그 창이 떠서, 미리 로그인할 길이 없었다(실행이 끝나면 닫힘)."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    url = str(req.url or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    with _RUN_START_LOCK:
        if _login_browser_active():
            return {"status": "ok", "already_open": True}
        conflict = _input_owner_conflict()
        if conflict:
            return {"status": "error", "code": conflict[0], "message": conflict[1]}
        stop = threading.Event()
        opened = threading.Event()
        _LOGIN_BROWSER["error"] = ""

        def work():
            from .managed_browser import ManagedBrowserRunner
            runner = ManagedBrowserRunner()
            runner.human = True             # 사이트의 확인 창은 사람이 고른다
            try:
                page = runner.open_page(url) if url else runner._page()
                opened.set()
                # 사람이 창을 닫거나 '닫기'를 누를 때까지 기다린다.
                while not stop.is_set():
                    context = runner._context
                    try:
                        if context is None or not context.pages:
                            break
                        # 그냥 쉬면(stop.wait) 창이 닫혔다는 신호를 못 받아, 사람이 창을 닫아도 매크로를 계속
                        # 시작할 수 없었다. Playwright로 쉬어야 신호가 온다.
                        context.pages[0].wait_for_timeout(300)
                    except Exception:
                        if not context.pages:
                            break           # 창이 닫혔다(탭 하나만 닫은 것이면 남은 탭으로 계속한다)
                        stop.wait(0.3)
            except Exception as exc:
                _LOGIN_BROWSER["error"] = f"Edge 창을 열지 못했습니다: {exc}"
                opened.set()
            finally:
                try:
                    runner.close()
                except Exception:
                    pass
                broadcast_event({"type": "login_browser_changed"})

        thread = threading.Thread(target=work, daemon=True, name="ornel-login-browser")
        _LOGIN_BROWSER.update(thread=thread, stop=stop)
        thread.start()
    opened.wait(40)
    if _LOGIN_BROWSER.get("error"):
        return {"status": "error", "code": "login_browser_failed", "message": _LOGIN_BROWSER["error"]}
    broadcast_event({"type": "login_browser_changed"})
    return {"status": "ok", "already_open": False}


class BrowserPickRequest(BaseModel):
    backend: str = "managed"     # managed(🧭 Edge 창) | app(🪟 Ornel 창 안 브라우저)
    url: str = ""


# 🎯 페이지에서 눌러 고르기의 진행 중인 것(하나만). 결과는 browser_pick_result 알림으로 화면에 간다.
_WEB_PICK: Dict[str, Any] = {"thread": None, "stop": None}


def _web_pick_active() -> bool:
    thread = _WEB_PICK.get("thread")
    return bool(thread is not None and thread.is_alive())


@app.post("/api/browser/pick")
def browser_pick_start(req: BrowserPickRequest, request: Request = None):
    """🎯 웹 단계의 대상을 페이지에서 눌러 고른다(backend/web_picker.py). 🧭면 고르기 전용 Edge 창을 연다 - 로그인용
    창과 같은 저장소라 로그인이 유지되고, 열려 있는 동안은 매크로를 시작할 수 없다(같은 자리를 쓴다). 🪟면 Ornel 창 안
    브라우저에서 고른다. 결과(또는 취소)는 browser_pick_result 알림으로 보낸다."""
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    backend = req.backend if req.backend in ("managed", "app") else None
    if backend is None:
        return {"status": "error", "message": "🎯 선택은 🧭 Edge 창이나 🪟 RUNNIVE 창 안 브라우저에서만 됩니다."}
    url = str(req.url or "").strip()
    if url and not re.match(r"^https?://", url, re.I) and not url.lower().startswith("file:"):
        url = "https://" + url
    if getattr(engine, "is_running", False):
        return {"status": "error", "message": "매크로 실행 중에는 선택할 수 없습니다. 끝난 뒤 다시 눌러 주세요."}
    if _web_pick_active():
        return {"status": "error", "message": "이미 선택하는 중입니다. 열린 창에서 선택하거나 Esc로 취소하세요."}
    stop = threading.Event()

    def finish(result=None, error=""):
        broadcast_event({"type": "browser_pick_result", "result": result, "error": error})
        try:                                     # 골랐으면 Ornel 창을 앞으로 - 채워진 칸을 바로 보게
            hwnd = _main_window_hwnd()
            if hwnd:
                window_utils.bring_own_window_front(hwnd)
        except Exception:
            pass

    if backend == "managed":
        with _RUN_START_LOCK:
            if _login_browser_active():
                return {"status": "error", "message": "로그인용 Edge 창이 열려 있습니다. 열려 있는 창을 닫은 뒤 다시 누르세요."}
            conflict = _input_owner_conflict()
            if conflict:
                return {"status": "error", "code": conflict[0], "message": conflict[1]}

            def work():
                from .managed_browser import ManagedBrowserRunner
                from .web_picker import pick_on_page
                runner = ManagedBrowserRunner()
                runner.human = True
                result, error = None, ""
                try:
                    page = runner.open_page(url) if url else runner._page()
                    result = pick_on_page(page, should_continue=lambda: not stop.is_set(), persist=True)
                except Exception as exc:
                    error = f"선택 창을 열지 못했습니다: {exc}"
                finally:
                    try:
                        runner.close()
                    except Exception:
                        pass
                    finish(result, error)
                    broadcast_event({"type": "login_browser_changed"})

            thread = threading.Thread(target=work, daemon=True, name="ornel-web-pick")
            # 로그인 창 자리에도 적어 둔다 - 열려 있는 동안 실행을 막는 검사(_auxiliary_input_conflict)가 그대로 걸린다.
            _LOGIN_BROWSER.update(thread=thread, stop=stop, error="")
            _WEB_PICK.update(thread=thread, stop=stop)
            thread.start()
        return {"status": "ok", "backend": backend}

    def app_work():
        from .web_picker import pick_on_page
        result, error = None, ""
        try:
            if url:
                app_browser.open(url)
            else:
                app_browser.open()
            result = app_browser._call(
                lambda: pick_on_page(app_browser._page(), should_continue=lambda: not stop.is_set()),
                timeout=330)
        except Exception as exc:
            error = getattr(exc, "message", None) or f"선택하지 못했습니다: {exc}"
        finally:
            finish(result, error)

    thread = threading.Thread(target=app_work, daemon=True, name="ornel-web-pick-app")
    _WEB_PICK.update(thread=thread, stop=stop)
    thread.start()
    return {"status": "ok", "backend": backend}


@app.post("/api/browser/pick/cancel")
def browser_pick_cancel(request: Request = None):
    denied = _not_desktop_window(request) if request is not None else None
    if denied:
        return denied
    stop = _WEB_PICK.get("stop")
    if stop is not None:
        stop.set()
    return {"status": "ok"}


@app.get("/api/settings/managed-browser/login")
def local_managed_browser_login_state():
    return {"open": _login_browser_active(), "error": _LOGIN_BROWSER.get("error") or ""}


@app.post("/api/settings/managed-browser/login/close")
def local_managed_browser_login_close(request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    stop = _LOGIN_BROWSER.get("stop")
    if stop is not None:
        stop.set()
    thread = _LOGIN_BROWSER.get("thread")
    if thread is not None:
        thread.join(timeout=10)
    return {"status": "ok", "open": _login_browser_active()}


@app.post("/api/settings/nl-builder/cancel")
def local_nl_builder_cancel(request: Request):
    denied = _not_desktop_window(request)
    return denied or _nl_call(lambda: _nl_builder().cancel())


@app.post("/api/settings/nl-builder/discard")
def local_nl_builder_discard(req: NlDraftActionRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _nl_call(lambda: (_nl_builder().discard(req.draft_id), {})[1])


class JudgmentHistoryClearRequest(BaseModel):
    condition_index: Optional[StrictInt] = None


@app.get("/api/judgment/history")
def judgment_history_summary():
    """지금 열린 매크로의 AI 판단 조건마다 최근 답 요약과 '졸업' 제안(조건 자리 → 요약). 값은 남기지 않은 것뿐이다."""
    if engine is None:
        return {"by_index": {}}
    found = judgment_history.summaries(getattr(engine, "macro_name", "") or "", list(getattr(engine, "conditions", []) or []))
    return {"by_index": {str(k): v for k, v in found.items()}}


@app.post("/api/judgment/history/clear")
def judgment_history_clear(req: JudgmentHistoryClearRequest, request: Request):
    """판단 기록 지우기(그 조건만, 또는 이 매크로 전부). 매크로 자체는 바뀌지 않는다."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    macro = getattr(engine, "macro_name", "") or "" if engine is not None else ""
    name = None
    if req.condition_index is not None:
        conds = list(getattr(engine, "conditions", []) or []) if engine is not None else []
        if not 0 <= req.condition_index < len(conds):
            return {"status": "error", "code": "not_found", "message": "조건을 찾을 수 없습니다."}
        name = conds[req.condition_index].get("name") or ""
    return {"status": "ok", "cleared": judgment_history.clear(macro, name)}


class JudgmentFixRequest(BaseModel):
    condition_index: StrictInt
    filename: str
    clear: bool = False


@app.post("/api/judgment/fix")
def judgment_fix(req: JudgmentFixRequest, request: Request):
    """📌 판단 굳히기 / 다시 AI에게 묻기.

    기록이 '늘 같은 답'을 보인 판단에 그 답을 적어 두면, 실행 때 AI·사람을 부르지 않고 그 답으로 간다.
    굳힐 답은 **서버가 기록에서 정한다**(화면이 보낸 값을 믿지 않는다). 저장된 매크로에서만, 저장하지 않은
    변경이 없을 때만 한다 - 바꾸기 직전 모습이 🕘 버전에 그대로 남아 되돌릴 수 있게."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    if engine is None or getattr(engine, "is_running", False):
        return {"status": "error", "message": "매크로가 실행 중입니다. 끝난 뒤 다시 눌러 주세요."}
    conds = list(getattr(engine, "conditions", []) or [])
    if not 0 <= req.condition_index < len(conds) or conds[req.condition_index].get("cond_type") != "agent":
        return {"status": "error", "code": "not_found", "message": "AI 판단 조건을 찾을 수 없습니다."}
    try:
        filename = _saved_macro_filename(req.filename)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    if _OPENED_FILE.get("name") != filename or not os.path.isfile(os.path.join(SAVES_DIR, filename)):
        return {"status": "error", "code": "not_saved",
                "message": "저장한 매크로에서만 고정할 수 있습니다. 먼저 저장해 주세요."}
    if engine.is_dirty():
        return {"status": "error", "code": "unsaved_changes",
                "message": "저장하지 않은 변경이 있습니다. 먼저 저장한 뒤 다시 눌러 주세요 "
                           "(고정하기 전 모습이 🕘 버전에 그대로 남도록)."}
    cond = engine.conditions[req.condition_index]
    before = cond.get("agent_fixed")
    if req.clear:
        if before is None:
            return {"status": "ok", "changed": False, "fixed": None}
        cond.pop("agent_fixed", None)
    else:
        summary = judgment_history.summaries(getattr(engine, "macro_name", "") or "", conds).get(req.condition_index)
        fixable = (summary or {}).get("fixable")
        if not fixable:
            return {"status": "error", "code": "not_fixable",
                    "message": "최근 기록이 항상 같은 답이 아니거나 답을 알 수 없어(숫자·텍스트 답은 지문만 저장합니다) 고정할 수 없습니다."}
        cond["agent_fixed"] = {"value": fixable["value"]}
    result = save_macro(SaveRequest(filename=filename))
    if not isinstance(result, dict) or result.get("status") != "saved":
        if before is None:
            cond.pop("agent_fixed", None)
        else:
            cond["agent_fixed"] = before
        return result if isinstance(result, dict) else {"status": "error", "message": "저장하지 못했습니다."}
    broadcast_status(f"📌 '{cond.get('name') or ''}' 판단을 " + ("다시 AI에게 질문합니다." if req.clear else "고정했습니다."))
    return {"status": "ok", "changed": True, "fixed": cond.get("agent_fixed"), "filename": filename}


@app.get("/api/settings/agent-run-approvals")
def local_list_agent_run_approvals():
    """이미 허락해 둔 목록. 사용자가 나중에 거둘 수 있어야 한다."""
    try:
        return {"approvals": agent_run_approvals.approvals()}
    except RunApprovalError as exc:
        return _run_approval_error(exc)


class AgentRunApprovalRevokeRequest(BaseModel):
    macro: str
    fingerprint: Optional[str] = None


@app.post("/api/settings/agent-run-approvals/revoke")
def local_revoke_agent_run_approval(req: AgentRunApprovalRevokeRequest, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        removed = agent_run_approvals.revoke(req.macro, req.fingerprint)
        return {"status": "revoked", "removed": removed}
    except RunApprovalError as exc:
        return _run_approval_error(exc)


# ── ⏰ 프롬프트 예약 ────────────────────────────────────────────────────
#
# **전부 앱 창에서만 부를 수 있다.** 이 예약은 사람이 안 보는 사이에 남의 창으로 키보드를
# 쓰는 일이라, 연결된 AI가 스스로 만들거나 지금 쏘게 두면 안 된다 - 실행 승인·녹화 승인과
# 같은 자리다(backend/prompt_scheduler.py의 안전장치 설명 참고).

def _prompt_schedule_error(exc):
    if isinstance(exc, OSError):            # 디스크가 찼거나 백신·동기화 프로그램이 파일을 붙잡았다
        exc = PromptScheduleError("schedule_store_write_failed", f"예약 목록을 저장하지 못했습니다: {exc}", 500)
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message},
    )


class PromptScheduleRequest(BaseModel):
    name: str = ""
    kind: str = "prompt"                  # prompt | prime
    enabled: Optional[bool] = None        # 안 보내면 새 예약은 켜고, 수정은 지금 켜짐·꺼짐을 그대로 둔다
    time: str = ""                        # "HH:MM"
    repeat: str = "daily"                 # daily | once
    date: str = ""                        # repeat=once일 때 "YYYY-MM-DD"
    window_title: str = ""
    process_name: str = ""
    text: str = ""
    via: str = "window"                   # window | claude_cli | codex_cli
    folder: str = ""                      # 터미널로 일을 이어 시킬 때: 그 대화가 있는 폴더
    allow_edits: bool = False             # 그 폴더 안 파일 고치기를 허용(사람이 켜야만)


class PromptScheduleEnabledRequest(BaseModel):
    enabled: StrictBool


def _send_schedule_by_terminal(schedule, job):
    """⏰ 창 없이 보내기 → 목록에 보일 결과 글. 켜 둔 터미널 AI에게만 보낸다(못 쓰면 예외)."""
    provider = schedule.get("via")
    if schedule.get("kind") == "prime":
        _headless_judge().prime(provider, schedule.get("text") or "", job=job)
        return "답을 받았습니다. 한도 시계가 돌기 시작했습니다."
    return str(scrub_secrets(_headless_judge().continue_work(
        provider, schedule.get("folder") or "", schedule.get("text") or "", job=job,
        allow_edits=schedule.get("allow_edits") is True)))[:300]


def pending_prompt_schedules(now=None):
    """앞으로 나갈 AI 이어가기 예약: 켜져 있고, 아직 전송 시각이 남은 것(지난 한 번짜리는 뺀다)."""
    now = now or datetime.now()
    return [item for item in prompt_schedules.list()
            if item.get("enabled", True) and next_run_at(item, now) is not None]


def closing_notice(now=None):
    """창을 닫기 전에 물어볼 (제목, 본문). 물을 것이 없으면 None. main_app.py의 on_closing이 쓴다.

    **매크로 변경과 AI 이어가기 예약은 다른 이야기다.** 예약은 매크로 파일에 들어가지 않고 앱에 따로
    남는다(prompt_schedules.json) - 어떤 매크로를 열어도 그대로 보이고, 닫아도 사라지지 않는다.
    그런데 예전엔 닫을 때 "저장하지 않은 매크로 변경"만 물어서, 예약을 만든 사람이 "매크로를 저장해야
    예약이 남나?"라고 오해했다. 예약에 대해 알려야 할 것은 딱 하나다 - **앱이 꺼져 있으면 안 나간다.**
    둘 다 해당하면 창 하나에 같이 적는다(확인창을 두 번 연달아 띄우지 않는다).
    무엇을 물을지는 closing_state 한 곳이 정한다 - 화면 안 대화상자도 같은 판단을 읽는다(2026-11-26 디버깅)."""
    state = closing_state(now)
    dirty, relays, running = state["dirty"], state["relays"], state["running"]
    recording, pending = state["recording"], state["pending_record"]
    ai_running = state["ai_running"]
    # the page holds unsaved editor changes, even minimized.
    editing = _editor_session_active() and editor_last_action_type == "record"
    if not (dirty or relays or running or recording or pending or ai_running or editing):
        return None
    parts = []
    if editing:
        parts.append("저장하지 않은 녹화 편집은 사라집니다.")
    if ai_running:
        parts.append(f"터미널로 전송한 AI 작업이 {ai_running}개 실행 중입니다.\n닫으면 그 일도 정지합니다.")
    if running:
        parts.append("매크로가 실행 중입니다.\n닫으면 실행을 정지하고, 누르고 있던 키·마우스 버튼을 놓은 뒤 닫습니다.")
    if recording:
        parts.append(CLOSE_RECORDING_TEXT)
    if pending:
        parts.append(CLOSE_PENDING_RECORD_TEXT.format(n=pending))
    if dirty:
        parts.append("저장하지 않은 매크로 변경 사항이 있습니다.\n지금 닫으면 이 내용은 사라집니다.")
    if relays:
        parts.append(f"AI 이어가기 일정이 {relays}개 있습니다.\n"
                     "창을 닫아도 일정은 그대로 남아 있지만, RUNNIVE가 켜져 있지 않으면 "
                     "AI 이어가기는 작동하지 않습니다.")
    if editing or sum((dirty, bool(relays), running, recording, bool(pending), bool(ai_running))) > 1:
        title = "닫기 전에 확인하세요"
    elif ai_running:
        title = "AI 작업이 실행 중입니다"
    elif running:
        title = "매크로가 실행 중입니다"
    elif recording:
        title = "녹화 중입니다"
    elif pending:
        title = "녹화한 동작을 아직 추가하지 않았습니다"
    elif dirty:
        title = "저장하지 않은 변경이 있습니다"
    else:
        title = "AI 이어가기 일정이 있습니다"
    return title, "\n\n".join(parts) + "\n\n그래도 닫으시겠습니까?"


# ── 창 닫기 확인 (Ornel 화면 안의 대화상자) ────────────────────────────────
# 예전엔 Windows 기본 확인창("확인/취소")이었다. "확인"이 저장인지 버리기인지 알 수 없었고
# 앱 화면과도 어울리지 않았다. 이제 닫기(X·Alt+F4)가 오면 main_app.on_closing이 닫기를 멈추고
# 화면에 "저장하고 닫기 / 저장하지 않고 닫기 / 계속 편집"을 띄운다. 사용자가 고르면 화면이
# /api/app/close를 부르고, 그때 한 번만 통과시켜 창을 닫는다(저장은 화면의 기존 저장 기능이 한다 -
# 저장이 끝나기 전에는 닫지 않는다). 무엇을 물을지는 closing_notice와 같은 판단(엔진의 is_dirty)이다.
_close_confirmed = False
_close_requested_at = 0.0
_close_dialog_seen_at = 0.0


CLOSE_RECORDING_TEXT = "녹화 중입니다.\n닫으면 지금까지 녹화한 동작은 매크로에 추가하지 않고 버립니다."
CLOSE_PENDING_RECORD_TEXT = "녹화한 동작 {n}개를 아직 매크로에 추가하지 않았습니다(녹화 검토 중).\n닫으면 이 녹화는 버립니다."


def closing_state(now=None):
    """닫기 전에 알릴 것 - X·Alt+F4의 두 길(화면 안 대화상자, 화면이 없을 때의 기본 확인창)이 함께 읽는 한 곳.
    저장 안 한 매크로 변경, 남은 AI 이어가기 예약 수, 실행 중, 녹화 중(AI가 요청한 녹화 포함), 녹화 검토 중인 동작 수.
    예전엔 '실행 중'을 기본 확인창(closing_notice)에만 넣어, 화면이 연결된 평소에는 실행 중에 X를 누르면 묻지 않고
    닫혔고, 녹화 중·녹화 검토 중은 어느 쪽도 묻지 않아 녹화가 말없이 사라졌다(2026-11-26 디버깅)."""
    try:
        dirty = engine is not None and engine.is_dirty()
    except Exception:
        dirty = True
    try:
        relays = len(pending_prompt_schedules(now))
    except Exception:
        relays = 0
    try:
        running = _any_macro_running()
    except Exception:
        running = False
    try:
        recording = _recording_active_or_starting()
    except Exception:
        recording = False
    try:
        pending = len(getattr(engine, "_pending_record_steps", None) or [])
    except Exception:
        pending = 0
    return {"dirty": bool(dirty), "relays": relays, "running": bool(running), "recording": bool(recording),
            "pending_record": pending, "ai_running": _terminal_ai_running()}


def _terminal_ai_running():
    """⏰ 터미널로 보내 지금 도는 AI 일 개수. 앱을 닫으면 함께 끝난다 - 닫기 전에 알린다."""
    try:
        return len(prompt_scheduler.running_ids())
    except Exception:
        return 0


def consume_close_confirmation():
    """화면의 대화상자에서 "닫기"를 골랐으면 True - on_closing이 다시 묻지 않고 닫는다."""
    return _close_confirmed


def request_close_confirmation():
    """on_closing이 부른다. 앱 화면이 연결돼 있으면 화면에 닫기 확인을 띄우라고 알리고 True
    (그러면 on_closing은 이번 닫기를 멈춘다). 화면이 없거나 응답이 없으면 False - 그때는 예전
    기본 확인창을 쓴다. **어떤 경우에도 앱을 못 닫는 상태가 되면 안 된다**: 화면이 멈춰 대화상자가
    안 뜨면, 다시 X를 눌렀을 때 기본 확인창으로 넘어간다."""
    global _close_requested_at
    if not active_websockets:
        return False
    now = time.time()
    if _close_requested_at and _close_dialog_seen_at < _close_requested_at and now - _close_requested_at > 4.0:
        _close_requested_at = 0.0
        return False            # 앞서 띄우라고 했는데 화면이 대답하지 않았다
    _close_requested_at = now
    broadcast_ui_command("confirm_close")
    return True


@app.get("/api/app/closing_state")
def get_closing_state():
    global _close_dialog_seen_at
    _close_dialog_seen_at = time.time()
    return closing_state()


@app.post("/api/app/close")
def confirm_app_close():
    """화면의 닫기 확인에서 "저장하고 닫기"(저장 성공 뒤) 또는 "저장하지 않고 닫기"를 골랐다."""
    global _close_confirmed, webview_window
    if webview_window is None:
        webview_window = getattr(sys.modules.get('backend.server'), 'webview_window', None)
    if not webview_window:
        return {"status": "no_window"}          # 브라우저로 연 화면 - 닫을 앱 창이 없다
    _close_confirmed = True
    threading.Thread(target=webview_window.destroy, daemon=True).start()
    return {"status": "closing"}


class RelaunchRequest(BaseModel):
    safe_mode: StrictBool = False


def _self_launch_command(safe_mode):
    """이 앱을 다시 켜는 명령. exe로 묶였으면 자기 자신, 소스면 main_app.py."""
    if getattr(sys, "frozen", False):
        command = [sys.executable]
    else:
        command = [sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main_app.py")]
    return command + (["--safe-mode"] if safe_mode else [])


def _relaunch_env(safe_mode):
    """다시 켤 실행의 환경. **사람이 누른** 실행이다 - AI가 부른 숨은 실행·로그인 때 실행의 표시는 물려주지 않는다."""
    env = dict(os.environ)
    for name in ("ORNEL_LAUNCHED_BY_AGENT", "ORNEL_LAUNCH_REASON", "ORNEL_SAFE_MODE", "ORNEL_SAFE_MODE_REASON"):
        env.pop(name, None)
    if safe_mode:
        env["ORNEL_SAFE_MODE_REASON"] = "manual"
    return env


@app.post("/api/app/relaunch")
def relaunch_app(req: RelaunchRequest, request: Request):
    """🛟 안전 모드로 다시 켜기 / 보통으로 다시 켜기(2026-11-28). 명령 프롬프트 없이 안전 모드로 켜는 길이다.

    새 실행을 먼저 띄우고 이 창을 닫는다. 새 실행은 자물쇠를 못 잡아 기다리다(main_app._wait_for_running_instance) 이쪽이
    다 꺼지면 이어 켠다 - 닫는 중인 이쪽은 '창을 보여 달라'를 거절하므로(app_closing) 새 실행이 물러나지 않는다.
    이 창은 닫기 확인을 건너뛰고 닫히므로(_close_confirmed), ✕ 닫기가 묻는 것(closing_state)은 여기서 먼저 거절하고 까닭을
    알린다 - AI 이어가기 예약(relays)만 빼고: 곧 다시 켜지니 예약은 그대로 나간다. 예전엔 터미널로 보낸 AI 일(ai_running)을
    보지 않아, ✕는 '닫으면 그 일도 멈춥니다'라고 묻는데 다시 켜기는 묻지 않고 그 일을 끊었다(2026-11-29 디버깅 r27)."""
    global _close_confirmed, webview_window, app_closing
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    state = closing_state()
    if state["running"] or state["recording"] or state["pending_record"]:
        return {"status": "error", "code": "busy",
                "message": "실행·녹화 중에는 다시 켤 수 없습니다. ■ 정지하거나 녹화를 종료한 뒤 다시 누르세요."}
    if state.get("ai_running"):
        return {"status": "error", "code": "ai_running",
                "message": f"터미널로 전송한 AI 작업이 {state['ai_running']}개 실행 중이라 다시 켜면 그 일이 정지합니다. "
                           "⏰ 예약 목록에서 끝나기를 기다리거나 정지한 뒤 다시 누르세요."}
    if state["dirty"]:
        return {"status": "error", "code": "dirty",
                "message": "저장하지 않은 매크로 변경이 있습니다. 💾 저장한 뒤 다시 누르세요."}
    if webview_window is None:
        webview_window = getattr(sys.modules.get('backend.server'), 'webview_window', None)
    if not webview_window:
        return {"status": "error", "code": "no_window", "message": "RUNNIVE 앱 창에서만 다시 켤 수 있습니다."}
    import subprocess
    previous = (_close_confirmed, app_closing)
    _close_confirmed, app_closing = True, True      # 새 실행이 '창 보이기'로 물러나지 않게 띄우기 전에 켠다
    try:
        subprocess.Popen(_self_launch_command(req.safe_mode), env=_relaunch_env(req.safe_mode),
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), close_fds=True)
    except Exception as exc:
        _close_confirmed, app_closing = previous
        return {"status": "error", "code": "launch_failed", "message": f"다시 켜지 못했습니다: {exc}"}
    threading.Thread(target=webview_window.destroy, daemon=True).start()
    return {"status": "ok"}


@app.get("/api/prompt-schedules")
def local_list_prompt_schedules():
    # **조회에는 _not_desktop_window를 걸지 않는다.** 브라우저는 동일 출처 GET에 Origin을
    # 안 붙여서 앱 화면 자신이 막힌다(그 함수의 설명에 적혀 있는 함정인데 그대로 밟았다 -
    # 실측으로 잡았다). 막아야 하는 것은 조회가 아니라 **예약을 만들고 지금 쏘는 행위**다.
    try:
        now = datetime.now()
        목록 = []
        돌고있는것 = set(prompt_scheduler.running_ids())
        for item in prompt_schedules.list():
            다음 = next_run_at(item, now) if item.get("enabled", True) else None
            목록.append(dict(item, next_run_at=다음.isoformat() if 다음 else None,
                           running_now=item.get("id") in 돌고있는것))
        return {"schedules": 목록, "now": now.isoformat(),
                "running": bool(prompt_scheduler and prompt_scheduler._thread
                                and prompt_scheduler._thread.is_alive())}
    except PromptScheduleError as exc:
        return _prompt_schedule_error(exc)


@app.post("/api/prompt-schedules")
def local_create_prompt_schedule(req: PromptScheduleRequest, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        만든것 = prompt_schedules.create(req.model_dump())
        broadcast_status(f"⏰ 예약 '{만든것['name']}'을(를) 만들었습니다 ({만든것['time']}).")
        return 만든것
    except (PromptScheduleError, OSError) as exc:
        return _prompt_schedule_error(exc)


@app.post("/api/prompt-schedules/{schedule_id}")
def local_update_prompt_schedule(schedule_id: str, req: PromptScheduleRequest,
                                 request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return prompt_schedules.update(schedule_id, req.model_dump())
    except (PromptScheduleError, OSError) as exc:
        return _prompt_schedule_error(exc)


@app.post("/api/prompt-schedules/{schedule_id}/enabled")
def local_enable_prompt_schedule(schedule_id: str, req: PromptScheduleEnabledRequest, request: Request):
    """목록의 켜기·끄기. 앱 화면에서만 - AI가 예약을 몰래 켜지 못하게(만들기·수정과 같은 관문)."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        return prompt_schedules.set_enabled(schedule_id, req.enabled)
    except (PromptScheduleError, OSError) as exc:
        return _prompt_schedule_error(exc)


@app.post("/api/prompt-schedules/{schedule_id}/delete")
def local_delete_prompt_schedule(schedule_id: str, request: Request):
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        prompt_schedules.delete(schedule_id)
    except (PromptScheduleError, OSError) as exc:
        return _prompt_schedule_error(exc)
    # 터미널로 도는 일도 함께 멈춘다 - 줄이 사라지면 [멈추기] 단추도 사라져, 예전엔 지운 예약의 AI 일이 뒤에서
    # (파일 고치기를 허용했으면 고치기까지) 끝까지 돌았다(2026-11-29 디버깅 r30).
    stopped = False
    try:
        stopped = bool(prompt_scheduler is not None and prompt_scheduler.cancel(schedule_id))
    except Exception:
        pass
    return {"status": "deleted", "stopped": stopped}


@app.get("/api/prompt-schedules/match")
def match_prompt_schedule_window(window_title: str = "", process_name: str = ""):
    """⏰ AI 이어가기: 지금 이 조건에 맞는 창(글은 보내지 않는다). 보내기와 같은 규칙(prompt_scheduler.matching_windows)."""
    from backend import prompt_scheduler as _ps
    try:
        found = _ps.matching_windows(window_title, process_name)
    except Exception as exc:
        return {"status": "error", "message": f"창 목록을 읽지 못했습니다: {exc}"}
    return {"status": "ok", "count": len(found),
            "windows": [{"title": w.get("title", ""), "process_name": w.get("process_name", "")} for w in found[:5]]}


@app.post("/api/prompt-schedules/{schedule_id}/send-now")
def local_send_prompt_schedule_now(schedule_id: str, request: Request):
    """지금 한 번 보내본다. **새벽에 나가는 것과 같은 길을 쓴다** - 시험한 것과 실제가
    다르면 시험한 의미가 없다. 창을 못 찾거나 포커스가 막히는 것을 여기서 미리 만난다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    try:
        for item in prompt_schedules.list():
            if item.get("id") == schedule_id:
                return prompt_scheduler.fire(item)
    except (PromptScheduleError, OSError) as exc:
        return _prompt_schedule_error(exc)
    return JSONResponse(status_code=404, content={
        "status": "error", "code": "schedule_not_found", "message": "예약을 찾을 수 없습니다."})


@app.post("/api/prompt-schedules/{schedule_id}/stop")
def local_stop_prompt_schedule(schedule_id: str, request: Request):
    """터미널로 돌고 있는 일을 멈춘다."""
    blocked = _not_desktop_window(request)
    if blocked:
        return blocked
    return {"status": "stopped" if prompt_scheduler.cancel(schedule_id) else "not_running"}


@app.post("/api/agent/connections/heartbeat")
def agent_connection_heartbeat(req: AgentHeartbeatRequest):
    caller = _agent_connection_context.get()
    if caller != "local" and caller != req.client_id:
        return JSONResponse(status_code=403, content={
            "status": "error", "code": "connection_mismatch",
            "message": "다른 AI 연결의 heartbeat를 대신 전송할 수 없습니다.",
        })
    try:
        return agent_connections.heartbeat(
            req.client_id, req.protocol_version, req.tool_count,
            req.bridge_fingerprint, req.bridge_profile)
    except AgentConnectionError as exc:
        return _connection_error(exc)


@app.post("/api/agent/usage")
def agent_record_usage(req: AgentUsageRequest):
    try:
        return agent_metrics_store.record_usage(req.model_dump())
    except (TypeError, ValueError) as exc:
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "invalid_usage", "message": str(exc),
        })


@app.get("/api/agent/workflows/{workflow_id}/metrics")
def agent_workflow_metrics(workflow_id: str, fingerprint: Optional[str] = None):
    try:
        return agent_metrics_store.workflow_summary(workflow_id, fingerprint)
    except (OSError, ValueError) as exc:
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "metrics_failed", "message": str(exc),
        })


def _repair_error(exc: RepairError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"status": "error", "code": exc.code, "message": exc.message})


@app.get("/api/agent/failures")
def agent_find_failures(limit: int = 10):
    """연결된 AI가 "무엇이 실패했나"를 물어보는 자리.

    스크린샷도 전체 로그도 여기서는 안 준다 - 어느 실패를 볼지 고르는 데 필요한
    만큼만이다. 고른 뒤에 get_failure_context로 필요한 만큼 더 읽으면 된다."""
    # 권한은 미들웨어가 본다(_required_agent_permission): GET -> "read".
    try:
        # 자세히 보기(agent_failure_context)와 같은 가리기 - 까닭(why)에 비밀 값·화면에서 읽은 값이 섞일 수 있다.
        from .value_mask import mask_values_deep
        return {"failures": mask_values_deep(scrub_secrets(agent_repair.list_failures(limit)))}
    except RepairError as exc:
        return _repair_error(exc)


@app.get("/api/agent/failures/{failure_id}")
def agent_failure_context(failure_id: str, detail: str = "brief"):
    try:
        # AI에게 나가는 마지막 길목. 실패 패키지에 이미 걸렀지만, 예전에 만들어진
        # 패키지에는 그 처리가 없었으므로 여기서도 한 번 더 본다.
        context = scrub_secrets(agent_repair.context_for(failure_id, detail))
        # 직전 단계에 찍힌 '읽은 값'(고객 이름·연락처 등)은 종류·길이만 - 화면에서 읽은 남의 개인정보가 AI 회사로 가지 않게(4차 점검 A7).
        from .value_mask import mask_values_deep
        context = mask_values_deep(context)
        if "capture" not in _agent_permissions_context.get():
            # '화면 확인' 권한을 끈 연결에는 실패 순간의 화면 사진 경로도 주지 않는다 - 파일을 읽을 수 있는
            # AI(Claude Code·Codex)는 그 경로로 화면 전체를 볼 수 있어, 권한을 꺼도 화면이 나갔다.
            if isinstance(context.get("files"), dict):
                context["files"] = {k: None for k in context["files"]}
            context["target_images"] = []
            # 폴더 경로도 뺀다 - 그 안의 screenshot.png를 파일을 읽는 AI가 바로 열 수 있었다(4차 점검 A7).
            context.pop("folder", None)
            context["screen_hidden"] = "이 AI 연결은 '화면 확인' 권한이 꺼져 있어 스크린샷을 주지 않습니다."
        return context
    except RepairError as exc:
        return _repair_error(exc)


class AgentRepairProposalRequest(BaseModel):
    failure_id: str
    workflow_id: str
    expected_fingerprint: str
    patch: str
    reason: str
    mode: str = "offline"
    target: str = ""
    before: str = ""
    after: str = ""


@app.post("/api/agent/failures/{failure_id}/repair")
def agent_propose_repair(failure_id: str, req: AgentRepairProposalRequest):
    """AI가 수정안을 **제출**한다. 이 호출은 매크로를 바꾸지 않는다.

    사람이 앱 화면에서 [적용]을 눌러야 실제로 반영된다. AI가 자기 수정안을
    스스로 승인할 수 있으면 확인 절차가 아니게 되므로, 답하는 경로는
    데스크톱 창에서만 부를 수 있는 `/api/settings/*`에 따로 둔다."""
    # POST라 미들웨어가 "author" 권한을 요구한다. 매크로 수정 권한이 없는 AI는
    # 분석까지만 하고 수정안을 낼 수 없다.
    try:
        proposal = agent_repair.propose(
            failure_id, workflow_id=req.workflow_id, patch=req.patch, reason=req.reason,
            expected_fingerprint=req.expected_fingerprint,
            mode=req.mode, target=req.target, before=req.before, after=req.after,
            connection=_agent_connection_context.get(),
            macro_exists=lambda name: any(os.path.isfile(os.path.join(SAVES_DIR, os.path.basename(name) + ext))
                                          for ext in ("", ".ams", ".json")))
    except RepairError as exc:
        return _repair_error(exc)
    broadcast_status(f"🤖 AI가 '{req.workflow_id}' 수정안을 냈습니다. 화면에서 확인하세요.")
    app_notifier.show_approval_notice()
    return {"status": "proposed", "proposal_id": proposal["proposal_id"],
            "message": "수정안을 제출했습니다. 사용자가 확인해야 적용됩니다."}


@app.post("/api/agent/authoring/recordings")
def agent_begin_recording(req: AgentRecordingBeginRequest):
    try:
        with _RUN_START_LOCK:
            session = _authoring_or_error().begin_recording(
                req.workflow_id, req.cycle,
                countdown_seconds=req.countdown_seconds,
                capture_key_up=req.capture_key_up,
                capture_mouse_move=req.capture_mouse_move,
                # An agent can request consent but can never assert consent for the user.
                user_approved=False,
            )
        # 녹화는 실제 마우스·키보드를 잡는다. 백그라운드에서 조용히 시작되는 일이
        # 절대 없도록, 알림을 띄우되 시작은 사람이 Ornel 안에서 누른 뒤에만 한다.
        if session.get("state") == "awaiting_approval":
            app_notifier.show_approval_notice()
        return session
    except AuthoringError as exc:
        return _authoring_error(exc)
    except WorkflowStoreError as exc:
        return _workflow_error(exc)


@app.post("/api/agent/authoring/recordings/{session_id}/approval")
def agent_approve_recording(session_id: str, req: AgentRecordingApprovalRequest):
    """**AI용 주소로는 녹화를 허락할 수 없다(로컬 열쇠도).** 예전엔 로컬 열쇠면 통과시켰는데, 셸을 쓰는
    AI는 그 열쇠 파일을 읽어 자기 녹화 요청을 스스로 허락할 수 있었다. 허락은 앱 화면
    (/api/settings/agent-authoring/<세션>/approval)에서만 한다."""
    return JSONResponse(status_code=403, content={
        "status": "error", "code": "user_approval_required",
        "message": "녹화 승인은 RUNNIVE 화면에서 사용자가 직접 해야 합니다.",
    })


@app.get("/api/agent/authoring/recordings/{session_id}")
def agent_get_recording(session_id: str):
    try:
        return _authoring_or_error().get_recording(session_id)
    except AuthoringError as exc:
        return _authoring_error(exc)


@app.post("/api/agent/authoring/recordings/{session_id}/stop")
def agent_stop_recording(session_id: str):
    try:
        session = _authoring_or_error().stop_recording(session_id)
        if session.get("notice"):
            broadcast_status("🎥 AI가 요청한 녹화에서 마우스 옆 버튼(뒤로·앞으로)은 녹화할 수 없어 제외했습니다.")
        return session
    except AuthoringError as exc:
        return _authoring_error(exc)


@app.post("/api/agent/authoring/recordings/{session_id}/commit")
def agent_commit_recording(session_id: str, req: AgentRecordingCommitRequest):
    denied = _also_needs_author()
    if denied is not None:
        return denied
    try:
        authoring = _authoring_or_error()
        return _gate_agent_write(
            "recording",
            lambda: authoring.review_recording(
                session_id, drop_indices=req.drop_indices, action_name=req.action_name),
            lambda: authoring.commit_recording(
                session_id, drop_indices=req.drop_indices, action_name=req.action_name))
    except AuthoringError as exc:
        return _authoring_error(exc)
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)


@app.delete("/api/agent/authoring/recordings/{session_id}")
def agent_discard_recording(session_id: str):
    try:
        return _authoring_or_error().discard_recording(session_id)
    except AuthoringError as exc:
        return _authoring_error(exc)


@app.post("/api/agent/authoring/observe")
def agent_observe_screen(req: AgentObserveRequest):
    try:
        with _RUN_START_LOCK:
            conflict = _input_owner_conflict()
            if conflict:
                raise AuthoringError("input_conflict", conflict[1], 409)
            _SCREEN_CAPTURE_ACTIVE.set()
            region, where = _agent_observe_region(req.region)
            try:
                result = _authoring_or_error().observe_screen(
                    region=region,
                    max_width=req.max_width,
                    previous_perceptual_hash=req.previous_perceptual_hash,
                    unchanged_distance=req.unchanged_distance,
                )
                raw = _authoring_or_error().observation_png(result["observation_id"])
            finally:
                _SCREEN_CAPTURE_ACTIVE.clear()
        _note_ai_screen_look(region, where)
        result["scope"] = where
        if raw is not None:
            _note_ai_photo_sent(raw, region)
            import base64
            result["image_base64"] = base64.b64encode(raw).decode("ascii")
            result["mime_type"] = "image/png"
        return result
    except AuthoringError as exc:
        _SCREEN_CAPTURE_ACTIVE.clear()
        return _authoring_error(exc)


@app.post("/api/agent/hybrid/sessions")
def agent_hybrid_start():
    try:
        with _RUN_START_LOCK:
            # 🎯 웹 대상 고르기·로그인용 Edge 창도 본다(2026-11-27 디버깅). 둘 다 이 작업과 같은 Edge 저장소를 쓰는데, 저쪽은
            # AI 브라우저 작업 중에 열리지 않으면서 이쪽은 저쪽이 열려 있어도 시작했다.
            conflict = _input_owner_conflict() or _auxiliary_input_conflict()
            if conflict:
                raise HybridSessionError("input_conflict", conflict[1], 409)
            return _hybrid_or_error().start(owner=_agent_connection_context.get())
    except (HybridSessionError, TraceError) as exc:
        return _hybrid_error(exc)


@app.get("/api/agent/hybrid/sessions/{session_id}")
def agent_hybrid_get(session_id: str):
    try:
        return _hybrid_or_error().get(session_id, owner=_agent_connection_context.get())
    except HybridSessionError as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/hybrid/sessions/{session_id}/observe")
def agent_hybrid_observe(session_id: str):
    try:
        return _hybrid_or_error().observe(session_id, owner=_agent_connection_context.get())
    except (HybridSessionError, TraceError, ValueError) as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/hybrid/sessions/{session_id}/decide")
def agent_hybrid_decide(session_id: str, req: AgentHybridDecideRequest):
    try:
        result = _hybrid_or_error().decide(
            session_id, owner=_agent_connection_context.get(), **req.model_dump())
        if result.get("status") == "attention_required" and result.get("provider") == "human":
            app_notifier.show_approval_notice()
        return result
    except (HybridSessionError, TraceError, ValueError) as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/hybrid/sessions/{session_id}/answer")
def agent_hybrid_answer(session_id: str, req: AgentHybridAnswerRequest):
    try:
        return _hybrid_or_error().submit_decision(
            session_id, owner=_agent_connection_context.get(),
            checkpoint_id=req.checkpoint_id, choice=req.choice,
            provider="connected_agent")
    except (HybridSessionError, TraceError) as exc:
        return _hybrid_error(exc)


def _goto_host(req):
    from urllib.parse import urlsplit
    try:
        return (urlsplit(str(req.url or "")).hostname or "").lower()
    except ValueError:
        return ""


def _require_hybrid_action_approval(session_id, req):
    owner = _agent_connection_context.get()
    manager = _hybrid_or_error()
    if req.op == "goto":
        # 세션에서 처음 가는 사이트는 한 번 묻는다(4차 점검 E3) - 승인 없는 이동이 값을 주소 경로에 실어 보낼 수 있었다.
        host = _goto_host(req)
        if host and manager.host_allowed(session_id, owner=owner, host=host):
            return True
        if manager.has_command(session_id, owner=owner, command_id=req.command_id):
            return False
        fingerprint = hashlib.sha256(json.dumps(
            {"session_id": session_id, "op": "goto", "host": host or "(url_ref)"}, ensure_ascii=False,
            sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        approval_name = f"브라우저 이동 {session_id[:8]}:{host or '입력 주소'}"
        if agent_run_approvals.consume_one_time_approval(approval_name, fingerprint):
            if host:
                manager.allow_host(session_id, owner=owner, host=host)
            return True
        agent_run_approvals.request(
            approval_name, fingerprint, connection=owner, confirmation_required=True,
            summary={"cycle_count": 0, "cycles": [], "action_count": 1, "action_types": {"browser.goto": 1},
                     "condition_count": 0, "browser_targets": [f"goto: {host or '실행 입력의 주소'}"],
                     "launch_paths": [], "commands": [], "file_ops": []})
        app_notifier.show_approval_notice()
        raise HybridSessionError(
            "user_approval_required",
            f"AI가 처음 가는 사이트({host or '실행 입력의 주소'})입니다. RUNNIVE 앱 화면에서 먼저 승인해 주세요.", 409)
    if req.op not in {"click", "fill"}:
        return True
    if manager.has_command(session_id, owner=owner, command_id=req.command_id):
        return False  # A duplicate gets its cached result or an uncertain-command error.
    session = manager.get(session_id, owner=owner)
    if (not req.expected_observation_id
            or session["last_observation_id"] != req.expected_observation_id):
        raise HybridSessionError("observation_changed", "최신 관찰 ID로 행동을 다시 확인하세요.", 409)
    details = req.model_dump()
    fingerprint = hashlib.sha256(json.dumps(
        {"session_id": session_id, **details}, ensure_ascii=False,
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    approval_name = f"브라우저 행동 {session_id[:8]}:{req.command_id}"
    if agent_run_approvals.consume_one_time_approval(approval_name, fingerprint):
        return True
    target = req.target_ref and "${" + req.target_ref + "}" or req.target or ""
    line = f"{req.op}: {_hybrid_redact_text(target)}"
    if req.op == "fill":
        # 넣을 값을 AI가 보낸 그대로 보인다 - 어디에 넣는지만 보고는 무엇에 허락하는지 알 수 없다.
        line += f" ← {'${' + req.value_ref + '}' if req.value_ref else scrub_secrets(req.value) or '(빈 값)'}"
    summary = {
        "cycle_count": 0, "cycles": [], "action_count": 1,
        "action_types": {f"browser.{req.op}": 1}, "condition_count": 0,
        "browser_targets": [line],
        "launch_paths": [], "commands": [], "file_ops": [],
    }
    agent_run_approvals.request(
        approval_name, fingerprint, connection=owner,
        summary=summary, confirmation_required=True)
    app_notifier.show_approval_notice()
    raise HybridSessionError(
        "user_approval_required",
        "브라우저 클릭·입력을 RUNNIVE 앱 화면에서 먼저 승인해 주세요.", 409)


@app.post("/api/agent/hybrid/sessions/{session_id}/actions")
def agent_hybrid_action(session_id: str, req: AgentHybridActionRequest):
    try:
        with _RUN_START_LOCK:
            approved = _require_hybrid_action_approval(session_id, req)
            return _hybrid_or_error().act(
                session_id, owner=_agent_connection_context.get(),
                approved=approved, **req.model_dump())
    except (HybridSessionError, TraceError, RunApprovalError) as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/hybrid/sessions/{session_id}/stop")
def agent_hybrid_stop(session_id: str):
    try:
        return _hybrid_or_error().stop(session_id, owner=_agent_connection_context.get())
    except (HybridSessionError, TraceError) as exc:
        return _hybrid_error(exc)


@app.get("/api/agent/hybrid/traces/{trace_id}")
def agent_hybrid_trace(trace_id: str):
    try:
        trace = _hybrid_or_error().traces.get(trace_id)
        if (_agent_connection_context.get() != "local"
                and trace.get("owner") != _agent_connection_context.get()):
            raise HybridSessionError("trace_owner_mismatch", "다른 연결의 Trace는 볼 수 없습니다.", 403)
        return trace
    except (HybridSessionError, TraceError) as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/hybrid/traces/{trace_id}/preview")
def agent_hybrid_trace_preview(trace_id: str, req: AgentHybridTracePreviewRequest):
    owned = agent_hybrid_trace(trace_id)
    if isinstance(owned, JSONResponse):
        return owned
    try:
        return _trace_compiler_or_error().preview(trace_id, req.name)
    except (HybridSessionError, TraceError, TraceCompileError, WorkflowStoreError) as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/hybrid/traces/{trace_id}/save")
def agent_hybrid_trace_save(trace_id: str, req: AgentHybridTraceSaveRequest):
    owned = agent_hybrid_trace(trace_id)
    if isinstance(owned, JSONResponse):
        return owned
    try:
        compiler = _trace_compiler_or_error()

        def review():
            preview = compiler.preview(trace_id, req.name)
            if not req.preview_token or req.preview_token != preview["preview_token"]:
                raise TraceCompileError("trace_changed", "Trace 또는 저장 이름이 미리보기 후 달라졌습니다.")
            if preview["requires_linear_replay_ack"] and not req.acknowledge_linear_replay:
                raise TraceCompileError(
                    "linear_replay_ack_required",
                    "이 Trace에는 판단이 있습니다. 미리보기의 경고를 확인하고 직선 재생을 명시적으로 승인하세요.")
            store = _workflow_store_or_error()
            compiled, script = store.compile_simple(
                req.name, preview["steps"], variables=preview["variables"], metadata=preview["metadata"])
            return store.review_write(req.name, text=script, overwrite=bool(req.overwrite),
                                      expected_fingerprint=req.expected_fingerprint,
                                      metadata=compiled["metadata"])
        return _gate_agent_write("trace", review, lambda: compiler.save(trace_id, **req.model_dump()))
    except (HybridSessionError, TraceError, TraceCompileError, WorkflowStoreError) as exc:
        return _hybrid_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)


# ================================================================= 🤖 AI Computer Use 기록(4.1)
# 목록은 사용자 요청에서 만든 제목을 담으므로 **앱 화면만** 읽는다. 브라우저는 같은 출처 GET에 Origin을 안
# 붙여서(_not_desktop_window 설명), 화면의 cuGet()이 붙이는 X-Ornel-App 표식으로 가른다. 바꾸는 요청은 Origin.
def _not_app_read(request: Request):
    if request is None or request.headers.get("x-ornel-app") != "1":
        return JSONResponse(status_code=403, content={
            "status": "error", "code": "app_only", "message": "RUNNIVE 앱 화면에서만 볼 수 있습니다."})
    return None


def _cu_or_error():
    if cu_library is None:
        raise HTTPException(status_code=503, detail="AI Computer Use 라이브러리가 준비되지 않았습니다.")
    return cu_library


def _cu_missing(record_id):
    return JSONResponse(status_code=404, content={
        "status": "error", "code": "record_not_found", "message": f"기록을 찾을 수 없습니다: {record_id}"})


class CUEnableRequest(BaseModel):
    providers: Optional[Dict[str, StrictBool]] = None
    range_days: Optional[StrictInt] = None


class CUDisableRequest(BaseModel):
    forget_index: StrictBool = False


class CURecordUpdateRequest(BaseModel):
    title: Optional[StrictStr] = None
    hidden: Optional[StrictBool] = None
    opened: Optional[StrictBool] = None
    show_work: Optional[StrictBool] = None


@app.get("/api/cu/status")
def cu_status(request: Request):
    denied = _not_app_read(request)
    return denied or _cu_or_error().status()


@app.post("/api/cu/enable")
def cu_enable(req: CUEnableRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _cu_or_error().enable(req.providers, req.range_days)


@app.post("/api/cu/disable")
def cu_disable(req: CUDisableRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    return _cu_or_error().disable(forget_index=req.forget_index, trash=MacroEngine._send_to_recycle_bin)


@app.post("/api/cu/rescan")
def cu_rescan(request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    _cu_or_error().request_scan()
    return {"status": "scanning"}


@app.get("/api/cu/records")
def cu_records(request: Request, q: str = "", provider: str = "", todo: bool = False, hidden: bool = False,
               observe_only: bool = False, include_work: bool = False, offset: int = 0, limit: int = 50):
    denied = _not_app_read(request)
    if denied:
        return denied
    return _cu_or_error().list(q=q[:80], provider=provider, todo=todo, hidden=hidden, observe_only=observe_only,
                               include_work=include_work, offset=max(0, offset), limit=max(1, min(limit, 200)))


@app.get("/api/cu/records/{record_id}")
def cu_record(record_id: str, request: Request):
    denied = _not_app_read(request)
    if denied:
        return denied
    try:
        return _cu_or_error().get(record_id)
    except (KeyError, ValueError):
        return _cu_missing(record_id)


@app.post("/api/cu/records/{record_id}")
def cu_record_update(record_id: str, req: CURecordUpdateRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    fields = req.model_dump(exclude_unset=True)
    try:
        return _cu_or_error().update(record_id, **fields)
    except (KeyError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc):
            return {"status": "error", "message": str(exc)}
        return _cu_missing(record_id)


@app.post("/api/cu/records/{record_id}/forget")
def cu_record_forget(record_id: str, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    try:
        return _cu_or_error().forget(record_id)
    except (KeyError, ValueError):
        return _cu_missing(record_id)


@app.post("/api/cu/records/{record_id}/reveal")
def cu_record_reveal(record_id: str, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    try:
        return _cu_or_error().reveal(record_id)
    except (KeyError, ValueError):
        return _cu_missing(record_id)


@app.post("/api/cu/restore-forgotten")
def cu_restore_forgotten(request: Request):
    denied = _not_desktop_window(request)
    return denied or _cu_or_error().restore_forgotten()


# ---------------------------------------------------------------- 4.2 작업으로 보기(메모리에서만 분석)
def _cu_unreadable(record_id):
    return {"status": "error", "code": "unreadable", "record_id": record_id,
            "message": "원본 대화를 읽을 수 없습니다(삭제됐거나 이동했거나 클라우드에만 있음)."}


class CUOverlayRequest(BaseModel):
    op: Optional[Dict[str, Any]] = None
    undo: StrictBool = False


@app.post("/api/cu/records/{record_id}/open")
def cu_record_open(record_id: str, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    try:
        return _cu_or_error().open_record(record_id)
    except FileNotFoundError:
        return _cu_unreadable(record_id)
    except (KeyError, ValueError):
        return _cu_missing(record_id)


@app.get("/api/cu/records/{record_id}/tasks/{task_id}")
def cu_record_task(record_id: str, task_id: str, request: Request):
    denied = _not_app_read(request)
    if denied:
        return denied
    try:
        return _cu_or_error().task_detail(record_id, task_id)
    except FileNotFoundError:
        return _cu_unreadable(record_id)
    except (KeyError, ValueError):
        return _cu_missing(record_id)


@app.get("/api/cu/records/{record_id}/evidence/{native_id}")
def cu_record_evidence(record_id: str, native_id: str, request: Request, which: str = "before"):
    """단계 앞뒤 화면 축소본. 원본 줄을 그때 다시 읽어 만들고 저장·캐시하지 않는다."""
    denied = _not_app_read(request)
    if denied:
        return denied
    try:
        data = _cu_or_error().evidence(record_id, native_id, "after" if which == "after" else "before")
    except FileNotFoundError:
        return JSONResponse(status_code=410, content=_cu_unreadable(record_id))
    except (KeyError, ValueError):
        return _cu_missing(record_id)
    if not data:
        return JSONResponse(status_code=404, content={"status": "error", "code": "no_image",
                                                      "message": "이 단계에는 화면 이미지가 없습니다."})
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/cu/records/{record_id}/reveal-value/{native_id}")
def cu_record_reveal_value(record_id: str, native_id: str, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    try:
        return _cu_or_error().reveal_value(record_id, native_id)
    except FileNotFoundError:
        return _cu_unreadable(record_id)
    except (KeyError, ValueError):
        return _cu_missing(record_id)


@app.post("/api/cu/records/{record_id}/overlay")
def cu_record_overlay(record_id: str, req: CUOverlayRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    try:
        return _cu_or_error().edit_overlay(record_id, op=req.op, undo=req.undo)
    except FileNotFoundError:
        return _cu_unreadable(record_id)
    except KeyError:
        return _cu_missing(record_id)
    except ValueError as exc:
        return {"status": "error", "code": "bad_edit", "message": str(exc)}


# ---------------------------------------------------------------- 4.3 매크로로 만들기(검토 → 리허설 → 저장)
# 승격은 사람이 하는 일이다: 모든 경로가 앱 창 Origin(_not_desktop_window)을 요구하고, AI(MCP)에는 열지 않는다.


class CUSelect(BaseModel):
    task_id: Optional[StrictStr] = None
    from_step: Optional[StrictStr] = None
    to_step: Optional[StrictStr] = None

    def as_dict(self):
        if self.task_id:
            return {"task_id": self.task_id}
        return {"from": self.from_step, "to": self.to_step}


class CUReviewRequest(BaseModel):
    select: CUSelect


class CUDecisionRequest(BaseModel):
    select: CUSelect
    step_id: StrictStr
    decision: Optional[Dict[str, Any]] = None


class CUCalibrateRequest(BaseModel):
    select: CUSelect
    app: StrictStr


class CUWindowTitleRequest(BaseModel):
    select: CUSelect
    app: StrictStr
    title: Optional[StrictStr] = None


class CURevealRequest(BaseModel):
    step_id: StrictStr
    what: StrictStr


class CUBuildRequest(BaseModel):
    select: CUSelect
    name: StrictStr


class CUPromoteRequest(BaseModel):
    record_id: StrictStr
    select: CUSelect
    name: StrictStr
    as_: StrictStr = Field("cycle", alias="as")
    destination: StrictStr = "open_macro"
    add_to_sequence: StrictBool = False
    preview_token: StrictStr
    overwrite: StrictBool = False


class CURehearsalAnswer(BaseModel):
    checkpoint_id: StrictStr
    detected: Optional[StrictBool] = None
    value: Optional[Any] = None


def _cu_review_error(exc):
    return {"status": "error", "code": getattr(exc, "code", "review_error"), "message": str(exc)}


def _cu_open_macro():
    """'지금 열린 매크로'가 있나: 이름이 있거나(불러오기·저장한 파일) 편집 중인 내용이 있으면."""
    name = getattr(engine, "macro_name", "") or ""
    # 새 편집기에도 빈 사이클이 하나 있다 - 액션이나 사이클 스텝이 있어야 '편집 중인 내용'이다.
    has_content = bool(getattr(engine, "actions", None)) or any(
        (c or {}).get("actions") for c in getattr(engine, "cycles", None) or [])
    return {"exists": bool(name or has_content), "name": name or None}


def _cu_with_destination(payload):
    if isinstance(payload, dict) and payload.get("status") != "error":
        open_macro = _cu_open_macro()
        payload["destination"] = dict(open_macro, default="open_macro" if open_macro["exists"] else "new_file")
    return payload


def _cu_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except FileNotFoundError as exc:
        return _cu_unreadable(str(exc))
    except CUReviewError as exc:
        return _cu_review_error(exc)
    except cu_trace_conversion.TraceConversionError as exc:
        return {"status": "error", "code": exc.code, "message": str(exc)}
    except SimpleWorkflowCompileError as exc:
        return {"status": "error", "code": "compile_failed", "message": f"이 내용으로는 매크로를 만들 수 없습니다: {exc}"}
    except KeyError as exc:
        return {"status": "error", "code": "not_found", "message": f"찾을 수 없습니다: {exc}"}


@app.post("/api/cu/records/{record_id}/review")
def cu_review(record_id: str, req: CUReviewRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(_cu_or_error().review, record_id, req.select.as_dict()))


@app.post("/api/cu/records/{record_id}/review/decision")
def cu_review_decision(record_id: str, req: CUDecisionRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(
        _cu_or_error().review_decide, record_id, req.select.as_dict(), req.step_id, req.decision))


@app.post("/api/cu/records/{record_id}/review/drop-unconvertible")
def cu_review_drop_unconvertible(record_id: str, req: CUReviewRequest, request: Request):
    """변환 불가 단계를 한꺼번에 빼기(결정이 이미 있는 단계는 그대로). 덮개의 결정만 바꾼다."""
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(
        _cu_or_error().review_drop_unconvertible, record_id, req.select.as_dict()))


@app.post("/api/cu/records/{record_id}/review/accept-positions")
def cu_review_accept_positions(record_id: str, req: CUReviewRequest, request: Request):
    """위치만 확인하면 되는 단계를 한꺼번에 그대로 쓰기로 정한다. 덮개의 결정만 바꾼다."""
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(
        _cu_or_error().review_accept_positions, record_id, req.select.as_dict()))


@app.post("/api/cu/records/{record_id}/review/undo")
def cu_review_undo(record_id: str, req: CUReviewRequest, request: Request):
    """검토에서 마지막으로 고른 것을 되돌린다(↩ 실행 취소·Ctrl+Z)."""
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(_cu_or_error().review_undo, record_id, req.select.as_dict(), True))


@app.post("/api/cu/records/{record_id}/review/redo")
def cu_review_redo(record_id: str, req: CUReviewRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(_cu_or_error().review_undo, record_id, req.select.as_dict(), False))


@app.post("/api/cu/records/{record_id}/review/calibrate")
def cu_review_calibrate(record_id: str, req: CUCalibrateRequest, request: Request):
    """그 앱 창을 재서 창 기준 좌표의 배율·제목 표시줄을 정한다. 창을 움직이거나 누르지 않는다."""
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(
        _cu_or_error().review_calibrate, record_id, req.select.as_dict(), req.app))


@app.post("/api/cu/records/{record_id}/review/window-title")
def cu_review_window_title(record_id: str, req: CUWindowTitleRequest, request: Request):
    denied = _not_desktop_window(request)
    return denied or _cu_with_destination(_cu_call(
        _cu_or_error().review_window_title, record_id, req.select.as_dict(), req.app, req.title))


@app.post("/api/cu/records/{record_id}/review/reveal")
def cu_review_reveal(record_id: str, req: CURevealRequest, request: Request):
    """셸 명령 글자·창 제목을 한 번 보여 준다(메모리에서). 저장하지 않는다."""
    denied = _not_desktop_window(request)
    return denied or _cu_call(_cu_or_error().review_reveal, record_id, req.step_id, req.what)


def _cu_build(record_id, select, name):
    return _cu_or_error().review_build(record_id, select, name, _workflow_store_or_error())


@app.post("/api/cu/records/{record_id}/review/preview")
def cu_review_preview(record_id: str, req: CUBuildRequest, request: Request):
    """저장 모달: 만들어질 것(사이클·액션·조건·입력·창 바인딩)과 검증 결과. 아무것도 쓰지 않는다."""
    denied = _not_desktop_window(request)
    if denied:
        return denied
    built = _cu_call(_cu_build, record_id, req.select.as_dict(), req.name)
    if not isinstance(built, dict) or built.get("status") == "error":
        return built
    data, preview = built["data"], built["preview"]
    windows = [{"cycle": c.get("name"), "title": (c.get("window_binding") or {}).get("title_pattern"),
                "process": (c.get("window_binding") or {}).get("process_name")}
               for c in data.get("cycles") or [] if (c.get("window_binding") or {}).get("enabled")]
    actions_problems = cu_fragment.action_problems(data)
    skipped = built["result"].get("script_skipped") or 0
    warnings = ([cu_review_mod.SCRIPT_NOTE.format(n=skipped)] if skipped else []) + preview["warnings"]
    return _cu_with_destination({
        "status": "preview", "name": built["name"], "preview_token": preview["preview_token"],
        "cycles": [c.get("name") for c in data.get("cycles") or []],
        "actions": len(data.get("actions") or {}), "conditions": [c.get("name") for c in data.get("conditions") or []],
        "inputs": [{"name": d.get("name"), "type": d.get("type"), "required": d.get("required", True)}
                   for d in data.get("inputs") or []],
        "windows": windows, "needs_sequence": cu_fragment.needs_sequence(data),
        "as_action_ok": not actions_problems, "as_action_problems": actions_problems,
        "warnings": warnings[:20], "quality": built["result"]["quality"],
        "continues_page": bool(built["result"].get("continues_page")),
        "file_exists": os.path.exists(os.path.join(workflow_store.saves_dir, built["name"] + ".ams")) if workflow_store else False,
    })


@app.post("/api/cu/review/promote")
def cu_review_promote(req: CUPromoteRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    record_id = req.record_id
    built = _cu_call(_cu_build, record_id, req.select.as_dict(), req.name)
    if not isinstance(built, dict) or built.get("status") == "error":
        return built
    if req.preview_token != built["preview"]["preview_token"]:
        return {"status": "error", "code": "conversion_changed",
                "message": "확인한 뒤 내용이 달라졌습니다. [취소]를 누르고 [매크로로 저장]을 다시 누르세요."}
    as_ = req.as_ if req.as_ in ("cycle", "action") else "cycle"
    lib = _cu_or_error()
    if req.destination == "new_file":
        if built["result"].get("continues_page"):
            return {"status": "error", "code": "needs_start_url",
                    "message": "'앞 페이지에서 이어서 하기'를 선택한 작업은 열린 매크로에만 추가할 수 있습니다. "
                               "새 파일로 만들려면 [웹 주소 입력]을 누르세요."}
        if as_ == "action":
            return {"status": "error", "code": "action_needs_macro",
                    "message": "액션은 열린 매크로의 액션 목록에 추가합니다. 새 파일은 사이클로 만드세요."}
        try:
            saved = cu_trace_conversion.save(
                built["conversion"], built["name"], _workflow_store_or_error(), preview_token=req.preview_token,
                session_dir=os.path.join(DATA_DIR, "trace_imports"), overwrite=req.overwrite)
        except cu_trace_conversion.TraceConversionError as exc:
            return {"status": "error", "code": exc.code, "message": str(exc)}
        except WorkflowStoreError as exc:
            return _workflow_error(exc)
        entry = lib.record_promotion(record_id, built, as_="cycle",
                                     destination={"kind": "new_file", "file": saved.get("id")}, created={})
        broadcast_status(f"🤖 AI 기록에서 새 매크로 '{saved.get('id')}'를 만들었습니다.")
        return {"status": "saved", "destination": "new_file", "file": saved.get("id"), "promotion": entry,
                "cycles": entry["created"]["cycles"]}
    if req.destination != "open_macro":
        return {"status": "error", "code": "bad_destination", "message": "목적지는 열린 매크로 또는 새 파일입니다."}
    if getattr(engine, "is_running", False):
        return {"status": "error", "code": "engine_running", "message": "매크로 실행 중에는 추가할 수 없습니다."}
    with _SCRIPT_APPLY_LOCK:
        before = _capture_snapshot()
        try:
            after, created = cu_fragment.merge(before, built["data"], add_to_sequence=req.add_to_sequence,
                                               as_actions=as_ == "action", cycle_name=built["name"])
        except cu_fragment.FragmentError as exc:
            return {"status": "error", "code": exc.code, "message": str(exc)}
        save_snapshot(before)                 # 실행 취소 한 번에 통째로 빠진다(요청 단위 기록)
        _restore_snapshot(after)
    entry = lib.record_promotion(record_id, built, as_=as_, destination={
        "kind": "open_macro", "file": (getattr(engine, "macro_name", "") or None), "pending_save": True}, created=created)
    what = f"사이클 {len(created['cycles'])}개" if as_ == "cycle" else f"액션 {len(created['actions'])}개"
    broadcast_status(f"🤖 AI 기록에서 {what}를 열린 매크로에 추가했습니다. 💾 매크로 저장을 눌러야 파일에 저장됩니다.")
    broadcast_state_update()
    return {"status": "imported", "destination": "open_macro", "as": as_, "created": created, "promotion": entry}


# 리허설: 저장 전 데이터를 별도 엔진 사본에서 dry run(마우스·키보드를 움직이지 않는다).
_CU_REHEARSALS: Dict[str, str] = {}


@app.post("/api/cu/records/{record_id}/review/rehearse")
def cu_review_rehearse(record_id: str, req: CUBuildRequest, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    built = _cu_call(_cu_build, record_id, req.select.as_dict(), req.name)
    if not isinstance(built, dict) or built.get("status") == "error":
        return built
    if agent_runtime is None:
        return {"status": "error", "code": "not_ready", "message": "RUNNIVE가 아직 준비되지 않았습니다."}
    # 리허설은 값을 실제로 넣지 않는다. 필수 글자 입력은 보이는 예시 값으로 채운다(비밀 입력은 리허설에서 없어도 된다).
    inputs = {d["name"]: "(리허설 예시)" for d in built["data"].get("inputs") or []
              if d.get("type") == "text" and d.get("required", True) and "default" not in d}
    try:
        # 앱 창에서 사람이 누른 리허설이다(위 _not_desktop_window로 확인) - 웹 단계도 Ornel 브라우저에서 해 본다.
        with _RUN_START_LOCK:
            run = agent_runtime.start_run("AI 기록 리허설", engine, inputs=inputs, mode="rehearsal",
                                          inline_target=built["data"], rehearsal_origin="human")
    except AgentRuntimeError as exc:
        return _agent_error(exc)
    _CU_REHEARSALS[run["run_id"]] = record_id
    return {"status": "rehearsing", "run_id": run["run_id"], "sample_inputs": sorted(inputs)}


def _cu_rehearsal_or_error(run_id):
    if run_id not in _CU_REHEARSALS or agent_runtime is None:
        return None
    return agent_runtime.get_run(run_id, log_limit=200)


@app.get("/api/cu/rehearsal/{run_id}")
def cu_rehearsal_status(run_id: str, request: Request):
    denied = _not_app_read(request)
    if denied:
        return denied
    try:
        run = _cu_rehearsal_or_error(run_id)
    except AgentRuntimeError as exc:
        return _agent_error(exc)
    if run is None:
        return _cu_missing(run_id)
    checkpoint = run.get("checkpoint") or None
    return {"status": run.get("status"), "last_message": run.get("last_message"),
            "failure_message": run.get("failure_message"), "logs": (run.get("logs") or [])[-200:],
            "checkpoint": {k: checkpoint.get(k) for k in ("checkpoint_id", "kind", "prompt", "choices", "output")}
            if checkpoint else None}


@app.post("/api/cu/rehearsal/{run_id}/answer")
def cu_rehearsal_answer(run_id: str, req: CURehearsalAnswer, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    if run_id not in _CU_REHEARSALS:
        return _cu_missing(run_id)
    try:
        return agent_runtime.submit_decision(run_id, req.checkpoint_id, detected=req.detected, value=req.value)
    except AgentRuntimeError as exc:
        return _agent_error(exc)


@app.post("/api/cu/rehearsal/{run_id}/stop")
def cu_rehearsal_stop(run_id: str, request: Request):
    denied = _not_desktop_window(request)
    if denied:
        return denied
    if run_id not in _CU_REHEARSALS:
        return _cu_missing(run_id)
    try:
        return agent_runtime.stop_run(run_id)
    except AgentRuntimeError as exc:
        return _agent_error(exc)


@app.get("/api/settings/judgment/pending")
def local_pending_judgment():
    """앱 질문 창: 지금 사람의 답을 기다리는 AI 판단 단계(없으면 null)."""
    return {"pending": judgment_desk.pending() if judgment_desk is not None else None}


class JudgmentAnswerRequest(BaseModel):
    value: Optional[Union[StrictBool, StrictInt, StrictFloat, StrictStr]] = None
    cannot_decide: StrictBool = False
    message: str = ""


@app.post("/api/settings/judgment/{request_id}/answer")
def local_answer_judgment(request_id: str, req: JudgmentAnswerRequest, request: Request):
    """사람의 답. **앱 창에서 온 요청만** 받는다 - 다른 프로그램이나 AI가 사람인 척 답할 수 없게."""
    denied = _not_desktop_window(request)
    if denied is not None:
        return denied
    if judgment_desk is None:
        return {"status": "error", "code": "judgment_unavailable", "message": "판단 창구가 준비되지 않았습니다."}
    asker = judgment_desk.engine_of(request_id)
    try:
        result = judgment_desk.answer(request_id, value=req.value, cannot_decide=req.cannot_decide,
                                      message=req.message)
    except JudgmentDeskError as exc:
        return JSONResponse(status_code=exc.http_status, content={
            "status": "error", "code": exc.code, "message": exc.message})
    _tuck_window_after_answer(asker)
    return result


def _tuck_window_after_answer(asker):
    """사람 판단에 답하러 본 창을 앞으로 띄웠다 - 실행이 이어지면 다시 내린다(테스터 점검 C1).
    그대로 두면 다음 클릭이 본 창에 떨어지고 매크로는 '끝까지 돎'으로 끝났다. 리허설·단계별 실행은 처음부터
    창을 보며 하는 실행이라 내리지 않는다(시작 때 내리지 않는 것과 같은 규칙)."""
    if webview_window is None or asker is None or not getattr(asker, "is_running", False):
        return
    if getattr(asker, "dry_run", False) or getattr(asker, "step_mode", False):
        return
    try:
        _minimize_user_window()
    except Exception as exc:
        broadcast_status(f"⚠️ 답한 뒤 RUNNIVE 창을 내리지 못했습니다({exc}). 다음 입력 전에 확인합니다.")


def _own_main_window_at(x=None, y=None):
    """누를 자리(x, y)나 키가 갈 맨 앞 창이 Ornel 본 창인가(테스터 점검 C1). 본창 안에 끼운 🌐 브라우저 칸은 빼고 본다."""
    main = _main_window_hwnd()
    if not main:
        return False
    if x is None:
        return int(window_utils.foreground_window() or 0) == int(main)
    if int(window_utils.window_from_point(x, y) or 0) != int(main):
        return False
    child = app_browser.embedded_window() if app_browser is not None else None
    box = window_utils.window_rect(child) if child else None
    return not (box and box[0] <= x < box[2] and box[1] <= y < box[3])


@app.get("/api/settings/agent-hybrid/pending")
def local_pending_hybrid_decision():
    return {"pending": hybrid_sessions.pending_human_decision()
            if hybrid_sessions is not None else None}


@app.post("/api/settings/agent-hybrid/{session_id}/answer")
def local_answer_hybrid_decision(session_id: str, req: AgentHybridAnswerRequest,
                                 request: Request):
    denied = _not_desktop_window(request)
    if denied is not None:
        return denied
    try:
        return _hybrid_or_error().submit_decision(
            session_id, owner=None, checkpoint_id=req.checkpoint_id,
            choice=req.choice, provider="human")
    except (HybridSessionError, TraceError) as exc:
        return _hybrid_error(exc)


@app.post("/api/agent/authoring/assets")
def agent_capture_asset(req: AgentCaptureAssetRequest):
    try:
        return _authoring_or_error().capture_asset(
            req.observation_id, req.bbox, name=req.name)
    except AuthoringError as exc:
        return _authoring_error(exc)


@app.post("/api/agent/authoring/conditions")
def agent_create_condition(req: AgentConditionCreateRequest):
    try:
        authoring = _authoring_or_error()
        options = req.model_dump()
        plan = authoring.plan_condition(options.pop("workflow_id"), **options)
        return _gate_agent_write(
            "condition",
            lambda: _workflow_store_or_error().review_data(
                plan["workflow_id"], plan["data"], expected_fingerprint=plan["expected_fingerprint"]),
            lambda: authoring.publish_condition(plan))
    except AuthoringError as exc:
        return _authoring_error(exc)
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)


@app.post("/api/agent/authoring/conditions/test")
def agent_test_condition(req: AgentConditionTestRequest):
    try:
        with _RUN_START_LOCK:
            conflict = _input_owner_conflict()
            if conflict:
                raise AuthoringError("input_conflict", conflict[1], 409)
            _SCREEN_CAPTURE_ACTIVE.set()
            try:
                return _authoring_or_error().test_condition(
                    req.workflow_id, req.condition_name)
            finally:
                _SCREEN_CAPTURE_ACTIVE.clear()
    except AuthoringError as exc:
        _SCREEN_CAPTURE_ACTIVE.clear()
        return _authoring_error(exc)


def _write_review_verification(summary, review):
    """✍️ 허락 창의 '실제로 돌려 본 기록' 칸: 지금 버전의 확인 상태, 바뀔 버전의 결과 조건 이름,
    허락 전에 돌려 볼 때 받을 입력값 선언. 새로 만드는 매크로면 지금 버전이 없다(current=None)."""
    workflow = str(summary.get("workflow") or "")
    after = review.get("after") if isinstance(review.get("after"), dict) else {}
    return {
        "current": _saved_verification(workflow) if summary.get("exists") else None,
        "success_conditions": list(review.get("success_conditions") or []),
        # 시험 실행 때 사람이 넣을 값. 비밀 입력은 기본값이 없다(workflow_inputs가 막는다).
        "trial_inputs": [
            {key: d.get(key) for key in ("name", "type", "required", "default", "note") if key in d}
            for d in (after.get("inputs") or []) if isinstance(d, dict)],
    }


def _write_trial_target(summary, review):
    """허락 전에 돌려 볼 것 - review_write의 after는 저장될 모습 그대로다(_saved_shape)."""
    after = review.get("after")
    if not isinstance(after, dict) or review.get("metadata_only"):
        return None
    return {"workflow": str(summary.get("workflow") or ""), "data": after,
            "fingerprint": behavior_fingerprint(after),
            "success_conditions": list(review.get("success_conditions") or [])}


_agent_write_gated = contextvars.ContextVar("agent_write_gated", default=False)


def _guard_agent_store_write(filename):
    """허락 절차를 건너뛴 AI 쓰기를 파일 앞에서 막는다. 새 쓰기 길을 만들다 잊어도 조용히 뚫리지 않게.
    직접 승인의 저장은 앱 창의 허락 요청에서 돌아 AI 문 표시가 없고, 오토는 _perform_auto_write가 표시한다."""
    if _agent_write_door.get() and not _agent_write_gated.get():
        raise WorkflowStoreError(
            "write_not_gated", f"승인 절차를 거치지 않은 AI 사용을 차단했습니다: {filename}", 500)


def _gate_agent_write(kind, review, perform):
    """✍️ 직접 승인 모드면 AI의 쓰기를 대기열에 두고 '허락을 기다림'(202)을 돌려준다(backend/agent_write_approvals.py).
    오토 모드이거나 AI 문으로 오지 않은 호출(앱 안·시험)은 바로 쓴다. review()가 틀린 요청을 먼저 걸러 낸다."""
    if not _agent_write_door.get():
        return perform()
    if _agent_write_mode() == "auto":
        return _perform_auto_write(kind, review, perform)
    reviewed = review()
    summary = _write_review_summary(kind, reviewed)
    summary["verification"] = None if reviewed.get("metadata_only") else _write_review_verification(summary, reviewed)
    requester = _agent_connection_context.get()

    def perform_as_requester():
        # 허락은 앱 창에서 누르지만 쓰는 것은 AI의 요청이다 - 🕘 버전 기록의 '누가'가 'AI (연결 이름)'로 남게 한다.
        token = _agent_connection_context.set(requester)
        try:
            return perform()
        finally:
            _agent_connection_context.reset(token)
    entry = agent_write_approvals.request(
        kind=summary["kind"], workflow=summary["workflow"],
        connection=requester, summary=summary, perform=perform_as_requester,
        trial_target=_write_trial_target(summary, reviewed))
    broadcast_status(f"🤖 {summary['title']}: '{summary['workflow']}' - 화면에서 확인하세요.")
    try:
        app_notifier.show_approval_notice()
    except Exception:
        pass
    return JSONResponse(status_code=202, content={
        "status": "approval_required", "code": "write_approval_required",
        "write_request_id": entry["request_id"], "workflow": summary["workflow"], "kind": summary["kind"],
        "message": ("직접 승인 모드입니다. 사용자가 RUNNIVE 화면에서 변경될 내용을 보고 승인해야 저장됩니다. "
                    "승인하면 이 요청 그대로 저장되니 같은 요청을 다시 전송하지 말고, 사용자에게 승인을 부탁한 뒤 "
                    "get_workflow_write로 결과를 확인하세요."),
    })


def _perform_auto_write(kind, review, perform):
    """오토 모드: 바로 쓰고, 사람이 처음 ▶할 때 보여 줄 '무엇이 바뀌었나'를 남긴다(4차 점검 A1)."""
    try:
        summary = _write_review_summary(kind, review())
    except Exception:
        summary = None          # 틀린 요청이면 perform이 같은 오류를 낸다
    gated = _agent_write_gated.set(True)
    try:
        result = perform()
    finally:
        _agent_write_gated.reset(gated)
    if summary and isinstance(result, dict) and result.get("status") != "error":
        _note_ai_change_unseen(summary, _agent_connection_context.get())
    return result


@app.get("/api/agent/workflow-writes/{request_id}")
def agent_get_workflow_write(request_id: str):
    try:
        entry = agent_write_approvals.status(request_id, _agent_connection_context.get())
        # 바뀐 점("키 'F' → '●'")은 사람이 보는 허락 창의 것이다. 녹화로 친 비밀번호의 원래 글자가 들어 있을 수 있다.
        entry["summary"].pop("diff", None)
        return scrub_secrets(entry)          # 바뀐 뒤 모습('after')의 글에는 되돌린 저장한 보안 키가 들어 있을 수 있다
    except WriteApprovalError as exc:
        return _write_approval_error(exc)


@app.post("/api/agent/recovery/recipes")
def agent_save_recovery_recipe(req: AgentRecoverySaveRequest):
    try:
        preview = _workflow_store_or_error().preview_patch(
            req.workflow_id, req.patch, expected_fingerprint=req.expected_fingerprint)
        if not preview["valid"]:
            return JSONResponse(status_code=400, content={
                "status": "error", "code": "invalid_recovery_patch",
                "message": "복구 패치 검증에 실패했습니다.", "preview": preview,
            })
        result = recovery_recipe_store.save(**req.model_dump())
        result["preview"] = preview
        return result
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except RecoveryRecipeError as exc:
        return _recovery_error(exc)


@app.get("/api/agent/recovery/recipes")
def agent_find_recovery_recipes(
    failure_signature: str, workflow_id: str = "", limit: int = 5,
):
    try:
        legacy = agent_runtime.legacy_signatures(failure_signature) if agent_runtime is not None else ()
        return recovery_recipe_store.find(failure_signature, workflow_id, limit, legacy=legacy)
    except RecoveryRecipeError as exc:
        return _recovery_error(exc)


@app.post("/api/agent/recovery/recipes/{recipe_id}/apply")
def agent_apply_recovery_recipe(recipe_id: str, req: AgentRecoveryApplyRequest):
    try:
        recipe = recovery_recipe_store.get(recipe_id, include_patch=True)
        recipe_workflow = str(recipe.get("workflow_id") or "")
        if (
            recipe_workflow
            and recipe_workflow.strip().casefold()
            != str(req.workflow_id or "").strip().casefold()
        ):
            raise RecoveryRecipeError(
                "recovery_workflow_mismatch", "이 복구 방법은 다른 매크로용입니다.", 409)
        if req.preview:
            result = _workflow_store_or_error().preview_patch(
                req.workflow_id, recipe["patch"],
                expected_fingerprint=req.expected_fingerprint)
            result["recipe_id"] = recipe_id
            return result
        denied = _also_needs_author()
        if denied is not None:
            return denied
        store = _workflow_store_or_error()

        def perform():
            result = store.patch(
                req.workflow_id, recipe["patch"],
                expected_fingerprint=req.expected_fingerprint)
            result["recipe_id"] = recipe_id
            result["verification_required"] = True
            # 이 지문으로 돈 실행만 이 복구 방법의 성적에 들어간다(r25) - 허락 모드면 사람이 허락해 실제로 쓴 뒤에 남는다.
            try:
                recovery_recipe_store.note_applied(recipe_id, result.get("fingerprint"))
            except Exception as exc:
                print(f"[Ornel] 복구 방법 적용 기록 실패: {exc}")
            return result
        return _gate_agent_write(
            "recipe", lambda: store.review_write(
                req.workflow_id, patch=recipe["patch"], expected_fingerprint=req.expected_fingerprint),
            perform)
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except RecoveryRecipeError as exc:
        return _recovery_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)

@app.post("/api/agent/workflows/validate")
def agent_validate_workflow(req: AgentWorkflowValidateRequest):
    try:
        return _workflow_store_or_error().validate(req.script, maybe_saved=True)
    except WorkflowStoreError as exc:
        return _workflow_error(exc)

@app.post("/api/agent/workflows/simple")
def agent_save_simple_workflow(req: AgentSimpleWorkflowSaveRequest):
    try:
        store = _workflow_store_or_error()

        def review():
            compiled, script = store.compile_simple(
                req.name, req.steps, inputs=req.inputs, variables=req.variables, metadata=req.metadata)
            return store.review_write(req.name, text=script, overwrite=bool(req.overwrite),
                                      expected_fingerprint=req.expected_fingerprint,
                                      metadata=compiled["metadata"])
        return _gate_agent_write("create", review, lambda: store.save_simple(
            req.name, req.steps, inputs=req.inputs, variables=req.variables,
            metadata=req.metadata, overwrite=bool(req.overwrite),
            expected_fingerprint=req.expected_fingerprint,
        ))
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)

@app.post("/api/agent/workflows")
def agent_create_workflow(req: AgentWorkflowCreateRequest):
    try:
        store = _workflow_store_or_error()
        return _gate_agent_write(
            "create",
            lambda: store.review_write(req.name, text=req.script, overwrite=bool(req.overwrite),
                                       expected_fingerprint=req.expected_fingerprint, metadata=req.metadata),
            lambda: store.create(
                req.name, req.script, overwrite=bool(req.overwrite), metadata=req.metadata,
                expected_fingerprint=req.expected_fingerprint))
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)

@app.get("/api/agent/workflows")
def agent_find_workflows(query: str = "", limit: int = 10):
    try:
        result = _workflow_store_or_error().find(query, limit)
        # ✅ AI도 이 버전이 실제 실행에서 결과 조건까지 통과했는지 안다 - 확인 전이면 결과 조건을 넣고 실제로 돌려 볼 일이다.
        for item in result.get("workflows") or []:
            state = _saved_verification(item.get("id"))
            if state:
                item["verification"] = {k: state.get(k) for k in ("state", "label", "at", "conditions") if k in state}
        return result
    except WorkflowStoreError as exc:
        return _workflow_error(exc)

@app.post("/api/agent/workflows/run")
def agent_run_workflow(req: AgentWorkflowRunRequest):
    try:
        store = _workflow_store_or_error()
        metadata = store.resolve(req.workflow)
        run_mode = str(req.mode or "live").strip().lower()
        # 매크로가 입력을 선언했으면 그 선언으로, 아니면 카탈로그로(옛 매크로) 본다.
        validate_for_run = getattr(store, "validate_inputs_for_run", None)
        inputs = (validate_for_run(metadata, req.inputs or {}, mode=run_mode) if validate_for_run
                  else store.validate_inputs(metadata, req.inputs or {}))
        with _RUN_START_LOCK:
            if _ACTION_TEST_ACTIVE.is_set():
                raise AgentRuntimeError(
                    "run_conflict", "액션 테스트가 실행 중입니다. 끝난 뒤 다시 시도하세요.", 409)
            if _recording_active_or_starting():
                raise AgentRuntimeError(
                    "run_conflict", "화면 녹화 준비 또는 녹화 중에는 실행할 수 없습니다.", 409)
            auxiliary_conflict = _auxiliary_input_conflict()
            if auxiliary_conflict:
                _reason, message = auxiliary_conflict
                raise AgentRuntimeError("run_conflict", message, 409)
            runtime = _agent_runtime_or_error()
            _validate_recovery_recipe_for_run(req.recovery_recipe_id, metadata["id"])
            approved_fingerprint = (
                _require_run_approval(runtime, metadata["id"], inputs=inputs, mode=run_mode,
                                      catalog_schema=metadata.get("input_schema") or {})
                if run_mode == "live" else None
            )
            run = _start_run_keeping_approval(
                runtime, metadata["id"], engine, inputs=inputs, mode=run_mode,
                success_conditions=metadata.get("success_conditions") or [],
                output_schema=metadata.get("output_schema") or {},
                recovery_recipe_id=req.recovery_recipe_id,
                expected_fingerprint=approved_fingerprint,
                owner=_agent_connection_context.get(),
                secret_input_names=_schema_secret_names(metadata.get("input_schema")),
            )
        if req.wait:
            run = runtime.wait_for_run(
                run["run_id"], max(0.0, min(float(req.timeout_seconds), 3600.0)),
                detail=req.detail if req.detail in {"compact", "full"} else "compact")
        run = _with_recovery_suggestions(run)
        run["workflow"] = metadata
        return run
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except AgentRuntimeError as exc:
        _note_refused_start(req.workflow, exc)
        return _agent_error(exc)

@app.get("/api/agent/workflows/{workflow_id}/source")
def agent_get_workflow_source(workflow_id: str):
    try:
        return _workflow_store_or_error().get_source(workflow_id)
    except WorkflowStoreError as exc:
        return _workflow_error(exc)

@app.post("/api/agent/workflows/{workflow_id}/patch")
def agent_patch_workflow(workflow_id: str, req: AgentWorkflowPatchRequest):
    try:
        store = _workflow_store_or_error()
        return _gate_agent_write(
            "patch",
            lambda: store.review_write(workflow_id, patch=req.patch,
                                       expected_fingerprint=req.expected_fingerprint),
            lambda: store.patch(workflow_id, req.patch, expected_fingerprint=req.expected_fingerprint))
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)

def _metadata_review(store, workflow_id, lines):
    """본문은 그대로이고 설정만 바뀐다 - 돌려 볼 것이 없다(metadata_only)."""
    snapshot = store.get_data(workflow_id)
    return {"id": snapshot.get("id") or workflow_id, "exists": True, "base": snapshot["data"],
            "after": snapshot["data"], "diff": {"전역설정": lines}, "metadata_only": True}


@app.post("/api/agent/workflows/{workflow_id}/metadata")
def agent_set_workflow_metadata(workflow_id: str, req: AgentWorkflowMetadataRequest):
    try:
        store = _workflow_store_or_error()
        metadata = dict(req.metadata or {})
        current = store.metadata_for(workflow_id) or {}
        # 안 적은 칸은 지금 값 그대로 - 설명만 고치려다 안전 설정이 풀리지 않게(5차 점검 A1).
        for key in ("safety", "success_conditions"):
            if key not in metadata and key in current:
                metadata[key] = current[key]
        lowered = metadata_safety_lowered(current, metadata)
        if not lowered:
            return store.set_metadata(workflow_id, metadata)
        return _gate_agent_write(
            "safety", lambda: _metadata_review(store, workflow_id, lowered),
            lambda: store.set_metadata(workflow_id, metadata))
    except WorkflowStoreError as exc:
        return _workflow_error(exc)
    except WriteApprovalError as exc:
        return _write_approval_error(exc)

@app.get("/api/agent/info")
def agent_info():
    runtime = _agent_runtime_or_error()
    return {
        "status": "ok",
        "name": "Ornel Agent Bridge",
        "version": 1,
        "active_run": runtime.get_active_run(),
        "capabilities": [
            "list_macros", "author_workflow", "run_macro", "get_run", "stop_run",
            "send_signal", "submit_decision",
        ],
    }

@app.get("/api/agent/health")
def agent_health():
    interactive = True
    screen = None
    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            interactive = bool(user32.GetForegroundWindow())
            screen = {"width": int(user32.GetSystemMetrics(0)),
                      "height": int(user32.GetSystemMetrics(1))}
        except Exception:
            interactive = False
    return {
        "status": "ready",
        "app": APP_NAME,
        "pid": os.getpid(),
        "engine_ready": engine is not None and agent_runtime is not None,
        "session_interactive": interactive,
        "screen": screen,
        "active_run": agent_runtime.get_active_run() if agent_runtime is not None else None,
        "data_dir": DATA_DIR,
    }

@app.get("/api/agent/macros")
def agent_list_macros():
    try:
        runtime = _agent_runtime_or_error()
        macros = runtime.list_macros(engine)
        return {"macros": macros, "count": len(macros),
                "active_run": runtime.get_active_run()}
    except AgentRuntimeError as exc:
        return _agent_error(exc)

@app.get("/api/agent/runs/active")
def agent_active_run():
    try:
        return {"active_run": _agent_runtime_or_error().get_active_run(include_external=True)}
    except AgentRuntimeError as exc:
        return _agent_error(exc)

@app.post("/api/agent/runs")
def agent_start_run(req: AgentRunRequest):
    try:
        # 잠금은 start_run()이 **끝날 때까지** 잡고 있어야 한다. 예전엔 runtime 객체를 꺼낼
        # 때만 잡고 바로 놓았는데, 그러면 두 시작 경로가 서로 다른 잠금을 보게 된다:
        #   메인   : _RUN_START_LOCK 안에서 has_active_run() 확인 -> 창 최소화 -> start_macro()
        #   에이전트: AgentRuntime._lock 안에서 engine.is_running 확인 -> 자기 엔진 start_macro()
        # 에이전트가 이 잠금을 놓은 직후 스레드가 넘어가면, 메인은 "에이전트 실행 없음"을 보고
        # 창을 최소화하는 동안(진짜 UI 호출이라 시간이 든다) 에이전트는 "메인 실행 안 함"을
        # 본다. 둘 다 통과해서 **두 엔진이 동시에 마우스를 움직인다** - 클릭이 뒤섞이고
        # 사용자는 어느 쪽이 낸 입력인지 알 수 없다.
        # wait_for_run은 최대 1시간까지 기다리므로 잠금 밖에 둔다(안 그러면 그동안 앱의
        # 시작 버튼이 통째로 막힌다).
        with _RUN_START_LOCK:
            if _ACTION_TEST_ACTIVE.is_set():
                raise AgentRuntimeError(
                    "run_conflict", "액션 테스트가 실행 중입니다. 끝난 뒤 다시 시도하세요.", 409)
            if _recording_active_or_starting():
                raise AgentRuntimeError(
                    "run_conflict", "화면 녹화 준비 또는 녹화 중에는 실행할 수 없습니다.", 409)
            auxiliary_conflict = _auxiliary_input_conflict()
            if auxiliary_conflict:
                _reason, message = auxiliary_conflict
                raise AgentRuntimeError("run_conflict", message, 409)
            runtime = _agent_runtime_or_error()
            _validate_recovery_recipe_for_run(
                req.recovery_recipe_id, req.macro or "current")
            # 입력이 맞지 않는 실행은 시작할 수 없다 - 사람에게 허락을 묻기 **전에** 거절한다.
            runtime.check_run_inputs(req.macro or "current", engine, req.inputs or {}, req.mode)
            approved_fingerprint = _require_run_approval(
                runtime, req.macro or "current", inputs=req.inputs or {},
                variables=req.variables or {}, mode=req.mode)
            run = _start_run_keeping_approval(
                runtime, req.macro or "current", engine,
                variables=req.variables or {}, inputs=req.inputs or {}, mode=req.mode,
                success_conditions=req.success_conditions or [],
                output_schema=req.output_schema or {},
                recovery_recipe_id=req.recovery_recipe_id,
                expected_fingerprint=approved_fingerprint,
                owner=_agent_connection_context.get(),
                secret_input_names=_catalog_secret_names(req.macro or "current"),
            )
        if req.wait:
            run = runtime.wait_for_run(
                run["run_id"], max(0.0, min(float(req.timeout_seconds), 3600.0)),
                detail=req.detail if req.detail in {"compact", "full"} else "compact")
        return _with_recovery_suggestions(run)
    except AgentRuntimeError as exc:
        _note_refused_start(req.macro or "current", exc)
        return _agent_error(exc)

@app.get("/api/agent/runs/{run_id}")
def agent_get_run(run_id: str, log_limit: int = 80, detail: str = "compact"):
    try:
        return _with_recovery_suggestions(_agent_runtime_or_error().get_run(
            run_id, log_limit, detail if detail in {"compact", "full"} else "compact"))
    except AgentRuntimeError as exc:
        return _agent_error(exc)


@app.post("/api/agent/runs/{run_id}/checkpoint-view")
def agent_checkpoint_view(run_id: str, refresh: bool = False):
    runtime = _agent_runtime_or_error()
    claim = None

    def release_claim():
        if not claim:
            return
        try:
            runtime.release_checkpoint_view(run_id, claim.get("checkpoint_id"))
        except Exception:
            pass

    try:
        with _RUN_START_LOCK:
            claim = (runtime.claim_checkpoint_view(run_id, refresh=True) if refresh
                     else runtime.claim_checkpoint_view(run_id))
            if claim.get("already_delivered"):
                return claim
            _SCREEN_CAPTURE_ACTIVE.set()
            try:
                result = _authoring_or_error().observe_screen(
                    region=claim.get("region"), max_width=1280,
                    allow_active_agent_run=True, window=claim.get("window"),
                )
                raw = _authoring_or_error().observation_png(result["observation_id"])
            finally:
                _SCREEN_CAPTURE_ACTIVE.clear()
        result.update({
            "run_id": run_id,
            "checkpoint_id": claim.get("checkpoint_id"),
            "capture_regions": claim.get("capture_regions") or [],
        })
        _note_ai_screen_look(claim.get("region"))
        runtime.record_external_metric(run_id, "screen_captures", 1)
        if raw is not None:
            _note_ai_photo_sent(raw, claim.get("region"), claim.get("window"))
            import base64
            result["image_base64"] = base64.b64encode(raw).decode("ascii")
            result["mime_type"] = "image/png"
        return result
    except AuthoringError as exc:
        release_claim()
        _SCREEN_CAPTURE_ACTIVE.clear()
        return _authoring_error(exc)
    except AgentRuntimeError as exc:
        release_claim()
        _SCREEN_CAPTURE_ACTIVE.clear()
        return _agent_error(exc)
    except Exception:
        release_claim()
        _SCREEN_CAPTURE_ACTIVE.clear()
        raise

@app.post("/api/agent/runs/{run_id}/stop")
def agent_stop_run(run_id: str):
    try:
        return _agent_runtime_or_error().stop_run(run_id, caller=_agent_connection_context.get())
    except AgentRuntimeError as exc:
        return _agent_error(exc)

@app.post("/api/agent/runs/{run_id}/decision")
def agent_submit_decision(run_id: str, req: AgentDecisionRequest):
    try:
        return _agent_runtime_or_error().submit_decision(
            run_id, req.checkpoint_id, req.detected, req.message, req.values or {},
            value=req.value, cannot_decide=req.cannot_decide, caller=_agent_connection_context.get())
    except AgentRuntimeError as exc:
        return _agent_error(exc)

class AgentNotifyRequest(BaseModel):
    message: str


@app.post("/api/agent/notify")
def agent_notify(req: AgentNotifyRequest):
    """명령줄(차례 실행·--notify)이 결과 요약을 사용자가 설정한 원격 알림으로 보낸다(4차 점검 D5).
    **명령줄만**(로컬 열쇠) - AI 연결이 이 길로 사용자 휴대폰에 글을 보내지 못하게 한다. 화면 사진은 안 붙인다."""
    if _agent_connection_context.get() != "local":
        return JSONResponse(status_code=403, content={
            "status": "error", "code": "local_only", "message": "알림 전송은 명령줄에서만 사용할 수 있습니다."})
    text = str(req.message or "").strip()[:3500]
    if not text:
        return {"status": "error", "code": "empty", "message": "전송할 프롬프트가 비어 있습니다."}
    broadcast_status(text.splitlines()[0])
    _send_notify_alert(text, include_screenshot=False)
    return {"status": "ok"}


@app.post("/api/agent/signals")
def agent_send_signal(req: AgentSignalRequest):
    if req.status not in ("ok", "error"):
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "invalid_signal_status",
            "message": "신호 상태는 ok 또는 error만 사용할 수 있습니다.",
        })
    # `Ornel.exe --agent signal`이 이 길로 온다. 예전엔 **AI가 시작한 실행에만** 전달돼서,
    # 사람이 ▶로 시작한 매크로에는 배치 파일이 보낸 신호가 닿지 않았다(/api/signal은 둘 다 됐다).
    # AI 실행이 있으면 그쪽이 먼저고, 없으면 지금 도는 일반 실행으로 보낸다.
    if agent_runtime is not None and agent_runtime.has_active_run():
        try:
            return agent_runtime.send_signal(req.name, req.status, req.message)
        except AgentRuntimeError as exc:
            return _agent_error(exc)
    if not getattr(engine, "is_running", False):
        return JSONResponse(status_code=409, content={
            "status": "error", "code": "no_active_run",
            "message": "신호를 받을 매크로가 실행 중이 아닙니다.",
        })
    if not engine.receive_signal(req.name, req.status, req.message or ""):
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "unknown_signal",
            "message": f"현재 매크로에 정의되지 않은 신호입니다: {req.name}",
        })
    return {"status": "received", "name": req.name, "signal_status": req.status}


def _cache_script_source(text):
    """Keep authored comments/spacing while the complete engine state remains identical."""
    fingerprint = engine.macro_fingerprint()
    if not fingerprint:
        return
    _SCRIPT_SOURCE_CACHE.pop(fingerprint, None)
    _SCRIPT_SOURCE_CACHE[fingerprint] = text
    while len(_SCRIPT_SOURCE_CACHE) > _SCRIPT_SOURCE_CACHE_LIMIT:
        _SCRIPT_SOURCE_CACHE.popitem(last=False)


def _cached_script_source():
    fingerprint = engine.macro_fingerprint()
    text = _SCRIPT_SOURCE_CACHE.get(fingerprint)
    if text is not None:
        _SCRIPT_SOURCE_CACHE.move_to_end(fingerprint)
    return text

def _engine_state_for_script():
    """Same shape MacroEngine.save_to_file() writes - script mode is just another
    serialization of a save file, not a separate data model."""
    return engine.macro_data_dict()


def _script_revision_conflict(expected_fingerprint):
    """Reject a write based on stale text instead of silently overwriting newer engine state."""
    current = engine.macro_fingerprint()
    if expected_fingerprint and expected_fingerprint != current:
        return JSONResponse(status_code=409, content={
            "status": "conflict",
            "message": "스크립트를 읽은 뒤 매크로가 다른 곳에서 변경되었습니다. 새로 불러온 뒤 다시 수정하세요.",
            "expected_fingerprint": expected_fingerprint,
            "current_fingerprint": current,
        })
    return None

@app.post("/api/script/export")
def export_script():
    try:
        text = _cached_script_source()
        if text is None:
            os.makedirs(SCRIPT_ASSETS_DIR, exist_ok=True)
            text = script_format.generate_script(
                _engine_state_for_script(), assets_dir=SCRIPT_ASSETS_DIR)
    except Exception as e:
        return {"status": "error", "message": f"내보내기 실패: {e}"}
    return {"status": "ok", "script": text, "fingerprint": engine.macro_fingerprint()}

def _keep_saved_baseline(saved_before):
    """스크립트를 적용해도 '마지막으로 파일에 저장한 모습'은 그대로다(2026-11-08 실제 화면).

    적용은 load_from_file을 빌려 쓰는데, 그 함수는 '방금 파일에서 연 것 = 저장된 상태'로 표시한다. 그래서
    스크립트 모드에서 적용하거나 조각을 고치면 저장 안 한 변경이 없는 것으로 보여 1분 자동 백업이 멈추고,
    저장하지 않고 창을 닫아도 묻지 않아 고친 내용을 잃었다. 적용 전의 기준을 되돌려 놓는다 - 파일과 같으면
    여전히 깨끗하다(버전 되돌리기는 파일을 다시 쓴 뒤 스스로 저장됨으로 표시한다)."""
    engine._saved_fingerprint = saved_before


class ScriptImportRequest(BaseModel):
    script: Optional[str] = None
    filename: Optional[str] = None  # if given, reads saves/<filename>.ams instead of `script`
    expected_fingerprint: Optional[str] = None

def _restore_masked_script(data, base):
    """AI가 읽은 가린 글을 받아 편집기에 붙여 적용해도 진짜 키가 ●로 덮이지 않게 한다(파일을 여는 길에서는 부르지 않는다)."""
    return restore_masked(data, base, lambda state: scrub_secrets(credentials.mask_typed(state)[0]))


@app.post("/api/script/import")
@_record_review_document_change("imported")
def import_script(req: ScriptImportRequest):
    conflict = _script_revision_conflict(req.expected_fingerprint)
    if conflict:
        return conflict
    if req.filename:
        try:
            fname = _safe_saved_filename(req.filename, ".ams")
        except ValueError as e:
            return {"status": "error", "message": str(e)}
        filepath = os.path.join(SAVES_DIR, fname)
        if not os.path.exists(filepath):
            return {"status": "error", "message": f"파일을 찾을 수 없습니다: {fname}"}
        try:
            with open(filepath, 'r', encoding='utf-8-sig') as f:        # 메모장·PowerShell이 붙이는 BOM도 받는다(.json과 같게)
                text = f.read()
        except UnicodeDecodeError:
            return {"status": "error", "message": f"'{fname}'은(는) UTF-8 텍스트가 아니라 읽을 수 없습니다. "
                                                  "메모장에서 인코딩을 UTF-8로 선택해 다시 저장하세요."}
        except OSError as exc:
            return {"status": "error", "message": f"파일을 불러오지 못했습니다: {exc}"}
    elif req.script is not None:
        text = req.script
    else:
        return {"status": "error", "message": "script 또는 filename 중 하나가 필요합니다."}

    parse_warnings = []
    try:
        data = sent = script_format.parse_script(text, assets_dir=SCRIPT_ASSETS_DIR, warnings=parse_warnings)
        if not req.filename:
            base = _engine_state_for_script()
            data = _restore_masked_script(data, base)
            if has_masked_keys(data) and not has_masked_keys(base):      # 다른 매크로의 가린 글을 붙였다
                parse_warnings.append(MASKED_COPY_NOTE)
    except script_format.ScriptParseError as e:
        return {"status": "error", "message": e.raw_message, "line": e.line_no}
    except MaskedValueError as e:
        return {"status": "error", "message": str(e)}

    # Parsing can take noticeable time on a large document. Recheck inside the commit lock so
    # two agents that started from the same fingerprint cannot both apply successfully.
    with _SCRIPT_APPLY_LOCK:
        conflict = _script_revision_conflict(req.expected_fingerprint)
        if conflict:
            return conflict
        before = _capture_snapshot()
        # Reuse load_from_file's exact restore/migration logic by round-tripping through a temp
        # file, so script imports inherit every save-format migration and validation fix.
        tmp_path = os.path.join(SAVES_DIR, "_script_import_tmp.json")
        if "run_overrides" not in data:   # 글에 이 매크로만 칸이 없으면, 값이 그대로인 칸은 계속 기본값을 따른다
            data = {**data, "run_overrides": engine.run_overrides_after_edit(data)}
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, default=str)
        saved_before = getattr(engine, "_saved_fingerprint", None)
        try:
            if not engine.load_from_file(tmp_path):
                raise ValueError("임시 스크립트 상태를 불러오지 못했습니다.")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        _keep_saved_baseline(saved_before)
        save_snapshot(before)
        if data is not sent:       # 편집기에 ●가 남지 않게 되돌린 내용으로 다시 적는다(주석은 옮긴다)
            text = script_format.generate_script(_engine_state_for_script(), assets_dir=SCRIPT_ASSETS_DIR, comments_from=text)
        _cache_script_source(text)
        applied_fingerprint = engine.macro_fingerprint()
    broadcast_status("글 형식(.ams) 내용을 반영했습니다")   # '스크립트 적용됨'은 처음 쓰는 사람이 모르는 말이었다(2026-11-23 18차 b)
    broadcast_state_update()
    return {"status": "imported", "fingerprint": applied_fingerprint, "warnings": parse_warnings}

class SignalRequest(BaseModel):
    name: str
    status: Optional[str] = "ok"      # "ok" | "error"
    message: Optional[str] = ""


@app.post("/api/signal")
def receive_signal(req: SignalRequest):
    """📨 다른 프로그램이 "끝났다 / 실패했다"를 알려오는 창구.

    화면을 훔쳐보는 대신 **알려주게** 하는 방식이라, OCR·이미지 매칭과 달리 추측이 아니라
    사실이다. 사용자는 자기 프로그램이 이 주소로 한 줄만 보내게 고치면 된다(그 고치는 일을
    AI에게 시키라고 조건 편집 창이 프롬프트를 만들어 준다).

    인증은 두지 않았다. 사용자의 다른 프로그램이 한 줄로 보내는 창구라, 앱 창 세션 비밀값
    (_require_session)에서도 빼 두었다. 대신 **지금 매크로에 있는 신호 이름만** 받아들여
    옛 스크립트가 흘려보낸 신호가 엉뚱한 트리거를 깨우는 사고를 막는다(engine.receive_signal).
    """
    resolved_status = req.status or "ok"
    if resolved_status not in ("ok", "error"):
        return JSONResponse(status_code=400, content={
            "status": "error", "code": "invalid_signal_status",
            "message": "신호 상태는 ok 또는 error만 사용할 수 있습니다.",
        })
    # 에이전트 실행은 편집 엔진과 분리된 스냅샷 엔진에서 돈다. 기존 외부 프로그램이 쓰던
    # /api/signal 주소를 그대로 유지하면서도 신호가 실제 실행 중인 쪽에 도달하도록 우선
    # 라우팅한다. 이름 허용 검사는 두 엔진 모두 receive_signal 내부에서 동일하게 수행한다.
    if agent_runtime is not None and agent_runtime.has_active_run():
        try:
            result = agent_runtime.send_signal(
                req.name, resolved_status, req.message or "")
            return result
        except AgentRuntimeError:
            accepted = False
    elif not engine.is_running:
        # 시작할 때 보관함을 비우므로 지금 받아도 버려진다 - '받음'이라고 답하지 않는다(/api/agent/signals와 같은 기준).
        return {"status": "ignored",
                "message": "매크로가 실행 중이 아니어서 신호를 받지 않았습니다. 매크로를 시작한 뒤 전송하세요."}
    else:
        accepted = engine.receive_signal(req.name, resolved_status, req.message or "")
    if not accepted:
        return {"status": "ignored",
                "message": f"'{req.name}'은(는) 현재 매크로에 없는 신호 이름입니다."}
    return {"status": "received", "name": req.name}


@app.get("/api/script/outline")
def script_outline():
    """매크로의 **이름과 개수만** 돌려준다 + 안 도는 구성에 대한 경고.

    큰 매크로를 고치려고 전체를 내보내면 AI 에이전트가 읽을 공간을 거기서 다 쓴다.
    먼저 목록을 보고 필요한 부분만 자세히 보게 하려는 것이다.
    """
    state = _engine_state_for_script()
    return {"개요": script_format.outline_state(state),
            "경고": script_format.check_state(state, known_secrets=known_secret_names(),
                                             locked_secrets=locked_secret_names()),
            "fingerprint": engine.macro_fingerprint()}


class ScriptPatchRequest(BaseModel):
    script: str
    # 적용하지 않고 "무엇이 바뀔지"만 돌려받는다. AI 에이전트가 저지르기 **전에** 확인하는 용도.
    preview: Optional[bool] = False
    expected_fingerprint: Optional[str] = None


class ScriptValidateRequest(BaseModel):
    script: str
    expected_fingerprint: Optional[str] = None


@app.post("/api/macro/check")
def check_macro():
    """🧪 검사 - 지금 매크로에서 '돌려도 아무 일도 안 일어나는 흔한 실수'(없는 변수를 읽는 조건, 어디에도 안 쓰는
    액션, 찾을 것이 없는 조건 등)를 돌리지 않고 찾는다. 예전엔 스크립트 모드에서 글을 고칠 때만 보였다 - 도움말은
    '스크립트 모드의 검사'를 권했지만 그런 단추가 없었다(2026-11-08 처음 쓰는 사람 시험). 매크로는 바꾸지 않는다."""
    try:
        exported = export_script()
        if exported.get("status") != "ok":
            return {"status": "error", "message": exported.get("message") or "검사하지 못했습니다."}
        data = script_format.parse_script(exported["script"], assets_dir=SCRIPT_ASSETS_DIR, warnings=[])
        warnings = script_format.check_state(
            data, known_secrets=known_secret_names(), locked_secrets=locked_secret_names())
        warnings += _check_macro_notices(data)
        info = _check_macro_info(data)
    except Exception as exc:
        return {"status": "error", "message": f"검사하지 못했습니다: {exc}"}
    return {"status": "ok", "warnings": warnings, "info": info}


def _scheduled_waits(data):
    """매크로 안의 '매일(요일) 그 시각까지 기다리기' 이름들 - 실행 흐름의 대기 트리거와 사이클 안 트리거 둘 다.
    백그라운드 감시는 기다리지 않으므로 뺀다(사이클 안 트리거의 조건 칸은 cond_index)."""
    conds = data.get("conditions") or []

    def daily(ci):
        if isinstance(ci, bool) or not isinstance(ci, int) or not 0 <= ci < len(conds):
            return None
        cond = conds[ci] or {}
        if cond.get("cond_type") == "time" and cond.get("time_mode") == "daily":
            return cond.get("name") or "시간 조건"
        return None

    names = []
    for item in data.get("global_sequence") or []:
        if isinstance(item, dict) and item.get("type") == "trigger" and not item.get("is_background"):
            names.append(daily(item.get("condition_index")))
    for cycle in data.get("cycles") or []:
        for step in cycle.get("actions") or []:
            if isinstance(step, dict) and step.get("type") == "trigger" and step.get("enabled") is not False:
                names.append(daily(step.get("cond_index", step.get("condition_index"))))
    return [n for n in names if n]


def _check_macro_info(data):
    """🧪 검사의 '확인해 볼 것'이 아닌 참고 - 일부러 그렇게 만든 것이 분명한 것을 실수처럼 세지 않고 맞다고 말해 준다."""
    info = []
    waits = _scheduled_waits(data)
    if (data.get("global_loop_mode") or "infinite") == "infinite" and waits:
        info.append(f"전체 반복이 '무한 반복'이고 ⏰ '{waits[0]}' 대기가 있어, 그 시각마다 한 번씩 실행됩니다 "
                    "— ▶ 시작한 채로 RUNNIVE를 켜 두세요(정지할 때는 F10)")
    return info


def _check_macro_notices(data):
    """🧪 검사에서만 보이는 '일부러일 수도 있는' 것 - 꺼 둔 단계와 끝없이 도는 전체 반복. 고장 난 매크로를 고치던 사용자가
    둘 다 스스로 찾아야 했다(2026-11-11 처음 쓰는 사람 시험 4차). AI 저장 경고(check_state)에는 넣지 않는다 - AI가 일부러 만든
    감시 매크로를 '고치려' 들지 않게."""
    notices = []
    actions = data.get("actions") or {}
    for ci, cycle in enumerate(data.get("cycles") or []):
        off = []
        for si, step in enumerate(cycle.get("actions") or []):
            if isinstance(step, dict) and step.get("enabled") is False:
                act = actions.get(step.get("action_id")) or {}
                off.append(f"{si + 1}번 '{act.get('name') or step.get('type') or '액션'}'")
        if off:
            notices.append(f"사이클 '{cycle.get('name') or ci + 1}'에 꺼 둔 액션이 있어 실행되지 않습니다: {', '.join(off)} "
                           f"— 일부러 끈 것이 아니면 사이클 관리에서 '켜기'를 누르세요")
    # ⏰ '평일 9시마다'처럼 정한 시각을 기다리는 무한 반복은 일부러 만든 것이다 - 실수처럼 세지 않는다(_check_macro_info가
    # 맞다고 말해 준다). 시각을 기다리지 않는 무한 반복만 알린다(2026-11-22 처음 쓰는 사람 시험 10차 a).
    if (data.get("global_loop_mode") or "infinite") == "infinite" and not _scheduled_waits(data):
        notices.append("전체 반복이 '무한 반복'이라 F10으로 정지할 때까지 처음부터 계속 실행됩니다 "
                       "— 한 번만 하려면 왼쪽 '세부 편집'의 🛠️ 전체 실행 관리에서 전체 반복을 '횟수 지정 1'로 변경하세요")
    for name in _variables_only_changed(data):
        notices.append(f"변수 '{name}'을(를) 만들지 않고 계산합니다. 처음 실행하면 0에서 시작합니다 "
                       f"— 이름을 잘못 입력했으면 변수 조작에서 수정하고, 아니면 조건 관리의 변수 목록에 추가하세요")
    notices += _check_launch_notices(data)
    return notices


def _variables_only_changed(data):
    """만들어 두지도, 값을 넣지도 않고 +1처럼 고치기만 하는 변수 이름들 - 대부분 이름을 잘못 적은 것이다."""
    data, changed = json.loads(json.dumps(data, default=str)), set()

    def strip(node):
        if isinstance(node, dict):
            expression = str(node.get("var_edit_expression") or "")
            relative = bool(re.search(r"현재값|\bcurrent\b", expression)) if expression else node.get("var_edit_operator") in ("+", "-", "*", "/", "%")
            if node.get("var_edit_name") and relative:
                changed.add(node.pop("var_edit_name"))
        for child in (node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()):
            strip(child)

    strip(data)
    made = script_format.macro_filled_variable_names(data) | set(data.get("variables") or {})
    made |= {item.get("name") for item in data.get("inputs") or [] if isinstance(item, dict)}
    return sorted(changed - made)


def _launch_target_missing(raw):
    """▶️ 프로그램 실행의 경로를 이 PC에서 못 찾는가. 확실할 때만 True - 변수가 든 경로, 주소(https:·ms-settings:),
    이름만 적은 문서 파일(어디 기준인지 모름)은 판단하지 않는다. 이름만 적은 프로그램은 PATH와 App Paths(엑셀처럼
    PATH에 없어도 이름으로 켜지는 것)를 본다 - 실행도 Windows가 같은 순서로 찾는다."""
    import shutil
    text = str(raw or "").strip().strip('"')
    if not text or "${" in text or re.match(r"^[A-Za-z][A-Za-z0-9+.-]+:", text):
        return False
    path = MacroEngine.resolve_user_path(text).strip('"')
    if os.path.isabs(path) or "\\" in path or "/" in path:
        return not os.path.exists(path)
    lower = path.lower()
    if "." in lower and not lower.endswith((".exe", ".bat", ".cmd", ".com")):
        return False
    names = [path] if lower.endswith((".exe", ".bat", ".cmd", ".com")) else [path, path + ".exe"]
    if any(shutil.which(n) for n in names):
        return False
    try:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for n in names:
                try:
                    with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + n):
                        return False
                except OSError:
                    continue
    except ImportError:
        return False
    return True


def _check_launch_notices(data):
    """▶️ 프로그램 실행 두 가지(2026-11-23 처음 쓰는 사람 시험 19차 b): 프로그램을 이 PC에서 못 찾음, 그리고 기다릴 창과 뒤 사이클의
    '창 안에서' 창이 서로 다름(메모장 → 워드패드로 바꿨는데 창 안에서는 '메모장'으로 남아 실행이 멈출 뻔했다 - 검사가 못 잡았다)."""
    notices = []
    actions = data.get("actions") or {}
    used = []
    for cycle in data.get("cycles") or []:
        for step in cycle.get("actions") or []:
            aid = step if isinstance(step, str) else (step or {}).get("action_id")
            act = actions.get(aid) if aid else None
            if act and act.get("type") == "launch" and act not in used:
                used.append(act)
    for act in used:
        if _launch_target_missing(act.get("path")):
            notices.append(f"▶️ '{act.get('name') or '프로그램 실행'}'의 '{act.get('path')}'을(를) 이 PC에서 찾지 못했습니다 "
                           f"— 경로를 확인하세요(예: 최신 Windows 11에는 워드패드가 없을 수 있습니다)")
    words = lambda t: [w.strip().lower() for w in str(t or "").split("|") if w.strip()]
    for act in used:
        wait = words(act.get("wait_title"))
        if not wait:
            continue
        for ci, cycle in enumerate(data.get("cycles") or []):
            wb = cycle.get("window_binding") or {}
            bound = words(wb.get("title_pattern"))
            if not wb.get("enabled") or not bound:
                continue
            if any(b in w or w in b for b in bound for w in wait):
                continue
            notices.append(f"▶️ '{act.get('name') or '프로그램 실행'}'은(는) '{act.get('wait_title')}' 창을 기다리는데, 사이클 "
                           f"'{cycle.get('name') or ci + 1}'은(는) '{wb.get('title_pattern')}' 창 안에서 합니다 — 같은 창이라면 둘 중 하나를 수정하세요"
                           f"(사이클 머리줄의 🪟)")
    return notices


@app.post("/api/script/validate")
def validate_script(req: ScriptValidateRequest):
    """Parse and compare a complete editor document without mutating the engine."""
    conflict = _script_revision_conflict(req.expected_fingerprint)
    if conflict:
        return conflict
    base = _engine_state_for_script()
    parse_warnings = []
    try:
        data = script_format.parse_script(
            req.script, assets_dir=SCRIPT_ASSETS_DIR, warnings=parse_warnings)
    except script_format.ScriptParseError as e:
        return {
            "status": "invalid", "valid": False,
            "errors": [{"line": e.line_no, "message": e.raw_message}],
            "fingerprint": engine.macro_fingerprint(),
        }
    try:
        data = _restore_masked_script(data, base)
    except MaskedValueError as e:
        return {"status": "invalid", "valid": False, "errors": [{"line": None, "message": str(e)}],
                "fingerprint": engine.macro_fingerprint()}
    summary = script_format.diff_states(base, data)
    # 해석 경고(오타 옵션, 같은 이름의 다른 정의 등)를 맨 앞에 - 편집기는 앞의 세 개만 보여 준다.
    warnings = parse_warnings + summary["경고"] + script_format.check_state(
        data, known_secrets=known_secret_names(), locked_secrets=locked_secret_names())
    return {
        "status": "valid", "valid": True, "summary": summary,
        "warnings": warnings, "errors": [],
        "fingerprint": engine.macro_fingerprint(),
    }


@app.post("/api/script/patch")
@_record_review_document_change("patched")
def patch_script(req: ScriptPatchRequest):
    """스크립트 조각으로 **적어 보낸 것만** 바꾼다. 나머지는 그대로 두고, 아무것도 지우지 않는다.

    /api/script/import는 항상 전체 치환이라, 액션 하나를 고치려 해도 매크로 전부를 다시 써야
    했다. 하나라도 빠뜨리면 그게 곧 소실이었다 - AI 에이전트에게 맡길 때 특히 위험하다.
    적어 보낼 수 있는 것은 `action`/`cycle`/`condition`/`sequence` 네 가지다(SCRIPT_FORMAT.md).

    `preview=true`면 **적용하지 않고** 무엇이 바뀔지만 돌려준다. 응답의 요약과 경고는 적용할
    때도 똑같이 나가므로, 사용자는 AI가 무엇을 건드렸는지 나중에라도 볼 수 있다.
    """
    conflict = _script_revision_conflict(req.expected_fingerprint)
    if conflict:
        return conflict
    base = _engine_state_for_script()

    if req.preview:
        # 미리보기에서는 **오류를 모아서 한 번에** 준다. 한 번에 다섯 군데를 고칠 수 있어야
        # 왕복이 줄고, 어차피 적용하지 않으므로 절반만 해석된 결과가 남을 위험도 없다.
        patch_warnings = []
        data, errors = script_format.patch_script(
            req.script, base, assets_dir=SCRIPT_ASSETS_DIR, collect_errors=True,
            warnings=patch_warnings)
        try:
            data = _restore_masked_script(data, base)
        except MaskedValueError as e:
            errors = errors + [{"line": None, "message": str(e)}]
        summary = script_format.diff_states(base, data)
        summary["경고"] = patch_warnings + summary["경고"] + script_format.check_state(
        data, known_secrets=known_secret_names(), locked_secrets=locked_secret_names())
        return {"status": "preview", "요약": summary,
                "경고": summary["경고"], "오류": errors,
                "fingerprint": engine.macro_fingerprint()}

    # 적용할 때는 첫 오류에서 멈춘다 - 절반만 적용된 매크로가 남는 것이 더 나쁘다.
    patch_warnings = []
    try:
        data = script_format.patch_script(
            req.script, base, assets_dir=SCRIPT_ASSETS_DIR, warnings=patch_warnings)
        data = _restore_masked_script(data, base)
    except script_format.ScriptParseError as e:
        return {"status": "error", "message": e.raw_message, "line": e.line_no}
    except MaskedValueError as e:
        return {"status": "error", "message": str(e)}

    summary = script_format.diff_states(base, data)
    summary["경고"] = patch_warnings + summary["경고"] + script_format.check_state(
        data, known_secrets=known_secret_names(), locked_secrets=locked_secret_names())

    with _SCRIPT_APPLY_LOCK:
        conflict = _script_revision_conflict(req.expected_fingerprint)
        if conflict:
            return conflict
        before = _capture_snapshot()
        previous_source = _cached_script_source()
        # import와 같은 방식으로 load_from_file을 태운다 - 마이그레이션·검증 로직을 한 곳에만 둔다.
        tmp_path = os.path.join(SAVES_DIR, "_script_patch_tmp.json")
        if "run_overrides" not in data:
            data = {**data, "run_overrides": engine.run_overrides_after_edit(data)}
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, default=str)
        saved_before = getattr(engine, "_saved_fingerprint", None)
        try:
            if not engine.load_from_file(tmp_path):
                raise ValueError("임시 스크립트 상태를 불러오지 못했습니다.")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        _keep_saved_baseline(saved_before)
        save_snapshot(before)
        applied_fingerprint = engine.macro_fingerprint()
        # 편집기에 남겨 둔 원문과 조각의 주석을 새 글로 옮겨 둔다 - 부분 수정 한 번에 주석이 사라지지 않게.
        if "#" in (previous_source or "") or "#" in req.script:
            try:
                _cache_script_source(script_format.generate_script(
                    _engine_state_for_script(), assets_dir=SCRIPT_ASSETS_DIR,
                    comments_from=previous_source, comments_fragment=req.script))
            except Exception as exc:
                print(f"[Ornel] 부분 수정 뒤 주석을 이동하지 못했습니다: {type(exc).__name__}: {exc}")
    broadcast_status("스크립트 일부 적용됨")
    broadcast_state_update()
    return {"status": "patched", "요약": summary, "경고": summary["경고"],
            "fingerprint": applied_fingerprint}


class ScriptExportToFileRequest(BaseModel):
    filename: str
    force: bool = False

@app.post("/api/script/export_to_file")
def export_script_to_file(req: ScriptExportToFileRequest):
    """Writes the current macro out as a saves/<filename>.ams text file - the file-based
    counterpart to /api/script/export (which just returns the text). Lets an AI agent (or a
    human) work with the script purely as a file, no running app required to read it afterward."""
    try:
        fname = _safe_saved_filename(req.filename, ".ams")
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    too_long = _new_saved_name_problem(fname)
    if too_long:
        return {"status": "error", "message": too_long}
    filepath = os.path.join(SAVES_DIR, fname)
    conflict = _changed_on_disk(fname, getattr(req, "force", False))
    if conflict:
        return conflict
    try:
        # 디스크에 쓰는 .ams는 **언제나 v2 정식 모양**이다(F-3) - 지금 상태를 v2로 쓰고, 이 상태를
        # 만든 원문(편집기가 기억한 글, 없으면 지금 열려 있는 바로 그 파일)의 주석을 옮겨 붙인다.
        source = _cached_script_source()
        if source is None and os.path.splitext(fname)[0] == getattr(engine, "macro_name", None) \
                and os.path.isfile(filepath):
            with open(filepath, "r", encoding="utf-8-sig") as handle:
                source = handle.read()
        os.makedirs(SCRIPT_ASSETS_DIR, exist_ok=True)
        text = script_format.generate_script(
            _engine_state_for_script(), assets_dir=SCRIPT_ASSETS_DIR, comments_from=source)
    except Exception as e:
        return {"status": "error", "message": f"내보내기 실패: {e}"}
    # 같은 이유로 목적지에 바로 쓰지 않는다(macro_core.save_to_file 주석 참고) - 쓰는 도중
    # 실패하면 이미 저장해 둔 .ams가 반쪽만 남아 스크립트 모드에서 열리지 않는다.
    snapshot_version(fname, author=edit_author(), note="저장 전")
    tmp_out = filepath + ".tmp"
    try:
        with open(tmp_out, 'w', encoding='utf-8') as f:
            f.write(text)
            # 바로 위 주석대로 반쪽 파일을 막으려고 임시 파일을 쓰는데, 디스크에
            # 밀어 넣지 않으면 정작 전원이 끊겼을 때 그 반쪽이 그대로 남는다.
            f.flush()
            os.fsync(f.fileno())
        window_utils.retry_locked(os.replace, tmp_out, filepath)
    except BaseException as e:
        try:
            if os.path.exists(tmp_out):
                os.remove(tmp_out)
        except OSError:
            pass
        return {"status": "error", "message": f"저장 실패(원본은 그대로 있습니다): {e}"}
    _cache_script_source(text)    # 편집기도 방금 저장한 v2 글(주석 포함)을 보게 한다
    add_recent_file(fname)
    _remember_opened_file(fname)
    _mark_ai_change_seen(fname)
    clear_autosave()              # 저장 전의 자동 저장본은 옛것이다(save_macro와 같다)
    engine.mark_saved()           # 방금 지금 내용을 그대로 썼다 - 예전엔 표시하지 않아 .ams로 저장해도 '저장 안 한 변경'이 남았다
    broadcast_status(f"스크립트 저장 완료: {fname}")
    broadcast_state_update()
    warning = _ai_contract_warning(fname)
    return {"status": "saved", "filename": fname, **({"contract_warning": warning} if warning else {})}

# SCRIPT_FORMAT.md lives at the repo root so it's readable straight from source too, not just
# through the running app - see the approved Script Mode plan's note that this must be a single
# source of truth reachable both ways.
SCRIPT_FORMAT_MD_PATH = os.path.join(BASE_DIR, 'SCRIPT_FORMAT.md')

@app.get("/api/script/guide")
def get_script_guide():
    """Serves SCRIPT_FORMAT.md as a downloadable file - the syntax reference an AI agent (or a
    human) needs to read/write .ams scripts without ever touching the running app's REST API."""
    if not os.path.exists(SCRIPT_FORMAT_MD_PATH):
        return PlainTextResponse("SCRIPT_FORMAT.md을 찾을 수 없습니다.", status_code=404)
    return FileResponse(SCRIPT_FORMAT_MD_PATH, media_type='text/markdown', filename='SCRIPT_FORMAT.md')


@app.post("/api/script/guide/save")
def save_script_guide(save_dialog: bool = False):
    """📄 문법 가이드 다운로드. 예전 버튼은 이 주소를 새 창으로 열었는데, 앱 창의 새 창은 기본 브라우저로 나가고
    그 브라우저에는 세션 비밀값이 없어 "앱 화면에서만 쓸 수 있습니다"(403)만 보였다(2026-11-05 실측).
    앱 창에서는 저장 창으로 위치를 골라 쓰고(_save_bytes_via_dialog), 개발 미리보기에서는 파일을 그대로 돌려준다."""
    if not os.path.exists(SCRIPT_FORMAT_MD_PATH):
        return JSONResponse(status_code=404, content={"status": "error", "message": "SCRIPT_FORMAT.md을 찾을 수 없습니다."})
    if save_dialog:
        with open(SCRIPT_FORMAT_MD_PATH, "rb") as handle:
            content = handle.read()
        return _save_bytes_via_dialog(content, "SCRIPT_FORMAT.md", ("Markdown 문서 (*.md)",))
    return FileResponse(SCRIPT_FORMAT_MD_PATH, media_type='text/markdown', filename='SCRIPT_FORMAT.md')

# --- Editor Overlay & Hook ---
import math
import mouse

editor_overlay_instance = None
editor_mouse_hook_handler = None
editor_current_points = []
editor_active = False
editor_drag_index = -1
_EDITOR_STATE_LOCK = threading.RLock()
editor_drag_anchor = None
editor_drag_moved = False
editor_window_context = None
editor_window_anchor = None
editor_session_id = None
editor_screen_check_id = None
editor_last_screen_check_id = None
editor_last_action_type = ""
editor_last_labels = []
editor_last_hide_markers = False
# 화면 녹화 편집기는 번호 찍힌 점 대신 모양(경로·×N 스크롤·클릭)을 보낸다(frontend/record_review.js
# overlayPayload). 그때는 보이는 표시만 눌러 고를 수 있다 - 숨긴 이동 점 수십 개가 여전히
# 클릭을 가로채면 사용자는 아무것도 없는 곳을 눌렀는데 목록이 튀는 것을 본다.
editor_last_shapes = None
editor_interactive = None
# 화면 녹화 편집기의 "실제 화면에서 확인" 중인가. 그동안은 Ornel 창을 내려 두고, 실제 화면
# 위에 고른 것만 그린다(편집 창 위에 좌표가 덧그려져 목록·편집칸을 가리던 문제). ESC나 창으로
# 돌아오면 끝난다. 녹화 중 표시 창(recording_overlay)과는 별개다 - 섞지 않는다.
editor_screen_check = False
EDITOR_SCREEN_CHECK_BANNER = "실제 화면 확인 중 · 표시를 드래그해 이동 · 클릭은 실제 앱에 전달 · ESC로 돌아가기"

def _shift_editor_shape(shapes, index, x, y):
    """끌고 있는 표시를 새 자리로 옮긴다(프론트가 다시 그려 보내기 전까지 잠깐의 공백을 메운다)."""
    for shape in shapes or []:
        if not isinstance(shape, dict) or shape.get("index") != index or "x" not in shape:
            continue
        try:
            dx, dy = x - float(shape["x"]), y - float(shape["y"])
        except (TypeError, ValueError):
            continue
        shape["x"], shape["y"] = x, y
        if isinstance(shape.get("points"), list):
            shape["points"] = [[p[0] + dx, p[1] + dy] for p in shape["points"]
                               if isinstance(p, (list, tuple)) and len(p) >= 2]

def _reset_editor_drag():
    global editor_drag_index, editor_drag_anchor, editor_drag_moved
    editor_drag_index = -1
    editor_drag_anchor = None
    editor_drag_moved = False


def _editor_can_pick_point(index):
    return (0 <= index < len(editor_current_points)
            and (editor_interactive is None or index in editor_interactive))


def _editor_window_is_current():
    if editor_window_anchor is None:
        return True
    hwnd, rect = editor_window_anchor
    context = editor_window_context
    if (context.opened_seq is None or context.opened_seq == _OPENED_SEQ[0]) and _editor_target_rect(hwnd) == rect:
        return True
    _invalidate_editor_window("대상 창이나 매크로가 변경돼 표시를 제거했습니다. 실제 화면 확인을 다시 열어 주세요.")
    return False


def _broadcast_editor_point(event):
    if editor_session_id is not None:
        event["editor_id"] = editor_session_id
    if editor_screen_check_id is not None:
        event["check_id"] = editor_screen_check_id
    if editor_window_context is not None:
        event["window_context"] = editor_window_context.model_dump(exclude_none=True)
    broadcast_event(event)


def _editor_mouse_click_handler(event):
    with _EDITOR_STATE_LOCK:
        _editor_mouse_event_locked(event)


def _editor_mouse_event_locked(event):
    global editor_drag_index, editor_drag_anchor, editor_drag_moved
    preparing_check = editor_screen_check_id is not None and not editor_screen_check
    if not editor_active or editor_last_hide_markers or preparing_check:
        _reset_editor_drag()
        return

    left_button = isinstance(event, mouse.ButtonEvent) and event.button == "left"
    if left_button and event.event_type == "down":
        _reset_editor_drag()
        if not _editor_window_is_current():
            return
        x, y = mouse_event_point(event, mouse)
        nearest_distance = 20.0
        for index, point in enumerate(editor_current_points):
            if len(point) < 2 or not _editor_can_pick_point(index):
                continue
            distance = math.hypot(point[0] - x, point[1] - y)
            if distance < nearest_distance:
                editor_drag_index, nearest_distance = index, distance
        if editor_drag_index >= 0:
            px, py = editor_current_points[editor_drag_index][:2]
            editor_drag_anchor = (x, y, px, py)
            _broadcast_editor_point({"type": "point_clicked", "index": editor_drag_index})
        return

    final = left_button and event.event_type == "up"
    if not final and not isinstance(event, mouse.MoveEvent):
        return
    index = editor_drag_index
    if editor_drag_anchor is None or not _editor_can_pick_point(index):
        _reset_editor_drag()
        return

    cursor_x, cursor_y = mouse_event_point(event, mouse) if final else (event.x, event.y)
    grab_x, grab_y, point_x, point_y = editor_drag_anchor
    x, y = point_x + (cursor_x - grab_x), point_y + (cursor_y - grab_y)
    changed = (x, y) != tuple(editor_current_points[index][:2])
    if final:
        moved = editor_drag_moved
        _reset_editor_drag()
        if not changed and not moved:
            return
    else:
        now = time.monotonic()
        if not changed or now - getattr(_editor_mouse_click_handler, "last_drag_time", 0.0) <= 0.033:
            return

    if not _editor_window_is_current():
        return
    if not final:
        _editor_mouse_click_handler.last_drag_time = now
        editor_drag_moved = True
    editor_current_points[index] = [x, y]
    _shift_editor_shape(editor_last_shapes, index, x, y)
    if editor_overlay_instance:
        editor_overlay_instance.update_points(
            editor_current_points, editor_last_action_type, editor_last_labels,
            editor_last_hide_markers, editor_last_shapes,
        )
    event_type = "point_drag_end" if final else "point_dragged"
    if editor_window_anchor is not None:
        _, rect = editor_window_anchor
        x, y = x - rect[0], y - rect[1]
    _broadcast_editor_point({"type": event_type, "index": index, "x": x, "y": y})

def broadcast_event(evt_dict):
    global _loop, active_websockets
    if not _loop or not active_websockets: return
    msg = json.dumps(evt_dict)
    async def _send():
        for ws in active_websockets:
            try:
                await ws.send_text(msg)
            except: pass
    asyncio.run_coroutine_threadsafe(_send(), _loop)

class EditorWindowContext(BaseModel):
    action_id: StrictStr
    cycle_index: StrictInt | None = None
    opened_seq: StrictInt | None = None


class EditorSessionRequest(BaseModel):
    editor_id: StrictStr | None = None


class EditorStartRequest(EditorSessionRequest):
    action_type: str
    points: List[List[float]]
    labels: Optional[List[str]] = None
    hide_markers: Optional[bool] = False
    shapes: Optional[List[Dict[str, Any]]] = None      # 화면 녹화 편집기의 표시 모양(없으면 예전 번호 점)
    interactive: Optional[List[int]] = None            # 눌러 고를 수 있는 점 번호(없으면 전부)
    window_context: EditorWindowContext | None = None
    check_id: StrictInt | None = None


def _editor_accepts_screen_check(check_id):
    if editor_screen_check or editor_screen_check_id is not None:
        return check_id == editor_screen_check_id
    return check_id is None or editor_last_screen_check_id is None or check_id > editor_last_screen_check_id


def _reserve_editor_check(check_id):
    global editor_screen_check_id, editor_last_screen_check_id
    if check_id is not None:
        editor_screen_check_id = editor_last_screen_check_id = check_id


def _editor_target_rect(hwnd):
    if window_utils.is_minimized(hwnd):
        return None
    rect = window_utils.get_client_rect_on_screen(hwnd)
    if rect and rect[2] > rect[0] and rect[3] > rect[1]:
        return tuple(rect)
    return None


def _resolve_editor_window(context):
    if context.opened_seq is not None and context.opened_seq != _OPENED_SEQ[0]:
        raise ValueError("열린 매크로가 변경됐습니다. 편집 창을 다시 열어 주세요.")
    action = engine.actions.get(context.action_id)
    if not action or action.get("coord_space") != "relative":
        raise ValueError("창 기준 액션이 변경됐습니다. 편집 창을 다시 열어 주세요.")

    bindings = {}
    for index, cycle in enumerate(engine.cycles):
        if not isinstance(cycle, dict):
            continue
        binding = cycle.get("window_binding")
        if not isinstance(binding, dict) or not binding.get("enabled"):
            continue
        steps = cycle.get("actions")
        if not isinstance(steps, (list, tuple)):
            continue
        for step in steps:
            aid = step.get("action_id") if isinstance(step, dict) else step
            if aid == context.action_id:
                bindings[index] = binding
                break

    index = context.cycle_index
    if index is None:
        selected = engine.current_cycle_idx
        if selected in bindings:
            index = selected
        elif len(bindings) == 1:
            index = next(iter(bindings))
    binding = bindings.get(index)
    if binding is None:
        raise ValueError("이 액션을 사용하는 ‘창 안에서’ 사이클을 선택한 뒤 실제 화면을 확인하세요.")

    matches = _matching_windows(binding)
    ambiguous = _ambiguous_window_message(binding, matches, "표시할지")
    if ambiguous:
        raise ValueError(ambiguous)
    if matches:
        hwnd = matches[0]["hwnd"]
        rect = _editor_target_rect(hwnd)
        if rect is not None:
            return hwnd, rect
    raise ValueError("‘창 안에서’에 지정한 대상 창을 화면에 열고 다시 시도하세요.")


def _project_editor_geometry(req):
    if req.hide_markers or (req.window_context is None and req.action_type != "record"):
        return None, req.points, req.shapes

    anchor = _resolve_editor_window(req.window_context) if req.window_context is not None else None
    left, top = anchor[1][:2] if anchor is not None else (0, 0)

    def project(point):
        pair = MacroEngine._saved_coordinate_pair(point)
        if pair is None:
            if anchor is None:
                return point  # An absolute draft can still show its other markers.
            raise ValueError("표시할 입력 좌표나 경로를 읽지 못했습니다. 좌표를 확인하세요.")
        x, y = pair
        return [left + int(x), top + int(y)]

    shapes = None
    if req.shapes is not None:
        shapes = []
        for shape in req.shapes:
            projected = dict(shape)
            if "x" in shape and "y" in shape:
                projected["x"], projected["y"] = project((shape["x"], shape["y"]))
            if isinstance(shape.get("points"), list):
                projected["points"] = [project(point) for point in shape["points"]]
            shapes.append(projected)
    return anchor, [project(point) for point in req.points], shapes


def _editor_map_screen(context, anchor):
    from backend.screen_capture import virtual_screen_rect
    rect = virtual_screen_rect()
    if not rect:
        return None
    x, y, w, h = rect
    if context is not None:
        _, (left, top, _, _) = anchor or _resolve_editor_window(context)
        x, y = x - left, y - top
    return {"x": x, "y": y, "w": w, "h": h}


def _hide_editor_markers():
    global editor_last_hide_markers, editor_interactive, editor_window_anchor
    editor_last_hide_markers = True
    editor_interactive = set()
    editor_window_anchor = None
    _reset_editor_drag()
    if editor_overlay_instance:
        try:
            editor_overlay_instance.set_banner(None)
            editor_overlay_instance.update_points(editor_current_points, editor_last_action_type,
                                                  editor_last_labels, True, editor_last_shapes)
        except Exception as e:
            engine._log_and_notify("실제 화면 확인 표시 정리 실패", e)


def _invalidate_editor_window(message):
    if not _end_editor_screen_check(restore=True):
        _hide_editor_markers()
    broadcast_status(message)


@app.post("/api/editor/start")
def start_editor(req: EditorStartRequest):
    with _RUN_START_LOCK, _EDITOR_STATE_LOCK:
        conflict = _input_owner_conflict(include_editor=False)
        if conflict:
            reason, message = conflict
            return {"status": "error", "reason": reason, "message": message}
        return _start_editor_locked(req)


def _start_editor_locked(req: EditorStartRequest):
    global editor_overlay_instance, editor_mouse_hook_handler, editor_active, editor_current_points
    global editor_last_action_type, editor_last_labels, editor_last_hide_markers
    global editor_window_context, editor_window_anchor, editor_session_id, editor_last_screen_check_id
    global editor_last_shapes, editor_interactive

    try:
        anchor, points, shapes = _project_editor_geometry(req)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    _end_editor_screen_check(restore=True)
    overlay = editor_overlay_instance
    hook = editor_mouse_hook_handler
    try:
        if overlay is None:
            from backend.editor_overlay import EditorOverlay
            overlay = EditorOverlay()
        if not getattr(overlay, "is_running", False):
            raise RuntimeError("editor overlay unavailable")
        overlay.update_points(points, req.action_type, req.labels, req.hide_markers, shapes)

        if hook is None:
            hook = mouse.hook(_editor_mouse_click_handler)
        if hook is None:
            raise RuntimeError("editor mouse hook unavailable")
    except Exception as e:
        if hook is not None:
            try:
                mouse.unhook(hook)
            except Exception:
                pass
        if overlay is not None:
            try:
                overlay.stop()
            except Exception:
                pass
        editor_active = False
        editor_overlay_instance = None
        editor_mouse_hook_handler = None
        editor_current_points = []
        editor_window_context = editor_window_anchor = editor_session_id = None
        editor_last_screen_check_id = None
        _reset_editor_drag()
        engine._log_and_notify("좌표 편집기 시작 실패", e)
        return {"status": "error", "message": "좌표 편집기를 시작하지 못했습니다."}

    editor_overlay_instance = overlay
    editor_mouse_hook_handler = hook
    editor_active = True
    editor_current_points = points
    editor_window_context, editor_window_anchor = req.window_context, anchor
    editor_session_id = req.editor_id
    editor_last_screen_check_id = None
    _reset_editor_drag()
    editor_last_action_type = req.action_type
    editor_last_labels = req.labels
    editor_last_hide_markers = req.hide_markers
    editor_last_shapes = shapes
    editor_interactive = set(req.interactive) if req.interactive is not None else None
    try:
        screen = _editor_map_screen(req.window_context, anchor)
    except Exception:
        screen = None
    return {"status": "started", "screen": screen}

@app.post("/api/editor/update")
def update_editor(req: EditorStartRequest):
    global editor_overlay_instance, editor_current_points, editor_active
    global editor_last_action_type, editor_last_labels, editor_last_hide_markers
    global editor_last_shapes, editor_interactive

    global editor_window_anchor
    with _EDITOR_STATE_LOCK:
        if (not editor_active or req.editor_id != editor_session_id
                or req.window_context != editor_window_context or not _editor_accepts_screen_check(req.check_id)):
            return {"status": "ignored"}
        try:
            anchor, points, shapes = _project_editor_geometry(req)
            if anchor is not None and editor_window_anchor is not None and anchor != editor_window_anchor:
                raise ValueError("대상 창의 위치가 변경됐습니다. 실제 화면 확인을 다시 열어 주세요.")
        except ValueError as exc:
            _invalidate_editor_window(str(exc))
            return {"status": "error", "message": str(exc)}
        editor_window_anchor = anchor
        editor_current_points = points
        editor_last_action_type = req.action_type
        editor_last_labels = req.labels
        editor_last_hide_markers = req.hide_markers
        editor_last_shapes = shapes
        editor_interactive = set(req.interactive) if req.interactive is not None else None
        if editor_last_hide_markers or not _editor_can_pick_point(editor_drag_index):
            _reset_editor_drag()

        if editor_overlay_instance:
            editor_overlay_instance.update_points(points, req.action_type, req.labels, req.hide_markers, shapes)
        _reserve_editor_check(req.check_id)
        return {"status": "updated"}

class EditorScreenCheckRequest(EditorSessionRequest):
    on: bool
    check_id: StrictInt | None = None
    window_context: EditorWindowContext | None = None


@app.post("/api/editor/screen_check")
def editor_screen_check_endpoint(req: EditorScreenCheckRequest):
    """편집 창을 잠시 내리고 실제 화면에서 고른 것의 위치를 확인한다(끄면 되돌린다)."""
    global editor_screen_check, editor_last_screen_check_id, webview_window
    with _EDITOR_STATE_LOCK:
        if (req.editor_id != editor_session_id or req.window_context != editor_window_context
                or not _editor_accepts_screen_check(req.check_id)):
            return {"status": "ignored"}
        if not req.on:
            if req.check_id is not None:
                editor_last_screen_check_id = req.check_id
            return {"status": "ended" if _end_editor_screen_check(restore=True) else "idle"}
        if not editor_active:
            return {"status": "ignored"}
        if editor_window_context is not None and (editor_window_anchor is None or not _editor_window_is_current()):
            _end_editor_screen_check(restore=True, notify_frontend=False)
            return {"status": "error", "message": "창 기준 표시를 준비하지 못했습니다. 대상 창을 확인하세요."}
        if editor_screen_check:
            return {"status": "checking"}
        if webview_window is None:
            webview_window = getattr(sys.modules.get('backend.server'), 'webview_window', None)
        editor_screen_check = True
        _reserve_editor_check(req.check_id)
        if webview_window is None:
            _end_editor_screen_check(restore=False, notify_frontend=False)
            return {"status": "error", "message": "RUNNIVE 편집 창을 찾지 못했습니다."}
        try:
            if editor_overlay_instance:
                editor_overlay_instance.set_banner(EDITOR_SCREEN_CHECK_BANNER)
            _minimize_user_window()
        except Exception as e:
            _end_editor_screen_check(restore=True, notify_frontend=False)
            engine._log_and_notify("실제 화면 확인 시작 실패", e)
            return {"status": "error", "message": "편집 창을 내리지 못했습니다. 다시 시도하세요."}
        return {"status": "checking"}


def _end_editor_screen_check(restore=True, *, notify_frontend=True):
    """확인 모드를 끝낸다: 화면 위 표시를 거두고 편집 창을 되살린다."""
    global editor_screen_check, editor_screen_check_id
    with _EDITOR_STATE_LOCK:
        was_minimized = editor_screen_check
        if not was_minimized and editor_screen_check_id is None:
            return False
        editor_screen_check = False
        check_id, editor_screen_check_id = editor_screen_check_id, None
        _hide_editor_markers()
        if restore and was_minimized:
            _restore_user_window("실제 화면 확인 후 편집 창 복원")
        if notify_frontend:
            context = {}
            if editor_session_id is not None:
                context["editor_id"] = editor_session_id
            if check_id is not None:
                context["check_id"] = check_id
            broadcast_ui_command("editor_screen_check_ended", **context)
        return True


@app.post("/api/editor/stop")
def stop_editor(req: EditorSessionRequest | None = None):
    with _RUN_START_LOCK:
        editor_id = req.editor_id if req is not None else None
        if editor_id != editor_session_id:
            return {"status": "ignored"}
        return _stop_editor_locked(restore_window=True)


def _stop_editor_locked(*, restore_window=False):
    global editor_overlay_instance, editor_mouse_hook_handler, editor_active, editor_current_points
    global editor_last_shapes, editor_interactive, editor_screen_check
    global editor_window_context, editor_window_anchor, editor_session_id
    global editor_screen_check_id, editor_last_screen_check_id
    with _EDITOR_STATE_LOCK:
        restore = restore_window and editor_screen_check
        editor_active = False
        editor_current_points = []
        editor_window_context = editor_window_anchor = editor_session_id = None
        editor_screen_check_id = editor_last_screen_check_id = None
        _reset_editor_drag()
        editor_last_shapes = None
        editor_interactive = None
        editor_screen_check = False
        overlay, editor_overlay_instance = editor_overlay_instance, None
        hook, editor_mouse_hook_handler = editor_mouse_hook_handler, None

    if overlay:
        try:
            overlay.stop()
        except Exception as e:
            engine._log_and_notify("좌표 편집기 오버레이 종료 실패", e)

    if hook:
        try:
            mouse.unhook(hook)
        except Exception as e:
            engine._log_and_notify("좌표 편집기 마우스 훅 해제 실패", e)

    if restore:
        _restore_user_window("실제 화면 확인 후 편집 창 복원")
    return {"status": "stopped"}
