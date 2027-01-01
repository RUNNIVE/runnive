// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 녹화 편집의 '지운 자리'(2026-12-15).
//
// 클릭·키·스크롤·드래그를 지웠는데 뒤에 동작이 남으면, 재생 때 화면이 녹화 때와 달라 뒤 동작이 엉뚱한 곳을
// 누를 수 있다. 그 자리를 목록에 ⚠ 줄로 남기고, 이벤트 넣기 / 나누기(사이에 기다리기·AI 판단) / 괜찮음을 고르게 한다.
// 남은 채로 저장하면 한 번 묻는다. 녹화 검토 창에서 빼고 저장할 때도 같은 자리를 센다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const R = require('../frontend/record_review.js');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');
const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, JSON,
    window: { RecordReview: R }, esc: R.escHtml,
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;
const fields = { 'edit-input-mode': { value: '' }, 'edit-playback-speed': { value: '1' } };
context.document = { getElementById: id => fields[id] || null, querySelector: () => null, querySelectorAll: () => [] };
const same = (a, b, msg) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b), msg);   // vm 안 객체는 다른 realm이다

// 클릭 → 이동 → 이동 → 클릭 → 키
function recording() {
    return {
        type: 'record',
        coords: [[10, 10], [20, 20], [30, 30], [40, 40], [0, 0]],
        buttons: ['left', 'move', 'move', 'left', 'key_tap'],
        intervals: [0.4, 0.2, 0.2, 1.0, 0.5],
        interval_units: ['s', 's', 's', 's', 's'],
        durations: [100, 0, 0, 100, 50],
        keys: ['', '', '', '', 'a'],
        paths: [null, null, null, null, null],
    };
}

function editor(action, { cycles = null } = {}) {
    const client = Object.create(ApiClient.prototype);
    client.posts = [];
    client.post = async (route, body) => { client.posts.push({ route, body }); return { status: 'ok' }; };
    client._editingAction = { actionId: 'a1', action };
    client.appState = { cycles: cycles || [{ actions: [{ action_id: 'a1' }] }] };
    let shown = null;
    client._recEdit = {
        undo: [], baseline: null,
        view: {
            selected: new Set(), anchor: null, groups: [], renderToolbar() {},
            setEvents(events, opts = {}) { shown = opts.holes || new Map(); },
            selectIndices(indices) { this.selected = new Set(indices); },
        },
    };
    client.shownHoles = () => shown;
    client._recEdit.baseline = client._recEditSignature();
    return client;
}

test('삭제한 클릭·키는 다음에 남은 이벤트 앞 위치로 남고, 이동만 삭제한 것과 맨 끝은 남지 않는다', () => {
    const events = R.eventsFromAction(recording());
    // 첫 클릭을 지우면 남은 첫 이벤트(이동) 앞에 클릭 1개
    let holes = R.holesAfterDelete(events, new Set([0]));
    assert.deepStrictEqual(holes, [{ click: 1 }, null, null, null]);
    // 이동만 지우면 자리가 없다
    assert.deepStrictEqual(R.holesAfterDelete(events, new Set([1, 2])), [null, null, null]);
    // 맨 끝의 키를 지우면 뒤에 기대는 동작이 없다
    assert.deepStrictEqual(R.holesAfterDelete(events, new Set([4])), [null, null, null, null]);
    // 이어서 지우면 앞서 남은 자리와 합친다
    const left = events.filter(ev => ev.i !== 0).map((ev, p) => ({ ...ev, i: p }));
    holes = R.holesAfterDelete(left, new Set([0, 1, 2]), holes);
    assert.deepStrictEqual(holes, [{ click: 2 }]);
    assert.strictEqual(R.holeText({ click: 2, key: 1 }), '클릭 2개 · 키 입력 1개');
});

