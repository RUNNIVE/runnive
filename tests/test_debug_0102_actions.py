# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2027-01-02 디버깅 - 액션 편집 창에서 정한 것이 저장되고, 정한 대로 실행되는가. 실제 입력은 내보내지 않는다."""
import base64
import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import macro_core
import script_format
import window_utils
from macro_core import MacroTriggerException
from tests.test_debug_1231_screen import App, browser  # noqa: F401 - 화면과 서버를 잇는 시험대
from tests.test_input_translation import _Recorder, _engine, _run
from tests.test_undo_per_tab_http import _post, _server

ROOT = Path(__file__).resolve().parents[1]


# ── 스크롤 ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize("kind, sign", [("scroll_up", 1), ("scroll_down", -1)])
def test_스크롤_강도는_휠_칸_수다(monkeypatch, kind, sign, fixed):
    action = {"type": kind, "coords": [(5, 5)], "scroll_amount": 3, "use_fixed_position": fixed}
    monkeypatch.setattr(_Recorder, "position", lambda self: (5, 5), raising=False)
    mouse, *_ = _run(action)
    assert mouse.only("scroll")[0][0][0] == sign * 3 * 120      # Windows의 휠 한 칸 = 120


# ── 화면 인식 클릭 ─────────────────────────────────────────────────────────────

def _find(engine, action, image, monkeypatch):
    clicks = []
    monkeypatch.setattr(engine, "_grab_screen", lambda: (image, 0, 0))
    monkeypatch.setattr(engine, "_guard_bound_input", lambda *a, **k: None)
    monkeypatch.setattr(engine, "_send_input", lambda fn, *a, **k: clicks.append((k["x"], k["y"]) if "x" in k else a[1:3]))
    monkeypatch.setattr(engine, "_sleep_with_check", lambda *a, **k: None)
    engine._find_click_do_clicks(dict({"type": "find_click", "name": "찾기", "click_mode": "all"}, **action), None)
    return clicks


def _b64(image):
    out = io.BytesIO()
    image.save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def test_가로로_긴_입력란을_한_번씩만_누른다(monkeypatch):
    screen = Image.new("RGB", (900, 400), "white")
    draw = ImageDraw.Draw(screen)
    for i in range(3):
        top = 60 + i * 80
        draw.rectangle((300, top, 620, top + 30), outline=(120, 120, 120))
        for x in (306, 312, 318, 326):
            draw.line((x, top + 8, x + 3, top + 22), fill=(150, 150, 150))
    clicks = _find(_engine(), {"target_type": "image", "threshold": 0.8, "images": [_b64(screen.crop((296, 56, 625, 95)))]},
                   screen, monkeypatch)
    assert len(clicks) == 3 and len({y for _x, y in clicks}) == 3, clicks


@pytest.mark.parametrize("step, margin", [(18, 2), (24, 9)])
def test_나란히_붙은_체크박스는_따로_누른다(monkeypatch, step, margin):
    """margin이 크면 찾을 이미지가 옆 칸과 겹친다 - 그래도 서로 다른 칸이다."""
    screen = Image.new("RGB", (400, 120), "white")
    draw = ImageDraw.Draw(screen)
    for i in range(6):
        draw.rectangle((50 + i * step, 50, 63 + i * step, 63), outline="black")
    picture = screen.crop((50 + 2 * step - margin, 48, 64 + 2 * step + margin, 66))
    clicks = _find(_engine(), {"target_type": "image", "threshold": 0.95, "images": [_b64(picture)]}, screen, monkeypatch)
    assert len(clicks) >= 4, clicks
    assert len({x for x, _y in clicks}) == len(clicks)


