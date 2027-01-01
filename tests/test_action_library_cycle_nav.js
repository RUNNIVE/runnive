// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 액션 라이브러리 · 사이클 목록(navigator) · 스텝 한꺼번에 바꾸기 (frontend/main.js)
//
// 액션 수백 개·사이클 수십 개에서도 찾고 고칠 수 있어야 한다. 그리고 사이클의 스텝은 액션을
// **참조**하므로(action_id), 한 액션을 여러 사이클이 함께 쓸 수 있다 - 그 영향 범위가 화면에
// 드러나야 한다. 여기서는 판단(누가 쓰는가, 무엇이 걸러지는가, 무엇을 서버에 보내는가)을 본다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const esc = v => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, esc, jsq: v => esc(JSON.stringify(String(v == null ? '' : v))), window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function el(value = '') {
    return { value, innerHTML: '', textContent: '', hidden: false, dataset: {}, options: [],
        addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], scrollIntoView() {}, focus() {} };
}

// 액션 6개: a1은 사이클 셋이 함께 쓰고, a5·a6은 아무 데도 안 쓴다. 사이클 0에는 트리거와 옛 형식(문자열) 스텝도 있다.
function state() {
    const act = (id, name, type) => [id, { id, name, type, coords: [[1, 2]] }];
    return {
        actions: Object.fromEntries([act('a1', '로그인 클릭', 'single'), act('a2', '검색 드래그', 'drag'),
            act('a3', '엔터', 'key_down'), act('a4', '장바구니 클릭', 'single'), act('a5', '미사용 A', 'single'),
            act('a6', '미사용 B', 'scroll_down')]),
        action_order: ['a1', 'a2', 'a3', 'a4', 'a5', 'a6'],
        cycles: [
            { name: '[로그인] 아이디', actions: [{ action_id: 'a1' }, { type: 'trigger', cond_index: 0 }, 'a2', { action_id: 'a1' }] },
            { name: '[수집] 검색', actions: [{ action_id: 'a1' }, { action_id: 'a3', enabled: false }] },
            { name: '정리', actions: [{ action_id: 'a1' }, { action_id: 'a4' }] },
        ],
        conditions: [], global_sequence: [{ type: 'cycle', cycle_index: 0 }, { type: 'cycle', cycle_index: 1 }],
        current_cycle_idx: 0,
    };
}

function client(elements) {
    context.document = {
        getElementById: id => elements[id] || null,
        querySelector: () => null,
        querySelectorAll: () => [],
    };
    const c = Object.create(context.ApiClient.prototype);
    c.posts = [];
    c.post = async (p, b) => { c.posts.push({ p, b }); return { status: 'replaced' }; };
    c.getAppState = async () => {};
    c.showToast = () => {};
    return c;
}

function testUsageMapCountsReferencesOnly() {
    const c = client({});
    const u = c.actionUsageMap(state());
    assert.deepStrictEqual(JSON.parse(JSON.stringify(u.get('a1'))), [
        { cycleIdx: 0, name: '[로그인] 아이디', count: 2, steps: [0, 3] },
        { cycleIdx: 1, name: '[수집] 검색', count: 1, steps: [0] },
        { cycleIdx: 2, name: '정리', count: 1, steps: [0] },
    ]);
    assert.strictEqual(u.get('a2')[0].count, 1, '옛 형식(문자열) 액션도 사용으로 셉니다');
    assert.strictEqual(u.get('a5'), undefined);
}

function libraryElements(values = {}) {
    const e = { 'pool-action-list': el(), 'pool-filter-count': el(), 'pool-search': el(values.q || ''),
        'pool-type-filter': el(values.type || ''), 'pool-usage-filter': el(values.use || ''),
        'pool-sort': el(values.sort || 'manual'), 'cycle-select': el('0') };
    return e;
}

function rowsOf(e) {
    return [...e['pool-action-list'].innerHTML.matchAll(/data-aid="(a\d)"/g)].map(m => m[1]);
}

