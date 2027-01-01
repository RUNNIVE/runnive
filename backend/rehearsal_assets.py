# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Only decode a frame in the current clip catalog. No client paths or HTML."""
import io
from PIL import Image, UnidentifiedImageError

MAX_INPUT = 8 * 1024**2
MAX_PIXELS = 4_194_304


import secrets
import time

_pause_epoch = 0


def review_epoch():
    return _pause_epoch


def pause_review():
    global _pause_epoch
    _pause_epoch += 1


class SceneReview:
    def __init__(self):
        self.clear()

    def clear(self):
        self.pending = None

    def capture(self,page,region,document):
        from dataclasses import asdict
        from .managed_browser import capture_scene_candidates
        self.clear()
        epoch = _pause_epoch
        # A handle to this document's visibility guard expires on navigation.
        guard = page.evaluate_handle("""() => {
            let valid=true;
            const retire=()=>{valid=false};
            document.addEventListener('visibilitychange',retire,{once:true});
            window.addEventListener('pagehide',retire,{once:true});
            window.addEventListener('scroll',retire,{once:true,capture:true});
            window.addEventListener('resize',retire,{once:true});
            return ()=>valid;
        }""")
        candidates = capture_scene_candidates(page,region)
        token = secrets.token_hex(16)
        self.pending = (page,document,token,epoch,time.monotonic()+60,region,candidates,guard)
        self.validate(page,token,document)
        return dict(token=token,items=[asdict(c) for c in candidates])

    def validate(self,page,token,document):
        from .managed_browser import capture_scene_candidates
        if not self.pending:
            raise ValueError
        p,d,t,e,expiry,region,items,guard = self.pending
        try:
            if (p is not page or d!=document or t!=token or e!=_pause_epoch or time.monotonic()>expiry
                    or not guard.evaluate("check=>check()")
                    or items != capture_scene_candidates(page,region) or e!=_pause_epoch):
                raise ValueError
            return items
        except Exception:
            self.clear()
            raise ValueError from None

    def approve(self,page,token,choices,document):
        items = self.validate(page,token,document)
        self.clear()
        if not isinstance(choices,list) or not 1<=len(choices)<=len(items):
            raise ValueError
        chosen = {}
        for choice in choices:
            index = choice["index"]
            if type(index) is not int or not 0<=index<len(items) or index in chosen:
                raise ValueError
            item = items[index]
            if choice.get("confirmed") is True:
                label = item.label
            else:
                label = choice.get("replacement")
                if not isinstance(label,str) or not label.strip() or label==item.label or len(label)>120:
                    raise ValueError
            chosen[index] = dict(role=item.role,rect=item.rect,label=label)
        return list(chosen.values())


def encode(raw, *, mime=None):
    if not 0 < len(raw) <= MAX_INPUT:
        raise ValueError
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG")) as original:
            if mime is not None and mime != Image.MIME[original.format]:
                raise ValueError
            if original.width * original.height > MAX_PIXELS or getattr(original, "is_animated", False):
                raise ValueError
            image = original.convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError from exc
    image.info.clear()
    image.thumbnail((1280, 720), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def _video(path, index, pts):
    """영상에서 이미지를 꺼내지 않는다. 이 배포본에는 영상 녹화 도구도, 영상을 읽는 FFmpeg도 없다(Ornel.spec)."""
    raise ValueError("video is not supported in this build")


def approve(store, links, frame, approved):
    if approved is not True or set(frame) != {"action", "key", "index", "pts"}:
        raise ValueError
    link = links.get(frame["action"])
    key, index = frame["key"], frame["index"]
    if not link or key != link[0] or type(index) is not int:
        raise ValueError
    info = store.read(key)
    if (not 0 <= index < len(info["times"]) or type(frame["pts"]) is not int
            or info["times"][index] != frame["pts"]):
        raise ValueError
    if info["kind"] == "photo":
        if info["offsets"][index][1] > MAX_INPUT:
            raise ValueError
        return encode(store.read(key, index))
    if info["kind"] != "video":
        raise ValueError
    return encode(_video(store.path(key), index, frame["pts"]))
