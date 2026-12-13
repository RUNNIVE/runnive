# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""GPL로 공개하며 지켜야 하는 것: 원문·저작권 표시·부품 고지가 저장소와 앱에 빠짐없이 있다."""
import hashlib
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DOCS = ("LICENSE", "NOTICE.md", "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_LICENSES.txt")
SKIP_DIRS = {".git", "vendor", "build", "dist", "venv", ".venv", "env", "__pycache__", "node_modules", "saves"}


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def test_LICENSE는_GPL_3판_원문_그대로다():
    """원문은 한 글자도 고치면 안 된다(원문 첫머리의 조건). 공식 gpl-3.0.txt의 지문과 비교한다."""
    digest = hashlib.sha256(_read("LICENSE").encode("utf-8")).hexdigest()
    assert digest == "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"
    assert not os.path.exists(os.path.join(ROOT, "LICENSE.txt")), "재배포를 막던 옛 사용 조건이 남아 있습니다"


def test_소스_파일마다_저작권과_라이선스가_있다():
    missing = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.endswith((".py", ".js", ".css", ".html", ".cmd", ".spec")):
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    head = handle.read(400)
                if "SPDX-FileCopyrightText: 2026 ORNel" not in head or "SPDX-License-Identifier: GPL-3.0-only" not in head:
                    missing.append(os.path.relpath(os.path.join(folder, name), ROOT))
    assert not missing, missing[:20]


def test_배포본에_라이선스_글이_모두_들어간다():
    spec = _read("Ornel.spec")
    for name in DOCS:
        assert f"('{name}', '.')" in spec, f"Ornel.spec이 {name}을 넣지 않습니다"


def test_앱_화면에서_라이선스_글을_모두_볼_수_있다():
    from fastapi.testclient import TestClient
    import backend.server as server
    assert sorted(server.LICENSE_DOCS.values()) == sorted(DOCS)
    html = _read("frontend/index.html")
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))
    for name, filename in server.LICENSE_DOCS.items():
        assert f"api.showLicenseText('{name}')" in html, f"{filename}을 여는 버튼이 없습니다"
        got = client.get(f"/api/app/license/{name}", headers={"X-Ornel-App": "1"})
        assert got.status_code == 200 and got.json()["text"] == _read(filename)
    assert client.get("/api/app/license/..%5Cmain_app.py", headers={"X-Ornel-App": "1"}).status_code == 404


def test_잠근_부품은_모두_고지에_있다():
    notices, full = _read("THIRD_PARTY_NOTICES.md"), _read("THIRD_PARTY_LICENSES.txt")
    app = _read("requirements-lock.txt").split("# --- 빌드 도구")[0]
    locked = re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)$", app, re.M)
    assert len(locked) > 40
    for name, version in locked:
        assert f"| {name} | {version} |" in notices, f"{name} {version}이 고지에 없습니다 - tools/licenses/collect.py"
        assert f"\n{name} {version}\nLicense: " in full, f"{name} 원문이 없습니다"


def test_직접_쓰는_부품은_모두_버전을_잠갔다():
    norm = lambda name: re.sub(r"[-_.]+", "-", name).lower()
    lock = {norm(n) for n in re.findall(r"^([A-Za-z0-9_.-]+)==", _read("requirements-lock.txt"), re.M)}
    wanted = {norm(n) for n in re.findall(r"^([A-Za-z0-9_.-]+)", _read("requirements.txt"), re.M)}
    assert wanted and not wanted - lock, wanted - lock
    assert not {"mouseinfo", "pymsgbox"} & lock


def test_화면이_쓰는_남의_파일도_고지에_있다():
    """frontend/vendor에 새 파일을 넣으면 collect.py의 EXTRAS에도 적어야 한다."""
    vendor = set(os.listdir(os.path.join(ROOT, "frontend", "vendor")))
    assert vendor == {"blockly", "Sortable.min.js"}, "새 부품을 고지에 넣고 이 목록을 고치세요"
    fonts = {f for f in os.listdir(os.path.join(ROOT, "frontend", "fonts")) if not f.endswith(".txt")}
    assert fonts == {"PretendardVariable.woff2"}, "새 글꼴을 고지에 넣고 이 목록을 고치세요"
    notices = _read("THIRD_PARTY_NOTICES.md")
    for name, rel in (("Blockly", "frontend/vendor/blockly/blockly_compressed.js"), ("SortableJS", "frontend/vendor/Sortable.min.js")):
        version = re.search(rf"\| {name} \| ([0-9.]+) \|", notices).group(1)
        assert version in _read(rel), f"고지의 {name} {version}이 실제 파일과 다릅니다"


def test_Claude_연결_꾸러미에도_원문이_들어_있다():
    with zipfile.ZipFile(os.path.join(ROOT, "integrations", "claude", "ornel.mcpb")) as bundle:
        assert bundle.read("LICENSE").decode("utf-8") == _read("LICENSE")
        for name in ("manifest.json", "server/index.js", "README.md"):
            packed = bundle.read(name).decode("utf-8").replace("\r\n", "\n")
            assert packed == _read(f"integrations/claude/ornel-mcpb/{name}"), f"꾸러미의 {name}이 소스와 다릅니다"
