// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 12차(2026-11-22)에서 고친 것의 화면 쪽.
// - ⏰ 창: 지금 상태 한 줄, 켜 둔 '재부팅돼도 이어서'를 풀면 바로 끈다, 끌 때 로그인하면 켜기도 같이 끌지 묻는다, 단추 이름(11차 b)
// - 홈 목록: 정한 시각마다 도는 매크로의 상태 줄(12차 a·b)
// - 사이클이 하나뿐일 때 '🪟 창 안에서만 입력하게' - 맨 앞이 프로그램 실행이면 나눠서 묶는다(12차 a)
// - 다시 켜 둘 예약을 저장하면 고친 내용으로 이어진다고 말한다(12차 a)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
const OL = require(path.join(ROOT, 'frontend', 'onelist.js'));

class El {
    constructor(id = '') { this.id = id; this.style = {}; this.dataset = {}; this.textContent = ''; this.value = ''; this.checked = false; this.hidden = false; this.innerHTML = ''; this.classList = { toggle() {}, add() {}, remove() {} }; }
    setAttribute() {}
    getAttribute() { return null; }
    focus() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const document = { getElementById: get, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout: f => { f(); return 0; }, clearTimeout, Math, Date, JSON, Number,
    window: { OrnelOneList: OL }, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // ── 상태 한 줄 ──
    c.appSettings = { schedule_resume: '아침.json' };
    assert(c._scheduleStatusText({ opened_file: '아침.json', is_running: false }).includes('아직 꺼져 있음'));
    assert(c._scheduleStatusText({ opened_file: '아침.json', is_running: false }).includes('재부팅 뒤에도 저절로 다시 켬'));
    assert(c._scheduleStatusText({ opened_file: '아침.json', agent_run: { macro: '아침.json' } }).includes('켜져 있음'),
        '로그인 뒤 다시 켜 둔 사본 실행도 켜져 있음으로');
    assert(c._scheduleStatusText({ opened_file: '저녁.json', is_running: true }).includes('재부팅되면 꺼진 채'));

    // ── ⏰ 창: 다시 열면 상태 줄 ──
    c.appState = { opened_file: '아침.json', is_running: false,
        conditions: [{ cond_type: 'time', time_mode: 'daily', scheduled_time: '18:00:00' }],
        global_sequence: [{ type: 'trigger', condition_index: 0 }, { type: 'cycle', cycle_index: 0 }], cycles: [{ actions: [] }] };
    c.currentFilename = '아침.json';
    let signinOn = true;
    c.get = async url => (url === 'settings/start-at-signin' ? { enabled: signinOn } : {});
    await c.openQuickScheduleModal();
    assert.strictEqual(get('qs-status').hidden, false);
    assert(get('qs-status').textContent.startsWith('지금: ⏰ 아직 꺼져 있음'), get('qs-status').textContent);
    assert.strictEqual(get('qs-resume').checked, true);

    // ── 켜 둔 것을 풀면 바로 끄고, 로그인하면 켜기도 같이 끌지 묻는다 ──
    const posts = [];
    let asked = null;
    c.post = async (url, body) => { posts.push([url, JSON.parse(JSON.stringify(body))]); return { status: 'ok', macro: '' }; };
    c.showToast = () => {};
    c.loadStartAtSignIn = () => {};
    c.notify = async () => {};
    c.confirmDialog = async (m, o) => { asked = [m, o]; return true; };
    get('qs-resume').checked = false;
    await c.onQuickScheduleResumeToggle();
    assert.deepStrictEqual(posts.map(p => p[0]), ['settings/schedule-resume', 'settings/start-at-signin']);
    assert.deepStrictEqual(posts[0][1], { macro: '', enabled: false });
    assert.deepStrictEqual(posts[1][1], { enabled: false });
    assert(asked[1].okText === '같이 끄기' && asked[1].cancelText === '그대로 두기');
    assert.strictEqual(get('qs-resume').dataset.was, '0');
    assert(get('qs-status').textContent.includes('재부팅되면 꺼진 채'));
    // 로그인하면 켜기가 이미 꺼져 있으면 묻지 않는다
    posts.length = 0; asked = null; signinOn = false;
    c.appSettings.schedule_resume = '아침.json';
    get('qs-resume').dataset.was = '1'; get('qs-resume').checked = false;
    await c.onQuickScheduleResumeToggle();
    assert.deepStrictEqual(posts.map(p => p[0]), ['settings/schedule-resume']);
    assert.strictEqual(asked, null);
    // 처음부터 꺼져 있던 칸을 켰다 끄는 것은 아무것도 보내지 않는다
    posts.length = 0;
    get('qs-resume').dataset.was = '0'; get('qs-resume').checked = false;
    await c.onQuickScheduleResumeToggle();
    assert.strictEqual(posts.length, 0);

    // ── 홈 목록의 상태 줄 ──
    const base = { actions: { a: { id: 'a', name: '알림', type: 'notify', message: 'x' } }, action_order: ['a'],
        conditions: [{ name: '매일 18:00 예약', cond_type: 'time', time_mode: 'daily', scheduled_time: '18:00:00' }],
        cycles: [{ name: '사이클 1', actions: [{ action_id: 'a' }] }], current_cycle_idx: 0,
        global_settings: { loop_mode: 'infinite' }, opened_file: '아침.json' };
    const sched = Object.assign({}, base, { global_sequence: [{ type: 'trigger', condition_index: 0, is_background: false }, { type: 'cycle', cycle_index: 0 }] });
    c.appSettings.schedule_resume = '아침.json';
    c._syncHomeAdd = () => {};
    c._openedFromHome = () => false;
    c.renderHomeOrder(sched);
    assert(get('home-order-list').innerHTML.includes('ol-schedule-status') && get('home-order-list').innerHTML.includes('재부팅 뒤에도'));
    c.renderHomeOrder(Object.assign({}, base, { global_sequence: [{ type: 'cycle', cycle_index: 0 }] }));
    assert(!get('home-order-list').innerHTML.includes('ol-schedule-status'), '예약이 아니면 상태 줄이 없다');

    // ── 사이클이 하나뿐일 때 창 안에서 단추 ──
    const solo = OL.renderOneListHtml(OL.buildOneList(Object.assign({}, base, { global_sequence: [{ type: 'cycle', cycle_index: 0 }] }), c), { placing: true });
    assert(solo.includes('data-ol-act="solo-window"') && solo.includes('🪟 창 안에서만 입력하게'));
    // 맨 앞이 프로그램 실행이면 그 다음 줄부터 나눠서 묶는다
    // 18차부터는 속성 창 대신 한 줄짜리 창(quickBindWindow)이 뜬다 - 그 창이 받은 사이클·미리 채운 제목을 본다.
    const opened = [];
    const quick = [];
    c.quickBindWindow = async (ci, opts = {}) => { opened.push(ci); quick.push(c._guessWindowTitle(opts.launch)); };
    c.getAppState = async () => {};
    c.reportRequestFailure = async () => {};
    c.appState = { actions: { l: { id: 'l', type: 'launch', name: '메모장 열기', wait_title: '메모장' }, p: { id: 'p', type: 'paste' } },
        cycles: [{ actions: [{ action_id: 'l' }, { action_id: 'p' }] }] };
    posts.length = 0;
    c.post = async (url, body) => { posts.push([url, JSON.parse(JSON.stringify(body))]); return { status: 'split', index: 1 }; };
    c.confirmDialog = async () => true;
    await c._homeSoloWindow(0);
    assert.deepStrictEqual(posts, [['cycle/split', { cycle_index: 0, step_index: 1 }]]);
    assert.deepStrictEqual(opened, [1]);
    assert.strictEqual(quick[0], '메모장', '기다릴 창 이름을 미리 넣는다');
    // 취소면 아무것도 하지 않는다, 맨 앞이 프로그램 실행이 아니면 바로 연다
    posts.length = 0; opened.length = 0;
    c.confirmDialog = async () => false;
    await c._homeSoloWindow(0);
    assert.deepStrictEqual([posts.length, opened.length], [0, 0]);
    c.appState.cycles = [{ actions: [{ action_id: 'p' }, { action_id: 'l' }] }];
    await c._homeSoloWindow(0);
    assert.deepStrictEqual([posts.length, opened], [0, [0]]);

    // ── 저장 알림 ──
    let toast = '';
    c.showToast = m => { toast = m; };
    c.refreshRecentFiles = () => {};
    c.openedExample = () => false;
    c.currentFilename = '아침.json';
    c.postSave = async () => ({ status: 'saved', filename: '아침.json' });
    c.appSettings.schedule_resume = '아침.json';
    await c.saveMacro();
    assert(toast.includes('재부팅 뒤 다시 켜는 예약도 고친 내용으로'), toast);
    c.appSettings.schedule_resume = '';
    await c.saveMacro();
    assert(!toast.includes('재부팅'), toast);

    // ── 창·도움말 글 ──
    assert(html.includes('>이 시각으로 맞추기</button>') && !html.includes('이 시각마다 실행하기'));
    assert(html.includes('id="qs-status"') && html.includes('이미 켜 둔 것을 풀면 바로 꺼집니다'));
    assert(!html.includes('모양이 바뀌었으면'), "창 안내와 도움말의 말이 달랐다 - '맨 앞 기다리기가 없어졌으면'");
    assert(html.includes('<b>그 창에만 들어가야 하면</b>'), '붙여넣기 창의 창 안에서 안내');
    assert(/\.settings-row-item > \.btn \{[^}]*white-space: nowrap/.test(css), "설정 오른쪽 단추가 '끄/기'로 꺾이지 않게");

    console.log('r12 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
