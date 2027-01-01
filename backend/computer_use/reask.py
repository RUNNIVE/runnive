# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI에게 다시 시키기 - 그대로 재생할 수 없는 동작(replay.REASK)을 매크로의 🤖 AI에게 일 시키기 단계로(2026-12-15).

검토 화면의 '다시 시키기…'가 쓴다. 규칙:
  - 시킬 글의 초안은 기록에 있는 것으로만 만든다(그 요청, 동작마다 AI가 쓴 설명·명령·주소·대상 이름). 비밀처럼
    보이는 줄, 비밀 칸에 넣은 글자는 넣지 않는다.
  - **사람이 초안을 보고(고친 뒤) 고른 것만 단계가 된다.** 초안을 본 지문(seen)이 지금 초안과 같아야 받는다 -
    명령·파일의 '내용 보고 쓰기…'와 같은 원칙이다.
  - 받은 글은 사람이 쓴 글이라 검토 덮개에 그대로 둔다(저장할 매크로에 들어갈 글이다). 비밀처럼 보이면 받지 않는다.
  - 실제로 보낼 때마다 엔진이 다시 묻는다(macro_core._run_ai_task). 여기는 만들 때의 규칙뿐이다.
"""

from __future__ import annotations

import ntpath
from typing import Any, Dict, List, Optional

from . import outside, replay
from .ir.model import SECRET_HINT

PROVIDERS = ("claude_cli", "codex_cli")
_FROM_RECORD = {"claude_code": "claude_cli", "codex": "codex_cli"}
MAX_TEXT = 8000
MAX_REQUEST = 600
_CUT = "(비밀처럼 보이는 텍스트라 제외했습니다)"


class ReaskError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def possible(rows: List[Dict[str, Any]]) -> bool:
    """이 단계에 'AI에게 다시 시키기'로 나뉜 동작이 있나(변환 줄의 replay 갈래로 본다)."""
    return any(r.get("replay") == replay.REASK for r in rows)


def _text_value(e: Dict[str, Any]) -> Optional[str]:
    value = e.get("text")
    if isinstance(value, dict):
        value = value.get("value")
    return value if isinstance(value, str) and value.strip() else None


def _line(e: Dict[str, Any], secret_step: bool) -> Optional[str]:
    """동작 하나를 사람이 읽는 한 줄로. 할 말이 없으면 None."""
    where = f" ({e['app']})" if e.get("app") else ""
    kind = e.get("kind") or ""
    desc = " ".join(str(e.get("description") or "").split())
    if e.get("command"):
        return f"명령 실행: {e['command']}" + (f" (폴더: {e['cwd']})" if e.get("cwd") else "")
    if kind == "text.input":
        text = _text_value(e)
        if secret_step or text is None:
            desc = "" if text and text in desc else desc          # 설명에 비밀값이 그대로 들어 있다
            return (desc or "텍스트 입력") + " - 입력할 텍스트는 직접 정해 주세요" + where
        return f"'{text}' 입력" + (f" - {desc}" if desc else "") + where
    if e.get("files"):
        # 어느 파일을 바꿨는지는 알려 준다. 내용은 AI가 그 요청을 보고 다시 정한다(기록 내용이 길거나 비밀일 수 있다).
        words = {"write": "파일 쓰기", "edit": "파일 수정", "delete": "파일 삭제", "move": "파일 이동"}
        names = [f"{words.get(f.get('op'), '파일 변경')}: {f.get('path')}" for f in e["files"] if f.get("path")]
        if names:
            return "; ".join(names) + (f" - {desc}" if desc else "")
    if e.get("url") and kind.startswith("browser"):
        return f"주소 열기: {e['url']}" + (f" - {desc}" if desc else "")
    if desc:
        return desc + where
    if e.get("target_name"):
        return f"'{e['target_name']}' 누르기" + where
    if e.get("chord") or e.get("keys"):
        return f"{e.get('chord') or e.get('keys')} 키 누르기" + where
    if kind == "app.open" and e.get("app"):
        return f"'{e['app']}' 열기"
    if e.get("tool"):
        return f"{e['tool']} 도구로 한 일" + where
    return None


def _holds(text: str, secrets) -> bool:
    return any(" ".join(s.split()) in text for s in secrets)


def _lines(step: Dict[str, Any], secrets=()) -> List[str]:
    secret_step = step.get("value_source") == "secret_like"
    out: List[str] = []
    for e in step.get("events") or []:
        if e.get("cls") == "observation" or e.get("status") == "denied" or e.get("readonly") is True:
            continue                    # 읽기만 한 일은 다시 시킬 필요가 없다
        line = _line(e, secret_step)
        if not line:
            continue
        line = _CUT if outside.has_secret(line) or _holds(" ".join(line.split()), secrets) else line
        if line not in out:
            out.append(line)
    return out


def folder_of(step: Dict[str, Any], ir) -> str:
    """AI가 일할 폴더: 이 단계 → 같은 요청 → 그 기록에서 명령·파일이 돈 폴더. 없으면 빈 글(사람이 적는다)."""
    def first(events):
        for e in events:
            cwd = e.get("cwd")
            if isinstance(cwd, str) and ntpath.splitdrive(cwd)[0]:
                return ntpath.normpath(cwd)
        return None
    turn = step.get("turn_id")
    events = list(getattr(ir, "events", None) or [])
    return (first(step.get("events") or []) or first(e for e in events if e.get("turn_id") == turn)
            or first(events) or "")


def draft(step: Dict[str, Any], ir) -> Dict[str, Any]:
    """초안 {text, ai, folder}. 메모리에서 만들어 응답으로만 보낸다(저장하지 않는다)."""
    secrets = getattr(ir, "secrets", None) or ()
    lines = _lines(step, secrets) or ["(기록에 할 일의 설명이 없습니다. 무엇을 할지 직접 입력해 주세요.)"]
    parts = ["다음 일을 해 주세요."] + [f"- {x}" for x in lines]
    turns = getattr(ir, "turns", None) or {}
    request = " ".join(str((turns.get(step.get("turn_id")) or {}).get("request") or "").split())
    if request:
        # 요청 글의 비밀번호는 칸 이름 없이 말로 적혀 있다('비밀번호는 … 로 로그인해 줘'). 그런 말이 있으면 통째로 뺀다.
        cut = _CUT if outside.has_secret(request) or SECRET_HINT.search(request) or _holds(request, secrets) else request if len(request) <= MAX_REQUEST else request[:MAX_REQUEST] + "…"
        parts += ["", f"참고 - 처음 이 작업을 요청할 때의 요청: {cut}"]
    parts += ["", "다 하면 무엇을 했는지 짧게 알려 주세요."]
    return {"text": "\n".join(parts), "ai": _FROM_RECORD.get(getattr(ir, "provider", ""), "claude_cli"),
            "folder": folder_of(step, ir)}


def seen_of(proposal: Dict[str, Any]) -> str:
    return replay.digest_of(proposal["text"])


def clean(raw: Any, seen: str) -> Dict[str, Any]:
    """화면에서 온 '다시 시키기' 결정을 검사한다. seen은 지금 초안의 지문."""
    if not isinstance(raw, dict):
        raise ReaskError("bad_decision", "다시 요청 결정은 객체여야 합니다.")
    if raw.get("seen") != seen:
        raise ReaskError("reask_unseen", "요청 내용의 초안을 먼저 열어 보세요. 기록이 변경됐으면 다시 여세요.")
    text = str(raw.get("text") or "").replace("\r\n", "\n").strip()
    if not text or len(text) > MAX_TEXT:
        raise ReaskError("bad_decision", f"AI에게 전송할 프롬프트를 1~{MAX_TEXT}자로 입력해 주세요.")
    if outside.has_secret(text) or "${비밀:" in text.replace(" ", ""):
        raise ReaskError("bad_decision", "비밀번호나 키처럼 보이는 텍스트는 AI에게 전송하지 않습니다. 제외하고 다시 선택하세요.")
    ai = raw.get("ai")
    if ai not in PROVIDERS:
        raise ReaskError("bad_decision", "작업을 요청할 AI는 Claude Code 또는 Codex입니다.")
    folder = str(raw.get("folder") or "").strip()       # 이름 속 빈칸은 그대로 - 줄이면 다른 폴더가 된다
    if not ntpath.splitdrive(folder)[0] or not ntpath.isabs(folder):
        raise ReaskError("bad_decision", "AI가 일할 폴더를 전체 경로로 입력해 주세요(예: C:\\작업).")
    out = {"text": text, "ai": ai, "folder": ntpath.normpath(folder), "edits": raw.get("edits") is True, "seen": seen}
    return out


def step_spec(decision: Dict[str, Any]) -> Dict[str, Any]:
    """간단 단계(simple_workflows의 ai_task). RUNNIVE가 `${…}`를 변수로 읽지 않게 글자 그대로 둔다."""
    return {"do": "ai_task", "ai": decision["ai"], "prompt": outside._literal(decision["text"]),
            "folder": outside._literal(decision["folder"]), "edits": bool(decision.get("edits")),
            "name": "AI에게 다시 요청"}
