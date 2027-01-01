# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 9차: 목록(사과/배/귤/포도)을 직접 적어 '목록의 항목마다' 돌리는 매크로.

리허설이 "목록이 아직 비어 있어 한 바퀴만"이라고만 해서 4바퀴를 확인할 수 없었다. 지키는 것:
  - 📥 변수에 값 저장의 '직접 입력한 글자'와, 재료를 아는 ✂️ 텍스트 가공은 리허설에서도 담는다 → 목록마다 반복이 실제 바퀴로 돈다
  - 그때도 화면·클립보드·파일은 건드리지 않는다. 리허설이 끝나면 변수는 시작 전 값으로 돌아간다
  - 비밀이 섞였거나, 리허설이 건너뛴 단계(화면 읽기 등)가 채울 값을 쓰면 예전처럼 담지 않는다(실패 기록도 없다)
  - 목록을 못 채우면 한 바퀴만 보이되, 어느 단계가 채우는지와 실제 실행에서는 항목마다 돈다는 것을 말한다
  - 여러 줄 직접 입력은 .ams로 왕복해도 줄바꿈이 그대로다(변수에 값 저장 칸을 여러 줄로 바꾼 근거)
"""
import pytest

import macro_core
import script_format
from macro_core import MacroEngine


def _engine(monkeypatch, first_step):
    """사이클 0 = 목록 만들기(first_step들), 사이클 1 = '과일' 목록마다 붙여넣기."""
    monkeypatch.setattr(macro_core, "DRY_RUN_STEP_DELAY", 0.0)
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    events = []
    engine.dry_run_event_callback = events.append
    engine.dry_run = True
    engine.is_running = True
    engine._rehearsal_unfilled = set()
    engine._rehearsal_fillers = {}
    engine.variables = {"과일": ""}
    engine._dry_run_variable_originals = dict(engine.variables)
    engine._dry_run_variable_outputs = {}

    # 바깥을 건드리는 길은 하나도 불리면 안 된다.
    def _forbidden(*_a, **_k):
        raise AssertionError("리허설이 화면·클립보드를 변경했다")
    for name in ("_get_clipboard_text", "_set_clipboard_text", "_grab_screen", "_read_screen_text",
                 "_read_screen_code", "_paste_text", "_capture_value", "_text_edit"):
        monkeypatch.setattr(engine, name, _forbidden)

    step_ids = []
    for fields in first_step:
        aid = engine._create_action_entry(fields["type"], [])
        engine.actions[aid].update(fields)
        step_ids.append({"action_id": aid})
    paste = engine._create_action_entry("paste", [])
    engine.actions[paste].update({"name": "과일 입력", "source": "text", "text": "${항목}\n"})
    engine.cycles = [
        {"name": "준비", "loop_mode": "once", "actions": step_ids},
        {"name": "과일마다", "loop_mode": "for_each", "for_each_var": "과일", "actions": [{"action_id": paste}]},
    ]
    rounds = []
    real = engine._dry_run_simulate_action

    def _spy(act):
        if act.get("type") == "paste":
            rounds.append(engine.variables.get("항목"))
        real(act)
    engine._dry_run_simulate_action = _spy
    return engine, events, rounds


def _run(engine):
    engine._execute_cycle_logic_body(0)
    engine._execute_cycle_logic_body(1)


def _messages(events):
    return [e.get("message", "") for e in events]


LITERAL = {"type": "capture_value", "name": "과일 목록", "source": "literal", "var_name": "과일",
           "value": "사과\n배\n귤\n포도"}


def test_직접_적은_목록은_리허설에서도_항목마다_돈다(monkeypatch):
    engine, events, rounds = _engine(monkeypatch, [LITERAL])
    _run(engine)
    assert rounds == ["사과", "배", "귤", "포도"], rounds
    said = _messages(events)
    assert any("4회차: 사과, 배, 귤, 포도" in m for m in said), said
    assert any("리허설에서도 저장합니다" in m for m in said), said
    assert not any("실제로 저장하지 않습니다" in m for m in said), said


def test_리허설이_끝나면_시작_전_값으로_돌아간다(monkeypatch):
    engine, _events, _rounds = _engine(monkeypatch, [LITERAL])
    _run(engine)
    engine._restore_dry_run_variables()
    assert engine.variables["과일"] == ""
    assert "항목" not in engine.variables


def test_직접_적은_글자를_나눈_결과도_돈다(monkeypatch):
    engine, events, rounds = _engine(monkeypatch, [
        {"type": "capture_value", "name": "한 줄", "source": "literal", "var_name": "원문", "value": "사과,배,귤,포도"},
        {"type": "text_edit", "name": "쉼표로 분리", "op": "split", "source_text": "${원문}",
         "separator": ",", "index": "all", "var_name": "과일"},
    ])
    _run(engine)
    assert rounds == ["사과", "배", "귤", "포도"], rounds


def test_화면에서_채우는_목록은_한_바퀴만_보이고_채우는_단계를_말한다(monkeypatch):
    engine, events, rounds = _engine(monkeypatch, [
        {"type": "capture_value", "name": "화면 목록 읽기", "source": "screen_text", "var_name": "과일"}])
    _run(engine)
    assert len(rounds) == 1, rounds
    said = _messages(events)
    assert any("'화면 목록 읽기' 액션이 실제 실행에서 채웁니다" in m and "항목마다 한 회차씩" in m for m in said), said


def test_건너뛴_단계의_값을_쓰는_손질은_담지_않고_실패도_남기지_않는다(monkeypatch):
    engine, events, rounds = _engine(monkeypatch, [
        {"type": "capture_value", "name": "클립보드", "source": "clipboard", "var_name": "원문"},
        {"type": "text_edit", "name": "분리", "op": "split", "source_text": "${원문}",
         "separator": ",", "index": "all", "var_name": "과일"},
    ])
    engine.variables["원문"] = "옛,값"
    failures = []
    monkeypatch.setattr(engine, "_record_failure", lambda *a, **k: failures.append(a))
    _run(engine)
    assert len(rounds) == 1, rounds          # 옛 값 '옛,값'으로 2바퀴를 돌지 않는다
    assert "과일" in engine._rehearsal_unfilled
    assert failures == []


def test_비밀이_섞인_직접_입력은_담지_않는다(monkeypatch):
    engine, _events, rounds = _engine(monkeypatch, [
        dict(LITERAL, value="사과\n${비밀:회사비번}")])
    _run(engine)
    assert engine.variables["과일"] == ""
    assert len(rounds) == 1, rounds


def test_실제_실행의_값_담기는_그대로다():
    """리허설에서만 계산한다 - 실제 실행의 길(_capture_value)은 바뀌지 않았다."""
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.variables = {}
    engine._capture_value(dict(LITERAL))
    assert engine.variables["과일"] == "사과\n배\n귤\n포도"
    assert engine._for_each_items({"for_each_var": "과일"}) == ["사과", "배", "귤", "포도"]


def test_여러_줄_직접_입력은_스크립트로_왕복한다():
    src = ('cycle "준비":\n'
           '    capture "과일 목록" into="과일" from=literal value="사과\\n배\\n귤\\n포도"\n')
    first = script_format.parse_script(src, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    values = [a.get("value") for a in second["actions"].values() if a.get("type") == "capture_value"]
    assert values == ["사과\n배\n귤\n포도"], (values, text)
    assert 'value="사과\\n배\\n귤\\n포도"' in text, text
