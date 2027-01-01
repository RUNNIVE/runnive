// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// Pure recording replay. Only slot numbers and timing evidence cross the scene boundary.
(function(root){
    function practice(base,events,slots,media,omit=new Set()){
        const {marks=[],times=[],bounds}=media||{};
        const first=marks.findIndex((m,i)=>Number.isInteger(m)&&base[i]);
        const zero=first<0?0:times[marks[first]]-base[first].t*1000;
        const radius=12*Math.max(.75,Math.min(3,media?.scale||1));
        // 지운 입력은 실패로 보지 않는다(Claude Code 2026-12-19): 녹화를 고칠 때 가장 흔한 일이 쓸데없는 이동·실수 클릭 지우기다.
        // 이동·스크롤은 화면을 바꾸지 않았다고 보고 넘어가고, 클릭·키·드래그를 지웠으면 다음 입력만 '확인 못 함'으로 두고 계속 검사한다.
        const soft=new Set(['move','scroll_up','scroll_down']);
        let expected=0,blocked=false,before=null,anchor=null;
        return events.map((event,i)=>{
            const id=slots[i],original=base[id],mark=marks[id];
            const result=(state,reason)=>({state,reason,slot:expected,edited:event.t,original:original?.t});
            if(blocked)return {...result('idle','stopped'),slot:id??expected};
            // Claude Code (2026-12-22): 기다린 시간은 바로 앞 입력부터 잰다. 녹화 시작부터의 총 시각으로 견주면
            // 앞부분을 '당기기'로 지우거나 '창 뒤에서 실행'으로 누름이 짧아졌을 때 멀쩡한 뒤 입력이 모두 실패였다.
            // 이동·스크롤은 촘촘해서 하나하나는 오차 안이어도 모이면 몇 초가 된다. 누르는 입력은 마지막 클릭·키(없으면 처음)부터의 합계도 본다.
            const last=before,since=anchor;
            if(original&&id!=null){
                before={id,end:event.end??event.t};
                if(!anchor||!soft.has(original.type))anchor=before;
            }
            if(omit.has(i))return {...result('idle','skip'),slot:id??expected};
            if(!original||id==null)return result('paused','added');
            const fail=reason=>{blocked=true;return result('error',reason);};
            if(id<expected||original.type!==event.type)return fail('order');
            let removed=false;
            for(let k=expected;k<id;k++)if(base[k]&&!soft.has(base[k].type))removed=true;
            expected=id;
            const key=['key_down','key_up','key_tap'].includes(event.type);
            const pointer=['left','right','double','middle','drag','drag_end','move','scroll_up','scroll_down'].includes(event.type);
            if(key&&!original.secret&&!event.secret&&event.key!==original.key)return fail('key');
            const outside=pointer&&bounds&&(original.x<bounds[0]||original.y<bounds[1]||
                original.x>=bounds[2]||original.y>=bounds[3]);
            const evidence=!outside&&Number.isInteger(mark)&&Number.isFinite(times[mark]);
            if(pointer&&!outside&&Math.hypot(event.x-original.x,event.y-original.y)>radius)return fail('position');
            // Estimate readiness conservatively from the last pre-input frame.
            // 클릭·키를 지운 바로 뒤는 얼마나 기다려야 할지 근거가 없어 '확인 못 함'에 맡긴다.
            const short=from=>{
                const prior=base[from.id],seen=times[marks[from.id]];
                const photo=!evidence?Infinity:Number.isFinite(seen)?prior.t+(times[mark]-seen)/1000:(times[mark]-zero)/1000;
                const need=Math.min(original.t,photo)-(prior.end??prior.t);
                return event.t-from.end+.08<need;
            };
            if(removed)anchor=before;
            else if(last&&(short(last)||event.type!=='move'&&short(since)))return fail(evidence?'early':'wait');
            const row=removed?result('paused','removed'):
                evidence&&(pointer||key)?result('success','match'):result('paused','unknown');
            expected++;
            return row;
        });
    }
    if(typeof module!=='undefined')module.exports=practice;
    else root.RecordPractice=practice;
})(globalThis);
