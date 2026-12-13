# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Turn reviewed managed-browser traces into ordinary validated .ams workflows."""

from __future__ import annotations

import hashlib
import json
import re

from .simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler


class TraceCompileError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


_REF = re.compile(r"^[^{}\s]+$")
_TARGET_OPS = {"click", "fill", "read", "wait_for", "exists"}


class TraceCompiler:
    def __init__(self, trace_store, workflow_store):
        self.traces = trace_store
        self.workflows = workflow_store

    @staticmethod
    def _reference(name):
        if not isinstance(name, str) or not _REF.fullmatch(name):
            raise TraceCompileError("invalid_input_reference", "Trace 입력 참조 이름이 올바르지 않습니다.")
        return "${" + name + "}"

    @staticmethod
    def _steps(trace):
        if trace.get("status") != "closed":
            raise TraceCompileError("trace_not_closed", "완료된 Trace만 워크플로 후보로 만들 수 있습니다.")
        steps = []
        output_variables = set()
        fragile = 0
        for event in trace.get("events") or []:
            if event.get("kind") != "action":
                continue
            result = event.get("result") or {}
            if result.get("status") != "completed":
                raise TraceCompileError("trace_failed", "실패한 행동이 있어 재생 가능한 초안으로 만들 수 없습니다.")
            intent = event.get("intent") or {}
            op = intent.get("op")
            if intent.get("backend") != "managed" or op not in _TARGET_OPS | {"goto"}:
                raise TraceCompileError("unsupported_action", "지원하지 않는 Trace 행동입니다.")
            step = {"do": "browser", "op": op, "backend": "managed"}
            if op == "goto":
                step["url"] = (TraceCompiler._reference(intent["url_ref"])
                               if intent.get("url_ref") else intent.get("url"))
                if not step["url"]:
                    raise TraceCompileError("missing_url", "이동 주소 또는 입력 참조가 필요합니다.")
            else:
                step["by"] = intent.get("by")
                step["target"] = (TraceCompiler._reference(intent["target_ref"])
                                  if intent.get("target_ref") else intent.get("target"))
                if not step["target"]:
                    raise TraceCompileError("missing_target", "대상 또는 입력 참조가 필요합니다.")
                if step["by"] == "role":
                    step["role"] = intent.get("role")
                if step["by"] == "css":
                    fragile += 1
                if op == "fill":
                    step["value"] = TraceCompiler._reference(intent.get("value_ref"))
                if op in {"read", "exists"} and intent.get("into"):
                    step["into"] = intent["into"]
                    output_variables.add(intent["into"])
            if intent.get("timeout_seconds") is not None:
                step["timeout_seconds"] = intent["timeout_seconds"]
            steps.append(step)
        if not steps:
            raise TraceCompileError("empty_trace", "저장할 브라우저 행동이 없습니다.")
        return steps, {name: 0 for name in output_variables}, fragile

    @staticmethod
    def _token(trace, name):
        blob = json.dumps(
            {"trace_id": trace["trace_id"], "name": name, "events": trace["events"],
             "status": trace["status"]},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def preview(self, trace_id, name):
        trace = self.traces.get(trace_id)
        steps, variables, fragile = self._steps(trace)
        decision_count = sum(event.get("kind") == "decision"
                             for event in trace.get("events") or [])
        try:
            compiled = SimpleWorkflowCompiler(self.workflows.assets_dir).compile(
                name, steps, variables=variables,
                metadata={"description": "RUNNIVE 행동 Trace에서 검토 후 만든 워크플로"},
            )
            script = self.workflows.script.generate_script(
                compiled["data"], assets_dir=self.workflows.assets_dir,
                include_preserve=False,
            ).rstrip() + "\n"
            checked = self.workflows.validate(
                script, input_names=sorted(compiled["metadata"].get("input_schema") or {}))
        except SimpleWorkflowCompileError as exc:
            raise TraceCompileError("invalid_trace_workflow", str(exc)) from exc
        except Exception as exc:
            raise TraceCompileError("invalid_trace_workflow", f"Trace 후보를 검증할 수 없습니다: {exc}") from exc
        quality = compiled["quality"]
        quality["fragile_css_targets"] = fragile
        warnings = list(checked["warnings"])
        if decision_count:
            warnings.append(
                "이 Trace의 판단/분기는 저장된 .ams에 포함되지 않습니다. "
                "실제로 거친 경로만 직선으로 재생하므로 다른 화면에서는 안전하지 않을 수 있습니다.")
        return {
            "status": "preview", "trace_id": trace_id,
            "preview_token": self._token(trace, name),
            "script": script, "steps": steps,
            "variables": variables,
            "metadata": compiled["metadata"], "quality": quality,
            "warnings": warnings, "outline": checked["outline"],
            "decision_count": decision_count,
            "requires_linear_replay_ack": bool(decision_count),
        }

    def save(self, trace_id, name, *, preview_token, overwrite=False,
             expected_fingerprint=None, acknowledge_linear_replay=False):
        preview = self.preview(trace_id, name)
        if not preview_token or preview_token != preview["preview_token"]:
            raise TraceCompileError("trace_changed", "Trace 또는 저장 이름이 미리보기 후 달라졌습니다.")
        if preview["requires_linear_replay_ack"] and not acknowledge_linear_replay:
            raise TraceCompileError(
                "linear_replay_ack_required",
                "이 Trace에는 판단이 있습니다. 미리보기의 경고를 확인하고 직선 재생을 명시적으로 승인하세요.")
        result = self.workflows.save_simple(
            name, preview["steps"], variables=preview["variables"],
            metadata=preview["metadata"], overwrite=overwrite,
            expected_fingerprint=expected_fingerprint,
        )
        result["trace_id"] = trace_id
        return result
