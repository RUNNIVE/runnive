# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💬 말로 작업 만들기·고치기(backend/nl_builder.py).

지키는 것: 글만 보낸다(화면 없음) / AI 답은 Ornel 저장 검사를 통과해야 초안 / 사람이 저장·적용해야 파일이 된다 /
고치기는 초안 뒤 바뀐 작업을 덮어쓰지 않는다 / 켜 둔 실행기만 쓴다 / 앱 창 요청만 받는다.
"""
import contextlib
import json
import os
import tempfile

import pytest

import script_format
from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
from backend.headless_judge import HeadlessJudge, _Job, claude_json, codex_json
from backend.nl_builder import CREATE_SCHEMA, BuilderError, NaturalLanguageBuilder

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "fake_ai_cli.py")
GUIDE = "# 가이드 표식\n"


@contextlib.contextmanager
def _env(**values):
    old = {k: os.environ.get(k) for k in values}
    os.environ.update({k: str(v) for k, v in values.items()})
    try:
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _setup(replies, enabled=("claude_cli",)):
    """replies: 차례로 돌려줄 AI 답(dict). 받은 질문은 asked에 쌓인다(그림이 붙었는지도)."""
    root = tempfile.mkdtemp(prefix="ornel_nl_")
    store = AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets"), script_module=script_format)
    asked = []

    def fake(exe, prompt, schema, png, workdir, timeout, job, model=""):
        asked.append({"prompt": prompt, "schema": schema, "png": png, "files": os.listdir(workdir)})
        return replies.pop(0)

    settings = {p: {"enabled": p in enabled, "path": FAKE} for p in ("claude_cli", "codex_cli")}
    judge = HeadlessJudge(lambda: settings, json_askers={"claude_cli": fake, "codex_cli": fake},
                          status_runner=lambda cmd, t: (0, '{"loggedIn": true}' if "auth" in cmd else "Logged in"))
    builder = NaturalLanguageBuilder(judge, lambda: store, guide_getter=lambda: GUIDE)
    return builder, store, asked


def _create_reply(steps, **extra):
    reply = {"name": "출근 누르기", "steps_json": json.dumps(steps, ensure_ascii=False), "inputs_json": "{}",
             "notes": "'출근' 버튼 텍스트는 추정입니다", "cannot_do": False, "reason": ""}
    reply.update(extra)
    return reply


STEPS = [{"do": "open_url", "url": "https://example.com"}, {"do": "click_text", "text": "출근"}]


def test_적은_말로_초안을_받고_저장해야_파일이_된다():
    builder, store, asked = _setup([_create_reply(STEPS)])
    draft = builder.draft_create("claude_cli", "포털 열고 출근 눌러줘")
    assert draft["status"] == "ok" and draft["steps"] == 2 and "추정" in draft["notes"]
    assert 'click_text' in draft["script"] or "출근" in draft["script"]
    assert asked[0]["png"] is None and asked[0]["files"] == []          # 그림 없이 빈 폴더에서
    assert "포털 열고 출근 눌러줘" in asked[0]["prompt"] and asked[0]["schema"] == CREATE_SCHEMA
    assert "click_text" in asked[0]["prompt"]                            # AI 앱과 같은 단계 설명을 준다
    assert not os.path.isdir(store.saves_dir) or not [
        f for f in os.listdir(store.saves_dir) if f.endswith(".ams")]          # 초안만으로는 파일이 없다
    saved = builder.save_create(draft["draft_id"], "아침 출근")
    assert saved["id"].startswith("아침 출근")
    assert "출근" in store.get_source(saved["id"])["script"]
    with pytest.raises(BuilderError) as err:                             # 초안은 한 번만 쓴다
        builder.save_create(draft["draft_id"])
    assert err.value.code == "no_draft"


def test_검사에_걸리면_오류를_돌려주고_한_번_더_묻는다():
    bad = _create_reply([{"do": "날아가기"}])
    builder, _store, asked = _setup([bad, _create_reply(STEPS)])
    draft = builder.draft_create("claude_cli", "출근")
    assert draft["status"] == "ok" and len(asked) == 2
    assert "failed RUNNIVE's check" in asked[1]["prompt"]

    builder2, _s, _a = _setup([bad, bad])
    with pytest.raises(BuilderError) as err:
        builder2.draft_create("claude_cli", "출근")
    assert err.value.code == "draft_invalid"


def test_못_한다는_답과_꺼진_실행기와_빈_말은_초안이_없다():
    builder, _store, asked = _setup([_create_reply(STEPS, cannot_do=True, reason="화면을 봐야 합니다")])
    with pytest.raises(BuilderError) as err:
        builder.draft_create("claude_cli", "출근")
    assert err.value.code == "cannot_do" and "화면을 봐야" in err.value.message
    with pytest.raises(BuilderError) as err:
        builder.draft_create("codex_cli", "출근")                          # 설정에서 안 켰다
    assert err.value.code == "provider_error"
    with pytest.raises(BuilderError) as err:
        builder.draft_create("claude_cli", "   ")
    assert err.value.code == "empty_request"
    # claude_cli(켬) · codex_cli(안 켬) · local_ai(PC 안 AI, 안 켬)
    assert [p["available"] for p in builder.providers()] == [True, False, False]


def test_말로_고치면_바뀐_줄만_보여_주고_적용하면_버전이_남는다():
    builder, store, asked = _setup([])
    saved = store.save_simple("알림 작업", [{"do": "key", "key": "a"}])
    source = store.get_source(saved["id"])
    new_script = source["script"].replace(" a\n", " b\n")
    assert new_script != source["script"]
    builder.judge.json_askers["claude_cli"] = lambda *a, **k: (asked.append(a[1]), {
        "script": new_script, "summary": "a를 b로", "notes": "", "cannot_do": False, "reason": ""})[1]
    draft = builder.draft_edit("claude_cli", saved["id"], "a 말고 b 눌러줘")
    assert draft["summary"] == "a를 b로" and "+" in draft["diff"] and "-" in draft["diff"]
    assert GUIDE.strip() in asked[0] and source["script"].strip() in asked[0]   # 가이드와 지금 글을 함께
    builder.apply_edit(draft["draft_id"])
    assert " b\n" in store.get_source(saved["id"])["script"]
    assert store.get_source(saved["id"])["fingerprint"] != source["fingerprint"]


def test_초안_뒤에_작업이_바뀌었으면_덮어쓰지_않는다():
    builder, store, _asked = _setup([])
    saved = store.save_simple("알림 작업", [{"do": "key", "key": "a"}])
    script = store.get_source(saved["id"])["script"]
    builder.judge.json_askers["claude_cli"] = lambda *a, **k: {
        "script": script.replace(" a\n", " d\n"), "summary": "d로", "notes": "",
        "cannot_do": False, "reason": ""}
    draft = builder.draft_edit("claude_cli", saved["id"], "주석 달아줘")
    store.save_simple("알림 작업", [{"do": "key", "key": "c"}], overwrite=True,
                      expected_fingerprint=store.get_source(saved["id"])["fingerprint"])
    with pytest.raises(WorkflowStoreError):
        builder.apply_edit(draft["draft_id"])
    assert " c\n" in store.get_source(saved["id"])["script"]                # 사람이 고친 것이 그대로


def test_진짜_CLI_모양으로도_그림_없이_묻는다():
    reply = {"name": "x", "steps_json": "[]", "inputs_json": "{}", "notes": "", "cannot_do": False, "reason": ""}
    with tempfile.TemporaryDirectory() as work, _env(FAKE_AI_MODE="ok", FAKE_AI_TEXT_ONLY="1",
                                                       FAKE_AI_REPLY=json.dumps(reply)):
        assert claude_json(FAKE, "질문", CREATE_SCHEMA, None, work, 30, _Job()) == reply
        assert codex_json(FAKE, "질문", CREATE_SCHEMA, None, work, 30, _Job()) == reply


def test_말로_만들기_경로는_앱_창_요청만_받는다():
    import backend.server as srv

    class NoOrigin:
        headers = {}
    draft = srv.NlDraftRequest(provider="claude_cli", request="x")
    act = srv.NlDraftActionRequest(draft_id="x")
    for res in (srv.local_nl_builder_status(NoOrigin()), srv.local_nl_builder_draft(draft, NoOrigin()),
                srv.local_nl_builder_save(act, NoOrigin()), srv.local_nl_builder_apply(act, NoOrigin()),
                srv.local_nl_builder_discard(act, NoOrigin())):
        assert getattr(res, "status_code", 200) == 403
