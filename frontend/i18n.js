// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 화면 번역(2026-11-24, 첫 출시 한국어·영어). 서버가 <html data-lang="en">을 넣어 보낸다(server.serve_frontend).
//
// 코드의 한국어 글을 하나하나 고치지 않고, **화면에 나타나는 순간** 사전(frontend/i18n/<언어>.js)에서 바꾼다:
//   - 처음 화면(index.html)의 글, 자바스크립트가 만든 글, 엔진·서버가 보낸 글(실패 요약·리허설 기록·상태 줄)을 모두 같은 길로.
//   - 사전에 없는 글은 한국어 그대로 둔다 - 번역이 덜 끝나도 앱은 깨지지 않는다. 남은 한국어는 tools/usability/hangul_check.js가 센다.
// 사전 모양: { text: {"한국어": "English"}, html: {"<b>굵은</b> 섞인 한국어 문단": "English <b>…</b>"},
//             patterns: [["^오늘 (\\d+)번 물음$", "Asked $1 times today"], …] }
// parts는 엔진이 만든 줄처럼 **고정 글 + 사용자가 지은 이름**이 섞인 글에 쓴다: [정규식, 바꿀 글]을 차례로 모두 바꾸고
// 이름은 그대로 둔다(예: "📋 텍스트 붙여넣기: \"…\" — 인사 쓰기" → "📋 Paste text: \"…\" — 인사 쓰기").
// text는 글 조각(앞뒤 빈칸·줄바꿈을 한 칸으로 줄인 뒤), html은 굵은 글씨 등이 섞인 문단 통째(어순이 달라 조각으로는 못 옮긴다).
// blocks(2026-12-07)는 html과 같은 일을 하되 키가 문단의 **글자만**(textContent)이다 - 아이콘·속성 모양이 바뀌어도 맞는다.
// 문단을 통째로 갈아 끼우므로 안에 id가 있거나 입력칸·단추 같은 것이 든 문단에는 쓰지 않는다(SAFE_INLINE) -
// 그런 것을 새로 만들면 main.js가 붙여 둔 동작이 떨어진다. 그런 문단은 글 조각(text)으로 옮긴다.
(function () {
    'use strict';
    const HANGUL = /[가-힣]/;
    const ATTRS = ['title', 'placeholder', 'aria-label', 'data-desc'];
    const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'CODE', 'PRE']);
    const TEXT_BLOCKS = new Set(['DIV', 'P', 'LI', 'SPAN', 'LABEL', 'TD', 'TH', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6',
        'BUTTON', 'SUMMARY', 'A', 'B', 'SMALL', 'DT', 'DD']);
    const SAFE_INLINE = new Set(['B', 'STRONG', 'EM', 'I', 'U', 'SMALL', 'BR', 'SPAN', 'KBD', 'MARK', 'SUP', 'SUB', 'CODE', 'A']);

    function hangulLeft(text) {
        return (text.match(/[가-힣]/g) || []).length;
    }

    function norm(text) {
        return String(text).replace(/\s+/g, ' ').trim();
    }

    function escapeHtml(text) {
        return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    // 굵은 글씨·아이콘·링크 같은 글 꾸밈만 들었는가(id 없음) - 통째로 갈아 끼워도 잃는 것이 없는 문단.
    function onlyInline(el) {
        for (const child of el.children) {
            if (!SAFE_INLINE.has(child.tagName) || child.id || !onlyInline(child)) return false;
        }
        return true;
    }

    function makeTranslator(dict) {
        const text = (dict && dict.text) || {};
        const html = (dict && dict.html) || {};
        const blocks = (dict && dict.blocks) || {};
        const patterns = ((dict && dict.patterns) || []).map(([source, to]) => [new RegExp(source), to]);
        const parts = ((dict && dict.parts) || []).map(([source, to]) => [new RegExp(source, 'g'), to]);
        const blockPatterns = ((dict && dict.blockPatterns) || []).map(([source, to]) => [new RegExp(source), to]);
        const hasHtml = Object.keys(html).length > 0 || Object.keys(blocks).length > 0 || blockPatterns.length > 0;

        // 패턴이 잡은 글($1…)도 사전에 있으면 옮긴다 - "‘사이클 1’ 뒤에 3초 기다립니다"의 '사이클 1'처럼
        // 화면 코드가 끼워 넣은 한국어. 사전에 없는 글(사용자가 지은 이름)은 그대로 둔다.
        // 잡은 글 앞뒤의 빈칸·줄바꿈은 살린다 - ' 내일 같은 시각에 다시 기다립니다.'가 앞 문장에 붙지 않게.
        // '$!1'은 잡은 글을 옮기지 않고 그대로 둔다 - 변수 이름처럼 매크로에 그대로 적어야 하는 이름(${횟수}).
        function fill(to, groups) {
            return to.replace(/\$(!?)(\d)/g, (_, raw, i) => {
                const value = groups[Number(i)] || '';
                if (raw) return value;
                const inner = HANGUL.test(value) ? translateText(value) : null;
                if (inner === null) return value;
                return value.match(/^\s*/)[0] + inner + value.match(/\s*$/)[0];
            });
        }

        function translateLine(raw, noParts) {
            const key = norm(raw);
            if (!key || !HANGUL.test(key)) return null;
            if (Object.prototype.hasOwnProperty.call(text, key)) return text[key];
            // 여러 줄 글(엔진의 실패 알림 등)은 줄바꿈을 살린 모양으로도 맞춰 본다 - 틀에 줄바꿈이 든 것은 이쪽으로만 맞는다.
            const lines = String(raw).trim();
            // 여러 틀이 맞으면 한국어가 가장 덜 남는 것을 쓴다(같으면 먼저 적힌 것). '조건 (…)' 같은 넓은 틀이 먼저 적혀 있으면
            // '조건 이름이 중복되었습니다: …'가 'Condition 이름이 중복되었습니다'로 반만 옮겨졌다(2026-12-31). native_text.py와 짝.
            let best = null, bestLeft = Infinity;
            for (const [re, to] of patterns) {
                const m = key.match(re) || (lines !== key ? lines.match(re) : null);
                if (!m) continue;
                const out = fill(to, m), left = hangulLeft(out);
                if (left < bestLeft) { best = out; bestLeft = left; }
                if (!left) break;
            }
            if (best !== null) return best;
            // 엔진 글은 앞에 그림 글자가 붙거나('⚠️ …') 뒤에 ': 오류 내용'이 붙어 온다 - 사전에는 그 둘이 없는 모양으로 있다.
            const lead = key.match(/^[^\p{L}\p{N}'‘"“(\[·]+(?=\S)/u);
            if (lead && lead[0].length < key.length) {
                const inner = translateLine(key.slice(lead[0].length), true);
                if (inner !== null && !HANGUL.test(inner)) return lead[0] + inner;
            }
            // 뒤에 <code> 같은 칸이 이어지는 글 조각은 ' ·'·' —'·':'로 끝난다 - 그 표시를 떼고 찾는다.
            const trail = key.match(/^(.+?)(\s*[·—:–-])$/);
            if (trail) {
                const inner = translateLine(trail[1], true);
                if (inner !== null && !HANGUL.test(inner)) return inner + trail[2];
            }
            const colon = key.indexOf(': ');
            if (colon > 0) {
                const head = translateLine(key.slice(0, colon), true);
                if (head !== null && !HANGUL.test(head)) {
                    const rest = key.slice(colon + 2);
                    const tail = HANGUL.test(rest) ? translateLine(rest) : null;
                    return head + ': ' + (tail === null ? rest : tail);
                }
            }
            if (noParts) return null;
            let out = key;
            for (const [re, to] of parts) out = out.replace(re, to);
            // '1회 실행 · 대기 없음'처럼 ' · '로 이은 이름표는 하나씩 옮겨 본다 - 이어 붙인 줄은 사전에 없다.
            // 조각 바꾸기와 둘 중 한국어가 덜 남는 쪽을 쓴다.
            if (key.includes(' · ')) {
                let changed = false;
                const joined = key.split(' · ').map((seg, i) => {
                    // 뒤 조각은 사전에 '· 최대 {0}초'처럼 점과 함께 적혀 있기도 하다
                    let one = translateLine(seg);
                    if (i > 0 && (one === null || HANGUL.test(one))) {
                        const dotted = translateLine('· ' + seg);
                        if (dotted !== null && !HANGUL.test(dotted)) one = dotted.replace(/^·\s*/, '');
                    }
                    if (one === null) return seg;
                    changed = true;
                    return one;
                }).join(' · ');
                if (changed && hangulLeft(joined) <= hangulLeft(out)) return joined;
            }
            return out === key ? null : out;
        }

        // 여러 줄 글(알림 창 등)은 통째로 먼저 찾고(조각 바꾸기는 빼고), 없으면 줄마다 옮긴다 - 줄바꿈은 그대로 남는다.
        function translateText(raw) {
            const multi = /\n/.test(String(raw).trim());
            const whole = translateLine(raw, multi);
            if (whole !== null || !multi) return whole;
            let changed = false;
            const out = String(raw).split('\n').map(line => {
                const one = translateLine(line);
                if (one === null) return line;
                changed = true;
                return one;
            });
            return changed ? out.join('\n').trim() : null;
        }

        function translateHtml(el) {
            const key = norm(el.innerHTML);
            return Object.prototype.hasOwnProperty.call(html, key) ? html[key] : null;
        }

        function translateBlock(el) {
            const key = norm(el.textContent);
            if (Object.prototype.hasOwnProperty.call(blocks, key)) return blocks[key];
            // 이름이 끼는 문단: [정규식(글자만), 영어 HTML]. $1…은 잡은 글을 HTML로 안전하게 바꿔 넣는다.
            for (const [re, to] of blockPatterns) {
                const m = key.match(re);
                if (m) return to.replace(/\$(\d)/g, (_, i) => {
                    const value = m[Number(i)] || '';
                    const inner = HANGUL.test(value) ? translateLine(value) : null;
                    return escapeHtml(inner === null ? value : inner);
                });
            }
            return null;
        }

        // 글 크기의 칸 하나를 통째로 옮겨 봤으면 true. 큰 틀(DIV)은 꾸밈만 든 칸일 때만 본다 -
        // 큰 틀마다 innerHTML을 만들면 긴 화면에서 느려진다.
        function translateWhole(root) {
            if (!hasHtml || !root.children || !root.children.length || !TEXT_BLOCKS.has(root.tagName)) return false;
            const inline = onlyInline(root);
            if (!inline && root.tagName === 'DIV') return false;
            if (root.innerHTML.length >= 4000 || !HANGUL.test(root.textContent)) return false;
            let whole = translateHtml(root);
            if (whole === null && inline) whole = translateBlock(root);
            if (whole === null) return false;
            root.innerHTML = whole;
            return true;
        }

        // 글 조각의 앞뒤 빈칸은 살린다 - "<b>3</b> 개"처럼 붙어 있는 자리의 간격이 무너지지 않게.
        function translateTextNode(node) {
            const value = node.nodeValue;
            if (!value || !HANGUL.test(value)) return;
            const out = translateText(value);
            if (out === null) return;
            // 한국어는 '<b>F8</b>을'처럼 굵은 글씨 뒤에 조사를 붙여 쓰지만 영어 낱말은 띄어 쓴다.
            const before = node.previousSibling;
            const joined = before && SAFE_INLINE.has(before.tagName) && /[\p{L}\p{N})%]$/u.test(before.textContent)
                && /^[A-Za-z0-9(]/.test(out);
            const lead = value.match(/^\s*/)[0] || joined ? ' ' : '';
            const tail = value.match(/\s*$/)[0] ? ' ' : '';
            node.nodeValue = lead + out + tail;
        }

        function translateAttrs(el) {
            for (const name of ATTRS) {
                const value = el.getAttribute && el.getAttribute(name);
                if (value && HANGUL.test(value)) {
                    const out = translateText(value);
                    if (out !== null) el.setAttribute(name, out);
                }
            }
        }

        function translateTree(root) {
            if (!root) return;
            if (root.nodeType === 3) { translateTextNode(root); return; }
            if (root.nodeType !== 1 || root.isContentEditable) return;
            // 글 상자·코드 칸은 안의 글(사용자가 쓴 것)은 두고 안내 글(placeholder·title)만 옮긴다.
            // data-i18n이 붙은 코드 칸은 설명 글이라 옮긴다(예: '매크로 .json 파일 안').
            const plainCode = root.tagName === 'CODE' && root.dataset && root.dataset.i18n !== undefined;
            if (SKIP_TAGS.has(root.tagName) && !plainCode) { if (!(root.dataset && root.dataset.noI18n !== undefined)) translateAttrs(root); return; }
            if (root.dataset && root.dataset.noI18n !== undefined) return;     // data-no-i18n: 사용자가 만든 이름 등
            translateAttrs(root);
            if (translateWhole(root)) return;
            for (const child of Array.from(root.childNodes)) translateTree(child);
        }

        // 화면 코드가 문단 안을 새로 채웠을 때(innerHTML) - 새로 들어온 조각보다 그 문단 통째가 먼저다.
        function translateChanged(target) {
            if (!target || target.nodeType !== 1 || SKIP_TAGS.has(target.tagName) || target.isContentEditable) return false;
            if (target.closest && target.closest('[data-no-i18n]')) return false;
            return translateWhole(target);
        }

        return { translateText, translateTree, translateTextNode, translateAttrs, translateChanged };
    }

    const lang = (typeof document !== 'undefined' && document.documentElement.dataset.lang) || 'ko';
    const dict = (typeof window !== 'undefined' && window.ORNEL_I18N && window.ORNEL_I18N[lang]) || null;
    const tr = makeTranslator(dict);
    // 자바스크립트에서 직접 쓸 때(창 제목 등): t('한국어') → 번역이 없으면 그대로.
    const t = raw => (lang === 'ko' || !dict ? raw : (tr.translateText(raw) ?? raw));
    if (typeof window !== 'undefined') {
        window.ornelI18n = { lang, makeTranslator, t };
        window.t = t;
    }
    if (typeof document === 'undefined' || lang === 'ko' || !dict) return;

    const start = () => {
        tr.translateTree(document.body);
        if (document.title && HANGUL.test(document.title)) document.title = t(document.title);
        new MutationObserver(records => {
            for (const r of records) {
                // 사용자가 지은 이름은 처음 그릴 때처럼 나중에 바뀐 글·속성도 옮기지 않는다.
                const el = r.target.nodeType === 1 ? r.target : r.target.parentElement;
                if (el?.closest('[data-no-i18n]')) continue;
                if (r.type === 'characterData') tr.translateTextNode(r.target);
                else if (r.type === 'attributes') tr.translateAttrs(r.target);
                else if (!(r.addedNodes.length && tr.translateChanged(r.target))) r.addedNodes.forEach(node => tr.translateTree(node));
            }
        }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
})();
