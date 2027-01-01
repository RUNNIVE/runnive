# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면 밖의 일 - AI가 돌린 명령과 파일 고치기를 RUNNIVE 단계로(2026-12-15).

trace_conversion이 부른다. 여기 있는 것은 '이 명령·파일 사건을 다시 할 수 있나'의 규칙뿐이다:
  - 읽기만 하는 명령(ls, git status …)은 재생할 필요가 없다. **확실할 때만** 그렇게 본다.
  - 명령은 AI가 쓴 셸 그대로 돌린다. 셸을 모르면 옮기지 않는다.
  - 비밀번호처럼 보이는 글자가 들면 옮기지 않는다(매크로 파일에 그대로 남는다).
  - 지우기·보내기처럼 되돌릴 수 없어 보이면 그 앞에 사람 확인을 넣는다. 알아볼 수 있는 것만 잡는다 -
    스크립트 안에서 무엇을 지우는지는 명령 글만 봐서는 알 수 없다.
  - 사람이 **내용을 보고** 고른 것만 단계가 된다(digest가 본 것과 같아야 한다).
"""

from __future__ import annotations

import ntpath
import re
import subprocess
from typing import Any, Dict, List, Optional

import command_shells
import window_utils

from .replay import digest_of

MAX_COMMAND = 60_000
# 명령줄로 넘기는 셸의 한도(Windows 32,767자, cmd 8,191자)에서 앞에 붙는 글을 뺀 값. bash는 표준 입력으로 넘겨 이 한도가 없다.
_LINE_LIMIT = {"powershell": 32_000, "pwsh": 32_000, "cmd": 8_000}
MAX_CONTENT = 200_000

# ---------------------------------------------------------------- 읽기만 하는 명령
_READS = frozenset("""ls dir cat head tail wc pwd echo printf grep egrep fgrep rg which where type file stat du df date
sort cut tr basename dirname realpath readlink whoami uname true test sleep diff cmp tree nl
get-content get-childitem get-item get-date get-process get-location select-string select-object measure-object
where-object test-path get-command format-table format-list write-output gc gci sls""".split())
_GIT_READS = frozenset("status log diff show blame rev-parse ls-files describe shortlog cat-file ls-tree rev-list".split())
_GH_READS = {("pr", "view"), ("pr", "list"), ("pr", "diff"), ("pr", "checks"), ("pr", "status"), ("issue", "view"),
             ("issue", "list"), ("run", "view"), ("run", "list"), ("repo", "view"), ("release", "view"), ("release", "list")}
# 값을 바꾸거나 다른 명령을 부를 수 있는 글자 - 하나라도 있으면 읽기라고 단정하지 않는다.
_NOT_PLAIN = re.compile(r"[<>`{}\r&()]|\$\(")
_WRITES_OPTION = re.compile(r"(?:^|\s)(?:-o|-O|--output(?:-file)?|--pre|-i|--in-place|-delete|-exec\w*|-fprint\w*|-s|--set|"
                            r"-OutFile|-OutVariable|--ext-diff|--textconv)(?:[\s=]|$)")


def reads_only(command: Any) -> bool:
    """이 명령이 아무것도 바꾸지 않는다고 **확실히** 말할 수 있나. 조금이라도 모르면 False."""
    if not isinstance(command, str) or not command.strip():
        return False
    # 따옴표를 글자로 쓴 것(\\')이나 주석 속 따옴표(# it's)가 있으면 어디까지가 글자인지 틀리기 쉽다 - 그 사이의 rm을 놓친다.
    if re.search(r"\\['\"]|(?:^|\s)#[^\n]*['\"]", command):
        return False
    plain = re.sub(r"\s*\n\s*", ";", command.strip())
    plain = re.sub(r"\s2>\s*(?:&1|/dev/null)", " ", plain).replace("&&", ";").replace("||", ";")
    # 따옴표 안은 명령이 아니다. 앞에서부터 짝을 맞춘다 - "$X's"를 건너뛰면 그 작은따옴표가 다음 명령까지 삼킨다.
    # 큰따옴표 안의 $(…)·`…`는 명령이라 읽기라고 하지 않는다.
    bare = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: "`" if m[0][0] == '"' and re.search(r"\$\(|`", m[0]) else "x", plain)
    if _NOT_PLAIN.search(bare) or "'" in bare or '"' in bare:
        return False
    for part in re.split(r"[;|]", bare):
        words = part.split()
        if not words:
            continue
        head = words[0].lower()
        if head == "cd":
            continue                                                    # 이 명령 안에서만 뜻이 있다
        if _WRITES_OPTION.search(part):
            return False
        if head == "git":
            rest = [w for w in words[1:] if not w.startswith("-")]
            if "-c" in words or "-C" in words or not rest or rest[0] not in _GIT_READS:
                return False
        elif head == "gh":
            if tuple(words[1:3]) not in _GH_READS or "--web" in words or "-w" in words:
                return False
        elif head == "uniq":
            if any(not w.startswith("-") for w in words[1:]):
                return False                    # 파일을 둘 적으면 두 번째에 쓴다
        elif head not in _READS:
            return False
    return True


# ---------------------------------------------------------------- 되돌릴 수 없어 보이는 일
def _joined(text: str) -> str:
    """줄 끝의 이어 쓰기 표시(bash \\, PowerShell `, cmd ^)를 풀어 한 줄로 - 위험한 옵션과 저장한 보안 키는 다음 줄에 있기 쉽다."""
    return re.sub(r"[\\`^][ \t]*\r?\n[ \t]*", " ", text)


