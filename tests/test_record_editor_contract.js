// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 화면 녹화 편집기(frontend/main.js)의 약속.
//
// 1) 옛 파일은 대기시간 단위를 '초'로 적어 둔다. 단위 선택칸(ms/초/분)에 없는 값이면 브라우저가
//    첫 칸(ms)을 고르고, 열었다 저장만 해도 모든 대기가 1000분의 1이 되어 녹화가 순식간에 재생됐다.
// 2) 편집기에서 이벤트를 지워도 뒤 동작의 시각은 녹화 때와 같아야 한다 - 지운 만큼 앞당겨지면
//    페이지가 뜨길 기다리던 클릭이 허공을 친다.
// 3) 저장하지 않은 변경이 있으면 닫기 전에 묻고, ESC로 닫아도 실제 화면 위 표시를 거둔다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const RecordReview = require('../frontend/record_review.js');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');

const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, JSON,
    window: { RecordReview },
    esc: RecordReview.escHtml,
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;

function setDocument(elements) {
    context.document = {
        getElementById: id => (Object.prototype.hasOwnProperty.call(elements, id) ? elements[id] : null),
        querySelector: () => null,
        querySelectorAll: () => [],
    };
}

function makeClient() {
    const client = Object.create(ApiClient.prototype);
    client.baseUrl = '/api';
    client.posts = [];
    client.post = async (p, b) => { client.posts.push({ p, b }); return { status: 'ok' }; };
    return client;
}

function testMultiEditorKeepsLegacySecondsUnit() {
    const client = makeClient();
    const container = { innerHTML: '' };
    setDocument({ 'edit-type-specific': container });
    client._renderTypeSpecificUI({
        type: 'multi', coords: [[1, 2], [3, 4]], buttons: ['left', 'left'],
        intervals: [0.5, 2], interval_units: ['초', '밀리초'], keys: ['', ''],
    });
    const selects = container.innerHTML.match(/<select class="input-field edit-pt-unit"[\s\S]*?<\/select>/g) || [];
    assert.strictEqual(selects.length, 2);
    assert(/<option value="s" selected>/.test(selects[0]), "'초'로 저장된 대기시간이 '초' 칸으로 열려야 합니다");
    assert(/<option value="ms" selected>/.test(selects[1]), "'밀리초'는 ms 칸으로");
}

function recordAction() {
    // 클릭 → 이동 3개(각 0.2초 간격) → 클릭. 두 번째 클릭은 녹화 시작 1.1초 뒤.
    return {
        type: 'record',
        coords: [[10, 10], [20, 20], [30, 30], [40, 40], [50, 50]],
        buttons: ['left', 'move', 'move', 'move', 'left'],
        intervals: [0.4, 0.2, 0.2, 0.2, 1.0],
        interval_units: ['초', '초', '초', '초', '초'],
        durations: [100, 0, 0, 0, 100],
        keys: ['', '', '', '', ''],
        paths: [null, null, null, null, null],
    };
}

function editorClient(action) {
    const client = makeClient();
    setDocument({});
    client._editingAction = { actionId: 'a1', action };
    client._recEdit = {
        undo: [], baseline: null,
        view: {
            selected: new Set(), anchor: null, groups: [], setEvents() {}, renderToolbar() {},
            selectIndices(indices) { this.selected = new Set(indices); },
        },
    };
    client._recEdit.baseline = client._recEditSignature();
    return client;
}

test('test_legacy_edit_and_rehearsal_work_without_video', async () => {
    const action = recordAction();
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([1,2,3]);
    client.recEditDelete();
    client.recEditUndo();
    assert.strictEqual(action.coords.length,5);
    setDocument({'edit-input-mode':{value:'active'}});
    client.closeActionEditModal = () => {};
    const calls = [];
    client.post = async (path,body) => {
        calls.push(path);
        assert.strictEqual(body.coords.length,5);
        return {status:'updated'};
    };
    assert.strictEqual(await client.saveActionEdit(),true);
    client._archiveDryRunLog = () => {};
    client._hasRunInputs = () => false;
    client._postStart = async opts => {
        assert.strictEqual(opts.dry_run,true);
        assert.strictEqual(opts.step_mode,false);
        calls.push('dry');
        return {};
    };
    client.startEngine(true);
    assert.deepStrictEqual(calls,['action/edit','dry']);
});

function testDeletingEventsKeepsLaterTiming() {
    const action = recordAction();
    const before = RecordReview.eventsFromAction(action);
    const lastClickAt = before[4].t;
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([1, 2, 3]);
    client.recEditDelete();
    assert.deepStrictEqual(action.buttons, ['left', 'left']);
    const after = RecordReview.eventsFromAction(action);
    assert(Math.abs(after[1].t - lastClickAt) < 1e-6,
        `삭제한 이동의 시간이 사라져 두 번째 클릭이 ${lastClickAt}초 → ${after[1].t}초로 앞당겨졌습니다`);
    assert.deepStrictEqual(action.interval_units, ['초', '초'], '손대지 않은 단위는 그대로여야 합니다');
    assert(client._recEditDirty(), '삭제했는데 변경 없음으로 봅니다');
    client.recEditUndo();
    assert.strictEqual(action.coords.length, 5, '실행 취소로 삭제한 이벤트가 돌아와야 합니다');
    assert(!client._recEditDirty());
}

function testDeletingALegacyInputPreservesItsEffectiveWaitAndUndo() {
    for (const partial of [false, true]) {
        const action = {
            type: 'record', coords: [[10, 10], [20, 20], [30, 30]],
            durations: [null, null, 20], interval_units: ['초', '밀리초', '초'],
        };
        if (partial) action.intervals = [null];
        const original = JSON.stringify(action);
        const before = RecordReview.eventsFromAction(action);
        const client = editorClient(action);
        client._recEdit.view.selected = new Set([1]);
        client.recEditDelete();

        const after = RecordReview.eventsFromAction(action);
        assert.strictEqual(after.length, 2);
        assert(Math.abs(after[1].t - before[2].t) < 1e-6,
            `삭제 뒤 다음 입력이 ${before[2].t}초에서 ${after[1].t}초로 변경됐습니다`);
        assert.deepStrictEqual(action.interval_units, ['초', '초']);
        client.recEditUndo();
        assert.strictEqual(JSON.stringify(action), original);
        assert(!client._recEditDirty());
    }
}
async function testSavingALegacyRecordSendsTheTimingShownInTheEditor() {
    const action = {
        type: 'record', coords: [[1, 1], [2, 2], [3, 3]],
        interval_units: ['초', '밀리초', '초'], intervals: [null, false, '0'],
        durations: [null, -100, '0'],
    };
    const original = JSON.stringify(action);
    const client = editorClient(action);
    setDocument({ 'edit-input-mode': { value: '' }, 'edit-playback-speed': { value: '-2' } });
    client.closeActionEditModal = () => {};
    let sent;
    client.post = async (route, body) => {
        assert.strictEqual(route, 'action/edit');
        sent = JSON.parse(JSON.stringify(body));
        return { status: 'updated' };
    };
    await client.saveActionEdit();

    assert.deepStrictEqual(sent.intervals, [1, 1, 0]);
    assert.deepStrictEqual(sent.durations, [100, 100, 0]);
    assert.deepStrictEqual(sent.interval_units, ['초', '밀리초', '초']);
    assert.strictEqual(sent.playback_speed, 1);
    assert.strictEqual(JSON.stringify(action), original);
}

function testUndoingSpeedRestoresTheVisibleDefault() {
    const action = recordAction();
    const client = editorClient(action);
    const speed = { value: '2' };
    const estimate = { textContent: '' };
    setDocument({ 'edit-playback-speed': speed, 'rec-edit-estimate': estimate });

    client.onRecEditSpeed();
    assert.strictEqual(action.playback_speed, 2);
    assert.strictEqual(estimate.textContent, '재생에 약 1.1초');
    client.recEditUndo();

    assert.strictEqual(speed.value, '1');
    assert.strictEqual(estimate.textContent, '재생에 약 2.2초');
}

