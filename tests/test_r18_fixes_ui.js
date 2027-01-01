// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 18차(2026-11-23): 글자가 보이면/30초 안 보이면(a), 새로 깐 첫 10분(b).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// 아주 작은 <select> 흉내 - option[value=""] 찾기·지우기·붙이기·value만.
function makeSelect(withBlank) {
    const sel = {
        options: [],
        get innerHTML() { return ''; },
        set innerHTML(_v) { this.options = []; },
        appendChild(o) { this.options.push(o); },
        querySelector(q) { return q === 'option[value=""]' ? this.options.find(o => o.value === '') || null : null; },
        get value() { return this._value ?? (this.options[0] ? this.options[0].value : ''); },
        set value(v) { this._value = this.options.some(o => o.value === v) ? v : undefined; },
        focus() {},
    };
    if (withBlank) sel.appendChild({ value: '', text: '— 실행할 액션을 선택하세요 —' });
    return sel;
}
const els = {
    'trigger-sequence-action': makeSelect(true),
    'trigger-nd-sequence-action': makeSelect(true),
    'trigger-block-target-action': makeSelect(false),
};
const document = {
    getElementById: id => els[id] || null, querySelectorAll: () => [], querySelector: () => null,
    createElement: () => ({}),
};
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // a1: '아니면' 쪽에서 ＋ 새 액션으로 '실패 알림'을 만들어도 '맞으면' 쪽 칸은 비어 있어야 한다.
    c.appState = { actions: { a1: { id: 'a1', name: '실패 알림' } } };
    c.getAppState = async () => {};
    c.showToast = () => {};
    c._pickNewAction = { selectId: 'trigger-nd-sequence-action', createdId: 'a1', modal: { classList: { remove() {} }, querySelectorAll: () => [] } };
    await c._finishNewActionPick();
    assert.strictEqual(els['trigger-nd-sequence-action'].value, 'a1');
    assert.strictEqual(els['trigger-sequence-action'].value, '', "선택하지 않은 '맞으면' 칸에 '실패 알림'이 선택됐다");
    assert.strictEqual(els['trigger-sequence-action'].options[0].value, '', '빈 보기가 삭제됐다');

    // a3: 시간이 지나 '액션 하나 실행'이면 어느 액션인지 줄 요약에.
    c.appState = { actions: { a1: { id: 'a1', name: '실패 알림' }, a2: { id: 'a2', name: '완료 알림' } }, conditions: [{ cond_type: 'text' }] };
    c.triggerCondRef = () => 0;
    c.triggerEffectiveMode = () => 'appear';
    c.unitLabel = u => ({ s: '초' }[u] || u);
    c.describeAction = () => ({ typeLabel: '알림' });
    const text = c.triggerBehaviorText({
        after_trigger: 'sequence', sequence_tasks: [{ target_type: 'action', target_id: 'a2' }],
        timeout: 30, timeout_unit: 's', not_detected_action: 'sequence', nd_sequence_tasks: [{ target_type: 'action', target_id: 'a1' }],
    }, 'cycle', c.appState);
    assert(text.includes('‘완료 알림’ 실행') && text.includes('시간이 지나면 ‘실패 알림’ 실행'), text);

    // b: 🪟 창 안에서만 - 한 줄짜리 창(짐작한 제목, 자세한 설정…), 정하면 cycle/edit에 창만 보낸다.
    assert.strictEqual(c._guessWindowTitle({ path: 'C:/Windows/notepad.exe' }), '메모장|Notepad');
    assert.strictEqual(c._guessWindowTitle({ path: 'x.exe', wait_title: '보고서' }), '보고서');
    assert.strictEqual(c._guessWindowTitle({ path: 'unknown.exe' }), '');
    const asked = [];
    c.appState = { cycles: [{ name: '인사 사용부터', window_binding: { enabled: false, process_name: 'notepad.exe' } }], actions: {} };
    c.promptInput = async o => { asked.push(o); return '메모장'; };
    c.enableWindowBindingFeature = async () => true;
    c._requestSucceeded = r => r && r.status === 'updated';
    c.post = async (url, body) => { c._posted = [url, body]; return { status: 'updated' }; };
    await c.quickBindWindow(0, { launch: { path: 'notepad.exe' }, renameTo: true });
    assert.strictEqual(asked[0].title, '🪟 어느 창 안에서만 실행할까요?');
    assert.strictEqual(asked[0].value, '메모장|Notepad');
    assert.strictEqual(asked[0].extraText, '자세한 설정');
    assert.strictEqual(c._posted[0], 'cycle/edit');
    assert.strictEqual(JSON.stringify(c._posted[1].window_binding), JSON.stringify({ enabled: true, process_name: 'notepad.exe', title_pattern: '메모장' }));
    assert.strictEqual(c._posted[1].name, '‘메모장’ 창 안에서');
    let full = 0;
    c.openBoxWindowSetting = () => { full++; };
    c.promptInput = async () => '__more__';
    c._posted = null;
    await c.quickBindWindow(0);
    assert.strictEqual(full, 1, '자세한 설정…이 사이클 속성 창을 열지 않았다');
    assert.strictEqual(c._posted, null);
    assert(source.includes("return this.quickBindWindow(ci);") && source.includes('await this.quickBindWindow(res.index, { launch: first, renameTo: true });'));

    // b: 처음 안내 - 남던 '예제를 열었습니다' 줄을 없앰, ②·③ 차이, 직접 조립 예시.
    assert(!html.includes('id="first-run-example-next"') && !source.includes("first-run-example-next"));
    assert(html.includes('AI 앱을 연결하지 않고, RUNNIVE 안에 하고 싶은 일을 글로 입력하면'));
    assert(html.includes('<b>메모장을 열고 글 입력</b> = <b><span class="ui-icon ui-icon-launch" aria-hidden="true"></span> 프로그램 실행</b>(notepad.exe) + <b><span class="ui-icon ui-icon-paste" aria-hidden="true"></span> 텍스트 붙여넣기</b>'));
    // b: 전체 보기 '이름을 누르면 열기만', 붙여넣기 창의 핵심 한 줄 + 접기, 찾을 창 안내.
    assert(html.includes('이름을 누르면 <b>열기만</b> 합니다'));
    assert(html.includes('<summary>자세히 보기(한글·클립보드·지정한 창에만 입력)</summary>'));
    assert(html.includes('창 제목에 <b>이 단어가 포함된</b> 창에서 찾습니다'));

    console.log('r18 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
