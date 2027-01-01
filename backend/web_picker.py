# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎯 페이지에서 눌러 고르기 - 웹 단계의 대상을 사람이 페이지에서 직접 누르면, 그 페이지에서 **딱 하나만** 가리키는
찾는 방법(종류와 이름 → 이름표 → 안내 글 → 보이는 글자 → test-id → CSS)을 골라 돌려준다(2026-11-08 사용자:
"웹사이트 조작 기능 쓰기가 되게 복잡하다"). 예전엔 버튼의 종류·이름을 사람이 짐작해 적어야 했다.

- 누른 것은 **실제로 누르지 않는다**(누르기·내리기·링크 이동을 막는다). ESC나 창 닫기는 취소다.
- 고른 방법은 실행 때와 같은 찾기(ManagedBrowserRunner._locator)로 그 자리에서 세어 본다 - 짐작으로 고르지 않는다.
- 🧭 Edge 창과 🪟 Ornel 창 안 브라우저가 같은 함수를 쓴다(Playwright 페이지 하나만 있으면 된다).
"""
import json
import time

from . import native_text
from .managed_browser import ManagedBrowserRunner

# 페이지에 심는 고르기 장치. 마우스를 올리면 테두리와 이름표, 누르면 후보를 window.__ornelPick로 보낸다.
# 후보 순서가 곧 우선순위다(사람이 읽기 쉬운 것부터). 마지막 CSS는 늘 만든다 - 이름이 없는 그림 단추도 고를 수 있게.
PICKER_JS = r"""
(() => {
  if (window !== window.top || window.__ornelPickerOn) return;
  window.__ornelPickerOn = true;
  const box = document.createElement('div');
  box.id = '__ornel_pick_box';
  box.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;border:2px solid #2563eb;' +
    'background:rgba(37,99,235,.12);border-radius:4px;display:none;';
  const tip = document.createElement('div');
  tip.id = '__ornel_pick_tip';
  tip.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;background:#1e3a8a;color:#fff;' +
    'font:13px/1.4 sans-serif;padding:3px 8px;border-radius:4px;display:none;max-width:420px;';
  const bar = document.createElement('div');
  bar.id = '__ornel_pick_bar';
  bar.textContent = '🎯 선택할 곳을 누르세요 — 실제로 누르지는 않습니다 (취소: Esc)';
  bar.style.cssText = 'position:fixed;z-index:2147483647;top:8px;left:50%;transform:translateX(-50%);' +
    'background:#1e3a8a;color:#fff;font:14px/1.4 sans-serif;padding:6px 14px;border-radius:6px;pointer-events:none;';
  // 페이지 안 창(iframe)은 다른 페이지라 여기서 누르기를 막을 수 없었다 - 고르는 동안 마우스를 받지 않게 한다.
  const shield = document.createElement('style');
  shield.textContent = 'iframe, frame, object, embed { pointer-events: none !important; }';
  document.documentElement.append(box, tip, bar, shield);
  const frameAt = e => [...document.querySelectorAll('iframe, frame')].find(f => {
    const r = f.getBoundingClientRect();
    return r.width > 2 && r.height > 2 && e.clientX >= r.left && e.clientX <= r.right
      && e.clientY >= r.top && e.clientY <= r.bottom && e.target.contains(f);
  });
  const FRAME_WORDS = __FRAME_WORDS__;

  const INTERACTIVE = 'a[href],button,input,select,textarea,summary,label,[role],[onclick],[tabindex]';
  const norm = s => String(s || '').replace(/\s+/g, ' ').trim();
  const pickTarget = el => {
    const near = el.closest(INTERACTIVE);
    return near && near !== document.body ? near : el;
  };
  const roleOf = el => {
    const r = el.getAttribute('role'); if (r) return r.split(' ')[0];
    const t = el.tagName.toLowerCase(), type = (el.getAttribute('type') || '').toLowerCase();
    if (t === 'a' && el.hasAttribute('href')) return 'link';
    if (t === 'button' || (t === 'input' && ['button', 'submit', 'reset', 'image'].includes(type))) return 'button';
    if (t === 'input' && type === 'checkbox') return 'checkbox';
    if (t === 'input' && type === 'radio') return 'radio';
    if (t === 'input' && type === 'search') return 'searchbox';
    if (t === 'input' && ['', 'text', 'email', 'tel', 'url', 'password', 'number'].includes(type)) return 'textbox';
    if (t === 'textarea') return 'textbox';
    if (t === 'select') return el.multiple ? 'listbox' : 'combobox';
    if (/^h[1-6]$/.test(t)) return 'heading';
    if (t === 'img' && el.getAttribute('alt')) return 'img';
    if (t === 'option') return 'option';
    return '';
  };
  const labelOf = el => {
    if (el.labels && el.labels.length) return norm(el.labels[0].innerText);
    const by = el.getAttribute('aria-labelledby');
    if (by) return norm(by.split(' ').map(id => document.getElementById(id)?.innerText || '').join(' '));
    return '';
  };
  const nameOf = (el, role) => {
    const aria = norm(el.getAttribute('aria-label')); if (aria) return aria;
    const lab = labelOf(el); if (lab) return lab;
    if (['textbox', 'searchbox', 'combobox', 'listbox', 'checkbox', 'radio'].includes(role)) return '';
    if (el.tagName === 'IMG') return norm(el.getAttribute('alt'));
    if (el.tagName === 'INPUT') return norm(el.value || el.getAttribute('value'));
    return norm(el.innerText || el.textContent).slice(0, 80);
  };
  const cssOf = el => {
    if (el.id && /^[A-Za-z][\w-]*$/.test(el.id)) return '#' + el.id;
    const parts = [];
    for (let n = el; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
      if (n.id && /^[A-Za-z][\w-]*$/.test(n.id)) { parts.unshift('#' + n.id); break; }
      const t = n.tagName.toLowerCase();
      const same = n.parentElement ? [...n.parentElement.children].filter(c => c.tagName === n.tagName) : [];
      parts.unshift(same.length > 1 ? `${t}:nth-of-type(${same.indexOf(n) + 1})` : t);
    }
    return parts.join(' > ');
  };
  const candidates = el => {
    const out = [], role = roleOf(el), name = nameOf(el, role);
    if (role && name) out.push({kind: 'role', role, value: name});
    const lab = labelOf(el); if (lab) out.push({kind: 'label', value: lab});
    const ph = norm(el.getAttribute('placeholder')); if (ph) out.push({kind: 'placeholder', value: ph});
    const text = norm(el.innerText); if (text && text.length <= 60 && !['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) out.push({kind: 'text', value: text});
    const tid = el.getAttribute('data-testid'); if (tid) out.push({kind: 'test_id', value: tid});
    out.push({kind: 'css', value: cssOf(el)});
    return out;
  };
  const describe = el => {
    const role = roleOf(el), name = nameOf(el, role) || norm(el.getAttribute('placeholder')) || el.tagName.toLowerCase();
    const word = {link: '링크', button: '버튼', textbox: '입력란', searchbox: '검색란', checkbox: '체크 상자', radio: '선택 버튼',
      combobox: '목록 상자', heading: '제목', img: '이미지', option: '목록 안 항목'}[role] || '부분';
    return `${word} “${name.slice(0, 40)}”`;
  };
  let current = null;
  const show = el => {
    current = el;
    const r = el.getBoundingClientRect();
    Object.assign(box.style, {display: 'block', left: r.left - 2 + 'px', top: r.top - 2 + 'px', width: r.width + 4 + 'px', height: r.height + 4 + 'px'});
    tip.textContent = describe(el);
    Object.assign(tip.style, {display: 'block', left: Math.max(4, r.left) + 'px', top: (r.top > 28 ? r.top - 26 : r.bottom + 4) + 'px'});
  };
  const block = e => { e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); };
  const showFrame = f => {
    show(f);
    tip.textContent = FRAME_WORDS;
  };
  const onMove = e => {
    const f = frameAt(e); if (f) { if (f !== current) showFrame(f); return; }
    const el = pickTarget(e.target); if (el && el !== current && !String(el.id).startsWith('__ornel_pick')) show(el);
  };
  const onClick = e => {
    block(e);
    const f = frameAt(e);
    if (f) { showFrame(f); return; }
    const el = pickTarget(e.target);
    finish();
    if (window.__ornelPick) window.__ornelPick({label: describe(el), candidates: candidates(el)});
  };
  const onKey = e => { if (e.key === 'Escape') { block(e); finish(); if (window.__ornelPick) window.__ornelPick(null); } };
  // 굴리면 테두리가 옛 위치에 남았다(실제 화면) - 가리키던 것을 따라간다.
  const onScroll = () => {
    if (current && current.isConnected) (['IFRAME', 'FRAME'].includes(current.tagName) ? showFrame : show)(current);
  };
  const finish = () => {
    window.__ornelPickerOn = false;
    document.removeEventListener('mousemove', onMove, true);
    ['click', 'mousedown', 'mouseup', 'pointerdown', 'pointerup', 'auxclick', 'contextmenu'].forEach(t => document.removeEventListener(t, t === 'click' ? onClick : block, true));
    document.removeEventListener('keydown', onKey, true);
    window.removeEventListener('scroll', onScroll, true);
    box.remove(); tip.remove(); bar.remove(); shield.remove();
  };
  window.__ornelPickerFinish = finish;
  document.addEventListener('mousemove', onMove, true);
  ['click', 'mousedown', 'mouseup', 'pointerdown', 'pointerup', 'auxclick', 'contextmenu'].forEach(t => document.addEventListener(t, t === 'click' ? onClick : block, true));
  document.addEventListener('keydown', onKey, true);
  window.addEventListener('scroll', onScroll, {capture: true, passive: true});
})();
"""

CLEANUP_JS = "() => { try { window.__ornelPickerFinish && window.__ornelPickerFinish(); } catch (e) {} }"

# 한 페이지에 함수는 한 번만 이어 둘 수 있다(두 번 이으면 Playwright가 오류) - 받는 쪽만 바꿔 끼운다.
_SINK = {"fn": None}


def _deliver(_source, data):
    fn = _SINK.get("fn")
    if fn is not None:
        fn(data)


def choose_target(page, candidates, locator=ManagedBrowserRunner._locator):
    """후보를 순서대로 실제 찾기로 세어, 딱 하나만 맞는 첫 방법을 고른다. 없으면 첫 후보를 unique=False로."""
    usable = [c for c in (candidates or []) if isinstance(c, dict) and str(c.get("value") or "").strip()
              and c.get("kind") in ("role", "label", "placeholder", "text", "test_id", "css")]
    for cand in usable:
        try:
            count = locator(page, cand["kind"], cand["value"], cand.get("role")).count()
        except Exception:
            continue
        if count == 1:
            return {**_target(cand), "unique": True}
    return {**_target(usable[0]), "unique": False} if usable else None


def _target(cand):
    out = {"target_kind": cand["kind"], "target_value": str(cand["value"]).strip()}
    if cand["kind"] == "role":
        out["target_role"] = cand.get("role") or ""
    return out


# 고르는 중 iframe 위에서 보이는 안내. 남의 페이지에 심는 글이라 화면의 번역을 지나지 않는다 - 심을 때 옮긴다.
FRAME_WORDS = "이 부분은 이 페이지에 포함된 다른 페이지(iframe)라 선택할 수 없습니다. Esc로 취소한 뒤 웹페이지 조작 창에 이름을 직접 입력하세요."


def picker_script():
    return PICKER_JS.replace("__FRAME_WORDS__", json.dumps(native_text.tr(FRAME_WORDS), ensure_ascii=False))


def pick_on_page(page, should_continue=lambda: True, timeout_s=300.0, persist=False):
    """page에 고르기 장치를 심고 사람이 고를 때까지 기다린다 → {"label", "target_kind", ...} / 취소면 None.
    persist=True면 페이지를 옮겨 다녀도 장치가 다시 심긴다(고르기 전용으로 띄운 창에만 쓴다 - 사용자가 계속 쓰는
    창에 남기면 다음 페이지에도 장치가 뜬다)."""
    got = {}
    _SINK["fn"] = lambda data: got.setdefault("data", data)
    script = picker_script()
    try:
        try:
            page.expose_binding("__ornelPick", _deliver)
        except Exception:
            pass                                  # 이미 이어 둔 페이지 - 받는 쪽(_SINK)만 바뀌었다
        if persist:
            page.add_init_script(script)
        page.evaluate(script)
        deadline = time.monotonic() + timeout_s
        while "data" not in got:
            if not should_continue() or time.monotonic() >= deadline:
                return None
            try:
                if page.is_closed():
                    return None
                page.wait_for_timeout(200)        # 기다리는 동안 페이지가 보내는 것을 받는다
            except Exception:
                return None
            if "data" not in got:
                # 사람이 주소창으로 다른 페이지로 가면 장치가 사라진다 - 다시 심는다. 🪟는 고르는 동안 웹 단계 창이 내려가 있어
                # 취소 단추도 안 보이므로, 안 심으면 Esc도 안 먹는 채 갇힌다(init_script는 persist에서만 건다).
                try:
                    if not page.evaluate("() => !!window.__ornelPickerOn"):
                        page.evaluate(script)
                except Exception:
                    pass
        data = got["data"]
        if not data:
            return None
        chosen = choose_target(page, data.get("candidates"))
        if chosen is None:
            return None
        return {"label": str(data.get("label") or ""), **chosen}
    finally:
        _SINK["fn"] = None
        try:
            page.evaluate(CLEANUP_JS)
        except Exception:
            pass
