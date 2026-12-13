# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 웹페이지 조작을 처음 쓰는 사람이 바로 쓸 수 있게(2026-11-08 사용자: "웹사이트 조작 기능 쓰기가 되게 복잡하다").

예전엔 새 웹 단계의 기본이 가장 어려운 🔌 디버깅 포트였다 - 명령으로 크롬부터 켜고 대상은 CSS 선택자로 적어야 했다.
지키는 것:
  - 새로 만들면 🧭 Ornel이 여는 Edge 창(미리 켤 것 없음, 눈에 보이는 이름으로 찾기)이 기본. 회사 정책으로 막힌 PC면 🪟
  - 저장된 액션은 그대로 연다 - backend가 없는 옛 액션은 🔌(엔진 기본값과 같다)
  - 선택지는 쉬운 것부터, 🔌에는 '고급'
  - 대상 종류는 영어를 적지 않고 한국어로 고른다(값은 ARIA 종류 그대로). 목록에 없는 종류로 저장된 것도 그대로 연다
  - 🧭 Edge 창 로그인을 이 창에서 바로 연다
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def _block(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start)]


def test_선택지는_쉬운_것부터_디버깅_포트는_고급():
    options = re.findall(r'<option value="(\w+)">([^<]+)</option>', _block(HTML, 'id="br-backend"', "</select>"))
    assert [v for v, _ in options] == ["managed", "app", "cdp"]
    assert "추천" in options[0][1] and "고급" in options[2][1]


def test_새로_만들면_Edge_창_저장된_것은_그대로():
    body = _method("openBrowserModal")
    assert "action ? (action.backend || 'cdp') : (this._edgePolicyBlocked ? 'app' : 'managed')" in body


def test_대상_종류는_한국어로_고른다():
    select = _block(HTML, '<select id="br-target-role"', "</select>")
    options = re.findall(r'<option value="(\w+)">([^<]+)</option>', select)
    assert ("button", "버튼") in options and ("textbox", "입력칸") in options and ("link", "링크") in options
    assert all(re.search(r"[가-힣]", label) for _, label in options), "보이는 이름은 한국어"
    assert 'id="br-target-role" class="input-field" list=' not in HTML        # 예전 '영어로 적는 칸'은 없다
    body = _method("openBrowserModal")
    assert "roleSelect.add(new Option(role, role))" in body                   # 목록에 없는 종류도 잃지 않는다


def test_Edge_창_로그인을_이_창에서_연다():
    hint = _block(HTML, 'id="br-managed-hint"', "</p>")
    assert 'onclick="api.openLoginBrowserFromWebModal()"' in hint
    body = _method("async openLoginBrowserFromWebModal")
    assert "this.post('settings/managed-browser/login', { url })" in body
