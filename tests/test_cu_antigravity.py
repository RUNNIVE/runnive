# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""직접 만든 작은 steps DB로만 시험한다. 원본에는 SQLite 연결을 만들지 않는다."""

import hashlib
import json
import os
import sqlite3

import pytest

from backend.computer_use import antigravity_db, replay
from backend.computer_use.ir import make_adapter
from backend.computer_use.ir.model import TraceIR
from backend.computer_use.library import CULibrary


def _number(n):
    return bytes([n]) if n < 128 else bytes([(n & 127) | 128]) + _number(n >> 7)


def _b(key, value):
    if isinstance(value, int):
        return _number(key << 3) + _number(value)
    if isinstance(value, str):
        value = value.encode()
    return _number(key << 3 | 2) + _number(len(value)) + value


def _call(native, name, args):
    return _b(1, native) + _b(2, name) + _b(3, json.dumps(args, ensure_ascii=False))


def _row(idx, kind, call=None, status=3, body=b"", error=None):
    meta = _b(1, _b(1, 1790000000 + idx)) + (_b(4, call) if call else b"")
    return dict(idx=idx, step_type=kind, status=status, metadata=meta, error_details=error,
                step_payload=_b(1, kind) + _b(4, status) + _b(5, meta) + body)


def samples():
    yield _row(0, 14, body=_b(19, _b(2, "가짜 요청 표식")))
    command = _call("g1", "run_command", {"Cwd": "C:/tmp", "CommandLine": "가짜 명령 표식",
                                          "WaitMsBeforeAsync": 1200})
    yield _row(1, 15, body=_b(20, _b(7, command) + _b(7, _call("g7", "미완료", {}))))
    yield _row(2, 132, command)
    yield _row(3, 5, _call("g2", "write_to_file", {"TargetFile": "a", "CodeContent": "가짜 파일 표식"}))
    yield _row(4, 132, _call("g3", "모르는_도구", {}))
    yield _row(5, 132, _b(1, "g4") + _b(2, "run_command") + _b(3, "{"))
    yield _row(6, 21, _call("g5", "run_command", {"CommandLine": "실패"}), 7, error=_b(1, "error"))
    yield _row(7, 21, _call("g6", "run_command", {"CommandLine": "거절"}), 7, error=_b(1, "user rejected"))
    yield _row(8, 8, _call("g8", "view_file", {}))


def _parse(rows):
    ir = TraceIR("r", "antigravity", "x")
    adapter = make_adapter("antigravity", ir)
    for i, row in enumerate(rows):
        adapter.feed(row, "p", i, i + 1)
    adapter.finish()
    return ir


def test_요청과_호출과_실패를_가르고_제안은_한_번만_센다():
    ir = _parse(samples())
    assert ir.turns["turn@0"]["request"] == "가짜 요청 표식"
    assert len(replay.ledger(ir)["items"]) == 8
    cmd = ir.by_native["g1"]
    assert cmd["command"] == "가짜 명령 표식" and cmd["shell"] == ("powershell" if os.name == "nt" else "?") and cmd["cwd"] == "C:/tmp"
    assert "timeout_s" not in cmd and cmd["status"] == "ok"
    assert ir.by_native["g2"]["files"] == [{"op": "write", "path": "a", "content": "가짜 파일 표식"}]
    assert ir.by_native["g5"]["status"] == "error"
    assert ir.by_native["g6"]["status"] == "denied"
    assert ir.by_native["g8"]["readonly"]
    assert {s["native_id"]: s["class"] for s in ir.skipped} == {"g4": "impossible", "g7": "reask"}


def test_같은_번호를_다시_쓴_호출과_잘린_여러_곳_바꾸기():
    chunks = [{"TargetContent": "가", "ReplacementContent": "나", "AllowMultiple": False}]
    args = {"TargetFile": "a", "ReplacementChunks": chunks}
    call = _call("a", "multi_replace_file_content", args)
    chunks.append({"TargetContent": "다"})
    ir = _parse([_row(0, 5, call, 5), _row(1, 132, _call("a", "multi_replace_file_content", args), 6),
                 _row(2, 132, b"\x12\x05a")])
    assert len(ir.by_native) == 2 and len(ir.skipped) == 1
    assert ir.events[0]["files"][0]["edits"] == [{"old": "가", "new": "나", "all": False}]
    assert ir.events[0]["status"] == "unknown"
    assert ir.events[1]["files"] == [] and ir.events[1]["status"] == "interrupted"


