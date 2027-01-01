// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 매크로를 통째로 바꾸는 길은 모두 최소화해 둔 녹화 편집을 먼저 묻는다(2026-12-25).
//
// 새 매크로·불러오기만 묻고 복구 방법·스크립트 적용·실행 취소는 말없이 바꿔, 고치던 편집을 저장할 수 없게 됐다.
// 서버에 매크로를 바꾸는 길이 새로 생기면 이 시험이 실패한다 - 화면에서 부르는 길이면 _postOpenMacro로 보내고 여기에 적는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { test } = require('node:test');

const ROOT = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(ROOT, file), 'utf8').replace(/\r\n/g, '\n');
const main = read('frontend/main.js');

// 서버 함수 → 화면이 부르는 길. null은 화면이 부르지 않거나 열린 매크로를 바꾸지 않는 까닭이 있는 것이다.
const CHANGERS = {
    new_macro: 'engine/new',
    load_macro: 'engine/load',
    open_first_example: 'onboarding/example',
    restore_macro_version: 'engine/versions/restore',
    autosave_recover: 'macro/autosave_recover',
    failure_recovery: 'engine/failure/recovery',
    import_script: 'script/import',
    _undo_or_redo: 'engine/undo·redo',
    _restore_snapshot: null,        // 위 길들이 쓰는 도우미
    cu_review_promote: null,        // 지금 매크로에 더하기만 한다(있던 액션은 그대로)
    patch_script: null,             // AI·API만 부른다 - 물어볼 화면이 없다
};

test('서버에서 매크로 전체를 변경하는 함수는 아는 것뿐이다', () => {
    const found = new Set();
    for (const part of read('backend/server.py').split(/\n(?=(?:async )?def |class |@)/)) {
        const name = /^(?:async )?def (\w+)/.exec(part)?.[1];
        const body = part.slice(part.indexOf('\n'));
        if (name && name !== '_count_opened'
            && /\b(_count_opened|_restore_snapshot|load_macro|import_script)\(|engine\.load_from_file\(/.test(body)) found.add(name);
    }
    assert.deepStrictEqual([...found].sort(), Object.keys(CHANGERS).sort());
});

test('화면은 그 길을 도우미로만 부른다', () => {
    const files = fs.readdirSync(path.join(ROOT, 'frontend')).filter(f => f.endsWith('.js'));
    for (const route of Object.values(CHANGERS).filter(r => r && !r.includes('·'))) {
        const calls = files.flatMap(f => [...read(`frontend/${f}`).matchAll(new RegExp(`\\.(\\w+)\\(\\s*['"\`]${route}['"\`](.*)`, 'g'))])
            .filter(m => m[1] !== 'get' && !m[2].includes("'preview'"));
        assert(calls.length, `${route}를 부르는 곳이 없다`);
        assert.deepStrictEqual([...new Set(calls.map(m => m[1]))], ['_postOpenMacro'], route);
    }
    for (const f of files) assert(!/['"`]engine\/(undo|redo)['"`]/.test(read(`frontend/${f}`)), `${f}가 실행 취소를 따로 부른다`);
    const start = main.indexOf('async _undoOrRedo(');
    const calls = [...main.matchAll(/`engine\/\$\{kind\}`/g)].map(m => m.index);
    const ask = main.indexOf('_confirmLeaveDraft(', start);
    assert(calls.length && calls.every(at => at > ask && at < main.indexOf('async clearScope(')), '확인하기 전에 되돌리면 안 된다');
});
