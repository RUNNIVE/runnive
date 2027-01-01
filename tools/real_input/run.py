# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실제 입력 시험 - 진짜 Windows 신호를 앱으로 녹화하고 재생해, 다른 프로세스의 창이 같은 것을 받았는지 견준다.

단위 시험은 "B가 들어왔다"고 앱에 알려 주고 그다음을 본다. 그래서 음량 키가 진짜로 'B'로 들어오는 것도, 대문자 'B'가
음량 키로 나가는 것도 5,600개 시험이 모두 못 잡았다(2026-12-25). 여기서는 키 번호를 Windows에 직접 보내고(앱이 쓰는
keyboard·pyautogui를 거치지 않는다), 채점은 target.py가 받은 것으로만 한다.

도는 동안 마우스와 키보드를 쓴다. 사람이 키나 단추를 누르면 바로 그만둔다.
    python tools/real_input/run.py                 전부
    python tools/real_input/run.py --only 대문자   이름에 그 글이 든 것만
    python tools/real_input/run.py --list          목록만(입력을 보내지 않는다)
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as w

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WORK = tempfile.mkdtemp(prefix="runnive-real-input-")
os.makedirs(os.path.join(WORK, "saves"))
open(os.path.join(WORK, "saves", "keep.txt"), "w").close()
os.environ["ORNEL_DATA_DIR"] = WORK             # 쓰는 사람의 매크로·설정을 건드리지 않는다
sys.path.insert(0, ROOT)

user32 = ctypes.windll.user32
user32.GetForegroundWindow.restype = w.HWND


class Aborted(Exception):
    pass


# ── Windows에 직접 보내기 ──────────────────────────────────────────
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", INPUTUNION)]


def emit(item):
    if user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT)) != 1:
        raise Aborted("Windows가 입력을 차단했습니다(화면 잠금?)")


