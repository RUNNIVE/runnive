# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""켤 때 기다리는 시간을 늘리는 순서를 다시 들이지 않는다(2026-12-10 실측으로 고친 것).

이 PC(i5 노트북, 바쁠 때)에서 아이콘을 누르고 RUNNIVE 화면이 다 뜨기까지 약 12초였고, 그 가운데:
  - 창 부품(.NET·WebView2를 다루는 pywebview winforms)을 서버가 대답한 **뒤에야** 불러 3초쯤 더 기다렸다.
  - 이미 켜져 있는 RUNNIVE를 아이콘으로 다시 열 때도 uvicorn·webview를 먼저 불러(1초쯤) 그만큼 늦게 창이 올라왔다.
main_app.py는 import만으로 DPI·훅 패치를 하므로 여기서는 소스의 순서만 본다.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _source():
    with open(os.path.join(ROOT, "main_app.py"), encoding="utf-8") as handle:
        return handle.read().replace("\r\n", "\n")


def test_이미_켜져_있나를_보기_전에는_무거운_부품을_부르지_않는다():
    source = _source()
    guard = source.index("if not _claim_single_instance() and not _wait_for_running_instance():")
    before = source[:guard]
    for heavy in ("\nimport uvicorn", "\nimport webview", "\nfrom webview", "\nimport backend.server"):
        assert heavy not in before, f"{heavy.strip()}를 '이미 켜져 있나' 확인보다 먼저 부릅니다 - 다시 열 때마다 대기합니다"
    # 서버 스레드가 uvicorn을 스스로 부른다
    start_server = source.split("def start_server(", 1)[1].split("\ndef ", 1)[0]
    assert "import uvicorn" in start_server


def test_창_부품은_서버를_기다리는_동안_미리_불러_둔다():
    source = _source()
    main = source[source.index("if not _claim_single_instance() and not _wait_for_running_instance():"):]
    started = main.index("server_thread.start()")
    preload = main.index("target=_preload_window_parts")
    wait = main.index("if not _wait_for_our_server():")
    assert started < preload < wait, "창 부품은 서버 스레드를 표시한 뒤, 서버를 기다리기 전에 불러 두어야 합니다"
    body = main.split("def _preload_window_parts():", 1)[1].split("threading.Thread(", 1)[0]
    assert "import webview.platforms.winforms" in body
    # 미리 부르기가 실패해도 시작을 막지 않는다 - 진짜 오류는 webview.start()가 같은 import로 알린다
    assert "except BaseException" in body and "pass" in body
    assert "daemon=True" in main[preload:wait]
    # 창(폼)은 만들지 않는다 - 만들면 pywebview의 STA 스레드 밖에서 창이 생긴다
    assert "create_window" not in body and "webview.start" not in body


def test_창을_만들기_전에는_webview를_불러_둔다():
    source = _source()
    main = source[source.index("if not _wait_for_our_server():"):]
    assert main.index("import webview") < main.index("webview.create_window(")
