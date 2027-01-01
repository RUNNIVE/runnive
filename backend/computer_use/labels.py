# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""이름 붙이기 — 작업·단계에 안전한 이름. 이름은 화면에 보일 뿐 저장하지 않는다(사용자 이름만 저장).

재료는 '보이는 것'만: 동작마다 모델이 쓴 짧은 설명(Claude action_summary, Codex 셀 title), AI가 스스로 쓴
계획 항목, 구조(앱·동작 종류). 생각 글·어시스턴트 긴 문장은 후보가 아니다(설계 3.6). 번역하지 않는다(3.12).

모든 후보는 거른다: 그 기록에서 AI가 입력한 값·비밀 모양·4자리 이상 숫자·메일·URL·따옴표 안 글자를 지우고,
남은 말이 너무 짧으면 다음 후보로 넘어간다.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .analysis import CORE_ROLES, norm

LABELER_VERSION = 4          # 4: 이름을 30자에서 자르지 않음  2: 준비·스크립트(tool) 단계 이름  3: 풀린 브라우저 대상 이름(ref → element)
LIMIT = 200                  # 이름을 '…'로 자르지 않는다 - 화면이 줄을 바꿔 다 보인다. 한 줄이 아주 길 때만의 안전선
_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'|“[^”]*”|‘[^’]*’|「[^」]*」|`[^`]*`")
_PATTERNS = [re.compile(r"https?://\S+|www\.\S+", re.I), re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
             re.compile(r"\d[\d,.\-]{3,}"), re.compile(r"\b[A-Za-z0-9_\-+/=]{20,}\b"),
             re.compile(r"[A-Za-z]:\\\S+|/(?:[\w.-]+/)+[\w.-]+")]
_TYPE_WORD = {"click": "클릭", "input": "입력", "submit": "입력 후 제출", "key": "키 누르기", "scroll": "스크롤",
              "drag": "끌기", "app": "앱 열기", "navigate": "주소 열기", "clipboard": "클립보드에 추가",
              "other": "동작", "observe": "화면 보기", "external": "RUNNIVE 밖 도구", "wait": "대기",
              "access": "권한 요청", "human": "사용자가 무언가 했을 수 있음", "tool": "준비·스크립트"}
# 접힌 준비·스크립트(tool) 단계 안 사건 이름. 코드 실행(op=script)은 kind와 상관없이 '페이지 스크립트'다.
_TOOL_WORD = {"browser.new_page": "새 탭", "browser.close": "탭 닫기", "browser.tab_select": "탭 변경",
              "browser.resize": "창 크기 변경", "browser.preview_start": "미리보기 서버 켜기",
              "browser.preview_stop": "미리보기 서버 끄기"}
_EXTERNAL_WORD = {"shell": "셸 명령", "file": "파일 작업", "web": "웹 가져오기", "ornel": "RUNNIVE 도구",
                  "browser_pane": "브라우저 창 도구", "other_tool": "다른 도구"}
_LOOK_WORD = {"verify": "결과 확인", "explore": "살펴보기", "observe": "화면 보기"}
HUMAN_WORD = {"followup_request": "앞 요청 바로 뒤의 새 요청 - 그 사이 사용자가 화면을 만졌을 수 있음",
              "permission_wait": "권한 확인을 기다림 - 사용자가 승인 창을 눌렀을 수 있음",
              "asked_user": "AI가 사용자에게 질문함",
              "screen_changed": "AI 동작 없이 화면이 크게 변경됨",
              "long_pause_changed": "오래 쉰 뒤 다른 화면"}


def record_values(steps: Iterable[dict]) -> List[str]:
    out = []
    for st in steps:
        for e in st.get("events") or []:
            for key in ("text", "url", "keys"):
                v = e.get(key)
                if isinstance(v, str) and len(norm(v)) >= 2 and key != "keys":
                    out.append(v)
    return out


