# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Deterministic first, explicitly delegated second; providers never execute actions."""

from __future__ import annotations


class DecisionError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class DecisionRouter:
    PROVIDERS = ("rule", "connected_agent", "human")

    @staticmethod
    def _matches(rule, data):
        field = rule.get("field")
        needle = rule.get("contains")
        if not isinstance(needle, str) or not needle:
            raise DecisionError("invalid_rule", "규칙의 contains는 비어 있지 않은 문자열이어야 합니다.")
        if field == "text":
            return needle.casefold() in str(data.get("text") or "").casefold()
        if field == "element":
            return any(
                needle.casefold() in str(item.get("name") or "").casefold()
                and item.get("visible") is True
                for item in data.get("elements") or []
            )
        raise DecisionError("invalid_rule", "규칙 필드는 text 또는 element여야 합니다.")

    def choose(self, *, choices, observation, rules=None,
               providers=("rule", "connected_agent"), available=None):
        if (not isinstance(choices, list) or not 2 <= len(choices) <= 8
                or any(not isinstance(c, str) or not c.strip() for c in choices)
                or len(set(choices)) != len(choices)):
            raise DecisionError("invalid_choices", "선택지는 중복 없는 문자열 2~8개여야 합니다.")
        if (not isinstance(providers, (list, tuple)) or not providers
                or any(p not in self.PROVIDERS for p in providers)
                or len(set(providers)) != len(providers)):
            raise DecisionError("invalid_providers", "제공자 순서가 올바르지 않습니다.")
        if not isinstance(observation, dict) or not isinstance(observation.get("data"), dict):
            raise DecisionError("invalid_observation", "판단에 사용할 구조화된 관찰이 필요합니다.")
        if not isinstance(rules, (list, type(None))):
            raise DecisionError("invalid_rules", "규칙은 배열이어야 합니다.")
        candidates = list(rules or [])
        for rule in candidates:
            if not isinstance(rule, dict):
                raise DecisionError("invalid_rule", "각 규칙은 객체여야 합니다.")
            if rule.get("choice") not in choices:
                raise DecisionError("invalid_choice", "규칙이 현재 선택지에 없는 답을 가리킵니다.")
            self._matches(rule, observation["data"])
        allowed = set(available or self.PROVIDERS)
        for provider in providers:
            if provider not in allowed:
                # Explicit choice never falls back to an unapproved provider.
                continue
            if provider == "rule":
                for rule in candidates:
                    if self._matches(rule, observation["data"]):
                        return {
                            "status": "decided", "choice": rule["choice"],
                            "provider": "rule", "confidence": 1.0,
                            "evidence_ids": [observation["observation_id"]],
                        }
            else:
                return {
                    "status": "attention_required", "choice": None,
                    "provider": provider, "confidence": None,
                    "evidence_ids": [observation["observation_id"]],
                }
        return {
            "status": "unknown", "choice": None,
            "provider": providers[-1], "confidence": None,
            "evidence_ids": [observation["observation_id"]],
        }
