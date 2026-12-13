// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 테스터 경로 점검 N4 - 첫 화면 안내를 닫아도 도움말에서 예제를 연다 (frontend/main.js, index.html)
//
// 예제 입구가 첫 화면 카드 하나뿐이라 ✕를 누르거나 무엇이든 만들면 앱을 다시 켜야 예제를 찾을 수 있었다.
// 도움말 '시작하기'의 [예제 열기]는 작업 중인 내용이 있으면 불러오기처럼 먼저 저장할지 묻는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient'))}\nthis.ApiClient = ApiClient;`, context);

function client(state, filename) {
    const els = {
        'load-confirm-modal': { style: {} }, 'load-confirm-text': { textContent: '' },
        'load-confirm-save': { textContent: '💾 저장 후 불러오기' }, 'help-tab': { style: { display: 'flex' } },
        'first-run-example-next': { style: {} },
    };
    context.document = { getElementById: id => els[id] || null };
    const c = Object.create(context.ApiClient.prototype);
    c.appState = state;
    c.currentFilename = filename;
    c.calls = [];
    c.post = async (p, body) => {
        c.calls.push(['post', p]);
        return p === 'onboarding/example' ? { status: 'loaded', filename: '예제 - 메모장에 인사하기.ams' } : { status: 'ok' };
    };
    c.postSave = async (p, body) => { c.calls.push(['save', body.filename]); return { status: 'saved', filename: body.filename }; };
    c.getAppState = async () => {};
    c.askSaveFilename = async () => { c.calls.push(['ask']); return '내 작업'; };
    c.refreshRecentFiles = () => {};
    c.showToast = () => {};
    c.notify = async () => {};
    c.closeHelp = () => { c.calls.push(['closeHelp']); };
    c.els = els;
    return c;
}

const eq = (a, b) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b));
const empty = { actions: {}, conditions: [], variables: {}, cycles: [] };
const work = { actions: { a: {} }, conditions: [], variables: {}, cycles: [] };

(async () => {
    // 도움말에 단추가 있고, 그 단추가 이 함수를 부른다
    const start = html.slice(html.indexOf('id="help-start-pane"'), html.indexOf('id="help-simple-pane"'));
    assert.ok(start.includes('onclick="api.openExampleFromHelp()"'), '시작하기에 [예제 열기]가 없다');
    assert.ok(typeof context.ApiClient.prototype.openExampleFromHelp === 'function');

    // 빈 매크로면 도움말을 닫고 바로 연다
    let c = client(empty, null);
    await c.openExampleFromHelp();
    eq(c.calls, [['closeHelp'], ['post', 'onboarding/example']]);
    assert.strictEqual(c.currentFilename, '예제 - 메모장에 인사하기.ams');

    // 작업 중이면 먼저 묻고, 아직 아무것도 열지 않는다
    c = client(work, '내 작업.ams');
    await c.openExampleFromHelp();
    eq(c.calls, []);
    assert.strictEqual(c.els['load-confirm-modal'].style.display, 'flex');
    assert.strictEqual(c.els['load-confirm-save'].textContent, '💾 저장 후 예제 열기');

    // 저장 후 예제 열기 → 지금 파일에 저장한 뒤 연다
    await c.confirmLoadSaveFirst();
    eq(c.calls, [['save', '내 작업.ams'], ['closeHelp'], ['post', 'onboarding/example']]);
    assert.strictEqual(c._pendingExample, false);

    // 저장하지 않고 열기
    c = client(work, '내 작업.ams');
    await c.openExampleFromHelp();
    await c.confirmLoadDiscard();
    eq(c.calls, [['closeHelp'], ['post', 'onboarding/example']]);

    // 취소하면 다음 불러오기에 예제 표시가 남지 않는다
    c = client(work, '내 작업.ams');
    await c.openExampleFromHelp();
    c.closeLoadConfirmModal();
    assert.strictEqual(c._pendingExample, false);

    console.log('N4 frontend tests passed');
})().catch(err => { console.error(err); process.exit(1); });
