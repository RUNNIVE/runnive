// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 받은 매크로·AI 기록의 글이 화면에서 코드로 실행되지 않는다(2026-12-25 보안 고침).
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');

const front = path.join(__dirname, '..', 'frontend');
const source = fs.readFileSync(path.join(front, 'main.js'), 'utf8').replace(/\r\n/g, '\n');
const start = source.indexOf('    escapeHtml(str) {');
const escapeHtml = new Function(`return ({${source.slice(start, source.indexOf('\n    }', start) + 6)}}).escapeHtml`)();

test('escapeHtml은 따옴표도 바꾼다 - 속성값 안에서도 쓴다', () => {
    const out = escapeHtml(`"' onfocus='alert(1)' <b>&`);
    assert(!/["'<>]/.test(out), out);
    assert.strictEqual(escapeHtml(null), '');
    assert.strictEqual(escapeHtml(0), '0');
});

test('매크로 파일에서 온 값은 속성과 글을 끊지 못한다', () => {
    assert(source.includes('onclick="api.toggleCycleGroup(${jsq(g.key)})"'));
    for (const name of ['region[', 'c[', 'start[', 'end[', 'dragDur', 'intv', 'amount']) {
        assert(!source.includes('value="${' + name), name);
        assert(!source.includes('innerHTML = `<span>영역 ${idx + 1}: (${' + name), name);
    }
    assert(!source.includes('>${l}</option>'), '입력 종류 이름');
});
