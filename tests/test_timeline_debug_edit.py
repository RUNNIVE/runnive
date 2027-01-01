# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""타임라인 편집 창을 실제 브라우저에서 눌러 본다(2026-12-24 디버깅에서 재현한 버그)."""
import re
from pathlib import Path

import pytest

from tests.test_record_timeline_browser import F, editor_url  # noqa: F401  (fixture)

HARNESS = """
window.api=Object.create(ApiClient.prototype);
window.esc=RecordReview.escHtml;
api.appState={opened_seq:1,cycles:[{actions:['demo']}],actions:{demo:{type:'record'}},macro_fingerprint:'before'};
api.appSettings={timeline_editor:true};
api.post=async()=>({status:'ok'});
api.get=async()=>api.appState;
api.undo=api.redo=()=>{};
api.stopEditorOverlay=async()=>{};
api.notify=async m=>{window.notice=m};
api.confirmDialog=async()=>false;
window.cuts=[];
api.recEditSplitAt=i=>{cuts.push(i)};
// 화면의 진짜 실행 취소 길: 타임라인이 놓친 키는 여기로 온다.
document.addEventListener('keydown',e=>{api._recEditHandlesUndoKey(e)});
window.show=action=>{
  const n=action.buttons.length,modal=document.querySelector('#action-edit-modal');
  action={type:'record',keys:Array(n).fill(''),durations:Array(n).fill(0),coords:action.buttons.map((_,i)=>[100+i*50,200+i*20]),
    intervals:Array(n).fill(1),interval_units:Array(n).fill('s'),...action};
  api._editingAction={action,actionId:'demo',recordEditContext:{opened_seq:1,macro_fingerprint:'before'}};
  modal.querySelector('.modal-content').classList.add('rec-edit-workspace');
  api._renderTypeSpecificUI(action);
  modal.style.display='flex';
};
window.times=()=>api._recEdit.view.events.map(e=>+e.t.toFixed(3));
window.chosen=()=>[...api._recEdit.view.selected].sort((a,b)=>a-b);
window.act=()=>api._editingAction.action;
window.at=(t,lane)=>{
  const c=document.querySelector('.nle-track canvas'),r=c.getBoundingClientRect(),zoom=Number(document.querySelector('.nle-bar input').value);
  const total=Math.max(.1,api._recEdit.view.events.at(-1).waitEnd),rows=document.querySelector('.practicing')?5:4;
  const scale=c.clientWidth*2**zoom/total,left=document.querySelector('.nle-scroll').scrollLeft;
  return [r.left+t*scale-left,r.top+c.clientHeight/rows*(lane+.5),scale,left/scale];
};
"""


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as pw:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        browser = pw.chromium.launch(executable_path=str(edge) if edge.exists() else None)
        yield browser
        browser.close()


@pytest.fixture
def ed(browser, editor_url):  # noqa: F811
    page = browser.new_page(viewport={"width": 1440, "height": 940})
    page.set_default_timeout(4500)
    page.route("**/*", lambda r: r.continue_() if r.request.url == editor_url else r.abort())
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(editor_url)
    page.add_style_tag(path=str(F / "style.css"))
    for name in ("record_review", "record_scenes", "record_practice", "record_scene_tools", "record_timeline"):
        page.add_script_tag(path=str(F / f"{name}.js"))
    main = (F / "main.js").read_text(encoding="utf8")
    page.add_script_tag(content=main[main.index("class ApiClient"):main.index("\nconst api = new ApiClient();")] + HARNESS)
    page.add_script_tag(content=main[main.index("const EDIT_MODAL_IDS ="):])
    page.evaluate("RecordScenes.mount=(...args)=>{if(args[5])window.adapter=args[5]}")
    editor = Editor(page)
    yield editor
    page.close()
    assert not errors, errors


class Editor:
    CLICKS = {"buttons": ["left"] * 6}

    def __init__(self, page):
        self.page, self.js = page, page.evaluate
        self.rows = page.locator(".nle-list button")
        self.side = page.locator(".nle-side")

    def show(self, action):
        self.js("a=>show(a)", action)
        self.page.wait_for_function("document.querySelector('.nle-track canvas')?.clientWidth>0")
        self.page.wait_for_timeout(60)

    def field(self, name):
        return self.side.get_by_label(name, exact=True)

    def tool(self, name):
        return self.page.locator(".nle-bar").get_by_role("button", name=name, exact=True)

    def press(self, t, lane=1, dx=0):
        x, y = self.js("([t,l])=>at(t,l)", [t, lane])[:2]
        self.page.mouse.click(x + dx, y)

    def drag(self, t, dx, lane=1, up=True):
        x, y = self.js("([t,l])=>at(t,l)", [t, lane])[:2]
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + dx, y, steps=4)
        if up:
            self.page.mouse.up()

    def focus(self):
        return self.js("document.activeElement.closest('label')?.innerText.split('\\n')[0]||document.activeElement.tagName")

    def verdict(self):
        return self.page.locator(".nle-verdict").inner_text()


def test_undo_keys_never_split_the_screen_from_the_recording(ed):
    """배속 칸·높이 막대·확대 막대에 초점이 있으면 자료만 되돌아가 화면의 다른 입력이 고쳐졌다."""
    ed.show(ed.CLICKS)
    for focus in (".nle-transport select", ".nle-grip", ".nle-bar input[type=range]"):
        ed.rows.nth(1).click()
        ed.page.keyboard.press("Delete")
        assert ed.rows.count() == 5
        ed.page.locator(focus).focus()
        ed.page.keyboard.press("Control+z")
        assert (ed.js("act().coords.length"), ed.rows.count()) == (6, 6), focus
        ed.page.keyboard.press("Control+y")
        assert (ed.js("act().coords.length"), ed.rows.count()) == (5, 5), focus
        ed.page.keyboard.press("Control+z")
    # 확대 막대에서도 지우기·재생은 먹고, 화살표는 막대를 움직인다.
    zoom = ed.page.locator(".nle-bar input[type=range]")
    zoom.focus()
    ed.page.keyboard.press("ArrowRight")
    assert float(zoom.input_value()) > 0
    ed.page.keyboard.press("Delete")
    assert ed.rows.count() == 5
    ed.js("api._recEditHandlesUndoKey({ctrlKey:true,key:'z',preventDefault(){}})||0")
    assert ed.js("act().coords.length") == ed.rows.count()


