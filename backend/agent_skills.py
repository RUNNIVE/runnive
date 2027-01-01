# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""에이전트 설명서(Agent Skills) 내보내기 — Ornel 매크로를 Claude Code·Codex가 읽는 SKILL.md로 알린다.

원본은 언제나 Ornel 매크로다. 설명서는 어댑터일 뿐이다(프로젝트_방향성.md 2026-08-12 확정):
  - 단계는 넣지 않는다. **무엇을 하는지와 어떻게 부르는지만** 적는다(AI가 화면으로 다시 하지 말고 Ornel을 부르게).
  - 표준 핵심 칸(name·description)만 쓴다. 벤더별 확장 칸은 쓰지 않는다(호환 보장이 없다).

설명서가 들어가는 곳(공식 문서 확인, 2026-10-16):
  - Claude Code: ~/.claude/skills/<이름>/SKILL.md  (CLAUDE_CONFIG_DIR이 있으면 그 아래 skills)
  - Codex:       ~/.agents/skills/<이름>/SKILL.md  (현재 문서의 사용자 위치. 예전 문서는 ~/.codex/skills)
  둘 다 사용자 폴더 바로 아래라 스토어판(MSIX)의 AppData 가상화 대상이 아니다 - 진짜 위치에 써진다.
  설명서 속 실행 명령은 스토어판에서도 바뀌지 않는 실행 별칭(app_identity.stable_launch_command)을 쓴다.

안전:
  - 사람이 고른 매크로만, 사람이 누를 때만 쓴다. 설명서 글은 AI 회사 모델에 그대로 들어가므로 쓰기 전에 보여 준다.
  - 입력의 기본값·저장한 보안 키는 적지 않는다(이름·종류·필수 여부만).
  - Ornel이 만든 폴더에만 표식 파일(.ornel-skill.json)을 둔다. 표식이 없는 폴더(사용자·다른 프로그램의 설명서)는
    덮어쓰지도 지우지도 않는다. 지울 때는 휴지통으로 보낸다.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from typing import Any, Callable, Dict, Iterable, List, Optional

SKILL_VERSION = 1
MARKER = ".ornel-skill.json"
DESCRIPTION_LIMIT = 900          # Claude Code는 description+when_to_use를 1,536자에서 자른다 - 넉넉히 짧게
TARGET_LABELS = {"claude_code": "Claude Code", "codex": "Codex"}


class AgentSkillError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- 어디에
def targets(env=os.environ) -> Dict[str, Dict[str, Any]]:
    """설명서를 둘 수 있는 곳. available: 그 AI 앱의 설정 폴더가 이 PC에 있나(없으면 깔리지 않은 것)."""
    home = env.get("USERPROFILE") or env.get("HOME") or os.path.expanduser("~")
    claude_home = env.get("CLAUDE_CONFIG_DIR") or os.path.join(home, ".claude")
    codex_home = env.get("CODEX_HOME") or os.path.join(home, ".codex")
    return {
        "claude_code": {"label": TARGET_LABELS["claude_code"], "dir": os.path.join(claude_home, "skills"),
                        "available": os.path.isdir(claude_home)},
        "codex": {"label": TARGET_LABELS["codex"], "dir": os.path.join(home, ".agents", "skills"),
                  "available": os.path.isdir(codex_home) or os.path.isdir(os.path.join(home, ".agents"))},
    }


# ---------------------------------------------------------------- 이름·글
def skill_name(workflow_id: str, display_name: str = "") -> str:
    """설명서 이름: 영문 소문자·숫자·하이픈만(두 앱 모두의 규칙). 한글 이름이면 매크로 ID의 지문으로."""
    base = os.path.splitext(str(display_name or workflow_id))[0]
    slug = "-".join(re.findall(r"[a-z0-9]+", base.lower()))[:40].strip("-")
    if len(slug) < 3:
        slug = "wf-" + hashlib.sha1(str(workflow_id).encode("utf-8")).hexdigest()[:8]
    return "ornel-" + slug


def _one_line(text: Any, limit: int) -> str:
    out = " ".join(str(text or "").split())
    return out if len(out) <= limit else out[:limit - 1].rstrip() + "…"


def _command(launch) -> str:
    exe, prefix = launch
    parts = [exe, *prefix]
    return " ".join(f'"{p}"' if (" " in p or "\\" in p) else p for p in parts)


