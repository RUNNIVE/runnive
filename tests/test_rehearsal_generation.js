// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('node:assert/strict');
const test = require('node:test');
global.window = {RecordScenes:{button:(text,onclick)=>({text,onclick})}};
require('../frontend/rehearsal_generation.js');

test('external generation is opt-in and a changed example invalidates preview', async () => {
    const rows = [], calls = [];
    const make = (tag, p, text) => {
        const el = {text,append(){},removeAttribute(){}};
        rows.push(el);
        return el;
    };
    const selects = [];
    const select = (_,title,list) => {
        const el = {value:list[0][0]};
        selects.push(el);
        return el;
    };
    const inputs = [];
    const field = (_,title,value) => { const el = {value}; inputs.push(el); return el; };
    const buttons = [];
    const button = (_,title,fn) => {const el = {fn}; buttons.push(el); return el;};
    const local = async (op, args) => {
        calls.push([op,args]);
        if (op === 'gen_send') return {candidate:'candidate-1'};
        if (op === 'gen_image') return new Blob(['synthetic']);
        if (op === 'gen_accept') return {id:'saved-1'};
        if (op === 'gen_review') return {enabled:true};
        if (op === 'gen_preview') return {token:'yes',provider:'OpenAI',payload:'synthetic'};
        return {};
    };
    let saved;
    const reset = window.RehearsalGeneration.wire({saved:async id=>{saved=id;},make,select,field,button,local,tr:x=>x,version:()=> 'scene',rects:{}});
    const [provider,label] = selects;
    const [generate,send] = buttons;
    assert.equal(provider.value,'local');
    assert.equal(label.value,'unknown');
    assert.equal(inputs[0].value,'');
    provider.value='OpenAI';
    provider.onchange();
    inputs[0].value='example';
    inputs[0].oninput();
    for (const v of ['unknown','sensitive','confidential']) {
        label.value=v;
        label.onchange();
        assert.equal(generate.disabled,true);
    }
    assert.equal(calls.length,0);
    label.value='public';
    label.onchange();
    await generate.fn();
    assert.equal(calls.at(-1)[0],'gen_preview');
    assert.equal(send.disabled,false);
    inputs[0].value='changed';
    inputs[0].oninput();
    assert.equal(send.disabled,true);
    await send.fn();
    assert.ok(!calls.some(([op])=>op==='gen_send'));
    await generate.fn();
    await send.fn();
    await send.fn();
    assert.equal(calls.filter(([op])=>op==='gen_send').length,1);
    assert.equal(calls.at(-1)[0],'gen_image');
    await buttons[2].fn();
    assert.equal(saved,undefined);
    inputs[2].checked=true;
    inputs[2].onchange();
    await buttons[2].fn();
    assert.equal(saved,'saved-1');
    reset();
    assert.equal(provider.value,'local');
    assert.equal(rows.filter(x=>x.text==='민감하거나 기밀인 작업·정보가 포함된 매크로에는 외부 API 생성을 절대 사용하지 마세요.').length,2);
});
