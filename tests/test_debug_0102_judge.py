# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI·사용자 판단, 원격 알림, 외부 전송 기록, AI가 부르는 도구의 결함(2027-01-02 디버깅). 전송과 AI 호출은 모두 가짜다."""
import io
import json
import os
import sys
import urllib.error

import pytest
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import agent_cli
from backend import headless_judge as hj
from backend import judgment_history, notifier, outbound_log, remote_answer
from backend.agent_repair import RepairError, RepairStore
from macro_core import MacroEngine
from tests.test_remote_answer import _FakeTelegram, _buttons, _config, _setup

KEY = "sk-가짜열쇠-123456"


def _mask(value):
    if isinstance(value, str):
        return value.replace(KEY, "●●●●").replace("87654321", "●●●●")
    if isinstance(value, dict):
        return {k: _mask(v) for k, v in value.items()}
    return [_mask(v) for v in value] if isinstance(value, (list, tuple)) else value


def _judge(answer=None, **options):
    """(판단기, 보낸 글 목록). 실제 질문 글(build_prompt)까지 만든다."""
    sent = []

    def ask(_exe, payload, _png, _dir, _timeout, _job, model=""):
        sent.append(hj.build_prompt(payload) + json.dumps(hj.answer_schema(payload.get("output") or {}), ensure_ascii=False))
        return answer or {"answer": True, "cannot_decide": False, "reason": ""}
    judge = hj.HeadlessJudge(lambda: {p: {"enabled": True} for p in hj.PROVIDERS}, capture=lambda _r: b"png", scrub=_mask,
                             askers={p: ask for p in hj.PROVIDERS}, **options)
    judge.available = lambda _p: True
    judge._target = lambda _p, _c: "x"
    judge._cached_status = lambda _p: {"vision": True}
    return judge, sent


# ---------------------------------------------------------------- 1. 실행할 때 받는 입력값
def _published(prompt, variables=None, inputs=None, secrets=None):
    engine = MacroEngine()
    engine.variables.update(variables or {})
    engine._run_inputs, engine._run_secret_inputs = inputs or {}, secrets or {}
    engine.is_running = True
    seen = []
    engine._ask_judgment_executor = lambda payload, *_a: (seen.append(payload), ("stopped", None))[1]
    engine.human_judgment_callback = lambda _p: None
    engine._request_judgment({"name": "품절", "agent_prompt": prompt, "agent_executors": ["human"]})
    return seen[0]


def test_실행할_때_받는_입력값도_AI에게_간다():
    payload = _published("${상품}과 ${ 수량 }이 맞나? ${비번}", {"수량": 3}, {"상품": "청소기"}, {"비번": "비밀번호입니다"})
    assert payload["variables"] == {"상품": "청소기", "수량": 3}, "비밀 입력은 빠진다"
    judge, sent = _judge()
    judge.ask("claude_cli", dict(payload, prompt_template="${상품}과 ${ 수량 }이 맞나?"))
    assert '"상품": "청소기"' in sent[0] and '"수량": 3' in sent[0]


@pytest.mark.parametrize("provider", hj.PROVIDERS)
def test_값을_모르는_이름이_남으면_묻지_않고_다음_순서로_넘긴다(provider):
    judge, sent = _judge()
    with pytest.raises(hj.JudgeError) as error:
        judge.ask(provider, {"prompt": "${상품} 품절?", "prompt_template": "${상품} 품절?", "variables": {}})
    assert error.value.status == "provider_error" and "${상품}" in error.value.message and sent == []


def test_비밀_입력과_모르는_이름은_안내가_다르다():
    judge, sent = _judge()
    seen = _published("${암호} 칸이 찼나?", secrets={"암호": "비밀번호값"})
    assert "비밀번호값" not in json.dumps(seen, ensure_ascii=False, default=str)
    with pytest.raises(hj.JudgeError) as error:
        judge.ask("claude_cli", dict(seen, output={"type": "boolean"}))
    assert "비밀 입력 ${암호}" in error.value.message and "찾지 못해" not in error.value.message
    with pytest.raises(hj.JudgeError) as error:
        judge.ask("claude_cli", dict(_published("화면에 ${name}이 보이나?"), output={"type": "boolean"}))
    assert "${}{name}" in error.value.message and sent == []
    judge.ask("claude_cli", dict(_published("화면에 ${}{name}이 보이나?"), output={"type": "boolean"}))
    assert "화면에 ${name}이 보이나?" in sent[0]


