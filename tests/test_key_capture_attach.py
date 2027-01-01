# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""키보드 캡처가 **못 붙였을 때 붙였다고 말하지 않는가**.

액션을 지금 선택된 사이클에 붙이는 함수는 번호가 범위를 벗어나면 추가 동작 없이
False를 돌려준다. 부르는 곳 셋 중 둘(add_action, 녹화 커밋)은 먼저 번호를 확인하고
부르는데, 키보드 캡처만 결과를 안 보고 있었다.

못 붙이면 그 액션은 **풀에만 남아 어느 사이클에도 안 들어간다.** 그런데 화면에는
"키보드 추가됨"이 떠서 사용자는 넣은 줄 알고 계속 누른다 - 나중에 사이클이 비어 있는
것을 보고서야 알게 되는데, 그때는 무엇을 다시 해야 하는지도 모른다.
"""
import os
import sys
import tempfile


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    return srv


class _키이벤트:
    def __init__(self, name):
        self.name = name
        self.event_type = "down"


class _캡처판:
    """키보드 캡처 중인 상태를 만든다. 실제 마우스·오버레이는 건드리지 않는다."""

    def __init__(self, srv, cycles, current_idx):
        self.srv = srv
        self.cycles = cycles
        self.current_idx = current_idx
        self.말한것 = []

    def __enter__(self):
        e = self.srv.engine
        self._원래 = (e.actions, e.action_order, e.cycles,
                    getattr(e, "current_cycle_idx", 0), getattr(e, "state", "IDLE"))
        e.actions, e.action_order = {}, []
        e.cycles = self.cycles
        e.current_cycle_idx = self.current_idx
        e.state = "WAITING_KEY"
        self.srv._reset_key_capture_held()   # 잡기를 시작할 때처럼 눌린 키 기억을 비운다
        self._원래상태 = self.srv.broadcast_status
        self._원래저장 = self.srv.save_snapshot
        self._원래갱신 = self.srv.broadcast_state_update
        self.srv.broadcast_status = lambda m, *a, **k: self.말한것.append(str(m))
        self.srv.save_snapshot = lambda *a, **k: None
        self.srv.broadcast_state_update = lambda *a, **k: None
        return self

    def __exit__(self, *exc):
        e = self.srv.engine
        (e.actions, e.action_order, e.cycles,
         e.current_cycle_idx, e.state) = self._원래
        self.srv.broadcast_status = self._원래상태
        self.srv.save_snapshot = self._원래저장
        self.srv.broadcast_state_update = self._원래갱신
        return False


def test_사이클이_있으면_붙고_추가됐다고_말한다():
    srv = _srv()
    with _캡처판(srv, [{"name": "사이클1", "actions": []}], 0) as 판:
        srv._on_key_press_capture_locked(_키이벤트("a"))
        스텝 = srv.engine.cycles[0]["actions"]
        assert len(스텝) == 1, 스텝
        assert len(srv.engine.actions) == 1
    assert [m for m in 판.말한것 if "키보드 추가됨" in m], 판.말한것


def test_붙일_사이클이_없으면_추가됐다고_하지_않는다():
    srv = _srv()
    with _캡처판(srv, [], 0) as 판:
        srv._on_key_press_capture_locked(_키이벤트("a"))
    assert not [m for m in 판.말한것 if "키보드 추가됨" in m], (
        "못 붙였는데 추가됐다고 말합니다: %s" % 판.말한것)
    안내 = [m for m in 판.말한것 if "추가하지 못했습니다" in m]
    assert 안내, 판.말한것
    assert "사이클" in 안내[0], "무엇을 해야 하는지 안 알려줍니다"


def test_못_붙였으면_떠도는_액션을_남기지_않는다():
    """풀에만 남은 액션은 액션 목록에 이유 없이 쌓이고, 저장 파일에도 따라간다."""
    srv = _srv()
    with _캡처판(srv, [], 0) as 판:
        srv._on_key_press_capture_locked(_키이벤트("a"))
        assert srv.engine.actions == {}, srv.engine.actions
        assert srv.engine.action_order == [], srv.engine.action_order


def test_캡처_중이_아니면_아무것도_안_한다():
    srv = _srv()
    with _캡처판(srv, [{"name": "사이클1", "actions": []}], 0) as 판:
        srv.engine.state = "IDLE"
        srv._on_key_press_capture_locked(_키이벤트("a"))
        assert srv.engine.cycles[0]["actions"] == []
        assert srv.engine.actions == {}
    assert not 판.말한것, 판.말한것
