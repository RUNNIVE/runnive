# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""에이전트 설명서(Agent Skills) 내보내기 - Ornel 워크플로를 Claude Code·Codex가 읽는 SKILL.md로 알린다.

지키는 것: 단계·기본값·비밀 값은 설명서에 안 들어간다 / Ornel이 만든 폴더(표식 파일)만 쓰고 지운다 /
명령줄 입력은 JSON 파일로도 넘긴다(셸마다 따옴표 처리가 달라서) / 다른 AI 앱 폴더에 쓰는 경로는 앱 창 요청만.
"""
import json
import os
import tempfile

import script_format
from backend.agent_skills import MARKER, AgentSkillManager, render, skill_name, targets
from backend.agent_workflows import AgentWorkflowStore

LAUNCH = ("C:\\Users\\me\\AppData\\Local\\Microsoft\\WindowsApps\\Ornel.exe", [])


def _env():
    root = tempfile.mkdtemp(prefix="ornel_skills_")
    home = os.path.join(root, "home")
    os.makedirs(os.path.join(home, ".claude"))
    os.makedirs(os.path.join(home, ".codex"))
    store = AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets"), script_module=script_format)
    saved = store.save_simple(
        "주간 보고 정리", [{"do": "key", "key": "a"}, {"do": "type", "text": "${담당자}"}, {"do": "type", "text": "${암호}"}],
        inputs={"담당자": {"type": "string", "required": True, "default": "기본값표식"},
                "암호": {"type": "secret", "required": True}},
        metadata={"description": "주간 보고 메일을 정리한다", "aliases": ["주간 보고 정리해줘"]})
    removed = []
    manager = AgentSkillManager(store, lambda: LAUNCH, env={"USERPROFILE": home},
                                remove=lambda path: removed.append(path))
    return manager, store, saved["id"], home, removed


def test_설명서에는_무엇을_하고_어떻게_부르는지만_들어간다():
    manager, store, wid, _home, _r = _env()
    skill = manager.preview(wid)
    text = skill["text"]
    assert text.startswith("---\nname: ornel-wf-") and skill["name"] == skill_name(wid, "주간 보고 정리")
    head = text.split("---")[1]
    assert "description:" in head and "주간 보고 메일을 정리한다" in head and "주간 보고 정리해줘" in head
    assert f'run_workflow`를 `workflow_id="{wid}"' in text
    assert 'Ornel.exe" --agent workflow-run' in text
    assert "<값>" not in text and "--inputs-file" not in text      # 필수 일반 입력이 없다(담당자는 기본값, 암호는 비밀)
    assert "비밀 입력(`암호`)은 파일·명령줄·대화에 적지 않는다" in text
    assert "`담당자` (string, 선택, 기본값 있음)" in text and "`암호` (secret, 필수)" in text   # 기본값이 있으면 선택
    for leak in ("기본값표식", "${담당자}", "${암호}", '"do"'):           # 기본값 글자·단계 본문은 들어가지 않는다
        assert leak not in text, leak


def test_이름은_두_앱_규칙에_맞게_영문_소문자와_하이픈만():
    assert skill_name("daily-report.ams", "Daily Report") == "ornel-daily-report"
    assert skill_name("로그인.ams", "로그인").startswith("ornel-wf-")
    assert skill_name("x.ams", "a").startswith("ornel-wf-")                 # 너무 짧으면 지문으로


def test_알려_두기는_표식_폴더만_쓰고_남의_설명서는_건드리지_않는다():
    manager, store, wid, home, removed = _env()
    t = targets({"USERPROFILE": home})
    assert t["claude_code"]["dir"] == os.path.join(home, ".claude", "skills")
    assert t["codex"]["dir"] == os.path.join(home, ".agents", "skills") and t["codex"]["available"]
    name = manager.preview(wid)["name"]
    foreign = os.path.join(t["codex"]["dir"], name)                      # 같은 이름의 남의 설명서
    os.makedirs(foreign)
    with open(os.path.join(foreign, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write("사용자 것")
    res = manager.install([wid], ["claude_code", "codex"])
    assert [w["target"] for w in res["written"]] == ["claude_code"]
    assert [s["target"] for s in res["skipped"]] == ["codex"]
    assert open(os.path.join(foreign, "SKILL.md"), encoding="utf-8").read() == "사용자 것"
    mine = os.path.join(t["claude_code"]["dir"], name)
    assert json.load(open(os.path.join(mine, MARKER), encoding="utf-8"))["workflow_id"] == wid
    state = manager.status()["installed"][wid]
    assert state == {"claude_code": {"name": name, "stale": False, "missing": False}}
    # 작업 설명을 바꾸면 '다시 알려 두기'가 필요하다
    store.set_metadata(wid, {"description": "바뀐 설명", "aliases": ["주간 보고 정리해줘"]})
    assert manager.status()["installed"][wid]["claude_code"]["stale"] is True
    # 지우기는 표식 폴더만(휴지통으로 보내는 함수에 넘긴다)
    out = manager.uninstall([wid], ["claude_code", "codex"])
    assert removed == [mine] and [r["target"] for r in out["removed"]] == ["claude_code"]


def test_명령줄은_입력을_JSON_파일로도_받는다(monkeypatch):
    import agent_cli
    seen = {}

    class Fake:
        def run_workflow(self, workflow, inputs, mode):
            seen.update(workflow=workflow, inputs=inputs, mode=mode)
            return {"run_id": "r1", "status": "started"}

    monkeypatch.setattr(agent_cli, "AgentClient", Fake)
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_inputs_"), "inputs.json")
    with open(path, "w", encoding="utf-8-sig") as f:                     # 메모장이 붙이는 BOM도 받는다
        json.dump({"담당자": "홍 \"따옴표\" 길동"}, f, ensure_ascii=False)
    assert agent_cli.main(["workflow-run", "주간 보고 정리.ams", "--inputs-file", path, "--no-wait"]) == 0
    assert seen == {"workflow": "주간 보고 정리.ams", "inputs": {"담당자": "홍 \"따옴표\" 길동"}, "mode": "live"}


def test_다른_AI_앱_폴더에_쓰는_경로는_앱_창_요청만_받는다():
    import backend.server as srv

    class NoOrigin:
        headers = {}
    res = srv.local_agent_skills_install(srv.AgentSkillsRequest(workflow_ids=["x"], targets=["codex"]), NoOrigin())
    assert getattr(res, "status_code", 200) == 403
