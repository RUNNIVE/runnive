# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧮 사용 기록 요약 - 이름·이유 없이 실행 횟수만.

테스터 4주 사용(테스트_통과_기준.md §5·§6.4)을 판정하려면 "연습 과제가 아닌 본인 매크로를 몇 번 돌렸는지"를
알아야 한다. 실행 일지(run_journal.jsonl)를 그대로 받으면 매크로 이름과 실패 이유가 같이 나가므로, 여기서는
숫자만 뽑은 짧은 글을 만든다.

담는 것:
  - 매크로마다 이름 대신 번호(매크로 1, 2, … - 처음 실행한 순서). 같은 이름은 같은 번호.
  - 이름이 '연습'으로 시작하는지(연습/본인), 실행 수, 결과별 수, 처음·마지막 실행 날짜(날짜만).
  - 전체 합계, 기간, AI가 돌린 실행 수(실패 수), 읽지 못한 줄 수.
담지 않는 것: 매크로 이름, 실패 이유, 문제 첫 줄, 누가 세웠는지, 화면 글, AI 매크로 이름·실패 종류, 데이터 폴더 경로
(경로에는 Windows 사용자 이름이 들어 있다).

**읽기만 한다.** 일지에 쓰지 않고, AI 기록 DB도 읽기 전용으로 연다 - 없으면 만들지 않는다(agent_metrics.py의
_has_data와 같은 이유). 파일이 없거나 끊긴 줄이 있어도 죽지 않고, 읽지 못한 줄 수만 센다.

명령줄: python -m backend.usage_summary [데이터 폴더] [결과 파일]   (앱에서는 main_app.py --usage-summary)
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import sqlite3
import sys
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote as _quote

from .run_journal import OUTCOMES, RunJournal

PRACTICE_PREFIX = "연습"
SUMMARY_FILE_NAME = "사용기록_요약.txt"
AI_DB_NAME = "agent_metrics.sqlite3"     # server.py의 agent_metrics_store와 같은 이름
MAX_LINE_BYTES = 64 * 1024               # 일지 한 줄은 1KB 안팎(이름 120자·이유 200자) - 이보다 긴 줄은 깨진 줄로 센다
AI_DB_TIMEOUT = 1.0                      # 잠겨 있으면 이만큼만 기다리고 다음 방법으로 넘어간다(앱은 busy_timeout 5초)

# 테스터가 읽는 글이라 run_journal.OUTCOME_LABELS보다 짧게 쓴다(괄호 설명은 맨 아래 안내에 한 번만).
SHORT_LABELS = {"done": "끝까지", "failed": "실패", "stopped": "정지",
                "interrupted": "완료되지 않음", "refused": "시작 실패"}


def _day(ts: Optional[float]) -> str:
    """이 PC 시각의 날짜만. 몇 시에 돌렸는지는 담지 않는다."""
    if ts is None:
        return ""
    try:
        return _dt.datetime.fromtimestamp(float(ts)).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return ""


def _read_journal(data_dir: str) -> Dict[str, Any]:
    """실행 일지를 줄 단위로 읽는다.

    run_journal.RunJournal.entries()는 끊긴 줄을 말없이 건너뛰고(몇 줄인지 알 수 없다), started_at이
    숫자가 아닌 줄에서는 ValueError로 멈춘다. 여기서는 둘 다 '읽지 못한 줄'로 세야 하므로 파일 이름만
    RunJournal에서 가져오고 읽기는 따로 한다."""
    path = RunJournal(data_dir).path
    rows: List[Dict[str, Any]] = []
    broken = 0
    try:
        handle = open(path, "rb")
    except OSError:
        return {"found": False, "rows": rows, "broken": 0}
    with handle:
        for raw in _lines(handle):
            if raw is None:                              # 읽다가 끊김(디스크 오류 등) - 거기까지만 센다
                broken += 1
                break
            if not raw.strip():
                continue
            try:
                item = json.loads(raw.decode("utf-8"))
                started = float(item["started_at"])
                if started != started or started <= 0:  # NaN·0은 쓸 수 없는 시각
                    raise ValueError
                ended = item.get("ended_at")
                ended = float(ended) if ended is not None else started
            except (ValueError, TypeError, KeyError, UnicodeDecodeError):
                broken += 1                              # 끊긴 줄(전원이 나갔다 등)·모양이 다른 줄
                continue
            rows.append({"name": str(item.get("macro") or "").strip(), "outcome": str(item.get("outcome") or ""),
                         "started_at": started, "ended_at": ended})
    rows.sort(key=lambda r: r["started_at"])             # 파일 순서가 아니라 시각 순으로 번호를 매긴다
    return {"found": True, "rows": rows, "broken": broken}


