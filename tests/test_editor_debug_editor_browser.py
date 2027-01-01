# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화 편집 창 디버깅(2026-12-24)에서 고친 것 중 진짜 화면이 있어야 보이는 것 - 단축키, 묻는 창, 목록 다시 그리기, 번역.

index.html의 화면에 main.js를 붙이되 서버는 가짜다. 실제 앱·입력은 쓰지 않는다."""
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "frontend"
URL = "http://editor.test/"


def read(name):
    return (F / name).read_text(encoding="utf8")


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as pw:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        opened = pw.chromium.launch(executable_path=str(edge) if edge.exists() else None)
        yield opened
        opened.close()


@pytest.fixture
def page(browser):
    tab = browser.new_page(viewport={"width": 1440, "height": 940})
    tab.set_default_timeout(5000)
    html = re.sub(r"<script\b.*?</script>", "", read("index.html"), flags=re.S)
    tab.route("**/*", lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8")
              if route.request.url == URL else route.abort())
    tab.problems = []
    tab.on("pageerror", lambda error: tab.problems.append(str(error)))
    tab.goto(URL)
    tab.add_style_tag(path=str(F / "style.css"))
    tab.add_script_tag(path=str(F / "record_review.js"))
    main = read("main.js")
    tab.add_script_tag(content=main[main.index("class ApiClient"):main.index("\nconst api = new ApiClient();")]
                       + "\nwindow.api=Object.create(ApiClient.prototype);window.esc=RecordReview.escHtml;")
    tab.add_script_tag(content=main[main.index("const EDIT_MODAL_IDS ="):])
    start = main.index("document.addEventListener('keydown', (e) => {", main.index("constructor() {"))
    keys = main[start:main.rindex("\n    }", start, main.index("setUiMode(mode", start))]
    tab.add_script_tag(content="(function(){" + keys + "}).call(api);")
    tab.evaluate("""()=>{
      const action={type:'record',buttons:['left','left','move','left','left'],coords:[[10,10],[20,20],[25,25],[30,30],[40,40]],
        intervals:[1,1,1,1,1],durations:[100,100,0,100,100]};
      Object.assign(api,{appState:{opened_seq:1,macro_fingerprint:'f',actions:{demo:action},action_order:['demo'],conditions:[],
        cycles:[{actions:['demo']}]},appSettings:{},posts:[],macroUndo:0,ran:[]});
      api.post=async(url,body)=>{api.posts.push([url,JSON.parse(JSON.stringify(body))]);
        return {status:{'editor/start':'started','action/edit':'updated'}[url]||'ok'}};
      api.getAppState=async()=>api.appState;
      api.undo=()=>{api.macroUndo+=1};
      api.commandPaletteItems=()=>[{label:'시험 명령',keywords:'',run:()=>api.ran.push('명령')}];
    }""")
    tab.evaluate("api.openEditActionModal(0,true)")
    tab.wait_for_selector(".rec-row")
    yield tab
    assert tab.problems == []
    tab.close()


def asked(page):
    return page.evaluate("_modalIsOpen(document.getElementById('common-modal'))?document.getElementById('common-modal-title').textContent:null")


def count(page):
    return page.evaluate("api._editingAction.action.coords.length")


def test_undo_waits_for_the_question_above_the_editor(page):
    page.locator(".rec-row").nth(1).click()
    page.keyboard.press("Delete")
    assert count(page) == 4
    page.evaluate("()=>{window.saved=api.saveActionEdit()}")
    page.wait_for_function("_modalIsOpen(document.getElementById('common-modal'))")
    assert asked(page) == "삭제한 위치 확인"
    page.keyboard.press("Control+z")
    assert count(page) == 4, "확인함 뒤에서 삭제한 입력이 되살아났다"
    page.locator("#common-modal-ok").click()
    assert page.evaluate("saved")
    sent = page.evaluate("api.posts.find(p=>p[0]==='action/edit')[1]")
    assert {len(sent[key]) for key in ("coords", "buttons", "intervals", "durations")} == {4}
    assert page.evaluate("api.macroUndo") == 0


def test_undo_keys_go_to_the_open_timeline(page):
    page.evaluate("()=>{window.calls=[];api._recEditPushUndo();api._recEdit.timelineHistory=forward=>calls.push(forward)}")
    page.locator("#edit-playback-speed").focus()          # 고르기 칸에서는 타임라인이 키를 받지 않아 이 길로 온다
    for key in ("Control+z", "Control+y", "Control+Shift+z"):
        page.keyboard.press(key)
    assert page.evaluate("calls") == [False, True, True]
    assert page.evaluate("api._recEdit.undo.length") == 1, "자료만 따로 되돌리면 타임라인 화면과 갈린다"
    page.evaluate("delete api._recEdit.timelineHistory")
    page.keyboard.press("Control+z")
    assert page.evaluate("api._recEdit.undo.length") == 0


def test_command_palette_stays_shut_behind_another_window(page):
    page.keyboard.press("Control+k")
    page.keyboard.press("Enter")
    assert page.evaluate("[_modalIsOpen(document.getElementById('command-palette-modal')),api.ran.length]") == [False, 0]
    page.evaluate("api.closeActionEditModal()")
    page.keyboard.press("Control+k")
    page.wait_for_function("document.activeElement.id==='command-palette-input'")
    page.keyboard.press("Enter")
    assert page.evaluate("api.ran") == ["명령"]


def test_escape_counts_the_value_still_being_typed(page):
    page.locator(".rec-row").first.click()
    field = page.locator('#rec-edit-inspector [data-field="x"]')
    field.fill("77")
    page.keyboard.press("Escape")
    page.wait_for_function("_modalIsOpen(document.getElementById('common-modal'))")
    assert asked(page) == "변경 사항 버리기"
    page.locator("#common-modal-cancel").click()
    assert page.evaluate("api._editingAction.action.coords[0][0]") == 77
    # 저장하는 중이면 묻지 않는다 - 저장이 끝나 창이 닫힌 뒤에도 물음이 남았다.
    page.evaluate("api._editingAction.savePending=true")
    page.keyboard.press("Escape")
    page.wait_for_timeout(50)
    assert asked(page) is None and page.locator(".rec-editor").is_visible()


DRAWN = """()=>[...document.querySelectorAll('.rec-row')].map(r=>[r.dataset.key,r.className,r.getAttribute('aria-selected')])
  .concat([document.querySelector('.rec-map-canvas').innerHTML,document.querySelector('#rec-edit-inspector').innerHTML])"""


def test_selecting_keeps_rows_and_matches_a_full_redraw(page):
    page.evaluate("()=>{window.row=document.querySelector('.rec-row');window.view=api._recEdit.view;view.markerMode='all';view.render();row=document.querySelector('.rec-row')}")
    steps = ["view.clickRow(1,{})", "view.clickRow(3,{shift:true})", "view.clickRow(2,{ctrl:true})", "view.focusIndex(4)",
             "view._toolbarAct('pick-click')", "view._toolbarAct('clear')", "view.selectIndices([0])", "view.selectIndices([2])"]
    for step in steps:
        page.evaluate(step)
        assert page.evaluate("row.isConnected"), f"{step}: 선택만 했는데 목록을 다시 만들었다"
        marked = page.evaluate(DRAWN)
        page.evaluate("()=>{const list=view.opts.list.innerHTML;view._mapHead=null;view.render();view.opts.list.innerHTML=list}")
        assert page.evaluate(DRAWN)[-2:] == marked[-2:], step
        page.evaluate("()=>{view.render();row=document.querySelector('.rec-row')}")
        assert page.evaluate(DRAWN) == marked, step


def test_paused_view_only_keeps_data_until_resumed(page):
    page.evaluate("()=>{window.view=api._recEdit.view;view.pause();window.drawn=()=>view.opts.list.innerHTML+view.opts.map.querySelector('.rec-map-canvas').innerHTML;window.before=drawn()}")
    page.evaluate("()=>{view.selected=new Set([1]);api.recEditDelete();view.selectIndices([2])}")
    assert page.evaluate("[view.events.length,view.holes.size,[...view.selected]]") == [4, 1, [2]]
    assert page.evaluate("before===drawn()"), "숨은 목록을 다시 그렸다"
    page.evaluate("view.resume()")
    assert page.locator(".rec-row").count() == 4 and page.locator(".rec-hole").count() == 1
    assert page.locator('.rec-row[aria-selected="true"]').get_attribute("data-key") == "g:2"


def test_names_marked_as_user_text_are_never_translated(page):
    page.evaluate("()=>{document.documentElement.dataset.lang='en';window.ORNEL_I18N={en:{text:{'저장':'Save'},patterns:[],parts:[]}}}")
    page.evaluate("()=>{document.body.insertAdjacentHTML('beforeend','<p id=\"mine\" data-no-i18n><b>이름</b></p><p id=\"ours\"><b>이름</b></p>')}")
    page.add_script_tag(path=str(F / "i18n.js"))
    page.evaluate("()=>{for(const id of ['mine','ours']){const b=document.querySelector('#'+id+' b');b.textContent='저장';b.title='저장';b.firstChild.data='저장'}}")
    page.wait_for_function("document.querySelector('#ours b').title==='Save'")
    assert page.evaluate("['mine','ours'].map(id=>{const b=document.querySelector('#'+id+' b');return [b.textContent,b.title]})") == [
        ["저장", "저장"], ["Save", "Save"]]

# ── 두 번째 디버깅(2026-12-25) ──


def selected(page):
    return page.evaluate("[...api._recEdit.view.selected]")


def action(page):
    return page.evaluate("api._editingAction.action")


def focused(page):
    return page.evaluate("[document.activeElement.dataset.field||'',document.activeElement.dataset.i||'']")


def field(page, name):
    return page.locator(f'#rec-edit-inspector [data-field="{name}"]')


def test_first_click_after_typing_a_value_works(page):
    rows = page.locator(".rec-row")
    rows.nth(0).click()
    field(page, "x").fill("77")
    rows.nth(3).click()
    assert selected(page) == [3]
    page.wait_for_function("document.querySelector('.rec-row').textContent.includes('77')")
    rows.nth(0).click()
    field(page, "x").fill("88")
    page.locator('#rec-edit-inspector [data-act="delete"]').click()
    assert len(action(page)["coords"]) == 4
    page.keyboard.press("Control+z")
    assert action(page)["coords"][0] == [88, 10], "삭제와 값 수정은 따로 되돌린다"
    assert selected(page) == [0]


def test_focus_stays_in_the_form(page):
    page.locator(".rec-row").nth(0).click()
    field(page, "x").fill("77")
    page.keyboard.press("Tab")
    page.wait_for_function("document.querySelector('.rec-row').textContent.includes('77')")
    assert focused(page) == ["y", "0"]
    page.keyboard.type("33")
    page.keyboard.press("ArrowUp")
    assert action(page)["coords"][0] == [77, 34]
    assert focused(page) == ["y", "0"]
    field(page, "x").fill("5")
    field(page, "y").click()
    page.wait_for_function("document.querySelector('.rec-row').textContent.includes('5,34')")
    assert focused(page) == ["y", "0"]


def test_choosing_a_type_right_after_typing(page):
    page.locator(".rec-row").nth(0).click()
    field(page, "x").fill("77")
    box = field(page, "type").bounding_box()
    page.mouse.click(box["x"] + 5, box["y"] + 5)       # 목록이 열린 동안에는 칸이 바뀌지 않는다
    page.wait_for_timeout(50)
    assert focused(page) == ["type", "0"]
    field(page, "type").select_option("right")
    assert (action(page)["buttons"][0], action(page)["coords"][0]) == ("right", [77, 10])
    page.wait_for_function("document.querySelector('.rec-row').textContent.includes('77')")


def test_emptied_number_box_shows_the_value_again(page):
    rows = page.locator(".rec-row")
    for name, value in (("x", "10"), ("interval", "1")):
        rows.nth(0).click()
        field(page, name).fill("")
        page.keyboard.press("Tab")
        page.wait_for_function("([n,v])=>document.querySelector(`#rec-edit-inspector [data-field=${n}]`).value===v", arg=[name, value])
    field(page, "x").fill("")
    rows.nth(3).click()
    assert selected(page) == [3]
    assert page.evaluate("[api._recEdit.undo.length,api._recEditDirty()]") == [0, False]


def test_escape_in_the_middle_of_a_drag_updates_the_list(page):
    page.evaluate("()=>{const post=api.post;api.post=async(u,b)=>u==='editor/screen_check'?{status:'checking'}:u==='editor/update'?{status:'updated'}:post(u,b)}")
    page.locator(".rec-row").nth(1).click()
    page.locator('[data-act="screen-check"]').click()
    page.wait_for_function("api._recScreenCheck")
    page.evaluate("()=>{api.updateEditPointCoordinate(1,250,260,false);return api.endRecScreenCheck(true)}")
    assert "250,260" in page.locator(".rec-row").nth(1).text_content()     # inner_text는 줄이 그려지기 전이면 빈 글이다
    assert not page.evaluate("document.getElementById('edit-dirty-badge').hidden")


def test_keys_and_clicks_wait_for_the_save_reply(page):
    page.evaluate("()=>{api.post=(u,b)=>{api.posts.push([u,b]);return new Promise(r=>{window.reply=r})}}")
    page.evaluate("()=>{window.saved=api.saveActionEdit()}")
    page.wait_for_function("!!window.reply")
    assert page.evaluate("document.querySelector('#action-edit-modal .modal-content').inert")
    page.mouse.click(*[v + 5 for v in list(page.locator(".rec-row").nth(2).bounding_box().values())[:2]])
    assert selected(page) == []
    page.evaluate("()=>{const r=reply;api.post=async()=>({status:'ok'});r({status:'error',message:'저장 못 함',reason:'x'})}")
    page.wait_for_function("_modalIsOpen(document.getElementById('common-modal'))")
    page.keyboard.press("Enter")
    assert page.evaluate("saved") is False
    page.locator(".rec-row").nth(2).click()
    assert selected(page) == [2], "실패하면 이어서 수정한다"


def test_closed_editor_keeps_nothing(page):
    for close in ("api.closeActionEditModal()", "api.saveActionEdit()"):
        page.evaluate(close)
        page.wait_for_function("!_modalIsOpen(document.getElementById('action-edit-modal'))")
        assert page.evaluate("document.getElementById('edit-type-specific').childElementCount") == 0
        assert page.evaluate("!!document.getElementById('action-edit-name')&&!!document.getElementById('edit-retry-enabled')"), "이름·다시 시도 칸은 남는다"
        page.evaluate("api.openEditActionModal(0,true)")
        page.wait_for_selector(".rec-row")
        assert page.locator(".rec-row").count() > 0


def test_closing_a_choice_box_without_choosing_still_redraws(page):
    page.locator(".rec-row").nth(1).click()
    field(page, "interval").fill("5")
    unit = page.locator("#rec-edit-inspector select[data-field=unit]")
    unit.click()
    page.keyboard.press("Escape")
    page.locator("#action-edit-modal .modal-title").first.click()
    page.wait_for_function("api._recEdit.view.events[1].interval===5")
    field(page, "interval").fill("7")
    unit.click()
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    assert page.evaluate("[api._editingAction.action.intervals[1],api._recEdit.view.events[1].interval]") == [5, 5]


def test_holding_an_arrow_key_is_one_undo(page):
    page.locator(".rec-row").nth(1).click()
    page.keyboard.press("Delete")
    page.locator(".rec-row").nth(1).click()
    field(page, "x").focus()
    before = page.evaluate("api._recEdit.undo.length")
    for _ in range(12):
        page.keyboard.press("ArrowUp")
    assert page.evaluate("api._recEdit.undo.length") == before + 1
    page.keyboard.press("5")                               # 다른 키를 누르면 새로 시작한다
    page.keyboard.press("Tab")
    assert page.evaluate("api._recEdit.undo.length") == before + 2
    page.evaluate("api.recEditUndo();api.recEditUndo();api.recEditUndo()")
    assert count(page) == 5
