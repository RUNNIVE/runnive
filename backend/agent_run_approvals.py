# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""연결된 AI가 처음 돌리는 매크로는 사람이 한 번 보고 허락해야 한다.

녹화는 이미 사람 승인을 거친다(agent_authoring). 그런데 **실행**에는 그 문이 없었다.
`author` + `run` 권한을 가진 연결은 매크로를 스스로 만들어 그 자리에서 돌릴 수 있었고,
그건 사실상 사람 확인 없이 마우스와 키보드를 넘겨주는 것과 같다. 매크로 하나가
결제 확인 버튼을 누르는 내용이어도 화면에는 아무것도 묻지 않고 지나간다.

여기서 막는 규칙은 하나다.

    (매크로, 지문) 조합을 사람이 허락한 적이 있어야 연결된 AI가 그것을 실행할 수 있다.

지문이 열쇠인 이유: 내용이 한 글자라도 바뀌면 지문이 바뀌므로 허락이 저절로 풀린다.
"이름은 그대로 두고 내용만 바꿔치기"가 통하지 않는다. 매크로 수정에 최신 지문을
요구하는 기존 규칙과 같은 장치다.

허락은 파일에 남긴다. 앱을 켤 때마다 다시 물으면 사용자는 내용을 안 보고 누르는 데
익숙해진다 - 그게 승인 절차가 망가지는 가장 흔한 방식이다.

