# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💬 말로 작업 만들기·고치기 - 앱 안에서 적은 말을 이 PC의 Claude Code·Codex(창 없이)에게 보내 초안을 받는다.

AI 앱을 따로 열지 않아도 "매일 아침 ○○ 열어서 △△ 눌러 줘"를 작업으로 만든다. 지키는 것:

- **글만 보낸다.** 화면은 찍지 않는다. 만들기는 사용자가 적은 말만, 고치기는 그 작업의 .ams 글
  (입력할 글자 포함 - `${비밀:이름}`은 이름만 있고 값은 없다)과 적은 말을 보낸다. 앱이 보내기 전에 알린다.
- **AI는 아무것도 못 한다.** 판단 실행기와 같은 묶음(도구·MCP·설정 끔, 빈 임시 폴더)으로 띄우고 JSON 답만 받는다.
  AI가 PC를 조작하거나 Ornel을 다시 부르는 일이 없다.
- **초안일 뿐이다.** 답은 Ornel이 평소 저장 검사(간단 단계 번역·.ams 검사)를 통과해야 초안이 되고, 사람이
  미리보기를 보고 [저장]/[적용]해야 파일이 된다. 고치기 적용은 지문(fingerprint)이 그대로일 때만 하고,
  직전 모습은 버전으로 남는다(🕘로 되돌리기).
