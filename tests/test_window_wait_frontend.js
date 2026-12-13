// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ⏳ 창이 뜰 때까지 기다리기 · ⏳ N초 기다리기의 화면 쪽(2026-11-22).
// 지키는 것: 홈 목록 줄 이름이 "⏳ ‘메모장’ 창이 뜰 때까지 (최대 10초)"(이름을 바꿨으면 앞에 붙는다), 액션 설명이 '창 크기·위치
// 조절'이 아니라 하는 일을 말한다, 줄 아래 '⏳ 그다음 N초 기다림'은 기본(1초)보다 길 때만, N초 단추는 빈 사이클에서 묻지 않고 거절하고
// 마지막 줄의 대기에 더하는 길(cycle/step/add_wait)로 보낸다, 명령 팔레트에도 있다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const OL = require(path.join(ROOT, 'frontend', 'onelist.js'));
const els = {};
const el = id => (els[id] = els[id] || { id, innerHTML: '', textContent: '', value: '', classList: { toggle() {} } });
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: { OrnelOneList: OL },
    document: { getElementById: el, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);

const wait = { id: 'w', name: '창 뜨기 기다리기', type: 'window_ctl', op: 'wait', target: 'match', title_pattern: '메모장', timeout: 10, on_error: 'stop' };
const state = {
    actions: {
        w: wait,
        k: { id: 'k', name: '저장', type: 'key_down', key: 's', modifiers: ['ctrl'], coords: [] },
        n: { id: 'n', name: '엔터', type: 'key_down', key: 'enter', modifiers: [], coords: [] },
    },
    conditions: [], current_cycle_idx: 0,
    cycles: [{ name: '사이클 1', actions: [
        { action_id: 'w', interval: 1, interval_unit: 's', interval_mode: 'fixed' },
        { action_id: 'k', interval: 4, interval_unit: 's', interval_mode: 'fixed' },
        { action_id: 'n', interval: 1, interval_unit: 's', interval_mode: 'fixed' },
    ] }],
    global_sequence: [{ type: 'cycle', cycle_index: 0 }],
    global_settings: { loop_mode: 'count', loop_count: 1 },
};
d.appState = state;

// 줄 이름·설명
assert.strictEqual(d._homeOrderLabel(state.cycles[0].actions[0], state), '⏳ ‘메모장’ 창이 뜰 때까지 (최대 10초)');
assert.strictEqual(d._homeOrderLabel({ action_id: 'x' }, { actions: { x: Object.assign({}, wait, { name: '로그인 창' }) } }),
    '로그인 창 — ⏳ ‘메모장’ 창이 뜰 때까지 (최대 10초)');
assert.strictEqual(d._homeOrderLabel({ action_id: 'x' }, { actions: { x: Object.assign({}, wait, { name: '창 뜨기 기다리기 2', title_pattern: '', process_name: 'excel.exe', timeout: 9999 }) } }),
    '⏳ ‘excel.exe’ 창이 뜰 때까지 (최대 10분)', '엔진처럼 600초에서 끊는다');
const desc = d.describeAction(wait);
assert.strictEqual(desc.typeLabel, '⏳ 창이 뜰 때까지 기다리기');
assert(desc.details.includes('‘메모장’ 창이 뜰 때까지') && desc.details.includes('안 뜨면 정지'), desc.details);
assert.strictEqual(d.describeAction({ type: 'window_ctl', op: 'focus', target: 'match', title_pattern: '메모장' }).typeLabel, '🪟 창 크기·위치 조절');

// 홈 목록: 기본(1초)보다 긴 대기만 줄 아래에 보인다
const model = OL.buildOneList(state, d);
const rows = model.items.find(it => it.kind === 'box').rows;
assert.strictEqual(JSON.stringify(rows.map(r => r.line2)), JSON.stringify(['', '⏳ 그다음 4초 기다림', '']));
const html = OL.renderOneListHtml(model, {});
assert(html.includes('⏳ 그다음 4초 기다림') && html.includes('⏳ ‘메모장’ 창이 뜰 때까지 (최대 10초)'));
const random = OL.buildOneList(Object.assign({}, state, { cycles: [{ name: 'c', actions: [
    { action_id: 'k', interval_mode: 'random', interval_min: 1, interval_max: 3, interval_min_unit: 's', interval_max_unit: 's' },
    { action_id: 'n', interval: 0, interval_mode: 'fixed' }] }] }), d).items[0].rows;
assert.strictEqual(JSON.stringify(random.map(r => r.line2)), JSON.stringify(['⏳ 그다음 1초~3초 중 무작위로 기다림', '']));

// ⏳ N초 기다리기 단추
(async () => {
    const posts = [], notes = [], toasts = [];
    d.notify = async (m) => { notes.push(m); };
    d.showToast = (m) => toasts.push(m);
    d.promptInput = async () => '3';
    d.post = async (url, body) => { posts.push([url, body]); return { status: 'updated', seconds: 3, action_name: '엔터' }; };
    d.getAppState = async () => {};
    let confirmAsked = false;
    d.confirmDialog = async () => { confirmAsked = true; return true; };
    await d.addSecondsWait();
    // 더하지 않고 그 시간으로 정한다(10차 b: 2를 넣었더니 3초) - 되풀이하지 않는 사이클은 '언제'를 묻지 않는다
    assert(!confirmAsked, '되풀이하지 않는 사이클인데 언제 기다릴지 물었다');
    assert.strictEqual(JSON.stringify(posts), JSON.stringify([['cycle/step/add_wait', { cycle_index: 0, seconds: 3, after_repeat: false }]]));
    assert(toasts[0].includes('‘엔터’ 뒤에 3초 기다립니다') && !toasts[0].includes('더'), toasts[0]);

    // 되풀이 사이클이면 '되풀이가 다 끝난 뒤 한 번'을 고를 수 있다
    const saved = d.appState;
    d.appState = Object.assign({}, state, { global_sequence: [{ type: 'cycle', cycle_index: 0, loop_mode: 'count', loop_count: 3, after_loop_wait: 0 }] });
    d.post = async (url, body) => { posts.push([url, body]); return { status: 'updated', after_repeat: true, seconds: 3, cycle_name: 'c' }; };
    await d.addSecondsWait();
    assert(confirmAsked, '되풀이 사이클인데 언제 기다릴지 묻지 않았다');
    assert.strictEqual(JSON.stringify(posts.at(-1)), JSON.stringify(['cycle/step/add_wait', { cycle_index: 0, seconds: 3, after_repeat: true }]));
    assert(toasts.at(-1).includes('되풀이가 다 끝난 뒤 3초'), toasts.at(-1));
    posts.length = 1;
    d.appState = saved;

    // 빈 사이클은 묻지도 않고 거절
    let asked = false;
    d.promptInput = async () => { asked = true; return '3'; };
    d.appState = { current_cycle_idx: 0, cycles: [{ name: 'c', actions: [{ type: 'record_group_end' }] }] };
    await d.addSecondsWait();
    assert(!asked && posts.length === 1 && notes.at(-1).includes('아직 줄이 없습니다'), notes);

    // 잘못된 숫자
    d.appState = state;
    d.promptInput = async () => '세 초';
    await d.addSecondsWait();
    assert(posts.length === 1 && notes.at(-1).includes('0보다 큰 숫자'));

    // 명령 팔레트
    const labels = d.commandPaletteItems().map(i => i.label);
    assert(labels.includes('⏳ 창이 뜰 때까지 기다리기') && labels.some(l => l.startsWith('⏳ N초 기다리기')), labels);
    console.log('window wait frontend tests passed');
})().catch(e => { console.error(e); process.exit(1); });
