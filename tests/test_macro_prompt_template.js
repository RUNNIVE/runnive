// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..');
const template = require('../frontend/macro_prompt_template.js');
const html = fs.readFileSync(path.join(root, 'frontend', 'index.html'), 'utf8');
const main = fs.readFileSync(path.join(root, 'frontend', 'main.js'), 'utf8');

assert(template.startsWith('# RUNNIVE 매크로 제작 요청서'));
for (let section = 1; section <= 12; section += 1) {
    assert(template.includes(`## ${section}.`), `missing section ${section}`);
}
assert((template.match(/{{/g) || []).length >= 35);
assert(template.includes('SCRIPT_FORMAT.md'));
assert(template.includes('expected_fingerprint'));
assert(template.includes('preview=true'));
assert(template.includes('내가 녹화하지 않은 좌표를 추측하거나 새로 만들어서는 안 된다'));
assert(!template.includes('Element League'));
assert(!template.includes('샌드박스_'));

const templateScriptIndex = html.indexOf('/static/macro_prompt_template.js');
const mainScriptIndex = html.indexOf('/static/main.js');
assert(templateScriptIndex >= 0 && templateScriptIndex < mainScriptIndex);
assert(html.includes('id="script-copy-prompt-btn"'));
assert(html.includes('api.copyMacroPromptTemplate()'));
assert(main.includes('async copyMacroPromptTemplate()'));
assert(main.includes('window.ORNEL_MACRO_PROMPT_TEMPLATE'));

console.log('macro prompt template tests passed');
