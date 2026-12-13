# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 앱 브라우저의 창 프로세스 (`Ornel.exe --app-browser-window <부모pid> <저장폴더>`).

진짜 WebView2 창 하나를 띄우고, 그 창의 HWND를 표준 출력에 한 줄(JSON)로 알린 뒤 기다린다.
Ornel 본체(backend/app_browser.py)가 이 창을:
  - Ornel 창 안에 끼워 넣거나(SetParent) - "Ornel 안에 붙이기"
  - 보통 창으로 두고                        - "창으로 분리"
Playwright로 조종한다. 조종 통로 번호는 본체가 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS로
**이 프로세스에만** 준다 - Ornel 본창의 화면은 통로에 노출되지 않는다.

본체가 죽으면(강제 종료·충돌) 이 창도 스스로 닫는다. 안 그러면 조종 통로가 열린 브라우저가
주인 없이 남는다.
"""

import json
import os
import sys
import threading

def _offscreen_x():
    """모든 모니터를 합친 영역의 오른쪽 바깥. 본체가 붙이거나(Ornel 안) 제자리로 옮기기(창 모드)
    전에 사용자 눈앞에서 한 번 번쩍이지 않게 하려는 것이다. -32000 같은 값은 Windows가 "최소화된
    창의 자리"로 쓰는 값이라 피한다."""
    try:
        import ctypes
        m = ctypes.windll.user32.GetSystemMetrics
        return m(76) + m(78) + 200   # SM_XVIRTUALSCREEN + SM_CXVIRTUALSCREEN
    except Exception:
        return 20000


def _watch_parent(parent_pid):
    import ctypes
    SYNCHRONIZE = 0x00100000
    handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, parent_pid)
    if not handle:
        os._exit(0)
    ctypes.windll.kernel32.WaitForSingleObject(handle, 0xFFFFFFFF)
    os._exit(0)


def _clear_browsing_data(window, kinds=None):
    """이 브라우저 전용 저장 폴더(프로필)의 데이터를 WebView2 공식 기능으로 지운다.

    kinds 없음 - "브라우저 데이터 지우기"(수동): Profile.ClearBrowsingDataAsync() = 프로필 전체(AllProfile).
      쿠키, 사이트 저장소(localStorage·IndexedDB·파일 시스템·캐시 저장소 등), 디스크 캐시, 방문·다운로드
      기록, 자동 완성·비밀번호 자동 저장, 사이트 권한 설정.
    kinds="site-session" - "로그인 유지: Ornel 끌 때까지"(닫을 때 자동): AllSite | ServiceWorkers.
      쿠키와 사이트 저장소(AllDomStorage: 파일 시스템·IndexedDB·localStorage·WebSQL·캐시 저장소)와 서비스
      워커만. 방문·다운로드 기록, 자동 완성, 디스크 캐시, 설정은 그대로 둔다.
    **이 프로필만** 대상이다 - 평소 Edge·Chrome은 다른 폴더다. 켜져 있는 채로 부르는 것이 공식
    방법이다(폴더를 지우면 쓰는 중인 파일 때문에 깨진다)."""
    from System import Func, Type   # pywebview가 이미 .NET을 올려 두었다

    form = window.native
    box = {}
    selected = None
    if kinds == "site-session":
        from Microsoft.Web.WebView2.Core import CoreWebView2BrowsingDataKinds as Kinds
        selected = Kinds.AllSite | Kinds.ServiceWorkers
    elif kinds is not None:
        raise ValueError(f"알 수 없는 지우기 범위: {kinds}")

    def start():
        profile = form.browser.webview.CoreWebView2.Profile
        box["task"] = profile.ClearBrowsingDataAsync() if selected is None else profile.ClearBrowsingDataAsync(selected)

    form.Invoke(Func[Type](start))   # WebView2는 화면 스레드에서만 부를 수 있다
    if not box["task"].Wait(60000):
        raise TimeoutError("브라우저 데이터 지우기가 60초 안에 끝나지 않았습니다.")


