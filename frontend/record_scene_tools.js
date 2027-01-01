// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// Only coordinates enter edits. No scene pixels or scan matches enter a condition.
window.RecordSceneTools=function({app,edit,scenes,overlay,program,tag,side,fmt,make,button,tr,read,move,pause,monitor}){
    const panel=make(side,'div','nle-wait');
    const title=make(panel,'h5');
    const note=make(panel,'div','nle-note');
    let waiting=false;
    panel.hidden=true;
    const unavailable=tr('창과 배율을 확인할 수 없어 좌표를 직접 입력해야 합니다.');
    const relative=()=>edit.action.coord_space==='relative';
    const relativeNote=tr('창 기준 좌표로 변경한 녹화라 스크린샷에서 위치를 선택할 수 없습니다. 클릭 위치는 X·Y 입력란에서, 기다릴 이미지는 조건 만들기에서 선택하세요.');
    const error=tr('장면을 다시 확인하세요.');
    const rec=app._recEdit;
    let gesture,region,box,version=0;
    const area=button(tag.parentNode,'대기 영역',async()=>{
        const cancel=region;
        reset();pause();monitor();
        if(cancel)return;
        waiting=true;
        if(relative())return message(relativeNote);
        if(!geometry()&&!await home())return;
        // Claude Code: 대기 영역에는 좌표를 적을 칸이 없다 - 할 수 있는 일을 알린다.
        if(!geometry())return message(tr('이 장면에서는 앞에 있던 창을 확인할 수 없어 영역을 선택할 수 없습니다. 다른 입력의 장면을 선택하거나 다시 녹화하세요.'));
        region=true;
        area.setAttribute('aria-pressed','true');
        message(tr('기다릴 부분을 드래그하세요.'));
    });
    area.classList.add('nle-area');
    // Claude Code: 글자만 있으면 단추인지 모른다 - 다른 도구 단추처럼 아이콘을 붙인다.
    const mark=document.createElement('i');
    mark.className='ui-icon ui-icon-region';
    mark.setAttribute('aria-hidden','true');
    area.prepend(mark);
    area.title=tr('장면에서 기다릴 영역 선택');
    // 시간 선을 옮겼거나 오판 후보를 보는 중이면 다른 순간의 사진이 떠 있다. 고른 입력의 사진으로 돌아가 다 열릴 때까지 기다린다.
    async function home(){
        const {source,slot}=read(),want=source?.marks[slot],key=version,until=Date.now()+3000;
        const settled=()=>scenes.selectedFrame('nle-media')?.index===want;
        if(slot==null||!Number.isInteger(want)||settled())return true;
        source.seek(slot);
        while(key===version&&!settled()&&Date.now()<until)await new Promise(requestAnimationFrame);
        return key===version;
    }
    function message(text,warning=false){
        rec.sceneChoicePending=false;
        panel.hidden=!text;
        title.textContent=waiting?tr('대기 영역'):tr('클릭 위치');
        note.classList.toggle('warning',warning);
        note.replaceChildren();
        if(text){
            make(note,'p','',text);
            requestAnimationFrame(()=>{if(!panel.hidden)side.scrollTop=side.scrollHeight;});
        }
    }
    function reset(){
        version++;waiting=false;gesture=region=box=null;message('');
        area.setAttribute('aria-pressed','false');
    }
    function geometry(){
        const {source,slot}=read();
        const g=scenes?.geometry('nle-media');
        if(!g?.identity||!(g.scale>0)||g.action!==edit.actionId||slot==null||
            g.index!==source?.marks[slot]||edit.action.coord_space==='relative')return;
        if(![g.bounds,g.window].every(v=>Array.isArray(v)&&v.length===4&&v.every(Number.isFinite)&&v[2]>v[0]&&v[3]>v[1]))return;
        const [w,h]=g.pixels||[];
        const image=program.querySelector('.scene-stage img:not([hidden]),.scene-stage video:not([hidden])');
        if(!image||!w||!h||w!==(image.videoWidth||image.naturalWidth)||h!==(image.videoHeight||image.naturalHeight))return;
        const rect=overlay.getBoundingClientRect(),s=Math.min(rect.width/w,rect.height/h);
        const x=rect.left+(rect.width-w*s)/2,y=rect.top+(rect.height-h*s)/2;
        return {...g,box:[x,y,x+w*s,y+h*s]};
    }
    function location(g,e){
        const [x,y,u,v]=g.box,[l,t,r,b]=g.bounds,[a,c,d,f]=g.window;
        const dx=(e.clientX-x)/(u-x),dy=(e.clientY-y)/(v-y);
        const point=[l+Math.floor(dx*(r-l)),t+Math.floor(dy*(b-t))];
        if(!(dx>=0&&dx<1&&dy>=0&&dy<1&&point[0]>=a&&point[0]<d&&point[1]>=c&&point[1]<f))return;
        return {point,pixel:[Math.floor(dx*g.pixels[0]),Math.floor(dy*g.pixels[1])],
            pointer:[e.clientX,e.clientY]};
    }
    // 네모는 사진 속 앞 창 안으로 자른다. 서버는 네모를 바깥쪽으로 올려 재므로 끝 점도 그 안에 들게 맞춘다.
    function inside(g,e){
        const pixel=[e.clientX,e.clientY].map((n,i)=>{
            const size=g.pixels[i],from=g.bounds[i],span=g.bounds[i+2]-from;
            const low=Math.max(0,Math.ceil((g.window[i]-from)*size/span));
            const high=Math.min(size,Math.floor((g.window[i+2]-from)*size/span))-1;
            return Math.max(low,Math.min(high,Math.floor((n-g.box[i])/(g.box[i+2]-g.box[i])*size)));
        });
        return {pixel};
    }
    overlay.onpointerdown=e=>{
        if(e.button!==0)return;
        pause();
        const {event,click}=read();
        if(!region&&!click)return;
        if(!region){reset();monitor();}
        const g=geometry();
        if(!g)return message(relative()?relativeNote:unavailable);
        const p=location(g,e);
        if(!p)return message(region?tr('그때 앞에 있던 창 안에서 그리세요.'):unavailable);
        const [x,y,u,v]=g.box,[l,t,r,b]=g.bounds;
        if(!region&&Math.hypot((event.x-p.point[0])*(u-x)/(r-l),(event.y-p.point[1])*(v-y)/(b-t))>16)
            return message(tr('클릭 점을 드래그하세요.'));
        gesture={g,p:region?inside(g,e):p,event};overlay.setPointerCapture(e.pointerId);
    };
    overlay.onpointercancel=()=>{reset();monitor();};
    overlay.onpointermove=e=>{
        if(!gesture)return;
        const end=(region?inside:location)(gesture.g,e);
        if(!end)return;
        box=[gesture.p.pixel,end.pixel];box.size=gesture.g.pixels;box.area=region;monitor();
    };
    function paint(c){
        if(!box)return;
        const [w,h]=box.size;
        const bounds=overlay.getBoundingClientRect();
        const scale=Math.min(bounds.width/w,bounds.height/h);
        const [[x,y],[u,v]]=box.map(([a,b])=>[(bounds.width-w*scale)/2+a*scale,(bounds.height-h*scale)/2+b*scale]);
        c.save();c.strokeStyle=getComputedStyle(overlay).getPropertyValue('--st-active');c.lineWidth=2;
        if(region||box.area)c.strokeRect(x,y,u-x,v-y);
        else {c.beginPath();c.moveTo(x,y);c.lineTo(u,v);c.stroke();c.beginPath();c.arc(u,v,14,0,Math.PI*2);c.stroke();}
        c.restore();
    }
    // row = 녹화를 넣은 줄. 트리거의 '액션 실행'은 위치를 옮기면 함께 바뀌지만, 사본을 잇거나 대기를 넣을 자리는 아니다.
    function uses(){
        const {cycles,global_sequence,global_monitors}=app.appState,list=[],id=edit.actionId;
        const runs=t=>t&&(t.target_type==='action'&&t.action_id===id||
            [t.after_trigger,t.not_detected_action].includes('sequence')&&
            [...(t.sequence_tasks||[]),...(t.nd_sequence_tasks||[])].some(x=>x?.target_type==='action'&&x.target_id===id));
        (cycles||[]).forEach((cycle,i)=>{
            const shown=app.stepDisplayNumbers(cycle.actions);       // 목록에 보이는 번호와 같게
            (cycle.actions||[]).forEach((s,j)=>{
                const row=s?.type!=='trigger'&&(typeof s==='string'?s:s?.action_id)===id;
                if(row||s?.type==='trigger'&&runs(s))
                    list.push({cycle:i,step:j,row,label:(cycle.name||tr('사이클')+' '+(i+1))+' #'+shown[j]});
            });
        });
        (global_sequence||[]).forEach((t,i)=>{if(t?.type==='trigger'&&runs(t))list.push({label:tr('전체 실행')+' #'+(i+1)});});
        (global_monitors||[]).forEach(t=>{if(runs(t))list.push({label:t.name||tr('백그라운드 감시')});});
        return list;
    }
    const placed=()=>uses().filter(u=>u.row);
    function task(parent,title,fn){
        const key=version;
        const b=button(parent,title,async()=>{
            if(key!==version)return;
            b.disabled=true;
            try{await fn(()=>key===version&&app._editingAction===edit&&overlay.isConnected);}
            catch{if(key===version)message(error);}
            finally{b.disabled=false;}
        });
        return b;
    }
    async function copyFor(use,g,q,valid){
        if(app._recEditDirty())return message(tr('먼저 저장하고 다시 여세요.'));
        const {slot,source}=read();
        const {context}=await source.call('context');
        if(!valid())throw Error();
        const args={...context,scope:{cycle:use.cycle},step:use.step,action:edit.actionId,slot,point:q.point,only:true,shown:g,pointer:q.pointer};
        const proposal=await source.call('draft',args,true);
        if(!valid()||proposal.slot!==slot||!await app.confirmDialog(use.label+' · '+tr('사본을 만들어 이 위치를 적용할까요?')))return;
        if(!overlay.isConnected||app._editingAction!==edit)return;
        if(!valid()||app._recEditDirty()||geometry()?.identity!==g.identity||geometry()?.index!==g.index)return message(error);
        const res=await source.call('draft',{...args,approval:proposal.approval},'apply');
        if(res.status!=='updated')throw Error();
        if(valid())app.closeActionEditModal();
        await app.getAppState();
    }
    overlay.onpointerup=e=>{
        if(!gesture)return;
        const {g,p,event}=gesture;gesture=null;
        const q=(region?inside:location)(g,e);
        if(!q||event!==read().event||JSON.stringify(g)!==JSON.stringify(geometry())){
            const text=region?error:unavailable;
            reset();monitor();return message(text);
        }
        if(region){
            const [x,y]=p.pixel,[u,v]=q.pixel;
            if(x===u||y===v)return message(tr('영역을 다시 선택하세요.'));
            const rect=[Math.min(x,u),Math.min(y,v),Math.max(x,u)+1,Math.max(y,v)+1];
            region=false;area.setAttribute('aria-pressed','false');
            message(tr('선택한 부분을 앞선 이미지와 비교합니다. 최대 60장입니다.'));
            task(note,'이미지 검사',valid=>scan(g,rect,valid));
            return;
        }
        if(Math.hypot(q.pointer[0]-p.pointer[0],q.pointer[1]-p.pointer[1])<2){
            reset();monitor();return;
        }
        const all=uses();
        const apply=()=>{if(event===read().event)move(q.point);};
        if(all.length<2)return apply();
        message([event.x,event.y].join(', ')+' → '+q.point.join(', ')+' · '+all.map(u=>u.label).join(' / '));
        button(note,'모두 적용',()=>{rec.sceneChoicePending=false;apply();});
        const rows=all.filter(u=>u.row);
        if(rows.length){
            const select=make(note,'select','input-field');
            rows.forEach(u=>select.add(new Option(u.label)));
            task(note,'이 사용처에만',valid=>copyFor(rows[select.selectedIndex],g,q,valid));
        }
        rec.sceneChoicePending=true;        // 답을 듣기 전에 저장하면 옮긴 자리가 말없이 빠진다(saveActionEdit가 본다)
    };
    function refusalReason(result,args){
        const rows=result.rows;
        if(result.status==='masked')return tr('가린 영역은 사용할 수 없습니다.');
        if(!rows||result.tested!==args.last-args.first+1||rows.length!==result.tested||
            rows.some((r,i)=>r.index!==args.first+i||typeof r.new?.visible!=='boolean'))
            return tr('이미지 검사가 끝나지 않았습니다.');
        if(!rows.at(-1)?.new.visible)return tr('찾지 못함');
        const warning=tr('이미 보이던 화면입니다. 입력 직전에 나타나는 부분을 선택하세요.');
        if(rows[0].new.visible)return warning;
        // The last continuous run must begin within the last three samples and two seconds.
        const lastMissing=rows.findLastIndex(r=>!r.new.visible);
        const start=rows[lastMissing+1];
        if(args.last-start.index>2||rows.at(-1).pts-start.pts>2000)return warning;
        if(result.gaps?.some(([,end])=>end>=start.pts))return tr('이미지 검사가 끝나지 않았습니다.');
        return '';
    }
    async function scan(g,rect,valid){
        const {source,event}=read();
        if(!valid()||geometry()?.index!==g.index)throw Error();
        const {context}=await source.call('context');
        const first=Math.max(0,g.index-59);
        const args={...context,action:g.action,key:g.key,reference:g.index,first,last:g.index,
            old:rect,new:rect,threshold:.95,hold:0,timeout:5000,mode:'visible',failure:'stop',approved:true,wait_preview:true};
        const result=await source.call('scan',args);
        if(!valid())return;
        const refusal=refusalReason(result,args);
        if(refusal)return message(refusal,true);
        const hits=result.rows.filter(r=>r.new.visible);
        const label=r=>r.pts<source.zero?tr('시작 전'):fmt((r.pts-source.zero)/1000);
        // 두 시각 모두 녹화 때 시각이다. 편집한 시각(event.t)과 섞으면 대기를 늘린 만큼 일찍 뜬 것처럼 읽힌다.
        message(tr('검사 중 첫 일치')+' '+label(hits[0])+' · '+tr('선택한 입력')+' '+label(result.rows.at(-1)));
        if(first||result.gaps?.length)make(note,'div','',tr('일부 구간만 검사했습니다.'));
        const early=hits.filter(r=>r.index<g.index);
        if(early.length){
            const list=make(note,'div','nle-candidates',tr('오판 후보'));
            const show=(parent,r)=>button(parent,label(r),()=>scenes.openFrame('nle-media',g.key,r.index));
            early.slice(0,3).forEach(r=>show(list,r));
            if(early.length>3){
                const more=make(list,'details');
                make(more,'summary','',tr('외 {count}개').replace('{count}',early.length-3));
                const extra=make(more,'div');
                early.slice(3).forEach(r=>show(extra,r));
            }
        }
        const refs=placed();
        if(!refs.length)return make(note,'div','',tr('사이클에 추가한 뒤 다시 여세요.'));
        const bar=make(note,'div','nle-destination');
        const dest=make(bar,'label','',tr('추가할 곳'));
        const pick=make(dest,'select','input-field');
        refs.forEach(u=>pick.add(new Option(u.label)));
        task(bar,'대기 초안',async still=>{
            const {cycle,step,label:use}=refs[pick.selectedIndex];
            const {i,paired}=read();
            if(paired)return message(tr('짝 사이에는 추가할 수 없습니다.'),true);
            // 저장할 때 거절할 줄이면 조건 창에서 그림을 찍기 전에 알린다.
            const split=app._recSplitRefusal({cycleIndex:cycle,stepIndex:step},i);
            if(split)return message(tr(split),true);
            const check=await source.call('scan',args);
            if(!still())return;
            const blocked=refusalReason(check,args);
            if(blocked)return message(blocked,true);
            if(!placed().some(u=>u.cycle===cycle&&u.step===step)||!edit.recordEditContext)throw Error();
            if(!await app.confirmDialog(use+' · '+tr('현재 화면에서 이미지를 다시 지정하세요. 조건을 저장할 때만 녹화를 분리하고 대기를 추가합니다.')))return;
            // 묻는 동안 창을 최소화했다 되돌리면 사진이 닫혔다 열려 still()이 거짓이 된다. 편집 창과 입력이 그대로면 이어 간다.
            if(!overlay.isConnected||app._editingAction!==edit)return;
            if(read().event!==event)return message(error,true);
            // The desktop capture must run with the preview hidden and its lease released.
            const modal=document.getElementById('condition-modal');
            const restore=()=>{
                if(overlay.isConnected&&app._editingAction===edit)source.resume();
            };
            await source.suspend();
            if(!overlay.isConnected||app._editingAction!==edit||read().event!==event)return restore();
            try{
                app.openConditionModal(null,true,'image',area);
                if(document.getElementById('cond-type').value!=='image'){
                    app.closeConditionModal();restore();return message(error,true);
                }
                const pending={edit,cycle_index:cycle,step_index:step,at:i,action_id:edit.actionId};
                app._recordWaitDraft=pending;
                document.getElementById('condition-modal-save-btn').textContent=tr('저장');
                const watcher=new MutationObserver(()=>{
                    if(modal.style.display!=='none')return;
                    watcher.disconnect();
                    if(app._recordWaitDraft===pending)app._recordWaitDraft=null;
                    restore();
                });
                watcher.observe(modal,{attributes:true,attributeFilter:['style']});
            }catch(err){restore();throw err;}
        });
    }
    return {reset,paint};
};
