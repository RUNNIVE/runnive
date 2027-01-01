# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🆕 실행 중 동작: 모든 매크로 기본값(학교 규칙)과 이 매크로만(반 규칙). 2026-12-17 사용자 결정.

지키는 것:
1. 매크로 파일에는 run_overrides(이 매크로만 다르게 한 칸)가 적히고, 나머지 칸은 모든 매크로 기본값을 따른다.
   기본값을 바꾸면 따르는 매크로는 열 때 새 값을 쓰고, 이 매크로만인 칸은 그대로다.
2. run_overrides가 없는 옛 파일은 처음 값과 다른 칸만 이 매크로만으로 본다 - 지금 동작이 그대로다.
3. 모든 매크로에 적용은 앱 창에서만(AI는 403, 일반 설정 요청으로도 못 바꿈). 매크로 파일은 하나도 고치지 않는다.
4. 기본값을 바꿔도 열린 매크로가 '저장 안 됨'이 되지 않는다. ▶ 시작 창이 그대로인 칸을 보내도 이 매크로만이 되지 않는다.
5. 글 형식(.ams)을 다녀와도 '따름'이 이 매크로만으로 바뀌지 않는다. 글에서 값을 고친 칸은 이 매크로만이 된다.
6. 백업을 되살리면 기본값은 처음 값으로 돌아간다.

