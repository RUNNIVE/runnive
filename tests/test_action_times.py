# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행해 봐야 아는 액션의 시간을 재어 둔다(backend/action_times.py, 2026-12-27)."""
import json

from backend import action_times
from backend.action_times import ActionTimes, is_measured, signature
from macro_core import MacroEngine

AI = {"id": "a", "type": "ai_task", "name": "비밀 이름", "prompt": "비밀 내용"}


def test_최근_평균만_남기고_이름과_내용은_저장하지_않는다(tmp_path):
    times = ActionTimes(str(tmp_path))
    for seconds in (10, 20):
        times.note(AI, seconds)
    assert times.summary({"a": AI}) == {"a": {"avg": 15.0, "n": 2}}
    times.flush()
    text = (tmp_path / "action_times.json").read_text(encoding="utf-8")
    assert "비밀" not in text
    assert ActionTimes(str(tmp_path)).summary({"a": AI})["a"]["avg"] == 15.0


def test_액션을_고치면_옛_시간을_쓰지_않고_이름만_바꾸면_그대로다(tmp_path):
    times = ActionTimes(str(tmp_path))
    times.note(AI, 10)
    assert times.summary({"a": dict(AI, prompt="다른 내용")}) == {}
    assert times.summary({"a": dict(AI, name="새 이름")})["a"]["n"] == 1


def test_설정으로_정해지는_액션과_이상한_값은_재지_않는다(tmp_path):
    times = ActionTimes(str(tmp_path))
    click = {"id": "c", "type": "single"}
    times.note(click, 1)
    times.note(AI, float("nan"))
    times.note(AI, -1)
    assert not is_measured(click) and times.summary({"a": AI, "c": click}) == {}


def test_깨진_파일이면_빈_상태로_시작한다(tmp_path):
    (tmp_path / "action_times.json").write_text("[1, 2", encoding="utf-8")
    assert ActionTimes(str(tmp_path)).summary({"a": AI}) == {}
    (tmp_path / "action_times.json").write_text(json.dumps({"a": {"avg": "x"}}), encoding="utf-8")
    assert ActionTimes(str(tmp_path)).summary({"a": AI}) == {}


def test_깨진_줄이_있어도_앱이_켜지고_나머지_기록은_남는다(tmp_path):
    good = '"g": {"sig": "s", "n": 1, "avg": 2, "at": 1}'
    for bad in ('{"sig": "x", "n": Infinity, "avg": 1}', "null", '{"n": 1, "avg": 1}', '{"sig": "s", "n": 1, "avg": 1%s}' % ("0" * 400)):
        (tmp_path / "action_times.json").write_text('{"a": %s, %s}' % (bad, good), encoding="utf-8")
        assert list(ActionTimes(str(tmp_path))._items) == ["g:s"], bad[:40]


def test_녹화_안의_대기를_고치면_옛_시간을_쓰지_않는다():
    record = {"id": "r", "type": "record", "click_snaps": ["x"], "intervals": [1], "interval_units": ["s"], "interval": 1}
    times = ActionTimes(None)
    times.note(record, 2.4)
    assert times.summary({"r": dict(record, intervals=[100])}) == {} == times.summary({"r": dict(record, interval_units=["m"])})
    assert times.summary({"r": dict(record, interval=9)})        # 액션 뒤의 대기는 잰 시간에 없다


def test_번호가_같은_다른_매크로의_액션을_돌려도_앞_매크로의_평균이_남는다(tmp_path):
    """액션 번호는 매크로마다 처음부터 매긴다 - 매크로 B를 돌리면 매크로 A의 소요 시간이 사라졌다(2026-12-31)."""
    other = dict(AI, prompt="다른 매크로의 일")
    times = ActionTimes(str(tmp_path))
    times.note(AI, 10)
    times.note(other, 40)
    times.flush()
    again = ActionTimes(str(tmp_path))
    assert again.summary({"a": AI})["a"]["avg"] == 10 and again.summary({"a": other})["a"]["avg"] == 40


def test_예전_파일의_평균을_이어_쓴다(tmp_path):
    (tmp_path / "action_times.json").write_text(
        json.dumps({"a": {"sig": signature(AI), "n": 2, "avg": 7, "at": 1}}), encoding="utf-8")
    assert ActionTimes(str(tmp_path)).summary({"a": AI}) == {"a": {"avg": 7, "n": 2}}


def test_고칠_때마다_옛_지문이_끝없이_쌓이지_않는다(monkeypatch):
    monkeypatch.setattr(action_times, "KEEP", 10)
    times = ActionTimes(None)
    for n in range(50):
        times.note(dict(AI, prompt=f"{n}번째 글"), 1)
    assert len(times._items) == 10


def test_실패한_실행은_평균에_넣지_않는다(monkeypatch):
    action = {"id": "w", "type": "run_command", "command": "x", "name": "명령", "on_error": "continue", "loop_mode": "count", "loop_count": 2}
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine.actions, seen, results = {"w": action}, [], [True, False]
    monkeypatch.setattr(engine, "_sleep_with_check", lambda *a, **k: None)
    monkeypatch.setattr(engine, "_run_command", lambda a: results.pop(0) and engine._step_failed(a, "실패", ValueError("x")))
    engine.action_time_callback = lambda a, seconds: seen.append(a["id"])
    engine.is_running = True
    engine._execute_single_action(dict(action))
    engine.is_running = False
    assert seen == ["w"] and not results                         # 두 번 실행해 성공한 한 번만


def test_엔진은_액션이_끝날_때_한_번_알리고_알림이_실패해도_계속_간다(monkeypatch):
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine.actions = {"a": AI}
    engine._is_running_value = True        # 정지한 실행은 소요 시간에 넣지 않는다
    seen, slept = [], []
    monkeypatch.setattr(engine, "_sleep_with_check", lambda seconds, *a, **k: slept.append(seconds))
    engine.action_time_callback = lambda action, seconds: seen.append((action["id"], seconds))
    engine._finish_action_run({"id": "a"}, engine._now() - 3, 1.5)
    assert seen[0][0] == "a" and 2.9 < seen[0][1] < 5 and slept == [1.5]
    engine.action_time_callback = lambda *a: 1 / 0
    engine._finish_action_run({"id": "a"}, engine._now(), 0.5)
    assert slept == [1.5, 0.5]