ROWS = {0x02: "1234567890-=", 0x10: "qwertyuiop[]", 0x1E: "asdfghjkl;'`", 0x2B: "\\zxcvbnm,./"}
SCAN = {ch: start + i for start, row in ROWS.items() for i, ch in enumerate(row)}
SCAN.update({
    "esc": 0x01, "backspace": 0x0E, "tab": 0x0F, "enter": 0x1C, "ctrl": 0x1D, "shift": 0x2A, "rshift": 0x36, "alt": 0x38,
    "numlock": 0x45, "space": 0x39, "caps": 0x3A, "rctrl": 0xE01D, "hangul": 0xE038, "up": 0xE048, "down": 0xE050, "left": 0xE04B, "right": 0xE04D,
    "home": 0xE047, "end": 0xE04F, "pgup": 0xE049, "pgdn": 0xE051, "ins": 0xE052, "del": 0xE053,
    "volup": 0xE030, "voldown": 0xE02E, "mute": 0xE020, "num*": 0x37, "num-": 0x4A, "num+": 0x4E, "num.": 0x53, "num/": 0xE035,
    "num0": 0x52, "num1": 0x4F, "num2": 0x50, "num3": 0x51, "num4": 0x4B, "num5": 0x4C, "num6": 0x4D, "num7": 0x47, "num8": 0x48,
    "num9": 0x49, **{f"f{i}": 0x3A + i for i in range(1, 7)}, "f11": 0x57, "f12": 0x58,
})
SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?~', "1234567890-=[]\\;',./`"))


class Hand:
    """사람 손 흉내. guard()는 보낼 때마다 채점 창이 맨 앞인지, 사람이 끼어들지 않았는지 본다."""

    def __init__(self, guard):
        self.guard, self.down_keys, self.held_buttons = guard, [], []

    def key(self, name, up=False):
        if not up:
            self.guard()
        scan = SCAN[name]
        item = INPUT(1)
        item.u.ki = KEYBDINPUT(0, scan & 0xFF, 0x8 | (0x1 if scan > 0xFF else 0) | (0x2 if up else 0), 0, 0)
        emit(item)
        (self.down_keys.remove if up else self.down_keys.append)(name)

    def tap(self, name, hold=0.03, gap=0.04):
        self.key(name)
        time.sleep(hold)
        self.key(name, True)
        time.sleep(gap)

    def combo(self, *names):
        for name in names:
            self.key(name)
            time.sleep(0.03)
        for name in reversed(names):
            self.key(name, True)
            time.sleep(0.03)
        time.sleep(0.04)

    def type(self, text, gap=0.04):
        for ch in text:
            base = SHIFTED.get(ch, ch.lower())
            if ch == " ":
                self.tap("space", gap=gap)
            elif ch == "\n":
                self.tap("enter", gap=gap)
            elif base != ch:
                self.key("shift")
                time.sleep(0.02)
                self.tap(base, gap=0.02)
                self.key("shift", True)
                time.sleep(gap)
            else:
                self.tap(base, gap=gap)

    def mouse(self, flags, data=0, x=0, y=0):
        item = INPUT(0)
        item.u.mi = MOUSEINPUT(x, y, data & 0xFFFFFFFF, flags, 0, 0)
        emit(item)

    def move(self, x, y):
        left, top, width, height = (user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        self.mouse(0xC001, 0, ((x - left) * 65536 + 32768) // width, ((y - top) * 65536 + 32768) // height)

    def button(self, name="left", up=False, first=False):
        if not up and not first:
            self.guard()
        self.mouse({"left": (2, 4), "right": (8, 16), "middle": (32, 64)}[name][up])
        (self.held_buttons.remove if up else self.held_buttons.append)(name)

    def click(self, x, y, name="left", hold=0.05, gap=0.12, first=False):
        self.move(x, y)
        time.sleep(0.05)
        self.button(name, first=first)
        time.sleep(hold)
        self.button(name, True)
        time.sleep(gap)

    def drag(self, points, name="left", step=0.012, settle=0.08):
        self.move(*points[0])
        time.sleep(0.08)
        self.button(name)
        time.sleep(settle)
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            count = max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / 8))
            for i in range(1, count + 1):
                self.move(round(x0 + (x1 - x0) * i / count), round(y0 + (y1 - y0) * i / count))
                time.sleep(step)
        time.sleep(settle)
        self.button(name, True)
        time.sleep(0.15)

    def wheel(self, notches, gap=0.08):
        for _ in range(abs(notches)):
            self.guard()
            self.mouse(0x800, 120 if notches > 0 else -120)
            time.sleep(gap)

    def let_go(self):
        for name in reversed(list(self.down_keys)):
            self.key(name, True)
        for name in list(self.held_buttons):
            self.button(name, True)
        for name, vk in (("shift", 0xA0), ("rshift", 0xA1), ("ctrl", 0xA2), ("rctrl", 0xA3), ("alt", 0xA4)):
            if not user32.GetAsyncKeyState(vk) & 0x8000:
                continue                # 재생이 놓지 않고 간 키만 놓는다
            item = INPUT(1)
            item.u.ki = KEYBDINPUT(0, SCAN[name] & 0xFF, 0x8 | 0x2 | (0x1 if SCAN[name] > 0xFF else 0), 0, 0)
            emit(item)


# ── 해 볼 일 ────────────────────────────────────────────────────────
CASES = []


def case(name, **options):
    def keep(func):
        CASES.append((name, func, options))
        return func
    return keep


LETTERS = "abcdefghijklmnopqrstuvwxyz"


def typing(name, act, **options):
    """첫 칸을 누르고 친다. 사람이 하는 순서 그대로라 클릭 확인도 함께 지난다."""
    def run(h, p):
        h.click(*p(300, 60), first=True)
        time.sleep(0.15)
        act(h)
    CASES.append((name, run, options))


typing("소문자", lambda h: h.type(LETTERS))
typing("대문자 - 텍스트마다 Shift", lambda h: h.type(LETTERS.upper()))


def shift_held(h):
    h.key("shift")
    time.sleep(0.05)
    for c in LETTERS:
        h.tap(c)
    h.key("shift", True)


typing("대문자 - Shift를 누른 채", shift_held)


def caps(h):
    h.tap("caps")
    h.type("abc")
    h.tap("caps")
    h.type("def")


typing("Caps Lock으로 대문자", caps)
typing("Caps Lock을 켜 둔 채 녹화", lambda h: h.type("bcd"), caps_before=True)
typing("오른쪽 Shift", lambda h: [(h.key("rshift"), time.sleep(.02), h.tap(c), h.key("rshift", True), time.sleep(.04)) for c in "bdm1"])
typing("숫자와 기호", lambda h: h.type("1234567890-=[]\\;',./`!@#$%^&*()_+{}|:\"<>?~"))
typing("띄어쓰기·줄바꿈·지우개", lambda h: (h.type("ab cd\nefg"), h.tap("backspace"), h.type("h")))