def _lines(handle, limit: int = MAX_LINE_BYTES):
    """한 줄씩 넘긴다. 파일 전체를 메모리에 올리지 않는다 - 일지는 2MB에서 반으로 줄지만(run_journal.MAX_BYTES),
    손으로 붙여 넣었거나 고장으로 커진 파일에서도 요약이 멈추면 안 된다. 줄 하나가 limit보다 길면 그 줄은
    깨진 줄로 세도록 b"\0"(json이 아님)을 넘기고 줄 끝까지 건너뛴다. 읽기 오류가 나면 None을 넘기고 끝낸다."""
    while True:
        try:
            raw = handle.readline(limit + 1)
        except OSError:
            yield None
            return
        if not raw:
            return
        if len(raw) > limit and not raw.endswith(b"\n"):
            try:
                while True:
                    rest = handle.readline(limit)
                    if not rest or rest.endswith(b"\n"):
                        break
            except OSError:
                yield None
                return
            raw = b"\0"
        yield raw


def _read_ai_runs(data_dir: str) -> Dict[str, Any]:
    """AI가 돌린 실행(agent_metrics.sqlite3의 run_events)에서 상태와 시각만 읽는다.

    AgentMetricsStore를 쓰지 않는다 - 그 연결은 PRAGMA journal_mode=WAL을 걸고, 파일이 없으면 만든다.
    읽기 전용(mode=ro)으로 열면 파일이 없을 때 만들지 않고 실패한다."""
    path = os.path.join(data_dir, AI_DB_NAME)
    if not os.path.isfile(path):
        return {"state": "none", "total": 0, "failed": 0, "times": []}
    # URI라 %·?·#·공백·한글이 든 경로(사용자 이름)는 퍼센트 인코딩해야 한다. 드라이브 글자의 ':'와 '/'는 그대로.
    uri = "file:" + _quote(os.path.abspath(path).replace("\\", "/"), safe="/:")
    rows = None
    # 이 DB는 WAL 모드다. -wal 파일이 없으면(앱이 꺼져 있고 깨끗이 닫힘) immutable로 연다 - mode=ro만으로 열면
    # SQLite가 데이터 폴더에 -wal·-shm 파일을 새로 만들고 남긴다(실측). -wal이 있으면(앱이 켜져 있다) 아직
    # 옮겨 적지 않은 기록이 거기 있으므로 mode=ro로 읽고, 그게 안 될 때만 immutable로 다시 연다.
    has_wal = os.path.exists(path + "-wal")
    suffixes = ("?mode=ro", "?mode=ro&immutable=1") if has_wal else ("?mode=ro&immutable=1", "?mode=ro")
    for suffix in suffixes:
        try:
            conn = sqlite3.connect(uri + suffix, uri=True, timeout=AI_DB_TIMEOUT)
            try:
                rows = conn.execute("SELECT status, started_at, finished_at FROM run_events").fetchall()
            finally:
                conn.close()
            break
        except sqlite3.Error:
            continue
    if rows is None:
        return {"state": "unreadable", "total": 0, "failed": 0, "times": []}
    times = []
    for _status, started, finished in rows:
        for value in (started, finished):
            try:
                if value is not None and float(value) > 0:
                    times.append(float(value))
                    break
            except (TypeError, ValueError):
                continue
    failed = sum(1 for status, _s, _f in rows if str(status or "") == "failed")   # build_digest와 같은 기준
    return {"state": "read", "total": len(rows), "failed": failed, "times": times}


