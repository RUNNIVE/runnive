# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""알림이 **밀려서 건너뛰어진 것**을 사용자가 아는가.

원격 알림(디스코드·텔레그램)은 데몬 스레드로 나간다 - 느리거나 죽은 웹훅이 매크로를
멈춰 세우면 안 되기 때문이다. 대신 앞선 전송이 세 건 밀려 있으면 그 다음 알림은
건너뛴다.

그런데 건너뛴 사실이 **콘솔에만** 찍혔다. 알림이 밀리는 것은 웹훅이 느리거나 죽었을
때뿐인데 하필 그때가 알림이 가장 필요한 순간이다 - "밤새 돌리고 끝나면 알려줘"라고
걸어 둔 사람은 오지 않는 알림을 계속 기다리게 된다.

매크로를 멈추지는 않는다. 알림 하나 때문에 자동화를 세울 일은 아니다.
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


class _보내기흉내:
    """notifier.send_all_configured_alerts의 반환값만 바꿔치기한다."""

    def __init__(self, srv, 결과):
        self.srv = srv
        self.결과 = 결과
        self.말한것 = []
        self.받은문구 = []

    def __enter__(self):
        self._원래보내기 = self.srv.notifier.send_all_configured_alerts
        self._원래상태 = self.srv.broadcast_status
        self.srv.notifier.send_all_configured_alerts = (
            lambda config, message, **_: (self.받은문구.append(str(message)), self.결과)[1])
        self.srv.broadcast_status = lambda m, *a, **k: self.말한것.append(str(m))
        return self

    def __exit__(self, *exc):
        self.srv.notifier.send_all_configured_alerts = self._원래보내기
        self.srv.broadcast_status = self._원래상태
        return False


def test_밀려서_건너뛰면_알려준다():
    srv = _srv()
    with _보내기흉내(srv, False) as 흉내:
        srv._send_notify_alert("백업 끝났습니다")
    안내 = [m for m in 흉내.말한것 if "건너뛰" in m]
    assert 안내, 흉내.말한것
    assert "웹훅" in 안내[0], "무엇을 확인해야 하는지 안 알려줍니다"


def test_잘_보냈으면_아무_말도_안_한다():
    """알림마다 한 줄씩 더 뜨면 실행 로그가 알림 이야기로 덮인다."""
    srv = _srv()
    with _보내기흉내(srv, True) as 흉내:
        srv._send_notify_alert("백업 끝났습니다")
    assert not [m for m in 흉내.말한것 if "건너뛰" in m], 흉내.말한것


def test_건너뛰어도_매크로를_멈추지_않는다():
    """알림 하나 때문에 자동화를 세울 일은 아니다."""
    srv = _srv()
    srv.engine.is_running = True
    try:
        with _보내기흉내(srv, False):
            srv._send_notify_alert("백업 끝났습니다")   # 예외가 나면 여기서 터진다
        assert srv.engine.is_running is True
    finally:
        srv.engine.is_running = False


def test_보내는_문구는_여전히_가려서_나간다():
    """이 경로는 PC 밖으로 나가는 출구다 - 안내를 더하면서 그 그물을 건드리면 안 된다."""
    srv = _srv()
    srv.credentials.set("시험용토큰", "S3cret-값-abc")
    try:
        with _보내기흉내(srv, True) as 흉내:
            srv._send_notify_alert("토큰: S3cret-값-abc")
        assert 흉내.받은문구, "아무것도 전송하지 않았습니다 - 시험이 헛돕니다"
        assert "S3cret-값-abc" not in 흉내.받은문구[0], 흉내.받은문구[0]
    finally:
        srv.credentials.delete("시험용토큰")
