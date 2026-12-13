# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✅ 실제로 돌려서 결과까지 확인했는지 - 매크로 버전마다 남기는 확인 기록(저장 전 실제 확인 1단계).

설계: docs/superpowers/specs/2026-10-25-ornel-verify-before-save-design.md

- **동작 지문에 붙인다.** 파일 지문(바이트의 sha256)은 주석·줄바꿈만 바꿔도 달라져서 확인 기록이 쓸데없이
  사라진다. 동작 지문은 읽어 들인 매크로 데이터를 정렬된 JSON으로 만든 것의 sha256이다 - 하는 일이 같으면 같다.
  실행기(agent_runtime)와 저장소(agent_workflows)는 같은 파서로 읽으므로 같은 파일이면 같은 값이 나온다.
- **"확인됨"은 실제 실행 + 결과 조건 통과(succeeded)뿐이다.** 결과 조건 없이 끝까지 돈 것은 "끝까지만",
  리허설과 사람이 세운 실행은 남기지 않는다.
- **입력값 내용은 남기지 않는다**(이름만). 실패 이유는 실패 패키지가 맡는다.
- 쓸 때만 파일이 생긴다. 쓰기는 복구 방법 저장소와 같은 방식(임시 파일 → fsync → 바꿔치기).
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Iterable, List, Optional

# 실행 상태 → 확인 상태. 여기 없는 상태(stopped 등)는 기록하지 않는다 - 사람이 세운 실행은 매크로의 성적이 아니다.
STATUS_TO_STATE = {
    "succeeded": "verified",
    "verification_failed": "failed",
    "failed": "failed",
    "completed": "completed_only",
    # 결과 조건은 있었지만 확인하는 도중 오류가 났다 - 성공인지 모른다.
    "completed_unverified": "completed_only",
}

STATE_LABELS = {
    "verified": "확인됨",
    "failed": "최근 실패",
    "completed_only": "끝까지만",
    "unverified": "확인 전",
}

KINDS = ("ai_live", "trial")


def behavior_fingerprint(data: Any) -> str:
    """매크로가 하는 일의 지문. 같은 동작이면 주석·줄바꿈·저장 형식이 달라도 같다."""
    blob = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
    return "b:" + hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()


