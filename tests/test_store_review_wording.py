# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사용자에게 보이는 글에 **"탐지를 피한다"로 읽히는 표현**이 들어가지 않는가.

마이크로소프트 스토어 심사관은 앱을 켜서 도움말과 설정을 읽는다. 게임 매크로를 직접 금지하는
조항은 없지만, "탐지 회피 팁"이나 "안티밴" 같은 말은 **다른 서비스의 부정행위 탐지를 피하는
도구**로 판단할 여지를 준다. 판매 전략에서도 게임·안티밴은 배제하기로 이미 정했다
(판매_및_출시_전략.md). 그런데도 도움말 제목에 "탐지 회피 팁"이 남아 있었다 - 한 번 지워도
나중에 누가 문구를 쓰다 다시 넣기 쉬우므로 여기서 막는다.

기능 자체(대기·좌표에 약간의 여유)는 그대로다. 저장 형식의 `use_antiban` 같은 **내부 이름**은
바꾸면 옛 매크로 파일이 안 열리므로 건드리지 않고, 사람이 읽는 글만 본다.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 사람이 읽는 글이 들어 있는 배포 파일들.
SHIPPED_TEXT = [
    "frontend/index.html",
    "frontend/main.js",
    "frontend/blocks.js",
    "frontend/flowchart.js",
    "frontend/macro_prompt_template.js",
    "frontend/overlay.js",
    "SCRIPT_FORMAT.md",
    "AGENT_INTEGRATION.md",
    "script_format.py",
    "packaging/PRIVACY.md",
    "packaging/AppxManifest.xml",
    "packaging/CERTIFICATION_NOTES.md",
]

FORBIDDEN = ["탐지 회피", "탐지를 피", "탐지 우회", "안티밴", "안티 밴", "밴 방지", "게임용",
             "사람처럼 흔들기", "anti-ban", "anti ban"]

# 내부 식별자(저장 키·요소 id)는 사람이 읽는 글이 아니다.
_INTERNAL_ID = re.compile(r"use_antiban|global-use-antiban|antiban\b(?=\s*[=:)\],.])")


def test_배포되는_글에_탐지_회피로_읽히는_표현이_없다():
    found = []
    for rel in SHIPPED_TEXT:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        for number, line in enumerate(open(path, encoding="utf-8"), 1):
            visible = _INTERNAL_ID.sub("", line).lower()
            for word in FORBIDDEN:
                if word.lower() in visible:
                    found.append(f"{rel}:{number} '{word}'")
    assert not found, "심사관이 읽을 글에 탐지 회피로 읽히는 표현이 있습니다:\n  " + "\n  ".join(found)


def test_검사_목록의_파일이_실제로_있다():
    """파일 이름이 바뀌어 검사 대상이 조용히 빠지면 이 시험은 아무것도 안 지킨다."""
    missing = [rel for rel in SHIPPED_TEXT if not os.path.exists(os.path.join(ROOT, rel))]
    assert not missing, missing
