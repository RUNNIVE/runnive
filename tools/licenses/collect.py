# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""함께 배포하는 부품의 라이선스 원문과 목록을 다시 만든다.

requirements-lock.txt로 만든 가상 환경의 파이썬으로 돌린다(설치된 부품 안의 원문을 그대로 모은다).
    .venv\\Scripts\\python tools/licenses/collect.py            → THIRD_PARTY_LICENSES.txt · THIRD_PARTY_NOTICES.md 다시 쓰기
    .venv\\Scripts\\python tools/licenses/collect.py --check    → 지금 파일과 다르면 1로 끝남

부품 안에 원문이 없으면 texts/ 에 받아 둔 공식 저장소의 원문을 쓴다. 원문을 하나도 못 찾으면 멈춘다 -
라이선스를 빠뜨린 채 배포하지 않으려고.
"""
import importlib.metadata as metadata
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEXTS = os.path.join(ROOT, "tools", "licenses", "texts")
LICENSE_NAME = re.compile(r"(licen[sc]e|copying|notice|authors)", re.I)
SKIP_SUFFIX = (".py", ".pyc", ".js", ".xml", ".html")

# 설치 정보에 라이선스 이름이 없거나 애매한 부품: (표에 적을 이름, 받아 둔 원문)
OVERRIDES = {
    "proxy_tools": ("MIT (declared); code derived from Werkzeug, BSD-3-Clause", ["proxy_tools-Werkzeug-LICENSE.txt"]),
    "PyGetWindow": ("BSD-3-Clause", ["PyGetWindow-LICENSE.txt"]),
    "PyAutoGUI": ("BSD-3-Clause", []), "PyRect": ("BSD-3-Clause", []),
    "annotated-types": ("MIT", []), "clr_loader": ("MIT", []), "colorama": ("BSD-3-Clause", []),
    "opencv-python": ("Apache-2.0 (OpenCV), MIT (packaging)", []),
    "pywebview": ("BSD-3-Clause", []),
    "pyinstaller": ("GPL-2.0-or-later with the PyInstaller bootloader exception", []),
}
# 빌드에만 쓰지만 일부 코드가 앱에 들어가는 것
BUILD_SHIPPED = {"pyinstaller", "setuptools", "packaging"}
# 파이썬 부품이 아닌 것: (이름, 버전, 라이선스, 주소, 원문)
EXTRAS = [
    ("Python", "3.14.4", "PSF-2.0 and bundled component licenses (OpenSSL, libffi, SQLite, zlib, Zstandard and others)",
     "https://www.python.org/", ["@python"]),
    ("Tcl", "8.6.15", "TCL", "https://www.tcl-lang.org/", ["Tcl-license.terms.txt"]),
    ("Tk", "8.6.15", "TCL", "https://www.tcl-lang.org/", ["Tk-license.terms.txt"]),
    ("Microsoft Edge WebView2 SDK", "1.0.3856.49", "BSD-3-Clause",
     "https://www.nuget.org/packages/Microsoft.Web.WebView2", ["WebView2-LICENSE.txt"]),
    ("Blockly", "13.2.1", "Apache-2.0", "https://github.com/google/blockly", ["Blockly-LICENSE.txt"]),
    ("SortableJS", "1.15.7", "MIT", "https://github.com/SortableJS/Sortable", ["SortableJS-LICENSE.txt"]),
    ("Pretendard", "1.3.9", "OFL-1.1", "https://github.com/orioncactus/pretendard", ["@frontend/fonts/Pretendard-OFL.txt"]),
]


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read().replace("\r\n", "\n").strip()


def locked():
    """(이름, 버전, 빌드 도구인가)"""
    build = False
    for line in read(os.path.join(ROOT, "requirements-lock.txt")).split("\n"):
        if line.startswith("# --- 빌드 도구"):
            build = True
        if line and not line.startswith("#"):
            name, version = line.split("==")
            yield name, version, build


def package(name, version):
    dist = metadata.distribution(name)
    if dist.version != version:
        raise SystemExit(f"{name}: 설치된 {dist.version}이 잠근 {version}과 다릅니다")
    info = dist.metadata
    label, extra = OVERRIDES.get(name, (None, []))
    label = label or info.get("License-Expression") or (info.get("License") or "").split("\n")[0].strip()
    if not label:
        raise SystemExit(f"{name}: 라이선스 이름을 찾지 못했습니다 - OVERRIDES에 적으세요")
    texts = []
    for item in dist.files or []:
        rel = str(item).replace("\\", "/")
        base = rel.rsplit("/", 1)[-1]
        if not LICENSE_NAME.search(base) or base.lower().endswith(SKIP_SUFFIX) or "_vendor" in rel:
            continue
        body = read(str(dist.locate_file(item)))
        if body and body not in [t for _, t in texts]:
            texts.append((rel.split(".dist-info/")[-1], body))
    if name.startswith("winrt-"):
        extra = ["pywinrt-LICENSE.txt"]
    texts += [(t, read(os.path.join(TEXTS, t))) for t in extra]
    if not texts:
        raise SystemExit(f"{name}: 라이선스 원문을 찾지 못했습니다 - texts/에 공식 원문을 넣으세요")
    urls = [info.get("Home-page") or ""] + [u.split(",", 1)[-1].strip() for u in info.get_all("Project-URL") or []]
    url = next((u for u in urls if re.search(r"github\.com/(?!sponsors/)[^/]+/[^/]+/?$", u)), next((u for u in urls if u), ""))
    return name, version, label, url, texts


def extra(name, version, label, url, sources):
    texts = []
    for source in sources:
        if source == "@python":
            texts.append(("LICENSE.txt", read(os.path.join(sys.base_prefix, "LICENSE.txt"))))
        elif source.startswith("@"):
            texts.append((source[1:].rsplit("/", 1)[-1], read(os.path.join(ROOT, source[1:]))))
        else:
            texts.append((source, read(os.path.join(TEXTS, source))))
    return name, version, label, url, texts


def build():
    running = "%d.%d.%d" % sys.version_info[:3]
    if running != EXTRAS[0][1]:
        raise SystemExit(f"파이썬 {running}로 돌렸습니다 - EXTRAS의 {EXTRAS[0][1]}과 맞추세요")
    rows = [extra(*item) for item in EXTRAS]
    rows += [package(n, v) for n, v, tool in locked() if not tool or n in BUILD_SHIPPED]
    rows.sort(key=lambda row: row[0].lower())
    table = "\n".join(f"| {n} | {v} | {label} | {url} |" for n, v, label, url, _ in rows)
    notices = f"""# Third-party notices

