# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
# ── DPI 인식 설정: 반드시 다른 무엇보다 먼저 ────────────────────────────────────
# 프로세스의 DPI 인식 수준은 "먼저 설정한 쪽이 이기고, 그 뒤 호출은 전부 실패"한다.
# 이 앱에서 그걸 건드리는 곳이 둘 있다:
#   - pyautogui: import 시 SetProcessDPIAware() (pyautogui/_pyautogui_win.py:17)
#   - pywebview: winforms 백엔드 초기화 시 SetProcessDPIAware() (platforms/winforms.py:820)
# 둘 다 **시스템 인식(레벨 1)**이다. 모니터마다 배율이 다르면 Windows가 보조 모니터 좌표를
# 가상화해서 알려주므로 캡처한 좌표와 실제 클릭 위치가 어긋난다. 그래서 그 둘보다 먼저
# 모니터별 인식으로 잡는다 (이후 저쪽 호출은 조용히 실패하는데, 반환값을 안 보므로 무해하다).
#
# 단일 모니터에서는 레벨 1과 2의 결과가 완전히 같다. 1920x1080 @ 125% 환경에서 이 앱을
# 실제로 띄워 A/B로 실측한 값:
#
#     변경 전(레벨 1)   창 1000x700, 클라이언트 985x662
#     변경 후(레벨 2)   창 1000x700, 클라이언트 985x662     <- 한 픽셀도 안 다르다
#
# 창 좌표(window_utils.get_client_rect_on_screen)와 상대 좌표 해석도 A/B가 동일했다.
# 즉 이 변경은 지금 환경에 무영향이고, 모니터가 늘어날 때를 위한 대비다.
# (배율이 다른 모니터 2대 환경에서의 실물 확인은 아직 남아 있다 - 개선_계획_2차.md F-1 참고.)
def _set_dpi_awareness():
    import ctypes
    # PER_MONITOR_AWARE_V2 (-4). Windows 10 1703+.
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return "per-monitor-v2"
    except Exception:
        pass
    # PER_MONITOR_AWARE_V1 (-3). 그 이전 Windows 10.
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-3)):
            return "per-monitor-v1"
    except Exception:
        pass
    # Windows 8.1 경로.
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return "per-monitor(shcore)"
    except Exception:
        pass
    # 전부 실패하면 아무것도 안 한다 - pyautogui/pywebview가 예전처럼 레벨 1을 잡고,
    # 단일 모니터에서는 지금까지와 똑같이 동작한다.
    return "기본값(시스템 인식)"

_DPI_MODE = _set_dpi_awareness()

# ── 로딩 화면 모드 ────────────────────────────────────────────────
# 로딩 화면은 별도 프로세스로 띄운다(그래야 본체가 무거운 import를 하는 동안에도 안 멈춘다).
# 소스로 실행할 때는 `python splash.py`면 되지만, exe로 묶으면 sys.executable이 이 앱
# 자신이라서 같은 방식이 **앱을 통째로 다시 켜는** 무한 반복이 된다.
#
# 그래서 exe일 때는 자기 자신을 `--splash` 인자와 함께 부르고, 그 인자를 보면 로딩 화면만
# 그리고 끝낸다. 아래 무거운 import보다 먼저 빠져나가야 로딩 화면이 즉시 뜬다.
import sys


def _tr(text):
    """🌐 화면 밖 창(Windows 대화 상자·창 제목)의 글을 화면 언어로(backend/native_text.py). 못 옮기면 그대로."""
    try:
        from backend.native_text import tr
        return tr(text)
    except Exception:
        return text


# ── 콘솔 없는 exe의 표준 출력 ─────────────────────────────────────
# 배포본은 검은 콘솔 창을 띄우지 않는다(Ornel.spec console=False). 그런 exe를 더블클릭하면
# 표준 출력이 **아예 없어서** sys.stdout/sys.stderr가 None이 된다. 그대로 두면:
#   - 내부 서버(uvicorn)가 시작하다 `sys.stdout.isatty()`에서 터진다
#     (uvicorn/logging.py - None에는 isatty가 없다). 창은 뜨는데 화면이 빈 채로 멈춘다.
#   - 명령 창에서 `Ornel.exe --selftest`를 쳐도 결과가 한 줄도 안 보인다.
# 파이프로 불린 경우(AI 연결 --agent-mcp, 앱 안 진단의 --selftest)에는 출력이 이미 있으므로
# 건드리지 않는다 - 특히 MCP 통로를 바꿔치기하면 AI 연결이 끊긴다.
def _give_windowless_exe_streams():
    if sys.stdout is not None and sys.stderr is not None:
        return
    import os
    human_cli = len(sys.argv) > 1 and sys.argv[1] in ('--agent', '--selftest', '--diagnostics', '--usage-summary')
    if human_cli:
        # 명령 창에서 부른 사람에게는 그 창에 결과를 보여준다.
        try:
            import ctypes
            if ctypes.windll.kernel32.AttachConsole(-1):   # ATTACH_PARENT_PROCESS
                if sys.stdout is None:
                    sys.stdout = open('CONOUT$', 'w', encoding='utf-8', errors='replace')
                if sys.stderr is None:
                    sys.stderr = open('CONOUT$', 'w', encoding='utf-8', errors='replace')
        except Exception:
            pass
    # 그래도 없으면(더블클릭한 창 모드) 버리는 곳으로 보낸다. 오류 기록은 print가 아니라
    # logs/ 아래 파일(ornel-status.jsonl, 시작 실패 기록)에 남으므로 잃는 것이 없다.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w', encoding='utf-8')


_give_windowless_exe_streams()

if len(sys.argv) > 1 and sys.argv[1] == '--splash':
    import splash
    splash.main()
    sys.exit(0)

# ── 🪟 앱 브라우저 창 모드 ─────────────────────────────────────────
# 앱 브라우저는 **별도 프로세스의 WebView2 창**이다(backend/app_browser_window.py). 조종 통로
# (--remote-debugging-port)를 그 프로세스에만 열어야 Ornel 본창까지 통로에 노출되지 않는다.
# 로딩 화면과 같은 이유로 exe는 자기 자신을 이 인자와 함께 부르고, 무거운 import 전에 빠져나간다.
if len(sys.argv) > 1 and sys.argv[1] == '--app-browser-window':
    from backend import app_browser_window
    app_browser_window.main(sys.argv[2:])
    sys.exit(0)

# ── 앱 본창 원격 조종 막기 ─────────────────────────────────────────
# 다른 프로그램이 WEBVIEW2_* 환경변수를 넣고 이 앱을 켜면 본창에 조종 통로가 열린다. 판매용 실행 파일에서는 지운다
# (backend/webview_env.py). 위 앱 브라우저 창은 본체가 그 값을 일부러 넣어 부르므로 이보다 **앞**에서 빠져나간다.
from backend import webview_env
webview_env.clear_overrides()


# 알려진 WebView2·포트 오류뿐 아니라 pywebview/.NET import처럼 예상하지 못한 시작 오류도
# 파일로 남긴다. 진단 기록 자체가 실패해도 원래 예외 처리는 반드시 계속되어야 한다.
def _startup_exception_hook(exc_type, exc, tb):
    # 시작 화면은 보통 창들의 맨 앞에 뜬다 - 닫지 않으면 아래 오류 창을 가릴 수 있다.
    _close = globals().get("_close_splash")
    if _close:
        _close()
    import traceback
    detail = "".join(traceback.format_exception(exc_type, exc, tb))
    report_path = None
    try:
        from backend import diagnostics
        report_path = diagnostics.write_startup_failure(
            "처리하지 못한 시작 오류", detail, port=8000)
    except Exception:
        pass

    quiet_args = {'--agent-mcp', '--agent', '--selftest', '--diagnostics', '--usage-summary'}
    quiet = len(sys.argv) > 1 and sys.argv[1] in quiet_args
    if report_path and not quiet:
        try:
            import ctypes
            import os
            message = ("RUNNIVE를 시작하는 중 예상하지 못한 오류가 발생했습니다.\n\n"
                       f"시작 실패 기록: {report_path}\n"
                       "문의를 전송할 때 이 파일을 함께 전송해 주세요.\n\n"
                       "[예]를 누르면 파일이 있는 폴더를 엽니다.")
            answer = ctypes.windll.user32.MessageBoxW(
                0, _tr(message), _tr("RUNNIVE를 시작할 수 없습니다"), 0x00000010 | 0x00000004)
            if answer == 6:
                try:
                    os.startfile(os.path.dirname(report_path))
                except Exception:
                    pass
        except Exception:
            pass
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _startup_exception_hook

