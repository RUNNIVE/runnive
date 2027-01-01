// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🧩 바뀐 칸만 받기(4차 점검 G3) - 화면이 state_patch를 자기 상태에 덧붙이고, 순서가 어긋나면 전체를 다시 받는다.
// 안 보이는 탭의 큰 목록은 미뤄 두었다가 그 탭을 열 때 그린다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');
assert(classStart >= 0 && classEnd > classStart, 'ApiClient class not found');

const panes = {};
const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, window: {},
    location: { origin: 'http://127.0.0.1:8137', host: '127.0.0.1:8137', protocol: 'http:' },
    document: {
        getElementById(id) { return panes[id] || null; },
    },
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;

function client() {
    const c = Object.create(ApiClient.prototype);
    c.appState = { state_revision: 5, variables: { a: 1 }, actions: { x: { name: 'X' }, y: { name: 'Y' } }, cycles: [] };
    c._latestStateRevision = 5;
    c.refetched = 0;
    c.getAppState = () => { c.refetched += 1; };
    return c;
}

// 1) 순서가 맞으면 덧붙인다 - 바뀐 칸·액션 하나만
{
    const c = client();
    const merged = c._mergeStatePatch({
        type: 'state_patch', base_revision: 5, state_revision: 6,
        data: { state_revision: 6, variables: { a: 2 } },
        actions: { set: { x: { name: 'X2' } }, delete: ['y'] }, removed: [],
    });
    assert.strictEqual(merged.type, 'state_update');
    assert.strictEqual(merged.data.variables.a, 2);
    assert.deepStrictEqual(Object.keys(merged.data.actions), ['x']);
    assert.strictEqual(merged.data.actions.x.name, 'X2');
    assert(merged.changed.has('variables') && merged.changed.has('actions') && !merged.changed.has('cycles'));
    assert.strictEqual(c.appState.actions.y.name, 'Y', '원래 상태를 그 위치에서 수정하지 않는다(비교·실행 취소에 쓰인다)');
    assert.strictEqual(c.refetched, 0);
}

// 2) 하나를 놓쳤으면 전체를 다시 받는다
{
    const c = client();
    assert.strictEqual(c._mergeStatePatch({ type: 'state_patch', base_revision: 6, state_revision: 7, data: {} }), null);
    assert.strictEqual(c.refetched, 1);
}

// 3) 이미 더 새 것을 받았으면(GET이 앞섰다) 옛 조각은 버린다
{
    const c = client();
    assert.strictEqual(c._mergeStatePatch({ type: 'state_patch', base_revision: 3, state_revision: 4, data: {} }), null);
    assert.strictEqual(c.refetched, 0);
}

// 4) 안 보이는 탭의 목록은 미뤄 두었다가 그 탭을 열 때 그린다
{
    const c = client();
    panes['condition-tab'] = { classList: { contains: () => false } };
    let drawn = 0;
    c._renderWhenVisible('condition', 'condition-list', () => { drawn += 1; });
    c._renderWhenVisible('condition', 'condition-list', () => { drawn += 1; });     // 같은 목록은 한 번만 미뤄 둔다
    assert.strictEqual(drawn, 0);
    c.flushDeferredRenders('cycle');
    assert.strictEqual(drawn, 0);
    c.flushDeferredRenders('condition');
    assert.strictEqual(drawn, 1);
    panes['condition-tab'] = { classList: { contains: () => true } };
    c._renderWhenVisible('condition', 'condition-list', () => { drawn += 1; });
    assert.strictEqual(drawn, 2, '보이는 탭이면 바로 그린다');
}

// 5) 탭을 열면 미뤄 둔 것을 그리고, 소켓 처리기가 조각을 받는다
assert(source.includes("api.flushDeferredRenders(tabId);"));
assert(source.includes("if (data.type === 'state_patch') {"));
assert(source.includes('this.renderAll(data.changed || null);'));
console.log('state patch frontend ok');
