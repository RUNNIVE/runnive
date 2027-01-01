// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 화면 코드가 부르는 api 메서드가 **실제로 있는가**.
//
// AI 이어가기 탭의 "삭제" 버튼은 this.confirm(...)을 불렀는데, 이 앱의 확인창 함수는
// confirmDialog다. 없는 함수를 부르면 그 자리에서 오류가 나고 **아무 일도 일어나지
// 않는다** - 확인창도, 오류 안내도 없이 버튼이 죽은 것처럼 보였다(실측).
// 문법 오류가 아니라서 파일은 멀쩡히 읽히고, 그 버튼을 누르기 전에는 아무도 모른다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const js = fs.readFileSync('frontend/main.js', 'utf8');
const html = fs.readFileSync('frontend/index.html', 'utf8');

// ApiClient의 메서드 선언: 들여쓰기 4칸 + (async/static/get/set) + 이름 + '('.
const defined = new Set(
    [...js.matchAll(/^ {4}(?:async\s+|static\s+|get\s+|set\s+)?([A-Za-z_$][\w$]*)\s*\(/gm)]
        .map(m => m[1]));
check(defined.size > 100, 'ApiClient 메서드를 거의 찾지 못했습니다: ' + defined.size);
check(defined.has('confirmDialog'), 'confirmDialog 선언을 찾지 못했습니다.');

// 부르는 곳: main.js의 this.X( / api.X(, index.html의 api.X(.
// 이름과 '(' 사이에 공백이 없어야 호출이다 - 주석의 "api.uiMode (not ..."을 거른다.
// closest는 onclick 문자열 안의 this(= HTML 요소)가 부르는 DOM 기본 기능이다.
const DOM = new Set(['closest']);
const missing = [];
for (const [source, text, re] of [
    ['main.js', js, /\b(?:this|api)\.([A-Za-z_$][\w$]*)\(/g],
    ['index.html', html, /\bapi\.([A-Za-z_$][\w$]*)\(/g],
]) {
    for (const m of text.matchAll(re)) {
        if (!defined.has(m[1]) && !DOM.has(m[1])) {
            const line = text.slice(0, m.index).split('\n').length;
            missing.push(`${source}:${line} ${m[0]}`);
        }
    }
}
check(missing.length === 0,
    '없는 메서드를 부릅니다(누르면 알림 없이 정지합니다):\n  ' + missing.join('\n  '));

console.log('frontend-calls-exist tests passed');
