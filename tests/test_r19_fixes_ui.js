// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 19차(2026-11-23) 화면 쪽 - 동료 매크로를 메모장 → 워드패드로 고치기(b).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const onelist = fs.readFileSync(path.join(ROOT, 'frontend', 'onelist.js'), 'utf8');

const document = { getElementById: () => null, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, String, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // 프로그램을 바꾸면 옛 프로그램 창 안에서 하는 사이클을 알려 주고, 고르면 한 줄 창으로(옛 프로그램 이름은 지운다).
    c.appState = { cycles: [
        { name: '열기', window_binding: { enabled: false } },
        { name: '메모장에 입력', window_binding: { enabled: true, title_pattern: '메모장', process_name: 'notepad.exe' } },
    ] };
    const asked = [];
    let quick = null;
    c.confirmDialog = async (msg, o) => { asked.push([msg, o]); return true; };
    c.quickBindWindow = async (ci, opts) => { quick = [ci, opts]; };
    const before = { path: 'notepad.exe', wait_title: '메모장' };
    await c._followLaunchChange(before, { path: 'write.exe', wait_title: '워드패드' });
    assert.strictEqual(asked.length, 1);
    assert(asked[0][0].includes('‘메모장’ 창 안에서만') && asked[0][0].includes('write.exe'), asked[0][0]);
    assert.strictEqual(quick[0], 1);
    assert.strictEqual(quick[1].dropProcess, true);
    // 같은 프로그램이면(경로만 다른 notepad) 묻지 않는다, 관계없는 창이면 묻지 않는다
    asked.length = 0; quick = null;
    await c._followLaunchChange(before, { path: 'C:/Windows/notepad.exe' });
    assert.strictEqual(asked.length, 0);
    c.appState.cycles[1].window_binding = { enabled: true, title_pattern: '계산기', process_name: '' };
    await c._followLaunchChange(before, { path: 'write.exe' });
    assert.strictEqual(asked.length, 0);
    assert(source.includes('await this._followLaunchChange(before, { ...before, path, wait_title: waitBody.wait_title });'));

    // dropProcess면 옛 제목을 미리 채우지 않고(새 프로그램 짐작으로) 프로그램 이름을 지운다.
    c.appState = { cycles: [{ name: '입력', window_binding: { enabled: true, title_pattern: '메모장', process_name: 'notepad.exe' } }], actions: {} };
    delete c.quickBindWindow;
    const prompts = [];
    c.promptInput = async o => { prompts.push(o); return '워드패드'; };
    c.enableWindowBindingFeature = async () => true;
    c._requestSucceeded = r => r && r.status === 'updated';
    c.post = async (url, body) => { c._posted = body; return { status: 'updated' }; };
    c.showToast = () => {};
    await c.quickBindWindow(0, { launch: { path: 'write.exe', wait_title: '워드패드' }, dropProcess: true });
    assert.strictEqual(prompts[0].value, '워드패드');
    assert.strictEqual(c._posted.window_binding.process_name, '');
    assert.strictEqual(c._posted.window_binding.title_pattern, '워드패드');

    // 홈의 '🪟 창 안에서: …' 표시는 눌러 고친다(고르는 중·조건 분기 쪽은 표시만).
    assert(onelist.includes('data-ol-act="rebind-window"'));
    assert(source.includes("else if (act === 'rebind-window') this.quickBindWindow(num('ci'));"));
    // 덮어쓰기 저장 알림에 직전 모습이 남는 곳.
    assert(source.includes('덮어쓰기 전 내용은 최근 작업의 🕘 버전에 저장됩니다'));

    // 19차 a: 웹 읽기 줄 요약은 한글 종류 + 이름이 비면 '페이지의 첫 제목'(영어 heading ""가 보였다).
    c.appState = { actions: {}, cycles: [] };
    const desc = c.describeAction({ type: 'browser', backend: 'app', op: 'read', target_kind: 'role', target_role: 'heading', target_value: '', var_name: '제목' });
    assert(desc.details.includes('텍스트 읽기: 페이지의 첫 제목'), desc.details);
    assert(!desc.details.includes('heading'), desc.details);
    const named = c.describeAction({ type: 'browser', backend: 'app', op: 'click', target_kind: 'role', target_role: 'button', target_value: '검색' });
    assert(named.details.includes('버튼 "검색"'), named.details);

    console.log('r19 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
