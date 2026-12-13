// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🏷 낱말 설명(frontend/term_tips.js)이 지키는 것 - 2026-11-28 화면 글 규칙(CLAUDE.md "화면 글은 짧은 낱말로").
//  1. 화면 코드가 쓰는 설명 열쇠는 모두 있다(없으면 낱말만 보이고 설명이 조용히 사라진다).
//  2. 설명이 가리키는 도움말 칸·제목이 실제로 있다(도움말 줄을 눌렀는데 아무 일도 안 일어나면 안 된다).
//  3. 설명은 짧고, 사람 말투다(번역투·딱딱한 말 몇 가지를 막는다).
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..');
const src = fs.readFileSync(path.join(root, 'frontend', 'term_tips.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'frontend', 'index.html'), 'utf8');
const mainJs = fs.readFileSync(path.join(root, 'frontend', 'main.js'), 'utf8');

const noop = () => {};
const sandbox = { window: {}, document: { addEventListener: noop, createElement: () => ({}), body: { appendChild: noop } } };
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const { TIPS, attrs } = sandbox.window.RunTips;

let failed = 0;
const check = (ok, message) => { if (!ok) { failed += 1; console.error('FAIL:', message); } };

// 도움말 칸별 주제 제목
const paneTitles = {};
const paneRe = /id="(help-[a-z0-9-]+)-pane"/g;
const panes = [];
let m;
while ((m = paneRe.exec(html))) panes.push([m[1], m.index]);
panes.forEach(([name, pos], i) => {
    const end = i + 1 < panes.length ? panes[i + 1][1] : html.length;
    const titles = [...html.slice(pos, end).matchAll(/<h4 class="edit-section-title[^"]*">([\s\S]*?)<\/h4>/g)]
        .map(x => x[1].replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim());
    paneTitles[name] = new Set(titles);
});

const BANNED = [/에 대해/, /을 통해|를 통해/, /하는 것이 가능/, /에 있어서/, /되어집니다/, /수 있습니다.*수 있습니다/];
for (const [key, entry] of Object.entries(TIPS)) {
    check(typeof entry.tip === 'string' && entry.tip.trim(), `${key}: 설명 글이 비었습니다`);
    check(entry.tip.length <= 130, `${key}: 설명이 너무 깁니다(${entry.tip.length}자) - 자세한 것은 도움말로`);
    for (const re of BANNED) check(!re.test(entry.tip), `${key}: 피할 말투 ${re} - "${entry.tip}"`);
    const [pane, title] = entry.help || [];
    check(pane && title, `${key}: 도움말 자리가 없습니다`);
    if (pane && title) {
        check(paneTitles[pane], `${key}: 도움말 칸 ${pane}이 없습니다`);
        check(paneTitles[pane] && paneTitles[pane].has(title), `${key}: ${pane}에 '${title}' 주제가 없습니다`);
    }
}

// 화면 코드가 쓰는 열쇠
const used = new Set([...mainJs.matchAll(/(?:\btip|RunTips\.attrs)\(\s*'([a-z][\w.]*)'/g)].map(x => x[1]));
const ternary = [...mainJs.matchAll(/tip\(\s*[^)]*?\?\s*'([a-z][\w.]*)'\s*:\s*'([a-z][\w.]*)'/g)];
ternary.forEach(x => { used.add(x[1]); used.add(x[2]); });
check(used.size > 30, `화면 코드에서 찾은 설명 열쇠가 너무 적습니다(${used.size}) - 찾는 식이 틀렸을 수 있습니다`);
for (const key of used) check(TIPS[key], `main.js가 쓰는 설명 열쇠 ${key}가 term_tips.js에 없습니다`);

// 상태·방식은 열쇠를 이어 붙여 쓴다(cu.rv.${status}, cu.how.${how}) - 나올 수 있는 값이 모두 있어야 한다.
for (const status of ['confirmed', 'review', 'unconvertible', 'removed']) check(TIPS[`cu.rv.${status}`], `상태 ${status}의 설명이 없습니다`);
const howBlock = mainJs.slice(mainJs.indexOf('cuReviewHowText(how) {'), mainJs.indexOf("}[how] || ''"));
const hows = [...howBlock.matchAll(/(\w+): '/g)].map(x => x[1]);
check(hows.length >= 10, '방식 목록을 찾지 못했습니다');
for (const how of hows) check(TIPS[`cu.how.${how}`], `방식 ${how}의 설명이 없습니다`);

// 속성 글은 따옴표·꺾쇠를 막는다(설명에 사용자가 지은 이름이 섞여도 화면이 깨지지 않게)
check(attrs('cu.rv.review', '"><img src=x onerror=1>').indexOf('<img') === -1, '덧붙인 글이 HTML로 새어 나옵니다');
check(attrs('없는.열쇠') === '', '없는 열쇠는 빈 글이어야 합니다');

// 도움말 카드에 번호를 달고, 제목으로 찾아 펼친다
check(mainJs.includes("num.className = 'help-topic-num'"), '도움말 카드에 번호가 없습니다');
check(/openHelpTopicByTitle\(subtab, title/.test(mainJs) && /helpTopicRef\(subtab, title\)/.test(mainJs), '도움말 자리 함수가 없습니다');
// 도움말로 갔다 와도 하던 작업 그대로(2026-11-28): 갈 때 잡아 두고, 어떻게 닫든 돌아온다
check(/saveWorkSpot\(anchor\)/.test(mainJs) && /returnToWork\(\)/.test(mainJs), '하던 작업을 잡아 두고 되살리는 함수가 없습니다');
check(src.includes('saveWorkSpot?.(anchor)') && src.includes('fromWork: true'), '도움말 줄을 누를 때 하던 작업을 잡아 두지 않습니다');
check(src.includes('임시저장돼서 사라지지 않아요'), '도움말 줄 아래 안심 문구가 없습니다');
check(html.includes('id="help-back-to-work"'), '도움말에 하던 작업으로 단추가 없습니다');
check(/root\.style\.display === 'none' && this\._workSpot/.test(mainJs), 'Esc·바깥 누르기로 닫으면 하던 자리로 돌아가지 않습니다');
check(html.indexOf('/static/term_tips.js') !== -1 && html.indexOf('/static/term_tips.js') < html.indexOf('/static/main.js'),
    'term_tips.js를 main.js보다 먼저 불러야 합니다');

if (failed) { console.error(`${failed} check(s) failed`); process.exit(1); }
console.log(`term-tips tests passed (${Object.keys(TIPS).length} tips, ${used.size} used)`);
