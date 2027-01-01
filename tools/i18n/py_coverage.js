// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 엔진·서버(파이썬)가 만드는 한국어 글 중 영어 사전으로 옮겨지지 않는 것을 센다(2026-12-08, 출시_전_할일 §1-1).
// node tools/i18n/py_coverage.js <저장소> <pylits.json>  - pylits.json은 tools/i18n/pylits.py 결과([{where, kind, key}]).
// 나오는 것: 옮겨지지 않는 항목만 같은 모양으로. 이름·숫자 자리({0})에 몇 가지 값을 넣어 **모두** 옮겨져야 한다(fills.js).
// tests/test_i18n_engine.py가 부른다.
const fs = require('fs');
const path = require('path');
const R = path.resolve(process.argv[2]);
const items = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
global.window = {};
require(path.join(R, 'frontend/i18n/en.js'));
for (const extra of ['en_screen.js', 'en_code.js', 'en_engine.js']) {
    const p = path.join(R, 'frontend/i18n', extra);
    if (fs.existsSync(p)) require(p);
}
require(path.join(R, 'frontend/i18n.js'));
const dict = window.ORNEL_I18N.en;
const tr = window.ornelI18n.makeTranslator(dict);
const HANGUL = /[가-힣]/;
const EMOJI = /[\u{1F000}-\u{1FAFF}☀-➿⬀-⯿⌀-⏿️‍]/gu;
const norm = s => String(s).replace(/\s+/g, ' ').trim();
const blocks = dict.blocks || {};
const { everyFill, translated } = require('./fills.js');

function covered(key) {
    for (const v of [key, key.replace(EMOJI, '')]) {
        if (!HANGUL.test(v.replace(/\{\d+\}/g, ''))) return true;
        if (Object.prototype.hasOwnProperty.call(blocks, norm(v))) return true;
        if (everyFill(v, t => translated(tr.translateText(t)))) return true;
    }
    return false;
}

process.stdout.write(JSON.stringify(items.filter(e => !covered(e.key))));
