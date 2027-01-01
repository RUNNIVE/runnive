// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 공용 확인 창은 한 번에 하나(2026-11-22). 겹쳐 열면 한 번 누름에 둘 다 답해져, 켤 때 뒤에 숨은 '[오류 보고 만들기]'가
// 위 창의 확인과 함께 '예'가 됐다. 이제 앞 창이 닫힌 뒤 다음 창이 뜨고, 누름 하나는 창 하나에만 답한다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');

class El {
    constructor(id) { this.id = id; this.style = {}; this.textContent = ''; this.value = ''; this.className = ''; this.listeners = {}; }
    addEventListener(k, f) { (this.listeners[k] = this.listeners[k] || []).push(f); }
    removeEventListener(k, f) { this.listeners[k] = (this.listeners[k] || []).filter(x => x !== f); }
    click() { (this.listeners.click || []).slice().forEach(f => f()); }
    focus() {}
    select() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const document = { getElementById: get, addEventListener() {}, removeEventListener() {}, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, Promise, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);
const tick = () => new Promise(r => setTimeout(r, 0));

(async () => {
    const answers = [];
    const first = c.confirmDialog('지난번 Ornel이 제대로 닫히지 않았습니다', { okText: '오류 보고 만들기', cancelText: '닫기' }).then(v => answers.push(['crash', v]));
    const second = c.confirmDialog('로그인하면 Ornel 켜기도 끌까요?', { okText: '같이 끄기', cancelText: '그대로 두기' }).then(v => answers.push(['signin', v]));
    await tick();
    assert.strictEqual(get('common-modal-ok').textContent, '오류 보고 만들기', '먼저 연 창이 먼저 보인다');
    get('common-modal-cancel').click();          // 첫 창은 '닫기'
    await tick(); await tick();
    assert.deepStrictEqual(answers, [['crash', false]], '누름 하나가 두 창에 답했다');
    assert.strictEqual(get('common-modal-ok').textContent, '같이 끄기', '앞 창이 닫힌 뒤 다음 창이 표시된다');
    get('common-modal-ok').click();
    await Promise.all([first, second]);
    assert.deepStrictEqual(answers, [['crash', false], ['signin', true]]);
    // 끝난 뒤에도 줄이 막히지 않는다
    const later = c.notify('알림');
    await tick();
    get('common-modal-ok').click();
    await later;
    console.log('common modal queue tests passed');
})().catch(e => { console.error(e); process.exit(1); });