# 🌐 이 창이 갈 수 있는 곳(2026-12-01 보안 검토). 조종 통로(디버깅 포트)에는 잠금이 없어 같은 PC의 다른 Windows 계정
# 프로그램도 붙을 수 있다 - 예전엔 그 프로그램이 file:// 로 이 계정의 파일(열쇠 파일·문서)을 열어 읽을 수 있었다.
# 그래서 창 자체가 웹(http·https)과 빈 페이지만 연다. 사람이 🌐 패널의 '파일 열기'로 고른 HTML은 본체가 그 주소를
# 'allow-file'로 먼저 알려 준 것만 연다. 막는 일은 WebView2가 한다(조종 통로로 온 이동도 여기를 지난다).
_ALLOWED_FILE_URIS = set()
_ALLOWED_SCHEMES = ("http", "https", "about", "blob")


def navigation_allowed(uri):
    text = str(uri or "")
    scheme = text.split(":", 1)[0].lower() if ":" in text else ""
    if scheme in _ALLOWED_SCHEMES:
        return True
    return scheme == "file" and text.casefold() in _ALLOWED_FILE_URIS


def _install_guards(window):
    """창의 WebView2에 이동 검사를 건다. 화면 스레드에서만 걸 수 있다. 실패하면 예외를 낸다(창을 쓰지 않게)."""
    from System import Boolean, Func

    form = window.native

    def on_navigation(sender, args):
        try:
            if not navigation_allowed(str(args.Uri)):
                args.Cancel = True
        except Exception:
            args.Cancel = True          # 판단하지 못하면 막는다

    def install():
        core = form.browser.webview.CoreWebView2
        if core is None:
            return False              # 아직 준비 중 - 잠시 뒤 다시
        core.NavigationStarting += on_navigation
        core.FrameNavigationStarting += on_navigation
        return True

    import time
    deadline = time.monotonic() + 20
    while not bool(form.Invoke(Func[Boolean](install))):
        if time.monotonic() > deadline:
            raise RuntimeError("브라우저가 준비되지 않아 이동 검사를 걸지 못했습니다.")
        time.sleep(0.1)


def _serve_commands(window):
    """본체(backend/app_browser.py)가 표준 입력으로 보내는 명령을 한 줄(JSON)씩 받아 답한다.
    지금은 "clear-browsing-data" 하나뿐이다 - Playwright(CDP)로는 사이트 하나씩만 지울 수 있다."""
    for line in sys.stdin:
        try:
            command = json.loads(line)
        except ValueError:
            continue
        reply = {"id": command.get("id")}
        try:
            if command.get("cmd") == "clear-browsing-data":
                _clear_browsing_data(window, command.get("kinds"))
                reply["ok"] = True
            elif command.get("cmd") == "allow-file":
                uri = str(command.get("uri") or "")
                if not uri.lower().startswith("file:"):
                    raise ValueError("file: 주소만 허락할 수 있습니다.")
                _ALLOWED_FILE_URIS.add(uri.casefold())
                reply["ok"] = True
            else:
                reply.update(ok=False, error=f"알 수 없는 명령: {command.get('cmd')}")
        except Exception as exc:
            reply.update(ok=False, error=str(exc))
        print(json.dumps(reply, ensure_ascii=False), flush=True)


def main(argv):
    parent_pid = int(argv[0])
    storage = argv[1]
    os.makedirs(storage, exist_ok=True)
    threading.Thread(target=_watch_parent, args=(parent_pid,), daemon=True).start()

    import webview
    # 📥 파일 받기를 허락한다(4차 점검 A9) - pywebview 기본값이 받기를 취소해서 '보고서 받기' 클릭이 조용히 아무 일도 안 했다.
    # 받은 파일은 WebView2 기본대로 사용자의 '다운로드' 폴더에 저장된다.
    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(
        "Ornel 앱 브라우저", "about:blank", x=_offscreen_x(), y=0,
        width=1100, height=760, min_size=(360, 240), focus=False, background_color="#FFFFFF")

    def report():
        try:
            handle = int(window.native.Handle.ToInt64())
            _install_guards(window)       # 본체가 조종 통로에 붙기 **전에** 건다
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)
            return
        print(json.dumps({"hwnd": handle}), flush=True)
        threading.Thread(target=_serve_commands, args=(window,), daemon=True).start()

    window.events.shown += lambda: threading.Timer(0.2, report).start()
    # 쿠키·로그인은 이 폴더에 남는다(private_mode=False) - 다시 켜도 로그인이 이어진다.
    webview.start(gui="edgechromium", private_mode=False, storage_path=storage)


if __name__ == "__main__":
    main(sys.argv[1:])