- **AI는 화면을 못 봤다.** 누를 글자·버튼 이름은 짐작이다 - 짐작한 것은 notes로 받아 미리보기에 보인다.
- 설정 → AI 연결 → '창 없이 묻기'에서 켠 실행기만 쓴다(판단과 같은 동의).
"""

from __future__ import annotations

import difflib
import json
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from .headless_judge import LABELS, PROVIDERS, JudgeError, _Job

ASK_TIMEOUT = 300.0      # 작업 하나를 쓰는 데는 판단보다 오래 걸린다
DRAFT_TTL = 3600.0
MAX_DRAFTS = 20
REQUEST_MAX = 2000       # 적은 말 길이 제한
REPAIR_ROUNDS = 1        # 검사에 걸리면 오류를 돌려주고 한 번 더 묻는다

CREATE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "steps_json": {"type": "string"},
        "inputs_json": {"type": "string"},
        "description": {"type": "string"},
        "aliases": {"type": "array", "items": {"type": "string"}},
        "irreversible": {"type": "boolean"},
        "notes": {"type": "string"},
        "cannot_do": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["name", "steps_json", "inputs_json", "description", "aliases", "irreversible",
                 "notes", "cannot_do", "reason"],
    "additionalProperties": False,
}

EDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "script": {"type": "string"},
        "summary": {"type": "string"},
        "notes": {"type": "string"},
        "cannot_do": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["script", "summary", "notes", "cannot_do", "reason"],
    "additionalProperties": False,
}

_COMMON_RULES = [
    "You are the authoring assistant inside RUNNIVE, a Windows desktop automation tool. You only WRITE a draft; "
    "you cannot run anything, see the screen, read files or call tools. Reply only in the required JSON shape.",
    "You have NOT seen the user's screen. Any button text, window title or page text you use is a guess - "
    "list every guessed target in notes (Korean, short bullet-like sentences) so the user can check it.",
    "Never write a password, card number or other secret as a literal value. Use ${비밀:이름} (a saved "
    "credential) or a secret input instead, and mention it in notes.",
    "Prefer text/image/browser targets over screen coordinates. Do not add steps that send, delete, buy or "
    "post something unless the user clearly asked for it.",
    "If the request cannot be done with these steps, or is too unclear to draft, set cannot_do to true and "
    "explain in reason (Korean). Do not invent features.",
    "Write name, notes, reason and summary in Korean.",
]


def _simple_step_guide() -> str:
    """AI 앱에게 주는 save_workflow 설명·단계 스키마를 그대로 쓴다(같은 계약 - 따로 쓰면 어긋난다)."""
    import agent_cli
    tool = next((t for t in agent_cli.TOOLS if t.get("name") == "save_workflow"), None) or {}
    props = (tool.get("inputSchema") or {}).get("properties") or {}
    return "\n".join([
        "Tool description: " + str(tool.get("description") or ""),
        "steps: " + str((props.get("steps") or {}).get("description") or ""),
        "Step schema (each step object): " + json.dumps(agent_cli._SIMPLE_STEP_SCHEMA, ensure_ascii=False),
        "inputs: " + str((props.get("inputs") or {}).get("description") or ""),
    ])


def create_prompt(request: str, errors: Optional[List[Any]] = None, previous: Optional[Dict[str, Any]] = None) -> str:
    lines = list(_COMMON_RULES) + [
        "",
        "Task: turn the user's request into RUNNIVE 'simple steps'. Put the steps array, JSON-encoded, in "
        "steps_json (e.g. \"[{\\\"do\\\":\\\"open_url\\\",\\\"url\\\":\\\"https://example.com\\\"}]\"). "
        "Values that change every run become ${입력명} and are described in inputs_json (a JSON-encoded object, "
        "\"{}\" if none). name is a short Korean task name. description is one Korean sentence on what the task "
        "does; aliases are 1-5 short Korean phrases a user would say to ask for it (AI apps find the task by these). "
        "irreversible is true if the task sends, posts, deletes, pays or submits something that cannot be undone.",
        "",
        _simple_step_guide(),
        "",
        "User request:",
        request,
    ]
    if errors:
        lines += ["", "Your previous draft failed RUNNIVE's check. Fix these problems and answer again:",
                  json.dumps(errors, ensure_ascii=False, default=str)[:4000]]
        if previous:
            lines += ["Previous steps_json:", str(previous.get("steps_json") or "")[:8000]]
    return "\n".join(lines)


def edit_prompt(request: str, script: str, guide: str, errors: Optional[str] = None,
                previous: Optional[str] = None) -> str:
    lines = list(_COMMON_RULES) + [
        "",
        "Task: change the existing RUNNIVE workflow below as the user asks. Return the WHOLE new .ams script in "
        "script (not a diff). Keep everything the user did not ask to change exactly as it is, including names, "
        "comments, images (asset references) and credential references. summary is one Korean sentence on "
        "what changed.",
        "",
        "RUNNIVE script (.ams) guide:",
        guide,
        "",
        "Current script:",
        script,
        "",
        "User request:",
        request,
    ]
    if errors:
        lines += ["", "Your previous script failed RUNNIVE's check. Fix this and answer again:", errors[:4000]]
        if previous:
            lines += ["Previous script:", previous[:20000]]
    return "\n".join(lines)


class BuilderError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 400, **extra: Any):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.extra = extra


def _loads(text: Any, kind: type, field: str):
    try:
        value = json.loads(str(text or ""))
    except ValueError as exc:
        raise BuilderError("bad_answer", f"AI 답의 {field}가 JSON이 아닙니다.") from exc
    if not isinstance(value, kind):
        raise BuilderError("bad_answer", f"AI 답의 {field} 모양이 맞지 않습니다.")
    return value


class NaturalLanguageBuilder:
    def __init__(self, judge, store_getter: Callable[[], Any], *, guide_getter: Callable[[], str],
                 scrub: Callable[[Any], Any] = lambda v: v, clock: Callable[[], float] = time.time):
        self.judge = judge
        self.store_getter = store_getter
        self.guide_getter = guide_getter
        self.scrub = scrub
        self.clock = clock
        self._lock = threading.Lock()
        self._drafts: Dict[str, Dict[str, Any]] = {}
        self._jobs: set = set()             # 지금 돌고 있는 AI 호출(취소·앱 종료 때 끝낸다)

    # ---------------------------------------------------------------- 공통
    def providers(self) -> List[Dict[str, Any]]:
        out = []
        for provider in PROVIDERS:
            try:
                ok = bool(self.judge.available(provider))
            except Exception:
                ok = False
            out.append({"provider": provider, "label": LABELS[provider], "available": ok})
        return out

    def cancel(self) -> Dict[str, Any]:
        """돌고 있는 만들기·고치기를 끝낸다(AI 프로그램 프로세스까지). 창을 닫거나 앱을 끌 때도 부른다 -
        예전엔 끝까지(최대 10분) 돌았다."""
        with self._lock:
            jobs = list(self._jobs)
        for job in jobs:
            job.kill()
        return {"cancelled": len(jobs)}

    def _ask(self, provider: str, prompt: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        job = _Job()
        with self._lock:
            self._jobs.add(job)
        try:
            answer = self.judge.ask_text(provider, prompt, schema, timeout=max(ASK_TIMEOUT, self.judge.timeout()),
                                         job=job)
        except JudgeError as exc:
            if job.cancelled.is_set():
                raise BuilderError("cancelled", "만들기를 취소했습니다.", 409) from exc
            raise BuilderError("provider_error", exc.message, 502) from exc
        finally:
            with self._lock:
                self._jobs.discard(job)
        if job.cancelled.is_set():
            raise BuilderError("cancelled", "만들기를 취소했습니다.", 409)
        if not isinstance(answer, dict):
            raise BuilderError("bad_answer", "AI 답이 정해진 형식이 아닙니다.", 502)
        if answer.get("cannot_do") is True:
            raise BuilderError("cannot_do", "AI가 만들 수 없다고 답했습니다: "
                               + str(self.scrub(str(answer.get("reason") or "이유 없음")))[:500], 422)
        return answer

    @staticmethod
    def _request(text: Any) -> str:
        text = str(text or "").strip()
        if not text:
            raise BuilderError("empty_request", "무엇을 하는 작업인지 입력해 주세요.")
        if len(text) > REQUEST_MAX:
            raise BuilderError("request_too_long", f"설명은 {REQUEST_MAX}자까지 적을 수 있습니다.")
        return text

    def _keep(self, draft: Dict[str, Any]) -> Dict[str, Any]:
        now = self.clock()
        with self._lock:
            for key in [k for k, d in self._drafts.items() if now - d["at"] > DRAFT_TTL]:
                self._drafts.pop(key, None)
            while len(self._drafts) >= MAX_DRAFTS:
                self._drafts.pop(min(self._drafts, key=lambda k: self._drafts[k]["at"]))
            draft_id = uuid.uuid4().hex
            draft.update(id=draft_id, at=now)
            self._drafts[draft_id] = draft
        return draft

    def _take(self, draft_id: str, kind: str) -> Dict[str, Any]:
        with self._lock:
            draft = self._drafts.get(str(draft_id or ""))
            if not draft or draft["kind"] != kind or self.clock() - draft["at"] > DRAFT_TTL:
                raise BuilderError("no_draft", "이 초안은 이미 사용했거나 오래되어 없어졌습니다. 다시 만들어 주세요.", 404)
            return draft

    def _drop(self, draft_id: str):
        with self._lock:
            self._drafts.pop(draft_id, None)

    @staticmethod
    def _notes(answer: Dict[str, Any]) -> str:
        return str(answer.get("notes") or "").strip()[:2000]

    # ---------------------------------------------------------------- 만들기
    def draft_create(self, provider: str, request: Any) -> Dict[str, Any]:
        from .simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler
        text = self._request(request)
        store = self.store_getter()
        errors, answer = None, None
        for _round in range(REPAIR_ROUNDS + 1):
            answer = self._ask(provider, create_prompt(text, errors, answer), CREATE_SCHEMA)
            try:
                steps = _loads(answer.get("steps_json"), list, "steps_json")
                inputs = _loads(answer.get("inputs_json") or "{}", dict, "inputs_json")
            except BuilderError as exc:
                errors = [exc.message]
                continue
            name = str(answer.get("name") or "").strip()[:60] or "말로 만든 작업"
            try:
                compiled = SimpleWorkflowCompiler(store.assets_dir).compile(name, steps, inputs=inputs or None)
                script = store.script.generate_script(compiled["data"], assets_dir=store.assets_dir,
                                                      include_preserve=False)
                checked = store.validate(script)
            except SimpleWorkflowCompileError as exc:
                errors = exc.errors
                continue
            except Exception as exc:
                errors = [str(exc)]
                continue
            # 설명·부르는 말·되돌릴 수 없음 표시 - 비어 있으면 AI 앱이 이 작업을 찾지 못하고, 보내기 같은
            # 작업도 AI 실행 때 첫 번만 허락을 받는다(safety=confirmation_required면 실행마다 묻는다).
            metadata = {"description": str(answer.get("description") or "").strip()[:300],
                        "aliases": [str(a).strip()[:60] for a in (answer.get("aliases") or [])
                                    if str(a).strip()][:5]}
            if answer.get("irreversible") is True:
                metadata["safety"] = "confirmation_required"
            draft = self._keep({"kind": "create", "provider": provider, "name": name, "steps": steps,
                                "inputs": inputs, "script": script, "metadata": metadata})
            return {"status": "ok", "draft_id": draft["id"], "name": name, "script": script,
                    "steps": len(steps), "notes": self._notes(answer), "warnings": checked.get("warnings") or [],
                    "metadata": metadata, "provider": provider, "label": LABELS[provider]}
        raise BuilderError("draft_invalid", "AI가 사용한 초안이 RUNNIVE 검사를 통과하지 못했습니다. 설명을 조금 더 "
                           "구체적으로 입력해 다시 해 보세요.", 422,
                           details=json.loads(json.dumps(errors, ensure_ascii=False, default=str))[:10])

    def save_create(self, draft_id: str, name: Optional[str] = None) -> Dict[str, Any]:
        draft = self._take(draft_id, "create")
        final = str(name or draft["name"]).strip()[:60] or draft["name"]
        metadata = {k: v for k, v in (draft.get("metadata") or {}).items() if v}
        result = self.store_getter().save_simple(final, draft["steps"], inputs=draft["inputs"] or None,
                                                 metadata=metadata or None)
        self._drop(draft_id)
        return result

    # ---------------------------------------------------------------- 고치기
    def draft_edit(self, provider: str, workflow_id: str, request: Any) -> Dict[str, Any]:
        text = self._request(request)
        store = self.store_getter()
        source = store.get_source(workflow_id)
        before = store.get_data(source["id"])["data"]      # 가리지 않은 고치기 전 내용 - 검사에만 쓰고 AI에게 보내지 않는다
        guide = self.guide_getter()
        errors, previous, answer = None, None, None
        for _round in range(REPAIR_ROUNDS + 1):
            answer = self._ask(provider, edit_prompt(text, source["script"], guide, errors, previous), EDIT_SCHEMA)
            script = str(answer.get("script") or "")
            if not script.strip():
                errors, previous = "script가 비어 있습니다.", None
                continue
            try:
                checked = store.validate(script, input_names=store.runtime_input_names(source["id"]), before=before)
            except Exception as exc:
                errors, previous = str(getattr(exc, "message", None) or exc), script
                continue
            if script.strip() == source["script"].strip():
                raise BuilderError("no_change", "AI가 변경한 곳이 없다고 답했습니다. 수정할 내용을 더 구체적으로 입력해 주세요.", 422)
            diff = list(difflib.unified_diff(source["script"].splitlines(), script.splitlines(),
                                             "지금", "수정한 뒤", lineterm="", n=2))
            draft = self._keep({"kind": "edit", "provider": provider, "workflow_id": source["id"],
                                "fingerprint": source["fingerprint"], "script": script})
            return {"status": "ok", "draft_id": draft["id"], "workflow_id": source["id"],
                    "summary": str(answer.get("summary") or "").strip()[:300], "notes": self._notes(answer),
                    # 길어도 말없이 자르지 않는다 - 잘린 뒷부분의 변경을 모른 채 적용하게 된다.
                    "diff": "\n".join(diff[:800]) + (f"\n변경된 줄이 {len(diff) - 800}줄 더 있습니다(전부 보려면 "
                                                      "적용하지 말고 작업을 열어 확인하세요)" if len(diff) > 800 else ""),
                    "warnings": checked.get("warnings") or [],
                    "provider": provider, "label": LABELS[provider]}
        raise BuilderError("draft_invalid", "AI가 수정한 글이 RUNNIVE 검사를 통과하지 못했습니다: "
                           + str(errors)[:300], 422)

    def apply_edit(self, draft_id: str) -> Dict[str, Any]:
        draft = self._take(draft_id, "edit")
        # 지문이 그대로일 때만 - 초안을 만든 뒤 누가(사람·AI) 고쳤으면 덮어쓰지 않는다
        result = self.store_getter().create(draft["workflow_id"], draft["script"], overwrite=True,
                                            expected_fingerprint=draft["fingerprint"])
        self._drop(draft_id)
        return result

    def discard(self, draft_id: str):
        self._drop(str(draft_id or ""))
