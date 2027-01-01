// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 녹화 편집 창 디버깅(2026-12-24)에서 고친 것들 - main.js·record_review.js·i18n.js를 화면 없이 확인한다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const ROOT = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(ROOT, 'frontend', file), 'utf8');
const source = read('main.js');
const R = require('../frontend/record_review.js');
const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, Math, Date, JSON,
    window: { RecordReview: R }, esc: R.escHtml,
    Option: function (text, value) { return { text, value }; },
});
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const plain = value => JSON.parse(JSON.stringify(value));      // vm 안 객체는 다른 realm이다
let fields = {};
context.document = { getElementById: id => fields[id] || null, querySelector: () => null, querySelectorAll: () => [] };

function recording() {
    return {
        type: 'record', coords: [[10, 10], [20, 20], [30, 30], [40, 40], [0, 0], [50, 50]],
        buttons: ['left', 'left', 'drag', 'drag_end', 'key_tap', 'left'], keys: ['', '', '', '', 'a', ''],
        intervals: [1, 1, 0, 1, 1, 1], interval_units: Array(6).fill('s'), durations: [100, 100, 300, 0, 50, 100],
        paths: Array(6).fill(null),
    };
}

function editor(action = recording(), cycle = {}) {
    fields = { 'edit-input-mode': { value: '' }, 'edit-playback-speed': { value: '1' } };
    const client = Object.create(context.ApiClient.prototype);
    Object.assign(client, {
        posts: [], asked: [], notes: [], answer: true,
        appState: { cycles: [{ actions: [{ action_id: 'a1' }], ...cycle }] },
        _editingAction: { actionId: 'a1', action, recordEditContext: { opened_seq: 1, macro_fingerprint: 'f' } },
        async post(route, body) {
            this.posts.push({ route, body: plain(body) });
            return { status: { 'action/edit': 'updated', 'action/split_recording_at': 'split' }[route] || 'ok' };
        },
        async confirmDialog(message, opts) { this.asked.push(opts.title); return this.answer; },
        async notify(message) { this.notes.push(message); },
        async getAppState() { return this.appState; },
        async _openCommonModal() { return null; },
        showToast() {},
        closeActionEditModal() { this._recEdit = null; this._editingAction = null; },
    });
    client._recEdit = {
        undo: [], holeUndo: [], holes: [], future: ['다시 하기'], baseline: null,
        view: { selected: new Set(), groups: [], holes: new Map(), setEvents() {}, renderToolbar() {}, renderMap() {}, renderDetail() {}, selectIndices() {} },
    };
    client._recEdit.baseline = client._recEditSignature();
    return client;
}
const routes = client => client.posts.map(p => p.route);

test('분리: 자르는 위치 말고 남은 삭제한 위치가 있으면 저장 전에 확인한다', async () => {
    let client = editor();
    client._recEdit.holes = [null, { click: 1 }];
    await client.recEditSplitAt(1);
    assert.deepStrictEqual(client.asked, ['녹화 분리'], '자르는 그 위치는 다시 확인하지 않는다');
    assert.deepStrictEqual(routes(client), ['action/edit', 'action/split_recording_at']);

    client = editor();
    client._recEdit.holes = [null, { click: 1 }, { key: 1 }];
    client.confirmDialog = async (message, opts) => { client.asked.push(opts.title); return opts.title === '녹화 분리'; };
    await client.recEditSplitAt(1);
    assert.deepStrictEqual(client.asked, ['녹화 분리', '삭제한 위치 확인']);
    assert.deepStrictEqual(routes(client), [], '돌아가기면 저장도 분리도 하지 않는다');
});

