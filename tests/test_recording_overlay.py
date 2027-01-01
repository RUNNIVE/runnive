# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화 중에 뜨는 표시 오버레이.

두 가지를 지킨다:
  ① 표시는 **모든 모니터**에 찍혀야 한다. 녹화 중에는 그 번호 표시가 "방금 것이
     잡혔다"를 알리는 유일한 수단이라, 안 보이면 사용자는 녹화가 고장 난 줄 안다.
  ② 닫을 때 프로세스를 죽이면 안 된다. 앱은 녹화를 시작할 때마다 이 창을 새로
     만들고 끝낼 때 닫으므로, 여기가 틀리면 **녹화 → 정지 → 다시 녹화**에서 앱이
     통째로 죽는다.
"""
import subprocess
import sys

from backend import recording_overlay


class _FakeCanvas:
    def __init__(self):
        self.ovals = []
        self.lines = []

    def delete(self, *_a):
        self.ovals.clear()
        self.lines.clear()

    def create_oval(self, x0, y0, x1, y1, **_kw):
        self.ovals.append(((x0 + x1) / 2, (y0 + y1) / 2))
        return len(self.ovals)

    def create_line(self, x1, y1, x2, y2, **_kw):
        self.lines.append((x1, y1, x2, y2))
        return len(self.lines)

    def create_text(self, *_a, **_kw):
        return 0

    def create_rectangle(self, *_a, **_kw):
        return 0

    def bbox(self, _id):
        return None

    def tag_lower(self, *_a):
        pass


class _ImmediateRoot:
    @staticmethod
    def after(_delay, fn):
        fn()


def _overlay(origin):
    """Tk를 띄우지 않고 그리기 부분만 만든다."""
    overlay = object.__new__(recording_overlay.RecordingOverlay)
    overlay.root = _ImmediateRoot()
    overlay.canvas = _FakeCanvas()
    overlay.origin = origin
    overlay.is_running = True
    overlay.action_count = 0
    return overlay


# ── ① 모든 모니터에 찍힌다 ──────────────────────────────────────────────────
def test_모니터가_한_대면_예전과_똑같다():
    overlay = _overlay((0, 0))
    overlay.add_marker(300, 400, "좌클릭")
    assert overlay.canvas.ovals == [(300, 400)], overlay.canvas.ovals


def test_왼쪽_모니터_위의_클릭도_보인다():
    """가상 화면이 (-1920, 0)에서 시작하는 배치. 예전에는 x가 음수라 캔버스 밖으로
    나가 아무것도 안 그려졌다."""
    overlay = _overlay((-1920, 0))
    overlay.add_marker(-1600, 500, "좌클릭")
    (x, y), = overlay.canvas.ovals
    assert (x, y) == (320, 500), (x, y)
    assert x >= 0, "왼쪽 모니터의 표시가 여전히 캔버스 밖입니다"


def test_주_모니터_클릭도_원점만큼_밀린다():
    overlay = _overlay((-1920, 0))
    overlay.add_marker(300, 400, "좌클릭")
    assert overlay.canvas.ovals == [(2220, 400)], overlay.canvas.ovals


def test_오른쪽_모니터_위의_클릭도_그대로_옮겨진다():
    overlay = _overlay((0, 0))
    overlay.add_marker(2500, 300, "좌클릭")
    assert overlay.canvas.ovals == [(2500, 300)]


def test_드래그_경로도_같이_옮겨진다():
    """표시만 옮기고 선을 빼먹으면 화살표가 엉뚱한 데서 시작한다."""
    overlay = _overlay((-1920, -100))
    overlay.draw_path([(-1600, 200), (-1400, 400)])
    assert overlay.canvas.lines == [(320, 300, 520, 500)], overlay.canvas.lines


def test_번호는_찍은_순서대로_올라간다():
    overlay = _overlay((-1920, 0))
    for index in range(3):
        overlay.add_marker(-1600 + index * 10, 500, "좌클릭")
    assert overlay.action_count == 3
    assert len(overlay.canvas.ovals) == 3


def test_같은_가상화면_함수를_쓴다():
    """영역 선택·좌표 표시와 서로 다른 방법으로 화면 크기를 재면 언젠가 어긋난다."""
    with open("backend/recording_overlay.py", encoding="utf-8") as handle:
        source = handle.read()
    assert "virtual_screen_rect" in source, \
        "주 모니터 크기(winfo_screenwidth)만 보고 창을 만듭니다 — 보조 모니터가 안 덮입니다."
    assert 'geometry(f"{w}x{h}+{vx}+{vy}")' in source, \
        "창을 여전히 +0+0에 놓습니다 — 원점이 음수인 배치에서 어긋납니다."


# ── ② 여러 번 열고 닫아도 앱이 죽지 않는다 ──────────────────────────────────
# **일부러 사이에 쉬지 않는다.** 예전에는 close() 뒤에 0.3초를 쉬었는데, 그 쉼이
# "앞 창이 알아서 정리됐겠지"를 빌고 있던 것이다. PC가 바쁘면 안 끝나서 이 시험이
# 가끔 실패했고(시험 묶음을 여럿 돌리던 중 실제로 죽었다), 그건 시험의 흔들림이
# 아니라 **실제 앱이 죽을 수 있다는 신호**였다 - 녹화 정지 직후 다시 녹화를 누르는
# 것이 딱 이 모양이다. 이제 close()가 끝날 때까지 기다리므로 쉼이 필요 없다.
_REPEAT_SCRIPT = """
import sys, ctypes
sys.path.insert(0, sys.argv[1])
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
from backend.recording_overlay import RecordingOverlay
for _ in range(3):
    overlay = RecordingOverlay()
    overlay.add_marker(100, 200, "좌클릭")
    끝났나 = overlay.close()
    assert 끝났나, "close()가 제한 시간 안에 못 종료했습니다"
    assert not overlay.thread.is_alive(), (
        "close()가 돌아왔는데 Tk 스레드가 살아 있습니다 - 지금 새 창을 만들면 "
        "두 Tk가 겹쳐 앱이 전체 죽습니다")
