# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""원격 알림이 비밀을 **PC 밖으로** 내보내지 않는가.

지금까지 가리기(scrub)는 로그·화면·진단 파일·실패 자료에 걸려 있었다. 원격
알림만 빠져 있었고, 하필 그것이 **집 밖으로 나가는** 유일한 출구다. 로그 유출은
이 PC 안에 머물지만, Discord/Telegram으로 나간 것은 남의 서버에 영구히 남는다.
"""
import os
import tempfile

from backend import notifier
from backend.credentials import CredentialStore
from macro_core import MacroEngine

SECRET = "S3cretPassw0rd-abc123"


# ── ① 알림 문구에 자격증명이 실려 나가던 것 ──────────────────────────────────
def test_알림_문구의_자격증명이_밖으로_나가지_않는다():
    """🔔 알림 액션의 문구는 _expand_placeholders를 거치므로 `${비밀:이름}`이 실제
    값으로 바뀐 뒤 전송 경로에 도착한다. 실측(고치기 전): 문구를
    "백업 끝났습니다. 토큰: ${비밀:회사토큰}"으로 두면 화면·로그에는 ●●●●로
    남는데 원격으로는 평문이 그대로 갔다."""
    import asyncio

    import backend.server as server
    if server.engine is None:
        asyncio.run(server.startup_event())

    sent = []
    original_send = notifier.send_all_configured_alerts
    notifier.send_all_configured_alerts = (
        # on_results 같은 선택 인자는 받아만 둔다 - 여기서 보는 것은 나가는 문구다.
        lambda config, message, **_: sent.append(message))
    server.credentials.set("시험용토큰", SECRET)
    try:
        server._send_notify_alert(f"백업 끝났습니다. 토큰: {SECRET}")
        assert sent, "아무것도 안 보냈습니다 - 시험이 헛돕니다"
        assert SECRET not in sent[0], f"평문이 밖으로 나갔습니다: {sent[0]}"

        sent.clear()
        server._send_notify_alert("평범한 알림입니다")
        assert sent[0] == "평범한 알림입니다", f"멀쩡한 문구가 망가졌습니다: {sent[0]}"
    finally:
        notifier.send_all_configured_alerts = original_send
        server.credentials.delete("시험용토큰")


def test_알림_액션이_비밀을_실제_값으로_바꿔_보낸다는_전제():
    """위 시험이 막는 것이 실제로 일어나는 일인지 확인한다. 여기서 `${비밀:...}`이
    안 풀린다면 위 시험은 아무것도 안 지키는 셈이다."""
    with tempfile.TemporaryDirectory() as folder:
        store = CredentialStore(os.path.join(folder, "credentials.json"))
        store.set("회사토큰", SECRET)
        outgoing = []
        engine = MacroEngine(update_status_callback=lambda _m: None)
        engine.secret_resolver = store.resolve
        engine.notify_alert_callback = lambda msg, *a, **k: outgoing.append(msg)
        engine._notify_action({
            "type": "notify", "name": "알림", "remote": True, "screenshot": False,
            "message": "토큰: ${비밀:회사토큰}",
        })
        assert outgoing and SECRET in outgoing[0], (
            "알림 액션이 ${비밀:...}을 실제 값으로 바꾸지 않습니다 - 그렇다면 "
            "_send_notify_alert의 가리기는 다른 경로를 막아야 합니다.")


# ── ② 전송 실패 문구에 웹훅 URL이 남던 것 ────────────────────────────────────
_WEBHOOK_TOKEN = "ZZsecretwebhooktokenZZ"
_WEBHOOK = f"https://discord.com/api/webhooks/123456789/{_WEBHOOK_TOKEN}"


def test_쪼개져_나온_URL도_가린다():
    """requests의 연결 오류는 host와 path를 **나눠서** 적는다:
        HTTPSConnectionPool(host='discord.com', port=443): ...
        with url: /api/webhooks/123456789/<웹훅토큰>
    그래서 전체 URL로만 replace하면 하나도 안 지워졌다. 웹훅 URL은 그 자체가
    비밀이라(아는 사람은 누구나 그 채널에 글을 쓸 수 있다) 노출되면 새로
    발급받아야 한다."""
    split_form = f"HTTPSConnectionPool(host='discord.com', port=443): Max retries " \
                 f"exceeded with url: /api/webhooks/123456789/{_WEBHOOK_TOKEN} (Caused by ...)"
    cleaned = notifier._scrub(split_form, _WEBHOOK)
    assert _WEBHOOK_TOKEN not in cleaned, f"웹훅 토큰이 남았습니다: {cleaned}"

    whole_form = f"Failed to establish a new connection to {_WEBHOOK}"
    assert _WEBHOOK_TOKEN not in notifier._scrub(whole_form, _WEBHOOK)

    trailing = _WEBHOOK + "/"
    assert _WEBHOOK_TOKEN not in notifier._scrub(
        f"with url: /api/webhooks/123456789/{_WEBHOOK_TOKEN}/ (x)", trailing)


def test_텔레그램_토큰도_계속_가린다():
    token = "8888888:ZZsecretbottokenZZ"
    text = f"HTTPSConnectionPool(host='api.telegram.org', port=443): url: /bot{token}/sendPhoto"
    assert "ZZsecretbottokenZZ" not in notifier._scrub(text, token)


def test_비밀이_없거나_짧으면_멀쩡한_문구를_망가뜨리지_않는다():
    assert notifier._scrub("그냥 오류입니다", None, "") == "그냥 오류입니다"
    # 짧은 경로 조각까지 가리면 오류 문구가 통째로 ***가 된다
    assert notifier._scrub("에러: /api/v1 호출 실패", "https://x.io/api") == "에러: /api/v1 호출 실패"


def test_긴_모양부터_지운다():
    """짧은 조각을 먼저 지우면, 그것을 품고 있던 긴 문자열이 더 이상 안 걸려
    나머지가 그대로 남는다."""
    forms = notifier._secret_forms(_WEBHOOK)
    assert forms == sorted(forms, key=len, reverse=True), forms
    assert _WEBHOOK in forms and _WEBHOOK_TOKEN in forms
    assert f"/api/webhooks/123456789/{_WEBHOOK_TOKEN}" in forms