test('분리: 서버가 거절할 줄이면 저장하기 전에 차단하고 이유를 말한다', async () => {
    const core = fs.readFileSync(path.join(ROOT, 'macro_core.py'), 'utf8').replace(/"\s*\r?\n\s*"/g, '');
    const held = recording();
    held.buttons[1] = 'key_down'; held.keys[1] = 'ctrl'; held.buttons[4] = 'key_up'; held.keys[4] = 'ctrl';
    const cases = [
        [recording(), { action_order_str: '1-1' }, 1, /사용자 지정 순서/],
        [recording(), { actions: [{ action_id: 'a1', loop_mode: 'count', loop_count: 3 }] }, 1, /반복을 1번으로/],
        [recording(), { actions: [{ action_id: 'a1', loop_mode: 'duration' }] }, 1, /반복을 1번으로/],
        [recording(), {}, 3, /드래그의 시작과 끝/],
        [held, {}, 4, /키를 누른 채/],
    ];
    for (const [action, cycle, at, why] of cases) {
        const client = editor(action, cycle);
        await client.recEditSplitAt(at);
        assert.match(client.notes[0] || '', why);
        assert(core.includes(client.notes[0]), '서버와 같은 글이어야 번역도 하나로 된다');
        assert.deepStrictEqual([client.asked, client.posts], [[], []]);
        assert(client._editingAction, '편집 창은 그대로 남는다');
    }
    const once = editor(recording(), { actions: [{ action_id: 'a1', loop_mode: 'count', loop_count: 1 }] });
    await once.recEditSplitAt(4);
    assert.deepStrictEqual(routes(once), ['action/edit', 'action/split_recording_at']);
});

test('대기 추가: 추가할 수 없는 줄이면 수정한 녹화를 저장하기 전에 차단한다', () => {
    const start = source.indexOf('const draft = this._recordWaitDraft;');
    const body = source.slice(start, source.indexOf("this.post('condition/add', body)", start));
    const check = body.indexOf('this._recSplitRefusal({ cycleIndex: cycle_index, stepIndex: step_index }, at)');
    assert(check > 0 && check < body.indexOf('this.saveActionEdit()'), '액션 저장보다 먼저 확인해야 한다');
});

test('저장: 확인하는 동안 변경된 녹화도 배열 길이가 서로 같다', async () => {
    const client = editor();
    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    client.confirmDialog = async () => { client.recEditUndo(); return true; };
    let body;
    client.post = async (_, sent) => { body = plain(sent); return { status: 'updated' }; };
    assert.strictEqual(await client.saveActionEdit(), true);
    assert.deepStrictEqual(['coords', 'buttons', 'keys', 'paths', 'interval_units', 'intervals', 'durations'].map(k => body[k].length), Array(7).fill(6));
});

test('저장: 이동한 위치를 어디에 사용할지 선택하기 전에는 저장하지 않는다', async () => {
    const client = editor();
    client._recEdit.sceneChoicePending = true;
    assert.strictEqual(await client.saveActionEdit(), false);
    assert.deepStrictEqual([client.posts, client.notes.length], [[], 1]);
});

test('저장: 손대지 않은 대기의 변수 글은 숫자로 변경해 전송하지 않는다', async () => {
    const action = recording();
    action.intervals[0] = '${wait}';
    const client = editor(action);
    client._recEditField({ dataset: { field: 'dur', i: '0' }, value: '250' });
    await client.saveActionEdit();
    assert.strictEqual(client.posts[0].body.intervals, undefined);
    assert.strictEqual(client.posts[0].body.durations[0], 250);
});

test('저장 안내의 번호는 타임라인에서 누름과 뗌을 한 줄로 센 번호다', async () => {
    const action = recording();
    action.keys[4] = '';
    const client = editor(action);
    client._recEdit.baseline = JSON.stringify({ ...JSON.parse(client._recEdit.baseline), keys: ['', '', '', '', 'a', ''] });
    await client.saveActionEdit();
    client._recEdit.timelineHistory = () => {};
    await client.saveActionEdit();
    assert.deepStrictEqual(client.notes, ['5번 이벤트에 키 이름을 입력하세요.', '4번 이벤트에 키 이름을 입력하세요.']);
});

test('숫자 칸을 비우면 실행 취소 기록도 삭제한 위치 기록도 남지 않는다', () => {
    const client = editor();
    const rec = client._recEdit;
    for (const field of ['x', 'y', 'ex', 'ey', 'dur', 'interval']) client._recEditField({ dataset: { field, i: '2' }, value: '' });
    client._recEditField({ dataset: { field: 'ex', i: '0' }, value: '5' });      // 드래그가 아닌 입력의 끝점
    assert.deepStrictEqual([rec.undo.length, rec.holeUndo.length, rec.future.length], [0, 0, 1]);
    client._recEditField({ dataset: { field: 'x', i: '0' }, value: '11' });
    assert.deepStrictEqual([rec.undo.length, rec.holeUndo.length, rec.future.length], [1, 1, 0], '수정하면 다시 하기는 비운다');
});