import build_info

# `Ornel.exe --usage-summary [결과 파일]`: 실행 일지에서 이름·이유 없이 횟수만 뽑은 글을 파일로 쓰고 끝낸다.
# 엔진·서버·창을 띄우지 않고 데이터 폴더를 읽기만 한다(backend/usage_summary.py, docs/usage_summary_wiring.md).
if len(sys.argv) > 1 and sys.argv[1] == '--usage-summary':
    from backend import usage_summary as _usage_summary
    sys.exit(_usage_summary.cli_main(sys.argv[2:]))

# ── AI 에이전트 도구 모드 ─────────────────────────────────────────
# 같은 Ornel.exe를 MCP stdio 서버/CLI로도 쓴다. 이 경로는 이미 떠 있는 데스크톱 앱의
# localhost API에 연결할 뿐이므로 WebView2 확인, 로딩 화면, 전역 키보드 훅을 만들면 안 된다.
# 특히 MCP stdio의 stdout에는 JSON-RPC 외의 글자가 한 줄이라도 섞이면 연결이 깨지므로
# 정상 GUI 경로의 모든 출력보다 먼저 빠져나간다.
if len(sys.argv) > 1 and sys.argv[1] in ('--agent-mcp', '--agent'):
    import agent_cli
    _agent_args = ['mcp'] if sys.argv[1] == '--agent-mcp' else sys.argv[2:]
    sys.exit(agent_cli.main(_agent_args))


# ── 인터넷에서 받은 표시(Mark of the Web) 지우기 ──────────────────
# 인터넷에서 받은 파일에는 Windows가 "외부에서 온 것"이라는 표시를 숨겨서 붙인다. 압축을
# 탐색기로 풀면 그 표시가 안의 파일 하나하나에까지 옮겨간다.
#
# 문제는 .NET이 그 표시가 붙은 DLL을 **불러주지 않는다**는 것이다. 이 앱의 창은 pywebview가
# .NET을 거쳐 그리므로, 압축을 받아서 푼 사용자는 창이 아예 안 뜬다. 실제 다른 PC에서
# 이 증상이 나왔고, 표시를 붙여 재현 / 지워서 복구까지 확인했다:
#
#     표시 있음 -> RuntimeError: Failed to resolve Python.Runtime.Loader.Initialize
#     표시 지움 -> 정상
#
# 개발 PC에서 직접 빌드하면 표시가 없으니 절대 안 나타난다. 받아서 쓰는 사람에게만 생긴다.
#
# 그래서 앱이 **자기 자신의 파일에 붙은 표시만** 지운다. 남의 파일은 건드리지 않고, 사용자는
# 이미 이 프로그램을 실행하기로 결정한 상태다(설치 프로그램이 있었다면 애초에 안 붙었을 표시다).
# 근본 해결은 코드 서명이며, 그때까지의 임시 조치다.
def _clear_mark_of_the_web():
    """지운 파일 수를 돌려준다. 묶인 실행 파일이 아니면 0."""
    import os
    if not getattr(sys, 'frozen', False):
        return 0
    root = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), '_internal')
    if not os.path.isdir(root):
        return 0

    # 먼저 대표 파일 하나만 본다. 표시가 없으면(두 번째 실행부터) 1000개를 훑지 않고 끝낸다.
    sentinel = os.path.join(root, 'pythonnet', 'runtime', 'Python.Runtime.dll')
    if os.path.isfile(sentinel) and not os.path.exists(sentinel + ':Zone.Identifier'):
        return 0

    cleared = 0
    for base, _, files in os.walk(root):
        for name in files:
            if not name.lower().endswith('.dll'):
                continue          # .NET이 거부하는 건 어셈블리다. 나머지는 훑을 이유가 없다.
            try:
                os.remove(os.path.join(base, name) + ':Zone.Identifier')
                cleared += 1
            except OSError:
                pass              # 표시가 없거나 권한이 없다. 둘 다 여기서 할 일은 없다.
    return cleared


# ── WebView2 런타임 확인 ──────────────────────────────────────────
# 이 앱의 화면은 pywebview가 Edge WebView2로 그린다. Windows 11에는 기본으로 들어 있지만
# **Windows 10에는 없을 수 있다.** 없으면 pywebview가 창을 만들다 실패하는데, 그 실패는
# 사용자에게 "더블클릭했는데 아무 일도 안 일어남"으로만 보인다. 원인을 짐작할 방법이 없어
# 그대로 이탈하거나 문의로 온다 - 설치 성공률에 직접 손해다.
#
# 그래서 창을 만들기 **전에** 확인하고, 없으면 무엇을 어디서 받아야 하는지 알려준다.
WEBVIEW2_DOWNLOAD_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"

def webview2_version():
    """설치돼 있으면 버전 문자열, 없으면 None.

    Microsoft가 정한 WebView2 런타임의 고정 등록 ID로 찾는다. 설치 방식이 세 가지라
    (64비트 PC 전체 설치 / 32비트 PC 전체 설치 / 사용자 개인 설치) 세 군데를 다 본다.
    """
    import winreg
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    places = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients" + "\\" + guid),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients" + "\\" + guid),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\EdgeUpdate\Clients" + "\\" + guid),
    ]
    for root, path in places:
        try:
            with winreg.OpenKey(root, path) as key:
                pv, _ = winreg.QueryValueEx(key, "pv")
                # 제거된 흔적만 남으면 pv가 "0.0.0.0"으로 남는다. 설치된 것으로 보면 안 된다.
                if pv and pv != "0.0.0.0":
                    return pv
        except OSError:
            continue
    return None


def warn_webview2_missing():
    """설치 안내 창을 띄운다. 창을 못 띄우는 환경이면 콘솔에라도 남긴다."""
    msg = ("RUNNIVE를 실행하려면 Microsoft Edge WebView2 런타임이 필요합니다.\n"
           "이 PC에는 설치되어 있지 않습니다.\n\n"
           "아래 주소에서 'Evergreen 부트스트래퍼'를 내려받아 설치한 뒤\n"
           "RUNNIVE를 다시 실행해 주세요.\n\n"
           f"{WEBVIEW2_DOWNLOAD_URL}\n\n"
           "(주소는 클립보드에 복사해 두었습니다. 브라우저에 붙여넣기 하세요.)")
    report_path = None
    try:
        from backend import diagnostics
        report_path = diagnostics.write_startup_failure(
            "필요한 구성 요소 없음", msg, webview2_version=None)
    except Exception:
        pass
    shown = _tr(msg)
    if report_path:
        report_note = (f"\n\n시작 실패 기록: {report_path}\n"
                       "문의를 전송할 때 이 파일을 함께 전송해 주세요.")
        msg += report_note
        shown += _tr(report_note)
    print(msg)
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        try:  # 주소를 손으로 옮겨 적게 하지 않는다.
            root.clipboard_clear()
            root.clipboard_append(WEBVIEW2_DOWNLOAD_URL)
            root.update()
        except Exception:
            pass
        if report_path:
            open_folder = messagebox.askyesno(
                _tr("RUNNIVE - 필요한 구성 요소 없음"),
                shown + _tr("\n\n진단 파일이 있는 폴더를 여시겠습니까?"), icon="error")
            if open_folder:
                try:
                    import os
                    os.startfile(os.path.dirname(report_path))
                except Exception:
                    pass
        else:
            messagebox.showerror(_tr("RUNNIVE - 필요한 구성 요소 없음"), shown)
        root.destroy()
    except Exception:
        pass


