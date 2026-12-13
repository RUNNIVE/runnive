# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Bounded, redacted browser observations for agent decisions and trace references."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
import time
import uuid
from collections import OrderedDict
from urllib.parse import urlsplit, urlunsplit


_SECRET_LABEL = re.compile(
    r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+")
_BEARER = re.compile(r"(?i)\bbearer\s+\S+")
_EMAIL = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
_LONG_TOKEN = re.compile(r"(?<![\w])[A-Za-z0-9_-]{32,}(?![\w])")
# 한국 개인정보 모양(4차 점검 E3) - 주민·외국인등록번호, 휴대폰, 카드, 계좌. 관찰 글·Trace·주소 경로에 같이 쓴다.
_RRN = re.compile(r"(?<!\d)\d{6}\s?-\s?[1-8]\d{6}(?!\d)")
_MOBILE = re.compile(r"(?<!\d)01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)")
_CARD = re.compile(r"(?<!\d)\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{4}(?!\d)")
_ACCOUNT = re.compile(r"(?<![\d-])\d{2,6}-\d{2,6}-\d{2,8}(?:-\d{1,6})?(?![\d-])")
# 이음표·띄어쓰기 없이 붙여 쓴 것도 같은 번호다(r26 2026-11-28 실측: '9001011234567'·'1234567890123456'이 그대로 보였고,
# 그런 값이 든 주소로도 이동했다). 아무 숫자나 가리지 않게 주민번호는 생년월일 모양+뒷자리 첫 숫자, 카드는 Luhn 검사로 거른다.
_RRN_BARE = re.compile(r"(?<!\d)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[1-8]\d{6}(?!\d)")
_CARD_BARE = re.compile(r"(?<!\d)[3-6]\d{14,15}(?!\d)")


def _account_or_keep(match):
    # 날짜(2026-10-25)·짧은 번호는 두고, 숫자가 10자리 이상인 것만 계좌로 본다.
    return "[계좌 번호 가림]" if sum(ch.isdigit() for ch in match.group(0)) >= 10 else match.group(0)


def _luhn_ok(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _card_or_keep(match):
    return "[카드 번호 가림]" if _luhn_ok(match.group(0)) else match.group(0)


def _redact_personal(text):
    """이메일과 한국 개인정보 모양(주민·외국인등록번호·카드·휴대폰·계좌)만 가린다 - 관찰한 주소의 경로에도 쓴다."""
    text = _EMAIL.sub("[이메일 가림]", text)
    text = _RRN.sub("[주민·외국인등록번호 가림]", text)
    text = _RRN_BARE.sub("[주민·외국인등록번호 가림]", text)
    text = _CARD.sub("[카드 번호 가림]", text)
    text = _CARD_BARE.sub(_card_or_keep, text)
    text = _MOBILE.sub("[휴대폰 번호 가림]", text)
    return _ACCOUNT.sub(_account_or_keep, text)


def redact_text(value, extra_redactor=None):
    text = str(value or "")
    if extra_redactor is not None:
        text = str(extra_redactor(text))
    text = _SECRET_LABEL.sub(lambda m: f"{m.group(1)}: [가림]", text)
    text = _BEARER.sub("Bearer [가림]", text)
    text = _redact_personal(text)
    return _LONG_TOKEN.sub("[긴 값 가림]", text)


def safe_url(value):
    parts = urlsplit(str(value or ""))
    # Query, fragment and userinfo commonly carry credentials. They are never observed or
    # written into a trace; replay of such URLs requires an explicit input reference.
    host = parts.hostname or ""
    if parts.port is not None:
        host += f":{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


class ObservationBuffer:
    def __init__(self, *, max_items=32, ttl_seconds=900, redactor=None):
        self.max_items = max(1, int(max_items))
        self.ttl_seconds = max(1, float(ttl_seconds))
        self.redactor = redactor
        self._items = OrderedDict()
        self._lock = threading.RLock()

    def _sanitize(self, snapshot):
        if not isinstance(snapshot, dict):
            raise ValueError("브라우저 관찰 결과는 객체여야 합니다.")
        elements = []
        for item in (snapshot.get("elements") or [])[:80]:
            if not isinstance(item, dict):
                continue
            elements.append({
                "role": redact_text(item.get("role"), self.redactor)[:40],
                "name": redact_text(item.get("name"), self.redactor)[:120],
                "enabled": bool(item.get("enabled")),
                "visible": bool(item.get("visible")),
            })
        return {
            # 경로에 든 주민·카드 번호 같은 것도 AI가 보는 글이다(쿼리·조각·로그인 정보는 safe_url이 이미 뺀다).
            "url": _redact_personal(safe_url(snapshot.get("url")))[:500],
            "title": redact_text(snapshot.get("title"), self.redactor)[:200],
            "text": redact_text(snapshot.get("text"), self.redactor)[:4000],
            "elements": elements,
        }

    def _trim(self):
        cutoff = time.time() - self.ttl_seconds
        while self._items and next(iter(self._items.values()))["captured_at"] < cutoff:
            self._items.popitem(last=False)
        while len(self._items) > self.max_items:
            self._items.popitem(last=False)

    def add(self, run_id, step_id, snapshot, *, previous_id=None):
        data = self._sanitize(snapshot)
        digest = hashlib.sha256(json.dumps(
            data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")).hexdigest()
        with self._lock:
            self._trim()
            previous = self._items.get(previous_id) if previous_id else None
            if previous_id and (previous is None or previous["run_id"] != run_id):
                raise ValueError("이전 관찰은 같은 실행에 속해야 합니다.")
            unchanged = bool(previous and previous["content_hash"] == digest)
            changes = {
                "url_changed": bool(previous and previous["data"]["url"] != data["url"]),
                "text_changed": bool(previous and previous["data"]["text"] != data["text"]),
                "elements_changed": bool(previous and previous["data"]["elements"] != data["elements"]),
            }
            observation = {
                "observation_id": str(uuid.uuid4()),
                "run_id": str(run_id), "step_id": str(step_id),
                "source": "managed_browser", "captured_at": time.time(),
                "scope": "visible_page", "content_hash": digest,
                "reference_id": previous_id if unchanged else None,
                "unchanged": unchanged, "changes": changes,
                "data": data,
            }
            self._items[observation["observation_id"]] = observation
            self._trim()
            public = copy.deepcopy(observation)
            if unchanged:
                public["data"] = None
            return public

    def get(self, observation_id):
        with self._lock:
            self._trim()
            item = self._items.get(observation_id)
            if item is None:
                raise ValueError("관찰 결과가 없거나 만료됐습니다.")
            return copy.deepcopy(item)
