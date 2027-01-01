# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌙 다크 모드 색 판 만들기 (2026-11-22, 출시_전_할일.md 1-2).

frontend/style.css에는 :root 색 이름(토큰) 말고도 색을 직접 적은 곳이 250곳 남짓 있었다. 그 자리마다 손으로 어두운 짝을
고르면 놓치고, 어두운 화면용 규칙을 뒤에 덧붙이면 규칙끼리의 우선순위가 바뀌어(나중 규칙이 이김) 파란 단추가 어두운 회색이
되는 식으로 깨진다. 그래서:

  1. 직접 적은 색을 **같은 자리에서** 이름으로 바꾼다 - `#FAFBFC` → `var(--c-fafbfc)`. 밝은 화면의 값은 그대로라 화면이 바뀌지
     않고, 규칙 순서·우선순위도 그대로다. 글자색(color)의 흰색만은 `var(--on-accent)`(어두운 화면에서도 흰색 - 파란·빨간 단추의 글자).
  2. 그 이름들의 밝은 값과 어두운 값을 style.css 맨 아래 '자동 색 판' 묶음에 적는다. 어두운 값은 밝기를 뒤집어 만든다
     (바탕 흰색 → 짙은 회색, 짙은 글자 → 밝은 글자, 색은 그대로). 그림자처럼 어두운 반투명은 그대로 둔다.
  3. :root의 뜻있는 토큰(--bg-color 등)의 어두운 값은 아래 DARK_TOKENS에 손으로 정한다.

  python tools/theme_palette.py           # style.css를 고친다(여러 번 돌려도 같다)
  python tools/theme_palette.py --check   # 고칠 것이 남았으면 실패(시험이 부른다)

