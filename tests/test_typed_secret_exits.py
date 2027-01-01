# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화로 친 비밀 값이 매크로를 밖으로 내보내는 모든 출구에서 가려지는지 (2026-12-25).

녹화를 나누고, 자르고, 사이에 기다리기를 넣고, 다음 사이클로 옮긴 뒤에도 다섯 출구(.ornel 꾸러미, 진단 파일,
AI가 읽는 원문, AI 리허설 기록, 고침 미리보기의 바뀐 점)에 글자가 남지 않아야 한다. 값은 가짜다.
"""
import ast
import io
import json
import os
import re
import time
import zipfile

import pytest

import macro_core
import script_format
from backend import diagnostics, workflow_bundle
from backend.agent_runtime import AgentRuntime
from backend.agent_workflows import AgentWorkflowStore
from backend.credentials import CredentialStore, dpapi_available, mask_typed_secrets
from macro_core import MacroEngine

PASSWORD = "fk9zqw7p"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAIT = [{"type": "trigger", "cond_index": 0}, {"type": "trigger_end"}]


def _engine(how):
    """앞뒤에 평범한 글자 x·y가 있고, 빠르게 겹쳐 치다가 가운데에서 칸을 한 번 다시 누른 녹화."""
    inputs = [("key_tap", "x")]
    for half in (PASSWORD[:4], PASSWORD[4:]):
        inputs.append(("key_down", half[0]))
        for before, char in zip(half, half[1:]):
            inputs += [("key_down", char), ("key_up", before)]
        inputs += [("key_up", half[-1]), ("left", "")]
    inputs.append(("key_tap", "y"))
    n, at = len(inputs), 1 + 8
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.actions = {"r": {"id": "r", "name": "화면 녹화", "type": "record", "coord_space": "absolute",
                            "coords": [[5, 5]] * n, "buttons": [b for b, _k in inputs], "keys": [k for _b, k in inputs],
                            "intervals": [0.01] * n, "interval_units": ["s"] * n, "durations": [50.0] * n,
                            "paths": [None] * n}}
    engine.action_order = ["r"]
    engine.conditions = [{"name": "표시됨", "cond_type": "image", "images": []}]
    engine.cycles = [{"name": name, "actions": [], "loop_mode": "once"} for name in ("앞", "뒤")]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}, {"type": "cycle", "cycle_index": 1}]
    steps = engine.cycles[0]["actions"]
    steps.append(engine._make_cycle_step("r"))
    if how == "동작으로 분할":
        assert engine.split_record_action(0, 0)
    elif how != "그대로":
        assert engine.split_record_action_at(0, 0, at)[0]
        if how == "자르고 조건 대기 추가":
            steps[1:1] = [dict(step) for step in WAIT]
        elif how == "자르고 다음 사이클로":
            engine.cycles[1]["actions"].append(steps.pop())
        elif how == "자르고 분할하고 다음 사이클로":
            engine.cycles[1]["actions"].append(steps.pop())
            assert engine.split_record_action(1, 0) and engine.split_record_action(0, 0)
    return engine


def _typed(data):
    """사이클 차례로 읽히는 글자 (누름, 뗌)."""
    down, up = "", ""
    for cycle in data["cycles"]:
        for step in cycle["actions"]:
            action = data["actions"].get(step.get("action_id")) or {}
            if action.get("type") == "key_down":
                down += action["key"] * int(step.get("loop_count") or 1)
                continue
            for button, key in zip(action.get("buttons") or [], action.get("keys") or []):
                if len(key) == 1:
                    down, up = (down, up + key) if button == "key_up" else (down + key, up)
    return down, up


HOW = ["그대로", "동작으로 분할", "자르기", "자르고 조건 대기 추가", "자르고 다음 사이클로", "자르고 분할하고 다음 사이클로"]


@pytest.mark.skipif(not dpapi_available(), reason="Windows 암호화가 필요하다")
@pytest.mark.parametrize("how", HOW)
def test_다섯_출구에_녹화로_친_비밀_값이_남지_않는다(how, tmp_path, monkeypatch):
    monkeypatch.setattr(macro_core, "DRY_RUN_STEP_DELAY", 0.0)
    vault = CredentialStore(str(tmp_path / "credentials.json"))
    vault.set("가짜", PASSWORD)
    engine = _engine(how)
    state = engine.macro_data_dict()
    hidden = ("x" + "●" * 8 + "y", "●" * 8)
    assert _typed(state) == ("x" + PASSWORD + "y", PASSWORD), "시험 녹화가 잘못됐다"

    # 1) .ornel 꾸러미  2) 진단 파일
    blob, _info = workflow_bundle.build(vault.mask_typed(state)[0], name="x", scrub=vault.scrub)
    assert _typed(script_format.parse_script(workflow_bundle.read(blob)["script"])) == hidden
    packed = diagnostics.build_diagnostic_bundle(engine, [], str(tmp_path), include_macro=True, scrub=vault.scrub)
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        assert _typed(json.loads(archive.read("current_macro.json"))) == hidden

    # 3) AI가 읽는 원문
    saves, assets = tmp_path / "saves", str(tmp_path / "assets")
    saves.mkdir()
    store = AgentWorkflowStore(str(saves), assets, catalog_path=str(tmp_path / "catalog.json"))
    store.source_masker, store.source_scrub = vault.mask_typed, vault.scrub
    engine.save_to_file(str(saves / "m.json"))
    source = store.get_source("m.json")
    assert _typed(script_format.parse_script(source["script"], assets_dir=assets)) == hidden

    # 4) AI 리허설 기록: 글자 키가 한 줄에 하나씩 나오던 곳
    class Desktop:
        is_running = is_recording = False
    runtime = AgentRuntime(str(saves), assets, engine_factory=MacroEngine)
    runtime.scrub = vault.scrub
    run_id = runtime.start_run("m.json", Desktop(), mode="rehearsal")["run_id"]
    for _ in range(100):
        run = runtime.get_run(run_id, log_limit=200)
        if run["status"] == "attention_required":
            runtime.submit_decision(run_id, run["checkpoint"]["checkpoint_id"], False)
        elif run["status"] != "running":
            break
        time.sleep(0.05)
    lines = [entry["message"] for entry in run["logs"]]
    assert lines and not re.findall(r"키보드 입력: \S(?!\S)", "\n".join(lines)), lines
    assert how not in ("동작으로 분할", "자르고 분할하고 다음 사이클로") or any("(텍스트 - 가림)" in line for line in lines)

    # 5) 고침 미리보기의 바뀐 점: 읽은 원문을 그대로 돌려보내도 옛 글자를 알려 주지 않는다
    preview = store.preview_patch("m.json", source["script"])
    assert not re.search(rf"'[{PASSWORD}]'", json.dumps(preview, ensure_ascii=False)), preview["summary"]
    assert any("●로 가렸습니다" in line for line in preview["warnings"])


@pytest.mark.parametrize("ext", ["json", "ams"])
def test_키_하나만_고친_미리보기도_나머지_글자를_알려_주지_않는다(ext, tmp_path):
    """한 글자가 바뀌면 뒤쪽은 비밀 값과 달라져 안 가려진다 - 안 고친 키가 "'●' → 'k'"로 나왔다."""
    engine = MacroEngine()
    engine.actions = {f"k{i}": {"id": f"k{i}", "name": f"키 {i}", "type": "key_down", "key": c, "modifiers": []}
                      for i, c in enumerate(PASSWORD)}
    engine.action_order = list(engine.actions)
    engine.cycles = [{"name": "c", "actions": [engine._make_cycle_step(aid) for aid in engine.actions]}]
    store = AgentWorkflowStore(str(tmp_path), str(tmp_path / "assets"), catalog_path=str(tmp_path / "catalog.json"))
    engine.save_to_file(str(tmp_path / "m.json"))
    if ext == "ams":
        store.create("m.ams", script_format.generate_script(engine.macro_data_dict(), assets_dir=str(tmp_path / "assets")))
    store.source_masker = lambda data: mask_typed_secrets(data, [PASSWORD])
    source = store.get_source(f"m.{ext}")["script"]
    assert source.count("●") == 8
    for patch, changed in ((source, []), ('version 2\n\ncycle "새":\n    key "키 0" z\n', ["키 0"])):
        preview = store.preview_patch(f"m.{ext}", patch)
        assert preview["valid"]
        told = [(item["이름"], item["무엇"]) for item in preview["summary"]["바뀜"]["액션"]]
        assert not any(f"'{char}'" in what for _name, what in told for char in PASSWORD if char != "z"), told
        assert [name for name, _what in told if "z" in _what] == changed


def test_허락을_기다리는_저장의_바뀐_점은_AI에게_주지_않는다(monkeypatch):
    from backend import server
    from backend.agent_write_approvals import AgentWriteApprovalStore

    approvals = AgentWriteApprovalStore()
    monkeypatch.setattr(server, "agent_write_approvals", approvals)
    change = {"바뀜": {"액션": [{"이름": "화면 녹화 키", "무엇": "키 'f' → '●'"}]}}
    entry = approvals.request(kind="patch", workflow="m.ams", connection="local",
                              summary={"kind": "patch", "diff": change}, perform=dict)
    told = server.agent_get_workflow_write(entry["request_id"])
    assert told["status"] == "pending" and "'f'" not in json.dumps(told, ensure_ascii=False)
    assert approvals.pending()["summary"]["diff"] == change, "사용자가 보는 승인 창에는 그대로 있어야 한다"


def test_단축키와_조작_키는_리허설_기록에_그대로_보인다():
    from backend.agent_runtime import _TYPED_KEY_LINE

    show = lambda text: _TYPED_KEY_LINE.sub(r"\1(텍스트 - 가림)", text)
    for line in ("⌨️ 키보드 입력: ctrl+c — 복사", "⌨️ 키보드 입력: enter — 확인 ×3", "⌨️ 키보드 입력: ctrl+shift+s"):
        assert show(line) == line
    assert show("⌨️ 키보드 입력: 7 — 화면 녹화 키 7") == "⌨️ 키보드 입력: (텍스트 - 가림) — 화면 녹화 키 7"
    assert show("⌨️ 키보드 입력: shift+h") == "⌨️ 키보드 입력: shift+(텍스트 - 가림)"