def arrows(h):
    h.type("abcdef")
    for k in ("home", "del", "right", "right", "backspace", "end"):
        h.tap(k)
    h.type("x")
    for k in ("left", "left"):
        h.tap(k)
    h.type("y\nsecond")
    for k in ("up", "home"):
        h.tap(k)
    h.type("z")


typing("방향키·Home·End·Delete", arrows)


def select(h):
    h.type("one two three")
    h.combo("shift", "left")
    h.combo("shift", "left")
    h.type("X")
    h.combo("ctrl", "shift", "left")
    h.type("Y")
    h.combo("shift", "home")
    h.tap("del")
    h.type("end")


typing("Shift·Ctrl로 글 선택", select)
def numpad(h):
    for c in "1234567890.+-*/":
        h.tap("num" + c)


# 앱은 숫자판의 1과 글자판의 1을 가리지 않는다(글은 같다). 그래서 여기서는 같은 키로 보고 글과 순서만 채점한다.
typing("숫자판", numpad, numpad=True)
typing("숫자판 - Num Lock을 켜고", numpad, numpad=True, num_lock=True, expect="1234567890.+-*/")
typing("F1~F6·F11·F12", lambda h: [h.tap(k) for k in ("f1", "f2", "f3", "f4", "f5", "f6", "f11", "f12")])
typing("Ctrl 조합", lambda h: [h.combo("ctrl", c) for c in "abcdfgjmpqsvxz"])
typing("Ctrl+Shift 조합", lambda h: [h.combo("ctrl", "shift", c) for c in "bcdfv"])
typing("Alt 조합", lambda h: [h.combo("alt", c) for c in "fdb"])
typing("음량·음소거 키", lambda h: [h.tap(k) for k in ("voldown", "volup", "mute", "mute")])


def rollover_safe(h):
    """앞 글자를 떼기 전에 다음 글자를 누른다(빠르게 치는 사람)."""
    keys = list("bigquickfoxjmp")
    h.key(keys[0])
    for before, now in zip(keys, keys[1:]):
        time.sleep(0.03)
        h.key(now)
        time.sleep(0.02)
        h.key(before, True)
    time.sleep(0.03)
    h.key(keys[-1], True)


typing("빠르게 겹쳐 치기", rollover_safe)


def shift_first(h):
    """기호를 치고 Shift를 글자보다 먼저 뗀다."""
    for base in "1b/":
        h.key("shift")
        time.sleep(.02)
        h.key(base)
        time.sleep(.02)
        h.key("shift", True)
        time.sleep(.02)
        h.key(base, True)
        time.sleep(.04)
    h.type("end")


typing("Shift를 먼저 떼기", shift_first)
typing("아주 빠르게 치기", lambda h: h.type("the quick brown fox", gap=0.005))


def hold(h, name, seconds):
    h.key(name)
    time.sleep(0.4)
    end = time.perf_counter() + seconds - 0.4
    while time.perf_counter() < end:        # 진짜 키보드는 누르고 있으면 누름을 되풀이해 보낸다
        h.key(name)
        h.down_keys.pop()
        time.sleep(0.033)
    h.key(name, True)


typing("지우개를 누르고 있기", lambda h: (h.type("abcdefghijklmnop"), hold(h, "backspace", 0.65), h.type("x")), repeats=True)
typing("텍스트를 누르고 있기", lambda h: hold(h, "a", 0.6), repeats=True)


