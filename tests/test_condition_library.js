// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 조건 라이브러리 (frontend/main.js, Step B)
//
//  - 6가지 종류가 한 표에 저장 순서대로 나온다. 검색·필터·개수·빈 화면 안내.
//  - 사용처: 사이클 트리거 · 전체 실행(대기·백그라운드) · 액션 재시도 · 옛 형식 감시. 40곳짜리도.
//  - 삭제: 확인 창이 보여 주는 영향 = 서버가 실제로 정리하는 것(같은 고정 데이터로
//    tests/test_condition_library_delete.py가 서버 쪽을 본다). 취소하면 아무것도 안 보낸다.
//  - 설정에서 꺼 둔 시간·신호는 새로 못 만들지만, 이미 만든 것은 보이고 고칠 수 있다.
//  - 200개 규모에서 그리기·검색·필터 시간.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { performance } = require('perf_hooks');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'condition_library_state.json'), 'utf8'));
const clone = v => JSON.parse(JSON.stringify(v));

const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {},
    location: { origin: 'http://127.0.0.1:8000' } });
vm.runInContext(`${source.slice(source.indexOf('function esc('), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

// ── 가짜 문서 ─────────────────────────────────────────────────────────────
let focused = null;
function fakeEl(id) {
    const listeners = {};
    return {
        id, value: '', innerHTML: '', textContent: '', innerText: '', style: {}, dataset: {}, hidden: false,
        open: false, children: [], attrs: {}, isConnected: true, className: '',
        setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k] ?? null; },
        focus() { focused = this; }, appendChild(c) { this.children.push(c); },
        addEventListener(t, fn) { (listeners[t] ||= []).push(fn); },
        removeEventListener(t, fn) { listeners[t] = (listeners[t] || []).filter(f => f !== fn); },
        fire(t, ev = {}) { (listeners[t] || []).slice().forEach(fn => fn(ev)); },
        querySelector: () => null, querySelectorAll: () => [], contains: () => false, scrollIntoView() {},
    };
}
// 조건 표: innerHTML의 data-cidx마다 줄 객체를 만들어 숨김 상태를 기억한다.
function fakeLibrary() {
    const list = fakeEl('condition-library');
    let html = '', rows = [], head = null, empty = null;
    Object.defineProperty(list, 'innerHTML', {
        get: () => html,
        set: v => {
            html = v;
            rows = [...v.matchAll(/class="lib-row cond-row[^"]*" role="row" data-cidx="(\d+)"/g)]
                .map(m => ({ dataset: { cidx: m[1] }, hidden: false }));
            head = v.includes('cond-headrow') ? { hidden: false } : null;
            empty = v.includes('id="cond-lib-empty"') ? { hidden: true, innerHTML: '' } : null;
        },
    });
    list.querySelectorAll = sel => (sel === '.cond-row[data-cidx]' ? rows : []);
    list.querySelector = sel => (sel === '.cond-headrow' ? head : sel === '#cond-lib-empty' ? empty : null);
    list.visible = () => rows.filter(r => !r.hidden).map(r => Number(r.dataset.cidx));
    list.empty = () => empty;
    return list;
}

function client(state, settings = { enable_schedule: true, enable_signal: true }) {
    const elements = { 'condition-library': fakeLibrary() };
    context.document = {
        getElementById: id => (elements[id] ||= fakeEl(id)),
        createElement: () => fakeEl('new'),
        querySelector: () => null,
        querySelectorAll: () => [],
        addEventListener() {},
        activeElement: null,
    };
    const c = Object.create(context.ApiClient.prototype);
    c.appState = state;
    c.appSettings = settings;
    c.posts = [];
    c.toasts = [];
    c.undos = [];
    c.post = async (p, b) => { c.posts.push({ p, b }); return p === 'condition/delete' ? { status: 'deleted', removed_triggers: 0, disabled_retries: 0 } : {}; };
    c.getAppState = async () => {};
    c.showToast = (m, opt) => c.toasts.push({ m, opt });
    c.undo = scope => c.undos.push(scope);
    c.reportRequestFailure = async () => {};
    c.el = id => context.document.getElementById(id);
    c.setFilter = (q = '', type = '', usage = '') => {
        c.el('cond-lib-search').value = q; c.el('cond-lib-type').value = type; c.el('cond-lib-usage').value = usage;
        c.applyConditionFilters();
        return c.el('condition-library').visible();
    };
    return c;
}

// ── 1. 6가지 종류가 한 표에, 저장 순서대로 ─────────────────────────────────
function testRendersAllTypesInOrder() {
    const state = clone(FIXTURE);
    const c = client(state);
    c.renderConditionList(state);
    const html = c.el('condition-library').innerHTML;
    assert.deepStrictEqual(c.el('condition-library').visible(), [0, 1, 2, 3, 4, 5, 6, 7], '저장 순서 그대로 다 보이지 않는다');
    for (const label of ['이미지', 'OCR', '변수', '시간', '프로그램 신호', 'AI 판단']) {
        assert(html.includes(`</span>${label}</span>`), `${label} 종류 칩이 없다`);
    }
    assert.strictEqual(c.el('cond-lib-count').textContent, '8개 조건');
    assert(html.includes('>6곳</button>') && html.includes('>2곳</button>') && html.includes('>1곳</button>'), '사용처 개수가 안 보인다');
    assert.strictEqual((html.match(/class="cond-unused">미사용</g) || []).length, 4, '미사용 표시 개수');
    // 문제 배지는 실제로 고장 난 조건(5: AI 판단 + 백그라운드, 6: 이미지 없음)에만
    const rows = c.conditionLibraryRows(state);
    assert.deepStrictEqual(clone(rows.filter(r => r.issues.length).map(r => r.idx)), FIXTURE.expected.issues);
    assert((html.match(/class="cond-issue"/g) || []).length === 2);
    assert(rows[5].issues.join(' ').includes('백그라운드'), 'AI 판단 + 백그라운드의 이유가 다르다');
    // 사람 말 요약과 영역(크기만, 좌표는 툴팁)
    assert.strictEqual(rows[0].summary, '이미지 1개 · 유사도 0.85 · 영역 1 · 1406 × 750');
    assert(rows[0].tip.includes('(100, 200) – (1506, 950)'), '좌표가 툴팁에 없다');
    assert(!rows[0].summary.includes('100, 200'), '좌표가 줄에 그대로 보인다');
    assert.strictEqual(rows[1].summary, '‘완료’, ‘확인’ 중 하나 · 전체 화면');
    assert.strictEqual(rows[2].summary, 'ready = 1');
    assert.strictEqual(rows[3].summary, '매일 09:00:00');
    assert.strictEqual(rows[4].summary, '‘백업완료’ 완료됐을 때');
    assert.strictEqual(rows[5].summary, '결제가 끝났나요? → 예 / 아니오');
    // 옛 표·하위 탭을 그리는 함수는 없다
    assert.strictEqual(typeof c.renderConditionSummaryTable, 'undefined', '옛 요약 표가 남아 있다');
}

// ── 2. 검색·필터·개수·빈 화면 ───────────────────────────────────────────────
function testSearchAndFilters() {
    const state = clone(FIXTURE);
    const before = clone(state.conditions);
    const c = client(state);
    c.renderConditionList(state);
    assert.deepStrictEqual(c.setFilter('백업'), [4], '신호 이름으로 못 찾는다');
    assert.deepStrictEqual(c.setFilter('끝났나요'), [5], 'AI 질문으로 못 찾는다');
    assert.deepStrictEqual(c.setFilter('ready'), [2], '변수 이름으로 못 찾는다');
    assert.deepStrictEqual(c.setFilter('09:00'), [3], '시각으로 못 찾는다');
    assert.deepStrictEqual(c.setFilter('미사용'), [7], 'OCR 텍스트로 못 찾는다');
    assert.deepStrictEqual(c.setFilter('ocr'), [1, 7], '종류 이름으로 못 찾는다');
    assert.deepStrictEqual(c.setFilter('로그인 버튼'), [0], '여러 단어 검색');
    assert.strictEqual(c.el('cond-lib-count').textContent, '1 / 8개 조건');
    assert.deepStrictEqual(c.setFilter('없는말'), []);
    assert(c.el('condition-library').empty().innerHTML.includes('조건을 찾지 못했습니다.'));
    assert(c.el('condition-library').empty().innerHTML.includes('검색 삭제'));
    assert.strictEqual(c.el('condition-library').empty().hidden, false);

    assert.deepStrictEqual(c.setFilter('', 'signal'), [4]);
    assert.deepStrictEqual(c.setFilter('', '', 'used'), [0, 1, 2, 5]);
    assert.deepStrictEqual(c.setFilter('', '', 'unused'), [3, 4, 6, 7]);
    assert.deepStrictEqual(c.setFilter('', '', 'issue'), [5, 6]);
    assert.deepStrictEqual(c.setFilter('', 'image', 'unused'), [6]);
    assert.deepStrictEqual(c.setFilter('', 'time', 'used'), []);
    const empty = c.el('condition-library').empty().innerHTML;
    assert(empty.includes('이 필터에 맞는 조건이 없습니다.') && empty.includes('필터 초기화'));
    assert.strictEqual(c.el('cond-lib-count').textContent, '0 / 8개 조건');
    c.resetConditionFilters();
    assert.deepStrictEqual(c.el('condition-library').visible().length, 8, '필터 초기화가 다 되돌리지 않는다');
    c.setFilter('백업'); c.clearConditionSearch();
    assert.deepStrictEqual(c.el('condition-library').visible().length, 8, '검색 삭제가 다 되돌리지 않는다');
    // 검색·필터는 보기만 바꾼다
    assert.deepStrictEqual(state.conditions, before, '검색·필터가 저장된 조건을 변경했다');
    assert.strictEqual(c.posts.length, 0, '검색·필터가 서버에 무언가를 전송했다');

    const none = client({ conditions: [], cycles: [], actions: {} });
    none.renderConditionList(none.appState);
    const html = none.el('condition-library').innerHTML;
    assert(html.includes('조건이 없습니다') && html.includes('+ 첫 조건 만들기'), '조건이 없을 때 안내가 없다');
    assert.strictEqual(none.el('cond-lib-count').textContent, '');
}

// ── 3. 사용처 ────────────────────────────────────────────────────────────
function testUsage() {
    const state = clone(FIXTURE);
    const c = client(state);
    const map = c.conditionUsageMap(state);
    assert.deepStrictEqual(clone(map.map(u => u.length)), FIXTURE.expected.uses);
    assert.deepStrictEqual(clone(map[0].map(u => u.kind).sort()), ['background', 'cycle', 'cycle', 'foreground', 'legacy', 'retry']);
    const cyc = map[0].find(u => u.kind === 'cycle' && u.cycleIdx === 0);
    assert.strictEqual(cyc.before, '확인 누르기', '트리거 뒤 첫 액션(사이클 화면의 "연결된 액션")과 다르다');
    assert.strictEqual(map[0].find(u => u.kind === 'cycle' && u.cycleIdx === 1).before, '저장');

    c.openConditionUsage(0);
    const body = c.el('cond-usage-body').innerHTML;
    for (const g of ['사이클 · 2', '전체 실행 · 2', '재시도 · 1', '기타 · 1']) assert(body.includes(g), `${g} 묶음이 없다`);
    assert.strictEqual((body.match(/>이동<\/button>/g) || []).length, 5, '실행되지 않는 옛 감시에는 [이동]이 없어야 한다');
    assert(c.el('cond-usage-title').textContent.includes('6곳'));
    assert.strictEqual(c.el('cond-usage-modal').style.display, 'flex');
    c.closeConditionUsage();
    assert.strictEqual(c.el('cond-usage-modal').style.display, 'none');
}

function stateWith40Uses() {
    const cycles = Array.from({ length: 10 }, (_, i) => ({ name: `사이클 ${i + 1}`,
        actions: [0, 1, 2].flatMap(() => [{ type: 'trigger', cond_index: 0 }, { type: 'trigger_end' }]) }));
    const actions = {};
    for (let i = 0; i < 6; i++) actions[`r${i}`] = { id: `r${i}`, name: `재시도 ${i}`, type: 'single', retry_enabled: true, retry_cond_index: 0 };
    return { conditions: [{ cond_type: 'variable', name: '많이 사용하는 조건', var_name: 'v', var_operator: '==', var_value: 1 }],
        cycles, actions, action_order: Object.keys(actions),
        global_sequence: [{ type: 'trigger', condition_index: 0, is_background: false }, { type: 'trigger', condition_index: 0, is_background: true },
            { type: 'trigger', condition_index: 0, is_background: true }, { type: 'trigger', condition_index: 0, is_background: false }] };
}

async function testFortyUsages() {
    const state = stateWith40Uses();
    const c = client(state);
    assert.strictEqual(c.conditionUsageMap(state)[0].length, 40);
    c.renderConditionList(state);
    assert(c.el('condition-library').innerHTML.includes('>40곳</button>'));
    const impact = c.conditionDeleteImpact(state, 0);
    assert.deepStrictEqual([impact.cycle, impact.foreground, impact.background, impact.retry, impact.triggers], [30, 2, 2, 6, 34]);
    const pending = c.confirmConditionDelete(0, impact);
    const body = c.el('cond-delete-body').innerHTML;
    assert(body.includes('영향 40개 보기'), '많을 때 접는 버튼이 없다');
    assert(/<div class="cond-impact-detail" hidden>/.test(body), '40곳 목록이 처음부터 펼쳐져 있다');
    assert(body.includes('사이클 트리거 30개') && body.includes('전체 실행 트리거 4개 (대기 2 · 백그라운드 2)') && body.includes('액션 재시도 6개'));
    c.el('cond-delete-cancel').fire('click');
    assert.strictEqual(await pending, false);
}

// ── 4. 삭제 ──────────────────────────────────────────────────────────────
async function testDelete() {
    const state = clone(FIXTURE);
    const c = client(state);
    for (const [idx, exp] of Object.entries(FIXTURE.expected.delete)) {
        const impact = c.conditionDeleteImpact(state, Number(idx));
        for (const k of ['cycle', 'foreground', 'background', 'retry', 'legacy']) assert.strictEqual(impact[k], exp[k], `조건 ${idx}의 ${k}`);
        // 화면이 말하는 "트리거 N개 · 재시도 M개" = 서버가 돌려줄 removed_triggers · disabled_retries
        assert.strictEqual(impact.triggers, exp.removed_triggers, `조건 ${idx}: 트리거 수가 서버와 다르다`);
        assert.strictEqual(impact.retry, exp.disabled_retries, `조건 ${idx}: 재시도 수가 서버와 다르다`);
    }

    // 확인 창 내용과 버튼
    let pending = c.confirmConditionDelete(0, c.conditionDeleteImpact(state, 0));
    let body = c.el('cond-delete-body').innerHTML;
    assert(body.includes('사이클 트리거 2개') && body.includes('전체 실행 트리거 2개 (대기 1 · 백그라운드 1)'));
    assert(body.includes('액션 재시도 1개') && body.includes('이전 형식 백그라운드 감시 1개'));
    assert(!body.includes('영향 6개 보기'), '적을 때는 접지 않는다');
    assert.strictEqual(c.el('cond-delete-ok').textContent, '조건과 연결 항목 삭제');
    assert.strictEqual(focused, c.el('cond-delete-cancel'), '삭제하는 창은 취소에서 시작해야 한다');
    // Esc는 취소
    c.el('cond-delete-modal').fire('keydown', { key: 'Escape', preventDefault() {}, stopPropagation() {} });
    assert.strictEqual(await pending, false);
    assert.strictEqual(c.el('cond-delete-modal').style.display, 'none');

    pending = c.confirmConditionDelete(7, c.conditionDeleteImpact(state, 7));
    assert.strictEqual(c.el('cond-delete-ok').textContent, '조건 삭제');
    assert(c.el('cond-delete-body').innerHTML.includes('어디에서도 사용하지 않습니다'));
    c.el('cond-delete-ok').fire('click');
    assert.strictEqual(await pending, true);

    // 취소하면 아무것도 안 보내고 아무것도 안 바뀐다
    const before = clone(state);
    c.confirmConditionDelete = async () => false;
    await c.deleteCondition(0);
    assert.strictEqual(c.posts.length, 0, '취소했는데 삭제를 전송했다');
    assert.deepStrictEqual(state, before, '취소했는데 상태가 변경됐다');

    // 확인하면 그 번호로 보내고, [되돌리기]가 달린 알림 - 누르면 이 탭의 실행 취소
    c.confirmConditionDelete = async () => true;
    await c.deleteCondition(1);
    assert.deepStrictEqual(clone(c.posts), [{ p: 'condition/delete', b: { index: 1 } }]);
    const toast = c.toasts.pop();
    assert(toast.m.includes('‘완료 글자’ 조건을 삭제했습니다'));
    assert.strictEqual(toast.opt.actionLabel, '실행 취소');
    toast.opt.onAction();
    assert.deepStrictEqual(clone(c.undos), ['condition']);
}

// ── 5. 꺼 둔 시간·신호 ─────────────────────────────────────────────────────
function testDisabledTypes() {
    const state = clone(FIXTURE);
    const c = client(state, {});
    c.renderConditionCreateMenu();
    const menu = c.el('cond-create-menu').innerHTML;
    for (const t of ['time', 'signal']) {
        assert(new RegExp(`data-type="${t}" disabled aria-disabled="true"`).test(menu), `${t}가 꺼져 있는데 선택할 수 있다`);
        assert(menu.includes(`data-settings-for="${t}"`), `${t}에 설정 열기가 없다`);
    }
    for (const t of ['image', 'text', 'variable', 'agent']) {
        assert(new RegExp(`data-type="${t}" onclick`).test(menu), `${t}를 선택할 수 없다`);
    }
    assert(menu.includes('화면과 상태') && menu.includes('시간과 외부 신호'));
    let opened = null;
    c.openConditionModal = (...a) => { opened = a; };
    c.createConditionOfType('time');
    assert.strictEqual(opened, null, '꺼 둔 시간 조건 만들기 창이 열렸다');
    c.createConditionOfType('image');
    assert.strictEqual(opened[2], 'image');
    // 이미 만든 시간·신호 조건은 그대로 보인다(고치기 버튼 포함)
    c.renderConditionList(state);
    const html = c.el('condition-library').innerHTML;
    assert(html.includes('data-cidx="3"') && html.includes('data-cidx="4"'));
    assert(html.includes('api.openEditConditionModal(3)') && html.includes('api.openEditConditionModal(4)'));
    assert(html.includes('api.sendSignalNow(4)'), '신호 조건의 지금 바로 전송이 사라졌다');

    const on = client(state);
    on.renderConditionCreateMenu();
    assert(!on.el('cond-create-menu').innerHTML.includes('disabled'), '켜 두었는데 차단돼 있다');
}

// ── 6. 줄 누르기: 버튼·메뉴에서 온 누름은 줄로 올라가지 않는다 ─────────────────
function testRowClick() {
    const c = client(clone(FIXTURE));
    const calls = [];
    c.openEditConditionModal = i => calls.push(i);
    c.onConditionRowClick({ target: { closest: () => null } }, 2);
    c.onConditionRowClick({ target: { closest: sel => (sel.includes('button') ? {} : null) } }, 3);
    assert.deepStrictEqual(calls, [2], '버튼에서 온 누름도 수정 창을 열었다');
}

// ── 7. 200개 ────────────────────────────────────────────────────────────
function scaleState() {
    const types = ['image', 'text', 'variable', 'time', 'signal', 'agent'];
    const conditions = Array.from({ length: 200 }, (_, i) => {
        const t = types[i % 6];
        const name = i % 17 === 0 ? `아주 긴 한국어 조건 이름 ${i} — 로그인 화면의 확인 버튼이 다시 나타나는지 대기`
            : i % 13 === 0 ? `Very long English condition name ${i} waiting for the checkout confirmation dialog` : `조건 ${t} ${i}`;
        const base = { cond_type: t, name };
        if (t === 'image') return { ...base, images: i % 50 === 0 ? [] : ['iVBORw0KGgo' + 'A'.repeat(4000) + i], threshold: 0.8, search_regions: i % 4 ? [[0, 0, 640, 480]] : [] };
        if (t === 'text') return { ...base, texts: i % 49 === 1 ? [] : [`텍스트${i}`, 'OK'], search_regions: [] };
        if (t === 'variable') return { ...base, var_name: `v${i}`, var_operator: '>=', var_value: i };
        if (t === 'time') return { ...base, time_mode: 'daily', scheduled_time: '09:00:00' };
        if (t === 'signal') return { ...base, signal_name: `신호${i}`, signal_expect: 'ok' };
        return { ...base, agent_prompt: `질문 ${i}?`, agent_choices: ['예', '아니오'] };
    });
    const s40 = stateWith40Uses();
    const cycles = s40.cycles.map(cy => ({ ...cy, actions: cy.actions.map(st => (st.type === 'trigger' ? { ...st, cond_index: 2 } : st)) }));
    for (let i = 0; i < 60; i++) cycles.push({ name: `추가 ${i}`, actions: [{ type: 'trigger', cond_index: (i * 7) % 120 }, { type: 'trigger_end' }] });
    const actions = Object.fromEntries(Object.entries(s40.actions).map(([k, a]) => [k, { ...a, retry_cond_index: 2 }]));
    return { conditions, cycles, actions, action_order: Object.keys(actions),
        global_sequence: s40.global_sequence.map(g => ({ ...g, condition_index: 2 })) };
}

function testScale() {
    const state = scaleState();
    const c = client(state);
    const time = fn => { const t = performance.now(); fn(); return performance.now() - t; };
    c.renderConditionList(state);               // 한 번 데워 둔다(첫 컴파일)
    const render = time(() => c.renderConditionList(state));
    const search = time(() => c.setFilter('로그인'));
    const typeF = time(() => c.setFilter('', 'image'));
    const useF = time(() => c.setFilter('', '', 'unused'));
    const issueF = c.setFilter('', '', 'issue');
    assert.strictEqual(c.conditionUsageMap(state)[2].length, 40, '40곳 조건');
    assert(issueF.length >= 3, `문제 있는 조건을 못 거른다: ${issueF}`);
    assert(c.el('condition-library').innerHTML.length < 400000, `200개 표의 HTML이 너무 크다(${c.el('condition-library').innerHTML.length})`);
    assert(render < 500 && search < 100 && typeF < 100 && useF < 100, `너무 느리다 render=${render} search=${search}`);
    console.log(`  scale 200: render ${render.toFixed(1)}ms · search ${search.toFixed(1)}ms · type ${typeF.toFixed(1)}ms · usage ${useF.toFixed(1)}ms (Node, DOM 제외)`);
}

(async () => {
    testRendersAllTypesInOrder();
    testSearchAndFilters();
    testUsage();
    await testFortyUsages();
    await testDelete();
    testDisabledTypes();
    testRowClick();
    testScale();
    console.log('condition library tests passed');
})().catch(e => { console.error(e); process.exit(1); });
