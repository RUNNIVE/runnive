# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""👋 홈 탭 "처음이신가요?" 안내의 **다시 보지 않기**가 앱을 다시 켜도 지켜지는가.

화면(pywebview)의 브라우저 저장소는 앱을 껐다 켜면 비는 경우가 있어서, 이 선택은 앱 설정
파일(app_settings.json)에 둔다. 그런데 그 길에는 조용히 끊기는 곳이 있다.

  - 서버의 요청 모양(AppSettingsRequest)에 칸이 없으면, 화면이 보낸 값을 **아무 말 없이
    버리고** "저장했습니다"라고 답한다. 사용자는 다시 보지 않기를 눌렀는데 다음에 또 뜬다.
  - 기본값 목록(_APP_SETTINGS_DEFAULT)에 없으면 저장할 때 걸러지고, 읽을 때도 버려진다.

그래서 한 칸만 시험하지 않고 **화면이 보내는 모든 설정 이름이 서버의 두 목록에 다 있는지**를 본다.
"""

import os
import re
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _server():
    import backend.server as srv
    return srv


class _Engine:
    record_countdown_sec = 3
    record_capture_key_up = False
    record_capture_mouse_move = False
    cycles = []


def _with_temp_settings(fn):
    srv = _server()
    real_path, real_engine = srv.APP_SETTINGS_PATH, srv.engine
    real_broadcast = srv.broadcast_state_update
    srv.APP_SETTINGS_PATH = os.path.join(tempfile.mkdtemp(prefix="ornel_test_guide_"), "app_settings.json")
    srv.engine = _Engine()
    srv.broadcast_state_update = lambda *a, **k: None
    try:
        return fn(srv)
    finally:
        srv.APP_SETTINGS_PATH, srv.engine = real_path, real_engine
        srv.broadcast_state_update = real_broadcast


def test_처음에는_안내가_보이는_쪽이다():
    """설정 파일이 없는 첫 실행에서 숨김이 기본이면, 정작 안내가 필요한 사람이 못 본다."""
    def body(srv):
        assert srv._load_app_settings()["hide_first_run_guide"] is False
    _with_temp_settings(body)


def test_다시_보지_않기가_파일에_남아_다음에_켜도_지켜진다():
    def body(srv):
        res = srv.set_app_settings(srv.AppSettingsRequest(hide_first_run_guide=True))
        assert res["status"] == "ok", res
        assert res["settings"]["hide_first_run_guide"] is True, res
        # "다음에 켰다" = 파일에서 새로 읽는다.
        assert srv._load_app_settings()["hide_first_run_guide"] is True

        # 다른 설정을 바꿔도(= 화면이 이 칸을 빼고 보내도) 숨김이 풀리면 안 된다.
        srv.set_app_settings(srv.AppSettingsRequest(show_script_mode=True))
        assert srv._load_app_settings()["hide_first_run_guide"] is True

        # 설정 → 일반에서 되살리기.
        srv.set_app_settings(srv.AppSettingsRequest(hide_first_run_guide=False))
        assert srv._load_app_settings()["hide_first_run_guide"] is False
    _with_temp_settings(body)


def _keys_posted_by_frontend():
    """main.js가 'settings/app'으로 보내는 객체의 칸 이름을 코드에서 읽는다."""
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    keys = set()
    # saveSettings: const body = { a: ..., b: ... }; ... this.post('settings/app', body)
    for m in re.finditer(r"const body = \{([\s\S]*?)\n\s*\};[\s\S]{0,600}?this\.post\('settings/app', body\)", js):
        keys |= set(re.findall(r"^\s*([a-z_]+)\s*:", m.group(1), re.M))
    # 한 칸만 보내는 곳: this.post('settings/app', { a: true })
    for m in re.finditer(r"this\.post\('settings/app', \{([^}]*)\}\)", js):
        keys |= set(re.findall(r"([a-z_]+)\s*:", m.group(1)))
    return keys


def test_화면이_보내는_설정_이름은_서버가_전부_받아서_저장한다():
    srv = _server()
    posted = _keys_posted_by_frontend()
    assert "hide_first_run_guide" in posted and "record_countdown_sec" in posted, (
        f"main.js에서 전송하는 설정 이름을 제대로 못 읽었다 - 읽는 규칙이 낡았다: {sorted(posted)}")
    fields = set(srv.AppSettingsRequest.model_fields)
    # 앱 창 전용 경로로만 바꾸는 칸(예: AI 저장 직접 승인/오토)은 일반 설정 요청에 일부러 없다.
    defaults = set(srv._APP_SETTINGS_DEFAULT) - set(srv._DESKTOP_ONLY_APP_SETTINGS)
    assert not (set(srv._DESKTOP_ONLY_APP_SETTINGS) & fields), "앱 창 전용 칸이 일반 설정 요청으로 새면 안 된다"
    assert posted <= fields, f"서버가 알림 없이 버리는 설정: {sorted(posted - fields)}"
    assert posted <= defaults, f"저장할 때 걸러지는 설정: {sorted(posted - defaults)}"
    assert defaults == fields, (
        f"기본값에만 있음 {sorted(defaults - fields)} / 요청에만 있음 {sorted(fields - defaults)}")
