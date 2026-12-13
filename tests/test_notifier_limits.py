# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""원격 알림 API의 메시지 상한을 넘겨 전송 전체가 실패하지 않는가."""

import json

from backend import notifier


class _Response:
    status_code = 204


def test_discord_긴_알림은_첨부여부와_무관하게_2000자로_제한한다():
    """실패 상세가 길어도 Discord가 HTTP 400으로 알림 전체를 버리면 안 된다."""
    sent = []
    original_post = notifier.requests.post

    def fake_post(_url, **kwargs):
        sent.append(kwargs)
        return _Response()

    notifier.requests.post = fake_post
    try:
        for screenshot in (False, True):
            ok, _detail = notifier.send_discord_alert(
                "https://discord.com/api/webhooks/123456789/abcdefghijk",
                "가" * 2501,
                png=b"png" if screenshot else None,
            )
            assert ok
    finally:
        notifier.requests.post = original_post

    plain_content = sent[0]["json"]["content"]
    multipart_content = json.loads(sent[1]["data"]["payload_json"])["content"]
    assert len(plain_content) == 2000, len(plain_content)
    assert len(multipart_content) == 2000, len(multipart_content)

