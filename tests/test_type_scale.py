# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""글자 크기·굵기는 정해 둔 단계만(2026-12-05, 출시_전_할일 1-2).

- 글자 크기는 `--fs-page/dialog/section/component/body/secondary/caption` 토큰. px로 직접 적지 않는다.
  예외는 글자가 아닌 기호(✕ 단추, 끌기 손잡이, 작은 원 단추 안 기호, 실패 표시)와 머리글의 제품 이름.
  em은 둘레 글에 맞춰 커지고 작아지는 자리(코드·메모 등)라 그대로 둔다.
- 굵기는 400·500·600만. 계층은 크기와 색으로 만든다(CLAUDE.md). 예외는 제품 이름(.topbar-logo 720, 확정 디자인).
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = ('.topbar-logo', '.nav-item .icon', '.settings-close', '.modal-x', '.first-run-close', '.cond-chip-x',
        '.cu-split', '.failure-mark', '.drag-handle')
HEAVY = re.compile(r'font-weight:\s*(bold|bolder|[7-9]00|6[5-9]0|7[0-9]0)\b')
PX = re.compile(r'font-size:\s*[0-9.]+px')


def _read(*parts):
    return open(os.path.join(ROOT, *parts), encoding='utf-8').read()


def _rules(css):
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', css):
        selector = ' '.join(re.sub(r'/\*.*?\*/', ' ', m.group(1), flags=re.S).split())
        yield selector, m.group(2)


def _bad_rules(css):
    bad = []
    for selector, body in _rules(css):
        if any(k in selector for k in KEEP):
            continue
        if PX.search(body) or HEAVY.search(body):
            bad.append(selector[-60:])
    return bad


def test_화면_css에_토큰_밖_글자_크기와_무거운_굵기가_없다():
    css = _read('frontend', 'style.css')
    css = css[:css.index('/* @generated-palette:start')]
    assert _bad_rules(css) == []


def test_따로_뜨는_창의_style도_같은_규칙():
    for name in ('overlay.html', 'approval_toast.html', 'index.html'):
        page = _read('frontend', name)
        blocks = ''.join(re.findall(r'<style[^>]*>(.*?)</style>', page, re.S))
        assert _bad_rules(blocks) == [], name
        inline = re.findall(r'style="([^"]*)"', page) + re.findall(r"style='([^']*)'", page)
        assert [s for s in inline if PX.search(s) or HEAVY.search(s)] == [], name


def test_프로그램이_그리는_글도_같은_규칙():
    for name in ('main.js', 'onelist.js', 'record_review.js', 'flowchart.js', 'app_browser.js', 'overlay.js',
                 'term_tips.js'):
        src = _read('frontend', name)
        assert not PX.search(src), name
        assert not HEAVY.search(src), name


def test_굵은_낱말도_600이고_제품_이름만_예외():
    css = _read('frontend', 'style.css')
    assert 'b, strong { font-weight: 600; }' in css
    logo = next(body for selector, body in _rules(css) if selector == '.topbar-logo')
    assert 'font-weight: 720' in logo
