// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 조건 관리 탭의 배치와 종류별 편집 창 (Step B: 조건 라이브러리)
//
// 지키려는 것:
//   - 같은 조건을 두 번 보여 주던 맨 위 요약 표와 종류별 하위 탭 6개는 없다. 표 하나 + 검색·필터 +
//     "+ 조건 만들기"(종류 메뉴)뿐이다. 종류를 말하지 않는 공용 "조건 추가" 버튼도 없다.
//   - 만들 수 있는 종류 = 종류 필터 = 만들기 메뉴. 어느 종류도 갈 곳 없이 빠지지 않는다
//     (예전엔 📨 신호 조건이 어느 목록에도 안 들어가서 고치거나 지울 길이 없었다).
//   - 종류마다 편집 창이 그 종류에 쓰는 칸만 보여 준다. 종류는 만들 때만 고르고, 고칠 때는 고정이다.
//   - 변수 목록은 조건 탭 안(아래쪽 묶음)에 있고, 변수 탭은 없다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');

const tabStart = html.indexOf('<section id="condition-tab"');
const tabEnd = html.indexOf('</section>', tabStart);
assert(tabStart > 0, '조건 관리 탭을 찾지 못했습니다.');
const tab = html.slice(tabStart, tabEnd);

const modalSelect = html.slice(html.indexOf('id="cond-type"'), html.indexOf('</select>', html.indexOf('id="cond-type"')));
const types = [...modalSelect.matchAll(/<option value="(\w+)"/g)].map(m => m[1]);
assert.deepStrictEqual([...types].sort(), ['agent', 'image', 'signal', 'text', 'time', 'variable'], '조건 종류를 못 읽었습니다: ' + types);

// ── 1. 표 하나: 옛 요약 표·하위 탭·종류별 목록·공용 추가 버튼은 없다 ─────────────
assert(!tab.includes('condition-summary-table'), '맨 위 요약 표가 남아 있습니다.');
assert(!/sub-nav-item|sub-tab-pane|data-subtab=/.test(tab), '종류별 하위 탭이 남아 있습니다.');
for (const t of types) assert(!tab.includes(`id="cond-${t}-list"`), `종류별 목록(cond-${t}-list)이 남아 있습니다.`);
assert(!/onclick="api\.openConditionModal\(\)"/.test(tab), '종류를 말하지 않는 공용 "조건 추가" 버튼이 남아 있습니다.');
assert.strictEqual((tab.match(/id="condition-library"/g) || []).length, 1, '조건 표가 하나가 아닙니다.');
for (const id of ['cond-lib-search', 'cond-lib-type', 'cond-lib-usage', 'cond-create-btn', 'cond-create-menu', 'cond-lib-count']) {
    assert(tab.includes(`id="${id}"`), `도구 줄에 ${id}가 없습니다.`);
}
const typeFilter = tab.slice(tab.indexOf('id="cond-lib-type"'), tab.indexOf('</select>', tab.indexOf('id="cond-lib-type"')));
assert.deepStrictEqual([...typeFilter.matchAll(/<option value="(\w+)"/g)].map(m => m[1]).sort(), [...types].sort(),
    '종류 필터와 만들 수 있는 종류가 1:1로 맞지 않습니다.');
const usageFilter = tab.slice(tab.indexOf('id="cond-lib-usage"'), tab.indexOf('</select>', tab.indexOf('id="cond-lib-usage"')));
assert.deepStrictEqual([...usageFilter.matchAll(/<option value="(\w+)"/g)].map(m => m[1]), ['used', 'unused', 'issue']);

// ── 2. 변수 탭은 없고, 변수 목록은 조건 탭 안에 있다 ─────────────────────────
assert(!html.includes('data-tab="variable"') && !html.includes('id="variable-tab"'), '변수 관리 탭이 아직 남아 있습니다.');
const varManage = tab.slice(tab.indexOf('id="cond-var-manage"'));
for (const id of ['new-var-name', 'new-var-value', 'variable-list']) {
    assert(varManage.includes(`id="${id}"`), `조건 탭의 변수 묶음에 ${id}가 없습니다.`);
}
assert(!/goTab\('variable'\)|go\('variable'\)/.test(source), '없어진 변수 탭으로 가는 코드가 남아 있습니다.');

