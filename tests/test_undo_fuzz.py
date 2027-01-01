# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 취소를 **무작위 편집**으로 흔들어 본다.

되돌리기는 차이(diff) 기반이다 - 무엇이 바뀌었는지를 기록하고 그 차이만 거꾸로
적용한다. 목록의 중간 삽입·삭제가 여러 탭에 걸쳐 섞이면 어긋나기 쉬운데, 그런 조합은
손으로 다 적을 수가 없다. 그래서 씨앗을 고정한 난수로 편집을 만들어 흔든다.

지키는 선은 둘뿐이고, **범위→칸을 짐작하지 않고 편집 기록에서 직접 읽어** 본다:
  - 그 편집이 건드린 자리는 전부 편집 직전 값으로 돌아간다.
  - 그 편집이 안 건드린 자리는 하나도 안 바뀐다.

두 번째가 이 모듈의 존재 이유다. 예전 되돌리기는 매크로 전체 사진 한 줄이라, 사이클
탭에서 누르면 액션 탭에서 한 일이 되살아났다.

**"액션 탭을 되돌렸는데 사이클 칸이 바뀌면 안 된다"는 기준은 틀렸다** - 액션을 지우면
그 액션을 쓰던 사이클 스텝도 같이 빠지고, 되돌릴 때 둘 다 돌아와야 한다. 액션만
돌아오면 사이클 속 자리가 영영 빈다. 그래서 '범위'가 아니라 '건드린 자리'로 본다.
"""
import copy
import random

from backend.undo_history import UndoHistory, _NoPath, _get, _jsonish_equal


def _새상태():
    return {
        "actions": {"A%d" % i: {"id": "A%d" % i, "name": "액션%d" % i, "type": "single",
                                "coords": [(i, i)]} for i in range(3)},
        "action_order": ["A0", "A1", "A2"],
        "cycles": [{"name": "사이클%d" % i,
                    "actions": [{"action_id": "A%d" % (i % 3), "interval": 1.0}]}
                   for i in range(2)],
        "current_cycle_idx": 0,
        "conditions": [{"name": "조건%d" % i, "cond_type": "image"} for i in range(2)],
        "variables": {"v%d" % i: float(i) for i in range(2)},
        "variable_initial": {"v%d" % i: float(i) for i in range(2)},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
    }


def _무작위편집(st, rnd):
    """한 가지를 바꾸고 어느 탭에서 한 일인지 돌려준다."""
    고를것 = ["액션추가", "사이클추가", "사이클이름", "조건추가", "변수추가", "스텝추가"]
    if st["action_order"]:
        고를것 += ["액션이름", "액션삭제", "액션순서"]
    if len(st["cycles"]) > 1:
        고를것 += ["사이클삭제"]
    if st["conditions"]:
        고를것 += ["조건이름"]
    무엇 = rnd.choice(고를것)

    if 무엇 == "액션이름":
        st["actions"][rnd.choice(st["action_order"])]["name"] = "이름%d" % rnd.randrange(1000)
        return "action"
    if 무엇 == "액션삭제":
        aid = rnd.choice(st["action_order"])
        st["action_order"].remove(aid)
        st["actions"].pop(aid, None)
        for c in st["cycles"]:
            c["actions"] = [s for s in c["actions"] if s.get("action_id") != aid]
        return "action"
    if 무엇 == "액션순서":
        rnd.shuffle(st["action_order"])
        return "action"
    if 무엇 == "액션추가":
        aid = "N%d" % rnd.randrange(100000)
        st["actions"][aid] = {"id": aid, "name": "새액션", "type": "right", "coords": [(1, 1)]}
        st["action_order"].append(aid)
        return "action"
    if 무엇 == "사이클추가":
        st["cycles"].append({"name": "새사이클%d" % rnd.randrange(1000), "actions": []})
        return "cycle"
    if 무엇 == "사이클삭제":
        st["cycles"].pop(rnd.randrange(len(st["cycles"])))
        st["current_cycle_idx"] = min(st["current_cycle_idx"], len(st["cycles"]) - 1)
        return "cycle"
    if 무엇 == "사이클이름":
        rnd.choice(st["cycles"])["name"] = "변경된%d" % rnd.randrange(1000)
        return "cycle"
    if 무엇 == "스텝추가":
        if st["action_order"]:
            rnd.choice(st["cycles"])["actions"].append(
                {"action_id": rnd.choice(st["action_order"]), "interval": 1.0})
        return "cycle"
    if 무엇 == "조건추가":
        st["conditions"].append({"name": "새조건%d" % rnd.randrange(1000), "cond_type": "text"})
        return "condition"
    if 무엇 == "조건이름":
        rnd.choice(st["conditions"])["name"] = "조건바뀜%d" % rnd.randrange(1000)
        return "condition"
    n = "새변수%d" % rnd.randrange(1000)
    st["variables"][n] = float(rnd.randrange(10))
    st["variable_initial"][n] = 0.0
    return "action"


def _편집묶음(씨앗, 개수범위=(1, 6)):
    """한 묶음 편집하고 (기록, 처음, 끝, history)를 돌려준다."""
    rnd = random.Random(씨앗)
    h = UndoHistory()
    상태 = _새상태()
    처음 = copy.deepcopy(상태)
    기록 = []
    for _ in range(rnd.randrange(*개수범위)):
        전 = copy.deepcopy(상태)
        힌트 = _무작위편집(상태, rnd)
        if 상태 == 전:
            continue
        e = h.record(전, copy.deepcopy(상태), scope_hint=힌트)
        if e:
            기록.append(e.scope)
    return h, 기록, 처음, copy.deepcopy(상태), rnd


def test_전부_되돌리면_처음으로_돌아간다():
    어긋남 = []
    돌린것 = 0
    for 씨앗 in range(120):
        h, 기록, 처음, 끝, _ = _편집묶음(씨앗)
        if not 기록:
            continue
        돌린것 += 1
        현재 = copy.deepcopy(끝)
        for scope in reversed(기록):
            답 = h.undo(scope, 현재)
            if 답.get("status") == "conflict":
                답 = h.undo(scope, 현재, force=True)
            현재 = 답.get("state", 현재)
        if 현재 != 처음:
            어긋남.append((씨앗, [k for k in 처음 if 현재.get(k) != 처음.get(k)]))
    assert 돌린것 >= 80, "편집이 거의 안 만들어졌습니다: %d묶음" % 돌린것
    assert not 어긋남, "전부 되돌렸는데 처음과 다릅니다: %s" % 어긋남[:3]


def test_되돌린_뒤_다시_실행하면_끝_상태로_돌아온다():
    어긋남 = []
    for 씨앗 in range(120):
        h, 기록, _처음, 끝, _ = _편집묶음(씨앗)
        if not 기록:
            continue
        현재 = copy.deepcopy(끝)
        for scope in reversed(기록):
            답 = h.undo(scope, 현재)
            if 답.get("status") == "conflict":
                답 = h.undo(scope, 현재, force=True)
            현재 = 답.get("state", 현재)
        for scope in 기록:
            답 = h.redo(scope, 현재)
            if 답.get("status") == "conflict":
                답 = h.redo(scope, 현재, force=True)
            현재 = 답.get("state", 현재)
        if 현재 != 끝:
            어긋남.append((씨앗, [k for k in 끝 if 현재.get(k) != 끝.get(k)]))
    assert not 어긋남, "다시 실행했는데 끝 상태와 다릅니다: %s" % 어긋남[:3]


def test_한_탭을_되돌려도_다른_탭이_한_일은_남는다():
    """이 모듈의 존재 이유. 건드린 자리만 돌아가고 나머지는 그대로여야 한다."""
    어긋남 = []
    충돌 = 0
    돌린것 = 0
    for 씨앗 in range(250):
        h, 기록, _처음, 끝, rnd = _편집묶음(20000 + 씨앗, (2, 9))
        if len(기록) < 2:
            continue
        돌린것 += 1
        고른범위 = rnd.choice(기록)
        쌓인것 = h.entries(고른범위, "undo")
        if not 쌓인것:
            continue
        되돌릴것 = 쌓인것[-1]
        건드린칸 = {c[0][0] for c in 되돌릴것.changes}

        맨끝 = copy.deepcopy(끝)
        답 = h.undo(고른범위, 맨끝)
        if 답.get("status") == "conflict":
            충돌 += 1
            assert 답.get("fields"), "충돌인데 어느 칸인지 안 알려줍니다: %s" % 답
            continue
        assert 답.get("status") in ("ok", "success"), 답
        뒤 = 답["state"]

        for 칸 in (set(맨끝) | set(뒤)) - 건드린칸:
            if 뒤.get(칸) != 맨끝.get(칸):
                어긋남.append((씨앗, "안 변경한 칸 '%s'이 변경됨" % 칸))

        for path, before, after in 되돌릴것.changes:
            try:
                되돌리기전 = _get(맨끝, path)
            except _NoPath:
                continue
            if not _jsonish_equal(되돌리기전, after):
                continue        # 그 뒤 다른 편집이 이 자리를 또 바꿨다
            try:
                지금 = _get(뒤, path)
            except _NoPath:
                지금 = _NoPath
            if 지금 is _NoPath and before is _NoPath:
                continue
            if not _jsonish_equal(지금, before):
                어긋남.append((씨앗, "변경한 위치가 안 돌아감: %s" % (path,)))

    assert 돌린것 >= 150, "탭을 오가는 묶음이 거의 안 만들어졌습니다: %d" % 돌린것
    assert not 어긋남, "어긋남 %d건: %s" % (len(어긋남), 어긋남[:3])
