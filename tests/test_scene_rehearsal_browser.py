# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Browser regression tests for the scene rehearsal dialog."""
from dataclasses import replace
from pathlib import Path

import pytest

from backend import rehearsal_workspace


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def scene_browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as playwright:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        bundled = Path(playwright.chromium.executable_path)
        executable = edge if edge.is_file() else bundled
        if not executable.is_file():
            pytest.skip("Headless Edge or Playwright Chromium is required.")
        browser = playwright.chromium.launch(executable_path=str(executable), timeout=12_000)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(scene_browser):
    page = scene_browser.new_page()
    page.set_default_timeout(10_000)
    page.route("**/*", lambda route: route.abort())
    raw = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    markup = raw.split('<dialog class="scene-rehearsal"', 1)[1].split("</dialog>", 1)[0]
    page.set_content('<button id="outside">Outside</button><dialog class="scene-rehearsal"' + markup + "</dialog>")
    results = {
        response: rehearsal_workspace.preview_scene(
            rehearsal_workspace.PreviewRequest(response=response), snapshot=lambda: None,
        )
        for response in ("fast", "none")
    }
    page.evaluate("""results => {
        const respond = body => new Response(JSON.stringify(body));
        window.pendingPreviews = [];
        window.fetch = (url, config) => {
            if (url.endsWith('/workspace')) {
                return Promise.resolve(respond({revision: 'r', cycles: [{index: 0, name: '예시 사이클'}]}));
            }
            return new Promise(resolve => {
                const response = JSON.parse(config.body).response;
                pendingPreviews.push({signal: config.signal, finish: () => resolve(respond(results[response]))});
            });
        };
    }""", results)
    page.add_script_tag(path=str(ROOT / "frontend/scene_rehearsal.js"))
    page.evaluate("SceneRehearsal.open()")
    try:
        yield page
    finally:
        page.close()


