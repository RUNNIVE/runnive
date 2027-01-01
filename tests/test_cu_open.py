# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.2 기록 열기 → Trace IR → 작업 나누기·이름 — 원본 불변, 메모리 전용, 결정적, 안전한 이름.

실제 대화는 쓰지 않는다. tests/cu_fixtures.py가 Claude Code·Codex 기록 구조를 흉내 낸 합성 기록을 만든다.
설계: docs/superpowers/plans/2026-10-09-ornel-4.2-cu-open-ir-segmentation.md 13절.
"""
import glob
import hashlib
import json
import os
import tempfile

import pytest

from backend.computer_use import analysis as an
from backend.computer_use import opener as op_mod
from backend.computer_use.library import CULibrary
from backend.computer_use.scanner import record_id_for
from tests import cu_fixtures as fx

SCENARIOS = os.path.join(os.path.dirname(__file__), "fixtures", "cu_scenarios")
THINKING = "생각표식_내부추론_4410"
BASE = "기본지시문표식_BASE_INSTRUCTIONS"


class Env:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="cu42_")
        self.env = {"CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude"), "CODEX_HOME": os.path.join(self.root, "codex")}
        self.data = os.path.join(self.root, "ornel")
        self.now = fx.T0 + 999_999
        self._lib = None

    def claude_path(self, sid, project="p"):
        return os.path.join(self.env["CLAUDE_CONFIG_DIR"], "projects", project, sid + ".jsonl")

    def codex_path(self, sid):
        return os.path.join(self.env["CODEX_HOME"], "sessions", "2026", "10", "09", f"rollout-2026-10-09T00-00-00-{sid}.jsonl")

    def claude(self, sid, steps, **kw):
        built = fx.claude(sid, fx.expand(steps), **kw)
        fx.write(self.claude_path(sid), built.lines)
        return built

    def codex(self, sid, steps, **kw):
        built = fx.codex(sid, fx.expand(steps), **kw)
        fx.write(self.codex_path(sid), built.lines)
        return built

    @property
    def lib(self):
        if self._lib is None:
            self._lib = CULibrary(self.data, env=self.env, clock=lambda: self.now)
            self._lib.store.save_settings(dict(self._lib.settings(), enabled=True, range_days=None))
        return self._lib

    def open(self, provider, sid):
        self.lib.scan_once()
        rid = record_id_for(provider, sid)
        return rid, self.lib.open_record(rid)

    def tasks(self, rid):
        return self.lib.opener.cache[rid]["tasks"]

    def ir(self, rid):
        return self.lib.opener.cache[rid]["ir"]


@pytest.fixture
def env():
    return Env()


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


BASIC = [
    {"turn": "메모장을 열고 '안녕하세요'를 사용해 줘"},
    {"shot": 1}, {"open": "Notepad"}, {"shot": 2},
    {"click": [300, 200], "desc": "Click the text area"},
    {"type": "안녕하세요", "desc": "Type 안녕하세요 into the note"},
    {"shot": 3},
]


# ---------------------------------------------------------------- 1. Claude 어댑터
def test_Claude_어댑터는_묶음_오류_그림을_읽고_생각_글은_IR에_없다(env):
    env.claude("c1", [
        {"turn": "버튼을 눌러 줘"},
        {"shot": 1},
        {"batch": [{"click": [10, 10], "desc": "Click A"}, {"type": "abc"}, {"shot": 2}]},
        {"click": [50, 50], "desc": "Click B", "err": True},
        {"shot": 2},
    ])
    fx.write(env.claude_path("c1"), [{"type": "assistant", "sessionId": "c1", "timestamp": fx.iso(fx.T0 + 99),
                                      "message": {"role": "assistant", "content": [
                                          {"type": "thinking", "thinking": THINKING}]}}], mode="a")
    rid, out = env.open("claude_code", "c1")
    ir = env.ir(rid)
    kinds = [e["kind"] for e in ir.events]
    assert kinds == ["screenshot", "pointer.click", "text.input", "screenshot", "pointer.click", "screenshot"]
    batch = [e for e in ir.events if e["call"] == ir.events[1]["native_id"]]
    assert [e["native_id"].split("#")[-1] for e in batch][1:] == ["1", "2"]
    assert batch[-1]["media"] and batch[-1]["media"][0]["hash"] is not None      # 묶음 안 캡처에 그림이 붙는다
    assert ir.events[4]["outcome"] == "error"
    assert THINKING not in json.dumps(ir.events, ensure_ascii=False, default=str)
    assert ir.stats["skipped_thinking"] == 1                # 생각만 든 줄은 풀지도 않는다
    assert all(THINKING not in json.dumps(t, ensure_ascii=False) for t in ir.turns.values())


# ---------------------------------------------------------------- 2. Codex 어댑터
def test_Codex_어댑터는_셀_안_여러_호출_옛_cua_압축줄_중단을_다룬다(env):
    built = env.codex("x1", [
        {"turn": "메모장에 사용해 줘"},
        {"batch": [{"shot": 1}, {"click": [300, 200]}, {"type": "hello"}], "desc": "메모장에 사용"},
        {"abort": True},
    ])
    path = env.codex_path("x1")
    extra = [
        # 옛 형식: function_call(mcp__cua_repl)와 같은 번호의 item_completed가 둘 다 있다 - 한 번만
        {"timestamp": fx.iso(fx.T0 + 500), "ordinal": 90, "type": "event_msg", "payload": {"type": "task_started", "turn_id": "t-old"}},
        {"timestamp": fx.iso(fx.T0 + 501), "ordinal": 91, "type": "response_item", "payload": {
            "type": "function_call", "namespace": "mcp__cua_repl", "name": "js", "call_id": "old-1",
            "arguments": json.dumps({"code": "await sky.click({x: 3, y: 4});", "title": "옛 셀"})}},
        {"timestamp": fx.iso(fx.T0 + 502), "ordinal": 92, "type": "event_msg", "payload": {
            "type": "item_completed", "turn_id": "t-old", "item": {"type": "McpToolCall", "id": "old-1", "server": "cua_repl",
                                                                     "tool": "js", "arguments": {"code": "await sky.click({x: 3, y: 4});"},
                                                                     "result": {"content": [], "isError": False}}}},
        # 압축 줄: 안에 든 옛 항목 사본·요약 글은 쓰지 않는다
        {"timestamp": fx.iso(fx.T0 + 503), "ordinal": 93, "type": "compacted", "payload": {
            "message": "압축요약표식_9931", "replacement_history": [{"type": "function_call", "name": "js",
                                                                 "arguments": "await sky.click({x:9,y:9})"}]}},
        {"timestamp": fx.iso(fx.T0 + 504), "ordinal": 94, "type": "event_msg", "payload": {"type": "task_complete", "turn_id": "t-old"}},
    ]
    fx.write(path, extra, mode="a")
    rid, out = env.open("codex", "x1")
    ir = env.ir(rid)
    natives = [e["native_id"] for e in ir.events]
    assert natives[:3] == [natives[0], natives[0] + "#1", natives[0] + "#2"]
    assert natives.count("old-1") == 1 and "old-1#1" not in natives
    assert "압축요약표식_9931" not in json.dumps(ir.events, ensure_ascii=False, default=str)
    assert BASE not in json.dumps(ir.turns, ensure_ascii=False)
    statuses = {t["status"] for t in ir.turns.values()}
    assert "aborted" in statuses
    assert out["tasks"][0]["outcome"] == "aborted"
    click = ir.events[1]
    assert click["point"]["fw"] == fx.IMG[0]          # 같은 셀의 캡처 그림 좌표


# ---------------------------------------------------------------- 3. fork 사본으로 열어도 같다
def test_Claude_fork_사본으로_열어도_원본과_같은_작업이다(env):
    parent = fx.claude("parent", fx.expand(BASIC))
    fx.write(env.claude_path("parent"), parent.lines)
    child = fx.claude("child", fx.expand([{"turn": "이어서"}, {"click": [1, 1], "desc": "Click child"}, {"shot": 9}]),
                      t0=fx.T0 + 5000)
    fx.write(env.claude_path("child"), parent.lines + child.lines)       # Claude fork: 부모 줄을 부모 sessionId로 복사
    rid, own_view = env.open("claude_code", "parent")
    own_steps = [[s["id"] for s in t["steps"]] for t in env.tasks(rid)]
    child_rid, child_view = env.open("claude_code", "child")
    assert all(not s["id"].startswith("toolu_parent") for t in env.tasks(child_rid) for s in t["steps"])
    os.replace(env.claude_path("parent"), env.claude_path("parent") + ".moved")   # 원본이 사라지면 사본에서
    env.lib.scan_once()
    env.lib.open_record(rid)
    assert env.lib.opener.cache[rid]["source_role"] == "copy"
    assert [[s["id"] for s in t["steps"]] for t in env.tasks(rid)] == own_steps


def test_Codex_fork_사본_턴은_자식_기록에서_빠진다(env):
    parent = env.codex("par", BASIC)
    child = fx.codex("kid", fx.expand(BASIC), forked_from="par", t0=fx.T0 + 9000)
    # Codex fork: 부모 이력을 새 시각·같은 호출 번호로 다시 적는다
    copied = [dict(l) for l in parent.lines[1:]]
    for l in copied:
        l["timestamp"] = fx.iso(fx.T0 + 9500)
    own = fx.codex("kid", fx.expand([{"turn": "자식 요청"}, {"click": [5, 5], "desc": "Click kid"}, {"shot": 7}]),
                   forked_from="par", t0=fx.T0 + 9600)
    fx.write(env.codex_path("kid"), [child.lines[0]] + copied + own.lines[1:])
    env.lib.scan_once()
    kid_rid = record_id_for("codex", "kid")
    out = env.lib.open_record(kid_rid)
    ids = [s["id"] for t in env.tasks(kid_rid) for s in t["steps"]]
    assert ids and all(i.startswith("call_kid") for i in ids)
    par_rid = record_id_for("codex", "par")
    env.lib.open_record(par_rid)
    assert all(s["id"].startswith("call_par") for t in env.tasks(par_rid) for s in t["steps"])


# ---------------------------------------------------------------- 4. 역할
def test_역할_관찰만_이어지면_탐색_오류뒤_같은동작은_재시도_실행뒤_관찰은_확인(env):
    env.claude("r1", json.load(open(os.path.join(SCENARIOS, "04_fail_retry.json"), encoding="utf-8"))["steps"]
               + [{"shot": 5}, {"shot": 5}])
    rid, out = env.open("claude_code", "r1")
    steps = [s for t in env.tasks(rid) for s in t["steps"]]
    roles = [(s["type"], s["role"]) for s in steps]
    assert ("click", "retry") in roles                    # 오류 난 클릭·화면이 안 바뀐 클릭
    assert roles.count(("click", "retry")) == 2
    assert roles[-1] == ("observe", "explore") and roles[-3][1] == "verify"
    unchanged = [s for s in steps if s["effect"] == "unchanged"]
    assert unchanged and all(s["role"] == "retry" for s in unchanged)


# ---------------------------------------------------------------- 5. 나누기 규칙
def test_나누기_턴경계_30분휴지_짧은기록보호_12단계상한_결정성(env):
    steps = [{"turn": "첫 요청"}, {"open": "A"}, {"shot": 1}, {"click": [1, 1], "desc": "one"}, {"shot": 2},
             {"turn": "둘째 요청"}, {"click": [2, 2], "desc": "two"}, {"shot": 3},
             {"pause": 1900}, {"click": [3, 3], "desc": "three"}, {"shot": 4},
             {"turn": "긴 요청"}] + [{"click": [100 * (k % 9) + 50, 90 * (k // 9) + 40], "desc": f"step {k}"} for k in range(30)] + [{"shot": 5}]
    env.claude("s1", steps)
    rid, out = env.open("claude_code", "s1")
    tasks = env.tasks(rid)
    turns = [t["turn_index"] for t in tasks]
    assert turns[:3] == [1, 2, 2]                          # 둘째 요청 안에서 30분 휴지로 잘림
    assert len(tasks[0]["steps"]) == 4                     # 짧은 기록은 한 작업
    long_tasks = [t for t in tasks if t["turn_index"] == 3]
    assert len(long_tasks) >= 3 and all(t["core_count"] <= an.MAX_TASK for t in long_tasks)
    again = CULibrary(env.data, env=env.env, clock=lambda: env.now)
    second = again.open_record(rid)
    assert [t["id"] for t in second["tasks"]] == [t["id"] for t in out["tasks"]]
    assert [t["name"] for t in second["tasks"]] == [t["name"] for t in out["tasks"]]


# ---------------------------------------------------------------- 6. 반복
def test_같은_서명_3번_이상은_반복_작업_하나이고_바뀌는_값을_센다(env):
    sc = json.load(open(os.path.join(SCENARIOS, "03_repeat_five.json"), encoding="utf-8"))
    env.codex("rp", sc["steps"])
    rid, out = env.open("codex", "rp")
    assert len(out["tasks"]) == 1
    rep = out["tasks"][0]["repeat"]
    assert rep == {"count": 5, "length": 3, "varying": 1}
    assert out["tasks"][0]["name"].endswith("×5")
    assert out["summary"]["repeats"] == 1 and out["summary"]["repeat_max"] == 5


# ---------------------------------------------------------------- 7. 사람 개입
def test_사람_개입_표지_화면변화_권한대기_이어진요청(env):
    sc = json.load(open(os.path.join(SCENARIOS, "05_human_intervention.json"), encoding="utf-8"))
    env.claude("h1", sc["steps"] + [{"turn": "계속해"}, {"click": [9, 9], "desc": "Next"}, {"shot": 10}])
    rid, out = env.open("claude_code", "h1")
    reasons = [s["human_reason"] for t in env.tasks(rid) for s in t["steps"] if s["role"] == "human"]
    assert "permission_wait" in reasons and "screen_changed" in reasons and "followup_request" in reasons
    assert out["summary"]["human"] == 3
    # 사람이 바꾼 화면 앞뒤는 다른 작업(그 사이 사람이 한 일은 기록에 없다)
    assert len([t for t in out["tasks"] if t["turn_index"] == 1]) == 2


# ---------------------------------------------------------------- 8. 이름
def test_이름_우선순위와_거르기(env):
    env.claude("n1", [
        {"turn": "가입 폼을 채워 줘 kim@example.com"},
        {"shot": 1},
        {"click": [100, 100], "desc": "Click the email field"},
        {"type": "kim@example.com", "desc": "Type kim@example.com into the email field"},
        {"click": [100, 200], "desc": "Click the phone field"},
        {"type": "01012345678", "desc": "Type 01012345678 as phone https://x.example/a"},
        {"key": "Return", "desc": "Submit 'kim@example.com' registration form for user 01012345678"},
        {"shot": 2},
        {"plan": [["가입 폼 채우기", "completed"]]},
        {"turn": "두번째"}, {"open": "메모장"}, {"shot": 3}, {"click": [5, 5]}, {"shot": 4},
        {"turn": "세번째"}, {"click": [7, 7], "desc": "결제 버튼 누르기"}, {"shot": 5},
    ])
    rid, out = env.open("claude_code", "n1")
    names = [(t["name"], t["name_source"]) for t in out["tasks"]]
    assert names[0][1] in ("plan", "description")
    assert names[1] == ("메모장 열기 후 조작", "structure")
    assert names[2] == ("결제 버튼 누르기", "description")        # 원문 언어 그대로
    for name, _src in names:
        assert len(name) <= 30
        for bad in ("kim@example.com", "01012345678", "https://", "1234"):
            assert bad not in name
    detail = env.lib.task_detail(rid, out["tasks"][0]["id"])
    for st in detail["steps"]:
        assert "kim@example.com" not in (st["detail"] or "") and "0101234" not in (st["detail"] or "")
    assert out["tasks"][2]["irreversible"] == 1


def test_계획_항목이_작업을_덮으면_계획_이름(env):
    env.codex("pl", [{"turn": "보고서"}, {"plan": [["보고서 열기", "in_progress"]]},
                     {"open": "Word"}, {"shot": 1}, {"click": [3, 3], "desc": "Open recent"}, {"shot": 2},
                     {"plan": [["보고서 열기", "completed"]]}])
    rid, out = env.open("codex", "pl")
    assert (out["tasks"][0]["name"], out["tasks"][0]["name_source"]) == ("보고서 열기", "plan")


# ---------------------------------------------------------------- 9. 덮개
def test_덮개_나누기_합치기_이름은_버전이_바뀌어도_남고_기준점이_없으면_적용안됨(env, monkeypatch):
    sc = json.load(open(os.path.join(SCENARIOS, "01_login_then_search.json"), encoding="utf-8"))
    env.claude("o1", sc["steps"])
    rid, out = env.open("claude_code", "o1")
    t1, t2 = out["tasks"]
    detail = env.lib.task_detail(rid, t1["id"])
    split_at = detail["steps"][4]["id"]
    r = env.lib.edit_overlay(rid, {"op": "split", "before": split_at})
    assert len(r["tasks"]) == 3
    r = env.lib.edit_overlay(rid, {"op": "merge", "at": t2["first_step"]})
    assert len(r["tasks"]) == 2
    r = env.lib.edit_overlay(rid, {"op": "label", "anchor": t1["first_step"], "text": "관리자 로그인"})
    assert r["tasks"][0]["name"] == "관리자 로그인" and r["tasks"][0]["name_source"] == "user"
    with pytest.raises(ValueError):
        env.lib.edit_overlay(rid, {"op": "split", "before": "없는_번호"})
    # 나누기 버전이 바뀌어도 편집은 원본 번호에 묶여 남는다
    monkeypatch.setattr(an, "SEGMENTER_VERSION", an.SEGMENTER_VERSION + 1)
    env.lib.opener.clear()
    again = env.lib.open_record(rid)
    assert [t["name"] for t in again["tasks"]][0] == "관리자 로그인" and len(again["tasks"]) == 2
    assert again["banner"] == {"applied": 3, "not_applied": 0}
    # 기준점이 사라진 편집은 조용히 버리지 않는다
    rec = env.lib.store.load_record(rid)
    rec["overlay"]["segment_overrides"].append({"op": "label", "anchor": "toolu_gone", "text": "x"})
    env.lib.store.save_record(rid, rec)
    view = env.lib.open_record(rid)
    assert view["not_applied"] == [{"op": "label", "reason": "anchor_missing"}]
    # 되돌리기
    view = env.lib.edit_overlay(rid, undo=True)
    assert view["edit_count"] == 3
    rec = env.lib.store.load_record(rid)
    assert rec["overlay"]["edit_counts"] == {"split": 1, "merge": 1, "label": 1}


def test_이름에_입력값이_들어가면_경고한다(env):
    env.claude("w1", BASIC)
    rid, out = env.open("claude_code", "w1")
    r = env.lib.edit_overlay(rid, {"op": "label", "anchor": out["tasks"][0]["first_step"], "text": "안녕하세요 사용"})
    assert r["warning"]


# ---------------------------------------------------------------- 10. 디스크 검사 + 원본 불변
def test_열어도_원본은_그대로이고_디스크에는_덮개만_남는다(env):
    sc = json.load(open(os.path.join(SCENARIOS, "01_login_then_search.json"), encoding="utf-8"))
    built = env.claude("d1", sc["steps"])
    cx = env.codex("d2", sc["steps"])
    before = {p: _sha(p) for p in (env.claude_path("d1"), env.codex_path("d2"))}
    listing = {p: sorted(os.listdir(os.path.dirname(p))) for p in before}
    for provider, sid in (("claude_code", "d1"), ("codex", "d2")):
        rid, out = env.open(provider, sid)
        for t in out["tasks"]:
            detail = env.lib.task_detail(rid, t["id"])
            for st in detail["steps"]:
                for which in ("before", "after"):
                    env.lib.evidence(rid, st["id"], which)
        env.lib.edit_overlay(rid, {"op": "unfold", "anchor": out["tasks"][0]["first_step"]})
    assert {p: _sha(p) for p in before} == before
    assert {p: sorted(os.listdir(os.path.dirname(p))) for p in before} == listing
    stored = ""
    for path in glob.glob(os.path.join(env.data, "computer_use", "**", "*"), recursive=True):
        if os.path.isfile(path):
            stored += open(path, encoding="utf-8", errors="replace").read()
    names = [t["name"] for t in out["tasks"]]
    for secret in (built.typed + cx.typed + [THINKING, BASE, "쇼핑몰 관리자에 로그인", "Click the username field"] + names):
        assert secret not in stored, secret
    assert "iVBOR" not in stored                     # 그림(base64 PNG)도 없다


# ---------------------------------------------------------------- 11. 큰 파일은 섬만 읽는다
def test_큰_파일은_섬_지도로_건너뛰며_읽는다(env, monkeypatch):
    monkeypatch.setattr(op_mod, "WHOLE_LIMIT", 64 << 10)
    path = env.claude_path("big")
    filler = {"type": "assistant", "sessionId": "big", "timestamp": fx.iso(fx.T0 - 100),
              "message": {"role": "assistant", "content": [{"type": "text", "text": "x" * 4000}]}}
    fx.write(path, [filler] * 1500)                     # 6MB쯤, CU 아님
    built = fx.claude("big", fx.expand(BASIC))
    fx.write(path, built.lines, mode="a")
    rid, out = env.open("claude_code", "big")
    size = os.path.getsize(path)
    assert out["stats"]["bytes_read"] < size / 10
    assert out["tasks"] and out["tasks"][0]["core_count"] == 2


# ---------------------------------------------------------------- 값 가림·근거 그림
def test_입력값은_가린_모양으로만_나가고_비밀모양은_보이기도_거절(env):
    env.claude("v1", [{"turn": "로그인"}, {"shot": 1},
                      {"click": [1, 1], "desc": "Click the password field"}, {"type": "Pw!9xKq2Lm", "desc": "Type password"},
                      {"click": [2, 2], "desc": "Click name"}, {"type": "홍길동"}, {"shot": 2}])
    rid, out = env.open("claude_code", "v1")
    detail = env.lib.task_detail(rid, out["tasks"][0]["id"])
    values = [s["value"] for s in detail["steps"] if s["value"]]
    assert "Pw!9xKq2Lm" not in json.dumps(detail, ensure_ascii=False) and "홍길동" not in json.dumps(detail, ensure_ascii=False)
    assert values[0]["source"] == "secret_like" and not values[0]["revealable"]
    assert env.lib.reveal_value(rid, values[0]["native_id"])["code"] == "secret_like"
    assert env.lib.reveal_value(rid, values[1]["native_id"]) == {"status": "ok", "value": "홍길동"}
    png = env.lib.evidence(rid, detail["steps"][1]["id"], "before")
    assert png and png[:8] == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------- 서버
class _Req:
    def __init__(self, headers=None):
        self.headers = headers or {}


def test_서버_열기는_앱_창에서만_상세와_그림은_앱_화면_표식이_있어야(env, monkeypatch):
    import backend.server as srv
    env.claude("api", BASIC)
    env.lib.scan_once()
    monkeypatch.setattr(srv, "cu_library", env.lib)
    rid = record_id_for("claude_code", "api")
    origin = {"origin": "http://127.0.0.1:8000"}
    assert getattr(srv.cu_record_open(rid, _Req()), "status_code", 200) == 403
    out = srv.cu_record_open(rid, _Req(origin))
    task = out["tasks"][0]
    assert getattr(srv.cu_record_task(rid, task["id"], _Req()), "status_code", 200) == 403
    detail = srv.cu_record_task(rid, task["id"], _Req({"x-ornel-app": "1"}))
    step = next(s for s in detail["steps"] if s["evidence"]["before"])
    assert getattr(srv.cu_record_evidence(rid, step["id"], _Req()), "status_code", 200) == 403
    resp = srv.cu_record_evidence(rid, step["id"], _Req({"x-ornel-app": "1"}), which="before")
    assert resp.media_type == "image/png" and resp.headers["cache-control"] == "no-store"
    assert getattr(srv.cu_record_reveal_value(rid, "x", _Req()), "status_code", 200) == 403
    bad = srv.cu_record_overlay(rid, srv.CUOverlayRequest(op={"op": "nope"}), _Req(origin))
    assert bad["code"] == "bad_edit"
    assert srv.cu_record_open("0" * 16, _Req(origin)).status_code == 404


# ---------------------------------------------------------------- 평가: 정답 경계를 적은 합성 시나리오
def test_평가_시나리오_경계_F1과_정리된_경로_정확도(env, capsys):
    """나누기 버전을 올릴 때 이 숫자가 떨어지면 안 된다. 시나리오는 사람이 정답 경계를 적은 합성 기록이다."""
    rows = []
    for path in sorted(glob.glob(os.path.join(SCENARIOS, "*.json"))):
        sc = json.load(open(path, encoding="utf-8"))
        name = os.path.splitext(os.path.basename(path))[0]
        for provider in ("claude_code", "codex"):
            e = Env()
            built = e.claude("ev", sc["steps"]) if provider == "claude_code" else e.codex("ev", sc["steps"])
            rid, _out = e.open(provider, "ev")
            f1, acc = fx.score(built, e.tasks(rid))
            rows.append((name, provider, f1, acc))
    mean_f1 = sum(r[2] for r in rows) / len(rows)
    mean_acc = sum(r[3] for r in rows) / len(rows)
    with capsys.disabled():
        print(f"\n[4.2 평가] 시나리오 {len(rows) // 2}개 × 2 provider - 경계 F1 {mean_f1:.2f}, 정리된 경로 정확도 {mean_acc:.2f}")
        for name, provider, f1, acc in rows:
            if f1 < 1 or acc < 1:
                print(f"  {name} {provider}: F1 {f1:.2f} 정확도 {acc:.2f}")
    assert len(rows) == 20
    assert mean_f1 >= 0.95 and mean_acc >= 0.95
