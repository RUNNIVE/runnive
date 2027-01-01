# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import base64
import os
import re
import pytest

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "frontend"


@pytest.fixture
def editor_url():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    class Editor(BaseHTTPRequestHandler):
        def do_GET(self):
            html=(F/"index.html").read_text(encoding="utf8")
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(re.sub(r"<script\b.*?</script>", "", html, flags=re.S).encode())
    with ThreadingHTTPServer(("127.0.0.1",0),Editor) as server:
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            worker.join()


def test_modes_and_local_edits(editor_url):
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as pw:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        browser = pw.chromium.launch(executable_path=str(edge) if edge.exists() else None)
        page = browser.new_page(viewport={"width":1440,"height":940})
        page.set_default_timeout(4500)
        # local icon masks only.
        def route_asset(route):
            if route.request.url==editor_url:
                return route.continue_()
            name = route.request.url.rsplit("/",1)[-1]
            file = F/"icons"/name
            if re.fullmatch(r"[a-z0-9-]+\.(svg|png)", name) and file.is_file():
                route.fulfill(path=file)
            else:
                route.abort()
        page.route("**/*",route_asset)
        errors = []
        page.on("pageerror",lambda e: errors.append(str(e)))
        page.goto(editor_url)
        page.add_style_tag(path=str(F/"style.css"))
        for name in ("record_review", "record_scenes", "record_practice", "record_scene_tools", "record_timeline"):
            page.add_script_tag(path=str(F/(name+".js")))
        source = (F/"main.js").read_text(encoding="utf8")
        page.add_script_tag(content=source[source.index("class ApiClient"):source.index("\nconst api = new ApiClient();")]+"""
        window.api=Object.create(ApiClient.prototype);
        window.esc=RecordReview.escHtml;
        api.appState={opened_seq:1,cycles:[{actions:['demo']}]};
        api.appSettings={};
        api.post=async (url,data)=>{if(url!=='settings/app')throw Error(url);return {status:'ok'}};
        window.showEditor=(n=18)=>{
          const buttons=Array.from({length:n},(_,i)=>['left','move','drag','drag_end','key_down','key_up','scroll_down','right','move'][i%9]);
          const action={type:'record',buttons,keys:buttons.map(x=>x.startsWith('key')?'enter':''),
            durations:buttons.map(x=>x==='drag'?800:0),
            coords:buttons.map((_,i)=>[130+i*47,140+(i*137)%390]),intervals:buttons.map((_,i)=>[1.5,.7,0,1,.8,.5,.6,2,.7][i%9]*(n<6000?1:[.2,1,2,.45,1][Math.floor(i/300)%5])+(n===6000&&i%900===8?120:0))};
          api._editingAction={action,actionId:'demo',recordEditContext:{opened_seq:1,macro_fingerprint:'before'}};
          const modal=document.querySelector('#action-edit-modal');
          modal.querySelector('.modal-content').classList.add('rec-edit-workspace');
          document.getElementById('edit-action-type').textContent='화면 녹화';
          api._renderTypeSpecificUI(action);
          modal.style.display='flex';
          api._attachUsageNote('demo','action-edit-modal');
        };
        """)
        page.add_script_tag(content=source[source.index("const EDIT_MODAL_IDS ="):source.index("function _attachModalGuards()")])
        # real modal baseline, no native hooks.
        page.add_script_tag(content=source[source.index("function _attachModalGuards()"):source.index("// 가장 위에 열린 모달을 ESC")])
        page.evaluate("""()=>{
          api.get=async path=>{if(path!=='state')throw Error(path);return api.appState};
          api.appState.actions={demo:{type:'record'}};
          api.appState.macro_fingerprint='before';
          api.appState.action_order=['demo','other'];
          api.appState.actions.other={type:'single',coords:[[10,20]]};
          api.stopEditorOverlay=async()=>{};
          api.notify=async msg=>{window.notice=msg};
          window.questions=[];
          api.confirmDialog=async msg=>{questions.push(msg);return false};
          document.querySelector('#action-edit-name').value='주문 확인';
          showEditor();
        }""")
        folder=ROOT/"nle-shots"
        def capture(name, element=None):
            if os.getenv("RUNNIVE_NLE_SHOTS")=="1":
                folder.mkdir(exist_ok=True)
                page.wait_for_timeout(300)
                path=folder/("v7-"+name+".png")
                if element is None:
                    page.screenshot(path=str(path))
                else:
                    session=page.context.new_cdp_session(page)
                    try:
                        png=session.send("Page.captureScreenshot", {"clip":{**element.bounding_box(),"scale":3}})
                        path.write_bytes(base64.b64decode(png["data"]))
                    finally:
                        session.detach()
        modal=page.locator("#action-edit-modal")
        content=modal.locator(".modal-content").first
        full={"x":0,"y":0,"width":1440,"height":940}
        page.wait_for_timeout(350)
        assert content.bounding_box()==full
        assert modal.locator(".modal-header .btn-primary").is_visible(), (errors, modal.locator(".modal-header").first.inner_text())
        capture("list")
        minimize=modal.get_by_role("button",name="최소화",exact=True)
        bar=page.locator(".rec-minibar")
        reopen=bar.get_by_role("button",name="다시 열기")
        page.evaluate("document.querySelector('#action-edit-name').value='주문 확인 수정'")
        minimize.click()
        assert modal.is_hidden() and "주문 확인 수정" in bar.inner_text()
        assert "저장하지 않은 변경" in bar.inner_text()
        reopen.click()
        assert page.locator(".rec-editor").is_visible()
        assert page.evaluate("RecordTimeline.dirty()")
        page.evaluate("document.querySelector('#action-edit-name').value='주문 확인'")
        assert not page.evaluate("RecordTimeline.dirty()")
        page.get_by_role("button",name="타임라인 편집",exact=True).click()
        assert page.locator(".nle").is_visible(), errors
        assert page.evaluate("""()=>{
            const el=document.querySelector('.nle-modes').getBoundingClientRect();
            return Math.abs(el.left+el.width/2-innerWidth/2)<2;
        }""")
        assert content.bounding_box()==full
        fold=page.locator(".nle-labels button")
        labels=page.locator(".nle-labels")
        assert labels.bounding_box()["width"]<=40
        for expanded in (False, True):
            assert fold.get_attribute("aria-expanded")==str(expanded).lower()
            for title in ("시간","마우스","키보드","스크롤·이동"):
                assert labels.locator(f'.ui-icon[title="{title}"]').is_visible()
            if expanded:
                assert labels.bounding_box()["width"]>80
                break
            fold.click()
        assert "타임라인" not in page.locator(".nle-bar").inner_text()
        page.locator(".nle-list button").nth(2).click()
        assert page.evaluate("[...api._recEdit.view.selected]")==[2,3]
        assert page.locator(".nle-list button small").nth(3).inner_text()=="4"
        assert "0.8초" in page.locator(".nle-list button").nth(2).inner_text()
        assert page.locator(".nle-scenes").is_hidden()
        assert page.locator(".nle-side").get_by_label("끝 X").is_visible()
        page.locator(".nle-help").click()
        assert page.locator(".nle-tips").is_visible()
        page.locator(".nle-help").click()
        page.locator(".nle-track canvas").hover()
        page.keyboard.down("Control")
        page.mouse.wheel(0,-120)
        page.keyboard.up("Control")
        page.wait_for_function("document.querySelector('.nle-bar input').valueAsNumber>0")
        page.locator(".nle-bar").get_by_role("button",name="전체 보기",exact=True).click()
        assert page.locator(".nle-bar input").input_value()=="0"
        page.keyboard.press("Delete")
        assert page.evaluate("api._recEdit.original.length")==16
        page.locator(".nle-list button").nth(4).click()
        before=page.locator(".nle-readout").inner_text()
        selected=page.evaluate("[...api._recEdit.view.selected]")
        minimize.click()
        assert "저장하지 않은 변경" in bar.inner_text()
        capture("minimized")
        assert not page.evaluate("window.dispatchEvent(new Event('beforeunload',{cancelable:true}))")
        bar.get_by_role("button",name="닫기").click()
        assert page.evaluate("questions.length")==1 and bar.is_visible()
        page.evaluate("api.openEditActionModal(1,true)")
        assert page.evaluate("questions.length")==2
        assert bar.is_hidden()
        assert page.locator(".nle").is_visible()
        assert page.locator(".nle-readout").inner_text()==before
        assert page.evaluate("[...api._recEdit.view.selected]")==selected
        page.keyboard.press("Control+z")
        assert page.evaluate("api._recEdit.original.length")==18
        page.keyboard.press("Control+y")
        assert page.evaluate("api._recEdit.original.length")==16
        page.keyboard.press("Control+z")
        page.get_by_role("button",name="목록 편집",exact=True).click()
        assert page.locator(".rec-editor").is_visible()
        page.get_by_role("button",name="타임라인 편집",exact=True).click()
        page.locator(".nle-list button").nth(2).click()
        assert fold.get_attribute("aria-expanded")=="true"
        fold.click()
        page.evaluate("""()=>{
            window.ornelSessionProtocols=()=>['test'];
            const pixels=document.createElement('canvas');
            pixels.width=1024; pixels.height=640;
            const ctx=pixels.getContext('2d');
            api.appState.cycles=[{name:'주문',actions:[{action_id:'demo'}]}];
            window.RehearsalData={sceneCall:async(op,args)=>{
                if(op==='context')return {context:{}};
                if(op!=='scan')throw Error(op);
                return {tested:args.last+1,rows:Array.from({length:args.last+1},(_,index)=>({index,pts:times[index],new:{visible:!window.noMatch && (!window.visible || window.visible.includes(index))}}))};
            }};
            const times=api._recEdit.view.events.map(e=>Math.round(e.t*1000)+5000);
            window.fetch=async (_,req)=>{
                const {op,index}=JSON.parse(req.body);
                if(op==='close')window.released=true;
                if(op==='read'){
                    ctx.fillStyle='#eef2f7';ctx.fillRect(0,0,1024,640);
                    ctx.fillStyle='#172c4c';ctx.fillRect(0,0,1024,72);
                    ctx.font='bold 26px sans-serif';ctx.fillStyle='white';ctx.fillText('RUNNIVE   /   Orders',40,45);
                    ctx.fillStyle='#142d50';ctx.fillText('주문 내역',45,137);
                    ctx.font='20px sans-serif';
                    for(let i=0;i<6;i++){
                        const y=176+i*70;
                        ctx.fillStyle=i===index%6?'#d4e5ff':'white';ctx.fillRect(42,y,940,64);
                        ctx.fillStyle='#243850';ctx.fillText('ORD-2026-00'+(i+1),65,y+40);
                        ctx.fillText('샘플 주문  '+(i+1),396,y+40);
                        ctx.fillText(i===index%6?'선택됨':'대기',820,y+40);
                    }
                    return new Response(await new Promise(r=>pixels.toBlob(r,'image/jpeg')),{headers:{'Content-Type':'application/octet-stream'}});
                }
                return new Response(JSON.stringify({status:'ok',page:'test',times,marks:times.map((_,i)=>i),
                    kind:'photo',duration:times.at(-1),key:'test',breaks:[],geometry:Object.fromEntries([0,7].map(i=>[i,{bounds:[0,0,1024,640],window:[0,0,1024,640],identity:"demo",scale:125,pixels:[1024,640]}]))}));
            };
        }""")
        page.get_by_role("button",name="목록 편집",exact=True).click()
        page.get_by_role("button",name="타임라인 편집",exact=True).click()
        page.locator(".nle-list button").nth(2).click()
        page.wait_for_function("document.querySelector('#nle-media img')?.naturalWidth===1024")
        page.wait_for_function("document.querySelector('.nle-track canvas').dataset.samples==='12'")
        page.evaluate("window.released=false")
        minimize.click()
        page.wait_for_function("window.released && !document.querySelector('.nle-track canvas').dataset.samples")
        reopen.click()
        page.wait_for_function("document.querySelector('.nle-track canvas').dataset.samples==='12'")
        assert page.evaluate("[...api._recEdit.view.selected]")==[2,3]
        def gesture(start,end):
            rect=page.locator(".nle-stage canvas").bounding_box()
            scale=min(rect["width"]/1024,rect["height"]/640)
            def point(p):
                return rect["x"]+rect["width"]/2+(p[0]-512)*scale,rect["y"]+rect["height"]/2+(p[1]-320)*scale
            page.mouse.move(*point(start))
            page.mouse.down()
            page.mouse.move(*point(end),steps=5)
            page.mouse.up()
        # Claude Code (2026-12-22): 대기를 늘리면 다음 입력 직전 장면에서 기다린다. 전에는 아직 안 한 입력의 뒤 장면이 나왔다.
        page.locator(".nle-list button").nth(2).click()
        page.locator(".nle-fields label",has_text="앞 대기").locator("input").fill("9")
        page.keyboard.press("Tab")
        strip=page.locator(".nle-track canvas").bounding_box()
        whole=page.evaluate("api._recEdit.view.events.at(-1).waitEnd")
        page.mouse.click(strip["x"]+strip["width"]*9/whole,strip["y"]+strip["height"]*.3)
        page.wait_for_function("RecordScenes.selectedFrame('nle-media')?.index===2")
        assert page.locator(".nle-readout").inner_text().startswith(("8.9초","9초","9.1초"))
        page.keyboard.press("Control+z")
        assert page.evaluate("api._recEdit.view.events[2].t")<3
        page.locator(".nle-list button").nth(2).click()
        # Claude Code (2026-12-22): 창을 최소화했다 되살리거나 신호가 늦어 사진이 닫혀도 타임라인에서 다시 열려야 한다.
        hide="""on=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>on});
            document.dispatchEvent(new Event('visibilitychange'));}"""
        page.evaluate(hide,True)
        page.wait_for_function("!document.querySelector('.nle-track canvas').dataset.samples")
        page.evaluate(hide,False)
        page.wait_for_function("document.querySelector('.nle-track canvas').dataset.samples==='12'")
        page.evaluate("document.querySelector('#nle-media details').open=false")    # the watchdog closes it like this
        page.wait_for_function("!document.querySelector('.nle-track canvas').dataset.samples")
        page.locator(".nle-list button").nth(1).click()
        page.locator(".nle-list button").nth(2).click()
        page.wait_for_function("document.querySelector('.nle-track canvas').dataset.samples==='12'")
        # Hidden while minimized: showing the window again must not open the photos behind the chip.
        minimize.click()
        page.wait_for_function("!document.querySelector('.nle-track canvas').dataset.samples")
        page.evaluate(hide,True); page.evaluate(hide,False)
        page.wait_for_timeout(200)
        assert not page.evaluate("document.querySelector('#nle-media details').open")
        reopen.click()
        page.wait_for_function("document.querySelector('.nle-track canvas').dataset.samples==='12'")
        area=page.locator(".nle-area")
        area.click()
        assert "다른 입력" in page.locator(".nle-note").inner_text()
        # Claude Code (2026-12-22): 창 기준 좌표로 바꾼 녹화는 사진 위 자리를 알 수 없다. 엉뚱한 곳에 클릭 표시를 그리지 않는다.
        painted="""()=>{const c=document.querySelector('.nle-stage canvas');
            return c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v)}"""
        page.locator(".nle-list button").first.click()
        page.wait_for_function("RecordScenes.geometry('nle-media')?.index===0")
        assert page.evaluate(painted)
        page.evaluate("api._editingAction.action.coord_space='relative'")
        page.locator(".nle-list button").nth(1).click()
        page.locator(".nle-list button").first.click()
        page.wait_for_function("RecordScenes.geometry('nle-media')?.index===0")
        assert not page.evaluate(painted)
        area.click()
        assert "창 기준" in page.locator(".nle-note").inner_text()
        page.evaluate("delete api._editingAction.action.coord_space")
        page.locator(".nle-list button").first.click()
        page.wait_for_function("RecordScenes.geometry('nle-media')?.index===0")
        gesture((130,140),(280,230))
        assert abs(page.evaluate("api._recEdit.view.events[0].x")-280)<3
        capture("point")
        page.keyboard.press("Control+z")
        assert page.evaluate("api._recEdit.view.events[0].x")==130
        page.evaluate("api.appState.cycles.push({name:'공유',actions:[{action_id:'demo'}]})")
        gesture((130,140),(320,210))
        assert "공유 #1" in page.locator(".nle-note").inner_text()
        assert page.locator(".nle-note").get_by_text("이 사용처에만").is_visible()
        assert page.evaluate("api._recEdit.view.events[0].x")==130
        page.locator(".nle-note").get_by_text("모두 적용").click()
        assert abs(page.evaluate("api._recEdit.view.events[0].x")-320)<3
        page.keyboard.press("Control+z")
        page.evaluate("api.appState.cycles.pop()")
        page.locator(".nle-list button").nth(5).click()
        page.wait_for_function("RecordScenes.geometry('nle-media')?.index===7")
        # Leave a real unsaved edit in place during condition cancellation.
        page.locator(".nle-side").get_by_label("X",exact=True).fill("480")
        page.keyboard.press("Tab")
        assert page.evaluate("api._recEditDirty()")
        area.click()
        gesture((60,182),(300,228))
        note=page.locator(".nle-note")
        page.evaluate("window.noMatch=true")
        note.get_by_text("이미지 검사").click()
        assert "찾지 못함" in note.inner_text()
        assert not note.get_by_text("대기 초안").count()
        page.evaluate("window.noMatch=false")
        area.click()
        gesture((60,182),(300,228))
        note.get_by_text("이미지 검사").click()
        assert "직전" in note.inner_text() and not note.get_by_text("대기 초안").count()
        assert page.locator(".nle-side .nle-note").is_visible()
        capture("blocked")
        for visible in ([1,2,3,4,5,6,7],[1,2,3,4,6,7]):
            page.evaluate("v=>window.visible=v",visible)
            area.click()
            gesture((60,182),(300,228))
            note.get_by_text("이미지 검사").click()
            if len(visible)==7:
                assert not note.get_by_text("대기 초안").count()
        assert "오판 후보" in note.inner_text()
        assert "5.9초" in note.inner_text()
        assert note.get_by_label("추가할 곳").is_visible()
        assert note.get_by_text("외 2개").is_visible()
        capture("region")
        page.set_viewport_size({"width":1100,"height":820})
        page.wait_for_timeout(220)
        capture("wait-narrow")
        assert note.locator("summary").is_visible()
        assert page.locator(".nle-side").evaluate("""side=>{
            const rect=side.getBoundingClientRect();
            const times=side.querySelector('.nle-fields label:last-child').getBoundingClientRect();
            const draft=side.querySelector('.nle-destination button').getBoundingClientRect();
            return times.top>rect.top && draft.bottom<=rect.bottom;
        }""")
        note.locator("summary").click()
        assert note.locator("details button").count()==2
        assert page.locator(".nle-side").evaluate("""e=>{
            e.scrollTop=e.scrollHeight;
            const bottom=e.scrollTop;
            e.scrollTop=0;
            return e.scrollTop===0 && (bottom>0 || e.scrollHeight<=e.clientHeight+1)
        }""")
        note.locator("summary").click()
        page.set_viewport_size({"width":1440,"height":940})
        page.evaluate("document.documentElement.dataset.theme='dark'")
        capture("region-dark")
        note.locator("button").first.click()
        page.wait_for_function("RecordScenes.selectedFrame('nle-media')?.index===1")
        page.evaluate("""()=>{
            window.calls=[];
            api.confirmDialog=async()=>true;
            api.saveActionEdit=async()=>{calls.push("edit");return true};
            api.post=async(route,payload)=>{calls.push([route,payload]);return {status:'added',index:0}};
            api.getAppState=async()=>{};
            api.closeActionEditModal=()=>{window.closedEdit=true};
            api.refreshOcrKoreanHints=()=>{};
            api.applyDefaultJudgeExecutors=()=>{};
            api.setAgentConditionFields=()=>{};
            api.updateCondCostHint=()=>{};
        }""")
        note.get_by_text("대기 초안").click()
        dialog=page.locator("#condition-modal")
        page.wait_for_function("document.querySelector('#condition-modal').style.display==='flex'")
        assert page.evaluate("calls")==[]
        assert page.locator("#nle-media img").is_hidden()
        dialog.get_by_role("button",name="취소",exact=True).click()
        assert dialog.is_hidden()
        assert page.evaluate("calls")==[]
        assert page.evaluate("api.appState.cycles[0].actions")==[{"action_id":"demo"}]
        assert page.evaluate("api._recEdit.view.events.length")==18
        assert page.evaluate("api._recEdit.view.events[7].x")==480
        page.keyboard.press("Control+z")
        assert not page.evaluate("api._recEditDirty()")
        page.locator(".nle-list button").nth(5).click()
        page.wait_for_function("RecordScenes.geometry('nle-media')?.index===7")
        page.evaluate("window.visible=[7]")
        area.click()
        gesture((60,182),(300,228))
        note.get_by_text("이미지 검사").click()
        note.get_by_text("대기 초안").click()
        page.wait_for_function("document.querySelector('#condition-modal').style.display==='flex'")
        page.evaluate("api._conditionImages=['live']")
        dialog.get_by_role("button",name="저장",exact=True).click()
        page.wait_for_function("window.closedEdit")
        calls=page.evaluate("calls")
        assert len(calls)==1 and calls[0][0]=="condition/add"
        assert calls[0][1]["record_wait"]==dict(cycle_index=0,step_index=0,at=7,action_id="demo",opened_seq=1,macro_fingerprint="before")
        assert calls[0][1]["images"]==["live"]
        assert dialog.is_hidden()
        page.evaluate("api.post=async()=>({status:'ok'})")
        page.evaluate("document.documentElement.dataset.theme='light'")
        page.locator(".nle-list button").nth(2).click()
        mode=page.locator(".nle-bar").get_by_text("리허설",exact=True)
        assert page.locator(".nle-caption").count()==3
        assert page.locator(".nle-side .nle-practice").is_hidden()
        assert "실제로" in page.locator(".nle-transport button").nth(1).get_attribute("title")
        mode.click()
        result=page.locator(".nle-verdict")
        assert "모의 확인됨" in result.inner_text()
        capture("playing")
        page.locator(".nle-practice").get_by_role("button",name="여기까지").click()
        page.locator(".nle-practice").get_by_role("button",name="한 단계 더").click()
        assert page.evaluate("api._recEdit.view.selected.has(1)")
        page.locator(".nle-list button").nth(1).click()
        xfield=page.locator(".nle-side").get_by_label("X",exact=True)
        xfield.fill("800")
        page.keyboard.press("Tab")
        page.locator(".nle-practice").get_by_role("button",name="처음부터").click()
        page.wait_for_function("document.querySelector('.nle-verdict').dataset.state==='error'")
        capture("failed")
        buttons=page.locator(".nle-practice button")
        assert buttons.evaluate_all("bs=>bs.map(b=>b.title===b.ariaLabel && b.querySelector('.ui-icon') ? b.title : '')")==[
            "처음부터","이 구간 다시","여기까지","한 단계 더","실행 제외","첫 차이","전후 비교"]
        assert page.locator(".nle-practice .nle-divider").count()==2
        capture("icons",page.locator(".nle-practice"))
        fold.click()
        capture("expanded")
        fold.click()
        page.set_viewport_size({"width":1100,"height":820})
        page.wait_for_timeout(250)
        assert page.evaluate("""[...document.querySelectorAll('.nle-bar,.nle-caption,.nle-transport,.nle-side,.nle-practice')].every(e=>e.scrollWidth<=e.clientWidth+1)""")
        assert page.locator(".nle-practice button").evaluate_all(
            "bs=>new Set(bs.map(b=>b.getBoundingClientRect().top)).size===1")
        capture("narrow")
        side=page.locator(".nle-side")
        assert side.evaluate("e=>e.scrollHeight<=e.clientHeight+1"), side.evaluate(
            "e=>[e.clientHeight,e.scrollHeight,...[...e.children].map(c=>c.offsetHeight)]")
        page.set_viewport_size({"width":1440,"height":940})
        assert "녹화와 다른 곳" in result.inner_text()
        xfield.fill("177")
        page.keyboard.press("Tab")
        page.locator(".nle-practice").get_by_role("button",name="이 구간 다시").click()
        page.locator(".nle-list button").nth(1).click()
        assert "모의 확인됨" in result.inner_text()
        capture("fixed")
        page.evaluate("document.documentElement.dataset.theme='dark'")
        capture("dark")
        actions=page.locator(".nle-practice")
        actions.get_by_role("button",name="전후 비교").click()
        assert "모의 실패" in result.inner_text()
        # 첫 클릭을 잠깐 빼면 실패가 아니라 다음 입력에 '지운 입력 확인 못 함'이 붙는다(2026-12-19).
        page.locator(".nle-list button").nth(0).click()
        actions.get_by_role("button",name="실행 제외").click()
        actions.get_by_role("button",name="첫 차이").click()
        assert "삭제한 입력 확인 못 함" in result.inner_text()
        assert "모의 실패" not in result.inner_text()
        page.locator(".nle-list button").nth(0).click()
        actions.get_by_role("button",name="다시 추가").click()
        mode.click()
        page.locator(".nle-list button").nth(2).click()
        if os.getenv("RUNNIVE_NLE_SHOTS")=="1":
            folder=ROOT/"nle-shots"
            folder.mkdir(exist_ok=True)
            for theme in ("light","dark"):
                page.evaluate("t=>document.documentElement.dataset.theme=t",theme)
                page.wait_for_timeout(400)
                page.screenshot(path=str(folder/("v7-default-"+theme+".png")))
            menu=page.locator(".nle-split button").last
            menu.click()
            page.screenshot(path=str(folder/"v7-extra-menu.png"))
            menu.click()
            page.locator(".nle-list button").nth(3).click(modifiers=["Control"])
            page.locator(".nle-list button").nth(4).click(modifiers=["Control"])
            assert page.get_by_text("공통 속성 없음", exact=True).is_visible()
            page.screenshot(path=str(folder/"v7-extra-multi.png"))
        page.evaluate("document.querySelector('#nle-media details').open=false")
        page.wait_for_function("!document.querySelector('.nle-track canvas').dataset.samples")
        assert page.locator("#nle-media img").is_hidden()
        page.evaluate("window.ornelSessionProtocols=()=>[];showEditor(6000)")
        page.wait_for_function("api._recEdit.view.events.length===6000 && document.querySelector('.nle')")
        assert page.locator(".nle-list button").count()<100
        assert "1:43:30" in page.locator(".nle output").inner_text()
        rail=page.locator(".nle-track canvas")
        rail.hover(position={"x":25,"y":rail.bounding_box()["height"]*1.5/4})
        assert "개 · " in rail.get_attribute("title")
        assert page.locator(".nle-track canvas").get_attribute("data-density")=="true"
        if os.getenv("RUNNIVE_NLE_SHOTS")=="1":
            page.evaluate("document.documentElement.dataset.theme='light'")
            page.wait_for_timeout(400)
            page.screenshot(path=str(folder/"v7-extra-long.png"))
        assert page.evaluate("""() => {
            const track=document.querySelector('.nle-track canvas');
            const rect=track.getBoundingClientRect(),start=performance.now();
            for(let i=0;i<20;i++){
                const opts={clientX:rect.left+rect.width*i/20,clientY:rect.top+5,pointerId:1};
                track.dispatchEvent(new PointerEvent('pointerdown',opts));
                track.dispatchEvent(new PointerEvent('pointerup',opts));
            }
            return performance.now()-start;
        }""") < 3000
        page.locator(".nle-bar input").evaluate("e=>{e.value=e.max;e.dispatchEvent(new Event('input'))}")
        page.wait_for_function("document.querySelector('.nle-track canvas').dataset.density==='false'")
        if os.getenv("RUNNIVE_NLE_SHOTS")=="1":
            page.screenshot(path=str(folder/"v7-extra-zoom.png"))
        page.evaluate("showEditor()")
        page.wait_for_function("document.querySelector('.nle')")
        track=page.locator(".nle-track canvas").bounding_box()
        x,y=track["x"]+track["width"]*4.25/17.2,track["y"]+track["height"]*2.5/4
        # Claude Code: a press with a little hand shake must not snap the block to a new time.
        # Snap off, so any 2px move would visibly shift the time.
        snap=page.get_by_role("button",name="스냅",exact=True)
        snap.click()
        before=page.evaluate("api._recEdit.view.events.map(e=>e.t)")
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+2,y,steps=2)
        page.mouse.up()
        assert page.evaluate("api._recEdit.view.events.map(e=>e.t)")==before
        assert not page.evaluate("api._recEditDirty()")
        snap.click()
        # The first input cannot move, so letting go must put the time line back on it.
        page.locator(".nle-list button").first.click()
        first,lane=track["x"]+3,track["y"]+track["height"]*1.5/4
        page.mouse.move(first,lane); page.mouse.down(); page.mouse.move(first+80,lane,steps=3)
        assert not page.locator(".nle-readout").inner_text().startswith("0초")
        page.mouse.up()
        assert page.locator(".nle-readout").inner_text().startswith("0초")
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+track["width"]*.3/17.2,y,steps=3)
        page.mouse.up()
        assert page.evaluate("api._recEdit.view.events.slice(4,7).map(e=>Math.round(e.t*10))")==[43,51,53]
        if os.getenv("RUNNIVE_NLE_SHOTS")=="1":
            page.locator(".nle-list button").nth(2).click()
            page.screenshot(path=str(folder/"v7-extra-map.png"))
        page.locator(".nle-list button").nth(3).click()
        assert page.locator(".nle-side").get_by_text("누름 시간 (초)").is_visible()
        page.locator(".nle-side").get_by_label("누름 시간 (초)").fill("0.6")
        page.keyboard.press("Tab")
        assert page.evaluate("Math.round(api._recEdit.view.events[5].t*10)")==49
        # refuse stale restore, keep the pending draft.
        page.evaluate("""()=>{
            delete api.closeActionEditModal;
            api.confirmDialog=async()=>true;
            // Claude Code: 이 녹화와 상관없는 변경(다른 사이클 보기·설정)은 이어서 열고, 녹화·조건이 변경되면 차단한다.
            api._editingAction.stepRef={cycleIndex:0,stepIndex:0};
            api.get=async()=>({...api.appState,macro_fingerprint:'elsewhere',current_cycle_idx:3});
        }""")
        minimize.click()
        reopen.click()
        bar.wait_for(state="hidden")
        assert page.evaluate("[api._editingAction.recordEditContext.macro_fingerprint,!!api._editingAction.stepRef]")==["elsewhere",True]
        page.evaluate("""()=>{
            api.appState.macro_fingerprint='elsewhere';
            api.get=async()=>({...api.appState,macro_fingerprint:'moved',cycles:[{actions:['other','demo']}]});
        }""")
        minimize.click()
        reopen.click()
        bar.wait_for(state="hidden")
        assert page.evaluate("[api._editingAction.recordEditContext.macro_fingerprint,!!api._editingAction.stepRef]")==["moved",False]
        page.evaluate("""()=>{
            api.appState.macro_fingerprint=api._editingAction.recordEditContext.macro_fingerprint='before';
            window.notice='';
            api.get=async()=>({...api.appState,macro_fingerprint:'changed',conditions:[{name:'새 조건'}]});
        }""")
        minimize.click()
        reopen.click()
        page.wait_for_function("window.notice?.includes('변경')")
        assert modal.is_hidden()
        page.evaluate("""()=>{
            window.notice='';
            api.get=async()=>({...api.appState,macro_fingerprint:'changed',
                actions:{...api.appState.actions,demo:{type:'record',name:'수정함'}}});
        }""")
        assert bar.is_visible(), errors
        reopen.click()
        page.wait_for_function("window.notice?.includes('변경')")
        assert bar.is_visible() and modal.is_hidden()
        assert page.evaluate("api._editingAction.recordEditContext.macro_fingerprint")=="before"
        page.evaluate("api.get=async()=>({...api.appState,opened_seq:2});window.notice=''")
        reopen.click()
        page.wait_for_function("window.notice?.includes('변경')")
        page.evaluate("api.get=async()=>({...api.appState,actions:{}});window.notice=''")
        reopen.click()
        page.wait_for_function("window.notice?.includes('변경')")
        # Discard via the other-edit prompt, open a real click dialog with a stub overlay.
        page.evaluate("""async()=>{
            api.startEditorOverlay=async()=>({status:'started'});
            api.reportRequestFailure=async()=>{throw Error('editor failed')};
            await api.openEditActionModal(1,true);
        }""")
        assert bar.is_hidden()
        assert page.evaluate("api._editingAction.actionId")=="other"
        page.wait_for_timeout(300)
        assert content.bounding_box()["width"]<=651
        assert modal.locator(".modal-content > .modal-footer .btn-primary").is_visible()
        assert minimize.is_hidden()
        assert not errors, errors
        browser.close()