function testLibraryFiltersAndSort() {
    const s = state();
    let e = libraryElements();
    let c = client(e);
    c.renderPoolActionList(s);
    assert.deepStrictEqual(rowsOf(e), ['a1', 'a2', 'a3', 'a4', 'a5', 'a6']);
    assert(e['pool-action-list'].innerHTML.includes('drag-handle'), '사용자 지정 순서에서는 끌어 이동할 수 있어야 합니다');
    assert.strictEqual((e['pool-action-list'].innerHTML.match(/class="btn-icon"/g) || []).length, 6 * 3,
        '줄마다 버튼은 🧪·➕·⋯ 셋만 보여야 합니다(나머지는 ⋯ 안)');

    for (const [values, want] of [
        [{ use: 'unused' }, ['a5', 'a6']],
        [{ use: 'shared' }, ['a1']],
        [{ use: 'cycle:2' }, ['a1', 'a4']],
        [{ type: 'single' }, ['a1', 'a4', 'a5']],
        [{ q: '장바' }, ['a4']],
        [{ q: '좌클릭' }, ['a1', 'a4', 'a5']],
        [{ sort: 'name' }, ['a2', 'a1', 'a5', 'a6', 'a3', 'a4']],      // 가나다: 검·로·미·미·엔·장
    ]) {
        e = libraryElements(values);
        c = client(e);
        c.renderPoolActionList(s);
        assert.deepStrictEqual(rowsOf(e), want, JSON.stringify(values));
        assert(!e['pool-action-list'].innerHTML.includes('drag-handle'),
            `${JSON.stringify(values)}: 거르거나 다르게 정렬한 채 끌면 잘못된 액션이 이동합니다`);
    }
    e = libraryElements({ sort: 'usage' });
    c = client(e);
    c.renderPoolActionList(s);
    assert.strictEqual(rowsOf(e)[0], 'a1', '많이 사용하는 순');
    assert.strictEqual(e['pool-filter-count'].textContent, '6개');
    e = libraryElements({ use: 'unused' });
    client(e).renderPoolActionList(s);
    assert.strictEqual(e['pool-filter-count'].textContent, '2 / 6개');
}

function testLibraryShowsWhereUsedAndFailures() {
    const s = state();
    const e = libraryElements();
    const c = client(e);
    c._lastFailure = { cycle_index: 2, action_index: 1 };           // 사이클 '정리'의 두 번째 스텝 = a4
    c.renderPoolActionList(s);
    const row = aid => e['pool-action-list'].innerHTML.split('data-aid=').find(part => part.startsWith(`"${aid}"`));
    assert(/data-tip-uses="a1">여러 사이클<\/button>에서 사용함/.test(row('a1')), '둘 이상이면 이름 목록을 여는 여러 사이클');
    assert(/class="use-chip".*goToActionUsage\(&quot;a4&quot;, 2\)/.test(row('a4')), '하나면 사이클 이름을 누르면 그 사이클로 가야 합니다');
    c.appState = s;
    const tip = c.actionUsageTip('a1');
    assert.strictEqual(tip.items.length, 3);
    const went = [];
    c.goToActionUsage = (aid, ci) => went.push([aid, ci]);
    tip.items.forEach(item => item.go());
    assert.strictEqual(JSON.stringify(went.map(x => x[0])), '["a1","a1","a1"]');
    assert.strictEqual(new Set(went.map(x => x[1])).size, 3, '이름마다 자기 사이클로 간다');
    assert(row('a5').includes('미사용'));
    assert(row('a4').includes('최근 실패'), '마지막 실행이 실패한 액션의 액션을 표시해야 합니다');
    assert(!row('a1').includes('최근 실패'));
}

async function testDeleteShowsImpact() {
    const c = client({});
    c.appState = state();
    let msg = '';
    c.confirmDialog = async m => { msg = m; return false; };
    await c.deleteAction('a1');
    assert(msg.includes('사이클 3개에서 4곳이 함께 빠집니다'), msg);
    assert(msg.includes('[수집] 검색'));
    assert.strictEqual(c.posts.length, 0, '취소했는데 삭제했습니다');
    await c.deleteAction('a5');
    assert(msg.includes('어느 사이클에서도 사용하지 않는 액션'));
}

function navElements(values = {}) {
    return { 'cycle-nav-list': el(), 'cycle-nav-count': el(), 'cycle-nav-note': el(),
        'cycle-nav-search': el(values.q || ''), 'cycle-nav-filter': el(values.filter || ''),
        'cycle-nav-sort': el(values.sort || 'run'), 'cycle-select': el(String(values.cur ?? 0)) };
}

