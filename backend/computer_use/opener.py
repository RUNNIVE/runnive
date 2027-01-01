# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""기록 열기 — 출처 고르기 → 섬 읽기 → 어댑터 → IR(메모리) → 단계·작업 → 이름 → 덮개 → 화면용 모양.

디스크에 남는 것은 사용자 편집(records/<id>.json의 overlay)뿐이다. IR·작업·자동 이름·그림·입력 값은
메모리에만 있고, 최근에 연 기록 3개까지만 들고 있다가 10분 쓰지 않으면 비운다(설계 4·10.5절).
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import analysis as an
from . import antigravity_db
from . import labels, overlay
from .ir import ADAPTERS, make_adapter, media
from .ir.model import IR_VERSION, TraceIR
from .scanner import HUGE_LINE, open_source, source_size
from .sources import CodexSource

WHOLE_LIMIT = 48 << 20          # 이보다 작은 파일은 통째로 읽는다(섬 밖의 맥락도 들어온다)
OPEN_BUDGET = 768 << 20         # 열기 한 번에 읽는 상한(섬 지도가 없을 때의 안전판)
TAIL_LIMIT = 64 << 20           # 스캔이 아직 닿지 않은 끝부분
CACHE_SIZE = 3
CACHE_TTL = 600.0


def versions(provider: str) -> Dict[str, int]:
    return {"ir": IR_VERSION, "parser": ADAPTERS[provider].version, "segmenter": an.SEGMENTER_VERSION,
            "labeler": labels.LABELER_VERSION}


# ---------------------------------------------------------------- 읽기
def _merge(spans: List[List[int]]) -> List[List[int]]:
    out: List[List[int]] = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def _iter_whole(handle, budget: dict):
    pos, carry, skipping = 0, b"", False
    while budget["left"] > 0:
        chunk = handle.read(min(8 << 20, budget["left"]))
        if not chunk:
            break
        budget["left"] -= len(chunk)
        data = carry + chunk
        last = data.rfind(b"\n")
        if last < 0:
            if skipping or len(data) > HUGE_LINE:
                skipping, pos, carry = True, pos + len(data), b""
            else:
                carry = data
            continue
        usable, carry = data[:last + 1], data[last + 1:]
        start = pos
        if skipping:
            cut = usable.find(b"\n") + 1
            start += cut
            usable = usable[cut:]
            skipping = False
        for line in usable.split(b"\n")[:-1]:
            yield start, start + len(line) + 1, line
            start += len(line) + 1
        pos = start
        if len(carry) > HUGE_LINE:
            skipping, pos, carry = True, pos + len(carry), b""
    if budget["left"] <= 0:
        budget["partial"] = True


def _iter_spans(handle, spans, budget: dict):
    for s, e in spans:
        if budget["left"] <= 0:
            budget["partial"] = True
            return
        if s > 0:
            handle.seek(s - 1)
            if handle.read(1) != b"\n":
                raise ValueError("island_moved")      # 파일이 다시 쓰였다 - 통째 읽기로
        handle.seek(s)
        data = handle.read(min(e - s, budget["left"]))
        budget["left"] -= len(data)
        start = s
        for line in data.split(b"\n")[:-1]:         # 끝의 덜 쓰인 줄은 버린다
            if len(line) < HUGE_LINE:
                yield start, start + len(line) + 1, line
            start += len(line) + 1


