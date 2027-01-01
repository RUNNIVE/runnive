// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 조건·트리거·예약 디버깅(2027-01-02)에서 고친 화면 쪽.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = process.env.TEST_ROOT || path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const blocks = fs.readFileSync(path.join(ROOT, 'frontend', 'blocks.js'), 'utf8');

class El {
    constructor(tag) { this.tagName = tag; this.children = []; this.style = {}; this.options = this.children; this._value = ''; }
    appendChild(child) { child.parent = this; this.children.push(child); return child; }
    insertBefore(child, next) {
        child.parent = this;
        this.children.splice(next ? this.children.indexOf(next) : this.children.length, 0, child);
    }
    remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); }
    focus() {}
    set innerHTML(_v) { this.children.length = 0; }
    // 브라우저의 목록 상자처럼: 없는 값을 넣으면 비고, 고른 것이 없으면 첫 항목이 보인다.
    get value() {
        if (this.tagName !== 'select') return this._value;
        if (this._set !== undefined) return this.children.some(o => o.value === this._set) ? this._set : '';
        return (this.children.find(o => o.selected) || this.children[0] || { value: '' }).value;
    }
    set value(v) {
        if (this.tagName === 'select') this._set = String(v);
        else this._value = String(v);
    }
}

let elements = {};
const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, window: {},
    document: { getElementById: id => elements[id] || null, createElement: tag => new El(tag), querySelectorAll: () => [] },
});
const start = source.indexOf('class ApiClient');
vm.runInContext(`${source.slice(start, source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function client(appState = {}) {
    const c = Object.create(context.ApiClient.prototype);
    c.appState = appState;
    c.toasts = [];
    c.showToast = m => c.toasts.push(m);
    return c;
}

const tests = {
    '숫자로 읽는 규칙은 엔진과 같은 표를 따른다'() {
        const c = client();
        for (const [text, expected] of JSON.parse(fs.readFileSync(path.join(__dirname, 'plain_number_cases.json'), 'utf8'))) {
            assert.strictEqual(c.plainNumber(text), expected, JSON.stringify(text));
        }
    },
    '변수 조건의 비교값은 적은 그대로 저장한다'() {
        const c = client();
        for (const text of ['007', '01012345678', '1234567890123456789', '0x10', '1e3', '완료', '']) {
            assert.strictEqual(c.conditionValue('==', text), text);
        }
        assert.strictEqual(c.conditionValue('==', ' 7.5 '), 7.5);
        assert.strictEqual(c.conditionValue('!=', '-3'), -3);
        assert.strictEqual(c.conditionValue('contains', '010'), '010');
        assert.strictEqual(c.conditionValue('contains', '23'), '23');
        assert.strictEqual(c.conditionValue('>=', '1,000'), 1000);
        assert.strictEqual(c.conditionValue('>=', '${목표}'), '${목표}');
        assert(/body\.var_value = this\.conditionValue\(body\.var_operator, rawVarValue\)/.test(source));
    },
    '블록 모드의 변수 조건도 같은 규칙으로 읽는다'() {
        const from = blocks.indexOf('function readConditionBlockSpec');
        const body = blocks.slice(from, blocks.indexOf('async function ensureConditionForBlock', from));
        const read = vm.runInNewContext(`(${body})`, { window: { api: client() } });
        const block = value => ({
            getFieldValue: name => ({ COND_TYPE: 'variable', VAR_NAME: '번호', VAR_OP: '==', VAR_VALUE: value })[name],
            getField: () => null,
        });
        assert.strictEqual(read(block('007')).var_value, '007');
        assert.strictEqual(read(block('완료')).var_value, '완료');
        assert.strictEqual(read(block('7')).var_value, 7);
        assert(blocks.includes("new Blockly.FieldTextInput('0'), 'VAR_VALUE'"), '숫자만 받는 칸이면 글자가 0으로 바뀐다');
    },
    '작업 목록의 종류를 바꾸면 보이는 항목이 저장된다'() {
        elements = { 'trigger-block-sequence-list': new El('div') };
        const c = client({ cycles: [{ name: 'A' }], actions: { x: { id: 'x', name: '첫' }, y: { id: 'y', name: '둘' } } });
        c._triggerBlockSequenceTasks = [{ target_type: 'cycle', target_id: '0' }];
        const row = () => elements['trigger-block-sequence-list'].children[0].children;
        c.renderTriggerBlockSequenceTasks();
        row()[0].value = 'action';
        row()[0].onchange();
        assert.strictEqual(row()[1].value, 'x');
        assert.strictEqual(c._triggerBlockSequenceTasks[0].target_id, 'x');
    },
    '삭제된 대상은 빈 항목으로 보이고 저장할 때 알린다'() {
        elements = { 'trigger-block-sequence-list': new El('div') };
        const c = client({ cycles: [], actions: { x: { id: 'x', name: '첫' } } });
        c._triggerBlockSequenceTasks = [{ target_type: 'action', target_id: '없어진것' }, { target_type: 'cycle', target_id: '' }];
        c.renderTriggerBlockSequenceTasks();
        const [first, second] = elements['trigger-block-sequence-list'].children.map(row => row.children[1]);
        assert.strictEqual(first.value, '');
        assert.strictEqual(first.children[0].text, '— 실행할 액션을 선택하세요 —');
        assert.strictEqual(second.children[0].text, '— 실행할 사이클을 선택하세요 —');
        assert(c._triggerBlockSequenceTasks.every(task => task._missing));
        assert.strictEqual(c._triggerBlockSequenceTasks[0].target_id, '없어진것', '열기만 해서는 바꾸지 않는다');
        first.value = 'x';
        first.onchange();
        assert(!c._triggerBlockSequenceTasks[0]._missing && c._triggerBlockSequenceTasks[0].target_id === 'x');
        assert(/tasks\.map\(\(\{ _missing, \.\.\.task \}\) => task\)/.test(source), '표시용 값은 저장하지 않는다');
    },
    '텍스트 저장 트리거를 열고 그대로 저장한다'() {
        const select = new El('select');
        for (const op of ['+', '=', 'expr']) select.appendChild(Object.assign(new El('option'), { value: op }));
        elements = { 'trigger-var-edit-name': new El('input'), 'trigger-var-edit-operator': select, 'trigger-var-edit-value': new El('input') };
        const c = client();
        c.setVariableEditFields('trigger', { var_edit_name: '상태', var_edit_operator: 'settext', var_edit_text: '완료 ' });
        assert.strictEqual(select.value, 'settext');
        assert.strictEqual(c.variableEditOk('trigger'), true);
        const read = c.readVariableEditFields('trigger');
        assert.strictEqual(read.var_edit_operator, 'settext');
        assert.strictEqual(read.var_edit_text, '완료 ');
        c.setVariableEditFields('trigger', { var_edit_name: '횟수', var_edit_operator: '+', var_edit_value: 2 });
        assert(!select.children.some(o => o.value === 'settext'));
        assert.strictEqual(c.readVariableEditFields('trigger').var_edit_value, 2);
        assert(!('var_edit_text' in c.readVariableEditFields('trigger')));
    },
    async '예약 실행 창은 초를 지우지 않는다'() {
        for (const [saved, shown] of [['09:30:45', '09:30:45'], ['09:30:00', '09:30'], ['09:30', '09:30']]) {
            elements = { 'qs-time': new El('input'), 'quick-schedule-modal': new El('div') };
            const c = client({ global_sequence: [{ type: 'trigger', condition_index: 0 }],
                conditions: [{ cond_type: 'time', time_mode: 'daily', scheduled_time: saved }] });
            c.setQuickScheduleDays = () => {};
            await c.openQuickScheduleModal();
            assert.strictEqual(elements['qs-time'].value, shown);
        }
    },
};

(async () => {
    let failed = 0;
    for (const [name, run] of Object.entries(tests)) {
        try { await run(); } catch (e) { failed += 1; console.log(`실패: ${name}\n  ${e.message.split('\n')[0]}`); }
    }
    console.log(`${Object.keys(tests).length - failed}/${Object.keys(tests).length} 통과`);
    process.exit(failed ? 1 : 0);
})();