# ---------------------------------------------------------------- 3. 보안 키 가리기
@pytest.mark.parametrize("provider", hj.PROVIDERS)
def test_창_없는_AI에게_보안_키_값이_가지_않는다(provider):
    judge, sent = _judge()
    judge.ask(provider, {"prompt": f"{KEY} 맞나?", "prompt_template": "${글} ${번호} 맞나?",
                         "variables": {"글": f"토큰 {KEY}", "번호": 87654321}})
    assert KEY not in sent[0] and "87654321" not in sent[0] and "●●●●" in sent[0]


@pytest.mark.parametrize("extra", [{"output": {"type": "choice", "options": ["가", KEY]}}, {"choices": ["예", KEY]}])
def test_답_후보에_보안_키가_있으면_보내지_않는다(extra):
    judge, sent = _judge()
    with pytest.raises(hj.JudgeError) as error:
        judge.ask("claude_cli", dict({"prompt": "골라", "prompt_template": "골라"}, **extra))
    assert error.value.status == "provider_error" and KEY not in error.value.message and sent == []


def test_작업_요청·이어가기·글_질문도_가린다(monkeypatch, tmp_path):
    sent = []
    answers = {"claude_cli": json.dumps({"type": "result", "result": "끝"}).encode(), "codex_cli": b"ok"}

    def run(_job, cmd, stdin, *_a):
        sent.append(stdin.decode("utf-8"))
        return 0, answers[cmd[0]], b""
    monkeypatch.setattr(hj, "_run", run)
    monkeypatch.setattr(hj, "_prefix", lambda exe: [exe])
    judge, _sent = _judge(json_askers={p: lambda _e, prompt, *_a, **_k: sent.append(prompt) or {} for p in hj.PROVIDERS})
    judge._target = lambda provider, _c: provider
    for provider in hj.TASK_PROVIDERS:
        judge.run_task(provider, str(tmp_path), f"이 키로 {KEY}")
        judge.continue_work(provider, str(tmp_path), f"이 키로 {KEY}")
    for provider in hj.PROVIDERS:
        judge.ask_text(provider, f"이 키로 {KEY}", {})
    assert len(sent) == 7 and all(KEY not in text and "●●●●" in text for text in sent)


def test_텔레그램_버튼도_가리고_같아지면_번호를_붙인다():
    desk, engine, tg, answerer, _h = _setup({"output": {"type": "choice", "options": [f"{KEY}", "87654321", "없음"]}})
    answerer.scrub = _mask
    answerer.step()
    assert all(KEY not in json.dumps(p, ensure_ascii=False) for p in tg.sent())
    buttons = _buttons(tg.sent("sendMessage")[0])
    assert [b["text"] for b in buttons[:3]] == ["1. ●●●●", "2. ●●●●", "3. 없음"]
    tg.press(buttons[1]["callback_data"])
    answerer.step()
    assert engine.received[-1]["value"] == "87654321", "값은 그대로 전달된다"
    assert all("87654321" not in json.dumps(p, ensure_ascii=False) for p in tg.sent())


def test_주간_일지도_보내기_직전에_가린다(monkeypatch):
    import backend.server as server
    sent = []
    monkeypatch.setattr(server, "_not_desktop_window", lambda _r: None)
    monkeypatch.setattr(server, "_load_notify_config", lambda: {})
    monkeypatch.setattr(server, "scrub_secrets", _mask)
    monkeypatch.setattr(server, "weekly_digest", lambda _w: {"text": f"실패: {KEY}"})
    monkeypatch.setattr(server.notifier, "send_all_configured_alerts_sync",
                        lambda _c, text: sent.append(text) or [{"ok": True}])
    server.weekly_digest_send(server.DigestSendRequest(), None)
    assert sent and KEY not in sent[0]


# 보관함 파일이 있는데 읽지 못하면 밖으로 보내지 않는다. 파일이 없으면 전처럼 보낸다.
@pytest.fixture(params=["깨짐", "잠김"])
def broken_vault(request, monkeypatch, tmp_path):
    from backend import credentials as vault, server
    store = vault.CredentialStore(str(tmp_path / "credentials.json"))
    if request.param == "깨짐":
        (tmp_path / "credentials.json").write_text("{", encoding="utf-8")
    else:
        store.set("시험", KEY)
        store = vault.CredentialStore(store.path)

        def locked():
            raise vault.CredentialError("credentials_unreadable", "잠김")
        monkeypatch.setattr(store, "_load", locked)
    monkeypatch.setattr(server, "credentials", store)
    messages = []
    monkeypatch.setattr(server, "broadcast_status", messages.append)
    monkeypatch.setattr(server, "_not_desktop_window", lambda _r: None)
    monkeypatch.setattr(server, "_load_notify_config", lambda: {})
    return server, messages, tmp_path