# ── 자가진단 모드 (`Ornel.exe --selftest`) ────────────────────
# 묶은 실행 파일에서 제일 무서운 고장은 **조용한 고장**이다. OCR은 못 불러와도 빈 문자열을
# 돌려주므로 "글자를 못 찾았다"와 구별되지 않고, 사용자에겐 그냥 조건이 안 걸리는 걸로 보인다.
# 그래서 각 부품을 직접 불러 확인하고 결과를 찍는 모드를 둔다. 다른 PC에 배포했을 때
# "왜 안 되지"를 화면 하나로 답할 수 있어야 지원 시간이 줄어든다.
if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
    import traceback
    results = []

    def _check(name, fn):
        try:
            results.append((name, True, fn()))
        except Exception as e:
            results.append((name, False, f"{type(e).__name__}: {e}"))

    def _ocr():
        from PIL import Image, ImageDraw, ImageFont
        import macro_core
        # 기본 글꼴은 11px 비트맵이라 OCR이 멀쩡해도 글자가 뭉개진다. 실제 글꼴을 크게
        # 써야 "엔진이 죽은 것"과 "글자가 너무 작아서 못 읽은 것"이 구별된다.
        try:
            font = ImageFont.truetype("malgun.ttf", 48)
        except Exception:
            font = ImageFont.load_default()
        img = Image.new("RGB", (640, 140), "white")
        ImageDraw.Draw(img).text((25, 40), "Ornel OCR", fill="black", font=font)
        text = (macro_core.perform_ocr(img) or "").strip()
        if not text:
            raise RuntimeError("엔진은 실행됐지만 텍스트를 읽지 못함")
        return f'읽은 텍스트: "{text}"'

    def _capture():
        import macro_core
        img, ox, oy = macro_core.MacroEngine()._grab_screen()
        return f"{img.width}x{img.height} 원점=({ox},{oy})"

    def _files():
        import backend.server as s
        import os
        missing = [p for p in (os.path.join(s.FRONTEND_DIR, 'index.html'),
                               s.SCRIPT_FORMAT_MD_PATH) if not os.path.isfile(p)]
        if missing:
            raise RuntimeError("빠진 파일: " + ", ".join(missing))
        return "프로그램 파일 모두 있음"

    def _writable():
        import backend.server as s
        import os
        probe = os.path.join(s.SAVES_DIR, '_selftest.tmp')
        with open(probe, 'w', encoding='utf-8') as f:
            f.write('ok')
        os.remove(probe)
        return s.SAVES_DIR

    # 이건 반드시 pywebview 확인보다 **먼저** 돌아야 한다. 표시가 붙어 있으면 .NET이
    # DLL을 거부하고, 그러면 아래 pywebview 확인이 실패로 나온다 - 진짜 원인은 여기인데.
    def _motw():
        n = _clear_mark_of_the_web()
        if not getattr(sys, 'frozen', False):
            return "해당 없음 (소스로 실행 중)"
        return f"{n}개 파일의 표시를 삭제함" if n else "표시 없음 (정상)"
    _check("인터넷 다운로드 표시", _motw)

    _check("화면 텍스트 읽기 (OCR)", _ocr)
    _check("화면 캡처 (전체 모니터)", _capture)
    _check("이미지 인식 (OpenCV)", lambda: __import__('cv2').__version__)

    def _codes():
        """QR·바코드 읽기가 **묶은 실행 파일 안에서도** 되는지.

        cv2.barcode는 파일이 아니라 네이티브 확장이 실행 중에 등록하는 모듈이라, 소스에서는
        되는데 포장한 뒤 빠지는 일이 있을 수 있다. 그러면 사용자는 "QR을 못 읽는다"만 보고
        원인을 알 수 없다 - 여기서 미리 잡는다."""
        import cv2
        import numpy as np
        encoder = cv2.QRCodeEncoder.create()
        code = cv2.resize(encoder.encode("Ornel QR"), (240, 240),
                          interpolation=cv2.INTER_NEAREST)
        canvas = np.full((320, 320), 255, dtype=np.uint8)
        canvas[40:280, 40:280] = code
        decoded = cv2.QRCodeDetector().detectAndDecode(canvas)[0]
        if decoded != "Ornel QR":
            raise RuntimeError(f"QR을 만들었는데 다시 읽지 못함(읽은 값: {decoded!r})")
        # 바코드는 만들어낼 방법이 없으니 감지기가 세워지는지만 본다.
        try:
            cv2.barcode.BarcodeDetector()
            barcode_state = "바코드 감지기 있음"
        except Exception as exc:
            barcode_state = f"바코드 감지기 없음({type(exc).__name__}) - QR만 됨"
        return f"QR 읽기 정상 · {barcode_state}"

    _check("QR·바코드 읽기", _codes)
    # pywebview는 버전 속성이 없다. 정작 확인해야 할 것은 창을 실제로 그리는 부품
    # (winforms 백엔드 = .NET 경유)이 묶여 들어왔는지다. 여기가 빠지면 앱이 창 없이 죽는다.
    def _webview():
        import webview
        import webview.platforms.winforms  # noqa: F401  실제 창을 그리는 백엔드
        return "winforms 백엔드 사용 가능"
    _check("데스크톱 창 (pywebview)", _webview)

    # 앱에 묶여 오는 게 아니라 **PC에 깔려 있어야 하는** 유일한 외부 부품이다.
    # Windows 11은 기본 탑재, Windows 10은 없을 수 있다. 다른 PC 시험에서 제일 먼저 볼 항목.
    def _webview2():
        v = webview2_version()
        if not v:
            raise RuntimeError(
                "이 PC에 설치돼 있지 않음. 화면이 표시되지 않는다.\n"
                f"        받는 곳: {WEBVIEW2_DOWNLOAD_URL}")
        return f"설치됨 (버전 {v})"
    _check("WebView2 런타임 (PC에 필요)", _webview2)
    _check("프로그램 파일", _files)
    _check("저장 폴더 쓰기", _writable)

    print("\n=== RUNNIVE 자가진단 ===\n")
    # 어느 빌드인지 결과 파일에 남긴다 - 나중에 "이거 언제 만든 판이지"를 되짚을 수 있게.
    if getattr(build_info, "SOURCE_REVISION", ""):
        print(f"  소스 : {build_info.SOURCE_REVISION}\n")
    for name, ok, detail in results:
        print(f"  {'정상' if ok else '실패'}  {name}\n        {detail}")
    bad = [n for n, ok, _ in results if not ok]
    print("\n" + ("모두 정상입니다." if not bad else "문제: " + ", ".join(bad)))
    sys.exit(1 if bad else 0)


# 앱 창과 서버를 띄우지 않고 문제 보고용 ZIP만 만든다. selftest는 별도 프로세스로
# 실제 명령을 그대로 실행해 결과를 넣는다. 진단이 실패한 앱에서도 이 경로는 살아야 한다.
if len(sys.argv) > 1 and sys.argv[1] == '--diagnostics':
    import os as _os
    import subprocess as _subprocess
    from backend import diagnostics as _diagnostics

    _data_dir = _diagnostics.resolve_data_dir()
    _selftest_cmd = ([sys.executable, '--selftest'] if getattr(sys, 'frozen', False)
                     else [sys.executable, _os.path.abspath(__file__), '--selftest'])
    _selftest_env = _os.environ.copy()
    _selftest_env['PYTHONUTF8'] = '1'
    _selftest_env['PYTHONIOENCODING'] = 'utf-8'
    try:
        _selftest_run = _subprocess.run(
            _selftest_cmd, stdin=_subprocess.DEVNULL, stdout=_subprocess.PIPE, stderr=_subprocess.STDOUT,
            timeout=180, env=_selftest_env,
            creationflags=getattr(_subprocess, 'CREATE_NO_WINDOW', 0))
        _selftest_text = (f"Exit code: {_selftest_run.returncode}\n\n"
                          f"{_diagnostics.decode_console_output(_selftest_run.stdout)}")
    except Exception as _selftest_exc:
        _selftest_text = ("Exit code: unavailable\n\n"
                          f"{type(_selftest_exc).__name__}: {_selftest_exc}\n")

    try:
        import macro_core as _macro_core
        _engine = _macro_core.MacroEngine()
        _logs_dir = _os.path.join(_data_dir, 'logs')
        _startup_reports = [
            path for path in _diagnostics.startup_failure_paths(_data_dir)
            if _os.path.isfile(path)
        ]
        _latest_startup_report = (
            max(_startup_reports, key=lambda path: _os.path.getmtime(path))
            if _startup_reports else None)
        _persistent_logs = [
            _os.path.join(_logs_dir, 'ornel-status.jsonl'),
            *[_os.path.join(_logs_dir, f'ornel-status.jsonl.{n}') for n in range(1, 4)],
            _latest_startup_report,
        ]
        _bundle = _diagnostics.build_diagnostic_bundle(
            engine=_engine, execution_log=[], data_dir=_data_dir,
            persistent_log_paths=_persistent_logs,
            include_macro=False, include_screenshot=False,
            extra_text_files={'selftest.txt': _selftest_text})
        _diagnostic_path = _diagnostics.write_diagnostic_bundle_file(
            _bundle, data_dir=_data_dir)
        if not _diagnostic_path:
            raise OSError("데이터 폴더와 임시 폴더에 모두 파일을 저장하지 못했습니다.")
        print(_diagnostic_path)
        sys.exit(0)
    except Exception as _diagnostic_exc:
        print(f"진단 ZIP을 만들지 못했습니다: {type(_diagnostic_exc).__name__}: {_diagnostic_exc}")
        sys.exit(2)

