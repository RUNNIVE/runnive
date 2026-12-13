# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""One owned browser worker connecting observations, decisions and semantic traces."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from urllib.parse import urlsplit

from .hybrid_decision import DecisionRouter, DecisionError
from .hybrid_observation import ObservationBuffer, redact_text, safe_url
from .managed_browser import ManagedBrowserRunner, OPS, TARGET_KINDS


_REF = re.compile(r"^[^{}\s]+$")
_COMMAND = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")


class HybridSessionError(ValueError):
    def __init__(self, code, message, http_status=400):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


class HybridSessionManager:
    """A single live session keeps Playwright objects on one dedicated worker thread."""

    def __init__(self, traces, *, runner_factory=None, redactor=None, ttl_seconds=900):
        self.traces = traces
        self._runner_factory = runner_factory or ManagedBrowserRunner
        self.observations = ObservationBuffer(redactor=redactor)
        self.router = DecisionRouter()
        self.ttl_seconds = max(30, int(ttl_seconds))
        self._lock = threading.RLock()
        self._active = None

    def _session(self, session_id, owner=None, *, human=False, allow_closing=False):
        session = self._active
        if session is None or session["session_id"] != session_id:
            raise HybridSessionError("session_not_found", "활성 브라우저 세션이 없습니다.", 404)
        if not human and session["owner"] != owner:
            raise HybridSessionError("session_owner_mismatch", "이 세션을 시작한 AI 연결만 사용할 수 있습니다.", 403)
        if session["closing"] and not allow_closing:
            raise HybridSessionError("session_closing", "브라우저 세션을 정리 중입니다.", 409)
        if not allow_closing and time.time() - session["last_used"] > self.ttl_seconds:
            session["cancel"].set()
            raise HybridSessionError("session_expired", "브라우저 세션이 만료됐습니다. 종료 후 다시 시작하세요.", 409)
        return session

    @staticmethod
    def _public(session):
        return {
            "session_id": session["session_id"], "trace_id": session["trace_id"],
            "status": "closing" if session["closing"] else "active",
            "last_observation_id": session["last_observation_id"],
            "pending_decision": copy.deepcopy(session["pending"]),
        }

    def start(self, *, owner):
        owner = str(owner or "local")
        with self._lock:
            if self._active is not None:
                raise HybridSessionError("session_conflict", "다른 브라우저 세션이 진행 중입니다.", 409)
            trace = self.traces.start(owner=owner)
            executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ornel-hybrid-browser")
            try:
                runner = executor.submit(self._runner_factory).result(timeout=5)
            except Exception as exc:
                executor.shutdown(wait=False, cancel_futures=True)
                self.traces.finish(trace["trace_id"], status="aborted")
                raise HybridSessionError("browser_unavailable", str(exc), 503) from exc
            self._active = {
                "session_id": str(uuid.uuid4()), "trace_id": trace["trace_id"],
                "owner": owner, "executor": executor, "runner": runner,
                "cancel": threading.Event(), "last_used": time.time(),
                "last_observation_id": None, "pending": None, "busy": False,
                "closing": False, "close_future": None, "commands": {}, "has_failed": False,
                "hosts": set(),     # 사용자가 이 세션에서 허락한 사이트(4차 점검 E3)
            }
            return self._public(self._active)

    def get(self, session_id, *, owner):
        with self._lock:
            return self._public(self._session(session_id, owner))

    def _reap_if_abandoned(self):
        """AI가 종료 없이 떠난 세션을 닫는다.

        만료는 원래 그 세션에 다음 요청이 올 때만 확인했다. 떠난 AI는 다시 오지 않으니
        세션이 영영 '진행 중'으로 남아, 앱의 매크로 실행·편집이 재시작 전까지 막히고
        관리형 Edge도 열린 채였다. 이제 앱이 상태를 물을 때 여기서 정리한다 - 끝맺지 않은
        기록이므로 Trace는 성공이 아니라 aborted로 닫는다.
        """
        session = self._active
        if (session is None or session["busy"] or session["close_future"] is not None
                or time.time() - session["last_used"] <= self.ttl_seconds):
            return
        session["closing"] = True
        session["cancel"].set()
        future = session["executor"].submit(session["runner"].close)
        session["close_future"] = future
        future.add_done_callback(lambda done: self._finish_abandoned(session, done))

    def _finish_abandoned(self, session, future):
        with self._lock:
            if self._active is not session:
                return  # stop()이 먼저 마무리했다
            if future.exception() is not None:
                session["close_future"] = None  # 다음 확인 때 다시 닫아 본다
                return
            try:
                self.traces.finish(session["trace_id"], status="aborted")
            except Exception:
                pass
            self._active = None
            session["executor"].shutdown(wait=False, cancel_futures=True)

    def stop_active(self):
        """**사람이** 끝낸다(F10·앱 단추, 3차 점검 D6) - 시작한 AI 연결이 누구든. 진행 중인 세션이 없으면 None."""
        with self._lock:
            session = self._active
            if session is None:
                return None
            session_id, owner = session["session_id"], session["owner"]
        return self.stop(session_id, owner=owner)

    def has_active_session(self):
        with self._lock:
            self._reap_if_abandoned()
            return self._active is not None

    def host_allowed(self, session_id, *, owner, host):
        with self._lock:
            return str(host or "").lower() in self._session(session_id, owner).get("hosts", set())

    def allow_host(self, session_id, *, owner, host):
        with self._lock:
            self._session(session_id, owner).setdefault("hosts", set()).add(str(host or "").lower())

    def has_command(self, session_id, *, owner, command_id):
        with self._lock:
            return command_id in self._session(session_id, owner)["commands"]

    def pending_human_decision(self):
        with self._lock:
            self._reap_if_abandoned()  # 앱이 주기적으로 묻는 곳 - 떠난 세션의 Edge를 제때 닫는다
            session = self._active
            pending = session.get("pending") if session else None
            if pending and pending["provider"] == "human" and time.time() <= pending["expires_at"]:
                return {"session_id": session["session_id"], **copy.deepcopy(pending)}
            return None

    @staticmethod
    def _drop_expired_decision(session):
        """답이 오지 않은 채 시간이 지난 판단은 없는 것으로 본다 - 늦은 답에 submit_decision이
        하는 것과 같다("다시 관찰하세요"). 사람 판단은 시간이 지나면 앱 화면에서도 사라지고
        AI는 사람 판단에 답할 수 없으므로, 이걸 안 하면 아무도 풀 수 없어 세션이 멈춘다.
        판단 결과는 기록하지 않는다 - 답이 없었기 때문이다."""
        pending = session["pending"]
        if pending and time.time() > pending["expires_at"]:
            session["pending"] = None

    def _reserve(self, session_id, owner, *, allow_pending=False):
        with self._lock:
            session = self._session(session_id, owner)
            self._drop_expired_decision(session)
            if session["busy"]:
                raise HybridSessionError("session_busy", "브라우저 동작이 진행 중입니다.", 409)
            if session["pending"] and not allow_pending:
                raise HybridSessionError("decision_pending", "진행 중인 판단에 먼저 답해야 합니다.", 409)
            session["busy"] = True
            session["last_used"] = time.time()
            return session

    def _release(self, session):
        with self._lock:
            session["busy"] = False
            session["last_used"] = time.time()

    def _capture(self, session, step_id, snapshot):
        public = self.observations.add(
            session["session_id"], step_id, snapshot,
            previous_id=session["last_observation_id"],
        )
        self.traces.append(session["trace_id"], {
            "kind": "observation", "step_id": step_id,
            "observation_id": public["observation_id"],
            "content_hash": public["content_hash"],
            "unchanged": public["unchanged"], "source": public["source"],
            "changes": public["changes"],
        })
        with self._lock:
            session["last_observation_id"] = public["observation_id"]
        return public

    def observe(self, session_id, *, owner):
        session = self._reserve(session_id, owner)
        try:
            future = session["executor"].submit(session["runner"].observe)
            snapshot = future.result(timeout=20)
            return self._capture(session, str(uuid.uuid4()), snapshot)
        except FutureTimeout as exc:
            session["cancel"].set()
            session["has_failed"] = True
            raise HybridSessionError("observation_timeout", "브라우저 관찰 시간이 초과됐습니다.", 504) from exc
        except Exception as exc:
            session["has_failed"] = True
            raise HybridSessionError("observation_failed", redact_text(str(exc))[:300], 503) from exc
        finally:
            self._release(session)

    def decide(self, session_id, *, owner, question, choices, rules=None, providers=None,
               expected_observation_id=None, deadline_seconds=120):
        with self._lock:
            session = self._session(session_id, owner)
            self._drop_expired_decision(session)
            if session["busy"] or session["pending"]:
                raise HybridSessionError("session_busy", "이전 행동 또는 판단이 끝나지 않았습니다.", 409)
            if not expected_observation_id or expected_observation_id != session["last_observation_id"]:
                raise HybridSessionError("observation_changed", "최신 관찰 ID로 다시 판단하세요.", 409)
            if not isinstance(question, str) or not question.strip():
                raise HybridSessionError("invalid_question", "판단 질문이 필요합니다.")
            if not 1 <= float(deadline_seconds) <= 300:
                raise HybridSessionError("invalid_deadline", "판단 제한 시간은 1~300초여야 합니다.")
            observation = self.observations.get(expected_observation_id)
            try:
                result = self.router.choose(
                    choices=choices, observation=observation, rules=rules,
                    providers=providers or ["rule", "connected_agent"],
                )
            except DecisionError as exc:
                raise HybridSessionError(exc.code, str(exc)) from exc
            if result["status"] == "attention_required":
                session["pending"] = {
                    "checkpoint_id": str(uuid.uuid4()),
                    "question": redact_text(question)[:300],
                    "choices": list(choices), "provider": result["provider"],
                    "observation_id": expected_observation_id,
                    "expires_at": time.time() + float(deadline_seconds),
                }
                return {**result, **copy.deepcopy(session["pending"])}
            if result["status"] == "decided":
                self._record_decision(session, str(uuid.uuid4()), result)
            return result

    def _record_decision(self, session, checkpoint_id, result):
        self.traces.append(session["trace_id"], {
            "kind": "decision", "step_id": str(uuid.uuid4()),
            "checkpoint_id": checkpoint_id,
            "observation_id": result["evidence_ids"][0],
            "choice": result["choice"], "provider": result["provider"],
            "status": "decided",
        })

    def submit_decision(self, session_id, *, owner, checkpoint_id, choice, provider):
        with self._lock:
            session = self._session(session_id, owner, human=(provider == "human"))
            pending = session["pending"]
            if not pending or pending["checkpoint_id"] != checkpoint_id:
                raise HybridSessionError("checkpoint_mismatch", "현재 판단 체크포인트와 일치하지 않습니다.", 409)
            if pending["provider"] != provider:
                raise HybridSessionError("wrong_provider", "이 판단은 선택된 제공자만 제출할 수 있습니다.", 403)
            if time.time() > pending["expires_at"]:
                session["pending"] = None
                raise HybridSessionError("decision_expired", "판단 시간이 지나 다시 관찰해야 합니다.", 409)
            if session["last_observation_id"] != pending["observation_id"]:
                raise HybridSessionError("observation_changed", "화면이 달라져 이전 판단을 적용할 수 없습니다.", 409)
            if choice not in pending["choices"]:
                raise HybridSessionError("invalid_choice", "현재 선택지 중 하나로 답해야 합니다.")
            result = {
                "status": "decided", "choice": choice, "provider": provider,
                "confidence": None, "evidence_ids": [pending["observation_id"]],
            }
            self._record_decision(session, checkpoint_id, result)
            session["pending"] = None
            return result

    @staticmethod
    def _reference(value, field):
        if not isinstance(value, str) or not _REF.fullmatch(value):
            raise HybridSessionError("invalid_reference", f"{field}에는 비어 있지 않은 입력 이름이 필요합니다.")
        return value

    @staticmethod
    def _intent(*, op, by, role, target, target_ref, value_ref, url, url_ref,
                into, timeout_seconds):
        if op not in OPS:
            raise HybridSessionError("invalid_action", "지원하지 않는 관리형 브라우저 행동입니다.")
        try:
            timeout = float(timeout_seconds)
        except (TypeError, ValueError, OverflowError) as exc:
            raise HybridSessionError("invalid_timeout", "제한 시간은 0보다 큰 숫자여야 합니다.") from exc
        if not 0 < timeout <= 30:
            raise HybridSessionError("invalid_timeout", "제한 시간은 0~30초 사이여야 합니다.")
        intent = {"op": op, "backend": "managed", "timeout_seconds": timeout}
        if op == "goto":
            if not isinstance(url, str) or not url.strip():
                raise HybridSessionError("missing_url", "이동 주소가 필요합니다.")
            try:
                parts = urlsplit(url)
                if parts.scheme not in {"http", "https"} or not parts.hostname:
                    raise ValueError("unsupported scheme")
                cleaned = safe_url(url)
            except ValueError as exc:
                raise HybridSessionError("unsupported_url", "관리형 브라우저 이동은 올바른 http/https 주소만 허용합니다.") from exc
            if url_ref:
                intent["url_ref"] = HybridSessionManager._reference(url_ref, "url_ref")
            elif cleaned == url and redact_text(url) == url:
                intent["url"] = url
            else:
                raise HybridSessionError("unsafe_url", "쿼리·인증 정보가 있는 주소는 url_ref로 입력을 분리하세요.")
        else:
            if by not in TARGET_KINDS or not isinstance(target, str) or not target.strip():
                raise HybridSessionError("missing_target", "대상 방식과 이름이 필요합니다.")
            intent["by"] = by
            if by == "role":
                if not isinstance(role, str) or not role.strip():
                    raise HybridSessionError("missing_role", "역할 기반 대상에는 role이 필요합니다.")
                intent["role"] = role
            if target_ref:
                intent["target_ref"] = HybridSessionManager._reference(target_ref, "target_ref")
            elif redact_text(target) == target:
                intent["target"] = target
            else:
                raise HybridSessionError("unsafe_target", "민감한 대상 이름은 target_ref로 분리하세요.")
            if op == "fill":
                intent["value_ref"] = HybridSessionManager._reference(value_ref, "value_ref")
            if op in {"read", "exists"} and into:
                intent["into"] = HybridSessionManager._reference(into, "into")
        return intent

    def act(self, session_id, *, owner, op, command_id, by=None, role=None,
            target=None, target_ref=None, value="", value_ref=None, url="", url_ref=None,
            into=None, timeout_seconds=10, expected_observation_id=None, approved=False):
        with self._lock:
            session = self._session(session_id, owner)
            if not isinstance(command_id, str) or not _COMMAND.fullmatch(command_id):
                raise HybridSessionError("invalid_command_id", "command_id는 영문·숫자·._:- 1~80자여야 합니다.")
            command_args = {
                "op": op, "by": by, "role": role, "target": target,
                "target_ref": target_ref, "value": value, "value_ref": value_ref,
                "url": url, "url_ref": url_ref, "into": into,
                "timeout_seconds": timeout_seconds,
                "expected_observation_id": expected_observation_id,
            }
            command_hash = hashlib.sha256(json.dumps(
                command_args, sort_keys=True, ensure_ascii=False, default=str,
            ).encode("utf-8")).hexdigest()
            previous = session["commands"].get(command_id)
            if previous is not None:
                if previous["hash"] != command_hash:
                    raise HybridSessionError(
                        "command_conflict", "같은 command_id를 다른 행동에 재사용할 수 없습니다.", 409)
                if previous["status"] == "completed":
                    return copy.deepcopy(previous["response"])
                raise HybridSessionError("command_uncertain", "같은 명령이 진행 중이거나 결과가 불확실합니다. 재실행하지 마세요.", 409)
            if op in {"click", "fill"} and not approved:
                raise HybridSessionError("approval_required", "클릭·입력은 앱 화면에서 사용자 승인이 필요합니다.", 409)
            if op in {"click", "fill"} and not expected_observation_id:
                raise HybridSessionError("observation_required", "클릭·입력 전에 현재 화면을 관찰하세요.", 409)
            if (expected_observation_id is not None
                    and expected_observation_id != session["last_observation_id"]):
                raise HybridSessionError("observation_changed", "최신 관찰 ID와 일치하지 않습니다.", 409)
            self._drop_expired_decision(session)
            if session["busy"] or session["pending"]:
                raise HybridSessionError("session_busy", "이전 행동 또는 판단이 끝나지 않았습니다.", 409)
            intent = self._intent(
                op=op, by=by, role=role, target=target, target_ref=target_ref,
                value_ref=value_ref, url=url, url_ref=url_ref, into=into,
                timeout_seconds=timeout_seconds,
            )
            session["busy"] = True
            session["commands"][command_id] = {
                "status": "in_progress", "hash": command_hash}
            session["last_used"] = time.time()
            before_id = session["last_observation_id"]
        try:
            def run_and_observe():
                outcome = session["runner"].run(
                    op=op, target_kind=by, target_role=role, target_value=target,
                    value=value, url=url, timeout=timeout_seconds,
                    should_continue=lambda: not session["cancel"].is_set(),
                )
                return outcome, session["runner"].observe()

            try:
                (found, value_result), snapshot = session["executor"].submit(
                    run_and_observe).result(timeout=float(timeout_seconds) + 15)
                if not found:
                    raise LookupError("브라우저 대상을 찾지 못했습니다.")
                after = self._capture(session, command_id, snapshot)
            except FutureTimeout as exc:
                session["cancel"].set()
                raise HybridSessionError("action_timeout", "브라우저 행동의 결과를 확인하지 못했습니다.", 504) from exc
            except HybridSessionError:
                raise
            except Exception as exc:
                raise HybridSessionError("action_failed", redact_text(str(exc))[:300]) from exc

            self.traces.append(session["trace_id"], {
                "kind": "action", "step_id": command_id,
                "before_id": before_id, "after_id": after["observation_id"],
                "intent": intent,
                "result": {"status": "completed", "backend": "managed"},
            })
            response = {
                "status": "completed", "command_id": command_id,
                "observation": after,
                "result": (redact_text(value_result) if isinstance(value_result, str)
                           else value_result),
            }
            with self._lock:
                session["commands"][command_id] = {
                    "status": "completed", "hash": command_hash,
                    "response": copy.deepcopy(response),
                }
            return response
        except Exception as exc:
            with self._lock:
                session["has_failed"] = True
                session["commands"][command_id] = {
                    "status": "uncertain", "hash": command_hash}
            try:
                self.traces.append(session["trace_id"], {
                    "kind": "action", "step_id": command_id,
                    "before_id": before_id, "intent": intent,
                    "result": {"status": "unverified", "backend": "managed",
                               "code": getattr(exc, "code", "action_failed")},
                })
            except Exception:
                pass
            raise
        finally:
            self._release(session)

    def stop(self, session_id, *, owner):
        with self._lock:
            session = self._session(session_id, owner, allow_closing=True)
            session["closing"] = True
            session["cancel"].set()
            if session["close_future"] is None:
                session["close_future"] = session["executor"].submit(session["runner"].close)
            close_future = session["close_future"]
        try:
            close_future.result(timeout=45)
        except FutureTimeout as exc:
            raise HybridSessionError(
                "browser_close_pending", "브라우저 정리가 아직 진행 중입니다. 잠시 뒤 종료를 다시 시도하세요.", 409
            ) from exc
        except Exception as exc:
            with self._lock:
                session["close_future"] = None
                session["closing"] = False
            raise HybridSessionError("browser_close_failed", f"브라우저 정리를 완료하지 못했습니다: {exc}", 503) from exc
        with self._lock:
            status = "aborted" if (session["has_failed"] or session["busy"]
                                   or session["pending"]) else "closed"
            trace = self.traces.finish(session["trace_id"], status=status)
            if self._active is session:  # 떠난 세션 정리가 먼저 끝났으면 그 뒤 새 세션일 수 있다
                self._active = None
            session["executor"].shutdown(wait=False, cancel_futures=True)
            return {"status": trace["status"], "session_id": session_id,
                    "trace_id": trace["trace_id"], "event_count": len(trace["events"])}

    def shutdown(self):
        with self._lock:
            session = self._active
        if session is not None:
            try:
                self.stop(session["session_id"], owner=session["owner"])
            except Exception:
                pass
