# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Claude Code 기록에서 **실제로 본 모양**을 지키는 회귀 시험(4.1 발견·4.2 IR·4.3 다리).

실측(이 PC의 Claude Code 2.1.28x~2.1.29x 기록): 데스크톱 화면 조작(mcp__computer-use__*)은 6번이고 Ornel이 모두 잡는다.
같은 기록에 앱 안 브라우저 도구(mcp__Claude_Browser__*)가 훨씬 많다(미리보기 서버·페이지 스크립트·캡처가 대부분).
그 computer 도구는 좌표·화면 캡처까지 데스크톱 도구와 **모양이 같지만 데스크톱이 아니다** - IR 0.4에서
surface=browser 사건으로 들어오고, 준비·코드 실행은 접힌 단계, 요소 번호(ref)는 풀지 않고, 4.3으로 옮기지 않는다.

줄의 칸 구성은 실제 기록 그대로다: tool_use의 caller, 결과 줄의 sourceToolAssistantUUID·toolUseResult,
browser_batch 안의 {name, input}. 값은 모두 가짜다.
"""
import base64
import datetime
import io
import json
import os
import tempfile

from backend import trace_conversion as tc
from backend.computer_use import bridge
from backend.computer_use.library import CULibrary
from backend.computer_use.scanner import record_id_for

T0 = 1_790_000_000.0
PROMPT = "__prompt__"
PARALLEL = "__parallel__"


def _png(size) -> str:
    """진짜 PNG(base64). size=True면 아주 작은 그림."""
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 6) if size is True else size, (200, 30, 30)).save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


class _Env:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="cu_claude_shapes_")
        self.env = {"CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude"), "CODEX_HOME": os.path.join(self.root, "codex")}
        self.lib = CULibrary(os.path.join(self.root, "ornel"), env=self.env, clock=lambda: T0 + 999_999)
        self.lib.store.save_settings(dict(self.lib.settings(), enabled=True, range_days=None))

    def transcript(self, sid, calls):
        """calls: [(도구 이름, 입력, 그림(False·True·(w, h))[, 결과 칸])]. (PROMPT, 글, _)이면 새 사용자 요청 줄.
        결과 칸: {"error": True, "text": 결과 글, "tur": toolUseResult}."""
        path = os.path.join(self.env["CLAUDE_CONFIG_DIR"], "projects", "p", sid + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        t = [T0]

        def iso():
            t[0] += 2
            return datetime.datetime.fromtimestamp(t[0], datetime.timezone.utc).isoformat().replace("+00:00", "Z")

        lines = [{"type": "user", "sessionId": sid, "uuid": "u0", "parentUuid": None, "timestamp": iso(),
                  "message": {"role": "user", "content": "요청표식"}}]
        prev = "u0"
        for k, call in enumerate(calls):
            name, inp, image = call[:3]
            res = call[3] if len(call) > 3 else {}
            if name == PROMPT:
                lines.append({"type": "user", "sessionId": sid, "uuid": f"p{k}", "parentUuid": prev, "timestamp": iso(),
                              "message": {"role": "user", "content": inp}})
                prev = f"p{k}"
                continue
            if name == PARALLEL:            # 한 메시지에 여러 호출(병렬) - 결과는 그 뒤에 차례로
                ids = [f"toolu_{sid}_{k}_{j}" for j in range(len(inp))]
                lines.append({"type": "assistant", "sessionId": sid, "uuid": f"a{k}", "parentUuid": prev, "timestamp": iso(),
                              "message": {"id": f"msg_{k}", "role": "assistant", "content": [
                                  {"type": "tool_use", "id": i, "name": n, "input": x} for i, (n, x, _r) in zip(ids, inp)]}})
                for j, (i, (_n, _x, r)) in enumerate(zip(ids, inp)):
                    lines.append({"type": "user", "sessionId": sid, "uuid": f"r{k}_{j}", "parentUuid": f"a{k}",
                                  "timestamp": iso(), "sourceToolAssistantUUID": f"a{k}", "toolUseResult": {"type": "text"},
                                  "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": i,
                                              "content": [{"type": "text", "text": r.get("text", "ok")}], "is_error": False}]}})
                prev = f"r{k}_{len(ids) - 1}"
                continue
            tid, a_uuid, r_uuid = f"toolu_{sid}_{k}", f"a{k}", f"r{k}"
            lines.append({"type": "assistant", "sessionId": sid, "uuid": a_uuid, "parentUuid": prev, "timestamp": iso(),
                          "message": {"id": f"msg_{k}", "role": "assistant", "content": [
                              {"type": "tool_use", "id": tid, "name": name, "input": inp, "caller": {"type": "direct"}}]}})
            content = [{"type": "text", "text": res.get("text", "ok")}]
            if image:
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _png(image)}})
            lines.append({"type": "user", "sessionId": sid, "uuid": r_uuid, "parentUuid": a_uuid, "timestamp": iso(),
                          "sourceToolAssistantUUID": a_uuid, "toolUseResult": res.get("tur", {"type": "text"}),
                          "message": {"role": "user", "content": [
                              {"type": "tool_result", "tool_use_id": tid, "content": content,
                               "is_error": bool(res.get("error"))}]}})
            prev = r_uuid
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
        return path

    def open(self, sid):
        rid = record_id_for("claude_code", sid)
        self.lib.open_record(rid)
        return self.lib._holder(rid)[2]


DESKTOP = [("mcp__computer-use__request_access", {"apps": ["메모장"]}, False),
           ("mcp__computer-use__screenshot", {}, (64, 40)),
           ("mcp__computer-use__left_click", {"coordinate": [120, 80], "action_summary": "입력란 누르기"}, False),
           ("mcp__computer-use__type", {"text": "텍스트표식", "action_summary": "텍스트 입력"}, False)]
B = "mcp__Claude_Browser__"
# 실측 모양: 미리보기 서버 켜기 → 창 크기 → 페이지 스크립트 → 좌표 클릭 → 캡처 → 묶음(ref 클릭·입력·기다림·캡처) → 이동·읽기
BROWSER_PANE = [(B + "preview_start", {"name": "서버표식"}, False),
                (B + "resize_window", {"preset": "mobile", "tabId": 7}, False),
                (B + "javascript_tool", {"action": "javascript_exec", "text": "스크립트표식()", "tabId": 7}, False),
                (B + "computer", {"action": "left_click", "coordinate": [10, 20], "tabId": 7}, False),
                (B + "computer", {"action": "screenshot", "tabId": 7}, True),
                (B + "browser_batch", {"actions": [
                    {"name": "computer", "input": {"action": "left_click", "ref": "ref_12", "tabId": 7}},
                    {"name": "form_input", "input": {"ref": "ref_13", "value": "폼값표식"}},
                    {"name": "computer", "input": {"action": "wait", "duration": 1}},
                    {"name": "computer", "input": {"action": "screenshot"}}]}, True),
                (B + "navigate", {"url": "https://example.test/주소표식"}, False),
                (B + "find", {"query": "찾기표식"}, False),
                (B + "read_page", {"filter": "interactive"}, False)]
# 조작 없이 미리보기 확인만 한 요청(실측 개발 세션에 흔하다)
PREVIEW_ONLY = [(PROMPT, "두번째요청", False),
                (B + "preview_start", {"name": "서버표식"}, False),
                ("Bash", {"command": "명령표식"}, False),
                (B + "computer", {"action": "screenshot"}, True),
                (B + "javascript_tool", {"action": "javascript_exec", "text": "스크립트표식()"}, False),
                (B + "read_console_messages", {"onlyErrors": True}, False)]


# ── Claude 데스크톱: 예전과 같다 ──────────────────────────────────────────────
def test_데스크톱_화면_조작은_실제_칸_구성_그대로_잡는다():
    env = _Env()
    env.transcript("c-desktop", DESKTOP)
    env.lib.scan_once()
    rid = record_id_for("claude_code", "c-desktop")
    entry = env.lib.store.load_index()["records"][rid]
    assert entry["cu_count"] == 4 and entry["acting_count"] == 2 and entry["cu_kinds"] == {"desktop": 4}
    _e, _r, holder = env.lib._holder(rid)
    cu = [e for e in holder["ir"].events if e.get("cu")]
    assert [e["kind"] for e in cu] == ["access.request", "screenshot", "pointer.click", "text.input"]
    assert all(e["native_id"].startswith("toolu_c-desktop_") for e in cu)       # 원본 호출 ID가 그대로 사건 ID
    # IR 0.4 공통 칸
    assert {e["surface"] for e in cu} == {"desktop"}
    assert [e["op"] for e in cu] == ["control", "observe", "act", "act"]
    assert [e["verb"] for e in cu] == ["ask", "capture", "click", "type"]
    assert all(e["status"] == "ok" and e["timing"] == "line" and e["dur_ms"] == 2000 for e in cu)
    assert all(e["how"] == "structured" and e["src"][0].endswith("c-desktop.jsonl") for e in cu)
    assert "promote" not in cu[2] and "ref_id" not in cu[2]
    assert (cu[2]["point"]["fw"], cu[2]["point"]["fh"]) == (64, 40)     # 데스크톱 캡처가 좌표 기준이 된다


# ── Claude 앱 안 브라우저: browser surface ────────────────────────────────────
def test_앱_안_브라우저만_쓴_세션도_브라우저_기록이_된다():
    env = _Env()
    env.transcript("c-pane", BROWSER_PANE)
    env.lib.scan_once()
    entry = env.lib.store.load_index()["records"][record_id_for("claude_code", "c-pane")]
    # 호출 9개(묶음은 호출 하나). 화면을 바꾸는 호출: 좌표 클릭·묶음(ref 클릭·입력)·이동
    assert entry["cu_kinds"] == {"browser": 9} and entry["cu_count"] == 9 and entry["acting_count"] == 3


def test_앱_안_브라우저_사건은_데스크톱이_아니고_성격이_나뉜다():
    env = _Env()
    env.transcript("c-pane", BROWSER_PANE)
    env.lib.scan_once()
    cu = [e for e in env.open("c-pane")["ir"].events if e.get("cu")]
    got = [(e["tool"], e["op"], e["kind"]) for e in cu]
    assert got == [("preview_start", "control", "browser.preview_start"),
                   ("resize_window", "control", "browser.resize"),
                   ("javascript_tool", "script", "browser.script"),
                   ("computer.left_click", "act", "pointer.click"),
                   ("computer.screenshot", "observe", "screenshot"),
                   ("computer.left_click", "act", "pointer.click"),
                   ("form_input", "act", "text.input"),
                   ("computer.wait", "control", "wait"),
                   ("computer.screenshot", "observe", "screenshot"),
                   ("navigate", "act", "browser.navigate"),
                   ("find", "observe", "browser.read"),
                   ("read_page", "observe", "browser.read")]
    assert {e["surface"] for e in cu} == {"browser"}
    script = cu[2]
    assert script["readonly"] is None                       # 스크립트는 읽기 전용이라고 가정하지 않는다
    assert cu[4]["readonly"] is True and cu[3]["readonly"] is False
    click, ref_click, fill = cu[3], cu[5], cu[6]
    assert click["page"] is True and click["point"]["fw"] is None     # 페이지 좌표 - 화면 좌표 기준이 아니다
    assert ref_click["ref_id"] == "ref_12" and ref_click["tab"] == "7" and "point" not in ref_click
    assert "element" not in ref_click and "element" not in fill       # 요소 번호를 의미 대상으로 풀지 않는다
    assert fill["mode"] == "replace_value" and fill["verb"] == "fill"
    batch = [e for e in cu if e["call"] == ref_click["native_id"]]
    assert [e["native_id"] for e in batch] == [ref_click["native_id"]] + [f"{ref_click['native_id']}#{k}" for k in (1, 2, 3)]
    assert all(e.get("promote") is False for e in cu)


def test_브라우저_캡처는_데스크톱_좌표_기준을_바꾸지_않는다():
    env = _Env()
    env.transcript("c-mixed", DESKTOP[:2] + [(B + "computer", {"action": "screenshot"}, (30, 20))]
                   + [("mcp__computer-use__left_click", {"coordinate": [5, 6]}, False)])
    env.lib.scan_once()
    entry = env.lib.store.load_index()["records"][record_id_for("claude_code", "c-mixed")]
    assert entry["cu_kinds"] == {"desktop": 3, "browser": 1}
    cu = [e for e in env.open("c-mixed")["ir"].events if e.get("cu")]
    assert [e["surface"] for e in cu] == ["desktop", "desktop", "browser", "desktop"]
    assert (cu[1]["media"][0]["w"], cu[2]["media"][0]["w"]) == (64, 30)
    assert (cu[3]["point"]["fw"], cu[3]["point"]["fh"]) == (64, 40)    # 브라우저 캡처(30×20)가 아니라 데스크톱 캡처 기준


# ── 4.2: 실행 중심, 준비·스크립트·관찰은 접힌 근거 ─────────────────────────────
def test_준비·스크립트·관찰은_사용자_동작으로_세지_않는다():
    env = _Env()
    env.transcript("c-flow", BROWSER_PANE + PREVIEW_ONLY)
    env.lib.scan_once()
    holder = env.open("c-flow")
    result = holder["analysis"]
    assert result["observe_turns"] == 1                     # 미리보기 확인만 한 요청은 작업 목록에서 접는다
    steps = [s for t in result["tasks"] for s in t["steps"]]
    acts = [s for s in steps if s["role"] == "act"]
    assert [s["type"] for s in acts] == ["click", "input", "navigate"]
    tools = [s for s in steps if s["type"] == "tool"]
    assert tools and all(s["role"] == "tool" for s in tools)
    assert len(tools[0]["events"]) == 3                     # 이어진 서버 켜기·창 크기·스크립트는 한 단계로
    assert not any(s["role"] == "human" for s in steps)     # 오래 걸린 준비도 '사람이 허락 창을 눌렀을 수 있음'이 아니다
    assert not any(s["type"] == "access" for s in steps)    # 준비 동작을 '권한 요청'이라 부르지 않는다
    view = env.lib.open_record(record_id_for("claude_code", "c-flow"))
    assert view["summary"]["observe_turns"] == 1 and view["summary"]["surfaces"] == {"browser": 3}


def test_대상을_못_푼_앱_안_브라우저_동작은_4_3으로_옮기지_않는다():
    env = _Env()
    env.transcript("c-pane", BROWSER_PANE)
    env.lib.scan_once()
    cu = [e for e in env.open("c-pane")["ir"].events if e.get("cu")]
    steps = [{"id": "s1", "role": "act", "events": cu}]
    ir02 = bridge.to_conversion_ir(steps, provider="claude_code", desktop=(1920, 1080))
    shapes = {e["id"]: (e["class"], e["kind"]) for e in ir02["events"]}
    for e in cu:
        if e["op"] == "observe":
            assert shapes[e["native_id"]][0] == "observation"
        elif e["kind"] == "wait":
            assert shapes[e["native_id"]] == ("action", "wait.explicit")        # 기다리기는 대상이 없어도 그대로 된다(0.5)
        elif e["kind"] in bridge._PANE_GOTO and str(e.get("url") or "").startswith("http"):
            assert shapes[e["native_id"]] == ("control", "page.setup")          # 주소 가기는 그대로 된다(2026-12-15)
        elif e["kind"] in bridge._PANE_TIDY:
            assert shapes[e["native_id"]] == ("control", "tidy")                # 정리만 한 일은 재생할 필요가 없다(0.5)
        else:
            assert shapes[e["native_id"]] == ("context", "browser_pane")       # 0.3 때와 같은 맥락 사건
    rows = tc.convert(ir02)["actions"]
    kinds = {e["native_id"]: e["kind"] for e in cu}
    rows = [r for r in rows if kinds[r["event"]] not in ("wait", "browser.navigate")]
    assert rows and all(r["status"] in (tc.UNRESOLVED, tc.REMOVED) for r in rows)
    assert not any(r.get("step") for r in rows)             # 기다리기 말고는 Ornel 단계가 하나도 생기지 않는다


# ── 맥락 도구는 browser로 오탐하지 않는다 · 상태 ──────────────────────────────
def test_셸·파일·MCP는_브라우저가_아니고_상태는_거부·중단을_가린다():
    env = _Env()
    env.transcript("c-ctx", DESKTOP[:1] + [
        ("Bash", {"command": "명령표식"}, False, {"tur": {"interrupted": True, "stdout": ""}}),
        ("Edit", {"file_path": "x.py", "old_string": "a", "new_string": "b"}, False),
        ("Read", {"file_path": "x.py"}, False),
        ("mcp__ornel__get_run", {"run_id": "r"}, False),
        ("mcp__other__do_thing", {}, False),
        (B + "navigate", {"url": "https://example.test/"}, False,
         {"error": True, "text": "Permission denied for this site"}),
        ("WebFetch", {"url": "https://example.test/"}, False,
         {"error": True, "text": "The user doesn't want to proceed with this tool use."})])
    env.lib.scan_once()
    evs = env.open("c-ctx")["ir"].events
    by_tool = {e["tool"]: e for e in evs}
    assert (by_tool["Bash"]["surface"], by_tool["Bash"]["op"], by_tool["Bash"]["status"]) == ("shell", "script", "interrupted")
    assert (by_tool["Edit"]["surface"], by_tool["Edit"]["op"]) == ("file", "act")
    assert (by_tool["Read"]["surface"], by_tool["Read"]["op"]) == ("file", "observe")
    assert (by_tool["get_run"]["surface"], by_tool["get_run"]["op"]) == ("mcp", "observe")
    assert by_tool["do_thing"]["surface"] == "mcp"
    assert by_tool["navigate"]["surface"] == "browser" and by_tool["navigate"]["status"] == "denied"
    assert by_tool["WebFetch"]["surface"] == "other" and by_tool["WebFetch"]["status"] == "denied"
    assert not any(e.get("cu") for e in evs if e["surface"] in ("shell", "file", "mcp", "other"))


# ── 개인정보: 새 칸 때문에 영구 저장에 값이 남지 않는다 ─────────────────────────
def test_브라우저_기록을_찾고_열어도_저장소에_값이_남지_않는다():
    env = _Env()
    env.transcript("c-pane", BROWSER_PANE + PREVIEW_ONLY)
    env.lib.scan_once()
    env.open("c-pane")
    env.lib.open_record(record_id_for("claude_code", "c-pane"))
    store = os.path.join(env.root, "ornel")
    blob = ""
    for folder, _dirs, files in os.walk(store):
        for name in files:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                blob += f.read()
    for secret in ("요청표식", "두번째요청", "서버표식", "스크립트표식", "폼값표식", "주소표식", "찾기표식", "명령표식",
                   "ref_12", _png(True)[:40]):
        assert secret not in blob, f"Ornel 저장소에 값이 남았습니다: {secret}"


def test_같은_호출_줄이_한_파일에_다시_적혀도_사건은_하나다():
    # 실측: 재개·재시도 때 Claude Code가 같은 tool_use 줄을 같은 파일에 다시 적는다(앱 안 브라우저 호출 1,656개 중 291개 사건이 겹쳤다)
    env = _Env()
    path = env.transcript("c-dup", BROWSER_PANE)
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    again = [ln for ln in lines if '"tool_use"' in ln and ("browser_batch" in ln or "navigate" in ln)]
    with open(path, "a", encoding="utf-8") as f:
        f.writelines(again)
    env.lib.scan_once()
    assert env.lib.store.load_index()["records"][record_id_for("claude_code", "c-dup")]["cu_count"] == 9
    natives = [e["native_id"] for e in env.open("c-dup")["ir"].events if e.get("cu")]
    assert len(natives) == len(set(natives)) == 12


# ── ref → 의미 대상(같은 탭·같은 페이지 세대의 관찰로 증명될 때만) ─────────────────────
def _ctx(tab, url):
    """실측 결과 끝의 탭 문맥 덩어리 모양."""
    return f'\n\nTab Context:\n- Executed on tabId: {tab}\n- Available tabs:\n  • tabId {tab}: "제목" ({url})'


TREE = ('button "저장표식" [ref_3]\n'
        '  textbox "값표식" [ref_4] type="text" placeholder="검색안내"\n'
        '  textbox "비번값" [ref_5] type="password"\n'
        '  region [ref_6]\n')
READ = (B + "read_page", {"filter": "interactive"}, False, {"text": TREE + _ctx("seed", "http://localhost:1/a")})


def _click(ref, tab="seed", url="http://localhost:1/a", **extra):
    inp = {"action": "left_click", "ref": ref, **extra}
    return (B + "computer", inp, False, {"text": f"left_click at (5, 6) [{ref}]" + (_ctx(tab, url) if tab else "")})


def _states(env, sid, calls):
    env.transcript(sid, calls)
    env.lib.scan_once()
    return [e for e in env.open(sid)["ir"].events if e.get("ref_id") and e["op"] == "act"]


def test_같은_탭_같은_페이지의_관찰로_ref를_푼다():
    env = _Env()
    form = (B + "form_input", {"ref": "ref_4", "value": "폼값표식"}, False, {"text": "filled ref_4 with value" + _ctx("seed", "http://localhost:1/a")})
    pw = (B + "form_input", {"ref": "ref_5", "value": "비번표식"}, False, {"text": "filled ref_5 with value" + _ctx("seed", "http://localhost:1/a")})
    click, fill, secret, region = _states(env, "r-same", [READ, _click("ref_3"), form, pw, _click("ref_6")])
    assert click["element"] == {"by": "role", "role": "button", "name": "저장표식", "exact": True}
    assert click["how"] == "resolved_ref" and click["ref_state"] == "resolved" and click["tab"] == "seed"
    read = [e for e in env.open("r-same")["ir"].events if e["tool"] == "read_page"][0]
    assert click["ref_from"] == read["native_id"]                       # 어느 관찰에서 왔는지 되짚을 수 있다
    # 입력칸은 이름(값일 수 있다)이 아니라 안내 글로만, 값은 쓰지 않는다
    assert fill["element"] == {"by": "placeholder", "value": "검색안내", "exact": True}
    assert "폼값표식" not in json.dumps(fill["element"], ensure_ascii=False)
    assert "element" not in secret and secret["ref_state"] == "weak:field_without_placeholder"
    assert "element" not in region and region["ref_state"] == "weak:no_name"      # 이름 없는 구조 요소


def test_다른_탭의_ref는_풀지_않는다():
    env = _Env()
    (ev,) = _states(env, "r-tab", [READ, _click("ref_3", tab="tab-2", url="http://localhost:1/a")])
    assert "element" not in ev and ev["ref_state"] == "no_observation"


def test_페이지가_바뀐_뒤의_옛_ref는_풀지_않는다():
    env = _Env()
    nav = (B + "navigate", {"url": "http://localhost:1/b"}, False, {"text": "navigated" + _ctx("seed", "http://localhost:1/b")})
    (ev,) = _states(env, "r-nav", [READ, nav, _click("ref_3", url="http://localhost:1/b")])
    assert "element" not in ev and ev["ref_state"] == "stale"
    # 이동 도구 없이 클릭이 페이지를 바꾼 경우: 결과에 보인 주소가 바뀌었으면 그 뒤의 옛 번호도 낡았다
    env2 = _Env()
    first, second = _states(env2, "r-url", [READ, _click("ref_3", url="http://localhost:1/c"), _click("ref_3", url="http://localhost:1/c")])
    assert first["ref_state"] == "resolved" and second["ref_state"] == "stale"


def test_탭을_증명할_수_없으면_풀지_않는다():
    env = _Env()
    bare_read = (B + "read_page", {}, False, {"text": TREE})              # 탭 문맥 없는 결과
    (ev,) = _states(env, "r-notab", [bare_read, _click("ref_3", tab=None)])
    assert "element" not in ev and ev["ref_state"] == "no_context"


def test_같은_번호가_새_페이지에서_다른_요소면_새_뜻으로_푼다():
    env = _Env()
    nav = (B + "navigate", {"url": "http://localhost:1/b"}, False, {"text": "navigated" + _ctx("seed", "http://localhost:1/b")})
    read_b = (B + "find", {"query": "q"}, False,
              {"text": 'Found 1 match(es) for "q":\n- button "삭제표식" [ref_3]' + _ctx("seed", "http://localhost:1/b")})
    (ev,) = _states(env, "r-reuse", [READ, nav, read_b, _click("ref_3", url="http://localhost:1/b")])
    assert ev["element"]["name"] == "삭제표식"


def test_묶음은_원래_순서대로_푼다():
    env = _Env()
    ctx = _ctx("seed", "http://localhost:1/a")
    find_then_click = (B + "browser_batch", {"actions": [
        {"name": "find", "input": {"query": "q"}},
        {"name": "computer", "input": {"action": "left_click", "ref": "ref_9"}}]}, False,
        {"text": '[find] Found 1 match(es) for "q":\n- link "다음표식" [ref_9]\n[computer:left_click] left_click at (1, 2) [ref_9]' + ctx})
    click_then_find = (B + "browser_batch", {"actions": [
        {"name": "computer", "input": {"action": "left_click", "ref": "ref_8"}},
        {"name": "find", "input": {"query": "q"}}]}, False,
        {"text": '[computer:left_click] left_click at (1, 2) [ref_8]\n[find] Found 1 match(es) for "q":\n- link "뒤표식" [ref_8]' + ctx})
    early, late = _states(env, "r-batch", [READ, find_then_click, click_then_find])
    assert early["element"] == {"by": "role", "role": "link", "name": "다음표식", "exact": True}
    assert "element" not in late and late["ref_state"] == "no_observation"     # 정의가 쓰임보다 뒤였다


def test_같은_메시지의_병렬_읽기는_그_동작의_근거가_아니다():
    env = _Env()
    old = (B + "read_page", {}, False, {"text": 'button "옛표식" [ref_2]' + _ctx("seed", "http://localhost:1/a")})
    par = (PARALLEL, [(B + "read_page", {}, {"text": TREE + _ctx("seed", "http://localhost:1/a")}),
                      (B + "computer", {"action": "left_click", "ref": "ref_3"},
                       {"text": "left_click at (5, 6) [ref_3]" + _ctx("seed", "http://localhost:1/a")})], False)
    (ev,) = _states(env, "r-par", [old, par])
    assert "element" not in ev and ev["ref_state"] == "no_observation"


def test_풀린_대상은_단계_이름에만_보이고_저장소에는_남지_않는다():
    env = _Env()
    env.transcript("r-label", [READ, _click("ref_3")])
    env.lib.scan_once()
    holder = env.open("r-label")
    from backend.computer_use import labels
    step = next(s for t in holder["analysis"]["tasks"] for s in t["steps"] if s["role"] == "act")
    assert labels.step_label(step, []) == "버튼 '저장표식' 클릭"
    blob = ""
    for folder, _dirs, files in os.walk(os.path.join(env.root, "ornel")):
        for name in files:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                blob += f.read()
    assert "저장표식" not in blob and "검색안내" not in blob


def test_대상_이름에_입력값·숫자가_섞이면_단계_이름에_쓰지_않는다():
    from backend.computer_use import labels

    def step(name):
        ev = {"how": "resolved_ref", "element": {"by": "role", "role": "button", "name": name, "exact": True},
              "kind": "pointer.click", "events": []}
        return {"role": "act", "type": "click", "events": [ev]}

    assert labels.step_label(step("검색"), ["다른값"]) == "버튼 '검색' 클릭"
    assert labels.step_label(step("홍길동표식 님"), ["홍길동표식"]) == "클릭"       # AI가 입력한 값이 이름에 있다
    assert labels.step_label(step("주문 20261011"), []) == "클릭"                 # 긴 숫자
    assert labels.step_label(step("a@b.test"), []) == "클릭"


# ── 풀린 대상 → 기존 관리형 브라우저 변환 경로(4.3) ─────────────────────────────
def _review(env, sid, calls):
    import script_format
    from backend.agent_workflows import AgentWorkflowStore
    env.transcript(sid, calls)
    env.lib.scan_once()
    rid = record_id_for("claude_code", sid)
    out = env.lib.open_record(rid)
    select = {"task_id": out["tasks"][0]["id"]}
    store = AgentWorkflowStore(os.path.join(env.root, "saves"), os.path.join(env.root, "assets"), script_module=script_format)
    public = env.lib.review(rid, select)
    assert "conversion" not in public                          # 화면에는 변환 원본이 나가지 않는다
    return rid, select, env.lib._review_state(rid, select)[3], store


def test_풀린_역할·글자_대상_클릭은_관리형_브라우저_후보가_된다():
    env = _Env()
    tree = TREE + '  generic "텍스트표식" [ref_7]\n'
    read = (B + "read_page", {}, False, {"text": tree + _ctx("seed", "http://localhost:1/a")})
    rid, select, view, store = _review(env, "c-lift", [read, _click("ref_3"), _click("ref_7")])
    acts = [v for v in view["steps"] if v["role"] == "act"]
    assert [v["status"] for v in acts] == ["confirmed", "confirmed"] and all(v["how"] == "browser_locator" for v in acts)
    assert acts[0]["refs"][0]["state"] == "resolved" and acts[0]["refs"][0]["from"]       # 근거 관찰을 되짚는다
    steps = view["conversion"]["steps"]
    assert steps == [{"do": "browser", "backend": "managed", "by": "role", "target": "저장표식", "role": "button",
                      "op": "click", "name": "'저장표식' 클릭"},
                     {"do": "browser", "backend": "managed", "by": "text", "target": "텍스트표식", "op": "click",
                      "name": "'텍스트표식' 클릭"}]
    first = next(v for v in env.lib.review(rid, select)["steps"] if "start_url" in v["needs"])
    env.lib.review_decide(rid, select, first["id"], {"start_url": "http://localhost:1/a"})   # 기록에 이동이 없다
    made = env.lib.review_build(rid, select, "브라우저 작업", store)        # 기존 컴파일러·Script v2 검증을 그대로 통과
    blob = json.dumps(made["data"], ensure_ascii=False)
    assert "ref_3" not in blob and "toolu_" not in blob   # 원본 기록 없이 돈다(주소는 사람이 정한 시작 주소뿐)


def test_못_푼_ref·좌표·포커스_입력은_좌표로_바꾸지_않고_이유를_보인다():
    env = _Env()
    nav = (B + "navigate", {"url": "http://localhost:1/b"}, False, {"text": "navigated" + _ctx("seed", "http://localhost:1/b")})
    coord = (B + "computer", {"action": "left_click", "coordinate": [5, 6]}, False,
             {"text": "left_click at (5, 6)" + _ctx("seed", "http://localhost:1/b")})
    typed = (B + "computer", {"action": "type", "text": "텍스트표식"}, False, {"text": "typed 4 chars" + _ctx("seed", "http://localhost:1/b")})
    _rid, _select, view, _store = _review(env, "c-block", [READ, nav, _click("ref_3", url="http://localhost:1/b"), coord, typed])
    conv = view["conversion"]
    assert not any(s.get("do") in ("click", "type") for s in conv["steps"])          # 좌표·데스크톱 입력으로 빠지지 않음
    stale = next(v for v in view["steps"] if (v.get("refs") or [{}])[0].get("state") == "stale")
    assert stale["status"] == "unconvertible" and any("페이지가 변경된" in r for r in stale["reasons"])
    moves = [v for v in view["steps"] if v["type"] == "navigate"]
    assert moves and all(v["status"] != "unconvertible" for v in moves)               # 주소 가기는 그대로 된다(2026-12-15)
    others = [v for v in view["steps"] if v["role"] == "act" and not v.get("refs") and v["type"] != "navigate"]
    assert others and all(v["status"] == "unconvertible" for v in others)
    assert all(any("좌표·키·이동·포커스" in r for r in v["reasons"]) for v in others)


def test_체크박스·실패한_동작은_후보가_아니고_안내_글_칸은_실행_입력으로_채운다():
    env = _Env()
    tree = TREE + '  checkbox "새창표식" [ref_8] type="checkbox"\n'
    read = (B + "read_page", {}, False, {"text": tree + _ctx("seed", "http://localhost:1/a")})
    check = (B + "form_input", {"ref": "ref_8", "value": True}, False, {"text": "filled ref_8 with value" + _ctx("seed", "http://localhost:1/a")})
    fill = (B + "form_input", {"ref": "ref_4", "value": "폼값표식"}, False, {"text": "filled ref_4 with value" + _ctx("seed", "http://localhost:1/a")})
    failed = (B + "computer", {"action": "left_click", "ref": "ref_3"}, False,
              {"error": True, "text": "ref ref_3 not found" + _ctx("seed", "http://localhost:1/a")})
    _rid, _select, view, _store = _review(env, "c-unsup", [read, check, fill, failed])
    ir = env.open("c-unsup")["ir"]
    ev_check = next(e for e in ir.events if e.get("ref_id") == "ref_8")
    assert ev_check["ref_state"] == "resolved" and ev_check["mode"] == "set_checked"     # 상태 고르기 ≠ 값 채우기
    rows = {r["event"]: r for r in view["conversion"]["actions"]}
    assert rows[ev_check["native_id"]]["status"] == tc.UNRESOLVED and "set_checked" in rows[ev_check["native_id"]]["reason"]
    ev_fill = next(e for e in ir.events if e.get("ref_id") == "ref_4")
    assert ev_fill["element"]["by"] == "placeholder"
    # 안내 글로 찾는 칸은 관리형 브라우저가 찾을 수 있다(get_by_placeholder) - 값은 실행 입력으로만 받는다
    assert rows[ev_fill["native_id"]]["status"] == tc.AUTO and rows[ev_fill["native_id"]]["chosen"] == "browser_locator"
    fill_step = next(s for s in view["conversion"]["steps"] if s.get("op") == "fill")
    assert (fill_step["by"], fill_step["target"]) == ("placeholder", "검색안내") and fill_step["value"].startswith("${")
    assert "폼값표식" not in json.dumps(view["conversion"]["steps"], ensure_ascii=False)          # 원래 글자는 넣지 않는다
    assert [p["kind"] for p in view["conversion"]["parameters"]] == ["text"]
    assert [s["op"] for s in view["conversion"]["steps"]] == ["fill"]                    # 체크박스·실패한 클릭은 빠진다
    ev_failed = next(e for e in ir.events if e.get("ref_id") == "ref_3")
    assert ev_failed["ref_state"] == "action_failed" and "element" not in ev_failed
    assert ev_failed["native_id"] not in rows or rows[ev_failed["native_id"]]["status"] != tc.AUTO


# ── 4.3 끝까지: 시작 주소 → 승격(새 파일·열린 매크로·액션) → 리허설 ─────────────────
def _ready_browser_task(env, sid):
    """풀린 클릭 두 개뿐인 Claude 브라우저 작업(기록에 페이지 이동이 없다 - 실측 후보 작업 34개 중 28개가 이 모양)."""
    tree = TREE + '  generic "텍스트표식" [ref_7]\n'
    read = (B + "read_page", {}, False, {"text": tree + _ctx("seed", "http://localhost:1/a")})
    rid, select, _result, store = _review(env, sid, [read, _click("ref_3"), _click("ref_7")])
    return rid, select, store


def test_시작_주소가_없으면_첫_브라우저_단계에서_막고_정하면_그_앞에_연다():
    from backend.computer_use import review as rv
    env = _Env()
    rid, select, store = _ready_browser_task(env, "e-start")
    view = env.lib.review(rid, select)
    need = [s for s in view["steps"] if "start_url" in s["needs"]]
    assert len(need) == 1 and need[0]["blocking"] and "start_url" in need[0]["options"] and not view["ready"]
    try:
        env.lib.review_build(rid, select, "브라우저 작업", store)
        raise AssertionError("시작 주소 없이 만들어졌다")
    except rv.ReviewError as exc:
        assert exc.code == "review_required"
    try:
        env.lib.review_decide(rid, select, need[0]["id"], {"start_url": "file:///c:/x"})
        raise AssertionError("http/https가 아닌 주소를 받았다")
    except rv.ReviewError as exc:
        assert exc.code == "bad_decision"
    view = env.lib.review_decide(rid, select, need[0]["id"], {"start_url": "http://localhost:1/a"})
    assert view["ready"] and not any("start_url" in s["needs"] for s in view["steps"])
    steps = env.lib._review_state(rid, select)[3]["conversion"]["steps"]
    assert [(s["do"], s["op"]) for s in steps] == [("browser", "goto"), ("browser", "click"), ("browser", "click")]
    assert steps[0]["url"] == "http://localhost:1/a"


def test_끝까지_새_파일·열린_매크로·액션으로_승격하고_근거는_남기지_않는다():
    import glob
    import script_format
    from backend import trace_conversion as tcv
    from backend.computer_use import fragment
    env = _Env()
    rid, select, store = _ready_browser_task(env, "e-promote")
    first = next(s for s in env.lib.review(rid, select)["steps"] if "start_url" in s["needs"])
    env.lib.review_decide(rid, select, first["id"], {"start_url": "http://localhost:1/a"})
    made = env.lib.review_build(rid, select, "브라우저 작업", store)
    # 새 파일: 기존 저장(Script v2) + 가져오기 기록(근거는 여기에만)
    sessions = os.path.join(env.root, "imports")
    saved = tcv.save(made["conversion"], made["name"], store, preview_token=made["preview"]["preview_token"],
                     session_dir=sessions)
    text = open(os.path.join(store.saves_dir, saved["id"]), encoding="utf-8").read()
    for trace_only in ("toolu_", "ref_3", "ref_7", "read_page", "Claude_Browser", "resolved_ref"):
        assert trace_only not in text, trace_only
    parsed = script_format.parse_script(text, assets_dir=store.assets_dir)
    browser = [a for a in parsed["actions"].values() if a.get("type") == "browser"]
    assert sorted(a["op"] for a in browser) == ["click", "click", "goto"]
    assert {a.get("target_kind") for a in browser if a["op"] == "click"} == {"role", "text"}
    assert glob.glob(os.path.join(sessions, "*.import.json"))
    env.lib.record_promotion(rid, made, as_="cycle", destination={"kind": "new_file", "file": saved["id"]}, created={})
    # 열린 매크로에 사이클로·액션으로(서버 승격이 쓰는 같은 합치기)
    base = {"actions": {}, "action_order": [], "cycles": [], "conditions": [], "variables": {}, "variable_initial": {},
            "inputs": [], "global_sequence": []}
    assert fragment.action_problems(made["data"]) == []
    as_cycle, created = fragment.merge(base, made["data"], cycle_name="브라우저 작업")
    assert created["cycles"] == ["브라우저 작업"]
    as_actions, created2 = fragment.merge(base, made["data"], as_actions=True)
    assert len(created2["actions"]) == 3 and not as_actions["cycles"]
    stored = ""
    for path in glob.glob(os.path.join(env.root, "ornel", "**", "*"), recursive=True):
        if os.path.isfile(path):
            stored += open(path, encoding="utf-8", errors="replace").read()
    assert "저장표식" not in stored and "ref_3" not in stored          # Ornel 저장소에 대상 이름·ref가 없다


class _FakeOrnelBrowser:
    """리허설이 쓰는 Ornel 브라우저 자리. 무엇을 부탁받았는지만 적는다."""

    def __init__(self):
        self.calls = []

    def run(self, **kw):
        self.calls.append(("run", kw["op"], kw.get("url") or kw.get("target_value")))
        return True, None

    def highlight(self, **kw):
        self.calls.append(("highlight", kw["op"], kw.get("target_value")))
        return 1


def _rehearse(env, store, made, origin, monkeypatch):
    import time
    import pyautogui
    from backend.agent_runtime import AgentRuntime
    from macro_core import MacroEngine
    touched = []
    for name in ("click", "press", "hotkey", "scroll", "moveTo", "dragTo", "write", "typewrite"):
        monkeypatch.setattr(pyautogui, name, lambda *a, _n=name, **k: touched.append(_n))
    runtime = AgentRuntime(env.root, os.path.join(env.root, "assets"))
    runtime.app_browser = _FakeOrnelBrowser()
    runtime.rehearsal_web_in_app_getter = lambda: True          # 서버가 앱 설정(기본 켜짐)으로 채운다
    data = dict(made["data"], hide_overlay=True)
    kwargs = {"rehearsal_origin": origin} if origin else {}
    run = runtime.start_run("AI 기록 리허설", MacroEngine(), mode="rehearsal", inline_target=data, **kwargs)
    deadline = time.time() + 20
    while time.time() < deadline:
        state = runtime.get_run(run["run_id"])
        if state["status"] in ("completed", "failed", "stopped"):
            break
        time.sleep(0.2)
    assert "_rehearsal_origin" not in state
    return state, runtime.app_browser.calls, touched


def test_사람이_시작한_4_3_리허설은_브라우저_단계를_Ornel_브라우저에서_확인한다(monkeypatch):
    env = _Env()
    rid, select, store = _ready_browser_task(env, "e-rh")
    first = next(s for s in env.lib.review(rid, select)["steps"] if "start_url" in s["needs"])
    env.lib.review_decide(rid, select, first["id"], {"start_url": "http://localhost:1/a"})
    made = env.lib.review_build(rid, select, "브라우저 작업", store)
    state, calls, touched = _rehearse(env, store, made, "human", monkeypatch)
    assert state["status"] == "completed", state.get("failure_message")
    # 이동은 실제로 열고, 클릭은 대상을 찾아 표시만 한다(누르지 않음). 데스크톱 입력은 없다.
    assert calls == [("run", "goto", "http://localhost:1/a"), ("highlight", "click", "저장표식"),
                     ("highlight", "click", "텍스트표식")]
    assert touched == []
    # AI가 부른 리허설(기본)은 지금처럼 사용자가 보는 브라우저를 건드리지 않는다
    state2, calls2, touched2 = _rehearse(env, store, made, None, monkeypatch)
    assert state2["status"] == "completed" and calls2 == [] and touched2 == []



def test_열린_매크로에는_앞_단계_페이지에서_이어서_넣고_새_파일은_거절한다(monkeypatch):
    """한 실행 동안 관리형 브라우저는 하나다(macro_core._get_managed_browser_runner) - 열린 매크로 안에서는 앞 단계가 연
    페이지를 이어 쓸 수 있다. 그 결정이면 시작 주소 없이 넣고, 앞 단계가 없는 새 파일은 막는다."""
    import backend.server as srv
    from backend import undo_history
    from backend.computer_use import review as rv
    from macro_core import MacroEngine
    env = _Env()
    rid, select, store = _ready_browser_task(env, "e-cont")
    first = next(s for s in env.lib.review(rid, select)["steps"] if "start_url" in s["needs"])
    assert "continue_page" in first["options"]
    try:
        env.lib.review_decide(rid, select, first["id"], {"start_url": "http://localhost:1/a", "continue_page": True})
        raise AssertionError("둘 다 받았다")
    except rv.ReviewError as exc:
        assert exc.code == "bad_decision"
    view = env.lib.review_decide(rid, select, first["id"], {"continue_page": True})
    assert view["ready"] and view["continues_page"]
    steps = env.lib._review_state(rid, select)[3]["conversion"]["steps"]
    assert [(s["do"], s["op"]) for s in steps] == [("browser", "click"), ("browser", "click")]   # 이동을 넣지 않는다

    engine = MacroEngine()
    engine.actions, engine.action_order = {}, []
    engine.cycles = [{"name": "로그인 준비", "actions": []}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    engine.macro_name = "기존 매크로"
    monkeypatch.setattr(srv, "engine", engine)
    monkeypatch.setattr(srv, "cu_library", env.lib)
    monkeypatch.setattr(srv, "workflow_store", store)
    monkeypatch.setattr(srv, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(srv, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(srv, "undo_history", undo_history.UndoHistory(max_entries=20))

    class Req:
        headers = {"origin": "http://127.0.0.1:8000"}
    sel = srv.CUSelect(task_id=select["task_id"])
    preview = srv.cu_review_preview(rid, srv.CUBuildRequest(select=sel, name="이어서"), Req())
    assert preview["continues_page"] is True
    bad = srv.cu_review_promote(srv.CUPromoteRequest(record_id=rid, select=sel, name="이어서",
                                                     preview_token=preview["preview_token"], destination="new_file"), Req())
    assert bad["status"] == "error" and bad["code"] == "needs_start_url"
    token = srv._UNDO_REQUEST.set({"before": None, "entry": None, "scope": None})
    try:
        res = srv.cu_review_promote(srv.CUPromoteRequest(record_id=rid, select=sel, name="이어서",
                                                         preview_token=preview["preview_token"], destination="open_macro"), Req())
    finally:
        srv._UNDO_REQUEST.reset(token)
    assert res["status"] == "imported" and res["created"]["cycles"] == ["이어서"]
    added = engine.cycles[-1]
    ops = [engine.actions[s["action_id"]].get("op") for s in added["actions"]]
    assert ops == ["click", "click"]                     # 앞 '로그인 준비' 사이클이 연 페이지에서 바로 누른다


# ── 4.3 결정 신호: 실행 입력 결정(J2) · 화면 값 가능성(J4) · 참고(J1) ─────────────────
def _type(text):
    return (B + "computer", {"action": "type", "text": text}, False,
            {"text": f"typed {len(text)} chars" + _ctx("seed", "http://localhost:1/a")})


def _page(lines):
    return (B + "read_page", {}, False, {"text": lines + _ctx("seed", "http://localhost:1/a")})


def _views(env, sid, calls):
    env.transcript(sid, calls)
    env.lib.scan_once()
    rid = record_id_for("claude_code", sid)
    out = env.lib.open_record(rid)
    select = {"task_id": out["tasks"][0]["id"]}
    return rid, select, env.lib.review(rid, select)


def _input_views(view):
    return [v for v in view["steps"] if v["type"] in ("input", "submit")]


def test_직접_입력한_값이_화면에_다시_보여도_화면_값이_아니다():
    # 실측 Codex: '화면에서 읽은 값'으로 잡힌 28개 중 24개가 AI가 앞서 넣은 값이 화면에 다시 보인 것이었다
    env = _Env()
    _rid, _sel, view = _views(env, "s-echo", [
        _page('textbox "" [ref_4] type="text"'), _type("검색어표식"),
        _page('textbox "검색어표식" [ref_4] type="text"'),        # 입력칸에 방금 넣은 글자가 보인다
        _type("검색어표식")])
    assert not any(x["code"] == "J4" for v in _input_views(view) for x in v["signals"])
    assert not any("dynamic_value" in v["needs"] for v in view["steps"])


def test_화면에서_본_값을_넣으면_동적_값_가능성이고_셸·안내글은_근거가_아니다():
    env = _Env()
    rid, select, view = _views(env, "s-screen", [_page('listitem "서울역 3번 출구" [ref_9]'), _type("서울역 3번 출구")])
    (step,) = [v for v in _input_views(view) if v["signals"]]
    assert [(x["code"], x["kind"]) for x in step["signals"]] == [("J4", "dynamic")]
    assert "dynamic_value" in step["needs"] and {"input_run", "input_literal", "judge_agent"} <= set(step["options"])
    view = env.lib.review_decide(rid, select, step["id"], {"input": {"mode": "run_input"}})
    assert not any("dynamic_value" in v["needs"] for v in view["steps"])
    # 셸 출력에만 있던 값, 입력칸 안내 글 예시는 화면 데이터가 아니다
    env2 = _Env()
    _r, _s, view2 = _views(env2, "s-shell", [("Bash", {"command": "명령표식"}, False, {"text": "결과 강남역 2번 출구"}),
                                              _page('textbox [ref_4] placeholder="예: 확인"'),
                                              _type("강남역 2번 출구"), _type("확인")])
    assert not any(x["code"] == "J4" for v in view2["steps"] for x in v["signals"])


def test_짧은_값은_바로_앞_화면의_독립된_글자일_때만_잡는다():
    env = _Env()
    _r, _s, alone = _views(env, "s-short1", [_page('button "서울" [ref_2]'), _type("서울")])
    assert any(x["code"] == "J4" for v in _input_views(alone) for x in v["signals"])
    env2 = _Env()
    _r2, _s2, inside = _views(env2, "s-short2", [_page('generic "오늘 서울 날씨" [ref_5]'), _type("서울")])
    assert not any(x["code"] == "J4" for v in _input_views(inside) for x in v["signals"])


def test_회차마다_달라진_입력은_판단이_아니라_실행_입력_결정이다():
    env = _Env()
    tree = 'button "다음표식" [ref_3]\n  button "확인표식" [ref_8]\n'
    calls = [_page(tree)]
    for word in ("첫째값", "둘째값", "셋째값"):          # 회차마다: 칸 누르고 글자 넣고 Enter, 그다음 고정 버튼
        calls += [_click("ref_3"), _type(word),
                  (B + "computer", {"action": "key", "text": "Return"}, False, {"text": "pressed Return" + _ctx("seed", "http://localhost:1/a")}),
                  _click("ref_8")]
    rid, select, view = _views(env, "s-rep", calls)
    inputs = [v for v in view["steps"] if v["type"] in ("input", "submit")]
    clicks = [v for v in view["steps"] if v["type"] == "click"]
    assert len(inputs) == 3 and all([(x["code"], x["kind"]) for x in v["signals"]] == [("J2", "input")] for v in inputs)
    assert all("input_choice" in v["needs"] and "judge_fixed" not in v["options"] for v in inputs)
    assert not any(x["code"] == "J2" for v in clicks for x in v["signals"])          # 고정 버튼 클릭은 바뀌지 않았다
    for v in inputs:
        view = env.lib.review_decide(rid, select, v["id"], {"input": {"mode": "run_input"}})
    assert not any("input_choice" in v["needs"] for v in view["steps"])
    conv = env.lib._review_state(rid, select)[3]["conversion"]
    assert not any(s.get("do") == "agent_decision" for s in conv["steps"])         # AI 판단 단계를 만들지 않는다
    assert view["counts"]["input_choice"] == 0 and view["counts"]["judgment"] == 0


def test_입력칸_이름에_보인_예시는_근거가_아니고_선택지_이름은_근거다():
    # 실측: 라벨 없는 칸은 안내 글('예) 125')이 칸 이름으로 보인다 - 그것을 그대로 넣은 것은 화면 데이터가 아니다
    env = _Env()
    _r, _s, field = _views(env, "s-field", [_page('textbox "예) 125" [ref_12] type="number"'), _type("125")])
    assert not any(x["code"] == "J4" for v in _input_views(field) for x in v["signals"])
    env3 = _Env()                                                # 묶음 결과의 구역 머리가 붙은 줄도 같다
    _r3, _s3, batch = _views(env3, "s-field-b", [_page('[read_page] textbox "예) 샴피뇽" [ref_8] type="search"'), _type("샴피뇽")])
    assert not any(x["code"] == "J4" for v in _input_views(batch) for x in v["signals"])
    env2 = _Env()
    _r2, _s2, option = _views(env2, "s-option", [_page('combobox "배송" [ref_3]\n  option "보통 배송" value="std"'),
                                                  _type("보통 배송")])
    assert any(x["code"] == "J4" for v in _input_views(option) for x in v["signals"])


def test_변환_불가는_한꺼번에_빼고_대안을_고른_단계와_스크립트_경고는_남긴다(monkeypatch):
    import backend.server as srv
    env = _Env()
    ctx = _ctx("seed", "http://localhost:1/a")
    nav = (B + "navigate", {"url": "back"}, False, {"text": "navigated" + ctx})          # 뒤로 가기는 주소가 없다
    coord = (B + "computer", {"action": "left_click", "coordinate": [5, 6]}, False, {"text": "left_click at (5, 6)" + ctx})
    script = (B + "javascript_tool", {"action": "javascript_exec", "text": "스크립트표식()"}, False, {"text": "1" + ctx})
    rid, select, _res, store = _review(env, "s-bulk", [nav, READ, script, _click("ref_3"), coord, _type("텍스트표식")])
    view = env.lib.review(rid, select)
    assert view["script_skipped"] == 1                     # 접힌 페이지 스크립트 1개는 옮기지 않는다고 알린다
    open_ids = [v["id"] for v in view["steps"] if "unconvertible" in v["needs"] and not v["decision"]]
    nav_step = next(v for v in view["steps"] if "goto" in v["options"])
    assert nav_step["id"] in open_ids and view["counts"]["unconvertible_open"] == len(open_ids) >= 2   # 이동 · 좌표 클릭+글자 입력
    env.lib.review_decide(rid, select, nav_step["id"], {"goto": "http://localhost:1/a"})    # 사람이 고른 대안
    view = env.lib.review_drop_unconvertible(rid, select)
    assert view["dropped"] == len(open_ids) - 1 and view["counts"]["unconvertible_open"] == 0
    decided = {v["id"]: v["decision"] for v in view["steps"]}
    assert decided[nav_step["id"]] == {"goto": "http://localhost:1/a"}                     # 대안은 그대로
    assert all(decided[i] == {"keep": "drop"} for i in open_ids if i != nav_step["id"])
    assert view["ready"]                                   # 시작 주소는 이동 단계(goto)가 맡는다
    # 저장 창(미리보기)에도 스크립트 경고가 보인다
    monkeypatch.setattr(srv, "cu_library", env.lib)
    monkeypatch.setattr(srv, "workflow_store", store)

    class Req:
        headers = {"origin": "http://127.0.0.1:8000"}
    sel = srv.CUSelect(task_id=select["task_id"])
    route = srv.cu_review_drop_unconvertible(rid, srv.CUReviewRequest(select=sel), Req())
    assert route["dropped"] == 0                           # 더 뺄 것이 없다
    preview = srv.cu_review_preview(rid, srv.CUBuildRequest(select=sel, name="스크립트"), Req())
    assert any("페이지 스크립트로 한 일 1개" in w for w in preview["warnings"])
    assert "스크립트표식" not in json.dumps(preview, ensure_ascii=False)


def test_AI가_누른_뒤_확인한_새_글자는_결과_확인_후보가_되고_저장소엔_지문만_남는다():
    env = _Env()
    before = _page('button "저장표식" [ref_3]\n  generic "목록표식" [ref_4]')
    after = _page('button "저장표식" [ref_3]\n  generic "목록표식" [ref_4]\n  generic "저장되었습니다표식" [ref_20]\n'
                  '  generic "주문 20261016" [ref_21]\n  generic "검색어표식" [ref_22]')
    rid, select, _res, store = _review(env, "s-confirm", [before, _type("검색어표식"), _click("ref_3"), after])
    view = env.lib.review(rid, select)
    click = next(v for v in view["steps"] if v["how"] == "browser_locator")
    # 전에 있던 글자·입력값·긴 숫자는 후보가 아니다
    assert [c["text"] for c in click["confirm"]] == ["저장되었습니다표식"]
    first = next((v for v in view["steps"] if "start_url" in v["needs"]), None)
    if first:
        env.lib.review_decide(rid, select, first["id"], {"start_url": "http://localhost:1/a"})
    base = next(v for v in env.lib.review(rid, select)["steps"] if v["id"] == click["id"])["decision"]
    env.lib.review_decide(rid, select, click["id"], dict(base, confirm_text=click["confirm"][0]["id"]))
    steps = env.lib._review_state(rid, select)[3]["conversion"]["steps"]
    ops = [(s.get("do"), s.get("op"), s.get("by")) for s in steps]
    k = ops.index(("browser", "click", "role"))
    assert ops[k + 1] == ("browser", "wait_for", "text") and steps[k + 1]["target"] == "저장되었습니다표식"
    blob = ""
    for folder, _dirs, files in os.walk(os.path.join(env.root, "ornel")):
        for name in files:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                blob += f.read()
    assert "저장되었습니다표식" not in blob and click["confirm"][0]["id"] in blob       # 덮개에는 지문만


def test_다른_기록에서도_비슷한_일을_시켰으면_또_시킨_일로_표시하고_지문만_남긴다():
    env = _Env()
    tree = TREE + '  generic "텍스트표식" [ref_7]\n  link "다음표식" [ref_9]\n'
    read = (B + "read_page", {}, False, {"text": tree + _ctx("seed", "http://localhost:1/a")})
    same = [read, _click("ref_3"), _click("ref_7"), _click("ref_9")]
    other_tree = 'button "전혀다른표식" [ref_3]\n  link "잘못된표식" [ref_9]\n'
    other = [(B + "read_page", {}, False, {"text": other_tree + _ctx("seed", "http://localhost:1/a")}),
             _click("ref_3"), _click("ref_9")]
    env.transcript("s-sim-a", same)
    env.transcript("s-sim-b", same)
    env.transcript("s-sim-c", other)
    env.lib.scan_once()
    for sid in ("s-sim-a", "s-sim-c"):
        env.lib.open_record(record_id_for("claude_code", sid))
    out_b = env.lib.open_record(record_id_for("claude_code", "s-sim-b"))
    assert [t["similar"] for t in out_b["tasks"]] == [1]                 # a와 비슷하다(c는 다른 일)
    out_c = env.lib.open_record(record_id_for("claude_code", "s-sim-c"))
    assert [t["similar"] for t in out_c["tasks"]] == [0]
    blob = ""
    for folder, _dirs, files in os.walk(os.path.join(env.root, "ornel")):
        for name in files:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                blob += f.read()
    assert "task_marks" in blob and "저장표식" not in blob and "다음표식" not in blob   # 지문만 남는다
    env.lib.forget(record_id_for("claude_code", "s-sim-a"))
    out_b = env.lib.open_record(record_id_for("claude_code", "s-sim-b"))
    assert [t["similar"] for t in out_b["tasks"]] == [0]                 # 지운 기록은 비교에서 빠진다
