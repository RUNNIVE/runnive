# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧩 앱 화면 요소(접근성) - Codex가 번호로 누른 데스크톱 요소를 Ornel이 다시 찾아 누른다.

빈틈(2026-11-15 검토): Codex 데스크톱 computer use는 화면을 접근성 줄로 읽고 번호로 누르는데
(`sky.click({element_index: 294})`), Ornel은 x,y만 읽어 이런 클릭을 '누른 대상도 좌표도 없음'으로 버렸다.
여기서 지키는 것:
  - 기록 줄에서 종류·이름·ID를 꺼낸다(값은 버린다)
  - 번호의 근거가 확실할 때만 요소를 붙인다(지난 상태 출력에 그 번호가 있을 때). 아니면 좌표로 몰래 바꾸지 않는다
  - 같은 종류·이름이 여럿이면 누르지 않는다(ID로 고를 수 있을 때만 고른다). 위치로 고르지 않는다
  - 창에 연결된 사이클 밖에서는 찾지 않는다
  - 저장 형식 왕복에서 그대로 남는다
진짜 앱을 건드리지 않는다 - 접근성 호출은 가짜(BACKEND)로 바꿔 끼운다.
"""
import pytest

import macro_core
import script_format
import ui_elements
from backend import trace_conversion as tc
from backend.computer_use import bridge
from backend.computer_use.ir.codex import CodexAdapter
from backend.computer_use.ir.model import TraceIR
from backend.simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler
from macro_core import MacroEngine, MacroTriggerException

T0 = 1_790_000_000.0
TREE = "\n".join([
    '294 콤보 상자 (settable, string) Message input Window: "앱 - 대화", App: App.exe.',
    "\t0 창 앱 - 대화 Secondary Actions: Raise",
    "\t\t6 단추 최소화",
    "\t\t22 링크 New Conversation Value: https://example.invalid/secret",
    "\t\t290 전환 버튼 Good response",
    "\t\t294 콤보 상자 (settable, string) Message input",
    "\t\t296 단추 Add context ID: base-ui-:r1g1:",
    "\t\t15 그룹",
    "\t\t16 그룹 ID: root",
    "\t\t310 단추 Send message",
])


# ── 기록 줄 읽기 ──────────────────────────────────────────────────────────────

def test_기록_줄에서_종류_이름_ID를_꺼내고_값은_버린다():
    table = ui_elements.parse_codex_tree(TREE)
    assert table[294]["role"] == "콤보 상자" and table[294]["name"] == "Message input"
    assert table[294]["states"] == ["settable", "string"]
    assert table[296] == {"index": 296, "role": "단추", "name": "Add context", "id": "base-ui-:r1g1:", "states": []}
    assert table[290]["role"] == "전환 버튼" and table[290]["name"] == "Good response"
    assert table[0]["name"] == "앱 - 대화"                       # 'Secondary Actions'는 이름이 아니다
    assert table[22]["name"] == "New Conversation"
    assert "secret" not in repr(table[22])                         # 값(Value)은 남기지 않는다
    assert table[16] == {"index": 16, "role": "그룹", "name": "", "id": "root", "states": []}


def test_다시_찾을_수_없는_줄은_신원이_없다():
    table = ui_elements.parse_codex_tree(TREE)
    assert ui_elements.identity_of(table[15]) is None              # 종류만 있고 이름·ID가 없다
    assert ui_elements.identity_of(table[310]) == {"role": "단추", "name": "Send message"}
    assert ui_elements.identity_of(table[16]) == {"role": "그룹", "name": "", "id": "root"}


def test_종류와_이름의_경계를_잘못_나눠도_후보에_실제_경계가_있다():
    cands = ui_elements.name_candidates("전환", "버튼 Good response")
    assert ("전환 버튼", "Good response") in cands
    assert ("단추", "보내기") in ui_elements.name_candidates("단추", "보내기")


# ── 고르기·찾기 ───────────────────────────────────────────────────────────────

class _El:
    def __init__(self, element_id="", offscreen=False, invoke=True, center=(100, 200), value_result="ok"):
        self._id, self.offscreen, self._invoke = element_id, offscreen, invoke
        self._center, self._value_result = center, value_result
        self.invoked, self.values = 0, []

    def element_id(self):
        return self._id

    def invoke(self):
        if self._invoke:
            self.invoked += 1
        return self._invoke

    def center(self):
        return self._center

    def set_value(self, text):
        self.values.append(text)
        return self._value_result


class _Backend:
    def __init__(self, found=None, error=None):
        self.found, self.error, self.calls = list(found or []), error, []

    def find(self, hwnd, role, name, element_id="", should_stop=lambda: False):
        self.calls.append((hwnd, role, name, element_id))
        if self.error:
            raise self.error
        return list(self.found)


def test_하나일_때만_고른다():
    a, b = _El("x"), _El("y")
    assert ui_elements.choose([], "")[1] == "missing"
    assert ui_elements.choose([a], "")[0] is a
    assert ui_elements.choose([a, b], "")[1] == "ambiguous"
    assert ui_elements.choose([a, b], "y")[0] is b                 # ID가 같은 것 하나만 남으면 고른다
    hidden = _El("z", offscreen=True)
    assert ui_elements.choose([a, hidden], "")[0] is a             # 보이는 것이 하나뿐이면 그것
    assert ui_elements.choose([_El(), _El()], "")[1] == "ambiguous"  # 위치로 고르지 않는다


def test_찾기는_정해진_시간_안에서만_다시_본다():
    backend = _Backend([_El(), _El()])
    result = ui_elements.locate(1, "단추", "보내기", timeout=0.3, poll=0.05, backend=backend)
    assert result.status == "ambiguous" and result.count == 2 and len(backend.calls) >= 2
    assert ui_elements.locate(1, "단추", "보내기", timeout=0, backend=_Backend([])).status == "missing"
    unavailable = _Backend(error=ui_elements.UiaUnavailable("no .NET"))
    assert ui_elements.locate(1, "단추", "보내기", timeout=1, backend=unavailable).status == "unavailable"
    assert ui_elements.locate(1, "단추", "보내기", timeout=5, backend=_Backend([_El()]),
                              should_stop=lambda: True).status == "stopped"


# ── Codex 기록 → IR ───────────────────────────────────────────────────────────

def _adapter():
    return CodexAdapter(TraceIR("r", "codex", "s"), {"session_id": "s"})


def _cell(adapter, native, code, text="ok"):
    evs = adapter._cell(native, code, "셀", T0, ["p", 0, 1])
    adapter._cell_result(evs, {"result": {"isError": False, "content": [{"type": "text", "text": text}]}},
                         T0 + 1, "p", 0, 1)
    return evs


def _codex_events(*cells):
    adapter = _adapter()
    _cell(adapter, "c0", "await sky.list_windows();",
          '[{"id": 7, "title": "대화 - App", "app": "process:C:\\\\Apps\\\\App.exe"}]')
    _cell(adapter, "c1", "globalThis.w = await sky.get_window({id: 7});")
    out = []
    for i, (code, text) in enumerate(cells):
        out.extend(_cell(adapter, f"k{i}", code, text))
    return out


STATE = ("globalThis.state = await sky.get_window_state({window: w, include_screenshot: false, include_text: true});"
         " nodeRepl.write(String(state.accessibility?.tree || ''));")


def test_번호로_누른_클릭에_그_번호의_요소가_붙는다():
    evs = _codex_events((STATE, TREE),
                        ("var observation = state; await sky.click({window: observation.window, element_index: 310});", "ok"),
                        ("await sky.set_value({window: observation.window, element_index: 294, value: '안녕'});", "ok"))
    click = next(e for e in evs if e["kind"] == "pointer.click")
    assert click["ax"] == {"role": "단추", "name": "Send message"} and click["ax_wanted"]
    typed = next(e for e in evs if e["kind"] == "text.input")
    assert typed["mode"] == "replace_value" and typed["ax"]["name"] == "Message input"


def test_근거가_없으면_요소를_붙이지_않는다():
    evs = _codex_events(
        (STATE, TREE),
        ("await sky.click({window: w, element_index: elementIndex});", "ok"),           # 번호가 변수
        ("await sky.click({window: w, element_index: 999});", "ok"),                    # 출력에 없는 번호
        (STATE + " await sky.click({window: w, element_index: 310});", TREE),          # 같은 셀에서 새로 읽음
        ("globalThis.state = await sky.get_window_state({window: w});", "(사진만)"),   # 새 상태, 글 없음
        ("await sky.click({window: w, element_index: 310});", "ok"))                    # 옛 번호는 쓰지 않는다
    clicks = [e for e in evs if e["kind"] == "pointer.click"]
    assert len(clicks) == 4 and all(c.get("ax_wanted") and not c.get("ax") for c in clicks)


# ── 변환 → 간단 단계 → 엔진 액션 ──────────────────────────────────────────────

def _convert(evs):
    return tc.convert(bridge.to_conversion_ir([{"id": "s", "role": "act", "events": evs}], provider="codex"))


def test_요소_클릭과_값_넣기가_창_단계_안의_요소_단계가_된다(tmp_path):
    evs = _codex_events((STATE, TREE),
                        ("var observation = state; await sky.set_value({window: observation.window, element_index: 294, value: startPrompt});", "ok"),
                        ("await sky.click({window: observation.window, element_index: 310});", "ok"))
    result = _convert(evs)
    assert result["ready"], result["blockers"]
    assert result["quality"]["desktop_elements"] == 2
    block = result["steps"][0]
    assert block["do"] == "in_window" and block["window"]["title"] == "App"
    set_step, click_step = block["steps"]
    assert set_step["do"] == "set_element_value" and set_step["element"] == {"role": "콤보 상자", "name": "Message input"}
    assert set_step["value"].startswith("${")                       # 원래 글자는 저장하지 않는다
    assert click_step == {"do": "click_element", "element": {"role": "단추", "name": "Send message"},
                          "name": "단추 'Send message' 클릭"}
    compiled = SimpleWorkflowCompiler(str(tmp_path)).compile("시험", result["steps"], inputs=result["inputs"], metadata={})
    assert compiled["quality"]["element_steps"] == 2
    state = compiled["data"]
    cycle = state["cycles"][0]
    assert cycle["window_binding"]["enabled"] is True
    actions = [state["actions"][s["action_id"]] for s in cycle["actions"] if "action_id" in s]
    assert [(a["type"], a["op"]) for a in actions] == [("ui_element", "set_value"), ("ui_element", "click")]
    assert actions[1]["element_role"] == "단추" and actions[1]["not_found_action"] == "stop"


def test_신원이_없는_번호_클릭은_해결_불가로_남는다():
    evs = _codex_events(("await sky.click({window: w, element_index: 5});", "ok"))
    result = _convert(evs)
    row = next(r for r in result["actions"] if r["kind"] == "pointer.click")
    assert row["status"] == tc.UNRESOLVED and "번호" in row["reason"]
    assert not result["steps"]                                       # 좌표·포커스 입력으로 몰래 바꾸지 않는다


def test_요소_단계는_창_단계_밖에서_쓸_수_없다(tmp_path):
    with pytest.raises(SimpleWorkflowCompileError) as exc:
        SimpleWorkflowCompiler(str(tmp_path)).compile(
            "시험", [{"do": "click_element", "element": {"role": "단추", "name": "저장"}}], metadata={})
    assert "in_window" in str(exc.value)


# ── 엔진 ──────────────────────────────────────────────────────────────────────

def _run(action, backend, *, bound=111, dry_run=False, monkeypatch=None, clicks=None):
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running, engine.use_antiban, engine.dry_run = True, False, dry_run
    engine._emit_dry_run = lambda *a, **k: notices.append(a)
    engine._sleep_with_check = lambda *a, **k: None
    engine._current_bound_hwnd = bound
    engine._guard_bound_input = lambda *a, **k: None
    monkeypatch.setattr(ui_elements, "BACKEND", backend)
    monkeypatch.setattr(macro_core.pyautogui, "click", lambda **kw: clicks.append(kw) if clicks is not None else None)
    error = None
    try:
        engine._execute_single_action(action)
    except MacroTriggerException as exc:
        error = exc
    return engine, notices, error


def _action(**extra):
    action = {"type": "ui_element", "name": "보내기", "op": "click", "element_role": "단추",
              "element_name": "보내기", "timeout": 0.2, "timeout_unit": "s", "not_found_action": "stop",
              "loop_mode": "once"}
    action.update(extra)
    return action


def test_누르기_명령이_있으면_마우스를_쓰지_않는다(monkeypatch):
    el, clicks = _El(), []
    engine, _, error = _run(_action(), _Backend([el]), monkeypatch=monkeypatch, clicks=clicks)
    assert error is None and el.invoked == 1 and clicks == []


def test_누르기_명령이_없으면_요소_가운데를_누른다(monkeypatch):
    clicks = []
    _run(_action(), _Backend([_El(invoke=False, center=(321, 654))]), monkeypatch=monkeypatch, clicks=clicks)
    assert clicks == [{"x": 321, "y": 654}]


def test_여럿이면_누르지_않고_멈춘다(monkeypatch):
    a, b, clicks = _El(), _El(), []
    engine, notices, error = _run(_action(), _Backend([a, b]), monkeypatch=monkeypatch, clicks=clicks)
    assert isinstance(error, MacroTriggerException) and engine.is_running is False
    assert a.invoked == b.invoked == 0 and clicks == []
    assert any("2개" in str(n) for n in notices)


def test_못_찾으면_설정대로_건너뛴다(monkeypatch):
    engine, _, error = _run(_action(not_found_action="skip"), _Backend([]), monkeypatch=monkeypatch)
    assert error is None and engine.is_running is True


def test_창에_묶이지_않으면_찾지_않는다(monkeypatch):
    backend = _Backend([_El()])
    engine, _, error = _run(_action(), backend, bound=None, monkeypatch=monkeypatch)
    assert isinstance(error, MacroTriggerException) and backend.calls == []


def test_값_넣기는_변수를_펼쳐_넣고_다시_읽어_다르면_실패다(monkeypatch):
    el = _El()
    action = _action(op="set_value", element_role="편집", element_name="메시지", value="안녕 ${이름}")
    engine = None

    def run(element):
        nonlocal engine
        engine, _, error = _run(action, _Backend([element]), monkeypatch=monkeypatch)
        return error

    monkeypatch.setattr(MacroEngine, "_expand_placeholders",
                        lambda self, text, **kw: text.replace("${이름}", "Ornel"))
    assert run(el) is None and el.values == ["안녕 Ornel"]
    assert isinstance(run(_El(value_result="mismatch")), MacroTriggerException)
    assert isinstance(run(_El(value_result="unsupported")), MacroTriggerException)


def test_리허설은_찾거나_누르지_않는다(monkeypatch):
    backend = _Backend([_El()])
    _, notices, _ = _run(_action(), backend, dry_run=True, monkeypatch=monkeypatch)
    assert backend.calls == []
    assert any("단추 '보내기'" in str(n) for n in notices)


# ── 저장 형식 ────────────────────────────────────────────────────────────────

def test_스크립트_왕복에서_그대로_남는다():
    actions = {
        "e1": {"type": "ui_element", "name": "보내기 누르기", "op": "click", "element_role": "단추",
               "element_name": "Send message", "element_id": "send-btn", "timeout": 15.0, "timeout_unit": "s",
               "not_found_action": "skip"},
        "e2": {"type": "ui_element", "name": "메시지 넣기", "op": "set_value", "element_role": "콤보 상자",
               "element_name": "Message input", "value": "${메시지}", "timeout": 10.0, "timeout_unit": "s",
               "not_found_action": "stop"},
    }
    state = {"actions": actions, "action_order": list(actions),
             "cycles": [{"index": 0, "name": "사이클 1", "loop_mode": "once", "loop_count": 1,
                         "actions": [{"type": "action", "action_id": k} for k in actions]}],
             "conditions": [], "variables": {"메시지": ""}, "variable_initial": {"메시지": ""},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    text = script_format.generate_script(state)
    assert 'element "보내기 누르기" click role="단추" name="Send message" id="send-btn"' in text
    assert "raw_action" not in text
    back = script_format.parse_script(text)
    by_name = {a.get("name"): a for a in back["actions"].values()}
    for original in actions.values():
        got = by_name[original["name"]]
        for key, value in original.items():
            if key != "name":
                assert got.get(key) == value, (original["name"], key, got.get(key))


def test_값_칸의_변수는_쓰는_곳으로_센다():
    action = {"type": "ui_element", "op": "set_value", "value": "${메시지}"}
    assert "메시지" in script_format._action_read_variable_names(action)


@pytest.mark.parametrize("bad", [
    'element "x" click name="보내기"',                 # 종류 없음
    'element "x" click role="단추"',                   # 이름도 ID도 없음
    'element "x" role="단추" name="보내기"',            # 동작 없음
    'element "x" set role="편집" name="메시지"',         # 넣을 값 없음
    'element "x" click role="단추" name="a" not_found=retry',
])
def test_잘못된_요소_줄을_거절한다(bad):
    node = type("N", (), {"text": bad, "line_no": 1, "children": []})()
    with pytest.raises(script_format.ScriptParseError):
        script_format._parse_ui_element(node)
