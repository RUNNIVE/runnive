// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 액션 스텝 속성 창의 대기·반복 미리보기 (frontend/main.js describeStepTiming)
//
// 사용자가 설정을 보고 실제 실행을 머릿속으로 짐작할 필요가 없어야 한다. 문장은 엔진 동작에서
// 나온다(tests/test_step_wait_loop_semantics.py가 그 동작을 지킨다): 대기는 실행 뒤, 시간 지정은
// 진행 중인 회차를 마치고 끝, 수열은 스텝이 시작될 때 처음부터.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const esc = v => String(v == null ? '' : v);
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, esc, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const api = Object.create(context.ApiClient.prototype);

const base = {
    intervalMode: 'fixed', interval: '1', intervalUnit: 's', min: '0.5', minUnit: 's', max: '2', maxUnit: 's',
    seqType: 'arithmetic', seqStart: '1', seqStep: '0.5', seqCustom: '1, 2, 3', expr: '', exprUnit: 's',
    loopMode: 'count', loopValue: '1', loopUnit: 's',
};
// vm 안에서 만든 배열은 이쪽 Array와 달라 deepStrictEqual이 모양이 같아도 틀리다고 한다 - 평범한 값으로 옮긴다.
const d = (over, ctx = {}) => JSON.parse(JSON.stringify(api.describeStepTiming({ ...base, ...over }, ctx)));

// Fixed 1초 + Count 3
let r = d({ loopValue: '3' });
assert(r.canSave);
assert(r.waitText.includes('끝난 뒤 1초 대기합니다'), r.waitText);
assert.strictEqual(r.loopText, '이 액션을 총 3회 실행합니다.');
assert.deepStrictEqual(r.flow, ['1회차: 실행 → 1초 대기', '2회차: 실행 → 1초 대기', '3회차: 실행 → 1초 대기',
    '→ 다음 액션 (대기 합계 3초 + 실행 시간)']);

// Random 0.5~2초 + Count 10
r = d({ intervalMode: 'random', loopValue: '10' });
assert(r.waitText.includes('0.5초~2초 사이에서 무작위') && r.waitText.includes('회차마다 새로'), r.waitText);
assert.strictEqual(r.flow.length, 6);
assert(r.flow.includes('(중간 회차 생략)') && r.flow[4].startsWith('10회차'));
assert(r.flow[5].includes('5초~20초'), r.flow[5]);

// Sequence 1초 시작, +0.5초 + Count 10
r = d({ intervalMode: 'sequence', loopValue: '10' });
assert(r.waitText.includes('1초 → 1.5초 → 2초 → 2.5초 순서로'), r.waitText);
assert.strictEqual(r.flow[4], '10회차: 실행 → 5.5초 대기');
assert(r.flow[5].includes('대기 합계 32.5초'), r.flow[5]);
assert(r.notes.some(n => n.includes('이 액션이 시작될 때마다 초기화됩니다')), '수열이 언제 처음으로 돌아가는지 알려야 합니다');
// 단위는 고정 대기와 같은 칸 - 분이면 분으로 읽는다
r = d({ intervalMode: 'sequence', intervalUnit: 'm', loopValue: '2' });
assert(r.waitText.startsWith('실행할 때마다 1분 → 1.5분'), r.waitText);
// 등비의 배율은 단위를 곱하지 않는다
r = d({ intervalMode: 'sequence', seqType: 'geometric', seqStart: '100', seqStep: '2', intervalUnit: 'ms', loopValue: '3' });
assert(r.waitText.includes('0.1초 → 0.2초 → 0.4초'), r.waitText);
// 값 목록: 끝나면 처음부터(스텝) / 마지막 값 유지(전체 실행 항목)
assert(d({ intervalMode: 'sequence', seqType: 'custom' }).waitText.includes('처음 값부터 다시'));
assert(d({ intervalMode: 'sequence', seqType: 'custom' }, { isGlobal: true }).waitText.includes('마지막 값을 계속'));
r = d({ intervalMode: 'sequence', seqType: 'custom', seqCustom: '1, 둘, 3' });
assert(!r.canSave && r.waitErrors.includes("'둘'은 숫자가 아닙니다."), '숫자가 아닌 값은 저장 전에 차단합니다');
assert(d({ intervalMode: 'sequence', seqType: 'custom', seqCustom: 'x, 2' }).waitErrors.includes("'x'는 숫자가 아닙니다."));
assert(d({ intervalMode: 'sequence', seqType: 'custom', seqCustom: '1, 다섯' }).waitErrors.includes("'다섯'은 숫자가 아닙니다."));
assert(d({ intervalMode: 'sequence', seqType: 'custom', seqCustom: '1, 두개' }).waitErrors.includes("'두개'는 숫자가 아닙니다."));
// 줄어드는 수열이 0 밑으로 가면 엔진은 고정 대기로 물러난다 - 흐름에 드러나야 한다
r = d({ intervalMode: 'sequence', seqStart: '1', seqStep: '-0.5', interval: '3', loopValue: '4' });
assert.strictEqual(r.flow[3], '4회차: 실행 → 3초 대기 (계산 실패 시 값)');

