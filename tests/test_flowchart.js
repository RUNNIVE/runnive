// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 실행 지도(Step E, 예전 순서도) - frontend/flowchart.js의 buildRunMap / renderRunMapHtml.
//
// 실행 지도는 읽기 전용 개요다. 줄의 말·문제 판정은 관리 화면과 같은 함수(main.js ApiClient)를 빌려 쓴다.
// 예전 그래프는 따로 둔 규칙이 엔진과 어긋났다 - 변수 칸(var_name ↔ var_edit_name), 트리거 대상(target_id ↔
// target_index/action_id, 빈 대상 = 사이클 0번), 전체 실행 사이클 항목의 대기·변수 조작 누락. 여기서 그것들을 막는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {},
    document: { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);
const RM = require(path.join(ROOT, 'frontend', 'flowchart.js'));
const clone = v => JSON.parse(JSON.stringify(v));
const LEAK = /undefined|NaN|\[object|\bnull\b/;

const ACTIONS = {
    a1: { id: 'a1', name: '아이디 입력', type: 'single', coords: [[10, 20]] },
    a2: { id: 'a2', name: '로그인 클릭', type: 'single', coords: [[30, 40]], retry_enabled: true, retry_cond_index: 0, retry_max: 2, retry_on_fail: 'stop' },
    a3: { id: 'a3', name: '닫기', type: 'single', coords: [[5, 5]] },
    bad: { id: 'bad', name: '확인 없음', type: 'single', coords: [[1, 1]], retry_enabled: true, retry_cond_index: 42 },
};
const CONDS = [
    { cond_type: 'variable', name: '로그인 됨', var_name: 'ok', var_operator: '==', var_value: 1 },
    { cond_type: 'agent', name: 'AI 확인', agent_prompt: '맞나요?', agent_choices: ['예', '아니오'] },
    { cond_type: 'variable', name: '오류 표시됨', var_name: 'err', var_operator: '==', var_value: 1 },
];
const C = (i, extra = {}) => Object.assign({ type: 'cycle', cycle_index: i, interval_mode: 'fixed', interval: 0, interval_unit: 's', loop_mode: 'once', loop_count: 1 }, extra);

function state(over = {}) {
    return Object.assign({
        actions: clone(ACTIONS), conditions: clone(CONDS),
        cycles: [
            { name: '로그인', actions: [{ action_id: 'a1' }, { type: 'trigger', cond_index: 0, timeout: 5, not_detected_action: 'stop' }, { type: 'trigger_end' },
                { type: 'variable_edit', var_edit_name: '횟수', var_edit_operator: '+', var_edit_value: 1 }, { action_id: 'a2' }] },
            { name: '오류 처리', actions: [{ action_id: 'a3' }, { type: 'trigger', cond_index: 2, after_trigger: 'sequence', sequence_tasks: [{ target_type: 'cycle', target_id: 3 }] }, { type: 'trigger_end' }] },
            { name: '사용하지 않는 사이클', actions: [] },
            { name: '정리', actions: [{ action_id: 'a3' }] },
        ],
        global_sequence: [C(0, { loop_mode: 'count', loop_count: 3, interval: 1 }), C(0)],
        global_settings: { loop_mode: 'count', loop_count: 3 },
    }, over);
}

// ── A. 흐름 · 반복 ──────────────────────────────────────────────────────
let s = state();
let m = RM.buildRunMap(s, d);
assert.strictEqual(m.repeat.text, '실행 순서를 처음부터 끝까지 3회 실행하고 정지합니다. 아래 각 줄의 횟수에 3을 곱한 만큼 실행합니다.', '전체 반복 문장이 전체 실행 화면과 다르다');
assert.deepStrictEqual(m.flow.map(r => [r.kind, r.ordinal]), [['cycle', 1], ['cycle', 2]]);
const [r1, r2] = m.flow;
assert.deepStrictEqual(r1.steps.rows.map(r => [r.rawIndex, r.kind]), [[0, 'action'], [1, 'wait'], [3, 'variable'], [4, 'action']], 'trigger_end가 보이거나 순서가 다르다');

// ── B. 같은 사이클이 두 번: 스텝은 한 번만, 자리마다 반복·대기는 따로 ───────────────────────
assert.strictEqual(r1.info.summary, '3회 실행 · 실행 후 1초 대기');
assert.strictEqual(r2.info.summary, '1회 실행 · 대기 없음', '두 번째 위치의 반복·대기가 첫 위치 것으로 보인다');
assert.strictEqual(r1.repeatOf, null);
assert.strictEqual(r2.repeatOf, 1, '두 번째 위치가 같은 사이클임을 모른다');
let html = RM.renderRunMapHtml(m, d, (k, r) => r.repeatOf === null);
const second = html.flow.slice(html.flow.indexOf('id="rm-flow-1"'));
assert(second.includes('1번 항목과 같은 사이클입니다') && second.includes('1회 실행 · 대기 없음') && second.includes('따로 적용됩니다'),
    '두 번째 위치가 같은 실행처럼 보인다');
assert(html.flow.includes('같은 사이클이 2번에도 있음'));
assert(/id="rm-flow-1-body" hidden/.test(html.flow), '두 번째 위치의 액션을 기본으로 다시 펼쳤다');
assert.strictEqual(m.problems.filter(p => p.text.includes('재시도')).length, 0);

// ── C. 변수 칸: 엔진과 같은 var_edit_* (예전 그래프는 var_name을 읽어 "변수 ?"로 보였다) ─────────────
const varRow = r1.steps.rows.find(r => r.kind === 'variable');
assert.strictEqual(varRow.title, '변수 ‘횟수’ + 1');
assert.strictEqual(d.variableEditText({ var_edit_name: 'x', var_edit_operator: '=', var_edit_expression: '${y}*2' }), '변수 ‘x’ = ${y}*2', '수식 입력란이 연산자를 이긴다');
assert.strictEqual(d.variableEditText({ var_edit_name: 'x', var_edit_operator: '-' }), '변수 ‘x’ - 0', '값이 없으면 엔진은 0');
assert.strictEqual(d.variableEditText({ var_edit_name: 'x', var_edit_operator: 'settext', var_edit_text: '안녕' }), '변수 ‘x’에 텍스트 ‘안녕’ 저장');
assert.strictEqual(d.variableEditText({ var_name: 'old', operator: 'set', value: 1 }), '', '엔진이 읽지 않는 옛 칸을 변수 조작으로 보였다');
s = state(); s.cycles[0].actions.push({ type: 'variable_edit', var_name: 'old', value: 1 });
assert(RM.buildRunMap(s, d).flow[0].steps.rows.at(-1).title.includes('아무것도 안 함'));
// 전체 실행 사이클 항목의 변수 조작·대기
s = state({ global_sequence: [C(0, { interval: 2, var_edit_name: 'pass', var_edit_operator: '+', var_edit_value: 1 })] });
assert.strictEqual(RM.buildRunMap(s, d).flow[0].info.summary, '1회 실행 · 실행 후 2초 대기 · 변수 ‘pass’ + 1');

// ── D. 트리거 대상: target_index / action_id, 빈 대상 = 사이클 0번(엔진 옛 기본값) ───────────────
s = state({ global_sequence: [
    C(0),
    { type: 'trigger', condition_index: 2, is_background: false, target_type: 'cycle', target_index: 1, timeout: 0 },
    { type: 'trigger', condition_index: 2, is_background: false, timeout: 0 },
    { type: 'trigger', condition_index: 2, is_background: false, target_type: 'action', action_id: 'a3', timeout: 0 },
    { type: 'trigger', condition_index: 2, is_background: true, target_type: 'cycle', target_index: 1, after_trigger: 'stop' },
    { type: 'trigger', condition_index: 2, is_background: false, target_type: 'none', timeout: 0 },
] });
m = RM.buildRunMap(s, d);
const linkOf = row => row.links.map(l => `${l.kind}:${l.cycleIndex ?? l.actionId}${l.implicit ? '*' : ''}`);
assert.deepStrictEqual(m.flow.map(linkOf), [[], ['cycle:1'], ['cycle:0*'], ['action:a3'], []], '트리거 대상을 잘못 읽는다');
assert(m.flow[2].line2.includes("사이클 ‘로그인’ 실행"), '빈 대상이 엔진처럼 사이클 0번으로 보이지 않는다');
assert(m.flow[2].links[0].when.includes('기본값'));
assert.deepStrictEqual(m.watches.map(linkOf), [['cycle:1']]);
assert(m.watches[0].flags.stop && m.watches[0].flags.runs);

// ── E. 백그라운드 감시: 실행 흐름에 섞이지 않고 번호도 없다. AI 판단 감시는 문제 ─────────────────
s = state({ global_sequence: [C(0), { type: 'trigger', condition_index: 1, is_background: true }, C(3)] });
m = RM.buildRunMap(s, d);
assert.deepStrictEqual(m.flow.map(r => [r.index, r.ordinal]), [[0, 1], [2, 2]], '감시가 실행 순서 번호를 먹었다');
assert.strictEqual(m.watches.length, 1);
assert(m.problems.some(p => p.where === '백그라운드 감시' && p.text.includes('AI 판단')));
html = RM.renderRunMapHtml(m, d, () => true);
assert(!/rm-no/.test(html.watches), '감시 줄에 번호가 붙었다');

// ── F. 사이클 트리거의 조건 분기: 제한 시간 0이면 "시간이 지나면" 갈래는 없다 ─────────────────────
s = state();
s.cycles[0].actions[1] = { type: 'trigger', cond_index: 0, timeout: 0, not_detected_action: 'stop' };
assert(!RM.buildRunMap(s, d).flow[0].steps.rows[1].flags.stop, '도달할 수 없는 시간 초과 갈래를 정지 가능으로 셌다');
s.cycles[0].actions[1] = { type: 'trigger', cond_index: 1, timeout: 0, not_detected_action: 'stop' };   // AI 판단은 "아니요" 답이 있다
assert(RM.buildRunMap(s, d).flow[0].steps.rows[1].flags.stop);
s.cycles[0].actions[1] = { type: 'trigger', cond_index: 0, after_trigger: 'break_cycle' };
assert(RM.buildRunMap(s, d).flow[0].steps.rows[1].flags.breaks);
// 작업 목록 링크(감지·미감지 따로)
s.cycles[0].actions[1] = { type: 'trigger', cond_index: 0, timeout: 3, after_trigger: 'sequence', sequence_tasks: [{ target_type: 'action', target_id: 'a3' }],
    not_detected_action: 'sequence', nd_sequence_tasks: [{ target_type: 'cycle', target_id: 3 }] };
assert.deepStrictEqual(RM.buildRunMap(s, d).flow[0].steps.rows[1].links.map(l => `${l.when}:${l.kind}`), ['감지되면:action', '안 되면:cycle']);

// ── G. 재시도 ─────────────────────────────────────────────────────────
s = state();
const retry = RM.buildRunMap(s, d).flow[0].steps.rows.find(r => r.actionId === 'a2');
assert(retry.flags.retry && retry.flags.stop, '재시도·실패 시 정지가 조건 분기로 안 보인다');
assert.strictEqual(retry.line3, '실행 뒤 ‘로그인 됨’이(가) 나타나는지 3초 확인 · 아니면 최대 2번 다시 실행 → 마지막까지 실패하면 매크로 정지');
s.cycles[0].actions.push({ action_id: 'bad' });
const badRetry = RM.buildRunMap(s, d);
assert(badRetry.problems.some(p => p.text.includes('재시도 없이 한 번만')), '확인 조건 없는 재시도를 문제로 안 본다');

// ── H. 사용자 지정 실행 순서 · 실행 안 되는 스텝(엔진과 같은 규칙 - 비교는 test_run_map_parity.py) ──────
s = state();
s.cycles[0].actions = [{ action_id: 'a1' }, { action_id: 'a3', enabled: 'false' }, { action_id: 'zz' }, { action_id: 'a3' }, 'a1', { action_id: 'a2' }];
s.cycles[0].action_order_str = '3-1-3-x-9';
m = RM.buildRunMap(s, d);
const steps = m.flow[0].steps;
assert.deepStrictEqual(steps.rows.map(r => [r.rawIndex, r.position]), [[5, 0], [0, 1], [5, 2]], '사용자 지정 순서를 엔진과 다르게 읽는다');
assert.deepStrictEqual(steps.skipped.map(r => [r.rawIndex, r.kind]), [[1, 'action'], [2, 'problem'], [3, 'notInOrder'], [4, 'problem']]);
assert(steps.skipped[0].off, '"false" 텍스트로 꺼 둔 액션을 켜진 것으로 봤다(엔진 step_is_enabled)');
html = RM.renderRunMapHtml(m, d, () => true);
assert(html.flow.includes('사용자 지정 순서로 실행: 3-1-3-x-9') && html.flow.includes('실행되지 않는 액션'));
assert(m.problems.some(p => p.text.includes('없어(삭제됨)')) && m.problems.some(p => p.text.includes('이전 형식')));

// ── I. 흐름 밖 사이클: 트리거가 실행하는 것(이어서 부르는 것까지) / 어디서도 안 쓰는 것 ──────────────
s = state({ global_sequence: [C(0), { type: 'trigger', condition_index: 2, is_background: true, target_type: 'cycle', target_index: 1 }] });
m = RM.buildRunMap(s, d);
assert.deepStrictEqual(m.outside.map(o => [o.name, o.triggered]), [['오류 처리', true], ['사용하지 않는 사이클', false], ['정리', true]],
    '트리거가 부르는 사이클(이어서 부르는 것 포함)과 사용하지 않는 사이클을 가르지 못한다');

// ── J. 문제는 고칠 곳마다 한 번(같은 사이클이 두 번 놓여도) · 숫자 ─────────────────────────────
s = state();
s.cycles[0].actions.push({ action_id: 'gone' });
m = RM.buildRunMap(s, d);
assert.strictEqual(m.problems.filter(p => p.text.includes('없어(삭제됨)')).length, 1, '같은 사이클 정의의 문제를 두 번 셌다');
assert.deepStrictEqual(m.counts, { flow: 2, waits: 1, exits: 2, watches: 0, problems: 1 });
s = state({ global_settings: { loop_mode: 'count', loop_count: 'x' } });
assert(RM.buildRunMap(s, d).problems.some(p => p.where === '전체 반복'));

// ── K. 글자: 내부 값이 새지 않고 이름은 이스케이프 · 기다림·조건 분기만 보기 ─────────────────────────
s = state();
s.cycles[0].name = '<b>로그인</b>';
m = RM.buildRunMap(s, d);
html = RM.renderRunMapHtml(m, d, () => true);
const all = html.flow + html.watches + html.outside + html.problems;
assert(!LEAK.test(all.replace(/class="[^"]*"|data-[a-z-]+="[^"]*"|aria-[a-z]+="[^"]*"|id="[^"]*"/g, '')), '화면 텍스트에 내부 값이 보인다');
assert(!all.includes('<b>로그인</b>') && all.includes('&lt;b&gt;로그인'), '사이클 이름을 이스케이프하지 않았다');
const plainIds = [...html.flow.matchAll(/class="rm-step [^"]*is-plain[^"]*" id="([^"]+)"/g)].map(x => x[1]);
assert(plainIds.includes('rm-flow-0-step-0') && !plainIds.includes('rm-flow-0-step-1') && !plainIds.includes('rm-flow-0-step-4'),
    '대기·조건 분기만 보기에서 숨길 액션을 잘못 선택했다');
// 실행 중 표시가 찾을 수 있게 실행되는 스텝에는 실행 번호가 붙는다(엔진 step_index / execution_position)
assert(/id="rm-flow-0-step-4" data-search="[^"]*" data-exec="3" data-pos="3"/.test(html.flow));

// ── L. 큰 매크로도 빨리 만든다 ─────────────────────────────────────────────
s = state();
s.cycles = Array.from({ length: 40 }, (_, i) => ({ name: `사이클 ${i}`, actions: Array.from({ length: 10 }, (__, k) => (k === 4
    ? { type: 'trigger', cond_index: 0, timeout: 5, not_detected_action: 'stop' } : { action_id: k % 2 ? 'a1' : 'a3' })) }));
s.global_sequence = Array.from({ length: 64 }, (_, i) => (i % 4 === 3 ? { type: 'trigger', condition_index: 2, is_background: true } : C(i % 40)));
const t0 = Date.now();
m = RM.buildRunMap(s, d);
html = RM.renderRunMapHtml(m, d, () => false);
assert(Date.now() - t0 < 1500, '큰 매크로를 그리는 데 너무 오래 걸린다');
assert.strictEqual(m.flow.length, 48);
assert(m.totalSteps > 80, '큰 매크로 기준을 넘는 시험 자료가 아니다');

// ── 반복이 세 곳(🔧 속성 · 실행 흐름 줄 · 전체 반복) - 줄에 '모두 몇 번'이 보인다(2026-11-08 처음 쓰는 사람 시험) ──
{
    const st = state();
    st.cycles[0].loop_mode = 'count'; st.cycles[0].loop_count = 2;
    const info = d.globalCycleItemInfo(st.global_sequence[0], st);
    assert.strictEqual(info.summary, '3회 실행 · 사이클 속성 2회 반복 → 모두 6번 · 실행 후 1초 대기');
    assert.strictEqual(d.globalCycleItemInfo(st.global_sequence[1], st).summary, '1회 실행 · 사이클 속성 2회 반복 → 모두 2번 · 대기 없음');
    st.cycles[0].loop_count = 1;
    assert.strictEqual(d.globalCycleItemInfo(st.global_sequence[0], st).summary, '3회 실행 · 실행 후 1초 대기', '1회면 덧붙이지 않는다');
    st.cycles[0].loop_mode = 'for_each';
    assert(d.globalCycleItemInfo(st.global_sequence[0], st).summary.includes('목록의 항목마다'));
    st.cycles[0].loop_mode = 'count'; st.cycles[0].loop_count = 2;
    st.global_sequence[0].loop_mode = 'duration'; st.global_sequence[0].loop_duration = 10;
    const dur = d.globalCycleItemInfo(st.global_sequence[0], st).summary;
    assert(dur.includes('사이클 속성 2회 반복') && !dur.includes('모두'), '시간 반복 줄은 모두 몇 번을 셀 수 없다: ' + dur);
    const one = RM.buildRunMap(state({ global_settings: { loop_mode: 'count', loop_count: 1 } }), d);
    assert(!one.repeat.text.includes('곱한'), '전체 반복 1회면 곱하라는 말이 없다');
}

console.log('run map scenarios passed');
