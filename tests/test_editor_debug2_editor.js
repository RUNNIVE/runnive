// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 녹화 편집 창 두 번째 디버깅(2026-12-25)에서 고친 것들 - main.js·record_review.js·blocks.js를 화면 없이 확인한다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const ROOT = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(ROOT, 'frontend', file), 'utf8').replace(/\r\n/g, '\n');
const source = read('main.js');
const R = require('../frontend/record_review.js');
let fields = {};
const document = { getElementById: id => fields[id] || null, querySelector: () => null, querySelectorAll: () => [], activeElement: null };
const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, Math, Date, JSON, document,
    window: { RecordReview: R }, esc: R.escHtml, _modalIsOpen: () => true, _topOpenModal: () => fields['action-edit-modal'],
});
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const plain = value => JSON.parse(JSON.stringify(value));      // vm 안 객체는 다른 realm이다
const bare = () => Object.create(context.ApiClient.prototype);

function record(buttons, extra = {}) {
    const n = buttons.length;
    return {
        type: 'record', buttons, coords: buttons.map((_, i) => [10 * i, 10 * i]), keys: Array(n).fill(''),
        intervals: Array(n).fill(1), interval_units: Array(n).fill('s'), durations: Array(n).fill(100), paths: Array(n).fill(null), ...extra,
    };
}

function editor(action, state = {}) {
    fields = { 'edit-input-mode': { value: '' }, 'edit-playback-speed': { value: String(action.playback_speed || 1) }, 'action-edit-modal': {} };
    const client = bare();
    Object.assign(client, {
        posts: [], asked: [], notes: [], replies: [],
        appState: { opened_seq: 1, macro_fingerprint: 'f1', actions: { a1: plain(action) }, conditions: [{ name: 'c' }], cycles: [], ...state },
        _editingAction: { actionId: 'a1', action, editorId: 7, recordEditContext: { opened_seq: 1, macro_fingerprint: 'f1' } },
        async post(route, body) {
            this.posts.push({ route, body: plain(body ?? {}) });
            return this.replies.shift() || { status: route === 'action/edit' ? 'updated' : 'ok' };
        },
        async confirmDialog(message, opts) { this.asked.push({ message, ...opts }); return this.answer ?? true; },
        async notify(message) { this.notes.push(message); },
        async getAppState() { return this.appState; },
        async get() { return this.appState; },
        showToast(message) { this.notes.push(message); },
        closeActionEditModal() { this._recEdit = null; this._editingAction = null; },
        _recEditPushOverlay() {},
    });
    client._editingAction.openBase = client._editBase(client.appState, 'a1');
    const view = {
        selected: new Set(), groups: [], holes: new Map(), events: [], drawn: 0,
        setEvents(events, { holes }) { this.events = events; this.holes = holes; this.drawn += 1; this.groups = R.groupEvents(events, { breakBefore: new Set(holes.keys()) }); },
        renderToolbar() {}, renderMap() {}, renderDetail() {}, selectIndices(list) { this.selected = new Set(list); },
        focusIndex(i) { this.selected = new Set(this.groups.find(g => g.indices.includes(i)).indices); },
    };
    client._recEdit = { undo: [], holeUndo: [], holes: [], view, original: action.coords.map((_, i) => i) };
    client._recEdit.baseline = client._recEditSignature();
    client._recEditRefresh();
    return client;
}
const times = client => R.eventsFromAction(client._editingAction.action, client._recEditPlaybackOptions()).map(e => [e.type, +e.t.toFixed(4)]);

// ── 화면에 넣는 글 ──────────────────────────────────────────────────

