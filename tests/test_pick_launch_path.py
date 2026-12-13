# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶️ 프로그램 실행의 '열 경로'를 📂 찾아보기로 고른다(2026-11-08 실제 화면).

예전엔 찾아보기가 없어 처음 쓰는 사람이 프로그램의 전체 경로를 손으로 적어야 했다. 본창의 파일 고르기 창으로 고르고,
고른 경로만 화면에 돌려준다(파일을 열거나 읽지 않는다). 남의 웹페이지가 창을 띄우지 못하게 앱 창에서 누른 것만 받는다.
"""
import inspect
import os

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_고른_경로를_돌려준다(monkeypatch):
    asked = []
    monkeypatch.setattr(server, "_pick_path", lambda kind, **o: asked.append((kind, o)) or r"C:\Tools\메모.exe")
    res = server.pick_file(server.PickFileRequest(kind="program"))
    assert res == {"status": "ok", "path": r"C:\Tools\메모.exe"}
    assert asked[0][0] == "open" and "*.exe" in asked[0][1]["file_types"][0]


def test_취소와_모르는_종류(monkeypatch):
    monkeypatch.setattr(server, "_pick_path", lambda kind, **o: None)
    assert server.pick_file(server.PickFileRequest(kind="program")) == {"status": "cancelled"}
    assert server.pick_file(server.PickFileRequest(kind="아무거나"))["status"] == "error"


def test_앱_창에서_누른_것만_받는다():
    assert "_not_desktop_window(request)" in inspect.getsource(server.pick_file)


def test_화면에_찾아보기_단추가_있다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    row = html[html.index('id="launch-path"'):html.index("</div>", html.index('id="launch-path"'))]
    assert 'onclick="api.pickLaunchPath()"' in row
    body = js[js.index("    async pickLaunchPath() {"):]
    assert "this.post('pick/file', { kind: 'program' })" in body[:400]

def test_파일_종류_이름은_pywebview가_받는_모양이다():
    # 가짜 _pick_path로는 못 잡았다 - 실제 창에서 '프로그램·바로가기 (...)'가 'is not a valid file filter'로 거절됐다.
    from webview.util import parse_file_type
    for types in server._PICK_FILE_TYPES.values():
        for item in types:
            parse_file_type(item)
