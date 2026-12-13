// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('node:assert/strict');
const { test } = require('node:test');
const fs = require('node:fs');
const path = require('node:path');

const modulePath = path.join(__dirname, '../frontend/scene_rehearsal.js');

function workspace() {
    assert.ok(fs.existsSync(modulePath), '장면 리허설 결과 재생기가 필요합니다');
    return require(modulePath);
}

const initial = { active_window: 'browser', cells: [['B4', ''], ['B5', '유지']] };
const trace = [
    { kind: 'query', virtual_ms: 0, details: {} },
    { kind: 'response_ready', virtual_ms: 2400, details: {} },
    { kind: 'window', virtual_ms: 2400, details: { name: 'sheet' } },
    { kind: 'cell_focus', virtual_ms: 2400, details: { cell: 'B4' } },
    { kind: 'cell_write', virtual_ms: 2400, details: { cell: 'B4', value: 'DEMO-001' } },
];

test('moving through a result reconstructs scene state from the saved events', () => {
    const { stateAt } = workspace();
    assert.equal(stateAt(initial, trace, 0).page, 'loading');
    assert.equal(stateAt(initial, trace, 2).window, 'sheet');
    assert.equal(stateAt(initial, trace, 3).focus, 'B4');
    assert.equal(stateAt(initial, trace, 4).cells.get('B4'), 'DEMO-001');
    assert.equal(stateAt(initial, trace, 1).cells.get('B4'), '');
    assert.equal(initial.cells[0][1], '');
});

test('seeking shows the selected order and a new query clears it', () => {
    const { stateAt } = workspace();
    const events = trace.slice(0, 2).concat([
        { kind: 'order_selected', virtual_ms: 2401, details: {} },
        { kind: 'query', virtual_ms: 2402, details: {} },
    ]);
    assert.equal(stateAt(initial, events, 1).selectedOrder, false);
    assert.equal(stateAt(initial, events, 2).selectedOrder, true);
    assert.equal(stateAt(initial, events, 3).selectedOrder, false);
    assert.equal(stateAt(initial, events, 0).selectedOrder, false);
});

test('seeking in virtual time preserves the entire wait and then applies every same-time event', () => {
    const { eventIndexAt } = workspace();
    assert.equal(eventIndexAt(trace, -1), -1);
    assert.equal(eventIndexAt(trace, 1), 0);
    assert.equal(eventIndexAt(trace, 2399), 0);
    assert.equal(eventIndexAt(trace, 2400), 4);
    assert.equal(eventIndexAt(trace, 2500), 4);
    assert.equal(eventIndexAt([], 0), -1);
});
