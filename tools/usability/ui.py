# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""데스크톱 프로그램 화면을 보고 누르는 도구(처음 쓰는 사람 시험용 - tools/usability/README.md).

  python ui.py look              화면 사진(PNG 경로)과, 지금 누를 수 있는 것에 번호를 붙인 목록
  python ui.py text              지금 맨 위에 보이는 화면의 글
  python ui.py click N           N번을 누른다
  python ui.py fill N "글자"      N번 칸에 글자를 넣는다(원래 글은 지운다)
  python ui.py choose N "보기"    N번 선택 상자에서 그 글이 든 보기를 고른다
  python ui.py key Escape|Enter  키를 누른다
  python ui.py hover N           N번 위에 마우스를 올린 것처럼(설명 말풍선 글을 보여 준다)
"""
import asyncio
import base64
import json
import os
import sys
import time
import urllib.request

import tempfile

# 대리 사용자마다 다른 앱(app.py start NAME CDP)을 보게 ORNEL_UI_CDP로 고른다. 사진은 저장소 밖(%TEMP%)에 쌓인다.
CDP = int(os.environ.get("ORNEL_UI_CDP", "9560"))
SHOTS = os.path.join(tempfile.gettempdir(), "ornel_usability", f"shots_{CDP}")

PREP = r"""
const vis = el => { if (!el || el.offsetParent === null && getComputedStyle(el).position !== 'fixed') return false;
  const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
const layers = [...document.querySelectorAll('.modal-overlay')].filter(m => getComputedStyle(m).display !== 'none' && vis(m));
let root = document.body;
if (layers.length) { layers.sort((a, b) => (parseInt(getComputedStyle(b).zIndex) || 0) - (parseInt(getComputedStyle(a).zIndex) || 0)); root = layers[0]; }
"""

LOOK = PREP + r"""
document.querySelectorAll('[data-uin]').forEach(e => e.removeAttribute('data-uin'));
const sel = 'button, a[href], a[onclick], input, select, textarea, [onclick], [role="button"], [role="tab"], [role="option"], summary, label[for]';
const out = []; let n = 0;
root.querySelectorAll(sel).forEach(el => {
  if (!vis(el) || el.closest('[data-uin]') && el.tagName !== 'INPUT' && el.tagName !== 'SELECT') return;
  if (el.tagName === 'INPUT' && el.type === 'hidden') return;
  n += 1; el.dataset.uin = n;
  const row = el.closest('.settings-row, .settings-row-item, label');
  const lbl = row && row !== el ? (row.querySelector('label, .settings-row-label b')?.innerText || '') : '';
  let kind = el.tagName.toLowerCase(); if (kind === 'input') kind = 'input:' + (el.type || 'text');
  const text = (el.innerText || el.getAttribute('aria-label') || el.value || '').replace(/\s+/g, ' ').trim().slice(0, 80);
  const item = {n, kind, text};
  if (el.title) item.title = el.title.slice(0, 120);
  if (el.placeholder) item.placeholder = el.placeholder.slice(0, 80);
  if (lbl && lbl.trim() && !text.includes(lbl.trim())) item.label = lbl.replace(/\s+/g, ' ').trim().slice(0, 60);
  if (el.tagName === 'SELECT') { item.options = [...el.options].filter(o => !o.hidden).map(o => o.text.trim()); item.selected = el.options[el.selectedIndex]?.text.trim(); }
  if (el.type === 'checkbox' || el.type === 'radio') item.checked = el.checked;
  if (el.tagName === 'INPUT' && !['checkbox','radio','button','submit'].includes(el.type) || el.tagName === 'TEXTAREA') item.value = (el.value || '').slice(0, 80);
  if (el.disabled) item.disabled = true;
  out.push(item);
});
return {layer: root === document.body ? '본 화면' : (root.querySelector('h2, h3, .modal-title')?.innerText || '창').trim().slice(0, 60), items: out};
"""

TEXT = PREP + r"""return root.innerText.replace(/\n{3,}/g, '\n\n').slice(0, 6000);"""


async def _ws():
    import websockets
    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{CDP}/json/list", timeout=5))
    main = [p for p in pages if p.get("type") == "page" and "#s=" in p.get("url", "") and "overlay" not in p.get("url", "")][0]
    return await websockets.connect(main["webSocketDebuggerUrl"], max_size=2 ** 27)


async def _call(ws, method, params, mid=[0]):
    mid[0] += 1
    await ws.send(json.dumps({"id": mid[0], "method": method, "params": params}))
    while True:
        msg = json.loads(await asyncio.wait_for(ws.recv(), 60))
        if msg.get("id") == mid[0]:
            return msg


async def _js(ws, code):
    msg = await _call(ws, "Runtime.evaluate", {"expression": "(async () => {" + code + "})()",
                                              "awaitPromise": True, "returnByValue": True})
    res = msg.get("result", {})
    if "exceptionDetails" in res:
        raise RuntimeError(json.dumps(res["exceptionDetails"], ensure_ascii=False)[:600])
    return res.get("result", {}).get("value")


def _find(n):
    return f"const el = document.querySelector('[data-uin=\"{int(n)}\"]'); if (!el) return 'NOT_FOUND';"


async def main(argv):
    cmd = argv[0] if argv else "look"
    ws = await _ws()
    try:
        if cmd == "look":
            data = await _js(ws, LOOK)
            os.makedirs(SHOTS, exist_ok=True)
            shot = await _call(ws, "Page.captureScreenshot", {"format": "png"})
            path = os.path.join(SHOTS, f"shot_{int(time.time() * 1000)}.png")
            with open(path, "wb") as f:
                f.write(base64.b64decode(shot["result"]["data"]))
            print("화면 사진:", path)
            print("맨 위 화면:", data["layer"])
            for it in data["items"]:
                n = it.pop("n")
                print(f"[{n}] " + json.dumps(it, ensure_ascii=False))
        elif cmd == "text":
            print(await _js(ws, TEXT))
        elif cmd == "click":
            r = await _js(ws, _find(argv[1]) + "el.scrollIntoView({block: 'center'}); el.click(); return 'ok';")
            await asyncio.sleep(0.8)
            print(r if r != "NOT_FOUND" else "그 번호가 없습니다 - look을 다시 하세요")
        elif cmd == "fill":
            val = json.dumps(argv[2])
            r = await _js(ws, _find(argv[1]) + f"el.focus(); el.value = {val}; el.dispatchEvent(new Event('input', {{bubbles: true}})); el.dispatchEvent(new Event('change', {{bubbles: true}})); return 'ok';")
            print(r if r != "NOT_FOUND" else "그 번호가 없습니다 - look을 다시 하세요")
        elif cmd == "choose":
            want = json.dumps(argv[2])
            r = await _js(ws, _find(argv[1]) + f"const o = [...el.options].find(o => o.text.includes({want})); if (!o) return 'NO_OPTION'; el.value = o.value; el.dispatchEvent(new Event('change', {{bubbles: true}})); el.dispatchEvent(new Event('input', {{bubbles: true}})); return 'ok: ' + o.text;")
            await asyncio.sleep(0.5)
            print({"NOT_FOUND": "그 번호가 없습니다 - look을 다시 하세요", "NO_OPTION": "그런 보기가 없습니다"}.get(r, r))
        elif cmd == "key":
            key = argv[1]
            r = await _js(ws, f"const t = document.activeElement || document.body; for (const type of ['keydown', 'keyup']) t.dispatchEvent(new KeyboardEvent(type, {{key: {json.dumps(key)}, bubbles: true}})); return 'ok';")
            await asyncio.sleep(0.5)
            print(r)
        elif cmd == "hover":
            r = await _js(ws, _find(argv[1]) + "return el.title || el.getAttribute('data-desc') || el.getAttribute('aria-label') || '(설명 없음)';")
            print(r)
        else:
            print(__doc__)
    finally:
        await ws.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main(sys.argv[1:]))
