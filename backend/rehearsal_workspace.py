# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Desktop-only entry points for drafts and results of a scene rehearsal."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Collection
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from backend import session_secret
from backend.rehearsal_engine import compile_rehearsal, run_rehearsal
from backend.rehearsal_model import (
    CellExpectation, InitialState, MacroSnapshot, ScenarioVersion, StepScope, Target,
)

Rect = tuple[StrictInt, StrictInt, StrictInt, StrictInt]
Snapshot = Callable[[], MacroSnapshot]
_RESPONSES = {"fast": 300, "slow": 2400, "none": None}


class SceneLayout(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Rect = (10, 5, 90, 40)
    order: Rect = (10, 45, 90, 90)
    b4: Rect = (15, 5, 70, 39)
    b5: Rect = (15, 46, 70, 91)


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["example", "cycle"] = "example"
    response: Literal["fast", "slow", "none"] = "fast"
    revision: str = Field(default="", max_length=128)
    cycle: StrictInt = Field(default=0, ge=0, le=2_000)
    ready_condition: StrictInt | None = Field(default=None, ge=0, le=2_000)
    layout: SceneLayout = Field(default_factory=SceneLayout)


def require_desktop(request: Request, origins: Collection[str]) -> None:
    host = request.headers.get("host", "")
    current = "http://" + host
    origin = request.headers.get("origin")
    if (
        request.client is None or request.client.host not in {"127.0.0.1", "::1"}
        or current not in origins
        or not session_secret.matches(request.headers.get(session_secret.HEADER))
        or (origin is not None and origin != current)
        or (request.method != "GET" and origin is None)
    ):
        raise HTTPException(403, "RUNNIVE 데스크톱 앱에서 장면 리허설을 여세요.")


def _example() -> MacroSnapshot:
    actions = {
        "query": {"type": "single", "coords": [[25, 15]]},
        "select": {"type": "single", "coords": [[45, 60]]},
        "copy": {"type": "key_down", "key": "c", "modifiers": ["ctrl"]},
        "switch": {"type": "key_down", "key": "tab", "modifiers": ["alt"]},
        "focus": {"type": "single", "coords": [[30, 20]]},
        "paste": {"type": "key_down", "key": "v", "modifiers": ["ctrl"]},
    }
    steps = [
        {"action_id": "query", "interval": 0},
        {"type": "trigger", "cond_index": 0, "timeout": 3, "timeout_unit": "s",
         "not_detected_action": "stop"},
        *({"action_id": name, "interval": 0} for name in ("select", "copy", "switch", "focus", "paste")),
        {"type": "trigger_end"},
    ]
    return MacroSnapshot(
        "synthetic-order-v1", actions, ({"actions": steps},), ready_condition_indices=frozenset({0}),
    )


def preview_scene(request: PreviewRequest, *, snapshot: Snapshot) -> dict:
    example = request.source == "example"
    macro = _example() if example else snapshot()
    if not example and request.revision != macro.revision:
        raise HTTPException(409, "열린 매크로가 바뀌었습니다. 장면 리허설을 다시 열어 주세요.")
    delay = _RESPONSES[request.response]
    layout = SceneLayout() if example else request.layout
    setup = {
        "response": request.response,
        "layout": layout.model_dump(),
        "condition": 0 if example else request.ready_condition,
    }
    revision = hashlib.sha256(json.dumps(setup, sort_keys=True).encode()).hexdigest()
    initial = InitialState(cells=(("B4", ""), ("B5", "유지")))
    try:
        scene = ScenarioVersion(
            revision=revision,
            targets=(
                Target("query", "browser", layout.query),
                Target("order", "browser", layout.order),
                Target("B4", "sheet", layout.b4),
                Target("B5", "sheet", layout.b5),
            ),
            initial=initial,
            response_ms=delay,
            order_value="DEMO-001",
            ready_condition=setup["condition"],
            expectations=(
                CellExpectation("B4", "" if delay is None else "DEMO-001", 0 if delay is None else 1),
                CellExpectation("B5", "유지", 0),
            ),
            expect_timeout=delay is None,
        )
        program = compile_rehearsal(macro, scene, StepScope(0 if example else request.cycle))
        outcome = run_rehearsal(program, scene, initial)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    payload = {"initial": asdict(initial), "outcome": asdict(outcome)}
    if not example and snapshot().revision != macro.revision:
        raise HTTPException(409, "모의 실행 중 매크로가 바뀌었습니다. 장면 리허설을 다시 열어 주세요.")
    return payload


def create_scene_router(snapshot: Snapshot, origins: Callable[[], Collection[str]]) -> APIRouter:
    router = APIRouter(prefix="/api/rehearsal")

    @router.get("/workspace")
    def workspace(request: Request) -> dict:
        require_desktop(request, origins())
        macro = snapshot()
        return {
            "revision": macro.revision,
            "cycles": [
                {"index": index, "name": str(cycle.get("name") or f"사이클 {index + 1}")[:120]}
                for index, cycle in enumerate(macro.cycles) if cycle.get("actions")
            ],
        }

    @router.post("/runs/preview")
    def run(request: Request, draft: PreviewRequest) -> dict:
        require_desktop(request, origins())
        return preview_scene(draft, snapshot=snapshot)

    return router
