# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 매크로를 만들고 실행하는 길의 승인·가리기 결함(디버깅 2026-12-31).

실제 입력은 내지 않는다(_execute_single_action을 기록용 가짜로 바꾼다). 저장 폴더는 tmp_path만 쓴다.
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

import irreversible
import judgment
import macro_core
from backend.agent_run_approvals import AgentRunApprovalStore, input_bound_steps, summarize_macro
from backend.agent_runtime import AgentRuntime
from backend.agent_workflows import AgentWorkflowStore
from backend.agent_write_approvals import AgentWriteApprovalStore, WriteApprovalError, build_summary, new_risks
from backend.value_mask import mask_shown_values

SCRIPT = 'version 2\n\ncycle "c":\n    key "k" enter\n\nsequence repeat 1:\n    run cycle "c"\n'
CHECKED = ('version 2\n\ncondition "완료" text texts ["완료"]\n\ncycle "c":\n    key "k" enter\n\n'
           'sequence repeat 1:\n    run cycle "c"\n')


def _d(response):
    return json.loads(bytes(response.body).decode("utf-8")) if hasattr(response, "body") else response


def _macro(actions, **extra):
    actions = {k: dict(v, id=k, name=v.get("name", k)) for k, v in actions.items()}
    data = {"actions": actions, "action_order": list(actions), "conditions": [],
            "cycles": [{"name": "c", "actions": [{"action_id": k, "interval": 0.01, "interval_mode": "fixed"}
                                                 for k in actions]}],
            "global_sequence": [{"type": "cycle", "cycle_index": 0, "interval_mode": "fixed", "interval": 0,
                                 "loop_mode": "once", "loop_count": 1}],
            "global_loop_mode": "count", "global_loop_count": 1, "variables": {}, "variable_initial": {}}
    data.update(extra)
    return data