def hangul(h):
    h.tap("hangul")
    time.sleep(.1)
    h.type("dkssudgktpdy")          # 안녕하세요
    h.type("Rkcl")                  # 까치(Shift+R)
    h.tap("space")
    h.tap("hangul")
    time.sleep(.1)
    h.type("ok BCD")


typing("한글과 영어 섞기", hangul)
typing("영어로 녹화하고 한글 상태에서 재생", lambda h: h.type("abc"), hangul_before_replay=True)
typing("한글로 녹화하고 영어 상태에서 재생", lambda h: h.type("dkssudgktpdy"), hangul_before_record=True,
       expect="안녕하세요")
typing("한글로 녹화하고 한글 상태에서 재생", lambda h: h.type("dkssudgktpdy"), hangul_before_record=True,
       hangul_before_replay=True, expect="안녕하세요")


@case("여러 곳 클릭")
def clicks(h, p):
    for i, at in enumerate(((60, 300), (1000, 300), (500, 450), (61, 640), (1040, 640))):
        h.click(*p(*at), first=i == 0)


@case("오른쪽·가운데 버튼")
def other_buttons(h, p):
    h.click(*p(300, 400), first=True)
    h.click(*p(420, 400), "right")
    h.click(*p(540, 400), "middle")


@case("더블클릭과 빠른 클릭")
def fast_clicks(h, p):
    h.click(*p(300, 400), hold=.03, gap=.06, first=True)
    h.click(*p(300, 400), hold=.03, gap=.7)
    for _ in range(6):
        h.click(*p(600, 500), hold=.02, gap=.03)


@case("길게 누르기")
def long_press(h, p):
    h.click(*p(300, 400), hold=.9, first=True)


@case("끌기", known_split="분할하면 시작과 끝을 연결하는 직선이 된다(도움말에 적음)")
def drags(h, p):
    h.click(*p(80, 640), first=True)
    h.drag([p(200, 300), p(700, 520)])
    h.drag([p(300, 600), p(500, 320), p(800, 600)])


@case("짧고 빠른 끌기")
def short_drag(h, p):
    h.click(*p(80, 640), first=True)
    h.drag([p(400, 400), p(425, 400)], step=.004, settle=.02)


@case("누르자마자 이동")
def flick(h, p):
    h.click(*p(80, 640), first=True)
    for x in (300, 500, 700):
        h.move(*p(x, 400))
        time.sleep(.05)
        h.button()
        time.sleep(.03)
        h.button(up=True)
        h.move(*p(x + 90, 480))
        time.sleep(.15)


@case("휠")
def wheels(h, p):
    h.click(*p(500, 400), first=True)
    h.wheel(3)
    h.wheel(-5, gap=.02)
    h.move(*p(700, 600))
    time.sleep(.1)
    h.wheel(-2)


@case("Ctrl·Shift 누르고 클릭")
def modified_clicks(h, p):
    h.click(*p(80, 640), first=True)
    for name in ("ctrl", "shift"):
        h.key(name)
        time.sleep(.05)
        for x in (300, 450, 600):
            h.click(*p(x, 400))
        h.key(name, True)
        time.sleep(.1)


@case("Ctrl을 버튼보다 먼저 떼기", known="버튼을 뗄 때까지 Ctrl을 눌러 둔다(일부러)")
def ctrl_first(h, p):       # 뗌은 일부러 클릭 뒤로 미룬다 - 미루지 않으면 Ctrl+클릭으로 받지 않는 프로그램이 있다
    h.click(*p(80, 640), first=True)
    h.move(*p(400, 400))
    h.key("ctrl")
    time.sleep(.05)
    h.button()
    time.sleep(.04)
    h.key("ctrl", True)
    time.sleep(.03)
    h.button(up=True)
    time.sleep(.1)


@case("Ctrl 누르고 휠")
def ctrl_wheel(h, p):
    h.click(*p(500, 400), first=True)
    h.key("ctrl")
    time.sleep(.05)
    h.wheel(2)
    h.key("ctrl", True)


@case("두 칸을 오가며 사용")
def form(h, p):
    h.click(*p(300, 60), first=True)
    h.type("Big Duck")
    h.click(*p(300, 175))
    h.type("Pass_123!")
    h.click(*p(300, 60))
    h.tap("end")
    h.type(" Jump")


