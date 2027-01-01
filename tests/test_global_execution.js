// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 전체 실행 화면 (Step D) - 전체 반복 · 실행 흐름 · 백그라운드 감시.
//
//  A. 정보 구조: 요약 표가 없다(실행 흐름이 하나뿐인 원본). 세 구역이 이 순서로 있다. 내부 값(fixed 등)이 안 보인다.
//  B. 백그라운드 감시는 실행 흐름에서 따로 보이고 번호가 없다 - 엔진(_macro_loop)은 그 자리를 건너뛰고 감시는
//     시작할 때 한꺼번에 켜지므로 자리에 뜻이 없다. 옮기면 그 구역이 쓰던 칸에만 다시 채운다(저장 모양 그대로).
//  C. 사이클 줄 둘째 줄과 전체 반복 설명은 엔진의 뜻 그대로(읽을 수 없는 값은 "건너뜀"/"바로 멈춤").
//  D. 찾기: 줄을 숨기지 않고 표시만, n / N, 다음·이전, Esc로 지우기.
//  E. 사이클 추가 창: 40개에서 찾기, 하나 고르면 요청 한 번으로 맨 끝에.
//  F. 사이클 실행 설정 창: 제목·이름, 바꾸지 않고 닫으면 아무것도 안 보낸다, 저장은 요청 한 번.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
const clone = v => JSON.parse(JSON.stringify(v));

// ── 아주 작은 가짜 문서(이 화면이 쓰는 만큼만) ──────────────────────────────
class ClassList {
    constructor() { this.s = new Set(); }
    add(...c) { c.forEach(x => x && this.s.add(x)); }
    remove(...c) { c.forEach(x => this.s.delete(x)); }
    contains(c) { return this.s.has(c); }
    toggle(c, on) { const v = on === undefined ? !this.s.has(c) : !!on; v ? this.s.add(c) : this.s.delete(c); return v; }
    toString() { return [...this.s].join(' '); }
}
let activeElement = null;
class El {
    constructor(tag = 'div', id = '') {
        this.tagName = tag.toUpperCase(); this.id = id; this.children = []; this._html = ''; this.dataset = {};
        this.style = {}; this.attrs = {}; this.classList = new ClassList(); this.hidden = false; this._value = '';
        this.isConnected = true; this.disabled = false; this.open = false; this.title = '';
    }
    get value() { return this._value; }
    set value(v) { this._value = String(v ?? ''); }
    get className() { return this.classList.toString(); }
    set className(v) { this.classList = new ClassList(); this.classList.add(...String(v).split(/\s+/)); }
    set innerHTML(v) { this._html = String(v); this.children = []; }
    get innerHTML() { return this._html + this.children.map(c => c.outerHTML).join(''); }
    set textContent(v) { this._html = String(v); this.children = []; }
    get textContent() { return this._html.replace(/<[^>]+>/g, ''); }
    get outerHTML() { return `<div class="${this.className}" data-index="${this.dataset.index ?? ''}">${this.innerHTML}</div>`; }
    appendChild(c) { this.children.push(c); c.parentElement = this; return c; }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    getAttribute(k) { return this.attrs[k] ?? null; }
    toggleAttribute(k, on) { if (on) this.attrs[k] = ''; else delete this.attrs[k]; if (k === 'disabled') this.disabled = !!on; }
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
    querySelectorAll(sel) {
        if (sel === ':scope > .gx-row') return this.children.filter(c => c.classList.contains('gx-row'));
        if (sel === '.gx-row') return this.children.filter(c => c.classList.contains('gx-row'));
        return [];
    }
    closest() { return null; }
    focus() { activeElement = this; }
    scrollIntoView() { this.scrolled = (this.scrolled || 0) + 1; }
    addEventListener() {}
}
const els = {};
const get = id => (els[id] ||= new El('div', id));
const lists = () => [get('global-action-list'), get('global-bg-list')];
const rowsOf = () => lists().flatMap(l => l.children.filter(c => c.classList.contains('gx-row')));
const document = {
    getElementById: get,
    createElement: tag => new El(tag),
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; },
    querySelectorAll(sel) {
        if (sel === '#global-action-list > .gx-row, #global-bg-list > .gx-row') return rowsOf();
        let m = sel.match(/^\.gx-list > \.gx-row\[data-index="(\d+)"\]$/);
        if (m) return rowsOf().filter(r => r.dataset.index === m[1]);
        if (sel === '#global-cycle-modal-list .gx-pick-row') return [];
        return [];
    },
    get activeElement() { return activeElement; },
    body: {},
};
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Set, Map, WeakMap, window: {}, document,
    location: { origin: 'http://127.0.0.1:8000' } });
