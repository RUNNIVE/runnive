# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔧 복구 방법 저장소 — AI가 "이 고장은 이렇게 고치더라"를 쌓아 두는 곳.

여기에 쌓이는 것은 **AI가 실패할 때마다 부르는 것**이다. 사람이 하나씩 누르는 자리가
아니라서, 재시도 고리 한 번이면 같은 것이 수십 개 들어온다. 그래서 이 저장소에서
지켜야 하는 것은 "잘 저장되는가"보다 **끝없이 커지지 않는가**와 **망가진 파일에서도
조용히 넘어가는가**다.

실제 저장 폴더는 쓰지 않는다(임시 폴더에 저장소를 따로 만든다).
"""
import io
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.agent_recovery import RecoveryRecipeStore, RecoveryRecipeError


def _store(prefix):
    path = os.path.join(tempfile.mkdtemp(prefix=prefix), "recipes.json")
    return RecoveryRecipeStore(path), path


def _save(store, **kwargs):
    kwargs.setdefault("failure_signature", "SIG")
    kwargs.setdefault("workflow_id", "wf")
    kwargs.setdefault("patch", "창을 다시 연다\n")
    kwargs.setdefault("expected_fingerprint", "FP")
    return store.save(**kwargs)


# ── 끝없이 커지지 않는다 ────────────────────────────────────────────────
def test_같은_고장에_같은_패치를_되풀이_저장해도_하나로_남는다():
    """**실측으로 잡은 문제.** 부를 때마다 새 id로 하나씩 쌓여서, AI가 재시도 고리에
    들어가면 똑같은 복구 방법이 50개 생겼다(23KB). 그러면 find가 주는 5개가 전부 같은
    내용인데도 AI는 "고르는 방법이 다섯 가지"로 읽고, 다 해본 뒤에야 같은 것임을 안다."""
    store, path = _store("ornel_test_recdup_")
    첫번째 = _save(store)
    for _ in range(20):
        _save(store)

    담긴것 = json.load(io.open(path, encoding="utf-8"))["recipes"]
    assert len(담긴것) == 1, len(담긴것)
    assert store.find("SIG", "wf")["count"] == 1
    # 같은 것으로 알아본다면 id도 그대로여야 한다 - 새 id를 주면 AI가 방금 저장한
    # 것을 새 방법으로 착각한다.
    assert _save(store)["recipe_id"] == 첫번째["recipe_id"]


def test_패치가_다르면_다른_복구_방법이다():
    """되풀이를 막는다고 서로 다른 방법까지 하나로 묶으면 고칠 방법을 잃는다."""
    store, _ = _store("ornel_test_recdup2_")
    a = _save(store, patch="창을 다시 연다\n")
    b = _save(store, patch="30초 더 기다린다\n")
    assert a["recipe_id"] != b["recipe_id"]
    assert store.find("SIG", "wf")["count"] == 2


def test_개수에_상한이_있다():
    """상한이 없으면 파일이 계속 커지고, 켤 때마다 그 전부를 읽는다
    (실측: 550번 저장에 245KB가 그대로 남았다)."""
    store, _ = _store("ornel_test_reccap_")
    for i in range(store.MAX_RECIPES + 50):
        _save(store, failure_signature=f"SIG{i}")
    assert store.find("SIG0", "wf")["count"] + 0 >= 0     # 터지지 않는다
    남은것 = json.load(io.open(store.path, encoding="utf-8"))["recipes"]
    assert len(남은것) == store.MAX_RECIPES, len(남은것)


def test_상한에_걸려도_실제로_통했던_방법은_남는다():
    """버릴 것을 고를 때 "오래된 것"만 보면, 딱 하나 있는 **검증된** 복구 방법이
    한 번도 안 쓰인 새 것들에 밀려 사라진다 - 그게 가장 값진 것인데."""
    store, _ = _store("ornel_test_reckeep_")
    보물 = _save(store, failure_signature="검증된고장")
    for _ in range(3):
        store.mark_result(보물["recipe_id"], True)

    for i in range(store.MAX_RECIPES + 20):
        _save(store, failure_signature=f"SIG{i}")

    살아있다 = store.get(보물["recipe_id"])
    assert 살아있다["success_count"] == 3


# ── 망가진 파일에서도 조용히 넘어간다 ───────────────────────────────────
def test_기록_파일이_반쯤_망가져도_찾기가_터지지_않는다():
    """**실측으로 잡은 문제.** 바깥 모양만 확인해서, recipes 칸이 없는 파일에서는
    find가 숫자에 .get을 부르며 AttributeError로 죽었다(500 + 스택 추적). 같은 상황에서
    get은 이미 "찾을 수 없습니다"를 깔끔히 내고 있었는데 find만 달랐다."""
    folder = tempfile.mkdtemp(prefix="ornel_test_recbroken_")
    path = os.path.join(folder, "recipes.json")
    io.open(path, "w", encoding="utf-8").write('{"version": 1}')
    store = RecoveryRecipeStore(path)

    결과 = store.find("SIG")
    assert 결과["recipes"] == [] and 결과["count"] == 0, 결과


def test_기록_하나가_망가져도_나머지는_읽힌다():
    """한 줄이 깨졌다고 멀쩡한 복구 방법까지 전부 못 쓰게 되면 안 된다."""
    store, path = _store("ornel_test_recbroken2_")
    좋은것 = _save(store)
    담긴것 = json.load(io.open(path, encoding="utf-8"))
    담긴것["recipes"]["망가진칸"] = "이건 딕셔너리가 아니다"
    io.open(path, "w", encoding="utf-8").write(
        json.dumps(담긴것, ensure_ascii=False))

    결과 = store.find("SIG", "wf")
    assert 결과["count"] == 1, 결과
    assert 결과["recipes"][0]["recipe_id"] == 좋은것["recipe_id"]


def test_읽을_수_없는_파일은_분명한_오류로_말한다():
    """조용히 "복구 방법 없음"으로 넘어가면, 쌓아둔 것이 통째로 안 보이는데도
    아무도 눈치채지 못한다."""
    folder = tempfile.mkdtemp(prefix="ornel_test_recbad_")
    path = os.path.join(folder, "recipes.json")
    io.open(path, "w", encoding="utf-8").write("{이건 JSON이 아니다")
    store = RecoveryRecipeStore(path)
    try:
        store.find("SIG")
        raise AssertionError("깨진 파일을 그냥 넘겼다")
    except RecoveryRecipeError as exc:
        assert exc.code == "recovery_store_read_failed", exc.code


# ── AI가 읽는 숫자가 사실인가 ───────────────────────────────────────────
def test_찾은_개수는_돌려준_개수가_아니라_전체_개수다():
    """둘을 같게 두면 5개를 받은 AI가 그것이 전부인지 더 있는지 알 수 없다."""
    store, _ = _store("ornel_test_reccount_")
    for i in range(9):
        _save(store, patch=f"방법 {i}\n")
    결과 = store.find("SIG", "wf", limit=3)
    assert len(결과["recipes"]) == 3, len(결과["recipes"])
    assert 결과["count"] == 9, 결과["count"]


def test_저장은_디스크에_밀어_넣은_뒤에_바꿔치기한다():
    """전원이 끊기면 내용이 빈 새 파일이 멀쩡한 옛 파일을 덮어쓴 채로 남는다.
    자격증명·AI 연결 저장소와 같은 규칙이다."""
    import inspect
    소스 = inspect.getsource(RecoveryRecipeStore._save_unlocked)
    assert "flush()" in 소스 and "fsync" in 소스, 소스
