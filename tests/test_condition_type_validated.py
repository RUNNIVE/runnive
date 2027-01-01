# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""모르는 **조건 종류**로도 조건이 만들어지던 것.

조건 만들기·고치기 API는 종류를 전혀 안 봤다. 그래서 "이미지"(한글)나 "img" 같은 값도
그대로 받아 조건을 만들고 **"조건 추가됨"**이라고 답했다.

그렇게 생긴 조건은 종류에 맞는 칸이 하나도 없어서 **영영 안 걸리는데**, 화면의 조건
목록에는 멀쩡히 보인다. 사용자에게는 "트리거가 왜 안 먹지"만 남는다.

화면은 고정된 고르개라 여기 걸릴 일이 없다. 막는 대상은 **AI 에이전트가 이 API를 직접
부르는 경우**다 - 이 제품이 "AI 에이전트의 부품"인 이상 그쪽이 주된 입구다.

엔진은 실행할 때 알려주게 고쳤지만(test_unknown_kinds), 만들 때 막는 것이 먼저다 -
실행해 봐야 아는 것보다 저장하는 순간 아는 편이 낫다.
"""
import os
import tempfile

import macro_core


def _서버():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    return srv


class _조건판:
    """조건 목록만 잠깐 비워 두고 되돌린다."""

    def __enter__(self):
        self.srv = _서버()
        self._원래 = list(self.srv.engine.conditions)
        self._원래저장 = self.srv.save_snapshot
        self._원래알림 = self.srv.broadcast_status
        self._원래갱신 = self.srv.broadcast_state_update
        self.srv.engine.conditions = []
        self.srv.save_snapshot = lambda *a, **k: None
        self.srv.broadcast_status = lambda *a, **k: None
        self.srv.broadcast_state_update = lambda *a, **k: None
        return self

    def __exit__(self, *e):
        self.srv.engine.conditions = self._원래
        self.srv.save_snapshot = self._원래저장
        self.srv.broadcast_status = self._원래알림
        self.srv.broadcast_state_update = self._원래갱신
        return False


def test_모르는_종류로는_못_만든다():
    with _조건판() as P:
        for 나쁜것 in ("이미지", "img", "IMAGE", "", "모르는것"):
            답 = P.srv.add_condition(P.srv.ConditionAddRequest(
                cond_type=나쁜것, name="시험조건"))
            assert 답.get("status") == "error", "%r 로 조건을 만들었습니다: %s" % (나쁜것, 답)
            assert "사용할 수 있는 값" in str(답.get("message")), 답
        assert P.srv.engine.conditions == [], "거절해 놓고 목록에 추가했습니다"


def test_아는_종류는_예전처럼_만들어진다():
    with _조건판() as P:
        for 종류 in macro_core.CONDITION_TYPES:
            답 = P.srv.add_condition(P.srv.ConditionAddRequest(
                cond_type=종류, name="조건-" + 종류,
                images=["x"] if 종류 == "image" else None,
                texts=["확인"] if 종류 == "text" else None,
                var_name="v" if 종류 == "variable" else None,
                signal_name="s" if 종류 == "signal" else None))
            assert 답.get("status") == "added", (종류, 답)
        assert len(P.srv.engine.conditions) == len(macro_core.CONDITION_TYPES)


def test_고칠_때도_막는다():
    """만들 때 거절하는 것은 고칠 때도 거절해야 한다 - 이 저장소에서 여러 번 어긋났던 쌍이다."""
    with _조건판() as P:
        P.srv.engine.conditions = [{"cond_type": "image", "name": "원래조건",
                                    "images": ["x"], "threshold": 0.8}]
        답 = P.srv.edit_condition(P.srv.ConditionEditRequest(index=0, cond_type="모르는것"))
        assert 답.get("status") == "error", "수정로는 통과합니다: %s" % 답
        assert P.srv.engine.conditions[0]["cond_type"] == "image", "값을 변경했습니다"


def test_서버가_엔진의_목록을_쓴다():
    """여기 따로 베껴 두면 언젠가 한쪽이 뒤처진다 - 그때 어느 쪽이 맞는지 알 수 없다."""
    srv = _서버()
    for 종류 in macro_core.CONDITION_TYPES:
        assert srv._condition_type_error(종류) is None, 종류
    assert srv._condition_type_error("절대없는종류") is not None
