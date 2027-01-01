// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 홈의 '액션 목록' = 한 목록(구조 정리 B 1단계, 2026-11-14). 매크로 전체를 위에서 아래로 보여 준다:
// 맨 위 전체 반복, 기다리기, 사이클(사이클) 안의 스텝, '창 안에서'·'이 부분 반복' 사이클, 뒤에서 도는 감시.
// 지키는 것: 사이클 탭과 같은 번호, 구조용 칸(트리거 끝·녹화 묶음)은 줄이 없다, ↑↓는 그 사이클 안에서 보이는 이웃 줄을
// 넘는다(액션을 트리거 너머로 내리면 짝 사이에 끼지 않고 트리거 끝 뒤로), 줄을 누르면 고치는 자리로 간다(보기만),
// 못 그리는 매크로는 까닭과 함께 고급 보기로 안내한다. 엔진 순서와 같은지는 tests/test_one_list_parity.py.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const OL = require(path.join(ROOT, 'frontend', 'onelist.js'));
const els = {};
const el = id => (els[id] = els[id] || { id, innerHTML: '', textContent: '', value: '', dataset: {}, style: {}, classList: { toggle() {} } });
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: { OrnelOneList: OL },
    document: { getElementById: el, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);
const posts = [];
d.post = (url, body) => posts.push([url, JSON.parse(JSON.stringify(body))]);
const reveals = [];
d.revealFromRunMap = t => reveals.push(t);

const state = {
    actions: { a: { id: 'a', name: '열기', type: 'single', coords: [[1, 1]] }, b: { id: 'b', name: '', type: 'single', coords: [[2, 2]] },
        c: { id: 'c', name: '저장', type: 'key_down', key: 's', modifiers: ['ctrl'], coords: [[0, 0]] } },
    conditions: [{ name: '창 표시됨', cond_type: 'variable', var_name: 'x', var_operator: '==', var_value: 1 },
        { name: '조건 2', cond_type: 'time', time_mode: 'daily', scheduled_time: '09:00:00' }],
    current_cycle_idx: 0,
    cycles: [{ name: '사이클 1', actions: [
        { action_id: 'a' },                                       // 0  → 1
        { type: 'trigger', cond_index: 0, timeout: 5 },           // 1  → 2
        { type: 'trigger_end' },                                  // 2  (줄 없음)
        { action_id: 'b', enabled: false },                       // 3  → 3
        { type: 'record_group_start' },                           // 4  (줄 없음)
        { action_id: 'c' },                                       // 5  → 4
        { type: 'record_group_end' },                             // 6  (줄 없음)
    ] }, { name: '메모 작성', window_binding: { enabled: true, title_pattern: '메모장' },
        actions: [{ action_id: 'c' }, { type: 'trigger', cond_index: 0, check_once: true, after_trigger: 'stop' }, { type: 'trigger_end' }] },
    { name: '사용하지 않는 것', actions: [{ action_id: 'a' }] }],
    global_sequence: [
        { type: 'trigger', condition_index: 1, target_type: 'none' },
        { type: 'cycle', cycle_index: 0 },
        { type: 'cycle', cycle_index: 1, loop_mode: 'count', loop_count: 5, interval: 2 },
        { type: 'trigger', condition_index: 0, is_background: true, target_type: 'none', after_trigger: 'stop' },
    ],
    global_settings: { loop_mode: 'count', loop_count: 2 },
};
d.appState = state;
const count = (text, needle) => text.split(needle).length - 1;