@case("오른쪽 버튼으로 끌기", known="오른쪽·가운데 버튼으로 끄는 동작은 아직 못 한다")
def right_drag(h, p):
    h.click(*p(80, 640), first=True)
    h.drag([p(300, 400), p(500, 500)], "right")


# ── 견주기 ──────────────────────────────────────────────────────────
VK = {0xA0: 0x10, 0xA1: 0x10, 0xA2: 0x11, 0xA3: 0x11, 0xA4: 0x12, 0xA5: 0x12}


NUMPAD = {**{0x60 + n: 0x30 + n for n in range(10)}, 0x6A: 0x38, 0x6B: 0xBB, 0x6D: 0xBD, 0x6E: 0xBE, 0x6F: 0xBF}


def compare(want, got, options):
    """처음 받은 것과 재생 때 받은 것의 다른 점 → ([틀린 것], [느린 것])."""
    wrong, slow = [], []
    for i, (a, b) in enumerate(zip(want["text"], got["text"])):
        if a != b:
            wrong.append(f"{i + 1}번 칸의 글: {a!r} → {b!r}")

    def keys(log):
        if options.get("numpad"):
            return [(e["act"], NUMPAD.get(e["vk"], e["vk"]), False) for e in log["events"] if e["kind"] == "key" and e["vk"] != 0x90]
        return [(e["act"], VK.get(e["vk"], e["vk"]), e["ext"] and e["vk"] not in (0x11, 0x15, 0xE5))
                for e in log["events"] if e["kind"] == "key" and not e["repeat"] and e["vk"] != 0x14]

    def show(item):
        return "없음" if item is None else f"{'누름' if item[0] == 'down' else '뗌'} 0x{item[1]:02X}{'(확장)' if item[2] else ''}" + (f"({chr(item[1])})" if 0x30 <= item[1] <= 0x5A else "")
    a, b = keys(want), keys(got)
    if len(b) == len(a) + 2 and [k[1] for k in b[:2]] == [0xE5, 0x15]:
        b = b[2:]       # 앱이 첫 키를 치기 전에 한/영을 맞추며 누른 것
    if a != b:
        at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        wrong.append(f"키 {len(a)}개 → {len(b)}개, {at + 1}번째부터 다름: "
                     f"{show(a[at] if at < len(a) else None)} → {show(b[at] if at < len(b) else None)}")

    def buttons(log):
        return [e for e in log["events"] if e["kind"] in ("mouse", "wheel")]

    def tell(e):
        if e is None:
            return "없음"
        what = f"{e['button']} {e['act']}" if e["kind"] == "mouse" else f"휠 {e['delta']}"
        return f"{what} ({e['x']},{e['y']})" + "".join("+" + m for m in ("ctrl", "shift") if e[m])
    a, b = buttons(want), buttons(got)
    for i in range(max(len(a), len(b))):
        x, y = (seq[i] if i < len(seq) else None for seq in (a, b))
        same = x and y and all(x.get(k) == y.get(k) for k in ("kind", "button", "act", "delta", "ctrl", "shift")) \
            and abs(x["x"] - y["x"]) <= 2 and abs(x["y"] - y["y"]) <= 2
        if not same:
            wrong.append(f"마우스 {len(a)}개 → {len(b)}개, {i + 1}번째부터 다름: {tell(x)} → {tell(y)}")
            break

    paths = [[(e["x"], e["y"]) for e in log["events"] if e["kind"] == "path"] for log in (want, got)]
    if len(paths[0]) > 4:
        far = max((min(((x - u) ** 2 + (y - v) ** 2) ** .5 for u, v in paths[1]) if paths[1] else 9999) for x, y in paths[0])
        if far > 25:
            wrong.append(f"끈 길이 {far:.0f}픽셀까지 벗어남")

    times = [[e["t"] for e in log["events"] if e["kind"] in ("key", "mouse", "wheel") and not e.get("repeat")
              and e.get("vk") not in (0x14, 0x90)] for log in (want, got)]
    if len(times[0]) == len(times[1]) > 1:
        lengths = [t[-1] - t[0] for t in times]
        if abs(lengths[1] - lengths[0]) > max(.4, lengths[0] * .15):
            slow.append(f"걸린 시간 {lengths[0]:.2f}초 → {lengths[1]:.2f}초")
    return wrong, slow


