// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 출시_전_할일 1-4(2026-12-05): 편집 창의 Enter = 주 단추, 시작·일시정지 키 하나 더가 홈 안내·단추에 보인다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const overlay = fs.readFileSync(path.join(ROOT, 'frontend', 'overlay.js'), 'utf8');

// ---------------------------------------------------------------- ↵ Enter
const start = source.indexOf('const ENTER_CONFIRM_SKIP');
const end = source.indexOf('function closeTopModalOnEscape');
assert(start > 0 && end > start, 'confirmTopModalOnEnter를 찾지 못했다');

class Element {
    constructor(parent = null, attrs = {}) { this.parent = parent; this.attrs = attrs; this.dataset = {}; }
    getAttribute(name) { return this.attrs[name] ?? null; }
    closest(sel) {
        for (let n = this; n; n = n.parent) {
            if (sel === '[data-enter="none"]' && n.attrs['data-enter'] === 'none') return n;
        }
        return null;
    }
}
class HTMLInputElement extends Element {
    blur() { this.blurred = true; }
}
function modal(id, { z = 1000, open = true, noClose = false } = {}) {
    const m = new Element(null, {});
    m.id = id; m.z = z; m.open = open;
    if (noClose) m.dataset.noOverlayClose = '1';
    m.primaries = [];
    m.contains = el => { for (let n = el; n; n = n.parent) if (n === m) return true; return false; };
    m.querySelectorAll = sel => (sel === '.btn-primary' ? m.primaries : []);
    return m;
}
function primary(m) {
    const b = { offsetParent: {}, disabled: false, clicks: 0, click() { this.clicks += 1; } };
    m.primaries.push(b);
    return b;
}
let modals = [];
const ctx = vm.createContext({
    HTMLInputElement, Element,
    document: { querySelectorAll: () => modals },
    getComputedStyle: el => ({ display: el.open === false ? 'none' : 'block', zIndex: String(el.z ?? 0), visibility: 'visible' }),
});
vm.runInContext(`function _modalIsOpen(modal) { return modal && getComputedStyle(modal).display !== 'none'; }\n`
    + source.slice(start, end) + '\nthis.confirmTopModalOnEnter = confirmTopModalOnEnter;', ctx);
const press = (target, extra = {}) => {
    const e = Object.assign({ key: 'Enter', target, defaultPrevented: false, isComposing: false, keyCode: 13,
        preventDefault() { this.defaultPrevented = true; } }, extra);
    return { handled: ctx.confirmTopModalOnEnter(e), e };
};

const edit = modal('launch-modal');
const save = primary(edit);
const field = new HTMLInputElement(edit, { type: 'text' });
modals = [edit];
let r = press(field);
assert(r.handled && save.clicks === 1 && field.blurred && r.e.defaultPrevented, '한 줄 칸의 Enter가 주 버튼을 누른다');

// 한글 조합 중·Shift와 함께·칸이 스스로 처리한 Enter는 손대지 않는다.
for (const extra of [{ isComposing: true }, { keyCode: 229 }, { shiftKey: true }, { ctrlKey: true }, { defaultPrevented: true }]) {
    assert(!press(field, extra).handled, JSON.stringify(extra));
}
assert.strictEqual(save.clicks, 1);
// 여러 줄 칸·체크 칸·data-enter="none"
assert(!press(new Element(edit)).handled, '여러 줄 칸(textarea)');
assert(!press(new HTMLInputElement(edit, { type: 'checkbox' })).handled);
const optOut = new Element(edit, { 'data-enter': 'none' });
assert(!press(new HTMLInputElement(optOut, { type: 'text' })).handled);
// 주 단추가 둘이거나 없는 창, ⚙️ 설정, 답을 골라야 하는 창
primary(edit);
assert(!press(field).handled, '주 버튼이 둘이면 어느 것인지 모른다');
edit.primaries.pop();
for (const m of [modal('settings-modal'), modal('judgment-modal', { noClose: true })]) {
    primary(m);
    modals = [m];
    assert(!press(new HTMLInputElement(m, { type: 'text' })).handled, m.id);
}
// 아래 창의 칸이 아니라 맨 위 창만
const under = modal('cycle-step-modal', { z: 1000 });
const underSave = primary(under);
const top = modal('condition-modal', { z: 1100 });
const topSave = primary(top);
modals = [under, top];
assert(!press(new HTMLInputElement(under, { type: 'number' })).handled && underSave.clicks === 0);
assert(press(new HTMLInputElement(top, { type: 'number' })).handled && topSave.clicks === 1);
// 사라진(숨은) 단추는 세지 않는다
const hidden = primary(top);
hidden.offsetParent = null;
assert(press(new HTMLInputElement(top, { type: 'text' })).handled && topSave.clicks === 2);

