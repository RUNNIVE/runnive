# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""트리거 스텝의 짝 표시(trigger_end)를 세 곳이 같은 규칙으로 다루는가.

엔진에게 `trigger`는 "조건이 될 때까지 기다리는 관문" 하나일 뿐이고, 뒤따르는
스텝은 형제다(_execute_trigger_block). `trigger_end`는 실행에 아무 뜻이 없는
**구조 표시**인데, 블록 모드가 트리거의 몸통이 어디서 끝나는지 아는 유일한 단서다.

블록 모드(blocks.js flattenBodyToSteps)와 .ams 파서는 처음부터 이 짝을 넣고
있었는데, 서버의 트리거 생성 두 곳만 안 넣었다. 그래서 그 두 곳으로 만든 매크로를
블록 모드에서 열면 buildBlockChain이 짝을 못 찾아 **뒤따르는 모든 액션이 트리거
안에 들어간 것처럼** 그려졌다 - 실제로는 조건과 무관하게 늘 도는 액션들이다.
"""
import re


def _cycle_steps(source, marker):
    """server.py에서 트리거 스텝을 만드는 대목의 주변 코드."""
    start = source.index(marker)
    return source[start:start + 600]


def test_서버가_트리거를_만들_때_짝_표시도_같이_넣는다():
    with open("backend/server.py", encoding="utf-8") as handle:
        source = handle.read()
    producers = [m.start() for m in re.finditer(r'"type": "trigger"[,\s]', source)]
    assert len(producers) >= 2, f"트리거 생성 지점을 찾지 못했습니다: {len(producers)}곳"
    for start in producers:
        window = source[start:start + 700]
        window = "\n".join(l for l in window.splitlines()
                           if not l.strip().startswith("#"))   # 주석에 걸리지 않게
        assert '"type": "trigger_end"' in window, (
            "트리거를 만들면서 짝 표시를 추가하지 않는 곳이 있습니다 "
            f"(server.py {source[:start].count(chr(10)) + 1}행 근처) — "
            "블록 모드가 뒤따르는 액션을 전부 이 트리거 안에 추가해 그립니다.")


def test_블록모드는_짝없는_트리거를_몸통없음으로_본다():
    """예전 서버가 만든 매크로들이 그대로 남아 있다. 새로 만드는 쪽만 고치면
    그것들은 계속 틀리게 그려진다."""
    with open("frontend/blocks.js", encoding="utf-8") as handle:
        source = handle.read()
    # 같은 문구가 앞쪽 다른 함수에도 있다. 몸통을 훑는 buildBlockChain 쪽을 고른다.
    start = source.index("function buildBlockChain")
    start = source.index("if (step.type === 'trigger') {", start)
    window = source[start:start + 900]
    code = "\n".join(l for l in window.splitlines() if not l.strip().startswith("//"))
    assert "if (depth > 0) j = i;" in code, (
        "짝을 찾지 못했을 때의 처리가 없습니다 — j가 끝까지 가서 뒤의 모든 스텝이 "
        "트리거 몸통으로 빨려 들어갑니다.")


def test_엔진은_짝_표시를_실행에서_건너뛴다():
    """짝 표시를 넣는 것이 실행을 바꾸지 않는다는 근거. 이게 깨지면 위 두 수정이
    조용히 동작을 바꾸게 된다."""
    with open("macro_core.py", encoding="utf-8") as handle:
        source = handle.read()
    start = source.index('if step.get("type") == "trigger_end":')
    assert "continue" in source[start:start + 400], \
        "엔진이 trigger_end를 건너뛰지 않습니다 — 구조 표시가 실행에 끼어듭니다."


def test_대상_없는_찾아클릭은_만들지_않는다():
    """대상 없는 "화면 인식 클릭"은 쓸모가 없을 뿐 아니라 **내보냈다 다시 읽을 수도 없다**:
    .ams 파서가 "찾을 이미지 파일 이름이 필요합니다"로 거절해 그 매크로 파일 전체가
    안 열린다. 서버는 has_target을 이미 계산해 트리거를 건너뛰면서도 액션은 그대로
    만들고 있었다 - 대상이 없다는 것을 알면서 만든 셈이다."""
    with open("backend/server.py", encoding="utf-8") as handle:
        source = handle.read()
    start = source.index("def create_find_click")
    window = source[start:start + 900]
    code = "\n".join(l for l in window.splitlines() if not l.strip().startswith("#"))
    assert "has_target" in code and "if not has_target" in code, \
        "대상 없는 화면 인식 클릭을 그대로 만듭니다 (그 매크로는 .ams로 내보내면 다시 못 엽니다)."
