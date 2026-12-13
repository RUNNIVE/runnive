# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔎 대상 탐색기 - "거기에 무엇이 있는가"를 한 번에 모아 보여준다.

좌표 편집기가 "어디인가?"를 다룬다면 이쪽은 그 자리에 있는 것의 정체를 다룬다. 자동화가
실패했을 때 사용자가 알아야 하는 것은 좌표가 아니라 **창 제목이 바뀐 것인지, 컨트롤이
다른 것인지, 색이 달라진 것인지**다.

새로 만든 것이 거의 없다는 점이 중요하다 - 창 정보·화면 캡처·OCR은 이미 다 있었고
서로 이어져 있지 않았을 뿐이다. 그래서 시험도 "이어져 있는가"를 본다.
"""
import os
import sys
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))
sys.path.insert(0, os.getcwd())

import window_utils


# ── 창/컨트롤 조회 ────────────────────────────────────────────────────────────

def test_없는_창을_물어도_터지지_않는다():
    """탐색기는 마우스를 따라 400ms마다 돈다. 빈 화면이나 사라진 창을 만나는 것은
    예외 상황이 아니라 기본 상황이다."""
    assert window_utils.window_class(0) == ""
    assert window_utils.close_window(0) is False
    assert window_utils.get_window_info(0) is None


def test_컨트롤_조회는_최상위로_올라가지_않는다():
    """window_from_point는 일부러 최상위 창까지 올라간다(창 선택 플로우). 탐색기는 반대로
    '그 자리에 실제로 뭐가 있는지'를 봐야 하므로 올라가면 안 된다."""
    import inspect
    source = inspect.getsource(window_utils.control_from_point)
    assert "GetAncestor" not in source, "컨트롤 조회가 최상위 창으로 올라가고 있다"
    assert "WindowFromPoint" in source


def test_클래스이름_조회에_시그니처가_선언돼_있다():
    """64비트에서 HWND/문자열 인자를 선언하지 않으면 조용히 잘린다.
    이 모듈이 모든 함수의 argtypes를 명시하는 이유다."""
    assert window_utils.user32.GetClassNameW.argtypes is not None
    assert window_utils.user32.GetWindowRect.argtypes is not None
    assert window_utils.user32.GetForegroundWindow.restype is not None


# ── 엔드포인트가 조각들을 이어붙이는가 ───────────────────────────────────────

def test_한_지점_조사가_창_컨트롤_픽셀_글자를_모두_모은다():
    import backend.server as srv

    class _FakeImage:
        width = 200
        height = 100
        def convert(self, mode): return self
        def getpixel(self, xy): return (18, 52, 86)
        def crop(self, box): return self

    saved_grab = srv.engine
    try:
        class _Eng:
            def _grab_screen(self): return (_FakeImage(), 0, 0)
        srv.engine = _Eng()
        result = srv.inspect_point(x=10, y=10, ocr=False)
    finally:
        srv.engine = saved_grab

    assert result["status"] == "ok"
    assert result["point"] == {"x": 10, "y": 10}
    assert result["pixel"]["hex"] == "#123456", result.get("pixel")
    # 창/컨트롤 키는 실제 화면 상태에 따라 없을 수 있지만, 오류로 죽으면 안 된다.
    assert "window_error" not in result, result.get("window_error")
    assert "screen_error" not in result, result.get("screen_error")


def test_좌표를_안_주면_마우스_위치를_쓴다():
    """브라우저는 자기 창 밖의 포인터를 볼 수 없다. 서버가 읽어줘야 탐색기가 성립한다."""
    import inspect
    import backend.server as srv
    source = inspect.getsource(srv.inspect_point)
    assert "mouse.get_position" in source, source
    assert "x is None or y is None" in source


def test_화면을_한_번만_캡처한다():
    """픽셀과 OCR에 각각 캡처하면 400ms마다 화면을 두 번 찍는다."""
    import inspect
    import backend.server as srv
    source = inspect.getsource(srv.inspect_point)
    assert source.count("_grab_screen()") == 1, "화면 캡처가 한 번이 아니다"


def test_F7이_전역_단축키로_등록된다():
    """사용자는 **다른 프로그램 위에** 마우스를 둔 채 F7을 누른다. 브라우저 keydown으로는
    잡을 수 없으므로 서버 훅이어야 하고, 화면에는 ui_command로 알려야 한다."""
    import backend.server as srv
    import inspect
    source = inspect.getsource(srv)
    assert "_add_app_hotkey('f7'" in source, "F7 전역 단축키가 없다"     # 쉬는 중엔 원시 입력도 받는다(4차 점검 B4)
    assert "inspector_freeze" in source