function testCycleNavigator() {
    const s = state();
    let e = navElements({ cur: 1 });
    let c = client(e);
    c._lastFailure = { cycle_index: 2, action_index: 0 };
    c.renderCycleNavigator(s);
    const out = e['cycle-nav-list'].innerHTML;
    assert((out.match(/cnav-group-head/g) || []).length === 3, '[로그인]·[수집]·묶음 없음 세 묶음');
    assert(/data-ci="1"[\s\S]*?is-current|is-current[\s\S]*?data-ci="1"/.test(out.slice(out.indexOf('cnav-row'))) || out.includes('is-current"\n'),
        '선택한 사이클이 표시돼야 합니다');
    assert(out.includes('aria-selected="true" data-ci="1"'));
    const unplacedRow = out.slice(out.indexOf('data-ci="2"'));
    assert(/^[^]*?cnav-unplaced">미배치<\/span><button[^>]*class="cnav-place"[^>]*addGlobalCycle\(2\)[^>]*>➕ 추가<\/button>/.test(unplacedRow)
        && unplacedRow.indexOf('cnav-place') < unplacedRow.indexOf('</div>'),
        '실행 순서에 없는 사이클(정리)은 같은 줄 안에 "미배치" 표시와 바로 배치 버튼');
    assert(out.includes('>실패<'), '마지막 실행이 실패한 사이클 표시');
    assert.strictEqual(e['cycle-nav-count'].textContent, '3개');
    assert(!e['cycle-nav-note'].hidden);

    e = navElements({ filter: 'unplaced' });
    c = client(e);
    c.renderCycleNavigator(s);
    assert.deepStrictEqual([...e['cycle-nav-list'].innerHTML.matchAll(/data-ci="(\d)"/g)].map(m => m[1]), ['2']);
    e = navElements({ filter: 'off' });
    client(e).renderCycleNavigator(s);
    assert.deepStrictEqual([...e['cycle-nav-list'].innerHTML.matchAll(/data-ci="(\d)"/g)].map(m => m[1]), ['1']);
    e = navElements({ q: '검색' });
    client(e).renderCycleNavigator(s);
    assert.deepStrictEqual([...e['cycle-nav-list'].innerHTML.matchAll(/data-ci="(\d)"/g)].map(m => m[1]), ['1']);
}

async function testBulkStepsAreOneReplace() {
    const s = state();
    const c = client({ 'cycle-select': el('0') });
    c.appState = s;
    c._cycleSel = new Set([0, 1]);
    await c.bulkCycleSteps('off');
    assert.strictEqual(c.posts.length, 1, '일괄 변경은 요청 한 번(= 실행 취소 한 번)이어야 합니다');
    assert.strictEqual(c.posts[0].p, 'cycle/steps/replace');
    const sent = c.posts[0].b.steps;
    assert.strictEqual(sent[0].enabled, false);
    assert.strictEqual(sent[1].enabled, false, '트리거도 끌 수 있습니다');
    assert.strictEqual(sent[2], 'a2', '선택하지 않은 액션은 그대로');
    assert.strictEqual(s.cycles[0].actions[0].enabled, undefined, '전송하기 전에 화면의 상태를 변경하면 안 됩니다');

    c.posts.length = 0;
    c.appState = state();
    c.appState.cycles[0].actions[0].enabled = false;
    c._cycleSel = new Set([0]);
    await c.bulkCycleSteps('on');
    assert(!('enabled' in c.posts[0].b.steps[0]), '켜면 필드를 삭제합니다(옛 파일과 같은 형식)');

    c.posts.length = 0;
    c._cycleSel = new Set([1, 3]);
    let asked = 0;
    c.confirmDialog = async () => { asked += 1; return true; };
    await c.bulkCycleSteps('remove');
    assert.strictEqual(asked, 1, '제외하기 전에 확인합니다');
    assert.deepStrictEqual(JSON.parse(JSON.stringify(c.posts[0].b.steps)), [{ action_id: 'a1', enabled: false }, 'a2']);
    assert.strictEqual(c._cycleSel.size, 0);
}

