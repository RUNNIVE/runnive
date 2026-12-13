# 심사 메모 (Notes for certification)

파트너 센터 제출 화면의 **Notes for certification** 칸에 아래 영어 부분을 붙여 넣는다.
심사 담당자가 앱을 **시험할 수 있어야** 통과한다(정책 10.3). 한국어 화면이라 버튼을 못 찾으면
"시험 불가"로 떨어질 수 있어서, 버튼 글자를 한국어 그대로 괄호에 함께 적었다.

**화면을 바꾸면 여기 적힌 버튼 이름도 같이 고칠 것.** 버튼 이름은 2026-09-13 기준
`frontend/index.html`에서 그대로 옮겼다(간단 모드 버튼, 녹화 시작/종료, 녹화 확인 창의 저장 버튼).

---

```text
Ornel is a Windows desktop automation (macro) app. The UI is Korean only. No account,
sign-in, or server is needed. The app is free and
open source (GPL-3.0). There are no purchases, trials or locked features.

QUICK TEST (about 1 minute, uses Notepad):
1. Open Notepad and leave it visible next to Ornel.
2. In Ornel's top bar, click "▶ 간단 모드" (Simple mode).
3. Click the red "● 녹화 시작" (Start recording). Recording begins after a 3-second countdown.
4. Click inside Notepad and type: hello
5. Press F8 to stop recording. In the dialog "녹화한 내용을 확인하세요" (Review recording),
   click "✅ 액션으로 저장" (Save as actions).
6. Click "▶ 실행" (Run) or press F9. Ornel clicks Notepad and types "hello" again.
   Press F10 at any time to stop.

GLOBAL HOTKEYS: F8 stop recording / capture position, F9 run, F10 stop, Pause pause/resume,
F7 freeze the target inspector. They use a low-level keyboard hook; that is why the app
needs runFullTrust.

TEXT RECOGNITION (OCR) uses the Windows OCR languages installed on the PC. On a PC without
the Korean language pack, Korean text cannot be read; Ornel shows a yellow warning with the
Windows setting to change. English text is still read.

OPTIONAL FEATURES (off by default, enable in "⚙️ 설정" / Settings):
- Discord/Telegram notifications: need the tester's own webhook or bot token; not required to test.
- AI app connection (Claude Desktop / Codex via MCP): needs those apps installed; not required to test.
  When an AI app calls Ornel, Ornel may start without its main window and asks for approval in
  a small corner dialog before recording, screen capture, or a macro's first run.
- "⏰ AI 이어가기" (scheduled message): pastes user-written text into a window the user picked,
  at a time the user set.
- "창 없이 묻기" (ask AI without a window): an AI judgment step can send the screen and its
  question to the Claude Code / Codex CLI the user installed and signed in to, or to an AI program
  on the same PC (Ollama, 127.0.0.1 only). Needs those tools; not required to test.
- "📱 질문에 버튼으로 답하기" (answer from Telegram): sends questions a macro asks to the user's own
  Telegram 1:1 chat and polls Telegram for the pressed button. Needs the tester's own bot.
- "📦 내보내기 / 📥 가져오기" (workflow bundle): exports one macro to a .ornel file and imports one
  after showing a safety summary; importing only saves, it never runs the macro.
- Command / program steps: a macro step can run a command or program the user typed into that
  macro.
- App browser and AI browser: web steps open Microsoft Edge (WebView2) controlled by Ornel over a
  local-only debugging port (127.0.0.1); a connected AI app can drive that browser only inside an
  approved session.
- "🤖 AI Computer Use 기록" (index): reads (never changes) the user's own Claude Code / Codex
  history files on this PC to list past screen-automation sessions the user can turn into macros.

GENERATIVE AI (policy 11.16): Ornel contains no AI model. AI features use AI apps the user installed
and signed in to (Claude Desktop/Code, Codex) or a local model (Ollama); their output becomes macro
steps or yes/no judgments the user approves. Problems or inappropriate output can be reported from
"⚙️ 설정 → 🩺 진단 → 🧯 오류 보고 만들기" (opens a mail to contact@runnive.com) or the contact address in the store listing.

UPDATES: Ornel asks the Microsoft Store once a day whether an update exists and installs it silently
only while idle (no run, recording, unsaved edit or schedule in the next 30 minutes). When Windows
closes Ornel for an update or shutdown, Ornel closes without a dialog, keeps an autosave, and has
registered itself (RegisterApplicationRestart "--after-update") to reopen minimized.

PRIVACY: Ornel sends nothing to the developer (no telemetry, no ads). License and update checks
go only to the Microsoft Store through the Windows Store API.
Macros and settings stay in %LOCALAPPDATA%\Ornel on the PC. Data leaves the PC only through the
optional features above, each turned on by the user (see the privacy policy).
```

---

## 한국어 (내용 확인용)

- 계정·로그인·서버 없음. 화면은 한국어만. 무료 오픈소스(GPL-3.0)이고 구매·체험·잠긴 기능이 없다.
- **1분 시험(메모장):** 메모장을 연다 → 상단 "▶ 간단 모드" → "● 녹화 시작"(3초 뒤 시작) →
  메모장을 클릭하고 hello 입력 → F8로 녹화 종료 → "✅ 액션으로 저장" → "▶ 실행" 또는 F9 →
  메모장에 hello가 다시 입력된다. 언제든 F10으로 정지.
- 전역 단축키와 저수준 키보드 훅 → runFullTrust가 필요한 이유.
- 글자 인식은 PC에 설치된 Windows 언어로만 읽는다. 한국어 언어팩이 없으면 한글을 못 읽고,
  Ornel이 노란 경고로 알린다.
- 선택 기능(원격 알림, AI 연결, AI 이어가기, 창 없이 묻기, 텔레그램으로 답하기, 꾸러미)은
  기본 꺼짐이며 시험에 필요 없다.
- 개발자에게 보내는 정보 없음. 업데이트 확인은 Windows 스토어 API로 Microsoft Store에만 묻는다.
  데이터는 `%LOCALAPPDATA%\Ornel`에 남는다.
- 명령·프로그램 실행 단계, 앱·AI 브라우저(127.0.0.1 전용 디버깅 포트), AI Computer Use 기록 색인(읽기만)도 적었다.
- 생성형 AI(정책 11.16): Ornel 안에 AI 모델은 없고 사용자가 설치한 AI를 쓴다. 신고는 🧯 오류 보고 만들기·문의 링크.
- 업데이트: 하루 한 번 묻고 쉬는 때만 조용히 받는다. Windows가 업데이트·종료로 닫으면 묻지 않고 닫히고(자동 저장본은 남김)
  `--after-update`로 최소화해 다시 켜진다.
