// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 소요 시간 계산(frontend/action_time.js, 2026-12-27): 엔진이 실제로 쉬고 되풀이하는 규칙과 같게 세고, 모르는 시간은 아는 척하지 않는다.
const assert = require('assert');
const path = require('path');
const front = path.join(__dirname, '..', 'frontend');
globalThis.RecordReview = require(path.join(front, 'record_review.js'));
const T = require(path.join(front, 'action_time.js'));

const actions = {
    c: { id: 'c', type: 'single', coords: [[1, 1]], name: '클릭' },
    d: { id: 'd', type: 'drag', drag_duration: 2, coords: [[1, 1], [2, 2]] },
    ai: { id: 'ai', type: 'ai_task', name: '요약' },
};
const S = { actions, use_antiban: false, cycles: [
    { name: 'x', actions: [{ action_id: 'c' }, { action_id: 'd', loop_count: 3, interval: 500, interval_unit: 'ms' }] },
    { actions: [{ action_id: 'ai', interval: 2 }], loop_mode: 'count', loop_count: 3, repeat_interval: 10 },
] };

// 드래그 2초 + 대기 0.5초를 세 번
const drag = T.stepTime(S.cycles[0].actions[1], S);
assert(drag.lo >= 7.5 && drag.hi < 8, JSON.stringify(drag));
// 사이클 시간은 그 안 액션의 합보다 짧을 수 없다
assert(T.cycleTime(S.cycles[0], S).lo >= drag.lo + T.stepTime(S.cycles[0].actions[0], S).lo - 1e-9);
// 재어 보지 않은 AI 작업은 숫자 하나로 말하지 않는다
assert(/알 수 없음/.test(T.text(T.actionOnce(actions.ai))), T.text(T.actionOnce(actions.ai)));
assert(/이상$/.test(T.text(T.cycleTime(S.cycles[1], S))), T.text(T.cycleTime(S.cycles[1], S)));
// 재어 본 평균이 있으면 그것으로 센다: (40 + 2) x 3 + 사이 쉼 10 x 2 안팎
const timed = T.cycleTime(S.cycles[1], S, { times: { ai: { avg: 40 } } });
assert(!/이상|알 수 없음/.test(T.text(timed)) && timed.lo >= 126 && timed.hi <= 160, JSON.stringify(timed));
// 범위로 정한 대기는 범위로
assert(/~/.test(T.text(T.stepTime({ action_id: 'c', interval_mode: 'random', interval_min: 1, interval_max: 3 }, S))));
// 글: 60초를 넘으면 분, 반올림으로 '60초'가 나오지 않는다
for (const s of [59.6, 60, 61.2, 3599.8, 3600, 86400]) assert(!/(^|\D)60초/.test(T.clock(s)), `${s} → ${T.clock(s)}`);
// ── 엔진 _macro_loop를 가짜 시계로 돌려 잰 값과 같아야 한다(2026-12-31 디버깅) ──
globalThis.OrnelFlowchart = require(path.join(front, 'flowchart.js'));
const one = (steps, cyc, item, g, more) => T.runTime([{ type: 'cycle', cycle_index: 0, ...item }],
    { actions, use_antiban: false, cycles: [{ actions: steps, ...cyc }], global_settings: g || { loop_mode: 'count', loop_count: 1 }, ...more }).all;
const near = (v, sec, why) => assert(Math.abs(v.lo - sec) < 0.11 && Math.abs(v.hi - sec) < 0.11 && !v.open.length, why + ': ' + JSON.stringify(v) + ' ≠ ' + sec);
const c = more => ({ action_id: 'c', interval: 0, ...more });
const all = n => ({ loop_mode: 'count', loop_count: n });
near(one([c()], {}, { interval_mode: 'sequence', seq_start: 1, seq_step: 10 }, all(5)), 105, '줄의 수열 대기는 전체 회차마다 달라진다');
near(one([c()], {}, { interval_mode: 'sequence', sequence_type: 'custom', seq_custom: '1,60,600' }, all(4)), 1261, '줄의 직접 입력 수열은 마지막 값을 유지한다');
near(one([c({ interval: 60 })], { loop_mode: 'duration', loop_duration: 10 }), 60, '시간이 다 되어도 하던 한 번은 마친다');
near(one([c({ interval: 7, loop_mode: 'duration', loop_duration: 10 })]), 14, '액션의 시간 반복도 하던 한 번을 마친다');
near(one([c({ interval_mode: 'sequence', seq_start: 3, seq_step: -1, interval: 1, loop_count: 10 })]), 12, '0 아래로 줄어든 수열은 고정 대기');
near(one([c()], { loop_mode: 'count', loop_count: 101, repeat_interval: 0.1 }, {}, all(1), { use_antiban: true }), 101 * 0.1 + 100 * 0.2, '사이 대기에도 매번 조금씩 다르게가 붙는다');
near(one([c({ interval: 10 }), c({ interval: 20 }), c({ interval: 30 })], { action_order_str: '1-3-1' }), 50, '사용자 지정 실행 순서');
near(one([c({ interval: 5 })], { loop_mode: 'count', loop_count: 0 }), 0, '사이클 0회');
near(one([c({ interval: 5 })], { loop_mode: 'count', loop_count: 2.5 }), 15, '사이클 2.5회는 세 번');
const loose = one([c({ interval_mode: 'random', interval_min: 1, interval_max: 2 })], { loop_mode: 'duration', loop_duration: 10, repeat_interval: 60 });
assert(loose.lo <= 63 && loose.hi >= 63, '시간 반복의 마지막 대기까지 센다: ' + JSON.stringify(loose));
near(one([c()], {}, { interval_mode: 'sequence', seq_start: 0, seq_step: 1 }, all(1000)), 499500, '500회가 넘어도 회차마다 더한다');
assert(/알 수 없음/.test(T.text(T.actionOnce({ id: 'v', type: 'capture_value', source: 'screen_text' }))), '화면 글자 읽기는 실행 전에 모른다');
assert(/알 수 없음/.test(T.text(T.stepTime({ type: 'trigger', cond_index: 0, check_once: true }, { actions, conditions: [{ cond_type: 'agent' }] }))), 'AI 판단은 한 번만 확인이어도 기다린다');
assert(/알 수 없음/.test(T.text(T.stepTime({ action_id: 'ai', interval_mode: 'random', interval_min: 0, interval_max: 3 }, S))), '0초 이상이라고 쓰지 않는다');
console.log('action-time tests passed');
