# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🙈 실행 기록에 찍힌 '읽은 값'을 PC 밖으로 내보내기 전에 가린다(4차 점검 A7).

값 담기·글자 손질·변수 변경·AI 판단은 상태줄에 값을 그대로 보여 준다("📥 고객명 := "홍길동"") - 화면에서는 그게 맞다.
그런데 그 상태줄이 실행 기록(logs/ornel-status.jsonl)에 쌓이고, 그 기록이 **진단 ZIP**(문의할 때 개발자에게 보냄),
**AI에게 주는 실패 자료**(get_failure_context의 직전 단계)로 나갔다.
고객 수백 명의 이름·연락처가 그렇게 PC 밖으로 갔다.

여기서는 값의 **종류와 길이만** 남긴다: `📥 고객명 := (글자 3자)`. 이 PC의 화면·상태줄은 그대로다.
"""

from __future__ import annotations

import re
from typing import Any

# 📥 값 담기 / ✂️ 글자 손질 / 📝 변수 변경(리허설): `이름 := "값"` (값 안에 따옴표가 있어도 줄 끝 따옴표까지)
_ASSIGN_RE = re.compile(r'(:=\s*)"(.*)"(?=\s*$)', re.MULTILINE)
# 🤖 AI 판단 완료: 답 [→ ${변수}] [— 이유]
_JUDGMENT_RE = re.compile(r"^(🤖 AI 판단 완료: )(.*?)((?: → \$\{[^}]*\})?)((?: — .*)?)$", re.MULTILINE)
_KEEP_ANSWERS = {"예", "아니오", "yes", "no", "true", "false", "판단 못 함"}


def _length_label(value: str) -> str:
    return f"(글자 {len(value)}자)"


def mask_shown_values(text: Any) -> Any:
    """글 하나에서 Ornel이 찍은 값을 가린다. 글이 아니면 그대로."""
    if not isinstance(text, str) or (":=" not in text and "AI 판단 완료" not in text):
        return text
    text = _ASSIGN_RE.sub(lambda m: m.group(1) + _length_label(m.group(2)), text)

    def judged(m):
        answer = m.group(2)
        shown = answer if answer.strip().lower() in _KEEP_ANSWERS else _length_label(answer)
        reason = " — (이유 가림)" if m.group(4) else ""
        return m.group(1) + shown + m.group(3) + reason
    return _JUDGMENT_RE.sub(judged, text)


def mask_values_deep(value: Any) -> Any:
    """사전·목록 안의 글자까지 모두."""
    if isinstance(value, dict):
        return {k: mask_values_deep(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_values_deep(v) for v in value]
    return mask_shown_values(value)