def test_보관함을_못_읽으면_AI에게_보내지_않는다(broken_vault, monkeypatch):
    server, _messages, folder = broken_vault
    ran = []
    monkeypatch.setattr(hj, "_run", lambda *a, **k: ran.append(a))
    judge, sent = _judge(json_askers={"claude_cli": lambda *a, **k: ran.append(a)})
    judge.scrub = server.scrub_outgoing
    for send in (lambda: judge.ask("claude_cli", {"prompt": KEY, "output": {"type": "boolean"}}),
                 lambda: judge.ask_text("claude_cli", KEY, {}),
                 lambda: judge.continue_work("claude_cli", str(folder), KEY),
                 lambda: judge.run_task("claude_cli", str(folder), KEY)):
        with pytest.raises(hj.JudgeError, match="AI에게 전송하지 않았습니다. 보안 키 보관함 파일을 읽을 수 없어"):
            send()
    assert sent == ran == []


def test_보관함을_못_읽으면_알림은_정해진_글만_일지·패키지는_보내지_않는다(broken_vault, monkeypatch):
    server, messages, _folder = broken_vault
    sent = []
    alerts = []
    monkeypatch.setattr(server.notifier, "send_all_configured_alerts", lambda *a, **k: alerts.append(a))
    monkeypatch.setattr(server.notifier, "send_all_configured_alerts_sync", lambda *a, **k: sent.append(a))
    monkeypatch.setattr(server, "weekly_digest", lambda _w: {"text": KEY})
    server._send_notify_alert(KEY, include_screenshot=True, user_text=True)
    (config, text), = alerts
    assert text == server.native_text.tr(server._NOTICE_WITHOUT_CONTENT) and config["include_screenshot"] is False
    assert "알림의 내용을 전송하지 않았습니다. 보안 키 보관함 파일" in messages[0]
    reply = server.weekly_digest_send(server.DigestSendRequest(), None)
    assert reply["status"] == "error" and "보안 키 보관함 파일" in reply["message"] and sent == []
    reply = server.bundle_export(None)
    assert reply.status_code == 400 and "보안 키 보관함 파일" in reply.body.decode("utf-8")


def test_보관함을_못_읽으면_매크로_원문과_바뀐_점을_주지_않는다(broken_vault):
    from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
    server, _messages, folder = broken_vault
    source = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    assert "workflow_store.source_scrub = scrub_outgoing" in source
    saves = folder / "saves"
    saves.mkdir()
    text = f'version 2\ncycle "c":\n    launch "열기" "{KEY}"\n    wait 1s\nsequence repeat 1:\n    run cycle "c"\n'
    (saves / "일.ams").write_text(text, encoding="utf-8")
    store = AgentWorkflowStore(str(saves), str(folder / "assets"), catalog_path=str(folder / "cat.json"))
    fingerprint = store.get_source("일.ams")["fingerprint"]
    store.source_masker, store.source_scrub = server.credentials.mask_typed, server.scrub_outgoing
    patch = text.split("sequence")[0].replace("1s", "9s")
    for use in (lambda: store.get_source("일.ams"), lambda: store.preview_patch("일.ams", patch),
                lambda: store.patch("일.ams", patch, expected_fingerprint=fingerprint)):
        with pytest.raises(WorkflowStoreError) as error:
            use()
        assert error.value.code == "secret_masking_failed" and KEY not in str(error.value)
    assert (saves / "일.ams").read_text(encoding="utf-8") == text


def test_매크로_원문의_개요와_수정_답에도_보안_키가_없다(tmp_path):
    from backend import credentials as vault
    from backend.agent_workflows import AgentWorkflowStore
    keys = vault.CredentialStore(str(tmp_path / "credentials.json"))
    keys.set("시험", KEY)
    text = f'version 2\ncycle "c":\n    launch "{KEY}" "notepad.exe"\n    wait 1s\nsequence repeat 1:\n    run cycle "c"\n'
    (tmp_path / "일.ams").write_text(text, encoding="utf-8")
    store = AgentWorkflowStore(str(tmp_path), str(tmp_path / "assets"), catalog_path=str(tmp_path / "cat.json"))
    store.source_masker, store.source_scrub = keys.mask_typed, keys.scrub
    read = store.get_source("일.ams")
    assert KEY not in json.dumps(read, ensure_ascii=False)
    patch = 'version 2\ncycle "다른":\n    launch "열기" "calc.exe"\n'
    shown = store.preview_patch("일.ams", patch)
    done = store.patch("일.ams", patch, expected_fingerprint=read["fingerprint"])
    assert KEY not in json.dumps([shown, done], ensure_ascii=False)
    assert KEY in (tmp_path / "일.ams").read_text(encoding="utf-8")


