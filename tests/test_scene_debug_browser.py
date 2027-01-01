# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""타임라인의 장면 칸과 대기 영역(2026-12-24 디버깅): 진짜 DOM, 합성 사진, 가짜 전송. 화면은 읽지 않는다."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "frontend/main.js").read_text(encoding="utf8")
# 줄 번호와 '나눌 수 없음'은 진짜 main.js 것으로 확인한다.
REAL = "({" + ",".join(re.search(rf"^    {name}\(.*?^    }}$", MAIN, re.S | re.M).group()
                       for name in ("stepDisplayNumbers", "_recSplitRefusal")) + "})"
SETUP = r"""()=>{
  document.body.innerHTML=`<div id="program" style="position:relative;width:640px;height:400px"><h4><small id="tag"></small></h4>
    <div id="nle-media" style="position:absolute;inset:0"></div><canvas id="overlay" style="position:absolute;inset:0;width:640px;height:400px"></canvas></div>
    <div id="side"></div><div id="condition-modal" style="display:none"><select id="cond-type"><option>image</option></select><button id="condition-modal-save-btn"></button></div>`;
  window.ornelSessionProtocols=()=>['synthetic'];
  window.sleep=ms=>new Promise(r=>setTimeout(r,ms));
  window.until=async(fn,ms=4000)=>{const end=Date.now()+ms;while(!fn()){if(Date.now()>end)throw Error('timeout '+fn);await sleep(10);}};
  window.hide=on=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>on});document.dispatchEvent(new Event('visibilitychange'));};
  const cv=document.createElement('canvas');cv.width=640;cv.height=400;
  window.log=[];window.lag=0;window.fail=null;window.marks=[];
  window.fetch=async(_,req)=>{
    const a=JSON.parse(req.body),reply=x=>new Response(JSON.stringify(x));log.push(a);
    if(a.op==='page')return reply({status:'ok',page:'p'});
    if(a.op==='close')return reply({status:'closed'});
    if(a.op==='info')return reply({status:'ok',key:'k',kind:'photo',breaks:[],marks,times:Array.from({length:20},(_,i)=>i*500),duration:9500,geometry});
    if(lag)await sleep(lag);
    if(fail)return reply({status:fail});
    if(a.op==='check')return reply({status:'ok'});
    const c=cv.getContext('2d');c.fillStyle='hsl('+a.index*17+' 80% 50%)';c.fillRect(0,0,640,400);
    return new Response(await new Promise(r=>cv.toBlob(r,'image/jpeg')),{headers:{'Content-Type':'application/octet-stream'}});
  };
  window.box={bounds:[0,0,1280,800],window:[100,100,903,701],identity:'w',scale:100,pixels:[640,400]};
  window.reads=()=>log.filter(a=>a.op==='read').length;
  window.shown=()=>RecordScenes.selectedFrame('nle-media')?.index??null;
  window.image=()=>document.querySelector('#nle-media img');
  window.open=async(m,geo={},draw=()=>{})=>{
    marks=m;window.geometry=geo;log.length=0;fail=null;lag=0;window.calls=[];window.adapter=null;
    window.view={events:m.map((_,i)=>({i,t:i+1})),rows:[],selected:new Set([0]),screen:{x:0,y:0,w:1280,h:800}};
    const say=name=>(...a)=>{calls.push([name,...a.map(x=>Array.isArray(x)?x.length:x)]);if(name==='clear')window.tools?.reset();};
    RecordScenes.mount('nle-media',{action:'demo',seq:1},view,{original:m.map((_,i)=>i)},true,{ready(a){adapter=a;draw();},
      show:say('show'),strip:say('strip'),clear:say('clear'),missing:say('missing'),reopened(){calls.push(['reopened']);draw();}});
    if(!document.hidden)await until(()=>adapter);
  };
  window.said=name=>calls.filter(c=>c[0]===name).map(c=>c[1]);
}"""


