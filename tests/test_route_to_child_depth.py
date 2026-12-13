# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""배경 입력이 **두 겹 안쪽 컨트롤**까지 닿는가.

배경 입력은 "이 창의 (x, y)를 눌러라"를 창 메시지로 보낸다. 그런데 어느 창에 보낼지
고르는 RealChildWindowFromPoint는 문서대로 **바로 아래 자식까지만** 찾는다.

창 > 패널 > 버튼처럼 컨트롤이 두 겹 안쪽에 있는 앱은 흔하다(WinForms 중첩 Panel, MFC
그룹 박스, 델파이 TPanel 안 TButton). 그때 클릭은 중간 패널이 삼켜서 버튼은 눌린 줄도
모른다. 배경 입력은 커서가 안 움직이니 **사용자에게는 "아무 일도 안 일어난다"로만
보이고**, 어디서 막혔는지 알 길이 없다.

실물 창을 띄워 확인하는 것이 가장 확실하지만 시험이 화면에 의존하게 되므로, 여기서는
창 API를 흉내내서 **길 고르는 규칙만** 잡는다. 실물 확인은 개발 중 하네스로 따로 한다.
"""
import window_utils


class _가짜창들:
    """hwnd를 정수로 쓰는 작은 창 나무. 각 창은 (부모, 화면기준 원점)만 갖는다."""

    def __init__(self, 관계, 원점):
        self.관계 = 관계          # {자식: 부모}
        self.원점 = 원점          # {hwnd: (left, top)} 화면 기준 client 원점
        self.자식찾기호출 = 0

    def client_to_screen(self, hwnd, p):
        l, t = self.원점[hwnd]
        p.x += l
        p.y += t

    def screen_to_client(self, hwnd, p):
        l, t = self.원점[hwnd]
        p.x -= l
        p.y -= t

    def real_child(self, hwnd, p):
        """그 점을 품은 **바로 아래** 자식 하나. 없으면 hwnd 자신 (Win32와 같은 규약)."""
        self.자식찾기호출 += 1
        sx, sy = self.원점[hwnd][0] + p.x, self.원점[hwnd][1] + p.y
        for 자식, 부모 in self.관계.items():
            if 부모 != hwnd:
                continue
            l, t = self.원점[자식]
            if l <= sx < l + 200 and t <= sy < t + 200:
                return 자식
        return hwnd


class _붙이기:
    def __init__(self, 창들):
        self.창들 = 창들

    def __enter__(self):
        import ctypes
        self._원래 = window_utils.user32
        창들 = self.창들

        class _흉내:
            @staticmethod
            def ClientToScreen(h, ref):
                창들.client_to_screen(int(h), ref._obj)

            @staticmethod
            def ScreenToClient(h, ref):
                창들.screen_to_client(int(h), ref._obj)

            @staticmethod
            def RealChildWindowFromPoint(h, p):
                return 창들.real_child(int(h), p)

        # byref로 넘어온 POINT를 읽으려면 _obj가 필요하다 - ctypes.byref가 그걸 준다.
        window_utils.user32 = _흉내
        return self

    def __exit__(self, *e):
        window_utils.user32 = self._원래
        return False


def _길찾기(관계, 원점, 시작, 점):
    with _붙이기(_가짜창들(관계, 원점)):
        return window_utils._route_to_child(시작, *점)


def test_두_겹_안쪽_컨트롤까지_내려간다():
    """한 겹만 내려가면 중간 패널이 클릭을 삼켜 버튼은 눌린 줄도 모른다."""
    관계 = {2: 1, 3: 2}                      # 창(1) > 패널(2) > 버튼(3)
    원점 = {1: (100, 100), 2: (140, 140), 3: (200, 190)}
    대상, x, y = _길찾기(관계, 원점, 1, (120, 100))   # 화면 (220, 200) = 버튼 안
    assert 대상 == 3, "가장 안쪽 버튼(3)이 아니라 %s로 갔습니다" % 대상
    assert (x, y) == (20, 10), "버튼 기준 좌표가 틀립니다: %s" % ((x, y),)


def test_자식이_없으면_창_자신에게_그대로_간다():
    """평면 앱에서는 동작이 한 톨도 바뀌면 안 된다 - 지금 잘 되는 앱들이 여기 속한다."""
    대상, x, y = _길찾기({}, {1: (100, 100)}, 1, (150, 200))
    assert 대상 == 1
    assert (x, y) == (150, 200)


def test_한_겹만_있으면_예전과_같다():
    """메모장처럼 에디트 컨트롤이 바로 아래 있는 앱."""
    관계 = {2: 1}
    원점 = {1: (100, 100), 2: (110, 130)}
    대상, x, y = _길찾기(관계, 원점, 1, (30, 40))     # 화면 (130, 140)
    assert 대상 == 2
    assert (x, y) == (20, 10)


def test_끝없이_내려가지_않는다():
    """자기 자신을 자식으로 돌려주는 컨트롤을 만나도 매크로가 그 자리에 갇히면 안 된다."""
    창들 = _가짜창들({}, {1: (0, 0), 2: (0, 0)})
    창들.real_child = lambda h, p: 2 if int(h) == 1 else 1   # 1↔2 무한 왕복
    with _붙이기(창들):
        window_utils._route_to_child(1, 10, 10)
    assert 창들.자식찾기호출 <= window_utils.ROUTE_MAX_DEPTH + 1, (
        "깊이 제한이 안 걸립니다 (%d번 불렀습니다)" % 창들.자식찾기호출)


def test_hwnd가_없으면_좌표를_그대로_돌려준다():
    대상, x, y = window_utils._route_to_child(0, 7, 9)
    assert (대상, x, y) == (0, 7, 9)