# 정상 실행 경로에서도 창을 만들기 전에 막는다. 여기서 걸러야 "더블클릭했는데 아무 일도
# 안 일어남" 대신 "무엇을 설치하면 되는지"가 사용자에게 남는다. 무거운 import보다 앞이라
# 안내가 즉시 뜬다.
# 창을 그리는 .NET 부품을 불러오기 전에 표시를 지워야 한다. 순서가 바뀌면 첫 실행이
# 그대로 실패한다(압축을 받아서 푼 사용자에게는 그게 곧 전부다).
_clear_mark_of_the_web()

if webview2_version() is None:
    warn_webview2_missing()
    sys.exit(2)


# ── 시작 화면(splash.py) ─────────────────────────────────────────
# 별도 프로세스로 띄우고, 실제로 지금 하는 준비 단계를 한 줄씩 알려 준다(STAGE engine/window).
# 예전에는 아래 무거운 import(uvicorn·webview, 약 0.9초)가 **끝난 뒤에** 띄워서 그동안 화면에
# 아무것도 없었고, 진행률 막대의 숫자(10·30·50·80·100)는 코드에 박힌 값이었다.
# AI가 부른 실행(ORNEL_LAUNCHED_BY_AGENT)에서는 띄우지 않는다 - 사용자가 부른 적 없는 창이다.
_SPLASH_PROC = None


def _start_splash():
    global _SPLASH_PROC
    import os as _os
    import subprocess as _subprocess
    if _os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1":
        return
    # exe로 묶였으면 자기 자신을 --splash로, 소스면 splash.py를 부른다.
    _cmd = ([sys.executable, '--splash'] if getattr(sys, 'frozen', False)
            else [sys.executable, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "splash.py")])
    try:
        _SPLASH_PROC = _subprocess.Popen(_cmd, stdin=_subprocess.PIPE, text=True, encoding="utf-8")
    except Exception:
        _SPLASH_PROC = None


def _splash_say(line):
    """시작 화면에 한 줄 보낸다. 시작 화면이 없거나 이미 닫혔으면 아무 일도 안 한다."""
    proc = _SPLASH_PROC
    try:
        if proc is not None and proc.poll() is None:
            proc.stdin.write(line + "\n")
            proc.stdin.flush()
    except Exception:
        pass


def _close_splash():
    """시작 화면을 닫는다. 여러 번 불러도 되고, 어느 스레드에서 불러도 된다."""
    global _SPLASH_PROC
    proc, _SPLASH_PROC = _SPLASH_PROC, None
    if proc is None:
        return
    try:
        proc.terminate()
    except Exception:
        pass


def _launched_quietly():
    """사람이 누르지 않고 켜졌나(업데이트 뒤·로그인 때) - 그때는 시작 화면을 띄우지 않는다(5차 점검 C4)."""
    if any(arg in ("--after-update", "--startup") for arg in sys.argv[1:]):
        return True
    try:
        from backend.startup_launch import launched_at_sign_in
        return launched_at_sign_in()
    except Exception:
        return False


def _ctrl_held():
    """지금 Ctrl 키가 눌려 있나. 🛟 Ctrl을 누른 채 켜면 안전 모드로 켤지 묻는다(_choose_safe_mode)."""
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x11) & 0x8000)   # VK_CONTROL
    except Exception:
        return False


if __name__ == '__main__':
    # 무거운 import·시작 화면보다 먼저 본다 - 사람은 아이콘을 누르고 곧 손을 뗀다.
    _CTRL_AT_LAUNCH = _ctrl_held()
    if not _launched_quietly():
        _start_splash()

import threading
import os
import subprocess
# uvicorn·webview는 여기서 부르지 않는다(2026-12-10). 둘을 부르는 데 1초쯤 걸리는데, 예전에는 "이미 켜져 있나"를
# 보기도 전에 불렀다 - 켜져 있는 RUNNIVE를 아이콘으로 다시 열 때도 매번 이 1초를 기다렸다. 이제 서버 스레드가
# uvicorn을(start_server), 본체가 창을 만들 때 webview를 부른다.

# Get the directory of the current script
base_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.join(base_dir, 'backend')
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

APP_HOST = "127.0.0.1"
# 8000은 **선호하는** 포트이지 필수 포트가 아니다. 비어 있으면 8000을 쓰고, 남이 쓰고
# 있으면 다른 포트로 물러난다. 어느 쪽이든 실제 포트는 runtime/port 파일에 적어두므로
# (_write_runtime_port) 나중에 켜진 프로세스나 AI 다리가 찾아올 수 있다.
DEFAULT_PORT = 8000
APP_PORT = DEFAULT_PORT
APP_URL = f"http://{APP_HOST}:{APP_PORT}"


def _use_port(port):
    """실제로 열 포트를 정하고, backend.server가 볼 수 있게 환경변수로 남긴다.

    server.py는 이 값으로 CORS 허용 목록을 만든다. 알려주지 않으면 화면은 뜨는데
    모든 POST가 forbidden_origin으로 막힌다."""
    global APP_PORT, APP_URL
    APP_PORT = int(port)
    APP_URL = f"http://{APP_HOST}:{APP_PORT}"
    os.environ["ORNEL_PORT"] = str(APP_PORT)
    return APP_PORT


def _instance_key():
    """이 PC의 이 사용자가 쓰는 저장 폴더를 짧은 글자로. 자물쇠 이름과 폴더에 쓴다."""
    import hashlib
    return hashlib.sha1(_data_dir().lower().encode("utf-8")).hexdigest()[:8]


def _data_dir():
    """backend.server와 **같은 규칙**으로 저장 폴더를 고른다.

    여기서 backend.server를 불러오면 안 된다 - 그건 무거운 import를 줄줄이 끌고 오는데,
    이 판단은 그보다 훨씬 먼저 끝나야 한다. 규칙이 짧아서 옮겨 적는 편이 낫다.
    (server.py의 _resolve_data_dir과 짝이다. 한쪽을 고치면 다른 쪽도 고쳐야 한다.)"""
    override = os.environ.get("ORNEL_DATA_DIR") or os.environ.get("AUTOMOUSE_DATA_DIR")
    if override:
        return os.path.abspath(override)
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata and os.path.isdir(local_appdata):
        return os.path.join(local_appdata, "Ornel")
    return base_dir


def _runtime_port_path():
    return os.path.join(_data_dir(), "runtime", "port")


def _write_runtime_port(port):
    """지금 실제로 연 포트를 남긴다. 실패해도 시작을 막지 않는다.

    나중에 켜진 프로세스는 이 값을 보고 "이미 떠 있는 창을 보여달라"고 부를 곳을 안다.
    8000이 막혀 8010으로 물러난 PC에서는 이 파일이 없으면 서로를 찾지 못한다."""
    try:
        path = _runtime_port_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(int(port)))
    except OSError:
        pass


def _read_runtime_port():
    """먼저 켜진 Ornel이 쓰고 있는 포트. 모르면 선호 포트를 돌려준다."""
    try:
        with open(_runtime_port_path(), encoding="utf-8") as f:
            port = int(f.read().strip())
        return port if 1 <= port <= 65535 else DEFAULT_PORT
    except (OSError, ValueError):
        return DEFAULT_PORT


_INSTANCE_LOCK = None


def _claim_single_instance():
    """이 저장 폴더를 쓰는 Ornel이 나 하나뿐임을 **확정**한다. 이미 있으면 False.

    예전에는 "8000번을 두드려 Ornel인지 물어보는" 방식이었다. 그건 두 가지를 한꺼번에
    묻는 것이라 둘 다 틀렸다:
      - 먼저 켜진 쪽이 자리는 잡았지만 아직 대답할 준비가 안 됐으면(exe 첫 실행은
        서버가 뜨기까지 20초도 걸린다) "남의 프로그램"으로 오인해서, 늦게 켜진 쪽이
        다른 포트로 물러나 **엔진이 둘인 Ornel 두 개**가 됐다. 실측으로 재현했다:
        동시에 두 개를 띄우니 8000과 8010에 각각 하나씩 떴다.
      - 포트가 비었는지 보고 놓았다가 나중에 잡는 사이에 다른 인스턴스가 끼어들었다.

    Windows 이름 있는 뮤텍스는 이 질문에 **틈 없이** 답한다. 만드는 순간이 곧 잡는
    순간이고, 프로세스가 어떻게 죽든(강제 종료 포함) OS가 알아서 놓아준다 - 남은
    자물쇠 파일 때문에 앱이 안 켜지는 사고가 없다.

    이름에 저장 폴더를 섞는 이유: 진짜 막아야 하는 것은 "Ornel 두 개"가 아니라
    **같은 저장 폴더를 건드리는 엔진 두 개**다. 개발용으로 ORNEL_DATA_DIR을 따로 준
    실행은 서로를 막지 않아야 한다."""
    global _INSTANCE_LOCK
    import ctypes
    from ctypes import wintypes
    ERROR_ALREADY_EXISTS = 183
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, rf"Local\Ornel-{_instance_key()}")
    if not handle:
        return True          # 자물쇠를 못 만들었으면 막지 않는다. 못 켜는 쪽이 더 나쁘다.
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return False
    _INSTANCE_LOCK = handle  # 프로세스가 끝날 때까지 쥐고 있어야 한다
    return True


