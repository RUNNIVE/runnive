# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📤 밖으로 보낸 기록(4차 점검 A7).

이 PC 밖으로 무언가 나갈 때마다 **시각·받는 곳·무엇(종류)·사진 종류·크기**만 한 줄 남긴다. 내용(알림 문구·화면 사진·
질문 글)은 남기지 않는다 - 기록 자체가 또 하나의 개인정보 더미가 되면 안 된다.

왜: 실패 알림 사진은 텔레그램·디스코드(해외 서버)에, 창 없이 묻는 AI 판단은 AI 회사에
간다. 사업자 사용자는 개인정보보호법의 국외 이전 설명(제28조의8 - 언제·어디로·무엇을)을 채워야 하는데, 지금까지는
Ornel이 무엇을 보냈는지 알 길이 없었다. ⚙️ 설정 → 알림 → '밖으로 보낸 기록'이 이 파일을 보여 준다.

서버가 configure()로 파일 위치(logs/outbound_log.jsonl)를 정하기 전에는 아무것도 쓰지 않는다(시험·명령줄).
"""
import json
import os
import threading
from datetime import datetime

MAX_BYTES = 1_000_000          # 넘으면 .1로 한 벌만 넘기고 새로 쓴다(약 1만 줄 × 2)

_lock = threading.Lock()
_path = None


def configure(path):
    global _path
    _path = path or None


def record(to, kind, *, photo=None, size=0, ok=None):
    """to: 받는 곳(예: 'Telegram', 'Claude(AI 회사)'), kind: 무엇('실패 알림'·'AI 판단'…),
    photo: 사진 종류('찾던 곳'·'모니터 한 대'·'모든 모니터'·'영역'·None), size: 보낸 사진 바이트 수."""
    path = _path
    if not path:
        return
    entry = {"at": datetime.now().isoformat(timespec="seconds"), "to": str(to), "kind": str(kind)}
    if photo:
        entry["photo"] = str(photo)
    if size:
        entry["bytes"] = int(size)
    if ok is not None:
        entry["ok"] = bool(ok)
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _lock:
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
                os.replace(path, path + ".1")
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass


def recent(limit=200):
    """최근 기록, 새것부터."""
    path = _path
    if not path:
        return []
    lines = []
    with _lock:
        for candidate in (path + ".1", path):
            try:
                with open(candidate, "r", encoding="utf-8") as handle:
                    lines.extend(handle.read().splitlines())
            except OSError:
                continue
    entries = []
    for line in reversed(lines):
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            entries.append(item)
        if len(entries) >= limit:
            break
    return entries
