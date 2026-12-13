// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = path.join(__dirname, '..');

const files = [
    'frontend/i18n/en.js', 'frontend/i18n/en_screen.js', 'frontend/i18n/en_code.js',
    'frontend/i18n/en_engine.js', 'frontend/i18n.js',
    'frontend/vendor/blockly/blockly_compressed.js', 'frontend/vendor/blockly/msg/ko.js',
    'frontend/blocks.js'
];

function initialize(lang) {
    const context = vm.createContext({
        console, setTimeout, clearTimeout, setInterval, clearInterval, TextEncoder,
        document: {
            documentElement: { dataset: { lang } }, readyState: 'loading',
            addEventListener() {}, getElementById: () => ({ addEventListener() {} })
        },
        window: { api: { appState: { cycles: [{}, { name: '사이클 2' }, { name: '변수' }] } } }
    });
    for (const file of files) vm.runInContext(fs.readFileSync(path.join(root, file), 'utf8'), context, { filename: file });
    return vm.runInContext(`
        let toolbox;
        Blockly.Events.disable();
        const workspace = new Blockly.Workspace();
        Blockly.inject = (_container, options) => { toolbox = options.toolbox; return workspace; };
        window.OrnelBlocks.init();
        const click = workspace.newBlock('automouse_click');
        const cycle = workspace.newBlock('automouse_seq_cycle');
        const wait = workspace.newBlock('automouse_wait');
        wait.setFieldValue('sequence', 'MODE');
        wait.setFieldValue('custom', 'SEQ_TYPE');
        ({
            categories: [...toolbox.matchAll(/<category name="([^"]+)"/g)].map(item => item[1]),
            click: click.getField('BTN').getOptions(),
            cycles: cycle.getField('CYCLE_NAME').getOptions(),
            wait: wait.getField('MODE').getOptions(),
            sequence: wait.getField('SEQ_TYPE').getOptions(),
            tooltip: click.getTooltip(),
            deleteBlock: Blockly.Msg.DELETE_BLOCK,
            zoomIn: Blockly.Msg.ZOOM_IN
        })
    `.replaceAll('\\\\`', '`'), context);
}

const baseline = initialize('ko');
const english = initialize('en');
assert.deepEqual(Array.from(english.categories), ['Action', 'Flow', 'Condition / Trigger', 'Variable', 'Run']);
for (const field of ['click', 'cycles', 'wait', 'sequence']) {
    assert.deepEqual(Array.from(english[field], option => option[1]), Array.from(baseline[field], option => option[1]));
}
assert.deepEqual(Array.from(english.cycles, option => option[0]), ['Cycle 1', 'Cycle 2', '변수']);
assert.deepEqual(Array.from(baseline.categories), ['액션', '흐름', '조건 / 트리거', '변수', '실행']);
assert.deepEqual(Array.from(baseline.click, option => option[0]), ['좌클릭', '우클릭']);
// Blockly moves the common "click" suffix out of the two dropdown labels.
assert.deepEqual(Array.from(english.click, option => option[0]), ['Left', 'Right']);
assert.deepEqual(Array.from(english.click, option => option[1]), ['single', 'right']);
assert.deepEqual(Array.from(english.cycles, option => option[1]), ['사이클 1', '사이클 2', '변수']);
assert.equal(english.deleteBlock, 'Delete block');
assert.equal(baseline.deleteBlock, '블록 삭제');
assert.equal(english.zoomIn, 'Zoom in');
assert.equal(baseline.zoomIn, '확대');
assert.doesNotMatch(english.tooltip, /[가-힣]/);
console.log('Blockly language and saved values verified');
