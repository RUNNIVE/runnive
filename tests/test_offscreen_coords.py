# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""**화면 밖 좌표를 조용히 누르지 않는가.**

화면 밖을 누르라고 하면 Windows가 가장자리로 끌어당긴다. 실측으로 (5000, 3000) 요청이
커서 (1919, 1079)이 됐다. 그러면 매크로는 "정상 실행"으로 보이면서 화면 구석에 있는
엉뚱한 것을 누른다.

큰 모니터에서 만든 매크로를 노트북에서 돌릴 때, 보조 모니터를 뺐을 때 생긴다. 전부
사용자 잘못이 아니고, 화면에도 아무 표시가 없어 원인을 짐작할 단서가 없다.
"""
import macro_core
from macro_core import MacroEngine


def _engine(rect=(0, 0, 1920, 1080)):
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *a, **k: None
    engine._virtual_screen_rect = lambda: rect
    return engine, notices


def test_화면_밖_좌표를_알려준다():
    engine, notices = _engine()
    engine._warn_if_coords_offscreen(
        {"id": "a1", "name": "구석 클릭", "type": "single"}, [[5000, 3000]])
    said = " ".join(notices)
    assert "화면 밖" in said, said
    assert "5000" in said and "3000" in said, "어느 좌표가 문제인지 안 알려준다: " + said
    assert "구석 클릭" in said, "어느 액션인지 안 알려준다: " + said


def test_화면_안_좌표는_조용하다():
    engine, notices = _engine()
    for point in ([[0, 0]], [[1919, 1079]], [[960, 540]]):
        engine._warn_if_coords_offscreen({"id": "a1", "type": "single"}, point)
    assert notices == [], notices


def test_보조_모니터_좌표를_화면_밖이라고_하지_않는다():
    """오른쪽에 모니터를 하나 더 두면 x가 1920을 넘는 좌표가 **정상**이다.
    주 모니터만 보고 판단하면 멀쩡한 매크로마다 경고가 뜬다."""
    engine, notices = _engine(rect=(0, 0, 3840, 1080))
    engine._warn_if_coords_offscreen({"id": "a1", "type": "single"}, [[2500, 500]])
    assert notices == [], notices


def test_왼쪽에_둔_모니터의_음수_좌표도_정상으로_본다():
    """주 모니터 왼쪽에 모니터를 두면 x가 음수가 된다(_virtual_screen_origin 참고)."""
    engine, notices = _engine(rect=(-1920, 0, 1920, 1080))
    engine._warn_if_coords_offscreen({"id": "a1", "type": "single"}, [[-800, 400]])
    assert notices == [], notices


def test_여러_곳이_밖이면_몇_곳인지_말한다():
    engine, notices = _engine()
    engine._warn_if_coords_offscreen(
        {"id": "a1", "name": "다중", "type": "multi"},
        [[5000, 10], [6000, 20], [7000, 30], [8000, 40], [9000, 50]])
    said = " ".join(notices)
    assert "외 2곳" in said, said


def test_같은_액션은_한_번만_알린다():
    """반복 실행 중에 매 바퀴 알리면 상태줄이 그 메시지로만 가득 찬다."""
    engine, notices = _engine()
    for _ in range(10):
        engine._warn_if_coords_offscreen({"id": "a1", "type": "single"}, [[5000, 3000]])
    assert len(notices) == 1, notices


def test_화면_크기를_모르면_아무_말도_하지_않는다():
    """모르면서 경고하면 멀쩡한 매크로에 겁을 준다."""
    engine, notices = _engine(rect=None)
    engine._warn_if_coords_offscreen({"id": "a1", "type": "single"}, [[5000, 3000]])
    assert notices == [], notices


def test_리허설이_실제로_누르기_전에_알려준다():
    """리허설은 '눌러보기 전에 확인하는' 자리다. 여기서 안 알려주면 알게 되는 시점이
    엉뚱한 곳을 누른 뒤가 된다."""
    engine, notices = _engine()
    engine.dry_run = True
    engine._emit_dry_run = lambda *a, **k: None
    engine._dry_run_tick = lambda: True
    engine._dry_run_simulate_action(
        {"id": "a1", "name": "화면 밖", "type": "single",
         "coords": [[5000, 3000]], "loop_mode": "once"})
    assert any("화면 밖" in n for n in notices), notices


def test_창_기준_좌표는_리허설에서_따지지_않는다():
    """창 기준 좌표는 창 안에서의 위치라 작은 값이 정상이고, 리허설은 창을 해석하지도
    않는다. 여기서 따지면 멀쩡한 매크로마다 경고가 뜬다."""
    engine, notices = _engine()
    engine.dry_run = True
    engine._emit_dry_run = lambda *a, **k: None
    engine._dry_run_tick = lambda: True
    engine._dry_run_simulate_action(
        {"id": "a1", "name": "창 기준", "type": "single", "coord_space": "relative",
         "coords": [[5000, 3000]], "loop_mode": "once"})
    assert not any("화면 밖" in n for n in notices), notices


def test_실행_경로에도_검사가_걸려_있다():
    """좌표가 최종 확정되는 자리에서 봐야 창 기준 좌표도 번역된 뒤에 검사된다."""
    import ast
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(MacroEngine._execute_single_action))
    tree = ast.parse(src)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute)]
    names = [c.func.attr for c in calls]
    assert "_warn_if_coords_offscreen" in names, "실행 경로에 화면 밖 검사가 없습니다."
    assert names.index("_resolve_action_coords") < names.index("_warn_if_coords_offscreen"), \
        "좌표를 번역하기 전에 검사하면 창 기준 액션이 전부 화면 밖으로 보인다."


def test_녹화한_이동이_화면_끝을_스친_것은_경고하지_않는다():
    """마우스를 화면 끝까지 밀면 이동이 (1057, 1083)처럼 몇 픽셀 밖으로 적힌다. 누르는 자리가 아니다."""
    engine, notices = _engine()
    record = {"id": "r", "name": "녹화", "type": "record", "buttons": ["move", "key_down", "left"]}
    engine._warn_if_coords_offscreen(record, [[1057, 1083], [1049, 1080], [500, 500]])
    assert notices == [], notices
    engine._warn_if_coords_offscreen(record, [[1057, 1083], [1049, 1080], [500, 1200]])
    assert "1200" in " ".join(notices) and "1083" not in " ".join(notices), notices
