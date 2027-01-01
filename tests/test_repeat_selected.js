// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 여러 줄 묶어 되풀이(2026-11-20, 처음 쓰는 사람 시험 7차 #8). 예전엔 ✂를 위·아래로 두 번 누른 뒤 '반복·대기 고치기'.
// 지키는 것:
//   - 목록 아래 '<span class="ui-icon ui-icon-repeat" aria-hidden="true"></span> 여러 줄 묶어 되풀이'는 두 줄 이상인 사이클이 있을 때만 보인다
//   - 고르는 중: 줄마다 체크칸, 줄을 눌러도 다른 화면으로 가지 않고 고르기만 한다, 옮기기·나누기 단추는 숨긴다
//   - 처음 줄과 끝 줄을 누르면 사이도 함께, 끝 줄을 다시 누르면 하나씩 빠진다, 다른 사이클의 줄이면 그 사이클에서 새로
//   - 막대 "[  ]번 되풀이 [이름(선택)] [묶기]": 횟수(2~9999)를 넣어야 묶기가 켜지고, 묶기(또는 Enter)는 고른 처음·끝 줄과
//     loop_count(와 이름)를 /cycle/isolate 한 번에 보낸다 - 서버가 나누기와 횟수를 한 기록으로(2026-11-21 9차)
//   - 줄의 🔁(이 줄만 되풀이)도 그 줄을 골라 둔 채 같은 막대를 연다
//   - 서버 쪽(순서가 그대로인지)은 tests/test_one_list_edit.py
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const OL = require(path.join(ROOT, 'frontend', 'onelist.js'));
const els = {};
const el = id => (els[id] = els[id] || { id, innerHTML: '', textContent: '', value: '', classList: { toggle() {} } });
const context = vm.createContext({ console, setTimeout: () => 0, clearTimeout, Math, Date, JSON, window: { OrnelOneList: OL },
    document: { getElementById: el, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);

const act = (id, name) => ({ id, name, type: 'single', coords: [[1, 1]] });
const state = {
    actions: { a: act('a', '열기'), b: act('b', '메일 확인'), c: act('c', 'Enter'), e: act('e', '저장') },
    conditions: [{ name: '창 표시됨', cond_type: 'variable', var_name: 'x', var_operator: '==', var_value: 1 }],
    current_cycle_idx: 0,
    cycles: [
        { name: '사이클 1', actions: [{ action_id: 'a' }, { type: 'trigger', cond_index: 0 }, { type: 'trigger_end' },
            { action_id: 'b' }, { action_id: 'c' }, { action_id: 'e' }] },
        { name: '끝', actions: [{ action_id: 'e' }, { action_id: 'a' }] },
        { name: '혼자', actions: [{ action_id: 'a' }] },
    ],
    global_sequence: [{ type: 'cycle', cycle_index: 0 }, { type: 'cycle', cycle_index: 1 }],
    global_settings: { loop_mode: 'count', loop_count: 1 },
};
d.appState = state;
const model = OL.buildOneList(state, d);
const render = pick => OL.renderOneListHtml(model, { placing: true, pick });
const count = (text, needle) => text.split(needle).length - 1;

// ── 들어가는 단추 ──
assert(render(null).includes('data-ol-act="pick-start"'), '두 줄 이상인 사이클이 있으면 보인다');
const one = OL.buildOneList(Object.assign({}, state, { cycles: [state.cycles[2]], current_cycle_idx: 0,
    global_sequence: [{ type: 'cycle', cycle_index: 0 }] }), d);
assert(!OL.renderOneListHtml(one, { placing: true }).includes('pick-start'), '한 줄짜리면 그 줄의 🔁로 충분하다');
assert(OL.renderOneListHtml(model, { placing: false }).includes('pick-start'), '새 액션 추가를 꺼도 보인다');

// ── 고르는 중의 화면 ──
let html0 = render({ ci: null });
assert(html0.includes('ol-pick-bar') && html0.includes('처음 줄과 끝 줄'));
assert(/data-ol-act="pick-done" disabled/.test(html0), '아무것도 안 선택했으면 확정 버튼이 꺼져 있다');
assert.strictEqual(count(html0, 'class="ol-pick"'), 7, '실행 흐름에 놓인 사이클의 줄마다 체크칸(사용하지 않는 사이클은 없다)');
assert(!html0.includes('data-ol-act="open-step"') && !html0.includes('data-ol-act="split"') && !html0.includes('data-ol-act="move"'),
    '선택하는 중에는 다른 화면으로 가거나 이동하는 버튼이 없다');
assert(!html0.includes('pick-start') && !html0.includes('add-wait') && !html0.includes('ol-here'));

// ── 고르기 규칙 ── 줄 원래 번호: 사이클 1 = 0(열기) 1(기다리기) 3(메일 확인) 4(Enter) 5(저장)
let p = OL.nextPick(model, { ci: null }, 0, 3);
assert.deepStrictEqual(p, { ci: 0, a: 3, b: 3, moved: false });
p = OL.nextPick(model, p, 0, 4);
assert.deepStrictEqual([p.a, p.b], [3, 4]);
let range = OL.pickRange(model, p);
assert.deepStrictEqual(range.rows.map(r => r.label.split(' — ')[0]), ['메일 확인', 'Enter']);
let shown = render(p);
assert(shown.includes('3~4번 2줄') && /data-ol-act="pick-done" disabled/.test(shown), '횟수를 입력하기 전에는 묶기가 꺼져 있다');
assert(/class="input-field ol-pick-count"[^>]*value=""[^>]*aria-label="몇 번 반복할지/.test(shown), '횟수 칸은 비어 있고 이름이 붙어 있다');
assert(shown.includes('ol-pick-name') && shown.includes('>묶기</button>') && !shown.includes('몇 번 반복할지 정하기'));
assert(!/data-ol-act="pick-done" disabled/.test(render(Object.assign({}, p, { n: '3' }))), '횟수를 입력하면 묶기가 켜진다');
for (const bad of ['', '1', '0', '-2', '2.5', 'abc', '10000', ' ', '٣']) {
    assert.strictEqual(OL.pickCount(bad), null, `틀린 횟수 ${JSON.stringify(bad)}`);
    assert(/data-ol-act="pick-done" disabled/.test(render(Object.assign({}, p, { n: bad }))), `틀린 횟수 ${JSON.stringify(bad)}로 묶기가 켜졌다`);
}
assert.strictEqual(OL.pickCount(' 12 '), 12);
assert.strictEqual(OL.pickCount('9999'), 9999);
assert(!OL.pickReady(model, { ci: null, n: '3' }), '줄을 안 선택했으면 횟수가 있어도 묶을 수 없다');
assert(render(Object.assign({}, p, { n: '3', name: '<b>x' })).includes('value="&lt;b&gt;x"'), '이름 칸 글은 그대로 보이게 변경해 입력한다');
assert(render({ ci: 0, a: 3, b: 3 }).includes('3번 줄</b>을 선택했습니다'));
assert.strictEqual(count(shown, 'is-picked'), 2);
p = OL.nextPick(model, p, 0, 0);                      // 위로 넓히면 사이(기다리기)도 함께
assert.deepStrictEqual(OL.pickRange(model, p).rows.map(r => r.no), [1, 2, 3, 4]);
p = OL.nextPick(model, p, 0, 0);                      // 끝 줄을 다시 누르면 빠진다
assert.deepStrictEqual(OL.pickRange(model, p).rows.map(r => r.rawIndex), [1, 3, 4]);
p = OL.nextPick(model, p, 0, 3);                      // 가운데를 누르면 거기까지로
assert.deepStrictEqual(OL.pickRange(model, p).rows.map(r => r.rawIndex), [1, 3]);
p = OL.nextPick(model, p, 1, 0);                      // 다른 사이클 → 거기서 새로
assert.deepStrictEqual(p, { ci: 1, a: 0, b: 0, moved: true });
assert(render(p).includes('다른 사이클의 줄이라 새로 선택했습니다'));
p = OL.nextPick(model, p, 1, 0);                      // 하나뿐인 줄을 다시 누르면 비운다
assert.strictEqual(OL.pickRange(model, p), null);
assert.deepStrictEqual(OL.nextPick(model, { ci: null }, 2, 0), { ci: null }, '실행 흐름에 없는 사이클은 선택할 수 없다');

// ── main.js: 누르기 → 서버 부르기 ──
const posts = [];
d.renderHomeOrder = () => {};
d.post = async (url, body) => { posts.push([url, body]); return { status: 'isolated', cycle_index: 3, sequence_index: 1, changed: true, count: 2 }; };
d.getAppState = async () => {};
const toasts = [], opened = [];
d.showToast = (m, o) => toasts.push([m, o]);
d.openCycleStepModal = (...a) => opened.push(a);
d._homeListModel = model;
const click = data => d._onHomeListClick({ target: { closest: () => ({ dataset: data }) } });
(async () => {
    click({ olAct: 'pick-start' });
    assert.strictEqual(JSON.stringify(d._homePick), '{"ci":null}');
    // 막대의 칸에 쓰는 것: 다시 그리지 않고 고르기 상태와 묶기 단추만 맞춘다
    const doneBtn = { disabled: true };
    const typed = (cls, value) => d._onHomePickInput({ target: { value, classList: { contains: c => c === cls },
        closest: () => ({ querySelector: () => doneBtn }) } });
    typed('ol-pick-count', '3');
    assert.strictEqual(doneBtn.disabled, true, '줄을 안 선택했으면 횟수가 있어도 꺼져 있다');
    click({ olAct: 'pick', ci: '0', raw: '3' });
    click({ olAct: 'pick', ci: '0', raw: '4' });
    assert.strictEqual(d._homePick.n, '3', '줄을 눌러 다시 그려도 추가해 둔 횟수가 남는다');
    typed('ol-pick-count', '1');
    assert.strictEqual(doneBtn.disabled, true, '1번은 반복이 아니다');
    click({ olAct: 'pick-done' });
    await new Promise(r => setImmediate(r));
    assert.deepStrictEqual(posts, [], '꺼진 묶기로는 아무것도 전송하지 않는다');
    typed('ol-pick-count', '3');
    assert.strictEqual(doneBtn.disabled, false);
    typed('ol-pick-name', '  메일 세 번 ');
    click({ olAct: 'pick-done' });
    await new Promise(r => setImmediate(r));
    assert.strictEqual(d._homePick, null, '묶으면 선택을 종료한다');
    assert.strictEqual(JSON.stringify(posts), JSON.stringify([['cycle/isolate',
        { cycle_index: 0, step_index: 3, end_step_index: 4, loop_count: 3, name: '메일 세 번' }]]));
    assert.strictEqual(toasts.length, 1);
    assert.strictEqual(toasts[0][0], '선택한 2줄을 3번 반복합니다.');
    assert(toasts[0][1].actionLabel.includes('실행 취소') && toasts[0][1].moreLabel === '자세히');
    assert(!toasts[0][0].includes('창을 취소'), '이제 창이 없으니 그 말도 없다');
    assert.deepStrictEqual(opened, [], '묶기만으로 끝난다 - 창을 열지 않는다');
    d.appState = Object.assign({}, state, { global_sequence: [{ type: 'cycle', cycle_index: 0 }, { type: 'cycle', cycle_index: 3 }] });
    toasts[0][1].onMore();
    assert.deepStrictEqual(opened, [[1, null, true]], '자세히는 묶은 사이클의 사이클 실행 설정 창을 연다');
    d.appState = state;
    // 서버가 알려 주는 것(실행 후 대기가 바퀴마다 등)은 알림에 붙인다
    d.post = async (url, body) => { posts.push([url, body]); return { status: 'isolated', cycle_index: 1, sequence_index: 1, changed: true, count: 1, note: '이 사이클의 실행 후 대기도 반복할 때마다 합니다 — 변경하려면 ‘자세히’.' }; };
    // 한 줄만 골라 Enter: 끝 줄 번호 없이, 이름 없이
    posts.length = 0; toasts.length = 0;
    const lst = el('home-order-list'); const on = {};
    lst.addEventListener = (k, f) => { on[k] = f; };
    context.ApiClient.prototype.renderHomeOrder.call(d, state);
    assert(on.keydown && on.input, '목록이 막대의 Enter와 입력을 듣는다');
    click({ olAct: 'pick-start' }); click({ olAct: 'pick', ci: '1', raw: '1' });
    typed('ol-pick-count', '5');
    on.keydown({ key: 'Enter', target: { closest: sel => (sel === '.ol-pick-bar input' ? {} : null) }, preventDefault() {}, stopPropagation() {} });
    await new Promise(r => setImmediate(r));
    assert.strictEqual(JSON.stringify(posts), JSON.stringify([['cycle/isolate', { cycle_index: 1, step_index: 1, loop_count: 5 }]]));
    assert(toasts[0][0].startsWith('이 줄을 5번 반복합니다. 이 사이클의 실행 후 대기'), toasts[0][0]);
    d.post = async (url, body) => { posts.push([url, body]); return { status: 'isolated', cycle_index: 3, sequence_index: 1, changed: true, count: 2 }; };
    // 줄의 🔁: 그 줄을 골라 둔 채 막대를 연다(서버는 아직 부르지 않는다)
    posts.length = 0;
    click({ olAct: 'repeat-row', ci: '0', raw: '5' });
    assert.deepStrictEqual(JSON.parse(JSON.stringify(d._homePick)), { ci: 0, a: 5, b: 5 });
    assert.deepStrictEqual(posts, []);
    click({ olAct: 'pick-cancel' });
    click({ olAct: 'pick-start' }); click({ olAct: 'pick-cancel' });
    assert.strictEqual(d._homePick, null);

    // ── 2026-11-21 검토에서 고친 것 ──
    // 서버가 거절하면 고른 것을 그대로 두고 까닭만 보인다
    const notes = [];
    d.notify = async msg => notes.push(msg);
    d.post = async () => ({ status: 'error', message: '분리할 수 없습니다' });
    click({ olAct: 'pick-start' }); click({ olAct: 'pick', ci: '0', raw: '3' }); click({ olAct: 'pick', ci: '0', raw: '4' });
    typed('ol-pick-count', '4');
    click({ olAct: 'pick-done' });
    await new Promise(r => setImmediate(r));
    assert.deepStrictEqual(notes, ['분리할 수 없습니다']);
    assert.strictEqual(d._homePick.a, 3, '거절되면 선택한 것이 남아야 한다');
    assert.strictEqual(d._homePick.n, '4', '거절되면 추가한 횟수도 남는다');
    // 고르는 중에는 다른 단추(옮기기·탭 가기)가 듣지 않는다
    const moved = [];
    d.moveHomeOrderStep = (...a) => moved.push(a);
    d.revealFromRunMap = t => moved.push(t);
    click({ olAct: 'move', ci: '0', raw: '3', dir: '1' });
    click({ olAct: 'open-step', ci: '0', raw: '3' });
    assert.deepStrictEqual(moved, []);
    // 고르는 사이 매크로가 바뀌면(위에 줄이 끼어 번호가 밀림) 고른 것을 비운다, 다른 매크로를 열면 고르기를 끝낸다
    const realRender = context.ApiClient.prototype.renderHomeOrder;
    d.appState = state;
    d._homePickSet({ ci: 0, a: 3, b: 4 });
    realRender.call(d, state);
    assert.strictEqual(d._homePick.a, 3, '그대로면 남는다');
    const shifted = JSON.parse(JSON.stringify(state));
    shifted.cycles[0].actions.unshift({ action_id: 'e' });
    realRender.call(d, shifted);
    assert.strictEqual(JSON.stringify(d._homePick), '{"ci":null}', '줄이 밀리면 선택한 것을 비운다');
    d._homePickSet({ ci: 0, a: 3, b: 4 });
    realRender.call(d, Object.assign({}, state, { opened_seq: 7 }));
    assert.strictEqual(d._homePick, null, '다른 매크로를 열면 선택을 종료한다');
    d.renderHomeOrder = () => {};

    // 되풀이가 걸린 사이클은 고를 수 없다(서버가 나누기를 거절한다) - 줄은 단추 없이 흐리게, 막대에 까닭
    const looped = JSON.parse(JSON.stringify(state));
    looped.global_sequence[1].loop_mode = 'count'; looped.global_sequence[1].loop_count = 3;
    const lm = OL.buildOneList(looped, d);
    const lh = OL.renderOneListHtml(lm, { placing: true, pick: { ci: null } });
    assert.strictEqual(count(lh, 'class="ol-pick"'), 5, '반복 사이클(끝)의 줄에는 체크칸이 없다');
    assert(lh.includes('is-locked') && lh.includes('이미 반복이 설정된 사이클은 선택할 수 없습니다'));
    { const m = lh.slice(0, lh.indexOf('ol-section')).match(/data-ol-act="(edit-box|open-cycle|rename|move|split|move-flow|merge)"/); assert(!m, m && lh.slice(lh.indexOf(m[0]) - 300, lh.indexOf(m[0]) + 50)); }
    assert(true, '선택하는 중에는 다른 화면으로 가는 버튼이 없다');
    assert.deepStrictEqual(OL.nextPick(lm, { ci: null }, 1, 0), { ci: null });
    // '목록의 항목마다'(For Each)로 도는 사이클도 되풀이하는 사이클다 - 고를 수 없고, 그 줄의 🔁는 막대가 아니라 예전 길(서버가 거절)로
    const fe = JSON.parse(JSON.stringify(state));
    Object.assign(fe.cycles[1], { loop_mode: 'for_each', for_each_var: '목록' });
    const fm = OL.buildOneList(fe, d);
    assert.deepStrictEqual(OL.nextPick(fm, { ci: null }, 1, 0), { ci: null }, 'For Each 사이클의 줄을 선택할 수 있다');
    assert.strictEqual(OL.pickRange(fm, { ci: 1, a: 0, b: 0 }), null);
    { const legacy = []; d._homeListModel = fm; d._homeListRepeatRow = (...a) => legacy.push(a);
      click({ olAct: 'repeat-row', ci: '1', raw: '0' });
      assert.deepStrictEqual(legacy, [[1, 0]]); assert.strictEqual(d._homePick, null);
      delete d._homeListRepeatRow; d._homeListModel = model; }
    // 실행되는 동작 줄이 없으면 확정할 수 없다(꺼진 줄만, 기다리기 하나만)
    const offState = JSON.parse(JSON.stringify(state));
    offState.cycles[0].actions[3].enabled = false;
    const om = OL.buildOneList(offState, d);
    assert(!OL.pickUsable(OL.pickRange(om, { ci: 0, a: 3, b: 3 })), '꺼진 줄 하나');
    assert(!OL.pickUsable(OL.pickRange(om, { ci: 0, a: 1, b: 1 })), '대기 하나');
    assert(OL.pickUsable(OL.pickRange(om, { ci: 0, a: 1, b: 4 })));
    assert(/data-ol-act="pick-done" disabled/.test(OL.renderOneListHtml(om, { placing: true, pick: { ci: 0, a: 3, b: 3 } })));

    // ── 도움말 ──
    const help = html.slice(html.indexOf('id="help-home-pane"'), html.indexOf('id="help-simple-pane"'));
    assert(help.includes('<span class="ui-icon ui-icon-repeat" aria-hidden="true"></span> 여러 줄 묶어 반복'), '도움말 🏠 홈의 목록에 있어야 한다');
    console.log('repeat selected passed');
})().catch(e => { console.error(e); process.exit(1); });
