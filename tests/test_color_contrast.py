# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌙 색 이름끼리의 글자 대비(2026-11-23 실측 뒤). 밝은·어두운 화면 모두 글자용 색은 바탕 위에서, 흰 글자는 단추 바탕 위에서 4.5:1 이상.

실제 화면의 모든 탭·창은 tools/usability/contrast_audit.js로 쟀다(두 화면 모두 4.5:1 아래 0곳). 여기서는 그 결과를 만든 색 이름의
값이 다시 옅어지지 않게 지킨다. 어두운 값은 tools/theme_palette.py DARK_TOKENS(그 도구가 style.css 맨 아래에 적는다)."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = open(os.path.join(ROOT, "frontend", "style.css"), encoding="utf-8").read()


def _tokens(block_start):
    i = CSS.index(block_start)
    body = re.sub(r"/\*.*?\*/", "", CSS[i:CSS.index("\n}", i)], flags=re.S)
    return dict(re.findall(r"(--[\w-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;", body))


LIGHT = _tokens(":root {")
DARK = dict(LIGHT, **_tokens(':root[data-theme="dark"] {'))


def _lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _ratio(a, b):
    x, y = _lum(a), _lum(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


TEXT = ("--text-primary", "--text-secondary", "--text-tertiary", "--accent-blue", "--accent-green", "--accent-red",
        "--accent-orange", "--st-idle", "--st-active", "--st-error", "--st-success")
BACKGROUNDS = ("--bg-color", "--panel-bg", "--bg-secondary", "--bg-hover")
FILLS = ("--fill-blue", "--fill-blue-hover", "--fill-red", "--fill-red-hover")
# 주 단추(2026-11-29 확정 디자인): 밝게 검정 바탕 + 흰 글자, 어둡게 흰 바탕 + 짙은 글자
PRIMARY = (("--fill-primary", "--on-fill-primary"), ("--fill-primary-hover", "--on-fill-primary"))


def test_글자색은_바탕_위에서_읽힌다():
    for name, theme in (("밝은", LIGHT), ("어두운", DARK)):
        low = [(t, b, round(_ratio(theme[t], theme[b]), 2)) for t in TEXT for b in BACKGROUNDS
               if _ratio(theme[t], theme[b]) < 4.5]
        assert not low, f"{name} 화면에서 4.5:1 아래: {low}"


def test_흰_글자는_단추_바탕_위에서_읽힌다():
    for name, theme in (("밝은", LIGHT), ("어두운", DARK)):
        for fill in FILLS:
            assert _ratio("#FFFFFF", theme[fill]) >= 4.5, (name, fill, theme[fill])


def test_흰_글자를_얹는_단추는_글자용_색이_아니라_바탕용_색을_쓴다():
    body = CSS[:CSS.index("/* @generated-palette:start")]
    for selector in (".btn-primary {", ".btn-active-capture {"):
        rule = body[body.index(selector):body.index("}", body.index(selector))]
        assert "var(--fill-" in rule and "background: var(--accent-" not in rule, selector


def test_주_단추_글자는_밝게_어둡게_모두_읽힌다():
    for name, theme in (("밝은", LIGHT), ("어두운", DARK)):
        for fill, ink in PRIMARY:
            assert _ratio(theme[ink], theme[fill]) >= 4.5, (name, fill, theme[fill], theme[ink])


def test_위험_단추는_바탕_없이_빨간_글자와_테두리():
    # 확정 디자인: 되돌릴 수 없는 마지막 단추만 빨강 - 바탕을 깔지 않고 오류 색 글자·테두리(어느 바탕에서나 4.5:1)
    body = CSS[:CSS.index("/* @generated-palette:start")]
    rule = body[body.index(".btn-danger {"):body.index("}", body.index(".btn-danger {"))]
    assert "background: transparent" in rule and "color: var(--st-error)" in rule, rule
    for name, theme in (("밝은", LIGHT), ("어두운", DARK)):
        for bg in BACKGROUNDS:
            assert _ratio(theme["--st-error"], theme[bg]) >= 4.5, (name, bg)


STATES = ("idle", "active", "running", "paused", "recording", "error", "success")


def test_상태_이름표는_제_바탕과_판_위에서_모두_읽힌다():
    """상태 색(--st-*)은 글자로 쓴다 - 제 옅은 바탕(--st-*-bg)과 판·바탕·올렸을 때 바탕 위에서 밝게·어둡게 모두 4.5:1
    (출시_전_할일 1-2 '상태 색이 어두운 바탕에서도 글자와 구분되는지', 2026-12-05)."""
    for name, theme in (("밝은", LIGHT), ("어두운", DARK)):
        low = []
        for state in STATES:
            fg = theme[f"--st-{state}"]
            for bg in (f"--st-{state}-bg",) + BACKGROUNDS:
                if _ratio(fg, theme[bg]) < 4.5:
                    low.append((state, bg, round(_ratio(fg, theme[bg]), 2)))
        assert not low, f"{name} 화면에서 4.5:1 아래: {low}"
