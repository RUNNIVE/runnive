# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""그림 참조 — 지각 해시(열 때 한 번, 메모리)와 근거 패널용 축소본(요청할 때마다 원본에서 다시 읽음).

그림 픽셀은 IR에 두지 않는다. 사건에는 (파일, 줄 바이트 구간, 몇 번째 그림)만 남고, 근거 패널이 그 줄을
다시 읽어 축소본을 만든다. 축소본도 저장·캐시하지 않는다.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
from typing import Any, Dict, Iterable, List, Optional, Tuple

THUMB_MAX = 640


def _image():
    try:
        from PIL import Image          # pyautogui가 이미 끌어오는 의존성
        return Image
    except ImportError:                # 그림 없이도 분석은 된다(효과 판정이 '모름'이 될 뿐)
        return None


def decode(data: str):
    Image = _image()
    if Image is None or not isinstance(data, str):
        return None
    try:
        raw = base64.b64decode(data.split(",", 1)[-1], validate=False)
        img = Image.open(io.BytesIO(raw))
        return img
    except (binascii.Error, ValueError, OSError):
        return None


def dhash(data: str) -> Tuple[Optional[int], Optional[Tuple[int, int]]]:
    """64비트 차이 해시와 원래 그림 크기. JPEG은 draft로 작게 풀어서 그림당 몇 ms."""
    img = decode(data)
    if img is None:
        return None, None
    size = img.size
    try:
        if getattr(img, "format", None) == "JPEG":
            img.draft("L", (72, 64))
        small = img.convert("L").resize((9, 8))
        px = list(small.getdata())
    except (OSError, ValueError):
        return None, size
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return bits, size


def distance(a: Optional[int], b: Optional[int]) -> Optional[int]:
    if a is None or b is None:
        return None
    return bin(a ^ b).count("1")


def images_in(blocks: Iterable[Any]) -> List[str]:
    """도구 결과 안의 그림 base64 글자들(순서대로). Claude {source:{data}} / Codex {data}."""
    out = []
    for block in blocks or []:
        if not isinstance(block, dict) or block.get("type") != "image":
            continue
        data = block.get("data")
        if data is None and isinstance(block.get("source"), dict):
            data = block["source"].get("data")
        if isinstance(data, str):
            out.append(data)
    return out


def thumbnail(line: bytes, index: int, point: Optional[Dict[str, Any]] = None, point2=None) -> Optional[bytes]:
    """원본 줄 하나에서 index번째 그림을 찾아 축소 PNG로. 동작 좌표가 있으면 표시한다."""
    Image = _image()
    if Image is None:
        return None
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    found: List[str] = []

    def walk(node, depth=0):
        if depth > 8 or len(found) > index:
            return
        if isinstance(node, dict):
            if node.get("type") == "image":
                found.extend(images_in([node]))
                return
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    walk(obj)
    if index >= len(found):
        return None
    img = decode(found[index])
    if img is None:
        return None
    try:
        img = img.convert("RGB")
        w, h = img.size
        scale = min(1.0, THUMB_MAX / max(w, h))
        if scale < 1.0:
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))))
        if point:
            from PIL import ImageDraw
            draw = ImageDraw.Draw(img)
            for p in (point, point2):
                if not p or p.get("x") is None or p.get("y") is None:
                    continue
                fw, fh = p.get("fw") or w, p.get("fh") or h
                x, y = p["x"] * img.size[0] / fw, p["y"] * img.size[1] / fh
                r = 9
                draw.ellipse([x - r, y - r, x + r, y + r], outline=(255, 59, 48), width=3)
                draw.line([x - r - 4, y, x + r + 4, y], fill=(255, 59, 48), width=1)
                draw.line([x, y - r - 4, x, y + r + 4], fill=(255, 59, 48), width=1)
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()
    except (OSError, ValueError):
        return None
