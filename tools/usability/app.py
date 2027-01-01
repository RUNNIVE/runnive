# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험용 Ornel 앱을 따로 켜고 끈다(사용자의 Ornel·데이터는 건드리지 않는다).

  python tools/usability/app.py start NAME [CDP]   켜기 - 데이터 폴더 %TEMP%/ornel_usability/NAME, 창은 화면 밖
  python tools/usability/app.py js NAME FILE.js    그 앱 본창에서 JS 실행(확인용, 마지막 식 값을 JSON으로)
  python tools/usability/app.py stop NAME          켠 그 PID만 끈다(--agent-mcp 같은 다른 Ornel은 건드리지 않음)

NAME마다 데이터 폴더가 따로라 둘 이상을 함께 켤 수 있다(포트는 앱이 빈 곳으로 물러난다). CDP 기본은 9560.
대리 사용자에게는 tools/usability/ui.py를 ORNEL_UI_CDP=<CDP>로 쓰게 한다. 자세한 쓰는 법은 README.md.
"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(tempfile.gettempdir(), "ornel_usability")


def _paths(name):
    data = os.path.join(BASE, name)
    return data, os.path.join(BASE, f"{name}.state.json"), os.path.join(BASE, f"{name}.log")


def start(name, cdp):
    data, state, log_path = _paths(name)
    os.makedirs(os.path.join(data, "saves"), exist_ok=True)
    # saves가 비어 있으면 앱이 사용자의 진짜 저장 폴더를 이리로 복사해 온다(저장 폴더 이사) - 자리표시를 둔다.
    marker = os.path.join(data, "saves", "_placeholder.txt")
    if not os.path.exists(marker):
        open(marker, "w", encoding="utf-8").write("처음 사용하는 사람 시험 폴더")
    env = dict(os.environ)
    env.update(ORNEL_DATA_DIR=data, PYTHONIOENCODING="utf-8",
               WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f"--remote-debugging-port={cdp}")
    log = open(log_path, "w", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "main_app.py"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, creationflags=0x00000200)
    json.dump({"pid": p.pid, "cdp": cdp}, open(state, "w"))
    for _ in range(90):
        time.sleep(1)
        try:
            pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cdp}/json/list", timeout=2))
            main = [x for x in pages if x.get("type") == "page" and "#s=" in x.get("url", "")]
            if main:
                print("켜짐 pid", p.pid, main[0]["url"].split("#")[0], "CDP", cdp)
                time.sleep(2)
                _move_offscreen(p.pid)
                return
        except Exception:
            pass
        if p.poll() is not None:
            print("앱이 꺼짐, 코드", p.returncode, "- 기록:", log_path)
            return
    print("90초 안에 본창을 찾지 못함 - 기록:", log_path)


def _move_offscreen(pid):
    """창을 화면 밖으로 - 사람이 쓰는 화면과 겹치지 않게(그림은 계속 그려져 화면 사진은 찍힌다)."""
    import ctypes
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    found = []

    def cb(h, _l):
        q = w.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(q))
        b = ctypes.create_unicode_buffer(100)
        u.GetWindowTextW(h, b, 100)
        if q.value == pid and u.IsWindowVisible(h) and b.value == "Ornel":
            found.append(h)
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)(cb), 0)
    for h in found:
        u.ShowWindow(h, 1)
        u.SetWindowPos(h, 0, -4000, 50, 1280, 860, 0x0004 | 0x0010)


async def _eval(cdp, code):
    import websockets
    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cdp}/json/list", timeout=5))
    # 실행 중에는 실행 상태 창(overlay.html)도 #s=를 달고 먼저 나온다 - 본창(/static/ 아닌 것)을 고른다.
    main = [x for x in pages if x.get("type") == "page" and "#s=" in x.get("url", "") and "/static/" not in x.get("url", "")][0]
    async with websockets.connect(main["webSocketDebuggerUrl"], max_size=2 ** 26) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {
            "expression": "(async () => {" + code + "})()", "awaitPromise": True, "returnByValue": True}}))
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("id") == 1:
                return msg


def js(name, path):
    _data, state, _log = _paths(name)
    cdp = json.load(open(state))["cdp"]
    msg = asyncio.run(_eval(cdp, open(path, encoding="utf-8").read()))
    res = msg.get("result", {})
    if "exceptionDetails" in res:
        print("오류:", json.dumps(res["exceptionDetails"], ensure_ascii=False)[:2000])
    else:
        print(json.dumps(res.get("result", {}).get("value"), ensure_ascii=False, indent=1))


def stop(name):
    _data, state, _log = _paths(name)
    pid = json.load(open(state))["pid"]
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, stdin=subprocess.DEVNULL)
    print("끔", pid)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3:
        print(__doc__)
    elif sys.argv[1] == "start":
        start(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 9560)
    elif sys.argv[1] == "js":
        js(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "stop":
        stop(sys.argv[2])
    else:
        print(__doc__)