class _App:
    def __init__(self, srv, root):
        self.srv, self.saves, self.did = srv, str(root / "saves"), []

    def put(self, name, data):
        with open(os.path.join(self.saves, name), "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False)

    def run(self, macro, **kw):
        return _d(self.srv.agent_start_run(self.srv.AgentRunRequest(macro=macro, wait=False, **kw)))

    def allow(self):
        pending = self.srv.agent_run_approvals.pending()
        self.srv.agent_run_approvals.answer(pending["request_id"], True)
        return pending["summary"]

    def write_answer(self, request_id):
        """저장 승인은 앱 창에서 누른다 - AI 문을 지나지 않는다."""
        door = self.srv._agent_write_door.set(False)
        try:
            return self.srv.agent_write_approvals.answer(request_id, True)
        finally:
            self.srv._agent_write_door.reset(door)

    def settle(self):
        for _ in range(100):
            if self.srv.agent_runtime.get_active_run() is None:
                return
            time.sleep(0.05)


@pytest.fixture()
def app(tmp_path, monkeypatch):
    import backend.server as srv
    made = _App(srv, tmp_path)
    os.makedirs(made.saves)

    def engine(**kw):
        eng = macro_core.MacroEngine(**kw)
        eng._execute_single_action = lambda action: made.did.append(action.get("name"))
        return eng
    editor = macro_core.MacroEngine()
    editor.update_status = lambda message: None
    store = AgentWorkflowStore(made.saves, str(tmp_path / "assets"), catalog_path=str(tmp_path / "catalog.json"))
    store.write_guard = srv._guard_agent_store_write
    for name, value in {
            "engine": editor, "workflow_store": store,
            "agent_runtime": AgentRuntime(saves_dir=made.saves, script_assets_dir=str(tmp_path / "assets"),
                                          engine_factory=engine),
            "agent_run_approvals": AgentRunApprovalStore(str(tmp_path / "approvals.json")),
            "agent_write_approvals": AgentWriteApprovalStore(),
            "_agent_write_mode": lambda: made.mode, "SAVES_DIR": made.saves,
            "AI_UNSEEN_CHANGES_PATH": str(tmp_path / "unseen.json"),
            "_OPENED_FILE": {"name": None, "sha": None},
            "broadcast_status": lambda *a, **k: None}.items():
        monkeypatch.setattr(srv, name, value)
    monkeypatch.setattr(srv.app_notifier, "show_approval_notice", lambda *a, **k: None)
    made.mode, made.store = "approve", store
    who, door = srv._agent_connection_context.set("codex-1"), srv._agent_write_door.set(True)
    yield made
    made.settle()
    srv._agent_write_door.reset(door)
    srv._agent_connection_context.reset(who)


# ── 1·2. 승인 창은 위험한 단계를 전부, 글자까지 그대로 ─────────────────────────
def _risky(count):
    many = {}
    for i in range(count):
        many[f"명령{i}"] = {"type": "run_command", "command": f"echo {i}"}
        many[f"실행{i}"] = {"type": "launch", "path": f"p{i}.exe", "args": f"--인자{i}"}
        many[f"파일{i}"] = {"type": "file_op", "op": "delete", "path": f"C:/f{i}"}
        many[f"웹{i}"] = {"type": "browser", "op": "click", "target_value": f"버튼{i}"}
        many[f"글{i}"] = {"type": "browser", "op": "eval", "script": f"js{i}()"}
        many[f"알림{i}"] = {"type": "notify", "message": f"문구{i}"}
        many[f"끄기{i}"] = {"type": "process_ctl", "op": "kill", "process_name": f"k{i}.exe"}
        many[f"키{i}"] = {"type": "paste", "text": f"${{비밀:키{i}}}"}
    return {"actions": many}


def test_위험한_단계는_개수를_자르지_않고_모두_보인다():
    from backend.agent_write_approvals import RISK_FIELDS
    summary = summarize_macro(_risky(60))
    assert {field: len(summary[field]) for field in RISK_FIELDS} == {field: 60 for field in RISK_FIELDS}


def test_긴_줄도_자르지_않는다():
    long = "가" * 3000
    summary = summarize_macro({"actions": {
        "a": {"type": "run_command", "command": long + "끝"}, "b": {"type": "file_op", "op": "move", "path": long, "dest": "D:/끝"},
        "c": {"type": "browser", "op": "fill", "selector": long, "value": "끝"},
        "d": {"type": "browser", "op": "eval", "script": long + "끝"}, "e": {"type": "notify", "message": long + "끝"},
        "f": {"type": "process_ctl", "op": "kill", "process_name": long + "끝"}}})
    for field in ("commands", "file_ops", "browser_steps", "scripts", "notifications", "kills"):
        assert summary[field][0].endswith("끝"), field


def test_뒤에_넣은_단계와_인자만_바꾼_단계도_새_위험으로_잡힌다():
    before, after = _risky(60), _risky(61)
    added = new_risks(summarize_macro(before), summarize_macro(after))
    assert added["commands"] == ["echo 60"] and added["launch_paths"] == ["p60.exe --인자60"]
    args = lambda value: summarize_macro({"actions": {"a": {"type": "launch", "path": "app.exe", "args": value}}})
    assert new_risks(args("/open"), args("/delete-all")) == {"launch_paths": ["app.exe /delete-all"]}


def test_입력값과_입력이_들어가는_자리도_모두_보인다(app):
    names = [f"값{i:02d}" for i in range(30)]
    app.put("많음.json", _macro({n: {"type": "launch", "path": "app.exe", "args": f"${{{n}}}"} for n in names}))
    assert app.run("많음.json", inputs={n: "x" * 400 + n for n in names})["code"] == "user_approval_required"
    summary = app.srv.agent_run_approvals.pending()["summary"]
    assert [item["name"] for item in summary["inputs"]] == names
    assert all(item["value"].endswith(item["name"]) for item in summary["inputs"])
    assert len(summary["input_bound_steps"]) == 30
    app.allow()
    kept = app.srv.agent_run_approvals.approvals()[0]
    assert "inputs" not in kept["summary"] and kept["inputs_digest"], "긴 입력값은 승인 기록 파일에 쌓지 않는다"


def test_오토_모드의_안내도_새_위험을_빠뜨리지_않는다():
    import backend.server as srv
    summary = build_summary("create", {"id": "a.ams", "exists": False, "base": None, "after": _risky(60),
                                       "diff": {"추가됨": {"액션": [f"a{i}" for i in range(100)]}}})
    lines = srv._ai_change_lines(summary)
    assert any("echo 59" in line for line in lines) and len(lines) == 100 + 60 * 8


# ── 4. 덮어쓰기로 안전 설정이 풀리지 않는다 ────────────────────────────────
def _write(app, way, metadata):
    srv, fingerprint = app.srv, app.store.get_data("t.ams")["fingerprint"]
    if way == "script":
        return _d(srv.agent_create_workflow(srv.AgentWorkflowCreateRequest(
            name="t.ams", script=CHECKED, overwrite=True, expected_fingerprint=fingerprint, metadata=metadata)))
    return _d(srv.agent_save_simple_workflow(srv.AgentSimpleWorkflowSaveRequest(
        name="t.ams", steps=[{"do": "key", "key": "enter"}], overwrite=True,
        expected_fingerprint=fingerprint, metadata=metadata)))


@pytest.mark.parametrize("way", ["script", "simple"])
@pytest.mark.parametrize("mode", ["approve", "auto"])
def test_덮어쓸_때_적지_않은_안전_설정은_그대로다(app, way, mode):
    door = app.srv._agent_write_door.set(False)
    app.store.create("t.ams", CHECKED, metadata={"safety": "confirmation_required"})
    app.srv._agent_write_door.reset(door)
    app.mode = mode
    done = _write(app, way, {"description": "설명만 적음"})
    if mode == "approve":
        assert done["code"] == "write_approval_required"
        pending = app.srv.agent_write_approvals.pending()
        assert not any("낮춥니다" in line for line in (pending["summary"]["diff"] or {}).get("전역설정") or [])
        assert app.write_answer(pending["request_id"])["status"] == "applied"
    assert app.store.metadata_for("t.ams")["safety"] == "confirmation_required"


@pytest.mark.parametrize("way", ["script", "simple"])
def test_안전_설정을_명시해서_낮추면_승인_창에_나온다(app, way):
    door = app.srv._agent_write_door.set(False)
    app.store.create("t.ams", CHECKED, metadata={"safety": "confirmation_required", "success_conditions": ["완료"]})
    app.srv._agent_write_door.reset(door)
    _write(app, way, {"safety": "normal", "success_conditions": []})
    shown = "\n".join(app.srv.agent_write_approvals.pending()["summary"]["diff"]["전역설정"])
    assert "첫 번만 확인하도록 낮춥니다" in shown and "성공 판정에서 제외합니다: 완료" in shown


def test_적지_않은_성공_조건도_그대로다(app):
    app.srv._agent_write_door.set(False)
    app.store.create("t.ams", CHECKED, metadata={"success_conditions": ["완료"]})
    fingerprint = app.store.get_data("t.ams")["fingerprint"]
    app.store.create("t.ams", CHECKED, overwrite=True, expected_fingerprint=fingerprint, metadata={"description": "x"})
    assert app.store.metadata_for("t.ams")["success_conditions"] == ["완료"]
    app.srv._agent_write_door.set(True)


@pytest.mark.parametrize("mode", ["approve", "auto"])
def test_새_본문에_없는_성공_조건은_빼고_저장하며_승인_창에_나온다(app, mode):
    door = app.srv._agent_write_door.set(False)
    app.store.create("t.ams", CHECKED, metadata={"safety": "confirmation_required", "success_conditions": ["완료"]})
    app.srv._agent_write_door.reset(door)
    app.mode = mode
    done = _write(app, "simple", None)          # 간단 단계: 엔터 한 번뿐 - '완료' 조건이 없다
    if mode == "approve":
        pending = app.srv.agent_write_approvals.pending()
        assert "성공 판정에서 제외합니다: 완료" in "\n".join(pending["summary"]["diff"]["전역설정"])
        assert app.write_answer(pending["request_id"])["status"] == "applied"
    else:
        assert done.get("status") == "saved", done
    kept = app.store.metadata_for("t.ams")
    assert kept["safety"] == "confirmation_required" and not kept.get("success_conditions")


def test_브라우저_기록_저장도_안전_설정을_풀지_않는다(tmp_path):
    """기록 저장(TraceCompiler)은 메타데이터를 스스로 만든다 - 성공 조건을 비워 적으면 '명시'로 보인다."""
    from backend.simple_workflows import SimpleWorkflowCompiler
    made = SimpleWorkflowCompiler(str(tmp_path)).compile("t", [{"do": "key", "key": "enter"}],
                                                metadata={"description": "RUNNIVE 행동 Trace에서 검토 후 만든 매크로"})
    assert "safety" not in made["metadata"] and "success_conditions" not in made["metadata"]


# ── 5. 열린 매크로(current)도 그 파일의 안전 설정을 따른다 ──────────────────
@pytest.mark.parametrize("name", ["current", " current "])
def test_열린_매크로는_연_파일의_안전_설정을_따른다(app, name):
    app.put("결제.json", _macro({"a": {"type": "single", "coords": [[1, 1]]}}))
    app.store.set_metadata("결제.json", {"safety": "confirmation_required"})
    app.srv._OPENED_FILE["name"] = "결제.json"
    app.run(name)
    pending = app.srv.agent_run_approvals.pending()
    assert pending["summary"]["safety"] == "confirmation_required" and pending["confirmation_required"]


def test_AI_저장소가_다루지_않는_이름을_열어_두어도_current는_승인을_묻는다(app):
    app.srv._OPENED_FILE["name"] = "_임시.json"
    assert app.srv._catalog_secret_names("current") == set()
    app.run("current")
    assert app.srv.agent_run_approvals.pending()["summary"]["safety"] == "normal"


def test_비밀로_적힌_입력의_초기값은_승인_창과_승인_기록에_없다(app):
    app.put("비번.json", _macro({"q": {"type": "launch", "path": "a.exe", "args": "--pw ${pw}"}}, variables={"pw": "Hunter2!!"}))
    app.store.set_metadata("비번.json", {"input_schema": {"pw": {"type": "secret", "required": False}}})
    app.run("비번.json")
    assert "Hunter2" not in json.dumps(app.allow(), ensure_ascii=False)
    with open(app.srv.agent_run_approvals.path, encoding="utf-8") as handle:
        assert "Hunter2" not in handle.read()


def test_열린_파일이_없으면_예전처럼_처음_한_번만_묻는다(app):
    app.run("current")
    assert app.srv.agent_run_approvals.pending()["summary"]["safety"] == "normal"


# ── 6. 셸 판정이 보는 값 = 실제로 실행되는 값 ──────────────────────────────
def test_이름에_공백을_붙인_입력도_셸로_본다(app):
    app.put("열기.json", _macro({"a": {"type": "launch", "path": "${프로그램}"}}))
    app.run("열기.json", inputs={" 프로그램 ": "cmd.exe"})
    summary = app.srv.agent_run_approvals.pending()["summary"]
    assert summary["safety"] == "confirmation_required"
    assert summary["launch_paths"] == ["cmd.exe"] and summary["inputs"][0]["name"] == "프로그램"


def test_변수의_초기값이_셸이면_실행마다_묻는다(app):
    app.put("열기.json", _macro({"a": {"type": "launch", "path": "${프로그램}"}}, variables={"프로그램": "cmd.exe"}))
    app.run("열기.json")
    summary = app.srv.agent_run_approvals.pending()["summary"]
    assert summary["safety"] == "confirmation_required" and "cmd.exe" in summary["launch_paths"][0]


def test_긴_입력_이름도_값에_묶는다():
    name = "가" * 201
    assert input_bound_steps({"a": {"type": "launch", "path": f"${{{name}}}"}}) == ["a: 프로그램 경로"]


# ── 7. 돌려준 허락의 시계 ───────────────────────────────────────────────
def test_돌려준_허락은_처음_허락한_시각부터_10분이다(tmp_path, monkeypatch):
    from backend import agent_run_approvals as module
    now = [1000.0]
    monkeypatch.setattr(module.time, "time", lambda: now[0])
    store = AgentRunApprovalStore(str(tmp_path / "a.json"))
    asked = store.request("m", "fp", connection="c", summary={}, confirmation_required=True, inputs_digest="d")
    store.answer(asked["request_id"], True)
    now[0] += 540
    assert store.consume_one_time_approval("m", "fp", "d")
    store.give_back_one_time_approval("m", "fp", "d")
    assert store.consume_one_time_approval("m", "fp", "d"), "10분 안에는 다시 쓸 수 있다"
    store.give_back_one_time_approval("m", "fp", "d")
    now[0] += 540
    assert not store.consume_one_time_approval("m", "fp", "d")


# ── 8. 텔레그램 질문의 안내 ─────────────────────────────────────────────
@pytest.mark.parametrize("output, running, expected", [
    ({"type": "number"}, True, "버튼으로 답할 수 없습니다"), ({"type": "number"}, False, "버튼으로 답할 수 없습니다"),
    ({"type": "boolean"}, True, "아래 버튼으로 답하세요"), ({"type": "boolean"}, False, "아래 버튼으로 답하세요")])
def test_질문의_안내는_답_버튼이_있는지로_정한다(output, running, expected):
    from backend.remote_answer import TelegramAnswerer
    sent = []
    answerer = TelegramAnswerer(None, lambda: {"chat_id": "1", "token": "t", "screenshot": False},
                                call=lambda token, method, params=None, **k: sent.append(params) or {"message_id": 1},
                                run_key=lambda: "run" if running else None, stop_run=lambda: None)
    answerer.config = lambda: {"chat_id": "1", "token": "t", "screenshot": False}
    answerer._send(answerer.config(), {"request_id": "r", "prompt": "몇 개?", "output": output})
    assert expected in sent[0]["text"]
    assert ("reply_markup" in sent[0]) == (running or output["type"] == "boolean")


# ── 9. 상태줄의 값은 밖으로 나갈 때 가린다 ───────────────────────────────
# (엔진의 함수, 그 함수가 찍는 글) - 자리 목록 자체는 tests/test_promises_hold.py가 붙잡는다.
SHOWN_VALUES = [
    ("_capture_value", '📥 고객 := "홍길동\n서울"'), ("_text_edit", '✂️ 고객 := "홍길동"'),
    ("_text_edit", '연산=extract, 재료="홍길동 010"'),
    ("_apply_for_each_item", '🔁 2/3: 고객 = "홍길동"'), ("_file_operation", "📁 '읽기' 완료 (read): a.txt → \"홍길동\""),
    ("_run_command", "🖥 명령 실행: echo 홍길동\necho 끝"), ("_run_command", "🖥 '명령' 완료 (종료 코드 0) — 홍길동"),
    ("_run_ai_task", "✓ '정리': Claude Code이(가) 일을 마쳤습니다 — 홍길동"), ("_notify_action", "🔔 홍길동 님 완료"),
    ("_browser_control", "🌐 브라우저 이동: https://shop.example/홍길동?q=1"),
    ("receive_signal", "📨 신호 받음: '완료' (ok) — 홍길동"),
    ("_ask_judgment", "🤖 AI 판단 대기(연결된 AI): 홍길동 님인가?"), ("_ask_judgment", "🤖 AI 판단 완료: 홍길동 → ${답} — 그래서\n홍길동"),
    ("_use_fixed_judgment", "📌 고정한 답으로 진행: 홍길동 → ${답} (AI·사용자에게 질문하지 않음)"),
    ("_describe_action_for_dry_run", '📋 텍스트 붙여넣기: "홍길동"'),
    ("_describe_action_for_dry_run", "🖥 명령 실행 (PowerShell): echo 홍길동 (리허설에서는 실행하지 않습니다)"),
    ("_describe_action_for_dry_run", '🔔 알림: "홍길동" (리허설에서는 전송하지 않습니다)'),
    ("_dry_run_browser_step", "📥 고객 = 홍길동"),
    ("_rehearsal_computed_label", '📥 값 = "홍길동" (바깥을 변경하지 않는 값이라 리허설에서도 저장합니다)'),
    ("변수에 숫자 연산", "변수 '고객'에는 텍스트(\"홍길동\")가 들어 있어 숫자 연산을 할 수 없습니다"),
]


@pytest.mark.parametrize("where, line", SHOWN_VALUES)
def test_상태줄의_값은_밖으로_나갈_때_길이만_남는다(where, line):
    masked = mask_shown_values(line)
    assert "홍길동" not in masked and "(텍스트 " in masked, (where, masked)
    assert mask_shown_values(masked) == masked, "두 번 지나도 같다"


def test_값이_아닌_상태줄은_그대로다():
    for line in ("🔁 실패한 액션을 다시 시도합니다(1번째).", "🖥 '명령' 실패 (종료 코드 1)", "📥 받은 파일: a.xlsx",
                 "📁 '정리' 완료 (delete): a.txt", "🌐 브라우저 클릭: 결제하기", "🤖 AI 판단 완료: 예 → ${ok}"):
        assert mask_shown_values(line) == line


def test_이름_칸은_가리지_않고_긴_글도_빨리_가린다():
    from backend.value_mask import mask_values_deep
    assert mask_values_deep({"macro": "🔔 출근 알림", "why": "🔔 출근 알림"}) == {"macro": "🔔 출근 알림", "why": "🔔 (텍스트 5자)"}
    for unit in ("✓ '': ", "🖥 '' 실패 (종료 코드 ", "📁 '' 완료 (a): "):
        begin = time.perf_counter()
        mask_shown_values((unit * 4000)[:8000])
        assert time.perf_counter() - begin < 3, unit


def test_실제_엔진의_목록_반복_줄도_가려진다():
    said, engine = [], macro_core.MacroEngine()
    engine.update_status = said.append
    engine._apply_for_each_item({"for_each_item_var": "고객"}, ["홍길동", "김철수"], 0)
    assert "홍길동" in said[-1], "이 PC의 화면에는 그대로 보인다"
    assert "홍길동" not in mask_shown_values(said[-1])


# ── 10. 되돌릴 수 없는 액션은 변수를 펼친 값으로도 본다 ─────────────────────
def _steered(variables):
    engine = macro_core.MacroEngine()
    engine.update_status = lambda message: None
    engine.is_running, engine.variables = True, dict(variables)
    engine.human_judgment_callback = lambda payload: None
    asked = []
    engine._request_judgment = lambda cond, *a, **k: asked.append(cond) or judgment.result(
        "decided", value="진행", executor="human")
    return engine, asked


HIDDEN = [({"type": "browser", "op": "click", "name": "누르기", "target_value": "${글}"}, {"글": "결제하기"}),
          ({"type": "find_click", "name": "찾기", "texts": ["${글}"]}, {"글": "삭제"}),
          ({"type": "launch", "name": "열기", "path": "${글}"}, {"글": "cmd.exe"}),
          ({"type": "launch", "name": "열기", "path": "explorer.exe", "args": "a.bat"}, {})]


@pytest.mark.parametrize("action, variables", HIDDEN)
def test_AI가_길을_정했으면_변수에_든_결제_앞에서도_묻는다(action, variables):
    engine, asked = _steered(variables)
    engine._guard_irreversible(action)
    assert asked == [], "AI가 길을 정하지 않은 평소 실행은 묻지 않는다"
    engine._ai_steered = {"what": "판단", "by": "연결된 AI"}
    engine._guard_irreversible(action)
    assert len(asked) == 1


def test_펼쳐도_되돌릴_수_있으면_묻지_않고_비밀은_펼치지_않는다():
    engine, asked = _steered({"글": "받은편지함"})
    engine._ai_steered = {"what": "판단", "by": "연결된 AI"}
    engine._run_secret_inputs = {"암호": "결제하기"}
    engine.secret_resolver = lambda text: "결제하기"
    for target in ("${글}", "${암호}", "${비밀:암호}", "${없음}"):
        engine._guard_irreversible({"type": "browser", "op": "click", "name": "열기", "target_value": target})
    assert asked == []
    assert irreversible.reason({"type": "launch", "path": "notepad.exe", "args": "a.txt"}) is None


# ── 12. 대기줄이 꽉 차면 500이 아니라 읽을 수 있는 오류 ───────────────────────
@pytest.mark.parametrize("way", ["condition", "safety", "recording"])
def test_저장_대기줄이_꽉_차면_429로_답한다(app, way, monkeypatch):
    srv = app.srv
    door = srv._agent_write_door.set(False)
    app.store.create("t.ams", SCRIPT, metadata={"safety": "confirmation_required"})
    srv._agent_write_door.reset(door)
    for _ in range(srv.agent_write_approvals.MAX_PENDING):
        srv.agent_write_approvals.request(kind="patch", workflow="x", connection="c", summary={}, perform=dict)
    fingerprint = app.store.get_data("t.ams")["fingerprint"]
    if way == "safety":
        response = srv.agent_set_workflow_metadata(
            "t.ams", srv.AgentWorkflowMetadataRequest(metadata={"safety": "normal"}))
    else:
        from backend.agent_authoring import AgentAuthoringRuntime
        authoring = AgentAuthoringRuntime(app.store, app.saves)
        monkeypatch.setattr(srv, "agent_authoring", authoring)
        if way == "condition":
            response = srv.agent_create_condition(srv.AgentConditionCreateRequest(
                workflow_id="t.ams", expected_fingerprint=fingerprint, name="조건", condition_type="text", texts=["확인"]))
        else:
            monkeypatch.setattr(authoring, "review_recording", lambda sid, **k: app.store.review_data(
                "t.ams", app.store.get_data("t.ams")["data"], expected_fingerprint=fingerprint))
            response = srv.agent_commit_recording("s", srv.AgentRecordingCommitRequest())
    assert response.status_code == 429
    assert "저장 요청이 이미 5개" in _d(response)["message"]


# ── 13. 브라우저 입력은 넣을 값까지 보인다 ─────────────────────────────────
def test_브라우저_입력_승인에_넣을_값이_보인다(app, monkeypatch):
    class Session:
        host_allowed = has_command = lambda self, *a, **k: False

        def get(self, session_id, *, owner):
            return {"last_observation_id": "o"}
    monkeypatch.setattr(app.srv, "hybrid_sessions", Session())
    long = "계좌 123-456으로 " + "가" * 300 + " 보내 주세요"
    for value, expected in ((dict(value=long), long), (dict(value_ref="주소"), "${주소}"), ({}, "(빈 값)")):
        app.srv.agent_hybrid_action("s", app.srv.AgentHybridActionRequest(
            op="fill", command_id="1", by="label", target="메모" * 100, expected_observation_id="o", **value))
        pending = app.srv.agent_run_approvals.pending()
        assert pending["summary"]["browser_targets"] == [f"fill: {'메모' * 100} ← {expected}"]
        app.srv.agent_run_approvals.answer(pending["request_id"], False)


# ── 14. 비밀 값이 실패 목록·실행 기록으로 나가지 않는다 ───────────────────────
def test_실패_목록도_비밀과_읽은_값을_가린다(app, monkeypatch):
    class Repair:
        def list_failures(self, limit):
            return [{"why": "SECRET123 로그인 실패"}, {"why": "변수 'a'에는 텍스트(\"홍길동\")가 들어 있어 숫자 연산을 할 수 없습니다"}]
    monkeypatch.setattr(app.srv, "agent_repair", Repair())
    monkeypatch.setattr(app.srv.credentials, "scrub", lambda value: json.loads(
        json.dumps(value, ensure_ascii=False).replace("SECRET123", "●●●●")))
    text = json.dumps(_d(app.srv.agent_find_failures()), ensure_ascii=False)
    assert "●●●●" in text and "SECRET123" not in text and "홍길동" not in text


@pytest.mark.parametrize("way", ["workflow", "macro"])
def test_목록에만_비밀로_적힌_입력도_실행_기록에서_가린다(app, way):
    app.put("로그인.json", _macro({"a": {"type": "paste", "text": "${암호}"}}))
    app.store.set_metadata("로그인.json", {"input_schema": {"암호": {"type": "secret"}}})
    srv = app.srv
    start = (lambda: app.run("로그인.json", inputs={"암호": "Hunter2!!"})) if way == "macro" else (
        lambda: _d(srv.agent_run_workflow(srv.AgentWorkflowRunRequest(
            workflow="로그인.json", inputs={"암호": "Hunter2!!"}, wait=False))))
    assert start()["code"] == "user_approval_required"
    assert "Hunter2!!" not in json.dumps(app.allow(), ensure_ascii=False)
    done = start()
    assert done.get("run_id"), done
    app.settle()
    assert app.did == ["a"]
    full = srv.agent_get_run(done["run_id"], detail="full")
    assert "Hunter2!!" not in json.dumps(full, ensure_ascii=False, default=str)
