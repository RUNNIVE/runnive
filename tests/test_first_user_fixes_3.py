# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 3차(2026-11-09): '매일 오후 6시 보고서 폴더의 최근 파일을 보관 폴더로, 없으면 알림'을 만들며 막힌 곳.

지키는 것:
  - 파일 작업 경로 '바탕화면\\보고서'는 진짜 바탕화면(원드라이브로 옮겨졌어도), %USERPROFILE%·~도 푼다
  - 그래도 전체 경로가 아니면 만들 때 거절하고, 실행 때도 엉뚱한 폴더(Ornel이 켜진 곳)를 건드리지 않는다
  - 숨김 표시(hidden)가 display 규칙에 지지 않는다(간단 모드 조건 창의 '사이클 찾기·넣을 자리', 트리거 고치기의 빈 '넣을 자리')
  - 조건 분기로 바꾸면 '아니면' 기본이 '매크로 정지'로 남지 않는다, 목록 요약이 '기다림'이 아니라 '확인', 무엇을 실행하는지 보인다
  - 간단 모드에서 연 시간 조건 안내는 간단 모드의 말로, 설정의 시간 조건 스위치가 꺼져도 만든 조건은 돈다고 적는다
  - 액션 탭에서도 '사이클에 넣지 않고 만들기'로 갈 수 있다
"""
import os
import subprocess

from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
CSS = open(os.path.join(ROOT, "frontend", "style.css"), encoding="utf-8").read()


def test_경로는_사람이_적은_뜻대로():
    home = os.path.expanduser("~")
    desk = MacroEngine.resolve_user_path("바탕화면\\보고서")
    assert os.path.isabs(desk) and desk.endswith("\\보고서") and desk.lower().startswith(home.lower()[:3])
    assert MacroEngine.resolve_user_path("Desktop/보고서") == desk
    assert MacroEngine.resolve_user_path("%USERPROFILE%\\a") == os.path.join(home, "a")
    assert os.path.isabs(MacroEngine.resolve_user_path("다운로드"))
    assert MacroEngine.resolve_user_path("C:\\x\\y") == "C:\\x\\y"
    assert MacroEngine.resolve_user_path("보고서") == "보고서"            # 모르는 말은 그대로 - 부르는 쪽이 거절
    assert MacroEngine.resolve_user_path("바탕화면a\\b") == "바탕화면a\\b"


def test_전체_경로가_아니면_만들_때_거절():
    import backend.server as server
    ok = server.FileOpCreateRequest(cycle_index=0, op="list", path="바탕화면\\보고서", var_name="목록")
    assert server._validate_file_op(ok) is None
    var = server.FileOpCreateRequest(cycle_index=0, op="move", path="${최근파일}", dest="바탕화면\\보관")
    assert server._validate_file_op(var) is None
    bad = server.FileOpCreateRequest(cycle_index=0, op="move", path="C:\\a.txt", dest="보관")
    assert "전체 경로가 아닙니다" in server._validate_file_op(bad)


def test_실행_때도_엉뚱한_폴더를_건드리지_않는다(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    eng = MacroEngine()
    eng.update_status = lambda *_a, **_k: None
    failures = []
    eng._record_failure = lambda *a, **k: failures.append(a)
    eng._file_operation({"type": "file_op", "name": "폴더 만들기", "op": "mkdir", "path": "상대폴더", "on_error": "continue"})
    assert not (tmp_path / "상대폴더").exists()
    assert failures and failures[0][0] == "file_op_failed"


def test_숨김이_지지_않는다():
    assert ".cond-inline[hidden], .gx-picker-search[hidden], .gx-picker-pos[hidden], .gx-picker-desc[hidden] { display: none !important; }" in CSS


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6].strip()


def test_조건분기_기본과_요약(tmp_path):
    assert 'onchange="api.onTriggerCheckModeChange(true)"' in HTML
    body = _method("onTriggerCheckModeChange")
    assert "if (userChanged && once && nd && nd.value === 'stop')" in body and "nd.value = 'skip'" in body
    assert "this._updateCycleTriggerModeHelp();" in body
    script = r"""
