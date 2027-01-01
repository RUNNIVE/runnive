# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면 글이 용어표.md를 지키는지 본다(2026-12-27). 시험(tests/test_screen_words.py)과 '바탕화면 최신판' 올리기가 함께 쓴다.

볼 글: index.html·overlay.html·approval_toast.html의 글(주석·코드 제외)과 영어 사전의 한국어 열쇠. 화면에 나오는 글은 모두
영어 사전에 있어야 하므로(test_i18n_*.py) 이 둘이면 화면 글을 다 본다.
말 목록은 용어표.md '화면에 쓰지 않는 말 — 자동 검사' 표 하나뿐이다. 거기에 줄을 더하면 바로 검사한다.

실행: python tools/screen_words.py   (어긴 곳을 보여 주고, 있으면 1로 끝난다)
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEAD = "## 화면에 쓰지 않는 말 — 자동 검사"


def rules():
    text = open(os.path.join(ROOT, "용어표.md"), encoding="utf-8").read()
    part = text.split(HEAD, 1)[1].split("\n## ", 1)[0]
    out = []
    for line in part.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if line.startswith("| ") and len(cells) == 3 and cells[0] not in ("쓰지 않을 말",):
            out.append((cells[0], cells[1], [x.strip() for x in cells[2].split(",") if x.strip()]))
    return out


def screen_texts():
    front = os.path.join(ROOT, "frontend")
    for name in ("index.html", "overlay.html", "approval_toast.html"):
        html = open(os.path.join(front, name), encoding="utf-8").read()
        blank = lambda m: "\n" * m.group(0).count("\n")
        html = re.sub(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>", blank, html, flags=re.S)
        for no, line in enumerate(html.splitlines(), 1):
            yield f"{name}:{no}", re.sub(r"</?[a-zA-Z][^>]*>", lambda m: " ".join(re.findall(r'"([^"]*[가-힣][^"]*)"', m.group(0))), line)
    key = re.compile(r'^\s*\[?\s*("(?:[^"\\]|\\.)*")\s*[:,]')
    for name in ("en.js", "en_screen.js", "en_code.js", "en_engine.js"):
        for no, line in enumerate(open(os.path.join(front, "i18n", name), encoding="utf-8"), 1):
            m = key.match(line)
            if m and re.search("[가-힣]", m.group(1)):
                try:
                    yield f"i18n/{name}:{no}", json.loads(m.group(1))
                except ValueError:
                    yield f"i18n/{name}:{no}", m.group(1)


def problems():
    found = []
    table = rules()
    for where, text in screen_texts():
        for word, use, keep in table:
            rest = text
            for k in keep:                      # '=말'은 글 전체가 그 말일 때만
                rest = ("" if rest.strip() == k[1:] else rest) if k.startswith("=") else rest.replace(k, "")
            if word in rest:
                at = rest.index(word)
                found.append(f"{where}  '{word}' → {use}   …{rest[max(0, at - 25):at + 30].strip()}")
    return found


if __name__ == "__main__":
    bad = problems()
    print("\n".join(bad) if bad else f"화면 글이 용어표를 지킵니다(검사한 말 {len(rules())}개).")
    sys.exit(1 if bad else 0)
