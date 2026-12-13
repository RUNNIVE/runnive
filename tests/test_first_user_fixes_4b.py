# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 4차의 작은 남은 일(2026-11-11).

  - 다른 이름으로 저장은 '원래이름_사본'을 권한다(원래 이름 그대로면 덮어쓰기 경고까지 갔다)
  - 확인 단추 하나뿐인 안내 창은 Enter로도 닫힌다(확인/취소를 고르는 창은 그대로)
  - 시각 모양은 보기에서 고르고, 보기 모양이 엔진(time.strftime)이 실제로 만드는 글과 같다
  - 최근 작업의 🕘는 '🕘 버전'
  - 다른 매크로를 열면 '최근 수정' 기억을 비운다
"""
import os
import re
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6]


def test_다른_이름으로_저장은_사본을_권한다():
    body = _method("async saveMacroAs")
    assert "`${base}${UI_LOCALE === 'en-US' ? '_copy' : '_사본'}`" in body and r"replace(/\.(json|ams)$/i, '')" in body


def test_안내_창은_Enter로_닫힌다():
    assert "else if (e.key === 'Enter' && (input || !cancelText)) { e.preventDefault(); onOk(); }" in JS


def test_시각_보기는_엔진이_만드는_글과_같다():
    pick = HTML[HTML.index('id="capture-format-pick"'):]
    pick = pick[:pick.index("</select>")]
    options = re.findall(r'<option value="([^"]*)">([^<]*)</option>', pick)
    fixed = time.strptime("2026-11-11 14:05:09", "%Y-%m-%d %H:%M:%S")
    for fmt, label in options:
        if fmt:
            assert time.strftime(fmt, fixed) == label, (fmt, label)
    assert ("", "직접 적기…") in options
    # 화면의 미리 보기도 같은 규칙(앞의 0 빼기 %#m 포함)
    body = _method("renderCaptureFormatPreview")
    script = "const d = new Date(2026, 0, 5, 9, 7, 3); globalThis.Date = class extends Date { constructor() { super(2026, 0, 5, 9, 7, 3); } };" \
             "const el = { textContent: '' }; const box = { value: '%Y년 %#m월 %#d일 %H:%M' };" \
             "const document = { getElementById: id => id === 'capture-format' ? box : el };" \
             "const o = {" + body.strip() + "}; o.renderCaptureFormatPreview(); console.log(el.textContent);"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.stdout.strip() == "지금 담으면: 2026년 1월 5일 09:07.", out.stderr + out.stdout
    assert "<b>모양</b>에서 2026-11-11" in HTML


def test_버전_단추에_글자():
    assert JS.count("history.textContent = '🕘 버전';") == 2 and "history.textContent = '🕘';" not in JS


def test_다른_매크로를_열면_최근_수정_기억을_비운다():
    body = _method("_trackActionEdits")
    assert "file !== this._actionSigsFile" in body and "this._actionTouched.clear();" in body
