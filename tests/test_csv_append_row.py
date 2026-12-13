# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📊 표 파일(CSV)에 한 줄 더하기(4차 점검 D3).

'이어 쓰기'로 표를 쌓으면 끝에 Enter를 안 쳐 한 줄에 붙고, "12,900원"이 두 칸으로 쪼개지고, 머리글이 없었다.
"""
import csv
import os

import script_format
import window_utils
from macro_core import MacroEngine


def _engine():
    eng = MacroEngine()
    eng.variables.update({"주문번호": "A-1001", "금액": "12,900원", "메모": '그가 "빨리"라고 함\n두 줄'})
    return eng


def _rows(path, encoding="utf-8-sig"):
    with open(path, encoding=encoding, newline="") as handle:
        return list(csv.reader(handle))


def test_새_파일이면_머리글부터_쓰고_쉼표가_든_값도_한_칸(tmp_path):
    path = str(tmp_path / "정산.csv")
    action = {"op": "append_row", "content": "${주문번호}\n${금액}\n${메모}", "csv_header": "주문번호\n금액\n메모"}
    eng = _engine()
    eng._append_csv_row(path, action, "정산")
    eng._append_csv_row(path, action, "정산")
    rows = _rows(path)
    assert rows[0] == ["주문번호", "금액", "메모"]
    assert rows[1] == ["A-1001", "12,900원", '그가 "빨리"라고 함\n두 줄'] and rows[2] == rows[1]
    with open(path, "rb") as handle:
        assert handle.read(3) == b"\xef\xbb\xbf"          # 엑셀이 한글을 깨지 않게


def test_있는_파일은_글자_코드를_따르고_끝_줄바꿈을_채운다(tmp_path, monkeypatch):
    path = tmp_path / "old.csv"
    path.write_bytes("이름,금액\r\n홍길동,100".encode("cp949"))          # 끝에 줄바꿈 없음, 옛 한글
    monkeypatch.setattr(window_utils, "legacy_encoding", lambda oem=False: "cp949")
    _engine()._append_csv_row(str(path), {"content": "${주문번호}\n${금액}", "csv_header": "x\ny"}, "t")
    rows = _rows(str(path), "cp949")
    assert rows == [["이름", "금액"], ["홍길동", "100"], ["A-1001", "12,900원"]]   # 머리글은 다시 안 쓴다


def test_칸이_없으면_멈추고_이유를_말한다(tmp_path):
    try:
        _engine()._append_csv_row(str(tmp_path / "a.csv"), {"content": ""}, "t")
    except ValueError as exc:
        assert "한 줄에 한 칸" in str(exc)
    else:
        raise AssertionError("빈 칸을 받아 줬다")
    assert not os.path.exists(tmp_path / "a.csv")


def test_파일_작업으로_만들고_스크립트로_오간다(monkeypatch):
    import backend.server as server
    eng = MacroEngine()
    eng.cycles = [{"name": "c", "actions": []}]
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "save_snapshot", lambda: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    bad = server.create_file_op(server.FileOpCreateRequest(cycle_index=0, op="append_row", path="C:/a.csv"))
    assert bad["status"] == "error"
    made = server.create_file_op(server.FileOpCreateRequest(
        cycle_index=0, op="append_row", path="C:/a.csv", content="${a}\n${b}", csv_header="A\nB"))
    action = eng.actions[made["action_id"]]
    assert action["csv_header"] == "A\nB"
    line = script_format._format_action_line("정산", action)
    assert "op=append_row" in line and "header=" in line
