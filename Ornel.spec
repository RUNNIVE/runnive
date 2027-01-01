# -*- mode: python ; coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Ornel 실행 파일 빌드 설계도 (PyInstaller).

빌드:  python -m PyInstaller Ornel.spec --noconfirm
결과:  dist/Ornel/Ornel.exe  (폴더째 배포한다)

onefile이 아니라 onedir인 이유
------------------------------
onefile은 exe 하나로 예뻐 보이지만, 실행할 때마다 100MB 넘는 내용물을 임시 폴더에 통째로
풀고 끝나면 지운다. opencv까지 들어 있는 이 앱에서는 켜질 때마다 몇 초씩 손해다.
게다가 나중에 Microsoft Store(MSIX)로 갈 때도 풀어진 형태를 요구하므로 처음부터 onedir로 간다.
"""

import os
from PyInstaller.utils.hooks import collect_all

playwright_datas, playwright_binaries, playwright_hidden = collect_all('playwright')
# 빌드하는 파이썬에 Playwright가 없으면 collect_all은 경고 두 줄만 남기고 빈 목록을 돌려준다.
# 그대로 두면 빌드는 "성공"하고, 배포본에서만 관리형 브라우저가 "설치되지 않았습니다"로
# 죽는다. 하나도 못 모았으면 여기서 멈춘다.
if not playwright_datas:
    raise SystemExit(
        "Playwright를 모으지 못했습니다 - 이 파이썬에 설치돼 있지 않습니다. "
        "'python -m pip install -r requirements.txt' 뒤 다시 빌드하세요.")

# 함수 안에서 import되는 것들은 PyInstaller가 코드를 훑어도 못 찾는다. 직접 적어준다.
hiddenimports = [
    # 화면 글자 읽기(OCR). macro_core가 함수 안에서 늦게 import한다.
    'winrt.windows.media.ocr',
    'winrt.windows.graphics.imaging',
    'winrt.windows.storage.streams',
    'winrt.windows.foundation',
    'winrt.windows.globalization',
    # 스토어 업데이트 확인(backend/store_updates.py가 함수 안에서 늦게 import한다).
    'winrt.windows.services.store',
    'winrt.runtime.interop',
    # 로그인하면 켜기(backend/startup_launch.py).
    'winrt.windows.applicationmodel',
    'winrt.windows.applicationmodel.activation',
    # 데스크톱 창. pywebview가 실행 시점에 백엔드를 골라 import한다.
    'webview.platforms.winforms',
    'clr',
    # 웹 서버. uvicorn은 설정 문자열을 보고 늦게 import하는 구조다.
    'uvicorn.logging',
    'uvicorn.loops.auto',
    'uvicorn.loops.asyncio',
    'uvicorn.protocols.http.auto',
    'uvicorn.protocols.http.h11_impl',
    'uvicorn.protocols.websockets.auto',
    'uvicorn.protocols.websockets.websockets_impl',
    'uvicorn.lifespan.on',
    # 🌐 웹페이지 조작(CDP). macro_core._cdp_connection이 함수 안에서 늦게 import한다.
    # **uvicorn이 끌어오는 websockets로는 안 된다** - 그쪽은 asyncio/legacy 갈래만
    # 가져오고 sync는 건드리지 않는다(실측: 하위 모듈 26개 중 websockets.sync 없음).
    # 빠뜨리면 개발 중에는 멀쩡하고 **배포본에서만 브라우저 액션이 죽는다.**
    'websockets.sync.client',
    # 이 앱 자신의 모듈들. 로딩 화면은 --splash 인자로 자기 자신이 다시 부른다.
    'splash',
    'backend.server',
    'backend.screen_capture',
    'backend.execution_overlay_window',
    'backend.notifier',
    'backend.agent_runtime',
    'backend.agent_workflows',
    'backend.agent_authoring',
    'backend.agent_connections',
    'backend.agent_metrics',
    'backend.agent_recovery',
    'backend.managed_browser',
    # 🪟 앱 브라우저. 창은 --app-browser-window 인자로 자기 자신이 다시 부른다.
    'backend.app_browser',
    'backend.app_browser_window',
    'backend.web_servers',
    'backend.hybrid_observation',
    'backend.hybrid_decision',
    'backend.hybrid_sessions',
    'backend.hybrid_trace',
    'backend.hybrid_trace_compiler',
    # AI 제작·복구·진단 기능은 배포본에서도 소스 실행과 같은 계약을 가져야 한다.
    # server.py가 정적으로 불러오더라도 새 모듈이 생길 때 배포 명세가 뒤처지지 않도록
    # 첫 배포에 필요한 백엔드 모듈을 명시적으로 고정한다.
    'backend.agent_repair',
    'backend.agent_run_approvals',
    'backend.app_notifier',
    'backend.credentials',
    'backend.diagnostics',
    'backend.failure_package',
    'backend.simple_mode',
    'backend.simple_workflows',
    'backend.workflow_versions',
    'backend.local_http',
    'backend.webview_env',
    'backend.launch_safety',  # ▶️ 프로그램 실행이 셸·스크립트인가
    'backend.headless_judge', # 🤖 창 없이 Claude Code·Codex CLI에게 AI 판단 묻기
    'agent_cli',
    'app_identity',   # AI 연결에 적는 실행 경로(스토어 설치본은 실행 별칭)
    'script_format',
    'variable_expressions',
]
hiddenimports += playwright_hidden

# exe 옆에 같이 놓을 파일들. (원본 경로, 넣을 위치)
datas = [
    ('frontend', 'frontend'),          # 화면을 그리는 HTML/CSS/JS 전부
    ('SCRIPT_FORMAT.md', '.'),         # 앱에서 다운로드하는 스크립트 문법 안내서
    ('AGENT_INTEGRATION.md', '.'),     # AI 에이전트/MCP 연결 안내
    ('integrations', 'integrations'),  # Codex 플러그인과 Claude MCPB/DXT 연결 패키지
    ('assets/ornel.ico', 'assets'),    # 창 아이콘 등으로 쓸 수 있게 함께 넣는다
    ('assets/ornel.png', 'assets'),    # 시작 화면 로고(1024px 원본). 없으면 .ico의 256px로 대신한다
    # GPL 원문·저작권 안내·함께 넣은 부품의 라이선스. 설정 → 라이선스가 이 파일들을 그대로 보여 준다(backend/server.py
    # LICENSE_DOCS). GPL은 받은 사람에게 원문을 같이 주라고 하므로 빠지면 안 된다(tests/test_license_files.py).
    ('LICENSE', '.'),
    ('NOTICE.md', '.'),
    ('THIRD_PARTY_NOTICES.md', '.'),
    ('THIRD_PARTY_LICENSES.txt', '.'),
    ('examples', 'examples'),          # 처음 안내의 '예제로 돌려 보기'가 여는 작업
]
datas += playwright_datas

# Only a tested worker is distributed. Never collect the fixture or search PATH.
import hashlib
video_binaries = []
for variant in (('Release', '') if globals().get('SPECPATH') else ()):
    folder = os.path.join(SPECPATH, 'build', 'recording_video', variant)
    worker = os.path.join(folder, 'ornel_record_video.exe')
    stamp = os.path.join(folder, 'validated.sha256')
    if os.path.isfile(stamp) and os.path.isfile(worker):
        with open(worker, 'rb') as exe, open(stamp, encoding='ascii') as evidence:
            if hashlib.sha256(exe.read()).hexdigest() == evidence.read().strip():
                video_binaries.append((worker, 'recording_video'))
                datas.append((stamp, 'recording_video'))
                break

a = Analysis(
    ['main_app.py'],
    pathex=[],
    binaries=playwright_binaries + video_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # 라이선스 모듈은 아직 앱에 연결돼 있지 않다. 연결하는 시점에 cryptography를
    # requirements.txt에서 살리고 여기서도 빼야 한다.
    excludes=['security', 'tkinter.test', 'test', 'unittest',
              # pyautogui의 선택 부품 둘은 배포본에 넣지 않는다(공개본은 GPL-3.0-only로 낸다).
              # MouseInfo는 남의 GPLv3+ 코드라 Microsoft C++ 런타임을 함께 넣는 추가 허용을 우리가 대신 붙일 수
              # 없고, PyMsgBox는 라이선스 표시가 둘(BSD·GPLv3+)로 엇갈린다. 앱은 둘 다 쓰지 않고, pyautogui는
              # 없으면 그 기능만 빼고 동작한다. tests/test_bundle_contents.py가 지킨다.
              'mouseinfo', 'pymsgbox'],
    noarchive=False,
    # optimize=2: .pyc에서 docstring과 assert를 뺀다.
    #
    # 파이썬 코드는 .pyc(바이트코드)로 들어가는데, 파이썬 3.14에는 이것을 원래 소스로
    # 되돌리는 도구가 아직 없다. 그래서 뜯어보려면 바이트코드를 직접 읽어야 하는데,
    # **docstring은 그 안에 한국어 설명문 그대로 남는다.** 이 코드는 주석과 설명이
    # 많아서 그것만 읽어도 구조가 거의 드러난다. 빼는 편이 낫다.
    #
    # 안전한 이유: 이 프로젝트는 __doc__을 읽는 코드가 없고, assert도 tests/ 밖에는
    # 쓰지 않는다. 둘 중 하나라도 생기면 이 값을 되돌려야 한다.
    optimize=2,
)

# OpenCV에 딸려 오는 동영상용 FFmpeg DLL(LGPL, 약 30MB)은 뺀다. 이 앱은 사진만 다루고 동영상을 열거나 쓰지 않는다.
a.binaries = [item for item in a.binaries if 'opencv_videoio_ffmpeg' not in os.path.basename(item[0]).lower()]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Ornel',
    icon='assets/ornel.ico',
    # 파일 속성(제품명·만든 이·버전). 비워두면 백신·SmartScreen이 더 의심스럽게 본다.
    version='version_info.txt',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX 압축은 백신 오탐을 크게 늘린다. 이 앱은 이미 오탐에 취약하다.
    # 검은 콘솔 창을 띄우지 않는다. 사용자에게 개발용 창이 보이면 고장처럼 보이고, AI가
    # --agent-mcp로 부를 때마다 창이 번쩍인다. 출력이 없는 exe에서 생기는 문제(서버가
    # isatty에서 터짐, 명령 창에서 --selftest 결과가 안 보임)는 main_app.py의
    # _give_windowless_exe_streams가 막는다. 오류 기록은 logs/ 파일에 남는다.
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Ornel',
)
