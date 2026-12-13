# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""새 PC에서 처음 안내를 닫은 뒤 💼 백업을 되살려도 설정이 돌아온다(2026-11-07 실제 앱 세 개로 재현).

새 PC에서 맨 먼저 하는 일(처음 안내 '다시 보지 않기', 예제 열기)만 해도 앱 설정·최근 목록 파일이 먼저 생긴다.
복원은 '이미 있는 파일은 덮어쓰지 않는다'라서, 예전엔 변수 탭·예약·스크립트 모드·F9·녹화 카운트다운이 **하나도
안 돌아왔고** 화면엔 "이미 있던 파일 1개는 그대로 두었습니다(예: saves/app_settings.json)"만 떴다.
"""
import json
import os
import tempfile

from backend import data_backup
import backend.server as server


def _put(root, rel, data):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)


def _read(root, rel):
    with open(os.path.join(root, *rel.split("/")), encoding="utf-8") as handle:
        return json.load(handle)


DEFAULTS = server._APP_SETTINGS_DEFAULT


def _restore(old_settings, new_settings, old_recent=None, new_recent=None):
    with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new, \
            tempfile.TemporaryDirectory() as out:
        _put(old, "saves/app_settings.json", old_settings)
        _put(new, "saves/app_settings.json", new_settings)
        if old_recent is not None:
            _put(old, "saves/recent_files.json", old_recent)
        if new_recent is not None:
            _put(new, "saves/recent_files.json", new_recent)
        _put(old, "saves/작업.json", {"x": 1})
        built = data_backup.build(old, os.path.join(out, "b.zip"))
        result = data_backup.restore(built["path"], new, app_defaults=DEFAULTS)
        recent = _read(new, "saves/recent_files.json") if (old_recent or new_recent) is not None else None
        return result, _read(new, "saves/app_settings.json"), recent


def test_처음_안내만_닫은_새_PC에_옛_설정이_돌아온다():
    old = dict(DEFAULTS, enable_variables=True, enable_schedule=True, show_script_mode=True, f9_starts=False,
               record_countdown_sec=5)
    new = dict(DEFAULTS, hide_first_run_guide=True)
    result, settings, _ = _restore(old, new)
    assert settings["enable_variables"] is True and settings["enable_schedule"] is True
    assert settings["show_script_mode"] is True and settings["f9_starts"] is False
    assert settings["record_countdown_sec"] == 5
    assert settings["hide_first_run_guide"] is True                  # 새 PC에서 바꾼 칸은 그대로
    assert result["merged"] == ["saves/app_settings.json"] and result["kept_existing"] == 0


def test_새_PC에서_바꾼_칸은_백업이_덮지_않는다():
    old = dict(DEFAULTS, record_countdown_sec=5, enable_variables=True)
    new = dict(DEFAULTS, record_countdown_sec=0)                     # 새 PC에서 일부러 0초로
    _result, settings, _ = _restore(old, new)
    assert settings["record_countdown_sec"] == 0
    assert settings["enable_variables"] is True


def test_앱_창에서만_바꾸는_칸은_합치기로도_켜지지_않는다():
    old = dict(DEFAULTS, agent_write_mode="auto", macro_hotkeys={"ctrl+1": "a.ams"}, agent_tool_profile="full",
               enable_variables=True)
    new = dict(DEFAULTS, hide_first_run_guide=True)
    _result, settings, _ = _restore(old, new)
    for name, default in data_backup.DESKTOP_ONLY_DEFAULTS.items():
        assert settings[name] == default, name
    assert settings["enable_variables"] is True


def test_간단_모드_숨기기_전_백업이면_간단_모드_버튼도_돌아온다():
    # #93 전 백업: ui_mode만 있고 show_simple_mode 칸이 없다. 새 PC 파일엔 show_simple_mode: False가 이미 적혀 있다.
    old = {k: v for k, v in DEFAULTS.items() if k != "show_simple_mode"}
    old["ui_mode"] = "simple"
    new = dict(DEFAULTS, hide_first_run_guide=True)
    assert new["show_simple_mode"] is False
    _result, settings, _ = _restore(old, new)
    assert settings["ui_mode"] == "simple"
    assert settings["show_simple_mode"] is True


def test_간단_모드를_숨긴_뒤의_백업은_그_값을_따른다():
    old = dict(DEFAULTS, ui_mode="simple", show_simple_mode=False)   # 새 버전에서 일부러 숨긴 사람
    _result, settings, _ = _restore(old, dict(DEFAULTS, hide_first_run_guide=True))
    assert settings["show_simple_mode"] is False


def test_최근_목록은_이_PC_것_뒤에_백업_것을_잇는다():
    _result, _settings, recent = _restore(dict(DEFAULTS), dict(DEFAULTS, hide_first_run_guide=True),
                                          old_recent=["정산.json", "보고.ams", "예제.ams"], new_recent=["예제.ams"])
    assert recent == ["예제.ams", "정산.json", "보고.ams"]


def test_서버의_되살리기가_기본값을_넘긴다():
    src = open(server.__file__, encoding="utf-8").read()
    assert "data_backup.restore(path, DATA_DIR, app_defaults=_APP_SETTINGS_DEFAULT)" in src
