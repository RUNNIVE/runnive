# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 H2: Claude in Chrome·Playwright MCP로만 브라우저를 다룬 Claude Code 대화는 목록에 안 나온다.

이번에는 지원을 넓히지 않고(사용자 결정, 2026-11-04) 도움말에 지금 찾는 범위를 적는다. 목록 판정이 바뀌면
이 안내도 같이 고쳐야 한다 - 판정(backend/computer_use/sources.py)이 그 도구들을 화면 조작으로 세기 시작하면 실패한다.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_도움말이_지금_찾는_범위를_알린다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    pane = html[html.index('id="help-cu-pane"'):]
    pane = pane[:pane.index("원본 대화 파일과 개인정보")]
    assert "Chrome 확장(Claude in Chrome)" in pane and "Playwright" in pane and "대화는 지원하지 않습니다" in pane


def test_목록_판정이_아직_그_도구를_세지_않는다():
    source = open(os.path.join(ROOT, "backend", "computer_use", "sources.py"), encoding="utf-8").read()
    assert "claude-in-chrome" in source           # 2026-12-15부터 찾는다
    assert "mcp__playwright" not in source, \
        "판정이 넓어졌다 - 도움말의 '대화는 지원하지 않습니다'를 수정할 차례다"
