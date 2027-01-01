# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사람 판단 창구(4.0c) - AI 판단 단계의 `human` 판단 실행기.

엔진(사람이 ▶로 돌린 기본 엔진이든 AI 실행의 엔진 사본이든)이 판단 요청을 내면 여기에 놓이고,
앱이 조회해 질문 창을 띄운다. 답은 judgment 계약으로 먼저 검사한 뒤 그 요청을 낸 엔진에게만 넘긴다.
엔진은 받은 답을 한 번 더 검사한다(엔진이 최종 보증).

한 번에 엔진마다 판단 하나만 기다린다(엔진의 판단 슬롯이 하나다). 화면에는 가장 오래 기다린 것부터.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any, Callable, Dict, Optional

import judgment


class JudgmentDeskError(ValueError):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class HumanJudgmentDesk:
    def __init__(self, *, on_change: Optional[Callable[[], None]] = None, clock=time.time):
        self._lock = threading.Lock()
        self._pending: Dict[str, Dict[str, Any]] = {}     # request_id -> {engine, payload, at, source}
        self._on_change = on_change
        self._clock = clock

    def publisher(self, engine, *, source: str = "사용자 실행"):
        """엔진의 human_judgment_callback으로 붙일 함수. payload=None이면 그 엔진의 요청을 거둔다."""
        def publish(payload):
            if payload is None:
                self.withdraw(engine)
            else:
                self.publish(engine, payload, source=source)
        return publish

    def publish(self, engine, payload: Dict[str, Any], *, source: str = ""):
        with self._lock:
            for rid, item in list(self._pending.items()):
                if item["engine"] is engine:
                    self._pending.pop(rid)
            rid = uuid.uuid4().hex
            self._pending[rid] = {"engine": engine, "payload": copy.deepcopy(payload),
                                  "at": self._clock(), "source": source}
        self._changed()

    def withdraw(self, engine):
        with self._lock:
            gone = [rid for rid, item in self._pending.items() if item["engine"] is engine]
            for rid in gone:
                self._pending.pop(rid)
        if gone:
            self._changed()

    def pending(self) -> Optional[Dict[str, Any]]:
        """앱 질문 창에 보일 것 하나(가장 오래 기다린 것). 변수 값 전체는 내보내지 않는다."""
        with self._lock:
            if not self._pending:
                return None
            rid, item = min(self._pending.items(), key=lambda kv: kv[1]["at"])
            p = item["payload"]
            return {
                "request_id": rid,
                "checkpoint_id": p.get("checkpoint_id"),
                "condition_name": p.get("condition_name"),
                "prompt": p.get("prompt") or judgment.DEFAULT_PROMPT,
                "choices": list(p.get("choices") or judgment.DEFAULT_CHOICES),
                "output": copy.deepcopy(p.get("output") or {"type": "boolean"}),
                "capture_region": copy.deepcopy(p.get("capture_region")),
                "capture_window": p.get("capture_window"),
                "source": item["source"],
                "waiting_seconds": max(0.0, self._clock() - item["at"]),
                "remote_exclude": list(p.get("remote_exclude") or []),
            }

    def engine_of(self, request_id: str):
        """그 질문을 낸 엔진(없으면 None). 답한 뒤 창을 다시 내릴지 정할 때 쓴다(테스터 점검 C1)."""
        with self._lock:
            item = self._pending.get(request_id)
            return item["engine"] if item else None

    def is_pending(self, request_id: str) -> bool:
        with self._lock:
            return request_id in self._pending

    def answer(self, request_id: str, *, value: Any = None, cannot_decide: bool = False,
               message: str = "") -> Dict[str, Any]:
        with self._lock:
            item = self._pending.get(request_id)
            if not item:
                raise JudgmentDeskError("no_pending_judgment", "이 판단은 이미 끝났거나 없습니다.", 409)
            payload = item["payload"]
            if cannot_decide:
                status, answer = "cannot_decide", None
            else:
                answer, problem = judgment.validate_answer(payload.get("output") or {"type": "boolean"}, value)
                if problem:
                    # 형식이 틀린 답은 받지 않는다 - 사람은 다시 고칠 수 있으니 판단을 실패로 끝내지 않는다.
                    raise JudgmentDeskError("invalid_judgment_value", problem)
                status = "decided"
            engine = item["engine"]
            accepted = engine.receive_agent_decision(
                payload.get("checkpoint_id"), answer if isinstance(answer, bool) else None,
                message or ("사용자가 판단하지 못한다고 답했습니다" if cannot_decide else ""),
                value=answer, status=status, executor="human")
            if not accepted:
                self._pending.pop(request_id, None)
                raise JudgmentDeskError("judgment_rejected", "실행 엔진이 이 답을 받지 못했습니다(이미 끝난 판단).", 409)
            self._pending.pop(request_id, None)
        self._changed()
        return {"status": "judgment_received", "request_id": request_id,
                "result": status, "value": answer}

    def _changed(self):
        if self._on_change:
            try:
                self._on_change()
            except Exception:
                pass
