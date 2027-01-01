# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""단계 만들기(lifting)와 작업 나누기(segmentation) — 결정적이고 버전이 있다.

AI 기록은 작업 절차가 아니라 시행착오의 기록이다(설계 3.1). 그래서 단계마다 **역할**을 먼저 정한다:
act(실행) · observe(관찰) · verify(실행 뒤 확인) · explore(실행 없이 이어진 관찰) · retry(다시 하기 전 시도) ·
failed(오류로 끝남) · wait(기다림·권한) · external(Ornel 밖 도구) · human(사람이 끼어들었을 수 있음 - 표지) ·
tool(화면 도구의 준비·코드 실행 - 탭·창 크기·미리보기 서버·페이지 스크립트. IR op가 control·script인 사건).
'정리된 경로'는 act·failed·external·human만 보이고 나머지는 접는다(지우지 않는다).
단계는 IR 0.4 공통 칸(op·surface)으로 고른다 - provider 이름으로 가르지 않는다.

나누기: 턴(사용자 요청)·30분 휴지는 규칙으로 자르고, 턴 안에서만 경계 점수를 쓴다(설계 3.2·7절).
같은 IR + 같은 SEGMENTER_VERSION → 같은 작업. 작업 ID는 원본 기준점(첫 단계 native_id)에서 나온다.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import irreversible

from . import outside
from .ir import media
from .ir.model import SECRET_HINT, TraceIR, typed_field

SEGMENTER_VERSION = 3          # 3: 접는 재시도는 같은 대상에 같은 동작만  2: 제어·코드 실행(op control·script)을 접힌 tool 단계로 묶는다(IR 0.4)
LONG_GAP = 30 * 60            # 같은 턴 안이라도 이만큼 쉬면 자른다(세션 재개·다른 날)
SHORT_TASK = 4                # 실행 단계가 이 이하인 턴은 자르지 않는다
MAX_TASK = 12                 # 작업 하나의 실행 단계 상한
MAX_WORK_STEP = 10             # 화면 조작이 없는 요청에서 한 단계로 묶는 명령·파일 고치기 수(추측 - 한 창에서 읽을 만한 양)
CUT_SCORE = 3
UNCHANGED_BITS = 3            # 지각 해시 거리 이하면 '안 바뀜'
HUMAN_CHANGE_BITS = 18        # AI 동작 없이 이만큼 바뀌면 '사람이 했을 수 있음'
PERMISSION_WAIT = 8.0
FOLLOWUP_GAP = 600.0

HARD_HUMAN = ("screen_changed", "long_pause_changed")
CORE_ROLES = ("act", "failed", "external", "human")
FOLD_ROLES = ("observe", "verify", "explore", "retry", "wait", "tool")
# 지금처럼 기다림·권한 단계로 두는 제어. 나머지 제어(탭·창 크기·미리보기 서버·새 페이지)와 코드 실행은 tool 단계다 -
# 권한 요청으로 보이거나(이름), 오래 걸렸다고 '사람이 허락 창을 눌렀을 수 있음' 표지가 붙지 않게.
_WAIT_CONTROLS = frozenset({"wait", "access.request", "teach", "ask_user", "display.switch"})
_ENTER = re.compile(r"^(return|enter|kp_enter)$", re.I)
_UNDO = re.compile(r"^(ctrl|cmd|control|command)\+z$", re.I)
# 되돌릴 수 없는 일을 뜻하는 말 - 실행 중 'AI가 길을 정한 뒤 멈추기'와 같은 목록을 쓴다(irreversible.py).
_IRREVERSIBLE_EN = irreversible.WORDS_EN
_IRREVERSIBLE_KO = irreversible.WORDS_KO
_MESSAGE_FIELD = re.compile(r"(message|chat|comment|reply|메시지|채팅|댓글|답장|결제|pay)", re.I)


# ---------------------------------------------------------------- 글자 정규화
def norm(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"\s+", " ", text).strip()