def test_긴_이미지를_함께_찾아도_다른_이미지의_단추가_빠지지_않는다(monkeypatch):
    screen = Image.new("RGB", (1000, 300), "white")
    draw = ImageDraw.Draw(screen)
    for i in range(3):
        draw.rectangle((200 + i * 150, 40, 240 + i * 150, 64), outline="black")
        draw.text((208 + i * 150, 46), "DEL", fill="black")
    draw.rectangle((386, 50, 388, 52), fill="black")                         # 가운데 단추만 조금 다르다
    draw.rectangle((100, 200, 800, 230), outline="gray")
    draw.text((110, 208), "search here please", fill="gray")
    button, field = _b64(screen.crop((198, 38, 243, 67))), _b64(screen.crop((96, 196, 805, 235)))
    for images in ([button, field], [field, button]):
        clicks = _find(_engine(), {"target_type": "image", "threshold": 0.8, "images": images}, screen, monkeypatch)
        assert sorted(clicks) == [(220, 52), (370, 52), (450, 215), (520, 52)], clicks


BOUND, OTHER, OWN = 22, 11, 33
RECT = (700, 300, 1200, 650)


@pytest.fixture
def bound(monkeypatch):
    """화면 왼쪽은 다른 창(11), RECT는 연결된 창(22). top은 그 위에 덮인 창."""
    top = {}
    monkeypatch.setattr(window_utils, "window_from_point", lambda x, y: top.get((x, y)) or (
        BOUND if RECT[0] <= x < RECT[2] and RECT[1] <= y < RECT[3] else OTHER))
    monkeypatch.setattr(window_utils, "same_program_window", lambda seen, target: seen == target)
    monkeypatch.setattr(window_utils, "_window_pid", lambda hwnd: macro_core.os.getpid() if hwnd == OWN else 1)
    return _engine(_current_bound_hwnd=BOUND, _current_bound_window_rect=RECT), top


A, B, C = (120, 110, 1.0), (920, 510, 1.0), (1000, 400, 0.95)


@pytest.mark.parametrize("mode, clicked", [("best", [B[:2]]), ("all", [B[:2], C[:2]])])
def test_연결된_창_안의_대상만_누른다(bound, monkeypatch, mode, clicked):
    engine, _top = bound
    guarded = []
    monkeypatch.setattr(engine, "_guard_bound_input", guarded.append)
    monkeypatch.setattr(engine, "_send_input", lambda *a, **k: None)
    assert engine._find_click_do_clicks({"click_mode": mode}, None, matches=[A, B, C])
    assert guarded == clicked


def test_연결된_창에_없으면_전과_같이_누르기_직전에_멈춘다(bound):
    engine, _top = bound
    assert engine._matches_in_bound_window([A], None) == [A]
    assert _engine()._matches_in_bound_window([A, B], None) == [A, B]      # 창에 연결하지 않은 사이클


def test_비켜_줄_RUNNIVE_창이_덮은_대상은_남기고_다른_창이_덮은_대상은_뺀다(bound):
    engine, top = bound
    top[B[:2]], top[C[:2]] = OWN, OTHER
    assert engine._matches_in_bound_window([A, B, C], None) == [B]
    assert engine._matches_in_bound_window([A, B, C], (BOUND, 700, 300)) == [B, C]     # 배경 입력은 가려져 있어도 된다


# ── 창 표시 대기 · 창 크기·위치 조절 ──────────────────────────────────────────

def _window(monkeypatch, action, **fakes):
    said = []
    engine = _engine(update_status=lambda text, *a, **k: said.append(text))
    for name, fake in fakes.items():
        monkeypatch.setattr(window_utils, name, fake)
    engine._window_control(dict({"type": "window_ctl", "target": "match", "title_pattern": "설정", "name": "창"}, **action))
    return engine, said


@pytest.mark.parametrize("cloaked, here, hidden", [(0, True, False), (2, True, True), (2, False, False), (2, None, False)])
def test_숨겨_둔_창만_없는_것으로_본다(monkeypatch, cloaked, here, hidden):
    """다른 가상 데스크톱의 창(here=False)과 확인하지 못한 창(None)은 전과 같이 있는 것으로 본다."""
    class Dwm:
        @staticmethod
        def DwmGetWindowAttribute(hwnd, kind, out, size):
            out._obj.value = cloaked
            return 0
    monkeypatch.setattr(window_utils.ctypes.windll, "dwmapi", Dwm, raising=False)
    monkeypatch.setattr(window_utils, "_on_current_desktop", lambda hwnd: here)
    monkeypatch.setattr(window_utils, "find_windows", lambda *a, **k: [{"hwnd": 7, "title": "설정"}])
    assert bool(window_utils.find_shown_windows("설정")) is not hidden


