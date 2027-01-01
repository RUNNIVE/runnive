// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert=require('node:assert/strict');
const R=require('../frontend/record_review.js');
const run=require('../frontend/record_practice.js');
for(const snaps of [[],[0,null,null,null,null,null,1]]){
    const action={buttons:['left','drag','drag_end','key_down','key_up','scroll_down','right'],
        coords:Array.from({length:7},(_,i)=>[100+i*20,120]),intervals:[1,0,1,1,1,1,0],
        keys:['','','','a','a','',''],durations:[0,500],click_snap_slots:snaps};
    const base=R.eventsFromAction(action),ids=base.map(e=>e.i);
    const media={marks:ids,times:base.map(e=>5000+1000*e.t),bounds:[0,0,1024,768]};
    const check=(events=base,map=ids,skip=[],source=media)=>run(base,events,map,source,new Set(skip));
    const change=(i,props)=>check(base.map(e=>e.i===i?{...e,...props}:e));
    assert.ok(check().every(r=>r.state==='success'));
    assert.equal(change(6,{x:450})[6].reason,'position');
    assert.equal(change(6,{t:4})[6].reason,'early');
    assert.equal(change(3,{key:'b'})[3].reason,'key');
    // 지운 입력은 실패가 아니다(2026-12-19): 클릭·키를 빼면 다음 입력만 '확인 못 함', 이동·스크롤은 그냥 넘어간다.
    const skipClick=check(base,ids,[0]);
    assert.equal(skipClick[1].state,'paused');
    assert.equal(skipClick[1].reason,'removed');
    assert.ok(skipClick.slice(2).every(r=>r.state==='success'));
    const noScroll=check(base.filter(e=>e.i!==5),ids.filter(i=>i!==5));
    assert.ok(noScroll.every(r=>r.state==='success'),JSON.stringify(noScroll));
    const noKey=check(base.filter(e=>e.i!==3&&e.i!==4),ids.filter(i=>i!==3&&i!==4));
    assert.equal(noKey[3].reason,'removed');
    assert.ok(noKey.every(r=>r.state!=='error'));
    assert.equal(check([base[1],base[0],...base.slice(2)],[1,0,...ids.slice(2)])[1].reason,'order');
    const added=check([base[0],base[0],...base.slice(1)],[0,null,...ids.slice(1)]);
    assert.equal(added[1].state,'paused');
    assert.ok(added.slice(2).every(r=>r.state==='success'));
    assert.ok(check(base,ids,[],null).every(r=>r.state==='paused'));
    assert.equal(change(2,{x:10})[2].state,'error');
    assert.equal(check(base,ids,[],{...media,marks:[null,...ids.slice(1)]})[1].state,'success');
}

// Claude Code (2026-12-22): 기다린 시간은 녹화 시작부터의 총 시각이 아니라 바로 앞 입력부터 잰다.
{
    const kinds=['left','move','drag','drag_end','key_tap','right','left'];
    const action={buttons:kinds,coords:kinds.map((_,i)=>[100+i*10,100]),keys:kinds.map(k=>k==='key_tap'?'enter':''),
        durations:kinds.map(k=>k==='drag'||k==='key_tap'?800:100),intervals:kinds.map(()=>1)};
    const base=R.eventsFromAction(action),ids=base.map(e=>e.i);
    const media={marks:ids,times:base.map(e=>5000+1000*e.t)};
    const without=(drop,t=action)=>{
        const keep=(_,i)=>!drop.includes(i),cut={...t};
        for(const k of ['buttons','coords','keys','durations','intervals'])cut[k]=t[k].filter(keep);
        return [R.eventsFromAction(cut),ids.filter(i=>!drop.includes(i))];
    };
    for(const source of [media,null]){
        // 창 뒤에서 실행은 드래그·키를 누르고 있지 않아 총 시각이 당겨진다 - 손대지 않은 녹화가 실패하면 안 된다.
        const behind=R.eventsFromAction(action,{speed:1,inputMode:'background'});
        assert.ok(run(base,behind,ids,source).every(r=>r.state!=='error'),'background');
        // 앞부분을 '당기기'로 지워도 뒤 입력의 앞 대기는 그대로다.
        for(const drop of [[0],[0,1],[4]]){
            const rows=run(base,...without(drop),source);
            assert.ok(rows.every(r=>r.state!=='error'),drop+JSON.stringify(rows));
        }
        // 실제로 짧아진 대기는 계속 잡는다. 앞에서 더 기다렸어도 마찬가지다.
        const short=R.eventsFromAction({...action,intervals:[9,1,1,1,1,.2,1]});
        const row=run(base,short,ids,source);
        assert.equal(row.findIndex(r=>r.state==='error'),6);
        assert.equal(row[6].reason,source?'early':'wait');
    }
}

