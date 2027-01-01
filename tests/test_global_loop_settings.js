// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 반복 '횟수'와 '시간'은 **입력칸 하나를 나눠 쓴다**. 전체 실행 설정에서도, 사이클 단계
// 설정에서도 그렇다.
//
// 그래서 저장할 때 지금 고른 모드의 값만 보내야 한다. 예전에는 나머지를
// loop_count=1 / loop_duration=0(또는 60)으로 함께 보냈고, 모드를 바꾸는 것만으로
// 다른 쪽 값이 지워졌다. 실제로 재현한 경로:
//
//   전체 실행: "시간 지정 30분" -> "무한 반복" -> 매크로 저장 -> 다시 열기
//              -> "시간 지정"을 고르면 30분이 아니라 **1분**
//   사이클 단계: "시간 30초" -> "한 번만" -> 다시 "시간"이면 **60초**
//              (저장했다 여는 것도 아니고 모달을 닫았다 열기만 해도 그랬다)
//
// 30분 돌 줄 알았던 매크로가 1분만 돌고 끝나는데, 화면에는 "시간 지정"이라고
// 적혀 있어서 뭐가 틀렸는지 알 단서가 없다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const js = fs.readFileSync('frontend/main.js', 'utf8');
const py = fs.readFileSync('backend/server.py', 'utf8');

// ── 전체 실행 설정 ──────────────────────────────────────────────────────────
const save = /async saveGlobalSettings\(\)\s*\{[\s\S]*?\n    \}/.exec(js);
check(save !== null, 'saveGlobalSettings를 찾지 못했습니다.');

check(!/loop_count:\s*1\s*,/.test(save[0]),
    '저장 payload가 loop_count를 무조건 1로 전송합니다 - 횟수 모드가 아닐 때 저장된 횟수가 삭제됩니다.');
check(!/loop_duration:\s*0(\.0)?\s*,/.test(save[0]),
    '저장 payload가 loop_duration을 무조건 0으로 전송합니다 - 시간 모드가 아닐 때 저장된 시간이 삭제됩니다.');
check(/loop_mode === 'count'\) payload\.loop_count/.test(save[0])
    && /loop_mode === 'duration'\) payload\.loop_duration/.test(save[0]),
    '지금 선택한 모드의 값을 전송하지 않습니다.');

// 서버는 안 보낸 값을 건드리지 않아야 위 방식이 성립한다.
check(/if req\.loop_count is not None/.test(py) && /if req\.loop_duration is not None/.test(py),
    '서버가 안 전송한 값도 덮어씁니다 - 그러면 제외해서 전송하는 방식이 무너집니다.');

// 모드를 바꾸면 그 모드가 쓰던 값을 되살려야 한다. 칸이 비면 1로 읽힌다.
check(/_globalLoopValues/.test(js), '모드별 값을 기억해 두는 곳이 없습니다.');
const onChange = /onGlobalLoopModeChanged\(save = true\)\s*\{[\s\S]*?\n    \}/.exec(js);
check(onChange !== null, 'onGlobalLoopModeChanged를 찾지 못했습니다.');
check(/remembered\.count/.test(onChange[0]) && /remembered\.duration/.test(onChange[0]),
    '모드를 변경할 때 그 모드의 값을 입력란에 복원하지 않습니다.');

// 0이나 음수 시간은 "시작하자마자 끝나는" 매크로가 된다.
check(/def _loop_duration_or_default/.test(py),
    '전체 실행 시간이 0·음수여도 그대로 저장됩니다 - 매크로가 시작하자마자 정지합니다.');
check(/engine\.global_loop_duration = _loop_duration_or_default/.test(py),
    '저장 지점에서 실행 시간을 확인하지 않습니다.');

// ── 사이클 단계 설정 (같은 실수가 두 군데 있었다) ──────────────────────────
const stepSave = /async saveCycleStep\(\)\s*\{[\s\S]*?const loopVal/.exec(js);
check(stepSave !== null, 'saveCycleStep을 찾지 못했습니다.');
check(!/loop_count:\s*1\s*,/.test(stepSave[0]),
    '단계 저장이 loop_count를 무조건 1로 전송합니다.');
check(!/loop_duration:\s*60(\.0)?\s*,/.test(stepSave[0]),
    '단계 저장이 loop_duration을 무조건 60으로 전송합니다.');
check(/_stepLoopValues/.test(js), '단계의 모드별 값을 기억해 두는 곳이 없습니다.');

const stepChange = /onStepLoopModeChange\(\)\s*\{[\s\S]*?\n    \}/.exec(js);
check(stepChange !== null, 'onStepLoopModeChange를 찾지 못했습니다.');
check(/remembered\.count/.test(stepChange[0]) && /remembered\.duration/.test(stepChange[0]),
    '단계 모드를 변경할 때 그 모드의 값을 복원하지 않습니다.');

// 화면이 값을 빼고 보내려면 서버가 그 필드를 필수로 두면 안 된다(422가 난다).
check(/loop_count: Optional\[int\] = None/.test(py)
    && /loop_duration: Optional\[float\] = None/.test(py),
    'CycleStepEditRequest가 반복 값을 필수로 요구합니다 - 제외하고 전송하면 요청이 거절됩니다.');
check(/if req\.loop_count is not None:/.test(py) && /if req\.loop_duration is not None:/.test(py),
    '단계 수정이 안 전송한 값도 덮어씁니다.');

console.log('global loop settings tests passed');

// ── 🔁 목록마다 반복(for_each)은 블록 모드가 표현할 수 없다 ──────────────
//
// **실측으로 잡은 데이터 손실.** for_each는 블록으로 그릴 방법이 없는데, 잠금 조건이
// count/duration만 보고 있어서 **평범한 사이클처럼 그려졌다.** 그러면 다음 runSync가
// "반복 블록이 없네"라고 읽어 loop_mode: 'once'를 되밀어 넣는다 - 사용자는 블록 모드를
// 열어보기만 했는데 목록 반복이 사라진다. 바로 위 count/duration이 겪은 것과 같은 사고다.
{
    const blocks = fs.readFileSync('frontend/blocks.js', 'utf8');
    const marker = "const supported = ";
    const at = blocks.indexOf(marker);
    check(at > 0, 'blocks.js에서 사이클 잠금 조건을 찾지 못했습니다.');
    const condition = blocks.slice(at, blocks.indexOf(';', at));
    check(/loop_mode !== 'for_each'/.test(condition),
        'for_each 사이클이 잠기지 않습니다 — 블록 모드를 열어보는 것만으로 목록 반복이 사라집니다: '
        + condition);

    // 서버가 for_each를 정식 반복 방식으로 알고 있어야 위 잠금이 의미가 있다.
    const server = fs.readFileSync('backend/server.py', 'utf8');
    check(/CYCLE_LOOP_MODES = \([^)]*"for_each"/.test(server),
        '서버가 for_each를 반복 방식으로 받지 않습니다.');
}
