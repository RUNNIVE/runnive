# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 웹페이지 조작 (Chrome DevTools Protocol).

웹은 화면에서 눈으로 찾아 클릭하기가 가장 어려운 곳이다 - 버튼이 스크롤에 따라 움직이고,
광고가 자리를 밀고, 창 크기마다 배치가 달라진다. 브라우저에게 직접 물어보면 사라지는
문제들이다.

여기 시험이 지키는 선:
  - **사용자의 평소 브라우저를 몰래 열지 않는다.** 디버깅 포트가 열린 브라우저는 그 PC의
    아무 프로그램이나 붙어 로그인된 세션과 쿠키를 읽을 수 있다. 못 붙으면 대신 띄우는
    대신 "이렇게 띄우세요"를 알려준다.
  - **응답을 무한정 기다리지 않는다.** 브라우저가 멈추면 매크로도 함께 멈추고 F10까지 막힌다.
  - **못 찾은 것을 성공으로 넘기지 않는다.** 그러면 그 다음 단계가 전부 어긋난다.

진짜 브라우저는 띄우지 않는다 - CDP 연결을 통째로 가짜로 바꿔친다.
"""
import json

import macro_core
import script_format
from macro_core import MacroEngine


class _FakeConnection:
    """CDP 소켓 대신. 보낸 명령을 적고, 정해둔 답을 돌려준다."""

    def __init__(self, answers=None, stalls=False):
        self.sent = []
        self._answers = answers or {}
        self._stalls = stalls
        self.closed = False
        self._queue = []

    def send(self, raw):
        message = json.loads(raw)
        self.sent.append(message)
        if self._stalls:
            return
        method = message["method"]
        if method == "Runtime.evaluate":
            expression = message["params"]["expression"]
            value = self._answers.get("evaluate")
            if callable(value):
                value = value(expression)
            payload = {"id": message["id"],
                       "result": {"result": {"value": value}}}
            if self._answers.get("raise_on") and self._answers["raise_on"] in expression:
                payload = {"id": message["id"], "result": {"exceptionDetails": {
                    "exception": {"description": "ReferenceError: 없는 변수"}}}}
        else:
            payload = {"id": message["id"], "result": {}}
        # 요청하지 않은 이벤트가 먼저 오는 상황을 흉내낸다 - 실제 CDP는 늘 이렇다.
        self._queue.append(json.dumps({"method": "Page.loadEventFired", "params": {}}))
        self._queue.append(json.dumps(payload))

    def recv(self, timeout=None):
        if not self._queue:
            raise TimeoutError("no message")
        return self._queue.pop(0)

    def close(self):
        self.closed = True


def _engine(connection, **variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine._cdp_connection = lambda action, label: connection
    return engine


def _run(engine, **action):
    action.setdefault("type", "browser")
    action.setdefault("name", "브라우저")
    engine._browser_control(action)
    return engine.variables


def _expressions(connection):
    return [m["params"]["expression"] for m in connection.sent
            if m["method"] == "Runtime.evaluate"]


# ── 기본 동작 ────────────────────────────────────────────────────────────
def test_클릭은_선택자를_그대로_넘긴다():
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn)
    _run(engine, op="click", selector="#확인")
    assert '"#확인"' in _expressions(conn)[0]


def test_선택자에_따옴표가_있어도_깨지지_않는다():
    """직접 이어 붙이면 `it's` 하나에 자바스크립트 문법이 터진다."""
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn)
    _run(engine, op="click", selector="a[title=\"it's here\"]")
    expression = _expressions(conn)[0]
    assert json.dumps("a[title=\"it's here\"]") in expression, expression


def test_글자를_읽어_변수에_담는다():
    conn = _FakeConnection({"evaluate": {"found": True, "text": "합계 12,340원"}})
    engine = _engine(conn)
    _run(engine, op="read", selector=".price", var_name="가격글자")
    assert engine.variables["가격글자"] == "합계 12,340원"


def test_있는지_확인은_1과_0으로_담긴다():
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn)
    _run(engine, op="exists", selector="#있음", var_name="확인")
    assert engine.variables["확인"] == 1.0

    conn = _FakeConnection({"evaluate": {"found": False}})
    engine = _engine(conn)
    _run(engine, op="exists", selector="#없음", var_name="확인")
    assert engine.variables["확인"] == 0.0


def test_있는지_확인_결과는_조건에_바로_쓰인다():
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn)
    _run(engine, op="exists", selector="#있음", var_name="확인")
    assert engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "확인", "var_operator": "==",
         "var_value": 1}, None, (0, 0)) is True


def test_입력은_사람이_친_것처럼_알린다():
    """값만 바꿔 넣으면 React 같은 프레임워크는 값이 들어온 걸 모른다."""
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn, 검색어="노트북")
    _run(engine, op="fill", selector="#q", value="${검색어}")
    expression = _expressions(conn)[0]
    assert '"노트북"' in expression
    assert "dispatchEvent" in expression and "input" in expression and "change" in expression


def test_주소_이동은_Page_navigate를_쓴다():
    conn = _FakeConnection()
    engine = _engine(conn, 주소="https://example.com")
    _run(engine, op="goto", url="${주소}")
    assert conn.sent[0]["method"] == "Page.navigate"
    assert conn.sent[0]["params"]["url"] == "https://example.com"


def test_스크립트_결과가_숫자면_숫자로_담긴다():
    """조건에서 크기 비교를 걸려면 숫자여야 한다."""
    conn = _FakeConnection({"evaluate": 12})
    engine = _engine(conn)
    _run(engine, op="eval", script="document.querySelectorAll('.item').length",
         var_name="개수")
    assert engine.variables["개수"] == 12.0


def test_스크립트_결과가_객체면_읽을_수_있는_글자가_된다():
    conn = _FakeConnection({"evaluate": {"a": 1, "b": "가"}})
    engine = _engine(conn)
    _run(engine, op="eval", script="({a:1,b:'가'})", var_name="결과")
    assert json.loads(engine.variables["결과"]) == {"a": 1, "b": "가"}


def test_참거짓은_1과_0으로_담긴다():
    conn = _FakeConnection({"evaluate": True})
    engine = _engine(conn)
    _run(engine, op="eval", script="true", var_name="예", )
    assert engine.variables["예"] == 1.0


def test_나타날_때까지_기다리다_찾으면_끝난다():
    calls = {"n": 0}

    def _answer(_expression):
        calls["n"] += 1
        return {"found": calls["n"] > 2}

    conn = _FakeConnection({"evaluate": _answer})
    engine = _engine(conn)
    _run(engine, op="wait_for", selector="#늦게뜸", timeout=5)
    assert calls["n"] >= 3
    assert engine.last_failure is None


def test_기다려도_안_나타나면_실패로_남긴다():
    conn = _FakeConnection({"evaluate": {"found": False}})
    engine = _engine(conn)
    _run(engine, op="wait_for", selector="#영영없음", timeout=1)
    assert (engine.last_failure or {}).get("kind") == "browser_failed"


# ── 못 찾거나 못 붙었을 때 ──────────────────────────────────────────────
def test_못_찾으면_성공으로_넘기지_않는다():
    """그러면 그 다음 단계가 전부 어긋나는데 원인을 찾을 수 없다."""
    conn = _FakeConnection({"evaluate": {"found": False}})
    engine = _engine(conn)
    _run(engine, op="click", selector="#없는버튼")
    failure = engine.last_failure or {}
    assert failure.get("kind") == "browser_failed", failure
    assert "#없는버튼" in failure.get("detail", ""), failure


def test_실패하면_정지할_수도_있다():
    conn = _FakeConnection({"evaluate": {"found": False}})
    engine = _engine(conn)
    try:
        _run(engine, op="click", selector="#없음", on_error="stop")
        raise AssertionError("정지하지 않았다")
    except macro_core.MacroTriggerException:
        pass
    assert engine.is_running is False


def test_페이지에서_난_오류를_한_줄로_알려준다():
    conn = _FakeConnection({"evaluate": {"found": True}, "raise_on": "터질것"})
    engine = _engine(conn)
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    _run(engine, op="eval", script="터질것()", var_name="x")
    assert any("ReferenceError" in m for m in seen), seen


def test_연결이_끊기면_죽은_연결을_다시_쓰지_않는다():
    conn = _FakeConnection(stalls=True)   # 응답이 영영 안 온다
    engine = _engine(conn)
    engine._cdp_conn = (9222, "", conn)
    engine.BROWSER_CALL_TIMEOUT = 0.3
    _run(engine, op="click", selector="#아무거나")
    assert engine._cdp_conn is None, "죽은 연결을 그대로 들고 있다"
    assert (engine.last_failure or {}).get("kind") == "browser_failed"


def test_F10으로_세운_것을_실패로_기록하지_않는다():
    """정지는 연결을 바로 닫으므로 진행 중이던 요청이 "연결이 닫혔습니다"로 튄다.
    그걸 실패로 남기면 실패 요약이 "브라우저 작업에 실패했습니다"라고 말하고, 사용자는
    멀쩡한 선택자를 의심하게 된다 - 명령 실행·프로세스 대기가 지키는 것과 같은 선이다."""
    conn = _FakeConnection(stalls=True)
    engine = _engine(conn)
    engine.BROWSER_CALL_TIMEOUT = 0.3
    engine.is_running = False          # 사용자가 이미 세웠다
    _run(engine, op="click", selector="#아무거나")
    assert engine.last_failure is None, engine.last_failure


def test_응답을_무한정_기다리지_않는다():
    """브라우저가 멈추면 매크로도 함께 멈추고 F10까지 막힌다."""
    import time

    conn = _FakeConnection(stalls=True)
    engine = _engine(conn)
    engine.BROWSER_CALL_TIMEOUT = 0.5
    started = time.time()
    _run(engine, op="click", selector="#아무거나")
    assert time.time() - started < 5


def test_못_붙으면_대신_띄우지_않고_어떻게_띄우는지_알려준다():
    """디버깅 포트가 열린 브라우저는 그 PC의 아무 프로그램이나 붙어 로그인된 세션과
    쿠키를 읽을 수 있다. Ornel이 사용자 몰래 만들 상태가 아니다."""
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    # 아무도 안 쓰는 포트로 붙어 본다.
    engine._browser_control({"type": "browser", "name": "붙기", "op": "click",
                             "selector": "#x", "port": 59999})
    assert any("디버깅 모드로 먼저 켜" in m for m in seen), seen


def test_엔진에_붙지_않는_동작은_실행하지_않는다():
    conn = _FakeConnection()
    engine = _engine(conn)
    _run(engine, op="춤추기", selector="#x")
    assert conn.sent == []


def test_정지하면_연결을_닫는다():
    conn = _FakeConnection()
    engine = _engine(conn)
    engine._cdp_conn = (9222, "", conn)
    engine._close_browser_connection()
    assert conn.closed is True
    assert engine._cdp_conn is None


def test_리허설에서는_실행하지_않는다():
    """브라우저는 글을 올리거나 결제를 누를 수도 있다."""
    engine = MacroEngine()
    label = engine._describe_action_for_dry_run(
        {"type": "browser", "op": "click", "selector": "#결제", "name": "결제"})
    assert "리허설에서는 실행하지 않습니다" in label, label


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
SRC = '''
cycle "웹작업":
    browser "열기" op=goto url="https://example.com"
    browser "대기" op=wait_for selector="#result" timeout=15s
    browser "읽기" op=read selector=".price" into="가격글자"
    browser "추가" op=fill selector="#q" value="${검색어}"
    browser "누르기" op=click selector="button[type=submit]" on_error=stop
    browser "세기" op=eval script="document.querySelectorAll('.item').length" into="개수" port=9333 tab="example.com"

sequence:
    run cycle "웹작업"
'''


def _snapshot(data):
    return sorted(
        (a.get("name"), a.get("op"), a.get("selector"), a.get("url"), a.get("value"),
         a.get("script"), a.get("var_name"), a.get("port"), a.get("url_filter"),
         a.get("timeout"), a.get("on_error"))
        for a in data["actions"].values() if a.get("type") == "browser")


def test_스크립트로_읽힌다():
    data = script_format.parse_script(SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["열기"]["url"] == "https://example.com"
    assert acts["대기"]["timeout"] == 15.0
    assert acts["읽기"]["var_name"] == "가격글자"
    assert acts["추가"]["value"] == "${검색어}"
    assert acts["누르기"]["selector"] == "button[type=submit]"
    assert acts["누르기"]["on_error"] == "stop"
    assert acts["세기"]["port"] == 9333
    assert acts["세기"]["url_filter"] == "example.com"


def test_왕복해도_그대로다():
    first = script_format.parse_script(SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert "raw_action" not in text, "읽을 수 있는 문장 대신 base64로 나갔다"


def test_관리형_브라우저_역할_대상은_스크립트_왕복에도_남는다():
    src = ('cycle "웹작업":\n'
           '    browser "검색 누르기" op=click backend=managed by=role '
           'role=button target="검색"\n\n'
           'sequence:\n    run cycle "웹작업"\n')
    first = script_format.parse_script(src, assets_dir=None)
    action = next(a for a in first["actions"].values() if a.get("type") == "browser")
    assert action["backend"] == "managed", action
    assert action["target_kind"] == "role", action
    assert action["target_role"] == "button", action
    assert action["target_value"] == "검색", action
    second = script_format.parse_script(
        script_format.generate_script(first, assets_dir=None), assets_dir=None)
    other = next(a for a in second["actions"].values() if a.get("type") == "browser")
    assert {k: other.get(k) for k in ("backend", "target_kind", "target_role", "target_value")} == {
        "backend": "managed", "target_kind": "role", "target_role": "button",
        "target_value": "검색"}


def test_기존_CDP_브라우저는_관리형으로_자동_전환되지_않는다():
    first = script_format.parse_script(SRC, assets_dir=None)
    assert all(a.get("backend") != "managed" for a in first["actions"].values())
    text = script_format.generate_script(first, assets_dir=None)
    assert "backend=managed" not in text


def test_관리형_브라우저는_역할_이름이_비면_만들지_않는다():
    src = ('cycle "웹작업":\n'
           '    browser "검색 누르기" op=click backend=managed by=role target="검색"\n\n'
           'sequence:\n    run cycle "웹작업"\n')
    try:
        script_format.parse_script(src, assets_dir=None)
    except script_format.ScriptParseError as exc:
        assert "role" in str(exc), exc
    else:
        raise AssertionError("역할 없는 대상이 저장되었습니다")


def test_관리형_액션은_CDP에_붙지_않고_읽은_값을_변수에_담는다():
    engine = MacroEngine()
    engine.is_running = True
    engine.update_status = lambda _message: None
    engine._cdp_connection = lambda *_args: (_ for _ in ()).throw(
        AssertionError("관리형 액션이 CDP를 사용했습니다"))

    class Runner:
        def run(self, **kwargs):
            assert kwargs["target_kind"] == "role"
            assert kwargs["target_role"] == "heading"
            assert kwargs["target_value"] == "합계"
            return True, "12,340원"

    engine._get_managed_browser_runner = lambda: Runner()
    _run(engine, backend="managed", op="read", target_kind="role",
         target_role="heading", target_value="합계", var_name="가격")
    assert engine.variables["가격"] == "12,340원"


def test_관리형_액션_실패는_기존_정지_정책을_따른다():
    engine = MacroEngine()
    engine.is_running = True
    engine.update_status = lambda _message: None

    class Runner:
        def run(self, **_kwargs):
            raise LookupError("대상이 둘입니다")

    engine._get_managed_browser_runner = lambda: Runner()
    try:
        _run(engine, backend="managed", op="click", target_kind="role",
             target_role="button", target_value="확인", on_error="stop")
    except macro_core.MacroTriggerException:
        pass
    else:
        raise AssertionError("모호한 클릭 후 매크로가 계속되었습니다")
    assert (engine.last_failure or {}).get("kind") == "browser_failed"


def test_관리형_액션_단독_테스트가_끝나면_세션을_닫는다():
    engine = MacroEngine()
    engine.update_status = lambda _message: None
    engine.actions["managed"] = {
        "type": "browser", "name": "확인", "op": "click", "backend": "managed",
        "target_kind": "role", "target_role": "button", "target_value": "확인"}

    class Runner:
        closed = False

        def run(self, **_kwargs):
            return True, None

        def close(self):
            self.closed = True

    runner = Runner()
    engine._managed_browser_runner = runner
    assert engine.test_run_action("managed")["status"] == "ok"
    assert runner.closed, "단독 테스트 스레드가 끝났는데 브라우저가 남아 있습니다"


def test_기본_포트는_줄에_안_적힌다():
    """기본값과 같은 옵션은 내보낼 때 생략한다 - 줄이 짧아야 읽힌다."""
    data = script_format.parse_script(
        'cycle "c":\n    browser "a" op=click selector="#x" port=9222\n'
        '\nsequence:\n    run cycle "c"\n', assets_dir=None)
    text = script_format.generate_script(data, assets_dir=None)
    assert "port=" not in text, text


def test_동작에_없는_칸은_내보내지_않는다():
    data = script_format.parse_script(
        'cycle "c":\n    browser "a" op=click selector="#x"\n'
        '\nsequence:\n    run cycle "c"\n', assets_dir=None)
    for action in data["actions"].values():
        action["script"] = "사용되지 않는 값"
        action["url"] = "사용되지 않는 값"
    text = script_format.generate_script(data, assets_dir=None)
    assert "script=" not in text and "url=" not in text, text


def test_잘못_쓰면_무엇이_틀렸는지_알려준다():
    bad = [
        ('browser "a" selector="#x"', "op"),
        ('browser "a" op=춤추기 selector="#x"', "op"),
        ('browser "a" op=click', "selector"),
        ('browser "a" op=goto', "url"),
        ('browser "a" op=eval into="v"', "script"),
        ('browser "a" op=read selector="#x"', "into"),
        ('browser "a" op=click selector="#x" port=99999', "port"),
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
    assert not any("가격글자" in w and "아무도" in w for w in warnings), warnings


# ── 배포본(.exe)에도 들어가는가 ─────────────────────────────────────────
def test_웹소켓_동기_클라이언트가_패키징_목록에_있다():
    """🌐 브라우저는 websockets.sync.client를 **함수 안에서** 늦게 import한다.

    uvicorn이 이미 websockets를 쓰고 있어서 얹혀 갈 것 같지만 **그렇지 않다** -
    uvicorn은 asyncio/legacy 갈래만 끌어오고 sync는 건드리지 않는다(아래에서 확인한다).
    Ornel.spec에 적어두지 않으면 개발 중에는 멀쩡하고 **배포본에서만 브라우저 액션이
    죽는다.** spec 맨 위 주석이 winrt로 같은 일을 겪고 적어둔 것이다."""
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1]
    spec = (root / "Ornel.spec").read_text(encoding="utf-8")
    assert "'websockets.sync.client'" in spec, (
        "Ornel.spec의 hiddenimports에 websockets.sync.client가 없습니다 - "
        "배포본에서 브라우저 액션만 알림 없이 죽습니다")


def test_uvicorn은_동기_클라이언트를_끌어오지_않는다():
    """위 시험이 필요한 이유를 코드로 고정한다. 언젠가 uvicorn이 sync 갈래를 쓰게
    되면 이 시험이 먼저 깨지고, 그때 위 항목을 지울지 판단할 수 있다."""
    import subprocess
    import sys

    probe = (
        "import sys; import uvicorn.protocols.websockets.websockets_impl;"
        "print(any(m.startswith('websockets.sync') for m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", probe],
                         capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert out.stdout.strip() == "False", (
        f"uvicorn이 이제 websockets.sync를 끌어옵니다: {out.stdout!r}")


def test_전체_실행_제한시간이_대기_도중에도_듣는다():
    """"나타날 때까지 기다리기"는 최대 몇 분씩 붙잡을 수 있다. 화면 인식 클릭의 "지정 시간
    동안 반복"이 이미 지키는 선이고 여기도 같아야 한다."""
    import time

    conn = _FakeConnection({"evaluate": {"found": False}})
    engine = _engine(conn)
    engine.global_loop_mode = "duration"
    engine.global_loop_duration = 1.0
    engine._global_start_mono = time.monotonic() - 100
    engine._pause_total = 0.0

    started = time.time()
    try:
        _run(engine, op="wait_for", selector="#영영없음", timeout=60)
        raise AssertionError("전체 제한시간이 지났는데 계속 대기했다")
    except macro_core.MacroTriggerException:
        pass
    assert time.time() - started < 15


