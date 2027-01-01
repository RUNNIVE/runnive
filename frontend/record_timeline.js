// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(function(root){
    'use strict';
    function indexAt(events,t) {
        let a=0,b=events.length;
        while(a<b) {
            const i=(a+b)>>>1;
            if(events[i].t<=t) a=i+1;
            else b=i;
        }
        return events.length ? Math.max(0,a-1) : -1;
    }

    // Translate selected inputs without changing the time of any intervening input.
    function shift(events,selected,delta) {
        if(selected.has(0) || !Number.isFinite(delta)) return [];
        const edges=[];
        for(let i=0;i<events.length;i++) {
            const direction=Number(selected.has(i+1))-Number(selected.has(i));
            // 마지막 입력 뒤에는 지킬 입력이 없다. 왼쪽으로 갈 때만 끝 대기를 늘리면 왕복할 때마다 쌓인다.
            if(!direction||i===events.length-1) continue;
            const wait=events[i].waitEnd-events[i].end;
            delta=direction>0 ? Math.max(delta,-wait) : Math.min(delta,wait);
            edges.push([i,wait,direction]);
        }
        return delta ? edges.map(([i,w,d])=>[i,Math.max(0,w+d*delta)]) : [];
    }

    // limit보다 가까운 점 가운데 가장 가까운 곳. 없으면 끈 자리 그대로.
    function snap(t,points,limit) {
        let near=t;
        for(const p of points) {
            const gap=Math.abs(p-t);
            if(gap<limit) {near=p;limit=gap;}
        }
        return near;
    }

    // 시각 글자는 어디서나 소수 첫째 자리까지(2.2초 · 1:30.5 · 1:00:00) - 긴 녹화에서 0.44초·2:02.36처럼 둘째 자리가 섞였다(2026-12-19).
    // 0초보다 길면 적어도 0.1초로 보인다 - 0.04초 누름이 '0초'로 보이지 않게.
    function secondsLabel(t,unit='초') {
        return (t>0?Math.max(0.1,Math.round(t*10)/10):0)+unit;
    }
    function clockLabel(value,unit='초') {
        const tenths=Math.round(Math.max(0,value)*10);
        if(tenths<600)return secondsLabel(tenths/10,unit);
        const pad=n=>String(n).padStart(2,'0');
        const whole=Math.floor(tenths/10),m=Math.floor(whole/60),sec=whole%60,d=tenths%10;
        return (m>=60?Math.floor(m/60)+':'+pad(m%60):m)+':'+pad(sec)+(d?'.'+d:'');
    }
    // Claude Code (2026-12-22): 편집한 타임라인의 시각 t에 보여 줄 녹화 때의 시각(ms). 배속만큼 빨리 흐르고,
    // 대기를 늘렸으면 다음 입력 직전 화면에서 멈춘다 - 아직 안 누른 클릭의 결과가 먼저 보이지 않게.
    function moment(events,slots,{marks=[],times=[]}={},t,speed=1) {
        const seen=i=>{const m=marks[slots[i]];return slots[i]!=null&&Number.isInteger(m)?times[m]:undefined;};
        const now=indexAt(events,t);
        let i=now,j=now+1;
        while(i>=0&&seen(i)===undefined)i--;
        while(j<events.length&&seen(j)===undefined)j++;
        const next=j<events.length?seen(j):undefined;
        if(i<0)return next??null;
        const start=seen(i);
        return Math.max(start,Math.min(start+Math.max(0,t-events[i].t)*1000*speed,next??Infinity));
    }
    if(typeof module!=='undefined') module.exports={indexAt,shift,snap,moment,secondsLabel,clockLabel};
    else root.RecordTimeline={indexAt,shift,snap,moment,secondsLabel,clockLabel};
})(globalThis);