_AT = r"(?:^|[\s;&|(`'\"/\\])"
_ARG = r"(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s\"'])+"
# (대소문자를 가리지 않으니 -C 하나가 -c도 뜻한다 - 둘 다 적으면 갈래가 겹쳐 긴 명령에서 멈춘다)
# 하위 명령 앞에 오는 옵션(git -C 폴더 push, gh -R 저장소 pr merge). AI는 폴더를 옮기는 대신 이렇게 쓰는 일이 많다.
_GIT = r"\bgit(?:\.exe)?\s+(?:(?:-C|--git-dir|--work-tree|--namespace)(?: +|=)" + _ARG + r"\s+|-(?!C\s|-git-dir|-work-tree|-namespace)\S+\s+)*"
_REPO = r"(?:(?:-R|--repo)(?: +|=)" + _ARG + r"\s+)?"
_NPM = r"\b(?:npm|pnpm|yarn|cargo|gem|poetry)\s+(?:(?:--prefix|-C|--dir|-w|--workspace|--filter|--cwd)(?: +|=)" + _ARG + r"\s+)*"
_REST = r"[^\n;&|]{0,4000}"     # 같은 명령 안의 나머지(길이를 막아 둔다 - 아주 긴 글에서 느려지지 않게)


def _line(word: str) -> str:
    """그 줄에 word가 나온 뒤의 나머지. 줄마다 첫 word에서만 찾는다((?>…)) - 같은 말이 수천 번 나와도 느려지지 않는다."""
    return r"^(?>[^\n]*?" + word + r")[^\n]*"


