# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-31 디버깅 - 처음 쓰는 사용자가 화면에서 만난 것: 잘못 적은 값은 말없이 바꾸지 않고 어느 칸을 고칠지 알린다."""
import re

import pytest

from tests.test_debug_1231_screen import App, browser  # noqa: F401 - 화면과 서버를 잇는 시험대


@pytest.fixture(scope="module")
def shared(browser):  # noqa: F811
    app = App(browser)
    app.page.evaluate("""() => {
        window.sent = []; window.said = []; window.told = []; window.answers = {};
        const post = api.post.bind(api);
        api.post = (path, body, opts) => { sent.push([path, body]); return path in answers ? Promise.resolve(answers[path]) : post(path, body, opts); };
        const toast = api.showToast.bind(api); api.showToast = (text, ...rest) => { said.push(text); return toast(text, ...rest); };
        api.notify = async text => { told.push(text); };          // 답을 기다리는 창은 띄우지 않는다
        const race = fn => async (...args) => Promise.race([fn(...args), new Promise(r => setTimeout(r, 4000, 'stuck'))]);
        for (const name of ['saveCycleSettings', 'saveCycleStep', 'saveCondition', 'editVariable']) api[name] = race(api[name].bind(api));
        api.set = (id, value) => { const el = document.getElementById(id); el.value = value; el.dispatchEvent(new Event('input', { bubbles: true })); return el; };
        api.startEditorOverlay = async () => ({ status: 'started' }); api.stopEditorOverlay = api.updateEditorOverlay = () => {};   // 진짜 화면에 표시를 띄우지 않는다
        api.hide = () => document.querySelectorAll('.modal-overlay').forEach(m => { m.style.display = 'none'; });
    }""")
    yield app
    app.close()


@pytest.fixture
def app(shared):
    engine = shared.server.engine
    engine.actions = {"a": {"id": "a", "name": "누름", "type": "single", "coords": [[10, 20]]}}
    engine.action_order = ["a"]
    engine.cycles = [{"name": "사이클 1", "loop_mode": "count", "loop_count": 3, "actions": [{"action_id": "a"}]}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 2}]
    engine.conditions = []
    shared.page.evaluate("() => { sent.length = said.length = told.length = 0; answers = {}; api.hide(); }")
    shared.sync()
    return shared


def sent(app, path):
    return [body for at, body in app.page.evaluate("sent") if at == path]


@pytest.mark.parametrize("value, words", [("", "1 이상의 정수"), ("0", "1 이상의 정수"), ("-3", "1 이상의 정수"), ("2.7", "1 이상의 정수")])
def test_사이클_반복_횟수를_말없이_바꾸지_않는다(app, value, words):
    app.page.evaluate("async v => { api.openCycleSettings(0); api.set('cycle-edit-loop-value', v); await api.saveCycleSettings(); }", value)
    assert not sent(app, "cycle/edit")
    assert app.page.evaluate("said.at(-1)") == f"‘반복 횟수’에 {words}를 입력하세요."
    assert app.page.evaluate("document.activeElement.id") == "cycle-edit-loop-value"
    app.page.evaluate("async () => { api.set('cycle-edit-loop-value', '4'); await api.saveCycleSettings(); }")
    assert app.server.engine.cycles[0]["loop_count"] == 4


@pytest.mark.parametrize("name", ["", "   "])
def test_사이클_이름을_비우면_알리고_저장하지_않는다(app, name):
    app.page.evaluate("async v => { api.openCycleSettings(0); api.set('cycle-edit-name', v); await api.saveCycleSettings(); }", name)
    assert not sent(app, "cycle/edit") and app.page.evaluate("said.at(-1)") == "사이클 이름을 입력하세요."


def test_끝난_뒤_한_번_대기에_음수를_적으면_알린다(app):
    app.page.evaluate("async () => { api.openCycleStepModal(0, null, true); await new Promise(r => setTimeout(r, 50));"
                      " api.set('step-after-loop-wait', '-3'); await api.saveCycleStep(); }")
    assert not sent(app, "settings/global_sequence")
    assert "0 이상의 숫자를 입력하세요" in app.page.evaluate("said.at(-1)")