RUNNIVE includes the components below. Each one stays under its own license; the GPL that covers RUNNIVE's own
code does not replace them. The full license texts are in [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).

RUNNIVE에 함께 들어 있는 다른 사람의 부품입니다. 부품마다 자기 라이선스를 따릅니다.

This file is generated by `tools/licenses/collect.py`. Do not edit it by hand.

| Component | Version | License | Source |
|---|---|---|---|
{table}

## Notes

- **Microsoft Visual C++ Runtime** (VCRUNTIME140.dll, VCRUNTIME140_1.dll, MSVCP140.dll) and the **.NET Framework
  support assemblies** shipped with pythonnet are Microsoft files distributed under Microsoft's terms. They are
  not open source; see the additional permission in [NOTICE.md](NOTICE.md).
- **Playwright** is shipped with its driver, which contains Node.js. No browser is included.
- **OpenCV**'s license file also describes FFmpeg. RUNNIVE does not use OpenCV's video reading, so the FFmpeg
  library is removed from the app.
- **MouseInfo** and **PyMsgBox**, which PyAutoGUI normally installs, are not included.
- **certifi** is under the Mozilla Public License 2.0. It is unmodified; its source is at the address above.
"""
    parts = ["THIRD-PARTY LICENSES\n\nFull license texts of the components distributed with RUNNIVE.\n"
             "Generated by tools/licenses/collect.py - do not edit by hand.\n"]
    printed = {}
    for name, version, label, url, texts in rows:
        parts.append(f"{'=' * 78}\n{name} {version}\nLicense: {label}\n{url}\n{'=' * 78}\n")
        for title, body in texts:
            if body in printed:
                parts.append(f"--- {title} ---\n\n(Same text as {printed[body]} above.)\n")
                continue
            printed[body] = name
            parts.append(f"--- {title} ---\n\n{body}\n")
    return {"THIRD_PARTY_NOTICES.md": notices, "THIRD_PARTY_LICENSES.txt": "\n".join(parts)}


def main():
    stale = []
    for name, text in build().items():
        path = os.path.join(ROOT, name)
        if "--check" in sys.argv[1:]:
            if not os.path.exists(path) or read(path) != text.strip():
                stale.append(name)
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        print(f"{name}: {len(text):,}자")
    if stale:
        raise SystemExit("다시 만들어야 합니다: " + ", ".join(stale))


if __name__ == "__main__":
    main()
