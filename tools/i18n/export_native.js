// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 화면 밖 창(시작 화면·트레이·Windows 대화 상자·파일 고르기·녹화 안내)용 영어 사전 만들기(2026-12-09, 출시_전_할일 §1-1).
// 그 창들은 파이썬이 직접 그려 frontend/i18n.js가 닿지 않는다. 그래서 화면 사전(en*.js)의 글 부분(text·patterns·parts)을
// 그대로 JSON으로 내보내고, backend/native_text.py가 같은 규칙으로 옮긴다. 영어는 한 곳(en*.js)에만 적는다.
//   node tools/i18n/export_native.js <저장소>          → frontend/i18n/en_native.json 다시 쓰기
//   node tools/i18n/export_native.js <저장소> --check  → 지금 파일과 다르면 1로 끝남(tests/test_native_text.py)
const fs = require('fs');
const path = require('path');
const R = path.resolve(process.argv[2] || '.');
const OUT = path.join(R, 'frontend/i18n/en_native.json');
global.window = {};
require(path.join(R, 'frontend/i18n/en.js'));
for (const extra of ['en_screen.js', 'en_code.js', 'en_engine.js']) require(path.join(R, 'frontend/i18n', extra));
const en = window.ORNEL_I18N.en;

// 한 줄에 하나씩 - 고친 곳만 diff에 보이게.
const line = v => JSON.stringify(v);
const text = Object.entries(en.text || {}).map(([k, v]) => `  ${line(k)}: ${line(v)}`).join(',\n');
const list = arr => (arr || []).map(p => `  ${line(p)}`).join(',\n');
const body = '{"text": {\n' + text + '\n},\n"patterns": [\n' + list(en.patterns) + '\n],\n"parts": [\n' + list(en.parts) + '\n]}\n';

if (process.argv.includes('--check')) {
    const now = fs.existsSync(OUT) ? fs.readFileSync(OUT, 'utf8').replace(/\r\n/g, '\n') : '';
    if (now !== body) {
        process.stderr.write('frontend/i18n/en_native.json이 영어 사전(en*.js)과 다릅니다 - node tools/i18n/export_native.js . 로 다시 만드세요\n');
        process.exit(1);
    }
} else {
    fs.writeFileSync(OUT, body, 'utf8');
    process.stdout.write(`ok ${Object.keys(en.text).length} text, ${en.patterns.length} patterns, ${en.parts.length} parts\n`);
}
