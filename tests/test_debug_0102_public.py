# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2027-01-02 디버깅(사이트 글과 공개판 대조): 복사한 명령의 전체 경로, 모서리 비상 정지, 로그인하면 켜기의 옛 경로, 틀린 이유."""
import os
import subprocess
import sys
import threading
import time
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app_identity                                   # noqa: E402
import macro_core                                     # noqa: E402
import script_format                                  # noqa: E402
from backend import startup_launch                    # noqa: E402

CORNER = (0, 0)
INSIDE = (500, 400)


# ── A1 복사한 명령 ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("folder", ["RUNNIVE", "받은 폴더 (1)", "R&D 100%"])
def test_copied_command_runs_in_cmd_from_any_folder(tmp_path, monkeypatch, folder):
    """압축본에는 Ornel.exe 별칭이 없다 - 복사한 명령을 cmd와 배치 파일에 그대로 붙여 넣어 실행되어야 한다."""
    home = tmp_path / folder
    home.mkdir()
    exe = home / "Ornel.cmd"                            # exe 대신: 받은 인자를 파일에 적는다
    exe.write_bytes(b'@echo off\r\n>"%~dp0got.txt" echo %*\r\n')
    monkeypatch.setattr(app_identity.sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_identity.sys, "executable", str(exe))
    monkeypatch.setattr(app_identity, "package_full_name", lambda: None)
    line = app_identity.shell_command(ROOT) + ' --agent run "밤 점검.json" --wait --timeout 0'
    assert str(exe) in line
    subprocess.run(f'cmd /d /s /c "{line}"', check=True, stdin=subprocess.DEVNULL,
                   capture_output=True, timeout=20)
    assert '--agent run "' in (home / "got.txt").read_text(encoding="mbcs")


def test_source_run_command_is_python_and_main_app(monkeypatch):
    monkeypatch.setattr(app_identity.sys, "frozen", False, raising=False)
    line = app_identity.shell_command(r"C:\내 폴더")
    assert sys.executable in line and line.endswith('"C:\\내 폴더\\main_app.py"')


# ── A2 모서리 비상 정지 ──────────────────────────────────────────────────────

class _Desk:
    """가짜 커서와 입력. 실제 마우스·키보드에는 아무것도 보내지 않는다."""

    def __init__(self, monkeypatch, start):
        import keyboard
        import pyautogui
        self.at, self.sent, self.usable, self.readable = start, [], True, True
        platform = pyautogui.platformModule
        for name in ("_click", "_mouseDown", "_mouseUp", "_scroll", "_keyDown", "_keyUp"):
            monkeypatch.setattr(platform, name, lambda *a, _n=name, **k: self.sent.append(_n))
        monkeypatch.setattr(platform, "_moveTo", self._move)
        monkeypatch.setattr(platform, "_position", lambda: self.at)
        for name in ("press", "release", "press_and_release", "write", "send"):
            monkeypatch.setattr(keyboard, name, lambda *a, _n=name, **k: self.sent.append("kb." + _n))
        for name in dir(macro_core.window_utils):
            if name.startswith(("send_background", "tap_")):
                monkeypatch.setattr(macro_core.window_utils, name, lambda *a, _n=name, **k: self.sent.append(_n) or True)
        monkeypatch.setattr(macro_core.window_utils, "cursor_position",
                            lambda: self.at if self.readable else None, raising=False)
        monkeypatch.setattr(macro_core.window_utils, "screen_usable", lambda: self.usable)

    def _move(self, x, y):
        self.at = (int(x), int(y))
        self.sent.append("move")


def _engine(body):
    text = 'version 2\n\ncycle "가":\n' + "".join(f"    {line}\n" for line in body) + '\nsequence repeat 1:\n    run cycle "가"\n'
    data = script_format.parse_script(text)
    engine = macro_core.MacroEngine()
    engine.log = []
    engine.update_status = lambda message, *a, **k: engine.log.append(str(message))
    engine._restore_macro_data(data if isinstance(data, dict) else data[0])
    for name in ("_stop_if_own_window_covers", "_note_last_input_window", "_warn_input_blocked"):
        if hasattr(engine, name):
            setattr(engine, name, lambda *a, **k: None)
    return engine


def _run(engine, *steps, limit=8.0, **start):
    """시작하고 (초, 할 일)을 차례로 한 뒤 끝날 때까지 → 걸린 시간."""
    began = time.monotonic()
    engine.start_macro(**start)
    for after, act in steps:
        time.sleep(max(0.0, after - (time.monotonic() - began)))
        act()
    while engine.is_running and time.monotonic() - began < limit:
        time.sleep(0.01)
    took = time.monotonic() - began
    engine.stop_macro()
    engine.macro_thread.join(2)
    return took


