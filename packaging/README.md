# Ornel MSIX 포장 - 초안 안내

Microsoft Store에 올리려면 지금 만드는 `dist\Ornel\` 폴더를 MSIX 하나로 묶어야 한다.
이 폴더에 그 명세서(`AppxManifest.xml`)와 아이콘(`Assets\`) 초안이 들어 있다.

**아직 그대로 제출할 수 없다.** 파트너 센터에서 앱 이름을 예약해야 알 수 있는 값이
세 개 있고, 명세서에 `TODO`로 표시해 뒀다.

---

## 1. 먼저 알아둘 것 - 인증서는 사지 않아도 된다

MSIX를 **스토어로** 낼 때는 코드 서명 인증서가 필요 없다. 심사를 통과하면
마이크로소프트가 자기 인증서로 다시 서명해 준다.

인증서가 필요한 경우는 두 가지뿐이다.

- MSIX를 스토어 **밖에서** 배포할 때 (직접 다운로드, 사내 배포)
- MSI나 EXE 설치 파일로 낼 때 (이건 마이크로소프트가 서명해 주지 않는다)

지금 테스터에게 주는 ZIP은 첫 번째에 해당하지 않는다(그냥 압축 파일이라 서명 개념이
없다). 그래서 테스터 PC에서 "Windows의 PC 보호" 경고가 뜨는 것이고, 스토어에 올라가면
그 경고는 사라진다.

## 2. 채워야 하는 값 세 개

파트너 센터에서 **앱 이름을 예약**하면 `제품 관리 > 제품 ID`에 아래 값이 나온다.
손으로 짓지 말고 복사해 붙일 것. 한 글자만 달라도 제출이 거부된다.

| 명세서 위치 | 파트너 센터에서 찾는 이름 | 생김새 |
|---|---|---|
| `Identity/@Name` | 패키지/ID | `12345Publisher.Ornel` |
| `Identity/@Publisher` | 게시자 ID | `CN=ABCD1234-...` |
| `Properties/PublisherDisplayName` | 게시자 표시 이름 | 스토어에 보이는 이름 |

## 3. 포장 순서

```bash
python -m PyInstaller --noconfirm Ornel.spec
```

그 다음 아래 구조를 만든다 (`packaging\layout\` 아래에 모은다).

```
layout\
  AppxManifest.xml          <- 이 폴더의 것을 TODO 채워서 복사
  Assets\                   <- 이 폴더의 것을 그대로 복사
  Ornel\                    <- dist\Ornel\ 전체 (Ornel.exe + _internal\)