// const는 vm 전역 객체에 붙지 않아 다음 실행에서 안 보인다 - 함수 묶음과 같은 한 번의 실행에 넣는다.
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function client(state) {
    const c = Object.create(context.ApiClient.prototype);
    context.api = c;
    c.appState = state;
    c.posts = [];
    c.toasts = [];
    c.post = async (p, b) => { c.posts.push({ p, b: clone(b) }); return { status: 'updated' }; };
    c.getAppState = async () => { c.renderGlobalSequence(c.appState); };
    c.showToast = m => c.toasts.push(m);
    c.reportRequestFailure = async () => {};
    return c;
}

const COND = [
    { cond_type: 'image', name: '로그인 화면', images: ['x'], threshold: 0.85, search_regions: [] },
    { cond_type: 'text', name: '결제 완료 문구', texts: ['결제 완료'], match_mode: 'any', search_regions: [] },
    { cond_type: 'agent', name: '주문서 확인', agent_prompt: '맞나요?', agent_choices: ['예', '아니오'] },
    { cond_type: 'variable', name: '재고 0개', var_name: '재고', var_operator: '==', var_value: 0 },
];
const CYCLES = ['로그인', '상품 검색', '결제', '오류 처리'].map((name, i) => ({ name, actions: [{ action_id: `a${i}` }, { type: 'trigger', cond_index: 0 }, { type: 'trigger_end' }] }));
const C = (i, extra = {}) => Object.assign({ type: 'cycle', cycle_index: i, interval_mode: 'fixed', interval: 0, interval_unit: 's', loop_mode: 'once', loop_count: 1, loop_duration: 60 }, extra);
const W = (ci, extra = {}) => Object.assign({ type: 'trigger', condition_index: ci, is_background: false, target_type: 'none', after_trigger: 'resume', timeout: 10, timeout_unit: 's', not_detected_action: 'skip' }, extra);
const B = (ci, extra = {}) => Object.assign({ type: 'trigger', condition_index: ci, is_background: true, trigger_mode: 'appear', target_type: 'none', after_trigger: 'resume' }, extra);
const state = seq => ({ cycles: clone(CYCLES), conditions: clone(COND), actions: {}, global_sequence: seq, global_settings: { loop_mode: 'count', loop_count: 3 } });

