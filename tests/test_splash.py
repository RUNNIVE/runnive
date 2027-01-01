# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""시작 화면(splash.py)과 그것을 띄우고 닫는 main_app의 약속.

이 창은 테두리가 없고(overrideredirect) 작업 표시줄에도 안 나온다. 즉 **사용자가 닫을 방법이
없다.** 그래서 "언제 뜨고 언제 반드시 닫히는가"를 여기서 지킨다. 맨 위 고정은 뜨는 순간에만 쓰고
곧 푼다(2026-12-10 - 켜지는 동안 다른 창을 눌러도 계속 위에 떠 있어 사용자가 짜증났다).
움직임(모이는 애니메이션) 자체는 눈으로 볼 일이라 여기서는 검증 가능한 것만 본다:
마지막 장면이 원본 아이콘과 같은가, 처음부터 형태가 보이는가, 단계 문구가 앞으로만 가는가.

실측(고치기 전): 부모의 stdin을 닫고 6초를 기다려도 프로세스가 살아 있었고,
부모를 끝낸 뒤에도 계속 떠 있었다 - 작업 관리자로 죽이는 수밖에 없었다.
"""
import os
import re
import subprocess
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

import splash  # noqa: E402


def _read(name):
    with open(os.path.join(_ROOT, name), encoding="utf-8") as handle:
        return handle.read().replace("\r\n", "\n")


def _spawn():
    # 출력은 버린다. 시험 실행기가 넘겨주는 표준 출력 핸들이 가끔 쓸 수 없는 상태라
    # 그대로 물려주면 창을 띄우기도 전에 "핸들이 잘못되었습니다"로 실패한다.
    return subprocess.Popen([sys.executable, os.path.join(_ROOT, "splash.py")],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, text=True)


def _window_up(seconds=20):
    """시작 화면 창이 실제로 떴는지(제목으로 찾는다). 느린 PC에서도 고정 대기 대신 이것을 본다."""
    import ctypes
    for _ in range(int(seconds * 10)):
        if ctypes.windll.user32.FindWindowW(None, "RUNNIVE 시작 화면"):
            return True
        time.sleep(0.1)
    return False


def _wait_exit(process, seconds):
    for _ in range(int(seconds * 10)):
        if process.poll() is not None:
            return True
        time.sleep(0.1)
    return False


def _cleanup(process):
    if process.poll() is None:
        process.kill()
    try:
        if not process.stdin.closed:
            process.stdin.close()
    except Exception:
        pass
    process.wait(timeout=30)


# ── 진짜 창을 띄우는 시험(별도 프로세스) ─────────────────────────────
def test_부모가_사라지면_로딩화면도_사라진다():
    """진짜 창을 띄우므로 별도 프로세스로 돌린다 - 안 죽는 것을 잡아내려면 그래야 한다."""
    if sys.platform != "win32":
        return
    process = _spawn()
    try:
        assert _window_up() and process.poll() is None, "로딩 화면이 표시되지도 않았습니다 - 시험이 헛돕니다"

        process.stdin.write("PROGRESS 40\n")        # 예전 형식도 받아서 무시한다
        process.stdin.write("STAGE engine\n")
        process.stdin.flush()
        time.sleep(0.2)
        assert process.poll() is None, "단계를 받고 바로 꺼졌습니다"

        process.stdin.close()              # 부모가 사라진 것과 같다
        assert _wait_exit(process, 20), (
            "부모가 사라졌는데 로딩 화면이 안 닫힙니다 — 테두리도 닫기 버튼도 "
            "작업 표시줄 항목도 없어서 작업 관리자로만 끌 수 있습니다.")
    finally:
        _cleanup(process)


def test_CLOSE를_받으면_곧바로_닫힌다():
    if sys.platform != "win32":
        return
    process = _spawn()
    try:
        assert _window_up() and process.poll() is None
        process.stdin.write("CLOSE\n")
        process.stdin.flush()
        assert _wait_exit(process, 15), "닫으라고 했는데 남아 있습니다"
    finally:
        _cleanup(process)


def test_맨_위에_고정된_채로_남지_않는다():
    """켜지는 동안 다른 창을 눌러도 시작 화면이 계속 위에 떠 있었다(2026-12-10 사용자: 짜증난다).
    뜰 때만 맨 위로 띄워 보통 창들의 맨 앞에 두고, 곧 고정을 푼다 - 그래야 다른 창을 누르면 뒤로 간다.
    고정을 아예 안 쓰면 쓰던 창 **뒤에** 떠서 안 보였다(실측). 포커스는 여전히 가져가지 않는다."""
    if sys.platform != "win32":
        return
    import ctypes
    user32 = ctypes.windll.user32
    user32.GetWindowLongW.restype = ctypes.c_long
    process = _spawn()
    try:
        assert _window_up() and process.poll() is None
        hwnd = user32.FindWindowW(None, "RUNNIVE 시작 화면")
        style = 0
        for _ in range(100):
            style = user32.GetWindowLongW(hwnd, -20)        # GWL_EXSTYLE
            if not style & 0x8 and user32.IsWindowVisible(hwnd):
                break
            time.sleep(0.05)
        assert user32.IsWindowVisible(hwnd), "시작 화면이 보이지 않습니다"
        assert not style & 0x8, "시작 화면이 맨 위(WS_EX_TOPMOST)에 고정된 채로 남았습니다 - 다른 창을 눌러도 위에 표시됩니다"
        assert style & 0x08000000, "시작 화면이 포커스를 가져갑니다(WS_EX_NOACTIVATE가 빠졌습니다)"
    finally:
        _cleanup(process)


def test_시작_화면은_한_번에_하나만():
    """아이콘을 빠르게 두 번 눌러 두 번째 Ornel이 뜨는 중이면(곧 "이미 실행 중"으로 물러날 쪽)
    두 번째 시작 화면은 그리지 않고 바로 끝난다. 첫 번째가 닫히면 다음 실행은 다시 뜬다."""
    if sys.platform != "win32":
        return
    first = _spawn()
    second = None
    third = None
    try:
        assert _window_up() and first.poll() is None
        second = _spawn()
        assert _wait_exit(second, 20), "시작 화면이 두 개 표시됐습니다"
        first.stdin.write("CLOSE\n")
        first.stdin.flush()
        assert _wait_exit(first, 15)
        third = _spawn()
        assert _window_up() and third.poll() is None, "앞의 시작 화면이 닫혔는데 새 시작 화면이 표시되지 않습니다"
    finally:
        for process in (first, second, third):
            if process is not None:
                _cleanup(process)


# ── 코드로 확인하는 약속 ────────────────────────────────────────────
def test_닫기는_destroy가_아니라_quit이다():
    """다른 스레드에서 Tcl 인터프리터를 정리하면 프로세스가 죽는다
    ("async handler deleted by the wrong thread" - backend/recording_overlay.py에서
    실제로 겪은 일이다). 위 시험은 진짜 창을 띄우므로 화면이 없는 환경에서는 못
    도는데, 근거가 되는 한 줄은 여기서 따로 못 박는다."""
    code = "\n".join(line for line in _read("splash.py").splitlines()
                     if not line.strip().startswith("#"))
    assert "root.quit" in code, "부모가 사라져도 mainloop를 종료하지 않습니다"
    assert "root.destroy" not in code, \
        "destroy를 사용하면 스레드가 달라 프로세스가 죽습니다"


def test_맨_위_고정은_보인_뒤에_푼다():
    """위 실물 시험이 화면 없는 환경에서 못 돌 때를 위한 근거 한 줄: 보인 뒤(deiconify)에 고정을 푼다."""
    src = _read("splash.py")
    show = src.split("    def show(self):", 1)[1].split("\n    def ", 1)[0]
    assert show.index("deiconify") < show.index("self._release_topmost()")
    release = src.split("    def _release_topmost(self):", 1)[1].split("\n    def ", 1)[0]
    assert '"-topmost", False' in release


def test_본체가_잊어도_스스로_닫히는_안전망이_있다():
    assert 30 <= splash.MAX_LIFETIME <= 300
    assert "MAX_LIFETIME" in _read("splash.py").split("def loop", 1)[1]


def test_주고받는_말():
    assert splash.parse_line("STAGE engine\n") == ("stage", "engine")
    assert splash.parse_line("STAGE window") == ("stage", "window")
    assert splash.parse_line("CLOSE") == ("close", None)
    assert splash.parse_line("PROGRESS 40") is None, "예전 형식은 받되 무시합니다(숫자에 뜻이 없었다)"
    assert splash.parse_line("STAGE 모르는단계") is None
    assert splash.parse_line("") is None


def test_단계_문구는_앞으로만_가고_너무_빨리_바뀌지_않는다():
    class Fake:
        stage = "start"
        pending_stage = None
        stage_changed_at = 0.0
        rendered = 0

        class canvas:
            text = None

            @classmethod
            def itemconfigure(cls, _item, text=None, **_kw):
                cls.text = text

        stage_item = 1

        def _render_segments(self):
            self.rendered += 1

    w = Fake()
    apply = splash.SplashWindow._apply_stage
    w.stage_changed_at = time.monotonic()
    w.pending_stage = "engine"
    apply(w)
    assert w.stage == "start", "방금 변경된 문구는 조금 더 표시한 뒤 변경합니다(깜빡임 방지)"
    w.stage_changed_at = time.monotonic() - 1
    apply(w)
    assert w.stage == "engine" and w.canvas.text == splash.stage_text("engine")
    w.stage_changed_at = time.monotonic() - 1
    w.pending_stage = "start"
    apply(w)
    assert w.stage == "engine", "단계는 뒤로 가지 않습니다"
    assert [key for key, _ in splash.STAGES] == ["start", "engine", "window"]


def test_마지막_장면은_원본_아이콘과_같고_처음부터_형태가_보인다():
    from PIL import Image
    icon = splash._load_icon(splash._asset_path())
    size = 110
    frames = splash.build_frames(icon, size)
    base = icon.convert("RGBA").resize((size, size), Image.LANCZOS)
    assert 25 <= len(frames) <= 40
    assert frames[-1].tobytes() == base.tobytes(), "마지막 장면이 공식 아이콘과 달라졌습니다"
    assert frames[0].tobytes() != base.tobytes(), "처음 장면이 이미 완성돼 있으면 모이는 움직임이 없습니다"
    alpha = lambda im: sum(im.getchannel("A").getdata())
    assert alpha(frames[0]) > 0.6 * alpha(base), "투명한 데서 나타나는 게 아니라 처음부터 형태가 보여야 합니다"


def test_창이_보이기_전에_로고_첫_장이_이미_있다():
    """창이 먼저 뜨고 로고 자리가 잠깐 비는 순간이 없어야 한다 - 첫 장은 창을 보이기 전에 준비한다."""
    src = _read("splash.py")
    init = src.split("class SplashWindow:", 1)[1].split("    @staticmethod", 1)[0]
    assert "self._first_frame()" in init, "첫 장을 창을 만드는 동안(보이기 전에) 준비해야 합니다"
    show = src.split("    def show(self):", 1)[1].split("    def listen", 1)[0]
    assert show.index("deiconify") < show.index("self.start_logo()"), "나머지 장면 준비가 창 표시를 늦추면 안 됩니다"


def test_만든_장면은_저장해_다음부터_PIL_없이_바로_읽는다():
    import tempfile
    from PIL import Image
    folder = os.path.join(tempfile.mkdtemp(prefix="ornel_splash_cache_"), "splash",
                          f"{splash._anim_signature()}-110-1-1")
    assert splash.read_frame_cache(folder) is None
    png = splash._png_bytes(Image.new("RGBA", (4, 4), (0, 113, 227, 255)))
    splash.write_frame_cache(folder, [png, png, png])
    files = splash.read_frame_cache(folder)
    assert files and len(files) == 3 and all(os.path.getsize(f) > 0 for f in files)
    # 반쯤 적힌 저장소(다 적었다는 표시가 없는 것)는 읽지 않는다
    os.remove(os.path.join(folder, "done"))
    assert splash.read_frame_cache(folder) is None


def test_애니메이션_값이_바뀌면_저장소_이름도_바뀐다():
    before = splash._anim_signature()
    saved = splash.GHOST_ALPHA
    try:
        splash.GHOST_ALPHA = saved + 0.01
        assert splash._anim_signature() != before, "값을 변경했는데 옛 장면을 그대로 읽게 됩니다"
    finally:
        splash.GHOST_ALPHA = saved
    path = splash._asset_path()
    assert splash.frame_cache_dir(path, 110) != splash.frame_cache_dir(path, 132), "배율마다 따로 저장해야 합니다"


def test_모이는_곡선은_튕기지_않고_끝에서_제자리에_멈춘다():
    values = [splash.converge_progress(i / 100) for i in range(101)]
    assert values[0] == 0.0 and values[-1] == 1.0
    assert all(0.0 <= v <= 1.0 for v in values), "넘쳤다 돌아오는(튕기는) 움직임이 있습니다"
    assert all(b >= a - 1e-9 for a, b in zip(values, values[1:])), "앞뒤로 흔들립니다"
    assert values[10] == 0.0, "처음 잠깐은 흩어진 모습을 알아볼 수 있게 머뭅니다"


def test_본체는_시작_화면을_기다리지_않고_실패하면_먼저_닫는다():
    source = _read("main_app.py")
    # 무거운 import(uvicorn·webview)보다 먼저 띄운다 - 그 둘은 이제 "이미 켜져 있나"를 본 뒤에 부른다
    assert source.index("_start_splash()\n\nimport threading\n") > 0
    assert source.index("_start_splash()") < source.index("    import uvicorn\n")
    assert source.index("_start_splash()") < source.index("    import webview ")
    # 화면이 뜨면 곧바로 닫는다 - 애니메이션이나 "100% 보여 주기"를 기다리지 않는다
    on_loaded = re.search(r"def on_loaded\(\):(.*?)window\.events\.loaded", source, re.S).group(1)
    assert "_close_splash()" in on_loaded and "sleep" not in on_loaded
    # 실제 단계만 보낸다(예전의 박아 둔 진행률 숫자는 없앴다)
    assert "send_progress" not in source and "PROGRESS" not in source.split("_close_splash", 1)[1]
    assert source.index('_splash_say("STAGE engine")') < source.index('_splash_say("STAGE window")')
    # 오류 창을 띄우기 전에 닫는다(맨 앞에 뜬 시작 화면이 오류 창을 가리지 않게)
    fatal = source.split("def _fatal(", 1)[1].split("\ndef ", 1)[0]
    assert fatal.index('globals().get("_close_splash")') < fatal.index("MessageBoxW")
    hook = source.split("def _startup_exception_hook(", 1)[1].split("\ndef ", 1)[0]
    assert hook.index('globals().get("_close_splash")') < hook.index("MessageBoxW")
    assert "splash_proc.terminate" not in source, "시작 화면 닫기는 _close_splash 한 곳으로 모읍니다"
