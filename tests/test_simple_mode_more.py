# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""간단 모드 넓히기(2026-11-08 처음 쓰는 사람 시험: '매일 9시에 메모장을 열어 적기'를 간단 모드로 못 만들었다).

지키는 것:
  - 전체 반복(멈출 때까지·여러 번)을 켜도 간단 모드가 잠기지 않는다(예전엔 잠겼다) - 화면의 '반복'에서 고른다
  - 반복 고르개가 고른 값을 전체 반복으로 보낸다(한 번 = 1회, 정한 횟수는 2회 이상, 시간 지정은 보이기만)
  - ••• 에 프로그램 실행·기다리기, 조건 고르개에 ⏰ 정한 시각까지 - 설정에서 감춘 시간 조건도 그 입구로는 열린다
  - 도움말에 적혀 있다
"""
import os
import subprocess

from backend import simple_mode
from tests.test_simple_mode import FakeEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def _ready_engine():
    engine = FakeEngine()
    simple_mode.prepare_flow(engine)
    return engine


def test_전체_반복을_켜도_잠기지_않는다():
    for mode, count in (("infinite", 1), ("count", 5), ("duration", 1)):
        engine = _ready_engine()
        engine.global_loop_mode = mode
        engine.global_loop_count = count
        info = simple_mode.inspect_engine(engine)
        assert info["compatible"], (mode, info["reasons"])


def test_새_매크로는_여전히_한_번으로_시작한다():
    engine = FakeEngine()
    assert engine.global_loop_mode == "infinite"
    simple_mode.prepare_flow(engine)
    assert (engine.global_loop_mode, engine.global_loop_count) == ("count", 1)


def _run_js(body, folder):
    start = JS.index("const HTML_ESCAPE_MAP")
    end = JS.index("\nconst api = new ApiClient();")
    script = r"""
const vm = require('vm');
const els = {};
const mk = id => (els[id] = els[id] || { id, value: '', hidden: false, disabled: false, focus() {},
    querySelector: sel => sel.includes('duration') ? (els.durOpt = els.durOpt || { hidden: true }) : null });
const ctx = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {},
    document: { getElementById: mk, querySelector: () => null, querySelectorAll: () => [], activeElement: null } });
vm.runInContext(require('fs').readFileSync(process.argv[1], 'utf8') + '\nthis.ApiClient = ApiClient;', ctx);
const d = Object.create(ctx.ApiClient.prototype);
const posts = [];
d.post = async (url, body) => { posts.push([url, JSON.parse(JSON.stringify(body))]); return { status: 'success' }; };
d._requestSucceeded = r => r && r.status === 'success';
(async () => {
""" + body + r"""
})().catch(e => { console.error(e); process.exit(1); });
"""
    src = str(folder / "_simple_more_src.js")
    with open(src, "w", encoding="utf-8") as f:
        f.write(JS[start:end])
    try:
        out = subprocess.run(["node", "-e", script, src], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60)
    finally:
        os.remove(src)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_반복_고르개(tmp_path):
    out = _run_js(r"""
const show = gs => { d.renderSimpleRepeat({ global_settings: gs }, false);
    return [els['simple-repeat-mode'].value, els['simple-repeat-count-wrap'].hidden, els['simple-repeat-count'].value, els.durOpt ? els.durOpt.hidden : null].join(','); };
console.log(show({ loop_mode: 'count', loop_count: 1 }));
console.log(show({ loop_mode: 'count', loop_count: 4 }));
console.log(show({ loop_mode: 'infinite', loop_count: 1 }));
console.log(show({ loop_mode: 'duration', loop_count: 1 }));
for (const [mode, n] of [['once', ''], ['count', '7'], ['count', '1'], ['infinite', ''], ['duration', '']]) {
    els['simple-repeat-mode'].value = mode; els['simple-repeat-count'].value = n; els['simple-repeat-count-wrap'].hidden = false;
    await d.simpleSetRepeat();
}
console.log(JSON.stringify(posts));
""", tmp_path)
    lines = out.splitlines()
    assert lines[0].startswith("once,true")
    assert lines[1] == "count,false,4,true"
    assert lines[2].startswith("infinite,true")
    assert lines[3].startswith("duration,true") and lines[3].endswith(",false"), "시간 지정이 보이지 않는다"
    assert lines[4] == ('[["settings/global",{"loop_mode":"count","loop_count":1}],'
                        '["settings/global",{"loop_mode":"count","loop_count":7}],'
                        '["settings/global",{"loop_mode":"count","loop_count":2}],'
                        '["settings/global",{"loop_mode":"infinite"}]]'), "시간 지정을 변경해 버렸거나 값이 다르다"


def test_프로그램_실행_기다리기_시간_조건_입구():
    menu = HTML[HTML.index('id="simple-action-menu"'):]
    menu = menu[:menu.index("</div>")]
    assert "simpleAddAction('launch')" in menu and "simpleAddAction('wait')" in menu
    assert "else if (kind === 'launch') this.openLaunchModal();" in JS
    assert "this.openSimpleNewCondition('time')" in JS
    assert "{ allowHidden: !!type }" in JS
    assert "!(allowHidden && type === defaultType)" in JS
    # 사이클 추가 창을 같이 쓴다 - 간단 모드에서 감춘 줄을 사이클 추가가 되살린다
    assert "#global-cycle-modal .gx-picker-desc')" in JS
    assert "modal.querySelector('.modal-title').textContent = '사이클 추가';" in JS


def test_도움말():
    pane = HTML[HTML.index('id="help-simple-pane"'):HTML.index('id="help-blocks-pane"')]
    for word in ("프로그램 실행", "대기", "지정한 시각까지", "정지할 때까지"):
        assert word in pane, word
