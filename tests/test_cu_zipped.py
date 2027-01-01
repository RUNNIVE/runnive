# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""압축된 Codex 기록(rollout-….jsonl.zst) — 찾기·열기·제목·근거 그림이 풀린 기록과 같아야 하고, 사본을 만들지 않는다.

실측(2026-12-13): Codex가 오래된 대화를 압축해 둬서 기록 856개 중 802개가 목록에 없었고, 목록에 있던 기록도
압축되면 '원본 대화가 지워짐'이 됐다.
"""
import ast
import os
import shutil

import pytest
from compression import zstd

from backend.computer_use import opener as opener_mod
from backend.computer_use import scanner as scan_mod
from backend.computer_use import zipped
from backend.computer_use.scanner import open_source, record_id_for, source_size
from tests import cu_fixtures
from tests.test_cu_library import Env, _snapshot, codex_cell, codex_meta, write


@pytest.fixture
def env():
    return Env()


def zip_it(path, size_in_head=True):
    """Codex처럼: 수정 시각은 그대로 두고 압축본으로 바꾼다."""
    st = os.stat(path)
    with open(path, "rb") as f:
        data = f.read()
    if size_in_head:
        packed = zstd.compress(data)
    else:
        c = zstd.ZstdCompressor()
        packed = c.compress(data[:100]) + c.compress(data[100:]) + c.flush()
    out = path + ".zst"
    with open(out, "wb") as f:
        f.write(packed)
    os.utime(out, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.remove(path)
    return out


def rec_of(env, sid):
    return env.index()[record_id_for("codex", sid)]


@pytest.mark.parametrize("size_in_head", [True, False])
def test_압축된_기록도_풀린_기록과_똑같이_찾는다(env, size_in_head):
    path = env.codex_file("z1")
    write(path, [codex_meta("z1")] + [codex_cell(f"exec-{i}") for i in range(5)])
    plain, _ = env.scan()
    want = dict(rec_of(env, "z1"))
    shutil.rmtree(env.data)
    packed = zip_it(path, size_in_head)
    sc, summary = env.scan()
    got = rec_of(env, "z1")
    assert not summary["unfinished"] and got["source_refs"][0]["path"] == os.path.abspath(packed)
    skip = {"source_refs", "activity"}
    assert {k: v for k, v in got.items() if k not in skip} == {k: v for k, v in want.items() if k not in skip}
    _sc, again = env.scan(sc)                       # 끝까지 읽은 압축본은 다시 열지 않는다
    assert again["bytes_read"] == 0 and again["files_read"] == 0


def test_읽어_둔_기록이_압축되면_다시_읽지_않고_이어진다(env):
    path = env.codex_file("z2")
    write(path, [codex_meta("z2"), codex_cell("exec-1")])
    sc, _ = env.scan()
    packed = zip_it(path)
    sc, summary = env.scan(sc)
    rec = rec_of(env, "z2")
    assert summary["bytes_read"] == 0 and rec["cu_count"] == 1
    assert rec["readable"] is True and rec["reason"] is None
    assert [r["path"] for r in rec["source_refs"]] == [os.path.abspath(packed)]
    # 대화를 이어 가면 다시 풀리고 덧붙는다
    with zstd.open(packed, "rb") as f:
        data = f.read()
    with open(path, "wb") as f:
        f.write(data)
    os.remove(packed)
    write(path, [codex_cell("exec-2")], mode="a")
    env.scan(sc)
    rec = rec_of(env, "z2")
    assert rec["cu_count"] == 2 and [r["path"] for r in rec["source_refs"]] == [os.path.abspath(path)]


def test_압축본이_찾는_기간_밖이어도_지워졌다고_하지_않는다(env):
    path = env.codex_file("z3")
    write(path, [codex_meta("z3"), codex_cell("exec-1")])
    sc, _ = env.scan()
    env.age(path, 40 * 86400)
    zip_it(path)
    sc.scan(settings={"providers": {"codex": True, "claude_code": True}, "range_days": 30})
    assert rec_of(env, "z3")["readable"] is True


def test_예전_판이_지워졌다고_적어_둔_기록은_되살아난다(env):
    path = env.codex_file("z4")
    write(path, [codex_meta("z4"), codex_cell("exec-1")])
    sc, _ = env.scan()
    keep = os.path.join(env.root, "keep.jsonl")
    os.replace(path, keep)
    env.scan(sc)
    assert rec_of(env, "z4")["reason"] == "source_deleted"
    os.replace(keep, path)
    zip_it(path)
    env.scan(sc)
    rec = rec_of(env, "z4")
    assert rec["readable"] is True and rec["reason"] is None and rec["status"] != "unreadable"


def test_압축하는_사이_둘_다_있으면_한_번만_센다(env):
    path = env.codex_file("z5")
    write(path, [codex_meta("z5"), codex_cell("exec-1")])
    shutil.copy2(path, path + ".keep")
    zip_it(path)
    os.replace(path + ".keep", path)
    env.scan()
    rec = rec_of(env, "z5")
    assert rec["cu_count"] == 1 and [r["path"] for r in rec["source_refs"]] == [os.path.abspath(path)]


def test_큰_압축_기록은_나눠_읽어도_결과가_같고_앞을_다시_풀지_않는다(env, monkeypatch):
    monkeypatch.setattr(scan_mod, "READ_CHUNK", 700)
    monkeypatch.setattr(scan_mod, "MIN_CHUNK", 1)
    path = env.codex_file("z6")
    write(path, [codex_meta("z6")] + [codex_cell(f"exec-{i}") for i in range(30)])
    total = os.path.getsize(path)
    zip_it(path)
    opened = []
    real = scan_mod.open_source
    monkeypatch.setattr(scan_mod, "open_source", lambda p: opened.append(p) or real(p))
    sc = env.scanner()
    rounds, read = 0, 0
    while True:
        _sc, summary = env.scan(sc, budget_bytes=2000)
        rounds, read = rounds + 1, read + summary["bytes_read"]
        if not summary["unfinished"]:
            break
        assert rounds < 100
    assert rounds > 5 and rec_of(env, "z6")["cu_count"] == 30
    # 한 번 열어 이어 읽었다. 두 번 세는 것은 차례마다 덜 끝난 마지막 줄뿐이다
    assert len(opened) == 1 and total <= read < total + rounds * 700
    assert sc._held is None


def test_나눠_읽다_앱을_껐다_켜도_이어_읽는다(env, monkeypatch):
    monkeypatch.setattr(scan_mod, "READ_CHUNK", 700)
    monkeypatch.setattr(scan_mod, "MIN_CHUNK", 1)
    path = env.codex_file("z7")
    write(path, [codex_meta("z7")] + [codex_cell(f"exec-{i}") for i in range(20)])
    packed = zip_it(path)
    sc, first = env.scan(budget_bytes=3000)
    assert first["unfinished"]
    os.replace(packed, packed + ".moved")           # 읽는 중에 손잡이를 쥐고 있어도 옮기고 지울 수 있다
    os.replace(packed + ".moved", packed)
    sc.close_held()
    while env.scan(env.scanner(), budget_bytes=3000)[1]["unfinished"]:      # 매번 새 스캐너 = 다시 켠 앱
        pass
    assert rec_of(env, "z7")["cu_count"] == 20


def test_깨진_압축_기록은_찾기를_멈추지_않고_1분마다_다시_풀지도_않는다(env):
    bad = env.codex_file("z8")
    write(bad, [codex_meta("z8")] + [codex_cell(f"exec-{i}") for i in range(400)])
    packed = zip_it(bad)
    with open(packed, "r+b") as f:
        f.truncate(os.path.getsize(packed) // 2)
    good = env.codex_file("z9")
    write(good, [codex_meta("z9"), codex_cell("other-1")])
    sc, _ = env.scan()
    assert rec_of(env, "z9")["cu_count"] == 1
    _sc, again = env.scan(sc)
    assert again["bytes_read"] == 0 and not again["unfinished"]


def test_스캔은_압축_원본을_바꾸지_않고_푼_사본을_만들지_않는다(env):
    path = env.codex_file("z10")
    write(path, [codex_meta("z10"), codex_cell("exec-1")])
    zip_it(path)
    before = _snapshot(env.codex)
    env.scan()
    assert _snapshot(env.codex) == before
    names = [n for _d, _s, files in os.walk(env.data) for n in files]
    assert not any("jsonl" in n or n.endswith(".zst") for n in names)


@pytest.mark.parametrize("islands", [False, True])
def test_압축된_기록을_열면_작업·제목·근거_그림이_풀린_기록과_같다(env, monkeypatch, islands):
    if islands:
        monkeypatch.setattr(opener_mod, "WHOLE_LIMIT", 0)        # 큰 기록처럼 섬만 골라 읽는 길
    scenario = [{"turn": "메모장에 적어 줘"}, {"shot": 1}, {"click": [300, 200], "desc": "입력란"}, {"shot": 2},
                {"type": "안녕", "desc": "글 추가"}, {"shot": 3}]
    built = cu_fixtures.codex("z11", scenario)
    path = env.codex_file("z11")
    write(path, built.lines)

    def look():
        lib = env.lib()
        lib.store.save_settings(dict(lib.settings(), enabled=True, range_days=None))
        while lib.scan_once():
            pass
        assert lib._last_error is None
        rid = record_id_for("codex", "z11")
        out = lib.open_record(rid)
        steps = [s for t in out["tasks"] for s in lib.task_detail(rid, t["id"])["steps"]]
        pics = [lib.evidence(rid, s["id"], w) for s in steps for w in ("before", "after")]
        return lib.list()["records"][0]["title"], [(s["id"], s["label"]) for s in steps], pics

    want = look()
    assert any(want[2])
    shutil.rmtree(env.data)
    zip_it(path)
    assert look() == want


def test_압축을_푼_손잡이는_보통_파일처럼_읽힌다(env):
    path = os.path.join(env.root, "a.jsonl")
    data = b"".join(b"%d:" % i + b"x" * (i % 97) + b"\n" for i in range(5000))
    with open(path, "wb") as f:
        f.write(data)
    packed = zip_it(path)
    assert source_size(packed) == len(data)
    with open_source(packed) as h:
        assert h.readline() == data[:data.index(b"\n") + 1]
        h.seek(1000)
        assert h.read(50) == data[1000:1050]
        h.unread(data[1040:1050])
        assert h.tell() == 1040 and h.read(30) == data[1040:1070]
        h.seek(10)                                   # 뒤로
        assert h.read(5) == data[10:15]
        h.seek(len(data) + 5)
        assert h.read(10) == b""


def test_원본은_open_source_한_문으로만_연다():
    """압축된 기록을 잊는 새 길이 생기지 않게: 원본을 여는 자리는 open_source뿐이다(open_shared는 그 안에서만)."""
    root = os.path.dirname(scan_mod.__file__)
    bad = []
    for folder, _dirs, files in os.walk(root):
        for name in files:
            if not name.endswith(".py"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("open_shared", "open"):
                        bad.append((name, fn.name))
    # open_shared 자신 · 유일한 문 · 압축 머리만 보는 두 자리 · 풀린 파일만 오는 _scan_file · RUNNIVE 자기 파일(store)
    allowed = {("scanner.py", "open_shared"), ("scanner.py", "open_source"), ("scanner.py", "source_size"),
               ("scanner.py", "_read_before_zip"), ("scanner.py", "_scan_file"),
               ("library.py", "_mark_salt")}           # RUNNIVE 자기 파일
    assert {b for b in bad if b[0] != "store.py"} == allowed
    assert zipped.is_zipped("a.jsonl.ZST") and zipped.plain_name("a.jsonl.zst") == "a.jsonl"


def test_목록_만들기가_오래_걸려도_읽기_예산을_다_쓰지_않는다(env, monkeypatch):
    """2026-12-15 실측: 기록 836개에서 목록 만들기(2.05초)가 찾기 한 번의 예산(2초)을 넘겨, 매번 아무것도 읽지 못하고
    '덜 끝남'만 돌려줬다 - 앱은 0.5초마다 목록만 다시 만들었다."""
    import time as time_mod
    for i in range(3):
        write(env.codex_file(f"s{i}"), [codex_meta(f"s{i}"), codex_cell(f"c{i}")])
    sc = env.scanner()
    real = sc._list

    def slow(*a, **k):
        out = real(*a, **k)
        time_mod.sleep(0.3)
        return out
    monkeypatch.setattr(sc, "_list", slow)
    settings = {"providers": {"claude_code": True, "codex": True}, "range_days": None}
    first = sc.scan(settings=settings, budget_seconds=0.2)
    assert first["files_read"] >= 1
    while sc.scan(settings=settings, budget_seconds=0.2)["unfinished"]:
        pass
    assert len(env.index()) == 3
    assert sc.scan(settings=settings, budget_seconds=0.2)["unfinished"] is False      # 할 일이 없으면 덜 끝남이 아니다
