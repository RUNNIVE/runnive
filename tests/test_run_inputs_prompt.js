// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ▶ 시작 창의 실행 입력 (Phase 4.0b, frontend/main.js - openRunOptionsModal / _renderRunInputs /
// _collectRunInputs / _postStart)
//
// 매크로가 input을 선언했으면 "다음부터 묻지 않음"이어도, 리허설이어도 입력 창이 뜬다(입력은 실행마다
// 다른 값이다). 값은 선언한 형식 그대로 engine/start에 실어 보내고 **바로 잊는다** - 비밀 입력이
// 화면 구조나 앱 객체에 남지 않게. 서버가 입력이 맞지 않다고 하면 같은 창을 칸별 오류와 함께 다시 연다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, String, Object, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

const DECLS = [
    { name: '검색어', type: 'text', required: true, note: '찾을 상품' },
    { name: '최대개수', type: 'number', required: false, default: 10 },
    { name: '새창', type: 'boolean', required: false, default: false },
    { name: '비번', type: 'secret', required: true },
];

function el(extra = {}) {
    return Object.assign({ checked: false, style: {}, value: '', textContent: '', hidden: false, innerHTML: '',
        classList: { on: new Set(), toggle(n, v) { v ? this.on.add(n) : this.on.delete(n); }, contains(n) { return this.on.has(n); } } }, extra);
}

