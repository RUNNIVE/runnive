# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Value types for the isolated scene rehearsal."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

Point = tuple[int, int]
Rect = tuple[int, int, int, int]
Scalar = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class Target:
    name: str
    window: str
    rect: Rect

    def __post_init__(self) -> None:
        x1, y1, x2, y2 = self.rect
        if (
            self.window not in {"browser", "sheet"}
            or not all(type(n) is int and abs(n) <= 100_000 for n in self.rect)
            or x1 >= x2 or y1 >= y2
        ):
            raise ValueError("연습 장면 좌표가 올바르지 않습니다.")

    def contains(self, point: Point) -> bool:
        x, y = point
        left, top, right, bottom = self.rect
        return left <= x < right and top <= y < bottom


@dataclass(frozen=True, slots=True)
class CellExpectation:
    cell: str
    value: str
    writes: int


@dataclass(frozen=True, slots=True)
class ExampleOutput:
    action_id: str
    slot: int | None
    clipboard: str


@dataclass(frozen=True, slots=True)
class InitialState:
    active_window: str = "browser"
    cells: tuple[tuple[str, str], ...] = (("B4", ""), ("B5", ""))
    clipboard: str | None = None
    window_origins: tuple[tuple[str, Point], ...] = ()


@dataclass(frozen=True, slots=True)
class ScenarioVersion:
    revision: str
    targets: tuple[Target, ...]
    initial: InitialState
    response_ms: int | None
    order_value: str
    ready_condition: int | None
    expectations: tuple[CellExpectation, ...]
    expect_timeout: bool = False
    examples: tuple[ExampleOutput, ...] = ()

    def __post_init__(self) -> None:
        if self.response_ms is not None and (
            type(self.response_ms) is not int or not 0 <= self.response_ms <= 600_000
        ):
            raise ValueError("모의 응답 시간은 0~600,000 ms여야 합니다.")
        if self.initial.active_window not in {"browser", "sheet"}:
            raise ValueError("연습 시작 창을 확인할 수 없습니다.")
        cells = dict(self.initial.cells)
        if len(cells) != len(self.initial.cells) or len(cells) > 100:
            raise ValueError("모의 표의 셀이 중복되거나 너무 많습니다.")
        names = {(target.window, target.name) for target in self.targets}
        if len(names) != len(self.targets) or len(names) > 100:
            raise ValueError("모의 클릭 대상이 중복되거나 너무 많습니다.")
        if any(
            (target.window == "browser" and target.name not in {"query", "order"})
            or (target.window == "sheet" and target.name not in cells)
            for target in self.targets
        ):
            raise ValueError("연습 화면의 대상을 확인할 수 없습니다.")
        if not self.expectations or any(
            item.cell not in cells or type(item.writes) is not int or item.writes < 0
            for item in self.expectations
        ):
            raise ValueError("확인할 셀과 입력 횟수를 지정하세요.")


@dataclass(frozen=True, slots=True)
class MacroSnapshot:
    revision: str
    actions: Mapping[str, Mapping[str, object]]
    cycles: tuple[Mapping[str, object], ...]
    default_wait: float = 1.0
    ready_condition_indices: frozenset[int] = frozenset()


@dataclass(frozen=True, slots=True)
class StepScope:
    cycle: int
    start: int = 0
    end: int | None = None


@dataclass(frozen=True, slots=True)
class StepRef:
    macro_revision: str
    action_id: str | None
    cycle: int
    step: int
    slot: int | None = None
    repeat: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Instruction:
    ref: StepRef
    kind: str
    duration_us: int = 0
    point: Point | None = None
    key: str = ""
    relative: bool = False
    reason: str = ""
    # 실제 재생이면 클릭 전에 확인 그림을 찾는 클릭. 모의 화면은 그림을 볼 수 없어 위치만 확인한다.
    picture_check: bool = False


@dataclass(frozen=True, slots=True)
class Program:
    instructions: tuple[Instruction, ...]
    scenario_revision: str


@dataclass(frozen=True, slots=True)
class RunLimits:
    max_steps: int = 2_000
    max_events: int = 10_000
    max_virtual_ms: int = 600_000
    max_wall_seconds: float = 10.0


@dataclass(frozen=True, slots=True)
class TraceEvent:
    virtual_ms: int | float
    sequence: int
    kind: str
    step: StepRef | None
    details: dict[str, Scalar]


@dataclass(frozen=True, slots=True)
class RehearsalState:
    active_window: str
    page: str
    focused_cell: str | None
    selected_order: bool
    clipboard: str | None
    cells: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class AssertionResult:
    cell: str
    expected: str
    observed: str
    expected_writes: int
    observed_writes: int
    status: str


@dataclass(frozen=True, slots=True)
class RunResult:
    verdict: str
    stop_reason: str
    duration_ms: int | float
    assertions: tuple[AssertionResult, ...]
    first_difference: TraceEvent | None
    trace: tuple[TraceEvent, ...]
    final_state: RehearsalState
    # 확인 그림이 있는 클릭 중 모의 영역에 맞아 위치만 확인한 수. 그림 자체는 확인하지 않았다.
    location_only_checks: int = 0
