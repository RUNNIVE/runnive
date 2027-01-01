# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱은 **자기 서버**에 연결됐다는 것을 확인한 뒤에 창을 열어야 한다.

uvicorn은 별도 데몬 스레드에서 도는데, 포트를 못 잡으면 그 안에서 SystemExit(1)로 죽는다.
스레드가 삼키므로 메인 스레드는 실패를 전혀 모른다. 예전에는 그 상태로 0.5초만 기다렸다가
창을 http://127.0.0.1:8000 으로 열었고, 그래서:
  - 다른 프로그램이 8000을 쓰고 있으면 'Ornel' 제목을 단 창에 **남의 페이지**가 떴다.
  - 느린 PC나 exe 첫 실행에서는 0.5초가 모자라 빈 화면이 떴다(다시 불러오지도 않았다).

"Ornel이 이미 떠 있는가"는 여기서 다루지 않는다 - 그건 포트가 아니라 자물쇠가 답한다
(tests/test_port_claim.py).

실제 8000번 포트는 건드리지 않는다 - 전부 임시 포트로 확인한다.
전역 단축키나 오버레이도 띄우지 않는다(main_app을 import하지 않고 함수만 떼어 쓴다).
"""
import http.server
import io
import os
import socket
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _startup_helpers():
    """main_app.py는 import만으로 DPI 설정·훅 패치를 하므로, 검사할 함수만 떼어 온다."""
    src = io.open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    # 끝은 APP_HOST **뒤의** 첫 main 가드다(앞쪽에 시작 화면을 일찍 띄우는 가드가 하나 더 있다).
    start = src.index("APP_HOST = ")
    조각 = src[start:src.index("if __name__ == '__main__':", start)]
    ns = {"os": os, "base_dir": ROOT, "_tr": lambda text: text}   # 화면 밖 창 번역(main_app 머리의 _tr) - 발췌에는 없다
    exec(compile(조각, "main_app.py(발췌)", "exec"), ns)
    return ns


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_아무도_안_쓰는_포트는_자리를_잡을_수_있다():
    ns = _startup_helpers()
    sock = ns["_claim_port"](_free_port())
    try:
        assert sock is not None
    finally:
        if sock:
            sock.close()


def test_남이_듣고_있는_포트는_뺏지_않는다():
    """여기서 뺏어버리면 사용자가 쓰던 다른 프로그램의 연결이 끊긴다.

    Windows에서는 SO_REUSEADDR을 켜면 실제로 뺏을 수 있으므로 일부러 켜지 않는다.
    """
    ns = _startup_helpers()

    class 남의핸들러(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(404)
            self.end_headers()

        def log_message(self, *a):
            pass

    port = _free_port()
    남의서버 = http.server.HTTPServer(("127.0.0.1", port), 남의핸들러)
    threading.Thread(target=남의서버.serve_forever, daemon=True).start()
    try:
        for _ in range(30):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
                break
            except OSError:
                time.sleep(0.05)
        sock = ns["_claim_port"](port)
        assert sock is None, "남이 사용하는 포트를 뺏었다"
    finally:
        남의서버.shutdown()


def test_창을_열기_전에_자기_서버가_대답하는지_확인한다():
    """예전에는 0.5초만 자고 창을 열었다. 느린 PC와 exe 첫 실행에서 빈 화면이 떴다."""
    ns = _startup_helpers()
    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_test_guard_")
    sys.path.insert(0, ROOT)
    import uvicorn
    import backend.server as srv

    port = _free_port()
    config = uvicorn.Config(srv.app, host="127.0.0.1", port=port, log_level="critical")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        ns["APP_URL"] = f"http://127.0.0.1:{port}"
        assert ns["_wait_for_our_server"](deadline_seconds=25.0) is True
    finally:
        # 이 서버를 켜둔 채로 두면, 프로세스 안의 다른 시험 파일이 engine 같은 전역 상태를
        # 잠깐 바꿔치기하는 순간(test_lifecycle_boundaries.py) 이 배경 서버가 그 틈에 요청을
        # 처리하다 엉뚱하게 실패한다 - 실제로 그렇게 걸려서 넣은 정리 단계다.
        server.should_exit = True
        thread.join(timeout=10)


def test_서버가_안_뜨면_영원히_기다리지_않는다():
    ns = _startup_helpers()
    ns["APP_URL"] = f"http://127.0.0.1:{_free_port()}"   # 아무도 없는 곳
    시작 = time.monotonic()
    결과 = ns["_wait_for_our_server"](deadline_seconds=1.0)
    걸린시간 = time.monotonic() - 시작
    assert 결과 is False, "없는 서버를 준비됐다고 판단했다"
    assert 걸린시간 < 10, f"정해둔 시간을 넘겨 대기했다: {걸린시간:.1f}초"


def test_에이전트가_띄운_프로세스는_오류창을_띄우지_않는다():
    """에이전트는 이미 떠 있는지 확인한 뒤 실행하지만 두 요청이 겹치면 진 쪽이
    시작을 포기한다. 그때 사용자가 부르지도 않은 오류창이 화면에 뜨면 안 된다."""
    import ctypes
    ns = _startup_helpers()
    불림 = []
    진짜 = ctypes.windll.user32.MessageBoxW
    ctypes.windll.user32.MessageBoxW = lambda hwnd, text, title, flags: 불림.append(title)
    try:
        os.environ.pop("ORNEL_LAUNCHED_BY_AGENT", None)
        ns["_fatal"]("제목", "내용")
        assert len(불림) == 1, "사용자가 직접 실행했을 때는 이유를 알려줘야 한다"

        불림.clear()
        os.environ["ORNEL_LAUNCHED_BY_AGENT"] = "1"
        ns["_fatal"]("제목", "내용")
        assert 불림 == [], "에이전트가 백그라운드로 표시한 프로세스가 오류창을 표시했다"
    finally:
        ctypes.windll.user32.MessageBoxW = 진짜
        os.environ.pop("ORNEL_LAUNCHED_BY_AGENT", None)


def test_시작실패와_창없는_진단_진입점이_연결돼있다():
    src = io.open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    assert "sys.excepthook = _startup_exception_hook" in src
    assert "diagnostics.write_startup_failure(" in src
    assert "sys.argv[1] == '--diagnostics'" in src
    assert "extra_text_files={'selftest.txt': _selftest_text}" in src
    assert "write_diagnostic_bundle_file(" in src


def test_자가진단이_QR과_바코드도_확인한다():
    """cv2.barcode는 파일이 아니라 네이티브 확장이 실행 중에 등록하는 모듈이라, 소스에서는
    되는데 포장한 뒤 빠질 수 있다. 그러면 사용자는 "QR을 못 읽는다"만 보고 원인을 모른다.

    자가진단은 **묶은 실행 파일 안에서** 도는 유일한 검사라 여기서 잡아야 한다."""
    import io
    source = io.open("main_app.py", encoding="utf-8").read()
    assert '_check("QR·바코드 읽기"' in source, "자가진단에 QR/바코드 항목이 없습니다."
    # 있는지만 보지 말고 **실제로 만들어 다시 읽어야** 한다 - import가 되는 것과
    # 동작하는 것은 다르다(OCR 항목이 같은 이유로 글자를 그려 읽어본다).
    start = source.index("def _codes():")
    body = source[start:source.index('_check("QR·바코드 읽기"')]
    assert "QRCodeEncoder" in body and "detectAndDecode" in body, body[:400]
    assert "barcode.BarcodeDetector" in body, "바코드 감지기를 확인하지 않습니다."
