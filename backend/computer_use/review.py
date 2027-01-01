# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.3 검토 — 고르기 → 다리 → 변환(trace_conversion) → 사람이 볼 상태 4종 + 판단 가능성 신호 → 결정.

변환 정책(무엇을 어떻게 옮기나)은 `trace_conversion`에 있다. 여기 있는 것은 4.3 검토 화면의 규칙뿐이다:
- 고르기: 4.2 작업 하나, 또는 한 요청 안의 연속된 단계. 정리된 경로(실행·밖 도구·사람 표지)만 옮긴다.
- 신호는 뜻이 다른 세 갈래다(미리 고른 선택은 없다):
    · 실행 입력 결정(J2): 반복마다 실제로 값이 달랐던 입력 단계. 고정값/실행 입력 중 하나를 고를 때까지 막는다.
      AI 판단 단계를 만들지 않는다 - 판단이 아니라 매개변수 문제다.
    · 화면에서 가져온 동적 값 가능성(J4): 같은 요청의 **화면 관찰**(브라우저·데스크톱)에 보였던 값을 넣었다.
      셸·파일·MCP 결과, AI가 앞에서 직접 넣은 값이 화면에 다시 보인 것(echo), 입력칸 안내 글(placeholder)은
      근거가 아니다. 짧은 값(2자 이하)은 바로 앞 화면에서 독립된 글자(요소 이름 그 자체·한 줄 전체)로 보였을 때만.
      고정·실행 입력·AI 판단·사람 확인 중 하나를 고를 때까지 막는다.
    · 판단 참고 신호(J1): AI가 여러 번 살펴본 뒤 했다. 대부분 탐색·확인이라 막지 않는다(고를 수는 있다).
    · J3(설명에 '찾기·고르기' 낱말)은 근거가 약해 화면에 보이지 않는다(debug_signals에만).
- 상태 4종: 그대로 확정(auto) / 검토 필요(review·original) / 결정 필요(위 신호) / 변환 불가(unresolved).
  원래 화면 좌표(original)는 변환기에서 막지 않지만, 창을 옮기면 빗나가므로 여기서는 사람이 '이대로 사용'을 눌러야 한다.
- 결정은 4.2 단계 ID(첫 원본 번호)에 묶어 덮개에 둔다. 사건별 변환기 결정으로 펼치는 것은 여기서 한다.
  AI가 입력한 값·명령 글자·창 제목은 덮개에 쓰지 않는다(값 저장을 골라도 저장하는 순간 메모리에서 꺼낸다).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from .. import trace_conversion as tc
from . import bridge, outside, reask
from .analysis import contains_value, norm
from .labels import step_label, step_detail, scrub

REVIEW_VERSION = 1
_VERBS = re.compile(r"(choose|select|pick|find|고르|골라|선택|찾아|찾기)", re.I)
_PLACEHOLDER = re.compile(r'placeholder="(?:[^"\\]|\\.)*"')
_QUOTED_TEXT = re.compile(r'"((?:[^"\\]|\\.)*)"')
_FIELD_LINE = re.compile(r"(?m)^[\s'\"-]*(?:\[[a-z_:]+\]\s*)?[\s'\"-]*(?:textbox|combobox|searchbox|spinbutton)\b.*$")  # 묶음 구역 머리 '[read_page] ' 포함
SHORT_VALUE = 2               # 이 길이 이하의 값은 일치 하나만으로 신호를 만들지 않는다(우연히 겹친다)
_DISPLAY = {tc.AUTO: "confirmed", tc.REVIEW: "review", tc.ORIGINAL: "review", tc.UNRESOLVED: "unconvertible",
            tc.REMOVED: "removed"}
_WORST = ["removed", "confirmed", "review", "unconvertible"]
_KEEP = ("accept", "drop")


class ReviewError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- 고르기
def choose(tasks: List[dict], select: Dict[str, Any]) -> Dict[str, Any]:
    flat = [(t, s) for t in tasks for s in t["steps"]]
    if select.get("task_id"):
        rows = [(t, s) for t, s in flat if t["id"] == select["task_id"]]
        if not rows:
            raise ReviewError("task_missing", "작업을 찾지 못했습니다(기록이 다시 분리되었을 수 있습니다).")
    else:
        ids = [s["id"] for _t, s in flat]
        try:
            a, b = ids.index(select.get("from")), ids.index(select.get("to"))
        except ValueError:
            raise ReviewError("step_missing", "선택한 단계를 찾지 못했습니다.") from None
        a, b = min(a, b), max(a, b)
        rows = flat[a:b + 1]
        if len({t["turn_id"] for t, _s in rows}) != 1:
            raise ReviewError("cross_turn", "한 요청 안의 단계만 함께 선택할 수 있습니다.")
    chosen, excluded = [], []
    for task, step in rows:
        if step["role"] in ("act", "external", "human"):
            chosen.append((task, step))
        elif step["role"] == "failed":
            excluded.append({"id": step["id"], "label": step_label(step), "reason": "failed"})
    if not any(s["role"] in ("act", "external") for _t, s in chosen):
        raise ReviewError("nothing_to_convert", "선택한 범위에 변환할 실행 단계가 없습니다.")
    return {"rows": rows, "chosen": chosen, "excluded": excluded,
            "task_ids": list(dict.fromkeys(t["id"] for t, _s in rows)),
            "retried": sum(1 for _t, s in rows if s["role"] == "retry"),
            "folded": sum(1 for _t, s in rows if s["role"] not in ("act", "external", "human", "failed"))}


def _varies(task: dict, step: dict) -> bool:
    """반복 작업에서 이 입력 단계와 같은 자리(같은 서명)의 값이 회차마다 실제로 달랐나."""
    sig = step.get("_sig")
    if not sig:
        return False
    values = {norm(e.get("text")) for s in task["steps"] if s.get("_sig") == sig
              for e in s["events"] if e["kind"] == "text.input" and isinstance(e.get("text"), str)}
    return len(values) > 1


