# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💥 앱이 꺼져도 흔적이 남는다(4차 점검 A4) - 재부팅·정전·강제 종료·스토어 업데이트.

예전엔 멈춘 자리·실행 일지의 '시작'이 메모리에만 있어서, 밤새 200행을 넣다 앱이 꺼지면 어디까지 했는지 알 길이
없었고 처음부터 다시 돌리면 중복 입력이 됐다.
"""
import json
import os
import tempfile

import script_format
from backend.run_journal import RunJournal, build_digest, digest_text
from macro_core import MacroEngine
from tests.test_resume_stop_point import _run

SCRIPT = '''version 2
variable "목록" text=""
variable "항목" text=""
cycle "입력" each="목록" as="항목":
    paste "추가" text "${항목}"
sequence repeat 1:
    run cycle "입력"
'''


def _engine(folder, crash_after=None):
    data = script_format.parse_script(SCRIPT, assets_dir=folder)
    path = os.path.join(folder, "입력.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    eng = MacroEngine()
    eng.update_status = lambda m: None
    assert eng.load_from_file(path)
    eng.macro_name = "입력"
    eng.variables["목록"] = "1행\n2행\n3행\n4행\n5행"
    eng.resume_point_path = os.path.join(folder, "resume_point.json")
    eng.CHECKPOINT_MIN_SECONDS = 0       # 시험에서는 바퀴마다 기록
    seen = []

    def run(action):
        seen.append(eng.variables.get("항목"))
        if crash_after is not None and len(seen) == crash_after:
            raise SystemExit("앱이 꺼졌다")      # 진행 기록만 남기고 정리 코드는 못 돈다고 치고 아래에서 파일만 본다
    eng._execute_single_action = run
    return eng, seen, path


def test_실행_중_진행_기록이_파일에_남고_정상으로_끝나면_지운다():
    folder = tempfile.mkdtemp(prefix="ornel_crash_")
    eng, seen, _ = _engine(folder)
    written = []
    original = eng._write_resume_point
    eng._write_resume_point = lambda point, **how: (written.append(dict(point)), original(point, **how))
    _run(eng)
    assert seen == ["1행", "2행", "3행", "4행", "5행"]
    assert any(p.get("interrupted") and p.get("cycle_row") == 3 for p in written), written
    assert not os.path.exists(eng.resume_point_path), "끝까지 실행됐는데 정지한 위치가 남았다"


def test_꺼진_뒤_다시_켜면_멈춘_행부터_이어_갈_수_있다():
    import shutil
    folder = tempfile.mkdtemp(prefix="ornel_crash_")
    eng, _seen, _ = _engine(folder)
    crash_copy = os.path.join(folder, "crash_copy.json")

    def run(action):
        if eng.variables.get("항목") == "3행":
            # 3행을 처리하는 순간 앱이 꺼졌다 - 그때 디스크에 있던 진행 기록을 떠 둔다.
            shutil.copyfile(eng.resume_point_path, crash_copy)
            eng.is_running = False
    eng._execute_single_action = run
    _run(eng)
    shutil.copyfile(crash_copy, eng.resume_point_path)     # 꺼진 뒤 남은 것 = 그 진행 기록

    fresh, seen, _ = _engine(folder)          # 앱을 다시 켰다
    point = fresh.load_resume_point()
    assert point["interrupted"] is True and "처리 중" in point["label"], point
    assert point["cycle_row"] == 2 and "3/5번째 항목부터" in point["label"], point
    assert fresh.valid_stop_point() is not None, "같은 매크로를 열면 이어서 하기가 표시돼야 한다"
    _run(fresh, resume_from_stop=True, restore_variables=True)
    assert seen == ["3행", "4행", "5행"], seen


def test_일지는_끝나지_못한_실행을_다음_시작_때_남긴다():
    folder = tempfile.mkdtemp(prefix="ornel_crash_journal_")
    journal = RunJournal(folder, clock=lambda: 1000.0)
    journal.begin("정산 입력")
    assert os.path.exists(journal.open_path)
    # 앱이 꺼졌다 - end()가 오지 않는다. 다시 켠다.
    again = RunJournal(folder, clock=lambda: 5000.0)
    entry = again.recover_interrupted(last_seen=1600.0)
    assert entry["outcome"] == "interrupted" and entry["ended_at"] == 1600.0
    assert not os.path.exists(again.open_path)
    assert again.recover_interrupted() is None, "한 번만 남긴다"
    digest = build_digest(start=0, end=10000, human_runs=again.entries(0, 10000))
    assert digest["runs"]["interrupted"] == 1
    assert "완료되지 않음 1" in digest_text(digest)
    assert any("끝나지 못한 실행" in s for s in digest["suggestions"])


def test_정상으로_끝난_실행은_열린_표시를_지운다():
    folder = tempfile.mkdtemp(prefix="ornel_crash_journal_")
    journal = RunJournal(folder, clock=lambda: 1000.0)
    journal.begin("정산")
    journal.end("done")
    assert not os.path.exists(journal.open_path)
    journal.begin("정산")
    journal.discard()
    assert not os.path.exists(journal.open_path)


def test_앱을_켤_때_끝나지_못한_실행을_알리고_일지에_남긴다(monkeypatch):
    import backend.server as server
    folder = tempfile.mkdtemp(prefix="ornel_crash_server_")
    journal = RunJournal(folder, clock=lambda: 1000.0)
    journal.begin("정산 입력")                      # 시작만 하고 꺼졌다
    monkeypatch.setattr(server, "run_journal", journal)
    said = []
    monkeypatch.setattr(server, "broadcast_status", lambda m: said.append(m))

    class _Eng:
        def load_resume_point(self):
            return {"interrupted": True, "macro_name": "정산 입력", "timestamp": 1500.0,
                    "label": "입력 · 87/200번째 항목부터 처리 중", "sequence_item_index": 0}
    server._recover_interrupted_run(_Eng())
    assert said and "끝나지 못했습니다" in said[-1] and "87/200번째" in said[-1], said
    entries = journal.entries(0, 10000)
    assert entries and entries[-1]["outcome"] == "interrupted" and entries[-1]["ended_at"] == 1500.0
