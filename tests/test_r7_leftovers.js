// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 7차(2026-11-17)에서 남겨 둔 작은 것들. 각 줄의 번호는 docs/usability/2026-11-17_r7_할일메모.md의 망설임 번호.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const server = fs.readFileSync(path.join(ROOT, 'backend', 'server.py'), 'utf8');
const els = {};
const el = id => (els[id] = els[id] || { id, style: {}, innerText: '', innerHTML: '', textContent: '', value: '', classList: { toggle() {} } });
const context = vm.createContext({ console, setTimeout: () => 0, clearTimeout, Math, Date, JSON, window: {},
    document: { getElementById: el, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);
const RM = require(path.join(ROOT, 'frontend', 'flowchart.js'));

// #6 키보드 창의 추가 단추도 다른 만들기 창과 같은 이름
d.uiMode = 'advanced';
d.renderKeyEntryPreview = () => {};
d.openKeyEntryModal();
assert.strictEqual(els['key-entry-save-btn'].innerText, '현재 사이클에 추가');
d.uiMode = 'simple';
d.openKeyEntryModal();
assert.strictEqual(els['key-entry-save-btn'].innerText, '실행 순서에 추가');
// 홈의 '새 액션을 사이클에 넣기'를 꺼 두었으면 사이클에 넣는다고 말하지 않는다
d.uiMode = 'advanced';
d.appState = { place_new_actions: false };
d.openKeyEntryModal();
assert.strictEqual(els['key-entry-save-btn'].innerText, '액션 만들기 (사이클에 추가하지 않음)');
d.appState = undefined;
assert(html.includes('id="key-entry-save-btn"'));

// #10 변수 기능을 꺼 두었으면 실행 설정 창의 '변수 조작'을 감춘다 - 이미 쓰고 있으면 보인다
const varRule = source.slice(source.indexOf("const varsOn = this.appSettings?.enable_variables === true || !!step.var_edit_name;"));
assert(varRule.startsWith('const varsOn') && varRule.includes("varAdvanced.style.display = isGlobal && varsOn ? 'block' : 'none';"));

// #12 실행 지도: '반복: 1회'는 붙이지 않고, 1회가 아니면 그대로
const s = {
    actions: { k: { id: 'k', name: 'Enter', type: 'key_down', key: 'enter', coords: [[0, 0]] } },
    conditions: [],
    cycles: [{ name: '사이클 1', actions: [{ action_id: 'k', interval: 1, interval_unit: 's', loop_mode: 'count', loop_count: 1 },
        { action_id: 'k', interval: 1, interval_unit: 's', loop_mode: 'count', loop_count: 3 }] }],
    global_sequence: [{ type: 'cycle', cycle_index: 0, loop_mode: 'once', loop_count: 1 }],
    global_settings: { loop_mode: 'count', loop_count: 1 },
};
const rows = RM.buildRunMap(s, d).flow[0].steps.rows;
assert(!rows[0].line2.includes('반복'), rows[0].line2);
assert(rows[0].line2.includes('대기: 1s'), '실제로 쉬는 1초는 그대로 보인다');
assert(rows[1].line2.includes('반복: 3회'), rows[1].line2);

// #13 실행 흐름을 바꾼 알림이 '파일에 저장했다'로 읽히지 않게
assert(!server.includes('broadcast_status("실행 흐름을 저장했습니다")'));

// #14 저장 이름 예시는 한글로
assert(!source.includes("placeholder: '예: farm_bot'") && !html.includes('예: farm_bot'));

// #15 최근 작업의 이름은 진짜 단추(키보드로도 연다)
assert(source.includes('<button type="button" class="recent-name">'));

// 새 액션 사이클 고르기는 목록(실행 흐름) 순서
d.uiMode = 'advanced';
d.appState = null;
const two = { actions: { k: s.actions.k }, conditions: [], current_cycle_idx: 0, cycles: [
    { name: '사이클 1', actions: [{ action_id: 'k' }] }, { name: 'Ctrl+S부터', actions: [{ action_id: 'k' }] }, { name: 'B부터', actions: [{ action_id: 'k' }] }],
    global_sequence: [{ type: 'cycle', cycle_index: 0 }, { type: 'cycle', cycle_index: 2 }, { type: 'cycle', cycle_index: 1 }],
    global_settings: { loop_mode: 'count', loop_count: 1 } };
d.renderHomeOrder(two);
const where = els['home-order-where'].innerHTML;
assert(where.indexOf('>사이클 1<') < where.indexOf('>B부터<') && where.indexOf('>B부터<') < where.indexOf('>Ctrl+S부터<'), where);

console.log('r7 leftovers passed');