def render(entry: Dict[str, Any], launch) -> Dict[str, str]:
    """매크로 카탈로그 한 줄 → {name, text}. launch: (실행 파일, 앞 인자들)."""
    workflow_id = str(entry.get("id") or "")
    title = _one_line(entry.get("name") or os.path.splitext(workflow_id)[0], 80)
    purpose = _one_line(entry.get("description"), 400) or f"'{title}' 작업"
    aliases = [_one_line(a, 60) for a in (entry.get("aliases") or []) if str(a).strip()][:5]
    description = purpose.rstrip(".") + f". RUNNIVE에 저장된 PC 작업 '{title}'이다."
    if aliases:
        description += " 이렇게 부르는 요청이면 이 작업이다: " + ", ".join(f"'{a}'" for a in aliases) + "."
    description += (" 이 일을 해 달라는 요청이면 화면을 직접 조작하지 말고 RUNNIVE로 이 매크로를 실행한다"
                    " - 같은 결과를 AI 비용 없이 빠르게 낸다.")
    description = _one_line(description, DESCRIPTION_LIMIT)

    schema = entry.get("input_schema") or {}
    input_lines, example, secrets = [], {}, []
    for name in sorted(schema):
        rule = schema[name] if isinstance(schema[name], dict) else {"type": str(schema[name])}
        kind = rule.get("type", "string")
        bits = [kind, "필수" if rule.get("required") else "선택"]
        if "default" in rule and kind != "secret":
            bits.append("기본값 있음")
        if rule.get("enum"):
            bits.append("선택할 수 있는 값: " + ", ".join(str(v) for v in rule["enum"][:10]))
        note = _one_line(rule.get("description") or rule.get("note"), 120)
        input_lines.append(f"- `{name}` ({', '.join(bits)})" + (f": {note}" if note else ""))
        if kind == "secret":
            secrets.append(name)              # 저장한 보안 키는 파일·명령줄 예시에 넣지 않는다(디스크·기록에 남는다)
        elif rule.get("required"):
            example[name] = "<값>"
    lines = [
        "---",
        f"name: {skill_name(workflow_id, entry.get('name') or '')}",
        "description: " + json.dumps(description, ensure_ascii=False),
        "---",
        "",
        f"# {title}",
        "",
        "이 일은 사용자가 RUNNIVE(이 PC의 매크로 프로그램)에 저장해 둔 매크로다. 화면을 직접 조작해서 다시 하지 말고"
        " RUNNIVE로 실행한다. 저장된 단계를 그대로 재생하므로 빠르고 AI 비용이 들지 않는다.",
        "",
        "## 실행",
        "",
        f"- RUNNIVE MCP 도구가 연결돼 있으면 `run_workflow`를 `workflow_id=\"{workflow_id}\"`로 부른다.",
        "  - 실행 중 `attention_required`가 오면 `observe_checkpoint`를 한 번 보고 `submit_decision`으로 답한다.",
        "  - 실패하면 `find_failures`부터 본다. 화면 조작으로 대신 종료하지 않는다.",
        "- MCP가 없으면 명령줄로 실행한다(결과는 JSON으로 나온다). 처음 실행할 때(또는 작업·입력값이 변경된 뒤)는"
        " **사용자가 RUNNIVE 화면에서 승인해야** 시작한다 - 명령은 최대 3분 대기한다. 승인을 대신하려 하지 않는다."
        " 실행 중 판단 질문이 나오면 사용자가 RUNNIVE 화면에서 답한다.",
        "",
        "  PowerShell:",
        "",
        "```powershell",
        f"& {_command(launch)} --agent workflow-run \"{workflow_id}\""
        + (" --inputs-file inputs.json" if example else ""),
        "```",
        "",
        "  bash·cmd:",
        "",
        "```",
        f"{_command(launch)} --agent workflow-run \"{workflow_id}\""
        + (" --inputs-file inputs.json" if example else ""),
        "```",
        "",
    ]
    if example:
        # 입력은 JSON 파일로 넘긴다 - 셸마다 명령줄 안 큰따옴표 처리가 달라 JSON 글을 직접 넘기면 깨진다
        lines += ["  `inputs.json`(UTF-8):", "", "```json", json.dumps(example, ensure_ascii=False, indent=1), "```", ""]
    if secrets:
        lines += ["- 비밀 입력(" + ", ".join(f"`{n}`" for n in secrets) + ")은 파일·명령줄·대화에 적지 않는다. "
                  "RUNNIVE MCP의 `run_workflow`로만 넘기거나, 사용자에게 RUNNIVE 화면에서 직접 실행해 달라고 한다.", ""]
    if input_lines:
        lines += ["## 입력", ""] + input_lines + [""]
    if entry.get("safety") == "confirmation_required":
        lines += ["## 주의", "", "- 전송·삭제 같은 되돌릴 수 없는 동작이 있다. 처음 실행하기 전에 사용자에게 확인을 받는다.", ""]
    prerequisites = [_one_line(p, 160) for p in entry.get("prerequisites") or []][:5]
    if prerequisites:
        lines += ["## 먼저 갖춰야 할 것", ""] + [f"- {p}" for p in prerequisites] + [""]
    lines += ["이 설명서는 RUNNIVE가 만들었다. 작업 내용을 변경하려면 RUNNIVE에서 매크로를 수정한다(이 파일을 수정하지 않는다)."]
    return {"name": skill_name(workflow_id, entry.get("name") or ""), "text": "\n".join(lines) + "\n"}


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- 설치·상태·지우기
def _marker(folder: str) -> Optional[Dict[str, Any]]:
    try:
        with open(os.path.join(folder, MARKER), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) and data.get("workflow_id") else None
    except (OSError, ValueError):
        return None


