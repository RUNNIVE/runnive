# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.2 기록 열기 — provider 원본 → Trace IR(메모리 전용).

IR은 디스크에 쓰지 않는다. 생각 글(thinking·reasoning)·압축 요약·시스템 지시문은 파서 단계에서 버린다.
설계: docs/superpowers/plans/2026-10-09-ornel-4.2-cu-open-ir-segmentation.md 4·5절.

어댑터 등록부: provider 이름 → 어댑터. 새 AI를 더하면 여기에 한 줄 넣고 tests/test_replay_contract.py의 SAMPLES에
그 AI의 기록 예를 넣는다(없으면 시험이 실패한다).
"""

from .claude import ClaudeAdapter
from .codex import CodexAdapter
from .antigravity import AntigravityAdapter

ADAPTERS = {a.provider: a for a in (ClaudeAdapter, CodexAdapter, AntigravityAdapter)}


def make_adapter(provider, ir, identity=None):
    """identity: 파일 첫머리에서 읽은 세션 정보(Codex처럼 그것이 있어야 하는 AI만 쓴다)."""
    return ADAPTERS[provider](ir, identity)