def scrub(text: Any, values: Iterable[str]) -> Optional[str]:
    """거르기. 남은 말이 의미 있게 남으면 그 글, 아니면 None."""
    if not isinstance(text, str) or not text.strip():
        return None
    out = " ".join(text.strip().splitlines()[0].split())
    for v in sorted({v for v in values if isinstance(v, str)}, key=len, reverse=True):
        nv = v.strip()
        if len(norm(nv)) < 2:
            continue
        out = re.sub(r"(?<!\w)" + re.escape(nv) + r"(?!\w)", " ", out, flags=re.I)
    out = _QUOTED.sub(" ", out)
    for pattern in _PATTERNS:
        out = pattern.sub(" ", out)
    words = [w for w in out.split() if not _secretish_word(w)]
    out = " ".join(words).strip(" ,.;:-–—·…")
    out = re.sub(r"\s+([,.;:])", r"\1", out)
    letters = re.sub(r"[\W\d_]+", "", out)
    if len(letters) < 3:
        return None
    if len(out) > LIMIT:
        cut = out[:LIMIT - 1]
        if " " in cut[10:]:
            cut = cut[:cut.rfind(" ")]
        out = cut.rstrip(" ,.;:-")
    return out


def _secretish_word(word: str) -> bool:
    """비밀번호·토큰처럼 보이는 낱말(글자와 숫자가 섞이고 길다). 'Save-As' 같은 보통 낱말은 남긴다."""
    w = word.strip(".,;:!?()[]{}")
    if any(k in norm(w) for k in ("password", "passwd", "비밀번호", "token", "토큰", "secret")):
        return False            # 낱말 자체는 비밀이 아니다(값이 아니라 칸 이름)
    if len(w) < 8 or not re.search(r"\d", w) or not re.search(r"[^\W\d_]", w):
        return False
    return len(w) >= 12 or bool(re.search(r"[^\w]", w)) or (w.lower() != w and w.upper() != w)


def contains_typed(text: str, values: Iterable[str]) -> bool:
    low = norm(text)
    return any(len(norm(v)) >= 2 and norm(v) in low for v in values if isinstance(v, str))


# ---------------------------------------------------------------- 단계 이름
_ROLE_WORD = {"button": "버튼", "link": "링크", "checkbox": "체크박스", "radio": "라디오 버튼", "switch": "스위치",
              "tab": "탭", "menuitem": "메뉴", "option": "선택지", "heading": "제목", "listitem": "목록 항목",
              "treeitem": "항목", "cell": "칸", "row": "줄", "img": "이미지"}


def _safe_name(text: Any, values: Iterable[str]) -> Optional[str]:
    """화면 요소 이름을 단계 이름에 써도 되나. 짧은 버튼 이름('저장')은 살리고, AI가 입력한 값이 섞였거나
    숫자·주소·메일·토큰 모양이 있으면 통째로 쓰지 않는다(일부만 가린 이름은 오히려 헷갈린다)."""
    if not isinstance(text, str) or not text.strip() or "\n" in text:
        return None
    out = " ".join(text.split())
    if contains_typed(out, values) or _QUOTED.search(out) or any(p.search(out) for p in _PATTERNS):
        return None
    if any(_secretish_word(w) for w in out.split()) or not re.sub(r"[\W\d_]+", "", out):
        return None
    return out if len(out) <= LIMIT else out[:LIMIT].rstrip()


def _resolved_target(st: dict, values) -> Optional[str]:
    """ref를 풀어 얻은 브라우저 대상의 사람용 이름('버튼 '저장''). 이름도 거른다(입력값·숫자·주소). 못 거르면 None."""
    ev = next((e for e in st["events"] if e.get("how") == "resolved_ref" and e.get("element")), None)
    if ev is None:
        return None
    el = ev["element"]
    name = _safe_name(el.get("name") if el.get("by") == "role" else el.get("value"), values or [])
    if not name:
        return None
    if el.get("by") == "role":
        return f"{_ROLE_WORD.get(el.get('role'), el.get('role'))} '{name}'"
    if el.get("by") == "placeholder":
        return f"입력란 '{name}'"
    return f"'{name}'"


