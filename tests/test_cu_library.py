# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.1 AI Computer Use 기록 발견·색인 - 원본 불변, 내용 복사 금지, 중복 없음, 증분 읽기.

실제 대화는 쓰지 않는다. Claude Code·Codex 기록의 **구조**(실측한 키·줄 모양)를 흉내 낸 합성 파일로만 시험한다.
설계: docs/superpowers/plans/2026-10-09-ornel-4.1-cu-library-discovery.md 12절.
"""
import hashlib
import json
import os
import sys
import tempfile
import time

import pytest

from backend.computer_use import scanner as scan_mod
from backend.computer_use.library import CULibrary
from backend.computer_use.scanner import Scanner, open_shared, record_id_for
from backend.computer_use.store import CUStore

# 원본에만 있고 Ornel 저장소에는 절대 없어야 하는 표식들(시험 10)
SENT = {
    "request": "요청표식_사용자가쓴글_7731",
    "typed": "입력표식_비밀번호_hunter2",
    "code": "코드표식_sky_code_5521",
    "window": "창제목표식_급여명세서",
    "url": "admin.shop.example/orders/9912",
    "base": "기본지시문표식_BASE_INSTRUCTIONS",
    "thinking": "생각표식_내부추론_4410",
    "title": "제목표식_세션제목_6602",
}
T0 = 1791500000.0


def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))


# ---------------------------------------------------------------- 합성 기록 만들기
def claude_cu(sid, tid, tool="left_click", t=T0, extra=None):
    inp = {"coordinate": [10, 20], "action_summary": f"Clicks {SENT['window']}"}
    if tool == "type":
        inp = {"text": SENT["typed"]}
    if tool == "request_access":
        inp = {"apps": ["Notepad"], "reason": SENT["request"]}
    inp.update(extra or {})
    return {"type": "assistant", "sessionId": sid, "timestamp": _iso(t), "version": "2.1.293",
            "message": {"role": "assistant", "content": [
                {"type": "thinking", "thinking": SENT["thinking"]},
                {"type": "tool_use", "id": tid, "name": "mcp__computer-use__" + tool, "input": inp}]}}


def claude_result(sid, tid, t=T0):
    return {"type": "user", "sessionId": sid, "timestamp": _iso(t),
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid,
                                                     "content": [{"type": "text", "text": SENT["window"]}]}]}}


def claude_text(sid, text, t=T0, role="user"):
    return {"type": role, "sessionId": sid, "timestamp": _iso(t),
            "message": {"role": role, "content": [{"type": "text", "text": text}]}}


def claude_title(sid, text):
    return {"type": "custom-title", "sessionId": sid, "customTitle": text}


def codex_meta(sid, t=T0, forked_from=None, subagent_parent=None):
    source = "vscode" if not subagent_parent else {"subagent": {"thread_spawn": {"parent_thread_id": subagent_parent}}}
    return {"timestamp": _iso(t), "type": "session_meta", "payload": {
        "id": sid, "timestamp": _iso(t), "cli_version": "0.162.0", "originator": "Codex Desktop", "source": source,
        "forked_from_id": forked_from, "cwd": "C:/secret/" + SENT["window"], "base_instructions": SENT["base"]}}


def codex_cell(cell_id, method="click", t=T0, ordinal=None):
    code = f"await sky.{method}({{x:1,y:2,text:'{SENT['typed']}'}}); // {SENT['code']}"
    rec = {"timestamp": _iso(t), "type": "event_msg", "payload": {
        "type": "item_completed", "item": {"type": "McpToolCall", "id": cell_id, "server": "node_repl", "tool": "js",
                                           "arguments": {"code": code, "title": SENT["title"]}, "status": "completed"}}}
    if ordinal is not None:
        rec["ordinal"] = ordinal
    return rec


def codex_user(text, t=T0):
    return {"timestamp": _iso(t), "type": "response_item",
            "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}


def codex_turn(kind, t=T0):
    return {"timestamp": _iso(t), "type": "event_msg", "payload": {"type": kind}}


def write(path, records, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


class Env:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="cu41_")
        self.claude = os.path.join(self.root, "claude")
        self.codex = os.path.join(self.root, "codex")
        self.data = os.path.join(self.root, "ornel")
        self.env = {"CLAUDE_CONFIG_DIR": self.claude, "CODEX_HOME": self.codex}
        self.now = T0 + 10_000

    def claude_file(self, sid, project="proj"):
        return os.path.join(self.claude, "projects", project, sid + ".jsonl")

    def codex_file(self, sid, day="2026/10/09", archived=False):
        name = f"rollout-2026-10-09T00-00-00-{sid}.jsonl"
        return os.path.join(self.codex, "archived_sessions", name) if archived else \
            os.path.join(self.codex, "sessions", *day.split("/"), name)

    def scanner(self):
        return Scanner(CUStore(os.path.join(self.data, "computer_use")), clock=lambda: self.now, env=self.env)

    def scan(self, sc=None, **kw):
        sc = sc or self.scanner()
        settings = {"providers": {"claude_code": True, "codex": True}, "range_days": None}
        return sc, sc.scan(settings=settings, **kw)

    def index(self):
        return CUStore(os.path.join(self.data, "computer_use")).load_index()["records"]

    def lib(self, **kw):
        lib = CULibrary(self.data, env=self.env, clock=lambda: self.now, **kw)
        return lib

    def age(self, path, seconds_ago):
        t = self.now - seconds_ago
        os.utime(path, (t, t))


@pytest.fixture
def env():
    return Env()


# ---------------------------------------------------------------- 1. Claude: 실제 호출만 기록
def test_Claude_실제_CU_호출이_있는_세션만_한_기록이_된다(env):
    write(env.claude_file("s-mention"), [
        claude_text("s-mention", "mcp__computer-use__left_click 도구를 설명합니다", role="assistant")])
    write(env.claude_file("s-real"), [
        claude_text("s-real", SENT["request"]),
        claude_cu("s-real", "toolu_1", "request_access"), claude_result("s-real", "toolu_1"),
        claude_cu("s-real", "toolu_2", "screenshot"), claude_result("s-real", "toolu_2"),
        claude_cu("s-real", "toolu_3", "left_click"), claude_result("s-real", "toolu_3"),
        claude_cu("s-real", "toolu_4", "type"), claude_result("s-real", "toolu_4")])
    env.scan()
    recs = env.index()
    assert list(recs) == [record_id_for("claude_code", "s-real")]
    rec = next(iter(recs.values()))
    assert rec["cu_count"] == 4 and rec["acting_count"] == 2 and rec["apps"] == ["Notepad"]
    assert rec["source_refs"] == [{"path": os.path.abspath(env.claude_file("s-real")), "role": "own"}]


# ---------------------------------------------------------------- 2. Claude fork: 사본은 한 번만
def test_Claude_fork_사본은_부모_기록에_사본_출처로만_붙고_다시_세지_않는다(env):
    parent_lines = [claude_cu("p", "toolu_a"), claude_result("p", "toolu_a"),
                    claude_cu("p", "toolu_b", "type"), claude_result("p", "toolu_b")]
    write(env.claude_file("p"), parent_lines)
    write(env.claude_file("c"), parent_lines + [claude_cu("c", "toolu_c"), claude_result("c", "toolu_c")])
    env.scan()
    recs = env.index()
    parent = recs[record_id_for("claude_code", "p")]
    child = recs[record_id_for("claude_code", "c")]
    assert parent["cu_count"] == 2 and child["cu_count"] == 1
    assert sorted(r["role"] for r in parent["source_refs"]) == ["copy", "own"]


# ---------------------------------------------------------------- 3. Codex: 식별·하위 스레드·관찰만
def test_Codex_하위_스레드와_관찰만_한_세션(env):
    write(env.codex_file("main1"), [codex_meta("main1"), codex_user(SENT["request"]), codex_turn("task_started"),
                                   codex_cell("exec-1", "click"), codex_cell("exec-2", "type_text"),
                                   codex_turn("task_complete")])
    write(env.codex_file("sub1"), [codex_meta("sub1", subagent_parent="main1"), codex_cell("exec-9", "click")])
    write(env.codex_file("sub2"), [codex_meta("sub2", subagent_parent="main1"), codex_user("no cu here")])
    write(env.codex_file("look"), [codex_meta("look"), codex_cell("exec-5", "list_apps")])
    env.scan()
    recs = env.index()
    assert record_id_for("codex", "sub2") not in recs
    sub = recs[record_id_for("codex", "sub1")]
    assert sub["kind"] == "subagent" and sub["parent"] == "main1"
    main = recs[record_id_for("codex", "main1")]
    assert main["cu_count"] == 2 and main["acting_count"] == 2 and main["format"]["version"] == "0.162.0"
    lib = env.lib()
    visible = {r["record_id"] for r in lib.list()["records"]}
    assert record_id_for("codex", "look") not in visible          # 관찰만 → 기본 숨김
    assert lib.list()["observe_only_count"] == 1
    assert record_id_for("codex", "look") in {r["record_id"] for r in lib.list(observe_only=True)["records"]}


# ---------------------------------------------------------------- 4. Codex fork(새 시각·같은 번호)·보관 이동
@pytest.mark.parametrize("child_first", [True, False])
def test_Codex_fork_사본은_읽는_순서와_상관없이_부모가_주인이다(env, child_first):
    history = [codex_cell("exec-1", "click", T0 + 1), codex_cell("exec-2", "type_text", T0 + 2)]
    copied = [codex_cell("exec-1", "click", T0 + 500), codex_cell("exec-2", "type_text", T0 + 500)]   # 시각은 새로 적힌다
    write(env.codex_file("par"), [codex_meta("par", T0)] + history)
    write(env.codex_file("kid"), [codex_meta("kid", T0 + 400, forked_from="par")] + copied + [codex_cell("exec-3", "click", T0 + 600)])
    env.age(env.codex_file("par"), 9000 if child_first else 100)
    env.age(env.codex_file("kid"), 100 if child_first else 9000)
    env.scan()
    recs = env.index()
    assert recs[record_id_for("codex", "par")]["cu_count"] == 2
    assert recs[record_id_for("codex", "kid")]["cu_count"] == 1


def test_Codex_보관_폴더로_옮겨지면_다시_읽지_않고_출처만_바뀐다(env):
    live = env.codex_file("m1")
    write(live, [codex_meta("m1"), codex_cell("exec-1")])
    sc, _ = env.scan()
    arch = env.codex_file("m1", archived=True)
    os.makedirs(os.path.dirname(arch), exist_ok=True)
    os.replace(live, arch)
    sc, summary = env.scan(sc)
    assert summary["bytes_read"] == 0
    rec = env.index()[record_id_for("codex", "m1")]
    assert rec["cu_count"] == 1 and rec["source_refs"][0]["path"] == os.path.abspath(arch)


# ---------------------------------------------------------------- 5. 증분·덜 쓰인 줄
def test_덧붙인_부분만_읽고_덜_쓰인_마지막_줄은_다음에_읽는다(env):
    path = env.claude_file("inc")
    write(path, [claude_cu("inc", "toolu_1"), claude_result("inc", "toolu_1")])
    sc, first = env.scan()
    tail = json.dumps(claude_cu("inc", "toolu_2"), ensure_ascii=False)
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(tail[:40])                     # 덜 쓰인 줄
    sc, second = env.scan(sc)
    assert env.index()[record_id_for("claude_code", "inc")]["cu_count"] == 1
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(tail[40:] + "\n")
    sc, third = env.scan(sc)
    assert env.index()[record_id_for("claude_code", "inc")]["cu_count"] == 2
    assert third["bytes_read"] == len((tail + "\n").encode("utf-8"))


def test_거대한_줄은_풀지_않고_건너뛰며_파일은_계속_나아간다(env, monkeypatch):
    monkeypatch.setattr(scan_mod, "HUGE_LINE", 4096)
    path = env.codex_file("big")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(codex_meta("big")) + "\n")
        f.write(json.dumps({"type": "compacted", "payload": {"message": "x" * 50_000, "node_repl": True}}) + "\n")
        f.write(json.dumps(codex_cell("exec-after")) + "\n")
    env.scan()
    assert env.index()[record_id_for("codex", "big")]["cu_count"] == 1


# ---------------------------------------------------------------- 6. 다시 쓰임·해석기 버전
def test_다시_쓰인_파일은_처음부터_읽고_해석기가_바뀌면_그_provider만_다시(env, monkeypatch):
    c = env.claude_file("rw")
    write(c, [claude_cu("rw", "toolu_1"), claude_cu("rw", "toolu_2")])
    x = env.codex_file("cx")
    write(x, [codex_meta("cx"), codex_cell("exec-1")])
    sc, _ = env.scan()
    write(c, [claude_cu("rw", "toolu_9")])                # 작아짐 = 다시 쓰임
    sc, s2 = env.scan(sc)
    assert s2["files_read"] == 1
    from backend.computer_use import sources
    monkeypatch.setattr(sources.CodexSource, "parser_version", sources.CodexSource.parser_version + 1)
    sc, s3 = env.scan(env.scanner())
    assert s3["files_read"] == 1 and s3["bytes_read"] == os.path.getsize(x)


# ---------------------------------------------------------------- 7. 활동 상태
def test_활동_상태는_기록중에서_조용해지면_끝난것으로_다시_쓰이면_이어서(env):
    path = env.claude_file("act")
    write(path, [claude_cu("act", "toolu_1"), claude_result("act", "toolu_1")])
    env.age(path, 10)
    sc, _ = env.scan()
    rid = record_id_for("claude_code", "act")
    assert env.index()[rid]["activity"]["state"] == "active" and env.index()[rid]["status"] == "recording"
    env.now += 600
    sc, _ = env.scan(sc)
    assert env.index()[rid]["activity"]["state"] == "probably_finished" and env.index()[rid]["status"] == "new"
    write(path, [claude_cu("act", "toolu_2"), claude_result("act", "toolu_2")], mode="a")
    env.age(path, 1)
    sc, _ = env.scan(sc)
    assert env.index()[rid]["activity"]["state"] == "resumed" and env.index()[rid]["status"] == "recording"


def test_결과를_기다리는_호출이_있으면_조용해도_기록중이다(env):
    path = env.claude_file("pend")
    write(path, [claude_cu("pend", "toolu_1")])
    env.age(path, 5000)
    env.scan()
    assert env.index()[record_id_for("claude_code", "pend")]["activity"]["basis"] == "pending_call"


# ---------------------------------------------------------------- 8~10. 원본 불변·지우기 공유·복사 금지
def _snapshot(root):
    out = {}
    for d, _x, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            st = os.stat(p)
            out[p] = (st.st_size, st.st_mtime_ns, hashlib.sha256(open(p, "rb").read()).hexdigest())
    return out


def _populate(env):
    write(env.claude_file("s1"), [claude_text("s1", SENT["request"]), claude_title("s1", SENT["title"]),
                                  claude_cu("s1", "toolu_1", "type"), claude_result("s1", "toolu_1")])
    write(env.codex_file("x1"), [codex_meta("x1"), codex_user(SENT["request"]), codex_cell("exec-1", "type_text")])


def test_스캔은_원본_파일을_바꾸지_않고_원본_폴더에_아무것도_만들지_않는다(env):
    _populate(env)
    before = {**_snapshot(env.claude), **_snapshot(env.codex)}
    lib = env.lib()
    env.scan()
    lib.list()                      # 제목 읽기까지
    after = {**_snapshot(env.claude), **_snapshot(env.codex)}
    assert before == after


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 공유 모드")
def test_읽는_중에도_원본을_옮기고_지울_수_있다(env):
    path = env.claude_file("open")
    write(path, [claude_cu("open", "toolu_1")])
    with open_shared(path) as handle:
        os.replace(path, path + ".moved")
        os.remove(path + ".moved")
        assert handle.read(1)


def test_Ornel_저장소에는_대화_내용이_하나도_없다(env):
    _populate(env)
    lib = env.lib()
    env.scan()
    listed = lib.list()
    lib.update(listed["records"][0]["record_id"], opened=True)
    blob = b""
    for d, _x, files in os.walk(os.path.join(env.data, "computer_use")):
        for f in files:
            blob += open(os.path.join(d, f), "rb").read()
    text = blob.decode("utf-8")
    for name, marker in SENT.items():
        assert marker not in text, f"{name} 표식이 Ornel 저장소에 들어갔습니다"
    # 화면에 보일 제목은 메모리에서 만든다(Claude는 세션 제목, Codex는 첫 요청 첫 줄). 위에서 본 대로 디스크에는 없다.
    # 비밀번호·전화·카드로 보이는 번호만 가린다(test_제목은_계산할_숫자를_보여_주고_…)
    titles = {r["provider"]: (r["title"], r["title_source"]) for r in listed["records"]}
    assert titles["claude_code"][1] == "provider_title"
    assert titles["codex"] == (SENT["request"], "first_request")


# ---------------------------------------------------------------- 11. 묘비·깨진 파일
def test_지운_기록은_다음_스캔에서_되살아나지_않고_되살리기로_돌아온다(env):
    _populate(env)
    lib = env.lib()
    env.scan()
    rid = record_id_for("codex", "x1")
    lib.forget(rid)
    env.scan()
    assert rid not in env.index()
    lib.restore_forgotten()
    env.scan()
    assert rid in env.index()


def test_깨진_목록은_버리고_다시_만든다(env):
    _populate(env)
    env.scan()
    open(os.path.join(env.data, "computer_use", "index.json"), "w").write("{broken")
    open(os.path.join(env.data, "computer_use", "cursors.json"), "w").write("{broken")
    sc = env.scanner()
    env.scan(sc)
    assert len(env.index()) == 2 and sc.store.rebuilt


# ---------------------------------------------------------------- 12. 실행 중에는 미룬다
def test_매크로가_실행_중이면_찾기를_미룬다(env):
    _populate(env)
    lib = env.lib(busy=lambda: True)
    lib.store.save_settings(dict(lib.settings(), enabled=True, range_days=None))
    unfinished = lib.scan_once()
    assert unfinished and env.index() == {}


# ---------------------------------------------------------------- 서버: 목록은 앱 화면만
class _Req:
    def __init__(self, headers=None):
        self.headers = headers or {}


def test_목록_조회는_앱_화면_표식이_있어야_하고_바꾸기는_앱_창에서만(env, monkeypatch):
    import backend.server as srv
    _populate(env)
    lib = env.lib()
    env.scan()
    monkeypatch.setattr(srv, "cu_library", lib)
    denied = srv.cu_records(_Req())
    assert getattr(denied, "status_code", 200) == 403
    ok = srv.cu_records(_Req({"x-ornel-app": "1"}))
    assert ok["total"] == 2
    rid = ok["records"][0]["record_id"]
    assert getattr(srv.cu_record_forget(rid, _Req()), "status_code", 200) == 403
    assert srv.cu_record_forget(rid, _Req({"origin": "http://127.0.0.1:8000"}))["status"] == "forgotten"


def test_제목은_계산할_숫자를_보여_주고_비밀일_수_있는_것은_무엇을_가렸는지_적는다():
    """●●●로 바꾼 제목이 깨진 화면처럼 보였다(2026-12-27). 가릴 것은 그대로 가리되 이름을 적는다."""
    from backend.computer_use.library import _clean_title
    for shown in ("계산기로 4837 × 29를 계산해", "2026-12-24 보고서 정리", "매출 합계 10000원"):
        assert _clean_title(shown) == shown
    for text, hidden, word in (("비밀번호 4837을 입력해", "4837", "(가린 번호)"), ("otp code 482913 입력", "482913", "(가린 번호)"),
                               ("010-1234-5678로 문자", "1234", "(가린 번호)"), ("1234-5678-9012-3456 결제", "9012", "(가린 번호)"),
                               ("900101-1234567 확인", "900101", "(가린 번호)"), ("주문 12345678 조회", "12345678", "(가린 번호)"),
                               ("https://a.b/c?key=1 열어줘", "key", "(웹 주소)"), ("a@b.com 에게 메일", "a@b", "(이메일)"),
                               ("sk-abcdefghijklmnopqrstuv 추가해", "abcdef", "(가린 값)")):
        title = _clean_title(text)
        assert hidden not in title and word in title and "●" not in title, title
    assert _clean_title("https://a.b/c") is None      # 가린 것뿐이면 제목으로 쓰지 않는다
