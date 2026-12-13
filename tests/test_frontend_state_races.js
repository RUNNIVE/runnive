// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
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
    console: { log() {}, error() {} },
    setTimeout,
    clearTimeout,
    URL,
    Math,
    Date,
    window: {},
    // 화면은 자기를 내려준 서버를 부른다(포트를 박아두지 않는다). 그래서 브라우저를
    // 흉내내는 이 하네스도 location을 줘야 한다. 포트는 8000이 아닌 값으로 두어,
    // 코드가 다시 8000을 박아두면 여기서 드러나게 한다.
    location: {
        origin: 'http://127.0.0.1:8137',
        host: '127.0.0.1:8137',
        protocol: 'http:',
    },
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;

function deferred() {
    let resolve;
    const promise = new Promise(done => { resolve = done; });
    return { promise, resolve };
}

function makeClient() {
    const client = Object.create(ApiClient.prototype);
    client.baseUrl = '/api';
    client.clientId = 'state-race-test';
    client.appState = null;
    client.uiMode = 'advanced';
    client._stateUpdateEpoch = 0;
    client._stateRequestSeq = 0;
    client._latestStateRevision = -1;
    client._latestStateSource = 'none';
    client._scriptEditEpoch = 0;
    client._scriptExportSeq = 0;
    client._scriptImportInFlight = false;
    client.notify = async () => {};
    client.renderAll = () => {};
    return client;
}

function setDocument(elements) {
    context.document = {
        getElementById(id) {
            return Object.prototype.hasOwnProperty.call(elements, id) ? elements[id] : null;
        },
    };
}

async function testWebSocketStateBeatsOlderGetResponse() {
    const client = makeClient();
    const oldRequest = deferred();
    client.get = async () => oldRequest.promise;

    class FakeWebSocket {
        constructor() {
            FakeWebSocket.instance = this;
        }
    }
    context.WebSocket = FakeWebSocket;
    setDocument({});
    client.connectWebSocket();

    const pending = client.getAppState();
    FakeWebSocket.instance.onmessage({
        data: JSON.stringify({ type: 'state_update', data: { marker: 'new', state_revision: 2 } }),
    });
    oldRequest.resolve({ marker: 'old', state_revision: 1 });
    await pending;

    assert.strictEqual(client.appState.marker, 'new');
}

async function testNewerGetRequestBeatsOlderResponse() {
    const client = makeClient();
    const first = deferred();
    const second = deferred();
    let call = 0;
    client.get = async () => (++call === 1 ? first.promise : second.promise);

    const firstPending = client.getAppState();
    const secondPending = client.getAppState();
    second.resolve({ marker: 'new', state_revision: 2 });
    await secondPending;
    first.resolve({ marker: 'old', state_revision: 1 });
    await firstPending;

    assert.strictEqual(client.appState.marker, 'new');
}

async function testOlderWebSocketStateCannotRollbackNewerGet() {
    const client = makeClient();
    client.get = async () => ({ marker: 'new', state_revision: 2 });
    await client.getAppState();

    class FakeWebSocket {
        constructor() {
            FakeWebSocket.instance = this;
        }
    }
    context.WebSocket = FakeWebSocket;
    setDocument({});
    client.connectWebSocket();
    FakeWebSocket.instance.onmessage({
        data: JSON.stringify({ type: 'state_update', data: { marker: 'old', state_revision: 1 } }),
    });

    assert.strictEqual(client.appState.marker, 'new');
}

async function testLateScriptExportDoesNotEraseNewTyping() {
    const client = makeClient();
    const request = deferred();
    const textarea = { value: '' };
    const errorBox = { style: { display: 'none' }, textContent: '' };
    setDocument({ 'script-editor': textarea, 'script-error-box': errorBox });
    client.post = async () => request.promise;
    client.renderScriptValidation = () => {};
    client.scriptDirty = false;

    const pending = client.exportScript();
    textarea.value = 'user edit';
    client._scriptEditEpoch += 1;
    client.scriptDirty = true;
    request.resolve({ status: 'ok', script: 'older server text', fingerprint: 'fp1' });
    await pending;

    assert.strictEqual(textarea.value, 'user edit');
    assert.strictEqual(client.scriptDirty, true);
}

