// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 트리거 화면 (Step C) - 조건은 "무엇을", 트리거는 "언제·어디서 기다리고 그 뒤 무엇을" 한다.
//
//  A. 사이클 트리거 줄: 조건(종류·이름·요약) · 기다리는 자리 · 동작이 읽힌다. 꺼짐/문제 표시, 분홍 장식 없음.
//  B. 동작 문장: 실제 엔진 규칙대로(전체 실행 트리거의 실행 대상 옛 기본값 = 사이클 0번, 감지 기준 상속).
//  C. 조건 고르개: 백그라운드 감시에서 AI 판단은 지우지 않고 이유와 함께 막는다. 200개에서도 찾는다.
//  D. 창은 엔진이 실제로 쓰는 값을 보여 주고, 바꾸지 않은 값은 저장하지 않는다(조용한 동작 변경 금지).
//  E. 만들기: 조건을 고르기 전엔 아무것도 안 생기고, 고르면 한 요청으로 만든다. + 새 조건은 돌아와 고른다.
//  F. 저장하지 않은 변경: 조건·감시 방식 변경은 바뀐 것, 되돌리면 아님, ESC·취소에서 묻는다.
//  G. 조건 라이브러리 사용처와 이름은 트리거를 따라간다(번호 참조 그대로).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'condition_library_state.json'), 'utf8'));
const clone = v => JSON.parse(JSON.stringify(v));

// ── 가짜 문서 ─────────────────────────────────────────────────────────────
const elements = {};
function fakeEl(id) {
    let v = '';     // 진짜 입력칸처럼 값은 늘 글자로 담긴다
    return {
        get value() { return v; }, set value(x) { v = String(x ?? ''); },
        id, tagName: 'DIV', type: '', innerHTML: '', innerText: '', textContent: '', placeholder: '',
        style: {}, dataset: {}, hidden: false, open: false, checked: false, children: [], options: [], isConnected: true,
        classList: { _s: new Set(), add(...c) { c.forEach(x => this._s.add(x)); }, remove() {}, contains(c) { return this._s.has(c); } },
        setAttribute() {}, getAttribute() { return null; }, focus() {}, scrollIntoView() {},
        appendChild(c) { this.children.push(c); if (c && c.value !== undefined && 'text' in c) this.options.push(c); },
        addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], closest: () => null,
    };
}
const get = id => (elements[id] ||= fakeEl(id));
const FORM_IDS = ['trigger-block-cond-select', 'trigger-block-kind-wait', 'trigger-block-kind-bg', 'trigger-block-mode',
    'trigger-block-after', 'trigger-block-timeout', 'trigger-cond-index', 'trigger-after', 'trigger-timeout', 'trigger-bind-action'];
for (const mid of ['trigger-setup-modal', 'cycle-trigger-modal']) {
    const m = get(mid);
    m.style.display = 'none';
    m.querySelectorAll = sel => (sel === 'input, select, textarea'
        ? FORM_IDS.map(id => Object.assign(get(id), { closest: () => null, type: id.includes('kind') ? 'radio' : get(id).type })) : []);
}
get('common-modal').style.display = 'none';
const options = {};
let confirmAnswer = true;
const confirms = [];
const context = vm.createContext({
    console, setTimeout, clearTimeout, Math, Date, JSON, WeakMap, Set, Map, window: {},
    location: { origin: 'http://127.0.0.1:8000' },
    getComputedStyle: el => ({ display: el.style.display || 'block', position: '' }),
    MutationObserver: class { observe() {} },
});
context.document = {
    readyState: 'complete',
    getElementById: get,
    createElement: tag => {
        const e = fakeEl(`new-${tag}`);
        if (tag === 'option') { e.text = ''; e.disabled = false; }
        return e;
    },
    querySelector: sel => (options[sel] ||= { disabled: false, textContent: '', text: '', style: {} }),
    querySelectorAll: sel => (sel === '.modal-overlay' ? [get('trigger-setup-modal'), get('cycle-trigger-modal')] : []),
    addEventListener() {},
    activeElement: null,
    body: {},
};
const classSrc = source.slice(source.indexOf('function esc('), source.indexOf('\nconst api = new ApiClient();'));
const guardSrc = source.slice(source.indexOf('const EDIT_MODAL_IDS'));
vm.runInContext(`${classSrc}\n${guardSrc}\nthis.ApiClient = ApiClient; this.closeModalWithGuard = closeModalWithGuard;
    this.closeTopModalOnEscape = closeTopModalOnEscape; this.markOpened = m => _modalBaseline.set(m, _modalFormSignature(m));
    this.isDirty = _modalIsDirty;`, context);

