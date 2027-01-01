// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 트리거 창의 '＋ 새 액션 만들기' (2026-11-22 처음 쓰는 사람 시험: '46이 보이면 알림 A, 아니면 알림 B'를 만들 때
// '실행할 액션' 목록에 있는 액션만 있어, 알림을 만들 곳을 찾느라 가장 오래 멈췄다).
//
//  A. 화면: '실행할 액션' 고르는 세 곳(사이클 트리거의 맞으면·아니면, 전체 실행 트리거의 먼저 실행) 옆에 단추가 있다.
//  B. 만들기: 트리거 창은 닫지 않고, 만든 액션은 사이클에 넣지 않으며(place:false), 누른 목록에서 골라진다.
//     트리거 창의 다른 칸(저장 전 값)은 그대로다. 홈의 '새 액션을 사이클에 넣기' 스위치는 건드리지 않는다.
//  C. 취소: 아무것도 안 만들고 목록·칸이 그대로다. 감춘 '직접 눌러서 잡기'는 다시 보인다.
//  D. ESC는 가장 위(z-index)의 창부터 닫는다 - 문서에서 앞에 있는 만들기 창 대신 트리거 창이 닫히지 않는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');

// ── A. 화면 ─────────────────────────────────────────────────────────────
for (const sel of ['trigger-sequence-action', 'trigger-nd-sequence-action', 'trigger-block-target-action']) {
    const at = html.indexOf(`<select id="${sel}"`);
    assert(at > 0, sel);
    const after = html.slice(at, html.indexOf('</div>', at));
    assert(after.includes(`<button type="button" class="btn btn-ghost btn-sm" onclick="api.openNewActionPicker('${sel}')"`),
        `${sel} 옆에 '＋ 새 액션 만들기'가 없다`);
    assert(after.includes('＋ 새 액션 만들기'), sel);
}
const pickStart = html.indexOf('<div id="new-action-pick-modal"');
assert(pickStart > html.indexOf('<div id="cycle-trigger-modal"'), '종류 선택 창은 트리거 창보다 뒤(위)에 있어야 한다');
const pickHtml = html.slice(pickStart, html.indexOf('</body>'));
const tiles = [...pickHtml.matchAll(/api\.startNewActionForPicker\('([a-z_]+)'\)/g)].map(m => m[1]);
assert(pickHtml.includes('실행 순서에 추가하지 않고'), '선택 창이 실행 순서에 추가하지 않은다고 말하지 않는다');
assert(pickHtml.includes('class="btn btn-secondary" onclick="api.closeNewActionPicker()">취소'), '선택 창 취소');
assert(/<button class="btn btn-ghost" data-pick-hide onclick="api\.startKeyCaptureFromEntry\(\)">/.test(html),
    '키를 직접 눌러 입력하는 길(엔진이 사이클에 추가한다)을 선택 모드에서 감추지 않는다');