_DANGERS = [(re.compile(p, re.I | re.M), why) for p, why in [
    (_AT + r"(?:rm|rmdir|del|erase|rd|shred|unlink|remove-item|clear-content)\b|-delete\b|rimraf\b|rmtree\(|os\.remove\(|unlink\(|"
     r"\bos\.(?:rmdir|removedirs)\(|\bfs\.(?:rm|rmdir)(?:Sync)?\(|" + _AT + r"ri\s|" + _line(r"\brobocopy\b") + r"\s/(?:mir|purge|mov|move)\b", "파일을 삭제합니다"),
    (_GIT + r"(?:push|clean)\b", "저장소에 올리거나 파일을 삭제합니다"),
    (_GIT + r"(?:reset\s" + _REST + r"--hard|checkout\s" + _REST + r"(?<=\s)(?:--(?:\s|$)|-f\b|--force\b|\.)|"
     r"switch\s" + _REST + r"(?<=\s)(?:-f\b|--force\b|--discard-changes\b)|restore\b|branch\s" + _REST + r"(?<=\s)(?:-D\b|--delete\b)|tag\s+(?:-d\b|--delete\b)|"
     r"commit\s" + _REST + r"(?<=\s)--amend\b|stash\s+(?:drop|clear)|rebase\b|filter-)", "저장하지 않은 작업이나 기록을 되돌립니다"),
    (r"\bgh\s+" + _REPO + r"(?:pr|issue|release|repo|gist|workflow|secret|variable|run)\s+" + _REPO + r"(?:create|merge|close|delete|comment|edit|review|reopen|ready|set|run|cancel|rerun|upload|archive|rename)\b|\bgh\s+" + _REPO + r"api\b", "GitHub에 올리거나 변경합니다"),
    (_NPM + r"publish\b|\btwine\s+upload\b|\bdocker\s+push\b", "밖에 공개합니다"),
    (r"\b(?:wrangler|vercel|netlify|firebase|fly|heroku|gcloud|aws|az|kubectl|terraform|supabase)\b", "서버나 배포를 변경할 수 있습니다"),
    (_line(r"\bcurl\b") + r"(?:(?-i:\s-[a-zA-Z]*X)\s*[\"']?(?!GET|HEAD)\w|\s--request[ =]+[\"']?(?!GET|HEAD)\w|(?-i:\s-[a-zA-Z]*[dFT](?=[\s@\"'=]|$))|\s--(?:data|form|json|upload-file))|" + _line(r"\bwget\b") + r"--post|" + _line(r"\b(?:Invoke-(?:RestMethod|WebRequest)|irm|iwr)\b") + r"-(?:Method|Body|InFile|Form)|"
     r"\b(?:requests|httpx|axios|session)\.(?:post|put|delete|patch)\(|\bmethod[\"']?\s*[:=]\s*[\"'](?:post|put|delete|patch)[\"']", "외부로 전송합니다"),
    (r"\bsend-mailmessage\b|\b(?:sendmail|mailx|scp|sftp|rsync|ssh|rclone)\b", "외부로 전송하거나 다른 PC를 다룹니다"),
    (_AT + r"(?:taskkill|stop-process|kill|pkill|shutdown|restart-computer|stop-computer|logoff)\b", "프로그램이나 PC를 끕니다"),
    (r"\breg\s+(?:delete|add|import)\b|\bset-itemproperty\b|\bschtasks\b|\bsc\s+(?:delete|config|stop)\b|\bnetsh\b|\bdiskpart\b|\bbcdedit\b|" + _AT + r"(?:format|mkfs\S*|dd)\s", "Windows 설정이나 디스크를 변경합니다"),
    (r"\b(?:drop|truncate)\s+(?:table|database|schema)\b|\bdelete\s+from\b", "데이터베이스를 삭제합니다"),
    (r"\b(?:uninstall|purge)\b", "프로그램을 삭제합니다"),
]]


def danger(event: Dict[str, Any]) -> Optional[str]:
    """되돌릴 수 없어 보이면 그 이유. 넉넉하게 잡는다 - 틀리면 한 번 더 묻는 것뿐이다."""
    if any(f.get("op") == "delete" for f in event.get("files") or []):
        return "파일을 삭제합니다"
    command = event.get("command")
    if not isinstance(command, str):
        return None
    command = _joined(command)
    return next((why for pattern, why in _DANGERS if pattern.search(command)), None)