async function testTypingDuringApplyRemainsUnapplied() {
    const client = makeClient();
    const request = deferred();
    const textarea = { value: 'submitted text' };
    const errorBox = { style: { display: 'none' }, textContent: '' };
    const status = { innerText: '' };
    setDocument({
        'script-editor': textarea,
        'script-error-box': errorBox,
        'status-msg': status,
    });
    client.post = async () => request.promise;
    client.getAppState = async () => {
        client.appState = { macro_fingerprint: 'fp1' };
        return client.appState;
    };
    client.renderScriptValidation = () => {};
    client.scheduleScriptValidation = () => {
        client.validationScheduled = true;
    };
    client.scriptBaseFingerprint = 'fp0';
    client.scriptBaseText = 'base text';
    client.scriptDirty = true;
    client.scriptConflict = false;
    client._scriptEditEpoch = 1;

    const pending = client.importScript();
    textarea.value = 'new typing after click';
    client._scriptEditEpoch += 1;
    request.resolve({ status: 'imported', fingerprint: 'fp1' });
    const appliedAllText = await pending;

    assert.strictEqual(appliedAllText, false);
    assert.strictEqual(client.scriptBaseText, 'submitted text');
    assert.strictEqual(textarea.value, 'new typing after click');
    assert.strictEqual(client.scriptDirty, true);
    assert.strictEqual(client.scriptConflict, false);
    assert.strictEqual(client.validationScheduled, true);
}

async function testDoubleApplySendsOnlyOneImport() {
    const client = makeClient();
    const request = deferred();
    const textarea = { value: 'submitted text' };
    const errorBox = { style: { display: 'none' }, textContent: '' };
    const status = { innerText: '' };
    setDocument({
        'script-editor': textarea,
        'script-error-box': errorBox,
        'status-msg': status,
    });
    let postCalls = 0;
    client.post = async () => {
        postCalls += 1;
        return request.promise;
    };
    client.getAppState = async () => {
        client.appState = { macro_fingerprint: 'fp1' };
        return client.appState;
    };
    client.renderScriptValidation = () => {};
    client.scriptBaseFingerprint = 'fp0';
    client.scriptDirty = true;

    const first = client.importScript();
    const second = client.importScript();
    assert.strictEqual(await second, false);
    assert.strictEqual(postCalls, 1);
    request.resolve({ status: 'imported', fingerprint: 'fp1' });
    assert.strictEqual(await first, true);
}

async function testLateActionSaveCannotCloseNewEditorSession() {
    const client = makeClient();
    const request = deferred();
    const firstSession = {
        actionId: 'action-a',
        action: { type: 'single', coords: [[10, 20]] },
    };
    const secondSession = {
        actionId: 'action-b',
        action: { type: 'single', coords: [[30, 40]] },
    };
    client._editingAction = firstSession;
    client._collectRetryFields = () => {};
    client.post = async () => request.promise;
    client.getAppState = async () => {
        client.stateRefreshes = (client.stateRefreshes || 0) + 1;
        return client.appState;
    };
    client.closeActionEditModal = () => {
        client.closed = true;
        client._editingAction = null;
    };
    setDocument({
        'edit-input-mode': { value: 'active' },
        'edit-coord-x': { value: '10' },
        'edit-coord-y': { value: '20' },
        'action-edit-name': { value: 'first' },
    });

    const pending = client.saveActionEdit();
    client._editingAction = secondSession;
    request.resolve({ status: 'updated' });
    await pending;

    assert.strictEqual(client.closed, undefined);
    assert.strictEqual(client._editingAction, secondSession);
}

function reviewClient() {
    const client = makeClient();
    const modal = { style: { display: 'none' } };
    setDocument({ 'record-preview-modal': modal });
    client.renderRecordPreview = () => {};
    client.getAppState = async () => ({});
    return { client, modal };
}

function recording(id) {
    return { review_id: id, events: [{ index: 0, label: id }] };
}

async function testSceneOnlyInvalidatesWhenTheAcceptedMacroStateChanges() {
    const client = makeClient();
    client.appState = { state_revision: 1, macro_fingerprint: 'before', opened_file: 'sample.json', opened_seq: 10 };
    client._latestStateRevision = 1;
    const invalidations = [];
    context.window.SceneRehearsal = { invalidateMacro() { invalidations.push(client.appState.state_revision); } };

    class FakeWebSocket {
        constructor() { FakeWebSocket.instance = this; }
    }
    context.WebSocket = FakeWebSocket;
    setDocument({});
    client.connectWebSocket();
    const sendState = data => FakeWebSocket.instance.onmessage({
        data: JSON.stringify({ type: 'state_update', data }),
    });
    try {
        sendState({ state_revision: 2, macro_fingerprint: 'before', opened_file: 'sample.json', opened_seq: 10 });
        assert.deepStrictEqual(invalidations, []);

        client.get = async () => ({ state_revision: 3, macro_fingerprint: 'edited', opened_file: 'sample.json', opened_seq: 10 });
        await client.getAppState();
        sendState({ state_revision: 4, macro_fingerprint: 'edited', opened_file: 'other.json', opened_seq: 11 });
        sendState({ state_revision: 5, macro_fingerprint: 'edited', opened_file: 'other.json', opened_seq: 12 });
        sendState({ state_revision: 2, macro_fingerprint: 'before', opened_file: 'sample.json', opened_seq: 10 });
        assert.deepStrictEqual(invalidations, [3, 4, 5]);
    } finally {
        delete context.window.SceneRehearsal;
    }
}

