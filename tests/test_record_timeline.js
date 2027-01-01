// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert=require('node:assert/strict');
const R=require('../frontend/record_review.js');
const T=require('../frontend/record_timeline.js');
const a={coords:Array(6).fill([10,20]),buttons:['left','key_down','move','key_up','drag','drag_end'],
 keys:['','a','','a','',''],intervals:[1,2,3,4,5,6],durations:[0,0,0,0,300,0]};
const ev=R.eventsFromAction(a);
assert.deepEqual(T.shift(ev,new Set([1,3]),1),[[0,2],[1,1],[2,4],[3,3]]);
assert.deepEqual(T.shift(ev,new Set([4,5]),-8),[[3,0]]);
assert.deepEqual(T.shift(ev,new Set([0]),2),[]);
assert.equal(a.intervals[0],1);
// 마지막 입력 뒤에는 지킬 입력이 없다: 끝 대기는 어느 쪽으로 옮겨도 그대로여서 왕복하면 원래대로 돌아온다.
assert.deepEqual(T.shift(ev,new Set([4,5]),50),[[3,54]]);
assert.deepEqual(T.shift(ev,new Set([1,4,5]),1),[[0,2],[1,1],[3,5]]);
// 스냅: 한도 안에서 가장 가까운 곳, 없으면 끈 자리 그대로.
assert.equal(T.snap(4.26,[4.3,4.27,4.2],.1),4.27);
assert.equal(T.snap(4.26,[4.3,4.2],.01),4.26);
const many=Array.from({length:6000},(_,i)=>({t:i/10}));
const start=performance.now();
for(let i=0;i<60000;i++) assert.equal(T.indexAt(many,i/100),Math.floor(i/10));
assert.ok(performance.now()-start<1000);
assert.equal(T.indexAt([],2),-1);
// 시각은 소수 첫째 자리까지 - 긴 녹화에서 0.44초·2:02.36처럼 섞이던 것(2026-12-19).
assert.equal(T.clockLabel(0),'0초');
assert.equal(T.clockLabel(2.2),'2.2초');
assert.equal(T.clockLabel(0.44),'0.4초');
assert.equal(T.clockLabel(59.96),'1:00');
assert.equal(T.clockLabel(122.36),'2:02.4');
assert.equal(T.clockLabel(90),'1:30');
assert.equal(T.clockLabel(6210.14),'1:43:30.1');
assert.equal(T.clockLabel(3600),'1:00:00');
assert.equal(T.clockLabel(2.2,'s'),'2.2s');
assert.equal(T.secondsLabel(0.16),'0.2초');
assert.equal(T.secondsLabel(0.04),'0.1초');
assert.equal(T.secondsLabel(0),'0초');

// Claude Code (2026-12-22): 타임라인의 한 시각에 녹화 때의 어느 순간을 보여 줄지.
{
    const at=(waits,t,{slots=[0,1,2],speed=1,marks=[0,2,4]}={})=>{
        let now=0;
        const events=slots.map((_,i)=>{const e={i,t:now};now+=waits[i]/speed;return e;});
        return T.moment(events,slots,{marks,times:[1000,2000,3000,4000,5000,6000]},t,speed);
    };
    assert.equal(at([2,2,1],1),2000);
    assert.equal(at([2,2,1],1,{speed:2}),3000);           // 2배속의 1초 = 녹화의 2초
    assert.equal(at([10,2,1],8),3000);                    // 대기를 늘리면 다음 입력 직전 화면에서 기다린다
    assert.equal(at([.5,2,1],.5),3000);                   // 대기를 줄여도 입력마다 제 화면
    assert.equal(at([2,2,1],3,{slots:[0,null,2]}),4000);  // 넣은 입력은 앞 장면에서 이어진다
    assert.equal(at([2,2,1],0,{marks:[null,2,4]}),3000);
    assert.equal(at([2,2,1],1,{marks:[]}),null);
}