// 공유 액션 수정 창의 안내: 사이클이 많아도 대표 몇 개 + "외 N개", 전체는 눌렀을 때만.
function testUsageNoteIsCompact() {
    const s = state();
    s.cycles = Array.from({ length: 40 }, (_, i) => ({ name: `작업 ${i + 1}`, actions: [{ action_id: 'a1' }] }));
    const body = { prepended: null, querySelector: () => null, prepend(n) { this.prepended = n; } };
    const modal = { querySelector: sel => (sel === '.modal-body' ? body : null) };
    const c = client({ 'm': modal });
    context.document.createElement = () => ({ className: '', innerHTML: '', textContent: '' });
    c.appState = s;
    c._attachUsageNote('a1', 'm');
    const note = body.prepended;
    assert(note.className.includes('is-shared'));
    assert(note.innerHTML.includes('40개 사이클에서 사용 중'), note.innerHTML);
    assert(note.innerHTML.includes('모두에 반영'), '수정하면 모두에 반영된다는 경고는 항상 보여야 합니다');
    assert(note.innerHTML.includes('외 37개'));
    assert(!/usage-note-names">[^<]*작업 4\b/.test(note.innerHTML), '기본 줄에는 대표 셋만');
    assert(/class="usage-note-all" hidden>/.test(note.innerHTML) && note.innerHTML.includes('<li>작업 40</li>'),
        '전체 목록은 숨겨 두었다가 펼칩니다');
    assert(/usage-note-toggle" aria-expanded="false"/.test(note.innerHTML));

    const list = { hidden: true };
    const btn = { nextElementSibling: list, textContent: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };
    c.toggleUsageNoteList(btn);
    assert.strictEqual(list.hidden, false);
    assert.strictEqual(btn.attrs['aria-expanded'], 'true');
    assert.strictEqual(btn.textContent, '전체 사용처 접기');

    s.cycles = s.cycles.slice(0, 3);
    c._usageCache = null;
    c._attachUsageNote('a1', 'm');
    assert(!body.prepended.innerHTML.includes('전체 사용처 보기'), '셋 이하면 다 보이니 펼치기가 필요 없습니다');
}

// 스텝·트리거 줄에 늘 보이는 버튼을 줄이고, 제외는 ⋯ 안으로(기능은 그대로).
function testStepRowButtons() {
    const list = source.slice(source.indexOf('    renderCycleActionList(s) {'), source.indexOf('    _flashUsageRows(cycleList) {'));
    const bars = [...list.matchAll(/<div class="action-buttons">([\s\S]*?)\$\{this\.cardMenuHtml\(`(trig|var|step)-[\s\S]*?\]\)\}/g)];
    assert.strictEqual(bars.length, 3, '트리거 줄, 변수 조작 줄, 액션 줄');
    for (const m of bars) {
        const visible = m[1];
        const menu = m[0].slice(m[1].length);
        // 변수 조작 줄은 대기·반복이 없어서 설정 대신 제 편집 창을 연다.
        const settings = m[2] === 'var' ? 'openVarStepModal' : 'openCycleStepModal';
        assert(!visible.includes('removeCycleAction'), `${m[2]}: 제외는 ⋯ 안으로`);
        assert(menu.includes('removeCycleAction') && menu.includes('사이클에서 제외'), `${m[2]}: 제외 기능이 사라지면 안 됩니다`);
        assert(visible.includes('stepToggleButtonHtml') && visible.includes(settings), `${m[2]}: 끄기·설정은 바로`);
    }
}

// 한꺼번에 바꾸기: 개수는 상태, 빼기는 위험 표시, 해제는 가장 약하게.
function testBulkBarHierarchy() {
    const bar = el();
    bar.classList = { on: null, toggle(k, v) { this.on = v; } };
    const c = client({ 'cycle-bulk-bar': bar });
    c._cycleSel = new Set([1, 2, 3]);
    c._renderBulkBar();
    assert(/class="bulk-count" role="status">3개 선택됨</.test(bar.innerHTML));
    assert(/btn btn-ghost btn-sm bulk-remove"[^>]*>사이클에서 제외</.test(bar.innerHTML), '제외는 위험 색(버튼 무게는 켜기·끄기와 같게)');
    assert(!/btn-secondary/.test(bar.innerHTML), '제외만 튀어 보이던 버튼 무게를 제거합니다');
    assert(/class="bulk-clear"[^>]*>선택 해제</.test(bar.innerHTML));
    assert.strictEqual(bar.classList.on, true);
    c._cycleSel = new Set();
    c._renderBulkBar();
    assert.strictEqual(bar.classList.on, false);
    assert(bar.innerHTML.includes('보이는 액션 모두 선택'));
}

// 실패 안내의 버튼은 무엇을 여는지 드러나야 한다.
function testFailBannerLabels() {
    const banner = el();
    const c = client({ 'cycle-fail-banner': banner });
    c._lastFailure = { cycle_index: 2, action_index: 1, action_name: '장바구니 클릭' };
    c._renderCycleFailBanner(state(), 2);
    assert(banner.innerHTML.includes('실패 위치로 이동') && banner.innerHTML.includes('>이 액션 설정<'));
    assert(!banner.innerHTML.includes('설정 열기'));
    c._renderCycleFailBanner(state(), 0);
    assert(banner.innerHTML.includes('그 사이클로 이동'));
}

// 아주 좁은 화면: 목록에서 고르면 한 줄로 접히고, 키로 훑을 때는 접히지 않는다.
function testNarrowNavCollapses() {
    const nav = { classList: { set: new Set(), toggle(k, v) { if (v) this.set.add(k); else this.set.delete(k); } } };
    const toggle = { textContent: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };
    const e = { ...navElements(), 'cycle-nav-toggle': toggle, 'cycle-nav-current': el() };
    const c = client(e);
    context.document.querySelector = sel => (sel === '.cycle-nav' ? nav : null);
    c.appState = state();
    c.renderCycleActionList = () => {};
    c.onCycleChanged = () => {};
    let narrow = true;
    context.window.matchMedia = () => ({ matches: narrow });

    c._navNarrowOpen = true;
    c.selectCycleFromNav(1, { keepNav: true });
    assert(!nav.classList.set.has('is-collapsed'), '↑↓로 검색하는 중에는 접지 않습니다');
    c.selectCycleFromNav(2);
    assert(nav.classList.set.has('is-collapsed'), '선택하면 접혀 편집 칸이 바로 보여야 합니다');
    assert.strictEqual(e['cycle-nav-current'].textContent, '정리');
    assert.strictEqual(toggle.textContent, '사이클 변경 ▾');
    assert.strictEqual(toggle.attrs['aria-expanded'], 'false');
    c.toggleCycleNav();
    assert(!nav.classList.set.has('is-collapsed') && toggle.attrs['aria-expanded'] === 'true');

    narrow = false;
    c.selectCycleFromNav(0);
    assert(!nav.classList.set.has('is-collapsed'), '넓은 화면에서 선택한다고 상태를 변경하지 않습니다');
    context.document.querySelector = () => null;
}

function testMarkupAndDisabledLook() {
    assert(html.includes('<option value="recent">최근 수정 (이번 세션)</option>'), '저장되지 않는 정보라는 걸 이름에 드러냅니다');
    assert(/id="cycle-nav-toggle"[^>]*aria-controls="cycle-nav-body"/.test(html) && html.includes('id="cycle-nav-body"'));
    assert(html.includes('<h3 class="panel-title">액션 라이브러리 <span id="pool-filter-count"'));
    assert(!html.includes('id="action-summary-table"'), '라이브러리는 요약 표와 목록을 두 번 표시하지 않습니다');
    assert(!html.includes('pool-unused-only'), '"미사용만" 체크는 사용처 필터로 합쳐졌습니다');
    assert(/<select id="cycle-select"[^>]*hidden/.test(html), '현재 사이클은 목록에서 선택하고, 드롭다운은 숨깁니다');
    assert(html.includes('<span class="ui-icon ui-icon-add" aria-hidden="true"></span> 라이브러리에서 추가'));
    assert(/라이브러리에서 액션 추가/.test(html) && /복사본이 아니라 같은 액션을 가리키므로/.test(html));
    const style = source.slice(source.indexOf('    applyStepDisabledStyle(card, step) {'), source.indexOf('    stepOffBadge(step) {'));
    assert(!/opacity/.test(style), '꺼둔 액션을 흐리게 하면 내용을 읽을 수 없습니다');
    assert(/classList\.add\('is-off'\)/.test(style));
}

(async () => {
    testUsageMapCountsReferencesOnly();
    testLibraryFiltersAndSort();
    testLibraryShowsWhereUsedAndFailures();
    await testDeleteShowsImpact();
    testCycleNavigator();
    await testBulkStepsAreOneReplace();
    testUsageNoteIsCompact();
    testStepRowButtons();
    testBulkBarHierarchy();
    testFailBannerLabels();
    testNarrowNavCollapses();
    testMarkupAndDisabledLook();
    console.log('action-library / cycle-nav tests passed');
})().catch(e => { console.error(e); process.exit(1); });