const vm = require('vm');
const ctx = vm.createContext({ console, setTimeout, Math, Date, JSON, window: {},
  document: { getElementById: () => null, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(require('fs').readFileSync(process.argv[1], 'utf8') + '\nthis.ApiClient = ApiClient;', ctx);
const d = Object.create(ctx.ApiClient.prototype);
const s = { actions: { n: { id: 'n', name: '파일 없음 알림', type: 'notify' }, m: { id: 'm', name: '보관 폴더로 이동', type: 'file_op' } },
  conditions: [{ name: '비었음', cond_type: 'variable' }], cycles: [] };
const trig = { type: 'trigger', cond_index: 0, check_once: true, after_trigger: 'sequence',
  sequence_tasks: [{ target_type: 'action', target_id: 'n' }], after_sequence: 'break_cycle', not_detected_action: 'skip' };
console.log(d.cycleTriggerPositionText([trig, { type: 'trigger_end' }, { action_id: 'm' }], 0, s.actions));
console.log(d.triggerBehaviorText(trig, 'cycle', s));
console.log(d.cycleTriggerPositionText([{ type: 'trigger', cond_index: 0 }, { action_id: 'm' }], 0, s.actions));
"""
    src = str(tmp_path / "_fuf3_src.js")
    with open(src, "w", encoding="utf-8") as f:
        f.write(JS[JS.index("const HTML_ESCAPE_MAP"):JS.index("\nconst api = new ApiClient();")])
    try:
        out = subprocess.run(["node", "-e", script, src], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60)
    finally:
        os.remove(src)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.strip().splitlines()
    assert lines[0] == "‘보관 폴더로 이동’ 전에 확인"
    assert lines[1] == "🔀 한 번 확인: 맞으면 ‘파일 없음 알림’ 실행 → 이 사이클 끝 / 아니면 다음으로 계속"
    assert lines[2] == "‘보관 폴더로 이동’ 전에 대기"


def test_간단_모드_시간_안내와_설정_문구():
    assert "간단 모드의 <b>▶ 실행</b>(F9)을 미리 눌러" in JS and "<b>정지할 때까지</b>로" in JS
    assert "이미 만든 시간 조건은 그대로 동작</b>합니다" in HTML


def test_액션_탭에서_넣지_않고_만들기():
    assert "api.startMakingUnplacedActions()" in HTML
    assert "await this.setActionPlacement(false);" in _method("async startMakingUnplacedActions")


def test_파일_작업_창_말():
    assert "<label>저장할 항목:</label>" in HTML and "무엇을 셀까" not in HTML
    assert 'id="fo-full-path-row"' in HTML and "fullRow.style.display" in JS
    assert "바탕화면\\보고서" in HTML


def test_키를_글로_적어_만든다():
    import backend.server as server
    from macro_core import MacroEngine as Engine
    assert server.parse_key_text("ctrl+s") == ("s", ["ctrl"], None)
    assert server.parse_key_text(" Ctrl + Shift + A ") == ("a", ["ctrl", "shift"], None)
    assert server.parse_key_text("엔터") == ("enter", [], None)
    assert server.parse_key_text("ctrl")[2] and server.parse_key_text("win+r")[2] and server.parse_key_text("")[2]
    assert "알 수 없는 키" in server.parse_key_text("엉뚱키")[2]
    server.engine = Engine()
    server.engine.update_status = lambda _m: None
    server.undo_history.clear()
    before = len(server.engine.cycles[0]["actions"])
    res = server.create_key(server.KeyCreateRequest(cycle_index=0, text="ctrl+s"))
    act = server.engine.actions[res["action_id"]]
    assert (act["type"], act["key"], act["modifiers"]) == ("key_down", "s", ["ctrl"])
    assert act["name"] == "Ctrl+S"                                  # 이름을 비우면 누르는 키 그대로
    assert len(server.engine.cycles[0]["actions"]) == before + 1
    assert server.create_key(server.KeyCreateRequest(cycle_index=0, text="ctrl"))["status"] == "error"


def test_키_창과_기다리는_띠():
    assert 'onclick="api.openKeyEntryModal()" data-tip="add.key"><span class="ui-icon ui-icon-keyboard" aria-hidden="true"></span> 키보드</button>' in HTML
    assert "else if (kind === 'key') this.openKeyEntryModal();" in JS
    assert 'id="capture-banner"' in HTML and "this.renderCaptureBanner(state);" in JS
    assert "await this.post('engine/set_state', { state: 'IDLE' });" in _method("async cancelCapture")
    assert "api.startKeyCaptureFromEntry()" in HTML and "'key-entry-modal'" in JS
    assert "this.renderSimpleRepeat(this.appState, false);" in JS          # 반복 저장 실패 → 화면 되돌림
    assert 'placeholder="예: 안녕하세요' not in HTML


def test_도움말의_스크립트_예시는_진짜로_읽힌다():
    import re
    import script_format
    pane = HTML[HTML.index('id="help-script-pane"'):HTML.index('id="help-agent-pane"')]
    topic = pane[pane.index("자주 사용하는 문장"):pane.index("<h4", pane.index("자주 사용하는 문장"))]
    lines = [re.sub(r"&quot;", '"', c) for c in re.findall(r"<code>([^<]+)</code>", topic)]
    actions = [ln for ln in lines if ln.split(" ")[0] in ("launch", "paste", "key")]
    assert len(actions) >= 5, lines
    body = "\n    ".join(actions + ["wait 3s"])
    parsed = script_format.parse_script(f'version 2\n\ncycle "c":\n    {body}\n\nsequence:\n    run cycle "c"\n')
    kinds = sorted(a["type"] for a in parsed["actions"].values())
    assert kinds.count("key_down") >= 3 and "paste" in kinds and "launch" in kinds