function testEstimateUsesTheDragLimitAndTheSelectedInputMode() {
    const action = {
        type: 'record', coords: [[1, 1], [2, 2], [2, 2]], buttons: ['drag', 'drag_end', 'key_tap'],
        durations: [30000, 0, 2000], keys: ['', '', 'a'],
        paths: [[[1, 1], [2, 2]], null, null],
        intervals: [200, 0, 1], interval_units: ['ms', 'ms', 's'],
        playback_speed: 2, input_mode: 'background',
    };
    const client = editorClient(action);
    const estimate = { textContent: '' };
    const mode = { value: '' };
    setDocument({ 'edit-playback-speed': { value: '2' }, 'rec-edit-estimate': estimate, 'edit-input-mode': mode });

    client._recEditEstimate();
    assert.strictEqual(estimate.textContent, '재생에 약 12초');

    mode.value = 'background';
    client._recEditEstimate();
    assert.strictEqual(estimate.textContent, '재생에 약 600ms');
}

function testEstimateHandlesShortAndOlderDragPaths() {
    const action = {
        type: 'record', coords: [[1, 1], [2, 2], [3, 3], [4, 4], [5, 5], [6, 6]],
        buttons: ['drag', 'drag_end', 'drag', 'drag_end', 'drag', 'drag_end'],
        durations: [10, 0, 800, 0, 600, 0],
        paths: [[[1, 1], [2, 2]], null, [[3, 3]], null, null, null],
        intervals: [0, 0, 0, 0, 0, 0],
    };
    const client = editorClient(action);
    const estimate = { textContent: '' };
    setDocument({ 'edit-playback-speed': { value: '2' }, 'rec-edit-estimate': estimate });

    client._recEditEstimate();
    assert.strictEqual(estimate.textContent, '재생에 약 350ms');
}

async function testDuplicateSaveIsSkippedUntilTheOutstandingSaveFinishes() {
    const client = editorClient(recordAction());
    setDocument({ 'edit-input-mode': { value: '' }, 'edit-playback-speed': { value: '1' } });
    client.closeActionEditModal = () => {};
    client.reportRequestFailure = async () => {};
    let complete;
    let calls = 0;
    client.post = () => {
        calls += 1;
        return calls === 1 ? new Promise(resolve => { complete = resolve; }) : Promise.resolve({ status: 'updated' });
    };

    const first = client.saveActionEdit();
    await client.saveActionEdit();
    assert.strictEqual(calls, 1);
    complete({ status: 'error' });
    await first;
    await client.saveActionEdit();
    assert.strictEqual(calls, 2);
}

function testInvalidSpeedEstimateUsesThePlaybackDefault() {
    const client = editorClient(recordAction());
    const estimate = { textContent: '' };
    setDocument({ 'edit-playback-speed': { value: 'Infinity' }, 'rec-edit-estimate': estimate });
    client._recEditEstimate();
    assert.strictEqual(estimate.textContent, '재생에 약 2.2초');
}

function testDeletingHalfADragRemovesThePair() {
    const action = {
        type: 'record', coords: [[1, 1], [2, 2], [3, 3], [4, 4]],
        buttons: ['left', 'drag', 'drag_end', 'left'], intervals: [0.1, 0, 0.3, 1],
        interval_units: ['s', 's', 's', 's'], durations: [100, 400, 0, 100], keys: ['', '', '', ''],
        paths: [null, [[2, 2], [3, 3]], null, null],
    };
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([2]);
    client.recEditDelete();
    assert.deepStrictEqual(action.buttons, ['left', 'left'], '드래그 끝만 삭제하면 시작이 짝 없이 남습니다');
}

async function testCloseAsksWhenDirty() {
    const action = recordAction();
    const client = editorClient(action);
    action.coords[0] = [99, 99];
    let asked = 0;
    let closed = 0;
    client.confirmDialog = async () => { asked += 1; return false; };
    client.closeActionEditModal = () => { closed += 1; };
    context._modalIsDirty = () => false;
    await client.requestCloseActionEditModal();
    assert.strictEqual(asked, 1);
    assert.strictEqual(closed, 0, '"취소"를 선택했는데 편집 창이 닫혔습니다');
}

function testEscapeCloseAlsoStopsTheScreenOverlay() {
    const guardStart = source.indexOf('async function closeModalWithGuard');
    const guard = source.slice(guardStart, source.indexOf('\n}', guardStart));
    assert(/modal\.id === 'action-edit-modal'\) api\.closeActionEditModal\(\)/.test(guard),
        'ESC로 액션 편집 창을 닫으면 창만 숨고 실제 화면 위 좌표 표시·마우스 훅이 남습니다');
    assert(/_recEditDirty\(\)/.test(guard), 'ESC로 닫을 때 녹화 편집 변경을 세지 않습니다');
}

function testWorkspaceMarkup() {
    // 녹화 검토 창: 목록·위치판·요약 칸이 있고, 편집 창의 닫기·취소는 확인을 거친다.
    for (const id of ['record-preview-list', 'record-preview-toolbar', 'record-preview-map', 'record-preview-counts']) {
        assert(html.includes(`id="${id}"`), `${id}가 없습니다`);
    }
    const editStart = html.indexOf('id="action-edit-modal"');
    const editEnd = html.indexOf('onclick="api.saveActionEdit()"', editStart);
    assert(editStart > 0 && editEnd > editStart, '편집 창이나 저장 버튼을 찾지 못했습니다');
    const editModal = html.slice(editStart, editEnd);
    assert(!editModal.includes('onclick="api.closeActionEditModal()"'),
        '편집 창의 닫기·취소가 저장 안 한 변경을 확인하지 않고 닫습니다');
    assert(html.indexOf('record_review.js') > 0 && html.indexOf('record_review.js') < html.indexOf('/static/main.js'),
        'record_review.js가 main.js보다 먼저 실려야 합니다');
}

function testDeletingTheFirstEventKeepsTheRestInStep() {
    // 맨 앞을 지우면 녹화가 그만큼 일찍 시작할 뿐, 남은 동작끼리의 간격은 그대로다.
    const action = recordAction();
    const before = RecordReview.eventsFromAction(action).map(e => e.t);
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([0, 1]);          // 첫 클릭과 이동 하나(연속)
    client.recEditDelete();
    const after = RecordReview.eventsFromAction(action).map(e => e.t);
    const shift = before[2] - after[0];
    after.forEach((t, k) => assert(Math.abs(t + shift - before[k + 2]) < 1e-6,
        `남은 동작의 간격이 변경됐습니다: ${JSON.stringify(before)} → ${JSON.stringify(after)}`));
}

function testDeletingOneHalfOfAKeyPairRemovesBoth() {
    const action = {
        type: 'record', coords: [[0, 0], [5, 5], [0, 0], [6, 6]],
        buttons: ['key_down', 'left', 'key_up', 'left'], keys: ['ctrl', '', 'ctrl', ''],
        intervals: [0.1, 0.1, 0.1, 1], interval_units: ['s', 's', 's', 's'],
        durations: [0, 50, 0, 50], paths: [null, null, null, null],
    };
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([2]);            // Ctrl 뗌만
    client.recEditDelete();
    assert.deepStrictEqual(action.buttons, ['left', 'left'], 'Ctrl 뗌만 삭제되어 재생에서 Ctrl이 눌린 채 남습니다');
}

function testScreenOverlayStartsHiddenForRecordings() {
    // 실제 화면 표시는 편집 창 위까지 그려진다 - 녹화 편집기에서는 꺼 둔 채로 연다.
    assert(/this\._hideMarkers = action\.type === 'record';/.test(source), '녹화 편집기가 실제 화면 표시를 켠 채로 엽니다');
    const client = makeClient();
    client._hideMarkers = false;
    const view = { events: RecordReview.eventsFromAction(recordAction()), selected: new Set([0]) };
    view.groups = RecordReview.groupEvents(view.events);
    client._recEdit = { view };
    const body = client._editorOverlayBody({ type: 'record', coords: [], buttons: [] });
    assert.strictEqual(JSON.stringify(body.shapes.map(s => s.index)), '[0]', '켜도 선택한 것만 그려야 합니다');
    client._hideMarkers = true;
    const hidden = client._editorOverlayBody({ type: 'record', coords: [], buttons: [] });
    assert.strictEqual(hidden.shapes.length, 0);
    assert.strictEqual(hidden.interactive.length, 0, '감춘 표시가 클릭을 가로챕니다');
}