def test_undo_waits_while_a_question_is_open_and_redo_survives_the_list(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    ed.page.keyboard.press("Delete")
    ed.js("document.getElementById('common-modal').style.display='flex'")
    ed.js("api._recEdit.timelineHistory(false)")
    ed.page.keyboard.press("Control+z")
    assert ed.js("act().coords.length") == 5
    ed.js("document.getElementById('common-modal').style.display='none'")
    ed.page.keyboard.press("Control+z")
    assert ed.js("act().coords.length") == 6
    ed.page.get_by_role("button", name="목록 편집", exact=True).click()
    assert not ed.js("'timelineHistory' in api._recEdit")
    ed.page.get_by_role("button", name="타임라인 편집", exact=True).click()
    assert ed.tool("다시 실행").is_enabled()
    ed.page.keyboard.press("Control+y")
    assert ed.js("act().coords.length") == 5


def test_cut_lands_before_the_next_input(ed):
    """빈 대기를 누르면 앞 입력에서 잘리고, 드래그·키 뒤의 빈 대기는 거절됐다."""
    ed.show({"buttons": ["left", "drag", "drag_end", "left", "key_down", "key_up", "left"],
             "keys": ["", "", "", "", "a", "a", ""], "durations": [0, 1000, 0, 0, 0, 0, 0],
             "intervals": [5, 0, 9, 5, 2, 8, 3]})
    assert ed.js("times()") == [0, 5, 6, 15, 20, 22, 30]
    ed.js("api._recEditStepRef=()=>({cycleIndex:0,stepIndex:0})")
    # (누른 시각, 줄, 잘리는 입력): 빈 대기 / 드래그 뒤 / 키 뒤 / 드래그 도중의 다른 줄 / 블록 위
    for t, lane, want in ((2, 1, 1), (10, 1, 3), (10, 2, 3), (27, 2, 6), (20.5, 2, 4), (5.5, 1, 1), (15, 1, 3)):
        ed.tool("자르기").click()
        ed.press(t, lane)
        assert ed.js("cuts.pop()") == want, t
    ed.tool("자르기").click()
    ed.press(32)
    assert ed.js("cuts") == [] and "뒤에 입력이 없어" in ed.page.locator(".nle-bar small").inner_text()
    ed.rows.nth(2).click()                      # 목록 줄로도 자른다
    assert ed.js("cuts") == [3]


def test_typing_survives_the_redraw(ed):
    """값을 고치면 칸이 새로 만들어져 초점이 사라지고, 이어 누른 Delete가 입력을 지웠다."""
    ed.show(ed.CLICKS)
    ed.rows.nth(2).click()
    ed.field("X").fill("500")
    ed.page.keyboard.press("Tab")
    assert ed.focus() == "Y"
    ed.page.keyboard.press("Delete")
    ed.page.keyboard.type("222")
    ed.page.keyboard.press("Tab")
    assert ed.js("act().coords[2]") == [500, 222] and ed.rows.count() == 6
    ed.field("X").focus()
    for _ in range(3):
        ed.page.keyboard.press("ArrowUp")
    assert ed.js("act().coords[2][0]") == 503
    ed.page.locator(".nle-fields select").select_option("move")          # 버튼 → 종류로 이름이 바뀌는 칸
    ed.page.locator(".nle-fields select").focus()
    ed.page.keyboard.press("ArrowDown")
    assert ed.focus() == "종류" and ed.js("act().buttons[2]") == "scroll_up"


def test_first_click_after_typing_counts(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(2).click()
    ed.field("X").fill("500")
    ed.rows.nth(4).click()
    assert ed.js("[chosen(),act().coords[2][0]]") == [[4], 500]
    ed.field("X").fill("600")
    ed.page.locator(".nle-transport button").nth(1).click()
    assert ed.js("act().coords[4][0]") == 600
    assert ed.page.locator(".nle-transport button").nth(1).get_attribute("aria-label") == "일시정지"
    ed.page.keyboard.press("Space")
    # 앞 대기를 늘리면 블록이 밀린다 - 누른 블록이 골라져야 한다.
    ed.rows.nth(1).click()
    ed.field("앞 대기 (초)").fill("4")
    ed.press(3)
    assert ed.js("[chosen(),times()]") == [[3], [0, 4, 5, 6, 7, 8]]


def test_a_drag_ends_when_the_recording_changes_or_the_button_is_gone(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    ed.page.keyboard.press("Delete")
    ed.drag(4, 60, up=False)
    ed.page.keyboard.press("Control+z")
    ed.page.mouse.up()
    assert ed.js("times()") == [0, 1, 2, 3, 4, 5]
    ed.drag(4, 60, up=False)
    ed.page.keyboard.press("Delete")
    after = ed.js("times()")
    ed.page.mouse.up()
    assert ed.js("times()") == after
    # 단추를 뗀 신호를 놓친 뒤: 단추 없는 움직임이 오면 끌기를 그만둔다.
    ed.js("""()=>{
        const c=document.querySelector('.nle-track canvas'),[x,y]=at(2,1);
        const send=(type,dx,buttons)=>c.dispatchEvent(new PointerEvent(type,{clientX:x+dx,clientY:y,buttons,button:0,pointerId:1}));
        send('pointerdown',0,1);send('pointermove',50,1);send('pointermove',90,0);send('pointerup',90,0);
    }""")
    assert ed.js("times()") == after


def test_selection_stays_for_the_next_edit(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    ed.rows.nth(3).click(modifiers=["Control"])
    ed.field("앞 대기 (초)").fill("2")
    ed.page.keyboard.press("Tab")
    ed.field("앞 대기 (초)").fill("3")
    ed.page.keyboard.press("Tab")
    assert ed.js("[act().intervals.slice(0,4),chosen()]") == [[3, 1, 3, 1], [1, 3]]
    ed.drag(3, 23.2)
    assert ed.js("chosen()") == [1, 3]
    ed.press(ed.js("times()[1]"))                       # 고른 것 하나를 그냥 누르면 그것만
    assert ed.js("chosen()") == [1]
    assert ed.page.locator(".nle-readout").inner_text().startswith(f"{ed.js('times()[1]'):g}초")
    # Ctrl로 뺀 입력에 다음 값이 들어가지 않는다.
    ed.rows.nth(4).click(modifiers=["Control"])
    ed.rows.nth(4).click(modifiers=["Control"])
    for name, value in (("X", "777"), ("Y", "888")):
        ed.field(name).fill(value)
        ed.page.keyboard.press("Tab")
    assert ed.js("[act().coords[1],act().coords[4]]") == [[777, 888], [300, 280]]
    ed.rows.nth(1).click()
    ed.rows.nth(5).click(modifiers=["Shift"])
    ed.rows.nth(3).click(modifiers=["Shift"])
    assert ed.js("chosen()") == [1, 2, 3]


def test_snap_and_press_take_the_nearest(ed):
    ed.show({"buttons": ["left", "left", "left"], "intervals": [4.27, 4, 2]})
    ed.page.locator(".nle-bar input[type=range]").evaluate("e=>{e.value=5;e.dispatchEvent(new Event('input'))}")
    ed.js("document.querySelector('.nle-scroll').scrollLeft=at(4,1)[2]*4")
    ed.page.wait_for_timeout(60)
    scale = ed.js("at(0,1)[2]")
    ed.drag(4.27, -40)
    assert abs(ed.js("times()[1]") - (4.27 - 40 / scale)) < .002        # 가까운 눈금이 없으면 끈 만큼만
    # 넓은 블록의 오른쪽 끝을 누르면 바로 뒤 블록이 아니라 그 블록이다.
    ed.show({"buttons": ["left", "key_tap", "key_tap"], "keys": ["", "a", "b"], "durations": [0, 300, 300], "intervals": [1, .03, 8]})
    scale = ed.js("at(0,1)[2]")
    assert .03 * scale < 7
    ed.press(1.3, 2, dx=-2)
    assert ed.js("chosen()") == [1]


def test_hold_field_means_seconds_on_screen(ed):
    """배속이 있으면 목록은 0.5초인데 칸은 1이었고, 키는 뒤 대기보다 길게 적으면 말없이 줄었다."""
    ed.show({"buttons": ["left", "left", "key_down", "key_up", "left"], "keys": ["", "", "a", "a", ""],
             "durations": [0, 1000, 0, 0, 0], "playback_speed": 2})
    ed.rows.nth(1).click()
    assert ed.field("누름 시간 (초)").input_value() == "0.5"
    ed.field("누름 시간 (초)").fill("0.8")
    ed.page.keyboard.press("Tab")
    assert ed.js("act().durations[1]") == 1600 and "0.8초" in ed.rows.nth(1).inner_text()
    ed.rows.nth(2).click()
    ed.field("누름 시간 (초)").fill("3")
    ed.page.keyboard.press("Tab")
    assert ed.field("누름 시간 (초)").input_value() == "3"
    down, up, after = ed.js("times().slice(2)")
    assert round(up - down, 3) == 3 and after == up
    # 마지막 키와 마지막 블록은 뒤에 지킬 입력이 없다.
    ed.show({"buttons": ["left", "key_down", "key_up"], "keys": ["", "a", "a"], "intervals": [2, .2, 1]})
    ed.rows.nth(1).click()
    ed.field("누름 시간 (초)").fill("5")
    ed.page.keyboard.press("Tab")
    assert ed.js("[times(),act().intervals]") == [[0, 2, 7], [2, 5, 1]]
    ed.show({"buttons": ["drag", "drag_end"], "durations": [15000, 0]})
    assert ed.field("누름 시간 (초)").input_value() == "10"
    ed.field("누름 시간 (초)").fill("20")
    ed.page.keyboard.press("Tab")
    assert ed.js("act().durations[0]") == 10000 and ed.field("누름 시간 (초)").input_value() == "10"


PHOTOS = """()=>{const events=api._recEdit.view.events,speed=api._recEditPlaybackOptions().speed;
  adapter.ready({marks:events.map((_,i)=>i),times:events.map(e=>e.t*speed*1000),count:0,shots:[],seek(...a){(window.seeks??=[]).push(a)},suspend(){},resume(){}});
  adapter.show();}"""


def test_rehearsal_judges_the_whole_row(ed):
    drag = {"buttons": ["left", "drag", "drag_end", "left", "left"], "durations": [0, 500, 0, 0, 0]}
    ed.show(dict(drag, playback_speed=2))
    ed.js(PHOTOS)
    ed.tool("리허설").click()
    ed.page.locator(".nle-transport button").nth(1).click()
    for row in range(4):                                # 손대지 않은 2배속 녹화
        ed.rows.nth(row).click()
        assert "모의 확인됨" in ed.verdict(), row
    ed.show(drag)
    ed.js(PHOTOS)
    ed.rows.nth(1).click()
    ed.field("끝 X").fill("900")
    ed.page.keyboard.press("Tab")
    ed.tool("리허설").click()
    ed.page.wait_for_function("document.querySelector('.nle-verdict').dataset.state==='error'")
    ed.rows.nth(1).click()
    assert "모의 실패" in ed.verdict()
    ed.page.locator(".nle-practice").get_by_role("button", name="여기까지").click()
    assert "모의 실패" in ed.verdict()


def test_first_difference_skips_missing_photos(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(3).click()
    ed.field("X").fill("900")
    ed.page.keyboard.press("Tab")
    ed.tool("리허설").click()
    ed.page.locator(".nle-practice").get_by_role("button", name="첫 차이").click()
    assert ed.js("chosen()") == [3] and "녹화와 다른 곳" in ed.verdict()


def test_omit_toggles_what_is_chosen_and_follows_the_input(ed):
    ed.show(ed.CLICKS)
    ed.tool("리허설").click()
    ed.rows.nth(1).click()
    ed.rows.nth(3).click(modifiers=["Control"])
    omit = ed.page.locator(".nle-practice .btn[aria-pressed]").first
    omit.click()
    assert omit.get_attribute("title") == "다시 추가" and ed.js("chosen()") == [1, 3]
    skipped = "()=>[...Array(6).keys()].filter(i=>{document.querySelectorAll('.nle-list button')[i].click();return document.querySelector('.nle-verdict').innerText.includes('실행 제외')})"
    assert ed.js(skipped) == [1, 3]
    ed.rows.nth(0).click()
    ed.page.keyboard.press("Delete")
    assert ed.js("()=>[...Array(5).keys()].filter(i=>{document.querySelectorAll('.nle-list button')[i].click();return document.querySelector('.nle-verdict').innerText.includes('실행 제외')})") == [0, 2]
    ed.page.keyboard.press("Control+z")
    ed.rows.nth(1).click()
    omit.click()
    omit.click()
    omit.click()
    assert ed.js(skipped) == [3]


def test_playback_waits_for_typing_and_does_not_jump(ed):
    ed.show(ed.CLICKS)
    ed.rows.first.click()
    ed.page.keyboard.press("Space")                     # 마우스로 고른 줄에 초점이 남아도 재생된다
    play = ed.page.locator(".nle-transport button").nth(1)
    assert play.get_attribute("aria-label") == "일시정지"
    ed.field("X").click()
    assert play.get_attribute("aria-label") == "재생"
    # 화면 갱신이 3초 멈췄다 온 것처럼 만든다.
    ed.js("()=>{window.requestAnimationFrame=fn=>{window.tick=fn;return 1}}")
    ed.rows.first.click()
    ed.page.keyboard.press("Space")
    ed.js("tick(performance.now()+3000)")
    assert float(re.match(r"[\d.]+", ed.page.locator(".nle-readout").inner_text())[0]) < .5


def test_space_presses_a_button_reached_by_keyboard(ed):
    ed.show(ed.CLICKS)
    play = ed.page.locator(".nle-transport button").nth(1)
    ed.tool("선택").focus()
    ed.page.keyboard.press("Tab")
    assert ed.focus() == "BUTTON"
    ed.page.keyboard.press("Space")
    assert ed.tool("자르기").get_attribute("aria-pressed") == "true"
    assert play.get_attribute("aria-label") == "재생"
    # 마우스로 누른 도구 단추에 초점이 남아도 Space는 재생이다. 몇 번을 눌러도 같다.
    ed.tool("선택").click()
    for want in ("일시정지", "재생", "일시정지"):
        ed.page.keyboard.press("Space")
        assert play.get_attribute("aria-label") == want
    ed.page.keyboard.press("Space")
    ed.page.locator(".nle-split button").last.click()
    ed.page.keyboard.press("Tab")
    ed.page.keyboard.press("Space")
    assert "빈 구간 제거" in ed.page.locator(".nle-split button").last.get_attribute("title")


def test_hole_inside_a_held_key_and_ime_key_name(ed):
    ed.show({"buttons": ["left", "key_down", "left", "key_up", "left"], "keys": ["", "shift", "", "shift", ""]})
    ed.rows.nth(2).click()
    ed.page.keyboard.press("Delete")
    ed.rows.nth(1).click()
    assert ed.side.get_by_text("삭제한 위치", exact=True).is_visible()
    x, y, *_ = ed.js("at(times()[2],0)")
    assert ed.js("""([x,y])=>{const c=document.querySelector('.nle-track canvas'),r=c.getBoundingClientRect();
        const pixel=x=>[...c.getContext('2d').getImageData(x-r.left,c.clientHeight*.95,1,1).data].join();
        return pixel(x+5)!==pixel(x+40)}""", [x, y])
    ed.side.get_by_role("button", name="괜찮음").click()
    assert not ed.js("api._recEditActiveHoleCount()")
    ed.show({"buttons": ["left", "key_tap", "left"], "keys": ["", "right alt", ""], "keyboard_layout": "0412"})
    assert "한/영" in ed.rows.nth(1).inner_text()


def test_missing_photo_text_and_reopen(ed):
    ed.show(ed.CLICKS)
    ed.js(PHOTOS)
    ed.js("adapter.strip([document.createElement('canvas')])")
    ed.rows.nth(2).click()
    ed.js("adapter.missing('선택한 화면 밖')")
    note = ed.page.locator(".nle-stage").get_by_text("선택한 화면 밖")
    assert note.is_visible() and ed.js("document.querySelector('.nle-track canvas').dataset.samples") == "1"
    ed.js("window.seeks=[];adapter.reopened()")
    assert ed.js("seeks") == [[2, None]]
    ed.js("adapter.show()")
    assert not note.count()
    ed.js("adapter.missing('선택한 화면 밖');adapter.clear()")
    assert not note.count()


def test_hidden_list_rests_and_styles_are_read_once(ed):
    ed.show(ed.CLICKS)
    ed.js("""()=>{
        const view=api._recEdit.view;window.log=[];
        view.pause=()=>log.push('pause');view.resume=()=>log.push('resume');
    }""")
    ed.page.get_by_role("button", name="목록 편집", exact=True).click()
    ed.page.get_by_role("button", name="타임라인 편집", exact=True).click()
    assert ed.js("log") == ["resume", "pause"]
    ed.js("()=>{const real=getComputedStyle;window.reads=0;window.getComputedStyle=(...a)=>{reads++;return real(...a)}}")
    for row in (1, 3, 5):
        ed.rows.nth(row).click()
    assert ed.js("reads") == 0


def test_windows_dark_mode_and_view_time(ed):
    dot = """()=>{const c=document.querySelector('.nle-track canvas'),r=c.getBoundingClientRect(),[x,y]=at(2,3);
        return [...c.getContext('2d').getImageData(Math.round(x-r.left),Math.round(y-r.top),1,1).data].slice(0,3)}"""
    ed.show({"buttons": ["left", "left", "move", "left"]})
    ed.js("document.documentElement.dataset.theme='dark'")
    ed.page.wait_for_timeout(80)
    dark = ed.js(dot)
    ed.js("document.documentElement.dataset.theme='system'")
    ed.page.wait_for_timeout(80)
    light = ed.js(dot)
    ed.page.emulate_media(color_scheme="dark")          # 편집 창을 연 채 Windows 화면 모드가 바뀐다
    ed.page.wait_for_timeout(80)
    assert min(light) > max(dark) and max(abs(a - b) for a, b in zip(ed.js(dot), dark)) < 4
    # 확대한 채 창 크기를 바꾸거나 줄 이름을 펼쳐도 보던 시각이 그대로다.
    ed.show({"buttons": ["left"] * 30, "intervals": [2] * 30})
    ed.page.locator(".nle-bar input[type=range]").evaluate("e=>{e.value=4;e.dispatchEvent(new Event('input'))}")
    ed.js("document.querySelector('.nle-scroll').scrollLeft=at(28,1)[2]*28")
    ed.page.wait_for_timeout(60)
    ed.page.set_viewport_size({"width": 1000, "height": 940})
    ed.page.wait_for_timeout(120)
    assert abs(ed.js("at(0,1)[3]") - 28) < .1
    ed.page.locator(".nle-labels button").click()
    ed.page.wait_for_timeout(120)
    assert abs(ed.js("at(0,1)[3]") - 28) < .1


def test_fields_show_whole_letters_and_ignore_non_numbers(ed):
    ed.show({"buttons": ["scroll_down", "left"], "coords": [[None, 200], None]})
    room = ed.page.locator(".nle-fields select").evaluate("""e=>{const s=getComputedStyle(e);
        return e.clientHeight-parseFloat(s.paddingTop)-parseFloat(s.paddingBottom)-parseFloat(s.fontSize)*1.4}""")
    assert room >= 0
    x = ed.field("X")
    x.focus()
    ed.page.keyboard.type("abc")
    ed.page.keyboard.press("Tab")
    assert ed.js("act().coords[0]") == [None, 200] and not ed.js("api._recEditDirty()")
    ed.rows.nth(1).click()
    ed.field("X").fill("30")
    ed.page.keyboard.press("Tab")
    assert ed.js("act().coords[1][0]") == 30


def test_moved_click_says_its_picture_is_off(ed):
    ed.show({"buttons": ["left", "left"], "click_snaps": {"p": "aGVsbG8="}, "click_snap_slots": [None, "p"]})
    ed.js("window.linked='p';api._recClickPicture=i=>i===1?linked:null")
    label = ed.page.locator(".nle-fields label", has_text="클릭 확인 이미지")
    ed.rows.nth(1).click()
    assert "연결됨" in label.inner_text()
    ed.js("window.linked=null")
    ed.field("X").fill("700")
    ed.page.keyboard.press("Tab")
    assert "위치를 변경해 확인하지 않음" in label.inner_text() and not ed.page.locator(".nle-fields img").count()
    ed.rows.nth(0).click()
    assert "없음" in label.inner_text()


# ── 2차(2026-12-25): 1차 고침이 새로 만든 것 ──────────────────────────────

def test_arrows_after_choosing_a_type_go_to_the_next_input(ed):
    """종류를 바꾼 뒤 →를 누르면 다음 입력으로 가지 않고 종류가 또 바뀌었다."""
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    kind = ed.page.locator(".nle-fields select")
    kind.focus()
    kind.select_option("right")
    ed.page.keyboard.press("ArrowRight")
    assert ed.js("[act().buttons,chosen()]") == [["left", "right", "left", "left", "left", "left"], [2]]
    ed.page.keyboard.press("ArrowLeft")
    assert ed.js("chosen()") == [1]
    speed = ed.page.locator(".nle-transport select")        # 미리보기 배속 칸의 화살표는 배속이다
    speed.focus()
    ed.page.keyboard.press("ArrowRight")
    assert speed.input_value() == "1.5" and ed.js("chosen()") == [1]


def test_moving_the_last_input_back_and_forth_leaves_no_wait_behind(ed):
    ed.show({"buttons": ["left"] * 4, "intervals": [2, 2, 2, 1]})
    before = ed.js("act().intervals")
    for _ in range(2):
        for want in (5, 6):
            t, scale = ed.js("[times()[3],at(0,1)[2]]")
            ed.drag(t, (want - t) * scale)
            assert ed.js("times()[3]") == want
    assert ed.js("act().intervals") == before
    ed.show({"buttons": ["left", "key_down", "key_up"], "keys": ["", "a", "a"], "intervals": [2, .2, 1]})
    ed.rows.nth(1).click()
    for value in ("5", "0.2", "5", "0.2"):
        ed.field("누름 시간 (초)").fill(value)
        ed.page.keyboard.press("Tab")
    assert ed.js("act().intervals") == [2, .2, 1]


def test_arrow_steps_are_one_undo_and_undo_works_inside_the_box(ed):
    """↑ 한 번마다 되돌리기 하나를 써서 앞의 편집 기록을 밀어내고, 그 칸에서는 Ctrl+Z가 안 먹었다."""
    ed.show(ed.CLICKS)
    ed.rows.nth(3).click()
    ed.page.keyboard.press("Delete")
    ed.rows.nth(1).click()
    x = ed.field("X")
    x.focus()
    for _ in range(210):
        ed.page.keyboard.down("ArrowUp")
    ed.page.keyboard.up("ArrowUp")
    ed.page.keyboard.press("ArrowDown")
    assert ed.js("[act().coords[1][0],api._recEdit.undo.length]") == [359, 2]
    ed.page.keyboard.press("Control+z")
    assert ed.js("act().coords[1][0]") == 150 and x.input_value() == "150" and ed.focus() == "X"
    ed.page.keyboard.press("Control+y")
    assert ed.js("act().coords[1][0]") == 359 and x.input_value() == "359"
    # 되돌린 뒤 이어 고친 것과, 다른 칸·다른 입력에서 고친 것은 따로 되돌아간다.
    ed.page.keyboard.press("ArrowUp")
    ed.page.keyboard.press("Tab")
    ed.page.keyboard.press("ArrowUp")
    ed.rows.nth(2).click()
    ed.field("Y").focus()
    ed.page.keyboard.press("ArrowUp")
    assert ed.js("[act().coords[1],act().coords[2],api._recEdit.undo.length]") == [[360, 221], [200, 241], 5]
    # 손으로 친 값은 ↑↓와 섞여도 따로 센다.
    ed.page.keyboard.press("Control+a")
    ed.page.keyboard.type("500")
    ed.page.keyboard.press("Tab")
    assert ed.js("[act().coords[2][1],api._recEdit.undo.length]") == [500, 6]
    ed.js("()=>{while(api._recEdit.undo.length)api._recEdit.timelineHistory(false)}")
    assert ed.js("[act().coords.length,api._recEditDirty()]") == [6, False]


def test_undo_in_a_box_takes_back_unapplied_letters_first(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    x = ed.field("X")
    x.fill("500")
    ed.page.keyboard.press("Tab")
    x.click()
    ed.page.keyboard.press("Control+a")
    ed.page.keyboard.type("77")
    ed.page.keyboard.press("Control+z")
    assert ed.js("act().coords[1][0]") == 500 and x.input_value() != "77"
    for _ in range(5):                                  # 글자가 다 돌아오면 그때부터 편집을 되돌린다
        if ed.js("act().coords[1][0]") == 150:
            break
        ed.page.keyboard.press("Control+z")
    assert ed.js("[act().coords[1][0],api._recEdit.undo.length]") == [150, 0] and x.input_value() == "150"
    ed.page.keyboard.type("-")                          # 숫자가 안 된 글자도 아직 적용 안 한 글자다
    ed.page.keyboard.press("Control+y")
    assert ed.js("act().coords[1][0]") == 150


def test_a_held_arrow_never_merges_the_next_edit(ed):
    """↑를 누른 채 →로 넘어가 칸이 사라져도, 다음 편집은 제 되돌리기를 쓴다."""
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    ed.page.locator(".nle-fields select").focus()
    ed.page.keyboard.down("ArrowDown")
    ed.page.keyboard.press("ArrowRight")
    ed.page.keyboard.up("ArrowDown")
    ed.drag(4, 40)
    assert ed.js("api._recEdit.undo.length") == 2


def test_typed_letters_never_come_back_in_another_input(ed):
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    ed.field("X").click()
    ed.page.keyboard.press("Control+a")
    ed.page.keyboard.type("250")
    ed.rows.nth(3).click()                              # X가 원래 250인 입력
    ed.field("X").click()
    ed.page.keyboard.press("Control+z")
    ed.page.keyboard.press("Tab")
    assert ed.js("act().coords[3][0]") == 250


def test_cut_takes_the_input_nearest_to_the_press(ed):
    """촘촘한 긴 녹화에서 7px이 몇 초가 되어 누른 곳보다 열 개 넘게 앞에서 잘렸다."""
    ed.js("api._recEditStepRef=()=>({cycleIndex:0,stepIndex:0})")
    for n, wait, lane, want in ((3000, .2, 1, 1500), (600, 1, 2, 300)):
        ed.show({"buttons": ["left"] * n, "intervals": [wait] * n})
        ed.tool("자르기").click()
        x, y, scale = ed.js("([t,l])=>at(t,l)", [300, lane])[:3]
        ed.page.mouse.click(x, y)
        assert abs(ed.js("cuts.pop()") - want) <= 1 / scale / wait + 1, n
    # 7px 밖의 빈 곳은 다음 입력, 안이면 가까운 쪽이다.
    ed.show(ed.CLICKS)
    for dx, want in ((-5, 3), (5, 3), (20, 4)):
        ed.tool("자르기").click()
        ed.press(3, 2, dx=dx)
        assert ed.js("cuts.pop()") == want, dx


def test_cut_says_why_it_refuses(ed):
    ed.show({"buttons": ["left", "key_down", "left", "key_up", "left"], "keys": ["", "shift", "", "shift", ""]})
    why = ed.page.locator(".nle-bar > small")
    ed.tool("자르기").click()
    ed.rows.nth(0).click()
    assert "맨 앞" in why.inner_text()
    ed.rows.nth(2).click()
    assert "키를 누른 채" in why.inner_text()
    ed.js("api.appState.cycles=[{actions:['demo']},{actions:['demo']}]")
    ed.rows.nth(3).click()
    assert "한 번만 있을 때" in why.inner_text() and ed.js("cuts") == []
    ed.js("api.appState.cycles=[{actions:['demo']}]")
    ed.rows.nth(3).click()
    assert ed.js("cuts") == [4]


def test_long_repeating_key_edits_quickly_and_shortens(ed):
    n = 6000
    ed.show({"buttons": ["left"] + ["key_down"] * n + ["key_up", "left"], "keys": [""] + ["a"] * (n + 1) + [""],
             "intervals": [1] + [.03] * n + [1, 1]})
    ed.rows.nth(1).click()
    spent = ed.js("""()=>{const box=[...document.querySelectorAll('.nle-fields label')].find(l=>l.innerText.startsWith('앞 대기')).querySelector('input');
        const t=performance.now();box.value='2';box.onchange({target:box});return performance.now()-t}""")
    assert spent < 1000 and ed.js("chosen().length") == n + 1
    # 자동 반복이 든 키도 적은 만큼 줄고, 뒤 입력은 제자리다. 사이에 낀 입력은 옮기지 않는다.
    ed.show({"buttons": ["left"] + ["key_down"] * 60 + ["key_up", "left"], "keys": [""] + ["a"] * 61 + [""],
             "intervals": [1, .5] + [.03] * 59 + [1, 1], "playback_speed": 2})
    after = ed.js("times().at(-1)")
    ed.rows.nth(1).click()
    ed.field("누름 시간 (초)").fill("0.4")
    ed.page.keyboard.press("Tab")
    assert ed.field("누름 시간 (초)").input_value() == "0.4" and ed.js("times().at(-1)") == after
    ed.show({"buttons": ["key_down", "left", "key_down", "key_up", "left"], "keys": ["a", "", "a", "a", ""]})
    ed.rows.nth(0).click()
    ed.field("누름 시간 (초)").fill("0.5")
    ed.page.keyboard.press("Tab")
    assert ed.js("times()") == [0, 1, 2, 2, 4]


def test_rehearsal_clears_the_photo_of_an_input_without_one(ed):
    """리허설 중에는 사진 없는 입력을 골라도 앞 입력의 사진이 남고, 그 위에 클릭 표시가 찍혔다."""
    ed.show(ed.CLICKS)
    ed.js(PHOTOS.replace("marks:events.map((_,i)=>i)", "marks:events.map((_,i)=>i===2?'unknown':i)"))
    ed.tool("리허설").click()
    ed.page.locator(".nle-practice").get_by_role("button", name="여기까지").click()
    ed.js("seeks.length=0")
    ed.rows.nth(1).click()
    ed.rows.nth(2).click()
    assert ed.js("seeks") == [[1, None], [2, None]]


def test_one_step_more_goes_to_the_next_row(ed):
    """키·드래그 줄에서 첫 번째는 같은 줄의 뗌으로만 갔다."""
    ed.show({"buttons": ["left", "drag", "drag_end", "key_down", "key_up", "left"], "keys": ["", "", "", "a", "a", ""],
             "durations": [0, 500, 0, 0, 0, 0]})
    ed.tool("리허설").click()
    more = ed.page.locator(".nle-practice").get_by_role("button", name="한 단계 더")
    ed.rows.nth(1).click()
    seen = []
    for _ in range(3):
        more.click()
        seen.append(ed.js("chosen()"))
    assert seen == [[3, 4], [5], [5]]


def test_the_list_shows_what_playing_or_pressing_time_left_chosen(ed):
    """여러 개를 고르고 재생하거나 시간줄을 누르면 하나만 남는데, 목록·속성은 계속 '3개 고름'이라 값 고치기가 셋에 들어갔다."""
    shown = """()=>[chosen(),[...document.querySelectorAll('.nle-list button[aria-pressed=true]')].map(b=>+b.dataset.key),
        document.querySelector('.nle-side .nle-caption small').textContent.includes('개 선택함')]"""
    for how in ("press", "play"):
        ed.show({"buttons": ["left"] * 5})
        ed.rows.nth(1).click()
        ed.rows.nth(3).click(modifiers=["Shift"])
        assert ed.js(shown) == [[1, 2, 3], [1, 2, 3], True]
        if how == "press":
            ed.press(3.3, 0)
        else:
            ed.page.keyboard.press("Space")
            ed.page.wait_for_timeout(60)
            ed.page.keyboard.press("Space")
        assert ed.js(shown) == [[3], [3], False], how
        ed.field("앞 대기 (초)").fill("4")
        ed.page.keyboard.press("Tab")
        assert ed.js("act().intervals") == [1, 1, 4, 1, 1], how
    # 재생은 같은 입력에 머무는 동안 목록을 다시 그리지 않는다.
    ed.show({"buttons": ["left"] * 3, "intervals": [30, 1, 1]})
    ed.js("""()=>{window.drawn=0;window.requestAnimationFrame=fn=>{window.tick=fn;return 1};
        new MutationObserver(()=>drawn++).observe(document.querySelector('.nle-list'),{childList:true,subtree:true});}""")
    ed.rows.nth(0).click()
    ed.page.keyboard.press("Space")
    ed.js("()=>{window.drawn=0;let now=performance.now();for(let i=0;i<30;i++)tick(now+=16)}")
    ed.page.wait_for_timeout(30)
    assert ed.js("drawn") == 0 and not ed.page.locator(".nle-readout").inner_text().startswith("0초")


def test_shortening_a_hold_around_another_input_says_where_it_stopped(ed):
    ed.show({"buttons": ["key_down", "left", "key_up", "left"], "keys": ["shift", "", "shift", ""]})
    ed.js("()=>{window.said=[];api.showToast=m=>said.push(m)}")
    ed.rows.nth(0).click()
    hold = ed.field("누름 시간 (초)")
    for value, notes in (("1.5", 0), ("1", 0), ("0.3", 1)):
        hold.fill(value)
        ed.page.keyboard.press("Tab")
        assert ed.js("said.length") == notes, value
    assert hold.input_value() == "1" and ed.js("times()[1]") == 1


REOPEN = """({seq,...rest})=>{window.notice='';const now={...api.appState,...rest,opened_seq:seq};api.get=async()=>now;api.appState=now}"""


@pytest.mark.parametrize("timeline", (True, False))
def test_minimized_edit_survives_undo_and_redo_of_opening(ed, timeline):
    """매크로를 연 것까지 실행 취소했다가 다시 실행하면 내용은 같은데 연 번호만 달라 편집을 버려야 했다."""
    ed.js("()=>{window.mounts=[];RecordScenes.mount=(...a)=>{mounts.push([a[0],a[1].seq]);if(a[5])window.adapter=a[5]}}")
    ed.js("Object.assign(api.appState,{opened_file:'m2.json',conditions:[]})")
    ed.show(ed.CLICKS)
    ed.js("api._editingAction.windowContext={action_id:'demo',opened_seq:1}")
    ed.rows.nth(1).click()
    ed.page.keyboard.press("Delete")
    if not timeline:
        ed.page.get_by_role("button", name="목록 편집", exact=True).click()
    bar = ed.page.locator(".rec-minibar")
    reopen = bar.get_by_role("button", name="다시 열기")
    ed.page.get_by_role("button", name="최소화", exact=True).click()
    same = {"opened_file": "m2.json", "macro_fingerprint": "before"}
    state = ed.js("api.appState.actions")
    # 하나라도 다르면 다른 매크로다: 이름만 다른 똑같은 파일 / 지문 / 녹화 내용 / 앞 매크로 / 어느 파일인지 모름
    for other in (dict(same, opened_file="copy.json"), dict(same, macro_fingerprint="other"),
                  dict(same, actions={"demo": {"type": "record", "name": "다른 녹화"}}),
                  dict(same, actions={}), dict(same, opened_file=None)):
        ed.js(REOPEN, {"seq": 3, "actions": state, **other})
        reopen.click()
        ed.page.wait_for_function("notice.includes('이어갈 수 없')")
        assert bar.is_visible() and ed.js("api._editingAction.recordEditContext.opened_seq") == 1, other
    ed.js("mounts.length=0")
    ed.js(REOPEN, {"seq": 4, "actions": state, **same})
    reopen.click()
    bar.wait_for(state="hidden")
    assert ed.js("[notice,act().coords.length,api._recEditDirty()]") == ["", 5, True]
    # 저장·장면은 새 번호로 묻는다. 옛 번호면 서버가 거절한다.
    assert ed.js("[api._editingAction.recordEditContext,api._editingAction.windowContext.opened_seq]") == [
        {"opened_seq": 4, "macro_fingerprint": "before"}, 4]
    assert ed.js("mounts") == [["nle-media" if timeline else "scene-editor", 4]]


def test_list_undo_and_timeline_redo_walk_the_same_steps(ed):
    """타임라인에서 되돌리고 목록에서 또 되돌린 뒤 다시 실행하면 한 단계를 건너뛰었다."""
    ed.show(ed.CLICKS)
    ed.rows.nth(1).click()
    for value in ("11", "22", "33"):
        ed.field("X").fill(value)
        ed.page.keyboard.press("Tab")
    x = "act().coords[1][0]"
    ed.js("document.activeElement.blur()")
    ed.page.keyboard.press("Control+z")
    ed.page.get_by_role("button", name="목록 편집", exact=True).click()
    ed.js("api.recEditUndo()")
    ed.page.get_by_role("button", name="타임라인 편집", exact=True).click()
    assert ed.js(x) == 11
    seen = []
    for key in ("y", "y", "y", "z", "z", "z", "y"):
        ed.page.keyboard.press("Control+" + key)
        seen.append(ed.js(x))
    assert seen == [22, 33, 33, 22, 11, 150, 11]


@pytest.mark.parametrize("size", ((900, 500), (853, 480)))
def test_input_timeline_leaves_room_for_the_list_in_a_low_window(ed, size):
    """검토 창에서 입력 타임라인을 펼치면 낮은 창에서 목록이 7px만 남아 '제외'를 누를 수 없었다."""
    ed.page.set_viewport_size(dict(zip(("width", "height"), size)))
    ed.js("""()=>{
        document.getElementById('record-preview-modal').style.display='flex';
        document.querySelector('#rec-preview-timeline .rec-time-body').innerHTML='<p class="rec-time-caption">입력 시각</p><div class="rec-time-list">'
            +'<button class="rec-time-slot"><span>#1 클릭</span><span class="rec-time-track"></span></button>'.repeat(40)+'</div>';
        document.getElementById('rec-preview-timeline').open=true;
    }""")
    assert ed.js("document.getElementById('record-preview-list').getBoundingClientRect().height") >= 80
    assert ed.js("document.querySelector('.rec-time-list').clientHeight") >= 56
