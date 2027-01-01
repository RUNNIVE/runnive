// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 같은 액션을 **어디서 봐도 같은 이름**으로 부르는가.
//
// 액션 이름은 네 군데에 따로 적혀 있다 - 홈 탭 버튼, 창을 열 때 코드가 붙이는 제목,
// HTML에 적힌 창 제목, Ctrl+K 명령 팔레트. 한 번에 "~ 다루기" 다섯 개의 이름을 바꿨는데,
// 한 곳이라도 빠뜨리면 사용자는 "창 크기·위치 조절"을 눌렀는데 "창 다루기" 창이 뜨는 걸
// 보고 다른 기능을 연 줄 안다. 팔레트에서 옛 이름으로 찾으면 아예 안 나온다.
//
// 팔레트는 뒤에 "(최소화·맨 앞으로·옮기기)"처럼 설명을 덧붙일 수 있으므로 괄호 앞까지만 비교한다.
const assert = require('assert');
const fs = require('fs');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');

// 이름만 견준다: 끝의 (괄호 설명)과 앞의 이모지(창 제목·명령 팔레트에 남은 것)는 뺀다 - 화면 단추는 2026-11-29부터 선 아이콘.
const base = (label) => label.replace(/^[←-⯿\u{1F300}-\u{1FAFF}️‍]+\s*/u, '').replace(/\s*\([^)]*\)\s*$/, '').trim();

const panelStart = html.indexOf('<h3 class="panel-title" id="home-panel-title">액션 추가</h3>');
assert(panelStart > 0, '홈 탭의 액션 추가 판을 찾지 못했습니다.');
const panel = html.slice(panelStart, html.indexOf('</div>\n                </div>', panelStart) + 1 || panelStart + 8000);

// 단추 안에는 선 아이콘 span이 먼저 온다(2026-11-29) - 태그를 걷어 낸 글만 이름으로 본다.
const homeButtons = [...panel.matchAll(/onclick="api\.(open\w+)\(\)"[^>]*>(.*?)<\/button>/g)]
    .map(m => ({ fn: m[1], label: m[2].replace(/<[^>]+>/g, '').trim() }));
assert(homeButtons.length >= 10, '홈 탭 버튼을 거의 못 읽었습니다: ' + homeButtons.length);

// 팔레트 항목 하나 = `{ label: '...', ... run: () => this.openX() }`. 다음 항목으로 넘어가지 않게 끊는다.
const palette = new Map();
for (const m of js.matchAll(/\{ label: '([^']+)',((?:(?!\{ label:)[\s\S])*?)run: \(\) => this\.(\w+)\(\)/g)) {
    if (!palette.has(m[3])) palette.set(m[3], m[1]);
}

const problems = [];
let checkedModals = 0;
for (const { fn, label } of homeButtons) {
    const at = js.indexOf(`\n    ${fn}(`) >= 0 ? js.indexOf(`\n    ${fn}(`) : js.indexOf(`\n    async ${fn}(`);
    if (at < 0) { problems.push(`${fn}: main.js에 함수가 없습니다`); continue; }
    const body = js.slice(at, at + 3000);
    const mode = body.match(/_setModalMode\('([\w-]+)', [^,]+, '([^']+)'\)/);
    if (mode) {
        checkedModals++;
        if (base(mode[2]) !== base(label)) problems.push(`${label}: 창을 열 때 붙는 제목이 "${mode[2]}"`);
        const i = html.indexOf(`id="${mode[1]}"`);
        const titleHtml = i >= 0 && html.slice(i, i + 1200).match(/class="modal-title"[^>]*>((?:<span class="ui-icon[^>]*><\/span>)?[^<]+)</);
        const title = titleHtml && [titleHtml[0], titleHtml[1].replace(/<[^>]+>/g, '')];
        if (!title) problems.push(`${label}: ${mode[1]}의 제목을 찾지 못했습니다`);
        else if (base(title[1]) !== base(label)) problems.push(`${label}: HTML 창 제목이 "${title[1].trim()}"`);
    }
    const pal = palette.get(fn);
    if (!pal) problems.push(`${label}: Ctrl+K 명령 팔레트에 없습니다`);
    else if (base(pal) !== base(label)) problems.push(`${label}: 명령 팔레트에서는 "${pal}"`);
}
assert(checkedModals >= 8, '창 제목을 붙이는 액션을 거의 찾지 못했습니다 - 읽는 규칙이 낡았습니다: ' + checkedModals);
assert.deepStrictEqual(problems, [], '같은 액션이 곳마다 다른 이름입니다:\n  ' + problems.join('\n  '));

// 옛 이름이 사용자 눈에 띄는 곳에 남아 있지 않은가(바꾼 이름을 되돌려 쓰는 실수 방지).
const OLD = ['창 다루기', '프로그램 다루기', '브라우저 다루기', '텍스트 다루기', '파일·폴더 다루기', '파일 다루기'];
const flow = fs.readFileSync('frontend/flowchart.js', 'utf8');
const leftovers = [];
for (const [file, text] of [['index.html', html], ['main.js', js], ['flowchart.js', flow]]) {
    for (const old of OLD) if (text.includes(old)) leftovers.push(`${file}: ${old}`);
}
assert.deepStrictEqual(leftovers, [], '옛 이름이 남아 있습니다');

console.log('action names match tests passed');