def test_숨겨_둔_창은_창_표시_대기가_기다린다(monkeypatch):
    shown = iter([True, True, False])
    waits = []
    monkeypatch.setattr(macro_core.MacroEngine, "_interruptible_poll_sleep", lambda *a, **k: waits.append(1))
    _engine_, said = _window(monkeypatch, {"op": "wait", "timeout": 5},
                             find_windows=lambda *a, **k: [{"hwnd": 7, "title": "설정"}],
                             hidden_by_windows=lambda hwnd: next(shown))
    assert len(waits) == 2 and "표시됐습니다" in said[-1], said


class _FakeWindow:
    """최소화·최대화·자리만 흉내 내는 창. Windows처럼 최소화된 동안에는 옮겨도 자리가 안 바뀐다."""

    def __init__(self, minimized=False, zoomed=False):
        self.minimized, self.zoomed, self.place = minimized, zoomed, None
        self.fakes = dict(
            find_windows=lambda *a, **k: [{"hwnd": 7, "title": "설정"}],
            is_minimized=lambda hwnd: self.minimized, is_maximized=lambda hwnd: self.zoomed and not self.minimized,
            restore_window=self.restore, align_window=self.align)

    def restore(self, hwnd):
        if self.minimized:
            self.minimized = False
        else:
            self.zoomed = False
        return True

    def align(self, hwnd, *place):
        if not self.minimized:
            self.place = place
        return True


def test_최소화된_창도_정한_자리로_옮긴다(monkeypatch):
    window = _FakeWindow(minimized=True)
    _engine_, said = _window(monkeypatch, {"op": "move", "x": 1, "y": 2, "width": 300, "height": 200}, **window.fakes)
    assert window.place == (1, 2, 300, 200) and not window.minimized and "변경함" in said[-1]


@pytest.mark.parametrize("stuck", [{"restore_window": lambda hwnd: False}])
def test_최소화가_풀리지_않으면_옮겼다고_하지_않는다(monkeypatch, stuck):
    _engine_, said = _window(monkeypatch, {"op": "move"}, **{**_FakeWindow(minimized=True).fakes, **stuck})
    assert "이동하지 못했습니다" in said[-1]


def test_최대화했다가_최소화한_창의_복원은_성공이다(monkeypatch):
    _engine_, said = _window(monkeypatch, {"op": "restore"}, **_FakeWindow(minimized=True, zoomed=True).fakes)
    assert said == ['🪟 "설정" 복원'] or said[-1].endswith("복원")
    stays = dict(_FakeWindow(zoomed=True).fakes, restore_window=lambda hwnd: True)      # 최대화가 안 풀린 것은 여전히 실패
    assert "만들지 못했습니다" in _window(monkeypatch, {"op": "restore"}, **stays)[1][-1]


# ── 사용자 지정 순서(order=) ──────────────────────────────────────────────────

@pytest.fixture
def server():
    server = _server()
    engine = server.engine
    engine.actions = {k: {"id": k, "name": k, "type": "single", "coords": [[1, 1]]} for k in "abcd"}
    engine.action_order = list("abcd")
    engine.conditions = [{"name": "조건", "cond_type": "text", "texts": ["가"]}]
    _steps(server, "abc", "1-3")
    return server


def _steps(server, ids, order):
    server.engine.cycles = [{"name": "순서", "loop_mode": "once", "action_order_str": order, "actions": [
        {"type": "trigger", "cond_index": 0} if k == "t" else {"type": "trigger_end"} if k == "/"
        else {"action_id": k, "interval": 0} for k in ids]}]


