# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화할 때의 한/영 상태를 기억해 재생 직전에 맞춘다 (3차 점검 F4).

녹화한 ID·주소 'abc'가 한글 모드 창에서 'ㅁㅠㅊ'로 들어가고, 녹화한 한/영 키는 '바꾸기'라 시작 상태가 다르면
거꾸로 뒤집혔다. 입력기 상태를 다루는 코드가 하나도 없었다. 지키는 것:
  - 녹화의 첫 키 때 맨 앞 창의 한/영을 녹화 액션에 적는다(첫 키가 한/영 키면 적지 않는다)
  - 재생은 첫 키 직전에 다르면 맞추고, 못 맞추면 알린다. 모르면(옛 녹화) 아무것도 안 한다
  - 실제 입력기에서 바꾸기·읽기가 왕복한다(한국어 자판 PC에서, 이 시험이 만든 투명 창에서만)
"""
import os

import pytest

import macro_core
import window_utils
from macro_core import MacroEngine


class _Key:
    def __init__(self, name, kind="down", t=0.0):
        self.name, self.event_type, self.time = name, kind, t


def _record(monkeypatch, keys, state=True):
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    asked = []
    monkeypatch.setattr(window_utils, "ime_hangul", lambda hwnd=None: asked.append(1) or state)
    import mouse
    monkeypatch.setattr(mouse, "get_position", lambda: (0, 0))
    engine.recorded_steps = []
    engine._pending_key_downs = {}
    engine._record_ime_hangul = None
    engine._record_ime_checked = False
    engine.is_recording = True
    t = 0.0
    for name in keys:
        engine._on_keyboard_recorded_event(_Key(name, "down", t))
        engine._on_keyboard_recorded_event(_Key(name, "up", t + 0.03))
        t += 0.1
    engine.is_recording = False
    engine._pending_record_steps = list(engine.recorded_steps)
    aid = engine.commit_recording()
    return engine.actions[aid], asked


def test_녹화의_첫_키_때_한영을_적는다(monkeypatch):
    action, asked = _record(monkeypatch, ["a", "b", "c"], state=True)
    assert action["ime_hangul"] is True
    assert len(asked) == 1                                    # 키마다 묻지 않는다


def test_첫_키가_한영_키면_적지_않는다(monkeypatch):
    action, _ = _record(monkeypatch, ["hangul", "a"], state=False)
    assert "ime_hangul" not in action


def test_한국어_자판이_아니면_적지_않는다(monkeypatch):
    action, _ = _record(monkeypatch, ["a"], state=None)
    assert "ime_hangul" not in action


def _player(monkeypatch, current, can_set=True, key_works=True):
    engine, now = MacroEngine(), [current]
    engine.is_running, engine.IME_SWITCH_WAIT = True, 0.03
    engine.taps = []

    def tap():
        engine.taps.append(now[0])
        if key_works and now[0] is not None:
            now[0] = not now[0]
    monkeypatch.setattr(window_utils, "tap_hangul_key", tap)
    notes, sets = [], []
    engine.update_status = notes.append
    engine._log_and_notify = lambda message, *a, **k: notes.append(message)
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 77)
    monkeypatch.setattr(window_utils, "ime_hangul", lambda hwnd=None: now[0])
    monkeypatch.setattr(window_utils, "set_ime_hangul", lambda hwnd, value: sets.append((hwnd, value)) or can_set)
    return engine, notes, sets


def test_다르면_녹화할_때처럼_맞춘다(monkeypatch):
    engine, notes, sets = _player(monkeypatch, current=True)
    engine._match_recorded_ime({"type": "record", "ime_hangul": False})
    assert (engine.taps, sets) == ([True], [])        # 명령은 새 창에서 말로만 바뀐다 - 한/영 키로 바꾼다
    assert any("'영문'으로 맞췄습니다" in str(n) for n in notes), notes


def test_모르면_건드리지_않는다(monkeypatch):
    for current, recorded in ((None, True), (True, None)):
        engine, _notes, sets = _player(monkeypatch, current=current)
        action = {"type": "record"}
        if recorded is not None:
            action["ime_hangul"] = recorded
        engine._match_recorded_ime(action)
        assert sets == [] and not engine.taps, (current, recorded)


def test_한영_키가_듣지_않으면_명령으로_바꾼다(monkeypatch):
    engine, notes, sets = _player(monkeypatch, current=True, key_works=False)
    engine._match_recorded_ime({"type": "record", "ime_hangul": False})
    assert (len(engine.taps), sets) == (2, [(77, False)])     # 두 번 - 늦게 들은 키가 있어도 제자리다


def test_멈춘_뒤에는_한영_키를_누르지_않는다(monkeypatch):
    engine, _notes, sets = _player(monkeypatch, current=True)
    engine.is_running = False
    with pytest.raises(macro_core.MacroTriggerException):
        engine._match_recorded_ime({"type": "record", "ime_hangul": False})
    assert not engine.taps and not sets


def test_한영을_바꾸는_자리는_한_곳뿐이다():
    source = open(macro_core.__file__, encoding="utf-8").read()
    assert source.count("window_utils.set_ime_hangul(") == 2      # _switch_ime와, 이미 맞을 때 한 번 더 맞추는 자리


def test_같다고_읽혀도_알리지_않고_한_번_더_맞춘다(monkeypatch):
    # 글자 칸이 아직 포커스를 받기 전이면 바깥 창의 옛 값을 읽어 '이미 맞다'로 넘어갔다(2026-11-08 실측 한 번).
    engine, notes, sets = _player(monkeypatch, current=False)
    engine._match_recorded_ime({"type": "record", "ime_hangul": False})
    assert sets == [(77, False)]
    assert not any("맞췄습니다" in str(n) for n in notes), notes


def test_못_맞추면_알린다(monkeypatch):
    engine, notes, _sets = _player(monkeypatch, current=False, can_set=False, key_works=False)
    engine._match_recorded_ime({"type": "record", "ime_hangul": True})
    assert any("맞추지 못했습니다" in str(n) for n in notes), notes


def test_재생은_첫_키_직전에_맞춘다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = open(os.path.join(root, "macro_core.py"), encoding="utf-8").read()
    loop = source[source.index('elif atype in ["multi", "record"]:'):]
    loop = loop[:loop.index('elif btn == "key_tap":')]
    assert "self._match_recorded_ime(action)" in loop
    assert loop.index("self._match_recorded_ime(action)") < loop.index('if btn in ["left", "right", "middle"]:')


def test_실제_입력기에서_바꾸기와_읽기가_왕복한다():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception:
        pytest.skip("창을 만들 수 없는 환경")
    try:
        root.attributes("-alpha", 0.0)
        root.geometry("10x10+0+0")
        entry = tk.Entry(root)
        entry.pack()
        root.update()
        hwnd = entry.winfo_id()
        before = window_utils.ime_hangul(hwnd)
        if before is None:
            pytest.skip("한국어 자판이 아닌 PC")
        assert window_utils.set_ime_hangul(hwnd, not before) is True
        assert window_utils.ime_hangul(hwnd) is (not before)
        assert window_utils.set_ime_hangul(hwnd, before) is True
    finally:
        root.destroy()
