# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""구조화된 관찰은 필요한 변화만 전하고 비밀값은 남기지 않는다."""

import json

from backend.hybrid_observation import ObservationBuffer


def _snapshot(*, enabled=False, text="작업 대기"):
    return {
        "url": "https://example.test/work?token=private-value#section",
        "title": "작업",
        "text": text,
        "elements": [
            {"role": "button", "name": "완료", "enabled": enabled, "visible": True},
        ],
    }


def test_처음_관찰은_주소와_화면_텍스트를_마스킹한다():
    cache = ObservationBuffer()
    snapshot = _snapshot(text="password: secret123 연락처 user@example.com bearer abc.def")
    result = cache.add("run-1", "step-1", snapshot)
    encoded = json.dumps(result, ensure_ascii=False)
    assert "private-value" not in encoded
    assert "secret123" not in encoded
    assert "user@example.com" not in encoded
    assert "abc.def" not in encoded
    assert result["source"] == "managed_browser"
    assert result["data"]["url"] == "https://example.test/work"


def test_같은_화면은_전문을_다시_보내지_않고_기존_관찰을_참조한다():
    cache = ObservationBuffer()
    first = cache.add("run-1", "step-1", _snapshot())
    second = cache.add("run-1", "step-2", _snapshot(), previous_id=first["observation_id"])
    assert second["unchanged"] is True
    assert second["data"] is None
    assert second["reference_id"] == first["observation_id"]
    assert cache.get(second["observation_id"])["data"] == first["data"]


def test_버튼의_활성화는_텍스트가_같아도_변화로_잡는다():
    cache = ObservationBuffer()
    first = cache.add("run-1", "step-1", _snapshot())
    second = cache.add("run-1", "step-2", _snapshot(enabled=True),
                       previous_id=first["observation_id"])
    assert second["unchanged"] is False
    assert second["changes"]["elements_changed"] is True
    assert second["changes"]["text_changed"] is False


def test_다른_실행의_관찰을_이전_화면으로_재사용하지_않는다():
    cache = ObservationBuffer()
    first = cache.add("run-1", "step-1", _snapshot())
    try:
        cache.add("run-2", "step-1", _snapshot(), previous_id=first["observation_id"])
    except ValueError as exc:
        assert "실행" in str(exc)
    else:
        raise AssertionError("다른 실행의 화면을 재사용했습니다")
