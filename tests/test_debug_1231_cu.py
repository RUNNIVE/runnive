# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI Computer Use 기록 → 매크로: 못 읽은 것은 알리고, AI가 한 것과 다른 동작을 만들지 않는다(2026-12-31 점검).

가짜 기록만 쓴다. 마지막 시험은 무작위 줄임 함수를 node로 실제로 돌려(sky는 가짜) 불린 순서와 읽은 결과를 맞댄다."""
import base64
import io
import json
import random
import shutil
import subprocess

import pytest

import script_format
from backend import trace_conversion as tc
from backend.computer_use import bridge, codex_js, labels
from backend.computer_use.ir.codex import CodexAdapter
from backend.computer_use.ir.model import TraceIR
from backend.computer_use.library import CULibrary
from backend.computer_use.scanner import record_id_for
from tests import cu_fixtures as fx

CAL = {"scale": 1.0, "border_px": 0, "caption_px": 0, "measured": True, "basis": "t"}
TREE = 'Window: "입력 창", App: Bench.exe.\n\t2 편집 이름 ID: a\n\t3 편집 비밀번호 ID: b\n\t9 단추 저장 ID: s\n\t10 단추 취소 ID: x'


def _calls(*cells):
    reader = codex_js.CellReader(keep_targets=True)
    return [c for cell in cells for c in reader.read(cell) if codex_js.kind_of(c)[0] == "action"]


def _open(calls):
    """확정하지 않은 것이 있나(변환 불가·확인 필요)."""
    return any(c["method"] in ("helper", "repeat") or c.get("maybe") for c in calls)


def _convert(*cells, outputs=(), window=None):
    ad = CodexAdapter(TraceIR("r", "codex", "s"), {"session_id": "s"})
    ad.cur_window, ad.frame, ad.shots, ad.main_shot = window, (1000, 800), {"screenshot-0": (1000, 800)}, "screenshot-0"
    events = []
    for k, cell in enumerate(cells):
        evs = ad._cell(f"c{k}", cell, "셀", fx.T0 + k, ["p", k, k + 1]) or []
        text = outputs[k] if k < len(outputs) else "ok"
        if evs:
            ad._cell_result(evs, {"result": {"content": [{"type": "text", "text": text}]}}, fx.T0 + k, "p", k, k + 1)
        events += evs
    out = tc.convert(bridge.to_conversion_ir([{"id": "s", "role": "act", "events": events}], provider="codex"),
                     window_calibration=CAL)
    steps = [((s.get("window") or {}).get("title"), x) for s in out["steps"] for x in (s["steps"] if s["do"] == "in_window" else [s])]
    return out, steps


CALC = {"title": "계산기", "app": "calc.exe"}


# ------------------------------------------------------------------ 기록 하나를 끝까지
def _picture(marks=0):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1000, 700), "white")
    for k in range(marks):
        ImageDraw.Draw(im).text((70, 90 + 60 * k), "kim", fill="black")
    out = io.BytesIO()
    im.save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


class Env:
    def __init__(self, root):
        self.root, self.request = str(root), "양식을 채워 줘"
        self.lib = CULibrary(self.root + "/data", env={"CLAUDE_CONFIG_DIR": self.root + "/claude", "CODEX_HOME": self.root + "/codex",
                                                       "GEMINI_HOME": self.root + "/gemini"}, clock=lambda: fx.T0 + 999_999)
        self.lib.store.save_settings(dict(self.lib.settings(), enabled=True, range_days=None))

    def put(self, sid, cells):
        """cells: [(코드, 출력 글, 그림의 표시 수 또는 None)]"""
        at, lines = [fx.T0], []

        def add(payload, kind="event_msg"):
            lines.append({"timestamp": fx.iso(at[0]), "ordinal": len(lines), "type": kind, "payload": payload})

        def item(value):
            add({"type": "item_completed", "turn_id": "t1", "started_at_ms": int(at[0] * 1000),
                 "completed_at_ms": int(at[0] * 1000) + 900, "item": value})
            at[0] += 3
        add({"id": sid, "timestamp": fx.iso(at[0]), "cli_version": "0.179.0", "originator": "Codex Desktop", "source": "vscode"}, "session_meta")
        add({"type": "task_started", "turn_id": "t1"})
        item({"type": "UserMessage", "id": "um", "content": [{"type": "text", "text": self.request}]})
        for k, (code, text, marks) in enumerate(cells):
            content = [{"type": "text", "text": text}]
            if marks is not None:
                content.append({"type": "image", "mimeType": "image/png", "data": _picture(marks)})
            item({"type": "McpToolCall", "id": f"call_{sid}_{k}", "server": "node_repl", "tool": "js", "status": "completed",
                  "arguments": {"code": code, "title": None}, "result": {"isError": False, "content": content}})
        add({"type": "task_complete", "turn_id": "t1"})
        fx.write(f"{self.root}/codex/sessions/2026/10/09/rollout-2026-10-09T00-00-00-{sid}.jsonl", lines)

    def review(self, sid):
        self.lib.scan_once()
        rid = record_id_for("codex", sid)
        out = self.lib.open_record(rid)
        return rid, [(t["id"], self.lib.review(rid, {"task_id": t["id"]})) for t in out["tasks"]]


SEE = "const s2=await sky.get_window_state({window:3,include_screenshot:true,include_text:true});nodeRepl.write(s2.accessibility.tree)"
LIST = "nodeRepl.write(JSON.stringify(await sky.list_windows()))"
BENCH = r'[{"app":"process:C:\\Users\\me\\Bench.exe","id":3,"title":"입력 창"}]'


def _labels(views):
    return [s["label"] for _t, v in views for s in v["steps"]]


# 1 ----------------------------------------------------------------
def test_화면이_거의_안_바뀌어도_다른_입력은_접지_않는다(tmp_path):
    env = Env(tmp_path)
    env.put("a", [(LIST, BENCH, None), (SEE, TREE, 0)] + [(code + ";" + SEE, TREE, 0) for code in (
        "await sky.set_value({window:3,element_index:2,value:'김하늘'})", "await sky.set_value({window:3,element_index:10,value:'기획부'})",
        "await sky.press_key({window:3,key:'8'})", "await sky.press_key({window:3,key:'8'})",
        "await sky.click({window:3,element_index:9})", "await sky.click({window:3,element_index:10})",
        "await sky.click({window:3,x:100,y:100})", "await sky.click({window:3,x:110,y:120})")])
    _rid, views = env.review("a")
    names = _labels(views)
    assert len(names) == 8 and names.count("입력") == 2 and names.count("키 8") == 2
    assert sum(v["retried"] for _t, v in views) == 0


def test_같은_대상을_다시_누른_것은_접고_개수를_알린다(tmp_path):
    env = Env(tmp_path)
    again = ("await sky.click({window:3,element_index:9});" + SEE, TREE, 0)
    env.put("a", [(LIST, BENCH, None), (SEE, TREE, 0), again, again])
    _rid, views = env.review("a")
    assert len(_labels(views)) == 1 and views[0][1]["retried"] == 1


# 2 ----------------------------------------------------------------
LOOPED = ("const list=async d=>{const sub=async e=>e.isDirectory()?list(d+e.name):[e.name];"
          "return (await Promise.all((await fs.readdir(d)).map(sub))).flat()};nodeRepl.write(await list('src'))")
CHAIN = "const f=x=>{" + "".join(f"if(x==='{i}')sky.press_key({{key:'{i}'}});else " for i in range(600)) + "1};f('a')"


def test_되부르는_함수가_있어도_읽기가_죽지_않는다():
    assert _calls(LOOPED) == []
    assert _open(_calls(CHAIN))                          # 끝까지 못 풀었으면 알린다


def test_기록_하나를_못_읽어도_나머지는_찾는다(tmp_path, monkeypatch):
    env = Env(tmp_path)
    for sid in ("a", "b", "c"):
        env.put(sid, [(f"await sky.press_key({{window:3,key:'{sid}'}})", "ok", None)])
    real = codex_js.CellReader.read

    def broken(self, code):
        if "'b'" in code:
            raise RuntimeError("망가진 셀")
        return real(self, code)
    monkeypatch.setattr(codex_js.CellReader, "read", broken)
    env.lib.scan_once()
    found = {r["record_id"] for r in env.lib.list()["records"]}
    assert {record_id_for("codex", "a"), record_id_for("codex", "c")} <= found
    assert env.lib.status()["error_files"] == 1


# 3·4 --------------------------------------------------------------
def test_두_언어로_적힌_요소의_이름을_바르게_읽는다():
    tree = 'Window: "입력", App: B.exe.\n\t2 text field (편집) 이름 ID: n\n\t15 button (단추) 저장 ID: save'
    _out, steps = _convert("globalThis.s=await sky.get_window_state({window:w,include_text:true});nodeRepl.write(s.accessibility.tree)",
                           "await sky.click({window:w,element_index:15})", outputs=(tree,))
    assert steps[-1][1]["element"] == {"role": "단추", "name": "저장", "id": "save"}


TWO = '[{"app":"a.exe","id":1,"title":"하나"},{"app":"b.exe","id":2,"title":"둘째창"}]'
PICK = "globalThis.a=await sky.get_window({id:1});globalThis.b=await sky.get_window({id:2});"


def test_창_둘을_오가면_변수마다_제_창에서_한다():
    out, steps = _convert(LIST, PICK, "await sky.click({window:a,x:5,y:6});await sky.click({window:b,x:7,y:8});", outputs=(TWO,))
    assert out["ready"] and [(w, s["at"]) for w, s in steps] == [("하나", [5, 6]), ("둘째창", [7, 8])]


@pytest.mark.parametrize("act", ["await sky.press_key({window:wins[0],key:'d'})", "await sky.type_text({window:pick(),text:'d'})",
                                 "await sky.click({window:other,x:1,y:2})"])
def test_어느_창인지_모르면_마지막_창이라고_짐작하지_않는다(act):
    out, steps = _convert(LIST, PICK, act, outputs=(TWO,))
    assert not out["ready"] and steps == [] and "어느 창" in out["blockers"][0]["reason"]


# 5·6 --------------------------------------------------------------
HIT = "const hit=async k=>{await sky.press_key({key:k})};"
CLICK = "await sky.click({x:1,y:2})"


@pytest.mark.parametrize("code, keys", [
    ("for(const k of ['a','b','c']){if(k==='b') await sky.press_key({key:k})}", ["b"]),
    ("const f=async a=>{if(a){await sky.press_key({key:a});return} await sky.press_key({key:'z'})}; await f('k')", ["k"]),
    ("const f=async a=>{if(!a) return; await sky.press_key({key:'z'})}; await f(0)", []),
    ("const f=async n=>{if(n===null) await sky.press_key({key:'n'}); else await sky.press_key({key:'u'})}; await f(); await f(null)", ["u", "n"]),
    ("globalThis.save??=async()=>{await sky.press_key({key:'s'})}; await save(); await save()", ["s", "s"]),
    ("if(true) await sky.press_key({key:'a'}); else await sky.press_key({key:'b'})", ["a"]),
])
def test_조건과_return을_지켜_센다(code, keys):
    calls = _calls(code)
    assert not _open(calls) and [c["args"]["key"]["literal"] for c in calls] == keys


@pytest.mark.parametrize("code", [
    # 돌았는지 모르는 갈래, 이른 return
    "const f=async n=>{const el=find(n); if(!el) return false; " + CLICK + "}; await f('x')",
    "const f=async a=>{if(!a) throw new Error('x'); " + CLICK + "}; try{await f()}catch(e){}",
    # 나중에 고친 배열·객체
    "const a=['x']; a.push('y'); for(const k of a) await sky.press_key({key:k})",
    "let a=['x']; if(c){a=['q']} for(const k of a) await sky.press_key({key:k})",
    "for(const c of '12'+'34') await sky.press_key({key:c})",
    # 같은 이름이 둘
    "const tap=x=>sky.click({x,y:1}); { const tap=x=>sky.click({x,y:99}); await tap(1)} await tap(2)",
    # 함수를 담거나 넘긴 것
    HIT + "const o={hit}; await o.hit('a')", HIT + "const o={go:hit}; await o.go('a')",
    "const o={hit:async k=>{await sky.press_key({key:k})}}; const {hit}=o; await hit('a')",
    HIT + "await hit.call(null,'a')", HIT + "const b=hit.bind(null,'a'); await b()", HIT + "console.log(`${await hit('a')}`)",
    "await hit('a'); async function hit(k){await sky.press_key({key:k})}",
    "const {press_key}=sky; await press_key({key:'a'})", "const c=sky.click; await c({x:1,y:2})", "const s=sky; await s.click({x:1,y:2})",
    "const m={a:async()=>{" + CLICK + "}}; await m[w]()",
])
def test_다_따라가지_못한_꼴은_확정하지_않는다(code):
    assert _open(_calls(code))


@pytest.mark.parametrize("code", [
    "const p={x:1,y:2}; p.x=9; await sky.click({...p})", "const p={x:1,y:2}; Object.assign(p,{x:9}); await sky.click({...p})",
    "const f=async p=>{p.x=9; await sky.click({x:p.x,y:p.y})}; await f({x:1,y:2})",
    "const f=async p=>{p.reverse(); await sky.click({x:p[0],y:p[1]})}; await f([1,2])",
    "let o={x:1,y:2}; if(c) o={x:7,y:8}; await sky.click({...o})",
])
def test_고친_값은_모르는_값이다(code):
    assert not any((c["args"].get("x") or {}).get("literal") == 1 and c["method"] == "click" for c in _calls(code))


@pytest.mark.parametrize("make", ["globalThis.save=(async()=>{X});", "const {save}={save:async()=>{X}};",
                                  "Object.assign(globalThis,{save:async()=>{X}});", "globalThis.save=globalThis.save||(async()=>{X});"])
def test_모르는_꼴로_만든_함수도_다음_셀에서_부르면_알린다(make):
    reader = codex_js.CellReader(keep_targets=True)
    reader.read(make.replace("X", "await sky.press_key({key:'ctrl+s'})"))
    for _ in range(2):
        assert [c["method"] for c in reader.read("await save()")] == ["helper"]


def test_셀에_바로_적은_조건은_확인_필요가_된다():
    out, steps = _convert("if(s.windows.length){await sky.press_key({key:'a'})}", window=CALC)
    row = out["actions"][0]
    assert len(steps) == 1 and row["status"] == tc.REVIEW and row["blocking"] and not out["ready"]


# 7 ----------------------------------------------------------------
def test_앱마다_잰_창_크기를_쓴다(tmp_path):
    env = Env(tmp_path)
    see = "await sky.get_window_state({{window:{0},include_screenshot:true}});"
    env.put("a", [(LIST, r'[{"app":"process:C:\\x\\Calc.exe","id":3,"title":"계산기"},{"app":"process:C:\\x\\Note.exe","id":4,"title":"메모장"}]', None),
                  (see.format(3), "ok", 0), ("await sky.click({window:3,x:100,y:200});" + see.format(3), "ok", 3),
                  (see.format(4), "ok", 0), ("await sky.click({window:4,x:50,y:60});" + see.format(4), "ok", 3)])
    rid, views = env.review("a")
    env.lib._save_promote(rid, lambda p: p.setdefault("calibration", {}).__setitem__("Calc.exe", dict(CAL, caption_px=32)))
    steps = [s for t, _v in views for s in env.lib.review(rid, {"task_id": t})["steps"]]
    assert [(s["window_app"], s["status"]) for s in steps] == [("Calc.exe", "confirmed"), ("Note.exe", "review")]
    last = env.lib.review(rid, {"task_id": views[-1][0]})
    assert last["calibration"]["app"] == "Note.exe" and last["calibration"]["source"] != "measured"


# 8·10 -------------------------------------------------------------
def test_비밀번호_칸에_넣은_값은_어느_길로도_보이지_않는다(tmp_path):
    env = Env(tmp_path)
    env.put("a", [(LIST, BENCH, None), (SEE, TREE, 0), ("await sky.set_value({window:3,element_index:3,value:'banana7'})", "ok", None)])
    rid, views = env.review("a")
    select, step = {"task_id": views[0][0]}, views[0][1]["steps"][0]
    assert env.lib.reveal_value(rid, step["id"])["code"] == "secret_like"
    assert "banana7" not in json.dumps([v for _t, v in views], ensure_ascii=False, default=str)
    assert "banana7" not in json.dumps(env.lib.review_reveal(rid, step["id"], "reask"), ensure_ascii=False)
    with pytest.raises(Exception, match="비밀"):
        env.lib.review_decide(rid, select, step["id"], {"input": {"mode": "literal"}})


def test_창_목록의_폴더_경로는_화면에_나오지_않는다(tmp_path):
    env = Env(tmp_path)
    env.put("a", [(LIST, BENCH, None), ("await sky.click({window:3,x:5,y:6})", "ok", None)])
    rid, views = env.review("a")
    shown = json.dumps([v for _t, v in views] + [env.lib.task_detail(rid, t) for t, _v in views], ensure_ascii=False, default=str)
    assert "Users" not in shown and "Bench.exe" in shown


# 9·11·의심 1·2 -----------------------------------------------------
def test_끌기의_시작과_끝을_읽는다():
    out, steps = _convert("await sky.drag({window:1,from_x:1,from_y:2,to_x:3,to_y:4})", window=CALC)
    assert out["ready"] and (steps[0][1]["from"], steps[0][1]["to"]) == ([1, 2], [3, 4])


@pytest.mark.parametrize("args, want", [("mouse_button:'right'", {"button": "right"}), ("clicks:2", {"double": True})])
def test_뜻이_분명한_칸은_읽는다(args, want):
    out, steps = _convert("await sky.click({window:1,x:5,y:6," + args + "})", window=CALC)
    assert out["ready"] and want.items() <= steps[0][1].items()


@pytest.mark.parametrize("code", [
    "await sky.scroll({window:1,x:5,y:6,direction:'down',amount:n})", "await sky.scroll({window:1,x:5,y:6,direction:'down',amount:300})",
    "await sky.scroll({window:1,x:5,y:6,direction:'down',pages:2})", "await sky.click({window:1,x:5,y:6,hold_ms:2000})",
    "await sky.click({window:1,x:5,y:6,keys:['ctrl']})", "await sky.press_key({window:1,key:'a',count:3})",
    "await sky.press_key({window:1,key:'w',hold_ms:900})", "await sky.type_text({window:1,text:'a',press_enter:true})"])
def test_결과를_바꿀_수_있는_모르는_칸은_버리지_않는다(code):
    out, steps = _convert(code, window=CALC)
    assert not out["ready"] and steps == []


def test_살펴본_단계의_이름이_갈래마다_다르다():
    names = [labels.step_label({"role": r, "type": "observe", "events": [{"kind": "screenshot"}]}) for r in ("verify", "explore", "observe")]
    assert names == ["결과 확인", "살펴보기", "화면 보기"]


# 13 ---------------------------------------------------------------
def test_AI_판단에는_끝없이_대기한다는_경고를_하지_않는다():
    def warned(kind):
        step = {"type": "trigger", "cond_index": 0, "timeout": 0, "not_detected_action": "stop"}
        return script_format._endless_wait_warnings([{"name": "c", "actions": [step]}], [{"name": "q", "cond_type": kind}], [])
    assert warned("agent") == [] and len(warned("image")) == 1


# ------------------------------------------------------------------ 무작위 맞대기
RUN = r"""
const fs=require('fs'),vm=require('vm');const cases=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
(async()=>{const out=[];for(const src of cases){const calls=[];let err=null;
const sky=new Proxy({},{get:(_,m)=>m==='then'||typeof m==='symbol'?undefined:async(...a)=>{calls.push([m,JSON.parse(JSON.stringify(a[0],(k,v)=>v===undefined?'__undef__':v))])}});
try{const g=vm.createContext({sky,nodeRepl:{write(){}},flagT:true,flagF:false});
await Promise.race([vm.runInContext('(async()=>{'+src+'\n})()',g),new Promise((_,r)=>setTimeout(()=>r(new Error('timeout')),2000))])}catch(e){err=String(e)}
out.push({calls,err})}fs.writeFileSync(process.argv[3],JSON.stringify(out));process.exit(0)})();
"""


class Maker:
    """줄임 함수 셀을 무작위로 만든다. odd: 이상한 꼴(값 고치기·이름 겹침·묶음·앞선 부름)을 섞는 비율."""

    def __init__(self, seed, odd):
        self.r, self.odd = random.Random(seed), odd

    def pick(self, *items):
        return self.r.choice(items)

    def hit(self, chance):
        return self.r.random() < chance

    def lit(self):
        return self.pick("1", "2", "7", "0", "'a'", "'b'", "''", "true", "null", "undefined", "[1,2]", "[3,4,5]", "{x:1,y:2}", "'5'")

    def val(self, names):
        return self.r.choice(names) if names and self.hit(.65) else self.lit()

    def cond(self, names):
        v = self.r.choice(names + ["flagT", "flagF", "1"])
        return self.pick(v, "!" + v, f"typeof {v}==='string'", f"{v}==='a'", f"{v}!==1", f"{v}===undefined", f"{v}=='5'", f"{v}==null",
                         f"Array.isArray({v})", f"{v}&&{v}!=='b'", f"['a','5',7].includes({v})", f"[{v},2].includes(2)")

    def act(self, names):
        w = self.r.choice(names) if names else "[1,2]"
        return self.pick(f"await sky.press_key({{key:{self.val(names)}}});", f"await sky.click({{x:{self.val(names)},y:{self.val(names)}}});",
                         f"await sky.click({{x:{w}?.[0],y:{w}?.[1]}});", f"await sky.click({{...{w},n:1}});", f"await sky.click({{x:{w}?.x,y:{w}?.y}});")

    def change(self, names):
        if not names:
            return ""
        v = self.r.choice(names)
        return self.pick(f"{v}={self.lit()};", f"if({v}?.push) {v}.push(8);", f"if({v}?.reverse) {v}.reverse();", f"if(Array.isArray({v})) {v}[0]=9;",
                         f"if({v}?.x) {v}.x++;", f"if({v}?.x) Object.assign({v},{{y:9}});", f"const q={v}; if(q?.x) q.x=6;",
                         f"if(Array.isArray({v})) [{v}[0],{v}[1]]=[{v}[1],{v}[0]];")

    def call(self, made, names):
        f, count = self.r.choice(made)
        args = ",".join(self.val(names) for _ in range(self.r.randint(0, count + 1)))
        plain = f"await {f}({args});"
        if self.hit(.84) or not self.hit(self.odd):
            return plain
        return self.pick(f"await {f}?.({args});", f"await {f}.call(null{',' + args if args else ''});", f"const z=await {f}({args});",
                         f"nodeRepl.write(`v ${{await {f}({args})}}`);", f"await Promise.all([{f}({args}),{f}({args})]);", f"await ({f})({args});",
                         f"for(const k of ['a','b']) await {f}(k);", f"await (async()=>{{await {f}({args})}})();", f"flagF && await {f}({args});")

    def line(self, names, made, depth, inside):
        x = self.r.random()
        if depth <= 0 or x < .3:
            return self.act(names)
        if x < .42:
            other = f"else{{{self.body(names, made, depth - 1, inside)}}}" if self.hit(.4) else ""
            return f"if({self.cond(names)}){{{self.body(names, made, depth - 1, inside)}}}{other}"
        if x < .5 and inside:
            return self.pick(f"if({self.cond(names)}) return;", f"if({self.cond(names)}) return {self.act(names)[6:-1]};", "return;",
                             f"if({self.cond(names)}) throw new Error('x');")
        if x < .58:
            p = self.pick("p", "p", "a", "b")          # 넘겨받은 이름과 겹치는 반복 변수
            return f"for(const {p} of [{self.lit()},{self.lit()}]){{{self.body(names + [p], made, depth - 1, inside)}}}"
        if x < .62:
            return f"for(let i=0;i<{self.r.randint(1, 3)};i++){{{self.body(names + ['i'], made, depth - 1, inside)}}}"
        if x < .7:
            block = "{" + self.act(names) + "}" if self.hit(.3) else ""
            return block + self.pick(f"{self.cond(names)}?{self.act(names)[:-1]}:{self.act(names)[:-1]};", f"{self.cond(names)}&&{self.act(names)[:-1]};")
        if x < .8:
            return (self.change(names) if self.hit(self.odd) else "") + self.act(names)
        if x < .9 and self.hit(self.odd):
            return self.pick(f"{{let a={self.lit()};{self.act(['a'])}}}", f"{{const f0=async(a)=>{{{self.act(['a'])}}};await f0({self.lit()});}}",
                             f"try{{{self.body(names, made, depth - 1, inside)}}}catch(e){{{self.act(names)}}}")
        return self.call(made, names) if made else self.act(names)

    def body(self, names, made, depth, inside):
        return "".join(self.line(names, made, depth, inside) for _ in range(self.r.randint(1, 3)))

    def cells(self):
        made, cells, now = [], [], []
        for i in range(self.r.randint(1, 3)):
            names = ["a", "b", "c"][:self.r.randint(0, 3)]
            params = ",".join(n + ("=" + self.lit() if self.hit(.2) else "") for n in names)
            f, code = f"f{i}", f"({params}){{{self.body(names, made, 2, True)}}}"
            arrow = "async" + code.replace("){", ")=>{", 1)
            shapes = [f"var {f}={arrow};", f"async function {f}{code}", f"globalThis.{f}={arrow};"]
            if self.hit(self.odd):
                shapes = [f"globalThis.{f}??={arrow};", f"var {f}=({arrow});", f"Object.assign(globalThis,{{{f}:{arrow}}});",
                          f"var {{{f}}}={{{f}:{arrow}}};", f"var t{i}={{go:{arrow}}};", f"var t{i}={{async go{code}}};",
                          f"var t{i}={{async one{code},async go{code.split('{')[0]}{{await this.one({','.join(names)});}}}};",
                          f"class C{i}{{async one{code} async go{code.split('{')[0]}{{await this.one({','.join(names)});}}}}; var t{i}=new C{i}();",
                          f"class t{i}{{static async go{code}}}", f"let {f}; {f}={arrow};"]
            text = self.r.choice(shapes)
            f = f"t{i}.go" if f"t{i}" in text.split("(")[0] + text[-20:] and "f" + str(i) not in text.split("=")[0] else f
            if f == f"f{i}" and self.hit(.2):
                text += self.pick(f"globalThis.{f}={f};", f"Object.assign(globalThis,{{{f}}});")
            if text.startswith("async function") and self.hit(.25 * self.odd):
                text = self.call([(f, len(names))], []) + text
            made.append((f, len(names)))
            now.append(text)
            if self.hit(.07 * self.odd):
                now.append("var {click}=sky; await click({x:5,y:5});")
            if self.hit(.4):
                cells.append("\n".join(now))
                now = []
        now += [self.line([], made, 2, False) if self.hit(.3) else self.call(made, []) for _ in range(self.r.randint(1, 3))]
        return cells + ["\n".join(now)]


def _same(real, call):
    """실제 호출과 읽은 호출이 어긋나지 않나. 모르는 값으로 둔 칸은 어긋난 것이 아니다."""
    method, given = real
    if call["method"] != method:
        return False
    for key in (() if "..." in call["args"] else {*given, *call["args"]}):
        want, read = given.get(key, "__undef__"), call["args"].get(key)
        if read is None:
            if want != "__undef__":
                return False
        elif ("literal" in read or "array" in read) and (read.get("literal", read.get("array")) != want
                                                         or type(read.get("literal", read.get("array"))) is not type(want)):
            return False
    return True


def _wrong(real, calls):
    """확정으로 읽은 것이 실제와 다른가. 못 읽었다고 알린 것이 섞였으면, 확정한 것만 차례대로 실제에 있어야 한다."""
    if not _open(calls):
        return len(real) != len(calls) or not all(map(_same, real, calls))
    at = 0
    for call in calls:
        if _open([call]):
            continue
        while at < len(real) and not _same(real[at], call):
            at += 1
        if at == len(real):
            return True
        at += 1
    return False


@pytest.mark.skipif(not shutil.which("node"), reason="node가 없습니다")
def test_무작위_줄임_함수를_실제로_돌린_것과_다르게_확정하지_않는다(tmp_path):
    cases = [Maker(seed, odd).cells() for odd in (0, .3, 1) for seed in range(150)]
    (tmp_path / "run.js").write_text(RUN, encoding="utf-8")
    (tmp_path / "in.json").write_text(json.dumps(["\n;\n".join(c) for c in cases]), encoding="utf-8")
    subprocess.run([shutil.which("node"), str(tmp_path / "run.js"), str(tmp_path / "in.json"), str(tmp_path / "out.json")],
                   check=True, timeout=60, capture_output=True, stdin=subprocess.DEVNULL)
    ran = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    done = [(cells, got["calls"], _calls(*cells)) for cells, got in zip(cases, ran) if not got["err"]]
    bad = [(cells, real, [(c["method"], c["args"]) for c in calls]) for cells, real, calls in done if _wrong(real, calls)]
    assert not bad, f"{len(bad)}개: {min(bad, key=lambda x: len(str(x[0])))}"
    # 모두 '모름'으로 두어도 위는 통과한다 - 다 맞게 읽는 것이 충분히 있어야 한다.
    assert len(done) > 300 and sum(not _open(calls) and bool(real) for _c, real, calls in done) > 40


# ------------------------------------------------------------------ 재검토에서 찾은 것(2027-01-01)
TAB = "globalThis.tab=await cua.createBrowserTab({url:'https://x.test'});"
UI = "={async press(k){await sky.press_key({key:k})},async both(){await this.press('a');await this.press('b')}};"


@pytest.mark.parametrize("cells", [
    ["const ui" + UI + "await ui.both()"], ["globalThis.ui" + UI, "await ui.both()"],
    ["class UI{async press(k){await sky.press_key({key:k})} async both(){await this.press('a')}}; globalThis.UI=UI;", "await new UI().both()"],
    ["class UI{static async press(k){await sky.press_key({key:k})}}", "await UI.press('a')"],
    ["class T{static async go(){await sky.click({x:1,y:2})}}\nawait (async()=>{await T.go()})()"],
    [TAB, "const p=tab.playwright; await p.getByLabel('이름').fill('김')"], [TAB, "const {playwright}=tab; await playwright.getByLabel('이름').fill('김')"],
    [TAB, "const el=n=>tab.playwright.getByRole('button',{name:n}); await el('저장').click()"],
    [TAB, "await (await tab.playwright.getByRole('button').all())[1].click()"], [TAB, "await login(tab.playwright)"], [TAB, "const {mouse}=tab.playwright; await mouse.click(1,2)"],
])
def test_누가_한_조작인지_몰라도_말없이_빠지지_않는다(cells):
    assert _open(_calls(*cells))


def test_다른_함수_안의_return은_뒤의_조작을_지우지_않는다():
    assert [c["method"] for c in _calls("class T{static async go(){if(1) return;}} await T.go(); await sky.press_key({key:'a'})")] == ["press_key"]
    assert [c["method"] for c in _calls("[1].map(x=>{if(1) return x;}); await sky.press_key({key:'a'})")] == ["press_key"]


def test_모르는_묶음의_키_누르기도_변환_불가로_남는다():
    assert [c["method"] for c in _calls(TAB, "await tab.playwright.keyboard.press('Enter')")] == ["keyboard.press"]


@pytest.mark.parametrize("code", ["const rows=new Array(3); rows.fill(0); [1,2].fill(7); 'ab'.split('').fill(1)",
                                  "await tab.playwright.evaluate(()=>{document.querySelector('#a').click()})"])
def test_조작이_아닌_것을_조작으로_세지_않는다(code):
    assert not [c for c in _calls(TAB, code) if c["method"] != "evaluate"]


PRESS = "const press=async k=>{await sky.press_key({key:k})}; "


@pytest.mark.parametrize("cells", [
    [PRESS + "globalThis.press=press; await press('a')", "await press('b')"], [PRESS + "Object.assign(globalThis,{press}); await press('a')", "await press('b')"],
    [PRESS + "globalThis.tapKey=press;", "await tapKey('a'); await press('b')"], ["let press; press=async k=>{await sky.press_key({key:k})}; await press('a')", "await press('b')"],
    ["const {sky}=await import('file:///x/c.mjs'); globalThis.sky=sky; await sky.press_key({key:'a'})", "await sky.press_key({key:'b'})"],
    ["if(globalThis.sky===undefined){await setup()} const has=Boolean(sky), can=sky?.click?1:0; await sky.press_key({key:'a'})", "await sky.press_key({key:'b'})"],
    ["const o={press:async k=>{await sky.press_key({key:k})}}; globalThis.o=o; await o.press('a')", "await o.press('b')"],
])
def test_흔한_준비_꼴은_막지_않는다(cells):
    calls = _calls(*cells)
    assert not _open(calls) and [c["args"]["key"]["literal"] for c in calls] == ["a", "b"]


def test_배열에_들어_있나와_이름이_겹친_반복을_바르게_읽는다():
    f = "const f=async k=>{if(['Enter','Tab'].includes(k)) await sky.press_key({key:k}); else await sky.type_text({text:k})}; await f('안녕'); await f('Enter')"
    assert [c["method"] for c in _calls(f)] == ["type_text", "press_key"]
    assert all(c.get("maybe") for c in _calls("if(['a','b'].includes(mode)) await sky.press_key({key:'a'}); else await sky.press_key({key:'b'})"))
    row = "const row=async v=>{for(const j of ['Tab','Enter']){await sky.press_key({key:j}); await sky.type_text({text:v})}}; const j=await read(); await row(j)"
    assert [c["args"].get("text", {}).get("literal") for c in _calls(row) if c["method"] == "type_text"] == [None, None]


HEADS = ('Window: "하나", App: a.exe.\n\t2 편집 이름 ID: a', 'Window: "둘째창", App: b.exe.\n\t2 편집 이름 ID: a')
LOOK = "globalThis.state=await sky.get_window_state({window:%s});nodeRepl.write(state.accessibility.tree);"
AT = "await sky.click({window:%s,x:%d,y:1});"


@pytest.mark.parametrize("cells, outputs, want", [
    (["globalThis.w=await sky.get_window({id:1});" + AT % ("w", 1), "globalThis.w=ws.find(x=>x.title.includes('둘째'));" + AT % ("w", 2)], (), ["하나", "둘째창"]),
    ([LOOK % "ws[0]", AT % ("ws[0]", 1), "globalThis.ws=await sky.list_windows()", AT % ("ws[0]", 2)], (HEADS[0],), ["하나", None]),
    ([LOOK % "ws[0]", AT % ("state.window", 1), LOOK % "ws[1]", AT % ("state.window", 2)], (HEADS[0], "", HEADS[1]), ["하나", "둘째창"]),
    ([LOOK % "ws[0]", "globalThis.hit=async x=>{const win=state.window;await sky.click({window:win,x,y:1})};await hit(1)", LOOK % "ws[1]", "await hit(2)"],
     (HEADS[0], "", HEADS[1]), ["하나", "둘째창"]),
    (["globalThis.a=await sky.get_window({id:1});globalThis.b=await sky.get_window({id:2});", "{const b=a;" + AT % ("b", 1) + "}", AT % ("b", 2)],
     (), ["하나", "둘째창"]),
    (["globalThis.a=await sky.get_window({id:1});globalThis.b=await sky.get_window({id:2});let w=a;if(c){w=b}" + AT % ("w", 1) + AT % ("a", 2)], (), [None, "하나"]),
])
def test_창_변수를_다시_담으면_그때부터_새_창이다(cells, outputs, want):
    out, steps = _convert("globalThis.ws=await sky.list_windows();nodeRepl.write(JSON.stringify(ws))", *cells, outputs=(TWO, *outputs))
    assert [w for w, _s in steps] == [w for w in want if w] and out["ready"] == (None not in want)


@pytest.mark.parametrize("code", [
    "await sky.drag({window:1,from_x:1,from_y:2,to_x:3,to_y:4,button:'right'})", "await sky.drag({window:1,from_x:1,from_y:2,to_x:3,to_y:4,keys:['ctrl']})",
    "await sky.drag({window:1,from_x:1,from_y:2,to_x:3,to_y:4,hold_ms:900})", "await sky.scroll({window:1,x:5,y:6,direction:'down',amount:2,unit:'page'})",
    "await sky.scroll({window:1,x:5,y:6,direction:'down',lines:9})",
    TAB + "await tab.playwright.getByLabel('이름').click({delay:1500})", TAB + "await tab.playwright.getByLabel('이름').click({position:{x:1,y:2}})"])
def test_끌기_스크롤_웹_클릭의_모르는_칸도_버리지_않는다(code):
    out, steps = _convert(code, window=CALC)
    assert not out["ready"] and steps == []


def test_왼쪽_버튼으로_적은_끌기는_그대로_쓴다():
    out, _steps = _convert("await sky.drag({window:1,from_x:1,from_y:2,to_x:3,to_y:4,button:'left',modifiers:[]})", window=CALC)
    assert out["ready"]


def _typed(tmp_path, title, code, request="양식을 채워 줘"):
    env = Env(tmp_path)
    env.request = request
    see = SEE, TREE.replace("입력 창", title), 0
    env.put("a", [(LIST, BENCH.replace("입력 창", title), None), see, (code, "ok", None)])
    rid, views = env.review("a")
    steps = [s for _t, v in views for s in v["steps"]]
    return env, rid, steps, json.dumps([env.lib.review_reveal(rid, s["id"], "reask") for s in steps], ensure_ascii=False)


@pytest.mark.parametrize("before", ["await sky.click({window:3,element_index:3});await sky.press_key({window:3,key:'ctrl+a'});",
                                    "await sky.click({window:3,element_index:2});await sky.type_text({window:3,text:'kim'});await sky.press_key({window:3,key:'Tab'});"])
def test_비밀번호_칸을_고르고_키를_누른_뒤에_친_글도_가린다(tmp_path, before):
    env, rid, steps, drafts = _typed(tmp_path, "로그인", before + "await sky.type_text({window:3,text:'banana7'})", "아이디 kim, 비밀번호는 banana7 로 로그인해 줘")
    assert "banana7" not in drafts
    assert env.lib.reveal_value(rid, steps[-1]["id"])["code"] == "secret_like"


def test_비밀번호_칸에_키로_친_글자는_매크로에_넣지_않는다(tmp_path):
    env, rid, steps, _drafts = _typed(tmp_path, "로그인", "await sky.click({window:3,element_index:3});for(const k of 'b7') await sky.press_key({window:3,key:k})")
    assert [s["status"] for s in steps] == ["confirmed", "unconvertible", "unconvertible"]


def test_창_제목의_낱말만으로_보통_칸을_비밀번호로_보지_않는다(tmp_path):
    env, rid, steps, _drafts = _typed(tmp_path, "토큰 계좌.xlsx", "await sky.set_value({window:3,element_index:2,value:'김하늘'})")
    assert steps[0]["status"] == "confirmed" and env.lib.reveal_value(rid, steps[0]["id"])["value"] == "김하늘"


def test_다른_동작이_된_단계에는_옛_결정을_쓰지_않는다(tmp_path):
    env = Env(tmp_path)
    env.put("a", [(LIST, BENCH, None), ("await sky.press_key({window:3,key:'a'});await sky.press_key({window:3,key:'b'})", "ok", None)])
    rid, views = env.review("a")
    select, step = {"task_id": views[0][0]}, views[0][1]["steps"][0]["id"]
    assert env.lib.review_decide(rid, select, step, {"keep": "drop"})["steps"][0]["status"] == "removed"

    def spoil(rec, change):
        change(rec["overlay"])
        env.lib.store.save_record(rid, rec)
    spoil(env.lib.store.load_record(rid), lambda o: o["promote"]["decisions"][step].update(of="다른 동작"))
    view = env.lib.review(rid, select)
    assert view["stale"] == 1 and view["steps"][0]["status"] == "confirmed"
    # 지문이 없던 판에서 고른 결정: 읽는 방법이 바뀐 기록을 열 때 표시한다
    spoil(env.lib.store.load_record(rid), lambda o: (o["promote"]["decisions"][step].pop("of"), o["analysis_seen"].update(parser=1)))
    env.lib.open_record(rid)
    assert env.lib.review(rid, select)["stale"] == 1
    assert env.lib.review_decide(rid, select, step, {"keep": "drop"})["stale"] == 0


# ── 2027-01-01 마지막 확인 ─────────────────────────────────────────
SEEN = "globalThis.ws=await sky.list_windows();nodeRepl.write(JSON.stringify(ws))"


@pytest.mark.parametrize("pick, title", [
    ("ws.find(x=>x.id===2)", "둘째창"), ("ws.find(x => x.title.includes('둘째'))", "둘째창"), ("ws.find(x=>x.title==='하나')", "하나"),
    ("ws.find(x=>x.title!=='하나')", None), ("ws.find(x=>!x.title.includes('하나'))", None),
    ("ws.find(x=>x.title.includes('하나'))?ws[1]:ws[0]", None), ("ws[0]", None), ("ws.at(-1)", None)])
def test_목록에서_고른_창을_반대로_알거나_창_없이_확정하지_않는다(pick, title):
    out, steps = _convert(SEEN, f"const w={pick}; await sky.press_key({{window:w,key:'a'}});", outputs=[TWO])
    assert (out["ready"], [t for t, _ in steps]) == ((True, [title]) if title else (False, []))


def test_return_뒤에도_도는_finally의_조작을_빠뜨리지_않는다():
    calls = _calls("const f=async()=>{try{await sky.press_key({key:'a'});return 1}catch(e){}finally{await sky.press_key({key:'z'})} "
                   "await sky.press_key({key:'no'})}; await f(); await sky.press_key({key:'b'});")
    assert [c["args"]["key"]["literal"] for c in calls] == ["a", "z", "b"] and not _open(calls)


@pytest.mark.parametrize("code", ["const el=n=>tab.playwright.getByLabel(n); await el('이름').clear();",
                                  "const p=tab.playwright; await p.mouse.wheel(0,300);",
                                  "const k=tab.playwright.keyboard; await k.down('Shift');"])
def test_변수로_부른_지우기와_휠도_말없이_빠지지_않는다(code):
    assert _open(_calls(TAB, code))
    assert not _calls(TAB, "const m=new Map(); m.clear(); const s=new Set([1]); s.clear();")


@pytest.mark.parametrize("between", [[], [{"key": "ctrl+a"}]])
def test_Claude가_좌표로_누른_비밀번호_칸의_글도_가린다(between):
    from backend.computer_use.analysis import _into_secret
    acts = [{"seq": 1, "kind": "pointer.click", "description": "비밀번호 입력란 클릭"},
            *({"seq": 2, "kind": "key.press", "keys": b["key"]} for b in between), {"seq": 3, "kind": "text.input", "text": "banana7"}]
    places = {e["seq"]: k for k, e in enumerate(acts)}
    assert _into_secret(acts[-1], acts, places)
    acts[0]["description"] = "이름 입력란 클릭"
    assert not _into_secret(acts[-1], acts, places)


def test_함수가_많은_셀도_오래_걸리지_않는다():
    import time
    code = "".join(f"function util{i}(a,b){{const m=a.map(x=>x*{i});return m.filter(y=>y>b).reduce((p,q)=>p+q,0)}}\n" for i in range(300))
    start = time.perf_counter()
    assert [c["method"] for c in _calls(code + "await sky.press_key({key:'a'})")] == ["press_key"]
    assert time.perf_counter() - start < 4               # 고치기 전 5초 넘음, 지금 0.3초쯤


# ------------------------------------------------------------------ 무작위 맞대기 2: 창 변수·웹 대상·새로 찾은 꼴(2027-01-01)
RUN2 = r"""
const fs=require('fs'),vm=require('vm');const cases=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
(async()=>{const out=[];for(const cells of cases){const calls=[],texts=[[]];let err=null,turns=0;
const WS=[{app:'a.exe',id:1,title:'하나'},{app:'b.exe',id:2,title:'둘째창'},{app:'c.exe',id:3,title:'세번째'}];
const idOf=w=>{const id=w&&typeof w==='object'?w.id:w;if(![1,2,3].includes(id))throw new Error('no window');return id};
const sky=new Proxy({},{get:(_,m)=>m==='then'||typeof m==='symbol'?undefined:async(a={})=>{
 if(calls.length>200)throw new Error('many');
 if(m==='list_windows'){const k=turns++%3;return [...WS.slice(k),...WS.slice(0,k)].map(w=>({...w}))}
 if(m==='get_window')return {...WS[idOf(a.id)-1]};
 if(m==='get_window_state'){const w=WS[idOf(a.window)-1];return {window:{...w},accessibility:{tree:`Window: "${w.title}", App: ${w.app}.\n\t2 편집 이름 ID: a`}}}
 calls.push([m,'window' in a?WS[idOf(a.window)-1].title:null,JSON.parse(JSON.stringify({...a,window:undefined}))])}});
const spot=n=>new Proxy({},{get:(_,m)=>m==='then'||typeof m==='symbol'?undefined:m==='all'?async()=>[spot(n+'/0'),spot(n+'/1')]:m==='nth'?k=>spot(n+'/'+k):m==='first'?()=>spot(n+'/0'):m==='isVisible'?async()=>true:async(...a)=>{calls.push([m,n,a])}});
const tab={playwright:{getByLabel:n=>spot(n),getByText:n=>spot(n),keyboard:{press:async k=>{calls.push(['press','keyboard',[k]])}}}};
try{const g=vm.createContext({sky,cua:{createBrowserTab:async()=>tab},nodeRepl:{write(x){texts.at(-1).push(String(x))}},__cell(){texts.push([])},flagT:true,flagF:false});
await Promise.race([vm.runInContext('(async()=>{'+cells.join('\n;__cell();\n')+'\n})()',g),new Promise((_,r)=>setTimeout(()=>r(new Error('timeout')),2000))])}catch(e){err=String(e)}
out.push({calls,err,texts:texts.map(t=>t.join('\n'))})}fs.writeFileSync(process.argv[3],JSON.stringify(out));process.exit(0)})();
"""


class WindowMaker(Maker):
    """창을 담은 이름을 여러 꼴로 바꿔 가며 누른다. 누른 자리 x는 모두 다르다."""
    NAMES = ("w", "a", "b")

    def __init__(self, seed, odd):
        super().__init__(seed, odd)
        self.count = 0

    def tap(self, where):
        self.count += 1
        return f"await sky.click({{window:{where},x:{self.count},y:5}});"

    def value(self):
        n, title, x = self.r.randint(1, 3), self.pick("하나", "둘째창", "세번째"), self.pick(*self.NAMES)
        plain = [f"ws.find(x=>x.title.includes('{title}'))", f"ws.find(w=>w.title==='{title}')", f"await sky.get_window({{id:{n}}})", "state.window",
                 f"(await sky.list_windows()).find(x=>x.title==='{title}')"]
        odd = [x, f"ws[{n - 1}]", f"flagT?{x}:{self.pick(*self.NAMES)}", f"ws.filter(x=>x.title!=='{title}')[0]", f"ws.find(x=>x.id===other)||{x}",
               "(await sky.list_windows())[0]", f"ws.find(x=>x.app==='b.exe'||x.title==='{title}')"]
        return self.pick(*(odd if self.hit(self.odd * .7) else plain))

    def look(self, where):
        self.count += 1
        s = self.pick("state", "state", "s2")
        return f"globalThis.{s}=await sky.get_window_state({{window:{where}}});" + (f"nodeRepl.write({s}.accessibility.tree);" if self.hit(.8) else "")

    def step(self):
        x, y, r = self.pick(*self.NAMES), self.pick(*self.NAMES), self.r.random()
        if r < .3:
            return self.tap(self.pick(x, x, "state.window", *(["ws[0]", "ws[1]", "s2.window", f"{x}.id"] if self.hit(self.odd) else [])))
        if r < .5:
            return f"{self.pick('globalThis.', '')}{x}={self.value()};"
        if r < .65:
            return self.look(x)
        if r < .8 or not self.hit(self.odd):
            return self.pick(f"await see({x});", f"await tap({x},{self.r.randint(100, 999)});", f"await here({self.r.randint(1000, 9999)});", self.tap(x))
        return self.pick("globalThis.ws=await sky.list_windows();", "globalThis.ws=await sky.list_windows();nodeRepl.write(JSON.stringify(ws));",
                         "ws.reverse();", f"if(flagF){{{x}={y};}}", f"if(flagT) {x}={y};", f"{{const {x}={y};{self.tap(x)}}}", f"({{window:{x}}}=state);",
                         f"state={{window:{x}}};", f"state.window={x};", "globalThis.state=s2;", f"Object.assign(state,{{window:{x}}});",
                         f"for(const {x} of ws){{const s=await sky.get_window_state({{window:{x}}});nodeRepl.write(s.accessibility.tree);}}",
                         f"[{x},{y}]=[{y},{x}];", f"const go{self.count}=async()=>{{const {x}=state.window;await tap({x},{self.r.randint(100, 999)})}};await go{self.count}();")

    def cells(self):
        start = ["globalThis.ws=await sky.list_windows();nodeRepl.write(JSON.stringify(ws));",
                 "globalThis.see=async w=>{globalThis.state=await sky.get_window_state({window:w});nodeRepl.write(state.accessibility.tree)};"
                 "globalThis.tap=async(w,x)=>{await sky.click({window:w,x,y:5})};"
                 f"globalThis.here=async x=>{{const {self.pick('win', 'w')}=state.window;await sky.click({{window:state.window,x,y:5}})}};",
                 "globalThis.w=ws.find(x=>x.title==='하나');globalThis.a=w;globalThis.b=await sky.get_window({id:2});await see(w);globalThis.s2=state;"]
        return start + ["\n".join(self.step() for _ in range(self.r.randint(1, 3))) for _ in range(self.r.randint(2, 5))]


class TabMaker(Maker):
    """웹 대상을 변수·함수에 담아 가며 조작한다."""

    def target(self):
        return f"tab.playwright.{self.pick('getByLabel', 'getByText')}('{self.pick('이름', '저장', '메모')}')"

    def act(self, where):
        return f"await {where}.{self.pick('click()', 'click()', 'fill(' + self.lit_text() + ')')};"

    def lit_text(self):
        return f"'값{self.r.randint(0, 99)}'"

    def step(self):
        x, t, r = self.pick("btn", "box"), self.target(), self.r.random()
        if r < .35:
            return self.act(t)
        if r < .5:
            return f"globalThis.{x}={t};" + self.act(x)
        if r < .65:
            return self.act(x)
        if r < .8 or not self.hit(self.odd):
            return f"await put('{self.pick('이름', '메모')}',{self.lit_text()});"
        return self.pick(f"const p{self.r.randint(0, 9**9)}=tab.playwright;", "globalThis.p=tab.playwright;" + self.act("p.getByLabel('이름')"),
                         self.act("el('저장')"), f"await (await {t}.all())[1].click();", f"{x}=flagT?{t}:{self.target()};" + self.act(x),
                         f"if(flagF){{{x}={t};}}" + self.act(x), f"{x}=el('메모');" + self.act(x), "await tab.playwright.keyboard.press('Enter');",
                         f"{{const {x}={t};{self.act(x)}}}{self.act(x)}", f"for(const b of await {t}.all()) await b.click();", self.act(t + ".nth(1)"),
                         f"globalThis.fields={{{x}:{t}}};" + self.act(f"fields.{x}"), f"{{const {{playwright}}=tab;{self.act('playwright.getByText(1+String(2))')}}}",
                         "const rows=new Array(3);rows.fill(0);[1,2].fill(7);")

    def cells(self):
        start = ["globalThis.tab=await cua.createBrowserTab({url:'https://x.test'});", "globalThis.put=async(n,v)=>{await tab.playwright.getByLabel(n).fill(v)};"
                 "globalThis.el=n=>tab.playwright.getByText(n);globalThis.btn=tab.playwright.getByText('저장');globalThis.box=btn;"]
        return start + ["\n".join(self.step() for _ in range(self.r.randint(1, 3))) for _ in range(self.r.randint(1, 4))]


def _title_steps(cells, texts):
    out, steps = _convert(*cells, outputs=texts)
    return out["ready"], [(w, s["at"][0]) for w, s in steps if s["do"] == "click"]


def _tab_steps(cells):
    calls = [c for c in _calls(*cells) if c["method"] not in ("createBrowserTab",)]
    rows = [(c["method"], c["element"]["value"], [p.get("literal", "?") for p in c["positional"]]) if c.get("element") else None for c in calls]
    return None not in rows and not _open(calls), [r for r, c in zip(rows, calls) if r and not c.get("maybe")]


def _within(real, got, whole):
    """확정한 것이 실제와 같은가. 다 확정했으면 똑같아야 하고, 아니면 순서대로 들어 있어야 한다."""
    if whole:
        return real == got
    rest = iter(real)
    return all(any(g == r for r in rest) for g in got)


def compare(maker, seeds, folder):
    """(돌린 수, 다 확정한 수, 확정했는데 틀린 것들)."""
    cases = [maker(seed, odd).cells() for odd in (0, .4, 1) for seed in seeds]
    folder.joinpath("run2.js").write_text(RUN2, encoding="utf-8")
    folder.joinpath("in2.json").write_text(json.dumps(cases), encoding="utf-8")
    subprocess.run([shutil.which("node"), str(folder / "run2.js"), str(folder / "in2.json"), str(folder / "out2.json")],
                   check=True, timeout=90, capture_output=True, stdin=subprocess.DEVNULL)
    ran = json.loads((folder / "out2.json").read_text(encoding="utf-8"))
    rows = []
    for k, (cells, got) in enumerate(zip(cases, ran)):
        if got["err"] or not got["calls"]:
            continue
        if maker is WindowMaker:
            real, (whole, read) = [(w, a["x"]) for _m, w, a in got["calls"]], _title_steps(cells, got["texts"])
        else:
            real, (whole, read) = [(m, n, a) for m, n, a in got["calls"]], _tab_steps(cells)
        rows.append((k * 3 // len(cases), whole, _within(real, read, whole), cells, real, read))
    return rows


@pytest.mark.skipif(not shutil.which("node"), reason="node가 없습니다")
@pytest.mark.parametrize("maker", [WindowMaker, TabMaker])
def test_창과_웹_대상을_실제와_다르게_확정하지_않는다(maker, tmp_path):
    rows = compare(maker, range(120), tmp_path)
    bad = [r[3:] for r in rows if not r[2]]
    assert not bad, f"{len(bad)}개: {min(bad, key=lambda x: len(str(x[0])))}"
    plain = [r for r in rows if r[0] == 0]                # 평범한 꼴은 거의 다 맞게 읽어야 한다 - 다 막는 것도 고장이다
    assert len(rows) > 200 and sum(r[1] for r in plain) > .9 * len(plain)