def test_보관함을_못_읽으면_텔레그램_질문을_보내지_않는다(broken_vault):
    server, _messages, _folder = broken_vault
    desk, _engine, tg, answerer, _h = _setup({"prompt": KEY})
    shown = []
    answerer.scrub, answerer.log = server.scrub_outgoing, shown.append
    answerer.step()
    answerer.step()
    assert tg.sent("sendMessage") == [] and desk.pending() is not None
    assert len(shown) == 1 and "보안 키 보관함 파일" in shown[0]


def _agent_call(monkeypatch, server):
    from starlette.testclient import TestClient
    monkeypatch.setattr(server.agent_connections, "connection_for_token", lambda _t: "codex-1")
    monkeypatch.setattr(server.agent_connections, "permissions_for_token", lambda _t: set(server._AGENT_ALL_PERMISSIONS))
    monkeypatch.setattr(server.agent_connections, "note_direct_call", lambda _c: None)
    client = TestClient(server.app, raise_server_exceptions=False)

    def call(method, path, body=None):
        reply = client.request(method, "/api/agent" + path, json=body, headers={
            "Authorization": "Bearer test", "Host": f"127.0.0.1:{server.APP_PORT}"})
        return reply.status_code, reply.json()
    return call


def test_보관함을_못_읽으면_연결된_AI의_요청은_아무_일도_하지_않고_끝난다(broken_vault, monkeypatch):
    server, _messages, folder = broken_vault
    worked = []

    class Anything:
        def __getattr__(self, name):
            return lambda *a, **k: worked.append(name) or {"text": KEY}
    for name in ("agent_repair", "agent_write_approvals", "hybrid_sessions", "workflow_store", "agent_authoring", "agent_runtime"):
        monkeypatch.setattr(server, name, Anything())
    call = _agent_call(monkeypatch, server)
    for method, path, body in (("GET", "/failures", None), ("GET", "/failures/f1", None), ("GET", "/workflow-writes/w1", None),
                               ("GET", "/hybrid/sessions/s1", None), ("POST", "/hybrid/sessions/s1/observe", {}),
                               ("GET", "/hybrid/traces/t1", None), ("GET", "/workflows/a.ams/source", None),
                               ("POST", "/runs/r1/checkpoint-view", {}), ("GET", "/없는-새-경로", None)):
        code, answer = call(method, path, body)
        assert (code, answer["code"]) == (503, "secret_masking_failed"), (path, answer)
        assert "보안 키 보관함" in answer["message"] and str(folder) not in str(answer) and KEY not in str(answer)
    assert worked == []


def test_보관함을_못_읽어도_AI_실행은_시작·조회·정지되고_내용만_빠진다(broken_vault, monkeypatch):
    server, _messages, _folder = broken_vault
    record = {"run_id": "r1", "status": "attention_required", "mode": "live", "logs": [KEY], "last_message": KEY,
              "checkpoint": {"prompt": KEY}, "outputs": {"a": KEY}}
    stopped = []

    class Runtime:
        def get_run(self, *_a):
            return dict(record)

        def get_active_run(self, **_k):
            return dict(record)

        def stop_run(self, run_id, caller=None):
            stopped.append(run_id)
            return dict(record, status="stopped")
    monkeypatch.setattr(server, "agent_runtime", Runtime())
    monkeypatch.setattr(server, "engine", MacroEngine())
    call = _agent_call(monkeypatch, server)
    for reply, status in ((call("GET", "/runs/r1"), "attention_required"), (call("POST", "/runs/r1/stop", {}), "stopped")):
        assert reply[0] == 200 and reply[1]["run_id"] == "r1" and reply[1]["status"] == status, reply
        assert reply[1]["content_withheld"] and "보안 키 보관함" in reply[1]["last_message"] and KEY not in str(reply)
    assert stopped == ["r1"]
    code, health = call("GET", "/health")
    assert code == 200 and health["status"] == "ready" and health["active_run"]["run_id"] == "r1" and KEY not in str(health)
    # 처리하는 동안 못 읽게 된 경우에도 내용은 나가지 않는다.
    gaps = iter([True, False])
    monkeypatch.setattr(server, "_can_hide_secrets", lambda: next(gaps))
    monkeypatch.setattr(server, "agent_repair", type("R", (), {"list_failures": lambda *_a: [{"why": KEY}]})())
    code, answer = call("GET", "/failures")
    assert code == 200 and answer["content_withheld"] and KEY not in str(answer)


