# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Codex가 스스로 만든 줄임 함수로 한 조작(0.179, GPT-6.3 Astra) 회귀 시험(2026-12-24 절감 효과 예비 측정에서 나온 결함).

계산기 키 8번이 1번으로, 양식 입력이 0번으로 가져와졌고 경고도 없었다. 아래 코드 모양은 실제 기록에서 왔다.
약속: 화면을 바꾼 부름은 풀리거나, 풀지 못한 조작(sky.helper·sky.repeat → 변환 불가)으로 남는다. 조용히 빠지지 않는다."""
import json

import pytest

import ui_elements
from backend import trace_conversion as tc
from backend.computer_use import bridge, codex_js
from backend.computer_use.ir.codex import CodexAdapter
from backend.computer_use.ir.model import TraceIR

T0 = 1_790_000_000.0
HIT = ("globalThis.hitCalc=async key=>{const win=state.window;globalThis.state=null;await sky.press_key({window:win,key});"
       "globalThis.state=await sky.get_window_state({window:win})};await hitCalc('3')")
ACT = ("globalThis.observe=async(shot=true)=>{globalThis.state=await sky.get_window_state({window:win,include_screenshot:shot,"
       "include_text:true})};globalThis.act=async(method,args,shot=false)=>{const s=state;globalThis.state=null;"
       "await sky[method]({window:s.window,...args});await observe(shot)};"
       "globalThis.fillField=(element_index,value,shot)=>act('set_value',{element_index,value},shot);await fillField(2,\"김하늘\")")
POLY = ("var doit=async(v,re,ms=350)=>{let window=st.window,p={window,screenshotId:st.screenshots?.[0]?.id};"
        "if(typeof v==\"string\")await sky.press_key({window,key:v});else if(typeof v==\"number\")await sky.click({window,element_index:v});"
        "else if(v.length===4)await sky.drag({...p,from_x:v[0],from_y:v[1],to_x:v[2],to_y:v[3]});"
        "else await sky.click({...p,x:v[0],y:v[1]});await delay(ms)};")


def _acts(*cells):
    """셀마다 화면을 바꾼 호출의 (이름, 글자로 읽은 인자)."""
    reader = codex_js.CellReader(keep_targets=True)
    return [[(c["method"], {k: v["literal"] for k, v in c["args"].items() if "literal" in v})
             for c in reader.read(cell) if codex_js.kind_of(c)[0] == "action"] for cell in cells]


def _adapter():
    return CodexAdapter(TraceIR("r", "codex", "s"), {"session_id": "s"})


def _run(adapter, native, code, *texts, error=False):
    evs = adapter._cell(native, code, "셀", T0, ["p", 0, 1])
    adapter._cell_result(evs, {"result": {"isError": error, "content": [{"type": "text", "text": t} for t in texts or ("ok",)]}},
                         T0 + 1, "p", 0, 1)
    return evs


def _convert(events):
    return tc.convert(bridge.to_conversion_ir([{"id": "s", "role": "act", "events": events}], provider="codex"))


# ------------------------------------------------------------------ 풀기
def test_다음_셀에서_부른_줄임_함수도_읽는다():
    assert _acts(HIT, "await hitCalc('8')", "await globalThis.hitCalc('Enter')") == [
        [("press_key", {"key": "3"})], [("press_key", {"key": "8"})], [("press_key", {"key": "Enter"})]]


def test_만들기만_하고_부르지_않으면_한_일이_아니다():
    assert _acts("globalThis.tap=async k=>{await sky.press_key({key:k})};") == [[]]


def test_함수가_함수를_부르고_메서드_이름을_넘겨도_푼다():
    first, second = _acts(ACT, 'globalThis.point=(x,y)=>act("click",{x,y,click_count:1},true);await point(375,99)')
    assert first == [("set_value", {"element_index": 2, "value": "김하늘"})]
    assert second == [("click", {"x": 375, "y": 99, "click_count": 1})]


def test_넘긴_값에_따라_갈리는_함수():
    assert _acts(POLY, "await doit('a');await doit(7);await doit([1,2]);await doit([1,2,3,4])")[1] == [
        ("press_key", {"key": "a"}), ("click", {"element_index": 7}), ("click", {"x": 1, "y": 2}),
        ("drag", {"from_x": 1, "from_y": 2, "to_x": 3, "to_y": 4})]
    ternary = "var act=async(x,y)=>{await(typeof x==='string'?sky.press_key({key:x}):sky.click({x,y}))};await act('Ctrl+n');await act(3,4)"
    assert _acts(ternary) == [[("press_key", {"key": "Ctrl+n"}), ("click", {"x": 3, "y": 4})]]


def test_글자_그대로의_되풀이는_횟수대로():
    assert _acts("for(const k of ['a','b']) await sky.press_key({key:k}); for(let i=0;i<3;i++) await sky.press_key({key:'Tab'})") == [
        [("press_key", {"key": k}) for k in ("a", "b", "Tab", "Tab", "Tab")]]


def test_다시_만든_함수는_새것을_쓴다():
    assert _acts("var t=k=>sky.press_key({key:k});", "var t=k=>sky.click({x:k,y:1});", "await t(5)")[2] == [("click", {"x": 5, "y": 1})]


# ------------------------------------------------------------------ 못 풀면 알린다
@pytest.mark.parametrize("code", [
    "const keys=await read(); for(const k of keys) await sky.press_key({key:k})",
    "const t=k=>sky.press_key({key:k}); (await read()).forEach(k=>t(k))",
    "const t=k=>sky.press_key({key:k}); keys.forEach(t)",
    "const t=async m=>{if(m===mode) await sky.press_key({key:'a'})}; await t(what)",
    "const t=async m=>{m&&await sky.press_key({key:'a'})}; await t(what)",
    "const t=async n=>{await sky.press_key({key:'a'}); await t(n)}; await t(1)",
    "await sky[what]({x:1,y:2})",
    "await sky.click({x:1,y:2,...opts})",
    "class U{async t(){await sky.click({x:1,y:2})}}; const u=new U(); await u.t()",
])
def test_모르는_조작은_빠지지_않고_변환_불가로_남는다(code):
    adapter = _adapter()
    adapter.cur_window = {"title": "계산기", "app": "calc.exe"}
    evs = [e for e in _run(adapter, "c1", code) if e["cls"] == "action"]
    unknown = [e for e in evs if e["kind"] in ("sky.helper", "sky.repeat")]
    assert unknown
    result = _convert(evs)
    assert not result["ready"]
    for e in unknown:
        row = next(r for r in result["actions"] if r["event"] == e["native_id"])
        assert row["status"] == tc.UNRESOLVED and "AI가" in row["reason"]


def test_화면과_무관한_되부름은_화면_조작이_아니다():
    assert _acts("async function list(d){for(const i of await fs.readdir(d)){if(i.dir)await list(d+i);else w(i)}} await list('a')") == [[]]


def test_누른_횟수를_변수로_넘기면_한_번이라고_짐작하지_않는다():
    adapter = _adapter()
    click = next(e for e in _run(adapter, "c1", "await sky.click({x:1,y:2,click_count:n})") if e["kind"] == "pointer.click")
    assert click["modifiers"] == "?"


# ------------------------------------------------------------------ 저장하는 상태
def test_커서에_남는_것은_이름과_동작_종류뿐이다():
    reader = codex_js.CellReader(keep_targets=False)
    reader.read(ACT)
    reader.read("var secret=async()=>{await sky.set_value({element_index:1,value:'비밀번호1234'})}; await secret()")
    saved = json.dumps(reader.state, ensure_ascii=False)
    assert "비밀번호1234" not in saved and "김하늘" not in saved
    # 이어 읽을 때(몸통이 없다)도 화면 조작이 있었다는 것은 안다
    again = codex_js.CellReader(json.loads(saved), keep_targets=False)
    assert [codex_js.kind_of(c)[1] for c in again.read("await secret()")] == ["text.input"]


def test_끝없이_부푸는_코드에서_멈춘다():
    code = "var a0=()=>sky.press_key({key:'a'});" + "".join(f"var a{k}=()=>{{a{k-1}();a{k-1}();a{k-1}();a{k-1}()}};" for k in range(1, 9))
    calls = codex_js.CellReader().read(code + "a8()")
    assert any(c["method"] == "helper" for c in calls) and len(calls) < 40_000


# ------------------------------------------------------------------ 창과 요소
LIST = '[{"displayName":"계산기","id":"X!App","isRunning":true,"windows":[{"app":"Microsoft.WindowsCalculator_8wekyb3d8bbwe!App","id":29,"title":"계산기"}]}]'


def test_목록을_하나로_좁혀_고른_창에_묶는다():
    adapter = _adapter()
    _run(adapter, "c1", "globalThis.apps=await sky.list_apps();nodeRepl.write(JSON.stringify(apps.filter(f)))", LIST)
    _run(adapter, "c2", "globalThis.w=await sky.get_window({id:wins[0].id,app:wins[0].app});await sky.activate_window({window:w})")
    result = _convert([e for e in _run(adapter, "c3", HIT) if e["cls"] == "action"])
    assert result["ready"] and result["steps"][0]["window"]["title"] == "계산기"


def test_창이_여럿_보였으면_고르지_않는다():
    adapter = _adapter()
    two = '[{"app":"a.exe","id":1,"title":"하나"},{"app":"a.exe","id":2,"title":"둘"}]'
    _run(adapter, "c1", "nodeRepl.write(JSON.stringify(await sky.list_apps()))", two)
    evs = _run(adapter, "c2", "globalThis.w=await sky.get_window({id:pick.id});await sky.press_key({window:w,key:'a'})")
    assert not any(e.get("window") for e in evs)


def test_창_상태의_첫_줄로_창을_알고_잘린_제목은_이어_쓴다():
    adapter = _adapter()
    adapter.window_info[7] = {"title": "Minecraft World Manager Alpha", "app": "A.exe"}
    see = "globalThis.s=await sky.get_window_state({window:w,include_text:true});nodeRepl.write(s.accessibility.tree)"
    _run(adapter, "c1", see, 'Window: "Minecraft World Manager A...", App: A.exe.\n\t0 window (창) M')
    assert adapter.cur_window["title"] == "Minecraft World Manager Alpha"
    _run(adapter, "c2", see, 'Window: "시험용 입력 창", App: Bench.exe.\n\t0 window (창) 시험용 입력 창')
    assert adapter.cur_window == {"title": "시험용 입력 창", "app": "Bench.exe"}


def test_실행_파일_경로는_이름만_남는다():
    adapter = _adapter()
    _run(adapter, "c1", "nodeRepl.write(JSON.stringify(await sky.list_apps()))",
         json.dumps([{"app": "process:C:\\Users\\me\\Bench.exe", "id": 3, "title": "입력 창"}]))
    assert adapter.window_info[3]["app"] == "Bench.exe" and "Users" not in repr(adapter.windows)


def test_지난_그림의_첫째는_앱_창이다():
    adapter = _adapter()
    adapter.shots, adapter.main_shot, adapter.frame = {"screenshot-0": (418, 370), "screenshot-1": (264, 82)}, "screenshot-0", (264, 82)
    evs = _run(adapter, "c1", "await sky.click({x:151,y:145,screenshotId:state.screenshots[0].id})")
    assert (evs[0]["point"]["fw"], evs[0]["point"]["fh"]) == (418, 370) and "other_shot" not in evs[0]
    popup = _run(adapter, "c2", "await sky.click({x:9,y:9,screenshotId:state.screenshots[1].id})")
    assert popup[0]["other_shot"]


def test_종류를_두_언어로_적은_줄():
    table = ui_elements.parse_codex_tree(
        'Window: "입력", App: B.exe.\n\t2 text field (편집) (settable, string) 이름 Value: 김하늘 ID: 이름\n'
        "\t6 button (단추) (disabled) 최대화\n\t41 list (LIST) 부서\n\t15 button (단추) (주)회사 ID: save")
    assert (table[2]["role"], table[2]["name"], table[2]["id"]) == ("편집", "이름", "이름") and "김하늘" not in repr(table)
    assert (table[6]["role"], table[6]["states"], table[6]["name"]) == ("단추", ["disabled"], "최대화")
    assert (table[41]["role"], table[15]["name"]) == ("LIST", "(주)회사")
    assert ui_elements.parse_codex_tree("\t3 단추 (주)회사")[3]["name"] == "(주)회사"      # 옛 꼴은 그대로


@pytest.mark.parametrize("key, want", [("Numpad_Multiply", "*"), ("Numpad_7", "7"), ("Numpad_Enter", "enter"), ("ctrl+Numpad_0", "ctrl+0")])
def test_숫자판_키(key, want):
    assert bridge.chord(key) == want


def test_창_앞으로_가져오기는_창_단계가_대신한다():
    adapter = _adapter()
    adapter.cur_window = {"title": "계산기", "app": "calc.exe"}
    result = _convert([e for e in _run(adapter, "c1", "await sky.activate_window({window:w});await sky.press_key({window:w,key:'1'})")])
    assert result["ready"] and [s["do"] for s in result["steps"][0]["steps"]] == ["key"]
