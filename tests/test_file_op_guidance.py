# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""파일 액션이 실패했을 때 **할 일을 제대로 가리키는가**.

파일은 되돌릴 수 없는 쪽의 실패가 있는 영역이라 방어가 촘촘한데, 두 자리에서 안내가
사용자를 엉뚱한 방향으로 보냈다:

  - 폴더를 가리켰는데 "파일이 없습니다"라고 했다. 눈앞에 멀쩡히 있는 폴더를 두고
    그 말을 들으면 경로부터 의심하게 된다. 실제로는 파일 하나를 고르면 되는 일이다.
  - 담을 결과가 없는 작업(폴더 만들기·복사·이동·삭제 등)에 변수를 달면 조용히 지나가
    변수가 옛 값 그대로 남았다. 사용자는 결과가 담긴 줄 알고 그 변수로 조건을 거는데,
    그 조건은 영영 안 바뀐다.
"""
import os
import shutil
import tempfile

from macro_core import MacroEngine


def _엔진():
    e = MacroEngine()
    e.말한것 = []
    e.update_status = lambda m: e.말한것.append(str(m))
    e.is_running = True
    e.variables = {}
    return e


def _돌린다(e, op, **kw):
    액션 = {"type": "file_op", "name": "파일시험", "op": op, "on_error": "continue"}
    액션.update(kw)
    e._file_operation(액션)
    return e.말한것


def test_폴더를_읽으려_하면_폴더라고_말한다():
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        e = _엔진()
        말 = _돌린다(e, "read", path=바탕, var_name="담김")
        합 = " ".join(말)
        assert "폴더" in 합, "폴더라고 안 알려줍니다: %s" % 말
        assert "파일이 없습니다" not in 합, (
            "멀쩡히 있는 폴더를 '없다'고 합니다 - 경로를 의심하게 됩니다: %s" % 말)
        assert "목록" in 합, "대신 사용할 작업을 안 알려줍니다: %s" % 말
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_폴더의_크기를_재려_하면_폴더라고_말한다():
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        e = _엔진()
        말 = _돌린다(e, "size", path=바탕, var_name="담김")
        합 = " ".join(말)
        assert "폴더" in 합 and "파일이 없습니다" not in 합, 말
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_진짜_없는_파일은_없다고_말한다():
    """폴더 안내를 넣느라 '정말 없는 경우'의 안내를 망가뜨리면 안 된다."""
    e = _엔진()
    말 = _돌린다(e, "read", path=os.path.join(tempfile.gettempdir(), "절대없는파일_912.txt"),
                var_name="담김")
    assert [m for m in 말 if "없습니다" in m], 말


def test_담을_결과가_없는_작업에_변수를_달면_알려준다():
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        e = _엔진()
        e.variables["결과"] = "옛값"
        말 = _돌린다(e, "mkdir", path=os.path.join(바탕, "새폴더"), var_name="결과")
        안내 = [m for m in 말 if "저장할 결과가 없어" in m]
        assert 안내, "알림 없이 지나갔습니다 - 변수는 영영 변경되지 않습니다: %s" % 말
        assert e.variables["결과"] == "옛값", "값을 변경했습니다"
        assert "있는지 확인" in 안내[0], "어떤 작업이 결과를 내는지 안 알려줍니다: %s" % 안내[0]
        assert "exists" not in 안내[0].rsplit(":", 1)[0], (
            "영어 op 이름을 그대로 표시합니다 - 화면 어디에도 안 나오는 말입니다: %s" % 안내[0])
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_결과가_나오는_작업은_예전처럼_담는다():
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        길 = os.path.join(바탕, "있다.txt")
        with open(길, "w", encoding="utf-8") as f:
            f.write("가나다")
        e = _엔진()
        말 = _돌린다(e, "read", path=길, var_name="담김")
        assert e.variables["담김"] == "가나다", e.variables
        assert not [m for m in 말 if "저장할 결과가 없어" in m], 말

        e2 = _엔진()
        _돌린다(e2, "exists", path=길, var_name="있나")
        assert e2.variables["있나"] == 1.0, e2.variables
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_변수를_안_달았으면_아무_말도_안_한다():
    """폴더 만들기처럼 결과가 없는 작업은 대부분 변수 없이 쓴다 - 거기 경고가 붙으면 도배다."""
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        e = _엔진()
        말 = _돌린다(e, "mkdir", path=os.path.join(바탕, "그냥폴더"))
        assert not [m for m in 말 if "⚠️" in m], 말
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_이름표가_모든_동작을_덮는다():
    """새 작업을 더하면서 이름표를 빠뜨리면 안내에 영어 op 이름이 그대로 나간다."""
    from macro_core import MacroEngine
    빠진것 = [op for op in MacroEngine.FILE_OPS if op not in MacroEngine.FILE_OP_LABELS]
    assert not 빠진것, "파일 작업 이름표가 없습니다: %s" % 빠진것
    빠진것 = [op for op in MacroEngine.BROWSER_OPS
            if op not in MacroEngine.BROWSER_OP_LABELS]
    assert not 빠진것, "브라우저 동작 이름표가 없습니다: %s" % 빠진것


def test_결과를_내는_동작_목록이_서버와_같다():
    """서버는 이 목록으로 '결과 변수를 미리 만들지' 정한다 - 엔진과 어긋나면
    값이 담기는데 변수가 없거나, 변수만 생기고 영영 안 채워진다."""
    import backend.server as srv
    from macro_core import MacroEngine
    assert tuple(srv.FILE_OPS_RETURN_VALUE) == MacroEngine.FILE_OPS_RETURN_VALUE
    assert tuple(srv.BROWSER_OPS_RETURN_VALUE) == MacroEngine.BROWSER_OPS_RETURN_VALUE
    assert tuple(srv.PROCESS_OPS_RETURN_VALUE) == MacroEngine.PROCESS_OPS_RETURN_VALUE


def test_브라우저도_담을_결과가_없으면_알려준다():
    """파일 액션과 같은 모양이 브라우저에도 있었다 - 한쪽만 고치면 또 어긋난다."""
    from macro_core import MacroEngine
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e.is_running = True
    e.variables = {"결과": "옛값"}
    e._cdp_connection = lambda a, l: object()
    e._run_browser_op = lambda c, op, sel, val, act: (True, None)
    e._browser_control({"type": "browser", "name": "브라우저시험", "op": "click",
                        "selector": "#btn", "var_name": "결과"})
    안내 = [m for m in 말 if "저장할 결과가" in m]
    assert 안내, "알림 없이 지나갔습니다: %s" % 말
    assert e.variables["결과"] == "옛값"
    사람이_읽는_부분 = 안내[0].rsplit(":", 1)[0]
    assert "클릭" in 사람이_읽는_부분 and "click" not in 사람이_읽는_부분, 안내[0]