def _cornered(engine):
    return any("긴급 정지" in line for line in engine.log) and "user_failsafe" in repr(engine.last_failure)


def test_corner_stops_a_wait_and_the_keys_after_it(monkeypatch):
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a', 'wait 3s', 'key "b" b'])
    took = _run(engine, (0.6, lambda: setattr(desk, "at", CORNER)))
    assert 1.5 < took < 2.1 and _cornered(engine)                          # 1초 머문 뒤 정지
    assert sum(1 for s in desk.sent if s.startswith("kb.press")) == 1      # 뒤의 b는 보내지 않았다
    assert engine.last_failure.get("outcome") == "매크로 정지"


def test_key_only_macro_without_waits_stops_at_the_next_key(monkeypatch):
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a'])
    engine.is_running = True
    threading.Thread(target=engine._corner_watch_loop, args=(threading.Event(), engine._run_generation), daemon=True).start()
    time.sleep(0.25)
    desk.at = CORNER
    began = time.monotonic()
    with pytest.raises(macro_core.MacroTriggerException):
        while time.monotonic() - began < 3:                     # 쉬지 않고 키를 보내도 시각으로 잰다
            engine._send_input(lambda: desk.sent.append("보냄"))
            time.sleep(0.01)
    assert 0.9 < time.monotonic() - began < 1.5 and not engine.is_running and _cornered(engine)


def test_corner_stop_is_recorded_before_the_run_is_closed(monkeypatch):
    """이유를 적는 동안 실행 스레드가 먼저 끝나면, 모서리로 정지한 실행이 '끝까지 실행함'으로 남았다."""
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a', 'wait 3s'])
    status, closed = engine.update_status, []

    def slow(message, *a, **k):
        if "긴급 정지" in str(message):
            time.sleep(0.3)
        status(message)
    engine.update_status = slow
    finish = engine._finalize_started_run
    engine._finalize_started_run = lambda *a, **k: (closed.append(repr(engine.last_failure)), finish(*a, **k))[1]
    _run(engine, (0.5, lambda: setattr(desk, "at", CORNER)))
    assert closed and "user_failsafe" in closed[0], closed      # 두 번째는 stop_macro의 확인(같은 실행이면 아무 일도 없다)


def test_corner_stops_a_single_action_trial(monkeypatch):
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a'])
    sent = []

    def keep_sending(_action):
        while engine.is_running and len(sent) < 60:
            sent.append(1)
            time.sleep(0.05)
    engine._execute_single_action = keep_sending
    threading.Timer(0.3, lambda: setattr(desk, "at", CORNER)).start()
    assert engine.test_run_action(next(iter(engine.actions))) == {"status": "stopped"}
    assert len(sent) < 45 and not engine.last_failure and not engine._single_action_test


def test_odd_digits_in_a_new_order_do_not_block_the_start(monkeypatch):
    _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a'])
    engine.global_sequence.append({"type": "trigger", "after_trigger": "change_order", "new_order": "1-²", "target_type": "none"})
    assert engine._wants_corner_watch() is True


def test_passing_through_a_corner_does_not_stop(monkeypatch):
    """최대화한 창을 닫으려고 모서리까지 밀었다가 떠난다 - 두 번을 합치면 1초가 넘어도 처음부터 다시 잰다."""
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a', 'wait 2.2s', 'key "b" b'])
    _run(engine, *[(at, lambda p=p: setattr(desk, "at", p))
                   for at, p in ((0.3, CORNER), (0.8, INSIDE), (1.0, CORNER), (1.6, INSIDE))])
    assert not _cornered(engine), engine.log
    assert sum(1 for s in desk.sent if s.startswith("kb.press")) == 2


def test_mouse_action_in_a_corner_still_stops_at_once(monkeypatch):
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a', 'wait 0.6s', 'click "x" at (300, 300)'])
    took = _run(engine, (0.4, lambda: setattr(desk, "at", CORNER)))
    assert took < 1.2 and _cornered(engine) and "_click" not in desk.sent