function client(state) {
    const c = Object.create(context.ApiClient.prototype);
    context.api = c;
    c.appState = state;
    c.appSettings = { enable_schedule: true, enable_signal: true };
    c.refreshOcrKoreanHints = () => {};
    c.posts = [];
    c.toasts = [];
    c.post = async (p, b) => {
        c.posts.push({ p, b: clone(b) });
        if (p === 'cycle/trigger/add') return { status: 'added' };
        if (p === 'cycle/trigger/edit') return { status: 'edited' };
        if (p === 'condition/add') return { status: 'added', index: state.conditions.length };
        return { status: 'updated' };
    };
    c.getAppState = async () => {};
    c.confirmDialog = async m => { confirms.push(m); return confirmAnswer; };
    c.showToast = m => c.toasts.push(m);
    c.reportRequestFailure = async () => {};
    return c;
}
const tick = () => new Promise(r => setTimeout(r, 5));

(async () => {
    // ── A. 사이클 트리거 줄 ───────────────────────────────────────────────
    const state = clone(FIXTURE);
    // 로그인 사이클: [a1, T0, END, a2, T1, END, a3] + 꺼둔 트리거 · 없는 조건을 가리키는 트리거 · 연속 트리거
    state.cycles[0].actions.push({ type: 'trigger', cond_index: 2, enabled: false, timeout: 5, timeout_unit: 's', not_detected_action: 'skip' },
        { type: 'trigger_end' }, { type: 'trigger', cond_index: 42 }, { type: 'trigger_end' });
    const c = client(state);
    get('cycle-select').value = '0';
    c._renderCycleHead = () => {}; c._renderCycleFailBanner = () => {}; c._renderBulkBar = () => {};
    const list = get('cycle-action-list');
    list.innerHTML = '';
    list.children = [];
    c.renderCycleActionList(state);
    const trigCards = list.children.filter(k => k.className.includes('trig-row'));
    assert.strictEqual(trigCards.length, 4, '트리거 줄 수');
    const [t0, t1, tOff, tBad] = trigCards;
    assert(t0.innerHTML.includes('로그인 버튼') && t0.innerHTML.includes('>이미지</span>'), '조건 이름·종류가 안 보인다');
    assert(t0.innerHTML.includes('‘확인 누르기’ 전에 대기'), '대기하는 위치가 안 보인다');
    assert(t0.innerHTML.includes('감지되면 다음 액션으로 계속') && t0.innerHTML.includes('맞을 때까지 대기'));
    assert(t1.innerHTML.includes('‘저장’ 전에 대기'));
    assert(tOff.classList.contains('is-off') && tOff.innerHTML.includes('꺼짐'), '꺼둔 트리거 표시');
    assert(tOff.innerHTML.includes('최대 5초 · 시간이 지나면 건너뛰고 다음 액션으로'));
    assert(tOff.innerHTML.includes('사이클 맨 끝에서 대기') || tOff.innerHTML.includes('전에 대기'));
    assert(tBad.className.includes('has-issue') && tBad.innerHTML.includes('⚠ 문제') && tBad.innerHTML.includes('없는 조건 (43번)'), '없는 조건 문제 표시');
    assert(!t0.className.includes('has-issue'), '정상 트리거에 문제 표시');
    for (const k of list.children) {
        assert(!/#fff0f6|#f72585/.test(`${k.innerHTML} ${JSON.stringify(k.style)}`), '분홍 경고 장식이 남아 있다');
    }
    // 줄 자체는 누름 처리기가 없다(버튼만 동작) - 단추에서 줄로 번지지 않는다
    assert(!/ondblclick|onclick="api\.openCycleStepModal[^"]*"[^>]*class="action-card/.test(t0.innerHTML));
    assert(/onclick="api\.openCycleStepModal\(0, 1\)"/.test(t0.innerHTML), '✏️ 수정 버튼');
    assert(t0.innerHTML.includes('조건은 삭제되지 않습니다'), '제외가 조건까지 삭제하는 것처럼 보인다');

    // ── A2. 같은 목록의 일반 액션 줄: 대기·반복 꼬리에 내부 값이 새지 않는다 ──────────────
    {
        const t = s => c.cycleStepTimingText(s);
        const LEAK = /undefined|null|NaN/;
        // 1. 칸이 다 있는 정상 스텝 - 예전 문장과 글자 하나 다르지 않다
        const old = s => (s.interval_mode === 'random'
            ? ` | 대기: ${s.interval_min}${s.interval_min_unit}~${s.interval_max}${s.interval_max_unit}`
            : ` | 대기: ${s.interval}${s.interval_unit}`)
            + (s.loop_mode !== 'once' ? (s.loop_mode === 'count' ? ` | 반복: ${s.loop_count}회` : ` | 반복: ${s.loop_duration}${s.loop_duration_unit}`) : '');
        const FULL = { action_id: 'a1', interval: 1, interval_unit: 's', interval_mode: 'fixed', interval_min: 0.5, interval_max: 2,
            interval_min_unit: 's', interval_max_unit: 's', loop_mode: 'count', loop_count: 1, loop_duration: 60, loop_duration_unit: 's' };
        for (const s of [FULL, { ...FULL, interval: 2.5, interval_unit: '초', loop_mode: 'once' },
                         { ...FULL, interval_mode: 'random', interval_min: 1, interval_max: 3, interval_max_unit: 'm', loop_count: 5 },
                         { ...FULL, loop_mode: 'duration', loop_duration: 30, loop_duration_unit: 'm' }]) {
            assert.strictEqual(t(s), old(s), `정상 액션의 문장이 변경됐다: ${JSON.stringify(s)}`);
        }
        assert.strictEqual(t(FULL), ' | 대기: 1s | 반복: 1회');
        // 2·4. 칸이 없는 옛 스텝 → 엔진 기본값(대기 1·s, 반복 count 1, 시간 60·s)
        assert.strictEqual(t({ action_id: 'a1' }), ' | 대기: 1s | 반복: 1회', '칸 없는 액션 = 엔진 기본값');
        assert.strictEqual(t({ action_id: 'a1', interval: 3 }), ' | 대기: 3s | 반복: 1회');
        assert.strictEqual(t({ action_id: 'a1', loop_mode: 'duration' }), ' | 대기: 1s | 반복: 60s');
        assert.strictEqual(t({ action_id: 'a1', interval_mode: 'random' }), ' | 대기: 0.5s~2s | 반복: 1회');
        // 3. 칸은 있는데 null → 엔진은 다른 길로 물러나므로 그 조각을 뺀다
        assert.strictEqual(t({ action_id: 'a1', interval: null, interval_unit: null, loop_mode: null, loop_count: null }), '');
        assert.strictEqual(t({ action_id: 'a1', interval: 2, interval_unit: null }), ' | 대기: 2s | 반복: 1회', '단위가 비면 엔진은 초');
        assert.strictEqual(t({ action_id: 'a1', loop_mode: 'count', loop_count: null }), ' | 대기: 1s | 반복: 1회', '횟수가 비면 엔진은 한 번 실행');
        assert.strictEqual(t({ action_id: 'a1', interval_mode: 'random', interval_min: null, interval_max: 2 }), ' | 반복: 1회', '랜덤 범위가 비면 대기 조각만 제외한다');
        // 5. 0은 정상 값 - 비어 있는 것으로 보지 않는다
        assert.strictEqual(t({ ...FULL, interval: 0 }), ' | 대기: 0s | 반복: 1회', 'wait=0 → 대기: 0s');
        assert.strictEqual(t({ ...FULL, interval: 0, loop_count: 3 }), ' | 대기: 0s | 반복: 3회');
        // 반복 횟수는 엔진이 1 이상의 정수만 받는다 - 0·음수·소수·참거짓·글자는 한 번 실행(1회)으로 보인다
        assert.strictEqual(t({ ...FULL, loop_count: 0 }), ' | 대기: 1s | 반복: 1회', 'loop_count=0 → 반복: 1회');
        assert.strictEqual(t({ ...FULL, interval: 0, loop_count: 0 }), ' | 대기: 0s | 반복: 1회', '대기 0과 횟수 0을 섞지 않는다');
        for (const bad of [-2, 2.5, true, NaN, Infinity, 'abc', '2.0', '', {}, [5], '1__0'])
            assert.strictEqual(t({ ...FULL, loop_count: bad }), ' | 대기: 1s | 반복: 1회', `엔진이 잘못된 값으로 보는 횟수: ${String(bad)}`);
        assert.strictEqual(t({ ...FULL, loop_count: 2.0 }), ' | 대기: 1s | 반복: 2회');
        assert.strictEqual(t({ ...FULL, loop_count: '4' }), ' | 대기: 1s | 반복: 4회', '엔진은 정수 텍스트를 받는다');
        assert.strictEqual(t({ ...FULL, loop_count: '1_0' }), ' | 대기: 1s | 반복: 10회', '엔진은 1_0을 10으로 읽는다');
        // 반복 시간: 엔진이 초로 바꿔 0 이하이거나 못 읽으면 한 번 실행(1회), 맞는 값은 예전 문장 그대로
        const DUR = { ...FULL, loop_mode: 'duration', loop_duration: 30, loop_duration_unit: 'm' };
        assert.strictEqual(t(DUR), ' | 대기: 1s | 반복: 30m', '정상 시간 반복 문장이 변경됐다');
        assert.strictEqual(t({ ...DUR, loop_duration: 0.5, loop_duration_unit: 's' }), ' | 대기: 1s | 반복: 0.5s');
        assert.strictEqual(t({ ...DUR, loop_duration: 0 }), ' | 대기: 1s | 반복: 1회', 'duration 0 → 반복: 1회');
        assert.strictEqual(t({ ...DUR, loop_duration: -5 }), ' | 대기: 1s | 반복: 1회', 'duration 음수 → 반복: 1회');
        assert.strictEqual(t({ ...DUR, interval: 0, loop_duration: 0 }), ' | 대기: 0s | 반복: 1회', 'wait 0 + duration 0을 섞지 않는다');
        assert.strictEqual(t({ ...DUR, interval: 0, loop_duration: null }), ' | 대기: 0s | 반복: 1회', 'wait 0 + duration 빈 값');
        for (const bad of [null, NaN, Infinity, -Infinity, 'abc', '', ' ', '0x10', '1__0', {}, [], [5], false])
            assert.strictEqual(t({ ...DUR, loop_duration: bad }), ' | 대기: 1s | 반복: 1회', `엔진이 못 사용하는 반복 시간: ${String(bad)}`);
        assert.strictEqual(t({ ...DUR, loop_duration: '2.5' }), ' | 대기: 1s | 반복: 2.5m', '엔진은 숫자 텍스트를 받는다');
        assert.strictEqual(t({ ...DUR, loop_duration: true }), ' | 대기: 1s | 반복: 1m', '파이썬 float(True) = 1');
        assert.strictEqual(t({ ...DUR, loop_duration: undefined }), ' | 대기: 1s | 반복: 60m', '칸이 없으면 엔진 기본 60');
        assert.strictEqual(t({ ...FULL, interval_mode: 'random', interval_min: 0, interval_max: 0 }), ' | 대기: 0s~0s | 반복: 1회');
        assert.strictEqual(t('a1'), '', '옛 텍스트 액션은 꼬리가 없다(예전과 같다)');
        // 6. 칸마다 빈 값·이상한 값을 넣어 봐도 문장 어디에도 내부 값이 없다
        const BAD = [undefined, null, NaN, '', ' ', 'abc', true, Infinity, {}, [], 0, 1.5];
        const FIELDS = ['interval', 'interval_unit', 'interval_mode', 'interval_min', 'interval_max', 'interval_min_unit',
            'interval_max_unit', 'loop_mode', 'loop_count', 'loop_duration', 'loop_duration_unit'];
        let n = 0;
        for (const base of [{ action_id: 'a1' }, FULL, { ...FULL, interval_mode: 'random' }, { ...FULL, loop_mode: 'duration' }]) {
            for (const f of FIELDS) {
                for (const v of BAD) {
                    const s = { ...base, [f]: v };
                    const out = t(s);
                    assert(!LEAK.test(out) && !/\[object|undefined/.test(out), `내부 값이 보인다: ${f}=${String(v)} → "${out}"`);
                    n++;
                }
            }
        }
        assert(n > 400);
        // 줄 전체: 트리거·일반 액션·꺼둔 액션·빈 칸 액션이 섞인 사이클을 실제로 그려서 본다
        const mixed = clone(FIXTURE);
        mixed.cycles[0].actions.push({ action_id: 'a1', enabled: false }, { action_id: 'a1', interval: null, loop_mode: null },
            { ...FULL, interval: 0 }, { ...FULL, loop_count: 0 }, { ...FULL, loop_mode: 'duration', loop_duration: 0 });
        const m = client(mixed);
        m._renderCycleHead = () => {}; m._renderCycleFailBanner = () => {}; m._renderBulkBar = () => {};
        list.innerHTML = '';
        list.children = [];
        m.renderCycleActionList(mixed);
        const rows = list.children;
        assert(rows.some(k => k.className.includes('trig-row')) && rows.some(k => !k.className.includes('trig-row')), '섞인 사이클이 아니다');
        for (const k of rows) assert(!LEAK.test(k.innerHTML), `줄에 내부 값이 보인다: ${k.innerHTML.replace(/\s+/g, ' ').slice(0, 200)}`);
        const plain = rows.filter(k => !k.className.includes('trig-row')).map(k => k.innerHTML);
        assert(plain[0].includes('대기: 1s | 반복: 1회'), '칸 없는 액션 줄에 엔진 기본값이 안 보인다');
        assert(plain.some(h => h.includes('대기: 0s | 반복: 1회')), '0초 대기가 사라졌다');
        assert(!plain.some(h => h.includes('반복: 0회')), '엔진은 한 번 실행하는데 줄에는 0회로 보인다');
        assert(!plain.some(h => /반복: -?0(\.0+)?(s|ms|m|h|초|분|시간)/.test(h)), '엔진은 한 번 실행하는데 줄에는 0초 반복으로 보인다');
    }

    // ── B. 동작 문장 ────────────────────────────────────────────────────
    const legacyBg = { type: 'trigger', condition_index: 1, is_background: true };     // target_type 없음 = 사이클 0번 실행
    assert.strictEqual(c.triggerBehaviorText(legacyBg, 'bg', state), '맞아 있는 동안 반복해서 → 사이클 ‘로그인’ 실행 → 기존 실행 계속');
    const wait = { type: 'trigger', condition_index: 2, is_background: false, target_type: 'none', after_trigger: 'stop', timeout: 3, not_detected_action: 'restart', remote_alert_on_trigger: true };
    assert.strictEqual(c.triggerBehaviorText(wait, 'wait', state), '감지되면 매크로 즉시 정지 · 최대 3초 · 시간이 지나면 처음부터 다시 시작 · 알림 전송');
    const appearBg = { type: 'trigger', condition_index: 0, is_background: true, trigger_mode: 'appear', target_type: 'action', action_id: 'a3' };
    assert.strictEqual(c.triggerBehaviorText(appearBg, 'bg', state), '나타날 때마다 → 액션 ‘저장’ 실행 → 기존 실행 계속');
    // 문제 판정: 백그라운드의 AI 판단, 대기의 '사이클 빠져나가기'
    assert(c.triggerIssues({ condition_index: 5 }, 'bg', state).issues.some(m => m.includes('백그라운드')));
    assert(c.triggerIssues({ condition_index: 0, after_trigger: 'break_cycle' }, 'wait', state).issues.some(m => m.includes('중단')));
    assert.strictEqual(c.triggerIssues({ condition_index: 0, after_trigger: 'break_cycle' }, 'bg', state).issues.length, 0);

    // ── C. 조건 고르개 ──────────────────────────────────────────────────
    const bgItems = c.conditionPickerItems(state, 'bg');
    assert.strictEqual(bgItems.length, state.conditions.length, '선택할 수 없는 조건을 삭제했다');
    assert(bgItems[5].disabled && bgItems[5].reason === '백그라운드 감시에서는 사용할 수 없음');
    assert(!c.conditionPickerItems(state, 'wait')[5].disabled && !c.conditionPickerItems(state, 'cycle')[5].disabled);
    c._pickerItems = { 'trigger-block': bgItems };
    get('trigger-block-cond-select').value = '0';
    c.selectPickerCondition('trigger-block', 5);
    assert.strictEqual(get('trigger-block-cond-select').value, '0', '차단된 조건을 선택했다');
    // 200개: 검색어로 좁힌다(순수 모델)
    const big = { conditions: Array.from({ length: 200 }, (_, i) => ({ cond_type: ['image', 'text', 'variable', 'time', 'signal', 'agent'][i % 6], name: `조건 이름 ${i}`, images: ['A'], texts: [`텍스트${i}`], var_name: `v${i}`, var_operator: '==', var_value: i, signal_name: `s${i}`, agent_prompt: `질문 ${i}?` })) };
    const t = Date.now();
    const bigItems = c.conditionPickerItems(big, 'bg');
    const hit = bigItems.filter(it => it.search.includes('이름 137'));
    assert.strictEqual(hit.length, 1);
    assert(Date.now() - t < 300, '200개 고르개 모델이 느리다');
    assert.strictEqual(bigItems.filter(it => it.disabled).length, 33, '백그라운드에서 AI 판단 33개가 차단돼야 한다');

    // ── D. 실제 값 보이기 · 바꾸지 않은 값은 저장 안 함 ────────────────────────
    state.global_sequence[2] = { type: 'trigger', condition_index: 0, is_background: true };   // 감지 기준·대상 저장 안 됨(옛 파일)
    const g = client(state);
    g.openTriggerSetupModal(2);
    assert.strictEqual(get('trigger-block-mode').value, 'always', '감지 기준이 엔진 값(조건 상속)과 다르게 보인다');
    assert.strictEqual(get('trigger-block-target-type').value, 'cycle', '실행 대상이 엔진 값(옛 기본 = 사이클)과 다르게 보인다');
    assert.strictEqual(get('trigger-block-kind-bg').checked, true);
    assert.strictEqual(get('trigger-block-timeout-section').style.display, 'none', '백그라운드인데 시간 제한 칸이 보인다');
    assert.strictEqual(get('trigger-block-bg-note').hidden, false);
    await g.saveTriggerSetupModal();
    const saved = g.posts.pop().b.sequence[2];
    assert(!('trigger_mode' in saved), '변경하지 않은 감지 기준을 박아 추가했다');
    assert.strictEqual(saved.target_type, 'cycle');
    assert.strictEqual(saved.target_index, 0, '실행 대상이 그대로가 아니다');
    // 대기로 바꾸면 시간 제한이 보이고, '빠져나가기'는 이유와 함께 막힌다
    g.openTriggerSetupModal(2);
    get('trigger-block-kind-bg').checked = false; get('trigger-block-kind-wait').checked = true;
    g.onTriggerBlockKindChange();
    assert.strictEqual(get('trigger-block-timeout-section').style.display, 'block');
    assert.strictEqual(options['#trigger-block-after option[value="break_cycle"]'].disabled, true);
    assert(options['#trigger-block-after option[value="break_cycle"]'].textContent.includes('대기 트리거에서는 사용할 수 없음'));
    g.closeTriggerSetupModal();

    // ── E. 만들기 ──────────────────────────────────────────────────────
    const s2 = clone(FIXTURE);
    const m = client(s2);
    get('cycle-select').value = '0';
    m.addCycleTrigger();
    await tick();
    assert.strictEqual(get('cycle-trigger-modal').style.display, 'flex');
    assert(get('cycle-trigger-title').textContent.includes('추가'));
    await m.saveCycleTriggerSettings();
    assert.strictEqual(m.posts.length, 0, '조건을 선택하기 전에 트리거를 만들었다');
    m._pickerItems = { trigger: m.conditionPickerItems(s2, 'cycle') };
    m.selectPickerCondition('trigger', 2);
    get('trigger-after').value = 'stop';
    get('trigger-timeout').value = '7';
    await m.saveCycleTriggerSettings();
    const add = m.posts.pop();
    assert.strictEqual(add.p, 'cycle/trigger/add', '만들 때는 추가 요청 하나로');
    assert.deepStrictEqual([add.b.condition_index, add.b.after_trigger, add.b.timeout, add.b.target_step_index], [2, 'stop', 7, -1]);
    assert(!('step_index' in add.b));
    // 수정에서 조건을 바꾸면 condition_index를, 안 바꾸면 보내지 않는다
    m.openCycleTriggerModal(0, 1, s2.cycles[0].actions[1]);
    await m.saveCycleTriggerSettings();
    assert(!('condition_index' in m.posts.pop().b), '안 변경한 조건을 전송했다');
    m.openCycleTriggerModal(0, 1, s2.cycles[0].actions[1]);
    m._pickerItems = { trigger: m.conditionPickerItems(s2, 'cycle') };
    m.selectPickerCondition('trigger', 3);
    await m.saveCycleTriggerSettings();
    assert.strictEqual(m.posts.pop().b.condition_index, 3);
    // 전체 실행 만들기: 끝에 붙고 실행 대상 '없음'이 명시된다
    m.addGlobalTrigger();
    await tick();
    m._pickerItems = { 'trigger-block': m.conditionPickerItems(s2, 'wait') };
    m.selectPickerCondition('trigger-block', 4);
    get('trigger-block-target-type').value = 'none';
    await m.saveTriggerSetupModal();
    const seq = m.posts.pop().b.sequence;
    assert.strictEqual(seq.length, FIXTURE.global_sequence.length + 1);
    assert.deepStrictEqual([seq.at(-1).condition_index, seq.at(-1).target_type, seq.at(-1).is_background], [4, 'none', false]);
    // + 새 조건: 만들고 나면 돌아와 그 조건이 골라진다
    m.addGlobalTrigger();
    await tick();
    m.createConditionForTrigger('trigger-block');
    assert.strictEqual(typeof m._afterConditionCreated, 'function');
    get('cond-type').value = 'variable';
    get('cond-var-name').value = 'ready';
    const newIdx = s2.conditions.length;
    m.getAppState = async () => { s2.conditions.push({ cond_type: 'variable', name: '새 조건', var_name: 'ready', var_operator: '==', var_value: 0 }); };
    await m.saveCondition();
    assert.strictEqual(get('trigger-block-cond-select').value, String(newIdx), '새 조건이 선택되지 않았다');
    assert.strictEqual(m._afterConditionCreated, null);
    m.closeTriggerSetupModal();

    // ── F. 저장하지 않은 변경 ──────────────────────────────────────────────
    const f = client(clone(FIXTURE));
    f.openTriggerSetupModal(0);
    context.markOpened(get('trigger-setup-modal'));
    assert.strictEqual(context.isDirty(get('trigger-setup-modal')), false);
    f._pickerItems = { 'trigger-block': f.conditionPickerItems(f.appState, 'wait') };
    f.selectPickerCondition('trigger-block', 3);
    assert.strictEqual(context.isDirty(get('trigger-setup-modal')), true, '조건을 변경했는데 변경된 것으로 안 본다');
    f.selectPickerCondition('trigger-block', 0);
    assert.strictEqual(context.isDirty(get('trigger-setup-modal')), false, '되돌렸는데 변경된 것으로 본다');
    get('trigger-block-kind-bg').checked = true; get('trigger-block-kind-wait').checked = false;
    assert.strictEqual(context.isDirty(get('trigger-setup-modal')), true, '감시 방식을 변경했는데 변경된 것으로 안 본다');
    confirmAnswer = false;
    context.closeTopModalOnEscape();
    await tick();
    assert.strictEqual(confirms.length, 1, 'ESC에서 확인하지 않았다');
    assert.strictEqual(get('trigger-setup-modal').style.display, 'flex');
    confirmAnswer = true;
    await f.requestCloseTriggerSetupModal();
    assert.strictEqual(confirms.length, 2, '취소에서 확인하지 않았다');
    assert.strictEqual(get('trigger-setup-modal').style.display, 'none');
    assert.strictEqual(f.posts.length, 0, '버렸는데 저장했다');

    // ── G. 조건 라이브러리 사용처 · 이름 ─────────────────────────────────────
    const lib = clone(FIXTURE);
    const l = client(lib);
    const before = l.conditionUsageMap(lib)[3].length;
    lib.cycles[1].actions.push({ type: 'trigger', cond_index: 3 }, { type: 'trigger_end' });
    lib.global_sequence.push({ type: 'trigger', condition_index: 3, is_background: false, target_type: 'none' });
    assert.strictEqual(l.conditionUsageMap(lib)[3].length, before + 2, '트리거를 추가했는데 사용처가 안 늘었다');
    lib.cycles[1].actions.splice(-2, 2);
    assert.strictEqual(l.conditionUsageMap(lib)[3].length, before + 1, '트리거를 제외했는데 사용처가 안 줄었다');
    lib.conditions[3].name = '아침 9시(새 이름)';
    assert(l.triggerConditionHtml(lib.conditions[3], 3).includes('아침 9시(새 이름)'), '이름 변경한 것이 트리거에 안 보인다');

    // ── 저장 뒤 포커스: 목록이 다시 그려져도 같은 줄의 새 ✏️로 돌아온다(키보드 사용자) ──────
    {
        const r = client(clone(FIXTURE));
        const oc = 'api.openTriggerSetupModal(1)';
        const fresh = { isConnected: true, focused: 0, focus() { this.focused++; }, getAttribute: k => (k === 'onclick' ? oc : null) };
        const other = { isConnected: true, focused: 0, focus() { this.focused++; }, getAttribute: () => 'api.openTriggerSetupModal(2)' };
        const prevQSA = context.document.querySelectorAll;
        context.document.querySelectorAll = sel => (sel === 'button[aria-label="트리거 수정"]' ? [other, fresh] : prevQSA(sel));
        r._refocusTriggerEdit(oc);
        assert.deepStrictEqual([fresh.focused, other.focused], [1, 0], '저장 뒤 같은 줄의 ✏️로 포커스가 돌아오지 않는다');
        r._refocusTriggerEdit(null);                       // 줄이 옮겨졌거나 새로 만들었으면 찾지 않는다
        assert.strictEqual(fresh.focused, 1);
        context.document.querySelectorAll = prevQSA;
        assert.strictEqual((source.match(/this\._refocusTriggerEdit\(refocus\)/g) || []).length, 2, '두 창의 저장이 포커스를 돌려주지 않는다');
    }

    // ── 화면 계약: 같은 순서의 두 창 · 말 통일 · 좁은 폭에서 한 줄 넘침 없음 ─────────
    for (const [mid, sections] of [['trigger-setup-modal', ['감시할 조건', '감시 방식', '감지되면', '끝까지 감지되지 않으면', '고급 설정']],
                                   ['cycle-trigger-modal', ['감시할 조건', '실행 위치', '감지되면', '끝까지 감지되지 않으면', '고급 설정']]]) {
        const block = html.slice(html.indexOf(`id="${mid}"`));
        let at = 0;
        for (const s of sections) {
            const i = block.indexOf(`>${s}<`, at);
            assert(i > at, `${mid}: '${s}' 묶음이 없거나 순서가 다릅니다`);
            at = i;
        }
    }
    assert(!html.includes('감지 조건 추가') && !html.includes('> 백그라운드 대기'), '옛 말(감지 조건 추가 / 백그라운드 대기)이 남아 있다');
    // Step D: 전체 실행은 실행 흐름(대기 트리거)과 백그라운드 감시를 따로 보여서 단추도 둘로 나뉜다.
    assert.strictEqual((html.match(/onclick="api\.addCycleTrigger\(\)"[^>]*><span class="ui-icon ui-icon-add" aria-hidden="true"><\/span> 트리거 추가</g) || []).length, 1, '사이클 트리거 추가 버튼 이름이 다르다');
    assert(/onclick="api\.addGlobalTrigger\(\)"><span class="ui-icon ui-icon-add" aria-hidden="true"><\/span> 대기 트리거 추가</.test(html), '대기 트리거 추가 버튼이 없다');
    assert(/onclick="api\.addGlobalTrigger\(true\)"><span class="ui-icon ui-icon-add" aria-hidden="true"><\/span> 백그라운드 감시 추가</.test(html), '백그라운드 감시 추가 버튼이 없다');
    assert(/\.trig-line2\s*\{[^}]*overflow-wrap:\s*anywhere/.test(css), '둘째 줄이 넘치면 줄을 변경하지 않는다');
    assert(/\.trig-main\s*\{[^}]*min-width:\s*0/.test(css), '줄이 좁아져도 줄어들지 않는다');
    assert(/#condition-modal\s*\{\s*z-index:\s*1010/.test(css), '+ 새 조건 창이 트리거 창 아래에 깔린다');

    console.log('trigger management tests passed');
})().catch(e => { console.error(e); process.exit(1); });
