// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 9차(2026-11-22): 메모장에 사과/배/귤/포도를 목록 + '항목마다' 반복으로 적기. 도움을 4번 받았다.
//  1) 붙여넣기 창에서 ${항목}을 몰랐다 → '이번 항목' 단추   2) 변수에 값 저장 직접 입력이 한 줄 칸 → 여러 줄 칸
//  3) 리허설 "한 바퀴만"(엔진 쪽은 tests/test_for_each_rehearsal_r9.py)   4) 홈의 반복·대기 창에 '목록의 항목마다'가 없다 → 속성으로 가는 단추
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const els = {};
const el = id => (els[id] = els[id] || {
    id, style: {}, dataset: {}, hidden: false, innerText: '', innerHTML: '', textContent: '', value: '',
    classList: { toggle() {} }, querySelector: () => null, querySelectorAll: () => [],
    focus() {}, dispatchEvent(ev) { (this.events = this.events || []).push(ev.type); },
});
const context = vm.createContext({ console, setTimeout: () => 0, clearTimeout, Math, Date, JSON, window: {},
    Event: class { constructor(type) { this.type = type; } },
    document: { getElementById: el, querySelector: () => null, querySelectorAll: () => [], activeElement: null } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);
d.onPasteSourceChange = () => {};
d._setModalMode = () => {};
d.renderKeyEntryPreview = () => {};
d.uiMode = 'advanced';

// ── 1) 붙여넣기 창의 '이번 항목' 단추 ─────────────────────────────────────
d.appState = {
    current_cycle_idx: 0, actions: { p: { id: 'p', type: 'paste', source: 'text', text: '' } },
    cycles: [
        { name: '준비', loop_mode: 'once', actions: [] },
        { name: '과일마다', loop_mode: 'for_each', for_each_var: '과일', for_each_item_var: '과일하나', actions: [{ action_id: 'p' }] },
        { name: '기본', loop_mode: 'for_each', for_each_var: '목록', actions: [] },
    ],
};
d.openPasteModal();
assert.strictEqual(els['paste-foreach-hint'].hidden, true, '목록마다 실행되지 않는 사이클에는 버튼이 없다');
d.openPasteModal('p');
assert.strictEqual(els['paste-foreach-hint'].hidden, false, '수정하는 붙여넣기가 든 사이클이 목록마다 실행되면 보인다');
assert.strictEqual(els['paste-foreach-chip'].textContent, '이번 항목: ${과일하나}', '사이클의 항목 변수 이름을 사용한다');
d.appState.current_cycle_idx = 2;
d.openPasteModal();
assert.strictEqual(els['paste-foreach-chip'].textContent, '이번 항목: ${항목}', '항목 변수를 비우면 기본 이름 항목');

// 누르면 커서 자리에 넣고, 고친 것으로 보이게 input을 알린다
const box = el('paste-text');
box.value = '앞뒤';
box.selectionStart = box.selectionEnd = 1;
d.insertPasteForEachItem();
assert.strictEqual(box.value, '앞${항목}뒤');
assert.strictEqual(box.selectionStart, 1 + '${항목}'.length);
assert(box.events.includes('input'));
assert(html.includes('id="paste-foreach-hint"') && html.includes('onclick="api.insertPasteForEachItem()"'));

// ⌨️ 키보드 창: 키는 ${항목}을 못 치므로 붙여넣기로 안내만 한다
d.openKeyEntryModal();
assert.strictEqual(els['key-entry-foreach-hint'].hidden, false);
d.appState.current_cycle_idx = 0;
d.openKeyEntryModal();
assert.strictEqual(els['key-entry-foreach-hint'].hidden, true);
assert(/id="key-entry-foreach-hint"[^>]*hidden>[^<]*<code class="foreach-item-name">/.test(html));

// ── 2) 변수에 값 저장 직접 입력은 여러 줄 칸 ────────────────────────────────────
assert(/<textarea id="capture-literal" class="input-field" rows="3"/.test(html), '직접 입력란이 여러 줄이어야 목록을 적는다');
assert(!/<input[^>]*id="capture-literal"/.test(html));
assert(html.includes('한 줄에 하나씩 입력하면 목록이 됩니다'));

// ── 4) 홈의 '반복·대기 고치기'에서 사이클 속성으로 ───────────────────────
d._renderStepForEachHint({ type: 'cycle', cycle_index: 0 });
assert.strictEqual(els['step-loop-foreach-hint'].hidden, false);
assert(els['step-loop-foreach-text'].textContent.includes('🔧 속성'), els['step-loop-foreach-text'].textContent);
d._renderStepForEachHint({ type: 'cycle', cycle_index: 1 });
assert(els['step-loop-foreach-text'].textContent.includes('이미 ‘과일’ 목록의 항목마다'), '이미 목록마다 실행되면 그렇게 말한다');
d._renderStepForEachHint(null);
assert.strictEqual(els['step-loop-foreach-hint'].hidden, true, '액션 스텝 창에서는 숨긴다');
assert(source.includes('this._renderStepForEachHint(isGlobal ? step : null);'));

(async () => {
    d._renderStepForEachHint({ type: 'cycle', cycle_index: 1 });
    const calls = [];
    d.closeCycleStepModal = () => calls.push('close');
    d.openCycleSettings = ci => calls.push(['open', ci]);
    await d.openForEachCycleSettingsFromStep();
    assert.deepStrictEqual(calls, ['close', ['open', 1]], '그 사이클의 속성 창을 연다');
    assert(html.includes('onclick="api.openForEachCycleSettingsFromStep()"'));

    // ── 도움말도 같은 말을 한다 ──────────────────────────────────────────
    assert(html.includes('이번 항목: ${항목}</b> 버튼'), '도움말에 이번 항목 버튼');
    assert(html.includes('<span class="ui-icon ui-icon-settings" aria-hidden="true"></span> 이 사이클 속성 열기</b>를 눌러'), '도움말에 속성 바로 가기');
    assert(html.includes('4회차: 사과, 배, 귤, 포도'), '도움말에 리허설 회차');
    console.log('r9 for-each help passed');
})().catch(err => { console.error(err); process.exit(1); });
