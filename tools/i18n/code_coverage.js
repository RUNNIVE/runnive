// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 화면 코드의 한국어 문자열 중 영어 사전으로 옮겨지지 않는 것을 센다(2026-12-07, 출시_전_할일 §1-1).
// node tools/i18n/code_coverage.js <저장소> <lits.json>  - lits.json은 {"main": [jslits.py 결과], …}.
// 나오는 것: [{where, type, key}] - type은 text(통째 글)·pattern(이름·숫자가 끼는 글)·part(+로 잇는 조각)·block(굵은 글씨가 섞인 칸).
// 비교(===)·키(obj['…'])·console 글은 화면 글이 아니라 뺀다. tests/test_i18n_code.py가 부른다.
const fs = require('fs');
const path = require('path');
const R = process.argv[2];
const LITS = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const files = Object.keys(LITS);
global.window = {};
require(path.join(R, 'frontend/i18n/en.js'));
require(path.join(R, 'frontend/i18n/en_screen.js'));
for (const extra of ['en_code.js', 'en_engine.js']) {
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
const blockPatterns = (dict.blockPatterns || []).map(([s]) => new RegExp(s));
const SUBS = ['3', 'Name', '3.5', '12:30', 'A'];
const INLINE = /^(b|strong|em|i|u|small|br|span|kbd|mark|sup|sub|code|a)$/i;
const ok = o => o !== null && o !== undefined && !HANGUL.test(String(o).replace(/항목|비밀|메모장|반복횟수/g, ''));

function covered(piece) {
    const k = norm(piece);
    if (!HANGUL.test(k)) return true;
    for (const v of [k, norm(k.replace(EMOJI, ''))]) {
        if (Object.prototype.hasOwnProperty.call(blocks, v)) return true;
        const subs = /\{\d+\}/.test(v) ? SUBS.map(s => v.replace(/\{\d+\}/g, s)) : [v];
        for (const t of subs) {
            if (ok(tr.translateText(t))) return true;
            if (blockPatterns.some(re => re.test(t))) return true;
        }
    }
    return false;
}

function skipReason(lit) {
    const pre = lit.pre.replace(/\s+$/, ''), post = lit.post.replace(/^\s+/, '');
    if (/console\.\w+\($/.test(pre)) return 'console';
    if (/(===|!==|==|!=)$/.test(pre) || /^(===|!==|==|!=)/.test(post)) return 'compare';
    if (/[^\s,(=]\[$/.test(pre) && /^\]/.test(post)) return 'key';
    if (/\.(includes|startsWith|endsWith|indexOf|test|match|split|search|has|get|delete)\($/.test(pre)) return 'lookup';
    if (/new RegExp\($/.test(pre)) return 'regex';
    if (/\bcase$/.test(pre)) return 'case';
    if (/^:/.test(post) && /[{,]$/.test(pre)) return 'objkey';
    return null;
}

function isFragment(lit) {
    const pre = lit.pre.replace(/\s+$/, ''), post = lit.post.replace(/^\s+/, '');
    return /(\+|\+=)$/.test(pre) || /^\+/.test(post);
}

// HTML 템플릿을 나무로 읽어 i18n.js가 보는 단위로 나눈다:
// 글자와 인라인 태그가 섞인 칸 → block(키는 글자만), 아니면 글 조각마다 text/pattern.
const VOID = /^(br|img|input|hr|meta|link|wbr|source|col|area)$/i;
function parseHtml(text) {
    const root = { tag: '#root', children: [], attrs: '' };
    const stack = [root];
    const re = /<(\/?)([a-zA-Z][a-zA-Z0-9]*)([^>]*)>/g;
    let last = 0, m;
    while ((m = re.exec(text))) {
        if (m.index > last) stack[stack.length - 1].children.push(text.slice(last, m.index));
        last = re.lastIndex;
        if (m[1]) {
            for (let i = stack.length - 1; i > 0; i--) if (stack[i].tag === m[2].toLowerCase()) { stack.length = i; break; }
        } else {
            const el = { tag: m[2].toLowerCase(), attrs: m[3], children: [] };
            stack[stack.length - 1].children.push(el);
            if (!VOID.test(m[2]) && !/\/$/.test(m[3])) stack.push(el);
        }
    }
    if (last < text.length) stack[stack.length - 1].children.push(text.slice(last));
    return root;
}
const textOf = n => typeof n === 'string' ? n : n.children.map(textOf).join('');
const htmlOf = n => typeof n === 'string' ? n : `<${n.tag}${n.attrs}>` + n.children.map(htmlOf).join('') + (VOID.test(n.tag) ? '' : `</${n.tag}>`);
const onlyInline = n => n.children.every(c => typeof c === 'string' || (INLINE.test(c.tag) && !/\sid=/.test(c.attrs) && onlyInline(c)));
function units(node, out) {
    const els = node.children.filter(c => typeof c !== 'string');
    const direct = node.children.filter(c => typeof c === 'string').join('');
    if (els.length && onlyInline(node) && HANGUL.test(direct)) {
        out.push({ block: true, key: norm(textOf(node)), html: norm(node.children.map(htmlOf).join('')) });
        return out;
    }
    for (const c of node.children) {
        if (typeof c === 'string') { if (HANGUL.test(c)) out.push({ block: false, key: c }); }
        else units(c, out);
    }
    return out;
}

const todo = [], skip = [];
const seen = new Map();
function add(entry) {
    const k = entry.type + '\u0001' + entry.key;
    if (seen.has(k)) { seen.get(k).where.push(entry.where[0]); return; }
    seen.set(k, entry);
    todo.push(entry);
}

for (const f of files) {
    const lits = LITS[f];
    for (const lit of lits) {
        const where = `${f}:${lit.line}`;
        const why = skipReason(lit);
        if (why) { skip.push({ where, why, text: norm(lit.text).slice(0, 100), pre: lit.pre.slice(-40) }); continue; }
        const text = lit.text;
        const ctx = (lit.pre.slice(-50) + ' ⟦…⟧ ' + lit.post.slice(0, 30)).replace(/\s+/g, ' ');
        const attrs = [];
        text.replace(/(?:title|placeholder|aria-label|data-desc|data-tip-extra)="([^"]*)"/g, (_, v) => { attrs.push(v); return ''; });
        for (const a of attrs) if (HANGUL.test(a) && !covered(a)) add({ type: /\{\d+\}/.test(a) ? 'pattern' : 'text', key: norm(a), where: [where], ctx: '[attr]' });
        if (!/<[a-zA-Z/][^>]*>/.test(text)) {
            const frag = isFragment(lit) || /^[\s·,(]/.test(text) || /\s$/.test(text);
            const lines = text.split('\n');
            lines.forEach((line, li) => {
                if (!HANGUL.test(line) || covered(line)) return;
                // 여러 줄 글의 가운데 줄은 통째 줄이다. 이어 붙는 쪽(첫 줄 앞, 끝 줄 뒤)만 조각이다.
                const edgeFrag = frag && (lines.length === 1
                    || (li === 0 && /(\+|\+=)\s*$/.test(lit.pre))
                    || (li === lines.length - 1 && /^\s*\+/.test(lit.post)));
                const type = edgeFrag ? 'part' : (/\{\d+\}/.test(line) ? 'pattern' : 'text');
                add({ type, key: type === 'part' ? line.replace(/^\s+/, ' ').replace(/\s+$/, ' ') : norm(line), where: [where], ctx });
            });
            continue;
        }
        for (const u of units(parseHtml(text), [])) {
            if (u.block) { if (!covered(u.key)) add({ type: 'block', key: u.key, html: u.html, where: [where], ctx: '' }); continue; }
            for (const line of u.key.split('\n')) {
                const plain = norm(line);
                if (!plain || !HANGUL.test(plain) || covered(plain)) continue;
                add({ type: /\{\d+\}/.test(plain) ? 'pattern' : 'text', key: plain, where: [where], ctx: '[html]' });
            }
        }
    }
}
process.stdout.write(JSON.stringify(todo.map(e => ({ where: e.where[0], type: e.type, key: e.key }))));
