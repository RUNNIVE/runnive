// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 도움말의 **틀**이 맞물려 있는가.
//
// 도움말은 왼쪽 목차(버튼) + 오른쪽 칸(pane)으로 되어 있고, 칸 안의 소제목(h4) 하나하나를
// main.js의 initHelpGuide가 접히는 주제 카드로 바꾼다. 그래서 어긋나면 조용히 망가진다:
//   - 목차 버튼은 있는데 칸이 없으면 누를 때 오류가 나고,
//   - 칸은 있는데 목차에 없으면 그 내용은 검색으로만 닿는 고아가 되며,
//   - 첫 소제목 앞에 글을 쓰면 어느 카드에도 안 들어가 카드 위에 덩그러니 남는다.
// 예전 도움말은 "시작하기" 한 칸에 주제 32개가 쌓여 아무도 끝까지 못 읽었다 - 한 칸이
// 다시 그렇게 불어나는 것도 여기서 막는다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');
const start = html.indexOf('<section id="help-tab"');
const end = html.indexOf('</section>', start);
check(start > 0 && end > start, '도움말 탭을 찾지 못했습니다.');
const help = html.slice(start, end);

const navIds = [...help.matchAll(/class="sub-nav-item help-nav-item[^"]*" data-subtab="(help-[a-z]+)" data-desc="([^"]*)"/g)];
check(navIds.length >= 10, '도움말 목차 버튼을 거의 찾지 못했습니다: ' + navIds.length);
const paneIds = [...help.matchAll(/<div id="(help-[a-z]+)-pane" class="sub-tab-pane help-pane/g)].map(m => m[1]);

for (const [, id, desc] of navIds) {
    check(paneIds.includes(id), `목차의 "${id}"에 해당하는 칸이 없습니다.`);
    check(desc.trim().length > 5, `목차 "${id}"에 한 줄 설명(data-desc)이 없습니다 - 칸 머리말에 나옵니다.`);
}
for (const id of paneIds) {
    check(navIds.some(m => m[1] === id), `칸 "${id}"가 목차에 없습니다 - 검색으로만 닿는 고아가 됩니다.`);
}
check(new Set(navIds.map(m => m[1])).size === navIds.length, '목차에 같은 칸이 두 번 있습니다.');
check(help.includes('class="sub-nav-item help-nav-item active" data-subtab="help-start"'),
    '처음 열 때 보이는 칸은 시작하기여야 합니다(api.openStartGuide가 그리로 데려갑니다).');

// 칸마다: 첫 줄은 소제목, 주제는 너무 많지 않게
const paneStarts = [...help.matchAll(/<div id="(help-[a-z]+)-pane"[^>]*>/g)];
paneStarts.forEach((m, i) => {
    const bodyStart = m.index + m[0].length;
    const bodyEnd = i + 1 < paneStarts.length ? paneStarts[i + 1].index : help.length;
    const body = help.slice(bodyStart, bodyEnd);
    const firstTag = body.match(/<([a-z0-9]+)[\s>]/i);
    check(firstTag && firstTag[1] === 'h4',
        `칸 "${m[1]}"이 소제목(h4)으로 시작하지 않습니다 - 첫 소제목 앞 글은 어느 카드에도 안 들어갑니다.`);
    const topics = (body.match(/<h4 class="edit-section-title/g) || []).length;
    check(topics >= 1, `칸 "${m[1]}"에 주제가 없습니다.`);
    check(topics <= 20, `칸 "${m[1]}"에 주제가 ${topics}개입니다 - 20개를 넘으면 칸을 분리하세요.`);
    check(!/<h4(?![^>]*edit-section-title)/.test(body),
        `칸 "${m[1]}"에 edit-section-title이 아닌 h4가 있습니다 - 카드로 변경되지 않습니다.`);
});

check(/\bapi\.initHelpGuide\(\)/.test(js), 'main.js가 initHelpGuide를 부르지 않습니다 - 도움말이 옛 한 장짜리 글로 보입니다.');
check(js.includes("'#help-search-results .help-result'") || js.includes('help-search-results'),
    '도움말 검색 결과 위치를 사용하는 코드가 없습니다.');
check(help.includes('id="help-search"') && help.includes('id="help-search-results"'),
    '도움말 검색창 또는 결과 위치가 없습니다.');

console.log('help-structure tests passed');
