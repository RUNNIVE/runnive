# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""용어표(용어표.md, 2026-12-05)를 지킨다.

같은 것을 두 이름으로 부르면 처음 쓰는 사람이 헷갈리고, 영어로 옮길 때 같은 말을 여러 번 고치게 된다.
'화면에 쓰지 않는 말'은 아직 화면 글에 남아 있어서(다음 작업에서 바꾼다) 0을 바로 요구하지 않고,
**늘어나지 않는지**만 본다. 줄였으면 아래 BASELINE 수를 낮추고 용어표.md의 '남은 수'도 같이 고친다.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLOSSARY = os.path.join(ROOT, "용어표.md")

# 쓰지 않을 말 → 지금 남은 수(2026-12-05 화면 글을 바꾼 뒤)(주석으로 시작하는 줄은 뺐다). 수가 줄면 여기도 낮춘다.
BASELINE = {
    "스텝": 52,
    "실행 흐름": 22,
    "실행 시퀀스": 3,
    "자격증명": 33,
    "일시중지": 10,
    "창 바인딩": 35,
    "테스트 실행": 0,
    "핫키": 3,
    "클리커": 0,
}

# 영어 사전이 쓰면 안 되는 말 → 용어표의 영어
EN_AVOID = {
    r"follow-up": "hand off to AI",
    r"\bCredentials?\b": "secret",
    r"\bHotkeys?\b": "shortcut",
    r"\bWorkflows?\b": "macro",
    r"\bSteps?\b(?! through)": "action",
}


def _app_files():
    files = glob.glob(os.path.join(ROOT, "frontend", "*.html")) + glob.glob(os.path.join(ROOT, "frontend", "*.js"))
    files += glob.glob(os.path.join(ROOT, "backend", "**", "*.py"), recursive=True)
    files += glob.glob(os.path.join(ROOT, "*.py"))   # macro_core.py·script_format.py 등 최상위 모듈
    return files


def _count(word):
    total = 0
    for path in _app_files():
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith(("#", "//", "*", "/*")):
                    continue
                total += line.count(word)
    return total


def test_쓰지_않을_말이_늘지_않는다():
    grew = []
    for word, base in BASELINE.items():
        now = _count(word)
        if now > base:
            grew.append(f"'{word}': {base} → {now}")
    assert not grew, ("용어표.md에서 화면에 쓰지 않기로 한 말이 늘었습니다(정한 말로 쓰세요):\n" + "\n".join(grew))


def test_줄었으면_기준선도_낮춘다():
    stale = [f"'{w}': 기준 {b}, 지금 {_count(w)}" for w, b in BASELINE.items() if _count(w) < b]
    assert not stale, ("수정해서 수가 줄었습니다. tests/test_glossary.py BASELINE과 용어표.md '남은 수'를 낮춰 주세요:\n"
                       + "\n".join(stale))


def test_용어표와_시험이_같은_말을_본다():
    text = open(GLOSSARY, encoding="utf-8").read()
    for word, base in BASELINE.items():
        assert re.search(rf"^\| {re.escape(word)} \| [^|]+ \| {base} \|$", text, re.M), (
            f"용어표.md '아직 바꾸지 않은 곳' 표에 '{word}' 줄(남은 수 {base})이 없습니다")


def test_영어_사전이_용어표의_영어를_쓴다():
    src = open(os.path.join(ROOT, "frontend", "i18n", "en.js"), encoding="utf-8").read()
    values = re.findall(r":\s*'((?:[^'\\]|\\.)*)'", src) + re.findall(r":\s*\"((?:[^\"\\]|\\.)*)\"", src)
    values += re.findall(r",\s*'((?:[^'\\]|\\.)*)'\]", src)
    bad = []
    for value in values:
        for pattern, want in EN_AVOID.items():
            if re.search(pattern, value):
                bad.append(f"{value[:60]!r} - '{want}'로")
    assert not bad, "영어 사전에 용어표와 다른 영어가 있습니다:\n" + "\n".join(bad)
