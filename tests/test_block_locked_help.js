// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 블록 모드가 "무엇이 잠기는가"를 **닫힌 목록**으로 적어 두는데, 그 목록이 실제와 맞는가.
//
// 도움말은 "다음 경우만 회색으로 잠긴 블록으로 남습니다"라고 말한다. 닫힌 목록이므로
// 빠진 이유가 있으면 사용자는 자기 사이클이 왜 잠겼는지 알 수 없고, 고장으로 읽는다.
// 실제로 액션이 8종 늘어나는 동안 이 목록은 그대로였다 - 파일 작업이 든 사이클이
// 잠겨도, 목록에는 그 이유가 없었다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const html = fs.readFileSync('frontend/index.html', 'utf8');
const blocksSrc = fs.readFileSync('frontend/blocks.js', 'utf8');

// 코드에서 사실을 읽는다: 블록으로 그릴 수 있는 액션 종류.
const m = blocksSrc.match(/const SUPPORTED_ENGINE_TYPES\s*=\s*\[([^\]]*)\]/);
check(m, 'blocks.js에서 SUPPORTED_ENGINE_TYPES를 찾지 못했습니다.');
const 그릴수있는것 = [...m[1].matchAll(/'([a-z_]+)'/g)].map(x => x[1]);
check(그릴수있는것.length >= 5, `지원 목록을 거의 못 읽었습니다: ${그릴수있는것}`);

// 엔진이 실행할 줄 아는 액션 종류(macro_core의 디스패치에서 읽는다).
const engineSrc = fs.readFileSync('macro_core.py', 'utf8');
const dispatchStart = engineSrc.indexOf('def _execute_single_action');
const dispatchEnd = engineSrc.indexOf('def _dry_run_simulate_action');
check(dispatchStart > 0 && dispatchEnd > dispatchStart, '엔진 디스패치를 찾지 못했습니다.');
const dispatch = engineSrc.slice(dispatchStart, dispatchEnd);
const 엔진종류 = new Set();
for (const mm of dispatch.matchAll(/atype\s*==\s*"([a-z_]+)"/g)) 엔진종류.add(mm[1]);
for (const mm of dispatch.matchAll(/atype\s+in\s*\(([^)]*)\)/g)) {
    for (const t of mm[1].matchAll(/"([a-z_]+)"/g)) 엔진종류.add(t[1]);
}
check(엔진종류.size >= 15, `엔진 액션 종류를 거의 못 읽었습니다: ${엔진종류.size}`);

// 잠기는 이유를 설명하는 대목.
const 위치 = html.indexOf('회색 잠금 블록이 표시될 때');
check(위치 > 0, '도움말의 잠금 블록 설명을 찾지 못했습니다.');
const 설명 = html.slice(위치, 위치 + 3000);

// 그릴 수 없는 액션 종류마다, 사용자가 읽는 이름이 설명에 있어야 한다.
const 이름표 = {
    middle: '휠 클릭',
    paste: '텍스트 붙여넣기', launch: '프로그램 실행', close_window: '창 닫기',
    capture_value: '변수에 값 저장', find_click: '화면 인식 클릭', text_edit: '텍스트 가공',
    run_command: '명령 실행', file_op: '파일', screenshot: '화면 저장',
    notify: '알림', window_ctl: '창 크기', process_ctl: '프로그램 상태',
    browser: '웹페이지 조작', record: '화면 녹화', ui_element: '앱 요소 조작', ai_task: 'AI에게 작업 요청',
};
const 빠진것 = [];
for (const t of 엔진종류) {
    if (그릴수있는것.includes(t)) continue;
    const 이름 = 이름표[t];
    if (!이름) {
        빠진것.push(`${t}(도움말 이름 모름 - 이 시험의 이름표에 추가하세요)`);
        continue;
    }
    if (!설명.includes(이름)) 빠진것.push(`${t} → "${이름}"`);
}
check(빠진것.length === 0,
    '블록으로 못 그리는 액션인데 도움말의 잠금 이유 목록에 없습니다: '
    + 빠진것.join(', ')
    + ' — 닫힌 목록이라, 빠지면 사용자는 자기 사이클이 왜 잠겼는지 알 수 없습니다.');

// 그릴 수 있는 것은 "잠긴다"고 적으면 안 된다(없는 제약을 알리는 것도 거짓말이다).
check(설명.includes('좌클릭') && 설명.includes('키 입력'),
    '도움말이 블록으로 그릴 수 있는 액션을 안 적었습니다.');

// 코드가 잠그는 사이클 설정도 함께 - for_each는 blocks.js가 명시적으로 잠근다.
if (/cycle\.loop_mode\s*!==\s*'for_each'/.test(blocksSrc)) {
    check(설명.includes('목록마다 반복'),
        '목록마다 반복 사이클은 잠기는데 도움말에 없습니다.');
}

console.log('block locked-help tests passed');
