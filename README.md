<p align="center"><img src="assets/ornel.png" width="96" alt="RUNNIVE 로고"></p>
<h1 align="center">RUNNIVE</h1>
<p align="center">한 번은 AI가, 그다음부턴 매크로가.<br>AI와 함께 쓰는 무료 오픈소스 Windows 매크로</p>
<p align="center"><a href="https://runnive.com">웹사이트</a> · <a href="https://runnive.com/help">도움말</a> · <a href="README.en.md">English</a></p>

![RUNNIVE 화면. Claude Code가 남긴 기록을 매크로로 바꾸는 중이다.](docs/images/app-review.webp)

Claude Code나 Codex가 내 PC에서 한 번 해낸 작업을 매크로로 바꿔 다시 씁니다. 다음부터는 RUNNIVE가 같은 동작을 그대로 하고,
골라야 하는 순간에만 AI나 사람에게 물어봅니다. AI 없이 녹화해서 만들어도 됩니다.

## 할 수 있는 일

- **AI 기록에서 만들기** — Claude Code·Codex의 Computer Use 기록을 작업별로 나눠 보고, 쓸 단계만 골라 매크로로 저장
- **녹화** — 마우스와 키보드로 한 번 해 보이면 매크로가 됨
- **리허설** — 실제로 누르지 않고 순서와 조건을 먼저 확인
- **판단이 필요한 단계** — 실행 중에 AI나 사람에게 묻고, 그 답에 따라 이어 감
- **화면 보고 움직이기** — 이미지, 글자(Windows OCR), 버튼 이름으로 찾아 누르기
- **조건·반복·변수·예약**, 실패 요약, 이전 버전으로 되돌리기, 블록과 스크립트 편집

매크로와 설정은 이 PC에만 저장합니다. 회원 가입도, 사용 기록 전송도 없습니다. 밖으로 나가는 것은 직접 켠 기능(AI 연결, 원격 알림)뿐입니다.
자세한 내용은 [개인정보처리방침](packaging/PRIVACY.md)에 있습니다.

## 받기

**[시험판 내려받기](https://github.com/RUNNIVE/runnive/releases)** — 아직 정식판이 아닙니다. Windows 11 PC 한 대에서만 확인했으니 가벼운 작업으로 먼저 시험해 보세요.

1. 가장 위에 있는 시험판의 **Assets**에서 `windows-x64.zip`으로 끝나는 파일을 받습니다.
2. 압축을 모두 푼 다음 `RUNNIVE` 폴더의 `Ornel.exe`를 엽니다.
3. 매크로를 멈추려면 F10을 누릅니다.

아직 서명하지 않은 파일이라 Windows 경고가 뜰 수 있습니다. 내려받기 화면에 적힌 SHA-256과 같은지 확인한 뒤에만 여세요.

필요한 것:

- Windows 10(버전 2004 이상) 또는 Windows 11, 64비트(x64)
- [WebView2 런타임](https://developer.microsoft.com/microsoft-edge/webview2/)(Windows 11에는 들어 있음)

## 소스로 실행하기

Python 3.14에서 확인했습니다. PowerShell 기준입니다.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install --no-deps -r requirements-lock.txt
.venv\Scripts\python main_app.py
```

실행 파일은 `.venv\Scripts\python -m PyInstaller --noconfirm Ornel.spec`으로 만듭니다. 결과는 `dist\Ornel`에 생깁니다.

`--no-deps`를 빼지 마세요. 배포본에 넣지 않기로 한 부품까지 설치됩니다. 까닭은 `Ornel.spec`에 적혀 있습니다.

### 시험

```powershell
.venv\Scripts\python -m pip install pytest==9.1.1 httpx==0.28.1
.venv\Scripts\python -m pytest tests
```

pytest는 9.1.1로 맞추세요(9.2부터는 바꿔 끼우는 방식이 달라져 일부 시험이 실패합니다). 화면 코드 시험에는 [Node.js](https://nodejs.org)가 필요합니다. 일부 시험은 화면을 읽고 창을 잠깐 띄우므로, 돌리는 동안 PC를 쓰지 않는 편이 좋습니다.

## 폴더

| 자리 | 내용 |
|---|---|
| `main_app.py`, `splash.py` | 앱 시작, 창, 시작 화면 |
| `macro_core.py` | 매크로 실행 엔진 |
| `backend/` | 화면이 부르는 로컬 서버(FastAPI)와 기능별 코드 |
| `frontend/` | 화면(HTML·CSS·JavaScript, 빌드 과정 없음) |
| `integrations/` | Claude Desktop·Codex 연결 꾸러미 |
| `packaging/` | Microsoft Store 포장 |
| [SCRIPT_FORMAT.md](SCRIPT_FORMAT.md) | 매크로 스크립트 문법 |
| [AGENT_INTEGRATION.md](AGENT_INTEGRATION.md) | AI 도구 연결 안내 |

개발할 때 쓰던 이름이 Ornel이라서 실행 파일, 저장 폴더(`%LOCALAPPDATA%\Ornel`), 코드 안에는 그 이름이 남아 있습니다.

## 문의와 기여

혼자 만드는 무료 프로그램입니다. 업데이트와 답변을 약속하지 못하고, 개발이 멈출 수도 있습니다.

- **오류와 제안:** [이슈](https://github.com/RUNNIVE/runnive/issues/new/choose)에 남겨 주세요. 공개하기 어려운 내용은 contact@runnive.com으로 보내 주세요.
- **보안 문제:** 이슈에 적지 말고 같은 메일로 알려 주세요([SECURITY.md](SECURITY.md)).
- **코드 기여:** 지금은 Pull Request를 받지 않습니다. 고쳐 쓰고 싶다면 자유롭게 포크하세요.

## 라이선스

Copyright (C) 2026 ORNel

[GNU GPL v3](LICENSE)(GPL-3.0-only)로 공개합니다. 쓰고, 고치고, 나눌 수 있습니다. 고친 것을 배포할 때는 같은 조건으로 소스 코드도 함께 제공해야 합니다.
보증은 없습니다. RUNNIVE라는 이름과 로고는 이 허락에 들어 있지 않습니다. 추가 허락과 자세한 안내는 [NOTICE.md](NOTICE.md),
함께 들어 있는 부품은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)에 있습니다.

## English

RUNNIVE is a free, open-source macro app for Windows. It turns a task that Claude Code or Codex has done once on your PC
into a macro you can run again, and asks an AI or a person only at the steps that need a decision. You can also record macros
yourself, without any AI.

- Windows 10 (2004 or later) or Windows 11, x64. The app is written in Korean first; the English UI is still being checked.
- Everything runs locally. No account and no telemetry.
- A test release (unsigned ZIP) is available in [Releases](https://github.com/RUNNIVE/runnive/releases). See [README.en.md](README.en.md) for how to install it.
- This is a one-person project with no warranty and no promised support. Bug reports and ideas are welcome in [Issues](https://github.com/RUNNIVE/runnive/issues/new/choose). Pull requests are not accepted at the moment, but you are welcome to fork.
- Licensed under GPL-3.0-only. The RUNNIVE name and logo are not covered by the license. See [NOTICE.md](NOTICE.md).