def _ran(server):
    """실제 엔진의 순서 그대로, 액션만 받아 적는다."""
    data = json.loads(json.dumps(server.engine.macro_data_dict()))
    engine = _engine()
    engine._restore_macro_data(data)
    engine.is_running, out = True, []
    engine._run_action_with_retry = lambda action: out.append(action["action_id"] if "action_id" in action else action["id"])
    engine._execute_trigger_block = lambda step: out.append("t")
    engine._execute_cycle_logic(0)
    return "".join(out)


def _cut(server, **change):
    steps = json.loads(json.dumps(server.engine.cycles[0]["actions"]))
    for index, value in change.items():
        steps[int(index[1:])] = value
    return [s for s in steps if s]


WRONG = {
    "제외": ("/api/cycle/action/remove", lambda s: {"cycle_index": 0, "action_index_in_cycle": 0}),
    "끄기": ("/api/cycle/step/set_enabled", lambda s: {"cycle_index": 0, "step_index": 0, "enabled": False}),
    "이동": ("/api/cycle/action/move", lambda s: {"cycle_index": 0, "from_index": 0, "to_index": 1}),
    "목록 바꾸기": ("/api/cycle/steps/replace", lambda s: {"cycle_index": 0, "steps": _cut(s, _0=None)}),
    "목록 사이에 추가": ("/api/cycle/steps/replace", lambda s: {
        "cycle_index": 0, "steps": [{"action_id": "d"}, *s.engine.cycles[0]["actions"]]}),
    "액션 삭제": ("/api/action/delete", lambda s: {"action_id": "a"}),
    "앞에 트리거 추가": ("/api/cycle/trigger/add", lambda s: {"cycle_index": 0, "condition_index": 0, "target_step_index": 0}),
}


@pytest.mark.parametrize("name", WRONG)
def test_번호가_밀려_다른_액션이_도는_변경은_거절한다(server, name):
    path, body = WRONG[name]
    before, count = json.dumps(server.engine.cycles), server.undo_history.summary()
    answer = _post(server, path, body(server), "cycle")
    assert answer["status"] == "error" and answer["reason"] == "custom_order" and "'순서' 사이클" in answer["message"]
    assert json.dumps(server.engine.cycles) == before and server.undo_history.summary() == count and "a" in server.engine.actions
    assert _ran(server) == "ac"


@pytest.mark.parametrize("path, body", [
    ("/api/condition/delete", {"index": 0}), ("/api/engine/clear_scope", {"scope": "condition"}),
    ("/api/cycle/trigger/edit", {"cycle_index": 0, "step_index": 0, "target_step_index": 3, "timeout": 1, "timeout_unit": "s",
                                 "after_trigger": "resume", "not_detected_action": "skip"})])
def test_트리거가_빠지거나_옮겨져_번호가_밀려도_거절한다(server, path, body):
    _steps(server, "t/ab", "1-3")
    answer = _post(server, path, body, "cycle")
    assert answer.get("reason") == "custom_order", answer
    assert _ran(server) == "tb" and server.engine.conditions


@pytest.mark.parametrize("path, body, ran", [
    ("/api/cycle/action/add", {"cycle_index": 0, "action_id": "d"}, "ac"),                         # 맨 끝에 추가
    ("/api/cycle/step/set_enabled", {"cycle_index": 0, "step_index": 2, "enabled": False}, "a"),     # 순서의 마지막 줄 끄기
    ("/api/cycle/action/remove", {"cycle_index": 0, "action_index_in_cycle": 2}, "a"),
    ("/api/action/duplicate", {"action_id": "a"}, "ac"),
    ("/api/cycle/steps/replace", {"cycle_index": 0, "steps": [
        {"action_id": "a", "interval": 9}, {"action_id": "b"}, {"action_id": "c"}]}, "ac"),          # 줄 설정만 바꾸기
])
def test_남은_액션이_그대로_도는_변경은_막지_않는다(server, path, body, ran):
    answer = _post(server, path, body, "cycle")
    assert answer["status"] != "error", answer
    assert _ran(server) == ran


