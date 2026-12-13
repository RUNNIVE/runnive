# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면에서 평범하게 만든 매크로는 스크립트 글(v2)로 옮겨진다(2026-11-07 실제 앱 확인).

화면의 만들기 창이 기본으로 고르는 값(첫 선택지)으로 액션을 하나만 만들어도 매크로 전체가 글로 옮겨지지
않았다 - 스크립트 탭과 AI의 워크플로 읽기(get_workflow_source)가 "실행 의미가 달라져 저장하지 않았습니다"로
막혔다. 까닭은 셋이었다:
  1. 파일·웹·프로그램·명령 액션의 '실패하면: 계속 진행'(on_error=continue) - 글은 기본값이라 적지 않고,
     견주기는 '칸 없음 = 계속'을 몰랐다.
  2. 글자 손질의 '못 찾으면: 그대로'(on_no_match=keep) - 같은 까닭.
  3. 글자 변수(시작값 "")에 '숫자만 남기기'가 숫자를 담은 채 저장한 변수 - 글 문법이 지금 값과 시작값의
     종류가 다른 변수를 적지 못했다.
여기서는 서버의 실제 만들기 함수에 화면의 선택지 값을 넣어 만들고(화면과 같은 길), 글로 옮겨 본다.
"""
import copy
import os
import re
import tempfile
import types

import pytest

import script_format as sf
import script_v2_writer as w
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = tempfile.mkdtemp(prefix="ornel_ui_defaults_")
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()


def _options(select_id):
    """index.html의 선택칸이 내놓는 값들(화면 순서 - 첫 값이 만들기 창의 기본값)."""
    m = re.search(r'<select[^>]*id="' + re.escape(select_id) + r'"[^>]*>(.*?)</select>', HTML, re.S)
    assert m, select_id
    return re.findall(r'<option[^>]*value="([^"]*)"', m.group(1))


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    engine = MacroEngine(update_status_callback=lambda message: None)
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    return server


def _export(engine):
    state = copy.deepcopy(engine.macro_data_dict())
    state["global_sequence"] = [{"type": "cycle", "cycle_index": 0, "loop_count": 1}]
    text = sf.generate_script(state, assets_dir=ASSETS)        # 실행 의미가 바뀌면 여기서 거절한다
    parsed = sf.parse_script(text, assets_dir=ASSETS)
    assert w.runtime_difference(w.runtime_view(state), w.runtime_view(parsed)) is None
    return text, parsed


def _make(server, kind, on_error):
    s = server
    if kind == "file_op":
        return s.create_file_op(s.FileOpCreateRequest(cycle_index=0, op="exists", path="C:/a.txt", var_name="있나",
                                                       on_error=on_error))
    if kind == "browser":
        return s.create_browser(s.BrowserCreateRequest(cycle_index=0, op="goto", url="https://example.com/",
                                                       on_error=on_error))
    if kind == "process_ctl":
        return s.create_process_ctl(s.ProcessCtlCreateRequest(cycle_index=0, op="wait_exit", process_name="notepad.exe",
                                                              timeout=60, on_error=on_error))
    if kind == "run_command":
        return s.create_run_command(s.RunCommandCreateRequest(cycle_index=0, command="echo hi", shell="cmd",
                                                              output_var="결과", on_error=on_error))
    raise AssertionError(kind)


ON_ERROR_SELECTS = {"file_op": "fo-on-error", "browser": "br-on-error", "process_ctl": "pc-on-error",
                    "run_command": "rc-on-error"}


@pytest.mark.parametrize("kind", sorted(ON_ERROR_SELECTS))
def test_실패하면_선택지마다_만든_액션이_글로_옮겨진다(server, kind):
    choices = _options(ON_ERROR_SELECTS[kind])
    assert choices[0] == "continue"            # 만들기 창의 기본값 - 이것이 막혔었다
    for choice in choices:
        server.engine = MacroEngine(update_status_callback=lambda message: None)
        res = _make(server, kind, choice)
        assert res.get("status") == "created", res
        _text, parsed = _export(server.engine)
        back = next(iter(parsed["actions"].values()))
        assert (back.get("on_error") or "continue") == choice


@pytest.mark.parametrize("op", ["replace", "extract", "split", "number", "substring", "trim"])
def test_글자_손질은_못_찾으면_선택지마다_글로_옮겨진다(server, op):
    choices = _options("te-no-match")
    assert choices[0] == "keep"
    extra = {"replace": dict(find="a", replace_with="b"), "extract": dict(pattern="a+", group=1),
             "split": dict(separator=",", index="0"), "substring": dict(start=0, length=2)}.get(op, {})
    for choice in choices:
        server.engine = MacroEngine(update_status_callback=lambda message: None)
        res = server.create_text_edit(server.TextEditCreateRequest(
            cycle_index=0, var_name="값", op=op, source_text="가격: 1,200원", on_no_match=choice, **extra))
        assert res.get("status") == "created", res
        _export(server.engine)


def test_숫자를_담은_글자_변수도_글로_옮겨진다(server):
    """'숫자만 남기기'로 새 변수에 값을 담는 매크로를 한 번 돌리고 저장한 모양(실제 앱 재현과 같다)."""
    res = server.create_text_edit(server.TextEditCreateRequest(
        cycle_index=0, var_name="가격", op="number", source_text="가격: 1,200원"))
    assert res.get("status") == "created"
    engine = server.engine
    assert engine.variables["가격"] == "" and engine.variable_initial["가격"] == ""   # 화면이 만든 글자 변수
    engine.variables["가격"] = 1200                                                   # 한 번 돌린 뒤
    text, parsed = _export(engine)
    assert 'variable "가격" value=1200 initial_text=""' in text
    assert parsed["variables"]["가격"] == 1200 and parsed["variable_initial"]["가격"] == ""


def test_변수의_시작값은_지금_값과_종류가_달라도_읽힌다():
    parsed = sf.parse_script('variable "a" value=3 initial_text=""\nvariable "b" text="x" initial=2\n'
                             'cycle "사이클 1":\n', assets_dir=ASSETS)
    assert parsed["variables"] == {"a": 3.0, "b": "x"}
    assert parsed["variable_initial"] == {"a": "", "b": 2.0}
    with pytest.raises(sf.ScriptParseError):
        sf.parse_script('variable "c" value=1 initial=1 initial_text=""\ncycle "사이클 1":\n', assets_dir=ASSETS)


def test_안_기다리는_명령과_나누기_첫_조각도_글로_옮겨진다(server):
    res = server.create_run_command(server.RunCommandCreateRequest(
        cycle_index=0, command="start notepad", shell="cmd", wait=False, output_var="결과", exit_code_var="코드"))
    assert res.get("status") == "created"
    for index in ("0", "2", "-1", "all"):
        res = server.create_text_edit(server.TextEditCreateRequest(
            cycle_index=0, var_name="조각", op="split", source_text="a,b,c", separator=",", index=index))
        assert res.get("status") == "created", res
    _export(server.engine)
