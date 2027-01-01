# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in browser session with semantic Playwright locators.

The session belongs to one macro worker thread. Legacy CDP actions never use it.
"""

import math
import os
import re
import shutil
import tempfile
import threading
import time
from urllib.parse import urlsplit


TARGET_KINDS = ("role", "text", "label", "placeholder", "test_id", "css")
OPS = ("goto", "click", "fill", "read", "wait_for", "exists", "wait_download")

# 이름 없이 '그 종류의 첫 번째 것'을 찾아도 되는 동작(2026-11-08 처음 쓰는 사람 시험: 넘어간 페이지의 큰 제목을 읽으려는데
# 제목 글을 미리 적으라고 해 CSS로 돌아가야 했다). 누르기·넣기는 엉뚱한 것을 건드리지 않게 이름이 꼭 필요하다.
# script_format._NAMELESS_BROWSER_OPS·화면(saveBrowser)·AI 매크로(simple_workflows)가 같은 규칙을 쓴다.
NAMELESS_OPS = ("read", "exists", "wait_for")


def name_optional(op, kind):
    """대상 이름을 비워도 되는가 - 종류(role)로 찾는 읽기·있는지 확인·기다리기만."""
    return kind == "role" and op in NAMELESS_OPS

_OBSERVE_SCRIPT = """({maxChars, maxElements}) => {
  const visible = el => {
    if (!el || el.closest('[data-private], [aria-hidden="true"]')) return false;
    const style = getComputedStyle(el);
    return style.display !== 'none' && style.visibility !== 'hidden'
      && el.getClientRects().length > 0;
  };
  const parts = [];
  let size = 0;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode() && size < maxChars) {
    const node = walker.currentNode;
    const parent = node.parentElement;
    if (!parent || parent.closest('script, style, input, textarea, select, [data-private]')
        || !visible(parent)) continue;
    const value = (node.textContent || '').replace(/\\s+/g, ' ').trim();
    if (!value) continue;
    const clipped = value.slice(0, maxChars - size);
    parts.push(clipped);
    size += clipped.length;
  }
  const elements = [];
  const nodes = document.querySelectorAll('button, a, input, select, textarea, [role]');
  for (const el of nodes) {
    if (elements.length >= maxElements) break;
    if (!visible(el) || el.matches('input[type="password"], [data-private]')) continue;
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute('role') || (tag === 'a' ? 'link'
      : tag === 'button' ? 'button' : tag === 'select' ? 'combobox'
      : tag === 'textarea' ? 'textbox' : tag === 'input' ? 'textbox' : 'generic');
    const name = (el.getAttribute('aria-label') || el.labels?.[0]?.innerText
      || el.innerText || el.getAttribute('placeholder') || '').replace(/\\s+/g, ' ').trim();
    if (!name) continue;
    elements.push({role, name: name.slice(0, 120), enabled: !el.disabled,
      visible: true});
  }
  return {url: location.href, title: document.title,
    text: parts.join(' ').slice(0, maxChars), elements};
}"""


# 로그인 화면 알아보기(웹 단계가 실패했을 때만 본다). 칸에 든 값은 읽지 않는다 - 비밀번호 칸이 **보이는지**와 주소만.
_LOGIN_SCRIPT = """() => {
  const shown = el => { const s = getComputedStyle(el);
    return s.display !== 'none' && s.visibility !== 'hidden' && el.getClientRects().length > 0; };
  return {password: [...document.querySelectorAll('input[type="password"]')].some(shown), url: location.href};
}"""
_LOGIN_URL = re.compile(
    r"(?:^|[/._-])(?:login|log-in|signin|sign-in|logon|sso|oauth2?|authorize|auth)(?:$|[/._-])", re.I)


def login_state(page):
    """지금 페이지가 로그인 화면처럼 보이나 → None 또는 짧은 이유. 주소는 호스트·경로만 본다(?뒤는 안 봄 -
    `?next=/login` 같은 돌아갈 주소에 속지 않게). 못 보면 None(로그인 화면이라고 짐작하지 않는다)."""
    try:
        info = page.evaluate(_LOGIN_SCRIPT) or {}
    except Exception:
        return None
    if info.get("password"):
        return "비밀번호 입력란이 보입니다"
    parts = urlsplit(str(info.get("url") or ""))
    if parts.scheme in ("http", "https") and _LOGIN_URL.search(parts.netloc + parts.path):
        return "주소가 로그인 페이지입니다"
    # 로그인 칸이 페이지 안의 작은 창(iframe)에 있는 사이트도 있다 - 다른 주소의 창이어도 Playwright로는 볼 수 있다.
    try:
        frames = list(getattr(page, "frames", None) or [])[1:]
    except Exception:
        frames = []
    for frame in frames[:10]:
        try:
            inner = frame.evaluate(_LOGIN_SCRIPT) or {}
        except Exception:
            continue
        if inner.get("password"):
            return "페이지 안 창에 비밀번호 입력란이 보입니다"
        inner_parts = urlsplit(str(inner.get("url") or ""))
        if inner_parts.scheme in ("http", "https") and _LOGIN_URL.search(inner_parts.netloc + inner_parts.path):
            return "페이지 안 창이 로그인 페이지입니다"
    return None


def _profile_dir():
    data_dir = os.environ.get("ORNEL_DATA_DIR") or os.environ.get("AUTOMOUSE_DATA_DIR")
    if not data_dir:
        local = os.environ.get("LOCALAPPDATA")
        if local and os.path.isdir(local):
            data_dir = os.path.join(local, "Ornel")
        else:
            data_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(os.path.abspath(data_dir), "browser_profile")


def _start_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "관리형 브라우저를 사용할 수 없습니다 (Playwright가 설치되지 않았습니다).") from exc
    return sync_playwright().start()


def edge_remote_debugging_blocked():
    """회사 정책(그룹 정책)이 Edge 원격 디버깅을 껐나(4차 점검 C4). 꺼져 있으면 --remote-debugging-port·pipe가 모두 막혀
    Ornel이 Edge를 조종할 수 없다. 레지스트리를 읽기만 한다(스토어판에서도 된다). 확인 못 하면 False."""
    try:
        import winreg
    except ImportError:
        return False
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, r"SOFTWARE\Policies\Microsoft\Edge") as key:
                value, _kind = winreg.QueryValueEx(key, "RemoteDebuggingAllowed")
        except OSError:
            continue
        try:
            if int(value) == 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


from dataclasses import dataclass


@dataclass(frozen=True)
class SceneCandidate:
    role: str
    rect: tuple
    label: str


_SCENE_VISIBLE = r"""([left,top,right,bottom]) => {
    if (document.visibilityState !== 'visible' || window !== topWindow()) return null;
    function topWindow() { return window.top; }
    const result = [];
    const roles = {BUTTON:'button',A:'link',LABEL:'text',SPAN:'text',P:'text',DIV:'text',
                   H1:'heading',H2:'heading',H3:'heading',TD:'cell',TH:'cell',LI:'text'};
    const region = r => r.width>0 && r.height>0 && r.left>=left && r.top>=top &&
        r.right<=Math.min(right,innerWidth) && r.bottom<=Math.min(bottom,innerHeight);
    const blocked = 'input,textarea,select,option,script,style,[contenteditable],[hidden],'+
        '[inert],[aria-hidden="true"],[data-private],iframe,canvas,dialog,svg';
    const nodes = document.querySelectorAll('button,a,label,span,p,div,h1,h2,h3,td,th,li');
    for (let i=0;i<Math.min(nodes.length,3000) && result.length<100;i++) {
        const el = nodes[i];
        if (el.closest(blocked) || !Object.hasOwn(roles,el.tagName)) continue;
        const box = el.getBoundingClientRect();
        if (!region(box)) continue;
        let hidden=false;
        for (let a=el;a;a=a.parentElement) {
            const css=getComputedStyle(a);
            if (css.visibility!=='visible'||css.opacity==='0'||css.display==='none'||
                css.contentVisibility==='hidden'||css.clipPath!=='none'||css.filter!=='none'||
                css.color==='rgba(0, 0, 0, 0)'||css.fontSize==='0px') {hidden=true;break;}
        }
        if (hidden) continue;
        const parts=[];
        for (const child of el.childNodes) {
            if (child.nodeType!==Node.TEXT_NODE) continue;
            const range=document.createRange();
            range.selectNodeContents(child);
            const spans=[...range.getClientRects()];
            if (!spans.length || !spans.every(r=>region(r) && [0.1,0.5,0.9].every(f=>
                document.elementFromPoint(r.left+r.width*f,r.top+r.height/2)===el))) continue;
            parts.push(child.nodeValue.slice(0,120));
            if (parts.length>=10) break;
        }
        const label=parts.join(' ').replace(/\s+/g,' ').trim().slice(0,120);
        if (!label) continue;
        const role=el.getAttribute('role');
        result.push({role:['button','link','heading','cell'].includes(role)?role:roles[el.tagName],
            label,rect:[Math.floor(box.left),Math.floor(box.top),Math.ceil(box.right),Math.ceil(box.bottom)]});
    }
    return result;
}"""


def capture_scene_candidates(tab_ref, approved_region):
    """Only the page selected in the dedicated, non-persistent managed context."""
    left,top,right,bottom = approved_region
    if (not all(type(n) is int for n in approved_region)
            or not 0 <= left < right <= 8192 or not 0 <= top < bottom <= 8192
            or tab_ref.is_closed() or tab_ref.opener() is not None):
        raise ValueError
    rows = tab_ref.evaluate(_SCENE_VISIBLE, approved_region)
    if not isinstance(rows,list) or len(rows)>100:
        raise ValueError
    result = []
    for row in rows:
        l,t,r,b = row["rect"]
        if (row["role"] not in ("button","text","link","cell","heading")
                or type(row["label"]) is not str or not 1 <= len(row["label"]) <= 120
                or not all(type(n) is int for n in row["rect"])
                or not left<=l<r<=right or not top<=t<b<=bottom):
            raise ValueError
        result.append(SceneCandidate(row["role"],tuple(row["rect"]),row["label"]))
    return tuple(result)


class SceneTabs:
    """Own only the isolated Edge started explicitly for this review. No login or macro profile."""
    def __init__(self):
        import queue
        self.requests = queue.Queue(maxsize=4)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True, name="scene-source")
        self.thread.start()

    def call(self, op, args, document):
        from concurrent.futures import Future
        if self.stop.is_set():
            raise ValueError
        result = Future()
        self.requests.put_nowait((op,args,document,result))
        try:
            return result.result(timeout=15)
        except TimeoutError:
            self.stop.set()
            raise ValueError from None

    def _serve(self):
        import queue
        from .rehearsal_assets import SceneReview
        review = SceneReview()
        driver = browser = None
        try:
            driver = _start_playwright()
            browser = driver.chromium.launch(channel="msedge",headless=False)
            context = browser.new_context(accept_downloads=False, service_workers="block",
                                          viewport={"width":1024,"height":700})
            context.new_page()
            deadline = time.monotonic()+600
            tabs = {}
            while not self.stop.is_set() and time.monotonic()<deadline:
                try:
                    op,args,doc,result = self.requests.get(timeout=.25)
                except queue.Empty:
                    if review.pending and time.monotonic()>review.pending[4]:
                        review.clear()
                    if not browser.is_connected():
                        break
                    continue
                try:
                    if op=="edge_tabs":
                        review.clear()
                        tabs = {str(n+1):p for n,p in enumerate(context.pages) if p.opener() is None}
                        payload = dict(tabs=list(tabs))
                    else:
                        page = tabs[args["tab"]]
                        if op=="edge_capture":
                            payload = review.capture(page,args["region"],doc)
                        elif op=="edge_check":
                            review.validate(page,args["token"],doc)
                            payload = dict(status="ok")
                        elif op=="edge_approve":
                            payload = review.approve(page,args["token"],args["choices"],doc)
                        else:
                            raise ValueError
                    result.set_result(payload)
                except Exception:
                    review.clear()
                    result.set_exception(ValueError())
        except Exception:
            pass
        finally:
            self.stop.set()
            if browser:
                browser.close()
            if driver:
                driver.stop()


# 보이는 iframe인가(_frame_shown). 아래로 내려야 보이는 것은 보이는 것이다 - 페이지 밖으로 뺀 것만 가른다.
_FRAME_SHOWN_SCRIPT = """el => {
  const r = el.getBoundingClientRect(), root = el.ownerDocument.documentElement;
  return r.width > 1 && r.height > 1 && el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})
    && r.right + scrollX > 0 && r.bottom + scrollY > 0
    && r.left + scrollX < Math.max(root.scrollWidth, innerWidth) && r.top + scrollY < Math.max(root.scrollHeight, innerHeight);
}"""


class BrowserDialogCancelled(LookupError):
    """액션이 도는 중에 사이트가 확인·입력 창을 띄워 취소했다 - 누르기는 했지만 일은 끝나지 않았다. 브라우저는 멀쩡하다."""


def _watch_task(page, start):
    """Playwright 일을 시작만 해 둔다 → asyncio Task. 동기 함수는 끝날 때까지 돌아오지 않아(주소 이동·누를 수 있는지
    확인·받은 파일 저장) 그동안 정지를 볼 수 없었다. 부르는 쪽이 page.wait_for_timeout으로 짧게 쉬며 done()을 본다."""
    task = page._loop.create_task(start())
    task.add_done_callback(lambda done: done.cancelled() or done.exception())   # 그만 기다린 일의 오류는 버린다
    return task


def open_until_dialog(page, direct, start, dialog_open):
    """사람이 쓰는 창의 이동. 사이트가 확인 창을 띄우면 더 기다리지 않는다 - 사람이 답해야 페이지가 마저 열린다."""
    if getattr(page, "_impl_obj", None) is None:
        return direct()
    task = _watch_task(page, start)
    while not task.done():
        if dialog_open():
            return None
        page.wait_for_timeout(30)
    return task.result()


class ManagedBrowserRunner:
    # 사이트가 띄운 창·새 탭을 알리는 곳: (문구, 취소했나) -> None. 엔진이 채운다.
    on_note = None
    # 사람이 직접 쓰는 창(로그인해 두기·🎯 고르기)이면 True - 사이트의 확인 창을 닫지 않고 둔다.
    human = False
    # 창을 닫을 때 받던 파일을 계속 기다려도 되나. 엔진이 채운다(정지했으면 False).
    keep_waiting = None
    # 받는 파일이 이만큼(초) 더 늘지 않으면 그만둔다. 액션의 제한 시간이 더 길면 그 시간을 쓴다.
    DOWNLOAD_STALL_SECONDS = 30.0
    _between = False          # 액션과 액션 사이에 밀린 신호를 받는 중
    _acting = False           # 지금 누르거나 넣는 중인가 - 그때 뜬 확인 창만 그 액션의 실패다
    _last_op = None           # 바로 앞 액션의 동작
    _asked = None             # 누르거나 넣는 중에 취소한 확인·입력 창
    _open_dialog = None       # 사람이 답하게 둔 창(human)
    _clicked = False          # 이 매크로가 누른 적이 있나 - 그 뒤에 열린 탭만 따라간다
    _current = None           # 대상을 찾아 옮겨 간 탭(없으면 첫 탭)
    _download_tmp = None

    def __init__(self, profile_dir=None, playwright_factory=None, headless=False):
        self.profile_dir = profile_dir or _profile_dir()
        self._playwright_factory = playwright_factory or _start_playwright
        self._headless = bool(headless)
        self._owner_thread = None
        self._playwright = None
        self._context = None
        # 📥 받은 파일(4차 점검 A9). 예전엔 받기를 막아(accept_downloads=False) '정산 엑셀 받기' 클릭이 성공으로 남고 파일은
        # 어디에도 없었다. 이제 받되, 저장은 같은 스레드에서 다음 웹 단계나 창을 닫을 때 한다(클릭을 기다리게 하지 않는다).
        self._pending_downloads = []
        self._saved_downloads = []
        self.download_dir = None       # 없으면 사용자의 '다운로드' 폴더

    def _page(self):
        current = threading.get_ident()
        if self._owner_thread is not None and current != self._owner_thread:
            raise RuntimeError("관리형 브라우저는 실행을 시작한 스레드에서만 사용할 수 있습니다.")
        if self._context is None:
            self._owner_thread = current
            driver = self._playwright_factory()
            try:
                os.makedirs(self.profile_dir, exist_ok=True)
                # 받는 중인 파일이 쌓이는 곳 - 크기가 느는지 보고 멈춘 받기를 알아챈다(_save_download).
                self._download_tmp = tempfile.mkdtemp(prefix="ornel_download_")
                context = driver.chromium.launch_persistent_context(
                    self.profile_dir, channel="msedge", headless=self._headless,
                    accept_downloads=True, downloads_path=self._download_tmp)
                # 받기 신호는 창(Context)이 아니라 **탭(Page)마다** 온다 - 새로 열리는 탭에 달고, 처음부터 있던 탭은
                # 쓸 때 단다(_watch_downloads - 시작할 때 있는 탭은 이 줄보다 먼저 생겨 'page' 신호를 놓친다).
                try:
                    context.on("page", self._on_page)
                except Exception:
                    pass
            except Exception:
                driver.stop()
                shutil.rmtree(self._download_tmp or "", ignore_errors=True)
                self._owner_thread = None
                raise
            self._playwright = driver
            self._context = context
        page = self._current
        if page is None or page.is_closed():
            pages = self._context.pages
            page = pages[0] if pages else self._context.new_page()
        self._watch_downloads(page)
        return page

    def _live_page(self):
        """이미 열려 있는 지금 페이지. 창을 새로 열지는 않는다(없으면 None)."""
        return self._page() if self.__dict__.get("_context") is not None else None

    def _on_page(self, page):
        self._watch_downloads(page)
        if self._clicked:
            self.__dict__.setdefault("_opened_tabs", []).append(page)

    def _other_tabs(self, page):
        """지금 탭 말고 이 매크로가 쓰는 탭들: 누르기로 열린 탭(나중에 열린 것부터), 그리고 처음 탭."""
        opened = self.__dict__.get("_opened_tabs")
        if not opened:
            return []
        return [tab for tab in [*reversed(opened), *self._context.pages[:1]]
                if tab is not page and not tab.is_closed() and not str(tab.url).startswith("edge:")]

    def _note(self, text, cancelled=False):
        if self.on_note is not None:
            self.on_note(text, cancelled)

    def _on_dialog(self, dialog):
        """사이트가 띄운 창(alert·confirm·prompt). 듣는 곳이 없으면 Playwright가 말없이 닫아, '삭제'를 눌러도 확인 창이
        취소된 채 성공으로 남았다. 매크로 중에는 지금도 취소하되(대신 '확인'을 누르지 않는다) 그 사실을 알린다."""
        kind = dialog.type
        if self.human and kind != "beforeunload":
            self._open_dialog = dialog
            return
        words = " ".join(str(dialog.message or "").split())
        words = words[:200] + ("…" if len(words) > 200 else "")
        # 창을 닫는 동안 하던 일이 먼저 이어져 값이 바뀔 수 있다 - 뜬 때의 값을 잡아 둔다.
        acting, between, last_op = self._acting, self._between, self._last_op
        note = {"confirm": f"사이트가 확인 창을 표시해 취소했습니다: '{words}'",
                "prompt": f"사이트가 입력 창을 표시해 취소했습니다: '{words}'"}.get(kind)
        if note and acting:
            self._asked = note            # 닫기 전에 적는다 - 닫는 순간 누르기가 끝나 결과를 본다
        try:
            dialog.accept() if kind == "beforeunload" else dialog.dismiss()
        except Exception:
            if acting:
                self._asked = None
            return                        # 이미 닫혔다(사람이 답했다)
        if kind == "alert":
            self._note(f"사이트가 알림 창을 표시해 닫았습니다: '{words}'")
        elif note and not acting:
            # 페이지가 스스로 띄운 창이다 - 이동·읽기의 결과는 그대로 둔다. 누르거나 넣은 바로 뒤에 늦게 뜬 것은 문제로 센다.
            self._note(f"앞 액션 뒤에 {note}" if between else note, between and last_op in ("click", "fill"))

    def _catch_up(self):
        """쉬는 동안 밀린 신호(받기·확인 창·새 탭)를 받는다 - Playwright는 함수를 부를 때만 신호를 전한다."""
        page = self._live_page()
        if page is None:
            return
        self._between = True
        try:
            page.wait_for_timeout(1)
        except Exception:
            pass
        finally:
            self._between = False

    def open_page(self, url, timeout_ms=30000):
        """사람이 쓰는 창(human)에서 주소를 연다."""
        page = self._page()
        open_until_dialog(
            page, lambda: page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms),
            lambda: page._impl_obj.goto(url, waitUntil="domcontentloaded", timeout=timeout_ms),
            lambda: self._open_dialog is not None)
        return page

    def _interruptible(self, page, direct, start, check):
        """오래 걸릴 수 있는 일을 하며 짧은 간격으로 check()를 부른다(정지면 예외로 바로 빠져나온다)."""
        if getattr(page, "_impl_obj", None) is None:
            return direct()
        task = _watch_task(page, start)
        try:
            while not task.done():
                check()
                page.wait_for_timeout(20)
        except BaseException:
            task.cancel()
            raise
        return task.result()

    def _on_download(self, download):
        # 보통 함수여야 한다 - Playwright의 신호 처리기는 list.append 같은 내장 함수를 부르지 않는다(실측).
        self.__dict__.setdefault("_pending_downloads", []).append(download)

    def _watch_downloads(self, page):
        watched = getattr(self, "_download_watched", None)
        if watched is None:
            watched = self._download_watched = set()
        if id(page) in watched:
            return
        watched.add(id(page))
        try:
            page.on("download", self._on_download)
            page.on("dialog", self._on_dialog)
        except Exception:
            pass

    @staticmethod
    def _locator(page, kind, value, role):
        if kind == "role":
            if not role:
                raise ValueError("역할 기반 대상에는 role이 필요합니다.")
            if not str(value or "").strip():
                return page.get_by_role(role)          # 이름 없이 - 부르는 쪽이 첫 번째 것을 쓴다(name_optional)
            return page.get_by_role(role, name=value, exact=True)
        if kind == "text":
            return page.get_by_text(value, exact=True)
        if kind == "label":
            return page.get_by_label(value, exact=True)
        if kind == "placeholder":
            # 입력칸 안내 글(placeholder)이 정확히 이 글자인 칸. 이름표가 없는 칸을 찾는 길이다.
            return page.get_by_placeholder(value, exact=True)
        if kind == "test_id":
            return page.get_by_test_id(value)
        if kind == "css":
            return page.locator(value)
        raise ValueError(f"알 수 없는 대상 방식입니다: {kind}")

    # 대상이 나타나기를 기다릴 때 한 번에 기다리는 길이. 이만큼마다 정지를 확인한다 - 한 번에
    # 제한 시간 전체를 기다리면 F10·리허설 정지 뒤에도 브라우저 일꾼이 그 시간 동안 묶여 있다.
    WAIT_SLICE_MS = 250

    @staticmethod
    def _check_running(should_continue):
        """계속해도 되나. 엔진의 should_continue는 **일시정지 중이면 재개될 때까지 돌아오지 않는다**(라운드 7) - 그래서
        일시정지 중에는 누르거나 넣지 않는다. 붙잡혀 있던 초를 돌려준다: 기다림은 그만큼 제한 시간을 늘린다
        (예전엔 멈춰 있던 시간이 제한 시간을 먹어, 일시정지 중에 '나타나지 않았습니다'로 실패했다)."""
        if should_continue is None:
            return 0.0
        began = time.monotonic()
        if not should_continue():
            raise RuntimeError("매크로가 정지되어 브라우저 입력을 건너뜁니다.")
        return time.monotonic() - began

    @staticmethod
    def _timeout_ms(timeout):
        try:
            seconds = float(timeout)
        except (TypeError, ValueError) as exc:
            raise ValueError("제한 시간은 0보다 큰 유한한 숫자여야 합니다.") from exc
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("제한 시간은 0보다 큰 유한한 숫자여야 합니다.")
        return max(1, int(seconds * 1000))

    def _in_slices(self, attempt, timeout_ms, should_continue, timeout_message):
        """attempt(이번에 기다릴 ms)를 제한 시간 동안 짧게 나눠 되풀이한다 - 사이사이 정지를 확인한다.
        attempt가 Playwright의 시간 초과로 끝나면 다시, 그 밖의 결과는 그대로 돌려준다(예외도)."""
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            deadline += self._check_running(should_continue)
            remaining = int((deadline - time.monotonic()) * 1000)
            if remaining <= 0:
                raise TimeoutError(timeout_message)
            try:
                return attempt(max(1, min(self.WAIT_SLICE_MS, remaining)))
            except Exception as exc:
                # Playwright의 TimeoutError는 파이썬 내장과 이름만 같다 - 이름으로 가른다.
                if type(exc).__name__ != "TimeoutError":
                    raise

    def _look_elsewhere(self, page, find):
        """지금 탭의 맨 위 문서 말고 다른 곳에 **보이는** 대상: 누르기로 열린 탭·처음 탭과 보이는 iframe.
        → [(탭, 대상, 개수, iframe인가), …]"""
        found = []
        for tab in [page, *self._other_tabs(page)]:
            frames = list(getattr(tab, "frames", None) or [])[1:]
            for scope in ([] if tab is page else [tab]) + frames:
                try:
                    locator = find(scope).filter(visible=True)
                    count = locator.count()
                    if count and (scope is tab or self._frame_shown(scope)):
                        found.append((tab, locator, count, scope is not tab))
                except Exception:
                    continue                      # 그사이 닫히거나 바뀐 탭·틀
        return found

    @staticmethod
    def _frame_shown(frame):
        """사용자에게 보이는 iframe인가. 크기가 없거나 숨긴 것, 화면 밖으로 뺀 것(광고·추적용)은 아니다."""
        while frame.parent_frame is not None:
            if not frame.frame_element().evaluate(_FRAME_SHOWN_SCRIPT):
                return False
            frame = frame.parent_frame
        return True

    @staticmethod
    def _places(found):
        tabs = sum(count for _tab, _locator, count, framed in found if not framed)
        frames = sum(count for _tab, _locator, count, framed in found if framed)
        return ", ".join(([f"다른 탭에 {tabs}개"] if tabs else [])
                         + ([f"페이지에 포함된 다른 페이지(iframe)에 {frames}개"] if frames else []))

    def _use_tab(self, page, tab):
        if tab is not page:
            self._current = tab
            self._note(f"다른 탭에서 대상을 찾아 그 탭에서 이어서 실행합니다: {urlsplit(str(tab.url)).netloc or '빈 페이지'}")

    def _wait_visible(self, find, target_value, timeout_ms, should_continue):
        """대상이 보일 때까지 제한 시간 동안 기다린다(실제 실행과 리허설이 함께 쓴다). → (대상, 맞는 개수를 세는 함수)
        find는 탭·틀 하나에서 대상을 찾는 함수다. 제한 시간 동안은 지금 탭의 맨 위 문서만 본다 - 늦게 나오는 본문 버튼 대신
        먼저 뜬 광고 iframe·팝업의 같은 이름을 누르지 않게. 끝까지 없을 때만 다른 곳을 한 번 본다(_look_elsewhere).

        Playwright의 wait_for(state="visible")를 짧게 나눠 불러, 사이사이 정지를 확인한다. 기다리는
        조건과 전체 제한 시간은 한 번에 기다릴 때와 같다."""
        message = f"'{target_value}'이(가) {timeout_ms / 1000:g}초 안에 나타나지 않았습니다."
        page = self._page()
        locator = find(page)
        # 보이는 것만 센다 - 같은 글자의 숨은 복사본(휴대폰용 메뉴 등)이 앞에 있으면 보이는 것이 있어도 시간이 다 됐다.
        # 여러 개일 때 wait_for를 그대로 부르면 Playwright가 영어 오류를 내서, 첫 번째 것만 기다리고 개수는 뒤에서 센다.
        shown = locator.filter(visible=True).first

        try:
            self._in_slices(lambda ms: shown.wait_for(state="visible", timeout=ms),
                            timeout_ms, should_continue, message)
            return locator, locator.count
        except TimeoutError:
            # 왜 안 나타났는지 한 마디 - '없음'과 '있는데 안 보임'은 할 일이 다르다. example.com의 큰 제목을 읽으라 했는데
            # 그 페이지에 제목이 아예 없어졌는데도, 내 설정이 틀렸는지 리허설 브라우저 탓인지 몰랐다(2026-11-23 19차 a).
            try:
                count = locator.count()
            except Exception:
                count = None
            if count == 0:
                found = self._look_elsewhere(page, find)
                if sum(item[2] for item in found) > 1:
                    raise LookupError(
                        f"'{target_value}'이(가) 현재 탭의 페이지에는 없고 다른 곳에 여러 개 있습니다({self._places(found)}). "
                        "웹페이지 조작 창에서 찾는 방법·종류·이름을 더 정확하게 변경하세요.") from None
                if found:
                    self._use_tab(page, found[0][0])
                    return found[0][1], lambda: 1
                message += " 현재 페이지에 맞는 대상이 없습니다 — 페이지 내용이 변경됐거나 종류·이름이 다릅니다(오른쪽 브라우저에서 페이지를 보며 다시 선택하세요)."
            elif count:
                message += f" 페이지에 {count}개 있지만 보이지 않습니다 — 숨겨져 있거나 아직 펼쳐지지 않았습니다."
            raise TimeoutError(message) from None

    @staticmethod
    def _several(target_value, count):
        return LookupError(
            f"'{target_value}'에 맞는 대상이 여러 개입니다({count}개). 웹페이지 조작 창에서 찾는 방법·종류·이름을 더 정확하게 "
            "변경하거나 '페이지에서 눌러 선택'으로 하나를 선택하세요.")

    def _find_one(self, find, target_value, timeout_ms, should_continue):
        """대상이 나타날 때까지 기다린 뒤 **딱 하나**인지 확인한다(실제 실행과 리허설이 함께 쓴다)."""
        locator, how_many = self._wait_visible(find, target_value, timeout_ms, should_continue)
        self._check_running(should_continue)
        count = how_many()
        if count > 1:
            raise self._several(target_value, count)
        if count != 1:
            raise LookupError(f"'{target_value}'에 맞는 대상이 없습니다.")
        return locator

    def preview(self, *, op, target_kind=None, target_value=None, target_role=None,
                timeout=10.0, should_continue=None):
        """🔍 리허설: 클릭·입력할 대상을 **실제 실행(run)과 같은 규칙으로** 기다리고 확인만 한다.

        누르거나 입력하지 않는다. 대상이 보일 때까지 같은 제한 시간 동안 기다리고(_find_one), 클릭은
        Playwright의 trial 클릭(눌릴 수 있는 상태인지만 보고 누르지 않는다)으로, 입력은 입력할 수 있는
        칸인지로 확인한다. 확인한 locator를 돌려준다(표시는 부르는 쪽이 한다)."""
        self._check_running(should_continue)
        if op not in ("click", "fill"):
            raise ValueError(f"미리 확인할 수 없는 동작입니다: {op}")
        timeout_ms = self._timeout_ms(timeout)
        if target_kind not in TARGET_KINDS or not str(target_value or "").strip():
            raise ValueError("관리형 브라우저의 대상 방식과 이름이 필요합니다.")
        self._catch_up()
        locator = self._find_one(lambda scope: self._locator(scope, target_kind, target_value, target_role),
                                 target_value, timeout_ms, should_continue)
        if op == "click":
            # 보이지만 아직 누를 수 없는(비활성·가려짐) 버튼도 실제 실행처럼 제한 시간 동안 기다리되, 나눠서
            # 기다린다 - 한 번에 기다리면 정지한 뒤에도 브라우저 일꾼이 그 시간 내내 묶여 다음 리허설이
            # 그만큼 늦게 시작했다(실측 29.5초).
            self._in_slices(lambda ms: locator.click(trial=True, timeout=ms), timeout_ms, should_continue,
                            f"'{target_value}'이(가) {timeout_ms / 1000:g}초 안에 누를 수 있는 상태가 되지 않았습니다.")
        elif not locator.is_editable():
            raise LookupError(f"'{target_value}'은(는) 입력할 수 있는 칸이 아닙니다.")
        self._check_running(should_continue)
        return locator

    def _target_folder(self):
        import window_utils
        folder = getattr(self, "download_dir", None) or window_utils.downloads_folder()
        os.makedirs(folder, exist_ok=True)
        return folder

    def _downloaded_bytes(self):
        """받는 중인 파일들의 지금 크기 합."""
        total = 0
        try:
            for name in os.listdir(self._download_tmp):
                # scandir의 entry.stat()은 안 된다 - Windows는 쓰는 중인 파일의 크기를 폴더 목록에 바로 적지 않는다(실측).
                total += os.stat(os.path.join(self._download_tmp, name)).st_size
        except (OSError, TypeError):
            pass
        return total

    def _save_download(self, download, dest, stall, should_continue):
        """받기가 끝나면 dest에 저장한다. 정지하거나, 받은 크기가 stall초 동안 늘지 않으면 받기를 취소한다 - 예전엔
        save_as가 끝까지 기다려, 중간에 멈춘 받기 하나에 제한 시간도 정지도 듣지 않았다(실측 107초). 늘고 있는 동안은
        제한 시간이 지나도 기다린다(큰 파일을 받던 매크로가 실패하지 않게)."""
        seen = {"size": -1, "at": time.monotonic()}

        def check():
            seen["at"] += self._check_running(should_continue)
            size = self._downloaded_bytes()
            if size != seen["size"]:
                seen.update(size=size, at=time.monotonic())
            elif time.monotonic() - seen["at"] >= stall:
                raise TimeoutError(f"{stall:g}초 동안 파일이 더 받아지지 않아 취소했습니다")
        try:
            self._interruptible(self._live_page(), lambda: download.save_as(dest),
                                lambda: download._impl_obj.save_as(dest), check)
        except Exception:
            try:
                download.cancel()
            except Exception:
                pass
            raise

    def _drain_downloads(self, stall=DOWNLOAD_STALL_SECONDS, should_continue=None):
        """받기 시작한 파일을 원래 이름으로 '다운로드' 폴더에 저장한다(같은 이름이 있으면 (2), (3)…). 끝날 때까지 기다린다."""
        pending = self.__dict__.setdefault("_pending_downloads", [])
        while pending:
            download = pending.pop(0)
            try:
                name = os.path.basename(str(download.suggested_filename or "")) or "받은 파일"
                folder = self._target_folder()
                stem, ext = os.path.splitext(name)
                dest, n = os.path.join(folder, name), 2
                while os.path.exists(dest):
                    dest = os.path.join(folder, f"{stem} ({n}){ext}")
                    n += 1
                self._save_download(download, dest, stall, should_continue)
                self.__dict__.setdefault("_saved_downloads", []).append(dest)
            except Exception as exc:
                self._check_running(should_continue)      # 정지였으면 '받지 못함'이 아니라 정지다
                self.__dict__.setdefault("_saved_downloads", []).append(f"(받지 못함: {exc})")

    def wait_download(self, timeout=30.0, should_continue=None):
        """📥 받기가 시작될 때까지(이미 시작했으면 바로) 기다렸다가 끝까지 저장한다(4차 점검 A9). 받았으면 True.
        Playwright는 다른 일을 할 때만 신호를 전하므로 짧게 쉬며 신호를 받아 온다."""
        import time as _time
        deadline = _time.monotonic() + max(0.1, float(timeout))
        while not self.__dict__.get("_pending_downloads") and not self.__dict__.get("_saved_downloads"):
            deadline += self._check_running(should_continue)
            if _time.monotonic() >= deadline:
                return False
            try:
                self._page().wait_for_timeout(200)
            except Exception:
                _time.sleep(0.2)
        self._drain_downloads(max(self.DOWNLOAD_STALL_SECONDS, float(timeout)), should_continue)
        return True

    def pop_saved_downloads(self):
        """지난번 이후 저장한 받은 파일 경로들(실패는 '(받지 못함: …)')."""
        saved, self._saved_downloads = self.__dict__.get("_saved_downloads", []), []
        return saved

    def run(self, *, op, target_kind=None, target_value=None, target_role=None,
            value="", url="", timeout=10.0, should_continue=None):
        def check_running():
            return self._check_running(should_continue)

        check_running()
        self._asked = None
        self._catch_up()
        if self.__dict__.get("_pending_downloads") and op != "wait_download":
            self._drain_downloads(max(self.DOWNLOAD_STALL_SECONDS, self._timeout_ms(timeout) / 1000), should_continue)
            # 앞 액션이 받은 파일이다 - 이 액션 뒤의 '파일 받기 대기'가 이 액션의 파일로 착각하지 않게 따로 적는다.
            self.earlier_downloads = list(self.__dict__.get("_saved_downloads") or [])
        self._last_op = op
        try:
            result = self._run_op(op, target_kind, target_value, target_role, value, url, timeout, should_continue)
        except Exception as exc:
            if self._asked:
                raise BrowserDialogCancelled(self._asked) from exc
            raise
        finally:
            self._acting = False
        if self._asked:
            raise BrowserDialogCancelled(self._asked)
        return result

    def _run_op(self, op, target_kind, target_value, target_role, value, url, timeout, should_continue):
        def check_running():
            return self._check_running(should_continue)

        if op not in OPS:
            raise ValueError(f"관리형 브라우저가 지원하지 않는 동작입니다: {op}")
        timeout_ms = self._timeout_ms(timeout)

        if op == "goto":
            if not str(url).strip():
                raise ValueError("이동할 주소가 비어 있습니다.")
            check_running()
            self._current = None              # 주소 이동은 늘 처음 탭에서 한다(팝업으로 옮겨 가 있었어도)
            page = self._page()
            try:
                self._interruptible(
                    page, lambda: page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms),
                    lambda: page._impl_obj.goto(url, waitUntil="domcontentloaded", timeout=timeout_ms), check_running)
            except Exception as exc:
                if should_continue is not None and not should_continue():
                    self._stop_loading(page)
                elif "Download is starting" in str(exc):
                    return True, None         # 파일 주소였다 - 페이지는 그대로고 받기가 시작됐다
                raise
            return True, None

        if op == "wait_download":
            if not self.wait_download(timeout_ms / 1000.0, should_continue):
                return False, None
            saved = [p for p in self.__dict__.get("_saved_downloads", []) if not str(p).startswith("(받지 못함")]
            return True, (saved[-1] if saved else None)

        nameless = not str(target_value or "").strip()
        if target_kind not in TARGET_KINDS or (nameless and not name_optional(op, target_kind)):
            raise ValueError("관리형 브라우저의 대상 방식과 이름이 필요합니다.")
        def find(scope):
            return self._locator(scope, target_kind, target_value, target_role)
        if op == "exists":
            page = self._page()
            locator = find(page)
            count = locator.count()
            if count == 0:
                found = self._look_elsewhere(page, find)
                if found:            # 결과는 그대로 0이다 - 광고 iframe의 '닫기'가 있다고 답하지 않게
                    self._note(f"'{target_value or target_role}'이(가) 현재 탭의 페이지에는 없고 {self._places(found)} 있습니다. "
                               "'있는지 확인'은 현재 탭의 페이지만 확인합니다.")
            check_running()
            if nameless:                                # 그 종류가 하나라도 보이면 있다
                return True, 1.0 if count >= 1 and locator.first.is_visible() else 0.0
            if count > 1:
                raise self._several(target_value, count)
            return True, 1.0 if count == 1 and locator.is_visible() else 0.0

        if op == "wait_for":
            # 기다리기는 누르거나 넣는 일이 아니라 '보이는가'만 본다 - 같은 글자가 두 곳(알림과 목록)에 떠도
            # 통과해야 한다. 예전엔 '딱 하나'를 요구해 결과 확인 단계가 그런 페이지에서 늘 실패했다.
            self._wait_visible(find, target_value or f"첫 번째 {target_role}", timeout_ms, should_continue)
            return True, None
        if nameless:                                    # 읽기만 여기 온다(name_optional) - 그 종류의 첫 번째 것
            locator = self._wait_visible(find, f"첫 번째 {target_role}", timeout_ms, should_continue)[0].first
        else:
            locator = self._find_one(find, target_value, timeout_ms, should_continue)
        if op == "click":
            # 보임·활성·멈춤·가려짐 확인(누르지 않음). 정지를 바로 듣도록 시작만 해 두고 기다린다(제한 시간은 그대로 한 번).
            self._interruptible(self._page(), lambda: locator.click(trial=True, timeout=timeout_ms),
                                lambda: locator._impl_obj.click(trial=True, timeout=timeout_ms), check_running)
            self._clicked = True
            self._acting = True
            check_running()
            # 실제 누르기는 그 확인을 **다시 기다리지 않는다**(force). 예전엔 다시 기다리는 시간을 1초로 묶어, 바쁜 PC에서
            # 화면 그리기가 늦으면 방금 '눌러도 된다'를 확인한 단추가 단계의 제한 시간과 상관없이 'Timeout 1000ms
            # exceeded'로 실패했다(2026-11-07, 전체 시험 중 tests/test_download_wait.py가 가끔 실패해 찾음 - 같은 시험
            # 넷을 함께 돌리면 셋 실패). 시간 초과 뒤 다시 누르면 안 된다 - Playwright는 누른 **뒤에도** 기다리다
            # 시간 초과를 낼 수 있어, 받기 단추가 두 번 눌려 '보고서 (2).csv'가 생겼다(실측).
            locator.click(force=True, timeout=timeout_ms)
            return True, None
        if op == "fill":
            # 입력할 수 있는 칸이 될 때까지 나눠 기다린 뒤 **넣기 바로 전에** 정지를 본다. 예전엔 fill 한 번이 제한
            # 시간 내내 기다리다가, 그사이 정지를 눌러도 칸이 풀리는 순간 글자를 넣었다(멈춘 뒤 입력).
            deadline = time.monotonic() + timeout_ms / 1000
            while True:
                deadline += check_running()
                if locator.is_editable():
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError(
                        f"'{target_value}'이(가) {timeout_ms / 1000:g}초 안에 입력할 수 있는 칸이 되지 않았습니다.")
                time.sleep(self.WAIT_SLICE_MS / 1000)
            self._acting = True
            try:
                check_running()
                locator.fill(value, timeout=timeout_ms)
            except Exception as exc:
                if type(exc).__name__ != "Error" or "has been closed" in str(exc):
                    raise
                # 칸의 종류가 안 맞는 것이다 - 영어 원문에는 넣으려던 글이 그대로 들어 있어 싣지 않는다.
                raise ValueError(f"'{target_value}'에는 이 텍스트를 입력할 수 없습니다. {self._fill_hint(str(exc))}") from None
            return True, None
        if op == "read":
            # li의 value는 순번(0), button의 value는 보통 빈 글이라 보이는 글을 읽는다.
            text = locator.evaluate(
                "el => 'value' in el && !['LI', 'BUTTON'].includes(el.tagName) ? String(el.value)"
                " : (el.innerText || el.textContent || '')")
            return True, str(text or "")
        return True, None  # wait_for

    @staticmethod
    def _fill_hint(reason):
        if "input[type=number]" in reason:
            return "숫자만 입력하는 칸입니다(쉼표·단위 없이 입력하세요)."
        if "Malformed value" in reason:
            return "날짜·시간을 입력하는 칸입니다(예: 2027-01-31, 09:30)."
        return "텍스트 입력란이 아닙니다(목록 상자·체크 상자·버튼 등)."

    @staticmethod
    def _stop_loading(page):
        """정지한 뒤에 페이지가 마저 옮겨 가지 않게 한다."""
        try:
            session = page.context.new_cdp_session(page)
            session.send("Page.stopLoading")
            session.detach()
        except Exception:
            pass

    def login_state(self):
        """열려 있는 창의 지금 페이지가 로그인 화면처럼 보이나(login_state). 창을 새로 열지는 않는다."""
        if self._context is None or (self._owner_thread is not None
                                     and threading.get_ident() != self._owner_thread):
            return None
        try:
            return login_state(self._page()) if self._context.pages else None
        except Exception:
            return None

    def observe(self, *, max_chars=4000, max_elements=80):
        """Read visible text and named controls, never field values or page HTML."""
        limits = {
            "maxChars": max(160, min(int(max_chars), 4000)),
            "maxElements": max(1, min(int(max_elements), 80)),
        }
        return self._page().evaluate(_OBSERVE_SCRIPT, limits)

    def close(self):
        try:
            if self._context is not None and threading.get_ident() == self._owner_thread:
                self._catch_up()
                self._drain_downloads(should_continue=self.keep_waiting)
        except Exception:
            pass
        if self._owner_thread is not None and threading.get_ident() != self._owner_thread:
            raise RuntimeError("관리형 브라우저는 실행을 시작한 스레드에서만 닫을 수 있습니다.")
        context, driver = self._context, self._playwright
        self._context = None
        self._playwright = None
        self._owner_thread = None
        try:
            if context is not None:
                context.close()
        finally:
            if driver is not None:
                driver.stop()
            self._current = None
            self._clicked = False
            self.__dict__.pop("_opened_tabs", None)
            shutil.rmtree(self._download_tmp or "", ignore_errors=True)