def contains_value(haystack_norm: str, value: str) -> bool:
    """정규화한 값이 통째로(앞뒤가 글자·숫자가 아닌 자리에서) 나오나. 부분 일치로 추측하지 않는다."""
    v = norm(value)
    if len(v) < 2 or not haystack_norm:
        return False
    start = 0
    while True:
        i = haystack_norm.find(v, start)
        if i < 0:
            return False
        before = haystack_norm[i - 1] if i > 0 else " "
        after = haystack_norm[i + len(v)] if i + len(v) < len(haystack_norm) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        start = i + 1


def secret_like(value: str, context: str = "") -> bool:
    if SECRET_HINT.search(value) or SECRET_HINT.search(context):
        return True
    if " " in value or len(value) < 8:
        return False
    kinds = sum(bool(re.search(p, value)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^\w\s]"))
    return kinds >= 3 or (len(value) >= 20 and re.fullmatch(r"[A-Za-z0-9_\-+/=.]+", value) is not None)


# ---------------------------------------------------------------- 단계
def _mergeable(ir: TraceIR, a: dict, b: dict) -> bool:
    """묶음(computer_batch·셀) 안은 자를 수 있지만 다른 단계와 섞지 않는다."""
    if a["call"] == b["call"]:
        return True
    return len(ir.calls[a["call"]]["members"]) == 1 and len(ir.calls[b["call"]]["members"]) == 1


def _new_step(type_: str, events: List[dict], role: str) -> Dict[str, Any]:
    first, last = events[0], events[-1]
    outcome = "error" if any(e["outcome"] == "error" for e in events) else (
        "ok" if all(e["outcome"] == "ok" for e in events) else "unknown")
    apps = [e.get("app") for e in events if e.get("app")]
    return {"id": first["native_id"], "natives": [e["native_id"] for e in events], "events": events,
            "turn_id": first["turn_id"], "type": type_, "role": role, "at": first.get("at"),
            "end": last.get("end") or last.get("at"), "outcome": outcome, "app": apps[-1] if apps else None,
            "effect": "unknown", "value_source": None, "irreversible": False, "human_reason": None}


def _is_tool(e: dict) -> bool:
    """화면 도구의 준비·코드 실행 사건(op control·script)인가. 맥락(셸 등)·기다림·권한은 아니다."""
    if e["cls"] == "context":
        return False
    op = e.get("op")
    return op == "script" or (op == "control" and e["kind"] not in _WAIT_CONTROLS)


def build_steps(ir: TraceIR, events: List[dict], work: bool = False) -> List[Dict[str, Any]]:
    steps: List[Dict[str, Any]] = []
    i, n = 0, len(events)
    while i < n:
        e = events[i]
        cls, kind = e["cls"], e["kind"]
        if _is_tool(e):
            # 이어진 준비·코드 실행은 한 단계로 접는다(실측: 앱 안 브라우저 기록은 미리보기 서버·창 크기·페이지
            # 스크립트가 조작보다 몇 배 많다 - 하나씩 단계로 두면 실행 단계가 그 속에 묻힌다).
            j = i + 1
            while j < n and _is_tool(events[j]):
                j += 1
            steps.append(_new_step("tool", events[i:j], "tool"))
            i = j
            continue
        if cls == "context":
            # 이어진 Ornel 밖 도구 호출은 한 단계로(실측: CU 사이에 셸 명령 수십~수천 개가 이어진다 -
            # 하나씩 단계로 두면 화면 작업이 그 속에 묻히고 작업이 수백 개로 쪼개진다).
            j = i + 1
            # 화면 조작이 없는 요청은 이것들이 곧 작업이다 - 사람이 내용을 보고 고를 수 있는 크기로 끊는다.
            while j < n and events[j]["cls"] == "context" and not (work and j - i >= MAX_WORK_STEP):
                j += 1
            steps.append(_new_step("external", events[i:j], "external"))
            i = j
            continue
        if cls == "control":
            type_ = {"wait": "wait", "display.switch": "observe"}.get(kind, "access")
            steps.append(_new_step(type_, [e], "observe" if type_ == "observe" else "wait"))
            i += 1
            continue
        if cls == "observation":
            j = i + 1
            while j < n and events[j]["cls"] == "observation" and events[j]["call"] == e["call"]:
                j += 1
            steps.append(_new_step("observe", events[i:j], "observe"))
            i = j
            continue
        # 실행 동작
        group = [e]
        type_ = {"pointer.click": "click", "text.input": "input", "key.press": "key", "pointer.scroll": "scroll",
                 "pointer.drag": "drag", "app.open": "app", "browser.navigate": "navigate",
                 "clipboard.write": "clipboard"}.get(kind, "other")
        j = i + 1
        if kind == "pointer.click" and j < n and events[j]["kind"] == "text.input" and _mergeable(ir, e, events[j]):
            group.append(events[j])
            type_ = "input"
            j += 1
        if type_ == "input" and j < n and events[j]["kind"] == "key.press" and _ENTER.match(events[j].get("keys") or "") \
                and _mergeable(ir, group[-1], events[j]):
            group.append(events[j])
            type_ = "submit"
            j += 1
        if kind == "pointer.scroll":
            while j < n and events[j]["kind"] == "pointer.scroll" and events[j].get("direction") == e.get("direction") \
                    and _mergeable(ir, events[j - 1], events[j]):
                group.append(events[j])
                j += 1
        steps.append(_new_step(type_, group, "act"))
        i = j
    return steps


def _signature(step: dict) -> Tuple:
    ev = next((x for x in step["events"] if x.get("point")), step["events"][0])
    bucket = None
    p = ev.get("point")
    if p and isinstance(p.get("x"), (int, float)) and isinstance(p.get("y"), (int, float)):
        fw, fh = p.get("fw") or 1600, p.get("fh") or 1000
        bucket = (int(p["x"] * 8 // max(fw, 1)), int(p["y"] * 8 // max(fh, 1)))
    keys = next((x.get("keys") for x in step["events"] if x.get("keys")), None)
    times = next((x.get("repeat") for x in step["events"] if x.get("keys")), None) or 1     # Tab 5번 ≠ Tab 1번
    return (step["type"], bucket, step.get("app"), (keys or "").lower(), ev.get("target_name"), times)


def _retried(prev: dict, step: dict) -> bool:
    """step이 prev를 다시 해 본 것인가. 접힌 동작은 매크로에서 빠지므로 확실할 때만 참이다."""
    if prev.get("_sig") != step.get("_sig"):
        return False
    if prev["outcome"] == "error":
        return True
    if prev["effect"] != "unchanged" or any(e["kind"] in ("text.input", "key.press", "clipboard.write")
                                            for st in (prev, step) for e in st["events"]):
        return False                    # 화면이 거의 안 바뀌어도 글과 키는 들어갔을 수 있다
    return _aims(prev) == _aims(step)


def _aims(step: dict) -> List[Tuple]:
    """동작마다 무엇을 어떻게 했나. 번호로 고른 요소는 이름까지, 좌표는 그대로 견준다."""
    def at(p):
        return (p.get("x"), p.get("y")) if p else None
    return [(e["kind"], at(e.get("point")), at(e.get("point2")), str(e.get("element")), str(e.get("ax")), e.get("element_index"),
             e.get("target_name"), e.get("button"), e.get("count"), e.get("modifiers"), e.get("direction"), str(e.get("amount")),
             e.get("url"), e.get("target_app"), str(e.get("window"))) for e in step["events"]]


def _hash_of(step: dict, last: bool = True) -> Optional[dict]:
    pool = [m for e in step["events"] for m in e["media"] if m.get("hash") is not None]
    if not pool:
        return None
    return pool[-1] if last else pool[0]


def assign_roles(ir: TraceIR, steps: List[dict]):
    # 효과: 앞뒤 관찰 그림의 지각 해시(같은 크기일 때만)
    last_obs = None
    for idx, st in enumerate(steps):
        if st["role"] == "observe":
            m = _hash_of(st)
            if m:
                last_obs = m
            continue
        if st["role"] != "act":
            continue
        after = None
        for nxt in steps[idx + 1:]:
            if nxt["role"] == "act" or nxt["role"] == "external":
                break
            if nxt["role"] == "observe" and _hash_of(nxt, last=False):
                after = _hash_of(nxt, last=False)
                break
        own = _hash_of(st)          # Codex 셀은 같은 셀 안에서 캡처까지 한다
        after = after or own
        if last_obs and after and (last_obs["w"], last_obs["h"]) == (after["w"], after["h"]):
            d = media.distance(last_obs["hash"], after["hash"])
            st["effect"] = "unchanged" if d is not None and d <= UNCHANGED_BITS else "changed"
        st["_sig"] = _signature(st)
    # 확인·탐색
    i = 0
    while i < len(steps):
        if steps[i]["role"] != "observe":
            i += 1
            continue
        j = i
        while j < len(steps) and steps[j]["role"] == "observe":
            j += 1
        k = i - 1
        while k >= 0 and steps[k]["role"] == "tool":
            k -= 1
        prev = steps[k] if k >= 0 else None
        after_act = prev is not None and prev["role"] == "act"
        run = steps[i:j]
        if after_act:
            run[0]["role"] = "verify"
            for s in run[1:]:
                s["role"] = "explore"
        elif len(run) >= 2:
            for s in run:
                s["role"] = "explore"
        i = j
    # 재시도·실패: 앞 시도가 오류였거나, 같은 대상에 같은 동작을 했는데 화면이 안 바뀌었으면 앞 시도를 접는다(_retried).
    prev_act = None
    for st in steps:
        if st["role"] == "external":
            prev_act = None
            continue
        if st["role"] != "act":
            continue
        keys = next((e.get("keys") for e in st["events"] if e.get("keys")), "") or ""
        if prev_act is not None and st["type"] == "key" and _UNDO.match(keys):
            prev_act["role"] = "retry"
            st["role"] = "retry"
            prev_act = None
            continue
        if prev_act is not None and _retried(prev_act, st):
            prev_act["role"] = "retry"
        prev_act = st
    for st in steps:
        if st["role"] == "act" and st["outcome"] == "error":
            st["role"] = "failed"


def _field_names(e: dict) -> Tuple[str, str]:
    """(요소 종류, 칸을 가리키는 이름들)."""
    spot = {**(e.get("element") or {}), **(e.get("ax") or {})}
    return str(spot.get("role") or ""), " ".join(str(x) for x in (e.get("target_name"), *spot.values()) if x)


def _into_secret(ev: dict, acts: List[dict], places: Dict[int, int]) -> bool:
    """비밀번호 같은 칸에 넣은 글인가. 칸 이름을 알면 창 제목은 보지 않는다('토큰 이코노미.pptx' 창의 보통 글).
    모르는 칸이면 창 제목과, 그 앱 화면에 비밀번호 칸이 있었는지까지 본다."""
    at = places.get(ev["seq"])
    names, known, chosen = typed_field(acts, at, _field_names, lambda e: e.get("keys")) if at is not None else (_field_names(ev)[1], False, None)
    context = " ".join(str(x) for x in (names, ev.get("description"), (chosen or {}).get("description"),
                                        None if known else (ev.get("window") or {}).get("title")) if x)
    return secret_like(ev["text"], context) or not known and bool(ev.get("secret_near"))


def value_sources(ir: TraceIR, steps: List[dict]):
    observed = ir.observed
    acts = [e for st in steps for e in st["events"] if e["cls"] == "action"]
    places = {e["seq"]: k for k, e in enumerate(acts)}
    for st in steps:
        inputs = [e for e in st["events"] if e["kind"] in ("text.input", "clipboard.write")]
        if not inputs:
            continue
        secret = [e for e in inputs if isinstance(e.get("text"), str) and _into_secret(e, acts, places)]
        if secret:                              # 여러 칸을 한 번에 채운 단계는 하나라도 비밀이면 모두 가린다
            ir.secrets.update(e["text"] for e in secret if e["text"].strip())
            st["value_source"] = "secret_like"
            continue
        ev = inputs[0]
        value = ev.get("text")
        if not isinstance(value, str) or ev.get("text_unknown"):
            st["value_source"] = "unknown"
            continue
        request = norm(ir.turns.get(st["turn_id"], {}).get("request", ""))
        if contains_value(request, value):
            st["value_source"] = "user_request"
            continue
        seen = any(seq < ev["seq"] and contains_value(norm(text), value) for seq, text in observed)
        st["value_source"] = "observed" if seen else "generated"


def mark_irreversible(steps: List[dict]):
    prev = None
    for st in steps:
        if st["role"] not in ("act", "failed", "retry"):
            prev = st if st["role"] != "observe" else prev
            continue
        words = " ".join(filter(None, [e.get("description") for e in st["events"]] +
                                      [e.get("target_name") for e in st["events"]]))
        hit = bool(_IRREVERSIBLE_EN.search(words)) or any(w in words for w in _IRREVERSIBLE_KO)
        keys = [e.get("keys") or "" for e in st["events"]]
        if st["type"] == "submit" or any(_ENTER.match(k) for k in keys):
            field = " ".join(filter(None, [e.get("description") for e in st["events"]] +
                                          ([e.get("description") for e in prev["events"]] if prev else [])))
            hit = hit or bool(_MESSAGE_FIELD.search(field))
        st["irreversible"] = hit
        prev = st


def human_markers(ir: TraceIR, steps: List[dict], turn: dict, prev_turn: Optional[dict]) -> List[dict]:
    """드러나는 표지로만 판정한다. '사람이 무언가 했을 수 있음'이며 확정하지 않는다(설계 3.5)."""
    out: List[dict] = []

    def marker(reason, ref_step, at):
        mk = _new_step("human", ref_step["events"][:1], "human")
        mk.update(id=f"{ref_step['id']}~human", natives=[], events=[], human_reason=reason, at=at, end=at,
                  outcome="unknown", app=ref_step.get("app"))
        return mk

    if prev_turn and prev_turn.get("had_act") and turn.get("start") and prev_turn.get("end") \
            and turn["start"] - prev_turn["end"] < FOLLOWUP_GAP and steps:
        out.append(marker("followup_request", steps[0], turn["start"]))
    last_hash, last_step, acted = None, None, False
    for st in steps:
        out.append(st)
        if st["type"] == "access" and st["events"]:
            ev = st["events"][0]
            waited = (ev.get("end") or 0) - (ev.get("at") or 0)
            if ev["kind"] in ("ask_user", "teach") or waited >= PERMISSION_WAIT:
                out.append(marker("asked_user" if ev["kind"] == "ask_user" else "permission_wait", st, st["end"]))
        if st["role"] in ("act", "failed", "retry", "external", "tool"):
            acted = True                # tool: 탭 바꾸기·페이지 스크립트도 화면을 바꿀 수 있다 - 사람 표지 근거가 아니다
            continue
        m = _hash_of(st, last=False)
        if st["role"] in ("observe", "verify", "explore") and m:
            if last_hash and not acted and (last_hash["w"], last_hash["h"]) == (m["w"], m["h"]):
                d = media.distance(last_hash["hash"], m["hash"])
                if d is not None and d >= HUMAN_CHANGE_BITS:
                    gap = (st.get("at") or 0) - (last_step.get("end") or last_step.get("at") or 0)
                    out.insert(len(out) - 1, marker("long_pause_changed" if gap >= 300 else "screen_changed", st, st.get("at")))
            last_hash, last_step, acted = _hash_of(st), st, False
    return out


# ---------------------------------------------------------------- 나누기
def _core_positions(steps: List[dict]) -> List[int]:
    return [i for i, s in enumerate(steps) if s["role"] in CORE_ROLES]


def _boundary_score(steps: List[dict], a: int, b: int, p95: float) -> int:
    A, S = steps[a], steps[b]
    between = steps[a + 1:b]
    score = 0
    has_verify = any(s["role"] == "verify" for s in between)
    app_changed = bool(A.get("app") and S.get("app") and A["app"] != S["app"])
    if has_verify and app_changed:
        score += 3
    elif has_verify or app_changed:
        score += 2
    if S["type"] == "app":
        score += 2
    if (A["role"] == "external") != (S["role"] == "external"):
        score += 2
    if any(s["role"] == "explore" for s in between):
        score += 1
    gap = (S.get("at") or 0) - (A.get("end") or A.get("at") or 0)
    if A.get("at") and S.get("at") and gap > max(60.0, p95):
        score += 1
    if A["type"] in ("input", "submit") and S["type"] in ("input", "submit") and A.get("app") == S.get("app"):
        score -= 2
    if A.get("_sig") is not None and A.get("_sig") == S.get("_sig"):
        score -= 2
    if S["role"] == "human":
        score += 1
    return score


def _repeat_block(sigs: List[Tuple]) -> Optional[Tuple[int, int, int]]:
    """(시작, 길이, 횟수): 길이 2~12 서명 묶음이 연속 3번 이상. 가장 많이 덮는 것, 같으면 앞·짧은 것."""
    best = None
    n = len(sigs)
    for length in range(2, min(MAX_TASK, n // 3) + 1):
        for i in range(0, n - length * 3 + 1):
            unit = sigs[i:i + length]
            if len(set(unit)) == 1:
                continue            # 한 동작만 되풀이(스크롤 연타 등)는 반복 작업이 아니다
            k = 1
            while sigs[i + k * length:i + (k + 1) * length] == unit:
                k += 1
            if k >= 3:
                cand = (length * k, -i, -length)
                if best is None or cand > best[0]:
                    best = (cand, (i, length, k))
    return best[1] if best else None


def _cut_by_score(steps: List[dict], core: List[int], p95: float) -> List[List[int]]:
    """core 위치 목록을 점수로 나눈 core 위치 묶음들."""
    # 짧은 기록 보호: 작은 일은 화면 동작끼리 자르지 않는다. 다만 Ornel 밖 도구(셸 등)와 화면 동작 사이는
    # 짧아도 자른다 - 이어진 밖 도구 호출은 한 단계로 묶여서 개수로는 작아 보인다.
    short = sum(1 for i in core if steps[i]["role"] != "human") <= SHORT_TASK
    scores = [_boundary_score(steps, core[k - 1], core[k], p95) for k in range(1, len(core))]
    groups, cur = [], [core[0]]
    for k in range(1, len(core)):
        toggles = (steps[core[k - 1]]["role"] == "external") != (steps[core[k]]["role"] == "external")
        if scores[k - 1] >= CUT_SCORE and (not short or toggles):
            groups.append(cur)
            cur = []
        cur.append(core[k])
    groups.append(cur)
    out = []
    for g in groups:
        out.extend(_split_long(steps, g, p95))
    return out


def _split_long(steps, group, p95):
    if len(group) <= MAX_TASK:
        return [group]
    scores = [(_boundary_score(steps, group[k - 1], group[k], p95), -abs(k - len(group) / 2), k)
              for k in range(1, len(group))]
    k = max(scores)[2]
    return _split_long(steps, group[:k], p95) + _split_long(steps, group[k:], p95)


def segment_turn(steps: List[dict], p95: float) -> List[Dict[str, Any]]:
    """한 턴의 단계 → 작업들 [{steps, repeat}]. 접힌 단계는 앞 실행 단계에 붙는다(턴 첫머리는 첫 작업에)."""
    if not steps:
        return []
    # 1) 30분 휴지 · AI 동작 없이 화면이 크게 바뀐 자리(사람이 한 일은 기록에 없다 - 앞뒤를 한 작업으로 굳히면
    #    빠진 단계가 생긴다)
    spans, cur = [], [steps[0]]
    for prev, st in zip(steps, steps[1:]):
        long_gap = st.get("at") and (prev.get("end") or prev.get("at")) and st["at"] - (prev.get("end") or prev["at"]) >= LONG_GAP
        if long_gap or (st["role"] == "human" and st.get("human_reason") in HARD_HUMAN):
            spans.append(cur)
            cur = []
        cur.append(st)
    spans.append(cur)
    tasks = []
    for span in spans:
        tasks.extend(_segment_span(span, p95))
    return tasks


def _segment_span(span: List[dict], p95: float) -> List[Dict[str, Any]]:
    core = _core_positions(span)
    if not core:
        return [{"steps": span, "repeat": None}]
    pieces: List[Tuple[List[int], Optional[dict]]] = []

    def plan(core_part: List[int]):
        if not core_part:
            return
        sigs = [span[i].get("_sig") or (span[i]["type"], span[i]["role"]) for i in core_part]
        rep = _repeat_block(sigs)
        if not rep:
            for g in _cut_by_score(span, core_part, p95):
                pieces.append((g, None))
            return
        i, length, k = rep
        plan(core_part[:i])
        block = core_part[i:i + length * k]
        pieces.append((block, {"count": k, "length": length, "varying": _varying(span, block, length, k)}))
        plan(core_part[i + length * k:])

    plan(core)
    # core 묶음 → 단계 구간. 각 묶음은 첫 core부터 다음 묶음의 첫 core 직전까지(접힌 단계 포함).
    starts = [g[0] for g, _ in pieces]
    out = []
    for n, (g, rep) in enumerate(pieces):
        lo = 0 if n == 0 else starts[n]
        hi = starts[n + 1] if n + 1 < len(pieces) else len(span)
        out.append({"steps": span[lo:hi], "repeat": rep})
    return out


def _varying(span, block, length, k) -> int:
    """반복마다 달라진 입력 자리 수(값은 세기만 한다)."""
    varying = 0
    for pos in range(length):
        values = set()
        for it in range(k):
            st = span[block[it * length + pos]]
            for e in st["events"]:
                if e["kind"] == "text.input" and isinstance(e.get("text"), str):
                    values.add(norm(e["text"]))
        if len(values) > 1:
            varying += 1
    return varying


def task_outcome(steps: List[dict], aborted_turn: bool, last_in_turn: bool) -> str:
    if aborted_turn and last_in_turn:
        return "aborted"
    core = [s for s in steps if s["role"] in ("act", "failed")]
    if core and core[-1]["role"] == "failed":
        return "failed"
    if not core:
        return "uncertain"
    last = steps.index(core[-1])
    if any(s["role"] == "verify" for s in steps[last + 1:]) and not any(s["role"] == "failed" for s in steps):
        return "done"
    return "uncertain"


def task_id(record_id: str, first_native: str) -> str:
    return hashlib.sha256(f"{record_id}:{first_native}".encode("utf-8")).hexdigest()[:12]


def _p95(steps_by_turn: List[List[dict]]) -> float:
    gaps = []
    for steps in steps_by_turn:
        for a, b in zip(steps, steps[1:]):
            if a.get("at") and b.get("at"):
                gaps.append(max(0.0, b["at"] - (a.get("end") or a["at"])))
    if not gaps:
        return 60.0
    gaps.sort()
    return gaps[min(len(gaps) - 1, int(len(gaps) * 0.95))]


# ---------------------------------------------------------------- 전체
def _is_work(e: dict) -> bool:
    """명령을 돌리거나 파일을 고친 사건(읽기 제외)."""
    return e["cls"] == "context" and not e.get("readonly") and outside.replayable(e) \
        and not (e.get("command") and outside.reads_only(e["command"]))


def analyze(ir: TraceIR, include_work: Optional[bool] = None) -> Dict[str, Any]:
    """IR → 턴·작업·단계. 이름은 labels.py, 사용자 편집은 overlay.py가 그 뒤에 한다.

    include_work: 화면 조작 없이 명령·파일 고치기만 한 요청도 작업으로 넣나. None이면 화면 조작이 하나도 없는
    기록에서만 넣는다(그런 기록은 그것이 전부다)."""
    if include_work is None:
        include_work = not any(e.get("cu") and e.get("op") == "act" for e in ir.events)
    turns_out = []
    per_turn_steps = []
    hidden_turns = 0
    observe_turns = 0
    work_turns = 0                  # 화면 조작 없이 명령·파일 고치기만 해서 뺀 요청(켜면 보인다)
    prev_turn = None
    by_turn: Dict[str, List[dict]] = {}
    for e in ir.events:
        by_turn.setdefault(e["turn_id"], []).append(e)
    for turn_id in ir.turn_order:
        events = by_turn.get(turn_id, [])
        cu = [e for e in events if e.get("cu")]
        only_work = not any(e.get("op") == "act" for e in cu) and any(map(_is_work, events))
        work = only_work and include_work
        work_turns += int(only_work and not include_work)
        if not cu and not work:
            hidden_turns += 1           # CU 없는 요청(코딩·대화)은 이 기록의 작업이 아니다
            continue
        if not work and not any(e.get("op") == "act" for e in cu):
            # 화면을 살펴보기·준비·코드 실행만 한 요청(실측: 개발 미리보기 확인). 옮길 화면 조작이 없다 -
            # 4.1이 '관찰만 한 기록'을 기본으로 숨기는 것과 같은 원칙으로 요청 단위에서 접는다.
            observe_turns += 1
            continue
        steps = build_steps(ir, events, work)
        assign_roles(ir, steps)
        value_sources(ir, steps)
        mark_irreversible(steps)
        turn = dict(ir.turns[turn_id])
        steps = human_markers(ir, steps, turn, prev_turn)
        turn["had_act"] = any(s["role"] in ("act", "failed") for s in steps)
        per_turn_steps.append((turn, steps))
        prev_turn = turn
    p95 = _p95([s for _t, s in per_turn_steps])
    tasks = []
    for turn, steps in per_turn_steps:
        parts = segment_turn(steps, p95)
        turn_tasks = []
        for k, part in enumerate(parts):
            task = {"id": task_id(ir.record_id, part["steps"][0]["id"]), "turn_id": turn["id"],
                    "turn_index": turn["index"], "steps": part["steps"], "repeat": part["repeat"],
                    "outcome": task_outcome(part["steps"], turn["status"] == "aborted", k == len(parts) - 1)}
            turn_tasks.append(task)
        tasks.extend(turn_tasks)
        turns_out.append({"id": turn["id"], "index": turn["index"], "status": turn["status"],
                          "start": turn.get("start"), "end": turn.get("end"),
                          "task_ids": [t["id"] for t in turn_tasks]})
    for n, task in enumerate(tasks, 1):
        finish_task(task, n)
    return {"turns": turns_out, "tasks": tasks, "hidden_turns": hidden_turns, "observe_turns": observe_turns, "work_turns": work_turns,
            "p95_gap": p95}


def finish_task(task: Dict[str, Any], number: int):
    """작업 하나의 요약 칸(나누기·합치기 뒤에도 다시 부른다)."""
    steps = task["steps"]
    core = [s for s in steps if s["role"] in CORE_ROLES]
    folded = Counter(s["role"] for s in steps if s["role"] in FOLD_ROLES)
    apps = Counter(s["app"] for s in core if s.get("app"))
    # 화면 조작 단계가 어디서 일어났나(실행·실패 단계마다 그 조작의 surface 하나). 셸·파일 같은 밖 도구는 external로 센다.
    surfaces = Counter(next((e.get("surface") for e in s["events"] if e.get("cu") and e.get("op") == "act"), None)
                       for s in core if s["role"] in ("act", "failed"))
    surfaces.pop(None, None)
    task.update(
        number=number,
        start=next((s["at"] for s in steps if s.get("at")), None),
        end=next((s.get("end") or s.get("at") for s in reversed(steps) if s.get("end") or s.get("at")), None),
        core_count=sum(1 for s in core if s["role"] != "human"),
        folded_counts=dict(folded), folded_count=sum(folded.values()),
        app=apps.most_common(1)[0][0] if apps else None,
        human=sum(1 for s in steps if s["role"] == "human"),
        external=sum(1 for s in steps if s["role"] == "external"),
        irreversible=sum(1 for s in steps if s.get("irreversible")),
        surfaces=dict(surfaces),
        first_native=steps[0]["id"],
    )
