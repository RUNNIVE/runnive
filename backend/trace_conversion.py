# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 성공한 GUI 작업 기록(Trace IR) -> 검토 가능한 Ornel 간단 단계 (Phase 3 시제품).

여기서 하는 일은 **고르기**뿐이다. 실행 의미는 새로 만들지 않는다:
  - 브라우저 의미 대상은 관리형 browser 단계(hybrid trace와 같은 표현)
  - 창 기준 좌표는 사이클 창 바인딩 + relative 클릭(in_window 단계)
  - 번호로 고른 데스크톱 요소(Codex element_index)는 접근성 줄의 종류·이름으로 찾는 in_window 안의
    click_element / set_element_value(ui_elements). 신원이 기록에 없으면 좌표로 바꾸지 않고 해결 불가
  - 그 밖의 좌표는 원래 화면 좌표 그대로(click)
  - 입력값은 ${입력} 또는 ${비밀:이름} 참조. 원래 글자는 어디에도 쓰지 않는다
그 다음은 기존 SimpleWorkflowCompiler -> Script v2 -> AgentWorkflowStore 검증·저장이 맡는다.

변환기는 IR의 칸(프레임 종류, 좌표 변환 상태, 창 근거, 요소 locator)만 보고 판단한다.
**어느 AI가 남긴 기록인지(source.family)로 갈라지지 않는다** - 제공자마다 다른 것은
어댑터가 IR을 만들 때 끝나야 한다.

행동마다 상태가 하나씩 붙는다:
  auto       자동 확정 - 근거가 기록 안에 있다
  review     사용자 검토 필요 - 근거가 기록 밖(외부 보정, 취약한 CSS, 비밀값 등록)
  original   원본 좌표 유지 - 더 나은 근거가 없어 검증된 원래 화면 좌표로 재생한다
  unresolved 해결 불가 - Ornel로 옮길 표현이 없다. 좌표로 몰래 바꾸지 않는다
  removed    재생할 동작이 아님 - 권한 요청, 새 페이지 열기 같은 준비 단계
review·unresolved는 결정(decisions)을 받기 전에는 저장을 막는다.

Trace의 근거·출처·신뢰도는 .ams에 넣지 않는다. session_record()가 따로 만든다.

4.3(AI Computer Use 승격)에서 더한 것 - 모두 기존 Ornel 단계로만 옮긴다:
  - 스크롤·드래그(간단 단계 scroll/drag), 앱 열기(경로를 사람이 정할 때만 launch)
  - 밖 도구(context): 읽기만 하는 도구·명령은 removed. 명령은 AI가 쓴 **그 셸로**, 파일 고치기는 파일 단계로 -
    사람이 내용을 보고 고르면(command_sha 일치) 옮긴다. 되돌릴 수 없어 보이면 앞에 사람 확인을 넣는다(outside.py)
  - 판단 결정(judge): 동작 앞에 4.0c AI 판단 단계(agent_decision). 판단 값을 쓰는 것은 브라우저 대상·입력 글자뿐
  - 입력 값 저장(literal): 사람이 칸마다 고를 때만 원래 글자를 단계에 넣는다. 비밀값은 막는다
  - 실측 창 보정(calibration.measured): 근거가 기록 밖이지만 이 PC에서 잰 것이라 auto
  - 사람 개입 표지(human.marker): 무시(drop) 또는 사람 확인 판단 단계
  - 시작 주소(start_url): 브라우저 의미 대상 단계 앞에 기존 관리형 browser goto를 놓는다. 기록 안에 페이지
    이동이 없을 때 사람이 검토에서 정한다(관리형 브라우저는 빈 페이지에서 시작한다)
  - AI에게 다시 시키기(use=reask): 사람이 시킬 글을 보고 고른 동작 자리에 🤖 AI에게 일 시키기(ai_task) 단계를 놓는다.
    같은 검토 단계의 나머지 동작은 검토가 빼기로 넘긴다(computer_use/reask.py)
