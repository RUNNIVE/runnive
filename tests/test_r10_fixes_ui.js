// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 10차(2026-11-22) 화면 쪽 고침.
// a#1 사이클 머리줄 '🪟 창 안에서'(꺼져 있으면 켜고 속성 창), b#1 '＋ 이 사이클 뒤에 새 사이클', a#3 갈림길 실행할 액션은 비워 두고 고르게,
// b#4 다른 탭에 다녀와도 홈의 '새 액션이 들어갈 사이클' 그대로, a#4 찾을 창이 있으면 '전체 화면' 표시를 끈다, b#5 반복이 두 곳.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

class El {
    constructor(id = '') {
        this.id = id; this.style = {}; this.dataset = {}; this.innerText = ''; this.textContent = ''; this.value = '';
        this.hidden = false; this.options = []; this._html = ''; this._cls = new Set();
        const cls = this._cls;
        this.classList = { toggle: (c, on) => (on ? cls.add(c) : cls.delete(c)), add: c => cls.add(c), remove: c => cls.delete(c), contains: c => cls.has(c) };
    }
    get innerHTML() { return this._html; }
    set innerHTML(v) { this._html = String(v); if (v === '') this.options = []; }
    appendChild(c) { this.options.push(c); return c; }
    setAttribute() {}
    getAttribute(k) { return k === 'data-tab' ? this.tab : null; }
    querySelector() { return null; }
    querySelectorAll() { return []; }
    closest() { return null; }
    scrollIntoView() {}
    focus() {}
    select() {}
    addEventListener() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const nav = new El();
const document = {
    getElementById: get,
    createElement: () => new El(),
    querySelector: sel => (sel === '.nav-item.active' ? nav : null),
    querySelectorAll: () => [],
    activeElement: null,
};
const OL = require(path.join(ROOT, 'frontend', 'onelist.js'));
const window = { OrnelOneList: OL };
const context = vm.createContext({ console, setTimeout: (f) => { f(); return 0; }, clearTimeout, Math, Date, JSON, Number, window, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);
nav.tab = 'home';

const ACTIONS = { a: { id: 'a', name: '이름 붙여넣기', type: 'paste' }, b: { id: 'b', name: 'Enter', type: 'key_down' }, s: { id: 's', name: '저장', type: 'key_down' } };
const state = extra => Object.assign({
    actions: ACTIONS, conditions: [],
    cycles: [{ name: '출석 입력', actions: [{ action_id: 'a' }, { action_id: 'b' }] }, { name: '마무리', actions: [{ action_id: 's' }] }],
    global_sequence: [{ type: 'cycle', cycle_index: 0, loop_mode: 'count', loop_count: 3 }, { type: 'cycle', cycle_index: 1, loop_mode: 'once' }],
    current_cycle_idx: 0, opened_seq: 7, global_settings: {},
}, extra || {});

(async () => {
    // ── a#1 사이클 머리줄의 '🪟 창 안에서' ──
    c.appState = state();
    const model = OL.buildOneList(c.appState, c);
    const listHtml = OL.renderOneListHtml(model, { placing: true, manyBoxes: true });
    assert((listHtml.match(/data-ol-act="edit-window"/g) || []).length === 2, '창이 없는 사이클마다 🪟 창 안에서 단추');
    // 12차부터 맨 앞이 프로그램 실행인 사이클은 나눠서 묶는 _homeSoloWindow를 거친다(아니면 그대로 openBoxWindowSetting) - tests/test_r12_fixes_ui.js
    assert(source.includes("else if (act === 'edit-window') this._homeSoloWindow(num('ci'));"));
    const posts = [], toasts = [];
    c.post = async (url, body) => { posts.push([url, body]); return url === 'settings/app' ? { status: 'ok', settings: { enable_window_binding: true } } : { status: 'ok' }; };
    c.showToast = m => toasts.push(m);
    c.applyAppSettings = () => {};
    let opened = null;
    c.openCycleSettings = ci => { opened = ci; };
    c.onCycleWbEnabledChange = () => {};
    c.appSettings = { enable_window_binding: false };
    await c.openBoxWindowSetting(1);
    assert.deepStrictEqual(JSON.parse(JSON.stringify(posts)), [['settings/app', { enable_window_binding: true }]], '꺼져 있으면 켠다');
    assert.strictEqual(opened, 1);
    assert.strictEqual(get('cycle-edit-wb-enabled').value, '1', "'창 안에서: 사용'으로 바꿔 둔다");
    assert(toasts[0].includes('보이게 했습니다'))   // 14차 b: 칸을 보이게 했을 뿐이라고 말한다;
    posts.length = 0;
    await c.openBoxWindowSetting(0);
    assert.strictEqual(posts.length, 0, '이미 켜져 있으면 설정을 다시 보내지 않는다');
    assert(html.includes('id="cycle-edit-wb-off"') && html.includes('api.enableWindowBindingFromCycle()'), '속성 창에 꺼짐 안내와 켜기');
    assert(html.includes('특정 창 안에서만 클릭·입력하기'), '설정 이름이 하는 일을 말한다');

    // ── b#1 '＋ 이 사이클 뒤에 새 사이클' ──
    assert(model.target && model.target.repeat === true, '되풀이하는 사이클이 목표면 model.target.repeat');
    const where = get('home-order-where'), list = get('home-order-list');
    list.closest = () => null;
    c.renderHomeOrder(c.appState);
    assert(where.innerHTML.includes('api.addBoxAfterTarget()') && where.innerHTML.includes('되풀이가 끝난 뒤에 넣으려면'), where.innerHTML);
    let edit = null;
    c._homeListEdit = async (ep, body) => { edit = [ep, body]; return {}; };
    await c.addBoxAfterTarget();
    assert.deepStrictEqual(JSON.parse(JSON.stringify(edit)), ['cycle/add_after', { cycle_index: 0 }]);
    c.appState = state({ current_cycle_idx: 1 });
    c.renderHomeOrder(c.appState);
    assert(!where.innerHTML.includes('되풀이가 끝난 뒤에 넣으려면'), '되풀이하지 않는 사이클에는 그 안내가 없다');

    // ── b#4 다른 탭에 다녀와도 그대로 ──
    const selected = [];
    c.selectHomeOrderCycle = v => selected.push(v);
    c.appState = state({ current_cycle_idx: 1 });
    nav.tab = 'home'; c.renderHomeOrder(c.appState);           // 홈에서 '마무리'를 보고 있었다
    nav.tab = 'cycle'; c.appState = state({ current_cycle_idx: 0 }); c.renderHomeOrder(c.appState);   // 사이클 탭에서 다른 사이클
    c._restoreHomeTarget();
    assert.deepStrictEqual(selected, [1], '홈으로 돌아오면 홈에서 고른 사이클로');
    c.appState = state({ current_cycle_idx: 0, opened_seq: 8 });
    c._restoreHomeTarget();
    assert.deepStrictEqual(selected, [1], '다른 매크로를 열었으면 되돌리지 않는다');
    assert(source.includes("if (tabId === 'home') api._restoreHomeTarget();"));
    nav.tab = 'home';

    // ── a#3 갈림길의 실행할 액션은 비워 두고 고르게 ──
    assert(source.includes("seqSelect.innerHTML = '<option value=\"\">— 실행할 액션을 고르세요 —</option>';"));
    assert(source.includes("‘맞으면 → 액션 하나 실행’의 실행할 액션을 고르세요"));

    // ── a#4 찾을 창이 있으면 '전체 화면' 단추가 눌린 채로 있지 않다 ──
    c.updateCondCostHint = () => {};
    c._syncConditionListSignature = () => {};
    c.search_regions = [];
    get('cond-type').value = 'text';
    get('cond-search-window-title').value = '계산기';
    c.renderSearchRegions();
    assert(!get('cond-search-region-reset').classList.contains('btn-active-capture'));
    assert(get('cond-search-regions-list').innerHTML.includes('찾을 창 ‘계산기’ 안 전체'));
    get('cond-search-window-title').value = '';
    c.renderSearchRegions();
    assert(get('cond-search-region-reset').classList.contains('btn-active-capture'));
    assert(get('cond-search-regions-list').innerHTML.includes('전체 화면을 검색합니다'));

    // ── b#5 사이클 속성에서 실행 순서의 반복을 함께 말한다 ──
    assert(html.includes('id="cycle-edit-flow-repeat"'));
    c.flowchart = null;
    c.appState = state();
    c.onCycleRepeatWaitModeChange = () => {};
    c.onCycleEditLoopModeChange = () => {};
    c.get = async () => ({});
    delete c.openCycleSettings;                 // 위에서 가짜로 바꿔 둔 것을 되돌린다
    get('cycle-select').value = '0';
    try { c.openCycleSettings(0); } catch (e) { if (!get("cycle-edit-flow-repeat").textContent) console.error(e); }
    assert(get('cycle-edit-flow-repeat').textContent.includes('3번 되풀이'), get('cycle-edit-flow-repeat').textContent);

    // ── N초 기다리기의 '끝난 뒤 한 번' 칸은 실행 흐름 줄에서만 ──
    assert(html.includes('id="step-after-loop-wait"') && html.includes('sp-global-only'));
    console.log('r10 ui fixes tests passed');
})().catch(e => { console.error(e); process.exit(1); });
