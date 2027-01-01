// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 조건 편집 창: 이름 칸 · 목록 변경도 "저장하지 않은 변경" · 간단 모드 연결 표시 누수 (Step B 커밋 전 보완)
//
//  - 이름은 저장 데이터의 cond.name 그대로다. 만들 때 비워 두면 예전처럼 보내지 않고(목록엔 "조건 N"),
//    고칠 때는 바꿨을 때만 보낸다. 바꾼 이름이 라이브러리·검색·사용 위치에 바로 보인다.
//  - 찾을 글자 칩·이미지를 더하고 빼는 것도 입력칸 변경과 같이 "저장하지 않은 변경"이다.
//    처음 모양으로 되돌리면 바뀐 것이 없다. ESC·취소에서 같은 확인이 뜬다.
//  - 간단 모드의 ➕ 새 조건을 ESC로 닫은 뒤 다른 곳에서 만든 조건이 간단 모드 실행 순서에
//    몰래 연결되지 않는다(예전엔 표시가 남아 실제로 연결됐다 - master에서 재현).
//  - 검색 영역(AI 판단은 보여 줄 영역)을 더하고·빼고·바꾸는 것도 같은 판정이다(세 종류가 한 경로).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'condition_library_state.json'), 'utf8'));
const clone = v => JSON.parse(JSON.stringify(v));

// ── 가짜 문서 ─────────────────────────────────────────────────────────────
const elements = {};
function fakeEl(id, tag = 'div') {
    return {
        id, tagName: tag.toUpperCase(), type: '', value: '', innerHTML: '', innerText: '', textContent: '',
        placeholder: '', style: {}, dataset: {}, hidden: false, open: false, checked: false, children: [],
        isConnected: true, classList: { add() {}, remove() {}, contains: () => false },
        setAttribute() {}, getAttribute() { return null; }, focus() {}, appendChild(c) { this.children.push(c); },
        addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [],
        closest: () => null, scrollIntoView() {},
    };
}
const get = id => (elements[id] ||= fakeEl(id));
// 조건 편집 창 안의 입력칸들 - 실제 _modalFormSignature가 읽는 순서(문서 순서)대로
const FORM_IDS = ['cond-name', 'cond-list-signature', 'cond-type', 'cond-text-target', 'cond-var-name', 'cond-var-value',
    'cond-threshold', 'cond-match-mode', 'cond-poll-interval', 'cond-poll-interval-unit', 'cond-time-sync-url'];
const modal = get('condition-modal');
modal.style.display = 'none';
get('common-modal').style.display = 'none';   // 공용 확인 창은 닫혀 있다(열려 있으면 ESC가 그쪽 몫이다)
modal.dataset = {};
modal.querySelectorAll = sel => (sel === 'input, select, textarea' ? FORM_IDS.map(id => Object.assign(get(id), { closest: () => null })) : []);

let confirmAnswer = true;
const confirms = [];
const context = vm.createContext({
    console, setTimeout, clearTimeout, Math, Date, JSON, WeakMap, Set, window: {},
    location: { origin: 'http://127.0.0.1:8000' },
    getComputedStyle: el => ({ display: el.style.display || 'block', position: '' }),
    // 실제 앱은 창이 보일 때 이 관찰자가 기준선을 잡는다. 시험에서는 open()이 같은 일을 직접 한다.
    MutationObserver: class { observe() {} },
});
context.document = {
    readyState: 'complete',
    getElementById: get,
    createElement: () => fakeEl('new'),
    querySelector: () => null,
    querySelectorAll: sel => (sel === '.modal-overlay' ? [modal] : []),
    addEventListener() {},
    activeElement: null,
};
const classSrc = source.slice(source.indexOf('function esc('), source.indexOf('\nconst api = new ApiClient();'));
const guardSrc = source.slice(source.indexOf('const EDIT_MODAL_IDS'));
vm.runInContext(`${classSrc}\n${guardSrc}\nthis.ApiClient = ApiClient; this.closeModalWithGuard = closeModalWithGuard;
    this.closeTopModalOnEscape = closeTopModalOnEscape; this.markOpened = m => _modalBaseline.set(m, _modalFormSignature(m));
    this.isDirty = _modalIsDirty;`, context);

