// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌙 글자 대비 실측(2026-11-23): 시험 앱 본창의 모든 탭과 창을 열어, 글자색과 실제 바탕(반투명은 겹쳐 계산)의 대비가 MIN(기본 4.5:1)보다
// 낮은 곳을 모은다. 쓰는 법: python tools/usability/app.py js NAME tools/usability/contrast_audit.js (기본 어두운 화면).
// 밝은 화면은 앞에 window.__auditTheme = 'light'; 를 붙인 사본으로. 끝나면 원래 밝기로 돌린다. tests/test_color_contrast.py는 색 이름끼리만 본다.
const sleep = ms => new Promise(r => setTimeout(r, ms));
for (let i = 0; i < 6; i++) { const m = document.getElementById("common-modal"); if (getComputedStyle(m).display === "flex") { [...m.querySelectorAll("button")].find(x => /닫기|확인|나중에/.test(x.innerText))?.click(); } await sleep(300); }
const THEME = (typeof window.__auditTheme === 'string') ? window.__auditTheme : 'dark'; const MIN = window.__auditMin || 4.5;
const before = api.appSettings?.theme || 'light';
await api.setTheme(THEME); await sleep(300);
const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(',').map(s => parseFloat(s)); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
const lum = ({ r, g, b }) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
const blend = (top, bottom) => ({ r: top.r * top.a + bottom.r * (1 - top.a), g: top.g * top.a + bottom.g * (1 - top.a), b: top.b * top.a + bottom.b * (1 - top.a), a: 1 });
function bgOf(el) {
  const stack = [];
  for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { stack.push(c); if (c.a >= 1) break; } }
  let col = { r: 22, g: 24, b: 28, a: 1 };
  for (let i = stack.length - 1; i >= 0; i--) col = blend(stack[i], col);
  return col;
}
function audit(root, where) {
  const bad = [];
  root.querySelectorAll('*').forEach(el => {
    if (!el.childNodes.length) return;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1);
    if (!own) return;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || el.offsetParent === null && st.position !== 'fixed') return;
    const fg = parse(st.color); if (!fg) return;
    const bg = bgOf(el);
    const f = blend(fg, bg);
    const L1 = lum(f), L2 = lum(bg);
    const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    if (ratio < MIN) bad.push({ where, ratio: Math.round(ratio * 100) / 100, text: [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join(' ').slice(0, 40), cls: (el.className && el.className.baseVal === undefined ? el.className : '').toString().slice(0, 40), tag: el.tagName, fg: st.color, bg: `rgb(${Math.round(bg.r)},${Math.round(bg.g)},${Math.round(bg.b)})` });
  });
  return bad;
}
const results = [];
document.querySelectorAll('.modal-overlay').forEach(m => { m.style.display = 'none'; });
document.querySelector('.nav-item[data-tab="home"]')?.click(); await sleep(300);
results.push(...audit(document.querySelector('.app-container'), 'home'));
for (const tab of ['action', 'cycle', 'condition', 'global', 'flowchart']) {
  document.querySelector(`.nav-item[data-tab="${tab}"]`)?.click(); await sleep(300);
  results.push(...audit(document.querySelector('.app-container'), 'tab:' + tab));
}
document.querySelector('.nav-item[data-tab="home"]')?.click(); await sleep(200);
for (const m of document.querySelectorAll('.modal-overlay')) {
  if (m.id === 'common-modal') continue;
  m.style.display = 'flex'; await sleep(60);
  results.push(...audit(m, m.id));
  m.style.display = 'none';
}
await api.setTheme(before);
const seen = new Set();
const uniq = results.filter(r => { const k = r.fg + '|' + r.bg + '|' + r.cls; if (seen.has(k)) return false; seen.add(k); return true; });
return { total: results.length, uniq: uniq.length, items: uniq.sort((a, b) => a.ratio - b.ratio).slice(0, 60) };