def test_정지_예외를_브라우저_실패로_삼키지_않는다():
    """`except Exception`이 흐름 제어까지 잡으면 **매크로가 멈추지 않고 계속 가고**,
    "브라우저 작업에 실패했습니다"라는 틀린 진단까지 남는다."""
    import time

    conn = _FakeConnection({"evaluate": {"found": False}})
    engine = _engine(conn)
    engine.global_loop_mode = "duration"
    engine.global_loop_duration = 1.0
    engine._global_start_mono = time.monotonic() - 100
    engine._pause_total = 0.0
    try:
        _run(engine, op="wait_for", selector="#없음", timeout=60)
    except macro_core.MacroTriggerException:
        pass
    assert engine.last_failure is None, engine.last_failure


# ── 관리형: 빗나간 단계가 보던 페이지를 날리지 않는가 ──────────────────────
class _관리형창:
    """창 하나를 흉내낸다. 닫히면 보던 페이지도 사라진다 - 진짜 Edge와 같다."""

    def __init__(self, 실패):
        self.실패 = 실패
        self.url = "about:blank"
        self.닫힘 = 0

    def run(self, *, op, url="", **_kwargs):
        if op == "goto":
            self.url = url
            return True, None
        if op == "wait_for":
            raise self.실패
        return True, None

    def close(self):
        self.닫힘 += 1