// Claude Code (2026-12-24): 촘촘한 이동·스크롤은 하나하나가 0.08초 오차 안이라, 다 합쳐 몇 초가 일러도 '모의 확인됨'이었다.
for(const dense of ['move','scroll_down']){
    const kinds=['left',...Array(50).fill(dense),'left','left'];
    const action={buttons:kinds,coords:kinds.map((_,i)=>[100+i,100]),keys:kinds.map(()=>''),durations:kinds.map(()=>0),intervals:kinds.map(()=>.06)};
    const base=R.eventsFromAction(action),ids=base.map(e=>e.i);
    const wait=(f,opts)=>R.eventsFromAction({...action,intervals:action.intervals.map(f)},opts);
    for(const source of [{marks:ids,times:base.map(e=>1000+1000*e.t)},null]){
        const early=events=>run(base,events,ids,source).findIndex(r=>r.state==='error');
        assert.equal(early(base),-1);
        assert.equal(early(wait(w=>w,{speed:1,inputMode:'background'})),-1);
        assert.ok(early(wait((w,i)=>i&&i<=50?0:w))>0,'대기를 0으로');
        assert.ok(early(wait(w=>w,{speed:2}))>0,'배속 2');
        // 이동을 당긴 만큼 클릭 앞에서 더 기다리면 클릭은 이르지 않다.
        if(dense==='move')assert.equal(early(wait((w,i)=>i&&i<50?0:i===50?w+3:w)),-1);
        // 클릭 하나를 '당기기'로 지우면 그 뒤로 다시 잰다.
        const keep=ids.filter(i=>i!==0),cut={...action};
        for(const k of ['buttons','coords','keys','durations','intervals'])cut[k]=action[k].filter((_,i)=>i!==0);
        assert.ok(run(base,R.eventsFromAction(cut),keep,source).every(r=>r.state!=='error'));
    }
}
// 멈춘 뒤의 입력도 자기 자리의 사진을 가리킨다 - 모두 실패한 입력의 사진을 열어 '대기 영역'까지 거절됐다.
{
    const action={buttons:Array(5).fill('left'),coords:[1,2,3,4,5].map(i=>[i*100,100]),keys:Array(5).fill(''),durations:Array(5).fill(0),intervals:Array(5).fill(1)};
    const base=R.eventsFromAction(action),rows=run(base,base.map(e=>e.i===1?{...e,x:900}:e),[0,1,2,3,4],null);
    assert.equal(rows[1].state,'error');
    assert.deepEqual(rows.map(r=>r.slot),[0,1,2,3,4]);
    // 여러 개를 잠깐 빼도 뺀 입력은 저마다 자기 사진이다. 새로 넣은 입력을 빼면 예전처럼 다음에 올 입력을 가리킨다.
    assert.deepEqual(run(base,base,[0,1,2,3,4],null,new Set([1,2,3])).map(r=>r.slot),[0,1,2,3,4]);
    assert.equal(run(base,[base[0],base[0],...base.slice(1)],[0,null,1,2,3,4],null,new Set([1]))[1].slot,1);
}