# ── 녹화하고 재생하기 ───────────────────────────────────────────────
class Bench:
    def __init__(self):
        self.python = sys.executable
        self.target = subprocess.Popen([self.python, "-X", "utf8", os.path.join(HERE, "target.py")], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, encoding="utf-8", bufsize=1)
        self.place = json.loads(self.target.stdout.readline())
        self.hwnd = self.place["hwnd"]
        self.hand = Hand(self.guard)
        self.num_at_start = self.ask("num")     # 끝나면 처음 상태로 돌려놓는다
        import keyboard._winkeyboard as winkb
        # keyboard는 'Alt를 누른 동안 프로그램이 보낸 키'를 버린다. 진짜 키보드에는 그 표시가 없으므로 시험에서만 끈다.
        winkb.LLKHF_INJECTED = 0x4000
        import macro_core
        import script_format
        import window_utils
        self.core, self.script, self.windows = macro_core, script_format, window_utils

    def p(self, x, y):
        return self.place["x"] + x, self.place["y"] + y

    def ask(self, line):
        self.target.stdin.write(line + "\n")
        self.target.stdin.flush()
        answer = self.target.stdout.readline()
        if not answer.startswith("ok"):
            raise Aborted("채점 창이 닫혔습니다")
        return answer.strip().endswith(" 1")

    def dump(self):
        path = os.path.join(WORK, "log.json")
        self.ask("dump " + path)
        with open(path, encoding="utf-8") as handle:
            log = json.load(handle)
        if any(h != "move" for h in log["human"]):
            raise Aborted("사용자가 키나 마우스 버튼을 눌러 취소합니다")
        log["moved"] = len(log["human"])
        return log

    def guard(self):
        if user32.GetForegroundWindow() != self.hwnd:
            raise Aborted("채점 창이 맨 앞이 아니라 취소합니다")

    def ready(self, hangul=False, caps=False, num=False):
        self.hand.let_go()
        if user32.GetForegroundWindow() != self.hwnd:
            self.hand.click(*self.p(1085, 400), first=True)
            self.guard()
        self.caps(False)
        self.hand.click(*self.p(1085, 400), first=True)     # 조합하던 한글을 끝낸다 - 조합 중에 칸을 비우면 다음 글자가 깨진다
        time.sleep(.2)
        self.ask("reset")
        user32.SetCursorPos(*self.p(1100, 250))
        if bool(self.windows.ime_hangul(self.hwnd)) != hangul:      # 명령으로 바꾸면 새 창에서는 말로만 바뀐다
            self.hand.tap("hangul", gap=.1)
        self.caps(caps)
        self.num(num)
        time.sleep(.25)
        self.ask("clear")       # 준비하며 누른 것은 채점하지 않는다

    def caps(self, wanted):
        if self.ask("caps") != wanted:
            self.hand.tap("caps", gap=.1)

    def num(self, wanted):
        if self.ask("num") != wanted:
            self.hand.tap("numlock", gap=.1)

    def engine(self, notes):
        engine = self.core.MacroEngine()
        engine.update_status = notes.append
        return engine

    def record(self, act, options, notes):
        self.ready(options.get("hangul_before_record", False), options.get("caps_before", False), options.get("num_lock", False))
        engine = self.engine(notes)
        if not engine.start_recording():
            raise Aborted("녹화를 시작하지 못했습니다: " + " / ".join(notes[-2:]))
        time.sleep(.5)
        try:
            act(self.hand, self.p)
            time.sleep(.35)
        finally:
            self.hand.let_go()
            time.sleep(.1)
            engine.stop_recording()
        want = self.dump()
        if options.get("expect") and want["text"][0] != options["expect"]:
            raise Aborted(f"준비가 안 된 시험입니다 - {options['expect']!r}가 들어가야 하는데 {want['text'][0]!r}")
        engine.commit_recording()
        engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
        engine.global_loop_mode, engine.global_loop_count = "count", 1
        engine.use_antiban = False          # 자리를 몇 픽셀 흔드는 설정 - 켜 두면 견줄 수 없다
        for cycle in engine.cycles:
            cycle["loop_mode"] = "once"
        path = os.path.join(WORK, "recorded.json")
        engine.save_to_file(path)
        return want, path

    def variants(self, path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        yield "그대로", path
        text = self.script.generate_script(data, assets_dir=WORK)
        data = self.script.parse_script(text, assets_dir=WORK)
        ams = os.path.join(WORK, "from_ams.json")
        with open(ams, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, default=str)
        yield "글(.ams)로", ams
        engine = self.engine([])
        engine.load_from_file(path)
        at = next((c, s) for c, cycle in enumerate(engine.cycles) for s, step in enumerate(cycle["actions"])
                  if engine.actions.get(step.get("action_id"), {}).get("type") == "record")
        engine.split_record_action(*at)
        split = os.path.join(WORK, "split.json")
        engine.save_to_file(split)
        yield "분할해서", split

    def replay(self, path, options, notes):
        self.ready(options.get("hangul_before_replay", False), num=options.get("num_lock", False))
        engine = self.engine(notes)
        engine.load_from_file(path)
        if not engine.start_macro():
            return None
        start, away = time.perf_counter(), 0
        while engine.is_running or (engine.macro_thread and engine.macro_thread.is_alive()):
            time.sleep(.03)
            outside = user32.GetForegroundWindow() != self.hwnd
            away = away + 1 if outside else 0
            if away > 20 or time.perf_counter() - start > 45:
                engine.stop_macro()
                engine.macro_thread.join(5)
                raise Aborted(("재생 중 다른 창이 앞으로 나와" if away > 20 else "재생이 45초 안에 끝나지 않아") + " 취소합니다: " + " / ".join(notes[-3:]))
        time.sleep(.25)
        got = self.dump()
        self.hand.let_go()
        return got

    def close(self):
        self.hand.let_go()
        try:
            if user32.GetForegroundWindow() == self.hwnd:
                self.caps(False)
                self.num(self.num_at_start)
            self.target.stdin.write("quit\n")
            self.target.stdin.flush()
            self.target.wait(3)
        except Exception:
            self.target.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--out", default=os.path.join(WORK, "result.json"))
    args = parser.parse_args()
    chosen = [c for c in CASES if not args.only or any(word in c[0] for word in args.only)]
    if args.list:
        print("\n".join(name for name, _f, _o in chosen))
        return 0
    results, bad = [], 0
    bench = Bench()
    started = time.perf_counter()
    try:
        for name, act, options in chosen:
            notes = []
            want, path = bench.record(act, options, notes)
            for how, file in bench.variants(path):
                said = []
                got = bench.replay(file, options, said)
                wrong, slow = (["재생을 시작하지 못함: " + " / ".join(said[-1:])], []) if got is None else compare(want, got, options)
                if wrong:
                    wrong += [n for n in said if any(word in n for word in ("⚠", "못", "실패", "않"))][:3]
                known = options.get("known") or (how == "분할해서" and options.get("known_split")) or None
                bad += bool(wrong) and not known
                results.append({"case": name, "how": how, "wrong": wrong, "slow": slow, "known": known, "want": want, "got": got})
                print((("속도" if slow else "통과") if not wrong else "알려진 한계" if known else "실패") + f"  {name} / {how}", flush=True)
                for line in wrong + slow:
                    print("        " + str(line)[:260], flush=True)
    except Aborted as stop:
        print("취소함:", stop, flush=True)
        bad += 1
    finally:
        bench.close()
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(results, handle, ensure_ascii=False)
    print(f"{len(results)}번 재생 중 실패 {sum(bool(r['wrong']) and not r['known'] for r in results)}번, "
          f"{time.perf_counter() - started:.0f}초. 자세한 기록: {args.out}")
    return 1 if bad else 0


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    sys.exit(main())