def build_usage_summary(data_dir: str, *, now: Optional[float] = None) -> Dict[str, Any]:
    """데이터 폴더를 읽어 숫자만 담은 요약 dict를 만든다. 이름·이유는 이 dict 어디에도 없다."""
    journal = _read_journal(data_dir)
    ai = _read_ai_runs(data_dir)

    numbers: Dict[str, int] = {}                         # 이름 → 번호. 밖으로 내보내지 않는다
    macros: List[Dict[str, Any]] = []
    for row in journal["rows"]:
        number = numbers.get(row["name"])
        if number is None:
            number = numbers[row["name"]] = len(numbers) + 1
            macros.append({"number": number, "practice": row["name"].startswith(PRACTICE_PREFIX),
                           "runs": 0, "outcomes": {k: 0 for k in OUTCOMES}, "other": 0,
                           "first_day": "", "last_day": ""})
        slot = macros[number - 1]
        if row["outcome"] in slot["outcomes"]:
            slot["outcomes"][row["outcome"]] += 1
        else:
            slot["other"] += 1                           # 나중에 생길 결과 이름 - 세기만 한다
        if row["outcome"] != "refused":                  # 시작 못 함은 실행이 아니다(build_digest와 같다)
            slot["runs"] += 1
        day = _day(row["started_at"])
        slot["first_day"] = slot["first_day"] or day
        slot["last_day"] = day

    def _sum(group, key):
        return sum(m[key] for m in group)

    own = [m for m in macros if not m["practice"]]
    practice = [m for m in macros if m["practice"]]
    outcome_totals = {k: sum(m["outcomes"][k] for m in macros) for k in OUTCOMES}
    times = [r["started_at"] for r in journal["rows"]] + list(ai["times"])
    return {
        "made_on": _day(time.time() if now is None else now),
        "period": {"first_day": _day(min(times)) if times else "", "last_day": _day(max(times)) if times else ""},
        "journal": {"found": journal["found"], "broken_lines": journal["broken"]},
        "totals": {"runs": _sum(macros, "runs"), "own_runs": _sum(own, "runs"), "practice_runs": _sum(practice, "runs"),
                   "macros": len(macros), "own_macros": len(own), "practice_macros": len(practice),
                   "own_macros_run_twice": sum(1 for m in own if m["runs"] >= 2),     # §6.4 판정에 바로 쓰는 수
                   "outcomes": outcome_totals, "other": _sum(macros, "other")},
        "macros": macros,
        "ai_runs": {"state": ai["state"], "total": ai["total"], "failed": ai["failed"]},
    }


def _outcome_text(outcomes: Dict[str, int], other: int) -> str:
    parts = [f"{SHORT_LABELS[k]} {outcomes[k]}" for k in OUTCOMES if outcomes.get(k) or k in ("done", "failed")]
    if other:
        parts.append(f"기타 {other}")
    return " · ".join(parts)


