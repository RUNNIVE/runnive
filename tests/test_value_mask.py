# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🙈 실행 기록에 찍힌 '읽은 값'이 PC 밖으로 나가지 않게(4차 점검 A7).

변수에 값 저장이 상태줄에 "📥 고객명 := "홍길동""을 찍고, 그 기록이 진단 ZIP(개발자에게)·AI 실패 자료로 나갔다.
"""
import json
import os
import tempfile

from backend.value_mask import mask_shown_values, mask_values_deep


def test_읽은_값은_종류와_길이만_남는다():
    assert mask_shown_values('📥 고객명 := "홍길동"') == "📥 고객명 := (텍스트 3자)"
    assert mask_shown_values('✂️ 전화 := "010-1234-5678"') == "✂️ 전화 := (텍스트 13자)"
    assert mask_shown_values("🤖 AI 판단 완료: 예 → ${ok}") == "🤖 AI 판단 완료: 예 → ${ok}", "예/아니오는 가릴 것이 없다"
    masked = mask_shown_values("🤖 AI 판단 완료: 홍길동 님 문의 → ${답} — 고객 이름이 보여서")
    assert "홍길동" not in masked and "${답}" in masked
    assert mask_shown_values("▶ '저장' 클릭 (3/7)") == "▶ '저장' 클릭 (3/7)"
    deep = mask_values_deep({"recent_steps": [{"message": '📥 주소 := "서울 강남구"'}], "n": 3})
    assert deep == {"recent_steps": [{"message": "📥 주소 := (텍스트 6자)"}], "n": 3}


def test_진단_ZIP의_실행_기록에서_값이_가려진다():
    from backend import diagnostics
    folder = tempfile.mkdtemp(prefix="ornel_mask_")
    path = os.path.join(folder, "ornel-status.jsonl")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"time": 1, "message": '📥 고객명 := "홍길동"'}, ensure_ascii=False) + "\n")
    out = diagnostics._sanitized_log_bytes(path).decode("utf-8")
    assert "홍길동" not in out and "(텍스트 3자)" in out


def test_알림_화면_첨부는_새로_켜면_꺼짐이_기본이다():
    import backend.server as server
    assert server._NOTIFY_CONFIG_DEFAULT["include_screenshot"] is False