새 CSS는 직접 색을 적지 말고 :root 토큰을 쓴다. 적었으면 이 도구를 다시 돌리면 이름으로 바뀐다.
"""
import colorsys
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = os.path.join(ROOT, "frontend", "style.css")
START, END = "/* @generated-palette:start", "/* @generated-palette:end */"

# :root 토큰의 어두운 값(손으로 정함). 없는 토큰은 자동으로 뒤집는다. 상태 색은 글자로 쓰이니 어두운 바탕에서 읽히게 밝게,
# 바탕용(-bg)은 같은 색의 짙은 판. 녹화 종류 색(--rk-*)은 backend/editor_overlay.py KIND_COLORS와 같아야 해 그대로 둔다.
DARK_TOKENS = {
    # 2026-11-29 확정 디자인(RUNNIVE Design System)의 어두운 값. 바탕·작업면·글은 무채색, 상태 색은 확정판 값.
    "--bg-color": "#18191B", "--panel-bg": "#202123", "--sidebar-bg": "#18191B",
    "--text-primary": "#F3F3F4", "--text-color": "#F3F3F4", "--text-secondary": "#B9BBC2", "--text-muted": "#B9BBC2",
    "--text-tertiary": "#B9BBC2",
    "--accent-blue": "#98C5FF", "--accent-green": "#86D5A0", "--accent-red": "#FFA59D", "--accent-orange": "#F3BD78",
    "--success-color": "#86D5A0", "--warning-color": "#F3BD78", "--danger-color": "#FFA59D", "--info-color": "#98C5FF",
    "--bg-secondary": "#18191B", "--bg-hover": "#35373B", "--border-color": "#3B3D41", "--border-strong": "#777A82",
    "--focus-ring": "rgba(152, 197, 255, 0.6)",
    "--st-idle": "#B9C1CC", "--st-idle-bg": "#2A2C30",
    "--st-active": "#97C4FF", "--st-active-bg": "#1E2D42",
    "--st-running": "#72D2C9", "--st-running-bg": "#17312F",
    "--st-paused": "#F3BD78", "--st-paused-bg": "#382B17",
    "--st-recording": "#FF9FBE", "--st-recording-bg": "#3A1D29",
    "--st-error": "#FFA59D", "--st-error-bg": "#3B1F1C",
    "--st-success": "#86D5A0", "--st-success-bg": "#18301F",
    "--shadow-sm": "none",
    "--shadow-md": "0 7px 22px rgba(0, 0, 0, 0.33)",
    "--shadow-card": "none",
    "--shadow-btn": "none",
    "--shadow-inset": "none",
    "--on-accent": "#FFFFFF",
    # 주 단추는 어두운 화면에서 흰 알약 + 짙은 글자
    "--fill-primary": "#F3F3F4", "--fill-primary-hover": "#FFFFFF", "--on-fill-primary": "#202123",
    # 낱말 설명 상자 - 확정판 선(#777A82)은 상자 안쪽과 2.99:1이라 조금 밝힘(3.48:1)
    "--tooltip-bg": "#303236", "--tooltip-border": "#82858D",
    # 흰 글자를 얹는 바탕 - 흰 글자 대비 4.8~5.9:1(2026-11-23 실측, 글자용 --accent-*를 바탕에 쓰면 2.8:1)
    "--fill-blue": "#2670D6", "--fill-blue-hover": "#1F6BCF", "--fill-red": "#C53B30", "--fill-red-hover": "#B8342A",
}
KEEP_TOKENS = ("--rk-",)                 # 어두운 화면에서도 같은 값
LITERAL = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^)]*\)|\b(?:white|black)\b")
NAMED = {"white": "#ffffff", "black": "#000000"}
DECL = re.compile(r"(?P<prop>--[\w-]+|[a-zA-Z-]+)\s*:\s*(?P<val>[^;{}]*)")
COMMENT = re.compile(r"/\*.*?\*/", re.S)
WHITE = {"#fff", "#ffffff", "white", "rgb(255,255,255)", "rgba(255,255,255,1)"}


def _rgba(lit):
    lit = NAMED.get(lit.strip().lower(), lit.strip().lower())
    if lit.startswith("#"):
        h = lit[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
    nums = [p.strip() for p in lit[lit.index("(") + 1:-1].split(",")]
    r, g, b = (int(float(x)) for x in nums[:3])
    return r, g, b, (float(nums[3]) if len(nums) > 3 else 1.0)


def token_name(lit):
    r, g, b, a = _rgba(lit)
    if a >= 1.0:
        return f"--c-{r:02x}{g:02x}{b:02x}"
    return f"--c-{r:02x}{g:02x}{b:02x}-a{int(round(a * 100)):02d}"


def light_value(lit):
    r, g, b, a = _rgba(lit)
    return f"#{r:02X}{g:02X}{b:02X}" if a >= 1.0 else f"rgba({r}, {g}, {b}, {a:g})"


def dark_value(lit):
    """밝기를 뒤집는다. 밝은 바탕(L>0.5) → 0.10~0.55의 짙은 판, 짙은 색(L<=0.5) → 밝은 판. 색상은 그대로.
    어두운 반투명(그림자·덮개)은 그대로, 흰 반투명은 짙은 반투명으로."""
    r, g, b, a = _rgba(lit)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    if a < 1.0 and l < 0.5:
        return light_value(lit)
    if l > 0.5:
        nl = 0.10 + (1 - l) * 0.9
        s = min(s, 0.45)
    else:
        nl = min(0.92, 1 - l * 0.8)
    nr, ng, nb = (int(round(c * 255)) for c in colorsys.hls_to_rgb(h, nl, s))
    return f"#{nr:02X}{ng:02X}{nb:02X}" if a >= 1.0 else f"rgba({nr}, {ng}, {nb}, {a:g})"


def _root_block(text):
    i = text.index(":root {")
    j = text.index("\n}", i)
    return i, j + 2


def _split_generated(text):
    if START in text:
        a = text.index(START)
        b = text.index(END, a) + len(END)
        # 색 판 뒤에 손으로 붙인 규칙은 버리지 않고 판 앞으로 옮긴다(2026-12-05 - 예전엔 말없이 지웠다).
        after = text[b:].strip("\n")
        return text[:a].rstrip() + "\n" + (f"\n\n{after}\n" if after.strip() else ""), ""
    return text, ""


def convert(text):
    """(새 글, {토큰: 원래 색}) - :root 묶음과 자동 색 판 밖의 직접 적은 색을 이름으로."""
    body, tail = _split_generated(text)
    r0, r1 = _root_block(body)
    head, root, rest = body[:r0], body[r0:r1], body[r1:]
    palette = {}
    # 이미 바꾼 이름도 판에 다시 적어야 한다(여러 번 돌려도 같게)
    for m in re.finditer(r"var\((--c-[0-9a-f]{6}(?:-a\d\d)?)\)", rest):
        palette.setdefault(m.group(1), None)

    def fix_decl(m):
        prop, val = m.group("prop"), m.group("val")
        if prop.startswith("--"):
            return m.group(0)

        def fix_lit(lm):
            lit = lm.group(0)
            if prop == "color" and lit.replace(" ", "").lower() in WHITE:
                return "var(--on-accent)"
            name = token_name(lit)
            palette[name] = light_value(lit)
            return f"var({name})"
        return f"{prop}: {LITERAL.sub(fix_lit, val)}" if LITERAL.search(val) else m.group(0)

    out, pos = [], 0
    for cm in COMMENT.finditer(rest):
        out.append(DECL.sub(fix_decl, rest[pos:cm.start()]))
        out.append(cm.group(0))
        pos = cm.end()
    out.append(DECL.sub(fix_decl, rest[pos:]))
    new_rest = "".join(out)
    for name in list(palette):
        if palette[name] is None:
            palette[name] = _value_from_name(name)
    return head + root + new_rest, palette, root


def _value_from_name(name):
    m = re.match(r"--c-([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})(?:-a(\d\d))?$", name)
    r, g, b = (int(x, 16) for x in m.groups()[:3])
    if m.group(4):
        return f"rgba({r}, {g}, {b}, {int(m.group(4)) / 100:g})"
    return f"#{r:02X}{g:02X}{b:02X}"


def generated_block(palette, root):
    tokens = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", COMMENT.sub("", root)))
    dark = {}
    for name, value in tokens.items():
        if name.startswith(KEEP_TOKENS) or name.startswith(("--fs-", "--space-", "--radius-", "--control-")):
            continue
        if name in DARK_TOKENS:
            dark[name] = DARK_TOKENS[name]
        elif LITERAL.fullmatch(value.strip()):
            dark[name] = dark_value(value.strip())
    for name in DARK_TOKENS:
        dark.setdefault(name, DARK_TOKENS[name])
    for name, value in sorted(palette.items()):
        dark[name] = dark_value(value)
    light_lines = "\n".join(f"    {n}: {v};" for n, v in sorted(palette.items()))
    dark_lines = "\n".join(f"    {n}: {v};" for n, v in dark.items())
    return (f"{START} - tools/theme_palette.py가 만든다. 손으로 고치지 말고 그 도구를 다시 돌린다. */\n"
            f":root {{\n    --on-accent: #FFFFFF;\n{light_lines}\n}}\n"
            f":root[data-theme=\"dark\"] {{\n    color-scheme: dark;\n{dark_lines}\n}}\n"
            f"@media (prefers-color-scheme: dark) {{\n    :root[data-theme=\"system\"] {{\n        color-scheme: dark;\n"
            + "\n".join(f"    {line}" for line in dark_lines.splitlines()) + "\n    }\n}\n"
            f"{END}\n")


def build(text):
    new, palette, root = convert(text)
    return new.rstrip() + "\n\n" + generated_block(palette, root)


def main():
    raw = open(CSS, "rb").read()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    new = build(text)
    if "--check" in sys.argv:
        if new != text:
            print("frontend/style.css에 이름 없는 색이 있습니다 - python tools/theme_palette.py 를 돌리세요.")
            sys.exit(1)
        print("ok")
        return
    out = new.replace("\n", "\r\n") if crlf else new
    open(CSS, "wb").write(out.encode("utf-8"))
    print("수정함" if new != text else "그대로")


if __name__ == "__main__":
    main()