def summary_text(summary: Dict[str, Any]) -> str:
    """테스터가 그대로 보내는 짧은 글. build_usage_summary의 dict만 쓰므로 이름·이유가 끼어들 자리가 없다."""
    t = summary["totals"]
    p = summary["period"]
    lines = ["RUNNIVE 사용 기록 요약",
             "(매크로 이름, 정지한 이유, 화면 내용은 저장하지 않았습니다. 횟수와 날짜만 있습니다.)",
             "",
             f"만든 날: {summary['made_on']}",
             f"기간: {p['first_day']} ~ {p['last_day']}" if p["first_day"] else "기간: 기록 없음"]
    if not summary["journal"]["found"]:
        lines.append("실행 일지: 아직 없음 (▶로 시작한 실행이 한 번도 없거나 다른 데이터 폴더를 사용함)")
    lines.append(f"사용자가 시작한 실행: {t['runs']}번 (본인 매크로 {t['own_runs']} · 연습 {t['practice_runs']})"
                 + (f" - {_outcome_text(t['outcomes'], t['other'])}" if t["macros"] else ""))
    lines.append(f"매크로 수: {t['macros']}개 (본인 {t['own_macros']} · 연습 {t['practice_macros']}), "
                 f"2번 이상 실행한 본인 매크로 {t['own_macros_run_twice']}개")
    ai = summary["ai_runs"]
    if ai["state"] == "read":
        lines.append(f"AI가 시작한 실행: {ai['total']}번 (실패 {ai['failed']})")
    elif ai["state"] == "none":
        lines.append("AI가 시작한 실행: 기록 없음")
    else:
        lines.append("AI가 시작한 실행: 기록 파일을 읽지 못함")
    if summary["journal"]["broken_lines"]:
        lines.append(f"읽지 못한 줄: {summary['journal']['broken_lines']}줄 (세지 않음)")
    if summary["macros"]:
        lines += ["", "매크로별 (번호는 처음 실행한 순서)"]
        for m in summary["macros"]:
            days = m["first_day"] if m["first_day"] == m["last_day"] else f"{m['first_day']} ~ {m['last_day']}"
            lines.append(f"  매크로 {m['number']} ({'연습' if m['practice'] else '본인'}): 실행 {m['runs']}번"
                         f" - {_outcome_text(m['outcomes'], m['other'])} | {days}")
    lines += ["",
              "· 연습: 이름이 '연습'으로 시작하는 매크로. 본인: 기타 매크로.",
              "· 완료되지 않음: 실행 중에 앱이 꺼짐(재부팅·정전 등). 시작 실패: 다른 실행이 진행 중이어서 시작하지 않음 - 실행 수에는 추가하지 않음.",
              "· 리허설은 포함하지 않습니다."]
    return "\n".join(lines) + "\n"


def write_summary_file(data_dir: str, out_path: str, *, now: Optional[float] = None) -> str:
    """요약 글을 파일로 쓴다. 메모장이 더블클릭에 바로 알아보도록 UTF-8 BOM(make_tester_package.py의 .txt 규칙)."""
    text = summary_text(build_usage_summary(data_dir, now=now))
    out_path = os.path.abspath(out_path)
    folder = os.path.dirname(out_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(out_path, "w", encoding="utf-8-sig", newline="\r\n") as handle:
        handle.write(text)
    return out_path


def cli_main(args: List[str], *, data_dir: Optional[str] = None) -> int:
    """`Ornel.exe --usage-summary [결과 파일]`. 결과 파일을 안 주면 데이터 폴더에 쓴다. 만든 파일 경로를 찍는다."""
    if data_dir is None:
        from .diagnostics import resolve_data_dir
        data_dir = resolve_data_dir()
    out_path = args[0] if args else os.path.join(data_dir, SUMMARY_FILE_NAME)
    try:
        path = write_summary_file(data_dir, out_path)
    except OSError as exc:
        # str(exc)에는 파일 경로(=Windows 사용자 이름)가 들어가므로 종류와 OS 설명만 찍는다.
        print(f"사용 기록 요약을 만들지 못했습니다: {type(exc).__name__}: {exc.strerror or '알 수 없는 오류'}")
        return 2
    print(path)
    return 0


if __name__ == "__main__":                               # 개발용: python -m backend.usage_summary [데이터 폴더] [결과 파일]
    _args = sys.argv[1:]
    sys.exit(cli_main(_args[1:], data_dir=_args[0]) if _args else cli_main([]))
