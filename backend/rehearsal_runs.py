# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Run a fixed instruction span from a trusted local checkpoint."""
from dataclasses import asdict
from .rehearsal_engine import _SceneRun, _Stopped
from .rehearsal_model import RunLimits


def simulate(program, scenario, first, last, checkpoint, stop_first, cancelled):
    run = _SceneRun(scenario, scenario.initial, RunLimits(), cancelled)
    if checkpoint is not None:
        run.restore(checkpoint)
    initial = run.checkpoint()
    states = {}
    reason = "finished" if last == len(program.instructions) - 1 else "partial"
    try:
        run.check()
        if not program.instructions:
            raise _Stopped("unsupported")
        for index in range(first, last + 1):
            run.check()
            if index >= run.limits.max_steps:
                raise _Stopped("limit")
            item = program.instructions[index]
            if run.first_difference is None:
                states[str(index)] = run.checkpoint()
            run.emit("cursor", item.ref, index=index)
            run.execute(item)
            if stop_first and run.first_difference is not None:
                raise _Stopped("difference")
        if run.trace and run.trace[-1].virtual_ms < run.now_us / 1000:
            run.emit("cursor", program.instructions[last].ref, index=last)
    except _Stopped as exc:
        reason = str(exc)
    return dict(initial_state=initial, starts=list(map(int, states)), checkpoints=states,
                first=first, last=last, outcome=asdict(run.result(reason)))