def test_순서의_마지막_줄은_껐다가_다시_켤_수_있다(server):
    for enabled, ran in ((False, "a"), (True, "ac")):
        body = {"cycle_index": 0, "step_index": 2, "enabled": enabled}
        assert _post(server, "/api/cycle/step/set_enabled", body, "cycle")["status"] == "ok"
        assert _ran(server) == ran


def test_순서를_정하지_않은_사이클은_막지_않고_실행_취소도_그대로다(server):
    server.engine.cycles[0]["action_order_str"] = ""
    path, body = WRONG["제외"]
    assert _post(server, path, body(server), "cycle")["status"] == "removed"
    server.engine.cycles[0]["action_order_str"] = "1-2"         # 순서가 생긴 뒤의 실행 취소도 거절하지 않는다
    assert _post(server, "/api/engine/undo", {"scope": "cycle", "force": True}, "cycle")["status"] == "undone"
    assert [s["action_id"] for s in server.engine.cycles[0]["actions"]] == list("abc")


# ── 비우면 지워지는 칸 · 공백 찾기 ─────────────────────────────────────────────

@pytest.mark.parametrize("action, kept", [
    ({"type": "screenshot", "path": "a.png", "area": "full", "var_name": "경로"}, False),
    ({"type": "process_ctl", "op": "wait_exit", "process_name": "a.exe", "var_name": "끝"}, False),
    ({"type": "process_ctl", "op": "running", "process_name": "a.exe", "var_name": "도는중"}, True),        # 꼭 있어야 하는 칸
    ({"type": "text_edit", "op": "trim", "source_text": "a", "var_name": "결과"}, True)])
def test_비워도_되는_결과_변수는_비우면_지운다(server, action, kept):
    server.engine.actions["a"] = dict(action, id="a", name="a")
    assert _post(server, "/api/action/edit", {"action_id": "a", "var_name": ""}, "action")["status"] == "updated"
    assert ("var_name" in server.engine.actions["a"]) is kept


@pytest.mark.parametrize("op, answer", [("replace", "123"), ("count", 2.0)])
def test_공백도_찾을_수_있는_텍스트다(server, op, answer):
    body = {"cycle_index": 0, "var_name": "v", "op": op, "source_text": "1 2 3", "find": " ", "replace_with": ""}
    made = _post(server, "/api/action/create_text_edit", body, "home")
    assert made["status"] == "created", made
    assert _post(server, "/api/action/edit", {"action_id": made["action_id"], "find": " "}, "action")["status"] == "updated"
    engine = _engine()
    engine._text_edit(server.engine.actions[made["action_id"]])
    assert engine.variables["v"] == answer
    assert _post(server, "/api/action/edit", {"action_id": made["action_id"], "find": ""}, "action")["status"] == "error"
    text = script_format.generate_script(server._engine_state_for_script(), assets_dir=".")
    assert next(a for a in script_format.parse_script(text, assets_dir=".")["actions"].values() if a["type"] == "text_edit")["find"] == " "


# ── AI가 읽는 안내서 ───────────────────────────────────────────────────────────

def test_안내서의_검색_범위와_스크롤_형식이_실제와_같다():
    guide = (ROOT / "SCRIPT_FORMAT.md").read_text(encoding="utf-8")
    assert "regions [(x,y,w,h)" not in guide and "regions [(x1,y1,x2,y2) ...]" in guide
    row = next(line for line in guide.splitlines() if line.startswith("| `scroll up"))
    assert "[free]" in row and "fixed" not in row


# ── 화면 ──────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def shared(browser):  # noqa: F811
    app = App(browser)
    app.page.evaluate("""() => {
        window.told = [];
        api.notify = async text => { told.push(text); };
        api.hide = () => document.querySelectorAll('.modal-overlay').forEach(m => { m.style.display = 'none'; });
        api.edit = async (id, open, save, change) => { await api.getAppState(); api[open](id); change && change(); await api[save](); api.hide(); };
    }""")
    yield app
    app.close()