@pytest.mark.parametrize("raw, value", [("1,000", 1000), ("-12,345.5", -12345.5), ("3.5", 3.5), ("2,5", None), ("12개", None), ("", None)])
def test_변수_값은_쉼표를_넣은_수를_제대로_읽는다(app, raw, value):
    app.page.evaluate("""async raw => { answers = { 'variables/add': { status: 'success' } };
        api.appState.variables = { 횟수: 1 }; api.promptInput = async () => raw; await api.editVariable('횟수'); delete api.promptInput; }""", raw)
    assert [body["value"] for body in sent(app, "variables/add")] == ([] if value is None else [value])
    assert bool(app.page.evaluate("told.length")) is (value is None)


@pytest.mark.parametrize("name, op, value, saved", [
    ("", "==", "0", None), ("횟수", ">=", "한글", None), ("횟수", ">=", "", None),
    ("횟수", ">=", "1,000", 1000), ("횟수", ">=", "${목표}", "${목표}"), ("횟수", "==", "주문 완료", "주문 완료")])
def test_변수_조건은_이름과_크기를_비교할_숫자가_있어야_한다(app, name, op, value, saved):
    app.page.evaluate("""async ([name, op, value]) => { api.openConditionModal(null, false, 'variable'); api.set('cond-var-name', name);
        api.set('cond-var-operator', op); api.set('cond-var-value', value); await api.saveCondition(); }""", [name, op, value])
    assert [c["var_value"] for c in app.server.engine.conditions] == ([] if saved is None else [saved])
    assert (saved is not None) or "입력하세요" in app.page.evaluate("said.at(-1)")


def test_이름_없는_변수_조건은_문제로_보인다(app):
    assert app.page.evaluate("api.conditionIssues({ cond_type: 'variable', var_name: ' ' })") == ["변수 이름이 없어 감지되지 않습니다"]


def test_저장_이름을_비우면_창을_둔_채_알린다(app):
    app.page.evaluate("() => { window.asked = 'open'; api.askSaveFilename().then(v => { asked = v; }); }")
    app.page.wait_for_timeout(100)
    app.page.click("#common-modal-ok")
    app.page.wait_for_timeout(100)
    assert app.page.evaluate("asked") == "open" and app.page.inner_text("#common-modal-hint") == "파일 이름을 입력하세요."
    app.page.fill("#common-modal-input", "보고서")
    app.page.click("#common-modal-ok")
    app.page.wait_for_timeout(100)
    assert app.page.evaluate("asked") == "보고서"


def test_설정에서_분류를_바꾸면_맨_위부터_보인다(app):
    top = app.page.evaluate("""() => { document.getElementById('settings-modal').style.display = 'flex'; api.showSettingsPane('general');
        const body = document.querySelector('.settings-body'); body.scrollTop = 200; const before = body.scrollTop;
        api.showSettingsPane('run'); return [before, body.scrollTop]; }""")
    assert top[0] > 0 and top[1] == 0


def test_글자_없는_옛_단축키는_설정에서_다시_정하라고_알린다(app):
    note = """combo => { api.appSettings = { ...api.appSettings, extra_stop_hotkey: combo }; api.renderHotkeyHints();
        return [...document.querySelectorAll('.hotkey-redo')].map(el => el.textContent); }"""
    assert "다시 정하세요" in app.page.evaluate(note, "ctrl+alt")[0]
    assert app.page.evaluate(note, "ctrl+alt+q") == []


@pytest.mark.parametrize("running, start", [({"is_running": True}, {"status": "error", "reason": "already_running", "message": "이미 실행 중"}),
                                            ({"agent_run": {"macro": "x"}}, {"status": "error", "reason": "agent_run_active", "message": "AI 실행 중"})])
def test_실행_중에_시작을_누르면_실행_설정부터_묻지_않는다(app, running, start):
    result = app.page.evaluate("""async ([running, start]) => {
        answers = { 'engine/start': start }; const asked = [];
        api.confirmDialog = async (text, opts) => { asked.push(opts.okText); return false; };
        Object.assign(api.appState, { skip_run_options_prompt: false }, running);
        api.startEngine(); await new Promise(r => setTimeout(r, 200)); delete api.confirmDialog;
        return [document.getElementById('run-options-modal').style.display, asked, told.length]; }""", [running, start])
    assert result[0] != "flex" and not sent(app, "settings/global")
    if "agent_run" in running:
        assert result[1] == ["정지하고 지금 시작", "끝나면 시작"] and result[2] == 0     # 고르는 창 앞에 실패 알림이 먼저 뜨지 않는다
    else:
        assert len(sent(app, "engine/start")) == 1              # 서버가 '이미 실행 중'이라고 답하고 화면이 그 말을 알린다


