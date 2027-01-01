# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Safe, editor-independent authoring for AI-created Ornel workflows."""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import window_utils
import tempfile
import threading
import time
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

import workflow_inputs

from .agent_runtime import _NON_MACRO_JSON
from .credentials import MaskedValueError, has_masked_keys, restore_masked
from .simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler


def _same_text(a: str, b: str) -> bool:
    """줄 끝 공백·줄바꿈 방식만 다른 같은 글인가."""
    def norm(text):
        return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))
    return norm(a) == norm(b)


_MASKED_NOTE = (
    "🔐 보안 키 보관함에 저장된 값과 같은 텍스트를 ●로 가렸습니다(직접 적었거나 녹화 중 입력한 비밀번호). 가린 위치를 "
    "그대로 두면 저장할 때 원래 값을 유지합니다 - 그 사이에 키를 입력하거나 제외하면 저장하지 않습니다.")
MASKED_COPY_NOTE = (
    "🔐 키 입력에 ●가 포함되어 있습니다. 가려진 키를 복사해 붙여넣으면 실제 키 대신 ●가 입력됩니다 - "
    "${비밀:이름} 붙여넣기로 변경하세요.")


class WorkflowStoreError(RuntimeError):
    def __init__(
        self, code: str, message: str, http_status: int = 400,
        details: Optional[list[Dict[str, Any]]] = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = list(details or [])


def metadata_safety_lowered(current: Dict[str, Any], metadata: Dict[str, Any]) -> List[str]:
    """메타데이터 변경 중 사람의 확인을 약하게 만드는 것(5차 점검 A1) - 허락 창에 보일 문장들."""
    lines = []
    if current.get("safety") == "confirmation_required" and metadata.get("safety") != "confirmation_required":
        lines.append("🔒 매번 사용자가 확인하던 매크로를 첫 번만 확인하도록 낮춥니다")
    removed = [name for name in current.get("success_conditions") or []
               if name not in (metadata.get("success_conditions") or [])]
    if removed:
        lines.append("✅ 성공 판정에서 제외합니다: " + ", ".join(str(name) for name in removed))
    return lines


class AgentWorkflowStore:
    """Validates and writes saved workflows without touching the desktop editor engine."""

    def __init__(
        self, saves_dir: str, assets_dir: str, *, catalog_path: Optional[str] = None,
        script_module=None,
    ):
        self.saves_dir = os.path.abspath(saves_dir)
        self.assets_dir = os.path.abspath(assets_dir)
        self.catalog_path = os.path.abspath(
            catalog_path or os.path.join(self.saves_dir, "_agent_workflows.json"))
        self._catalog_lock = threading.RLock()
        self._workflow_lock = threading.RLock()
        if script_module is None:
            import script_format
            script_module = script_format
        self.script = script_module
        # 매크로 파일을 덮어쓰기 **직전**에 불린다(backend/server.py가 채워준다).
        # AI가 고친 것도 사용자가 고친 것과 똑같이 되돌릴 수 있어야 한다.
        self.before_write = None
        # 있던 .json을 고쳐 쓴 **직후**에 (경로, 앞 지문, 새 지문, 새 액션들)로 불린다(server가 넣는다) - 장면 사진 연결.
        self.after_rewrite = None
        # 쓰기 직전 확인(server가 넣는다) - 허락을 건너뛴 AI 쓰기는 여기서 막힌다.
        self.write_guard = None
        # 🔐 자격증명에 등록된 이름 목록을 돌려주는 함수(값은 안 준다). 서버가 채운다.
        # 구성 점검이 `${비밀:이름}`이 보관함에 있는지 알리는 데만 쓴다.
        self.secret_names = None
        # 이름은 있는데 이 PC에서 풀 수 없는 자격증명 이름들을 돌려주는 함수(server가 넣는다). 없으면 그 점검은 건너뛴다.
        self.secret_locked_names = None
        # AI에게 원문을 줄 때 자격증명 값을 가리는 함수들(server가 넣는다). 녹화 키 가리기: data → (사본, 개수),
        # 글자 가리기: 글 → 글. 없으면 원문 그대로다(시험·가벼운 환경).
        self.source_masker = None
        self.source_scrub = None

    @staticmethod
    def capabilities() -> Dict[str, Any]:
        return {
            # .ams 글 형식: 읽기는 v1·v2, 쓰기는 v2. 저장된 v1 파일은 다시 저장할 때 v2로 바뀐다.
            "script_format": {
                "current": 2, "reads": [1, 2], "writes": 2,
                "note": "get_workflow_source는 v2 형식을 반환합니다(Base64 없음). 새로 작성하는 스크립트도 첫 줄에 "
                        "`version 2`를 적고 v2 문법으로 작성하세요(get_authoring_guide).",
            },
            # 실행 입력은 매크로 본문에 선언한다(4.0b). 카탈로그 input_schema는 그 파생값이다.
            "inputs": {
                "types": ["text", "number", "boolean", "secret"],
                "declared_in": "workflow",
                "syntax": 'input "이름" type=text|number|boolean|secret (required | default=값) [note="설명"]',
                "note": "빠진 필수 입력은 빈 값으로 대신하지 않고 시작 전에 거절합니다(사용자 실행·AI 실행 같은 규칙). "
                        "secret은 기본값을 둘 수 없고 값이 응답·로그에 남지 않습니다. "
                        "같은 이름의 variable이 있으면 입력이 그 변수의 시작값이 됩니다.",
            },
            "actions": [
                "fixed_click", "multi_click", "drag", "scroll", "key_input",
                "recorded_input", "paste_text_or_file", "launch", "wait",
                "find_click_image", "find_click_text",
                "capture_value", "text_edit", "close_window", "run_command", "file_op",
                "screenshot", "notify", "window_ctl", "process_ctl", "browser", "ui_element", "ai_task",
            ],
            "browser": {
                "syntax": 'browser "이름" op=goto|click|fill|read|exists|wait_for|wait_download|eval [selector="CSS"] [url=] [value=] [script=] [into="변수"] [port=9222] [tab="주소일부"] [timeout=10s] [on_error=continue|stop|ask]',
                "prefer_over_coordinates": "웹 페이지에서는 고정 좌표나 이미지 찾기보다 이쪽이 훨씬 안정적입니다 - 버튼이 스크롤·광고·창 크기에 따라 움직이기 때문입니다.",
                "requires": "사용자가 브라우저를 디버깅 모드로 미리 켜야 합니다: start chrome --remote-debugging-port=9222 --user-data-dir=\"%TEMP%\\ornel_browser\". "
                            "RUNNIVE는 붙기만 하고 사용자의 평소 브라우저를 대신 열지 않습니다(로그인 세션 노출을 차단하기 위해). 못 붙으면 실패로 알립니다.",
                "managed": '스크립트에서 backend=managed를 입력하면 설치된 Edge를 별도 프로필로 엽니다. 예: browser "검색" op=click backend=managed by=role role=button target="검색". by=role|text|label|placeholder|test_id|css. 관리형은 eval/port/tab/selector를 사용하지 않습니다.',
                "app": 'backend=app은 managed와 같은 문법으로 RUNNIVE 창 안의 브라우저(사용자가 🌐 브라우저 패널에서 보는 화면)에서 실행됩니다. 실제 마우스·키보드를 움직이지 않습니다. 리허설(test_workflow)에서는 사용자 설정에 따라 읽기 동작(goto/read/exists/wait_for)만, 또는 전부 실제로 합니다.',
            },
            "window_and_process": {
                "window": 'window "이름" op=focus|minimize|maximize|restore|move target=foreground|bound|match [title="제목"] [process="x.exe"] [at=x,y,w,h]',
                "window_wait": 'window "이름" op=wait title="제목" [process="x.exe"] [timeout=10s] [on_error=continue|stop|ask]',
                "process": 'process "이름" op=running|wait_exit|kill name="x.exe" [into="변수"] [timeout=60s] [on_error=continue|stop|ask]',
                "note": "process는 창이 없는 프로그램까지 봅니다. op=focus는 Windows가 차단할 수 있어 실패로 기록될 수 있습니다. "
                        "op=wait는 창을 변경하지 않고 그 창이 표시될 때까지 대기합니다(이미 있으면 바로 넘어감, 최대 600s, 표시되지 않으면 on_error - 다음 단계가 그 창에 입력하면 on_error=stop). "
                        "op=kill은 확인하지 않고 종료하므로 저장하지 않은 내용이 사라집니다 - close_window를 먼저 고려하세요.",
            },
            "ui_element": {
                "syntax": 'element "이름" click|set role="종류" name="이름" [id="ID"] [value="값"] [timeout=10s] [not_found=stop|skip]',
                "where": "창 바인딩(window_binding)을 켠 사이클 안에서만 찾습니다. 좌표 대신 접근성 종류·이름으로 찾아 창을 이동해도 맞습니다.",
                "note": "role은 그 PC 언어의 접근성 종류 이름(예: 단추, 편집, 콤보 상자)입니다. 같은 종류·이름이 여럿이면 id로 선택하고, "
                        "그래도 여럿이면 누르지 않고 실패합니다. set은 입력란의 값 전체를 변경하며 ${변수}를 사용할 수 있습니다. "
                        "접근성 정보가 없는 앱(게임 등)에서는 찾지 못하니 find_click을 사용하세요.",
            },
            "long_run_helpers": {
                "screenshot": 'screenshot "이름" "C:\\기록\\%Y-%m-%d_%H%M%S.png" [area=screen|region|window] [into="변수"] [regions [(x1,y1,x2,y2)]]',
                "notify": 'notify "이름" "전송할 문구" [remote=false] [screenshot] [sound] [desktop]',
                "note": "오래 걸리는 매크로에는 마지막에 notify를, 실패하기 쉬운 지점에는 screenshot을 두면 사용자가 화면을 지켜보지 않아도 됩니다.",
            },
            "file_op": {
                "syntax": 'file "이름" op=exists|copy|move|delete|mkdir|read|write|append|list|size path="경로" [dest="목적지"] [into="변수"] [content="내용"] [match="*.txt"] [kind=files|folders|both|newest] [overwrite] [permanent] [recursive] [full] [encoding=...] [on_error=continue|stop|ask]',
                "safe_defaults": "삭제는 기본이 휴지통(permanent를 붙여야 영구 삭제), 덮어쓰기는 기본이 꺼짐(overwrite 필요).",
                "refused": "드라이브 뿌리(C:\\)와 Windows·Program Files·ProgramData는 삭제를 거절합니다.",
                "note": "exists는 1/0, size는 바이트를 숫자로 저장합니다. list는 줄바꿈으로 이어진 텍스트이며 text_edit op=split by=\\n으로 분리합니다.",
            },
            "run_command": {
                "syntax": 'command "이름" "실행할 명령" [shell=powershell|cmd] [into="출력변수"] [code="종료코드변수"] [dir="폴더"] [timeout=30s] [nowait] [on_error=continue|stop|ask]',
                "vs_launch": "launch는 켜고 잊습니다. command는 대기했다가 출력과 종료 코드를 받습니다.",
                "approval": "이 문장이 든 매크로는 실행할 때마다 사용자 승인이 필요합니다(명령문이 승인 창에 표시됩니다).",
                "note": "제한 시간은 필수입니다. 출력에는 오류 메시지가 섞여 들어오므로 성공 여부는 종료 코드로 판단하세요.",
            },
            "ai_task": {
                "syntax": 'ai_task "이름" "요청 내용" ai=claude|codex dir="폴더" [edits] [into="답변수"] [timeout=30m]',
                "what": "적힌 글을 창 없는 Claude Code·Codex에게 새 대화로 전송하고 끝날 때까지 대기합니다. "
                        "edits가 없으면 AI는 읽기만 하고, 있으면 그 폴더 안 파일만 수정합니다.",
                "approval": "실행할 때마다 전송하기 직전에 사용자가 글을 보고 '전송'을 눌러야 합니다. 확인할 사용자가 없으면 전송하지 않고 정지합니다.",
                "note": "저장한 보안 키(${비밀:…}·비밀 입력)는 추가할 수 없습니다. AI가 실패하면 매크로가 정지합니다. "
                        "⚙️ 설정 → AI 연결 → 창 없이 질문에서 그 AI를 켜 둬야 합니다.",
            },
            "value_flow": {
                "capture": '읽기: capture "이름" into="변수" from=clipboard|screen_text|timestamp|literal|qr|barcode',
                "transform": '손질: text_edit "이름" into="변수" op=number|trim|replace|extract|substring|split|length|count from="${재료}"',
                "use": '사용: 텍스트 칸에 ${변수}라고 입력하면 실행 시점에 값으로 변경됩니다 (paste/launch/close_window/find_click text/element set value/condition variable)',
                "note": "화면에서 읽은 값은 그대로 사용하지 말고 op=number나 op=trim으로 먼저 가공하세요. "
                        "정규식에 반복 안의 반복((a+)+ 꼴)은 거절됩니다.",
            },
            "local_conditions": [
                {"type": "image", "meaning": "정확하거나 유사한 화면 이미지의 출현·사라짐"},
                {"type": "text", "meaning": "OCR로 읽은 특정 문자열의 포함 여부. 그 창 안에서만 찾으려면 "
                                            "condition \"확인\" text texts [\"46\"] window=\"계산기\" (이미지 조건도 같음)"},
                {"type": "variable", "meaning": "숫자 변수의 ==, >=, <=, >, < 비교"},
                {"type": "time", "meaning": "한 번 또는 매일 지정 시각. 매일은 요일을 선택할 수 있습니다: "
                                            "condition \"출근\" time daily at 09:00:00 days=mon,tue,wed,thu,fri (생략하면 매일)"},
                {"type": "signal", "meaning": "외부 프로그램의 완료·오류 신호"},
            ],
            "control_flow": [
                "count_or_duration_loop", "for_each_loop", "foreground_wait",
                "background_watch", "retry", "restart", "stop", "change_order",
                "variable_edit", "variable_expression_arithmetic",
            ],
            "for_each_loop": {
                "syntax": 'cycle "이름" each="목록변수" [as="항목"] [index="번호"]:',
                "list_shape": "목록은 줄바꿈으로 분리된 텍스트입니다. file op=list, text_edit op=split index=all, command 출력이 모두 이 형식입니다.",
                "note": "each와 repeat은 함께 사용할 수 없습니다. 빈 줄은 건너뛰고, 목록은 시작할 때 한 번만 읽습니다. "
                        "사이클 일부만 반복하려면 그 부분을 별도 사이클로 만들어 sequence에 놓으세요.",
            },
            "agent_checkpoints": {
                "condition_syntax": 'condition "이름" agent "판단 질문" choices ["예" "아니오"]',
                "runtime_status": "attention_required",
                "resume_tool": "submit_decision",
                "typed_syntax": 'condition "이름" agent "질문" output=choice options ["A" "B"] into=변수 '
                                '(output=number|text|choice, 생략하면 예/아니오)',
                "answer": "boolean은 detected, number/text/choice는 value(형식 변환 없음, choice는 options 중 정확히 하나). "
                          "판단할 수 없으면 cannot_decide=true - 아니오로 가지 않고 실행이 판단 실패로 정지합니다.",
                "executors": "ask=connected_agent,human(기본): 지금 RUNNIVE에 연결된 AI → 없으면 앱에서 사용자. "
                             "사용자가 ▶로 시작한 실행의 판단도 get_active_run에 attention_required(initiator=사용자)로 나타납니다. "
                             "claude_cli·codex_cli: 창 없이 그 PC의 Claude Code·Codex CLI에게 화면을 전송해 확인한다"
                             "(사용자가 ⚙️ 설정에서 켠 경우만, 기본 목록에는 없다). "
                             "local_ai: 그 PC 안의 AI(Ollama 등)에게 질문한다 - 화면이 PC 외부로 전송되지 않는다(켠 경우만).",
                "scope": "포그라운드 트리거 전용",
            },
            "agent_should_decide": [
                "문장의 의미나 의도", "모호한 항목의 분류", "요약·생성",
                "미리 열거되지 않은 예외", "외부 맥락을 함께 봐야 하는 선택",
            ],
            "authoring": {
                "format": ".ams",
                "safe_flow": ["save_workflow"],
                "advanced_flow": [
                    "get_authoring_guide", "validate_workflow", "create_workflow",
                ],
                "notes": [
                    "새 매크로는 save_workflow의 간단 단계로 먼저 시도합니다.",
                    "사이클은 sequence에 추가해야 실행됩니다.",
                    "OCR 조건은 작은 검색 범위를 지정하는 편이 빠르고 안정적입니다.",
                    "고정 좌표보다 find_click text/image 또는 창 바인딩을 우선합니다.",
                ],
            },
        }

    @staticmethod
    def _safe_filename(name: str, *, default_ext: Optional[str] = None) -> str:
        raw = str(name or "").strip()
        if default_ext and not raw.lower().endswith((".ams", ".json")):
            raw += default_ext
        if (
            not raw or raw in (".", "..") or raw.startswith("_")
            or os.path.basename(raw) != raw
            or any(ch in raw for ch in '<>:"/\\|?*')
        ):
            raise WorkflowStoreError(
                "invalid_workflow_name",
                "매크로 이름에는 폴더 경로·예약 문자·맨 앞 밑줄을 사용할 수 없습니다.",
            )
        if not raw.lower().endswith((".ams", ".json")):
            raise WorkflowStoreError("unsupported_workflow", "매크로 형식은 .ams 또는 .json이어야 합니다.")
        if raw.lower() in _NON_MACRO_JSON:          # 같은 폴더의 앱 설정·알림 토큰 - 매크로로 읽거나 덮어쓰지 않는다
            raise WorkflowStoreError(
                "invalid_workflow_name", f"'{raw}'은(는) RUNNIVE가 사용하는 파일 이름입니다. 다른 이름을 입력하세요.")
        return raw

    @staticmethod
    def _fingerprint_bytes(raw: bytes) -> str:
        return hashlib.sha256(raw).hexdigest()

    def _canonical_name(self, filename: str) -> str:
        """디스크에 있는 진짜 이름. Windows에서 '가.AMS'는 '가.ams'와 같은 파일인데 카탈로그는 글자로 찾아서,
        대문자로 부르면 '매번 확인' 표시를 안 보고 지나갔다(6차 디버깅 D1)."""
        return window_utils.real_file_name(self.saves_dir, filename)

    def _path(self, name: str, *, default_ext: Optional[str] = None) -> tuple[str, str]:
        filename = self._canonical_name(self._safe_filename(name, default_ext=default_ext))
        return filename, os.path.join(self.saves_dir, filename)

    def _read(self, name: str) -> tuple[str, str, bytes]:
        filename, path = self._path(name)
        if not os.path.isfile(path):
            raise WorkflowStoreError("workflow_not_found", f"매크로를 찾을 수 없습니다: {filename}", 404)
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as exc:
            raise WorkflowStoreError("workflow_read_failed", f"매크로를 읽을 수 없습니다: {exc}") from exc
        return filename, path, raw

    def _parse_script(self, text: str, warnings: Optional[List[str]] = None) -> Dict[str, Any]:
        """`warnings` 목록을 주면 해석 경고(쓰이지 않은 옵션, 같은 이름의 다른 정의 등)를 담아 준다.
        AI가 오타를 낸 옵션이 조용히 사라지지 않게, 검사·저장·조회 응답의 경고 맨 앞에 싣는다."""
        try:
            return self._call_script(
                self.script.parse_script, text, assets_dir=self.assets_dir, warnings=warnings)
        except Exception as exc:
            line = getattr(exc, "line_no", None)
            message = getattr(exc, "raw_message", None) or str(exc)
            if line:
                message = f"{message} (줄 {line})"
            raise WorkflowStoreError("invalid_workflow", message) from exc

    def _parse_raw(self, filename: str, raw: bytes) -> Optional[Dict[str, Any]]:
        """디스크에 있던 내용. 못 읽는 파일을 통째로 바꾸는 일은 막지 않는다."""
        try:
            text = raw.decode("utf-8-sig")
            return self._parse_script(text) if filename.lower().endswith(".ams") else json.loads(text)
        except (WorkflowStoreError, ValueError):
            return None

    @staticmethod
    def _refuse_unknown_inputs(data: Dict[str, Any], before: Optional[Dict[str, Any]] = None) -> None:
        """재생이 모르는 입력 종류를 **새로** 적은 녹화는 저장하지 않는다 - 그 입력은 실행할 때 왼쪽 클릭이 된다.

        before(고치기 전 내용)의 같은 액션(이름만 바꾼 것 포함)에 이미 있던 것은 막지 않는다. 그런 옛 파일도 지금까지
        돌았는데, 다른 사이클 하나를 더하는 일까지 모두 거절됐다. 옛 파일을 여는 길에서는 부르지 않는다."""
        from macro_core import MacroEngine

        def named(state):
            actions = state.get("actions") if isinstance(state, dict) else None
            return [a for a in (actions.values() if isinstance(actions, dict) else ()) if isinstance(a, dict)]

        def unknown(action):
            if MacroEngine.unknown_recording_input(action) is None:
                return []
            return [repr(kind) for kind in action["buttons"]
                    if not isinstance(kind, str) or kind not in MacroEngine.RECORD_INPUT_KINDS]

        known = {action.get("name"): Counter(unknown(action)) for action in named(before)}
        names = {action.get("name") for action in named(data)}
        renamed = [action["buttons"] for action in named(before) if unknown(action) and action.get("name") not in names]
        for action in named(data):
            if action.get("name") not in known and action.get("buttons") in renamed:
                renamed.remove(action["buttons"])               # 이름만 바뀌었다 - 하나에 하나씩만 봐준다
                continue
            if Counter(unknown(action)) - known.get(action.get("name"), Counter()):
                at = MacroEngine.unknown_recording_input(action)
                raise WorkflowStoreError(
                    "invalid_workflow",
                    f"'{action.get('name') or '화면 녹화'}'의 {at + 1}번째 입력 종류를 알 수 없습니다. "
                    f"사용할 수 있는 종류: {', '.join(sorted(MacroEngine.RECORD_INPUT_KINDS))}")

    def _checked_edit(self, data: Dict[str, Any], before: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """있던 매크로를 고쳐 쓰는 모든 길이 저장 직전에 지난다 → 디스크에 쓸 내용.

        새로 적은 모르는 입력은 거절하고, 가린 원문을 보고 고친 것이면 ● 자리에 원래 값을 되돌린다. 돌려준 것에는 진짜
        저장한 보안 키가 있으므로 AI에게 주는 답(개요·경고·바뀐 점)은 이것이 아니라 받은 내용으로 만든다."""
        self._refuse_unknown_inputs(data, before)
        if before is None or (self.source_masker is None and self.source_scrub is None):
            return data
        try:
            return restore_masked(data, before, self._masked_state)
        except MaskedValueError as exc:
            raise WorkflowStoreError("masked_value_unclear", str(exc), 409) from None

    def _restored_text(self, data: Dict[str, Any], shown, **kwargs) -> str:
        """되돌린 내용(data)을 .ams 글로. 못 옮기면 그 까닭에 값이 그대로 적히므로 가린 사본(shown())으로 다시 해 그 오류를 낸다."""
        try:
            return self._ams_text(data, **kwargs)
        except Exception:
            self._ams_text(shown(), **kwargs)
        raise WorkflowStoreError("invalid_workflow", "가린 값을 되돌린 내용을 글로 변환하지 못해 저장하지 않았습니다.") from None

    def _ams_text(self, data: Dict[str, Any], *, comments_from: Optional[str] = None,
                  fragment: Optional[str] = None) -> str:
        """디스크에 쓸 .ams 글 - **항상 v2 정식 모양**이다(F-3). 이 상태를 만든 원문(comments_from)과
        방금 적용한 부분 수정 조각(fragment)의 주석은 같은 문장 옆으로 옮겨 붙인다. 원문이 이미 같은
        정식 모양이면 원문을 그대로 쓴다(같은 글을 다시 저장해도 한 글자도 바뀌지 않는다)."""
        kwargs = {"assets_dir": self.assets_dir}
        try:
            params = inspect.signature(self.script.generate_script).parameters
        except (TypeError, ValueError):
            params = {}
        if "comments_from" in params:
            kwargs.update(comments_from=comments_from, comments_fragment=fragment)
        output = self.script.generate_script(data, **kwargs)
        if comments_from is not None and _same_text(output, comments_from):
            return comments_from
        return output

    @staticmethod
    def _call_script(fn, *args, warnings: Optional[List[str]] = None, **kwargs):
        """스크립트 모듈 함수를 부른다. `warnings=`는 그 함수가 받을 때만 넘긴다 - 이 저장소는
        같은 이름의 함수만 있으면 어떤 스크립트 모듈이든 끼워 쓸 수 있다는 약속을 지킨다."""
        if warnings is not None:
            try:
                params = inspect.signature(fn).parameters
            except (TypeError, ValueError):
                params = {}
            if "warnings" in params or any(
                    p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
                kwargs["warnings"] = warnings
        return fn(*args, **kwargs)

    @staticmethod
    def _schema_input_names(metadata: Optional[Dict[str, Any]]) -> List[str]:
        """메타데이터 input_schema에 선언된 실행 입력 이름들(run_workflow가 채워 주는 것)."""
        schema = metadata.get("input_schema") if isinstance(metadata, dict) else None
        if not isinstance(schema, dict):
            return []
        return sorted({str(name).strip() for name in schema if str(name).strip()})

    def runtime_input_names(self, workflow_id: str) -> List[str]:
        """이 매크로를 실행할 때 바깥에서 채워 주는 입력 이름. 카탈로그에 없으면 빈 목록."""
        try:
            return self._schema_input_names(self.metadata_for(workflow_id))
        except WorkflowStoreError:
            return []

    def _known_secret_names(self) -> Optional[List[str]]:
        """🔐 자격증명에 등록된 **이름**만. 알려 줄 함수가 없거나 읽기에 실패하면 None
        (= 있는지 없는지 모름. 점검은 추측하지 않는다). 값은 여기서 다루지 않는다."""
        if self.secret_names is None:
            return None
        try:
            return [str(name) for name in (self.secret_names() or [])]
        except Exception:
            return None

    def _check_state(self, data: Dict[str, Any], input_names: Optional[List[str]] = None) -> List[str]:
        """구성 점검. 실행 입력·비밀값 이름은 점검 함수가 받을 때만 넘긴다(_call_script와 같은 약속)."""
        fn = self.script.check_state
        extra: Dict[str, Any] = {}
        if input_names:
            extra["runtime_inputs"] = list(input_names)
        secrets = self._known_secret_names()
        if secrets is not None:
            extra["known_secrets"] = secrets
        if self.secret_locked_names is not None:
            try:
                locked = [str(name) for name in (self.secret_locked_names() or [])]
            except Exception:
                locked = []
            if locked:
                extra["locked_secrets"] = locked
        if extra:
            try:
                params = inspect.signature(fn).parameters
            except (TypeError, ValueError):
                params = {}
            takes_any = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())
            extra = {key: value for key, value in extra.items() if takes_any or key in params}
        return fn(data, **extra)

    # ── 실행 입력 선언(4.0b) ↔ 카탈로그 input_schema ─────────────────────────
    @staticmethod
    def _schema_core(schema: Any) -> Dict[str, Any]:
        """견줄 때 쓰는 핵심: 이름 → (형식, 필수, 기본값). 설명·표시 칸은 보지 않는다."""
        out = {}
        for name, raw in (schema or {}).items() if isinstance(schema, dict) else ():
            rule = {"type": raw} if isinstance(raw, str) else dict(raw or {})
            type_name = {"text": "string"}.get(rule.get("type", "string"), rule.get("type", "string"))
            default = rule.get("default")
            if isinstance(default, (int, float)) and not isinstance(default, bool):
                default = float(default)     # 3과 3.0은 같은 기본값이다(선언은 숫자를 실수로 담는다)
            out[name] = (type_name, bool(rule.get("required", False)) and "default" not in rule,
                         json.dumps(default, sort_keys=True) if "default" in rule else None)
        return out

    def _reconcile_inputs(self, data: Dict[str, Any], catalog_schema: Dict[str, Any], *, strict: bool):
        """(선언을 반영한 data, 카탈로그에 둘 input_schema, 결과에 붙일 알림 또는 None).

        - 본문에 선언이 있으면 카탈로그는 선언에서 다시 만든다. 호출자가 새로 넘긴 규칙(strict)이
          본문과 다르면 거절한다 - 두 군데가 조용히 갈라지지 않게.
        - 본문에 선언이 없고 카탈로그 규칙만 있으면, 손실 없이 옮길 수 있을 때만 본문에 적는다.
          못 옮기면(integer·date·path·enum 등) 카탈로그만으로 예전처럼 동작하고 그 사실을 알린다."""
        declarations = data.get("inputs") or []
        if declarations:
            derived = workflow_inputs.declarations_to_schema(declarations)
            if strict and self._schema_core(catalog_schema) != self._schema_core(derived):
                raise WorkflowStoreError(
                    "input_schema_is_derived",
                    "입력은 매크로 본문의 input 줄이 정합니다. 메타데이터 input_schema가 본문과 다릅니다 — "
                    "본문의 input 줄을 수정하세요.")
            return data, derived, None
        if not catalog_schema:
            return data, catalog_schema, None
        migrated, reason = workflow_inputs.schema_to_declarations(catalog_schema)
        if migrated is not None:
            filled = getattr(self.script, "macro_filled_variable_names", None)
            try:
                from macro_core import ENGINE_PROVIDED_VARIABLES
            except Exception:
                ENGINE_PROVIDED_VARIABLES = ()
            clashes = workflow_inputs.conflicts(
                migrated, variables=dict(data.get("variables") or {}),
                filled_names=filled(data) if filled else (), engine_names=ENGINE_PROVIDED_VARIABLES)
            if clashes:
                migrated, reason = None, clashes[0][1]
        if migrated is None:
            return data, catalog_schema, {"input_migration": "skipped", "input_migration_reason": reason}
        data = dict(data)
        data["inputs"] = migrated
        return data, workflow_inputs.declarations_to_schema(migrated), {"input_migration": "migrated"}

    def _file_declarations(self, workflow_id: str) -> List[Dict[str, Any]]:
        try:
            return list(self.get_data(workflow_id)["data"].get("inputs") or [])
        except WorkflowStoreError:
            return []

    def validate_inputs_for_run(self, metadata: Dict[str, Any], inputs: Optional[Dict[str, Any]],
                                *, mode: str = "live") -> Dict[str, Any]:
        """실행 전 입력 검사. 선언이 있는 매크로는 선언(사람 실행과 같은 함수)으로, 옛 매크로는
        카탈로그(validate_inputs)로 본다. 선언 경로는 받은 값을 그대로 돌려준다 - 기본값 채우기는
        실행기가 같은 선언으로 다시 한다."""
        declarations = self._file_declarations(metadata["id"])
        if not declarations:
            return self.validate_inputs(metadata, inputs)
        _values, _secrets, errors = workflow_inputs.resolve_run_inputs(
            declarations, inputs, mode=mode)
        if errors:
            raise WorkflowStoreError(errors[0]["code"], "; ".join(e["message"] for e in errors))
        return dict(inputs or {})

    def _saved_with_same_inputs(self, data: Dict[str, Any]) -> bool:
        """data의 모르는 입력 종류가 모두, 저장돼 있는 어느 한 매크로에 이미 있던 것인가."""
        try:
            names = sorted(os.listdir(self.saves_dir))
        except OSError:
            return False
        for name in names:
            if name.startswith("_") or not name.lower().endswith((".ams", ".json")):
                continue
            try:
                self._refuse_unknown_inputs(data, self._parse_raw(name, self._read(name)[2]))
                return True
            except WorkflowStoreError:
                continue
        return False

    def validate(self, text: str, *, input_names: Optional[List[str]] = None,
                 before: Optional[Dict[str, Any]] = None, maybe_saved: bool = False) -> Dict[str, Any]:
        """`input_names`: 이 글이 저장될 매크로의 실행 입력(미리보기처럼 아직 카탈로그에 없을 때).
        `before`: 있던 매크로를 고치는 글이면 고치기 전 내용.
        `maybe_saved`: 어느 매크로를 고치는 글인지 모르는 검사. 저장돼 있는 매크로에 이미 있던 모르는 입력이면
        저장할 때 막지 않으므로 여기서도 막지 않고 경고로 알린다."""
        parse_warnings: List[str] = []
        data = self._parse_script(text, parse_warnings)
        try:
            self._checked_edit(data, before)
        except WorkflowStoreError as exc:
            if not maybe_saved or not self._saved_with_same_inputs(data):
                raise
            parse_warnings.append(f"{exc.message} 저장된 매크로에 이미 있던 것이라 차단하지 않지만, 실행하면 왼쪽 클릭이 됩니다.")
        return {
            "status": "valid",
            "valid": True,
            "outline": self.script.outline_state(data),
            "warnings": parse_warnings + self._check_state(data, input_names),
        }

    def get_source(self, name: str) -> Dict[str, Any]:
        filename, _path, raw = self._read(name)
        parse_warnings: List[str] = []
        stored_version = None
        try:
            if filename.lower().endswith(".ams"):
                source = raw.decode("utf-8-sig")
                data = self._parse_script(source, parse_warnings)
                version_of = getattr(self.script, "document_version", None)
                stored_version = version_of(source) if version_of else None
                if stored_version is not None and stored_version < 2:
                    # 아직 다시 저장되지 않은 옛(v1) 파일. 파일은 그대로 두고(열기만 해서는 바꾸지 않는다),
                    # AI에게는 Base64 없는 v2로 보여 준다 - 고쳐 저장하면 어차피 v2가 된다.
                    source = self._ams_text(data, comments_from=source)
            else:
                data = json.loads(raw.decode("utf-8-sig"))
                source = self.script.generate_script(data, assets_dir=self.assets_dir)
        except WorkflowStoreError:
            raise
        except Exception as exc:
            raise WorkflowStoreError("invalid_workflow", f"매크로를 해석할 수 없습니다: {exc}") from exc
        warnings = self._hide(parse_warnings + self._check_state(data, self.runtime_input_names(filename)))
        source, masked = self._mask_source(filename, data, source)
        if masked:
            warnings.append(_MASKED_NOTE)
        result = {
            "id": filename,
            "script": source,
            "fingerprint": self._fingerprint_bytes(raw),
            "outline": self.script.outline_state(self._masked_state(data)),     # 개요에도 액션 이름·값이 나온다
            "warnings": warnings,
        }
        if masked:
            result["masked"] = True
        if stored_version is not None and stored_version < 2:
            result["stored_version"] = stored_version
        return result

    def _mask_source(self, filename: str, data: Dict[str, Any], source: str):
        """AI에게 줄 원문에서 자격증명 값을 가린다 → (글, 가렸나). 가리지 못하면 원문을 주지 않고 오류로 답한다
        (2027-01-02 - 예전엔 가리다 실패하면 보안 키가 든 원문을 그대로 줬다)."""
        try:
            return self._masked_source(filename, data, source)
        except Exception as exc:
            raise WorkflowStoreError(
                "secret_masking_failed",
                "보안 키를 가리지 못해 매크로 내용을 보내지 않았습니다. RUNNIVE를 다시 켠 뒤 시도하세요.") from exc

    def _masked_source(self, filename: str, data: Dict[str, Any], source: str):
        masked = False
        if self.source_masker is not None:
            # 저장한 값은 글로 만들기 **전에** 가린다(workflow_bundle.build와 같은 까닭). 아래의 글 가리기는 주석까지 본다.
            masked_data, count = self.source_masker(data)
            if self.source_scrub is not None:
                scrubbed = self.source_scrub(masked_data)
                if json.dumps(scrubbed, default=str) != json.dumps(masked_data, default=str):
                    masked_data, count = scrubbed, 1
            if count:
                if filename.lower().endswith(".ams"):
                    source = self._ams_text(masked_data, comments_from=source)
                else:
                    source = self.script.generate_script(masked_data, assets_dir=self.assets_dir)
                masked = True
        if self.source_scrub is not None:
            cleaned = self.source_scrub(source)
            if isinstance(cleaned, str) and cleaned != source:
                source, masked = cleaned, True
        return source, masked

    def _masked_state(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._hide(data, lambda: self.source_masker(data)[0] if self.source_masker is not None else data)

    def _hide(self, value: Any, typed: Optional[Callable[[], Any]] = None) -> Any:
        """AI에게 줄 것(사본·개요·경고)에서 보안 키를 가린다. 가리지 못하면 오류로 답한다."""
        try:
            if typed is not None:
                value = typed()
            return self.source_scrub(value) if self.source_scrub is not None else value
        except Exception as exc:
            raise WorkflowStoreError(
                "secret_masking_failed",
                "보안 키를 가리지 못해 요청을 처리하지 않았습니다. RUNNIVE를 다시 켠 뒤 시도하세요.") from exc

    def _masked_change(self, base: Dict[str, Any], data: Dict[str, Any]):
        """AI에게 줄 '바뀐 점'을 만들 앞뒤 사본. 원문의 ●를 그대로 돌려보내면 "키 'F' → '●'"처럼 옛 글자를 알려 줬다.

        한 글자만 고쳐도 뒤쪽은 저장한 보안 키와 달라져 안 가려진다 - 고치지 않은 칸은 앞쪽에서 가린 모습을 그대로 쓴다.
        가리다 터지면 요약도 내보내지 않는다(부르는 쪽이 오류로 답한다)."""
        shown_base, shown = self._masked_state(base), self._masked_state(data)
        if shown_base == base:
            return shown_base, shown
        before = {action.get("name", ""): (action, shown_base["actions"][aid])
                  for aid, action in (base.get("actions") or {}).items()}
        actions = {}
        for aid, action in (data.get("actions") or {}).items():
            raw, hidden = before.get(action.get("name", ""), ({}, {}))
            actions[aid] = {field: hidden[field] if field in raw and raw[field] == value else shown["actions"][aid][field]
                            for field, value in action.items()}
        return shown_base, {**shown, "actions": actions}

    def get_data(self, name: str) -> Dict[str, Any]:
        """Return a parsed snapshot for isolated authoring without exposing mutable state."""
        filename, _path, raw = self._read(name)
        try:
            if filename.lower().endswith(".ams"):
                data = self._parse_script(raw.decode("utf-8-sig"))
            else:
                data = json.loads(raw.decode("utf-8-sig"))
        except WorkflowStoreError:
            raise
        except Exception as exc:
            raise WorkflowStoreError(
                "invalid_workflow", f"매크로를 해석할 수 없습니다: {exc}") from exc
        if not isinstance(data, dict):
            raise WorkflowStoreError("invalid_workflow", "매크로 데이터는 객체여야 합니다.")
        return {
            "id": filename,
            "data": data,
            "fingerprint": self._fingerprint_bytes(raw),
        }

    def replace_data(
        self, name: str, data: Dict[str, Any], *, expected_fingerprint: str,
    ) -> Dict[str, Any]:
        """Atomically replace a workflow only when the caller still owns its snapshot."""
        with self._workflow_lock:
            return self._replace_data_unlocked(
                name, data, expected_fingerprint=expected_fingerprint)

    def _replace_data_unlocked(
        self, name: str, data: Dict[str, Any], *, expected_fingerprint: str,
    ) -> Dict[str, Any]:
        filename, path, raw = self._read(name)
        current_fingerprint = self._fingerprint_bytes(raw)
        if not expected_fingerprint:
            raise WorkflowStoreError(
                "fingerprint_required", "저장 전에 최신 매크로 지문이 필요합니다.")
        if expected_fingerprint != current_fingerprint:
            raise WorkflowStoreError(
                "workflow_conflict",
                "매크로가 조회 후 변경되었습니다. 다시 읽고 수정해 주세요.",
                409,
            )
        catalog = self.metadata_for(filename) or {}
        data, derived_schema, input_note = self._reconcile_inputs(
            data, catalog.get("input_schema") or {}, strict=False)
        try:
            if filename.lower().endswith(".ams"):
                output = self._ams_text(data, comments_from=raw.decode("utf-8-sig"))
                checked_data = self._parse_script(output)
            else:
                output = json.dumps(data, ensure_ascii=False, indent=2, default=str)
                checked_data = json.loads(output)
            warnings = self._check_state(checked_data, self.runtime_input_names(filename))
        except WorkflowStoreError:
            raise
        except Exception as exc:
            raise WorkflowStoreError(
                "invalid_workflow", f"변경된 매크로를 검증할 수 없습니다: {exc}") from exc
        restored = self._checked_edit(checked_data, self._parse_raw(filename, raw))
        if restored is not checked_data:
            output = (self._restored_text(restored, lambda: checked_data, comments_from=raw.decode("utf-8-sig")) if filename.lower().endswith(".ams")
                      else json.dumps(restored, ensure_ascii=False, indent=2, default=str))
        self._validate_existing_metadata_against_data(filename, checked_data)
        self._snapshot_before_write(path)
        self._atomic_write(path, output.rstrip() + "\n")
        self._sync_catalog_inputs(filename, catalog, derived_schema)
        with open(path, "rb") as f:
            fingerprint = self._fingerprint_bytes(f.read())
        self._notify_rewrite(path, current_fingerprint, fingerprint, restored)
        result = {
            "status": "saved",
            "id": filename,
            "previous_fingerprint": current_fingerprint,
            "fingerprint": fingerprint,
            "outline": self.script.outline_state(checked_data),
            "warnings": warnings,
        }
        if input_note:
            result.update(input_note)
        return result

    def _sync_catalog_inputs(self, filename: str, catalog: Dict[str, Any], derived_schema):
        """카탈로그가 있는 매크로는 input_schema를 본문 선언의 파생값으로 맞춘다(없으면 만들지 않는다)."""
        if not catalog or derived_schema == (catalog.get("input_schema") or {}):
            return
        self._save_normalized_metadata(
            self._normalize_metadata(filename, {**catalog, "input_schema": derived_schema}))

    def _snapshot_before_write(self, path: str):
        if self.write_guard:
            self.write_guard(os.path.basename(path))    # 매크로 본문을 쓰는 모든 길이 여기를 지난다
        """덮어쓰기 직전 내용을 버전으로 남긴다. 실패해도 저장은 계속된다 -
        기록을 못 남기는 것보다 저장이 실패하는 쪽이 훨씬 나쁘다."""
        if not self.before_write:
            return
        try:
            self.before_write(os.path.basename(path))
        except Exception as exc:
            print(f"[Ornel] 매크로 버전 기록 실패: {type(exc).__name__}: {exc}")

    def _notify_rewrite(self, path: str, previous: str, current: str, data: Dict[str, Any]):
        if self.after_rewrite and path.lower().endswith(".json") and previous != current:
            try:
                self.after_rewrite(path, previous, current, data.get("actions") or {})
            except Exception as exc:
                print(f"[Ornel] 수정해 사용한 뒤 정리 실패: {type(exc).__name__}: {exc}")

    @staticmethod
    def _atomic_write(path: str, text: str):
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", suffix=".tmp",
                prefix="_agent_write_", dir=folder, delete=False,
            ) as f:
                f.write(text)
                # 디스크에 실제로 밀어 넣은 뒤에 바꿔치기한다. **여기서 쓰는 것은
                # 사용자의 매크로 파일 자체와 매크로 카탈로그다** - 전원이 끊겼을 때
                # 빈 파일이 멀쩡한 매크로를 덮어쓴 채로 남으면 그 매크로는 사라진다.
                f.flush()
                os.fsync(f.fileno())
                temp_path = f.name
            window_utils.retry_locked(os.replace, temp_path, path)
            temp_path = None
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    def create(
        self, name: str, text: str, *, overwrite: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
        expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._workflow_lock:
            return self._create_unlocked(
                name, text, overwrite=overwrite, metadata=metadata,
                expected_fingerprint=expected_fingerprint)

    def _create_unlocked(
        self, name: str, text: str, *, overwrite: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
        expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        filename, path = self._path(name, default_ext=".ams")
        parse_warnings: List[str] = []
        checked_data = self._parse_script(text, parse_warnings)
        before = self._parse_raw(filename, self._read(filename)[2]) if overwrite and os.path.isfile(path) else None
        self._refuse_unknown_inputs(checked_data, before)
        checked = {"outline": self.script.outline_state(checked_data)}
        path_exists = os.path.exists(path)
        existing_metadata, normalized_metadata, metadata_to_validate = self._create_metadata(
            filename, path_exists, metadata, checked_data)
        # 입력 선언(4.0b): 본문이 정답이고 카탈로그는 파생값이다. 본문에 선언이 없는데 카탈로그
        # 규칙이 있으면(옛 방식) 손실 없을 때 본문 선언으로 옮긴다.
        catalog_schema = (metadata_to_validate or {}).get("input_schema") or {}
        checked_data, derived_schema, input_note = self._reconcile_inputs(
            checked_data, catalog_schema,
            strict=bool(metadata is not None and (metadata or {}).get("input_schema")))
        if derived_schema != catalog_schema:
            if normalized_metadata is None:
                normalized_metadata = self._normalize_metadata(filename, dict(existing_metadata or {}))
            normalized_metadata["input_schema"] = derived_schema
            metadata_to_validate = normalized_metadata
        if metadata_to_validate is not None:
            self._validate_metadata_against_data(metadata_to_validate, checked_data)
        # 저장 뒤 이 매크로가 실제로 쓸 입력 규칙(새로 받은 것 또는 이미 있던 것)으로 점검한다.
        checked["warnings"] = parse_warnings + self._check_state(
            checked_data, self._schema_input_names(metadata_to_validate))
        if before is None and self.source_masker is not None and has_masked_keys(checked_data):
            checked["warnings"].append(MASKED_COPY_NOTE)
        previous_raw = None
        if path_exists and not overwrite:
            raise WorkflowStoreError(
                "workflow_exists", f"같은 이름의 매크로가 이미 있습니다: {filename}", 409)
        if path_exists and overwrite:
            if not expected_fingerprint:
                raise WorkflowStoreError(
                    "fingerprint_required",
                    "기존 매크로를 교체하려면 최신 지문이 필요합니다.",
                )
            with open(path, "rb") as handle:
                previous_raw = handle.read()
                current_fingerprint = self._fingerprint_bytes(previous_raw)
            if expected_fingerprint != current_fingerprint:
                raise WorkflowStoreError(
                    "workflow_conflict",
                    "매크로가 조회 후 변경되었습니다. 다시 읽고 교체해 주세요.",
                    409,
                )
        restored = self._checked_edit(checked_data, before)
        # 받은 글(v1이든 v2든)을 그대로 쓰지 않고 v2 정식 모양으로 쓴다 - 주석은 옮겨 붙인다.
        try:
            output = self._restored_text(restored, lambda: checked_data, comments_from=text).rstrip() + "\n"
            if filename.lower().endswith(".json"):      # .json에 글(.ams)을 쓰면 다시 열리지 않는다
                output = json.dumps(restored, ensure_ascii=False, indent=2, default=str) + "\n"
        except WorkflowStoreError:
            raise
        except Exception as exc:
            raise WorkflowStoreError(
                "invalid_workflow", f"매크로를 저장할 글로 만들지 못했습니다: {exc}") from exc
        self._snapshot_before_write(path)
        self._atomic_write(path, output)
        if normalized_metadata is not None:
            try:
                self._save_normalized_metadata(normalized_metadata)
            except Exception as exc:
                # 파일과 카탈로그는 한 트랜잭션으로 쓸 수 없다. 두 번째 쓰기가
                # 실패하면 첫 번째만 남겨 "실패했는데 같은 이름이 이미 있음"이
                # 되지 않도록 새 파일을 없애거나 덮어쓰기 전 원문으로 되돌린다.
                try:
                    if previous_raw is None:
                        os.remove(path)
                    else:
                        self._atomic_write(path, previous_raw.decode("utf-8"))
                except Exception as rollback_exc:
                    raise WorkflowStoreError(
                        "metadata_save_failed",
                        "매크로 메타데이터 저장과 원문 복구가 모두 실패했습니다: "
                        f"{exc} (복구 오류: {rollback_exc})",
                    ) from exc
                raise
        with open(path, "rb") as f:
            fingerprint = self._fingerprint_bytes(f.read())
        result = {
            "status": "created" if not overwrite else "saved",
            "id": filename,
            "fingerprint": fingerprint,
            "outline": checked["outline"],
            "warnings": checked["warnings"],
        }
        if normalized_metadata is not None:
            result["metadata"] = normalized_metadata
        if input_note:
            result.update(input_note)
        return result

    def _create_metadata(self, filename: str, path_exists: bool, metadata: Optional[Dict[str, Any]],
                         data: Dict[str, Any]):
        """create가 쓸 메타데이터 셋: (있던 것, 새로 저장할 정규화본 또는 None, 검사·입력 맞추기에 쓸 것).
        저장(_create_unlocked)과 허락 창 미리보기(review_write)가 같이 쓴다 - 둘이 다른 입력 규칙으로 맞추면
        미리 본 모습과 저장된 모습이 갈라진다."""
        existing_metadata = self.metadata_for(filename) if path_exists else None
        if metadata is not None and existing_metadata:
            given = metadata.get("success_conditions")
            # 덮어쓸 때 안 적은 안전 설정·성공 조건은 지금 값 그대로 - 본문만 바꾸려다 '매번 확인'이 풀리지 않게.
            metadata = {**metadata, **{key: existing_metadata[key] for key in ("safety", "success_conditions")
                                       if metadata.get(key) is None and key in existing_metadata}}
            if given is None and metadata.get("success_conditions"):
                # 새 본문에서 없어진 조건은 이어받을 수 없다 - 빠진 이름은 metadata_safety_lowered가 승인 창에 보인다.
                names = {str(cond.get("name") or "") for cond in data.get("conditions") or [] if isinstance(cond, dict)}
                metadata["success_conditions"] = [n for n in metadata["success_conditions"] if n in names]
        normalized_metadata = (
            self._normalize_metadata(filename, metadata)
            if metadata is not None or not path_exists or existing_metadata is None
            else None
        )
        metadata_to_validate = normalized_metadata
        if metadata_to_validate is None and isinstance(existing_metadata, dict):
            metadata_to_validate = self._normalize_metadata(filename, existing_metadata)
        return existing_metadata, normalized_metadata, metadata_to_validate

    def _saved_shape(self, filename: str, data: Dict[str, Any], *, catalog_schema: Dict[str, Any],
                     comments_from: Optional[str] = None, fragment: Optional[str] = None,
                     as_ams: bool = True, before: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """이 data를 저장하면 디스크에 남을 모습을 **다시 읽은 것** - 실행기가 그 파일에서 읽을 것과 같다.

        저장은 입력 선언을 맞추고(_reconcile_inputs) 정식 글로 쓴다. 그 과정에서 비어 있던 설정이 기본값으로
        채워지므로, 해석만 한 data와 저장 뒤 다시 읽은 data는 동작이 같아도 글자가 다르다. 허락 전에 돌려 본
        실행의 확인 기록(backend/workflow_verifications.py)이 저장된 버전에 붙으려면 이 모습으로 돌려야 한다."""
        sent, data = data, self._checked_edit(data, before)
        data, _derived, _note = self._reconcile_inputs(data, catalog_schema or {}, strict=False)
        if not as_ams:
            return json.loads(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        try:
            output = self._restored_text(data, lambda: self._masked_change(before, sent)[1] if before else sent,
                                         comments_from=comments_from, fragment=fragment)
        except WorkflowStoreError:
            raise
        except Exception as exc:
            raise WorkflowStoreError(
                "invalid_workflow", f"매크로를 저장할 글로 만들지 못했습니다: {exc}") from exc
        return self._parse_script(output.rstrip() + "\n")

    def save_simple(
        self, name: str, steps: Any, *, inputs: Optional[Dict[str, Any]] = None,
        variables: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        overwrite: bool = False, expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compile compact agent steps, then use the normal .ams validation/save path."""
        started = time.perf_counter()
        compiled, script = self.compile_simple(
            name, steps, inputs=inputs, variables=variables, metadata=metadata)
        result = self.create(
            name, script, overwrite=overwrite, metadata=compiled["metadata"],
            expected_fingerprint=expected_fingerprint,
        )
        quality = compiled["quality"]
        quality["validation"] = "passed"
        result.update({
            "validated": True,
            "authoring_route": "simple_steps",
            "guide_calls_required": 0,
            "translation_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "quality": quality,
        })
        return result

    def compile_simple(
        self, name: str, steps: Any, *, inputs: Optional[Dict[str, Any]] = None,
        variables: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> tuple[Dict[str, Any], str]:
        """간단 단계 → (컴파일 결과, .ams 글). 저장하지 않는다(save_simple과 직접 승인 미리보기가 같이 쓴다)."""
        try:
            compiled = SimpleWorkflowCompiler(self.assets_dir).compile(
                name, steps, inputs=inputs, variables=variables, metadata=metadata)
        except SimpleWorkflowCompileError as exc:
            raise WorkflowStoreError(
                "invalid_simple_workflow", str(exc), 422, details=exc.errors) from exc
        try:
            script = self.script.generate_script(
                compiled["data"], assets_dir=self.assets_dir, include_preserve=False)
        except Exception as exc:
            raise WorkflowStoreError(
                "simple_workflow_translation_failed",
                f"간단 단계를 .ams로 번역하지 못했습니다: {exc}",
            ) from exc
        return compiled, script

    def review_write(
        self, name: str, *, text: Optional[str] = None, patch: Optional[str] = None,
        overwrite: bool = False, expected_fingerprint: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """AI가 쓰려는 결과를 **쓰지 않고** 미리 만든다(직접 승인 모드의 허락 창 - backend/agent_write_approvals.py).

        text를 주면 그 글로 만들거나 덮어쓴 모습, patch를 주면 지금 파일에 그 조각을 붙인 모습. 글이 틀렸으면
        여기서 바로 오류가 난다 - 틀린 요청은 사람에게 묻기 전에 AI에게 돌려보낸다.
        after는 **저장한 뒤 다시 읽은 모습**이다(_saved_shape) - 허락 전에 돌려 보는 실행이 저장될 것과 같은
        것을 돌리고, 그 확인 기록이 저장된 버전에 붙게. metadata는 text로 만들 때 create에 넘길 그것이다."""
        filename, path = self._path(name, default_ext=".ams" if text is not None else None)
        base = None
        if os.path.isfile(path):
            with open(path, "rb") as f:
                raw = f.read()
            if text is not None and not overwrite:
                raise WorkflowStoreError(
                    "workflow_exists", f"같은 이름의 매크로가 이미 있습니다: {filename}", 409)
            if not expected_fingerprint:
                raise WorkflowStoreError(
                    "fingerprint_required", "기존 매크로를 변경하려면 최신 지문이 필요합니다.")
            if expected_fingerprint != self._fingerprint_bytes(raw):
                raise WorkflowStoreError(
                    "workflow_conflict", "매크로가 조회한 뒤 변경되었습니다. 다시 읽고 요청해 주세요.", 409)
            try:
                base = (self._parse_script(raw.decode("utf-8-sig")) if filename.lower().endswith(".ams")
                        else json.loads(raw.decode("utf-8-sig")))
            except Exception:
                base = None if text is not None else self._parse_script(raw.decode("utf-8-sig"))
        if text is not None:
            existing, _new, to_validate = self._create_metadata(
                filename, os.path.isfile(path), metadata, self._parse_script(text))
            lowered = metadata_safety_lowered(existing or {}, to_validate or {})
            after = self._saved_shape(
                filename, self._parse_script(text),
                catalog_schema=(to_validate or {}).get("input_schema") or {}, comments_from=text, before=base)
            if to_validate is not None:
                self._validate_metadata_against_data(to_validate, after)    # 저장할 때와 같은 검사 - 틀린 요청은 묻기 전에 돌려보낸다
            success_conditions = list((to_validate or {}).get("success_conditions") or [])
        else:
            lowered = []
            if base is None:
                raise WorkflowStoreError("workflow_not_found", f"매크로를 찾을 수 없습니다: {filename}", 404)
            try:
                patched = self._call_script(self.script.patch_script, patch or "", base, assets_dir=self.assets_dir)
            except WorkflowStoreError:
                raise
            except Exception as exc:
                line = getattr(exc, "line_no", None)
                message = getattr(exc, "raw_message", None) or str(exc)
                if line:
                    message = f"{message} (줄 {line})"
                raise WorkflowStoreError("invalid_patch", message) from exc
            is_ams = filename.lower().endswith(".ams")
            catalog = self.metadata_for(filename) or {}
            after = self._saved_shape(
                filename, patched, catalog_schema=catalog.get("input_schema") or {},
                comments_from=raw.decode("utf-8-sig") if is_ams else None,
                fragment=patch if is_ams else None, as_ams=is_ams, before=base)
            success_conditions = list(catalog.get("success_conditions") or [])
        diff = self.script.diff_states(base, after) if isinstance(base, dict) else None
        if lowered:
            diff = dict(diff or {})
            diff["전역설정"] = [*(diff.get("전역설정") or []), *lowered]
        # 결과 조건: 저장된 뒤 이 매크로가 쓸 것(허락 전 시험 실행이 끝에 확인할 것).
        return {"id": filename, "exists": base is not None or os.path.isfile(path),
                "base": base, "after": after, "diff": diff, "success_conditions": success_conditions}

    def review_data(self, name: str, data: Dict[str, Any], *, expected_fingerprint: str) -> Dict[str, Any]:
        """review_write의 '다 만든 데이터' 판 - 조건 추가·녹화 확정처럼 조각 글이 아니라 데이터로 고치는 길(5차 점검 A1)."""
        filename, _path, raw = self._read(name)
        if not expected_fingerprint:
            raise WorkflowStoreError(
                "fingerprint_required", "저장 전에 최신 매크로 지문이 필요합니다.")
        if expected_fingerprint != self._fingerprint_bytes(raw):
            raise WorkflowStoreError(
                "workflow_conflict", "매크로가 조회한 뒤 변경되었습니다. 다시 읽고 요청해 주세요.", 409)
        is_ams = filename.lower().endswith(".ams")
        source = raw.decode("utf-8-sig")
        base = self._parse_script(source) if is_ams else json.loads(source)
        catalog = self.metadata_for(filename) or {}
        after = self._saved_shape(
            filename, data, catalog_schema=catalog.get("input_schema") or {},
            comments_from=source if is_ams else None, as_ams=is_ams, before=base)
        return {"id": filename, "exists": True, "base": base, "after": after,
                "diff": self.script.diff_states(base, after),
                "success_conditions": list(catalog.get("success_conditions") or [])}

    def _load_catalog_unlocked(self) -> Dict[str, Dict[str, Any]]:
        try:
            with open(self.catalog_path, "r", encoding="utf-8") as f:
                value = json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            raise WorkflowStoreError("catalog_read_failed", f"매크로 카탈로그를 읽을 수 없습니다: {exc}") from exc
        entries = value.get("workflows", value) if isinstance(value, dict) else {}
        if not isinstance(entries, dict):
            return {}
        # **담긴 것 하나하나까지 본다.** 바깥 모양만 확인하면 한 줄이 망가졌을 때
        # find()·resolve()가 글자에 .get을 부르며 죽는다(실측: AttributeError -> 500).
        # 그 둘은 AI가 매크로를 찾는 **유일한 길**이라, 한 줄 때문에 멀쩡한 매크로
        # 전부를 못 찾게 된다. metadata_for()는 같은 상황에서 이미 멀쩡히 동작했다.
        return {key: item for key, item in entries.items() if isinstance(item, dict)}

    def _save_catalog_unlocked(self, entries: Dict[str, Dict[str, Any]]):
        payload = json.dumps(
            {"version": 1, "workflows": entries}, ensure_ascii=False, indent=2, default=str)
        self._atomic_write(self.catalog_path, payload + "\n")

    @staticmethod
    def _normalize_input_schema(raw_schema: Any) -> Dict[str, Dict[str, Any]]:
        if raw_schema is None:
            return {}
        if not isinstance(raw_schema, dict):
            raise WorkflowStoreError(
                "invalid_metadata", "input_schema는 입력 이름을 키로 하는 객체여야 합니다.")

        normalized_schema: Dict[str, Dict[str, Any]] = {}
        # secret: 실행마다 받는 비밀 입력(4.0b). 값은 어디에도 저장하지 않아 기본값을 둘 수 없다.
        allowed_types = {"string", "number", "integer", "boolean", "date", "path", "secret"}
        for raw_name, raw_rule in raw_schema.items():
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise WorkflowStoreError(
                    "invalid_metadata", "input_schema의 입력 이름은 비어 있지 않은 문자열이어야 합니다.")
            if isinstance(raw_rule, str):
                rule = {"type": raw_rule}
            elif isinstance(raw_rule, dict):
                rule = dict(raw_rule)
            else:
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"input_schema.{raw_name} 규칙은 type 문자열 또는 객체여야 합니다.",
                )

            expected = rule.get("type", "string")
            if expected not in allowed_types:
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"input_schema.{raw_name}.type은 "
                    "string/text/number/integer/boolean/date/path/secret 중 하나여야 합니다.",
                )
            rule["type"] = expected
            if "required" in rule and not isinstance(rule["required"], bool):
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"input_schema.{raw_name}.required는 true 또는 false여야 합니다.",
                )

            choices = rule.get("enum")
            if choices is not None and not isinstance(choices, list):
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"input_schema.{raw_name}.enum은 허용값 배열이어야 합니다.",
                )
            if isinstance(choices, list):
                for index, choice in enumerate(choices):
                    if not SimpleWorkflowCompiler._matches_input_type(choice, expected):
                        raise WorkflowStoreError(
                            "invalid_metadata",
                            f"input_schema.{raw_name}.enum[{index}]은 "
                            f"선언한 {expected} 형식이어야 합니다.",
                        )

            if "default" in rule and expected == "secret":
                raise WorkflowStoreError(
                    "invalid_metadata", f"input_schema.{raw_name}: 비밀 입력에는 기본값을 둘 수 없습니다.")
            if "default" in rule:
                default = rule["default"]
                if not SimpleWorkflowCompiler._matches_input_type(default, expected):
                    raise WorkflowStoreError(
                        "invalid_metadata",
                        f"input_schema.{raw_name}.default는 "
                        f"선언한 {expected} 형식이어야 합니다.",
                    )
                if isinstance(choices, list) and choices and default not in choices:
                    raise WorkflowStoreError(
                        "invalid_metadata",
                        f"input_schema.{raw_name}.default는 enum 허용값 중 하나여야 합니다.",
                    )
            normalized_schema[raw_name] = rule
        return normalized_schema

    @staticmethod
    def _normalize_metadata(workflow_id: str, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        source = dict(metadata or {})
        allowed_fields = {
            "id", "name", "description", "aliases", "examples",
            "input_schema", "output_schema", "prerequisites", "ai_sections",
            "success_conditions", "safety", "updated_at",
        }
        unknown_fields = [key for key in source if key not in allowed_fields]
        if unknown_fields:
            names = ", ".join(str(key) for key in unknown_fields)
            raise WorkflowStoreError(
                "invalid_metadata", "알 수 없는 매크로 메타데이터 필드입니다: " + names)
        aliases_source = source.get("aliases")
        if aliases_source is None and "aliases" not in source:
            aliases_source = source.get("examples")

        def string_list(value: Any, field: str) -> list[str]:
            if value is None:
                return []
            if isinstance(value, str):
                value = [value]
            if not isinstance(value, list):
                raise WorkflowStoreError(
                    "invalid_metadata", f"{field}는 문자열 배열이어야 합니다.")
            result = []
            for index, item in enumerate(value):
                if not isinstance(item, str):
                    raise WorkflowStoreError(
                        "invalid_metadata",
                        f"{field}[{index}]은 문자열이어야 합니다.",
                    )
                if item.strip():
                    result.append(item.strip())
            return result

        aliases = string_list(aliases_source, "aliases")
        input_schema = AgentWorkflowStore._normalize_input_schema(
            source.get("input_schema"))
        output_schema = source.get("output_schema")
        if output_schema is None:
            output_schema = {}
        elif not isinstance(output_schema, dict):
            raise WorkflowStoreError(
                "invalid_metadata", "output_schema는 결과 이름을 키로 하는 객체여야 합니다.")
        raw_safety = source.get("safety")
        if raw_safety is None:
            safety = "normal"
        elif not isinstance(raw_safety, str):
            raise WorkflowStoreError(
                "invalid_metadata", "safety는 normal 또는 confirmation_required여야 합니다.")
        else:
            safety = raw_safety.strip()
            if safety not in {"normal", "confirmation_required"}:
                raise WorkflowStoreError(
                    "invalid_metadata", "safety는 normal 또는 confirmation_required여야 합니다.")
        success_conditions = string_list(
            source.get("success_conditions"), "success_conditions")
        return {
            "id": workflow_id,
            "name": str(source.get("name") or os.path.splitext(workflow_id)[0]).strip(),
            "description": str(source.get("description") or "").strip(),
            "aliases": aliases,
            "input_schema": input_schema,
            "output_schema": output_schema,
            "prerequisites": string_list(source.get("prerequisites"), "prerequisites"),
            "ai_sections": string_list(source.get("ai_sections"), "ai_sections"),
            "success_conditions": success_conditions,
            "safety": safety,
            "updated_at": time.time(),
        }

    @staticmethod
    def _validate_success_conditions(
        normalized: Dict[str, Any], outline: Dict[str, Any],
    ):
        if not normalized["success_conditions"]:
            return
        outline_conditions = outline.get("조건", []) if isinstance(outline, dict) else []
        by_name = {
            str(item.get("이름")): item.get("종류")
            for item in outline_conditions if isinstance(item, dict)
        }
        missing = [
            name for name in normalized["success_conditions"] if name not in by_name
        ]
        unsupported = [
            name for name in normalized["success_conditions"]
            if by_name.get(name) in ("agent", "signal")
        ]
        if missing:
            raise WorkflowStoreError(
                "invalid_success_condition",
                "존재하지 않는 성공 조건입니다: " + ", ".join(missing),
            )
        if unsupported:
            raise WorkflowStoreError(
                "invalid_success_condition",
                "AI 판단·프로그램 신호는 종료 성공 조건으로 사용할 수 없습니다: "
                + ", ".join(unsupported),
            )

    def _validate_metadata_against_data(
        self, normalized: Dict[str, Any], data: Dict[str, Any],
    ):
        self._validate_success_conditions(
            normalized, self.script.outline_state(data))
        variables = data.get("variables") or {}
        if not isinstance(variables, dict):
            raise WorkflowStoreError(
                "invalid_workflow", "매크로 변수 데이터는 객체여야 합니다.")
        variable_names = set(variables)
        for output_name, raw_rule in normalized["output_schema"].items():
            if isinstance(raw_rule, str):
                source = "variable"
                variable_name = raw_rule.strip()
            elif isinstance(raw_rule, dict):
                source = raw_rule.get("source", "variable")
                variable_name = raw_rule.get("variable") or output_name
            else:
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"output_schema.{output_name} 규칙은 변수 이름 문자열 또는 객체여야 합니다.",
                )
            if source != "variable":
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"output_schema.{output_name}.source는 variable만 지원합니다.",
                )
            if not isinstance(variable_name, str) or not variable_name.strip():
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"output_schema.{output_name}.variable은 변수 이름 문자열이어야 합니다.",
                )
            variable_name = variable_name.strip()
            if variable_name not in variable_names:
                raise WorkflowStoreError(
                    "invalid_metadata",
                    f"output_schema.{output_name}이 가리키는 결과 변수가 없습니다: {variable_name}",
                )

    def contract_problem(self, workflow_id: str, data: Dict[str, Any]) -> Optional[str]:
        """이 내용이 카탈로그에 적힌 AI 작업 계약(성공 확인 조건·결과 변수)을 깨는가 → 이유, 아니면 None.
        사람이 앱에서 저장할 때 쓴다(막지 않고 알린다, 3차 점검 D7). 등록되지 않은 매크로면 None."""
        try:
            self._validate_existing_metadata_against_data(workflow_id, data)
        except WorkflowStoreError as exc:
            return exc.message
        except Exception:
            return None
        return None

    def _validate_existing_metadata_against_data(
        self, workflow_id: str, data: Dict[str, Any],
    ):
        metadata = self.metadata_for(workflow_id)
        if metadata is None:
            return
        normalized = self._normalize_metadata(workflow_id, metadata)
        self._validate_metadata_against_data(normalized, data)

    def _save_normalized_metadata(self, normalized: Dict[str, Any]):
        with self._catalog_lock:
            entries = self._load_catalog_unlocked()
            entries[normalized["id"]] = normalized
            self._save_catalog_unlocked(entries)

    def set_metadata(self, workflow_id: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
        with self._workflow_lock:
            filename, path = self._path(workflow_id)
            if not os.path.isfile(path):
                raise WorkflowStoreError(
                    "workflow_not_found", f"매크로를 찾을 수 없습니다: {filename}", 404)
            normalized = self._normalize_metadata(filename, metadata)
            data = self.get_data(filename)["data"]
            if data.get("inputs"):
                # 본문에 선언이 있으면 input_schema는 파생값이다 - 같을 때만 받고, 늘 선언에서 다시 만든다.
                _data, derived, _note = self._reconcile_inputs(
                    data, (metadata or {}).get("input_schema") or {},
                    strict=bool((metadata or {}).get("input_schema")))
                normalized["input_schema"] = derived
            self._validate_metadata_against_data(normalized, data)
            self._save_normalized_metadata(normalized)
            return normalized

    def metadata_for(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        filename = self._canonical_name(self._safe_filename(workflow_id))
        with self._catalog_lock:
            value = self._load_catalog_unlocked().get(filename)
        return dict(value) if isinstance(value, dict) else None

    @staticmethod
    def _search_score(entry: Dict[str, Any], query: str) -> int:
        q = query.casefold().strip()
        if not q:
            return 1
        fields = [entry.get("id", ""), entry.get("name", ""), entry.get("description", "")]
        fields.extend(entry.get("aliases") or [])
        normalized = [str(value).casefold() for value in fields]
        if q in normalized:
            return 100
        if any(q in value or value in q for value in normalized if value):
            return 60
        q_tokens = {token for token in q.replace("_", " ").split() if token}
        hay_tokens = {token for value in normalized for token in value.replace("_", " ").split()}
        return 10 * len(q_tokens & hay_tokens)

    def find(self, query: str = "", limit: int = 10) -> Dict[str, Any]:
        with self._catalog_lock:
            entries = list(self._load_catalog_unlocked().values())
        ranked = []
        for entry in entries:
            if not os.path.isfile(os.path.join(self.saves_dir, entry.get("id", ""))):
                continue
            score = self._search_score(entry, query or "")
            if score > 0:
                item = dict(entry)
                item["match_score"] = score
                ranked.append(item)
        ranked.sort(key=lambda item: (item["match_score"], item.get("updated_at", 0)), reverse=True)
        result = ranked[:max(1, min(int(limit), 50))]
        return {"query": query or "", "workflows": result, "count": len(result)}

    def resolve(self, query: str) -> Dict[str, Any]:
        raw = str(query or "").strip()
        if raw:
            try:
                filename = self._canonical_name(self._safe_filename(raw))
                metadata = self.metadata_for(filename)
                if metadata and os.path.isfile(os.path.join(self.saves_dir, filename)):
                    return metadata
            except WorkflowStoreError:
                pass
        found = self.find(raw, 2)["workflows"]
        if not found:
            raise WorkflowStoreError("workflow_not_found", f"작업과 일치하는 매크로를 찾을 수 없습니다: {raw}", 404)
        if len(found) > 1 and found[0]["match_score"] == found[1]["match_score"]:
            raise WorkflowStoreError(
                "workflow_ambiguous", "비슷한 매크로가 여러 개입니다. 더 구체적인 이름을 사용해 주세요.", 409)
        result = dict(found[0])
        result.pop("match_score", None)
        return result

    @staticmethod
    def validate_inputs(metadata: Dict[str, Any], inputs: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        supplied = dict(inputs or {})
        schema = AgentWorkflowStore._normalize_input_schema(
            metadata.get("input_schema"))
        result = {}
        unknown = sorted(set(supplied) - set(schema))
        if unknown:
            raise WorkflowStoreError("unknown_inputs", "정의되지 않은 입력값입니다: " + ", ".join(unknown))
        for name, rule in schema.items():
            if name in supplied:
                value = supplied[name]
            elif "default" in rule:
                value = rule["default"]
            elif rule.get("required", False):
                raise WorkflowStoreError("missing_input", f"필수 입력값이 없습니다: {name}")
            else:
                continue
            expected = rule.get("type", "string")
            if not SimpleWorkflowCompiler._matches_input_type(value, expected):
                raise WorkflowStoreError("invalid_input_type", f"입력 '{name}'은(는) {expected} 형식이어야 합니다.")
            if rule.get("enum") and value not in rule["enum"]:
                raise WorkflowStoreError("invalid_input_value", f"입력 '{name}'의 허용값: {rule['enum']}")
            result[name] = value
        return result

    def patch(
        self, name: str, patch_text: str, *, expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not expected_fingerprint:
            raise WorkflowStoreError(
                "fingerprint_required", "패치 전에 최신 매크로 지문이 필요합니다.")
        with self._workflow_lock:
            return self._patch_unlocked(
                name, patch_text, expected_fingerprint=expected_fingerprint)

    def _patch_unlocked(
        self, name: str, patch_text: str, *, expected_fingerprint: str,
    ) -> Dict[str, Any]:
        filename, path, raw = self._read(name)
        current_fingerprint = self._fingerprint_bytes(raw)
        if expected_fingerprint and expected_fingerprint != current_fingerprint:
            raise WorkflowStoreError(
                "workflow_conflict", "매크로가 조회한 뒤 변경되었습니다. 다시 읽고 수정해 주세요.", 409)
        try:
            if filename.lower().endswith(".ams"):
                base = self._parse_script(raw.decode("utf-8-sig"))
            else:
                base = json.loads(raw.decode("utf-8-sig"))
            patch_warnings: List[str] = []
            data = self._call_script(
                self.script.patch_script, patch_text, base, assets_dir=self.assets_dir,
                warnings=patch_warnings)
            catalog = self.metadata_for(filename) or {}
            data, derived_schema, input_note = self._reconcile_inputs(
                data, catalog.get("input_schema") or {}, strict=False)
            warnings = self._hide(patch_warnings + self._check_state(data, self.runtime_input_names(filename)))
            outline = self.script.outline_state(self._masked_state(data))       # 고치지 않은 액션의 값도 나온다
            sent, data = data, self._checked_edit(data, base)
            if filename.lower().endswith(".ams"):
                # 조각이 고친 블록만 바뀐다(같은 상태는 같은 글이 되므로). 원문과 조각의 주석은 옮겨 붙인다.
                output = self._restored_text(data, lambda: self._masked_change(base, sent)[1],
                                             comments_from=raw.decode("utf-8-sig"), fragment=patch_text)
            else:
                output = json.dumps(data, ensure_ascii=False, indent=2, default=str)
        except WorkflowStoreError:
            raise
        except Exception as exc:
            line = getattr(exc, "line_no", None)
            message = getattr(exc, "raw_message", None) or str(exc)
            if line:
                message = f"{message} (줄 {line})"
            raise WorkflowStoreError("invalid_patch", message) from exc
        self._validate_existing_metadata_against_data(filename, data)
        self._snapshot_before_write(path)
        self._atomic_write(path, output.rstrip() + "\n")
        self._sync_catalog_inputs(filename, catalog, derived_schema)
        with open(path, "rb") as f:
            fingerprint = self._fingerprint_bytes(f.read())
        self._notify_rewrite(path, current_fingerprint, fingerprint, data)
        result = {
            "status": "patched", "id": filename, "fingerprint": fingerprint,
            "outline": outline, "warnings": warnings,
        }
        if input_note:
            result.update(input_note)
        return result

    def preview_patch(
        self, name: str, patch_text: str, *, expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        filename, _path, raw = self._read(name)
        current_fingerprint = self._fingerprint_bytes(raw)
        if expected_fingerprint and expected_fingerprint != current_fingerprint:
            raise WorkflowStoreError(
                "workflow_conflict", "매크로가 조회 후 변경되었습니다. 다시 읽고 수정해 주세요.", 409)
        try:
            if filename.lower().endswith(".ams"):
                base = self._parse_script(raw.decode("utf-8-sig"))
            else:
                base = json.loads(raw.decode("utf-8-sig"))
            patch_warnings: List[str] = []
            data, errors = self._call_script(
                self.script.patch_script, patch_text, base, assets_dir=self.assets_dir,
                collect_errors=True, warnings=patch_warnings)
            warnings = self._hide(patch_warnings + self._check_state(data, self.runtime_input_names(filename)))
            shown_base, shown = self._masked_change(base, data)
            if shown_base != base:
                warnings.append(_MASKED_NOTE)
            summary = self.script.diff_states(shown_base, shown)
        except WorkflowStoreError:
            raise
        except Exception as exc:
            line = getattr(exc, "line_no", None)
            message = getattr(exc, "raw_message", None) or str(exc)
            if line:
                message = f"{message} (줄 {line})"
            raise WorkflowStoreError("invalid_patch", message) from exc
        if not errors:
            self._checked_edit(data, base)
            self._validate_existing_metadata_against_data(filename, data)
        return {
            "status": "preview",
            "id": filename,
            "fingerprint": current_fingerprint,
            "valid": not errors,
            "errors": errors,
            "summary": summary,
            "warnings": warnings,
            "outline": self.script.outline_state(shown),
        }
