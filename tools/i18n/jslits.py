# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 화면 코드(frontend/*.js)의 문자열을 뽑는다 - 영어 사전이 빠뜨린 글을 찾을 때 쓴다(2026-12-07).

자바스크립트 파서 없이 따옴표·백틱·주석·정규식만 구분해 읽는다. 템플릿의 ${…}는 {0},{1}…로 바꾸고,
${…} 안의 문자열도 따로 뽑는다(inner). pre/post는 앞뒤 글 - '+'로 이어 붙인 조각인지 볼 때 쓴다.
python tools/i18n/jslits.py <file.js> → JSON [{line, kind, text, exprs, pre, post}] (한국어가 든 것만)
tests/test_i18n_code.py가 이 결과를 tools/i18n/code_coverage.js에 넘겨 사전에 없는 글을 센다.
"""
import json
import re
import sys

REGEX_PREV = set('(,=:[!&|?{};+-*%<>~^')
KW_BEFORE_REGEX = {'return', 'typeof', 'case', 'do', 'else', 'in', 'of', 'new', 'delete', 'void', 'throw', 'yield', 'await'}


def scan(src):
    out = []
    i, n = 0, len(src)
    line = 1

    def prev_sig(pos):
        j = pos - 1
        while j >= 0 and src[j] in ' \t\r\n':
            j -= 1
        if j < 0:
            return '', ''
        m = re.search(r'([A-Za-z_$][\w$]*)$', src[max(0, j - 20):j + 1])
        return src[j], (m.group(1) if m else '')

    def read_string(pos, q):
        j = pos + 1
        buf = []
        while j < n:
            c = src[j]
            if c == '\\':
                nxt = src[j + 1]
                buf.append({'n': '\n', 't': '\t', 'r': '', "'": "'", '"': '"', '`': '`', '\\': '\\'}.get(nxt, '\\' + nxt)
                           if nxt != '\n' else '')
                j += 2
                continue
            if c == q:
                return ''.join(buf), j + 1
            buf.append(c)
            j += 1
        return ''.join(buf), j

    def read_template(pos):
        # returns (text with {k}, exprs list, end)
        j = pos + 1
        buf, exprs = [], []
        while j < n:
            c = src[j]
            if c == '\\':
                nxt = src[j + 1]
                buf.append({'n': '\n', 't': '\t', '`': '`', '\\': '\\', '$': '$'}.get(nxt, '\\' + nxt))
                j += 2
                continue
            if c == '`':
                return ''.join(buf), exprs, j + 1
            if c == '$' and src[j + 1] == '{':
                k, e0 = j + 2, j + 2
                depth = 1
                while k < n and depth:
                    ch = src[k]
                    if ch == '/' and src[k + 1] not in '/*':
                        pc, word = prev_sig(k)
                        if pc in REGEX_PREV or word in KW_BEFORE_REGEX:
                            q, cls = k + 1, False
                            while q < n:
                                c2 = src[q]
                                if c2 == '\\':
                                    q += 2
                                    continue
                                if c2 == '[':
                                    cls = True
                                elif c2 == ']':
                                    cls = False
                                elif c2 == '/' and not cls:
                                    break
                                elif c2 == '\n':
                                    break
                                q += 1
                            k = q + 1
                            continue
                    if ch in '\'"':
                        sv, k2 = read_string(k, ch)
                        inner.append((sv, [], src.count('\n', 0, k), 'str', k, k2))
                        k = k2
                        continue
                    if ch == '`':
                        t, ex, k2 = read_template(k)
                        inner.append((t, ex, src.count('\n', 0, k), 'tpl', k, k2))
                        k = k2
                        continue
                    if ch == '{':
                        depth += 1
                    elif ch == '}':
                        depth -= 1
                    k += 1
                buf.append('{%d}' % len(exprs))
                exprs.append(src[e0:k - 1])
                j = k
                continue
            buf.append(c)
            j += 1
        return ''.join(buf), exprs, j

    inner = []
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            i = src.find('\n', i)
            if i < 0:
                break
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            i = src.find('*/', i + 2) + 2
            continue
        if c == '/':
            pc, word = prev_sig(i)
            if pc == '' or pc in REGEX_PREV or word in KW_BEFORE_REGEX:
                j = i + 1
                cls = False
                while j < n:
                    ch = src[j]
                    if ch == '\\':
                        j += 2
                        continue
                    if ch == '[':
                        cls = True
                    elif ch == ']':
                        cls = False
                    elif ch == '/' and not cls:
                        break
                    elif ch == '\n':
                        break
                    j += 1
                i = j + 1
                continue
        if c in '\'"':
            ln = src.count('\n', 0, i) + 1
            s, j = read_string(i, c)
            out.append({'line': ln, 'kind': 'str', 'text': s, 'exprs': [], 'pre': src[max(0,i-60):i], 'post': src[j:j+40]})
            i = j
            continue
        if c == '`':
            ln = src.count('\n', 0, i) + 1
            inner.clear()
            t, ex, j = read_template(i)
            out.append({'line': ln, 'kind': 'tpl', 'text': t, 'exprs': ex, 'pre': src[max(0,i-60):i], 'post': src[j:j+40]})
            for it, iex, iln, kd, a, b in inner:
                out.append({'line': iln + 1, 'kind': kd, 'text': it, 'exprs': iex, 'inner': True, 'pre': src[max(0,a-60):a], 'post': src[b:b+40]})
            i = j
            continue
        i += 1
    return out


if __name__ == '__main__':
    src = open(sys.argv[1], encoding='utf-8').read()
    lits = [x for x in scan(src) if re.search('[가-힣]', x['text'])]
    sys.stdout.reconfigure(encoding='utf-8')
    json.dump(lits, sys.stdout, ensure_ascii=False, indent=0)