@pytest.mark.parametrize("case", ["시작부터 모서리", "잠긴 화면", "커서를 읽지 못함", "일시정지 중에 옮김", "매크로가 옮김"])
def test_corner_that_the_user_did_not_choose_keeps_running(monkeypatch, case):
    desk = _Desk(monkeypatch, CORNER if case == "시작부터 모서리" else INSIDE)
    engine = _engine(['key "a" a', 'wait 2.4s', 'key "b" b'])
    steps = []
    if case == "잠긴 화면":
        steps = [(0.3, lambda: (setattr(desk, "usable", False), setattr(desk, "at", CORNER))),
                 (1.8, lambda: (setattr(desk, "at", INSIDE), setattr(desk, "usable", True)))]
    elif case == "커서를 읽지 못함":
        steps = [(0.3, lambda: setattr(desk, "readable", False))]
    elif case == "일시정지 중에 옮김":
        steps = [(0.3, engine.pause_macro), (0.4, lambda: setattr(desk, "at", CORNER)), (0.6, engine.resume_macro)]
    elif case == "매크로가 옮김":
        import pyautogui
        steps = [(0.3, lambda: engine._send_input(pyautogui.moveTo, *CORNER))]
    _run(engine, *steps)
    assert not _cornered(engine), engine.log
    assert sum(1 for s in desk.sent if s.startswith("kb.press")) == 2


def test_corner_after_leaving_it_stops_again(monkeypatch):
    """구석에 치워 둔 마우스라도 꺼냈다가 다시 모서리로 옮기면 비상 정지다."""
    desk = _Desk(monkeypatch, CORNER)
    engine = _engine(['key "a" a', 'wait 3s'])
    took = _run(engine, (0.3, lambda: setattr(desk, "at", INSIDE)), (0.5, lambda: setattr(desk, "at", CORNER)))
    assert took < 2.0 and _cornered(engine)


def _watched(body, edit=None, **kw):
    engine = _engine(body)
    if edit:
        edit(engine)
    return engine._wants_corner_watch(**kw)


def test_only_macros_that_send_real_input_watch_the_corner():
    """웹·명령·파일·알림만 있는 매크로는 마우스를 구석에 치워 두고 돌린다. 배경 입력은 사용자가 PC를 함께 쓴다."""
    def background(engine):
        for action in engine.actions.values():
            action["input_mode"] = "background"

    def unused_background(engine):
        engine.actions["안 쓰는 액션"] = {"id": "안 쓰는 액션", "type": "single", "input_mode": "background"}

    def turned_off(engine):
        for step in engine.cycles[0]["actions"]:
            step["enabled"] = False

    def triggered_cycle(engine):
        engine.cycles.append(engine.cycles[0])
        engine.cycles[0] = {"name": "감시", "actions": [{"type": "trigger", "condition_index": 0, "target_type": "cycle",
                                                       "target_index": 1}]}

    def triggered_nothing(engine):
        triggered_cycle(engine)
        engine.cycles[0]["actions"][0]["target_type"] = "none"

    key = ['key "a" a', 'wait 0.9s']
    assert _watched(key)
    assert _watched(['click "x" at (300, 300)'])
    assert not _watched(key, dry_run=True)
    assert not _watched(key, background)
    assert _watched(key, unused_background)
    assert not _watched(key, turned_off)
    assert _watched(key, triggered_cycle)
    assert not _watched(key, triggered_nothing)
    assert not _watched(['command "x" "echo"', 'wait 1s'])


def test_gap_in_watching_measures_the_corner_again(monkeypatch):
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a'])
    clock = [100.0]
    monkeypatch.setattr(macro_core.time, "monotonic", lambda: clock[0])

    def look(after):
        clock[0] += after
        return engine._corner_held()

    look(0)
    desk.at = CORNER
    assert [look(0.1), look(0.4), look(0.4)] == [False, False, False]
    assert look(5) is False                                     # 절전 등으로 못 본 사이 벗어났을 수 있다
    assert [look(0.4), look(0.4), look(0.4)] == [False, False, True]


@pytest.mark.parametrize("executor, stops", [("connected_agent", True), ("human", False)])
def test_waiting_for_an_answer(monkeypatch, executor, stops):
    """AI의 답을 기다릴 때는 정지하고, 사용자가 답을 고르는 중(마우스를 쓰는 때)에는 정지하지 않는다."""
    desk = _Desk(monkeypatch, INSIDE)
    engine = _engine(['key "a" a'])
    engine.is_running = True
    monkeypatch.setattr(engine, "_publish_agent_checkpoint", lambda *_a: None)
    threading.Thread(target=engine._corner_watch_loop, args=(threading.Event(), engine._run_generation), daemon=True).start()
    time.sleep(0.25)
    desk.at = CORNER
    answer = engine._ask_judgment_executor({"prompt": "?"}, executor, "c", engine._now(), 2.0, None)
    assert answer[0] == ("stopped" if stops else "timeout") and _cornered(engine) is stops
    assert engine._asking_human == 0
    engine.is_running = False


