# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 설정·알림 설정을 읽고-고치고-쓰는 길은 하나의 잠금 안에서(2026-11-28 디버깅 r24).

실측(옛 코드):
- ⚙️ 설정 저장(/api/settings/app)과 🎹 단축키 저장을 동시에 100번 → 단축키 46번·설정 48번이 사라졌다.
  두 주소가 같은 파일을 잠금 없이 읽고-고치고-썼다.
- 한 스레드가 설정 파일을 갈아끼우는 순간 다른 스레드가 읽으면 Windows가 PermissionError를 내고, _load_app_settings는
  그때 **기본값**을 돌려줬다(10초에 8번). 그 기본값을 받은 쪽이 저장하면 사용자 설정 전체가 기본값으로 덮인다.
  알림 설정도 같아서, 기본값(가릴 곳 없음)을 받은 AI 요청이 사진 가릴 곳을 빼도 '넓히기'로 보이지 않았다.
진짜 입력·창은 쓰지 않는다.
"""
import ast
import builtins
import json
import os
import threading

import pytest

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (읽기 함수, 쓰기 함수, 잠금) - 이 파일을 읽고-고치고-쓰는 곳은 그 잠금 안에서 읽고 써야 한다.
_STORES = (
    ("_load_app_settings", "_save_app_settings", "_APP_SETTINGS_LOCK"),
    ("_load_notify_config", "_save_notify_config", "_NOTIFY_CONFIG_LOCK"),
)


def _server_tree():
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        return ast.parse(handle.read())


def _locked_withs(fn, lock):
    return [w for w in ast.walk(fn) if isinstance(w, ast.With)
            and any(ast.unparse(item.context_expr) == lock for item in w.items)]


def _calls(node, name):
    return [c for c in ast.walk(node) if isinstance(c, ast.Call) and ast.unparse(c.func) == name]


@pytest.mark.parametrize("load, save, lock", _STORES)
def test_설정을_쓰는_곳은_모두_같은_잠금_안에서_읽고_쓴다(load, save, lock):
    """새로 설정을 고치는 주소가 잠금 밖에서 읽고-쓰면 실패한다."""
    loose = []
    for fn in ast.walk(_server_tree()):
        if not isinstance(fn, ast.FunctionDef) or fn.name in (save, load, f"{load}_locked"):
            continue
        saves = _calls(fn, save)
        if not saves:
            continue
        withs = _locked_withs(fn, lock)
        inside = {id(c) for w in withs for c in _calls(w, save)}
        if any(id(c) not in inside for c in saves):
            loose.append(f"{fn.name} {fn.lineno}행 - 저장이 잠금 밖")
            continue
        # 읽기도 같은 잠금 안이어야 한다 - 잠금 안에서 읽으면 저절로 strict(잠겨서 못 읽으면 기본값 대신 오류)다.
        if _calls(fn, load) and not any(_calls(w, save) and _calls(w, load) for w in withs):
            loose.append(f"{fn.name} {fn.lineno}행 - 읽기가 사용과 같은 잠금 안에 있지 않음")
    assert not loose, "잃어버리는 변경이 생길 수 있는 곳: " + ", ".join(loose)


def test_읽기와_쓰기_함수_자체도_잠금을_쓴다():
    funcs = {n.name: n for n in ast.walk(_server_tree()) if isinstance(n, ast.FunctionDef)}
    for load, save, lock in _STORES:
        assert _locked_withs(funcs[save], lock), save
        reader = funcs.get(f"{load}_locked") if load == "_load_notify_config" else funcs[load]
        assert _locked_withs(funcs[load], lock) or _locked_withs(reader, lock), load
    # 💼 백업 복원도 설정 파일을 읽어 합친 뒤 쓴다 - 두 잠금 안에서.
    restores = 0
    for fn in funcs.values():
        for call in _calls(fn, "data_backup.restore"):
            restores += 1
            locks = {ast.unparse(i.context_expr) for w in ast.walk(fn) if isinstance(w, ast.With)
                     and call in list(ast.walk(w)) for i in w.items}
            assert {"_APP_SETTINGS_LOCK", "_NOTIFY_CONFIG_LOCK"} <= locks, fn.name
    assert restores, "백업 복원 위치를 찾지 못했다 - 시험을 수정하세요"


@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    path = tmp_path / "app_settings.json"
    monkeypatch.setattr(server, "APP_SETTINGS_PATH", str(path))
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "_register_macro_hotkeys", lambda mapping: None)
    monkeypatch.setattr(server, "_register_extra_stop_hotkey", lambda combo: None)
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    return path


def test_설정_저장과_단축키_저장이_겹쳐도_둘_다_남는다(settings_file):
    lost = []
    for i in range(30):
        base = dict(server._APP_SETTINGS_DEFAULT, theme="dark")
        server._save_app_settings(base)
        gate = threading.Barrier(2)

        def settings():
            gate.wait()
            server.set_app_settings(server.AppSettingsRequest(record_countdown_sec=(i % 9) + 1))

        def hotkey():
            gate.wait()
            server.set_macro_hotkey(server.MacroHotkeyRequest(macro=f"m{i}.ams", combo="ctrl+alt+1"), None)

        threads = [threading.Thread(target=settings), threading.Thread(target=hotkey)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        cfg = server._load_app_settings()
        if cfg["macro_hotkeys"] != {"ctrl+alt+1": f"m{i}.ams"} or cfg["record_countdown_sec"] != (i % 9) + 1:
            lost.append(i)
    assert not lost, f"동시에 저장한 변경이 사라진 회차: {lost}"


def _locked_open(monkeypatch, target):
    """target 파일을 열 때만 PermissionError - 다른 프로그램·스레드가 잠깐 잡고 있는 상황."""
    real_open = builtins.open

    def fake_open(file, *args, **kwargs):
        if os.path.abspath(str(file)) == os.path.abspath(str(target)):
            raise PermissionError(13, "다른 프로세스가 사용 중", str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open)
    monkeypatch.setattr(server.time, "sleep", lambda seconds: None)


def test_설정_파일을_잠깐_못_읽어도_기본값으로_덮어쓰지_않는다(settings_file, monkeypatch):
    server._save_app_settings(dict(server._APP_SETTINGS_DEFAULT, theme="dark", extra_stop_hotkey="ctrl+alt+q",
                                   macro_hotkeys={"ctrl+alt+2": "a.ams"}))
    before = settings_file.read_bytes()
    _locked_open(monkeypatch, settings_file)
    try:
        result = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="b.ams", combo="ctrl+alt+3"), None)
    except PermissionError:
        result = {"status": "error"}
    monkeypatch.undo()
    assert result.get("status") == "error", result
    assert settings_file.read_bytes() == before, "못 읽은 채 기본값으로 저장해 사용자 설정을 삭제했다"


def test_알림_설정을_못_읽은_채_가릴_곳을_빼는_요청은_저장하지_않는다(tmp_path, monkeypatch):
    path = tmp_path / "notify_config.json"
    monkeypatch.setattr(server, "NOTIFY_CONFIG_PATH", str(path))
    monkeypatch.setattr(server, "remote_answerer", None)
    stored = json.loads(json.dumps(server._NOTIFY_CONFIG_DEFAULT))
    stored["screenshot_masks"] = [[0, 0, 300, 200]]
    path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
    before = path.read_bytes()
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: {"status": "error", "code": "desktop_only"})
    _locked_open(monkeypatch, path)
    try:
        result = server.set_notify_config(server.NotifyConfigRequest(screenshot_masks=[]), None)
    except PermissionError:
        result = {"status": "error"}
    monkeypatch.undo()
    assert result.get("status") != "saved", result
    assert path.read_bytes() == before, "스크린샷 가릴 곳이 앱 화면 밖 요청으로 삭제됐다"
