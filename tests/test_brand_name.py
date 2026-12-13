# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사용자에게 보이는 글은 RUNNIVE라고 쓴다(2026-11-28 사용자 결정, CLAUDE.md '제품 이름은 RUNNIVE').

Ornel은 내부 이름으로만 남는다: 저장 폴더(%LOCALAPPDATA%\\Ornel), Ornel.exe, MCP 연결 이름 ornel, .ornel 확장자,
ORNEL_* 환경변수, X-Ornel-Session, 코드 안 이름·주석. 이 시험은 화면 글·안내 문구·오류 문구에 낱말 'Ornel'이
다시 들어오면 실패한다. 경로·파일 이름·식별자 안의 Ornel은 낱말이 아니라서 걸리지 않는다.
"""
import ast
import glob
import io
import os
import re
import tokenize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 낱말 Ornel만: 경로(\Ornel, Ornel\), 파일(Ornel.exe), 식별자(OrnelAppBrowser), 헤더(X-Ornel-), 로그 머리([Ornel]) 제외.
WORD = re.compile(r"(?<![A-Za-z0-9_\\/.\-\[%$])Ornel(?![A-Za-z0-9_\\/\-])(?!\.[A-Za-z])")
# 일부러 남긴 문자열: 저장 폴더·자격 증명 이름, 기존 매크로가 창 제목으로 찾을 수 있는 앱 브라우저 창,
# 눈에 안 보이는 내부 창·자가진단 표본, 실제 명령 이름, 에이전트 API 식별 이름.
KEEP = {"Ornel", "Ornel 앱 브라우저", "Ornel OCR", "Ornel QR", "Ornel tray", "Ornel stop keys",
        "Ornel --agent", "Ornel Agent Bridge"}
# 개발자만 보는 빌드 도구는 뺀다.
PY_SKIP = {"build_info.py"}


def _read(rel):
    return open(os.path.join(ROOT, rel), encoding="utf-8").read()


def _html_hits(rel):
    src = _read(rel)
    hits, skip = [], None
    for part in re.split(r"(<[^>]*>)", src):
        if part.startswith("<"):
            tag = re.match(r"</?\s*([a-zA-Z0-9]+)", part)
            name = tag.group(1).lower() if tag else ""
            if skip and part.startswith("</") and name == skip:
                skip = None
            elif not skip and not part.startswith("</") and name in ("code", "script", "style", "pre", "kbd"):
                skip = name
            if not skip:
                for m in re.finditer(r'\s(?:title|placeholder|aria-label|alt|data-desc|data-keywords)="([^"]*)"', part):
                    if WORD.search(m.group(1)):
                        hits.append(m.group(1)[:80])
        elif not skip and WORD.search(part):
            hits.append(part.strip()[:80])
    return hits


def _js_hits(rel, src=None):
    src = _read(rel) if src is None else src
    hits = []
    for line in src.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("//", "*", "/*")):
            continue
        code = line.split(" // ")[0]
        if WORD.search(code):
            hits.append(stripped[:100])
    return hits


def _py_hits(path):
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    docs = {(n.lineno, n.col_offset) for n in ast.walk(tree)
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)}
    hits = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        name = tokenize.tok_name[tok.type]
        if name not in ("STRING", "FSTRING_MIDDLE") or tok.start in docs:
            continue
        try:
            value = ast.literal_eval(tok.string) if name == "STRING" else tok.string
        except Exception:
            value = tok.string
        if isinstance(value, str) and value in KEEP:
            continue
        if WORD.search(tok.string):
            hits.append(f"{tok.start[0]}: {tok.string[:80]}")
    return hits


def test_화면_글에는_RUNNIVE를_쓴다():
    bad = {}
    for rel in ("frontend/index.html", "frontend/approval_toast.html", "frontend/overlay.html"):
        if _html_hits(rel):
            bad[rel] = _html_hits(rel)
    toast = _read("frontend/approval_toast.html")
    script = "".join(re.findall(r"<script[^>]*>([\s\S]*?)</script>", toast))
    if _js_hits("approval_toast<script>", script):
        bad["frontend/approval_toast.html <script>"] = _js_hits("x", script)
    for path in glob.glob(os.path.join(ROOT, "frontend", "*.js")):
        rel = os.path.relpath(path, ROOT)
        if _js_hits(rel):
            bad[rel] = _js_hits(rel)
    assert not bad, f"화면 글에 Ornel이 남았습니다 - RUNNIVE로 쓰세요: {bad}"


def test_안내와_오류_문구에는_RUNNIVE를_쓴다():
    files = glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "backend", "**", "*.py"), recursive=True)
    bad = {}
    for path in files:
        if os.path.basename(path) in PY_SKIP:
            continue
        hits = _py_hits(path)
        if hits:
            bad[os.path.relpath(path, ROOT)] = hits
    assert not bad, f"사용자·AI에게 보이는 문구에 Ornel이 남았습니다 - RUNNIVE로 쓰세요: {bad}"


def test_앱에_든_예제_매크로도_RUNNIVE를_쓴다():
    # 예제의 인사말은 메모장에 실제로 입력되고 리허설 기록에도 보인다.
    for path in glob.glob(os.path.join(ROOT, "examples", "*.ams")):
        src = open(path, encoding="utf-8").read()
        assert not WORD.search(src), f"{os.path.basename(path)}에 Ornel이 남았습니다"


# RUNNIVE는 모음으로 끝난다: 괄호·따옴표·태그 뒤에 붙은 조사도 가·를·는·와·로여야 한다.
# 예) 'RUNNIVE(오전 12:24)이' → '가', '<b>RUNNIVE</b>을' → '를'.
_BAD_PARTICLE = re.compile(
    r"RUNNIVE(?:\(\$?\{[^}]{0,40}\}\)|\([^)]{0,60}\)|\$\{[^}]{0,40}\}|\{[^}]{0,40}\}|['\"’」』\]]|\*\*|</[a-z]+>)*"
    r"(?:이|을|은|과|으로)(?=[\s.,!?:;)'\"<`-]|$)")


def test_RUNNIVE_뒤_조사는_모음_끝에_맞춘다():
    files = (glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "backend", "**", "*.py"), recursive=True)
             + glob.glob(os.path.join(ROOT, "frontend", "*.js")) + glob.glob(os.path.join(ROOT, "frontend", "*.html"))
             + glob.glob(os.path.join(ROOT, "examples", "*.ams")))
    bad = {}
    for path in files:
        for no, line in enumerate(open(path, encoding="utf-8"), 1):
            for m in _BAD_PARTICLE.finditer(line):
                bad.setdefault(os.path.relpath(path, ROOT), []).append(f"{no}: {m.group(0)}")
    assert not bad, f"RUNNIVE 뒤 조사가 받침 있는 말에 맞춰져 있습니다(이→가, 을→를, 은→는, 과→와, 으로→로): {bad}"


def test_스토어_표시_이름과_내부_이름():
    manifest = _read("packaging/AppxManifest.xml")
    assert "<DisplayName>RUNNIVE</DisplayName>" in manifest
    assert 'Executable="Ornel\\Ornel.exe"' in manifest and 'Alias="Ornel.exe"' in manifest   # 내부 이름은 그대로
    import backend.server as server
    assert server.APP_NAME == "Ornel"      # 저장 폴더 이름 - 바꾸면 기존 매크로를 못 찾는다


# 위 시험은 저장 폴더 이름 때문에 따옴표 안의 "Ornel" 한 낱말을 통째로 빼 준다(KEEP). 그 틈으로 앱 창 제목·시작 화면 글자·
# 트레이 알림 제목이 Ornel로 남았다(2026-11-29 디버깅 r32). 한 낱말 "Ornel"은 아래 내부 자리에서만 쓴다.
_BARE_ORNEL_OK = ("os.path.join", "APP_NAME =", "RUN_VALUE =", "_blob(", '"name": "Ornel"')


def test_따옴표_안_Ornel_한_낱말은_내부_자리에서만_쓴다():
    files = glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "backend", "**", "*.py"), recursive=True)
    bad = []
    for path in files:
        if os.path.basename(path) in PY_SKIP:
            continue
        src = open(path, encoding="utf-8").read()
        lines = src.splitlines()
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type != tokenize.STRING:
                continue
            try:
                value = ast.literal_eval(tok.string)
            except Exception:
                continue
            line = lines[tok.start[0] - 1]
            if value == "Ornel" and not any(ok in line for ok in _BARE_ORNEL_OK):
                bad.append(f"{os.path.relpath(path, ROOT)}:{tok.start[0]}: {line.strip()[:90]}")
    assert not bad, f"화면에 보일 수 있는 자리에 Ornel이 남았습니다 - RUNNIVE로 쓰세요: {bad}"
