// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 홈에서 연 창은 홈 목록의 말(사이클·줄)로, 세부 편집 탭에서 연 같은 창은 예전 말(사이클·스텝) 그대로.
// 처음 쓰는 사람 시험에서 사이클·사이클·트리거·스텝이 섞여 헷갈렸다 - 말을 통째로 바꾸지 않고, 홈에서 열었을 때만 바꾼다.
// 지키는 것: 만들기 창 단추(1), 기다리기·조건 분기 창 이름(2)·자리 고르개(3)·고르개 글(5), 반복·대기 창 이름(6)·미리보기(7).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');

// ── 아주 작은 가짜 문서 ──
class El {
    constructor(id = '') {
        this.id = id; this.style = {}; this.dataset = {}; this.innerText = ''; this.textContent = ''; this.value = '';
        this.hidden = false; this.options = []; this._html = '';
        this.classList = { toggle() {}, add() {}, remove() {}, contains: () => false };
    }
    get innerHTML() { return this._html; }
    set innerHTML(v) { this._html = String(v); if (v === '') this.options = []; }
    appendChild(c) { this.options.push(c); return c; }
    setAttribute() {}
    getAttribute(k) { return k === 'data-tab' ? this.tab : null; }
    querySelector() { return null; }
    querySelectorAll() { return []; }
    focus() {}
    select() {}
    addEventListener() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const opts = {};                                   // '#trigger-after option[value="resume"]' 같은 선택자 → 가짜 option
const opt = sel => (opts[sel] = opts[sel] || new El(sel));
const nav = new El();
const document = {
    getElementById: get,
    createElement: () => new El(),
    querySelector: sel => (sel === '.nav-item.active' ? nav : sel.includes(' option[') ? opt(sel) : null),
    querySelectorAll: sel => sel.split(',').map(s => opt(s.trim())),
    activeElement: null,
};
const context = vm.createContext({ console, setTimeout: () => 0, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);
const at = tab => { nav.tab = tab; };

const state = (names, extra = {}) => Object.assign({
    actions: { a: { id: 'a', name: '메모 사용', type: 'key_down' }, b: { id: 'b', name: '저장', type: 'key_down' } },
    conditions: [],
    cycles: names.map(n => ({ name: n, actions: [{ action_id: 'a' }, { action_id: 'b' }] })),
    global_sequence: names.map((_n, i) => ({ type: 'cycle', cycle_index: i, loop_mode: 'once', loop_count: 1 })),
    current_cycle_idx: names.length - 1,
}, extra);

// ── 1. 만들기 창의 단추 ──
c.renderKeyEntryPreview = () => {};
const keyLabel = () => { c.openKeyEntryModal(); return get('key-entry-save-btn').innerText; };
c.uiMode = 'advanced';
c.appState = state(['사이클 1']);
at('home');
assert.strictEqual(keyLabel(), '목록에 추가', '홈에서 연 만들기 창은 목록에 추가한다고 말한다');
c.appState = state(['준비', '메일 확인부터']);
assert.strictEqual(keyLabel(), '‘메일 확인부터’ 끝에 추가', '사이클이 여러 개면 어느 사이클 끝인지 말한다');
c.appState = state(['준비', '아주아주 긴 사이클 이름이라 버튼이 넘친다']);
assert.strictEqual(keyLabel(), '‘아주아주 긴 사이클 이름이라 버튼이 넘친다’ 끝에 추가', '긴 이름도 자르지 않는다');
c.appState = state(['사이클 1'], { place_new_actions: false });
assert.strictEqual(keyLabel(), '액션 만들기 (사이클에 추가하지 않음)', '추가하지 않기로 한 때는 만들기만 한다고 말한다');
c.appState = state(['사이클 1']);
at('action');                                       // Ctrl+K로 세부 편집 탭에서 연 창
assert.strictEqual(keyLabel(), '현재 사이클에 추가');
c.uiMode = 'simple';
at('home');
assert.strictEqual(keyLabel(), '실행 순서에 추가', '간단 모드는 그대로');
c.uiMode = 'advanced';

// ── 2·3·5. 기다리기·조건 분기 창 ──
c._fillCycleTriggerFields = step => { get('trigger-check-mode').value = step.check_once ? 'once' : 'wait'; c.onTriggerCheckModeChange(); };
c.renderConditionPicker = () => {};
c._updateCycleTriggerModeHelp = () => {};
c.toggleConditionPicker = () => {};
c._pickerInput = () => null;
c.onTriggerNotDetectedChange = () => {};
c.appState = state(['사이클 1']);
const title = () => get('cycle-trigger-title').textContent;
const positions = () => get('trigger-bind-action').options.map(o => o.text);

at('home');
c._homeListAddTrigger(0, false);                    // 홈 목록의 '⏳ 조건 대기 추가'
assert.strictEqual(title(), '⏳ 조건 대기 추가');
assert.deepStrictEqual(positions(), ['‘메모 사용’ 앞 (1번 줄)', '‘저장’ 앞 (2번 줄)', '사이클 맨 끝 (모든 줄 뒤)']);
assert(get('trigger-bind-help').textContent.startsWith('선택한 줄 바로 앞에서'), get('trigger-bind-help').textContent);
assert.strictEqual(opt('#trigger-after option[value="resume"]').textContent, '다음 줄로 계속');
assert.strictEqual(opt('#trigger-nd-sequence-after option[value="resume"]').textContent, '다음 줄로 계속');
assert.strictEqual(opt('#trigger-after option[value="stop_after_action"]').textContent, '이 대기를 마치고 정지');
c._homeListAddTrigger(0, true);                     // '🔀 조건 분기 추가'
assert.strictEqual(title(), '🔀 조건 분기 추가');
assert.strictEqual(opt('#trigger-not-detected option[value="stop_after_action"]').textContent, '이 조건 분기를 마치고 정지');
c.openCycleTriggerModal(0, 0, { check_once: false, cond_index: null });
assert.strictEqual(title(), '⏳ 조건 대기 수정', '홈에서 수정하면 수정');

at('cycle');                                        // 사이클 관리 탭의 ➕ 트리거 추가
get('cycle-select').value = '0';
c.addCycleTrigger();
assert.strictEqual(title(), '사이클 트리거 추가', '세부 편집 탭에서 연 창은 예전 이름');
assert.deepStrictEqual(positions(), ['‘메모 사용’ 전에 (1번째 액션)', '‘저장’ 전에 (2번째 액션)', '사이클 맨 끝 (모든 액션 뒤)']);
assert(get('trigger-bind-help').textContent.startsWith('선택한 액션 바로 앞에서'));
assert.strictEqual(opt('#trigger-after option[value="resume"]').textContent, '다음 액션으로 계속', '홈 말이 남아 있으면 안 된다');
assert.strictEqual(opt('#trigger-after option[value="stop_after_action"]').textContent, '이 트리거를 마치고 정지');
c.openCycleTriggerModal(0, 0, { check_once: true, cond_index: null });
assert.strictEqual(title(), '사이클 트리거 수정');

// ── 6·7. 사이클의 반복·대기 창 ──
['setVariableEditFields', 'renderStepTiming', 'onStepSequenceTypeChange', 'onStepLoopModeChange', 'onStepIntervalModeChange',
    '_bindStepTimingModal', 'updateStepTimingPreview'].forEach(k => { c[k] = () => {}; });
c.appState = state(['준비', '메일 확인부터']);
at('home');
c.openCycleStepModal(1, null, true);                // 홈 목록의 '반복·대기 고치기'
assert.strictEqual(get('cycle-step-title').textContent, '이 부분 반복·대기');
assert.strictEqual(get('cycle-step-subtitle').textContent, '홈 목록의 ‘메일 확인부터’ 사이클. 이 사이클에만 적용됩니다.');
assert.strictEqual(c._stepCtx.fromHome, true);
at('global');                                       // 전체 실행 관리 탭의 ✏️
c.openCycleStepModal(1, null, true);
assert.strictEqual(get('cycle-step-title').textContent, '사이클 실행 설정');
assert(get('cycle-step-subtitle').textContent.includes('실행 순서 2번째 항목'), get('cycle-step-subtitle').textContent);
assert.strictEqual(c._stepCtx.fromHome, false);

const cfg = { intervalMode: 'fixed', interval: '1', intervalUnit: 's', loopMode: 'count', loopValue: '3', loopUnit: 's' };
c._fmtSeconds = s => `${s}초`;
c._unitSeconds = () => 1;
let r = c.describeStepTiming(cfg, { isGlobal: true, fromHome: true });
assert(r.flow[0].startsWith('1회차: 이 부분 실행 →') && r.loopText === '이 부분을 총 3회 실행합니다.', JSON.stringify(r.flow));
r = c.describeStepTiming(cfg, { isGlobal: true });
assert(r.flow[0].startsWith('1회차: 사이클 실행 →') && r.loopText === '이 사이클을 총 3회 실행합니다.');

console.log('home words tests passed');
