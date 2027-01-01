// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const blocksSource = fs.readFileSync(path.join(ROOT, 'frontend', 'blocks.js'), 'utf8');
const htmlSource = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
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
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;

function makeClient() {
    const client = Object.create(ApiClient.prototype);
    client.baseUrl = '/api';
    client.clientId = 'frontend-contract-test';
    client.notifyMessages = [];
    client.notify = async function (message, title) {
        this.notifyMessages.push({ message, title });
    };
    client.getAppState = async function () {
        this.stateRefreshes = (this.stateRefreshes || 0) + 1;
        return this.appState;
    };
    return client;
}

function setDocument(elements) {
    context.document = {
        getElementById(id) {
            return Object.prototype.hasOwnProperty.call(elements, id) ? elements[id] : null;
        },
    };
}

async function testNetworkFailureIsReturned() {
    const client = makeClient();
    context.fetch = async () => {
        throw new Error('offline');
    };

    const result = await client.post('cycle/edit', {});

    assert.strictEqual(result.status, 'error');
    assert.strictEqual(result.reason, 'network_error');
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testHttpValidationFailureIsNormalized() {
    const client = makeClient();
    context.fetch = async () => ({
        ok: false,
        status: 422,
        json: async () => ({ detail: [{ msg: 'invalid value' }] }),
    });

    const result = await client.post('cycle/edit', {});

    assert.strictEqual(result.status, 'error');
    assert.strictEqual(result.reason, 'http_422');
    assert.strictEqual(result.message, 'invalid value');
}

async function testActionSaveFailureKeepsEditorOpen() {
    const client = makeClient();
    client._editingAction = {
        actionId: 'action-1',
        action: { type: 'single', coords: [[10, 20]] },
    };
    client._collectRetryFields = () => {};
    client.post = async () => ({ status: 'error', reason: 'macro_running', message: 'blocked' });
    client.closeActionEditModal = () => {
        client.closed = true;
    };
    setDocument({
        'edit-input-mode': { value: 'active' },
        'edit-coord-x': { value: '10' },
        'edit-coord-y': { value: '20' },
        'action-edit-name': { value: 'click' },
    });

    await client.saveActionEdit();

    assert.strictEqual(client.closed, undefined);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testConditionSaveFailureKeepsEditorOpen() {
    const client = makeClient();
    client._editingConditionIndex = null;
    client.search_regions = [];
    client.post = async () => ({ status: 'error', reason: 'macro_running', message: 'blocked' });
    client.closeConditionModal = () => {
        client.closed = true;
    };
    setDocument({
        'cond-type': { value: 'variable' },
        'cond-threshold': { value: '0.8' },
        'cond-var-name': { value: 'count' },
        'cond-var-operator': { value: '>=' },
        'cond-var-value': { value: '3' },
        'cond-poll-interval': { value: '0.5' },
        'cond-poll-interval-unit': { value: 's' },
    });

    await client.saveCondition();

    assert.strictEqual(client.closed, undefined);
    assert.strictEqual(client.stateRefreshes, undefined);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testTriggerSaveFailureKeepsEditorOpen() {
    const client = makeClient();
    client.post = async () => ({ status: 'error', reason: 'macro_running', message: 'blocked' });
    client.closeCycleTriggerModal = () => {
        client.closed = true;
    };
    const values = {
        'cycle-trigger-idx': '0,1',
        'trigger-after': 'continue',
        'trigger-timeout': '5',
        'trigger-timeout-unit': 's',
        'trigger-not-detected': 'continue',
        'trigger-bind-action': '0',
        'trigger-var-edit-name': '',
        'trigger-var-edit-operator': '=',
        'trigger-var-edit-value': '0',
        'trigger-new-order': '',
        'trigger-change-order-mode': 'once',
        'trigger-change-order-val': '0',
        'trigger-remote-alert': '0',
    };
    setDocument(Object.fromEntries(Object.entries(values).map(([id, value]) => [id, { value }])));

    await client.saveCycleTriggerSettings();

    assert.strictEqual(client.closed, undefined);
    assert.strictEqual(client.stateRefreshes, undefined);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testGlobalTriggerSaveFailureKeepsEditorOpen() {
    const client = makeClient();
    client._editingSeqTrigger = 0;
    client._triggerBlockSequenceTasks = [];
    client.appState = { global_sequence: [{ type: 'trigger', is_background: false }] };
    client.post = async () => ({ status: 'error', reason: 'macro_running', message: 'blocked' });
    client.closeTriggerSetupModal = () => {
        client.closed = true;
    };
    const values = {
        'trigger-block-cond-select': '0',
        'trigger-block-mode': 'appear',
        'trigger-block-after': 'continue',
        'trigger-block-target-type': 'cycle',
        'trigger-block-target-cycle': '0',
        'trigger-block-var-edit-name': '',
        'trigger-block-var-edit-operator': '=',
        'trigger-block-var-edit-value': '0',
        'trigger-block-new-order': '',
        'trigger-block-change-order-mode': 'once',
        'trigger-block-change-order-val': '0',
        'trigger-block-remote-alert': '0',
        'trigger-block-after-sequence': 'continue',
        'trigger-block-timeout': '5',
        'trigger-block-timeout-unit': 's',
        'trigger-block-not-detected': 'continue',
    };
    setDocument(Object.fromEntries(Object.entries(values).map(([id, value]) => [id, { value }])));

    await client.saveTriggerSetupModal();

    assert.strictEqual(client.closed, undefined);
    assert.strictEqual(client.stateRefreshes, undefined);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testConversionStopsWhenBindingSaveFails() {
    const client = makeClient();
    client._editingCycle = 0;
    client._readWindowBindingForm = () => ({ enabled: true, title_pattern: 'Calculator' });
    client.confirmDialog = async () => true;
    client.calledEndpoints = [];
    client.post = async endpoint => {
        client.calledEndpoints.push(endpoint);
        return { status: 'error', reason: 'macro_running', message: 'blocked' };
    };

    await client.convertCycleToRelative();

    assert.deepStrictEqual(client.calledEndpoints, ['cycle/edit']);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testEditorStartFailureDoesNotOpenModal() {
    const client = makeClient();
    client.appState = {
        action_order: ['action-1'],
        actions: {
            'action-1': { type: 'single', name: 'click', coords: [[10, 20]] },
        },
        cycles: [],
    };
    client._fillRetrySection = () => {};
    client._renderTypeSpecificUI = () => {};
    client.onEditInputModeChange = () => {};
    client.post = async () => ({ status: 'error', reason: 'editor_active', message: 'busy' });
    const modal = { style: { display: 'none' } };
    setDocument({
        'edit-action-type': { innerText: '' },
        'action-edit-name': { value: '' },
        'edit-input-mode': { value: '' },
        'action-edit-modal': modal,
    });

    await client.openEditActionModal(0, true);

    assert.strictEqual(modal.style.display, 'none');
    assert.strictEqual(client._editingAction, null);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testCycleStepSaveFailureKeepsEditorOpen() {
    const client = makeClient();
    client._editingCycleStep = { cycleIdx: 0, stepIdx: 0, isGlobal: false };
    client.post = async () => ({ status: 'error', reason: 'macro_running', message: 'blocked' });
    client.closeCycleStepModal = () => {
        client.closed = true;
    };
    const values = {
        'step-interval-value': '1',
        'step-interval-unit': 's',
        'step-interval-mode': 'fixed',
        'step-interval-min': '0.5',
        'step-interval-max': '2',
        'step-interval-min-unit': 's',
        'step-interval-max-unit': 's',
        'step-seq-type': 'arithmetic',
        'step-seq-start': '1',
        'step-seq-step': '0.5',
        'step-seq-custom': '1,2,3',
        'step-loop-mode': 'once',
        'step-loop-value': '1',
        'step-loop-unit': 's',
    };
    setDocument(Object.fromEntries(Object.entries(values).map(([id, value]) => [id, { value }])));

    await client.saveCycleStep();

    assert.strictEqual(client.closed, undefined);
    assert.strictEqual(client.notifyMessages.length, 1);
}

async function testRecordingCommitFailureKeepsPreview() {
    const client = makeClient();
    client._recordReview = { id: 'test-review', busy: false };
    client._recordEvents = [{ index: 0 }];
    client._recordDropped = new Set();
    client.post = async () => ({ status: 'error', reason: 'macro_running', message: 'blocked' });
    const modal = { style: { display: 'flex' } };
    setDocument({ 'record-preview-modal': modal });

    await client.commitRecording();

    assert.strictEqual(modal.style.display, 'flex');
    assert.deepStrictEqual(client._recordEvents, [{ index: 0 }]);
    assert(client._recordDropped instanceof Set);
    assert.strictEqual(client.stateRefreshes, undefined);
    assert.strictEqual(client.notifyMessages.length, 1);
}

function testVariableExpressionFieldsRoundTrip() {
    const client = makeClient();
    const elements = {
        'trigger-var-edit-name': { value: '' },
        'trigger-var-edit-operator': { value: '=' },
        'trigger-var-edit-value': { value: '' },
    };
    setDocument(elements);
    client.setVariableEditFields('trigger', {
        var_edit_name: '효율',
        var_edit_operator: 'expr',
        var_edit_expression: '(${위력} * 100) / max(${에너지}, 1)',
    });
    assert.strictEqual(elements['trigger-var-edit-operator'].value, 'expr');
    const out = client.readVariableEditFields('trigger');
    assert.strictEqual(out.var_edit_name, '효율');
    assert.strictEqual(out.var_edit_expression, '(${위력} * 100) / max(${에너지}, 1)');
    assert.strictEqual(out.var_edit_value, 0);
}

function testFindClickTextIsEscapedBeforeInnerHtml() {
    const start = source.indexOf('    renderFindClickTexts() {');
    const end = source.indexOf('\n    removeFindClickText(', start);
    assert(start >= 0 && end > start, 'renderFindClickTexts body not found');
    const body = source.slice(start, end);
    assert(body.includes('${esc(t)}'),
        '화면 인식 클릭 OCR 문구가 innerHTML에 그대로 들어가 코드로 실행될 수 있습니다');
}

function testMacroImageDataIsEscapedBeforeInnerHtml() {
    const conditionStart = source.indexOf('    renderConditionImagesList() {');
    const conditionEnd = source.indexOf('\n    removeConditionImage(', conditionStart);
    assert(conditionStart >= 0 && conditionEnd > conditionStart,
        'renderConditionImagesList body not found');
    const conditionBody = source.slice(conditionStart, conditionEnd);
    assert(conditionBody.includes('src="${esc(src)}"'),
        '조건 이미지 문자열이 src 속성을 중단할 수 있습니다');

    const findStart = source.indexOf('    renderFindClickImages() {');
    const findEnd = source.indexOf('\n    removeFindClickImage(', findStart);
    assert(findStart >= 0 && findEnd > findStart, 'renderFindClickImages body not found');
    const findBody = source.slice(findStart, findEnd);
    assert(findBody.includes('src="${esc(src)}"'),
        '화면 인식 클릭 이미지 문자열이 src 속성을 중단할 수 있습니다');
}

function testActionModalsReportServerRejection() {
    // 액션 모달 12개는 저장 결과를 `_requestSucceeded`로만 보고 조용히 돌아가고 있었다.
    // 서버가 "이동할 주소가 필요합니다"처럼 이유를 붙여 거절해도 화면에는 아무것도 안 떠서,
    // 사용자에게는 **저장을 눌렀는데 아무 일도 안 나는** 것으로 보인다.
    const 조용한_반환 = [
        "if (!this._requestSucceeded(updated, 'updated')) return;",
        "if (!this._requestSucceeded(res, 'created')) return;",
    ];
    for (const 줄 of 조용한_반환) {
        assert(!source.includes(줄),
            `액션 저장 실패를 알림 없이 삼키는 곳이 있습니다: ${줄}`);
    }
    // 거절 이유를 실제로 보여주는지도 함께 본다.
    assert(
        source.includes("updated, '수정 실패', '액션을 수정하지 못했습니다.');"),
        '수정 실패를 알리는 곳이 없습니다');
    assert(
        source.includes("res, '추가 실패', '액션을 추가하지 못했습니다.');"),
        '추가 실패를 알리는 곳이 없습니다');
}

async function run() {
    await testNetworkFailureIsReturned();
    await testHttpValidationFailureIsNormalized();
    await testActionSaveFailureKeepsEditorOpen();
    await testConditionSaveFailureKeepsEditorOpen();
    await testTriggerSaveFailureKeepsEditorOpen();
    await testGlobalTriggerSaveFailureKeepsEditorOpen();
    await testConversionStopsWhenBindingSaveFails();
    await testEditorStartFailureDoesNotOpenModal();
    await testCycleStepSaveFailureKeepsEditorOpen();
    await testRecordingCommitFailureKeepsPreview();
    testVariableExpressionFieldsRoundTrip();
    testActionModalsReportServerRejection();
    testFindClickTextIsEscapedBeforeInnerHtml();
    testMacroImageDataIsEscapedBeforeInnerHtml();
    assert(blocksSource.includes('const res = await window.api.startEditorOverlay('));
    assert(blocksSource.includes("window.api._requestSucceeded(res, 'started')"));
    assert(htmlSource.includes('id="recent-files-modal"'));
    assert(htmlSource.includes('id="recent-files-search"'));
    assert(source.includes('async openRecentFilesModal()'));
    assert(source.includes('_renderRecentFilesModal()'));
    assert(source.includes('res.recent_files.slice(0, 4)'));
    console.log('frontend request contract tests passed');
}

run().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
