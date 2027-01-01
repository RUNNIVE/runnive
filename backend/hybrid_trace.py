# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Durable, bounded semantic traces; never persist page bodies or typed values."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import time
import uuid
from urllib.parse import urlsplit

from .hybrid_observation import redact_text, safe_url


class TraceError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


_EVENT_FIELDS = {
    "observation": {"kind", "step_id", "observation_id", "content_hash", "unchanged",
                    "source", "changes"},
    "decision": {"kind", "step_id", "checkpoint_id", "observation_id", "choice",
                 "provider", "status"},
    "action": {"kind", "step_id", "before_id", "after_id", "intent", "result"},
}
_INTENT_FIELDS = {"op", "backend", "by", "role", "target", "url", "value_ref",
                  "url_ref", "target_ref", "into", "timeout_seconds"}
_RESULT_FIELDS = {"status", "backend", "code"}


class TraceStore:
    def __init__(self, root, *, max_events=300, max_bytes=1_000_000):
        self.root = os.path.abspath(root)
        self.max_events = max(1, int(max_events))
        self.max_bytes = max(4096, int(max_bytes))
        self._lock = threading.RLock()

    def _path(self, trace_id):
        try:
            clean_id = str(uuid.UUID(str(trace_id)))
        except (TypeError, ValueError, AttributeError) as exc:
            raise TraceError("invalid_trace_id", "Trace ID가 올바르지 않습니다.") from exc
        return os.path.join(self.root, clean_id + ".json")

    def _read(self, trace_id):
        try:
            with open(self._path(trace_id), encoding="utf-8") as handle:
                record = json.load(handle)
        except FileNotFoundError as exc:
            raise TraceError("trace_not_found", "Trace를 찾을 수 없습니다.") from exc
        except (OSError, ValueError) as exc:
            raise TraceError("trace_read_failed", f"Trace를 읽을 수 없습니다: {exc}") from exc
        if not isinstance(record, dict) or not isinstance(record.get("events"), list):
            raise TraceError("trace_invalid", "Trace 데이터가 올바르지 않습니다.")
        return record

    def _write(self, record):
        payload = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        if len(payload.encode("utf-8")) > self.max_bytes:
            raise TraceError("trace_too_large", "Trace 크기 제한을 넘었습니다.")
        os.makedirs(self.root, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", prefix="_trace_",
                suffix=".tmp", dir=self.root, delete=False,
            ) as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
                temp_path = handle.name
            os.replace(temp_path, self._path(record["trace_id"]))
            temp_path = None
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    @staticmethod
    def _checked_event(event):
        if not isinstance(event, dict) or event.get("kind") not in _EVENT_FIELDS:
            raise TraceError("invalid_trace_event", "지원하지 않는 Trace 이벤트입니다.")
        unexpected = set(event) - _EVENT_FIELDS[event["kind"]]
        if unexpected:
            raise TraceError("unsafe_trace_field", "Trace에 허용되지 않은 필드가 있습니다.")
        checked = copy.deepcopy(event)
        if event["kind"] == "decision" and "choice" in checked:
            checked["choice"] = redact_text(checked["choice"])
        if event["kind"] == "action":
            intent, result = event.get("intent"), event.get("result")
            if not isinstance(intent, dict) or not isinstance(result, dict):
                raise TraceError("invalid_trace_event", "행동 의도와 결과가 필요합니다.")
            if set(intent) - _INTENT_FIELDS or set(result) - _RESULT_FIELDS:
                raise TraceError("unsafe_trace_field", "Trace에 입력 원문 또는 알 수 없는 결과 필드가 있습니다.")
            if intent.get("backend") != "managed" or result.get("backend") != "managed":
                raise TraceError("invalid_trace_event", "관리형 브라우저 동작만 의미 Trace로 저장합니다.")
            if intent.get("op") == "fill" and not intent.get("value_ref"):
                raise TraceError("unsafe_trace_field", "입력 원문 대신 value_ref가 필요합니다.")
            if intent.get("url"):
                try:
                    parts = urlsplit(intent["url"])
                    safe = (parts.scheme in {"http", "https"} and bool(parts.hostname)
                            and safe_url(intent["url"]) == intent["url"]
                            and redact_text(intent["url"]) == intent["url"])
                except (TypeError, ValueError):
                    safe = False
                if not safe:
                    raise TraceError("unsafe_trace_field", "Trace에는 안전한 http/https URL만 저장합니다.")
            for field in ("target", "role", "into"):
                value = intent.get(field)
                if value and redact_text(value) != str(value):
                    raise TraceError("unsafe_trace_field", "민감한 대상 이름은 참조 입력으로 변경하세요.")
        return checked

    def start(self, *, owner):
        trace_id = str(uuid.uuid4())
        record = {
            "version": 1, "trace_id": trace_id, "owner": str(owner or "local"),
            "status": "active", "created_at": time.time(), "finished_at": None,
            "events": [],
        }
        with self._lock:
            self._write(record)
        return {key: value for key, value in record.items() if key != "events"}

    def append(self, trace_id, event):
        checked = self._checked_event(event)
        with self._lock:
            record = self._read(trace_id)
            if record["status"] != "active":
                raise TraceError("trace_closed", "종료된 Trace에는 기록할 수 없습니다.")
            if len(record["events"]) >= self.max_events:
                raise TraceError("trace_full", "Trace 이벤트 개수 제한을 넘었습니다.")
            checked["sequence"] = len(record["events"]) + 1
            checked["time"] = time.time()
            record["events"].append(checked)
            self._write(record)
            return checked["sequence"]

    def finish(self, trace_id, *, status="closed"):
        if status not in {"closed", "aborted"}:
            raise TraceError("invalid_trace_status", "Trace 종료 상태가 올바르지 않습니다.")
        with self._lock:
            record = self._read(trace_id)
            if record["status"] == "active":
                record["status"] = status
                record["finished_at"] = time.time()
                self._write(record)
            return copy.deepcopy(record)

    def get(self, trace_id):
        with self._lock:
            return copy.deepcopy(self._read(trace_id))

    def delete(self, trace_id):
        with self._lock:
            path = self._path(trace_id)
            try:
                os.remove(path)
            except FileNotFoundError as exc:
                raise TraceError("trace_not_found", "Trace를 찾을 수 없습니다.") from exc
