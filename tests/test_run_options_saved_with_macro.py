# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶ 시작할 때 고르는 실행 설정의 "다음부터 묻지 않음"(skip_run_options_prompt).

다른 실행 설정(hide_overlay·use_antiban·stop_on_user_input)과 같은 길을 가야 한다 - 매크로 파일,
되돌리기 스냅샷, 스크립트 모드 왕복. 한 곳이라도 빠지면 "묻지 않음"을 골랐는데 다시 묻거나,
실행 취소가 이 값만 못 되돌린다.
"""
import copy
import io
import json
import os
import re
import tempfile

import script_format


def _engine():
    from macro_core import MacroEngine
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    return engine


def test_새_매크로는_묻는다():
    assert _engine().skip_run_options_prompt is False


def test_매크로_파일에_저장되고_다시_열면_그대로다():
    engine = _engine()
    engine.skip_run_options_prompt = True
    engine.hide_overlay = True
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_run_opts_"), "m.json")
    engine.save_to_file(path)
    with io.open(path, encoding="utf-8") as f:
        assert json.load(f)["skip_run_options_prompt"] is True
    other = _engine()
    assert other.load_from_file(path) is True
    assert other.skip_run_options_prompt is True and other.hide_overlay is True


def test_이_칸을_모르는_옛_파일은_한_번_묻는다():
    engine = _engine()
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_run_opts_"), "old.json")
    engine.save_to_file(path)
    with io.open(path, encoding="utf-8") as f:
        data = json.load(f)
    data.pop("skip_run_options_prompt")
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    other = _engine()
    other.skip_run_options_prompt = True
    assert other.load_from_file(path) is True
    assert other.skip_run_options_prompt is False


def test_설정_저장과_되돌리기():
    import backend.server as server
    server.engine = _engine()
    server.undo_history.clear()
    server._undo_loose_pending = None
    res = server.update_global_settings(server.GlobalSettingsRequest(
        hide_overlay=True, skip_run_options_prompt=True))
    assert res["status"] == "success"
    assert server.engine.skip_run_options_prompt is True
    assert server.get_full_state()["skip_run_options_prompt"] is True
    snapshot = server._capture_snapshot()
    assert snapshot["skip_run_options_prompt"] is True
    server.engine.skip_run_options_prompt = False
    server._restore_snapshot(snapshot)
    assert server.engine.skip_run_options_prompt is True, "실행 취소가 이 값만 못 되돌립니다"


def test_스크립트_모드를_다녀와도_지워지지_않는다():
    state = {"actions": {}, "action_order": [], "cycles": [{"name": "c", "actions": []}],
             "conditions": [], "variables": {}, "variable_initial": {}, "global_sequence": [],
             "skip_run_options_prompt": True, "hide_overlay": True}
    assets = tempfile.mkdtemp(prefix="ornel_run_opts_rt_")
    text = script_format.generate_script(copy.deepcopy(state), assets_dir=assets)
    back = script_format.parse_script(text, assets_dir=assets)
    assert back["skip_run_options_prompt"] is True


def test_F9도_묻지_않음이_아니면_먼저_실행_설정_창을_띄운다():
    """on_f9는 서버 시작 함수 안에 있어서 직접 부를 수 없다 - 순서를 코드에서 확인한다."""
    with io.open(os.path.join(os.getcwd(), "backend", "server.py"), encoding="utf-8") as f:
        src = f.read()
    body = src[src.index("    def on_f9(by_extra=False):"):src.index("    def on_pause_key():")]
    options = body.index('broadcast_ui_command("open_run_options")')
    resume = body.index('broadcast_ui_command("open_resume_confirm")')
    start = body.index("start_engine(EngineStartRequest())")
    assert options < resume < start
    assert re.search(r'if not getattr\(engine, "skip_run_options_prompt", False\):', body)