@pytest.fixture(scope="module")
def browser_page():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as pw:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        if not edge.exists() and not Path(pw.chromium.executable_path).exists():
            pytest.skip("Requires headless browser")
        browser = pw.chromium.launch(executable_path=str(edge) if edge.exists() else None)
        page = browser.new_page(viewport={"width": 900, "height": 700})
        page.set_default_timeout(8000)
        page.route("**/*", lambda r: r.abort())
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for name in ("record_review", "record_scenes", "record_scene_tools"):
            page.add_script_tag(path=str(ROOT / "frontend" / (name + ".js")))
        yield page
        browser.close()
        assert errors == []


@pytest.fixture
def page(browser_page):
    browser_page.evaluate(SETUP)
    browser_page.evaluate("window.real=" + REAL)
    return browser_page


def test_an_input_without_a_photo_only_empties_the_big_photo(page):
    """사진 없는 입력을 고르면 사진 줄과 세션까지 닫혀, 줄이 바뀌고 다시 다 읽었다. 첫 입력이 그러면 아예 안 열렸다."""
    out = page.evaluate("""async()=>{
      await open(['outside',4,'unknown',8]);
      adapter.seek(0);
      await until(()=>said('strip').at(-1)===12);
      const first=[image().hidden,shown(),said('missing').at(-1),said('show').length];
      adapter.seek(1); await until(()=>shown()===4);
      adapter.seek(2); const blank=[image().hidden,shown(),said('missing').at(-1)];
      await until(()=>log.some(a=>a.op==='check'));                 // 비워 둔 동안에도 신호는 이어진다
      adapter.seek(1); await until(()=>shown()===4);
      adapter.seek(null); const added=said('missing').at(-1);
      adapter.seek(2,4600); await until(()=>shown()===9);            // 다음 입력 전까지는 그 시각의 스크린샷이 있다
      return {first,blank,added,clears:said('clear').length,closed:log.filter(a=>a.op==='close').length,
        tickets:new Set(log.filter(a=>a.ticket).map(a=>a.ticket)).size};
    }""")
    assert out["first"] == [True, None, "선택한 화면 밖", 0]
    assert out["blank"] == [True, None, "입력 화면을 확인할 수 없습니다."]
    assert out["added"] == "새 동작에는 장면이 없습니다."
    assert (out["clears"], out["closed"], out["tickets"]) == (0, 0, 1)


def test_a_failed_read_says_why_and_rests(page):
    """재생은 화면 갱신마다 사진을 청한다. 실패해도 1.5초에 50번 묻지 않고, 까닭을 알리고, 풀리면 다시 연다."""
    out = page.evaluate("""async()=>{
      let slot=0;const draw=()=>adapter.seek(slot);
      await open([0,2,4,6],{},draw); await until(()=>said('strip').at(-1)===12);
      const before=reads(); fail='running';
      for(const end=Date.now()+1200;Date.now()<end;await new Promise(requestAnimationFrame))adapter.seek(0,(slot=1,Date.now()%9000));
      const tries=reads()-before,why=said('missing').at(-1);
      slot=3; fail=null; await until(()=>shown()===6);
      return {tries,why,reopened:said('reopened').length};
    }""")
    assert out["tries"] == 1 and "실행 중" in out["why"] and out["reopened"] == 1


def test_reopening_redraws_at_the_time_line(page):
    """창을 가렸다 되살리면 목록에서 고른 입력이 아니라 타임라인의 자리로 돌아간다. 가려진 채 준비돼도 보이면 열린다."""
    out = page.evaluate("""async()=>{
      const draw=()=>adapter.seek(0,3000);
      await open([0,8],{},draw); await until(()=>shown()===6);
      hide(true); const hidden=shown(); hide(false); await until(()=>said('reopened').length); await until(()=>shown()!==null);
      const back=shown();
      adapter.suspend(); adapter.resume(); await until(()=>shown()!==null); const resumed=shown();
      await RecordScenes.pageReady(); hide(true); open([0,8],{},draw); await until(()=>adapter); await sleep(60);
      const asleep=reads(); hide(false); await until(()=>shown()!==null);
      return {hidden,back,resumed,asleep,late:shown()};
    }""")
    assert out == {"hidden": None, "back": 6, "resumed": 6, "asleep": 0, "late": 6}