function testPreviewButtonsSayWhatTheyDo() {
    assert(source.includes('>녹화에서 제외</button>') && source.includes('>녹화에 다시 포함</button>'));
    assert(fs.readFileSync(path.join(ROOT, 'frontend', 'record_review.js'), 'utf8').includes('>선택만 해제</button>'));
    assert(!/>선택 제외<\/button>/.test(source), '"선택 제외"는 선택을 푸는 것인지 녹화에서 제외하는 것인지 모호합니다');
}

async function testScreenCheckHidesEditorAndDrawsOnlySelection() {
    // "실제 화면에서 확인": 편집 창 위에 덧그리지 않고, 창을 내린 뒤 고른 것만 그린다.
    const client = makeClient();
    client._hideMarkers = true;
    const view = { events: RecordReview.eventsFromAction(recordAction()), selected: new Set([4]) };
    view.groups = RecordReview.groupEvents(view.events);
    client._recEdit = { view };
    client._editingAction = { actionId: 'a1', action: recordAction() };
    client.post = async (p, b) => {
        client.posts.push({ p, b });
        return { status: p === 'editor/update' ? 'updated' : 'checking' };
    };
    await client.startRecScreenCheck();
    const [update, check] = client.posts;
    assert.strictEqual(update.p, 'editor/update');
    assert.strictEqual(JSON.stringify(update.b.shapes.map(s => s.index)), '[4]', '선택한 것만 그려야 합니다');
    assert.strictEqual(check.p, 'editor/screen_check');
    assert.strictEqual(check.b.on, true);
    // 서버가 ESC로 끝냈다고 알리면: 표시를 거두고, 서버에 다시 "끄기"를 보내지 않는다.
    client.posts.length = 0;
    await client.endRecScreenCheck(true);
    assert.strictEqual(client.posts.length, 1);
    assert.strictEqual(client.posts[0].b.shapes.length, 0, '확인을 종료했는데 표시가 남습니다');
    assert.strictEqual(client._hideMarkers, true);
    // 아무것도 안 골랐으면 들어가지 않는다.
    client.posts.length = 0;
    view.selected = new Set();
    await client.startRecScreenCheck();
    assert.strictEqual(client.posts.length, 0);
    assert(/data\.command === 'editor_screen_check_ended'\) this\.handleEditorScreenCheckEnded\(data\)/.test(source));
    assert(/window\.addEventListener\('focus', \(\) => \{ if \(this\._recScreenCheck\) this\.endRecScreenCheck\(false\)/.test(source),
        'Ornel 창으로 돌아와도 확인 모드가 안 끝나면 표시가 다시 편집 창 위에 그려집니다');
}

function testDeleteAndExcludeAreExplained() {
    assert(source.includes('삭제는 이 액션에서 삭제합니다. 저장 전까지 실행 취소(Ctrl+Z)로 복구되고'));
    assert(html.includes('제외한 동작은 저장할 때 삭제됩니다'));
}

function pathClient() {
    // 굽은 이동 5점(원본 0~4) + 클릭 + 드래그(시작 6, 끝 7).
    const action = {
        type: 'record',
        coords: [[0, 0], [100, 0], [100, 100], [200, 100], [300, 100], [300, 100], [10, 10], [60, 10]],
        buttons: ['move', 'move', 'move', 'move', 'move', 'left', 'drag', 'drag_end'],
        intervals: [0.05, 0.05, 0.05, 0.05, 0.3, 0.5, 0, 0.4], interval_units: Array(8).fill('s'),
        durations: [0, 0, 0, 0, 0, 80, 300, 0], keys: Array(8).fill(''),
        paths: [null, null, null, null, null, null, [[10, 10], [30, 20], [60, 10]], null],
    };
    const client = editorClient(action);
    const view = client._recEdit.view;
    view.setEvents = function (ev) { this.events = ev; this.groups = RecordReview.groupEvents(ev); };
    view.renderMap = () => {};
    view.renderDetail = () => {};
    view.setEvents(RecordReview.eventsFromAction(action));
    client._recEditPushOverlay = () => {};
    return { client, action };
}

function testMovePathHandles() {
    let { client, action } = pathClient();
    const before = action.coords.slice(0, 5).map(p => [...p]);
    client._recEditMovePoint(0, 40, 80, true);                  // 시작 손잡이
    assert.strictEqual(JSON.stringify(action.coords[0]), JSON.stringify([40, 80]));
    assert.strictEqual(JSON.stringify(action.coords[4]), JSON.stringify(before[4]), '시작을 이동했는데 끝이 움직였습니다');
    assert(action.coords[2][0] > before[2][0] && action.coords[2][0] < 40 + before[2][0], '중간 점이 경로 모양대로 보정되지 않았습니다');
    assert.strictEqual(action.coords.length, 8, '원본 점 개수가 변경됐습니다');
    assert.strictEqual(client._recEdit.undo.length, 1);

    ({ client, action } = pathClient());
    client._recEditMovePoint(4, 350, 160, true);                // 끝 손잡이
    assert.strictEqual(JSON.stringify(action.coords[4]), JSON.stringify([350, 160]));
    assert.strictEqual(JSON.stringify(action.coords[0]), JSON.stringify([0, 0]), '끝을 이동했는데 시작이 움직였습니다');

    ({ client, action } = pathClient());
    client._recEdit.virtual = new Map([[8, { index: 8, first: 0, x: 150, y: 100 }]]);
    client._recEditMovePoint(8, 160, 95, true);                 // 가운데 "전체 이동" 손잡이
    assert.strictEqual(JSON.stringify(action.coords.slice(0, 5)), JSON.stringify([[10, -5], [110, -5], [110, 95], [210, 95], [310, 95]]));
    assert.strictEqual(JSON.stringify(action.coords[5]), JSON.stringify([300, 100]), '경로 밖의 클릭까지 옮겨졌습니다');

    ({ client, action } = pathClient());
    client._recEditMovePoint(7, 90, 40, true);                  // 드래그 끝 손잡이
    assert.strictEqual(JSON.stringify(action.coords[7]), JSON.stringify([90, 40]));
    assert.strictEqual(JSON.stringify(action.paths[6][2]), JSON.stringify([90, 40]), '드래그 끝을 이동했는데 재생 경로 끝이 그대로입니다');
    assert.strictEqual(JSON.stringify(action.paths[6][0]), JSON.stringify([10, 10]));
    client._recEdit.virtual = new Map([[8, { index: 8, first: 6, x: 40, y: 20 }]]);
    client._recEditMovePoint(8, 45, 30, true);                  // 드래그 전체 이동
    assert.strictEqual(JSON.stringify(action.coords[6]), JSON.stringify([15, 20]));
    assert.strictEqual(JSON.stringify(action.paths[6][0]), JSON.stringify([15, 20]));

    // 편집칸: 시작 X만 바꿔도 같은 규칙
    ({ client, action } = pathClient());
    client._recEditField({ dataset: { field: 'path-ex', group: '0' }, value: '400' });
    assert.strictEqual(JSON.stringify(action.coords[4]), JSON.stringify([400, 100]));
    assert.strictEqual(JSON.stringify(action.coords[0]), JSON.stringify([0, 0]));
}

test('record editor contracts', async () => {
    testMovePathHandles();
    await testScreenCheckHidesEditorAndDrawsOnlySelection();
    testDeleteAndExcludeAreExplained();
    testDeletingTheFirstEventKeepsTheRestInStep();
    testDeletingOneHalfOfAKeyPairRemovesBoth();
    testScreenOverlayStartsHiddenForRecordings();
    testPreviewButtonsSayWhatTheyDo();
    testMultiEditorKeepsLegacySecondsUnit();
    testDeletingEventsKeepsLaterTiming();
    testDeletingALegacyInputPreservesItsEffectiveWaitAndUndo();
    testUndoingSpeedRestoresTheVisibleDefault();
    testInvalidSpeedEstimateUsesThePlaybackDefault();
    testEstimateUsesTheDragLimitAndTheSelectedInputMode();
    testEstimateHandlesShortAndOlderDragPaths();
    await testSavingALegacyRecordSendsTheTimingShownInTheEditor();
    await testDuplicateSaveIsSkippedUntilTheOutstandingSaveFinishes();
    testDeletingHalfADragRemovesThePair();
    await testCloseAsksWhenDirty();
    testEscapeCloseAlsoStopsTheScreenOverlay();
    testWorkspaceMarkup();
});

test('a record timeline uses actual playback hold limits and speed', () => {
    const action = {
        type: 'record',
        coords: [[1, 1], [2, 2], [3, 3], [0, 0], [5, 5]],
        buttons: ['left', 'drag', 'drag_end', 'key_tap', 'left'],
        durations: [100, 30000, 0, 1500, 100],
        intervals: [200, 0, 250, 400, 0], interval_units: ['ms', 'ms', 'ms', 'ms', 'ms'],
        paths: [null, [[2, 2], [3, 3]], null, null, null],
    };
    for (const [inputMode, at] of [['active', 11225], ['background', 475]]) {
        const events = RecordReview.eventsFromAction(action, { speed: 2, inputMode });
        assert.equal(Math.round(events[4].t * 1000), at);
        assert.equal(Math.round(RecordReview.inputTimeline(events).total * 1000), at + 50);
    }
});

test('moving a screen marker keeps the inspector at the selected playback speed and input mode', () => {
    const action = {
        type: 'record', coords: [[0, 0], [10, 10]], buttons: ['key_tap', 'left'], keys: ['a', ''],
        durations: [1000, 100], intervals: [400, 0], interval_units: ['ms', 'ms'],
        input_mode: 'active', playback_speed: 1,
    };
    const client = editorClient(action);
    const view = client._recEdit.view;
    const observed = [];
    view.renderMap = () => {};
    view.renderDetail = () => observed.push(client._recEditEventForm(view, 1));
    setDocument({ 'edit-input-mode': { value: 'background' }, 'edit-playback-speed': { value: '2' } });

    client._recEditMovePoint(1, 60, 80);

    assert.deepEqual(Array.from(action.coords[1]), [60, 80]);
    assert.equal(view.events[1].t, 0.2);
    assert.match(observed[0], /예상 재생 00:00\.2 시점/);
});

test('deleting a clamped drag or an immediate background key keeps the next playback time', () => {
    for (const inputMode of ['active', 'background']) {
        const action = {
            type: 'record',
            coords: [[1, 1], [2, 2], [3, 3], [0, 0], [5, 5]],
            buttons: ['left', 'drag', 'drag_end', 'key_tap', 'left'],
            keys: ['', '', '', 'a', ''],
            durations: [100, 30000, 0, 1500, 100],
            intervals: [200, 0, 250, 400, 0], interval_units: ['ms', 'ms', 'ms', 'ms', 'ms'],
            paths: [null, [[2, 2], [3, 3]], null, null, null],
            playback_speed: 2, input_mode: inputMode,
        };
        const client = editorClient(action);
        const startOfNextClick = (value) => RecordReview.playbackSeconds(
            RecordReview.eventsFromAction(value).slice(0, -1), 2, inputMode);
        const before = startOfNextClick(action);
        client._recEdit.view.selected = new Set([2, 3]);
        client.recEditDelete();

        assert.deepEqual(action.buttons, ['left', 'left']);
        const after = startOfNextClick(action);
        assert(Math.abs(after - before) < 1e-7, `${inputMode}: next click moved from ${before}s to ${after}s`);
    }
});

test('saving a recording sends the macro context that was open when editing began', async () => {
    const action = recordAction();
    const client = makeClient();
    const modal = { style: {} };
    setDocument({
        'action-edit-modal': modal,
        'edit-action-type': {},
        'action-edit-name': {},
        'action-edit-memo': {},
        'edit-input-mode': {},
        'edit-playback-speed': { value: '1' },
    });
    client.appState = {
        actions: { a1: action }, action_order: ['a1'],
        opened_seq: 7, macro_fingerprint: 'a'.repeat(40),
    };
    client.describeAction = () => ({ typeLabel: '녹화' });
    client.onEditInputModeChange = () => {};
    client._fillRetrySection = () => {};
    client._renderTypeSpecificUI = () => {};
    client._attachUsageNote = () => {};
    client.reportRequestFailure = async () => {};
    const requests = [];
    client.post = async (route, body) => {
        if (route === 'editor/start') return { status: 'started' };
        requests.push([route, JSON.parse(JSON.stringify(body))]);
        return { status: 'error', reason: 'record_edit_changed' };
    };

    await client.openEditActionModal(0, true);
    assert.equal(modal.style.display, 'flex');
    client.appState = { ...client.appState, opened_seq: 8, macro_fingerprint: 'b'.repeat(40) };
    await client.saveActionEdit();

    assert.equal(requests[0][0], 'action/edit');
    assert.deepEqual(requests[0][1].record_edit_context, {
        opened_seq: 7, macro_fingerprint: 'a'.repeat(40),
    });
    assert.equal(modal.style.display, 'flex');
});

test('edits and saves a legacy event with missing recording arrays', async () => {
    const action = { type: 'record', coords: [[10, 10], [20, 20], [30, 30]] };
    const original = JSON.stringify(action);
    const client = editorClient(action);
    const edits = [['type', 'key_tap'], ['key', ' enter '], ['dur', '275'], ['interval', '725'], ['unit', 'ms']];
    for (const [field, value] of edits) client._recEditField({ dataset: { field, i: '2' }, value });

    setDocument({ 'edit-input-mode': { value: '' }, 'edit-playback-speed': { value: '1' } });
    client.closeActionEditModal = () => {};
    let body;
    client.post = async (route, data) => {
        assert.strictEqual(route, 'action/edit');
        body = JSON.parse(JSON.stringify(data));
        return { status: 'updated' };
    };
    await client.saveActionEdit();
    assert.deepStrictEqual(body.buttons, ['left', 'left', 'key_tap']);
    assert.deepStrictEqual(body.keys, ['', '', 'enter']);
    assert.deepStrictEqual(body.durations, [100, 100, 275]);
    assert.deepStrictEqual(body.intervals, [1, 1, 725]);
    assert.deepStrictEqual(body.interval_units, ['s', 's', 'ms']);
    assert(client._recEditDirty());

    for (const _ of edits) client.recEditUndo();
    assert.strictEqual(JSON.stringify(action), original);
    assert(!client._recEditDirty());
});

test('moving a right click across an implicit left click keeps both inputs intact', () => {
    const action = {
        type: 'record', coords: [[10, 10], [20, 20], [30, 30]], buttons: ['key_tap', 'right'],
        keys: ['enter'], intervals: [0, 500], interval_units: ['초', '밀리초'], durations: [0, 240],
    };
    const original = JSON.stringify(action);
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([1]);
    client._recEditInspectorAct('down');

    const edited = RecordReview.eventsFromAction(action);
    assert.deepStrictEqual(edited.map(({ x, y, type, key, dur, interval, unit }) => [x, y, type, key, dur, interval, unit]), [
        [10, 10, 'key_tap', 'enter', 0, 0, '초'],
        [30, 30, 'left', '', 100, 1, 's'],
        [20, 20, 'right', '', 240, 500, '밀리초'],
    ]);
    assert.deepStrictEqual([...client._recEdit.view.selected], [2]);
    client.recEditUndo();
    assert.strictEqual(JSON.stringify(action), original);
    assert(!client._recEditDirty());
});

test('bulk wait editing creates missing arrays and respects a paired drag', () => {
    const action = {
        type: 'record', coords: [[10, 10], [20, 20], [30, 30], [40, 40]],
        buttons: ['left', 'drag', 'drag_end', 'right'],
    };
    const original = JSON.stringify(action);
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([1, 2, 3]);
    const fields = { '[data-field="bulk-interval"]': { value: '250' }, '[data-field="bulk-unit"]': { value: 'ms' } };
    setDocument({ 'rec-edit-inspector': { querySelector: selector => fields[selector] } });
    client._recEditInspectorAct('bulk-apply');

    const edited = RecordReview.eventsFromAction(action);
    assert.deepStrictEqual(edited.map(({ interval, unit }) => [interval, unit]),
        [[1, 's'], [1, 's'], [250, 'ms'], [250, 'ms']]);
    client.recEditUndo();
    assert.strictEqual(JSON.stringify(action), original);
    assert(!client._recEditDirty());
});

test('adding an event after the last explicit waits keeps those waits in their original slots', () => {
    const action = {
        type: 'record', coords: [[10, 10], [20, 20], [30, 30], [40, 40]],
        buttons: ['drag', 'drag_end', 'key_tap', 'right'], keys: ['', '', 'enter'],
        paths: [[[10, 10], [12, 13], [20, 20]]], durations: [400, 0, 250],
        intervals: [0, 50], interval_units: ['밀리초', '밀리초'],
    };
    const original = JSON.stringify(action);
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([2]);
    client._recEditInspectorAct('add');

    const edited = RecordReview.eventsFromAction(action);
    assert.deepStrictEqual(edited.map(({ x, type }) => [x, type]),
        [[10, 'drag'], [20, 'drag_end'], [30, 'key_tap'], [30, 'left'], [40, 'right']]);
    assert.deepStrictEqual(action.intervals, [0, 50]);
    assert.deepStrictEqual(action.interval_units, ['밀리초', '밀리초']);
    assert.deepStrictEqual(action.paths, [[[10, 10], [12, 13], [20, 20]]]);
    assert.strictEqual(edited[2].key, 'enter');
    assert.strictEqual(edited[2].dur, 250);
    assert.deepStrictEqual([...client._recEdit.view.selected], [3]);
    client.recEditUndo();
    assert.strictEqual(JSON.stringify(action), original);
});

test('the event editor displays the effective wait for missing and null legacy values', () => {
    const action = {
        type: 'record', coords: [[10, 10], [20, 20], [30, 30]],
        buttons: ['drag', 'drag_end', 'left'], intervals: [0, null], interval_units: ['s', 'ms'],
    };
    const client = editorClient(action);
    const view = { events: RecordReview.eventsFromAction(action) };
    assert.match(client._recEditEventForm(view, 0), /data-field="interval" data-i="1" value="1"/);
    assert.match(client._recEditEventForm(view, 2), /data-field="interval" data-i="2" value="1"/);
});

test('the event editor exposes the key tap hold time', () => {
    const action = { type: 'record', coords: [[0, 0]], buttons: ['key_tap'], keys: ['a'], durations: [120] };
    const client = editorClient(action);
    const view = { events: RecordReview.eventsFromAction(action) };
    assert.match(client._recEditEventForm(view, 0), /data-field="dur" data-i="0" value="120"/);
});

test('record wait editors recognise legacy hour values and allow hour waits in bulk', () => {
    const action = {
        type: 'record', coords: [[10, 10], [20, 20]], buttons: ['left', 'right'],
        intervals: [2, 0], interval_units: ['hours', '시간'],
    };
    const client = editorClient(action);
    const view = { events: RecordReview.eventsFromAction(action), selected: new Set([0, 1]), selectedGroup: () => null };
    assert.match(client._recEditEventForm(view, 0), /data-field="interval" data-i="0" value="2"/);
    assert.match(client._recEditEventForm(view, 0), /<option value="h" selected>시간<\/option>/);
    assert.match(client._recEditEventForm(view, 1), /<option value="h" selected>시간<\/option>/);
    assert.match(client._recEditInspector(view), /data-field="bulk-unit">[^]*<option value="h"[^>]*>시간<\/option>/);
    assert.equal(view.events[1].t, 7200.1);
});

test('multi-point editing keeps hour waits and an explicit zero through saving', async () => {
    const action = {
        type: 'multi', coords: [[10, 10], [20, 20]], buttons: ['left', 'right'],
        intervals: [0, 2], interval_units: ['시간', 'hours'],
    };
    const client = makeClient();
    client._editingAction = { actionId: 'a1', action };
    const container = { innerHTML: '' };
    setDocument({ 'edit-type-specific': container, 'edit-input-mode': { value: 'active' } });
    client._renderTypeSpecificUI(action);

    const rows = container.innerHTML.split('<div class="edit-point-row"').slice(1);
    const wait = rows.map(row => row.match(/edit-pt-intv" value="([^"]+)"/)?.[1]);
    const unit = rows.map(row => row.match(/edit-pt-unit"[^>]*>[^]*?<option value="(\w+)" selected>/)?.[1]);
    assert.deepEqual(unit, ['h', 'h']);
    assert.deepEqual(wait, ['0', '2']);

    context.document.querySelectorAll = () => rows.map((_, i) => ({
        querySelector: selector => ({ value: {
            '.edit-pt-x': action.coords[i][0], '.edit-pt-y': action.coords[i][1],
            '.edit-pt-btn': action.buttons[i], '.edit-pt-intv': wait[i], '.edit-pt-unit': unit[i],
        }[selector] }),
    }));
    client.closeActionEditModal = () => {};
    client.post = async (_, body) => {
        client.posts.push(body);
        return { status: 'updated' };
    };
    await client.saveActionEdit();
    assert.deepEqual(Array.from(client.posts[0].intervals), [0, 2]);
    assert.deepEqual(Array.from(client.posts[0].interval_units), ['h', 'h']);
});

test('the event editor exposes the double click wait without a hold time', () => {
    const action = { type: 'record', coords: [[10, 10]], buttons: ['double'], durations: [120], intervals: [20] };
    const client = editorClient(action);
    const view = { events: RecordReview.eventsFromAction(action) };
    const form = client._recEditEventForm(view, 0);
    assert.doesNotMatch(form, /data-field="dur"/);
    assert.match(form, /data-field="interval" data-i="0" value="20"/);
});

test('record editor can name both endpoints of a newly created held key', async () => {
    const action = { type: 'record', coords: [[0, 0], [5, 5]], buttons: ['left', 'left'] };
    const client = editorClient(action);
    const edit = (i, field, value) => client._recEditField({ dataset: { i: String(i), field }, value });
    const form = i => client._recEditEventForm({ events: RecordReview.eventsFromAction(action) }, i);
    edit(0, 'type', 'key_down');
    assert.match(form(0), /data-field="key" data-i="0"/);
    edit(0, 'key', 'ctrl');
    edit(1, 'type', 'key_up');
    assert.match(form(1), /data-field="key" data-i="1"/);
    edit(1, 'key', 'ctrl');
    assert.doesNotMatch(form(1), /data-field="key"/);

    setDocument({ 'edit-input-mode': { value: 'active' } });
    const sent = [];
    client.post = async (_, body) => { sent.push(body); return { status: 'updated' }; };
    client.closeActionEditModal = () => {};
    await client.saveActionEdit();
    assert.strictEqual(sent.length, 1);
    assert.deepStrictEqual(Array.from(sent[0].buttons), ['key_down', 'key_up']);
    assert.deepStrictEqual(Array.from(sent[0].keys), ['ctrl', 'ctrl']);
});

test('moving a click from an older recording drops its picture so playback presses the new spot', async () => {
    const action = {
        type: 'record', coords: [[-10, 20], [30, 40]], buttons: ['right', 'move'],
        click_snaps: { 'right@-10,20': 'synthetic-picture', 'left@30,40': 'old-unrelated-picture' },
    };
    const client = makeClient();
    setDocument({
        'action-edit-modal': { style: {} }, 'edit-action-type': {}, 'action-edit-name': {},
        'action-edit-memo': {}, 'edit-input-mode': {}, 'edit-playback-speed': { value: '1' },
    });
    client.appState = {
        actions: { a1: action }, action_order: ['a1'],
        opened_seq: 7, macro_fingerprint: 'a'.repeat(40),
    };
    client.describeAction = () => ({ typeLabel: '녹화' });
    client.onEditInputModeChange = () => {};
    client._fillRetrySection = () => {};
    client._renderTypeSpecificUI = () => {};
    client._attachUsageNote = () => {};
    client.closeActionEditModal = () => {};
    let saved;
    client.post = async (route, body) => {
        if (route === 'editor/start') return { status: 'started' };
        assert.equal(route, 'action/edit');
        saved = JSON.parse(JSON.stringify(body));
        return { status: 'updated' };
    };

    await client.openEditActionModal(0, true);
    await client.saveActionEdit();
    assert.deepStrictEqual(saved.click_snap_slots, ['right@-10,20', null], '이동하지 않은 클릭은 이미지를 그대로 사용한다');
    client._recEditField({ dataset: { field: 'x', i: '0' }, value: '-18' });
    await client.saveActionEdit();
    assert.deepEqual(saved.coords, [[-18, 20], [30, 40]]);
    // 그림이 남으면 엔진이 그림이 보이는 옛 자리(-10,20)를 누르거나 '안 보입니다'로 멈춘다.
    assert.deepStrictEqual(saved.click_snap_slots, [null, null]);
    assert.deepEqual(action.coords, [[-10, 20], [30, 40]]);
    assert.equal(action.click_snap_slots, undefined);
});

test('a split multi-click shows the recorded middle button as selected', () => {
    const client = makeClient();
    const container = { innerHTML: '' };
    setDocument({ 'edit-type-specific': container });
    client._renderTypeSpecificUI({ type: 'multi', coords: [[5, 6]], buttons: ['middle'] });
    assert.match(container.innerHTML, /<option value="middle" selected>/);
});

test('editing a split multi-click keeps pictures with unmoved points and drops the moved one', async () => {
    const action = {
        type: 'multi', coords: [[5, 6], [12, 16], [20, 22]], buttons: ['middle', 'middle', 'middle'],
        click_snaps: { 'middle@5,6': 'first-picture', 'middle@12,16': 'second-picture' },
    };
    const client = makeClient();
    setDocument({
        'action-edit-modal': { style: {} }, 'edit-action-type': {}, 'action-edit-name': {},
        'action-edit-memo': {}, 'edit-input-mode': {},
    });
    client.appState = {
        actions: { a1: action }, action_order: ['a1'],
        opened_seq: 7, macro_fingerprint: 'a'.repeat(40),
    };
    client.describeAction = () => ({ typeLabel: '다중 클릭' });
    client.onEditInputModeChange = () => {};
    client._fillRetrySection = () => {};
    client._attachUsageNote = () => {};
    client.closeActionEditModal = () => {};
    client.updateEditorOverlay = () => {};
    let rows = [];
    context.document.querySelectorAll = () => rows.map(fields => ({
        querySelector: selector => ({ value: fields[selector] }),
    }));
    client._renderTypeSpecificUI = () => {
        const draft = client._editingAction.action;
        rows = draft.coords.map(([x, y], i) => ({
            '.edit-pt-x': x, '.edit-pt-y': y, '.edit-pt-btn': draft.buttons[i],
        }));
    };
    let saved;
    client.post = async (route, body) => {
        if (route === 'editor/start') return { status: 'started' };
        assert.equal(route, 'action/edit');
        saved = JSON.parse(JSON.stringify(body));
        return { status: 'updated' };
    };

    await client.openEditActionModal(0, true);
    client.movePointDown(0);
    client.addPointToList();
    await client.saveActionEdit();
    assert.deepEqual(saved.coords, [[12, 16], [5, 6], [20, 22], [0, 0]]);
    assert.deepStrictEqual(saved.click_snap_slots, ['middle@12,16', 'middle@5,6', null, null], '순서만 변경한 클릭은 이미지를 그대로 사용한다');
    client.movePointUp(1);
    client.removePoint(3);

    rows[0]['.edit-pt-x'] = '-8';
    client.movePointDown(0);
    await client.saveActionEdit();
    assert.deepEqual(saved.coords, [[12, 16], [-8, 6], [20, 22]]);
    assert.deepStrictEqual(saved.click_snap_slots, ['middle@12,16', null, null], '이동한 클릭만 이미지를 끊는다');
    client.removePoint(1);
    rows[1]['.edit-pt-x'] = '25';
    client.addPointToList();
    await client.saveActionEdit();

    assert.deepStrictEqual(saved.click_snap_slots, ['middle@12,16', null, null]);
    assert.deepEqual(saved.coords, [[12, 16], [25, 22], [0, 0]]);
    assert.deepEqual(saved.buttons, ['middle', 'middle', 'left']);
    assert.equal(saved.record_edit_context.opened_seq, 7);
    assert.equal(action.click_snap_slots, undefined);
});

test('a moved click loses its picture until undo, while reordering and deleting other inputs keep it', async () => {
    const action = {
        type: 'record', coords: [[10, 20], [30, 40], [50, 60]], buttons: ['left', 'left', 'left'],
        click_snaps: { a: 'A', b: 'B', c: 'C' }, click_snap_slots: ['a', 'b', 'c'],
    };
    const client = editorClient(action);
    client._editingAction.openCoords = JSON.parse(JSON.stringify(action.coords));
    client._recEdit.original = [0, 1, 2];
    const pictures = () => action.coords.map((_, i) => client._recClickPicture(i));
    client._recEdit.view.selected = new Set([0]);
    client._recEditInspectorAct('down');
    assert.deepStrictEqual(pictures(), ['b', 'a', 'c']);
    client._recEditField({ dataset: { field: 'x', i: '1' }, value: '15' });
    assert.deepStrictEqual(pictures(), ['b', null, 'c']);
    assert.deepStrictEqual(action.click_snap_slots, ['b', 'a', 'c'], '편집 사본의 키는 삭제하지 않는다');
    client._recEdit.view.selected = new Set([0]);
    client.recEditDelete();
    assert.deepStrictEqual(pictures(), [null, 'c']);
    client.recEditUndo();
    client.recEditUndo();
    assert.deepStrictEqual(pictures(), ['b', 'a', 'c'], '되돌리면 이미지가 다시 이어진다');
    client._recEditField({ dataset: { field: 'x', i: '1' }, value: '15' });
    client._recEditField({ dataset: { field: 'x', i: '1' }, value: '10' });
    assert.deepStrictEqual(pictures(), ['b', 'a', 'c'], '제자리로 돌려놓아도 다시 이어진다');
    client.recEditAdd(0);
    assert.deepStrictEqual(pictures(), ['b', null, 'a', 'c']);
});

test('moving a same-position click keeps its saved picture with that input and undo restores the order', async () => {
    const action = {
        type: 'record', coords: [[10, 20], [10, 20]], buttons: ['left', 'left'],
        click_snap_slots: ['slot:0', 'slot:1'],
    };
    const client = editorClient(action);
    client._recEdit.view.selected = new Set([0]);
    client._recEditInspectorAct('down');
    assert.deepStrictEqual(action.click_snap_slots, ['slot:1', 'slot:0']);
    setDocument({ 'edit-input-mode': { value: 'active' } });
    let body;
    client.post = async (_, data) => { body = data; return { status: 'updated' }; };
    client.closeActionEditModal = () => {};
    await client.saveActionEdit();
    assert.deepStrictEqual(body.click_snap_slots, ['slot:1', 'slot:0']);
    client.recEditUndo();
    assert.deepStrictEqual(action.click_snap_slots, ['slot:0', 'slot:1']);
});


function overlayModalClient() {
    const client = makeClient();
    const modal = { style: { display: 'none' } };
    setDocument({
        'action-edit-modal': modal, 'edit-action-type': {}, 'action-edit-name': {},
        'action-edit-memo': {}, 'edit-input-mode': {},
    });
    client.clientId = 'overlay-test';
    client.appState = { actions: { a1: recordAction(), a2: recordAction() }, action_order: ['a1', 'a2'] };
    client.describeAction = () => ({ typeLabel: '녹화' });
    client.onEditInputModeChange = () => {};
    client._fillRetrySection = () => {};
    client._renderTypeSpecificUI = () => {};
    client._attachUsageNote = () => {};
    return { client, modal };
}

test('an old editor start response cannot clear a replacement draft', async () => {
    const { client, modal } = overlayModalClient();
    let releaseFirst;
    const firstResponse = new Promise(resolve => { releaseFirst = resolve; });
    const starts = [];
    const failures = [];
    client.reportRequestFailure = async response => { failures.push(response); };
    client.post = (route, body) => {
        assert.equal(route, 'editor/start');
        starts.push(body.editor_id);
        return starts.length === 1 ? firstResponse : Promise.resolve({ status: 'started', screen: { width: 500 } });
    };

    const first = client.openEditActionModal(0, true);
    const second = client.openEditActionModal(1, true);
    releaseFirst({ status: 'error', message: 'old failure' });
    await Promise.all([first, second]);

    assert.equal(client._editingAction?.actionId, 'a2');
    assert.equal(modal.style.display, 'flex');
    assert.equal(client._editorScreen.width, 500);
    assert.deepEqual(failures, []);
    assert.equal(starts.length, 2);
    assert.ok(starts.every(Boolean));
    assert.notEqual(starts[0], starts[1]);
});


test('discarding from Escape closes only the action editor that asked the question', async () => {
    const start = source.indexOf('async function closeModalWithGuard(');
    const closeGuard = source.slice(start, source.indexOf('\n}', start) + 2);
    for (const replace of [true, false]) {
        const modal = { id: 'action-edit-modal', style: { display: 'flex' } };
        const opened = { actionId: 'old-edit' };
        const replacement = { actionId: 'new-edit' };
        const closed = [];
        let answer;
        const api = {
            _editingAction: opened,
            _recEditDirty: () => true,
            confirmDialog: () => new Promise(resolve => { answer = resolve; }),
            closeActionEditModal() { closed.push(this._editingAction); },
        };
        const closing = vm.runInNewContext(closeGuard + '\ncloseModalWithGuard(modal)', {
            api, modal, EDIT_MODAL_IDS: new Set([modal.id]), _modalIsDirty: () => false,
            _modalBaseline: new Map(),
        });
        if (replace) api._editingAction = replacement;
        answer(true);

        assert.equal(await closing, !replace);
        assert.equal(modal.style.display, replace ? 'flex' : 'none');
        assert.deepEqual(closed, replace ? [] : [opened]);
    }
});

test('closing and reopening the same action filters queued coordinates by opening', async () => {
    const { client } = overlayModalClient();
    client.post = async (route, body) => {
        client.posts.push({ route, body });
        return { status: route === 'editor/start' ? 'started' : 'stopped' };
    };
    await client.openEditActionModal(0, true);
    const first = client._editingAction.editorId;
    client.closeActionEditModal();
    await client.openEditActionModal(0, true);
    const second = client._editingAction.editorId;
    assert.ok(first && second && first !== second);
    assert.deepEqual(client.posts.map(({ route, body }) => [route, body.editor_id]),
        [['editor/start', first], ['editor/stop', first], ['editor/start', second]]);
    assert.equal(client._matchesEditorPointEvent({ editor_id: first }), false);
    assert.equal(client._matchesEditorPointEvent({}), false);
    assert.equal(client._matchesEditorPointEvent({ editor_id: second }), true);
});


test('a queued drag from a previous opening of the same block cannot move its fields', async () => {
    const api = makeClient();
    api.clientId = 'block-test';
    const starts = [];
    api.post = async (route, body) => {
        if (route === 'editor/start') starts.push(body.editor_id);
        return { status: route === 'editor/start' ? 'started' : 'stopped' };
    };
    const values = { X: '10', Y: '20' };
    const block = {
        id: 'b1', type: 'automouse_click',
        setHighlighted() {}, getFieldValue: name => values[name],
        setFieldValue: (value, name) => { values[name] = value; },
    };
    const workspace = { getBlockById: id => id === block.id ? block : null };
    const blocksPath = path.join(ROOT, 'frontend', 'blocks.js');
    const blocks = fs.readFileSync(blocksPath, 'utf8').replace(/\}\)\(\);\s*$/, `
        window.runBlockOverlay = (ws, block) => { workspace = ws; return startCoordOverlay(block); };
        window.stopBlockOverlay = stopCoordOverlay;
    })();`);
    const window = { api };
    vm.runInNewContext(blocks, { window });
    await window.runBlockOverlay(workspace, block);
    window.stopBlockOverlay();
    await window.runBlockOverlay(workspace, block);

    const [oldId, currentId] = starts;
    window.OrnelBlocks.applyCoordFromOverlay(0, 90, 90, oldId);
    assert.deepEqual(values, { X: '10', Y: '20' });
    window.OrnelBlocks.applyCoordFromOverlay(0, 33, 44, currentId);
    assert.deepEqual(values, { X: '33', Y: '44' });
    assert.ok(oldId && currentId && oldId !== currentId);
});

function screenCheckClient() {
    const action = recordAction();
    const client = editorClient(action);
    const view = client._recEdit.view;
    view.events = RecordReview.eventsFromAction(action);
    view.groups = RecordReview.groupEvents(view.events);
    view.selected = new Set([0]);
    setDocument({ 'action-edit-modal': { style: {} } });
    return client;
}


test('legacy fractional desktop positions draw the same pixels as recorded playback', () => {
    const action = { type: 'record', coords: [[25.9, -45.9]], buttons: ['left'] };
    const client = editorClient(action);
    const events = RecordReview.eventsFromAction(action);
    client._recEdit.view.events = events;
    client._recEdit.view.groups = RecordReview.groupEvents(events);
    client._recEdit.view.selected = new Set([0]);
    client._hideMarkers = false;
    const body = client._editorOverlayBody(action);
    assert.equal(body.shapes[0].x, 25);
    assert.equal(body.shapes[0].y, -45);
    assert.deepEqual(action.coords, [[25.9, -45.9]]);
});


test('actual screen overlay updates and point reports follow the current check', async () => {
    const client = screenCheckClient();
    client._editingAction.editorId = 'screen-owner';
    client.post = async (route, body) => {
        client.posts.push({ route, body });
        return { status: route === 'editor/update' ? 'updated' : body.on ? 'checking' : 'ended' };
    };

    await client.startRecScreenCheck();
    assert.equal(client.posts[0].body.check_id, 1);
    assert.equal(client._matchesEditorPointEvent({ editor_id: 'screen-owner', check_id: 1 }), true);
    await client.endRecScreenCheck();
    assert.equal(client.posts.at(-1).body.check_id, undefined);

    await client.startRecScreenCheck();
    assert.equal(client._editorOverlayBody(client._editingAction.action).check_id, 2);
    assert.equal(client._matchesEditorPointEvent({ editor_id: 'screen-owner', check_id: 1 }), false);
    assert.equal(client._matchesEditorPointEvent({ editor_id: 'screen-owner', check_id: 2 }), true);
});

test('an old screen-check notification cannot hide a later check in the same editor', async () => {
    const client = screenCheckClient();
    client._editingAction.editorId = 'screen-owner';
    client.post = async (route, body) => ({
        status: route === 'editor/update' ? 'updated' : body.on ? 'checking' : 'ended',
    });
    await client.startRecScreenCheck();
    const first = client._recScreenCheck.id;
    await client.endRecScreenCheck();
    await client.startRecScreenCheck();
    const second = client._recScreenCheck.id;
    assert.notEqual(first, second);
    client.handleEditorScreenCheckEnded({ editor_id: 'screen-owner', check_id: first });
    client.handleEditorScreenCheckEnded({ editor_id: 'other-owner', check_id: second });
    assert.equal(client._recScreenCheck.id, second);
    assert.equal(client._hideMarkers, false);

    client.handleEditorScreenCheckEnded({ editor_id: 'screen-owner', check_id: second });
    assert.equal(client._recScreenCheck, false);
    assert.equal(client._hideMarkers, true);
});

test('the relative recording editor sends its cycle and draws the same pixel as playback', async () => {
    const action = { type: 'record', coord_space: 'relative', coords: [[25.9, -45.5]], buttons: ['left'] };
    const client = makeClient();
    setDocument({
        'action-edit-modal': { style: {} }, 'edit-action-type': {}, 'action-edit-name': {},
        'action-edit-memo': {}, 'edit-input-mode': {},
    });
    client.appState = { actions: { a1: action }, action_order: ['a1'], opened_seq: 7,
        macro_fingerprint: 'a'.repeat(40), simple_mode: { cycle_index: 2 } };
    client.describeAction = () => ({ typeLabel: '녹화' });
    client.onEditInputModeChange = () => {};
    client._fillRetrySection = () => {};
    client._renderTypeSpecificUI = () => {};
    client._attachUsageNote = () => {};
    let started;
    client.post = async (route, body) => {
        assert.equal(route, 'editor/start');
        started = JSON.parse(JSON.stringify(body));
        return { status: 'started' };
    };

    await client.simpleEditAction('a1');
    assert.deepEqual(started.window_context, { action_id: 'a1', cycle_index: 2, opened_seq: 7 });
    assert.equal(started.hide_markers, true);

    const events = RecordReview.eventsFromAction(action);
    client._recEdit = { view: { events, groups: RecordReview.groupEvents(events), selected: new Set([0]) } };
    client._hideMarkers = false;
    const drawn = client._editorOverlayBody(client._editingAction.action);
    assert.deepEqual(JSON.parse(JSON.stringify(drawn.window_context)), started.window_context);
    assert.equal(drawn.shapes[0].x, 25);
    assert.equal(drawn.shapes[0].y, -45);
    assert.deepEqual(action.coords, [[25.9, -45.5]]);

    const toggles = [];
    client.post = async (route, body) => {
        if (route === 'editor/update') return { status: 'updated' };
        toggles.push(JSON.parse(JSON.stringify(body)));
        return { status: body.on ? 'checking' : 'ended' };
    };
    await client.startRecScreenCheck();
    await client.endRecScreenCheck();
    assert.deepEqual(toggles, [
        { on: true, window_context: started.window_context, editor_id: started.editor_id, check_id: 1 },
        { on: false, window_context: started.window_context, editor_id: started.editor_id, check_id: 1 },
    ]);
});

test('closing the editor while markers are loading cannot start a later screen check', async () => {
    const client = screenCheckClient();
    let finishUpdate;
    client.post = (route, body) => {
        client.posts.push({ route, body });
        if (route === 'editor/update') return new Promise(resolve => { finishUpdate = resolve; });
        return Promise.resolve({ status: 'stopped' });
    };

    const checking = client.startRecScreenCheck();
    client.closeActionEditModal();
    finishUpdate({ status: 'updated' });
    await checking;
    assert.deepEqual(client.posts.map(call => call.route), ['editor/update', 'editor/stop']);
});

test('a delayed screen check exit cannot send an overlay update for a closed editor', async () => {
    const client = screenCheckClient();
    client._recScreenCheck = true;
    let finishExit;
    client.post = (route, body) => {
        client.posts.push({ route, body });
        if (route === 'editor/screen_check') return new Promise(resolve => { finishExit = resolve; });
        return Promise.resolve({ status: 'stopped' });
    };

    const leaving = client.endRecScreenCheck();
    client.closeActionEditModal();
    finishExit({ status: 'ended' });
    await leaving;
    assert.deepEqual(client.posts.map(call => call.route), ['editor/screen_check', 'editor/stop']);
});

test('returning while screen check starts waits to send the restore request', async () => {
    const client = screenCheckClient();
    let finishStart;
    let reachedStart;
    const starting = new Promise(resolve => { reachedStart = resolve; });
    client.post = (route, body) => {
        client.posts.push({ route, body });
        if (route === 'editor/screen_check' && body.on) {
            reachedStart();
            return new Promise(resolve => { finishStart = resolve; });
        }
        return Promise.resolve({ status: route === 'editor/update' ? 'updated' : 'ended' });
    };

    const checking = client.startRecScreenCheck();
    await starting;
    const leaving = client.endRecScreenCheck();
    const restoredBeforeStarting = client.posts.some(call => call.body.on === false);
    finishStart({ status: 'checking' });
    await Promise.all([checking, leaving]);

    assert.equal(restoredBeforeStarting, false);
    assert.deepEqual(client.posts.filter(call => call.route === 'editor/screen_check').map(call => call.body.on),
        [true, false]);
    assert.equal(client._hideMarkers, true);
});

test('a rejected marker update leaves screen check available to retry', async () => {
    const client = screenCheckClient();
    const notices = [];
    client.notify = async text => notices.push(text);
    client.post = async (route, body) => {
        client.posts.push({ route, body });
        if (route === 'editor/update' && !body.hide_markers) {
            return { status: 'ignored' };
        }
        return { status: 'updated' };
    };

    await client.startRecScreenCheck();
    assert(!client._recScreenCheck);
    assert.equal(client._hideMarkers, true);
    assert(!client.posts.some(call => call.route === 'editor/screen_check' && call.body.on));
    assert.equal(notices.length, 1);
});


test('a lost marker-update reply cancels the check before restoring the ordinary overlay', async () => {
    const client = screenCheckClient();
    client.notify = async () => {};
    let prepared = false;
    client.post = async (route, body) => {
        if (route === 'editor/update' && !body.hide_markers) {
            prepared = true;
            return { status: 'error', reason: 'network_error' };
        }
        if (route === 'editor/screen_check' && body.on === false) {
            assert.equal(body.check_id, 1);
            prepared = false;
            return { status: 'ended' };
        }
        assert.equal(route, 'editor/update');
        assert.equal(body.hide_markers, true);
        assert.equal(prepared, false);
        return { status: 'updated' };
    };

    await client.startRecScreenCheck();
    assert.equal(client._recScreenCheck, false);
    assert.equal(client._recScreenCheckClosing, null);
});

test('record editor blocks only newly introduced incomplete key inputs', async () => {
    const action = {
        type: 'record', coords: [[0, 0], [10, 10], [20, 20]],
        buttons: ['key_down', 'right', 'left'], keys: ['ctrl', '', ''],
    };
    const client = editorClient(action);
    const editSecond = value => client._recEditField({ dataset: { i: '1', field: 'type' }, value });
    setDocument({ 'edit-input-mode': { value: 'active' } });
    const sent = [];
    const notices = [];
    client.post = async (_, body) => { sent.push(body); return { status: 'updated' }; };
    client.notify = async message => { notices.push(message); };
    client.closeActionEditModal = () => {};

    editSecond('key_tap');
    await client.saveActionEdit();
    assert.strictEqual(sent.length, 0);
    assert.match(notices[0], /2.*키 이름/);
    editSecond('key_up');
    client._recEditField({ dataset: { i: '1', field: 'key' }, value: 'shift' });
    await client.saveActionEdit();
    assert.strictEqual(sent.length, 0);
    assert.match(notices[1], /2.*누름.*뗌/);

    editSecond('right');
    await client.saveActionEdit();
    assert.strictEqual(sent.length, 1);
    assert.strictEqual(sent[0].buttons[0], 'key_down');
    assert.strictEqual(sent[0].keys[0], 'ctrl');
});

test('편집기의 실행 취소 버튼은 선택한 것이 없어도 보인다 - 삭제한 바로 그때 사라지지 않게', () => {
    // 2026-12-15 실물 확인: 지우면 고른 것이 풀리는데, 되돌리기가 고른 것에만 붙어 있어 지운 직후 사라졌다.
    const toolbar = { innerHTML: '' };
    const view = {
        events: [], selected: new Set(), view: 'raw', selectionText: () => '선택 없음',
        opts: { toolbar, selectionActions: () => '<i>선택한 것</i>', toolbarActions: () => '<b data-act="undo">실행 취소</b>' },
    };
    RecordReview.ReviewView.prototype.renderToolbar.call(view);
    assert(toolbar.innerHTML.includes('data-act="undo"'), '선택한 것이 없을 때 실행 취소 버튼이 없습니다');
    assert(!toolbar.innerHTML.includes('선택한 것</i>'), '선택한 것이 없는데 선택한 것 버튼이 나옵니다');

    const start = source.indexOf('rec.view = new R.ReviewView({');
    const opts = source.slice(start, source.indexOf('onToolbarAction', start));
    const sel = opts.slice(opts.indexOf('selectionActions'), opts.indexOf('toolbarActions'));
    assert(opts.includes('toolbarActions') && !sel.includes('data-act="undo"') && opts.includes('data-act="undo"'),
        '편집기 실행 취소 버튼이 다시 선택한 것에만 붙었습니다');
});

test('녹화 목록의 화면 밖 줄은 그리지 않는다 - 원본 이벤트 수천 개에서 선택할 때마다 정지하지 않게', () => {
    const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
    const rule = (css.match(/\n\.rec-row \{[^}]*\}/) || [''])[0];
    assert(/content-visibility:\s*auto/.test(rule), '.rec-row에 content-visibility: auto가 없습니다');
    // 최소 줄 높이와 미리 잡는 높이가 같아야 스크롤 길이가 맞다. 긴 이름의 줄은 더 높아질 수 있다(글자를 자르지 않는다).
    const height = (rule.match(/\n\s*min-height:\s*(\d+)px/) || [])[1];
    const intrinsic = (rule.match(/contain-intrinsic-size:\s*auto\s+(\d+)px/) || [])[1];
    assert(height && height === intrinsic, `줄 높이(${height})와 contain-intrinsic-size(${intrinsic})가 다릅니다`);
});