def _tool_word(e: dict) -> str:
    if e.get("op") == "script":
        return "페이지 스크립트"
    return _TOOL_WORD.get(e["kind"], "도구 제어")


def step_label(st: dict, values=None) -> str:
    if st["role"] == "human":
        return HUMAN_WORD.get(st.get("human_reason"), _TYPE_WORD["human"])
    target = _resolved_target(st, values) if st["type"] in ("click", "input", "submit", "scroll") else None
    if target:
        return {"click": f"{target} 클릭", "input": f"{target}에 입력", "submit": f"{target}에 입력 후 제출",
                "scroll": f"{target}까지 스크롤"}[st["type"]]
    if st["type"] == "tool":
        words = Counter(_tool_word(e) for e in st["events"])
        n = len(st["events"])
        if len(words) == 1:
            word = next(iter(words))
            return f"{word} ×{n}" if n > 1 else word
        parts = "·".join(f"{w} {c}" for w, c in words.most_common(3))
        return f"준비·스크립트 ×{n} ({parts})"
    if st["type"] == "external":
        ev = st["events"][0]
        if len(st["events"]) > 1:
            kinds = Counter(e["kind"] for e in st["events"])
            if len(kinds) == 1:
                return f"{_EXTERNAL_WORD.get(ev['kind'], '다른 도구')} ×{len(st['events'])}"
            parts = "·".join(f"{_EXTERNAL_WORD.get(k, '다른 도구')} {c}" for k, c in kinds.most_common(3))
            return f"RUNNIVE 밖 도구 ×{len(st['events'])} ({parts})"
        return _EXTERNAL_WORD.get(ev["kind"], "다른 도구") + (f" · {ev['tool']}" if ev.get("tool") and ev["kind"] in ("ornel", "browser_pane", "other_tool") else "")
    if st["role"] in _LOOK_WORD and st["type"] == "observe":
        return _LOOK_WORD[st["role"]]
    word = _TYPE_WORD.get(st["type"], "동작")
    ev = st["events"][0] if st["events"] else {}
    if st["type"] == "key":
        keys = next((e.get("keys") for e in st["events"] if e.get("keys")), None)
        if keys and len(keys) <= 24:
            first = next(e for e in st["events"] if e.get("keys"))
            if first.get("hold"):
                return f"키 {keys} 누르고 있기"
            return f"키 {keys} ×{first['repeat']}" if (first.get("repeat") or 1) > 1 else f"키 {keys}"
    if st["type"] == "scroll":
        n = len(st["events"])
        direction = {"down": "아래", "up": "위", "left": "왼쪽", "right": "오른쪽"}.get(ev.get("direction") or "", "")
        return f"스크롤 {direction} ×{n}".replace("  ", " ") if n > 1 else f"스크롤 {direction}".strip()
    if st["type"] == "app" and ev.get("target_app"):
        return f"{ev['target_app']} 열기"
    if st["type"] == "click" and (ev.get("count") or 1) > 1:
        return "두 번 클릭" if ev.get("count") == 2 else "세 번 클릭"
    if st["type"] == "click" and ev.get("button") == "right":
        return "오른쪽 클릭"
    if st["type"] == "access":
        return {"ask_user": "사용자에게 질문", "teach": "따라 하기 안내"}.get(ev.get("kind"), "권한 요청")
    return word


def step_detail(st: dict, values: List[str]) -> Optional[str]:
    """단계 옆에 보이는 짧은 설명(모델이 쓴 설명을 거른 것)."""
    events = list(st.get("events") or [])
    if st.get("type") in ("input", "submit"):
        events.sort(key=lambda e: e["kind"] != "text.input")       # 입력 단계는 입력 동작의 설명이 먼저
    for e in events:
        text = scrub(e.get("description"), values)
        if text:
            return text
    return None