def test_scrubbing_keeps_changing_the_photo(page):
    """사진 읽기가 시간 선보다 느려도 받은 사진을 보이고 최신 것을 이어 읽는다. 늦은 사진이 새 사진을 덮지는 않는다."""
    out = page.evaluate("""async()=>{
      await open([0]); adapter.seek(0); await until(()=>said('strip').at(-1)===12);
      lag=100; log.length=0; const srcs=[]; image().addEventListener('load',()=>srcs.push(log.filter(a=>a.op==='read').length));
      const start=performance.now();
      while(performance.now()-start<1500){adapter.seek(0,Math.min(9400,(performance.now()-start)*6.4));await new Promise(requestAnimationFrame);}
      adapter.seek(0,9500); await until(()=>shown()===19);
      const order=log.filter(a=>a.op==='read').map(a=>a.index);
      return {shown:srcs.length,sorted:order.every((n,i)=>!i||n>=order[i-1]),last:order.at(-1)};
    }""")
    assert out["shown"] >= 6 and out["sorted"] and out["last"] == 19


def test_the_click_mark_needs_to_know_which_monitor(page):
    out = page.evaluate("""async()=>{
      const ask=async(m,geo,screen)=>{await open(m,geo,()=>adapter.seek(0));view.screen=screen;await until(()=>shown()!==null);return adapter.unplaced;};
      return [await ask([0,1],{},{x:0,y:0,w:1280,h:800}),await ask([0,1],{},{x:0,y:0,w:2560,h:800}),
        await ask([0,'outside'],{},{x:0,y:0,w:1280,h:800}),await ask([0,1],{0:box},{x:0,y:0,w:2560,h:800})];
    }""")
    assert out == [False, True, True, False]


TOOLS = r"""async()=>{
  const $=id=>document.getElementById(id),make=(p,tag,c='',text='')=>{const e=document.createElement(tag);e.className=c;e.textContent=text;p.append(e);return e;};
  const button=(p,text,fn)=>{const b=make(p,'button','',text);b.onclick=fn;return b;};
  window.pos=null;await open([14,18],{14:box},()=>adapter.seek(0,pos));
  window.moved=[];window.asked=0;window.edit={actionId:'demo',action:{},recordEditContext:{}};
  const event={i:0,t:65.3,x:400,y:300};
  window.app={...real,_editingAction:edit,_recEdit:{},_recEditDirty:()=>false,appState:{cycles:[{name:'가',actions:['demo']}]},
    confirmDialog:async()=>{asked++;hide(true);await sleep(20);hide(false);await until(()=>shown()!==null);return true;},
    openConditionModal(){$('condition-modal').style.display='flex';},closeConditionModal(){}};
  window.RehearsalData={sceneCall:async(op,a)=>({context:{context:{}},draft:{slot:0}})[op]??{status:'ok',tested:a.last-a.first+1,gaps:[],
    rows:Array.from({length:a.last-a.first+1},(_,i)=>({index:a.first+i,pts:(a.first+i)*500,new:{visible:a.first+i>=13}}))}};
  window.sent=[];const call=adapter.call;adapter.call=(op,a,r)=>{sent.push([op,a]);return call(op,a,r);};
  window.tools=RecordSceneTools({app,edit,scenes:RecordScenes,overlay:$('overlay'),program:$('program'),tag:$('tag'),side:$('side'),
    fmt:t=>t.toFixed(1)+'초',make,button,tr:s=>s,pause(){},monitor(){},move:p=>moved.push(p),
    read:()=>({event,i:0,source:adapter,slot:0,click:true,paired:false})});
  window.press=async text=>{[...document.querySelectorAll('#side button,h4 button')].find(b=>b.textContent===text).click();await sleep(30);};
  window.note=()=>document.querySelector('.nle-note').textContent;
  window.drag=(a,b)=>{const o=$('overlay'),r=o.getBoundingClientRect();o.setPointerCapture=()=>{};
    const fire=(type,p)=>o.dispatchEvent(new PointerEvent(type,{button:0,pointerId:1,clientX:r.left+p[0],clientY:r.top+p[1]}));
    fire('pointerdown',a);fire('pointermove',b);fire('pointerup',b);};
  await until(()=>shown()===14);
}"""