```

그리고 MSIX로 묶는다. `makeappx.exe`는 Windows SDK에 들어 있다
(보통 `C:\Program Files (x86)\Windows Kits\10\bin\<버전>\x64\`).

```bash
makeappx.exe pack /d packaging\layout /p Ornel.msix /o
```

스토어 제출용은 `.msixupload`가 아니라 `.msix` 하나로도 받는다.

### 제출 전에 이 PC에 스토어판처럼 설치해 보기

스토어판에서만 생기는 일(읽기 전용 설치 폴더, 버전 폴더, 실행 별칭, 저장 폴더 가상화)은
압축본으로 확인할 수 없다. 포장(makeappx)이나 인증서 없이 **폴더째 등록**하면 같은 방식으로
설치된다. Windows **개발자 모드**가 켜져 있어야 한다(설정 → 시스템 → 개발자용).

```bash
python packaging/make_local_install.py
```

```powershell
Add-AppxPackage -Register build\msix_layout\AppxManifest.xml
Get-AppxPackage Ornel.LocalTest | Remove-AppxPackage
```

파트너 센터 값(TODO)만 시험용 이름 `Ornel.LocalTest`로 바꾸고 나머지는 제출본과 한 글자도
다르지 않다(`tests/test_store_manifest.py`가 확인).

## 4. 묶기 전에 반드시 확인할 것

### 저장 폴더가 엉뚱한 데로 가지 않는가 ← 제일 중요

MSIX는 앱이 `AppData`에 쓰는 것을 패키지 전용 숨은 폴더로 돌려버릴 수 있다.
그러면 사용자가 만든 매크로가

```
%LOCALAPPDATA%\Packages\<패키지이름>\LocalCache\Local\Ornel\saves
```

같은 데로 들어간다. 겉으로는 잘 돌아가는데, **예전 버전에서 쓰던 매크로를 못 찾는다.**
`backend/server.py`의 이사 코드가 진짜 `%LOCALAPPDATA%\Ornel`을 보기 때문이다.

명세서에 `uap10:RuntimeBehavior="win32App"`을 넣어 그 가상화를 끄도록 해뒀지만,
**말로 끝내지 말고 직접 확인할 것:**

1. MSIX를 설치한다
2. 매크로를 아무거나 하나 저장한다
3. `%LOCALAPPDATA%\Ornel\saves`에 진짜로 파일이 생겼는지 탐색기로 본다

여기 없고 `Packages\...` 밑에 있으면 가상화가 걸린 것이다.

### 로그인할 때 켜기(StartupTask)

명세서에 `desktop:StartupTask`(TaskId `OrnelAtSignIn`, 기본 꺼짐)를 넣었다. 실행 별칭처럼 Executable·EntryPoint를
비워 앱에서 물려받게 했는데, **이 조합이 설치되는지는 아직 실물로 확인하지 않았다.**

1. MSIX를 설치한다 (설치가 거절되면 오류 번호를 보고 Executable/EntryPoint 처리를 다시 본다)
2. Windows 설정 → 앱 → 시작 프로그램에 `Ornel`이 꺼진 채로 보이는지 본다
3. 켜고 로그아웃·로그인했을 때 Ornel이 켜지는지 본다

### 8000번 포트

Ornel은 자기 안에서 웹 서버를 띄우고 창이 거기 붙는다. 전체 신뢰(mediumIL)로 돌면
일반 앱과 똑같아서 문제없지만, 실행해서 창이 뜨는지로 확인하는 게 확실하다.

### 전역 단축키(F8/F9/F10)와 화면 캡처

같은 이유로 전체 신뢰에서는 그대로 동작해야 한다. 설치본으로 한 번 눌러볼 것.

### 버전 번호

`Identity/@Version`의 **네 번째 자리는 반드시 0**이어야 스토어가 받는다.
그리고 `version_info.txt`의 값과 항상 같이 올릴 것. 두 곳이 어긋나면
사용자가 보는 버전과 스토어가 아는 버전이 달라진다.

**첫 번째 자리도 0이면 안 된다.** 마이크로소프트 문서: "the first section cannot be 0".
베타 동안 `0.9.0.0`이었고 스토어 출시용으로 `1.0.0.0`으로 올렸다(명세서와 `version_info.txt` 둘 다).
첫 자리 0 금지·네 번째 자리 0·두 파일이 같은지를 `tests/test_store_manifest.py`가 지킨다.

## 5. 제출할 때 쓸 설명 (`runFullTrust` 사유)

`runFullTrust`는 "제한된 기능"이라 왜 필요한지 적어야 한다. 심사관은 영어로 읽으므로
**영어 문단을 붙여 넣는다.** 한국어는 내용 확인용 번역이다.

**예전 문구는 쓰면 안 된다.** "원격 제어나 백그라운드 수집 기능은 없습니다"라고 적혀
있었는데, 그 뒤로 AI 연결(설치된 AI 앱이 Ornel을 조종), AI가 부르면 창 없이 켜지는 동작,
정해진 시각에 다른 창에 글을 넣는 ⏰ AI 이어가기가 생겼다. 사실과 다른 설명은 정책
10.1.1(정확한 설명) 위반이고, 통과한 뒤에 드러나도 앱이 내려갈 수 있다.
**기능을 추가하거나 바꾸면 이 문단도 같이 고칠 것.**

> Ornel is a desktop automation tool that performs repetitive PC tasks the user defines.
> It replays mouse clicks and keyboard input that the user recorded or configured, captures
> the screen to find images and text (Windows OCR) and QR codes, and launches programs,
> runs commands, and moves, copies, or deletes files as specified in the user's macros.
> These require sending input to other applications, a low-level keyboard hook for global
> stop/record hotkeys (F7–F10, Pause), and capturing other windows, which cannot be done
> from an app container (input injection from a container reaches only the same container).
>
> Optional features, all off until the user turns them on:
> (1) Notifications to the user's own Discord webhook or Telegram bot, optionally with a
> screenshot. (2) Connecting AI apps that the user installed (e.g. Claude Desktop, Codex):
> they can create and run macros through a localhost-only API protected by a per-connection
> token. When such an app calls Ornel, Ornel may start without its main window; recording,
> screen capture, and the first run of each macro require the user's approval in an Ornel
> dialog that the AI cannot press. (3) Scheduled message: at a time the user sets, Ornel
> pastes text the user wrote into a window the user selected. (4) Asking AI without a window:
> an AI judgment step can send the screen at that moment and its question to the Claude Code or
> Codex command-line tool the user installed and signed in to (sent to Anthropic/OpenAI), or to
> an AI program running on the same PC (e.g. Ollama, 127.0.0.1 only). (5) Answering from the
> phone: questions a macro asks the user can also be sent to the user's own Telegram 1:1 chat,
> and the pressed button is read back by polling Telegram (no inbound connection).
> (6) Example image generation is hidden pending review. External generation is off by default.
> For a reviewed, non-sensitive, non-confidential task, the user can approve one request to
> OpenAI with their own synthetic text and image options. The API key stays in the credential
> store and is used for authentication. Local generation never falls back to the API.
>
> Ornel sends nothing to the developer: no telemetry, no accounts, no ads, and no downloaded
> program code. Its license (15-day trial) and update checks go only to the Microsoft Store
> through the Windows Store API.

<details><summary>한국어 (내용 확인용)</summary>

> Ornel은 사용자가 정한 반복 작업을 대신 하는 데스크톱 자동화 도구입니다. 사용자가 녹화하거나
> 설정한 마우스 클릭과 키보드 입력을 재생하고, 화면을 캡처해 이미지·글자(Windows OCR)·QR
> 코드를 찾으며, 사용자의 매크로대로 프로그램 실행·명령 실행·파일 이동/복사/삭제를 합니다.
> 이를 위해 다른 앱에 입력을 보내고, 전역 정지·녹화 단축키(F7–F10, Pause)를 위한 저수준
> 키보드 훅을 쓰고, 다른 창을 캡처해야 하는데, 앱 컨테이너에서는 불가능합니다(컨테이너의 입력
> 주입은 같은 컨테이너에만 닿습니다).
>
> 선택 기능(사용자가 켜기 전에는 모두 꺼져 있음): (1) 사용자 본인의 디스코드 웹훅·텔레그램
> 봇으로 알림(스크린샷 선택). (2) 사용자가 설치한 AI 앱(Claude Desktop, Codex 등) 연결: 연결마다
> 토큰으로 보호되는 이 PC 전용(localhost) 통로로 매크로를 만들고 실행합니다. AI 앱이 부르면 Ornel이
> 본 창 없이 켜질 수 있고, 녹화·화면 캡처·매크로별 첫 실행은 AI가 누를 수 없는 Ornel 승인 창에서
> 사용자가 허락해야 합니다. (3) 예약 전송: 사용자가 정한 시각에, 사용자가 쓴 글을 사용자가 고른
> 창에 붙여 넣습니다. (4) 창 없이 AI에게 묻기: AI 판단 단계가 그 순간 화면과 질문을 사용자가 설치·로그인한
> Claude Code·Codex 명령줄 도구(Anthropic·OpenAI로 전송) 또는 같은 PC의 AI 프로그램(Ollama 등, 127.0.0.1만)에
> 보냅니다. (5) 휴대폰으로 답하기: 매크로가 사람에게 묻는 질문을 사용자 본인의 텔레그램 1:1 대화로도 보내고,
> 누른 버튼을 텔레그램에 물어 받아 옵니다(들어오는 연결 없음).
> (6) 예시 그림 만들기는 검수 중이라 숨겨 두었고 외부 생성은 기본으로 꺼져 있습니다.
> 민감·기밀 정보가 없는 작업임을 확인하면 사람이 직접 쓴 가상 예시와 그림 옵션만 한 번 승인해
> OpenAI에 보낼 수 있습니다. API 키는 보안 키 보관함에 저장해 인증에 씁니다. 로컬 실패 시 외부로 전환하지 않습니다.
>
> 개발자에게는 아무것도 보내지 않습니다: 사용 통계, 계정, 광고, 프로그램 코드 내려받기가 없습니다.
> 업데이트 확인은 Windows 스토어 API로 Microsoft Store에만 묻습니다.

</details>

심사 담당자에게 남기는 "시험 방법"(Notes for certification)은
[`CERTIFICATION_NOTES.md`](CERTIFICATION_NOTES.md)에 따로 있다.

## 6. 미리 각오할 것

- **심사에서 자동화 앱은 한 번 더 본다.** 입력을 재생하고 화면을 캡처하는 앱이라
  개인정보 처리방침 링크와 기능 설명을 꼼꼼히 요구할 가능성이 높다.
- **백신 오탐.** 스토어 서명이 붙으면 크게 줄지만 0이 되진 않는다. 테스터 PC에서
  경고가 떴는지 꼭 물어볼 것.
- 개인정보처리방침 URL은 **제출 필수 항목**이다. Ornel이 아무것도 수집하지 않더라도
  "수집하지 않는다"는 문서를 하나 만들어 어딘가에 올려두어야 한다.
- **"탐지를 피한다"로 읽히는 문구를 넣지 말 것.** 도움말에 "탐지 회피 팁", "게임용"이
  남아 있어 지웠고, "사람처럼 흔들기"는 "매번 조금씩 다르게 움직이기"로 바꿨다.
  `tests/test_store_review_wording.py`가 다시 들어오는 것을 막는다.
- **심사 PC는 대개 영어 Windows다.** 한국어 언어팩이 없으면 한글 글자 인식이 안 되고,
  그 경우 Ornel이 이유를 안내한다. 심사 메모에 이 점을 적어 두었다.

## 7. 아직 안 한 것

- 제출용 `.msix` 포장: Windows SDK(makeappx)가 필요하다. 설치 시험용 폴더는
  `packaging/make_local_install.py`가 만든다
- 개인정보처리방침: 문서(`PRIVACY.md`)는 있다. **웹에 올려 주소를 만드는 것**이 남았다
- 스토어 등록 정보 (설명, 스크린샷, 검색 키워드)
- ~~설치본으로 실제 확인~~ **2026-09-14에 했다**(`Ornel.LocalTest`로 등록 → 확인 → 삭제):
  - 명세서가 설치 단계에서 한 번 거절됐다(0x80080204, 별칭에 Executable만 있고 EntryPoint 없음) → 고침
  - `Ornel.exe` 별칭으로 켜진다 · 패키지 신분이 잡혀 AI 연결 설정에 **별칭 경로**가 적힌다
  - 저장 폴더가 **가상화되지 않는다**: %LOCALAPPDATA% 아래 새 폴더에 저장한 매크로가 진짜 경로에
    생기고 `Packages\...\LocalCache`에는 없다(win32App이 뜻대로 동작)
  - 전역 단축키 F8(저수준 키보드 훅)이 설치본에서도 키를 받는다
  - 별칭을 거친 AI 연결 통로(`--agent-mcp`)에서 도구 37개, health_check 정상
  - (2026-09-15) AI 통로가 꺼진 앱을 **자동으로 켜도** 그 앱이 패키지 신분을 갖는다(별칭으로 켜기 때문)
  - (2026-09-15) **Ornel이 켠 프로그램은 Ornel 패키지에 묶이지 않는다**: ▶️ 프로그램 실행으로 켠 문자표가
    인자 유무(os.startfile / subprocess) 모두 패키지 신분 없음, Ornel을 업데이트·삭제해도 살아 있었다
  - (2026-09-15) **앱이 켜진 채로는 업데이트가 안 된다**(0x80073D02 "사용 중"). 강제 종료를 허락하면
    Ornel 창만 닫히고(켜 둔 프로그램은 남음) 업데이트된다. 스토어가 어느 쪽으로 업데이트하는지는
    확인하지 못했다 - 강제 쪽이면 돌던 매크로·⏰ AI 이어가기 예약이 끊기고 다음 실행 때 자동 저장본 복구창이 뜬다
  - **확인 못 한 것:** 폴더째 등록은 파일이 `build\msix_layout`에서 그대로 돌아서, 스토어의
    **읽기 전용·버전 폴더**(`WindowsApps`)는 흉내내지 못한다. 설치 폴더에 쓰는 코드가 없다는 건
    코드 검사로만 확인했다. 스토어 버전 폴더에서의 최종 확인은 제출 뒤 스토어판으로 한다.
