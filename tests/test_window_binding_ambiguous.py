# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 바인딩이 **여러 창에 맞을 때 알려주는가**.

창 바인딩이 있는 이유는 "엉뚱한 곳을 클릭하지 않는 보장"이다. 그런데 제목에 맞는 창이
둘 이상이면 말없이 **맨 앞 창**을 골랐다. 어느 쪽이 맨 앞인지는 그때그때 달라서, 같은
매크로가 실행마다 다른 창을 조작하게 된다 - 그 사이클의 **모든 좌표**가 이 선택에 걸려
있는데도 화면에는 아무 표시가 없었다.

프롬프트 전송은 같은 사정에서 아예 거절한다("어느 쪽인지 모르는 채로 쏘지 않는다").
여기서 거절하면 두 창이 잠깐 겹치는 평범한 경우에도 매크로가 멈추므로, 맨 앞 창으로
계속 가되 **조용히는 안 간다**.
"""
import macro_core
from macro_core import MacroEngine


def _engine(창들):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.말한것 = []
    engine._log_and_notify = lambda msg, *a, **k: engine.말한것.append(str(msg))
    engine.is_running = True

    # 진짜 창이 없으므로 창을 만지는 호출은 전부 흉내낸다. 이 시험이 보는 것은
    # "여럿일 때 무엇을 하는가"이지 창 조작 자체가 아니다.
    wu = macro_core.window_utils
    engine._원래 = {이름: getattr(wu, 이름) for 이름 in
                  ("find_windows", "is_minimized", "get_client_rect_on_screen")}
    wu.find_windows = lambda *a, **k: list(창들)
    wu.is_minimized = lambda _hwnd: False
    wu.get_client_rect_on_screen = lambda _hwnd: (0, 0, 800, 600)
    return engine


def _되돌리기(engine):
    for 이름, 원래 in engine._원래.items():
        setattr(macro_core.window_utils, 이름, 원래)


def _창(hwnd, title):
    return {"hwnd": hwnd, "title": title, "process_name": "notepad.exe", "pid": 1}


_바인딩 = {"enabled": True, "title_pattern": "메모장", "process_name": "",
          "align_enabled": False, "align_x": 0, "align_y": 0,
          "align_width": 1280, "align_height": 720}


def _묶기(engine, cycle):
    """창 크기 읽기는 진짜 창이 필요하므로, 그 뒤는 보지 않는다."""
    try:
        engine._bind_cycle_window(cycle)
    except Exception:
        pass


def test_맞는_창이_여럿이면_알린다():
    engine = _engine([_창(1, "가 - 메모장"), _창(2, "나 - 메모장")])
    try:
        _묶기(engine, {"name": "c", "window_binding": dict(_바인딩)})
    finally:
        _되돌리기(engine)
    안내 = [m for m in engine.말한것 if "맞는 창이" in m]
    assert 안내, engine.말한것
    assert "2개" in 안내[0], 안내[0]
    assert "가 - 메모장" in 안내[0], "어느 창들인지 안 알려줍니다"


def test_하나만_맞으면_아무_말도_안_한다():
    """없는 경고는 없느니만 못하다 - 사이클마다 뜨면 아무도 안 읽는다."""
    engine = _engine([_창(1, "가 - 메모장")])
    try:
        _묶기(engine, {"name": "c", "window_binding": dict(_바인딩)})
    finally:
        _되돌리기(engine)
    assert not [m for m in engine.말한것 if "맞는 창이" in m], engine.말한것


def test_맨_앞_창으로_계속_간다():
    """알리되 멈추지는 않는다 - 두 창이 잠깐 겹치는 평범한 경우까지 막으면 안 된다."""
    engine = _engine([_창(11, "가 - 메모장"), _창(22, "나 - 메모장")])
    try:
        _묶기(engine, {"name": "c", "window_binding": dict(_바인딩)})
    finally:
        _되돌리기(engine)
    assert engine.is_running, "여럿이라는 이유로 정지했습니다"


def test_창이_하나도_없으면_예전처럼_멈춘다():
    """이 기능의 존재 이유다 - 절대 좌표로 조용히 물러나지 않는다."""
    engine = _engine([])
    try:
        _묶기(engine, {"name": "c", "window_binding": dict(_바인딩)})
    finally:
        _되돌리기(engine)
    assert engine.is_running is False


def test_리허설에서는_창을_안_건드린다():
    engine = _engine([_창(1, "가 - 메모장"), _창(2, "나 - 메모장")])
    engine.dry_run = True
    try:
        _묶기(engine, {"name": "c", "window_binding": dict(_바인딩)})
    finally:
        _되돌리기(engine)
    assert not engine.말한것, engine.말한것
    assert engine._current_bound_hwnd is None
