# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""원격 알림이 **즉시 실패할 때** 사용자가 그걸 아는가.

알림은 데몬 스레드로 나가고 결과를 기다리지 않는다 - 느리거나 죽은 웹훅이 매크로를
멈춰 세우면 안 되기 때문이다. 그런데 기다리지 않는다는 것이 "결과를 모른 척한다"는
뜻은 아니다.

예전에는 전송 실패가 **콘솔에만** 찍혔다. 밀려서 건너뛴 알림은 따로 경고했지만
(test_notify_skip_is_visible), 그건 **느린** 실패의 증상이다. 웹훅이 곧바로 404를
돌려주는 경우 - 채널을 지웠거나 웹훅을 다시 발급했을 때, 텔레그램이 "chat not found"를
돌려줄 때 - 는 밀리지 않으니 그 경고조차 안 떴다. 실측: 5번 연속 실패, 안내 0건.

"밤새 돌리고 끝나면 알려줘"라고 걸어 둔 사람은 오지 않는 알림을 계속 기다린다.

진짜 네트워크는 안 쓴다 - 전송기를 가짜로 바꿔 끼운다.
"""
import os
import sys
import tempfile
import time


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    return srv


class _응답:
    def __init__(self, code, body=None):
        self.status_code = code
        self._body = body or {}

    def json(self):
        return self._body


def _설정(discord=True, telegram=False):
    return {
        "discord": {"enabled": discord,
                    "webhook_url": "https://discord.com/api/webhooks/123456789/"
                                   "abcdefghijklmnopqrstuvwxyz0123"},
        "telegram": {"enabled": telegram, "bot_token": "12345:ABCDEFGHIJKLMNOP",
                     "chat_id": "42"},
        "include_screenshot": False,
        "stall_watch": {"enabled": False},
    }


class _흉내:
    """전송기·설정·상태줄을 바꿔 끼우고, 채널별 기억도 비워 둔다(시험끼리 새지 않게)."""

    def __init__(self, 상태코드, 설정=None):
        self.상태코드 = 상태코드
        self.설정 = 설정 or _설정()
        self.보낸수 = 0
        self.말한것 = []

    def __enter__(self):
        self.srv = _srv()
        from backend import notifier
        self.notifier = notifier
        self._원래 = (notifier.requests.post, self.srv._load_notify_config,
                    self.srv.broadcast_status)
        # 고치기 전 코드에는 이 기억이 없다 - 그때도 시험이 "안 알린다"는 **진짜 이유로**
        # 실패하도록, 없으면 빈 것으로 본다(속성 오류로 실패하면 아무것도 증명 못 한다).
        self._기억 = getattr(self.srv, "_notify_failed_channels", {})
        self._원래기억 = dict(self._기억)
        self._기억.clear()

        def _post(url, **kw):
            self.보낸수 += 1
            code = self.상태코드 if not callable(self.상태코드) else self.상태코드()
            return _응답(code, {"ok": code == 200, "description": "chat not found"})

        notifier.requests.post = _post
        self.srv._load_notify_config = lambda: self.설정
        self.srv.broadcast_status = lambda m, *a, **k: self.말한것.append(str(m))
        return self

    def __exit__(self, *e):
        (self.notifier.requests.post, self.srv._load_notify_config,
         self.srv.broadcast_status) = self._원래
        self._기억.clear()
        self._기억.update(self._원래기억)
        return False

    def 기다린다(self, 보낸수, 제한=5.0):
        """전송은 데몬 스레드라 끝날 때까지 기다린다 - 고정 sleep 대신 조건으로."""
        끝 = time.monotonic() + 제한
        while time.monotonic() < 끝:
            if self.보낸수 >= 보낸수 and self.notifier._inflight == 0:
                return
            time.sleep(0.02)

    def 실패안내(self):
        return [m for m in self.말한것 if "알림을 전송하지 못했습니다" in m]


def test_웹훅이_즉시_실패하면_알려준다():
    with _흉내(404) as H:
        H.srv._send_notify_alert("백업 끝났습니다")
        H.기다린다(1)
    안내 = H.실패안내()
    assert 안내, "웹훅이 404를 돌려줬는데 아무 말도 안 했습니다 - 콘솔에만 찍힙니다"
    assert "Discord" in 안내[0], "어느 채널인지 안 알려줍니다: %s" % 안내[0]
    assert "404" in 안내[0], "무엇이 문제인지 안 알려줍니다: %s" % 안내[0]
    assert "테스트" in 안내[0], "무엇을 하면 되는지 안 알려줍니다: %s" % 안내[0]


def test_텔레그램_실패도_알려준다():
    with _흉내(400, _설정(discord=False, telegram=True)) as H:
        H.srv._send_notify_alert("끝났습니다")
        H.기다린다(1)
    안내 = H.실패안내()
    assert 안내 and "Telegram" in 안내[0] and "chat not found" in 안내[0], 안내


def test_계속_실패해도_한_번만_알린다():
    """죽은 웹훅은 알림마다 실패한다 - 매번 알리면 실행 로그가 그 한 줄로 덮인다."""
    with _흉내(404) as H:
        for i in range(5):
            H.srv._send_notify_alert("알림 %d" % i)
            H.기다린다(i + 1)
    assert len(H.실패안내()) == 1, H.실패안내()


def test_다시_성공하면_잊고_또_끊기면_다시_알린다():
    """한 번 알리고 영영 입을 닫으면, 나중에 또 끊겼을 때 사용자는 모른다."""
    차례 = iter([404, 204, 404])
    with _흉내(lambda: next(차례)) as H:
        H.srv._send_notify_alert("1")
        H.기다린다(1)
        H.srv._send_notify_alert("2")
        H.기다린다(2)
        H.srv._send_notify_alert("3")
        H.기다린다(3)
    assert len(H.실패안내()) == 2, "되살아났다 다시 끊긴 것을 못 알립니다: %s" % H.실패안내()


def test_성공하면_아무_말도_안_한다():
    """알림마다 한 줄씩 더 뜨면 실행 로그가 알림 이야기로 덮인다."""
    with _흉내(204) as H:
        H.srv._send_notify_alert("정상")
        H.기다린다(1)
    assert not H.실패안내(), H.말한것


def test_실패_안내에도_웹훅_토큰이_안_남는다():
    """이 안내는 화면과 로그로 간다 - 웹훅 URL은 그 자체가 비밀이다."""
    from backend import notifier

    def _터짐(url, **kw):
        raise ConnectionError("HTTPSConnectionPool(host='discord.com', port=443): "
                              "Max retries exceeded with url: /api/webhooks/123456789/"
                              "abcdefghijklmnopqrstuvwxyz0123")

    with _흉내(204) as H:
        notifier.requests.post = _터짐
        H.srv._send_notify_alert("x")
        끝 = time.monotonic() + 5
        while time.monotonic() < 끝 and not H.실패안내():
            time.sleep(0.02)
    안내 = H.실패안내()
    assert 안내, "예외로 실패했는데 아무 말도 안 했습니다"
    assert "abcdefghijklmnopqrstuvwxyz0123" not in 안내[0], "웹훅 토큰이 남았습니다: %s" % 안내[0]


def test_보고가_터져도_알림_스레드는_안_죽는다():
    """알림 결과를 알리다 예외가 나서 슬롯을 못 돌려주면, 세 번 뒤로 모든 알림이 막힌다."""
    from backend import notifier
    with _흉내(204) as H:
        def _터지는보고(results):
            raise RuntimeError("일부러")
        for _ in range(4):
            notifier.send_all_configured_alerts(H.설정, "x", on_results=_터지는보고)
            H.기다린다(H.보낸수 + 1)
        assert notifier._inflight == 0, "보고 예외 때문에 슬롯이 새고 있습니다: %d" % notifier._inflight