# ---------------------------------------------------------------- 저장한 보안 키
_SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bsk-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_\w{20,}|\bAKIA[0-9A-Z]{16}\b|"
    r"\bxox[abprs]-[\w-]{10,}|\bAIza[\w-]{30,}|\beyJ[\w-]{10,}\.[\w-]{10,}\.|\bBearer\s+[\w.~+/-]{20,}|://[^\s/:@]+:[^\s/@]{3,}@|"
    # 이름 = "값". 앞에 말이 붙은 이름(OPENAI_API_KEY, client_secret, accessToken)과 셸 안 JSON(\\"password\\":\\"…\\")도 본다.
    r"(?i:(?:(?<![A-Za-z])|(?<=access)|(?<=refresh)|(?<=auth)|(?<=client))(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|secret[_-]?key|비밀번호|암호)"
    r"\\*['\"]?\s*[:=]\s*\\*['\"][^'\"\s$\\]{6,}\\*['\"])|"
    # 따옴표 없이 넣는 환경 변수(DB_PASSWORD=… , .env 파일). $이름·%이름%처럼 다른 곳에서 가져오는 값은 비밀이 아니다.
    r"(?:PASSWORD|PASSWD|_PASS|SECRET|SECRET_KEY|TOKEN|API_?KEY|ACCESS_KEY|PRIVATE_KEY)=(?![$%{<]|process\.|os\.)[^\s'\"$;&|]{6,}|"
    r"(?i:\s--?(?:password|token|api-?key|secret)[ =]+\\*['\"]?(?![$%{<])[^\s'\"\\-][^\s'\"\\]{5,})|"
    r"(?i:authorization\\*['\"]?\s*[:=]\s*\\*['\"]?(?:basic|bearer|token)\s+(?![$%{<])[\w.~+/=-]{8,})|"
    r"(?i:\b(?:x-(?:api|auth)-?(?:key|token)|private-token)\s*:\s*(?![$%{<])[\w.~+/=-]{8,})|"
    # 명령이 비밀번호를 받는 자리
    + _line(r"\bcurl\b") + r"\s(?:-[a-zA-Z]*u|--user)[ =]*['\"]?[^\s'\":$%]+:(?![$%{<])[^\s'\"]{3,}|\bsshpass\s+-p\s*(?!['\"]?[$%])\S{3,}|"
    + _line(r"\b(?:mysql|mysqldump|mariadb)\b") + r"\s-p(?!['\"]?[$%])[^\s]{3,}|" + _line(r"\bdocker\s+login\b") + r"\s-p\s*(?!['\"]?[$%])\S{3,}|"
    r"(?i:\bnet\s+user\s+\S+\s+(?![/*$%])\S{3,}|\bConvertTo-SecureString\s+(?:-String\s+)?['\"][^'\"$]+['\"])", re.M)


def has_secret(text: Any) -> bool:
    return isinstance(text, str) and bool(_SECRETS.search(_joined(text)))


# ---------------------------------------------------------------- 옮길 수 있나
def _absolute(path: Any, cwd: Any) -> Optional[str]:
    """전체 경로. Git Bash 모양(/c/…)은 Windows 모양으로, 상대 경로는 그 명령이 돈 폴더 기준으로."""
    if not isinstance(path, str) or not path.strip():
        return None
    text = path.strip()
    match = re.match(r"^/([A-Za-z])/(.*)$", text)
    if match:
        text = f"{match.group(1).upper()}:/{match.group(2)}"
    if not ntpath.splitdrive(text)[0]:
        if not isinstance(cwd, str) or not ntpath.splitdrive(cwd)[0] or text.startswith(("/", "\\", "~")):
            return None
        text = ntpath.join(cwd, text)
    return ntpath.normpath(text)


def replayable(event: Dict[str, Any]) -> bool:
    """명령이나 파일 내용이 기록에 있는 사건인가(옮길 수 있는지는 problem이 본다)."""
    return bool(event.get("command") and event.get("shell")) or bool(event.get("files"))


