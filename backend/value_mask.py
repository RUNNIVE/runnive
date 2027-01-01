# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🙈 실행 기록에 찍힌 '읽은 값'을 PC 밖으로 내보내기 전에 가린다(4차 점검 A7).

변수에 값 저장·텍스트 가공·변수 변경·AI 판단은 상태줄에 값을 그대로 보여 준다("📥 고객명 := "홍길동"") - 화면에서는 그게 맞다.
그런데 그 상태줄이 실행 기록(logs/ornel-status.jsonl)에 쌓이고, 그 기록이 **진단 ZIP**(문의할 때 개발자에게 보냄),
**AI에게 주는 실패 자료**(get_failure_context의 직전 단계)로 나갔다.
고객 수백 명의 이름·연락처가 그렇게 PC 밖으로 갔다.

여기서는 값의 **종류와 길이만** 남긴다: `📥 고객명 := (글자 3자)`. 이 PC의 화면·상태줄은 그대로다.

엔진에 값을 보이는 새 줄을 넣으면 아래 _VALUE_RES에도 모양을 넣는다 - tests/test_promises_hold.py가 값을 보이는
자리(shown_text·format_variable_value를 부르는 함수)의 목록을 붙잡고 있다. 파일 경로와 창 제목은 무엇을 다뤘는지의
이름이라 남긴다(실패 원인을 찾는 데 필요하다).
"""

from __future__ import annotations

import re
from typing import Any

# 이름 자리는 300자까지만 본다(이름은 이보다 짧다) - 한도가 없으면 긴 글 한 줄에 몇 초가 걸린다.
# 앞 글(그대로) / 값(가림) / 뒤 글(그대로). 값은 여러 줄일 수 있다 - 글의 끝(또는 정해진 뒤 글)까지를 값으로 본다.
_VALUE_RES = tuple(re.compile(pattern, re.DOTALL) for pattern in (
    r'(:=\s*)"(.*)"(\s*)\Z',                                       # 📥 변수에 값 저장 / ✂️ 텍스트 가공 / 📝 변수 변경(리허설)
    r'(🔁 \d+/\d+: [^\n]{0,300}? = )"(.*)"(\s*)\Z',                      # 🔁 목록마다 반복: 이번 항목
    r"(🔁 목록 '[^\n]{0,300}?' \d+회차: )(.*)()\Z",                        # 🔁 목록 미리보기(리허설)
    r"(📁 '[^\n]{0,300}?' 완료 \(\w+\): [^\n]{0,300}? → )\"(.*)\"(\s*)\Z",       # 📁 파일 작업이 돌려준 값
    r"(🖥 명령 실행(?: \([^)\n]{0,300}\))?: )(.*?)((?: \(리허설에서는 실행하지 않습니다\).*)?)\Z",      # 변수 값이 펼쳐진 명령
    r"(🖥 '[^\n]{0,300}?' (?:실패|완료) \(종료 코드 [^)\n]{0,300}\) — )(.*)()\Z",    # 명령이 내놓은 첫 줄
    r"(✓ '[^\n]{0,300}?': [^\n]{0,300}?일을 마쳤습니다 — )(.*)()\Z",                # 🤖 AI에게 시킨 일의 답
    r"(🤖 AI에게 작업 요청 \([^)\n]{0,300}\): )(.*?)((?: \(리허설에서는 전송하지 않습니다\).*)?)\Z",
    r"(🤖 AI 판단 대기\([^)\n]{0,300}\): )(.*)()\Z",                        # 변수 값이 펼쳐진 질문
    r"(🌐 브라우저 이동: https?://[^/\s]+/)(.+)()\Z",                 # 변수 값이 펼쳐진 주소(사이트 이름은 남긴다)
    r"(사이트가 (?:알림|확인|입력) 창을 표시해 (?:닫았|취소했)습니다: ')(.*)(')",   # 사이트의 알림·확인 창 문구
    r"(📨 신호 받음: '[^\n]{0,300}?' \(\w+\) — )(.*)()\Z",                  # 다른 프로그램이 보낸 글
    r"\A(🔔 (?:알림: )?)(.*?)((?: \[PC 화면\])?(?: \(리허설에서는 전송하지 않습니다\).*)?)\Z",      # 보낸 알림 문구
    r'(📋 텍스트 붙여넣기: )"(.*)"([^"]*)\Z',                         # 붙여넣을 글 미리보기(리허설)
    r"(📥 [^\n=:]{0,300}? = )(.*)()\Z",                                    # 웹에서 읽은 값(리허설)
    r'( = )"(.*)"( \(바깥을 변경하지 않는 값이라 [^"]*)\Z',              # 리허설이 계산해 저장한 값
    r'( = )"(.*)"( \(읽기만 하는 파일 작업이라 [^"]*)\Z',
    r"(현재 값\()(.*)(\)으로 정했을 뿐)",                               # 리허설에서 건너뛴 변수의 지금 값
    r"(현재 값: )(.*)(\)\. 실제 실행에서)",
    r'(재료=)"(.*)"(\s*)\Z',                                         # ✂️ 찾는 것이 없을 때의 실패 자세히
    r'(에는 텍스트\()"(.*)"(\)가 들어 있어)',                          # 텍스트가 든 변수에 숫자 연산
))
# 진단 묶음의 글 파일처럼 여러 줄이 한 글일 때 - 한 줄씩 본다.
_ASSIGN_RE = re.compile(r'(:=\s*)"(.*)"(?=\s*$)', re.MULTILINE)
# 🤖 AI 판단 완료·📌 고정한 답: 답 [→ ${변수}] [— 이유]
_JUDGMENT_RE = re.compile(r"((?:🤖 AI 판단 완료|📌 고정한 답으로 진행): )(.*?)((?: → \$\{[^}]*\})?)"
                          r"((?: — .*| \(AI·사용자에게 질문하지 않음\))?)\Z", re.DOTALL)
_MARKS = (":=", "🔁", "📁", "🖥", "✓", "🤖", "📨", "🔔", "📋", "📥", "📌", "🌐", "재료=", "현재 값", "창을 표시해", "(바깥을", "(읽기만", "텍스트(\"")
_MASKED_RE = re.compile(r"\(텍스트 \d+자\)")
_KEEP_ANSWERS = {"예", "아니오", "yes", "no", "true", "false", "판단 못 함"}


def _length_label(value: str) -> str:
    if _MASKED_RE.fullmatch(value):
        return value            # 이미 가린 글을 또 지난다(실패 자료는 만들 때와 AI에게 줄 때 두 번)
    return f"(텍스트 {len(value)}자)"


def mask_shown_values(text: Any) -> Any:
    """글 하나에서 Ornel이 찍은 값을 가린다. 글이 아니면 그대로."""
    if not isinstance(text, str) or not any(mark in text for mark in _MARKS):
        return text
    for pattern in _VALUE_RES:
        text = pattern.sub(lambda m: m.group(1) + (_length_label(m.group(2)) if m.group(2) else "") + m.group(3), text)
    text = _ASSIGN_RE.sub(lambda m: m.group(1) + _length_label(m.group(2)), text)

    def judged(m):
        answer = m.group(2)
        shown = answer if answer.strip().lower() in _KEEP_ANSWERS else _length_label(answer)
        reason = (" — (이유 가림)" if m.group(4).startswith(" — ") else m.group(4))
        return m.group(1) + shown + m.group(3) + reason
    return _JUDGMENT_RE.sub(judged, text)


# 이름 칸은 상태줄이 아니다 - '🔔 출근 알림' 매크로의 이름이 '🔔 (텍스트 5자)'가 되면 무엇이 실패했는지 모른다.
_NAME_KEYS = frozenset(("macro", "macro_name", "action", "action_name", "cycle_name"))


def mask_values_deep(value: Any) -> Any:
    """사전·목록 안의 글자까지 모두(매크로·액션·사이클 이름 칸은 그대로)."""
    if isinstance(value, dict):
        return {k: v if k in _NAME_KEYS and isinstance(v, str) else mask_values_deep(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_values_deep(v) for v in value]
    return mask_shown_values(value)
