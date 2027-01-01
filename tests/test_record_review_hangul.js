// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 녹화 검토에서 한/영 키와 한글로 친 글자를 알아보게 보여 주는가(2026-11-08 실제 키보드 시험).
//
// 한국어 자판의 한/영 키는 키보드 훅에 'right alt'로 잡혀 목록에 'Alt 키'로 나왔고, 한글 상태로 녹화를 시작해 친
// '안녕'은 'dkssud' 글쇠로만 보였다. 녹화의 자판(0412)과 시작할 때의 한/영 상태를 받아 읽어 준다.
const assert = require('assert');
const R = require('../frontend/record_review.js');

function typing(keys) {
    const raw = [];
    let t = 0;
    for (const key of keys) { raw.push({ index: raw.length, type: 'key_tap', key, t: +t.toFixed(3), duration_ms: 60, x: 10, y: 10 }); t += 0.15; }
    return raw;
}

// 한국어 자판이면 오른쪽 Alt가 한/영이다.
R.eventsFromPending([], { keyboard_layout: '0412', ime_hangul: true });
assert.strictEqual(R.keyTitle('right alt'), '한/영');
// 다른 자판에서는 그대로 Alt다.
R.eventsFromPending([], { keyboard_layout: '0409', ime_hangul: null });
assert.notStrictEqual(R.keyTitle('right alt'), '한/영');

// 한글 상태로 시작해 친 글자는 처음부터 한글로 읽어 준다.
{
    const groups = R.groupEvents(R.eventsFromPending(typing([...'dkssud']), { keyboard_layout: '0412', ime_hangul: true }));
    const text = groups.find(g => g.kind === 'text');
    assert.ok(text, '텍스트 묶음이 있어야 한다');
    assert.strictEqual(text.hangul, '안녕');
}
// 영문 상태로 시작했으면(한/영을 누르기 전) 읽어 주지 않는다.
{
    const groups = R.groupEvents(R.eventsFromPending(typing([...'hello']), { keyboard_layout: '0412', ime_hangul: false }));
    assert.ok(!groups.some(g => g.hangul), '영문으로 시작한 텍스트를 한글로 읽으면 안 된다');
}
// 한국어 자판에서 오른쪽 Alt(한/영)를 누른 뒤 친 글자는 '한글이면 …'을 곁들인다.
{
    const raw = typing(['right alt', ...'dkssud']);
    const groups = R.groupEvents(R.eventsFromPending(raw, { keyboard_layout: '0412', ime_hangul: false }));
    assert.ok(groups.some(g => g.hangul === '안녕'), '한/영 뒤의 텍스트는 한글로 읽어 준다');
}
// 빠르게 쳐서 키가 겹친 녹화(실제 키보드에서 '안녕' → 한/영 → 'hello'를 친 그대로)도 글자 하나로 묶고,
// 한/영을 따라가 '안녕'만 한글로 읽는다('hello'를 'ㅗ디ㅣㅐ'로 읽지 않는다).
{
    const seq = ['down:d', 'down:k', 'up:d', 'down:s', 'up:k', 'up:s', 'down:s', 'down:u', 'up:s', 'down:d', 'up:u', 'up:d',
        'tap:right alt', 'tap:space', 'tap:h', 'tap:e', 'tap:l', 'tap:l', 'tap:o'];
    const raw = seq.map((s, i) => {
        const [kind, key] = s.split(':');
        return { index: i, type: `key_${kind}`, key, t: +(i * 0.08).toFixed(3), duration_ms: kind === 'tap' ? 60 : 0, x: 10, y: 10 };
    });
    const groups = R.groupEvents(R.eventsFromPending(raw, { keyboard_layout: '0412', ime_hangul: true }));
    const texts = groups.filter(g => g.kind === 'text');
    assert.strictEqual(texts[0].text, 'dkssud', '겹친 누름·뗌도 텍스트 하나로 묶는다');
    assert.strictEqual(texts[0].hangul, '안녕');
    assert.ok(/한글 “안녕”/.test(texts[0].meta), texts[0].meta);
    const hello = texts.find(g => g.text.includes('hello'));
    assert.ok(hello && !hello.hangul, '한/영으로 영문이 된 뒤의 텍스트는 한글로 읽지 않는다');
    assert.ok(groups.some(g => g.kind === 'key' && /한\/영/.test(g.label || '')), '한/영 키가 보인다');
}
// 저장된 녹화 액션도 같은 정보를 쓴다.
R.eventsFromAction({ type: 'record', keyboard_layout: '0412', ime_hangul: true, coords: [], buttons: [], keys: [] });
assert.strictEqual(R.keyTitle('right alt'), '한/영');

console.log('record review hangul tests passed');
