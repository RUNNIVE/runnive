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
    ['🔍', '리허설', 'rehearse'], ['🔍', '찾아 클릭 (이미지·텍스트)', 'find-click'], ['🔍', '지금 화면에서 찾아보기', 'search'],
    ['⚙️', '설정 → AI 연결', 'settings'], ['⚙️', '프로그램 확인·종료', 'process'],
    ['📋', '글자 붙여넣기', 'paste'], ['📋', '경로 복사', 'copy'],
    ['⏰', 'AI 이어가기', 'ai-resume'], ['⏰', '정해진 시각마다 실행', 'schedule'],
    ['🧩', '앱 요소 누르기', 'element-click'], ['🧩', '블록 모드', 'blocks'],
    ['👆', '우클릭', 'right-click'], ['👆', '좌클릭', 'click'],
    ['✕', '변환 불가', 'error'], ['❌', '실패', 'error'], ['⚠️', '주의', 'warning'],
    ['📌', '붙이기', 'dock'], ['📌', '굳힘', 'pin'],
    ['✕', '', null], ['✓', '실제 확인됨', null],
];
for (const [e, after, want] of cases) assert.strictEqual(I.iconFor(e, after), want, `${e} ${after}`);

const missing = [];
for (const [, , name] of I.RULES) {
    if (!icons.has(name)) missing.push(`${name}: frontend/icons에 파일이 없다`);
    if (!css.includes(`.ui-icon-${name} {`)) missing.push(`${name}: style.css에 .ui-icon-${name}이 없다`);
}
assert.deepStrictEqual(missing, []);

for (const sel of ['[data-no-icons]', '[data-no-i18n]', '.recent-name', '.cu-title', '.ol-box-name']) {
    assert(src.includes(`'${sel}'`), `건너뛸 자리에 ${sel}이 없다`);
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
    const EMOJI = /(?:▶️|[\u{1F300}-\u{1FAFF}☀-➿⬀-⯿⏩-⏺⌚⌛⌨⏏]️?)(?:‍[\u{1F300}-\u{1FAFF}]️?)*/gu;
    const body = html.slice(html.indexOf('<body'))
        .replace(/<(script|style|code|textarea|pre)\b[\s\S]*?<\/\1>/g, ' ')
        .replace(/<[^>]+>/g, ' ');
    const left = [];
    for (const m of body.matchAll(EMOJI)) {
        const after = body.slice(m.index + m[0].length, m.index + m[0].length + 40).trim();
        if (I.iconFor(m[0], after)) left.push(m[0] + ' ' + after.slice(0, 20));
    }
    assert.deepStrictEqual(left, [], '아이콘으로 바꿀 이모지가 화면 HTML에 남아 있다');
}
// 도움말 칸 머리는 목차 단추의 아이콘을 같이 보여 준다.
assert(fs.readFileSync('frontend/main.js', 'utf8').includes("const labelIcon = button.querySelector('.ui-icon')?.outerHTML || '';"));
console.log('ui icons tests passed');