@pytest.mark.parametrize("late", [False, True])
def test_보관함을_못_읽으면_연결된_AI_대신_질문_창의_사용자가_답한다(late):
    import threading
    import time
    from backend.judgment_desk import HumanJudgmentDesk
    engine, desk = MacroEngine(), HumanJudgmentDesk()
    gap, asked_ai, done = [] if late else ["못 읽음"], [], []
    engine.secret_gap_callback = lambda: gap[0] if gap else ""
    engine.agent_checkpoint_callback = asked_ai.append
    engine.human_judgment_callback = desk.publisher(engine, source="시험")
    engine.is_running = True
    worker = threading.Thread(target=lambda: done.append(engine._request_judgment(
        {"name": "품절", "agent_prompt": "품절인가?", "agent_executors": ["connected_agent"]})), daemon=True)
    worker.start()

    def until(check):
        end = time.time() + 5
        while not check() and time.time() < end:
            time.sleep(0.02)
        assert check()
    if late:
        until(lambda: asked_ai)
        assert desk.pending() is None
        gap.append("못 읽음")
    until(desk.pending)
    desk.answer(desk.pending()["request_id"], value=True)
    worker.join(5)
    assert done[0]["status"] == "decided" and done[0]["value"] is True and done[0]["executor"] == "human"
    assert engine.is_running and engine._asking_human == 0 and desk.pending() is None
    assert [bool(x) for x in asked_ai] == ([True, False] if late else [])


def test_값_하나를_꺼내다_실패한_읽기는_기억하지_않는다(monkeypatch, tmp_path):
    from backend import credentials as vault
    store = vault.CredentialStore(str(tmp_path / "credentials.json"))
    store.set("하나", KEY)
    store.set("둘", "다른-보안-키-999")
    store = vault.CredentialStore(store.path)
    real, fail = store.get, [vault.CredentialError("credentials_unreadable", "잠김"), OSError("잠김")]

    def flaky(name):
        if name == "둘" and fail:
            raise fail.pop()
        return real(name)
    monkeypatch.setattr(store, "get", flaky)
    assert store.scrub_gap() and store.scrub_gap()                  # 두 가지 실패를 각각 알린다
    assert store.scrub_gap() == ""
    assert store.scrub(f"{KEY} 다른-보안-키-999").count(vault.MASK) == 2
    monkeypatch.setattr(store, "get", lambda _n: (_ for _ in ()).throw(vault.CredentialError("credential_locked", "다른 계정")))
    store._scrub_cache_key = None
    assert store.scrub_gap() == "" and store.locked_names() == ["하나", "둘"]      # 이 PC에서 풀 수 없는 값은 전처럼 막지 않는다


def test_보관함_파일이_없거나_읽히면_전처럼_보낸다(monkeypatch, tmp_path):
    from backend import credentials as vault, server
    store = vault.CredentialStore(str(tmp_path / "credentials.json"))
    monkeypatch.setattr(server, "credentials", store)
    assert server.scrub_outgoing(f"글 {KEY}") == f"글 {KEY}"
    store.set("시험", KEY)
    assert KEY not in server.scrub_outgoing(f"글 {KEY}")
    monkeypatch.setattr(store, "_load", lambda: 1 / 0)          # 이미 읽은 파일은 다시 읽지 않는다
    assert KEY not in server.scrub_outgoing(f"글 {KEY}")


# ---------------------------------------------------------------- 4. 늦은 답
class _Reply(io.BytesIO):
    status = 200


def _client(monkeypatch, outcomes):
    client = agent_cli.AgentClient(base_url="http://127.0.0.1:9", token="t", auto_start=True)
    calls, launches = [], []

    def send(request, timeout):
        calls.append(request.get_method())
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _Reply(json.dumps(outcome).encode())
    monkeypatch.setattr(agent_cli, "urlopen_local", send)
    client._launch_and_wait = lambda: launches.append(1) or True
    return client, calls, launches


@pytest.mark.parametrize("late", [TimeoutError("timed out"), urllib.error.URLError(TimeoutError("timed out")),
                                  ConnectionResetError()])
def test_답이_늦은_요청은_다시_보내지_않고_확인할_도구를_알린다(monkeypatch, late):
    client, calls, launches = _client(monkeypatch, [late, {"run_id": "두 번째"}])
    with pytest.raises(agent_cli.AgentClientError) as error:
        client.request("POST", "/api/agent/workflows/run", {})
    assert calls == ["POST"] and launches == []
    assert error.value.code == "result_unknown" and "get_active_run" in str(error.value)
    assert "연결하지 못했습니다" not in str(error.value)