def _write(path: str, text: str):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix="_ornel_skill_", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())        # 전원이 끊겨도 '이름은 새것, 속은 빈 파일'이 남지 않게
        os.replace(temp, path)
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise


class AgentSkillManager:
    def __init__(self, store, launch: Callable[[], tuple], env=os.environ,
                 remove: Optional[Callable[[str], None]] = None):
        self.store = store                 # AgentWorkflowStore
        self.launch = launch               # () → (실행 파일, 앞 인자들)
        self.env = env
        self.remove = remove or _recycle   # 지우기 = 휴지통

    def _entry(self, workflow_id: str) -> Dict[str, Any]:
        entry = self.store.metadata_for(workflow_id)
        if not entry or not os.path.isfile(os.path.join(self.store.saves_dir, entry.get("id", ""))):
            raise AgentSkillError("workflow_not_found", f"매크로를 찾을 수 없습니다: {workflow_id}")
        return entry

    def preview(self, workflow_id: str) -> Dict[str, str]:
        return render(self._entry(workflow_id), self.launch())

    def status(self) -> Dict[str, Any]:
        """설치된 Ornel 설명서: 매크로 ID → {대상: {name, stale, missing}}. 표식이 있는 폴더만 본다."""
        result: Dict[str, Dict[str, Any]] = {}
        for key, target in targets(self.env).items():
            root = target["dir"]
            if not os.path.isdir(root):
                continue
            for name in sorted(os.listdir(root)):
                folder = os.path.join(root, name)
                mark = _marker(folder) if os.path.isdir(folder) else None
                if not mark:
                    continue
                wid = mark["workflow_id"]
                state = {"name": name, "stale": False, "missing": False}
                try:
                    state["stale"] = render(self._entry(wid), self.launch())["text"] != _read(os.path.join(folder, "SKILL.md"))
                except AgentSkillError:
                    state["missing"] = True
                result.setdefault(wid, {})[key] = state
        return {"targets": [{"key": k, **v} for k, v in targets(self.env).items()], "installed": result}

    def install(self, workflow_ids: Iterable[str], target_keys: Iterable[str]) -> Dict[str, Any]:
        known = targets(self.env)
        keys = [k for k in dict.fromkeys(target_keys) if k in known]
        if not keys:
            raise AgentSkillError("no_target", "설명서를 추가할 AI 앱(Claude Code·Codex)을 선택해 주세요.")
        written, skipped = [], []
        for wid in dict.fromkeys(workflow_ids):
            skill = render(self._entry(wid), self.launch())
            for key in keys:
                folder = os.path.join(known[key]["dir"], skill["name"])
                mark = _marker(folder) if os.path.isdir(folder) else None
                if os.path.isdir(folder) and (not mark or mark.get("workflow_id") != wid):
                    # 사용자나 다른 프로그램의 설명서, 또는 이름이 겹친 다른 매크로 - 건드리지 않는다
                    skipped.append({"workflow_id": wid, "target": key, "name": skill["name"], "reason": "name_taken"})
                    continue
                _write(os.path.join(folder, "SKILL.md"), skill["text"])
                _write(os.path.join(folder, MARKER), json.dumps({
                    "workflow_id": wid, "skill_version": SKILL_VERSION, "installed_at": time.time(),
                    "fingerprint": _fingerprint(skill["text"])}, ensure_ascii=False, indent=1) + "\n")
                written.append({"workflow_id": wid, "target": key, "name": skill["name"]})
        return {"written": written, "skipped": skipped}

    def uninstall(self, workflow_ids: Iterable[str], target_keys: Iterable[str]) -> Dict[str, Any]:
        wanted = set(workflow_ids)
        known = targets(self.env)
        removed = []
        for key in dict.fromkeys(target_keys):
            root = (known.get(key) or {}).get("dir")
            if not root or not os.path.isdir(root):
                continue
            for name in os.listdir(root):
                folder = os.path.join(root, name)
                mark = _marker(folder) if os.path.isdir(folder) else None
                if mark and mark["workflow_id"] in wanted:
                    self.remove(folder)
                    removed.append({"workflow_id": mark["workflow_id"], "target": key, "name": name})
        return {"removed": removed}


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return ""


def _recycle(path: str):
    from macro_core import MacroEngine           # 휴지통 보내기는 한 곳(macro_core)에만 둔다
    MacroEngine._send_to_recycle_bin(path)
