# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧮 사용 기록 요약 - 이름·이유 없이 실행 횟수만(backend/usage_summary.py).

지키는 것:
  - 매크로 이름·실패 이유·문제 첫 줄·누가 세웠는지·AI 매크로 이름·실패 종류가 결과(글과 dict) 어디에도 없다.
  - 번호는 처음 실행한 순서, 같은 이름은 같은 번호. 이름이 '연습'으로 시작하면 연습, 아니면 본인.
  - 시작 못 함은 결과별 수에만 세고 실행 수에는 넣지 않는다(주간 일지 build_digest와 같다).
  - 일지가 없거나 깨진 줄이 있어도 죽지 않고 깨진 줄 수만 센다. AI 기록 DB는 없어도 되고, 없으면 만들지 않는다.
  - 데이터 폴더의 파일을 바꾸지 않는다.
"""
import datetime as dt
import json
import os
import tempfile

from backend.agent_metrics import AgentMetricsStore
from backend.run_journal import RunJournal
from backend.usage_summary import build_usage_summary, summary_text, write_summary_file, cli_main

# 결과에 나오면 안 되는 글자들 - 숫자·날짜와 우연히 겹치지 않게 눈에 띄는 말로 고른다.
SECRETS = ["거래처정산마감", "연습-버튼누르기", "주문서자동입력", "창을찾지못함XYZ", "로그인실패pw999",
           "첫문제줄QWE", "마우스잡음ABC", "AI보고서흐름", "timeoutCATEGORY", "sigSECRET", "마지막메시지LMN"]


def _ts(y, m, d, h=12):
    return dt.datetime(y, m, d, h).timestamp()


def _day(ts):
    return dt.datetime.fromtimestamp(ts).date().isoformat()


def _write_journal(folder, rows, extra_lines=()):
    with open(os.path.join(folder, "run_journal.jsonl"), "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        for line in extra_lines:
            handle.write(line + "\n")


def _sample_rows():
    t1, t2, t3 = _ts(2026, 10, 12), _ts(2026, 10, 15), _ts(2026, 10, 20)
    return [
        {"started_at": t1, "ended_at": t1 + 60, "macro": "연습-버튼누르기", "initiator": "사용자", "outcome": "done"},
        {"started_at": t1 + 600, "ended_at": t1 + 700, "macro": "거래처정산마감", "initiator": "사용자", "outcome": "failed",
         "why": "창을찾지못함XYZ 로그인실패pw999"},
        {"started_at": t2, "ended_at": t2 + 50, "macro": "거래처정산마감", "initiator": "사용자", "outcome": "done",
         "issues": {"errors": 1, "skips": 0, "first": "첫문제줄QWE"}},
        {"started_at": t2 + 100, "ended_at": t2 + 120, "macro": "주문서자동입력", "initiator": "사용자",
         "outcome": "stopped", "stopped_by": "마우스잡음ABC"},
        {"started_at": t3, "ended_at": t3, "macro": "주문서자동입력", "initiator": "명령줄", "outcome": "refused",
         "why": "다른 실행 중 창을찾지못함XYZ"},
        {"started_at": t3 + 10, "ended_at": t3 + 90, "macro": "거래처정산마감", "initiator": "사용자",
         "outcome": "interrupted", "why": "앱이 꺼져 끝나지 못했습니다"},
    ]


def _make_ai_db(folder):
    store = AgentMetricsStore(os.path.join(folder, "agent_metrics.sqlite3"))
    t = _ts(2026, 10, 25)
    store.record_run({"run_id": "r1", "macro": "AI보고서흐름", "status": "completed", "started_at": t,
                      "finished_at": t + 30, "last_message": "마지막메시지LMN"})
    store.record_run({"run_id": "r2", "macro": "AI보고서흐름", "status": "failed", "started_at": t + 100,
                      "finished_at": t + 130, "failure": {"category": "timeoutCATEGORY", "signature": "sigSECRET"},
                      "last_message": "마지막메시지LMN"})
    return t


def _everything_as_text(summary):
    return summary_text(summary) + json.dumps(summary, ensure_ascii=False) + repr(summary)


def test_이름과_이유는_결과_어디에도_없다():
    folder = tempfile.mkdtemp()
    _write_journal(folder, _sample_rows())
    _make_ai_db(folder)
    summary = build_usage_summary(folder)
    out_path = write_summary_file(folder, os.path.join(folder, "out", "사용기록_요약.txt"))
    with open(out_path, encoding="utf-8-sig") as handle:
        written = handle.read()
    everything = _everything_as_text(summary) + written
    for secret in SECRETS + ["앱이 꺼져 끝나지", "다른 실행 중", folder]:
        assert secret not in everything, secret
    assert "매크로 1" in written and "AI가 시작한 실행: 2번 (실패 1)" in written


def test_번호는_처음_실행_순서이고_같은_이름은_같은_번호():
    folder = tempfile.mkdtemp()
    rows = _sample_rows()
    _write_journal(folder, list(reversed(rows)))         # 파일 순서가 뒤집혀도 시각 순으로 번호를 매긴다
    summary = build_usage_summary(folder)
    m1, m2, m3 = summary["macros"]
    assert [m["number"] for m in summary["macros"]] == [1, 2, 3]
    # 매크로 1 = 연습-단추누르기, 2 = 거래처정산마감(3번), 3 = 주문서자동입력
    assert (m1["practice"], m1["runs"], m1["outcomes"]["done"]) == (True, 1, 1)
    assert m2["practice"] is False and m2["runs"] == 3
    assert m2["outcomes"] == {"done": 1, "failed": 1, "stopped": 0, "interrupted": 1, "refused": 0}
    assert (m2["first_day"], m2["last_day"]) == (_day(_ts(2026, 10, 12)), _day(_ts(2026, 10, 20)))
    # 시작 못 함은 결과별 수에만 - 실행 수에는 넣지 않는다
    assert m3["runs"] == 1 and m3["outcomes"]["stopped"] == 1 and m3["outcomes"]["refused"] == 1
    t = summary["totals"]
    assert (t["runs"], t["own_runs"], t["practice_runs"]) == (5, 4, 1)
    assert (t["macros"], t["own_macros"], t["practice_macros"], t["own_macros_run_twice"]) == (3, 2, 1, 1)
    assert t["outcomes"] == {"done": 2, "failed": 1, "stopped": 1, "interrupted": 1, "refused": 1}
    assert summary["period"] == {"first_day": _day(_ts(2026, 10, 12)), "last_day": _day(_ts(2026, 10, 20))}
    text = summary_text(summary)
    assert "매크로 2 (본인): 실행 3번 - 끝까지 1 · 실패 1 · 완료되지 않음 1" in text
    assert "매크로 1 (연습)" in text


def test_연습_판정은_이름이_연습으로_시작할_때만():
    folder = tempfile.mkdtemp()
    t = _ts(2026, 10, 13)
    names = ["연습 1일차", "  연습2", "나의 연습", "Practice", "연 습"]
    _write_journal(folder, [{"started_at": t + i, "ended_at": t + i, "macro": n, "outcome": "done"}
                            for i, n in enumerate(names)])
    summary = build_usage_summary(folder)
    assert [m["practice"] for m in summary["macros"]] == [True, True, False, False, False]


def test_일지가_없으면_빈_요약이고_파일을_만들지_않는다():
    folder = tempfile.mkdtemp()
    summary = build_usage_summary(folder)
    assert summary["journal"] == {"found": False, "broken_lines": 0}
    assert summary["totals"]["runs"] == 0 and summary["macros"] == []
    assert summary["ai_runs"] == {"state": "none", "total": 0, "failed": 0}
    assert summary["period"] == {"first_day": "", "last_day": ""}
    text = summary_text(summary)
    assert "기간: 기록 없음" in text and "실행 일지: 아직 없음" in text and "AI가 시작한 실행: 기록 없음" in text
    assert os.listdir(folder) == []                      # 읽기만 - 일지도 AI DB도 생기지 않는다
    # 없는 폴더여도 죽지 않는다
    assert build_usage_summary(os.path.join(folder, "없는폴더"))["totals"]["runs"] == 0


def test_빈_일지와_깨진_줄은_세기만_하고_죽지_않는다():
    folder = tempfile.mkdtemp()
    _write_journal(folder, [])
    assert build_usage_summary(folder)["journal"] == {"found": True, "broken_lines": 0}

    t = _ts(2026, 10, 14)
    good = {"started_at": t, "ended_at": t + 5, "macro": "거래처정산마감", "outcome": "done"}
    broken = ['{"started_at": 17', "아무 텍스트", "[1, 2]", '{"macro": "거래처정산마감", "outcome": "done"}',
              '{"started_at": "어제", "macro": "거래처정산마감"}', '{"started_at": null}', ""]
    _write_journal(folder, [good], broken)
    with open(os.path.join(folder, "run_journal.jsonl"), "ab") as handle:
        handle.write(b'{"started_at": 1, "macro": "\xff\xfe"}\n')    # UTF-8이 아닌 줄
    summary = build_usage_summary(folder)
    assert summary["journal"]["broken_lines"] == 7       # 빈 줄은 세지 않는다
    assert summary["totals"]["runs"] == 1
    text = summary_text(summary)
    assert "읽지 못한 줄: 7줄" in text and "거래처정산마감" not in text


def test_모르는_결과는_기타로_센다():
    folder = tempfile.mkdtemp()
    t = _ts(2026, 10, 14)
    _write_journal(folder, [{"started_at": t, "ended_at": t, "macro": "거래처정산마감", "outcome": "새결과"}])
    summary = build_usage_summary(folder)
    assert summary["macros"][0]["other"] == 1 and summary["macros"][0]["runs"] == 1
    assert "기타 1" in summary_text(summary)


def test_AI_기록이_있으면_수와_실패만_세고_기간에_넣는다():
    folder = tempfile.mkdtemp()
    _write_journal(folder, _sample_rows())
    t = _make_ai_db(folder)
    db = os.path.join(folder, "agent_metrics.sqlite3")
    before = {name: os.path.getsize(os.path.join(folder, name)) for name in os.listdir(folder)}
    journal_bytes = open(os.path.join(folder, "run_journal.jsonl"), "rb").read()
    summary = build_usage_summary(folder)
    assert summary["ai_runs"] == {"state": "read", "total": 2, "failed": 1}
    assert summary["period"]["last_day"] == _day(t)      # AI 실행이 사람 실행보다 늦다
    assert {name: os.path.getsize(os.path.join(folder, name)) for name in os.listdir(folder)} == before
    assert open(os.path.join(folder, "run_journal.jsonl"), "rb").read() == journal_bytes
    assert os.path.isfile(db)


def test_AI_기록을_읽지_못해도_죽지_않는다():
    folder = tempfile.mkdtemp()
    with open(os.path.join(folder, "agent_metrics.sqlite3"), "wb") as handle:
        handle.write(b"this is not a database at all" * 10)
    summary = build_usage_summary(folder)
    assert summary["ai_runs"] == {"state": "unreadable", "total": 0, "failed": 0}
    assert "기록 파일을 읽지 못함" in summary_text(summary)


def test_실행_일지가_실제로_쓴_줄을_그대로_읽는다():
    """RunJournal이 쓰는 모양이 바뀌어도 요약이 따라오는지 - 손으로 쓴 줄이 아니라 진짜 일지로 확인한다."""
    folder = tempfile.mkdtemp()
    now = [_ts(2026, 10, 13)]
    journal = RunJournal(folder, clock=lambda: now[0])
    journal.begin("거래처정산마감")
    now[0] += 60
    journal.end("failed", why="창을찾지못함XYZ")
    journal.record_refused("주문서자동입력", "다른 실행 중")
    summary = build_usage_summary(folder)
    assert [(m["number"], m["runs"]) for m in summary["macros"]] == [(1, 1), (2, 0)]
    assert summary["totals"]["outcomes"]["refused"] == 1
    assert "창을찾지못함XYZ" not in _everything_as_text(summary)


def test_명령줄은_결과_파일_경로를_찍고_기본은_데이터_폴더():
    folder = tempfile.mkdtemp()
    _write_journal(folder, _sample_rows())
    assert cli_main([], data_dir=folder) == 0
    path = os.path.join(folder, "사용기록_요약.txt")
    with open(path, "rb") as handle:
        raw = handle.read()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw     # 메모장용 BOM·CRLF
    target = os.path.join(folder, "다른곳", "요약.txt")
    assert cli_main([target], data_dir=folder) == 0 and os.path.isfile(target)


# ---------------------------------------------------------------- 2차 검토에서 더한 경계

def test_이름_앞뒤_공백_이모지_중간의_연습():
    folder = tempfile.mkdtemp()
    t = _ts(2026, 10, 13)
    names = ["\t 연습 A", "🧪연습", "내 연습 정리", "연습", "연습 A"]
    _write_journal(folder, [{"started_at": t + i, "ended_at": t + i, "macro": n, "outcome": "done"}
                            for i, n in enumerate(names)])
    summary = build_usage_summary(folder)
    # 앞뒤 공백은 떼고 본다 - "\t 연습 A"와 "연습 A"는 같은 매크로(같은 번호)
    assert [(m["number"], m["practice"], m["runs"]) for m in summary["macros"]] == [
        (1, True, 2), (2, False, 1), (3, False, 1), (4, True, 1)]
    assert "🧪" not in _everything_as_text(summary)


def test_결과_다섯_가지가_모두_따로_세진다():
    folder = tempfile.mkdtemp()
    t = _ts(2026, 10, 13)
    outcomes = ["done", "failed", "stopped", "interrupted", "refused", "done"]
    _write_journal(folder, [{"started_at": t + i, "ended_at": t + i, "macro": "거래처정산마감", "outcome": o,
                             "why": "창을찾지못함XYZ"} for i, o in enumerate(outcomes)])
    (m,) = build_usage_summary(folder)["macros"]
    assert m["outcomes"] == {"done": 2, "failed": 1, "stopped": 1, "interrupted": 1, "refused": 1}
    assert m["runs"] == 5                                # 시작 못 함만 뺀다
    text = summary_text(build_usage_summary(folder))
    assert "끝까지 2 · 실패 1 · 정지 1 · 완료되지 않음 1 · 시작 실패 1" in text


def test_자정을_넘긴_실행은_시작한_날로_센다():
    folder = tempfile.mkdtemp()
    start = dt.datetime(2026, 10, 13, 23, 59).timestamp()
    _write_journal(folder, [{"started_at": start, "ended_at": start + 180, "macro": "거래처정산마감", "outcome": "done"}])
    summary = build_usage_summary(folder)
    assert summary["macros"][0]["first_day"] == summary["macros"][0]["last_day"] == "2026-10-13"
    assert summary["period"] == {"first_day": "2026-10-13", "last_day": "2026-10-13"}


def test_반으로_자른_뒤_첫_줄이_잘렸거나_마지막_줄이_끊겨도_나머지는_센다():
    folder = tempfile.mkdtemp()
    t = _ts(2026, 10, 13)
    whole = json.dumps({"started_at": t, "ended_at": t, "macro": "거래처정산마감", "outcome": "done"}, ensure_ascii=False)
    with open(os.path.join(folder, "run_journal.jsonl"), "w", encoding="utf-8", newline="") as handle:
        handle.write(whole[17:] + "\n")                  # 앞이 잘린 첫 줄
        handle.write(whole + "\r\n")                     # 메모장으로 열었다 저장해 CRLF가 된 줄
        handle.write(whole[:30])                         # 전원이 나가 끊긴 마지막 줄(줄바꿈 없음)
    summary = build_usage_summary(folder)
    assert summary["journal"]["broken_lines"] == 2 and summary["totals"]["runs"] == 1


def test_아주_큰_일지와_아주_긴_줄도_멈추지_않는다():
    folder = tempfile.mkdtemp()
    t = _ts(2026, 10, 1)
    line = json.dumps({"started_at": t, "ended_at": t + 1, "macro": "거래처정산마감", "outcome": "done"},
                      ensure_ascii=False)
    with open(os.path.join(folder, "run_journal.jsonl"), "w", encoding="utf-8") as handle:
        handle.write("x" * (5 * 1024 * 1024) + "\n")     # 5MB짜리 한 줄 - 깨진 줄 하나로 센다
        for _ in range(50000):                           # 2MB 제한을 넘는 일지(약 4MB)
            handle.write(line + "\n")
    summary = build_usage_summary(folder)
    assert summary["journal"]["broken_lines"] == 1
    assert summary["totals"]["runs"] == 50000 and len(summary["macros"]) == 1


def test_AI_DB가_쓰는_중이어도_기다리다_멈추지_않고_바꾸지_않는다():
    import sqlite3
    import time as _time
    folder = tempfile.mkdtemp()
    _make_ai_db(folder)
    db = os.path.join(folder, "agent_metrics.sqlite3")
    writer = sqlite3.connect(db, timeout=0)
    try:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("BEGIN EXCLUSIVE")                # 앱이 쓰는 도중(아직 커밋 안 함)
        writer.execute("INSERT INTO run_events(run_id, status, started_at) VALUES('r9', 'failed', 1761000000)")
        began = _time.monotonic()
        summary = build_usage_summary(folder)
        assert _time.monotonic() - began < 3.0
        assert summary["ai_runs"] == {"state": "read", "total": 2, "failed": 1}    # 커밋 안 된 줄은 안 보인다
    finally:
        writer.rollback()
        writer.close()
    check = sqlite3.connect(db)
    rows = check.execute("SELECT run_id FROM run_events ORDER BY run_id").fetchall()
    check.close()
    assert rows == [("r1",), ("r2",)]


def test_AI_DB_경로에_퍼센트_공백_한글이_있어도_읽는다():
    # ?는 Windows 폴더 이름에 못 쓴다(코드는 ?도 가린다)
    folder = os.path.join(tempfile.mkdtemp(), "홍 길동 100%#")
    os.makedirs(folder)
    _make_ai_db(folder)
    assert build_usage_summary(folder)["ai_runs"] == {"state": "read", "total": 2, "failed": 1}
    assert folder not in _everything_as_text(build_usage_summary(folder))


def test_명령줄_실패는_종료_코드_2이고_요약_내용을_찍지_않는다():
    import contextlib
    import io
    folder = tempfile.mkdtemp()
    _write_journal(folder, _sample_rows())
    blocker = os.path.join(folder, "파일")
    open(blocker, "w").close()
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = cli_main([os.path.join(blocker, "요약.txt")], data_dir=folder)   # 파일 아래에는 폴더를 못 만든다
    assert code == 2 and "만들지 못했습니다" in printed.getvalue()
    assert folder not in printed.getvalue()              # 경로(사용자 이름)도 찍지 않는다
    for secret in SECRETS:
        assert secret not in printed.getvalue()


def test_결과_파일은_줄바꿈이_한_번만_CRLF다():
    folder = tempfile.mkdtemp()
    path = write_summary_file(folder, os.path.join(folder, "요약.txt"))
    with open(path, "rb") as handle:
        raw = handle.read()
    assert b"\r\r\n" not in raw and raw.count(b"\r\n") == raw.count(b"\n")
