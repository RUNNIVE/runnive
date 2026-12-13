# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 창 크기·위치 조절 · ⚙️ 프로그램 확인·종료.

창 닫기(close_window)와 나란한 짝이다 - 그쪽은 **없애고** 이쪽은 **치우고 부르고 놓는다.**
프로그램 쪽은 **창이 없는 것까지 본다**(백그라운드 도구, 창을 아직 안 띄운 시작 직후).

여기 시험이 지키는 선:
  - **맨 앞으로 가져오기가 막히면 조용히 넘어가지 않는다.** Windows가 막는 것은 정상이고
    (타이핑 중에 창이 튀어나오면 비밀번호가 엉뚱한 곳에 들어간다), 조용히 넘어가면
    뒤따르는 클릭이 엉뚱한 창에 꽂힌다.
  - **다룰 창이 없으면 실패다.** 닫기는 이미 없으면 목적을 이룬 것이지만 최소화·포커스는
    대상이 있어야 뜻이 있다.
  - **끝나기를 기다릴 때 반드시 제한 시간이 있고, 기다리는 동안에도 정지가 듣는다.**
  - **이미 끝나 있으면 기다리지 않는다.** 켜고 준비하는 사이에 끝나버리는 것은 기본 상황이다.

진짜 창이나 프로세스는 하나도 건드리지 않는다 - window_utils를 통째로 가짜로 바꿔친다.
"""
import time

import macro_core
import script_format
from macro_core import MacroEngine


class _FakeWindows:
    """창·프로세스 API를 대신한다. 무엇을 요청받았는지만 적는다."""

    def __init__(self, *, windows=None, foreground=111, focus_ok=True,
                 move_ok=True, pids=None, show_ok=True, 상태먹힘=True):
        self.calls = []
        # 창의 겉모습을 흉내낸다. 엔진이 최소화/최대화/복원 뒤에 **정말 그렇게 됐는지**
        # 눈으로 확인하므로(ShowWindow의 반환값만으로는 못 가른다), 가짜도 상태를 들고
        # 있어야 한다. 상태먹힘=False면 "시켰는데 안 바뀌는 창"을 흉내낸다.
        self.상태 = "보통"
        self._show_ok = show_ok
        self._상태먹힘 = 상태먹힘
        self._windows = windows if windows is not None else [{"hwnd": 222, "title": "메모장"}]
        self._foreground = foreground
        self._focus_ok = focus_ok
        self._move_ok = move_ok
        self._pids = list(pids or [])
        self.gone = set()
        self.terminated = []

    # --- 창 ---
    def foreground_window(self):
        return self._foreground

    def find_windows(self, title, process=None):
        if not title and not process:
            return []
        return self._windows

    def minimize_window(self, hwnd):
        self.calls.append(("minimize", hwnd))
        if self._상태먹힘:
            self.상태 = "최소화"
        return self._show_ok

    def maximize_window(self, hwnd):
        self.calls.append(("maximize", hwnd))
        if self._상태먹힘:
            self.상태 = "최대화"
        return self._show_ok

    def restore_window(self, hwnd):
        self.calls.append(("restore", hwnd))
        if self._상태먹힘:
            self.상태 = "보통"
        return self._show_ok

    def is_minimized(self, hwnd):
        return self.상태 == "최소화"

    def is_maximized(self, hwnd):
        return self.상태 == "최대화"

    def focus_window(self, hwnd):
        self.calls.append(("focus", hwnd))
        return self._focus_ok

    def align_window(self, hwnd, x, y, width, height):
        self.calls.append(("move", hwnd, x, y, width, height))
        return self._move_ok

    # --- 프로세스 ---
    def find_processes(self, name):
        return list(self._pids)

    def process_is_gone(self, pid):
        return pid in self.gone

    def terminate_process(self, pid):
        self.terminated.append(pid)
        return True


def _engine(fake, **variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine._fake = fake
    return engine


def _run(engine, fake, method, action):
    real = macro_core.window_utils
    macro_core.window_utils = fake
    try:
        getattr(engine, method)(action)
    finally:
        macro_core.window_utils = real


# ── 🪟 창 크기·위치 조절 ────────────────────────────────────────────────────────
def test_최소화_최대화_복원이_각각_불린다():
    for op in ("minimize", "maximize", "restore"):
        fake = _FakeWindows()
        engine = _engine(fake)
        _run(engine, fake, "_window_control",
             {"type": "window_ctl", "op": op, "target": "match", "title_pattern": "메모장"})
        assert fake.calls == [(op, 222)], fake.calls


def test_맨_앞_창을_대상으로_삼을_수_있다():
    fake = _FakeWindows(foreground=999)
    engine = _engine(fake)
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "minimize", "target": "foreground"})
    assert fake.calls == [("minimize", 999)]


def test_사이클에_연결된_창을_대상으로_삼을_수_있다():
    fake = _FakeWindows()
    engine = _engine(fake)
    engine._current_bound_hwnd = 777
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "restore", "target": "bound"})
    assert fake.calls == [("restore", 777)]


def test_위치와_크기를_옮긴다():
    fake = _FakeWindows()
    engine = _engine(fake)
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "move", "target": "match", "title_pattern": "메모장",
          "x": 10, "y": 20, "width": 800, "height": 600})
    assert fake.calls == [("move", 222, 10, 20, 800, 600)]


def test_창_이동이_실패했는데_성공했다고_말하지_않는다():
    """SetWindowPos가 실패하면 창은 그대로인데 뒤 좌표 액션은 옮겨졌다고 믿게 된다."""
    fake = _FakeWindows(move_ok=False)
    engine = _engine(fake)
    said = []
    engine.update_status = said.append
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "name": "자리잡기", "op": "move",
          "target": "match", "title_pattern": "메모장",
          "x": 10, "y": 20, "width": 800, "height": 600})

    assert not any("위치·크기 옮김" in message for message in said), said
    assert (engine.last_failure or {}).get("kind") == "window_operation_failed"


def test_창_제목에_변수가_통한다():
    fake = _FakeWindows()
    engine = _engine(fake, 창이름="보고서")
    seen = []
    fake.find_windows = lambda title, process=None: (seen.append(title), fake._windows)[1]
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "focus", "target": "match",
          "title_pattern": "${창이름}"})
    assert seen == ["보고서"], seen


def test_맨_앞으로_가져오기가_막히면_조용히_넘어가지_않는다():
    """Windows가 막는 것은 정상적인 실패다. 조용히 넘어가면 뒤따르는 클릭이 엉뚱한
    창에 꽂히는데, 사용자는 좌표를 의심하게 된다."""
    fake = _FakeWindows(focus_ok=False)
    engine = _engine(fake)
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "focus", "target": "match", "title_pattern": "메모장"})
    assert any("앞으로 가져오는 것을 막았습니다" in m for m in seen), seen
    assert (engine.last_failure or {}).get("kind") == "window_focus_denied"


def test_다룰_창이_없으면_실패로_남긴다():
    """닫기는 이미 없으면 목적을 이룬 것이지만, 최소화·포커스는 대상이 있어야 뜻이 있다."""
    fake = _FakeWindows(windows=[])
    engine = _engine(fake)
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "minimize", "target": "match", "title_pattern": "없는창"})
    assert fake.calls == []
    assert (engine.last_failure or {}).get("kind") == "window_not_found"


def test_대상을_안_정하면_실행하지_않는다():
    fake = _FakeWindows()
    engine = _engine(fake)
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "focus", "target": "match"})
    assert fake.calls == []
    assert any("찾지 못했습니다" in m for m in seen), seen


def test_모르는_창_동작은_실행하지_않는다():
    fake = _FakeWindows()
    engine = _engine(fake)
    _run(engine, fake, "_window_control",
         {"type": "window_ctl", "op": "흔들기", "target": "foreground"})
    assert fake.calls == []


def test_리허설에서는_창을_건드리지_않는다():
    engine = MacroEngine()
    label = engine._describe_action_for_dry_run(
        {"type": "window_ctl", "op": "minimize", "target": "foreground", "name": "치우기"})
    assert "리허설에서는 건드리지 않습니다" in label, label


# ── ⚙️ 프로그램 확인·종료 ──────────────────────────────────────────────────
def test_돌고_있으면_1_아니면_0으로_담긴다():
    fake = _FakeWindows(pids=[123])
    engine = _engine(fake)
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "running", "process_name": "excel.exe",
          "var_name": "켜짐"})
    assert engine.variables["켜짐"] == 1.0

    fake = _FakeWindows(pids=[])
    engine = _engine(fake)
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "running", "process_name": "excel.exe",
          "var_name": "켜짐"})
    assert engine.variables["켜짐"] == 0.0


def test_결과가_숫자라서_조건에_바로_쓰인다():
    fake = _FakeWindows(pids=[123])
    engine = _engine(fake)
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "running", "process_name": "excel.exe",
          "var_name": "켜짐"})
    assert engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "켜짐", "var_operator": "==",
         "var_value": 1}, None, (0, 0)) is True


def test_이미_끝나_있으면_기다리지_않는다():
    """켜고 준비하는 사이에 벌써 끝나버리는 것은 드문 일이 아니라 기본 상황이다.
    거기서 기다리면 영영 안 끝난다."""
    fake = _FakeWindows(pids=[])
    engine = _engine(fake)
    started = time.time()
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "wait_exit", "process_name": "convert.exe",
          "var_name": "끝남", "timeout": 30})
    assert time.time() - started < 3
    assert engine.variables["끝남"] == 1.0


def test_끝나면_기다림이_풀린다():
    fake = _FakeWindows(pids=[555])
    engine = _engine(fake)
    checks = {"n": 0}

    def _gone(pid):
        checks["n"] += 1
        return checks["n"] > 2      # 세 번째 확인에서 끝난다

    fake.process_is_gone = _gone
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "wait_exit", "process_name": "convert.exe",
          "var_name": "끝남", "timeout": 30})
    assert engine.variables["끝남"] == 1.0


def test_제한_시간이_지나면_기다림을_멈춘다():
    """대상이 안 끝나면 매크로도 함께 멈추고 F10까지 막힌다."""
    fake = _FakeWindows(pids=[555])
    engine = _engine(fake)
    started = time.time()
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "wait_exit", "process_name": "안끝남.exe",
          "var_name": "끝남", "timeout": 1})
    elapsed = time.time() - started
    assert elapsed < 8, f"제한 시간이 안 먹었다 ({elapsed:.1f}초)"
    assert engine.variables["끝남"] == 0.0
    assert (engine.last_failure or {}).get("kind") == "process_wait_timeout"


def test_시간_초과에_정지할_수도_있다():
    fake = _FakeWindows(pids=[555])
    engine = _engine(fake)
    try:
        _run(engine, fake, "_process_control",
             {"type": "process_ctl", "op": "wait_exit", "process_name": "안끝남.exe",
              "timeout": 1, "on_error": "stop"})
        raise AssertionError("정지하지 않았다")
    except macro_core.MacroTriggerException:
        pass
    assert engine.is_running is False


def test_기다리는_동안에도_정지가_먹는다():
    import threading

    fake = _FakeWindows(pids=[555])
    engine = _engine(fake)
    stopper = threading.Timer(0.6, lambda: setattr(engine, "is_running", False))
    stopper.start()
    started = time.time()
    try:
        _run(engine, fake, "_process_control",
             {"type": "process_ctl", "op": "wait_exit", "process_name": "안끝남.exe",
              "timeout": 60})
    finally:
        stopper.cancel()
    elapsed = time.time() - started
    assert elapsed < 8, f"정지를 눌러도 계속 기다렸다 ({elapsed:.1f}초)"
    assert engine.last_failure is None, "사용자가 세운 것을 실패로 기록했다"


def test_강제_종료는_찾은_것을_전부_끝낸다():
    fake = _FakeWindows(pids=[1, 2, 3])
    engine = _engine(fake)
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "kill", "process_name": "hung.exe"})
    assert fake.terminated == [1, 2, 3]


def test_이미_안_돌고_있으면_끝낼_것이_없다():
    fake = _FakeWindows(pids=[])
    engine = _engine(fake)
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "kill", "process_name": "hung.exe"})
    assert fake.terminated == []
    assert engine.last_failure is None


def test_프로그램_이름이_비면_실행하지_않는다():
    fake = _FakeWindows(pids=[1])
    engine = _engine(fake)
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    _run(engine, fake, "_process_control",
         {"type": "process_ctl", "op": "kill", "process_name": "   "})
    assert fake.terminated == []
    assert any("비어 있" in m for m in seen), seen


def test_리허설에서는_종료하지도_기다리지도_않는다():
    engine = MacroEngine()
    kill_label = engine._describe_action_for_dry_run(
        {"type": "process_ctl", "op": "kill", "process_name": "x.exe", "name": "끝내기"})
    wait_label = engine._describe_action_for_dry_run(
        {"type": "process_ctl", "op": "wait_exit", "process_name": "x.exe", "name": "대기"})
    assert "종료하지 않습니다" in kill_label, kill_label
    assert "기다리지 않습니다" in wait_label, wait_label


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
SRC = '''
cycle "정리":
    window "띄우기" op=focus target=match title="메모장"
    window "치우기" op=minimize target=foreground
    window "자리잡기" op=move target=bound at=0,0,1280,720
    process "도는가" op=running name="excel.exe" into="엑셀켜짐"
    process "기다리기" op=wait_exit name="convert.exe" into="끝남" timeout=300s on_error=stop
    process "끝내기" op=kill name="hung.exe"

sequence:
    run cycle "정리"
'''


def _snapshot(data):
    return sorted(
        (a.get("name"), a.get("type"), a.get("op"), a.get("target"),
         a.get("title_pattern"), a.get("process_name"), a.get("var_name"),
         a.get("x"), a.get("y"), a.get("width"), a.get("height"),
         a.get("timeout"), a.get("on_error"))
        for a in data["actions"].values()
        if a.get("type") in ("window_ctl", "process_ctl"))


def test_스크립트로_읽힌다():
    data = script_format.parse_script(SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["띄우기"]["op"] == "focus" and acts["띄우기"]["title_pattern"] == "메모장"
    assert acts["치우기"]["target"] == "foreground"
    assert (acts["자리잡기"]["x"], acts["자리잡기"]["y"]) == (0, 0)
    assert (acts["자리잡기"]["width"], acts["자리잡기"]["height"]) == (1280, 720)
    assert acts["도는가"]["process_name"] == "excel.exe"
    assert acts["도는가"]["var_name"] == "엑셀켜짐"
    assert acts["기다리기"]["timeout"] == 300.0
    assert acts["기다리기"]["on_error"] == "stop"
    assert acts["끝내기"]["op"] == "kill"


def test_왕복해도_그대로다():
    first = script_format.parse_script(SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert "raw_action" not in text, "읽을 수 있는 문장 대신 base64로 나갔다"


def test_잘못_쓰면_무엇이_틀렸는지_알려준다():
    bad = [
        ('window "a" target=match title="x"', "op"),
        ('window "a" op=흔들기 target=foreground', "op"),
        ('window "a" op=focus target=match', "title"),
        ('window "a" op=move target=foreground', "at"),
        ('process "a" name="x.exe"', "op"),
        ('process "a" op=running name="x.exe"', "into"),
        ('process "a" op=kill', "name"),
    ]
    for line, expected in bad:
        src = f'cycle "c":\n    {line}\n\nsequence:\n    run cycle "c"\n'
        try:
            script_format.parse_script(src, assets_dir=None)
            raise AssertionError(f"오류를 안 냈다: {line}")
        except script_format.ScriptParseError as exc:
            assert expected in str(exc), f"{line} -> {exc}"


def test_결과_변수는_안_채워지는_변수로_잘못_보고되지_않는다():
    data = script_format.parse_script(SRC, assets_dir=None)
    warnings = script_format._check_variable_use(data)
    assert not any("엑셀켜짐" in w and "아무도" in w for w in warnings), warnings


# ── 최소화·최대화·복원의 실패를 삼키지 않는가 ────────────────────────────────────
def _말한것들(fake, action):
    engine = _engine(fake)
    말 = []
    engine.update_status = lambda m: 말.append(str(m))
    _run(engine, fake, "_window_control", action)
    return engine, 말


def test_창이_닫혀_최소화가_안_되면_성공했다고_하지_않는다():
    """창을 찾은 뒤 실제로 다루기까지 사이에 그 프로그램이 닫히는 일은 흔하다.

    예전에는 ShowWindow의 반환값을 버리고 "🪟 메모장 최소화"를 띄웠다. 사용자는 창이
    치워졌다고 믿는데 그대로 있으니, 뒤따르는 좌표 클릭이 엉뚱한 창에 꽂힌다.
    형제인 맨 앞으로 가져오기와 위치 옮기기는 이미 검사하고 있었다.
    """
    fake = _FakeWindows(show_ok=False, 상태먹힘=False)
    engine, 말 = _말한것들(fake, {"type": "window_ctl", "op": "minimize",
                              "target": "match", "title_pattern": "메모장"})
    assert not [m for m in 말 if "🪟" in m and "최소화" in m and "⚠️" not in m], (
        "안 됐는데 됐다고 말합니다: %s" % 말)
    assert [m for m in 말 if "⚠️" in m], "아무 말도 안 했습니다"
    assert engine.last_failure and engine.last_failure["kind"] == "window_operation_failed", (
        getattr(engine, "last_failure", None))


def test_시켰는데_모습이_안_바뀌면_알아챈다():
    """최대화 단추가 없는 도구 창에 최대화를 걸면 ShowWindow는 성공을 돌려주면서
    아무 일도 안 한다. 반환값만 믿으면 이 경우를 놓친다."""
    fake = _FakeWindows(show_ok=True, 상태먹힘=False)
    engine, 말 = _말한것들(fake, {"type": "window_ctl", "op": "maximize",
                              "target": "match", "title_pattern": "메모장"})
    안내 = [m for m in 말 if "⚠️" in m]
    assert 안내, "모습이 안 바뀌었는데 넘어갑니다: %s" % 말
    assert "그대로" in 안내[0], 안내[0]


def test_잘_되면_예전처럼_조용히_성공한다():
    """검사를 넣느라 멀쩡한 실행에 경고가 끼면 실행 로그가 쓸모없어진다."""
    for op, 모습 in (("minimize", "최소화"), ("maximize", "최대화"), ("restore", "복원")):
        fake = _FakeWindows()
        engine, 말 = _말한것들(fake, {"type": "window_ctl", "op": op,
                                  "target": "match", "title_pattern": "메모장"})
        assert not [m for m in 말 if "⚠️" in m], "%s에서 헛경고: %s" % (op, 말)
        assert [m for m in 말 if 모습 in m], "%s 성공 안내가 없습니다: %s" % (op, 말)
        assert getattr(engine, "last_failure", None) is None


def test_복원은_이미_보통_상태여도_성공이다():
    """최소화돼 있지 않은 창에 복원을 걸면 아무 일도 안 일어나는 게 맞다."""
    fake = _FakeWindows()          # 처음부터 "보통"
    engine, 말 = _말한것들(fake, {"type": "window_ctl", "op": "restore",
                              "target": "match", "title_pattern": "메모장"})
    assert not [m for m in 말 if "⚠️" in m], 말