# ── A4 틀린 이유 ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, reason", [("${없는변수}", "없는 변수를 사용해"), ("${비밀:없는키}", "보안 키를 찾지 못해")])
def test_unfilled_path_says_what_is_missing(monkeypatch, text, reason):
    from backend.credentials import CredentialError

    def resolver(_text):
        raise CredentialError("credential_not_found", "없습니다")

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("실행하면 안 된다"))
    engine = macro_core.MacroEngine()
    engine.secret_resolver = resolver
    said = []
    monkeypatch.setattr(engine, "_step_failed", lambda _action, message, *_a, **_k: said.append(message))
    engine._launch_program({"name": "열기", "path": "C:\\x.exe", "args": text})
    assert len(said) == 1 and reason in said[0]


# ── A3 로그인하면 켜기 ───────────────────────────────────────────────────────

class _FakeRegistry(types.ModuleType):
    HKEY_CURRENT_USER, REG_SZ = "HKCU", 1

    def __init__(self, value=None):
        super().__init__("winreg")
        self.value, self.writes = value, 0

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def OpenKey(self, *_a, **_k):
        return self._Key()

    CreateKey = OpenKey

    def QueryValueEx(self, _key, _name):
        if self.value is None:
            raise FileNotFoundError()
        return self.value, self.REG_SZ

    def SetValueEx(self, _key, _name, _zero, _kind, value):
        self.value, self.writes = value, self.writes + 1


@pytest.fixture
def signin(tmp_path, monkeypatch):
    new = tmp_path / "새 폴더" / "Ornel.exe"
    old = tmp_path / "옛 폴더" / "Ornel.exe"
    for path in (new, old):
        path.parent.mkdir()
        path.write_bytes(b"")
    monkeypatch.setattr(app_identity.sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_identity.sys, "executable", str(new))
    monkeypatch.setattr(app_identity, "package_full_name", lambda: None)
    monkeypatch.delenv("ORNEL_DATA_DIR", raising=False)
    registry = _FakeRegistry()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    return types.SimpleNamespace(new=new, old=old, registry=registry, root=str(tmp_path))


def test_signin_entry_of_a_deleted_folder_moves_to_this_runnive(signin):
    signin.registry.value = f'"{signin.old}" --startup'
    signin.old.unlink()
    assert startup_launch.fix_missing_target(signin.root) is True
    assert signin.registry.value == f'"{signin.new}" --startup'
    assert "other" not in startup_launch.state(signin.root)


def test_signin_entry_of_another_runnive_is_kept_and_shown(signin):
    signin.registry.value = f'"{signin.old}" --startup'
    assert startup_launch.fix_missing_target(signin.root) is False
    state = startup_launch.state(signin.root)
    assert signin.registry.writes == 0 and state["enabled"] and state["other"] == str(signin.old)


def test_signin_entry_is_not_written_when_off_or_in_a_test_folder(signin, monkeypatch):
    assert startup_launch.fix_missing_target(signin.root) is False        # 꺼져 있으면 켜지 않는다
    signin.registry.value = f'"{signin.root}\\없음\\Ornel.exe" --startup'
    monkeypatch.setenv("ORNEL_DATA_DIR", signin.root)
    assert startup_launch.fix_missing_target(signin.root) is False
    assert signin.registry.writes == 0


@pytest.mark.parametrize("path", ["Q:\\RUNNIVE\\Ornel.exe", "\\\\없는서버\\공유\\Ornel.exe", "%SystemRoot%\\explorer.exe"])
def test_signin_entry_on_a_drive_that_is_not_here_is_kept(signin, monkeypatch, path):
    """이동식·네트워크 드라이브는 지금 연결되지 않았을 뿐이고, 환경 변수는 펼쳐서 본다."""
    real = os.path.exists
    asked = []
    monkeypatch.setattr(startup_launch.os.path, "exists",
                        lambda p: asked.append(p) or (False if str(p).startswith("Q:") else real(p)))
    signin.registry.value = f'"{path}" --startup'
    assert startup_launch.fix_missing_target(signin.root) is False
    assert signin.registry.writes == 0 and not any(str(p).startswith("\\\\") for p in asked)
    asked.clear()
    assert startup_launch.state(signin.root)["enabled"] and not asked      # 설정 화면은 파일을 확인하지 않는다


def test_store_copy_uses_the_alias_name_only(tmp_path, monkeypatch):
    alias = tmp_path / "Microsoft" / "WindowsApps" / "Ornel.exe"
    alias.parent.mkdir(parents=True)
    alias.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(app_identity.sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_identity.sys, "executable", r"C:\Program Files\WindowsApps\x\Ornel.exe")
    monkeypatch.setattr(app_identity, "package_full_name", lambda: "x")
    assert app_identity.shell_command(ROOT) == "Ornel.exe"
    alias.unlink()
    assert app_identity.shell_command(ROOT).startswith('"C:\\Program Files')
