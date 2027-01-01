// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 화면 이모지 → 선 아이콘(frontend/ui_icons.js, 2026-11-29 확정 디자인).
// - 같은 이모지도 뒤 글로 아이콘을 고른다. 규칙에 없는 글자 기호(✕ ✓)는 그대로.
// - 규칙이 가리키는 아이콘은 모두 파일과 .ui-icon-<이름> 이 있어야 한다(없으면 빈 칸이 보인다).
// - 사용자가 지은 이름 자리와 도움말 창은 건너뛴다. 세 창(메인·떠 있는 막대·허락 알림)이 이 파일을 읽는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const I = require('../frontend/ui_icons.js');
const css = fs.readFileSync('frontend/style.css', 'utf8');
const src = fs.readFileSync('frontend/ui_icons.js', 'utf8');
const icons = new Set(fs.readdirSync('frontend/icons').filter(f => /\.(png|svg)$/.test(f)).map(f => f.replace(/\.(png|svg)$/, '')));

const cases = [
    ['🔍', '리허설', 'rehearse'], ['🔍', '화면 인식 클릭 (이미지·텍스트)', 'find-click'], ['🔍', '현재 화면에서 찾기', 'search'],
    ['⚙️', '설정 → AI 연결', 'settings'], ['⚙️', '프로그램 확인·종료', 'process'],
    ['📋', '텍스트 붙여넣기', 'paste'], ['📋', '경로 복사', 'copy'],
    ['⏰', 'AI 이어가기', 'ai-resume'], ['⏰', '예약 실행', 'schedule'],
    ['🧩', '앱 요소 조작', 'element-click'], ['🧩', '블록 모드', 'blocks'],
    ['👆', '우클릭', 'right-click'], ['👆', '좌클릭', 'click'],
    ['✕', '변환 불가', 'error'], ['❌', '실패', 'error'], ['⚠️', '주의', 'warning'],
    ['📌', '붙이기', 'dock'], ['📌', '고정됨', 'pin'],
    ['✕', '', null], ['✓', '실제 확인됨', null],
    // 2026-12-17 글자 기호와 새 아이콘 12종
    ['↩', '실행 취소', 'undo'], ['↩', '복구하기', 'restore'], ['↪', '다시 실행', 'redo'], ['↪', '사이클로 이동', null],
    ['■', '정지', 'stop'], ['●', '녹화 시작', 'record'], ['●', '저장 안 됨', null], ['●', '●●). 녹화하다', null],
    ['▶', '간단 모드', 'simple-mode'], ['▶', '프로그램 실행', 'launch'], ['▶', '매크로 시작', 'play'],
    ['✓', '적용', 'apply'], ['✓', '저장됨', null], ['🤖', 'AI에게 작업 요청', 'ai-task'], ['🤖', 'AI 판단', 'ai'],
    ['⏳', '창 표시 대기', 'wait-window'], ['⏳', '대기 시간 설정', 'wait'], ['🪟', '창 닫기', 'window-close'],
    ['↻', '바로 위 액션 반복', 'repeat'], ['↻', '새로 고침', 'refresh'], ['🔋', '배터리', 'battery'], ['💤', 'PC가', 'wake'],
    ['→', '설정', null],
];
for (const [e, after, want] of cases) assert.strictEqual(I.iconFor(e, after), want, `${e} ${after}`);

const missing = [];
for (const [, , name] of I.RULES) {
    if (!icons.has(name)) missing.push(`${name}: frontend/icons에 파일이 없다`);
    if (!css.includes(`.ui-icon-${name} {`)) missing.push(`${name}: style.css에 .ui-icon-${name}이 없다`);
}
assert.deepStrictEqual(missing, []);

for (const sel of ['[data-no-icons]', '[data-no-i18n]', '.recent-name', '.cu-title', '.ol-box-name']) {
    assert(src.includes(`'${sel}'`), `건너뛸 위치에 ${sel}이 없다`);
}
for (const tag of ['TEXTAREA', 'INPUT', 'CODE']) assert(src.includes(`'${tag}'`), `${tag} 안은 건너뛴다`);

const html = fs.readFileSync('frontend/index.html', 'utf8');
assert(html.indexOf('/static/ui_icons.js') > 0 && html.indexOf('/static/ui_icons.js') < html.indexOf('/static/main.js'), '메인 화면은 main.js보다 먼저 읽는다');
for (const f of ['overlay.html', 'approval_toast.html']) {
    assert(fs.readFileSync(path.join('frontend', f), 'utf8').includes('/static/ui_icons.js'), `${f}도 읽는다`);
}
// 화면 HTML(도움말 창 포함, 2026-12-05)에 규칙이 있는 이모지가 남지 않았다 - 새 글을 넣을 때 이모지 대신 아이콘 span을 쓴다.
// (화면에서는 ui_icons.js가 바꿔 주지만, 정적 HTML에 남으면 처음 그려질 때 이모지가 잠깐 보이고 도움말 제목 글자가 달라진다.)
{
    const EMOJI = /(?:[\u{1F300}-\u{1FAFF}☀-➿⬀-⯿⏩-⏺⌚⌛⌨⏏■▶◀●↩↪↶↺↻↕↗⤴⟳]️?)(?:‍[\u{1F300}-\u{1FAFF}]️?)*/gu;
    const body = html.slice(html.indexOf('<body'))
        .replace(/<(script|style|code|textarea|pre)\b[\s\S]*?<\/\1>/g, ' ')
        .replace(/<[^>]+>/g, ' ');
    const left = [];
    for (const m of body.matchAll(EMOJI)) {
        const after = body.slice(m.index + m[0].length, m.index + m[0].length + 40).trim();
        if (I.iconFor(m[0], after)) left.push(m[0] + ' ' + after.slice(0, 20));
    }
    assert.deepStrictEqual(left, [], '아이콘으로 변경할 이모지가 화면 HTML에 남아 있다');
}
// 도움말 칸 머리는 목차 단추의 아이콘을 같이 보여 준다.
assert(fs.readFileSync('frontend/main.js', 'utf8').includes("const labelIcon = button.querySelector('.ui-icon')?.outerHTML || '';"));
// 화면 글을 다듬으면 뒤의 글로 고르는 규칙도 함께 맞아야 한다(2026-12-31 - '끊기'→'연결 해제', '기다리기'→'대기'로 바꾸고 다른 아이콘이 나왔다).
for (const [emoji, text, icon] of [['🛑', '전체 연결 해제로 잠갔습니다', 'disconnect'], ['🛑', '정지', 'stop'],
    ['📥', '파일 받기 대기', 'wait'], ['📥', '패키지 가져오기', 'import'], ['📥', '변수에 값 저장', 'store-value'],
    ['⏳', '창 표시 대기', 'wait-window']]) {
    assert.strictEqual(I.iconFor(emoji, text), icon, `${emoji} ${text}`);
}
console.log('ui icons tests passed');