// 전역 keydown이 Enter를 이 함수에 넘긴다(ESC 처리 바로 앞).
assert(/if \(e\.key === 'Enter' && confirmTopModalOnEnter\(e\)\) return;\s*\n\s*if \(e\.key !== 'Escape'\) return;/.test(source));

// ---------------------------------------------------------------- 블록 편집기 Ctrl+Z
assert(source.includes("(e.ctrlKey || e.metaKey) && e.target instanceof Element && e.target.closest('#block-workspace-container')) return;"),
    '블록 편집기 안 Ctrl+Z는 블록 편집기에 맡긴다');

// ---------------------------------------------------------------- 시작·일시정지 키 하나 더
for (const id of ['set-extra-start-hotkey', 'set-extra-pause-hotkey', 'hk-guide-pause']) {
    assert(html.includes(`id="${id}"`), id);
}
function el() { return { textContent: '', innerHTML: '', title: '', value: '', style: {}, dataset: {} }; }
const els = { 'btn-stop': el(), 'btn-start': el(), 'btn-pause': el(), 'hk-guide-stop': el(), 'hk-guide-start': el(), 'hk-guide-pause': el() };
const ctx2 = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, encodeURIComponent, window: {},
    document: { getElementById: id => els[id] || null, querySelectorAll: () => [], querySelector: () => null } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, ctx2);
const c = Object.create(ctx2.ApiClient.prototype);
c.appSettings = {};
c.renderHotkeyHints();
assert.strictEqual(els['hk-guide-start'].innerHTML, '<kbd>F9</kbd>시작');
assert.strictEqual(els['hk-guide-pause'].innerHTML, '<kbd>Pause</kbd>일시정지·재개');
assert.strictEqual(els['btn-pause'].textContent, '⏸ 일시정지 (Pause)');
c.appSettings = { extra_start_hotkey: 'ctrl+alt+s', extra_pause_hotkey: 'ctrl+alt+p' };
c.renderHotkeyHints();
assert.strictEqual(els['hk-guide-start'].innerHTML, '<kbd>F9</kbd> 또는 <kbd>ctrl+alt+s</kbd>시작');
assert.strictEqual(els['hk-guide-pause'].innerHTML, '<kbd>Pause</kbd> 또는 <kbd>ctrl+alt+p</kbd>일시정지·재개');
assert.strictEqual(els['btn-pause'].textContent, '⏸ 일시정지 (Pause · ctrl+alt+p)');
assert(els['btn-start'].title.includes('F9 또는 ctrl+alt+s'), els['btn-start'].title);
// F9를 꺼 둬도 시작 키 하나 더는 먹는다 - '꺼 둠'이라고 하지 않는다.
c.appSettings = { f9_starts: false, extra_start_hotkey: 'ctrl+alt+s' };
c.renderHotkeyHints();
assert.strictEqual(els['hk-guide-start'].innerHTML, '<kbd>ctrl+alt+s</kbd>시작');
assert(els['btn-start'].title.includes('ctrl+alt+s') && !els['btn-start'].title.includes('꺼 두었습니다'));
c.appSettings = { extra_pause_hotkey: '<b>' };
c.renderHotkeyHints();
assert(!els['hk-guide-pause'].innerHTML.includes('<b>'), '키 이름을 그대로 HTML로 추가했다');

// 플로팅 바의 일시정지 단추도 그 키를 적는다.
assert(overlay.includes("res.settings.extra_pause_hotkey") && overlay.includes('`⏸ 일시정지 (${pauseKeys})`'));

console.log('test_enter_and_extra_keys.js: ok');