class RecordOpener:
    def __init__(self, store, clock: Callable[[], float] = time.time):
        self.store = store
        self.clock = clock
        self.cache: "OrderedDict[str, dict]" = OrderedDict()
        self.lock = threading.RLock()

    # ---------------------------------------------------------------- 메모리
    def clear(self):
        with self.lock:
            self.cache.clear()

    def sweep(self):
        now = time.monotonic()
        with self.lock:
            for rid in [k for k, v in self.cache.items() if now - v["used"] > CACHE_TTL]:
                self.cache.pop(rid, None)

    def forget(self, record_id: str):
        with self.lock:
            self.cache.pop(record_id, None)

    # ---------------------------------------------------------------- 출처
    @staticmethod
    def _sources(entry: dict) -> Tuple[List[Tuple[str, str]], str]:
        refs = [r for r in entry.get("source_refs", []) if os.path.exists(r["path"])]
        own = [r for r in refs if r["role"] == "own"]
        chosen = own[:1] or refs[:1]
        return [(r["path"], r["role"]) for r in chosen], (chosen[0]["role"] if chosen else "none")

    @staticmethod
    def _signature(paths) -> Tuple:
        sig = []
        for path, _role in paths:
            try:
                if path.lower().endswith(".db"):
                    sig.append((path, antigravity_db.stamp(path)))
                    continue
                st = os.stat(path)
                sig.append((path, st.st_size, st.st_mtime_ns))
            except OSError:
                sig.append((path, None, None))
        return tuple(sig)

    # ---------------------------------------------------------------- 열기
    def build(self, entry: dict, rec: dict, cursors, owners: dict) -> dict:
        """IR + 자동 분석(덮개 전). 같은 원본이면 메모리 것을 다시 쓴다."""
        rid = entry["record_id"]
        paths, role = self._sources(entry)
        show_work = bool((rec.get("overlay") or {}).get("show_work"))       # 명령·파일만 한 요청도 작업으로
        sig = (self._signature(paths), tuple(sorted(versions(entry["provider"]).items())), show_work)
        with self.lock:
            hit = self.cache.get(rid)
            if hit and hit["sig"] == sig:
                hit["used"] = time.monotonic()
                self.cache.move_to_end(rid)
                return hit
        started = time.monotonic()
        ir = TraceIR(rid, entry["provider"], entry["session_id"])
        budget = {"left": OPEN_BUDGET, "partial": False}
        read_bytes = 0
        for path, src_role in paths:
            if callable(cursors):
                cursors = cursors()      # 메모리에 분석이 있으면 커서 파일을 읽지 않는다(검토·근거 요청마다 읽던 것)
            read_bytes += self._read_file(ir, entry, path, src_role, rec, cursors, budget)
        self._drop_copies(ir, entry, owners, role)
        result = an.analyze(ir, include_work=True if show_work else None)
        holder = {"sig": sig, "ir": ir, "analysis": result, "used": time.monotonic(),
                  "analyzed_at": self.clock(), "source_role": role, "partial": budget["partial"],
                  "stats": dict(ir.stats, bytes_read=read_bytes, ms=int((time.monotonic() - started) * 1000),
                                events=len(ir.events), files=len(paths))}
        with self.lock:
            self.cache[rid] = holder
            self.cache.move_to_end(rid)
            while len(self.cache) > CACHE_SIZE:
                self.cache.popitem(last=False)
        return holder

    def _read_file(self, ir, entry, path, role, rec, cursors, budget) -> int:
        provider = entry["provider"]
        if provider == "antigravity":
            reader = antigravity_db.Steps(path, antigravity_db.stamp(path))
            adapter = make_adapter(provider, ir)
            try:
                for row in reader.rows:
                    ir.stats["lines"] += 1
                    idx = row["idx"]
                    adapter.feed(row, path, idx, idx + 1)
                adapter.finish()
            finally:
                reader.rows.close()
            return reader.used
        size = source_size(path)
        cursor = (cursors.get("files") or {}).get(path) or {}
        spans = None
        if size > WHOLE_LIMIT:
            islands = [list(s) for s in (rec.get("islands") or {}).get(path, [])]
            offset = cursor.get("offset", 0)
            if islands or offset:
                if offset < size:
                    islands.append([offset, min(size, offset + TAIL_LIMIT)])
                    if size - offset > TAIL_LIMIT:
                        budget["partial"] = True
                spans = _merge(islands)
        left_before = budget["left"]
        with open_source(path) as handle:
            identity = None
            if provider == "codex":
                identity = CodexSource().identify(handle.readline(HUGE_LINE), for_open=True)
                handle.seek(0)
            adapter = make_adapter(provider, ir, identity)
            if provider == "codex" and role == "copy":
                # 사본 파일에서 부모 기록을 열 때: fork 규칙이 사본 줄을 못 가른 경우(새 시각으로 복사)도 있으니
                # 그 파일 세션의 줄도 받고, 아래 _drop_copies가 호출 번호 주인으로 턴을 고른다.
                own_session = (identity or {}).get("session_id")
                adapter.line_session = (lambda obj, _f=adapter.line_session, _o=own_session, _s=entry["session_id"]:
                                        _s if _f(obj) in (_o, _s) else _f(obj))
            try:
                lines = _iter_spans(handle, spans, budget) if spans is not None else _iter_whole(handle, budget)
                self._feed(adapter, lines, path, ir)
            except ValueError:
                handle.seek(0)
                budget["left"] = left_before
                fresh = make_adapter(provider, ir, identity)
                ir.__init__(ir.record_id, ir.provider, ir.session_id)
                self._feed(fresh, _iter_whole(handle, budget), path, ir)
                adapter = fresh
            adapter.finish()
        return left_before - budget["left"]

    @staticmethod
    def _feed(adapter, lines, path, ir):
        for start, end, line in lines:
            ir.stats["lines"] += 1
            if not line or not adapter.wanted(line):
                if b'"thinking"' in line or b'"Reasoning"' in line:
                    ir.stats["skipped_thinking"] += 1
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                adapter.feed(obj, path, start, end)

    @staticmethod
    def _drop_copies(ir: TraceIR, entry: dict, owners: dict, role: str):
        """호출 번호 주인이 다른 기록인 턴(fork 사본)은 버린다. 사본 파일에서 열었으면 이 기록이 주인인 턴만 남긴다."""
        rid = entry["record_id"]
        turn_owner: Dict[str, set] = {}
        for ev in ir.events:
            if ev.get("cu"):
                base = ev["call"]
                turn_owner.setdefault(ev["turn_id"], set()).add(owners.get(base, rid))

        def keep(turn_id):
            found = turn_owner.get(turn_id)
            if not found:
                return role != "copy" or entry["provider"] != "codex"
            return found == {rid}

        before = len(ir.events)
        ir.drop_turns(keep)
        ir.stats["copies_dropped"] += before - len(ir.events)

    # ---------------------------------------------------------------- 덮개 + 이름 → 화면용
    def view(self, holder: dict, rec: dict) -> Dict[str, Any]:
        ov = rec.get("overlay") or {}
        overrides = list(ov.get("segment_overrides") or [])
        tasks, not_applied = overlay.apply(holder["analysis"], holder["ir"].record_id, overrides)
        labels.label_all({"tasks": tasks}, holder["ir"].plans)
        values = labels.record_values(s for t in tasks for s in t["steps"])
        for task in tasks:
            task["name"] = task["user_name"] or task["auto_name"]
            task["name_source"] = "user" if task["user_name"] else task["auto_name_source"]
        holder["tasks"] = tasks
        holder["values"] = values
        return {"tasks": tasks, "not_applied": not_applied, "overrides": overrides}


