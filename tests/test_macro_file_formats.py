# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사용자에게는 .json도 .ams도 그냥 "내 매크로"여야 한다.

사용자가 만든 매크로는 `.json`, AI가 만든 매크로는 `.ams`로 저장된다. 예전에는
불러오기·저장이 확장자를 `.json`으로 강제해서:

  - AI가 만든 매크로가 **불러오기 목록에 아예 안 보였다.** 사용자가 한 번도 연 적이
    없으니 최근 목록에도 없고, 목록은 최근 것만 보여줬다. "AI한테 만들라고 했는데
    불러오기에 없다"가 된다.
  - 이름을 직접 적어 열려고 해도 `보고서.ams` -> `보고서.ams.json`이 되어 실패했다.

실제 저장 폴더는 쓰지 않는다 - 임시 폴더만 쓴다.
"""
import json
import os
import tempfile


def _server(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from macro_core import MacroEngine
    from backend.agent_workflows import AgentWorkflowStore
    # 모듈은 한 번만 import되므로 SAVES_DIR 같은 경로는 첫 시험의 폴더에 고정돼 있다.
    # 시험끼리 같은 폴더를 쓰면 앞 시험이 남긴 파일이 뒤 시험의 목록에 섞인다.
    srv.SAVES_DIR = os.path.join(tmpdir, "saves")
    os.makedirs(srv.SAVES_DIR, exist_ok=True)
    srv.RECENT_FILES_PATH = os.path.join(srv.SAVES_DIR, "recent_files.json")
    srv.SCRIPT_ASSETS_DIR = os.path.join(srv.SAVES_DIR, "script_assets")
    srv.engine = MacroEngine()
    srv.engine.update_status = lambda m: None
    srv.engine.actions = {}
    srv.engine.action_order = []
    srv.engine.cycles = [{"name": "사이클1", "actions": []}]
    srv.engine.conditions = []
    srv.engine.global_sequence = []
    srv.engine.current_cycle_idx = 0
    srv.workflow_store = AgentWorkflowStore(
        srv.SAVES_DIR, srv.SCRIPT_ASSETS_DIR,
        catalog_path=os.path.join(tmpdir, "agent_workflows.json"))
    return srv


AMS = (
    'cycle "보고서 작성":\n'
    '    click "새 문서" at (100, 200)\n'
    '\n'
    'sequence repeat 3:\n'
    '    run cycle "보고서 작성"\n'
)


def _make_agent_macro(srv, name="주간보고서"):
    result = srv.agent_create_workflow(srv.AgentWorkflowCreateRequest(name=name, script=AMS))
    if hasattr(result, "body"):
        result = json.loads(bytes(result.body).decode("utf-8"))
    assert result.get("status") == "created", result
    return result["id"]


def test_AI가_만든_매크로가_불러오기_목록에_보인다():
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_fmt1_"))
    파일 = _make_agent_macro(srv)

    목록 = srv.get_recent()["recent_files"]
    assert 파일 in 목록, f"AI가 만든 매크로가 목록에 없다: {목록}"


def test_AI가_만든_매크로를_평범한_불러오기로_연다():
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_fmt2_"))
    파일 = _make_agent_macro(srv)

    결과 = srv.load_macro(srv.SaveRequest(filename=파일))

    assert 결과.get("status") == "loaded", 결과
    assert 결과.get("filename") == "주간보고서.ams"
    assert [c["name"] for c in srv.engine.cycles] == ["보고서 작성"]
    assert [a["name"] for a in srv.engine.actions.values()] == ["새 문서"]


def test_확장자를_안_적으면_예전처럼_json으로_본다():
    """기존 사용법이 깨지면 안 된다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_fmt3_"))
    srv.save_macro(srv.SaveRequest(filename="내매크로"))
    assert os.path.isfile(os.path.join(srv.SAVES_DIR, "내매크로.json"))
    assert srv.load_macro(srv.SaveRequest(filename="내매크로"))["status"] == "loaded"


def test_ams를_열어_고치고_저장하면_ams로_되돌아간다():
    """.json으로 바꿔 저장하면 AI가 보던 매크로는 옛 내용에 멈춰 있는데
    사용자는 자기가 고친 것이 반영된 줄 안다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_fmt4_"))
    파일 = _make_agent_macro(srv)
    srv.load_macro(srv.SaveRequest(filename=파일))

    aid = srv.engine.action_order[0]
    srv.edit_action(srv.ActionEditRequest(action_id=aid, name="새 문서(수정됨)",
                                          coords=[[555, 666]]))
    결과 = srv.save_macro(srv.SaveRequest(filename=파일))

    assert 결과.get("status") == "saved", 결과
    assert 결과.get("filename") == "주간보고서.ams"
    본문 = open(os.path.join(srv.SAVES_DIR, "주간보고서.ams"), encoding="utf-8").read()
    assert "새 문서(수정됨)" in 본문, "수정한 내용이 .ams에 반영되지 않았다"
    assert not os.path.exists(os.path.join(srv.SAVES_DIR, "주간보고서.ams.json")), \
        "잘못된 이름(.ams.json)으로 저장됐다"


def test_없어진_파일은_목록에서_빠진다():
    """지워진 파일이 목록에 남아 있으면 눌렀을 때 실패한다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_fmt5_"))
    srv.save_macro(srv.SaveRequest(filename="삭제할것"))
    assert "삭제할것.json" in srv.get_recent()["recent_files"]

    os.remove(os.path.join(srv.SAVES_DIR, "삭제할것.json"))
    assert "삭제할것.json" not in srv.get_recent()["recent_files"]


def test_매크로가_아닌_저장폴더_파일은_목록에_안_섞인다():
    """app_settings.json 같은 것을 열려고 하면 실패한다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_fmt6_"))
    for name in ("app_settings.json", "recent_files.json", "_autosave.json"):
        with open(os.path.join(srv.SAVES_DIR, name), "w", encoding="utf-8") as f:
            f.write("{}")
    목록 = srv.get_recent()["recent_files"]
    assert not (set(목록) & {"app_settings.json", "recent_files.json", "_autosave.json"}), 목록


def test_최근작업이_10개를_넘어도_순서와_목록을_유지한다():
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_many_recent_"))
    for index in range(25):
        name = f"작업-{index:02d}.json"
        with open(os.path.join(srv.SAVES_DIR, name), "w", encoding="utf-8") as f:
            f.write("{}")
        srv.add_recent_file(name)

    recent = srv.get_recent_files()
    assert len(recent) == 25
    assert recent[0] == "작업-24.json"
    assert recent[-1] == "작업-00.json"
    result = srv.get_recent()
    assert result["recent_count"] == 25
    assert result["recent_files"] == recent
