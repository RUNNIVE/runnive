# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스토어에 올리기 전에, **스토어로 설치한 것과 같은 방식**으로 이 PC에 설치해 보는 준비.

스토어판에서만 생기는 일(설치 폴더가 읽기 전용, 버전 폴더, 실행 별칭, 저장 폴더 가상화)은
압축본으로는 확인할 수 없다. 이 스크립트는 빌드 결과(dist/Ornel)와 명세서로 설치용 폴더를 만든다.

    python packaging/make_local_install.py

만든 뒤 설치/삭제는 PowerShell에서 (Windows **개발자 모드**가 켜져 있어야 한다):

    Add-AppxPackage -Register build\\msix_layout\\AppxManifest.xml
    Get-AppxPackage Ornel.LocalTest | Remove-AppxPackage

명세서의 Name/Publisher는 파트너 센터에서 받기 전이라 TODO다. 그대로는 설치가 안 되므로
**시험용 이름**(Ornel.LocalTest)으로 바꿔서 넣는다. 스토어 제출용 파일은 건드리지 않는다.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist", "Ornel")
LAYOUT = os.path.join(ROOT, "build", "msix_layout")   # build/는 git에 안 올라간다

TEST_NAME = "Ornel.LocalTest"
TEST_PUBLISHER = "CN=Ornel Local Test"
TEST_PUBLISHER_DISPLAY = "Ornel Local Test"


def local_manifest(text):
    """제출용 명세서에서 파트너 센터 값(TODO)만 시험용으로 바꾼다. 다른 곳은 한 글자도 안 바꾼다 -
    시험한 것과 제출하는 것이 달라지면 시험의 의미가 없다."""
    text = re.sub(r'(<Identity\b[^>]*?\bName=")[^"]*(")', rf"\g<1>{TEST_NAME}\g<2>", text, count=1, flags=re.S)
    text = re.sub(r'(<Identity\b[^>]*?\bPublisher=")[^"]*(")', rf"\g<1>{TEST_PUBLISHER}\g<2>", text, count=1, flags=re.S)
    text = re.sub(r"(<PublisherDisplayName>)[^<]*(</PublisherDisplayName>)",
                  rf"\g<1>{TEST_PUBLISHER_DISPLAY}\g<2>", text, count=1)
    body = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    if "TODO" in body:
        raise SystemExit("명세서에 아직 TODO가 남아 있습니다 - 시험용 값으로 못 바꾼 칸이 있습니다.")
    return text


def main():
    if not os.path.isfile(os.path.join(DIST, "Ornel.exe")):
        raise SystemExit("dist\\Ornel\\Ornel.exe가 없습니다. 먼저 빌드하세요: python -m PyInstaller Ornel.spec --noconfirm")
    if os.path.exists(LAYOUT):
        shutil.rmtree(LAYOUT)
    os.makedirs(LAYOUT)
    shutil.copytree(os.path.join(ROOT, "packaging", "Assets"), os.path.join(LAYOUT, "Assets"))
    shutil.copytree(DIST, os.path.join(LAYOUT, "Ornel"))
    source = open(os.path.join(ROOT, "packaging", "AppxManifest.xml"), encoding="utf-8").read()
    with open(os.path.join(LAYOUT, "AppxManifest.xml"), "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(local_manifest(source))
    manifest = os.path.relpath(os.path.join(LAYOUT, "AppxManifest.xml"), ROOT)
    print(f"준비됨: {LAYOUT}")
    print("설치 (PowerShell, 개발자 모드 필요):")
    print(f"  Add-AppxPackage -Register {manifest}")
    print("삭제:")
    print(f"  Get-AppxPackage {TEST_NAME} | Remove-AppxPackage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