def _claim_port(port):
    """포트를 **쥔 채로** 돌려준다. 못 잡으면 None.

    확인하고 놓았다가 나중에 다시 잡으면 그 사이에 남이 끼어든다. 실제로 그렇게 됐다:
    AI 앱 두 개가 각자 Ornel을 깨우면서 2초 차이로 시작했고, 둘 다 "포트가 비었다"를
    보고 진행했다. 하나는 서버를 열고, 진 쪽은 uvicorn이 데몬 스레드 안에서 조용히
    죽은 채 **이긴 쪽의 서버에 붙은 창**을 띄웠다.

    그래서 확인용 소켓을 닫지 않고 그대로 uvicorn에 넘긴다 - 확인이 곧 자리 잡기다.
    (Windows에서는 SO_REUSEADDR을 켜면 남이 듣고 있는 포트도 뺏어올 수 있으므로
    **일부러 켜지 않는다** - 맨 bind가 여기서는 정확한 확인이다.)

    "Ornel이 이미 떠 있는가"는 여기서 묻지 않는다. 그건 _claim_single_instance의 일이다."""
    import socket as _socket
    sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    try:
        sock.bind((APP_HOST, int(port)))
    except OSError:
        sock.close()
        return None
    return sock


def _claim_free_port():
    """8000을 남이 쓰고 있을 때 대신 쓸 빈 포트를 쥐고 (포트, 소켓)으로. 없으면 (None, None)."""
    for candidate in range(8010, 8060):
        sock = _claim_port(candidate)
        if sock is not None:
            return candidate, sock
    return None, None


def start_server(sock=None):
    # Run the FastAPI server via Uvicorn programmatically
    global _SERVER_START_ERROR
    try:
        import uvicorn
        import backend.server as server  # Imports backend/server.py
        # Change current working directory to base_dir so static files are found
        os.chdir(base_dir)
        if sock is not None:
            # 이미 쥐고 있는 소켓으로 연다. 여기서 다시 bind하면 놓았다 잡는 틈이 생긴다.
            uvicorn.Server(uvicorn.Config(server.app, log_level="warning")).run(sockets=[sock])
        else:
            uvicorn.run(server.app, host=APP_HOST, port=APP_PORT, log_level="warning")
    except BaseException as exc:
        _SERVER_START_ERROR = f"{type(exc).__name__}: {exc}"
        print(f"[Ornel] 내부 서버 시작 실패: {_SERVER_START_ERROR}")


_SERVER_START_ERROR = None


def _wait_for_our_server(deadline_seconds=90.0, on_progress=None):
    """우리 서버가 응답할 때까지 기다린다. 준비되면 True, 시간 안에 못 뜨면 False.

    예전에는 time.sleep(0.5) 한 줄이었다. 느린 PC나 exe 첫 실행(압축 해제)에서는
    0.5초로 부족해서 창이 빈 화면이나 오류 페이지로 떴고, 다시 불러오지도 않았다.
    """
    import time as _t, urllib.request
    from backend import session_secret
    from backend.local_http import urlopen_local      # 비밀값을 싣는다 - 프록시로 새지 않게
    deadline = _t.monotonic() + deadline_seconds
    while _t.monotonic() < deadline:
        try:
            probe = urllib.request.Request(f"{APP_URL}/api/state", headers={
                "X-Ornel-Session": session_secret.fragment()[len("#s="):]})
            with urlopen_local(probe, timeout=1.0) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        if on_progress:
            on_progress()
        _t.sleep(0.2)
    return False