print("ok")
"""


def test_녹화를_여러_번_해도_앱이_죽지_않는다():
    """destroy는 Tcl 인터프리터를 통째로 정리하는데, 이 창은 자기 스레드에서 돌기
    때문에 그 정리가 다른 스레드와 부딪혀 Tcl이 프로세스를 **죽인다**
    ("async handler deleted by the wrong thread" - 파이썬 예외가 아니라 즉시 종료).

    실측(고치기 전): 만들고 닫기를 반복하면 두 번째에서 종료코드 3으로 죽었다.
    앱은 녹화를 시작할 때마다 이 창을 새로 만들므로 녹화 → 정지 → 다시 녹화가
    그대로 그 경우다.

    진짜 창을 띄우므로 별도 프로세스에서 돌린다 - 죽는 것을 잡아내려면 그래야 한다."""
    if sys.platform != "win32":
        return
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    completed = subprocess.run(
        [sys.executable, "-c", _REPEAT_SCRIPT, root],
        capture_output=True, text=True, timeout=180,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL
    )
    assert completed.returncode == 0, (
        f"녹화 오버레이를 3번 열고 닫으니 프로세스가 죽었습니다 "
        f"(종료코드 {completed.returncode}): {completed.stderr[-300:]}")
    assert "ok" in (completed.stdout or ""), completed.stdout


def test_닫기는_destroy가_아니라_quit이다():
    """위 시험은 진짜 창을 띄우므로 화면이 없는 환경에서는 못 돈다. 근거가 되는
    한 줄은 여기서 따로 못 박는다."""
    with open("backend/recording_overlay.py", encoding="utf-8") as handle:
        source = handle.read()
    close_body = source[source.index("    def close(self"):]
    code = "\n".join(line for line in close_body.splitlines()
                     if not line.strip().startswith(("#", '"""', "실측", "앱은")))
    assert "self.root.quit" in code, "close가 quit을 사용하지 않습니다"
    assert "self.root.destroy" not in code, \
        "close가 여전히 destroy를 사용합니다 — 두 번째 녹화에서 앱이 죽습니다"


