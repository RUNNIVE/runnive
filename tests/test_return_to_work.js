// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🔙 낱말 설명 → 도움말 → '하던 작업으로'(main.js saveWorkSpot·returnToWork)가 **새 값을 옛 값으로 덮지 않는다**(2026-11-29 디버깅 r31).
//  - 같은 칸이 그대로 있는데 값이 바뀌었으면 도움말을 보는 사이 서버·AI가 바꾼 것 - 그대로 둔다.
//    (예전엔 스크립트 편집기의 새 내용이 옛 내용으로 덮여 '고친 것'이 되고, 적용하면 새 내용이 사라졌다.)
//  - 다시 그려져 비어 버린 칸에만 적던 글을 되살린다. 새로 그려진 칸에 이미 값이 있으면 그 값이 새 값이다.
const fs = require('fs');
const path = require('path');

const file = process.env.MAIN_JS || path.join(__dirname, '..', 'frontend', 'main.js');
const main = fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n');

function method(name) {
    const start = main.indexOf(`\n    ${name}(`);
    if (start < 0) throw new Error(`${name}를 찾지 못했습니다`);
    const end = main.indexOf('\n    }\n', start);
    return main.slice(start + 1, end + 6);
}

let failed = 0;
const check = (ok, message) => { if (!ok) { failed += 1; console.error('FAIL:', message); } };

function field(id, value, extra = {}) {
    const el = { tagName: 'TEXTAREA', type: 'textarea', id, value, placeholder: '', isConnected: true, events: 0,
                 getAttribute: () => '', dispatchEvent() { this.events += 1; }, ...extra };
    return el;
}

function makeApi(fields, byKey) {
    global.CSS = { escape: s => s };
    global.window = { scrollX: 0, scrollY: 0, scrollTo() {} };
    global.document = {
        activeElement: null,
        getElementById: () => null,
        querySelectorAll: sel => (sel === 'input, textarea' ? fields : []),
        querySelector: key => byKey[key] || null,
    };
    const src = ['_workKey', '_findWork', 'saveWorkSpot', 'returnToWork', '_clearHelpSpot', '_showBackToWork'].map(method).join('\n');
    const Cls = new Function(`return class { ${src} }`)();
    return new Cls();
}

// 1) 같은 칸, 서버가 새 내용으로 바꿈 → 새 내용 그대로
{
    const editor = field('script-editor', '옛 스크립트');
    const api = makeApi([editor], { '#script-editor': editor });
    api.saveWorkSpot(null);
    editor.value = 'AI가 수정한 새 스크립트';
    api.returnToWork();
    check(editor.value === 'AI가 수정한 새 스크립트', `서버·AI가 변경한 칸을 옛 값으로 덮었습니다: ${editor.value}`);
    check(editor.events === 0, '변경하지 않은 칸에 입력 신호를 전송했습니다');
}

// 2) 다시 그려져 비어 버린 칸 → 적던 글 되살림
{
    const old = field('memo', '적던 글');
    const byKey = { '#memo': old };
    const api = makeApi([old], byKey);
    api.saveWorkSpot(null);
    old.isConnected = false;
    const fresh = field('memo', '');
    byKey['#memo'] = fresh;
    api.returnToWork();
    check(fresh.value === '적던 글' && fresh.events === 1, `다시 그려진 빈 칸에 적던 글을 복원하지 않았습니다: ${fresh.value}`);
}

// 3) 다시 그려졌는데 새 값이 들어 있음 → 새 값 그대로
{
    const old = field('memo', '옛 값');
    const byKey = { '#memo': old };
    const api = makeApi([old], byKey);
    api.saveWorkSpot(null);
    old.isConnected = false;
    const fresh = field('memo', '서버의 새 값');
    byKey['#memo'] = fresh;
    api.returnToWork();
    check(fresh.value === '서버의 새 값', `다시 그려진 칸의 새 값을 옛 값으로 덮었습니다: ${fresh.value}`);
}

// 4) 번호 길로 찾은 칸이 생김새가 다르면(다른 줄의 다른 칸) 건드리지 않는다
{
    const old = field('x', '적던 글', { placeholder: '이름' });
    const byKey = { '#x': old };
    const api = makeApi([old], byKey);
    api.saveWorkSpot(null);
    old.isConnected = false;
    const other = field('x', '', { placeholder: '메모' });
    byKey['#x'] = other;
    api.returnToWork();
    check(other.value === '', '생김새가 다른 칸에 적던 글을 입력했습니다');
}

if (failed) process.exit(1);
console.log('return-to-work tests passed');