test('escapeHtml은 따옴표도 변경한다 - 속성값 안에서도 사용한다', () => {
    const client = bare();
    const out = client.escapeHtml(`"' onfocus='alert(1)' <b>&`);
    assert(!/["'<>]/.test(out), out);
    assert.strictEqual(client.escapeHtml('&quot;'), '&amp;quot;', '두 번 변경하면 텍스트가 변경되므로 부르는 곳은 원래 글을 준다');
    assert.strictEqual(client.escapeHtml(null), '');
    assert.strictEqual(client.escapeHtml(0), '0');
});

test('escapeHtml의 결과는 innerHTML 글에만 들어간다', () => {
    // textContent·비교·클립보드에 쓰면 &quot;가 글자로 보인다.
    const lines = source.split('\n').filter(line => /\bthis\.escapeHtml\(/.test(line));
    assert(lines.length >= 15);
    for (const line of lines) {
        assert(!/(textContent|innerText)\s*=|writeText|===/.test(line), line.trim());
    }
});

test('사이클 묶음 이름과 화면 인식 클릭 영역의 값은 속성을 끊지 못한다', () => {
    assert(source.includes('onclick="api.toggleCycleGroup(${jsq(g.key)})"'));
    assert(!/value="\$\{region\[/.test(source), '영역 숫자는 매크로 파일에서 온 글일 수 있다');
});

// ── 되돌리기·고른 번호 ─────────────────────────────────────────────

test('목록에서 되돌리면 다시 실행에 지금 상태가 들어가고 선택한 번호도 돌아온다', () => {
    const client = editor(record(['left', 'left', 'left']));
    const rec = client._recEdit;
    rec.view.selected = new Set([0]);
    client.recEditAdd(0);
    assert.deepStrictEqual([...rec.view.selected], [1]);
    client.recEditUndo();
    assert.deepStrictEqual([...rec.view.selected], [0], '되돌린 뒤 삭제가 다른 입력을 삭제하면 안 된다');
    assert.strictEqual(rec.future.length, 1);
    assert.strictEqual(rec.future[0].snap.coords.length, 4, '다시 실행하면 추가한 입력이 돌아온다');
    assert.deepStrictEqual(rec.future[0].snap.original, [0, null, 1, 2]);
    client._recEditField({ dataset: { field: 'x', i: '0' }, value: '5' });
    assert.deepStrictEqual(plain(rec.future), [], '새로 고치면 다시 실행은 비운다');
});

test('타임라인이 부른 실행 취소는 선택한 것을 변경하지 않는다', () => {
    const client = editor(record(['left', 'left']));
    client._recEdit.view.selected = new Set([0]);
    client._recEditPushUndo();
    client._recEdit.view.selected = new Set([1]);
    client._recEdit.timelineHistory = () => {};
    client.recEditUndo();
    assert.deepStrictEqual([...client._recEdit.view.selected], [1]);
});

// ── 실제 화면에서 끌기 ─────────────────────────────────────────────

test('조금씩 끌어도 한 번에 끈 것과 같은 경로가 된다', () => {
    const path11 = () => Array.from({ length: 11 }, (_, i) => [i * 10, 0]);
    const drag = steps => {
        const move = editor(record(Array(11).fill('move'), { coords: path11() }));
        for (let s = 1; s <= steps; s += 1) move._recEditMovePoint(0, 0, 100 * s / steps, s === steps);
        const press = editor(record(['drag', 'drag_end'], { coords: [[0, 0], [100, 0]], paths: [path11(), null] }));
        for (let s = 1; s <= steps; s += 1) press._recEditMovePoint(1, 100, 100 * s / steps, s === steps);
        assert.strictEqual(move._recEdit.undo.length, 1);
        return plain([move._editingAction.action.coords, press._editingAction.action.paths[0], press._recEdit.undo[0].paths[0]]);
    };
    assert.deepStrictEqual(drag(100), drag(1));
    assert.deepStrictEqual(drag(100)[2], path11(), '되돌리면 끌기 전 경로다');
});

test('경로 전체를 조금씩 끌어도 처음 위치에서 잰 만큼만 이동한다', () => {
    const client = editor(record(Array(3).fill('move'), { coords: [[0, 0], [5, 5], [10, 10]] }));
    client._recEdit.virtual = new Map([[3, { index: 3, x: 5, y: 5, first: 0 }]]);
    for (const x of [5.4, 5.8, 6.2, 25]) client._recEditMovePoint(3, x, 5, x === 25);
    assert.deepStrictEqual(plain(client._editingAction.action.coords), [[20, 0], [25, 5], [30, 10]]);
});

test('스크롤 표시를 끌다 옆 스크롤을 지나도 그것은 따라오지 않는다', () => {
    const client = editor(record(['scroll_down', 'move', 'scroll_down', 'scroll_down'], { coords: [[100, 100], [300, 100], [310, 100], [310, 100]], intervals: Array(4).fill(0.05) }));
    const before = client._recEdit.view.groups.find(g => g.indices.includes(0)).indices.slice();
    for (let x = 110; x <= 600; x += 10) client._recEditMovePoint(0, x, 100, x === 600);
    const coords = plain(client._editingAction.action.coords);
    [2, 3].filter(i => !before.includes(i)).forEach(i => assert.deepStrictEqual(coords[i], [310, 100]));
    assert.deepStrictEqual(coords[0], [600, 100]);
});

test('실제 화면 확인 중에 선택한 표시를 누르면 선택이 그대로이고, 끊긴 끌기는 목록에 맞춘다', () => {
    const client = editor(record(['left', 'left', 'left']));
    const { view } = client._recEdit;
    view.selected = new Set([0, 1, 2]);
    client._recScreenCheck = { id: 1 };
    client.focusEditPoint(1);
    assert.deepStrictEqual([...view.selected], [0, 1, 2]);
    client._recEditMovePoint(1, 55, 66, false);
    client.focusEditPoint(2);
    assert.deepStrictEqual([view.events[1].x, client._recEdit.dragUndo], [55, null]);
    client._recEditMovePoint(2, 77, 88, true);
    assert.strictEqual(client._recEdit.undo.length, 2, '새 끌기는 따로 되돌린다');
    client._recEditMovePoint(0, 1, 2, false);
    client.endRecScreenCheck(true);
    assert.strictEqual(view.events[0].x, 1, 'ESC로 끝나도 목록이 이동한 위치를 보인다');
    client.focusEditPoint(0);
    assert.deepStrictEqual([...view.selected], [0], '확인 중이 아니면 누른 것을 선택한다');
});

// ── 지운 자리 ──────────────────────────────────────────────────────

test('삭제한 위치에 추가한 이벤트는 삭제한 시각에 나가고 뒤 입력은 밀리지 않는다', () => {
    for (const playback_speed of [1, 2, 0.5]) {
        for (const unit of ['s', 'ms']) {
            const client = editor(record(['left', 'move', 'left', 'key_tap', 'right'], {
                playback_speed, keys: ['', '', '', 'a', ''], interval_units: Array(5).fill(unit), intervals: [1, 0.5, 2, 1, 1].map(n => (unit === 'ms' ? n * 1000 : n)),
            }));
            const before = times(client);
            client._recEdit.view.selected = new Set([1, 2]);
            client.recEditDelete();
            assert.deepStrictEqual(times(client), before.filter((_, i) => i !== 1 && i !== 2));
            client._recEditHoleAct('hole-add', 1);
            assert.deepStrictEqual(times(client), before.filter((_, i) => i !== 1), `배속 ${playback_speed}, ${unit}`);
            assert.strictEqual(client._recEditActiveHoleCount(), 0);
            client.recEditUndo(); client.recEditUndo();
            assert.deepStrictEqual(times(client), before);
        }
    }
});

test('이어서 삭제한 위치도 처음 삭제한 시각을 기억한다', () => {
    const client = editor(record(['left', 'left', 'left', 'left'], { intervals: [1, 2, 3, 1] }));
    const before = times(client);
    for (const n of [2, 1]) { client._recEdit.view.selected = new Set([n]); client.recEditDelete(); }
    client._recEditHoleAct('hole-add', 1);
    assert.deepStrictEqual(times(client), [before[0], before[1], before[3]]);
});

test('맨 앞 위치와 변수로 적힌 대기는 예전처럼 기본 대기로 추가한다', () => {
    const client = editor(record(['left', 'left', 'left']));
    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    client._recEditHoleAct('hole-add', 0);
    assert.deepStrictEqual([client._editingAction.action.intervals[0], client._editingAction.action.durations[0]], [1, 100]);
});

test('저장할 때 확인하는 글은 지금 보는 편집 화면을 가리킨다', async () => {
    const client = editor(record(['left', 'left', 'left']));
    client._recEdit.holes = [null, { click: 1 }];
    client.answer = false;
    await client.saveActionEdit();
    client._recEdit.timelineHistory = () => {};
    await client.saveActionEdit();
    assert.match(client.asked[0].message, /목록의 ⚠ 줄에서 대신할/);
    assert.match(client.asked[1].message, /노란 위치.*‘목록 편집’/);
});

test('단축키 묶음 안의 삭제한 위치는 모두 ⚠ 줄로 보인다', () => {
    const buttons = ['key_down', 'key_down', 'key_up', 'left', 'key_down', 'key_up', 'left', 'key_down', 'key_up', 'key_up', 'left'];
    const client = editor(record(buttons, { keys: ['ctrl', 'a', 'a', '', 'c', 'c', '', 'v', 'v', 'ctrl', ''] }));
    const { view } = client._recEdit;
    view.selected = new Set([3, 6]);
    client.recEditDelete();
    const holes = R.buildRows(view.events, view.groups, { holes: view.holes }).filter(r => r.type === 'hole').map(r => r.at);
    assert.deepStrictEqual(holes, [3, 5]);
    assert.strictEqual(client._recEditActiveHoleCount(), 2);
});

// ── 한/영 ──────────────────────────────────────────────────────────

test('한/영이 든 앞부분을 삭제하고 저장하면 남은 첫 키의 한/영 상태를 뒤집는다', async () => {
    const saved = async (keys, drop, { buttons = keys.map(() => 'key_tap'), ime_hangul = false, then = () => {} } = {}) => {
        const client = editor(record(buttons, { keys, ime_hangul }));
        client._recEdit.view.selected = new Set(drop);
        client.recEditDelete();
        then(client);
        assert.strictEqual(await client.saveActionEdit(), true);
        return client.posts.find(p => p.route === 'action/edit').body.ime_hangul;
    };
    const keys = ['a', 'b', 'right alt', 'g', 'k'];
    assert.strictEqual(await saved(keys, [0, 1, 2]), true);
    assert.strictEqual(await saved(keys, [0, 1, 2], { ime_hangul: true }), false);
    assert.strictEqual(await saved(keys, [0, 1]), undefined, '한/영이 남아 있으면 그대로다');
    assert.strictEqual(await saved(keys, [2]), undefined, '가운데서 한/영만 제외한 것은 그대로다');
    assert.strictEqual(await saved(['hangul', 'a', '한/영', 'g'], [0, 1, 2]), undefined, '두 번 변경하면 처음과 같다');
    assert.strictEqual(await saved(keys, [0, 1, 2], { ime_hangul: null }), undefined, '상태를 모르는 옛 녹화');
    // 꾹 누르면 key_down이 여러 번 온다 - 한 번으로 센다.
    assert.strictEqual(await saved(['hangul', 'hangul', 'hangul', 'g'], [0, 1, 2], { buttons: ['key_down', 'key_down', 'key_up', 'key_tap'] }), true);
    // 대신 새 한/영을 맨 앞에 넣었으면 녹화 때 상태에서 시작해야 한다.
    assert.strictEqual(await saved(keys, [0, 1, 2], { then: client => {
        client.recEditAdd(-1);
        client._editingAction.action.buttons[0] = 'key_tap'; client._editingAction.action.keys[0] = 'right alt';
    } }), undefined);
    const names = /HANGUL_KEY_NAMES = frozenset\(\{(.*?)\}\)/.exec(fs.readFileSync(path.join(ROOT, 'window_utils.py'), 'utf8'))[1].match(/"([^"]+)"/g).map(s => s.slice(1, -1));
    for (const name of names) assert.strictEqual(R.hangulFlipped({ buttons: ['key_tap', 'key_tap'], keys: [name, 'g'] }, [1], ['key_tap']), true, name);
});

// ── 저장 ───────────────────────────────────────────────────────────

const refused = () => ({ status: 'error', reason: 'record_edit_changed', message: '변경됨' });

test('다른 것이 변경돼 거절되면 새 지문으로 한 번만 다시 저장한다', async () => {
    const client = editor(record(['left', 'left']));
    client.appState = { ...client.appState, macro_fingerprint: 'f2', cycles: [{ name: '새 이름' }] };
    client.replies = [refused()];
    assert.strictEqual(await client.saveActionEdit(), true);
    assert.deepStrictEqual(client.posts.map(p => p.body.record_edit_context.macro_fingerprint), ['f1', 'f2']);

    const twice = editor(record(['left', 'left']));
    twice.reportRequestFailure = async res => { twice.notes.push(res.message); };
    twice.replies = [refused(), refused(), refused()];
    assert.strictEqual(await twice.saveActionEdit(), false);
    assert.deepStrictEqual([twice.posts.length, twice.notes], [2, ['변경됨']]);
});

test('이 녹화·조건·매크로가 달라졌으면 덮어쓰지 않고 그대로 거절한다', async () => {
    const cases = {
        녹화: state => { state.actions.a1.coords[0] = [9, 9]; },
        조건: state => { state.conditions.unshift({ name: '앞에 끼움' }); },
        '다른 매크로': state => { state.opened_seq = 2; },
        삭제됨: state => { delete state.actions.a1; },
    };
    for (const [name, change] of Object.entries(cases)) {
        const client = editor(record(['left', 'left']));
        client.reportRequestFailure = async res => { client.notes.push(res.message); };
        client.appState = plain({ ...client.appState, macro_fingerprint: 'f2' });
        change(client.appState);
        client.replies = [refused()];
        assert.strictEqual(await client.saveActionEdit(), false, name);
        assert.deepStrictEqual([client.posts.length, client.notes], [1, ['변경됨']], name);
        assert(client._editingAction, '수정한 것은 창에 남는다');
    }
    const gone = editor(record(['left']));
    gone.reportRequestFailure = async () => {};
    gone.get = async () => undefined;
    gone.replies = [refused()];
    assert.strictEqual(await gone.saveActionEdit(), false);
});

test('저장 답을 기다리는 동안 창을 잠그고, 실패를 알릴 때는 풀려 있다', async () => {
    const client = editor(record(['left']));
    const content = { inert: false, contains: () => false };
    const seen = [];
    fields['action-edit-modal'] = { querySelector: () => content };
    {
        client.post = async () => { seen.push(['전송', content.inert, client._editingAction.locked]); return { status: 'error', message: 'x' }; };
        client.reportRequestFailure = async () => { seen.push(['알림', content.inert, client._editingAction.locked]); };
        await client.saveActionEdit();
        assert.deepStrictEqual(seen, [['전송', true, true], ['알림', false, false]]);
        client.post = async () => { throw new Error('끊김'); };
        await assert.rejects(client.saveActionEdit());
        assert.deepStrictEqual([content.inert, client._editingAction.locked, client._editingAction.savePending], [false, false, false]);
    }
});

// ── 매크로가 바뀔 때 ───────────────────────────────────────────────

test('최소화한 수정한 편집이 있으면 되돌리기·복구·스크립트 적용 전에 확인한다', async () => {
    const setup = ({ dirty = true, answer = false, scopes } = {}) => {
        const client = editor(record(['left']), { undo_scopes: scopes });
        context.RecordTimeline = { minimized: () => true, dirty: () => dirty };
        client.confirmDialog = async (message, opts) => {
            client.asked.push(opts.title);
            return opts.title === '녹화 편집 중' ? answer : true;
        };
        client.scriptBaseFingerprint = 'f1';
        client.renderScriptValidation = client.refreshRecentFiles = client.exportScript = client.reportRequestFailure = () => {};
        Object.assign(fields, { 'script-editor': { value: 'x' }, 'script-error-box': { style: {} }, 'script-filename': { value: 'a.ams' }, 'autosave-recover-modal': { style: {} } });
        return client;
    };
    const ways = {
        undo: c => c._undoOrRedo('undo', 'action'), redo: c => c._undoOrRedo('redo', 'action'), recipe: c => c.applyFailureRecipe('r'),
        script: c => c.importScript(), file: c => c.loadScriptFromFile(), autosave: c => c.confirmAutosaveRecover(),
    };
    const done = { recipe: 'applied', script: 'imported', file: 'imported', autosave: 'recovered' };
    try {
        for (const [name, run] of Object.entries(ways)) {
            let client = setup();
            await run(client);
            assert.deepStrictEqual([client.asked.at(-1), client.posts, !!client._editingAction], ['녹화 편집 중', [], true], name);
            client = setup({ answer: true });
            client.replies = [{ status: done[name] || 'undone' }];
            await run(client);
            assert.strictEqual(client.posts.length, 1, name);
            // 되돌리기는 다시 실행으로 돌아올 수 있어 편집을 남긴다.
            assert.strictEqual(!!client._editingAction, !done[name], name);
            client = setup({ dirty: false });
            await run(client);
            assert(!client.asked.includes('녹화 편집 중') && client.posts.length === 1, `${name}: 수정한 것이 없으면 확인하지 않는다`);
        }
        for (const scope of [{ can_undo: true, undo_opens: false }, { can_undo: false }]) {
            const client = setup({ scopes: { action: scope } });
            await client._undoOrRedo('undo', 'action');
            assert.deepStrictEqual([client.asked, client.posts.length], [[], 1], '매크로가 변경되지 않는 실행 취소는 확인하지 않는다');
        }
    } finally { delete context.RecordTimeline; }
});

// ── 사용처 ─────────────────────────────────────────────────────────

test('트리거가 부르는 액션도 사용하는 것으로 세고, 장면 칸의 사용처와 수가 같다', () => {
    const client = bare();
    const task = id => ({ target_type: 'action', target_id: id });
    const on = { after_trigger: 'sequence' };
    const state = {
        cycles: [{ name: 'A', actions: [
            { action_id: 'a1' }, 'a2', { action_id: 'a1' },
            { type: 'trigger', ...on, sequence_tasks: [task('a1'), task('a1'), { target_type: 'cycle', target_id: 0 }], nd_sequence_tasks: [task('a3')] },
            { type: 'trigger', not_detected_action: 'sequence', nd_sequence_tasks: [task('a3')] },
            { type: 'trigger', after_trigger: 'resume', sequence_tasks: [task('a5')], nd_sequence_tasks: [task('a5')] },
            { type: 'trigger', target_type: 'none', action_id: 'a5' }, { type: 'trigger_end' },
        ] }, { name: 'B', actions: [{ action_id: 'a1' }, { type: 'trigger', target_type: 'action', action_id: 'a1', ...on, sequence_tasks: [task('a1')] }] }],
        global_sequence: [{ type: 'cycle', cycle_index: 0 }, { type: 'trigger', target_type: 'action', action_id: 'a4' }, { type: 'trigger', is_background: true, ...on, sequence_tasks: [task('a1')] }],
        global_monitors: [{ target_type: 'action', action_id: 'a4' }, { after_trigger: 'resume', sequence_tasks: [task('a5')] }],
    };
    const tools = read('record_scene_tools.js');
    const start = tools.indexOf('function uses(){');
    const scene = id => vm.runInNewContext(`(${tools.slice(start, tools.indexOf('\n    }\n', start) + 6)})`,
        { edit: { actionId: id }, tr: x => x, app: { appState: state, stepDisplayNumbers: list => list.map((_, i) => i + 1) } })();
    const mine = id => plain(client.countActionUsage(state, id));
    for (const id of ['a1', 'a2', 'a3', 'a4', 'a5']) {
        const found = scene(id);
        assert.strictEqual(mine(id).reduce((n, u) => n + u.count, 0), found.length, id);
        for (const use of client.actionUsageMap(state).get(id) || []) {
            assert.strictEqual(use.count, found.filter(f => (f.cycle ?? null) === use.cycleIdx).length, `${id} ${use.name}`);
        }
    }
    assert.deepStrictEqual(['a1', 'a2', 'a3', 'a4', 'a5'].map(mine), [
        [{ name: 'A', count: 3 }, { name: 'B', count: 2 }, { name: '전체 실행 트리거', count: 1 }],
        [{ name: 'A', count: 1 }], [{ name: 'A', count: 2 }], [{ name: '전체 실행 트리거', count: 2 }], [],
    ]);
});

test('분리한 뒤 확인하는 창은 간단 모드에서 못 수정하게 되는 것을 미리 말한다', async () => {
    for (const [shown, compatible, says] of [[true, true, true], [false, true, false], [true, false, false]]) {
        const client = editor(record(['left', 'left']), { cycles: [{ actions: [{ action_id: 'a1' }] }], simple_mode: { compatible } });
        client.appSettings = { show_simple_mode: shown };
        client._recEditStepRef = () => ({ cycleIndex: 0, stepIndex: 0 });
        client._recSplitRefusal = () => '';
        client.replies = [{ status: 'updated' }, { status: 'split', head_name: '앞', tail_name: '뒤' }];
        client._openCommonModal = async opts => { client.asked.push(opts); return null; };
        await client.recEditSplitAt(1);
        assert.strictEqual(client.asked.at(-1).message.includes('간단 모드'), says);
    }
});

// ── 블록 모드 ──────────────────────────────────────────────────────

const blocks = read('blocks.js');
const cut = (from, to) => { const at = blocks.indexOf(from); assert(at >= 0, from); return blocks.slice(at, blocks.indexOf(to, at) + to.length); };

function blockSync(api) {
    const box = vm.createContext({ window: { api }, console: { error() {} }, setTimeout, clearTimeout, Set, Map, Array });
    vm.runInContext(`
        const t = x => x, formatLabel = (s, v) => s.replace('{0}', v);
        let syncing = false, syncTimer = null, suppressSync = false, refreshPending = false, lastRenderedFingerprint = null;
        const blockCycleMap = new Map(), lockedCycleMap = new Map(), blockActionMap = new Map();
        let edits = [];
        const workspace = { getTopBlocks: () => [], getBlockById: () => null };
        const relevantStateFingerprint = () => 'f', renderFromState = () => {}, syncCycleBlock = async () => {};
        const syncSequenceBlock = async () => { for (const e of edits) await syncPost('action/edit', e); };
        let syncScheduled = false;
        ${cut('let syncRun = null;', '\n')}${cut('let syncRejected = null;', '\n')}${cut('let lastRejected = null;', '\n')}
        ${cut('function scheduleSync()', '\n    }\n')}
        ${cut('async function syncPost(', '\n    }\n')}
        ${cut('function startSync()', '\n    }\n')}
        ${cut('async function flush()', '\n    }\n')}
        ${cut('async function runSync()', '\n    }\n')}
        this.box = { flush, startSync, scheduleSync, set: list => { edits = list; } };
    `, box);
    return box.box;
}

test('블록 저장이 거절되면 한 번만 알리고, 수정되면 다음 거절을 다시 알린다', async () => {
    const toasts = [];
    const api = { appState: {}, getAppState: async () => {}, showToast: m => toasts.push(m),
        post: async (route, body) => (body.bad ? { status: 'error', message: body.bad, _errorNotified: body.told } : { status: 'updated' }) };
    const sync = blockSync(api);
    sync.set([{ bad: '키를 선택하세요' }, { bad: '다른 이유' }]);
    await sync.startSync(); await sync.startSync();
    assert.deepStrictEqual(toasts, ['저장하지 못한 블록이 있습니다. 키를 선택하세요'], '같은 거절이 연달아 표시되지 않는다');
    sync.set([{}]); await sync.startSync();
    sync.set([{ bad: '키를 선택하세요' }]); await sync.startSync();
    assert.strictEqual(toasts.length, 2);
    sync.set([{ bad: '실행 중', told: true }]); await sync.startSync();
    assert.strictEqual(toasts.length, 2, 'post가 이미 알린 것은 다시 알리지 않는다');
});

test('고급 편집을 열기 전에 밀린 블록 저장을 종료한다', async () => {
    const posts = [];
    let release;
    const api = { appState: {}, getAppState: async () => {}, showToast() {},
        post: async (route, body) => { posts.push(body.n); if (body.n === 1) await new Promise(r => { release = r; }); return { status: 'updated' }; } };
    const sync = blockSync(api);
    await sync.flush();
    assert.deepStrictEqual(posts, [], '밀린 것이 없으면 아무것도 하지 않는다');
    sync.set([{ n: 1 }]);
    sync.startSync();
    await new Promise(r => setTimeout(r, 0));
    sync.set([{ n: 2 }]);
    sync.scheduleSync();                      // 저장이 오가는 동안 또 고쳤다
    let flushed = false;
    const waiting = sync.flush().then(() => { flushed = true; });
    await new Promise(r => setTimeout(r, 0));
    assert.strictEqual(flushed, false);
    release();
    await waiting;
    assert.deepStrictEqual(posts, [1, 2]);

    const client = editor(record(['left']));
    client._editingAction = null;
    client.appState.action_order = ['a1'];
    const order = [];
    context.window.OrnelBlocks = { flush: async () => { order.push('flush'); client.appState = { ...client.appState, actions: { a0: {}, a1: { type: 'notify' } }, action_order: ['a0', 'a1'] }; }, stopCoordOverlay() {} };
    client.openNotifyModal = async aid => { order.push(aid); };
    client._attachUsageNote = () => {};
    try { await client.openEditActionModal(0, true); } finally { delete context.window.OrnelBlocks; }
    assert.deepStrictEqual(order, ['flush', 'a1'], '저장하며 순서가 변경돼도 선택한 액션을 연다');
});

test('블록 모드 분할도 빠진 설정을 알리고, 최소화 중에는 좌표 표시를 켜지 않는다', async () => {
    const notes = [];
    const client = bare();
    Object.assign(client, { appState: { cycles: [{ actions: [{ action_id: 'a' }] }] }, _recSplitBlockedByDraft: () => false, getAppState: async () => {},
        notify: async m => { notes.push(m); }, post: async () => ({ status: 'split', dropped: ['3번 반복'], carried: ['메모'] }) });
    const window = { api: client, RecordTimeline: { minimized: () => true, nudge: m => notes.push(m) } };
    await vm.runInNewContext(`const t = x => x, renderFromState = () => {}; (${cut('async function splitRecordingFromBlockMode(', '\n    }\n')})(0, 0)`, { window });
    assert.match(notes[0], /3번 반복은\(는\).*메모은\(는\) 그대로/);
    await vm.runInNewContext(`const readActionBlockSpec = () => ({}); (${cut('async function startCoordOverlay(', '\n    }\n')})({})`, { window });
    assert.strictEqual(notes[1], '녹화 편집을 먼저 저장하거나 닫아 주세요.');
});
