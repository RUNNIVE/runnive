# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실패한 매크로를 연결된 AI가 분석하고 고치는 흐름.

**Ornel 안에 AI를 넣지 않는다.** 여기 있는 것은 이미 MCP로 붙어 있는 외부 에이전트
(Claude, Codex)가 일할 수 있게 자료를 내주고, 그 결과를 사람이 확인할 때까지
붙잡아두는 그릇뿐이다.

실패 하나가 고쳐지는 길:

    실패 발생 → 실패 분석 패키지 저장(failure_package.py, 이미 있음)
             → 에이전트가 find_failures 로 발견
             → get_failure_context 로 필요한 만큼만 읽음
             → propose_repair 로 **수정안을 제출**   ← 아직 적용 아님
             → 사람이 [리허설] [적용] [취소]
             → 적용하면 버전이 먼저 남고(workflow_versions.py) 그다음 패치
             → 결과를 failure.json 과 사람용 HTML 에 되돌려 적음

두 가지를 특히 조심한다.

**적용은 사람만 누른다.** 에이전트가 낸 수정안을 에이전트가 승인할 수 있으면
승인 절차가 아니다. 그래서 답하는 경로는 `/api/settings/*`(데스크톱 창 전용)에
두고, 여기서는 대기열만 관리한다.

