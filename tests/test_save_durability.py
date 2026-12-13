# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💾 매크로 저장이 갑작스러운 종료에서 파일을 잃지 않는가.

갈아끼우기(os.replace)만으로는 "옛것 아니면 새것"까지만 보장된다. 내용이 아직 OS 캐시에
있는 채로 이름 바꾸기가 먼저 디스크에 닿으면, 전원이 갑자기 나갔을 때 **이름은 새 파일인데
속은 빈** 상태가 남는다 - 원본도 없고 새것도 없다.

자동 저장은 이미 flush+fsync를 하고 있었는데(backend/server.py의 _atomic_write_json),
정작 사용자가 직접 누르는 저장은 안 하고 있었다. 주석은 "자동 저장이 쓰는 방식과 같다"고
적혀 있었지만 같지 않았다.
"""
import ast
import inspect
import io
import json
import os
import tempfile
import textwrap


os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

from macro_core import MacroEngine


def _engine():
    engine = MacroEngine(update_status_callback=lambda m: None)
    engine.actions = {"a1": {"id": "a1", "name": "클릭", "type": "single",
                             "coords": [[10, 20]]}}
    engine.action_order = ["a1"]
    return engine


def test_저장한_파일을_다시_읽을_수_있다():
    engine = _engine()
    folder = tempfile.mkdtemp(prefix="ornel_save_")
    path = os.path.join(folder, "매크로.json")
    engine.save_to_file(path)
    data = json.load(io.open(path, encoding="utf-8"))
    assert data["actions"]["a1"]["name"] == "클릭", data


def test_디스크에_확실히_내려쓴다():
    """fsync가 빠지면 전원이 나갔을 때 이름만 바뀌고 속이 빈 파일이 남는다."""
    src = textwrap.dedent(inspect.getsource(MacroEngine.save_to_file))
    tree = ast.parse(src)
    calls = {n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert "fsync" in calls, "저장이 fsync를 하지 않습니다 - 갑작스러운 종료에 파일을 잃습니다."
    assert "flush" in calls, "버퍼를 비우지 않고 fsync를 부르면 의미가 없습니다."
    assert "replace" in calls or "retry_locked" in calls, "목적지에 바로 쓰면 쓰는 도중 종료에 원본이 사라집니다."


def test_임시_파일_이름이_겹치지_않는다():
    """filepath + '.tmp'로 고정하면 같은 파일을 동시에 저장할 때 서로를 밟는다."""
    src = textwrap.dedent(inspect.getsource(MacroEngine.save_to_file))
    assert "mkstemp" in src, "임시 파일 이름을 고정으로 만들고 있습니다."
    # 주석에는 옛 방식이 설명으로 적혀 있다. 실제 코드만 본다
    # (주석까지 세면 자기 설명에 걸려 넘어진다).
    code = chr(10).join(l for l in src.splitlines() if not l.strip().startswith("#"))
    assert 'filepath + ".tmp"' not in code


def test_저장에_실패하면_원본이_그대로_남는다():
    engine = _engine()
    folder = tempfile.mkdtemp(prefix="ornel_save_")
    path = os.path.join(folder, "매크로.json")
    engine.save_to_file(path)
    before = io.open(path, encoding="utf-8").read()

    # 직렬화할 수 없는 것을 넣어 쓰다가 실패하게 만든다
    class _Nope:
        def __repr__(self):
            raise RuntimeError("직렬화 실패")
    engine.actions["a2"] = {"id": "a2", "bad": _Nope()}
    engine.action_order.append("a2")
    try:
        engine.save_to_file(path)
    except Exception:
        pass
    else:
        raise AssertionError("실패했어야 하는데 그냥 저장됐다")

    assert io.open(path, encoding="utf-8").read() == before, \
        "저장에 실패했는데 원본이 망가졌다"


def test_실패한_임시_파일을_남기지_않는다():
    """쓰다 만 파일이 쌓이면 저장 폴더가 지저분해지고 목록에도 섞인다."""
    engine = _engine()
    folder = tempfile.mkdtemp(prefix="ornel_save_")
    path = os.path.join(folder, "매크로.json")

    class _Nope:
        def __repr__(self):
            raise RuntimeError("직렬화 실패")
    engine.actions["a2"] = {"id": "a2", "bad": _Nope()}
    engine.action_order.append("a2")
    try:
        engine.save_to_file(path)
    except Exception:
        pass
    leftovers = [n for n in os.listdir(folder) if n.endswith(".tmp")]
    assert leftovers == [], f"임시 파일이 남았다: {leftovers}"


def test_자동_저장과_같은_방식을_쓴다():
    """주석이 '자동 저장이 쓰는 방식과 같다'고 말한다 - 실제로 같아야 한다."""
    import backend.server as server
    auto = textwrap.dedent(inspect.getsource(server._atomic_write_json))
    manual = textwrap.dedent(inspect.getsource(MacroEngine.save_to_file))
    for step in ("mkstemp", "flush", "fsync", "replace"):
        assert step in auto and step in manual, f"{step}이(가) 한쪽에만 있습니다."