"""

from __future__ import annotations

import copy
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import ui_elements
from .computer_use import outside, reask, replay
from .computer_use.ir.model import typed_field
from .computer_use.ir.model import SECRET_HINT as _SECRET_HINT      # 비밀값으로 볼 입력칸 맥락 - 기본값으로도 남기지 않는다

CONVERTER_VERSION = "trace-convert/0.7"          # 0.7: 앱마다 잰 창 크기, 했는지 모르는 갈림길  0.6: AI에게 다시 시키기(reask → ai_task)
# 0.5: 명령(네 셸)·파일 고치기를 그대로
# 0.3: start_url 결정  0.4: 키 반복·누르고 있기, 스크롤·끌기의 보조키

AUTO, REVIEW, ORIGINAL, UNRESOLVED, REMOVED = "auto", "review", "original", "unresolved", "removed"

_SEMANTIC_BY = {"role", "label", "placeholder", "test_id", "text"}
_FRAGILE_BY = {"css"}
_MODIFIERS = {"ctrl", "shift", "alt"}
_BUTTONS = {"left", "right", "middle"}
_NAME_UNSAFE = re.compile(r"[{}$\s:]+")
# 이 시간 간격 원인은 재생할 대기가 아니다(모델 생각 시간, 권한 대기, 도구 왕복).
_NEVER_WAIT = {"agent_latency", "permission_wait", "tool_overhead", "network", "script_gap"}
_JUDGE_EXECUTORS = {"agent": None, "human": ["human"]}
CHORD_SETTLE_SECONDS = 2.5
DOUBT = "AI가 조건에 따라 한 동작이라, 실제로 했는지 기록만으로 알 수 없습니다. 이 동작이 필요한지 확인하세요."
# 표준 대화 상자의 제목 표시줄 높이(배율 100% 기준. 실측 125%에서 38). 앱 창의 보정값은 쓰지 않는다 -
# Windows 11 메모장은 제목 표시줄이 0으로 재지지만 그 위에 뜬 저장 창에는 제목 표시줄이 있다.
DIALOG_CAPTION_PX = 30.4


class TraceConversionError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


_digest = replay.digest_of


def _process_name(app: Any) -> str:
    text = str(app or "")
    if text.startswith("process:"):
        text = text[len("process:"):]
    return os.path.basename(text.replace("\\", "/")) if text else ""


def _known_key(key: str) -> bool:
    try:
        import keyboard
    except ImportError:
        return True
    try:
        keyboard.key_to_scan_codes(key)
        return True
    except ValueError:
        return False


def _param_name(raw: str) -> str:
    name = _NAME_UNSAFE.sub("_", str(raw or "").strip()).strip("_")
    return name[:30]


def _field_names(event: Dict[str, Any]) -> Tuple[str, str]:
    """(요소 종류, 칸을 가리키는 이름들) - 비밀번호 칸인지 가늠하는 데만 쓴다."""
    target = event.get("target") or {}
    spot = {**(target.get("element") or {}), **(target.get("desktop_element") or {})}
    return str(spot.get("role") or ""), " ".join(str(x) for x in (event.get("target_name"), *spot.values()) if x)


class _Converter:
    def __init__(self, ir: Dict[str, Any], decisions: Dict[str, Any],
                 window_calibration: Optional[Dict[str, Any]], secret_mode: str = "vault",
                 app_calibrations: Optional[Dict[str, Any]] = None):
        # 비밀값을 어디서 받나: "vault"(보안 키 보관함 ${비밀:이름}, Phase 3) | "input"(매크로의
        # secret 입력 선언, 4.0b - 실행할 때 받고 .ams에는 선언만 남는다).
        self.secret_mode = secret_mode
        if not isinstance(ir, dict) or not isinstance(ir.get("events"), list):
            raise TraceConversionError("invalid_ir", "Trace IR에는 events 목록이 필요합니다.")
        self.ir = ir
        self.frames = ir.get("frames") or {}
        self.decisions = dict(decisions or {})
        self.default_calibration = window_calibration
        self.app_calibrations = app_calibrations or {}      # 앱(실행 파일) 이름 → 잰 값. 앱마다 제목 표시줄 높이가 다르다
        self.rows: List[Dict[str, Any]] = []
        self.steps: List[Dict[str, Any]] = []
        self.inputs: Dict[str, Dict[str, Any]] = {}
        self.parameters: Dict[str, Dict[str, Any]] = {}
        self.credentials: Dict[str, Dict[str, Any]] = {}
        self.warnings: List[str] = []
        self.fragile: List[Dict[str, Any]] = []
        self._window_block: Optional[Dict[str, Any]] = None   # 지금 열린 in_window 단계
        self._dialog_block: Optional[Dict[str, Any]] = None   # 그중 대화 상자를 누른 단계
        self._last_window: Optional[Dict[str, str]] = None    # 방금 다룬 창(판단 사진의 범위)
        self._text_inputs = 0
        self._targets_by_param: Dict[str, str] = {}
        self._used_decisions = set()
        self._judgments = 0
        events = [e for e in ir["events"] if isinstance(e, dict)]
        self.events = sorted(events, key=lambda e: (e.get("seq", 0), str(e.get("id"))))
        ids = [e.get("id") for e in self.events]
        if len(set(ids)) != len(ids):
            raise TraceConversionError("invalid_ir", "Trace IR 사건 id가 겹칩니다.")
        self._by_id = {e["id"]: e for e in self.events}
        self._current: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ 결정
    def _decision(self, event_id: str) -> Optional[Dict[str, Any]]:
        value = self.decisions.get(event_id)
        if value is None:
            return None
        if not isinstance(value, dict):
            raise TraceConversionError("invalid_decision", f"{event_id}의 결정은 객체여야 합니다.")
        self._used_decisions.add(event_id)
        return value

    # ------------------------------------------------------------------ 단계 놓기
    def _close_window(self):
        self._window_block = None

    def _emit(self, step: Dict[str, Any], *, window: Optional[Dict[str, str]] = None,
              focus_follows: bool = False) -> str:
        """단계 하나를 놓고 그 위치("3" 또는 "2.1")를 돌려준다.

        창 기준 동작은 같은 창의 in_window 단계로 모은다. 포커스에 기대는 동작(글자·키·대기)은
        바로 앞이 창 단계면 그 안에 둔다 - 포커스가 그 창에 있기 때문이다."""
        if step.get("do") != "wait" and "name" not in step:
            step["name"] = self._step_name(step)
        if window is not None:
            self._last_window = window
            block = self._window_block
            if block is None or block["window"] != window:
                block = {"do": "in_window", "window": dict(window), "steps": []}
                self.steps.append(block)
                self._window_block = block
            block["steps"].append(step)
            return f"{len(self.steps) - 1}.{len(block['steps']) - 1}"
        if focus_follows and self._window_block is not None:
            self._window_block["steps"].append(step)
            return f"{len(self.steps) - 1}.{len(self._window_block['steps']) - 1}"
        self._close_window()
        self.steps.append(step)
        return str(len(self.steps) - 1)

    def _step_name(self, step: Dict[str, Any]) -> str:
        """단계 이름은 단계 자신(동작·대상·입력 이름)으로만 짓는다. AI가 기록에 남긴 동작 설명은 실행 객체에
        넣지 않는다 - 원본 기록의 글이고, 만든 매크로는 원본 기록 없이 돈다."""
        do, op = step.get("do"), step.get("op")
        if do == "browser":
            if op == "goto":
                return "시작 페이지 열기"
            if op == "wait_for":
                return f"'{step.get('target')}' 나타날 때까지"
            if op == "fill":
                return f"'{step.get('target')}' 칸 채우기"
            return f"'{step.get('target')}' 클릭"
        if do == "type":
            match = re.search(r"\$\{(?:비밀:)?([^{}]+)\}", str(step.get("text") or ""))
            return f"'{match.group(1)}' 입력" if match else "텍스트 입력"
        if do == "key":
            times = f" {step['repeat']}번" if step.get("repeat") else ""
            return "+".join(list(step.get("modifiers") or []) + [str(step.get("key"))]) + " 키" + times
        if do == "click":
            return "창 기준 클릭" if step.get("relative") else "원래 좌표 클릭"
        if do == "click_image":
            return "확인한 이미지 클릭"
        if do == "click_element":
            return ui_elements.describe(step.get("element") or {}) + " 클릭"
        if do == "set_element_value":
            return ui_elements.describe(step.get("element") or {}) + " 값 입력"
        return str(do)

    # ------------------------------------------------------------------ 기록 줄
    def _row(self, event: Dict[str, Any], status: str, reason: str, *,
             chosen: Optional[str] = None, step: Optional[str] = None,
             decision: Optional[Dict[str, Any]] = None, blocking: bool = False,
             fallback: Optional[Dict[str, Any]] = None, extra: Optional[Dict[str, Any]] = None):
        row = {
            "event": event.get("id"), "class": event.get("class"), "kind": event.get("kind"),
            "status": status, "reason": reason, "chosen": chosen,
            "outcome": "included" if step is not None else "excluded",
            "step": step, "blocking": blocking,
            "decision": copy.deepcopy(decision) if decision else None,
            "fallback": fallback if fallback is not None else self._fallback(event),
        }
        row["replay"] = replay.class_of(event, status, step is not None, bool(decision and decision.get("drop")))
        if extra:
            row.update(extra)
        self.rows.append(row)
        return row

    @staticmethod
    def _fallback(event: Dict[str, Any]) -> Dict[str, Any]:
        """원래 기록이 가리킨 대상 - 어떤 변환을 골랐든 늘 남긴다(글자 값은 빼고)."""
        target = copy.deepcopy(event.get("target") or {})
        out = {"target": target} if target else {}
        for key in ("button", "count", "modifiers", "chord", "direction", "amount", "mode", "api", "repeat", "hold"):
            if event.get(key) is not None:
                out[key] = event[key]
        return out

    # ------------------------------------------------------------------ 대상 해석
    def _browser_target(self, element: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        by = element.get("by")
        if by not in _SEMANTIC_BY | _FRAGILE_BY:
            return None, f"브라우저 대상 방식 '{by}'은 RUNNIVE 관리형 브라우저에 없습니다."
        value = element.get("name") if by == "role" else element.get("value")
        if by == "role" and not element.get("role"):
            return None, "role 대상에 역할 이름이 없습니다."
        if not value:
            return None, "브라우저 대상 이름이 비어 있습니다."
        spec = {"do": "browser", "backend": "managed", "by": by, "target": str(value)}
        if by == "role":
            spec["role"] = str(element["role"])
        return spec, None

    def _window_of(self, event: Dict[str, Any]) -> Optional[Dict[str, str]]:
        window = (event.get("target") or {}).get("window") or {}
        title = str(window.get("title") or "").strip()
        if not title:
            return None
        return {"title": title, "process": _process_name(window.get("app"))}

    @property
    def calibration(self) -> Optional[Dict[str, Any]]:
        """지금 옮기는 동작의 앱 창을 잰 값. 재지 않은 앱이면 추정값(확인 필요)."""
        return self.app_calibrations.get((self._current or {}).get("window_app")) or self.default_calibration

    def _window_point(self, point: Dict[str, Any], frame: Dict[str, Any]):
        """창 캡처 위의 점 -> 창 클라이언트 기준 좌표. (좌표, 상태, 근거)"""
        to_client = frame.get("to_client") or {}
        x, y = float(point["x"]), float(point["y"])
        if to_client.get("status") == "known":
            return ([round(x * to_client["scale_x"] + to_client.get("offset_x", 0)),
                     round(y * to_client["scale_y"] + to_client.get("offset_y", 0))],
                    AUTO, "기록 안의 창 좌표 변환")
        if self.calibration:
            c = self.calibration
            scale = float(c["scale"])
            at = [round(x * scale - float(c.get("border_px", 0))), round(y * scale - float(c.get("caption_px", 0)))]
            if at[0] < 0 or at[1] < 0:
                # 창 안쪽(클라이언트) 밖 - 제목 표시줄·테두리를 누른 것이다. 보정이 맞아도 확인이 필요하다.
                return at, REVIEW, "창 안쪽 밖(제목 표시줄·테두리) 좌표입니다: " + str(c.get("basis") or "")
            if c.get("measured"):
                # 이 PC에서 지금 그 창을 재서 얻은 배율·제목 표시줄 - 추측이 아니다.
                return at, AUTO, "실측 창 보정: " + str(c.get("basis") or "")
            return (at, REVIEW, "외부 보정으로 추론한 창 배율·제목 표시줄: " + str(c.get("basis") or "설명 없음"))
        return None, UNRESOLVED, "창 캡처 좌표를 창 안 좌표로 변경할 근거(배율·제목 표시줄 높이)가 기록에 없습니다."

    def _desktop_point(self, point: Dict[str, Any], frame: Dict[str, Any]):
        to_desktop = frame.get("to_desktop") or {}
        status = to_desktop.get("status")
        if status not in {"identity", "known", "inferred"}:
            return None, None
        x = round(float(point["x"]) * float(to_desktop.get("scale_x", 1)) + float(to_desktop.get("offset_x", 0)))
        y = round(float(point["y"]) * float(to_desktop.get("scale_y", 1)) + float(to_desktop.get("offset_y", 0)))
        return [x, y], status

    # ------------------------------------------------------------------ 사건별
    def _decided_include(self, event, status, reason, decision, spec, chosen, *, window=None,
                         focus_follows=False, extra=None):
        """review 행동: accept면 넣고, drop이면 빼고, 아무 결정도 없으면 넣되 저장을 막는다."""
        if decision and decision.get("drop"):
            return self._row(event, status, reason + " (검토: 제외)", chosen=chosen,
                             decision=decision, extra=extra)
        accepted = bool(decision and decision.get("accept"))
        step = self._emit(spec, window=window, focus_follows=focus_follows)
        return self._row(event, status, reason, chosen=chosen, step=step, decision=decision,
                         blocking=not accepted, extra=extra)

    def _unresolved(self, event, reason, decision):
        if decision and set(decision) - {"judge", "dialog_title", "check_file"}:
            if decision.get("drop"):
                return self._row(event, UNRESOLVED, reason + " (검토: 제외)", decision=decision)
            if decision.get("use") == "image":
                return self._verified_image(event, reason, decision)
            if decision.get("use") == "goto":
                return self._goto(event, reason, decision)
            if decision.get("use") == "launch" and event.get("kind") == "app.launch":
                return self._launch(event, reason, decision)
            raise TraceConversionError(
                "invalid_decision", f"{event['id']}은 해결할 수 없는 행동입니다. drop, 검증된 image, "
                "또는 페이지 준비라면 goto만 선택할 수 있습니다.")
        return self._row(event, UNRESOLVED, reason, blocking=True)

    def _verified_image(self, event, reason, decision):
        if event.get("kind") != "pointer.click":
            raise TraceConversionError("invalid_decision", "이미지로 변경할 수 있는 것은 클릭뿐입니다.")
        if decision.get("verified_on_screen") is not True or not decision.get("image"):
            raise TraceConversionError(
                "unverified_image",
                f"{event['id']}: 이미지 대상은 실제 화면에서 다시 확인한 것만 사용합니다(verified_on_screen=true).")
        spec = {"do": "click_image", "image": str(decision["image"])}
        step = self._emit(spec)
        return self._row(event, UNRESOLVED, reason + " -> 검토에서 실제 화면으로 확인한 이미지",
                         chosen="verified_image", step=step, decision=decision)

    def _launch(self, event, reason, decision):
        path = str(decision.get("path") or "").strip()
        if not path:
            raise TraceConversionError("invalid_decision", "launch에는 실행할 프로그램 경로가 필요합니다.")
        step = self._emit({"do": "launch", "path": path})
        return self._row(event, UNRESOLVED, reason + " -> 검토에서 실행 경로를 지정", chosen="launch",
                         step=step, decision=decision)

    def _outside(self, event, decision):
        """AI가 돌린 명령·파일 고치기. 사람이 내용을 보고 고르면 같은 셸·같은 내용의 단계가 된다(규칙은 outside.py)."""
        what = "명령" if event.get("command") else "파일 수정"
        reason = f"AI가 한 {what}입니다. 내용을 보고 선택하면 그대로 다시 합니다."
        if not decision or not decision.get("command_sha"):
            if decision and decision.get("drop"):
                return self._row(event, REVIEW, reason + " (검토: 제외)", decision=decision)
            return self._row(event, REVIEW, reason, blocking=True, extra={"replay": replay.EXACT})
        if decision["command_sha"] != outside.digest(event):
            # 사람이 본 내용과 지금 옮길 내용이 같아야 한다(원본이 바뀌었거나 다른 명령).
            raise TraceConversionError("command_changed", "검토한 내용과 기록의 내용이 다릅니다. 다시 확인하세요.")
        for spec in outside.steps(event):
            step = self._emit(spec)
            self._judgments += int(spec["do"] == "agent_decision")
        return self._row(event, REVIEW, f"내용을 확인한 {what}", chosen="shell" if event.get("command") else "file",
                         step=step, decision=decision)

    def _reask(self, event):
        """AI에게 다시 시키기 - 사람이 시킬 글을 보고 고른 자리. 그 동작이 무엇이었든 ai_task 단계 하나가 된다."""
        decision = self._decision(event["id"])
        chosen = decision.get("reask") if isinstance(decision, dict) else None
        if set(decision) - {"use", "reask"} or not isinstance(chosen, dict) or \
                not all(chosen.get(k) for k in ("text", "ai", "folder")):
            raise TraceConversionError("invalid_decision", f"{event['id']}: 다시 요청에는 글·AI·폴더가 필요하고 다른 결정과 함께 사용할 수 없습니다.")
        self._close_window()
        step = self._emit(reask.step_spec(chosen))
        return self._row(event, REVIEW, "AI에게 다시 요청할 일 - 사용자가 요청 내용을 보고 선택했습니다", chosen="reask",
                         step=step, decision=decision, extra={"replay": replay.REASK})

    def _goto(self, event, reason, decision):
        url = str(decision.get("url") or "").strip()
        if not re.match(r"^https?://", url):
            raise TraceConversionError("invalid_decision", "goto에는 http/https 주소가 필요합니다.")
        step = self._emit({"do": "browser", "backend": "managed", "op": "goto", "url": url})
        return self._row(event, UNRESOLVED, reason + " -> 검토에서 시작 주소를 지정",
                         chosen="browser_goto", step=step, decision=decision)

    def _control(self, event):
        decision = self._decision(event["id"])
        kind, api = event.get("kind"), event.get("api")
        if kind == "tidy":
            return self._row(event, REMOVED, event["reason"])
        if kind == "access.request":
            return self._row(event, REMOVED, "AI 도구의 권한 요청(사용자 승인 대기)이라 재생할 동작이 아닙니다.")
        if kind == "page.setup" and api == "newPage":
            return self._row(event, REMOVED, "관리형 브라우저가 페이지를 스스로 엽니다.")
        if kind == "page.setup" and api == "goto" and event.get("url"):
            step = self._emit({"do": "browser", "backend": "managed", "op": "goto",
                               "url": str(event["url"])})
            return self._row(event, AUTO, "기록된 페이지 이동", chosen="browser_goto", step=step)
        if kind == "app.launch":
            return self._unresolved(
                event, f"앱 '{event.get('app') or '?'}'을 연 기록에는 실행 경로가 없습니다. 경로를 정하거나, "
                "이미 열려 있다고 보고 제외하세요.", decision)
        if kind == "human.marker":
            if decision and decision.get("drop"):
                return self._row(event, REMOVED, "사용자 개입 추정 위치 - 검토에서 무시하기로 함", decision=decision)
            if decision and (decision.get("judge") or {}).get("as") == "human":
                return self._row(event, REVIEW, "사용자 개입 추정 위치 - 사용자 확인 단계로", decision=decision,
                                 chosen="human_check", step=self._last_step)
            return self._row(event, UNRESOLVED, "AI 동작 없이 화면이 변경됐거나 사용자를 기다린 위치입니다. "
                             "사용자가 한 일은 기록에 없습니다.", decision=decision, blocking=True)
        if kind == "ask_user":
            return self._row(event, REMOVED, "AI가 사용자에게 질문한 것이라 재생할 동작이 아닙니다. 답에 따라 한 일은 뒤에 따로 있습니다.")
        if kind == "page.setup" and api == "setContent":
            return self._unresolved(
                event, "주소 없이 페이지 내용을 코드로 추가했습니다. 재생할 주소가 기록에 없습니다.", decision)
        return self._unresolved(event, f"알 수 없는 준비 동작입니다: {kind}/{api}", decision)

    def _click(self, event):
        decision = self._decision(event["id"])
        target = event.get("target") or {}
        button = event.get("button") or "left"
        if event.get("modifiers"):
            return self._unresolved(event, "누르는 방식(보조키 등)을 기록에서 알 수 없습니다." if event["modifiers"] == "?"
                                    else "보조키를 누른 채 하는 클릭은 간단 단계에 없습니다.", decision)
        count = event.get("count") or 1
        if count not in (1, 2):
            return self._unresolved(event, f"{count}번 연달아 누르기는 간단 단계에 없습니다.", decision)
        if count == 2 and (button != "left" or target.get("element")):
            return self._unresolved(event, "더블클릭은 화면 좌표의 왼쪽 버튼만 다시 할 수 있습니다.", decision)
        if button not in _BUTTONS:
            return self._unresolved(event, f"알 수 없는 마우스 버튼입니다: {button}", decision)

        if target.get("ax_wanted"):
            return self._element_click(event, target, button, count, decision)

        element = target.get("element")
        if element:
            spec, why = self._browser_target(element)
            if spec is None:
                return self._unresolved(event, why, decision)
            if button != "left":
                return self._unresolved(event, "관리형 브라우저는 왼쪽 클릭만 합니다.", decision)
            spec["op"] = "click"
            return self._browser_step(event, spec, element, decision)

        point = target.get("point")
        frame = self.frames.get((point or {}).get("frame")) or {}
        if not point and target.get("dialog_point"):
            return self._dialog_click(event, target["dialog_point"], decision)
        if not point:
            return self._unresolved(event, "누른 대상도 좌표도 기록에 없습니다.", decision)
        window = self._window_of(event)
        if window and frame.get("kind") == "window_screenshot":
            at, status, basis = self._window_point(point, frame)
            if at is None:
                return self._unresolved(event, basis, decision)
            spec = {"do": "click", "at": at, "relative": True}
            if button != "left":
                spec["button"] = button
            if count == 2:
                spec["double"] = True
            extra = {"window": window, "source_point": [point["x"], point["y"]], "basis": basis}
            if status == AUTO:
                step = self._emit(spec, window=window)
                return self._row(event, AUTO, "창 기준 좌표(" + basis + ")", chosen="window_relative",
                                 step=step, extra=extra)
            return self._decided_include(event, REVIEW, "창 기준 좌표(" + basis + ")", decision, spec,
                                         "window_relative", window=window, extra=extra)
        at, transform = self._desktop_point(point, frame)
        if at is None:
            if frame.get("kind") == "page_viewport_css":
                why = "페이지 안 좌표 클릭입니다. 관리형 브라우저에는 좌표 클릭이 없고, 대상 요소도 기록에 없습니다."
            else:
                why = "이 좌표를 화면 좌표로 변경할 근거가 기록에 없습니다."
            return self._unresolved(event, why, decision)
        spec = {"do": "click", "at": at}
        if button != "left":
            spec["button"] = button
        if count == 2:
            spec["double"] = True
        reason = "더 나은 근거가 없어 원래 화면 좌표를 그대로 사용합니다. 창을 이동하면 빗나갑니다."
        if transform == "inferred":
            reason += " (화면 배율은 가져올 때 추정)"
        if decision and decision.get("drop"):
            return self._row(event, ORIGINAL, reason + " (검토: 제외)", decision=decision)
        if decision and decision.get("use") == "image":
            return self._verified_image(event, reason, decision)
        step = self._emit(spec)
        return self._row(event, ORIGINAL, reason, chosen="desktop_point", step=step, decision=decision,
                         extra={"transform": transform})

    def _desktop_element(self, event, target, decision):
        """번호로 고른 데스크톱 요소 → (신원, 창, 해결 못 한 이유). 신원은 AI가 그때 출력한 접근성 줄에서 왔다."""
        element = target.get("desktop_element")
        if not element:
            return None, None, ("AI가 요소 번호로 눌렀지만, 그 번호의 종류·이름이 기록에 없습니다"
                                "(AI가 화면을 읽은 글을 출력하지 않았거나, 같은 셀에서 새로 읽었습니다).")
        window = self._window_of(event)
        if not window:
            return None, None, "요소가 있던 창이 기록에 없습니다."
        return {k: element[k] for k in ("role", "name", "id") if element.get(k)}, window, None

    def _element_click(self, event, target, button, count, decision):
        element, window, why = self._desktop_element(event, target, decision)
        if why:
            return self._unresolved(event, why, decision)
        if button != "left" or count != 1:
            return self._unresolved(event, "앱 화면 요소는 왼쪽 한 번 클릭만 다시 할 수 있습니다.", decision)
        spec = {"do": "click_element", "element": element}
        extra = {"window": window, "element": dict(element)}
        label = ui_elements.describe(element)
        if not element.get("name"):
            return self._decided_include(
                event, REVIEW, f"이름 없이 ID로만 찾는 요소({label})입니다. ID가 앱을 켤 때마다 변경되는 앱이면 "
                "못 찾습니다.", decision, spec, "desktop_element", window=window, extra=extra)
        step = self._emit(spec, window=window)
        return self._row(event, AUTO, f"앱 화면 요소({label}) - 같은 종류·이름이 여럿이면 정지합니다",
                         chosen="desktop_element", step=step, decision=decision, extra=extra)

    def _element_text(self, event, target, decision):
        element, window, why = self._desktop_element(event, target, decision)
        if why:
            return self._unresolved(event, why, decision)
        if event.get("mode") != "replace_value":
            return self._unresolved(event, f"이 입력 방식({event.get('mode')})을 이동할 표현이 없습니다.", decision)
        context = " ".join(str(element.get(k) or "") for k in ("role", "name", "id"))
        name, secret = self._text_param(event, decision, element.get("name"), "desk|" + _digest(element), context)
        spec = {"do": "set_element_value", "element": element,
                "value": self._register_param(event, name, secret, decision, "앱 입력란 이름")}
        extra = {"parameter": name, "secret": secret, "window": window, "element": dict(element)}
        label = ui_elements.describe(element)
        if secret:
            return self._decided_include(
                event, REVIEW, "비밀번호로 보이는 입력입니다. 보안 키 보관함에 '" + name
                + "'을 등록해야 실행됩니다.", decision, spec, "desktop_element_value", window=window, extra=extra)
        if not element.get("name"):
            return self._decided_include(
                event, REVIEW, f"이름 없이 ID로만 찾는 칸({label})입니다. ID가 앱을 켤 때마다 변경되는 앱이면 "
                "못 찾습니다.", decision, spec, "desktop_element_value", window=window, extra=extra)
        step = self._emit(spec, window=window)
        return self._row(event, AUTO, f"앱 입력란({label})에 값 입력", chosen="desktop_element_value",
                         step=step, decision=decision, extra=extra)

    def _dialog_click(self, event, point, decision):
        """앱 창 위에 뜬 대화 상자 안의 클릭. 기록에는 대화 상자의 제목·위치가 없어 사람이 제목을 적어 줘야 한다.
        재생 때는 그 제목의 창을 찾아 창 기준으로 누른다(배율·제목 표시줄은 같은 앱 창의 보정값)."""
        title = " ".join(str((decision or {}).get("dialog_title") or "").split())
        if not title:
            return self._unresolved(
                event, "앱 창 위에 표시된 대화 상자 안의 클릭입니다. 대화 상자 제목을 입력하면(예: 다른 이름으로 저장) 그 창 기준으로 누릅니다.",
                decision)
        _at, status, basis = self._window_point(point, {})
        if _at is None:
            return self._unresolved(event, "대화 상자 안 좌표를 변환하려면 먼저 앱 창을 맞추세요([창에 맞추기]).", decision)
        scale = float(self.calibration["scale"])
        at = [round(float(point["x"]) * scale - 1), round(float(point["y"]) * scale - DIALOG_CAPTION_PX * scale)]
        if at[0] < 0 or at[1] < 0:
            status = REVIEW     # 창 안쪽 밖(제목 표시줄·테두리)이다 - 확인이 필요하다
        window = {"title": title, "process": ""}
        spec = {"do": "click", "at": at, "relative": True}
        if (event.get("count") or 1) == 2:
            spec["double"] = True
        extra = {"window": window, "source_point": [point["x"], point["y"]], "basis": basis}
        if status == AUTO:
            step = self._emit(spec, window=window)
            self._dialog_block = self._window_block
            return self._row(event, AUTO, f"대화 상자 '{title}' 기준 좌표(" + basis + ")", chosen="window_relative",
                             step=step, decision=decision, extra=extra)
        row = self._decided_include(event, REVIEW, f"대화 상자 '{title}' 기준 좌표(" + basis + ")", decision, spec,
                                    "window_relative", window=window, extra=extra)
        self._dialog_block = self._window_block
        return row

    def _input_window(self, event):
        """키·글자를 묶을 창. 대화 상자를 누른 뒤의 입력은 그 대화 상자로 간다 - 기록의 앱 창은 그동안 잠겨 있다."""
        if self._dialog_block is not None and self._dialog_block is self._window_block:
            return None
        return self._window_of(event)

    def _check_file(self, decision):
        path = str((decision or {}).get("check_file") or "").strip()
        if path:
            self._emit({"do": "check_file", "path": path, "name": "결과 파일 확인"}, focus_follows=True)

    def _start_page(self, decision) -> Optional[str]:
        """검토에서 정한 시작 주소가 있으면 이 브라우저 단계 앞에 goto를 놓는다(goto 결정과 같은 단계)."""
        url = (decision or {}).get("start_url")
        if url is None:
            return None
        url = str(url).strip()
        if not re.match(r"^https?://", url):
            raise TraceConversionError("invalid_decision", "시작 주소에는 http/https 주소가 필요합니다.")
        return self._emit({"do": "browser", "backend": "managed", "op": "goto", "url": url})

    def _browser_step(self, event, spec, element, decision, *, extra=None):
        start = self._start_page(decision)
        if start is not None:
            extra = {**(extra or {}), "start_url_step": start}
        notes = []
        if element.get("exact") is False:
            notes.append("기록은 부분 일치였고 RUNNIVE는 정확히 일치하는 이름만 찾습니다(없으면 정지).")
        if spec["by"] in _FRAGILE_BY:
            self.fragile.append({"event": event["id"], "by": spec["by"], "target": spec["target"]})
            reason = "CSS 선택자는 화면 구조가 변경되면 깨지기 쉽습니다."
            return self._decided_include(event, REVIEW, reason, decision, spec, "browser_locator",
                                         extra={**(extra or {}), "notes": notes})
        step = self._emit(spec)
        row = self._row(event, AUTO, "브라우저 의미 대상(" + spec["by"] + ")", chosen="browser_locator",
                        step=step, decision=decision, extra={**(extra or {}), "notes": notes})
        self._postcondition(event, decision, row)
        return row

    def _postcondition(self, event, decision, row):
        """검토에서 확인한 '이 동작 뒤에 보여야 하는 것'. 시간 간격이 아니라 결과를 기다린다."""
        post = (decision or {}).get("postcondition")
        if not post:
            return
        if not isinstance(post, dict) or not post.get("browser_text"):
            raise TraceConversionError(
                "unsupported_postcondition",
                "지금은 브라우저 텍스트(browser_text) 결과 확인만 지원합니다. 화면 OCR 확인은 창을 따라가는 "
                "검색 영역이 없어 이번 시제품에서 사용하지 않습니다.")
        timeout = post.get("timeout_seconds", 10)
        step = self._emit({"do": "browser", "backend": "managed", "op": "wait_for", "by": "text",
                           "target": str(post["browser_text"]), "timeout_seconds": timeout})
        row["postcondition_step"] = step

    def _text_param(self, event, decision, context_name: Optional[str], target_key: str,
                    context_text: str) -> Tuple[str, bool]:
        """이 입력이 쓸 매개변수 이름과 비밀값 여부. 같은 대상에 같은 글자를 다시 넣은 것만 합친다."""
        self._text_inputs += 1
        text = event.get("text") or {}
        secret = bool(text.get("redacted")) or bool(_SECRET_HINT.search(context_text or ""))
        if decision and decision.get("secret") is not None:
            if decision["secret"] is False and secret:
                raise TraceConversionError(
                    "secret_downgrade", f"{event['id']}: 비밀번호로 보이는 입력을 일반 입력으로 낮출 수 없습니다.")
            secret = bool(decision["secret"])
        name = _param_name((decision or {}).get("param") or context_name or "") or f"입력값_{self._text_inputs}"
        value_key = _digest([text.get("value"), text.get("length")])     # 같은 글자인지 비교만 한다(저장 안 함)
        same = self._targets_by_param.get(name)
        if same is not None and same != target_key + "|" + value_key:
            base, n = name, 2
            while f"{base}_{n}" in self._targets_by_param:
                n += 1
            name = f"{base}_{n}"
        self._targets_by_param.setdefault(name, target_key + "|" + value_key)
        return name, secret

    def _register_param(self, event, name, secret, decision, source):
        text = event.get("text") or {}
        if event.get("_judged_text"):
            return event["_judged_text"]
        if decision and decision.get("literal"):
            if secret:
                raise TraceConversionError(
                    "secret_literal", f"{event['id']}: 비밀번호로 보이는 입력은 매크로에 텍스트로 저장하지 않습니다.")
            value = text.get("value")
            if not isinstance(value, str) or not value:
                raise TraceConversionError("invalid_decision", f"{event['id']}: 저장할 원래 텍스트가 기록에 없습니다.")
            return value
        if secret:
            if decision and "param_default" in decision:
                raise TraceConversionError(
                    "secret_default", f"{event['id']}: 비밀번호·OTP·토큰 같은 값은 기본값으로 저장하지 않습니다.")
            if self.secret_mode == "input":
                entry = self.parameters.setdefault(name, {
                    "name": name, "kind": "secret", "used_by": [], "source": source,
                    "original_value_stored": False, "original_length": text.get("length"),
                    "default_approved": False})
                entry["used_by"].append(event["id"])
                self.inputs.setdefault(name, {
                    "type": "secret", "required": True,
                    "description": "AI 작업 기록에서 온 비밀 입력입니다. 실행할 때 받고 저장하지 않습니다."})
                return "${" + name + "}"
            entry = self.credentials.setdefault(name, {"name": name, "used_by": [], "kind": "credential"})
            entry["used_by"].append(event["id"])
            return "${비밀:" + name + "}"
        entry = self.parameters.setdefault(name, {
            "name": name, "kind": "text", "used_by": [], "source": source,
            "original_value_stored": False, "original_length": text.get("length"),
            "default_approved": False})
        entry["used_by"].append(event["id"])
        rule = self.inputs.setdefault(name, {
            "type": "string", "required": True,
            "description": "AI 작업 기록에서 온 입력입니다. 원래 입력한 텍스트는 저장하지 않았습니다."})
        if decision and "param_default" in decision:
            rule.update({"required": False, "default": str(decision["param_default"])})
            entry["default_approved"] = True
        return "${" + name + "}"

    def _text(self, event):
        decision = self._decision(event["id"])
        target = event.get("target") or {}
        if target.get("ax_wanted"):
            return self._element_text(event, target, decision)
        element = target.get("element")
        mode = event.get("mode")
        text = event.get("text") or {}
        notes = []
        if element and mode == "replace_value":
            spec, why = self._browser_target(element)
            if spec is None:
                return self._unresolved(event, why, decision)
            context = " ".join(str(element.get(k) or "") for k in ("value", "name", "role"))
            name, secret = self._text_param(event, decision, element.get("name") or element.get("value"),
                                            _digest(element), context)
            spec.update({"op": "fill", "value": self._register_param(
                event, name, secret, decision, "브라우저 입력란 이름")})
            extra = {"parameter": name, "secret": secret}
            if secret:
                start = self._start_page(decision)
                if start is not None:
                    extra["start_url_step"] = start
                return self._decided_include(
                    event, REVIEW, "비밀번호로 보이는 입력입니다. 보안 키 보관함에 '" + name
                    + "'을 등록해야 실행됩니다.", decision, spec, "browser_fill", extra=extra)
            return self._browser_step(event, spec, element, decision, extra=extra)
        if mode == "insert_at_focus" and (target.get("focus") == "current" or not target):
            window = self._window_block["window"] if self._window_block else None
            # 비밀값인지 가늠할 맥락: 마지막으로 고른 칸의 이름, 이 입력과 그 동작의 AI 설명, 모르는 칸이면 창 제목.
            # 설명에는 입력한 글자가 들어 있을 수 있어서 판단에만 쓰고 어디에도 남기지 않는다.
            acts = [e for e in self.events[:self.events.index(event) + 1] if e.get("class") == "action"]
            names, known, chosen = typed_field(acts, len(acts) - 1, _field_names, lambda e: e.get("chord"))
            previous = chosen or (acts[-2] if len(acts) > 1 else {})
            context = " ".join([names, "" if known or text.get("plain") else (window or {}).get("title", ""),
                                str(event.get("description") or ""), str(previous.get("description") or "")])
            name, secret = self._text_param(event, decision, None,
                                            "focus|" + json.dumps(window, ensure_ascii=False), context)
            spec = {"do": "type", "text": self._register_param(event, name, secret, decision, "입력 순서")}
            delivery = (event.get("delivery") or {}).get("method")
            if delivery not in (None, "paste", "unknown_in_trace"):
                notes.append("RUNNIVE는 텍스트를 붙여넣기로 입력합니다(원래: " + str(delivery) + ").")
            else:
                notes.append("RUNNIVE는 텍스트를 붙여넣기로 입력합니다.")
            extra = {"parameter": name, "secret": secret, "notes": notes}
            if secret:
                return self._decided_include(
                    event, REVIEW, "비밀번호로 보이는 입력입니다. 보안 키 보관함에 '" + name
                    + "'을 등록해야 실행됩니다.", decision, spec, "type_at_focus", focus_follows=True,
                    extra=extra)
            # 기록이 창을 지정해 보낸 입력(Codex)이면 그 창에 묶는다. 묶지 않으면 그때 앞에 있는 창에 들어간다.
            step = self._emit(spec, window=self._input_window(event), focus_follows=True)
            return self._row(event, AUTO, "포커스된 칸에 입력", chosen="type_at_focus", step=step,
                             decision=decision, extra=extra)
        if mode == "?":
            return self._unresolved(event, "텍스트를 입력하면서 Enter 키를 누르거나 입력란을 비우는 등 다른 동작을 함께 했습니다.", decision)
        return self._unresolved(event, f"이 입력 방식({mode})을 이동할 표현이 없습니다.", decision)

    def _key(self, event):
        decision = self._decision(event["id"])
        chord = str(event.get("chord") or "").strip().lower()
        parts = [p for p in chord.split("+") if p]
        if not parts:
            return self._unresolved(event, "누른 키가 기록에 없습니다.", decision)
        key, modifiers = parts[-1], parts[:-1]
        if any(m not in _MODIFIERS for m in modifiers):
            return self._unresolved(event, "ctrl/shift/alt 밖의 보조키(예: Win)는 간단 단계에 없습니다.", decision)
        if not _known_key(key):
            # 재생 때는 경고만 남고 다음 단계로 간다 - 키 하나가 빠진 채 끝까지 돌지 않게 여기서 막는다.
            return self._unresolved(event, f"'{key}'는 이 PC에서 누를 수 없는 키 이름입니다.", decision)
        if event.get("hold"):
            # 한 번 누르기로 바꾸면 게임·끌어 옮기기처럼 '누르고 있는 동안' 하는 일이 사라진다.
            return self._unresolved(event, "키를 누르고 있는 동작은 간단 단계에 없습니다.", decision)
        if len(key) == 1 and not {"ctrl", "alt"} & set(modifiers):
            acts = [e for e in self.events[:self.events.index(event) + 1] if e.get("class") == "action"]
            names, _known, chosen = typed_field(acts, len(acts) - 1, _field_names, lambda e: e.get("chord"))
            if _SECRET_HINT.search(names + " " + str((chosen or {}).get("description") or "")):
                return self._unresolved(event, "비밀번호로 보이는 칸에 키로 입력한 글자라 매크로에 저장하지 않습니다.", decision)
        repeat = event.get("repeat", 1)
        if not isinstance(repeat, int) or isinstance(repeat, bool) or not 1 <= repeat <= 100:
            return self._unresolved(event, "같은 키를 몇 번 눌렀는지 알 수 없습니다.", decision)
        spec = {"do": "key", "key": key}
        if modifiers:
            spec["modifiers"] = modifiers
        if repeat > 1:
            spec["repeat"] = repeat
        step = self._emit(spec, window=self._input_window(event), focus_follows=True)
        return self._row(event, AUTO, "키 입력", chosen="key", step=step, decision=decision)

    def _wait(self, event):
        seconds = event.get("seconds")
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds < 0:
            return self._unresolved(event, "명시적 대기에 시간이 없습니다.", self._decision(event["id"]))
        if not self.steps:
            return self._row(event, REMOVED, "첫 동작 앞의 대기는 재생할 필요가 없습니다.")
        step = self._emit({"do": "wait", "seconds": seconds}, focus_follows=True)
        return self._row(event, AUTO, "AI가 명시적으로 대기한 시간", chosen="wait", step=step)

    def _action(self, event):
        kind = event.get("kind")
        if event.get("window_lost"):
            return self._unresolved(event, "AI가 창을 여러 개 사용했는데, 이 동작을 어느 창에서 했는지 기록에 없습니다.",
                                    self._decision(event["id"]))
        if kind == "pointer.click":
            return self._click(event)
        if kind == "text.input":
            return self._text(event)
        if kind == "key.press":
            return self._key(event)
        if kind == "wait.explicit":
            return self._wait(event)
        if kind == "pointer.scroll":
            return self._scroll(event)
        if kind == "pointer.drag":
            return self._drag(event)
        if kind == "sky.activate_window" and self._window_of(event):
            return self._row(event, REMOVED, "창 안에서 하는 단계가 그 창을 스스로 앞으로 가져옵니다.")
        if str(kind).endswith((".helper", ".repeat")):
            # Codex가 스스로 만든 함수로 한 조작(codex_helpers). 빠뜨리지 않고 여기서 멈춰 사람에게 보인다.
            return self._unresolved(event, "AI가 만든 묶음 명령이라 무엇을 했는지 기록만으로 알 수 없습니다."
                                    if str(kind).endswith(".helper") else
                                    "AI가 조건이나 반복으로 한 조작이라 했는지, 몇 번 했는지 기록만으로 알 수 없습니다.",
                                    self._decision(event["id"]))
        return self._unresolved(event, f"어댑터가 해석하지 못한 동작입니다: {kind}",
                                self._decision(event["id"]))

    def _place_points(self, event, points):
        """좌표 여러 개(드래그 시작·끝)를 클릭과 같은 규칙으로. (좌표들, 상태, 근거, 창, 변환) 또는 불가 이유."""
        frame = self.frames.get((points[0] or {}).get("frame")) or {}
        window = self._window_of(event)
        if window and frame.get("kind") == "window_screenshot":
            placed, status, basis = [], AUTO, ""
            for point in points:
                at, status, basis = self._window_point(point, frame)
                if at is None:
                    return None, basis
                placed.append(at)
            return {"at": placed, "status": status, "basis": basis, "window": window, "relative": True}, None
        placed, transform = [], None
        for point in points:
            at, transform = self._desktop_point(point, frame)
            if at is None:
                return None, "이 좌표를 화면 좌표로 변경할 근거가 기록에 없습니다."
            placed.append(at)
        return {"at": placed, "status": ORIGINAL, "basis": "원래 화면 좌표(창을 이동하면 빗나갑니다)"
                + (" - 화면 배율은 가져올 때 추정" if transform == "inferred" else ""), "window": None,
                "relative": False}, None

    def _placed_step(self, event, decision, spec, place, chosen):
        if place["relative"]:
            spec["relative"] = True
            if place["status"] == AUTO:
                step = self._emit(spec, window=place["window"])
                return self._row(event, AUTO, "창 기준 좌표(" + place["basis"] + ")", chosen=chosen, step=step,
                                 decision=decision, extra={"window": place["window"]})
            return self._decided_include(event, REVIEW, "창 기준 좌표(" + place["basis"] + ")", decision, spec,
                                         chosen, window=place["window"], extra={"window": place["window"]})
        if decision and decision.get("drop"):
            return self._row(event, ORIGINAL, place["basis"] + " (검토: 제외)", decision=decision)
        step = self._emit(spec)
        return self._row(event, ORIGINAL, place["basis"], chosen=chosen, step=step, decision=decision)

    def _scroll(self, event):
        decision = self._decision(event["id"])
        direction = str(event.get("direction") or "").lower()
        if direction not in ("up", "down"):
            return self._unresolved(event, f"'{direction or '?'}' 방향 스크롤은 RUNNIVE에 없습니다(위·아래만).", decision)
        if event.get("modifiers"):
            return self._unresolved(event, "보조키를 누른 채 하는 스크롤은 간단 단계에 없습니다.", decision)
        amount = event.get("amount")
        if event.get("unit") == "pixel" or (amount is not None and (type(amount) is not int or amount <= 0)):
            # 픽셀 이동량·소수 칸을 휠 칸 수로 바꾸면 다른 만큼 움직인다.
            return self._unresolved(event, "스크롤한 양을 휠 칸 수로 정확히 이동할 수 없습니다.", decision)
        if amount is None:
            amount = 3
            note = "스크롤한 양이 기록에 없어 3칸으로 추가한 단계가 있습니다."
            if note not in self.warnings:
                self.warnings.append(note)
        if amount > 100:
            return self._unresolved(event, "스크롤한 양이 휠 100칸보다 많아 한 단계로 할 수 없습니다.", decision)
        spec = {"do": "scroll", "direction": direction, "amount": amount}
        point = (event.get("target") or {}).get("point")
        if not point:
            return self._decided_include(event, REVIEW, "기록에 스크롤 위치가 없어 지금 마우스가 있는 곳에서 스크롤합니다.",
                                         decision, spec, "scroll_here", focus_follows=True)
        place, why = self._place_points(event, [point])
        if place is None:
            return self._unresolved(event, why, decision)
        spec["at"] = place["at"][0]
        return self._placed_step(event, decision, spec, place, "scroll")

    def _drag(self, event):
        decision = self._decision(event["id"])
        target = event.get("target") or {}
        start, end = target.get("point"), target.get("point_to")
        if event.get("modifiers"):
            return self._unresolved(event, "누르는 방식(보조키 등)을 기록에서 알 수 없습니다." if event["modifiers"] == "?"
                                    else "보조키를 누른 채 하는 끌기는 간단 단계에 없습니다.", decision)
        if event.get("path_points"):
            return self._unresolved(event, "여러 곳을 거쳐 간 끌기라 시작과 끝만으로는 똑같이 할 수 없습니다.", decision)
        if not start or not end:
            return self._unresolved(event, "드래그 시작·끝 좌표가 기록에 없습니다.", decision)
        place, why = self._place_points(event, [start, end])
        if place is None:
            return self._unresolved(event, why, decision)
        spec = {"do": "drag", "from": place["at"][0], "to": place["at"][1]}
        return self._placed_step(event, decision, spec, place, "drag")

    def _tool(self, event):
        """AI가 쓴 비GUI 도구(셸·파일·웹·Ornel MCP). Ornel 기본 단계로 정확히 옮길 수 있는 것만 옮긴다."""
        decision = self._decision(event["id"])
        if event.get("readonly"):
            return self._row(event, REMOVED, "읽기만 하는 도구라 재생할 동작이 아닙니다.")
        if event.get("status") == "denied":
            return self._row(event, REMOVED, "승인되지 않아 실제로는 실행되지 않은 동작입니다.")
        if outside.replayable(event):
            if event.get("command") and outside.reads_only(event["command"]):
                return self._row(event, REMOVED, "읽기만 하는 명령이라 재생할 필요가 없습니다.")
            if event.get("files") and event.get("status") == "error":
                return self._row(event, REMOVED, "AI도 실패해 파일이 변경되지 않은 동작입니다.")
            why = outside.problem(event)
            return self._unresolved(event, why, decision) if why else self._outside(event, decision)
        return self._unresolved(event, f"'{event.get('tool') or event.get('kind')}' 도구는 RUNNIVE 단계로 변환할 표현이 없습니다.",
                                decision)

    # ------------------------------------------------------------------ 판단
    def _judge(self, event) -> Optional[str]:
        """동작 앞에 놓을 AI 판단 단계(4.0c). 판단 값을 쓰는 동작이면 그 변수 이름을 돌려준다."""
        judge = (self.decisions.get(event.get("id")) or {}).get("judge")
        if not judge:
            return None
        self._used_decisions.add(event["id"])
        if not isinstance(judge, dict) or judge.get("as") not in ("agent", "human", "fixed"):
            raise TraceConversionError("invalid_decision", f"{event['id']}: 판단 결정은 agent/human/fixed 중 하나입니다.")
        if judge["as"] == "fixed":
            return None
        prompt = str(judge.get("prompt") or "").strip()
        if not prompt:
            raise TraceConversionError("invalid_decision", f"{event['id']}: 판단 질문이 필요합니다.")
        output = str(judge.get("output") or "boolean")
        step = {"do": "agent_decision", "prompt": prompt[:300]}
        executors = _JUDGE_EXECUTORS[judge["as"]]
        if judge.get("ask") and judge["as"] == "agent":
            executors = str(judge["ask"]).split(",") + ["human"]     # 앞 AI가 못 하면 다음 AI, 끝은 사람
        if executors:
            step["ask"] = executors
        if judge["as"] == "agent" and self._last_window:
            step["photo_window"] = dict(self._last_window)     # 방금 다룬 창만 찍는다 - 창이 옮겨져도 따라간다
        into = None
        if output == "boolean":
            step["choices"] = ["예", "아니오"]
            step["on_timeout"] = "stop"          # '아니오'면 이 동작을 하지 않고 멈춘다
        else:
            into = _param_name(judge.get("into") or "")
            if output not in ("choice", "text") or not into:
                raise TraceConversionError("invalid_decision", f"{event['id']}: 값 판단은 choice/text와 into가 필요합니다.")
            step.update({"output": output, "into": into})
            if output == "choice":
                options = [str(o).strip() for o in judge.get("options") or [] if str(o).strip()]
                if len(options) < 2:
                    raise TraceConversionError("invalid_decision", f"{event['id']}: 선택 판단에는 후보가 둘 이상 필요합니다.")
                step["options"] = options[:50]
        self._close_window()
        self._emit(step)
        self._judgments += 1
        return into

    # ------------------------------------------------------------------ 시간 간격
    def _gaps(self):
        removed = {"count": 0, "seconds": 0.0, "by_cause": {}}
        approved = []
        for gap in self.ir.get("intervals") or []:
            key = f"gap:{gap.get('after')}"
            decision = self._decision(key)
            cause = gap.get("cause_hint") or "unknown"
            if decision and decision.get("approve_wait"):
                if cause in _NEVER_WAIT:
                    raise TraceConversionError(
                        "gap_not_replayable",
                        f"{key}: '{cause}' 간격은 AI·도구가 사용한 시간이라 재생할 대기로 변경할 수 없습니다.")
                approved.append(gap)
                continue
            removed["count"] += 1
            removed["seconds"] = round(removed["seconds"] + float(gap.get("seconds") or 0), 3)
            removed["by_cause"][cause] = removed["by_cause"].get(cause, 0) + 1
        return removed, approved

    # ------------------------------------------------------------------ 전체
    def run(self) -> Dict[str, Any]:
        removed_gaps, approved_gaps = self._gaps()
        approved_after = {g.get("after"): g for g in approved_gaps}
        observations = 0
        for event in self.events:
            self._current = event
            cls = event.get("class")
            if cls == "observation":
                observations += 1
                continue
            dropped = bool((self.decisions.get(event.get("id")) or {}).get("drop"))
            if not dropped and (self.decisions.get(event.get("id")) or {}).get("use") == "reask":
                self._reask(event)
                continue
            if not dropped:
                into = self._judge(event)
                if into:
                    self._use_judged_value(event, into)
            mark = self._emit_mark()
            if cls == "control":
                self._control(event)
            elif cls == "action":
                self._action(event)
                if event.get("maybe"):
                    self._doubt(event)
            elif cls == "context":
                self._tool(event)
            else:
                self._unresolved(event, f"알 수 없는 사건 종류입니다: {cls}", self._decision(event["id"]))
            if dropped:
                self._honor_drop(event, mark)
            elif self._chord_ended_call(event):
                self._emit({"do": "wait", "seconds": CHORD_SETTLE_SECONDS}, focus_follows=True)
            if not dropped:
                self._check_file(self.decisions.get(event.get("id")))
            gap = approved_after.get(event.get("id"))
            if gap and self.rows and self.rows[-1]["step"] is not None:
                self._emit({"do": "wait", "seconds": round(float(gap["seconds"]), 3)}, focus_follows=True)
                self.rows[-1]["approved_wait_after"] = round(float(gap["seconds"]), 3)
        unknown = sorted(set(self.decisions) - self._used_decisions)
        if unknown:
            raise TraceConversionError("unknown_decision", "기록에 없는 사건에 대한 결정입니다: " + ", ".join(unknown))
        return self._result(removed_gaps, observations)

    def _doubt(self, event):
        """AI의 코드에서 if (…) 안에 있던 동작. 값은 알지만 그때 했는지 모른다 - 사람이 확인해야 한다."""
        row = next((r for r in reversed(self.rows) if r["event"] == event["id"]), None)
        if row and row["step"] is not None:
            accepted = bool((self.decisions.get(event["id"]) or {}).get("accept"))
            row.update(status=REVIEW, blocking=not accepted,
                       reason=DOUBT if row["status"] in (AUTO, ORIGINAL) else DOUBT + " " + row["reason"])

    def _use_judged_value(self, event, into):
        """판단 값으로 대상·글자를 바꾼다: 브라우저 클릭 대상, 브라우저 칸 값, 포커스 입력 글자만.
        화면 좌표 동작은 값으로 바꿀 대상이 없다 - 그때는 예/아니오 판단만 쓸 수 있다."""
        ref = "${" + into + "}"
        target = event.get("target") or {}
        if event.get("kind") == "pointer.click" and target.get("element"):
            element = target["element"]
            element["name" if element.get("by") == "role" else "value"] = ref
            return
        if event.get("kind") == "text.input":
            event["_judged_text"] = ref
            return
        raise TraceConversionError(
            "invalid_decision", f"{event['id']}: 화면 좌표 동작은 판단 값으로 변경할 대상이 없습니다. 예/아니오 판단을 사용하세요.")

    def _chord_ended_call(self, event) -> bool:
        """조합키(Ctrl+Shift+S 등)로 AI가 호출을 끝냈다 - 대화 상자가 뜨는 것처럼 화면이 바뀌는지 보려고 멈춘 것이다.
        생각한 시간은 옮기지 않으므로 이 자리에 짧은 대기를 둔다. 없으면 다음 키가 창이 뜨기 전에 나간다.
        화면 확인 단계는 접혀서 여기까지 오지 않으니, 호출 번호가 바뀌는지로 본다."""
        if event.get("kind") != "key.press" or "+" not in str(event.get("chord") or "") or not event.get("call"):
            return False
        row = next((r for r in reversed(self.rows) if r["event"] == event["id"]), None)
        if row is None or row["outcome"] != "included":
            return False
        later = self.events[self.events.index(event) + 1:]
        return bool(later) and later[0].get("call") != event["call"]

    def _emit_mark(self):
        block = self._window_block
        return (len(self.steps), block, len(block["steps"]) if block else 0)

    def _honor_drop(self, event, mark):
        """'빼기'를 모든 동작에 통하게 한다. 자동 확정 동작처럼 처리기가 빼기를 보지 않고 넣었으면 되돌린다."""
        self._used_decisions.add(event["id"])
        row = next((r for r in reversed(self.rows) if r["event"] == event["id"]), None)
        if row is None or row["outcome"] != "included":
            return
        count, block, inner = mark
        if len(self.steps) > count:
            del self.steps[count:]
            self._window_block = block if (block is not None and self.steps and self.steps[-1] is block) else None
        if block is not None and len(block["steps"]) > inner:
            del block["steps"][inner:]
        row.update(outcome="excluded", step=None, blocking=False, reason=row["reason"] + " (검토: 제외)",
                   replay=replay.SKIP)
        self._forget_params(event["id"])

    def _forget_params(self, event_id):
        """뺀 입력 동작만 쓰던 실행 입력·자격 증명은 없앤다. 남기면 '쓰지 않는 입력'으로 저장이 막힌다."""
        for table in (self.parameters, self.credentials):
            for name, entry in list(table.items()):
                if event_id in entry["used_by"]:
                    entry["used_by"].remove(event_id)
                    if not entry["used_by"]:
                        del table[name]
                        self.inputs.pop(name, None)

    @property
    def _last_step(self):
        return str(len(self.steps) - 1) if self.steps else None

    def _result(self, removed_gaps, observations):
        def count(status, *, blocking=None):
            return sum(1 for r in self.rows if r["status"] == status
                       and (blocking is None or r["blocking"] == blocking))
        action_rows = [r for r in self.rows if r["class"] == "action"]
        blockers = [{"event": r["event"], "status": r["status"], "reason": r["reason"]}
                    for r in self.rows if r["blocking"]]
        steps_flat = [s for top in self.steps for s in (top["steps"] if top.get("do") == "in_window" else [top])]
        if not steps_flat:
            blockers.append({"event": None, "status": "empty", "reason": "재생할 단계가 하나도 없습니다."})
        warnings = list(self.warnings)
        if count(ORIGINAL):
            warnings.append(f"원래 화면 좌표를 그대로 사용하는 클릭이 {count(ORIGINAL)}개 있습니다. "
                            "창이나 화면 배치가 변경되면 빗나갑니다.")
        if self.fragile:
            warnings.append(f"깨지기 쉬운 CSS 대상이 {len(self.fragile)}개 있습니다.")
        if self.credentials:
            warnings.append("실행 전에 보안 키 보관함에 등록해야 하는 값: " + ", ".join(sorted(self.credentials)))
        for row in self.rows:
            for note in row.get("notes") or []:
                warnings.append(f"{row['event']}: {note}")
        quality = {
            "total_actions": len(action_rows),
            "included_steps": len(steps_flat),
            "browser_semantic": sum(1 for s in steps_flat if s.get("do") == "browser"),
            "window_relative": sum(1 for s in steps_flat if s.get("do") == "click" and s.get("relative")),
            "absolute_coordinates": sum(1 for s in steps_flat if s.get("do") == "click" and not s.get("relative")),
            "desktop_elements": sum(1 for s in steps_flat if s.get("do") in ("click_element", "set_element_value")),
            "auto": count(AUTO), "review_required": count(REVIEW),
            "review_pending": count(REVIEW, blocking=True), "original_kept": count(ORIGINAL),
            "unresolved": count(UNRESOLVED), "unresolved_pending": count(UNRESOLVED, blocking=True),
            "removed": count(REMOVED), "observations_used_as_evidence_only": observations,
            "required_parameters": sorted(n for n, r in self.inputs.items() if r.get("required")),
            "required_credentials": sorted(self.credentials),
            "judgments": self._judgments,
            "fragile_selectors": self.fragile,
            "removed_time_gaps": removed_gaps,
        }
        return {
            "converter": CONVERTER_VERSION,
            "ir_digest": _digest(self.ir), "decisions_digest": _digest(self.decisions),
            "source": copy.deepcopy(self.ir.get("source") or {}),
            "ready": not blockers, "blockers": blockers,
            "steps": self.steps, "inputs": self.inputs,
            "parameters": [self.parameters[k] for k in sorted(self.parameters)],
            "credentials": [self.credentials[k] for k in sorted(self.credentials)],
            "actions": self.rows, "quality": quality, "warnings": warnings,
        }


def convert(ir: Dict[str, Any], decisions: Optional[Dict[str, Any]] = None, *,
            window_calibration: Optional[Dict[str, Any]] = None, secret_mode: str = "vault",
            app_calibrations: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """같은 IR + 같은 결정 + 같은 보정이면 언제나 같은 결과를 돌려준다(시각·난수 없음)."""
    if secret_mode not in ("vault", "input"):
        raise TraceConversionError("invalid_option", "secret_mode는 vault 또는 input입니다.")
    return _Converter(copy.deepcopy(ir), copy.deepcopy(decisions or {}),
                      copy.deepcopy(window_calibration), secret_mode, copy.deepcopy(app_calibrations)).run()


def preview(conversion: Dict[str, Any], name: str, store) -> Dict[str, Any]:
    """기존 간단 단계 번역 -> Script v2 -> 저장 검증을 그대로 거친다. 아무것도 쓰지 않는다."""
    from .simple_workflows import SimpleWorkflowCompiler

    compiled = SimpleWorkflowCompiler(store.assets_dir).compile(
        name, copy.deepcopy(conversion["steps"]), inputs=copy.deepcopy(conversion["inputs"]),
        metadata={"description": "AI 작업 기록에서 검토 후 만든 매크로"})
    script = store.script.generate_script(
        compiled["data"], assets_dir=store.assets_dir, include_preserve=False).rstrip() + "\n"
    checked = store.validate(script, input_names=sorted(compiled["metadata"].get("input_schema") or {}))
    quality = dict(conversion["quality"])
    quality["compiler"] = compiled["quality"]
    return {
        "status": "preview", "ready": conversion["ready"], "blockers": conversion["blockers"],
        "script": script, "outline": checked["outline"],
        "warnings": list(conversion["warnings"]) + list(checked["warnings"]),
        "quality": quality, "metadata": compiled["metadata"],
        "preview_token": _digest({"conversion": conversion, "name": name}),
    }


def session_record(conversion: Dict[str, Any], *, workflow_id: Optional[str] = None) -> Dict[str, Any]:
    """가져오기 기록. 근거·출처·검토 결정은 여기에만 둔다(.ams에는 넣지 않는다)."""
    return {
        "kind": "ornel.trace_import_session", "version": 1, "workflow_id": workflow_id,
        "converter": conversion["converter"], "ir_digest": conversion["ir_digest"],
        "decisions_digest": conversion["decisions_digest"], "source": conversion["source"],
        "actions": conversion["actions"], "parameters": conversion["parameters"],
        "credentials": conversion["credentials"], "quality": conversion["quality"],
        "warnings": conversion["warnings"],
    }


def save(conversion: Dict[str, Any], name: str, store, *, preview_token: str,
         session_dir: str, overwrite: bool = False,
         expected_fingerprint: Optional[str] = None) -> Dict[str, Any]:
    """검토가 끝난 변환만 저장한다. 저장 경로는 save_workflow와 같다(AgentWorkflowStore.save_simple)."""
    if not conversion["ready"]:
        raise TraceConversionError(
            "review_required", "검토가 끝나지 않은 행동이 있습니다: "
            + ", ".join(str(b["event"]) for b in conversion["blockers"]))
    current = preview(conversion, name, store)
    if preview_token != current["preview_token"]:
        raise TraceConversionError("conversion_changed", "미리보기 뒤에 변환 결과나 이름이 달라졌습니다.")
    result = store.save_simple(
        name, copy.deepcopy(conversion["steps"]), inputs=copy.deepcopy(conversion["inputs"]),
        metadata=current["metadata"], overwrite=overwrite, expected_fingerprint=expected_fingerprint)
    record = session_record(conversion, workflow_id=result["id"])
    os.makedirs(session_dir, exist_ok=True)
    path = os.path.join(session_dir, os.path.splitext(result["id"])[0] + ".import.json")
    store._atomic_write(path, json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    result["import_session"] = path
    result["conversion_quality"] = conversion["quality"]
    return result
