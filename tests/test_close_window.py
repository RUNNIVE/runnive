# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 창 닫기.

**프로세스를 죽이지 않는다.** 창의 X를 누른 것과 같은 WM_CLOSE를 보낼 뿐이라, 저장하지
않은 내용이 있으면 그 프로그램이 평소처럼 물어본다. 자동화 도구가 남의 작업을 조용히
날려버리면 안 된다 - 여기 시험의 절반은 그 선을 지킨다.
"""
import macro_core
import script_format
from macro_core import MacroEngine


class _FakeWindows:
    """창 API를 대신한다. 진짜 창은 하나도 건드리지 않는다."""

    def __init__(self, found=None, foreground=111, gone=True):
        self.closed = []
        self._found = found if found is not None else [{"hwnd": 222, "title": "메모장"}]
        self._foreground = foreground
        self.terminated = []          # 프로세스를 죽이려 들면 여기 남는다
        self._gone = gone             # 닫기 요청 뒤 창이 실제로 사라지는가

    def foreground_window(self):
        return self._foreground

    def find_windows(self, title, process=None):
        if not title and not process:
            return []
        return self._found

    def close_window(self, hwnd):
        self.closed.append(hwnd)
        return True

    def window_is_gone(self, hwnd):
        return self._gone


def _run(action, *, bound=None, found=None, foreground=111, dry_run=False,
         gone=True, notices=None):
    engine = MacroEngine(update_status_callback=(
        notices.append if notices is not None else (lambda m: None)))
    engine.is_running = True
    engine.use_antiban = False
    engine.dry_run = dry_run
    engine._emit_dry_run = lambda *a, **k: None
    engine._sleep_with_check = lambda *a, **k: None
    engine._current_bound_hwnd = bound
    fake = _FakeWindows(found=found, foreground=foreground, gone=gone)
    saved = macro_core.window_utils
    macro_core.window_utils = fake
    try:
        engine._execute_single_action(action)
    finally:
        macro_core.window_utils = saved
    return fake, engine


# ── 대상 고르기 ───────────────────────────────────────────────────────────────

def test_맨앞_창을_닫는다():
    fake, _ = _run({"type": "close_window", "target": "foreground"}, foreground=111)
    assert fake.closed == [111], fake.closed


def test_사이클에_연결된_창을_닫는다():
    fake, _ = _run({"type": "close_window", "target": "bound"}, bound=333)
    assert fake.closed == [333], fake.closed


def test_제목이나_프로그램_이름으로_찾아_닫는다():
    for action in ({"type": "close_window", "target": "match", "title_pattern": "메모장"},
                   {"type": "close_window", "target": "match", "process_name": "notepad.exe"}):
        fake, _ = _run(action)
        assert fake.closed == [222], (action, fake.closed)


# ── 안전 ─────────────────────────────────────────────────────────────────────

def test_대상을_안_적으면_아무_창도_닫지_않는다():
    """빈 조건이 '아무 창이나'가 되면 사용자의 작업 창이 닫힌다."""
    fake, engine = _run({"type": "close_window", "target": "match"})
    assert fake.closed == [], fake.closed
    assert engine.is_running is True, "정지할 일은 아니다"


def test_닫을_창이_없으면_실패로_보지_않는다():
    """이미 닫혀 있는 것은 정상이다. 여기서 매크로를 멈추면 '닫기'가 '있어야만 하는 창'이 된다."""
    fake, engine = _run({"type": "close_window", "target": "match", "title_pattern": "없는창"},
                        found=[])
    assert fake.closed == []
    assert engine.is_running is True


def test_리허설은_실제로_닫지_않는다():
    fake, _ = _run({"type": "close_window", "target": "foreground"}, dry_run=True)
    assert fake.closed == [], "리허설인데 진짜로 닫았다"


def test_프로세스를_죽이지_않는다():
    """WM_CLOSE만 쓴다. TerminateProcess/taskkill로 끊으면 저장 여부를 묻는 창이
    사라지고 사용자의 작업이 조용히 사라진다."""
    import ast
    import inspect
    import textwrap
    import window_utils

    tree = ast.parse(textwrap.dedent(inspect.getsource(window_utils.close_window)))
    # 주석과 docstring은 뺀다 - 그 안에는 "TerminateProcess를 쓰면 안 되는 이유"가
    # 적혀 있어서, 글자만 훑으면 설명을 위반으로 잘못 읽는다(실제로 그랬다).
    body = tree.body[0].body
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]
    code = "\n".join(ast.dump(node) for node in body)

    assert "WM_CLOSE" in code, code
    for forbidden in ("TerminateProcess", "taskkill", "TerminateThread", "ExitProcess"):
        assert forbidden not in code, f"창 닫기가 {forbidden}을 사용한다"


# ── 저장 형식 ────────────────────────────────────────────────────────────────

def test_스크립트_왕복에서_그대로_남는다():
    actions = {
        "w1": {"type": "close_window", "name": "맨앞 닫기", "target": "foreground"},
        "w2": {"type": "close_window", "name": "바인딩 닫기", "target": "bound"},
        "w3": {"type": "close_window", "name": "메모장 닫기", "target": "match",
               "title_pattern": "메모장", "process_name": "notepad.exe"},
    }
    state = {"actions": actions, "action_order": list(actions),
             "cycles": [{"index": 0, "name": "사이클 1", "loop_mode": "once", "loop_count": 1,
                         "actions": [{"type": "action", "action_id": k} for k in actions]}],
             "conditions": [], "variables": {}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    back = script_format.parse_script(script_format.generate_script(state))
    by_name = {a.get("name"): a for a in back["actions"].values()}
    for original in actions.values():
        got = by_name[original["name"]]
        for key, value in original.items():
            if key != "name":
                assert got.get(key) == value, (original["name"], key, got.get(key))


def test_잘못된_대상과_빈_조건을_거절한다():
    for bad, expect in [('action close_window "x" target=nuke\n', "target"),
                        ('action close_window "x" target=match\n', "title")]:
        try:
            script_format.parse_script(bad)
        except script_format.ScriptParseError as exc:
            assert expect in str(exc), (bad, exc)
            continue
        raise AssertionError(f"거절해야 하는데 통과했다: {bad!r}")


def test_리허설이_무엇을_닫을지_말해준다():
    """예전에는 "액션 실행 (close_window)"라고만 떴다. 리허설의 존재 이유가
    '무슨 일이 일어날지 미리 보는 것'인데 그 말로는 아무것도 알 수 없다."""
    from macro_core import MacroEngine
    engine = MacroEngine()
    described = engine._describe_action_for_dry_run(
        {"type": "close_window", "target": "match", "title_pattern": "메모장"})
    assert "창 닫기" in described and "메모장" in described, described
    assert "close_window" not in described, described
    # 리허설에서는 닫지 않는다는 사실도 말해야 한다.
    assert "닫지 않습니다" in described, described


def test_창_닫기_편집_필드가_서버에_있다():
    """✏️로 열어도 대상을 못 바꾸면 액션을 지우고 새로 만드는 수밖에 없다."""
    import os
    import sys
    import tempfile
    os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    request = srv.ActionEditRequest(action_id="a1", target="foreground",
                                    title_pattern="", process_name="")
    assert request.target == "foreground"
    assert request.title_pattern == ""


# ── 보냈다고 닫힌 것이 아니다 ────────────────────────────────────────────────

def test_안_닫혔으면_닫았다고_말하지_않는다():
    """WM_CLOSE는 부탁이다. 저장 여부를 묻느라 창이 그대로일 수 있다.

    실측: 그림판에 닫기를 보내면 "작업을 저장하시겠습니까?"가 뜨고 창은 그대로 서 있는데,
    예전에는 그 순간 "창을 닫았습니다"라고 말했다. 로그만 보는 사람은 닫힌 줄 알고 다음
    단계를 짜고, 그 뒤가 전부 어긋난다.
    """
    notices = []
    _run({"type": "close_window", "target": "bound"}, bound=333, gone=False, notices=notices)
    said = " ".join(notices)
    assert "닫았습니다" not in said, f"안 닫혔는데 닫았다고 말했다: {said}"
    assert "아직 열려 있습니다" in said, said
    assert "저장" in said, "왜 그대로인지 추정할 실마리가 없다: " + said


def test_정말_닫혔으면_닫았다고_말한다():
    notices = []
    _run({"type": "close_window", "target": "bound"}, bound=333, gone=True, notices=notices)
    assert any("닫았습니다" in n for n in notices), notices


def test_안_닫히는_창_하나가_매크로를_오래_붙잡지_않는다():
    """저장 여부를 묻는 중이면 사람이 답할 때까지 안 닫힌다. 거기서 오래 기다려봐야
    매크로만 느려진다."""
    import time as _t
    started = _t.monotonic()
    _run({"type": "close_window", "target": "bound"}, bound=333, gone=False)
    걸린시간 = _t.monotonic() - started
    assert 걸린시간 < macro_core.CLOSE_WINDOW_CONFIRM_SECONDS + 1.5, f"{걸린시간:.1f}초나 붙잡았다"