실제 저장 폴더는 쓰지 않는다(시험 폴더로 APP_SETTINGS_PATH·SAVES_DIR을 돌린다). 엔진 기본값은 시험마다 처음 값으로 되돌린다.
"""
import copy
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402

import macro_core  # noqa: E402
import script_format  # noqa: E402


class _FakeRequest:
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin is not None else {}


APP = _FakeRequest(origin="http://127.0.0.1:8000")


def _engine():
    engine = macro_core.MacroEngine()
    engine.update_status = lambda _m: None
    return engine


@pytest.fixture(autouse=True)
def _factory_defaults():
    macro_core.set_run_defaults({})
    yield
    macro_core.set_run_defaults({})


@pytest.fixture
def srv(tmp_path):
    os.environ.setdefault("ORNEL_DATA_DIR", str(tmp_path))
    import backend.server as server
    saved = (server.APP_SETTINGS_PATH, server.SAVES_DIR, getattr(server, "engine", None))
    saves = tmp_path / "saves"
    saves.mkdir()
    server.APP_SETTINGS_PATH = str(tmp_path / "app_settings.json")
    server.SAVES_DIR = str(saves)
    server.engine = _engine()
    server.undo_history.clear()
    server._undo_loose_pending = None
    try:
        yield server
    finally:
        server.APP_SETTINGS_PATH, server.SAVES_DIR, server.engine = saved


def _post(server, request=APP, **body):
    return server.set_run_behavior(server.RunBehaviorRequest(**body), request)


def _write(folder, name, data):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    return os.path.join(folder, name)


def _macro(**extra):
    data = _engine().macro_data_dict()
    for key in macro_core.RUN_BEHAVIOR_KEYS:
        data.pop(key, None)
    data.pop("run_overrides", None)
    data.update(extra)
    return data


def test_새_매크로는_모든_칸이_기본값을_따른다():
    macro_core.set_run_defaults({"stop_on_user_input": True})
    engine = _engine()
    assert engine.stop_on_user_input is True and engine.current_run_overrides() == {}
    assert engine.macro_data_dict()["run_overrides"] == {}


def test_기본값을_바꾸면_따르는_파일은_새_값_이_매크로만은_그대로(tmp_path):
    follow = _write(tmp_path, "따름.json", _macro(run_overrides={}))
    own = _write(tmp_path, "이것만.json", _macro(run_overrides={"stop_on_user_input": False}))
    macro_core.set_run_defaults({"stop_on_user_input": True})
    a, b = _engine(), _engine()
    assert a.load_from_file(follow) and b.load_from_file(own)
    assert a.stop_on_user_input is True, "기본값을 따르는 매크로가 새 기본값을 사용하지 않습니다"
    assert b.stop_on_user_input is False, "이 매크로만 끈 칸이 기본값에 덮였습니다"


def test_옛_파일은_처음_값과_다른_칸만_이_매크로만이다(tmp_path):
    old = _write(tmp_path, "옛.json", _macro(stop_on_user_input=True, use_antiban=True, hide_overlay=False))
    engine = _engine()
    assert engine.load_from_file(old)
    assert engine.current_run_overrides() == {"stop_on_user_input": True}
    macro_core.set_run_defaults({"use_antiban": False})
    engine2 = _engine()
    assert engine2.load_from_file(old)
    assert engine2.use_antiban is False, "옛 파일의 처음 값 칸이 기본값을 따르지 않습니다"


def test_이_매크로만으로_바꾸면_파일에_적힌다(srv, tmp_path):
    assert _post(srv, key="hide_overlay", scope="macro", value=True)["status"] == "ok"
    path = os.path.join(str(tmp_path), "m.json")
    srv.engine.save_to_file(path)
    with open(path, encoding="utf-8") as handle:
        assert json.load(handle)["run_overrides"] == {"hide_overlay": True}
    assert _post(srv, key="hide_overlay", scope="follow")["status"] == "ok"
    assert srv.engine.hide_overlay is False and srv.engine.current_run_overrides() == {}


def test_모든_매크로에는_앱_창에서만_되고_파일은_안_고친다(srv):
    path = _write(srv.SAVES_DIR, "a.json", _macro(run_overrides={}))
    before = open(path, encoding="utf-8").read()
    blocked = _post(srv, _FakeRequest(origin="http://evil.example"), key="stop_on_user_input", scope="all", value=False)
    assert getattr(blocked, "status_code", None) == 403
    assert not os.path.exists(srv.APP_SETTINGS_PATH) or "macro_run_defaults" not in open(srv.APP_SETTINGS_PATH, encoding="utf-8").read() \
        or json.load(open(srv.APP_SETTINGS_PATH, encoding="utf-8")).get("macro_run_defaults") == {}
    srv.engine.set_run_override("stop_on_user_input", False)
    res = _post(srv, key="stop_on_user_input", scope="all", value=True)
    assert res["status"] == "ok" and res["defaults"]["stop_on_user_input"] is True
    with open(srv.APP_SETTINGS_PATH, encoding="utf-8") as handle:
        assert json.load(handle)["macro_run_defaults"] == {"stop_on_user_input": True}
    assert srv.engine.stop_on_user_input is True and "stop_on_user_input" not in srv.engine.current_run_overrides()
    assert open(path, encoding="utf-8").read() == before, "모든 매크로에 적용이 매크로 파일을 수정했습니다"
    assert "macro_run_defaults" in srv._DESKTOP_ONLY_APP_SETTINGS
    assert "macro_run_defaults" not in srv.AppSettingsRequest.model_fields


def test_따르는_매크로_수를_센다(srv):
    _write(srv.SAVES_DIR, "옛_따름.json", _macro(stop_on_user_input=False))
    _write(srv.SAVES_DIR, "옛_이것만.json", _macro(stop_on_user_input=True))
    _write(srv.SAVES_DIR, "새_따름.json", _macro(run_overrides={}))
    _write(srv.SAVES_DIR, "새_이것만.json", _macro(run_overrides={"stop_on_user_input": False}))
    with open(os.path.join(srv.SAVES_DIR, "깨짐.json"), "w", encoding="utf-8") as handle:
        handle.write("{")
    assert srv.get_run_behavior(key="stop_on_user_input")["following"] == 2


def test_기본값을_바꿔도_저장_안_됨이_되지_않는다(srv):
    srv.engine.mark_saved()
    assert _post(srv, key="use_antiban", scope="all", value=False)["status"] == "ok"
    assert srv.engine.use_antiban is False
    assert srv.engine.is_dirty() is False


def test_시작_창이_그대로인_칸을_보내도_이_매크로만이_되지_않는다(srv):
    state = {key: getattr(srv.engine, key) for key in macro_core.RUN_BEHAVIOR_KEYS}
    srv.update_global_settings(srv.GlobalSettingsRequest(**{**state, "hide_overlay": True}))
    assert srv.engine.current_run_overrides() == {"hide_overlay": True}


def test_되돌리기는_그때의_이_매크로만과_지금_기본값을_쓴다(srv):
    snapshot = srv._capture_snapshot()
    assert snapshot["run_overrides"] == {}
    _post(srv, key="yield_to_others", scope="macro", value=True)
    macro_core.set_run_defaults({"hide_overlay": True})
    srv._restore_snapshot(snapshot)
    assert srv.engine.yield_to_others is False and srv.engine.hide_overlay is True


def test_글_형식을_다녀와도_따름은_따름이다():
    macro_core.set_run_defaults({"stop_on_user_input": True})
    engine = _engine()
    engine.set_run_override("hide_overlay", True)
    assets = tempfile.mkdtemp(prefix="ornel_run_def_rt_")
    text = script_format.generate_script(copy.deepcopy(engine.macro_data_dict()), assets_dir=assets)
    back = script_format.parse_script(text, assets_dir=assets)
    assert back["run_overrides"] == {"hide_overlay": True}
    assert "stop_on_user_input" not in text, "기본값을 따르는 칸을 글에 적었습니다"
    edited = text.replace("settings hide_overlay=on", "settings hide_overlay=on stop_on_user_input=off")
    assert edited != text
    assert script_format.parse_script(edited, assets_dir=assets)["run_overrides"] == {
        "hide_overlay": True, "stop_on_user_input": False}
    # 옛 v1 글(state 줄)도 따름을 지킨다
    v1 = script_format.generate_script(copy.deepcopy(engine.macro_data_dict()), assets_dir=assets, version=1)
    assert script_format.parse_script(v1, assets_dir=assets)["run_overrides"] == {"hide_overlay": True}


def test_앱_안_글_적용은_바꾸지_않은_칸을_계속_따르게_둔다():
    macro_core.set_run_defaults({"stop_on_user_input": True})
    engine = _engine()
    data = {key: getattr(engine, key) for key in macro_core.RUN_BEHAVIOR_KEYS}
    assert engine.run_overrides_after_edit(data) == {}
    assert engine.run_overrides_after_edit({**data, "use_antiban": False}) == {"use_antiban": False}


def test_백업을_되살리면_기본값은_처음_값으로():
    from backend import data_backup
    assert data_backup.DESKTOP_ONLY_DEFAULTS["macro_run_defaults"] == {}


def test_파일로_저장한_직후는_깨끗하고_기본값을_바꿔도_그대로다(tmp_path):
    """저장(save_to_file)과 '저장 안 됨' 판단이 지문을 다르게 세면, 저장하자마자 '저장 안 됨'이 뜬다(2026-12-17 전체 시험이 잡음)."""
    engine = _engine()
    engine.set_run_override("hide_overlay", True)
    engine.save_to_file(str(tmp_path / "m.json"))
    assert engine.is_dirty() is False
    macro_core.set_run_defaults({"use_antiban": False})
    engine.follow_run_defaults()
    assert engine.is_dirty() is False
