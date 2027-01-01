# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import json
from dataclasses import asdict
import pytest
from backend import managed_browser as browser
from tests.test_scene_rehearsal_browser import scene_browser


@pytest.fixture
def synthetic(scene_browser):
    ctx = scene_browser.new_context(viewport={"width":600,"height":480}, service_workers="block")
    ctx.route("**/*", lambda route: route.abort())
    page = ctx.new_page()
    page.set_content("""<button id="btn" onclick="window.pressed=true">Order</button>
      <input value="PRIVATE_VALUE"><input type=hidden value="PRIVATE_HIDDEN">
      <textarea>PRIVATE_INPUT</textarea><button type=submit hidden>PRIVATE_NONE</button>
      <button style="opacity:0">PRIVATE_FADED</button><div contenteditable>PRIVATE_TYPED</div>
      <a href="https://example.invalid/PRIVATE_PATH">Order</a>
      <p data-private>PRIVATE_NAME</p><p>&lt;script&gt;literal&lt;/script&gt;</p>
      <p style="position:absolute;top:800px">PRIVATE_OUT</p><iframe srcdoc="<button>PRIVATE_FRAME</button>"></iframe>
      <canvas></canvas>""")
    try:
        yield page
    finally:
        ctx.close()


def test_visible_roles_and_rectangles_only(synthetic):
    page = synthetic
    events = []
    for event in ("request","download","popup","framenavigated"):
        page.on(event, lambda *_: events.append(True))
    result = browser.capture_scene_candidates(page,[0,0,600,480])
    assert type(result) is tuple and len(result)==3
    assert [item.label for item in result].count("Order")==2
    assert all(set(asdict(item))=={"role","rect","label"} for item in result)
    assert "PRIVATE" not in str(result)
    assert not events and not page.evaluate("Boolean(window.pressed)")
    button = next(item for item in result if item.role == "button")
    assert browser.capture_scene_candidates(page,button.rect) == (button,)
    with pytest.raises(ValueError):
        browser.capture_scene_candidates(page,[-1,0,10,40])


def test_approval_replacement_and_tab_invalidation(synthetic):
    from backend.rehearsal_assets import SceneReview
    review = SceneReview()
    page = synthetic
    region = [0,0,600,480]
    def begin():
        return review.capture(page,region,"doc")
    def approve(candidate, choices, doc="doc"):
        return review.approve(page,candidate["token"],choices,doc)
    candidate = begin()
    with pytest.raises(ValueError):
        approve(candidate,[dict(index=0)])
    approved = approve(begin(),[dict(index=0,replacement="sample"),dict(index=2,confirmed=True)])
    assert "Order" not in json.dumps(approved) and approved[0]["label"]=="sample"
    assert approved[1]["label"] == "<script>literal</script>"
    for action in ("changed", "pause", "tab", "document"):
        candidate = begin()
        if action=="changed":
            page.evaluate("document.querySelector('button').textContent='Changed'")
        if action=="pause":
            review.clear()
        other = page.context.new_page() if action=="tab" else page
        with pytest.raises(ValueError):
            review.approve(other,candidate["token"],[dict(index=0,confirmed=True)],
                           "different" if action=="document" else "doc")
        if other != page:
            other.close()
