# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Private desktop-only scene state. Never attach a clip, frame or mark to an action."""
import atexit
from bisect import bisect_right
import ctypes as c
from ctypes import wintypes as w
from functools import wraps
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import threading
import time

from .recording_video_store import Store, LIMIT, TOTAL

_lock = threading.RLock()
_VIEW_SECONDS = 6
_viewers = {}  # ticket -> (monotonic deadline, native window)
_stale = {}    # renderer stopped responding and might still show pixels
_shields = {}  # only restore window settings changed here
_page = None
_epoch = 0
_active = None


def _shield(hwnd):
    """Exclude a frozen WebView before allowing another desktop capture."""
    try:
        user = c.WinDLL("user32")
        handle = w.HWND(hwnd)
        if not user.IsWindow(handle):
            return True
        affinity = w.DWORD()
        if not user.GetWindowDisplayAffinity(handle, c.byref(affinity)):
            return False
        if affinity.value != 0x11:
            if not user.SetWindowDisplayAffinity(handle, 0x11):
                return False
            _shields.setdefault(hwnd, affinity.value)
            if c.WinDLL("dwmapi").DwmFlush() != 0:
                return False
        return user.GetWindowDisplayAffinity(handle, c.byref(affinity)) and affinity.value == 0x11
    except Exception:
        return False


def _restore_shields():
    for hwnd, previous in list(_shields.items()):
        if hwnd in _stale.values():
            continue
        try:
            user = c.WinDLL("user32")
            handle = w.HWND(hwnd)
            if not user.IsWindow(handle) or user.SetWindowDisplayAffinity(handle, previous):
                del _shields[hwnd]
        except Exception:
            pass  # keep the stronger exclusion on failure


def reset_viewers(*, fresh_page=False):
    """Only a painted replacement page guarantees that old pixels are gone."""
    global _page
    with _lock:
        _page = secrets.token_hex(16) if fresh_page else None
        if fresh_page:
            _stale.clear()
            _restore_shields()
        else:
            _stale.update({t: h for t, (_, h) in _viewers.items() if h})
        _viewers.clear()
        return _page


def viewer(ticket, opened, *, hwnd=None, page=None, renew=False):
    global _epoch
    with _lock:
        if not opened:
            if ticket in _viewers or ticket in _stale:
                _viewers.pop(ticket, None)
                _stale.pop(ticket, None)
                _restore_shields()
            return True
        if (page is not None or hwnd or renew) and (not page or page != _page):
            return False
        now = time.monotonic()
        if renew:
            previous = _viewers.get(ticket)
            if not previous or previous[0] <= now:
                return False
            hwnd = previous[1]
        elif ticket in _stale:
            return False
        elif ticket not in _viewers:
            # Only a new display invalidates an in-flight capture. A reload with
            # nothing open must never interrupt a running image condition.
            _epoch += 1
        _viewers[ticket] = (now + _VIEW_SECONDS, hwnd)
        return True


def preview_open():
    with _lock:
        now = time.monotonic()
        for ticket, (deadline, hwnd) in list(_viewers.items()):
            if now >= deadline:
                del _viewers[ticket]
                if hwnd:
                    _stale[ticket] = hwnd
        return bool(_viewers) or any(not _shield(h) for h in set(_stale.values()))


def outside_capture(fn):
    """Reject overlaps too, including open-and-close during a slow desktop grab."""
    @wraps(fn)
    def guarded(*args, **kwargs):
        with _lock:
            if preview_open():
                raise PermissionError("Private preview")
            generation = _epoch
        result = fn(*args, **kwargs)
        with _lock:
            if preview_open() or _epoch != generation:
                raise PermissionError("Private preview")
        return result
    return guarded


def secret_boundary():
    current = _active
    if current is not None:
        current.abort()


