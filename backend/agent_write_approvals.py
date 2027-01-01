# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✍️ AI가 저장된 매크로를 만들거나 고칠 때 사람이 먼저 보는 장치(직접 승인 모드).

⚙️ 설정 → AI 연결의 'AI가 매크로를 저장·수정할 때'에서 고른다(app_settings의 agent_write_mode):

- **approve(직접 승인, 기본)**: AI의 저장·덮어쓰기·고치기·복구 적용·브라우저 기록 저장은 파일을 바로 쓰지 않는다.
  바뀔 결과를 미리 만들어 이 대기열에 두고, 사람이 Ornel 화면에서 무엇이 바뀌는지(특히 새로 생기는 명령·프로그램 실행·
  파일 지우기·웹 스크립트·원격 알림)를 보고 [저장 허락]을 눌러야 **그 요청 그대로** 쓴다.
- **auto(오토)**: 예전처럼 바로 쓴다(덮어쓰기 전 🕘 버전은 그대로 남는다).

왜 필요한가(개선_계획_4차.md A1): AI가 실패 화면이나 웹 페이지의 글을 지시로 잘못 읽고 매크로에 명령 단계를 넣으면,
다음 날 사람이 ▶를 누를 때 아무 확인 없이 돌았다. AI 실행 허락은 AI가 돌릴 때만 묻기 때문이다.

지키는 것
---------
- **허락은 앱 창에서만.** 답하는 경로는 `/api/settings/*`(앱 창 표식 필요)에 있고, AI가 쓰는 `/api/agent/*`에는 없다.
  AI가 자기 요청을 스스로 허락할 수 없다.
- 대기열은 **메모리에만** 둔다(앱을 끄면 사라진다 - AI가 다시 요청하면 된다). 오래 둔 요청(30분)은 버린다.
- 줄이 꽉 차면 **새 요청을 거절**한다(사람이 보고 있는 요청이 바뀌면 안 된다 - agent_run_approvals와 같은 원칙).
- 결과는 요청한 연결만 본다.
- 허락할 때 파일이 그사이 바뀌었으면(지문이 다르면) 쓰지 않고 '실패'로 남긴다 - 사람이 본 것과 다른 것을 쓰지 않는다.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from .agent_run_approvals import summarize_macro

MODES = ("approve", "auto")
DEFAULT_MODE = "approve"

KIND_LABELS = {
    "create": "새로 만들기",
    "overwrite": "덮어쓰기",
    "patch": "수정",
    "recipe": "복구 방법 적용",
    "trace": "브라우저 기록을 매크로로 저장",
    "condition": "조건 추가",
    "recording": "녹화를 매크로에 저장",
    "safety": "안전 설정 낮추기",
}

# 허락 창 제목·상태 줄(한국어 조사 때문에 '라벨 + 하려고'로 잇지 않고 문장으로 둔다).
KIND_TITLES = {
    "create": "AI가 새 매크로를 저장하려고 합니다",
    "overwrite": "AI가 매크로 전체를 덮어쓰려고 합니다",
    "patch": "AI가 매크로를 수정하려고 합니다",
    "recipe": "AI가 복구 방법으로 매크로를 수정하려고 합니다",
    "trace": "AI가 브라우저 기록을 매크로로 저장하려고 합니다",
    "condition": "AI가 매크로에 조건을 추가하려고 합니다",
    "recording": "AI가 녹화한 동작을 매크로에 저장하려고 합니다",
    "safety": "AI가 매크로의 안전 설정을 낮추려고 합니다",
}

# summarize_macro의 칸 중 "되돌리기 어렵거나 PC 밖으로 나가는 것" - 허락 창에서 새로 생긴 것을 따로 보여 준다.
RISK_FIELDS = {
    "commands": "🖥 명령 실행",
    "launch_paths": "▶️ 프로그램 실행",
    "file_ops": "📁 파일 변경",
    "scripts": "⚠ 웹페이지 안 스크립트",
    "notifications": "📤 PC 밖으로 알림",
    "kills": "⚠ 프로그램 강제 종료",
    "credentials": "🔐 저장한 보안 키 사용",
    "browser_steps": "🌐 웹페이지 동작",
}


def normalize_mode(value: Any) -> str:
    return value if value in MODES else DEFAULT_MODE


def new_risks(before: Optional[Dict[str, Any]], after: Dict[str, Any]) -> Dict[str, List[str]]:
    """바뀐 뒤에 **새로 생긴** 위험 단계만. 처음 만드는 매크로면 전부가 새것이다.
    잘리지 않은 목록(summarize_macro)끼리 비교한다 - 잘린 목록이면 뒤쪽에 넣은 단계가 새것으로 잡히지 않는다."""
    out: Dict[str, List[str]] = {}
    for field in RISK_FIELDS:
        old = set((before or {}).get(field) or [])
        added = [item for item in (after.get(field) or []) if item not in old]
        if added:
            out[field] = added
    return out


