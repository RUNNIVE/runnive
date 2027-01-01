# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""에이전트가 Ornel을 처음 쓸 때 헤매지 않는지.

실제로 Codex가 18분을 썼는데 그중 매크로를 만든 시간은 얼마 안 됐다. 나머지는
전부 "도구가 안 떠서 소스코드 역공학" + "가이드에서 문법을 못 찾아 이름 열세 번
찍어보기"였다. 여기 있는 이름들은 그때 Codex가 실제로 시도한 것들이다.
"""

import os
import sys
import tempfile
import time

import backend.server as srv
from backend.agent_connections import AgentConnectionManager


# Codex가 실제 세션에서 찍어본 section 이름들. 하나도 빠짐없이 무언가를 돌려줘야 한다.
CODEX_TRIED = [
    "quick", "action", "sequence", "find_click", "launch",
    "에이전트 실행 입력", "text — 화면에서 문자열", "모든 조건 공통",
    "화면 인식 클릭", "키보드 입력", "wait — 액션", "retry — 실패", "syntax",
]


def test_contents_section_is_a_real_table_of_contents_alias():
    assert srv._agent_guide_section("contents") == srv._agent_guide_section(None)


def test_에이전트가_찍어본_가이드_이름은_전부_무언가를_돌려준다():
    for name in CODEX_TRIED:
        guide = srv._agent_guide_section(name)
        assert guide and guide.strip(), f"'{name}'에 빈 응답"


def test_제목에_없는_문법도_그_문법이_있는_절을_돌려준다():
    """`find_click`, `wait`, `retry`는 제목이 아니라 표 안에 있다. 예전에는 404가 났다."""
    assert "find_click" in srv._agent_guide_section("화면 인식 클릭")
    assert "retry" in srv._agent_guide_section("retry — 실패")


def test_근사로_찾았으면_그렇다고_밝힌다():
    """엉뚱한 절을 받고도 맞는 줄 알면 그걸 근거로 잘못된 스크립트를 쓴다."""
    guide = srv._agent_guide_section("wait — 액션")
    assert guide.startswith("> 참고"), "정확히 일치하지 않았는데 그 사실을 숨겼다"
    assert "목차를 조회" in guide


def test_목차는_개별문법_찾는_법과_메타데이터_위치를_알려준다():
    contents = srv._agent_guide_section(None)
    assert "find_click" in contents, "표 안 항목을 찾는 방법이 안 적혀 있다"
    assert "metadata" in contents, "매크로 메타데이터를 어디서 보는지 안 적혀 있다"


def test_매크로_메타데이터_형식을_가이드에서_볼_수_있다():
    """예전에는 이 형식이 문서 어디에도 없어서 에이전트가 tests/를 읽어야 알 수 있었다."""
    guide = srv._agent_guide_section("metadata")
    for field in ("input_schema", "success_conditions", "prerequisites",
                  "aliases", "safety", "output_schema"):
        assert field in guide, f"메타데이터 가이드에 {field}가 없다"


def test_못_찾으면_목차를_함께_돌려준다():
    """못 찾았다고만 하면 왕복이 한 번 더 는다."""
    try:
        srv._agent_guide_section("!!존재할리없는항목!!")
    except Exception as exc:
        assert "가이드 목차" in str(exc), "오류에 목차가 안 들어 있다"
    else:
        raise AssertionError("없는 항목인데 오류가 나지 않았다")


# ── MCP 도구가 안 떴을 때 그 사실이 드러나는지 ────────────────────────────────

def _manager(folder):
    manager = AgentConnectionManager(folder, folder)
    paths = {c: {"label": c, "config": os.path.join(folder, c)}
             for c in ("codex", "claude", "generic")}
    manager._paths = lambda: paths
    return manager


def test_도구가_정상으로_떠_있으면_우회로_보지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        manager = _manager(folder)
        manager.connect("codex")
        manager.heartbeat("codex", "2025-06-18", 12)
        manager.note_direct_call("codex")   # 도구를 통해 실제로 Ornel을 불렀다
        status = manager._status_one("codex", manager._ensure_record("codex"))
        assert status["bypassing_mcp"] is False
        # 도구가 떠 있으면 이 기록은 "마지막으로 쓴 시각"으로 읽혀야 한다.
        assert status["last_used_seconds"] is not None
        assert status["last_used_seconds"] < 5


def test_heartbeat는_마지막_사용시각을_밀어내지_않는다():
    """브리지는 살아 있는 동안 30초마다 신호를 보낸다. 그 신호까지 '사용'으로 세면
    화면의 '마지막 사용'은 영원히 '방금'이 되고, 우회 판정도 못 하게 된다."""
    assert srv._is_bridge_heartbeat("/api/agent/connections/heartbeat") is True
    assert srv._is_bridge_heartbeat("/api/agent/workflows/save") is False
    assert srv._required_agent_permission("/api/agent/connections/heartbeat", "POST") is None


def test_도구_없이_우회_접근만_들어오면_그렇다고_알려준다():
    """AI 앱에 Ornel 도구가 안 뜨면 에이전트는 포기하지 않고 소스코드를 뒤진다.
    겉으로는 'AI가 느리다'로만 보여서, 말해주지 않으면 원인을 알 수 없다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = _manager(folder)
        manager.connect("codex")
        manager.heartbeat("codex", "2025-06-18", 12)
        with manager._lock:
            stored = manager._load_unlocked()
            stored["codex"]["last_connected_at"] = time.time() - 600   # 10분 전이 마지막 heartbeat
            manager._save_unlocked(stored)

        manager.note_direct_call("codex")

        status = manager._status_one("codex", manager._ensure_record("codex"))
        assert status["bypassing_mcp"] is True
        assert "도구" in manager._state_message(status)


