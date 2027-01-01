// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 앱 닫기 확인 대화상자(frontend/main.js confirmAppClose)의 네 가지 선택.
// 저장하고 닫기는 **저장이 성공한 뒤에만** 닫고, 실패·취소면 앱을 그대로 둔다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function setup({ dirty = true, relays = 0, saveResult = true, running = false, recording = false, pending_record = 0 } = {}) {
    const el = id => ({ id, style: { display: 'none' }, hidden: false, textContent: '', className: '', focus() {} });
    const els = {};
    ['close-confirm-modal', 'close-confirm-title', 'close-confirm-busy', 'close-confirm-body', 'close-confirm-relay',
        'close-confirm-save', 'close-confirm-discard', 'close-confirm-keep', 'close-confirm-x'].forEach(id => { els[id] = el(id); });
    const keyHandlers = [];
    context.document = {
        getElementById: id => els[id] || null,
        addEventListener: (type, fn) => { if (type === 'keydown') keyHandlers.push(fn); },
        removeEventListener: (type, fn) => { const k = keyHandlers.indexOf(fn); if (k >= 0) keyHandlers.splice(k, 1); },
    };
    context._modalIsOpen = m => m.style.display !== 'none';
    const client = Object.create(context.ApiClient.prototype);
    client.posts = [];
    client.saves = 0;
    client.get = async p => (p === 'app/closing_state' ? { dirty, relays, running, recording, pending_record } : null);
    client.post = async (p, b) => { client.posts.push(p); return { status: 'closing' }; };
    client.saveMacro = async () => { client.saves += 1; return saveResult; };
    return { client, els, keyHandlers };
}

const tick = () => new Promise(r => setTimeout(r, 5));

(async () => {
    // even a clean macro can have a minimized draft.
    context.RecordTimeline = { dirty: () => true };
    const draft = setup({ dirty: false });
    let asked = 0;
    draft.client.confirmDialog = async msg => { assert(msg.includes('녹화 편집')); asked++; return false; };
    await draft.client.confirmAppClose();
    assert.strictEqual(asked, 1);
    assert.deepStrictEqual(draft.client.posts, []);
    draft.client.confirmDialog = async () => true;
    await draft.client.confirmAppClose();
    assert.deepStrictEqual(draft.client.posts, ['app/close']);
    delete context.RecordTimeline;

    // 수정 있음 → 저장하고 닫기(저장 성공) → 닫는다
    let t = setup();
    await t.client.confirmAppClose();
    assert.strictEqual(t.els['close-confirm-modal'].style.display, 'flex');
    assert.strictEqual(t.els['close-confirm-title'].textContent, '저장하지 않은 변경사항이 있습니다');
    assert.strictEqual(t.els['close-confirm-discard'].className, 'btn btn-danger', '빨강은 "저장하지 않고 닫기"에만');
    await t.els['close-confirm-save'].onclick(); await tick();
    assert.strictEqual(t.client.saves, 1);
    assert.deepStrictEqual(t.client.posts, ['app/close']);

    // 저장 실패 또는 "다른 이름으로 저장"에서 취소 → 앱을 닫지 않는다
    t = setup({ saveResult: false });
    await t.client.confirmAppClose();
    await t.els['close-confirm-save'].onclick(); await tick();
    assert.strictEqual(t.client.saves, 1);
    assert.deepStrictEqual(t.client.posts, [], '저장이 안 됐는데 앱을 닫았습니다');

    // 저장하지 않고 닫기
    t = setup();
    await t.client.confirmAppClose();
    await t.els['close-confirm-discard'].onclick(); await tick();
    assert.strictEqual(t.client.saves, 0);
    assert.deepStrictEqual(t.client.posts, ['app/close']);

    // 계속 편집 / ✕ / ESC → 대화상자만 닫힌다
    for (const how of ['keep', 'x', 'esc']) {
        t = setup();
        await t.client.confirmAppClose();
        if (how === 'esc') t.keyHandlers.forEach(fn => fn({ key: 'Escape', preventDefault() {}, stopPropagation() {} }));
        else t.els[how === 'keep' ? 'close-confirm-keep' : 'close-confirm-x'].onclick();
        assert.strictEqual(t.els['close-confirm-modal'].style.display, 'none', `${how}로 대화상자가 닫히지 않았습니다`);
        assert.deepStrictEqual(t.client.posts, [], `${how}인데 앱을 닫았습니다`);
        assert.strictEqual(t.keyHandlers.length, 0, 'ESC 처리기가 남아 다음 ESC를 가로챕니다');
    }

    // 그새 저장해서 물을 것이 없으면 바로 닫는다
    t = setup({ dirty: false, relays: 0 });
    await t.client.confirmAppClose();
    assert.deepStrictEqual(t.client.posts, ['app/close']);

    // 실행 중·녹화 중·녹화 검토 중이면 저장할 것이 없어도 묻는다(2026-11-26 디버깅 - 예전엔 바로 닫았다)
    for (const [state, title, word] of [[{ running: true }, '매크로가 실행 중입니다', '실행을 정지하고'],
                                        [{ recording: true }, '녹화 중입니다', '버립니다'],
                                        [{ pending_record: 7 }, '녹화한 동작을 아직 추가하지 않았습니다', '7개']]) {
        t = setup({ dirty: false, ...state });
        await t.client.confirmAppClose();
        assert.deepStrictEqual(t.client.posts, [], `${title}인데 확인하지 않고 닫았습니다`);
        assert.strictEqual(t.els['close-confirm-modal'].style.display, 'flex');
        assert.strictEqual(t.els['close-confirm-title'].textContent, title);
        assert.strictEqual(t.els['close-confirm-busy'].hidden, false);
        assert(t.els['close-confirm-busy'].textContent.includes(word), t.els['close-confirm-busy'].textContent);
        assert.strictEqual(t.els['close-confirm-save'].hidden, true, '저장할 것이 없는데 저장하고 닫기를 보였습니다');
        await t.els['close-confirm-discard'].onclick(); await tick();
        assert.deepStrictEqual(t.client.posts, ['app/close']);
    }

    // 마크업: Ornel 대화상자, 배경 클릭으로 안 닫힘, 세 버튼
    const modal = html.slice(html.indexOf('id="close-confirm-modal"'), html.indexOf('<!-- Recording Preview Modal'));
    assert(/data-no-overlay-close="1"/.test(modal));
    for (const label of ['저장하고 닫기', '저장하지 않고 닫기', '계속 편집']) assert(modal.includes(`>${label}</button>`), label);
    assert(!/btn-danger[^>]*>(저장하고 닫기|계속 편집)/.test(modal));
    console.log('close-confirm dialog tests passed');
})().catch(e => { console.error(e); process.exit(1); });