assert(/#new-action-pick-modal, \.modal-overlay\.over-editor \{ z-index: 1010; \}/.test(css), '만들기 창이 트리거 창 위에 표시되지 않는다');
// 도움말
const helpCycle = html.slice(html.indexOf('id="help-cycle-pane"'), html.indexOf('id="help-condition-pane"'));
assert(helpCycle.includes('＋ 새 액션 만들기') && helpCycle.includes('자동으로 선택') && helpCycle.includes('트리거에서만 실행됩니다'));
const helpGlobal = html.slice(html.indexOf('id="help-global-pane"'), html.indexOf('id="help-relay-pane"'));
assert(helpGlobal.includes('액션 하나') && helpCycle.includes('클릭·드래그처럼 화면에서 위치를 지정하는 액션은 홈에서 만든 뒤 선택합니다'));
const helpStart = html.slice(html.indexOf('id="help-start-pane"'), html.indexOf('id="help-home-pane"'));
assert(helpStart.includes('＋ 새 액션 만들기') && helpStart.includes('새 액션을 목록에 추가'));

// ── 가짜 문서 ─────────────────────────────────────────────────────────────
const elements = {};
function fakeEl(id, tag = 'DIV') {
    const isSelect = tag === 'SELECT';
    let v = '';
    const cls = new Set();
    const el = {
        id, tagName: tag, type: '', innerText: '', textContent: '', style: {}, dataset: {}, hidden: false,
        options: [], children: [], isConnected: true, focused: 0,
        get value() { return v; },
        set value(x) {
            x = String(x ?? '');
            v = isSelect ? (el.options.some(o => o.value === x) ? x : '') : x;
        },
        get innerHTML() { return ''; },
        set innerHTML(x) { if (x === '') { el.options = []; el.children = []; if (isSelect) v = ''; } },
        classList: { add: c => cls.add(c), remove: c => cls.delete(c), contains: c => cls.has(c) },
        appendChild(c) { el.children.push(c); if (isSelect) { el.options.push(c); if (el.options.length === 1) v = c.value; } return c; },
        setAttribute() {}, getAttribute() { return null; }, focus() { el.focused++; }, scrollIntoView() {},
        addEventListener() {}, removeEventListener() {}, closest: () => null,
        querySelector: () => null, querySelectorAll: () => [],
    };
    return el;
}
const SELECTS = ['trigger-sequence-action', 'trigger-nd-sequence-action', 'trigger-block-target-action', 'trigger-after', 'trigger-not-detected'];
const get = id => (elements[id] ||= fakeEl(id, SELECTS.includes(id) ? 'SELECT' : 'DIV'));
const okBtns = {};
const pickHides = {};
for (const mid of ['notify-modal', 'key-entry-modal', 'cycle-trigger-modal', 'new-action-pick-modal', 'common-modal']) {
    const m = get(mid);
    m.style.display = 'none';
    okBtns[mid] = { innerText: '현재 사이클에 추가' };
    pickHides[mid] = mid === 'key-entry-modal' ? [{ style: { display: '' } }] : [];
    m.querySelector = sel => (sel === '.modal-footer .btn-primary' ? okBtns[mid] : null);
    m.querySelectorAll = sel => (sel === '[data-pick-hide]' ? pickHides[mid] : []);
}
const observers = [];
const fetches = [];
let fetchReply = {};
const context = vm.createContext({
    console, setTimeout, clearTimeout, Math, Date, JSON, WeakMap, Set, Map, window: {}, Event: class {},
    location: { origin: 'http://127.0.0.1:8000' },
    getComputedStyle: el => ({
        display: el.style.display || 'block',
        zIndex: (el.classList.contains('over-editor') || el.id === 'new-action-pick-modal') ? '1010'
            : (el.id === 'common-modal' ? '1100' : '1000'),
    }),
    MutationObserver: class {
        constructor(cb) { this.cb = cb; this.on = false; observers.push(this); }
        observe(target) { this.target = target; this.on = true; }
        disconnect() { this.on = false; }
    },
    fetch: async (url, init) => {
        fetches.push({ url, body: JSON.parse(init.body) });
        return { ok: true, status: 200, json: async () => fetchReply };
    },
});
context.document = {
    readyState: 'complete',
    getElementById: get,
    createElement: tag => {
        const e = fakeEl(`new-${tag}`, tag.toUpperCase());
        if (tag === 'option') e.text = '';
        return e;
    },
    querySelector: () => null,
    // 문서 순서: 만들기 창들이 트리거 창보다 앞이다(index.html 그대로)
    querySelectorAll: sel => (sel === '.modal-overlay'
        ? ['common-modal', 'key-entry-modal', 'notify-modal', 'cycle-trigger-modal', 'new-action-pick-modal'].map(get) : []),
    addEventListener() {},
    activeElement: null,
    body: {},
};
const classSrc = source.slice(source.indexOf('function esc('), source.indexOf('\nconst api = new ApiClient();'));
const guardSrc = source.slice(source.indexOf('const EDIT_MODAL_IDS'));
vm.runInContext(`${classSrc}\n${guardSrc}\nthis.ApiClient = ApiClient; this.closeTopModalOnEscape = closeTopModalOnEscape;`, context);

// 고르기 종류 = 서버의 action/create_* 전부(새 만들기 길이 생기면 여기서도 고를 수 있어야 한다)
const kinds = Object.keys(context.ApiClient.PICK_NEW_ACTION_KINDS);
const createPaths = [...new Set([...source.matchAll(/this\.post\('action\/create_([a-z_]+)'/g)].map(m => m[1]))];
assert.deepStrictEqual([...kinds].sort(), [...createPaths].sort(), '선택 종류와 만들기 길이 어긋난다');
assert.deepStrictEqual([...tiles].sort(), [...kinds].sort(), '선택 창의 버튼과 종류가 어긋난다');
for (const k of kinds) {
    const spec = context.ApiClient.PICK_NEW_ACTION_KINDS[k];
    assert(typeof context.ApiClient.prototype[spec.open] === 'function', `${k}: ${spec.open}이 없다`);
    assert(html.includes(`<div id="${spec.modal}" class="modal-overlay"`), `${k}: ${spec.modal}이 없다`);
}

function client() {
    const c = Object.create(context.ApiClient.prototype);
    context.api = c;
    c.baseUrl = 'http://127.0.0.1:8000/api';
    c.appState = { actions: { a1: { id: 'a1', name: '확인 누르기', type: 'single' }, a2: { id: 'a2', name: '알림 A', type: 'notify' } } };
    c.toasts = [];
    c.stateLoads = 0;
    c.getAppState = async () => { c.stateLoads++; };
    c.showToast = m => c.toasts.push(m);
    c.reportRequestFailure = async () => {};
    c.confirmDialog = async () => true;
    c._focusIfConnected = el => { el?.focus?.(); return true; };
    // 만들기 창 여는 함수 대신: 창을 띄우고 단추 이름을 평소대로 둔다
    c.openNotifyModal = () => { okBtns['notify-modal'].innerText = '현재 사이클에 추가'; get('notify-modal').style.display = 'flex'; };
    c.openKeyEntryModal = () => { okBtns['key-entry-modal'].innerText = '현재 사이클에 추가'; get('key-entry-modal').style.display = 'flex'; };
    return c;
}
function fillEditor(c) {
    // 트리거 창을 연 상태: 두 목록에 있는 액션, 저장 전에 고친 칸들
    for (const id of ['trigger-sequence-action', 'trigger-nd-sequence-action']) {
        const sel = get(id);
        sel.innerHTML = '';
        Object.values(c.appState.actions).forEach(a => { const o = context.document.createElement('option'); o.value = a.id; o.text = a.name; sel.appendChild(o); });
    }
    get('trigger-sequence-action').value = 'a1';
    get('trigger-nd-sequence-action').value = 'a1';
    get('trigger-after').options = [{ value: 'sequence' }, { value: 'resume' }];
    get('trigger-after').value = 'sequence';
    get('trigger-timeout').value = '7';
    get('cycle-trigger-modal').style.display = 'flex';
}
const fireObservers = target => observers.filter(o => o.on && o.target === target).forEach(o => o.cb([]));
const tick = () => new Promise(r => setTimeout(r, 5));

(async () => {
    // ── B. 만들기 → 사이클에 안 넣고 '아니면' 목록에서 골라진다 ──────────────────────
    {
        const c = client();
        fillEditor(c);
        const opener = { focus() { this.f = (this.f || 0) + 1; } };
        context.document.activeElement = opener;
        c.openNewActionPicker('trigger-nd-sequence-action');
        assert.strictEqual(get('new-action-pick-modal').style.display, 'flex', '종류 선택 창이 표시되지 않는다');
        await c.startNewActionForPicker('notify');
        assert.strictEqual(get('new-action-pick-modal').style.display, 'none');
        assert.strictEqual(get('notify-modal').style.display, 'flex', '알림 만들기 창이 표시되지 않는다');
        assert(get('notify-modal').classList.contains('over-editor'), '만들기 창이 트리거 창 위로 안 올라온다');
        assert.strictEqual(okBtns['notify-modal'].innerText, '만들어서 선택');
        assert.strictEqual(get('cycle-trigger-modal').style.display, 'flex', '트리거 창이 닫혔다');

        // 만들기 창의 저장(saveNotify)이 보내는 요청 - 실제 post를 지난다
        fetchReply = { status: 'created', action_id: 'n1' };
        const res = await c.post('action/create_notify', { cycle_index: 0, message: '46이 없습니다' });
        assert.strictEqual(res.action_id, 'n1');
        assert.strictEqual(fetches.at(-1).body.place, false, '사이클에 추가하지 않으라는 표시가 요청에 없다');
        assert.strictEqual(fetches.at(-1).body.message, '46이 없습니다');
        assert(!fetches.some(f => f.url.endsWith('actions/placement')), '홈의 스위치를 변경했다');

        // 저장 성공 → 만들기 창이 닫힌다 → 트리거 창으로 돌아온다
        c.appState.actions.n1 = { id: 'n1', name: '알림 B', type: 'notify' };
        get('notify-modal').style.display = 'none';
        fireObservers(get('notify-modal'));
        await tick();
        assert.strictEqual(c.stateLoads, 1);
        assert.strictEqual(get('trigger-nd-sequence-action').value, 'n1', '만든 액션이 아니면 목록에서 안 선택됐다');
        assert.strictEqual(get('trigger-sequence-action').value, 'a1', '맞으면 목록이 변경됐다');
        assert(get('trigger-sequence-action').options.some(o => o.value === 'n1'), '맞으면 목록에도 새 액션이 보여야 한다');
        assert.strictEqual(get('trigger-after').value, 'sequence', '저장 전 칸이 변경됐다');
        assert.strictEqual(get('trigger-timeout').value, '7', '저장 전 칸이 변경됐다');
        assert.strictEqual(get('cycle-trigger-modal').style.display, 'flex', '트리거 창이 닫혔다');
        assert(!get('notify-modal').classList.contains('over-editor'));
        assert.strictEqual(c._pickNewAction, null);
        assert(c.toasts.at(-1).includes('액션 목록에는 추가하지 않고'), c.toasts.at(-1));

        // 고르기가 끝난 뒤의 만들기는 평소대로(넣기 표시 없음)
        fetchReply = { status: 'created', action_id: 'n2' };
        await c.post('action/create_notify', { cycle_index: 0, message: '평소' });
        assert(!('place' in fetches.at(-1).body), '선택이 끝났는데도 사이클에 추가하지 않은다');
    }

    // ── B2. 맞으면 쪽·전체 실행 트리거 쪽도 같은 길 ──────────────────────────────
    {
        const c = client();
        fillEditor(c);
        c.openNewActionPicker('trigger-sequence-action');
        await c.startNewActionForPicker('notify');
        fetchReply = { status: 'created', action_id: 'n3' };
        await c.post('action/create_notify', { cycle_index: 0, message: '46이 보입니다' });
        assert.strictEqual(fetches.at(-1).body.place, false);
        c.appState.actions.n3 = { id: 'n3', name: '알림 A2', type: 'notify' };
        get('notify-modal').style.display = 'none';
        fireObservers(get('notify-modal'));
        await tick();
        assert.strictEqual(get('trigger-sequence-action').value, 'n3');
        assert.strictEqual(get('trigger-nd-sequence-action').value, 'a1');
        // 모르는 목록 이름은 열지 않는다
        get('new-action-pick-modal').style.display = 'none';
        c.openNewActionPicker('nope');
        assert.strictEqual(get('new-action-pick-modal').style.display, 'none');
    }

    // ── C. 취소 ─────────────────────────────────────────────────────────────
    {
        const c = client();
        fillEditor(c);
        const before = fetches.length;
        // 종류를 고르지 않고 취소
        const opener = { focus() { this.f = (this.f || 0) + 1; } };
        context.document.activeElement = opener;
        c.openNewActionPicker('trigger-nd-sequence-action');
        c.closeNewActionPicker();
        assert.strictEqual(get('new-action-pick-modal').style.display, 'none');
        assert.strictEqual(opener.f, 1, '누른 버튼으로 돌아가지 않는다');
        // 종류(키보드)를 고른 뒤 만들기 창에서 취소
        c.openNewActionPicker('trigger-nd-sequence-action');
        await c.startNewActionForPicker('key');
        assert.strictEqual(pickHides['key-entry-modal'][0].style.display, 'none', '키를 직접 눌러 입력가 보인다');
        assert.strictEqual(okBtns['key-entry-modal'].innerText, '만들어서 선택');
        get('key-entry-modal').style.display = 'none';
        fireObservers(get('key-entry-modal'));
        await tick();
        assert.strictEqual(fetches.length, before, '취소했는데 요청을 전송했다');
        assert.strictEqual(c.stateLoads, 0);
        assert.strictEqual(get('trigger-nd-sequence-action').value, 'a1');
        assert.strictEqual(get('trigger-timeout').value, '7');
        assert.strictEqual(get('cycle-trigger-modal').style.display, 'flex', '취소했더니 트리거 창이 닫혔다');
        assert.strictEqual(pickHides['key-entry-modal'][0].style.display, '', '키를 직접 눌러 입력가 다시 안 보인다');
        assert(!get('key-entry-modal').classList.contains('over-editor'));
        assert.strictEqual(c._pickNewAction, null);
        assert.strictEqual(opener.f, 2);
        // 만들기가 실패하면(창이 그대로) 고르기 상태도 그대로 - 사이클에 안 넣는 표시가 유지된다
        c.openNewActionPicker('trigger-nd-sequence-action');
        await c.startNewActionForPicker('notify');
        fetchReply = { status: 'error', message: '전송할 문구' };
        await c.post('action/create_notify', { cycle_index: 0, message: '' });
        assert.strictEqual(fetches.at(-1).body.place, false);
        assert.strictEqual(c._pickNewAction.createdId, null);
        get('notify-modal').style.display = 'none';
        fireObservers(get('notify-modal'));
        await tick();
        assert.strictEqual(get('trigger-nd-sequence-action').value, 'a1');
    }

    // ── D. ESC는 가장 위의 창부터 ─────────────────────────────────────────────
    {
        const c = client();
        fillEditor(c);
        c.openNewActionPicker('trigger-nd-sequence-action');
        assert(context.closeTopModalOnEscape());
        assert.strictEqual(get('new-action-pick-modal').style.display, 'none', 'ESC가 선택 창을 닫지 않는다');
        assert.strictEqual(get('cycle-trigger-modal').style.display, 'flex');
        c.openNewActionPicker('trigger-nd-sequence-action');
        await c.startNewActionForPicker('notify');
        assert(context.closeTopModalOnEscape());
        await tick();
        assert.strictEqual(get('notify-modal').style.display, 'none', 'ESC가 만들기 창을 닫지 않는다');
        assert.strictEqual(get('cycle-trigger-modal').style.display, 'flex', 'ESC가 아래의 트리거 창을 닫았다');
        fireObservers(get('notify-modal'));
        await tick();
        assert.strictEqual(c._pickNewAction, null);
        // 같은 층이면 예전처럼 문서에서 뒤의 것
        get('key-entry-modal').style.display = 'flex';
        assert(context.closeTopModalOnEscape());
        await tick();
        assert.strictEqual(get('cycle-trigger-modal').style.display, 'none');
        assert.strictEqual(get('key-entry-modal').style.display, 'flex');
    }
    console.log('test_trigger_new_action_pick: ok');
})().catch(e => { console.error(e); process.exit(1); });
