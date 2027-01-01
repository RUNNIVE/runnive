# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Reusable recovery recipes keyed by stable workflow failure signatures."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import uuid
from typing import Any, Dict, Optional


class RecoveryRecipeError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class RecoveryRecipeStore:
    # 저장은 AI가 부른다. 같은 고장에 같은 패치를 되풀이해 저장하는 재시도 고리가
    # 생기면 상한이 없는 한 파일이 계속 커진다(실측: 550번 저장에 245KB, 전부 남음).
    MAX_RECIPES = 200

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        self._lock = threading.RLock()

    def _load_unlocked(self) -> Dict[str, Dict[str, Any]]:
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            raise RecoveryRecipeError(
                "recovery_store_read_failed", f"복구 방법 저장소를 읽을 수 없습니다: {exc}") from exc
        recipes = payload.get("recipes", payload) if isinstance(payload, dict) else {}
        if not isinstance(recipes, dict):
            return {}
        # **담긴 것 하나하나까지 본다.** 예전에는 바깥 모양만 확인해서, `{"version": 1}`처럼
        # 반쯤 망가진 파일에서 find가 숫자에 .get을 부르며 터졌다(실측: AttributeError -> 500).
        # get은 같은 상황에서 이미 깔끔한 "찾을 수 없습니다"를 냈는데 find만 달랐다.
        return {key: value for key, value in recipes.items() if isinstance(value, dict)}

    def _save_unlocked(self, recipes: Dict[str, Dict[str, Any]]):
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", suffix=".tmp",
                prefix="_recovery_", dir=folder, delete=False,
            ) as handle:
                json.dump({"version": 1, "recipes": recipes}, handle,
                          ensure_ascii=False, indent=2, default=str)
                handle.write("\n")
                # 디스크에 실제로 밀어 넣은 뒤에 바꿔치기한다. 안 그러면 전원이 끊겼을 때
                # 내용이 비어 있는 새 파일이 멀쩡한 옛 파일을 덮어쓴 채로 남는다
                # (자격증명·AI 연결 저장소와 같은 규칙).
                handle.flush()
                os.fsync(handle.fileno())
                temp_path = handle.name
            os.replace(temp_path, self.path)
            temp_path = None
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    @staticmethod
    def _public(recipe: Dict[str, Any], *, include_patch: bool = False) -> Dict[str, Any]:
        result = dict(recipe)
        if not include_patch:
            result.pop("patch", None)
        return result

    def save(
        self, *, failure_signature: str, workflow_id: str, patch: str,
        title: str = "", description: str = "", expected_fingerprint: Optional[str] = None,
    ) -> Dict[str, Any]:
        signature = str(failure_signature or "").strip()
        if not signature:
            raise RecoveryRecipeError("invalid_failure_signature", "failure_signature가 필요합니다.")
        if not str(patch or "").strip():
            raise RecoveryRecipeError("invalid_recovery_patch", "복구 패치가 비어 있습니다.")
        workflow_key = str(workflow_id or "").strip()
        patch_text = str(patch).rstrip() + "\n"
        now = time.time()
        with self._lock:
            recipes = self._load_unlocked()
            # **같은 고장에 같은 패치는 하나다.** 예전에는 부를 때마다 새 id로 하나씩
            # 쌓여서, 재시도 고리 한 번이면 똑같은 복구 방법 50개가 생겼다. 그러면
            # find가 주는 5개가 전부 같은 내용인데도 AI는 "방법이 다섯 가지"로 읽는다.
            for 기존 in recipes.values():
                if (기존.get("failure_signature") == signature
                        and str(기존.get("workflow_id") or "").strip() == workflow_key
                        and 기존.get("patch") == patch_text):
                    기존["updated_at"] = now
                    if title:
                        기존["title"] = str(title).strip()
                    if description:
                        기존["description"] = str(description).strip()
                    self._save_unlocked(recipes)
                    return self._public(기존, include_patch=True)

        recipe_id = str(uuid.uuid4())
        recipe = {
            "recipe_id": recipe_id,
            "failure_signature": signature,
            "workflow_id": workflow_key,
            "title": str(title or "자동 복구 방법").strip(),
            "description": str(description or "").strip(),
            "patch": patch_text,
            "base_fingerprint": str(expected_fingerprint or "") or None,
            "created_at": now,
            "updated_at": now,
            "success_count": 0,
            "failure_count": 0,
            "last_applied_at": None,
        }
        with self._lock:
            recipes = self._load_unlocked()
            recipes[recipe_id] = recipe
            self._trim_unlocked(recipes)
            self._save_unlocked(recipes)
        return self._public(recipe, include_patch=True)

    def _trim_unlocked(self, recipes: Dict[str, Dict[str, Any]]):
        """상한을 넘으면 **쓸모가 확인되지 않은 오래된 것부터** 버린다.

        한 번이라도 실제로 통한 복구 방법이 제일 값지다. 그래서 성공-실패가 큰 것과
        최근에 쓰인 것을 남기고, 만들어만 두고 쓰인 적 없는 옛것을 먼저 버린다.
        방금 저장한 것은 아직 성적이 없으므로, 상한에 걸려도 최소 한 자리는 남는다."""
        if len(recipes) <= self.MAX_RECIPES:
            return
        순서 = sorted(
            recipes.items(),
            key=lambda item: (
                int(item[1].get("success_count") or 0) - int(item[1].get("failure_count") or 0),
                float(item[1].get("updated_at") or 0),
            ),
            reverse=True,
        )
        for key, _ in 순서[self.MAX_RECIPES:]:
            recipes.pop(key, None)

    def find(self, failure_signature: str, workflow_id: str = "", limit: int = 5, legacy=()):
        """legacy: 같은 실패의 예전 방식 지문들 - 그 지문으로 저장해 둔 복구 방법도 함께 찾는다."""
        signature = str(failure_signature or "").strip()
        wanted = {signature, *(str(item) for item in legacy if item)}
        workflow_key = str(workflow_id or "").strip().casefold()
        with self._lock:
            recipes = list(self._load_unlocked().values())
        matches = [
            recipe for recipe in recipes
            if recipe.get("failure_signature") in wanted
            and (
                not workflow_key
                or str(recipe.get("workflow_id") or "").strip().casefold()
                in ("", workflow_key)
            )
        ]
        matches.sort(
            key=lambda recipe: (
                int(recipe.get("success_count") or 0) - int(recipe.get("failure_count") or 0),
                float(recipe.get("updated_at") or 0),
            ),
            reverse=True,
        )
        보여줄개수 = max(1, min(int(limit), 20))
        return {
            "failure_signature": signature,
            "recipes": [self._public(item) for item in matches[:보여줄개수]],
            # 돌려준 개수가 아니라 **찾은 전체 개수**다. 둘을 같게 두면 5개를 받은 AI가
            # 그것이 전부인지 더 있는지 알 수 없다.
            "count": len(matches),
        }

    def recent(self, limit: int = 50):
        """사람이 설정 창에서 훑어볼 목록. 최근에 쓰이거나 고쳐진 것부터, 패치 본문은 빼고."""
        with self._lock:
            recipes = list(self._load_unlocked().values())
        recipes.sort(key=lambda recipe: float(recipe.get("updated_at") or 0), reverse=True)
        보여줄개수 = max(1, min(int(limit), self.MAX_RECIPES))
        return {"recipes": [self._public(item) for item in recipes[:보여줄개수]],
                "count": len(recipes)}

    def get(self, recipe_id: str, *, include_patch: bool = True) -> Dict[str, Any]:
        with self._lock:
            recipe = self._load_unlocked().get(str(recipe_id or ""))
        if not isinstance(recipe, dict):
            raise RecoveryRecipeError("recovery_recipe_not_found", "복구 방법을 찾을 수 없습니다.", 404)
        return self._public(recipe, include_patch=include_patch)

    APPLIED_KEEP = 10

    def note_applied(self, recipe_id: str, fingerprint: Optional[str]) -> None:
        """이 복구 방법을 실제로 적용해 만든 파일의 지문을 남긴다. AI 실행의 성적은 이 지문으로 돈 실행만 센다(r25)."""
        fingerprint = str(fingerprint or "").strip()
        if not fingerprint:
            return
        with self._lock:
            recipes = self._load_unlocked()
            recipe = recipes.get(str(recipe_id or ""))
            if not isinstance(recipe, dict):
                return
            applied = [value for value in recipe.get("applied_fingerprints") or [] if value != fingerprint]
            recipe["applied_fingerprints"] = (applied + [fingerprint])[-self.APPLIED_KEEP:]
            recipes[recipe_id] = recipe
            self._save_unlocked(recipes)

    def was_applied(self, recipe_id: str, fingerprint: Optional[str]) -> bool:
        """이 지문의 파일이 정말 이 복구 방법을 적용해 만든 것인가."""
        fingerprint = str(fingerprint or "").strip()
        if not fingerprint:
            return False
        with self._lock:
            recipe = self._load_unlocked().get(str(recipe_id or ""))
        return isinstance(recipe, dict) and fingerprint in (recipe.get("applied_fingerprints") or [])

    def mark_result(self, recipe_id: str, succeeded: bool) -> Dict[str, Any]:
        with self._lock:
            recipes = self._load_unlocked()
            recipe = recipes.get(str(recipe_id or ""))
            if not isinstance(recipe, dict):
                raise RecoveryRecipeError("recovery_recipe_not_found", "복구 방법을 찾을 수 없습니다.", 404)
            key = "success_count" if succeeded else "failure_count"
            recipe[key] = int(recipe.get(key) or 0) + 1
            recipe["last_applied_at"] = time.time()
            recipe["updated_at"] = time.time()
            recipes[recipe_id] = recipe
            self._save_unlocked(recipes)
        return self._public(recipe)
