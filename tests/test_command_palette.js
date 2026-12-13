// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ⌘ 명령 팔레트 (Ctrl+K).
//
// 기능이 늘수록 "어느 탭 어느 버튼이었지"가 늘어난다. 그때 사용자가 아는 것은 **하려는
// 일**이지 버튼 이름이 아니라서, 정확한 이름을 몰라도 찾혀야 한다.
//
// 이 시험은 목록 자체를 본다 - 명령이 늘 때 keywords를 빠뜨리면 그 기능은 팔레트에서
// 영영 안 찾힌다(있는데 못 찾는 것이 없는 것보다 나쁘다).
const fs = require('fs');
const vm = require('vm');

function check(value, message) {
    if (!value) throw new Error(message);
}

const source = fs.readFileSync('frontend/main.js', 'utf8');
const html = fs.readFileSync('frontend/index.html', 'utf8');

// ── 화면 쪽이 붙어 있는가 ────────────────────────────────────────────────────
check(html.includes('id="command-palette-modal"'), '명령 팔레트 창이 없습니다.');
check(html.includes('id="command-palette-input"'), '검색 입력칸이 없습니다.');
check(/ctrlKey \|\| e\.metaKey/.test(source) && /'k' \|\| e\.key === 'K'/.test(source),
    'Ctrl+K로 여는 길이 없습니다.');
check(source.includes("'ArrowDown'") && source.includes("'ArrowUp'"),
    '방향키로 고르는 길이 없습니다.');

// ── 명령 목록을 실제로 꺼내서 본다 ──────────────────────────────────────────
// main.js를 통째로 평가하지 않고 commandPaletteItems만 떼어내 부른다. 이 메서드는
// this.startCapture 같은 것을 **부르지 않고 감싸기만** 하므로 가짜 this로 충분하다.
const start = source.indexOf('commandPaletteItems() {');
check(start > 0, 'commandPaletteItems를 찾지 못했습니다.');
let depth = 0, end = -1;
for (let i = source.indexOf('{', start); i < source.length; i++) {
    if (source[i] === '{') depth++;
    else if (source[i] === '}') { depth--; if (depth === 0) { end = i + 1; break; } }
}
check(end > start, 'commandPaletteItems의 끝을 찾지 못했습니다.');

const context = vm.createContext({ document: { querySelector: () => null } });
vm.runInContext(`this.items = (function () { ${source.slice(start + 'commandPaletteItems()'.length, end)} }).call({});`, context);
const items = context.items;

check(Array.isArray(items) && items.length >= 15,
    `명령이 너무 적습니다: ${items && items.length}`);
for (const item of items) {
    check(typeof item.label === 'string' && item.label.trim(), `label이 없는 명령: ${JSON.stringify(item)}`);
    check(typeof item.keywords === 'string' && item.keywords.trim(),
        `keywords가 없는 명령: "${item.label}" — 이름을 정확히 아는 사람만 찾을 수 있게 됩니다.`);
    check(typeof item.run === 'function', `run이 없는 명령: "${item.label}"`);
}

// ── 오늘 추가한 기능들이 팔레트에서 찾히는가 ────────────────────────────────
// 홈 탭에 버튼이 쌓이고 있어서, 새 기능일수록 팔레트로 찾을 수 있어야 한다.
function findable(query) {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return items.some(item =>
        words.every(word => `${item.label} ${item.keywords}`.toLowerCase().includes(word)));
}
for (const query of ['창 닫', 'qr', '바코드', '클립보드', '탐색', '리허설', '드래그', '조건']) {
    check(findable(query), `"${query}"로 아무것도 찾히지 않습니다.`);
}

// ── 가장 자주 하는 일도 있어야 한다 ─────────────────────────────────────────
// 처음엔 "액션 추가"만 들어 있었다. 팔레트를 열어 '저장'이나 '되돌'을 쳐도 아무것도
// 안 나왔는데, 그건 사용자가 하루에 제일 많이 하는 두 가지다. 한 번 그렇게 헛치면
// 다시 안 연다.
for (const query of ['저장', '불러', '되돌', '다시', '전체 삭제']) {
    check(findable(query), `"${query}"로 아무것도 찾히지 않습니다 - 자주 하는 일이 빠졌습니다.`);
}

// 사용자가 실제로 쓰는 말로도 찾혀야 한다. 기능 이름은 '클립보드'지만 사람은 '복사'라고
// 친다. 뜻이 통하는 말을 keywords에 안 넣으면 그 기능은 이름을 아는 사람만 쓴다.
for (const [query, expected] of [['복사', '값을 변수에 담기'], ['붙여넣기', '값을 변수에 담기'],
                                 ['날짜', '값을 변수에 담기'], ['실수', '실행 취소'],
                                 ['초기화', '전체 삭제']]) {
    const hit = items.find(item =>
        `${item.label} ${item.keywords}`.toLowerCase().includes(query.toLowerCase()));
    check(hit && hit.label.includes(expected),
        `"${query}"로 "${expected}"이(가) 안 찾힙니다 (찾힌 것: ${hit ? hit.label : '없음'}).`);
}

// 중복 라벨은 사용자가 어느 쪽인지 고를 수 없게 만든다.
const labels = items.map(i => i.label);
check(new Set(labels).size === labels.length,
    `같은 이름의 명령이 둘 이상입니다: ${labels.filter((l, i) => labels.indexOf(l) !== i)}`);

console.log('command palette tests passed');
