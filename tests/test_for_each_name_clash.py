# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""목록 반복의 세 변수가 **겹치면** 알아채는가.

"목록의 줄마다 이 사이클을 한 번씩" 기능은 변수를 셋 쓴다 - 돌 목록이 든 변수,
이번 항목이 담길 변수, 몇 번째인지 담길 변수. 이름을 사용자가 각각 정하는데, 둘이
같아지면 **실행 중에 서로 덮어쓴다.**

  - 항목 == 목록: 한 바퀴마다 항목이 목록을 덮어쓴다. 첫 바퀴들은 멀쩡히 돌지만
    (목록을 미리 읽어 두므로), **이 사이클을 두 번째로 돌 때는 목록에 마지막 항목
    하나만 남는다.** "파일 10개 처리"를 두 번 돌리면 10개 → 1개가 된다.
  - 번호 == 항목: 번호가 항목을 덮어써서 ${항목}에는 늘 숫자만 담긴다. 그 변수를
    쓰는 모든 액션이 엉뚱해진다.

둘 다 **조용하다.** 첫 바퀴가 제대로 도는 것을 본 사용자는 설정이 맞다고 믿는다.
"""
import os
import tempfile

from macro_core import MacroEngine


def _엔진(변수):
    e = MacroEngine()
    e.말 = []
    e.update_status = lambda m: e.말.append(str(m))
    e.variables = dict(변수)
    return e


def _겹침안내(cycle, 변수=None):
    e = _엔진(변수 or {"목록": "가\n나\n다"})
    e._for_each_items(cycle)
    return [m for m in e.말 if "서로 다른 이름" in m]


# ── 실행할 때(저장 파일·AI가 쓴 매크로가 지나는 길) ──────────────────────────
def test_항목이_목록을_덮어쓰면_알린다():
    안내 = _겹침안내({"name": "파일처리", "for_each_var": "목록",
                  "for_each_item_var": "목록"})
    assert 안내, "알림 없이 넘어갔습니다"
    assert "두 번째로 실행할 때" in 안내[0], "왜 문제인지 안 알려줍니다: %s" % 안내[0]
    assert "파일처리" in 안내[0], "어느 사이클인지 안 알려줍니다: %s" % 안내[0]


def test_번호가_항목을_덮어쓰면_알린다():
    안내 = _겹침안내({"name": "c", "for_each_var": "목록",
                  "for_each_item_var": "같은것", "for_each_index_var": "같은것"})
    assert 안내, "알림 없이 넘어갔습니다"
    assert "숫자만" in 안내[0], 안내[0]


def test_번호가_목록을_덮어쓰면_알린다():
    안내 = _겹침안내({"name": "c", "for_each_var": "목록",
                  "for_each_index_var": "목록"})
    assert 안내, "알림 없이 넘어갔습니다"


def test_기본_이름끼리도_본다():
    """항목 변수를 안 정하면 기본이 '항목'이다 - 목록 변수가 '항목'이면 그대로 겹친다."""
    안내 = _겹침안내({"name": "c", "for_each_var": "항목"}, {"항목": "가\n나"})
    assert 안내, "기본 이름과의 겹침을 놓칩니다"


def test_안_겹치면_아무_말도_안_한다():
    """멀쩡한 설정에 경고가 붙으면 실행 로그가 쓸모없어진다."""
    안내 = _겹침안내({"name": "c", "for_each_var": "목록",
                  "for_each_item_var": "지금파일", "for_each_index_var": "번호"})
    assert not 안내, 안내


def test_같은_사이클은_한_번만_알린다():
    """목록 반복은 바퀴마다 이 검사를 지난다 - 매번 알리면 로그가 덮인다."""
    e = _엔진({"목록": "가\n나\n다"})
    cycle = {"name": "c", "for_each_var": "목록", "for_each_item_var": "목록"}
    for _ in range(5):
        e._for_each_items(cycle)
    assert len([m for m in e.말 if "서로 다른 이름" in m]) == 1, e.말


def test_첫_바퀴들은_그대로_돈다():
    """알리되 고치지는 않는다 - 무엇을 하려던 것인지 알 수 없고, 첫 바퀴는 멀쩡하다."""
    e = _엔진({"목록": "가\n나\n다"})
    cycle = {"name": "c", "for_each_var": "목록", "for_each_item_var": "목록"}
    items = e._for_each_items(cycle)
    assert items == ["가", "나", "다"], items


# ── 저장할 때(화면이 지나는 길) ──────────────────────────────────────────────
def _사이클고치기(**kw):
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    원래 = list(srv.engine.cycles)
    원래저장 = srv.save_snapshot
    try:
        srv.save_snapshot = lambda *a, **k: None
        srv.engine.cycles = [{"name": "시험사이클", "actions": []}]
        요청 = srv.CycleEditRequest(cycle_index=0, loop_mode="for_each", **kw)
        return srv.edit_cycle(요청)
    finally:
        srv.engine.cycles = 원래
        srv.save_snapshot = 원래저장


def test_저장_자체를_거절한다():
    답 = _사이클고치기(for_each_var="목록", for_each_item_var="목록")
    assert 답.get("status") == "error", "겹치는 설정을 그대로 저장했습니다: %s" % 답
    assert "항목 변수에 다른 이름" in str(답.get("message")), 답


def test_멀쩡한_설정은_저장된다():
    답 = _사이클고치기(for_each_var="목록", for_each_item_var="지금파일",
                  for_each_index_var="번호")
    assert 답.get("status") != "error", 답