def problem(event: Dict[str, Any]) -> Optional[str]:
    """옮길 수 없는 이유. 옮길 수 있으면 None."""
    if event.get("command"):
        if event.get("shell") not in command_shells.NAMES:
            return "어떤 셸로 실행한 명령인지 기록에서 알 수 없습니다. 셸마다 문법이 달라 추정해서 실행하지 않습니다."
        text = event["command"]
        if command_shells.multiline_cmd(event["shell"], text):
            return "여러 줄로 된 CMD 명령은 첫 줄만 실행됩니다. 변환하지 않습니다."
        if event["shell"] in command_shells.POWERSHELL_FAMILY:
            text = subprocess.list2cmdline([text])          # 따옴표가 \\"로 늘어난 뒤의 길이가 한도에 걸린다
        if len(text) > _LINE_LIMIT.get(event["shell"], MAX_COMMAND):
            return "명령이 너무 깁니다."
        if has_secret(event["command"]):
            return "비밀번호나 키처럼 보이는 텍스트가 명령에 있습니다. 매크로 파일에 남지 않게 변환하지 않습니다."
        return None
    total = 0
    for item in event.get("files") or []:
        if not _absolute(item.get("path"), event.get("cwd")) or \
                (item.get("op") == "move" and not _absolute(item.get("dest"), event.get("cwd"))):
            return "파일의 전체 경로를 기록에서 알 수 없습니다."
        texts = [item.get("content") or ""] + [t for e in item.get("edits") or [] for t in (e.get("old") or "", e.get("new") or "")]
        total += sum(map(len, texts))
        if any(has_secret(t) for t in texts):
            return "비밀번호나 키처럼 보이는 텍스트가 파일 내용에 있습니다. 매크로 파일에 남지 않게 변환하지 않습니다."
        if item.get("op") == "edit" and (not item.get("edits") or any(not e.get("old") for e in item["edits"])):
            return "무엇을 무엇으로 변경했는지 기록에 다 있지 않습니다."
        if item.get("op") not in ("write", "edit", "delete", "move"):
            return "알 수 없는 파일 작업입니다."
        if item["op"] == "move" and window_utils.names_a_folder(item["path"], item["dest"]):
            return "새 파일 이름에 확장자가 없어 파일·폴더 작업이 폴더 이름으로 처리합니다. 변환하지 않습니다."
    if total > MAX_CONTENT:
        return "파일 내용이 너무 길어 매크로에 저장하지 않습니다."
    return None


def digest(event: Dict[str, Any]) -> str:
    """사람이 본 내용의 지문. 명령 하나면 예전(4.3)과 같은 값이다."""
    if event.get("command"):
        return digest_of(event["command"])
    return digest_of({"files": event.get("files"), "cwd": event.get("cwd")})


def _literal(text: str) -> str:
    """RUNNIVE가 `${이름}`을 변수로 읽지 않게: `${` → `${}{` (`${}`는 $ 글자다)."""
    return text.replace("${", "${}{")


# 제한 시간이 기록에 없을 때(Codex·Antigravity). 비워 두면 엔진 기본 30초에 끊긴다 - 실측(2026-12-22): Codex가 끝까지 마친
# 명령 2만여 개 중 1,954개가 30초를 넘었다. 120초는 Claude Code의 기본값, 걸린 시간의 3배와 2시간 상한은 추측으로 정한 값이다.
_LIMIT_DEFAULT, _LIMIT_TIMES, _LIMIT_LONGEST = 120.0, 3, 7200.0


def _limit(event: Dict[str, Any]) -> float:
    """이 명령을 몇 초까지 기다릴까: 기록에 적힌 제한 시간, 그리고 AI가 했을 때 실제로 걸린 시간보다 넉넉하게."""
    known = float(event.get("timeout_s") or _LIMIT_DEFAULT)
    if event.get("status") == "error" and event.get("timeout_s"):
        return known                        # 그 제한에 걸려 실패했을 수 있다 - 늘리지 않는다
    return max(known, min(float(event.get("dur_ms") or 0) / 1000.0 * _LIMIT_TIMES, _LIMIT_LONGEST))


