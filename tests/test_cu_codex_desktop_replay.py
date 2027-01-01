# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Codex 0.166 데스크톱 기록 → Ornel 재생 회귀 시험(2026-11-01 실사용 시험에서 나온 결함).

Codex가 계산기·메모장을 조작한 실제 기록을 Ornel로 재생해 보니 아래가 모두 틀렸다.
  - cua.getApp으로 받은 앱 변수의 조작을 브라우저 탭 조작으로 읽어 대부분 '변환 불가'가 됐다
  - 묶음 중간에서 멈춘 셀의 앞쪽 키(실제로 눌린 것)까지 실패로 쳐서 재생에서 빠졌다
  - 창을 지정해 보낸 키·글자를 창에 묶지 않아, 재생 때 그 순간 앞에 있는 창으로 갔다
  - 창 제목에 문서 이름이 그대로 남아 다음 재생에서 창을 못 찾았고 파일 이름이 매크로에 남았다
  - 대화 상자를 여는 조합키 뒤에 기다림이 없어 다음 키가 창이 뜨기 전에 나갔다
  - 뺀 입력 단계의 입력 선언이 남아 저장이 500 오류로 끝났다
"""
import pytest

from backend import trace_conversion as tc
from backend.computer_use import bridge, codex_js
from backend.computer_use.ir.codex import CodexAdapter, _ran_before_failure
from backend.computer_use.ir.model import TraceIR
from backend.simple_workflows import SimpleWorkflowCompiler

T0 = 1_790_000_000.0
CALC = {"title": "계산기", "app": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"}
NOTE = {"title": "제목 없음 - 메모장", "app": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"}


def _reader(*cells):
    reader = codex_js.CellReader(keep_targets=True)
    return [reader.read(code) for code in cells], reader


def _adapter():
    return CodexAdapter(TraceIR("r", "codex", "s"), {"session_id": "s"})


def _run_cell(adapter, native, code, content=None, error=False):
    evs = adapter._cell(native, code, "셀", T0, ["p", 0, 1])
    adapter._cell_result(evs, {"result": {"isError": error, "content": content or [{"type": "text", "text": "ok"}]}},
                         T0 + 1, "p", 0, 1)
    return evs


def _key(native, chord, call, window=None):
    ev = {"native_id": native, "kind": "key.press", "cls": "action", "keys": chord, "call": call}
    if window:
        ev["window"] = window
    return ev


def _convert(events):
    return tc.convert(bridge.to_conversion_ir([{"id": "s", "role": "act", "events": events}], provider="codex"))


# ------------------------------------------------------------------ 읽기
def test_앱_변수의_조작은_탭이_아니라_데스크톱이다():
    (first, second), reader = _reader("let calc = await cua.getApp({windowId:77}); await calc.pressKey('1');",
                                      "await calc.pressKey('Return'); await calc.getAXStateAndScreenshot();")
    assert [(c["family"], c["method"]) for c in first] == [("sky", "get_window"), ("sky", "press_key")]
    assert [(c["family"], c["method"]) for c in second] == [("sky", "press_key"), ("sky", "get_ax_state")]
    assert "calc" in reader.state["apps"] and "calc" not in reader.state["tabs"]
    assert codex_js.lit(first[1]["args"], "window") == 77 and codex_js.lit(second[0]["args"], "window") == 77


def test_클릭의_좌표_목록과_두번_클릭():
    (cells,), _ = _reader("let n = await cua.getApp({windowId:5}); await n.click([62,171],{screenshotId:'screenshot-1'});"
                          " await n.click([9,8],{clickCount:2});")
    one, two = cells[1], cells[2]
    assert (codex_js.lit(one["args"], "x"), codex_js.lit(one["args"], "y")) == (62, 171)
    assert codex_js.lit(one["args"], "screenshotId") == "screenshot-1"
    assert two["method"] == "double_click"


def test_창_목록과_앱_실행도_데스크톱이다():
    (cells,), _ = _reader("await cua.computer.launch_app({app:'calc'}); await cua.listWindows(); await cua.listApps();")
    assert [(c["family"], c["method"]) for c in cells] == [
        ("sky", "launch_app"), ("sky", "list_windows"), ("sky", "list_apps")]
    assert [codex_js.kind_of(c)[1] for c in cells] == ["app.open", "window_list", "app_list"]


def test_탭은_그대로_탭이다():
    (cells,), _ = _reader('const t = await cua.getTab(); await t.pressKey("a");')
    assert cells[-1]["family"] == "tab"


def test_붙여넣기는_글자_입력이고_값을_읽는다():
    adapter = _adapter()
    evs = _run_cell(adapter, "c1", "let n = await cua.getApp({windowId:5}); await n.paste('짝수');")
    typed = next(e for e in evs if e["kind"] == "text.input")
    assert typed["text"] == "짝수" and typed["surface"] == "desktop" and "page" not in typed


# ------------------------------------------------------------------ 실패한 셀
def test_없는_키에서_멈춘_셀은_그_앞_키가_성공이다():
    adapter = _adapter()
    code = ("let c = await cua.getApp({windowId:7}); await c.pressKey('1'); await c.pressKey('asterisk');"
            " await c.pressKey('5');")
    evs = _run_cell(adapter, "c1", code, [{"type": "text", "text": "unsupported key: asterisk"}], error=True)
    keys = {e["keys"]: e["outcome"] for e in evs if e["kind"] == "key.press"}
    assert keys == {"1": "ok", "asterisk": "error", "5": "error"}


def test_어디서_멈췄는지_모르면_전부_실패로_둔다():
    evs = [{"kind": "key.press", "keys": "1"}]
    assert _ran_before_failure(evs, [{"type": "text", "text": "computer-use request timed out"}]) == 0


# ------------------------------------------------------------------ 대화 상자 그림 좌표
def test_대화_상자_그림_위의_좌표는_창_기준으로_옮기지_않는다():
    adapter = _adapter()
    adapter.window_info[5] = {"title": "제목 없음 - 메모장", "app": NOTE["app"]}
    adapter.shots, adapter.main_shot = {"screenshot-0": (800, 600), "screenshot-1": (700, 500)}, "screenshot-0"
    evs = _run_cell(adapter, "c1", "let n = await cua.getApp({windowId:5}); await n.click([62,171],{screenshotId:'screenshot-1'});")
    click = next(e for e in evs if e["kind"] == "pointer.click")
    assert click["other_shot"] and (click["point"]["fw"], click["point"]["fh"]) == (700, 500)
    result = tc.convert(bridge.to_conversion_ir([{"id": "s", "role": "act", "events": [click]}], provider="codex"))
    row = next(r for r in result["actions"] if r["event"] == click["native_id"])
    assert row["status"] == tc.UNRESOLVED and "대화 상자" in row["reason"]


def test_같은_그림_번호의_좌표는_그대로_창_기준_후보다():
    adapter = _adapter()
    adapter.window_info[5] = {"title": "메모장", "app": NOTE["app"]}
    adapter.shots, adapter.main_shot = {"screenshot-0": (800, 600)}, "screenshot-0"
    evs = _run_cell(adapter, "c1", "let n = await cua.getApp({windowId:5}); await n.click([62,171],{screenshotId:'screenshot-0'});")
    click = next(e for e in evs if e["kind"] == "pointer.click")
    assert "other_shot" not in click and click["point"]["fw"] == 800


# ------------------------------------------------------------------ 창 묶기
def test_창을_지정한_키는_그_창에_묶인다():
    result = _convert([_key("k1", "1", "c1", CALC)])
    block = result["steps"][0]
    assert block["do"] == "in_window" and block["window"]["title"] == "계산기"
    assert block["steps"][0]["key"] == "1"


def test_창을_지정한_글자도_그_창에_묶인다():
    ev = {"native_id": "t1", "kind": "text.input", "cls": "action", "text": "값", "call": "c1", "window": NOTE}
    block = _convert([ev])["steps"][0]
    assert block["do"] == "in_window" and block["steps"][0]["do"] == "type"


def test_창이_없는_키는_예전처럼_앞_창에_간다():
    assert _convert([_key("k1", "enter", "c1")])["steps"][0]["do"] == "key"


@pytest.mark.parametrize("raw, want", [("제목 없음 - 메모장", "메모장"), ("비밀키.txt - 메모장", "메모장"),
                                       ("계산기", "계산기"), ("a - b - 앱이름", "앱이름"), ("문서 - x", "문서 - x")])
def test_창_제목에서_문서_이름은_뺀다(raw, want):
    assert bridge.program_title(raw) == want


def test_고친_제목은_그대로_쓴다():
    ir = bridge.to_conversion_ir([{"id": "s", "role": "act", "events": [_key("k", "1", "c", NOTE)]}], provider="codex",
                                 window_titles={NOTE["app"]: "제목 없음 - 메모장"})
    assert ir["events"][0]["target"]["window"]["title"] == "제목 없음 - 메모장"


def test_문서_이름이_매크로에_남지_않는다():
    win = {"title": "*비밀표식.txt - 메모장", "app": NOTE["app"]}
    result = _convert([_key("k1", "a", "c1", win)])
    assert "비밀표식" not in str(result["steps"])


# ------------------------------------------------------------------ 키 이름
@pytest.mark.parametrize("raw, want", [("KP_Multiply", "*"), ("multiply", "*"), ("KP_Divide", "/"), ("Return", "enter")])
def test_기록의_키_이름을_PC가_아는_이름으로(raw, want):
    assert bridge.chord(raw) == want


def test_모르는_키_이름은_저장_전에_막는다():
    row = _convert([_key("k1", "없는키이름", "c1", CALC)])["actions"][0]
    assert row["status"] == tc.UNRESOLVED and "없는키이름" in row["reason"]


# ------------------------------------------------------------------ 조합키 뒤 기다림
def _flat(result):
    out = []
    for step in result["steps"]:
        out.extend(step["steps"] if step.get("do") == "in_window" else [step])
    return out


def test_호출을_끝낸_조합키_뒤에는_기다린다():
    steps = _flat(_convert([_key("k1", "ctrl+shift+s", "c1", NOTE), _key("k2", "ctrl+a", "c2", NOTE)]))
    assert [s["do"] for s in steps] == ["key", "wait", "key"]
    assert steps[1]["seconds"] == tc.CHORD_SETTLE_SECONDS


def test_같은_호출_안의_조합키와_보통_키는_기다리지_않는다():
    same = _flat(_convert([_key("k1", "ctrl+a", "c1", NOTE), _key("k2", "ctrl+c", "c1", NOTE)]))
    plain = _flat(_convert([_key("k1", "5", "c1", CALC), _key("k2", "6", "c2", CALC)]))
    assert [s["do"] for s in same] == ["key", "key"] and [s["do"] for s in plain] == ["key", "key"]


def test_뺀_조합키_뒤에는_기다리지_않는다():
    events = [_key("k1", "ctrl+s", "c1", NOTE), _key("k2", "a", "c2", NOTE)]
    ir = bridge.to_conversion_ir([{"id": "s", "role": "act", "events": events}], provider="codex")
    steps = _flat(tc.convert(ir, decisions={"k1": {"drop": True}}))
    assert [s.get("key") for s in steps] == ["a"]


# ------------------------------------------------------------------ 뺀 입력
def test_뺀_입력의_입력_선언은_남지_않고_매크로가_만들어진다(tmp_path):
    events = [{"native_id": "t1", "kind": "text.input", "cls": "action", "text": "버릴값", "call": "c1", "window": NOTE},
              {"native_id": "t2", "kind": "text.input", "cls": "action", "text": "남길값", "call": "c2", "window": NOTE}]
    ir = bridge.to_conversion_ir([{"id": "s", "role": "act", "events": events}], provider="codex")
    result = tc.convert(ir, decisions={"t1": {"drop": True}})
    assert len(result["inputs"]) == 1
    only = next(iter(result["inputs"]))
    assert "${" + only + "}" in str(result["steps"])
    SimpleWorkflowCompiler(str(tmp_path)).compile("시험", result["steps"], inputs=result["inputs"], metadata={})


def test_만들_수_없는_매크로는_서버_오류가_아니라_안내로_돌아온다():
    from backend import server
    from backend.simple_workflows import SimpleWorkflowCompileError

    def boom():
        raise SimpleWorkflowCompileError([{"path": "inputs.x", "message": "사용하지 않는 입력입니다"}])
    out = server._cu_call(boom)
    assert out["status"] == "error" and out["code"] == "compile_failed" and "사용하지 않는 입력" in out["message"]
