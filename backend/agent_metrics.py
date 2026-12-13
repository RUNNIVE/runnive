# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Persistent usage and execution metrics for agent-authored workflows."""

from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Dict, List, Optional


class AgentMetricsStore:
    """Small SQLite event store shared by the REST and MCP agent surfaces."""

    def __init__(self, path: str):
        # **여기서 DB를 만들지 않는다.** 이 저장소는 서버 모듈을 불러오는 것만으로 생기는데,
        # 생성자에서 파일을 만들면 AI 기능을 한 번도 안 쓰는 사용자의 데이터 폴더에도
        # agent_metrics.sqlite3(32KB)가 생긴다. 설정에서 AI를 꺼둬도 마찬가지다 -
        # 설정을 읽기 전에 이미 만들어지기 때문이다.
        # 실제로 기록하거나 조회할 때 _ensure_ready()가 한 번 만든다.
        self.path = os.path.abspath(path)
        self._lock = threading.RLock()
        self._ready = False

    def _ensure_ready(self):
        """처음 쓸 때 한 번만 폴더와 스키마를 만든다. 이후 호출은 그냥 지나간다."""
        if self._ready:
            return
        with self._lock:
            if self._ready:
                return
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self._initialize()
            self._ready = True

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    @contextmanager
    def _connection(self):
        self._ensure_ready()
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @contextmanager
    def _raw_connection(self):
        """_ensure_ready를 거치지 않는 연결. 스키마를 만드는 _initialize 전용이다
        (_connection을 쓰면 _ensure_ready -> _initialize -> _connection 으로 되돈다)."""
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _initialize(self):
        with self._raw_connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS usage_events (
                    event_id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    workflow_id TEXT,
                    workflow_fingerprint TEXT,
                    run_id TEXT,
                    session_id TEXT,
                    phase TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    cached_input_tokens INTEGER NOT NULL DEFAULT 0,
                    image_count INTEGER NOT NULL DEFAULT 0,
                    image_pixels INTEGER NOT NULL DEFAULT 0,
                    image_tokens INTEGER NOT NULL DEFAULT 0,
                    agent_turns INTEGER NOT NULL DEFAULT 0,
                    ai_calls INTEGER NOT NULL DEFAULT 0,
                    recovery_calls INTEGER NOT NULL DEFAULT 0,
                    estimated INTEGER NOT NULL DEFAULT 0,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_usage_workflow
                    ON usage_events(workflow_id, workflow_fingerprint, phase);
                CREATE INDEX IF NOT EXISTS idx_usage_run ON usage_events(run_id);

                CREATE TABLE IF NOT EXISTS run_events (
                    run_id TEXT PRIMARY KEY,
                    workflow_id TEXT,
                    workflow_fingerprint TEXT,
                    status TEXT,
                    started_at REAL,
                    finished_at REAL,
                    duration_seconds REAL,
                    checkpoint_count INTEGER NOT NULL DEFAULT 0,
                    decision_count INTEGER NOT NULL DEFAULT 0,
                    local_screenshot_count INTEGER NOT NULL DEFAULT 0,
                    local_image_match_count INTEGER NOT NULL DEFAULT 0,
                    local_ocr_calls INTEGER NOT NULL DEFAULT 0,
                    ocr_cache_hits INTEGER NOT NULL DEFAULT 0,
                    ocr_cache_misses INTEGER NOT NULL DEFAULT 0,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    failure_signature TEXT,
                    failure_category TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_runs_workflow
                    ON run_events(workflow_id, workflow_fingerprint, started_at);
                """
            )

    @staticmethod
    def _nonnegative_int(value: Any) -> int:
        try:
            parsed = int(value or 0)
        except (TypeError, ValueError):
            return 0
        return max(0, parsed)

    @staticmethod
    def _usage_count(value: Any, name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
        return value

    def record_usage(self, event: Dict[str, Any]) -> Dict[str, Any]:
        phase = str(event.get("phase") or "").strip().lower()
        if phase not in {"creation", "replay", "recovery", "direct_baseline"}:
            raise ValueError("phase must be creation, replay, recovery, or direct_baseline")
        workflow_id = str(event.get("workflow_id") or "").strip()
        if not workflow_id:
            raise ValueError("workflow_id must not be empty")
        supplied_event_id = event.get("event_id")
        if supplied_event_id is None:
            event_id = str(uuid.uuid4())
        elif not isinstance(supplied_event_id, str) or not supplied_event_id.strip():
            raise ValueError("event_id must be a non-empty string")
        else:
            event_id = supplied_event_id.strip()
        created_at = float(event.get("created_at") or time.time())
        metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        count_fields = (
            "input_tokens", "output_tokens", "cached_input_tokens",
            "image_count", "image_pixels", "image_tokens",
            "agent_turns", "ai_calls", "recovery_calls",
        )
        counts = {
            name: self._usage_count(event.get(name, 0), name)
            for name in count_fields
        }
        estimated = event.get("estimated", False)
        if not isinstance(estimated, bool):
            raise ValueError("estimated must be a boolean")
        row = {
            "event_id": event_id,
            "created_at": created_at,
            "workflow_id": workflow_id,
            "workflow_fingerprint": str(event.get("workflow_fingerprint") or "") or None,
            "run_id": str(event.get("run_id") or "") or None,
            "session_id": str(event.get("session_id") or "") or None,
            "phase": phase,
            "provider": str(event.get("provider") or "") or None,
            "model": str(event.get("model") or "") or None,
            **counts,
            "estimated": 1 if estimated else 0,
            "metadata_json": json.dumps(
                metadata, ensure_ascii=False, default=str, sort_keys=True),
        }
        with self._lock, self._connection() as conn:
            cursor = conn.execute(
                """INSERT INTO usage_events (
                    event_id, created_at, workflow_id, workflow_fingerprint, run_id,
                    session_id, phase, provider, model, input_tokens, output_tokens,
                    cached_input_tokens, image_count, image_pixels, image_tokens,
                    agent_turns, ai_calls, recovery_calls, estimated, metadata_json
                ) VALUES (
                    :event_id, :created_at, :workflow_id, :workflow_fingerprint, :run_id,
                    :session_id, :phase, :provider, :model, :input_tokens, :output_tokens,
                    :cached_input_tokens, :image_count, :image_pixels, :image_tokens,
                    :agent_turns, :ai_calls, :recovery_calls, :estimated, :metadata_json
                ) ON CONFLICT(event_id) DO NOTHING""",
                row,
            )
            deduplicated = cursor.rowcount == 0
            persisted = dict(row)
            if deduplicated:
                existing = conn.execute(
                    "SELECT * FROM usage_events WHERE event_id = ?", (event_id,),
                ).fetchone()
                if existing is None:
                    raise RuntimeError("usage event disappeared after duplicate detection")
                persisted = dict(existing)
                comparable = tuple(
                    key for key in row
                    if key not in {"created_at", "metadata_json"}
                )
                if any(persisted.get(key) != row.get(key) for key in comparable):
                    raise ValueError("event_id already exists with different usage data")
                # JSON 객체의 키 순서는 값의 일부가 아니다. 예전 버전이 정렬 없이
                # 저장한 행도 있으므로 문자열이 아니라 파싱한 구조를 비교한다.
                if json.loads(persisted.get("metadata_json") or "{}") != json.loads(
                    row["metadata_json"]
                ):
                    raise ValueError("event_id already exists with different usage data")
        persisted["metadata"] = json.loads(persisted.pop("metadata_json", "{}"))
        persisted["estimated"] = bool(persisted["estimated"])
        persisted["deduplicated"] = deduplicated
        return persisted

    def record_run(self, run: Dict[str, Any]):
        metrics = run.get("metrics") if isinstance(run.get("metrics"), dict) else {}
        failure = run.get("failure") if isinstance(run.get("failure"), dict) else {}
        started_at = run.get("started_at")
        if started_at is None:
            # 격리 엔진을 만드는 도중 실패하면 실행 스레드는 시작되지 않아 started_at이
            # 비어 있다. 시도 자체의 생성 시각을 버리면 방금 난 실패가 시간 0으로 저장된다.
            started_at = run.get("created_at")
        values = {
            "run_id": str(run.get("run_id") or ""),
            "workflow_id": str(run.get("macro") or run.get("workflow_id") or "") or None,
            "workflow_fingerprint": str(run.get("workflow_fingerprint") or "") or None,
            "status": str(run.get("status") or "") or None,
            "started_at": started_at,
            "finished_at": run.get("finished_at"),
            "duration_seconds": run.get("duration_seconds"),
            "checkpoint_count": self._nonnegative_int(metrics.get("agent_checkpoints")),
            "decision_count": self._nonnegative_int(metrics.get("agent_decisions")),
            "local_screenshot_count": self._nonnegative_int(metrics.get("screen_captures")),
            "local_image_match_count": self._nonnegative_int(metrics.get("condition_image")),
            "local_ocr_calls": self._nonnegative_int(metrics.get("ocr_calls")),
            "ocr_cache_hits": self._nonnegative_int(metrics.get("ocr_cache_hits")),
            "ocr_cache_misses": self._nonnegative_int(metrics.get("ocr_cache_misses")),
            "retry_count": self._nonnegative_int(metrics.get("retry_attempts")),
            "failure_signature": str(failure.get("signature") or "") or None,
            "failure_category": str(failure.get("category") or "") or None,
            "metadata_json": json.dumps({"last_message": run.get("last_message")}, ensure_ascii=False),
        }
        if not values["run_id"]:
            return
        with self._lock, self._connection() as conn:
            conn.execute(
                """INSERT INTO run_events (
                    run_id, workflow_id, workflow_fingerprint, status, started_at, finished_at,
                    duration_seconds, checkpoint_count, decision_count, local_screenshot_count,
                    local_image_match_count, local_ocr_calls, ocr_cache_hits, ocr_cache_misses,
                    retry_count, failure_signature, failure_category, metadata_json
                ) VALUES (
                    :run_id, :workflow_id, :workflow_fingerprint, :status, :started_at, :finished_at,
                    :duration_seconds, :checkpoint_count, :decision_count, :local_screenshot_count,
                    :local_image_match_count, :local_ocr_calls, :ocr_cache_hits, :ocr_cache_misses,
                    :retry_count, :failure_signature, :failure_category, :metadata_json
                ) ON CONFLICT(run_id) DO UPDATE SET
                    status=excluded.status, finished_at=excluded.finished_at,
                    duration_seconds=excluded.duration_seconds,
                    checkpoint_count=excluded.checkpoint_count,
                    decision_count=excluded.decision_count,
                    local_screenshot_count=excluded.local_screenshot_count,
                    local_image_match_count=excluded.local_image_match_count,
                    local_ocr_calls=excluded.local_ocr_calls,
                    ocr_cache_hits=excluded.ocr_cache_hits,
                    ocr_cache_misses=excluded.ocr_cache_misses,
                    retry_count=excluded.retry_count,
                    failure_signature=excluded.failure_signature,
                    failure_category=excluded.failure_category,
                    metadata_json=excluded.metadata_json""",
                values,
            )

    def _has_data(self) -> bool:
        """DB 파일이 아직 없으면 읽을 것도 없다.

        조회만으로 파일을 만들면 AI를 한 번도 안 쓴 사용자의 폴더에 sqlite가 생긴다 -
        생성자에서 만들지 않기로 한 것과 같은 이유다(__init__ 주석 참고). 화면이 목록을
        보여주려고 이 저장소를 읽는 것만으로 그렇게 되면 안 된다."""
        return os.path.exists(self.path)

    def recent_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        """최근 AI 실행 이력. "어젯밤에 AI가 뭘 했지"에 답하기 위한 것이다.

        상태 표시줄 메시지는 흘러가 버리고, 실행 로그는 글줄이라 어느 매크로가 얼마나
        걸렸는지·왜 실패했는지를 훑을 수 없다."""
        if not self._has_data():
            return []
        capped = max(1, min(int(limit or 50), 500))
        with self._lock, self._connection() as conn:
            rows = conn.execute(
                """SELECT run_id, workflow_id, workflow_fingerprint, status,
                          started_at, finished_at, duration_seconds,
                          checkpoint_count, decision_count, retry_count,
                          failure_category, failure_signature
                   FROM run_events
                   ORDER BY COALESCE(started_at, finished_at, 0) DESC
                   LIMIT ?""",
                (capped,),
            ).fetchall()
        return [
            {
                "run_id": row["run_id"],
                "workflow_id": row["workflow_id"],
                "workflow_fingerprint": row["workflow_fingerprint"],
                "status": row["status"],
                "started_at": row["started_at"],
                "finished_at": row["finished_at"],
                "duration_seconds": row["duration_seconds"],
                "checkpoint_count": int(row["checkpoint_count"] or 0),
                "decision_count": int(row["decision_count"] or 0),
                "retry_count": int(row["retry_count"] or 0),
                "failure_category": row["failure_category"],
                "failure_signature": row["failure_signature"],
            }
            for row in rows
        ]

    def workflow_ids(self) -> List[Dict[str, Any]]:
        """지표가 쌓인 (매크로, 지문) 조합들. 화면이 각각의 요약을 가져올 목록이다.

        usage_events와 run_events 어느 쪽에만 있어도 잡는다 - 만들기만 하고 아직
        안 돌린 워크플로도 "만드는 데 얼마 썼는지"는 보여줘야 한다."""
        if not self._has_data():
            return []
        with self._lock, self._connection() as conn:
            rows = conn.execute(
                """SELECT MIN(workflow_id) AS workflow_id,
                          workflow_fingerprint, MAX(seen) AS last_seen
                   FROM (
                       SELECT workflow_id, workflow_fingerprint, created_at AS seen
                       FROM usage_events WHERE workflow_id IS NOT NULL
                       UNION ALL
                       SELECT workflow_id, workflow_fingerprint,
                              COALESCE(started_at, finished_at) AS seen
                       FROM run_events WHERE workflow_id IS NOT NULL
                   )
                   GROUP BY workflow_id COLLATE NOCASE, workflow_fingerprint
                   ORDER BY last_seen DESC""",
            ).fetchall()
        return [
            {
                "workflow_id": row["workflow_id"],
                "workflow_fingerprint": row["workflow_fingerprint"],
                "last_seen": row["last_seen"],
            }
            for row in rows
        ]

    def overview(self, run_limit: int = 50, workflow_limit: int = 30) -> Dict[str, Any]:
        """화면 하나가 필요한 것을 한 번에. 목록마다 요청을 왕복하지 않게 묶었다."""
        if not self._has_data():
            return {"has_data": False, "runs": [], "workflows": []}
        workflows = []
        for item in self.workflow_ids()[:max(1, int(workflow_limit or 30))]:
            # workflow_ids groups NULL fingerprints separately.  The public summary API uses
            # fingerprint=None to mean "all versions", so make this overview row explicitly
            # match NULL or it duplicates every fingerprint's totals in the unknown-version row.
            summary = self.workflow_summary(
                item["workflow_id"], item["workflow_fingerprint"], exact_fingerprint=True)
            summary["last_seen"] = item["last_seen"]
            workflows.append(summary)
        return {
            "has_data": True,
            "runs": self.recent_runs(run_limit),
            "workflows": workflows,
        }

    def workflow_summary(
        self, workflow_id: str, fingerprint: Optional[str] = None, *,
        exact_fingerprint: bool = False,
    ) -> Dict[str, Any]:
        # Windows save names are case-insensitive. MCP callers may send the same file using a
        # different case, and splitting those rows makes both the activity list and economics lie.
        where = "workflow_id COLLATE NOCASE = ?"
        params: list[Any] = [workflow_id]
        if fingerprint:
            where += " AND workflow_fingerprint = ?"
            params.append(fingerprint)
        elif exact_fingerprint:
            where += " AND workflow_fingerprint IS NULL"
        if not self._has_data():
            # **읽기만 해도 DB가 생기던 자리다.** 형제 함수들(recent_runs·workflow_ids·
            # overview)은 모두 이 확인을 하는데 여기만 빠져 있어서, AI를 한 번도 안 쓴
            # 사용자가 요약을 한 번 조회하는 것만으로 데이터 폴더에 sqlite가 생겼다(실측).
            # 생성자에서 DB를 안 만들기로 한 것과 같은 약속이다(__init__ 주석 참고).
            usage: List[Any] = []
            runs: Dict[str, Any] = {
                "runs": 0, "successes": 0, "average_duration": None,
                "checkpoints": 0, "local_screenshots": 0, "local_ocr_calls": 0,
            }
            return self._summary_from(workflow_id, fingerprint, usage, runs)
        with self._lock, self._connection() as conn:
            usage = conn.execute(
                f"""SELECT phase, COUNT(*) AS events,
                    COUNT(DISTINCT CASE
                        WHEN run_id IS NOT NULL AND run_id <> '' THEN 'run:' || run_id
                        WHEN session_id IS NOT NULL AND session_id <> '' THEN 'session:' || session_id
                        ELSE 'event:' || event_id
                    END) AS samples,
                    SUM(input_tokens + output_tokens + image_tokens) AS tokens,
                    SUM(input_tokens) AS input_tokens,
                    SUM(output_tokens) AS output_tokens,
                    SUM(cached_input_tokens) AS cached_input_tokens,
                    SUM(image_tokens) AS image_tokens,
                    SUM(image_pixels) AS image_pixels,
                    SUM(image_count) AS images, SUM(agent_turns) AS turns,
                    SUM(ai_calls) AS calls, SUM(recovery_calls) AS recoveries
                    FROM usage_events WHERE {where} GROUP BY phase""",
                params,
            ).fetchall()
            runs = conn.execute(
                f"""SELECT COUNT(*) AS runs,
                    SUM(CASE WHEN status IN ('completed','succeeded') THEN 1 ELSE 0 END) AS successes,
                    AVG(duration_seconds) AS average_duration,
                    SUM(checkpoint_count) AS checkpoints,
                    SUM(local_screenshot_count) AS local_screenshots,
                    SUM(local_ocr_calls) AS local_ocr_calls
                    FROM run_events WHERE {where}""",
                params,
            ).fetchone()
        return self._summary_from(workflow_id, fingerprint, usage, runs)

    def _summary_from(self, workflow_id: str, fingerprint: Optional[str],
                      usage: Any, runs: Any) -> Dict[str, Any]:
        """읽어온 행들을 화면·AI가 쓰는 요약 모양으로 만든다.

        DB가 아직 없을 때도 **같은 모양**을 돌려주려고 따로 뺐다 - 모양이 달라지면
        부르는 쪽이 "아직 자료 없음"과 "자료를 못 읽음"을 구별하지 못한다."""
        phases = {
            row["phase"]: {
                "events": int(row["events"] or 0), "tokens": int(row["tokens"] or 0),
                "average_tokens": round(
                    int(row["tokens"] or 0) / max(1, int(row["samples"] or 0)), 3),
                "samples": int(row["samples"] or 0),
                "input_tokens": int(row["input_tokens"] or 0),
                "output_tokens": int(row["output_tokens"] or 0),
                "cached_input_tokens": int(row["cached_input_tokens"] or 0),
                "image_tokens": int(row["image_tokens"] or 0),
                "image_pixels": int(row["image_pixels"] or 0),
                "images": int(row["images"] or 0), "agent_turns": int(row["turns"] or 0),
                "ai_calls": int(row["calls"] or 0), "recovery_calls": int(row["recoveries"] or 0),
            }
            for row in usage
        }
        result = {
            "workflow_id": workflow_id,
            "workflow_fingerprint": fingerprint,
            "phases": phases,
            "runs": int(runs["runs"] or 0),
            "successful_runs": int(runs["successes"] or 0),
            "average_duration_seconds": round(float(runs["average_duration"] or 0.0), 3),
            "checkpoint_count": int(runs["checkpoints"] or 0),
            "local_screenshot_count": int(runs["local_screenshots"] or 0),
            "local_ocr_calls": int(runs["local_ocr_calls"] or 0),
        }
        creation = phases.get("creation", {}).get("tokens", 0)
        direct = phases.get("direct_baseline", {})
        replay = phases.get("replay", {})
        recovery = phases.get("recovery", {})
        direct_samples = direct.get("samples", 0)
        replay_samples = replay.get("samples", 0)
        direct_avg = direct.get("tokens", 0) / direct_samples if direct_samples else 0.0
        replay_avg = replay.get("tokens", 0) / replay_samples if replay_samples else 0.0
        recovery_avg = recovery.get("tokens", 0) / replay_samples if replay_samples else 0.0
        expected_replay = replay_avg + recovery_avg
        if not direct_samples or not replay_samples:
            # 관측하지 않은 재생 비용을 0으로 간주하면 첫 재생 전부터 "100% 절약"과
            # 가짜 손익분기점이 나온다. 표본이 생길 때까지는 판단 불가가 정답이다.
            result["economics"] = {
                "creation_tokens": round(float(creation), 3),
                "first_direct_tokens": round(float(direct_avg), 3) if direct_samples else None,
                "direct_tokens_per_run": round(float(direct_avg), 3) if direct_samples else None,
                "replay_tokens_per_run": round(float(expected_replay), 3) if replay_samples else None,
                "mature_token_saving_percent": None,
                "break_even_additional_runs": None,
                "break_even_possible": False,
                "insufficient_data": "direct_baseline" if not direct_samples else "replay",
            }
        else:
            result["economics"] = self.calculate_break_even(
                creation_cost=creation, first_direct_cost=direct_avg,
                direct_cost_per_run=direct_avg, replay_cost_per_run=expected_replay,
            )
        result["economics"].update({
            "direct_samples": int(direct_samples),
            "replay_samples": int(replay_samples),
        })
        return result

    @staticmethod
    def calculate_break_even(
        *, creation_cost: float, first_direct_cost: float,
        direct_cost_per_run: float, replay_cost_per_run: float,
    ) -> Dict[str, Any]:
        values = [creation_cost, first_direct_cost, direct_cost_per_run, replay_cost_per_run]
        if any(not math.isfinite(float(value or 0)) or float(value or 0) < 0 for value in values):
            raise ValueError("cost values must be finite and non-negative")
        creation = float(creation_cost or 0)
        first_direct = float(first_direct_cost or 0)
        direct = float(direct_cost_per_run or 0)
        replay = float(replay_cost_per_run or 0)
        denominator = direct - replay
        if creation <= first_direct:
            additional = 0
        elif denominator <= 0:
            additional = None
        else:
            additional = int(math.ceil((creation - first_direct) / denominator))
        mature_saving = None if direct <= 0 else round((1.0 - replay / direct) * 100.0, 2)
        return {
            "creation_tokens": round(creation, 3),
            "first_direct_tokens": round(first_direct, 3),
            "direct_tokens_per_run": round(direct, 3),
            "replay_tokens_per_run": round(replay, 3),
            "mature_token_saving_percent": mature_saving,
            "break_even_additional_runs": additional,
            "break_even_possible": additional is not None,
        }