def displays():
    """Identify the current input desktop and reject cloned paths."""
    user = c.WinDLL("user32")
    user.OpenInputDesktop.restype = w.HANDLE
    desk = user.OpenInputDesktop(0, False, 0x101)
    if not desk:
        raise PermissionError
    try:
        name = c.create_unicode_buffer(128)
        if (not user.GetUserObjectInformationW(w.HANDLE(desk), 2, name, c.sizeof(name), c.byref(w.DWORD()))
                or name.value.lower() != "default"):
            raise PermissionError
    finally:
        user.CloseDesktop(w.HANDLE(desk))

    class Info(c.Structure):
        _fields_ = [("size", w.DWORD), ("rect", w.RECT), ("work", w.RECT),
                    ("flags", w.DWORD), ("device", w.WCHAR * 32)]
    result = []

    @c.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, c.POINTER(w.RECT), w.LPARAM)
    def collect(handle, dc, rect, data):
        info = Info()
        info.size = c.sizeof(info)
        if not user.GetMonitorInfoW(w.HANDLE(handle), c.byref(info)):
            return False
        r = info.rect
        result.append((info.device, handle, (r.left, r.top, r.right, r.bottom)))
        return True

    count, modes = w.UINT(), w.UINT()
    if (not user.EnumDisplayMonitors(None, None, collect, 0) or not result
            or user.GetDisplayConfigBufferSizes(2, c.byref(count), c.byref(modes))
            or count.value != len(result)):
        raise PermissionError
    return tuple(sorted(result))


def identify(layout):
    # Reuse the non-activating overlay and its owner thread. A new Tk interpreter on
    # a pooled FastAPI thread can be destroyed from a different thread on shutdown.
    from .recording_overlay import RecordingOverlay
    overlay = RecordingOverlay("RUNNIVE")
    drawn = threading.Event()

    def numbers():
        ox, oy = overlay.origin
        for i, (_, _, (x, y, right, bottom)) in enumerate(layout):
            cx, cy = (x + right) // 2 - ox, (y + bottom) // 2 - oy
            overlay.canvas.create_rectangle(cx-62, cy-54, cx+62, cy+54, fill="white")
            overlay.canvas.create_text(cx, cy, text=str(i + 1), font=("Malgun Gothic", 48), fill="#010101")
        overlay.root.update_idletasks()
        drawn.set()

    try:
        overlay._post(numbers)
        if not drawn.wait(2):
            raise TimeoutError
        time.sleep(1.3)
    finally:
        if not overlay.close():
            raise TimeoutError


def _front_rect():
    """맨 앞 창이 눈에 보이는 자리. GetWindowRect는 보이지 않는 테두리까지 세어서, 화면을 꽉 채운 창이 옆 화면에
    걸친 것으로 읽혀 그 창에 친 키의 장면을 모두 놓쳤다."""
    import window_utils
    hwnd, rect = window_utils.foreground_window(), window_utils.foreground_window_rect()
    seen = w.RECT()
    try:
        if (hwnd and rect and c.WinDLL("dwmapi").DwmGetWindowAttribute(w.HWND(hwnd), 9, c.byref(seen), c.sizeof(seen)) == 0
                and seen.right > seen.left and seen.bottom > seen.top):
            return (seen.left, seen.top, seen.right, seen.bottom)
    except Exception:
        pass
    return rect


def scope(step, bounds, focus):
    l, t, r, b = bounds

    def inside(x, y):
        return l <= x < r and t <= y < b
    if step["type"].startswith("key"):
        if not focus:
            return "unknown"
        x, y, xx, yy = focus
        if inside(x, y) and inside(xx - 1, yy - 1):
            return None
        return "outside" if xx <= l or yy <= t or x >= r or y >= b else "unknown"
    points = [(step["x"], step["y"]), *(step.get("path") or [])]
    if "end_x" in step:
        points.append((step["end_x"], step["end_y"]))
    return None if all(inside(*p) for p in points) else "outside"