def test_조회는_다시_보내고_꺼진_앱은_켠_뒤_다시_보낸다(monkeypatch):
    client, calls, launches = _client(monkeypatch, [TimeoutError(), {"ok": 1}])
    assert client.request("GET", "/api/agent/macros") == {"ok": 1} and launches == []
    refused = urllib.error.URLError(ConnectionRefusedError())
    client, calls, launches = _client(monkeypatch, [refused, {"ok": 2}])
    assert client.request("POST", "/api/agent/workflows/run", {}) == {"ok": 2}
    assert calls == ["POST", "POST"] and launches == [1]


@pytest.mark.parametrize("call", [lambda c: c.validate_workflow("x"), lambda c: c.observe_screen({}),
                                  lambda c: c.test_condition("a", "b")])
def test_아무것도_바꾸지_않는_요청은_한_번_더_보낸다(monkeypatch, call):
    client, calls, launches = _client(monkeypatch, [TimeoutError(), {"ok": 1}])
    assert call(client) == {"ok": 1} and calls == ["POST", "POST"] and launches == []
    client, calls, _l = _client(monkeypatch, [TimeoutError(), TimeoutError()])
    with pytest.raises(agent_cli.AgentClientError) as error:
        call(client)
    assert error.value.code == "no_response" and len(calls) == 2


def test_판단_화면_보기는_다시_보내지_않는다(monkeypatch):
    client, calls, _l = _client(monkeypatch, [TimeoutError(), {"already_delivered": True}])
    with pytest.raises(agent_cli.AgentClientError) as error:
        client.request("POST", "/api/agent/runs/r1/checkpoint-view", {})
    assert error.value.code == "result_unknown" and calls == ["POST"]


def test_확인할_도구_이름은_모두_있는_도구다():
    names = {tool["name"] for tool in agent_cli.TOOLS}
    assert {name for _part, name in agent_cli._CHECK_TOOLS} <= names


# ---------------------------------------------------------------- 5. 긴 값
def test_긴_변수_값은_값마다_자르고_얼마나_잘랐는지_적는다():
    def prompt(mail):
        return hj.build_prompt({"prompt_template": "${메일} ${고객}", "variables": {"메일": mail, "고객": "홍길동"}})
    text = prompt("가" * 2500 + "환불 요청합니다")
    assert "환불 요청합니다" in text and "홍길동" in text and "are cut" not in text
    text = prompt("가" * 50_000)
    assert "홍길동" in text and "메일: only the first 19997 of 50000 characters" in text and len(text) < 23_000


def test_긴_텔레그램_질문은_사진과_글을_나눠_보낸다():
    desk, engine, tg, answerer, _h = _setup({"prompt": "가" * 1100 + " 환불 요청이 아닌가?"}, _config(screenshot=True))
    answerer.step()
    assert [m for m, _p, _f in tg.calls if m.startswith("send")] == ["sendPhoto", "sendMessage"]
    message = tg.sent("sendMessage")[0]
    assert "환불 요청이 아닌가?" in message["text"] and "아래 버튼" in message["text"]
    assert "reply_markup" not in tg.sent("sendPhoto")[0]
    tg.press(_buttons(message)[0]["callback_data"])
    answerer.step()
    assert engine.received[-1]["value"] is True
    desk, engine, tg, answerer, _h = _setup({"prompt": "😀" * 5000})
    answerer.step()
    text = tg.sent("sendMessage")[0]["text"]
    assert notifier.text_units(text) <= 4096 and "전체 5000자 중 앞" in text and "아래 버튼" in text


# ---------------------------------------------------------------- 6·8. 거절된 사진, 답 없는 전송
class _Response:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body or {"ok": status == 200}

    def json(self):
        return self._body


@pytest.fixture()
def log(tmp_path):
    previous = outbound_log._path
    outbound_log.configure(str(tmp_path / "out.jsonl"))
    yield lambda: outbound_log.recent()[::-1]
    outbound_log.configure(previous)


def test_사진이_거절되면_질문_글만_다시_보낸다(log):
    class Refuses(_FakeTelegram):
        def __call__(self, token, method, params=None, files=None, timeout=15.0):
            if files:
                raise remote_answer.RemoteError("PHOTO_INVALID_DIMENSIONS")
            return super().__call__(token, method, params, files, timeout)
    desk, engine, _tg, answerer, _h = _setup({}, _config(screenshot=True))
    tg = answerer.call = Refuses()
    answerer.step()
    message = tg.sent("sendMessage")[0]
    assert "사진은 전송하지 못했습니다" in message["text"] and _buttons(message)
    assert [(e["ok"], "photo" in e) for e in log()] == [(False, True), (True, False)]