**취소한 수정안이 '해결됨'으로 보이면 안 된다.** 실패를 다시 열었을 때 "AI가
고쳤음"이라고 적혀 있는데 실제로는 적용되지 않았다면, 그건 없는 것보다 나쁘다.
그래서 상태를 제안/리허설함/적용됨/취소됨/복원됨으로 나눠 적는다.
"""

import json
import math
import os
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Callable, Dict, List, Optional

# 사람이 답을 안 한 채 쌓이기만 하면, 나중에 돌아와서 무엇에 답하는지도 모르고 누른다.
MAX_PENDING = 5
PROPOSAL_TTL_SECONDS = 1800.0

# 수정안의 글자 칸 길이 상한. **이 칸들은 사람이 읽고 판단하라고 있는 자리다.**
# 제한이 없으면 30만 자짜리 "왜 고치는지"가 수리 창에 그대로 들어가고(실측), 그러면
# 사용자는 무엇을 승인하는지 읽을 수 없다 - 승인 창이 형식적인 절차가 되는 바로 그 길이다.
# 게다가 이 값들은 사용자의 실패 분석 파일과 사람용 HTML에도 그대로 적힌다(실측 2.6MB).
MAX_REASON_CHARS = 2000
MAX_FIELD_CHARS = 500          # target / before / after
MAX_PATCH_CHARS = 100_000      # 매크로 스크립트 한 편보다 넉넉하다

# 한 실패의 수리 이력 줄 수. 제안-취소를 되풀이하면 failure.json이 계속 커진다.
MAX_HISTORY = 50

# AI에게 한 번에 넘기는 실행 단계 수. 전체 로그를 통째로 보내면 읽는 쪽도 못 읽고
# 토큰만 태운다. 부족하면 에이전트가 detail="full"로 더 달라고 할 수 있다.
BRIEF_STEPS = 8

STATES = ("proposed", "rehearsed", "applied", "cancelled", "reverted")


class RepairError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def _macro_stem(name: str) -> str:
    """'메일'과 '메일.ams'는 같은 매크로다. 실패 기록에는 확장자 없는 이름이 남는다."""
    stem, ext = os.path.splitext(str(name or "").strip())
    return (stem if ext.lower() in (".ams", ".json") else str(name or "").strip()).casefold()


class RepairStore:
    """제출된 수정안(메모리) + 실패별 수리 이력(실패 패키지 안 파일).

    수정안을 파일로 남기지 않는 이유: 사람이 답하기 전까지만 의미가 있고, 앱을 껐다
    켜면 화면 상태도 사라져 있어서 되살려봐야 맥락이 없다. 반대로 **결과는 반드시
    파일로** 남는다 - 그건 며칠 뒤에 "이 실패 그때 어떻게 됐지"의 답이 된다.
    """

    def __init__(self, failures_root: str):
        self.failures_root = os.path.abspath(failures_root)
        self._lock = threading.RLock()
        self._pending: Dict[str, Dict[str, Any]] = {}

    # ── 실패 찾아보기 (에이전트가 읽는 쪽) ────────────────────────────────
    def _package_dirs(self) -> List[str]:
        return [folder for folder, _payload in self._packages_sorted()]

    def _packages_sorted(self) -> List[Any]:
        """(폴더, 읽어둔 내용)을 최근 실패부터. **읽은 것을 같이 돌려준다** - 예전에는
        정렬하느라 읽고 버린 뒤 부르는 쪽에서 똑같은 파일을 다시 읽어서, 실패 20개면
        디스크를 40번 읽었다(실측: 1개짜리 목록에 2번)."""
        try:
            names = os.listdir(self.failures_root)
        except OSError:
            return []
        dirs = [os.path.join(self.failures_root, n) for n in names]
        dirs = [d for d in dirs if os.path.isfile(os.path.join(d, "failure.json"))]
        dated = []
        for folder in dirs:
            try:
                modified_at = os.path.getmtime(folder)
            except OSError:
                # Retention cleanup can remove one package after listdir.
                continue
            occurred_at = modified_at
            payload = self._read_package(folder)
            failure = payload.get("failure") if isinstance(payload, dict) else None
            raw_at = failure.get("at") if isinstance(failure, dict) else None
            if isinstance(raw_at, (int, float)) and not isinstance(raw_at, bool):
                numeric_at = float(raw_at)
                if math.isfinite(numeric_at):
                    occurred_at = numeric_at
            # failure.at is the incident time. Directory mtime changes again whenever an old
            # package receives a repair record, so it is only a fallback/tie-breaker here.
            dated.append((occurred_at, modified_at, folder, payload))
        dated.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        return [(folder, payload) for _occurred, _modified, folder, payload in dated]

    def _read_package(self, folder: str) -> Optional[Dict[str, Any]]:
        try:
            with open(os.path.join(folder, "failure.json"), "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        payload["_folder"] = folder
        payload["failure_id"] = os.path.basename(folder)
        return payload

    def list_failures(self, limit: int = 10) -> List[Dict[str, Any]]:
        """최근 실패 요약. **여기서는 스크린샷도 전체 로그도 안 준다.**
        에이전트가 어느 실패를 볼지 고르는 데 필요한 만큼만 준다."""
        out = []
        for _folder, payload in self._packages_sorted()[:max(1, min(int(limit or 10), 50))]:
            if not payload:
                continue
            failure = payload.get("failure")
            if not isinstance(failure, dict):
                failure = {}
            out.append({
                "failure_id": payload["failure_id"],
                "at": failure.get("at"),
                "macro": failure.get("macro_name") or "",
                "kind": failure.get("kind") or "",
                "action": failure.get("action_name") or "",
                "why": failure.get("why") or "",
                "outcome": failure.get("outcome") or "",
                "repair_state": self._latest_state(payload),
            })
        return out

    @staticmethod
    def _latest_state(payload: Dict[str, Any]) -> str:
        history = payload.get("repairs") or []
        for entry in reversed(history if isinstance(history, list) else []):
            if isinstance(entry, dict):
                return str(entry.get("state") or "none")
        return "none"

    @staticmethod
    def _safe_package_path(folder: str, value: Any) -> Optional[str]:
        """Resolve only files that remain inside their failure package directory."""
        text = str(value or "").strip()
        if not text:
            return None
        root = os.path.abspath(folder)
        candidate = os.path.abspath(os.path.join(root, text))
        try:
            if os.path.commonpath((root, candidate)) != root:
                return None
        except ValueError:
            # Different Windows drives have no common path.
            return None
        return candidate

    def context_for(self, failure_id: str, detail: str = "brief") -> Dict[str, Any]:
        """수리에 필요한 자료. detail="brief"가 기본이다.

        전체 매크로와 전체 로그를 무조건 넘기지 않는다. 실패한 액션과 그 앞뒤,
        진단 수치, 대상 이미지 파일 경로만 준다. 부족하면 에이전트가 detail="full"로
        다시 부르거나 get_workflow_source로 필요한 부분만 더 읽으면 된다."""
        payload = self._find(failure_id)
        failure = payload.get("failure")
        failure = failure if isinstance(failure, dict) else {}
        steps = payload.get("recent_steps")
        steps = steps if isinstance(steps, list) else []
        files = payload.get("files")
        files = files if isinstance(files, dict) else {}
        repairs = payload.get("repairs")
        repairs = repairs if isinstance(repairs, list) else []
        environment = payload.get("environment")
        environment = environment if isinstance(environment, dict) else {}
        folder = payload["_folder"]

        context: Dict[str, Any] = {
            "failure_id": payload["failure_id"],
            "failure": failure,
            "environment": environment,
            "repairs": repairs,
            "files": {
                # 경로만 준다. 스크린샷을 통째로 실어 보내면 그 한 번에 토큰이 다 나간다 -
                # 필요하면 에이전트가 이 경로를 직접 읽으면 된다.
                key: self._safe_package_path(folder, value)
                for key, value in (("screenshot", files.get("screenshot")),)
            },
            "target_images": [
                path for path in (
                    self._safe_package_path(folder, name)
                    for name in (files.get("targets") or [])
                ) if path is not None
            ],
            "folder": folder,
        }
        if detail == "full":
            context["recent_steps"] = steps
            macro_summary = payload.get("macro_summary")
            context["macro_summary"] = macro_summary if isinstance(macro_summary, dict) else {}
        else:
            context["recent_steps"] = steps[-BRIEF_STEPS:]
            context["steps_omitted"] = max(0, len(steps) - BRIEF_STEPS)
        return context

    def _find(self, failure_id: str) -> Dict[str, Any]:
        raw_id = str(failure_id or "")
        safe_id = os.path.basename(raw_id)
        if not safe_id or safe_id in {".", ".."} or safe_id != raw_id:
            raise RepairError("failure_not_found",
                              f"실패 기록을 찾을 수 없습니다: {failure_id}", 404)
        folder = os.path.abspath(os.path.join(self.failures_root, safe_id))
        try:
            inside_root = (
                folder != self.failures_root
                and os.path.commonpath((self.failures_root, folder)) == self.failures_root
            )
        except ValueError:
            inside_root = False
        if not inside_root:
            raise RepairError("failure_not_found",
                              f"실패 기록을 찾을 수 없습니다: {failure_id}", 404)
        payload = self._read_package(folder) if os.path.isdir(folder) else None
        if payload is None:
            raise RepairError("failure_not_found",
                              f"실패 기록을 찾을 수 없습니다: {failure_id}", 404)
        return payload

    # ── 수정안 (에이전트가 제출, 사람이 답함) ──────────────────────────────
    def propose(self, failure_id: str, *, workflow_id: str, patch: str, reason: str,
                expected_fingerprint: str, mode: str = "offline", target: str = "",
                before: str = "", after: str = "", connection: str = "",
                macro_exists: Callable[[str], bool] = lambda _name: True) -> Dict[str, Any]:
        """수정안을 대기열에 올린다. **적용하지 않는다.**

        macro_exists(이름): 그 매크로 파일이 아직 있나. 실패한 매크로와 다른 매크로의 수정안은 거절한다 - 적용하면 안 고친
        실패가 '수정됨'으로 기록된다. 단 실패한 매크로 파일이 없으면(이름을 바꿨다) 받고, 승인 창이 두 이름을 모두 보인다."""
        failure = self._find(failure_id).get("failure")      # 없는 실패에 대한 수정안은 받지 않는다
        failed_macro = str((failure if isinstance(failure, dict) else {}).get("macro_name") or "").strip()
        resolved_workflow_id = str(workflow_id or "").strip()
        if not resolved_workflow_id:
            raise RepairError("workflow_required", "수정할 매크로를 지정해야 합니다.")
        other_macro = bool(failed_macro) and _macro_stem(failed_macro) != _macro_stem(resolved_workflow_id)
        if other_macro and macro_exists(failed_macro):
            raise RepairError("wrong_workflow", f"이 실패는 매크로 '{failed_macro}'에서 발생했습니다. "
                                                f"'{resolved_workflow_id}'이(가) 아니라 그 매크로의 수정안을 제출하세요.", 409)
        resolved_fingerprint = str(expected_fingerprint or "").strip()
        if not resolved_fingerprint:
            raise RepairError(
                "fingerprint_required", "수정안을 만들 때 읽은 매크로 지문이 필요합니다.")
        if not str(patch or "").strip():
            raise RepairError("empty_patch", "수정안 내용이 비어 있습니다.")
        if not str(reason or "").strip():
            raise RepairError("reason_required",
                              "무엇을 왜 수정하는지 입력해야 사용자가 판단할 수 있습니다.")
        for 칸이름, 값, 상한 in (("patch", patch, MAX_PATCH_CHARS),
                                ("reason", reason, MAX_REASON_CHARS),
                                ("target", target, MAX_FIELD_CHARS),
                                ("before", before, MAX_FIELD_CHARS),
                                ("after", after, MAX_FIELD_CHARS)):
            길이 = len(str(값 or ""))
            if 길이 > 상한:
                # **자르지 않고 거절한다.** 조용히 자르면 사람은 잘린 줄 모르고 앞부분만
                # 읽고 승인하게 되는데, 그건 안 보여주는 것보다 나쁘다.
                raise RepairError(
                    "field_too_long",
                    f"{칸이름}이(가) 너무 깁니다({길이:,}자, 한도 {상한:,}자). "
                    f"사용자가 읽고 판단할 수 있는 길이로 줄여서 다시 제출하세요.")
        with self._lock:
            self._expire_unlocked()
            if len(self._pending) >= MAX_PENDING:
                raise RepairError("too_many_pending",
                                  "사용자가 답하지 않은 수정안이 이미 많습니다.", 429)
            proposal = {
                "proposal_id": uuid.uuid4().hex,
                "failure_id": failure_id,
                "workflow_id": resolved_workflow_id,
                "failed_macro": failed_macro if other_macro else "",     # 다를 때만 - 승인 창이 둘 다 보인다
                "expected_fingerprint": resolved_fingerprint,
                "patch": patch,
                "reason": reason,
                # offline = 저장된 자료만 보고 판단 / screen = 실제 화면을 보며 판단
                "mode": "screen" if mode == "screen" else "offline",
                "target": target,
                "before": before,
                "after": after,
                "connection": connection or "",
                "state": "proposed",
                "created_at": time.time(),
                "rehearsal": None,
            }
            self._pending[proposal["proposal_id"]] = proposal
            return self._public(proposal)

    def pending(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            self._expire_unlocked()
            if not self._pending:
                return None
            oldest = min(self._pending.values(), key=lambda p: p["created_at"])
            return self._public(oldest)

    def pending_count(self) -> int:
        with self._lock:
            self._expire_unlocked()
            return len(self._pending)

    def get(self, proposal_id: str) -> Dict[str, Any]:
        with self._lock:
            self._expire_unlocked()
            proposal = self._pending.get(str(proposal_id))
            if proposal is None:
                raise RepairError("proposal_not_found",
                                  "수정안을 찾을 수 없습니다. 시간이 지나 사라졌을 수 있습니다.", 404)
            return dict(proposal)

    @contextmanager
    def answering(self, proposal_id: str):
        """Serialize the complete response to one proposal, including its workflow write."""
        with self._lock:
            self._expire_unlocked()
            proposal = self._pending.get(str(proposal_id))
            if proposal is None:
                raise RepairError(
                    "proposal_not_found",
                    "수정안을 찾을 수 없습니다. 이미 처리됐거나 시간이 지나 사라졌을 수 있습니다.",
                    404,
                )
            yield dict(proposal)

    def note_rehearsal(self, proposal_id: str, result: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            proposal = self._pending.get(str(proposal_id))
            if proposal is None:
                raise RepairError("proposal_not_found", "수정안을 찾을 수 없습니다.", 404)
            proposal["rehearsal"] = result
            proposal["state"] = "rehearsed"
            return self._public(proposal)

    def close(self, proposal_id: str, state: str) -> Dict[str, Any]:
        """수정안을 대기열에서 내린다. 결과는 실패 패키지에 남는다."""
        if state not in STATES:
            raise RepairError("invalid_state", f"알 수 없는 상태입니다: {state}")
        with self._lock:
            proposal = self._pending.pop(str(proposal_id), None)
            if proposal is None:
                raise RepairError("proposal_not_found", "수정안을 찾을 수 없습니다.", 404)
            proposal["state"] = state
            return proposal

    def _expire_unlocked(self):
        now = time.time()
        for key, proposal in list(self._pending.items()):
            if now - proposal["created_at"] > PROPOSAL_TTL_SECONDS:
                # 시간이 지났다고 **적용되지 않는다.** 조용히 사라질 뿐이다.
                del self._pending[key]

    @staticmethod
    def _public(proposal: Dict[str, Any]) -> Dict[str, Any]:
        return dict(proposal)

    # ── 결과를 실패 패키지에 되돌려 적기 ──────────────────────────────────
    def record(self, failure_id: str, entry: Dict[str, Any]) -> Dict[str, Any]:
        """수리 이력 한 줄을 그 실패의 failure.json에 덧붙인다.

        별도의 수리 이력 시스템을 만들지 않는다 - 이 기록이 살아야 할 곳은
        그 실패 옆이다. 며칠 뒤에 폴더를 열면 무슨 일이 있었는지 거기 다 있어야 한다."""
        with self._lock:
            return self._record_unlocked(failure_id, entry)

    def _record_unlocked(self, failure_id: str, entry: Dict[str, Any]) -> Dict[str, Any]:
        payload = self._find(failure_id)
        folder = payload.pop("_folder")
        payload.pop("failure_id", None)
        history = payload.get("repairs")
        if not isinstance(history, list):
            history = []
        record = {
            "at": time.time(),
            "agent": entry.get("agent") or "AI",
            "mode": entry.get("mode") or "offline",
            "state": entry.get("state") or "proposed",
            "reason": entry.get("reason") or "",
            "target": entry.get("target") or "",
            "before": entry.get("before") or "",
            "after": entry.get("after") or "",
            "rehearsal": entry.get("rehearsal"),
            "workflow_id": entry.get("workflow_id") or "",
            "version_id": entry.get("version_id") or "",
        }
        history.append(record)
        # 제안-취소를 되풀이하면 이 파일이 계속 커진다. 최근 것이 답에 가까우므로
        # 오래된 줄부터 버린다(실패 패키지 자체도 20개까지만 남는 것과 같은 이유).
        payload["repairs"] = history[-MAX_HISTORY:]
        # failure.json과 사람용 보고서는 같은 원본에서 만들어야 한다. JSON만 갱신하면
        # 사용자가 폴더에서 HTML을 열었을 때 적용·취소·복원 이력이 보이지 않는다.
        from . import failure_package
        report = failure_package._render_report(payload)
        _atomic_write(os.path.join(folder, "failure.json"),
                      json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n")
        _atomic_write(failure_package.report_path(folder), report)   # 🌐 만들 때 언어의 이름 그대로
        return record

    def history(self, failure_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            history = self._find(failure_id).get("repairs")
            return history if isinstance(history, list) else []


def _atomic_write(path: str, text: str):
    import tempfile
    folder = os.path.dirname(path) or "."
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=folder, prefix="_repair_", suffix=".tmp", delete=False)
    try:
        with handle:
            handle.write(text)
            # 디스크에 실제로 밀어 넣은 뒤에 바꿔치기한다. 안 그러면 전원이 끊겼을 때
            # 빈 파일이 멀쩡한 실패 기록을 덮어쓴 채로 남는다 - 이 파일은 며칠 뒤에
            # "그 실패 그때 어떻게 됐지"의 유일한 답이다.
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(handle.name, path)
    except Exception:
        try:
            os.remove(handle.name)
        except OSError:
            pass
        raise
