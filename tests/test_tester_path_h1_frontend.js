// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 테스터 경로 점검 H1 - 📄 새 매크로와 예제 덮어쓰기 막기 (frontend/main.js)
//
// 예제를 연 채 고친 뒤 💾 매크로 저장을 누르면 예제 파일이 아니라 새 이름으로 저장해야 한다.
// 새 매크로는 저장하지 않은 변경이 있으면 불러오기와 같은 확인창으로 먼저 묻는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient'))}\nthis.ApiClient = ApiClient;`, context);

function client(state, filename) {
    const els = {
        'load-confirm-modal': { style: {} }, 'load-confirm-text': { textContent: '' },
        'load-confirm-save': { textContent: '💾 저장 후 불러오기' },
    };
    context.document = { getElementById: id => els[id] || null };
    const c = Object.create(context.ApiClient.prototype);
    c.appState = state;
    c.currentFilename = filename;
    c.calls = [];
    c.post = async (p, body) => { c.calls.push(['post', p, body]); return p === 'engine/new' ? { status: 'new' } : { status: 'saved', filename: body.filename }; };
    c.postSave = async (p, body) => { c.calls.push(['save', body.filename]); return { status: 'saved', filename: body.filename }; };
    c.getAppState = async () => { c.calls.push(['state']); };
    c.askSaveFilename = async (suggested) => { c.calls.push(['ask', suggested]); return '연습 주문'; };
    c.refreshRecentFiles = () => {};
    c.showToast = () => {};
    c.notify = async () => {};
    c.els = els;
    return c;
}

// main.js의 객체는 다른 실행 공간에서 만들어져 원형이 다르다 - 값만 견준다.
const eq = (a, b) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b));

const work = { actions: { a: {} }, conditions: [], variables: {}, cycles: [] };

(async () => {
    // 예제를 연 채 저장 → 예제에 덮어쓰지 않고 이름을 묻는다
    let c = client({ ...work, opened_example: true }, '예제 - 메모장에 인사하기.ams');
    await c.saveMacro();
    eq(c.calls.filter(x => x[0] !== 'state').slice(0, 2), [['ask', ''], ['save', '연습 주문']]);
    assert.strictEqual(c.currentFilename, '연습 주문');

    // 보통 파일은 예전처럼 그 파일에 덮어쓴다
    c = client({ ...work, opened_example: false }, '내 작업.ams');
    await c.saveMacro();
    eq(c.calls[0], ['save', '내 작업.ams']);

    // 저장 안 한 변경이 없으면 바로 새 매크로
    c = client({ ...work, is_dirty: false }, '내 작업.ams');
    await c.newMacro();
    eq(c.calls[0], ['post', 'engine/new', {}]);
    assert.strictEqual(c.currentFilename, null);

    // 변경이 있으면 묻고, 저장 후 새로 만들기 → 저장한 뒤 새 매크로
    c = client({ ...work, is_dirty: true }, '내 작업.ams');
    await c.newMacro();
    assert.strictEqual(c.els['load-confirm-modal'].style.display, 'flex');
    assert.strictEqual(c.els['load-confirm-save'].textContent, '💾 저장 후 새로 만들기');
    assert.strictEqual(c.calls.length, 0, '확인하기 전에 아무것도 하지 않는다');
    await c.confirmLoadSaveFirst();
    eq(c.calls.slice(0, 2), [['save', '내 작업.ams'], ['post', 'engine/new', {}]]);

    // 저장 안 함 → 바로 새 매크로
    c = client({ ...work, is_dirty: true }, '내 작업.ams');
    await c.newMacro();
    await c.confirmLoadDiscard();
    eq(c.calls[0], ['post', 'engine/new', {}]);

    // 예제를 연 채 '저장 후 새로 만들기' → 예제에 덮어쓰지 않고 이름을 묻는다
    c = client({ ...work, is_dirty: true, opened_example: true }, '예제 - 메모장에 인사하기.ams');
    await c.newMacro();
    await c.confirmLoadSaveFirst();
    eq(c.calls[0], ['ask', undefined]);

    // 취소하면 새 매크로 예약이 남지 않는다 - 다음 불러오기 확인에서 새 매크로가 열리면 안 된다
    c = client({ ...work, is_dirty: true }, '내 작업.ams');
    await c.newMacro();
    c.closeLoadConfirmModal();
    assert.strictEqual(c._pendingNewMacro, false);
    console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
