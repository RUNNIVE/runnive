// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 트리거의 "감지 후 동작" 고르개가 **엔진이 할 줄 아는 것을 다 내주는가**.
//
// 사이클 안 트리거와 전체 실행 시퀀스 트리거는 같은 함수로 지시를 실행하고
// (macro_core._apply_trigger_directive), .ams도 둘 다 같은 아홉 가지를 적고 읽는다.
// 그런데 전체 실행 쪽 창에는 여섯 가지만 있었다.
//
// 빠지면 못 고르는 데서 끝나지 않는다. 스크립트나 AI가 적어 둔 트리거를 사용자가 창에서
// **열었다 저장하기만 해도** 그 설정이 사라진다 - <select>는 목록에 없는 값을 받으면
// 선택을 풀어 버리고, 저장은 빈 값으로 나간다. 엔진은 빈 값을 "아무것도 안 함"으로 읽어,
// "이 사이클 빠져나가기"가 조용히 "계속 진행"이 된다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const html = fs.readFileSync('frontend/index.html', 'utf8');
const scriptFormat = fs.readFileSync('script_format.py', 'utf8');

function 고르개값(sid) {
    const start = html.indexOf(`id="${sid}"`);
    check(start > 0, `화면에서 '${sid}' 고르개를 찾지 못했습니다.`);
    const open = html.lastIndexOf('<select', start);
    const end = html.indexOf('</select>', start);
    check(open >= 0 && end > start, `'${sid}' 고르개의 범위를 못 읽었습니다.`);
    return [...html.slice(open, end).matchAll(/<option[^>]*value="([^"]*)"/g)].map(m => m[1]);
}

// 파서가 아는 지시 목록을 **코드에서 읽는다** - 여기 손으로 베껴 두면 언젠가 어긋난다.
const 선언 = scriptFormat.match(/_TRIGGER_DIRECTIVES\s*=\s*\{([^}]*)\}/);
check(선언, 'script_format에서 _TRIGGER_DIRECTIVES를 찾지 못했습니다.');
const 지시들 = [...선언[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
check(지시들.length >= 9, `지시를 거의 못 읽었습니다: ${지시들}`);

// 사이클 안 트리거(trigger-after)와 전체 실행 시퀀스 트리거(trigger-block-after)
for (const sid of ['trigger-after', 'trigger-block-after']) {
    const 있는것 = 고르개값(sid);
    const 없는것 = 지시들.filter(d => !있는것.includes(d));
    check(없는것.length === 0,
        `'${sid}' 창이 엔진은 할 줄 아는 동작을 안 내줍니다: ${없는것.join(', ')} `
        + '— 스크립트나 AI가 입력해 둔 그 설정은 창을 열었다 저장하면 사라집니다.');
}

// "못 찾았을 때"는 아무것도 안 하는 쪽 이름이 skip이라 resume이 없다. 나머지 중
// **값을 따로 안 받는** 지시들은 양쪽 창에 다 있어야 한다.
const 값없는지시 = ['stop', 'restart', 'stop_after_action', 'stop_after_cycle', 'break_cycle'];
for (const sid of ['trigger-not-detected', 'trigger-block-not-detected']) {
    const 있는것 = 고르개값(sid);
    check(있는것.includes('skip'), `'${sid}'에 건너뛰기가 없습니다.`);
    const 없는것 = 값없는지시.filter(d => !있는것.includes(d));
    check(없는것.length === 0,
        `'${sid}' 창에 없는 동작: ${없는것.join(', ')} — 엔진은 할 줄 압니다.`);
}

console.log('trigger directive option tests passed');