test('다시 추가할 때는 삭제한 때다 - 뒤를 당겨 삭제했으면 줄어든 대기를 기준으로 센다', () => {
    const events = R.eventsFromAction({ buttons: ['left', 'right', 'left', 'middle'], coords: [[1, 1], [2, 2], [3, 3], [4, 4]],
        intervals: [1, 10, 4, 1], durations: [0, 0, 0, 0] }, { speed: 1 });
    const at = (drop, pull) => R.holesAfterDelete(events, new Set(drop), [], { pull }).find(Boolean).at;
    assert.ok(Math.abs(at([1], false) - 1 / 11) < 0.01);        // 1초 뒤였고 이제 11초를 기다린다
    assert.strictEqual(at([1], true), 1);                        // 10초가 없어져 1초만 남았다 - 그 끝이 지운 때다
    assert.strictEqual(at([1, 2], true), 1);
});

test('뒤에 이동만 남은 위치는 경고하지 않는다', () => {
    const events = R.eventsFromAction({ type: 'record', coords: [[0, 0], [1, 1]], buttons: ['move', 'move'] });
    assert.strictEqual(R.activeHoles(events, [null, { click: 1 }]).size, 0);
    const withClick = R.eventsFromAction(recording());
    assert.deepStrictEqual([...R.activeHoles(withClick, [null, { key: 1 }]).keys()], [1]);
});

test('목록은 삭제한 위치 앞에 ⚠ 줄을 추가하고, 그 위치를 사이에 둔 이동을 한 묶음으로 연결하지 않는다', () => {
    const events = R.eventsFromAction({ type: 'record', coords: [[0, 0], [1, 1], [2, 2]], buttons: ['move', 'move', 'left'] });
    const holes = new Map([[1, { click: 1 }]]);
    const groups = R.groupEvents(events, { breakBefore: new Set(holes.keys()) });
    assert.deepStrictEqual(groups.map(g => g.indices), [[0], [1], [2]]);
    const rows = R.buildRows(events, groups, { holes });
    assert.deepStrictEqual(rows.map(r => r.type), ['group', 'hole', 'group', 'group']);
    assert.strictEqual(rows[1].at, 1);
    const raw = R.buildRows(events, groups, { view: 'raw', holes });
    assert.deepStrictEqual(raw.map(r => r.type), ['event', 'hole', 'event', 'event']);
    // 고를 수 있는 줄에는 들어가지 않는다
    const picked = R.applySelection({ selected: new Set() }, rows, 1);
    assert.deepStrictEqual([...picked.selected], [1]);
});

test('편집기: 삭제하면 위치가 보이고, 되돌리기·괜찮음·이벤트 추가로 사라진다', () => {
    const action = recording();
    const client = editor(action);
    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    client._recEditRefresh();
    assert.deepStrictEqual([...client.shownHoles().entries()], [[0, { click: 1 }]]);
    assert.strictEqual(client._recEditActiveHoleCount(), 1);

    client.recEditUndo();
    client._recEditRefresh();
    assert.strictEqual(client.shownHoles().size, 0, '되돌리면 위치도 돌아가야 합니다');

    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    client._recEditHoleAct('hole-ok', 0);
    assert.strictEqual(client._recEditActiveHoleCount(), 0);
    client.recEditUndo();
    assert.strictEqual(client._recEditActiveHoleCount(), 1, '괜찮음도 되돌릴 수 있다');

    const before = action.coords.length;
    client._recEditHoleAct('hole-add', 0);
    assert.strictEqual(action.coords.length, before + 1);
    assert.strictEqual(JSON.stringify(action.coords[0]), '[20,20]', '추가한 이벤트는 위치 뒤 이벤트 위치에서 시작한다');
    assert.strictEqual(client._recEditActiveHoleCount(), 0, '메운 위치는 경고하지 않는다');
});

