// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 트리거 설정 창이 위치·짝·고를 수 없는 조합을 바르게 다루는가 (frontend/main.js, Step A)
//
//  - 설정 창을 열면 "연결할 액션"이 지금 위치를 정확히 가리키고, 위치를 안 바꾸고 저장하면
//    target_step_index=-1(그대로)을 보낸다. 예전엔 기본 선택이 짝 trigger_end 칸을 가리켜 선택지에
//    없으면 첫 액션으로 떨어졌고, 시간 제한만 고쳐 저장해도 트리거가 사이클 맨 앞으로 옮겨졌다.
//  - 여러 스텝을 한꺼번에 뺄 때 트리거의 짝 trigger_end도 같이 뺀다.
//  - 전체 실행의 대기(포그라운드) 트리거에서는 '이 사이클 중단'을, 백그라운드 트리거에서는
//    AI 판단 조건을 새로 고를 수 없다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const esc = v => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, esc, jsq: v => esc(JSON.stringify(String(v == null ? '' : v))), window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

// <select>의 실제 규칙을 흉내 낸다: 없는 값을 넣으면 아무것도 안 골라지고 value는 ''가 된다.
class FakeOption {
    constructor() { this.value = ''; this.text = ''; this.disabled = false; }
    get textContent() { return this.text; }
    set textContent(v) { this.text = v; }
}
class FakeSelect {
    constructor() { this.options = []; this._sel = -1; this.dataset = {}; this.style = {}; }
    set innerHTML(_) { this.options = []; this._sel = -1; }
    appendChild(o) { o.value = String(o.value); this.options.push(o); if (this._sel === -1) this._sel = 0; }
    get value() { return this._sel >= 0 ? this.options[this._sel].value : ''; }
    set value(v) { this._sel = this.options.findIndex(o => o.value === String(v)); }
    get selectedIndex() { return this._sel; }
    set selectedIndex(i) { this._sel = i; }
}
function el(value = '') {
    let v = String(value);   // 진짜 입력칸처럼 값은 늘 글자로 담긴다
    return { get value() { return v; }, set value(x) { v = String(x ?? ''); },
        innerHTML: '', textContent: '', style: {}, dataset: {}, checked: false,
        appendChild() {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] };
}

function client(state, selects = []) {
    const elements = {};
    selects.forEach(id => { elements[id] = new FakeSelect(); });
    const options = {};
    context.document = {
        getElementById: id => (elements[id] = elements[id] || el()),
        createElement: tag => (tag === 'option' ? new FakeOption() : el()),
        querySelector: sel => (options[sel] = options[sel] || new FakeOption()),
        querySelectorAll: () => [],
    };
    const c = Object.create(context.ApiClient.prototype);
    c.appState = state;
    c.posts = [];
    c.post = async (p, b) => { c.posts.push({ p, b }); return { status: p === 'cycle/trigger/edit' ? 'edited' : 'replaced' }; };
    c.getAppState = async () => {};
    c.showToast = () => {};
    c.confirmDialog = async () => true;
    c.elements = elements;
    c.options = options;
    return c;
}

const ACTIONS = { a: { id: 'a', name: 'A', type: 'single' }, b: { id: 'b', name: 'B', type: 'single' }, c: { id: 'c', name: 'C', type: 'single' } };
const A = { action_id: 'a' }, B = { action_id: 'b' }, C = { action_id: 'c' };
const T = (ci = 0) => ({ type: 'trigger', cond_index: ci, timeout: 3 });
const END = { type: 'trigger_end' };

async function openAndSave(steps, stepIdx, changeTo) {
    const state = { actions: ACTIONS, cycles: [{ name: '사이클', actions: steps }], conditions: [] };
    const c = client(state, ['trigger-bind-action', 'trigger-sequence-action']);
    c.openCycleTriggerModal(0, stepIdx, steps[stepIdx]);
    const shown = c.elements['trigger-bind-action'].value;
    if (changeTo !== undefined) c.elements['trigger-bind-action'].value = changeTo;
    c.elements['trigger-timeout'].value = '9';                    // 위치와 무관한 값만 고친다
    await c.saveCycleTriggerSettings();
    return { shown, sent: c.posts.find(p => p.p === 'cycle/trigger/edit').b.target_step_index };
}