function testRelativeMarkerEventsOnlyMoveTheMatchingEditor() {
    const client = makeClient();
    const current = { action_id: 'attached', opened_seq: 7, cycle_index: 1 };
    client._editingAction = { windowContext: current };
    const moves = [];
    client.updateEditPointCoordinate = (...input) => moves.push(input);
    class FakeWebSocket {
        constructor() { FakeWebSocket.instance = this; }
    }
    context.WebSocket = FakeWebSocket;
    setDocument({});
    client.connectWebSocket();

    const send = windowContext => FakeWebSocket.instance.onmessage({
        data: JSON.stringify({ type: 'point_dragged', index: 0, x: 15, y: 27,
            window_context: windowContext }),
    });
    send();
    send({ ...current, opened_seq: 6 });
    send({ ...current, cycle_index: 0 });
    send(current);
    client._editingAction = { action: { type: 'single' } };
    send(current);
    assert.deepStrictEqual(moves, [[0, 15, 27, false]]);
}

async function testOlderReviewResponseCannotReplaceNewRecording() {
    const { client } = reviewClient();
    const first = deferred();
    const second = deferred();
    const queue = [first, second];
    client.get = () => queue.shift().promise;

    const oldOpen = client.openRecordPreview();
    const newOpen = client.openRecordPreview();
    second.resolve(recording('new'));
    await newOpen;
    first.resolve(recording('old'));
    await oldOpen;

    assert.strictEqual(client._recordEvents[0].label, 'new');
}

async function testRefreshingSameReviewPreservesExclusions() {
    const { client } = reviewClient();
    client.get = async () => recording('same');
    await client.openRecordPreview();
    client._recordDropped.add(0);
    await client.openRecordPreview();

    assert.deepStrictEqual([...client._recordDropped], [0]);
}

async function testLateCommitDoesNotCloseAReplacementReview() {
    const { client, modal } = reviewClient();
    const request = deferred();
    client.get = async () => recording('old');
    let offered;
    client.post = (endpoint, data) => {
        offered = [endpoint, data.review_id, Array.from(data.drop_indices)];
        return request.promise;
    };
    client.uiMode = 'simple';
    await client.openRecordPreview();
    client._recordDropped.add(0);
    const saving = client.commitRecording();

    client.get = async () => recording('new');
    await client.openRecordPreview();
    request.resolve({ status: 'committed' });
    await saving;

    assert.strictEqual(modal.style.display, 'flex');
    assert.strictEqual(client._recordEvents[0].label, 'new');
    assert.deepStrictEqual(offered, ['simple/record/commit', 'old', [0]]);
}

async function testCommitDoesNotReopenAConsumedReviewOrHideANewOne() {
    for (const id of ['old', 'new']) {
        const { client, modal } = reviewClient();
        const lookup = deferred();
        const request = deferred();
        client.get = async () => recording('old');
        client.post = () => request.promise;
        await client.openRecordPreview();

        const saving = client.commitRecording();
        client.get = () => lookup.promise;
        const opening = client.openRecordPreview();
        request.resolve({ status: 'committed' });
        await saving;
        lookup.resolve(recording(id));
        await opening;

        assert.strictEqual(modal.style.display, id === 'old' ? 'none' : 'flex');
        assert.strictEqual(client._recordEvents?.[0].label, id === 'old' ? undefined : 'new');
    }
}

async function testReviewSendsOnlyOneMutationAtATime() {
    const { client } = reviewClient();
    const request = deferred();
    let posted = 0;
    client.get = async () => recording('current');
    client.post = () => {
        posted++;
        return request.promise;
    };
    client.confirmDialog = async () => { throw new Error('discard confirmation during save'); };
    await client.openRecordPreview();

    const saving = client.commitRecording();
    const duplicate = client.commitRecording();
    const discarding = client.discardRecording();
    request.resolve({ status: 'committed' });
    await Promise.all([saving, duplicate, discarding]);

    assert.strictEqual(posted, 1);
}

async function testDelayedDiscardConfirmationCannotDiscardReplacementReview() {
    const { client, modal } = reviewClient();
    const confirmation = deferred();
    const posted = [];
    client.get = async () => recording('old');
    client.confirmDialog = () => confirmation.promise;
    client.post = async (...request) => {
        posted.push(request);
        return { status: 'discarded' };
    };
    await client.openRecordPreview();
    const discarding = client.discardRecording();

    client.get = async () => recording('new');
    await client.openRecordPreview();
    confirmation.resolve(true);
    await discarding;

    assert.deepStrictEqual(posted, []);
    assert.strictEqual(modal.style.display, 'flex');
    assert.strictEqual(client._recordEvents[0].label, 'new');
}