test('편집기: 중간 위치를 삭제하면 뒤 위치 번호가 맞게 밀린다', () => {
    const action = recording();
    const client = editor(action);
    client._recEdit.view.selected = new Set([3]);           // 두 번째 클릭 → 키 앞 자리
    client.recEditDelete();
    client._recEditRefresh();
    assert.deepStrictEqual([...client.shownHoles().keys()], [3]);
    client._recEdit.view.selected = new Set([0]);           // 첫 클릭 → 맨 앞 자리, 뒤 자리는 2로
    client.recEditDelete();
    client._recEditRefresh();
    assert.deepStrictEqual([...client.shownHoles().keys()], [0, 2]);
    client.recEditAdd(0);                                   // 0 뒤에 넣으면 뒤 자리는 3으로
    client._recEditRefresh();
    assert.deepStrictEqual([...client.shownHoles().keys()], [0, 3]);
});

test('편집기: 위치가 남은 채 저장하면 확인하고, 돌아가기면 저장하지 않는다', async () => {
    const action = recording();
    const client = editor(action);
    client.closeActionEditModal = () => {};
    const asked = [];
    client.confirmDialog = async (message, opts) => { asked.push({ message, opts }); return false; };
    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    assert.strictEqual(await client.saveActionEdit(), false);
    assert.strictEqual(client.posts.length, 0);
    assert.strictEqual(asked.length, 1);
    assert(/삭제한 위치가 1곳/.test(asked[0].message));
    client.confirmDialog = async () => true;
    client.post = async (route, body) => { client.posts.push({ route, body }); return { status: 'updated' }; };
    assert.strictEqual(await client.saveActionEdit(), true);
    same(client.posts.map(p => p.route), ['action/edit']);
});

test('편집기: 분리는 이 녹화를 사용하는 스텝이 하나일 때만, 저장한 뒤 그 위치에서 가른다', async () => {
    const used = [{ actions: [{ action_id: 'x' }, { action_id: 'a1' }] }];
    same(editor(recording(), { cycles: used })._recEditStepRef(), { cycleIndex: 0, stepIndex: 1 });
    const twice = [{ actions: [{ action_id: 'a1' }] }, { actions: ['a1'] }];
    assert.strictEqual(editor(recording(), { cycles: twice })._recEditStepRef(), null);
    const opened = editor(recording(), { cycles: twice });
    opened._editingAction.stepRef = { cycleIndex: 1, stepIndex: 0 };
    same(opened._recEditStepRef(), { cycleIndex: 1, stepIndex: 0 }, '연 스텝이 있으면 그 스텝');

    const action = recording();
    const client = editor(action, { cycles: used });
    client.appState.opened_seq = 7;
    client.closeActionEditModal = () => {};
    client.getAppState = async () => {};
    const between = [];
    client._openCommonModal = async opts => { asked.push(opts.title + ':선택'); return 'agent'; };
    client.openTriggerBetweenSplit = (...args) => between.push(args);
    const asked = [];
    client.confirmDialog = async (message, opts) => { asked.push(opts.title); return true; };
    client.post = async (route, body) => {
        client.posts.push({ route, body });
        return route === 'action/edit' ? { status: 'updated' }
            : { status: 'split', head_name: '화면 녹화', tail_name: '화면 녹화 (뒤)' };
    };
    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    await client.recEditSplitAt(0);
    assert.strictEqual(client.posts.length, 0, '맨 앞 위치는 분리할 것이 없다');
    client.recEditUndo();
    client._recEdit.view.selected = new Set([3]);           // 두 번째 클릭 → 키 앞(3번) 자리
    client.recEditDelete();
    await client.recEditSplitAt(3);
    assert.deepStrictEqual(asked, ['녹화 분리', '녹화 분리:선택'], '분리는 삭제한 위치 저장 확인을 다시 확인하지 않는다');
    same(client.posts.map(p => p.route), ['action/edit', 'action/split_recording_at']);
    same(client.posts[1].body, { cycle_index: 0, step_index: 1, at: 3, action_id: 'a1', opened_seq: 7 });
    same(between, [[0, 2, 'agent']], 'AI 판단을 선택하면 두 녹화 사이(뒤 녹화 앞) 위치로 대기 창을 연다');
});

