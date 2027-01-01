# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""조건·트리거·예약·감시 디버깅(2027-01-02)에서 고친 것.

입력 액션은 쓰지 않는다 - 감시가 시작하는 작업은 가짜로 바꾸고, 시계·서버·전송도 가짜다.
"""
import base64
import io
import json
import os
import threading
import time
from datetime import datetime, timedelta

import pytest
from PIL import Image, ImageDraw

import macro_core
from backend import headless_judge as hj
from backend import prompt_scheduler as ps
from macro_core import MacroEngine, plain_number

HERE = os.path.dirname(os.path.abspath(__file__))


def _engine(**values):
    said = []
    engine = MacroEngine(update_status_callback=lambda m: said.append(str(m)))
    engine._time_watch = {}
    engine._precise_spin_wait = lambda s: None
    for key, value in values.items():
        setattr(engine, key, value)
    return engine, said


def _var(name="팝업 표시", mode="always", **more):
    return {"cond_type": "variable", "name": name, "var_name": "팝업", "var_operator": "==", "var_value": 1,
            "trigger_mode": mode, "poll_interval": 0.05, **more}


def _watch(engine, conds, target, seconds, monitors=None):
    """백그라운드 감시를 실제 스레드로 돌리고, 이 스레드는 실행 스레드처럼 넘어온 감시를 처리한다. → 처리한 감시 번호들."""
    engine.conditions = conds
    monitors = monitors or [{"id": f"m{i}", "cond_index": i, "after_trigger": "resume"} for i in range(len(conds))]
    engine._background_monitors_for_runtime = lambda: monitors
    fired = []

    def run_target(monitor):
        fired.append(monitor["id"])
        target(monitor)
    engine._execute_trigger_target = run_target
    engine._apply_trigger_directive = lambda *a, **k: None
    engine.is_running = True
    stop = threading.Event()
    thread = threading.Thread(target=engine._condition_monitor_loop, args=(stop,), daemon=True)
    thread.start()
    end = time.time() + seconds
    while time.time() < end:
        engine._check_and_handle_trigger()
        time.sleep(0.01)
    engine.is_running = False
    stop.set()
    thread.join(3)
    return fired


# ---------------------------------------------------------------- 1. 처리하는 동안의 감시
def test_팝업을_닫는_동안_같은_팝업을_또_감지하지_않는다():
    engine, _ = _engine(variables={"팝업": 1.0})

    def close(_monitor):
        time.sleep(0.6)
        engine.variables["팝업"] = 0.0
    assert _watch(engine, [_var()], close, 1.3) == ["m0"]


def test_처리가_끝난_뒤에도_맞으면_곧_다시_처리한다():
    engine, _ = _engine(variables={"팝업": 1.0})
    left = [2]

    def close(_monitor):
        time.sleep(0.3)
        left[0] -= 1
        engine.variables["팝업"] = float(left[0] > 0)
    assert _watch(engine, [_var()], close, 1.3) == ["m0", "m0"]


def test_처리_중에_찍은_화면으로_판정하지_않는다():
    """처리하는 동안 다른 감시(나타날 때)가 화면을 찍고 오래 판정해도, 닫은 팝업을 옛 화면으로 다시 감지하지 않는다."""
    engine, _ = _engine(variables={})
    popup = [True]
    engine._capture_for_conditions = lambda *_a: (popup[0], "", (0, 0))

    def look(cond, shot, *_a):
        if cond["name"] == "느린 감시":
            time.sleep(0.2)
            return False
        return shot
    engine._evaluate_single_condition = look

    def close(_monitor):
        time.sleep(0.5)
        popup[0] = False
    assert _watch(engine, [_var("느린 감시", "appear"), _var()], close, 1.6) == ["m1"]


@pytest.mark.parametrize("mode", ["appear", "disappear"])
def test_나타날_때와_사라질_때는_처리_중에도_잡는다(mode):
    before = 0.0 if mode == "appear" else 1.0
    engine, _ = _engine(variables={"팝업": 0.0, "깜빡": before})
    began = time.time()

    def close(monitor):
        if monitor["id"] != "m0":
            return
        time.sleep(0.2)
        engine.variables["깜빡"] = 1.0 - before        # 처리 중에만 잠깐 바뀐다
        time.sleep(0.3)
        engine.variables["깜빡"] = before
        engine.variables["팝업"] = 0.0
    threading.Timer(0.3, lambda: engine.variables.__setitem__("팝업", 1.0)).start()   # 깜빡임의 처음 값을 본 뒤에
    fired = _watch(engine, [_var(), dict(_var("깜빡임", mode), var_name="깜빡")], close, 1.5)
    assert fired == ["m0", "m1"], time.time() - began


def test_신호는_처리_중에_와도_처리한다():
    engine, _ = _engine(variables={"팝업": 1.0})
    signal = {"cond_type": "signal", "name": "신호", "signal_name": "끝", "signal_expect": "ok", "poll_interval": 0.05}

    def close(monitor):
        if monitor["id"] == "m0":
            engine.receive_signal("끝")
            time.sleep(0.4)
            engine.variables["팝업"] = 0.0
    assert _watch(engine, [_var(), signal], close, 1.2) == ["m0", "m1"]


def test_위_감시가_계속_맞아도_아래_감시가_실행된다():
    """처리가 확인 주기보다 길면 끝났을 때 위 감시의 차례도 와 있다. 그래도 아래 감시(매크로 정지 등)가 밀리지 않는다."""
    engine, _ = _engine(variables={"팝업": 1.0})
    fired = _watch(engine, [_var("위"), _var("가운데"), _var("아래")], lambda m: time.sleep(0.2), 1.6)
    assert fired[:6] == ["m0", "m1", "m2"] * 2, fired


def test_시간_기록은_감시_스레드를_시작하기_전에_비운다():
    """실행 스레드에서 비우면, 정각에 시작한 매크로의 시간 감시가 같은 회차를 두 번 실행한다."""
    import inspect
    assert "_time_watch = {}" not in inspect.getsource(MacroEngine._macro_thread_entry)
    body = inspect.getsource(MacroEngine._start_macro_locked)
    assert body.index("self._time_watch = {}") < body.index("threading.Thread(")


# ---------------------------------------------------------------- 2. 숫자로 읽는 규칙(화면과 같은 표)
def test_숫자로_읽는_규칙은_화면과_같은_표를_따른다():
    with open(os.path.join(HERE, "plain_number_cases.json"), encoding="utf-8") as handle:
        for text, expected in json.load(handle):
            assert plain_number(text) == expected, text


# ---------------------------------------------------------------- 3·4. 시간 조건
def _daily(at, **more):
    return {"cond_type": "time", "time_mode": "daily", "name": "정시", "scheduled_time": at, **more}


def _clocked(now):
    engine, said = _engine(is_running=True)
    clock = {"now": now}
    engine._get_effective_now = lambda cond: clock["now"]
    return engine, said, clock


def test_같은_시간_조건을_쓰는_감시_둘이_모두_실행된다():
    at = datetime.now() + timedelta(seconds=2)
    monitors = [{"id": "가", "cond_index": 0}, {"id": "나", "cond_index": 0}]
    engine, _ = _engine()
    fired = _watch(engine, [_daily(at.strftime("%H:%M:%S"))], lambda m: time.sleep(0.05), 3.2, monitors)
    assert sorted(fired) == ["가", "나"]       # 확인 시각이 몇 ms 어긋나 순서는 바뀔 수 있다


@pytest.mark.parametrize("weekdays", [None, [4]])       # 2026-12-25는 금요일
def test_자정을_넘긴_회차를_늦게라도_한_번_실행한다(weekdays):
    target = datetime(2026, 12, 25, 23, 59, 50)
    engine, said, clock = _clocked(target - timedelta(minutes=1))
    cond = _daily("23:59:50", weekdays=weekdays)
    assert engine._evaluate_single_condition(cond, None, "") is False
    clock["now"] = target + timedelta(seconds=30)
    assert engine._evaluate_single_condition(cond, None, "") is True
    assert any("30초 늦게" in m for m in said), said
    clock["now"] = target + timedelta(seconds=31)
    assert engine._evaluate_single_condition(cond, None, "") is False


def test_자정을_넘겨_놓친_회차를_알리고_다음_회차는_정상으로_실행한다():
    target = datetime(2026, 12, 25, 23, 58, 0)
    engine, said, clock = _clocked(target - timedelta(minutes=8))
    cond = _daily("23:58:00")
    engine._evaluate_single_condition(cond, None, "")
    clock["now"] = datetime(2026, 12, 26, 7, 0, 0)
    assert engine._evaluate_single_condition(cond, None, "") is False
    assert len([m for m in said if "놓쳤습니다" in m]) == 1, said
    clock["now"] = target + timedelta(days=1)
    assert engine._evaluate_single_condition(cond, None, "") is True


def test_늦게_시작한_실행은_어제_회차를_말하지_않는다():
    engine, said, _ = _clocked(datetime(2026, 12, 26, 0, 0, 20))
    assert engine._evaluate_single_condition(_daily("23:59:50"), None, "") is False
    assert not said


def test_자정_예약은_다음_회차가_다가오면_촘촘히_본다():
    engine, _, _ = _clocked(datetime(2026, 12, 25, 23, 59, 59, 800000))
    assert engine._next_poll_delay(_daily("00:00:00")) <= 0.05


def test_자정_직전_회차는_자정을_넘겨도_두_번_실행되지_않는다():
    engine, _, clock = _clocked(datetime(2026, 12, 25, 23, 59, 59))
    cond = _daily("23:59:59")
    first = engine._evaluate_single_condition(cond, None, "")
    clock["now"] = datetime(2026, 12, 26, 0, 0, 0)
    assert (first, engine._evaluate_single_condition(cond, None, "")) == (True, False)


# ---------------------------------------------------------------- 5. 색 수를 줄인 이미지
@pytest.mark.parametrize("mode,fmt", [("RGB", "PNG"), ("RGBA", "PNG"), ("P", "PNG"), ("P", "GIF"), ("L", "PNG"),
                                      ("LA", "PNG")])
def test_팔레트와_흑백_이미지도_화면에서_찾는다(mode, fmt):
    image = Image.new("RGB", (60, 40), "white")
    ImageDraw.Draw(image).rectangle((5, 5, 30, 30), fill="red")
    out = io.BytesIO()
    (image if mode == "RGB" else image.convert(mode)).save(out, fmt)
    data = base64.b64encode(out.getvalue()).decode()
    screen = Image.new("RGB", (200, 150), "gray")
    screen.paste(image, (100, 80))
    engine, said = _engine()
    cond = {"cond_type": "image", "name": "버튼", "images": [data], "threshold": 0.8}
    assert engine._evaluate_single_condition(cond, screen, "") is True
    engine._grab_screen = lambda *a, **k: (screen, 0, 0)
    click = {"type": "find_click", "name": "클릭", "target_type": "image", "images": [data], "threshold": 0.8}
    assert len(engine._find_all_matches(click)) == 1, said


def test_감시_하나가_실패해도_아래_감시는_확인한다():
    engine, said = _engine(variables={"팝업": 1.0})
    real = engine._evaluate_single_condition

    def look(cond, *args):
        if cond["name"] == "고장":
            raise ValueError("읽을 수 없음")
        return real(cond, *args)
    engine._evaluate_single_condition = look

    def close(_monitor):
        engine.variables["팝업"] = 0.0
    assert _watch(engine, [_var("고장"), _var()], close, 0.5) == ["m1"]
    assert len([m for m in said if "고장" in m]) == 1, said


# ---------------------------------------------------------------- 8. 서버 시간 동기화
def _sync(**more):
    return _daily("09:00:00", sync_url="my.server.example", **more)


def test_주소에_https가_없으면_붙인다(monkeypatch):
    import requests
    asked = []

    class Answer:
        headers = {"Date": "Fri, 25 Dec 2026 00:00:00 GMT"}
    monkeypatch.setattr(requests, "head", lambda url, **_k: asked.append(url) or Answer())
    engine, _ = _engine()
    engine._fetch_server_time_offset("my.server.example")
    engine._fetch_server_time_offset("http://a.example")
    assert asked == ["https://my.server.example", "http://a.example"]


def test_서버_시각을_받지_못하면_어느_칸인지와_이_PC의_시계를_쓴다고_한_번_알린다():
    asked = []
    engine, said = _engine(is_running=True, _fetch_server_time_offset=lambda url: asked.append(url))
    for _ in range(4):
        engine._evaluate_single_condition(_sync(), None, "")
        engine._next_poll_delay(_sync())
    told = [m for m in said if "서버 시간 동기화" in m]
    assert len(told) == 1 and "'정시'" in told[0] and "이 PC의 시계로 실행합니다" in told[0], said
    assert len(asked) == 1, "실패를 기억하지 않아 확인할 때마다 다시 물었다"


def test_응답_없는_서버가_다른_감시를_막지_않는다():
    release = threading.Event()
    engine, _ = _engine(variables={"팝업": 1.0}, _fetch_server_time_offset=lambda url: release.wait(2) and None)
    when, began = [], time.time()

    def close(_monitor):
        when.append(time.time() - began)
        engine.variables["팝업"] = 0.0
    try:
        assert _watch(engine, [_sync(), _var()], close, 0.8) == ["m1"]
        assert when[0] < 0.6
    finally:
        release.set()


def test_처음_서버_시각을_받기_전에는_이_PC의_시계로_판단하지_않는다():
    """이 PC의 시계로는 지금이 예약 시각이지만 서버 시각으로는 한 시간 뒤다."""
    def slow(_url):
        time.sleep(0.2)
        return timedelta(hours=-1)
    engine, _ = _engine(is_running=True, _fetch_server_time_offset=slow)
    cond = dict(_sync(), scheduled_time=datetime.now().strftime("%H:%M:%S"))
    assert engine._evaluate_single_condition(cond, None, "", (0, 0), "감시") is False
    assert engine._evaluate_single_condition(cond, None, "") is False      # 기다리는 트리거는 답을 듣고 판단한다


# ---------------------------------------------------------------- 9. 최대 대기·전체 실행 시간
def _never():
    return dict(_var(), var_value=9, poll_interval=4)


@pytest.mark.parametrize("where", ["순서", "사이클", "재시도"])
def test_확인_주기가_길어도_최대_대기를_넘기지_않는다(where):
    engine, _ = _engine(variables={"팝업": 0.0}, is_running=True, conditions=[_never()])
    step = {"type": "trigger", "condition_index": 0, "cond_index": 0, "timeout": 0.4, "timeout_unit": "s",
            "target_type": "none", "after_trigger": "resume", "not_detected_action": "skip"}
    began = time.monotonic()
    if where == "순서":
        engine._execute_sequence_trigger(step)
    elif where == "사이클":
        engine._execute_trigger_block(step)
    else:
        assert engine._wait_for_retry_success(engine.conditions[0], 0.4) is False
    assert 0.35 < time.monotonic() - began < 1.5


def test_확인_주기가_길어도_전체_실행_시간을_넘기지_않는다():
    engine, _ = _engine(variables={"팝업": 0.0}, is_running=True, conditions=[_never()], global_loop_mode="duration")
    engine._active_global_duration_seconds = 0.4
    engine._global_start_mono = engine._now()
    began = time.monotonic()
    with pytest.raises(macro_core.MacroTriggerException):
        engine._execute_sequence_trigger({"type": "trigger", "condition_index": 0, "timeout": 0})
    assert time.monotonic() - began < 1.5


# ---------------------------------------------------------------- 늦은 이유
def _late(prepare=lambda engine: None):
    target = datetime.now().replace(microsecond=0)
    engine, said, clock = _clocked(target - timedelta(seconds=5))
    cond = {"cond_type": "time", "name": "정시", "time_mode": "once", "scheduled_date": f"{target:%Y-%m-%d}",
            "scheduled_time": f"{target:%H:%M:%S}"}
    engine._evaluate_single_condition(cond, None, "")
    prepare(engine)
    clock["now"] = target + timedelta(seconds=40)
    assert engine._evaluate_single_condition(cond, None, "") is True
    return [m for m in said if "늦게 확인" in m][0]


def test_일시정지로_늦었으면_그렇게_말한다():
    assert "일시정지 상태였습니다" in _late(
        lambda engine: setattr(engine, "_pause_spans", [(time.time() - 100, time.time() + 1)]))


def test_절전으로_늦었으면_그렇게_말한다(monkeypatch):
    monkeypatch.setattr(macro_core.window_utils, "awake_seconds", lambda: 1000.0)

    def slept(engine):                                   # 마지막 확인 뒤 45초 중 1초만 깨어 있었다
        next(iter(engine._time_watch.values()))["seen"] = (time.time() - 45, 999.0)
    assert "절전 모드였습니다" in _late(slept)


def test_이유를_모르면_단정하지_않는다():
    text = _late()
    assert "오래 걸렸을 수 있습니다" in text and "실행되고 있었습니다" not in text


def test_일시정지하면_그_구간을_남긴다():
    engine, _ = _engine(is_running=True)
    began = time.time()
    engine.pause_macro()
    time.sleep(0.05)
    engine.resume_macro()
    (start, end), = engine._pause_spans
    assert began <= start < end <= time.time()


# ---------------------------------------------------------------- 리허설: '사라질 때'와 최대 대기 0
def _rehearse(cond, cfg, value, answer=None, sequence=False):
    """→ (실행한 동작들, 물은 글들, 기록들, 리허설이 계속되는가)"""
    engine, _ = _engine(variables={"팝업": value}, dry_run=True, is_running=True)
    went, events = [], []
    engine._apply_trigger_directive = lambda cfg, what, **k: went.append(what)
    engine._execute_trigger_target = lambda cfg: None
    engine.dry_run_event_callback = events.append

    def reply():
        end = time.time() + 5
        while time.time() < end and not any(e["kind"] == "question" for e in list(events)):
            time.sleep(0.01)
        time.sleep(0.05)
        engine.dry_run_answer = answer
    if answer is not None:
        threading.Thread(target=reply, daemon=True).start()
    engine._dry_run_check_trigger(cond, {"after_trigger": "resume", "not_detected_action": "stop", "timeout": 3, **cfg},
                                  has_target=sequence)
    going, engine.is_running = engine.is_running, False
    text = lambda kind: [e["message"] for e in events if e["kind"] == kind]
    return went, text("question"), text("log"), going


@pytest.mark.parametrize("value,expected", [(0.0, "resume"), (1.0, "stop")])
def test_리허설의_한_번_확인은_사라질_때를_뒤집는다(value, expected):
    went, asked, _, _ = _rehearse(_var(mode="disappear"), {"check_once": True}, value)
    assert went == [expected] and not asked


@pytest.mark.parametrize("answer,expected", [(True, "resume"), (False, "stop")])
def test_리허설의_사라질_때_대기는_지금_맞으면_묻는다(answer, expected):
    went, asked, _, _ = _rehearse(_var(mode="disappear"), {}, 1.0, answer)
    assert went == [expected] and len(asked) == 1 and "사라질 때" in asked[0]


def test_리허설의_사라질_때_대기는_처음부터_맞지_않으면_시간이_지난_것이다():
    went, asked, _, _ = _rehearse(_var(mode="disappear"), {}, 0.0)
    assert went == ["stop"] and not asked


def test_리허설의_감지_기준은_실행_순서_항목의_값이_먼저다():
    went, asked, _, _ = _rehearse(_var(mode="always"), {"trigger_mode": "disappear"}, 0.0, sequence=True)
    assert went == ["stop"] and not asked
    went, asked, _, _ = _rehearse(_var(mode="disappear"), {"trigger_mode": "always"}, 1.0, sequence=True)
    assert went == ["resume"] and not asked


def test_리허설은_최대_대기가_0이면_시간이_지나면의_동작을_실행하지_않는다():
    went, _, logs, going = _rehearse(_var(), {"timeout": 0}, 0.0)
    assert went == [] and going is False
    assert any("맞을 때까지 계속 대기합니다" in m for m in logs), logs
    image = {"cond_type": "image", "name": "그림", "images": []}
    went, asked, _, going = _rehearse(image, {"timeout": 0}, 0.0, answer=False)
    assert went == [] and going is False and "계속 대기" in asked[0]
    went, _, _, going = _rehearse(image, {"timeout": 0}, 0.0, answer=True)
    assert went == ["resume"] and going is True
    went, _, _, going = _rehearse(_var(), {"timeout": 0, "check_once": True}, 0.0)
    assert went == ["stop"] and going is True


# ---------------------------------------------------------------- 7·10. AI 이어가기
def _scheduler(tmp_path, sender, monkeypatch, now=None):
    monkeypatch.setattr(ps, "TICK_SECONDS", 0.02)
    store = ps.PromptScheduleStore(str(tmp_path / "s.json"))
    windows, said = [], []
    scheduler = ps.PromptScheduler(
        store, sender=lambda **k: windows.append(k) or {"sent": True}, status_callback=said.append,
        now_callback=now or datetime.now, terminal_sender=sender)
    scheduler._set_awake = lambda on: None
    made = store.create({"name": "밤 일", "kind": "prompt", "time": "00:03", "repeat": "daily", "text": "옛 내용",
                         "via": "codex_cli", "folder": str(tmp_path)})
    return scheduler, store, made, windows, said


def _until(check, seconds=5):
    end = time.time() + seconds
    while not check() and time.time() < end:
        time.sleep(0.01)
    assert check()


def _limited(tmp_path, monkeypatch, change):
    """첫 전송이 한도에 걸려 기다리는 동안 change를 한다. → (보낸 글들, 마지막 기록, 창으로 보낸 것)"""
    sent = []

    def sender(schedule, job):
        sent.append(schedule["text"])
        if len(sent) == 1:
            raise hj.QuotaError("codex_cli", "한도")
        return "끝"
    scheduler, store, made, windows, _ = _scheduler(tmp_path, sender, monkeypatch)
    monkeypatch.setattr(ps, "QUOTA_RETRY_EVERY", 0.5)
    today = datetime.now().replace(hour=0, minute=3, second=0, microsecond=0)
    scheduler.fire(made, occurrence=today.isoformat())
    _until(lambda: store.list()[0]["last_result"] == "waiting")
    change(store, made)
    _until(lambda: not scheduler.running_ids())
    return sent, (store.list() or [{}])[0], windows


def _edit(**fields):
    return lambda store, made: store.update(made["id"], {**made, **fields})


def test_한도를_기다리는_예약을_끄면_전송하지_않는다(tmp_path, monkeypatch):
    sent, last, _ = _limited(tmp_path, monkeypatch, lambda s, m: s.set_enabled(m["id"], False))
    assert sent == ["옛 내용"] and last["last_result"] == "cancelled" and "꺼서" in last["last_detail"]


def test_한도를_기다리는_예약을_삭제하면_전송하지_않는다(tmp_path, monkeypatch):
    sent, last, _ = _limited(tmp_path, monkeypatch, lambda s, m: s.delete(m["id"]))
    assert sent == ["옛 내용"] and last == {}


def test_한도를_기다리는_동안_수정한_내용으로_전송한다(tmp_path, monkeypatch):
    sent, last, _ = _limited(tmp_path, monkeypatch, _edit(text="새 내용"))
    assert sent == ["옛 내용", "새 내용"] and last["last_result"] == "sent"


def test_전송_시각을_변경하면_기다리던_전송은_취소한다(tmp_path, monkeypatch):
    sent, last, _ = _limited(tmp_path, monkeypatch, _edit(time="23:59"))
    assert sent == ["옛 내용"] and last["last_result"] == "cancelled" and "시각" in last["last_detail"]


def test_전송_방법을_창으로_변경하면_창으로_전송한다(tmp_path, monkeypatch):
    sent, last, windows = _limited(tmp_path, monkeypatch, _edit(via="window", window_title="메모장", text="새 내용"))
    assert sent == ["옛 내용"] and last["last_result"] == "sent"
    assert [(w["text"], w["window_title"]) for w in windows] == [("새 내용", "메모장")]


def _while_running(tmp_path, monkeypatch):
    release, sent = threading.Event(), []

    def sender(schedule, job):
        sent.append(schedule["text"])
        release.wait(5)
        return "끝"
    clock = [datetime.now().replace(hour=0, minute=2, second=50, microsecond=0) + timedelta(days=1)]
    scheduler, store, made, _, said = _scheduler(tmp_path, sender, monkeypatch, lambda: clock[0])
    scheduler.fire(made)                              # 지금 바로 전송
    _until(lambda: sent)
    clock[0] += timedelta(seconds=20)                 # 제 시각
    scheduler.tick()
    scheduler.tick()
    return scheduler, store, sent, release, clock, said


def test_실행_중에_온_회차는_끝나면_한_번_전송한다(tmp_path, monkeypatch):
    scheduler, store, sent, release, clock, said = _while_running(tmp_path, monkeypatch)
    release.set()
    _until(lambda: not scheduler.running_ids())
    clock[0] += timedelta(seconds=30)
    scheduler.tick()
    _until(lambda: len(sent) == 2 and not scheduler.running_ids())
    scheduler.tick()
    assert len(sent) == 2 and store.list()[0]["last_result"] == "sent"
    assert len([m for m in said if "아직 전송하지 못했습니다" in m]) == 1, said


def test_끝내_전송하지_못한_회차는_놓쳤다고_남는다(tmp_path, monkeypatch):
    scheduler, store, sent, release, clock, _ = _while_running(tmp_path, monkeypatch)
    clock[0] += timedelta(seconds=ps.GRACE_SECONDS + 5)
    scheduler.tick()
    assert store.list()[0]["last_result"] == "missed"
    release.set()
    _until(lambda: not scheduler.running_ids())
    last = store.list()[0]                            # 끝난 결과가 놓친 기록을 덮지 않는다
    assert last["last_result"] == "missed" and "00:03부터" in last["last_detail"] and "끝" in last["last_detail"]
    assert len(sent) == 1


# ---------------------------------------------------------------- 11·12·14. 서버
@pytest.fixture
def server(monkeypatch):
    import backend.server as srv
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    monkeypatch.setattr(srv, "engine", engine)
    monkeypatch.setattr(srv, "agent_runtime", None)
    for name in ("save_snapshot", "broadcast_state_update", "broadcast_status"):
        monkeypatch.setattr(srv, name, lambda *a, **k: None)
    return srv


def _edit_trigger(srv, after, **fields):
    return srv.edit_cycle_trigger(srv.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, timeout=3, after_trigger=after, not_detected_action="skip", **fields))


def test_사이클_트리거의_실행_순서_변경에_소수_초를_저장한다(server):
    server.engine.conditions = [_var()]
    server.engine.cycles = [{"name": "A", "actions": [{"type": "trigger", "cond_index": 0}]}]
    _edit_trigger(server, "change_order", new_order="1", change_order_loop_mode="duration", change_order_loop_val=2.5)
    assert server.engine.cycles[0]["actions"][0]["change_order_loop_val"] == 2.5
    assert server.CycleTriggerAddRequest(
        cycle_index=0, condition_index=0, change_order_loop_val=2.5).change_order_loop_val == 2.5


def test_텍스트_저장_트리거를_고쳐도_텍스트가_남는다(server):
    server.engine.conditions = [_var()]
    server.engine.cycles = [{"name": "A", "actions": [{
        "type": "trigger", "cond_index": 0, "after_trigger": "variable_edit", "var_edit_name": "상태",
        "var_edit_operator": "settext", "var_edit_text": "옛 글"}]}]
    _edit_trigger(server, "variable_edit", var_edit_name="상태", var_edit_operator="settext", var_edit_value=0,
                  var_edit_text="새 글")
    saved = server.engine.cycles[0]["actions"][0]
    assert (saved["var_edit_operator"], saved["var_edit_text"]) == ("settext", "새 글")
    _edit_trigger(server, "variable_edit", var_edit_name="상태", var_edit_operator="=", var_edit_value=3)
    assert "var_edit_text" not in server.engine.cycles[0]["actions"][0]
    step, error = server._build_var_step(server.CycleVarStepRequest(
        cycle_index=0, var_edit_name="상태", var_edit_operator="settext", var_edit_text="완료"))
    assert error is None and step["var_edit_text"] == "완료"


def test_매크로가_실행_중이_아니면_신호를_받았다고_답하지_않는다(server):
    server.engine.conditions = [{"cond_type": "signal", "name": "c", "signal_name": "끝", "signal_expect": "ok"}]
    server.engine.is_running = False
    answer = server.receive_signal(server.SignalRequest(name="끝"))
    assert answer["status"] == "ignored" and "실행 중이 아니" in answer["message"]
    server.engine.is_running = True
    assert server.receive_signal(server.SignalRequest(name="끝"))["status"] == "received"
    server.engine.is_running = False