def test_닫기는_정말_끝날_때까지_기다린다():
    """close()가 "끝내 달라"고 부탁만 하고 돌아오면, 부르는 쪽은 끝난 줄 안다.

    녹화를 정지하면 서버는 이 창을 닫고 바로 참조를 지운다. 사용자가 다시 녹화를
    누르면 새 Tk를 만드는데, 앞의 Tk가 아직 정리 중이면 Tcl이 **파이썬 예외가 아니라
    프로세스를 즉시 죽인다**(같은 파일 close()의 주석 참고). 사용자는 "녹화를 다시
    켰더니 프로그램이 사라졌다"만 겪고 이유를 알 길이 없다.

    실측(고치기 전): close() 직후 스레드가 살아 있는 일이 거의 매번이었다.
    """
    if sys.platform != "win32":
        return
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = (
        "import sys, ctypes, time\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))\n"
        "from backend.recording_overlay import RecordingOverlay\n"
        "살아있던횟수 = 0\n"
        "가장오래 = 0.0\n"
        "for _ in range(4):\n"
        "    ov = RecordingOverlay()\n"
        "    t0 = time.time()\n"
        "    ov.close()\n"
        "    가장오래 = max(가장오래, time.time() - t0)\n"
        "    if ov.thread.is_alive():\n"
        "        살아있던횟수 += 1\n"
        "print(살아있던횟수, round(가장오래 * 1000))\n")
    completed = subprocess.run(
        [sys.executable, "-c", script, root],
        capture_output=True, text=True, timeout=180,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    assert completed.returncode == 0, completed.stderr[-300:]
    살아있던횟수, 걸린ms = (int(x) for x in completed.stdout.split())
    assert 살아있던횟수 == 0, (
        "close()가 돌아왔는데 Tk 스레드가 %d번 살아 있었습니다" % 살아있던횟수)
    assert 걸린ms < 1500, (
        "닫는 데 %dms나 걸립니다 - 녹화 정지가 눈에 띄게 굼떠집니다" % 걸린ms)


def test_같은_창을_두_번_닫아도_괜찮다():
    """정지를 두 번 누르거나, 정지와 창 닫기가 겹치는 일은 흔하다."""
    if sys.platform != "win32":
        return
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = (
        "import sys, ctypes\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))\n"
        "from backend.recording_overlay import RecordingOverlay\n"
        "ov = RecordingOverlay()\n"
        "ov.close()\n"
        "ov.close()\n"
        "print('ok')\n")
    completed = subprocess.run(
        [sys.executable, "-c", script, root],
        capture_output=True, text=True, timeout=120,
        encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    assert completed.returncode == 0, completed.stderr[-300:]
    assert "ok" in completed.stdout


# ── ③ 늦게 뜬 창이 주인 없이 남지 않는다 ────────────────────────────────────
# 실측(2026-09-26): 안내문 맨 앞의 🔴 때문에 Tk가 새 창마다 이모지 대체 글꼴을 찾느라
# 1초 가까이 쓰고, 창 하나가 뜨는 데 1.1~2.7초가 걸렸다. 예전 2초 제한을 넘기면 엔진은
# "오버레이 없이 녹화"로 넘어갔는데(→ 그 녹화는 클릭 표시가 안 보임), Tk 스레드는 계속
# 돌아 조금 뒤 안내문 창을 띄웠다. 그 창은 아무도 붙잡고 있지 않아 **영영 안 닫혔다**
# - "두 번째 녹화부터 안내문이 안 사라지고 표시가 안 뜬다"의 정체다.
_ORPHAN_SCRIPT = """
import sys, ctypes, os, time
from ctypes import wintypes
sys.path.insert(0, sys.argv[1])
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
import backend.{module} as mod
Overlay = getattr(mod, "{cls}")
u = ctypes.windll.user32

def seen_by_user(h):
    # 완전 투명(레이어 창 alpha 0)인 창은 Windows로는 '보이는 창'이지만 사용자 눈엔 아무것도 없다.
    # 오버레이는 준비가 끝날 때까지 alpha 0으로 두므로, 사용자에게 보이는 창만 센다.
    key = wintypes.DWORD(); alpha = ctypes.c_ubyte(); flags = wintypes.DWORD()
    got = u.GetLayeredWindowAttributes(h, ctypes.byref(key), ctypes.byref(alpha), ctypes.byref(flags))
    if got and (flags.value & 2) and alpha.value == 0:
        return False
    return bool(u.IsWindowVisible(h))

def visible_tk():
    found = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        pid = wintypes.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        buf = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, buf, 64)
        if pid.value == os.getpid() and buf.value == "TkTopLevel" and seen_by_user(h):
            found.append(h)
        return True
    u.EnumWindows(cb, 0)
    return found

Overlay.STARTUP_TIMEOUT = 0.5
slow = getattr(Overlay, "{slow_hook}")
def slow_step(self, *a, **k):
    time.sleep(2.5)                      # 글꼴 찾기가 오래 걸린 경우를 흉내 낸다
    return slow(self, *a, **k)
setattr(Overlay, "{slow_hook}", slow_step)
try:
    Overlay()
    print("NO_TIMEOUT")
except RuntimeError as e:
    print("gave_up", e)
time.sleep(4.0)                          # Tk 스레드가 늦게라도 준비를 마칠 시간
print("leftover", len(visible_tk()))
"""


def _run_orphan_check(module, cls, slow_hook):
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = _ORPHAN_SCRIPT.replace("{module}", module).replace("{cls}", cls).replace("{slow_hook}", slow_hook)
    completed = subprocess.run([sys.executable, "-c", script, root], capture_output=True, text=True,
                               timeout=120, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return completed.stdout or "", completed.stderr or ""


def test_제한_시간을_넘겨_포기한_녹화_안내문_창은_남지_않는다():
    if sys.platform != "win32":
        return
    out, err = _run_orphan_check("recording_overlay", "RecordingOverlay", "_draw_prompt")
    assert "gave_up" in out, f"느린 시작에서 포기하지 않았습니다: {out} {err[-300:]}"
    assert "leftover 0" in out, (
        "생성자가 포기한 뒤에도 Tk 스레드가 안내문 창을 표시해 그대로 남았습니다 - 아무도 닫지 "
        f"않아 녹화가 끝나도 '실시간 녹화 중'이 화면에 남습니다: {out}")


def test_제한_시간을_넘겨_포기한_좌표_편집기_창도_남지_않는다():
    if sys.platform != "win32":
        return
    out, err = _run_orphan_check("editor_overlay", "EditorOverlay", "_mark_ready")
    assert "gave_up" in out, f"느린 시작에서 포기하지 않았습니다: {out} {err[-300:]}"
    assert "leftover 0" in out, f"포기한 좌표 편집기 창이 화면에 남았습니다: {out}"


def test_녹화_안내문_창은_이모지_글꼴_찾기를_기다릴_만큼_시간을_준다():
    """실측 1.1~2.7초. 2초 제한이면 PC가 조금만 바빠도 포기해 버린다."""
    from backend.recording_overlay import RecordingOverlay
    assert RecordingOverlay.STARTUP_TIMEOUT >= 5.0


class _PromptCanvas:
    """안내문 그리기만 받아 적는 캔버스 - 글자는 한 글자에 10px, 높이 20px로 잰다."""
    def __init__(self):
        self.items = {}

    def _add(self, kind, coords, **kw):
        self.items[len(self.items) + 1] = dict(kind=kind, coords=list(coords), **kw)
        return len(self.items)

    def create_text(self, x, y, text="", **kw):
        return self._add("text", (x - len(text) * 5, y - 10, x + len(text) * 5, y + 10), text=text, **kw)

    def create_oval(self, *c, **kw):
        return self._add("oval", c, **kw)

    def create_rectangle(self, *c, **kw):
        return self._add("rect", c, **kw)

    def move(self, item, dx, dy):
        c = self.items[item]["coords"]
        self.items[item]["coords"] = [c[0] + dx, c[1] + dy, c[2] + dx, c[3] + dy]

    def bbox(self, *ids):
        cs = [self.items[i]["coords"] for i in ids]
        return (min(c[0] for c in cs), min(c[1] for c in cs), max(c[2] for c in cs), max(c[3] for c in cs))

    def tag_lower(self, *_a):
        pass

    def delete(self, *_a):
        pass


def _prompt(text):
    overlay = object.__new__(recording_overlay.RecordingOverlay)
    overlay.root = type("Root", (), {"winfo_screenwidth": staticmethod(lambda: 1920)})()
    overlay.canvas = _PromptCanvas()
    overlay.origin = (0, 0)
    overlay.prompt_text = text
    overlay.prompt_text_id = overlay.prompt_rect_id = overlay.prompt_dot_id = None
    overlay._draw_prompt()
    return overlay.canvas.items.values()


def test_안내문_맨_앞_동그라미는_글자가_아니라_원으로_그린다():
    """🔴 글자 하나 때문에 Tk가 창마다 대체 글꼴을 찾느라 0.8~0.9초를 썼다(녹화 시작이 그만큼 늦었다)."""
    for mark, color in (("🔴", "#ff3b30"), ("🔵", "#ff3b30")):   # 예전 모습대로 둘 다 글자색
        items = list(_prompt(mark + " 실시간 녹화 중"))
        text = next(i for i in items if i["kind"] == "text")
        oval = next(i for i in items if i["kind"] == "oval")
        rect = next(i for i in items if i["kind"] == "rect")
        assert mark not in text["text"] and text["text"] == "실시간 녹화 중"
        assert oval["fill"] == color
        assert oval["coords"][2] < text["coords"][0], "원이 글 왼쪽에 있어야 합니다"
        assert rect["coords"][0] < oval["coords"][0] and rect["coords"][2] > text["coords"][2], "배경이 원과 글을 다 덮어야 합니다"
        middle = (oval["coords"][0] + text["coords"][2]) / 2
        assert abs(middle - 960) <= 1, f"원+글 덩어리가 화면 가운데가 아닙니다: {middle}"


def test_동그라미가_없는_안내문은_예전처럼_글만_그린다():
    items = list(_prompt("대기중"))
    assert [i["kind"] for i in items] == ["text", "rect"]
    assert next(i for i in items if i["kind"] == "text")["text"] == "대기중"


def test_녹화는_안내문_창이_뜬_뒤에_켜지고_남은_창은_먼저_닫는다(monkeypatch):
    """창이 뜨는 1~3초 동안 녹화가 이미 켜져 있으면 그 사이 클릭은 녹화되는데 표시가 안 나온다.
    그리고 앞 녹화의 창이 남아 있는데 새 창으로 덮어쓰면 그 창은 아무도 못 닫는다."""
    import keyboard
    import mouse
    import backend.recording_overlay as ro
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    order = []

    class FakeOverlay:
        def __init__(self, *_a, **_k):
            order.append(("overlay", getattr(engine, "is_recording", False)))
            self.closed = False

        def close(self):
            self.closed = True
            order.append(("close",))
            return True

        def add_marker(self, *_a, **_k):
            pass

    monkeypatch.setattr(ro, "RecordingOverlay", FakeOverlay)
    monkeypatch.setattr(mouse, "hook", lambda _cb: order.append(("mouse_hook",)) or object())
    monkeypatch.setattr(keyboard, "hook", lambda _cb: order.append(("keyboard_hook",)) or object())
    monkeypatch.setattr(mouse, "unhook", lambda _h: None)
    monkeypatch.setattr(keyboard, "unhook", lambda _h: None)

    stale = FakeOverlay()
    engine._recording_overlay = stale
    order.clear()
    assert engine.start_recording()
    try:
        assert stale.closed, "앞 녹화의 안내문 창을 닫지 않고 덮어써 주인 없는 창이 남습니다"
        assert order[:2] == [("close",), ("overlay", False)], (
            f"녹화가 안내문 창보다 먼저 켜졌습니다(그 사이 클릭은 표시가 안 나옵니다): {order}")
        assert order.index(("overlay", False)) < order.index(("mouse_hook",))
        assert engine._recording_overlay is not stale
    finally:
        engine.stop_recording()


# ── ③ 다른 스레드는 Tk를 직접 부르지 않는다 ─────────────────────────────────
def test_오버레이는_다른_스레드에서_Tk를_직접_부르지_않는다():
    """다른 스레드의 root.after(...)는 Tk 스레드가 받아 줄 때까지 부른 쪽을 붙잡는데, 창을 수십 번 만들고
    닫다 보면 그 깨움이 사라져 영영 안 돌아온다(실측: 16~43바퀴째 stop()/close()가 40초 넘게 멈춤).
    부르는 쪽이 녹화 정지·마우스 기록 스레드라 앱이 굳는다 - 모두 우편함(backend/tk_inbox.py)으로 넘긴다."""
    import re
    for path in ("backend/recording_overlay.py", "backend/editor_overlay.py"):
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        calls = re.findall(r"self\.root\.after\(", source)
        fallbacks = []
        for name in ("_post", "_quit"):
            body = source[source.index(f"    def {name}(self"):]
            fallbacks.append(body[:body.index("\n    def ", 1)] if "\n    def " in body[1:] else body)
        assert len(calls) == 2 and "self.root.after(0, fn)" in fallbacks[0] and "self.root.after(0, self.root.quit)" in fallbacks[1], (
            f"{path}: root.after는 _post·_quit의 시험용 위치(Tk 없이 만든 객체)에만 있어야 합니다 - 지금 {len(calls)}곳")
        assert "self._inbox.run(self.root, hwnd)" in source, f"{path}: mainloop 대신 우편함 루프를 실행해야 넘긴 일이 실행됩니다"


class _SleepyTk:
    """dooneevent가 바로 돌아오는 가짜 Tk - 우편함 루프의 순서만 본다."""
    def __init__(self, inbox, stop_after):
        self.reported, self.calls, self._inbox, self._stop_after = [], 0, inbox, stop_after
        self.tk = self

    def dooneevent(self, _flags):
        self.calls += 1
        if self.calls >= self._stop_after:
            self._inbox.request_stop()

    def report_callback_exception(self, *exc):
        self.reported.append(exc[0])


def test_우편함은_넘긴_일을_Tk_스레드에서_차례로_실행하고_실패해도_멈추지_않는다():
    import threading
    from backend.tk_inbox import TkInbox
    inbox, ran = TkInbox(), []
    root = _SleepyTk(inbox, stop_after=3)
    sender = threading.Thread(target=lambda: [inbox.post(lambda i=i: ran.append((i, threading.current_thread().name)))
                                              for i in range(3)])
    sender.start(); sender.join()
    inbox.post(lambda: 1 / 0)
    inbox.post(lambda: ran.append(("뒤", threading.current_thread().name)))
    inbox.run(root, hwnd=None)
    me = threading.current_thread().name
    assert ran == [(0, me), (1, me), (2, me), ("뒤", me)], ran     # 보낸 스레드가 아니라 루프를 도는 쪽(Tk)에서, 보낸 순서대로
    assert root.reported == [ZeroDivisionError], "실패한 일을 Tk가 평소처럼 알려야 합니다"
    assert root.calls == 3, "종료해 달라고 하면 그 위치에서 루프가 끝나야 합니다"


def test_우편함은_진짜_Tk를_메시지로_깨우고_끝내기도_바로_된다():
    """주기적으로 들여다보지 않는다 - 잠든 Tk 스레드를 깨우는 것은 다른 스레드가 던진 빈 윈도우 메시지뿐이다.
    그 메시지가 안 닿으면 넘긴 일이 영영 실행되지 않으므로, 진짜 Tk로 확인한다."""
    if sys.platform != "win32":
        return
    import ctypes
    import threading
    import time
    import tkinter as tk
    from backend.tk_inbox import TkInbox
    inbox, ready, seen = TkInbox(), threading.Event(), {}

    def tk_thread():
        root = tk.Tk(); root.withdraw(); root.update()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        seen["tk"] = threading.get_ident()
        ready.set()
        inbox.run(root, hwnd)
        root.destroy()

    th = threading.Thread(target=tk_thread, daemon=True)
    th.start()
    assert ready.wait(10)
    time.sleep(0.2)                                     # 우편함 루프가 잠들 시간
    for i in range(20):
        done = threading.Event()
        inbox.post(lambda: (seen.__setitem__("ran_on", threading.get_ident()), done.set()))
        assert done.wait(2), f"{i}번째: 잠든 Tk 스레드가 깨지 않아 넘긴 일이 실행되지 않았습니다"
        assert seen["ran_on"] == seen["tk"]
    inbox.request_stop()
    th.join(3)
    assert not th.is_alive(), "종료해 달라고 했는데 Tk 스레드가 끝나지 않았습니다"