def _screen_value(ir, step: dict) -> bool:
    """넣은 값이 같은 요청의 화면 관찰(브라우저·데스크톱)에서 본 글자인가 - 보수적으로."""
    if ir is None or step.get("value_source") != "observed":
        return False
    ev = next((e for e in step["events"] if e["kind"] in ("text.input", "clipboard.write")
               and isinstance(e.get("text"), str) and not e.get("text_unknown")), None)
    if ev is None or not norm(ev["text"]):
        return False
    value, nv = ev["text"], norm(ev["text"])
    # AI가 앞에서 직접 넣은 값이 화면에 다시 보인 것은 화면에서 얻은 값이 아니다(실측: Codex 28개 중 24개)
    if any(e["seq"] < ev["seq"] and e["kind"] in ("text.input", "clipboard.write") and norm(e.get("text")) == nv
           for e in ir.events):
        return False
    by_seq = {e["seq"]: e for e in ir.events}
    screens = []
    for seq, text in ir.observed:
        if seq >= ev["seq"]:
            break
        src = by_seq.get(seq)
        if src is None or src["turn_id"] != ev["turn_id"]:
            continue
        # 결과 글은 그 호출(묶음·셀)의 결과다 - 그 호출에 화면 관찰이 있었을 때만 화면 글자로 본다
        members = [ir.by_native.get(n) for n in (ir.calls.get(src["call"]) or {}).get("members", [])]
        if not any(m and m.get("cu") and m.get("op") == "observe" and m.get("surface") in ("browser", "desktop")
                   for m in members):
            continue
        # 입력칸 안내 글 예시와 입력칸·선택칸 줄의 이름은 화면 데이터가 아니다 - 라벨이 없으면 안내 글('예) …')이
        # 칸 이름으로 보이고, 칸 이름에는 그 칸에 들어 있던 값이 섞인다(실측)
        screens.append(_FIELD_LINE.sub("", _PLACEHOLDER.sub(" ", text)))
    if not any(contains_value(norm(t), value) for t in screens):
        return False
    if len(nv) > SHORT_VALUE:
        return True
    # 짧은 값('서울'·'저장'): 바로 앞 화면에서 독립된 글자(요소 이름 그 자체·한 줄 전체)로 보였을 때만
    for line in screens[-1].splitlines():
        if norm(line.strip().lstrip("-").strip()) == nv or any(norm(q) == nv for q in _QUOTED_TEXT.findall(line)):
            return True
    return False


# 화면 요소 목록 줄만 쓴다: Claude read_page/find `역할 "이름" [ref_N]`, Playwright 접근성 스냅샷 `- 역할 "이름"`.
# 도구 안내 줄·로그·코드 출력(Codex 셀이 찍은 객체 등)은 화면 글자가 아니다(실측으로 걸러야 했던 것들).
_TREE_NAME = re.compile(r'^\s*(?:\[[a-z_:]+\]\s*)?(?:- )?([a-zA-Z]+) "((?:[^"\\]|\\.)*)"(?: \[ref_\d+\]| \[ref=[^\]]*\]|:|$)')
_CONFIRM_SKIP_ROLES = frozenset({"textbox", "combobox", "searchbox", "spinbutton", "img", "image"})
CONFIRM_MAX = 3


def _page_units(text: str) -> List[str]:
    """화면 읽기 결과에서 요소 이름(짧은 것). 입력칸·그림·도구 안내·코드 출력 줄은 뺀다."""
    out: List[str] = []
    for raw in (text or "").splitlines():
        m = _TREE_NAME.match(raw)
        if not m or m.group(1).lower() in _CONFIRM_SKIP_ROLES:
            continue
        unit = " ".join(m.group(2).replace('\\"', '"').split())
        if 2 <= len(unit) <= 40 and unit not in out:
            out.append(unit)
    return out


def _screen_texts(ir, lo: int, hi: int, turn_id: str) -> List[Tuple[int, str]]:
    """(seq, 글) - 같은 요청에서 seq가 lo 초과 hi 미만인 **브라우저 화면 읽기** 결과."""
    by_seq = {e["seq"]: e for e in ir.events}
    found = []
    for seq, text in ir.observed:
        if not lo < seq < hi:
            continue
        src = by_seq.get(seq)
        if src is None or src["turn_id"] != turn_id:
            continue
        members = [ir.by_native.get(n) for n in (ir.calls.get(src["call"]) or {}).get("members", [])]
        if any(m and m.get("cu") and m.get("op") == "observe" and m.get("surface") == "browser" for m in members):
            found.append((seq, text))
    return found


def confirm_candidates(ir, rows: List[Tuple[dict, dict]], values) -> Dict[str, List[str]]:
    """브라우저 동작 뒤 '이 글자가 보일 때까지 기다리기' 후보: 동작 바로 전 화면에는 없고, 동작 뒤 다음 실행 단계
    전까지 AI가 읽은 화면에 새로 나타난 짧은 글자. 전 화면을 읽은 적이 없으면 무엇이 새것인지 몰라 만들지 않는다.
    AI가 입력한 값·긴 숫자(주문 번호처럼 매번 바뀌는 값)·비밀처럼 보이는 글자는 뺀다."""
    if ir is None:
        return {}
    flat = [s for _t, s in rows]
    out: Dict[str, List[str]] = {}
    for i, step in enumerate(flat):
        if step["role"] != "act" or not any(e.get("element") and e.get("surface") == "browser" for e in step["events"]):
            continue
        first, last = step["events"][0]["seq"], step["events"][-1]["seq"]
        nxt = next((s for s in flat[i + 1:] if s["role"] in ("act", "failed", "external") and s["events"]), None)
        hi = nxt["events"][0]["seq"] if nxt else float("inf")
        before = _screen_texts(ir, -1, first, step["turn_id"])
        after = _screen_texts(ir, last - 1, hi, step["turn_id"])
        if not before or not after:
            continue
        old = set(_page_units(before[-1][1]))
        names = {str((e.get("element") or {}).get("name") or (e.get("element") or {}).get("value") or "") for e in step["events"]}
        picks = []
        for _seq, text in after:
            for unit in _page_units(text):
                if unit in old or unit in names or unit in picks or re.search(r"\d{4,}", unit):
                    continue
                if any(contains_value(norm(unit), v) for v in values or []) or _looks_secret(unit):
                    continue
                picks.append(unit)
        if picks:
            out[step["id"]] = picks[:CONFIRM_MAX]
    return out