**실행할 때마다 확인하는 매크로(명령·영구 삭제·안전 표시)의 허락은 입력값에도 묶는다.**
사람은 승인 창에서 AI가 실제로 넣을 값으로 채운 명령을 보고 허락한다. 그 허락은 같은 값의
실행 한 번에만 통한다 - 예전에는 `${메모}` 자리만 보여 주고 허락받은 뒤 AI가 그 자리에
지우기 명령을 넣어도 통했다.
"""

import copy
import hashlib
import json
import os
import re
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from .launch_safety import launch_script_reason


class RunApprovalError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# 지문은 여기서 새로 만들지 않는다 - AgentRuntime._workflow_fingerprint가 이미
# 실행 지표에 쓰는 값이 있고, 같은 것을 두 벌로 계산하면 언젠가 서로 어긋난다.
# 이 저장소는 계산된 지문을 받기만 한다.


_SECRET_REF = re.compile(r"\$\{\s*비밀:([^{}]+?)\s*\}")
_BROWSER_OP_LABELS = {"goto": "이동", "click": "클릭", "fill": "입력", "read": "읽기",
                      "exists": "있나 확인", "wait_for": "나타날 때까지 대기", "eval": "스크립트 실행",
                      "wait_download": "파일 받기 대기"}


def inputs_digest(values: Optional[Dict[str, Any]]) -> str:
    """실행 입력값의 지문(비밀 입력 값도 포함 - 값 자체는 남기지 않는다). 허락을 같은 값에 묶는 데 쓴다."""
    blob = json.dumps(dict(values or {}), sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()[:24]


# ── 어떤 매크로를 얼마나 자주 묻나 (보안 점검 H1, 2026-11-05) ──────────────────────────────
# 예전엔 셸을 cmd·powershell·pwsh **이름 셋**으로만 알아봤고, 그 밖의 매크로는 한 번 허락하면 **입력값이
# 달라져도** 다시 묻지 않았다. 그래서 `${프로그램}`·`${경로}`를 받는 매크로를 무해한 값으로 한 번 허락받은 뒤
# 다른 값으로 아무 프로그램을 열거나 아무 곳(시작프로그램 폴더 포함)에 파일을 쓸 수 있었다.
_PLACEHOLDER = re.compile(r"\$\{[^{}]+\}")      # 길이 한도를 두지 않는다 - AI 입력을 넣는 쪽(_INPUT_REF_RE)에도 없다
# 읽기만 하는 📁 파일 작업. 나머지(쓰기·이어 쓰기·표에 한 줄·복사·이동·삭제·폴더 만들기)는 PC를 바꾼다.
_READ_ONLY_FILE_OPS = frozenset({"exists", "read", "list", "size"})
_INPUT_BOUND_FIELDS = {
    "launch": (("path", "프로그램 경로"), ("args", "실행 인자")),
    "file_op": (("path", "파일 경로"), ("dest", "목적지"), ("content", "저장할 내용"), ("find", "찾을 텍스트")),
    "notify": (("message", "외부로 전송하는 알림 내용"),),
}


def is_shell_action(action: Any) -> bool:
    """실행할 때마다 사람이 확인해야 하는 '셸' 액션인가: 🖥 명령 실행, 그리고 명령 창·스크립트를 여는 ▶️ 프로그램 실행.

    목록은 backend/launch_safety 한 곳에 있다(SCRIPT_HOSTS·SCRIPT_EXTENSIONS) -
    wscript·mshta·rundll32·.bat·.ps1·.lnk·확장자 없는 cmd까지. 두 벌로 두면 언젠가 한쪽만 늘어난다."""
    if not isinstance(action, dict):
        return False
    atype = str(action.get("type") or "")
    if atype == "run_command":
        return True
    if atype != "launch":
        return False
    # 인자까지 본다 - `explorer.exe run.bat`, `wt.exe powershell …`도 셸이다(2026-11-29 보안 점검 2번).
    return bool(launch_script_reason(action))


def input_bound_steps(actions: Dict[str, Any]) -> List[str]:
    """위험한 자리에 `${…}`가 들어가는 단계들("이름: 자리"). 하나라도 있으면 그 매크로의 허락은 **이번 값에 묶는다** -
    같은 값이면 다시 묻지 않고, 값이 바뀌면 다시 묻는다.

    위험한 자리: ▶️ 프로그램 경로·인자, 📁 PC를 바꾸는 파일 작업의 경로·목적지·내용, 🌐 웹 이동 주소·웹 스크립트,
    🔔 밖으로 보내는 알림 내용, 강제로 끌 프로그램 이름. 🖥 명령 실행·영구 삭제는 이미 실행마다 값에 묶여 있다."""
    found = []
    for name, act in sorted((actions or {}).items()):
        if not isinstance(act, dict):
            continue
        atype = str(act.get("type") or "")
        op = str(act.get("op") or "")
        fields = _INPUT_BOUND_FIELDS.get(atype, ())
        if atype == "file_op" and op in _READ_ONLY_FILE_OPS:
            fields = ()
        elif atype == "notify" and not act.get("remote", True):
            fields = ()
        elif atype == "browser":
            op = op or "click"
            fields = (("script", "웹 스크립트"),) if op == "eval" else (("url", "웹 주소"),) if op == "goto" else ()
        elif atype == "process_ctl":
            fields = (("process_name", "강제로 끌 프로그램"),) if op == "kill" else ()
        hits = [label for key, label in fields if _PLACEHOLDER.search(str(act.get(key) or ""))]
        if hits:
            found.append(f"{name}: {', '.join(hits)}")
    return found


def fill_inputs_for_display(data: Dict[str, Any], shown: Dict[str, str]) -> Dict[str, Any]:
    """승인 창에 보일 사본: `${입력}`을 이번 실행에 들어갈 값(비밀은 가림표)으로 채운다. **보여 주기 전용** -
    실행에 쓰는 사본은 AgentRuntime이 따로 만든다. `${비밀:…}`과 입력이 아닌 이름은 그대로 둔다."""
    pattern = re.compile(r"\$\{([^{}]+)\}")

    def fill(match):
        name = match.group(1).strip()
        return shown[name] if name in shown and not name.startswith("비밀:") else match.group(0)

    def visit(value):
        if isinstance(value, dict):
            return {key: visit(item) for key, item in value.items()}
        if isinstance(value, list):
            return [visit(item) for item in value]
        return pattern.sub(fill, value) if isinstance(value, str) else value
    return visit(copy.deepcopy(data))


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def summarize_macro(data: Dict[str, Any]) -> Dict[str, Any]:
    """사람이 "이게 뭘 하는 매크로인지" 판단할 최소한의 정보.

    이름만 보여주면 승인 창이 형식적인 절차가 된다. 실제로 어떤 종류의 입력을 내는지
    (클릭인지 키보드인지 프로그램 실행인지)까지 보여야 판단이 가능하다.

    **위험한 단계는 개수도 글자도 자르지 않는다.** 앞의 몇 개만 보내면 그 뒤에 둔 단계를 모르는 채 허락하고,
    저장 승인 창의 '새로 생기는 위험 단계'(new_risks)도 이 목록끼리 비교하므로 잘린 단계는 거기서도 사라진다."""
    actions = data.get("actions") or {}
    cycles = data.get("cycles") or []
    종류 = {}
    실행경로 = []
    명령들 = []
    파일작업 = []
    웹동작 = []
    스크립트 = []
    알림 = []
    강제종료 = []
    자격증명 = []
    키보드 = False
    # 되돌릴 수 없거나 남의 파일을 건드리는 작업. 나머지(exists·read·목록)는 읽기만 한다.
    위험한_파일작업 = {"delete": "삭제", "move": "이동", "write": "덮어쓰기", "append": "이어쓰기",
                  "append_row": "표에 한 줄 추가", "replace": "내용 변경"}
    for act in actions.values():
        if not isinstance(act, dict):
            continue
        atype = str(act.get("type") or "")
        종류[atype] = 종류.get(atype, 0) + 1
        # 🔐 자격증명을 쓰는 매크로는 그 이름을 보여 준다. 값은 보이지 않지만, 어느 비밀이 어디로
        # 들어가는지 모른 채 허락하면 AI가 그 비밀을 화면에 치게 한 뒤 읽는 매크로도 통과한다.
        for text in _strings(act):
            for name in _SECRET_REF.findall(text):
                if name.strip() and name.strip() not in 자격증명:
                    자격증명.append(name.strip())
        if atype == "browser":
            # 웹은 글을 올리고 결제를 누를 수 있다. "browser 3개"가 아니라 무엇을 누르고 어디에 넣는지.
            op = str(act.get("op") or "click")
            if op == "eval":
                script = " ".join(str(act.get("script") or "").split())
                스크립트.append(script or "(빈 스크립트)")
            else:
                where = act.get("url") if op == "goto" else (act.get("target_value") or act.get("selector"))
                line = f"{_BROWSER_OP_LABELS.get(op, op)}: {str(where or '').strip() or '(대상 없음)'}"
                if op == "fill" and act.get("value"):
                    line += f" ← {act['value']}"
                웹동작.append(line)
        if atype == "notify" and act.get("remote", True):
            # 원격 알림은 이 PC 밖(디스코드·텔레그램)으로 나간다. 화면 사진을 붙이면 화면 전체가 나간다.
            message = " ".join(str(act.get("message") or "").split())
            알림.append((message or "(내용 없음)")
                        + (" · 스크린샷 포함" if act.get("screenshot") else ""))
        if atype == "process_ctl" and str(act.get("op") or "") == "kill":
            # 강제 종료는 저장하지 않은 내용을 날린다.
            강제종료.append(str(act.get("process_name") or "(이름 없음)"))
        # ⌨️ 키보드 입력은 액션 종류만 봐서는 안 보인다. 녹화로 만든 매크로는 종류가
        # record/multi이고 키는 그 안의 buttons 목록에 들어 있다 - AI가 녹화로 매크로를
        # 만드는 것이 기본 경로이므로, 종류만 보면 **거의 모든 키보드 매크로를 놓친다**.
        if atype.startswith("key") or atype == "paste":
            키보드 = True
        elif any(str(b).startswith("key") for b in (act.get("buttons") or [])):
            키보드 = True
        if atype == "file_op":
            op = str(act.get("op") or "")
            이름 = 위험한_파일작업.get(op)
            if 이름:
                # 🗑 영구 삭제는 휴지통과 전혀 다른 일이다 - 되돌릴 방법이 없다.
                if op == "delete" and act.get("permanent"):
                    이름 = "영구 삭제"
                대상 = str(act.get("path") or "").strip() or "(경로 없음)"
                if act.get("dest"):
                    대상 += f" → {act['dest']}"
                파일작업.append(f"{이름}: {대상}")
        if atype == "launch" and act.get("path"):
            # 인자까지 보인다 - 같은 프로그램이라도 인자에 따라 전혀 다른 일을 한다.
            실행경로.append(f"{act['path']} {act.get('args') or ''}".strip())
        if atype == "run_command" and act.get("command"):
            # 승인 창에서 **명령문 자체**를 보여준다. "명령 실행 1개"라고만 하면
            # 사람은 무엇에 허락하는지 모르는 채 누르게 된다 - 그게 승인 창을
            # 형식적인 절차로 만드는 가장 빠른 길이다.
            명령들.append(str(act["command"]))
        if atype == "ai_task" and act.get("prompt"):
            # 🤖 AI에게 일 시키기 - 글을 보내기 직전에 엔진이 실행마다 따로 묻는다(_run_ai_task). 허락 창에도 보인다.
            prompt = " ".join(str(act["prompt"]).split())
            명령들.append("🤖 AI에게: " + prompt)
    return {
        "cycles": [str(c.get("name") or f"사이클 {i + 1}") for i, c in enumerate(cycles)][:12],
        "cycle_count": len(cycles),
        "action_count": len(actions),
        "action_types": 종류,
        "condition_count": len(data.get("conditions") or []),
        # ▶️ 프로그램 실행은 클릭보다 결과가 크다 - 있으면 반드시 눈에 띄어야 한다.
        "launch_paths": 실행경로,
        # 🖥 명령 실행은 그중에서도 가장 크다. 파일을 지우고 메일을 보낼 수 있다.
        "commands": 명령들,
        # 📁 지우기·옮기기·덮어쓰기는 되돌릴 수 없다. "file_op 1개"라고만 보여주면
        # 무엇을 지우는 매크로인지 모르는 채 허락하게 된다 - 명령문을 그대로 보여주는
        # 것과 같은 이유다.
        "file_ops": 파일작업,
        "browser_steps": 웹동작,
        "scripts": 스크립트,
        "notifications": 알림,
        "kills": 강제종료,
        "credentials": 자격증명,
        "has_keyboard": 키보드,
    }


class AgentRunApprovalStore:
    """허락 기록(파일) + 지금 사람의 답을 기다리는 요청(메모리)."""

    # 답 없이 방치된 요청을 정리하는 기준. 사람이 자리를 비운 사이 쌓이기만 하면
    # 나중에 돌아와서 무엇에 답하는지도 모르는 채 누르게 된다.
    REQUEST_TTL_SECONDS = 600.0
    MAX_PENDING = 8
    # 일회용 허락도 같은 시계를 쓴다. "실행할 때마다 사람이 확인한다"는 규칙인데
    # 허락만 영원히 살아 있으면, 사흘 전에 누른 확인으로 지금 셸이 도는 일이 생긴다.
    ONE_TIME_TTL_SECONDS = 600.0

    def __init__(self, path: str):
        # 파일은 **첫 허락이 나올 때** 만든다. AI를 안 쓰는 사용자의 폴더에
        # 빈 파일이 생기지 않게 하려는 것이다(agent_metrics와 같은 이유).
        self.path = os.path.abspath(path)
        self._lock = threading.RLock()
        self._pending: "Dict[str, Dict[str, Any]]" = {}
        # 열쇠 -> 아직 안 쓴 허락들의 발급 시각 목록. 개수만 세면 언제 받은 것인지
        # 알 수 없어 시간 제한을 걸 수 없다.
        self._one_time_approvals: "Dict[str, List[float]]" = {}
        # 쓴 일회용 허락의 발급 시각 - 시작 못 해서 돌려줄 때 처음 시각으로 되돌린다.
        self._used_one_time: "Dict[str, float]" = {}
        self._cache: Optional[Dict[str, Dict[str, Any]]] = None

    # ---- 파일에 남는 허락 ----

    def _load_unlocked(self) -> Dict[str, Dict[str, Any]]:
        if self._cache is not None:
            return self._cache
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            self._cache = {}
            return self._cache
        except (OSError, ValueError) as exc:
            # 읽을 수 없으면 "허락한 적 없음"으로 본다. 이 파일이 깨졌다고 해서
            # 허락을 넓히는 쪽으로 실수하면 안 된다.
            raise RunApprovalError(
                "approval_store_read_failed",
                f"실행 승인 기록을 읽을 수 없습니다: {exc}") from exc
        entries = payload.get("approvals") if isinstance(payload, dict) else None
        self._cache = entries if isinstance(entries, dict) else {}
        return self._cache

    def _save_unlocked(self, entries: Dict[str, Dict[str, Any]]):
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump({"version": 1, "approvals": entries}, handle,
                          ensure_ascii=False, indent=2)
                # 디스크에 밀어 넣은 뒤 바꿔치기한다. 반쪽만 남으면 이 파일을 읽을 수
                # 없게 되고, 그러면 허락해 둔 매크로를 AI가 하나도 못 돌린다
                # (자격증명·AI 연결 저장소와 같은 규칙).
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            raise
        self._cache = entries

    @staticmethod
    def _key(macro_id: str, fingerprint: str, inputs_digest: Optional[str] = None) -> str:
        # 두 값을 이어 붙이지 않고 JSON 배열로 만든다. 매크로 이름에 어떤 글자가 들어와도
        # 구분자와 겹칠 수 없다 - "a b"+"c"와 "a"+"b c"가 같은 열쇠가 되는 사고를 막는다.
        # 입력값 지문이 있으면(실행마다 확인하는 매크로) 그것까지 열쇠에 넣는다.
        parts = [macro_id, fingerprint] + ([inputs_digest] if inputs_digest else [])
        return json.dumps(parts, ensure_ascii=False)

    def is_approved(self, macro_id: str, fingerprint: str, inputs_digest: Optional[str] = None) -> bool:
        """inputs_digest: 명령줄 실행의 '실행마다 확인' 매크로 - 같은 값으로 허락한 적이 있는가."""
        if not macro_id or not fingerprint:
            return False
        with self._lock:
            return self._key(macro_id, fingerprint, inputs_digest) in self._load_unlocked()

    def _expire_one_time_unlocked(self):
        """시간이 지난 일회용 허락을 버린다."""
        cutoff = time.time() - self.ONE_TIME_TTL_SECONDS
        for key in list(self._one_time_approvals):
            살아있는것 = [t for t in self._one_time_approvals[key] if t > cutoff]
            if 살아있는것:
                self._one_time_approvals[key] = 살아있는것
            else:
                self._one_time_approvals.pop(key, None)
        for key in [k for k, t in self._used_one_time.items() if t <= cutoff]:
            self._used_one_time.pop(key, None)

    def give_back_one_time_approval(self, macro_id: str, fingerprint: str,
                                    inputs_digest: Optional[str] = None) -> None:
        """실행이 시작도 못 했다 - 방금 쓴 허락을 돌려준다. 사람이 같은 내용을 또 눌러야 하면 안 보고 누르게 된다(6차 디버깅 D7).
        허락한 시각은 그대로 둔다 - 지금 시각으로 다시 넣으면 AI가 계속 재시도하는 동안 10분 제한이 끝나지 않는다."""
        key = self._key(macro_id, fingerprint, inputs_digest)
        with self._lock:
            self._expire_one_time_unlocked()
            issued = self._used_one_time.pop(key, None)
            if issued is not None:
                self._one_time_approvals.setdefault(key, []).insert(0, issued)

    def consume_one_time_approval(self, macro_id: str, fingerprint: str,
                                  inputs_digest: Optional[str] = None) -> bool:
        """Consume one approval granted for a confirmation-required execution.
        inputs_digest: 사람이 본 입력값의 지문 - 다른 값의 실행에는 이 허락이 통하지 않는다."""
        if not macro_id or not fingerprint:
            return False
        key = self._key(macro_id, fingerprint, inputs_digest)
        with self._lock:
            self._expire_one_time_unlocked()
            발급시각들 = self._one_time_approvals.get(key)
            if not 발급시각들:
                return False
            self._used_one_time[key] = 발급시각들.pop(0)          # 먼저 받은 것부터 쓴다
            if not 발급시각들:
                self._one_time_approvals.pop(key, None)
            return True

    def approvals(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(v) for v in self._load_unlocked().values()]

    def revoke(self, macro_id: str, fingerprint: Optional[str] = None) -> int:
        """허락을 거둔다. 지문을 안 주면 그 매크로의 모든 허락을 거둔다."""
        with self._lock:
            entries = dict(self._load_unlocked())
            지울것 = [k for k, v in entries.items()
                      if v.get("macro") == macro_id
                      and (fingerprint is None or v.get("fingerprint") == fingerprint)]
            for k in 지울것:
                entries.pop(k, None)
            if 지울것:
                self._save_unlocked(entries)
            # **아직 안 쓴 일회용 허락도 같이 거둔다.** 이것은 화면의 허락 목록에
            # 안 나오므로 사용자가 따로 지울 방법이 없다. 여기서 안 지우면 "이 매크로
            # 허락을 철회했다"고 믿는 상태에서 셸 명령이 한 번 더 통과한다(실측).
            for k in list(self._one_time_approvals):
                try:
                    담긴매크로, 담긴지문 = json.loads(k)[:2]
                except (ValueError, TypeError):
                    continue
                if 담긴매크로 == macro_id and (fingerprint is None or 담긴지문 == fingerprint):
                    self._one_time_approvals.pop(k, None)
            return len(지울것)

    # ---- 사람의 답을 기다리는 요청 ----

    def _trim_unlocked(self):
        """시간이 지난 요청만 버린다. **줄이 꽉 찼다고 버리지는 않는다** - 그건
        request()가 새 요청을 안 받는 것으로 막는다(아래 주석 참고)."""
        now = time.time()
        상한지난것 = [rid for rid, r in self._pending.items()
                      if now - r["created_at"] > self.REQUEST_TTL_SECONDS]
        for rid in 상한지난것:
            self._pending.pop(rid, None)

    def request(self, macro_id: str, fingerprint: str, *, connection: str,
                summary: Dict[str, Any], confirmation_required: bool = False,
                inputs_digest: Optional[str] = None, remember: bool = False) -> Dict[str, Any]:
        """사람에게 물어볼 요청을 하나 만든다. 같은 (매크로, 지문[, 입력값])이면 다시 만들지 않는다.

        remember: 실행마다 확인하는 매크로라도 허락을 **값에 묶어 계속** 남긴다(명령줄 실행 - 같은 내용·같은
        값으로 예약해 돌리는 사람의 쓰임). 연결된 AI의 요청은 늘 한 번짜리다."""
        digest = inputs_digest if confirmation_required else None
        remember = bool(remember and confirmation_required)
        with self._lock:
            self._trim_unlocked()
            for req in self._pending.values():
                if (req["macro"] == macro_id and req["fingerprint"] == fingerprint
                        and bool(req.get("confirmation_required")) == bool(confirmation_required)
                        and req.get("inputs_digest") == digest
                        and bool(req.get("remember")) == remember):
                    return copy.deepcopy(req)
            if len(self._pending) >= self.MAX_PENDING:
                # **줄이 꽉 차면 새 요청을 안 받는다.** 예전에는 자리를 만들려고 가장
                # 오래된 요청을 버렸는데, 사용자에게 보이는 것이 바로 그 가장 오래된
                # 요청이다 - 보고 있던 창의 내용이 다른 매크로로 조용히 바뀌고, 허락을
                # 눌러도 "요청이 없습니다"가 됐다(실측). 읽은 것과 허락하는 것이 다를 수
                # 있다면 승인 절차 자체가 의미를 잃는다. 밀려날 쪽은 사람이 보고 있는
                # 요청이 아니라 **새로 온 요청**이어야 한다.
                raise RunApprovalError(
                    "approval_queue_full",
                    f"사용자 승인 대기 중인 실행 요청이 이미 {self.MAX_PENDING}개입니다. "
                    f"사용자가 먼저 처리한 뒤에 다시 요청하세요.", 429)
            request_id = str(uuid.uuid4())
            req = {
                "request_id": request_id,
                "macro": macro_id,
                "fingerprint": fingerprint,
                "connection": connection,
                "summary": summary,
                "confirmation_required": bool(confirmation_required),
                "inputs_digest": digest,
                "remember": remember,
                "created_at": time.time(),
            }
            self._pending[request_id] = req
            return copy.deepcopy(req)

    def pending(self) -> Optional[Dict[str, Any]]:
        """가장 오래 기다린 요청 하나. 없으면 None."""
        with self._lock:
            self._trim_unlocked()
            if not self._pending:
                return None
            rid = min(self._pending, key=lambda r: self._pending[r]["created_at"])
            return copy.deepcopy(self._pending[rid])

    def pending_count(self) -> int:
        with self._lock:
            self._trim_unlocked()
            return len(self._pending)

    @staticmethod
    def _kept_summary(req: Dict[str, Any]) -> Dict[str, Any]:
        """파일에 남길 요약. 이번 실행의 입력값은 뺀다 - 자르지 않은 긴 글이 허락마다 쌓인다(어느 값인지는 inputs_digest가 안다)."""
        return {key: value for key, value in (req.get("summary") or {}).items() if key != "inputs"}

    def answer(self, request_id: str, approved: bool) -> Dict[str, Any]:
        """사람의 답을 반영한다. **이 함수는 오직 사용자 화면에서만 불러야 한다** -
        연결된 AI가 자기 요청을 스스로 승인할 수 있으면 이 장치 전체가 의미를 잃는다.
        그 확인은 부르는 쪽(server.py의 로컬 전용 엔드포인트)이 한다."""
        with self._lock:
            req = self._pending.pop(request_id, None)
            if not req:
                raise RunApprovalError(
                    "approval_request_not_found", "승인 대기 중인 실행 요청이 없습니다.", 404)
            if not approved:
                return {"status": "denied", "macro": req["macro"]}
            if req.get("confirmation_required") and req.get("remember"):
                entries = dict(self._load_unlocked())
                entries[self._key(req["macro"], req["fingerprint"], req.get("inputs_digest"))] = {
                    "macro": req["macro"],
                    "fingerprint": req["fingerprint"],
                    "inputs_digest": req.get("inputs_digest"),
                    "approved_at": time.time(),
                    "connection": req.get("connection"),
                    "summary": self._kept_summary(req),
                }
                self._save_unlocked(entries)
                return {"status": "approved", "macro": req["macro"],
                        "fingerprint": req["fingerprint"], "remembered_for_inputs": True}
            if req.get("confirmation_required"):
                key = self._key(req["macro"], req["fingerprint"], req.get("inputs_digest"))
                self._expire_one_time_unlocked()
                self._one_time_approvals.setdefault(key, []).append(time.time())
                return {
                    "status": "approved", "macro": req["macro"],
                    "fingerprint": req["fingerprint"], "one_time": True,
                }
            entries = dict(self._load_unlocked())
            entries[self._key(req["macro"], req["fingerprint"])] = {
                "macro": req["macro"],
                "fingerprint": req["fingerprint"],
                "approved_at": time.time(),
                "connection": req.get("connection"),
                "summary": self._kept_summary(req),
            }
            self._save_unlocked(entries)
            return {"status": "approved", "macro": req["macro"],
                    "fingerprint": req["fingerprint"]}
