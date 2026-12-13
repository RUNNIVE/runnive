# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스토어용 설치 명세서(packaging/AppxManifest.xml)가 **설치·심사에서 거절될 모양**이 아닌가.

명세서는 손으로 쓰는 XML이라 앱을 돌려봐도 틀린 줄 모른다. 실제로 초안에
`EntryPoint="Windows.FullTrustApplication"`(= 가상화 켜진 방식)과
`uap10:RuntimeBehavior="win32App"`(= 가상화 끈 방식)이 **함께** 적혀 있었다. 마이크로소프트
문서(Application 요소)는 둘을 같이 쓰면 중복이고, 서로 다르면 오류라고 적는다. 제출하고 나서야
알게 되는 종류의 실수라 여기서 막는다.
"""
import os
import re
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "packaging", "AppxManifest.xml")

NS = {
    "f": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
    "uap10": "http://schemas.microsoft.com/appx/manifest/uap/windows10/10",
}
UAP10 = "{%s}" % NS["uap10"]

# EntryPoint 값이 뜻하는 (RuntimeBehavior, TrustLevel). 문서의 "Combinations of activation info".
_ENTRYPOINT_MEANS = {
    "windows.fulltrustapplication": ("packagedClassicApp", "mediumIL"),
    "windows.partialtrustapplication": ("packagedClassicApp", "appContainer"),
}


def _manifest():
    return ET.parse(MANIFEST).getroot()


def test_명세서가_올바른_XML이다():
    _manifest()


def test_실행_방식_설정이_서로_모순되지_않는다():
    for app in _manifest().iterfind(".//f:Application", NS):
        behavior = app.get(UAP10 + "RuntimeBehavior")
        trust = app.get(UAP10 + "TrustLevel")
        entry = (app.get("EntryPoint") or "").lower()
        if behavior and entry in _ENTRYPOINT_MEANS:
            meant = _ENTRYPOINT_MEANS[entry]
            assert meant == (behavior, trust or meant[1]), (
                f"EntryPoint={app.get('EntryPoint')}는 {meant}와 같은 뜻인데 "
                f"RuntimeBehavior={behavior}, TrustLevel={trust}와 함께 적혀 있다 - 설치 오류")
        # win32App은 전체 신뢰에서만 된다(appContainer와의 조합은 지원 안 함).
        if behavior == "win32App":
            assert trust == "mediumIL", trust


def test_선언한_언어는_화면이_실제로_지원한다():
    """정책 10.7: 선언한 언어는 전부 현지화해야 한다. 화면이 한국어뿐인데 en-US를 선언하면
    '영어를 지원한다면서 영어 화면이 없다'가 된다."""
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    ui_lang = re.search(r'<html[^>]*\blang="([^"]+)"', html).group(1).lower().split("-")[0]
    declared = [r.get("Language") for r in _manifest().iterfind(".//f:Resources/f:Resource", NS)]
    assert declared, "선언한 언어가 없다"
    other = [lang for lang in declared if lang.lower().split("-")[0] != ui_lang]
    assert not other, f"화면은 '{ui_lang}'뿐인데 {other}를 선언했다"


def test_버전은_네_번째_자리가_0이고_exe_버전과_같다():
    """스토어는 네 번째 자리가 0이 아니면 받지 않는다. exe 속성의 버전과 어긋나면 사용자가 보는
    버전과 스토어가 아는 버전이 달라진다. **첫 자리가 0인 버전도 받지 않는다** - 베타의
    0.9.0.0이 그대로 제출될 뻔했다(문서: "the first section cannot be 0")."""
    version = _manifest().find("f:Identity", NS).get("Version")
    parts = [int(p) for p in version.split(".")]
    assert len(parts) == 4 and parts[3] == 0 and parts[0] != 0, version
    assert all(0 <= p <= 65535 for p in parts), version
    info = open(os.path.join(ROOT, "version_info.txt"), encoding="utf-8").read()
    filevers = tuple(int(n) for n in re.search(r"filevers=\(([^)]*)\)", info).group(1).split(","))
    assert tuple(parts) == filevers, (version, filevers)


# ── 실행 별칭 ────────────────────────────────────────────────────────────
UAP3 = "http://schemas.microsoft.com/appx/manifest/uap/windows10/3"
DESKTOP = "http://schemas.microsoft.com/appx/manifest/desktop/windows10"


def _alias_extensions():
    return [ext for ext in _manifest().iter("{%s}Extension" % UAP3)
            if ext.get("Category") == "windows.appExecutionAlias"]


def test_실행_별칭이_코드가_찾는_이름과_같다():
    """AI 연결은 스토어 설치본에서 %LOCALAPPDATA%\Microsoft\WindowsApps\<별칭>을 적는다
    (app_identity.py). 명세서의 별칭 이름이 다르면 그 파일이 없어 연결이 안 된다."""
    import sys
    sys.path.insert(0, ROOT)
    import app_identity
    extensions = _alias_extensions()
    assert len(extensions) == 1, "실행 별칭 확장이 하나 있어야 한다"
    aliases = [a.get("Alias") for a in extensions[0].iter("{%s}ExecutionAlias" % DESKTOP)]
    assert aliases == [app_identity.APP_EXECUTION_ALIAS], aliases


def test_실행_별칭이_앱과_같은_exe를_같은_방식으로_켠다():
    """문서 예제대로 EntryPoint="Windows.FullTrustApplication"을 붙이면 그 값이 가상화 켜진
    방식이라 앱의 win32App과 또 모순된다. 그렇다고 **Executable만 적으면 설치가 거절된다**
    (실측 0x80080204: Executable을 적으면 EntryPoint도 적어야 한다). 둘 다 비워 앱에서 물려받는다."""
    app = _manifest().find(".//f:Application", NS)
    ext = _alias_extensions()[0]
    if ext.get("Executable"):
        assert ext.get("EntryPoint") or ext.get(UAP10 + "RuntimeBehavior"), (
            "별칭 확장에 Executable만 있고 EntryPoint가 없다 - 설치가 거절된다(0x80080204)")
        assert ext.get("Executable") == app.get("Executable"), (ext.get("Executable"), app.get("Executable"))
    entry = (ext.get("EntryPoint") or "").lower()
    behavior = ext.get(UAP10 + "RuntimeBehavior") or app.get(UAP10 + "RuntimeBehavior")
    if entry in _ENTRYPOINT_MEANS:
        assert _ENTRYPOINT_MEANS[entry][0] == behavior, (
            f"별칭 확장의 EntryPoint={ext.get('EntryPoint')}가 앱의 RuntimeBehavior={behavior}와 모순된다")


def test_로컬_설치용_명세서는_파트너센터_칸만_바꾸고_나머지는_제출본과_같다():
    """시험 설치한 것과 제출하는 것이 다르면 시험의 의미가 없다."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "make_local_install", os.path.join(ROOT, "packaging", "make_local_install.py"))
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    source = open(MANIFEST, encoding="utf-8").read()
    local = tool.local_manifest(source)
    root = ET.fromstring(local.encode("utf-8"))
    identity = root.find("f:Identity", NS)
    assert identity.get("Name") == tool.TEST_NAME and identity.get("Publisher") == tool.TEST_PUBLISHER
    assert "TODO" not in re.sub(r"<!--.*?-->", "", local, flags=re.S)
    # 파트너 센터 칸 세 개를 빼면 한 글자도 다르지 않다.
    strip = lambda t: re.sub(r'(Name|Publisher)="[^"]*"|<PublisherDisplayName>[^<]*<', "", t)
    assert strip(local) == strip(source)