def test_AI_실행을_정지하고_시작하면_실행_설정을_묻는다(app):
    shown = app.page.evaluate("""async () => {
        answers = { 'engine/start': { status: 'error', reason: 'agent_run_active', message: 'AI' }, 'engine/stop': { status: 'stopped' } };
        api.confirmDialog = async () => true; api._waitForRunSlot = async () => true;
        Object.assign(api.appState, { skip_run_options_prompt: false, agent_run: { macro: 'x' } });
        api.startEngine(); await new Promise(r => setTimeout(r, 500)); delete api.confirmDialog; delete api._waitForRunSlot;
        return document.getElementById('run-options-modal').style.display; }""")
    assert shown == "flex" and len(sent(app, "engine/start")) == 1


def test_숫자_입력란마다_이름을_부를_수_있다(app):
    """numbersOk가 부르는 칸 이름 - 이름이 없으면 id가 그대로 나온다."""
    names = app.page.evaluate("""() => ['cycle-settings-modal', 'cycle-step-modal', 'condition-modal', 'find-click-modal', 'cycle-trigger-modal',
        'trigger-setup-modal', 'window-ctl-modal', 'text-edit-modal', 'browser-modal', 'action-edit-modal'].flatMap(id =>
        [...document.querySelectorAll(`#${id} input[type=number]`)].map(el => [el.id, api._numberFieldName(el)]))""")
    assert len(names) > 30
    assert [pair for pair in names if not pair[1] or pair[0] == pair[1] or not re.fullmatch(r"[가-힣XY][가-힣XY ,xy()]*", pair[1])] == []


def test_실행_지도는_기다리지_않는_조건_분기를_대기로_세지_않는다(app):
    result = app.page.evaluate("""() => {
        const s = { ...api.appState, conditions: [{ name: '값', cond_type: 'variable', var_name: '횟수' }], global_sequence: [{ type: 'cycle', cycle_index: 0 }],
            cycles: [{ name: '가', actions: [
                { type: 'trigger', cond_index: 0, check_once: true, timeout: 0, after_trigger: 'resume', not_detected_action: 'stop' },
                { type: 'trigger', cond_index: 0, timeout: 5, enabled: false }, { type: 'trigger', cond_index: 0, timeout: 5 }] }] };
        const c = OrnelFlowchart.buildRunMap(s, api).counts; return [c.waits, c.exits]; }""")
    assert result == [1, 1]          # 기다리는 것은 켜 둔 대기 트리거 하나, '아니면 정지'인 분기는 정지하는 위치다


def test_만든_때를_모르는_변수의_초기값에_현재값을_보이지_않는다(app):
    cells = app.page.evaluate("""() => { api.appState = { ...api.appState, variables: { 횟수: 8, 목표: 5 }, variable_initial: { 목표: 1 } };
        api.renderVariableList(api.appState); return [...document.querySelectorAll('#variable-list tbody tr')].map(r => [...r.cells].slice(0, 3).map(c => c.textContent.trim())); }""")
    assert cells == [["횟수", "—", "8"], ["목표", "1", "5"]]


@pytest.mark.parametrize("value, saved", [("", []), ("-1", []), ("0", [0]), ("2.5", [2.5])])
def test_간단_모드의_대기를_비우면_0초로_저장하지_않는다(app, value, saved):
    app.page.evaluate("""async value => { answers = { 'simple/step/wait': { status: 'error', message: 'x' } };
        const row = document.createElement('div'); row.innerHTML = '<input type="number" class="simple-wait-value" value="1">';
        row.firstChild.value = value; await api.simpleUpdateWait(0, row); }""", value)
    assert [body["interval"] for body in sent(app, "simple/step/wait")] == saved


