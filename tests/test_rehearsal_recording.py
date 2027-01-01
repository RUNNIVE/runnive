# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Build an ordinary recorded action through the real recorder, without hardware hooks."""
import json
import re
from contextlib import contextmanager
import pytest
from pathlib import Path
from tests.test_scene_rehearsal_browser import scene_browser
from backend import recording_media
from backend.rehearsal_api import Service
from backend.rehearsal_model import MacroSnapshot


@pytest.fixture
def recording(tmp_path, monkeypatch):
    from macro_core import MacroEngine
    import window_utils
    monkeypatch.setattr(window_utils, "scale_percent_for_regions", lambda *_: 100)
    engine = MacroEngine()
    events = [
        ("left", "", 25, 15), ("left", "", 45, 60),
        ("key_down", "ctrl", 0, 0), ("key_tap", "c", 0, 0), ("key_up", "ctrl", 0, 0),
        ("key_down", "alt", 0, 0), ("key_tap", "tab", 0, 0), ("key_up", "alt", 0, 0),
        ("left", "", 30, 20),
        ("key_down", "ctrl", 0, 0), ("key_tap", "v", 0, 0), ("key_up", "ctrl", 0, 0)]
    steps = [dict(type=b, key=k, x=x, y=y, duration_ms=30, path=None,
                  snap="synthetic-picture" if b == "left" else None,
                  timestamp=10 + (0.5 if i else 0) + i * 0.1) for i, (b, k, x, y) in enumerate(events)]
    aid = engine._build_record_action_from_steps(steps)
    engine.cycles = [{"actions": [{"action_id": aid, "interval": 0}]}]
    lib = recording_media.Library()

    def current():
        return MacroSnapshot(engine.macro_fingerprint(), engine.actions, tuple(engine.cycles))

    yield Service(lib, current, lambda: tmp_path), engine, aid
    lib.close()


@pytest.mark.parametrize("variant", ["normal", "slow", "protected", "missing"])
def test_recorded_clicks_keys_and_replay(recording, variant):
    service, engine, aid = recording
    action = engine.actions[aid]
    if variant == "protected":
        action["coords"][8] = [30, 60]
    if variant == "missing":
        action["coords"][0] = [400, 500]
    context = service.call("scenarios", {"op": "context"})["context"]
    setup = {"response": "slow" if variant == "slow" else "fast"}
    sid = service.call("scenarios", dict(op="approve", approved=True, setup=setup, **context))["id"]
    for scope in ({"action": aid}, {"cycle": 0}):
        args = dict(**context, scenario_revision=sid, scope=scope)
        result = service.call("runs", dict(op="start", **args))
        assert "synthetic-picture" not in json.dumps(result)
        outcome = result["outcome"]
        if variant == "normal":
            assert outcome["verdict"] == "passed"
            assert outcome["location_only_checks"] == 3
            again = service.call("runs", dict(op="start", previous=result["id"], first=2,
                                               last=result["last"], **args))
            assert again["outcome"]["final_state"] == outcome["final_state"]
            assert again["outcome"]["assertions"] == outcome["assertions"]
        else:
            assert outcome["verdict"] != "passed"
            assert outcome["first_difference"]["step"]["slot"] == {"protected": 10, "slow": 1, "missing": 0}[variant]


