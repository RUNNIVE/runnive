# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면 글 규칙(CLAUDE.md '화면 글: 이름은 하나로, 문장은 정확하게', 2026-12-27)을 지킨다."""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import screen_words  # noqa: E402


def _read(*parts):
    return open(os.path.join(ROOT, *parts), encoding="utf-8").read()


def test_화면에_쓰지_않기로_한_말이_없다():
    bad = screen_words.problems()
    assert not bad, "용어표.md의 정한 말로 바꾸세요:\n" + "\n".join(bad)


def test_검사가_실제로_잡는다():
    table = screen_words.rules()
    assert len(table) >= 25 and ("할 일만", "확인한 것 숨기기", []) in table
    texts = [t for _, t in screen_words.screen_texts()]
    assert len(texts) > 5000 and any("확인한 것 숨기기" in t for t in texts)


def test_글자를_자르지_않는다():
    bad = []
    for name in ("style.css", "overlay.html", "approval_toast.html", "index.html"):
        if re.search(r"text-overflow\s*:\s*ellipsis|-webkit-line-clamp", _read("frontend", name)):
            bad.append(f"{name}: 넘치는 글을 …로 자릅니다 - overflow-wrap: anywhere로 줄을 바꾸세요")
    for path in glob.glob(os.path.join(ROOT, "frontend", "*.js")):
        for no, line in enumerate(open(path, encoding="utf-8"), 1):
            if not line.strip().startswith(("//", "*", "/*")) and re.search(r"(slice|substring|substr)\([^;]{0,60}(…|\.\.\.['\"`])", line):
                bad.append(f"{os.path.basename(path)}:{no}: 글을 잘라 …를 붙입니다 - ApiClient.shownText를 쓰세요")
    assert not bad, "\n".join(bad)


def test_화면의_글자를_드래그로_선택할_수_있다():
    assert "text_select=True" in _read("main_app.py"), "본창에서 글자 선택이 꺼져 있습니다"
    assert "/static/text_select.js" in _read("frontend", "index.html")
    css = re.sub(r"/\*.*?\*/", "", _read("frontend", "style.css"), flags=re.S)
    assert re.search(r"body \*:not\(svg\):not\(svg \*\)\s*\{\s*user-select:\s*text", css)
    late = css.split("user-select: text", 1)[1]
    blocked = [m.group(1).strip() for m in re.finditer(r"([^{}]+)\{[^{}]*user-select:\s*none", late)]
    assert len(blocked) == 1 and ".drag-handle" in blocked[0], f"글자 선택을 막는 규칙이 더 있습니다: {blocked}"


def test_알림을_다시_볼_수_있다():
    html, js = _read("frontend", "index.html"), _read("frontend", "main.js")
    assert 'id="topbar-notices"' in html and "/static/notice_box.js" in html
    toast = js[js.index("showToast("):]
    assert "NoticeBox" in js and "개가 뭉쳐져 있습니다" in js, "알림이 보관함에 남지 않습니다"