def test_wait_region_returns_to_the_input_and_stays_inside_the_window(page):
    page.evaluate(TOOLS)
    out = page.evaluate("""async()=>{
      pos=8000; adapter.seek(0,8000); await until(()=>shown()===16);     // 시간 선을 뒤로 이동해 다른 순간을 보는 중
      await press('대기 영역'); await until(()=>note()); const home=[shown(),note()];
      drag([10,10],[200,200]); const outside=note();
      drag([60,60],[639,399]); const drawn=note();                     // 앞 창과 스크린샷 밖에서 놓음
      await press('이미지 검사'); await until(()=>note().includes('첫 일치'));
      return {home,outside,drawn,rect:sent.find(x=>x[0]==='scan')[1].new,times:note()};
    }""")
    assert out["home"] == [14, "기다릴 부분을 드래그하세요."]
    assert "앞에 있던 창 안에서" in out["outside"]
    assert "비교합니다" in out["drawn"]
    from backend.rehearsal_compare import wait_region_allowed
    geom = page.evaluate("box")
    assert out["rect"][:2] == [60, 60] and out["rect"][2] >= 450 and out["rect"][3] >= 349
    assert wait_region_allowed(geom, out["rect"], [])
    # 두 시각 모두 녹화 때 시각: 첫 입력(1초)의 사진이 14번(7.0초)이라 0초 = 6.0초 자리다. 편집한 시각 65.3초는 섞지 않는다.
    assert re.search(r"첫 일치 0\.5초 · 선택한 입력 1\.0초", out["times"]), out["times"]
    # 확인 창이 떠 있는 동안 창을 최소화했다 되돌려도 조건 창으로 이어 간다.
    page.evaluate("press('대기 초안')")
    page.wait_for_function("document.querySelector('#condition-modal').style.display==='flex'")
    assert page.evaluate("[asked,app._recordWaitDraft.at]") == [1, 0]


def test_an_unanswered_shared_move_is_marked_pending(page):
    page.evaluate(TOOLS)
    out = page.evaluate("""async()=>{
      app.appState.cycles.push({name:'나',actions:['demo']});
      const pending=()=>app._recEdit.sceneChoicePending,seen=[];
      const ask=()=>drag([200,150],[260,200]);
      ask(); seen.push(pending()); await press('모두 적용'); seen.push(pending(),moved.length);
      ask(); seen.push(pending()); tools.reset(); seen.push(pending());
      app._recEditDirty=()=>true; ask(); seen.push(pending()); await press('이 사용처에만'); seen.push(pending(),note());
      app._recEditDirty=()=>false; ask(); await press('이 사용처에만'); await until(()=>asked&&note()); // 확인하는 동안 최소화했다 되돌림
      return [...seen,note()];
    }""")
    assert out == [True, False, 1, True, False, True, False, "먼저 저장하고 다시 여세요.", "장면을 다시 확인하세요."]