@pytest.mark.parametrize("pressed", [1, 101])        # 사진 메시지 · 나중에 온 텍스트 메시지
@pytest.mark.parametrize("text_fails", [False, True])
def test_사진의_답이_늦으면_두_질문의_버튼이_모두_답이_된다(log, pressed, text_fails):
    class Late(_FakeTelegram):
        """도착은 했는데 답이 없다."""
        def __call__(self, token, method, params=None, files=None, timeout=15.0):
            if files or (text_fails and method == "sendMessage" and (params or {}).get("reply_markup")):
                self.calls.append((method, dict(params or {}), bool(files)))
                error = remote_answer.RemoteError("Read timed out")
                error.unanswered = True
                raise error
            return super().__call__(token, method, params, files, timeout)
    desk, engine, _tg, answerer, _h = _setup({}, _config(screenshot=True))
    tg = answerer.call = Late()
    answerer.step()
    photo, text = tg.sent("sendPhoto")[0], tg.sent("sendMessage")[0]
    assert "사진이 도착했는지 확인하지 못했습니다" in text["text"]
    first = _buttons(photo)[0]["callback_data"]
    assert first == _buttons(text)[0]["callback_data"]
    tg.press(first, message_id=pressed)
    answerer.step()
    assert desk.pending() is None and [r["value"] for r in engine.received] == [True]
    # 남은 버튼은 끝난 질문이고, 다음 질문의 답이 되지 않는다.
    desk.publish(engine, {"checkpoint_id": "c2", "condition_name": "다음", "prompt": "지울까?", "output": {"type": "boolean"},
                          "choices": ["예", "아니오"]})
    answerer.step()
    tg.press(first, message_id=1, update_id=2)
    answerer.step()
    assert tg.sent("answerCallbackQuery")[-1]["text"] == "이미 끝난 질문입니다."
    assert desk.pending() is not None and len(engine.received) == 1


def test_질문_전송이_실패해도_기록을_남긴다(log):
    desk, engine, tg, answerer, _h = _setup({})

    def fail(*_a, **_k):
        raise remote_answer.RemoteError("Read timed out")
    answerer.call = fail
    answerer.step()
    assert [e["ok"] for e in log()] == [False]


HOOK = "https://discord.com/api/webhooks/123456789/abcdefghijk"
SENDERS = [lambda png, text="실패": notifier.send_discord_alert(HOOK, text, png=png, photo="all"),
           lambda png, text="실패": notifier.send_telegram_alert("1:a", "5", text, png=png, photo="all", reply_markup="{}")]


def _fake_post(monkeypatch, photo_outcome, text_outcome=None):
    posts = []

    def post(_url, **kwargs):
        posts.append(kwargs)
        outcome = photo_outcome if kwargs.get("files") else (text_outcome or _Response())
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    monkeypatch.setattr(notifier, "requests", type("R", (), {"post": staticmethod(post)}))
    return posts


@pytest.mark.parametrize("send", SENDERS)
@pytest.mark.parametrize("outcome, note", [(_Response(413), "사진은 전송하지 못했습니다"),
                                           (OSError("Read timed out"), "사진이 도착했는지 확인하지 못했습니다")])
def test_알림_사진이_안_가면_글만_보내고_둘_다_기록한다(monkeypatch, log, send, outcome, note):
    posts = _fake_post(monkeypatch, outcome)
    ok, detail = send(b"png")
    assert ok and detail.endswith(f"({note})") and len(posts) == 2
    assert note in str(posts[1].get("json") or posts[1].get("data"))
    assert [(e["ok"], "photo" in e) for e in log()] == [(False, True), (True, False)]


@pytest.mark.parametrize("send", SENDERS)
def test_주소가_틀린_거절은_다시_보내지_않고_시간_초과는_실패로_기록한다(monkeypatch, log, send):
    posts = _fake_post(monkeypatch, _Response(404))
    assert send(b"png")[0] is False and len(posts) == 1
    assert [e["ok"] for e in log()] == [False]
    _fake_post(monkeypatch, None, OSError("Read timed out"))
    assert send(None)[0] is False
    assert [e["ok"] for e in log()] == [False, False]


def test_긴_텔레그램_알림도_사진의_답이_없으면_모른다고_적는다(monkeypatch):
    posts = _fake_post(monkeypatch, OSError("Read timed out"))
    ok, detail = SENDERS[1](b"png", "나" * 1500)
    assert ok and len(posts) == 2
    assert "사진이 도착했는지" in detail and "사진이 도착했는지" in posts[1]["data"]["text"]


def test_긴_텔레그램_알림은_사진과_글로_나눈다(monkeypatch):
    posts = _fake_post(monkeypatch, _Response())
    assert SENDERS[1](b"png", "나" * 1500)[0]
    assert posts[0]["data"]["caption"] == "" and posts[1]["data"]["text"] == "나" * 1500
    assert "reply_markup" in posts[1]["data"] and "reply_markup" not in posts[0]["data"]


