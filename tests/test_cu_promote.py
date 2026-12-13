# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.3 실행 단위로 만들기 — 작업 선택 → 변환 분석 → 검토 → 리허설 → Action/Cycle 저장.

합성 기록(tests/cu_fixtures.py)만 쓴다. 설계: docs/superpowers/plans/2026-10-09-ornel-4.3-cu-review-promote.md 14절.
"""
import glob
import json
import os
import tempfile
import time

import pytest

import script_format
from backend import trace_conversion as tc
from backend.agent_workflows import AgentWorkflowStore
from backend.computer_use import analysis as an
from backend.computer_use import bridge, fragment
from backend.computer_use import review as rv
from backend.computer_use.library import CULibrary
from backend.computer_use.scanner import record_id_for
from tests import cu_fixtures as fx

SCENARIOS = os.path.join(os.path.dirname(__file__), "fixtures", "cu_scenarios")
WIN = {"id": 7, "app": "notepad.exe", "title": "보고서_초안_급여 - 메모장"}
LOGIN = json.load(open(os.path.join(SCENARIOS, "01_login_then_search.json"), encoding="utf-8"))["steps"]
NOTE = [{"turn": "메모장에 써 줘"}, {"shot": 1},
        {"click": [300, 200], "desc": "Click the text area"}, {"type": "안녕하세요", "desc": "Type the greeting"},
        {"key": "ctrl+s", "desc": "Save the file"}, {"shot": 2}]


class Env:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="cu43_")
        self.env = {"CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude"), "CODEX_HOME": os.path.join(self.root, "codex")}
        self.data = os.path.join(self.root, "ornel")
        self.lib = CULibrary(self.data, env=self.env, clock=lambda: fx.T0 + 999_999)
        self.lib.store.save_settings(dict(self.lib.settings(), enabled=True, range_days=None))
        self.store = AgentWorkflowStore(os.path.join(self.root, "saves"), os.path.join(self.root, "assets"),
                                        script_module=script_format)

    def claude(self, sid, steps):
        built = fx.claude(sid, fx.expand(steps))
        fx.write(os.path.join(self.env["CLAUDE_CONFIG_DIR"], "projects", "p", sid + ".jsonl"), built.lines)
        return self.open("claude_code", sid), built

    def codex(self, sid, steps, window=WIN):
        built = fx.codex(sid, fx.expand(steps), window=window)
        fx.write(os.path.join(self.env["CODEX_HOME"], "sessions", "2026", "10", "09",
                              f"rollout-2026-10-09T00-00-00-{sid}.jsonl"), built.lines)
        return self.open("codex", sid), built

    def open(self, provider, sid):
        self.lib.scan_once()
        rid = record_id_for(provider, sid)
        return rid, self.lib.open_record(rid)

    def first(self, opened):
        rid, out = opened
        return rid, {"task_id": out["tasks"][0]["id"]}

    def decide_all(self, rid, select, **kw):
        """막힌 단계마다 무난한 결정: 검토는 이대로 사용, 판단은 고정, 변환 불가·사람 자리는 빼기."""
        view = self.lib.review(rid, select)
        for _ in range(30):
            todo = [s for s in view["steps"] if s["blocking"]]
            if not todo:
                return view
            s = todo[0]
            base = dict(s["decision"])
            if "judgment" in s["needs"]:
                base["judge"] = {"as": "fixed"}
            if "review" in s["needs"]:
                base["keep"] = "accept"
            if "unconvertible" in s["needs"] or "human" in s["needs"]:
                base = {"keep": "drop"}
            view = self.lib.review_decide(rid, select, s["id"], base)
        raise AssertionError("결정이 끝나지 않습니다")


@pytest.fixture
def env():
    return Env()


# ---------------------------------------------------------------- 1. 다리
def test_다리는_모양만_바꾼다_Claude는_화면좌표_Codex는_창좌표_원본번호가_사건id(env):
    (rid, out), built = env.claude("b1", NOTE)
    holder = env.lib.opener.cache[rid]
    steps = [s for t in holder["tasks"] for s in t["steps"] if s["role"] == "act"]
    ir = bridge.to_conversion_ir(steps, provider="claude_code", desktop=(1920, 1080))
    assert {e["id"] for e in ir["events"]} <= {n for s in steps for n in s["natives"]}
    frame = next(iter(ir["frames"].values()))
    assert frame["kind"] == "display_screenshot" and frame["to_desktop"]["status"] == "inferred"
    assert frame["to_desktop"]["scale_x"] == 1920 / fx.SCREEN[0]
    key = next(e for e in ir["events"] if e["kind"] == "key.press")
    assert key["chord"] == "ctrl+s"
    assert bridge.chord("Return") == "enter" and bridge.chord("ctrl+Page_Down") == "ctrl+page down"
    assert "생각표식" not in json.dumps(ir, ensure_ascii=False)
    (rid2, _o), _b = env.codex("b2", NOTE)
    holder2 = env.lib.opener.cache[rid2]
    steps2 = [s for t in holder2["tasks"] for s in t["steps"] if s["role"] == "act"]
    ir2 = bridge.to_conversion_ir(steps2, provider="codex")
    click = next(e for e in ir2["events"] if e["kind"] == "pointer.click")
    assert ir2["frames"][click["target"]["point"]["frame"]]["kind"] == "window_screenshot"
    # 창 제목의 문서 이름은 빼고 프로그램 이름으로 묶는다(bridge.program_title)
    assert click["target"]["window"] == {"title": bridge.program_title(WIN["title"]), "app": "notepad.exe"}


# ---------------------------------------------------------------- 2. 상태 4종
def test_상태_원래좌표는_검토필요_앱열기는_변환불가_결정전엔_저장이_막힌다(env):
    rid, select = env.first(env.claude("s1", LOGIN)[0])
    view = env.lib.review(rid, select)
    status = {s["label"]: s["status"] for s in view["steps"]}
    assert status["Chrome 열기"] == "unconvertible"
    assert all(s["status"] == "review" for s in view["steps"] if s["how"] == "desktop_point")
    assert not view["ready"] and view["remaining"] == len(view["steps"])
    with pytest.raises(rv.ReviewError):
        env.lib.review_build(rid, select, "x", env.store)
    view = env.decide_all(rid, select)
    assert view["ready"] and view["remaining"] == 0


def test_Codex_창좌표는_추정이면_검토필요_실측보정이면_그대로_확정(env, monkeypatch):
    rid, select = env.first(env.codex("c1", NOTE)[0])
    view = env.lib.review(rid, select)
    click = next(s for s in view["steps"] if s["how"] == "window_relative")
    assert click["status"] == "review" and view["calibration"]["source"] == "default"
    seen = {}

    def fake_measure(title, process=""):
        seen["args"] = (title, process)
        # 합성 그림이 작아서(64×40) 실제 제목 표시줄 높이를 빼면 창 밖이 된다 - 여기선 0으로 잰 셈 친다.
        return {"scale": 1.25, "caption_px": 0, "border_px": 0, "measured": True, "process": "notepad.exe",
                "basis": "창 'notepad.exe' 125%"}
    monkeypatch.setattr(rv, "measure_window", fake_measure)
    view = env.lib.review_calibrate(rid, select, "notepad.exe")
    assert seen["args"] == (WIN["title"], "notepad.exe")
    click = next(s for s in view["steps"] if s["how"] == "window_relative")
    assert click["status"] == "confirmed" and view["calibration"]["source"] == "measured"
    stored = json.dumps(env.lib.store.load_record(rid), ensure_ascii=False)
    assert WIN["title"] not in stored            # 창 제목은 덮개에 남지 않는다(앱 이름·숫자만)
    # 실측이어도 창 안쪽 밖(제목 표시줄)을 누르는 좌표면 확인이 필요하다
    monkeypatch.setattr(rv, "measure_window", lambda t, p="": {"scale": 1.0, "caption_px": 38, "border_px": 1,
                                                               "measured": True, "process": "notepad.exe", "basis": "x"})
    view = env.lib.review_calibrate(rid, select, "notepad.exe")
    click = next(s for s in view["steps"] if s["how"] == "window_relative")
    assert click["status"] == "review" and "창 안쪽 밖" in click["reasons"][0]


def test_셸은_같은_셸이고_명령을_확인했을_때만_셸_단계(env):
    ir = {"events": [
        {"id": "a", "seq": 1, "class": "context", "kind": "shell", "shell": "powershell", "command": "Get-Date", "cwd": "C:\\w"},
        {"id": "b", "seq": 2, "class": "context", "kind": "shell", "shell": "pwsh", "command": "Get-Date"},
        {"id": "c", "seq": 3, "class": "context", "kind": "file", "tool": "Write"},
        {"id": "d", "seq": 4, "class": "context", "kind": "file", "tool": "Read", "readonly": True},
        {"id": "e", "seq": 5, "class": "action", "kind": "key.press", "chord": "enter"}], "frames": {}}
    r = tc.convert(ir)
    st = {row["event"]: row["status"] for row in r["actions"]}
    assert st == {"a": "unresolved", "b": "unresolved", "c": "unresolved", "d": "removed", "e": "auto"}
    with pytest.raises(tc.TraceConversionError) as exc:
        tc.convert(ir, {"a": {"use": "shell", "command_sha": "틀린지문"}})
    assert exc.value.code == "command_changed"
    with pytest.raises(tc.TraceConversionError):
        tc.convert(ir, {"b": {"use": "shell", "command_sha": tc._digest("Get-Date")}})   # pwsh는 옮기지 않는다
    ok = tc.convert(ir, {"a": {"use": "shell", "command_sha": tc._digest("Get-Date")}, "b": {"drop": True},
                         "c": {"drop": True}})
    shell = next(s for s in ok["steps"] if s["do"] == "shell")
    assert (shell["command"], shell["shell"], shell["working_dir"]) == ("Get-Date", "powershell", "C:\\w")
    assert ok["ready"]


# ---------------------------------------------------------------- 3. 판단 가능성
def test_여러_번_살펴본_신호는_참고만이고_설명_낱말은_디버그에만_남는다(env):
    # J1(여러 번 살펴봄)은 대부분 탐색·확인이라 막지 않는다. J3(설명에 'Select')는 근거가 약해 화면에 보이지 않는다.
    # 원하면 AI 판단은 여전히 고를 수 있다.
    steps = [{"turn": "주문 고르기"}, {"shot": 1}, {"shot": 1}, {"shot": 1},
             {"click": [400, 300], "desc": "Select the newest order"}, {"shot": 2}]
    rid, select = env.first(env.claude("j1", steps)[0])
    view = env.lib.review(rid, select)
    click = next(s for s in view["steps"] if s["type"] == "click")
    assert [(g["code"], g["kind"]) for g in click["signals"]] == [("J1", "hint")]
    assert click["debug_signals"] == ["J3"]
    assert not {"judgment", "dynamic_value", "input_choice"} & set(click["needs"]) and click["decision"] == {}
    assert "judge_agent" in click["options"] and "judge_fixed" not in click["options"]
    view = env.lib.review_decide(rid, select, click["id"], {"keep": "accept", "judge": {
        "as": "agent", "prompt": "가장 최근 주문을 열까요?", "output": "boolean"}})
    assert view["ready"]
    built = env.lib.review_build(rid, select, "주문 열기", env.store)
    cond = built["data"]["conditions"][0]
    assert cond["cond_type"] == "agent" and cond["agent_prompt"] == "가장 최근 주문을 열까요?"
    trig = [i for i in built["data"]["global_sequence"] if i["type"] == "trigger"][0]
    assert trig["not_detected_action"] == "stop"              # 아니오면 그 동작을 하지 않고 멈춘다
    with pytest.raises(rv.ReviewError):                        # 화면 좌표 클릭은 값 판단 불가 → 결정이 거절된다
        env.lib.review_decide(rid, select, click["id"], {"judge": {"as": "agent", "prompt": "q", "output": "choice",
                                                                    "options": ["a"], "into": "v"}})


def test_사람_확인은_판단실행기를_사람으로_한다(env):
    rid, select = env.first(env.claude("j2", NOTE)[0])
    view = env.lib.review(rid, select)
    key = next(s for s in view["steps"] if s["type"] == "key")
    env.decide_all(rid, select)
    env.lib.review_decide(rid, select, key["id"], {"judge": {"as": "human", "prompt": "저장해도 될까요?"}})
    built = env.lib.review_build(rid, select, "메모", env.store)
    assert built["data"]["conditions"][0]["agent_executors"] == ["human"]


# ---------------------------------------------------------------- 4. 결정은 원본 번호에 묶인다
def test_결정은_분석_버전이_바뀌어도_남는다(env, monkeypatch):
    rid, select = env.first(env.claude("d1", LOGIN)[0])
    env.decide_all(rid, select)
    monkeypatch.setattr(an, "SEGMENTER_VERSION", an.SEGMENTER_VERSION + 1)
    env.lib.opener.clear()
    out = env.lib.open_record(rid)
    view = env.lib.review(rid, {"task_id": out["tasks"][0]["id"]})
    assert view["ready"]


# ---------------------------------------------------------------- 5. 입력값
def test_입력값_비밀은_저장불가_값저장은_덮개에_없고_매크로에만(env):
    (rid, out), built = env.claude("i1", LOGIN)
    select = {"task_id": out["tasks"][0]["id"]}
    view = env.decide_all(rid, select)
    kinds = sorted(i["kind"] for i in view["inputs"])
    assert kinds == ["secret", "text"]
    secret_step = next(i for i in view["inputs"] if i["kind"] == "secret")["steps"][0]
    with pytest.raises(rv.ReviewError):
        env.lib.review_decide(rid, select, secret_step, {"keep": "accept", "input": {"mode": "literal"}})
    text_step = next(i for i in view["inputs"] if i["kind"] == "text")["steps"][0]
    view = env.lib.review_decide(rid, select, text_step, {"keep": "accept", "input": {"mode": "literal"}})
    stored = json.dumps(env.lib.store.load_record(rid), ensure_ascii=False)
    assert "admin" not in stored and "Pw!9xKq2Lm" not in stored
    made = env.lib.review_build(rid, select, "로그인", env.store)
    assert "admin" in made["preview"]["script"] and "Pw!9xKq2Lm" not in made["preview"]["script"]
    assert [d["type"] for d in made["data"]["inputs"]] == ["secret"]


# ---------------------------------------------------------------- 6. 저장 - 새 파일
def test_새_파일로_저장하면_Script_v2_보통_문장이고_근거는_없다(env):
    (rid, out), _b = env.codex("n1", NOTE)
    select = {"task_id": out["tasks"][0]["id"]}
    env.decide_all(rid, select)
    made = env.lib.review_build(rid, select, "메모 쓰기", env.store)
    saved = tc.save(made["conversion"], made["name"], env.store, preview_token=made["preview"]["preview_token"],
                    session_dir=os.path.join(env.root, "imports"))
    text = open(os.path.join(env.store.saves_dir, saved["id"]), encoding="utf-8").read()
    assert "call_n1" not in text and "native" not in text and "생각표식" not in text
    parsed = script_format.parse_script(text, assets_dir=env.store.assets_dir)
    binding = [c for c in parsed["cycles"] if (c.get("window_binding") or {}).get("enabled")]
    assert binding and binding[0]["window_binding"]["title_pattern"] == bridge.program_title(WIN["title"])
    env.lib.record_promotion(rid, made, as_="cycle", destination={"kind": "new_file", "file": saved["id"]}, created={})
    again = env.lib.open_record(rid)
    assert again["tasks"][0]["promoted"][0]["destination"] == "new_file"


def test_창_제목은_저장_전에_고칠_수_있다(env):
    rid, select = env.first(env.codex("w1", NOTE)[0])
    env.decide_all(rid, select)
    env.lib.review_window_title(rid, select, "notepad.exe", "메모장")
    made = env.lib.review_build(rid, select, "메모", env.store)
    titles = [c["window_binding"]["title_pattern"] for c in made["data"]["cycles"] if c.get("window_binding")]
    assert titles == ["메모장"]


# ---------------------------------------------------------------- 7. 열린 매크로에 합치기
def _state():
    return {"actions": {"a1": {"id": "a1", "name": "메모 쓰기", "type": "single", "coords": [[1, 1]]}},
            "action_order": ["a1"], "cycles": [{"name": "메모 쓰기", "actions": [{"action_id": "a1"}]}],
            "conditions": [], "variables": {}, "variable_initial": {}, "inputs": [],
            "global_sequence": [{"type": "cycle", "cycle_index": 0}]}


def test_합치기는_이름겹침을_피하고_순서는_고를_때만_바꾼다(env):
    (rid, out), _b = env.claude("m1", NOTE)
    select = {"task_id": out["tasks"][0]["id"]}
    env.decide_all(rid, select)
    made = env.lib.review_build(rid, select, "메모 쓰기", env.store)
    new, created = fragment.merge(_state(), made["data"], cycle_name="메모 쓰기")
    assert created["cycles"] == ["메모 쓰기 (2)"]
    assert new["global_sequence"] == _state()["global_sequence"]          # 순서는 그대로
    assert set(new["actions"]) - {"a1"} and all(a.startswith("cu_action_") for a in set(new["actions"]) - {"a1"})
    cycle = new["cycles"][1]
    assert all(step["action_id"] in new["actions"] for step in cycle["actions"])
    new2, _c = fragment.merge(_state(), made["data"], add_to_sequence=True)
    assert new2["global_sequence"][-1] == {**made["data"]["global_sequence"][0], "cycle_index": 1}


def test_판단이_있으면_실행_순서에_꼭_넣고_액션으로는_못_넣는다(env):
    rid, select = env.first(env.claude("m2", NOTE)[0])
    view = env.decide_all(rid, select)
    key = next(s for s in view["steps"] if s["type"] == "key")
    env.lib.review_decide(rid, select, key["id"], {"judge": {"as": "human", "prompt": "저장할까요?"}})
    made = env.lib.review_build(rid, select, "메모", env.store)
    assert fragment.needs_sequence(made["data"])
    with pytest.raises(fragment.FragmentError) as exc:
        fragment.merge(_state(), made["data"])
    assert exc.value.code == "needs_sequence"
    assert fragment.action_problems(made["data"])


def test_액션으로_넣기는_창_기준_클릭을_거절한다(env):
    rid, select = env.first(env.codex("a1", NOTE)[0])
    env.decide_all(rid, select)
    made = env.lib.review_build(rid, select, "메모", env.store)
    with pytest.raises(fragment.FragmentError) as exc:
        fragment.merge(_state(), made["data"], as_actions=True)
    assert exc.value.code == "not_actions"
    rid2, select2 = env.first(env.claude("a2", NOTE)[0])
    env.decide_all(rid2, select2)
    made2 = env.lib.review_build(rid2, select2, "메모", env.store)
    new, created = fragment.merge(_state(), made2["data"], as_actions=True)
    assert len(new["cycles"]) == 1 and len(created["actions"]) == len(made2["data"]["actions"])


def test_서버_승격은_실행_취소_한_번에_빠진다(env, monkeypatch):
    import backend.server as srv
    from macro_core import MacroEngine
    from backend import undo_history
    rid, select = env.first(env.claude("u1", NOTE)[0])
    env.decide_all(rid, select)
    engine = MacroEngine()
    engine.actions, engine.action_order = {}, []
    engine.cycles = [{"name": "기존", "actions": []}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    engine.macro_name = "기존 매크로"
    monkeypatch.setattr(srv, "engine", engine)
    monkeypatch.setattr(srv, "cu_library", env.lib)
    monkeypatch.setattr(srv, "workflow_store", env.store)
    monkeypatch.setattr(srv, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(srv, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(srv, "undo_history", undo_history.UndoHistory(max_entries=20))

    class Req:
        headers = {"origin": "http://127.0.0.1:8000"}
    sel = srv.CUSelect(task_id=select["task_id"])
    preview = srv.cu_review_preview(rid, srv.CUBuildRequest(select=sel, name="메모"), Req())
    assert preview["destination"]["default"] == "open_macro"
    before = srv._capture_snapshot()
    token = srv._UNDO_REQUEST.set({"before": None, "entry": None, "scope": None})
    try:
        res = srv.cu_review_promote(srv.CUPromoteRequest(record_id=rid, select=sel, name="메모", preview_token=preview["preview_token"],
                                                              destination="open_macro"), Req())
        holder = srv._UNDO_REQUEST.get()
    finally:
        srv._UNDO_REQUEST.reset(token)
    assert res["status"] == "imported" and res["created"]["cycles"] == ["메모"]
    assert [c["name"] for c in engine.cycles] == ["기존", "메모"] and engine.global_sequence == before["global_sequence"]
    entry = srv.undo_history.record(holder["before"], srv._capture_snapshot(), None)
    assert entry is not None
    srv._restore_snapshot(holder["before"])
    assert [c["name"] for c in engine.cycles] == ["기존"] and not engine.actions
    bad = srv.cu_review_promote(srv.CUPromoteRequest(record_id=rid, select=sel, name="메모", preview_token="옛것",
                                                          destination="open_macro"), Req())
    assert bad["code"] == "conversion_changed"

    class NoOrigin:
        headers = {}
    assert getattr(srv.cu_review(rid, srv.CUReviewRequest(select=sel), NoOrigin()), "status_code", 200) == 403


# ---------------------------------------------------------------- 8. 리허설
def test_리허설은_저장_전_데이터를_dry_run으로만_돌리고_실제_입력·명령은_없다(env, monkeypatch):
    import pyautogui
    import subprocess
    import macro_core
    from backend.agent_runtime import AgentRuntime, AgentRuntimeError
    from macro_core import MacroEngine
    touched = []
    for name in ("click", "press", "hotkey", "scroll", "moveTo", "dragTo"):
        monkeypatch.setattr(pyautogui, name, lambda *a, _n=name, **k: touched.append(_n))
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: touched.append("Popen") or (_ for _ in ()).throw(OSError()))
    from backend.simple_workflows import SimpleWorkflowCompiler
    data = SimpleWorkflowCompiler(env.store.assets_dir).compile("리허설", [
        {"do": "click", "at": [5, 5]},
        {"do": "shell", "command": "Remove-Item C:\없는폴더 -Recurse"},
        {"do": "type", "text": "보내기"}, {"do": "key", "key": "enter"}])["data"]
    data["hide_overlay"] = True
    runtime = AgentRuntime(env.root, os.path.join(env.root, "assets"))
    current = MacroEngine()
    with pytest.raises(AgentRuntimeError) as exc:
        runtime.start_run("x", current, mode="live", inline_target=data)
    assert exc.value.code == "inline_live"
    run = runtime.start_run("AI 기록 리허설", current, mode="rehearsal", inline_target=data)
    deadline = time.time() + 20
    while time.time() < deadline:
        state = runtime.get_run(run["run_id"])
        if state["status"] in ("completed", "failed", "stopped"):
            break
        time.sleep(0.2)
    assert state["status"] == "completed", state.get("failure_message")
    assert touched == []
    logs = " ".join(str(l) for l in state["logs"])
    assert "명령" in logs or "PowerShell" in logs or "🖥" in logs


# ---------------------------------------------------------------- 9. 디스크
def test_승격_뒤_덮개와_승격_기록에_값·요청·창제목이_없다(env):
    (rid, out), built = env.codex("k1", LOGIN)
    select = {"task_id": out["tasks"][0]["id"]}
    env.decide_all(rid, select)
    made = env.lib.review_build(rid, select, "로그인", env.store)
    env.lib.record_promotion(rid, made, as_="cycle", destination={"kind": "open_macro", "file": None}, created={})
    stored = ""
    for path in glob.glob(os.path.join(env.data, "computer_use", "**", "*"), recursive=True):
        if os.path.isfile(path):
            stored += open(path, encoding="utf-8", errors="replace").read()
    for secret in built.typed + [WIN["title"], "쇼핑몰 관리자에 로그인", "Click the username field"]:
        assert secret not in stored, secret


def test_모두_빼면_저장이_막히고_까닭이_보인다(env):
    rid, select = env.first(env.claude("e1", NOTE)[0])
    view = env.lib.review(rid, select)
    for s in view["steps"]:
        view = env.lib.review_decide(rid, select, s["id"], {"keep": "drop"})
    assert view["remaining"] == 0 and not view["ready"]
    assert "하나도 없습니다" in view["blocked_reason"]


def test_Codex_앱_표기가_전체_경로여도_실행_파일_이름으로_찾고_경로를_남기지_않는다(env, monkeypatch):
    # 실측: Codex 창 목록의 app은 'process:C:\...\python.exe'처럼 전체 경로다(실제 10/8 기록).
    path_app = r"process:C:\Users\someone\AppData\Local\Python\bin\python.exe"
    rid, select = env.first(env.codex("p1", NOTE, window={"id": 9, "app": path_app, "title": WIN["title"]})[0])
    view = env.lib.review(rid, select)
    assert view["calibration"]["app"] == "python.exe" and [w["app"] for w in view["windows"]] == ["python.exe"]
    seen = {}
    monkeypatch.setattr(rv, "measure_window", lambda t, p="": seen.setdefault("args", (t, p)) and {
        "scale": 1.0, "caption_px": 0, "border_px": 0, "measured": True, "process": "python.exe", "basis": "x"})
    env.lib.review_calibrate(rid, select, "python.exe")
    assert seen["args"] == (WIN["title"], "python.exe")
    env.decide_all(rid, select)
    made = env.lib.review_build(rid, select, "메모", env.store)
    binding = [c["window_binding"] for c in made["data"]["cycles"] if c.get("window_binding")][0]
    assert binding["process_name"] == "python.exe"
    assert "someone" not in json.dumps(env.lib.store.load_record(rid), ensure_ascii=False)


def test_만든_매크로의_실행_객체_이름에_AI_동작_설명이_없다(env):
    """AI가 기록에 남긴 동작 설명(action_summary·셀 제목)은 원본 기록의 글이다 - 이름은 단계 자신으로 짓는다."""
    (rid, out), _b = env.claude("nm1", NOTE)
    select = {"task_id": out["tasks"][0]["id"]}
    env.decide_all(rid, select)
    made = env.lib.review_build(rid, select, "메모 쓰기", env.store)
    saved = tc.save(made["conversion"], made["name"], env.store, preview_token=made["preview"]["preview_token"],
                    session_dir=os.path.join(env.root, "imports"))
    text = open(os.path.join(env.store.saves_dir, saved["id"]), encoding="utf-8").read()
    assert 'click "원래 좌표 클릭"' in text
    for desc in ("Click the text area", "Type the greeting", "Save the file"):
        assert desc not in text, desc
