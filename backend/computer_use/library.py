# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""서버가 쓰는 창구 — 켜기·끄기, 백그라운드 스캔, 목록, 덮개(이름·숨김·열어 봄), 지우기, 원본 위치 열기.

제목은 **메모리에서만** 만든다(사용자 이름만 저장). provider에서 온 글(세션 제목·첫 요청)은 디스크에 두지 않는다.
"""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

from . import sources as src
from . import outside, reask, zipped
from .scanner import Scanner, open_source, source_size
from .store import CUStore
from . import opener as op_mod
from . import overlay as overlay_mod
from .labels import contains_typed
from . import review as review_mod

SCAN_INTERVAL = 60.0
FIRST_DELAY = 30.0
TITLE_WINDOW = 256 << 10
# 제목에서 가리는 것 → 대신 적는 글. ●●●로만 바꾸면 화면이 깨진 것처럼 보여(2026-12-27 사용자 지적) 무엇을 가렸는지 적는다.
_TITLE_MASKS = [
    (re.compile(r"https?://\S+"), "(웹 주소)"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "(이메일)"),
    # 전화·주민등록·카드·계좌처럼 이어 적은 번호와 7자리가 넘는 숫자. 날짜(2026-12-24)와 계산할 숫자(1234)는 그대로 둔다.
    (re.compile(r"(?<!\d)(?:0\d{1,2}[-. ]\d{3,4}[-. ]\d{4}|\d{6}-\d{7}|\d{4}[- ]\d{4}[- ]\d{4}(?:[- ]\d{1,4})?|\d{2,6}-\d{2,6}-\d{4,}|\d{7,})(?!\d)"),
     "(가린 번호)"),
    (re.compile(r"\b[A-Za-z0-9_\-]{20,}\b"), "(가린 값)"),
]
# 이런 말이 있는 제목에서는 4자리 이상 숫자를 모두 가린다 - 비밀번호·인증번호일 수 있다.
_CODE_WORDS = re.compile(r"비밀\s*번호|비번|암호|패스워드|인증|보안\s*코드|핀\s*번호|계좌|카드|전화|휴대폰|연락처|주민|여권|"
                         r"\b(?:password|passcode|passwd|pw|pwd|pin|otp|code|cvc|cvv|token|secret|account|phone)\b", re.I)
_CODE_NUMBER = re.compile(r"\d{4,}")


def _clean_title(text: str, limit: int = 200) -> Optional[str]:
    first = text.strip().splitlines()[0].strip() if text and text.strip() else ""
    first = re.sub(r"\\+(?=[#*_`>\-\[\]]|$)", "", first).lstrip("# ")     # 마크다운 꾸밈 글자(\# 제목\)는 제목이 아니다
    code = bool(_CODE_WORDS.search(first))
    left = first
    for pattern, shown in _TITLE_MASKS + ([(_CODE_NUMBER, "(가린 번호)")] if code else []):
        first = pattern.sub(shown, first)
        left = pattern.sub("", left)
    first = re.sub(r"\s+", " ", first).strip()
    if len(left.strip()) < 2:           # 가린 것뿐이면 제목으로 쓰지 않는다
        return None
    return first if len(first) <= limit else first[:limit].rstrip()


class CULibrary:
    def __init__(self, data_dir: str, *, busy: Callable[[], bool] = lambda: False,
                 on_change: Callable[[], None] = lambda: None, env=os.environ, clock=time.time):
        self.store = CUStore(os.path.join(data_dir, "computer_use"))
        self.scanner = Scanner(self.store, clock=clock, env=env)
        self.busy = busy
        self.on_change = on_change
        self.env = env
        self._titles: Dict[str, tuple] = {}
        self._review_history: Dict[str, Dict[str, List[dict]]] = {}      # 검토에서 고른 것 되돌리기(메모리에만)
        self._thread: Optional[threading.Thread] = None
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._scan_lock = threading.Lock()
        self._last_error: Optional[str] = None
        self.opener = op_mod.RecordOpener(self.store, clock=clock)      # 4.2 열기(메모리 전용)
        self._marks: Optional[Dict[str, Dict[str, List[str]]]] = None   # 기록 → 작업 → 단계 지문(비슷한 일 찾기)

    # ---------------------------------------------------------------- 켜기·끄기·스캔
    def settings(self) -> Dict[str, Any]:
        return self.store.load_settings()

    def enable(self, providers: Optional[Dict[str, bool]] = None, range_days: Optional[int] = None):
        with self.store.lock:
            s = self.store.load_settings()
            s["enabled"] = True
            if providers:
                s["providers"].update({k: bool(v) for k, v in providers.items() if k in src.SOURCES})
            if range_days is not None:
                s["range_days"] = None if int(range_days) <= 0 else int(range_days)
            self.store.save_settings(s)
        self.start_background(delay=0)
        return self.status()

    def disable(self, forget_index: bool = False, trash: Callable[[str], None] = None):
        with self.store.lock:
            s = self.store.load_settings()
            s["enabled"] = False
            self.store.save_settings(s)
        self._stop.set()
        self._wake.set()
        with self.store.lock:
            self.scanner.close_held()
        self.opener.clear()             # 끄면 메모리의 IR·입력 값도 비운다
        if forget_index and trash:
            # 목록만 휴지통으로(원본 대화는 그대로). 설정 파일은 '꺼짐'을 기억해야 하므로 다시 쓴다.
            with self.store.lock:
                trash(self.store.root)
                self.store.save_settings(s)
            self._titles.clear()
        self.on_change()
        return self.status()

    def start_background(self, delay: float = FIRST_DELAY):
        if not self.settings().get("enabled"):
            return
        if self._thread and self._thread.is_alive():
            self._wake.set()
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, args=(delay,), daemon=True, name="cu-scanner")
        self._thread.start()

    def request_scan(self):
        if self.settings().get("enabled"):
            self.start_background(delay=0)
            self._wake.set()

    def _loop(self, delay: float):
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadPriority(ctypes.windll.kernel32.GetCurrentThread(), -1)
        except Exception:
            pass
        if delay and self._wake.wait(delay):
            self._wake.clear()
        while not self._stop.is_set():
            settings = self.settings()
            if not settings.get("enabled"):
                return
            if self.busy():
                self._wake.wait(5.0)        # 매크로 실행 중에는 디스크·CPU를 뺏지 않는다
                self._wake.clear()
                continue
            unfinished = self.scan_once()
            self.opener.sweep()
            wait = 0.5 if unfinished else SCAN_INTERVAL
            if self._wake.wait(wait):
                self._wake.clear()

    def scan_once(self) -> bool:
        with self._scan_lock:
            try:
                summary = self.scanner.scan(settings=self.settings(), should_stop=lambda: self._stop.is_set() or self.busy())
                self._last_error = None
            except Exception as exc:      # 스캐너가 앱을 넘어뜨리면 안 된다 - 알리고 다음에 다시
                self._last_error = f"{type(exc).__name__}: {exc}"[:200]
                return False
        if self._stop.is_set():
            self.scanner.close_held()     # 끄는 사이 돌던 찾기가 남긴 손잡이
        if summary["records_touched"] or summary["files_read"]:
            self.on_change()
        return summary["unfinished"]

    def status(self) -> Dict[str, Any]:
        s = self.settings()
        p = dict(self.scanner.progress)
        p.pop("errors", None)
        roots = {}
        for source in src.all_sources():
            roots[source.provider] = [{"path": r, "exists": os.path.isdir(r)} for r in source.roots(self.env)]
        return {"enabled": bool(s.get("enabled")), "providers": s["providers"], "range_days": s.get("range_days"),
                "progress": p, "roots": roots, "rebuilt": self.store.rebuilt, "error": self._last_error,
                "error_files": max(p.get("unreadable", 0), len(self.scanner.progress.get("errors") or {})),
                "hidden_work": self._hidden_work(self.store.load_index())}

    @staticmethod
    def _hidden_work(index, provider="", hidden=False):
        """'명령·파일만 한 기록 N개 보기'의 N - 눌렀을 때 정말 나올 것만(지금 고른 AI, 사용자가 감추지 않은 것)."""
        return sum(1 for e in index["records"].values() if e.get("work_count") and not e.get("acting_count")
                   and (not provider or e["provider"] == provider) and (hidden or not e.get("hidden")))

    # ---------------------------------------------------------------- 목록·머리
    def _public(self, entry: dict, record: Optional[dict] = None) -> dict:
        record = record if record is not None else self.store.load_record(entry["record_id"])
        overlay = record.get("overlay") or {}
        out = {k: entry.get(k) for k in ("record_id", "provider", "session_id", "kind", "parent", "forked_from",
                                          "format", "first_cu_at", "last_cu_at", "last_write_at", "cu_count",
                                          "acting_count", "cu_kinds", "apps", "activity", "status", "readable", "reason")}
        out["work_count"] = entry.get("work_count", 0)
        out["observe_only"] = not out["work_count"] and entry.get("acting_count", 0) == 0
        out["hidden"] = bool(overlay.get("hidden"))
        out["title"], out["title_source"] = self.title_for(entry, overlay)
        out["source_refs"] = [dict(r, exists=os.path.exists(r["path"])) for r in entry.get("source_refs", [])]
        return out

    def list(self, *, q: str = "", provider: str = "", todo: bool = False, hidden: bool = False,
             observe_only: bool = False, include_work: bool = False, offset: int = 0, limit: int = 50) -> Dict[str, Any]:
        index = self.store.load_index()
        rows = []
        for entry in index["records"].values():
            if provider and entry["provider"] != provider:
                continue
            if not (entry.get("acting_count") or (include_work and entry.get("work_count"))
                    or (observe_only and entry.get("cu_count"))):
                continue
            rows.append(entry)
        rows.sort(key=lambda e: -(e.get("last_cu_at") or e.get("last_write_at") or 0))
        out = []
        for entry in rows:
            pub = self._public(entry)
            if pub["hidden"] and not hidden:
                continue
            if todo and pub["status"] not in ("new", "recording"):
                continue
            if q:
                hay = " ".join([pub["title"] or "", " ".join(pub["apps"] or []), pub["format"].get("product") or ""]).lower()
                if q.lower() not in hay:
                    continue
            out.append(pub)
        hidden_observe = sum(1 for e in index["records"].values() if e.get("cu_count") and e.get("acting_count", 0) == 0
                             and (not provider or e["provider"] == provider) and (hidden or not e.get("hidden")))
        return {"records": out[offset:offset + limit], "total": len(out),
                "hidden_work": 0 if include_work else self._hidden_work(index, provider, hidden),
                "observe_only_count": hidden_observe if not observe_only else 0}

    records = list

    def get(self, record_id: str) -> Dict[str, Any]:
        entry = self.store.load_index()["records"].get(record_id)
        if not entry:
            raise KeyError(record_id)
        return self._public(entry)

    def update(self, record_id: str, *, title: Any = ..., hidden: Any = ..., opened: Any = ...,
               show_work: Any = ...):
        with self.store.lock:
            index = self.store.load_index()
            entry = index["records"].get(record_id)
            if not entry:
                raise KeyError(record_id)
            rec = self.store.load_record(record_id)
            overlay = rec.setdefault("overlay", {})
            if title is not ...:
                text = (title or "").strip()
                if len(text) > 80:
                    raise ValueError("이름은 80자까지입니다")
                if text:
                    overlay["title"] = text
                else:
                    overlay.pop("title", None)
                self._titles.pop(record_id, None)
                self._review_history.pop(record_id, None)
            if hidden is not ...:
                overlay["hidden"] = bool(hidden)
                entry["hidden"] = bool(hidden)       # 개수를 셀 때 기록 파일을 모두 열지 않게 목록에도 둔다
                self.store.save_index(index)
            if show_work is not ...:
                overlay["show_work"] = bool(show_work)
            if opened is not ... and opened:
                overlay["opened"] = True
                if entry["status"] == "new":
                    entry["status"] = "opened"
                    self.store.save_index(index)
            self.store.save_record(record_id, rec)
        self.on_change()
        return self.get(record_id)

    def forget(self, record_id: str):
        """Ornel 쪽에서만 지운다. 묘비를 남겨 다음 스캔이 되살리지 않게 한다. 원본 대화는 그대로."""
        with self.store.lock:
            index = self.store.load_index()
            if record_id not in index["records"]:
                raise KeyError(record_id)
            index["records"].pop(record_id)
            self.store.add_tombstone(record_id)
            self.store.save_index(index)
            self.store.remove_record_file(record_id)
            self._titles.pop(record_id, None)
            self.opener.forget(record_id)
            if self._marks is not None:
                self._marks.pop(record_id, None)     # 지운 기록은 '비슷한 일' 비교에서도 빠진다
        self.on_change()
        return {"status": "forgotten", "record_id": record_id}

    def restore_forgotten(self):
        with self.store.lock:
            tombs = self.store.load_tombstones()
            for rid in list(tombs["records"]):
                self.store.remove_tombstone(rid)
            cursors = self.store.load_cursors()
            for cur in cursors["files"].values():
                cur["offset"] = 0
                cur["head_sha"] = None          # 다시 읽어야 지운 기록이 다시 잡힌다
                if "db" in cur:
                    cur["complete"] = False
            self.store.save_cursors(cursors)
        self.request_scan()
        return {"status": "restoring", "count": len(tombs["records"])}

    def reveal(self, record_id: str) -> Dict[str, Any]:
        entry = self.store.load_index()["records"].get(record_id)
        if not entry:
            raise KeyError(record_id)
        refs = [r["path"] for r in entry.get("source_refs", []) if os.path.exists(r["path"])]
        if not refs:
            return {"status": "missing"}
        path = refs[0]
        if sys.platform == "win32":
            subprocess.Popen(["explorer.exe", "/select,", os.path.normpath(path)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "revealed", "path": path}

    # ---------------------------------------------------------------- 4.2 열기 → 작업으로 보기
    def _holder(self, record_id: str):
        index = self.store.load_index()
        entry = index["records"].get(record_id)
        if not entry:
            raise KeyError(record_id)
        if entry.get("readable") is False or not any(os.path.exists(r["path"]) for r in entry.get("source_refs", [])):
            raise FileNotFoundError(record_id)
        rec = self.store.load_record(record_id)
        try:
            holder = self.opener.build(entry, rec, self.store.load_cursors, index.get("cu_owner") or {})
        except zipped.ZippedError:
            raise FileNotFoundError(record_id) from None       # 깨진 압축 기록 - '원본을 읽을 수 없습니다'로 알린다
        return entry, rec, holder

    def open_record(self, record_id: str) -> Dict[str, Any]:
        """기록을 분석해 작업 목록을 돌려준다. 디스크에는 '열어 봄'과 분석 버전만 남긴다."""
        entry, rec, holder = self._holder(record_id)
        seen_before = (rec.get("overlay") or {}).get("analysis_seen")
        now_versions = op_mod.versions(entry["provider"])
        view = self.opener.view(holder, rec)
        with self.store.lock:
            fresh = self.store.load_record(record_id)
            ov = fresh.setdefault("overlay", {})
            changed = ov.get("analysis_seen") != now_versions or not ov.get("opened")
            if (ov.get("analysis_seen") or now_versions).get("parser") != now_versions["parser"]:
                for picked in ((ov.get("promote") or {}).get("decisions") or {}).values():
                    picked.setdefault("of", "old")          # 지문 없이 고른 결정 - 지금 같은 동작인지 알 수 없다
            ov["analysis_seen"], ov["opened"] = now_versions, True
            marks = self._task_marks(view["tasks"])
            if fresh.get("task_marks") != marks:
                fresh["task_marks"] = marks
                changed = True
            if changed:
                self.store.save_record(record_id, fresh)
            self._all_marks()[record_id] = marks
            index = self.store.load_index()
            if index["records"].get(record_id, {}).get("status") == "new":
                index["records"][record_id]["status"] = "opened"
                self.store.save_index(index)
        banner = None
        if seen_before and seen_before != now_versions and view["overrides"]:
            banner = {"applied": len(view["overrides"]) - len(view["not_applied"]),
                      "not_applied": len(view["not_applied"])}
        return self._analysis_payload(entry, holder, view, banner)

    # ---------------------------------------------------------------- 비슷한 일 찾기("또 시키셨네요")
    # 다른 기록(다른 날·다른 대화)에서 AI에게 비슷한 일을 시켰는지. 작업마다 실행 단계의 모양(동작 종류·앱·
    # 대상 이름)을 이 PC에서만 쓰는 무작위 값과 섞은 지문으로만 남긴다 - 화면 글자는 저장하지 않는다.
    # 한 번이라도 연 기록끼리만 비교된다(지문은 열 때 만든다).
    SIMILAR_JACCARD = 0.6

    def _mark_salt(self) -> str:
        path = os.path.join(self.store.root, "task_marks_salt.json")
        try:
            with open(path, encoding="utf-8") as handle:
                salt = json.load(handle).get("salt")
            if isinstance(salt, str) and len(salt) >= 16:
                return salt
        except (OSError, ValueError, AttributeError):
            pass
        import secrets
        salt = secrets.token_hex(16)
        self.store._atomic_write(path, {"salt": salt})
        return salt

    def _task_marks(self, tasks) -> Dict[str, List[str]]:
        import hashlib
        salt = self._mark_salt()
        out: Dict[str, List[str]] = {}
        for task in tasks:
            keys = set()
            for st in task["steps"]:
                if st["role"] not in ("act", "failed", "retry"):
                    continue
                el = next((e.get("element") for e in st.get("events") or [] if e.get("element")), None) or {}
                raw = json.dumps([list(st.get("_sig") or (st["type"],)), el.get("name") or el.get("value")],
                                 ensure_ascii=False, default=str)
                keys.add(hashlib.sha256((salt + raw).encode("utf-8")).hexdigest()[:12])
            if len(keys) >= 2:
                out[task["id"]] = sorted(keys)
        return out

    def _all_marks(self) -> Dict[str, Dict[str, List[str]]]:
        if self._marks is None:
            self._marks = {}
            for rid in self.store.load_index().get("records", {}):
                marks = self.store.load_record(rid).get("task_marks")
                if isinstance(marks, dict) and marks:
                    self._marks[rid] = marks
        return self._marks

    def _similar_records(self, record_id: str, task_id: str) -> int:
        """이 작업과 비슷한 작업이 있는 **다른** 기록 수(겹치는 단계 2개 이상, 겹침 비율 기준 이상)."""
        mine = set((self._all_marks().get(record_id) or {}).get(task_id) or [])
        if len(mine) < 2:
            return 0
        count = 0
        for rid, marks in self._all_marks().items():
            if rid == record_id:
                continue
            for keys in marks.values():
                other = set(keys)
                both = len(mine & other)
                if both >= 2 and both / len(mine | other) >= self.SIMILAR_JACCARD:
                    count += 1
                    break
        return count

    def _analysis_payload(self, entry, holder, view, banner=None) -> Dict[str, Any]:
        tasks = view["tasks"]
        result = holder["analysis"]
        promotions = self.store.load_record(entry["record_id"]).get("promotions") or []   # 작업마다 다시 읽지 않는다
        repeats = [t["repeat"]["count"] for t in tasks if t.get("repeat")]
        summary = {
            "tasks": len(tasks), "repeats": len(repeats), "repeat_max": max(repeats) if repeats else 0,
            "folded": sum(t["folded_count"] for t in tasks), "human": sum(t["human"] for t in tasks),
            "external": sum(t["external"] for t in tasks), "irreversible": sum(t["irreversible"] for t in tasks),
            "hidden_turns": result["hidden_turns"], "observe_turns": result.get("observe_turns", 0),
            "work_turns": result.get("work_turns", 0),
            # 다시 할 수 없는 동작(기록에 내용이 없음). 작업 목록에는 없으니 수라도 알린다.
            "lost": sum(1 for r in holder["ir"].skipped if r["class"] == "impossible"),
            "surfaces": dict(sum((Counter(t.get("surfaces") or {}) for t in tasks), Counter())),
        }
        turns = []
        for turn in result["turns"]:
            ids = [t["id"] for t in tasks if t["turn_id"] == turn["id"]]
            turns.append({"index": turn["index"], "status": turn["status"], "task_ids": ids})
        return {
            "record_id": entry["record_id"], "provider": entry["provider"], "versions": op_mod.versions(entry["provider"]),
            "analyzed_at": holder["analyzed_at"], "source_role": holder["source_role"],
            "live": (entry.get("activity") or {}).get("state") in ("active", "resumed"),
            "last_write_at": entry.get("last_write_at"), "partial": holder["partial"],
            "stats": {k: holder["stats"].get(k) for k in ("bytes_read", "ms", "events", "copies_dropped")},
            "summary": summary, "turns": turns,
            "tasks": [dict(op_mod.public_task(t), promoted=self._promoted(entry["record_id"], t["id"], promotions),
                           similar=self._similar_records(entry["record_id"], t["id"]))
                      for t in tasks],
            "not_applied": [{"op": n["op"], "reason": n["reason"]} for n in view["not_applied"]],
            "edit_count": len(view["overrides"]), "banner": banner,
        }

    def _view(self, record_id: str):
        entry, rec, holder = self._holder(record_id)
        return entry, holder, self.opener.view(holder, rec)

    def task_detail(self, record_id: str, task_id: str) -> Dict[str, Any]:
        entry, holder, view = self._view(record_id)
        task = next((t for t in view["tasks"] if t["id"] == task_id), None)
        if task is None:
            raise KeyError(task_id)
        values = holder["values"]
        steps = [op_mod.public_step(s, values, first=(i == 0)) for i, s in enumerate(task["steps"])]
        for public, step in zip(steps, task["steps"]):
            public["evidence"] = {w: op_mod.find_media(holder["ir"], step, w) is not None for w in ("before", "after")}
        rep = task.get("repeat")
        if rep:
            # 반복 작업: 실행 단계를 회차로 묶어 보인다(접힌 단계는 앞 실행 단계의 회차).
            core_seen, iteration = 0, 1
            for public, step in zip(steps, task["steps"]):
                if step["role"] in ("act", "failed", "external"):
                    iteration = min(rep["count"], core_seen // rep["length"] + 1)
                    core_seen += 1
                public["iteration"] = iteration
        return dict(op_mod.public_task(task), steps=steps)

    def _step_for(self, holder, native_id: str):
        for task in holder.get("tasks") or []:
            for step in task["steps"]:
                if native_id == step["id"] or native_id in step["natives"]:
                    return step
        raise KeyError(native_id)

    def evidence(self, record_id: str, native_id: str, which: str) -> Optional[bytes]:
        """단계 앞뒤 화면 축소본(PNG). 원본 줄을 그때 다시 읽는다 - 저장·캐시하지 않는다."""
        entry, holder, _view = self._view(record_id)
        step = self._step_for(holder, native_id)
        found = op_mod.find_media(holder["ir"], step, "before" if which == "before" else "after")
        if not found:
            return None
        _event, ref = found
        point = point2 = None
        if which == "before" and step["role"] in ("act", "failed", "retry"):
            ev = next((e for e in step["events"] if e.get("point")), None)
            if ev:
                point, point2 = ev["point"], ev.get("point2")
        allowed = {r["path"] for r in entry.get("source_refs", [])}
        if ref["path"] not in allowed:
            return None
        try:
            return op_mod.read_thumbnail(ref, point, point2)
        except OSError:
            return None

    def reveal_value(self, record_id: str, native_id: str) -> Dict[str, Any]:
        _entry, holder, _view = self._view(record_id)
        step = self._step_for(holder, native_id)
        ev = next((e for e in step["events"] if e["native_id"] == native_id and e["kind"] in ("text.input", "clipboard.write")), None)
        if ev is None or not isinstance(ev.get("text"), str):
            raise KeyError(native_id)
        if step.get("value_source") == "secret_like":
            return {"status": "error", "code": "secret_like", "message": "비밀처럼 보이는 값이라 표시하지 않습니다."}
        return {"status": "ok", "value": ev["text"]}

    def edit_overlay(self, record_id: str, op: Optional[Dict[str, Any]] = None, undo: bool = False) -> Dict[str, Any]:
        """나누기·합치기·이름·펼침 편집 하나를 더하거나(op) 마지막 편집을 되돌린다(undo)."""
        entry, rec, holder = self._holder(record_id)
        warning = None
        with self.store.lock:
            rec = self.store.load_record(record_id)
            ov = rec.setdefault("overlay", {})
            ops = list(ov.get("segment_overrides") or [])
            if undo:
                if not ops:
                    raise ValueError("되돌릴 편집이 없습니다")
                ops.pop()
            else:
                clean = overlay_mod.validate_op(op or {})
                current = self.opener.view(holder, rec)["tasks"]
                if not overlay_mod.anchors_exist(current, clean):
                    raise ValueError("편집할 위치를 찾지 못했습니다(기록이 변경됐을 수 있습니다)")
                if clean["op"] in ("label", "unfold"):
                    ops = [o for o in ops if not (o.get("op") == clean["op"] and o.get("anchor") == clean["anchor"])]
                if clean["op"] == "label" and clean["text"] and contains_typed(clean["text"], holder.get("values") or []):
                    warning = "이름에 AI가 입력한 값이 들어 있습니다. 이름은 저장되니 확인해 주세요."
                ops.append(clean)
                if len(ops) > overlay_mod.MAX_OPS:
                    raise ValueError("편집이 너무 많습니다")
                counts = ov.setdefault("edit_counts", {})
                counts[clean["op"]] = int(counts.get(clean["op"], 0)) + 1
            ov["segment_overrides"] = ops
            self.store.save_record(record_id, rec)
        view = self.opener.view(holder, rec)
        out = self._analysis_payload(entry, holder, view)
        out["warning"] = warning
        return out

    # ---------------------------------------------------------------- 4.3 검토 → 승격
    def _promoted(self, record_id: str, task_id: str, promotions: Optional[List[dict]] = None) -> List[Dict[str, Any]]:
        if promotions is None:
            promotions = self.store.load_record(record_id).get("promotions") or []
        return [{"as": p.get("as"), "cycles": (p.get("created") or {}).get("cycles", [])[:3],
                 "actions": len((p.get("created") or {}).get("actions", [])), "at": p.get("at"),
                 "destination": (p.get("destination") or {}).get("kind")}
                for p in promotions if task_id in (p.get("task_ids") or [])][-3:]

    def _review_state(self, record_id: str, select: Dict[str, Any]):
        entry, rec, holder = self._holder(record_id)
        self.opener.view(holder, rec)
        promote = (rec.get("overlay") or {}).get("promote") or {}
        result = review_mod.analyze(holder, select, promote, desktop=review_mod.desktop_size(),
                                    default_calibration=review_mod.default_calibration())
        return entry, holder, promote, result

    @staticmethod
    def _public_review(result: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in result.items() if k != "conversion"}

    def review(self, record_id: str, select: Dict[str, Any]) -> Dict[str, Any]:
        _entry, holder, _promote, result = self._review_state(record_id, select)
        out = self._public_review(result)
        names = [t["name"] for t in holder["tasks"] if t["id"] in result["task_ids"]]
        out["default_name"] = (names[0] if names else "AI 기록에서 만든 작업")[:60]
        stacks = self._review_stacks(record_id)
        out["can_undo"], out["can_redo"] = bool(stacks["undo"]), bool(stacks["redo"])
        return out

    def _step(self, holder, step_id):
        for task in holder.get("tasks") or []:
            for step in task["steps"]:
                if step["id"] == step_id:
                    return step
        raise KeyError(step_id)

    # 검토에서 고른 것의 되돌리기(↩·Ctrl+Z). 창 크기 재기(calibration)는 고른 것이 아니라 잰 값이라 되돌리지 않는다.
    _REVIEW_UNDO_FIELDS = ("decisions", "window_titles")
    _REVIEW_UNDO_MAX = 50

    def _review_picks(self, promote: dict) -> dict:
        return copy.deepcopy({k: promote.get(k) or {} for k in self._REVIEW_UNDO_FIELDS})

    def _review_stacks(self, record_id: str) -> Dict[str, List[dict]]:
        return self._review_history.setdefault(record_id, {"undo": [], "redo": []})

    def _save_promote(self, record_id: str, change: Callable[[dict], None]):
        with self.store.lock:
            rec = self.store.load_record(record_id)
            promote = rec.setdefault("overlay", {}).setdefault("promote", {})
            before = self._review_picks(promote)
            change(promote)
            self.store.save_record(record_id, rec)
            if self._review_picks(promote) != before:
                stacks = self._review_stacks(record_id)
                stacks["undo"] = (stacks["undo"] + [before])[-self._REVIEW_UNDO_MAX:]
                stacks["redo"] = []

    @staticmethod
    def _live_decisions(promote: dict, holder: dict) -> dict:
        """새로 고를 때, 이제 다른 동작을 가리키는 옛 결정은 지운다."""
        decisions = promote.setdefault("decisions", {})
        for step_id in review_mod.stale_decisions(holder, decisions):
            del decisions[step_id]
        return decisions

    def review_undo(self, record_id: str, select: Dict[str, Any], backwards: bool = True) -> Dict[str, Any]:
        """검토에서 마지막으로 고른 것 하나를 되돌리거나(backwards) 다시 한다. 앱을 켜 둔 동안만 기억한다."""
        source, target = ("undo", "redo") if backwards else ("redo", "undo")
        with self.store.lock:
            stacks = self._review_stacks(record_id)
            if not stacks[source]:
                return dict(self.review(record_id, select), moved=False)
            rec = self.store.load_record(record_id)
            promote = rec.setdefault("overlay", {}).setdefault("promote", {})
            stacks[target].append(self._review_picks(promote))
            promote.update(copy.deepcopy(stacks[source].pop()))
            self.store.save_record(record_id, rec)
        return dict(self.review(record_id, select), moved=True)

    def review_decide(self, record_id: str, select: Dict[str, Any], step_id: str,
                      decision: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """단계 결정 하나를 덮개에 둔다(None이면 지운다). 값·명령 글자는 저장하지 않는다."""
        _entry, rec, holder = self._holder(record_id)
        self.opener.view(holder, rec)
        step = self._step(holder, step_id)
        if decision is None:
            clean = None
        else:
            todo = outside.events_of(step) if decision.get("shell") else []
            reask_seen = None
            if decision.get("reask") is not None:
                # 그대로 재생할 수 없는 동작이 있는 단계만, 그리고 사람이 지금 초안을 연 뒤에만(seen)
                _e, _h, _p, result = self._review_state(record_id, select)
                view = next((v for v in result["steps"] if v["id"] == step_id), None)
                if view is not None and "reask" in view["options"]:
                    reask_seen = reask.seen_of(reask.draft(step, holder["ir"]))
            clean = review_mod.clean_decision(step, decision, seen=outside.step_digest(todo) if todo else None,
                                              reask_seen=reask_seen)

        def change(promote):
            decisions = self._live_decisions(promote, holder)
            if clean:
                decisions[step_id] = dict(clean, of=review_mod.step_mark(step))
            else:
                decisions.pop(step_id, None)
        self._save_promote(record_id, change)
        return self.review(record_id, select)

    def review_drop_unconvertible(self, record_id: str, select: Dict[str, Any]) -> Dict[str, Any]:
        """변환 불가 단계를 한꺼번에 '빼기'로. 이미 결정이 있는 단계(대안을 고른 것)는 그대로 둔다.
        '결정 지우기'로 하나씩 되돌릴 수 있다."""
        _entry, holder, _promote, result = self._review_state(record_id, select)
        ids = review_mod.unconvertible_open(result)

        def change(promote):
            decisions = self._live_decisions(promote, holder)
            for step_id in ids:
                decisions[step_id] = {"keep": "drop", "of": review_mod.step_mark(self._step(holder, step_id))}
        if ids:
            self._save_promote(record_id, change)
        out = self.review(record_id, select)
        out["dropped"] = len(ids)
        return out

    def review_accept_positions(self, record_id: str, select: Dict[str, Any]) -> Dict[str, Any]:
        """위치만 확인하면 되는 단계를 한꺼번에 '그대로 쓰기'로. 되돌리기 한 번이면 모두 돌아온다."""
        _entry, holder, _promote, result = self._review_state(record_id, select)
        ids = [v["id"] for v in result["steps"] if v["why"] in ("window_guess", "screen_position")]

        def change(promote):
            decisions = self._live_decisions(promote, holder)
            for step_id in ids:
                decisions[step_id] = dict(decisions.get(step_id) or {}, keep="accept", of=review_mod.step_mark(self._step(holder, step_id)))
        if ids:
            self._save_promote(record_id, change)
        return dict(self.review(record_id, select), accepted=len(ids))

    def review_calibrate(self, record_id: str, select: Dict[str, Any], app: str) -> Dict[str, Any]:
        _entry, holder, promote, result = self._review_state(record_id, select)
        title = None
        for step in [s for t in holder["tasks"] for s in t["steps"]]:
            for e in step.get("events") or []:
                win = e.get("window")
                if isinstance(win, dict) and review_mod.bridge.app_key(win.get("app")) == (app or "") and win.get("title"):
                    title = (promote.get("window_titles") or {}).get(app) or win["title"]
        if not title:
            raise review_mod.ReviewError("no_window", "이 기록에는 그 앱의 창 정보가 없습니다.")
        measured = review_mod.measure_window(title, app if str(app).lower().endswith(".exe") else "")
        if not measured:
            raise review_mod.ReviewError("window_not_found", "그 창이 지금 열려 있지 않습니다. 창을 열고 다시 누르세요.")
        if measured.get("error") == "minimized":
            raise review_mod.ReviewError("window_minimized", "창이 최소화돼 있습니다. 창을 화면에 표시하고 다시 누르세요.")
        keep = {k: measured[k] for k in ("scale", "caption_px", "border_px", "measured", "basis")}
        keep["at"] = self.store_clock()
        self._save_promote(record_id, lambda promote: promote.setdefault("calibration", {}).__setitem__(app, keep))
        return self.review(record_id, select)

    def store_clock(self) -> float:
        return time.time()

    def review_window_title(self, record_id: str, select: Dict[str, Any], app: str, title: Optional[str]) -> Dict[str, Any]:
        """저장될 창 바인딩 제목을 사람이 고친다(문서 이름 등을 빼려고). 빈 값이면 기록의 제목으로."""
        text = " ".join(str(title or "").split())[:200]

        def change(promote):
            titles = promote.setdefault("window_titles", {})
            if text:
                titles[app] = text
            else:
                titles.pop(app, None)
        self._save_promote(record_id, change)
        return self.review(record_id, select)

    def review_reveal(self, record_id: str, step_id: str, what: str) -> Dict[str, Any]:
        """명령 글자·창 제목을 한 번 보여 준다(메모리에서, 저장하지 않음)."""
        _entry, rec, holder = self._holder(record_id)
        self.opener.view(holder, rec)
        step = self._step(holder, step_id)
        if what == "command":
            todo = outside.events_of(step)
            if not todo:
                raise KeyError(step_id)
            return {"status": "ok", "command": outside.shown(todo), "count": len(todo), "seen": outside.step_digest(todo)}
        if what == "reask":
            # AI에게 다시 시킬 글의 초안 - 메모리에서 만들어 보여 주기만 한다. 고른 글은 review_decide가 받는다.
            proposal = reask.draft(step, holder["ir"])
            return {"status": "ok", **proposal, "seen": reask.seen_of(proposal)}
        if what == "window":
            win = next((e.get("window") for e in step.get("events") or [] if isinstance(e.get("window"), dict)), None)
            if not win:
                raise KeyError(step_id)
            titles = ((rec.get("overlay") or {}).get("promote") or {}).get("window_titles") or {}
            key = review_mod.bridge.app_key(win.get("app"))
            return {"status": "ok", "app": key, "title": titles.get(key) or win.get("title"), "edited": key in titles}
        raise KeyError(what)

    def review_build(self, record_id: str, select: Dict[str, Any], name: str, store) -> Dict[str, Any]:
        """저장·리허설에 쓸 것: 변환 결과, 미리보기(Script v2 검증), 컴파일한 상태 조각."""
        from .. import trace_conversion as tc
        from ..simple_workflows import SimpleWorkflowCompiler
        entry, holder, _promote, result = self._review_state(record_id, select)
        conv = result["conversion"]
        if not result["ready"]:
            raise review_mod.ReviewError("review_required", f"정하지 않은 단계가 {result['remaining']}개 있습니다.")
        clean_name = " ".join(str(name or "").split())[:60] or "AI 기록에서 만든 작업"
        # 창 사이클 이름은 사용자가 정한 이름으로(컴파일러 기본 '창 작업' 대신). 변환 결과의 사본에만.
        # 창 없는 단계 묶음은 기존 repeat(1번) 단계로 감싸 이름을 붙인다 - 실행은 같다(사이클 하나, 한 번).
        conv = copy.deepcopy(conv)
        grouped, run = [], []
        for step in conv["steps"]:
            if step.get("do") in ("in_window", "agent_decision", "wait_for", "wait_for_text", "wait_for_image", "repeat"):
                if run:
                    grouped.append({"do": "repeat", "count": 1, "steps": run})
                    run = []
                grouped.append(step)
            else:
                run.append(step)
        if run:
            grouped.append({"do": "repeat", "count": 1, "steps": run})
        blocks = [s for s in grouped if s.get("do") in ("in_window", "repeat")]
        for k, block in enumerate(blocks, 1):
            block["name"] = clean_name if len(blocks) == 1 else f"{clean_name} {k}"
        conv["steps"] = grouped
        preview = tc.preview(conv, clean_name, store)
        compiled = SimpleWorkflowCompiler(store.assets_dir).compile(
            clean_name, copy.deepcopy(conv["steps"]), inputs=copy.deepcopy(conv["inputs"]),
            metadata={"description": "AI 작업 기록에서 검토 후 만든 매크로"})
        return {"entry": entry, "result": result, "conversion": conv, "preview": preview,
                "data": compiled["data"], "name": clean_name}

    def record_promotion(self, record_id: str, built: Dict[str, Any], *, as_: str, destination: Dict[str, Any],
                         created: Dict[str, Any]):
        """승격 기록. 값·창 제목은 없다(이름·해시·버전만). 같은 작업을 다시 만들면 새 기록이 하나 더 생긴다."""
        import hashlib
        cycles = []
        for cycle in built["data"].get("cycles") or []:
            blob = json.dumps(cycle, ensure_ascii=False, sort_keys=True, default=str)
            cycles.append({"name": cycle.get("name"), "content_hash": hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]})
        entry = {
            "at": time.time(), "select": built["result"]["select"], "task_ids": built["result"]["task_ids"],
            "as": as_, "destination": destination,
            "created": {"cycles": created.get("cycles") or [c["name"] for c in cycles],
                        "cycle_hashes": [c["content_hash"] for c in cycles],
                        "actions": created.get("actions") or [], "conditions": created.get("conditions") or []},
            "bridge_version": built["result"]["versions"]["bridge"],
            "converter": built["conversion"]["converter"], "ir_digest": built["conversion"]["ir_digest"],
            "decisions_digest": built["conversion"]["decisions_digest"],
        }
        with self.store.lock:
            rec = self.store.load_record(record_id)
            rec.setdefault("promotions", []).append(entry)
            rec["promotions"] = rec["promotions"][-50:]
            self.store.save_record(record_id, rec)
        self.on_change()
        return entry

    # ---------------------------------------------------------------- 제목(메모리만)
    def title_for(self, entry: dict, overlay: dict):
        if overlay.get("title"):
            return overlay["title"], "user"
        own = next((r["path"] for r in entry.get("source_refs", []) if r["role"] == "own" and os.path.exists(r["path"])), None)
        stamp = None
        if own:
            try:
                # WAL에만 쓰면 본 파일 시각은 그대로여도 제목에 들어갈 작업 수가 바뀐다.
                stamp = (os.stat(own).st_mtime_ns, entry.get("cu_count"), entry.get("work_count"))
            except OSError:
                own = None
        cached = self._titles.get(entry["record_id"])
        if cached and cached[0] == stamp:
            return cached[1], cached[2]
        text, source = None, "structure"
        if own:
            try:
                if entry["provider"] == "claude_code":
                    text = self._claude_title(own, entry["session_id"])
                    source = "provider_title"
                elif entry["provider"] == "codex":
                    text = self._codex_title(own)
                    source = "first_request"
            except OSError:
                text = None
        if not text:
            label = src.source(entry["provider"]).label
            kind = "데스크톱" if entry.get("cu_kinds", {}).get("desktop") else "브라우저"
            text, source = f"{label} {kind} 조작 {entry.get('cu_count', 0)}번", "structure"
            if not entry.get("acting_count") and entry.get("work_count"):
                text = f"{label} 명령·파일 변경 {entry['work_count']}번"
        self._titles[entry["record_id"]] = (stamp, text, source)
        return text, source

    @staticmethod
    def _claude_title(path: str, session: str) -> Optional[str]:
        """원본 끝 256KB에서 그 세션의 마지막 custom-title(사용자가 붙인 것) → ai-title."""
        with open_source(path) as handle:
            size = source_size(path)
            handle.seek(max(0, size - TITLE_WINDOW))
            tail = handle.read()
        custom = ai = None
        for line in tail.split(b"\n"):
            if b'"custom-title"' not in line and b'"ai-title"' not in line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if obj.get("sessionId") != session:
                continue
            if obj.get("type") == "custom-title" and isinstance(obj.get("customTitle"), str):
                custom = obj["customTitle"]
            elif obj.get("type") == "ai-title" and isinstance(obj.get("aiTitle"), str):
                ai = obj["aiTitle"]
        return _clean_title(custom or ai or "")

    @staticmethod
    def _codex_title(path: str) -> Optional[str]:
        """원본 앞 256KB의 첫 사용자 요청 첫 줄(환경·지시문 블록은 건너뛴다)."""
        with open_source(path) as handle:
            head = handle.read(TITLE_WINDOW)
        for line in head.split(b"\n")[1:]:
            if b'"user' not in line:            # "role":"user" / "user_message" (공백 유무와 상관없이)
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            p = obj.get("payload") or {}
            texts = []
            if p.get("type") == "message" and p.get("role") == "user":
                texts = [c.get("text", "") for c in p.get("content") or [] if isinstance(c, dict)]
            elif p.get("type") == "user_message":
                texts = [p.get("message", "")]
            for text in texts:
                if not isinstance(text, str):
                    continue
                stripped = text.strip()
                if not stripped or stripped.startswith(("<", "#")):
                    continue
                return _clean_title(stripped)
        return None