async function testUnrelatedSaveNeverMoves() {
    // 방금 추가한 트리거(맨 끝, 짝이 바로 뒤) - 예전엔 여기서 첫 액션(0)이 보내졌다.
    let r = await openAndSave([A, B, C, T(), END], 3);
    assert.strictEqual(r.shown, '5', '현재 위치(맨 끝)를 가리키지 않는다');
    assert.strictEqual(r.sent, -1, '위치를 변경하지 않았는데 옮기라고 전송했다');
    // 중간 트리거: 바로 다음이 짝, 그 뒤가 B
    r = await openAndSave([A, T(), END, B, C], 1);
    assert.strictEqual(r.shown, '3');
    assert.strictEqual(r.sent, -1);
    // 첫 트리거
    r = await openAndSave([T(), END, A, B], 0);
    assert.strictEqual(r.shown, '2');
    assert.strictEqual(r.sent, -1);
    // 트리거가 여럿 - 다른 트리거와 그 짝을 건너뛰고 처음 나오는 액션
    r = await openAndSave([A, T(0), END, T(1), END, B], 1);
    assert.strictEqual(r.shown, '5');
    assert.strictEqual(r.sent, -1);
}

async function testExplicitChangeIsSent() {
    const r = await openAndSave([A, B, C, T(), END], 3, '1');
    assert.strictEqual(r.sent, 1, '선택한 위치를 전송하지 않았다');
}

async function testBulkRemoveTakesPair() {
    const state = { actions: ACTIONS, cycles: [{ name: '사이클', actions: [A, T(0), END, B, T(1), END, C] }], conditions: [] };
    const c = client(state);
    c._currentCycleIdx = () => 0;
    c._cycleSel = new Set([1]);
    await c.bulkCycleSteps('remove');
    const sent = c.posts.find(p => p.p === 'cycle/steps/replace').b.steps;
    assert.deepStrictEqual(sent.map(s => s.action_id || `${s.type}${s.cond_index ?? ''}`),
        ['a', 'b', 'trigger1', 'trigger_end', 'c'], '빠진 트리거의 짝만 함께 빠져야 한다');
}

function globalModal(item, conditions) {
    const state = { actions: ACTIONS, cycles: [{ name: '사이클', actions: [] }], conditions, global_sequence: [item] };
    const c = client(state, ['trigger-block-cond-select', 'trigger-block-target-cycle', 'trigger-block-target-action']);
    c.openTriggerSetupModal(0);
    return c;
}

function testForegroundCannotPickBreakCycle() {
    const conds = [{ cond_type: 'variable', name: '가', var_name: 'v', var_operator: '==', var_value: 1 }];
    const fg = globalModal({ type: 'trigger', condition_index: 0, is_background: false }, conds);
    ['trigger-block-after', 'trigger-block-not-detected'].forEach(id => {
        assert.strictEqual(fg.options[`#${id} option[value="break_cycle"]`].disabled, true, `${id}: 대기 트리거에서 선택할 수 있다`);
    });
    const bg = globalModal({ type: 'trigger', condition_index: 0, is_background: true }, conds);
    assert.strictEqual(bg.options['#trigger-block-after option[value="break_cycle"]'].disabled, false);
}

function testBackgroundCannotPickAgentCondition() {
    const conds = [{ cond_type: 'variable', name: '가', var_name: 'v', var_operator: '==', var_value: 1 },
        { cond_type: 'agent', name: 'AI', agent_prompt: '됐나요?' }];
    // Step C: 조건은 검색형 고르개(conditionPickerItems)로 고른다 - 같은 규칙을 그 모델에서 본다.
    const bg = globalModal({ type: 'trigger', condition_index: 0, is_background: true }, conds);
    assert.strictEqual(bg.conditionPickerContext('trigger-block'), 'bg', '창이 백그라운드 감시로 열리지 않았다');
    const items = bg.conditionPickerItems(bg.appState, 'bg');
    assert.strictEqual(items[1].disabled, true, '백그라운드에서 AI 판단 조건을 선택할 수 있다');
    assert.ok(items[1].reason.includes('백그라운드 감시에서는 사용할 수 없음'));
    assert.strictEqual(items[0].disabled, false);
    const fg = globalModal({ type: 'trigger', condition_index: 0, is_background: false }, conds);
    assert.strictEqual(fg.conditionPickerContext('trigger-block'), 'wait');
    assert.strictEqual(fg.conditionPickerItems(fg.appState, 'wait')[1].disabled, false, '대기 트리거의 AI 판단까지 차단했다');
}

(async () => {
    await testUnrelatedSaveNeverMoves();
    await testExplicitChangeIsSent();
    await testBulkRemoveTakesPair();
    testForegroundCannotPickBreakCycle();
    testBackgroundCannotPickAgentCondition();
    console.log('trigger settings position tests passed');
})().catch(e => { console.error(e); process.exit(1); });