// innerHTML로 그린 입력 칸을 id로 찾을 수 있게, 그려진 글에서 input을 읽어 가짜 요소로 만든다.
function client(appState, responses = []) {
    const els = {};
    for (const id of ['run-options-modal', 'ro-hide-overlay', 'ro-use-antiban', 'ro-stop-on-user-input', 'ro-skip-next',
        'ro-settings', 'ro-inputs', 'ro-inputs-list', 'ro-inputs-error', 'ro-title', 'ro-start',
        'resume-confirm-modal', 'resume-confirm-text', 'resume-restore-variables']) els[id] = el();
    const fields = {};
    const sync = () => {
        for (const k of Object.keys(fields)) delete fields[k];
        const re = /<input ([^>]*)id="(ro-input-\d+)"([^>]*)>/g;
        let m;
        while ((m = re.exec(els['ro-inputs-list'].innerHTML))) {
            const attrs = m[1] + m[3];
            const value = (attrs.match(/value="([^"]*)"/) || [])[1] || '';
            fields[m[2]] = el({ value, checked: /\bchecked\b/.test(attrs), type: (attrs.match(/type="([^"]+)"/) || [])[1] });
        }
    };
    context.document = {
        getElementById: id => { if (id.startsWith('ro-input-')) { return fields[id] || null; } return els[id] || null; },
        querySelector: () => null, querySelectorAll: () => [],
    };
    const c = Object.create(context.ApiClient.prototype);
    c.appState = appState;
    c.calls = [];
    c.post = async (p, b) => {
        c.calls.push({ p, b: JSON.parse(JSON.stringify(b)) });
        if (p === 'settings/global') Object.assign(c.appState, b);
        return responses.length ? responses.shift() : { status: 'success' };
    };
    c.getAppState = async () => {};
    c.clearDryRunLog = () => {};
    c.formatRelativeTime = () => '';
    c.escapeHtml = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
    const origRender = c._renderRunInputs.bind(c);
    c._renderRunInputs = (...a) => { origRender(...a); sync(); };
    return { c, els, fields };
}

async function testAsksEvenWhenToldNotToAsk() {
    const { c, els, fields } = client({ skip_run_options_prompt: true, inputs: DECLS });
    c.startEngine();
    assert.strictEqual(els['run-options-modal'].style.display, 'flex', '입력이 있으면 "확인하지 않음"이어도 확인해야 합니다');
    assert.strictEqual(els['ro-settings'].hidden, true, '실행 설정 묶음은 숨깁니다');
    assert.strictEqual(els['ro-title'].textContent, '이번 실행에 입력할 값');
    assert.ok(els['ro-inputs'].classList.contains('is-alone'));
    assert.strictEqual(fields['ro-input-1'].value, '10', '기본값을 미리 채웁니다');
    assert.strictEqual(fields['ro-input-3'].type, 'password');
    assert.strictEqual(fields['ro-input-3'].value, '', '비밀 입력은 미리 채우지 않습니다');
    assert.ok(/필수/.test(els['ro-inputs-list'].innerHTML));

    fields['ro-input-0'].value = 'ab1';
    fields['ro-input-2'].checked = true;
    fields['ro-input-3'].value = 'Zx9-secret';
    await c.confirmRunOptions();
    assert.deepStrictEqual(c.calls.map(x => x.p), ['engine/start'], '입력만 확인하는 창은 실행 설정을 저장하지 않습니다');
    assert.deepStrictEqual(c.calls[0].b.inputs, { 검색어: 'ab1', 최대개수: 10, 새창: true, 비번: 'Zx9-secret' },
        '선언한 형식 그대로(숫자는 숫자, 불리언은 불리언) 전송합니다');
    assert.strictEqual(c._pendingRunInputs, null, '전송한 값은 바로 잊어야 합니다');
    assert.strictEqual(els['ro-inputs-list'].innerHTML, '', '창을 닫으면 칸을 비웁니다');
}

async function testServerRejectionReopensWithErrors() {
    const { c, els, fields } = client({ skip_run_options_prompt: true, inputs: DECLS }, [
        { status: 'error', reason: 'inputs_required',
          errors: [{ code: 'missing_input', name: '비번', message: '필수 입력이 없습니다: 비번' }] },
    ]);
    c.startEngine();
    fields['ro-input-0'].value = 'ab1';
    await c.confirmRunOptions();
    assert.strictEqual(els['run-options-modal'].style.display, 'flex', '거절되면 창을 다시 엽니다');
    assert.ok(/필수 입력이 없습니다: 비번/.test(els['ro-inputs-list'].innerHTML), '어느 칸인지 알려야 합니다');
    assert.ok(/is-invalid/.test(els['ro-inputs-list'].innerHTML));
    assert.ok(!('비번' in c.calls[0].b.inputs), '빈 비밀 칸은 전송하지 않습니다(서버가 필수 판단)');
}

async function testRehearsalAlsoAsksAndKeepsDryRun() {
    const { c, els, fields } = client({ skip_run_options_prompt: false, inputs: DECLS });
    c.startEngine(true);
    assert.strictEqual(els['run-options-modal'].style.display, 'flex', '리허설도 입력을 받아야 합니다');
    assert.strictEqual(els['ro-settings'].hidden, true, '리허설은 원래 실행 설정을 확인하지 않습니다');
    assert.strictEqual(els['ro-start'].textContent, '🔍 이 값으로 리허설');
    assert.strictEqual((els['ro-inputs-list'].innerHTML.match(/class="ro-input-req"/g) || []).length, 1,
        '리허설에서는 비밀 입력을 필수로 보이지 않습니다(필수는 검색어 하나)');
    fields['ro-input-0'].value = 'x';
    await c.confirmRunOptions();
    assert.strictEqual(c.calls[0].p, 'engine/start');
    assert.strictEqual(c.calls[0].b.dry_run, true, '리허설로 시작해야 합니다');
}

async function testNoInputsKeepsOldBehaviour() {
    const { c, els } = client({ skip_run_options_prompt: true });
    c.startEngine();
    assert.notStrictEqual(els['run-options-modal'].style.display, 'flex', '입력이 없으면 예전처럼 바로 시작합니다');
    assert.deepStrictEqual(c.calls.map(x => [x.p, 'inputs' in x.b]), [['engine/start', false]]);
}

async function testCancelledResumeForgetsInputs() {
    const { c } = client({ skip_run_options_prompt: true, inputs: DECLS,
        last_stop_point: { label: '어딘가', timestamp: 0 } });
    c._pendingRunInputs = { 비번: 'Zx9-secret' };
    c.cancelResumeConfirm();
    assert.strictEqual(c._pendingRunInputs, null, '시작하지 않으면 받아 둔 입력을 버립니다');
}

(async () => {
    await testAsksEvenWhenToldNotToAsk();
    await testServerRejectionReopensWithErrors();
    await testRehearsalAlsoAsksAndKeepsDryRun();
    await testNoInputsKeepsOldBehaviour();
    await testCancelledResumeForgetsInputs();
    console.log('run-inputs prompt tests passed');
})().catch(err => { console.error(err); process.exit(1); });