// Expression + 변수/반복횟수
const pending = d({ intervalMode: 'expr', expr: '${대기} * 2' }, { expr: { status: 'pending' } });
assert.strictEqual(pending.exprStatus.tone, 'pending');
r = d({ intervalMode: 'expr', expr: 'min(2 ** 반복횟수, 10)', loopValue: '5' },
    { expr: { status: 'ok', values: [1, 2, 4, 8, 10].map(s => ({ ok: true, seconds: s })) } });
assert(r.canSave && r.exprStatus.tone === 'ok');
assert(r.exprStatus.text.includes('1초 · 2초 · 4초 · 8초 · 10초'), r.exprStatus.text);
assert.strictEqual(r.flow[4], '5회차: 실행 → 10초 대기');
// 잘못된 수식: 문법은 저장을 막고, 모르는 변수는 "실행하면 대신하는 값"과 함께 경고한다
r = d({ intervalMode: 'expr', expr: '1 +* 2' }, { expr: { status: 'error', message: '수식 문법이 올바르지 않습니다' } });
assert(!r.canSave && r.exprStatus.tone === 'error');
assert.strictEqual(r.waitErrors.length, 0, '문법 오류는 수식 입력란 밑 한 곳에만 보여야 합니다(빨간 안내 줄과 중복 금지)');
assert.strictEqual(r.flow.length, 0);
r = d({ intervalMode: 'expr', expr: '${대기시긴}', interval: '2' },
    { expr: { status: 'ok', values: [{ ok: false, message: '등록되지 않은 변수입니다: 대기시긴' }] } });
assert(r.exprStatus.tone === 'warn' && r.exprStatus.text.includes('대기시긴') && r.exprStatus.text.includes('2초'));
assert(!d({ intervalMode: 'expr', expr: '' }).canSave, '빈 수식은 저장 전에 차단합니다');

// Duration 60초
r = d({ loopMode: 'duration', loopValue: '60' });
assert.strictEqual(r.loopText, '이 액션이 시작된 때부터 60초 동안 실행을 반복합니다.');
// 긴 설명 한 덩어리가 아니라 짧은 줄 여러 개(뜻은 그대로)
assert.deepStrictEqual(r.loopNotes.slice(0, 5), [
    '실행 시간과 대기 시간을 모두 포함한 경과 시간입니다.',
    '일시정지한 동안은 세지 않습니다.',
    '새 회차를 시작하기 직전에 남은 시간을 확인합니다.',
    '이미 시작한 회차는 실행과 대기를 모두 마친 뒤 다음 액션을 실행합니다.',
    '그래서 설정한 시간보다 조금 길어질 수 있습니다.',
]);
assert(r.loopNotes[5].includes('대략 60회'));
assert(r.flow.some(x => x.includes('진행 중인 회차를 마치면')));
assert(d({ loopMode: 'duration', loopValue: '10', interval: '0' }).loopNotes.some(x => x.includes('쉬지 않고')), '대기 0 + 시간 지정은 경고합니다');

// 반복·범위 입력 검증
assert(!d({ loopValue: '1.5' }).canSave);
assert(!d({ loopValue: '0' }).canSave);
assert(!d({ loopMode: 'duration', loopValue: '0' }).canSave);
assert(!d({ intervalMode: 'random', min: '3', max: '1' }).canSave);
assert(!d({ interval: '-1' }).canSave);
assert(d({ interval: '0' }).canSave && d({ interval: '0' }).waitText.includes('대기하지 않고'));

// 전체 실행 항목은 뜻이 다르다
r = d({ intervalMode: 'random', loopValue: '3' }, { isGlobal: true });
assert(r.waitText.includes('한 번 선택해') && r.loopText === '이 사이클을 총 3회 실행합니다.');
assert(r.flow[0].startsWith('1회차: 사이클 실행') && r.flow[3].startsWith('→ 다음 항목'));
r = d({ intervalMode: 'sequence', loopValue: '3' }, { isGlobal: true });
assert(r.waitText.includes('전체 실행이 한 회차를 실행할 때마다'));
assert.deepStrictEqual(r.flow.slice(0, 3).map(x => x.split('→ ')[1]), ['1초 대기', '1초 대기', '1초 대기'],
    '항목을 반복하는 동안은 같은 값');

// 알아 둘 것
assert(d({}, { retry: true }).notes.some(n => n.includes('실패하면 다시 시도')));
assert(d({}, { antiban: true }).notes.some(n => n.includes('0~0.2초')));
assert(!d({}, { antiban: true, isGlobal: true }).notes.some(n => n.includes('0~0.2초')), '전체 실행 항목의 대기에는 흔들기가 없습니다');

// 화면 배선
assert(/id="step-wait-title"[^>]*>실행 후 대기</.test(html), '대기가 언제인지 제목에 드러나야 합니다');
assert(html.includes('id="step-seq-unit"') && html.includes('id="step-dirty-badge"') && html.includes('id="step-save-btn"'));
assert(html.includes('onclick="api.resetCycleStepDefaults()"'));
assert(!/cycle-step-modal[\s\S]*?onclick="api\.closeCycleStepModal\(\)"[\s\S]*?Action Edit Modal/.test(html),
    '닫기·취소는 저장 안 한 변경을 확인하는 경로를 거쳐야 합니다');
assert(/step\.interval \?\? \(isGlobal \? 0 : 1\.0\)/.test(source), '0초 대기를 다시 열면 0초로 보여야 합니다');

console.log('step timing preview tests passed');
