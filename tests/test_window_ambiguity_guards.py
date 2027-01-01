# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 제목이 여러 창에 맞을 때, **좌표를 굳히는 자리**가 조용히 하나를 고르지 않는가.

창 바인딩이 켜진 사이클에서 좌표는 "창 왼쪽 위 기준"으로 저장된다. 그 원점을 어느 창에서
읽느냐가 곧 그 좌표의 뜻이다. 제목에 맞는 창이 둘이면 맨 앞 창을 쓰게 되는데, 어느 쪽이
맨 앞인지는 그때그때 달라진다.

두 자리는 답이 다르다:

  - **F8 좌표 잡기**: 사용자가 그 창을 보며 누르므로 맨 앞이 곧 그 창일 가능성이 높다.
    맨 앞 창으로 잡되 **알린다** - 아니었다면 그 좌표는 엉뚱한 원점으로 영구히 굳는다.
  - **기존 액션 일괄 변환**: 버튼 하나로 사이클의 좌표를 전부 다시 계산해 저장한다.
    사용자가 대상 창을 보고 있지도 않아 "맨 앞"이라는 근거가 없고, 잘못 굳으면 되돌릴
    길은 실행 취소뿐이다. 그래서 **거절한다** - 제목을 좁히면 바로 풀린다.
"""
import os
import sys
import tempfile


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    return srv


_바인딩 = {"enabled": True, "title_pattern": "메모장", "process_name": "",
          "align_enabled": False, "align_x": 0, "align_y": 0,
          "align_width": 1280, "align_height": 720}


def _창(hwnd, title):
    return {"hwnd": hwnd, "title": title, "process_name": "notepad.exe", "pid": 1}


class _창흉내:
    """창을 만지는 호출을 흉내낸다. 이 시험이 보는 것은 '여럿일 때 무엇을 하는가'다."""

    def __init__(self, srv, 창들):
        self.srv = srv
        self.창들 = 창들
        self.말한것 = []

    def __enter__(self):
        wu = self.srv.window_utils
        self._원래 = {이름: getattr(wu, 이름) for 이름 in
                    ("find_windows", "get_client_rect_on_screen")}
        wu.find_windows = lambda *a, **k: list(self.창들)
        wu.get_client_rect_on_screen = lambda _hwnd: (100, 50, 900, 650)
        self._원래상태 = self.srv.broadcast_status
        self.srv.broadcast_status = lambda m, *a, **k: self.말한것.append(str(m))
        return self

    def __exit__(self, *exc):
        for 이름, 원래 in self._원래.items():
            setattr(self.srv.window_utils, 이름, 원래)
        self.srv.broadcast_status = self._원래상태
        return False


# ── F8 좌표 잡기: 맨 앞 창으로 잡되 알린다 ──────────────────────────────
def _캡처판(srv):
    srv.engine.cycles = [{"name": "사이클1", "actions": [],
                          "window_binding": dict(_바인딩)}]
    srv.engine.current_cycle_idx = 0


def test_창이_여럿이면_좌표를_잡되_알린다():
    srv = _srv()
    _캡처판(srv)
    with _창흉내(srv, [_창(1, "가 - 메모장"), _창(2, "나 - 메모장")]) as 흉내:
        stored, space = srv._resolve_capture_coord_space(300, 200)
    assert space == "relative" and stored == (200, 150), (stored, space)
    안내 = [m for m in 흉내.말한것 if "맞는 창이" in m]
    assert 안내, 흉내.말한것
    assert "가 - 메모장" in 안내[0], "어느 창들인지 안 알려줍니다"


def test_창이_하나면_아무_말도_안_한다():
    srv = _srv()
    _캡처판(srv)
    with _창흉내(srv, [_창(1, "가 - 메모장")]) as 흉내:
        stored, space = srv._resolve_capture_coord_space(300, 200)
    assert (stored, space) == ((200, 150), "relative")
    assert not [m for m in 흉내.말한것 if "맞는 창이" in m], 흉내.말한것


def test_창이_없으면_예전처럼_캡처를_막는다():
    """절대 좌표로 조용히 저장하면 바인딩의 보장이 깨진다."""
    srv = _srv()
    _캡처판(srv)
    with _창흉내(srv, []):
        assert srv._resolve_capture_coord_space(300, 200) == (None, None)


def test_창이_최소화돼_있으면_좌표를_잡지도_변환하지도_않는다(monkeypatch):
    """최소화된 창의 자리는 (-32000, -32000)이다. 그대로 빼면 좌표가 32000씩 틀어진 채 저장됐다."""
    srv = _srv()
    aid = _변환판(srv)
    monkeypatch.setattr(srv.window_utils, "is_minimized", lambda _hwnd: True)
    with _창흉내(srv, [_창(1, "가 - 메모장")]) as 흉내:
        srv.window_utils.get_client_rect_on_screen = lambda _hwnd: (-32000, -32000, -32000, -32000)
        assert srv._resolve_capture_coord_space(300, 200) == (None, None)
        srv._capture_blocked_status()
        out = srv.convert_cycle_to_relative(srv.ConvertToRelativeRequest(cycle_index=0))
    assert "최소화" in 흉내.말한것[-1]
    assert out["status"] == "error" and "최소화" in out["message"], out
    assert [list(c) for c in srv.engine.actions[aid]["coords"]] == [[300, 200]]
    assert srv.engine.actions[aid].get("coord_space") != "relative"


def test_바인딩이_꺼져_있으면_절대_좌표_그대로다():
    srv = _srv()
    srv.engine.cycles = [{"name": "사이클1", "actions": []}]
    srv.engine.current_cycle_idx = 0
    with _창흉내(srv, [_창(1, "가 - 메모장"), _창(2, "나 - 메모장")]) as 흉내:
        assert srv._resolve_capture_coord_space(300, 200) == ((300, 200), "absolute")
    assert not 흉내.말한것


# ── 일괄 변환: 거절한다 ─────────────────────────────────────────────────
def _변환판(srv):
    aid = srv.engine._create_action_entry("single", [(300, 200)])
    srv.engine.cycles = [{"name": "사이클1", "actions": [{"action_id": aid}],
                          "window_binding": dict(_바인딩)}]
    srv.engine.current_cycle_idx = 0
    return aid


def test_창이_여럿이면_일괄_변환을_거절한다():
    srv = _srv()
    aid = _변환판(srv)
    with _창흉내(srv, [_창(1, "가 - 메모장"), _창(2, "나 - 메모장")]):
        out = srv.convert_cycle_to_relative(srv.ConvertToRelativeRequest(cycle_index=0))
    assert out.get("status") == "error", out
    assert "2개" in out.get("message", ""), out
    좌표 = [list(c) for c in srv.engine.actions[aid]["coords"]]
    assert 좌표 == [[300, 200]], "거절했는데 좌표가 변경됐습니다"
    assert srv.engine.actions[aid].get("coord_space") != "relative"


def test_창이_하나면_일괄_변환이_통한다():
    """검사를 더했다고 평범한 변환까지 막히면 안 된다."""
    srv = _srv()
    aid = _변환판(srv)
    with _창흉내(srv, [_창(1, "가 - 메모장")]):
        out = srv.convert_cycle_to_relative(srv.ConvertToRelativeRequest(cycle_index=0))
    assert out.get("status") != "error", out
    assert srv.engine.actions[aid].get("coord_space") == "relative"
    assert [list(c) for c in srv.engine.actions[aid]["coords"]] == [[200, 150]]


# ── 녹화 시작 시 기준 잡기: 알리고 계속 ────────────────────────────────
def test_녹화_기준_창이_여럿이면_알린다():
    """녹화는 좌표를 통째로 굳힌다. 기준 창을 잘못 잡으면 이번 녹화 전체가 어긋나고,
    그건 다시 녹화하는 수밖에 없다."""
    import macro_core
    engine = macro_core.MacroEngine()
    말한것 = []
    engine.update_status = lambda m: 말한것.append(str(m))
    engine._log_and_notify = lambda *a, **k: None
    engine.cycles = [{"name": "사이클1", "actions": [], "window_binding": dict(_바인딩)}]
    engine.current_cycle_idx = 0

    wu = macro_core.window_utils
    원래 = {이름: getattr(wu, 이름) for 이름 in
           ("find_windows", "get_client_rect_on_screen")}
    wu.find_windows = lambda *a, **k: [_창(1, "가 - 메모장"), _창(2, "나 - 메모장")]
    wu.get_client_rect_on_screen = lambda _hwnd: (100, 50, 900, 650)
    try:
        원점 = engine._current_cycle_record_origin()
    finally:
        for 이름, 값 in 원래.items():
            setattr(wu, 이름, 값)

    assert 원점 == (100, 50), 원점          # 막지는 않는다
    안내 = [m for m in 말한것 if "맞는 창이" in m]
    assert 안내, 말한것
    assert "가 - 메모장" in 안내[0], 안내[0]


def test_녹화_기준_창이_하나면_조용하다():
    import macro_core
    engine = macro_core.MacroEngine()
    말한것 = []
    engine.update_status = lambda m: 말한것.append(str(m))
    engine._log_and_notify = lambda *a, **k: None
    engine.cycles = [{"name": "사이클1", "actions": [], "window_binding": dict(_바인딩)}]
    engine.current_cycle_idx = 0

    wu = macro_core.window_utils
    원래 = {이름: getattr(wu, 이름) for 이름 in
           ("find_windows", "get_client_rect_on_screen")}
    wu.find_windows = lambda *a, **k: [_창(1, "가 - 메모장")]
    wu.get_client_rect_on_screen = lambda _hwnd: (100, 50, 900, 650)
    try:
        원점 = engine._current_cycle_record_origin()
    finally:
        for 이름, 값 in 원래.items():
            setattr(wu, 이름, 값)

    assert 원점 == (100, 50)
    assert not [m for m in 말한것 if "맞는 창이" in m], 말한것


def test_네_자리가_같은_도우미를_쓴다():
    """같은 빠짐을 네 곳에서 따로 고치면 반드시 하나가 남는다(실제로 그랬다)."""
    import macro_core
    import backend.server as srv
    assert srv._matching_windows is macro_core.windows_matching_binding
    assert srv._ambiguous_window_message is macro_core.ambiguous_window_note

    소스 = open(os.path.join(os.getcwd(), "macro_core.py"), encoding="utf-8").read()
    for 함수 in ("_bind_cycle_window", "_current_cycle_record_origin"):
        시작 = 소스.index("def %s(self" % 함수)
        끝 = 소스.index("\n    def ", 시작 + 1)
        본문 = 소스[시작:끝]
        assert "windows_matching_binding" in 본문, (
            "%s이(가) 창을 따로 찾습니다 - 도우미를 사용하세요" % 함수)


# ── 자동 정렬 실패: 알리고 계속 ─────────────────────────────────────────
def _정렬판(정렬결과):
    """자동 정렬을 켠 바인딩으로 사이클을 묶어 본다."""
    import macro_core
    engine = macro_core.MacroEngine()
    말한것 = []
    engine.update_status = lambda *_a, **_k: None
    engine._log_and_notify = lambda msg, *a, **k: 말한것.append(str(msg))
    engine.is_running = True

    wb = dict(_바인딩)
    wb.update(align_enabled=True, align_x=10, align_y=20,
              align_width=800, align_height=600)

    wu = macro_core.window_utils
    원래 = {이름: getattr(wu, 이름) for 이름 in
           ("find_windows", "get_client_rect_on_screen", "is_minimized", "align_window")}
    wu.find_windows = lambda *a, **k: [_창(1, "가 - 메모장")]
    wu.get_client_rect_on_screen = lambda _hwnd: (10, 20, 810, 620)
    wu.is_minimized = lambda _hwnd: False
    wu.align_window = lambda *a, **k: 정렬결과
    try:
        engine._bind_cycle_window({"name": "c", "window_binding": wb})
    finally:
        for 이름, 값 in 원래.items():
            setattr(wu, 이름, 값)
    return engine, 말한것


def test_자동_정렬이_실패하면_알린다():
    """사용자가 정렬을 켜는 이유가 "좌표를 잡았을 때와 같은 크기로 고정"이다.
    창이 안 옮겨졌는데 그대로 가면 창 안의 버튼 위치가 달라져 엉뚱한 곳을 누른다."""
    engine, 말한것 = _정렬판(False)
    안내 = [m for m in 말한것 if "정렬" in m]
    assert 안내, 말한것
    assert "어긋날 수 있습니다" in 안내[0], 안내[0]
    assert engine.last_failure, "실패 기록이 없습니다"
    assert engine.last_failure["kind"] == "window_align_failed"


def test_자동_정렬이_실패해도_멈추지는_않는다():
    """창은 있고 원점도 읽히므로 통째로 어긋나지는 않는다."""
    engine, _말 = _정렬판(False)
    assert engine.is_running is True
    assert engine._current_bound_window_rect == (10, 20, 810, 620)


def test_자동_정렬이_되면_아무_말도_안_한다():
    engine, 말한것 = _정렬판(True)
    assert not [m for m in 말한것 if "정렬" in m], 말한것
    assert engine.is_running is True


# ── 최소화 창 복원 실패: 멈춘다 ─────────────────────────────────────────
def _최소화판(복원후에도_최소화):
    """최소화된 창을 복원해 보는 상황. 복원이 안 되면 쓰레기 좌표가 나온다."""
    import macro_core
    engine = macro_core.MacroEngine()
    말한것 = []
    engine.update_status = lambda m: 말한것.append(str(m))
    engine._log_and_notify = lambda *a, **k: None
    engine.is_running = True

    호출 = {"복원": 0}
    wu = macro_core.window_utils
    원래 = {이름: getattr(wu, 이름) for 이름 in
           ("find_windows", "get_client_rect_on_screen", "is_minimized",
            "restore_window", "align_window")}
    wu.find_windows = lambda *a, **k: [_창(1, "가 - 메모장")]
    # 최소화된 창의 클라이언트 rect는 이런 쓰레기값이다 - 참으로 평가된다.
    wu.get_client_rect_on_screen = lambda _hwnd: (
        (-32000, -32000, -31800, -31900) if 복원후에도_최소화 else (10, 20, 810, 620))
    호출목록 = []

    def _최소화인가(_hwnd):
        호출목록.append(1)
        if len(호출목록) == 1:
            return True                       # 처음엔 최소화 상태
        return 복원후에도_최소화               # 복원 뒤에도 그대로인가

    wu.is_minimized = _최소화인가
    wu.restore_window = lambda _hwnd: 호출.__setitem__("복원", 호출["복원"] + 1) or True
    wu.align_window = lambda *a, **k: True
    터짐 = None
    try:
        engine._bind_cycle_window({"name": "c", "window_binding": dict(_바인딩)})
    except Exception as exc:
        터짐 = exc
    finally:
        for 이름, 값 in 원래.items():
            setattr(wu, 이름, 값)
    return engine, 말한것, 호출, 터짐


def test_복원이_안_되면_멈춘다():
    """최소화 상태의 좌표는 (-32000,-32000) 근처 쓰레기값인데 그것도 엄연한 좌표라
    "못 읽었다" 검사를 통과한다. 그대로 가면 모든 클릭이 화면 밖으로 날아간다."""
    engine, 말한것, 호출, 터짐 = _최소화판(복원후에도_최소화=True)
    assert 호출["복원"] == 1, "복원을 시도하지도 않았습니다"
    assert engine.is_running is False, "쓰레기 좌표로 그대로 갔습니다"
    assert 터짐 is not None, "정지했다면서 예외로 빠져나오지 않았습니다"
    안내 = [m for m in 말한것 if "최소화" in m]
    assert 안내, 말한것
    assert engine.last_failure and engine.last_failure["kind"] == "window_restore_failed"


def test_복원이_되면_그대로_간다():
    engine, 말한것, 호출, 터짐 = _최소화판(복원후에도_최소화=False)
    assert 호출["복원"] == 1
    assert 터짐 is None, 터짐
    assert engine.is_running is True
    assert engine._current_bound_window_rect == (10, 20, 810, 620)
    assert not [m for m in 말한것 if "최소화" in m], 말한것


# ── 바인딩한 창이 없음: 멈추고 '실패'로 남긴다 ─────────────────────────────
def test_창이_없으면_멈추고_실패로_남긴다():
    """예전엔 멈추면서 실패를 기록하지 않아 실행 결과가 '완료'로 보였다(4.3 실물 확인에서 발견:
    AI 실행도 사람 실행도 아무것도 누르지 않은 실행을 성공으로 알았다)."""
    import macro_core
    engine = macro_core.MacroEngine()
    말한것 = []
    engine.update_status = lambda m: 말한것.append(str(m))
    engine._log_and_notify = lambda *a, **k: None
    engine.is_running = True
    wu = macro_core.window_utils
    원래 = wu.find_windows
    wu.find_windows = lambda *a, **k: []
    터짐 = None
    try:
        engine._bind_cycle_window({"name": "c", "window_binding": dict(_바인딩)})
    except Exception as exc:
        터짐 = exc
    finally:
        wu.find_windows = 원래
    assert 터짐 is not None and engine.is_running is False
    assert [m for m in 말한것 if "찾지 못해 정지합니다" in m], 말한것   # 2026-11-22 13차: '창 안에서' 창 'X'을(를) N초 동안 찾지 못해
    assert engine.last_failure and engine.last_failure["kind"] == "window_not_found"