def test_실행_결과의_두_가지_셸_칸은_명령까지_일치할_때만_믿는다():
    def cmd(idx, data):
        body = _b(140, _b(2, _b(6, _b(2, data))))
        return _row(idx, 132, _call(str(idx), "run_command", {"CommandLine": "가"}), body=body)

    ir = _parse([cmd(0, _b(5, "powershell") + _b(6, "가")),
                 cmd(1, _b(28, _b(23, "가") + _b(31, "powershell") + _b(6, 1))),
                 cmd(2, _b(5, "powershell") + _b(6, "나"))])
    # 일치하지 않는 셸 칸은 믿지 않는다. 윈도우에서는 그 명령을 PowerShell로 '추정'한다(2026-12-15, 추정 표시가 붙는다).
    guess = "powershell" if os.name == "nt" else "?"
    assert [(e["shell"], bool(e.get("shell_guessed"))) for e in ir.events] == [
        ("powershell", False), ("powershell", False), (guess, os.name == "nt")]
    assert ir.events[1]["outcome"] == "error"


def _insert(conn, row):
    conn.execute("insert into steps values(:idx,:step_type,:status,:metadata,:error_details,:step_payload)", row)


def _db(path):
    path.parent.mkdir(parents=True)
    conn = sqlite3.connect(path, timeout=0)
    conn.execute("pragma page_size=512")
    conn.execute("pragma journal_mode=wal")
    conn.execute("pragma wal_autocheckpoint=0")
    conn.execute("create table steps(idx integer primary key, step_type integer, status integer,"
                 "metadata blob, error_details blob, step_payload blob)")
    for row in samples():
        _insert(conn, row)
    conn.commit()
    return conn


def _snapshot(root):
    return {p.name: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest()) for p in root.iterdir()}


def _lib(tmp_path):
    return CULibrary(str(tmp_path / "out"), env={"GEMINI_HOME": str(tmp_path),
                     "CLAUDE_CONFIG_DIR": str(tmp_path / "empty"), "CODEX_HOME": str(tmp_path / "empty")})


@pytest.mark.parametrize("folder", ["antigravity", "antigravity-ide", "antigravity-cli"])
def test_찾기와_열기에서_원본을_전혀_바꾸지_않는다(tmp_path, folder, monkeypatch):
    path = tmp_path / folder / "conversations" / "s.db"
    conn = _db(path)
    if folder != "antigravity-ide":
        conn.close()
    path.with_suffix(".pb").write_bytes(b"\xff")
    before = _snapshot(path.parent)
    lib = _lib(tmp_path)
    try:
        with monkeypatch.context() as m:
            m.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("원본 연결"))
            assert not lib.scan_once() and lib._last_error is None
            assert lib.list()["total"] == 0
            assert lib.status()["error_files"] == lib.status()["hidden_work"] == 1
            entry, = lib.records(include_work=True)["records"]
            assert entry["work_count"] == 5
            rid = entry["record_id"]
            lib.open_record(rid)
            ir = lib._holder(rid)[2]["ir"]
            assert len(replay.ledger(ir)["items"]) == 8
            assert _snapshot(path.parent) == before
            m.setattr(antigravity_db.Steps, "_rows", lambda _: pytest.fail("그대로인 DB를 다시 읽음"))
            assert not lib.scan_once() and lib._last_error is None
        for f in (tmp_path / "out").rglob("*.json"):
            assert "표식" not in str(json.loads(f.read_bytes()))
    finally:
        conn.close()