const c = Object.create(context.ApiClient.prototype);
context.api = c;
c.appSettings = { enable_schedule: true, enable_signal: true };
c.refreshOcrKoreanHints = () => {};
c.posts = [];
c.post = async (p, b) => { c.posts.push({ p, b }); return p === 'condition/add' ? { status: 'added', index: 99 } : (p === 'condition/edit' ? { status: 'updated' } : { status: 'added' }); };
c.getAppState = async () => {};
c.confirmDialog = async (msg) => { confirms.push(msg); return confirmAnswer; };
c.showToast = () => {};
c.reportRequestFailure = async () => {};

// 실제 앱은 창이 보이는 순간(MutationObserver) 기준선을 잡는다 - 여는 함수가 칸을 다 채운 뒤다.
function open(fn) { fn(); assert.strictEqual(modal.style.display, 'flex'); context.markOpened(modal); }
const dirty = () => context.isDirty(modal);

(async () => {
    const state = clone(FIXTURE);
    c.appState = state;

    // ── 1. 이름 칸 ──────────────────────────────────────────────────────
    open(() => c.openEditConditionModal(1));
    assert.strictEqual(get('cond-name').value, '완료 글자', '수정할 때 기존 이름이 안 보인다');
    assert.strictEqual(dirty(), false, '열자마자 바뀐 것으로 본다');
    // 이름을 안 바꾸고 저장하면 이름을 보내지 않는다(서버가 그대로 둔다)
    await c.saveCondition();
    let sent = c.posts.pop();
    assert.strictEqual(sent.p, 'condition/edit');
    assert(!('name' in sent.b), '안 바꾼 이름을 보냈다');
    assert.strictEqual(sent.b.index, 1);
    // 바꾸면 그 이름만 보낸다 - 번호(index)는 그대로
    open(() => c.openEditConditionModal(1));
    get('cond-name').value = '  주문 완료 문구  ';
    assert.strictEqual(dirty(), true, '이름을 바꿨는데 바뀐 것으로 안 본다');
    await c.saveCondition();
    sent = c.posts.pop();
    assert.strictEqual(sent.b.name, '주문 완료 문구');
    assert.strictEqual(sent.b.index, 1);
    // 만들 때: 비워 두면 보내지 않고(예전과 같다), 안내는 다음 자리 번호
    open(() => c.openConditionModal(null, false, 'variable'));
    assert.strictEqual(get('cond-name').value, '');
    assert.strictEqual(get('cond-name').placeholder, `비워 두면 목록에 ‘조건 ${state.conditions.length + 1}’로 보입니다`);
    get('cond-var-name').value = 'v';
    await c.saveCondition();
    sent = c.posts.pop();
    assert.strictEqual(sent.p, 'condition/add');
    assert(!('name' in sent.b), '비운 이름을 보냈다');
    open(() => c.openConditionModal(null, false, 'variable'));
    get('cond-name').value = '재고 확인';
    get('cond-var-name').value = 'v';
    await c.saveCondition();
    assert.strictEqual(c.posts.pop().b.name, '재고 확인');
    // 6종 모두 같은 이름 칸(창 맨 위)을 쓴다
    const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
    const editor = html.slice(html.indexOf('id="condition-modal"'), html.indexOf('id="cond-usage-modal"'));
    assert.strictEqual((editor.match(/id="cond-name"/g) || []).length, 1);
    assert(editor.indexOf('id="cond-name-row"') < editor.indexOf('id="cond-type-row"'), '이름 칸이 창 맨 위에 없다');
    for (const type of ['image', 'text', 'variable', 'time', 'signal', 'agent']) {
        open(() => c.openConditionModal(null, false, type));
        assert.notStrictEqual(get('cond-name-row').style.display, 'none', `${type} 창에 이름 칸이 안 보인다`);
        c.closeConditionModal();
    }

    // 바꾼 이름이 라이브러리·검색·사용 위치에 바로 보인다(저장 뒤 받은 상태로 다시 그린다)
    state.conditions[0].name = '로그인 단추(새 이름)';
    const lib = get('condition-library');
    lib.querySelectorAll = () => []; lib.querySelector = () => null;
    c.renderConditionList(state);
    assert(lib.innerHTML.includes('로그인 단추(새 이름)'), '라이브러리에 새 이름이 안 보인다');
    const rows = c.conditionLibraryRows(state);
    assert.deepStrictEqual(clone(c.filterConditionRows(rows, { q: '새 이름' }).map(r => r.idx)), [0], '새 이름으로 검색이 안 된다');
    assert.deepStrictEqual(clone(c.filterConditionRows(rows, { q: '로그인 버튼' }).map(r => r.idx)), [], '옛 이름으로 아직 찾힌다');
    c.openConditionUsage(0);
    assert(get('cond-usage-title').textContent.includes('로그인 단추(새 이름)'), '사용 위치 제목에 새 이름이 없다');
    assert.strictEqual(c.conditionUsageMap(state)[0].length, 6, '이름을 바꿨더니 사용처가 바뀌었다');
    c.closeConditionUsage(false);

    // ── 2. 목록 변경도 "저장하지 않은 변경" ────────────────────────────────
    open(() => c.openEditConditionModal(1));                 // OCR: ['완료', '확인']
    get('cond-text-target').value = '취소';
    c.addConditionText();
    assert.strictEqual(dirty(), true, 'OCR 글자를 더했는데 바뀐 것으로 안 본다');
    c.removeConditionText(2);
    assert.strictEqual(dirty(), false, '처음으로 되돌렸는데 아직 바뀐 것으로 본다');
    c.removeConditionText(0);
    assert.strictEqual(dirty(), true, 'OCR 글자를 제외했는데 바뀐 것으로 안 본다');
    // ESC: 묻고, "아니오"면 창이 그대로
    confirmAnswer = false;
    assert.strictEqual(context.closeTopModalOnEscape(), true);
    await new Promise(r => setTimeout(r, 0));
    assert.strictEqual(confirms.length, 1, 'ESC에서 버릴지 묻지 않았다');
    assert.strictEqual(modal.style.display, 'flex', '버리지 않겠다고 했는데 닫혔다');
    // 취소 버튼: 같은 확인, "예"면 닫힌다
    confirmAnswer = true;
    await c.requestCloseConditionModal();
    assert.strictEqual(confirms.length, 2, '취소에서 버릴지 묻지 않았다');
    assert.strictEqual(modal.style.display, 'none');

    open(() => c.openEditConditionModal(0));                 // 이미지 1장
    c._conditionImages.push('iVBORw0KGgoNEWIMAGE');
    c.renderConditionImagesList();
    assert.strictEqual(dirty(), true, '이미지를 더했는데 바뀐 것으로 안 본다');
    c.removeConditionImage(1);
    assert.strictEqual(dirty(), false, '이미지를 되돌렸는데 바뀐 것으로 본다');
    c.removeConditionImage(0);
    assert.strictEqual(dirty(), true, '이미지를 제외했는데 바뀐 것으로 안 본다');
    // 바뀐 것이 없으면 묻지 않고 닫힌다
    c._conditionImages.push(state.conditions[0].images[0]);
    c.renderConditionImagesList();
    assert.strictEqual(dirty(), false);
    await c.requestCloseConditionModal();
    assert.strictEqual(confirms.length, 2, '바뀐 것이 없는데 물었다');
    assert.strictEqual(modal.style.display, 'none');
    // 저장하면 닫히고, 다시 열면 바뀐 것이 없다
    open(() => c.openEditConditionModal(1));
    c.removeConditionText(0);
    assert.strictEqual(dirty(), true);
    await c.saveCondition();
    assert.strictEqual(modal.style.display, 'none', '저장했는데 창이 남아 있다');
    assert.deepStrictEqual(clone(c.posts.pop().b.texts), ['확인']);
    open(() => c.openEditConditionModal(1));
    assert.strictEqual(dirty(), false, '저장 뒤 다시 열었는데 바뀐 것으로 본다');
    c.closeConditionModal();
    // 숨은 칸은 서버로 가지 않는다(저장 데이터는 그대로)
    open(() => c.openEditConditionModal(1));
    await c.saveCondition();
    assert(!JSON.stringify(c.posts.pop().b).includes('signature'), '목록 표시용 칸이 저장 요청에 섞였다');

    // ── 3. 간단 모드 연결 표시가 다음 조건으로 새지 않는다 ─────────────────────
    c.closeSimpleTriggerPicker = () => {};
    c.openSimpleNewCondition();
    context.markOpened(modal);
    assert.strictEqual(c._simpleAttachNewCondition, true);
    context.closeTopModalOnEscape();                          // ESC로 닫기(바뀐 것 없음 → 묻지 않음)
    await new Promise(r => setTimeout(r, 0));
    assert.strictEqual(modal.style.display, 'none');
    assert.strictEqual(c._simpleAttachNewCondition, false, 'ESC로 닫았는데 간단 모드 연결 표시가 남았다');
    // 다른 곳에서 새 조건을 만들어도 간단 모드 실행 순서에 연결하지 않는다
    c.posts = [];
    open(() => c.openConditionModal(null, false, 'variable'));
    get('cond-var-name').value = 'v';
    await c.saveCondition();
    assert.deepStrictEqual(c.posts.map(p => p.p), ['condition/add'], '간단 모드 실행 순서에 몰래 연결했다');
    // 표시가 어떤 길로 남아 있었더라도, 조건 창을 새로 열면 꺼진다
    c._simpleAttachNewCondition = true;
    open(() => c.openConditionModal(null, false, 'variable'));
    assert.strictEqual(c._simpleAttachNewCondition, false);
    c.closeConditionModal();
    // 정상 길: 간단 모드의 ➕ 새 조건으로 만들면 여전히 연결한다
    c.posts = [];
    c.openSimpleNewCondition();
    get('cond-type').value = 'variable'; c.onCondTypeChange();
    get('cond-var-name').value = 'v';
    await c.saveCondition();
    assert.deepStrictEqual(c.posts.map(p => p.p), ['condition/add', 'simple/trigger/add'], '간단 모드의 새 조건이 연결되지 않았다');
    // 취소 버튼으로 닫아도 꺼진다
    c.openSimpleNewCondition();
    context.markOpened(modal);
    await c.requestCloseConditionModal();
    assert.strictEqual(c._simpleAttachNewCondition, false);

    // ── 4. 검색 영역 / 보여 줄 영역도 "저장하지 않은 변경" ─────────────────────
    // 이미지·OCR의 검색 영역과 AI 판단의 보여 줄 영역은 같은 목록(this.search_regions)·같은 화면 함수
    // (renderSearchRegions)·같은 판정 칸(cond-list-signature)을 쓴다. 세 종류를 같은 절차로 확인한다.
    let nextRegion = null;
    c.get = async p => (p === 'capture_search_region' ? { status: 'success', region: nextRegion } : {});
    const capture = async r => { nextRegion = r; await c.captureSearchRegion(); };
    const sigRegions = () => JSON.parse(get('cond-list-signature').value)[2];
    assert.strictEqual((html.match(/id="cond-search-regions-list"/g) || []).length, 1, '영역 목록이 하나가 아니다');
    // 이미지(0, 영역 1개) · OCR(7, 영역 1개) · AI 판단(5, 영역 없음)
    for (const idx of [0, 7, 5]) {
        const cond = state.conditions[idx];
        const stored = clone(cond.search_regions || []);
        open(() => c.openEditConditionModal(idx));
        assert.notStrictEqual(get('cond-search-region-section').style.display, 'none', `${cond.cond_type}: 영역 칸이 안 보인다`);
        assert.deepStrictEqual(clone(sigRegions()), stored, `${cond.cond_type}: 판정 칸이 저장된 영역과 다르다(공용 경로가 아니다)`);
        assert.strictEqual(dirty(), false);
        // 추가 → dirty, 추가한 것을 빼면 → not dirty
        await capture([10, 20, 300, 400]);
        assert.strictEqual(dirty(), true, `${cond.cond_type}: 영역을 더했는데 바뀐 것으로 안 본다`);
        c.removeSearchRegion(c.search_regions.length - 1);
        assert.strictEqual(dirty(), false, `${cond.cond_type}: 추가를 되돌렸는데 바뀐 것으로 본다`);
        if (stored.length) {
            // 삭제 → dirty, 같은 좌표로 복원 → not dirty
            c.removeSearchRegion(0);
            assert.strictEqual(dirty(), true, `${cond.cond_type}: 영역을 제외했는데 바뀐 것으로 안 본다`);
            await capture(stored[0].slice());
            assert.strictEqual(dirty(), false, `${cond.cond_type}: 삭제를 되돌렸는데 바뀐 것으로 본다`);
            // 교체(빼고 다른 영역) → dirty, 원래 좌표로 다시 바꾸면 → not dirty
            c.removeSearchRegion(0);
            await capture([stored[0][0] + 1, stored[0][1], stored[0][2], stored[0][3]]);
            assert.strictEqual(dirty(), true, `${cond.cond_type}: 영역을 바꿨는데 바뀐 것으로 안 본다`);
            c.removeSearchRegion(0);
            await capture(stored[0].slice());
            assert.strictEqual(dirty(), false, `${cond.cond_type}: 원래 좌표로 되돌렸는데 바뀐 것으로 본다`);
            // 전체 화면으로 되돌리기도 바뀐 것이다
            c.resetSearchRegions();
            assert.strictEqual(dirty(), true, `${cond.cond_type}: 전체 화면으로 바꿨는데 바뀐 것으로 안 본다`);
        } else {
            await capture([5, 6, 70, 80]);
            assert.strictEqual(dirty(), true);
            c.resetSearchRegions();
            assert.strictEqual(dirty(), false, `${cond.cond_type}: 전체 화면(처음 모양)으로 되돌렸는데 바뀐 것으로 본다`);
            await capture([5, 6, 70, 80]);
        }
        // ESC: 묻고, 버리지 않으면 편집 내용과 영역 변경이 그대로
        const pending = clone(c.search_regions);
        const asked = confirms.length;
        confirmAnswer = false;
        context.closeTopModalOnEscape();
        await new Promise(r => setTimeout(r, 0));
        assert.strictEqual(confirms.length, asked + 1, `${cond.cond_type}: ESC에서 묻지 않았다`);
        assert.strictEqual(modal.style.display, 'flex');
        assert.deepStrictEqual(clone(c.search_regions), pending, `${cond.cond_type}: 버리지 않았는데 영역 변경이 사라졌다`);
        // 취소 버튼: 같은 확인, 버리면 닫히고 저장 데이터는 그대로(아무것도 보내지 않는다)
        c.posts = [];
        confirmAnswer = true;
        await c.requestCloseConditionModal();
        assert.strictEqual(confirms.length, asked + 2, `${cond.cond_type}: 취소에서 묻지 않았다`);
        assert.strictEqual(modal.style.display, 'none');
        assert.strictEqual(c.posts.length, 0, '버렸는데 무언가 보냈다');
        assert.deepStrictEqual(clone(cond.search_regions || []), stored, `${cond.cond_type}: 버렸는데 저장 데이터가 바뀌었다`);
    }
    // 저장: 보낸 좌표는 저장 형식·순서 그대로이고, 저장 뒤(새 상태로) 다시 열면 바뀐 것이 없다
    open(() => c.openEditConditionModal(0));
    await capture([7, 8, 900, 600]);
    assert.strictEqual(dirty(), true);
    c.posts = [];
    await c.saveCondition();
    assert.strictEqual(modal.style.display, 'none', '저장했는데 창이 남아 있다');
    const savedRegions = c.posts.find(p => p.p === 'condition/edit').b.search_regions;
    assert.deepStrictEqual(clone(savedRegions), [[100, 200, 1506, 950], [7, 8, 900, 600]], '보낸 영역 좌표가 바뀌었다');
    state.conditions[0].search_regions = clone(savedRegions);     // 서버가 저장한 새 상태
    open(() => c.openEditConditionModal(0));
    assert.strictEqual(dirty(), false, '저장 뒤 새 상태로 다시 열었는데 바뀐 것으로 본다');
    c.closeConditionModal();

    console.log('condition editor name/dirty tests passed');
})().catch(e => { console.error(e); process.exit(1); });