if (typeof window !== 'undefined') (() => {
    const R=window.RecordReview, T=window.RecordTimeline;
    const tr=s=>window.ornelI18n?.t(s)||s;
    const make=(parent,tag,cls='',text='')=>{
        const el=document.createElement(tag);
        el.className=cls;
        el.textContent=text;
        parent.append(el);
        return el;
    };
    function button(parent,title,click) {
        const b=make(parent,'button','btn btn-ghost btn-sm',tr(title));
        b.type='button';
        b.onclick=click;
        return b;
    }
    const clamp=(v,min,max)=>Math.min(max,Math.max(min,v));
    function icon(el,key,tint){
        const i=make(el,'i','ui-icon ui-icon-'+key);
        i.setAttribute('aria-hidden','true');
        if(tint)i.style.color=tint;
        el.prepend(i);
    }
    function iconButton(b,key,title=b.textContent){
        b.title=title;
        b.setAttribute('aria-label',title);
        b.replaceChildren();
        icon(b,key);
        return b;
    }
    // 고칠 때마다 요소를 새로 만들면 누르던 클릭·옮겨 가던 초점·치던 값이 사라진다.
    // 같은 열쇠(data-key)의 요소는 떼지 않고 두고 update로 내용만 바꾼다. 열쇠의 앞뒤 순서는 늘 같아야 한다.
    function patchChildren(parent,next,update){
        const old=new Map([...parent.children].map(el=>[el.dataset.key,el]));
        let spot=parent.firstElementChild;
        const dropUntil=stop=>{while(spot!==stop){const gone=spot;spot=spot.nextElementSibling;gone.remove();}};
        for(const el of [...next.children]){
            const kept=el.dataset.key&&old.get(el.dataset.key);
            if(!kept){parent.insertBefore(el,spot);continue;}
            dropUntil(kept);
            spot=spot.nextElementSibling;
            update(kept,el);
        }
        dropUntil(null);
    }
    function preference(client,patch){
        Object.assign(client.appSettings??={},patch);
        client.post('settings/app',patch);
    }
    function install(){
        const modal=document.getElementById('action-edit-modal');
        if(!modal) return;
        const slot=modal.querySelector('#edit-type-specific');
        const modes=make(modal.querySelector('.modal-header'),'div','nle-modes');
        modes.dataset.noDirty='1';
        modes.parentNode.querySelector('.modal-x').before(modes);
        const old=button(modes,'목록 편집',()=>mode(false,true));
        const next=button(modes,'타임라인 편집',()=>mode(true,true));
        // keep the same form, history and editor lock.
        const header=modes.parentNode, content=header.parentNode;
        const footer=content.querySelector('.modal-footer'), x=header.querySelector('.modal-x');
        const badge=header.querySelector('#edit-dirty-badge');
        const commands=make(header,'div','rec-commands');
        commands.hidden=true;
        const minimize=button(commands,'−',minimizeEditor);
        minimize.className='modal-x rec-minimize';
        iconButton(minimize,'minimize-line',tr('최소화'));
        // Claude Code: 사용처 안내는 따로 한 줄을 차지하지 않게 제목 옆 작은 글로 둔다(main.js _attachUsageNote).
        const usage=make(header.querySelector('.modal-title')||header,'span','rec-usage-slot');
        usage.hidden=true;
        // Claude Code: 최소화 막대는 화면 내용을 가리지 않게 맨 위 막대(브라우저·도움말·설정 옆)에 둔다.
        const bar=make(document.querySelector('.topbar-actions')||document.body,'aside','rec-minibar');
        bar.parentNode.prepend(bar);
        bar.hidden=true;
        make(bar,'strong','',tr('녹화 편집 중'));
        const name=make(bar,'span','rec-minibar-name');
        name.dataset.noI18n='1';
        name.dataset.noIcons='1';
        const changed=make(bar,'span','rec-dirty',tr('저장하지 않은 변경'));
        const reopen=button(bar,'다시 열기',restore);
        reopen.className='btn btn-secondary btn-sm';
        const discard=button(bar,'✕',()=>client().requestCloseActionEditModal());
        discard.className='modal-x';
        discard.title=tr('닫기');
        discard.setAttribute('aria-label',discard.title);
        let current,close,listScene,pending=false,kept=null;
        // Claude Code: 최소화한 동안 다른 사이클을 보거나 설정을 바꾸기만 해도 편집을 버려야 했다.
        // 이 녹화와 조건(성공 확인이 번호로 가리킨다)이 그대로면 이어서 연다.
        const editBase=(state,id)=>JSON.stringify([state?.actions?.[id],state?.conditions]);
        const client=()=>window.api||api;
        T.dirty=()=>!!current&&(client()._recEditDirty()||_modalIsDirty(modal));
        T.minimized=()=>!bar.hidden;
        // Claude Code: 최소화 중 실행·녹화가 막히면 칩을 잠깐 깜빡이고 짧은 알림으로 이유를 보여 준다.
        T.nudge=message=>{
            if(bar.hidden)return;
            bar.classList.remove('is-nudged');void bar.offsetWidth;bar.classList.add('is-nudged');
            setTimeout(()=>bar.classList.remove('is-nudged'),1600);
            client().showToast?.(message);
        };
        function minimizeEditor(){
            const app=client();
            if(!current||app._editingAction?.savePending||app._recScreenCheck||app._recScreenCheckClosing)return;
            close?.suspend();
            listScene=slot.querySelector('#scene-editor details[open]');
            if(listScene)listScene.open=false;
            // Claude Code: 녹화 액션 이름은 대개 '화면 녹화'라 어느 매크로인지 몰랐다 - 매크로 이름을 앞에 붙인다.
            const action=modal.querySelector('#action-edit-name').value.trim()||tr('화면 녹화');
            const macro=String(client().currentFilename||'').replace(/\.(json|ams)$/i,'');
            name.textContent=macro&&macro!==action?macro+' · '+action:action;
            name.title=name.textContent;
            changed.hidden=!T.dirty();
            const edit=app._editingAction, now=app.appState;
            kept=now&&edit?.recordEditContext?.macro_fingerprint===now.macro_fingerprint?
                {base:editBase(now,edit.actionId),cycles:JSON.stringify(now.cycles),file:now.opened_file}:null;
            // A style/class mutation would reset the shared modal's dirty baseline.
            modal.dataset.minimized='1';
            bar.hidden=false;
            reopen.focus();
        }
        async function restore(){
            if(bar.hidden||pending)return;
            const app=client(), edit=app._editingAction;
            pending=true;
            try{
                const state=await app.get('state').catch(()=>null);
                if(bar.hidden||edit!==app._editingAction)return;
                const context=edit.recordEditContext;
                if(!state||!context){
                    await app.notify('녹화를 확인할 수 없습니다. 잠시 후 다시 열어 주세요.');
                    return;
                }
                const same=context.macro_fingerprint===state.macro_fingerprint;
                // 실행 취소로 앞 매크로에 갔다가 돌아오면 연 번호만 오른다. 파일·지문·녹화가 모두 그대로일 때만 새 번호로 잇는다.
                const reopened=context.opened_seq!==state.opened_seq;
                if(reopened&&!(same&&kept?.file!==undefined&&kept.file===state.opened_file&&kept.base===editBase(state,edit.actionId))||
                    state.actions?.[edit.actionId]?.type!=='record'||
                    !same&&kept?.base!==editBase(state,edit.actionId)){
                    await app.notify('매크로가 변경돼 편집을 이어갈 수 없습니다. 막대에서 닫고 녹화를 다시 열어 주세요.');
                    return;
                }
                if(!same){
                    context.macro_fingerprint=state.macro_fingerprint;
                    // 줄이 옮겨졌을 수 있다 - 나누기가 쓰는 줄 번호를 버리고 목록에서 다시 찾게 한다.
                    if(kept.cycles!==JSON.stringify(state.cycles))delete edit.stepRef;
                }
                if(reopened){
                    context.opened_seq=state.opened_seq;
                    if(edit.windowContext?.opened_seq!==undefined)edit.windowContext.opened_seq=state.opened_seq;
                }
                delete modal.dataset.minimized;
                bar.hidden=true;
                if(close)close.resume(reopened);
                else {
                    // 매크로가 다시 열리면 장면 칸도 닫힌다 - 새 번호로 다시 붙인다.
                    if(reopened)window.RecordScenes?.mount('scene-editor',{action:edit.actionId,seq:state.opened_seq},current.view,current,!!listScene);
                    current.view.renderMap();
                    if(listScene?.isConnected)listScene.open=true;
                }
                minimize.focus();
            }finally{pending=false;}
        }
        T.beforeOtherEdit=async()=>{
            if(pending||bar.hidden)return false;
            const app=client(), edit=app._editingAction;
            pending=true;
            let drop;
            try{
                drop=await app.confirmDialog('녹화 편집을 버리고 다른 액션을 열까요?',{
                    title:'녹화 편집 중',okText:'버리고 열기',cancelText:'다시 열기',danger:true});
            }finally{pending=false;}
            if(edit!==app._editingAction||bar.hidden)return false;
            if(!drop){await restore();return false;}
            app.closeActionEditModal();
            return true;
        };
        window.addEventListener('beforeunload',event=>{
            if(T.dirty()){event.preventDefault();event.returnValue=true;}
        });
        function mode(on,persist){
            const client=window.api||api;
            if(close) {close();close=null;}
            old.setAttribute('aria-pressed',!on);
            next.setAttribute('aria-pressed',on);
            slot.classList.toggle('nle-on',on);
            if(on) close=workspace(client,slot);
            else if(current&&persist) current.view.selectIndices([...current.view.selected]);
            if(persist){
                preference(client,{timeline_editor:on});
            }
        }
        function sync(){
            const client=window.api||api;
            const rec=modal.style.display!=='none' && slot.querySelector('.rec-editor') && client._recEdit;
            modes.hidden=!rec;
            if(current===rec) return;
            if(close) {close();close=null;}
            slot.classList.remove('nle-on');
            current=rec;
            listScene=null;
            delete modal.dataset.minimized;
            bar.hidden=true;
            commands.hidden=!rec;
            usage.hidden=!rec;
            const note=modal.querySelector('.usage-note');
            if(rec&&note&&note.parentNode!==usage){
                note.title=note.textContent.replace(/\s+/g,' ').trim();
                usage.append(note);
            }else if(!rec&&note&&note.parentNode===usage){
                content.querySelector('.modal-body')?.prepend(note);
            }
            if(rec){
                modes.append(badge);
                commands.append(footer,x);
                mode(client.appSettings?.timeline_editor===true,false);
            }else{
                modes.before(badge);
                commands.before(x);
                content.append(footer);
            }
        }
        const observer=new MutationObserver(sync);
        observer.observe(modal,{attributes:true,attributeFilter:['style']});
        observer.observe(slot,{childList:true});
        modes.hidden=true;
    }

    function workspace(app,slot){
        const rec=app._recEdit, view=rec.view, edit=app._editingAction, a=edit.action;
        const scenes=window.RecordScenes;
        scenes?.dispose('scene-editor');
        app._recEditSettle?.();      // 목록에서 미뤄 둔 그리기가 있으면 view.events가 옛 값이다
        rec.view.pause?.();
        rec.future??=[];
        const host=make(slot,'div','nle');
        host.dataset.noDirty='1';
        const top=make(host,'div','nle-top');
        const bin=make(top,'section','nle-bin');
        function caption(parent,label,key){
            const bar=make(parent,'h4','nle-caption',tr(label));
            icon(bar,key);
            return make(bar,'small');
        }
        const count=caption(bin,'입력 목록','table');
        const list=make(bin,'div','nle-list');
        const spacer=make(list,'div');
        const program=make(top,'section','nle-program');
        const tag=caption(program,'장면','image');
        const stage=make(program,'div','nle-stage');
        const media=make(stage,'div','nle-media');
        media.id='nle-media';
        const overlay=make(stage,'canvas');
        const absent=make(stage,'p','nle-absent');
        const transport=make(program,'div','nle-transport');
        const readout=make(transport,'div','nle-readout');
        const clock=make(readout,'output');
        const controls=make(transport,'div','nle-tools');
        iconButton(button(controls,'이전 입력',()=>step(-1)),'back');
        const play=iconButton(button(controls,'재생',toggle),'play');
        iconButton(button(controls,'다음 입력',()=>step(1)),'forward');
        const speed=make(transport,'select','input-field');
        speed.setAttribute('aria-label',tr('미리보기 배속'));
        for(const n of [.5,1,1.5,2,4]) speed.add(new Option(n+'×',n));
        speed.value=1;
        const previewTip=tr('미리보기에서는 실제로 클릭하거나 키를 누르지 않습니다.');
        const side=make(top,'section','nle-side');
        const sideInfo=caption(side,'속성','edit');
        const properties=make(side,'div','nle-fields');
        // indicate clipped content even with overlay scrollbars.
        const scrollHint=()=>{
            const more=side.scrollHeight>side.clientHeight+1;
            side.classList.toggle('more-above',more&&side.scrollTop>0);
            side.classList.toggle('more-below',more&&side.scrollTop+side.clientHeight<side.scrollHeight-1);
        };
        side.onscroll=scrollHint;
        const grip=make(host,'div','nle-grip');
        grip.role='separator';
        grip.tabIndex=0;
        grip.title=tr('높이 조절');
        grip.setAttribute('aria-label',grip.title);
        function size(value,save=false){
            const n=clamp(Math.round(value),24,57);
            host.style.setProperty('--rail-height',n+'%');
            grip.setAttribute('aria-valuenow',n);
            if(save)preference(app,{timeline_height:n});
        }
        size(app.appSettings?.timeline_height||36);
        grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId);
        grip.onpointermove=e=>{
            if(grip.hasPointerCapture(e.pointerId))
                size(100*(host.getBoundingClientRect().bottom-e.clientY-rail.offsetTop+grip.offsetTop)/host.clientHeight);
        };
        grip.onpointerup=()=>size(Number(grip.getAttribute('aria-valuenow')),true);
        grip.onkeydown=e=>{
            if(['ArrowUp','ArrowDown'].includes(e.key))size(Number(grip.getAttribute('aria-valuenow'))+(e.key==='ArrowUp'?2:-2),true);
        };
        const tools=make(host,'div','nle-tools nle-bar');
        const fold=iconButton(button(tools,'입력 목록',()=>{
            top.classList.toggle('compact'); updateFold();
        }),'table');
        function updateFold(){
            const open=!top.classList.contains('compact');
            fold.title=open?tr('목록 접기'):tr('목록 펼치기');
            fold.setAttribute('aria-label',fold.title);
            fold.setAttribute('aria-expanded',open);
        }
        updateFold();
        const select=button(tools,'선택',()=>setCut(false));
        const cut=button(tools,'자르기',()=>setCut(true));
        icon(select,'click');
        icon(cut,'split');
        const split=make(tools,'div','nle-split');
        icon(button(split,'삭제',remove),'trash');
        const arrow=button(split,'▾',()=>{
            if(menu.matches(':popover-open'))return menu.hidePopover();
            const box=split.getBoundingClientRect();
            menu.showPopover();
            menu.style.left=Math.min(box.left,innerWidth-menu.offsetWidth)+'px';
            menu.style.top=(box.bottom+menu.offsetHeight>innerHeight?box.top-menu.offsetHeight:box.bottom)+'px';
            menu.querySelector('[aria-pressed=true]').focus();
        });
        arrow.setAttribute('aria-label',tr('삭제 방식'));
        const menu=make(tools,'div','nle-options');
        menu.popover='manual';
        menu.onfocusout=e=>{
            if(!menu.contains(e.relatedTarget)&&e.relatedTarget!==arrow)menu.hidePopover();
        };
        menu.onkeydown=e=>{if(e.key==='Escape'){e.stopPropagation();menu.hidePopover();arrow.focus();}};
        arrow.onblur=e=>{if(!menu.contains(e.relatedTarget))menu.hidePopover();};
        let keep=true;
        const choices=['빈 구간 유지','빈 구간 제거'];
        const options=choices.map((label,i)=>button(menu,label,()=>{
            keep=i===0;markChoice();menu.hidePopover();arrow.focus();
        }));
        function markChoice(){
            options.forEach((b,i)=>{
                const on=keep===(i===0);
                b.setAttribute('aria-pressed',on);
                b.textContent=(on?'✓ ':'')+tr(choices[i]);
                if(on)arrow.title=tr('삭제 방식')+' · '+tr(choices[i]);
            });
        }
        markChoice();
        const undo=button(tools,'실행 취소',()=>history(false));
        const redo=button(tools,'다시 실행',()=>history(true));
        iconButton(undo,'undo');iconButton(redo,'redo');
        const snap=button(tools,'스냅',()=>{snapping=!snapping;snap.setAttribute('aria-pressed',snapping);});
        snap.setAttribute('aria-pressed','true');
        const hint=make(tools,'small');
        make(tools,'span','',tr('확대'));
        const zoom=make(tools,'input');
        zoom.type='range';zoom.min=0;zoom.max=10;zoom.step=.25;zoom.value=0;
        zoom.setAttribute('aria-label',tr('확대'));
        button(tools,'전체 보기',()=>magnify(0));
        const tips=make(host,'div','nle-tips',tr('Space 재생·정지 / ← → 이전·다음 / Delete 삭제 / Ctrl+Z·Y 되돌리기·다시 실행 / Ctrl+휠 확대·축소'));
        tips.hidden=true;
        const help=iconButton(button(tools,'단축키',()=>{
            tips.hidden=!tips.hidden;
            help.setAttribute('aria-expanded',!tips.hidden);
        }),'help');
        help.className='fold-help-btn nle-help';
        help.setAttribute('aria-expanded','false');
        const rail=make(host,'div','nle-rail');
        const labels=make(rail,'div','nle-labels');
        function laneLabel(title,key,cls=''){
            const row=make(labels,'div',cls);
            row.title=tr(title);
            icon(row,key);
            row.firstChild.title=row.title;
            make(row,'span','',row.title);
            return row;
        }
        for(const [title,key,cat] of [['시간','clock'],['장면','image'],['마우스','click','click'],['키보드','keyboard','key'],['스크롤·이동','scroll','scroll']]){
            const label=laneLabel(title,key,key==='image'?'nle-scenes':'');
            if(cat)make(label,'b').style.background='var(--rk-'+cat+')';
        }
        const names=button(labels.firstChild,'',()=>setNames(!rail.classList.contains('named'),true));
        function setNames(expanded,save){
            rail.classList.toggle('named',expanded);
            names.textContent=expanded?'«':'»';
            names.title=expanded?tr('줄 이름 접기'):tr('줄 이름 펼치기');
            names.setAttribute('aria-label',names.title);
            names.setAttribute('aria-expanded',expanded);
            if(save)preference(app,{timeline_labels:expanded});
        }
        setNames(!!app.appSettings?.timeline_labels);
        const track=make(rail,'div','nle-track');
        const canvas=make(track,'canvas');
        const scroll=make(track,'div','nle-scroll'), extent=make(scroll,'div');
        let groups,groupAt;
        let events,pairs,holes,bounds,total,at=0,anchor=0,pos=0,scale,frame,drag,cutting=false,snapping=true,dead=false;
        let thumbs=[],source,background,mediaReady=false,suspended=false;
        const unit=()=>tr('초')==='초'?'초':'s';
        const moment=t=>T.moment(events,rec.original,source,t,app._recEditPlaybackOptions().speed);
        const fmt=value=>T.clockLabel(value,unit());
        const name=e=>tr(R.eventLabel(e));
        const category=e=>R.categoryOf(e.type);
        // Claude Code: 녹화 종류 색(--rk-*)은 화면 위 편집 표시와 같아야 해서 다크 모드 값을 따로 두지 않는다.
        // 대신 어두운 바탕의 타임라인에 그릴 때만 흰색 쪽으로 35% 밝힌다(보라·회색 점이 흐렸다, 2026-12-20).
        const lift=hex=>{
            const m=/^#([0-9a-f]{6})$/i.exec(hex);
            if(!m)return hex;
            const n=parseInt(m[1],16),up=c=>Math.round(c+(255-c)*.35);
            return 'rgb('+up(n>>16)+','+up(n>>8&255)+','+up(n&255)+')';
        };
        // 줄마다 스타일을 다시 읽으면 긴 녹화를 훑을 때 절반이 여기서 걸렸다. 화면 모드가 바뀔 때만 다시 읽는다(retheme).
        let styles={};
        const style=property=>styles[property]??=getComputedStyle(host).getPropertyValue(property).trim();
        const raw=v=>style('--'+v);
        const systemDark=matchMedia('(prefers-color-scheme: dark)');
        const isDark=()=>{
            const theme=document.documentElement.dataset.theme;
            return theme==='dark'||theme==='system'&&systemDark.matches;
        };
        const css=v=>v.startsWith('rk-')&&isDark()?lift(raw(v)):raw(v);
        const color=e=>css('rk-'+category(e))||css('text-secondary');
        const secondsText=t=>T.secondsLabel(t,unit());
        const glyph=e=>({right:'right-click',middle:'wheel-click'})[e.type]||
            ({key:'keyboard',move:'mouse-move',drag:'drag',scroll:'scroll'})[category(e)]||'click';
        const labelOf=e=>category(e)==='key'&&pairs.has(e.i)?R.keyTitle(e.key):name(e);
        const describe=e=>{
            const span=end(e)-e.t;
            return labelOf(e)+(span>0?' · '+secondsText(span):'');
        };
        // 창을 열 때의 배속과 자판으로 읽는다 - 배속이 없으면 손대지 않은 2배속 녹화가 실패하고, 자판이 없으면 한/영 키가 Alt로 보인다.
        const opened=JSON.parse(rec.baseline||'{}');
        const openedSpeed=R.recordedSpeed(opened.speed);
        const base=R.eventsFromAction({...opened,keyboard_layout:a.keyboard_layout,ime_hangul:a.ime_hangul},{speed:openedSpeed});
        let report=null,previous=null,stopAt=-1;
        // 줄 번호는 지우기·되돌리기로 밀린다. 녹화 때 번호로 기억하고, 새로 넣은 입력만 지금 번호로 기억한다.
        const omitted=new Set(),omitKey=i=>rec.original[i]??'new'+i;
        const isOmitted=()=>view.selected.size>0&&[...view.selected].every(i=>omitted.has(omitKey(i)));
        const practice=make(side,'div','nle-practice');
        make(practice,'h5','',tr('리허설'));
        const verdict=make(practice,'div','nle-verdict');
        const actions=make(practice,'div','nle-tools');
        const results=laneLabel('결과','apply','nle-results');
        const reasons={position:tr('녹화와 다른 곳을 누름'),early:tr('화면이 준비되기 전에 누름'),
            order:tr('입력 순서가 다름'),key:tr('키가 다름'),wait:tr('대기가 짧음'),
            added:tr('새 입력 · 계속'),removed:tr('삭제한 입력 확인 못 함 · 계속'),unknown:tr('근거 부족 · 계속'),skip:tr('실행 제외'),stopped:tr('검사 중단')};
        const states={success:tr('모의 확인됨'),error:tr('모의 실패'),paused:tr('확인하지 못함'),idle:tr('미검사')};
        const mode=button(tools,'리허설',()=>{
            if(!report)return run(0);
            pause();report=previous=null;omitted.clear();stopAt=-1;
            syncPractice();layout();
        });
        icon(mode,'rehearse');tools.insertBefore(mode,help);
        for(const next of [undo,snap,mode]){
            const divider=make(tools,'span','nle-divider');
            tools.insertBefore(divider,next);
        }
        function syncPractice(){
            practice.hidden=results.hidden=!report;
            rail.classList.toggle('practicing',!!report);
            mode.setAttribute('aria-pressed',!!report);
        }
        syncPractice();
        function evaluate(){
            const media=mediaReady?{marks:source.marks,bounds:source.bounds,scale:source.scale,
                times:source.times.map(ms=>ms/openedSpeed)}:null;
            report=window.RecordPractice(base,events,rec.original,media,
                new Set(events.map(e=>e.i).filter(i=>omitted.has(omitKey(i)))));
            stopAt=report.findIndex(r=>r.state==='error');
        }
        function jump(i){
            pause();
            if(events[i])choose(i,false,false,events[i].t);
        }
        function run(start){
            pause();
            if(!events.length)return;
            evaluate();syncPractice();
            jump(stopAt<0?start:Math.min(start,stopAt));
            if(at!==stopAt)toggle();
        }
        const restart=button(actions,'처음부터',()=>run(0));
        const retry=button(actions,'이 구간 다시',()=>events.length&&run(groups[Math.max(0,groupAt[at].row-1)].ids[0]));
        const omit=button(actions,'실행 제외',()=>{
            previous=report;
            if(!events.length)return;
            const restore=isOmitted();
            for(const i of view.selected)restore?omitted.delete(omitKey(i)):omitted.add(omitKey(i));
            // 고른 자리를 그대로 둔다 - 앞 입력으로 옮겨 가면 잘못 눌러 다시 눌렀을 때 앞 입력까지 빠졌다.
            pause();evaluate();render();
        });
        // retain row indexes for the untested suffix.
        const through=i=>{
            if(!events[i])return;
            evaluate();
            i=groupAt[i].ids.at(-1);        // 드래그·키는 끝까지 봐야 한 입력을 검사한 것이다
            const last=stopAt>=0?Math.min(i,stopAt):i;
            for(let n=last+1;n<report.length;n++)
                report[n]={...report[n],state:'idle',reason:'stopped'};
            jump(last);
        };
        iconButton(restart,'practice-restart');
        iconButton(retry,'practice-retry');
        iconButton(button(actions,'여기까지',()=>through(at)),'practice-until');
        iconButton(button(actions,'한 단계 더',()=>through(groups[groupAt[at]?.row+1]?.ids[0]??events.length-1)),'practice-step');
        make(actions,'span','nle-divider');
        actions.append(iconButton(omit,'practice-omit'));
        make(actions,'span','nle-divider');
        const diff=button(actions,'첫 차이',()=>jump(firstDifference()));
        const compare=button(actions,'전후 비교',()=>{compare.setAttribute('aria-pressed',compare.getAttribute('aria-pressed')!=='true');render();});
        iconButton(diff,'practice-difference');
        iconButton(compare,'practice-compare');
        function firstDifference(){
            // 장면 없는 녹화는 모든 줄이 '근거 부족'이라 차이로 세면 늘 1번으로 간다.
            return report.findIndex(r=>r.state==='error'||r.state==='paused'&&r.reason!=='unknown');
        }
        function status(){
            if(!report[at]){verdict.textContent='';return;}
            // 한 줄이 여러 입력(드래그 시작·끝, 키 누름·뗌)이면 가장 나쁜 결과를 보인다.
            const rank=i=>['success','idle','paused','error'].indexOf(report[i].state);
            const worst=groupAt[at].ids.reduce((best,i)=>rank(i)>rank(best)?i:best,at),row=report[worst];
            const skipped=isOmitted();
            if(omit.getAttribute('aria-pressed')!==String(skipped)){
                omit.setAttribute('aria-pressed',skipped);
                iconButton(omit,skipped?'practice-restore':'practice-omit',skipped?tr('다시 추가'):tr('실행 제외'));
            }
            diff.disabled=firstDifference()<0;
            const old=previous?.[worst];
            compare.disabled=!old;
            const before=old&&compare.getAttribute('aria-pressed')==='true'?states[old.state]+' '+fmt(old.edited)+' → ':'';
            verdict.dataset.state=row.state;
            verdict.style.backgroundColor='var(--st-'+row.state+'-bg)';
            // Claude Code: 상태는 색+글자 라벨, 이유는 본문, 시각은 보조 글로 나눠 굵은 빨간 글 덩어리를 피한다.
            verdict.replaceChildren();
            make(verdict,'b','nle-status',before+states[row.state]).style.color='var(--st-'+row.state+')';
            if(reasons[row.reason])make(verdict,'span','',reasons[row.reason]);
            if(row.original!=null)make(verdict,'small','',tr('원본')+' '+fmt(row.original)+' / '+tr('편집')+' '+fmt(row.edited));
        }
        function setCut(on){
            cutting=on;
            cut.setAttribute('aria-pressed',on);
            select.setAttribute('aria-pressed',!on);
            hint.textContent=on ? tr('분리할 입력을 누르세요.') : '';
        }
        // i번째 입력 앞에서 나눈다.
        function cutAt(i){
            if(!events[i]){
                hint.textContent=tr('뒤에 입력이 없어 여기서는 분리할 수 없습니다.');
                return;
            }
            i=groupAt[i].ids[0];
            const ref=app._recEditStepRef();
            const why=i<=0?'녹화 맨 앞 위치라 분리할 필요가 없습니다. 실행 순서에서 이 녹화 앞에 액션을 추가하세요':
                !ref?'이 녹화가 실행 순서에 한 번만 있을 때 분리할 수 있습니다':
                events.some(ev=>ev.i<i&&pairs.get(ev.i)>=i)?app._recSplitRefusal(ref,i):'';
            if(why){hint.textContent=tr(why);return;}
            setCut(false);app.recEditSplitAt(i);
        }
        const sceneTools=window.RecordSceneTools({
            app,edit,scenes,overlay,program,tag,side,fmt,make,button,tr,pause,monitor,
            read:()=>({event:events[at],i:at,source,slot:rec.original[at],
                click:events[at]&&category(events[at])==='click'&&view.selected.size===1,
                get paired(){return events.some(e=>e.i<at&&pairs.get(e.i)>=at);}}),
            move:point=>mutate(()=>{a.coords[at]=point;})
        });
        function choose(i,multi=false,range=false,t=null,follow=true){
            sceneTools.reset();
            if(!events.length) return;
            i=clamp(i,0,events.length-1);
            const prev=at;
            const group=groupAt[i];
            const ids=group.ids,was=view.selected;
            if(range)view.selected=new Set(groups.slice(Math.min(groupAt[anchor].row,group.row),
                Math.max(groupAt[anchor].row,group.row)+1).flatMap(g=>g.ids));
            else if(multi){
                const remove=view.selected.has(i);
                for(const id of ids) if(remove)view.selected.delete(id);else view.selected.add(id);
            }else view.selected=new Set(ids);
            if(!range)anchor=i;
            at=t===null?ids[0]:i;
            // Ctrl로 뺀 입력에 머물면 속성·장면에서 고친 값이 뺀 입력에 들어간다.
            if(multi&&view.selected.size&&!view.selected.has(at))at=groupAt[[...view.selected].at(-1)].ids[0];
            pos=t??events[at].t;
            if(follow){
                const x=pos*scale-scroll.scrollLeft;
                if(x<0||x>canvas.clientWidth-1) scroll.scrollLeft=pos*scale-canvas.clientWidth/2;
                const y=group.row*rowHeight();
                if(y<list.scrollTop||y+rowHeight()>list.scrollTop+list.clientHeight)
                    list.scrollTop=y-list.clientHeight/2;
            }
            // 재생은 매 화면마다 여기를 지난다. 시간 선이 그 입력에 그대로 있어도 여러 개 고른 것이 하나로 줄었으면 다시 그린다.
            const same=was.size===ids.length&&ids.every(i=>was.has(i));
            if(prev!==i || t===null || multi || range || !same){rows();inspect();}
            render();
        }
        function step(d){pause();choose(groups[groupAt[at]?.row+d]?.ids[0]??at);}
        function pause(){cancelAnimationFrame(frame);frame=null;iconButton(play,'play',tr('재생')).title=tr('재생')+' · '+previewTip;}
        function toggle(){
            if(frame) return pause();
            if(report)evaluate();
            if(!events.length) return;
            if(pos>=total||stopAt>=0&&at>=stopAt) choose(0);
            let last=performance.now();
            iconButton(play,'pause',tr('일시정지'));
            function tick(now){
                // 창이 가려져 화면 갱신이 멈췄다 오면 그동안의 시간을 한꺼번에 건너뛰지 않는다.
                const t=Math.min(total,pos+Math.min(now-last,250)*Number(speed.value)/1000);
                last=now;
                if(stopAt>=0&&t>=events[stopAt].t)return jump(stopAt);
                choose(T.indexAt(events,t),false,false,t);
                if(t>=total) pause(); else frame=requestAnimationFrame(tick);
            }
            frame=requestAnimationFrame(tick);
        }
        function rowHeight(){return parseFloat(css('control-height'));}
        function rows(){
            const h=rowHeight()||list.clientHeight||1;
            spacer.style.height=groups.length*h+'px';
            const next=document.createElement('div');
            const first=Math.floor(list.scrollTop/h);
            for(const g of groups.slice(first,first+Math.ceil(list.clientHeight/h)+2)){
                const e=events[g.ids[0]];
                const b=button(next,'',ev=>{
                    pause();
                    if(cutting)cutAt(e.i);
                    else choose(e.i,ev.ctrlKey||ev.metaKey,ev.shiftKey);
                });
                b.dataset.key=g.row;
                b.style.top=g.row*h+'px';
                b.setAttribute('aria-pressed',view.selected.has(e.i));
                make(b,'small','',String(g.row+1));
                const text=make(b,'span','',describe(e));
                icon(text,glyph(e),color(e));
                b.title=describe(e);
                make(b,'time','',fmt(e.t));
            }
            patchChildren(spacer,next,(kept,b)=>{
                kept.replaceChildren(...b.childNodes);
                kept.onclick=b.onclick;
                kept.title=b.title;
                kept.setAttribute('aria-pressed',b.getAttribute('aria-pressed'));
            });
        }
        function refresh(){
            sceneTools.reset();
            pause();
            drag=null;      // 끄는 도중 고치면 놓을 때 옛 번호의 입력이 옮겨진다
            const same=events?.length===view.events.length;
            if(report)previous=same?report:null;
            if(!same)for(const key of omitted)if(typeof key==='string')omitted.delete(key);
            events=view.events;
            if(report)evaluate();
            pairs=R.pairPartners(events);
            groups=[];groupAt=[];
            for(const e of events){
                const mate=pairs.get(e.i);
                const first=mate===undefined?e.i:Math.min(e.i,mate,pairs.get(mate));
                if(!groupAt[first])groups.push(groupAt[first]={row:groups.length,ids:[]});
                groupAt[e.i]=groupAt[first];
                groupAt[first].ids.push(e.i);
            }
            holes=R.activeHoles(events,rec.holes);
            total=Math.max(.1,events.at(-1)?.waitEnd||0);
            bounds=R.markerBounds(events,{screen:view.screen});
            background=null;
            count.textContent=tr('입력 {count}개').replace('{count}',groups.length);
            undo.disabled=!rec.undo.length;
            redo.disabled=!rec.future.length;
            at=clamp(at,0,Math.max(0,events.length-1));
            // 입력 수가 그대로면(시간·값 고치기) 고른 것을 그대로 두어 이어서 고칠 수 있게 한다.
            const kept=same?[...new Set([...view.selected].map(i=>groupAt[i]))].flatMap(g=>g.ids):[];
            view.selected=new Set(kept.length?kept:groupAt[at]?.ids);
            if(kept.length&&!view.selected.has(at))at=kept[0];
            if(!same)anchor=at;
            pos=events[at]?.t||0;
            layout();inspect();
        }
        function history(forward){
            const future=rec.future;        // _recEditPushUndo가 비우므로 끝에 되돌려 놓는다
            if(forward){
                if(!future.length)return;
                app._recEditPushUndo();
                const {snap,holes}=future.pop();
                for(const k of app._recArrays()) if(!(k in snap)) delete a[k];
                Object.assign(a,snap);
                rec.original=snap.original;
                rec.holes=holes;
                document.getElementById('edit-playback-speed').value=R.recordedSpeed(a.playback_speed);
                app._recEditRefresh();
            } else {
                if(!rec.undo.length)return;
                const oldest=rec.undo[0],oldHole=rec.holeUndo[0],full=rec.undo.length===200;
                app._recEditPushUndo();
                future.push({snap:rec.undo.pop(),holes:rec.holeUndo.pop()});
                if(full){rec.undo.unshift(oldest);rec.holeUndo.unshift(oldHole);}
                app.recEditUndo();
            }
            rec.future=future;
            refresh();
        }
        // ↑↓로 이어 고친 것은 되돌리기 하나다. 다른 키를 누르거나 칸을 떠나거나 다른 편집이 끼면 새로 시작한다.
        let stepping=false,stepped=null;
        function mutate(fn){
            if(!stepping||!stepped||rec.undo.at(-1)!==stepped)app._recEditPushUndo();
            stepped=stepping?rec.undo.at(-1):null;
            fn();
            app._recEditRefresh();
            refresh();
        }
        function setWait(i,seconds){
            const e=events[i];
            const raw=seconds*app._recEditPlaybackOptions().speed/R.unitSeconds(e.unit);
            app._recEditArray(a,'intervals',i+1)[i]=Math.round(raw*1e6)/1e6;
        }
        function remove(){
            if(!view.selected.size)return;
            const drop=R.withPairs(events,view.selected);
            at=Math.min(...view.selected);
            if(keep) app.recEditDelete();
            else mutate(()=>{
                rec.holes=R.holesAfterDelete(events,drop,rec.holes,{pull:true});
                const keep=(_,i)=>!drop.has(i);
                rec.original=rec.original.filter(keep);
                for(const k of app._recArrays()) if(Array.isArray(a[k])) a[k]=a[k].filter(keep);
            });
            refresh();
        }
        let shown;
        function inspect(){
            // 다른 입력을 고르면 칸을 새로 만든다 - 남겨 두면 앞 입력에 친 글자를 브라우저가 이 칸에 되살린다.
            const chosen=[...view.selected].map(omitKey).join();
            if(chosen!==shown){properties.replaceChildren();stepping=false;stepped=null;}
            shown=chosen;
            const next=document.createElement('div');
            fields(next);
            patchChildren(properties,next,(kept,el)=>{
                const box=kept.querySelector('input,select'),fresh=el.querySelector('input,select');
                if(!box){kept.onclick=el.onclick;return;}
                kept.firstChild.textContent=el.firstChild.textContent;
                if(box.innerHTML!==fresh.innerHTML)box.innerHTML=fresh.innerHTML;
                box.value=box.defaultValue=fresh.value;
                box.onchange=fresh.onchange;
            });
        }
        function fields(properties){
            const ids=[...view.selected].filter(i=>groupAt[i].ids[0]===i),ev=events[ids[0]];
            const heading=sideInfo;
            heading.textContent=ids.length>1?ids.length+tr('개 선택함'):ev?labelOf(ev)+'  #'+(groupAt[ev.i].row+1):'';
            if(ev&&ids.length===1)icon(heading,glyph(ev),color(ev));
            if(!ev)return;
            const old=base[rec.original[ev.i]];
            if(old&&category(ev)==='click'&&(old.x!==ev.x||old.y!==ev.y))
                make(properties,'h5','',[old.x,old.y].join(', ')+' → '+[ev.x,ev.y].join(', '));
            function field(title,value,change,options){
                const wrap=make(properties,'label',/[XY]$/.test(title)?'nle-axis':'');
                make(wrap,'span','',tr(title));
                if(!change){make(wrap,'strong','',String(value));return;}
                wrap.dataset.key=options?'type':title;
                const input=make(wrap,options?'select':'input','input-field');
                if(options) for(const k of options) input.add(new Option(name({...ev,type:k}),k));
                else if(typeof value!=='string'){input.type='number';input.step='any';}     // 빈 좌표(null)도 숫자 칸
                input.value=value;
                input.defaultValue=input.value;     // 적용된 값 - 다르면 아직 적용 안 한 글자가 있다
                input.onkeydown=e=>{
                    stepping=(e.key==='ArrowUp'||e.key==='ArrowDown')&&!e.ctrlKey&&!e.metaKey;
                    if(!stepping)stepped=null;
                };
                input.onkeyup=()=>{stepping=false;};
                input.onblur=()=>{stepping=false;stepped=null;};
                input.onchange=({target})=>{
                    if(!target.value.trim()||!target.checkValidity())return inspect();
                    change(typeof value==='string'?target.value:Number(target.value));
                };
            }

            const common=fn=>ids.every(i=>fn(events[i])===fn(ev));
            if(common(e=>e.type)){
                const cat=category(ev);
                const types=['left','right','middle','double','move','scroll_up','scroll_down','key_tap'];
                const canChange=ids.length===1&&types.includes(ev.type);
                if(canChange) field(cat==='click'?'버튼':'종류',ev.type,v=>mutate(()=>{
                    app._recEditArray(a,'buttons',ev.i+1)[ev.i]=v;
                }),types);

                if(cat==='key'&&common(e=>e.key)) field('키 이름',ev.key,v=>mutate(()=>{
                    for(const i of R.withPairs(events,ids)) app._recEditArray(a,'keys',i+1)[i]=v.trim();
                }));
                if(cat!=='key')make(properties,'h5','',tr('위치'));
                if(cat!=='key') for(const [axis,key] of ['x','y'].entries()){
                    if(common(e=>e[key])) field(cat==='drag'?(axis?'시작 Y':'시작 X'):key.toUpperCase(),ev[key],v=>mutate(()=>{
                        for(const i of ids){
                            a.coords[i]=[...(a.coords[i]||[0,0])];
                            a.coords[i][axis]=Math.round(v);
                            if(cat==='drag') app._recRebasePath(a,ev.type==='drag'?i:i-1);
                        }
                    }));
                }
                if(cat==='drag'&&ids.every(i=>pairs.has(i))) for(const [axis,key] of ['ex','ey'].entries()){
                    if(common(e=>e[key]))field(axis?'끝 Y':'끝 X',ev[key],v=>mutate(()=>{
                        for(const i of ids){
                            const j=pairs.get(i);
                            a.coords[j]=[...a.coords[j]];
                            a.coords[j][axis]=Math.round(v);
                            app._recRebasePath(a,i);
                        }
                    }));
                }
                make(properties,'h5','',tr('시간'));
                // paired keys use two timestamps, not durations.
                if(cat==='key'&&ids.length===1&&pairs.has(ev.i)){
                    const first=Math.min(ev.i,pairs.get(ev.i)),last=Math.max(ev.i,pairs.get(ev.i));
                    const held=events[last].t-events[first].t;
                    field('누름 시간 (초)',Number(held.toFixed(3)),seconds=>{
                        const more=Math.max(0,seconds)-held,gap=i=>events[i].waitEnd-events[i].end;
                        // 자동 반복이 든 키는 마지막 반복 앞까지 고르게 줄인다. 사이에 다른 입력이 있으면 그 입력을 옮기지 않는다.
                        if(-more>gap(last-1)&&groupAt[last].ids.length===last-first+1)return mutate(()=>{
                            for(let i=first;i<last;i++)setWait(i,gap(i)*(held+more)/held);
                            if(last<events.length-1)setWait(last,gap(last)-more);
                        });
                        if(-more>gap(last-1)+.001)app.showToast(tr('누른 동안 다른 입력이 있어 그 입력 직전까지만 줄였습니다.'));
                        // 뒤 대기보다 길게 적으면 뒤 입력을 밀어 적은 값 그대로 넣는다(클릭과 같게).
                        const edits=last<events.length-1&&more>gap(last)?[[last-1,gap(last-1)+more],[last,0]]:
                            T.shift(events,new Set([last]),more);
                        if(edits.length) mutate(()=>edits.forEach(([i,w])=>setWait(i,w)));
                        else inspect();
                    });
                } else if(R.HOLD_TYPES.has(ev.type)&&common(e=>e.dur)){
                    // 저장값은 배속을 뺀 시간이다. 드래그는 재생이 10초에서 끊긴다(macro_core._recorded_path_duration).
                    const {speed}=app._recEditPlaybackOptions(),longest=cat==='drag'?10:Infinity;
                    field('누름 시간 (초)',Math.min(longest,Math.round(ev.dur/speed)/1000),v=>mutate(()=>{
                        for(const i of ids)app._recEditArray(a,'durations',i+1)[i]=Math.max(0,Math.round(Math.min(longest,v)*speed*1000));
                    }));
                }
                const picture=e=>app._recClickPicture?app._recClickPicture(e.i):a.click_snap_slots?.[e.i];
                if(cat==='click'&&common(picture)){
                    const pic=a.click_snaps?.[picture(ev)],left=a.click_snaps?.[a.click_snap_slots?.[ev.i]];
                    field('클릭 확인 이미지',tr(pic?'연결됨':left?'위치를 변경해 확인하지 않음':'없음'));
                    if(typeof pic==='string'&&/^[a-z0-9+/=]+$/i.test(pic))make(properties,'img').src='data:image/png;base64,'+pic;
                }
            }
            const wait=e=>e.i?Math.round((e.t-events[e.i-1].end)*1000):0;
            if(ids.every(i=>i>0)&&common(wait))field('앞 대기 (초)',wait(ev)/1000,v=>mutate(()=>{
                for(const i of ids)setWait(i-1,Math.max(0,v));
            }));
            if(ids.length>1&&!properties.querySelector('input,select'))
                make(properties,'p','',tr('공통 속성 없음'));
            // Shift를 누른 채 한 클릭을 지우면 자리는 묶음의 뒤 입력(키 뗌) 앞에 붙는다.
            const hole=groupAt[at].ids.find(i=>holes.has(i));
            if(hole!==undefined){
                make(properties,'h5','',tr('삭제한 위치'));
                make(properties,'p','',R.holeText(holes.get(hole)));
                button(properties,'괜찮음',()=>{app._recEditHoleAct('hole-ok',hole);refresh();}).dataset.key='hole-ok';
            }
        }

        function context(c){
            const ratio=devicePixelRatio||1;
            const w=c.clientWidth,h=c.clientHeight;
            if(c.width!==Math.round(w*ratio)||c.height!==Math.round(h*ratio)){
                c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);
            }
            const ctx=c.getContext('2d');
            ctx.setTransform(ratio,0,0,ratio,0,0);
            ctx.clearRect(0,0,w,h);
            ctx.font=css('fs-caption')+' '+style('font-family');
            ctx.textBaseline='middle';
            return ctx;
        }
        const lane=e=>({click:2,drag:2,key:3,move:4,scroll:4})[category(e)]||4;
        function end(e){
            const partner=pairs.get(e.i);
            return partner>e.i?Math.max(e.end,events[partner].t):e.end;
        }
        function metrics(){
            const h=canvas.clientHeight/((thumbs.length?6:4)+(report?1:0));
            return {h,top:thumbs.length?3*h:h};
        }
        function hit(x,y){
            const {h,top}=metrics();
            const row=Math.floor((y-top)/h)+2;
            const t=seconds(x);
            // 그려진 모양에서 몇 px 떨어졌나. 안에 든 블록이 먼저이고, 겹치면 나중에 그린 것이다.
            const gap=e=>category(e)==='click'||(end(e)-e.t)*scale<3?Math.max(0,Math.abs(e.t-t)*scale-4):
                Math.max(0,e.t-t,t-end(e))*scale;
            return events.filter(e=>lane(e)===row&&groupAt[e.i].ids[0]===e.i&&
                e.t<=t+7/scale&&end(e)>=t-7/scale).reduce((near,e)=>near&&gap(near)<gap(e)?near:e,undefined);
        }
        // count grouped starts per lane.
        const cells=new Map(),cellWidth=12;
        const cellKey=(row,x)=>row+':'+Math.floor(x/cellWidth);
        function draw(){
            const c=context(canvas),w=canvas.clientWidth,{h,top}=metrics();
            if(!w||!h)return;
            const x=t=>t*scale-scroll.scrollLeft;
            const left=scroll.scrollLeft/scale,right=left+w/scale;
            const line=css('border-color'),ink=css('text-secondary'),blue=css('fill-blue');
            const interval=[.01,.02,.05,.1,.2,.5,1,2,5,10,15,30,60,90,120,300,600,900,1800,3600]
                .find(v=>v*scale>=76)||Math.ceil(90/scale);
            const head=x(pos);
            c.fillStyle=css('bg-color');
            for(let row=0;row<(report?4:3);row+=2)c.fillRect(0,top+row*h,w,h);
            c.fillStyle=line;
            for(let i=0;i<3;i++)c.fillRect(0,top+i*h,w,1);
            for(let t=Math.floor(left/interval)*interval;t<=right;t+=interval){
                const tick=fmt(t);
                const u=x(t);
                c.fillStyle=line;c.fillRect(u,h*.75,1,h*.25);
                for(let j=1;j<5;j++)c.fillRect(u+j*interval*scale/5,h*.88,1,h*.12);
                c.fillStyle=ink;
                const tx=u+3;
                c.fillText(tick,tx,h*.4);
            }
            if(thumbs.length){
                const width=h*3.45;
                let previous=-Infinity;
                const density=Number(zoom.value)>0?width:width*1.25;
                for(let i=0;i<source.count;i++){
                    const u=x(total*i/source.count);
                    if(u<previous+density)continue;
                    previous=u;
                    if(u>=w||u+width<=0)continue;
                    // 그 시각에 가장 가까운 사진. 아직 안 온 사진 자리는 비워 둔다.
                    const want=moment(total*i/source.count)??source.shots[i];
                    let near=0;
                    source.shots.forEach((s,k)=>{if(Math.abs(s-want)<Math.abs(source.shots[near]-want))near=k;});
                    if(thumbs[near])c.drawImage(thumbs[near],u,h+3,width,h*2-6);
                }
            }
            cells.clear();
            const colors={},seen=new Map();
            let peak=0;
            for(const g of groups){
                const e=events[g.ids[0]];
                if(e.t>right)break;
                if(e.t<left)continue;
                const p=x(e.t),row=lane(e),key=cellKey(row,p);
                if(!cells.has(key))cells.set(key,{row,start:Math.floor(p/cellWidth)*cellWidth,n:0});
                peak=Math.max(peak,++cells.get(key).n);
            }
            const dense=groups.length>total*scale||peak>cellWidth;
            canvas.dataset.density=String(dense);
            if(!dense)cells.clear();
            c.save();
            for(const {row,start,n} of cells.values()){
                c.fillStyle=css(['rk-click','rk-key','rk-scroll'][row-2]);
                const ratio=n/Math.max(peak,2);
                c.globalAlpha=.18+.82*ratio;
                const height=h*(.12+.5*ratio);
                c.fillRect(start,top+h*(row-1.5)-height/2,cellWidth-1,height);
            }
            c.restore();
            for(const group of groups){
                const e=events[group.ids[0]];
                if(e.t>right)break;
                if(end(e)<left)continue;
                const p=x(e.t),y=top+h*(lane(e)-1.5),cat=category(e);
                const selected=view.selected.has(e.i),width=(end(e)-e.t)*scale;
                const col=colors[cat]??=color(e);
                for(const i of group.ids)if(holes.has(i)){
                    const spot=x(events[i].t);
                    c.fillStyle=css('st-paused-bg');c.fillRect(spot-7,top,14,h*3);
                    c.fillStyle=css('st-paused');c.fillText('!',spot-2,top+h*.2);
                }
                if(dense&&!selected)continue;
                if(!selected&&p-(seen.get(y)??-Infinity)<(width<3?4:2))continue;
                seen.set(y,p);
                c.save();
                c.globalAlpha=selected?1:.68;
                // Claude Code: 이름이 적히는 넓은 블록은 밝히지 않은 색 - 흰 글자가 밝힌 색 위에서 흐려진다.
                const labelled=width>60&&cat!=='click';
                c.fillStyle=labelled?raw('rk-'+cat)||col:col;
                if(selected){c.shadowColor=col;c.shadowBlur=8;}
                c.beginPath();
                if(cat==='click'||width<3)c.arc(clamp(p,5,w-5),y,selected?7:4,0,Math.PI*2);
                else c.roundRect(p,y-h*.24,width,h*.48,4);
                c.fill();
                if(selected){c.shadowBlur=0;c.strokeStyle=css('text-primary');c.lineWidth=2;c.stroke();}
                if(labelled){
                    c.clip();c.fillStyle=css('on-accent');c.fillText(labelOf(e),p+5,y);
                }
                c.restore();
            }
            if(report){
                const y=top+3*h;
                c.fillStyle=line;c.fillRect(0,y,w,1);
                const palette={};
                for(const state of ['idle','success','paused','error']){
                    c.fillStyle=palette[state]=css('st-'+state);
                    report.forEach((r,i)=>{
                        if(r.state!==state||r.edited<left||r.edited>right)return;
                        const p=clamp(x(r.edited),4,w-4);
                        c.fillRect(p-4,y+h*.22,8,h*.56);
                    });
                }
            }
            if(head>=-1&&head<=w+1){
                c.fillStyle=blue;c.fillRect(clamp(head,1,w-1)-1,h*.8,2,h*5.2);
                c.beginPath();c.moveTo(head-6,h*.7);c.lineTo(head+6,h*.7);c.lineTo(head,h);c.fill();
            }
        }
        function monitor(){
            const c=context(overlay),w=overlay.clientWidth,h=overlay.clientHeight;
            const e=events[at];
            if(!e||!w||!h)return;
            const geo=scenes?.geometry(media.id)?.bounds||source?.bounds;
            const b=mediaReady&&geo?{x:geo[0],y:geo[1],w:geo[2]-geo[0],h:geo[3]-geo[1]}:
                mediaReady&&view.screen?view.screen:bounds;
            const s=Math.min(w/b.w,h/b.h);
            const point=(x,y)=>[(x-b.x-b.w/2)*s+w/2,(y-b.y-b.h/2)*s+h/2];
            if(!mediaReady){
                if(!background){
                    background=document.createElement('canvas');
                    background.width=overlay.width;background.height=overlay.height;
                    const ctx=background.getContext('2d');
                    ctx.scale(devicePixelRatio,devicePixelRatio);
                    ctx.strokeStyle=css('border-strong');ctx.lineWidth=1;
                    ctx.setLineDash([4,5]);ctx.beginPath();
                    for(const item of events)if(category(item)!=='key')ctx.lineTo(...point(item.x,item.y));
                    ctx.stroke();ctx.setLineDash([]);
                    const colors={};
                    for(const item of events)if(category(item)!=='key'){
                        ctx.fillStyle=colors[category(item)]??=color(item);
                        ctx.beginPath();ctx.arc(...point(item.x,item.y),5,0,Math.PI*2);ctx.fill();
                    }
                }
                c.drawImage(background,0,0,w,h);
            }
            sceneTools.paint(c);
            if(category(e)==='key')return;
            // Claude Code (2026-12-22): 창 기준 좌표는 녹화 때 창이 화면 어디에 있었는지 몰라 사진 위 자리를 알 수 없다.
            // 그리면 엉뚱한 곳을 눌렀다고 보인다.
            if(mediaReady&&(edit.action.coord_space==='relative'||source?.unplaced))return;
            const start=e.type==='drag_end'?events[at-1]:e;
            let cursor=point(e.x,e.y);
            if(start?.type==='drag'&&start.ex!=null){
                const path=[[start.x,start.y],...(start.path||[]).filter(Array.isArray),[start.ex,start.ey]];
                c.strokeStyle=css('rk-drag');c.lineWidth=3;c.beginPath();
                for(const p of path)c.lineTo(...point(...p));
                c.stroke();
                const f=clamp((pos-start.t)/Math.max(.001,start.end-start.t),0,1);
                const p=R.pathPointAt(path,f);
                cursor=point(p.x,p.y);
            }
            c.beginPath();c.arc(...cursor,14,0,Math.PI*2);c.lineWidth=3;c.strokeStyle=color(e);c.stroke();
            c.beginPath();c.arc(...cursor,5,0,Math.PI*2);c.fillStyle=color(e);c.fill();
        }
        function render(){
            const e=events[at];
            clock.textContent=fmt(pos)+' / '+fmt(total);
            tag.textContent=e?'#'+(groupAt[at].row+1)+'  '+labelOf(events[groupAt[at].ids[0]]):'';
            if(report)status();
            if(e&&source){
                const slot=report?report[at]?.slot:rec.original[at];
                // 끝에 새로 넣은 입력은 견줄 녹화 입력이 없다.
                source.seek(base[slot]?slot:null,report||pos<=e.t?null:moment(pos));
            }
            draw();monitor();
        }
        function layout(){
            if(dead||suspended)return;
            background=null;
            const left=scale?scroll.scrollLeft/scale:0;
            scale=Math.max(1,canvas.clientWidth)*2**Number(zoom.value)/total;
            extent.style.width=total*scale+'px';
            scroll.scrollLeft=left*scale;       // 창 크기가 바뀌어도 보던 시각을 그대로 보인다
            rows();render();
        }
        function magnify(v,x=clamp(pos*scale-scroll.scrollLeft,0,canvas.clientWidth)){
            const time=(scroll.scrollLeft+x)/scale;
            zoom.value=v;
            scroll.hidden=Number(zoom.value)===0;
            layout();
            scroll.scrollLeft=time*scale-x;
        }
        scroll.hidden=true;
        zoom.oninput=()=>magnify(zoom.value);
        canvas.onwheel=e=>{
            e.preventDefault();
            const delta=e.deltaY||e.deltaX;
            if(e.ctrlKey)magnify(Number(zoom.value)-Math.sign(delta)*.5,e.offsetX);
            else scroll.scrollLeft+=delta;
        };
        scroll.onscroll=draw;list.onscroll=rows;
        const timeAt=x=>(x+scroll.scrollLeft)/scale,seconds=x=>clamp(timeAt(x),0,total);
        canvas.onpointerdown=e=>{
            if(!events.length||e.button!==0)return;
            let target=cells.size?null:hit(e.offsetX,e.offsetY);
            if(document.activeElement?.closest('.nle-side')){
                document.activeElement.blur();      // 치던 값이 적용되어 블록이 밀린다 - 누른 블록은 그 전에 정했다
                target=target&&events[target.i];
            }
            pause();
            const t=seconds(e.offsetX);
            if(report&&e.offsetY>=metrics().top+3*metrics().h){
                const i=report.reduce((best,r,j)=>Math.abs(r.edited-t)<Math.abs(report[best].edited-t)?j:best,0);
                return jump(stopAt>=0&&Math.abs(events[stopAt].t-t)*scale<6?stopAt:i);
            }
            // 빈 대기를 누르면 다음 입력 앞에서 나눈다. 7px은 블록을 누를 때와 같은 여유다.
            if(cutting){
                if(target)return cutAt(target.i);
                const starts=groups.map(g=>events[g.ids[0]]),n=T.indexAt(starts,t),far=i=>Math.abs((starts[i]?.t??Infinity)-t)*scale;
                return cutAt(starts[far(n)<=7&&far(n)<=far(n+1)?n:n+1]?.i);
            }
            if(e.isTrusted)canvas.setPointerCapture(e.pointerId);
            if(target){
                const chosen=view.selected.has(target.i)&&!e.ctrlKey&&!e.shiftKey;
                if(!chosen)choose(target.i,e.ctrlKey,e.shiftKey,null,false);
                drag={t:timeAt(e.offsetX),origin:target.t,ids:R.withPairs(events,view.selected),x:e.offsetX,only:chosen?target.i:null};
            }else{
                drag={};choose(T.indexAt(events,t),false,false,t,false);
            }
        };
        canvas.onpointermove=e=>{
            if(drag&&!(e.buttons&1))canvas.onpointercancel();      // 단추를 뗀 신호를 놓쳤다 - 블록이 계속 따라오지 않게
            if(!drag){
                const {h,top}=metrics();
                const cell=cells.get(cellKey(Math.floor((e.offsetY-top)/h)+2,e.offsetX));
                if(cell){
                    canvas.title=tr('입력 {count}개').replace('{count}',cell.n)+' · '+fmt(Math.floor(seconds(cell.start)))+'~'+fmt(Math.ceil(seconds(cell.start+cellWidth)));
                    return;
                }
                const ev=hit(e.offsetX,e.offsetY);
                canvas.title=ev?describe(ev)+' · '+fmt(ev.t)+(category(ev)==='key'?'':' · X '+ev.x+'  Y '+ev.y):'';
                return;
            }
            const t=seconds(e.offsetX);
            if(!drag.ids)return choose(T.indexAt(events,t),false,false,t,false);
            // Claude Code: 누르기만 해도 손 떨림 1px에 스냅이 걸려 시간이 바뀌었다(2026-12-20 실사용 시험).
            // 4px 넘게 움직였을 때만 끌기로 본다.
            if(!drag.moved){
                if(Math.abs(e.offsetX-drag.x)<4)return;
                drag.moved=true;
            }
            let dest=drag.origin+timeAt(e.offsetX)-drag.t;
            if(snapping)dest=T.snap(dest,[Math.round(dest*10)/10,drag.origin,
                ...events.filter(ev=>!drag.ids.has(ev.i)).map(ev=>ev.t)],8/scale);
            drag.edits=T.shift(events,drag.ids,dest-drag.origin);
            pos=Math.max(0,dest);render();
        };
        canvas.onpointerup=()=>{
            const {edits,moved,only}=drag||{};
            if(edits?.length)mutate(()=>edits.forEach(([i,w])=>setWait(i,w)));
            else if(!moved&&only!=null)choose(only,false,false,null,false);
            canvas.onpointercancel();
        };
        canvas.onpointercancel=()=>{
            const moved=drag?.moved;drag=null;
            // Claude Code: 못 옮기는 입력(첫 입력 등)을 끌면 시간 선만 끌려간 채 남았다 - 고른 입력으로 되돌린다.
            if(moved){pos=events[at].t;render();}
        };
        const covered=()=>dead||document.querySelector('.modal-overlay:not(#action-edit-modal)[style*="display: flex"]')?.getClientRects().length||
            document.querySelector('dialog[open]')||!host.getClientRects().length;
        rec.timelineHistory=forward=>{if(!covered())history(forward);};
        function keys(e){
            if(covered())return;
            const k=e.key.toLowerCase(),command=e.ctrlKey||e.metaKey;
            const box=e.target.closest?.('input,textarea,select,[contenteditable=true]'),slider=box?.type==='range';
            // 글자를 치는 칸은 제 키를 쓴다. 고르기 칸과 적용 안 한 글자가 없는 속성 칸은 Ctrl+Z·Y를, 종류 칸은 ←→도,
            // 확대 막대는 화살표 말고 모두 여기서 받는다.
            const own=properties.contains(box),choice=box?.tagName==='SELECT';
            const applied=own&&!box.validity.badInput&&box.value===box.defaultValue;
            if(box&&!slider&&!(command?choice||applied:own&&choice&&(k==='arrowleft'||k==='arrowright'))||slider&&k.startsWith('arrow'))return;
            // Tab으로 간 단추의 Space는 그 단추를 누른다. 마우스로 누른 단추에 남은 초점은 재생을 막지 않는다.
            if(k===' '&&(tabbed&&e.target.closest?.('button,summary')||e.target.closest?.('.nle-options')))return;
            const fn=command?({z:()=>history(e.shiftKey),y:()=>history(true)})[k]:
                ({' ':toggle,arrowleft:()=>step(-1),arrowright:()=>step(1),delete:remove})[k];
            if(!fn)return;
            e.preventDefault();e.stopImmediatePropagation();fn();
        }
        window.addEventListener('keydown',keys,true);
        // 마우스로 누른 단추도 키를 누르는 순간 :focus-visible이 된다 - 초점이 올 때 적어 둔다.
        let tabbed=false;
        const focused=e=>{
            tabbed=e.target.matches(':focus-visible');
            if(properties.contains(e.target))pause();       // 재생이 다음 입력으로 넘어가면 치던 칸이 바뀐다
        };
        window.addEventListener('focusin',focused);
        const resize=new ResizeObserver(layout);resize.observe(track);resize.observe(stage);
        const sideResize=new ResizeObserver(entries=>{
            const wait=side.querySelector('.nle-wait:not([hidden])');
            if(wait&&entries.some(entry=>entry.target===side))side.scrollTop=side.scrollHeight;
            scrollHint();
        });
        for(const section of [side,...side.children])sideResize.observe(section);
        const retheme=()=>{styles={};layout();};
        const theme=new MutationObserver(retheme);theme.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
        systemDark.addEventListener('change',retheme);
        at=[...view.selected][0]||0;
        setCut(false);refresh();
        const showScenes=seq=>scenes?.mount(media.id,{action:edit.actionId,seq},view,rec,true,{
            ready(adapter){source=adapter;if(suspended)source.suspend();else render();},
            show(){const first=!mediaReady;mediaReady=true;absent.textContent='';if(first&&report){evaluate();status();draw();}monitor();},
            strip(images){rail.classList.add('has-scenes');thumbs=images;canvas.dataset.samples=images.length;draw();},
            missing(text){absent.textContent=text;},
            reopened:render,
            clear(){absent.textContent='';sceneTools.reset();rail.classList.remove('has-scenes');mediaReady=false;thumbs=[];if(report){pause();evaluate();status();}delete canvas.dataset.samples;draw();monitor();}
        });
        showScenes(app.appState.opened_seq);
        const dispose=()=>{
            dead=true;pause();resize.disconnect();sideResize.disconnect();theme.disconnect();
            window.removeEventListener('keydown',keys,true);window.removeEventListener('focusin',focused);
            systemDark.removeEventListener('change',retheme);
            delete rec.timelineHistory;
            scenes?.dispose(media.id);host.remove();
            if(app._recEdit!==rec||!slot.querySelector('#scene-editor'))return;
            scenes?.mount('scene-editor',{action:edit.actionId,seq:app.appState.opened_seq},view,rec);
            view.resume?.();
        };
        dispose.suspend=()=>{suspended=true;pause();source?.suspend();};
        dispose.resume=reopened=>{
            suspended=false;
            // 매크로가 다시 열리면 장면 칸도 닫힌다 - 새 번호로 다시 붙인다.
            if(reopened){source=null;showScenes(edit.recordEditContext.opened_seq);}
            else source?.resume();
            layout();
        };
        return dispose;
    }
    if(document.getElementById('action-edit-modal'))install();
    else document.addEventListener('DOMContentLoaded',install,{once:true});
})();