def _looks_secret(text: str) -> bool:
    """띄어쓰기 없이 길고 글자·숫자가 섞인 글(토큰·비밀번호 모양)."""
    kinds = sum(bool(re.search(p, text)) for p in (r"[a-z]", r"[A-Z]", r"\d"))
    return " " not in text and len(text) >= 12 and kinds >= 2


def confirm_id(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def signals(rows: List[Tuple[dict, dict]], chosen_ids: set, ir=None) -> Dict[str, List[Dict[str, str]]]:
    """결정 신호. 관찰 가능한 것만 본다 - 생각 글은 보지 않는다. kind: input | dynamic | hint | debug."""
    out: Dict[str, List[Dict[str, str]]] = {}
    since_core: List[dict] = []
    for task, step in rows:
        if step["role"] not in ("act", "external", "failed", "human"):
            since_core.append(step)
            continue
        found = []
        if step["role"] == "act" and step["id"] in chosen_ids:
            looks = sum(1 for s in since_core if s["role"] == "explore")
            if step["type"] in ("click", "input", "submit") and looks >= 2:
                found.append({"code": "J1", "kind": "hint", "text": f"AI가 화면을 {looks}번 살펴본 뒤 했습니다."})
            rep = task.get("repeat")
            if rep and step["type"] in ("input", "submit") and _varies(task, step):
                found.append({"code": "J2", "kind": "input",
                              "text": f"반복 ×{rep['count']} 중 회차마다 값이 다릅니다 - 실행 입력으로 받을지 정하세요."})
            words = " ".join(e.get("description") or "" for e in step["events"])
            if _VERBS.search(words):
                found.append({"code": "J3", "kind": "debug", "text": "AI 동작 설명에 '선택·찾기' 단어가 있습니다."})
            if _screen_value(ir, step):
                found.append({"code": "J4", "kind": "dynamic",
                              "text": "추가한 값이 바로 앞 화면에 보였던 텍스트입니다 - 실행할 때마다 화면에서 가져와야 할 수 있습니다."})
        if found:
            out[step["id"]] = found
        since_core = []
    return out


def unconvertible_open(result: Dict[str, Any]) -> List[str]:
    """한꺼번에 뺄 단계: 변환 불가로 막혀 있고 아직 아무 결정도 없는 단계 ID."""
    return [v["id"] for v in result["steps"] if "unconvertible" in v["needs"] and not v["decision"]]


SCRIPT_NOTE = ("AI가 페이지 스크립트로 한 일 {n}개는 변환하지 않습니다. 스크립트가 페이지를 변경했다면(값 입력·버튼 누르기 등) "
               "만든 매크로가 그 뒤 단계에서 정지할 수 있습니다 - 리허설로 확인하세요.")


# ---------------------------------------------------------------- 결정 펼치기
def _action_events(step: dict) -> List[dict]:
    return [e for e in step.get("events") or [] if e["cls"] in ("action", "control", "context")]


def expand(chosen: List[Tuple[dict, dict]], decisions: Dict[str, dict], needs_accept: Optional[set] = None,
           confirms: Optional[Dict[str, List[str]]] = None) -> Dict[str, dict]:
    """단계 결정 → 사건별 변환기 결정. confirms: 단계마다 '결과 확인' 후보 글자(메모리 - 덮개에는 지문만 둔다)."""
    out: Dict[str, dict] = {}

    def put(event_id, **values):
        out.setdefault(event_id, {}).update(values)

    for _task, step in chosen:
        d = decisions.get(step["id"]) or {}
        if step["role"] == "human":
            if d.get("keep") == "drop":
                put(step["id"], drop=True)
            elif (d.get("judge") or {}).get("as") == "human":
                put(step["id"], judge=dict(d["judge"]))
            continue
        events = _action_events(step)
        if not events:
            continue
        if d.get("keep") == "drop":
            for e in events:
                put(e["native_id"], drop=True)
            continue
        if d.get("reask"):
            # AI에게 다시 시키기: 단계 전체가 ai_task 하나가 된다 - 첫 동작 자리에 놓고 나머지는 뺀다.
            put(events[0]["native_id"], use="reask", reask=dict(d["reask"]))
            for e in events[1:]:
                put(e["native_id"], drop=True)
            continue
        if d.get("judge") and d["judge"].get("as") in ("agent", "human"):
            put(events[0]["native_id"], judge=dict(d["judge"]))
        if d.get("check_file"):
            put(events[-1]["native_id"], check_file=str(d["check_file"]))
        if d.get("dialog_title"):
            click = next((e for e in events if e["kind"] == "pointer.click"), None)
            if click:
                put(click["native_id"], dialog_title=str(d["dialog_title"]))
        inp = d.get("input") or {}
        for e in events:
            if e["kind"] == "text.input":
                if inp.get("mode") == "literal":
                    put(e["native_id"], literal=True)
                if inp.get("param"):
                    put(e["native_id"], param=str(inp["param"]))
        if d.get("image"):
            click = next((e for e in events if e["kind"] == "pointer.click"), None)
            if click:
                put(click["native_id"], use="image", image=str(d["image"]), verified_on_screen=True)
        if d.get("launch"):
            put(events[0]["native_id"], use="launch", path=str(d["launch"]))
        if d.get("goto"):
            put(events[0]["native_id"], use="goto", url=str(d["goto"]))
        if d.get("start_url"):
            # 시작 주소는 브라우저 대상 사건 앞에 놓인다(변환기의 start_url) - 대상이 있는 사건에 붙인다
            target = next((e for e in events if e.get("element")), events[0])
            put(target["native_id"], start_url=str(d["start_url"]))
        if d.get("shell"):
            # 이어진 명령·파일 고치기는 단계 하나다. 사람이 본 것(지문)과 지금 것이 같을 때만 모두 옮긴다.
            todo = outside.events_of(step)
            same = bool(todo) and outside.step_digest(todo) == str(d["shell"])
            for e in todo:
                put(e["native_id"], use="shell", command_sha=outside.digest(e) if same else "changed")
            if d.get("rest") == "drop":
                done = {e["native_id"] for e in todo}
                for e in events:
                    if e["native_id"] not in done:
                        put(e["native_id"], drop=True)
        if d.get("confirm_text"):
            text = next((t for t in (confirms or {}).get(step["id"], []) if confirm_id(t) == d["confirm_text"]), None)
            target = next((e for e in events if e.get("element")), None)
            if text and target:
                put(target["native_id"], postcondition={"browser_text": text, "timeout_seconds": 10})
        if d.get("keep") == "accept" and needs_accept:
            for e in events:
                if e["native_id"] in needs_accept:
                    put(e["native_id"], accept=True)
    return out


def step_mark(step: dict) -> str:
    """이 결정을 고를 때 본 단계인가 - 동작의 종류·대상만으로 만든 지문(입력한 글·명령은 넣지 않는다)."""
    def spot(e):
        return [e.get("target_name"), e.get("element"), e.get("ax"), *([p.get("x"), p.get("y")] for p in (e.get("point"), e.get("point2")) if p)]
    rows = [[e["kind"], e.get("button"), e.get("count"), e.get("keys"), e.get("url"), spot(e)] for e in _action_events(step)]
    return hashlib.sha256(json.dumps([step["role"] == "human", rows], ensure_ascii=False, default=str).encode()).hexdigest()[:12]


def stale_decisions(holder: dict, decisions: Dict[str, dict]) -> set:
    """기록을 읽는 방법이 바뀌어 다른 동작을 가리키게 된 결정. 단계 번호(호출#순번)는 앞 동작 수가 달라지면 밀린다."""
    steps = {s["id"]: s for t in holder["tasks"] for s in t["steps"]}

    def old(step_id, d):
        step = steps.get(step_id)
        if step is None:
            return True
        return bool(d.get("of")) and d["of"] != step_mark(step)      # 지문이 없던 때의 결정은 library.open_record가 판을 보고 표시한다
    return {k for k, d in decisions.items() if old(k, d)}


# ---------------------------------------------------------------- 분석
def analyze(holder: dict, select: Dict[str, Any], promote: Dict[str, Any], *, desktop=None,
            default_calibration=None) -> Dict[str, Any]:
    """검토 화면 한 번 그릴 만큼. 변환 결과(conversion)는 저장·리허설이 그대로 다시 쓴다."""
    picked = choose(holder["tasks"], select)
    chosen = picked["chosen"]
    chosen_ids = {s["id"] for _t, s in chosen}
    sig = signals(picked["rows"], chosen_ids, holder["ir"])
    decisions = promote.get("decisions") or {}
    stale = stale_decisions(holder, decisions)
    decisions = {k: {n: v for n, v in d.items() if n != "of"} for k, d in decisions.items() if k not in stale}
    secret_steps = [s["id"] for _t, s in chosen if s.get("value_source") == "secret_like"]
    multi = any(e["kind"] == "display.switch" for e in holder["ir"].events)
    ir02 = bridge.to_conversion_ir([s for _t, s in chosen], provider=holder["ir"].provider, desktop=desktop,
                                   multi_display=multi, secret_steps=secret_steps,
                                   window_titles=promote.get("window_titles"))
    apps = [e["target"]["window"]["app"] or e["target"]["window"]["title"] for e in ir02["events"]
            if (e.get("target") or {}).get("window")]
    calibrations = promote.get("calibration") or {}
    errors: Dict[str, str] = {}
    confirms = confirm_candidates(holder["ir"], picked["rows"], holder.get("values") or [])
    conv, decided = _convert(ir02, chosen, decisions, (default_calibration, calibrations), errors, confirms)
    rows_by_event = {}
    for row in conv["actions"]:
        rows_by_event.setdefault(row["event"], row)
    start_step = _start_missing(conv, chosen)
    # 열린 매크로 안에서는 앞 단계가 연 관리형 브라우저 페이지를 그대로 이어 쓴다(한 실행 동안 브라우저는 하나다).
    # 그 뜻으로 고른 결정이면 시작 주소 없이 넘어가되, 새 파일로는 저장하지 못한다(앞 단계가 없다).
    continues = bool(start_step and (decisions.get(start_step) or {}).get("continue_page"))
    steps_view, blocking = [], 0
    for task, step in chosen:
        view = _step_view(step, rows_by_event, sig.get(step["id"]), decisions.get(step["id"]) or {},
                          errors.get(step["id"]), holder.get("values") or [],
                          needs_start=step["id"] == start_step and not continues,
                          measured=bool(calibrations.get(_app_key([(task, step)]))),
                          start_choice=step["id"] == start_step)
        if confirms.get(step["id"]) and view["how"] == "browser_locator":
            # 화면 글자는 응답에만(메모리) - 결정에는 지문(id)만 저장한다
            view["confirm"] = [{"id": confirm_id(t), "text": t} for t in confirms[step["id"]]]
        steps_view.append(view)
        blocking += int(view["blocking"])
    # 창 크기를 재야 할 앱: 위치를 아직 맞추지 않은 단계가 있는 첫 앱. 없으면 처음 쓴 앱.
    app_key = next((v["window_app"] for v in steps_view if v["why"] == "window_guess"), None) or _app_key(chosen)
    inputs = _inputs_view(conv, chosen, decisions)
    ready = conv["ready"] and blocking == 0 and not errors
    counts = {k: sum(1 for v in steps_view if v["status"] == k) for k in ("confirmed", "review", "unconvertible", "removed")}
    counts["judgment"] = sum(1 for v in steps_view if "dynamic_value" in v["needs"] or "judgment" in v["needs"])
    # 아직 아무 결정도 없는 변환 불가 단계(한꺼번에 빼기 대상). 사람이 고른 대안(시작 주소·셸 등)은 건드리지 않는다.
    counts["unconvertible_open"] = sum(1 for v in steps_view if "unconvertible" in v["needs"] and not v["decision"])
    counts["input_choice"] = sum(1 for v in steps_view if "input_choice" in v["needs"])
    counts["hint"] = sum(1 for v in steps_view if any(x["kind"] == "hint" for x in v["signals"]))
    return {
        "select": select, "task_ids": picked["task_ids"], "steps": steps_view, "excluded": picked["excluded"],
        "folded": picked["folded"], "retried": picked["retried"], "stale": len(stale), "counts": counts, "remaining": blocking, "ready": ready,
        # 매크로에 들어갈 수 있는 단계 수(변환 불가·빠진 단계 말고). 0이면 화면이 '이 작업으로는 만들 수 없다'고 바로 말한다.
        "usable": sum(1 for v in steps_view if v["status"] in ("confirmed", "review")),
        # 남은 결정이 없는데도 저장할 수 없는 까닭(예: 모두 빼서 옮길 단계가 없음)
        "blocked_reason": None if ready or blocking else next(
            (b["reason"] for b in conv["blockers"] if b.get("status") == "empty"),
            next((e for e in errors.values()), "변환을 마치지 못한 단계가 있습니다.")),
        "inputs": inputs, "warnings": conv["warnings"][:20], "quality": _public_quality(conv["quality"]),
        "continues_page": continues,
        # AI가 페이지 안 코드(스크립트)로 한 일 - 재생할 수 없어 옮기지 않는다. 화면을 바꿨을 수 있으니 알린다.
        "script_skipped": sum(1 for _t, s in picked["rows"] for e in s.get("events") or []
                              if e.get("op") == "script" and e.get("cls") != "context"),      # 셸 명령은 페이지 스크립트가 아니다
        "calibration": {"app": app_key, "source": "measured" if calibrations.get(app_key)
                        else ("default" if default_calibration else None), "needed": bool(apps)},
        "windows": _windows(chosen, promote), "conversion": conv, "errors": errors,
        "versions": {"review": REVIEW_VERSION, "bridge": bridge.BRIDGE_VERSION, "converter": tc.CONVERTER_VERSION},
    }


def _convert(ir02, chosen, decisions, calibration, errors, confirms=None):
    """판단·입력·대안 결정을 먼저 넣고, '이대로 사용'은 검토가 필요하다고 나온 사건에만 붙인다
    (변환기는 쓰지 않은 결정을 오류로 본다)."""
    def run(needs_accept):
        dec = expand(chosen, decisions, needs_accept, confirms)
        return tc.convert(ir02, dec, window_calibration=calibration[0], secret_mode="input", app_calibrations=calibration[1])

    try:
        first = run(None)
    except tc.TraceConversionError as exc:
        # 어느 단계의 결정이 잘못됐는지 찾아 그 결정만 빼고 다시 한다(나머지 검토는 계속 보여야 한다).
        bad = _blame(ir02, chosen, decisions, calibration, exc, confirms)
        errors[bad] = str(exc)
        decisions = {k: v for k, v in decisions.items() if k != bad}
        first = run(None)
    needs = {r["event"] for r in first["actions"] if r["status"] in (tc.REVIEW, tc.ORIGINAL)}
    final = run(needs)
    return final, decisions


def _blame(ir02, chosen, decisions, calibration, exc, confirms=None) -> str:
    for step_id in decisions:
        trial = {k: v for k, v in decisions.items() if k != step_id}
        try:
            tc.convert(ir02, expand(chosen, trial, None, confirms), window_calibration=calibration[0], secret_mode="input",
                       app_calibrations=calibration[1])
            return step_id
        except tc.TraceConversionError:
            continue
    raise exc


def _start_missing(conv, chosen) -> Optional[str]:
    """첫 브라우저 대상 단계 앞에 페이지 이동(goto)이 없으면 그 단계 ID. 관리형 브라우저는 빈 페이지에서 시작하므로
    시작 주소가 없으면 매번 대상을 못 찾고 멈춘다 - 검토에서 시작 주소를 정할 때까지 저장을 막는다."""
    first = None
    for k, top in enumerate(conv["steps"]):
        if top.get("do") != "browser":
            continue
        if top.get("op") == "goto":
            return None
        first = str(k)
        break
    if first is None:
        return None
    event = next((r["event"] for r in conv["actions"] if r.get("step") == first), None)
    return next((s["id"] for _t, s in chosen if any(e["native_id"] == event for e in s.get("events") or [])), None)


def _status_of(step, rows_by_event) -> Tuple[str, List[dict]]:
    ids = [step["id"]] if step["role"] == "human" else [e["native_id"] for e in _action_events(step)]
    rows = [rows_by_event[i] for i in ids if i in rows_by_event]
    if not rows:
        return "removed", []
    return max((_DISPLAY[r["status"]] for r in rows), key=_WORST.index), rows


# 앱 안 브라우저 요소 번호(ref)를 풀었나 - 검토에서 '왜 브라우저 동작으로 옮겼나/못 옮겼나'를 보이는 글.
_REF_NOTE = {
    "resolved": "같은 탭·같은 페이지에서 AI가 읽은 화면 구조로 확인한 대상입니다.",
    "stale": "페이지가 변경된 뒤의 옛 요소 번호라 대상을 확인할 수 없습니다.",
    "no_observation": "이 요소 번호를 표시한 화면 읽기가 동작 앞에 없습니다.",
    "no_context": "어느 탭에서 한 동작인지 증명할 수 없습니다.",
    "ambiguous": "같은 번호가 다른 요소로도 보여 대상을 정할 수 없습니다.",
    "action_failed": "AI의 이 동작은 실패했거나 실행되지 않았습니다.",
}
_REF_WEAK = "대상에 사용할 이름이 없습니다(이름 없음·잘린 이름·입력란 이름은 값일 수 있어 사용하지 않음)."
_PANE_NOTE = "앱 안 브라우저의 좌표·키·이동·포커스 입력은 브라우저 대상 근거가 없어 변환하지 않습니다."


def _ref_view(step) -> Tuple[List[Dict[str, Any]], List[str]]:
    """ref 근거(사건·번호·근거 관찰·상태·대상 방식) - 값은 넣지 않는다. 그리고 사람에게 보일 이유."""
    refs, notes = [], []
    for e in step.get("events") or []:
        if e.get("promote") is not False or e.get("op") not in ("act",):
            continue
        state = e.get("ref_state")
        if e.get("ref_id"):
            el = e.get("element") or {}
            refs.append({"event": e["native_id"], "ref_id": e["ref_id"], "state": state, "from": e.get("ref_from"),
                         "target_by": el.get("by"), "target_role": el.get("role")})
            notes.append(_REF_NOTE.get(state) or (_REF_WEAK if str(state).startswith("weak:") else _PANE_NOTE))
        else:
            notes.append(_PANE_NOTE)
    return refs, list(dict.fromkeys(notes))


# 변환기(trace_conversion)의 까닭 글 → 화면 문장의 갈래. 앞의 것부터 맞춰 본다.
_WHY_WORDS = (
    ("other_tool", ("도구는 RUNNIVE 단계로",)),
    ("unknown_action", ("어댑터가 해석하지 못한 동작", "알 수 없는 준비 동작")),
    ("no_position", ("누른 대상도 좌표도",)),
    ("element_unknown", ("요소 번호로 눌렀지만", "요소가 있던 창이")),
    ("dialog_fit", ("대화 상자 안 좌표를 변환하려면",)),
    ("dialog_name", ("대화 상자 안의 클릭입니다",)),
    ("position_unknown", ("화면 좌표로 변경할 근거", "창 안 좌표로 변경할 근거", "페이지 안 좌표 클릭")),
    ("click_kind", ("누르는 방식", "보조키를 누른 채", "연달아 누르기", "더블클릭은", "왼쪽 클릭만", "왼쪽 한 번 클릭만")),
    ("scroll_kind", ("방향 스크롤은", "하는 스크롤은", "스크롤한 양을", "휠 100칸보다")),
    ("drag_kind", ("하는 끌기는", "거쳐 간 끌기", "드래그 시작·끝")),
    ("key_kind", ("누른 키가 기록에", "밖의 보조키", "누를 수 없는 키", "키를 누르고 있는", "같은 키를 몇 번")),
)


def _why_code(step, needs, rows, how, todo, measured) -> Optional[str]:
    """이 단계를 왜 정해야 하는지의 갈래. 화면(main.js cuReviewWhy)이 이 갈래로 '무엇을 누르면 되는지'까지 적은 문장을 만든다.
    모르는 갈래는 "other" - 화면이 변환기의 까닭(reasons)을 그대로 보인다(까닭을 지어내지 않는다)."""
    if not needs:
        return None
    if "unconvertible" in needs:
        kinds = {e["kind"] for e in step.get("events") or []}
        if todo:
            return "shell"
        if "app.open" in kinds:
            return "no_program"
        if "browser.navigate" in kinds:
            return "no_address"
        reason = next((r["reason"] or "" for r in rows if r["blocking"]), "")
        for code, words in _WHY_WORDS:
            if any(w in reason for w in words):
                return code
        return "other"
    if "review" in needs:
        if any(str(r["reason"]).startswith(tc.DOUBT) for r in rows):
            return "other"
        if any(r["status"] == tc.ORIGINAL for r in rows):
            return "screen_position"
        return "window_guess" if how in ("window_relative", "drag", "scroll") and not measured else "other"
    return needs[0]


def _step_view(step, rows_by_event, sig, decision, error, values, needs_start=False,
               start_choice=False, measured=False) -> Dict[str, Any]:
    status, rows = _status_of(step, rows_by_event)
    keep = decision.get("keep")
    judge = decision.get("judge") or {}
    raw_status = [r["status"] for r in rows]
    included = any(r["outcome"] == "included" for r in rows)
    dropped = keep == "drop" or (rows and all("검토: 제외" in (r.get("reason") or "") for r in rows))
    needs = []
    if not dropped:
        if any(r["blocking"] for r in rows):
            needs.append("unconvertible" if status == "unconvertible" else "review")
        elif any(r["status"] == tc.ORIGINAL for r in rows) and keep != "accept" and not decision.get("image"):
            needs.append("review")        # 원래 화면 좌표: 변환기는 막지 않지만 창을 옮기면 빗나간다
    visible = [x for x in sig or [] if x["kind"] != "debug"]
    kinds = {x["kind"] for x in visible}
    decided_input = bool(decision.get("input"))
    if "input" in kinds and not dropped and not decided_input:
        needs.append("input_choice")
    if "dynamic" in kinds and not dropped and not judge and not decided_input:
        needs.append("dynamic_value")
    if step["role"] == "human" and not dropped and not judge:
        needs.append("human")
    if needs_start and not dropped:
        needs.append("start_url")
    how = next((r.get("chosen") for r in rows if r.get("chosen")), None)
    if decision.get("reask") and not dropped:
        status = "review"            # 같이 있던 동작은 뺐다 - 남은 것은 사람이 고른 '다시 시키기' 하나
    todo = outside.events_of(step)
    refs, ref_notes = _ref_view(step)
    view = {
        "id": step["id"], "role": step["role"], "type": step["type"], "label": step_label(step),
        "detail": step_detail(step, values), "app": step.get("app"), "status": "removed" if dropped else status,
        "raw_status": raw_status, "how": how,
        "reasons": list(dict.fromkeys(ref_notes + [r["reason"] for r in rows]))[:3],
        "signals": visible, "debug_signals": [x["code"] for x in sig or [] if x["kind"] == "debug"],
        "decision": _public_decision(decision), "needs": needs, "blocking": bool(needs),
        "why": _why_code(step, needs, rows, how, todo, measured),
        "error": error, "irreversible": bool(step.get("irreversible")) or any(outside.danger(e) for e in todo),
        "human_reason": step.get("human_reason"),
        "options": _options(step, status, rows, kinds, todo)
        + (["start_url", "continue_page"] if start_choice or decision.get("start_url") else []),
        "window_app": _app_key([(None, step)]),
        "has_point": any(e.get("point") for e in step.get("events") or []),
    }
    if refs:
        view["refs"] = refs
    if todo:
        view["shell"] = {"count": len(todo), "danger": sum(1 for e in todo if outside.danger(e)),
                         "rest": sum(1 for r in rows if r["status"] == tc.UNRESOLVED)}
    return view


def _options(step, status, rows, signal_kinds, todo) -> List[str]:
    if step["role"] == "human":
        return ["drop", "human_check"]
    opts = ["drop"]
    if status == "review":
        opts.insert(0, "accept")
    kinds = {e["kind"] for e in step.get("events") or []}
    if "app.open" in kinds and status == "unconvertible":
        opts.append("launch")
    if "browser.navigate" in kinds and status == "unconvertible":
        opts.append("goto")
    if any(e.get("other_shot") for e in step.get("events") or []):
        opts.append("dialog_title")
    if step["role"] == "act" and status != "removed" and kinds & {"key.press", "text.input"}:
        opts.append("check_file")
    if todo:
        if "accept" in opts:
            opts.remove("accept")               # 내용을 보지 않고 '그대로 쓰기'로 넘어가지 못하게
        opts.insert(0, "shell")
    if reask.possible(rows):
        opts.insert(1 if todo else 0, "reask")        # 그대로 재생할 수 없는 동작 - AI에게 다시 시키기
    if signal_kinds & {"input", "dynamic"}:
        opts += ["input_run", "input_literal"]          # 실행 입력으로 받기 / 고정값(원래 글자)으로
    if "dynamic" in signal_kinds:
        opts += ["judge_fixed", "judge_agent", "judge_human"]
    elif status not in ("removed", "unconvertible") and step["role"] == "act":
        # 참고 신호만 있거나 신호가 없어도 고를 수는 있다. 변환 불가 단계에는 주지 않는다 - 물어본 뒤에 할 동작이 없어서
        # 질문을 다 적어도 저장이 계속 막혔다(2026-12-27 사용자 시험에서 여기에 갇혔다).
        opts += ["judge_agent", "judge_human"]
    return opts


def _public_decision(decision: dict) -> Dict[str, Any]:
    out = {k: decision[k] for k in ("keep", "input", "launch", "goto", "start_url", "continue_page", "confirm_text",
                                    "dialog_title", "check_file", "rest")
           if decision.get(k)}
    if decision.get("judge"):
        out["judge"] = {k: decision["judge"].get(k) for k in ("as", "prompt", "output", "options", "into", "ask")
                        if decision["judge"].get(k) is not None}
    if decision.get("image"):
        out["image"] = decision["image"]
    if decision.get("shell"):
        out["shell"] = True
    if decision.get("reask"):
        out["reask"] = {k: decision["reask"].get(k) for k in ("text", "ai", "folder", "edits")}
    return out


def _inputs_view(conv, chosen, decisions) -> List[Dict[str, Any]]:
    by_event = {e["native_id"]: (s, e) for _t, s in chosen for e in s.get("events") or []}
    out = []
    literal_steps = {sid for sid, d in decisions.items() if (d.get("input") or {}).get("mode") == "literal"}
    for param in conv["parameters"]:
        steps = []
        for eid in param["used_by"]:
            if eid in by_event:
                steps.append(by_event[eid][0])
        first = steps[0] if steps else None
        out.append({"name": param["name"], "kind": param["kind"], "length": param.get("original_length"),
                    "source": first.get("value_source") if first else None,
                    "steps": [s["id"] for s in steps], "mode": "secret" if param["kind"] == "secret" else "run_input"})
    for _t, s in chosen:
        if s["id"] in literal_steps:
            text = next((e.get("text") for e in s["events"] if e["kind"] == "text.input"), None)
            out.append({"name": None, "kind": "text", "length": len(text) if isinstance(text, str) else None,
                        "source": s.get("value_source"), "steps": [s["id"]], "mode": "literal"})
    return out


def _windows(chosen, promote) -> List[Dict[str, Any]]:
    """창 바인딩이 될 창: 앱 이름과 (저장 때 .ams에 들어갈) 제목 길이. 제목 글자는 따로 눌러야 보인다."""
    seen = {}
    titles = promote.get("window_titles") or {}
    for _t, s in chosen:
        for e in s.get("events") or []:
            win = e.get("window")
            if isinstance(win, dict) and win.get("title"):
                app = bridge.app_key(win.get("app"))
                seen.setdefault(app, {"app": app, "title_length": len(titles.get(app) or win["title"]),
                                      "edited": app in titles})
    return list(seen.values())


def _app_key(chosen) -> Optional[str]:
    for _t, s in chosen:
        for e in s.get("events") or []:
            win = e.get("window")
            if isinstance(win, dict) and win.get("app"):
                return bridge.app_key(win["app"])
    return None


def _public_quality(q: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("total_actions", "included_steps", "browser_semantic", "window_relative", "absolute_coordinates",
            "desktop_elements", "required_parameters", "judgments")
    return {k: q.get(k) for k in keys}


# ---------------------------------------------------------------- 결정 검사
JUDGE_OUTPUTS = ("boolean", "choice", "text")
JUDGE_ASK = ("codex_cli", "claude_cli", "local_ai", "claude_cli,codex_cli", "codex_cli,claude_cli")     # 먼저 물을 창 없는 AI. 답을 못 하면 사람에게 넘어간다


def clean_decision(step_view: Optional[dict], raw: Dict[str, Any], *, seen: Optional[str] = None,
                   reask_seen: Optional[str] = None) -> Dict[str, Any]:
    """화면에서 온 결정 하나를 검사해 덮개에 쓸 모양으로. 값·명령 글자는 받지 않는다.
    예외: AI에게 다시 시킬 글(reask)은 사람이 초안을 보고 고친 글이라 받는다(computer_use/reask.py)."""
    if not isinstance(raw, dict):
        raise ReviewError("bad_decision", "결정은 객체여야 합니다.")
    if raw.get("reask") is not None:
        if not reask_seen:
            raise ReviewError("bad_decision", "이 단계는 AI에게 다시 요청할 수 없습니다.")
        if any(raw.get(k) for k in raw if k != "reask"):
            raise ReviewError("bad_decision", "다시 요청은 다른 결정과 함께 선택할 수 없습니다.")
        try:
            return {"reask": reask.clean(raw["reask"], reask_seen)}
        except reask.ReaskError as exc:
            raise ReviewError(exc.code, str(exc)) from exc
    out: Dict[str, Any] = {}
    if raw.get("keep") is not None:
        if raw["keep"] not in _KEEP:
            raise ReviewError("bad_decision", "keep은 accept 또는 drop입니다.")
        out["keep"] = raw["keep"]
    if raw.get("judge") is not None:
        j = raw["judge"]
        if not isinstance(j, dict) or j.get("as") not in ("fixed", "agent", "human"):
            raise ReviewError("bad_decision", "판단 선택은 fixed/agent/human입니다.")
        clean = {"as": j["as"]}
        if j["as"] != "fixed":
            prompt = " ".join(str(j.get("prompt") or "").split())
            if not prompt or len(prompt) > 300:
                raise ReviewError("bad_decision", "판단 질문을 1~300자로 입력해 주세요.")
            output = j.get("output") or "boolean"
            if output not in JUDGE_OUTPUTS:
                raise ReviewError("bad_decision", "판단 결과 형식은 예/아니오·선택·텍스트입니다.")
            clean.update(prompt=prompt, output=output)
            if j["as"] == "agent" and j.get("ask"):
                if j["ask"] not in JUDGE_ASK:
                    raise ReviewError("bad_decision", "판단을 질문할 곳이 올바르지 않습니다.")
                clean["ask"] = j["ask"]
            if output != "boolean":
                into = str(j.get("into") or "").strip()
                if not into or len(into) > 30:
                    raise ReviewError("bad_decision", "판단 결과를 저장할 변수 이름이 필요합니다.")
                clean["into"] = into
            if output == "choice":
                options = [str(o).strip() for o in j.get("options") or [] if str(o).strip()]
                if len(options) < 2 or len(options) > 50:
                    raise ReviewError("bad_decision", "선택 후보를 2~50개 입력해 주세요.")
                clean["options"] = options
        out["judge"] = clean
    if raw.get("input") is not None:
        inp = raw["input"]
        if not isinstance(inp, dict) or inp.get("mode") not in ("run_input", "literal"):
            raise ReviewError("bad_decision", "입력 방식은 실행할 때 입력 또는 값 저장입니다.")
        if inp["mode"] == "literal" and step_view and step_view.get("value_source") == "secret_like":
            raise ReviewError("secret_literal", "비밀처럼 보이는 값은 매크로에 저장할 수 없습니다.")
        clean = {"mode": inp["mode"]}
        if inp.get("param"):
            name = re.sub(r"[{}$\s:]+", "_", str(inp["param"]).strip()).strip("_")[:30]
            if name:
                clean["param"] = name
        out["input"] = clean
    for key in ("dialog_title", "check_file"):
        if raw.get(key):
            out[key] = " ".join(str(raw[key]).split())[:500]
    for key in ("image", "launch", "goto", "start_url"):
        if raw.get(key):
            value = str(raw[key]).strip()
            if key in ("goto", "start_url") and not re.match(r"^https?://", value):
                raise ReviewError("bad_decision", "시작 주소는 http/https여야 합니다.")
            out[key] = value[:500]
    if raw.get("confirm_text"):
        value = str(raw["confirm_text"]).strip()
        if not re.fullmatch(r"[0-9a-f]{12}", value):
            raise ReviewError("bad_decision", "결과 확인 후보가 올바르지 않습니다.")
        out["confirm_text"] = value                      # 화면 글자가 아니라 지문만 덮개에 둔다
    if raw.get("continue_page"):
        if out.get("start_url"):
            raise ReviewError("bad_decision", "웹 주소와 '앞 페이지에서 이어서 하기'는 함께 선택할 수 없습니다.")
        out["continue_page"] = True
    if raw.get("shell"):
        if not seen:
            raise ReviewError("bad_decision", "변환할 명령이나 파일 수정이 없습니다.")
        if raw["shell"] is not True and raw["shell"] != seen:
            raise ReviewError("command_changed", "확인한 내용과 지금 기록의 내용이 다릅니다. 다시 확인하세요.")
        out["shell"] = seen
        if raw.get("rest") == "drop":
            out["rest"] = "drop"                # 함께 이어진 '옮길 수 없는 것'은 뺀다
    return out


# ---------------------------------------------------------------- 창 보정 실측 (B6)
def measure_window(title: str, process: str = "") -> Optional[Dict[str, Any]]:
    """그 창의 배율·제목 표시줄·테두리를 잰다. 창을 움직이거나 누르지 않는다."""
    if sys.platform != "win32" or not title:
        return None
    import ctypes
    from ctypes import wintypes
    import window_utils
    found = window_utils.find_windows(title, process or None)
    if not found:
        return None
    hwnd = found[0]["hwnd"]
    if window_utils.is_minimized(hwnd):
        return {"error": "minimized", "title": found[0]["title"]}
    client = window_utils.get_client_rect_on_screen(hwnd)
    rect = wintypes.RECT()
    dwm = ctypes.WinDLL("dwmapi")
    if dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    try:
        dpi = ctypes.windll.user32.GetDpiForWindow(wintypes.HWND(hwnd)) or 96
    except AttributeError:
        dpi = 96
    if not client:
        return None
    scale = dpi / 96.0
    return {"scale": scale, "caption_px": int(client[1] - rect.top), "border_px": int(client[0] - rect.left),
            "measured": True, "process": found[0]["process_name"],
            "basis": f"창 '{found[0]['process_name']}' {round(scale * 100)}%, 제목 표시줄 {int(client[1] - rect.top)}px"}


def default_calibration() -> Optional[Dict[str, Any]]:
    """창이 없을 때의 추정(이 PC 화면 배율 + Windows 11 기본 제목 표시줄). 검토 필요로 남는다."""
    scale = 1.25
    if sys.platform == "win32":
        try:
            import ctypes
            scale = (ctypes.windll.user32.GetDpiForSystem() or 120) / 96.0
        except (AttributeError, OSError):
            pass
    return {"scale": scale, "caption_px": round(30.4 * scale), "border_px": 1,
            "basis": f"추정 - 이 PC 화면 배율 {round(scale * 100)}%, Windows 11 기본 제목 표시줄(그 창이 열려 있으면 실측하세요)"}


def desktop_size() -> Optional[Tuple[int, int]]:
    try:
        import pyautogui
        w, h = pyautogui.size()
        return int(w), int(h)
    except Exception:          # noqa: BLE001 - 화면이 없는 시험 환경
        return None