def build_summary(kind: str, review: Dict[str, Any]) -> Dict[str, Any]:
    """허락 창에 보일 것: 무엇을(파일·방식), 무엇이 바뀌나(추가·삭제·바뀜), 새로 생기는 위험 단계, 바뀐 뒤 모습."""
    base = review.get("base")
    after = review.get("after") or {}
    before_summary = summarize_macro(base) if isinstance(base, dict) else None
    after_summary = summarize_macro(after)
    if kind == "create" and review.get("exists"):
        kind = "overwrite"
    return {
        "kind": kind,
        "kind_label": KIND_LABELS.get(kind, kind),
        "title": KIND_TITLES.get(kind, "AI가 매크로를 저장하려고 합니다"),
        "workflow": review.get("id") or "",
        "exists": bool(review.get("exists")),
        "diff": review.get("diff"),
        "after": after_summary,
        "new_risks": new_risks(before_summary, after_summary),
        "risk_labels": RISK_FIELDS,
    }


class WriteApprovalError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class AgentWriteApprovalStore:
    MAX_PENDING = 5
    REQUEST_TTL_SECONDS = 30 * 60
    KEEP_DONE = 50

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._lock = threading.Lock()
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._performers: Dict[str, Callable[[], Dict[str, Any]]] = {}
        # ✅ 허락 전에 한 번 돌려 볼 대상(저장될 모습 그대로의 매크로 데이터·동작 지문·결과 조건). 화면·AI로 나가지 않는다.
        self._trial_targets: Dict[str, Dict[str, Any]] = {}
        self._done: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def _public(entry: Dict[str, Any]) -> Dict[str, Any]:
        return copy.deepcopy({k: v for k, v in entry.items() if not k.startswith("_")})

    @staticmethod
    def _trial_running(entry: Dict[str, Any]) -> bool:
        return (entry.get("trial") or {}).get("state") == "running"

    def _trim_unlocked(self):
        # 30분은 마지막으로 무언가 한 때부터 센다 - 시험 실행이 길었다고 결과를 보기도 전에 사라지면 안 된다.
        # 시험 실행 중에는 사라지지 않는다.
        now = self.clock()
        for rid in [rid for rid, r in self._pending.items()
                    if not self._trial_running(r)
                    and now - r.get("last_activity_at", r["created_at"]) > self.REQUEST_TTL_SECONDS]:
            entry = self._pending.pop(rid)
            self._performers.pop(rid, None)
            self._trial_targets.pop(rid, None)
            entry.update(status="expired", answered_at=now,
                         message="30분 동안 승인하지 않아 요청이 사라졌습니다. 필요하면 다시 요청하세요.")
            self._done[rid] = entry
        while len(self._done) > self.KEEP_DONE:
            self._done.pop(next(iter(self._done)))

    def request(self, *, kind: str, workflow: str, connection: str, summary: Dict[str, Any],
                perform: Callable[[], Dict[str, Any]],
                trial_target: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """trial_target: 허락 전에 사람이 한 번 돌려 볼 수 있게 둘 것({"data", "fingerprint", "success_conditions"}).
        없으면 허락 창에 돌려 보기 버튼이 나오지 않는다."""
        with self._lock:
            self._trim_unlocked()
            if len(self._pending) >= self.MAX_PENDING:
                raise WriteApprovalError(
                    "write_approval_queue_full",
                    f"사용자 승인 대기 중인 저장 요청이 이미 {self.MAX_PENDING}개입니다. "
                    "사용자가 먼저 처리한 뒤에 다시 요청하세요.", 429)
            rid = str(uuid.uuid4())
            now = self.clock()
            entry = {
                "request_id": rid, "kind": kind, "workflow": workflow, "connection": connection,
                "summary": summary, "status": "pending", "created_at": now, "last_activity_at": now,
                "trial_available": trial_target is not None, "trial": None,
            }
            self._pending[rid] = entry
            self._performers[rid] = perform
            if trial_target is not None:
                self._trial_targets[rid] = copy.deepcopy(trial_target)
            return self._public(entry)

    # ---------------------------------------------------------------- ✅ 허락 전 시험 실행
    def trial_target(self, request_id: str) -> Dict[str, Any]:
        """돌려 볼 대상. **앱 창에서만** 부른다(server.py가 확인한다). 시험 중이거나 대상이 없으면 거절한다."""
        with self._lock:
            self._trim_unlocked()
            entry = self._pending.get(request_id)
            if entry is None:
                raise WriteApprovalError("write_request_not_found", "승인 대기 중인 저장 요청이 없습니다.", 404)
            if self._trial_running(entry):
                raise WriteApprovalError("trial_running", "이미 시험 실행 중입니다. 끝날 때까지 기다려 주세요.", 409)
            target = self._trial_targets.get(request_id)
            if target is None:
                raise WriteApprovalError("trial_unavailable", "이 저장 요청은 미리 실행해 볼 수 없습니다.", 409)
            return copy.deepcopy(target)

    def start_trial(self, request_id: str, run_id: str) -> Dict[str, Any]:
        with self._lock:
            entry = self._pending.get(request_id)
            if entry is None:
                raise WriteApprovalError("write_request_not_found", "승인 대기 중인 저장 요청이 없습니다.", 404)
            now = self.clock()
            entry["trial"] = {"state": "running", "run_id": str(run_id), "started_at": now}
            entry["last_activity_at"] = now
            return self._public(entry)

    def finish_trial(self, run_id: str, result: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """시험 실행이 끝났다 - 그 요청에 결과를 붙인다. 요청이 이미 답해졌거나 사라졌으면 None."""
        with self._lock:
            for entry in self._pending.values():
                trial = entry.get("trial") or {}
                if trial.get("state") == "running" and trial.get("run_id") == str(run_id):
                    now = self.clock()
                    entry["trial"] = dict(result, state="done", run_id=str(run_id),
                                          started_at=trial.get("started_at"), finished_at=now)
                    entry["last_activity_at"] = now
                    return self._public(entry)
        return None

    def pending(self) -> Optional[Dict[str, Any]]:
        """가장 오래 기다린 요청 하나(사람이 보는 순서)."""
        with self._lock:
            self._trim_unlocked()
            if not self._pending:
                return None
            rid = min(self._pending, key=lambda r: self._pending[r]["created_at"])
            return self._public(self._pending[rid])

    def pending_count(self) -> int:
        with self._lock:
            self._trim_unlocked()
            return len(self._pending)

    def answer(self, request_id: str, approved: bool) -> Dict[str, Any]:
        """사람의 답. **앱 창에서만 불러야 한다**(server.py의 `/api/settings/*` 경로가 확인한다).
        허락이면 AI가 보낸 그 요청 그대로 쓴다 - 쓰는 동안 실패하면(그사이 파일이 바뀜 등) 쓰지 않고 '실패'로 남긴다."""
        with self._lock:
            self._trim_unlocked()
            waiting = self._pending.get(request_id)
            if waiting is not None and self._trial_running(waiting):
                # 돌려 보는 중에 저장하면 사람이 결과를 보기 전에 답한 셈이 된다.
                raise WriteApprovalError(
                    "trial_running", "시험 실행이 끝난 뒤에 답해 주세요(F10으로 정지할 수 있습니다).", 409)
            entry = self._pending.pop(request_id, None)
            perform = self._performers.pop(request_id, None)
            self._trial_targets.pop(request_id, None)
        if entry is None:
            raise WriteApprovalError("write_request_not_found", "승인 대기 중인 저장 요청이 없습니다.", 404)
        entry["answered_at"] = self.clock()
        if not approved:
            entry.update(status="denied", message="사용자가 저장을 거절했습니다. 변경된 내용이 없습니다.")
        else:
            try:
                result = perform() if perform else {}
            except Exception as exc:  # 그사이 파일이 바뀜, 검사 실패 등 - 쓰지 않았다
                entry.update(status="failed", error={
                    "code": getattr(exc, "code", "write_failed"),
                    "message": getattr(exc, "message", None) or str(exc),
                }, message="승인했지만 저장하지 못했습니다(아무것도 변경되지 않았습니다).")
            else:
                entry.update(status="applied", result=result, message="사용자가 승인해 저장했습니다.")
        with self._lock:
            self._done[request_id] = entry
            self._trim_unlocked()
        return self._public(entry)

    def status(self, request_id: str, connection: Optional[str] = None) -> Dict[str, Any]:
        """AI가 결과를 묻는다. 남의 연결이 만든 요청은 없는 것처럼 답한다."""
        with self._lock:
            self._trim_unlocked()
            entry = self._pending.get(request_id) or self._done.get(request_id)
            if entry is None or (connection is not None and connection != "local"
                                 and entry.get("connection") != connection):
                raise WriteApprovalError("write_request_not_found", "해당 저장 요청이 없습니다.", 404)
            return self._public(entry)