def test_메신저_사진은_작게_하고_길쭉하면_여백을_붙인다(monkeypatch):
    noisy = Image.frombytes("RGB", (3840, 2160), os.urandom(3840 * 2160 * 3))
    monkeypatch.setattr(notifier, "_alert_image", lambda: noisy)
    png, _kind = notifier.capture_alert_png({"screenshot_scope": "all"})
    assert len(png) <= notifier.PHOTO_MAX_BYTES and max(Image.open(io.BytesIO(png)).size) <= notifier.PHOTO_MAX_SIDE
    strip = Image.open(io.BytesIO(notifier.messenger_png(Image.new("RGB", (1000, 30), "white"))))
    assert strip.size == (1000, 100) and strip.getpixel((0, 0)) == (0, 0, 0) and strip.getpixel((500, 50)) == (255,) * 3
    same = Image.open(io.BytesIO(notifier.messenger_png(Image.new("RGB", (800, 600), "white"))))
    assert same.size == (800, 600)


def test_가린_뒤에_줄이고_못_가리면_보내지_않는다(monkeypatch):
    order = []
    real = notifier.messenger_png
    monkeypatch.setattr(notifier, "_alert_image", lambda: Image.new("RGB", (50, 50), "white"))
    monkeypatch.setattr(notifier, "paint_hidden_areas", lambda *_a, **_k: order.append("가리기"))
    monkeypatch.setattr(notifier, "messenger_png", lambda image: order.append("줄이기") or real(image))
    assert notifier.capture_alert_png({"screenshot_scope": "all"})[0] and order == ["가리기", "줄이기"]

    def boom(*_a, **_k):
        raise OSError("창 목록 실패")
    monkeypatch.setattr(notifier, "paint_hidden_areas", boom)
    assert notifier.capture_alert_png({"screenshot_scope": "all"}) == (None, None)


# ---------------------------------------------------------------- 7. 답 이름·형식을 바꾼 뒤의 고정
def test_답_이름의_순서나_형식을_바꾸면_옛_기록으로_고정하지_않는다():
    yes = [{"kind": "boolean", "value": True, "label": "예"}] * 8
    assert judgment_history.summarize(yes, {"agent_choices": ["예", "아니오"]})["fixable"] == {"value": True, "label": "예"}
    for cond in ({"agent_choices": ["아니오", "예"]},
                 {"agent_output": {"type": "choice", "options": ["예", "아니오"], "into": "답"}}):
        found = judgment_history.summarize(yes, cond)
        assert found["fixable"] is None and found["suggestion"] is None and not found["same"]


# ---------------------------------------------------------------- 9. 다른 매크로의 수정안
def _proposal(tmp_path, workflow_id, **options):
    folder = tmp_path / "f1"
    folder.mkdir(exist_ok=True)
    (folder / "failure.json").write_text(json.dumps({"failure": {"macro_name": "정산"}}), encoding="utf-8")
    return RepairStore(str(tmp_path)).propose("f1", workflow_id=workflow_id, patch="p", reason="r",
                                              expected_fingerprint="x", **options)


def test_다른_매크로의_수정안은_받지_않는다(tmp_path):
    with pytest.raises(RepairError) as error:
        _proposal(tmp_path, "메일.ams")
    assert error.value.code == "wrong_workflow" and "정산" in error.value.message
    assert _proposal(tmp_path, "정산.ams")["failed_macro"] == ""


def test_실패한_매크로_파일이_없으면_받고_두_이름을_알린다(tmp_path):
    proposal = _proposal(tmp_path, "정산-새이름.ams", macro_exists=lambda _name: False)
    assert (proposal["failed_macro"], proposal["workflow_id"]) == ("정산", "정산-새이름.ams")


# ---------------------------------------------------------------- 10. 답 모양, 사용 한도
def test_판단_못_함이_글자로_오면_아니오가_아니라_실패다():
    for word in ("true", "false", 1, None):
        assert hj.interpret({}, {"answer": False, "cannot_decide": word})[0] == "provider_error"
    assert hj.interpret({}, {"answer": False})[:2] == ("decided", False)
    assert hj.interpret({}, {"answer": False, "cannot_decide": True})[0] == "cannot_decide"


def test_글_질문이_한도에_걸리면_판단도_쉰다():
    def limited(*_a, **_k):
        raise hj.QuotaError("claude_cli", "한도")
    judge, _sent = _judge(json_askers={"claude_cli": limited})
    with pytest.raises(hj.QuotaError):
        judge.ask_text("claude_cli", "글", {})
    assert judge.limited_until("claude_cli")
