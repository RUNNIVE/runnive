# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""재생 갈래 - 기록에 남은 동작은 **하나도 빠짐없이** 네 갈래 중 하나가 된다(2026-12-15).

  exact       그대로 재생     - 같은 일을 하는 RUNNIVE 단계가 있다
  reask       AI에게 다시     - 그대로 옮길 수 없지만 무엇을 하려 했는지는 기록에 있다
  skip        재생할 필요 없음 - 읽기·확인·권한 요청, 실제로 실행되지 않은 동작
  impossible  불가능          - 사람이 한 일이거나 기록에 내용이 없다. 이유를 보인다

약속: **조용히 버리지 않는다.** 어댑터가 옮기지 않기로 한 도구 호출은 `ir.skip(...)`, 읽지 못한 호출은
`ir.unreadable(...)`로 남긴다. `ledger()`는 그것까지 합쳐 호출마다 갈래와 이유를 돌려준다.
tests/test_replay_contract.py가 등록된 모든 어댑터(ir.ADAPTERS)에 같은 검사를 한다 - 새 AI를 더하면 저절로 들어온다.

무엇을 어떤 단계로 옮길지는 여전히 trace_conversion만 정한다. 여기는 그 결과에 갈래를 붙이는 곳이다.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

EXACT, REASK, SKIP, IMPOSSIBLE = "exact", "reask", "skip", "impossible"
CLASSES = (EXACT, REASK, SKIP, IMPOSSIBLE)
LABELS = {EXACT: "그대로 재생", REASK: "AI에게 다시 요청", SKIP: "재생할 필요 없음", IMPOSSIBLE: "불가능"}

# 무엇을 하려 했는지 말해 주는 칸. 하나라도 있으면 AI에게 다시 시킬 수 있다.
_DESCRIBES = ("description", "command", "url", "app", "target_name", "tool", "chord")


def digest_of(value: Any) -> str:
    blob = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def describable(event: Dict[str, Any]) -> bool:
    if any(event.get(k) for k in _DESCRIBES):
        return True
    if isinstance(event.get("text"), dict) and event["text"].get("value"):
        return True
    target = event.get("target") or {}
    return bool(target.get("element") or target.get("desktop_element"))


def class_of(event: Dict[str, Any], status: str, included: bool, dropped: bool = False) -> str:
    """변환기 줄 하나의 갈래. status는 trace_conversion의 상태(auto·review·original·unresolved·removed)."""
    if included:
        return EXACT
    if status == "removed" or dropped:
        return SKIP
    if event.get("kind") == "human.marker" or not describable(event):
        return IMPOSSIBLE
    return REASK


def ledger(ir, conversion_rows: Optional[List[Dict[str, Any]]] = None, **bridge_options) -> Dict[str, Any]:
    """기록 전체의 장부: 호출마다 {id, tool, class, reason}. conversion_rows를 안 주면 아무 결정 없이 변환해 본다.

    missing은 늘 비어 있어야 한다 - 갈래도 이유도 없이 사라진 동작이라는 뜻이다."""
    if conversion_rows is None:
        conversion_rows = _rows(ir, bridge_options)
    by_id: Dict[str, Dict[str, Any]] = {}
    for row in conversion_rows:
        by_id.setdefault(row["event"], row)
    items, missing = [], []

    def put(native, tool, cls, reason):
        items.append({"id": native, "tool": tool, "class": cls, "reason": reason})

    for ev in ir.events:
        native, tool = ev["native_id"], ev.get("tool") or ev["kind"]
        row = by_id.get(native)
        if ev.get("status") == "denied":
            put(native, tool, SKIP, "승인되지 않아 실제로는 실행되지 않은 동작입니다.")
        elif ev["cls"] == "observation":
            put(native, tool, SKIP, "화면을 읽기만 한 동작입니다.")
        elif ev["cls"] == "action" and ev.get("status") == "error":
            put(native, tool, SKIP, "AI도 실패한 동작입니다.")
        elif row is not None and row.get("replay") in CLASSES and row.get("reason"):
            put(native, tool, row["replay"], row["reason"])
        else:
            missing.append(native)
    for rec in ir.skipped:
        put(rec["native_id"], rec["tool"], rec["class"], rec["reason"])
    counts = {c: sum(1 for i in items if i["class"] == c) for c in CLASSES}
    return {"items": items, "counts": counts, "total": len(items) + len(missing), "missing": missing}


def _rows(ir, options):
    from .. import trace_conversion as tc
    from . import bridge
    step = {"id": "ledger", "role": "act", "events": ir.events}
    ir02 = bridge.to_conversion_ir([step], provider=ir.provider, **options)
    return tc.convert(ir02, {}, secret_mode="input")["actions"]
