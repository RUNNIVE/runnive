// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ▶ 시작할 때 고르는 실행 설정 (frontend/main.js - startEngine / openRunOptionsModal / confirmRunOptions)
//
// 사람이 거는 실제 실행(▶·F9·다시 시도·여기서부터 시작)만 묻고, 리허설·단계별 실행은 묻지 않는다.
// "다음부터는 이 설정을 따르고 묻지 않음"을 고른 매크로는 창 없이 바로 시작한다. 고른 값은 시작
// **전에** 저장돼야 한다 - 시작한 뒤에 저장하면 이번 실행은 옛 설정으로 돈다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function box(checked = false) {
    return { checked, style: {}, value: '', textContent: '' };
}

function client(appState) {
    const els = {
        'run-options-modal': box(), 'ro-hide-overlay': box(), 'ro-use-antiban': box(),
        'ro-stop-on-user-input': box(), 'ro-skip-next': box(),
        'resume-confirm-modal': box(), 'resume-confirm-text': box(), 'resume-restore-variables': box(),
    };
    context.document = { getElementById: id => els[id] || null, querySelector: () => null, querySelectorAll: () => [] };
    const c = Object.create(context.ApiClient.prototype);
    c.appState = appState;
    c.calls = [];
    c.post = async (p, b) => {
        c.calls.push({ p, b });
        if (p === 'settings/global') Object.assign(c.appState, b);
        return { status: 'success' };
    };
    c.getAppState = async () => {};
    c.clearDryRunLog = () => {};
    c.formatRelativeTime = () => '';
    return { c, els };
}

{
    const {c,els} = client({});
    context.window.RecordScenes = {blockStart:()=>true};
    c.startEngine();
    assert.notEqual(els['run-options-modal'].style.display,'flex');
    assert.deepEqual(c.calls,[]);
    delete context.window.RecordScenes;
}

async function testAsksBeforeARealStart() {
    const { c, els } = client({ use_antiban: true, stop_on_user_input: false, hide_overlay: false });
    c.startEngine();
    assert.strictEqual(els['run-options-modal'].style.display, 'flex', '시작 전에 실행 설정 창이 표시돼야 합니다');
    assert.deepStrictEqual(c.calls, [], '선택하기 전에 시작하면 안 됩니다');
    assert.strictEqual(els['ro-use-antiban'].checked, true, '저장된 값으로 채워야 합니다');

    els['ro-hide-overlay'].checked = true;
    els['ro-skip-next'].checked = true;
    await c.confirmRunOptions();
    assert.strictEqual(c.calls[0].p, 'settings/global', '설정을 먼저 저장합니다');
    assert.strictEqual(c.calls[0].b.hide_overlay, true);
    assert.strictEqual(c.calls[0].b.skip_run_options_prompt, true);
    assert.strictEqual(c.calls[1].p, 'engine/start', '저장한 뒤에 시작합니다');
    assert.strictEqual(els['run-options-modal'].style.display, 'none');
}

async function testSkipsWhenToldNotToAsk() {
    const { c, els } = client({ skip_run_options_prompt: true });
    c.startEngine();
    assert.notStrictEqual(els['run-options-modal'].style.display, 'flex');
    assert.strictEqual(c.calls[0].p, 'engine/start');
}

async function testRehearsalAndStepModeNeverAsk() {
    for (const args of [[true, false], [false, true]]) {
        const { c, els } = client({});
        c.startEngine(...args);
        assert.notStrictEqual(els['run-options-modal'].style.display, 'flex', `${args}: 확인용 실행은 확인하지 않습니다`);
        assert.strictEqual(c.calls[0].p, 'engine/start');
    }
}

async function testStartFromActionAsksThenKeepsTheStartPoint() {
    const { c, els } = client({});
    c.startFromAction(2, 5);
    assert.strictEqual(els['run-options-modal'].style.display, 'flex');
    await c.confirmRunOptions();
    const start = c.calls.find(x => x.p === 'engine/start');
    assert.deepStrictEqual(JSON.parse(JSON.stringify(start.b)), { start_cycle_index: 2, start_step_index: 5 });
}

async function testCancelStartsNothing() {
    const { c } = client({});
    c.startEngine();
    c.closeRunOptionsModal();
    assert.deepStrictEqual(c.calls, []);
}

async function testResumeQuestionStillComesAfterOptions() {
    const { c, els } = client({ last_stop_point: { label: '사이클 1' } });
    c.startEngine();
    await c.confirmRunOptions();
    assert.strictEqual(els['resume-confirm-modal'].style.display, 'flex', '실행 설정 다음에 이어서 시작할지 확인합니다');
    assert.ok(!c.calls.some(x => x.p === 'engine/start'));
}

function testMarkup() {
    assert.ok(html.includes('id="run-options-modal"') && html.includes('다음부터는 이 설정을 따르고 확인하지 않음'));
    assert.ok(html.includes('id="global-ask-run-options"'), '설정에서 다시 확인하게 할 수 있어야 합니다');
    assert.ok(source.includes("data.command === 'open_run_options'"), 'F9도 같은 창을 거쳐야 합니다');
}

(async () => {
    await testAsksBeforeARealStart();
    await testSkipsWhenToldNotToAsk();
    await testRehearsalAndStepModeNeverAsk();
    await testStartFromActionAsksThenKeepsTheStartPoint();
    await testCancelStartsNothing();
    await testResumeQuestionStillComesAfterOptions();
    testMarkup();
    console.log('run-options prompt tests passed');
})().catch(e => { console.error(e); process.exit(1); });