async function testExcludingReviewInputRefreshesTheTimeline() {
    const { client } = reviewClient();
    client.get = async () => recording('current');
    await client.openRecordPreview();
    const rendered = [];
    context.window.RecordReview = { withPairs: (_events, items) => items };
    client._recordView = {
        renderList() {}, renderToolbar() {}, renderMap() {}, renderDetail() {},
        renderInputTimeline() { rendered.push([...client._recordDropped]); },
    };
    client._renderRecordPreviewCounts = () => {};

    client.setRecordExcluded([0], true);
    client.setRecordExcluded([0], false);

    assert.deepStrictEqual(rendered, [[0], []]);
}

async function testReviewConflictReloadsTheNewRecordingWithoutReplayingExclusions() {
    const { client, modal } = reviewClient();
    client.reportRequestFailure = async () => {};
    client.get = async () => recording('old');
    await client.openRecordPreview();
    client._recordDropped.add(0);

    const sent = [];
    client.post = async (endpoint, data) => {
        sent.push([endpoint, data.review_id]);
        return { status: 'error', reason: 'record_review_changed' };
    };
    client.get = async () => recording('new');
    await client.commitRecording();

    assert.deepStrictEqual(sent, [['record/commit', 'old']]);
    assert.strictEqual(modal.style.display, 'flex');
    assert.strictEqual(client._recordEvents[0].label, 'new');
    assert.deepStrictEqual([...client._recordDropped], []);
}

function testSimpleRecordingUsesTheConfirmedPauseAndElapsedTime() {
    const client = makeClient();
    const state = { textContent: '녹화 중' };
    const status = { hidden: true, dataset: {} };
    const count = { textContent: '' };
    const elapsed = { textContent: '' };
    setDocument({
        'simple-record-state': state,
        'simple-record-status': status,
        'simple-record-count': count,
        'simple-record-time': elapsed,
    });
    let now = 100000;
    context.performance = { now: () => now };
    const originalDate = context.Date;
    context.Date = { now: () => now };
    try {
        client.appState = { is_recording: true, recorded_event_count: 5, recording_elapsed_sec: 2 };
        client.renderSimpleRecordingStatus();
        assert.equal(elapsed.textContent, '00:02');
        client._simpleRecordedCount = 7;

        now += 2000;
        client.appState = { ...client.appState, recording_paused: true,
            recorded_event_count: 3, recording_elapsed_sec: 4 };
        client.renderSimpleRecordingStatus();
        assert.equal(state.textContent, '녹화 일시정지');
        assert.equal(status.dataset.paused, 'true');
        assert.equal(count.textContent, '3개 기록');
        assert.equal(elapsed.textContent, '00:04');
        now += 70000;
        client.renderSimpleRecordingStatus();
        assert.equal(elapsed.textContent, '00:04');

        client.appState = { ...client.appState, recording_paused: false };
        client.renderSimpleRecordingStatus();
        now += 2000;
        client.renderSimpleRecordingStatus();
        assert.equal(state.textContent, '녹화 중');
        assert.equal(status.dataset.paused, 'false');
        assert.equal(count.textContent, '3개 기록');
        assert.equal(elapsed.textContent, '00:06');
    } finally {
        context.Date = originalDate;
        delete context.performance;
    }
}

async function run() {
    await testWebSocketStateBeatsOlderGetResponse();
    await testNewerGetRequestBeatsOlderResponse();
    await testOlderWebSocketStateCannotRollbackNewerGet();
    await testLateScriptExportDoesNotEraseNewTyping();
    await testTypingDuringApplyRemainsUnapplied();
    await testDoubleApplySendsOnlyOneImport();
    await testLateActionSaveCannotCloseNewEditorSession();
    await testSceneOnlyInvalidatesWhenTheAcceptedMacroStateChanges();
    testRelativeMarkerEventsOnlyMoveTheMatchingEditor();
    await testOlderReviewResponseCannotReplaceNewRecording();
    await testRefreshingSameReviewPreservesExclusions();
    await testLateCommitDoesNotCloseAReplacementReview();
    await testDelayedDiscardConfirmationCannotDiscardReplacementReview();
    await testReviewConflictReloadsTheNewRecordingWithoutReplayingExclusions();
    await testExcludingReviewInputRefreshesTheTimeline();
    await testCommitDoesNotReopenAConsumedReviewOrHideANewOne();
    await testReviewSendsOnlyOneMutationAtATime();
    testSimpleRecordingUsesTheConfirmedPauseAndElapsedTime();
    console.log('frontend state race tests passed');
}

run().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
