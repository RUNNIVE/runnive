# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 14차(2026-11-22, 목록마다 되풀이·횟수 세며 다시 해 보기)에서 고친 것 - 엔진 쪽.

리허설이 읽기만 하는 파일 단계를 실제로 읽는 것은 '리허설은 바깥을 바꾸지 않는다'·'AI 리허설은 허락 없이 돈다'와 맞닿아
있어 둘 다 지킨다: 사람이 앱에서 누른 리허설만, 있는지·크기·읽기·목록만(쓰기·지우기·옮기기는 그대로 하지 않음)."""
import os

from macro_core import MacroEngine


def _engine(origin="human"):
    engine = MacroEngine.__new__(MacroEngine)
    engine.variables = {}
    engine._run_secret_inputs = set()
    engine._rehearsal_unfilled = set()
    engine.rehearsal_origin = origin
    engine.dry_run = True
    engine.update_status = None
    return engine


def _read(path, op="read", var="명단"):
    return {"type": "file_op", "op": op, "path": str(path), "var_name": var, "name": "명단 읽기"}


def test_사람이_누른_리허설은_명단_파일을_읽는다(tmp_path):
    names = tmp_path / "명단.txt"
    names.write_text("김민수\n이지은\n박서준\n", encoding="utf-8")
    var, value = _engine()._rehearsal_pure_value(_read(names))
    assert var == "명단" and value.split("\n")[:3] == ["김민수", "이지은", "박서준"]
    assert _engine()._rehearsal_pure_value(_read(tmp_path, op="list", var="파일목록"))[1].count("명단.txt") == 1


def test_AI_리허설과_바꾸는_작업과_모르는_경로는_읽지_않는다(tmp_path):
    names = tmp_path / "명단.txt"
    names.write_text("김민수\n", encoding="utf-8")
    assert _engine("agent")._rehearsal_pure_value(_read(names)) is None, "AI 리허설이 파일을 읽었다"
    for op in ("write", "append", "delete", "move", "copy", "mkdir"):
        assert _engine()._rehearsal_pure_value(_read(names, op=op)) is None, op
    assert _engine()._rehearsal_pure_value(_read(tmp_path / "없음.txt")) is None
    assert _engine()._rehearsal_pure_value(_read("상대경로.txt")) is None
    engine = _engine()
    engine._rehearsal_unfilled = {"폴더"}
    assert engine._rehearsal_pure_value(_read("${폴더}\명단.txt")) is None
    assert os.path.exists(names) and names.read_text(encoding="utf-8") == "김민수\n"


def test_리허설_질문에_지금_회차를_붙이고_다음_줄에_남기지_않는다():
    engine = _engine()
    said = []
    engine._emit_dry_run = lambda kind, text, **extra: said.append(text)
    engine._dry_run_emitted = 0
    engine.current_global_run_count = 0
    engine.is_running = False
    engine._dry_run_round_marker(("sequence", 1), "전체 실행: 3번까지 계산", "count", 1, 3)
    engine._dry_run_ask_condition({"cond_type": "variable", "var_name": "x", "var_operator": "==", "var_value": 1})
    assert said[-1].startswith("[전체 실행: 3번까지 계산 3번 · 2/3회차]"), said[-1]
    engine._dry_run_round_marker(("global", 0), "전체 반복", "count", 1, 3)
    assert engine._dry_run_last_round.startswith("전체 실행"), "전체 반복 표시는 질문 앞 '[전체 반복 N바퀴째]'가 맡는다"