// 그리기 - 매크로 전체가 실행 순서대로
d.renderHomeOrder(state);
const out = els['home-order-list'].innerHTML;
const order = ['🔁 전체 반복: 2회', '⏳ 매일 09:00까지 대기', '사이클 1', '열기', '⏳ 조건 대기: 창 표시됨', '메모 작성', '저장', '🔀 조건 분기: 창 표시됨', '감시: 창 표시됨', '사용하지 않는 것'];
let at = -1;
order.forEach(word => {
    const next = out.indexOf(word, at + 1);
    assert(next > at, `'${word}'이(가) 없거나 순서가 다르다`);
    at = next;
});
assert.strictEqual(count(out, 'class="ol-row ol-row-'), 4 + 2 + 1 + 1, '구조용 칸까지 줄로 그렸거나 줄이 빠졌다');
assert(out.includes('꺼짐'), '꺼둔 액션 표시가 없다');
assert(/<span class="step-no">4<\/span>/.test(out), '사이클 탭과 번호가 다르다');
// 사이클: 창 안에서 · 이 부분 반복 · 실행 후 대기. '창 바인딩'이라는 말은 쓰지 않는다
assert(out.includes('🪟 창 안에서: 메모장') && out.includes('🔁 이 부분 반복: 5회') && out.includes('실행 후 2초 대기'));
assert(!out.includes('창 바인딩'));
assert.strictEqual(count(out, 'is-framed'), 1, '창·반복이 없는 사이클에도 사이클 테두리를 둘렀다');
// 조건이 실제로 보는 것을 이름 옆에 말한다(이름만으로는 '창 뜸'이 화면인지 변수인지 모른다 - 5차 대리 사용자)
assert(out.includes('x = 1 — 맞으면 매크로 즉시 정지') || out.includes('x == 1 — 맞으면 매크로 즉시 정지'), '조건 분기 줄에 조건 내용이 없다');
// 시간까지 그냥 기다리는 줄은 이름이 다 말하므로 둘째 글이 없다('감지되면…맞을 때까지'가 시각에는 어색했다)
assert(!/매일 09:00까지 대기<\/span><span class="ol-sub"/.test(out), '시간 대기 줄에 군더더기 설명이 붙었다');
// 반복 표시와 '반복·대기 고치기'는 그 줄의 설정 창을 연다(탭만 바뀌면 잘못 누른 줄 안다)
assert.strictEqual(count(out, 'data-ol-act="edit-box" data-index="2"'), 2);
assert(out.includes('↺ 끝까지 실행하면') && !out.includes('↑ 끝까지 실행하면'));
// 조건 분기 줄은 머리말을 두 번 말하지 않는다
assert(!out.includes('🔀 한 번 확인'));
// 새 액션이 들어갈 자리는 고른 사이클의 끝 하나
assert.strictEqual(count(out, '새 액션 추가 위치'), 1);
assert(out.indexOf('새 액션 추가 위치') < out.indexOf('메모 작성'), '새 액션 위치가 선택한 사이클 끝이 아니다');
assert(out.includes('실행 순서에 없어 실행되지 않는 사이클') && out.includes('줄 '), '홈 목록은 사이클·줄이라고 말한다');
assert(els['home-order-where'].innerHTML.includes('추가할 사이클:'), '어디에 들어가는지 말하지 않는다');
assert(els['home-order-where'].innerHTML.includes('<select'), '사이클이 둘 이상인데 선택할 수 없다');
assert(!/undefined|NaN|\[object/.test(out + els['home-order-where'].innerHTML));

// 실행 흐름에 없는 사이클을 골라 두면 '만들어도 실행 안 됨'을 그 자리에서 말한다
d.renderHomeOrder(Object.assign({}, state, { current_cycle_idx: 2 }));
assert(els['home-order-where'].innerHTML.includes('실행 순서에 없어 실행되지 않습니다'));
d.renderHomeOrder(state);
assert(!els['home-order-where'].innerHTML.includes('실행 순서에 없어 실행되지 않습니다'));

// 사이클이 하나뿐이고 창·반복이 없으면 사이클 이름 없이 줄만(처음 쓰는 사람에게 '사이클'을 내밀지 않는다)
const single = { actions: state.actions, conditions: state.conditions, current_cycle_idx: 0,
    cycles: [{ name: '사이클 1', actions: [{ action_id: 'a' }] }], global_sequence: [{ type: 'cycle', cycle_index: 0 }],
    global_settings: { loop_mode: 'count', loop_count: 1 } };
d.renderHomeOrder(single);
assert(!els['home-order-list'].innerHTML.includes('ol-box-head'));
assert(els['home-order-list'].innerHTML.includes('없음 (한 번 실행)'));
assert(!els['home-order-list'].innerHTML.includes('처음으로 돌아가'));

// 빈 사이클
d.renderHomeOrder(Object.assign({}, single, { cycles: [{ name: '사이클 1', actions: [] }] }));
assert(els['home-order-list'].innerHTML.includes('액션이 없습니다'));

// 내용이 있으면 목록이 액션 추가 단추들 위로 온다(빈 새 매크로는 단추가 먼저) - 5차 대리 사용자: 맨 아래라 스크롤해야 보였다
const groups = { on: null, classList: { toggle(name, v) { if (name === 'has-macro') groups.on = !!v; } } };
els['home-order-list'].closest = sel => (sel === '.action-groups' ? groups : null);
d.renderHomeOrder(Object.assign({}, single, { cycles: [{ name: '사이클 1', actions: [] }] }));
assert.strictEqual(groups.on, false, '빈 매크로인데 목록을 위로 올렸다');
d.renderHomeOrder(single);
assert.strictEqual(groups.on, true, '내용이 있는데 목록이 아래에 있다');
d.renderHomeOrder(Object.assign({}, state, { global_sequence: state.global_sequence.concat([{ type: 'cycle', cycle_index: 0 }]) }));
assert.strictEqual(groups.on, true, '못 그리는 매크로의 안내도 위에서 보여야 한다');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');
assert(css.includes('.action-groups.has-macro > .home-order { order: -1;'));

// 한 목록으로 못 그리는 매크로: 줄을 그리지 않고 까닭과 고급 보기 안내
d.renderHomeOrder(Object.assign({}, state, { global_sequence: state.global_sequence.concat([{ type: 'cycle', cycle_index: 0 }]) }));
const adv = els['home-order-list'].innerHTML;
assert(adv.includes('고급 보기에서 편집') && adv.includes('내용은 변경되지 않았고') && adv.includes('사이클 ‘사이클 1’'));
assert(!adv.includes('ol-row'));
d.renderHomeOrder(state);

// 줄을 누르면 고치는 자리로 간다(보기만 - 여기서 고치지 않는다)
const click = data => d._onHomeListClick({ target: { closest: () => ({ dataset: data }) } });
click({ olAct: 'open-step', ci: '1', raw: '0' });
click({ olAct: 'open-global', index: '2' });
click({ olAct: 'open-repeat' });
click({ olAct: 'open-cycle', ci: '1' });
assert.deepStrictEqual(JSON.parse(JSON.stringify(reveals)), [{ kind: 'step', cycleIndex: 1, rawIndex: 0 }, { kind: 'global', index: 2 },
    { kind: 'globalRepeat' }, { kind: 'cycle', cycleIndex: 1 }]);
assert.strictEqual(posts.length, 0, '줄을 눌렀는데 무언가를 변경했다');
const opened = [];
d.openCycleStepModal = (...a) => opened.push(a);
context.setTimeout = fn => fn();
click({ olAct: 'edit-box', index: '2' });
assert.deepStrictEqual(JSON.parse(JSON.stringify(opened)), [[2, null, true]], '반복·대기 수정이 설정 창을 열지 않는다');
assert.strictEqual(reveals.length, 4, '반복·대기 수정이 탭을 변경했다 - 홈에 그대로 있어야 한다(6차 대리 사용자)');

// 옮기기: 액션 a(0)를 아래로 → 트리거 짝 뒤(2)로, 짝 사이(1)가 아니다
posts.length = 0; d.moveHomeOrderStep(0, 1);
assert.deepStrictEqual(posts[0][1], { cycle_index: 0, from_index: 0, to_index: 2 });
// 액션 b(3)를 위로 → 보이는 이웃은 트리거(1). trigger_end(2)에 끼지 않는다
posts.length = 0; d.moveHomeOrderStep(3, -1);
assert.deepStrictEqual(posts[0][1], { cycle_index: 0, from_index: 3, to_index: 1 });
// 액션 c(5)를 위로 → 녹화 묶음 표시(4)를 건너 b(3)
posts.length = 0; d.moveHomeOrderStep(5, -1);
assert.deepStrictEqual(posts[0][1], { cycle_index: 0, from_index: 5, to_index: 3 });
// 맨 끝에서 아래로 / 맨 앞에서 위로 → 아무것도 보내지 않는다
posts.length = 0; d.moveHomeOrderStep(5, 1); d.moveHomeOrderStep(0, -1);
assert.strictEqual(posts.length, 0);
// 트리거를 아래로 → 다음 보이는 줄(b, 3)로 보내고 짝 처리는 서버가 한다
posts.length = 0; d.moveHomeOrderStep(1, 1);
assert.deepStrictEqual(posts[0][1], { cycle_index: 0, from_index: 1, to_index: 3 });
// 다른 사이클의 줄은 그 사이클 안에서 옮긴다(고른 사이클이 아니라)
posts.length = 0; click({ olAct: 'move', ci: '1', raw: '0', dir: '1' });
assert.deepStrictEqual(posts[0][1], { cycle_index: 1, from_index: 0, to_index: 2 });
// ── 목록에서 고치기(구조 정리 B 2단계) ──────────────────────────────────────
// 서버 쪽 약속(나누기·합치기는 도는 순서를 바꾸지 않는다)은 tests/test_one_list_edit.py가 진짜 엔진으로 본다.
d.renderHomeOrder(state);
const ed = els['home-order-list'].innerHTML;
// 사이클의 맨 아래 줄 ↓ / 맨 위 줄 ↑는 붙어 있는 옆 사이클로 넘어간다. 기다리기가 사이에 있으면 넘지 않는다
assert(ed.includes('data-ol-act="transfer" data-ci="0" data-raw="5" data-to="1" data-end="0"'), '맨 아래 줄을 아래 사이클로 전송할 수 없다');
assert(ed.includes('data-ol-act="transfer" data-ci="1" data-raw="0" data-to="0" data-end="1"'), '맨 위 줄을 위 사이클로 전송할 수 없다');
assert(!ed.includes('data-ol-act="transfer" data-ci="0" data-raw="0"'), '대기 너머로 줄을 전송하려 한다');
// ✂ 나누기는 둘째 줄부터, 위 사이클과 합치기는 바로 위가 사이클일 때만
assert.strictEqual(count(ed, 'data-ol-act="split" data-ci="0"'), 3);
assert(!ed.includes('data-ol-act="split" data-ci="0" data-raw="0"'), '첫 줄에서는 분리할 것이 없다');
assert.strictEqual(count(ed, 'data-ol-act="merge"'), 1);
assert(ed.includes('data-ol-act="merge" data-ci="1"'));
// 실행 흐름의 줄(기다리기·사이클)을 통째로 옮기는 단추 - 맨 위는 위로, 맨 아래는 아래로 못 간다
assert(/disabled data-ol-act="move-flow" data-index="0" data-dir="-1">▲/.test(ed) && /aria-label="이 조건 대기를 아래로"  data-ol-act="move-flow" data-index="0" data-dir="1">▼/.test(ed));
assert(/disabled data-ol-act="move-flow" data-index="2" data-dir="1"/.test(ed));
// 기다리기 줄에서 조건(시각)을 바로 고친다 - 5차 대리 사용자가 가장 크게 헤맨 곳
assert(ed.includes('data-ol-act="edit-cond" data-cond="1"') && ed.includes('시각 수정'));
assert(ed.includes('data-ol-act="edit-cond" data-cond="0"') && ed.includes('조건 수정'));
assert(ed.includes('data-ol-act="add-wait" data-ci="0"') && ed.includes('data-ol-act="add-branch" data-ci="0"'));
// 🔁 이 줄만 되풀이: 실행되는 동작 줄에만(기다리기·조건 분기·꺼진 줄에는 없다) - 6차 대리 사용자: '반복하려면 가위'는 떠올리기 어려웠다
assert(ed.includes('data-ol-act="repeat-row" data-ci="0" data-raw="0"') && ed.includes('data-ol-act="repeat-row" data-ci="0" data-raw="5"'));
assert(!ed.includes('data-ol-act="repeat-row" data-ci="0" data-raw="1"'), '대기 줄에 반복 버튼이 있다');
assert(!ed.includes('data-ol-act="repeat-row" data-ci="0" data-raw="3"'), '꺼진 줄에 반복 버튼이 있다');
assert.strictEqual(count(ed, 'data-ol-act="repeat-row"'), 3);

const sent = [];
d.post = async (url, body, opts) => { sent.push([url, JSON.parse(JSON.stringify(body)), JSON.parse(JSON.stringify(opts || null))]); return sent.reply || { status: 'moved' }; };
const toasts = [], notices = [];
d.showToast = (m, o) => toasts.push([m, o]);
d.notify = async (m, t) => { notices.push([m, t]); };
d._requestSucceeded = (res, ok) => !!res && res.status === ok;
const flowMoves = [], condEdits = [];
d.moveGlobalItem = (i, delta) => flowMoves.push([i, delta]);
d.openEditConditionModal = i => condEdits.push(i);
const tick = () => new Promise(r => setImmediate(r));
(async () => {
    click({ olAct: 'transfer', ci: '0', raw: '5', to: '1', end: '0' });
    await tick();
    assert.deepStrictEqual(sent[0].slice(0, 2), ['cycle/step/transfer', { cycle_index: 0, step_index: 5, to_cycle_index: 1, to_end: false }]);
    assert.deepStrictEqual(sent[0][2], { tab: 'cycle' }, '사이클 탭의 실행 취소에 남겨야 한다');
    // 다른 창·다른 횟수의 사이클로 가면 달라지는 것을 말한다(같으면 말하지 않는다)
    assert.strictEqual(toasts.length, 1);
    assert(toasts[0][0].includes('‘메모 작성’ 사이클로') && toasts[0][0].includes('‘창 안에서: 메모장’로 실행') && toasts[0][0].includes('한 번 → 5회'), toasts[0][0]);
    assert.strictEqual(d._homeTransferNote(0, 0), '');
    toasts.length = 0;
    sent.reply = { status: 'split', note: '' };
    click({ olAct: 'split', ci: '0', raw: '3' });
    await tick();
    assert.deepStrictEqual(sent[1].slice(0, 2), ['cycle/split', { cycle_index: 0, step_index: 3 }]);
    assert(toasts[0][0].includes('사이클을 분리했습니다') && toasts[0][1].actionLabel.includes('실행 취소'));
    // 서버가 거절하면 까닭을 그대로 보여 준다
    sent.reply = { status: 'error', message: "두 사이클의 '창 안에서' 설정이 달라 병합할 수 없습니다." };
    click({ olAct: 'merge', ci: '1' });
    await tick();
    assert.deepStrictEqual(sent[2].slice(0, 2), ['cycle/merge', { cycle_index: 1 }]);
    assert(notices[0][0].includes('창 안에서'), '거절한 이유를 표시하지 않는다');
    // 🔁: 고를 수 있는 사이클이면 그 줄을 골라 둔 채 '[  ]번 되풀이' 막대를 연다(서버는 묶기 때 - tests/test_repeat_selected.js).
    // 위의 동기 코드가 다른 매크로를 마지막으로 그렸으니 이 매크로로 다시 그린다.
    d.renderHomeOrder(state);
    const sentBefore = sent.length;
    click({ olAct: 'repeat-row', ci: '0', raw: '5' });
    await tick();
    assert.deepStrictEqual(JSON.parse(JSON.stringify(d._homePick)), { ci: 0, a: 5, b: 5 }, '그 줄을 선택해 둔 막대가 열려야 한다');
    assert(els['home-order-list'].innerHTML.includes('ol-pick-count'), '횟수 칸이 보여야 한다');
    assert.strictEqual(sent.length, sentBefore, '횟수를 받기 전에 분리하면 안 된다');
    click({ olAct: 'pick-cancel' });
    assert.strictEqual(d._homePick, null);
    // 고를 수 없는 사이클(여기서는 이미 5회 되풀이하는 '메모 쓰기')는 예전 길: 서버가 떼어 주면 반복 창을 '횟수 지정'으로 연다.
    // 거절이면 까닭만 보이고 창은 안 연다
    const loopMode = { value: 'once' }, loopCount = { value: '1' };
    els['step-loop-mode'] = loopMode; els['step-loop-value'] = loopCount;
    let modeChanged = 0;
    d.onStepLoopModeChange = () => { modeChanged += 1; };
    d.getAppState = async () => {};
    opened.length = 0; toasts.length = 0; notices.length = 0;
    sent.reply = { status: 'isolated', cycle_index: 3, sequence_index: 2, changed: true };
    click({ olAct: 'repeat-row', ci: '1', raw: '0' });
    await tick();
    assert.deepStrictEqual(sent[sent.length - 1].slice(0, 2), ['cycle/isolate', { cycle_index: 1, step_index: 0 }]);
    assert.deepStrictEqual(JSON.parse(JSON.stringify(opened)), [[2, null, true]], '반복 창을 열지 않았다');
    assert(loopMode.value === 'count' && loopCount.value === 2 && modeChanged === 1, '횟수 칸이 바로 보여야 한다');
    assert(toasts[0][0].includes('새 사이클로 분리했습니다') && toasts[0][1].actionLabel.includes('실행 취소'));
    sent.reply = { status: 'error', message: '이 사이클은 두 곳 이상에서 사용되어 여기서 분리할 수 없습니다.' };
    opened.length = 0;
    click({ olAct: 'repeat-row', ci: '1', raw: '0' });
    await tick();
    assert(notices[0][0].includes('두 곳 이상') && opened.length === 0);
    // ✏️ 이름 고치기: 이름 자리가 글자 칸이 되고 Enter로 저장(사이클 탭의 되돌리기에 남김), Esc·같은 이름이면 아무것도 안 보낸다
    const mkInput = () => ({ listeners: {}, setAttribute() {}, focus() {}, select() {}, addEventListener(k, f) { this.listeners[k] = f; } });
    let input = null;
    context.document.createElement = () => (input = mkInput());
    const renameBtn = () => ({ dataset: { olAct: 'rename', ci: '1' }, hidden: false,
        closest: () => ({ querySelector: () => ({ replaceWith() {} }) }) });
    const rename = () => { const b = renameBtn(); d._onHomeListClick({ target: { closest: () => b } }); return b; };
    const key = k => input.listeners.keydown({ key: k, preventDefault() {}, stopPropagation() {} });
    sent.reply = { status: 'success' };
    let before = sent.length;
    const b1 = rename();
    assert(b1.hidden === true && input.value === '메모 작성' && input.maxLength === 60);
    input.value = '  메모 다섯 번  '; key('Enter'); await tick();
    assert.deepStrictEqual(sent[sent.length - 1], ['cycle/edit', { cycle_index: 1, name: '메모 다섯 번' }, { tab: 'cycle' }]);
    before = sent.length;
    rename(); input.value = '다른 이름'; key('Escape'); input.listeners.blur(); await tick();
    assert.strictEqual(sent.length, before, 'Esc로 취소했는데 이름을 전송했다');
    rename(); input.listeners.blur(); await tick();
    rename(); input.value = '   '; key('Enter'); await tick();
    assert.strictEqual(sent.length, before, '변경된 게 없거나 빈 이름인데 전송했다');
    assert(ed.includes('data-ol-act="rename" data-ci="1"') && ed.includes('data-ol-act="rename" data-ci="0"'));
    sent.reply = { status: 'moved' };
    click({ olAct: 'move-flow', index: '0', dir: '1' });
    click({ olAct: 'edit-cond', cond: '1' });
    assert.deepStrictEqual(flowMoves, [[0, 1]]);
    assert.deepStrictEqual(condEdits, [1]);
    console.log('home order passed');
})().catch(e => { console.error(e); process.exit(1); });

// 감싸는 트리거의 끝 찾기
assert.strictEqual(d._triggerEndIndex([{ type: 'trigger' }, { type: 'trigger' }, { type: 'trigger_end' }, { action_id: 'a' }, { type: 'trigger_end' }], 0), 4);

// 화면과 도움말
assert(html.includes('id="home-order-list"') && html.includes('id="home-order-where"'));
assert(html.indexOf('/static/flowchart.js?v=') < html.indexOf('/static/onelist.js?v=')
    && html.indexOf('/static/onelist.js?v=') < html.indexOf('/static/main.js?v='), 'onelist.js는 flowchart.js 뒤, main.js 앞에 불러야 한다');
assert(source.includes("'global_sequence', 'global_cycles', 'global_settings')) this.renderHomeOrder(s);"), '실행 순서·전체 반복이 변경돼도 목록을 다시 그려야 한다');
const help = html.slice(html.indexOf('id="help-start-pane"'));
assert(help.includes('액션 목록'), '도움말에 홈의 액션 목록이 없다');
assert(help.includes('창 안에서') && help.includes('이 부분 반복'), '도움말에 한 목록의 사이클 설명이 없다');
const mapHelp = html.slice(html.indexOf('id="help-home-pane"'), html.indexOf('id="help-simple-pane"'));   // 3단계: 🏠 홈의 목록으로 옮김
assert(mapHelp.includes('사이클 분리') && mapHelp.includes('위 사이클과 병합') && mapHelp.includes('조건 대기 추가'), '도움말에 목록에서 수정이 없다');
assert(mapHelp.includes('이 줄만 반복'), '도움말에 이 줄만 반복이 없다');
assert(mapHelp.includes('사이클 이름 수정'), '도움말에 사이클 이름 수정이 없다');
// 판 제목: 내용이 있으면 '지금 매크로(: 파일 이름)', 비어 있으면 '액션 추가'
assert(html.includes('id="home-panel-title"') && html.includes('class="home-add-title"'));
d.currentFilename = '아침준비.json';
d.renderHomeOrder(state);
assert.strictEqual(els['home-panel-title'].textContent, '현재 매크로: 아침준비');
d.currentFilename = null;
d.renderHomeOrder(state);
assert.strictEqual(els['home-panel-title'].textContent, '현재 매크로');
d.renderHomeOrder(Object.assign({}, single, { cycles: [{ name: '사이클 1', actions: [] }] }));
assert.strictEqual(els['home-panel-title'].textContent, '액션 추가');
// 사이클 실행 설정 창: '방식'이 둘이라 헷갈렸다 → 이름을 나누고 괄호 영어를 뺀다
assert(html.includes('>대기 방식</label>') && html.includes('>반복 방식</label>'));
assert(!/\((Fixed|Random|Sequence|Expression|Once|Count|Duration)\)/.test(html), '설정 창에 괄호 영어가 남았다');