def test_작게_나눠_읽고_도중에도_쓰며_WAL만_바뀌어도_다시_연다(tmp_path):
    path = tmp_path / "antigravity" / "conversations" / "s.db"
    conn = _db(path)
    lib = _lib(tmp_path)
    try:
        def tick():
            summary = lib.scanner.scan(settings={}, budget_bytes=701)
            assert summary["bytes_read"] <= 701
            return summary["unfinished"]

        assert tick()
        for i in range(9, 35):
            _insert(conn, _row(i, 21, _call(str(i), "run_command", {"CommandLine": "x" * 723})))
        conn.commit()  # 읽기가 멈춘 사이에도 잠금 없이 쓸 수 있어야 한다
        for _ in range(500):
            if not tick():
                break
        else:
            pytest.fail("이어 읽지 못함")
        entry, = lib.list(include_work=True)["records"]
        assert entry["work_count"] == 31
        rid = entry["record_id"]
        assert "34" in lib._holder(rid)[2]["ir"].calls
        _insert(conn, _row(35, 21, _call("last", "run_command", {"CommandLine": "끝"})))
        conn.commit()
        assert "last" in lib._holder(rid)[2]["ir"].calls
        lib.scan_once()
        assert lib.get(rid)["work_count"] == 32
        assert "32" in lib.get(rid)["title"]
    finally:
        lib.scanner.close_held()
        conn.close()


def test_커밋하지_않은_행은_보이지_않고_깨진_DB는_바뀔_때까지_건너뛴다(tmp_path):
    path = tmp_path / "antigravity" / "conversations" / "s.db"
    conn = _db(path)
    lib = _lib(tmp_path)
    try:
        path.with_name("bad.db").write_bytes(b"not a database")
        conn.execute("pragma cache_size=3")
        for i in range(9, 30):
            _insert(conn, _row(i, 21, _call(str(i), "run_command", {"CommandLine": "a" * 1200})))
        assert not lib.scan_once()
        assert lib.status()["error_files"] == 1
        entry, = lib.list(include_work=True)["records"]
        assert entry["work_count"] == 5
        assert lib.scanner.scan(settings={})["bytes_read"] == 0
        assert "9" not in lib._holder(entry["record_id"])[2]["ir"].calls
    finally:
        conn.rollback()
        conn.close()


def test_인자가_빈_실행_기록은_되살리거나_한계로_남긴다():
    """2026-12-15 실측: 종류 132 기록 1만 5천여 건이 인자 칸이 비어 '불가능'으로 셌다. 명령은 결과 칸에 글과 폴더가
    있고(인자와 둘 다 있는 4,525건에서 모두 같음), 읽기는 재생할 필요가 없고, 파일에 쓴 내용은 어디에도 없다."""
    from backend.computer_use import replay
    from backend.computer_use.ir import make_adapter
    from backend.computer_use.ir.antigravity import LOST_REASON
    from backend.computer_use.ir.model import TraceIR

    def pb(key, value):
        body = value.encode() if isinstance(value, str) else value
        out, tag = bytearray(), key * 8 + 2
        for n in (tag, len(body)):
            while n > 127:
                out.append(n & 127 | 128)
                n >>= 7
            out.append(n)
        return bytes(out) + body

    def row(idx, name, call_id, result=b""):
        meta = pb(4, pb(1, call_id) + pb(2, name))
        return {"idx": idx, "step_type": 132, "status": 3, "metadata": meta, "step_payload": result}
    result = pb(140, pb(2, pb(3, pb(10, pb(3, pb(1, "make all") + pb(2, "C:\\일"))))))
    ir = TraceIR("r", "antigravity", "s")
    ad = make_adapter("antigravity", ir)
    for r in (row(1, "run_command", "a", result), row(2, "read_file", "b"), row(3, "write_file", "c")):
        ad.feed(r, "p", r["idx"], r["idx"] + 1)
    ad.finish()
    cmd = ir.by_native["a"]
    assert (cmd["command"], cmd["cwd"]) == ("make all", "C:\\일")
    book = {i["id"]: i for i in replay.ledger(ir)["items"]}
    assert book["b"]["class"] == replay.SKIP
    assert book["c"]["class"] == replay.IMPOSSIBLE and book["c"]["reason"] == LOST_REASON