(async () => {
    // ── A. 정보 구조 ────────────────────────────────────────────────────
    assert(!html.includes('global-summary-table') && !source.includes('renderGlobalSequenceSummaryTable'), '옛 요약 표가 남아 있다');
    const tab = html.slice(html.indexOf('id="global-tab"'), html.indexOf('id="flowchart-tab"'));
    const at = s => tab.indexOf(s);
    assert(at('>전체 반복<') > 0 && at('>전체 반복<') < at('>실행 순서 <') && at('>실행 순서 <') < at('>백그라운드 감시 <'), '세 구역(전체 반복 → 실행 순서 → 백그라운드 감시) 순서가 아니다');
    assert(tab.includes('사이클과 대기 트리거가 위에서 아래 순서로 실행됩니다.'));
    assert(!tab.includes('실행 순서 (사이클 및 트리거)'), '옛 제목이 남아 있다');
    assert(/onclick="api\.addGlobalTrigger\(\)"><span class="ui-icon ui-icon-add" aria-hidden="true"><\/span> 대기 트리거 추가</.test(tab) && /onclick="api\.addGlobalTrigger\(true\)"><span class="ui-icon ui-icon-add" aria-hidden="true"><\/span> 백그라운드 감시 추가</.test(tab));
    assert(/id="global-loop-mode"[\s\S]*value="infinite">무한 반복[\s\S]*value="count">횟수 지정[\s\S]*value="duration">시간 지정/.test(tab), '전체 반복 선택지가 변경됐다');

    // ── B. 실행 흐름 / 백그라운드 감시 나누기 ───────────────────────────────
    const seq = [C(0), W(0), B(1, { target_type: 'cycle', target_index: 3 }), C(1, { loop_mode: 'count', loop_count: 3, interval: 1 }), B(2), W(1, { after_trigger: 'break_cycle' }), C(2), W(99)];
    let s = state(seq);
    let c = client(s);
    c.renderGlobalSequence(s);
    const flowRows = get('global-action-list').children, bgRows = get('global-bg-list').children;
    assert.deepStrictEqual(flowRows.map(r => +r.dataset.index), [0, 1, 3, 5, 6, 7], '실행 순서에는 사이클과 대기 트리거만');
    assert.deepStrictEqual(bgRows.map(r => +r.dataset.index), [2, 4], '백그라운드 감시는 따로, 저장 순서대로');
    flowRows.forEach((r, k) => assert(r.innerHTML.includes(`<span class="step-no">${k + 1}</span>`), `실행 순서 번호가 ${k + 1}이 아니다`));
    bgRows.forEach(r => assert(!r.innerHTML.includes('step-no'), '백그라운드 감시에 실행 순서 번호가 붙었다'));
    assert.strictEqual(get('gx-flow-count').textContent, '6개');
    assert.strictEqual(get('gx-bg-count').textContent, '2개');
    const all = [...flowRows, ...bgRows].map(r => r.innerHTML).join('\n');
    assert(!/\bfixed\b|undefined|NaN|\bnull\b|\bonce\b|\bcount\b|\bduration\b|is_background|cycle_index/.test(all.replace(/class="[^"]*"|onclick="[^"]*"|data-[a-z-]+="[^"]*"/g, '')),
        '줄에 내부 값이 보인다');
    // 문제 판정은 Step C와 같다: 없는 조건 · 대기 + 빠져나가기 · 백그라운드 + AI
    const issueOf = i => [...flowRows, ...bgRows].find(r => +r.dataset.index === i).classList.contains('has-issue');
    assert.deepStrictEqual([0, 1, 2, 3, 4, 5, 6, 7].map(issueOf), [false, false, false, false, true, true, false, true]);
    // 옮기기: 구역이 쓰던 칸에만 채운다 - 다른 구역 항목의 자리는 그대로
    const moved = c.globalReorderSection(seq, false, [3, 0, 1, 5, 6, 7]);
    assert.deepStrictEqual(moved.map((it, i) => (it === seq[2] || it === seq[4]) ? `B@${i}` : seq.indexOf(it)), [3, 0, 'B@2', 1, 'B@4', 5, 6, 7]);
    const movedBg = c.globalReorderSection(seq, true, [4, 2]);
    assert.deepStrictEqual(movedBg.map(it => seq.indexOf(it)), [0, 1, 4, 3, 2, 5, 6, 7], '백그라운드 감시끼리만 변경돼야 한다');
    assert.strictEqual(c.globalReorderSection(seq, false, [0, 1]), null, '항목 수가 다르면 저장하지 않는다');
    // ⋯ 위로/아래로: 요청 한 번
    await c.moveGlobalItem(3, -1);
    assert.strictEqual(c.posts.length, 1);
    assert.deepStrictEqual(c.posts[0].b.sequence.map(it => it.type + (it.is_background ? 'B' : '') + (it.cycle_index ?? it.condition_index)),
        ['cycle0', 'cycle1', 'triggerB1', 'trigger0', 'triggerB2', 'trigger1', 'cycle2', 'trigger99']);
    c.posts = [];
    await c.moveGlobalItem(4, -1);     // 백그라운드 감시 두 번째를 위로
    assert.deepStrictEqual(c.posts[0].b.sequence.map(it => it.is_background ? `B${it.condition_index}` : '.'), ['.', '.', 'B2', '.', 'B1', '.', '.', '.']);

    // ── C. 사이클 줄 · 전체 반복 문장(엔진의 뜻) ────────────────────────────
    const info = it => c.globalCycleItemInfo(it, s);
    assert.strictEqual(info(C(0)).summary, '1회 실행 · 대기 없음');
    assert.strictEqual(info({ type: 'cycle', cycle_index: 0 }).summary, '1회 실행 · 대기 없음', '칸이 없으면 엔진 기본(1회·대기 0)');
    assert.strictEqual(info(C(1, { loop_mode: 'count', loop_count: 3, interval: 1 })).summary, '3회 실행 · 실행 후 1초 대기');
    assert.strictEqual(info(C(1, { loop_mode: 'duration', loop_duration: 5, loop_duration_unit: 'm', interval_mode: 'random', interval_min: 0.5, interval_max: 1.5 })).summary,
        '5분 동안 반복 · 실행 후 0.5초~1.5초 무작위 대기');
    assert.strictEqual(info(C(0, { interval: 0, var_edit_name: '재고', var_edit_operator: '-', var_edit_value: 1 })).summary, '1회 실행 · 대기 없음 · 변수 ‘재고’ - 1');
    assert.strictEqual(info(C(0, { interval_mode: 'expr', interval_expression: '1' })).summary, '1회 실행 · 실행 후 fx 수식으로 정한 대기');
    assert.strictEqual(info(C(0, { loop_mode: 'count', loop_count: 2.5 })).summary.split(' · ')[0], '3회 실행', '엔진은 2.5회를 3번 돈다');
    assert.strictEqual(info(C(0, { loop_mode: 'count', loop_count: '4' })).summary.split(' · ')[0], '4회 실행');
    for (const [bad, why] of [[{ loop_mode: 'count', loop_count: 0 }, '반복 횟수'], [{ loop_mode: 'count', loop_count: null }, '반복 횟수'],
        [{ loop_mode: 'duration', loop_duration: -1 }, '반복 시간'], [{ loop_mode: 'weird' }, '반복 방식'], [{ loop_mode: null }, '반복 방식'],
        [{ interval: 'abc' }, '대기 시간'], [{ interval: null }, '대기 시간'], [{ interval_mode: null }, '대기 방식'], [{ cycle_index: 9 }, '사이클이 없어']]) {
        const r = info(C(0, bad));
        assert(r.issues.length && r.issues[0].includes(why) && r.issues[0].includes('건너뜁니다'), `${JSON.stringify(bad)}: 엔진은 건너뛰는데 문제로 안 보인다`);
    }
    assert.strictEqual(info(C(0, { interval: -3 })).summary, '1회 실행 · 대기 없음', '음수 대기는 엔진이 0으로 깎는다');
    // 건너뛰는 항목의 줄 둘째 줄은 이유를 보인다(반쪽 요약 아님)
    s = state([C(0, { loop_mode: 'count', loop_count: 0 })]); c = client(s); c.renderGlobalSequence(s);
    assert(/trig-line2[^>]*>반복 횟수가 잘못돼 실행할 때 이 항목을 건너뜁니다</.test(get('global-action-list').children[0].innerHTML), '건너뛰는 이유가 둘째 줄에 없다');
    s = state(seq); c = client(s);
    const rep = gs => c.globalRepeatInfo(gs);
    assert(rep({ loop_mode: 'infinite' }).text.includes('중지할 때까지'));
    assert(rep({ loop_mode: 'count', loop_count: 3 }).text.includes('3회 실행하고 정지합니다') && rep({ loop_mode: 'count', loop_count: 3 }).note.includes('횟수가 초기화됩니다'));
    assert(rep({ loop_mode: 'duration', loop_duration: 30, loop_duration_unit: 'm' }).text.includes('30분 뒤에 정지합니다'));
    assert(rep({ loop_mode: 'duration', loop_duration: 30, loop_duration_unit: 'm' }).note.includes('일시정지한 시간은 제외하고'));
    for (const gs of [{ loop_mode: 'count', loop_count: 0 }, { loop_mode: 'count', loop_count: 'x' }, { loop_mode: 'duration', loop_duration: 0 }, { loop_mode: 'weird' }]) {
        assert(rep(gs).problem.includes('바로 정지합니다'), `${JSON.stringify(gs)}: 엔진은 시작하자마자 정지하는데 경고가 없다`);
    }

    // ── D. 찾기 ─────────────────────────────────────────────────────────
    s = state(seq); c = client(s); c.renderGlobalSequence(s);
    get('gx-find-input').value = '결제';
    c.onGlobalFindInput();
    let rows = rowsOf();
    assert.strictEqual(rows.length, 8, '찾기가 줄을 숨겼다');
    const hits = rows.filter(r => r.classList.contains('is-find-match')).map(r => +r.dataset.index);
    assert.deepStrictEqual(hits, [5, 6, 2], '조건 이름·사이클 이름으로 찾지 못한다(백그라운드 감시도 함께, 화면 순서대로)');
    const enter = shiftKey => c.onGlobalFindKey({ key: 'Enter', shiftKey, preventDefault() {}, stopPropagation() {}, target: get('gx-find-input') });
    assert.strictEqual(get('gx-find-count').textContent, '1 / 3');
    enter(false);
    assert.strictEqual(get('gx-find-count').textContent, '2 / 3');
    assert(rows.find(r => +r.dataset.index === 6).classList.contains('is-find-current') && rows.find(r => +r.dataset.index === 6).scrolled);
    enter(false); enter(false);
    assert.strictEqual(get('gx-find-count').textContent, '1 / 3', '끝에서 다음은 처음으로');
    enter(true);
    assert.strictEqual(get('gx-find-count').textContent, '3 / 3', 'Shift+Enter는 이전');
    c.onGlobalFindKey({ key: 'ArrowUp', preventDefault() {}, stopPropagation() {}, target: get('gx-find-input') });
    assert.strictEqual(get('gx-find-count').textContent, '2 / 3', '↑는 이전');
    c.renderGlobalSequence(s);      // 다시 그려져도 보던 결과를 지킨다
    assert.strictEqual(get('gx-find-count').textContent, '2 / 3');
    get('gx-find-input').value = '백그라운드 감시';
    c.onGlobalFindInput();
    assert.strictEqual(get('gx-find-count').textContent, '1 / 2', '종류로도 찾는다');
    get('gx-find-input').value = 'ocr';
    c.onGlobalFindInput();
    assert.strictEqual(get('gx-find-count').textContent, '1 / 2', '조건 종류(OCR)로도 찾는다');
    c.onGlobalFindKey({ key: 'Escape', preventDefault() {}, stopPropagation() {}, target: get('gx-find-input') });
    assert.strictEqual(get('gx-find-input').value, '');
    assert.strictEqual(rowsOf().filter(r => r.classList.contains('is-find-match')).length, 0, 'Esc가 표시를 삭제하지 않았다');

    // ── 빈 상태 · 많은 항목 ─────────────────────────────────────────────
    s = state([]); c = client(s); c.renderGlobalSequence(s);
    assert(get('global-action-list').innerHTML.includes('실행 순서가 비어 있습니다') && get('global-action-list').innerHTML.includes('api.openGlobalCycleModal()'));
    assert(get('global-bg-list').innerHTML.includes('백그라운드 감시가 없습니다') && get('global-bg-list').innerHTML.includes('api.addGlobalTrigger(true)'));
    assert(get('gx-flow-panel').classList.contains('is-empty') && get('gx-find').hidden, '빈 화면에 찾기 칸·머리 버튼이 남는다');
    const many = [];
    for (let i = 0; i < 64; i++) many.push(i % 4 === 3 ? B(i % 2) : i % 4 === 2 ? W(i % 2) : C(i % 4));
    s = state(many); c = client(s);
    const t0 = Date.now();
    c.renderGlobalSequence(s);
    assert.strictEqual(rowsOf().length, 64);
    assert(Date.now() - t0 < 1000, '64개를 그리는 데 너무 오래 걸린다');

    // ── E. 사이클 추가 창 ───────────────────────────────────────────────
    s = state([C(0)]);
    s.cycles = Array.from({ length: 40 }, (_, i) => ({ name: i % 10 === 0 ? `결제 흐름 ${i}` : `사이클 ${i}`, actions: i === 5 ? [] : [{ action_id: 'a' }, { type: 'trigger', cond_index: 0 }, { type: 'trigger_end' }] }));
    c = client(s);
    get('global-cycle-modal').style.display = 'none';
    c.openGlobalCycleModal();
    assert.strictEqual(get('global-cycle-modal').style.display, 'flex');
    assert.strictEqual((get('global-cycle-modal-list').innerHTML.match(/class="gx-pick-row"/g) || []).length, 40);
    assert.strictEqual(get('gx-cycle-count').textContent, '40개');
    assert(get('global-cycle-modal-list').innerHTML.includes('액션 1개 · 트리거 1개 · 실행 순서에 1번 있음'), '사이클 0의 정보가 안 보인다');
    assert(get('global-cycle-modal-list').innerHTML.includes('비어 있음 (액션 없음)'), '빈 사이클 표시가 없다');
    get('gx-cycle-search').value = '결제';
    c.renderGlobalCyclePicker();
    assert.strictEqual((get('global-cycle-modal-list').innerHTML.match(/class="gx-pick-row"/g) || []).length, 4);
    assert.strictEqual(get('gx-cycle-count').textContent, '4 / 40개');
    await c.addGlobalCycle(20);
    assert.strictEqual(c.posts.length, 1, '사이클 하나 추가가 요청 여러 번(실행 취소 여러 번)이 됐다');
    const added = c.posts[0].b.sequence;
    assert.strictEqual(added.length, 2);
    assert.deepStrictEqual(added[1], { type: 'cycle', cycle_index: 20, interval_mode: 'fixed', interval: 0, interval_unit: 's', loop_mode: 'once', loop_count: 1, loop_duration: 60 },
        '추가하는 항목 모양이 예전과 다르다');
    assert.strictEqual(get('global-cycle-modal').style.display, 'none');

    // ── F. 사이클 실행 설정 창 ──────────────────────────────────────────
    const fsrc = source.slice(source.indexOf('    openCycleStepModal(cycleIdx, stepIdx, isGlobal = false) {'), source.indexOf('    setVariableEditFields(prefix, item = {}) {'));
    assert(fsrc.includes("titleEl.textContent = this._stepModalFromHome ? '이 부분 반복·대기' : '사이클 실행 설정'") && !fsrc.includes('전체 실행 순서 #'), '창 제목이 객체 뜻과 맞지 않다');
    assert(/varAdvanced\.open = !!\(isGlobal && step\.var_edit_name\)/.test(fsrc), '변수 조작을 사용하는 항목은 고급 설정이 펼쳐져야 한다');
    assert(/\.step-props\.is-global \.step-sec\.status-success \{ order: 1; \}/.test(css) && /\.step-props\.is-global \.step-sec\.status-info \{ order: 2; \}/.test(css),
        '전체 실행에서는 반복 → 실행 후 대기 순서여야 한다');
    assert(html.includes('<details id="step-var-advanced"'), '변수 조작이 고급 설정에 없다');
    const saveSrc = source.slice(source.indexOf('    async saveCycleStep() {'), source.indexOf('    onStepIntervalModeChange() {'));
    assert.strictEqual((saveSrc.match(/this\.post\(/g) || []).length, 2, '저장은 경우마다 요청 한 번이어야 한다(실행 취소 한 번)');
    assert(/refocus = `api\.openCycleStepModal\(\$\{idx\}, null, true\)`/.test(saveSrc), '저장 뒤 ⚙️로 초점이 돌아가지 않는다');

    // ── 트리거 연결 ─────────────────────────────────────────────────────
    c = client(state([C(0)]));
    let drafted = null;
    c._fillTriggerSetupModal = (item, create) => { drafted = { item: clone(item), create }; };
    c.toggleConditionPicker = () => {};
    c.addGlobalTrigger(true);
    assert.deepStrictEqual(drafted, { item: { type: 'trigger', condition_index: null, is_background: true, target_type: 'none' }, create: true });
    c.addGlobalTrigger();
    assert.strictEqual(drafted.item.is_background, false);

    // 창 이름은 화면의 두 구역과 같다 - 감시 방식을 바꾸면 따라 바뀐다(저장 칸은 그대로)
    const title = () => get('trigger-block-title').textContent;
    get('trigger-block-kind-bg').checked = true;
    c._setTriggerEditorHead('trigger-block', true);
    assert.strictEqual(title(), '백그라운드 감시 추가');
    get('trigger-block-kind-bg').checked = false;
    c._setTriggerEditorHead('trigger-block', false);
    assert.strictEqual(title(), '대기 트리거 수정');
    const kindChange = source.slice(source.indexOf('    onTriggerBlockKindChange() {'), source.indexOf('    onTriggerBlockKindChange() {') + 400);
    assert(kindChange.includes("this._setTriggerEditorHead('trigger-block', !!this._seqTriggerCreate);"), '창 안에서 감시 방식을 변경해도 이름이 안 변경된다');
    c._setTriggerEditorHead('trigger', true);
    assert.strictEqual(get('cycle-trigger-title').textContent, '사이클 트리거 추가', '사이클 트리거 창 이름이 변경됐다');
    // 찾기 칸 이름이 실제로 찾는 범위(실행 흐름 + 백그라운드 감시)와 같다
    const findTag = tab.slice(tab.indexOf('id="gx-find-input"'), tab.indexOf('>', tab.indexOf('id="gx-find-input"')));
    assert(/placeholder="실행 순서·백그라운드 감시에서 찾기/.test(findTag) && /aria-label="실행 순서와 백그라운드 감시에서 찾기"/.test(findTag), '찾기 칸 이름이 찾는 범위와 다르다');

    // ── 끌어 옮기기 표시(파란 끼움선) ────────────────────────────────────
    assert(/ghostClass: 'gx-drop-ghost'/.test(source), '끌 때 끼움선 클래스를 사용하지 않는다');
    assert(/\.gx-list > \.gx-row\.gx-drop-ghost::before \{[^}]*background: var\(--accent-blue\)/.test(css), '끼움선이 파랗지 않다');
    assert(/\.gx-list > \.gx-row\.gx-drop-ghost > \* \{ display: none; \}/.test(css));

    console.log('global execution tests passed');
})().catch(e => { console.error(e); process.exit(1); });