# ---------------------------------------------------------------- 화면용 모양(값은 가린다)
def public_task(task: dict) -> Dict[str, Any]:
    return {k: task.get(k) for k in ("id", "number", "turn_index", "name", "name_source", "auto_name", "app",
                                     "core_count", "folded_count", "folded_counts", "outcome", "repeat", "human",
                                     "external", "irreversible", "start", "end", "unfolded", "surfaces")} | {
        "first_step": task["steps"][0]["id"], "last_step": task["steps"][-1]["id"]}


def public_step(step: dict, values: List[str], first: bool) -> Dict[str, Any]:
    value = None
    inputs = [e for e in step["events"] if e["kind"] in ("text.input", "clipboard.write")]
    if inputs:
        text = inputs[0].get("text")
        length = len(text) if isinstance(text, str) else None
        value = {"length": length, "source": step.get("value_source"),
                 "revealable": step.get("value_source") not in ("secret_like", "unknown") and length is not None,
                 "native_id": inputs[0]["native_id"]}
    raw = [{"native_id": e["native_id"], "kind": e["kind"], "tool": e.get("tool"), "at": e.get("at"),
            "outcome": e.get("outcome"), "error_kind": e.get("error_kind"), "media": len(e.get("media") or []),
            "surface": e.get("surface"), "op": e.get("op"), "status": e.get("status"), "dur_ms": e.get("dur_ms"),
            "ref_state": e.get("ref_state")}
           for e in step["events"]]
    return {"id": step["id"], "role": step["role"], "type": step["type"], "label": labels.step_label(step, values),
            "detail": labels.step_detail(step, values), "app": step.get("app"), "at": step.get("at"),
            "end": step.get("end"), "outcome": step.get("outcome"), "effect": step.get("effect"),
            "irreversible": bool(step.get("irreversible")), "human_reason": step.get("human_reason"),
            "folded": step["role"] in an.FOLD_ROLES, "value": value, "raw": raw, "can_split": not first,
            "has_point": any(e.get("point") for e in step["events"])}


def find_media(ir: TraceIR, step: dict, which: str) -> Optional[Tuple[dict, dict]]:
    """단계 앞(which=before)·뒤(after) 화면 그림. 관찰 단계는 자기 그림."""
    events = ir.events
    own = [(e, m) for e in step["events"] for m in e.get("media") or []]
    if step["role"] in ("observe", "verify", "explore") and own:
        return own[0] if which == "before" else own[-1]
    if not step["events"]:
        return None
    first, last = step["events"][0]["seq"], step["events"][-1]["seq"]
    turn = step["events"][0]["turn_id"]
    if which == "before":
        for e in reversed(events):
            if e["seq"] < first and e["turn_id"] == turn and e.get("media"):
                return e, e["media"][-1]
        return None
    if own:
        return own[-1]
    for e in events:
        if e["seq"] > last and e["turn_id"] == turn and e.get("media"):
            return e, e["media"][0]
    return None


def read_thumbnail(ref: dict, point=None, point2=None) -> Optional[bytes]:
    with open_source(ref["path"]) as handle:
        handle.seek(ref["start"])
        line = handle.read(ref["end"] - ref["start"])
    return media.thumbnail(line.rstrip(b"\r\n"), ref["index"], point, point2)