def _click_run(page):
    # The form is static. Confirm hit testing, then use real mouse input without waiting for paint frames.
    button = page.locator("#scene-rehearsal-run")
    box = button.bounding_box()
    assert box is not None and button.is_enabled()
    point = {"x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2}
    assert button.evaluate("(button, p) => button.contains(document.elementFromPoint(p.x, p.y))", point)
    page.mouse.click(point["x"], point["y"])


def test_selected_order_is_visible_during_replay_and_clears_when_rewound(page):
    _click_run(page)
    page.evaluate("pendingPreviews[0].finish()")
    page.locator("#scene-rehearsal-results").wait_for()

    next_button = page.locator("#scene-rehearsal-next")
    clock = page.locator("#scene-rehearsal-clock")
    for _ in range(6):
        if "예시 주문 선택" in clock.inner_text():
            break
        next_button.evaluate("(button) => button.click()")
    assert "예시 주문 선택" in clock.inner_text()
    assert "주문 선택됨" in page.locator("#scene-rehearsal-browser-state").inner_text()

    page.locator("#scene-rehearsal-previous").evaluate("(button) => button.click()")
    assert "목록 준비됨" in page.locator("#scene-rehearsal-browser-state").inner_text()


def test_scene_preview_explains_a_click_before_the_list_is_ready(page):
    macro = rehearsal_workspace._example()
    cycle, = macro.cycles
    steps = [step for step in cycle["actions"] if step.get("type") != "trigger"]
    steps[0] = {**steps[0], "interval": 299.6, "interval_unit": "ms"}
    macro = replace(macro, cycles=({"actions": steps},))
    payload = rehearsal_workspace.preview_scene(
        rehearsal_workspace.PreviewRequest(source="cycle", revision=macro.revision, ready_condition=0),
        snapshot=lambda: macro,
    )
    assert payload["outcome"]["first_difference"]["details"]["reason"] == "target_not_ready"
    page.evaluate("(payload) => { window.fetch = async () => new Response(JSON.stringify(payload)); }", payload)
    _click_run(page)
    page.locator("#scene-rehearsal-results").wait_for()

    failure = page.locator("#scene-rehearsal-failure")
    assert "목록이 준비되기 전에 주문을 선택" in failure.inner_text()
    assert "0.2996초" in failure.inner_text()
    failure.evaluate("(button) => button.click()")
    assert page.locator("#scene-rehearsal-cursor").input_value() == "299.6"


def test_scene_labels_trigger_alert_as_unverified_and_displays_the_cell_check(page):
    macro = rehearsal_workspace._example()
    cycle, = macro.cycles
    steps = [
        {**step, "remote_alert_on_trigger": True} if step.get("type") == "trigger" else step
        for step in cycle["actions"]
    ]
    macro = replace(macro, cycles=({"actions": steps},))
    payload = rehearsal_workspace.preview_scene(
        rehearsal_workspace.PreviewRequest(source="cycle", revision=macro.revision, ready_condition=0),
        snapshot=lambda: macro,
    )
    page.evaluate("(payload) => { window.fetch = async () => new Response(JSON.stringify(payload)); }", payload)
    _click_run(page)
    page.locator("#scene-rehearsal-results").wait_for()

    assert page.locator("#scene-rehearsal-verdict").inner_text() == "확인하지 못함"
    assert "실제 발송 미확인" in page.locator("#scene-rehearsal-failure").inner_text()
    assert "B4 · 확인됨" in page.locator("#scene-rehearsal-assertions").inner_text()


def test_response_change_retires_inflight_and_displayed_results(page):
    response = page.locator("#scene-rehearsal-response")
    outcome = page.locator("#scene-rehearsal-results")
    _click_run(page)
    response.select_option("none")
    assert page.evaluate("pendingPreviews[0].signal.aborted")
    page.evaluate("pendingPreviews[0].finish()")
    assert not outcome.is_visible()

    _click_run(page)
    page.evaluate("pendingPreviews[1].finish()")
    outcome.wait_for()
    assert page.locator("#scene-rehearsal-verdict").inner_text() == "예상한 정지 확인"
    response.select_option("fast")
    assert not outcome.is_visible()


@pytest.mark.parametrize("received", [False, True])
def test_macro_state_change_retires_inflight_and_displayed_cycle_results(page, received):
    source = page.locator("#scene-rehearsal-source")
    results = page.locator("#scene-rehearsal-results")
    source.select_option("0")
    _click_run(page)
    if received:
        page.evaluate("pendingPreviews[0].finish()")
        results.wait_for()

    page.evaluate("SceneRehearsal.invalidateMacro?.()")
    if not received:
        assert page.evaluate("pendingPreviews[0].signal.aborted")
        page.evaluate("pendingPreviews[0].finish()")
    assert not results.is_visible()
    assert source.input_value() == "example"
    assert source.locator('option[value="0"]').count() == 0
    assert "매크로가 바뀌었습니다" in page.locator("#scene-rehearsal-catalog-status").inner_text()

    _click_run(page)
    page.evaluate("pendingPreviews[1].finish()")
    results.wait_for()


def test_macro_state_change_retires_a_delayed_cycle_catalog(page):
    page.evaluate("""() => {
        document.getElementById('scene-rehearsal-dialog').close();
        const previousFetch = window.fetch;
        window.fetch = (url, config) => url.endsWith('/workspace')
            ? new Promise(resolve => {
                window.finishPreviousCatalog = () => resolve(new Response(JSON.stringify({
                    revision: 'old', cycles: [{index: 0, name: '이전 사이클'}],
                })));
            })
            : previousFetch(url, config);
        window.catalogRequest = SceneRehearsal.open();
    }""")
    page.wait_for_function("typeof finishPreviousCatalog === 'function'")
    page.evaluate("""async () => {
        SceneRehearsal.invalidateMacro();
        finishPreviousCatalog();
        await catalogRequest;
    }""")

    source = page.locator("#scene-rehearsal-source")
    assert source.input_value() == "example"
    assert source.locator('option[value="0"]').count() == 0
    assert "매크로가 바뀌었습니다" in page.locator("#scene-rehearsal-catalog-status").inner_text()


def test_stale_cycle_response_clears_the_old_selection_before_any_state_update(page):
    source = page.locator("#scene-rehearsal-source")
    result = page.locator("#scene-rehearsal-results")
    source.select_option("0")
    page.evaluate("""() => {
        const originalFetch = window.fetch;
        window.fetch = (url, config) => {
            if (url.endsWith('/runs/preview') && JSON.parse(config.body).source === 'cycle') {
                return Promise.resolve(new Response(
                    JSON.stringify({detail: '열린 매크로가 바뀌었습니다.'}), {status: 409}
                ));
            }
            return originalFetch(url, config);
        };
    }""")

    _click_run(page)
    page.wait_for_function("!document.getElementById('scene-rehearsal-run').disabled")
    assert source.input_value() == "example"
    assert source.locator('option[value="0"]').count() == 0
    assert not result.is_visible()
    assert "매크로가 바뀌었습니다" in page.locator("#scene-rehearsal-catalog-status").inner_text()

    _click_run(page)
    page.evaluate("pendingPreviews[0].finish()")
    result.wait_for()


def test_macro_state_change_keeps_a_running_synthetic_example(page):
    _click_run(page)
    page.evaluate("SceneRehearsal.invalidateMacro?.()")
    assert not page.evaluate("pendingPreviews[0].signal.aborted")
    page.evaluate("pendingPreviews[0].finish()")
    page.locator("#scene-rehearsal-results").wait_for()


def test_shortcuts_inside_the_dialog_do_not_reach_the_macro_editor(page):
    page.evaluate("""() => {
        window.editorKeys = [];
        document.addEventListener('keydown', event => editorKeys.push(event.key));
    }""")
    page.locator("#scene-rehearsal-close").focus()
    page.keyboard.press("Control+z")
    assert page.evaluate("editorKeys") == []
    page.keyboard.press("Escape")
    page.locator("#scene-rehearsal-dialog").wait_for(state="hidden")

    page.locator("#outside").focus()
    page.keyboard.press("Control+z")
    assert page.evaluate("editorKeys.includes('z')")


def test_a_queued_close_event_cannot_clear_a_reopened_run(page):
    page.evaluate("""() => {
        const dialog = document.getElementById('scene-rehearsal-dialog');
        dialog.close();
        SceneRehearsal.open();
        document.getElementById('scene-rehearsal-form').requestSubmit();
    }""")
    page.wait_for_function("pendingPreviews.length === 1")
    page.evaluate("pendingPreviews[0].finish()")
    assert not page.evaluate("pendingPreviews[0].signal.aborted")
    page.locator("#scene-rehearsal-results").wait_for()


def test_catalog_failure_does_not_overwrite_a_running_example_status(page):
    page.evaluate("""() => {
        document.getElementById('scene-rehearsal-dialog').close();
        const originalFetch = window.fetch;
        window.fetch = (url, config) => url.endsWith('/workspace')
            ? new Promise((_, reject) => {
                window.failCatalog = () => reject(new Error('합성 목록 조회 오류'));
            })
            : originalFetch(url, config);
        SceneRehearsal.open();
    }""")
    page.wait_for_function("typeof failCatalog === 'function'")
    page.evaluate("document.getElementById('scene-rehearsal-form').requestSubmit()")
    status = page.locator("#scene-rehearsal-status")
    assert "계산하는 중" in status.inner_text()
    page.evaluate("async () => { failCatalog(); await new Promise(resolve => setTimeout(resolve, 0)); }")
    assert "계산하는 중" in status.inner_text()
    notice = page.locator("#scene-rehearsal-catalog-status")
    assert "사이클 목록" in notice.inner_text()
    page.evaluate("pendingPreviews[0].finish()")
    page.locator("#scene-rehearsal-results").wait_for()
    assert "사이클 목록" in notice.inner_text()
