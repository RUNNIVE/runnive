// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 액션 라이브러리 줄의 ⋯ 메뉴 (frontend/main.js)
//
// 1) 메뉴는 목록의 스크롤 사이클 밖으로 띄운다 - 안에 두면 사이클 경계에서 잘려 위쪽 항목이 검색·정렬 칸
//    뒤로 사라졌다. 2) 줄 안의 버튼에서 난 더블클릭은 줄의 "두 번 눌러 수정"이 아니다.
// 3) 복제는 기존 기능(/api/action/duplicate)을 그대로 쓰고, 새 줄을 찾기 쉽게만 한다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
const esc = v => String(v == null ? '' : v);
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, esc, jsq: v => JSON.stringify(String(v == null ? '' : v)).replace(/"/g, '&quot;'), CSS: { escape: v => String(v) }, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

(async () => {
    const api = Object.create(context.ApiClient.prototype);

    // 줄 더블클릭
    let edits = 0;
    api.openEditActionModal = () => { edits += 1; };
    const target = inside => ({ target: { closest: sel => (inside && sel.includes('button') ? {} : null) } });
    api.onLibRowDblClick(target(true), 3);
    assert.strictEqual(edits, 0, '⋯·🧪·➕ 같은 버튼을 두 번 눌러도 수정 창이 열리면 안 됩니다');
    api._cardMenuClosedAt = Date.now();
    api.onLibRowDblClick(target(false), 3);
    assert.strictEqual(edits, 0, '메뉴 항목을 두 번 눌러 두 번째 누름이 밑의 줄에 떨어져도 수정 창이 열리면 안 됩니다');
    api._cardMenuClosedAt = 0;
    api.onLibRowDblClick(target(false), 3);
    assert.strictEqual(edits, 1, '줄의 빈 곳을 두 번 누르면 여전히 수정 창이 열려야 합니다');
    assert(/ondblclick="api\.onLibRowDblClick\(event, \$\{idx\}\)"/.test(source));
    const guard = source.slice(source.indexOf('    onLibRowDblClick(ev, idx) {'), source.indexOf('    _flashDuplicatedRow(list) {'));
    assert(guard.includes('.card-menu') && guard.includes('button'));

    // ⋯ 메뉴는 열릴 때 body로 옮겨 화면 좌표(fixed)로 뜬다
    const toggle = source.slice(source.indexOf('    toggleCardMenu(key, ev) {'), source.indexOf('    closeAllCardMenus() {'));
    assert(toggle.includes('document.body.appendChild(el)'), '목록 스크롤 사이클 밖으로 표시해야 합니다');
    assert(/\.card-menu\.is-floating \{[^}]*position: fixed/.test(css));
    assert(/\.card-menu\.is-floating \{[^}]*z-index: 900/.test(css), '모달(1000)보다는 아래');
    assert(!/\.card-menu\.open-up/.test(css), '예전 "칸 안에서 위로 열기" 규칙은 사용하지 않습니다');
    const menu = api.cardMenuHtml('lib-0', ['<button>수정</button>']);
    assert(menu.includes('aria-haspopup="menu"') && menu.includes('aria-expanded="false"') && menu.includes('role="menu"'));

    // 닫으면 제자리로, 제자리가 없어졌으면 버린다
    const moved = [];
    const home = { isConnected: true, appendChild: m => moved.push(m) };
    const floating = { style: {}, classList: { contains: () => true, remove() {} }, _home: home, _opener: { setAttribute() {} }, remove() { moved.push('removed'); } };
    const gone = { ...floating, _home: { isConnected: false } };
    context.document = { querySelectorAll: () => [floating, gone] };
    api.closeAllCardMenus();
    assert.deepStrictEqual(moved, [floating, 'removed']);
    assert.strictEqual(floating.style.display, 'none');

    // 복제: 기존 API 그대로, 새 줄 표시 + 안내
    const posts = [];
    const toasts = [];
    api.post = async (p, b) => { posts.push([p, b]); return { status: 'duplicated', action_id: 'new1', name: '로그인 클릭 001 사본' }; };
    api.getAppState = async () => {};
    api.showToast = m => toasts.push(m);
    context.document = { querySelector: sel => (sel.includes('new1') ? {} : null) };
    await api.duplicateAction('a1');
    assert.deepStrictEqual(JSON.parse(JSON.stringify(posts)), [['action/duplicate', { action_id: 'a1' }]]);
    assert.strictEqual(api._flashLibAid, 'new1');
    assert(toasts[0].includes('원본 바로 아래') && toasts[0].includes('어느 사이클에도 연결되지 않음'));
    context.document = { querySelector: () => null };
    await api.duplicateAction('a1');
    assert(toasts[1].includes('검색·필터 조건에서는 보이지 않습니다'), '걸러져 보이지 않으면 그렇다고 알려야 합니다');

    // 더블클릭 = 명령 1회. 브라우저는 더블클릭에 click을 두 번 보낸다(event.detail 1 → 2).
    // 줄의 버튼은 두 번째 click만 버리고, 키보드(detail 0)와 다음 한 번 누름은 그대로 실행한다.
    const el = (value = '') => ({ value, innerHTML: '', textContent: '', dataset: {}, hidden: false });
    const elements = { 'pool-action-list': el(), 'pool-filter-count': el(), 'pool-search': el(), 'pool-type-filter': el(),
        'pool-usage-filter': el(), 'pool-sort': el('manual'), 'cycle-select': el('0') };
    context.document = { getElementById: id => elements[id] || null, querySelector: () => null, querySelectorAll: () => [] };
    const lib = Object.create(context.ApiClient.prototype);
    lib._initPoolSortable = () => {};
    lib.formatRelativeTime = () => '';
    lib.renderPoolActionList({
        actions: { a1: { id: 'a1', name: '로그인 클릭', type: 'single', coords: [[1, 2]] } },
        action_order: ['a1'], cycles: [{ name: '사이클 1', actions: [{ action_id: 'a1' }] }], conditions: [],
    });
    const rowHtml = elements['pool-action-list'].innerHTML;
    const handlerOf = label => {
        const m = rowHtml.match(new RegExp(`onclick="([^"]*)"[^>]*>${label}<`));
        assert(m, label);
        return m[1].replace(/&#39;/g, "'").replace(/&quot;/g, '"');
    };
    const calls = { test: 0, add: 0, edit: 0, go: 0 };
    const fake = { testRunAction: () => calls.test++, sendActionToCurrentCycle: () => calls.add++,
        openEditActionModal: () => calls.edit++, goToActionUsage: () => calls.go++ };
    const press = (label, ...details) => details.forEach(detail => new Function('event', 'api', handlerOf(label))({ detail }, fake));
    press('🧪', 1);             assert.strictEqual(calls.test, 1, '🧪 한 번 → 1회');
    press('🧪', 1, 2);          assert.strictEqual(calls.test, 2, '🧪 더블클릭 → 정확히 1회');
    press('🧪', 1);             assert.strictEqual(calls.test, 3, '더블클릭 뒤 다시 한 번 → 또 1회');
    press('🧪', 0, 0);          assert.strictEqual(calls.test, 5, 'Enter·Space(detail 0)는 누를 때마다 실행');
    press('➕', 1, 2);          assert.strictEqual(calls.add, 1, '➕ 더블클릭 → 1개만 추가');
    press('➕', 1);             assert.strictEqual(calls.add, 2, '➕ 더블클릭 뒤 한 번 → 추가로 1개');
    press('🧪', 1); press('➕', 1);
    assert.deepStrictEqual([calls.test, calls.add], [6, 3], '서로 다른 버튼을 연달아 누르면 각각 실행');
    press('로그인 클릭', 1, 2); assert.strictEqual(calls.edit, 1, '이름 더블클릭 → 수정 창 1번');
    press('사이클 1', 1, 2);    assert.strictEqual(calls.go, 1, '사용처 칩 더블클릭 → 이동 1번');

    // ⋯ 더블클릭: 두 번째 click은 무시해 첫 click에 연 메뉴가 그대로 열려 있다
    const menuApi = Object.create(context.ApiClient.prototype);
    let closed = 0, opened = 0;
    menuApi.closeAllCardMenus = () => { closed++; };
    menuApi._openFloatingMenu = () => { opened++; };
    context.document = { getElementById: () => ({ style: { display: 'none' }, parentElement: null }), addEventListener() {} };
    menuApi.toggleCardMenu('lib-0', { detail: 2, stopPropagation() {} });
    assert.deepStrictEqual([opened, closed], [0, 0], '⋯의 두 번째 click은 아무것도 하지 않습니다');
    menuApi.toggleCardMenu('lib-0', { detail: 1, stopPropagation() {}, currentTarget: {} });
    assert.strictEqual(opened, 1);
    // 메뉴 항목에 떨어진 두 번째 click도 버린다(같은 명령이 두 번 나가지 않게)
    const dismiss = source.slice(source.indexOf('    _bindFloatingMenuDismiss() {'), source.indexOf('    closeAllCardMenus() {'));
    assert(/e\.detail >= 2 && \(Date\.now\(\) - \(this\._cardMenuClosedAt \|\| 0\) < 600\s*\|\| \(e\.target instanceof Element && e\.target\.closest\('\.card-menu'\)\)\)/.test(dismiss));

    console.log('action library menu tests passed');
})().catch(e => { console.error(e); process.exit(1); });
