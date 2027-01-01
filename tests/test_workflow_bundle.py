# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📦 작업 꾸러미 - 매크로 하나를 .ornel 파일 하나로 주고받는다.

지키는 것:
  - 내보내기에 자격증명 값·알림 설정이 들어가지 않는다(값이 글에 적혀 있으면 가린다). 그림은 함께 간다.
  - 가져오기는 zip 안의 정해진 이름만 받고(폴더 넘어가기 거절), 지문이 다르면 거절한다.
  - 작업 글이 그림 폴더 밖 파일을 가리키면 읽지 않는다.
  - 저장 전에 안전 요약(명령·파일 지우기·화면을 밖으로 보내는 AI 판단·없는 자격증명)을 보여 준다.
  - 가져오기는 실행하지 않고 저장만, 같은 이름은 덮어쓰지 않는다.
"""
import base64
import io
import json
import os
import tempfile
import zipfile

import pytest

import script_format
from backend import workflow_bundle as wb

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABh6FO1AAAAABJRU5ErkJggg==")

SCRIPT = '''version 2
condition "버튼" image threshold=0.8 images ["버튼.png"]
condition "팝업" agent "팝업이 표시됐나?" ask=codex_cli,human
cycle "일":
    launch "열기" "notepad.exe"
    command "정리" "del /q C:\\\\temp\\\\*.log" timeout=10s
    paste "인사" text "안녕 ${비밀:회사 메일}"
sequence repeat 1:
    run cycle "일"
'''


def _data():
    folder = tempfile.mkdtemp()
    with open(os.path.join(folder, "버튼.png"), "wb") as handle:
        handle.write(PNG)
    return script_format.parse_script(SCRIPT, assets_dir=folder)


def _zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, blob in files.items():
            zf.writestr(name, blob)
    return buffer.getvalue()


def test_내보낸_꾸러미를_다시_읽으면_같은_작업이고_그림도_간다():
    data = _data()
    blob, info = wb.build(data, name="정리 작업")
    bundle = wb.read(blob)
    assert bundle["name"] == "정리 작업" and len(bundle["assets"]) == 1 and info["assets"] == 1
    again = wb.parse(bundle)
    assert [c["name"] for c in again["conditions"]] == ["버튼", "팝업"]
    assert again["conditions"][0]["images"] == data["conditions"][0]["images"]
    assert "${비밀:회사 메일}" in bundle["script"]                   # 참조만 - 값은 없다


def test_자격증명_값이_글에_있으면_가린다():
    data = _data()
    from backend.credentials import _scrub_value
    secret = "my-real-password-123"
    data["actions"][next(iter(data["actions"]))]["path"] = secret      # 실수로 값을 적었다
    blob, info = wb.build(data, name="x", scrub=lambda value: _scrub_value(value, [secret]))
    assert info["masked"] and secret not in wb.read(blob)["script"]


@pytest.mark.parametrize("files, code", [
    ({"bundle.json": "{}", "workflow.ams": "version 2\n", "../밖.txt": "x"}, "bundle_unexpected_file"),
    ({"bundle.json": "{}", "workflow.ams": "version 2\n", "assets/../../밖.png": "x"}, "bundle_unexpected_file"),
    ({"bundle.json": "{}", "workflow.ams": "version 2\n", "다른.exe": "x"}, "bundle_unexpected_file"),
    ({"workflow.ams": "version 2\n"}, "not_a_bundle"),
    ({"bundle.json": json.dumps({"format": "ornel-bundle", "version": 99}), "workflow.ams": "version 2\n"}, "bundle_too_new"),
])
def test_정해진_이름이_아니거나_새_형식이면_거절한다(files, code):
    with pytest.raises(wb.BundleError) as err:
        wb.read(_zip(files))
    assert err.value.code == code


def test_지문이_다르면_손상으로_본다():
    blob, _info = wb.build(_data(), name="x")
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        files = {n: zf.read(n) for n in zf.namelist()}
    files["workflow.ams"] = files["workflow.ams"].replace("notepad".encode(), b"calc.exe")
    with pytest.raises(wb.BundleError) as err:
        wb.read(_zip(files))
    assert err.value.code == "bundle_damaged"
    with pytest.raises(wb.BundleError):
        wb.read(b"not a zip")


def test_작업_글이_그림_폴더_밖을_가리키면_읽지_않는다(tmp_path):
    outside = tmp_path / "비밀.png"
    outside.write_bytes(PNG)
    script = f'version 2\ncondition "c" image threshold=0.8 images ["../{outside.name}"]\n'
    assets = tmp_path / "assets"
    assets.mkdir()
    with pytest.raises(script_format.ScriptParseError, match="이미지 폴더 안"):
        script_format.parse_script(script, assets_dir=str(assets))
    manifest_files = {"workflow.ams": script.encode()}
    manifest = {"format": "ornel-bundle", "version": 1, "name": "x",
                "sha256": {k: wb._sha(v) for k, v in manifest_files.items()}}
    bundle = wb.read(_zip({"bundle.json": json.dumps(manifest), **manifest_files}))
    with pytest.raises(wb.BundleError):
        wb.parse(bundle)


def test_안전_요약은_명령_AI_판단_없는_자격증명을_보여_준다():
    summary = wb.safety_summary(_data(), known_credentials=["다른 것"])
    assert any("del /q" in c for c in summary["commands"])
    assert summary["launch_paths"] == ["notepad.exe"] and summary["has_keyboard"]
    (judge,) = summary["ai_judgments"]
    assert judge["screen_leaves_pc"] and judge["executors"][0] == "Codex(창 없이)"
    assert summary["missing_credentials"] == ["회사 메일"]


@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.server as srv
    from macro_core import MacroEngine
    monkeypatch.setattr(srv, "SAVES_DIR", str(tmp_path / "saves"))
    monkeypatch.setattr(srv, "SCRIPT_ASSETS_DIR", str(tmp_path / "assets"))
    os.makedirs(srv.SAVES_DIR)
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(srv, "known_secret_names", lambda: [])
    monkeypatch.setattr(srv, "_BUNDLE_PENDING", {})
    eng = MacroEngine()
    monkeypatch.setattr(srv, "engine", eng)
    return srv


def test_가져오기는_살펴보고_저장만_하며_덮어쓰지_않는다(server):
    srv = server
    blob, _info = wb.build(_data(), name="정리 작업")
    seen = srv.bundle_inspect(srv.BundleInspectRequest(data_b64=base64.b64encode(blob).decode()), None)
    assert seen["status"] == "ok" and not seen["exists"] and seen["summary"]["missing_credentials"] == ["회사 메일"]
    assert os.listdir(srv.SAVES_DIR) == []                          # 살펴보기만으로는 아무것도 저장하지 않는다
    done = srv.bundle_import(srv.BundleImportRequest(token=seen["token"], name="정리 작업"), None)
    assert done == {"status": "imported", "filename": "정리 작업.ams"}
    assert not srv.engine.is_running
    with open(os.path.join(srv.SAVES_DIR, "정리 작업.ams"), encoding="utf-8") as handle:
        assert script_format.parse_script(handle.read(), assets_dir=srv.SCRIPT_ASSETS_DIR)["conditions"][0]["images"]
    again = srv.bundle_inspect(srv.BundleInspectRequest(data_b64=base64.b64encode(blob).decode()), None)
    assert again["exists"]
    clash = srv.bundle_import(srv.BundleImportRequest(token=again["token"], name="정리 작업"), None)
    assert clash["code"] == "exists"
    assert srv.bundle_import(srv.BundleImportRequest(token="없음", name="y"), None)["code"] == "bundle_expired"
    bad = srv.bundle_inspect(srv.BundleInspectRequest(data_b64="!!!"), None)
    assert bad["status"] == "error"


def test_내보내기_경로는_파일을_돌려주고_이름을_붙인다(server, monkeypatch):
    srv = server
    folder = tempfile.mkdtemp()
    with open(os.path.join(folder, "정리.ams"), "w", encoding="utf-8") as handle:
        handle.write(SCRIPT)
    with open(os.path.join(srv.SCRIPT_ASSETS_DIR if os.path.isdir(srv.SCRIPT_ASSETS_DIR) else folder, "버튼.png"), "wb") as handle:
        handle.write(PNG)
    data = _data()
    srv.engine.load_from_dict(data) if hasattr(srv.engine, "load_from_dict") else None
    srv.engine.macro_name = "정리"
    monkeypatch.setattr(srv, "_engine_state_for_script", lambda: data)
    response = srv.bundle_export(None)
    assert "filename*=UTF-8''" in response.headers["content-disposition"]
    assert wb.read(response.body)["name"] == "정리"
