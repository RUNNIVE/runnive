# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""이 빌드의 판 번호와 문의처."""

# 이 실행 파일을 만든 Git 커밋 번호. 빌드할 때 넣으면 진단 자료에 남는다. 빈 값은 개발 실행이다.
SOURCE_REVISION = ""

# 메일 창을 못 열 때 '오류 보고 만들기'가 여는 문의처. 메일 주소면 mailto로 연다.
CONTACT = "contact@runnive.com"

# 앱 판 번호(4차 점검 F2). packaging/AppxManifest.xml의 Version 앞 세 자리와 반드시 같아야 한다
# (tests/test_release_ops.py가 맞춰 본다). 판을 올릴 때 release_notes.py의 안내도 같이 쓴다.
APP_VERSION = "1.0.0"

# 오류 보고를 받을 메일 주소(4차 점검 F1). 비어 있으면 '오류 보고 만들기'가 메일 대신 CONTACT를 연다.
SUPPORT_EMAIL = "contact@runnive.com"
