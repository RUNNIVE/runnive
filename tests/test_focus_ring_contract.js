// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 포커스 테두리 계약 (frontend/style.css · index.html) - 잘리거나 사라지는 포커스 표시를 다시 만들지 않게.
//
// 2026-10-04: 모달 맨 위 입력칸의 파란 테두리 윗선이 끊겨 보였다. 바깥 테두리(요소 밖 4px)가 스크롤 사이클
// 가장자리에서 잘리고, 간격이 좁은 이웃·붙여 놓은 칸에 덮였기 때문이다. 고친 구조를 글자 수준에서 지킨다
// (픽셀은 실제 화면 확인에서 본다).
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// 아주 단순한 규칙 읽기: "선택자 { 내용 }" 묶음(@media 안쪽도 함께 본다).
const rules = [];
for (const m of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    rules.push({ selector: m[1].trim().replace(/\s+/g, ' '), body: m[2] });
}
const decl = (body, prop) => {
    const m = body.match(new RegExp(`(?:^|;|\\s)${prop}\\s*:\\s*([^;]+)`));
    return m ? m[1].trim() : null;
};

// 1. 공통 포커스 표시: 버튼·입력칸·고르개·여러 줄 칸의 파란 2px 테두리가 그대로 있다
const base = rules.find(r => /button:focus-visible/.test(r.selector) && /input:focus-visible/.test(r.selector)
    && /select:focus-visible/.test(r.selector) && /textarea:focus-visible/.test(r.selector));
assert(base, '공통 포커스 규칙(button/input/select/textarea:focus-visible)이 없습니다.');
assert(/2px solid var\(--accent-blue\)/.test(decl(base.body, 'outline') || ''), '공통 포커스 테두리가 파란 2px가 아닙니다.');

// 2. 글자 입력칸·고르개·여러 줄 칸은 테두리를 경계 안쪽에 그린다(잘리거나 덮이지 않게)
const inner = rules.find(r => /select:focus-visible/.test(r.selector) && /textarea:focus-visible/.test(r.selector)
    && decl(r.body, 'outline-offset') === '-2px');
assert(inner, '입력란 포커스 테두리를 안쪽에 그리는 규칙이 없습니다.');
assert(/input:where\(:not\(\[type="checkbox"\]\)/.test(inner.selector), '체크박스까지 안쪽 테두리를 사용하고 있습니다.');
assert(rules.indexOf(inner) > rules.indexOf(base), '안쪽 테두리 규칙이 공통 규칙보다 앞에 있어 덮입니다.');

// 3. 포커스된 컨트롤은 이웃 위에 그린다 - 약한 선택자(:where)라서 스스로 z-index를 정한 컨트롤은 그대로
const lift = rules.find(r => r.selector.startsWith(':where(') && /:focus-visible$/.test(r.selector) && decl(r.body, 'z-index') === '1');
assert(lift, '포커스된 컨트롤을 위로 올리는 규칙이 없습니다.');
assert(!/position/.test(lift.body), '포커스 때 position을 변경하면 컨트롤 위치가 움직일 수 있습니다.');

// 4. 대체 표시 없이 outline: none만 쓴 포커스 규칙이 없다
for (const r of rules) {
    if (!/:focus/.test(r.selector)) continue;
    if (!/outline\s*:\s*none/.test(r.body)) continue;
    const replaced = /box-shadow\s*:/.test(r.body) || /outline\s*:\s*\d/.test(r.body);
    if (replaced) continue;
    // `X:focus { outline: none }`은 같은 X의 :focus-visible 규칙이 표시를 줄 때만 허용한다(마우스 포커스만 끈다)
    const m = r.selector.match(/^([^,:]+):focus$/);
    const visible = m && rules.some(o => o.selector.includes(`${m[1]}:focus-visible`) && /box-shadow\s*:|outline\s*:\s*\d/.test(o.body));
    assert(visible, `포커스 표시를 삭제하기만 하는 규칙이 있습니다: ${r.selector}`);
}

// 5. 스크롤 사이클은 포커스로 스크롤될 때 테두리 자리를 남긴다, 모달 가운데는 테두리 자리를 갖는다
const scrollPad = rules.filter(r => decl(r.body, 'scroll-padding'));
for (const sel of ['.modal-body', '.lib-list', '.settings-body', '.main-content']) {
    assert(scrollPad.some(r => r.selector.split(',').map(s => s.trim()).includes(sel)), `${sel}에 scroll-padding이 없습니다.`);
}
const modalBody = rules.find(r => r.selector === '.modal-body' && decl(r.body, 'overflow-y'));
assert(modalBody && parseFloat(decl(modalBody.body, 'padding')) >= 4, '.modal-body에 포커스 테두리 위치(4px)가 없습니다.');
assert(decl(modalBody.body, 'overflow-y') === 'auto', '.modal-body의 스크롤을 변경했습니다.');

// 6. 줄 이름 칸은 잘라내지 않는다(이름 버튼의 포커스 테두리까지 잘렸다) - 긴 이름은 자르지 않고 줄을 바꾼다
const libName = rules.find(r => r.selector === '.lib-name');
assert(libName && !/overflow/.test(libName.body), '.lib-name이 다시 내용을 잘라냅니다.');
const libBtn = rules.find(r => r.selector === '.lib-name-btn');
assert(/overflow-wrap\s*:\s*anywhere/.test(libBtn.body) && decl(libBtn.body, 'min-width') === '0', '긴 이름이 줄을 변경하지 않습니다.');

// 7. 조건 이름 칸: 포커스할 수 있는 평범한 한 줄 칸이고 편집 창에서 첫 칸이다
const editor = html.slice(html.indexOf('id="condition-modal"'), html.indexOf('id="cond-usage-modal"'));
const nameTag = editor.match(/<input[^>]*id="cond-name"[^>]*>/)[0];
assert(!/disabled|readonly|tabindex="-1"/.test(nameTag), '조건 이름 칸에 포커스할 수 없습니다.');
assert(/type="text"/.test(nameTag) && /class="input-field"/.test(nameTag));
const firstField = editor.match(/<(input|select|textarea)\b(?![^>]*type="hidden")[^>]*>/)[0];
assert(firstField.includes('id="cond-name"'), '조건 이름 칸이 편집 창의 첫 칸이 아닙니다.');

console.log('focus ring contract tests passed');
