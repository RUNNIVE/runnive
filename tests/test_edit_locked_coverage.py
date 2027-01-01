# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""매크로가 **도는 동안 막아야 할 길**이 목록에 다 들어 있는가.

도는 매크로의 액션·사이클·조건을 바꾸면, 엔진이 지금 읽고 있는 목록이 발밑에서 갈린다.
막는 목록(EDIT_LOCKED_PATHS)에 하나라도 빠지면 그 길로만 새어 들어가고, 도는 매크로가
다른 매크로의 자리를 누르게 된다.

실제로 버전 되돌리기가 빠져 있었다. 안에서 파일을 통째로 불러오는데(load_from_file /
import_script), 같은 일을 하는 `/api/engine/load`는 막혀 있었으니 형제 중 하나만
지키고 있던 셈이다.

이 시험은 목록을 손으로 베끼지 않는다 - 서버 코드에서 "매크로 내용을 바꾸는 엔드포인트"를
찾아 목록과 맞댄다. 그래야 새 엔드포인트가 생겨도 저절로 걸린다.
"""
import os
import re
import sys
import tempfile


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    return srv


def _서버소스():
    with open(os.path.join(os.getcwd(), "backend", "server.py"), encoding="utf-8") as f:
        return f.read()


# 매크로 내용을 바꾼다는 표시. 엔진의 구조 목록에 쓰거나, 되돌리기 스냅샷을 잡거나,
# 통째로 지우는 도우미를 부른다.
_바꾸는표시 = re.compile(
    r"engine\.(actions|action_order|cycles|conditions|variables|variable_initial|"
    r"global_sequence|global_cycles|global_monitors|global_cycle_order)\s*(=|\[)"
    r"|save_snapshot\(|_delete_action_everywhere\(|_delete_cycle_at\(|_delete_condition_at\(")

# 일부러 열어 둔 길. **왜 열어 두는지가 여기 적혀 있어야 한다.**
_일부러_열어둔길 = {
    # 동작은 서명 비교용으로 읽기만 한다.
    # 미리보기 닫기는 실행 중에도 필요하다. 나머지는 _scene_command 안에서 같은 잠금을 확인한다.
    "/api/record/scenes",
    # 값 편집 경로를 겸한다. 실행 중에 변수 값을 손으로 고치는 것은 기능이다
    # (리허설 중 고친 값이 그대로 남는 것도 같은 이유 - preserve_variable_edit_during_dry_run).
    "/api/variables/add",
    # 자체 잠금이 있다. _RUN_START_LOCK 안에서 실행 중인지 직접 보고 input_busy로 거절한다.
    "/api/action/test_background_input",
    # 앱 설정(AI가 영역 없이 볼 때의 범위, 4차 점검 B2) - 매크로를 바꾸지 않는다. 본문 판정이 뒤따르는
    # 비라우트 함수(_note_ai_screen_look 등)까지 읽어 걸린다.
    "/api/settings/agent-observe-scope",
}


def _바꾸는_엔드포인트():
    src = _서버소스()
    결과 = []
    for m in re.finditer(r'@app\.post\("(/api/[^"]+)"\)\s*\n(?:async )?def (\w+)\(', src):
        path, fn = m.group(1), m.group(2)
        nxt = src.find("\n@app.", m.end())
        본문 = src[m.end():nxt if nxt > 0 else len(src)]
        if _바꾸는표시.search(본문):
            결과.append((path, fn))
    return 결과


def test_매크로를_바꾸는_길은_실행_중에_막힌다():
    srv = _srv()
    바꾸는것 = _바꾸는_엔드포인트()
    assert len(바꾸는것) > 30, f"엔드포인트를 거의 찾지 못했습니다: {len(바꾸는것)}"

    샌길 = [(p, f) for p, f in 바꾸는것
            if p not in srv.EDIT_LOCKED_PATHS and p not in _일부러_열어둔길]
    assert not 샌길, (
        "실행 중에도 매크로를 변경할 수 있는 길이 있습니다: "
        + ", ".join(f"{p}({f})" for p, f in 샌길)
        + " — 차단할 것이면 EDIT_LOCKED_PATHS에 추가하고, 일부러 열어 둘 것이면 "
          "이 시험의 _일부러_열어둔길에 이유와 함께 입력하세요.")


def test_버전_되돌리기가_막혀_있다():
    """파일을 통째로 불러오는 길이다. 형제인 /api/engine/load와 같아야 한다."""
    srv = _srv()
    assert "/api/engine/versions/restore" in srv.EDIT_LOCKED_PATHS
    assert "/api/engine/load" in srv.EDIT_LOCKED_PATHS


def test_막는_목록의_경로는_실제로_있다():
    """없는 경로를 막아 두면 막은 줄 알지만 아무것도 안 막힌다."""
    srv = _srv()
    srv._assert_edit_locked_paths_exist()


def test_일부러_열어둔_길은_지금도_열려_있다():
    """열어 둔 이유가 사라졌는데 목록만 남으면, 이 시험이 진짜 구멍을 놓친다."""
    srv = _srv()
    for path in _일부러_열어둔길:
        assert path not in srv.EDIT_LOCKED_PATHS, (
            f"{path}가 이제 차단돼 있습니다 — 이 시험의 _일부러_열어둔길에서 제외하세요")