def steps(event: Dict[str, Any]) -> List[Dict[str, Any]]:
    """간단 단계들. problem()이 None일 때만 부른다."""
    # AI가 돌렸을 때도 실패한 명령은 다시 돌려도 실패가 정상이다 - 거기서 매크로를 멈추지 않는다.
    on_error = "continue" if event.get("status") == "error" else "stop"
    out: List[Dict[str, Any]] = []
    why = danger(event)
    if why:
        shown = event.get("command") or ", ".join(str(f.get("path")) for f in event["files"])
        shown = " ".join(shown.split())
        out.append({"do": "agent_decision", "ask": ["human"], "choices": ["예", "아니오"], "on_timeout": "stop",
                    "name": "되돌릴 수 없는 일 확인",
                    "prompt": _literal(f"{why}. 이대로 할까요? {shown[:160]}{'…' if len(shown) > 160 else ''}")})
    if event.get("command"):
        spec = {"do": "shell", "command": _literal(event["command"]), "shell": event["shell"], "on_error": on_error}
        if event.get("cwd"):
            spec["working_dir"] = _literal(str(event["cwd"]))
        if event.get("background"):
            spec["wait"] = False
        else:
            spec["timeout_seconds"] = _limit(event)
        return out + [spec]
    for item in event["files"]:
        path = _literal(_absolute(item["path"], event.get("cwd")))
        base = {"do": "file", "path": path, "on_error": on_error}
        if item["op"] == "write":
            out.append({**base, "op": "write", "content": _literal(item.get("content") or ""), "encoding": "utf-8",
                        "overwrite": True})
        elif item["op"] == "edit":
            for edit in item["edits"]:
                out.append({**base, "op": "replace", "find": _literal(edit["old"]), "content": _literal(edit.get("new") or ""),
                            "replace_all": bool(edit.get("all"))})
        elif item["op"] == "delete":
            out.append({**base, "op": "delete"})
        else:
            out.append({**base, "op": "move", "dest": _literal(_absolute(item["dest"], event.get("cwd")))})
    return out


# ---------------------------------------------------------------- 검토 화면(단계 하나 = 이어진 사건 여럿)
def events_of(step: Dict[str, Any]) -> List[Dict[str, Any]]:
    """이 단계에서 사람이 보고 고를 수 있는 사건들."""
    return [e for e in step.get("events") or [] if e["cls"] == "context" and replayable(e) and e.get("status") != "denied"
            and not e.get("readonly") and not (e.get("files") and e.get("status") == "error")
            and not (e.get("command") and reads_only(e["command"])) and problem(e) is None]


def step_digest(events: List[Dict[str, Any]]) -> str:
    return digest(events[0]) if len(events) == 1 else digest_of([digest(e) for e in events])


def _marked(sign: str, text: str) -> str:
    return "\n".join(f"{sign} {line}" for line in text.removesuffix("\n").split("\n"))


def shown(events: List[Dict[str, Any]]) -> str:
    """사람에게 보일 글 - 실제로 할 일을 하나도 빼지 않고 적는다."""
    parts = []
    for e in events:
        why = danger(e)
        head = "⚠️ " + why + " - 실행할 때 먼저 확인합니다\n" if why else ""
        if e.get("status") in (None, "unknown", "interrupted"):
            head += "❔ AI가 했을 때 끝까지 됐는지 기록에 없습니다\n"
        elif e.get("status") == "error":
            head += "❔ AI가 했을 때도 실패했습니다 - 다시 실패해도 다음으로 넘어갑니다\n"
        if e.get("command"):
            tail = " · 끝나기를 기다리지 않음" if e.get("background") else ""
            if e.get("shell_guessed"):
                tail += " · 기록에 셸이 없어 PowerShell로 추정"
            where = f"\n({command_shells.LABELS[e['shell']]}{' · ' + str(e['cwd']) if e.get('cwd') else ''}{tail})"
            parts.append(head + e["command"] + where)
            continue
        for f in e["files"]:
            path = _absolute(f["path"], e.get("cwd"))
            if f["op"] == "write":
                parts.append(f"{head}파일 쓰기(있으면 덮어씀): {path}\n{f.get('content') or ''}")
            elif f["op"] == "edit":
                parts += [f"{head}파일 속 텍스트 변경{'(모두)' if x.get('all') else ''}: {path}\n{_marked('-', x['old'])}\n{_marked('+', x.get('new') or '')}"
                          for x in f["edits"]]
            elif f["op"] == "delete":
                parts.append(f"{head}파일 삭제(휴지통): {path}")
            else:
                parts.append(f"{head}파일 이동: {path} → {_absolute(f['dest'], e.get('cwd'))}")
    if len(parts) == 1:
        return parts[0]
    return "\n\n".join(f"[{i}/{len(parts)}] {p}" for i, p in enumerate(parts, 1))
