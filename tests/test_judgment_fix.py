# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📌 판단 굳히기 - 기록이 늘 같은 답인 AI 판단에 그 답을 적어 두면 AI·사람을 부르지 않는다.

지키는 것:
  - 굳힌 판단은 실행·리허설 모두 아무에게도 묻지 않고 그 답으로 간다(답 변수에도 넣는다). 판단 기록엔 안 남는다.
  - 굳힌 답이 지금 후보에 없으면 다른 후보로 바꾸지 않고 판단 실패로 멈춘다.
  - 굳힐 답은 서버가 기록에서 정한다. 저장한 매크로에서, 저장 안 한 변경이 없을 때만 - 바꾸기 전 모습이 🕘 버전에 남게.
  - 질문·답 형식을 고치면 굳힌 답이 풀린다. .ams v2에 fixed=로 적히고 다시 읽힌다.
"""
import json
import os
import tempfile

import pytest

import script_format
from backend.judgment_history import JudgmentHistory, prompt_hash, summarize
from tests.test_typed_judgment import CHOICE_STEPS, _macro, _recording_engine, _wait

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def _answers(n, **entry):
    return [dict(entry, at=float(i)) for i in range(n)]


def test_늘_같은_예아니오와_적힌_후보만_굳힐_수_있다():
    yes = summarize(_answers(5, kind="boolean", value=True, label="예"), {"agent_prompt": "팝업이 표시됐나?"})
    assert yes["fixable"] == {"value": True, "label": "예"}
    cond = {"agent_prompt": "선택할 것", "agent_output": {"type": "choice", "options": ["A", "B"]}}
    assert summarize(_answers(6, kind="choice", label="B"), cond)["fixable"] == {"value": "B", "label": "B"}
    # 굳히면 안 되는 것: 아직 적다 / 답이 갈렸다 / 질문에 ${변수} / 지문만 남긴 답 / 후보가 바뀌어 없다
    assert summarize(_answers(4, kind="boolean", value=True, label="예"), {})["fixable"] is None
    mixed = _answers(4, kind="boolean", value=True, label="예") + _answers(1, kind="boolean", value=False, label="아니오")
    assert summarize(mixed, {})["fixable"] is None
    assert summarize(_answers(5, kind="boolean", value=True, label="예"), {"agent_prompt": "${상품} 품절?"})["fixable"] is None
    assert summarize(_answers(5, kind="text", hash="abc"), {})["fixable"] is None
    assert summarize(_answers(6, kind="choice", label="C"), cond)["fixable"] is None


def _fixed_choice_engine(folder, fixed_value, records):
    _data, path = _macro(CHOICE_STEPS, folder)
    seen = []
    eng = _recording_engine(seen)
    eng.judgment_record_callback = records.append
    assert eng.load_from_file(path)
    eng.macro_name = "주문 처리"
    (cond,) = [c for c in eng.conditions if c.get("cond_type") == "agent"]
    cond["agent_fixed"] = {"value": fixed_value}
    return eng, seen


def test_굳힌_판단은_아무에게도_묻지_않고_그_답으로_간다():
    records = []
    with tempfile.TemporaryDirectory() as folder:
        eng, seen = _fixed_choice_engine(folder, "#1043", records)
        assert eng.human_judgment_callback is None and eng.agent_checkpoint_callback is None   # 물을 곳이 없다
        eng.start_macro()
        _wait(lambda: not eng.is_running)
    assert seen == ["주문 #1043 처리"]
    assert records == []                       # 물어서 얻은 답이 아니라 기록하지 않는다


def test_굳힌_답이_후보에_없으면_멈춘다():
    records = []
    with tempfile.TemporaryDirectory() as folder:
        eng, seen = _fixed_choice_engine(folder, "#9999", records)
        eng.start_macro()
        _wait(lambda: not eng.is_running)
    assert seen == []                          # 다른 후보로 바꿔 진행하지 않는다


def test_리허설도_굳힌_답으로_가고_묻지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        eng, _seen = _fixed_choice_engine(folder, "#1044", [])
        (cond,) = [c for c in eng.conditions if c.get("cond_type") == "agent"]

        def must_not_ask(_cond):
            raise AssertionError("고정한 판단을 리허설에서 확인했습니다")
        eng._dry_run_ask_condition = must_not_ask
        eng._emit_dry_run = lambda *a, **k: None
        eng.dry_run = True
        eng.is_running = True
        eng._dry_run_check_trigger(cond, {"after_trigger": "resume", "not_detected_action": "skip"})
    assert eng.variables["선택한_주문"] == "#1044"


def test_ams_v2에_fixed로_적히고_다시_읽힌다():
    text = ('version 2\n'
            'condition "팝업" agent "팝업이 표시됐나?" choices ["있음" "없음"] fixed="없음"\n'
            'condition "선택" agent "어느 쪽?" output=choice options ["A" "B"] into=답 fixed="B"\n'
            'variable "답" text=""\n'
            'cycle "c":\n    launch "열기" "notepad.exe"\n')
    data = script_format.parse_script(text, assets_dir=None)
    by_name = {c["name"]: c for c in data["conditions"]}
    assert by_name["팝업"]["agent_fixed"] == {"value": False}
    assert by_name["선택"]["agent_fixed"] == {"value": "B"}
    written = script_format.generate_script(data, assets_dir=None)
    assert 'fixed="없음"' in written and 'fixed="B"' in written
    again = script_format.parse_script(written, assets_dir=None)
    assert {c["name"]: c.get("agent_fixed") for c in again["conditions"]} == {"팝업": {"value": False}, "선택": {"value": "B"}}


@pytest.mark.parametrize("line", [
    'condition "x" agent "q" fixed="모름"',                                 # 예/아니오에 없는 답
    'condition "x" agent "q" output=choice options ["A" "B"] into=n fixed="C"',    # 후보에 없는 답
    'condition "x" agent "q" output=number into=n fixed="3"',              # 숫자 판단은 굳히지 않는다
])
def test_ams_잘못된_fixed는_거절한다(line):
    with pytest.raises(script_format.ScriptParseError, match="고정한 답"):
        script_format.parse_script(f'version 2\n{line}\nvariable "n" value=0\ncycle "c":\n    launch "열기" "notepad.exe"\n', assets_dir=None)


def test_질문이나_형식을_고치면_굳힌_답이_풀린다():
    import backend.server as srv
    cond = {"cond_type": "agent", "agent_prompt": "팝업?", "agent_fixed": {"value": True}}
    srv._apply_agent_fields(cond, {"agent_prompt": "팝업?"})
    assert cond["agent_fixed"] == {"value": True}             # 같은 질문이면 그대로
    srv._apply_agent_fields(cond, {"agent_prompt": "다른 팝업?"})
    assert "agent_fixed" not in cond


@pytest.fixture
def fix_server(monkeypatch):
    import backend.server as srv
    from macro_core import MacroEngine
    folder = tempfile.mkdtemp(prefix="ornel_fix_")
    eng = MacroEngine()
    eng.conditions = [{"name": "팝업", "cond_type": "agent", "agent_prompt": "팝업이 표시됐나?",
                       "agent_checkpoint_id": "팝업"}]
    eng.macro_name = "주간"
    history = JudgmentHistory(folder)
    for i in range(5):
        history.record({"macro": "주간", "condition": "팝업", "prompt_sha": prompt_hash("팝업이 표시됐나?"),
                        "kind": "boolean", "value": True, "label": "예", "at": float(i)})
    snapshots = []
    monkeypatch.setattr(srv, "SAVES_DIR", folder)
    monkeypatch.setattr(srv, "engine", eng)
    monkeypatch.setattr(srv, "judgment_history", history)
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(srv, "snapshot_version", lambda name, **kw: snapshots.append(name))
    eng.save_to_file(os.path.join(folder, "주간.json"))
    srv._remember_opened_file("주간.json")
    return srv, eng, folder, snapshots


def _saved_condition(folder):
    with open(os.path.join(folder, "주간.json"), encoding="utf-8") as handle:
        return json.load(handle)["conditions"][0]


def test_굳히기는_기록의_답을_저장하고_버전을_남긴다(fix_server):
    srv, eng, folder, snapshots = fix_server
    assert not eng.is_dirty()
    res = srv.judgment_fix(srv.JudgmentFixRequest(condition_index=0, filename="주간.json"), None)
    assert res["status"] == "ok" and res["fixed"] == {"value": True}
    assert _saved_condition(folder)["agent_fixed"] == {"value": True}
    assert snapshots == ["주간.json"]                       # 바꾸기 직전 모습이 🕘에 남는다
    res = srv.judgment_fix(srv.JudgmentFixRequest(condition_index=0, filename="주간.json", clear=True), None)
    assert res["status"] == "ok" and "agent_fixed" not in _saved_condition(folder)


def test_저장_안_한_변경이나_다른_파일이면_굳히지_않는다(fix_server):
    srv, eng, folder, _snapshots = fix_server
    res = srv.judgment_fix(srv.JudgmentFixRequest(condition_index=0, filename="다른.json"), None)
    assert res["code"] == "not_saved"
    eng.conditions.append({"name": "새 조건", "cond_type": "variable", "var_name": "x", "var_operator": "==", "var_value": 1})
    assert eng.is_dirty()
    res = srv.judgment_fix(srv.JudgmentFixRequest(condition_index=0, filename="주간.json"), None)
    assert res["code"] == "unsaved_changes"
    assert "agent_fixed" not in eng.conditions[0]


def test_답이_갈린_판단은_굳히지_않는다(fix_server):
    srv, eng, folder, _snapshots = fix_server
    srv.judgment_history.record({"macro": "주간", "condition": "팝업", "prompt_sha": prompt_hash("팝업이 표시됐나?"),
                                 "kind": "boolean", "value": False, "label": "아니오", "at": 9.0})
    res = srv.judgment_fix(srv.JudgmentFixRequest(condition_index=0, filename="주간.json"), None)
    assert res["code"] == "not_fixable" and "agent_fixed" not in eng.conditions[0]
