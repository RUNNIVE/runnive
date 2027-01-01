// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 👋 홈 탭 "처음이신가요?" 안내의 ✕(이번에만 닫기)와 "다시 보지 않기".
//
// 안내는 빈 매크로에서만 뜨는데, 빈 매크로를 자주 여는 사람에게는 매번 뜨는 게 거슬린다.
// 여기서 지키려는 것:
//   - ✕는 이번 실행 동안만. 상태가 갱신될 때마다(액션을 지웠다 등) 다시 튀어나오면 안 된다.
//   - 다시 보지 않기는 앱 설정에 저장되어 **다음에 켜도** 안 뜬다.
//   - 저장이 실패하면 조용히 넘어가지 않는다 - 다음에 또 뜨면 "안 먹혔다"가 된다.
//   - 설정에서 다시 켜면 되살아난다(되돌릴 길이 있어야 한다).
//   - 설정을 아직 못 읽었을 때 잠깐 떴다 사라지지 않고, 못 읽었다고 영영 안 뜨지도 않는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');
assert(classStart >= 0 && classEnd > classStart, 'ApiClient class not found');

const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, window: {},
    location: { origin: 'http://127.0.0.1:8137', host: '127.0.0.1:8137', protocol: 'http:' },
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;

const EMPTY = { action_order: [], cycles: [{ name: '사이클 1', actions: [] }], conditions: [] };
const MADE = { action_order: ['a1'], cycles: [], conditions: [] };

function setup({ serverSettings = {}, postOk = true } = {}) {
    const elements = {
        'first-run-guide': { style: { display: 'none' } },
        'set-show-first-run-guide': { checked: true },
    };
    context.document = {
        getElementById: id => elements[id] || null,
        querySelector: () => null,
        querySelectorAll: () => [],
    };
    const client = Object.create(ApiClient.prototype);
    client.appState = null;
    client.uiMode = 'advanced';
    client.posts = [];
    client.notices = [];
    client.toasts = [];
    client.notify = async (msg) => { client.notices.push(msg); };
    client.showToast = (msg) => { client.toasts.push(msg); };
    client.applyAppSettings = () => {};
    client.get = async (url) => (url === 'settings/app'
        ? (serverSettings === null ? null : { settings: { ...serverSettings }, cycles_using_window_binding: [] })
        : null);
    client.post = async (url, body) => {
        client.posts.push({ url, body });
        if (!postOk) return { status: 'error', message: '디스크가 꽉 찼습니다.' };
        Object.assign(serverSettings, body);
        return { status: 'ok', settings: { ...serverSettings }, cycles_using_window_binding: [] };
    };
    const shown = () => elements['first-run-guide'].style.display !== 'none';
    return { client, elements, shown };
}

async function 설정을_읽기_전에는_표시하지_않고_읽으면_표시한다() {
    const { client, shown } = setup();
    client.appState = EMPTY;
    client.renderFirstRunGuide(EMPTY);
    assert.strictEqual(shown(), false, '설정을 읽기 전에 표시됐다 - 다시 보지 않기를 누른 사용자에게 깜빡인다');
    await client.loadSettings();
    assert.strictEqual(shown(), true, '설정을 읽고 나서도 빈 매크로에 안내가 표시되지 않았다');
}

async function 설정을_못_읽어도_안내가_영영_차단되지_않는다() {
    const { client, shown } = setup({ serverSettings: null });
    client.appState = EMPTY;
    await client.loadSettings();
    assert.strictEqual(shown(), true);
}

async function 무언가_만들었으면_표시되지_않는다() {
    const { client, shown } = setup();
    await client.loadSettings();
    client.renderFirstRunGuide(MADE);
    assert.strictEqual(shown(), false);
}

async function X는_이번에만_닫고_상태가_변경돼도_다시_안_튀어나온다() {
    const { client, shown, elements } = setup();
    client.appState = EMPTY;
    await client.loadSettings();
    client.closeFirstRunGuide();
    assert.strictEqual(shown(), false);
    client.renderFirstRunGuide(EMPTY);          // 상태 갱신이 또 와도
    assert.strictEqual(shown(), false, '✕로 닫았는데 상태 갱신 한 번에 다시 표시됐다');
    assert.strictEqual(client.posts.length, 0, '✕가 설정 파일까지 변경했다 - 그건 다시 보지 않기의 몫이다');
    assert.strictEqual(elements['set-show-first-run-guide'].checked, true);

    // 앱을 다시 켜면(새 화면) 다시 보인다.
    const again = setup();
    again.client.appState = EMPTY;
    await again.client.loadSettings();
    assert.strictEqual(again.shown(), true, '✕는 이번에만인데 다음 실행에도 숨었다');
}

async function 다시_보지_않기는_저장되어_다음에_켜도_안_표시된다() {
    const serverSettings = {};
    const first = setup({ serverSettings });
    first.client.appState = EMPTY;
    await first.client.loadSettings();
    await first.client.hideFirstRunGuideForever();
    assert.strictEqual(first.shown(), false);
    assert.deepStrictEqual(first.client.posts.map(p => [p.url, p.body.hide_first_run_guide]),
        [['settings/app', true]]);
    assert.strictEqual(first.elements['set-show-first-run-guide'].checked, false,
        '설정 화면의 스위치가 아직 켜진 채로 남았다');
    assert.strictEqual(first.client.notices.length, 0);
    assert.strictEqual(first.client.toasts.length, 1, '어디서 복원하는지 알려주지 않았다');

    const nextLaunch = setup({ serverSettings });
    nextLaunch.client.appState = EMPTY;
    await nextLaunch.client.loadSettings();
    assert.strictEqual(nextLaunch.shown(), false, '다시 보지 않기를 눌렀는데 다음에 켜니 또 표시됐다');
    assert.strictEqual(nextLaunch.elements['set-show-first-run-guide'].checked, false);
}

async function 저장이_실패하면_조용히_넘어가지_않는다() {
    const { client, shown } = setup({ postOk: false });
    client.appState = EMPTY;
    await client.loadSettings();
    await client.hideFirstRunGuideForever();
    assert.strictEqual(shown(), false, '이번에는 닫혀야 한다');
    assert.strictEqual(client.notices.length, 1, '저장 실패를 알리지 않았다');
    assert.strictEqual(client.toasts.length, 0, '실패했는데 "숨겼습니다"라고 했다');
}

async function 설정에서_다시_켜면_되살아난다() {
    const serverSettings = { hide_first_run_guide: true };
    const { client, shown, elements } = setup({ serverSettings });
    client.appState = EMPTY;
    await client.loadSettings();
    assert.strictEqual(shown(), false);
    client.closeFirstRunGuide();                 // 이번 실행에서 ✕까지 눌렀어도
    elements['set-show-first-run-guide'].checked = true;
    await client.saveSettings();
    assert.strictEqual(client.posts.at(-1).body.hide_first_run_guide, false);
    assert.strictEqual(shown(), true, '설정에서 다시 켰는데 안내가 안 보인다');
}

async function run() {
    await 설정을_읽기_전에는_표시하지_않고_읽으면_표시한다();
    await 설정을_못_읽어도_안내가_영영_차단되지_않는다();
    await 무언가_만들었으면_표시되지_않는다();
    await X는_이번에만_닫고_상태가_변경돼도_다시_안_튀어나온다();
    await 다시_보지_않기는_저장되어_다음에_켜도_안_표시된다();
    await 저장이_실패하면_조용히_넘어가지_않는다();
    await 설정에서_다시_켜면_되살아난다();
    console.log('first run guide tests passed');
}

run().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