@pytest.fixture
def app(shared):
    engine = shared.server.engine
    engine.actions = {k: {"id": k, "name": k, "type": "single", "coords": [[1, 1]]} for k in "abc"}
    engine.action_order = list("abc")
    engine.conditions, engine.global_sequence = [], [{"type": "cycle", "cycle_index": 0, "loop_mode": "once"}]
    engine.cycles = [{"name": "사이클 1", "loop_mode": "once", "actions": [{"action_id": k} for k in "abc"]}]
    shared.page.evaluate("() => { told.length = 0; api.hide(); }")
    shared.tab("cycle")
    shared.page.evaluate("async () => { await api.getAppState(); api.selectVisibleSteps(false); }")
    return shared


def _add(app, **action):
    app.server.engine.actions["x"] = dict(action, id="x", name="x")
    return app.server.engine.actions["x"]


PICKED = "[...document.querySelectorAll('#cycle-action-list .step-check')].map((box, i) => box.checked ? i : -1).filter(i => i >= 0)"


def test_줄이_바뀌면_선택을_비워_다른_액션을_끄지_않는다(app):
    app.page.evaluate("api.toggleStepSelect(1)")
    assert app.page.evaluate(PICKED) == [1]
    app.sync()
    assert app.page.evaluate(PICKED) == [1]                # 바뀐 것이 없으면 그대로
    app.page.evaluate("async () => { await api.bulkCycleSteps('off'); }")
    assert app.page.evaluate(PICKED) == [1]                # 켜고 끈 것도 같은 줄이다
    app.page.evaluate("async () => { api.removeCycleAction(0, 0); await new Promise(r => setTimeout(r, 300)); await api.getAppState(); }")
    assert app.page.evaluate(PICKED) == []
    app.page.evaluate("async () => { await api.bulkCycleSteps('off'); }")
    assert [s.get("enabled", True) for s in app.server.engine.cycles[0]["actions"]] == [False, True]


@pytest.mark.parametrize("rows", [
    [{"action_id": "a", "interval": 1}, {"action_id": "a", "interval": 9}],
    [{"type": "variable_edit", "var_edit_name": n, "var_edit_operator": "=", "var_edit_value": 1} for n in "가나"]])
def test_내용만_다른_두_줄의_순서가_바뀌어도_선택을_비운다(app, rows):
    app.server.engine.cycles[0]["actions"] = rows
    app.sync()
    app.page.evaluate("api.toggleStepSelect(1)")
    assert app.page.evaluate(PICKED) == [1]
    app.page.evaluate("async () => { await api.post('cycle/action/move', {cycle_index: 0, from_index: 0, to_index: 1}); await api.getAppState(); }")
    assert app.page.evaluate(PICKED) == []


def test_사용자_지정_순서인_사이클은_블록_모드에서_잠긴다(app):
    """블록으로 고치면 그 사이클만 거절돼, 옮긴 액션이 두 사이클에 남고 이어서 고친 값은 말없이 저장되지 않았다."""
    cycles = app.server.engine.cycles
    cycles.append({"name": "사이클 2", "loop_mode": "once", "actions": [{"action_id": "b"}]})
    blocks = """kind => OrnelBlocks.getWorkspace().getBlocksByType(kind).map(b => [b.getFieldValue('LABEL') || b.getFieldValue('NAME'), b.getFieldValue('WHY')])"""
    try:
        app.sync()
        app.mode("block")
        assert app.page.evaluate(blocks, "automouse_locked") == []
        app.mode("advanced")
        cycles[0]["action_order_str"] = "1-3"           # 스크립트 모드에서 순서를 정하고 돌아왔다
        app.sync()
        app.mode("block")
        (label, why), = app.page.evaluate(blocks, "automouse_locked")
        assert "사이클 1" in label and "order=" in why
        assert [name for name, _ in app.page.evaluate(blocks, "automouse_cycle_start")] == ["사이클 2"]
        before = json.dumps(cycles[0])
        app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_cycle_start')[0].setFieldValue('바꾼 이름', 'NAME')")
        app.page.wait_for_timeout(1500)
        assert cycles[1]["name"] == "바꾼 이름" and json.dumps(cycles[0]) == before        # 다른 사이클은 그대로 고친다
        assert [item["cycle_index"] for item in app.server.engine.global_sequence] == [0]
    finally:
        app.mode("advanced")


