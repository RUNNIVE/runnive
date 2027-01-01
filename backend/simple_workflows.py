# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Compile a small, self-describing step list into Ornel's normal engine state.

This is an authoring input, not a second save format. The caller must still run the
result through script_format.generate_script() and AgentWorkflowStore.create(), so
the file on disk remains an ordinary, editable .ams workflow.
"""

from __future__ import annotations

import ast
import base64
import copy
import json
import math
import os
import re
from datetime import date
from typing import Any, Dict, Iterable, List, Optional

import command_shells
import ui_elements
from variable_expressions import VariableExpressionError, validate_variable_expression


_INPUT_REF_RE = re.compile(r"\$\{([^{}]+)\}")
_ON_FAIL = {"continue", "stop", "break_cycle"}
_ON_TIMEOUT = {
    "skip", "resume", "stop", "restart", "stop_after_action",
    "stop_after_cycle", "break_cycle",
}
_MODIFIERS = {"ctrl", "shift", "alt"}
_CLICK_MODES = {"best", "all"}
_CLICK_BUTTONS = {"left", "right", "middle"}
_NOT_FOUND = {"skip", "stop"}
_CLOCK_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d\Z")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


class SimpleWorkflowCompileError(ValueError):
    def __init__(self, errors: List[Dict[str, Any]]):
        self.errors = errors
        lines = []
        for error in errors:
            line = f"{error['path']}: {error['message']}"
            if error.get("example") is not None:
                line += " 수정하는 예: " + json.dumps(
                    error["example"], ensure_ascii=False, separators=(",", ":"))
            lines.append(line)
        super().__init__("\n".join(lines))


# 파일 단계에서 작업마다 뜻이 있는 칸(script_format._FILE_OP_FIELDS와 같다 - 시험이 지킨다)
_FILE_STEP_FIELDS = {"write": ("content", "encoding", "overwrite"), "append": ("content", "encoding"),
                     "replace": ("find", "content", "replace_all"), "delete": ("permanent",),
                     "move": ("dest", "overwrite"), "copy": ("dest", "overwrite"), "mkdir": ()}


class SimpleWorkflowCompiler:
    """Translate save_workflow's compact steps into MacroEngine-compatible data."""

    _ALIASES = {
        "click_text": "click_text",
        "click_image": "click_image",
        "click": "click",
        "open_url": "open_url",
        "launch": "launch",
        "shell": "shell",
        "ai_task": "ai_task",
        "file": "file",
        "type": "type",
        "paste": "type",
        "key": "key",
        "wait": "wait",
        "wait_for": "wait_for",
        "wait_for_text": "wait_for_text",
        "wait_for_image": "wait_for_image",
        "repeat": "repeat",
        "in_window": "in_window",
        "set_variable": "set_variable",
        "agent_decision": "agent_decision",
        "browser": "browser",
        # 4.3: 엔진에 이미 있는 스크롤·드래그 액션을 최소로 연다(AI 작업 기록 승격용).
        "scroll": "scroll",
        "drag": "drag",
        "check_file": "check_file",
        # 앱 화면 요소(접근성): 종류·이름으로 찾아 누르기·값 넣기. in_window 안에서만(창을 알아야 찾는다).
        "click_element": "click_element",
        "set_element_value": "set_element_value",
    }

    def __init__(self, assets_dir: str):
        self.assets_dir = os.path.abspath(assets_dir)
        self.errors: List[Dict[str, Any]] = []
        self._action_counter = 0
        self._cycle_counter = 0
        self._condition_counter = 0
        self._action_names = set()
        self._cycle_names = set()
        self._condition_names = set()
        self._success_conditions: List[str] = []
        # in_window 단계 안을 번역하는 중인가. 창 기준(relative) 클릭은 창 바인딩이 켜진
        # 사이클 안에서만 뜻이 있다 - 밖에서 쓰면 엔진이 실행 중에 "바인딩된 창이 없다"로 멈춘다.
        self._in_window_scope = False
        self._quality = {
            "fixed_coordinate_steps": 0,
            "window_relative_steps": 0,
            "ocr_targets": [],
            "image_targets": [],
            "uses_retries": False,
            "uses_variables": False,
            "uses_agent_decisions": False,
            "uses_shell": False,
            "element_steps": 0,
        }
        self.state: Dict[str, Any] = {
            "schema_version": 0,
            "actions": {},
            "action_order": [],
            "cycles": [],
            "conditions": [],
            "global_monitors": [],
            "global_cycle_order": "",
            "global_cycles": [],
            "global_sequence": [],
            "global_loop_mode": "count",
            "global_loop_count": 1,
            "global_loop_duration": 60.0,
            "global_loop_duration_unit": "s",
            "variables": {},
            "variable_initial": {},
            "current_cycle_idx": 0,
            "hide_overlay": False,
            "use_antiban": True,
            "run_overrides": {},   # 실행 중 동작은 모두 사용자가 정한 '모든 매크로 기본값'을 따른다
        }

    def _error(self, path: str, message: str, example: Any = None):
        self.errors.append({"path": path, "message": message, "example": example})

    @staticmethod
    def _finite_number(value: Any) -> Optional[float]:
        if isinstance(value, bool):
            return None
        try:
            result = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return result if math.isfinite(result) else None

    @staticmethod
    def _number(value: Any) -> Optional[float]:
        result = SimpleWorkflowCompiler._finite_number(value)
        return result if result is not None and result >= 0 else None

    @staticmethod
    def _integer_coordinate(value: Any) -> Optional[int]:
        if isinstance(value, bool):
            return None
        if isinstance(value, float) and (
            not math.isfinite(value) or not value.is_integer()
        ):
            return None
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return None

    @staticmethod
    def _list(value: Any) -> List[Any]:
        if value is None:
            return []
        return list(value) if isinstance(value, list) else [value]

    def _reject_alias_conflicts(
        self, source: Dict[str, Any], path: str, pairs: Iterable[tuple[str, str]],
    ) -> bool:
        conflicts = [
            f"{single}/{multiple}" for single, multiple in pairs
            if source.get(single) is not None and source.get(multiple) is not None
        ]
        if not conflicts:
            return False
        self._error(
            path,
            f"{', '.join(conflicts)}는 각 쌍에서 하나만 지정하세요.",
        )
        return True

    @staticmethod
    def _alias_value(source: Dict[str, Any], first: str, second: str) -> Any:
        value = source.get(first)
        return value if value is not None else source.get(second)

    @staticmethod
    def _expression_variable_refs(expression: str) -> set[str]:
        """Return variable names used by an already syntax-validated expression."""
        refs = {
            match.group(1).strip()
            for match in _INPUT_REF_RE.finditer(expression)
            if match.group(1).strip()
        }
        prepared = _INPUT_REF_RE.sub("0", expression)
        tree = ast.parse(prepared, mode="eval")
        call_names = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        refs.update(
            node.id
            for node in ast.walk(tree)
            if (
                isinstance(node, ast.Name)
                and node.id not in call_names
                and node.id not in {"pi", "e", "current", "현재값"}
            )
        )
        return refs

    @staticmethod
    def _valid_date(value: Any) -> bool:
        text = str(value or "").strip()
        if not _DATE_RE.fullmatch(text):
            return False
        try:
            date.fromisoformat(text)
        except ValueError:
            return False
        return True

    @staticmethod
    def _matches_input_type(value: Any, expected: str) -> bool:
        if expected == "date":
            return isinstance(value, str) and SimpleWorkflowCompiler._valid_date(value)
        if expected in {"string", "text", "path", "secret"}:
            return isinstance(value, str)
        if expected == "boolean":
            return isinstance(value, bool)
        if expected == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if expected == "number":
            return (
                isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(float(value))
            )
        return False

    def _validate_input_rule(self, name: str, raw_rule: Any, path: str):
        if isinstance(raw_rule, str):
            rule = {"type": raw_rule}
        elif isinstance(raw_rule, dict):
            rule = raw_rule
        else:
            self._error(path, "입력 규칙은 type 문자열 또는 객체여야 합니다.")
            return
        expected = rule.get("type", "string")
        allowed = {"string", "text", "number", "integer", "boolean", "date", "path", "secret"}
        if expected not in allowed:
            self._error(path + ".type", "string/text/number/integer/boolean/date/path/secret 중 하나여야 합니다.")
            return
        if "required" in rule and not isinstance(rule["required"], bool):
            self._error(path + ".required", "required는 true 또는 false여야 합니다.")
        choices = rule.get("enum")
        if choices is not None and not isinstance(choices, list):
            self._error(path + ".enum", "enum은 허용값 배열이어야 합니다.")
            choices = None
        elif isinstance(choices, list):
            for index, choice in enumerate(choices):
                if not self._matches_input_type(choice, expected):
                    self._error(
                        f"{path}.enum[{index}]",
                        f"허용값은 선언한 {expected} 형식이어야 합니다.",
                    )
        if "default" in rule and expected == "secret":
            self._error(path + ".default",
                        "비밀 입력에는 기본값을 둘 수 없습니다 — 저장해 둘 값이면 ${비밀:이름}(🔐 보안 키 보관함)을 사용하세요.")
        elif "default" in rule:
            default = rule["default"]
            if not self._matches_input_type(default, expected):
                self._error(path + ".default", f"기본값은 선언한 {expected} 형식이어야 합니다.")
            elif isinstance(choices, list) and choices and default not in choices:
                self._error(path + ".default", "기본값은 enum 허용값 중 하나여야 합니다.")

    def _validate_output_schema(self, raw_schema: Any):
        if raw_schema is None:
            return
        path = "metadata.output_schema"
        if not isinstance(raw_schema, dict):
            self._error(path, "output_schema는 결과 이름을 키로 하는 객체여야 합니다.")
            return
        variables = set(self.state["variables"])
        for output_name, raw_rule in raw_schema.items():
            item_path = f"{path}.{output_name}"
            if isinstance(raw_rule, str):
                source = "variable"
                variable_name = raw_rule.strip()
            elif isinstance(raw_rule, dict):
                source = str(raw_rule.get("source") or "variable").strip()
                variable_name = str(raw_rule.get("variable") or output_name).strip()
            else:
                self._error(item_path, "출력 규칙은 변수 이름 문자열 또는 객체여야 합니다.")
                continue
            if source != "variable":
                self._error(item_path + ".source", "출력 source는 variable만 지원합니다.")
                continue
            if not variable_name or variable_name not in variables:
                self._error(
                    item_path + ".variable",
                    f"매크로에 정의된 결과 변수가 아닙니다: {variable_name or '(비어 있음)'}",
                )

    def _unique_name(self, requested: Any, used: set, fallback: str) -> str:
        base = str(requested or fallback).strip() or fallback
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base} ({suffix})"
            suffix += 1
        used.add(candidate)
        return candidate

    def _action_name(self, step: Dict[str, Any], label: str) -> str:
        return self._unique_name(step.get("name"), self._action_names, label)

    def _condition_name(self, source: Dict[str, Any], label: str) -> str:
        return self._unique_name(source.get("name"), self._condition_names, label)

    def _read_image(self, value: Any, path: str) -> Optional[str]:
        filename = os.path.basename(str(value or "").strip())
        if not filename or filename != str(value or "").strip():
            self._error(
                path, "이미지는 capture_trigger_asset이 반환한 filename만 사용할 수 있습니다.",
                {"do": "click_image", "image": "완료버튼_a1b2c3.png"},
            )
            return None
        full_path = os.path.abspath(os.path.join(self.assets_dir, filename))
        if os.path.dirname(full_path) != self.assets_dir or not os.path.isfile(full_path):
            self._error(
                path, f"script_assets에서 이미지를 찾을 수 없습니다: {filename}",
                {"do": "click_image", "image": "capture_trigger_asset의 filename"},
            )
            return None
        try:
            with open(full_path, "rb") as handle:
                content = handle.read()
            if not content:
                self._error(path, f"이미지 파일이 비어 있습니다: {filename}")
                return None
            return base64.b64encode(content).decode("ascii")
        except OSError as exc:
            self._error(path, f"이미지를 읽을 수 없습니다: {exc}")
            return None

    def _regions(self, value: Any, path: str) -> Optional[List[List[int]]]:
        if value is None:
            return None
        if not isinstance(value, list):
            self._error(path, "region은 [left,top,right,bottom] 또는 그 배열이어야 합니다.")
            return None
        raw_regions = value if value and isinstance(value[0], list) else [value]
        regions = []
        for index, raw in enumerate(raw_regions):
            if not isinstance(raw, list) or len(raw) != 4:
                self._error(f"{path}[{index}]", "영역 좌표는 네 값이어야 합니다.")
                continue
            parsed = [self._integer_coordinate(item) for item in raw]
            if any(item is None for item in parsed):
                self._error(f"{path}[{index}]", "영역 좌표는 정수여야 합니다.")
                continue
            left, top, right, bottom = parsed
            if right <= left or bottom <= top:
                self._error(f"{path}[{index}]", "right/bottom은 left/top보다 커야 합니다.")
                continue
            regions.append([left, top, right, bottom])
        return regions or None

    def _add_condition(
        self, source: Dict[str, Any], path: str, *, forced_type: Optional[str] = None,
    ) -> Optional[int]:
        kind = str(forced_type or source.get("type") or "").strip().lower()
        if kind == "wait_for_text":
            kind = "text"
        elif kind == "wait_for_image":
            kind = "image"
        if kind not in {"text", "image", "variable", "time", "signal", "agent"}:
            self._error(
                path + ".condition", "조건 type은 text/image/variable/time/signal/agent 중 하나여야 합니다.",
                {"type": "text", "text": "완료"},
            )
            return None

        alias_pairs = [("region", "regions")]
        if kind == "text":
            alias_pairs.append(("text", "texts"))
        elif kind == "image":
            alias_pairs.append(("image", "images"))
        if self._reject_alias_conflicts(source, path, alias_pairs):
            return None

        label = {
            "text": "텍스트 대기", "image": "이미지 대기", "variable": "변수 대기",
            "time": "시간 대기", "signal": "신호 대기", "agent": "AI 판단",
        }[kind]
        condition: Dict[str, Any] = {
            "name": self._condition_name(source, label),
            "cond_type": kind,
            "trigger_mode": str(source.get("trigger_mode") or "always"),
        }
        if condition["trigger_mode"] not in {"always", "appear", "disappear"}:
            self._error(path + ".trigger_mode", "always/appear/disappear 중 하나여야 합니다.")
            condition["trigger_mode"] = "always"
        regions = self._regions(
            self._alias_value(source, "regions", "region"), path + ".region")
        if regions:
            condition["search_regions"] = regions
        poll = source.get("poll_seconds")
        if poll is not None:
            seconds = self._number(poll)
            if seconds is None or seconds < 0.05:
                self._error(path + ".poll_seconds", "확인 주기는 0.05초 이상이어야 합니다.")
            else:
                condition.update({"poll_interval": seconds, "poll_interval_unit": "s"})

        if kind == "text":
            targets = [str(item).strip() for item in self._list(
                self._alias_value(source, "texts", "text")) if str(item).strip()]
            if not targets:
                self._error(path + ".text", "찾을 텍스트가 필요합니다.", {"type": "text", "text": "생성 완료"})
                return None
            # 새로 만드는 글자 조건은 낱말 시작부터 맞춘다('완료'가 '미완료'에 안 걸림, 4차 점검 A3).
            condition.update({"texts": targets, "match_mode": source.get("match", "any"), "text_match": "word"})
            self._quality["ocr_targets"].extend(targets)
        elif kind == "image":
            names = self._list(self._alias_value(source, "images", "image"))
            images = []
            for index, name in enumerate(names):
                encoded = self._read_image(name, f"{path}.image[{index}]")
                if encoded:
                    images.append(encoded)
                    self._quality["image_targets"].append(str(name))
            if not images:
                if not names:
                    self._error(path + ".image", "찾을 이미지 filename이 필요합니다.")
                return None
            threshold = self._number(source.get("threshold", 0.8))
            if threshold is None or not 0.1 <= threshold <= 1:
                self._error(path + ".threshold", "유사도는 0.1~1 사이여야 합니다.")
                threshold = 0.8
            condition.update({
                "images": images, "match_mode": source.get("match", "any"),
                "threshold": threshold,
            })
        elif kind == "variable":
            name = str(source.get("variable") or source.get("variable_name") or "").strip()
            operator = str(source.get("operator") or "==")
            if name not in self.state["variables"]:
                self._error(
                    path + ".variable", f"먼저 top-level variables에 숫자 변수 '{name}'를 정의하세요.",
                    {"variables": {name or "완료": 0}},
                )
                return None
            if operator not in {"==", ">=", "<=", ">", "<"}:
                self._error(path + ".operator", "==, >=, <=, >, < 중 하나여야 합니다.")
                return None
            target = self._finite_number(source.get("value"))
            if target is None:
                self._error(path + ".value", "비교할 숫자가 필요합니다.")
                return None
            condition.update({"var_name": name, "var_operator": operator, "var_value": target})
        elif kind == "time":
            mode = str(source.get("mode") or "once")
            if mode not in {"once", "daily"}:
                self._error(path + ".mode", "시간 조건 mode는 once 또는 daily여야 합니다.")
                return None
            clock = str(source.get("time") or "").strip()
            if not _CLOCK_RE.fullmatch(clock):
                self._error(path + ".time", "00:00:00~23:59:59 범위의 HH:MM:SS 시각이 필요합니다.")
                return None
            scheduled_date = source.get("date")
            if mode == "once" and not self._valid_date(scheduled_date):
                self._error(path + ".date", "once 시간 조건에는 유효한 YYYY-MM-DD 날짜가 필요합니다.")
                return None
            condition.update({
                "time_mode": mode, "scheduled_time": clock,
                "scheduled_date": scheduled_date if mode == "once" else None,
            })
            if mode == "daily" and source.get("weekdays"):
                from macro_core import parse_weekdays
                try:
                    days = parse_weekdays(source.get("weekdays"))
                except ValueError as exc:
                    self._error(path + ".weekdays", f"{exc} (0=월~6=일)")
                    return None
                if days:
                    condition["weekdays"] = days    # 없으면 매일
        elif kind == "signal":
            name = str(source.get("signal") or source.get("signal_name") or "").strip()
            expect = str(source.get("expect") or "ok")
            if not name or expect not in {"ok", "error", "any"}:
                self._error(path, "signal에는 이름과 ok/error/any expect가 필요합니다.")
                return None
            condition.update({"signal_name": name, "signal_expect": expect})
        else:
            import judgment
            prompt = str(source.get("prompt") or "").strip()
            # 4.0c: 형식 있는 판단. output이 없으면 예전 예/아니오 판단(choices 두 개 필수).
            raw_output = None
            if any(key in source for key in ("output", "into", "options", "min", "max", "max_length")):
                raw_output = {"type": source.get("output", "boolean")}
                for key in ("into", "options", "min", "max", "max_length"):
                    if key in source:
                        raw_output[key] = source[key]
            raw_ask = source.get("ask")
            if isinstance(raw_ask, str):
                raw_ask = [part.strip() for part in raw_ask.split(",") if part.strip()]
            try:
                output = judgment.normalize_output(raw_output)
                executors = judgment.normalize_executors(raw_ask) if raw_ask is not None else None
            except judgment.JudgmentSpecError as exc:
                self._error(path, str(exc), {"do": "agent_decision", "prompt": "처리할 주문은?",
                                             "output": "choice", "options": ["#1042", "#1043"],
                                             "into": "선택한_주문"})
                return None
            choices = [
                str(item).strip() for item in self._list(source.get("choices"))
                if str(item).strip()
            ]
            if output["type"] == "boolean" and not prompt or (output["type"] == "boolean" and len(choices) != 2):
                self._error(
                    path, "AI 판단에는 prompt와 정확히 두 개의 choices가 필요합니다.",
                    {"do": "agent_decision", "prompt": "완료됐나요?", "choices": ["예", "아니오"]},
                )
                return None
            if not prompt:
                self._error(path + ".prompt", "AI 판단에는 prompt가 필요합니다.")
                return None
            if output["type"] != "boolean" and source.get("choices") is not None:
                self._error(path + ".choices", "choices는 예/아니오 판단에만 사용합니다 - 후보는 options로 입력하세요.")
                return None
            if output.get("into"):
                # 간단 단계의 변수 초기값은 숫자뿐이라 글자 변수를 미리 선언할 길이 없다. 결과를 담을
                # 변수는 이 판단 단계가 형식에 맞는 빈 시작값으로 만든다(이미 있으면 형식만 검사).
                if output["into"] not in self.state["variables"]:
                    seed = "" if output["type"] in ("text", "choice") else 0.0
                    self.state["variables"][output["into"]] = seed
                    self.state["variable_initial"][output["into"]] = seed
                problem = judgment.store_problem(output, self.state["variables"])
                if problem:
                    self._error(path + ".into", problem)
                    return None
            condition.update({"agent_prompt": prompt,
                              "agent_choices": choices if output["type"] == "boolean" else ["예", "아니오"]})
            if output != {"type": "boolean"}:
                condition["agent_output"] = output
            if executors is not None and executors != list(judgment.DEFAULT_EXECUTORS):
                condition["agent_executors"] = executors
            photo = source.get("photo_window")
            if isinstance(photo, dict) and str(photo.get("title") or "").strip():
                condition["agent_photo_window"] = {"title": str(photo["title"]).strip(),
                                                   "process": str(photo.get("process") or "")}
            self._quality["uses_agent_decisions"] = True

        if kind in {"text", "image"} and condition.get("match_mode") not in {"any", "all"}:
            self._error(path + ".match", "match는 any 또는 all이어야 합니다.")
            condition["match_mode"] = "any"
        index = len(self.state["conditions"])
        self.state["conditions"].append(condition)
        if source.get("success") and kind not in {"agent", "signal"}:
            self._success_conditions.append(condition["name"])
        return index

    def _step_timing(self, step: Dict[str, Any], path: str) -> Dict[str, Any]:
        timing: Dict[str, Any] = {
            "interval_mode": "fixed", "interval": 0.0, "interval_unit": "s",
            "loop_mode": "once", "loop_count": 1,
            "loop_duration": 60.0, "loop_duration_unit": "s",
        }
        wait_after = step.get("wait_after")
        if wait_after is not None:
            seconds = self._number(wait_after)
            if seconds is None:
                self._error(path + ".wait_after", "대기 시간은 0 이상의 초 단위 숫자여야 합니다.")
            else:
                timing["interval"] = seconds
        repeat = step.get("repeat")
        if repeat is not None:
            if isinstance(repeat, int) and not isinstance(repeat, bool) and repeat >= 1:
                timing.update({"loop_mode": "count", "loop_count": repeat})
            elif isinstance(repeat, dict) and self._number(repeat.get("duration_seconds")) is not None:
                duration = self._number(repeat.get("duration_seconds"))
                if duration > 0:
                    timing.update({"loop_mode": "duration", "loop_duration": duration})
                else:
                    self._error(path + ".repeat.duration_seconds", "반복 시간은 0보다 커야 합니다.")
            else:
                self._error(
                    path + ".repeat", "반복은 1 이상의 정수 또는 duration_seconds 객체여야 합니다.",
                    {"repeat": 3},
                )
        return timing

    def _reject_non_action_modifiers(
        self, step: Dict[str, Any], path: str, step_name: str,
    ):
        for field in ("wait_after", "repeat", "retry"):
            if field in step:
                self._error(
                    f"{path}.{field}",
                    f"{step_name} 단계에는 실행 액션용 {field} 옵션을 사용할 수 없습니다.",
                )

    def _apply_retry(self, action: Dict[str, Any], retry: Any, path: str):
        if retry is None:
            return
        if not isinstance(retry, dict):
            self._error(path + ".retry", "retry는 조건과 횟수를 저장한 객체여야 합니다.")
            return
        condition_source = retry.get("condition")
        if not isinstance(condition_source, dict):
            condition_source = {
                key: value for key, value in retry.items()
                if key in {"type", "text", "texts", "image", "images", "variable",
                           "operator", "value", "region", "regions", "threshold", "match"}
            }
        index = self._add_condition(condition_source, path + ".retry.condition")
        maximum = retry.get("max", 3)
        timeout = self._number(retry.get("timeout_seconds", 3))
        on_fail = str(retry.get("on_fail") or "continue")
        expect = str(retry.get("expect") or "appear")
        if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
            self._error(path + ".retry.max", "재시도 횟수는 1 이상의 정수여야 합니다.")
            maximum = 3
        if timeout is None:
            self._error(path + ".retry.timeout_seconds", "재시도 제한 시간은 0 이상의 숫자여야 합니다.")
            timeout = 3.0
        if on_fail not in _ON_FAIL:
            self._error(path + ".retry.on_fail", "continue/stop/break_cycle 중 하나여야 합니다.")
            on_fail = "continue"
        if expect not in {"appear", "disappear"}:
            self._error(path + ".retry.expect", "appear 또는 disappear 중 하나여야 합니다.")
            expect = "appear"
        if index is not None:
            action.update({
                "retry_enabled": True, "retry_cond_index": index,
                "retry_expect": expect,
                "retry_timeout": timeout, "retry_timeout_unit": "s",
                "retry_max": maximum, "retry_on_fail": on_fail,
            })
            self._quality["uses_retries"] = True

    def _add_action(self, step: Dict[str, Any], path: str, spec: Dict[str, Any], label: str):
        self._action_counter += 1
        action_id = f"quick_action_{self._action_counter}"
        action = dict(spec)
        action.update({"id": action_id, "name": self._action_name(step, label)})
        action.setdefault("coords", [])
        self._apply_retry(action, step.get("retry"), path)
        self.state["actions"][action_id] = action
        self.state["action_order"].append(action_id)
        return {"action_id": action_id, **self._step_timing(step, path)}

    def _point(self, value: Any, path: str) -> Optional[List[int]]:
        if not isinstance(value, list) or len(value) != 2:
            self._error(path, "좌표는 [x,y] 두 값이어야 합니다.")
            return None
        parsed = [self._integer_coordinate(item) for item in value]
        if any(item is None for item in parsed):
            self._error(path, "좌표 x,y는 정수여야 합니다.")
            return None
        return parsed

    def _relative_ok(self, step: Dict[str, Any], path: str, spec: Dict[str, Any]) -> bool:
        """relative=true면 click과 같은 규칙: in_window 안에서만, 엔진의 coord_space=relative."""
        relative = step.get("relative", False)
        if not isinstance(relative, bool):
            self._error(path + ".relative", "relative는 true 또는 false여야 합니다.")
            return False
        if not relative:
            self._quality["fixed_coordinate_steps"] += 1
            return True
        if not self._in_window_scope:
            self._error(path + ".relative", "창 기준 좌표(relative)는 in_window 단계 안에서만 사용할 수 있습니다.")
            return False
        spec["coord_space"] = "relative"
        self._quality["window_relative_steps"] += 1
        return True

    def _compile_local_step(
        self, step: Dict[str, Any], path: str, target: List[Dict[str, Any]],
    ):
        raw_do = str(step.get("do") or "").strip().lower()
        do = self._ALIASES.get(raw_do)
        if not do:
            self._error(
                path + ".do", f"지원하지 않는 동작입니다: {raw_do or '(비어 있음)'}",
                {"do": "click_text", "text": "다운로드"},
            )
            return

        if do in {"wait", "set_variable", "wait_for", "wait_for_text",
                  "wait_for_image", "agent_decision", "repeat", "in_window"}:
            self._reject_non_action_modifiers(step, path, raw_do)

        alias_pairs = []
        if do == "click_text":
            alias_pairs.append(("text", "texts"))
        elif do == "click_image":
            alias_pairs.append(("image", "images"))
        if do in {"click_text", "click_image"}:
            alias_pairs.append(("region", "regions"))
        if self._reject_alias_conflicts(step, path, alias_pairs):
            return

        if do == "wait":
            seconds = self._number(step.get("seconds"))
            if seconds is None:
                self._error(path + ".seconds", "wait에는 0 이상의 seconds가 필요합니다.", {"do": "wait", "seconds": 1})
            elif not target or "action_id" not in target[-1]:
                self._error(path, "wait는 바로 앞 실행 동작 뒤에만 놓을 수 있습니다. 앞 동작의 wait_after를 사용해도 됩니다.")
            else:
                # wait is a sequential step. The engine stores it as the previous action's
                # interval, so consecutive waits (or wait_after + wait) must accumulate instead
                # of silently replacing the time already requested.
                previous = self._number(target[-1].get("interval", 0.0)) or 0.0
                target[-1].update({
                    "interval_mode": "fixed",
                    "interval": previous + seconds,
                    "interval_unit": "s",
                })
            return

        if do == "set_variable":
            name = str(step.get("variable") or "").strip()
            operator = str(step.get("operator") or "=")
            expression = str(step.get("expression") or "").strip()
            if name not in self.state["variables"]:
                self._error(path + ".variable", f"top-level variables에 '{name}'를 먼저 정의하세요.")
                return
            if expression:
                try:
                    validate_variable_expression(expression)
                except VariableExpressionError as exc:
                    self._error(path + ".expression", str(exc))
                    return
                missing = sorted(
                    self._expression_variable_refs(expression)
                    - set(self.state["variables"])
                )
                if missing:
                    self._error(
                        path + ".expression",
                        "수식에 정의되지 않은 변수가 있습니다: " + ", ".join(missing),
                    )
                    return
                target.append({
                    "type": "variable_edit",
                    "name": step.get("name") or f"{name} := {expression}",
                    "var_edit_name": name,
                    "var_edit_operator": "expr",
                    "var_edit_expression": expression,
                })
                self._quality["uses_variables"] = True
                return
            if operator not in {"=", "+", "-", "*", "/", "%"}:
                self._error(path + ".operator", "=, +, -, *, /, % 중 하나여야 합니다.")
                return
            value = self._finite_number(step.get("value"))
            if value is None:
                self._error(path + ".value", "변수에 적용할 숫자가 필요합니다.")
                return
            target.append({
                "type": "variable_edit", "name": step.get("name") or f"{name} {operator} {value:g}",
                "var_edit_name": name, "var_edit_operator": operator, "var_edit_value": value,
            })
            self._quality["uses_variables"] = True
            return

        if do in {"wait_for", "wait_for_text", "wait_for_image", "agent_decision", "repeat",
                  "in_window"}:
            self._error(
                path, f"{raw_do}는 repeat·in_window 안이 아니라 top-level steps에서 사용하세요.",
            )
            return

        spec: Optional[Dict[str, Any]] = None
        label = raw_do
        if do == "click_text":
            texts = [
                str(item).strip() for item in self._list(
                    self._alias_value(step, "texts", "text"))
                if str(item).strip()
            ]
            if not texts:
                self._error(path + ".text", "클릭할 OCR 텍스트가 필요합니다.", {"do": "click_text", "text": "다운로드"})
                return
            mode = str(step.get("mode") or "best")
            button = str(step.get("button") or "left")
            not_found = str(step.get("not_found") or "stop")
            if mode not in _CLICK_MODES:
                self._error(path + ".mode", "best 또는 all 중 하나여야 합니다.")
            if button not in _CLICK_BUTTONS:
                self._error(path + ".button", "left/right/middle 중 하나여야 합니다.")
            if not_found not in _NOT_FOUND:
                self._error(path + ".not_found", "skip 또는 stop 중 하나여야 합니다.")
            spec = {
                "type": "find_click", "target_type": "text", "texts": texts,
                "search_regions": self._regions(
                    self._alias_value(step, "region", "regions"), path + ".region"),
                "click_mode": mode, "click_button": button,
                "not_found_action": not_found, "repeat_mode": "once",
            }
            self._quality["ocr_targets"].extend(texts)
            label = f"'{texts[0]}' 클릭"
        elif do == "click_image":
            names = self._list(self._alias_value(step, "images", "image"))
            images = [encoded for index, name in enumerate(names)
                      if (encoded := self._read_image(name, f"{path}.image[{index}]"))]
            if not images:
                if not names:
                    self._error(path + ".image", "클릭할 이미지 filename이 필요합니다.")
                return
            threshold = self._number(step.get("threshold", 0.8))
            mode = str(step.get("mode") or "best")
            button = str(step.get("button") or "left")
            not_found = str(step.get("not_found") or "stop")
            if threshold is None or not 0.1 <= threshold <= 1:
                self._error(path + ".threshold", "유사도는 0.1~1 사이여야 합니다.")
                threshold = 0.8
            if mode not in _CLICK_MODES:
                self._error(path + ".mode", "best 또는 all 중 하나여야 합니다.")
            if button not in _CLICK_BUTTONS:
                self._error(path + ".button", "left/right/middle 중 하나여야 합니다.")
            if not_found not in _NOT_FOUND:
                self._error(path + ".not_found", "skip 또는 stop 중 하나여야 합니다.")
            spec = {
                "type": "find_click", "target_type": "image", "images": images,
                "threshold": threshold,
                "search_regions": self._regions(
                    self._alias_value(step, "region", "regions"), path + ".region"),
                "click_mode": mode, "click_button": button,
                "not_found_action": not_found, "repeat_mode": "once",
            }
            self._quality["image_targets"].extend(str(item) for item in names)
            label = "이미지 클릭"
        elif do == "click":
            point = step.get("at")
            if not isinstance(point, list) or len(point) != 2:
                self._error(path + ".at", "좌표는 [x,y] 두 값이어야 합니다. 가능하면 click_text/image를 사용하세요.")
                return
            parsed = [self._integer_coordinate(value) for value in point]
            if any(value is None for value in parsed):
                self._error(path + ".at", "좌표 x,y는 정수여야 합니다.")
                return
            coords = [parsed]
            button = step.get("button", "left")
            if button not in {"left", "right", "middle"}:
                self._error(path + ".button", "left/right/middle 중 하나여야 합니다.")
                return
            spec = {"type": {"left": "single", "right": "right", "middle": "middle"}[button], "coords": coords}
            double = step.get("double", False)
            if not isinstance(double, bool):
                self._error(path + ".double", "double은 true 또는 false여야 합니다.")
                return
            if double:
                if button != "left":
                    self._error(path + ".double", "더블클릭은 왼쪽 버튼만 됩니다.")
                    return
                spec["double"] = True
            relative = step.get("relative", False)
            if not isinstance(relative, bool):
                self._error(path + ".relative", "relative는 true 또는 false여야 합니다.")
                return
            if relative:
                if not self._in_window_scope:
                    self._error(
                        path + ".relative",
                        "창 기준 좌표(relative)는 in_window 단계 안에서만 사용할 수 있습니다.",
                        {"do": "in_window", "window": {"title": "메모장"},
                         "steps": [{"do": "click", "at": [40, 60], "relative": True}]},
                    )
                    return
                # 엔진의 기존 창 기준 좌표와 같다: 바인딩된 창의 클라이언트 원점 + at.
                spec["coord_space"] = "relative"
                self._quality["window_relative_steps"] += 1
                label = "창 기준 좌표 클릭"
            else:
                self._quality["fixed_coordinate_steps"] += 1
                label = "고정 좌표 클릭"
        elif do == "browser":
            op = str(step.get("op") or "").strip()
            if step.get("backend", "managed") != "managed":
                self._error(path + ".backend", "간단 browser 단계의 방식은 managed만 지원합니다.")
                return
            if op not in {"goto", "click", "fill", "read", "wait_for", "exists", "wait_download"}:
                self._error(path + ".op", "관리형 browser 동작은 goto/click/fill/read/wait_for/exists/wait_download 중 하나여야 합니다.")
                return
            if any(field in step for field in ("port", "tab", "selector", "script")):
                self._error(path, "관리형 browser에는 port/tab/selector/script를 사용할 수 없습니다.")
                return
            spec = {"type": "browser", "backend": "managed", "op": op}
            if op == "goto":
                url = str(step.get("url") or "").strip()
                if not url:
                    self._error(path + ".url", "browser 이동 주소가 필요합니다.")
                    return
                if any(field in step for field in ("by", "role", "target", "value", "into")):
                    self._error(path, "browser goto에는 대상·입력값·결과 변수를 지정할 수 없습니다.")
                    return
                spec["url"] = url
            elif op == "wait_download":
                # 📥 앞 클릭이 시작한 받기가 끝날 때까지 - 대상은 없고 받은 경로를 into에(4차 점검 A9)
                if any(field in step for field in ("by", "role", "target", "value")):
                    self._error(path, "browser wait_download에는 대상·입력값을 지정할 수 없습니다.")
                    return
                if step.get("into"):
                    spec["var_name"] = str(step["into"]).strip()
            else:
                kind = str(step.get("by") or "").strip()
                target_value = str(step.get("target") or "").strip()
                if kind not in {"role", "text", "label", "placeholder", "test_id", "css"}:
                    self._error(path + ".by", "browser 대상 방식은 role/text/label/placeholder/test_id/css 중 하나여야 합니다.")
                    return
                if not target_value and not (kind == "role" and op in ("read", "exists", "wait_for")):
                    # 종류(role)로 읽기·확인·기다리기만 이름 없이 '첫 번째 것'을 쓴다(managed_browser.name_optional)
                    self._error(path + ".target", "browser 대상 이름이 필요합니다.")
                    return
                spec.update({"target_kind": kind, "target_value": target_value})
                if kind == "role":
                    role = str(step.get("role") or "").strip()
                    if not role:
                        self._error(path + ".role", "browser by=role에는 역할 이름이 필요합니다.")
                        return
                    spec["target_role"] = role
                elif step.get("role"):
                    self._error(path + ".role", "browser role은 by=role에서만 사용할 수 있습니다.")
                    return
                if op == "fill":
                    if "value" not in step:
                        self._error(path + ".value", "browser fill에는 입력값이 필요합니다.")
                        return
                    spec["value"] = str(step["value"])
                elif "value" in step:
                    self._error(path + ".value", "browser fill 이외의 동작에는 value를 사용할 수 없습니다.")
                    return
                if op in {"read", "exists"}:
                    if step.get("into"):
                        spec["var_name"] = str(step["into"]).strip()
                elif "into" in step:
                    self._error(path + ".into", "browser read/exists에만 결과 변수를 지정할 수 있습니다.")
                    return
            if "timeout_seconds" in step:
                timeout = self._finite_number(step["timeout_seconds"])
                if timeout is None or timeout <= 0:
                    self._error(path + ".timeout_seconds", "browser 제한 시간은 0보다 큰 유한한 숫자여야 합니다.")
                    return
                spec.update({"timeout": timeout, "timeout_unit": "s"})
            # 기본은 멈춤 - click_text·shell 같은 다른 간단 단계와 같다. 엔진 기본값(계속)을
            # 따르면 빗나간 클릭 뒤에도 다음 단계로 가고, AI에게는 실행이 completed로 보고된다.
            on_error = step.get("on_error", "stop")
            if on_error not in {"stop", "continue", "ask"}:
                self._error(path + ".on_error", "browser 오류 처리는 stop/continue/ask 중 하나여야 합니다.")
                return
            spec["on_error"] = on_error
            label = f"브라우저 {op}"
        elif do == "open_url":
            url = str(step.get("url") or "").strip()
            if not url:
                self._error(path + ".url", "열 URL이 필요합니다.", {"do": "open_url", "url": "https://example.com"})
                return
            browser = str(step.get("browser_path") or "").strip()
            spec = {"type": "launch", "path": browser or url}
            if browser:
                spec["args"] = url
            label = "웹페이지 열기"
        elif do == "launch":
            executable = str(step.get("path") or "").strip()
            if not executable:
                self._error(path + ".path", "실행할 프로그램·파일·폴더 경로가 필요합니다.")
                return
            spec = {"type": "launch", "path": executable}
            if step.get("args"):
                spec["args"] = str(step["args"])
            label = "프로그램 실행"
        elif do == "shell":
            command = str(step.get("command") or "").strip()
            if not command:
                self._error(path + ".command", "PowerShell 명령이 필요합니다.")
                return
            # 엔진의 run_command 그대로. 4.3: 셸 종류·작업 폴더·제한 시간만 최소로 연다(기본은 예전과 같다).
            shell = str(step.get("shell") or "powershell").strip().lower()
            if shell not in command_shells.NAMES:
                self._error(path + ".shell", "shell은 powershell(Windows PowerShell 5.1)·cmd·bash(Git Bash)·pwsh(PowerShell 7) 중 하나입니다.")
                return
            if command_shells.multiline_cmd(shell, command):
                self._error(path + ".command", "CMD는 여러 줄 명령의 첫 줄만 실행합니다. shell을 powershell로 변경하거나 &&로 연결해 한 줄로 입력하세요.")
                return
            # 기본은 멈춤(예전과 같다). AI가 '실패하면 물어보기'(ask)나 '계속'을 고를 수 있다.
            on_error = step.get("on_error", "stop")
            if on_error not in {"stop", "continue", "ask"}:
                self._error(path + ".on_error", "shell 오류 처리는 stop/continue/ask 중 하나여야 합니다.")
                return
            spec = {
                "type": "run_command", "command": command,
                "shell": shell, "wait": step.get("wait", True) is not False, "on_error": on_error,
            }
            if step.get("working_dir"):
                spec["working_dir"] = str(step["working_dir"])
            if step.get("timeout_seconds") is not None:
                timeout = self._number(step.get("timeout_seconds"))
                if timeout is None or timeout <= 0:
                    self._error(path + ".timeout_seconds", "제한 시간은 0보다 큰 초 단위 숫자여야 합니다.")
                    return
                spec.update(timeout=timeout, timeout_unit="s")
            self._quality["uses_shell"] = True
            label = command_shells.LABELS[shell] + " 실행"
        elif do == "ai_task":
            # 🤖 AI에게 일 시키기(엔진 _run_ai_task). 실행할 때마다 사람이 보낼 글을 확인한다 - 여기서는 모양만 본다.
            ai = str(step.get("ai") or "").strip()
            if ai not in ("claude_cli", "codex_cli"):
                self._error(path + ".ai", "ai는 claude_cli(Claude Code) 또는 codex_cli(Codex)입니다.",
                            {"do": "ai_task", "ai": "codex_cli", "prompt": "README의 오타를 수정해 주세요", "folder": "C:\\작업"})
                return None
            prompt = str(step.get("prompt") or "").strip()
            folder = str(step.get("folder") or "").strip()
            if not prompt or len(prompt) > 8000:
                self._error(path + ".prompt", "AI에게 전송할 프롬프트를 1~8000자로 입력해 주세요.")
                return None
            if "${비밀:" in prompt.replace(" ", ""):
                self._error(path + ".prompt", "저장한 보안 키는 AI에게 전송하지 않습니다. 글에서 ${비밀:…}을 제외하세요.")
                return None
            if not folder:
                self._error(path + ".folder", "AI가 일할 폴더가 필요합니다.")
                return None
            spec = {"type": "ai_task", "provider": ai, "prompt": prompt, "working_dir": folder,
                    "allow_edits": step.get("edits") is True}
            if step.get("timeout_seconds") is not None:
                timeout = self._number(step.get("timeout_seconds"))
                if timeout is None or timeout <= 0:
                    self._error(path + ".timeout_seconds", "제한 시간은 0보다 큰 초 단위 숫자여야 합니다.")
                    return None
                spec.update(timeout=timeout, timeout_unit="s")
            if step.get("into"):
                spec["output_var"] = str(step["into"]).strip()
            self._quality["uses_shell"] = True
            label = "AI에게 작업 요청"
        elif do == "file":
            # 엔진의 파일 작업 그대로. 검사는 스크립트 문장과 같은 표(작업마다 뜻이 있는 칸)를 쓴다.
            op = str(step.get("op") or "").strip()
            if op not in ("write", "append", "replace", "delete", "move", "copy", "mkdir"):
                self._error(path + ".op", "file의 op는 write/append/replace/delete/move/copy/mkdir 중 하나입니다.",
                            {"do": "file", "op": "write", "path": "바탕화면\\메모.txt", "content": "내용"})
                return
            file_target = str(step.get("path") or "").strip()
            if not file_target:
                self._error(path + ".path", "파일 경로가 필요합니다.")
                return
            if op in ("move", "copy") and not str(step.get("dest") or "").strip():
                self._error(path + ".dest", "이동·복사에는 목적지(dest)가 필요합니다.")
                return
            if op == "replace" and not step.get("find"):
                self._error(path + ".find", "텍스트 변경하기에는 찾을 텍스트(find)가 필요합니다.")
                return
            on_error = step.get("on_error", "stop")
            if on_error not in {"stop", "continue", "ask"}:
                self._error(path + ".on_error", "파일 작업 오류 처리는 stop/continue/ask 중 하나여야 합니다.")
                return
            spec = {"type": "file_op", "op": op, "path": file_target, "on_error": on_error}
            for key in ("dest", "content", "find", "encoding"):
                if step.get(key) not in (None, "") and key in _FILE_STEP_FIELDS[op]:
                    spec[key] = str(step[key])
            for key in ("overwrite", "replace_all", "permanent"):
                if step.get(key) and key in _FILE_STEP_FIELDS[op]:
                    spec[key] = True
            label = {"write": "파일 쓰기", "append": "파일에 이어 쓰기", "replace": "파일 속 텍스트 변경", "delete": "파일 삭제",
                     "move": "파일 이동", "copy": "파일 복사", "mkdir": "폴더 만들기"}[op]
        elif do == "type":
            file_path = step.get("file")
            text = step.get("text")
            if file_path is not None and text is not None:
                self._error(path, "type에는 text와 file 중 하나만 사용할 수 있습니다.")
                return
            if file_path is None and text is None:
                self._error(
                    path, "type에는 text 또는 file이 필요합니다.",
                    {"do": "type", "file": "${프롬프트파일}"},
                )
                return
            if file_path is not None:
                resolved_path = str(file_path)
                if not resolved_path.strip():
                    self._error(path + ".file", "붙여넣을 파일 경로는 비어 있을 수 없습니다.")
                    return
                spec = {
                    "type": "paste", "source": "file", "path": resolved_path,
                    "encoding": str(step.get("encoding") or "utf-8-sig"),
                }
                label = "파일 내용 붙여넣기"
            else:
                resolved_text = str(text)
                if not resolved_text:
                    self._error(path + ".text", "붙여넣을 텍스트는 비어 있을 수 없습니다.")
                    return
                spec = {"type": "paste", "source": "text", "text": resolved_text}
                label = "텍스트 붙여넣기"
        elif do == "scroll":
            # 엔진의 scroll_up/scroll_down 그대로: at이 있으면 그 자리에서, 없으면 지금 마우스 자리에서.
            direction = str(step.get("direction") or "").strip().lower()
            if direction not in {"up", "down"}:
                self._error(path + ".direction", "scroll의 direction은 up 또는 down이어야 합니다.",
                            {"do": "scroll", "direction": "down", "amount": 3})
                return
            amount = step.get("amount", 3)
            if not isinstance(amount, int) or isinstance(amount, bool) or not 1 <= amount <= 100:
                self._error(path + ".amount", "amount는 1~100 사이 정수(휠 눈금 수)여야 합니다.")
                return
            point = step.get("at")
            spec = {"type": "scroll_" + direction, "scroll_amount": amount}
            if point is None:
                spec.update(coords=[[0, 0]], use_fixed_position=False)
            else:
                parsed = self._point(point, path + ".at")
                if parsed is None:
                    return
                spec.update(coords=[parsed], use_fixed_position=True)
                if not self._relative_ok(step, path, spec):
                    return
            label = "스크롤 " + ("위로" if direction == "up" else "아래로")
        elif do == "drag":
            start = self._point(step.get("from"), path + ".from")
            end = self._point(step.get("to"), path + ".to")
            if start is None or end is None:
                return
            duration = self._number(step.get("duration_seconds", 0.5))
            if duration is None or duration > 30:
                self._error(path + ".duration_seconds", "끄는 시간은 0~30초여야 합니다.")
                return
            spec = {"type": "drag", "coords": [start, end], "drag_duration": duration}
            if not self._relative_ok(step, path, spec):
                return
            label = "드래그"
        elif do == "key":
            key = str(step.get("key") or "").strip()
            modifiers = [str(item).lower() for item in self._list(step.get("modifiers"))]
            if not key:
                self._error(path + ".key", "누를 키가 필요합니다.", {"do": "key", "key": "enter"})
                return
            invalid = [item for item in modifiers if item not in _MODIFIERS]
            if invalid:
                self._error(path + ".modifiers", "modifiers는 ctrl/shift/alt만 사용할 수 있습니다.")
                return
            spec = {"type": "key_down", "key": key, "modifiers": modifiers}
            label = f"{key} 키"
        elif do == "check_file":
            file_path = str(step.get("path") or "").strip()
            if not file_path:
                self._error(path + ".path", "확인할 파일 경로가 필요합니다.", {"do": "check_file", "path": "${저장경로}"})
                return
            spec = {"type": "file_op", "op": "exists", "path": file_path, "must_exist": True, "on_error": "stop"}
            label = "결과 파일 확인"
        elif do in ("click_element", "set_element_value"):
            spec = self._element_spec(step, path, do)
            if spec is None:
                return
            label = ui_elements.describe(spec) + (" 클릭" if do == "click_element" else " 값 입력")

        if spec is not None:
            target.append(self._add_action(step, path, spec, label))

    def _element_spec(self, step: Dict[str, Any], path: str, do: str) -> Optional[Dict[str, Any]]:
        """click_element / set_element_value → 엔진 ui_element 액션. 종류(role)와 이름(name)으로 찾는다.
        id는 같은 이름이 여럿일 때 고르는 데만 쓴다(이름이 없을 때만 id로 찾는다)."""
        example = {"do": "in_window", "window": {"title": "메모장"},
                   "steps": [{"do": "click_element", "element": {"role": "단추", "name": "저장"}}]}
        if not self._in_window_scope:
            self._error(path, f"{do}는 in_window 단계 안에서만 사용할 수 있습니다(어느 창에서 찾을지 알아야 합니다).",
                        example)
            return None
        element = step.get("element")
        if not isinstance(element, dict):
            self._error(path + ".element", "element 객체(role, name, id)가 필요합니다.", example)
            return None
        unknown = sorted(set(element) - {"role", "name", "id"})
        if unknown:
            self._error(path + ".element", "element에는 role, name, id만 사용할 수 있습니다: " + ", ".join(unknown))
            return None
        values = {key: element.get(key, "") for key in ("role", "name", "id")}
        if any(not isinstance(v, str) for v in values.values()):
            self._error(path + ".element", "role, name, id는 텍스트여야 합니다.")
            return None
        role, name, element_id = (values[k].strip() for k in ("role", "name", "id"))
        if not role:
            self._error(path + ".element.role", "요소 종류(role, 예: 단추·편집)가 필요합니다.", example)
            return None
        if not name and not element_id:
            self._error(path + ".element.name", "요소 이름(name)이 필요합니다. 이름이 없는 요소만 id로 찾을 수 있습니다.")
            return None
        spec: Dict[str, Any] = {"type": "ui_element", "op": "click" if do == "click_element" else "set_value",
                                "element_role": role, "element_name": name}
        if element_id:
            spec["element_id"] = element_id
        if do == "set_element_value":
            value = step.get("value")
            if not isinstance(value, str):
                self._error(path + ".value", "입력할 값(value) 텍스트가 필요합니다. ${입력이름}도 사용할 수 있습니다.")
                return None
            spec["value"] = value
        timeout = self._number(step.get("timeout_seconds", 10))
        if timeout is None or not 0 < timeout <= 120:
            self._error(path + ".timeout_seconds", "요소를 대기 시간은 0보다 크고 120초 이하여야 합니다.")
            return None
        not_found = str(step.get("not_found") or "stop")
        if not_found not in _NOT_FOUND:
            self._error(path + ".not_found", "skip 또는 stop 중 하나여야 합니다.")
            return None
        spec.update(timeout=timeout, timeout_unit="s", not_found_action=not_found)
        self._quality["element_steps"] += 1
        return spec

    def _new_cycle(
        self, steps: List[Dict[str, Any]], *, name: Optional[str] = None,
    ) -> int:
        self._cycle_counter += 1
        cycle_name = self._unique_name(
            name, self._cycle_names, f"저장 작업 {self._cycle_counter}")
        cycle = {
            "name": cycle_name,
            "loop_mode": "once", "loop_count": 1,
            "loop_duration": 60.0, "loop_duration_unit": "s",
            "actions": steps,
        }
        index = len(self.state["cycles"])
        self.state["cycles"].append(cycle)
        return index

    @staticmethod
    def _cycle_item(index: int, *, count: int = 1, duration: Optional[float] = None):
        item = {
            "type": "cycle", "cycle_index": index,
            "loop_mode": "once", "loop_count": 1,
            "loop_duration": 60.0, "loop_duration_unit": "s",
            "interval_mode": "fixed", "interval": 0.0, "interval_unit": "s",
        }
        if duration is not None:
            item.update({"loop_mode": "duration", "loop_duration": duration})
        elif count > 1:
            item.update({"loop_mode": "count", "loop_count": count})
        return item

    def _flush(self, pending: List[Dict[str, Any]], name: Optional[str] = None):
        if not pending:
            return
        index = self._new_cycle(copy.deepcopy(pending), name=name)
        self.state["global_sequence"].append(self._cycle_item(index))
        pending.clear()

    def _compile_wait_for(self, step: Dict[str, Any], path: str):
        raw_do = str(step.get("do") or "wait_for")
        self._reject_non_action_modifiers(step, path, raw_do)
        if raw_do == "wait_for_text":
            source = dict(step)
            source["type"] = "text"
        elif raw_do == "wait_for_image":
            source = dict(step)
            source["type"] = "image"
        elif raw_do == "agent_decision":
            source = dict(step)
            source["type"] = "agent"
        else:
            if isinstance(step.get("condition"), dict):
                # 공통 스키마의 name/success/poll_seconds/trigger_mode 등은 단계
                # 바깥에 둘 수 있다. 중첩 condition이 같은 값을 지정하면 그것을 우선한다.
                source = dict(step)
                source.update(step["condition"])
                source.pop("condition", None)
            else:
                source = dict(step)
        index = self._add_condition(source, path)
        timeout = self._number(step.get("timeout_seconds", 0))
        on_timeout = str(step.get("on_timeout") or "stop")
        if timeout is None:
            self._error(path + ".timeout_seconds", "제한 시간은 0 이상의 숫자여야 합니다.")
            timeout = 0.0
        if on_timeout not in _ON_TIMEOUT:
            self._error(path + ".on_timeout", "지원하지 않는 제한시간 후 동작입니다.")
            on_timeout = "stop"
        if index is not None:
            self.state["global_sequence"].append({
                "type": "trigger", "condition_index": index, "is_background": False,
                "target_type": "none", "target_index": 0,
                "trigger_mode": self.state["conditions"][index].get("trigger_mode", "always"),
                "after_trigger": "resume", "timeout": timeout, "timeout_unit": "s",
                "not_detected_action": on_timeout,
            })

    def _compile_repeat(self, step: Dict[str, Any], path: str):
        self._reject_non_action_modifiers(step, path, "repeat")
        children = step.get("steps")
        if not isinstance(children, list) or not children:
            self._error(path + ".steps", "repeat에는 한 개 이상의 steps가 필요합니다.")
            return
        local_steps: List[Dict[str, Any]] = []
        for index, child in enumerate(children):
            if not isinstance(child, dict):
                self._error(f"{path}.steps[{index}]", "각 단계는 객체여야 합니다.")
                continue
            self._compile_local_step(child, f"{path}.steps[{index}]", local_steps)
        if not local_steps:
            return
        count = step.get("count", 1)
        duration = step.get("duration_seconds")
        if duration is not None and step.get("count") is not None:
            self._error(
                path,
                "repeat에는 count와 duration_seconds 중 하나만 사용할 수 있습니다.",
            )
            return
        if duration is not None:
            parsed_duration = self._number(duration)
            if parsed_duration is None or parsed_duration <= 0:
                self._error(path + ".duration_seconds", "반복 시간은 0보다 커야 합니다.")
                return
            count = 1
        else:
            parsed_duration = None
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                self._error(path + ".count", "반복 횟수는 1 이상의 정수여야 합니다.")
                return
        cycle_index = self._new_cycle(local_steps, name=step.get("name") or "반복 작업")
        self.state["global_sequence"].append(
            self._cycle_item(cycle_index, count=count, duration=parsed_duration))

    def _compile_in_window(self, step: Dict[str, Any], path: str):
        """창 하나에 묶인 단계들 = 창 바인딩이 켜진 사이클 하나.

        새 좌표 체계가 아니다. 엔진에 이미 있는 사이클 창 바인딩(title_pattern+process_name,
        실행 시작마다 창을 새로 찾고 못 찾으면 정지)과 액션의 coord_space="relative"를
        그대로 쓴다. 정렬(align)은 노출하지 않는다 - 창을 옮기는 일은 따로 승인할 일이다."""
        self._reject_non_action_modifiers(step, path, "in_window")
        window = step.get("window")
        if not isinstance(window, dict):
            self._error(
                path + ".window", "in_window에는 window 객체(title, process)가 필요합니다.",
                {"window": {"title": "메모장", "process": "notepad.exe"}},
            )
            return
        unknown = sorted(set(window) - {"title", "process"})
        if unknown:
            self._error(path + ".window", "window에는 title과 process만 사용할 수 있습니다: " + ", ".join(unknown))
            return
        title = window.get("title")
        process = window.get("process", "")
        if not isinstance(title, str) or not title.strip():
            self._error(path + ".window.title", "창 제목(일부)이 필요합니다. 비어 있으면 아무 창도 잡지 않습니다.")
            return
        if not isinstance(process, str):
            self._error(path + ".window.process", "process는 실행 파일 이름 문자열이어야 합니다.")
            return
        children = step.get("steps")
        if not isinstance(children, list) or not children:
            self._error(path + ".steps", "in_window에는 한 개 이상의 steps가 필요합니다.")
            return
        local_steps: List[Dict[str, Any]] = []
        self._in_window_scope = True
        try:
            for index, child in enumerate(children):
                if not isinstance(child, dict):
                    self._error(f"{path}.steps[{index}]", "각 단계는 객체여야 합니다.")
                    continue
                self._compile_local_step(child, f"{path}.steps[{index}]", local_steps)
        finally:
            self._in_window_scope = False
        if not local_steps:
            return
        cycle_index = self._new_cycle(local_steps, name=step.get("name") or "창 작업")
        self.state["cycles"][cycle_index]["window_binding"] = {
            "enabled": True, "title_pattern": title.strip(), "process_name": process.strip(),
            "align_enabled": False, "align_x": 0, "align_y": 0,
            "align_width": 1280, "align_height": 720,
        }
        self.state["global_sequence"].append(self._cycle_item(cycle_index))

    @staticmethod
    def _collect_refs(value: Any) -> set:
        refs = set()
        if isinstance(value, dict):
            for item in value.values():
                refs.update(SimpleWorkflowCompiler._collect_refs(item))
        elif isinstance(value, list):
            for item in value:
                refs.update(SimpleWorkflowCompiler._collect_refs(item))
        elif isinstance(value, str):
            refs.update(
                name for match in _INPUT_REF_RE.finditer(value)
                if (name := match.group(1).strip())
                and not name.startswith("비밀:")
            )
        return refs

    def compile(
        self, name: str, steps: Any, *, inputs: Optional[Dict[str, Any]] = None,
        variables: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not isinstance(steps, list) or not steps:
            self._error("steps", "한 개 이상의 단계가 필요합니다.", [{"do": "click_text", "text": "확인"}])
            raise SimpleWorkflowCompileError(self.errors)
        if len(steps) > 500:
            self._error("steps", "한 번에 저장할 수 있는 단계는 500개까지입니다.")

        if variables is not None and not isinstance(variables, dict):
            self._error("variables", "variables는 이름:초기숫자 객체여야 합니다.")
            supplied_variables = {}
        else:
            supplied_variables = variables or {}
        normalized_variable_names: Dict[str, Any] = {}
        for variable_name, raw_value in supplied_variables.items():
            value = self._finite_number(raw_value)
            if value is None:
                self._error(f"variables.{variable_name}", "변수 초기값은 숫자여야 합니다.")
                continue
            key = str(variable_name).strip()
            if not key:
                self._error("variables", "빈 변수 이름은 사용할 수 없습니다.")
                continue
            if key in normalized_variable_names:
                self._error(
                    f"variables.{variable_name}",
                    f"앞뒤 공백을 제외하면 이미 정의된 변수 이름과 같습니다: "
                    f"{normalized_variable_names[key]}",
                )
                continue
            normalized_variable_names[key] = variable_name
            self.state["variables"][key] = value
            self.state["variable_initial"][key] = value

        pending: List[Dict[str, Any]] = []
        for index, step in enumerate(steps):
            path = f"steps[{index}]"
            if not isinstance(step, dict):
                self._error(path, "각 단계는 do를 가진 객체여야 합니다.")
                continue
            do = self._ALIASES.get(str(step.get("do") or "").strip().lower())
            if do in {"wait_for", "wait_for_text", "wait_for_image", "agent_decision"}:
                self._flush(pending)
                self._compile_wait_for(step, path)
            elif do == "repeat":
                self._flush(pending)
                self._compile_repeat(step, path)
            elif do == "in_window":
                self._flush(pending)
                self._compile_in_window(step, path)
            else:
                self._compile_local_step(step, path, pending)
        self._flush(pending)

        if not self.state["global_sequence"]:
            self._error("steps", "실행 가능한 동작이나 조건 대기가 하나 이상 필요합니다.")

        if inputs is not None and not isinstance(inputs, dict):
            self._error("inputs", "inputs는 입력 이름을 키로 하는 객체여야 합니다.")
            supplied_inputs = {}
        else:
            supplied_inputs = inputs or {}
        refs = self._collect_refs(self.state)
        variable_names = set(self.state["variables"])
        external_refs = refs - variable_names
        input_schema: Dict[str, Any] = {}
        normalized_input_names: Dict[str, Any] = {}
        for input_name, rule in supplied_inputs.items():
            key = str(input_name).strip()
            if not key:
                self._error("inputs", "빈 입력 이름은 사용할 수 없습니다.")
                continue
            if key in normalized_input_names:
                self._error(
                    f"inputs.{input_name}",
                    f"앞뒤 공백을 제외하면 이미 정의된 입력 이름과 같습니다: "
                    f"{normalized_input_names[key]}",
                )
                continue
            normalized_input_names[key] = input_name
            if isinstance(rule, str):
                normalized = {"type": rule}
            elif isinstance(rule, dict):
                normalized = dict(rule)
            else:
                self._error(f"inputs.{key}", "입력 규칙은 type 문자열 또는 객체여야 합니다.")
                continue
            normalized.setdefault("type", "string")
            input_schema[key] = normalized
        for ref in sorted(external_refs):
            input_schema.setdefault(ref, {"type": "string", "required": True})
        if metadata is not None and not isinstance(metadata, dict):
            self._error("metadata", "metadata는 객체여야 합니다.")
            final_metadata = {}
        else:
            final_metadata = dict(metadata or {})
        display_name = str(name).strip()
        root_name, extension = os.path.splitext(display_name)
        if extension.lower() in {".ams", ".json"}:
            display_name = root_name
        final_metadata.setdefault("name", display_name)
        final_metadata.setdefault("description", "AI가 간단 단계로 저장한 RUNNIVE 매크로")
        existing_schema = final_metadata.get("input_schema")
        if isinstance(existing_schema, dict):
            input_schema = {**input_schema, **existing_schema}
        elif existing_schema is not None:
            self._error(
                "metadata.input_schema",
                "input_schema는 입력 이름을 키로 하는 객체여야 합니다.",
            )
        unused = sorted(set(input_schema) - external_refs - variable_names)
        for input_name in unused:
            source = "metadata.input_schema" if (
                isinstance(existing_schema, dict) and input_name in existing_schema
            ) else "inputs"
            self._error(
                f"{source}.{input_name}",
                "steps 어디에서도 ${입력명}으로 사용되지 않는 입력입니다.",
                {"do": "type", "text": "${" + input_name + "}"},
            )
        for input_name, rule in input_schema.items():
            source = "metadata.input_schema" if (
                isinstance(existing_schema, dict) and input_name in existing_schema
            ) else "inputs"
            if input_name in variable_names and isinstance(rule, (str, dict)):
                input_type = rule if isinstance(rule, str) else rule.get("type", "string")
                if input_type not in {"number", "integer"}:
                    self._error(
                        f"{source}.{input_name}.type",
                        "숫자 변수의 실행 입력 형식은 number/integer여야 합니다.",
                    )
            self._validate_input_rule(str(input_name), rule, f"{source}.{input_name}")
        for ref in sorted(external_refs):
            rule = input_schema.get(ref)
            normalized_rule = rule if isinstance(rule, dict) else {"type": str(rule or "string")}
            if not normalized_rule.get("required", False) and "default" not in normalized_rule:
                self._error(
                    f"metadata.input_schema.{ref}",
                    f"${{{ref}}}가 steps에서 사용되므로 default가 없으면 required=false일 수 없습니다.",
                    {ref: {**normalized_rule, "required": True}},
                )
        final_metadata["input_schema"] = input_schema
        self._validate_output_schema(final_metadata.get("output_schema"))
        existing_success = final_metadata.get("success_conditions") or []
        if isinstance(existing_success, str):
            existing_success = [existing_success]
        elif not isinstance(existing_success, list):
            self._error(
                "metadata.success_conditions",
                "success_conditions는 조건 이름 배열이어야 합니다.",
            )
            existing_success = []
        final_success = list(dict.fromkeys(
            [str(value).strip() for value in existing_success if str(value).strip()]
            + self._success_conditions
        ))
        if final_success or final_metadata.get("success_conditions") is not None:
            final_metadata["success_conditions"] = final_success       # 안 적었으면 비워 둔다 - 덮어쓸 때 지금 값이 남는다
        condition_types = {
            str(condition.get("name") or ""): str(condition.get("cond_type") or "")
            for condition in self.state["conditions"]
        }
        for index, condition_name in enumerate(final_success):
            path = f"metadata.success_conditions[{index}]"
            if condition_name not in condition_types:
                self._error(path, f"매크로에 없는 성공 조건입니다: {condition_name}")
            elif condition_types[condition_name] in {"agent", "signal"}:
                self._error(
                    path,
                    "AI 판단·프로그램 신호는 실행 종료 뒤 다시 확인할 수 없어 성공 조건으로 사용할 수 없습니다.",
                )
        if self._quality["uses_shell"]:
            final_metadata["safety"] = "confirmation_required"

        if self.errors:
            raise SimpleWorkflowCompileError(self.errors)
        quality = copy.deepcopy(self._quality)
        quality["dynamic_inputs"] = sorted(external_refs)
        quality["uses_fixed_coordinates"] = bool(quality["fixed_coordinate_steps"])
        quality["validation"] = "pending"
        # 입력은 매크로 자체에 선언한다(4.0b) - .ams만 옮겨도 "무엇을 받아야 하는가"가 따라간다.
        # 손실 없이 옮길 수 없는 규칙(integer·date·path·enum)이 하나라도 있으면 전부 카탈로그에만
        # 둔다(일부만 선언하면 본문이 유일한 출처가 되어 나머지가 사라진다).
        quality["input_declarations"] = self._declare_inputs(final_metadata.get("input_schema") or {})
        return {"data": self.state, "metadata": final_metadata, "quality": quality}

    def _declare_inputs(self, input_schema: Dict[str, Any]) -> str:
        if not input_schema:
            return "none"
        import workflow_inputs
        declarations, reason = workflow_inputs.schema_to_declarations(input_schema)
        if declarations is not None:
            try:
                from script_format import macro_filled_variable_names
                filled = macro_filled_variable_names(self.state)
            except Exception:
                filled = set()
            try:
                from macro_core import ENGINE_PROVIDED_VARIABLES
            except Exception:
                ENGINE_PROVIDED_VARIABLES = ()
            clashes = workflow_inputs.conflicts(
                declarations, variables=self.state["variables"], filled_names=filled,
                engine_names=ENGINE_PROVIDED_VARIABLES)
            if clashes:
                declarations, reason = None, clashes[0][1]
        if declarations is None:
            return "catalog_only: " + str(reason)
        self.state["inputs"] = declarations
        return "workflow"