test('분리한 두 녹화 사이 위치로 조건 대기 추가 창을 열고, AI 판단이면 새 AI 판단 조건 창까지 연다', async () => {
    const client = editor(recording(), { cycles: [{ actions: [{ action_id: 'a1' }, { action_id: 'b' }, { action_id: 'c' }] }] });
    const spot = { value: '3', options: [{ value: '0' }, { value: '1' }, { value: '2' }, { value: '3' }] };
    fields['trigger-bind-action'] = spot;
    const opened = [], made = [];
    client._homeListAddTrigger = (ci, branch) => opened.push([ci, branch]);
    client.createConditionForTrigger = (prefix, type) => made.push([prefix, type]);
    client.openTriggerBetweenSplit(0, 1, 'agent');
    await new Promise(r => setTimeout(r, 5));
    same(opened, [[0, false]]);
    assert.strictEqual(spot.value, '1', '추가할 위치는 뒤 녹화 앞');
    same(made, [['trigger', 'agent']]);
    client.openTriggerBetweenSplit(0, 2);
    await new Promise(r => setTimeout(r, 5));
    assert.strictEqual(made.length, 1, '이미지·텍스트 대기는 조건 창을 따로 열지 않는다');
    delete fields['trigger-bind-action'];
});

test('녹화 검토: 제외한 클릭 뒤에 녹화가 이어지면 저장 전에 확인한다', async () => {
    const client = Object.create(ApiClient.prototype);
    const review = { id: 1, busy: false };
    client._recordReview = review;
    // 서버(/api/record/pending)가 주는 모양 그대로 - 번호는 i가 아니라 index다.
    const action = recording();
    client._recordEvents = action.coords.map(([x, y], index) => ({
        index, type: action.buttons[index], x, y, t: index * 0.5, duration_ms: action.durations[index], key: action.keys[index],
    }));
    client._recordDropped = new Set([0]);
    client.uiMode = 'advanced';
    let asked = 0;
    client.confirmDialog = async () => { asked += 1; return false; };
    let sent = 0;
    client._submitRecordReview = async () => { sent += 1; };
    await client.commitRecording();
    assert.strictEqual(asked, 1);
    assert.strictEqual(sent, 0, '돌아가기면 저장하지 않는다');
    client._recordDropped = new Set([1, 2]);                  // 이동만 뺐다
    await client.commitRecording();
    assert.strictEqual(asked, 1, '이동만 제외한 것은 확인하지 않는다');
    assert.strictEqual(sent, 1);
});

test('맨 앞 위치의 분리 버튼은 꺼져 있고 이유를 말한다', () => {
    const client = editor(recording());
    // 편집기를 여는 코드에서 넘기는 holeActions를 그대로 꺼내 쓴다
    const start = source.indexOf('holeActions: at => {');
    const body = source.slice(start, source.indexOf('onHoleAction:', start)).replace(/^holeActions: /, '').replace(/,\s*$/, '');
    const fn = vm.runInContext(`(function () { return ${body}; })`, context).call(client);
    assert(/data-act="hole-split" disabled/.test(fn(0)) && /맨 앞 위치/.test(fn(0)));
    assert(/data-act="hole-split" +title="녹화를 이 위치에서/.test(fn(2)), '가운데 위치는 분리할 수 있다');
});

test('⚠ 줄 버튼과 도움말이 연결돼 있다', () => {
    for (const act of ['hole-add', 'hole-split', 'hole-ok']) assert(source.includes(`data-act="${act}"`), act);
    const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
    assert(html.includes('삭제한 위치</b>가 표시됩니다'), '도움말의 녹화 수정에 삭제한 위치 설명이 있다');
    const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
    assert(/\.rec-hole \{/.test(css));
});
