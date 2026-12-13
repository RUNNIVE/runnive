# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 순서를 지우고 저장한 매크로를 다시 열면 **지운 대로 비어 있는가**.

옛 파일은 실행 순서를 `global_cycle_order`("1-3-2" 같은 글자)로만 적었다. 그래서 읽을 때
그 글자를 보고 실행 순서를 만들어 주는 마이그레이션이 있다.

그 마이그레이션이 "목록이 비어 있기만 하면" 돌아서, **새 파일까지 건드렸다.** 실행 순서를
화면에서 하나씩 다 빼고 저장한 매크로를 다시 열면, 안 쓰는 순서 글자의 기본값 "1"이
사이클 하나를 만들어 냈다 - 지운 적 없는 것이 되살아난 셈이다.

비어 있음과 없음은 다르다. 새 파일은 비어 있어도 그 칸을 반드시 적는다. 칸이 아예 없는
파일만 옛 파일이다.
"""
import json
import os
import tempfile

from macro_core import MacroEngine


def _파일로(data):
    folder = tempfile.mkdtemp(prefix="ornel_legacy_test_")
    path = os.path.join(folder, "시험.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


def _읽기(data):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.load_from_file(_파일로(data))
    return engine


두사이클 = [{"name": "사이클1", "actions": []}, {"name": "사이클2", "actions": []}]


# ── 새 파일: 적힌 대로 읽는다 ────────────────────────────────────────────
def test_비운_실행_순서는_비운_채로_열린다():
    engine = _읽기({
        "schema_version": 1, "cycles":두사이클,
        "global_sequence": [],          # 사용자가 하나씩 다 뺐다
        "global_cycles": [],
        "global_cycle_order": "1",      # 안 쓰는 칸의 기본값이 남아 있다
    })
    assert engine.global_sequence == [], engine.global_sequence
    assert engine.global_cycles == [], engine.global_cycles


def test_적어둔_실행_순서는_그대로_열린다():
    engine = _읽기({
        "schema_version": 1, "cycles": 두사이클,
        "global_sequence": [{"type": "cycle", "cycle_index": 1}],
        "global_cycles": [], "global_cycle_order": "1",
    })
    assert engine.global_sequence == [{"type": "cycle", "cycle_index": 1}]


def test_새_파일의_옛형식_목록은_만들어_내지_않는다():
    """안 쓰는 칸이 조용히 채워지면, 그대로 저장했을 때 파일 내용이 달라진다."""
    engine = _읽기({
        "schema_version": 1, "cycles": 두사이클,
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_cycles": [], "global_cycle_order": "1-2",
    })
    assert engine.global_cycles == [], engine.global_cycles


# ── 옛 파일: 순서 글자를 읽어 되살린다 ──────────────────────────────────
def test_실행_순서_칸이_아예_없는_옛_파일은_순서_글자로_되살린다():
    engine = _읽기({
        "cycles": 두사이클,
        "global_cycle_order": "2-1",     # global_sequence 칸 자체가 없다
    })
    assert [gc["cycle_index"] for gc in engine.global_cycles] == [1, 0]
    assert [s["cycle_index"] for s in engine.global_sequence] == [1, 0]


def test_옛_파일에_순서_글자가_없으면_아무것도_안_만든다():
    engine = _읽기({"cycles": 두사이클, "global_cycle_order": ""})
    assert engine.global_cycles == []
    assert engine.global_sequence == []


def test_옛형식_목록만_있는_파일도_실행_순서로_옮겨진다():
    engine = _읽기({
        "cycles": 두사이클,
        "global_cycles": [{"cycle_index": 1}, {"cycle_index": 0}],
    })
    assert [s["cycle_index"] for s in engine.global_sequence] == [1, 0]