test('실제 화면에서 끄는 동안에도 삭제한 위치 앞뒤 경로를 한 묶음으로 연결하지 않는다', () => {
    const client = editor({ type: 'record', coords: [[0, 0], [50, 0], [300, 300], [350, 300]], buttons: Array(4).fill('move'), intervals: Array(4).fill(0.05) });
    client._recEditPushOverlay = () => {};
    const view = client._recEdit.view;
    view.events = R.eventsFromAction(client._editingAction.action);
    view.holes = new Map([[2, { click: 1 }]]);
    view.groups = R.groupEvents(view.events, { breakBefore: new Set([2]) });
    client._recEditMovePoint(0, 10, 10, false);
    assert.deepStrictEqual(view.groups.map(g => g.indices), [[0, 1], [2, 3]]);
});

test('편집 칸은 매크로에 든 HTML을 텍스트로만 표시한다', () => {
    const bad = '"><img src=x onerror=alert(1)>';
    const client = editor({ ...recording(), buttons: [bad, 'left', 'left', 'left', 'left', 'left'] });
    const form = client._recEditEventForm({ events: R.eventsFromAction(client._editingAction.action) }, 0);
    assert(form.includes('&lt;img') && !form.includes('<img'));

    const box = { innerHTML: '' };
    client._placeEditGeneral = () => {};
    for (const action of [
        ...['single', 'right', 'middle', 'multi'].map(type => ({ type, coords: [[bad, bad]] })),
        { type: 'drag', coords: [[bad, bad], [bad, bad]], drag_duration: bad },
        { type: 'scroll_down', coords: [[bad, bad]], scroll_amount: bad },
    ]) {
        fields['edit-type-specific'] = box;
        client._renderTypeSpecificUI(action);
        assert(box.innerHTML.includes('&lt;img') && !box.innerHTML.includes('<img'), action.type);
    }
});

test('다시 시도: 0번·0초와 시간 단위를 그대로 저장하고, 사용한 적 없는 조건을 적지 않는다', () => {
    const select = values => ({ value: '', options: values.map(value => ({ value })), add(o) { this.options.push(o); }, appendChild(o) { this.options.push(o); }, style: {} });
    const saved = action => {
        fields = {
            'edit-retry-cond': select([]), 'edit-retry-nocond': { style: {} }, 'edit-retry-enabled': {}, 'edit-retry-body': { style: {} },
            'edit-retry-expect': {}, 'edit-retry-timeout': {}, 'edit-retry-timeout-unit': select(['s', 'ms', 'm']), 'edit-retry-max': {}, 'edit-retry-onfail': {},
        };
        context.document.createElement = () => ({});
        const client = Object.create(context.ApiClient.prototype);
        client.appState = { conditions: [{ name: '확인', cond_type: 'image' }] };
        client._editingAction = { action };
        client._fillRetrySection(action);
        const unit = fields['edit-retry-timeout-unit'];
        assert(unit.options.some(o => o.value === unit.value), '칸에 없는 단위를 선택하면 브라우저는 빈 칸이 된다');
        const body = {};
        client._collectRetryFields(body);
        return body;
    };
    const kept = saved({ retry_enabled: true, retry_cond_index: 0, retry_max: 0, retry_timeout: 0, retry_timeout_unit: 'h' });
    assert.deepStrictEqual([kept.retry_enabled, kept.retry_cond_index, kept.retry_max, kept.retry_timeout, kept.retry_timeout_unit], [true, 0, 0, 0, 'h']);
    assert.strictEqual(saved({ retry_timeout_unit: '초' }).retry_timeout_unit, 's');
    assert.strictEqual(saved({}).retry_cond_index, -1);
    assert.strictEqual(saved({ retry_enabled: false, retry_cond_index: 0 }).retry_cond_index, 0, '껐을 뿐이면 선택한 조건은 남긴다');
});

function minimized(client, dirty = true) {
    context.RecordTimeline = { minimized: () => true, dirty: () => dirty, nudge: message => client.notes.push(message) };
}