# ---------------------------------------------------------------- 작업 이름
def task_name(task: dict, values: List[str], plans: List[dict]) -> Tuple[str, str]:
    """(이름, 출처). 출처: plan | description | structure | number. 사용자 이름은 overlay가 덮는다."""
    plan = _plan_name(task, plans, values)
    if plan:
        return plan, "plan"
    core = [s for s in task["steps"] if s["role"] in ("act", "failed")]
    descriptions = []
    for st in core:
        for e in reversed(st["events"]):       # 클릭+입력+Enter면 마무리 동작(Enter)의 설명이 뜻을 담는다
            text = scrub(e.get("description"), values)
            if text:
                descriptions.append(text)
                break
    if descriptions:
        common, count = Counter(descriptions).most_common(1)[0]
        name = common if count >= 2 else descriptions[-1]      # 겹치는 설명이 없으면 마지막(마무리) 동작
        return _repeat(name, task), "description"
    name = _structure(task)
    if name:
        return _repeat(name, task), "structure"
    return f"작업 {task['number']}", "number"


def _repeat(name: str, task: dict) -> str:
    rep = task.get("repeat")
    if not rep:
        return name
    suffix = f" ×{rep['count']}"
    if len(name) + len(suffix) > LIMIT:
        name = name[:LIMIT - len(suffix)].rstrip()
    return name + suffix


def _structure(task: dict) -> Optional[str]:
    core = [s for s in task["steps"] if s["role"] in CORE_ROLES and s["role"] != "human"]
    if not core:
        looks = sum(1 for s in task["steps"] if s["type"] == "observe")
        return f"화면 살펴보기 {looks}번" if looks > 1 else ("화면 살펴보기" if looks else None)
    app = task.get("app")
    first = core[0]
    if first["type"] == "app" and first["events"][0].get("target_app"):
        return f"{first['events'][0]['target_app']} 열기" + (" 후 조작" if len(core) > 1 else "")
    types = [s["type"] for s in core]
    where = f"{app}에서 " if app else ""
    if all(s["role"] == "external" for s in core):
        kinds = Counter(e["kind"] for s in core for e in s["events"])
        total = sum(kinds.values())
        return _EXTERNAL_WORD.get(kinds.most_common(1)[0][0], "다른 도구") + (f" {total}번" if total > 1 else "")
    if "submit" in types:
        return f"{where}입력 후 제출"
    if "input" in types and "click" in types:
        return f"{where}입력하고 누르기"
    if "input" in types:
        return f"{where}입력"
    if "navigate" in types:
        return "웹 페이지 열기" + (" 후 조작" if len(core) > 1 else "")
    if types and all(t == "click" for t in types):
        return f"{where}클릭 {len(types)}번" if len(types) > 1 else f"{where}클릭"
    return f"{where}조작 {len(core)}단계"


def _plan_name(task: dict, plans: List[dict], values: List[str]) -> Optional[str]:
    """AI 계획에서 이 작업 시간 안에 '완료'로 바뀐 항목이 정확히 하나면 그 이름."""
    if not plans or not task.get("start"):
        return None
    t0, t1 = task["start"], task.get("next_start") or float("inf")      # 다음 작업이 시작하기 전까지
    done_before = set()
    completed = []
    for plan in sorted([p for p in plans if p.get("at") is not None], key=lambda p: p["at"]):
        for item in plan["items"]:
            key = norm(item["text"])
            if item.get("status") == "completed":
                if key not in done_before and t0 <= plan["at"] < t1:
                    completed.append(item["text"])
                done_before.add(key)
    uniq = list(dict.fromkeys(completed))
    if len(uniq) != 1:
        return None
    return scrub(uniq[0], values)


def label_all(analysis: Dict[str, Any], plans: List[dict]):
    tasks = analysis["tasks"]
    values = record_values(s for t in tasks for s in t["steps"])
    for i, task in enumerate(tasks):
        task["next_start"] = tasks[i + 1]["start"] if i + 1 < len(tasks) else None
        task["auto_name"], task["auto_name_source"] = task_name(task, values, plans)
    analysis["values"] = values