def test_uses_have_the_numbers_of_the_list_and_count_trigger_runs(page):
    """칸의 번호가 목록 번호와 달랐고(#3인데 목록은 2번), 트리거의 '액션 실행'은 세지 않아 묻지 않고 옮겼다."""
    page.evaluate(TOOLS)
    out = page.evaluate("""async()=>{
      const choices=()=>[...document.querySelectorAll('.nle-note select option')].map(o=>o.textContent);
      const use={type:'trigger',after_trigger:'sequence',sequence_tasks:[{target_type:'action',target_id:'demo'}]},end={type:'trigger_end'},row={action_id:'demo'};
      const s=app.appState,ask=()=>{moved.length=0;tools.reset();drag([200,150],[260,200]);return [choices(),note().split(' · ')[1]??'',moved.length];};
      s.cycles=[{name:'주문',actions:[{type:'trigger'},end,row,{type:'record_group_start'},row]}]; const rows=ask();
      s.cycles=[{name:'가',actions:[row]},{name:'나',actions:[use,end]}]; const trigger=ask();
      s.cycles=[{name:'가',actions:[row,{type:'trigger',after_trigger:'resume',sequence_tasks:use.sequence_tasks}]}]; const stale=ask();
      s.cycles=[{name:'가',actions:[row]}]; s.global_sequence=[{type:'cycle'},{...use,after_trigger:'resume',not_detected_action:'sequence'}]; const flow=ask();
      s.cycles=[{name:'가',actions:[use,{type:'trigger',target_type:'action',action_id:'demo'}]}]; s.global_sequence=[]; const only=ask();
      return {rows,trigger,stale,flow,only};
    }""")
    assert out["rows"][0] == ["주문 #2", "주문 #3"]
    assert out["trigger"][0] == ["가 #1"] and out["trigger"][1].startswith("가 #1 / 나 #1") and out["trigger"][2] == 0
    assert out["stale"] == [[], "", 1]                      # 쓰지 않는 옛 설정은 세지 않는다
    assert out["flow"][0] == ["가 #1"] and "전체 실행 #2" in out["flow"][1]
    assert out["only"][0] == [] and out["only"][2] == 0      # 사본을 이을 줄이 없으면 '모두 적용'만


def test_one_use_copy_names_the_input_without_a_mock_run(page):
    page.evaluate(TOOLS)
    out = page.evaluate("""async()=>{
      app.appState.cycles.push({name:'나',actions:[{type:'trigger'},{type:'trigger_end'},'demo']});
      app.confirmDialog=async()=>{asked++;return false;};
      drag([200,150],[260,200]); document.querySelector('.nle-note select').selectedIndex=1; await press('이 사용처에만'); await sleep(50);
      return {asked,ops:sent.map(x=>x[0]),args:sent.at(-1)[1]};
    }""")
    assert out["asked"] == 1 and out["ops"] == ["context", "draft"]
    assert {k: out["args"][k] for k in ("scope", "step", "action", "slot", "only")} == {
        "scope": {"cycle": 1}, "step": 2, "action": "demo", "slot": 0, "only": True}


@pytest.mark.parametrize("cycle,step,why", [({}, {"loop_mode": "count", "loop_count": 3}, "반복하도록 설정한"), ({"action_order_str": "2-1"}, {}, "사용자 지정 순서")])
def test_a_row_that_cannot_be_split_is_refused_before_the_picture(page, cycle, step, why):
    """되풀이 줄은 조건 창에서 그림까지 찍은 뒤 저장할 때에야 거절됐다."""
    page.evaluate(TOOLS)
    out = page.evaluate("""async([cycle,step])=>{
      app.appState.cycles=[{name:'가',actions:[{action_id:'demo',...step}],...cycle}];
      await press('대기 영역'); await until(()=>note()); drag([60,60],[300,200]);
      await press('이미지 검사'); await until(()=>note().includes('첫 일치')); await press('대기 초안'); await sleep(50);
      return {note:note(),asked,open:document.querySelector('#condition-modal').style.display,warning:!!document.querySelector('.nle-note.warning')};
    }""", [cycle, step])
    assert why in out["note"] and out["warning"] and out["asked"] == 0 and out["open"] == "none"
