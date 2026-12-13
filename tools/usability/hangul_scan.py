# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 '한글 0%' 검사 - 영어로 켠 시험 앱의 기본 흐름 화면들에서 **아직 한국어로 보이는 글**을 모두 모은다.

    python tools/usability/app.py start en1 9620          # 시험 앱 켜기(데이터는 %TEMP%\\ornel_usability\\en1)
    python tools/usability/hangul_scan.py 9620 [보고서.json] [--strict]

- 시작할 때 화면 언어를 English로 바꾸고 **늘 다시 연다**(고친 사전을 읽게, 시험 앱 데이터에만 저장된다).
- 장면마다 보이는 글(글 조각, title·placeholder·aria-label)에서 한글이 든 것을 모아 **중복 없이** 센다.
  사용자가 만든 이름(매크로·사이클 이름 등)은 data-no-i18n으로 빼거나, 시험 매크로를 영어 이름으로 만든다.
- 결과가 영어 사전(frontend/i18n/en.js)에 넣을 할 일 목록이다. --strict면 하나라도 남으면 실패(종료 코드 1) - 출시 관문용.
"""
import asyncio
import json
import os
import sys
import urllib.request

import websockets

COLLECT = r"""
(() => {
  const H = /[가-힣]/;
  const seen = new Map();
  const visible = el => !!el && (el.offsetParent !== null || getComputedStyle(el).position === 'fixed')
                           && getComputedStyle(el).visibility !== 'hidden';
  const where = el => { const parts = []; for (let e = el; e && e !== document.body && parts.length < 3; e = e.parentElement) {
      if (e.id) { parts.unshift('#' + e.id); break; } } return parts.join(' ') || (el && el.tagName ? el.tagName.toLowerCase() : ''); };
  const add = (text, el, kind) => { const key = String(text).replace(/\s+/g, ' ').trim(); if (!key || !H.test(key)) return;
      if (el && el.closest && el.closest('[data-no-i18n]')) return;
      if (!seen.has(key)) seen.set(key, { text: key, kind, where: where(el) }); };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || ['SCRIPT', 'STYLE'].includes(el.tagName) || !visible(el)) continue;
    add(n.nodeValue, el, 'text');
  }
  document.querySelectorAll('[title],[placeholder],[aria-label]').forEach(el => {
    if (!visible(el)) return;
    for (const a of ['title', 'placeholder', 'aria-label']) if (el.getAttribute(a)) add(el.getAttribute(a), el, a);
  });
  return JSON.stringify([...seen.values()]);
})()
"""

CLOSE_ALL = """
for (let i = 0; i < 6; i++) { const m = document.getElementById('common-modal');
  if (m && getComputedStyle(m).display === 'flex') document.getElementById('common-modal-cancel')?.click() || document.getElementById('common-modal-ok')?.click();
  await new Promise(r => setTimeout(r, 200)); }
document.querySelectorAll('.modal-overlay').forEach(m => { if (m.id !== 'common-modal') m.style.display = 'none'; });
"""

# 기본 흐름: 처음 화면 → 예제 → 리허설 기록 → 설정(일반·실행·AI 연결) → 전체 보기 → 도움말 첫 장
SCENES = [
    ("home-first-run", "document.querySelector('.nav-item[data-tab=home]')?.click();"),
    ("home-example", "await api.openFirstExample?.(); await new Promise(r => setTimeout(r, 800));"),
    ("rehearsal", "api.startEngine(true); await new Promise(r => setTimeout(r, 2500));"
                  " if (getComputedStyle(document.getElementById('dryrun-question-modal')).display !== 'none') api.answerDryRunQuestion(true);"
                  " await new Promise(r => setTimeout(r, 1500)); await api.stopEngine(); await new Promise(r => setTimeout(r, 500));"),
    ("settings-general", "await api.openSettings(); api.showSettingsPane('general');"),
    ("settings-run", "await api.openSettings(); api.showSettingsPane('run');"),
    ("settings-agents", "await api.openSettings(); api.showSettingsPane('agents'); await new Promise(r => setTimeout(r, 600));"),
    ("recent", "await api.openRecentFilesModal();"),
    ("help", "api.openHelp();"),
]


async def _call(ws, n, method, params=None):
    await ws.send(json.dumps({"id": n, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(await ws.recv())
        if msg.get("id") == n:
            return msg


async def main(cdp, out, strict):
    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cdp}/json/list", timeout=5))
    page = [p for p in pages if p.get("type") == "page" and "#s=" in p.get("url", "") and "/static/" not in p.get("url", "")][0]
    found = {}
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=2 ** 27) as ws:
        n = 1
        await _call(ws, n, "Runtime.evaluate", {"expression": "(async () => { if (document.documentElement.dataset.lang !== 'en')"
                    " await api.post('settings/app', {ui_language: 'en'}); location.reload(true); })()", "awaitPromise": True})
        await asyncio.sleep(4)
    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cdp}/json/list", timeout=5))
    page = [p for p in pages if p.get("type") == "page" and "#s=" in p.get("url", "") and "/static/" not in p.get("url", "")][0]
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=2 ** 27) as ws:
        for name, js in SCENES:
            n += 1
            await _call(ws, n, "Runtime.evaluate", {"expression": "(async () => {" + CLOSE_ALL + js
                        + " await new Promise(r => setTimeout(r, 500)); })()", "awaitPromise": True})
            n += 1
            res = await _call(ws, n, "Runtime.evaluate", {"expression": COLLECT, "returnByValue": True})
            items = json.loads(res["result"]["result"]["value"])
            for item in items:
                found.setdefault(item["text"], dict(item, scenes=[]))["scenes"].append(name)
            print(f"{name}: 한국어 {len(items)}곳")
    report = sorted(found.values(), key=lambda i: (i["scenes"][0], i["text"]))
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
    print(f"모두 {len(report)}개(중복 없이) → {out}")
    return 1 if (strict and report) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    port = int(args[0])
    out_path = args[1] if len(args) > 1 else os.path.join(os.environ.get("TEMP", "."), "hangul_scan.json")
    sys.exit(asyncio.run(main(port, out_path, "--strict" in sys.argv)))
