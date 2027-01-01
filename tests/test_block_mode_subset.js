// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 블록 모드가 "그릴 수 있다"고 보는 설정이, 엔진이 **실제로 아는 것** 안에 있는가.
//
// 블록 모드는 표현할 수 없는 설정을 만나면 회색 잠금 블록으로 남긴다 - 그래야 편집해도
// 설정이 안 사라진다. 그 판단(isStepSupported)은 "이 값들이면 그릴 수 있다"는 **닫힌
// 목록**으로 되어 있다.
//
// 그 목록이 엔진보다 **넓어지면** 조용한 사고가 된다: 블록으로 그려서 편집하고 저장한
// 매크로가, 실행할 때는 엔진이 모르는 값이라 기본값으로 떨어진다. 사용자는 블록에서
// 고른 대로 돌 것이라 믿는데 다르게 돈다.
//
// 지금은 세 목록 모두 엔진의 부분집합이다(엔진에만 있는 expr 대기·settext 연산은 블록이
// 일부러 잠근다). 이 시험은 그 관계가 깨지는 쪽만 막는다 - 블록이 더 좁아지는 것은
// 안전하므로 통과시킨다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const blocksSrc = fs.readFileSync('frontend/blocks.js', 'utf8');
const engineSrc = fs.readFileSync('macro_core.py', 'utf8');

function 따옴표속(text) {
    return [...text.matchAll(/'([^']+)'|"([^"]+)"/g)].map(x => x[1] || x[2]);
}

const 시작 = blocksSrc.indexOf('function isStepSupported');
const 끝 = blocksSrc.indexOf('function buildBlockChain');
check(시작 > 0 && 끝 > 시작, 'blocks.js에서 isStepSupported를 찾지 못했습니다.');
const 판단본문 = blocksSrc.slice(시작, 끝);

function 블록목록(정규식, 이름) {
    const m = 판단본문.match(정규식);
    check(m, `블록 모드의 ${이름} 목록을 못 읽었습니다 - 모양이 변경됐다면 이 시험도 함께 수정하세요.`);
    const out = 따옴표속(m[1]);
    check(out.length >= 3, `${이름} 목록을 거의 못 읽었습니다: ${JSON.stringify(out)}`);
    return out;
}

function 엔진함수본문(이름) {
    const s = engineSrc.indexOf('def ' + 이름);
    check(s > 0, `macro_core.py에서 ${이름}을(를) 찾지 못했습니다.`);
    const e = engineSrc.indexOf('\n    def ', s + 10);
    return engineSrc.slice(s, e < 0 ? undefined : e);
}

function 엔진값들(본문, 변수) {
    const out = new Set();
    for (const m of 본문.matchAll(new RegExp(변수 + '\\s*==\\s*"([^"]+)"', 'g'))) out.add(m[1]);
    for (const m of 본문.matchAll(/not in \(([^)]*)\)/g))
        for (const t of 따옴표속(m[1])) out.add(t);
    return [...out];
}

const 검사 = [
    {
        이름: '반복 방식(loop_mode)',
        블록: 블록목록(/!\[([^\]]*)\]\.includes\(step\.loop_mode/, 'loop_mode'),
        엔진: 엔진값들(엔진함수본문('_action_loop_settings'), 'mode'),
    },
    {
        이름: '대기 방식(interval_mode)',
        블록: 블록목록(/!\[([^\]]*)\]\.includes\(mode\)/, 'interval_mode'),
        // "fixed"는 엔진에서 갈래가 아니라 기본값이라 == 비교가 없다.
        엔진: 엔진값들(엔진함수본문('_calculate_action_wait_time'), 'interval_mode').concat(['fixed']),
    },
    {
        이름: '변수 연산(var_edit_operator)',
        블록: 블록목록(/return \[([^\]]*)\]\.includes\(step\.var_edit_operator/, 'var_edit_operator'),
        엔진: 엔진값들(엔진함수본문('_apply_var_edit'), 'var_op'),
    },
];

for (const { 이름, 블록, 엔진 } of 검사) {
    check(엔진.length >= 3, `엔진의 ${이름} 갈래를 거의 못 읽었습니다: ${JSON.stringify(엔진)}`);
    const 넘침 = 블록.filter(x => !엔진.includes(x));
    check(넘침.length === 0,
        `블록 모드가 엔진이 모르는 ${이름} 값을 "그릴 수 있다"고 봅니다: ${JSON.stringify(넘침)}\n`
        + `  블록: ${JSON.stringify(블록)}\n`
        + `  엔진: ${JSON.stringify(엔진.sort())}\n`
        + '  블록에서 선택한 대로 돌 것이라 믿는 매크로가 실행할 때 기본값으로 떨어집니다.');
}

// 블록이 엔진 전부를 그리지는 않는다는 것도 확인해 둔다 - 이것이 잠금 블록이 존재하는
// 이유다. 언젠가 전부 그릴 수 있게 되면 도움말의 잠금 설명도 함께 손봐야 한다.
const 잠기는것 = 검사.flatMap(({ 이름, 블록, 엔진 }) =>
    엔진.filter(x => !블록.includes(x)).map(x => `${이름}: ${x}`));
check(잠기는것.length > 0,
    '블록 모드가 이제 엔진의 모든 설정을 그립니다 - 잠금 블록 설명이 아직 맞는지 확인하세요.');

console.log('block mode subset tests passed');
