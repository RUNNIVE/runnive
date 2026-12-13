# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📦 같은 작업의 새 판으로 바꾸기와 📍 PC마다 다른 값(4차 점검 D6).

예전엔 v2 꾸러미를 받으면 같은 이름이라 다른 이름만 물어 두 벌이 됐고, 직원이 맞춘 값은 v1에 남았다.
"""
import base64
import os

import pytest

import backend.server as server
import script_format
from backend import workflow_bundle
from macro_core import MacroEngine


@pytest.fixture
def place(tmp_path, monkeypatch):
    saves = tmp_path / "saves"
    saves.mkdir()
    monkeypatch.setattr(server, "SAVES_DIR", str(saves))
    monkeypatch.setattr(server, "SCRIPT_ASSETS_DIR", str(tmp_path / "assets"))
    monkeypatch.setattr(server, "BUNDLE_REGISTRY_PATH", str(tmp_path / "bundle_registry.json"))
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "broadcast_status", lambda msg: None)
    monkeypatch.setattr(server, "add_recent_file", lambda name: None)
    versions = []
    monkeypatch.setattr(server, "snapshot_version", lambda filename, **kw: versions.append(filename))
    server._BUNDLE_PENDING.clear()
    return saves, versions


def _bundle(company="본사", version=1, bundle_id="work-1", per_pc=("회사코드",)):
    eng = MacroEngine()
    eng.variables = {"회사코드": company, "횟수": float(version)}
    eng.variable_initial = dict(eng.variables)
    eng.per_pc_variables = list(per_pc)
    blob, _info = workflow_bundle.build(eng.macro_data_dict(), name="정산", bundle_id=bundle_id,
                                        bundle_version=version)
    return base64.b64encode(blob).decode("ascii")


def _inspect(data):
    return server.bundle_inspect(server.BundleInspectRequest(data_b64=data), None)


def test_같은_작업이면_새_판으로_바꾸고_PC_값은_지킨다(place):
    saves, versions = place
    first = _inspect(_bundle())
    assert first["same_bundle"] is None
    assert server.bundle_import(server.BundleImportRequest(token=first["token"], name="정산"), None)["status"] == "imported"
    # 이 PC에서 회사코드를 맞춰 둔다
    path = saves / "정산.ams"
    path.write_text(path.read_text(encoding="utf-8").replace('text="본사"', 'text="부산지점"'), encoding="utf-8")

    second = _inspect(_bundle(company="본사", version=2))
    assert second["same_bundle"] == {"filename": "정산.ams", "have": 1, "new": 2}
    refused = server.bundle_import(server.BundleImportRequest(token=second["token"], name="정산"), None)
    assert refused["code"] == "exists"                          # 바꾸겠다고 하지 않으면 덮지 않는다
    done = server.bundle_import(server.BundleImportRequest(token=second["token"], name="정산", replace=True), None)
    assert done["replaced"] is True and done["kept_per_pc"] == ["회사코드"] and versions == ["정산.ams"]
    assert done["version"] == 2                                  # 화면이 '2판으로 바꿨습니다'라고 말한다(예전엔 늘 '새 판')
    data = script_format.parse_script(path.read_text(encoding="utf-8"))
    assert data["variables"]["회사코드"] == "부산지점"            # 📍 이 PC 값 그대로
    assert data["variables"]["횟수"] == 2.0                        # 나머지는 새 판


def test_다른_작업이면_바꾸기를_받지_않는다(place):
    first = _inspect(_bundle(bundle_id="work-1"))
    server.bundle_import(server.BundleImportRequest(token=first["token"], name="정산"), None)
    other = _inspect(_bundle(bundle_id="work-2"))
    assert other["same_bundle"] is None
    res = server.bundle_import(server.BundleImportRequest(token=other["token"], name="정산", replace=True), None)
    assert res["code"] == "exists"


def test_내보낼_때마다_판이_오른다(place, monkeypatch, tmp_path):
    eng = MacroEngine()
    eng.macro_name = "정산"
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "_engine_state_for_script", lambda: eng.macro_data_dict())
    seen = []
    real = workflow_bundle.build
    monkeypatch.setattr(server.workflow_bundle, "build",
                        lambda state, **kw: seen.append((kw["bundle_id"], kw["bundle_version"])) or real(state, **kw))
    server.bundle_export(None)
    server.bundle_export(None)
    assert seen[0][0] == seen[1][0] and [v for _i, v in seen] == [1, 2]


def test_변수에_PC마다_표시를_켜고_끄며_저장에_남는다(monkeypatch):
    eng = MacroEngine()
    eng.variables = {"경로": "C:/a"}
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "save_snapshot", lambda: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    assert server.set_variable_per_pc(server.VariablePerPcRequest(name="경로", on=True))["per_pc_variables"] == ["경로"]
    text = script_format.generate_script(eng.macro_data_dict())
    assert 'variable "경로" text="C:/a" per_pc' in text
    assert script_format.parse_script(text)["per_pc_variables"] == ["경로"]
    server.set_variable_per_pc(server.VariablePerPcRequest(name="경로", on=False))
    assert "per_pc_variables" not in eng.macro_data_dict()          # 없으면 파일 모양·지문은 예전과 같다