// ── 3. 편집 창 실제로 열어 보기 ─────────────────────────────────────────────
const context = vm.createContext({ console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, window: {},
    location: { origin: 'http://127.0.0.1:8000' } });
function fakeElement(id) {
    return {
        id, children: [], style: {}, dataset: {}, value: '', innerText: '', textContent: '', open: false, hidden: false,
        _html: '', classList: { add() {}, remove() {} },
        get innerHTML() { return this._html; },
        set innerHTML(v) { this._html = v; this.children = []; },
        appendChild(child) { this.children.push(child); },
        setAttribute() {}, getAttribute() { return null; }, focus() {}, querySelector: () => null,
    };
}
const elements = {};
const get = (id) => (elements[id] ||= fakeElement(id));
const hiddenOptions = new Set();
context.document = {
    getElementById: get,
    createElement: () => fakeElement('item'),
    querySelector(selector) {
        const option = selector.match(/^#cond-type option\[value="(\w+)"\]$/);
        if (option) return types.includes(option[1]) ? { style: { display: hiddenOptions.has(option[1]) ? 'none' : '' } } : null;
        return null;
    },
    querySelectorAll: () => [],
    activeElement: null,
};
vm.runInContext(`${source.slice(source.indexOf('function esc('), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const client = Object.create(context.ApiClient.prototype);
client.appSettings = { enable_schedule: true, enable_signal: true };
client._commandLine = 'C:\\RUNNIVE\\Ornel.exe';     // 서버가 준 실행 명령(settings/command-line)
client.refreshOcrKoreanHints = () => {};

const ROWS = { image: 'cond-image-row', text: 'cond-text-row', variable: 'cond-variable-row', time: 'cond-time-row', signal: 'cond-signal-row', agent: 'cond-agent-row' };
const LABEL = { image: '이미지', text: 'OCR', variable: '변수', time: '시간', signal: '프로그램 신호', agent: 'AI 판단' };
const shown = id => get(id).style.display !== 'none';

function checkEditorFor(type, mode) {
    assert.strictEqual(get('cond-type').value, type, `${type} 편집 창이 ${get('cond-type').value}로 열렸습니다.`);
    for (const [t, row] of Object.entries(ROWS)) {
        assert.strictEqual(shown(row), t === type, `${type} 편집 창에서 ${row}가 ${t === type ? '안 보입니다' : '보입니다'}.`);
    }
    const screen = ['image', 'text', 'agent'].includes(type);
    assert.strictEqual(shown('cond-sec-search'), screen, `${type}: 검색 영역 묶음`);
    assert.strictEqual(shown('cond-match-mode-row'), type === 'image' || type === 'text', `${type}: OR/AND`);
    assert.strictEqual(shown('cond-threshold-row'), type === 'image', `${type}: 유사도`);
    assert.strictEqual(shown('cond-poll-row'), !['time', 'agent'].includes(type), `${type}: 확인 주기`);
    assert.strictEqual(shown('cond-advanced'), type !== 'agent', `${type}: 고급 설정`);
    assert.strictEqual(shown('cond-time-sync-row'), type === 'time', `${type}: 서버 시간 동기화`);
    assert.strictEqual(get('cond-type-row').style.display, 'none', `${type}: 종류가 정해졌는데 종류 고르개가 보입니다.`);
    assert.strictEqual(get('condition-modal-title').innerText, `${LABEL[type]} 조건 ${mode}`);
    assert.strictEqual(get('condition-modal-save-btn').innerText, mode === '수정' ? '저장' : '만들기');
    assert(get('condition-modal-desc').textContent.length > 10, `${type}: 설명이 비었습니다.`);
    assert.strictEqual(get('condition-modal').style.display, 'flex');
}

for (const type of types) {
    client.openConditionModal(null, false, type);
    checkEditorFor(type, '만들기');
    assert.strictEqual(get('cond-advanced').open, false, `${type}: 고급 설정이 펼쳐진 채 열립니다.`);
}
// OCR: 검색 영역이 없으면 전체 화면 경고, 지정하면 사라진다
client.openConditionModal(null, false, 'text');
assert.strictEqual(get('cond-fullscreen-ocr-hint').style.display, 'flex', 'OCR 전체 화면 경고가 없습니다.');
client.search_regions = [[100, 200, 1506, 950]];
client.renderSearchRegions();
assert.strictEqual(get('cond-fullscreen-ocr-hint').style.display, 'none', '영역이 있는데 전체 화면 경고가 표시됩니다.');
const regionRow = get('cond-search-regions-list').children[0];
assert(regionRow.innerHTML.includes('영역 1 · 1406 × 750'), '영역이 크기로 보이지 않습니다.');
assert(regionRow.innerHTML.includes('title="(100, 200) – (1506, 950)"'), '좌표가 툴팁에 없습니다.');
// 신호: 보내는 방법은 접혀서 열리고, 안의 문장은 신호 이름으로 채워진다
get('cond-signal-howto').open = true;
client.openConditionModal(null, false, 'signal');
assert.strictEqual(get('cond-signal-howto').open, false, '전송하는 방법이 펼쳐진 채 열립니다.');
get('cond-signal-name').value = '백업완료';
client.updateSignalPrompt();
assert(get('cond-signal-prompt').value.includes('"name": "백업완료"') && get('cond-signal-command').value.includes('백업완료'));
// AI 판단: 누가 실행을 시작했든 고른 실행기에게 묻는다(4.0c) - 옛 'AI가 실행할 때만' 안내는 없어야 한다
assert(html.includes('실행을 누가 시작했는지와 상관없이 여기 선택한 순서로 질문합니다.'));
assert(!html.includes('AI 에이전트가 이 매크로를 실행할 때 평가됩니다.'));

// 고치기: 종류는 고정(종류 고르개 없음), 제목은 "… 조건 수정"
const existing = {
    image: { cond_type: 'image', images: ['AAAA'], threshold: 0.9 },
    text: { cond_type: 'text', texts: ['시작'] },
    variable: { cond_type: 'variable', var_name: 'v', var_operator: '>=', var_value: 3 },
    time: { cond_type: 'time', time_mode: 'daily', scheduled_time: '09:00:00', sync_url: 'https://example.com' },
    signal: { cond_type: 'signal', signal_name: '끝', signal_expect: 'ok' },
    agent: { cond_type: 'agent', agent_prompt: '됐나요?', agent_choices: ['예', '아니오'] },
};
client.appState = { conditions: Object.values(existing) };
Object.keys(existing).forEach((type, i) => {
    client.openEditConditionModal(i);
    checkEditorFor(type, '수정');
});
// 기본값이 아닌 고급 설정(서버 시간 동기화)이 있으면 펼쳐서 연다
client.openEditConditionModal(3);
assert.strictEqual(get('cond-advanced').open, true, '서버 시간 동기화가 접힌 고급 설정에 숨었습니다.');

// 종류를 안 주고 열면(홈의 🎯 조건 설정·Ctrl+K) 종류 고르개가 보이고 제목은 "조건 만들기"
client.openConditionModal();
assert.strictEqual(get('cond-type-row').style.display, 'flex');
assert.strictEqual(get('condition-modal-title').innerText, '조건 만들기');
assert.strictEqual(get('cond-type').value, 'text');
// 라이브러리에 종류 필터가 걸려 있으면 그 종류로 시작한다
get('cond-lib-type').value = 'variable';
client.openConditionModal();
assert.strictEqual(get('cond-type').value, 'variable');
get('cond-lib-type').value = '';
// 설정에서 꺼 둔 종류로는 열지 않는다 - 대신 종류 고르개를 보여 준다
client.appSettings = {};
hiddenOptions.add('time');
client.openConditionModal(null, false, 'time');
assert.strictEqual(get('cond-type').value, 'text', '꺼 둔 시간 종류로 조건 창이 열렸습니다.');
assert.strictEqual(get('cond-type-row').style.display, 'flex');

// ── 4. 만들기 메뉴에 모든 종류가 있다 ────────────────────────────────────────
client.appSettings = { enable_schedule: true, enable_signal: true };
client.renderConditionCreateMenu();
const menu = get('cond-create-menu').innerHTML;
assert.deepStrictEqual([...menu.matchAll(/data-type="(\w+)"/g)].map(m => m[1]).sort(), [...types].sort(),
    '만들기 메뉴와 만들 수 있는 종류가 1:1로 맞지 않습니다.');

console.log('condition tab layout tests passed');
