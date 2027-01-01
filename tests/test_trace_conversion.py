# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 작업 기록(Trace IR) -> Ornel 매크로 변환이 **안전하게 고르는가** (Phase 3 시제품).

여기서 지키는 것:
  - 의미 있는 브라우저 대상은 그대로 browser 단계가 된다(좌표·OCR로 낮추지 않는다)
  - 근거가 기록 밖에 있으면(외부 보정, CSS, 비밀값) 검토 전에는 저장되지 않는다
  - 옮길 수 없는 행동은 좌표로 몰래 바뀌지 않는다
  - AI가 친 글자는 .ams·카탈로그·가져오기 기록 어디에도 남지 않는다
  - 같은 기록 + 같은 결정이면 언제나 같은 결과가 나온다
IR 표본은 Phase 1에서 실제 기록으로 만든 것과 같은 모양을 손으로 줄인 것이다(개인 경로 없음).
실제 화면 재실행 시험은 마우스를 움직이므로 여기 두지 않는다.
"""
import copy
import json
import os
import tempfile

from backend import trace_conversion as tc
from backend.agent_workflows import AgentWorkflowStore
from backend.simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler

CAL = {"scale": 1.25, "caption_px": 38, "border_px": 1, "basis": "시험용 보정"}


def _playwright():
    el_q = {"engine": "playwright-internal", "by": "label", "value": "검색어", "exact": False}
    return {
        "ir_version": "0.2-draft", "source": {"family": "playwright", "adapter": "t"},
        "frames": {"F1": {"kind": "page_viewport_css", "width": 1280, "height": 720,
                          "to_desktop": {"status": "unknown"}}},
        "events": [
            {"id": "E1", "seq": 1, "class": "control", "kind": "page.setup", "api": "newPage"},
            {"id": "E2", "seq": 2, "class": "control", "kind": "page.setup", "api": "setContent"},
            {"id": "E3", "seq": 3, "class": "observation", "kind": "dom_snapshot"},
            {"id": "E4", "seq": 4, "class": "action", "kind": "pointer.click", "button": "left", "count": 1,
             "target": {"element": el_q, "point": {"x": 136.9, "y": 22.4, "frame": "F1"}}},
            {"id": "E5", "seq": 5, "class": "action", "kind": "text.input", "mode": "replace_value",
             "text": {"value": "ab1", "length": 3}, "target": {"element": el_q}},
            {"id": "E6", "seq": 6, "class": "action", "kind": "pointer.click", "button": "left", "count": 1,
             "target": {"element": {"by": "role", "role": "button", "name": "찾기", "exact": False},
                        "point": {"x": 241, "y": 20, "frame": "F1"}}},
            {"id": "E7", "seq": 7, "class": "action", "kind": "pointer.click", "button": "left", "count": 1,
             "target": {"point": {"x": 30, "y": 30, "frame": "F1"}}},
        ],
        "intervals": [{"after": "E4", "before": "E5", "seconds": 0.1, "cause_hint": "script_gap",
                       "replayable_wait": False}],
    }


def _codex():
    win = {"title": "시험 창 (Codex)", "app": "process:C:\\Python\\python.exe", "id": 7}
    return {
        "ir_version": "0.2-draft", "source": {"family": "codex_cu", "adapter": "t"},
        "frames": {"F1": {"kind": "window_screenshot", "width": 306, "height": 191,
                          "to_desktop": {"status": "unknown"}, "window": win}},
        "events": [
            {"id": "E1", "seq": 1, "class": "observation", "kind": "screenshot", "frame": "F1"},
            {"id": "E2", "seq": 2, "class": "action", "kind": "pointer.click", "button": "left", "count": 1,
             "target": {"point": {"x": 122, "y": 81, "frame": "F1"}, "window": win},
             "description": "이름 입력란 클릭"},
            {"id": "E3", "seq": 3, "class": "action", "kind": "text.input", "mode": "insert_at_focus",
             "text": {"value": "ab1", "length": 3}, "target": {"focus": "current"},
             "description": "ab1 입력"},
            {"id": "E4", "seq": 4, "class": "action", "kind": "pointer.click", "button": "left", "count": 1,
             "target": {"point": {"x": 56, "y": 124, "frame": "F1"}, "window": win},
             "description": "확인 버튼 누르기"},
        ],
        "intervals": [{"after": "E2", "before": "E3", "seconds": 5.3, "cause_hint": "agent_latency",
                       "replayable_wait": False}],
    }


def _claude():
    return {
        "ir_version": "0.2-draft", "source": {"family": "claude_code_cu", "adapter": "t"},
        "frames": {"F1": {"kind": "display_screenshot", "width": 1456, "height": 819,
                          "to_desktop": {"status": "inferred", "scale_x": 1.3186813186813187,
                                         "scale_y": 1.3186813186813187, "offset_x": 0, "offset_y": 0}}},
        "events": [
            {"id": "E1", "seq": 1, "class": "control", "kind": "access.request"},
            {"id": "E2", "seq": 2, "class": "action", "kind": "pointer.click", "button": "left", "count": 1,
             "target": {"point": {"x": 370, "y": 301, "frame": "F1"}},
             "description": "Clicks the input field"},
            {"id": "E3", "seq": 3, "class": "action", "kind": "text.input", "mode": "insert_at_focus",
             "text": {"value": "ab1", "length": 3}, "target": {"focus": "current"},
             "description": "Types ab1 into the focused input field"},
        ],
        "intervals": [],
    }


PW_DECISIONS = {"E2": {"use": "goto", "url": "http://127.0.0.1:8765/search"},
                "E6": {"postcondition": {"browser_text": "검색 완료"}}, "E7": {"drop": True}}
CODEX_DECISIONS = {"E2": {"accept": True}, "E4": {"accept": True}, "E3": {"param": "이름"}}


def _store():
    root = tempfile.mkdtemp(prefix="ornel_trace_conv_")
    return AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets")), root


def _status(result):
    return {row["event"]: row["status"] for row in result["actions"]}


# ---------------------------------------------------------------- Playwright
def test_브라우저_의미_대상은_그대로_브라우저_단계가_된다():
    r = tc.convert(_playwright(), PW_DECISIONS)
    browser = [s for s in r["steps"] if s["do"] == "browser"]
    assert [(s["op"], s.get("by"), s.get("target")) for s in browser] == [
        ("goto", None, None), ("click", "label", "검색어"), ("fill", "label", "검색어"),
        ("click", "role", "찾기"), ("wait_for", "text", "검색 완료")]
    assert not [s for s in r["steps"] if s["do"] in ("click", "click_text", "click_image")], (
        "의미 대상이 좌표·OCR·이미지로 낮아졌습니다: %s" % r["steps"])
    assert r["quality"]["browser_semantic"] == 5 and r["ready"]


def test_페이지_좌표_클릭은_좌표로_몰래_바뀌지_않는다():
    r = tc.convert(_playwright(), {})
    assert _status(r)["E7"] == "unresolved" and _status(r)["E2"] == "unresolved"
    assert not r["ready"], "해결 불가 행동이 있는데 저장 준비가 됐다고 합니다"
    assert {b["event"] for b in r["blockers"]} == {"E2", "E7"}
    row = next(x for x in r["actions"] if x["event"] == "E7")
    assert row["outcome"] == "excluded" and row["fallback"]["target"]["point"] == {"x": 30, "y": 30, "frame": "F1"}


def test_CSS_대상은_검토가_필요하고_취약하다고_알린다():
    ir = _playwright()
    ir["events"][5]["target"]["element"] = {"by": "css", "value": "#go"}
    r = tc.convert(ir, {"E2": PW_DECISIONS["E2"], "E7": {"drop": True}})
    assert _status(r)["E6"] == "review" and not r["ready"]
    assert r["quality"]["fragile_selectors"] == [{"event": "E6", "by": "css", "target": "#go"}]
    accepted = tc.convert(ir, {"E2": PW_DECISIONS["E2"], "E7": {"drop": True}, "E6": {"accept": True}})
    assert accepted["ready"]


def test_부분_일치_locator는_정확_일치로_좁아진다고_알린다():
    r = tc.convert(_playwright(), PW_DECISIONS)
    assert any("부분 일치" in w for w in r["warnings"])


# ---------------------------------------------------------------- Codex(창 기준)
def test_외부_보정으로_추론한_창_기준_좌표는_검토_전에는_저장되지_않는다():
    r = tc.convert(_codex(), {}, window_calibration=CAL)
    assert _status(r) == {"E2": "review", "E3": "auto", "E4": "review"}
    assert not r["ready"]
    block = r["steps"][0]
    assert block["do"] == "in_window"
    assert block["window"] == {"title": "시험 창 (Codex)", "process": "python.exe"}
    # Phase 2 실측과 같은 값: 122*1.25-1, 81*1.25-38 / 56*1.25-1, 124*1.25-38
    assert [s.get("at") for s in block["steps"]] == [[152, 63], None, [69, 117]]
    assert all(s.get("relative") for s in block["steps"] if s["do"] == "click")


def test_창_좌표_근거가_없으면_해결_불가로_남는다():
    r = tc.convert(_codex(), {})
    assert _status(r)["E2"] == "unresolved" and _status(r)["E4"] == "unresolved"
    assert not [s for s in r["steps"] if s["do"] == "click"], "근거 없는 좌표가 매크로에 들어갔습니다"


def test_기록_안에_창_변환이_있으면_자동_확정한다():
    ir = _codex()
    ir["frames"]["F1"]["to_client"] = {"status": "known", "scale_x": 1.25, "scale_y": 1.25,
                                       "offset_x": -1, "offset_y": -38}
    r = tc.convert(ir, {})
    assert _status(r) == {"E2": "auto", "E3": "auto", "E4": "auto"} and r["ready"]


# ---------------------------------------------------------------- Claude(원래 좌표)
def test_더_나은_근거가_없으면_원래_좌표를_유지하고_한계를_알린다():
    r = tc.convert(_claude(), {})
    assert _status(r) == {"E1": "removed", "E2": "original", "E3": "auto"}
    # 이름은 단계 자신으로만 짓는다 - AI가 기록에 남긴 동작 설명은 실행 객체에 넣지 않는다
    assert r["steps"][0] == {"do": "click", "at": [488, 397], "name": "원래 좌표 클릭"}
    assert r["quality"]["absolute_coordinates"] == 1 and r["ready"]
    assert any("빗나갑니다" in w for w in r["warnings"])


# ---------------------------------------------------------------- 입력값
def test_입력한_글자는_어디에도_저장되지_않고_필수_입력이_된다():
    store, root = _store()
    r = tc.convert(_codex(), CODEX_DECISIONS, window_calibration=CAL)
    assert r["inputs"] == {"이름": {
        "type": "string", "required": True,
        "description": "AI 작업 기록에서 온 입력입니다. 원래 입력한 텍스트는 저장하지 않았습니다."}}
    assert r["parameters"][0]["used_by"] == ["E3"] and r["parameters"][0]["original_value_stored"] is False
    pv = tc.preview(r, "codex_t", store)
    saved = tc.save(r, "codex_t", store, preview_token=pv["preview_token"],
                    session_dir=os.path.join(root, "imports"))
    ams = open(os.path.join(store.saves_dir, saved["id"]), encoding="utf-8").read()
    catalog = open(store.catalog_path, encoding="utf-8").read()
    session = open(saved["import_session"], encoding="utf-8").read()
    for where, text in (("ams", ams), ("catalog", catalog), ("import_session", session)):
        assert "ab1" not in text, f"AI가 친 텍스트가 {where}에 남았습니다"
    assert "${이름}" in ams
    # 입력 이름 설명에 값이 섞인 AI 설명("ab1 입력")을 쓰지 않는다
    assert "'이름' 입력" in ams


def test_다른_칸에_넣은_입력은_하나로_합치지_않는다():
    ir = _codex()
    second = copy.deepcopy(ir["events"][2])
    second.update({"id": "E5", "seq": 5})
    ir["events"].append(second)
    r = tc.convert(ir, {"E2": {"accept": True}, "E4": {"accept": True}}, window_calibration=CAL)
    assert sorted(r["inputs"]) == ["입력값_1", "입력값_2"]


def test_같은_칸에_같은_글자는_한_입력을_쓴다():
    ir = _playwright()
    again = copy.deepcopy(ir["events"][4])
    again.update({"id": "E8", "seq": 8})
    ir["events"].append(again)
    r = tc.convert(ir, PW_DECISIONS)
    assert list(r["inputs"]) == ["검색어"]
    assert r["parameters"][0]["used_by"] == ["E5", "E8"]


def test_비밀번호_칸은_비밀값_참조가_되고_기본값을_받지_않는다():
    ir = _playwright()
    ir["events"][4]["target"]["element"] = {"by": "label", "value": "비밀번호", "exact": True}
    r = tc.convert(ir, PW_DECISIONS)
    fill = next(s for s in r["steps"] if s.get("op") == "fill")
    assert fill["value"] == "${비밀:비밀번호}"
    assert "비밀번호" not in r["inputs"] and r["quality"]["required_credentials"] == ["비밀번호"]
    assert _status(r)["E5"] == "review" and not r["ready"], "자격 증명 등록 확인 없이 저장 준비가 됐습니다"
    for bad, code in (({"param_default": "x"}, "secret_default"), ({"secret": False}, "secret_downgrade")):
        try:
            tc.convert(ir, {**PW_DECISIONS, "E5": bad})
        except tc.TraceConversionError as exc:
            assert exc.code == code
        else:
            raise AssertionError(f"{bad}를 받아들였습니다")


def test_사용자가_승인한_기본값만_카탈로그에_들어간다():
    r = tc.convert(_claude(), {"E3": {"param": "메모", "param_default": "안녕"}})
    assert r["inputs"]["메모"]["default"] == "안녕" and r["inputs"]["메모"]["required"] is False
    assert r["parameters"][0]["default_approved"] is True


# ---------------------------------------------------------------- 대기
def test_시간_간격은_대기로_바꾸지_않는다():
    r = tc.convert(_codex(), CODEX_DECISIONS, window_calibration=CAL)
    flat = [s for s in r["steps"][0]["steps"]]
    assert not [s for s in flat if s["do"] == "wait"]
    assert r["quality"]["removed_time_gaps"] == {"count": 1, "seconds": 5.3, "by_cause": {"agent_latency": 1}}
    try:
        tc.convert(_codex(), {**CODEX_DECISIONS, "gap:E2": {"approve_wait": True}}, window_calibration=CAL)
    except tc.TraceConversionError as exc:
        assert exc.code == "gap_not_replayable"
    else:
        raise AssertionError("AI 생각 시간을 대기로 변경하는 승인을 받아들였습니다")


def test_승인한_알_수_없는_쉼과_명시적_대기는_대기가_된다():
    ir = _claude()
    ir["intervals"] = [{"after": "E2", "before": "E3", "seconds": 2.5, "cause_hint": "unknown_idle"}]
    ir["events"].append({"id": "E4", "seq": 4, "class": "action", "kind": "wait.explicit", "seconds": 1})
    r = tc.convert(ir, {"gap:E2": {"approve_wait": True}})
    assert [s["do"] for s in r["steps"]] == ["click", "wait", "type", "wait"]
    assert [s.get("seconds") for s in r["steps"] if s["do"] == "wait"] == [2.5, 1]


# ---------------------------------------------------------------- 검토 결정
def test_검증하지_않은_이미지는_받지_않는다():
    for decision in ({"use": "image", "image": "a.png"}, {"use": "image", "verified_on_screen": True}):
        try:
            tc.convert(_playwright(), {**PW_DECISIONS, "E7": decision})
        except tc.TraceConversionError as exc:
            assert exc.code == "unverified_image"
        else:
            raise AssertionError("검증 안 된 이미지 대상을 받아들였습니다")
    ok = tc.convert(_playwright(), {**PW_DECISIONS, "E7": {"use": "image", "image": "a.png",
                                                         "verified_on_screen": True}})
    assert ok["steps"][-1]["do"] == "click_image"


def test_기록에_없는_사건에_대한_결정은_거절한다():
    try:
        tc.convert(_claude(), {"E99": {"drop": True}})
    except tc.TraceConversionError as exc:
        assert exc.code == "unknown_decision"
    else:
        raise AssertionError


def test_스크롤은_클릭과_같은_좌표_규칙이고_좌표_없는_드래그와_모르는_동작은_해결_불가():
    # 4.3: 엔진의 스크롤·드래그를 간단 단계로 열었다. 좌표 규칙은 클릭과 같다(여기선 원래 화면 좌표).
    ir = _claude()
    ir["events"] += [
        {"id": "E4", "seq": 4, "class": "action", "kind": "pointer.scroll", "direction": "down", "amount": 1,
         "target": {"point": {"x": 1, "y": 1, "frame": "F1"}}},
        {"id": "E5", "seq": 5, "class": "action", "kind": "pointer.drag"},
        {"id": "E6", "seq": 6, "class": "action", "kind": "claude.zoom"},
        {"id": "E7", "seq": 7, "class": "action", "kind": "pointer.scroll", "direction": "left",
         "target": {"point": {"x": 1, "y": 1, "frame": "F1"}}},
    ]
    r = tc.convert(ir, {})
    assert [_status(r)[k] for k in ("E4", "E5", "E6", "E7")] == ["original", "unresolved", "unresolved", "unresolved"]
    assert r["quality"]["unresolved_pending"] == 3
    scroll = [s for s in r["steps"] if s.get("do") == "scroll"]
    assert scroll and scroll[0]["direction"] == "down" and scroll[0]["amount"] == 1


# ---------------------------------------------------------------- 저장·결정성
def test_검토가_끝나지_않으면_저장하지_않는다():
    store, root = _store()
    r = tc.convert(_codex(), {}, window_calibration=CAL)
    pv = tc.preview(r, "x", store)
    try:
        tc.save(r, "x", store, preview_token=pv["preview_token"], session_dir=root)
    except tc.TraceConversionError as exc:
        assert exc.code == "review_required"
    else:
        raise AssertionError("검토 전 변환이 저장됐습니다")
    assert not os.path.exists(os.path.join(store.saves_dir, "x.ams"))


def test_같은_기록과_결정이면_같은_결과와_같은_글이_나온다():
    store, _ = _store()
    for ir, decisions in ((_playwright(), PW_DECISIONS), (_codex(), CODEX_DECISIONS), (_claude(), {})):
        a = tc.convert(ir, decisions, window_calibration=CAL)
        b = tc.convert(copy.deepcopy(ir), copy.deepcopy(decisions), window_calibration=dict(CAL))
        assert json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)
        assert tc.preview(a, "d", store)["script"] == tc.preview(b, "d", store)["script"]


def test_변환은_어느_AI의_기록인지로_갈라지지_않는다():
    a = tc.convert(_claude(), {})
    other = _claude()
    other["source"] = {"family": "something_else", "adapter": "t"}
    b = tc.convert(other, {})
    assert a["steps"] == b["steps"] and a["actions"] == b["actions"]


def test_근거와_출처는_ams가_아니라_가져오기_기록에만_있다():
    store, root = _store()
    r = tc.convert(_playwright(), PW_DECISIONS)
    pv = tc.preview(r, "pw_t", store)
    saved = tc.save(r, "pw_t", store, preview_token=pv["preview_token"], session_dir=os.path.join(root, "imp"))
    ams = open(os.path.join(store.saves_dir, saved["id"]), encoding="utf-8").read()
    for word in ("ir_digest", "playwright-internal", "E7", "fallback", "unresolved"):
        assert word not in ams, f"Trace 근거({word})가 .ams에 들어갔습니다"
    session = json.load(open(saved["import_session"], encoding="utf-8"))
    assert session["ir_digest"] == r["ir_digest"]
    assert {a["event"]: a["status"] for a in session["actions"]}["E7"] == "unresolved"
    assert store.get_source(saved["id"])["outline"], "저장한 .ams를 다시 읽지 못했습니다"


# ---------------------------------------------------------------- 간단 단계 확장(in_window)
def _compile(steps):
    return SimpleWorkflowCompiler(tempfile.mkdtemp()).compile("t", steps)


def test_in_window는_기존_창_바인딩과_창_기준_좌표로_번역된다():
    import script_format
    c = _compile([{"do": "in_window", "window": {"title": "메모장", "process": "notepad.exe"},
                   "steps": [{"do": "click", "at": [40, 60], "relative": True}, {"do": "key", "key": "enter"}]}])
    data = script_format.parse_script(script_format.generate_script(c["data"], include_preserve=False))
    wb = data["cycles"][0]["window_binding"]
    assert (wb["enabled"], wb["title_pattern"], wb["process_name"], wb["align_enabled"]) == (
        True, "메모장", "notepad.exe", False)
    click = next(a for a in data["actions"].values() if a["type"] == "single")
    assert click["coord_space"] == "relative" and click["coords"] == [[40, 60]]
    assert c["quality"]["window_relative_steps"] == 1 and c["quality"]["fixed_coordinate_steps"] == 0


def test_창_기준_클릭은_in_window_밖에서_쓸_수_없다():
    for steps in ([{"do": "click", "at": [1, 2], "relative": True}],
                  [{"do": "repeat", "count": 2, "steps": [{"do": "click", "at": [1, 2], "relative": True}]}],
                  [{"do": "in_window", "window": {"title": "a"},
                    "steps": [{"do": "in_window", "window": {"title": "b"}, "steps": [{"do": "key", "key": "a"}]}]}],
                  [{"do": "in_window", "window": {"title": " "}, "steps": [{"do": "key", "key": "a"}]}],
                  [{"do": "in_window", "window": {"title": "a", "align": [0, 0]}, "steps": [{"do": "key", "key": "a"}]}]):
        try:
            _compile(steps)
        except SimpleWorkflowCompileError:
            continue
        raise AssertionError("잘못된 창 단계를 받아들였습니다: %s" % steps)


def test_엔진은_창_원점을_더해_누른다():
    """새 좌표 체계가 아니라 엔진의 기존 계산(_resolve_action_coords)을 그대로 탄다."""
    from macro_core import MacroEngine
    c = _compile([{"do": "in_window", "window": {"title": "메모장"},
                   "steps": [{"do": "click", "at": [40, 60], "relative": True}]}])
    action = next(iter(c["data"]["actions"].values()))
    engine = MacroEngine(update_status_callback=lambda m: None)
    engine._current_bound_window_rect = (500, 300, 900, 700)
    assert engine._resolve_action_coords(action) == [(540, 360)]