def _관리형_엔진(창):
    engine = MacroEngine()
    engine.is_running = True
    engine.update_status = lambda _message: None
    engine._managed_browser_runner = 창
    engine._get_managed_browser_runner = lambda: engine._managed_browser_runner or _관리형창(None)
    return engine


def test_관리형_단계가_빗나가도_보던_페이지를_닫지_않는다():
    """"팝업 있으면 닫기(실패해도 계속)"가 빗나갈 때마다 창을 닫으면, 다음 단계는
    빈 새 창(about:blank)에서 시작해 줄줄이 실패한다. 실측: 브라우저를 두 번 열고,
    '검색 누르기'가 about:blank에서 대상을 못 찾음."""
    class TimeoutError(Exception):  # Playwright의 TimeoutError와 이름이 같은 가짜
        pass

    for 실패 in (TimeoutError("Timeout 3000ms exceeded"),
                 LookupError("'팝업 닫기'에 맞는 대상이 없습니다.")):
        창 = _관리형창(실패)
        engine = _관리형_엔진(창)
        _run(engine, backend="managed", op="goto", url="https://shop.test/")
        _run(engine, backend="managed", op="wait_for", target_kind="text",
             target_value="팝업 닫기", timeout=3, on_error="continue")
        assert 창.닫힘 == 0, "%s 한 번에 관리형 브라우저 창을 닫았습니다" % type(실패).__name__
        assert engine._managed_browser_runner is 창
        assert engine._get_managed_browser_runner().url == "https://shop.test/"
        assert (engine.last_failure or {}).get("kind") == "browser_failed", "실패 기록은 그대로 남아야 합니다"


def test_관리형_브라우저가_죽었으면_버리고_다음에_새로_연다():
    """사용자가 Edge 창을 닫아 버린 경우 - 죽은 창을 계속 붙잡으면 남은 단계가 전부 실패한다."""
    class TargetClosedError(Exception):
        pass

    창 = _관리형창(TargetClosedError("Target page, context or browser has been closed"))
    engine = _관리형_엔진(창)
    _run(engine, backend="managed", op="wait_for", target_kind="text",
         target_value="팝업 닫기", on_error="continue")
    assert 창.닫힘 == 1 and engine._managed_browser_runner is None
