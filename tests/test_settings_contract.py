# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면에서 고칠 수 있게 보이는 설정은 실제로 고쳐지고, 왕복해도 남아 있어야 한다.

화면에 입력칸이 있고 값도 보내는데 서버 모델에 그 필드가 없으면, Pydantic이 조용히
버리고 화면에는 "수정됨"이 뜬다. 사용자는 고쳤다고 믿지만 실행은 옛 값을 쓴다 -
오류도 안 나므로 알아챌 방법이 없다.

실제 저장 폴더는 쓰지 않는다 - 임시 폴더와 가짜 엔진만 쓴다.
"""
import os
import tempfile


def _server(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from macro_core import MacroEngine
    srv.engine = MacroEngine()
    srv.engine.update_status = lambda m: None
    srv.engine.conditions = []
    return srv


def test_프로그램_신호_조건의_신호_이름을_고칠_수_있다():
    """화면(#cond-signal-name)은 기존 값을 불러와 보여주고 main.js도 새 값을 보내는데,
    서버 모델에 필드가 없어 조용히 버려지던 자리다. 오타 하나를 고치려면 조건을 지우고
    다시 만드는 수밖에 없었다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_sig_"))
    e = srv.engine

    srv.add_condition(srv.ConditionAddRequest(
        cond_type="signal", name="백업대기", signal_name="백업완료", signal_expect="ok"))
    assert e.conditions[0]["signal_name"] == "백업완료"

    srv.edit_condition(srv.ConditionEditRequest(
        index=0, name="백업대기", cond_type="signal",
        signal_name="backup_done", signal_expect="any"))

    assert e.conditions[0]["signal_name"] == "backup_done", \
        "신호 이름을 수정했는데 옛 값이 그대로다"
    assert e.conditions[0]["signal_expect"] == "any", \
        "대기할 상태를 수정했는데 옛 값이 그대로다"


def test_신호_이름의_앞뒤_공백은_만들_때와_고칠_때가_같다():
    """저장되는 모양이 다르면 "왜 이 신호만 안 잡히지"가 된다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_sig2_"))
    srv.add_condition(srv.ConditionAddRequest(
        cond_type="signal", name="A", signal_name="  띄어쓰기  ", signal_expect="ok"))
    assert srv.engine.conditions[0]["signal_name"] == "띄어쓰기"
    srv.edit_condition(srv.ConditionEditRequest(
        index=0, signal_name="  다른이름  "))
    assert srv.engine.conditions[0]["signal_name"] == "다른이름"


def test_전체_반복_횟수가_시간_무한_모드에서도_남는다():
    """전체 실행을 "시간"이나 "무한"으로 두면 스크립트 헤더에는 횟수가 안 적힌다.
    그때 헤더의 기본값 1을 그대로 받아쓰면, 스크립트 모드를 한 번 다녀오는 것만으로
    사용자가 넣어둔 횟수가 1로 돌아갔다(값은 state의 preserve에 실려 온다)."""
    import script_format
    assets = tempfile.mkdtemp(prefix="ornel_test_loop_")

    def 왕복(mode, count):
        state = {
            "actions": {}, "action_order": [],
            "cycles": [{"name": "C", "actions": []}], "conditions": [],
            "global_sequence": [{"type": "cycle", "cycle_index": 0}],
            "global_loop_mode": mode, "global_loop_count": count,
            "global_loop_duration": 45.0, "global_loop_duration_unit": "m",
            "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
        }
        text = script_format.generate_script(state, assets_dir=assets)
        return script_format.parse_script(text, assets_dir=assets)

    for mode in ("duration", "infinite", "count"):
        out = 왕복(mode, 5)
        assert out["global_loop_count"] == 5, f"{mode} 모드에서 횟수 5가 사라졌다: {out['global_loop_count']}"
        assert out["global_loop_mode"] == mode


def test_손으로_쓴_스크립트는_헤더가_말하는_대로_읽는다():
    """state 줄이 없으면 되돌릴 값 자체가 없으므로 헤더를 그대로 따라야 한다."""
    import script_format
    assets = tempfile.mkdtemp(prefix="ornel_test_loop2_")
    본문 = 'cycle "C":\n    click "A" at (1, 2)\n\nsequence repeat {}:\n    run cycle "C"\n'
    assert script_format.parse_script(본문.format("3"), assets_dir=assets)["global_loop_count"] == 3
    assert script_format.parse_script(본문.format("infinite"), assets_dir=assets)["global_loop_count"] == 1
