# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎯 페이지에서 눌러 고르기(backend/web_picker.py).

사람이 페이지에서 누른 것을, 그 페이지에서 딱 하나만 가리키는 찾는 방법으로 바꾼다. 누른 것은 실제로 누르지 않는다.
실제 Edge(화면 없이)에 시험 페이지를 띄우고, 사람의 클릭 대신 페이지 안에서 클릭 신호를 보낸다.
"""
import os
import tempfile

import pytest

from backend import web_picker

PAGE = """<!doctype html><meta charset="utf-8">
<button id="go" onclick="window.clicked = true">검색</button>
<label for="mail">이메일</label><input id="mail">
<input id="memo" placeholder="메모를 입력하세요">
<a href="#a">자세히</a> <a href="#b">자세히</a>
<span class="note">안내문</span>
"""


@pytest.fixture(scope="module")
def page():
    from backend.managed_browser import ManagedBrowserRunner
    runner = ManagedBrowserRunner(profile_dir=tempfile.mkdtemp(prefix="ornel_pick_"), headless=True)
    try:
        pg = runner._page()
    except Exception as exc:                       # 이 PC에 Edge/Playwright가 없으면 건너뛴다
        pytest.skip(f"브라우저를 표시하지 못함: {exc}")
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_pick_page_"), "p.html")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(PAGE)
    pg.goto("file:///" + path.replace("\\", "/"))
    yield pg
    runner.close()


# 사람의 입력은 고르기 장치가 심긴 뒤에 온다. 예전에는 '0.3초 뒤'로 미리 걸어 두어, PC가 바쁘면 장치보다 클릭이
# 먼저 나가(진짜로 눌림) 10초를 헛기다리다 실패했다(2026-12-05 원인 확인). 장치가 켜진 것을 보고 보낸다.
_WHEN_PICKER_IS_ON = (
    "(() => { const fire = () => window.__ornelPickerOn ? (%s) : setTimeout(fire, 20); setTimeout(fire, 0); })()"
)


def _pick(page, selector, key=None):
    if key:
        send = f"document.dispatchEvent(new KeyboardEvent('keydown', {{key: '{key}', bubbles: true}}))"
    else:
        send = (f"document.querySelector({selector!r}).dispatchEvent("
                "new MouseEvent('click', {bubbles: true, cancelable: true}))")
    assert page.evaluate("() => !window.__ornelPickerOn"), "앞 시험의 장치가 남아 있다"
    page.evaluate(_WHEN_PICKER_IS_ON % send)
    return web_picker.pick_on_page(page, timeout_s=30)


def test_버튼은_종류와_이름으로_고르고_실제로_누르지_않는다(page):
    got = _pick(page, "#go")
    assert got["target_kind"] == "role" and got["target_role"] == "button" and got["target_value"] == "검색"
    assert got["unique"] and "버튼" in got["label"]
    assert page.evaluate("() => !!window.clicked") is False
    assert page.evaluate("() => !!document.getElementById('__ornel_pick_box')") is False     # 장치를 걷었다


def test_이름표_있는_칸과_안내_글만_있는_칸(page):
    mail = _pick(page, "#mail")
    assert (mail["target_kind"], mail.get("target_role"), mail["target_value"]) == ("role", "textbox", "이메일")
    memo = _pick(page, "#memo")
    assert (memo["target_kind"], memo["target_value"]) == ("placeholder", "메모를 입력하세요")


def test_같은_이름이_여럿이면_하나만_가리키는_방법으로(page):
    got = _pick(page, "a[href='#b']")
    assert got["unique"] and got["target_kind"] == "css"
    assert page.locator(got["target_value"]).count() == 1


def test_Esc는_취소(page):
    assert _pick(page, None, key="Escape") is None


def test_후보를_실제_찾기로_세어_고른다():
    counts = {("role", "검색"): 2, ("text", "검색"): 1}

    class Loc:
        def __init__(self, n): self.n = n
        def count(self): return self.n

    fake = lambda page, kind, value, role: Loc(counts.get((kind, value), 0))
    cands = [{"kind": "role", "role": "button", "value": "검색"}, {"kind": "text", "value": "검색"}]
    assert web_picker.choose_target(None, cands, locator=fake) == {
        "target_kind": "text", "target_value": "검색", "unique": True}
    counts.clear()
    assert web_picker.choose_target(None, cands, locator=fake)["unique"] is False
    assert web_picker.choose_target(None, [], locator=fake) is None

def test_고르는_도중_페이지가_바뀌어도_다시_심어_고른다(page):
    # 🪟 앱 안 브라우저는 고르는 동안 웹 단계 창이 내려가 취소 단추가 안 보인다 - 장치가 사라지면 갇힌다.
    folder = tempfile.mkdtemp(prefix="ornel_pick_nav_")
    second = os.path.join(folder, "q.html")
    with open(second, "w", encoding="utf-8") as handle:
        # 새 페이지에서 장치가 다시 심긴 것을 확인한 뒤 누른다(정해진 1.2초 뒤가 아니라 - 바쁘면 심기 전에 눌렸다).
        handle.write('<!doctype html><meta charset="utf-8"><button id="next">다음 단계</button>'
                     '<script>' + _WHEN_PICKER_IS_ON % ('document.getElementById("next").dispatchEvent('
                     'new MouseEvent("click", {bubbles: true, cancelable: true}))') + '</script>')
    url = "file:///" + second.replace("\\", "/")
    # 옛 페이지에서 장치가 켜진 뒤에 옮겨야 '다시 심기'를 시험한다.
    page.evaluate(_WHEN_PICKER_IS_ON % f"location.href = {url!r}")
    got = web_picker.pick_on_page(page, timeout_s=30)
    assert got and got["target_role"] == "button" and got["target_value"] == "다음 단계"
