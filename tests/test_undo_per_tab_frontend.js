// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ↩ 탭별 실행 취소 - 화면 쪽.
//
// 서버는 "어느 탭에서 한 일인지"를 화면이 붙여 보내는 X-Ornel-Tab 헤더로만 안다. 헤더가 빠지면
// 기록이 바뀐 칸만 보고 범위를 정해서, 사이클 탭에서 만든 액션이 액션 탭의 ↩로 가 버린다.
// 그리고 다른 탭이 같은 부분을 나중에 바꿨을 때는 **묻고 나서만** 강제로 되돌린다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const start = source.indexOf('function esc(');
const end = source.indexOf('\nconst api = new ApiClient();');
let activeTab = 'cycle';
const fetches = [];
let replies = [];
const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, window: {},
    location: { origin: 'http://127.0.0.1:8137', host: '127.0.0.1:8137', protocol: 'http:' },
    document: {
        querySelector(selector) {
            if (selector === '.nav-item.active') return { getAttribute: () => activeTab };
            return null;
        },
        querySelectorAll: () => [],
        getElementById: () => null,
    },
    fetch: async (url, init) => {
        fetches.push({ url, headers: init.headers, body: JSON.parse(init.body) });
        const data = replies.shift() || { status: 'ok' };
        return { ok: true, status: 200, json: async () => data };
    },
});
vm.runInContext(`${source.slice(start, end)}\nthis.ApiClient = ApiClient;`, context);

function client() {
    const c = Object.create(context.ApiClient.prototype);
    c.baseUrl = '/api';
    c.appState = { action_order: ['a', 'b'], cycles: [{}], conditions: [], variables: {}, global_sequence: [] };
    c.toasts = [];
    c.confirms = [];
    c.confirmAnswer = true;
    c.showToast = (m) => c.toasts.push(m);
    c.confirmDialog = async (m) => { c.confirms.push(m); return c.confirmAnswer; };
    c.reportRequestFailure = async () => {};
    c.notify = async () => {};
    return c;
}

async function run() {
    // 1. 모든 편집 요청에 지금 탭이 실린다
    fetches.length = 0; replies = [];
    activeTab = 'cycle';
    await client().post('cycle/add');
    assert.strictEqual(fetches[0].headers['X-Ornel-Tab'], 'cycle', '편집 요청에 탭 이름이 안 실렸다');

    // 2. 탭의 버튼은 그 탭 범위로, Ctrl+Z(범위 없음)는 지금 탭 범위로
    fetches.length = 0;
    let c = client();
    await c.undo('condition');
    activeTab = 'global';
    await c.redo();
    assert.deepStrictEqual(fetches.map(f => [f.url, f.body.scope]),
        [['/api/engine/undo', 'condition'], ['/api/engine/redo', 'global']]);

    // 3. 자기 범위가 없는 탭(홈)에서는 가장 최근에 한 일을 정말로 되돌리고, 무엇을 되돌렸는지 말한다.
    //    (2026-12-27 사용자 시험: 안내만 띄우고 아무것도 안 해서, 되돌리는 탭을 찾느라 화면을 다 훑어야 했다)
    fetches.length = 0;
    replies = [{ status: 'undone', scope: 'cycle' }];
    activeTab = 'home';
    c = client();
    await c.undo();
    assert.deepStrictEqual(fetches.map(f => [f.url, f.body.scope]), [['/api/engine/undo', undefined]]);
    assert.ok(c.toasts.length === 1 && c.toasts[0].includes('사이클'), c.toasts.join());

    // 3-1. 홈에서 충돌이 나면 묻고, 처음 되돌리려던 바로 그 탭의 일을 강제로 되돌린다
    fetches.length = 0;
    replies = [{ status: 'conflict', scope: 'cycle', message: '겹칩니다.' }, { status: 'undone', scope: 'cycle' }];
    c = client();
    await c.undo();
    assert.strictEqual(c.confirms.length, 1);
    assert.strictEqual(fetches[1].body.scope, 'cycle');

    // 3-2. AI 기록을 매크로로 만드는 중에는 매크로가 아니라 방금 고른 것을 되돌린다
    fetches.length = 0;
    replies = [];
    activeTab = 'cu';
    c = client();
    const calls = [];
    c.cuReviewCall = async (p) => { calls.push(p); return {}; };
    c._cuReview = { data: { can_undo: true, can_redo: false }, form: null };
    await c.undo();
    await c.redo();      // 다시 할 것이 없으면 열린 매크로를 건드리지 않는다
    assert.deepStrictEqual(calls, ['review/undo']);
    assert.strictEqual(fetches.length, 0, 'AI 기록 화면의 Ctrl+Z가 열린 매크로를 되돌렸다');

    // 4. 충돌이면 묻는다 - 아니오면 강제로 보내지 않는다
    fetches.length = 0;
    replies = [{ status: 'conflict', message: '사이클 관리 탭에서 같은 부분을 변경했습니다.' }];
    c = client();
    c.confirmAnswer = false;
    await c.undo('action');
    assert.strictEqual(c.confirms.length, 1, '충돌인데 확인하지 않았다');
    assert.strictEqual(fetches.length, 1, '아니오라고 했는데 강제로 되돌렸다');

    // 예면 force로 한 번 더
    fetches.length = 0;
    replies = [{ status: 'conflict', message: '겹칩니다' }, { status: 'undone' }];
    c = client();
    await c.undo('action');
    assert.deepStrictEqual(fetches.map(f => f.body), [{ scope: 'action' }, { scope: 'action', force: true }]);

    // 5. 전체 삭제는 무엇을 지우는지 말하고, 취소하면 보내지 않는다
    fetches.length = 0; replies = [];
    c = client();
    c.confirmAnswer = false;
    await c.clearScope('action');
    assert.strictEqual(fetches.length, 0);
    assert(c.confirms[0].includes('액션 2개') && c.confirms[0].includes('사이클'), c.confirms[0]);
    c.confirmAnswer = true;
    await c.clearScope('condition');
    assert.deepStrictEqual(fetches.map(f => [f.url, f.body.scope]), [['/api/engine/clear_scope', 'condition']]);

    console.log('undo per tab frontend tests passed');
}

run().catch(error => { console.error(error); process.exitCode = 1; });