def test_다른_매크로를_열면_선택을_비운다(app):
    app.page.evaluate("api.toggleStepSelect(1)")
    app.server._OPENED_SEQ[0] += 1
    app.sync()
    assert app.page.evaluate(PICKED) == []


def test_화면_인식_클릭을_전체_화면으로_되돌린다(app):
    action = _add(app, type="find_click", target_type="text", texts=["확인"], search_regions=[[10, 20, 300, 400]])
    app.page.evaluate("api.edit('x', 'openFindClickModal', 'saveFindClickAction', () => api.resetFindClickRegions())")
    assert not action.get("search_regions")


@pytest.mark.parametrize("opens, saves, action", [
    ("openRunCommandModal", "saveRunCommand", {"type": "run_command", "command": "echo"}),
    ("openProcessCtlModal", "saveProcessCtl", {"type": "process_ctl", "op": "wait_exit", "process_name": "a.exe"}),
    ("openUiElementModal", "saveUiElement", {"type": "ui_element", "op": "click", "element_role": "단추", "element_name": "저장"}),
    ("openBrowserModal", "saveBrowser", {"type": "browser", "op": "wait_for", "selector": "#a"})])
def test_분으로_적은_제한_시간이_열고_저장해도_그대로다(app, opens, saves, action):
    saved = _add(app, timeout=2, timeout_unit="m", **action)
    app.page.evaluate("([open, save]) => api.edit('x', open, save)", [opens, saves])
    assert saved["timeout"] * macro_core.unit_to_seconds_multiplier(saved["timeout_unit"]) == 120, app.page.evaluate("told")


def test_프로그램_대기_줄도_분을_분으로_적는다(app):
    line = app.page.evaluate("t => api.describeAction({type: 'process_ctl', op: 'wait_exit', process_name: 'a.exe', timeout: 5, timeout_unit: t}).details", "m")
    assert "최대 5분" in line
    assert "최대 5초" in app.page.evaluate("api.describeAction({type: 'process_ctl', op: 'wait_exit', process_name: 'a.exe', timeout: 5}).details")


def test_앞서_연_액션의_시각_형식을_남기지_않는다(app):
    app.server.engine.actions["y"] = {"id": "y", "name": "y", "type": "capture_value", "source": "timestamp", "var_name": "v", "format": "%H"}
    saved = _add(app, type="capture_value", source="timestamp", var_name="w")
    app.page.evaluate("async () => { await api.getAppState(); api.openCaptureValueModal('y'); api.hide(); await api.edit('x', 'openCaptureValueModal', 'saveCaptureValue'); }")
    assert saved["format"] == "%Y-%m-%d %H:%M:%S"


def test_앱_요소_액션의_이름을_비우면_지운다(app):
    saved = _add(app, type="ui_element", op="click", element_role="단추", element_name="저장")
    app.page.evaluate("api.edit('x', 'openUiElementModal', 'saveUiElement', () => { document.getElementById('ui-element-action-name').value = ''; })")
    assert "name" not in saved


def test_사용자_지정_순서라_거절되면_이유를_한_번_알린다(app):
    app.server.engine.cycles[0]["action_order_str"] = "1-3"
    app.page.evaluate("async () => { await api.getAppState(); api.removeCycleAction(0, 0); await new Promise(r => setTimeout(r, 500)); }")
    told = app.page.evaluate("told")
    assert len(told) == 1 and "order=를 삭제" in told[0]
    app.page.evaluate("async () => { told.length = 0; api.toggleStepSelect(0); await api.bulkCycleSteps('off'); }")
    assert len(app.page.evaluate("told")) == 1
