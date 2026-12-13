// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 글 여러 개를 화면 번역기(frontend/i18n.js)로 옮겨 본다 - 파이썬 번역기(backend/native_text.py)와 견주는 데 쓴다.
//   node tools/i18n/translate_many.js <저장소> <글목록.json>  → 같은 순서의 결과 목록(JSON, 못 옮기면 null)
const fs = require('fs');
const path = require('path');
const R = path.resolve(process.argv[2]);
const items = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
global.window = {};
require(path.join(R, 'frontend/i18n/en.js'));
for (const extra of ['en_screen.js', 'en_code.js', 'en_engine.js']) require(path.join(R, 'frontend/i18n', extra));
require(path.join(R, 'frontend/i18n.js'));
const tr = window.ornelI18n.makeTranslator(window.ORNEL_I18N.en);
process.stdout.write(JSON.stringify(items.map(s => {
    const out = tr.translateText(s);
    return out === undefined ? null : out;
})));
