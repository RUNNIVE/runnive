# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📅 실행 일지와 주간 일지.

실행 일지: 사람이 ▶로(또는 예약으로) 돌린 **실제 실행** 하나마다 한 줄 - 언제 시작·끝났는지, 어느 매크로인지,
끝까지 돌았는지·실패로 멈췄는지·사용자가 세웠는지, 실패 이유(짧게, 비밀 가림). 리허설은 남기지 않는다.
AI가 돌린 실행은 이미 agent_metrics에 남으므로 여기 다시 적지 않는다.

주간 일지: 한 주(월요일 0시부터 7일) 동안의 실행 일지 + AI 실행 기록 + AI 판단 기록을 묶어
"몇 번 돌았고, 어디서 자주 멈췄고, AI를 몇 번 불렀고, 무엇을 해 보면 좋은지"를 보여 준다.
화면 그림·입력한 글자는 담지 않는다. 쓸 때만 파일이 생긴다.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional

MAX_BYTES = 2 * 1024 * 1024        # 넘으면 오래된 절반을 버린다
OUTCOMES = ("done", "failed", "stopped", "interrupted", "refused")
OUTCOME_LABELS = {"done": "끝까지 실행됨", "failed": "실패로 정지", "stopped": "직접 정지",
                  "interrupted": "완료되지 않음(앱이 꺼짐)", "refused": "시작 실패(다른 실행 중)"}


