# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Real DOM, synthetic JPEGs and a stub desktop transport. Never read the desktop."""
import base64
from io import BytesIO
from pathlib import Path

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_selection_seek_and_dispose():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as pw:
        executable = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        if not executable.exists():
            executable = Path(pw.chromium.executable_path)
        if not executable.exists():
            pytest.skip("Requires headless browser")
        browser = pw.chromium.launch(executable_path=str(executable))
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.route("**/*", lambda r: r.abort())
        page.set_content('<div id="test"></div>')
        page.add_style_tag(path=str(ROOT / "frontend/style.css"))
        page.add_script_tag(path=str(ROOT / "frontend/record_scenes.js"))
        frames = []
        for color in ("red", "blue", "green"):
            buf = BytesIO()
            Image.new("RGB", (320, 180), color).save(buf, "JPEG")
            frames.append(base64.b64encode(buf.getvalue()).decode())
        page.evaluate("""frames => {
          window.reads = [];
          window.ornelSessionProtocols = () => ['synthetic'];
          window.fetch = async (url, req) => {
            const {op, index, ticket} = JSON.parse(req.body);
            if (op === 'check' && window.offline) return new Promise(() => {});
            if (op === 'check') window.renewed = ticket;
            if (op === 'read') window.ticket = ticket;
            if (window.busy) return new Response(JSON.stringify({status:'running'}));
            reads.push([op,index]);
            if (op === 'identify') return new Response(JSON.stringify({status:'identified'}));
            if (op === 'read') return new Response(Uint8Array.from(atob(frames[index]), c => c.charCodeAt(0)),
                {headers:{'Content-Type':'application/octet-stream'}});
            return new Response(JSON.stringify({status:'ok', screens:[[0,0,1200,800],[-900,0,0,800]], times:[0,500,1500],
                duration:1500, marks:[1,2], breaks:[1000], key:'test'}));
          };
          window.view = {selected:new Set([1])};
          window.rec = {original:[0,1,null]};
          RecordScenes.choose({});
        }""", frames)
        assert page.locator("input:checked").input_value() == "actions"
        page.locator("[value=photo]").check()
        assert page.locator("form section").is_visible()
        page.locator("form select").select_option("1")
        page.locator("form section button").click()
        assert page.locator("form select").input_value() == "1"
        page.locator("dialog header button").click()
        page.evaluate("RecordScenes.mount('test',{action:'x',seq:1},view,rec)")
        assert page.evaluate("reads.every(([op]) => op !== 'read')")
        page.locator("summary").click()
        page.wait_for_function("document.querySelector('img')?.naturalWidth === 320")
        assert page.evaluate("reads.at(-1)") == ["read", 2]
        assert page.locator("output").text_content() == "00:01.0 / 00:01.0"
        assert page.locator(".scene-ticks span").first.text_content() == "시작 전"
        assert page.evaluate("RecordScenes.blockStart(true)")
        assert "예약" in page.locator(".scene-start-notice").text_content()
        page.wait_for_function("window.ticket && window.renewed === window.ticket")
        page.evaluate("document.querySelector('#test').hidden = true")
        page.wait_for_function("!document.querySelector('details').open && document.querySelector('img').hidden")
        page.evaluate("document.querySelector('#test').hidden = false")
        page.locator("summary").click()
        page.wait_for_function("!document.querySelector('img').hidden")
        page.locator(".scene-controls button").first.click()
        page.wait_for_function("reads.at(-1)[1] === 1")
        page.locator("input[type=range]").press("Home")
        page.wait_for_function("reads.at(-1)[1] === 0")
        assert page.locator("output").text_content() == "시작 전 / 00:01.0"
        page.locator("input[type=range]").press("ArrowRight")
        page.wait_for_function("reads.at(-1)[1] === 1")
        page.evaluate("view.selected = new Set([2]); RecordScenes.follow('test')")
        assert "새 동작" in page.locator("#test p").text_content()
        assert page.locator("#test img").is_hidden()
        page.evaluate("window.offline = true; view.selected = new Set([0]); RecordScenes.follow('test')")
        page.wait_for_function("!document.querySelector('img').hidden")
        page.wait_for_function("!document.querySelector('details').open && document.querySelector('img').hidden",
                               timeout=8000)
        page.evaluate("RecordScenes.dispose('test')")
        page.wait_for_function("reads.at(-1)[0] === 'close'")
        assert not page.locator("img").count()
        page.evaluate("window.busy = true; RecordScenes.mount('test',{action:'x',seq:1},view,rec)")
        page.wait_for_function("document.querySelector('#test').textContent.includes('매크로 실행 중')")
        browser.close()
