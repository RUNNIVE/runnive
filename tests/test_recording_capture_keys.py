# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔴 녹화가 받아 적은 것을 그대로 재생하면 사용자가 한 것과 같은가 (2026-12-25 2차 디버깅).

키보드·마우스 처리 함수에 가짜 이벤트를 넣고, 저장한 액션을 누름·뗌 순서로 펼쳐 본다. 진짜 훅·입력은 없다.
키 이름은 keyboard 라이브러리가 주는 대로 쓴다 - Shift를 먼저 떼면 누를 땐 '!', 뗄 땐 '1'이다.
"""
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import keyboard
import mouse
import pytest

import macro_core
import window_utils
from macro_core import MacroEngine

SCAN = {"ctrl": 29, "right ctrl": 29, "shift": 42, "alt": 56, "1": 2, "a": 30, "b": 48, "c": 46, "p": 25, "s": 31, "w": 17}
SHIFTED = {"1": "!"}


class Rec:
    """가짜 시계로 녹화한다. down·up·press·release는 모두 0.05초 뒤에 일어난 일이다."""

    def __init__(self, monkeypatch, **options):
        self.now, self.pos, self.shift = 1000.0, (500, 500), False
        monkeypatch.setattr(macro_core.time, "time", lambda: self.now)
        monkeypatch.setattr(macro_core.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(mouse, "get_position", lambda: self.pos)
        monkeypatch.setattr(window_utils, "ime_hangul", lambda *_a: False)
        monkeypatch.setattr(window_utils, "keyboard_layout", lambda *_a: "0412")
        self.said = []
        self.e = MacroEngine(update_status_callback=self.said.append)
        self.e.record_click_snaps = False
        for name, value in options.items():
            setattr(self.e, name, value)
        self.e.is_recording = True
        self.e._record_hook_token = self.token = object()
        self.e._record_hook_active_since = self.now
        self.e.recording_started_at = self.now
        self.e._record_ime_checked = False

    def wait(self, seconds):
        self.now += seconds
        return self

    def _key(self, kind, key, wait):
        self.wait(wait)
        name = SHIFTED.get(key, key.upper() if len(key) == 1 else key) if self.shift else key
        if key == "shift":
            self.shift = kind == "down"
        self.e._on_keyboard_recorded_event(keyboard.KeyboardEvent(kind, SCAN[key], name=name, time=self.now), self.token)
        return self

    def down(self, key, wait=0.05):
        return self._key("down", key, wait)

    def up(self, key, wait=0.05):
        return self._key("up", key, wait)

    def tap(self, key):
        return self.down(key).up(key)

    def _button(self, kind, button):
        self.wait(0.05)
        self.e._on_mouse_recorded_event(mouse.ButtonEvent(kind, button, self.now), self.token)
        return self

    def press(self, button="left", at=None):
        self.pos = at or self.pos
        return self._button("down", button)

    def release(self, button="left"):
        return self._button("up", button)

    def move(self, x, y):
        self.wait(0.01)
        self.pos = (x, y)
        self.e._on_mouse_recorded_event(mouse.MoveEvent(x, y, self.now), self.token)
        return self

    def wheel(self, delta):
        self.wait(0.05)
        self.e._on_mouse_recorded_event(mouse.WheelEvent(delta, self.now), self.token)
        return self

    def pause(self):
        self.wait(0.05)
        self.e.toggle_recording_pause()
        return self

    def combo(self, held=0.05):
        """'키 하나 더'(ctrl+alt+p). 단축키는 p의 누름이 녹화에 닿기 직전에 불린다(keyboard.pre_process_event)."""
        self.down("ctrl").down("alt").wait(0.05)
        event = keyboard.KeyboardEvent("down", SCAN["p"], name="p", time=self.now)
        self.e.drop_recorded_hotkey("ctrl+alt+p")
        self.e.toggle_recording_pause()
        self.e._on_keyboard_recorded_event(event, self.token)
        return self.up("p", held).up("alt").up("ctrl")

    def finish(self, drop=None):
        """저장한 액션을 (눌린 키들, 한 일) 목록으로. 끝까지 눌린 키가 있으면 바로 실패한다."""
        self.wait(0.05)
        self.e.stop_recording()
        self.steps = list(self.e._pending_record_steps)
        self.timeline = self.e.get_pending_record_timeline()
        aid = self.e.commit_recording(drop)
        self.action = self.e.actions.get(aid) or {"buttons": [], "keys": [], "coords": [], "intervals": [], "durations": []}
        held, done = [], []
        for button, key in zip(self.action["buttons"], self.action["keys"]):
            if button == "key_down":
                if key not in held:
                    held.append(key)
                    done.append(("+".join(sorted(held)),))
            elif button == "key_up":
                assert key in held, f"누르지 않은 키를 뗀다: {key}"
                held.remove(key)
            elif button == "key_tap":
                done.append(("+".join(sorted(held + [key])),))
            elif button != "drag_end":
                done.append(("+".join(sorted(held)), button))
        assert not held, f"끝까지 눌린 키: {held}"
        return [" ".join(filter(None, item)) for item in done]


@pytest.fixture
def rec(monkeypatch):
    return lambda **options: Rec(monkeypatch, **options)


# ── 7-나1: 누를 때와 뗄 때 이름이 다른 키 ─────────────────────────────────
@pytest.mark.parametrize("separate", [False, True])
def test_shift를_먼저_떼며_친_기호가_사라지지_않는다(rec, separate):
    r = rec(record_capture_key_up=separate).tap("a")
    for _ in range(2):
        r.down("shift").down("1").up("shift").up("1").tap("b")
    assert r.finish() == ["a", "shift", "!+shift", "b", "shift", "!+shift", "b"]


def test_기호를_누른_채_shift를_떼고_자동_반복이_와도_한_키다(rec):
    r = rec().down("shift").down("1").up("shift").down("1").down("1").up("1").tap("1")
    assert r.finish() == ["shift", "!+shift", "1"]


def test_멈춘_동안_친_기호가_재개_뒤의_기호를_막지_않는다(rec):
    r = rec().tap("a").pause().down("shift").down("1").up("shift").up("1").pause()
    r.down("shift").down("1").up("1").up("shift")
    assert r.finish() == ["a", "shift", "!+shift"]


def test_왼쪽과_오른쪽_ctrl은_번호가_같아도_다른_키다(rec):
    r = rec().down("ctrl").down("right ctrl").tap("c").up("right ctrl").tap("a").up("ctrl")
    assert r.finish() == ["ctrl", "ctrl+right ctrl", "c+ctrl+right ctrl", "a+ctrl"]


# ── 7-나3: 일시정지·정지 '키 하나 더' ─────────────────────────────────────
def test_조합키로_멈춰도_앞의_ctrl_s가_그대로다(rec):
    r = rec().down("ctrl").tap("s").up("ctrl").combo().wait(5).combo(held=0.7).tap("a").tap("b")
    assert r.finish() == ["ctrl", "ctrl+s", "a", "b"]


def test_조합키와_같은_글자로_끝난_낱말이_잘리지_않는다(rec):
    r = rec().tap("s").tap("a").tap("p").combo()
    assert r.finish() == ["s", "a", "p"]


@pytest.mark.parametrize("held", [0.05, 0.3, 0.7])
def test_조합키로_재개한_뒤_첫_ctrl_c와_첫_p가_남는다(rec, held):
    r = rec().tap("a").combo().wait(5).combo(held).down("ctrl").tap("c").up("ctrl").tap("p")
    assert r.finish() == ["a", "ctrl", "c+ctrl", "p"]


def test_ctrl을_누른_채_이어_조합키를_눌러도_앞의_단축키가_남는다(rec):
    r = rec().down("ctrl").tap("s").down("alt").wait(0.05)
    r.e.drop_recorded_hotkey("ctrl+alt+p")
    assert r.finish() == ["ctrl", "ctrl+s"]


def test_오래_누른_조합키의_자동_반복이_남지_않는다(rec):
    r = rec().tap("a").combo().down("ctrl").down("alt").wait(0.05)
    r.e.drop_recorded_hotkey("ctrl+alt+p")
    r.e.toggle_recording_pause()
    for _ in range(20):
        r.down("p", 0.1)
    r.up("p").up("alt").up("ctrl").tap("b")
    assert r.finish() == ["a", "b"]


# ── 7-나2: 누른 채 Pause ─────────────────────────────────────────────────
def test_ctrl_c를_하고_ctrl을_누른_채_멈추면_조합이_남는다(rec):
    r = rec().tap("a").down("ctrl").tap("c").pause().up("ctrl").pause().tap("b")
    assert r.finish() == ["a", "ctrl", "c+ctrl", "b"]


def test_ctrl만_누른_채_멈추면_그_누름은_빠진다(rec):
    r = rec(record_capture_mouse_move=True).tap("a").down("ctrl").move(600, 600).move(700, 700).pause().up("ctrl").pause().tap("b")
    assert [d for d in r.finish() if d != "move"] == ["a", "b"]


# ── 7-가2: RUNNIVE 자기 창 클릭 ──────────────────────────────────────────
def test_자기_창을_누른_클릭은_녹화하지_않는다(rec):
    r = rec()
    r.e.own_window_cover_callback = lambda x, y: x > 900
    r.press(at=(10, 10)).release().press(at=(950, 30)).release()
    r.press(at=(950, 30)).move(100, 100).release()          # 자기 창에서 시작한 끌기(제목줄 옮기기)
    r.press(at=(20, 20)).release()
    assert r.finish() == ["left", "left"]
    assert r.action["coords"] == [(10, 10), (20, 20)]


def test_자기_창인지_알_수_없으면_예전처럼_녹화한다(rec):
    r = rec()

    def broken(_x, _y):
        raise OSError
    r.e.own_window_cover_callback = broken
    assert r.press().release().finish() == ["left"]


# ── 7-나4: 마우스 옆 단추 ────────────────────────────────────────────────
def test_옆_단추는_녹화하지_않고_끝낼_때_한_번_알린다(rec):
    r = rec().press().release()
    for button in ("x", "x2", "x"):
        r.press(button, at=(300, 300)).release(button)
    assert r.finish() == ["left"]
    assert len([m for m in r.said if "옆 버튼" in m]) == 1
    plain = rec().press().release()
    plain.finish()
    assert not [m for m in plain.said if "옆 버튼" in m]


def test_멈춘_동안_누른_옆_단추는_알리지_않는다(rec):
    r = rec().press().release().pause().press("x").release("x").pause()
    r.finish()
    assert not [m for m in r.said if "옆 버튼" in m]


# ── 7-가3: Ctrl·Shift를 마우스보다 먼저 뗀 클릭 ──────────────────────────
@pytest.mark.parametrize("separate", [False, True])
@pytest.mark.parametrize("key", ["ctrl", "right ctrl", "shift", "alt"])
def test_먼저_뗀_키의_조합이_클릭에_남는다(rec, key, separate):
    r = rec(record_capture_key_up=separate).tap("a").down(key).press().up(key).release().tap("b")
    done = r.finish()
    assert done == ["a", key, f"{key} left", "b"]
    # 늦춘 뗌 때문에 뒤 입력까지의 시간이 늘지 않는다: 마우스를 뗀 뒤 b를 누르기까지 0.05초.
    end = r.action["buttons"].index("key_up", 2)
    assert sum(r.action["intervals"][i] for i in (end - 1, end)) == pytest.approx(0.05, abs=0.003)


def test_범위_고르기에_쓴_shift와_ctrl을_둘_다_먼저_떼도_남는다(rec):
    r = rec().down("ctrl").down("shift").press().up("shift").up("ctrl").release().tap("a")
    assert r.finish() == ["ctrl", "ctrl+shift", "ctrl+shift left", "a"]


@pytest.mark.parametrize("separate", [False, True])
def test_끌기는_예전처럼_뗀_대로_둔다(rec, separate):
    """탐색기에서 Ctrl을 떼고 놓으면 이동인데, 끝까지 누른 것으로 적으면 복사가 된다."""
    r = rec(record_capture_key_up=separate).down("ctrl").press(at=(10, 10)).up("ctrl").move(200, 200).release()
    assert r.finish() == ["ctrl", "drag"]


@pytest.mark.parametrize("between, after", [
    (lambda r: r.tap("a"), ["ctrl", "a", "left"]),
    (lambda r: r.wheel(1), ["ctrl", "scroll_up", "left"]),
    (lambda r: r.down("ctrl").up("ctrl"), ["ctrl", "ctrl", "left"]),     # 클릭 도중 다시 누른 것은 조합으로 보지 않는다
])
def test_키를_뗀_뒤_다른_입력을_하면_그_입력에는_조합이_붙지_않는다(rec, between, after):
    r = rec().down("ctrl").press().up("ctrl")
    assert between(r).release().finish() == after


def test_뗀_뒤에_누른_다른_단추에는_조합이_붙지_않는다(rec):
    r = rec().down("ctrl").press().up("ctrl").press("right").release("right").release()
    assert r.finish() == ["ctrl", "right", "left"]


def test_클릭_도중_멈추거나_끝내면_키만_남고_눌린_채가_아니다(rec):
    assert rec().down("ctrl").press().up("ctrl").pause().release().pause().down("ctrl").tap("c").up("ctrl").finish() == [
        "ctrl", "ctrl", "c+ctrl"]
    assert rec().down("ctrl").press().up("ctrl").finish() == ["ctrl"]


@pytest.mark.parametrize("separate", [False, True])
def test_무작위로_눌러도_키가_눌린_채_남지_않고_클릭의_조합이_맞다(rec, separate):
    """누름·뗌·클릭·끌기·휠·Pause·조합키·끝내기를 마구 섞는다. finish()가 눌린 채 남은 키를 찾으면 실패한다."""
    checked = 0
    for seed in range(200):
        dice, r = random.Random(seed), rec(record_capture_key_up=separate, record_capture_mouse_move=seed % 3 == 0)
        held, button, before, late, expected, plain = [], None, [], [], [], True
        for _ in range(dice.randint(5, 40)):
            roll = dice.random()
            if roll < 0.35 and len(held) < 3:
                key = dice.choice([k for k in ("ctrl", "right ctrl", "shift", "alt", "a", "1") if k not in held])
                r.down(key)
                held.append(key)
                before, late = [k for k in before if k != key], []
            elif roll < 0.6 and held:
                key = held.pop(dice.randrange(len(held)))
                r.up(key)
                if button and key in before and key not in ("a", "1"):
                    late.append(key)            # 클릭보다 먼저 뗀 조합 키
            elif roll < 0.85 and button is None:
                button, before, late = dice.choice(["left", "right"]), list(held), []
                r.press(button)
            elif roll < 0.85:
                r.release(button)
                expected.append((sorted(held + late), button))
                button, late = None, []
            elif roll < 0.9:
                r.wheel(dice.choice([1, -1]))
                late = []
            elif roll < 0.94 and button:
                r.move(r.pos[0] + 40, r.pos[1])
                plain = False
            elif roll < 0.98:
                r.pause()
                plain = False
            elif not {"ctrl", "right ctrl", "alt"} & set(held):
                r.combo()
                plain = False
        done = r.finish()
        if plain:                               # 끌기·멈춤이 없던 녹화는 클릭마다 조합까지 견준다
            real = {"!": "1", "A": "a"}
            clicks = [(sorted(real.get(k, k) for k in " ".join(d.split()[:-1]).split("+") if k), d.split()[-1])
                      for d in done if d.split()[-1] in ("left", "right")]
            assert clicks == expected, seed
            checked += len(clicks)
    assert checked > 50


# ── 7-가1: Pause로 멈춘 시간 ─────────────────────────────────────────────
def test_멈춘_시간은_대기로_남지_않고_사진을_찾는_시각은_그대로다(rec):
    r = rec().press().release().wait(1).pause().wait(120).pause().press().release()
    r.wait(2).pause().wait(60).pause().down("ctrl").press().up("ctrl").release().tap("a")
    assert r.finish() == ["left", "left", "ctrl", "ctrl left", "a"]
    assert r.action["intervals"][0] == pytest.approx(1.1, abs=0.01)
    assert r.action["intervals"][1] == pytest.approx(2.1, abs=0.01)
    assert sum(r.action["intervals"][:-1]) + sum(r.action["durations"]) / 1000 == pytest.approx(3.55, abs=0.02)
    assert [item["t"] for item in r.timeline][:3] == pytest.approx([0, 1.15, 3.3], abs=0.01)
    assert r.steps[1]["timestamp"] - r.steps[0]["timestamp"] == pytest.approx(121.2, abs=0.01)


def test_멈추지_않은_녹화의_간격은_예전과_같다(rec):
    r = rec().press().release().wait(1).tap("a")
    r.finish()
    assert all("at" not in step for step in r.steps)
    assert r.action["intervals"][0] == pytest.approx(1.05, abs=0.001)


# ── 6-3: 검토 창에서 앞부분의 한/영을 뺐을 때 ────────────────────────────
@pytest.mark.parametrize("separate", [False, True])
@pytest.mark.parametrize("drop_keys, expected", [
    ((), False),                            # 아무것도 안 뺌
    (("a", "hangul"), True),                # 'a 한/영'을 빼면 한글 상태에서 시작한다
    (("a", "hangul", "b", "hangul2"), False),   # 두 번 바꾼 것을 다 빼면 처음 그대로
    (("hangul",), False),                   # 가운데 한/영만 뺀 것은 사용자의 뜻이다
])
def test_앞에서_뺀_한영만큼_시작_상태가_뒤집힌다(rec, separate, drop_keys, expected):
    SCAN["hangul"] = 114
    r = rec(record_capture_key_up=separate).tap("a").tap("hangul").tap("b").tap("hangul").tap("c")
    r.wait(0.05).e.stop_recording()
    order, seen = [], {}
    for step in r.e._pending_record_steps:
        if step["type"] != "key_up":
            seen[step["key"]] = seen.get(step["key"], 0) + 1
        order.append(step["key"] + ("2" if seen[step["key"]] == 2 else ""))
    aid = r.e.commit_recording([i for i, key in enumerate(order) if key in drop_keys])
    assert r.e.actions[aid]["ime_hangul"] is expected


# ── 6-1: '창 안에서' 창이 최소화돼 있을 때 ──────────────────────────────
@pytest.mark.parametrize("minimized, origin", [(True, None), (False, (100, 50))])
def test_최소화된_창은_녹화의_기준이_되지_않는다(monkeypatch, minimized, origin):
    said = []
    e = MacroEngine(update_status_callback=said.append)
    e.cycles = [{"name": "사이클1", "actions": [], "window_binding": {"enabled": True, "title": "메모장"}}]
    e.current_cycle_idx = 0
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda _wb: [{"hwnd": 7, "title": "메모장"}])
    monkeypatch.setattr(window_utils, "is_minimized", lambda _hwnd: minimized)
    monkeypatch.setattr(window_utils, "get_client_rect_on_screen",
                        lambda _hwnd: (-32000, -32000, -32000, -32000) if minimized else (100, 50, 900, 650))
    assert e._current_cycle_record_origin() == origin
    assert bool([m for m in said if "최소화돼" in m]) is minimized


def test_멈췄다_이어도_장면_사진과_검토_화면의_시각이_맞는다(tmp_path, monkeypatch):
    """장면 사진의 시계는 멈춘 시간을 세지 않는다. 검토 화면이 하나의 기준(zero)으로 둘을 맞추므로 같은 만큼 흘러야 한다."""
    import time
    from types import SimpleNamespace
    from PIL import Image
    from backend import recording_media as media
    from backend.recording_video_store import Store

    layout = (("one", 91, (0, 0, 100, 80)),)
    shade = iter(range(0, 250))
    monkeypatch.setattr(media, "displays", lambda: layout)
    monkeypatch.setattr("backend.screen_capture.grab_screen",
                        lambda box: (Image.new("RGB", (100, 80), (next(shade), 0, 0)), box[:2]))
    monkeypatch.setattr(mouse, "get_position", lambda: (50, 40))
    overlay = SimpleNamespace(is_running=True, thread=SimpleNamespace(is_alive=lambda: True),
                              confirm_prompt=lambda *_: None, set_prompt=lambda *_: None)
    store = Store(tmp_path / "recording_video")
    library = media.Library()
    monkeypatch.setattr(media, "library", library)
    e = MacroEngine(update_status_callback=lambda _m: None)
    e.record_click_snaps = False
    e.is_recording, e.recording_started_at = True, time.monotonic()
    e._scene_capture = capture = media.Photos(store, layout, 0, overlay)
    capture.resume()

    def click():
        time.sleep(0.15)
        frames = len(capture.frames)
        for kind in ("down", "up"):
            e._on_mouse_recorded_event(mouse.ButtonEvent(kind, "left", time.time()))
        end = time.monotonic() + 2
        while len(capture.frames) <= frames and time.monotonic() < end:
            time.sleep(0.005)

    click()
    for away in (0.7, 0.4):
        e.toggle_recording_pause()
        time.sleep(away)
        e.toggle_recording_pause()
        click()
    e.stop_recording()
    seconds = [item["t"] for item in e.get_pending_record_timeline()]
    key, marks, _ends = library.pending
    # 표시는 누르기 직전 사진이고, 누르자마자 다음 사진을 찍는다.
    after = [store.read(key)["times"][mark + 1] / 1000 for mark in marks]
    store.close()
    assert [b - after[0] for b in after] == pytest.approx(seconds, abs=0.2)
    assert seconds[-1] < 1.0


@pytest.mark.parametrize("separate", [False, True])
def test_누르고_있는_다른_키의_자동_반복은_늦춘_뗌을_풀지_않는다(monkeypatch, separate):
    def clicked(repeat):
        r = Rec(monkeypatch, record_capture_key_up=separate).down("ctrl").down("shift").press().up("ctrl")
        if repeat:
            r.down("shift", 0.03)
        return [done for done in r.release().up("shift").finish() if "left" in str(done)]
    assert clicked(True) == clicked(False)
    assert "ctrl" in str(clicked(True))


def test_RUNNIVE_창에_친_글자는_녹화하지_않는다(monkeypatch):
    """클릭만 빼면 그 글자가 재생할 때 앞서 누른 다른 프로그램에 들어간다."""
    r = Rec(monkeypatch)
    front = [False]
    r.e.own_window_cover_callback = lambda x=None, y=None: front[0] if x is None else x > 900
    r.press(at=(10, 10)).release()
    front[0] = True
    r.press(at=(950, 30)).release().tap("p").tap("s")
    front[0] = False
    r.press(at=(20, 20)).release().tap("a").finish()
    assert [s.get("key") or s["type"] for s in r.steps] == ["left", "left", "a"]


def test_본_창에_끼운_브라우저에_친_글자는_녹화한다(monkeypatch):
    r = Rec(monkeypatch)
    r.e.own_window_cover_callback = lambda x=None, y=None: x is None       # 맨 앞은 본 창이지만 누른 곳은 브라우저 칸
    r.press(at=(10, 10)).release().tap("a").finish()
    assert [s.get("key") or s["type"] for s in r.steps] == ["left", "a"]
