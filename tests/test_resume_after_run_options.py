# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶ 실행 설정 창에서 값을 바꿔도 '중단 지점부터 이어서 시작할까요?'는 그대로 묻는다(2026-11-28 디버깅 r26).

도움말(전체 실행 → 중단 지점부터 이어서 시작하기): 멈춘 뒤 ▶를 다시 누르면 확인창이 먼저 뜨고, 매크로를 **고쳤을 때만** 그 위치를
버린다. 실측: ▶ → 실행 설정 창(🎲 조금씩 다르게·플로팅 바 숨기기·마우스 잡으면 멈추기·다음부터 묻지 않음)의 [확인]이
settings/global로 값을 쓰는데, 그 값들이 멈춘 자리의 '구조 지문'에 들어 있어 하나만 바꿔도 멈춘 자리가 사라졌다 - 확인창 없이
처음부터 돌아, 이미 보낸 것이 또 나갈 수 있었다. 진짜 입력은 쓰지 않는다.
"""
import pytest

from macro_core import MacroEngine


def _engine_with_stop_point():
    engine = MacroEngine()
    engine.macro_name = "업무"
    engine.add_action("single", [(10, 10)])
    engine.last_stop_point = {"macro_name": "업무", "structure": engine._structure_fingerprint(),
                              "seq_index": 0, "cycle_step_index": 0}
    return engine


@pytest.mark.parametrize("field,value", [
    ("use_antiban", False), ("hide_overlay", True), ("stop_on_user_input", True),
    ("takeover_pause", True), ("yield_to_others", True), ("skip_run_options_prompt", True),
])
def test_실행_설정만_바꾸면_멈춘_자리가_남는다(field, value):
    engine = _engine_with_stop_point()
    setattr(engine, field, value)
    assert engine.valid_stop_point() is not None, f"{field}만 변경했는데 정지한 위치가 버려졌다"


def test_변수_값만_바꿔도_남는다():
    engine = _engine_with_stop_point()
    engine.variables["횟수"] = 3.0
    assert engine.valid_stop_point() is not None


def test_매크로를_고치면_버린다():
    engine = _engine_with_stop_point()
    engine.add_action("single", [(20, 20)])
    assert engine.valid_stop_point() is None


def test_실행_설정_창이_쓰는_주소를_거쳐도_남는다(monkeypatch):
    import backend.server as server
    engine = _engine_with_stop_point()
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    res = server.update_global_settings(server.GlobalSettingsRequest(
        use_antiban=False, hide_overlay=True, stop_on_user_input=True, skip_run_options_prompt=True))
    assert res.get("status") != "error", res
    assert engine.valid_stop_point() is not None