class WorkflowVerificationError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class WorkflowVerificationStore:
    MAX_PER_FINGERPRINT = 5
    MAX_FINGERPRINTS = 10
    MAX_WORKFLOWS = 300

    def __init__(self, path: str, *, clock=time.time):
        self.path = os.path.abspath(path)
        self.clock = clock
        self._lock = threading.RLock()

    # ---------------------------------------------------------------- 파일
    def _load_unlocked(self) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            raise WorkflowVerificationError(
                "verification_store_read_failed", f"확인 기록을 읽을 수 없습니다: {exc}") from exc
        workflows = payload.get("workflows") if isinstance(payload, dict) else None
        if not isinstance(workflows, dict):
            return {}
        # 담긴 것 하나하나까지 본다 - 반쯤 망가진 파일에서 읽는 쪽이 터지지 않게(복구 방법 저장소와 같은 교훈).
        clean: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        for workflow, by_fp in workflows.items():
            if not isinstance(by_fp, dict):
                continue
            kept = {fp: [e for e in entries if isinstance(e, dict)]
                    for fp, entries in by_fp.items() if isinstance(entries, list)}
            if kept:
                clean[str(workflow)] = kept
        return clean

    def _save_unlocked(self, workflows):
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", suffix=".tmp",
                prefix="_verifications_", dir=folder, delete=False,
            ) as handle:
                json.dump({"version": 1, "workflows": workflows}, handle,
                          ensure_ascii=False, indent=2, default=str)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
                temp_path = handle.name
            os.replace(temp_path, self.path)
            temp_path = None
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    @staticmethod
    def _key(workflow: str) -> str:
        # 이름의 대소문자만 다른 같은 파일(Windows)을 두 줄로 나누지 않는다.
        return str(workflow or "").strip().casefold()

    @staticmethod
    def _newest(entries: Iterable[Dict[str, Any]]) -> float:
        return max((float(e.get("at") or 0) for e in entries), default=0.0)

    def _trim_unlocked(self, workflows):
        for by_fp in workflows.values():
            for fp in list(by_fp):
                by_fp[fp] = sorted(by_fp[fp], key=lambda e: float(e.get("at") or 0))[-self.MAX_PER_FINGERPRINT:]
            if len(by_fp) > self.MAX_FINGERPRINTS:
                for fp in sorted(by_fp, key=lambda f: self._newest(by_fp[f]))[:-self.MAX_FINGERPRINTS]:
                    by_fp.pop(fp, None)
        if len(workflows) > self.MAX_WORKFLOWS:
            newest = {w: max((self._newest(v) for v in by_fp.values()), default=0.0)
                      for w, by_fp in workflows.items()}
            for workflow in sorted(newest, key=newest.get)[:-self.MAX_WORKFLOWS]:
                workflows.pop(workflow, None)

    # ---------------------------------------------------------------- 쓰기
    def record(self, workflow: str, fingerprint: str, *, status: str, kind: str = "ai_live",
               conditions: Optional[List[Dict[str, Any]]] = None,
               duration_seconds: Optional[float] = None,
               input_names: Optional[Iterable[str]] = None,
               run_id: str = "") -> Optional[Dict[str, Any]]:
        """실행 하나의 결과를 남긴다. 확인 상태로 셀 수 없는 실행(정지 등)이면 아무것도 쓰지 않고 None."""
        state = STATUS_TO_STATE.get(str(status or ""))
        key = self._key(workflow)
        if state is None or not key or not fingerprint:
            return None
        if kind not in KINDS:
            raise WorkflowVerificationError("invalid_kind", f"알 수 없는 확인 종류입니다: {kind}")
        entry = {
            "at": self.clock(),
            "kind": kind,
            "status": str(status),
            "state": state,
            # 조건은 이름과 통과 여부만(화면 글자·오류 원문은 담지 않는다).
            "conditions": [{"name": str(c.get("name") or ""), "passed": bool(c.get("passed"))}
                           for c in (conditions or []) if isinstance(c, dict)],
            "duration_seconds": (round(float(duration_seconds), 1)
                                 if isinstance(duration_seconds, (int, float)) else None),
            "input_names": sorted({str(n) for n in (input_names or [])}),
            "run_id": str(run_id or ""),
        }
        with self._lock:
            workflows = self._load_unlocked()
            by_fp = workflows.setdefault(key, {})
            by_fp.setdefault(fingerprint, []).append(entry)
            self._trim_unlocked(workflows)
            self._save_unlocked(workflows)
        return dict(entry)

    # ---------------------------------------------------------------- 읽기
    def latest(self, workflow: str, fingerprint: Optional[str]) -> Optional[Dict[str, Any]]:
        if not fingerprint:
            return None
        with self._lock:
            entries = self._load_unlocked().get(self._key(workflow), {}).get(fingerprint) or []
        if not entries:
            return None
        return dict(max(entries, key=lambda e: float(e.get("at") or 0)))

    def state_for(self, workflow: str, fingerprint: Optional[str]) -> Dict[str, Any]:
        """화면·AI에 줄 한 덩어리: state(verified/failed/completed_only/unverified), label, 마지막 실행 요약."""
        entry = self.latest(workflow, fingerprint)
        if entry is None:
            return {"state": "unverified", "label": STATE_LABELS["unverified"], "fingerprint": fingerprint}
        state = entry.get("state") if entry.get("state") in STATE_LABELS else "unverified"
        return {
            "state": state,
            "label": STATE_LABELS[state],
            "fingerprint": fingerprint,
            "at": entry.get("at"),
            "kind": entry.get("kind"),
            "status": entry.get("status"),
            "conditions": entry.get("conditions") or [],
            "duration_seconds": entry.get("duration_seconds"),
        }


class BehaviorFingerprintCache:
    """파일 바이트 지문 → 동작 지문. 목록을 그릴 때마다 모든 매크로를 다시 해석하지 않게 한다.

    파일 바이트가 같으면 해석 결과도 같으므로 바이트 지문을 열쇠로 쓴다. 해석에 실패한 파일은 None으로 둔다."""

    MAX_ITEMS = 512

    def __init__(self, parse):
        self._parse = parse
        self._lock = threading.Lock()
        self._items: "OrderedDict[str, Optional[str]]" = OrderedDict()

    def for_file(self, path: str) -> Optional[str]:
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
        except OSError:
            return None
        return self.for_bytes(os.path.basename(path), raw)

    def for_bytes(self, filename: str, raw: bytes) -> Optional[str]:
        key = filename.lower().rsplit(".", 1)[-1] + ":" + hashlib.sha256(raw).hexdigest()
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        try:
            value = behavior_fingerprint(self._parse(filename, raw))
        except Exception:
            value = None
        with self._lock:
            self._items[key] = value
            while len(self._items) > self.MAX_ITEMS:
                self._items.popitem(last=False)
        return value