class Photos:
    kind = "photo"
    max_gap = 1_500_000_000
    min_gap = 0.3       # 타이핑·휠은 이보다 촘촘히 찍지 않는다(1분 안에 한도가 찼다). 클릭과 놓기는 바로 찍는다.

    def __init__(self, store, layout, index, overlay):
        self.store, self.layout, self.index, self.overlay = store, layout, index, overlay
        self.bounds = layout[index][2]
        self.times, self.offsets, self.breaks, self.frames = [], [], [], []
        self.inputs = {}
        # ephemeral per-recording window identity, no title or HWND on disk.
        self.geometry = {}
        self.windows = {}
        self.frame_geometry = {}
        self.invalid = self.closed = False
        self.secret_on_clipboard = None
        self.elapsed = 0
        self.stop_event, self.snap, self.typed = threading.Event(), threading.Event(), threading.Event()
        self.stop_event.set()
        self.thread = None
        self.key, self.part = store.reserve()

    def check(self):
        if (self.invalid or getattr(self.overlay, "scene_invalid", False) or not self.overlay.is_running or not self.overlay.thread.is_alive()
                or self.layout != displays() or preview_open()
                or self.secret_on_clipboard and self.secret_on_clipboard()):
            raise PermissionError

    def prompt(self, text, wait=False):
        try:
            if wait:
                self.overlay.confirm_prompt(text)
            else:
                self.overlay.set_prompt(text)
        except Exception:
            self.invalid = True

    def status(self):
        return f"🔴 화면 {self.index + 1} 장면 녹화 중 · Pause · F8 / F10"

    def resume(self):
        global _active
        if self.closed or self.invalid:
            self.prompt("장면을 저장하지 못했습니다 · 동작 녹화 중 · F8 / F10" if self.invalid
                        else "장면 한도에 도달했습니다 · 동작 녹화 중 · F8 / F10")
            return
        _active = self
        try:
            self.check()
            self.overlay.scene_bounds = self.bounds
            self.prompt(self.status(), True)
            self.check()
            self.stop_event.clear()
            self.snap.clear()
            self.started = time.perf_counter_ns()
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()
        except Exception:
            self.abort()

    def _geometry(self):
        import window_utils
        try:
            hwnd = window_utils.foreground_window()
            rect = _front_rect()
            if hwnd and rect and hwnd == window_utils.foreground_window():
                token = self.windows.setdefault(hwnd,secrets.token_hex(16))
                return dict(identity=token,window=list(rect),bounds=list(self.bounds),
                            scale=window_utils.scale_percent_for_regions([self.bounds]))
        except Exception:
            return None

    def event(self, event, keyboard=False, motion=False, drag_start=None):
        if self.stop_event.is_set() or self.invalid or self.closed:
            return
        try:
            when = time.perf_counter_ns() - max(0, int((time.time() - event.time) * 1e9))
            focus = _front_rect() if keyboard else None
            slot = (event.time, keyboard) if drag_start is None else (drag_start, "release")
            self.inputs[slot] = (when, len(self.breaks), focus)
            if not motion and not keyboard and drag_start is None:
                self.frame_geometry[slot] = self._geometry()
            if not motion:
                self.typed.set()
                if not keyboard and not hasattr(event, "delta"):      # delta = 휠
                    self.snap.set()
        except Exception:
            self.invalid = True
            self.snap.set()
            self.typed.set()

    def run(self):
        try:
            from .screen_capture import grab_screen
            segment = len(self.breaks)
            last = None
            with self.part.open("ab") as out:
                while not self.stop_event.is_set():
                    self.snap.clear()
                    self.typed.clear()
                    self.check()
                    if self.stop_event.is_set():
                        break
                    geometry = self._geometry()
                    image, _ = grab_screen(self.bounds)
                    when = time.perf_counter_ns()
                    stamp = (self.elapsed + when - self.started) // 1_000_000
                    if self.stop_event.is_set():
                        break
                    self.check()
                    image.thumbnail((1280, 720))
                    buf = io.BytesIO()
                    image.save(buf, "JPEG", quality=75)
                    data = buf.getvalue()
                    if stamp >= 300000 or data != last and out.tell() + len(data) > LIMIT:
                        self.closed = True
                        self.prompt("장면 한도에 도달했습니다 · 동작 녹화 중 · F8 / F10")
                        return
                    if self.stop_event.is_set() or self.invalid:
                        break
                    if geometry and geometry == self._geometry():
                        self.geometry[len(self.frames)] = dict(geometry,pixels=list(image.size))
                    if data == last:       # 화면이 그대로면 시각만 더하고 앞 사진을 함께 쓴다
                        self.offsets.append(self.offsets[-1])
                    else:
                        self.offsets.append((out.tell(), len(data)))
                        out.write(data)
                        last = data
                    self.frames.append((segment, when))
                    self.times.append(stamp)
                    if not self.snap.wait(self.min_gap):
                        self.typed.wait(0.55 - self.min_gap)
        except Exception:
            self.invalid = True
            self.prompt("장면을 저장하지 못했습니다 · 동작 녹화 중 · F8 / F10")

    def interrupt(self):
        self.stop_event.set()

    def halt(self):
        self.stop_event.set()
        self.snap.set()
        self.typed.set()
        if self.thread:
            self.thread.join(2)
            if self.thread.is_alive():
                self.invalid = True
            self.thread = None

    def pause(self):
        boundary = time.perf_counter_ns()
        self.halt()
        if hasattr(self, "started"):
            self.elapsed += boundary - self.started
        self.breaks.append(self.elapsed // 1_000_000)
        self.prompt("장면 일시정지 · Pause · F8 / F10" if not self.invalid
                    else "장면 중단 · 동작 일시정지 · F8 / F10")

    def abort(self):
        self.invalid = True
        self.halt()
        self.prompt("장면을 저장하지 못했습니다 · 동작 녹화 중 · F8 / F10")

    def mark(self, step, release=False):
        entry = self.inputs.get((step["timestamp"], "release" if release else step["type"].startswith("key")))
        if entry is None:
            return "unknown"
        when, segment, focus = entry
        problem = scope(step, self.bounds, focus)
        if problem:
            return problem
        pos = bisect_right(self.frames, (segment, when)) - 1
        if pos < 0 or self.frames[pos][0] != segment:
            return "gap"
        if (when - self.frames[pos][1] > self.max_gap
                or (self.kind == "video" and when > self.frames[-1][1])):
            return "gap"
        return pos

    def finish(self, captured):
        global _active
        self.halt()
        if _active is self:
            _active = None
        if not captured or not self.frames:
            raise ValueError
        self.check()
        marks = [self.mark(s) for s in captured]
        releases = {s["timestamp"]: self.mark(s, release=True) for s in captured if s["type"] == "drag"}
        # Keep only frames whose active window at capture and click agrees.
        # Claude Code: 키 입력(메뉴를 닫는 Esc 등)도 대기 영역을 고를 수 있어야 한다. 키를 누른 순간
        # 앞에 있던 창과 그 장면을 찍을 때 앞에 있던 창의 자리가 같을 때만 남긴다.
        good = {}
        for step, mark in zip(captured,marks):
            item = self.geometry.get(mark)
            if not item:
                continue
            if str(step.get("type","")).startswith("key"):
                entry = self.inputs.get((step["timestamp"], True))
                focus = entry[2] if entry else None
                if focus and list(focus) == list(item["window"]):
                    good[mark] = item
                continue
            at_click = self.frame_geometry.get((step["timestamp"],False))
            if at_click and all(item[k] == v for k,v in at_click.items()):
                good[mark] = item
        self.geometry = good
        self.publish()
        return [self.key, marks, releases]

    def publish(self):
        self.store.publish(self.key, dict(kind=self.kind, times=self.times, offsets=self.offsets,
                                         breaks=self.breaks, duration=self.times[-1],geometry=self.geometry))


def signature(action, more=()):
    fields = {k: action.get(k) for k in ("type", "buttons", "keys", "coords", "paths", *more)}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def shape(action):
    """같은 자리를 누른 녹화끼리도 가르도록 이름과 기다린 시간까지 본 모습: (이름, 자리 지문, 시간까지 본 지문)."""
    return action.get("name"), signature(action), signature(action, ("intervals", "interval_units", "durations"))


class Library:
    def __init__(self):
        self.store = self.pending = self.choice = None
        self.links = {}
        self.history = {}      # (액션, 차례, 그때 모습) -> 그때 연결(None은 장면이 없던 때)
        self.at = {}           # 액션 -> 지금 연결의 (차례, 모습)
        self.remembered = {}   # 버전으로 되돌리는 동안만: 디스크의 그 파일이 갖고 있던 연결
        self.turn = 0
        self.failed = False
        self.generation = secrets.token_hex(16)
        self.lock = threading.RLock()

    def ensure(self, root):
        with self.lock:
            path = Path(root) / "recording_video"
            if self.store is None:
                self.store = Store(path)
            if self.store.root != path.absolute():
                raise PermissionError
            return self.store

    def close(self):
        with self.lock:
            self.reset()
            self.history.clear()
            self.at.clear()
            store, self.store = self.store, None
            if store:
                try:
                    store.close()
                except Exception:
                    self.failed = True

    def finish(self, capture, steps):
        with self.lock:
            try:
                if steps and self.pending:
                    old, self.pending = self.pending, None
                    self.store.delete([old[0]])
                if steps and capture:
                    self.failed = False
                if capture:
                    self.pending = capture.finish(steps)
            except Exception:
                if steps:                  # 입력 없이 끝낸 녹화에는 남길 장면이 없다 - 실패가 아니다
                    self.failed = True
                if capture:
                    try:
                        capture.abort()
                        capture.store.delete([capture.key])
                    except Exception:
                        pass

    def commit(self, steps, kept, actions, ids, keep):
        with self.lock:
            link, self.pending = self.pending, None
            self.failed = False
            if not link:
                return
            key, marks, releases = link
            try:
                if not keep or not ids or not kept:
                    self.store.delete([key])
                    return
                by_id = {id(step): mark for step, mark in zip(steps, marks, strict=True)}
                groups = []
                for i, step in enumerate(kept):
                    mark = by_id[id(step)]
                    if len(ids) > 1 and step["type"] == "move" and i and kept[i-1]["type"] == "move":
                        groups[-1].append(mark)
                        continue
                    group = [mark]
                    if step["type"] == "drag":
                        group.append((releases or {}).get(step["timestamp"], "unknown"))
                    groups.append(group)
                if len(ids) == 1:
                    groups = [[mark for group in groups for mark in group]]
                self.links.update({aid: [key, group, signature(actions[aid])]
                                   for aid, group in zip(ids, groups, strict=True)})
                self.note(actions)             # 둘째 녹화가 생기면 엔진이 첫째 이름도 바꾼다('화면 녹화 1')
            except Exception:
                self.failed = True

    def edit(self, aid, action, order):
        with self.lock:
            if aid not in self.links:
                return
            key, marks, _ = self.links[aid]
            if order is not None:
                indexes = [n for n in order if n is not None]
                if (len(order) != len(action.get("coords") or []) or len(set(indexes)) != len(indexes)
                        or any(n < 0 or n >= len(marks) for n in indexes)):
                    marks = []
                else:
                    marks = [marks[n] if n is not None else None for n in order]
            self.links[aid] = [key, marks, signature(action)]
            self._keep(aid, shape(action))

    def split_wait_links(self, aid, original, result, at, actions):
        """Reuse only the matching local marks. Preserve the pre-split link for undo."""
        with self.lock:
            old = self.links.get(aid)
            count = len(original.get("coords") or [])
            if not old or len(old[1]) != count or old[2] != signature(original):
                return
            self.note({aid: original})
            for part, indices in ((result["head_id"], range(at)), (result["tail_id"], range(at, count))):
                self.links[part] = old
                self.edit(part, actions[part], list(indices))

    def share(self, aid, copy_id, action):
        """복제한 녹화도 같은 장면을 본다. 사진은 하나이고, 장면을 지우면 둘 다에서 사라진다."""
        with self.lock:
            if aid in self.links:
                self.links[copy_id] = self.links[aid]
                self._keep(copy_id, shape(action))

    def forget(self, keys):
        """지운 장면은 되돌려도 다시 가리키지 않는다. 그때 장면이 있었다는 자리는 남겨 다른 때의 것과 섞이지 않게 한다."""
        with self.lock:
            self.links = {aid: link for aid, link in self.links.items() if link[0] not in keys}
            self.history = {k: None if link and link[0] in keys else link for k, link in self.history.items()}

    def note(self, actions):
        """바꾸기 직전 모습을 적어 둔다. 장면이 있거나 있었던 액션만 - 장면이 없는 때도 적어야 되돌렸을 때 남의 것이 안 붙는다."""
        with self.lock:
            known = {key[0] for key in self.history}.union(self.links)
            for aid in known.intersection(actions):
                self._keep(aid, shape(actions[aid]))

    def _keep(self, aid, rows):
        """지금 연결을 그 녹화의 다음 차례로 적는다. 되돌린 뒤 새로 고쳤으면 되돌려진 차례들은 그 뒤로 옮긴다."""
        at, link = self.at.get(aid, (0, None)), self.links.get(aid)
        if at[1] == rows and (aid, *at) in self.history and self.history[(aid, *at)] == link:
            return
        undone = [key for key in self.history if key[0] == aid and key[1] > at[0]]
        moved = [(key[2], self.history.pop(key)) for key in undone]
        self._add(aid, rows, link)
        self.at[aid] = (self.turn, rows)
        for state in moved:
            self._add(aid, *state)

    def _add(self, aid, rows, link):
        self.turn += 1
        self.history[aid, self.turn, rows] = link
        # 지금 모습은 버리지 않는다 - 다른 녹화를 아무리 많이 고쳐도, 한 번에 1000개 넘게 나눠 담았어도 되돌릴 수 있어야 한다.
        if len(self.history) > 1000 + len(self.at):
            self.history.pop(next(key for key in self.history if self.at.get(key[0]) != key[1:]))

    def remember(self, root, path):
        """버전으로 되돌리기 전에, 디스크의 그 파일이 갖고 있던 연결을 적어 둔다(바로 뒤의 sync_undo가 다시 잇는다).
        밖에서 녹화가 바뀐 파일이면 그 전 모습의 연결이 남아 있다 - 되돌린 녹화가 그 모습이면 쓴다."""
        with self.lock:
            self.remembered = {}
            try:
                if self.store or (Path(root) / "recording_video").exists():
                    self.remembered = self.ensure(root).links(path)
            except Exception:
                self.failed = True

    def autosave(self, root, sha, actions, previous):
        """자동 저장본의 녹화가 지금 어느 장면을 보는지 장면 목록에 적는다. previous는 아직 복구하지 않은 지난번 것."""
        with self.lock:
            try:
                if self.links or self.store:
                    self.ensure(root).autosave(sha, self._valid(self.links, actions), previous)
            except Exception:
                self.failed = True

    def recover(self, root, sha, actions, path=None, file_sha=None):
        """path·file_sha는 자동 저장본이 고치던 파일. 연결을 적지 않던 옛 판이 남긴(또는 적지 못한) 자동 저장본이면
        그 파일이 마지막으로 저장됐을 때의 연결에서, 내용이 그대로인 녹화의 것만 쓴다."""
        with self.lock:
            try:
                if self.store or (Path(root) / "recording_video").exists():
                    store = self.ensure(root)
                    links = (store.autosaved(sha) if not path or store.has_autosave(sha)
                             else store.links(path, file_sha) if file_sha else {})
                    self._load(links, actions)
            except Exception:
                self.failed = True

    @staticmethod
    def _valid(links, actions):
        return {aid: link for aid, link in links.items() if aid in actions and signature(actions[aid]) == link[2]}

    def _load(self, links, actions):
        self.links = self._valid(links, actions)
        self.note(actions)

    def carry(self, root, path, old, new, actions):
        """앱이 스스로 고쳐 쓴 파일(AI 수정·복구 방법 적용)에, 내용이 그대로인 녹화의 연결만 옮긴다."""
        with self.lock:
            try:
                if self.store or (Path(root) / "recording_video").exists():
                    store = self.ensure(root)
                    store.carry(path, old, new, [aid for aid, link in store.links(path, old).items()
                                                 if aid in actions and signature(actions[aid]) == link[2]])
            except Exception:
                self.failed = True

    def sync_undo(self, actions, backwards=True, before=None):
        """내용이 바뀐 뒤(실행 취소·다시 실행·버전 되돌리기) 녹화마다 그 모습일 때의 연결을 다시 잇는다.
        before(되돌리기 직전 액션들)와 모습이 같은 녹화는 이번 일과 상관없으므로 건드리지 않는다.
        같은 모습이 여럿이면 되돌리는 쪽으로 가장 가까운 차례를, 같은 모습이 없으면 이름과 누른 자리가 같은 것을 쓰되
        후보가 엇갈리면 비워 둔다."""
        with self.lock:
            remembered, self.remembered = self.remembered, {}
            kept = {}
            for (aid, turn, rows), link in self.history.items():
                kept.setdefault(aid, []).append((turn, rows, link))
            for aid in set(kept).union(remembered).intersection(actions):
                rows = shape(actions[aid])
                if before is not None and aid in before and shape(before[aid]) == rows:
                    continue
                now, states = self.at.get(aid, (0, None))[0], kept.get(aid, [])
                states.sort(key=lambda s: ((s[0] > now) if backwards else (s[0] < now), abs(s[0] - now)))
                found = next((s for s in states if s[1] == rows), None)
                if found:
                    self.at[aid], link = found[:2], found[2]
                else:
                    links = [s[2] for s in states if s[1][:2] == rows[:2]]
                    links += [saved for saved in (remembered.get(aid),) if saved and saved[2] == rows[1]]
                    link = links[0] if links and all(other == links[0] for other in links) else None
                if link:
                    self.links[aid] = link
                else:
                    self.links.pop(aid, None)
                if not found:
                    self._keep(aid, rows)

    def follow(self, actions, before=None, other_file=False):
        """글 형식(.ams)으로 고친 뒤. 액션 번호는 글 차례대로 새로 매겨지므로 번호는 믿지 않는다. 글에서는 이름이
        곧 그 액션이다 - 이름과 누른 자리가 같은 녹화, 없으면(이름을 바꿨거나 베껴 넣음) 모습이 같은 녹화의 장면을 본다.
        그런 녹화가 여럿인데 장면이 서로 다르거나 장면 없는 것이 섞였으면 비워 둔다. 실행 취소하면 다시 잇는다.
        before는 적용 전 액션들. other_file이면 글이 아니라 파일을 부른 것이라 모습까지 같아야 잇는다."""
        with self.lock:
            old, was = dict(self.links), {}
            if before is None:
                before = {aid: None for aid in old}
            self.note({aid: action for aid, action in before.items() if action})
            for aid, action in before.items():
                rows = shape(action) if action else self.at.get(aid, (0, (None, old[aid][2], None)))[1]
                link = old.get(aid)
                was.setdefault(rows[1], []).append((rows, link if link and link[2] == rows[1] else None))
            known = {key[0] for key in self.history}.union(old)
            self.links = {aid: link for aid, link in old.items() if aid not in actions}
            for aid, action in actions.items():
                rows = shape(action)
                same = was.get(rows[1], [])
                named = [s for s in same if s[0][0] == rows[0]]
                looks = [s for s in same if s[0][2] == rows[2]]
                found = [s for s in named if s in looks]
                if not found and not other_file:
                    # 이름은 이쪽인데 시간은 저쪽과 같으면 이름을 바꾼 것인지 시간을 바꾼 것인지 모른다 - 둘 다 후보다.
                    found = named + looks or same
                links = [link for _rows, link in found]
                if links and links[0] and all(link and link[:2] == links[0][:2] for link in links):
                    self.links[aid] = links[0]
                if aid in known or aid in self.links:
                    self._keep(aid, rows)

    def reset(self):
        global _active
        with self.lock:
            active = _active
            if active is not None and active.store is self.store:
                _active = None
                active.abort()
            self.pending = None
            self.failed = False
            # 다른 매크로를 여는 것도 실행 취소로 되돌아온다. 이미 저장된 장면의 연결은 남겨 두었다가 그때 다시 잇는다 -
            # 버리면 되돌린 뒤 저장할 때 연결이 디스크에서도 지워졌다. 저장 안 한 장면은 아래에서 파일째 지운다.
            try:
                saved = self.store.saved_keys() if self.store else set()
            except Exception:
                saved = set()
            self.history = {k: link if link and link[0] in saved else None for k, link in self.history.items()}
            self.links = {}
            self.choice = None
            self.generation = secrets.token_hex(16)
            if self.store:
                try:
                    self.store.clear_drafts()
                except Exception:
                    self.failed = True

    def document(self, root, path, sha, actions, saving):
        with self.lock:
            try:
                if not self.store and not (Path(root) / "recording_video").exists():
                    return
                store = self.ensure(root)
                if saving:
                    store.bind(path, sha, self._valid(self.links, actions))
                else:
                    self._load(store.load(path, sha), actions)
                self.failed = False
            except Exception:
                self.failed = True

    def invalidate(self, root, path):
        with self.lock:
            # 장면 목록을 못 열어도 부른 일(백업 되살리기·꾸러미 가져오기)은 이어 간다. 연결은 파일 지문이 같을 때만
            # 이어지므로, 못 지운 옛 연결이 바뀐 파일에 붙지는 않는다.
            try:
                if (Path(root) / "recording_video").exists():
                    self.ensure(root).invalidate(path)
            except Exception:
                self.failed = True


library = Library()
atexit.register(library.close)