def test_시간_지정_반복은_1보다_작아도_저장된다(app):
    app.page.evaluate("""async () => { api.openCycleSettings(0); const mode = api.set('cycle-edit-loop-mode', 'duration'); mode.onchange();
        api.set('cycle-edit-loop-value', '0.5'); api.set('cycle-edit-loop-unit', 'h'); await api.saveCycleSettings(); }""")
    cycle = app.server.engine.cycles[0]
    assert (cycle["loop_mode"], cycle["loop_duration"], cycle["loop_duration_unit"]) == ("duration", 0.5, "h")
    app.sync()
    app.page.evaluate("async () => { api.openCycleSettings(0); api.set('cycle-edit-name', '새 이름'); await api.saveCycleSettings(); }")
    assert (cycle["name"], cycle["loop_duration"]) == ("새 이름", 0.5)
    app.sync()
    shown = app.page.evaluate("""async () => { api.openCycleSettings(0); const mode = api.set('cycle-edit-loop-mode', 'count'); mode.onchange();
        const v = document.getElementById('cycle-edit-loop-value').value; await api.saveCycleSettings(); return v; }""")
    assert shown == "1" and cycle["loop_count"] == 1          # 0.5번은 없다 - 저장할 값을 칸에 먼저 보인다


@pytest.mark.parametrize("action, bad", [
    ({"type": "single", "coords": [[100.5, 20]]}, "edit-coord-x"),
    ({"type": "drag", "coords": [[1.5, 2], [3, 4.5]], "drag_duration": 0.02}, "edit-drag-duration"),
    ({"type": "scroll_up", "coords": [[1.5, 2]], "scroll_amount": 3, "use_fixed_position": True}, "edit-scroll-x"),
    ({"type": "multi", "coords": [[1.5, 2], [3, 4]], "buttons": ["left", "left"], "keys": ["", ""], "intervals": [1, 1],
      "interval_units": ["s", "s"], "durations": [100, 100], "paths": [None, None]}, None)])
def test_고치지_않은_숫자_칸은_막지도_바꾸지도_않는다(app, action, bad):
    app.server.engine.actions["a"].update(action)
    app.sync()
    app.page.evaluate("async () => { api.openEditActionModal(0, true); await new Promise(r => setTimeout(r, 100));"
                      " api.set('action-edit-name', '새 이름'); await api.saveActionEdit(); }")
    def kept():
        return {key: app.page.evaluate("v => v", app.server.engine.actions["a"][key]) for key in action} == action     # (x, y)도 [x, y]로
    saved = app.server.engine.actions["a"]
    assert saved["name"] == "새 이름", app.page.evaluate("[said, told, sent]")
    assert kept()
    if bad:
        app.sync()
        app.page.evaluate("async id => { api.openEditActionModal(0, true); await new Promise(r => setTimeout(r, 100));"
                          " api.set(id, '-0.3'); await api.saveActionEdit(); }", bad)
        assert "입력하세요" in app.page.evaluate("said.at(-1)") and kept()


@pytest.mark.parametrize("kind", ["start", "from"])
def test_끝나면_시작을_고르면_설정과_입력을_먼저_묻고_예약한다(app, kind):
    result = app.page.evaluate("""async kind => {
        const get = api.get; let free = false;
        answers = { 'engine/start': { status: 'error', reason: 'agent_run_active', message: 'AI' } };
        api.confirmDialog = async (text, opts) => opts.okText === '끝나면 시작';
        api.get = async path => path === 'state' ? { is_running: !free, agent_run: null } : get.call(api, path);
        api.getAppState = async () => {};
        Object.assign(api.appState, { skip_run_options_prompt: false, agent_run: { macro: 'x' }, inputs: [{ name: '이름', type: 'text', required: false, default: '기본' }] });
        kind === 'from' ? api.startFromAction(0, 0) : api.startEngine();
        const wait = ms => new Promise(r => setTimeout(r, ms));
        await wait(300);
        const asked = document.getElementById('run-options-modal').style.display;
        const before = sent.filter(s => s[0] !== 'state').length;
        api.set('ro-input-0', '홍길동'); document.getElementById('ro-hide-overlay').checked = true;
        answers = { 'engine/start': { status: 'started' }, 'settings/global': { status: 'success' } };
        await api.confirmRunOptions(); await wait(100);
        const queued = [!!api._queuedStart, sent.length - before];
        free = true; await wait(2500);
        delete api.confirmDialog; delete api.getAppState; api.get = get; api.appState.agent_run = null;
        return { asked, queued, sent: sent.slice(before) }; }""", kind)
    assert result["asked"] == "flex" and result["queued"] == [True, 0]       # 도는 동안에는 아무것도 보내지 않는다
    (settings_at, settings), (start_at, start) = result["sent"]
    assert settings_at == "settings/global" and settings["hide_overlay"] is True
    assert start_at == "engine/start" and start["inputs"] == {"이름": "홍길동"}
    assert ("start_cycle_index" in start) is (kind == "from")
