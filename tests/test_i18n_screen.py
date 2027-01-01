# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 영어 화면(2026-12-07, 출시_전_할일 §1-1): 처음부터 화면에 있는 한국어(index.html, ❓ 도움말 빼고)는 모두 영어 사전에 있다.

frontend/i18n.js는 화면에 나타나는 글을 사전(frontend/i18n/en.js·en_screen.js)에서 바꾼다. 사전에 없는 글은 한국어로
남는다 - 영어 화면에 한국어가 섞이면 "덜 만든 프로그램"으로 읽힌다. 이 시험은 i18n.js와 같은 길로 index.html을 훑어
**옮겨지지 않을 글**을 센다:
  - 글 조각은 text 사전에(이모지가 아이콘으로 바뀐 뒤의 모양도 맞는다),
  - 굵은 글씨·아이콘·링크만 섞인 문단은 그 글자(textContent)가 blocks 사전에 있으면 통째로,
  - title·placeholder·aria-label·data-desc도 text 사전에.
index.html에 한국어를 새로 넣었으면 frontend/i18n/en_screen.js에 영어를 함께 넣는다(용어는 용어표.md의 English 칸).
사람 이름처럼 옮기면 안 되는 글은 data-no-i18n을 붙인다.
"""
import json
import os
import re
import subprocess
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HANGUL = re.compile(r'[가-힣]')
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿⬀-⯿⌀-⏿️‍]')
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
SKIP = {'script', 'style', 'textarea', 'code', 'pre'}
TEXT_BLOCKS = {'div', 'p', 'li', 'span', 'label', 'td', 'th', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'button', 'summary',
               'a', 'b', 'small', 'dt', 'dd'}
SAFE_INLINE = {'b', 'strong', 'em', 'i', 'u', 'small', 'br', 'span', 'kbd', 'mark', 'sup', 'sub', 'code', 'a'}
ATTRS = ('title', 'placeholder', 'aria-label', 'data-desc')
DICTS = [os.path.join(ROOT, 'frontend', 'i18n', name) for name in ('en.js', 'en_screen.js', 'en_code.js', 'en_engine.js')]


def norm(text):
    return re.sub(r'\s+', ' ', text).strip()


class _Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []


class _Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = _Node('#root', [], None)

    def handle_starttag(self, tag, attrs):
        node = _Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(_Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        node = self.cur
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.cur = node.parent

    def handle_data(self, data):
        self.cur.children.append(data)

    def handle_comment(self, data):
        self.cur.children.append(None)


def _text_of(node):
    if node is None:
        return ''
    if isinstance(node, str):
        return node
    return ''.join(_text_of(c) for c in node.children)


def _only_inline(node):
    return all(not isinstance(c, _Node) or (c.tag in SAFE_INLINE and 'id' not in c.attrs and _only_inline(c))
               for c in node.children)


def _dictionary():
    code = ("global.window = {}; for (const f of process.argv.slice(1)) require(f);"
            "const d = window.ORNEL_I18N.en; console.log(JSON.stringify({text: Object.keys(d.text), blocks: Object.keys(d.blocks || {})}));")
    out = subprocess.run(['node', '-e', code, *DICTS],
                         capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL)
    data = json.loads(out.stdout)
    return set(data['text']), set(data['blocks'])


def _untranslated():
    text, blocks = _dictionary()

    def known(raw, table):
        key = norm(raw)
        return not HANGUL.search(key) or key in table or norm(EMOJI.sub('', key)) in table

    missing = []

    def walk(node):
        if node is None:
            return
        if isinstance(node, str):
            if not known(node, text):
                missing.append(norm(node))
            return
        if 'data-no-i18n' in node.attrs or node.attrs.get('id') == 'help-tab':
            return
        for name in ATTRS:
            if node.attrs.get(name) and not known(node.attrs[name], text):
                missing.append(f'[{name}] {norm(node.attrs[name])}')
        if node.tag in SKIP and not (node.tag == 'code' and 'data-i18n' in node.attrs):
            return                # 글 상자·코드 칸: 안의 글은 두고 안내 글만 옮긴다(data-i18n 붙은 설명 코드 칸은 옮긴다)
        has_el = any(isinstance(c, _Node) for c in node.children)
        if node.tag in TEXT_BLOCKS and has_el and _only_inline(node) and known(_text_of(node), blocks):
            return
        for child in node.children:
            walk(child)

    parser = _Parser()
    with open(os.path.join(ROOT, 'frontend', 'index.html'), encoding='utf-8') as handle:
        parser.feed(handle.read())
    walk(parser.root)
    return missing


def test_처음부터_화면에_있는_한국어는_모두_영어_사전에_있다():
    missing = _untranslated()
    assert not missing, (f'영어 사전(frontend/i18n/en_screen.js)에 없는 화면 글 {len(missing)}곳 - 영어를 추가하거나, '
                         f'이동하면 안 되는 글이면 data-no-i18n을 붙이세요:\n' + '\n'.join(missing[:30]))


def test_사전은_en_js_다음_en_screen_js_다음_번역기_순서로_읽는다():
    with open(os.path.join(ROOT, 'frontend', 'index.html'), encoding='utf-8') as handle:
        html = handle.read()
    at = [html.index(f'/static/{name}?v=') for name in ('i18n/en.js', 'i18n/en_screen.js', 'i18n/en_code.js', 'i18n/en_engine.js', 'i18n.js', 'main.js')]
    assert at == sorted(at)


def test_영어_값에는_한국어가_없다():
    """영어 값에 한국어가 남는 것은 화면에 그대로 써야 하는 이름뿐이다: 창 제목 '메모장'(영어·한국어 Windows 둘 다),
    매크로 안에 그대로 적는 변수 이름(${항목}·${비밀:…}·반복횟수·${받은 파일}), 두 언어로 적어 둔 '화면 언어 / Language',
    스크립트 명령 이름('좌클릭'), 사용 기록 요약이 세는 이름 머리('연습')."""
    code = ("global.window = {}; for (const f of process.argv.slice(1)) require(f);"
            "const d = window.ORNEL_I18N.en; const two = l => (l || []).map(p => p[1]);"
            "console.log(JSON.stringify([...Object.values(d.text), ...Object.values(d.blocks || {}),"
            " ...two(d.patterns), ...two(d.parts), ...two(d.blockPatterns)]));")
    out = subprocess.run(['node', '-e', code, *DICTS],
                         capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL)
    left = [v for v in json.loads(out.stdout) if HANGUL.search(re.sub(r'항목|비밀|메모장|반복횟수|화면 언어|받은 파일|연습|좌클릭', '', v))]
    assert not left, left[:10]