def test_cycle_timing_edit_checks_current_generation(recording, monkeypatch):
    from backend import server
    service, engine, aid = recording
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "_OPENED_SEQ", [1])
    monkeypatch.setattr(server, "broadcast_state_update", lambda *_: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    steps = engine.cycles[0]["actions"]
    steps.append({"action_id": aid, "interval": 1, "memo": "keep"})
    req = server.CycleOccurrenceEdit(cycle_index=0, step_index=1, destination=0, wait_ms=70,
                                     opened_seq=1, macro_fingerprint=engine.macro_fingerprint())
    assert server.edit_cycle_occurrence(req)["status"] == "updated"
    assert engine.cycles[0]["actions"][0] == {"action_id": aid, "interval": 70, "interval_unit": "ms", "memo": "keep"}
    assert server.edit_cycle_occurrence(req)["status"] == "changed"
    steps.insert(1, {"type": "trigger"})
    blocked = req.model_copy(update=dict(step_index=2, macro_fingerprint=engine.macro_fingerprint()))
    assert server.edit_cycle_occurrence(blocked)["status"] == "error"
    assert steps[1] == {"type": "trigger"}


@contextmanager
def workspace(scene_browser, recording, monkeypatch):
    from backend import server
    service, engine, aid = recording
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "_scenes", service.library)
    monkeypatch.setattr(server, "_OPENED_SEQ", [1])
    monkeypatch.setattr(server, "broadcast_status", lambda *_: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *_: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    html = (frontend / "index.html").read_text(encoding="utf8")
    page = scene_browser.new_page()
    page.set_default_timeout(4000)
    errors, ops = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def dispatch(path, body):
        if path == "state":
            return dict(actions=engine.actions, cycles=engine.cycles, opened_seq=1,
                        macro_fingerprint=engine.macro_fingerprint())
        if path == "action/edit":
            return server.edit_action(server.ActionEditRequest(**body))
        if path == "cycle/step/occurrence":
            return server.edit_cycle_occurrence(server.CycleOccurrenceEdit(**body))
        op = body["op"]
        ops.append(op)
        if path == "/api/record/scenes":
            return {"status": "ok", "page": "test"} if op == "page" else {"status": "empty"}
        if op in ("view", "renew"):
            return {"status": "ok"}
        body.pop("ticket", None)
        body.pop("page", None)
        return json.loads(json.dumps(service.call(path.split("/")[-1], body)))

    try:
        page.expose_function("dispatch", dispatch)
        markup = html.split('<dialog class="scene-rehearsal"', 1)[1].split("</dialog>", 1)[0]
        page.set_content('<dialog class="scene-rehearsal"' + markup + '</dialog>')
        page.add_style_tag(path=str(frontend / "scene_rehearsal.css"))
        main = (frontend / "main.js").read_text(encoding="utf8")
        numbers = re.search(r"^    stepDisplayNumbers\(.*?^    }$", main, re.S | re.M).group()
        page.evaluate("""async () => {
            window.fetch = async (url,opts) => new Response(JSON.stringify(await dispatch(url,JSON.parse(opts.body))));
            window.api = {post: dispatch, _recLinkLegacyClickPictures() {}, NUMBERS,
                async getAppState() {this.appState = await dispatch('state',{});}};
            await api.getAppState();
        }""".replace("NUMBERS", numbers))
        for name in ("record_review", "record_scenes", "rehearsal_data", "scene_rehearsal", "rehearsal_compare", "rehearsal_workspace"):
            page.add_script_tag(path=str(frontend / (name + ".js")))
        page.evaluate("RehearsalWorkspace.launch()")
        yield page, page.locator(".practice-workspace"), ops
        assert not errors
    finally:
        page.close()


def test_browser_edit_retest_and_replay(scene_browser, recording, monkeypatch):
    _, engine, aid = recording
    with workspace(scene_browser, recording, monkeypatch) as (page, dialog, ops):
        click = lambda label: dialog.get_by_role("button", name=label, exact=True).click()
        dialog.locator(".practice-rail button").first.wait_for()
        dialog.get_by_label("다음까지 대기 (ms)").fill("10")
        click("편집본에 적용")
        dialog.get_by_text("편집본이 변경됐습니다. 다시 시험하세요.").wait_for()
        assert engine.actions[aid]["intervals"][0] == 10
        click("리허설")
        click("합성 장면 승인")
        click("처음부터 시험")
        dialog.locator(".practice-checks button").first.wait_for()
        assert "실패" in dialog.locator("section:visible h3").inner_text()
        dialog.locator(".practice-checks button").first.click()
        assert dialog.get_by_label("X", exact=True).input_value() == "45"
        dialog.locator(".practice-rail button").first.click()
        dialog.get_by_label("다음까지 대기 (ms)").fill("500")
        click("편집본에 적용")
        dialog.get_by_text("편집본이 변경됐습니다. 다시 시험하세요.").wait_for()
        click("리허설")
        click("처음부터 시험")
        dialog.locator(".practice-checks button").first.wait_for()
        assert "통과" in dialog.locator("section:visible h3").inner_text()
        assert "× 3" in dialog.locator("section:visible h3").inner_text()
        page.locator("summary").filter(has_text="같은 시작 상태에서 비교").click()
        dialog.locator(".practice-rail button").first.click()
        click("이 동작만 실행 제외")
        dialog.get_by_text("처음 달라진 동작").wait_for()
        assert ops.count("compare") == 1
        click("결과")
        click("결과 다시 보기")
        click("일시정지")
        assert ops.count("start") == 2
        dialog.get_by_label("시작 번호").fill("3")
        click("이 구간 다시 시험")
        page.wait_for_function("document.querySelector('.practice-workspace input[type=range]').min > 0")
        assert ops.count("start") == 3
        page.evaluate("SceneRehearsal.invalidateMacro()")
        dialog.wait_for(state="detached")


def test_cycle_order_uses_the_numbers_shown_in_the_list(scene_browser, recording, monkeypatch):
    """줄 번호를 내부 자리로 적어, 화면 목록의 2번이 여기서는 4번이었다."""
    _, engine, aid = recording
    engine.actions["b"] = dict(type="single", coords=[[25, 15]], name="둘째")
    engine.cycles[0]["actions"] = [{"type": "record_group_start"}, {"type": "record_group_end"},
                                   {"action_id": aid, "interval": 0}, {"action_id": "b", "interval": 0}]
    with workspace(scene_browser, recording, monkeypatch) as (page, dialog, _):
        dialog.locator(".practice-rail button").last.click()
        page.evaluate("document.querySelectorAll('.practice-workspace details').forEach(d => d.open = true)")
        order = dialog.get_by_label("사이클 안 순서")
        assert order.input_value() == "2"
        assert re.search(r"· 1 \S.* → 2 둘째$", dialog.get_by_text("→ 2 둘째").inner_text())
        order.fill("1")
        dialog.get_by_role("button", name="이 위치에 적용", exact=True).click()
        dialog.get_by_text("편집본이 변경됐습니다. 다시 시험하세요.").wait_for()
        assert [s.get("action_id") for s in engine.cycles[0]["actions"]] == [None, None, "b", aid]