def _show_running_instance(timeout=3.0, port=None, wait_seconds=0.0):
    """이미 돌고 있는 Ornel에게 창을 보이라고 부탁한다. 성공하면 True.

    Ornel이 백그라운드로 떠 있으면(AI가 부른 실행) 작업 표시줄에 아이콘이 없어서
    사용자가 찾아갈 창이 없다. "이미 실행 중입니다"라는 오류만 띄우면 사용자는
    보이지도 않는 창을 쓰라는 말을 듣게 된다.

    `wait_seconds`는 **상대가 아직 시작하는 중**일 때를 위한 것이다. 두 개가 거의 동시에
    켜지면 진 쪽이 여기 도착하는 시점에 이긴 쪽 서버는 아직 뜨지 않았다(exe 첫 실행은
    20초도 걸린다). 한 번 물어보고 포기하면 "아무 일도 안 일어남"으로 끝난다."""
    import json
    import time as _t
    import urllib.request
    from backend.local_http import urlopen_local
    target = int(port or APP_PORT)
    deadline = _t.monotonic() + max(0.0, wait_seconds)
    while True:
        try:
            request = urllib.request.Request(
                f"http://{APP_HOST}:{target}/api/app/show", method="POST",
                data=b"{}", headers={"Content-Type": "application/json"})
            with urlopen_local(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8") or "{}")
            if payload.get("shown"):
                return True
        except Exception:
            pass
        if _t.monotonic() >= deadline:
            return False
        _t.sleep(0.4)


def _wait_for_running_instance(wait_seconds=30.0):
    """자물쇠를 못 잡았다 - 다른 Ornel이 이 저장 폴더를 쓰는 중이다. 그 창을 보이게 하면 False(물러난다),
    그 Ornel이 그 사이 **다 꺼져** 자물쇠를 잡았으면 True(내가 켠다).

    이미 떠 있는 Ornel이 백그라운드일 수 있다(AI가 부른 실행) - 사용자가 아이콘을 눌러 여는 것은 "창을 보여달라"는
    뜻이지 오류가 아니다. 상대가 이제 막 시작하는 중일 수도 있어(exe 첫 실행) 잠깐 기다린다.
    예전에는 30초 동안 창 보이기만 부탁하고 자물쇠는 다시 보지 않았다. 그래서 **창을 닫자마자 다시 켜면**(앞의 것이
    꺼지는 데 8초쯤) 앞의 것이 다 꺼진 뒤에도 기다리다 "이미 켜져 있습니다"라는 사실이 아닌 오류로 끝났고, 꺼지는
    중인 쪽이 "보였다"고 답하면 조용히 물러나 **아무 Ornel도 안 남았다**(2026-11-07 실측). 꺼지는 중인 쪽은 이제
    보이기를 거절하고(server.app_closing), 여기서는 기다리는 동안 자물쇠를 계속 다시 잡아 본다."""
    import time as _t
    deadline = _t.monotonic() + max(0.0, wait_seconds)
    while True:
        if _show_running_instance(port=_read_runtime_port()):
            _close_splash()
            return False
        if _claim_single_instance():
            return True
        if _t.monotonic() >= deadline:
            _close_splash()
            _fatal("RUNNIVE가 이미 실행 중입니다",
                   "RUNNIVE가 이미 켜져 있습니다. 작업 표시줄에서 열려 있는 창을 사용하세요.\n\n"
                   "두 개를 동시에 켜면 두 창이 같은 매크로를 변경해 편집한 내용이 서로 덮어씁니다.")
            sys.exit(1)
        _t.sleep(0.4)


def _fatal(title, message):
    """시작을 포기해야 할 때 사용자에게 이유를 알린다.

    창을 아직 못 띄운 시점이라 앱 안에 표시할 방법이 없다. Windows 기본 대화상자를
    쓰면 새 의존성 없이 알릴 수 있고, 실패해도 콘솔 출력으로 남는다.

    단, AI 에이전트가 백그라운드로 띄운 프로세스에서는 대화상자를 띄우지 않는다.
    에이전트는 이미 떠 있는지 확인한 뒤 실행하지만 두 요청이 겹치면 진 쪽이 여기로 오는데,
    사용자가 부르지도 않은 오류창이 화면 한가운데 뜨는 것은 그 자체가 사고다.
    (agent_cli._launch_app이 자식 프로세스에 이 표시를 넣어준다.)"""
    # 맨 앞에 떠 있는 시작 화면이 오류 창을 가리지 않게 먼저 닫는다(맨 위 고정은 뜨는 순간에만 - splash.py).
    _close = globals().get("_close_splash")
    if _close:
        _close()
    report_path = None
    try:
        from backend import diagnostics
        report_path = diagnostics.write_startup_failure(
            title, message, port=APP_PORT, webview2_version=webview2_version())
    except Exception:
        pass
    shown_message = _tr(message)
    if report_path:
        shown_message += _tr(f"\n\n시작 실패 기록: {report_path}\n"
                             "문의를 전송할 때 이 파일을 함께 전송해 주세요.")
    print(f"[Ornel] {title}: {shown_message}")
    if os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1":
        return
    try:
        import ctypes
        flags = 0x00000010
        if report_path:
            shown_message += _tr("\n\n[예]를 누르면 파일이 있는 폴더를 엽니다.")
            flags |= 0x00000004  # MB_YESNO
        answer = ctypes.windll.user32.MessageBoxW(0, shown_message, _tr(title), flags)
        if report_path and answer == 6:  # IDYES
            try:
                os.startfile(os.path.dirname(report_path))
            except Exception:
                pass
    except Exception:
        pass


SAFE_MODE_TEXT = {
    "ctrl": "Ctrl 키를 누른 채 RUNNIVE를 켜셨습니다.",
    "crash_loop": "RUNNIVE가 지난 두 번 연속으로 시작 직후 종료됐습니다.",
}


def _choose_safe_mode():
    """🛟 안전 모드로 켤지 정한다(2026-11-28). 자물쇠를 잡은 뒤, 서버를 켜기 전에 부른다.

    예전에는 명령 프롬프트에서 `Ornel.exe --safe-mode`를 쳐야만 했다. 이제는
    - Ctrl을 누른 채 켜면 묻고,
    - 지난번들이 연달아 켜자마자 꺼졌으면(backend/launch_guard.py) 묻는다.
    사람이 없는 실행(AI가 부름·로그인 때·업데이트 뒤)에는 묻지 않는다. 그때 연달아 꺼졌으면 **안전한 쪽**으로
    안전 모드로 켠다 - 아무도 모르게 같은 충돌을 되풀이하지 않게. 화면에는 안전 모드 띠가 남는다.
    안전 모드는 **이번 한 번만**이다. 다음에 보통으로 켜면 원래대로다."""
    streak = 0
    try:
        from backend import launch_guard
        streak = launch_guard.note_launch(_data_dir())
        crash_loop = launch_guard.should_offer(streak)
    except Exception:
        crash_loop = False
    if os.environ.get("ORNEL_SAFE_MODE") == "1":
        os.environ.setdefault("ORNEL_SAFE_MODE_REASON", "arg")
        return
    unattended = bool(globals().get("LAUNCHED_BY_AGENT") or globals().get("LAUNCHED_QUIETLY"))
    reason = None
    if not unattended and (globals().get("_CTRL_AT_LAUNCH") or _ctrl_held()):
        reason = "ctrl"
    elif crash_loop:
        reason = "crash_loop"
    if reason is None:
        return
    if unattended:
        os.environ["ORNEL_SAFE_MODE"] = "1"
        os.environ["ORNEL_SAFE_MODE_REASON"] = reason
        print(f"[Ornel] 연달아 켜자마자 꺼져({streak}번) 사람 없이 켜는 이번 실행은 안전 모드로 켭니다.")
        return
    message = (SAFE_MODE_TEXT[reason] + "\n\n안전 모드로 켤까요?\n\n"
               "안전 모드는 AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기를 끈 채 "
               "켭니다. 매크로는 그대로 있고 만들기·실행도 됩니다.\n"
               "이번 한 번만 그렇게 켜집니다. 다음에 안전 모드 없이 켜면 원래대로 돌아옵니다.\n\n"
               "[예] 안전 모드로 켜기    [아니요] 안전 모드 끄고 켜기")
    try:
        import ctypes
        # MB_YESNO | MB_ICONQUESTION | MB_SETFOREGROUND | MB_TOPMOST - 맨 앞에 뜬 시작 화면에 가리지 않게
        answer = ctypes.windll.user32.MessageBoxW(0, _tr(message), _tr("RUNNIVE 안전 모드"),
                                                  0x4 | 0x20 | 0x10000 | 0x40000)
    except Exception:
        answer = 0
    if answer == 6:  # IDYES
        os.environ["ORNEL_SAFE_MODE"] = "1"
        os.environ["ORNEL_SAFE_MODE_REASON"] = reason


if __name__ == '__main__':
    # AI가 부르는 바람에 켜진 실행인가? 그렇다면 화면에 아무것도 내밀지 않는다.
    # 사용자는 Ornel을 연 적이 없다 - 다른 일을 하는 중에 창이 튀어나오거나 포커스를
    # 빼앗기면 그 자체가 사고다. 서버, MacroEngine, 권한 검사는 평소와 똑같이 돈다.
    # 사람이 답해야 하는 순간에만 구석에 작은 알림이 뜨고(backend/app_notifier.py),
    # 사용자가 [검토]를 눌러야 이 창이 나타난다.
    LAUNCHED_BY_AGENT = os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1"
    # 🛟 `Ornel.exe --safe-mode` - 켜자마자 문제가 나면 예약·텔레그램·매크로 단축키를 끈 채 켠다(4차 점검 F1).
    if "--safe-mode" in sys.argv[1:]:
        os.environ["ORNEL_SAFE_MODE"] = "1"
    # 🔁 사람이 누르지 않고 켜진 실행(4차 점검 A8·B7): 업데이트 뒤 Windows가 다시 켰거나, 로그인할 때 켜졌다.
    LAUNCHED_QUIETLY = next((arg for arg in sys.argv[1:] if arg in ("--after-update", "--startup")), None)
    if not LAUNCHED_QUIETLY and not LAUNCHED_BY_AGENT:
        # 스토어판은 로그인 때 켤 때 인자를 못 받는다 - 켜진 까닭(StartupTask)을 물어본다(4차 점검 B7).
        try:
            from backend import startup_launch as _startup_launch
            if _startup_launch.launched_at_sign_in():
                LAUNCHED_QUIETLY = "--startup"
        except Exception:
            pass
    if LAUNCHED_QUIETLY:
        os.environ["ORNEL_LAUNCH_REASON"] = LAUNCHED_QUIETLY.lstrip("-")

    # 시작 화면은 무거운 import보다 먼저 이미 띄웠다(_start_splash). 여기서는 실제 단계만 알린다.

    # --- Capture the low-level keyboard hook handle as it gets installed ---
    # The `keyboard` library's own atexit cleanup is broken (upstream bug in
    # _winkeyboard.py: it registers UnhookWindowsHookEx with the hook *callback* instead
    # of the hook *handle*, so it always fails silently), which means its global
    # WH_KEYBOARD_LL hook stays installed until the OS finishes tearing the process down.
    # ExitProcess kills the hook's listener thread first and then spends seconds in DLL
    # detach (WebView2/.NET), and during that window every keystroke system-wide stalls
    # against the orphaned hook - the "keyboard lags right after closing the app" bug.
    # (The `mouse` library registers its atexit cleanup with the correct handle, so mouse
    # hooks clean up fine on their own.) The hook handle is a local variable inside the
    # library, so the only way to unhook it properly is to capture it at install time.
    _kb_hook_handles = []
    try:
        import keyboard._winkeyboard as _winkb
        _real_set_hook = _winkb.SetWindowsHookEx
        def _capturing_set_hook(*args):
            h = _real_set_hook(*args)
            _kb_hook_handles.append(h)
            return h
        _winkb.SetWindowsHookEx = _capturing_set_hook
    except Exception as e:
        print("keyboard hook capture patch failed:", e)

    def unhook_captured_keyboard_hooks():
        # Safe from any thread; idempotent (list cleared after use). Must run while the
        # process is still healthy - after this, keystrokes bypass the app entirely.
        try:
            import ctypes as _ct
            while _kb_hook_handles:
                h = _kb_hook_handles.pop()
                if h:
                    _ct.windll.user32.UnhookWindowsHookEx(h)
        except Exception:
            pass

    # ── 나 하나뿐인가 ────────────────────────────────────────────────────────
    # 포트를 두드려 짐작하지 않는다. 자물쇠는 만드는 순간이 곧 잡는 순간이라 틈이 없다.
    # (왜 포트로는 안 되는지, 무엇을 실측했는지는 _claim_single_instance 주석에 있다.)
    if not _claim_single_instance() and not _wait_for_running_instance():
        sys.exit(0)        # 이미 떠 있던 Ornel이 창을 보였다 - 조용히 물러난다

    # 🛟 안전 모드로 켤지 - 예약·매크로 단축키를 켜는 서버보다 **먼저** 정한다(backend/launch_guard.py).
    _choose_safe_mode()

    # 자물쇠는 내 것이다. 이제 포트만 정하면 된다.
    # **확인과 동시에 자리를 잡는다.** 확인만 하고 놓으면 그 틈에 다른 프로그램이
    # 들어온다 (_claim_port 주석 참고).
    _server_socket = _claim_port(DEFAULT_PORT)
    if _server_socket is None:
        # 남이 8000을 쓰고 있다. 예전에는 여기서 "그 프로그램을 끄거나 PC를 다시
        # 시작하라"며 시작을 포기했다 - 8000은 파이썬 개발 서버·Jupyter 같은 흔한
        # 도구들이 기본으로 쓰는 포트라, **사용자 잘못이 아닌 이유로 앱이 안 켜지는**
        # 일이 된다. 스토어로 배포하면 사용자가 무엇을 돌리는지 알 수도 없다.
        # 이제는 빈 포트로 물러난다. 화면(main.js/overlay.js)은 location.origin을
        # 쓰므로 어느 포트로 열리든 알아서 따라온다.
        _fallback, _server_socket = _claim_free_port()
        if _fallback is None:
            _close_splash()
            _fatal("RUNNIVE를 시작할 수 없습니다",
                   f"{DEFAULT_PORT}번을 비롯해 사용할 수 있는 포트를 찾지 못했습니다.\n\n"
                   "PC를 다시 시작한 뒤 열어 주세요.")
            sys.exit(1)
        _use_port(_fallback)
        print(f"[Ornel] {DEFAULT_PORT}번을 다른 프로그램이 사용하고 있어 {APP_PORT}번으로 시작합니다.")

    # 실제로 연 포트를 남긴다. 나중에 켜진 프로세스와 AI 다리가 여기를 보고 찾아온다.
    _write_runtime_port(APP_PORT)

    # 앱 창만 아는 세션 비밀값을 서버를 열기 **전에** 켠다(backend/session_secret.py). 같은 PC의 다른 Windows
    # 계정이 127.0.0.1로 매크로를 시작하거나 상태를 읽지 못하게 한다. 파일에는 쓰지 않는다.
    from backend import session_secret
    session_secret.enable()

    # Start the backend server in a separate thread.
    # 쥐고 있던 소켓을 그대로 넘긴다 - 여기서 다시 bind하면 애써 없앤 틈이 되살아난다.
    server_thread = threading.Thread(
        target=start_server, args=(_server_socket,), daemon=True)
    server_thread.start()
    # 창 부품(.NET·WebView2를 다루는 pywebview winforms)을 서버가 준비되는 **동안** 미리 불러 둔다(2026-12-10).
    # 예전에는 서버가 대답한 뒤에야 webview.start()가 이것을 불렀다 - 이 PC 실측으로 그 자리에서 3초쯤 더 기다렸다.
    # 불러오기만 한다(창은 만들지 않는다 - 창은 pywebview가 자기 STA 스레드에서 만든다). 여기서 실패하면 조용히
    # 넘어간다: 아래 webview.start()가 같은 import를 다시 하며 진짜 오류를 그대로 알린다.
    def _preload_window_parts():
        try:
            import webview.platforms.winforms  # noqa: F401
        except BaseException:
            pass
    threading.Thread(target=_preload_window_parts, name="ornel-preload-window", daemon=True).start()
    # 실제 단계: 서버 스레드가 자동화 엔진(backend.server → macro_core)을 불러오고 서버를 연다.
    _splash_say("STAGE engine")

    import time
    # 고정 대기 대신 실제로 응답할 때까지 기다린다(_wait_for_our_server 참고).
    if not _wait_for_our_server():
        _close_splash()
        _server_detail = f"\n\n기술 정보: {_SERVER_START_ERROR}" if _SERVER_START_ERROR else ""
        _fatal("RUNNIVE를 시작할 수 없습니다",
               "내부 서버가 시간 안에 준비되지 않았습니다.\n\n"
               "백신이나 방화벽이 RUNNIVE를 차단하고 있지 않은지 확인한 뒤 다시 실행해 주세요.\n"
               "다시 시작해도 실행되지 않으면 Ctrl 키를 누른 채 실행해 안전 모드로 시작하세요."
               + _server_detail)
        sys.exit(1)
    # 실제 단계: 서버가 응답한다. 이제 창(WebView2)을 만들고 화면을 불러온다.
    _splash_say("STAGE window")

    # Create the Desktop window wrapper
    # We use a clean, minimalist window style for the Apple-like feel
    import webview      # 보통은 위 _preload_window_parts가 이미 불러 두었다
    window = webview.create_window(
        'RUNNIVE',
        # 세션 비밀값은 주소의 # 뒤에만 싣는다 - 서버로 가지 않고 이 창의 화면만 안다(frontend/session.js).
        APP_URL + "/" + session_secret.fragment(),
        width=1000,
        height=700,
        min_size=(900, 500),
        resizable=True,
        text_select=True,          # 화면 글자를 드래그해 선택·복사할 수 있게(pywebview 기본값은 막는다)
        background_color='#FFFFFF',
        # AI가 부른 실행이면 창을 만들되 보여주지는 않는다. /api/app/show가 부를 때
        # (알림의 [검토], 또는 사용자가 Ornel을 직접 다시 실행) 비로소 나타난다.
        hidden=LAUNCHED_BY_AGENT,
        # 업데이트 뒤 Windows가 다시 켰거나(--after-update) 로그인 때 켜졌으면(--startup) 작업 표시줄에만 둔다.
        minimized=LAUNCHED_QUIETLY and not LAUNCHED_BY_AGENT,
    )
    import backend.server as server
    server.webview_window = window
    # 창이 숨어 있다는 걸 서버도 알아야 한다. 서버 곳곳의 "창 복원"(녹화·좌표 캡처·엔진
    # 정지 후)은 *우리가 잠깐 숨긴 사용자의 창을 제자리로*라는 뜻인데, 이걸 안 알려주면
    # 같은 코드가 **사용자가 한 번도 연 적 없는 창을 화면에 내민다**. AI가 매크로를 돌리고
    # 끝나는 순간이 가장 잦은 경로였다. /api/app/show가 불리면 서버가 스스로 끈다.
    server.window_hidden_from_user = LAUNCHED_BY_AGENT
    # 숨어 있는 동안 알림 영역에 아이콘을 둔다 - 사용자가 Ornel이 켜져 있는 줄 알고, 눌러서 열 수 있게(4차 점검 B7).
    server.show_tray_while_hidden()

    def on_loaded():
        # 화면이 다 떴다 - 곧바로 닫는다. 예전에는 "100%를 잠깐 보여 주려고" 0.2초를 더 두었는데,
        # 그동안 시작 화면이 이미 뜬 본 창을 가렸다(그때는 맨 위 고정이었다). 애니메이션이 끝나기를 기다리지도 않는다.
        _close_splash()
    window.events.loaded += on_loaded
    
    def on_closing():
        if _ask_before_closing() is False:
            return False
        _close_cleanup()

    def _ask_before_closing():
        # Runs on the MAIN window's closing event, before pywebview destroys the window.
        #
        # 0) 저장 안 한 변경이 있으면 먼저 물어본다. pywebview는 closing 핸들러가 False를
        #    반환하면 닫기를 취소한다(webview/event.py의 Event.set 참고 - 이 이벤트는
        #    should_lock=True라 UI 스레드에서 동기 실행되므로 여기서 모달을 띄워도 안전하다).
        #    이게 없으면 창을 닫는 것만으로 몇 시간치 작업이 아무 경고 없이 사라졌다.
        #    AI 이어가기 예약이 남아 있으면 그것도 알린다 - 예약은 매크로와 따로 남지만,
        #    앱이 꺼져 있으면 안 나간다(무엇을 물을지는 server.closing_notice가 정한다).
        #    물을 게 있으면 Ornel 화면 안의 대화상자로 묻는다(저장하고 닫기 / 저장하지 않고 닫기 /
        #    계속 편집). 이번 닫기는 멈추고, 사용자가 고르면 화면이 /api/app/close로 다시 닫는다
        #    - 그때는 consume_close_confirmation()이 True라 여기를 그냥 지나간다. 화면이 없거나
        #    응답이 없을 때만 예전 기본 확인창을 쓴다(앱을 못 닫는 상태를 만들지 않는다).
        if server.session_ending():
            return True    # 스토어 업데이트·Windows 종료 - 묻지 않는다(30초 안에 안 닫히면 강제로 끝난다, 4차 점검 A8)
        try:
            notice = server.closing_notice()
            if notice is not None and not server.consume_close_confirmation():
                if server.request_close_confirmation():
                    return False   # 화면의 대화상자가 답할 때까지 닫지 않는다
                keep_open = not window.create_confirmation_dialog(*notice)
                if keep_open:
                    return False   # 닫기 취소 - 아래 정리 작업도 하면 안 된다
        except Exception:
            pass   # 확인창을 못 띄우는 상황에서 창이 안 닫히는 게 더 나쁘다 - 그냥 진행
        return True

    _cleanup_done = []

    def _close_cleanup():
        if _cleanup_done:
            return
        _cleanup_done.append(True)
        server.app_closing = True   # 이제부터 '창을 보여달라'는 부탁을 받지 않는다(_wait_for_running_instance 참고)
        server._scenes.close()  # 녹화 중 닫아도 먼저 촬영을 끝낸다
        server.hide_tray()      # 알림 영역 아이콘을 남기지 않는다(마우스를 올려야 사라지는 유령 아이콘)
        server.hide_notify_tray()   # 💻 PC 화면 알림 아이콘도
        # 돌고 있는 실행을 멈추고 눌린 키·마우스 버튼을 놓는다. 예전엔 실행 중에 닫으면 엔진을 멈추지 않고
        # 프로세스가 끝나, 녹화 재생 중 누른 Shift나 끌던 마우스 버튼이 눌린 채 남았다.
        try:
            runtime = getattr(server, "agent_runtime", None)
            if runtime is not None and runtime.has_active_run():
                runtime.stop_active()
            eng = getattr(server, "engine", None)
            if eng is not None:
                if getattr(eng, "is_running", False):
                    eng.stop_macro()
                eng._release_held_inputs()
        except Exception:
            pass
        # 정상 종료 경로다. 자동 저장본을 지운다 - 남겨두면 다음 실행 때 "비정상 종료였다"로
        # 오해해서 복구를 제안한다(자동 저장은 크래시 대비용이지 세션 이어하기가 아니다).
        try:
            if not server.session_ending():     # 업데이트·Windows 종료로 닫히면 자동 저장본을 남긴다(A8)
                server.clear_autosave()
        except Exception:
            pass
        #
        # 1) Destroy the floating execution-overlay window if it's open: webview.start() only
        #    returns once ALL windows are closed, so a live overlay would keep this process -
        #    and its global mouse/keyboard hooks - alive as an invisible zombie after the main
        #    window is gone. A zombie process whose hook threads stop being serviced makes
        #    Windows stall EVERY system-wide mouse/keyboard event against the dead hook: the
        #    "mouse keeps stuttering after closing the app" bug.
        try:
            from backend import execution_overlay_window
            execution_overlay_window.hide_overlay()
        except Exception:
            pass
        # 2) Unhook all global hooks NOW, while their listener threads are still alive and
        #    pumping messages - the only safe moment. (This used to TerminateThread every
        #    non-main thread instead, which is exactly backwards: it killed the hook listener
        #    threads outright, leaving their low-level hooks installed with no thread to
        #    service them, and could even kill a thread mid-GIL and deadlock the process so
        #    it never reached ExitProcess - making the stutter permanent until the zombie
        #    process was killed from task manager.)
        try:
            import mouse
            mouse.unhook_all()
        except Exception:
            pass
        try:
            import keyboard
            keyboard.unhook_all()
        except Exception:
            pass
        # 3) Actually remove the OS-level keyboard hook by handle (unhook_all above only
        #    clears the Python-side handlers; the hook itself would otherwise survive
        #    until process teardown - see the capture patch near the top).
        unhook_captured_keyboard_hooks()
        # 4) 정상으로 닫았다고 적는다 - 다음에 켤 때 '지난번 제대로 안 닫힘'으로 보지 않는다(4차 점검 F1).
        try:
            if getattr(server, "crash_log", None) is not None:
                server.crash_log.end_session()
        except Exception:
            pass
        try:
            from backend import launch_guard
            launch_guard.mark_healthy(_data_dir())   # 🛟 정상으로 닫았다 - '켜자마자 꺼짐'으로 세지 않는다
        except Exception:
            pass

    window.events.closing += on_closing

    def _install_session_end_guard():
        """스토어 업데이트·Windows 종료(WM_QUERYENDSESSION → WinForms CloseReason.WindowsShutDown)엔 묻지 않고 닫힌다
        (4차 점검 A8). 저장 안 한 변경이 있으면 on_closing이 닫기를 취소하는데, 그러면 Windows가 30초 뒤 강제로 끝내
        눌린 키·훅이 남았다. pywebview의 닫기 처리 **뒤에** 붙어, 종료 때만 취소를 되돌리고 정리를 한다."""
        form = getattr(window, "native", None)
        if form is None or getattr(form, "_ornel_session_guard", False):
            return
        try:
            from System.Windows.Forms import CloseReason, FormClosingEventHandler

            def _on_form_closing(_sender, args):
                if args.CloseReason != CloseReason.WindowsShutDown:
                    return
                try:
                    server.prepare_for_session_end()
                except Exception:
                    pass
                args.Cancel = False
                _close_cleanup()
            form.FormClosing += FormClosingEventHandler(_on_form_closing)
            form._ornel_session_guard = True
        except Exception as exc:
            print(f"[Ornel] 종료 감시를 붙이지 못했습니다: {exc}")
    for _event_name in ("before_show", "shown"):
        _event = getattr(window.events, _event_name, None)
        if _event is not None:
            _event += _install_session_end_guard

    # 스토어 업데이트·재부팅으로 닫힌 뒤 Windows가 다시 켜 준다(본 앱만 - AI가 부른 숨은 실행은 AI가 다시 부른다).
    # 다시 켤 때는 창을 최소화로 띄운다(--after-update). 충돌·멈춤으로는 다시 켜지 않는다(RESTART_NO_CRASH|NO_HANG).
    if not LAUNCHED_BY_AGENT:
        try:
            import ctypes as _ctypes_restart
            _ctypes_restart.windll.kernel32.RegisterApplicationRestart("--after-update", 1 | 2)
        except Exception:
            pass
    
    # Catch console close event to gracefully terminate hooks even if user closes the black terminal window
    import ctypes
    from ctypes import wintypes
    def console_ctrl_handler(ctrl_type):
        if ctrl_type in (0, 2, 5, 6):  # CTRL_C, CTRL_CLOSE, CTRL_LOGOFF, CTRL_SHUTDOWN
            # Unhook while the listener threads are still alive (same reasoning as on_closing -
            # no TerminateThread here either), then let Windows' default handler kill the
            # process, which frees any remaining hooks atomically.
            try:
                import mouse
                mouse.unhook_all()
            except Exception: pass
            try:
                import keyboard
                keyboard.unhook_all()
            except Exception: pass
            unhook_captured_keyboard_hooks()
            try:
                import atexit
                atexit._run_exitfuncs()
            except Exception: pass
        return False
    
    global_ctrl_handler = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(console_ctrl_handler)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(global_ctrl_handler, True)

    # (소스 코드 자동 백업 auto_backup.py는 2026-09-06에 지웠다. git이 같은 일을 더 잘한다 -
    #  변경 단위가 커밋이라 무엇이 왜 바뀌었는지 남고, GitHub에 있어 이 PC가 망가져도 남는다.
    #  실측으로도 8/26 이후 11일간 백업 0개인 동안 git에는 커밋 38개가 쌓여 있었다.
    #  사용자 매크로 자동 저장은 이것과 별개이며 backend/server.py에 그대로 있다.)

    # Start the webview GUI (blocks until ALL windows - main + overlay - are closed;
    # on_closing above already destroyed the overlay and unhooked the global hooks)
    webview.start()

    # Safety net in case the window was destroyed without the closing event firing
    # (idempotent - on_closing already cleared the list on the normal path).
    unhook_captured_keyboard_hooks()

    # Run whatever atexit handlers exist (cheap; this is also what properly unhooks the
    # mouse library's hook - its atexit registration, unlike keyboard's, uses the correct
    # handle), then exit the process immediately. All input hooks are gone by this point,
    # so however long ExitProcess's DLL teardown takes, system input stays smooth.
    try:
        import atexit
        atexit._run_exitfuncs()
    except Exception:
        pass
    import ctypes
    ctypes.windll.kernel32.ExitProcess(0)