test('다른 매크로를 여는 길은 모두 최소화한 녹화 편집을 먼저 확인한다', async () => {
    for (const route of ['engine/new', 'engine/load', 'onboarding/example', 'engine/versions/restore']) {
        const calls = [...source.matchAll(new RegExp(`this\\.(\\w+)\\('${route}'`, 'g'))].map(m => m[1]);
        assert.deepStrictEqual(calls, ['_postOpenMacro'], route);
        for (const file of fs.readdirSync(path.join(ROOT, 'frontend')).filter(f => f.endsWith('.js') && f !== 'main.js')) {
            assert(!read(file).includes(`'${route}'`), `${file}가 ${route}를 따로 부릅니다`);
        }
    }
    try {
        const client = editor();
        client.refreshRecentFiles = () => {};
        client._resetRehearsalPanel = () => {};
        client.post = async route => { client.posts.push(route); return { status: route === 'engine/new' ? 'new' : 'loaded' }; };
        minimized(client);
        client.answer = false;
        await client._doNewMacro();
        await client._doLoadMacro('b.json');
        await client.openFirstExample();
        assert.deepStrictEqual([client.posts, client.notes, client.asked.length], [[], [], 3]);
        assert(client._editingAction, '계속 편집이면 편집을 남긴다');
        client.answer = true;
        await client._doLoadMacro('b.json');
        assert.deepStrictEqual(client.posts, ['engine/load']);
        assert.strictEqual(client._editingAction, null, '이어서 열 수 없는 편집은 닫는다');

        const clean = editor();
        clean.refreshRecentFiles = () => {};
        clean.post = async () => ({ status: 'error', message: '없는 파일' });
        minimized(clean, false);
        await clean._doLoadMacro('b.json');
        assert.deepStrictEqual(clean.asked, [], '수정한 것이 없으면 확인하지 않는다');
        assert(clean._editingAction, '열지 못했으면 편집은 그대로다');
    } finally { delete context.RecordTimeline; }
});

test('최소화해 둔 바로 그 녹화는 분할하지 않고 알린다', async () => {
    try {
        const client = editor(recording(), { actions: [{ action_id: 'a1' }, 'other'] });
        minimized(client);
        await client.splitRecordingAction(0, 0);
        assert.deepStrictEqual([client.posts, client.notes], [[], ['녹화 편집을 먼저 저장하거나 닫아 주세요.']]);
        client.notify = async () => {};
        await client.splitRecordingAction(0, 1);
        assert.deepStrictEqual(routes(client), ['action/split_recording'], '다른 녹화는 차단하지 않는다');
        // 블록 모드의 분할도 같은 문을 지난다.
        const blocks = fs.readFileSync(path.join(__dirname, '../frontend/blocks.js'), 'utf8');
        const body = blocks.slice(blocks.indexOf('async function splitRecordingFromBlockMode'), blocks.indexOf('function renderFromState'));
        assert(body.indexOf('_recSplitBlockedByDraft(') > 0 && body.indexOf('_recSplitBlockedByDraft(') < body.indexOf("post('action/split_recording'"));
    } finally { delete context.RecordTimeline; }
});

test('앱 ✕를 두 번 눌러도 녹화 편집 확인함은 한 번이다', async () => {
    try {
        const client = editor();
        fields['close-confirm-modal'] = { style: {} };
        context._modalIsOpen = () => false;
        context.RecordTimeline = { dirty: () => true };
        client.get = async route => { client.posts.push(route); return {}; };
        let answer;
        client.confirmDialog = () => { client.asked.push('종료'); return new Promise(resolve => { answer = resolve; }); };
        const first = client.confirmAppClose();
        client.confirmAppClose();
        await new Promise(resolve => setTimeout(resolve, 0));
        assert.deepStrictEqual([client.asked.length, client.posts.length], [1, 2], '두 번째에도 서버에는 보고 있다고 알린다');
        answer(false);
        await first;
        const again = client.confirmAppClose();
        await new Promise(resolve => setTimeout(resolve, 0));
        assert.strictEqual(client.asked.length, 2, '답한 뒤에 다시 누르면 다시 확인한다');
        answer(false);
        await again;
    } finally { delete context.RecordTimeline; delete context._modalIsOpen; }
});

test('저장하는 중에 닫기를 눌러도 버릴지 확인하지 않는다', async () => {
    const client = editor();
    client._editingAction.savePending = true;
    client._recEditField({ dataset: { field: 'x', i: '0' }, value: '99' });
    await client.requestCloseActionEditModal();
    assert.deepStrictEqual(client.asked, []);
    assert(client._editingAction, '저장에 실패하면 이어서 수정할 수 있다');
});

test('키가 없는 키 입력은 "키 키"가 아니라 "키 입력"이다', () => {
    assert.strictEqual(R.eventLabel({ type: 'key_tap', key: '' }), '키 입력');
    assert.strictEqual(R.eventLabel({ type: 'key_tap', key: 'a' }), 'A 키');
});