def test_우회_기록이_실행을_막거나_예외를_내지_않는다():
    """진단용 기록 하나 때문에 에이전트 요청이 실패하면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = _manager(folder)
        manager.note_direct_call("없는연결")      # 조용히 넘어가야 한다
        manager.note_direct_call("local")
        manager.note_direct_call("")


# ── 한글 출력 ─────────────────────────────────────────────────────────────

def test_CLI는_한글이_깨지지_않게_출력을_맞춘다():
    """에이전트가 매번 sys.stdout.reconfigure를 손으로 붙여가며 우회했다."""
    import agent_cli

    class _Fake:
        def __init__(self):
            self.kwargs = None

        def reconfigure(self, **kwargs):
            self.kwargs = kwargs

    saved = (sys.stdout, sys.stderr)
    fake_out, fake_err = _Fake(), _Fake()
    sys.stdout, sys.stderr = fake_out, fake_err
    try:
        agent_cli._force_utf8_output()
    finally:
        sys.stdout, sys.stderr = saved
    assert fake_out.kwargs == {"encoding": "utf-8", "errors": "replace"}
    assert fake_err.kwargs == {"encoding": "utf-8", "errors": "replace"}


def test_출력_인코딩을_못_바꿔도_CLI가_죽지_않는다():
    import agent_cli

    class _Old:
        pass    # reconfigure가 없는 오래된 스트림

    saved = (sys.stdout, sys.stderr)
    sys.stdout, sys.stderr = _Old(), _Old()
    try:
        agent_cli._force_utf8_output()      # 예외가 나면 안 된다
    finally:
        sys.stdout, sys.stderr = saved


def test_MCP_출력_인코딩_고정이_mcp_분기보다_먼저_일어난다():
    """순서가 뒤집히면 initialize 응답이 cp949로 나가고, 클라이언트는 조용히
    서버를 통째로 무시한다. 실제로 그래서 에이전트에게 Ornel 도구가 하나도
    안 보였고, 아무도 이유를 알 수 없었다.

    소스 순서로 확인하는 이유: 진짜 MCP 서버를 띄우면 Ornel 앱까지 자동
    실행될 수 있어서 시험에서 할 일이 아니다."""
    import inspect

    import agent_cli

    body = inspect.getsource(agent_cli.main)
    fix_at = body.find("_force_utf8_output()")
    mcp_at = body.find('argv[0] == "mcp"')
    assert fix_at != -1, "main()이 출력 인코딩을 고정하지 않는다"
    assert mcp_at != -1, "mcp 분기를 찾을 수 없다 - 이 테스트를 갱신해야 한다"
    assert fix_at < mcp_at, "인코딩 고정이 mcp 분기보다 뒤에 있다"


def test_MCP_안내문에_한글이_들어있다():
    """이 안내문이 한국어인 한, 출력 인코딩이 어긋나면 연결이 깨진다.
    안내문이 영어로 바뀌면 위 테스트의 위험도도 함께 사라진다는 뜻이므로
    그때는 이 테스트가 알려준다."""
    import agent_cli

    # 안내문의 이름이 MCP_INSTRUCTIONS → AGENT_INSTRUCTIONS로 바뀐 뒤, 예전 시험은 옛 이름을 못 찾으면 '파일에
    # instructions라는 글자가 있나'만 보고 통과했다 - 아무것도 확인하지 않았다(2026-11-06 시험 점검). 이름을 못 찾으면 실패한다.
    text = agent_cli.AGENT_INSTRUCTIONS
    assert any("가" <= ch <= "힣" for ch in text), "안내문에 한글이 없다"


# 도구가 정상으로 뜬 뒤 Codex가 실제로 부른 section들. 어제 목록(CODEX_TRIED)이
# "도구 없이 헤맬 때 찍어본 이름"이라면, 이쪽은 "제대로 쓸 때 묻는 이름"이다.
CODEX_ASKED = {
    "cycle": "cycle",
    "find_click": "find_click",
    "launch": "launch",
    "when": "when",
    "sequence": "sequence",
}


def test_이름이_여러_제목에_나오면_그_이름을_설명하는_절을_고른다():
    """`find_click`은 조언하는 절("좌표를 지어내지 마세요")과 문법을 설명하는 절
    양쪽에 나온다. 위에서부터 찾으면 조언이 걸리는데, 문법을 물은 에이전트에게
    조언을 주면 다시 물어야 한다 - 실제로 그렇게 보고받았다."""
    guide = srv._agent_guide_section("find_click")
    heading = next(line for line in guide.splitlines() if line.startswith("#"))
    assert heading.lstrip("#").strip().startswith("`find_click`"), \
        f"문법 절이 아니라 다른 절을 돌려줬다: {heading}"


def test_흔한_낱말은_옵션_설명이_아니라_문장_문법을_돌려준다():
    """`key`는 `key=value`(옵션 표기)에도 나오고 `key "이름" <키>`(키보드 입력)에도
    나온다. 물어본 쪽은 언제나 후자다."""
    guide = srv._agent_guide_section("key")
    assert "`key \"이름\"" in guide or "`key \"" in guide, \
        "키보드 입력 문법이 없는 절을 돌려줬다"


def test_도구가_뜬_뒤_실제로_물어본_section들이_정확한_절을_준다():
    for asked, expected_in_heading in CODEX_ASKED.items():
        guide = srv._agent_guide_section(asked)
        heading = next(line for line in guide.splitlines() if line.startswith("#"))
        assert expected_in_heading in heading, \
            f"'{asked}'에 잘못된 절: {heading}"