class RunJournal:
    def __init__(self, data_dir: str, *, scrub: Optional[Callable[[Any], Any]] = None, clock=time.time):
        self.path = os.path.join(data_dir, "run_journal.jsonl")
        self.scrub = scrub or (lambda value: value)
        self.clock = clock
        self._lock = threading.Lock()
        self._open: Optional[Dict[str, Any]] = None
        # 시작한 실행을 디스크에도 적어 둔다 - 앱이 꺼지면(재부팅·정전·강제 종료) 끝이 오지 않아 예전엔 흔적이 없었다(4차 점검 A4).
        self.open_path = os.path.join(data_dir, "run_journal.open.json")
        # ⌨ 단축키·⏰ 다시 켠 예약(엔진 사본)의 '시작했다' 표시 - 위 한 칸과 따로, 실행마다 한 줄(2026-11-26 디버깅).
        # 예전엔 끝날 때만 적어서 도는 중에 앱이 꺼지면 흔적이 없었고, Windows 종료·업데이트로 닫히면 '직접 정지'로 남았다.
        self.copies_path = os.path.join(data_dir, "run_journal.open_copies.json")
        self._copies: Dict[str, Dict[str, Any]] = {}
        self._settled_copies: set = set()     # 꺼질 때 '끝나지 못함'으로 이미 남긴 실행 - 뒤늦은 '정지'로 덮지 않는다
        # 지난번에 끝나지 못한 것은 켜자마자 읽어 둔다 - 앱을 켤 때의 확인(recover_interrupted_copies)보다 새 실행
        # (⏰ 로그인 뒤 예약 다시 켜기)이 먼저 시작돼 파일을 다시 써도 지워지지 않게.
        self._leftover_copies: Dict[str, Dict[str, Any]] = {}
        try:
            with open(self.copies_path, encoding="utf-8") as handle:
                saved = json.load(handle)
            if isinstance(saved, dict):
                self._leftover_copies = {str(k): v for k, v in saved.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            pass

    # ---------------------------------------------------------------- 쓰기
    def begin(self, macro: str, *, initiator: str = "사용자"):
        """실제 실행이 시작됐다. 끝이 오지 않은 채 다시 시작되면(앱 비정상 종료 등) 앞의 것은 버린다."""
        with self._lock:
            self._open = {"started_at": self.clock(), "macro": str(macro or "이름 없는 매크로")[:120],
                          "initiator": initiator}
            self._write_open(self._open)

    def _write_open(self, entry):
        try:
            os.makedirs(os.path.dirname(self.open_path), exist_ok=True)
            with open(self.open_path + ".tmp", "w", encoding="utf-8") as handle:
                json.dump(entry, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(self.open_path + ".tmp", self.open_path)
        except OSError:
            pass

    def _clear_open(self):
        try:
            os.remove(self.open_path)
        except OSError:
            pass

    def recover_interrupted(self, *, last_seen: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """앱을 켤 때: 지난번에 시작만 하고 끝나지 못한 실행이 있으면 '끝나지 못함'으로 한 줄 남긴다.
        last_seen: 그 실행이 마지막으로 살아 있던 시각(진행 기록의 시각) - 모르면 시작 시각."""
        try:
            with open(self.open_path, encoding="utf-8") as handle:
                entry = json.load(handle)
        except (OSError, ValueError):
            return None
        self._clear_open()
        if not isinstance(entry, dict) or not entry.get("started_at"):
            return None
        entry["ended_at"] = max(float(entry["started_at"]), float(last_seen or entry["started_at"]))
        entry["outcome"] = "interrupted"
        entry["why"] = "앱이 꺼져 끝나지 못했습니다(재부팅·정전·강제 종료·업데이트 등)"
        self._append(entry)
        return entry

    # ------------------------------------------------- 엔진 사본 실행(⌨·⏰·🏢)
    def begin_copy(self, run_id: str, macro: str, *, initiator: str, started_at: Optional[float] = None):
        """엔진 사본 실행이 시작됐다. 끝은 record_finished(run_id=...)가 지운다 - begin/end의 한 칸은 ▶ 몫이라 함께 쓰지 않는다."""
        if not run_id:
            return
        with self._lock:
            self._copies[str(run_id)] = {"started_at": float(started_at or self.clock()),
                                         "macro": str(macro or "이름 없는 매크로")[:120], "initiator": initiator}
            self._write_copies_unlocked()

    def _write_copies_unlocked(self):
        everything = {**self._leftover_copies, **self._copies}
        try:
            if not everything:
                os.remove(self.copies_path)
                return
        except OSError:
            return
        try:
            os.makedirs(os.path.dirname(self.copies_path), exist_ok=True)
            with open(self.copies_path + ".tmp", "w", encoding="utf-8") as handle:
                json.dump(everything, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(self.copies_path + ".tmp", self.copies_path)
        except OSError:
            pass

    def open_copies(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(entry) for entry in self._copies.values()]

    def interrupt_copies(self, why: str) -> List[Dict[str, Any]]:
        """Windows 종료·업데이트로 앱이 닫힌다 - 돌던 사본 실행을 '끝나지 못함'으로 남긴다(뒤이은 정지 보고는 버린다)."""
        with self._lock:
            copies, self._copies = self._copies, {}
            self._settled_copies.update(copies)
            self._write_copies_unlocked()
        out = []
        for entry in copies.values():
            entry = dict(entry, ended_at=max(float(entry["started_at"]), self.clock()), outcome="interrupted",
                         why=str(self.scrub(" ".join(str(why or "").split())))[:200])
            self._append(entry)
            out.append(entry)
        return out

    def recover_interrupted_copies(self) -> List[Dict[str, Any]]:
        """앱을 켤 때: 지난번 돌던 사본 실행이 끝나지 못했으면 한 줄씩 남긴다(끝난 시각은 알 수 없어 시작 시각)."""
        with self._lock:
            saved, self._leftover_copies = self._leftover_copies, {}
            self._write_copies_unlocked()
        out = []
        for entry in saved.values():
            if not entry.get("started_at"):
                continue
            entry = dict(entry, ended_at=float(entry["started_at"]), outcome="interrupted",
                         why="앱이 꺼져 끝나지 못했습니다(재부팅·정전·강제 종료·업데이트 등)")
            self._append(entry)
            out.append(entry)
        return out

    def record_refused(self, macro: str, why: str, *, initiator: str = "명령줄") -> Dict[str, Any]:
        """명령줄·예약 작업의 시작이 다른 실행 때문에 거절됐다(4차 점검 D1) - 예전엔 아무 흔적이 없어 밤 예약이
        조용히 빠졌다. 실행이 아니므로 실행 수·시간에는 세지 않는다(build_digest)."""
        now = self.clock()
        entry = {"started_at": now, "ended_at": now, "macro": str(macro or "이름 없는 매크로")[:120],
                 "initiator": initiator, "outcome": "refused",
                 "why": str(self.scrub(" ".join(str(why or "").split())))[:200]}
        self._append(entry)
        return entry

    def record_finished(self, macro: str, *, initiator: str, started_at: Optional[float],
                        ended_at: Optional[float], outcome: str, why: str = "", stopped_by: str = "",
                        issues: Optional[Dict[str, Any]] = None,
                        run_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """엔진 사본에서 돈 실행(⌨ 단축키, 라운드 8)을 끝난 뒤 한 줄로 남긴다. begin/end를 쓰지 않는 까닭:
        '비켜 주는 감시'가 ▶로 도는 동안 이 실행이 끼어들 수 있어, 열린 한 칸을 함께 쓰면 감시의 줄을 덮는다.
        run_id: begin_copy로 연 실행이면 그 표시를 지운다. 이미 '끝나지 못함'으로 남긴 실행이면 아무것도 쓰지 않는다."""
        if run_id:
            with self._lock:
                if str(run_id) in self._settled_copies:
                    self._settled_copies.discard(str(run_id))
                    return None
                if self._copies.pop(str(run_id), None) is not None:
                    self._write_copies_unlocked()
        if outcome not in OUTCOMES:
            return None
        now = self.clock()
        start = float(started_at or ended_at or now)
        entry: Dict[str, Any] = {"started_at": start, "ended_at": max(start, float(ended_at or now)),
                                 "macro": str(macro or "이름 없는 매크로")[:120], "initiator": initiator,
                                 "outcome": outcome}
        if outcome in ("failed", "stopped") and why:
            entry["why"] = str(self.scrub(" ".join(str(why).split())))[:200]
        if outcome == "stopped" and stopped_by:
            entry["stopped_by"] = str(stopped_by)[:40]
        errors = int((issues or {}).get("errors") or 0)
        skips = int((issues or {}).get("skips") or 0)
        if errors or skips:
            entry["issues"] = {"errors": errors, "skips": skips}
        self._append(entry)
        return entry

    def discard(self):
        """시작하려다 못 했다 - 남기지 않는다."""
        with self._lock:
            self._open = None
        self._clear_open()

    def started_at(self) -> Optional[float]:
        with self._lock:
            return self._open["started_at"] if self._open else None

    def end(self, outcome: str, *, why: str = "",
            issues: Optional[Dict[str, Any]] = None, stopped_by: str = "") -> Optional[Dict[str, Any]]:
        """issues: 엔진의 run_issue_summary() - 끝까지 돌았지만 '실패했지만 계속'·'시간 지나 넘어감'이 있었으면 센다.
        stopped_by: 직접 정지라면 누가(F10·■ 정지·텔레그램·마우스 잡음 - 4차 점검 B3), 또는 대기 시간 초과(까닭은 why)."""
        with self._lock:
            entry, self._open = self._open, None
        self._clear_open()
        if entry is None or outcome not in OUTCOMES:
            return None
        entry["ended_at"] = self.clock()
        entry["outcome"] = outcome
        if outcome in ("failed", "stopped", "interrupted") and why:
            entry["why"] = str(self.scrub(" ".join(str(why).split())))[:200]
        if outcome == "stopped" and stopped_by:
            entry["stopped_by"] = str(stopped_by)[:40]
        errors = int((issues or {}).get("errors") or 0)
        skips = int((issues or {}).get("skips") or 0)
        warnings = int((issues or {}).get("warnings") or 0)
        if errors or skips or warnings:
            entry["issues"] = {"errors": errors, "skips": skips}
            if warnings:
                entry["issues"]["warnings"] = warnings
            first = next(iter((issues or {}).get("items") or []), None)
            if first and first.get("why"):
                entry["issues"]["first"] = str(self.scrub(first["why"]))[:160]
        self._append(entry)
        return entry

    def _append(self, entry: Dict[str, Any]):
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            try:
                if os.path.getsize(self.path) > MAX_BYTES:
                    with open(self.path, encoding="utf-8") as handle:
                        lines = handle.readlines()
                    with open(self.path + ".tmp", "w", encoding="utf-8") as handle:
                        handle.writelines(lines[len(lines) // 2:])
                        handle.flush()
                        os.fsync(handle.fileno())    # 전원이 끊겨도 빈 파일이 옛 일지를 덮지 않게
                    os.replace(self.path + ".tmp", self.path)
            except OSError:
                pass

    # ---------------------------------------------------------------- 읽기
    def entries(self, start: float, end: float) -> List[Dict[str, Any]]:
        try:
            with open(self.path, encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                item = json.loads(line)
            except ValueError:
                continue                  # 끊긴 줄(전원이 나갔다 등)은 건너뛴다
            if isinstance(item, dict) and start <= float(item.get("started_at") or 0) < end:
                out.append(item)
        return out


def issue_parts(issues) -> List[str]:
    """끝까지 돌았지만 확인할 것을 사람이 읽는 조각으로. 상태줄·원격 알림·AI 결과·명령줄이 이것 하나를 쓴다(3차).

    예전엔 네 곳이 따로 적었고, 경고는 전부 '같은 대상이 여러 곳이라 하나를 고른 클릭'이라고 불렀다 - 반복을
    건너뛴 것·PC가 잠든 것·설정이 잘못된 것도 그렇게 보였다. 그 말은 경고가 모두 그 종류일 때만 쓴다."""
    issues = issues if isinstance(issues, dict) else {}

    def count(key):
        try:
            return max(0, int(issues.get(key) or 0))
        except (TypeError, ValueError):
            return 0

    errors, skips, warnings = count("errors"), count("skips"), count("warnings")
    parts = []
    if errors:
        parts.append(f"실패했지만 계속 실행한 액션 {errors}번")
    if skips:
        parts.append(f"시간이 지나 건너뛴 대기 {skips}번")
    if warnings:
        kinds = [item.get("kind") for item in issues.get("items") or []
                 if isinstance(item, dict) and item.get("severity") == "warn"]
        if len(kinds) == warnings and set(kinds) == {"ambiguous_target"}:
            parts.append(f"같은 대상이 여러 곳이라 하나를 선택한 클릭 {warnings}번")
        else:
            parts.append(f"참고할 경고 {warnings}개")
    return parts


def week_range(now: float, weeks_ago: int = 0) -> (float, float):
    """이 PC 시각으로 월요일 0시부터 7일. weeks_ago=1이면 지난주."""
    today = _dt.datetime.fromtimestamp(now).date()
    monday = today - _dt.timedelta(days=today.weekday(), weeks=max(0, int(weeks_ago)))
    start = _dt.datetime.combine(monday, _dt.time())
    return start.timestamp(), (start + _dt.timedelta(days=7)).timestamp()


def build_digest(*, start: float, end: float, human_runs: Iterable[Dict[str, Any]],
                 agent_runs: Iterable[Dict[str, Any]] = (), judgment_slots: Iterable[Dict[str, Any]] = (),
                 executor_labels: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """한 주의 일지. 숫자와 짧은 이유만 - 화면·입력 글자는 없다."""
    labels = executor_labels or {}
    human = list(human_runs)
    refused = [r for r in human if r.get("outcome") == "refused"]
    human = [r for r in human if r.get("outcome") != "refused"]
    agent = [r for r in agent_runs if start <= float(r.get("started_at") or r.get("finished_at") or 0) < end]
    counts = {k: sum(1 for r in human if r.get("outcome") == k) for k in OUTCOMES}
    # 끝까지 돌았지만 '실패했지만 계속'·'시간 지나 넘어감'이 있던 실행(4차 점검 A2)
    counts["done_with_issues"] = sum(1 for r in human if r.get("outcome") == "done" and r.get("issues"))
    counts["refused"] = len(refused)
    stopped_by: Dict[str, int] = {}
    for r in human:
        if r.get("outcome") == "stopped":
            who = r.get("stopped_by") or "알 수 없음"
            stopped_by[who] = stopped_by.get(who, 0) + 1
    # 조건을 기다리다 시간이 지나 정지한 실행은 사람이 정지한 것이 아니다 - 따로 센다(macro_core STOP_BY_TIMEOUT).
    counts["timed_out"] = stopped_by.pop("대기 시간 초과", 0)
    counts["stopped"] -= counts["timed_out"]
    minutes = sum(max(0.0, float(r.get("ended_at") or 0) - float(r.get("started_at") or 0)) for r in human) / 60.0
    by_macro: Dict[str, Dict[str, Any]] = {}
    for r in human:
        slot = by_macro.setdefault(r.get("macro") or "?", {"macro": r.get("macro") or "?", "runs": 0, "failed": 0,
                                                           "minutes": 0.0})
        slot["runs"] += 1
        slot["failed"] += r.get("outcome") == "failed"
        slot["minutes"] += max(0.0, float(r.get("ended_at") or 0) - float(r.get("started_at") or 0)) / 60.0
    reasons: Dict[tuple, int] = {}
    for r in human:
        if r.get("outcome") == "failed" and r.get("why"):
            key = (r.get("macro") or "?", r["why"])
            reasons[key] = reasons.get(key, 0) + 1
    for r in agent:
        if str(r.get("status") or "") == "failed" and r.get("failure_category"):
            key = (r.get("workflow_id") or "?", f"AI 실행 실패({r['failure_category']})")
            reasons[key] = reasons.get(key, 0) + 1
    top_failures = [{"macro": m, "why": w, "count": n}
                    for (m, w), n in sorted(reasons.items(), key=lambda kv: -kv[1])[:5]]
    asked: Dict[str, int] = {}
    graduation = []
    from .judgment_history import summarize
    for slot in judgment_slots:
        answers = [a for a in slot.get("answers") or [] if start <= float(a.get("at") or 0) < end]
        for a in answers:
            name = labels.get(a.get("executor"), a.get("executor") or "?")
            asked[name] = asked.get(name, 0) + 1
        whole = slot.get("answers") or []
        if answers and summarize(whole, {}).get("same"):
            graduation.append({"macro": slot.get("macro") or "", "condition": slot.get("condition") or "",
                               "recent": min(len(whole), 10)})
    agent_failed = sum(1 for r in agent if str(r.get("status") or "") == "failed")
    suggestions = []
    for item in top_failures:
        if item["count"] >= 2:
            suggestions.append(f"'{item['macro']}'이(가) 같은 이유로 {item['count']}번 정지했습니다: {item['why']} - "
                               "실패 카드의 🩹 복구 방법이나 ✏️ 직접 수정으로 수정해 보세요.")
    for item in graduation[:3]:
        suggestions.append(f"'{item['macro']}'의 판단 '{item['condition']}'은(는) 최근 {item['recent']}번 항상 같은 답이었습니다 - "
                           "조건 수정 창에서 📌 고정하면 AI에게 요청하지 않습니다.")
    if counts["interrupted"]:
        suggestions.append(f"앱이 꺼져 끝나지 못한 실행이 {counts['interrupted']}번 있습니다(재부팅·정전·업데이트 등). "
                           "그 매크로를 열고 ▶를 누르면 정지한 행부터 계속할 수 있습니다. 밤에 실행한다면 '로그인할 때 켜기'와 "
                           "Windows 업데이트 활성 시간을 확인하세요.")
    if counts["done_with_issues"]:
        suggestions.append(f"끝까지 실행됐지만 문제가 있던 실행이 {counts['done_with_issues']}번 있습니다(실패했지만 계속 실행한 액션, "
                           "시간이 지나 건너뛴 대기). 실행 로그에서 확인하고, 반드시 필요한 대기는 트리거 수정 창의 '시간이 지나면'을 '매크로 즉시 정지'로 변경하세요.")
    if counts["refused"]:
        names = sorted({r.get("macro") or "?" for r in refused})[:3]
        suggestions.append(f"다른 실행이 진행 중이어서 시작하지 못한 명령줄·예약 실행이 {counts['refused']}번 있습니다"
                           f"({', '.join(names)}). 한 번에 매크로 하나만 실행됩니다 - 하루 종일 켜 두는 감시 매크로가 있다면 "
                           "예약 시각을 피하거나, 예약 작업이 끝난 뒤 감시를 다시 켜도록 순서를 정하세요.")
    if counts["stopped"] and counts["stopped"] >= max(2, counts["done"]):
        suggestions.append("직접 세운 실행이 많습니다. 원하는 지점에서 끝나도록 반복 횟수나 '전체 실행 시간'을 정해 두세요.")
    if not human and not agent:
        suggestions.append("이번 주에는 실행 기록이 없습니다.")
    return {
        "period": {"start": start, "end": end},
        "runs": dict(counts, total=len(human), minutes=round(minutes, 1), stopped_by=stopped_by),
        "by_macro": sorted(by_macro.values(), key=lambda s: -s["runs"])[:10],
        "top_failures": top_failures,
        "ai_runs": {"total": len(agent), "failed": agent_failed,
                    "decisions": sum(int(r.get("decision_count") or 0) for r in agent)},
        "judgments": {"total": sum(asked.values()), "by_executor": asked, "graduation_ready": graduation[:10]},
        "suggestions": suggestions,
    }


def digest_text(d: Dict[str, Any]) -> str:
    """알림으로 보낼 짧은 글(텔레그램·디스코드). 매크로 이름과 숫자, 짧은 이유만."""
    start = _dt.datetime.fromtimestamp(d["period"]["start"]).strftime("%m/%d")
    last = _dt.datetime.fromtimestamp(d["period"]["end"] - 1).strftime("%m/%d")
    r = d["runs"]
    lines = [f"📅 RUNNIVE 주간 일지 ({start}~{last})",
             f"실행 {r['total']}번 - 끝까지 {r['done']}"
             + (f"(문제 있던 {r['done_with_issues']})" if r.get("done_with_issues") else "")
             + f" · 실패 {r['failed']} · 직접 정지 {r['stopped']}"
             + (" (" + ", ".join(f"{who} {n}" for who, n in r["stopped_by"].items()) + ")" if r.get("stopped_by") else "")
             + (f" · 대기 시간 초과로 정지 {r['timed_out']}" if r.get("timed_out") else "")
             + (f" · 완료되지 않음 {r['interrupted']}" if r.get("interrupted") else "")
             + (f" · 시작 실패 {r['refused']}" if r.get("refused") else "")
             + f" (약 {r['minutes']:g}분)"]
    if d["ai_runs"]["total"]:
        lines.append(f"AI가 시작한 실행 {d['ai_runs']['total']}번(실패 {d['ai_runs']['failed']})")
    if d["judgments"]["total"]:
        lines.append("AI 판단 " + str(d["judgments"]["total"]) + "번: "
                     + ", ".join(f"{k} {v}" for k, v in d["judgments"]["by_executor"].items()))
    for item in d["top_failures"][:3]:
        lines.append(f"· 자주 정지한 위치: {item['macro']} - {item['why']} ({item['count']}번)")
    for text in d["suggestions"][:3]:
        lines.append(f"💡 {text}")
    return "\n".join(lines)[:3500]
