// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 영어 화면 - 엔진·서버(파이썬)가 보내 화면에 뜨는 글(2026-12-08, 출시_전_할일 §1-1).
// tools/i18n/pylits.py로 backend·엔진의 한국어 글을 뽑아 옮긴 것. 손으로 고쳐도 된다.
// text: 통째 글 / patterns: 이름·숫자가 끼는 글({0} 자리 → $1, 자리의 한국어도 사전에 있으면 옮겨진다) /
// parts: 다른 글 뒤에 이어 붙는 조각(" (경고 3개)" 등).
(function () {
    const en = window.ORNEL_I18N.en;
    Object.assign(en.text, {
        "다른 작업이 진행 중입니다. 끝난 뒤 다시 시도하세요.": "Another task is in progress. Try again when it finishes.",
        "장면 미리보기를 닫은 뒤 매크로를 실행하세요.": "Close the scene preview before starting the macro.",
        "장면을 정지하는 중 · F8 / F10": "Stopping capture · F8 / F10",

        "장면 한도에 도달했습니다 · 동작 녹화 중 · F8 / F10": "Scene limit reached · Recording actions · F8 / F10",
        "장면을 저장하지 못했습니다 · 동작 녹화 중 · F8 / F10": "Scene capture failed · Recording actions · F8 / F10",
        "장면 일시정지 · Pause · F8 / F10": "Scenes paused · Pause · F8 / F10",
        "장면 중단 · 동작 일시정지 · F8 / F10": "Scenes stopped · Actions paused · F8 / F10",

 "내용 변경": "Replace text",
 "AI가 조건에 따라 한 동작이라, 실제로 했는지 기록만으로 알 수 없습니다. 이 동작이 필요한지 확인하세요.": "The AI did this only under a condition, so the record alone can't show whether it really happened. Check whether you need this action.",
 "비밀번호로 보이는 칸에 키로 입력한 글자라 매크로에 저장하지 않습니다.": "This looks like a password field typed key by key, so it isn't saved in the macro.",
 "AI가 창을 여러 개 사용했는데, 이 동작을 어느 창에서 했는지 기록에 없습니다.": "The AI used several windows, and the record doesn't show which window this action was in.",
 "스크롤한 양이 휠 100칸보다 많아 한 단계로 할 수 없습니다.": "The scroll was more than 100 wheel notches, so it can't be done in one step.",
 "텍스트를 입력하면서 Enter 키를 누르거나 입력란을 비우는 등 다른 동작을 함께 했습니다.": "While entering text, the AI also did something else, such as pressing Enter or clearing the field.",
 "파일에서 찾을 텍스트가 필요합니다.": "The text to find in the file is required.",
 "Git for Windows를 설치하세요": "install Git for Windows",
 "PowerShell 7을 설치하세요": "install PowerShell 7",
 "텍스트 변경": "Replace text",
 "찾을 텍스트가 비어 있습니다.": "The text to find is empty.",
 "찾을 텍스트가 파일에 없습니다 - 파일 내용이 달라졌을 수 있습니다.": "The text to find isn't in the file - the file may have changed.",
 "op=replace에는 find=\"찾을 텍스트\"가 필요합니다.": "op=replace needs find=\"text to find\".",
 "이번 실행은 모두 진행": "Go ahead for the rest of this run",
 "명령 실행(무엇을 할지 RUNNIVE가 알 수 없음)": "Run command (RUNNIVE can't tell what it will do)",
 "(빈 값)": "(empty)",
 "명령 창이나 스크립트를 여는 프로그램 실행": "Launches a program that opens a command window or a script",
 "직접 표시함": "Marked by you",
 "AI 연결 정보를 읽을 수 없습니다:": "Couldn't read the AI connection info:",
 "지원하지 않는 AI 앱입니다:": "This AI app isn't supported:",
 "agent_cli.py를 읽을 수 없습니다:": "Couldn't read agent_cli.py:",
 "출력 없음": "No output",
 "최신 MCP 계약 지문을 계산할 수 없습니다:": "Couldn't compute the latest MCP contract fingerprint:",
 "Codex 설정에 사용자가 만든 RUNNIVE 항목이 이미 있어 자동으로 변경하지 않았습니다.": "Codex settings already have a RUNNIVE entry you made, so it wasn't changed automatically.",
 "이 PC에서 Claude Code CLI를 찾지 못했습니다. Claude Code를 설치한 뒤 다시 연결하세요.": "Claude Code CLI wasn't found on this PC. Install Claude Code, then connect again.",
 "Claude Code 명령을 실행하지 못했습니다:": "Couldn't run the Claude Code command:",
 "Claude Code에 사용자가 만든 'ornel' MCP 항목이 이미 있어 자동으로 변경하지 않았습니다.": "Claude Code already has an 'ornel' MCP entry you made, so it wasn't changed automatically.",
 "Claude Code에 RUNNIVE를 등록하지 못했습니다:": "Couldn't register RUNNIVE with Claude Code:",
 "Claude 설정 파일을 읽을 수 없어 수정하지 않았습니다:": "Couldn't read the Claude settings file, so it wasn't changed:",
 "Claude 설정 파일이 JSON 객체가 아닙니다.": "The Claude settings file isn't a JSON object.",
 "Claude의 mcpServers 설정이 객체가 아닙니다.": "Claude's mcpServers setting isn't an object.",
 ", 오류:": ", error:",
 "연결 설정을 저장했습니다. AI 앱을 다시 시작하면 연결이 완료됩니다.": "Connection settings saved. Restart the AI app to finish connecting.",
 "종료 코드": "Exit code",
 "지원하지 않는 권한입니다:": "This permission isn't supported:",
 "AI가 RUNNIVE에 접속했지만 RUNNIVE 도구를 사용하지 않고 있습니다. AI 앱에서 RUNNIVE 도구가 보이는지 확인하세요 - 도구가 보이지 않으면 AI가 RUNNIVE를 사용하지 못해 작업이 느려집니다.": "The AI is reaching RUNNIVE but isn't using the MCP tools. Check that the RUNNIVE tools show up in the AI app - without them, the AI digs through source code and works around it much more slowly.",
 "연결을 저장한 기록은 있지만 지금 AI 앱 설정 파일에는 RUNNIVE가 없습니다. AI 앱을 종료한 뒤 [연결]을 다시 눌러 주세요.": "A saved connection is on record, but RUNNIVE isn't in the AI app's settings file now. Close the AI app and press [Connect] again.",
 "AI 앱 설정 파일을 확인할 수 없습니다:": "Couldn't check the AI app's settings file:",
 "AI 앱이 이전 버전의 RUNNIVE 연결로 실행 중입니다. AI 앱을 다시 시작하세요.": "The AI app is running with an old RUNNIVE connection. Restart the AI app.",
 "전에는 정상으로 통신했지만 지금은 AI 앱과 연결이 끊겨 있습니다. AI 앱을 켜면 다시 이어집니다.": "It worked before, but the AI app is disconnected now. It reconnects when you open the AI app.",
 "사용 가능합니다. AI 앱과 연결돼 있습니다.": "Ready. Connected to the AI app.",
 "연결을 등록했지만 아직 통신하지 못했습니다. AI 앱에서 RUNNIVE 도구가 보이는지 확인하세요 - 보이지 않으면 AI 앱을 완전히 종료했다가 다시 켜야 합니다.": "The connection was set up a while ago but hasn't talked even once. Check that the RUNNIVE tools show up in the AI app - if not, fully close the AI app and open it again.",
 "등록됐습니다. AI 앱을 다시 시작하면 사용할 수 있습니다.": "Registered. Restart the AI app to use it.",
 "아직 연결되지 않았습니다. [연결]을 눌러 AI 앱에 RUNNIVE를 등록하세요.": "Not connected yet. Press [Connect] to register RUNNIVE with the AI app.",
 "손상된 연결 목록을 보관하고 연결 토큰을 초기화한 뒤 설정을 복구했습니다.": "Archived the damaged connection list, reset the connection tokens, and restored the settings.",
 "RUNNIVE가 관리하는 연결 설정을 다시 저장했습니다.": "Saved the RUNNIVE-managed connection settings again.",
 "복구할 RUNNIVE 연결 설정이 없습니다.": "There are no RUNNIVE connection settings to restore.",
 "복구 방법 저장소를 읽을 수 없습니다:": "Couldn't read the recovery store:",
 "failure_signature가 필요합니다.": "failure_signature is required.",
 "복구 패치가 비어 있습니다.": "The recovery patch is empty.",
 "자동 복구 방법": "Automatic recovery",
 "복구 방법을 찾을 수 없습니다.": "Recovery not found.",
 "실패 기록을 찾을 수 없습니다:": "Failure record not found:",
 "수정할 매크로를 지정해야 합니다.": "Choose the workflow to fix.",
 "수정안을 만들 때 읽은 매크로 지문이 필요합니다.": "The workflow fingerprint read when the fix was made is required.",
 "수정안 내용이 비어 있습니다.": "The proposed fix is empty.",
 "보안 키를 가리지 못해 매크로 내용을 보내지 않았습니다. RUNNIVE를 다시 켠 뒤 시도하세요.": "The macro wasn't sent because its security keys couldn't be hidden. Restart RUNNIVE and try again.",
 "무엇을 왜 수정하는지 입력해야 사용자가 판단할 수 있습니다.": "Say what to fix and why so a person can decide.",
 "사용자가 답하지 않은 수정안이 이미 많습니다.": "There are already many proposed fixes nobody has answered.",
 "수정안을 찾을 수 없습니다. 시간이 지나 사라졌을 수 있습니다.": "Proposed fix not found. It may have expired.",
 "수정안을 찾을 수 없습니다. 이미 처리됐거나 시간이 지나 사라졌을 수 있습니다.": "Proposed fix not found. It may have been handled already or expired.",
 "수정안을 찾을 수 없습니다.": "Proposed fix not found.",
 "알 수 없는 상태입니다:": "Unknown status:",
 "있나 확인": "Check it exists",
 "실행 인자": "Arguments",
 "목적지": "Destination",
 "저장할 내용": "Content to write",
 "외부로 전송하는 알림 내용": "Notification text sent out",
 "웹 주소": "Web address",
 "강제로 끌 프로그램": "Program to force-close",
 "이어쓰기": "Append",
 "(빈 스크립트)": "(empty script)",
 "(대상 없음)": "(no target)",
 "(내용 없음)": "(no content)",
 "· 스크린샷 포함": "· includes a screenshot",
 "(이름 없음)": "(no name)",
 "(경로 없음)": "(no path)",
 "실행 승인 기록을 읽을 수 없습니다:": "Couldn't read the run approval record:",
 "승인 대기 중인 실행 요청이 없습니다.": "No run requests are waiting for approval.",
 "매크로 이름에는 파일명만 사용할 수 있습니다.": "A macro name can only be a file name.",
 "매크로를 찾을 수 없습니다:": "Macro not found:",
 "실행 가능한 형식은 .json 또는 .ams입니다.": "Only .json or .ams files can run.",
 "매크로를 읽을 수 없습니다:": "Couldn't read the macro:",
 "RUNNIVE 매크로 파일이 아닙니다:": "Not a RUNNIVE macro file:",
 "현재 편집 중인 매크로": "Macro being edited now",
 "구성 점검 실패:": "Setup check failed:",
 "RUNNIVE 편집 엔진이 아직 준비되지 않았습니다.": "The RUNNIVE editing engine isn't ready yet.",
 "앞뒤 공백을 제외하면 같은 입력 이름이 여러 개입니다:": "Several inputs have the same name once spaces are trimmed:",
 "매크로에 필요한 입력값이 없습니다:": "The macro is missing a required input:",
 "매크로에서 사용하지 않는 입력값입니다:": "This input isn't used by the macro:",
 "실행이 완료되지 않았습니다.": "The run didn't finish.",
 "진행 중": "In progress",
 "시간 초과": "Timed out",
 "매크로 실행이 중단되었습니다.": "The macro run was interrupted.",
 "실행 상태 감시가 중단되었습니다:": "Run monitoring stopped:",
 "AI 판단을 기다리고 있습니다.": "Waiting for an AI decision.",
 "앱 질문 창에서 사용자의 답을 기다립니다:": "Waiting for a person's answer in the app's question window:",
 "실행 기록을 찾을 수 없습니다:": "Run record not found:",
 "현재 화면 판단 체크포인트가 없습니다.": "There's no screen decision checkpoint now.",
 "화면이 변경되는 중이었다면 refresh=true로 새 화면을 다시 받을 수 있습니다.": "If the screen was changing, use refresh=true to get a fresh screen.",
 "이 판단 지점의 화면 다시 보기를 다 사용했습니다.": "All screen refreshes for this decision point are used up.",
 "감지됨": "Detected",
 "감지되지 않음": "Not detected",
 "AI 실행": "AI run",
 "매크로 스냅샷을 실행 엔진에 적용하지 못했습니다.": "Couldn't apply the macro snapshot to the run engine.",
 "매크로에 정의되지 않은 변수입니다:": "This variable isn't defined in the macro:",
 "실행 모드는 live 또는 rehearsal이어야 합니다.": "Run mode must be live or rehearsal.",
 "저장하지 않은 매크로는 리허설로만 실행할 수 있습니다.": "An unsaved macro can only run as a rehearsal.",
 "승인 전 시험 실행은 저장 전 내용을 실제로 실행할 때만 사용합니다.": "A pre-approval test run is only for really running content that isn't saved yet.",
 "다른 에이전트 매크로가 실행 중이거나 정리 중입니다.": "Another agent macro is running or being cleaned up.",
 "RUNNIVE가 아직 준비되지 않았습니다.": "RUNNIVE isn't ready yet.",
 "앱에서 매크로가 이미 실행 중입니다.": "A macro is already running in the app.",
 "화면 녹화 준비 또는 녹화 중에는 에이전트 매크로를 실행할 수 없습니다.": "Agent macros can't run while screen recording is starting or running.",
 "좌표·키 입력 캡처 중에는 에이전트 매크로를 실행할 수 없습니다. ESC로 캡처를 종료하세요.": "Agent macros can't run while capturing a position or key. Press ESC to finish capturing.",
 "확인한 뒤 매크로가 변경됐습니다. 다시 확인이 필요합니다.": "The macro changed after it was checked. It needs checking again.",
 "이 조건이 충족되었습니까?": "Is this condition met?",
 "실행 준비 중": "Getting ready to run",
 "실행할 수 있는 사이클이 없습니다.": "There's no cycle that can run.",
 "실행 시작 실패 후 입력 엔진을 정리하고 있습니다.": "Cleaning up the input engine after the run failed to start.",
 "매크로 실행을 시작하지 못했습니다:": "Couldn't start the macro run:",
 "매크로 실행 상태 감시를 시작하지 못했습니다:": "Couldn't start monitoring the macro run:",
 "이 실행 엔진은 종료 조건 검증을 지원하지 않습니다.": "This run engine doesn't support checking end conditions.",
 "지원하지 않는 출력 source입니다:": "Unsupported output source:",
 "결과 변수를 찾을 수 없습니다:": "Result variable not found:",
 "요청한 실행 결과를 만들지 못했습니다:": "Couldn't produce the requested run result:",
 "매크로 실행이 완료되었습니다.": "The macro run finished.",
 "매크로 실행은 끝났지만 성공 조건을 통과하지 못했습니다.": "The macro run ended, but it didn't pass the success check.",
 "매크로 실행은 끝났지만 성공 여부를 확인하지 못했습니다.": "The macro run ended, but success couldn't be checked.",
 "매크로 실행이 끝났습니다.": "The macro run ended.",
 "기록을 가리지 못해 내용을 전송하지 않습니다.": "The record couldn't be masked, so its content isn't sent.",
 "사용자가 시작한 실행이 끝났습니다.": "The run a person started has ended.",
 "사용자": "User",
 "사용자가 시작한 실행입니다.": "A person started this run.",
 "이 실행은 현재 활성 상태가 아닙니다.": "This run isn't active now.",
 "이 실행을 이미 중지하고 있습니다.": "This run is already stopping.",
 "중지 요청에 실패해 실행 상태를 계속 확인합니다:": "The stop request failed, so the run is still being watched:",
 "매크로를 중지하지 못했습니다:": "Couldn't stop the macro:",
 "신호를 받을 에이전트 매크로가 실행 중이 아닙니다.": "No agent macro is running to receive the signal.",
 "현재 매크로에 정의되지 않은 신호입니다:": "This signal isn't defined in the current macro:",
 "이 실행은 다른 AI 연결이 시작했습니다. 실행을 시작한 AI나 사용자만 답하거나 정지할 수 있습니다.": "Another AI connection started this run. Only the side that started it can answer or stop it.",
 "이 실행은 AI 판단을 기다리고 있지 않습니다.": "This run isn't waiting for an AI decision.",
 "현재 대기 중인 체크포인트 ID와 일치하지 않습니다.": "Doesn't match the ID of the checkpoint waiting now.",
 "체크포인트 변수 값은 이름:숫자 객체여야 합니다.": "Checkpoint variable values must be a name:number object.",
 "리허설 조건 응답에는 변수 값을 적용할 수 없습니다.": "A rehearsal condition answer can't set variable values.",
 "현재 체크포인트에 없는 변수입니다:": "This variable isn't in the current checkpoint:",
 "리허설 조건에는 detected(참/거짓)로 답하세요.": "Answer rehearsal conditions with detected (true/false).",
 "detected와 value가 서로 다릅니다.": "detected and value don't agree.",
 "AI 판단을 실행 엔진이 받지 못했습니다.": "The run engine didn't receive the AI decision.",
 "매크로 이름에는 폴더 경로·예약 문자·맨 앞 밑줄을 사용할 수 없습니다.": "A workflow name can't contain folder paths, reserved characters, or a leading underscore.",
 "매크로 형식은 .ams 또는 .json이어야 합니다.": "The workflow format must be .ams or .json.",
 "매크로를 찾을 수 없습니다:": "Workflow not found:",
 "매크로를 읽을 수 없습니다:": "Couldn't read the workflow:",
 "입력은 매크로 본문의 input 줄이 정합니다. 메타데이터 input_schema가 본문과 다릅니다 — 본문의 input 줄을 수정하세요.": "Inputs are set by the input lines in the workflow body. The metadata input_schema differs from the body - fix the input lines in the body.",
 "매크로를 해석할 수 없습니다:": "Couldn't parse the workflow:",
 "🔐 보안 키 보관함에 저장된 값과 같은 텍스트를 ●로 가렸습니다(직접 적었거나 녹화 중 입력한 비밀번호). 가린 위치를 그대로 두면 저장할 때 원래 값을 유지합니다 - 그 사이에 키를 입력하거나 제외하면 저장하지 않습니다.": "Text matching a value saved in 🔐 secrets was hidden with ● (a password typed directly or recorded). Leave the hidden spots as they are and saving keeps the real value - adding or removing keys between them blocks the save.",
 "보안 키 보관함에 저장된 값과 같은 텍스트를 ●로 가렸습니다(직접 적었거나 녹화 중 입력한 비밀번호). 가린 위치를 그대로 두면 저장할 때 원래 값을 유지합니다 - 그 사이에 키를 입력하거나 제외하면 저장하지 않습니다.": "Text matching a value saved in secrets was hidden with ● (a password typed directly or recorded). Leave the hidden spots as they are and saving keeps the real value - adding or removing keys between them blocks the save.",
 "🔐 키 입력에 ●가 포함되어 있습니다. 가려진 키를 복사해 붙여넣으면 실제 키 대신 ●가 입력됩니다 - ${비밀:이름} 붙여넣기로 변경하세요.": "🔐 The key input contains ●. If it was copied from hidden text, it types ● instead of the real key - use a ${비밀:name} paste instead.",
 "키 입력에 ●가 포함되어 있습니다. 가려진 키를 복사해 붙여넣으면 실제 키 대신 ●가 입력됩니다 - ${비밀:이름} 붙여넣기로 변경하세요.": "The key input contains ●. If it was copied from hidden text, it types ● instead of the real key - use a ${비밀:name} paste instead.",
 "가린 텍스트(●)가 원래 어느 값이었는지 확실하지 않아 저장하지 않았습니다. 가린 위치는 읽은 그대로 두고 다른 곳만 수정하거나, 그 키 입력을 모두 삭제하고 ${비밀:이름} 붙여넣기로 변경하세요.": "Not saved: it isn't clear which value the hidden text (●) stood for. Leave hidden spots as they were and edit elsewhere, or delete those key inputs and use a ${비밀:name} paste.",
 "가린 값을 되돌린 내용을 글로 변환하지 못해 저장하지 않았습니다.": "Not saved: the content with its hidden values restored couldn't be written as script.",
 "매크로 데이터는 객체여야 합니다.": "Workflow data must be an object.",
 "저장 전에 최신 매크로 지문이 필요합니다.": "The latest workflow fingerprint is required before saving.",
 "매크로가 조회 후 변경되었습니다. 다시 읽고 수정해 주세요.": "The workflow changed after it was read. Read it again and edit.",
 "변경된 매크로를 검증할 수 없습니다:": "Couldn't validate the changed workflow:",
 "같은 이름의 매크로가 이미 있습니다:": "A workflow with the same name already exists:",
 "기존 매크로를 교체하려면 최신 지문이 필요합니다.": "Replacing an existing workflow needs the latest fingerprint.",
 "매크로가 조회 후 변경되었습니다. 다시 읽고 교체해 주세요.": "The workflow changed after it was read. Read it again and replace it.",
 "매크로를 저장할 글로 만들지 못했습니다:": "Couldn't turn the workflow into text to save:",
 "간단 단계를 .ams로 번역하지 못했습니다:": "Couldn't translate the simple steps into .ams:",
 "기존 매크로를 변경하려면 최신 지문이 필요합니다.": "Changing an existing workflow needs the latest fingerprint.",
 "매크로가 조회한 뒤 변경되었습니다. 다시 읽고 요청해 주세요.": "The workflow changed after it was read. Read it again and send the request.",
 "매크로 카탈로그를 읽을 수 없습니다:": "Couldn't read the workflow catalog:",
 "input_schema는 입력 이름을 키로 하는 객체여야 합니다.": "input_schema must be an object keyed by input name.",
 "input_schema의 입력 이름은 비어 있지 않은 문자열이어야 합니다.": "Input names in input_schema must be non-empty strings.",
 "알 수 없는 매크로 메타데이터 필드입니다:": "Unknown workflow metadata field:",
 "output_schema는 결과 이름을 키로 하는 객체여야 합니다.": "output_schema must be an object keyed by result name.",
 "safety는 normal 또는 confirmation_required여야 합니다.": "safety must be normal or confirmation_required.",
 "존재하지 않는 성공 조건입니다:": "This success condition doesn't exist:",
 "AI 판단·프로그램 신호는 종료 성공 조건으로 사용할 수 없습니다:": "AI decisions and program signals can't be used as end success conditions:",
 "매크로 변수 데이터는 객체여야 합니다.": "Workflow variable data must be an object.",
 "작업과 일치하는 매크로를 찾을 수 없습니다:": "No workflow matches the task:",
 "비슷한 매크로가 여러 개입니다. 더 구체적인 이름을 사용해 주세요.": "Several workflows are similar. Use a more specific name.",
 "정의되지 않은 입력값입니다:": "This input isn't defined:",
 "필수 입력값이 없습니다:": "A required input is missing:",
 "패치 전에 최신 매크로 지문이 필요합니다.": "The latest workflow fingerprint is required before patching.",
 "매크로가 조회한 뒤 변경되었습니다. 다시 읽고 수정해 주세요.": "The workflow changed after it was read. Read it again and edit.",
 "새로 만들기": "New",
 "브라우저 기록을 매크로로 저장": "Save browser trace as a macro",
 "녹화를 매크로에 저장": "Save recording to the macro",
 "안전 설정 낮추기": "Lower safety settings",
 "AI가 새 매크로를 저장하려고 합니다": "The AI wants to save a new macro",
 "AI가 매크로 전체를 덮어쓰려고 합니다": "The AI wants to overwrite a whole macro",
 "AI가 매크로를 수정하려고 합니다": "The AI wants to edit a macro",
 "AI가 복구 방법으로 매크로를 수정하려고 합니다": "The AI wants to edit a macro with a recovery",
 "AI가 브라우저 기록을 매크로로 저장하려고 합니다": "The AI wants to save a browser trace as a macro",
 "AI가 매크로에 조건을 추가하려고 합니다": "The AI wants to add a condition to a macro",
 "AI가 녹화한 동작을 매크로에 저장하려고 합니다": "The AI wants to save recorded actions to a macro",
 "AI가 매크로의 안전 설정을 낮추려고 합니다": "The AI wants to lower a macro's safety settings",
 "⚠ 웹페이지 안 스크립트": "⚠ Script inside a web page",
 "웹페이지 안 스크립트": "Script inside a web page",
 "📤 PC 밖으로 알림": "📤 Notification outside this PC",
 "PC 밖으로 알림": "Notification outside this PC",
 "🌐 웹페이지 동작": "🌐 Web page action",
 "웹페이지 동작": "Web page action",
 "30분 동안 승인하지 않아 요청이 사라졌습니다. 필요하면 다시 요청하세요.": "The request expired after 30 minutes without approval. Ask again if needed.",
 "이미 시험 실행 중입니다. 끝날 때까지 기다려 주세요.": "A test run is already going. Wait until it finishes.",
 "이 저장 요청은 미리 실행해 볼 수 없습니다.": "This save request can't be tried out first.",
 "시험 실행이 끝난 뒤에 답해 주세요(F10으로 정지할 수 있습니다).": "Answer after the test run ends (F10 stops it).",
 "승인 대기 중인 저장 요청이 없습니다.": "No save requests are waiting for approval.",
 "사용자가 저장을 거절했습니다. 변경된 내용이 없습니다.": "The user declined the save. Nothing changed.",
 "승인했지만 저장하지 못했습니다(아무것도 변경되지 않았습니다).": "Approved, but it couldn't be saved (nothing changed).",
 "사용자가 승인해 저장했습니다.": "Approved by the user and saved.",
 "해당 저장 요청이 없습니다.": "No such save request.",
 "트레이의 Claude 아이콘을 오른쪽 클릭해 종료(Quit)를 누른 뒤 다시 켜 주세요.": "Right-click the Claude icon in the tray, choose Quit, then open it again.",
 "시작 메뉴에서 Claude를 켜 주세요.": "Open Claude from the Start menu.",
 "Codex 앱": "Codex app",
 "작업 표시줄 오른쪽 아래 트레이에서 Codex를 종료한 뒤(없으면 작업 관리자에서) 다시 켜 주세요.": "Quit Codex from the tray at the bottom right of the taskbar (or from Task Manager if it isn't there), then open it again.",
 "시작 메뉴에서 Codex를 켜 주세요.": "Open Codex from the Start menu.",
 "창이 제시간에 표시되지 않았습니다": "The window didn't open in time",
 "RUNNIVE 앱 브라우저를 켜지 못했습니다:": "Couldn't start the RUNNIVE app browser:",
 "이 브라우저 창은 명령을 받을 수 없습니다. 브라우저를 껐다 켜 주세요.": "This browser window can't take commands. Close the browser and open it again.",
 "RUNNIVE 앱 브라우저가 닫혀 있습니다.": "The RUNNIVE app browser is closed.",
 "RUNNIVE 앱 브라우저가 응답하지 않습니다.": "The RUNNIVE app browser isn't responding.",
 "RUNNIVE 앱 브라우저가 도중에 닫혔습니다.": "The RUNNIVE app browser closed partway through.",
 "매크로가 정지되어 브라우저 작업을 기다리지 않습니다.": "The macro stopped, so it won't wait for the browser task.",
 "RUNNIVE 앱 브라우저를 켤 수 없습니다 — 필요한 부품(Playwright)이 설치되어 있지 않습니다.": "Can't start the RUNNIVE app browser - a required part (Playwright) isn't installed.",
 "RUNNIVE 앱 브라우저에 연결하지 못했습니다:": "Couldn't connect to the RUNNIVE app browser:",
 "RUNNIVE 브라우저를 꺼 두었습니다. ⚙️ 설정 → 실행 → RUNNIVE 브라우저에서 켜세요.": "The RUNNIVE browser is turned off. Turn it on in ⚙️ Settings → Run → RUNNIVE browser.",
 "RUNNIVE 브라우저를 꺼 두었습니다. 설정 → 실행 → RUNNIVE 브라우저에서 켜세요.": "The RUNNIVE browser is turned off. Turn it on in Settings → Run → RUNNIVE browser.",
 "로그인 유지 표시 파일을 수정하지 못했습니다:": "Couldn't update the stay-signed-in marker file:",
 "🌐 RUNNIVE 브라우저:": "🌐 RUNNIVE browser:",
 "RUNNIVE 브라우저:": "RUNNIVE browser:",
 "로그인·사이트 세션 정보를 삭제하지 못했습니다(다음에 켤 때 다시 삭제합니다):": "Couldn't clear sign-in and site session data (it will be cleared next time it starts):",
 "알 수 없는 이동입니다:": "Unknown navigation:",
 "알 수 없는 앱 브라우저 방식입니다:": "Unknown app browser mode:",
 "브라우저가 꺼져 있습니다.": "The browser is off.",
 "알 수 없는 화면 크기입니다:": "Unknown screen size:",
 "브라우저 데이터를 삭제하지 못했습니다:": "Couldn't clear the browser data:",
 "리허설: 여기에 입력할 예정": "Rehearsal: would type here",
 "리허설: 여기를 누를 예정": "Rehearsal: would click here",
 "알 수 없는 삭제 범위:": "Unknown clearing scope:",
 "브라우저 데이터 삭제가 60초 안에 끝나지 않았습니다.": "Clearing browser data didn't finish within 60 seconds.",
 "알 수 없는 명령:": "Unknown command:",
 "인증 실패": "Authentication failed",
 "서버 오류": "Server error",
 "정지했습니다.": "Stopped.",
 "실행을 시작하지 못했습니다:": "Couldn't start the run:",
 "실행 중입니다.": "Running.",
 "일시정지했습니다.": "Paused.",
 "적용하지 못했습니다:": "Couldn't apply it:",
 "스레드": "Thread",
 "주 스레드": "Main thread",
 "(오래된 앞부분은 크기 제한으로 삭제했습니다)": "(older parts were removed to keep the size down)",
 "(개발판)": "(dev build)",
 "(네이티브 충돌 기록 있음)": "(native crash record present)",
 "최근 오류:": "Recent errors:",
 "최근 오류 기록은 없습니다.": "No recent errors on record.",
 "무엇을 하던 중이었는지 한두 줄 입력해 주세요:": "Please write a line or two about what you were doing:",
 "보안 키 보관함 파일을 읽을 수 없습니다:": "Couldn't read the secrets file:",
 "보안 키 이름은 1~64자여야 합니다.": "A secret name must be 1-64 characters.",
 "이름에 중괄호는 사용할 수 없습니다.": "Names can't contain curly braces.",
 "값이 비어 있습니다.": "The value is empty.",
 "보안 키 보관함에 없는 이름입니다:": "Secret not found:",
 "AI가 매크로를 저장·수정할 때(직접 승인으로)": "When the AI saves or edits a macro (set to direct approval)",
 "AI에게 표시할 도구(핵심으로)": "Tools the AI can see (set to core)",
 "AI가 보는 화면 범위(맨 앞 창으로)": "Screen area the AI sees (set to front window)",
 "매크로 단축키(비움)": "Macro shortcuts (cleared)",
 "실행 중 동작의 모든 매크로 기본값(처음 값으로)": "While-running defaults for all macros (back to original)",
 "알 수 없는 요청입니다.": "Unknown request.",
 "모든 매크로의 기본값을 변경했습니다": "Changed the default for all macros",
 "이 매크로에만 적용했습니다": "Applied to this macro only",
 "모든 매크로 기본값을 따릅니다": "Follows the default for all macros",
 "알 수 없는 설정입니다.": "Unknown setting.",
 "기본값을 저장하지 못했습니다.": "Couldn't save the values.",
 "로그인 뒤 예약 다시 켜기(끔)": "Re-enable schedules after sign-in (off)",
 "AI 질문 상한 - 실행 한 번에(기본 20번으로)": "AI question limit per run (reset to the default 20)",
 "AI 질문 상한 - 하루에(기본 100번으로)": "AI question limit per day (reset to the default 100)",
 "형식이 다릅니다": "The format is different",
 "백업 파일은 RUNNIVE 데이터 폴더 밖에 저장하세요.": "Save the backup file outside the RUNNIVE data folder.",
 "RUNNIVE 백업 파일이 아닙니다:": "Not a RUNNIVE backup file:",
 "RUNNIVE 백업 파일이 아닙니다(안내 파일이 없습니다).": "Not a RUNNIVE backup file (the info file is missing).",
 "RUNNIVE 백업 파일이 아닙니다.": "Not a RUNNIVE backup file.",
 "더 새로운 RUNNIVE가 만든 백업입니다. RUNNIVE를 업데이트한 뒤 복원하세요.": "This backup was made by a newer RUNNIVE. Update RUNNIVE, then restore.",
 "백업이 너무 큽니다(파일 수나 크기가 한도를 넘습니다).": "The backup is too large (too many files or over the size limit).",
 "사용 안 함": "Not in use",
 "사용 중 (프로세스 확인 불가)": "In use (couldn't check the process)",
 "사용 중 (PID 확인 불가)": "In use (couldn't check the PID)",
 "프로세스 이름 확인 불가": "Couldn't check the process name",
 "RUNNIVE 시작 실패 보고서": "RUNNIVE startup failure report",
 "생성 시각:": "Created:",
 "오류:": "Error:",
 "설치되지 않음": "Not installed",
 "실행 형태:": "Run type:",
 "패키징된 exe": "Packaged exe",
 "소스 실행": "Run from source",
 "이 파일은 자동 전송되지 않습니다. 문제를 제보할 때 직접 전송해 주세요.": "This file isn't sent automatically. Send it yourself when you report the problem.",
 "전체 이동": "Move all",
 "매크로": "Macro",
 "제안만 함": "Suggested only",
 "아직 적용되지 않았습니다": "Not applied yet",
 "리허설함": "Rehearsed",
 "확인만 했고 적용되지 않았습니다": "Checked only, not applied",
 "매크로가 실제로 변경됐습니다": "The macro was actually changed",
 "취소됨": "Canceled",
 "사용자가 적용하지 않았습니다": "The user didn't apply it",
 "되돌림": "Reverted",
 "적용했다가 이전 버전으로 복원했습니다": "Applied, then reverted to the previous version",
 "이 실패는 AI 수정이 적용되었습니다.": "An AI fix was applied for this failure.",
 "AI가 살펴봤지만 아직 적용된 수정은 없습니다.": "The AI looked at it, but no fix has been applied yet.",
 "화면을 보며 수리": "Repaired while watching the screen",
 "저장된 자료로 분석": "Analyzed from saved data",
 "수정한 곳": "What was fixed",
 "이유": "Reason",
 "복원할 버전": "Version to revert to",
 "이름 없는 매크로": "Unnamed macro",
 "· 리허설": "· rehearsal",
 "하려던 동작": "Intended action",
 "시작 후": "after start",
 "RUNNIVE 빌드": "RUNNIVE build",
 "소스 리비전": "Source revision",
 "DPI 인식": "DPI awareness",
 "연결된 창 영역": "Bound window area",
 "매크로 구성": "Macro setup",
 "PC 안 AI(Ollama 등)": "AI on this PC (Ollama, etc.)",
 "PC 안 AI 주소를 읽지 못했습니다:": "Couldn't read the local AI address:",
 "PC 안 AI 주소는 이 PC(127.0.0.1 또는 localhost)와 포트만 입력할 수 있습니다. 예: http://127.0.0.1:11434": "The local AI address can only be this PC (127.0.0.1 or localhost) with a port. E.g. http://127.0.0.1:11434",
 "다른 주소로 넘기는 응답은 따르지 않습니다": "Responses that redirect to another address aren't followed",
 "PC 안 AI에 연결하지 못했습니다. Ollama가 켜져 있는지, 주소가 맞는지 확인하세요.": "Couldn't connect to the local AI. Check that Ollama is running and the address is right.",
 "PC 안 AI의 응답을 읽지 못했습니다(Ollama 방식 주소인가요?).": "Couldn't read the local AI's response (is it an Ollama-style address?).",
 "PC 안 AI의 응답 형식이 다릅니다.": "The local AI's response has an unexpected shape.",
 "PC 안 AI의 모델 이름이 비어 있습니다. ⚙️ 설정 → AI 연결 → 창 없이 질문에서 입력해 주세요(예: gemma3).": "The local AI model name is empty. Enter it in ⚙️ Settings → AI connections → Ask without a window (e.g. gemma3).",
 "PC 안 AI의 모델 이름이 비어 있습니다. 설정 → AI 연결 → 창 없이 질문에서 입력해 주세요(예: gemma3).": "The local AI model name is empty. Enter it in Settings → AI connections → Ask without a window (e.g. gemma3).",
 "판단이 취소되었습니다.": "The decision was canceled.",
 "실행 파일을 열 수 없습니다:": "Can't open the program:",
 "답이 정해진 JSON 형식이 아닙니다:": "The answer isn't in the expected JSON shape:",
 "답이 정해진 JSON 형식이 아닙니다.": "The answer isn't in the expected JSON shape.",
 "사용 한도": "usage limit",
 "사용량 한도": "usage cap",
 "Claude 구독의 사용 한도에 도달했습니다. 한도가 풀릴 때까지 Claude에게 질문하지 않습니다.": "The Claude subscription's usage limit was reached. Claude won't be asked until the limit resets.",
 "Claude Code에 로그인되어 있지 않습니다. 명령 프롬프트에서 `claude auth login`을 한 번 실행하세요.": "Claude Code isn't signed in. Run `claude auth login` once in a command prompt.",
 "Claude Code 오류:": "Claude Code error:",
 "Codex 계정의 사용 한도에 도달했습니다. 한도가 풀릴 때까지 Codex에게 질문하지 않습니다.": "The Codex account's usage limit was reached. Codex won't be asked until the limit resets.",
 "끝났지만 마지막 답이 없습니다. 그 AI의 대화에서 무엇을 했는지 확인하세요.": "It finished but there's no final answer. Check what it did in that AI's conversation.",
 "Claude 구독의 사용 한도에 도달해 전송하지 못했습니다.": "Couldn't send because the Claude subscription's usage limit was reached.",
 "Codex 계정의 사용 한도에 도달해 전송하지 못했습니다.": "Couldn't send because the Codex account's usage limit was reached.",
 "Codex에 로그인되어 있지 않습니다. Codex 앱이나 `codex login`으로 로그인하세요.": "Codex isn't signed in. Sign in with the Codex app or `codex login`.",
 "화면만으로는 판단할 수 없다고 답했습니다.": "It answered that it can't decide from the screen alone.",
 "답에 answer 항목이 없습니다.": "The answer has no answer field.",
 "(사진은 전송하지 못했습니다)": "(The photo could not be sent)",
 "답의 cannot_decide 항목이 참/거짓이 아닙니다.": "The cannot_decide field in the answer isn't true or false.",
 "답 후보에 보안 키 값이 포함되어 있어 AI에게 전송하지 않았습니다.": "Not sent to AI because an answer option contains a security key value.",
 "Discord 전송 성공 (사진은 전송하지 못했습니다)": "Sent to Discord (the photo could not be sent)",
 "Telegram 전송 성공 (사진은 전송하지 못했습니다)": "Sent to Telegram (the photo could not be sent)",
 "보안 키를 가리지 못해 요청을 처리하지 않았습니다. RUNNIVE를 다시 켠 뒤 시도하세요.": "The request was not processed because saved secrets could not be hidden. Restart RUNNIVE and try again.",
 "매크로 실행 알림이 있습니다. 보안 키 보관함을 읽지 못해 내용을 전송하지 않았습니다. RUNNIVE에서 확인하세요.": "There is a macro run notification. Its content was not sent because your saved secrets couldn't be read. Check RUNNIVE.",
 "🤖 보안 키 보관함을 읽지 못해 연결된 AI에게 질문을 전송하지 않습니다. RUNNIVE의 질문 창에서 답해 주세요.": "🤖 The question is not sent to the connected AI because your saved secrets couldn't be read. Please answer in RUNNIVE's question window.",
 "보안 키 보관함을 읽지 못해 보안 키를 가릴 수 없으므로 내용을 전송하지 않았습니다. 사용자에게 RUNNIVE를 다시 실행하고 ⚙️ 설정 → 보안 키 보관함을 확인하라고 알려 주세요.": "The content was not sent because saved secrets can't be hidden while the secrets file is unreadable. Ask the user to restart RUNNIVE and check ⚙️ Settings → Secrets.",
 "(사진이 도착했는지 확인하지 못했습니다)": "(Couldn't confirm whether the photo arrived)",
 "Discord 전송 성공 (사진이 도착했는지 확인하지 못했습니다)": "Sent to Discord (couldn't confirm whether the photo arrived)",
 "Telegram 전송 성공 (사진이 도착했는지 확인하지 못했습니다)": "Sent to Telegram (couldn't confirm whether the photo arrived)",
 "⚠ 실패한 매크로와 수정할 매크로의 이름이 다릅니다.": "⚠ The macro that failed and the macro to fix have different names.",
 "모델 이름을 입력해 주세요. 받아 둔 모델:": "Enter a model name. Downloaded models:",
 "받아 둔 모델이 없습니다. 명령 프롬프트에서 `ollama pull gemma3`처럼 이미지를 보는 모델을 받으세요.": "No models downloaded. Download one that can see images, e.g. `ollama pull gemma3` in a command prompt.",
 "모델 준비됨:": "Model ready:",
 "이 PC에서 Claude Code CLI를 찾지 못했습니다.": "Claude Code CLI wasn't found on this PC.",
 "이 PC에서 Codex CLI를 찾지 못했습니다(Codex 앱을 설치하면 함께 들어옵니다).": "Codex CLI wasn't found on this PC (it comes with the Codex app).",
 "로그인됨": "Signed in",
 "로그인되어 있지 않습니다. 명령 프롬프트에서 `claude auth login`을 한 번 실행하세요.": "Not signed in. Run `claude auth login` once in a command prompt.",
 "로그인되어 있지 않습니다. Codex 앱에서 로그인하거나 `codex login`을 실행하세요.": "Not signed in. Sign in from the Codex app or run `codex login`.",
 "상태를 확인하지 못했습니다:": "Couldn't check the status:",
 "가리기를 거치는 화면 캡처가 연결되지 않았습니다": "Screen capture with masking isn't connected",
 "화면을 캡처하지 못했습니다:": "Couldn't capture the screen:",
 "예시 장면 생성": "Example image generation",
 "창 없이 질문하는 판단": "Decision asked without a window",
 "알 수 없는 실행기입니다:": "Unknown decision source:",
 "텍스트로 질문(스크린샷 없음)": "Ask in text (no screenshot)",
 "이어가기를 전송할 수 없는 실행기입니다:": "This source can't receive a hand-off:",
 "작업 폴더를 찾지 못했습니다:": "Work folder not found:",
 "⏰ 이어가기 프롬프트(스크린샷 없음)": "⏰ Hand-off text (no screenshot)",
 "이어가기 프롬프트(스크린샷 없음)": "Hand-off text (no screenshot)",
 "[계좌 번호 가림]": "[account number hidden]",
 "[카드 번호 가림]": "[card number hidden]",
 "[이메일 가림]": "[email hidden]",
 "[주민·외국인등록번호 가림]": "[resident/registration number hidden]",
 "[휴대폰 번호 가림]": "[phone number hidden]",
 "Bearer [가림]": "Bearer [hidden]",
 "[긴 값 가림]": "[long value hidden]",
 "⌨️ 키 입력을 감지하지 못해 단축키 감시를 다시 시작했습니다(Windows가 해제했거나 관리자 권한 창이 앞에 있었습니다).": "⌨️ Shortcut watching couldn't see keys, so it was restarted (Windows detached it, or an admin window was in front).",
 "키 입력을 감지하지 못해 단축키 감시를 다시 시작했습니다(Windows가 해제했거나 관리자 권한 창이 앞에 있었습니다).": "Shortcut watching couldn't see keys, so it was restarted (Windows detached it, or an admin window was in front).",
 "⌨️ 단축키 감시를 다시 걸지 못했습니다. F10 정지는 계속 작동합니다. F9·Pause가 작동하지 않으면 RUNNIVE를 다시 시작하세요.": "⌨️ Couldn't restart shortcut watching. F10 stop still works through the backup detector - if F9 or Pause don't work, restart RUNNIVE.",
 "단축키 감시를 다시 걸지 못했습니다. F10 정지는 계속 작동합니다. F9·Pause가 작동하지 않으면 RUNNIVE를 다시 시작하세요.": "Couldn't restart shortcut watching. F10 stop still works through the backup detector - if F9 or Pause don't work, restart RUNNIVE.",
 "사용자 실행": "Person's run",
 "이 판단은 이미 끝났거나 없습니다.": "This decision is already finished or doesn't exist.",
 "사용자가 판단하지 못한다고 답했습니다": "The person answered that they can't decide",
 "실행 엔진이 이 답을 받지 못했습니다(이미 끝난 판단).": "The run engine didn't receive this answer (the decision already ended).",
 "단, 판단하는 대상(메모·주문·화면 내용)이 실행마다 변경되면 우연히 같은 답이 이어진 것일 수 있으니 고정하지 마세요.": "But if what's being judged (a note, an order, the screen content) changes every run, the same answers may be a coincidence, so don't lock it in.",
 "질문에 ${변수}가 포함되어 있어 확인하는 대상이 실행마다 달라질 수 있습니다 - 답이 같아도 고정을 권하지 않습니다.": "The question contains ${variable}, so what's asked may differ every run - locking it in isn't recommended even if the answers are the same.",
 "답 변수": "Answer variable",
 "비밀번호 입력란이 보입니다": "A password field is showing",
 "주소가 로그인 페이지입니다": "The address is a sign-in page",
 "페이지 안 창에 비밀번호 입력란이 보입니다": "A password field is showing in a frame on the page",
 "페이지 안 창이 로그인 페이지입니다": "A frame on the page is a sign-in page",
 "이 부분은 이 페이지에 포함된 다른 페이지(iframe)라 선택할 수 없습니다. Esc로 취소한 뒤 웹페이지 조작 창에 이름을 직접 입력하세요.": "This part is an embedded page (iframe), so it can't be picked. Press Esc to cancel, then type the name in the Web page control window.",
 "비활성 상태라 클릭할 수 없습니다.": "It's disabled, so it can't be clicked.",
 "텍스트 입력란이 아니라 입력할 수 없습니다(체크 상자·버튼 등).": "It isn't a text field, so text can't be entered (a checkbox, button, etc.).",
 "목록 상자에 이 값이 없습니다(화면에 보이는 이름이 아니라 value 값을 입력하세요).": "The list box doesn't have this value (enter its value attribute, not the name shown on screen).",
 "이 칸에 맞지 않는 값입니다(숫자·날짜 칸은 쉼표·단위 없이, 날짜는 2027-01-31처럼 입력하세요).": "This value doesn't fit the field (enter numbers without commas or units, and dates like 2027-01-31).",
 "텍스트 입력란이 아닙니다(목록 상자·체크 상자·버튼 등).": "It isn't a text field (a list box, checkbox, button, etc.).",
 "숫자만 입력하는 칸입니다(쉼표·단위 없이 입력하세요).": "This field takes numbers only (enter them without commas or units).",
 "날짜·시간을 입력하는 칸입니다(예: 2027-01-31, 09:30).": "This field takes a date or time (for example 2027-01-31 or 09:30).",
 "빈 페이지": "Blank page",
 "관리형 브라우저를 사용할 수 없습니다 (Playwright가 설치되지 않았습니다).": "The managed browser isn't available (Playwright isn't installed).",
 "관리형 브라우저는 실행을 시작한 스레드에서만 사용할 수 있습니다.": "The managed browser can only be used from the thread that started the run.",
 "알 수 없는 대상 방식입니다:": "Unknown target type:",
 "매크로가 정지되어 브라우저 입력을 건너뜁니다.": "The macro stopped, so browser input is skipped.",
 "제한 시간은 0보다 큰 유한한 숫자여야 합니다.": "The time limit must be a finite number greater than 0.",
 "현재 페이지에 맞는 대상이 없습니다 — 페이지 내용이 변경됐거나 종류·이름이 다릅니다(오른쪽 브라우저에서 페이지를 보며 다시 선택하세요).": "There's nothing like it on the page now - the page changed or the type or name differs (look at the page in the browser on the right and pick again).",
 "여러 개": "several",
 "없습니다": "none",
 "미리 확인할 수 없는 동작입니다:": "This action can't be checked in advance:",
 "관리형 브라우저의 대상 방식과 이름이 필요합니다.": "The managed browser needs a target type and name.",
 "받은 파일": "Downloaded file",
 "관리형 브라우저가 지원하지 않는 동작입니다:": "The managed browser doesn't support this action:",
 "이동할 주소가 비어 있습니다.": "The address to go to is empty.",
 "첫 번째": "first",
 "관리형 브라우저는 실행을 시작한 스레드에서만 닫을 수 있습니다.": "The managed browser can only be closed from the thread that started the run.",
 "AI 답이 정해진 형식이 아닙니다.": "The AI answer isn't in the expected shape.",
 "AI가 만들 수 없다고 답했습니다:": "The AI answered that it can't build it:",
 "이유 없음": "No reason given",
 "이 초안은 이미 사용했거나 오래되어 없어졌습니다. 다시 만들어 주세요.": "This draft was already used or expired. Make it again.",
 "말로 만든 작업": "Macro built from words",
 "AI가 사용한 초안이 RUNNIVE 검사를 통과하지 못했습니다. 설명을 조금 더 구체적으로 입력해 다시 해 보세요.": "The AI's draft didn't pass RUNNIVE's check. Describe it a bit more specifically and try again.",
 "script가 비어 있습니다.": "The script is empty.",
 "AI가 변경한 곳이 없다고 답했습니다. 수정할 내용을 더 구체적으로 입력해 주세요.": "The AI answered that it changed nothing. Describe what to fix more specifically.",
 "수정한 뒤": "After the fix",
 "AI가 수정한 글이 RUNNIVE 검사를 통과하지 못했습니다:": "The AI's edited text didn't pass RUNNIVE's check:",
 "실패한 액션 주변 화면": "Area around the failed action",
 "모니터 한 대": "One monitor",
 "Discord 웹훅 URL 형식이 아닙니다.": "Not a Discord webhook URL.",
 "Discord 전송 성공": "Sent to Discord",
 "Discord 전송 실패:": "Discord send failed:",
 "Telegram 봇 토큰과 chat id가 모두 필요합니다.": "Telegram needs both the bot token and the chat id.",
 "Telegram 전송 성공": "Sent to Telegram",
 "Telegram 전송 실패:": "Telegram send failed:",
 "예약 목록을 읽을 수 없습니다:": "Couldn't read the schedule list:",
 "예약 종류는 prompt 또는 prime이어야 합니다.": "The schedule type must be prompt or prime.",
 "반복은 daily 또는 once여야 합니다.": "Repeat must be daily or once.",
 "전송 시각은 HH:MM 형식이어야 합니다(예: 00:03).": "The send time must look like HH:MM (e.g. 00:03).",
 "한 번만 전송할 때는 날짜가 YYYY-MM-DD 형식이어야 합니다.": "For a one-time send, the date must look like YYYY-MM-DD.",
 "전송 방법은 창 또는 터미널 AI여야 합니다.": "The send method must be a window or a terminal AI.",
 "이어갈 대화가 있는 작업 폴더를 입력해야 합니다.": "Enter the work folder with the conversation to continue.",
 "글을 입력할 창을 선택해야 합니다. 열린 창 목록에서 선택하면 제목이 채워집니다.": "Choose the window to put the text in. Picking from the open window list fills in the title.",
 "전송 내용을 입력해야 합니다.": "Enter what to send.",
 "예약을 찾을 수 없습니다.": "Schedule not found.",
 "⏰ 예약을 확인하다 문제가 생겼습니다:": "⏰ A problem came up while checking schedules:",
 "예약을 확인하다 문제가 생겼습니다:": "A problem came up while checking schedules:",
 "다른 일이 키보드를 사용하고 있었습니다": "Something else was using the keyboard",
 "다른 예약을 전송하는 중입니다.": "Another schedule is being sent.",
 "예약": "Schedule",
 "전송한 기록을 저장할 수 없습니다:": "The send record couldn't be saved:",
 "터미널로 전송하는 기능이 연결되지 않았습니다.": "The path for sending to the terminal isn't connected.",
 "이전 실행이 아직 실행 중입니다.": "The previous turn is still running.",
 "전송했습니다. 끝나면 결과가 여기에 보입니다.": "Sent. The result shows here when it's done.",
 "전송했습니다. 끝나면 결과가 목록에 보입니다.": "Sent. The result shows in the list when it's done.",
 "예상하지 못한 이유로 끝났습니다.": "Ended for an unexpected reason.",
 "도중에 정지했습니다.": "Stopped partway.",
 "한도를 기다리다 정지했습니다.": "Stopped while waiting for the limit.",
 "한도를 기다리는 동안 예약을 삭제해 전송하지 않았습니다.": "Not sent - the schedule was deleted while waiting for the limit.",
 "한도를 기다리는 동안 예약을 꺼서 전송하지 않았습니다.": "Not sent - the schedule was turned off while waiting for the limit.",
 "한도를 기다리는 동안 전송 시각을 변경해 전송하지 않았습니다. 변경한 시각에 전송합니다.": "Not sent - the send time was changed while waiting for the limit. It'll be sent at the new time.",
 "이전 실행이 아직 실행 중입니다": "the previous turn is still running",
 "이전 실행이 아직 끝나지 않았습니다": "the previous turn hasn't finished yet",
 "그때 매크로가 일시정지 상태였습니다": "The macro was paused then",
 "그때 PC가 절전 모드였습니다": "The PC was asleep then",
 "다른 액션이나 화면 확인이 오래 걸렸을 수 있습니다": "Another action or a screen check may have taken a long time",
 "매크로가 실행 중이 아니어서 신호를 받지 않았습니다. 매크로를 시작한 뒤 전송하세요.": "The signal wasn't accepted because no macro is running. Start the macro, then send it.",
 "PC 화면이 잠겨 있어 창에 입력할 수 없습니다. 잠그지 않은 채로 두어야 합니다.": "The PC screen is locked, so nothing can be typed into the window. Leave it unlocked.",
 "Windows가 창을 앞으로 가져오는 것을 차단했습니다 (그 순간 사용자가 다른 창을 사용하고 있으면 일어납니다).": "Windows blocked bringing the window to the front (it happens if you're using another window at that moment).",
 "창을 앞으로 가져왔지만 맨 앞이 되지 않았습니다. 아무것도 입력하지 않았습니다.": "The window was brought forward but didn't end up in front. Nothing was typed.",
 "전송하기 직전에 다른 창이 맨 앞에 표시됐습니다. 아무것도 입력하지 않았습니다.": "Another window came to the front right before sending. Nothing was typed.",
 "붙여넣은 뒤 다른 창이 맨 앞에 표시됐습니다. Enter를 누르지 않았으니 대상 창의 입력란을 확인하세요.": "Another window came to the front after pasting. Enter wasn't pressed, so check that window's input box.",
 "🔴 실시간 녹화 중 (종료하려면 F8 키를 누르세요)": "🔴 Recording (press F8 to stop)",
 "실시간 녹화 중 (종료하려면 F8 키를 누르세요)": "Recording (press F8 to stop)",
 "⏹ 실행 정지": "⏹ Stop run",
 "실행 정지": "Stop run",
 "이미 끝난 실행입니다. 지금 진행 중인 실행의 알림에 있는 버튼을 누르세요.": "That run has already ended. Press the button in the notification for the run going now.",
 "정지하지 못했습니다:": "Couldn't stop it:",
 "정지를 요청했습니다.": "Stop sent.",
 "⏹ 텔레그램에서 실행을 정지했습니다.": "⏹ The run was stopped from Telegram.",
 "텔레그램에서 실행을 정지했습니다.": "The run was stopped from Telegram.",
 "원격 정지 확인": "Remote stop confirmed",
 "⏹ 텔레그램에서 실행을 정지했습니다(원격 정지).": "⏹ The run was stopped from Telegram (remote stop).",
 "텔레그램에서 실행을 정지했습니다(원격 정지).": "The run was stopped from Telegram (remote stop).",
 "📱 밖에서 답하기 오류:": "📱 Error answering from outside:",
 "밖에서 답하기 오류:": "Error answering from outside:",
 "이 질문은 끝났습니다(앱에서 답했거나 실행이 정지했습니다).": "This question is over (answered in the app or the run stopped).",
 "모르겠음 (판단 못 함)": "Don't know (can't decide)",
 "아래 버튼으로 답하세요.": "Answer with the buttons below.",
 "이 질문은 버튼으로 답할 수 없습니다(숫자·텍스트 답이거나 후보가 많음). RUNNIVE 앱에서 답하세요.": "This question can't be answered with buttons (it needs a number or text, or has many options). Answer in the RUNNIVE app.",
 "판단": "Decision",
 "📱 텔레그램으로 질문을 전송하지 못했습니다:": "📱 Couldn't send the question to Telegram:",
 "텔레그램으로 질문을 전송하지 못했습니다:": "Couldn't send the question to Telegram:",
 "판단 질문": "Decision question",
 "판단 질문 닫힘": "Decision question closed",
 "(이 봇에 웹훅이 설정돼 있거나 다른 프로그램이 같은 봇으로 받고 있으면 사용할 수 없습니다)": "(it can't be used if this bot has a webhook or another program is receiving with the same bot)",
 "이 채팅에서 누른 버튼은 받지 않습니다.": "Buttons pressed in this chat aren't accepted.",
 "이미 끝난 질문입니다.": "That question has already ended.",
 "텔레그램에서 '판단 못 함'을 선택했습니다": "'Can't decide' was chosen in Telegram",
 "판단 못 함": "Can't decide",
 "텔레그램에서 답했습니다": "Answered in Telegram",
 "알 수 없는 버튼입니다.": "Unknown button.",
 "답을 전달하지 못했습니다:": "Couldn't pass on the answer:",
 "답을 전송했습니다.": "Answer sent.",
 "끝까지 실행됨": "Ran to the end",
 "실패로 정지": "Stopped on failure",
 "직접 정지": "Stopped by you",
 "완료되지 않음(앱이 꺼짐)": "Didn't finish (app closed)",
 "시작 실패(다른 실행 중)": "Didn't start (another run going)",
 "앱이 꺼져 끝나지 못했습니다(재부팅·정전·강제 종료·업데이트 등)": "Didn't finish because the app closed (reboot, power loss, forced close, update, etc.)",
 "명령줄": "Command line",
 "직접 세운 실행이 많습니다. 원하는 지점에서 끝나도록 반복 횟수나 '전체 실행 시간'을 정해 두세요.": "Many runs were stopped by you. Set a repeat count or a 'total run time' so it ends where you want.",
 "이번 주에는 실행 기록이 없습니다.": "No runs this week.",
 "· 완료되지 않음": "· didn't finish",
 "· 시작 실패": "· didn't start",
 "선택한 화면 영역을 이미지로 가져오지 못했습니다:": "Couldn't capture the selected screen area as an image:",
 "캡처 영역의 너비와 높이는 1픽셀 이상이어야 합니다.": "The capture area must be at least 1 pixel wide and high.",
 "이 주소로는 RUNNIVE API를 사용할 수 없습니다.": "The RUNNIVE API can't be used from this address.",
 "RUNNIVE 앱 화면에서만 사용할 수 있습니다. 앱 창을 닫았다가 다시 열어 주세요.": "This can only be used from the RUNNIVE app screen. Close the app window and open it again.",
 "이 주소에서는 RUNNIVE API를 사용할 수 없습니다.": "The RUNNIVE API can't be used from this address.",
 "유효한 RUNNIVE 에이전트 토큰이 필요합니다.": "A valid RUNNIVE agent token is required.",
 "매크로 실행 중에는 수정할 수 없습니다. 정지(F10) 후 편집하세요.": "Can't edit while a macro is running. Stop it (F10), then edit.",
 "AI가 이 PC의 브라우저로 작업하는 중입니다. 종료한 뒤 시작하세요(F10으로 종료할 수 있습니다).": "An AI is working in this PC's browser. Start after it finishes (F10 ends it).",
 "🎯 웹 대상을 선택하는 중입니다. 열린 브라우저에서 선택하거나 Esc로 취소한 뒤 실행하세요.": "🎯 Picking a web target. Pick it in the open browser or cancel with Esc, then run.",
 "웹 대상을 선택하는 중입니다. 열린 브라우저에서 선택하거나 Esc로 취소한 뒤 실행하세요.": "Picking a web target. Pick it in the open browser or cancel with Esc, then run.",
 "로그인용 RUNNIVE Edge 창이 열려 있습니다. 로그인을 완료하고 로그인 창을 닫은 뒤 실행하세요.": "The RUNNIVE Edge window for signing in is open. Finish signing in and close that window, then run.",
 "좌표 편집기가 열려 있습니다. 편집기를 먼저 닫으세요.": "The position editor is open. Close the editor first.",
 "화면 영역을 선택하는 중입니다. 선택을 종료하거나 ESC로 취소하세요.": "Selecting a screen area. Finish selecting or cancel with ESC.",
 "⏰ AI 이어가기 프롬프트를 다른 창에 입력하는 중입니다. 몇 초 뒤 다시 하세요.": "⏰ Putting AI hand-off text into another window. Try again in a few seconds.",
 "AI 이어가기 프롬프트를 다른 창에 입력하는 중입니다. 몇 초 뒤 다시 하세요.": "Putting AI hand-off text into another window. Try again in a few seconds.",
 "매크로 또는 액션 시험 실행을 먼저 종료하세요.": "Finish the macro or action test run first.",
 "화면 녹화 준비 또는 녹화를 먼저 종료하세요.": "Finish preparing or doing the screen recording first.",
 "좌표·키 입력 캡처를 ESC로 먼저 종료하세요.": "Finish capturing a position or key with ESC first.",
 "좌표 편집기를 먼저 닫으세요.": "Close the position editor first.",
 "녹화 편집을 먼저 저장하거나 닫으세요.": "Save or close the recording editor first.",
 "녹화 편집이 열려 있습니다. 맨 위 '녹화 편집 중'에서 다시 열어 저장하거나 닫은 뒤 실행하세요.": "The recording editor is open. Reopen it from ‘Editing recording’ at the top, then save or close it before running.",
 "화면 영역 선택을 먼저 종료하거나 ESC로 취소하세요.": "Finish selecting the screen area or cancel with ESC first.",
 "예약 전송": "Scheduled send",
 "녹화 준비 또는 녹화 중에는 매크로를 편집할 수 없습니다. 먼저 녹화를 종료하세요.": "The macro can't be edited while recording is starting or running. Finish recording first.",
 "좌표·키 입력을 캡처하는 동안에는 매크로를 편집할 수 없습니다. ESC로 캡처를 종료하세요.": "The macro can't be edited while capturing a position or key. Press ESC to finish capturing.",
 "⚠️ 실행 로그를 자동 저장하지 못했습니다:": "⚠️ Couldn't auto-save the run log:",
 "실행 로그를 자동 저장하지 못했습니다:": "Couldn't auto-save the run log:",
 "사용자가 이 AI 연결의 화면 보기를 거절했습니다. 다시 요청하지 말고 화면 없이 할 수 있는 방법을 사용하세요.": "The user declined screen viewing for this AI connection. Don't ask again; use a way that works without the screen.",
 "이 AI 연결은 아직 화면을 볼 수 없습니다. 사용자에게 RUNNIVE 화면에서 '화면 보기'를 승인해 달라고 요청했습니다. 사용자가 승인한 뒤 같은 요청을 다시 전송하세요. 거절하면 화면 없이 할 수 있는 방법을 사용하세요.": "This AI connection can't see the screen yet. The user was asked on the RUNNIVE screen to allow 'View screen'. Send the same request again after they allow it. If they decline, use a way that works without the screen.",
 "선택한 영역": "Selected area",
 "알 수 없는 범위입니다:": "Unknown scope:",
 "🧾 실패 분석 패키지를 저장했습니다:": "🧾 Saved the failure analysis package:",
 "실패 분석 패키지를 저장했습니다:": "Saved the failure analysis package:",
 "결과 조건까지 통과": "Passed the result check too",
 "끝까지 실행됨(결과 조건 없음)": "Ran to the end (no result check)",
 "직접 정지": "Stopped by you",
 "승인 전 시험 실행": "Pre-approval test run",
 "사용자(로그인 뒤 예약 다시 켜기)": "Person (re-enable schedules after sign-in)",
 "사용자(단축키)": "Person (shortcut)",
 "RUNNIVE ⏰ 예약을 다시 켜 두었습니다": "RUNNIVE ⏰ schedule re-enabled",
 "RUNNIVE 예약을 다시 켜 두었습니다": "RUNNIVE schedule re-enabled",
 "⏰ 다시 켜 둔 예약": "⏰ Re-enabled schedule",
 "다시 켜 둔 예약": "Re-enabled schedule",
 "🎹 단축키 실행": "🎹 Shortcut run",
 "단축키 실행": "Shortcut run",
 "⚠️ '창 안에서' 창이 최소화됐거나 찾을 수 없어 좌표를 캡처할 수 없습니다. 대상 프로그램을 화면에 열거나, 사이클 설정에서 ‘창 안에서’를 끄세요.": "⚠️ The 'in window' window is minimized or can't be found, so the position can't be captured. Open the target program on screen, or turn off ‘in window’ in the cycle settings.",
 "'창 안에서' 창이 최소화됐거나 찾을 수 없어 좌표를 캡처할 수 없습니다. 대상 프로그램을 화면에 열거나, 사이클 설정에서 ‘창 안에서’를 끄세요.": "The 'in window' window is minimized or can't be found, so the position can't be captured. Open the target program on screen, or turn off ‘in window’ in the cycle settings.",
 "[창 기준]": "[window-relative]",
 "다중 클릭": "Multi-click",
 "좌표 없이 취소됨": "Canceled with no positions",
 "입력 완료됨 (ESC)": "Input finished (ESC)",
 "⚠️ 지금 선택된 사이클이 없어 키보드 액션을 추가하지 못했습니다. 왼쪽 '세부 편집'의 사이클 관리 탭에서 사이클을 하나 선택한 뒤 다시 지정해 주세요.": "⚠️ No cycle is selected, so the keyboard action couldn't be added. Pick a cycle in the Cycles tab under 'Detailed editing' on the left, then capture again.",
 "지금 선택된 사이클이 없어 키보드 액션을 추가하지 못했습니다. 왼쪽 '세부 편집'의 사이클 관리 탭에서 사이클을 하나 선택한 뒤 다시 지정해 주세요.": "No cycle is selected, so the keyboard action couldn't be added. Pick a cycle in the Cycles tab under 'Detailed editing' on the left, then capture again.",
 "스크롤 입력 훅을 연결하지 못했습니다.": "Couldn't attach the scroll input hook.",
 "키보드 입력 훅을 연결하지 못했습니다.": "Couldn't attach the keyboard input hook.",
 "스크롤 캡처 훅 해제 실패": "Couldn't release the scroll capture hook",
 "키보드 캡처 훅 해제 실패": "Couldn't release the keyboard capture hook",
 "다른 매크로가 실행 중": "Another macro is running",
 "AI·단축키 실행이 이미 진행 중": "An AI or shortcut run is already going",
 "좌표 캡처 중": "Capturing a position",
 "AI가 변경한 뒤 아직 확인하지 않은 매크로(앱에서 열어 ▶로 한 번 확인하세요)": "A macro the AI changed that hasn't been checked yet (open it in the app and check once with ▶)",
 "매크로를 읽지 못했습니다": "Couldn't read the macro",
 "가장 일치하는 1개": "best match",
 "맨 앞이 '지정한 시각까지 대기'가 아닙니다(⏰ 예약 실행으로 맞춘 매크로만 다시 켭니다)": "It doesn't start with 'Wait until a set time' (only macros set to ⏰ run at set times are re-enabled)",
 "맨 앞이 '지정한 시각까지 대기'가 아닙니다( 예약 실행으로 맞춘 매크로만 다시 켭니다)": "It doesn't start with 'Wait until a set time' (only macros set to run at set times are re-enabled)",
 "전체 반복이 '중지할 때까지'가 아닙니다": "Repeat all isn't 'until stopped'",
 "저장된 매크로 파일 이름이 아닙니다": "Not a saved macro file name",
 "그 파일이 저장 폴더에 없습니다": "That file isn't in the save folder",
 "AI가 변경한 뒤 아직 사용자가 확인하지 않았습니다(앱에서 열어 ▶로 한 번 확인하세요)": "A person hasn't checked it since the AI changed it (open it in the app and check once with ▶)",
 "RUNNIVE가 아직 준비되지 않았습니다": "RUNNIVE isn't ready yet",
 "매크로를 읽지 못했습니다 -": "Couldn't read the macro -",
 "RUNNIVE ⏰ 예약을 다시 켜지 않았습니다": "RUNNIVE ⏰ schedule not re-enabled",
 "RUNNIVE 예약을 다시 켜지 않았습니다": "RUNNIVE schedule not re-enabled",
 "다른 매크로가 실행 중입니다": "Another macro is running",
 "AI·단축키 실행이 이미 진행 중입니다": "An AI or shortcut run is already going",
 "AI 브라우저 작업 중입니다": "An AI browser task is going",
 "좌표 캡처 중입니다": "Capturing a position",
 "시작하지 못했습니다 -": "Couldn't start -",
 "RUNNIVE ⏰ 예약을 다시 켜 둡니다": "RUNNIVE ⏰ re-enabling a schedule",
 "RUNNIVE 예약을 다시 켜 둡니다": "RUNNIVE re-enabling a schedule",
 "텔레그램 ⏹": "Telegram ⏹",
 "텔레그램": "Telegram",
 "변경 전": "Before",
 "🌐 AI 브라우저 작업을 종료했습니다(F10).": "🌐 Ended the AI browser task (F10).",
 "AI 브라우저 작업을 종료했습니다(F10).": "Ended the AI browser task (F10).",
 "🛟 안전 모드로 켰습니다 - AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기를 끈 채 시작했습니다. 이번 한 번만이고, 다시 켜면 원래대로입니다.": "🛟 Started in safe mode - AI hand-off schedules, Telegram answers, macro shortcuts and browser pre-start are off. This is just for this time; restarting goes back to normal.",
 "안전 모드로 켰습니다 - AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기를 끈 채 시작했습니다. 이번 한 번만이고, 다시 켜면 원래대로입니다.": "Started in safe mode - AI hand-off schedules, Telegram answers, macro shortcuts and browser pre-start are off. This is just for this time; restarting goes back to normal.",
 "종료 중 화면 녹화 정리 실패": "Couldn't clean up screen recording while closing",
 "종료 중 매크로 정리 실패": "Couldn't clean up the macro while closing",
 "종료 중 입력 오버레이 정리 실패": "Couldn't clean up the input overlay while closing",
 "종료 중 좌표 편집기 정리 실패": "Couldn't clean up the position editor while closing",
 "종료 중 단계 표시 정리 실패": "Couldn't clean up the step display while closing",
 "지원하지 않는 입력 캡처 상태입니다.": "Unsupported input capture state.",
 "입력 캡처 시작 실패": "Couldn't start input capture",
 "입력 캡처를 시작하지 못했습니다. 앱을 다시 시작한 뒤 재시도하세요.": "Couldn't start input capture. Restart the app and try again.",
 "입력 캡처 훅 복구 실패": "Couldn't restore the input capture hook",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (좌클릭)": "Move the mouse where you want and press F8 (left click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (우클릭)": "Move the mouse where you want and press F8 (right click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (휠 클릭)": "Move the mouse where you want and press F8 (wheel click)",
 "마우스 휠을 위아래로 스크롤하면 즉시 추가됩니다. (취소: ESC)": "Scroll the mouse wheel up or down to add it right away. (cancel: ESC)",
 "키보드에서 원하는 키를 누르면 즉시 추가됩니다. (취소: ESC)": "Press the key you want to add it right away. (cancel: ESC)",
 "클릭할 위치마다 F8을 누르세요. 모두 지정했으면 ESC를 누르세요 (다중 클릭)": "Move the mouse where you want and press F8. Press ESC when done (multi-click)",
 "드래그를 시작할 위치로 마우스를 이동한 후 F8을 누르세요": "Move to where the drag starts and press F8",
 "대기중": "Waiting",
 "브라우저를 열지 못했습니다:": "Couldn't open the browser:",
 "스토어를 열지 못했습니다:": "Couldn't open the Store:",
 "Windows 종료·업데이트": "Windows shutdown or update",
 "그 매크로를 열고 ▶를 누르면 정지한 위치부터 계속할 수 있습니다.": "Open that macro and press ▶ to continue from where it stopped.",
 "단축키로 시작한 실행은 정지한 위치를 저장하지 않습니다. 실행된 내용을 화면에서 확인하세요.": "Runs started by a shortcut don't save where they stopped - check the screen to see how far they got.",
 "🔁 로그인할 때 켜기로 RUNNIVE를 켰습니다(작업 표시줄에 있습니다).": "🔁 RUNNIVE started with 'Start at sign-in' (it's in the taskbar).",
 "로그인할 때 켜기로 RUNNIVE를 켰습니다(작업 표시줄에 있습니다).": "RUNNIVE started with 'Start at sign-in' (it's in the taskbar).",
 "감시": "Watch",
 "화면 녹화 준비 또는 녹화 중에는 매크로를 시작할 수 없습니다.": "A macro can't start while screen recording is starting or running.",
 "좌표·키 입력 캡처 중에는 매크로를 시작할 수 없습니다. ESC로 캡처를 종료하세요.": "A macro can't start while capturing a position or key. Press ESC to finish capturing.",
 "매크로 또는 액션 테스트가 이미 실행 중입니다.": "A macro or action test is already running.",
 "실행에 필요한 입력을 확인해 주세요:": "Check the inputs needed to run:",
 "매크로를 시작하지 못했습니다. 실행 로그를 확인하세요.": "Couldn't start the macro. Check the run log.",
 "⏸ AI가 요청한 녹화를 잠시 정지했습니다. 지금 하는 동작은 기록되지 않습니다 — Pause로 이어서 녹화 / F8로 종료": "⏸ Paused the recording the AI asked for. What you do now isn't recorded - Pause to resume recording / F8 to finish",
 "AI가 요청한 녹화를 잠시 정지했습니다. 지금 하는 동작은 기록되지 않습니다 — Pause로 이어서 녹화 / F8로 종료": "Paused the recording the AI asked for. What you do now isn't recorded - Pause to resume recording / F8 to finish",
 "🔴 AI가 요청한 녹화를 다시 계속합니다.": "🔴 Resuming the recording the AI asked for.",
 "AI가 요청한 녹화를 다시 계속합니다.": "Resuming the recording the AI asked for.",
 "단축키 질문 창 표시": "Show the shortcut question window",
 "창 복원": "Restore window",
 "창이 보입니다": "The window is visible",
 "녹화·캡처 중": "Recording or capturing",
 "AI 녹화 중": "AI recording",
 "승인 대기": "Waiting for approval",
 "판단 질문 대기": "Waiting on a decision question",
 "실행 승인 대기": "Waiting for run approval",
 "저장 승인 대기": "Waiting for save approval",
 "AI 녹화 승인·저장 대기": "Waiting for AI recording approval or save",
 "AI 이어가기 예약": "AI hand-off schedule",
 "닫기 전 확인 사항": "Ask before closing",
 "AI 연결이 최근에 사용했습니다": "An AI connection used it recently",
 "🤖 AI가 시작한 RUNNIVE가 10분 동안 작업이 없어 자동으로 종료됐습니다. 다음에 AI가 요청하면 다시 켜집니다.": "🤖 RUNNIVE, started by an AI, had nothing to do for 10 minutes and closed itself. It starts again the next time an AI calls it.",
 "AI가 시작한 RUNNIVE가 10분 동안 작업이 없어 자동으로 종료됐습니다. 다음에 AI가 요청하면 다시 켜집니다.": "RUNNIVE, started by an AI, had nothing to do for 10 minutes and closed itself. It starts again the next time an AI calls it.",
 "🟦 RUNNIVE가 아직 일하는 중이라 끄지 않고 창을 엽니다(■ 정지 뒤 끄세요).": "🟦 RUNNIVE is still working, so the window opens instead of closing (close it after ■ Stop).",
 "RUNNIVE가 아직 일하는 중이라 끄지 않고 창을 엽니다(■ 정지 뒤 끄세요).": "RUNNIVE is still working, so the window opens instead of closing (close it after ■ Stop).",
 "RUNNIVE - AI가 켜 둔 채 백그라운드에서 대기하는 중(눌러서 열기)": "RUNNIVE - kept running in the background by an AI (click to open)",
 "RUNNIVE - 매크로 알림(눌러서 열기)": "RUNNIVE - macro notification (click to open)",
 "녹화 준비 취소 후 창 복원": "Restore window after canceling recording setup",
 "녹화 시작 실패 후 창 복원": "Restore window after recording failed to start",
 "매크로 실행 중에는 녹화를 시작할 수 없습니다. 먼저 실행을 정지하세요.": "Recording can't start while a macro is running. Stop the run first.",
 "AI 녹화가 진행 중입니다. 먼저 녹화를 종료하거나 취소하세요.": "An AI recording is in progress. Finish or cancel it first.",
 "좌표·키 입력 캡처 중에는 화면 녹화를 시작할 수 없습니다. ESC로 캡처를 종료하세요.": "Screen recording can't start while capturing a position or key. Press ESC to finish capturing.",
 "녹화 시작 중 창 최소화 실패": "Couldn't minimize the window when starting recording",
 "녹화 종료 후 창 복원": "Restore window after recording",
 "녹화 전환 실패 후 창 복원": "Restore window after recording switch failed",
 "녹화 전환 중 오류": "Error while switching recording",
 "녹화를 시작하거나 종료하지 못했습니다. 화면의 안내를 확인하세요.": "Couldn't start or stop recording. Check the instructions on screen.",
 "녹화 검토용 위치·시간 정리 실패 (목록은 그대로 표시합니다)": "Couldn't sort positions and times for the recording review (the list is shown as is)",
 "간단 모드에서 안전하게 편집할 수 없는 구조입니다.": "This structure can't be edited safely in simple mode.",
 "간단 실행 순서를 준비했습니다.": "The simple run order is ready.",
 "고급 실행 구조에는 간단 녹화를 추가할 수 없습니다.": "A simple recording can't be added to an advanced run structure.",
 "녹화한 동작을 간단 실행 순서에 추가했습니다.": "Added the recorded actions to the simple run order.",
 "복제할 동작을 찾지 못했거나 간단 모드에서 편집할 수 없습니다.": "The action to duplicate wasn't found or can't be edited in simple mode.",
 "동작을 복제했습니다.": "Duplicated the action.",
 "삭제할 동작을 찾지 못했거나 간단 모드에서 편집할 수 없습니다.": "The action to delete wasn't found or can't be edited in simple mode.",
 "간단 실행 순서에서 동작을 삭제했습니다.": "Deleted the action from the simple run order.",
 "동작 순서를 변경하지 못했습니다.": "Couldn't change the action order.",
 "대기 시간을 변경하지 못했습니다.": "Couldn't change the wait time.",
 "조건을 선택하세요.": "Choose a condition.",
 "실행 전 대기 조건을 추가하지 못했습니다.": "Couldn't add the wait-before-run condition.",
 "실행 전 대기 조건을 추가했습니다.": "Added the wait-before-run condition.",
 "삭제할 조건을 선택하세요.": "Choose the condition to delete.",
 "실행 전 대기 조건을 삭제하지 못했습니다.": "Couldn't delete the wait-before-run condition.",
 "실행 전 대기 조건을 삭제했습니다.": "Deleted the wait-before-run condition.",
 "액션을 찾을 수 없습니다.": "Action not found.",
 "액션을 복제했습니다:": "Duplicated the action:",
 "사이클을 복제했습니다:": "Duplicated the cycle:",
 "모든 액션이 삭제되었습니다": "All actions were deleted",
 "매크로가 실행 중입니다. 끝난 뒤 다시 눌러 주세요.": "A macro is running. Press it again after it ends.",
 "📄 새 매크로를 열었습니다. 저장할 때 이름을 정합니다.": "📄 Opened a new macro. You name it when you save.",
 "새 매크로를 열었습니다. 저장할 때 이름을 정합니다.": "Opened a new macro. You name it when you save.",
 "삭제할 액션이 없습니다.": "There are no actions to delete.",
 "삭제할 사이클 내용이 없습니다.": "There's no cycle content to delete.",
 "삭제할 조건·변수가 없습니다.": "There are no conditions or variables to delete.",
 "실행 순서가 이미 비어 있습니다.": "The run order is already empty.",
 "알 수 없는 탭입니다:": "Unknown tab:",
 "다른 곳(홈·스크립트·AI 등)에서": "elsewhere (Home, script, AI, etc.)",
 "새 사이클 추가됨:": "New cycle added:",
 "최소 1개의 사이클이 필요합니다": "At least one cycle is needed",
 "사이클 삭제됨:": "Cycle deleted:",
 "잘못된 인덱스": "Invalid index",
 "이 매크로는 '사이클 실행 순서 변경'을 사용해서 사이클을 분리하거나 병합하면 변경된 순서가 어긋납니다. 왼쪽 '세부 편집'의 사이클·전체 실행 관리 탭에서 수정하세요.": "This macro uses 'Change cycle run order', so splitting or merging cycles would throw off the changed order. Fix it in the Cycles or Run plan tab under 'Detailed editing' on the left.",
 "반복하는 사이클은 분리하거나 병합하면 실행되는 순서가 변경됩니다(예: a b c a b c → a a b c). 먼저 '반복·대기 수정'에서 1회 실행으로 변경한 뒤 분리하고, 반복은 원하는 사이클에 다시 설정하세요.": "Splitting or merging a repeating cycle changes the order it runs in (e.g. a b c a b c → a a b c). First change it to run once in 'Fix repeat and wait', split it, then give the repeat back to the cycle you want.",
 "이 사이클에는 '이 사이클 중단'·'현재 사이클을 마치고 정지'가 있어, 분리하거나 병합하면 건너뛰는 줄이 달라집니다. 왼쪽 '세부 편집'의 사이클 관리 탭에서 수정하세요.": "This cycle has 'Exit this cycle' or 'Finish this cycle and stop', so splitting or merging changes which lines are skipped. Fix it in the Cycles tab under 'Detailed editing' on the left.",
 "잘못된 사이클 인덱스": "Invalid cycle index",
 "이 매크로는 이전 형식의 실행 순서를 사용해서 여기서 분리할 수 없습니다. 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 사이클을 추가해 주세요.": "This macro uses an old-style run order, so it can't be split here. Add the cycle in Run plan under 'Detailed editing' on the left.",
 "이 사이클은 두 곳 이상에서 사용되어 여기서 분리할 수 없습니다. 왼쪽 '세부 편집'의 사이클·전체 실행 관리 탭에서 수정하세요.": "This cycle is used in two or more places, so it can't be split here. Fix it in the Cycles or Run plan tab under 'Detailed editing' on the left.",
 "이 사이클은 사용자 지정 순서로 실행돼 여기서 분리할 수 없습니다. 스크립트 모드에서 그 사이클의 order=를 삭제한 뒤 분리하세요.": "This cycle runs in a custom order, so it can't be split here. Remove order= from that cycle in Script mode, then split it.",
 "이 매크로는 이전 형식의 실행 순서를 사용해서 여기서 사이클을 추가할 수 없습니다. 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 사이클을 추가해 주세요.": "This macro uses an old-style run order, so a cycle can't be added here. Add the cycle in Run plan under 'Detailed editing' on the left.",
 "이 사이클은 실행 순서의 두 곳 이상에 있어 추가할 위치를 정할 수 없습니다. 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 추가해 주세요.": "This cycle is in two or more places in the run order, so it's unclear where to add it. Add it in Run plan under 'Detailed editing' on the left.",
 "요일:": "Days:",
 "분리할 수 없는 위치입니다. 둘째 줄부터 분리할 수 있습니다.": "Can't split here. You can split from the second line on.",
 "실행 후 대기·변수 조작은 아래 사이클로 이동해 원래처럼 모두 실행한 뒤에 합니다.": "The after-run wait and variable changes move to the lower cycle, so they still happen after everything runs, as before.",
 "원래 사이클이 실행 순서에 없어 새 사이클도 실행 순서에 추가하지 않았습니다.": "The original cycle isn't in the run order, so the new cycle wasn't added to the run order either.",
 "따로 분리할 수 없는 줄입니다.": "This line can't be separated.",
 "선택한 줄의 처음과 끝이 거꾸로입니다.": "The start and end of the selected lines are reversed.",
 "이 사이클은 실행 순서에 없어 반복을 정할 수 없습니다. 먼저 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 실행 순서에 추가하세요.": "This cycle isn't in the run order, so a repeat can't be set. First add it to the run order in Run plan under 'Detailed editing' on the left.",
 "반복:": "Repeat:",
 "이 사이클은 실행 순서에 한 번만 놓여 있어야 병합할 수 있습니다.": "This cycle must appear only once in the run order to be merged.",
 "바로 위가 사이클이 아니라서(대기 항목이거나 맨 위) 병합할 수 없습니다.": "It can't be merged because the line just above isn't a cycle (it's a wait or the top).",
 "바로 위 사이클을 찾을 수 없습니다.": "The cycle just above wasn't found.",
 "두 사이클 중 하나가 다른 곳에서도 사용돼 병합할 수 없습니다. 왼쪽 '세부 편집'의 사이클·전체 실행 관리 탭에서 수정하세요.": "One of the two cycles is used elsewhere too, so they can't be merged. Fix it in the Cycles or Run plan tab under 'Detailed editing' on the left.",
 "반복·대기가 있는 사이클은 병합하면 실행되는 횟수가 달라져 병합할 수 없습니다. 먼저 두 사이클의 '반복·대기 수정'에서 한 번 실행·대기 없음으로 변경하세요.": "Cycles with repeats or waits can't be merged because the run count would change. First set both cycles to run once with no wait in 'Fix repeat and wait'.",
 "두 사이클의 '창 안에서' 설정이 달라 병합할 수 없습니다. 같은 창으로 맞추거나 둘 다 끄세요.": "The two cycles have different 'in window' settings, so they can't be merged. Set them to the same window or turn both off.",
 "이동할 수 없는 줄입니다.": "This line can't be moved.",
 "사용자 지정 순서로 실행되는 사이클이라 여기서 이동할 수 없습니다. 스크립트 모드에서 그 사이클의 order=를 삭제한 뒤 이동하세요.": "This cycle runs in a custom order, so it can't be moved here. Remove order= from that cycle in Script mode, then move it.",
 "알 수 없는 반복 방식입니다:": "Unknown repeat type:",
 "목록마다 반복하려면 반복할 목록이 저장된 변수를 정해야 합니다.": "To repeat for each item in a list, choose the variable that holds the list.",
 "‘창 안에서’를 켜려면 창 제목이 필요합니다. 프로그램 이름만으로는 창을 정할 수 없습니다 (같은 프로그램의 창이 여러 개일 수 있습니다).": "Turning on ‘in window’ needs a window title. A program name alone can't pick the window (one program can have several windows).",
 "사이클 수정됨:": "Cycle edited:",
 "먼저 이 사이클의 ‘창 안에서’를 켜고 저장하세요.": "First turn on ‘in window’ for this cycle and save.",
 "바인딩할 프로그램 창을 클릭하세요 (취소: ESC)": "Click the program window to bind (cancel: ESC)",
 "창 선택됨:": "Window selected:",
 "창 선택이 취소되었습니다": "Window selection canceled",
 "사이클에 액션 조립됨": "Actions assembled into the cycle",
 "사이클에 트리거 조립됨": "Triggers assembled into the cycle",
 "변경할 변수 이름을 입력해 주세요.": "Enter the name of the variable to change.",
 "변수 이름에는 공백을 사용할 수 없습니다.": "A variable name can't contain spaces.",
 "알 수 없는 변수 연산입니다:": "Unknown variable operation:",
 "수식을 입력해 주세요. 예: ${횟수} + 1": "Enter a formula. E.g. ${count} + 1",
 "수식이 올바르지 않습니다:": "The formula isn't valid:",
 "0으로 나눌 수 없습니다.": "Can't divide by 0.",
 "사이클을 찾을 수 없습니다.": "Cycle not found.",
 "사이클에 변수 조작 액션을 추가했습니다.": "Added a variable action to the cycle.",
 "변수 조작 액션이 아닙니다.": "Not a variable action.",
 "변수 조작 액션을 수정했습니다.": "Edited the variable action.",
 "사이클에서 액션 제외됨": "Action removed from the cycle",
 "이 액션은 켜고 끌 수 없는 이전 형식입니다.": "This action is in an old format that can't be turned on or off.",
 "액션을 다시 켰습니다.": "Turned the action back on.",
 "액션을 껐습니다(삭제되지 않음).": "Turned the action off (not deleted).",
 "분할할 수 없습니다 (화면 녹화 액션이 아니거나 잘못된 위치입니다).": "Can't split it (it isn't a screen recording action, or the position is wrong).",
 "액션 시험": "Action test",
 "매크로 또는 다른 액션 테스트가 실행 중입니다.": "A macro or another action test is running.",
 "녹화 준비 또는 녹화 중에는 테스트할 수 없습니다.": "Can't test while recording is starting or running.",
 "좌표·키 입력 캡처 중에는 액션을 테스트할 수 없습니다. ESC로 캡처를 종료하세요.": "Can't test an action while capturing a position or key. Press ESC to finish capturing.",
 "액션 테스트 스레드 시작 실패": "Couldn't start the action test thread",
 "액션 테스트를 시작하지 못했습니다.": "Couldn't start the action test.",
 "대상 종류": "Target type",
 "클릭 방식": "Click type",
 "마우스 버튼": "Mouse button",
 "찾지 못했을 때 동작": "When not found",
 "성공 확인 조건 번호가 올바르지 않습니다:": "Invalid success check condition number:",
 "AI 판단 조건은 재시도의 성공 확인에 사용할 수 없습니다 - 화면에서 확인할 수 있는 이미지·텍스트·변수 조건을 선택하세요.": "AI decision conditions can't be used as the success check for retries - pick an image, text or variable condition that can be checked on screen.",
 "알 수 없는 성공 확인 방식입니다:": "Unknown success check type:",
 "재시도 제한 시간이 올바르지 않습니다:": "Invalid retry time limit:",
 "최대 재시도 횟수가 올바르지 않습니다:": "Invalid maximum retry count:",
 "알 수 없는 재시도 실패 동작입니다:": "Unknown action on retry failure:",
 "보조키는 텍스트 목록이어야 합니다(예: [\"ctrl\", \"shift\"]).": "Modifier keys must be a list of text (e.g. [\"ctrl\", \"shift\"]).",
 "보조키는 ctrl/shift/alt만 사용할 수 있습니다:": "Only ctrl/shift/alt can be modifier keys:",
 "스크롤 양은 1 이상이어야 합니다(방향은 위/아래로 정합니다):": "The scroll amount must be 1 or more (the direction is set by up/down):",
 "좌표는 [x, y] 목록이어야 합니다.": "The position must be an [x, y] list.",
 "블록에서 액션 생성됨": "Action created from blocks",
 "알 수 없는 변수 연산자입니다:": "Unknown variable operator:",
 "새 액션을 현재 사이클 끝에 추가합니다": "New actions go at the end of the current cycle",
 "새 액션은 사이클에 추가하지 않고 액션 탭에만 만듭니다": "New actions are only made in the Actions tab, not added to a cycle",
 "누를 키를 입력해 주세요. 예: ctrl+s, enter, f5": "Enter the key to press. E.g. ctrl+s, enter, f5",
 "함께 누르는 키는 ctrl·shift·alt만 사용할 수 있습니다:": "Only ctrl, shift and alt can be pressed together:",
 "ctrl·shift·alt만 적었습니다 - 함께 누를 키도 입력해 주세요(예: ctrl+s).": "Only ctrl, shift or alt was entered - add the key to press with it too (e.g. ctrl+s).",
 "키보드 액션을 만들었습니다:": "Made a keyboard action:",
 "알 수 없는 붙여넣기 원본입니다:": "Unknown paste source:",
 "붙여넣을 파일 경로가 필요합니다.": "A file path to paste is needed.",
 "붙여넣을 텍스트가 필요합니다.": "Text to paste is needed.",
 "지원하지 않는 인코딩입니다:": "Unsupported encoding:",
 "알 수 없는 대상입니다:": "Unknown target:",
 "닫을 창의 제목이나 프로그램 이름 중 하나는 필요합니다.": "Either the title or the program name of the window to close is needed.",
 "알 수 없는 동작입니다:": "Unknown action:",
 "요소 종류(예: 단추, 편집)를 입력해 주세요.": "Enter the element type (e.g. button, edit).",
 "요소 이름을 입력해 주세요. 이름이 없는 요소만 ID로 찾을 수 있습니다.": "Enter the element name. Only elements without a name can be found by ID.",
 "알 수 없는 '찾지 못하면' 설정입니다:": "Unknown 'if not found' setting:",
 "대기 시간은 0초보다 크고 120초 이하여야 합니다.": "The wait time must be more than 0 seconds and at most 120 seconds.",
 "수정할 앱 요소 액션을 찾지 못했습니다.": "The app element action to edit wasn't found.",
 "값을 저장할 변수 이름이 필요합니다.": "A variable name to hold the value is needed.",
 "알 수 없는 값 출처입니다:": "Unknown value source:",
 "실행할 프로그램이나 파일의 경로가 필요합니다.": "The path of the program or file to run is needed.",
 "대상을 찾는 방법을 선택해 주세요.": "Choose how to find the target.",
 "찾을 대상(버튼 이름·텍스트 등)을 입력해 주세요.": "Enter the target to find (button name, text, etc.).",
 "무엇인지(버튼·링크·입력란 등)를 선택해 주세요.": "Choose what it is (button, link, input box, etc.).",
 "알 수 없는 브라우저 동작입니다:": "Unknown browser action:",
 "알 수 없는 브라우저 방식입니다:": "Unknown browser mode:",
 "RUNNIVE가 여는 브라우저에서는 자바스크립트 실행을 사용할 수 없습니다.": "JavaScript can't run in the browser RUNNIVE opens.",
 "다룰 대상의 선택자(CSS)가 필요합니다.": "A selector (CSS) for the target is needed.",
 "이동할 주소가 필요합니다.": "An address to go to is needed.",
 "실행할 스크립트가 필요합니다.": "A script to run is needed.",
 "결과를 저장할 변수 이름이 필요합니다.": "A variable name to hold the result is needed.",
 "디버깅 포트가 올바르지 않습니다:": "The debugging port isn't valid:",
 "제한 시간은 0보다 커야 합니다.": "The time limit must be more than 0.",
 "알 수 없는 실패 시 동작입니다:": "Unknown action on failure:",
 "알 수 없는 창 동작입니다:": "Unknown window action:",
 "창 표시 대기는 창 제목이나 프로그램 이름으로 찾습니다.": "Wait for a window finds it by window title or program name.",
 "기다릴 창의 제목이나 프로그램 이름 중 하나는 필요합니다.": "Either the title or the program name of the window to wait for is needed.",
 "다룰 창의 제목이나 프로그램 이름 중 하나는 필요합니다.": "Either the title or the program name of the window to work with is needed.",
 "창 표시 대기": "Wait for window",
 "알 수 없는 프로그램 동작입니다:": "Unknown program action:",
 "프로그램 이름이 필요합니다 (예: notepad.exe).": "A program name is needed (e.g. notepad.exe).",
 "저장할 파일 경로가 필요합니다.": "A file path to save to is needed.",
 "알 수 없는 저장 범위입니다:": "Unknown save area:",
 "전송할 문구가 필요합니다.": "Text to send is needed.",
 "알 수 없는 파일 작업입니다:": "Unknown file operation:",
 "대상 경로가 필요합니다.": "A target path is needed.",
 "복사·이동에는 목적지 경로가 필요합니다.": "Copy and move need a destination path.",
 "알 수 없는 인코딩입니다:": "Unknown encoding:",
 "알 수 없는 목록 종류입니다:": "Unknown list type:",
 "추가할 열을 입력해 주세요(한 줄에 한 열).": "Enter the fields to add (one per line).",
 "대상": "Target",
 "실행할 명령이 필요합니다.": "A command to run is needed.",
 "CMD는 여러 줄 명령의 첫 줄만 실행합니다. '실행 환경'에서 PowerShell을 선택하거나, 명령을 &&로 연결해 한 줄로 입력하세요.": "CMD runs only the first line of a multi-line command. Choose PowerShell in 'Run in', or join the commands with && on one line.",
 "CMD는 여러 줄 명령의 첫 줄만 실행합니다. shell을 powershell로 변경하거나 &&로 연결해 한 줄로 입력하세요.": "CMD runs only the first line of a multi-line command. Change shell to powershell, or join the commands with && on one line.",
 "여러 줄로 된 CMD 명령은 첫 줄만 실행됩니다. 변환하지 않습니다.": "Only the first line of a multi-line CMD command runs, so it isn't converted.",
 "새 파일 이름에 확장자가 없어 파일·폴더 작업이 폴더 이름으로 처리합니다. 변환하지 않습니다.": "The new file name has no extension, so the file action would treat it as a folder. It isn't converted.",
 "알 수 없는 셸입니다:": "Unknown shell:",
 "알 수 없는 텍스트 연산입니다:": "Unknown text operation:",
 "알 수 없는 '찾지 못했을 때' 동작입니다:": "Unknown 'when not found' action:",
 "찾을 텍스트가 필요합니다.": "Text to find is needed.",
 "추출할 정규식이 필요합니다.": "A regex to extract is needed.",
 "몇 번째 조각인지는 숫자이거나 '전부'여야 합니다.": "Which piece must be a number or 'all'.",
 "찾을 이미지 또는 텍스트를 하나 이상 지정하세요.": "Specify at least one image or text to find.",
 "찾을 대상": "Target to find",
 "(등장 대기 트리거 포함)": "(includes a wait-for-appear trigger)",
 "(사이클에 추가하지 않음)": "(not added to a cycle)",
 "창을 기다릴 시간이 숫자가 아닙니다.": "The window wait time isn't a number.",
 "닫을": "close",
 "다룰": "work with",
 "녹화 재생 배속은 0보다 큰 유한한 숫자여야 합니다.": "The recording playback speed must be a finite number greater than 0.",
 "녹화 누름 시간": "Recorded press time",
 "녹화 지점 간격": "Recorded point interval",
 "좌표는 유한한 숫자 [x, y] 목록이어야 합니다.": "The position must be an [x, y] list of finite numbers.",
 "드래그 경로는 유한한 숫자 [x, y] 목록이어야 합니다.": "The drag path must be [x, y] lists of finite numbers.",
 "분리하려던 녹화의 위치가 변경됐습니다. 목록을 확인하고 다시 분리하세요.": "The recording you wanted to split has moved. Check the list and split it again.",
 "녹화의 입력 수와 좌표 수가 맞지 않습니다. 편집 창을 다시 열어 주세요.": "The recording's inputs and positions don't match. Reopen the edit window.",
 "창 동작": "Window action",
 "프로그램 동작": "Program action",
 "브라우저 동작": "Browser action",
 "액션 수정됨": "Action edited",
 "잘못된 액션 ID": "Invalid action ID",
 "배경 입력 시험": "Background input test",
 "먼저 이 사이클의 ‘창 안에서’를 켜고 창을 지정하세요. (배경 입력은 어느 창에 전송할지가 필요합니다)": "First turn on ‘in window’ for this cycle and choose the window. (Background input needs to know which window to send to.)",
 "다른 입력 작업이 진행 중에는 배경 입력을 시험할 수 없습니다.": "Background input can't be tested while another input task is going.",
 "전송 중 오류:": "Error while sending:",
 "알 수 없는 액션 반복 방식입니다:": "Unknown action repeat type:",
 "사이클 액션 수정됨": "Cycle action edited",
 "이 사이클은 실행 순서에 없어 '반복이 끝난 뒤'를 정할 수 없습니다.": "This cycle isn't in the run order, so 'after the repeats finish' can't be set.",
 "이 사이클은 실행 순서의 두 곳 이상에 있어 추가할 위치를 정할 수 없습니다. 전체 실행 관리 탭에서 정하세요.": "This cycle is in two or more places in the run order, so it's unclear which one to follow. Set it in the Run plan tab.",
 "마지막 줄이 동작이 아니라(⏳ 조건 대기·🔀 조건 분기·🔢 변수 줄) 시간을 붙일 수 없습니다. 동작 줄 뒤에만 붙습니다.": "The last line isn't an action (⏳ wait, 🔀 branch or 🔢 variable line), so a time can't be added. It only goes after action lines.",
 "마지막 줄이 동작이 아니라( 대기· 조건 분기· 변수 줄) 시간을 붙일 수 없습니다. 동작 줄 뒤에만 붙습니다.": "The last line isn't an action ( wait, branch or variable line), so a time can't be added. It only goes after action lines.",
 "수식이 비어 있습니다.": "The formula is empty.",
 "트리거에 연결된 조건이 없습니다:": "There's no condition for the trigger to point to:",
 "알 수 없는 트리거 동작입니다:": "Unknown trigger action:",
 "알 수 없는 시간 초과 동작입니다:": "Unknown timeout action:",
 "알 수 없는 '실행한 뒤' 동작입니다:": "Unknown 'after running' action:",
 "트리거의 시간 제한이 올바르지 않습니다:": "Invalid trigger time limit:",
 "알 수 없는 실행 순서 반복 방식입니다:": "Unknown run order repeat type:",
 "사이클 트리거 설정 수정됨": "Cycle trigger settings edited",
 "좌표 미리보기 표시에 실패했습니다 (좌표 자체에는 영향 없음)": "Couldn't show the position preview (the position itself isn't affected)",
 "화면 캡처 전 창 최소화 실패": "Couldn't minimize the window before the screen capture",
 "화면 영역 캡처 실패": "Screen area capture failed",
 "화면 캡처 후 창 복원": "Restore window after the screen capture",
 "매크로가 실행되는 동안에는 찾아볼 수 없습니다.": "Can't search while a macro is running.",
 "이미지·텍스트 조건만 현재 화면에서 찾아볼 수 있습니다.": "Only image and text conditions can be searched on the current screen.",
 "화면을 캡처하지 못했습니다": "Couldn't capture the screen",
 "현재 화면에서 찾아보지 못했습니다:": "Couldn't search the current screen:",
 "현재 화면에서 찾아보지 못했습니다.": "Couldn't search the current screen.",
 "화면 영역을 이미지로 가져오지 못했습니다.": "Couldn't get the screen area as an image.",
 "검색 영역을 가져오지 못했습니다.": "Couldn't get the search area.",
 "글로벌 백그라운드 트리거 업데이트 됨": "Global background triggers updated",
 "AI에게 할 질문이 필요합니다.": "A question to ask the AI is needed.",
 "AI 판단의 답은 서로 다른 두 가지여야 합니다.": "An AI decision needs two different answers.",
 "이미지 조건에는 찾을 이미지가 하나 이상 필요합니다.": "An image condition needs at least one image to find.",
 "텍스트 조건에는 찾을 텍스트가 하나 이상 필요합니다.": "A text condition needs at least one piece of text to find.",
 "감지 방식은 always/appear/disappear 중 하나여야 합니다:": "The detection mode must be always, appear or disappear:",
 "여러 대상 판정은 any/all 중 하나여야 합니다:": "The multi-target rule must be any or all:",
 "텍스트 비교 방식은 word/contains 중 하나여야 합니다:": "The text matching mode must be word or contains:",
 "이 조건은 백그라운드 감시에 사용되고 있어 AI 판단으로 변경할 수 없습니다 - AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다.": "This condition is used by a background watch, so it can't become an AI decision - AI decision conditions can't be used for background watches.",
 "조건 수정됨": "Condition edited",
 "AI에게 요청할 때만 사용하는 기능입니다.": "This is only for when an AI handles it.",
 "'이 사이클 중단'은 전체 실행의 대기(포그라운드) 트리거에서 사용할 수 없습니다 - 대기 트리거의 위치에는 실행 중인 사이클이 없습니다. 다른 동작을 선택해 주세요.": "'Stop current cycle' can't be used in a run plan wait (foreground) trigger - no cycle is running at that point. Choose another action.",
 "AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다.": "AI decision conditions can't be used for background watches.",
 "알 수 없는 전체 실행 항목 종류입니다:": "Unknown run plan item type:",
 "전체 실행 항목의 사이클 번호가 올바르지 않습니다:": "Invalid cycle number in the run plan item:",
 "반복이 끝난 뒤 대기 시간이 올바르지 않습니다:": "Invalid wait time after the repeats finish:",
 "전체 실행 트리거의 조건 번호가 올바르지 않습니다:": "Invalid condition number in the run plan trigger:",
 "전체 실행 트리거의 시간 제한이 올바르지 않습니다:": "Invalid time limit in the run plan trigger:",
 "알 수 없는 시퀀스 후 동작입니다:": "Unknown after-sequence action:",
 "알 수 없는 전체 실행 항목 반복 방식입니다:": "Unknown run plan item repeat type:",
 "실행 순서를 변경했습니다 (파일에 저장하려면 💾 매크로 저장)": "Changed the run order (to keep it in the file, 💾 Save macro)",
 "실행 순서를 변경했습니다 (파일에 저장하려면 매크로 저장)": "Changed the run order (to keep it in the file, Save macro)",
 "알 수 없는 전체 반복 방식입니다:": "Unknown repeat-all type:",
 "실행 설정을 저장했습니다": "Saved the run settings",
 "value=(숫자) 또는 text=(텍스트)가 필요합니다.": "value=(number) or text=(text) is needed.",
 "변수를 찾을 수 없습니다": "Variable not found",
 "파일 이름에는 경로 또는 \\/:*?\"<>| 문자를 사용할 수 없습니다.": "A file name can't contain a path or the characters \\/:*?\"<>|.",
 "파일 이름은 공백이나 마침표로 끝날 수 없습니다.": "A file name can't end with a space or a period.",
 "Windows에서 사용할 수 없는 파일 이름입니다.": "This file name can't be used in Windows.",
 "🔁 실행 순서가 변경됨": "🔁 Run order changed",
 "실행 순서가 변경됨": "Run order changed",
 "새로 만듦": "Newly made",
 "내용이 변경됨": "Content changed",
 "저장 전": "Before saving",
 "저장하지 못했습니다(원래 파일은 그대로입니다):": "Couldn't save (the original file is unchanged):",
 "예제를 준비하지 못했습니다:": "Couldn't prepare the example:",
 "파일을 저장하지 못했습니다:": "Couldn't save the file:",
 "패키지를 만들지 못했습니다:": "Couldn't make the package:",
 "(저장한 보안 키와 같은 텍스트는 가렸습니다)": "(text matching secrets was hidden)",
 "파일을 읽지 못했습니다.": "Couldn't read the file.",
 "가져온 작업": "Imported macro",
 "확인한 패키지가 없습니다. 파일을 다시 선택해 주세요.": "No package has been looked at. Choose the file again.",
 "매크로가 실행 중입니다. 끝난 뒤 변경해 주세요.": "A macro is running. Change it after it ends.",
 "새": "new",
 "판": "version",
 "파일을 불러오지 못했습니다:": "Couldn't load the file:",
 "저장할 실행 로그가 없습니다.": "There's no run log to save.",
 "실행 로그를 저장하지 못했습니다:": "Couldn't save the run log:",
 "이 버전을 읽지 못했습니다:": "Couldn't read this version:",
 "🔁 실행 순서·전체 반복이 달라짐": "🔁 Run order and repeat-all changed",
 "실행 순서·전체 반복이 달라짐": "Run order and repeat-all changed",
 "복원할 버전을 v2 형식으로 변환하지 못해 되돌리지 않았습니다:": "The version to revert to couldn't be converted to v2 text, so nothing was reverted:",
 "현재 매크로를 안전하게 보관할 수 없어 되돌리지 않았습니다:": "The current macro couldn't be kept safely, so nothing was reverted:",
 "복원 전": "Before restoring",
 "되돌리지 못했습니다:": "Couldn't revert:",
 "되돌린 매크로를 불러오지 못했습니다.": "Couldn't load the reverted macro.",
 "파일 복구 실패:": "File restore failed:",
 "화면 상태 복구 실패:": "Screen state restore failed:",
 "버전을 불러오지 못해 현재 매크로로 되돌렸습니다:": "Couldn't load the version, so it went back to the current macro:",
 "실패 분석 패키지를 찾을 수 없습니다. 폴더가 삭제됐을 수 있습니다.": "The failure analysis package can't be found. The folder may have been deleted.",
 "파일을 선택할 창을 열 수 없습니다(RUNNIVE 앱 창에서 눌러 주세요).": "Can't open the file picker (press it in the RUNNIVE app window).",
 "알 수 없는 종류입니다:": "Unknown type:",
 "백업을 만들지 못했습니다:": "Couldn't make the backup:",
 "매크로가 실행되는 동안에는 복원할 수 없습니다.": "Can't restore while a macro is running.",
 "복원하지 못했습니다:": "Couldn't restore:",
 "삭제했습니다": "Deleted",
 "로그인용 RUNNIVE Edge 창이 열려 있습니다. 열려 있는 창을 닫은 뒤 다시 정리하세요.": "The RUNNIVE Edge window for signing in is open. Close it, then clean up again.",
 "남은 로그인이 없습니다": "No sign-ins left",
 "휴지통으로 이동했습니다(휴지통을 비우면 완전히 삭제됩니다)": "Moved to the Recycle Bin (emptying it deletes them for good)",
 "매크로가 실행되는 동안에는 정리할 수 없습니다.": "Can't clean up while a macro is running.",
 "AI 연결 끊기(연결 토큰 폐기, Claude·Codex 설정의 RUNNIVE 항목 삭제)": "Disconnect AI (revoke connection tokens, remove the RUNNIVE entries from Claude and Codex settings)",
 "껐습니다": "Turned off",
 "로그인하면 켜기 끄기": "Turn off start at sign-in",
 "AI용 작업 설명서(SKILL) 휴지통으로": "Move the AI task guide (SKILL) to the Recycle Bin",
 "원격 알림 웹훅 주소·봇 토큰 삭제": "Clear the remote notification webhook address and bot token",
 "앱 브라우저 로그인·사이트 데이터 삭제": "Clear the app browser's sign-ins and site data",
 "RUNNIVE Edge 로그인(쿠키·저장된 비밀번호) 휴지통으로": "Move RUNNIVE Edge sign-ins (cookies, saved passwords) to the Recycle Bin",
 "🧹 삭제하기 전 정리를 마쳤습니다. 남은 데이터 폴더는 직접 정하세요.": "🧹 Finished cleaning up before removal. Decide on the remaining data folder yourself.",
 "삭제하기 전 정리를 마쳤습니다. 남은 데이터 폴더는 직접 정하세요.": "Finished cleaning up before removal. Decide on the remaining data folder yourself.",
 "알 수 없는 알림입니다:": "Unknown notification:",
 "보고 파일이 없습니다. 오류 보고를 다시 만들어 주세요.": "There's no report file. Make the error report again.",
 "보고를 받을 메일 주소가 정해져 있지 않습니다.": "No email address is set to receive reports.",
 "문의 창 주소가 정해져 있지 않습니다.": "No contact page address is set.",
 "열지 못했습니다:": "Couldn't open it:",
 "알 수 없는 버튼입니다.": "Unknown button.",
 "진단 파일을 만들지 못했습니다:": "Couldn't make the diagnostics file:",
 "문제 보고용 진단 파일을 저장했습니다.": "Saved the diagnostics file for reporting a problem.",
 "문제 보고용 진단 파일을 만들었습니다.": "Made the diagnostics file for reporting a problem.",
 "중지할 때까지 반복": "Repeat until stopped",
 "추가한 액션이 없습니다": "No actions added",
 "웹": "Web",
 "창 조절": "Window control",
 "자동 저장이 다시 정상 동작합니다.": "Autosave is working normally again.",
 "자동 저장본을 읽을 수 없습니다:": "Can't read the autosave:",
 "복구할 자동 저장본이 없습니다.": "There's no autosave to recover.",
 "자동 저장본을 불러오지 못했습니다:": "Couldn't load the autosave:",
 "자동 저장본을 복구했습니다. 원하는 이름으로 저장하세요.": "Recovered the autosave. Save it under the name you want.",
 "자동 저장본을 불러오지 못했습니다.": "Couldn't load the autosave.",
 "자동 저장본을 삭제하지 못했습니다:": "Couldn't delete the autosave:",
 "정지 키 F10": "Stop key F10",
 "알 수 없는 리허설 방식입니다:": "Unknown rehearsal mode:",
 "알 수 없는 F9 범위입니다:": "Unknown F9 scope:",
 "알 수 없는 편집 방식입니다:": "Unknown editing mode:",
 "알 수 없는 화면 모드입니다:": "Unknown appearance:",
 "알 수 없는 화면 언어입니다:": "Unknown display language:",
 "앱 설정 파일을 읽지 못했습니다(다른 프로그램이 잡고 있음). 잠시 뒤 다시 하세요.": "Couldn't read the app settings file (another program has it open). Try again shortly.",
 "앱 설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다.": "Couldn't save the app settings. The existing settings are kept.",
 "Discord 웹훅 URL이 올바르지 않습니다. https://discord.com/api/webhooks/... 형태여야 합니다.": "The Discord webhook URL isn't valid. It must look like https://discord.com/api/webhooks/...",
 "Telegram은 봇 토큰과 chat id가 모두 필요합니다.": "Telegram needs both the bot token and the chat id.",
 "밖에서 답하기는 봇과의 1:1 대화에서만 됩니다. chat id가 -로 시작하면 단체방이라 방 안 누구나 답할 수 있어 차단했습니다. 봇과 1:1 대화의 chat id를 입력해 주세요.": "Answering from outside only works in a one-on-one chat with the bot. A chat id starting with - is a group, where anyone in it could answer, so it's blocked. Enter the chat id of your one-on-one chat with the bot.",
 "알림 설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다.": "Couldn't save the notification settings. The existing settings are kept.",
 "먼저 봇 토큰을 입력하세요(@BotFather가 준 123456:ABC… 형식).": "Enter the bot token first (the 123456:ABC… one from @BotFather).",
 "chat id 찾기(받기만)": "Find chat id (receive only)",
 "아직 봇에게 온 메시지가 없습니다. 휴대폰 텔레그램에서 그 봇을 찾아 아무 말이나(예: 안녕) 전송한 뒤 다시 누르세요.": "The bot hasn't received any messages yet. Find the bot in Telegram on your phone, send it anything (e.g. hi), then press again.",
 "🧪 RUNNIVE 알림 테스트 메시지입니다.": "🧪 This is a RUNNIVE notification test message.",
 "RUNNIVE 알림 테스트 메시지입니다.": "This is a RUNNIVE notification test message.",
 "활성화된 알림 채널이 없습니다. Discord나 Telegram을 켜고 저장하세요.": "No notification channel is turned on. Turn on Discord or Telegram and save.",
 "⚠️ 앞선 알림 전송이 아직 끝나지 않아 이번 알림은 건너뛰었습니다. 웹훅 주소가 살아 있는지 확인해 주세요(⚙️ 설정 → 알림).": "⚠️ The previous notification hasn't finished sending, so this one was skipped. Check that the webhook address is still valid (⚙️ Settings → Notifications).",
 "앞선 알림 전송이 아직 끝나지 않아 이번 알림은 건너뛰었습니다. 웹훅 주소가 살아 있는지 확인해 주세요( 설정 → 알림).": "The previous notification hasn't finished sending, so this one was skipped. Check that the webhook address is still valid ( Settings → Notifications).",
 "RUNNIVE 매크로 저장소가 아직 준비되지 않았습니다.": "The RUNNIVE workflow store isn't ready yet.",
 "RUNNIVE AI 제작 도구가 아직 준비되지 않았습니다.": "The RUNNIVE AI authoring tools aren't ready yet.",
 "관리형 브라우저가 아직 준비되지 않았습니다.": "The managed browser isn't ready yet.",
 "이 승인은 RUNNIVE 앱 화면에서 사용자가 직접 해야 합니다.": "This approval has to be done by the user in the RUNNIVE app.",
 "명령줄 (Ornel.exe --agent)": "Command line (Ornel.exe --agent)",
 "매크로 안전 설정을 확인할 수 없어 실행을 중단했습니다:": "Couldn't check the workflow's safety settings, so the run was stopped:",
 "●●●● (비밀 입력 - 표시하지 않음)": "●●●● (secret input - not shown)",
 "이 매크로는 실행할 때마다 사용자 확인이 필요합니다.": "This macro needs the user's confirmation every time it runs.",
 "이 매크로는 프로그램·파일 경로 같은 위치에 입력값이 들어가 값마다 사용자 확인이 필요합니다.": "This macro puts inputs into places like program or file paths, so each value needs the user's confirmation.",
 "이 매크로를 처음 실행합니다.": "This macro is running for the first time.",
 "이 복구 방법은 다른 매크로용입니다.": "This recovery is for a different workflow.",
 "액션:": "Action:",
 "첫 번째:": "First:",
 "끝까지 실행됐습니다(성공 +1).": "ran to the end (worked +1).",
 "다시 실패했습니다(실패 +1).": "failed again (didn't work +1).",
 "켜 둔 알림 채널이 없습니다. ⚙️ 설정 → 원격 알림에서 켜 주세요.": "No notification channel is on. Turn one on in ⚙️ Settings → Remote notifications.",
 "켜 둔 알림 채널이 없습니다. 설정 → 원격 알림에서 켜 주세요.": "No notification channel is on. Turn one on in Settings → Remote notifications.",
 "수정할 실패가 없습니다(저장한 매크로의 실제 실행 실패만).": "There's no failure to fix (only real run failures of saved macros).",
 "이 복구 방법은 지금 실패와 맞지 않습니다.": "This recovery doesn't fit the current failure.",
 "저장하지 않은 변경이 있습니다. 먼저 저장한 뒤 다시 눌러 주세요.": "There are unsaved changes. Save first, then press again.",
 "화면 조건": "Screen condition",
 "이 AI 앱은 직접 완전히 끄고 다시 켜 주세요.": "Fully close this AI app yourself and open it again.",
 "실행 중이던 매크로": "Macro that was running",
 "AI 녹화": "AI recording",
 "알 수 없는 방식입니다:": "Unknown mode:",
 "설정을 저장하지 못했습니다. 기존 설정은 그대로 유지됩니다.": "Couldn't save the settings. The existing settings are kept.",
 "✍️ AI가 매크로를 저장·수정할 때:": "✍️ When the AI saves or edits a macro:",
 "AI가 매크로를 저장·수정할 때:": "When the AI saves or edits a macro:",
 "내가 먼저 보고 승인합니다(직접 승인).": "I check and approve first (direct approval).",
 "바로 저장합니다(오토).": "Save right away (auto).",
 "알 수 없는 도구 범위입니다:": "Unknown tool scope:",
 "핵심만(가볍게)": "Core only (light)",
 "모든 도구": "All tools",
 "액션 테스트가 실행 중입니다. 끝난 뒤 다시 시도하세요.": "An action test is running. Try again after it ends.",
 "화면 녹화 준비 또는 녹화 중에는 실행할 수 없습니다.": "Can't run while screen recording is starting or running.",
 "RUNNIVE를 닫는 중입니다.": "RUNNIVE is closing.",
 "표시할 창이 없습니다.": "There's no window to show.",
 "이 PC에서": "On this PC:",
 "저장된 매크로 파일 이름이 필요합니다.": "A saved macro file name is needed.",
 "단축키를 저장하지 못했습니다.": "Couldn't save the shortcut.",
 "안전 모드라 단축키는 저장만 했습니다. 다음에 일반 모드로 시작하면 적용됩니다.": "In safe mode, the shortcut was only saved. It works the next time RUNNIVE starts normally.",
 "AI가 본 화면": "Screen the AI saw",
 "그 경로에 실행 파일이 없습니다.": "There's no program at that path.",
 "주소는 PC 안 AI에만 입력합니다.": "The address is only for the AI on this PC.",
 "알 수 없는 실행기입니다.": "Unknown decision source.",
 "RUNNIVE 시험: 4 + 3 = ?": "RUNNIVE test: 4 + 3 = ?",
 "AI 수정안을 취소했습니다. 매크로는 그대로입니다.": "Canceled the AI's proposed fix. The macro is unchanged.",
 "되돌리려면 저장 목록의 🕘를 누르세요.": "To revert, press 🕘 in the saved list.",
 "되돌리려면 저장 목록의 를 누르세요.": "To revert, press in the saved list.",
 "실패 분석 이력은 저장하지 못했습니다:": "Couldn't save the failure analysis history:",
 "AI 활동 기록을 읽을 수 없습니다:": "Can't read the AI activity record:",
 "RUNNIVE 안 브라우저 작업에 실패했습니다:": "The browser task inside RUNNIVE failed:",
 "기본 브라우저로 열 페이지가 없습니다.": "There's no page to open in the default browser.",
 "기본 브라우저를 열지 못했습니다:": "Couldn't open the default browser:",
 "파일을 선택할 창을 열 수 없습니다.": "Can't open the file picker.",
 "파일 선택 창을 열지 못했습니다:": "Couldn't open the file picker:",
 "서버 작업에 실패했습니다:": "The server task failed:",
 "설명서 폴더에 쓰지 못했습니다:": "Couldn't write to the guide folder:",
 "Edge 창을 열지 못했습니다:": "Couldn't open the Edge window:",
 "🎯 선택은 🧭 Edge 창이나 🪟 RUNNIVE 창 안 브라우저에서만 됩니다.": "🎯 Picking only works in the 🧭 Edge window or the browser inside the 🪟 RUNNIVE window.",
 "선택은 Edge 창이나 RUNNIVE 창 안 브라우저에서만 됩니다.": "Picking only works in the Edge window or the browser inside the RUNNIVE window.",
 "매크로 실행 중에는 선택할 수 없습니다. 끝난 뒤 다시 눌러 주세요.": "Can't pick while a macro is running. Press again after it ends.",
 "이미 선택하는 중입니다. 열린 창에서 선택하거나 Esc로 취소하세요.": "Already picking. Pick in the open window or cancel with Esc.",
 "로그인용 Edge 창이 열려 있습니다. 열려 있는 창을 닫은 뒤 다시 누르세요.": "The Edge window for signing in is open. Close it and press again.",
 "선택 창을 열지 못했습니다:": "Couldn't open the picker window:",
 "선택하지 못했습니다:": "Couldn't pick:",
 "조건을 찾을 수 없습니다.": "Condition not found.",
 "AI 판단 조건을 찾을 수 없습니다.": "AI decision condition not found.",
 "저장한 매크로에서만 고정할 수 있습니다. 먼저 저장해 주세요.": "Only saved macros can be locked in. Save first.",
 "저장하지 않은 변경이 있습니다. 먼저 저장한 뒤 다시 눌러 주세요 (고정하기 전 모습이 🕘 버전에 그대로 남도록).": "There are unsaved changes. Save first, then press again (so the state before locking in stays in 🕘 versions).",
 "저장하지 않은 변경이 있습니다. 먼저 저장한 뒤 다시 눌러 주세요 (고정하기 전 모습이 버전에 그대로 남도록).": "There are unsaved changes. Save first, then press again (so the state before locking in stays in versions).",
 "최근 기록이 항상 같은 답이 아니거나 답을 알 수 없어(숫자·텍스트 답은 지문만 저장합니다) 고정할 수 없습니다.": "It can't be locked in because the recent answers weren't always the same or the answer is unknown (number and text answers only keep a fingerprint).",
 "고정했습니다.": "locked in.",
 "답을 받았습니다. 한도 시계가 돌기 시작했습니다.": "Got an answer. The limit clock has started.",
 "저장하지 않은 매크로 변경 사항이 있습니다. 지금 닫으면 이 내용은 사라집니다.": "There are unsaved macro changes.\nClosing now will lose them.",
 "닫기 전에 확인하세요": "Check before closing",
 "저장하지 않은 변경이 있습니다": "There are unsaved changes",
 "녹화한 동작 {n}개를 아직 매크로에 추가하지 않았습니다(녹화 검토 중). 닫으면 이 녹화는 버립니다.": "{n} recorded actions haven't been added to the macro yet (in recording review).\nClosing discards this recording.",
 "실행·녹화 중에는 다시 켤 수 없습니다. ■ 정지하거나 녹화를 종료한 뒤 다시 누르세요.": "Can't restart while running or recording. Press ■ Stop or finish recording, then press again.",
 "저장하지 않은 매크로 변경이 있습니다. 💾 저장한 뒤 다시 누르세요.": "There are unsaved macro changes. 💾 Save, then press again.",
 "저장하지 않은 매크로 변경이 있습니다. 저장한 뒤 다시 누르세요.": "There are unsaved macro changes. Save, then press again.",
 "RUNNIVE 앱 창에서만 다시 켤 수 있습니다.": "Restarting only works from the RUNNIVE app window.",
 "다시 켜지 못했습니다:": "Couldn't restart:",
 "창 목록을 읽지 못했습니다:": "Couldn't read the window list:",
 "다른 AI 연결의 heartbeat를 대신 전송할 수 없습니다.": "Can't send another AI connection's heartbeat for it.",
 "이 AI 연결은 '화면 확인' 권한이 꺼져 있어 스크린샷을 주지 않습니다.": "This AI connection has 'View screen' turned off, so no screenshots are given.",
 "수정안을 제출했습니다. 사용자가 확인해야 적용됩니다.": "The proposed fix was submitted. It applies once the user approves it.",
 "녹화 승인은 RUNNIVE 화면에서 사용자가 직접 해야 합니다.": "Recording approval has to be done by the user on the RUNNIVE screen.",
 "AI 브라우저 작업": "AI browser task",
 "입력 주소": "Input address",
 "실행 입력의 주소": "Address from run input",
 "최신 관찰 ID로 행동을 다시 확인하세요.": "Check the action again with the latest observation ID.",
 "브라우저 클릭·입력을 RUNNIVE 앱 화면에서 먼저 승인해 주세요.": "Approve browser clicks and typing first on the RUNNIVE app screen.",
 "다른 연결의 Trace는 볼 수 없습니다.": "Another connection's trace can't be viewed.",
 "Trace 또는 저장 이름이 미리보기 후 달라졌습니다.": "The trace or save name changed after the preview.",
 "이 Trace에는 판단이 있습니다. 미리보기의 경고를 확인하고 직선 재생을 명시적으로 승인하세요.": "This trace includes decisions. Check the warnings in the preview and explicitly approve straight-line replay.",
 "RUNNIVE 앱 화면에서만 볼 수 있습니다.": "This can only be viewed on the RUNNIVE app screen.",
 "AI Computer Use 라이브러리가 준비되지 않았습니다.": "The AI Computer Use library isn't ready.",
 "기록을 찾을 수 없습니다:": "Record not found:",
 "원본 대화를 읽을 수 없습니다(삭제됐거나 이동했거나 클라우드에만 있음).": "Can't read the original conversation (deleted, moved, or only in the cloud).",
 "이 단계에는 화면 이미지가 없습니다.": "This step has no screenshot.",
 "이 내용으로는 매크로를 만들 수 없습니다:": "A macro can't be made from this:",
 "찾을 수 없습니다:": "Not found:",
 "확인한 뒤 내용이 달라졌습니다. [취소]를 누르고 [매크로로 저장]을 다시 누르세요.": "The content changed after you checked it. Click [Cancel], then click [Save as macro] again.",
 "'앞 페이지에서 이어서 하기'를 선택한 작업은 열린 매크로에만 추가할 수 있습니다. 새 파일로 만들려면 [웹 주소 입력]을 누르세요.": "Tasks set to ‘Continue on the previous page’ can only go into the open macro. To make a new file, choose [Enter web address].",
 "액션은 열린 매크로의 액션 목록에 추가합니다. 새 파일은 사이클로 만드세요.": "Actions go into the open macro's action list. Make a new file as cycles.",
 "목적지는 열린 매크로 또는 새 파일입니다.": "The destination is the open macro or a new file.",
 "매크로 실행 중에는 추가할 수 없습니다.": "Can't add while a macro is running.",
 "(리허설 예시)": "(rehearsal example)",
 "AI 기록 리허설": "AI record rehearsal",
 "판단 창구가 준비되지 않았습니다.": "The decision desk isn't ready.",
 "승인 절차를 거치지 않은 AI 사용을 차단했습니다:": "Blocked an AI write that skipped approval:",
 "직접 승인 모드입니다. 사용자가 RUNNIVE 화면에서 변경될 내용을 보고 승인해야 저장됩니다. 승인하면 이 요청 그대로 저장되니 같은 요청을 다시 전송하지 말고, 사용자에게 승인을 부탁한 뒤 get_workflow_write로 결과를 확인하세요.": "Direct approval mode. It's saved only after the user sees the changes on the RUNNIVE screen and approves. If approved, this request is saved as is, so don't send the same request again - ask the user for approval, then check the result with get_workflow_write.",
 "복구 패치 검증에 실패했습니다.": "The recovery patch failed validation.",
 "🔒 매번 사용자가 확인하던 매크로를 첫 번만 확인하도록 낮춥니다": "🔒 Lowers a macro that needed a person's check every time to needing it only the first time",
 "매번 사용자가 확인하던 매크로를 첫 번만 확인하도록 낮춥니다": "Lowers a macro that needed a person's check every time to needing it only the first time",
 "✅ 성공 판정에서 제외합니다:": "✅ Removed from the success check:",
 "성공 판정에서 제외합니다:": "Removed from the success check:",
 "알림 전송은 명령줄에서만 사용할 수 있습니다.": "Sending notifications only works from the command line.",
 "전송할 프롬프트가 비어 있습니다.": "The text to send is empty.",
 "신호 상태는 ok 또는 error만 사용할 수 있습니다.": "The signal status can only be ok or error.",
 "신호를 받을 매크로가 실행 중이 아닙니다.": "No macro is running to receive the signal.",
 "스크립트를 읽은 뒤 매크로가 다른 곳에서 변경되었습니다. 새로 불러온 뒤 다시 수정하세요.": "The macro was changed elsewhere after the script was read. Load it again, then edit.",
 "내보내기 실패:": "Export failed:",
 "파일을 찾을 수 없습니다:": "File not found:",
 "script 또는 filename 중 하나가 필요합니다.": "Either script or filename is needed.",
 "임시 스크립트 상태를 불러오지 못했습니다.": "Couldn't load the temporary script state.",
 "검사하지 못했습니다:": "Couldn't check:",
 "시간 조건": "Time condition",
 "전체 반복이 '무한 반복'이라 F10으로 정지할 때까지 처음부터 계속 실행됩니다 — 한 번만 하려면 왼쪽 '세부 편집'의 🛠️ 전체 실행 관리에서 전체 반복을 '횟수 지정 1'로 변경하세요": "Repeat all is 'repeat forever', so it keeps running from the start until you stop it with F10 - to run once, change repeat all to 'count 1' in 🛠️ Run plan under 'Detailed editing' on the left",
 "전체 반복이 '무한 반복'이라 F10으로 정지할 때까지 처음부터 계속 실행됩니다 — 한 번만 하려면 왼쪽 '세부 편집'의 전체 실행 관리에서 전체 반복을 '횟수 지정 1'로 변경하세요": "Repeat all is 'repeat forever', so it keeps running from the start until you stop it with F10 - to run once, change repeat all to 'count 1' in Run plan under 'Detailed editing' on the left",
 "스크립트 일부 적용됨": "Script partly applied",
 "저장 실패(원본은 그대로 있습니다):": "Save failed (the original is unchanged):",
 "스크립트 저장 완료:": "Script saved:",
 "SCRIPT_FORMAT.md을 찾을 수 없습니다.": "SCRIPT_FORMAT.md not found.",
 "실제 화면 위치 확인 중 - 표시를 드래그해 이동할 수 있습니다 · ESC: 편집 창으로 돌아가기": "Checking the real screen position - you can drag the marker · ESC: back to the editor",
 "좌표 편집기 시작 실패": "Couldn't start the position editor",
 "실제 화면 확인 중 창 내리기 실패": "Couldn't minimize the window while checking the real screen",
 "실제 화면 확인 표시 정리 실패": "Couldn't clear the real screen check markers",
 "실제 화면 확인 후 편집 창 복원": "Restore the editor after checking the real screen",
 "좌표 편집기 오버레이 종료 실패": "Couldn't close the position editor overlay",
 "좌표 편집기 마우스 훅 해제 실패": "Couldn't release the position editor mouse hook",
 "간단 실행": "Simple run",
 "별도의 백그라운드 감시 조건이 있습니다.": "There's a separate background watch condition.",
 "실행 순서에 알 수 없는 항목이 있습니다.": "The run order has an unknown item.",
 "간단 모드에서 표시할 수 없는 실행 항목이 있습니다.": "The run order has an item simple mode can't show.",
 "실행 조건이 존재하지 않는 조건을 참조합니다.": "A start condition refers to a condition that doesn't exist.",
 "백그라운드 감시가 포함되어 있습니다.": "It includes a background watch.",
 "조건이 별도의 액션이나 사이클을 호출합니다.": "A condition calls a separate action or cycle.",
 "조건 감지 후 고급 실행 지시가 설정되어 있습니다.": "An advanced run instruction is set for after the condition is detected.",
 "조건 시간 초과 후 고급 실행 지시가 설정되어 있습니다.": "An advanced run instruction is set for after the condition times out.",
 "조건 안에 별도의 실행 순서가 있습니다.": "A condition contains its own run order.",
 "실행 순서에 여러 사이클이 있습니다.": "The run order has several cycles.",
 "사이클 참조가 올바르지 않습니다.": "A cycle reference isn't valid.",
 "실행 조건이 동작 순서 뒤에 배치되어 있습니다.": "A start condition is placed after the actions.",
 "전체 실행 순서에서 사이클을 반복합니다.": "The run plan repeats a cycle.",
 "전체 실행 순서에 고급 대기 설정이 있습니다.": "The run plan has advanced wait settings.",
 "서로 다른 사이클에 동작이 있습니다.": "Actions are in different cycles.",
 "사이클 자체에 반복 설정이 있습니다.": "A cycle has its own repeat setting.",
 "동작이 화면 순서와 다른 사용자 지정 순서로 실행됩니다.": "Actions run in a custom order different from the screen order.",
 "다른 사이클에도 동작이 있습니다.": "Other cycles contain actions too.",
 "고급 모드에서 묶어 둔 분할 녹화가 있습니다.": "There's a split recording grouped in advanced mode.",
 "동작이 존재하지 않는 액션을 참조합니다.": "An action refers to an action that doesn't exist.",
 "동작에 랜덤·순차·수식 대기 설정이 있습니다.": "An action has a random, sequential or formula wait.",
 "개별 동작에 반복 설정이 있습니다.": "An action has its own repeat setting.",
 "실패 시 조건부 재시도가 설정된 동작이 있습니다.": "An action has a conditional retry on failure.",
 "동작 사이에 조건 분기가 있습니다.": "There's a condition branch between actions.",
 "간단 모드에서 편집할 수 없는 고급 액션이 있습니다.": "There are advanced actions that can't be edited in simple mode.",
 "Windows가 시작 프로그램 설정을 받지 않았습니다:": "Windows didn't accept the startup app setting:",
 "Windows 설정 → 앱 → 시작 프로그램에서 'RUNNIVE'가 꺼져 있습니다. 시작 프로그램 화면에서 켜 주세요(앱이 대신 켤 수 없습니다).": "You turned off 'RUNNIVE' yourself in Windows Settings → Apps → Startup. Turn it on there (the app can't do it for you).",
 "회사 정책이 시작 프로그램을 차단하고 있습니다. IT 담당자에게 문의하세요.": "A company policy is blocking startup apps. Contact your IT team.",
 "다른 데이터 폴더로 켠 RUNNIVE(시험용)이라 시작 프로그램은 변경하지 않습니다.": "This RUNNIVE was started with a different data folder (for testing), so startup apps aren't changed.",
 "시작 프로그램에 적지 못했습니다:": "Couldn't add it to startup apps:",
 "■ 문의": "■ Contact",
 "■ 더 이상 사용하지 않을 때 폴더를 삭제하기 전에 PC에 남은 설정 두 가지를 먼저 삭제해야 합니다. · 로그인할 때 켜기(⚙️ 설정에서 켰다면) · Claude·Codex 같은 AI 앱에 추가한 RUNNIVE 연결 설정 그다음 이 폴더 전체를 삭제하세요.": "■ If you're done with it\n   Before deleting the folder, first clean up two settings left on the PC.\n   · Start at sign-in (if you turned it on in ⚙️ Settings)\n   · The RUNNIVE connection settings added to AI apps like Claude and Codex\n   Then just delete this whole folder.",
 "■ 더 이상 사용하지 않을 때 폴더를 삭제하기 전에 PC에 남은 설정 두 가지를 먼저 삭제해야 합니다. · 로그인할 때 켜기( 설정에서 켜 두셨다면) · Claude·Codex 같은 AI 앱에 추가한 RUNNIVE 연결 설정 그다음 이 폴더 전체를 삭제하세요.": "■ If you're done with it Before deleting the folder, first clean up two settings left on the PC. · Start at sign-in (if you turned it on in Settings) · The RUNNIVE connection settings added to AI apps like Claude and Codex Then just delete this whole folder.",
 "저장 폴더도 함께 삭제해주세요:": "Please also delete the save folder:",
 "⚠️ 로그인할 때 켜기 -": "⚠️ Start at sign-in -",
 "로그인할 때 켜기 -": "Start at sign-in -",
 "✅ 로그인할 때 켜기 - 껐습니다": "✅ Start at sign-in - turned off",
 "로그인할 때 켜기 - 껐습니다": "Start at sign-in - turned off",
 "RUNNIVE - 백그라운드에서 켜져 있습니다": "RUNNIVE - running in the background",
 "RUNNIVE 열기": "Open RUNNIVE",
 "RUNNIVE 종료": "Quit RUNNIVE",
 "간단 모드": "Simple mode",
 "연습": "Practice",
 "끝까지": "to the end",
 "RUNNIVE 사용 기록 요약": "RUNNIVE usage summary",
 "(매크로 이름, 정지한 이유, 화면 내용은 저장하지 않았습니다. 횟수와 날짜만 있습니다.)": "(Macro names, stop reasons and screen content aren't included. Only counts and dates.)",
 "만든 날:": "Created:",
 "기간: 기록 없음": "Period: no records",
 "실행 일지: 아직 없음 (▶로 시작한 실행이 한 번도 없거나 다른 데이터 폴더를 사용함)": "Run journal: none yet (no runs with ▶ yet, or a different data folder is used)",
 "AI가 시작한 실행: 기록 없음": "Runs by an AI: no records",
 "AI가 시작한 실행: 기록 파일을 읽지 못함": "Runs by an AI: couldn't read the record file",
 "매크로별 (번호는 처음 실행한 순서)": "By macro (numbered in order of first run)",
 "본인": "Own",
 "· 연습: 이름이 '연습'으로 시작하는 매크로. 본인: 기타 매크로.": "· Practice: macros whose name starts with '연습'. Own: all other macros.",
 "· 완료되지 않음: 실행 중에 앱이 꺼짐(재부팅·정전 등). 시작 실패: 다른 실행이 진행 중이어서 시작하지 않음 - 실행 수에는 추가하지 않음.": "· Didn't finish: the app closed during the run (reboot, power loss, etc.). Didn't start: another run was going, so it didn't start - not counted in runs.",
 "· 리허설은 포함하지 않습니다.": "· Rehearsals aren't counted.",
 "— (이유 가림)": "- (reason hidden)",
 "주소를 입력해 주세요. 예: http://localhost:3000": "Enter an address. E.g. http://localhost:3000",
 "주소는 http:// 또는 https://로 시작해야 합니다.": "The address must start with http:// or https://.",
 "이름을 입력해 주세요.": "Enter a name.",
 "작업 폴더를 찾을 수 없습니다:": "Work folder not found:",
 "켜져 있는 서버는 끈 다음 수정해 주세요.": "Stop the running server before editing it.",
 "서버를 찾을 수 없습니다.": "Server not found.",
 "명령을 실행하지 못했습니다:": "Couldn't run the command:",
 "빈 파일입니다.": "The file is empty.",
 "RUNNIVE 작업 패키지(.ornel)가 아닙니다.": "Not a RUNNIVE task package (.ornel).",
 "패키지에 파일이 너무 많습니다.": "The package has too many files.",
 "패키지를 풀면 너무 큽니다.": "The package is too large when unpacked.",
 "패키지에 받을 수 없는 파일이 있습니다:": "The package has a file that can't be accepted:",
 "패키지에 같은 이름의 파일이 두 번 있습니다:": "The package has two files with the same name:",
 "RUNNIVE 작업 패키지(.ornel)가 아닙니다(bundle.json·workflow.ams가 없음).": "Not a RUNNIVE task package (.ornel) (bundle.json or workflow.ams is missing).",
 "패키지 설명(bundle.json)을 읽지 못했습니다.": "Couldn't read the package description (bundle.json).",
 "더 새로운 RUNNIVE에서 만든 패키지입니다. RUNNIVE를 업데이트한 뒤 가져오세요.": "This package was made by a newer RUNNIVE. Update RUNNIVE, then import it.",
 "패키지에서 파일이 빠졌습니다.": "A file is missing from the package.",
 "작업 글(workflow.ams)을 읽지 못했습니다.": "Couldn't read the task text (workflow.ams).",
 "패키지의 작업 내용을 읽지 못했습니다:": "Couldn't read the package's task text:",
 "확인 기록을 읽을 수 없습니다:": "Can't read the verification record:",
 "알 수 없는 확인 종류입니다:": "Unknown verification type:",
 "버전 기록을 읽을 수 없습니다:": "Can't read the version history:",
 "버전 기록 형식이 올바르지 않습니다: versions 배열이 필요합니다.": "The version history format isn't valid: a versions array is needed.",
 "이전 내용을 읽을 수 없습니다:": "Can't read the previous content:",
 "버전을 찾을 수 없습니다:": "Version not found:",
 "버전 파일을 읽을 수 없습니다:": "Can't read the version file:",
 "사용자(앱 질문 창)": "Person (app question window)",
 "판단 실행기를 사용할 수 없음": "Decision source unavailable",
 "판단하지 못함": "Couldn't decide",
 "판단 결과 형식이 맞지 않음": "Decision result has the wrong format",
 "판단 제한 시간 초과": "Decision timed out",
 "판단 실행기 오류": "Decision source error",
 "창 하나": "One window",
 "AI 판단의 출력 설정은 객체여야 합니다": "The AI decision output setting must be an object",
 "결과를 저장할 변수 이름이 올바르지 않습니다:": "The result variable name isn't valid:",
 "숫자 판단의 min이 max보다 큽니다": "The min of a number decision is larger than the max",
 "선택 판단의 후보는 비어 있지 않은 텍스트여야 합니다": "Choice decision options must be non-empty text",
 "선택 판단의 후보에 같은 값이 두 번 있습니다": "A choice decision has the same option twice",
 "판단 실행기는 하나 이상의 목록이어야 합니다": "Decision sources must be a list of one or more",
 "판단 실행기 목록에 같은 실행기가 두 번 있습니다": "The decision source list has the same source twice",
 "참/거짓(boolean) 답이 필요합니다": "A true/false (boolean) answer is needed",
 "유한한 숫자 답이 필요합니다(텍스트로 입력한 숫자는 받지 않습니다)": "A finite number answer is needed (numbers written as text aren't accepted)",
 "비어 있지 않은 텍스트 답이 필요합니다": "A non-empty text answer is needed",
 "텍스트 답에는 ${ 를 사용할 수 없습니다": "A text answer can't contain ${",
 "후보 목록에 없는 답입니다(가장 비슷한 후보를 대신 선택하지 않습니다)": "The answer isn't in the option list (the closest option isn't picked instead)",
 "알 수 없는 출력 형식입니다:": "Unknown output format:",
 "Windows 설정 → 시간 및 언어 → 언어 및 지역": "Windows Settings → Time & language → Language & region",
 "다른 언어": "another language",
 "대기 시간 수식이 비어 있습니다.": "The wait time formula is empty.",
 "대기 시간은 0 이상의 유한한 숫자여야 합니다:": "The wait time must be a finite number of 0 or more:",
 "요일을 읽을 수 없습니다:": "Can't read the days:",
 "알 수 없는 값": "Unknown value",
 "키보드": "Keyboard key",
 "요소 조작": "Element action",
 "알 수 없는 실행 항목": "Unknown run item",
 "알 수 없는 사이클": "Unknown cycle",
 "회차": "pass",
 "처리 중": "in progress",
 "정지한 위치를 파일에 저장하지 못했습니다": "Couldn't save where it stopped to the file",
 "끝까지 실행됐습니다 (": "Ran to the end (",
 "정지했습니다 (": "Stopped (",
 "실행 오버레이 종료 중 오류": "Error while closing the run overlay",
 "정지 콜백 실행 중 오류": "Error while running the stop callback",
 "화면 인식 클릭의 검색 범위가 현재 화면 밖입니다": "The find-and-click search area is off the current screen",
 "이미지 데이터가 깨졌습니다. 조건을 열어 이미지를 다시 등록하세요.": "The image data is broken. Open the condition and register the image again.",
 "임계값을 낮추거나 화면을 변경해도 해결되지 않습니다": "Lowering the threshold or changing the screen won't fix it",
 "단색 조각은 화면 아무 데에나 맞아서 사용할 수 없습니다. 텍스트·테두리처럼 특징이 있는 위치가 들어가게 다시 지정해 주세요.": "A solid-color piece matches anywhere on screen, so it can't be used. Crop it again to include something distinctive, like text or a border.",
 "임계값을 낮춰도 해결되지 않습니다": "Lowering the threshold won't fix it",
 "이 PC는 화면의 한글을 읽지 못합니다": "This PC can't read Korean on the screen",
 "AI 판단·일회성 신호 조건은 종료 성공 검증에 사용할 수 없습니다.": "AI decisions and one-time signal conditions can't be used for the end success check.",
 "내일 같은 시각에 다시 대기합니다.": "It waits again at the same time tomorrow.",
 "'한 번만'인데 날짜가 비어 있습니다 (매일 실행되게 하려면 '매일'을 선택하세요)": "It's set to 'Once' but the date is empty (to trigger every day, choose 'Daily')",
 "🔒 화면이 잠겨 있거나 보안 화면(UAC)이 열려 있어 입력하지 않고 대기합니다. 풀리면 계속합니다.": "🔒 The screen is locked or a security screen (UAC) is up, so it waits without typing. It continues once that clears.",
 "화면이 잠겨 있거나 보안 화면(UAC)이 열려 있어 입력하지 않고 대기합니다. 풀리면 계속합니다.": "The screen is locked or a security screen (UAC) is up, so it waits without typing. It continues once that clears.",
 "연결된 창 확인 실패": "Couldn't check the bound window",
 "연결된 창": "Linked window",
 "알 수 없는 창": "Unknown window",
 "키 입력이 RUNNIVE 창으로 가게 되어 정지했습니다": "Stopped because key input would go to the RUNNIVE window",
 "대상 프로그램": "Target program",
 "그 프로그램을 관리자 권한 없이 실행하세요(스토어판 RUNNIVE는 관리자 권한으로 실행할 수 없습니다)": "Run that program without admin rights (the Store version of RUNNIVE can't run as admin)",
 "그 프로그램을 관리자 권한 없이 실행하거나, RUNNIVE도 관리자 권한으로 실행하세요": "Run that program without admin rights, or run RUNNIVE as admin too",
 "전체 모니터 캡처 실패(주 모니터만 사용)": "Capturing all monitors failed (using only the main monitor)",
 "🖤 화면을 읽을 수 없어(모든 모니터가 검게 캡처됨) 판정하지 않고 대기합니다. 화면 보안 프로그램이 캡처를 차단하거나, 원격 데스크톱 창이 최소화됐을 때 그렇습니다. 화면이 보이면 계속합니다.": "🖤 The screen can't be read (every monitor captured black), so it waits without judging. This happens when a screen security program blocks capture or a Remote Desktop window is minimized. It continues once the screen is visible.",
 "화면을 읽을 수 없어(모든 모니터가 검게 캡처됨) 판정하지 않고 대기합니다. 화면 보안 프로그램이 캡처를 차단하거나, 원격 데스크톱 창이 최소화됐을 때 그렇습니다. 화면이 보이면 계속합니다.": "The screen can't be read (every monitor captured black), so it waits without judging. This happens when a screen security program blocks capture or a Remote Desktop window is minimized. It continues once the screen is visible.",
 "배경 조건 감시 실패": "Background condition watch failed",
 "이전 녹화 오버레이 정리 실패": "Couldn't clean up the previous recording overlay",
 "녹화 오버레이 초기화 실패 (화면 표시 없이 녹화는 계속됨)": "Recording overlay setup failed (recording continues without the on-screen display)",
 "마우스 훅 등록 실패 (녹화가 마우스 입력을 캡처하지 못할 수 있음)": "Mouse hook registration failed (recording may not capture mouse input)",
 "키보드 훅 등록 실패 (녹화가 키보드 입력을 캡처하지 못할 수 있음)": "Keyboard hook registration failed (recording may not capture keyboard input)",
 "녹화를 시작할 수 없습니다. 마우스와 키보드 입력 훅에 모두 연결하지 못했습니다.": "Can't start recording. Couldn't attach to either the mouse or keyboard input hook.",
 "마우스": "Mouse",
 "🔴 녹화 중 (0개 이벤트 캡처됨)": "🔴 Recording... (0 events captured)",
 "녹화 중 (0개 이벤트 캡처됨)": "Recording... (0 events captured)",
 "녹화 오버레이 종료 실패": "Couldn't close the recording overlay",
 "녹화 마우스 훅 해제 실패": "Couldn't release the recording mouse hook",
 "녹화 키보드 훅 해제 실패": "Couldn't release the recording keyboard hook",
 "AI가 요청한 녹화에서 마우스 옆 버튼(뒤로·앞으로)은 녹화할 수 없어 제외했습니다.": "The mouse side buttons (Back/Forward) can't be recorded, so they were left out of the recording the AI asked for.",
 "🎥 AI가 요청한 녹화에서 마우스 옆 버튼(뒤로·앞으로)은 녹화할 수 없어 제외했습니다.": "🎥 The mouse side buttons (Back/Forward) can't be recorded, so they were left out of the recording the AI asked for.",
 "녹화를 마쳤습니다. 캡처된 이벤트가 없습니다.": "Recording finished. No events were captured.",
 "녹화용 창 위치 조회 실패 (절대 좌표로 녹화합니다)": "Couldn't get the window position for recording (recording with absolute positions)",
 "⚠️ '창 안에서' 창이 최소화돼 있어 이번 녹화는 화면 절대 좌표로 저장됩니다. 창을 연 뒤 다시 녹화하세요.": "⚠️ The 'in window' window is minimized, so this recording is saved with absolute screen positions. Open the window and record again.",
 "⚠️ '창 안에서' 창을 찾을 수 없어 이번 녹화는 화면 절대 좌표로 저장됩니다.": "⚠️ The 'in window' window can't be found, so this recording is saved with absolute screen positions.",
 "'창 안에서' 창이 최소화돼 있어 이번 녹화는 화면 절대 좌표로 저장됩니다. 창을 연 뒤 다시 녹화하세요.": "The 'in window' window is minimized, so this recording is saved with absolute screen positions. Open the window and record again.",
 "'창 안에서' 창을 찾을 수 없어 이번 녹화는 화면 절대 좌표로 저장됩니다.": "The 'in window' window can't be found, so this recording is saved with absolute screen positions.",
 "(텍스트 - 가림)": "(text - hidden)",
 "키 입력:": "Key input:",
 "남은 이벤트가 없어 액션을 만들지 않았습니다.": "No events were left, so no action was made.",
 "시간만큼 반복": "Repeat for a time",
 "메모": "Note",
 "성공 확인": "Success check",
 "녹화 중에는 매크로를 시작할 수 없습니다. 먼저 F8로 녹화를 종료하세요.": "A macro can't start during recording. Finish recording with F8 first.",
 "⚠️ 정지한 뒤 다른 매크로를 열었거나 매크로를 수정해서 이어서 할 수 없습니다. 처음부터 하려면 ▶ 매크로 시작에서 '처음부터'를 선택하세요.": "⚠️ Another macro was opened or the macro was edited after it stopped, so it can't continue. To start over, choose 'From the start' in ▶ Start macro.",
 "정지한 뒤 다른 매크로를 열었거나 매크로를 수정해서 이어서 할 수 없습니다. 처음부터 하려면 ▶ 매크로 시작에서 '처음부터'를 선택하세요.": "Another macro was opened or the macro was edited after it stopped, so it can't continue. To start over, choose 'From the start' in ▶ Start macro.",
 "이전 실행이 아직 정지 처리 중입니다. 잠시 후 다시 시도하세요.": "The previous run is still stopping. Try again shortly.",
 "이전 조건 감시가 아직 정지 처리 중입니다. 잠시 후 다시 시도하세요.": "The previous condition watch is still stopping. Try again shortly.",
 "등록된 액션 또는 조건이 없습니다.": "There are no actions or conditions.",
 "실행할 사이클이 없습니다. 왼쪽 '세부 편집'의 '전체 실행 관리' 탭에서 실행 순서에 사이클을 추가하세요.": "There's no cycle to run. Add a cycle to the run order in the 'Run plan' tab under 'Detailed editing' on the left.",
 "⏯ 중단 지점부터 이어서 시작합니다:": "⏯ Continuing from where it stopped:",
 "중단 지점부터 이어서 시작합니다:": "Continuing from where it stopped:",
 "⚠️ 이전 중단 위치가 더 이상 유효하지 않아 처음부터 시작합니다.": "⚠️ The previous stop point is no longer valid, so it starts from the beginning.",
 "이전 중단 위치가 더 이상 유효하지 않아 처음부터 시작합니다.": "The previous stop point is no longer valid, so it starts from the beginning.",
 "⚠️ 이 사이클이 전체 실행 순서에 없어 시작할 수 없습니다. 먼저 왼쪽 '세부 편집'의 '전체 실행 관리'에 추가하세요.": "⚠️ This cycle isn't in the run plan, so it can't start. First add it in 'Run plan' under 'Detailed editing' on the left.",
 "이 사이클이 전체 실행 순서에 없어 시작할 수 없습니다. 먼저 왼쪽 '세부 편집'의 '전체 실행 관리'에 추가하세요.": "This cycle isn't in the run plan, so it can't start. First add it in 'Run plan' under 'Detailed editing' on the left.",
 "⚠️ 지정한 위치는 실행 가능한 액션이 아니라 사이클 처음부터 시작합니다.": "⚠️ The chosen spot isn't an action that can run, so it starts from the beginning of the cycle.",
 "지정한 위치는 실행 가능한 액션이 아니라 사이클 처음부터 시작합니다.": "The chosen spot isn't an action that can run, so it starts from the beginning of the cycle.",
 "▶ 지정한 위치부터 시작합니다:": "▶ Starting from the chosen spot:",
 "실행 오버레이 표시 실패 (화면 표시 없이 매크로는 계속 실행됨)": "Couldn't show the run overlay (the macro keeps running without the on-screen display)",
 "AI 판단은 한 번 확인하고 답을 기다리는 방식이라 뒤에서 계속 감시할 수 없습니다": "An AI decision asks once and waits for the answer, so it can't keep watching in the background",
 "실행 작업 스레드 시작 실패": "Couldn't start the run thread",
 "🔋 배터리로 실행 중입니다. 입력 없이 오래 대기하는 동안(시간 조건·다운로드 대기·판단) 노트북은 절전 설정 시간 + 5분 뒤 절전 모드로 전환될 수 있습니다 - 오래 실행할 때는 전원을 연결하세요.": "🔋 Running on battery. While it waits a long time without input (time conditions, download waits, decisions), the laptop may sleep after its sleep time + 5 minutes - plug in for long runs.",
 "배터리로 실행 중입니다. 입력 없이 오래 대기하는 동안(시간 조건·다운로드 대기·판단) 노트북은 절전 설정 시간 + 5분 뒤 절전 모드로 전환될 수 있습니다 - 오래 실행할 때는 전원을 연결하세요.": "Running on battery. While it waits a long time without input (time conditions, download waits, decisions), the laptop may sleep after its sleep time + 5 minutes - plug in for long runs.",
 "계속": "Continue",
 "📰 업데이트로 변경된 규칙 때문일 수 있습니다:": "📰 This may be due to rules changed by an update:",
 "업데이트로 변경된 규칙 때문일 수 있습니다:": "This may be due to rules changed by an update:",
 "실패 요약 전송 실패": "Couldn't send the failure summary",
 "화면 녹화 재생": "Screen recording playback",
 "화면에서 대상을 찾아 클릭": "Find target on screen and click",
 "텍스트 입력": "Type text",
 "앱 화면 요소 누르기·값 입력": "Click or set value on an app element",
 "조건 감시": "Condition watch",
 "조건 감시 끝": "Condition watch ended",
 "실행 상태 전송 실패": "Couldn't send the run status",
 "일시정지 상태 전송 실패": "Couldn't send the pause status",
 "일시정지 중 플로팅 바 표시 실패": "Couldn't show the floating bar while paused",
 "⏸ 일시정지됨 (Pause 키로 재개)": "⏸ Paused (press Pause to resume)",
 "일시정지됨 (Pause 키로 재개)": "Paused (press Pause to resume)",
 "재개 중 플로팅 바 숨김 실패": "Couldn't hide the floating bar while resuming",
 "▶ 재개됨": "▶ Resumed",
 "녹화 일시정지 - 지금 동작은 기록되지 않습니다 (Pause로 이어서 녹화 / F8로 종료)": "Recording paused - what you do now isn't recorded (Pause to resume recording / F8 to finish)",
 "녹화 안내문 변경 실패": "Couldn't change the recording notice",
 "단계 일시정지 상태 전송 실패": "Couldn't send the step pause status",
 "단계 하이라이트 표시 실패": "Couldn't show the step highlight",
 "단계 하이라이트 제거 실패": "Couldn't remove the step highlight",
 "이름 없는 감시": "Unnamed watch",
 "트리거의 대상 사이클 번호가 잘못됐습니다": "The trigger's target cycle number is wrong",
 "변수에 적용할 값이 숫자가 아닙니다.": "The value to apply to the variable isn't a number.",
 "0으로 나눈 나머지를 구할 수 없습니다.": "Can't get the remainder of dividing by 0.",
 "지원하지 않는 변수 연산자입니다:": "Unsupported variable operator:",
 "변수 연산 결과는 유한한 숫자여야 합니다.": "The variable result must be a finite number.",
 "원격 알림 전송 실패 (매크로는 계속 실행됨)": "Remote notification send failed (the macro keeps running)",
 "🚨 트리거 발동:": "🚨 Trigger fired:",
 "트리거 발동:": "Trigger fired:",
 "시퀀스 작업의 반복 방식이 잘못됐습니다": "The repeat type of the sequence task is wrong",
 "시퀀스 작업의 반복 값이 잘못됐습니다": "The repeat value of the sequence task is wrong",
 "시퀀스 작업의 사이클 번호가 잘못됐습니다": "The cycle number of the sequence task is wrong",
 "시퀀스 작업의 액션을 찾을 수 없습니다": "The sequence task's action can't be found",
 "시퀀스 작업의 대상 종류가 잘못됐습니다": "The target type of the sequence task is wrong",
 "전체 실행 트리거의 조건 번호가 잘못됐습니다": "The condition number of the run plan trigger is wrong",
 "전체 실행 트리거의 시간 제한이 잘못됐습니다": "The time limit of the run plan trigger is wrong",
 "🖐 사용자가 마우스·키보드를 사용해서 일시정지했습니다. Pause 키나 ▶ 재개 버튼으로 일시정지한 위치부터 계속합니다.": "🖐 Paused because a person used the mouse or keyboard. Continue from there with the Pause key or the ▶ Resume button.",
 "사용자가 마우스·키보드를 사용해서 일시정지했습니다. Pause 키나 ▶ 재개 버튼으로 일시정지한 위치부터 계속합니다.": "Paused because a person used the mouse or keyboard. Continue from there with the Pause key or the ▶ Resume button.",
 "마우스 잡음": "Mouse takeover",
 "🖐 마우스를 움직이셔서 자동화를 정지했습니다. (설정 → 실행에서 이 동작을 끌 수 있습니다)": "🖐 Automation stopped because you moved the mouse. (You can turn this off in Settings → Run)",
 "마우스를 움직이셔서 자동화를 정지했습니다. (설정 → 실행에서 이 동작을 끌 수 있습니다)": "Automation stopped because you moved the mouse. (You can turn this off in Settings → Run)",
 "정지했습니다 (설정한 전체 실행 시간에 도달).": "Stopped (reached the set total run time).",
 "알 수 없는 수열 방식:": "Unknown sequence type:",
 "대기 시간 수식을 계산하지 못해 기본값을 사용합니다:": "Couldn't calculate the wait time formula, so the default is used:",
 "⚠️ 실행에 필요한 입력이 맞지 않아 시작하지 않았습니다:": "⚠️ The inputs needed to run don't match, so it didn't start:",
 "실행에 필요한 입력이 맞지 않아 시작하지 않았습니다:": "The inputs needed to run don't match, so it didn't start:",
 "사용하려는 위치에 ${입력이름}을 바로 입력하세요": "Write ${inputName} directly where you want to use it",
 "사용하려는 위치에 ${비밀:이름}을 바로 입력하세요": "Write ${비밀:name} directly where you want to use it",
 "▶️ 실행:": "▶️ Run:",
 "▶ 실행:": "▶ Run:",
 "프로그램은 켰지만 창을 찾지 못했습니다": "The program started but its window wasn't found",
 "RUNNIVE 안 브라우저를 사용할 수 없는 실행입니다(화면이 없는 실행일 수 있습니다).": "This run can't use the browser inside RUNNIVE (it may be a run without a screen).",
 "웹에서 파일을 받지 못했습니다": "Couldn't download the file from the web",
 "⚠️ 웹에서 파일을 받지 못했습니다": "⚠️ Couldn't download the file from the web",
 "📥 받은 파일:": "📥 Downloaded file:",
 "받은 파일:": "Downloaded file:",
 "다룰 수 있는 탭이 없습니다(브라우저에 페이지를 하나 열어 주세요).": "There's no tab to work with (open a page in the browser).",
 "페이지에서 오류가 발생했습니다.": "An error occurred on the page.",
 "알 수 없는 브라우저 방식:": "Unknown browser mode:",
 "디버깅 브라우저(이전 방식) 액션에는 🔐 비밀번호·비밀 입력을 사용하지 않습니다 - 디버깅 포트에는 이 PC의 다른 프로그램도 연결할 수 있습니다. 이 액션을 🧭 RUNNIVE가 여는 Edge 창이나 🌐 앱 안 브라우저로 변경해 주세요.": "🔐 Passwords and secret inputs aren't put into debugging browser (old style) actions - other programs on this PC can attach to that port too. Change this action to the 🧭 Edge window RUNNIVE opens or the 🌐 in-app browser.",
 "디버깅 브라우저(이전 방식) 액션에는 비밀번호·비밀 입력을 사용하지 않습니다 - 디버깅 포트에는 이 PC의 다른 프로그램도 연결할 수 있습니다. 이 액션을 RUNNIVE가 여는 Edge 창이나 앱 안 브라우저로 변경해 주세요.": "Passwords and secret inputs aren't put into debugging browser (old style) actions - other programs on this PC can attach to that port too. Change this action to the Edge window RUNNIVE opens or the in-app browser.",
 "실행할 스크립트가 비어 있습니다.": "The script to run is empty.",
 "다룰 대상의 선택자(CSS)가 비어 있습니다.": "The selector (CSS) for the target is empty.",
 "이 PC에서 Microsoft Edge를 찾지 못했습니다 - Edge를 설치하거나 업데이트하세요.": "Microsoft Edge wasn't found on this PC - install or update Edge.",
 "브라우저 창이 닫혀 계속할 수 없습니다 - 다음 웹 액션은 새 창에서 시작합니다.": "The browser window closed, so it can't continue - the next web action starts in a new window.",
 "인터넷에 연결되어 있지 않습니다.": "Not connected to the internet.",
 "주소를 찾지 못했습니다 - 주소 철자와 인터넷 연결을 확인하세요.": "The address wasn't found - check the spelling and the internet connection.",
 "사이트에 연결하지 못했습니다(연결 거부) - 주소나 사이트 상태를 확인하세요.": "Couldn't connect to the site (connection refused) - check the address or the site's status.",
 "사이트가 응답하지 않습니다(연결 시간 초과).": "The site isn't responding (connection timed out).",
 "사이트의 보안 인증서가 올바르지 않아 열지 않았습니다.": "The site's security certificate isn't valid, so it wasn't opened.",
 "회사 정책으로 Edge 자동 조종(원격 디버깅)이 꺼져 있어 🧭 RUNNIVE가 여는 Edge를 사용할 수 없습니다 - 🌐 RUNNIVE 안 브라우저나 화면(클릭·텍스트) 방식으로 변경하거나, IT 담당자에게 문의하세요.": "A company policy turned off Edge automation (remote debugging), so the 🧭 Edge RUNNIVE opens can't be used - switch to the 🌐 browser inside RUNNIVE or the screen (click/text) method, or contact your IT team.",
 "회사 정책으로 Edge 자동 조종(원격 디버깅)이 꺼져 있어 RUNNIVE가 여는 Edge를 사용할 수 없습니다 - RUNNIVE 안 브라우저나 화면(클릭·텍스트) 방식으로 변경하거나, IT 담당자에게 문의하세요.": "A company policy turned off Edge automation (remote debugging), so the Edge RUNNIVE opens can't be used - switch to the browser inside RUNNIVE or the screen (click/text) method, or contact your IT team.",
 "다룰 창의 제목이나 프로그램 이름이 필요합니다.": "The title or program name of the window to work with is needed.",
 "지정한 창을 찾지 못했습니다": "No such window was found",
 "이 액션을 건너뜀": "This action is skipped",
 "보통": "normal",
 "창이 이미 닫혔습니다": "The window is already closed",
 "위치·크기 변경함": "moved and resized",
 "실행 중이 아님": "not running",
 "📸 화면을 저장했습니다:": "📸 Saved the screen:",
 "화면을 저장했습니다:": "Saved the screen:",
 "이 사이클에 연결된 창이 없습니다(사이클 설정에서 창을 연결하세요).": "No window is linked to this cycle (link a window in the cycle settings).",
 "저장할 영역이 지정되지 않았습니다.": "No area to save is set.",
 "지정한 영역이 현재 화면 밖입니다.": "The chosen area is off the screen now.",
 "저장할 영역이 화면 안에 없습니다.": "The area to save isn't on the screen.",
 "표에 한 줄 추가": "Add a row to a table",
 "UTF-8(BOM 없음)": "UTF-8 (no BOM)",
 "CP949(구형 한글 형식)": "CP949 (old Korean)",
 "Shift_JIS(일본어)": "Shift_JIS (Japanese)",
 "삭제가 중간에 취소되었습니다.": "Deletion was canceled partway.",
 "결과 파일이 없습니다:": "The result file doesn't exist:",
 "다른 프로그램(엑셀 등)이 이 파일을 열고 있거나 사용할 권한이 없습니다": "Another program (Excel, etc.) has this file open, or there's no permission to write",
 "목적지:": "Destination:",
 "폴더는 크기를 잴 수 없습니다 - 파일을 지정하세요:": "A folder's size can't be measured - specify a file:",
 "파일이 없습니다:": "File not found:",
 "원본이 없습니다:": "The source doesn't exist:",
 "원본과 목적지 폴더가 서로 포함되는 복사·이동은 할 수 없습니다.": "Copying or moving between folders that contain each other isn't possible.",
 "시스템 폴더나 드라이브 전체는 삭제할 수 없습니다:": "System folders or whole drives can't be deleted:",
 "폴더는 읽을 수 없습니다 - 파일을 지정하거나 '목록' 작업을 사용하세요:": "A folder can't be read - specify a file or use the 'List' task:",
 "폴더가 없습니다:": "Folder not found:",
 "추가할 열이 없습니다 - '칸'에 한 줄에 한 열씩 입력하세요.": "There are no fields to add - write one field per line in 'Fields'.",
 "줄바꿈이 든 값은 cmd 명령에 추가할 수 없습니다 - 이 액션의 셸을 PowerShell로 변경하세요": "A value with a line break can't go into a cmd command - change this action's shell to PowerShell",
 "이 명령은 다른 셸을 실행합니다(cmd /c 등). 특수 문자가 포함된 값은 입력할 수 없습니다 - 다른 셸을 실행하지 않도록 수정하세요.": "This command calls a shell again inside (cmd /c, etc.). Values with special characters can't be inserted - change it so it doesn't call a shell again.",
 "명령에 입력할 값을 사용할 수 없습니다.": "The value for the command can't be used.",
 "명령이 실패했습니다": "The command failed",
 "(제한 시간 초과).": "(time limit exceeded).",
 "출력이 없습니다.": "No output.",
 "클립보드 붙여넣기는 Windows에서만 사용할 수 있습니다.": "Clipboard paste only works on Windows.",
 "다른 프로그램이 클립보드를 사용 중입니다.": "Another program is using the clipboard.",
 "🖥 원격·가상 PC 창에 붙여넣습니다. 그 PC가 클립보드 전달을 차단해 두었으면 원격 PC의 이전 클립보드 내용이 입력될 수 있습니다. 처음 실행할 때 입력된 텍스트를 확인하세요.": "🖥 Pasting into a remote or virtual PC window. If that PC blocks clipboard sharing, the old content on the remote side goes in - check the pasted text with your own eyes the first time.",
 "원격·가상 PC 창에 붙여넣습니다. 그 PC가 클립보드 전달을 차단해 두었으면 원격 PC의 이전 클립보드 내용이 입력될 수 있습니다. 처음 실행할 때 입력된 텍스트를 확인하세요.": "Pasting into a remote or virtual PC window. If that PC blocks clipboard sharing, the old content on the remote side goes in - check the pasted text with your own eyes the first time.",
 "실행 전 클립보드 복원 실패": "Couldn't restore the clipboard from before the run",
 "클립보드 읽기는 Windows에서만 사용할 수 있습니다.": "Reading the clipboard only works on Windows.",
 "건너뜀": "Skipped",
 "앱 화면 요소는 창에 연결된 사이클 안에서만 찾을 수 있습니다. 사이클의 창 바인딩을 켜세요.": "App elements can only be found in a cycle bound to a window. Turn on the cycle's window binding.",
 "찾을 요소의 종류와 이름이 비어 있습니다.": "The type and name of the element to find are empty.",
 "이 PC에서 Windows 접근성 기능(UI Automation)을 불러오지 못했습니다.": "Couldn't load the Windows accessibility feature (UI Automation) on this PC.",
 "값 입력을 지원하지 않는 칸입니다": "This field doesn't support setting a value",
 "읽기 전용 칸입니다": "This field is read-only",
 "추가한 뒤 다시 읽어 보니 값이 다릅니다": "The value read back after setting it is different",
 "응답 없음(10초)": "No response (10s)",
 "'창 안에서' 창": "'In window' window",
 "🪟 창을 닫았습니다:": "🪟 Closed the window:",
 "창을 닫았습니다:": "Closed the window:",
 "값을 저장할 변수 이름이 비어 있습니다": "The variable name to hold the value is empty",
 "보안 키는 변수에 저장할 수 없습니다": "Secrets can't be stored in variables",
 "클립보드에 방금 붙여넣은 보안 키가 있어 변수에 저장하지 않았습니다.": "The clipboard has a secret that was just pasted, so it wasn't stored in the variable.",
 "복사한 내용이 클립보드에 오지 않았습니다 - 복사가 늦었거나 원격·가상 PC의 클립보드가 차단됐을 수 있습니다(같은 복사를 두 번 저장하는 것도 이 경우에 해당합니다)": "The copied content didn't reach the clipboard - the copy may have been slow, or a remote or virtual PC's clipboard may be blocked (storing the same copy twice also lands here)",
 "클립보드에 텍스트가 없습니다(이미지·파일 등)": "The clipboard has no text (an image, file, etc.)",
 "보안 키(${비밀:…})는 변수에 저장할 수 없습니다.": "Secrets (${비밀:…}) can't be stored in variables.",
 "화면 텍스트 읽기": "Read screen text",
 "결과를 저장할 변수 이름이 비어 있습니다": "The variable name to hold the result is empty",
 "보안 키(${비밀:…})는 텍스트 가공으로 변수에 저장할 수 없습니다.": "Secrets (${비밀:…}) can't be stored in variables through text editing.",
 "셀 텍스트가 비어 있습니다.": "The cell text is empty.",
 "변경할 텍스트가 비어 있습니다.": "The text to replace is empty.",
 "추출할 정규식이 비어 있습니다.": "The regex to extract is empty.",
 "'몇 글자'는 0 이상이어야 합니다:": "'How many characters' must be 0 or more:",
 "붙여넣을 파일 경로가 비어 있습니다.": "The file path to paste is empty.",
 "붙여넣을 파일은 4MB 이하여야 합니다.": "The file to paste must be 4MB or less.",
 "파일 내용을": "file content",
 "텍스트를": "text",
 "AI 판단 후보": "AI decision options",
 "펼친 후보에 같은 값이 두 번 있습니다": "The expanded options have the same value twice",
 "찾지 못했습니다": "Not found",
 "다음 실행기에게 질문합니다": "Asking the next source",
 "질문할 곳이 없습니다": "There's no one to ask",
 "— 창 없이 질문하는 AI는 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요": "- turn on AI asked without a window in ⚙️ Settings → AI connections → Ask without a window and check that it's installed and signed in",
 "— 창 없이 질문하는 AI는 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요": "- turn on AI asked without a window in Settings → AI connections → Ask without a window and check that it's installed and signed in",
 "연결된 AI는 대화 중일 때만 답합니다 - 항상 AI에게 요청하려면 ⚙️ 설정 → AI 연결 → 창 없이 질문을 사용하세요.": "A connected AI only answers while in a conversation - to always leave it to an AI, use ⚙️ Settings → AI connections → Ask without a window.",
 "연결된 AI는 대화 중일 때만 답합니다 - 항상 AI에게 요청하려면 설정 → AI 연결 → 창 없이 질문을 사용하세요.": "A connected AI only answers while in a conversation - to always leave it to an AI, use Settings → AI connections → Ask without a window.",
 "판단 설정 오류:": "Decision setting error:",
 "실패 처리:": "Failure handling:",
 "⚠️ 키보드 보안 프로그램이 실행되는 PC에서 브라우저에 텍스트를 입력했습니다. 비밀번호·인증서 입력란이라면 RUNNIVE 입력이 틀린 값으로 들어가 다시 시도할 때마다 오류가 쌓여 계정이 잠길 수 있습니다 - 직접 입력한 뒤 선택하세요.": "⚠️ Text was typed into the browser on a PC running a keyboard security program. If it's a password or certificate field, RUNNIVE's input may go in as the wrong value, and each retry adds an error that can lock the account - type it yourself, then choose.",
 "키보드 보안 프로그램이 실행되는 PC에서 브라우저에 텍스트를 입력했습니다. 비밀번호·인증서 입력란이라면 RUNNIVE 입력이 틀린 값으로 들어가 다시 시도할 때마다 오류가 쌓여 계정이 잠길 수 있습니다 - 직접 입력한 뒤 선택하세요.": "Text was typed into the browser on a PC running a keyboard security program. If it's a password or certificate field, RUNNIVE's input may go in as the wrong value, and each retry adds an error that can lock the account - type it yourself, then choose.",
 "⚠️ 실패 처리를 질문할 곳이 없어 매크로를 정지합니다.": "⚠️ There's no one to ask about the failure, so the macro stops.",
 "실패 처리를 질문할 곳이 없어 매크로를 정지합니다.": "There's no one to ask about the failure, so the macro stops.",
 "🧮 AI 질문 상한에서 사용자가 정지를 선택해 매크로를 정지합니다.": "🧮 At the AI question limit, a person chose Stop, so the macro stops.",
 "AI 질문 상한에서 사용자가 정지를 선택해 매크로를 정지합니다.": "At the AI question limit, a person chose Stop, so the macro stops.",
 "🧮 RUNNIVE에서 정한 AI 질문 상한에 도달해 AI에게 질문하지 않았습니다": "🧮 The AI wasn't asked because the AI question limit set in RUNNIVE was reached",
 "RUNNIVE에서 정한 AI 질문 상한에 도달해 AI에게 질문하지 않았습니다": "The AI wasn't asked because the AI question limit set in RUNNIVE was reached",
 "AI 판단 기록을 저장하지 못했습니다": "Couldn't save the AI decision record",
 "안 사라짐": "didn't disappear",
 "안 나타남": "didn't appear",
 "사라지지": "didn't disappear",
 "나타나지": "didn't appear",
 "사라짐": "disappeared",
 "나타남": "appeared",
 "누름 시간": "press time",
 "지점 간격": "point interval",
 "저장된 대상을 현재 화면에서 찾지 못했습니다.": "The saved target wasn't found on the current screen.",
 "🖱 더블클릭": "🖱 Double-click",
 "(리허설: 실행할 때 값을 입력합니다)": "(rehearsal: the value goes in during a real run)",
 "이름 없는 스크립트": "Unnamed script",
 "실행 중인지 확인": "Check if running",
 "(리허설에서는 종료하지 않습니다)": "(not ended in rehearsal)",
 "(리허설에서는 대기하지 않습니다)": "(doesn't wait in rehearsal)",
 "(리허설에서는 저장하지 않습니다)": "(not saved in rehearsal)",
 "[PC 화면]": "[PC screen]",
 "(리허설에서는 전송하지 않습니다)": "(not sent in rehearsal)",
 "(영구 삭제)": "(permanent delete)",
 "(휴지통)": "(Recycle Bin)",
 "(AI가 시작한 리허설에서는 읽지 않습니다)": "(not read in a rehearsal started by an AI)",
 "값 입력": "Set value",
 "[배경 입력]": "[background input]",
 "하나라도": "any",
 "🤖 AI 판단:": "🤖 AI decision:",
 "AI 판단:": "AI decision:",
 "기다릴 창의 제목이나 프로그램 이름이 비어 있습니다": "The title or program name of the window to wait for is empty",
 "현재 지정한 창이 있습니다 — 실제 실행에서는 바로 다음 액션을 실행합니다": "That window is there now - a real run moves on right away",
 "(리허설에서는 값을 실제로 저장하지 않습니다)": "(the value isn't actually stored in rehearsal)",
 "(리허설에서는 값을 실제로 변경하지 않습니다)": "(the value isn't actually changed in rehearsal)",
 "바깥을 변경하지 않는 값이라 리허설에서도 저장합니다": "This value doesn't touch anything outside, so it's stored in rehearsal too",
 "읽기만 하는 파일 작업이라 리허설에서도 읽습니다": "This file task only reads, so it reads in rehearsal too",
 "회차마다 달라지는 시간": "time that changes each pass",
 "RUNNIVE가 여는 Edge 창": "Edge window RUNNIVE opens",
 "디버깅 브라우저": "Debugging browser",
 "✅ 실제 확인됨": "✅ Actually checked",
 "실제 확인됨": "Actually checked",
 "🟦 시뮬레이션됨": "🟦 Simulated",
 "시뮬레이션됨": "Simulated",
 "⏭ 건너뜀": "⏭ Skipped",
 "⚠ 확인하지 못함": "⚠ Couldn't check",
 "확인하지 못함": "Couldn't check",
 "AI 리허설에서는 사용자가 보는 RUNNIVE 브라우저를 조작하지 않습니다": "AI rehearsals don't control the RUNNIVE browser the user sees",
 "스크립트 실행은 RUNNIVE 브라우저 리허설에서 지원하지 않습니다": "Running scripts isn't supported in RUNNIVE browser rehearsal",
 "이 실행에서는 RUNNIVE 브라우저를 사용할 수 없습니다": "The RUNNIVE browser can't be used in this run",
 "설정에서 다른 브라우저 방식의 액션은 리허설하지 않도록 꺼 두었습니다": "Rehearsing actions with other browser modes is turned off in settings",
 "실제 실행과 같은 RUNNIVE 브라우저에서 확인": "Checked in the same RUNNIVE browser as a real run",
 "실제 실행 때 열려 있을 페이지와 같은지 확인하세요": "Check that it's the same page that will be open in the real run",
 "실제 실행이면 여기서 실패합니다": "A real run would fail here",
 "리허설은 받기 버튼을 실제로 누르지 않아 받을 파일이 없습니다 - 실제 실행에서 대기합니다": "Rehearsal doesn't actually press the download button, so there's no file to receive - the real run waits for it",
 "대상을 찾았고 실제로 입력하지 않았습니다": "Found the target and didn't actually type",
 "대상을 찾았고 실제로 누르지 않았습니다": "Found the target and didn't actually click",
 "대상을 페이지에서 찾지 못했습니다": "The target wasn't found on the page",
 "제한 시간": "time limit",
 "제한 시간 안에 대상을 페이지에서 찾지 못했습니다": "The target wasn't found on the page within the time limit",
 "알 수 없는 오류가 났습니다": "An unknown error occurred",
 "(리허설에서는 실행하지 않습니다)": "(not run in rehearsal)",
 "예 = 지정한 시각이 됐다고 가정하고 다음으로 진행합니다 · 아니오 = 아직 지정한 시각이 아니라고 가정합니다.": "Yes = act as if that time has come and go on · No = act as if it's not that time yet.",
 "한 회차를 모두 확인했으면 ■ 정지를 누르세요.": "Once you've seen one full pass, end it with ■ Stop.",
 "(리허설 값)": "(rehearsal value)",
 "실제 실행에서는 조건이 맞을 때까지 계속 대기합니다. 리허설을 종료합니다.": "In a real run it keeps waiting until the condition matches. The rehearsal ends here.",
 "최대 대기가 0이라 조건이 맞을 때까지 계속 대기하는 항목입니다 — 예 = 조건이 맞았다고 가정합니다 · 아니오 = 끝까지 맞지 않았다고 가정하고 리허설을 종료합니다.": "The maximum wait is 0, so this item keeps waiting until the condition matches - Yes = treat it as a match · No = treat it as never matching and end the rehearsal.",
 "감지 기준이 '사라질 때'이고 지금은 조건이 맞습니다. 대기하는 동안 맞지 않게 됐다고 가정할까요?": "This triggers when the condition stops matching, and it matches now. Treat it as having stopped matching while waiting?",
 "예 = 지정한 시각이 됐다고 가정하고 다음으로 진행합니다 · 아니오 = 리허설을 종료합니다(실제 실행에서는 지정한 시각까지 계속 대기합니다).": "Yes = treat it as the set time and go on · No = end the rehearsal (a real run keeps waiting until the set time).",
 "지금 한 번 확인합니다 — 예 = 맞는다고 가정합니다 · 아니오 = 아니라고 가정합니다.": "Checking once now - Yes = treat it as a match · No = treat it as no match.",
 "🎯 조건 감지됨(가정):": "🎯 Condition detected (assumed):",
 "조건 감지됨(가정):": "Condition detected (assumed):",
 "🎯 조건 미감지(가정):": "🎯 Condition not detected (assumed):",
 "조건 미감지(가정):": "Condition not detected (assumed):",
 "실행 순서 변경 값이 잘못됐습니다": "The run order change value is wrong",
 "실행 순서 변경 값에 유효한 사이클이 없습니다": "The run order change value has no valid cycle",
 "실행 순서 변경의 반복 방식이 잘못됐습니다": "The repeat type of the run order change is wrong",
 "실행 순서 변경의 반복 값이 잘못됐습니다": "The repeat value of the run order change is wrong",
 "'이 사이클 중단': 지금 실행 중인 사이클이 없어 이 효과를 건너뜁니다": "'Stop current cycle': no cycle is running now, so this effect is skipped",
 "전체 실행의 대기 트리거나 사이클 사이에서 걸렸습니다": "It triggered in a run plan wait trigger or between cycles",
 "'이 사이클 중단': 지금 실행 중인 사이클이 없어 이 효과를 건너뜁니다": "'Exit this cycle': no cycle is running now, so this effect is skipped",
 "전체 실행의 트리거에서 걸렸습니다": "It triggered in a run plan trigger",
 "사이클 트리거의 조건 번호가 잘못됐습니다": "The condition number of the cycle trigger is wrong",
 "사이클 트리거의 시간 제한이 잘못됐습니다": "The time limit of the cycle trigger is wrong",
 "맞음": "Match",
 "아님": "No match",
 "영문": "English",
 "창이 방금 닫혔거나 위치를 확인할 수 없는 창일 수 있습니다. 대상 프로그램을 다시 연 뒤 실행하세요.": "The window may have just closed, or it may not report its position. Reopen the target program and run again.",
 "이 사이클은 지정한 창 안에서만 클릭하고 입력합니다 - 지정한 창이 열려 있어야 시작합니다. 대상 프로그램을 열거나, 사이클 🔧 속성의 '창 안에서' 창 제목을 수정하세요(제목에 포함된 단어만 입력해도 됩니다).": "This cycle clicks and types only inside the chosen window - that window must be open for it to start. Open the target program, or fix the 'in window' title in the cycle's 🔧 properties (a word that's in the title is enough).",
 "이 사이클은 지정한 창 안에서만 클릭하고 입력합니다 - 지정한 창이 열려 있어야 시작합니다. 대상 프로그램을 열거나, 사이클 속성의 '창 안에서' 창 제목을 수정하세요(제목에 포함된 단어만 입력해도 됩니다).": "This cycle clicks and types only inside the chosen window - that window must be open for it to start. Open the target program, or fix the 'in window' title in the cycle's properties (a word that's in the title is enough).",
 "최소화 상태에서는 창 안의 좌표를 계산할 수 없습니다.": "Positions inside the window can't be calculated while it's minimized.",
 "계속 진행(창 안의 좌표가 어긋날 수 있음)": "Continue (positions inside the window may be off)",
 "녹화 액션": "Recording action",
 "🔁 반복할 목록 변수가 지정되지 않았습니다 — 이 사이클을 건너뜁니다.": "🔁 No list variable to repeat over is set - skipping this cycle.",
 "반복할 목록 변수가 지정되지 않았습니다 — 이 사이클을 건너뜁니다.": "No list variable to repeat over is set - skipping this cycle.",
 "매크로가 실행 중입니다. 정지 후 테스트하세요.": "A macro is running. Stop it, then test.",
 "녹화 중에는 테스트할 수 없습니다.": "Can't test during recording.",
 "좌표·키 입력 캡처 중에는 테스트할 수 없습니다.": "Can't test while capturing a position or key.",
 "관리형 브라우저 테스트 종료 실패": "Couldn't end the managed browser test",
 "지금은 비어 있습니다": "empty now",
 "(리허설: 목록이 아직 비어 있어 한 회차만 표시합니다)": "(rehearsal: the list is still empty, so only one pass is shown)",
 "⚠️ 지정한 액션이 이 사이클의 실행 순서에 없어 처음부터 시작합니다.": "⚠️ The chosen action isn't in this cycle's run order, so it starts from the beginning.",
 "지정한 액션이 이 사이클의 실행 순서에 없어 처음부터 시작합니다.": "The chosen action isn't in this cycle's run order, so it starts from the beginning.",
 "단계 후 상태 전송 실패": "Couldn't send the status after the step",
 "항목의 형식이 잘못됐습니다": "The item's shape is wrong",
 "반복 횟수가 잘못됐습니다": "The repeat count is wrong",
 "반복 시간이 잘못됐습니다": "The repeat time is wrong",
 "전체 반복 방식이 잘못됐습니다": "The repeat-all type is wrong",
 "전체 반복 횟수가 잘못됐습니다": "The repeat-all count is wrong",
 "전체 반복 시간이 잘못됐습니다": "The repeat-all time is wrong",
 "정지했습니다 (설정한 전체 반복 횟수를 채움).": "Stopped (reached the set repeat-all count).",
 "정지했습니다 (설정한 전체 반복 시간에 도달).": "Stopped (reached the set repeat-all time).",
 "변경된 순서": "Changed order",
 "전체 실행 항목의 데이터 형식이 잘못됐습니다": "The run plan item's data shape is wrong",
 "전체 실행 항목의 종류가 잘못됐습니다": "The run plan item's type is wrong",
 "전체 실행 항목의 사이클 번호가 잘못됐습니다": "The run plan item's cycle number is wrong",
 "전체 실행 항목의 반복 방식이 잘못됐습니다": "The run plan item's repeat type is wrong",
 "전체 실행 항목의 반복 횟수가 잘못됐습니다": "The run plan item's repeat count is wrong",
 "전체 실행 항목의 반복 시간이 잘못됐습니다": "The run plan item's repeat time is wrong",
 "알 수 없는 대기 방식:": "Unknown wait type:",
 "전체 실행 항목의 대기 설정이 잘못됐습니다": "The run plan item's wait setting is wrong",
 "전체 실행:": "Run plan:",
 "정지했습니다 (마우스를 화면 모서리로 이동해 긴급 정지됨).": "Stopped (emergency stop by moving the mouse to a screen corner).",
 "마우스가 화면 모서리에 닿아 긴급 정지했습니다.": "Emergency stop because the mouse touched a screen corner.",
 "액션을 실행하는 중 오류가 나서 매크로가 정지했습니다.": "The macro stopped because of an error while running an action.",
 "이전 형식 매크로의 사이클 항목은 객체여야 합니다.": "Cycle items in an old-style macro must be objects.",
 "이전 형식 사이클의 actions 항목은 목록이어야 합니다.": "The actions item of an old-style cycle must be a list.",
 "이전 형식 사이클의 actions 항목은 객체 목록이어야 합니다.": "The actions item of an old-style cycle must be a list of objects.",
 "매크로 파일의 최상위 값은 객체 또는 이전 형식 목록이어야 합니다.": "The top-level value of a macro file must be an object or an old-style list.",
 "매크로 파일에 cycles 항목이 없습니다.": "The macro file has no cycles item.",
 "매크로 파일에는 사이클이 하나 이상 있어야 합니다.": "A macro file needs at least one cycle.",
 "매크로 파일의 액션 항목은 객체여야 합니다.": "Action items in the macro file must be objects.",
 "매크로 파일의 사이클 항목은 객체여야 합니다.": "Cycle items in the macro file must be objects.",
 "사이클의 actions 항목은 객체 목록이어야 합니다.": "The actions item of a cycle must be a list of objects.",
 "매크로 파일의 형식 번호를 읽을 수 없어 이전 형식으로 처리합니다": "Can't read the macro file's format number, so it's treated as the old format",
 "기본값(시스템 인식)": "Default (system awareness)",
 "처리하지 못한 시작 오류": "Unhandled startup error",
 "필요한 구성 요소 없음": "Required component missing",
 "RUNNIVE - 필요한 구성 요소 없음": "RUNNIVE - required component missing",
 "엔진은 실행됐지만 텍스트를 읽지 못함": "The engine started but couldn't read any text",
 "빠진 파일:": "Missing files:",
 "프로그램 파일 모두 있음": "All program files present",
 "해당 없음 (소스로 실행 중)": "Not applicable (running from source)",
 "표시 없음 (정상)": "No mark (normal)",
 "인터넷 다운로드 표시": "Internet download mark",
 "화면 텍스트 읽기 (OCR)": "Read screen text (OCR)",
 "화면 캡처 (전체 모니터)": "Screen capture (all monitors)",
 "이미지 인식 (OpenCV)": "Image recognition (OpenCV)",
 "바코드 감지기 있음": "Barcode detector present",
 "QR 읽기 정상 ·": "QR reading OK ·",
 "QR·바코드 읽기": "QR and barcode reading",
 "winforms 백엔드 사용 가능": "winforms backend available",
 "데스크톱 창 (pywebview)": "Desktop window (pywebview)",
 "이 PC에 설치돼 있지 않음. 화면이 표시되지 않는다. 받는 곳:": "Not installed on this PC. The screen won't open.\n        Get it here:",
 "WebView2 런타임 (PC에 필요)": "WebView2 Runtime (required on the PC)",
 "프로그램 파일": "Program files",
 "저장 폴더 쓰기": "Writing to the save folder",
 "데이터 폴더와 임시 폴더에 모두 파일을 저장하지 못했습니다.": "Couldn't write files to either the data folder or the temp folder.",
 "RUNNIVE가 이미 실행 중입니다": "RUNNIVE is already running",
 "RUNNIVE가 이미 켜져 있습니다. 작업 표시줄에서 열려 있는 창을 사용하세요. 두 개를 동시에 켜면 두 창이 같은 매크로를 변경해 편집한 내용이 서로 덮어씁니다.": "RUNNIVE is already open. Use the open window in the taskbar.\n\nIf two run at once, both windows touch the same macro and overwrite each other's edits.",
 "[예]를 누르면 파일이 있는 폴더를 엽니다.": "Press [Yes] to open the folder with the file.",
 "Ctrl 키를 누른 채 RUNNIVE를 켜셨습니다.": "You started RUNNIVE while holding the Ctrl key.",
 "RUNNIVE가 지난 두 번 연속으로 시작 직후 종료됐습니다.": "RUNNIVE closed right after starting the last two times in a row.",
 "RUNNIVE 안전 모드": "RUNNIVE safe mode",
 "기술 정보:": "Technical info:",
 "RUNNIVE를 시작할 수 없습니다": "RUNNIVE can't start",
 "내부 서버가 시간 안에 준비되지 않았습니다. 백신이나 방화벽이 RUNNIVE를 차단하고 있지 않은지 확인한 뒤 다시 실행해 주세요. 다시 시작해도 실행되지 않으면 Ctrl 키를 누른 채 실행해 안전 모드로 시작하세요.": "The internal server wasn't ready in time.\n\nCheck that antivirus or a firewall isn't blocking RUNNIVE, then run it again.\nIf it still doesn't work, hold Ctrl while starting it to try safe mode.",
 "같은 액션을 두 번 하지 않게(다시 시도·서머타임·중단 지점 이어 하기), 값을 읽지 못하면 앞 행 값을 입력하지 않습니다.": "So the same action isn't done twice (retry, daylight saving, continuing from a stop point), a value that can't be read no longer takes the previous row's value.",
 "끝까지 실행됐지만 건너뛴 실패가 있으면 '확인할 것'으로 표시됩니다.": "If it ran to the end but some failures were skipped, it now tells you as 'something to check'.",
 "녹화한 클릭은 클릭하기 전에 위치를 확인합니다. 화면 텍스트를 변수에 저장할 때 줄과 표의 형식을 유지합니다.": "Recorded clicks check the spot before clicking. Storing screen text keeps lines and tables.",
 "AI 실행에도 상태 바가 표시되고, 텔레그램에서 '⏹ 실행 정지'를 누를 수 있습니다.": "AI runs now show the status bar too, and you can press '⏹ Stop run' in Telegram.",
 "AI 실행에도 상태 바가 표시되고, 텔레그램에서 ' 실행 정지'를 누를 수 있습니다.": "AI runs now show the status bar too, and you can press ' Stop run' in Telegram.",
 "매크로마다 단축키, CSV에 한 줄 추가, 진행률·남은 시간, 패키지 새 버전으로 변경이 생겼습니다.": "New: per-macro shortcuts, add a row to CSV, progress and time left, and switching a package to a new version.",
 "변수 조건에서 앞자리가 0인 값('007')·15자리 넘는 번호·'1e3' 같은 형식은 이제 텍스트로 비교합니다(예전엔 숫자로 변경해 '007'과 '7'이 같았습니다).": "Variable conditions now compare values with leading zeros ('007'), numbers over 15 digits, and forms like '1e3' as text (before, they were turned into numbers, so '007' equaled '7').",
 "'숫자만 추출'은 텍스트 바로 뒤의 '-'를 빼기가 아니라 이음표로 처리합니다('A-1234' → 1234). △는 음수, 전각 숫자도 읽습니다.": "'Numbers only' treats a '-' right after a letter as a hyphen, not a minus ('A-1234' → 1234). △ means negative, and full-width digits are read too.",
 "키보드 액션의 기호 한 글자(@·!·= 등)는 그대로 입력합니다(예전에는 Shift가 빠져 '@' 대신 '2'가 입력됐습니다).": "A single symbol in a keyboard action (@, !, =, etc.) is typed as that character (before, Shift was missing and '@' came out as '2').",
 "모든 모니터가 검게 캡처되면(화면 보안·원격 창 최소화) 이미지·텍스트 조건을 판정하지 않고 화면이 보일 때까지 대기합니다.": "If every monitor captures black (screen security, minimized remote window), image and text conditions wait without judging until the screen is visible.",
 "대기 중 F10은 아무것도 하지 않습니다. 정지한 뒤 RUNNIVE 창은 RUNNIVE가 자동으로 최소화했을 때만 다시 표시됩니다.": "F10 does nothing while idle. After stopping, the RUNNIVE window comes back only if RUNNIVE minimized it itself.",
 "trigger_mode는 always/appear/disappear 중 하나여야 합니다:": "trigger_mode must be always, appear or disappear:",
 "version 문장은 하나만 있을 수 있습니다.": "There can be only one version statement.",
 "형식: version 2": "Format: version 2",
 "version은 1 이상이어야 합니다.": "version must be 1 or higher.",
 "같은 이름이 여러 개이므로 @번호를 붙여야 합니다:": "Several share the same name, so use @number to point to one:",
 "형식: meta sequence 3 {...} (실행 순서의 몇 번째 항목인지, 1부터)": "Format: meta sequence 3 {...} (which run order item, from 1)",
 "meta의 액션 id가 올바르지 않거나 이미 사용되고 있습니다:": "The action id in meta is invalid or already used:",
 "형식: meta|keep macro|cycle \"이름\" [step N]|action \"이름\"|condition \"이름\"|sequence N {JSON}": "Format: meta|keep macro|cycle \"name\" [step N]|action \"name\"|condition \"name\"|sequence N {JSON}",
 "keep macro는 아직 지원하지 않습니다(이 버전은 매크로 전체에 모르는 항목을 저장할 곳이 없습니다).": "keep macro isn't supported yet (this version has nowhere to store unknown fields for the whole macro).",
 "meta의 action_order는 액션 이름(텍스트)의 목록이어야 합니다.": "action_order in meta must be a list of action names (text).",
 "meta의 window_binding은 JSON 객체여야 합니다.": "window_binding in meta must be a JSON object.",
 "켜진 창 바인딩은 실행에 사용되므로 meta가 아니라 사이클 머리줄의 window=로 입력하세요.": "An active window binding is used when running, so write it as window= in the cycle header, not in meta.",
 "켜진 창 바인딩에서 meta로 둘 수 있는 것은 정렬을 껐을 때의 위치·크기(align_x/y/width/height)뿐입니다.": "For an active window binding, only the position and size with alignment off (align_x/y/width/height) can go in meta.",
 "wait until은 한 줄 문장입니다 — 여기서 조건을 기다린 뒤 **다음 줄로 바로 이어서** 실행합니다(아래 줄들이 조건에 묶이지 않으므로 들여쓰지 마세요).": "wait until is a one-line statement - it waits for the condition here and then **just continues to the next line** (the lines below aren't tied to the condition, so don't indent them).",
 "order는 실행할 액션 번호를 -로 이은 것이어야 합니다(예: order=\"3-1-2\"):": "order must be action numbers joined with - (e.g. order=\"3-1-2\"):",
 "pause에는 수식(expr) 대기를 사용할 수 없습니다.": "pause can't use a formula (expr) wait.",
 "형식: regions [(x1,y1,x2,y2) (x3,y3,x4,y4) ...]": "Format: regions [(x1,y1,x2,y2) (x3,y3,x4,y4) ...]",
 "이미지 파일은 이미지 폴더 안의 것만 사용할 수 있습니다:": "Only image files inside the images folder can be used:",
 "형식: images [\"파일1.png\" \"파일2.png\" ...]": "Format: images [\"file1.png\" \"file2.png\" ...]",
 "형식: texts [\"문자열1\" \"문자열2\" ...]": "Format: texts [\"text1\" \"text2\" ...]",
 "match_mode은 any 또는 all이어야 합니다:": "match_mode must be any or all:",
 "state 줄": "state line",
 "사이클 안 액션 줄": "action line in a cycle",
 "액션 선언": "action declaration",
 "사이클 머리줄": "cycle header",
 "사이클 안 when": "when in a cycle",
 "실행 순서의 when/watch": "when/watch in the run order",
 "sequence 지시의 작업 목록": "task list of a sequence instruction",
 "Base64 글자 수나 끝의 '='가 맞지 않습니다(중간이 잘렸거나 텍스트가 빠진 것 같습니다)": "The Base64 length or trailing '=' is wrong (the middle seems cut off or characters are missing)",
 "풀어 보니 텍스트 인코딩이 깨져 있습니다(텍스트가 변경됐거나 다른 줄과 섞인 것 같습니다)": "When decoded, the text encoding is broken (characters seem changed or mixed with another line)",
 "형식: drag \"이름\" (sx, sy) -> (ex, ey) [duration=0.5s]": "Format: drag \"name\" (sx, sy) -> (ex, ey) [duration=0.5s]",
 "drag는 \"(sx, sy) -> (ex, ey)\" 형식이어야 합니다.": "drag must be in \"(sx, sy) -> (ex, ey)\" format.",
 "drag의 도착 좌표가 없습니다: -> (ex, ey)": "drag has no end position: -> (ex, ey)",
 "형식: scroll up|down \"이름\" at (x, y) [amount=3] [free]": "Format: scroll up|down \"name\" at (x, y) [amount=3] [free]",
 "스크롤 amount는 정수여야 합니다(소수점 없이):": "The scroll amount must be a whole number (no decimal point):",
 "스크롤 amount는 1 이상이어야 합니다(방향은 up/down으로 정합니다):": "The scroll amount must be 1 or more (the direction is set by up/down):",
 "형식: key \"이름\" <키> [ctrl] [shift] [alt]": "Format: key \"name\" <key> [ctrl] [shift] [alt]",
 "눌릴 키가 지정되지 않았습니다.": "No key to press is set.",
 "형식: paste \"이름\" text \"붙일 내용\" 또는 paste \"이름\" file \"파일 경로\"": "Format: paste \"name\" text \"content to paste\" or paste \"name\" file \"file path\"",
 "형식: multi \"이름\" [(x1,y1) (x2,y2) ...] [button=...] [intervals=\"...\"]": "Format: multi \"name\" [(x1,y1) (x2,y2) ...] [button=...] [intervals=\"...\"]",
 "multi에는 좌표가 최소 1개 필요합니다.": "multi needs at least one position.",
 "intervals 값이 숫자가 아닙니다:": "An intervals value isn't a number:",
 "raw_action 줄 끝에는 JSON 객체({...}) 하나만 와야 합니다.": "The raw_action line must end with exactly one JSON object ({...}).",
 "형식: raw_action \"이름\" type=<종류> data=<base64>": "Format: raw_action \"name\" type=<type> data=<base64>",
 "raw_action data는 JSON 객체여야 합니다.": "raw_action data must be a JSON object.",
 "형식: launch \"이름\" \"실행할 경로\" [args=\"인자\"] [wait_window=10s] [wait_title=\"창 제목\"] [on_error=stop]": "Format: launch \"name\" \"path to run\" [args=\"arguments\"] [wait_window=10s] [wait_title=\"window title\"] [on_error=stop]",
 "wait_window는 0보다 크고 600s 이하여야 합니다:": "wait_window must be more than 0 and at most 600s:",
 "wait_title은 wait_window=10s와 함께 사용합니다.": "wait_title is used together with wait_window=10s.",
 "형식: capture \"이름\" into=\"변수\" from=clipboard": "Format: capture \"name\" into=\"variable\" from=clipboard",
 "capture에는 into=\"변수이름\"이 필요합니다.": "capture needs into=\"variable name\".",
 "layout은 joined, lines, table 중 하나여야 합니다:": "layout must be joined, lines or table:",
 "on_multiple은 first 또는 all이어야 합니다:": "on_multiple must be first or all:",
 "형식: browser \"이름\" op=click selector=\"#확인\"": "Format: browser \"name\" op=click selector=\"#ok\"",
 "알 수 없는 browser backend입니다:": "Unknown browser backend:",
 "managed browser에는 target=\"대상 이름\"이 필요합니다.": "The managed browser needs target=\"target name\".",
 "by=role에는 role=button 같은 역할이 필요합니다.": "by=role needs a role like role=button.",
 "role은 by=role에서만 사용할 수 있습니다.": "role can only be used with by=role.",
 "port는 정수여야 합니다:": "port must be a whole number:",
 "port 범위가 올바르지 않습니다:": "The port range isn't valid:",
 "timeout은 0보다 커야 합니다.": "timeout must be more than 0.",
 "op=goto에는 url=\"주소\"가 필요합니다.": "op=goto needs url=\"address\".",
 "op=eval에는 script=\"자바스크립트\"가 필요합니다.": "op=eval needs script=\"JavaScript\".",
 "형식: window \"이름\" op=focus target=match title=\"제목\"": "Format: window \"name\" op=focus target=match title=\"title\"",
 "target=match에는 title= 또는 process=가 필요합니다.": "target=match needs title= or process=.",
 "op=move에는 at=x,y,너비,높이가 필요합니다.": "op=move needs at=x,y,width,height.",
 "at= 값은 정수 넷이어야 합니다:": "The at= value must be four whole numbers:",
 "op=wait는 title= 또는 process=로 창을 찾습니다(target=foreground·bound는 사용할 수 없습니다).": "op=wait finds the window by title= or process= (target=foreground or bound can't be used).",
 "op=wait의 timeout은 0보다 크고 600s 이하여야 합니다:": "The timeout of op=wait must be more than 0 and at most 600s:",
 "window의 timeout=·on_error=는 op=wait에서만 사용합니다.": "timeout= and on_error= of window are only used with op=wait.",
 "형식: process \"이름\" op=running name=\"notepad.exe\" into=\"변수\"": "Format: process \"name\" op=running name=\"notepad.exe\" into=\"variable\"",
 "process에는 name=\"notepad.exe\"가 필요합니다.": "process needs name=\"notepad.exe\".",
 "op=running에는 결과를 저장할 into=\"변수\"가 필요합니다.": "op=running needs into=\"variable\" to hold the result.",
 "형식: screenshot \"이름\" \"저장할 경로\"": "Format: screenshot \"name\" \"path to save\"",
 "area=region에는 regions [(x1,y1,x2,y2)]가 필요합니다.": "area=region needs regions [(x1,y1,x2,y2)].",
 "형식: notify \"이름\" \"전송할 문구\"": "Format: notify \"name\" \"text to send\"",
 "형식: file \"이름\" op=exists path=\"경로\"": "Format: file \"name\" op=exists path=\"path\"",
 "file에는 path=\"경로\"가 필요합니다.": "file needs path=\"path\".",
 "형식: command \"이름\" \"실행할 명령\"": "Format: command \"name\" \"command to run\"",
 "nowait와 into=/code=는 함께 사용할 수 없습니다 — 대기하지 않으면 받을 결과가 없습니다.": "nowait can't be used with into=/code= - if it doesn't wait, there's no result to receive.",
 "형식: text_edit \"이름\" into=\"변수\" op=trim from=\"${재료}\"": "Format: text_edit \"name\" into=\"variable\" op=trim from=\"${input}\"",
 "text_edit에는 into=\"변수이름\"이 필요합니다.": "text_edit needs into=\"variable name\".",
 "op=extract에는 pattern=\"정규식\"이 필요합니다.": "op=extract needs pattern=\"regex\".",
 "index=는 정수이거나 all이어야 합니다:": "index= must be a whole number or all:",
 "형식: close_window \"이름\" target=foreground|bound|match": "Format: close_window \"name\" target=foreground|bound|match",
 "형식: element \"이름\" click|set role=\"종류\" name=\"이름\"": "Format: element \"name\" click|set role=\"type\" name=\"name\"",
 "element에는 요소 종류 role=\"…\"이 필요합니다.": "element needs the element type role=\"…\".",
 "element에는 name=\"…\"이 필요합니다(이름이 없는 요소만 id=\"…\"로).": "element needs name=\"…\" (only elements with no name use id=\"…\").",
 "element … set에는 입력할 값 value=\"…\"이 필요합니다.": "element … set needs the value to set value=\"…\".",
 "element의 not_found는 stop 또는 skip이어야 합니다:": "not_found of element must be stop or skip:",
 "형식: find_click \"이름\" image|text <대상> [옵션...]": "Format: find_click \"name\" image|text <target> [options...]",
 "이미지 파일을 읽으려면 assets_dir가 필요합니다.": "assets_dir is needed to read image files.",
 "이미지 파일을 찾을 수 없습니다:": "Image file not found:",
 "찾은 대상 중 클릭할 대상": "which match to click",
 "어느 버튼으로 클릭할지": "which button to click with",
 "찾지 못했을 때": "when not found",
 "형식: wait <초>s (예: wait 1.5s)": "Format: wait <seconds>s (e.g. wait 1.5s)",
 "형식: wait random min=Xs max=Ys": "Format: wait random min=Xs max=Ys",
 "형식: wait expr=\"수식\" (예: wait expr=\"${지연} * 2\")": "Format: wait expr=\"formula\" (e.g. wait expr=\"${delay} * 2\")",
 "unit은 ms/s/m/h 중 하나여야 합니다:": "unit must be ms/s/m/h:",
 "sequence type은 arithmetic/geometric/custom 중 하나여야 합니다:": "The sequence type must be arithmetic/geometric/custom:",
 "start/step은 숫자여야 합니다.": "start/step must be numbers.",
 "형식: retry cond=\"조건이름\" [expect=disappear] [timeout=3s] [max=3] [onfail=stop]": "Format: retry cond=\"condition name\" [expect=disappear] [timeout=3s] [max=3] [onfail=stop]",
 "expect=는 appear 또는 disappear만 됩니다.": "expect= can only be appear or disappear.",
 "max=는 정수여야 합니다.": "max= must be a whole number.",
 "max=는 0 이상이어야 합니다.": "max= must be 0 or more.",
 "고정한 답(fixed=)은 예/아니오·선택(choice) 판단에만 사용합니다.": "The locked-in answer (fixed=) is only for yes/no and choice decisions.",
 "형식: condition \"이름\" image|text|variable|time|signal|agent ...": "Format: condition \"name\" image|text|variable|time|signal|agent ...",
 "형식: condition \"이름\" signal \"신호이름\" [expect=ok|error|any]": "Format: condition \"name\" signal \"signal name\" [expect=ok|error|any]",
 "expect=는 ok, error, any 중 하나여야 합니다.": "expect= must be ok, error or any.",
 "형식: condition \"이름\" agent \"판단할 질문\" [choices [\"예\" \"아니오\"]] [regions [(x1,y1,x2,y2)]]": "Format: condition \"name\" agent \"question to decide\" [choices [\"yes\" \"no\"]] [regions [(x1,y1,x2,y2)]]",
 "AI 판단 선택지는 정확히 두 개여야 합니다.": "An AI decision needs exactly two choices.",
 "AI 판단은 condition \"이름\" agent \"질문\" [choices [\"첫번째\" \"두번째\"]] [output=number|text|choice] [options [...]] [into=변수] [ask=실행기] 형식이어야 합니다.": "An AI decision must be in the format condition \"name\" agent \"question\" [choices [\"first\" \"second\"]] [output=number|text|choice] [options [...]] [into=variable] [ask=source].",
 "AI 판단에 알 수 없는 설정입니다:": "Unknown setting for an AI decision:",
 "AI 판단의 max_length 값이 정수가 아닙니다:": "The max_length value of the AI decision isn't a whole number:",
 "choices는 예/아니오(boolean) 판단에만 사용합니다 - 후보는 options [...]로 입력하세요.": "choices is only for yes/no (boolean) decisions - write the options as options [...].",
 "threshold 값이 숫자가 아닙니다:": "The threshold value isn't a number:",
 "형식: condition \"이름\" text \"찾을문자열\" [...] 또는 texts [\"a\" \"b\" ...]": "Format: condition \"name\" text \"text to find\" [...] or texts [\"a\" \"b\" ...]",
 "text_match은 word 또는 contains이어야 합니다:": "text_match must be word or contains:",
 "형식: condition \"이름\" variable 변수이름 (==|!=|>=|<=|>|<|contains|empty|not_empty) 값": "Format: condition \"name\" variable variableName (==|!=|>=|<=|>|<|contains|empty|not_empty) value",
 "형식: condition \"이름\" time once|daily at ...": "Format: condition \"name\" time once|daily at ...",
 "형식: condition \"이름\" time once at YYYY-MM-DD HH:MM:SS": "Format: condition \"name\" time once at YYYY-MM-DD HH:MM:SS",
 "형식: condition \"이름\" time daily at HH:MM:SS": "Format: condition \"name\" time daily at HH:MM:SS",
 "확인 주기(poll)": "check interval (poll)",
 "var 수식이 올바르지 않습니다:": "The var formula isn't valid:",
 "형식: var 이름 (=|+=|-=|*=|/=|%=) 값 또는 var 이름 := 수식": "Format: var name (=|+=|-=|*=|/=|%=) value or var name := formula",
 "var 값이 숫자가 아닙니다:": "The var value isn't a number:",
 "작업 목록은 cycle \"이름\" 또는 action \"이름\"을 순서대로 입력합니다(예: tasks [cycle \"로그인\" repeat=2 action \"확인\"]). 읽을 수 없는 부분:": "A task list writes cycle \"name\" or action \"name\" in order (e.g. tasks [cycle \"login\" repeat=2 action \"check\"]). Unreadable part:",
 "작업 목록의 repeat 값이 숫자가 아닙니다:": "The task list's repeat value isn't a number:",
 "tasks는 JSON 배열이어야 합니다.": "tasks must be a JSON array.",
 "alert는 true 또는 false여야 합니다.": "alert must be true or false.",
 "after 또는 on_timeout이 variable_edit이면 var=가 필요합니다.": "If after or on_timeout is variable_edit, var= is needed.",
 "var_expr 수식이 올바르지 않습니다:": "The var_expr formula isn't valid:",
 "var_op는 =, +, -, *, /, % 중 하나여야 합니다:": "var_op must be one of =, +, -, *, /, %:",
 "var_val이 숫자가 아닙니다:": "var_val isn't a number:",
 "after 또는 on_timeout이 change_order이면 order=가 필요합니다(예: order=\"1-2-3\").": "If after or on_timeout is change_order, order= is needed (e.g. order=\"1-2-3\").",
 "order_loop의 count 값이 정수가 아닙니다:": "The count value of order_loop isn't a whole number:",
 "order_loop은 infinite 또는 count:N이어야 합니다:": "order_loop must be infinite or count:N:",
 "after가 sequence이면 tasks=가 필요합니다.": "If after is sequence, tasks= is needed.",
 "after_seq는 resume/stop/restart/break_cycle 중 하나여야 합니다:": "after_seq must be resume/stop/restart/break_cycle:",
 "형식: when \"조건이름\" [timeout=Ns] [on_timeout=...] [after=...]:": "Format: when \"condition name\" [timeout=Ns] [on_timeout=...] [after=...]:",
 "check는 once(한 번만 확인) 또는 wait(대기)여야 합니다:": "check must be once (check once) or wait (wait):",
 "target은 none/cycle/action 중 하나여야 합니다:": "target must be none/cycle/action:",
 "target=cycle이면 target_name=이 필요합니다.": "target=cycle needs target_name=.",
 "target=action이면 target_name=이 필요합니다.": "target=action needs target_name=.",
 "형식: group \"라벨\":": "Format: group \"label\":",
 "repeat 횟수가 정수가 아닙니다:": "The repeat count isn't a whole number:",
 "repeat 횟수는 1 이상이어야 합니다:": "The repeat count must be 1 or more:",
 "relative 표시": "relative mark",
 "background 표시": "background mark",
 "보조키": "modifier keys",
 "동작 종류": "action type",
 "드래그 시간": "drag time",
 "재시도 조건": "retry condition",
 "재시도 횟수": "retry count",
 "재시도 시간": "retry time",
 "재시도 판정": "retry check",
 "재시도 실패 시 동작": "action on retry failure",
 "인자": "arguments",
 "좌표를 창 기준이 아니라 화면 전체 기준으로 읽습니다": "positions are read relative to the whole screen, not the window",
 "커서를 실제로 움직이는 보통 입력이 됩니다": "it becomes normal input that actually moves the cursor",
 "\"off\" 다음에 끌 명령이 있어야 합니다. 예: off 좌클릭 \"버튼\"": "\"off\" must be followed by the command to turn off. E.g. off 좌클릭 \"button\"",
 "\"wait\"는 바로 위 액션 다음에만 올 수 있습니다.": "\"wait\" can only come right after an action.",
 "블록을 여는 줄은 \":\"로 끝나야 합니다(아래에 들여쓴 내용이 옵니다).": "A line that opens a block must end with \":\" (indented content follows).",
 "형식: cycle \"이름\" [repeat N|duration Xs]:": "Format: cycle \"name\" [repeat N|duration Xs]:",
 "each=와 repeat은 함께 사용할 수 없습니다 — 목록마다 반복할지 정해진 횟수만큼 반복할지 하나만 선택하세요.": "each= and repeat can't be used together - choose either repeating for each list item or a set number of times.",
 "as=/index=는 each=\"목록변수\"와 함께 사용해야 합니다.": "as=/index= must be used with each=\"list variable\".",
 "형식: cycle \"이름\" [repeat N|duration Xs] [window=\"제목\"]:": "Format: cycle \"name\" [repeat N|duration Xs] [window=\"title\"]:",
 "형식: cycle \"이름\" repeat duration Xs:": "Format: cycle \"name\" repeat duration Xs:",
 "형식: run cycle \"이름\" [repeat N] [wait Xs] [then_wait Xs]": "Format: run cycle \"name\" [repeat N] [wait Xs] [then_wait Xs]",
 "repeat 뒤에 횟수가 필요합니다.": "A count is needed after repeat.",
 "repeat duration 뒤에 시간이 필요합니다.": "A time is needed after repeat duration.",
 "then_wait 뒤에 시간이 필요합니다.": "A time is needed after then_wait.",
 "wait 뒤에 시간이 필요합니다.": "A time is needed after wait.",
 "형식: sequence [repeat infinite|N|duration Xs]:": "Format: sequence [repeat infinite|N|duration Xs]:",
 "형식: sequence repeat duration Xs:": "Format: sequence repeat duration Xs:",
 "state data는 JSON 객체여야 합니다.": "state data must be a JSON object.",
 "current_cycle은 0 이상의 정수여야 합니다.": "current_cycle must be a whole number of 0 or more.",
 "형식: variable \"이름\" value=숫자 [initial=숫자]": "Format: variable \"name\" value=number [initial=number]",
 "variable의 시작값은 initial=(숫자)와 initial_text=(텍스트) 중 하나만 입력합니다.": "Write only one starting value for variable: initial=(number) or initial_text=(text).",
 "variable에는 value=(숫자) 또는 text=(텍스트)가 필요합니다.": "variable needs value=(number) or text=(text).",
 "variable의 value/initial은 숫자여야 합니다.": "value/initial of variable must be numbers.",
 "형식: input \"이름\" type=text|number|boolean|secret (required | default=값) [note=\"설명\"]": "Format: input \"name\" type=text|number|boolean|secret (required | default=value) [note=\"description\"]",
 "+ v2의 settings, input, meta, keep": "+ v2's settings, input, meta, keep",
 "settings 문장은 하나만 있을 수 있습니다.": "There can be only one settings statement.",
 "state와 settings를 함께 사용할 수 없습니다 — v2에서는 settings만 사용하세요.": "state and settings can't be used together - use only settings in v2.",
 "sequence 블록은 하나만 있을 수 있습니다.": "There can be only one sequence block.",
 "state 문장은 하나만 있을 수 있습니다.": "There can be only one state statement.",
 "\"action\" 다음에 액션 문장이 있어야 합니다.": "An action statement must follow \"action\".",
 "맨 위 action 아래에는 retry 한 줄과 wait 한 줄만(이 순서로) 올 수 있습니다.": "Under a top-level action, only one retry line and one wait line (in that order) can follow.",
 "(알 수 없음)": "(unknown)",
 "전체 실행 순서(sequence)가 비어 있습니다 — 시작해도 아무것도 실행되지 않습니다": "The run plan (sequence) is empty - nothing runs when you start",
 "실행 순서 줄": "run order line",
 "AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다 — 포그라운드 트리거로 변경하세요": "AI decision conditions can't be used for background watches - change it to a foreground trigger",
 "전체 실행 순서": "Run plan",
 "이름 없는 조건": "Unnamed condition",
 "이름 없는 사이클": "Unnamed cycle",
 "전체 실행 순서의 변수 조작": "Variable change in the run plan",
 "백그라운드 감시의 변수 조작": "Variable change in a background watch",
 "알림 문구": "Notification text",
 "주소": "Address",
 "정확도": "Accuracy",
 "커서 안 움직이기": "Don't move the cursor",
 "실패 시 재시도": "Retry on failure",
 "설정이 변경됨": "settings changed",
 "오버레이 숨김": "Hide overlay",
 "매번 조금씩 다르게 움직이기": "Move a little differently each time",
 "마우스 조작 시 정지": "Stop when the mouse is grabbed",
 "조작 시 정지 대신 일시정지": "Pause instead of stopping when grabbed",
 "다른 실행에 비켜 주는 감시": "Watch that steps aside for other runs",
 "시작할 때 실행 설정 확인하지 않음": "Don't ask for run settings at start",
 "변수 현재값": "Variable current values",
 "변수 초기값": "Variable initial values",
 "현재 사이클": "Current cycle",
 "전역 모니터": "Global monitor",
 "레거시 전체 실행": "Legacy run plan",
 "managed browser의 by와 target이 필요합니다.": "The managed browser needs by and target.",
 "by=role에는 role이 필요합니다.": "by=role needs a role.",
 "입력 선언(input)이 있는 매크로는 Script v1로 사용할 수 없습니다": "A workflow with input declarations can't be written in Script v1",
 "사용할 수 있는 형식은 1과 2뿐입니다:": "Only formats 1 and 2 can be used:",
 "유한한 숫자가 아닙니다:": "Not a finite number:",
 "v2 형식을 다시 읽은 액션 수가 맞지 않습니다(쓰기 오류).": "The number of actions read back from the v2 text doesn't match (write error).",
 "v2 형식을 만들었지만 다시 읽지 못했습니다(쓰기 오류):": "Made the v2 text but couldn't read it back (write error):",
 "v2 형식의 meta/keep 줄을 다시 읽지 못했습니다(쓰기 오류):": "Couldn't read back the meta/keep lines of the v2 text (write error):",
 "v2 형식을 다시 읽을 때 경고가 났습니다(쓰기 오류):": "A warning came up while reading back the v2 text (write error):",
 "RUNNIVE를 시작하는 중": "Starting RUNNIVE…",
 "자동화 엔진 준비 중": "Getting the automation engine ready…",
 "화면 준비 중": "Getting the screen ready…",
 "RUNNIVE 시작 화면": "RUNNIVE start screen",
 "앱을 준비하고 있습니다": "Getting the app ready",
 "단추": "Button",
 "분할 단추": "Split button",
 "라디오 단추": "Radio button",
 "확인란": "Check box",
 "콤보 상자": "Combo box",
 "편집": "Edit",
 "하이퍼링크": "Hyperlink",
 "그룹": "Group",
 "문서": "Document",
 "메뉴": "Menu",
 "메뉴 모음": "Menu bar",
 "목록 항목": "List item",
 "탭 항목": "Tab item",
 "트리": "Tree",
 "트리 항목": "Tree item",
 "스크롤 막대": "Scroll bar",
 "슬라이더": "Slider",
 "진행률 표시줄": "Progress bar",
 "도구 모음": "Toolbar",
 "상태 표시줄": "Status bar",
 "데이터 그리드": "Data grid",
 "데이터 항목": "Data item",
 "머리글": "Header",
 "머리글 항목": "Header item",
 "표": "Table",
 "제목 표시줄": "Title bar",
 "도구 설명": "Tooltip",
 "스피너": "Spinner",
 "달력": "Calendar",
 "구분 기호": "Separator",
 "창 영역": "Pane",
 "전환 버튼": "Toggle button",
 "그래픽": "Graphic",
 "탐색": "Navigation",
 "텍스트 필드": "Text field",
 "검색 상자": "Search box",
 "대화 상자": "Dialog",
 "옵션": "Option",
 "기본": "Main",
 "배너": "Banner",
 "양식": "Form",
 "섹션": "Section",
 "clamp의 최솟값은 최댓값보다 클 수 없습니다.": "The minimum of clamp can't be greater than the maximum.",
 "round의 자릿수는 정수여야 합니다.": "The number of digits for round must be a whole number.",
 "${...} 안의 변수명이 비어 있습니다.": "The variable name inside ${...} is empty.",
 "등록되지 않은 변수입니다:": "This variable isn't registered:",
 "숫자 이외의 상수는 사용할 수 없습니다.": "Only number constants can be used.",
 "알 수 없는 이름입니다:": "Unknown name:",
 "지원하지 않는 비교 연산자입니다.": "Unsupported comparison operator.",
 "허용되지 않은 함수 호출입니다.": "This function call isn't allowed.",
 "함수의 이름 붙은 인자는 지원하지 않습니다.": "Named arguments to functions aren't supported.",
 "지원하지 않는 수식 요소입니다:": "Unsupported formula element:",
 "수식 문법이 올바르지 않습니다:": "The formula syntax isn't valid:",
 "수식이 너무 복잡합니다. 더 작은 단계로 나눠주세요.": "The formula is too complex. Break it into smaller steps.",
 "계산 결과가 너무 커서 다룰 수 없습니다. 거듭제곱(**)의 지수를 줄여보세요.": "The result is too large to handle. Try a smaller exponent for powers (**).",
 "수식을 계산할 수 없습니다:": "Can't calculate the formula:",
 "수식 결과는 유한한 숫자여야 합니다.": "The formula result must be a finite number.",
 "다크": "dark",
 "라이트": "light",
 "고대비를 켠 화면에서 캡처한 이미지입니다": "The image was captured with high contrast on",
 "지금은 고대비가 켜져 있습니다": "High contrast is on now",
 "한국어": "Korean",
 "일본어": "Japanese",
 "미국 영어": "US English",
 "영국 영어": "UK English",
 "중국어(간체)": "Chinese (Simplified)",
 "중국어(번체)": "Chinese (Traditional)",
 "독일어": "German",
 "프랑스어": "French",
 "입력 이름이 비어 있습니다": "The input name is empty",
 "입력 선언은 객체여야 합니다": "An input declaration must be an object",
 "(둘 다 있습니다)": "(both are there)",
 "(둘 다 없습니다)": "(neither is there)",
 "inputs는 선언 목록이어야 합니다": "inputs must be a list of declarations",
 "이 매크로에 선언되지 않은 입력입니다:": "This input isn't declared in this workflow:",
 "필수 입력이 없습니다:": "A required input is missing:",
 "정지 알림": "Stop alert",
 "· 모두 실행한 뒤": "· after everything ran"
});
    en.patterns = (en.patterns || []).concat([
 ["^(· )?([\\d.,/]+)번째 (.*?)부터$", "$1from $3 $2"],
 ["^🔴 화면 ([0-9]+) 영상 녹화 중 · Pause · F8 / F10$", "🔴 Recording video on screen $1 · Pause · F8 / F10"],
 ["^🔴 화면 ([0-9]+) 장면 녹화 중 · Pause · F8 / F10$", "🔴 Recording scenes on screen $1 · Pause · F8 / F10"],
 [
  "^([\\s\\S]*?) 저장된 매크로에 이미 있던 것이라 차단하지 않지만, 실행하면 왼쪽 클릭이 됩니다\\.$",
  "$1 Allowed because a saved macro already has it, but it runs as a left click."
 ],
 [
  "^이 PC에 (.*?)이\\(가\\) 없습니다 - (.*?)$",
  "This PC doesn't have $1 - $2"
 ],
 [
  "^찾을 텍스트가 (.*?)곳에 있습니다 - 앞뒤 텍스트를 더 추가해 한 곳으로 좁히거나 '모두 변경'을 켜세요\\.$",
  "The text to find appears in $1 places - add surrounding text to narrow it to one, or turn on 'Replace every match'."
 ],
 [
  "^📁 '(.*?)': 이미 변경돼 있습니다 — 건너뜁니다\\.$",
  "📁 '$1': already replaced — skipped."
 ],
 [
  "^'(.*?)' 액션은 되돌릴 수 없는 동작으로 보입니다\\((.*?)\\)\\. 이번 실행에서 (.*?)이\\(가\\) '(.*?)'에서 실행할 동작을 정했습니다 - 화면이 예상과 다를 수 있습니다\\. 화면을 확인하고 실행할지 선택하세요\\.$",
  "The '$1' action looks irreversible ($2). In this run, $3 chose the path at '$4' — the screen may not be what you expect. Look at the screen and decide whether to go ahead."
 ],
 [
  "^되돌릴 수 없는 액션: (.*?)$",
  "Irreversible action: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) 되돌릴 수 없는 액션인데 이번 실행에서 AI가 진행 방향을 정했고, 확인할 사람이 없어 하지 않고 정지합니다\\.$",
  "'$1' is an irreversible action and AI chose the path in this run. No one is there to confirm, so RUNNIVE stopped without doing it."
 ],
 [
  "^'(.*?)' 앞에서 확인을 받지 못해 하지 않고 정지합니다\\.$",
  "Couldn't get confirmation before '$1', so RUNNIVE stopped without doing it."
 ],
 [
  "^▶ 사용자가 확인해 '(.*?)'을\\(를\\) 진행합니다\\.$",
  "▶ A person confirmed — going ahead with '$1'."
 ],
 [
  "^사용자가 '(.*?)' 앞에서 정지를 선택했습니다\\.$",
  "A person chose Stop before '$1'."
 ],
 [
  "^RUNNIVE를 실행하려면 Microsoft Edge WebView2 런타임이 필요합니다\\.\n이 PC에는 설치되어 있지 않습니다\\.\n\n아래 주소에서 'Evergreen 부트스트래퍼'를 내려받아 설치한 뒤\nRUNNIVE를 다시 실행해 주세요\\.\n\n([\\s\\S]*?)\n\n\\(주소는 클립보드에 복사해 두었습니다\\. 브라우저에 붙여넣기 하세요\\.\\)$",
  "RUNNIVE needs the Microsoft Edge WebView2 Runtime.\nIt isn't installed on this PC.\n\nDownload and install the 'Evergreen Bootstrapper' from the address below,\nthen run RUNNIVE again.\n\n$1\n\n(The address was copied to the clipboard. Paste it into a browser.)"
 ],
 [
  "^🏦 이 PC에 키보드 보안 프로그램이 실행 중입니다\\((.*?)\\)\\. 은행·관공서의 비밀번호·인증서 암호·보안 키패드 입력란에는 RUNNIVE가 전송한 키·붙여넣기가 입력되지 않거나 다른 값이 입력될 수 있습니다\\. 비밀번호 입력란은 직접 입력하세요\\. 비밀번호가 여러 번 틀리면 계정이 잠길 수 있으니 로그인 액션에는 다시 시도를 사용하지 마세요\\.$",
  "🏦 A keyboard security program is running on this PC ($1). In password, certificate password or secure keypad fields of banks and government sites, keys and pastes from RUNNIVE may not go in or may enter a different value - type in those fields yourself. Too many wrong passwords can lock the account, so don't let sign-ins retry."
 ],
 [
  "^([\\s\\S]*?)\n\n안전 모드로 켤까요\\?\n\n안전 모드는 AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기를 끈 채 켭니다\\. 매크로는 그대로 있고 만들기·실행도 됩니다\\.\n이번 한 번만 그렇게 켜집니다\\. 다음에 안전 모드 없이 켜면 원래대로 돌아옵니다\\.\n\n\\[예\\] 안전 모드로 켜기    \\[아니요\\] 안전 모드 끄고 켜기$",
  "$1\n\nStart in safe mode?\n\nSafe mode starts with AI hand-off schedules, Telegram answers, macro shortcuts and browser pre-start turned off. Your macros stay, and you can make and run them.\nIt starts this way only this once. The next normal start goes back to usual.\n\n[Yes] Start in safe mode    [No] Start normally"
 ],
 [
  "^이 PC에 키보드 보안 프로그램이 실행 중입니다\\((.*?)\\)\\. 은행·관공서의 비밀번호·인증서 암호·보안 키패드 입력란에는 RUNNIVE가 전송한 키·붙여넣기가 입력되지 않거나 다른 값이 입력될 수 있습니다\\. 비밀번호 입력란은 직접 입력하세요\\. 비밀번호가 여러 번 틀리면 계정이 잠길 수 있으니 로그인 액션에는 다시 시도를 사용하지 마세요\\.$",
  "A keyboard security program is running on this PC ($1). In password, certificate password or secure keypad fields of banks and government sites, keys and pastes from RUNNIVE may not go in or may enter a different value - type in those fields yourself. Too many wrong passwords can lock the account, so don't let sign-ins retry."
 ],
 [
  "^⚠️ '(.*?)'은\\(는\\) AI 작업으로 등록돼 있는데, 저장한 내용이 AI가 기대하는 것과 맞지 않습니다 — (.*?)\\. 이대로면 AI 실행은 끝까지 돈 뒤 실패로 끝나고, AI가 다시 실행해 같은 일을 두 번 할 수 있습니다\\. 이름을 복원하거나 AI에게 작업 정보\\(성공 조건·결과\\)를 수정해 달라고 하세요\\.$",
  "⚠️ '$1' is registered as an AI task, but what you saved doesn't match what the AI expects - $2. As is, the AI run will go to the end and then fail, and the AI may run it again and do the same thing twice. Change the name back, or ask the AI to fix the task info (success check, results)."
 ],
 [
  "^🧮 RUNNIVE에서 정한 AI 질문 상한에 도달했습니다 — (.*?) 확인했습니다\\. Claude·Codex의 사용 한도와 별개인 RUNNIVE의 안전장치입니다\\(⚙️ 설정 → AI 연결에서 변경합니다\\)\\. 계속 확인할까요, 정지할까요\\? 매크로가 같은 질문을 계속 반복하면 정지하고 수정하세요\\.$",
  "🧮 Reached the AI question limit set in RUNNIVE - asked $1. This is RUNNIVE's safety limit, separate from the Claude or Codex usage limits (change it in ⚙️ Settings → AI connections). Keep asking, or stop here? If the macro keeps repeating the same question, stop and fix it."
 ],
 [
  "^'(.*?)'은\\(는\\) AI 작업으로 등록돼 있는데, 저장한 내용이 AI가 기대하는 것과 맞지 않습니다 — (.*?)\\. 이대로면 AI 실행은 끝까지 돈 뒤 실패로 끝나고, AI가 다시 실행해 같은 일을 두 번 할 수 있습니다\\. 이름을 복원하거나 AI에게 작업 정보\\(성공 조건·결과\\)를 수정해 달라고 하세요\\.$",
  "'$1' is registered as an AI task, but what you saved doesn't match what the AI expects - $2. As is, the AI run will go to the end and then fail, and the AI may run it again and do the same thing twice. Change the name back, or ask the AI to fix the task info (success check, results)."
 ],
 [
  "^RUNNIVE에서 정한 AI 질문 상한에 도달했습니다 — (.*?) 확인했습니다\\. Claude·Codex의 사용 한도와 별개인 RUNNIVE의 안전장치입니다\\( 설정 → AI 연결에서 변경합니다\\)\\. 계속 확인할까요, 정지할까요\\? 매크로가 같은 질문을 계속 반복하면 정지하고 수정하세요\\.$",
  "Reached the AI question limit set in RUNNIVE - asked $1. This is RUNNIVE's safety limit, separate from the Claude or Codex usage limits (change it in Settings → AI connections). Keep asking, or stop here? If the macro keeps repeating the same question, stop and fix it."
 ],
 [
  "^⚠️ '창 안에서' 창 '(.*?)'을\\(를\\) (.*?)찾지 못해 정지합니다(.*?)\\.(.*?) 창 제목이 맞는지 확인하세요 — 제목에 포함된 단어만 입력해도 됩니다\\(예: 파일 이름만\\), 다른 언어 Windows면 '메모장\\|Notepad'처럼 후보를 이어서 적을 수 있습니다\\.$",
  "⚠️ Stopping because the 'in window' window '$1' wasn't found $2$3.$4 Check the window title - a word that's in the title is enough (e.g. just the file name), and on Windows in another language you can list options like 'Notepad|메모장'."
 ],
 [
  "^'창 안에서' 창 '(.*?)'을\\(를\\) (.*?)찾지 못해 정지합니다(.*?)\\.(.*?) 창 제목이 맞는지 확인하세요 — 제목에 포함된 단어만 입력해도 됩니다\\(예: 파일 이름만\\), 다른 언어 Windows면 '메모장\\|Notepad'처럼 후보를 이어서 적을 수 있습니다\\.$",
  "Stopping because the 'in window' window '$1' wasn't found $2$3.$4 Check the window title - a word that's in the title is enough (e.g. just the file name), and on Windows in another language you can list options like 'Notepad|메모장'."
 ],
 [
  "^다른 실행이 진행 중이어서 시작하지 못한 명령줄·예약 실행이 ([\\d.,]+)번 있습니다\\((.*?)\\)\\. 한 번에 매크로 하나만 실행됩니다 - 하루 종일 켜 두는 감시 매크로가 있다면 예약 시각을 피하거나, 예약 작업이 끝난 뒤 감시를 다시 켜도록 순서를 정하세요\\.$",
  "$1 command-line or scheduled runs couldn't start because another run was going ($2). Only one macro runs at a time - if you keep a watch macro running all day, avoid the schedule times or set the order so the watch restarts after the scheduled task finishes."
 ],
 [
  "^앱이 꺼져 끝나지 못한 실행이 ([\\d.,]+)번 있습니다\\(재부팅·정전·업데이트 등\\)\\. 그 매크로를 열고 ▶를 누르면 정지한 행부터 계속할 수 있습니다\\. 밤에 실행한다면 '로그인할 때 켜기'와 Windows 업데이트 활성 시간을 확인하세요\\.$",
  "$1 runs didn't finish because the app closed (reboot, power loss, update, etc.). Open that macro and press ▶ to continue from the line where it stopped. If you run at night, check 'Start at sign-in' and Windows Update active hours."
 ],
 [
  "^💳 이 실행은 창 없이 질문하는 AI 판단을 최대 약 ([\\d.,]+)번 요청할 수 있습니다\\(반복 (.*?) × 판단 (.*?)\\)\\. AI 구독의 사용 한도를 확인하세요 - 한도에 도달하면 한도가 초기화될 때까지 해당 AI를 건너뛰고 다음 실행기\\(사용자 등\\)에게 질문합니다\\.$",
  "💳 This run may call AI decisions asked without a window up to about $1 times (repeats $2 × decisions $3). Check your AI subscription's usage limit - if it's hit, that source is skipped until it resets and the next one (a person, etc.) is asked."
 ],
 [
  "^반복 안에 또 반복이 있어 실행하지 않았습니다: …(.*?)… 텍스트가 조금만 길어져도 몇 분씩 실행되어 프로그램 전체가 정지합니다\\. 안쪽이나 바깥쪽 중 한 곳의 반복 기호\\(\\*, \\+\\)를 삭제하세요 \\(예: \\(a\\+\\)\\+ → a\\+\\)\\.$",
  "It wasn't run because there's a repeat inside a repeat: …$1… Patterns like this run for minutes with only slightly longer text and freeze the whole program. Remove the repeat symbol (*, +) from either the inner or outer part (e.g. (a+)+ → a+)."
 ],
 [
  "^(.*?)에 붙은 preserve=… 가 다른 종류의 줄에서 온 것 같습니다\\(이 위치에 올 수 없는 칸: (.*?)\\)\\. 복사·붙여넣기로 다른 줄의 끝부분이 섞였는지 확인하세요 — preserve=… 부분만 삭제하면 보이는 값으로 읽습니다\\.$",
  "The preserve=… attached to $1 seems to come from a different kind of line (fields that can't be here: $2). Check whether the end of another line got mixed in by copy and paste - deleting only the preserve=… part reads the visible values."
 ],
 [
  "^(.*?)하면 사라지는 액션을 사이클 안 ([\\d.,]+)곳에서 사용하고 있습니다\\((.*?) 추가했습니다\\)\\. 그래도 (.*?)하면 연결된 액션이 없어 실행할 때 건너뜁니다 — 왼쪽 '세부 편집'의 사이클 관리 탭에서 직접 제외하세요\\.$",
  "Actions that $1 would remove are used in $2 places in cycles (added $3). If you $4 anyway, those spots are left pointing at nothing and get skipped when running - you'll need to remove them yourself in the Cycles tab under 'Detailed editing' on the left."
 ],
 [
  "^이 실행은 창 없이 질문하는 AI 판단을 최대 약 ([\\d.,]+)번 요청할 수 있습니다\\(반복 (.*?) × 판단 (.*?)\\)\\. AI 구독의 사용 한도를 확인하세요 - 한도에 도달하면 한도가 초기화될 때까지 해당 AI를 건너뛰고 다음 실행기\\(사용자 등\\)에게 질문합니다\\.$",
  "This run may call AI decisions asked without a window up to about $1 times (repeats $2 × decisions $3). Check your AI subscription's usage limit - if it's hit, that source is skipped until it resets and the next one (a person, etc.) is asked."
 ],
 [
  "^변수 '(.*?)'을\\(를\\) 읽기만 하고 어디에도 만들어 두지 않았습니다(.*?) — 실행하면 이 변수를 입력하는 액션은 정지하고, 이 변수를 확인하는 조건은 항상 '아님'이 됩니다\\. 📥 변수에 값 저장이나 🔢 변수 조작으로 먼저 값을 입력하세요$",
  "Variable '$1' is only read and never created$2 - when running, actions that insert it stop and conditions that check it are always 'no match'. Put a value in first with 📥 Store value in variable or 🔢 Variable action"
 ],
 [
  "^이 스크립트는 형식 (.*?)입니다 — 이 RUNNIVE는 형식 (.*?)까지만 읽을 수 있어 적용하지 않습니다\\. 추정해서 읽으면 모르는 설정이 알림 없이 빠집니다 - 더 새 RUNNIVE에서 열거나 RUNNIVE를 업데이트하세요\\.$",
  "This script is format $1 - this RUNNIVE can only read up to format $2, so it isn't applied. Guessing would silently drop unknown settings - open it in a newer RUNNIVE or update RUNNIVE."
 ],
 [
  "^(.*?)하면 사라지는 사이클을 전체 실행 순서의 ([\\d.,]+)개 항목이 사용하고 있습니다\\((.*?) 추가했습니다\\)\\. 그래도 (.*?)하면 해당 항목에 연결된 사이클이 없게 됩니다 — 왼쪽 '세부 편집'의 전체 실행 관리에서 먼저 제외해 주세요\\.$",
  "Cycles that $1 would remove are used by $2 items in the run order (added $3). If you $4 anyway, those items are left pointing at a missing cycle - remove them first in Run plan under 'Detailed editing' on the left."
 ],
 [
  "^내부 서버가 시간 안에 준비되지 않았습니다\\.\n\n백신이나 방화벽이 RUNNIVE를 차단하고 있지 않은지 확인한 뒤 다시 실행해 주세요\\.\n다시 시작해도 실행되지 않으면 Ctrl 키를 누른 채 실행해 안전 모드로 시작하세요\\.([\\s\\S]*?)$",
  "The internal server wasn't ready in time.\n\nCheck that antivirus or a firewall isn't blocking RUNNIVE, then run it again.\nIf it still doesn't work, hold Ctrl while starting it to try safe mode.$1"
 ],
 [
  "^변수 '(.*?)'을\\(를\\) 읽기만 하고 어디에도 만들어 두지 않았습니다(.*?) — 실행하면 이 변수를 입력하는 액션은 정지하고, 이 변수를 확인하는 조건은 항상 '아님'이 됩니다\\. 변수에 값 저장이나 변수 조작으로 먼저 값을 입력하세요$",
  "Variable '$1' is only read and never created$2 - when running, actions that insert it stop and conditions that check it are always 'no match'. Put a value in first with Store value in variable or Variable action"
 ],
 [
  "^보안 키 '(.*?)'을\\(를\\) 이 PC에서 풀 수 없습니다\\(다른 PC나 다른 Windows 계정에서 저장한 값\\) — 실행하면 이 보안 키를 사용하는 위치에서 정지합니다\\. ⚙️ 설정 → 🔐 보안 키 보관함에서 같은 이름으로 다시 저장하세요$",
  "Secret '$1' can't be unlocked on this PC (saved on another PC or Windows account) - running stops at that spot. Save it again with the same name in ⚙️ Settings → 🔐 Secrets"
 ],
 [
  "^(.*?)의 숨은 보존 데이터\\((.*?)…\\)가 손상되어 읽을 수 없습니다 — (.*?)\\. 앱에서 다시 내보낸 원문으로 변경하거나, 이 줄 끝의 (.*?)… 부분만 삭제하면 보이는 값으로 읽습니다\\(해당 줄의 숨은 설정은 기본값이 됩니다\\)\\.$",
  "The hidden preserved data ($2…) of $1 is damaged and can't be read - $3. Replace it with the original exported again from the app, or delete only the $4… part at the end of this line to read the visible values (that line's hidden settings become defaults)."
 ],
 [
  "^⏰ 로그인할 때 RUNNIVE가 켜졌습니다 — ([\\d.,]+)초 뒤 '(.*?)' 예약을 다시 켜 둡니다\\(지정한 시각까지 대기하기만 합니다\\)\\. 이번엔 켜지 않으려면 RUNNIVE 창의 \\[이번엔 켜지 않기\\]를 누르세요\\.$",
  "⏰ RUNNIVE started at sign-in - schedule '$2' will be re-enabled in $1 seconds (it only waits until the set time). To skip it this time, press [Don't enable this time] in the RUNNIVE window."
 ],
 [
  "^(.*?)하면 사라지는 조건을 트리거·성공 확인·감시 ([\\d.,]+)곳이 사용하고 있습니다\\((.*?) 추가했습니다\\)\\. 그래도 (.*?)하면 해당 트리거에 연결된 조건이 없게 됩니다 — 먼저 트리거를 제외하거나 다른 조건으로 변경해 주세요\\.$",
  "Conditions that $1 would remove are used by $2 triggers, success checks or watches (added $3). If you $4 anyway, those are left with no condition to point to - remove those triggers or switch them to another condition first."
 ],
 [
  "^목록 변수와 항목 변수가 둘 다 '(.*?)'입니다\\. 한 회차를 실행할 때마다 항목이 목록을 덮어써서, 이 사이클을 두 번째로 실행할 때는 목록에 마지막 항목만 저장되어 있습니다\\. 항목 변수에 다른 이름을 사용하세요\\.$",
  "The list variable and the item variable are both '$1'. Each pass the item overwrites the list, so the second time this cycle runs, only the last item is left in the list. Use a different name for the item variable."
 ],
 [
  "^⚠️ 지난번 (.*?)로 (.*?)에 시작한 '(.*?)' 실행이 끝나지 못했습니다\\. 앱이 꺼졌습니다\\(재부팅·정전·강제 종료·업데이트 등\\)\\. 이 실행은 정지한 위치를 저장하지 않으니 어디까지 했는지 화면을 보고 확인하세요\\.$",
  "⚠️ The '$3' run started by $1 at $2 last time didn't finish. The app closed (reboot, power loss, forced close, update, etc.). This run doesn't save where it stopped, so check the screen to see how far it got."
 ],
 [
  "^(.*?)은\\(는\\) 명령 포장 파일이라 안전하게 부를 수 없습니다\\(인자가 명령으로 해석될 수 있음\\)\\. 정식 설치판\\(claude\\.exe·codex\\.exe\\)을 사용하거나 설정에 실행 파일 경로를 입력해 주세요\\.$",
  "$1 is a command wrapper file, so it can't be called safely (arguments could be read as commands). Use the official install (claude.exe, codex.exe) or enter the program path in settings."
 ],
 [
  "^로그인할 때 RUNNIVE가 켜졌습니다 — ([\\d.,]+)초 뒤 '(.*?)' 예약을 다시 켜 둡니다\\(지정한 시각까지 대기하기만 합니다\\)\\. 이번엔 켜지 않으려면 RUNNIVE 창의 \\[이번엔 켜지 않기\\]를 누르세요\\.$",
  "RUNNIVE started at sign-in - schedule '$2' will be re-enabled in $1 seconds (it only waits until the set time). To skip it this time, press [Don't enable this time] in the RUNNIVE window."
 ],
 [
  "^똑같은 선택지가 둘 있어 실행하지 않았습니다: …(.*?)… 텍스트가 조금만 길어져도 몇 분씩 실행되어 프로그램 전체가 정지합니다\\. 겹치는 선택지 하나를 삭제해주세요 \\(예: \\(a\\|a\\)\\* → a\\*\\)\\.$",
  "It wasn't run because there are two identical branches: …$1… Patterns like this run for minutes with only slightly longer text and freeze the whole program. Remove one of the overlapping branches (e.g. (a|a)* → a*)."
 ],
 [
  "^보안 키 '(.*?)'을\\(를\\) 이 PC에서 풀 수 없습니다\\(다른 PC나 다른 Windows 계정에서 저장한 값\\) — 실행하면 이 보안 키를 사용하는 위치에서 정지합니다\\. 설정 → 보안 키 보관함에서 같은 이름으로 다시 저장하세요$",
  "Secret '$1' can't be unlocked on this PC (saved on another PC or Windows account) - running stops at that spot. Save it again with the same name in Settings → Secrets"
 ],
 [
  "^'(.*?)'은\\(는\\) AI가 질문하지 않고 변경한 뒤\\(⚙️ 설정 → AI 연결 → 오토\\) 아직 사용자가 실행해 본 적이 없습니다\\. 변경된 내용을 확인하세요\\(🕘 버전에서 변경하기 전 모습도 볼 수 있습니다\\)\\.$",
  "'$1' was changed by the AI without asking (⚙️ Settings → AI connections → Auto) and nobody has run it since. Check the changes (you can see the earlier version in 🕘 versions)."
 ],
 [
  "^지난번 (.*?)로 (.*?)에 시작한 '(.*?)' 실행이 끝나지 못했습니다\\. 앱이 꺼졌습니다\\(재부팅·정전·강제 종료·업데이트 등\\)\\. 이 실행은 정지한 위치를 저장하지 않으니 어디까지 했는지 화면을 보고 확인하세요\\.$",
  "The '$3' run started by $1 at $2 last time didn't finish. The app closed (reboot, power loss, forced close, update, etc.). This run doesn't save where it stopped, so check the screen to see how far it got."
 ],
 [
  "^끝까지 실행됐지만 문제가 있던 실행이 ([\\d.,]+)번 있습니다\\(실패했지만 계속 실행한 액션, 시간이 지나 건너뛴 대기\\)\\. 실행 로그에서 확인하고, 반드시 필요한 대기는 트리거 수정 창의 '시간이 지나면'을 '매크로 즉시 정지'로 변경하세요\\.$",
  "$1 runs went to the end but had problems (failed actions that continued, waits that timed out). Check the run log, and for waits that really matter, set 'When time runs out' to 'Stop the macro now' in the trigger window."
 ],
 [
  "^⚠️ 지난번 '(.*?)' 실행이 끝나지 못했습니다(.*?) - 마지막 기록 (.*?)\\. 앱이 꺼졌습니다\\(재부팅·정전·강제 종료·업데이트 등\\)\\. 그 매크로를 열고 ▶를 누르면 정지한 행부터 계속할 수 있습니다\\.$",
  "⚠️ The last '$1' run didn't finish$2 - last record $3. The app closed (reboot, power loss, forced close, update, etc.). Open that macro and press ▶ to continue from the line where it stopped."
 ],
 [
  "^(.*?)의 이미지를 저장할 폴더\\(assets_dir\\)가 지정되지 않았습니다\\. 이미지는 스크립트 텍스트가 아니라 파일로 보관되므로, 폴더 없이 내보내면 이미지가 사라진 스크립트가 만들어집니다\\.$",
  "No folder (assets_dir) is set to save the images of $1. Images are kept as files, not in the script text, so exporting without a folder makes a script with its images missing."
 ],
 [
  "^최근 ([\\d.,]+)번 모두 '(.*?)'였습니다\\. 항상 같다면 이 판단 없이 진행해도 됩니다 - 실행 순서에서 제외하거나, 화면에서 확인할 수 있는 것이면 이미지·텍스트 조건으로 변경하면 AI에게 요청하지 않습니다\\.$",
  "The last $1 answers were all '$2'. If it's always the same, you can go on without this decision - take it out of the run order, or if it can be checked on screen, switch to an image or text condition so the AI isn't called."
 ],
 [
  "^이 PC에는 한국어 언어팩이 없어 화면의 한글을 읽지 못합니다 — (.*?) → '언어 추가'에서 '한국어'를 설치한 뒤 RUNNIVE를 다시 켜세요\\. 영어·숫자는 지금도 읽을 수 있습니다\\.$",
  "This PC has no Korean language pack, so Korean on the screen can't be read - install 'Korean' under $1 → 'Add a language', then restart RUNNIVE. English and numbers can be read now."
 ],
 [
  "^'(.*?)' 액션에서 로그인 화면이 나왔습니다\\((.*?)\\)\\. 로그인이 풀렸을 수 있습니다\\. 그 브라우저\\(🌐 패널 또는 RUNNIVE가 연 Edge 창\\)에서 직접 로그인한 뒤 다시 시도를 누르세요\\.(.*?)$",
  "A sign-in screen appeared in the '$1' action ($2). You may have been signed out. Sign in yourself in that browser (the 🌐 panel or the Edge window RUNNIVE opened), then press Retry.$3"
 ],
 [
  "^⚠️ 이 파일은 더 새로운 RUNNIVE에서 저장됐습니다(.*?)\\. 이 버전이 모르는 설정은 실행에 사용되지 않고, 이대로 저장하면 사라질 수 있습니다\\. RUNNIVE를 업데이트한 뒤 여세요\\.$",
  "⚠️ This file was saved by a newer RUNNIVE$1. Settings this version doesn't know aren't used when running and may be lost if you save as is. Update RUNNIVE, then open it."
 ],
 [
  "^작업 목록은 cycle \"이름\" 또는 action \"이름\"을 순서대로 입력합니다\\(예: tasks \\[cycle \"로그인\" repeat=2 action \"확인\"\\]\\)\\. 읽을 수 없는 부분: (.*?)$",
  "A task list writes cycle \"name\" or action \"name\" in order (e.g. tasks [cycle \"login\" repeat=2 action \"check\"]). Unreadable part: $1"
 ],
 [
  "^이 매크로를 v2 형식으로 변환하면 실행 의미가 달라져 저장하지 않았습니다\\((.*?): (.*?) → (.*?)\\)\\. 이 버전의 글 문법이 아직 이 설정을 적지 못합니다 - 앱의 JSON 저장\\(\\.json\\)을 사용하세요\\.$",
  "Moving this macro to v2 text would change what it does when run, so it wasn't saved ($1: $2 → $3). This version's text syntax can't write this setting yet - use the app's JSON save (.json)."
 ],
 [
  "^'(.*?)'은\\(는\\) AI가 질문하지 않고 변경한 뒤\\( 설정 → AI 연결 → 오토\\) 아직 사용자가 실행해 본 적이 없습니다\\. 변경된 내용을 확인하세요\\( 버전에서 변경하기 전 모습도 볼 수 있습니다\\)\\.$",
  "'$1' was changed by the AI without asking ( Settings → AI connections → Auto) and nobody has run it since. Check the changes (you can see the earlier version in versions)."
 ],
 [
  "^⌨️ '(.*?)'은\\(는\\) (.*?) 자판에서 녹화했습니다\\(지금은 (.*?)\\) - 기호 키가 다른 텍스트로 입력될 수 있습니다\\. 텍스트를 입력하는 부분은 ⌨️ 텍스트 입력\\(붙여넣기\\)으로 변경하면 자판과 상관없습니다\\.$",
  "⌨️ '$1' was recorded with the $2 keyboard layout (now $3) - symbol keys may type different characters. Change the parts that type text to ⌨️ Type text (paste) and the layout won't matter."
 ],
 [
  "^액션 \"(.*?)\"이\\(가\\) (.*?)행과 다르게 적혀 있습니다\\((.*?)\\)\\. 이름이 같으면 같은 액션이라 마지막 줄\\((.*?)행\\)의 값이 모든 위치에 적용됩니다 — 서로 다른 액션으로 사용하려면 이름을 다르게 지으세요\\.$",
  "Action \"$1\" is written differently from line $2 ($3). The same name means the same action, so the values in the last line (line $4) apply everywhere - to use them as different actions, give them different names."
 ],
 [
  "^지난번 '(.*?)' 실행이 끝나지 못했습니다(.*?) - 마지막 기록 (.*?)\\. 앱이 꺼졌습니다\\(재부팅·정전·강제 종료·업데이트 등\\)\\. 그 매크로를 열고 ▶를 누르면 정지한 행부터 계속할 수 있습니다\\.$",
  "The last '$1' run didn't finish$2 - last record $3. The app closed (reboot, power loss, forced close, update, etc.). Open that macro and press ▶ to continue from the line where it stopped."
 ],
 [
  "^'(.*?)' 액션에서 로그인 화면이 나왔습니다\\((.*?)\\)\\. 로그인이 풀렸을 수 있습니다\\. 그 브라우저\\( 패널 또는 RUNNIVE가 연 Edge 창\\)에서 직접 로그인한 뒤 다시 시도를 누르세요\\.(.*?)$",
  "A sign-in screen appeared in the '$1' action ($2). You may have been signed out. Sign in yourself in that browser (the panel or the Edge window RUNNIVE opened), then press Retry.$3"
 ],
 [
  "^한국어 텍스트 인식은 설치돼 있지만 Windows 언어 목록에서 (.*?)이\\(가\\) 먼저라 화면의 한글을 읽지 못합니다 — (.*?)에서 '한국어'를 맨 위로 올린 뒤 RUNNIVE를 다시 켜세요\\.$",
  "Korean text recognition is installed, but $1 comes first in the Windows language list, so Korean on the screen can't be read - move 'Korean' to the top in $2, then restart RUNNIVE."
 ],
 [
  "^이 파일은 더 새로운 RUNNIVE에서 저장됐습니다(.*?)\\. 이 버전이 모르는 설정은 실행에 사용되지 않고, 이대로 저장하면 사라질 수 있습니다\\. RUNNIVE를 업데이트한 뒤 여세요\\.$",
  "This file was saved by a newer RUNNIVE$1. Settings this version doesn't know aren't used when running and may be lost if you save as is. Update RUNNIVE, then open it."
 ],
 [
  "^RUNNIVE를 시작하는 중 예상하지 못한 오류가 발생했습니다\\.\n\n시작 실패 기록: ([\\s\\S]*?)\n문의를 전송할 때 이 파일을 함께 전송해 주세요\\.\n\n\\[예\\]를 누르면 파일이 있는 폴더를 엽니다\\.$",
  "An unexpected error occurred while starting RUNNIVE.\n\nStartup failure record: $1\nPlease include this file when you contact us.\n\nPress [Yes] to open the folder with the file."
 ],
 [
  "^🖼 '(.*?)'의 이미지에 무늬가 없습니다\\(단색\\)\\. 이대로는 화면의 모든 위치와 일치해 잘못된 위치를 클릭하게 되므로 이 이미지는 건너뜁니다 - 텍스트나 테두리가 포함되도록 다시 캡처해 주세요$",
  "🖼 The image for '$1' has no pattern (solid color). As is, it would match anywhere on screen and click the wrong spot, so this image is skipped - capture it again with some text or a border in it"
 ],
 [
  "^'(.*?)'이\\(가\\) 관리자 권한으로 실행 중이라 Windows가 RUNNIVE의 클릭·키 입력을 차단합니다\\. 매크로는 계속 실행되지만 그 프로그램에는 아무 일도 일어나지 않습니다 — (.*?)$",
  "'$1' is running as admin, so Windows blocks RUNNIVE's clicks and keys. The macro keeps going, but nothing happens in that program - $2"
 ],
 [
  "^'(.*?)'은\\(는\\) (.*?) 자판에서 녹화했습니다\\(지금은 (.*?)\\) - 기호 키가 다른 텍스트로 입력될 수 있습니다\\. 텍스트를 입력하는 부분은 텍스트 입력\\(붙여넣기\\)으로 변경하면 자판과 상관없습니다\\.$",
  "'$1' was recorded with the $2 keyboard layout (now $3) - symbol keys may type different characters. Change the parts that type text to Type text (paste) and the layout won't matter."
 ],
 [
  "^⌨ 한/영을 녹화할 때처럼 '(.*?)'으로 맞추지 못했습니다 — 텍스트가 다르게 입력될 수 있습니다\\(예: abc → ㅁㅠㅊ\\)\\. 대상 창의 한/영을 직접 변경한 뒤 다시 실행하세요$",
  "⌨ Couldn't set Korean/English input to '$1' as when recorded - text may come out differently (e.g. abc → ㅁㅠㅊ). Set Korean/English in the target window yourself and run again"
 ],
 [
  "^'(.*?)'의 이미지에 무늬가 없습니다\\(단색\\)\\. 이대로는 화면의 모든 위치와 일치해 잘못된 위치를 클릭하게 되므로 이 이미지는 건너뜁니다 - 텍스트나 테두리가 포함되도록 다시 캡처해 주세요$",
  "The image for '$1' has no pattern (solid color). As is, it would match anywhere on screen and click the wrong spot, so this image is skipped - capture it again with some text or a border in it"
 ],
 [
  "^(.*?)는 지금 이 (.*?)에서 실행에 사용되는 값이라 meta에 둘 수 없습니다 — 본문에 입력하세요\\(본문을 수정해 이 값이 사용되게 됐다면 이 meta 줄에서 (.*?) 칸을 삭제하면 됩니다\\)\\.$",
  "$1 is a value this $2 uses when running now, so it can't be in meta - write it in the body (if you edited the body so this value is used, delete the $3 field from this meta line)."
 ],
 [
  "^'(.*?)'의 좌표가 현재 화면 밖입니다 \\(화면 (.*?),(.*?)~(.*?),(.*?)\\) — Windows가 가장자리로 끌어당기므로 잘못된 위치를 누릅니다\\. 모니터 배치가 변경됐다면 좌표를 다시 지정해 주세요$",
  "The position of '$1' is off the current screen (screen $2,$3-$4,$5) - Windows pulls it to the edge, so the wrong spot gets clicked. If the monitor layout changed, capture the position again"
 ],
 [
  "^💤 PC가 약 ([\\d.,]+)분 동안 절전 모드였습니다\\. 절전 모드에서는 매크로도 정지합니다\\. 절전 중에 지난 예약은 실행되지 않았을 수 있습니다\\(배터리 노트북이면 전원을 연결하세요\\)\\.$",
  "💤 The PC was asleep for about $1 minutes - the macro was paused during that time too. Scheduled times in between may have been missed (plug in if it's a laptop on battery)."
 ],
 [
  "^한/영을 녹화할 때처럼 '(.*?)'으로 맞추지 못했습니다 — 텍스트가 다르게 입력될 수 있습니다\\(예: abc → ㅁㅠㅊ\\)\\. 대상 창의 한/영을 직접 변경한 뒤 다시 실행하세요$",
  "Couldn't set Korean/English input to '$1' as when recorded - text may come out differently (e.g. abc → ㅁㅠㅊ). Set Korean/English in the target window yourself and run again"
 ],
 [
  "^'(.*?)'은\\(는\\) 연 뒤에 다른 곳\\(AI 수정안·말로 수정 등\\)에서 변경됐습니다\\. 지금 편집기 내용으로 저장하면 그 변경이 사라집니다\\(🕘 버전 기록에는 저장됩니다\\)\\.$",
  "'$1' was changed elsewhere (an AI fix, edit by words, etc.) after it was opened. Saving the editor's content now would lose that change (it stays in 🕘 version history)."
 ],
 [
  "^([\\d.,]+)번 포트의 응답이 이 PC의 같은 포트가 아닌 곳으로 연결하라고 해서 붙지 않았습니다\\. 디버깅 브라우저가 아닌 다른 프로그램이 그 포트를 사용하고 있을 수 있습니다\\.$",
  "The response on port $1 asked to connect somewhere other than the same port on this PC, so it didn't attach. A program other than the debugging browser may be using that port."
 ],
 [
  "^'(.*?)' 액션이 실패했습니다: (.*?)(.*?) 다시 시도할까요, 이 액션만 건너뛰고 계속할까요, 매크로를 정지할까요\\? 화면을 보고 정하세요\\. 매크로를 수정해야 하면 정지를 선택하세요\\.$",
  "The '$1' action failed: $2$3 Retry, skip just this action and continue, or stop the macro? Look at the screen and decide. If the macro needs fixing, choose Stop."
 ],
 [
  "^모델 '(.*?)'은\\(는\\) 이미지를 볼 수 없어 AI 판단에 사용하지 않습니다\\(말로 만들기에는 사용합니다\\)\\. 이미지를 보는 모델\\(예: gemma3, qwen2\\.5vl\\)을 입력하세요\\.$",
  "Model '$1' can't see images, so it isn't used for AI decisions (it is used for build from words). Enter a model that can see images (e.g. gemma3, qwen2.5vl)."
 ],
 [
  "^⚠️ 이 파일의 백그라운드 감시 ([\\d.,]+)개는 예전 형식이라 실행되지 않습니다\\((.*?)\\) — 왼쪽 '세부 편집'의 전체 실행 관리에서 '백그라운드 대기'로 다시 추가해 주세요\\.$",
  "⚠️ $1 background watches in this file are in an old format and won't run ($2) - add them again as 'background wait' in Run plan under 'Detailed editing' on the left."
 ],
 [
  "^'(.*?)'은\\(는\\) 연 뒤에 다른 곳\\(AI 수정안·말로 수정 등\\)에서 변경됐습니다\\. 지금 편집기 내용으로 저장하면 그 변경이 사라집니다\\( 버전 기록에는 저장됩니다\\)\\.$",
  "'$1' was changed elsewhere (an AI fix, edit by words, etc.) after it was opened. Saving the editor's content now would lose that change (it stays in version history)."
 ],
 [
  "^PC가 약 ([\\d.,]+)분 동안 절전 모드였습니다\\. 절전 모드에서는 매크로도 정지합니다\\. 절전 중에 지난 예약은 실행되지 않았을 수 있습니다\\(배터리 노트북이면 전원을 연결하세요\\)\\.$",
  "The PC was asleep for about $1 minutes - the macro was paused during that time too. Scheduled times in between may have been missed (plug in if it's a laptop on battery)."
 ],
 [
  "^🖼 조건 '(.*?)'의 이미지에 무늬가 없습니다\\(단색\\)\\. 이대로는 화면의 모든 위치와 일치해 찾지 못한 것으로 처리합니다 - 텍스트나 테두리가 포함되도록 다시 캡처해 주세요$",
  "🖼 The image for condition '$1' has no pattern (solid color). As is, it would match anywhere, so it's treated as not found - capture it again with some text or a border in it"
 ],
 [
  "^이 파일의 백그라운드 감시 ([\\d.,]+)개는 예전 형식이라 실행되지 않습니다\\((.*?)\\) — 왼쪽 '세부 편집'의 전체 실행 관리에서 '백그라운드 대기'로 다시 추가해 주세요\\.$",
  "$1 background watches in this file are in an old format and won't run ($2) - add them again as 'background wait' in Run plan under 'Detailed editing' on the left."
 ],
 [
  "^(.*?) 경로 '(.*?)'는 전체 경로가 아닙니다\\. '바탕화면\\\\보고서'처럼 바탕화면·문서·다운로드로 시작하거나 'C:\\\\작업\\\\보고서\\.xlsx'처럼 드라이브부터 입력하세요\\.$",
  "$1 path '$2' isn't a full path. Start with Desktop, Documents or Downloads, like 'Desktop\\Report', or start from the drive, like 'C:\\Work\\Report.xlsx'."
 ],
 [
  "^⚠️ (.*?) 알림을 전송하지 못했습니다: (.*?)\\. ⚙️ 설정 → 알림에서 주소를 확인하고 '테스트'로 전송해 보세요\\. \\(다시 성공할 때까지 이 안내는 한 번만 표시됩니다\\)$",
  "⚠️ Couldn't send the $1 notification: $2. Check the address in ⚙️ Settings → Notifications and try sending a 'Test'. (This notice shows only once until it works again)"
 ],
 [
  "^전체 반복이 '무한 반복'이고 ⏰ '(.*?)' 대기가 있어, 그 시각마다 한 번씩 실행됩니다 — ▶ 시작한 채로 RUNNIVE를 켜 두세요\\(정지할 때는 F10\\)$",
  "Repeat all is 'repeat forever' and there's a ⏰ '$1' wait, so it runs once at each of those times - keep RUNNIVE open with ▶ started (F10 to stop)"
 ],
 [
  "^⚠️ 조건 '(.*?)'은\\(는\\) 리허설에서 건너뛴 액션이 값을 저장하는 변수 '(.*?)'로 판단합니다 — 현재 값\\((.*?)\\)으로 정했을 뿐, 실제 실행에서는 결과가 다를 수 있습니다$",
  "⚠️ Condition '$1' is judged by variable '$2', which an action skipped in rehearsal fills in - it was only decided by the current value ($3), and a real run may go the other way"
 ],
 [
  "^사이클 \"(.*?)\"에는 사용자 지정 실행 순서\\((.*?)\\)가 있습니다 — 액션이 변경돼 번호가 다른 액션과 연결될 수 있습니다\\. 사이클 관리에서 순서를 확인하세요\\.$",
  "Cycle \"$1\" has a custom run order ($2) - the actions changed, so those numbers may point to other actions. Check the order in the Cycles tab."
 ],
 [
  "^input_schema\\.(.*?)\\.type은 string/text/number/integer/boolean/date/path/secret 중 하나여야 합니다\\.$",
  "input_schema.$1.type must be one of string/text/number/integer/boolean/date/path/secret."
 ],
 [
  "^목록 변수와 번호 변수가 둘 다 '(.*?)'입니다\\. 번호가 목록을 덮어써서 이 사이클을 두 번째로 실행할 때 목록을 잃습니다\\. 번호 변수에 다른 이름을 사용하세요\\.$",
  "The list variable and the number variable are both '$1'. The number overwrites the list, so the list is lost the second time this cycle runs. Use a different name for the number variable."
 ],
 [
  "^조건 '(.*?)'의 이미지에 무늬가 없습니다\\(단색\\)\\. 이대로는 화면의 모든 위치와 일치해 찾지 못한 것으로 처리합니다 - 텍스트나 테두리가 포함되도록 다시 캡처해 주세요$",
  "The image for condition '$1' has no pattern (solid color). As is, it would match anywhere, so it's treated as not found - capture it again with some text or a border in it"
 ],
 [
  "^전체 반복이 '무한 반복'이고 '(.*?)' 대기가 있어, 그 시각마다 한 번씩 실행됩니다 — ▶ 시작한 채로 RUNNIVE를 켜 두세요\\(정지할 때는 F10\\)$",
  "Repeat all is 'repeat forever' and there's a '$1' wait, so it runs once at each of those times - keep RUNNIVE open with ▶ started (F10 to stop)"
 ],
 [
  "^▶️ '(.*?)'은\\(는\\) '(.*?)' 창을 기다리는데, 사이클 '(.*?)'은\\(는\\) '(.*?)' 창 안에서 합니다 — 같은 창이라면 둘 중 하나를 수정하세요\\(사이클 머리줄의 🪟\\)$",
  "▶️ '$1' waits for the '$2' window, but cycle '$3' runs in the '$4' window - if they're the same window, fix one of them (🪟 in the cycle header)"
 ],
 [
  "^AI 이어가기 일정이 ([\\d.,]+)개 있습니다\\.\n창을 닫아도 일정은 그대로 남아 있지만, RUNNIVE가 켜져 있지 않으면 AI 이어가기는 작동하지 않습니다\\.$",
  "There are $1 AI hand-off schedules.\nThey stay even if you close the window, but AI hand-off doesn't work unless RUNNIVE is running."
 ],
 [
  "^'(.*?)': 녹화할 때 클릭한 대상이 \\((.*?), (.*?)\\) 주변에 보이지 않습니다\\(가장 비슷한 곳 (.*?)\\) - 창 안 배치가 변경됐거나 앞 액션이 아직 끝나지 않았을 수 있습니다$",
  "'$1': what was clicked during recording isn't visible around ($2, $3) (closest match $4) - the layout in the window may have changed, or the previous action may not be done yet"
 ],
 [
  "^조건 '(.*?)'은\\(는\\) 리허설에서 건너뛴 액션이 값을 저장하는 변수 '(.*?)'로 판단합니다 — 현재 값\\((.*?)\\)으로 정했을 뿐, 실제 실행에서는 결과가 다를 수 있습니다$",
  "Condition '$1' is judged by variable '$2', which an action skipped in rehearsal fills in - it was only decided by the current value ($3), and a real run may go the other way"
 ],
 [
  "^배경 입력이 모르는 키 이름이라 아무것도 전송하지 않았습니다: '(.*?)'\\. 키를 다시 선택해 주세요 \\(이 창이 배경 입력을 받는지와는 별개 문제입니다\\)\\.$",
  "Nothing was sent because background input doesn't know the key name '$1'. Pick the key again (this is separate from whether the window accepts background input)."
 ],
 [
  "^(.*?) 알림을 전송하지 못했습니다: (.*?)\\. 설정 → 알림에서 주소를 확인하고 '테스트'로 전송해 보세요\\. \\(다시 성공할 때까지 이 안내는 한 번만 표시됩니다\\)$",
  "Couldn't send the $1 notification: $2. Check the address in Settings → Notifications and try sending a 'Test'. (This notice shows only once until it works again)"
 ],
 [
  "^▶ '(.*?)'은\\(는\\) '(.*?)' 창을 기다리는데, 사이클 '(.*?)'은\\(는\\) '(.*?)' 창 안에서 합니다 — 같은 창이라면 둘 중 하나를 수정하세요\\(사이클 머리줄의 \\)$",
  "▶ '$1' waits for the '$2' window, but cycle '$3' runs in the '$4' window - if they're the same window, fix one of them ( in the cycle header)"
 ],
 [
  "^변경해 입력할 텍스트가 올바르지 않습니다: (.*?) \\((.*?)\\)\\. `\\\\1`은 찾을 텍스트의 괄호 번호를 가리킵니다 — 그 번호의 괄호가 정규식에 있는지 확인하세요\\.$",
  "The replacement text isn't valid: $1 ($2). `\\1` points to a group number in the search text - check that the regex has a group with that number."
 ],
 [
  "^액션 \"(.*?)\" 다음 줄에 retry가 없어 \"실패하면 다시 시도\"를 껐습니다\\. 원래대로 두려면 액션 바로 다음 줄에 retry \\.\\.\\.를 입력하세요\\.$",
  "The line after action \"$1\" has no retry, so \"retry on failure\" was turned off. To keep it as before, write retry ... on the line right after the action."
 ],
 [
  "^최상위에 올 수 없는 명령입니다: \"(.*?)\" \\(state, variable, action, cycle, sequence, condition만 가능(.*?)\\)$",
  "This command can't be at the top level: \"$1\" (only state, variable, action, cycle, sequence, condition$2)"
 ],
 [
  "^▶️ '(.*?)'의 '(.*?)'을\\(를\\) 이 PC에서 찾지 못했습니다 — 경로를 확인하세요\\(예: 최신 Windows 11에는 워드패드가 없을 수 있습니다\\)$",
  "▶️ '$2' for '$1' wasn't found on this PC - check the path (e.g. recent Windows 11 may not have WordPad)"
 ],
 [
  "^항목 변수와 번호 변수가 둘 다 '(.*?)'입니다\\. 번호가 항목을 덮어써서 \\$\\{(.*?)\\}에는 항상 숫자만 저장됩니다\\. 둘 중 하나에 다른 이름을 사용하세요\\.$",
  "The item variable and the number variable are both '$1'. The number overwrites the item, so ${$2} always holds just a number. Use a different name for one of them."
 ],
 [
  "^▶ '(.*?)'의 '(.*?)'을\\(를\\) 이 PC에서 찾지 못했습니다 — 경로를 확인하세요\\(예: 최신 Windows 11에는 워드패드가 없을 수 있습니다\\)$",
  "▶ '$2' for '$1' wasn't found on this PC - check the path (e.g. recent Windows 11 may not have WordPad)"
 ],
 [
  "^설정 파일에 연결을 기록했지만 다시 읽었을 때 남아 있지 않습니다\\. AI 앱이 실행 중이면 종료한 뒤 다시 시도해 주세요\\. \\(파일: (.*?)(.*?)\\)$",
  "The connection was written to the settings file, but it was gone when read back. If the AI app is running, close it and try again. (File: $1$2)"
 ],
 [
  "^파일 텍스트를 (.*?)\\(으\\)로 읽을 수 없습니다: (.*?) — 액션의 '파일 인코딩'을 다른 것으로 변경해 보세요\\(글 파일이 아니면 읽을 수 없습니다\\)\\.$",
  "Can't read the file text as $1: $2 - try another 'File encoding' in the action (non-text files can't be read)."
 ],
 [
  "^보안 키 '(.*?)'이\\(가\\) 🔐 보안 키 보관함에 없습니다 — 실행하면 이 보안 키를 사용하는 위치에서 정지합니다\\. ⚙️ 설정 → 🔐 보안 키 보관함에 같은 이름으로 등록하세요$",
  "Secret '$1' isn't in 🔐 secrets - running stops at that spot. Register it with the same name in ⚙️ Settings → 🔐 Secrets"
 ],
 [
  "^입력 '(.*?)'은 매크로 실행 중에 자동으로 저장되는 변수 이름입니다 — 받은 값을 시작값으로 수정해 사용하려면 같은 이름의 variable을 선언하세요$",
  "Input '$1' is a name the macro fills in itself while running - to use the received value as a starting value, declare a variable with the same name"
 ],
 [
  "^‘창 안에서’의 자동 정렬이 실패했습니다: '(.*?)' — 창이 지정한 위치·크기로 이동하지 않았습니다\\. 창 안의 좌표가 어긋날 수 있습니다$",
  "‘In window’ auto-arrange failed: '$1' - the window wasn't moved to the set position and size. Positions inside the window may be off"
 ],
 [
  "^전체 실행 순서에 실행할 수 있는 항목이 없습니다 — (.*?)\\. 왼쪽 '세부 편집'의 '전체 실행 관리' 탭에서 항목을 다시 선택해 주세요\\.$",
  "The run plan has no items that can run - $1. Pick the items again in the 'Run plan' tab under 'Detailed editing' on the left."
 ],
 [
  "^최대 (.*?)(.*?) 대기하는 항목입니다 — 예 = 시간 안에 조건이 맞았다고 가정합니다 · 아니오 = 끝까지\\((.*?)(.*?)\\) 맞지 않았다고 가정합니다\\(시간이 지나면 실행할 동작으로\\)\\.$",
  "This line waits up to $1$2 - Yes = treat it as matched within that time · No = treat it as never matching until the end ($3$4) (then what to do on timeout)."
 ],
 [
  "^최근 ([\\d.,]+)번 모두 '(.*?)'였습니다\\. 이 판단 뒤의 동작이 항상 건너뛰어지고 있습니다 - 필요 없는 판단인지, 질문이 맞는지 확인해 보세요\\.$",
  "The last $1 answers were all '$2'. The actions after this decision keep getting skipped - check whether the decision is needed and whether the question is right."
 ],
 [
  "^(.*?)의 (.*?)… 값이 손상되어 읽을 수 없습니다 — (.*?)\\. 이 값은 내용 그 자체라 삭제할 수 없습니다\\. 앱에서 다시 내보낸 원문으로 변경하세요\\.$",
  "The $2… value of $1 is damaged and can't be read - $3. This value is the content itself, so it can't be removed. Replace it with the original exported again from the app."
 ],
 [
  "^최근 ([\\d.,]+)번 모두 '(.*?)'을\\(를\\) 선택했습니다\\. 항상 같다면 이 판단 대신 변수 (.*?)에 그 값을 입력하는 액션으로 변경하면 AI에게 요청하지 않습니다\\.$",
  "The last $1 answers all picked '$2'. If it's always the same, replace this decision with an action that puts that value in variable $3 so the AI isn't called."
 ],
 [
  "^🔐 변수 '(.*?)'에 비밀번호가 저장되지 않도록 ●●●●로 가렸습니다 \\(비밀번호가 필요하면 입력할 위치에 \\$\\{비밀:이름\\}을 그대로 사용하세요\\)$",
  "🔐 A password was about to go into variable '$1', so it was hidden as ●●●● (if you need the password, write ${비밀:name} right in that spot)"
 ],
 [
  "^디버깅 브라우저\\(([\\d.,]+)번 포트\\)에 붙지 못했습니다\\. 브라우저를 디버깅 모드로 먼저 켜 주세요 — 도움말의 명령을 그대로 사용하면 됩니다\\.$",
  "Couldn't attach to the debugging browser (port $1). Start the browser in debugging mode first - just use the command in the help."
 ],
 [
  "^⚠️ '창 안에서' 창이 최소화된 채로 복원되지 않았습니다: '(.*?)'\\. 대상 창을 직접 연 뒤 다시 실행해 주세요\\. 정지합니다\\.$",
  "⚠️ The 'in window' window stayed minimized and wasn't restored: '$1'. Open that window yourself, then run again. Stopping."
 ],
 [
  "^keep에는 이 버전이 모르는 항목만 올 수 있습니다 — 아는 칸: (.*?)\\. 실행에 사용되면 본문 문법으로, 아니면 meta에 입력하세요\\.$",
  "keep can only hold fields this version doesn't know - known fields: $1. If it's used when running, write it in body syntax; otherwise put it in meta."
 ],
 [
  "^⚠️ '(.*?)'은 창 기준\\(상대\\) 좌표인데 현재 '창 안에서' 창이 없습니다\\. 사이클 설정에서 ‘창 안에서’를 켜세요\\. 정지합니다\\.$",
  "⚠️ '$1' uses window-relative positions, but there's no 'in window' window now. Turn on ‘in window’ in the cycle settings. Stopping."
 ],
 [
  "^사이클 '(.*?)'의 트리거\\('(.*?)'\\)는 최대 대기가 0이라 '시간이 지나면' 동작이 일어나지 않습니다 — 맞을 때까지 끝없이 대기합니다$",
  "The trigger ('$2') of cycle '$1' has a maximum wait of 0, so the 'on timeout' action never happens - it waits forever until it matches"
 ],
 [
  "^변수 '(.*?)'에는 텍스트\\(\"(.*?)\"\\)가 들어 있어 계산에 사용할 수 없습니다\\. 숫자 변수를 사용하거나, 텍스트는 '같다/포함' 조건으로 비교하세요\\.$",
  "Variable '$1' holds text (\"$2\"), so it can't be used in a calculation. Use a number variable, or compare text with an 'equals/contains' condition."
 ],
 [
  "^'(.*?)': '(.*?)' 창이 실행 전부터 열려 있었습니다 - 새 창이 아니라 열려 있던 창을 사용합니다 \\(열려 있던 다른 문서일 수 있습니다: (.*?)\\)$",
  "'$1': the '$2' window was already open before running - that window is used, not a new one (it may be another open document: $3)"
 ],
 [
  "^(.*?)을\\(를\\) 지금 사용할 수 없어 건너뜁니다\\((.*?)\\)\\. ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요$",
  "$1 can't be used right now, so it's skipped ($2). Turn it on in ⚙️ Settings → AI connections → Ask without a window and check that it's installed and signed in"
 ],
 [
  "^(.*?) 이름 \"(.*?)\"이\\(가\\) @번호 없이도, @번호로도 쓰였습니다 — 겹친 이름은 모두 @번호를 붙이세요\\(예: \"(.*?)\"@1, \"(.*?)\"@2\\)\\.$",
  "The $1 name \"$2\" is used both with and without @number - add @number to all the duplicate names (e.g. \"$3\"@1, \"$4\"@2)."
 ],
 [
  "^전체 실행의 트리거\\('(.*?)'\\)는 최대 대기가 0이라 '시간이 지나면' 동작이 일어나지 않습니다 — 맞을 때까지 끝없이 대기합니다$",
  "The run plan trigger ('$1') has a maximum wait of 0, so the 'on timeout' action never happens - it waits forever until it matches"
 ],
 [
  "^변수 '(.*?)'에 비밀번호가 저장되지 않도록 ●●●●로 가렸습니다 \\(비밀번호가 필요하면 입력할 위치에 \\$\\{비밀:이름\\}을 그대로 사용하세요\\)$",
  "A password was about to go into variable '$1', so it was hidden as ●●●● (if you need the password, write ${비밀:name} right in that spot)"
 ],
 [
  "^'창 안에서' 창이 최소화된 채로 복원되지 않았습니다: '(.*?)'\\. 대상 창을 직접 연 뒤 다시 실행해 주세요\\. 정지합니다\\.$",
  "The 'in window' window stayed minimized and wasn't restored: '$1'. Open that window yourself, then run again. Stopping."
 ],
 [
  "^인코딩 \"(.*?)\"을\\(를\\) 알 수 없습니다 — 실행하면 이 액션에서 실패합니다\\(예: utf-8, utf-8-sig, cp949\\)\\.$",
  "Unknown encoding \"$1\" - running will fail at this action (e.g. utf-8, utf-8-sig, cp949)."
 ],
 [
  "^PC 안 AI 프로그램이 답하지 않습니다\\. Ollama\\(ollama\\.com\\)를 설치해 켜 두고, 주소가 (.*?)인지 확인하세요\\.$",
  "The local AI program isn't answering. Install Ollama (ollama.com), keep it running, and check that the address is $1."
 ],
 [
  "^로그인 화면으로 보입니다\\((.*?)\\) - 로그인이 풀렸을 수 있습니다\\. 그 브라우저에서 한 번 로그인하면 다음부터 유지됩니다\\.$",
  "It looks like a sign-in screen ($1) - you may have been signed out. Sign in once in that browser and it stays signed in after that."
 ],
 [
  "^'(.*?)'은 창 기준\\(상대\\) 좌표인데 현재 '창 안에서' 창이 없습니다\\. 사이클 설정에서 ‘창 안에서’를 켜세요\\. 정지합니다\\.$",
  "'$1' uses window-relative positions, but there's no 'in window' window now. Turn on ‘in window’ in the cycle settings. Stopping."
 ],
 [
  "^⚠️ '(.*?)'은 배경 입력 모드인데 현재 '창 안에서' 창이 없습니다\\. 사이클 설정에서 ‘창 안에서’를 켜세요\\. 정지합니다\\.$",
  "⚠️ '$1' is in background input mode, but there's no 'in window' window now. Turn on ‘in window’ in the cycle settings. Stopping."
 ],
 [
  "^meta에는 이 버전이 실행과 무관하다고 아는 항목만 올 수 있습니다: (.*?) — 이 버전이 모르는 항목이면 keep에 입력하세요\\.$",
  "meta can only hold fields this version knows are unrelated to running: $1 - if this version doesn't know the field, put it in keep."
 ],
 [
  "^(.*?)을\\(를\\) 지금 사용할 수 없습니다\\. ⚙️ 설정 → AI 연결 → '창 없이 질문'에서 켜고 설치·로그인 상태를 확인하세요\\.$",
  "$1 can't be used right now. Turn it on in ⚙️ Settings → AI connections → 'Ask without a window' and check that it's installed and signed in."
 ],
 [
  "^키 입력이 연결된 창 '(.*?)'이 아니라 맨 앞 창 '(.*?)'\\(으\\)로 가게 되어 정지했습니다 \\(연결된 창을 맨 앞에 표시하지 못했습니다\\)$",
  "Stopped because key input would go to the front window '$2' instead of the bound window '$1' (couldn't bring the bound window forward)"
 ],
 [
  "^([\\d.,]+)초 안에 받은 파일이 없습니다\\(다운로드 폴더: (.*?)\\)\\. 앞 액션이 받기 버튼을 눌렀는지, 제한 시간이 넉넉한지 확인하세요\\.$",
  "No file arrived within $1 seconds (download folder: $2). Check that the previous action pressed the download button and the time limit is long enough."
 ],
 [
  "^(.*?)을\\(를\\) 지금 사용할 수 없어 건너뜁니다\\((.*?)\\)\\. 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요$",
  "$1 can't be used right now, so it's skipped ($2). Turn it on in Settings → AI connections → Ask without a window and check that it's installed and signed in"
 ],
 [
  "^시간 단위 '(.*?)'을\\(를\\) 인식하지 못합니다\\((.*?)\\) — \\*\\*초로 읽힙니다\\.\\*\\* 분은 m, 시간은 h, 밀리초는 ms로 입력하세요$",
  "The time unit '$1' isn't understood ($2) - **it's read as seconds.** Write m for minutes, h for hours, ms for milliseconds"
 ],
 [
  "^보안 키 '(.*?)'이\\(가\\) 보안 키 보관함에 없습니다 — 실행하면 이 보안 키를 사용하는 위치에서 정지합니다\\. 설정 → 보안 키 보관함에 같은 이름으로 등록하세요$",
  "Secret '$1' isn't in secrets - running stops at that spot. Register it with the same name in Settings → Secrets"
 ],
 [
  "^⏰ 로그인 뒤 다시 켜 둔 예약 '(.*?)'이\\(가\\) 지정한 시각을 기다리는 중입니다\\. ■ 정지\\(F10\\)로 정지한 뒤 시작하세요\\.$",
  "⏰ Schedule '$1', re-enabled after sign-in, is waiting for its set time. Stop it with ■ Stop (F10), then start."
 ],
 [
  "^(.*?)는 ctrl·alt·shift를 섞은 조합\\(예: ctrl\\+alt\\+q\\)이나 F11·F12 같은 기능 키로 정해 주세요\\.$",
  "Set $1 to a combination with ctrl, alt or shift (e.g. ctrl+alt+q) or a function key like F11 or F12."
 ],
 [
  "^사이클 '(.*?)'에 꺼 둔 액션이 있어 실행되지 않습니다: (.*?) — 일부러 끈 것이 아니면 사이클 관리에서 '켜기'를 누르세요$",
  "Cycle '$1' has actions turned off that won't run: $2 - if you didn't turn them off on purpose, press 'On' in the Cycles tab"
 ],
 [
  "^'(.*?)'에 맞는 창이 ([\\d.,]+)개입니다\\((.*?)\\)\\. 어느 창을 기준으로 (.*?) 알 수 없으니, 창 제목을 더 자세히 입력해 하나만 남겨 주세요\\.$",
  "$2 windows match '$1' ($3). It's unclear which window to $4 by, so write the window title in more detail so only one is left."
 ],
 [
  "^⏰ '(.*?)'의 예약 시각이 이미 지났습니다 \\((.*?)\\) — 이 조건은 감지되지 않습니다\\. 날짜를 다시 정하거나 '매일'로 변경하세요$",
  "⏰ The scheduled time for '$1' has already passed ($2) - this condition won't trigger. Set the date again or change it to 'Daily'"
 ],
 [
  "^🪟 (.*?)에 닫기를 요청했지만 창이 아직 열려 있습니다 — 저장 여부를 확인하는 중일 수 있습니다\\(사용자가 답해야 닫힙니다\\)\\.$",
  "🪟 Asked $1 to close, but the window is still open - it may be asking whether to save (a person needs to answer for it to close)."
 ],
 [
  "^고정한 답이 지금 판단 형식에 맞지 않습니다\\((.*?)\\) - 조건 수정 창에서 '다시 AI에게 질문'을 누르거나 다시 고정하세요$",
  "The locked-in answer doesn't fit the current decision format ($1) - press 'Ask the AI again' in the condition editor or lock it in again"
 ],
 [
  "^'(.*?)'은 배경 입력 모드인데 현재 '창 안에서' 창이 없습니다\\. 사이클 설정에서 ‘창 안에서’를 켜세요\\. 정지합니다\\.$",
  "'$1' is in background input mode, but there's no 'in window' window now. Turn on ‘in window’ in the cycle settings. Stopping."
 ],
 [
  "^비밀 입력 '(.*?)'과 같은 이름의 변수가 있습니다 — 변수는 파일·화면에 저장되는 값이라 비밀 입력을 저장할 수 없습니다$",
  "There's a variable with the same name as secret input '$1' - variables are saved in the file and on screen, so they can't hold a secret input"
 ],
 [
  "^(.*?)을\\(를\\) 지금 사용할 수 없습니다\\. 설정 → AI 연결 → '창 없이 질문'에서 켜고 설치·로그인 상태를 확인하세요\\.$",
  "$1 can't be used right now. Turn it on in Settings → AI connections → 'Ask without a window' and check that it's installed and signed in."
 ],
 [
  "^최근 ([\\d.,]+)번 모두 같은 답이었습니다\\. 항상 같다면 이 판단 대신 고정값을 입력하는 액션으로 변경하면 AI에게 요청하지 않습니다\\.$",
  "The last $1 answers were all the same. If it's always the same, replace this decision with an action that sets a fixed value so the AI isn't called."
 ],
 [
  "^'(.*?)'의 판단 '(.*?)'은\\(는\\) 최근 ([\\d.,]+)번 항상 같은 답이었습니다 - 조건 수정 창에서 📌 고정하면 AI에게 요청하지 않습니다\\.$",
  "The decision '$2' in '$1' gave the same answer the last $3 times - lock it in with 📌 in the condition editor so the AI isn't called."
 ],
 [
  "^로그인 뒤 다시 켜 둔 예약 '(.*?)'이\\(가\\) 지정한 시각을 기다리는 중입니다\\. ■ 정지\\(F10\\)로 정지한 뒤 시작하세요\\.$",
  "Schedule '$1', re-enabled after sign-in, is waiting for its set time. Stop it with ■ Stop (F10), then start."
 ],
 [
  "^'(.*?)'의 예약 시각이 이미 지났습니다 \\((.*?)\\) — 이 조건은 감지되지 않습니다\\. 날짜를 다시 정하거나 '매일'로 변경하세요$",
  "The scheduled time for '$1' has already passed ($2) - this condition won't trigger. Set the date again or change it to 'Daily'"
 ],
 [
  "^알 수 없는 조건 종류입니다: \"(.*?)\" \\(image/text/variable/time/signal/agent만 가능\\)$",
  "Unknown condition type: \"$1\" (only image/text/variable/time/signal/agent)"
 ],
 [
  "^'(.*?)'이\\(가\\) 같은 이유로 ([\\d.,]+)번 정지했습니다: (.*?) - 실패 카드의 🩹 복구 방법이나 ✏️ 직접 수정으로 수정해 보세요\\.$",
  "'$1' stopped $2 times for the same reason: $3 - try fixing it with 🩹 recovery or ✏️ edit on the failure card."
 ],
 [
  "^AI 판단 조건 '(.*?)'은\\(는\\) 백그라운드 감시에 사용할 수 없어 이 감시는 시작하지 않습니다 \\(전체 실행 ([\\d.,]+)번째 항목\\)$",
  "AI decision condition '$1' can't be used for a background watch, so this watch doesn't start (run plan item $2)"
 ],
 [
  "^(.*?)에 닫기를 요청했지만 창이 아직 열려 있습니다 — 저장 여부를 확인하는 중일 수 있습니다\\(사용자가 답해야 닫힙니다\\)\\.$",
  "Asked $1 to close, but the window is still open - it may be asking whether to save (a person needs to answer for it to close)."
 ],
 [
  "^대체 브라우저\\(RUNNIVE 브라우저\\)에서 확인 · 실제 실행은 (.*?)에서 — 그 브라우저 자체는 확인하지 않았습니다$",
  "Checked in a substitute browser (RUNNIVE browser) · the real run uses $1 - that browser itself wasn't checked"
 ],
 [
  "^변수 '(.*?)'은\\(는\\) 리허설이 건너뛴 액션이 채웁니다\\(현재 값: (.*?)\\)\\. 실제 실행에서 이 조건이 맞는다고 가정할까요\\?$",
  "Variable '$1' is filled in by an action skipped in rehearsal (current value: $2). Assume this condition matches in a real run?"
 ],
 [
  "^목록 변수와 항목 변수가 둘 다 '(.*?)'입니다 - 이 사이클을 두 번째로 실행할 때 목록에 마지막 항목만 저장되어 있습니다$",
  "The list variable and the item variable are both '$1' - the second time this cycle runs, only the last item is left in the list"
 ],
 [
  "^비밀 입력 '(.*?)'에는 기본값을 둘 수 없습니다 — 저장해 두고 사용할 값이면 \\$\\{비밀:이름\\}\\(🔐 보안 키 보관함\\)을 사용하세요$",
  "Secret input '$1' can't have a default value - for a value you keep and reuse, use ${비밀:name} (🔐 secrets)"
 ],
 [
  "^🔁 Windows 재시작 또는 업데이트 뒤 RUNNIVE\\((.*?)\\)를 다시 켰습니다\\. 예약·단축키는 그대로 실행됩니다\\.$",
  "🔁 Reopened RUNNIVE ($1) after a Windows restart or update. Schedules and shortcuts keep working."
 ],
 [
  "^'(.*?)': 비밀 입력\\((.*?)\\)은 붙여넣기·웹 입력값·프로그램 실행·명령에서만 추가합니다 - 이 칸에는 이름 그대로 둡니다$",
  "'$1': secret input ($2) only goes into paste, web input values, program runs and commands - in this field the name is left as is"
 ],
 [
  "^'(.*?)'의 성공 확인 조건 '(.*?)'은 AI 판단이라 재시도 확인에 사용할 수 없습니다 - 재시도 없이 한 번만 실행합니다$",
  "The success check condition '$2' for '$1' is an AI decision, so it can't be used to check retries - it runs once with no retry"
 ],
 [
  "^AI 판단 \"(.*?)\"의 출력 형식·판단 실행기·고정한 답은 Script v1으로 사용할 수 없습니다\\(v2로 저장하세요\\)\\.$",
  "The output format, decision sources and locked-in answer of AI decision \"$1\" can't be written in Script v1 (save as v2)."
 ],
 [
  "^'(.*?)' 사이클은 사용자 지정 순서로 실행되므로, 이렇게 변경하면 다른 액션이 실행됩니다\\. 스크립트 모드에서 그 사이클의 order=를 삭제한 뒤 다시 시도하세요\\.$",
  "The cycle '$1' runs in a custom order, so this change would make it run different actions. Remove order= from that cycle in Script mode, then try again."
 ],
 [
  "^align=(.*?) 형식이 올바르지 않아 창 정렬을 껐습니다\\(창 바인딩은 유지\\)\\. 형식: align=x,y,너비,높이$",
  "The align=$1 format isn't valid, so window alignment was turned off (the window binding stays). Format: align=x,y,width,height"
 ],
 [
  "^'(.*?)'의 판단 '(.*?)'은\\(는\\) 최근 ([\\d.,]+)번 항상 같은 답이었습니다 - 조건 수정 창에서 고정하면 AI에게 요청하지 않습니다\\.$",
  "The decision '$2' in '$1' gave the same answer the last $3 times - lock it in with in the condition editor so the AI isn't called."
 ],
 [
  "^'(.*?)': 비밀번호·API 키는 변수에 저장할 수 없습니다 \\(변수에 저장하면 매크로 파일과 화면에 그대로 표시됩니다\\)$",
  "'$1': passwords and API keys can't go into a variable (in a variable they would stay visible in the macro file and on screen)"
 ],
 [
  "^'(.*?)': Windows가 창을 앞으로 가져오는 것을 차단했습니다 \\(사용자가 다른 창을 사용하고 있을 때 일어납니다\\)$",
  "'$1': Windows blocked bringing the window to the front (it happens when the user is using another window)"
 ],
 [
  "^🎨 '(.*?)': (.*?) — 모양이 달라 찾지 못할 수 있습니다\\. 그 설정을 맞추거나 현재 화면에서 이미지를 다시 캡처하세요$",
  "🎨 '$1': $2 - it may not be found because it looks different. Match that setting or capture the image again on the current screen"
 ],
 [
  "^입력 이름 '(.*?)'은 '(.*?)'로 시작할 수 없습니다 — 그 형식은 🔐 보안 키 보관함 참조\\(\\$\\{비밀:이름\\}\\)입니다$",
  "Input name '$1' can't start with '$2' - that form is a 🔐 secrets reference (${비밀:name})"
 ],
 [
  "^비밀 입력 '(.*?)'에는 기본값을 둘 수 없습니다 — 저장해 두고 사용할 값이면 \\$\\{비밀:이름\\}\\( 보안 키 보관함\\)을 사용하세요$",
  "Secret input '$1' can't have a default value - for a value you keep and reuse, use ${비밀:name} ( secrets)"
 ],
 [
  "^⏰ '(.*?)' 예약 시각\\((.*?)\\)을 놓쳤습니다 — 그 시각부터 ([\\d.,]+)분 안에 확인하지 못했습니다\\. (.*?)\\.(.*?)$",
  "⏰ Missed the scheduled time for '$1' ($2) - it couldn't be checked within $3 minutes of that time. $4.$5"
 ],
 [
  "^🔁 목록 '(.*?)'은\\(는\\) (.*?) — 리허설에서는 한 회차만 표시하고, 실제 실행에서는 항목마다 한 회차씩 실행됩니다$",
  "🔁 The list '$1' is $2 - rehearsal shows only one pass, and a real run does one pass per item"
 ],
 [
  "^이 파일은 더 새로운 버전\\(형식 (.*?)\\)에서 저장됐습니다\\. 모르는 설정은 무시되며, 이대로 저장하면 사라집니다\\.$",
  "This file was saved by a newer version (format $1). Unknown settings are ignored and will be lost if you save it as is."
 ],
 [
  "^Windows 재시작 또는 업데이트 뒤 RUNNIVE\\((.*?)\\)를 다시 켰습니다\\. 예약·단축키는 그대로 실행됩니다\\.$",
  "Reopened RUNNIVE ($1) after a Windows restart or update. Schedules and shortcuts keep working."
 ],
 [
  "^📝 '(.*?)'의 찾을 텍스트가 공백뿐이라 건너뜁니다 - 모든 텍스트와 일치해 잘못된 위치를 클릭하게 됩니다$",
  "📝 The text to find for '$1' is only spaces, so it's skipped - as is, it would match any text and click the wrong spot"
 ],
 [
  "^'(.*?)' 예약 시각\\((.*?)\\)을 놓쳤습니다 — 그 시각부터 ([\\d.,]+)분 안에 확인하지 못했습니다\\. (.*?)\\.(.*?)$",
  "Missed the scheduled time for '$1' ($2) - it couldn't be checked within $3 minutes of that time. $4.$5"
 ],
 [
  "^조건 '(.*?)': 검색 영역이 찾을 창 '(.*?)' 밖에 있어 찾지 못한 것으로 봤습니다\\(창이 이동했을 수 있습니다\\)$",
  "Condition '$1': the search area is outside the window '$2', so it was treated as not found (the window may have moved)"
 ],
 [
  "^'(.*?)' 문자는 (.*?) 파일에 저장할 수 없어 파일을 변경하지 않았습니다\\. 파일을 메모장에서 열고 '다른 이름으로 저장'의 인코딩을 UTF-8로 선택해 저장한 뒤 다시 실행하세요\\.$",
  "'$1' can't be saved in a $2 file, so the file wasn't changed. Open the file in Notepad, use Save as with the encoding UTF-8, then run again."
 ],
 [
  "^'(.*?)' 문자는 (.*?) 파일에 저장할 수 없어 파일을 변경하지 않았습니다\\. 액션의 '파일 인코딩'에서 '자동' 또는 'UTF-16'을 선택하세요\\.$",
  "'$1' can't be saved in a $2 file, so the file wasn't changed. Choose 'Auto' or 'UTF-16' in the action's 'File encoding'."
 ],
 [
  "^덮어쓸 폴더에 읽기 전용 파일이 있어 이동하지 않았습니다: (.*)$",
  "Not moved, because the folder to overwrite contains a read-only file: $1"
 ],
 [
  "^복사는 끝났지만 원본을 모두 삭제하지 못했습니다\\(다른 프로그램이 열고 있을 수 있습니다\\)\\. 남아 있는 원본: (.*)$",
  "The copy finished, but the original couldn't be fully deleted (another program may have it open). Still there: $1"
 ],
 [
  "^이동에 실패했고, 목적지에 있던 파일의 이름도 되돌리지 못했습니다\\. 그 파일은 '(.*?)'에 있습니다\\. \\((.*)\\)$",
  "The move failed, and the file at the destination couldn't be renamed back. That file is at '$1'. ($2)"
 ],
 [
  "^'(.*?)': 작업은 끝났지만 이전 파일을 삭제하지 못해 '(.*?)'에 남아 있습니다$",
  "'$1': done, but the previous file couldn't be deleted and is still at '$2'"
 ],
 [
  "^명령 실행 '(.*?)'은\\(는\\) 여러 줄로 된 CMD 명령이라 실행되지 않습니다 — '실행 환경'에서 PowerShell을 선택하거나, 명령을 &&로 연결해 한 줄로 입력하세요$",
  "Command '$1' won't run because it is a multi-line CMD command - choose PowerShell in 'Run in', or join the commands with && on one line"
 ],
 [
  "^(.*?) 경로 '(.*?)'는 전체 경로가 아닙니다 - '바탕화면\\\\보고서'나 'C:\\\\작업\\\\보고서\\.xlsx'처럼 입력하세요$",
  "$1 path '$2' isn't a full path - write it like 'Desktop\\Report' or 'C:\\Work\\Report.xlsx'"
 ],
 [
  "^'(.*?)': (.*?) — 모양이 달라 찾지 못할 수 있습니다\\. 그 설정을 맞추거나 현재 화면에서 이미지를 다시 캡처하세요$",
  "'$1': $2 - it may not be found because it looks different. Match that setting or capture the image again on the current screen"
 ],
 [
  "^입력 이름 '(.*?)'은 '(.*?)'로 시작할 수 없습니다 — 그 형식은 보안 키 보관함 참조\\(\\$\\{비밀:이름\\}\\)입니다$",
  "Input name '$1' can't start with '$2' - that form is a secrets reference (${비밀:name})"
 ],
 [
  "^'(.*?)'이\\(가\\) 같은 이유로 ([\\d.,]+)번 정지했습니다: (.*?) - 실패 카드의 복구 방법이나 직접 수정으로 수정해 보세요\\.$",
  "'$1' stopped $2 times for the same reason: $3 - try fixing it with recovery or edit on the failure card."
 ],
 [
  "^📝 조건 '(.*?)'의 찾을 텍스트가 공백뿐이라 건너뜁니다 - 화면과 관계없이 항상 감지됩니다$",
  "📝 The text to find for condition '$1' is only spaces, so it's skipped - as is, it would always be detected regardless of the screen"
 ],
 [
  "^변수 '(.*?)'에 수식과 연산자 '(.*?)'가 함께 있어 수식을 사용합니다 \\(연산자를 사용하려면 수식 입력란을 비우세요\\): (.*?)$",
  "Variable '$1' has both a formula and the operator '$2', so the formula is used (clear the formula field to use the operator): $3"
 ],
 [
  "^목록 '(.*?)'은\\(는\\) (.*?) — 리허설에서는 한 회차만 표시하고, 실제 실행에서는 항목마다 한 회차씩 실행됩니다$",
  "The list '$1' is $2 - rehearsal shows only one pass, and a real run does one pass per item"
 ],
 [
  "^입력값으로 🔐 보안 키 보관함 참조\\((.*?)\\)를 만들 수 없습니다\\. 보안 키 보관함은 매크로에 직접 적힌 \\$\\{비밀:이름\\}으로만 사용할 수 있습니다\\.$",
  "An input can't create a 🔐 secret reference ($1). Only secrets written directly in the macro are used."
 ],
 [
  "^🎥 AI가 요청한 녹화를 종료했습니다\\((.*?)\\)\\. 마우스 옆 버튼\\(뒤로·앞으로\\)은 녹화할 수 없어 제외했습니다\\. 녹화한 내용은 아직 어느 매크로에도 저장되지 않았습니다\\.$",
  "🎥 Finished the recording the AI asked for ($1). The mouse side buttons (Back/Forward) can't be recorded, so they were left out. What was recorded isn't saved to any macro yet."
 ],
 [
  "^녹화를 마쳤습니다\\. 이벤트 (\\d+)개를 캡처했습니다\\. 마우스 옆 버튼\\(뒤로·앞으로\\)은 녹화할 수 없어 제외했습니다\\.$",
  "Recording finished. Captured $1 events. The mouse side buttons (Back/Forward) can't be recorded, so they were left out."
 ],
 [
  "^'창 안에서' 창 '(.*?)'이\\(가\\) 최소화돼 있어 좌표를 변환할 수 없습니다\\. 창을 연 뒤 다시 변환하세요\\.$",
  "The 'in window' window '$1' is minimized, so the positions can't be converted. Open the window and convert again."
 ],
 [
  "^🎥 AI가 요청한 녹화를 종료했습니다\\((.*?)\\)\\. 녹화한 내용은 아직 어느 매크로에도 저장되지 않았습니다\\.$",
  "🎥 Finished the recording the AI asked for ($1). What was recorded isn't saved to any macro yet."
 ],
 [
  "^⏰ 로그인 뒤 예약을 다시 켜 두었습니다: (.*?) — 지정한 시각까지 대기합니다\\. 정지하려면 (.*?) 또는 ■ 정지$",
  "⏰ Re-enabled the schedule after sign-in: $1 - waiting until the set time. To stop, press $2 or ■ Stop"
 ],
 [
  "^이 편집 뒤에 (.*?) 같은 부분을 변경했습니다\\. 그래도 (.*?)하면 그 변경 중 겹치는 부분도 함께 되돌립니다\\.$",
  "After this edit, $1 changed the same part. If you $2 anyway, the overlapping part of that change is reverted too."
 ],
 [
  "^(.*?)RUNNIVE 화면에서 사용자가 확인해야 시작할 수 있습니다\\. 사용자가 승인한 뒤 다시 시도하세요\\.$",
  "$1It can start only after the user confirms it on the RUNNIVE screen. Try again after the user approves."
 ],
 [
  "^⏸ 녹화를 잠시 정지했습니다\\. 지금 하는 동작은 기록되지 않습니다\\. \\(현재 ([\\d.,]+)개\\) — Pause로 재개$",
  "⏸ Paused recording. What you do now isn't recorded. ($1 so far) - Pause to resume"
 ],
 [
  "^'(.*?)': 비밀 입력은 변수에 저장할 수 없습니다 \\(변수에 저장하면 매크로 파일과 화면에 그대로 표시됩니다\\)$",
  "'$1': a secret input can't go into a variable (in a variable it would stay visible in the macro file and on screen)"
 ],
 [
  "^🖼 '(.*?)'은\\(는\\) 화면 배율 ([\\d.,]+)%에서 캡처한 이미지입니다 — 현재 화면\\(([\\d.,]+)%\\)에 맞춰 크기를 변경해 찾습니다$",
  "🖼 '$1' was captured at $2% display scale - it's resized to the current screen ($3%) to search"
 ],
 [
  "^sequence type은 arithmetic/geometric/custom 중 하나여야 합니다: (.*?)$",
  "The sequence type must be arithmetic/geometric/custom: $1"
 ],
 [
  "^after_seq는 resume/stop/restart/break_cycle 중 하나여야 합니다: (.*?)$",
  "after_seq must be resume/stop/restart/break_cycle: $1"
 ],
 [
  "^⏰ (.*?)마다 실행하도록 맞췄습니다\\. ▶ 시작을 눌러 켜 두세요\\(RUNNIVE가 켜져 있어야 합니다\\)\\.$",
  "⏰ Set to run every $1. Press ▶ Start to turn it on (RUNNIVE needs to be open)."
 ],
 [
  "^'(.*?)'의 찾을 텍스트가 공백뿐이라 건너뜁니다 - 모든 텍스트와 일치해 잘못된 위치를 클릭하게 됩니다$",
  "The text to find for '$1' is only spaces, so it's skipped - as is, it would match any text and click the wrong spot"
 ],
 [
  "^'(.*?)': 같은 대상이 ([\\d.,]+)곳에 있어 가장 잘 맞는 하나를 눌렀습니다 - 검색 범위를 정하면 확실해집니다$",
  "'$1': the same target is in $2 places, so the best match was clicked - setting a search area makes it certain"
 ],
 [
  "^— (.*?)\\. 사용자 등 다른 실행기를 함께 지정하거나, 판단에서 '풀릴 때까지 대기한 뒤 다시 질문'을 켜세요$",
  "- $1. Add another source such as a person, or turn on 'Wait until it resets and ask again' in the decision"
 ],
 [
  "^조건 '(.*?)'이\\(가\\) 반복 안에서 화면 전체를 텍스트로 읽습니다 — 검색 영역을 정하면 훨씬 빨라집니다$",
  "Condition '$1' reads text from the whole screen inside a repeat - setting a search area makes it much faster"
 ],
 [
  "^액션 '(.*?)'이\\(가\\) 반복 안에서 화면 전체를 텍스트로 읽습니다 — 검색 영역을 정하면 훨씬 빨라집니다$",
  "Action '$1' reads text from the whole screen inside a repeat - setting a search area makes it much faster"
 ],
 [
  "^(.*?)이\\(가\\) 너무 깁니다\\(([\\d.,]+)자, 한도 ([\\d.,]+)자\\)\\. 사용자가 읽고 판단할 수 있는 길이로 줄여서 다시 제출하세요\\.$",
  "$1 is too long ($2 chars, limit $3). Shorten it to something a person can read and decide on, then submit again."
 ],
 [
  "^\\$\\{(.*?)\\} \\(초기값: (.*?)\\)$",
  "${$1} (initial value: $2)"
 ],
 [
  "^사용자 승인 대기 중인 실행 요청이 이미 ([\\d.,]+)개입니다\\. 사용자가 먼저 처리한 뒤에 다시 요청하세요\\.$",
  "$1 run requests are already waiting for approval. Ask again after the user handles them."
 ],
 [
  "^사용자 승인 대기 중인 저장 요청이 이미 ([\\d.,]+)개입니다\\. 사용자가 먼저 처리한 뒤에 다시 요청하세요\\.$",
  "$1 save requests are already waiting for the user's approval. Ask again after the user handles them."
 ],
 [
  "^로그인 뒤 예약을 다시 켜 두었습니다: (.*?) — 지정한 시각까지 대기합니다\\. 정지하려면 (.*?) 또는 ■ 정지$",
  "Re-enabled the schedule after sign-in: $1 - waiting until the set time. To stop, press $2 or ■ Stop"
 ],
 [
  "^'(.*?)'는 알 수 없는 키 이름입니다\\. 예: enter, tab, esc, f5, a, ctrl\\+s$",
  "'$1' is an unknown key name. E.g. enter, tab, esc, f5, a, ctrl+s"
 ],
 [
  "^조건 '(.*?)'의 찾을 텍스트가 공백뿐이라 건너뜁니다 - 화면과 관계없이 항상 감지됩니다$",
  "The text to find for condition '$1' is only spaces, so it's skipped - as is, it would always be detected regardless of the screen"
 ],
 [
  "^녹화를 잠시 정지했습니다\\. 지금 하는 동작은 기록되지 않습니다\\. \\(현재 ([\\d.,]+)개\\) — Pause로 재개$",
  "Paused recording. What you do now isn't recorded. ($1 so far) - Pause to resume"
 ],
 [
  "^⚠️ 변수 '(.*?)' 값이 ([\\d.,]+)분 동안 줄거나 오르지 않았습니다 \\(현재 값: (.*?)\\)\\. 매크로가 정지했을 수 있습니다\\.$",
  "⚠️ The value of variable '$1' hasn't gone up or down for $2 minutes (current value: $3). The macro may be stuck."
 ],
 [
  "^⚠️ 변수 '(.*?)' 값이 ([\\d.,]+)분 동안 줄지 않았습니다 \\(현재 값: (.*?)\\)\\. 매크로가 정지했을 수 있습니다\\.$",
  "⚠️ The value of variable '$1' hasn't gone down for $2 minutes (current value: $3). The macro may be stuck."
 ],
 [
  "^⚠️ 변수 '(.*?)' 값이 ([\\d.,]+)분 동안 오르지 않았습니다 \\(현재 값: (.*?)\\)\\. 매크로가 정지했을 수 있습니다\\.$",
  "⚠️ The value of variable '$1' hasn't gone up for $2 minutes (current value: $3). The macro may be stuck."
 ],
 [
  "^'(.*?)': '(.*?)'을\\(를\\) 찾지 못했습니다 - 프로그램 이름은 확장자까지 입력해야 합니다\\(예: (.*?)\\.exe\\)$",
  "'$1': '$2' wasn't found - write the program name with its extension (e.g. $3.exe)"
 ],
 [
  "^(.*?)의 (.*?)… 내용이 올바른 형식이 아닙니다\\(객체가 아님\\)\\. (.*?)… 부분만 삭제하면 보이는 값으로 읽습니다\\.$",
  "The $2… content of $1 isn't in the right shape (not an object). Deleting only the $3… part reads the visible values."
 ],
 [
  "^입력값으로 보안 키 보관함 참조\\((.*?)\\)를 만들 수 없습니다\\. 보안 키 보관함은 매크로에 직접 적힌 \\$\\{비밀:이름\\}으로만 사용할 수 있습니다\\.$",
  "An input can't create a secret reference ($1). Only secrets written directly in the macro are used."
 ],
 [
  "^AI가 요청한 녹화를 종료했습니다\\((.*?)\\)\\. 녹화한 내용은 아직 어느 매크로에도 저장되지 않았습니다\\.$",
  "Finished the recording the AI asked for ($1). What was recorded isn't saved to any macro yet."
 ],
 [
  "^(.*?)마다 실행하도록 맞췄습니다\\. ▶ 시작을 눌러 켜 두세요\\(RUNNIVE가 켜져 있어야 합니다\\)\\.$",
  "Set to run every $1. Press ▶ Start to turn it on (RUNNIVE needs to be open)."
 ],
 [
  "^⚠️ 자동 저장에 실패하고 있습니다 \\((.*?)\\) — 지금 '💾 매크로 저장'으로 직접 저장해두세요\\.$",
  "⚠️ Autosave keeps failing ($1) - save it yourself now with '💾 Save macro'."
 ],
 [
  "^조건 '(.*?)'의 종류 '(.*?)'을\\(를\\) 알 수 없어 계속 '찾지 못함'으로 둡니다 \\(사용할 수 있는 값: (.*?)\\)$",
  "The type '$2' of condition '$1' is unknown, so it stays 'not found' (allowed values: $3)"
 ],
 [
  "^예 = 지정한 시각이 됐다고 가정하고 다음으로 진행합니다 · 아니오 = 아직 지정한 시각이 아니라고 가정합니다\\.(.*?)$",
  "Yes = act as if that time has come and go on · No = act as if it's not that time yet.$1"
 ],
 [
  "^'(.*?)'은\\(는\\) 화면 배율 ([\\d.,]+)%에서 캡처한 이미지입니다 — 현재 화면\\(([\\d.,]+)%\\)에 맞춰 크기를 변경해 찾습니다$",
  "'$1' was captured at $2% display scale - it's resized to the current screen ($3%) to search"
 ],
 [
  "^order는 실행할 액션 번호를 -로 이은 것이어야 합니다\\(예: order=\"3-1-2\"\\): (.*?)$",
  "order must be action numbers joined with - (e.g. order=\"3-1-2\"): $1"
 ],
 [
  "^변수 조작에는 var_expr= 또는 var_op=, var_val=가 필요합니다\\(누락: (.*?)\\)\\.$",
  "A variable action needs var_expr=, or var_op= and var_val= (missing: $1)."
 ],
 [
  "^사이클 '(.*?)'이\\(가\\) 전체 실행 순서\\(sequence\\)에 없습니다 — 이대로면 실행되지 않습니다$",
  "Cycle '$1' isn't in the run plan (sequence) - as is, it won't run"
 ],
 [
  "^입력 '(.*?)'의 type은 text/number/boolean/secret 중 하나여야 합니다: (.*?)$",
  "The type of input '$1' must be text/number/boolean/secret: $2"
 ],
 [
  "^([\\d.,]+)초 뒤 '(.*?)' 예약을 다시 켜 둡니다\\. 취소하려면 RUNNIVE 창에서 \\[이번엔 켜지 않기\\]\\.$",
  "Schedule '$2' will be re-enabled in $1 seconds. To skip, press [Don't enable this time] in the RUNNIVE window."
 ],
 [
  "^목록 변수와 번호 변수가 둘 다 '(.*?)'입니다 - 이 사이클을 두 번째로 실행할 때 목록을 잃습니다$",
  "The list variable and the number variable are both '$1' - the list is lost the second time this cycle runs"
 ],
 [
  "^오류가 발생해 정지했습니다 \\((.*?)\\)\\. 어느 액션에서 정지했는지는 홈 화면의 실패 요약에 있습니다\\.$",
  "Stopped because of an error ($1). The failure summary on Home shows which action it stopped at."
 ],
 [
  "^(.*?) browser는 port, tab, selector 대신 by와 target을 사용합니다\\.$",
  "The $1 browser uses by and target instead of port, tab and selector."
 ],
 [
  "^\"(.*?)\": look=는 dark/light, hc, text125 같은 값을 쉼표로 구분해 입력합니다: (.*?)$",
  "\"$1\": look= takes values like dark/light, hc, text125 separated by commas: $2"
 ],
 [
  "^작업 목록의 \"(.*?)\" 액션이 없습니다\\(맨 위 action 선언이나 사이클에서 먼저 정의하세요\\)\\.(.*?)$",
  "The task list's action \"$1\" doesn't exist (define it first with a top-level action declaration or in a cycle).$2"
 ],
 [
  "^사이클 '(.*?)'의 ([\\d.,]+)곳이 \\*\\*삭제된 액션\\*\\*과 연결되어 있습니다 — 실행하면 알림 없이 건너뜁니다$",
  "$2 places in cycle '$1' point to **deleted actions** - when running, those spots are silently skipped"
 ],
 [
  "^조건 '([^']*)' 대기$",
  "Wait for condition '$!1'"
 ],
 [
  "^변수 '(.*?)' 변경$",
  "change variable '$1'"
 ],
 [
  "^(⏰ )?'(.*?)'을\\(를\\) 완료했습니다\\.$",
  "$1Finished '$2'."
 ],
 [
  "^(⏰ )?'(.*?)'을\\(를\\) 완료하지 못했습니다 — (.*?)$",
  "$1Couldn't finish '$2' - $3"
 ],
 [
  "^(⏰ )?'(.*?)'을\\(를\\) 정지했습니다\\.$",
  "$1Stopped '$2'."
 ],
 [
  "^예약 목록을 저장하지 못했습니다: (.*?)$",
  "Couldn't save the schedule list: $1"
 ],
 [
  "^보안 키 보관함 파일을 저장하지 못했습니다\\. 저장된 보안 키는 그대로입니다: (.*?)$",
  "Couldn't save the secrets file. Your saved secrets are unchanged: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) RUNNIVE가 사용하는 파일 이름입니다\\. 다른 이름을 입력하세요\\.$",
  "'$1' is a file name RUNNIVE uses. Enter a different name."
 ],
 [
  "^'(.*?)'은\\(는\\) UTF-8 텍스트가 아니라 읽을 수 없습니다\\. 메모장에서 인코딩을 UTF-8로 선택해 다시 저장하세요\\.$",
  "'$1' isn't UTF-8 text, so it can't be read. Save it again in Notepad with the encoding set to UTF-8."
 ],
 [
  "^⏰ 예약 프롬프트 ([\\d.,]+)개 - 꺼진 채로 가져왔습니다\\. AI 이어가기 탭에서 대상 창과 전송할 프롬프트를 확인한 뒤 켜기를 누르세요\\.$",
  "⏰ $1 scheduled prompts - imported turned off. On the Hand off to AI tab, check the target window and the text to send, then click Turn on."
 ],
 [
  "^🕊 '(.*?)' 감시를 잠시 정지합니다 - 다른 실행이 끝나면 자동으로 계속합니다\\.$",
  "🕊 The '$1' watch is stepping aside for another run - it resumes on its own when that run ends."
 ],
 [
  "^📰 '([\\s\\S]*?)'을\\(를\\) 만든 뒤 RUNNIVE 규칙이 변경된 것이 있습니다\\(한 번만 알립니다\\):\n([\\s\\S]*?)$",
  "📰 Some RUNNIVE rules changed after '$1' was made (shown only once):\n$2"
 ],
 [
  "^변수 '(.*?)' 값이 ([\\d.,]+)분 동안 줄거나 오르지 않았습니다 \\(현재 값: (.*?)\\)\\. 매크로가 정지했을 수 있습니다\\.$",
  "The value of variable '$1' hasn't gone up or down for $2 minutes (current value: $3). The macro may be stuck."
 ],
 [
  "^변수 '(.*?)' 값이 ([\\d.,]+)분 동안 줄지 않았습니다 \\(현재 값: (.*?)\\)\\. 매크로가 정지했을 수 있습니다\\.$",
  "The value of variable '$1' hasn't gone down for $2 minutes (current value: $3). The macro may be stuck."
 ],
 [
  "^변수 '(.*?)' 값이 ([\\d.,]+)분 동안 오르지 않았습니다 \\(현재 값: (.*?)\\)\\. 매크로가 정지했을 수 있습니다\\.$",
  "The value of variable '$1' hasn't gone up for $2 minutes (current value: $3). The macro may be stuck."
 ],
 [
  "^'(.*?)'의 '(.*?)' 동작은 저장할 결과가 없어 변수 '(.*?)'은 그대로 둡니다 \\(결과가 나오는 동작: (.*?)\\)$",
  "The '$2' action of '$1' has no result to store, so variable '$3' is left as is (actions that give a result: $4)"
 ],
 [
  "^'(.*?)'의 '(.*?)' 작업은 저장할 결과가 없어 변수 '(.*?)'은 그대로 둡니다 \\(결과가 나오는 작업: (.*?)\\)$",
  "The '$2' task of '$1' has no result to store, so variable '$3' is left as is (tasks that give a result: $4)"
 ],
 [
  "^trigger_mode는 always/appear/disappear 중 하나여야 합니다: (.*?)$",
  "trigger_mode must be always, appear or disappear: $1"
 ],
 [
  "^액션 \"(.*?)\"에 (.*?) 표시가 없어 그 설정을 껐습니다\\((.*?)\\)\\. 원래대로 두려면 줄 끝에 (.*?)를 입력하세요\\.$",
  "Action \"$1\" has no $2 mark, so that setting was turned off ($3). To keep it as before, write $4 at the end of the line."
 ],
 [
  "^입력 '(.*?)'을\\(를\\) 아무 데서도 사용하지 않습니다 — 실행할 때마다 입력받기만 하고 사용되지 않습니다$",
  "Input '$1' isn't used anywhere - it's asked for every run but never used"
 ],
 [
  "^액션 '(.*?)'이\\(가\\) 반복 안에서 화면 전체를 검색합니다 — 읽을 영역을 정하면 훨씬 빨라집니다$",
  "Action '$1' scans the whole screen inside a repeat - setting an area to read makes it much faster"
 ],
 [
  "^🌐 켜는 명령이 든 웹 서버 ([\\d.,]+)개 - ▶ 전에 🌐 브라우저 패널에서 명령을 확인하세요\\.$",
  "🌐 $1 web servers with start commands - check the commands in the 🌐 browser panel before ▶."
 ],
 [
  "^([\\d.,]+)번을 비롯해 사용할 수 있는 포트를 찾지 못했습니다\\.\n\nPC를 다시 시작한 뒤 열어 주세요\\.$",
  "Couldn't find a usable port, starting with $1.\n\nRestart the PC, then open it."
 ],
 [
  "^(.*?)은\\(는\\) Script v2 문법입니다 — 문서 첫 줄에 `version 2`를 입력하세요\\.$",
  "$1 is Script v2 syntax - write `version 2` on the first line of the document."
 ],
 [
  "^(.*?) '(.*?)'의 반복 횟수가 1보다 작아\\((.*?)\\) 한 번도 실행되지 않습니다 — 1 이상으로 입력하세요$",
  "The repeat count of $1 '$2' is less than 1 ($3), so it never runs - enter 1 or more"
 ],
 [
  "^예약 프롬프트 ([\\d.,]+)개 - 꺼진 채로 가져왔습니다\\. AI 이어가기 탭에서 대상 창과 전송할 프롬프트를 확인한 뒤 켜기를 누르세요\\.$",
  "$1 scheduled prompts - imported turned off. On the Hand off to AI tab, check the target window and the text to send, then click Turn on."
 ],
 [
  "^모델 '(.*?)'이\\(가\\) 없습니다\\. 명령 프롬프트에서 `ollama pull (.*?)`을 실행하세요\\.$",
  "Model '$1' isn't there. Run `ollama pull $2` in a command prompt."
 ],
 [
  "^(.*?) 예약을 (.*?) 지나서 확인했습니다 \\(앱이 꺼져 있었거나 PC가 절전 모드였을 수 있습니다\\)\\.$",
  "Schedule $1 was noticed $2 late (the app was probably closed or the PC was asleep)."
 ],
 [
  "^(.*?)는 실행에 쓰일 수 있는 값이라 meta에 둘 수 없습니다 — 본문 문법으로 입력하세요\\.$",
  "$1 is a value that can be used when running, so it can't be in meta - write it in body syntax."
 ],
 [
  "^\"(.*?)\": scan=은 during=과 같이 사용해야 의미가 있습니다\\(계속 찾을 때의 간격\\)\\.$",
  "\"$1\": scan= only makes sense together with during= (the interval while searching repeatedly)."
 ],
 [
  "^\"(.*?)\" 조건이 정의되어 있지 않습니다\\(먼저 condition \"(.*?)\" \\.\\.\\.을 선언하세요\\)\\.(.*?)$",
  "Condition \"$1\" isn't defined (declare condition \"$2\" ... first).$3"
 ],
 [
  "^고정한 답\\(fixed=\\) '(.*?)'이\\(가\\) 텍스트 그대로 적힌 후보\\(options\\)에 없습니다\\.$",
  "The locked-in answer (fixed=) '$1' isn't among the options written out as text."
 ],
 [
  "^텍스트 조건 \"(.*?)\"에 위치 인자 문자열과 texts \\[\\.\\.\\.\\]를 동시에 사용할 수 없습니다\\.$",
  "Text condition \"$1\" can't use a positional text and texts [...] at the same time."
 ],
 [
  "^'(.*?)'을\\(를\\) 풀 수 없습니다\\. 다른 Windows 계정에서 저장된 값일 수 있습니다\\.$",
  "Can't unlock '$1'. It may have been saved under another Windows account."
 ],
 [
  "^🤖 창 없이 질문하는 AI 판단\\((.*?)\\) - 끈 채로 가져오고 실행 파일 경로는 비웠습니다\\.$",
  "🤖 AI decisions asked without a window ($1) - imported turned off, with the program path cleared."
 ],
 [
  "^💳 (.*?) 사용 한도 - (.*?)까지 이 AI를 건너뛰고 다음 실행기\\(사용자 등\\)에게 질문합니다\\.$",
  "💳 $1 usage limit - until $2, this one is skipped and the next one (a person, etc.) is asked."
 ],
 [
  "^캡처 영역이 화면 밖입니다: \\((.*?), (.*?)\\)-\\((.*?), (.*?)\\)\\. 현재 화면은 \\((.*?), (.*?)\\)-\\((.*?), (.*?)\\)입니다\\.$",
  "The capture area is off screen: ($1, $2)-($3, $4). The screen now is ($5, $6)-($7, $8)."
 ],
 [
  "^🖼 '(.*?)'이\\(가\\) 화면을 볼 수 있게 했습니다\\(⚙️ AI 연결에서 끌 수 있습니다\\)\\.$",
  "🖼 Allowed '$1' to view the screen (you can turn it off in ⚙️ AI connections)."
 ],
 [
  "^'(.*?)' 감시를 잠시 정지합니다 - 다른 실행이 끝나면 자동으로 계속합니다\\.$",
  "The '$1' watch is stepping aside for another run - it resumes on its own when that run ends."
 ],
 [
  "^🎹 단축키로 시작한 '(.*?)'이\\(가\\) 실행 중입니다\\. ■ 정지\\((.*?)\\)로 정지한 뒤 시작하세요\\.$",
  "'$1', started with a shortcut, is running. Stop it with ■ Stop ($2), then start."
 ],
 [
  "^자동 저장에 실패하고 있습니다 \\((.*?)\\) — 지금 ' 매크로 저장'으로 직접 저장해두세요\\.$",
  "Autosave keeps failing ($1) - save it yourself now with ' Save macro'."
 ],
 [
  "^✍️ AI가 요청한 '(.*?)' 저장을 승인해 저장했습니다\\(직전 모습은 🕘 버전에 남음\\)\\.$",
  "✍️ Approved and saved the AI's request to save '$1' (the previous state stays in 🕘 versions)."
 ],
 [
  "^⚠️ 답한 뒤 RUNNIVE 창을 내리지 못했습니다\\((.*?)\\)\\. 다음 입력 전에 확인합니다\\.$",
  "⚠️ Couldn't minimize the RUNNIVE window after answering ($1). It'll be checked before the next input."
 ],
 [
  "^'(.*?)'은\\(는\\) 요일이 아닙니다 \\(월~일, mon~sun, 0=월~6=일, 평일, 주말\\)$",
  "'$1' isn't a day (Mon-Sun, mon-sun, 0=Mon-6=Sun, weekdays, weekend)"
 ],
 [
  "^변수 '(.*?)'은\\(는\\) 텍스트라서 '(.*?)' 비교를 할 수 없습니다 \\(같다/다르다/포함만 됩니다\\)$",
  "Variable '$1' is text, so it can't use the '$2' comparison (only equals / not equals / contains)"
 ],
 [
  "^'(.*?)'을\\(를\\) 만든 뒤 RUNNIVE 규칙이 변경된 것이 있습니다\\(한 번만 알립니다\\): (.*?)$",
  "Some RUNNIVE rules changed after '$1' was made (shown only once): $2"
 ],
 [
  "^📨 신호 조건의 기대 상태 '(.*?)'를 알 수 없어 '(.*?)'로 처리합니다 \\(사용할 수 있는 값: (.*?)\\)$",
  "📨 The expected status '$1' of the signal condition is unknown, so it's treated as '$2' (allowed values: $3)"
 ],
 [
  "^🖼 AI 연결 '(.*?)'이\\(가\\) 화면을 보려고 합니다 - 앱에서 승인할지 선택해 주세요\\.$",
  "🖼 AI connection '$1' wants to see the screen - choose whether to allow it in the app."
 ],
 [
  "^키보드 액션을 만들었습니다\\(사이클에 추가하지 않음\\): (.*?) — 계속 누르거나 완료시 ESC$",
  "Made a keyboard action (not added to a cycle): $1 - keep pressing or press ESC when done"
 ],
 [
  "^⏰ '(.*?)' 예약을 다시 켜지 않았습니다 - (.*?)\\. 열어서 ▶ 매크로 시작으로 켜 두세요\\.$",
  "⏰ Schedule '$1' wasn't re-enabled - $2. Open it and turn it on with ▶ Start macro."
 ],
 [
  "^'창 안에서' 창 '(.*?)'을\\(를\\) 찾을 수 없습니다\\. 대상 프로그램을 먼저 열어주세요\\.$",
  "The 'in window' window '$1' can't be found. Open the target program first."
 ],
 [
  "^🧰 AI에게 표시할 도구: (.*?) - AI 앱\\(Claude 등\\)을 다시 켜면 적용됩니다\\.$",
  "🧰 Tools the AI can see: $1 - takes effect when you restart the AI app (Claude, etc.)."
 ],
 [
  "^AI가 처음 가는 사이트\\((.*?)\\)입니다\\. RUNNIVE 앱 화면에서 먼저 승인해 주세요\\.$",
  "This is a site the AI hasn't visited before ($1). Approve it first on the RUNNIVE app screen."
 ],
 [
  "^조건 '(.*?)': 찾을 창 '(.*?)'이\\(가\\) 없거나 최소화된 동안에는 찾지 못한 것으로 봤습니다$",
  "Condition '$1': treated as not found while the window '$2' was missing or minimized"
 ],
 [
  "^🧮 AI 질문 상한\\((.*?)\\)에 도달했는데 확인할 사용자가 없어, AI에게 더 질문하지 않습니다\\.$",
  "🧮 Reached the AI question limit ($1) but there's no person to ask, so the AI isn't asked any more."
 ],
 [
  "^(.*?)는 resume/stop/restart/break_cycle 중 하나여야 합니다: (.*?)$",
  "$1 must be resume/stop/restart/break_cycle: $2"
 ],
 [
  "^변경된 줄이 ([\\d.,]+)줄 더 있습니다\\(전부 보려면 적용하지 말고 작업을 열어 확인하세요\\)$",
  "… $1 more changed lines (to see them all, don't apply - open the macro and check)"
 ],
 [
  "^🔴 녹화를 종료했습니다\\((.*?)\\)\\. 녹화한 동작은 미리보기에서 추가하거나 버릴 수 있습니다\\.$",
  "🔴 Recording finished ($1). Add or discard the recorded actions in the preview."
 ],
 [
  "^'(.*?)'의 단축키\\((.*?)\\)에 '(.*?)'가 들어 있어, 그 매크로 키를 누르면 정지가 일어납니다\\.$",
  "The shortcut for '$1' ($2) contains '$3', so pressing that macro's key stops the run."
 ],
 [
  "^🤖 AI 기록에서 (.*?)를 열린 매크로에 추가했습니다\\. 💾 매크로 저장을 눌러야 파일에 저장됩니다\\.$",
  "🤖 Added $1 from the AI record to the open macro. 💾 Save to keep it in the file."
 ],
 [
  "^⬇️ 새 버전을 받습니다\\((.*?)\\)\\. 설치하는 동안 RUNNIVE가 종료된 뒤 다시 시작됩니다\\.$",
  "⬇️ Getting the new version ($1). Once installed, RUNNIVE closes briefly and starts again."
 ],
 [
  "^([\\s\\S]*?)\n\n지금 위 두 가지를 정리할까요\\?\n\\[예\\] 정리하고 닫기   \\[아니요\\] 닫기$",
  "$1\n\nClean up the two items above now?\n[Yes] Clean up and close   [No] Just close"
 ],
 [
  "^⏰ '(.*?)' 예약 시각\\((.*?)\\)을 ([\\d.,]+)초 늦게 확인했습니다 — (.*?)$",
  "⏰ Caught the scheduled time for '$1' ($2) $3 seconds late. $4"
 ],
 [
  "^클릭할 위치 \\((.*?), (.*?)\\)를 연결된 창 '(.*?)'이 아니라 '(.*?)'이\\(가\\) 가리고 있어 정지했습니다$",
  "Stopped because '$4' is covering the click spot ($1, $2) instead of the bound window '$3'"
 ],
 [
  "^'(.*?)': '(.*?)' 일부를 종료하지 못했습니다 \\(([\\d.,]+)개 - 관리자 권한이 필요할 수 있습니다\\)$",
  "'$1': couldn't end some of '$2' ($3 - admin rights may be needed)"
 ],
 [
  "^트리거 동작 '(.*?)'을\\(를\\) 알 수 없어 무시하고 계속 진행합니다 \\(사용할 수 있는 값: (.*?)\\)$",
  "Trigger action '$1' is unknown, so it just keeps going (allowed values: $2)"
 ],
 [
  "^🔁 '(.*?)' 변수가 없어 반복할 목록을 읽지 못했습니다 — 이 사이클을 건너뜁니다\\.$",
  "🔁 Variable '$1' doesn't exist, so the list to repeat over couldn't be read - skipping this cycle."
 ],
 [
  "^스크롤 amount는 1 이상이어야 합니다\\(방향은 up/down으로 정합니다\\): (.*?)$",
  "The scroll amount must be 1 or more (the direction is set by up/down): $1"
 ],
 [
  "^input_schema\\.(.*?)\\.required는 true 또는 false여야 합니다\\.$",
  "input_schema.$1.required must be true or false."
 ],
 [
  "^창 없이 질문하는 AI 판단\\((.*?)\\) - 끈 채로 가져오고 실행 파일 경로는 비웠습니다\\.$",
  "AI decisions asked without a window ($1) - imported turned off, with the program path cleared."
 ],
 [
  "^(.*?) 사용 한도 - (.*?)까지 이 AI를 건너뛰고 다음 실행기\\(사용자 등\\)에게 질문합니다\\.$",
  "$1 usage limit - until $2, this one is skipped and the next one (a person, etc.) is asked."
 ],
 [
  "^페이지에 ([\\d.,]+)개 있지만 보이지 않습니다 — 숨겨져 있거나 아직 펼쳐지지 않았습니다\\.$",
  "There are $1 on the page, but none is visible - they're hidden or not expanded yet."
 ],
 [
  "^드래그 시작점: \\((.*?), (.*?)\\) — 드래그를 끝낼 위치로 마우스를 이동한 후 F8을 누르세요 \\(취소: ESC\\)$",
  "Drag start: ($1, $2) - move to the end point and press F8 (cancel: ESC)"
 ],
 [
  "^'(.*?)' 예약을 다시 켜지 않았습니다 - (.*?)\\. 열어서 ▶ 매크로 시작으로 켜 두세요\\.$",
  "Schedule '$1' wasn't re-enabled - $2. Open it and turn it on with ▶ Start macro."
 ],
 [
  "^단축키로 시작한 '(.*?)'이\\(가\\) 실행 중입니다\\. ■ 정지\\((.*?)\\)로 정지한 뒤 시작하세요\\.$",
  "'$1', started with a shortcut, is running. Stop it with ■ Stop ($2), then start."
 ],
 [
  "^'창 안에서' 창 '(.*?)'을\\(를\\) 찾을 수 없습니다\\. 대상 프로그램을 먼저 여세요\\.$",
  "The 'in window' window '$1' can't be found. Open the target program first."
 ],
 [
  "^답한 뒤 RUNNIVE 창을 내리지 못했습니다\\((.*?)\\)\\. 다음 입력 전에 확인합니다\\.$",
  "Couldn't minimize the RUNNIVE window after answering ($1). It'll be checked before the next input."
 ],
 [
  "^신호 조건의 기대 상태 '(.*?)'를 알 수 없어 '(.*?)'로 처리합니다 \\(사용할 수 있는 값: (.*?)\\)$",
  "The expected status '$1' of the signal condition is unknown, so it's treated as '$2' (allowed values: $3)"
 ],
 [
  "^⏳ ‘(.*?)’ 창이 표시될 때까지 대기 \\(최대 ([\\d.,]+)초\\) — (.*?) \\(리허설은 대기하지 않습니다\\)$",
  "⏳ Waits for the ‘$1’ window to open (up to $2s) - $3 (rehearsal doesn't wait)"
 ],
 [
  "^(.*?) 값은 \"1\\.5s\"처럼 s로 끝나야 합니다\\(v2에서는 ms·m·h도 됩니다\\): (.*?)$",
  "The $1 value must end with s, like \"1.5s\" (v2 also allows ms, m, h): $2"
 ],
 [
  "^이미지 조건 \"(.*?)\"에 images \\[\\.\\.\\.\\]와 ref=를 동시에 사용할 수 없습니다\\.$",
  "Image condition \"$1\" can't use images [...] and ref= at the same time."
 ],
 [
  "^\"(.*?)\" 사이클이 정의되어 있지 않습니다\\(먼저 cycle \"(.*?)\": 블록을 만드세요\\)\\.(.*?)$",
  "Cycle \"$1\" isn't defined (make a cycle \"$2\": block first).$3"
 ],
 [
  "^액션 '(.*?)'이\\(가\\) 어디에서도 사용되지 않습니다\\(사이클 액션·트리거 어디에도 없음\\)$",
  "Action '$1' isn't used anywhere (not in any cycle action or trigger)"
 ],
 [
  "^매크로 메타데이터 저장과 원문 복구가 모두 실패했습니다: (.*?) \\(복구 오류: (.*?)\\)$",
  "Saving the workflow metadata and restoring the original both failed: $1 (restore error: $2)"
 ],
 [
  "^input_schema\\.(.*?)\\.default는 enum 허용값 중 하나여야 합니다\\.$",
  "input_schema.$1.default must be one of the enum values."
 ],
 [
  "^로그인·사이트 세션 정보를 삭제하지 못했습니다\\(다음에 켤 때 다시 삭제합니다\\): (.*?)$",
  "Couldn't clear sign-in and site session data (it will be cleared next time it starts): $1"
 ],
 [
  "^🔔 원격 알림의 받는 곳\\((.*?)\\) - 비웠습니다\\. 내 주소·토큰을 다시 추가하세요\\.$",
  "🔔 Remote notification recipient ($1) - cleared. Enter your address and token again."
 ],
 [
  "^켜는 명령이 든 웹 서버 ([\\d.,]+)개 - ▶ 전에 브라우저 패널에서 명령을 확인하세요\\.$",
  "$1 web servers with start commands - check the commands in the browser panel before ▶."
 ],
 [
  "^⏰ '(.*?)' 예약 시각\\((.*?)\\)은 오늘 서머타임 전환으로 없는 시각이라 지금 전송합니다\\.$",
  "⏰ The time for schedule '$1' ($2) doesn't exist today because of the daylight saving change, so it's sent now."
 ],
 [
  "^⏰ '(.*?)'을\\(를\\) 전송하지 않았습니다 — ([\\d.,]+)분 동안 전송할 수 없었습니다\\(이유: (.*?)\\)\\.$",
  "⏰ '$1' wasn't sent - it couldn't be sent for $2 minutes (reason: $3)."
 ],
 [
  "^⏰ '(.*?)'을\\(를\\) 아직 전송하지 못했습니다 — (.*?)\\. ([\\d.,]+)분 안에 끝나면 그때 전송합니다\\.$",
  "⏰ '$1' hasn't been sent yet - $2. If that ends within $3 minutes, it'll be sent then."
 ],
 [
  "^AI 연결 '(.*?)'이\\(가\\) 화면을 보려고 합니다 - 앱에서 승인할지 선택해 주세요\\.$",
  "AI connection '$1' wants to see the screen - choose whether to allow it in the app."
 ],
 [
  "^드래그 추가됨: \\((.*?),(.*?)\\) → \\((.*?),(.*?)\\)(.*?) — 새 시작점을 F8로 잡거나 ESC로 완료$",
  "Drag added: ($1,$2) → ($3,$4)$5 - set a new start with F8 or finish with ESC"
 ],
 [
  "^⏰ '(.*?)' 예약을 이번엔 다시 켜지 않았습니다\\. 켜려면 열어서 ▶ 매크로 시작\\.$",
  "⏰ Schedule '$1' wasn't re-enabled this time. To turn it on, open it and press ▶ Start macro."
 ],
 [
  "^새 사이클 '(.*?)'을\\(를\\) '(.*?)' 뒤에 만들었습니다\\. 새 액션은 이 사이클에 추가됩니다\\.$",
  "Made the new cycle '$1' after '$2'. New actions go here."
 ],
 [
  "^감지 방식은 always/appear/disappear 중 하나여야 합니다: (.*?)$",
  "The detection mode must be always, appear or disappear: $1"
 ],
 [
  "^AI에게 표시할 도구: (.*?) - AI 앱\\(Claude 등\\)을 다시 켜면 적용됩니다\\.$",
  "Tools the AI can see: $1 - takes effect when you restart the AI app (Claude, etc.)."
 ],
 [
  "^⚠️ AI 앱의 RUNNIVE 연결 설정 - ([\\d.,]+)개 삭제함, ([\\d.,]+)개는 삭제하지 못했습니다$",
  "⚠️ RUNNIVE connection settings in AI apps - removed $1, couldn't remove $2"
 ],
 [
  "^Windows 텍스트 인식 기능을 사용할 수 없어 화면의 텍스트를 읽지 못합니다 \\((.*?)\\)$",
  "Windows text recognition isn't available, so text on the screen can't be read ($1)"
 ],
 [
  "^⏰ '(.*?)' 예약 시각\\((.*?)\\)은 오늘 서머타임 전환으로 없는 시각이라 지금 실행합니다$",
  "⏰ The scheduled time for '$1' ($2) doesn't exist today because of the daylight saving change, so it runs now"
 ],
 [
  "^'(.*?)' 예약 시각\\((.*?)\\)을 ([\\d.,]+)초 늦게 확인했습니다 — (.*?)$",
  "Caught the scheduled time for '$1' ($2) $3 seconds late. $4"
 ],
 [
  "^AI 질문 상한\\((.*?)\\)에 도달했는데 확인할 사용자가 없어, AI에게 더 질문하지 않습니다\\.$",
  "Reached the AI question limit ($1) but there's no person to ask, so the AI isn't asked any more."
 ],
 [
  "^⌨️ 키 '(.*?)'를 전송하지 못했습니다\\(이 PC에서 알 수 없는 키일 수 있습니다\\)$",
  "⌨️ Couldn't send key '$1' (it may be a key this PC doesn't know)"
 ],
 [
  "^항목 변수와 번호 변수가 둘 다 '(.*?)'입니다 - \\$\\{(.*?)\\}에는 항상 숫자만 저장됩니다$",
  "The item variable and the number variable are both '$1' - ${$2} always holds just a number"
 ],
 [
  "^형식: (.*?) \\[cycle \"사이클이름\" repeat=2 action \"액션이름\"\\]$",
  "Format: $1 [cycle \"cycle name\" repeat=2 action \"action name\"]"
 ],
 [
  "^입력 '(.*?)'\\(text\\)과 같은 이름의 변수가 숫자 변수입니다 — 형식을 맞추세요$",
  "The variable with the same name as input '$1' (text) is a number variable - make the types match"
 ],
 [
  "^output_schema\\.(.*?)\\.variable은 변수 이름 문자열이어야 합니다\\.$",
  "output_schema.$1.variable must be a variable name string."
 ],
 [
  "^조건에 맞는 창이 ([\\d.,]+)개입니다\\((.*?)\\)\\. 창 제목을 더 자세히 입력해 하나만 남기세요\\.$",
  "$1 windows match ($2). Write the window title in more detail so only one is left."
 ],
 [
  "^녹화를 종료했습니다\\((.*?)\\)\\. 녹화한 동작은 미리보기에서 추가하거나 버릴 수 있습니다\\.$",
  "Recording finished ($1). Add or discard the recorded actions in the preview."
 ],
 [
  "^'(.*?)'이\\(가\\) 화면을 볼 수 있게 했습니다\\( AI 연결에서 끌 수 있습니다\\)\\.$",
  "Allowed '$1' to view the screen (you can turn it off in AI connections)."
 ],
 [
  "^✍️ 승인 전 시험 실행을 시작했습니다: (.*?) — 정지하려면 F10 또는 ■ 정지$",
  "✍️ Started the pre-approval test run: $1 - to stop, press F10 or ■ Stop"
 ],
 [
  "^다중 클릭 ([\\d.,]+)번째 좌표 등록: \\((.*?), (.*?)\\) — F8: 계속 추가 / ESC: 완료$",
  "Multi-click position $1 set: ($2, $3) - F8: add more / ESC: finish"
 ],
 [
  "^새 버전을 받습니다\\((.*?)\\)\\. 설치하는 동안 RUNNIVE가 종료된 뒤 다시 시작됩니다\\.$",
  "Getting the new version ($1). Once installed, RUNNIVE closes briefly and starts again."
 ],
 [
  "^⚠️ '(.*?)' 확인 실패 - 붙여넣기는 다시 하지 않습니다\\(글이 두 번 들어감\\)$",
  "⚠️ '$1' check failed - the paste isn't repeated (the text would go in twice)"
 ],
 [
  "^‘(.*?)’ 창이 표시될 때까지 대기 \\(최대 ([\\d.,]+)초\\) — (.*?) \\(리허설은 대기하지 않습니다\\)$",
  "Waits for the ‘$1’ window to open (up to $2s) - $3 (rehearsal doesn't wait)"
 ],
 [
  "^'(.*?)' 변수가 없어 반복할 목록을 읽지 못했습니다 — 이 사이클을 건너뜁니다\\.$",
  "Variable '$1' doesn't exist, so the list to repeat over couldn't be read - skipping this cycle."
 ],
 [
  "^이미지 조건 \"(.*?)\"의 ref 파일을 읽으려면 assets_dir가 필요합니다\\.$",
  "assets_dir is needed to read the ref file of image condition \"$1\"."
 ],
 [
  "^check는 once\\(한 번만 확인\\) 또는 wait\\(대기\\)여야 합니다: (.*?)$",
  "check must be once (check once) or wait (wait): $1"
 ],
 [
  "^이 판단은 (.*?) 형식입니다 - detected가 아니라 value로 답하세요\\.$",
  "This decision is $1 - answer with value, not detected."
 ],
 [
  "^output_schema\\.(.*?) 규칙은 변수 이름 문자열 또는 객체여야 합니다\\.$",
  "The output_schema.$1 rule must be a variable name string or an object."
 ],
 [
  "^'(.*?)' 예약 시각\\((.*?)\\)은 오늘 서머타임 전환으로 없는 시각이라 지금 전송합니다\\.$",
  "The time for schedule '$1' ($2) doesn't exist today because of the daylight saving change, so it's sent now."
 ],
 [
  "^'(.*?)'을\\(를\\) 전송하지 않았습니다 — ([\\d.,]+)분 동안 전송할 수 없었습니다\\(이유: (.*?)\\)\\.$",
  "'$1' wasn't sent - it couldn't be sent for $2 minutes (reason: $3)."
 ],
 [
  "^'(.*?)'을\\(를\\) 아직 전송하지 못했습니다 — (.*?)\\. ([\\d.,]+)분 안에 끝나면 그때 전송합니다\\.$",
  "'$1' hasn't been sent yet - $2. If that ends within $3 minutes, it'll be sent then."
 ],
 [
  "^✍️ 승인 전 시험 실행 끝 - (.*?): (.*?)\\. 승인 창에서 결과를 보고 정하세요\\.$",
  "✍️ Pre-approval test run finished - $1: $2. Check the result in the approval window and decide."
 ],
 [
  "^'(.*?)' 예약을 이번엔 다시 켜지 않았습니다\\. 켜려면 열어서 ▶ 매크로 시작\\.$",
  "Schedule '$1' wasn't re-enabled this time. To turn it on, open it and press ▶ Start macro."
 ],
 [
  "^AI가 요청한 '(.*?)' 저장을 승인해 저장했습니다\\(직전 모습은 버전에 남음\\)\\.$",
  "Approved and saved the AI's request to save '$1' (the previous state stays in versions)."
 ],
 [
  "^'(.*?)' 예약 시각\\((.*?)\\)은 오늘 서머타임 전환으로 없는 시각이라 지금 실행합니다$",
  "The scheduled time for '$1' ($2) doesn't exist today because of the daylight saving change, so it runs now"
 ],
 [
  "^👁 '(.*?)': 녹화할 때 클릭한 대상이 조금 옆\\((.*?), (.*?)\\)에 있어 찾은 위치를 클릭합니다$",
  "👁 '$1': what was clicked during recording is slightly to the side ($2, $3), so that spot is clicked"
 ],
 [
  "^'(.*?)': PC 화면 알림을 표시하지 못했습니다\\(문구는 실행 로그에 남았습니다\\)$",
  "'$1': couldn't show the PC notification (the text is in the run log)"
 ],
 [
  "^목적지에 같은 이름이 이미 있습니다: (.*?) \\(덮어쓰려면 '덮어쓰기'를 켜세요\\)$",
  "The destination already has the same name: $1 (to overwrite, turn on 'Overwrite')"
 ],
 [
  "^📨 잘못된 신호 상태를 무시했습니다: '(.*?)' \\(ok 또는 error 필요\\)$",
  "📨 Ignored an invalid signal status: '$1' (ok or error needed)"
 ],
 [
  "^(.*?)(.*?) - 건너뜁니다\\((.*?)\\)\\. 확인하지 않았으니 🧮 AI 질문 상한에도 세지 않습니다$",
  "$1$2 - skipped ($3). It wasn't asked, so it doesn't count toward the 🧮 AI question limit"
 ],
 [
  "^이 PC에 설치돼 있지 않음\\. 화면이 표시되지 않는다\\.\n        받는 곳: ([\\s\\S]*?)$",
  "Not installed on this PC. The screen won't open.\n        Get it here: $1"
 ],
 [
  "^layout은 joined, lines, table 중 하나여야 합니다: (.*?)$",
  "layout must be joined, lines or table: $1"
 ],
 [
  "^element의 not_found는 stop 또는 skip이어야 합니다: (.*?)$",
  "not_found of element must be stop or skip: $1"
 ],
 [
  "^on_timeout 값이 올바르지 않습니다: \"(.*?)\" \\(skip, (.*?) 중 하나\\)$",
  "The on_timeout value isn't valid: \"$1\" (one of skip, $2)"
 ],
 [
  "^입력 '(.*?)'은 엔진이 실행 중에 추가해 주는 이름이라 입력으로 사용할 수 없습니다$",
  "Input '$1' is a name the engine fills in while running, so it can't be an input"
 ],
 [
  "^원격 알림의 받는 곳\\((.*?)\\) - 비웠습니다\\. 내 주소·토큰을 다시 추가하세요\\.$",
  "Remote notification recipient ($1) - cleared. Enter your address and token again."
 ],
 [
  "^⏰ '(.*?)' 예약을 놓쳤습니다 — 제 시각에서 ([\\d.,]+)분이 지나 전송하지 않았습니다\\.$",
  "⏰ Missed schedule '$1' - $2 minutes had passed since its time, so it wasn't sent."
 ],
 [
  "^⏰ 명령줄·예약 작업으로 시작하려던 '(.*?)'을\\(를\\) 시작하지 못했습니다 - (.*?)$",
  "⏰ Couldn't start '$1' from the command line or a scheduled task - $2"
 ],
 [
  "^🩹 복구 방법 '(.*?)'을\\(를\\) 적용했습니다\\. 🕘에서 되돌릴 수 있습니다\\.$",
  "🩹 Applied recovery '$1'. You can revert it in 🕘."
 ],
 [
  "^AI 앱의 RUNNIVE 연결 설정 - ([\\d.,]+)개 삭제함, ([\\d.,]+)개는 삭제하지 못했습니다$",
  "RUNNIVE connection settings in AI apps - removed $1, couldn't remove $2"
 ],
 [
  "^버전 기록 ([\\d.,]+)번 항목의 id/seq/ext 또는 순서가 올바르지 않습니다\\.$",
  "Version history item $1 has an invalid id/seq/ext or order."
 ],
 [
  "^(.*?) 판단의 결과는 텍스트 변수에 저장해야 합니다: '(.*?)'은\\(는\\) 숫자 변수입니다$",
  "The result of a $1 decision must go in a text variable: '$2' is a number variable"
 ],
 [
  "^(.*?) 판단의 결과는 숫자 변수에 저장해야 합니다: '(.*?)'은\\(는\\) 텍스트 변수입니다$",
  "The result of a $1 decision must go in a number variable: '$2' is a text variable"
 ],
 [
  "^시각 '(.*?)'이\\(가\\) 범위를 벗어났습니다 \\(00:00:00~23:59:59\\)$",
  "The time '$1' is out of range (00:00:00-23:59:59)"
 ],
 [
  "^폴더는 읽을 수 없습니다 - 파일을 지정하거나 '목록' 작업을 사용하세요: (.*?)$",
  "A folder can't be read - specify a file or use the 'List' task: $1"
 ],
 [
  "^키 '(.*?)'를 전송하지 못했습니다\\(이 PC에서 알 수 없는 키일 수 있습니다\\)$",
  "Couldn't send key '$1' (it may be a key this PC doesn't know)"
 ],
 [
  "^⚠️ 리허설 최대 ([\\d.,]+)단계에 도달해 자동으로 정지합니다 \\(무한 반복 감지\\)\\.$",
  "⚠️ Rehearsal reached the maximum of $1 steps and stops automatically (endless loop detected)."
 ],
 [
  "^op=wait의 timeout은 0보다 크고 600s 이하여야 합니다: (.*?)$",
  "The timeout of op=wait must be more than 0 and at most 600s: $1"
 ],
 [
  "^order_loop은 infinite 또는 count:N이어야 합니다: (.*?)$",
  "order_loop must be infinite or count:N: $1"
 ],
 [
  "^입력 '(.*?)'에는 required와 default 중 정확히 하나를 입력하세요(.*?)$",
  "Write exactly one of required or default for input '$1'$2"
 ],
 [
  "^input_schema\\.(.*?) 규칙은 type 문자열 또는 객체여야 합니다\\.$",
  "The input_schema.$1 rule must be a type string or an object."
 ],
 [
  "^output_schema\\.(.*?)\\.source는 variable만 지원합니다\\.$",
  "output_schema.$1.source only supports variable."
 ],
 [
  "^⏰ '(.*?)'을\\(를\\) 전송하지 않았습니다 — 전송한 기록을 저장할 수 없습니다: (.*?)$",
  "⏰ '$1' wasn't sent - the send record couldn't be saved: $2"
 ],
 [
  "^승인 전 시험 실행을 시작했습니다: (.*?) — 정지하려면 F10 또는 ■ 정지$",
  "Started the pre-approval test run: $1 - to stop, press F10 or ■ Stop"
 ],
 [
  "^좌클릭 추가됨: \\((.*?), (.*?)\\)(.*?) — F8로 계속 추가하거나 ESC로 완료$",
  "Left click added: ($1, $2)$3 - press F8 to add more or ESC to finish"
 ],
 [
  "^우클릭 추가됨: \\((.*?), (.*?)\\)(.*?) — F8로 계속 추가하거나 ESC로 완료$",
  "Right click added: ($1, $2)$3 - press F8 to add more or ESC to finish"
 ],
 [
  "^🤖 AI가 '(.*?)' 실행 승인을 요청했습니다\\. 설정 화면에서 확인하세요\\.$",
  "🤖 An AI asked for approval to run '$1'. Check it in the settings screen."
 ],
 [
  "^🤖 AI 수정안을 '(.*?)'에 적용했습니다\\. 🕘에서 되돌릴 수 있습니다\\.$",
  "🤖 Applied the AI's proposed fix to '$1'. You can revert it in 🕘."
 ],
 [
  "^AI 기록에서 (.*?)를 열린 매크로에 추가했습니다\\. 저장해야 파일에 반영됩니다\\.$",
  "Added $1 from the AI record to the open macro. Save to keep it in the file."
 ],
 [
  "^매크로 수: ([\\d.,]+)개 \\(본인 (.*?) · 연습 (.*?)\\), 2번 이상 실행한 본인 매크로 ([\\d.,]+)개$",
  "Macros: $1 (own $2 · practice $3), $4 own macros run 2+ times"
 ],
 [
  "^시각 '(.*?)'을\\(를\\) 읽을 수 없습니다 \\(HH:MM 또는 HH:MM:SS\\)$",
  "Can't read the time '$1' (HH:MM or HH:MM:SS)"
 ],
 [
  "^📸 화면을 저장했습니다: (.*?) \\(적으신 '(.*?)'의 %를 시각으로 변경했습니다\\)$",
  "📸 Saved the screen: $1 (the % in '$2' was replaced with the time)"
 ],
 [
  "^'(.*?)': 값을 가져오지 못했습니다\\((.*?)\\) - 변수 '(.*?)'은\\(는\\) 그대로입니다\\.$",
  "'$1': couldn't get the value ($2) - variable '$3' is unchanged."
 ],
 [
  "^🔁 '(.*?)': 실행 후 '(.*?)'이\\(가\\) (.*?) ([\\d.,]+)초 확인, 실패 시 최대 ([\\d.,]+)번 재시도$",
  "🔁 '$1': after running, check $3 '$2' for $4s, retry up to $5 times on failure"
 ],
 [
  "^'(.*?)' 확인 실패 - 붙여넣기는 다시 하지 않습니다\\(글이 두 번 들어감\\)$",
  "'$1' check failed - the paste isn't repeated (the text would go in twice)"
 ],
 [
  "^현재 지정한 창이 없습니다 — 실제 실행이면 ([\\d.,]+)초 대기한 뒤에도 없을 때 (.*?)$",
  "That window isn't there now - in a real run, if it's still missing after $1 seconds, $2"
 ],
 [
  "^⚠️ '창 안에서' 창의 위치를 읽을 수 없습니다: '(.*?)'\\. 정지합니다\\.$",
  "⚠️ Can't read the position of the 'in window' window: '$1'. Stopping."
 ],
 [
  "^\"(.*?)\" 아래에는 들여쓰기된 내용이 올 수 없습니다\\(단일 줄 명령입니다\\)\\.$",
  "Nothing indented can go under \"$1\" (it's a one-line command)."
 ],
 [
  "^검색 범위는 \"\\(x1, y1, x2, y2\\)\" 형식이어야 합니다: \\((.*?)\\)$",
  "The search area must be in \"(x1, y1, x2, y2)\" format: ($1)"
 ],
 [
  "^v2 형식의 meta/keep 줄을 다시 읽지 못했습니다\\(쓰기 오류\\): (.*?)$",
  "Couldn't read back the meta/keep lines of the v2 text (write error): $1"
 ],
 [
  "^입력 '(.*?)'\\((.*?)\\)과 같은 이름의 변수가 텍스트 변수입니다 — 형식을 맞추세요$",
  "The variable with the same name as input '$1' ($2) is a text variable - make the types match"
 ],
 [
  "^연결 키는 삭제했지만 (.*?) 설정 파일을 정리하지 못했습니다: (.*?) \\(파일: (.*?)\\)$",
  "The connection key was removed, but the $1 settings file couldn't be cleaned up: $2 (File: $3)"
 ],
 [
  "^input_schema\\.(.*?)\\.default는 선언한 (.*?) 형식이어야 합니다\\.$",
  "input_schema.$1.default must be the declared $2 type."
 ],
 [
  "^AI 판단·프로그램 신호는 종료 성공 조건으로 사용할 수 없습니다: (.*?)$",
  "AI decisions and program signals can't be used as end success conditions: $1"
 ],
 [
  "^'(.*?)' 예약을 놓쳤습니다 — 제 시각에서 ([\\d.,]+)분이 지나 전송하지 않았습니다\\.$",
  "Missed schedule '$1' - $2 minutes had passed since its time, so it wasn't sent."
 ],
 [
  "^승인 전 시험 실행 끝 - (.*?): (.*?)\\. 승인 창에서 결과를 보고 정하세요\\.$",
  "Pre-approval test run finished - $1: $2. Check the result in the approval window and decide."
 ],
 [
  "^📥 '(.*?)'을\\(를\\) 패키지의 (.*?)\\(으\\)로 변경했습니다\\. 변경 전 매크로는 🕘 버전에서 복원할 수 있습니다\\.$",
  "📥 Replaced '$1' with the package's $2. You can restore the previous macro from 🕘 Versions."
 ],
 [
  "^명령줄·예약 작업으로 시작하려던 '(.*?)'을\\(를\\) 시작하지 못했습니다 - (.*?)$",
  "Couldn't start '$1' from the command line or a scheduled task - $2"
 ],
 [
  "^'(.*?)': 녹화할 때 클릭한 대상이 조금 옆\\((.*?), (.*?)\\)에 있어 찾은 위치를 클릭합니다$",
  "'$1': what was clicked during recording is slightly to the side ($2, $3), so that spot is clicked"
 ],
 [
  "^잘못된 신호 상태를 무시했습니다: '(.*?)' \\(ok 또는 error 필요\\)$",
  "Ignored an invalid signal status: '$1' (ok or error needed)"
 ],
 [
  "^(.*?)(.*?) - 건너뜁니다\\((.*?)\\)\\. 확인하지 않았으니 AI 질문 상한에도 세지 않습니다$",
  "$1$2 - skipped ($3). It wasn't asked, so it doesn't count toward the AI question limit"
 ],
 [
  "^⌨️ 키 '(.*?)'를 전송하지 못했습니다\\(배경 입력이 모르는 키 이름입니다\\)$",
  "⌨️ Couldn't send key '$1' (background input doesn't know this key name)"
 ],
 [
  "^(.*?) 안에 대상이 나타나지 않았거나 누를 수 있는 상태가 되지 않았습니다$",
  "Within $1, the target didn't appear or didn't become clickable"
 ],
 [
  "^target은 none/cycle/action 중 하나여야 합니다: (.*?)$",
  "target must be none/cycle/action: $1"
 ],
 [
  "^\"(.*?)\" 액션이 정의되어 있지 않습니다\\(먼저 사이클 안에서 사용하세요\\)\\.$",
  "Action \"$1\" isn't defined (use it in a cycle first)."
 ],
 [
  "^조건 '(.*?)'에 찾을 이미지가 하나도 없습니다 — 절대 감지되지 않습니다$",
  "Condition '$1' has no images to find - it will never be detected"
 ],
 [
  "^input_schema\\.(.*?)\\.enum\\[(.*?)\\]은 선언한 (.*?) 형식이어야 합니다\\.$",
  "input_schema.$1.enum[$2] must be the declared $3 type."
 ],
 [
  "^input_schema\\.(.*?): 비밀 입력에는 기본값을 둘 수 없습니다\\.$",
  "input_schema.$1: a secret input can't have a default value."
 ],
 [
  "^'(.*?)'을\\(를\\) 전송하지 않았습니다 — 전송한 기록을 저장할 수 없습니다: (.*?)$",
  "'$1' wasn't sent - the send record couldn't be saved: $2"
 ],
 [
  "^'(.*?)' 창을 찾지 못했습니다\\. 그 프로그램이 켜져 있는지 확인하세요\\.$",
  "Couldn't find the '$1' window. Check that the program is open."
 ],
 [
  "^휠 클릭 추가됨: \\((.*?), (.*?)\\)(.*?) — F8로 계속 추가하거나 ESC로 완료$",
  "Wheel click added: ($1, $2)$3 - press F8 to add more or ESC to finish"
 ],
 [
  "^🔴 ([\\d.,]+)초 후 녹화를 시작합니다\\. \\(지금 대상 창으로 이동하세요\\)$",
  "🔴 Recording starts in $1 seconds... (switch to the target window now)"
 ],
 [
  "^텍스트 비교 방식은 word/contains 중 하나여야 합니다: (.*?)$",
  "The text matching mode must be word or contains: $1"
 ],
 [
  "^변수 '(.*?)'에는 텍스트\\(\"(.*?)\"\\)가 들어 있어 숫자 연산을 할 수 없습니다$",
  "Variable '$1' holds text (\"$2\"), so it can't do number math"
 ],
 [
  "^'(.*?)': 클립보드에 방금 붙여넣은 보안 키가 있어 변수에 저장하지 않습니다$",
  "'$1': the clipboard has a secret that was just pasted, so it isn't stored in the variable"
 ],
 [
  "^🤖 AI가 변수 '(.*?)'에 준 값이 숫자가 아닙니다 - 그대로 둡니다$",
  "🤖 The value the AI gave variable '$1' isn't a number - left as is"
 ],
 [
  "^리허설 최대 ([\\d.,]+)단계에 도달해 자동으로 정지합니다 \\(무한 반복 감지\\)\\.$",
  "Rehearsal reached the maximum of $1 steps and stops automatically (endless loop detected)."
 ],
 [
  "^\"(.*?)\": scale=는 25~500 사이여야 합니다\\(화면 배율 %\\)\\.$",
  "\"$1\": scale= must be between 25 and 500 (display scale %)."
 ],
 [
  "^text_match은 word 또는 contains이어야 합니다: (.*?)$",
  "text_match must be word or contains: $1"
 ],
 [
  "^var_op는 =, \\+, -, \\*, /, % 중 하나여야 합니다: (.*?)$",
  "var_op must be one of =, +, -, *, /, %: $1"
 ],
 [
  "^사이클 '(.*?)'이\\(가\\) 전체 실행 순서에 없습니다 — 실행되지 않습니다$",
  "Cycle '$1' isn't in the run plan - it won't run"
 ],
 [
  "^조건 '(.*?)'에 찾을 텍스트가 하나도 없습니다 — 절대 감지되지 않습니다$",
  "Condition '$1' has no text to find - it will never be detected"
 ],
 [
  "^스크롤 양은 1 이상이어야 합니다\\(방향은 위/아래로 정합니다\\): (.*?)$",
  "The scroll amount must be 1 or more (the direction is set by up/down): $1"
 ],
 [
  "^함께 누르는 키는 ctrl·shift·alt만 사용할 수 있습니다: (.*?)$",
  "Only ctrl, shift and alt can be pressed together: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) 알 수 없는 키 이름입니다\\. 예: ctrl\\+alt\\+q$",
  "'$1' is an unknown key name. E.g. ctrl+alt+q"
 ],
 [
  "^'(.*?)'\\((.*?)\\)에 '(.*?)'가 들어 있어, 그 키를 누르면 정지가 일어납니다\\.$",
  "'$1' ($2) contains '$3', so pressing that key stops the run."
 ],
 [
  "^텔레그램에서 조회하지 못했습니다: (.*?)\\. 봇 토큰이 맞는지 확인하세요\\.$",
  "Couldn't ask Telegram: $1. Check that the bot token is right."
 ],
 [
  "^AI가 '(.*?)' 실행 승인을 요청했습니다\\. 설정 화면에서 확인하세요\\.$",
  "An AI asked for approval to run '$1'. Check it in the settings screen."
 ],
 [
  "^⚠️ AI 앱의 RUNNIVE 연결 설정 - 삭제하지 못했습니다\\((.*?)\\)$",
  "⚠️ RUNNIVE connection settings in AI apps - couldn't remove them ($1)"
 ],
 [
  "^⏰ '(.*?)'의 시간 설정을 사용할 수 없어 이 조건은 감지되지 않습니다: (.*?)$",
  "⏰ The time setting for '$1' can't be used, so this condition won't trigger: $2"
 ],
 [
  "^클릭할 위치 \\((.*?), (.*?)\\)를 RUNNIVE 창이 가리고 있어 정지했습니다$",
  "Stopped because the RUNNIVE window is covering the click spot ($1, $2)"
 ],
 [
  "^⚠️ 변수 계산 실패: (.*?) — 텍스트에는 숫자 연산을 할 수 없습니다$",
  "⚠️ Variable calculation failed: $1 - text can't do number math"
 ],
 [
  "^(.*?) — 비밀 입력이 든 동작이라 자세한 오류 문구는 저장하지 않습니다$",
  "$1 - this action has secret input, so the detailed error text isn't kept"
 ],
 [
  "^화면을 저장했습니다: (.*?) \\(적으신 '(.*?)'의 %를 시각으로 변경했습니다\\)$",
  "Saved the screen: $1 (the % in '$2' was replaced with the time)"
 ],
 [
  "^판단 스크린샷을 캡처할 창 '(.*?)'을\\(를\\) (.*?)\\. 대상 창을 하나만 열어 두세요$",
  "The window '$1' for the decision screenshot $2. Keep only one of that window open"
 ],
 [
  "^🤖 AI가 없는 변수 '(.*?)'에 값을 입력하려 했습니다 - 무시합니다$",
  "🤖 The AI tried to set a value in a variable '$1' that doesn't exist - ignored"
 ],
 [
  "^'(.*?)': 실행 후 '(.*?)'이\\(가\\) (.*?) ([\\d.,]+)초 확인, 실패 시 최대 ([\\d.,]+)번 재시도$",
  "'$1': after running, check $3 '$2' for $4s, retry up to $5 times on failure"
 ],
 [
  "^(.*?) 지금은 맨 앞 창을 사용합니다 — 실행할 때마다 달라질 수 있습니다$",
  "$1 The front window is used for now - it may differ every run"
 ],
 [
  "^'창 안에서' 창의 위치를 읽을 수 없습니다: '(.*?)'\\. 정지합니다\\.$",
  "Can't read the position of the 'in window' window: '$1'. Stopping."
 ],
 [
  "^intervals 값 개수\\((.*?)\\)가 좌표 개수\\((.*?)\\)와 일치해야 합니다\\.$",
  "The number of intervals values ($1) must match the number of positions ($2)."
 ],
 [
  "^고정한 답\\(fixed=\\) '(.*?)'이\\(가\\) 이 판단의 답\\((.*?)\\)에 없습니다\\.$",
  "The locked-in answer (fixed=) '$1' isn't among this decision's answers ($2)."
 ],
 [
  "^사이클 '(.*?)'이\\(가\\) 비어 있습니다 — 실행해도 하는 일이 없습니다$",
  "Cycle '$1' is empty - running it does nothing"
 ],
 [
  "^액션 '(.*?)'의 성공 재시도에는 AI 판단 조건을 사용할 수 없습니다$",
  "AI decision conditions can't be used for the success retry of action '$1'"
 ],
 [
  "^입력 '(.*?)'의 required는 true 또는 false여야 합니다$",
  "required of input '$1' must be true or false"
 ],
 [
  "^입력 '(.*?)'에는 NaN이나 Infinity를 사용할 수 없습니다\\.$",
  "Input '$1' can't be NaN or Infinity."
 ],
 [
  "^⏰ 대기하는 사이 '(.*?)' 다시 켜기를 껐습니다 - 켜지 않습니다\\.$",
  "⏰ Re-enabling '$1' was turned off while waiting - it won't be turned on."
 ],
 [
  "^이 사이클의 (.*?)도 반복할 때마다 합니다 — 변경하려면 ‘자세히’\\.$",
  "This cycle's $1 also happens on every repeat - to change that, use ‘Details’."
 ],
 [
  "^\\(보고 파일 (.*?)을 붙여 주세요 - 메일 쓰는 칸에서 Ctrl\\+V\\)$",
  "(Please attach the report file $1 - Ctrl+V in the email body)"
 ],
 [
  "^'(.*?)'에는 (.*?)가 들어 있어, 누르면 매크로 대신 정지가 일어납니다\\.$",
  "'$1' contains $2, so pressing it stops instead of running the macro."
 ],
 [
  "^복구 방법 '(.*?)'을\\(를\\) 적용했습니다\\. 에서 되돌릴 수 있습니다\\.$",
  "Applied recovery '$1'. You can revert it in ."
 ],
 [
  "^([\\d.,]+)초 동안 (.*?)이\\(가\\) 응답하지 않았습니다\\. 주소·명령을 확인하세요\\.$",
  "$2 didn't respond for $1 seconds. Check the address and command."
 ],
 [
  "^⚠️ (.*?)\\. RUNNIVE 창을 내리거나 이동한 뒤 다시 실행하세요\\.$",
  "⚠️ $1. Minimize or move the RUNNIVE window, then run again."
 ],
 [
  "^'(.*?)'의 좌표 데이터가 잘못되어 이 액션의 좌표 입력을 건너뜁니다$",
  "The position data of '$1' is wrong, so this action's position input is skipped"
 ],
 [
  "^(.*?)그런 변수가 없어 추가하지 않았습니다: (.*?) - 변수 이름을 확인하세요$",
  "$1No such variable, so nothing was inserted: $2 - check the variable name"
 ],
 [
  "^키 '(.*?)'를 전송하지 못했습니다\\(배경 입력이 모르는 키 이름입니다\\)$",
  "Couldn't send key '$1' (background input doesn't know this key name)"
 ],
 [
  "^(.*?) · '실패하면 매크로 정지' 액션이라 리허설도 여기서 정지합니다$",
  "$1 · it's a 'stop the macro on failure' action, so rehearsal stops here too"
 ],
 [
  "^사이클 '(.*?)'의 ([\\d.,]+)곳이 \\*\\*삭제된 액션\\*\\*과 연결되어 건너뜁니다 \\((.*?)\\)$",
  "$2 places in cycle '$1' point to **deleted actions** and are skipped ($3)"
 ],
 [
  "^시작 실패 기록: ([\\s\\S]*?)\n문의를 전송할 때 이 파일을 함께 전송해 주세요\\.$",
  "Startup failure record: $1\nPlease include this file when you contact us."
 ],
 [
  "^meta의 액션 id가 올바르지 않거나 이미 사용되고 있습니다: (.*?)$",
  "The action id in meta is invalid or already used: $1"
 ],
 [
  "^meta의 action_order에 없는 액션이 있습니다: \"(.*?)\"$",
  "action_order in meta has an action that doesn't exist: \"$1\""
 ],
 [
  "^wait_window는 0보다 크고 600s 이하여야 합니다: (.*?)$",
  "wait_window must be more than 0 and at most 600s: $1"
 ],
 [
  "^close_window의 target은 (.*?) 중 하나여야 합니다: (.*?)$",
  "The target of close_window must be one of $1: $2"
 ],
 [
  "^\"(.*?)\": scale=는 화면 배율 숫자\\(예: 125\\)여야 합니다\\.$",
  "\"$1\": scale= must be a display scale number (e.g. 125)."
 ],
 [
  "^입력 '(.*?)'의 허용값 목록\\(enum\\)은 선언 문법에 아직 없습니다$",
  "The allowed values list (enum) of input '$1' isn't in the declaration syntax yet"
 ],
 [
  "^Claude Code에 RUNNIVE를 등록하지 못했습니다: (.*?)$",
  "Couldn't register RUNNIVE with Claude Code: $1"
 ],
 [
  "^Claude 설정 파일을 읽을 수 없어 수정하지 않았습니다: (.*?)$",
  "Couldn't read the Claude settings file, so it wasn't changed: $1"
 ],
 [
  "^input_schema\\.(.*?)\\.enum은 허용값 배열이어야 합니다\\.$",
  "input_schema.$1.enum must be an array of allowed values."
 ],
 [
  "^output_schema\\.(.*?)이 가리키는 결과 변수가 없습니다: (.*?)$",
  "The result variable output_schema.$1 points to doesn't exist: $2"
 ],
 [
  "^AI가 수정한 글이 RUNNIVE 검사를 통과하지 못했습니다: (.*?)$",
  "The AI's edited text didn't pass RUNNIVE's check: $1"
 ],
 [
  "^([\\d.,]+)초 후 녹화를 시작합니다\\. \\(지금 대상 창으로 이동하세요\\)$",
  "Recording starts in $1 seconds... (switch to the target window now)"
 ],
 [
  "^파일 이름이 너무 깁니다\\. 확장자까지 ([\\d.,]+)자 안으로 줄여 주세요\\.$",
  "The file name is too long. Keep it within $1 characters including the extension."
 ],
 [
  "^현재 매크로를 안전하게 보관할 수 없어 되돌리지 않았습니다: (.*?)$",
  "The current macro couldn't be kept safely, so nothing was reverted: $1"
 ],
 [
  "^AI 수정안을 '(.*?)'에 적용했습니다\\. 에서 되돌릴 수 있습니다\\.$",
  "Applied the AI's proposed fix to '$1'. You can revert it in ."
 ],
 [
  "^서버가 켜지다 꺼졌습니다\\(종료 코드 (.*?)\\)\\. 아래 기록을 보세요\\.$",
  "The server started and then stopped (exit code $1). See the log below."
 ],
 [
  "^'(.*?)'의 시간 설정을 사용할 수 없어 이 조건은 감지되지 않습니다: (.*?)$",
  "The time setting for '$1' can't be used, so this condition won't trigger: $2"
 ],
 [
  "^AI가 변수 '(.*?)'에 준 값이 숫자가 아닙니다 - 그대로 둡니다$",
  "The value the AI gave variable '$1' isn't a number - left as is"
 ],
 [
  "^⌨️ 키 '(.*?)'를 떼지 못했습니다\\(눌린 채로 남을 수 있습니다\\)$",
  "⌨️ Couldn't release key '$1' (it may stay pressed)"
 ],
 [
  "^→ (.*?)이 표시될 때까지 최대 ([\\d.,]+)초 대기\\(리허설은 켜지 않아 건너뜀\\)$",
  "→ waits up to $2s for $1 to open (skipped in rehearsal since it isn't started)"
 ],
 [
  "^(.*?) 줄의 끝에는 JSON 객체\\(\\{\\.\\.\\.\\}\\) 하나만 와야 합니다\\.$",
  "The $1 line must end with exactly one JSON object ({...})."
 ],
 [
  "^raw_action 줄 끝의 JSON을 읽을 수 없습니다\\((.*?)\\)\\.$",
  "Can't read the JSON at the end of the raw_action line ($1)."
 ],
 [
  "^on_multiple은 first 또는 all이어야 합니다: (.*?)$",
  "on_multiple must be first or all: $1"
 ],
 [
  "^전체 반복 횟수가 1보다 작습니다\\((.*?)\\) — 1 이상으로 입력하세요$",
  "The repeat-all count is less than 1 ($1) - enter 1 or more"
 ],
 [
  "^Claude Code가 답 없이 끝났습니다\\(종료 코드 (.*?)\\)\\. (.*?)$",
  "Claude Code ended without an answer (exit code $1). $2"
 ],
 [
  "^'(.*?)'이\\(가\\) ([\\d.,]+)초 안에 누를 수 있는 상태가 되지 않았습니다\\.$",
  "'$1' didn't become clickable within $2 seconds."
 ],
 [
  "^'(.*?)'이\\(가\\) ([\\d.,]+)초 안에 입력할 수 있는 칸이 되지 않았습니다\\.$",
  "'$1' didn't become a field you can type in within $2 seconds."
 ],
 [
  "^(.*?)부터 ([\\d.,]+)분 동안 전송할 수 없어 전송하지 않았습니다 \\(이유: (.*?)\\)\\. 이전 실행 결과: ([\\s\\S]*?)$",
  "Couldn't send for $2 minutes from $1, so it wasn't sent (reason: $3). Result of the previous turn: $4"
 ],
 [
  "^(.*?) 이전 실행 결과: ([\\s\\S]*?)$",
  "$1 Result of the previous turn: $2"
 ],
 [
  "^⏰ 조건 '(.*?)'의 '서버 시간 동기화' 주소에서 시각을 받지 못해 이 PC의 시계로 실행합니다\\. 조건 수정 창의 '고급 설정'에서 주소를 확인하세요$",
  "⏰ Couldn't get the time from the 'Sync with server time' address of condition '$1', so it runs on this PC's clock. Check the address under 'Advanced settings' in the condition editor"
 ],
 [
  "^조건 '(.*?)'의 '서버 시간 동기화' 주소에서 시각을 받지 못해 이 PC의 시계로 실행합니다\\. 조건 수정 창의 '고급 설정'에서 주소를 확인하세요$",
  "Couldn't get the time from the 'Sync with server time' address of condition '$1', so it runs on this PC's clock. Check the address under 'Advanced settings' in the condition editor"
 ],
 [
  "^배경 조건 감시 실패 \\(조건 '(.*?)'\\)$",
  "Background condition watch failed (condition '$1')"
 ],
 [
  "^(.*?)부터 ([\\d.,]+)분 동안 전송할 수 없어 전송하지 않았습니다 \\(이유: (.*?)\\)\\.$",
  "Couldn't send for $2 minutes from $1, so it wasn't sent (reason: $3)."
 ],
 [
  "^대기하는 사이 '(.*?)' 다시 켜기를 껐습니다 - 켜지 않습니다\\.$",
  "Re-enabling '$1' was turned off while waiting - it won't be turned on."
 ],
 [
  "^실행 순서 ([\\d.,]+)개 항목을 모두 삭제했습니다\\(반복 설정은 그대로\\)$",
  "Deleted all $1 run order items (repeat settings kept)"
 ],
 [
  "^매크로 안전 설정을 확인할 수 없어 실행을 중단했습니다: (.*?)$",
  "Couldn't check the workflow's safety settings, so the run was stopped: $1"
 ],
 [
  "^💬 '(.*?)'을\\(를\\) 수정했습니다\\. 🕘에서 되돌릴 수 있습니다\\.$",
  "💬 Fixed '$1'. You can revert it in 🕘."
 ],
 [
  "^AI 앱의 RUNNIVE 연결 설정 - 삭제하지 못했습니다\\((.*?)\\)$",
  "RUNNIVE connection settings in AI apps - couldn't remove them ($1)"
 ],
 [
  "^텍스트 판단의 max_length는 1~(.*?) 사이 정수여야 합니다$",
  "max_length of a text decision must be a whole number from 1 to $1"
 ],
 [
  "^변수 계산 실패: (.*?) — 텍스트에는 숫자 연산을 할 수 없습니다$",
  "Variable calculation failed: $1 - text can't do number math"
 ],
 [
  "^⚠️ 실행에 필요한 입력이 맞지 않아 시작하지 않았습니다: (.*?)$",
  "⚠️ The inputs needed to run don't match, so it didn't start: $1"
 ],
 [
  "^변수 '(.*?)'은\\(는\\) 비웠습니다\\(지난 값으로 잘못 가지 않게\\)\\.$",
  "Variable '$1' was cleared (so an old value isn't used by mistake)."
 ],
 [
  "^📁 '(.*?)': 원본과 목적지가 같은 파일입니다 — 건너뜁니다\\.$",
  "📁 '$1': the source and destination are the same file - skipping."
 ],
 [
  "^이미 있는 파일입니다: (.*?) \\(덮어쓰려면 '덮어쓰기'를 켜세요\\)$",
  "The file already exists: $1 (to overwrite, turn on 'Overwrite')"
 ],
 [
  "^'(.*?)': 명령이 제한 시간 안에 끝나지 않아 강제로 종료했습니다$",
  "'$1': the command didn't finish within the time limit, so it was ended"
 ],
 [
  "^정규식으로 다루기에는 텍스트가 너무 깁니다 \\(([\\d.,]+)자, 한도 ([\\d.,]+)자\\)\\.$",
  "The text is too long to handle with a regex ($1 chars, limit $2)."
 ],
 [
  "^AI가 없는 변수 '(.*?)'에 값을 입력하려 했습니다 - 무시합니다$",
  "The AI tried to set a value in a variable '$1' that doesn't exist - ignored"
 ],
 [
  "^✓ '(.*?)' 결과가 늦게 확인됐습니다 - 다시 누르지 않았습니다$",
  "✓ The result of '$1' was confirmed late - it wasn't pressed again"
 ],
 [
  "^(.*?) 줄의 끝에는 JSON 객체\\(\\{\\.\\.\\.\\}\\)가 와야 합니다\\((.*?)\\)\\.$",
  "The $1 line must end with a JSON object ({...}) ($2)."
 ],
 [
  "^managed browser의 by는 (.*?) 중 하나여야 합니다\\.$",
  "by for the managed browser must be one of $1."
 ],
 [
  "^\"(.*?)\": (.*?) 뒤에 찾을 대상 목록이 필요합니다\\. 예: (.*?) \\[\"(.*?)\"\\]$",
  "\"$1\": a list of targets to find is needed after $2. E.g. $3 [\"$4\"]"
 ],
 [
  "^🛡 앱 창에서만 변경하는 설정을 기본값으로 변경했습니다: (.*?)\\.$",
  "🛡 Settings you can only change in the app window were reset to defaults: $1."
 ],
 [
  "^⏰ '(.*?)' — 사용 한도가 아직 안 풀려 (.*?)에 다시 전송합니다\\.$",
  "⏰ '$1' - the usage limit hasn't reset yet, so it'll be sent again at $2."
 ],
 [
  "^실행 ([\\d.,]+)번 - 끝까지 (.*?)(.*?) · 실패 (.*?) · 직접 정지 (.*?)(.*?)(.*?)(.*?) \\(약 ([\\d.,]+)분\\)$",
  "$1 runs - to the end $2$3 · failed $4 · stopped by you $5$6$7$8 (about $9 min)"
 ],
 [
  "^🎹 단축키로 시작했습니다: (.*?) — 정지하려면 (.*?) 또는 ■ 정지$",
  "🎹 Started with a shortcut: $1 - to stop, press $2 or ■ Stop"
 ],
 [
  "^⚠️ (.*?)에 (.*?)로 RUNNIVE가 닫혀 '(.*?)' 실행이 정지했습니다\\.(.*?)$",
  "⚠️ RUNNIVE closed at $1 due to $2, so the '$3' run stopped.$4"
 ],
 [
  "^창을 기다릴 시간은 0보다 크고 ([\\d.,]+)초 이하로 입력해 주세요: (.*?)$",
  "Enter a window wait time more than 0 and at most $1 seconds: $2"
 ],
 [
  "^'(.*?)'을\\(를\\) 패키지의 (.*?)\\(으\\)로 변경했습니다\\. 변경 전 매크로는 버전에서 복원할 수 있습니다\\.$",
  "Replaced '$1' with the package's $2. You can restore the previous macro from Versions."
 ],
 [
  "^복원할 버전을 v2 형식으로 변환하지 못해 되돌리지 않았습니다: (.*?)$",
  "The version to revert to couldn't be converted to v2 text, so nothing was reverted: $1"
 ],
 [
  "^🤖 AI가 '(.*?)' 수정안을 냈습니다\\. 화면에서 확인하세요\\.$",
  "🤖 The AI proposed a fix for '$1'. Check it on screen."
 ],
 [
  "^'(.*?)'는 모르는 반복 방식입니다 \\(once 또는 daily\\)$",
  "'$1' is an unknown repeat type (once or daily)"
 ],
 [
  "^날짜 '(.*?)'을\\(를\\) 읽을 수 없습니다 \\(YYYY-MM-DD\\)$",
  "Can't read the date '$1' (YYYY-MM-DD)"
 ],
 [
  "^(.*?)\\. RUNNIVE 창을 내리거나 이동한 뒤 다시 실행하세요\\.$",
  "$1. Minimize or move the RUNNIVE window, then run again."
 ],
 [
  "^'(.*?)': 기다릴 창의 제목이나 프로그램 이름이 비어 있습니다$",
  "'$1': the title or program name of the window to wait for is empty"
 ],
 [
  "^(.*?)이\\(가\\) 창 안에 ([\\d.,]+)개 있어 어느 것인지 정할 수 없습니다\\.$",
  "There are $2 of $1 in the window, so it's unclear which one."
 ],
 [
  "^이 판단에 지정된 실행기\\((.*?)\\) 중 지금 연결된 것이 없습니다(.*?)$",
  "None of the sources set for this decision ($1) is connected now$2"
 ],
 [
  "^'(.*?)'의 성공 확인 조건을 찾을 수 없어 재시도를 건너뜁니다$",
  "The success check condition for '$1' wasn't found, so the retry is skipped"
 ],
 [
  "^'(.*?)'의 종류 '(.*?)'을\\(를\\) 알 수 없어 이 액션을 건너뜁니다$",
  "The type '$2' of '$1' is unknown, so this action is skipped"
 ],
 [
  "^🧩 앱 요소 (.*?): (.*?) \\(리허설에서는 찾거나 누르지 않습니다\\)$",
  "🧩 App element $1: $2 (not found or pressed in rehearsal)"
 ],
 [
  "^\"(.*?)\": 찾을 텍스트가 필요합니다\\. 예: text \\[\"확인\"\\]$",
  "\"$1\": text to find is needed. E.g. text [\"OK\"]"
 ],
 [
  "^on_timeout이 sequence이면 (.*?)=가 필요합니다\\.$",
  "If on_timeout is sequence, $1= is needed."
 ],
 [
  "^input \"(.*?)\"의 기본값은 on 또는 off여야 합니다: (.*?)$",
  "The default of input \"$1\" must be on or off: $2"
 ],
 [
  "^조건 \"(.*?)\"의 종류\\((.*?)\\)를 이 버전은 글로 적을 수 없습니다\\.$",
  "This version can't write the type ($2) of condition \"$1\" as text."
 ],
 [
  "^v2 형식을 만들었지만 다시 읽지 못했습니다\\(쓰기 오류\\): (.*?)$",
  "Made the v2 text but couldn't read it back (write error): $1"
 ],
 [
  "^앞뒤 공백을 제외하면 같은 입력 이름이 여러 개입니다: (.*?)$",
  "Several inputs have the same name once spaces are trimmed: $1"
 ],
 [
  "^PC 안 AI 모델 '(.*?)'은\\(는\\) 이미지를 볼 수 없습니다\\.$",
  "Local AI model '$1' can't see images."
 ],
 [
  "^스크롤 추가됨: \\((.*?), (.*?)\\)(.*?) — 계속 스크롤하거나, 완료했으면 ESC를 누르세요$",
  "Scroll added: ($1, $2)$3 - keep scrolling or press ESC when done"
 ],
 [
  "^사이클을 병합했습니다: '(.*?)'의 줄이 '(.*?)' 끝으로 갔습니다\\.$",
  "Merged the cycles: the lines of '$1' moved to the end of '$2'."
 ],
 [
  "^보조키는 ctrl/shift/alt만 사용할 수 있습니다: (.*?)$",
  "Only ctrl/shift/alt can be modifier keys: $1"
 ],
 [
  "^파일 이름이 너무 깁니다\\(([\\d.,]+)자\\)\\. ([\\d.,]+)자 이하로 줄여 주세요\\.$",
  "The file name is too long ($1 characters). Shorten it to $2 or fewer."
 ],
 [
  "^⚠️ '([\\s\\S]*?)'은\\(는\\) 끝까지 실행됐지만 확인할 것이 있습니다\n([\\s\\S]*?)([\\s\\S]*?)$",
  "⚠️ '$1' ran to the end, but there's something to check\n$2$3"
 ],
 [
  "^Windows가 시작 프로그램 설정을 받지 않았습니다: (.*?)$",
  "Windows didn't accept the startup app setting: $1"
 ],
 [
  "^✅ AI 앱의 RUNNIVE 연결 설정 - ([\\d.,]+)개 삭제했습니다$",
  "✅ RUNNIVE connection settings in AI apps - removed $1"
 ],
 [
  "^패키지가 손상되었거나 누가 수정했습니다\\(지문이 다름: (.*?)\\)\\.$",
  "The package is damaged or was modified (fingerprint differs: $1)."
 ],
 [
  "^알 수 없는 판단 실행기입니다: (.*?) \\(사용할 수 있는 값: (.*?)\\)$",
  "Unknown decision source: $1 (allowed values: $2)"
 ],
 [
  "^변수 조건 '(.*?)'이\\(가\\) 없는 변수 '(.*?)'을\\(를\\) 가리킵니다$",
  "Variable condition '$1' points to a variable '$2' that doesn't exist"
 ],
 [
  "^'(.*?)'의 녹화 데이터\\((.*?)\\)가 목록이 아니어서 기본값을 사용합니다$",
  "The recording data ($2) of '$1' isn't a list, so the default is used"
 ],
 [
  "^'(.*?)': 경로의 %를 해석하지 못해 입력한 그대로 사용합니다: (.*?)$",
  "'$1': couldn't interpret % in the path, so it's used as written: $2"
 ],
 [
  "^'(.*?)' 결과가 늦게 확인됐습니다 - 다시 누르지 않았습니다$",
  "The result of '$1' was confirmed late - it wasn't pressed again"
 ],
 [
  "^키 '(.*?)'를 떼지 못했습니다\\(눌린 채로 남을 수 있습니다\\)$",
  "Couldn't release key '$1' (it may stay pressed)"
 ],
 [
  "^match_mode은 any 또는 all이어야 합니다: (.*?)$",
  "match_mode must be any or all: $1"
 ],
 [
  "^압축을 푼 내용이 완전하지 않습니다\\(([\\d.,]+)번째 텍스트 부근\\)$",
  "When decoded, the content is cut off partway (around character $1)"
 ],
 [
  "^op=(.*?)에는 selector=\"CSS선택자\"가 필요합니다\\.$",
  "op=$1 needs selector=\"CSS selector\"."
 ],
 [
  "^\"(.*?)\": 대상 종류가 image 또는 text여야 합니다\\.$",
  "\"$1\": the target type must be image or text."
 ],
 [
  "^AI 판단의 max_length 값이 정수가 아닙니다: (.*?)$",
  "The max_length value of the AI decision isn't a whole number: $1"
 ],
 [
  "^order_loop의 count 값이 정수가 아닙니다: (.*?)$",
  "The count value of order_loop isn't a whole number: $1"
 ],
 [
  "^v2 형식을 다시 읽을 때 경고가 났습니다\\(쓰기 오류\\): (.*?)$",
  "A warning came up while reading back the v2 text (write error): $1"
 ],
 [
  "^'(.*?)' — 사용 한도가 아직 안 풀려 (.*?)에 다시 전송합니다\\.$",
  "'$1' - the usage limit hasn't reset yet, so it'll be sent again at $2."
 ],
 [
  "^🎥 AI가 요청한 녹화를 시작 전에 취소했습니다\\((.*?)\\)\\.$",
  "🎥 Canceled the recording the AI asked for before it started ($1)."
 ],
 [
  "^사이클 ([\\d.,]+)개를 모두 삭제하고 빈 '사이클 1'만 남겼습니다$",
  "Deleted all $1 cycles and left one empty 'Cycle 1'"
 ],
 [
  "^시각 '(.*?)'을\\(를\\) 읽을 수 없습니다 \\(예: 09:00\\)$",
  "Can't read the time '$1' (e.g. 09:00)"
 ],
 [
  "^알 수 없는 조건 종류입니다: (.*?) \\(사용할 수 있는 값: (.*?)\\)$",
  "Unknown condition type: $1 (allowed values: $2)"
 ],
 [
  "^여러 대상 판정은 any/all 중 하나여야 합니다: (.*?)$",
  "The multi-target rule must be any or all: $1"
 ],
 [
  "^'(.*?)'이\\(가\\) 이미 있습니다\\. 다른 이름을 입력해 주세요\\.$",
  "'$1' already exists. Enter another name."
 ],
 [
  "^'(.*?)'은\\(는\\) '정지 키 하나 더'\\((.*?)\\)와 같은 키입니다\\.$",
  "'$1' is the same key as 'Extra stop key' ($2)."
 ],
 [
  "^🖥 화면이 다시 보여 계속합니다\\(([\\d.,]+)초 대기했습니다\\)\\.$",
  "🖥 The screen is visible again, so it continues (waited $1s)."
 ],
 [
  "^'(.*?)'의 고정 대기 시간이 잘못되어 엔진 기본값을 사용합니다$",
  "The fixed wait time of '$1' is wrong, so the engine default is used"
 ],
 [
  "^'(.*?)'의 녹화 재생 배속이 잘못되어 1배속으로 실행합니다$",
  "The recording playback speed of '$1' is wrong, so it runs at 1x"
 ],
 [
  "^실행에 필요한 입력이 맞지 않아 시작하지 않았습니다: (.*?)$",
  "The inputs needed to run don't match, so it didn't start: $1"
 ],
 [
  "^'(.*?)'이\\(가\\) 있는지 확인하지 못했습니다\\(로그인 화면\\)\\.$",
  "Couldn't check whether '$1' is there (sign-in screen)."
 ],
 [
  "^'(.*?)': '(.*?)'이\\(가\\) 제한 시간 안에 끝나지 않았습니다\\.$",
  "'$1': '$2' didn't end within the time limit."
 ],
 [
  "^폴더는 크기를 잴 수 없습니다 - 파일을 지정하세요: (.*?)$",
  "A folder's size can't be measured - specify a file: $1"
 ],
 [
  "^'(.*?)': 원본과 목적지가 같은 파일입니다 — 건너뜁니다\\.$",
  "'$1': the source and destination are the same file - skipping."
 ],
 [
  "^🤖 (.*?)이\\(가\\) 답하지 못했습니다\\((.*?)\\) - (.*?)에게 질문합니다\\.(.*?)$",
  "🤖 $1 couldn't answer ($2) - asking $3.$4"
 ],
 [
  "^📌 고정한 답으로 진행: (.*?)(.*?) \\(AI·사용자에게 질문하지 않음\\)$",
  "📌 Going on with the locked-in answer: $1$2 (no AI or person asked)"
 ],
 [
  "^이미지 파일은 이미지 폴더 안의 것만 사용할 수 있습니다: (.*?)$",
  "Only image files inside the images folder can be used: $1"
 ],
 [
  "^스크롤 amount는 정수여야 합니다\\(소수점 없이\\): (.*?)$",
  "The scroll amount must be a whole number (no decimal point): $1"
 ],
 [
  "^op=(.*?)에는 결과를 저장할 into=\"변수\"가 필요합니다\\.$",
  "op=$1 needs into=\"variable\" to hold the result."
 ],
 [
  "^after 값이 올바르지 않습니다: \"(.*?)\" \\((.*?) 중 하나\\)$",
  "The after value isn't valid: \"$1\" (one of $2)"
 ],
 [
  "^부분 수정에 올 수 없는 명령입니다: \"(.*?)\" \\((.*?)만 가능\\)$",
  "This command can't be in a partial edit: \"$1\" (only $2)"
 ],
 [
  "^(.*?)이 꺼져 있습니다\\. 켜기만 하면 새 연결을 읽습니다\\.$",
  "$1 is closed. Just open it and it reads the new connection."
 ],
 [
  "^앱 창에서만 변경하는 설정을 기본값으로 변경했습니다: (.*?)\\.$",
  "Settings you can only change in the app window were reset to defaults: $1."
 ],
 [
  "^사용 한도가 아직 안 풀렸습니다\\. (.*?)에 다시 전송합니다\\.$",
  "The usage limit hasn't reset yet. Will send again at $1."
 ],
 [
  "^단축키로 시작했습니다: (.*?) — 정지하려면 (.*?) 또는 ■ 정지$",
  "Started with a shortcut: $1 - to stop, press $2 or ■ Stop"
 ],
 [
  "^'(.*?)' — 지정한 시각까지 대기합니다\\. 정지하려면 F10\\.$",
  "'$1' - waiting until the set time. Press F10 to stop."
 ],
 [
  "^(.*?)에 (.*?)로 RUNNIVE가 닫혀 '(.*?)' 실행이 정지했습니다\\.(.*?)$",
  "RUNNIVE closed at $1 due to $2, so the '$3' run stopped.$4"
 ],
 [
  "^(.*?) 따로 사이클로 분리했습니다\\. 반복 횟수를 정하세요\\.$",
  "Split $1 into its own cycle. Set the repeat count."
 ],
 [
  "^(.*?) 창의 제목이나 프로그램 이름 중 하나는 필요합니다\\.$",
  "Either the title or the program name of the window to $1 is needed."
 ],
 [
  "^전체 실행 항목의 사이클 번호가 올바르지 않습니다: (.*?)$",
  "Invalid cycle number in the run plan item: $1"
 ],
 [
  "^반복이 끝난 뒤 대기 시간이 올바르지 않습니다: (.*?)$",
  "Invalid wait time after the repeats finish: $1"
 ],
 [
  "^전체 실행 트리거의 조건 번호가 올바르지 않습니다: (.*?)$",
  "Invalid condition number in the run plan trigger: $1"
 ],
 [
  "^전체 실행 트리거의 시간 제한이 올바르지 않습니다: (.*?)$",
  "Invalid time limit in the run plan trigger: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) 이미 '(.*?)'의 단축키\\((.*?)\\)와 같은 키입니다\\.$",
  "'$1' is already the same key as the shortcut for '$2' ($3)."
 ],
 [
  "^이 실패는 매크로 '(.*?)'에서 발생했습니다\\. '(.*?)'이\\(가\\) 아니라 그 매크로의 수정안을 제출하세요\\.$",
  "This failure happened in the macro '$1'. Submit a fix for that macro, not for '$2'."
 ],
 [
  "^AI가 '(.*?)' 수정안을 냈습니다\\. 화면에서 확인하세요\\.$",
  "The AI proposed a fix for '$1'. Check it on screen."
 ],
 [
  "^AI 앱의 RUNNIVE 연결 설정 - ([\\d.,]+)개 삭제했습니다$",
  "RUNNIVE connection settings in AI apps - removed $1"
 ],
 [
  "^⚠️ (.*?) 이번 녹화는 맨 앞 창을 기준으로 저장합니다\\.$",
  "⚠️ $1 This recording is saved relative to the front window."
 ],
 [
  "^'(.*?)'의 랜덤 대기 범위가 잘못되어 고정 대기를 사용합니다$",
  "The random wait range of '$1' is wrong, so a fixed wait is used"
 ],
 [
  "^'(.*?)'의 수열 대기 설정이 잘못되어 고정 대기를 사용합니다$",
  "The sequential wait setting of '$1' is wrong, so a fixed wait is used"
 ],
 [
  "^📥 파일을 받았습니다: (.*?) \\(\\$\\{받은 파일\\}에 경로\\)$",
  "📥 Downloaded the file: $1 (path in ${받은 파일})"
 ],
 [
  "^⚙️ '(.*?)'이\\(가\\) 실행 중이 아닙니다 — 건너뜁니다\\.$",
  "⚙️ '$1' isn't running - skipping."
 ],
 [
  "^'(.*?)': '(.*?)'이\\(가\\) 제한 시간 안에 끝나지 않았습니다$",
  "'$1': '$2' didn't end within the time limit"
 ],
 [
  "^'(.*?)'이\\(가\\) 제한 시간\\(([\\d.,]+)초\\) 안에 끝나지 않았습니다\\.$",
  "'$1' didn't end within the time limit ($2s)."
 ],
 [
  "^📁 '(.*?)': 삭제할 것이 이미 없습니다 — 건너뜁니다\\.$",
  "📁 '$1': there's nothing left to delete - skipping."
 ],
 [
  "^'(.*?)': 닫을 창의 제목이나 프로그램 이름이 필요합니다$",
  "'$1': the title or program name of the window to close is needed"
 ],
 [
  "^앱 요소 (.*?): (.*?) \\(리허설에서는 찾거나 누르지 않습니다\\)$",
  "App element $1: $2 (not found or pressed in rehearsal)"
 ],
 [
  "^🔁 '(.*?)' 목록이 비어 있어 이 사이클을 건너뜁니다\\.$",
  "🔁 The '$1' list is empty, so this cycle is skipped."
 ],
 [
  "^window의 target은 (.*?) 중 하나여야 합니다: (.*?)$",
  "The target of window must be one of $1: $2"
 ],
 [
  "^사이클 안 트리거가 없는 조건\\(번호 (.*?)\\)을 가리킵니다\\.$",
  "Points to a condition with no trigger in a cycle (#$1)."
 ],
 [
  "^입력 '(.*?)'의 형식 (.*?)은\\(는\\) 선언 문법에 아직 없습니다$",
  "Input '$1' has type $2, which the declaration syntax doesn't support yet"
 ],
 [
  "^Claude Code 명령을 실행하지 못했습니다: (.*?)$",
  "Couldn't run the Claude Code command: $1"
 ],
 [
  "^중지 요청에 실패해 실행 상태를 계속 확인합니다: (.*?)$",
  "The stop request failed, so the run is still being watched: $1"
 ],
 [
  "^RUNNIVE 앱 브라우저에 연결하지 못했습니다: (.*?)$",
  "Couldn't connect to the RUNNIVE app browser: $1"
 ],
 [
  "^선택한 화면 영역을 이미지로 가져오지 못했습니다: (.*?)$",
  "Couldn't capture the selected screen area as an image: $1"
 ],
 [
  "^🤖 AI 에이전트가 매크로를 시작했습니다: (.*?) \\((.*?)\\)$",
  "🤖 An AI agent started a macro: $1 ($2)"
 ],
 [
  "^(.*?) 실패 \\(RUNNIVE 창이 계속 숨겨져 있습니다\\)$",
  "$1 failed (the RUNNIVE window stayed hidden)"
 ],
 [
  "^반복 횟수는 2부터 (.*?) 사이의 정수로 입력해 주세요\\.$",
  "Enter a whole number from 2 to $1 for the repeat count."
 ],
 [
  "^버전을 불러오지 못해 현재 매크로로 되돌렸습니다: (.*?)$",
  "Couldn't load the version, so it went back to the current macro: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) 끝까지 실행됐지만 확인할 것이 있습니다 (.*?)(.*?)$",
  "'$1' ran to the end, but there's something to check $2$3"
 ],
 [
  "^'(.*?)'을\\(를\\) 수정했습니다\\. 에서 되돌릴 수 있습니다\\.$",
  "Fixed '$1'. You can revert it in ."
 ],
 [
  "^🤖 AI 기록에서 새 매크로 '(.*?)'를 만들었습니다\\.$",
  "🤖 Made a new macro '$1' from the AI record."
 ],
 [
  "^승인 절차를 거치지 않은 AI 사용을 차단했습니다: (.*?)$",
  "Blocked an AI write that skipped approval: $1"
 ],
 [
  "^사용자가 시작한 실행: ([\\d.,]+)번 \\(본인 매크로 (.*?) · 연습 (.*?)\\)(.*?)$",
  "Runs by a person: $1 (own macros $2 · practice $3)$4"
 ],
 [
  "^(.*?) 판단에는 결과를 저장할 변수\\(into\\)가 필요합니다$",
  "A $1 decision needs a variable to hold the result (into)"
 ],
 [
  "^녹화를 마쳤습니다\\. 캡처된 이벤트 ([\\d.,]+)개를 확인하세요\\.$",
  "Recording finished. Check the $1 captured events."
 ],
 [
  "^대기 시간 수식을 계산하지 못해 기본값을 사용합니다: (.*?)$",
  "Couldn't calculate the wait time formula, so the default is used: $1"
 ],
 [
  "^⏳ '(.*?)': (.*?)이 이미 열려 있어 바로 진행합니다 \\((.*?)\\)$",
  "⏳ '$1': $2 is already open, so it moves on right away ($3)"
 ],
 [
  "^시스템 폴더나 드라이브 전체는 삭제할 수 없습니다: (.*?)$",
  "System folders or whole drives can't be deleted: $1"
 ],
 [
  "^🔤 '(.*?)'에서 텍스트를 읽지 못했습니다\\(OCR 오류\\)$",
  "🔤 Couldn't read text from '$1' (OCR error)"
 ],
 [
  "^🔍 '(.*?)': 대상을 화면에서 찾지 못했습니다 \\((.*?)\\)\\.$",
  "🔍 '$1': the target wasn't found on the screen ($2)."
 ],
 [
  "^'(.*?)'의 드래그 경로 점이 잘못되어 실행을 건너뜁니다$",
  "A point in the drag path of '$1' is wrong, so it's skipped"
 ],
 [
  "^capture의 from은 (.*?) 중 하나여야 합니다: (.*?)$",
  "The from of capture must be one of $1: $2"
 ],
 [
  "^text_edit의 op는 (.*?) 중 하나여야 합니다: (.*?)$",
  "The op of text_edit must be one of $1: $2"
 ],
 [
  "^sequence 안의 알 수 없는 명령입니다: \"(.*?)\"$",
  "Unknown command in sequence: \"$1\""
 ],
 [
  "^Codex가 답 없이 끝났습니다\\(종료 코드 (.*?)\\)\\. (.*?)$",
  "Codex ended without an answer (exit code $1). $2"
 ],
 [
  "^\\('(.*?)'은\\(는\\) PC 앞에서만 선택할 수 있습니다\\.\\)$",
  "('$1' can only be chosen at the PC.)"
 ],
 [
  "^AI가 요청한 녹화를 시작 전에 취소했습니다\\((.*?)\\)\\.$",
  "Canceled the recording the AI asked for before it started ($1)."
 ],
 [
  "^⚠️ (.*?) \\(지금은 맨 앞 창을 기준으로 잡았습니다\\)$",
  "⚠️ $1 (the front window was used as the reference for now)"
 ],
 [
  "^키보드 추가됨: (.*?) — 계속 누르거나 완료시 ESC$",
  "Keyboard added: $1 - keep pressing or press ESC when done"
 ],
 [
  "^🕊 다른 실행이 끝나 '(.*?)' 감시를 계속합니다\\.$",
  "🕊 The other run ended, so the '$1' watch resumes."
 ],
 [
  "^저장하지 못했습니다\\(원래 파일은 그대로입니다\\): (.*?)$",
  "Couldn't save (the original file is unchanged): $1"
 ],
 [
  "^RUNNIVE 안 브라우저 작업에 실패했습니다: (.*?)$",
  "The browser task inside RUNNIVE failed: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) 현재 매크로에 없는 신호 이름입니다\\.$",
  "'$1' isn't a signal name in the current macro."
 ],
 [
  "^AI 판단의 출력 형식은 (.*?) 중 하나여야 합니다: (.*?)$",
  "The AI decision output format must be one of $1: $2"
 ],
 [
  "^대기 시간은 0 이상의 유한한 숫자여야 합니다: (.*?)$",
  "The wait time must be a finite number of 0 or more: $1"
 ],
 [
  "^🔓 화면이 풀려 계속합니다\\(([\\d.,]+)초 대기했습니다\\)\\.$",
  "🔓 The screen is unlocked, so it continues (waited $1s)."
 ],
 [
  "^⚠️ (.*?)\\. 다른 창에 입력하지 않으려고 정지합니다\\.$",
  "⚠️ $1. Stopping so nothing is typed into another window."
 ],
 [
  "^화면이 다시 보여 계속합니다\\(([\\d.,]+)초 대기했습니다\\)\\.$",
  "The screen is visible again, so it continues (waited $1s)."
 ],
 [
  "^⏭ 백그라운드 트리거 ([\\d.,]+)개는 리허설에서 건너뜁니다\\.$",
  "⏭ $1 background triggers are skipped in rehearsal."
 ],
 [
  "^📰 업데이트로 변경된 규칙 때문일 수 있습니다: (.*?)$",
  "📰 This may be due to rules changed by an update: $1"
 ],
 [
  "^'(.*?)': 다룰 텍스트가 너무 깁니다 \\(([\\d.,]+)자, 한도 ([\\d.,]+)자\\)$",
  "'$1': the text to work on is too long ($2 chars, limit $3)"
 ],
 [
  "^'(.*?)': 다룰 텍스트에서 찾는 것을 찾지 못했습니다\\.$",
  "'$1': what to find wasn't found in the text."
 ],
 [
  "^(.*?)이\\(가\\) 답하지 못했습니다\\((.*?)\\) - (.*?)에게 질문합니다\\.(.*?)$",
  "$1 couldn't answer ($2) - asking $3.$4"
 ],
 [
  "^고정한 답으로 진행: (.*?)(.*?) \\(AI·사용자에게 질문하지 않음\\)$",
  "Going on with the locked-in answer: $1$2 (no AI or person asked)"
 ],
 [
  "^'(.*?)'의 재시도 설정이 잘못되어 재시도를 건너뜁니다$",
  "The retry setting of '$1' is wrong, so the retry is skipped"
 ],
 [
  "^‘창 안에서’의 자동 정렬이 실패했습니다: '(.*?)'\\.$",
  "‘In window’ auto-arrange failed: '$1'."
 ],
 [
  "^같은 이름이 여러 개이므로 @번호를 붙여야 합니다: (.*?)$",
  "Several share the same name, so use @number to point to one: $1"
 ],
 [
  "^알 수 없는 browser backend입니다: (.*?)$",
  "Unknown browser backend: $1"
 ],
 [
  "^(.*?) - click 또는 set 중 하나를 입력하세요\\.$",
  "$1 - write either click or set."
 ],
 [
  "^unit은 ms/s/m/h 중 하나여야 합니다: (.*?)$",
  "unit must be ms/s/m/h: $1"
 ],
 [
  "^작업 목록의 repeat 값이 숫자가 아닙니다: (.*?)$",
  "The task list's repeat value isn't a number: $1"
 ],
 [
  "^run cycle의 알 수 없는 옵션입니다: \"(.*?)\"$",
  "Unknown option for run cycle: \"$1\""
 ],
 [
  "^최신 MCP 계약 지문을 계산할 수 없습니다: (.*?)$",
  "Couldn't compute the latest MCP contract fingerprint: $1"
 ],
 [
  "^매크로 실행 상태 감시를 시작하지 못했습니다: (.*?)$",
  "Couldn't start monitoring the macro run: $1"
 ],
 [
  "^작업과 일치하는 매크로를 찾을 수 없습니다: (.*?)$",
  "No workflow matches the task: $1"
 ],
 [
  "^RUNNIVE 앱 브라우저를 켜지 못했습니다: (.*?)$",
  "Couldn't start the RUNNIVE app browser: $1"
 ],
 [
  "^Codex가 작업을 완료하지 못했습니다\\(종료 코드 (.*?)\\)\\. (.*?)$",
  "Codex couldn't finish (exit code $1). $2"
 ],
 [
  "^💳 (.*?) 사용 한도 - (.*?)에 풀리면 다시 질문합니다\\.$",
  "💳 $1 usage limit - will ask again when it resets at $2."
 ],
 [
  "^알 수 없는 전체 실행 항목 반복 방식입니다: (.*?)$",
  "Unknown run plan item repeat type: $1"
 ],
 [
  "^⚠️ 끝까지 실행됐지만 확인할 것이 있습니다: (.*?)\\.(.*?)$",
  "⚠️ It ran to the end, but there's something to check: $1.$2"
 ],
 [
  "^💬 말로 만든 작업 '(.*?)'을\\(를\\) 저장했습니다\\.$",
  "💬 Saved '$1', built from words."
 ],
 [
  "^패키지에 같은 이름의 파일이 두 번 있습니다: (.*?)$",
  "The package has two files with the same name: $1"
 ],
 [
  "^결과를 저장할 변수 '(.*?)'이\\(가\\) 매크로에 없습니다$",
  "The result variable '$1' isn't in the macro"
 ],
 [
  "^(.*?) 이번 녹화는 맨 앞 창을 기준으로 저장합니다\\.$",
  "$1 This recording is saved relative to the front window."
 ],
 [
  "^'(.*?)'의 대기 방식이 잘못되어 고정 대기를 사용합니다$",
  "The wait type of '$1' is wrong, so a fixed wait is used"
 ],
 [
  "^'(.*?)'의 반복 방식이 잘못되어 한 번만 실행합니다$",
  "The repeat type of '$1' is wrong, so it runs once"
 ],
 [
  "^'(.*?)'의 반복 횟수가 잘못되어 한 번만 실행합니다$",
  "The repeat count of '$1' is wrong, so it runs once"
 ],
 [
  "^'(.*?)'의 반복 시간이 잘못되어 한 번만 실행합니다$",
  "The repeat time of '$1' is wrong, so it runs once"
 ],
 [
  "^'(.*?)': 없는 변수를 사용해 실행하지 않았습니다$",
  "'$1': it uses a variable that doesn't exist, so it didn't run"
 ],
 [
  "^'(.*?)': 보안 키 보관함에서 보안 키를 찾지 못해 실행하지 않았습니다$",
  "'$1': the secret wasn't found, so it didn't run"
 ],
 [
  "^파일을 받았습니다: (.*?) \\(\\$\\{받은 파일\\}에 경로\\)$",
  "Downloaded the file: $1 (path in ${받은 파일})"
 ],
 [
  "^'(.*?)': (.*?)이 이미 열려 있어 바로 진행합니다 \\((.*?)\\)$",
  "'$1': $2 is already open, so it moves on right away ($3)"
 ],
 [
  "^'(.*?)'이\\(가\\) 실행 중이 아닙니다 — 건너뜁니다\\.$",
  "'$1' isn't running - skipping."
 ],
 [
  "^'(.*?)': 삭제할 것이 이미 없습니다 — 건너뜁니다\\.$",
  "'$1': there's nothing left to delete - skipping."
 ],
 [
  "^(.*?)이\\(가\\) 화면에 보이지 않아 누를 수 없습니다\\.$",
  "$1 isn't visible on screen, so it can't be pressed."
 ],
 [
  "^🪟 창 (.*?): (.*?) \\(리허설에서는 변경하지 않습니다\\)$",
  "🪟 Window $1: $2 (not touched in rehearsal)"
 ],
 [
  "^🖼 이미지 조건 \\(([\\d.,]+)개 중 (.*?), 유사도 임계값 (.*?)\\)$",
  "🖼 Image condition ($2 of $1, similarity threshold $3)"
 ],
 [
  "^'창 안에서' 창 '(.*?)'을\\(를\\) (.*?)찾지 못했습니다\\.(.*?)$",
  "The 'in window' window '$1' wasn't found $2.$3"
 ],
 [
  "^'창 안에서' 창을 복원하지 못했습니다: '(.*?)'\\.$",
  "Couldn't restore the 'in window' window: '$1'."
 ],
 [
  "^'(.*?)'의 드래그 경로가 잘못되어 실행을 건너뜁니다$",
  "The drag path of '$1' is wrong, so it's skipped"
 ],
 [
  "^'(.*?)' 목록이 비어 있어 이 사이클을 건너뜁니다\\.$",
  "The '$1' list is empty, so this cycle is skipped."
 ],
 [
  "^매크로 파일의 (.*?) 항목 형식이 올바르지 않습니다\\.$",
  "The $1 item in the macro file has the wrong format."
 ],
 [
  "^매크로 파일의 (.*?) 항목은 객체 목록이어야 합니다\\.$",
  "The $1 item in the macro file must be a list of objects."
 ],
 [
  "^QR을 만들었는데 다시 읽지 못함\\(읽은 값: (.*?)\\)$",
  "Made a QR code but couldn't read it back (value read: $1)"
 ],
 [
  "^\"(.*?)\" 줄에 이 문장이 모르는 옵션이 있습니다: (.*?)(.*?)$",
  "The \"$1\" line has an option this statement doesn't know: $2$3"
 ],
 [
  "^\"(.*?)\" 줄에서 사용되지 않은 옵션을 무시했습니다: (.*?)(.*?)$",
  "Ignored unused options in the \"$1\" line: $2$3"
 ],
 [
  "^좌표는 \"\\(x, y\\)\" 형식이어야 합니다: \\((.*?)\\)$",
  "The position must be in \"(x, y)\" format: ($1)"
 ],
 [
  "^browser의 op는 (.*?) 중 하나여야 합니다: (.*?)$",
  "The op of browser must be one of $1: $2"
 ],
 [
  "^process의 op는 (.*?) 중 하나여야 합니다: (.*?)$",
  "The op of process must be one of $1: $2"
 ],
 [
  "^on_no_match는 (.*?) 중 하나여야 합니다: (.*?)$",
  "on_no_match must be one of $1: $2"
 ],
 [
  "^index=는 정수이거나 all이어야 합니다: (.*?)$",
  "index= must be a whole number or all: $1"
 ],
 [
  "^input \"(.*?)\" 줄에 알 수 없는 값이 있습니다$",
  "The input \"$1\" line has an unknown value"
 ],
 [
  "^텍스트 크기 ([\\d.,]+)%에서 캡처한 이미지입니다\\(지금은 ([\\d.,]+)%\\)$",
  "The image was captured at text size $1% (now $2%)"
 ],
 [
  "^입력 이름 '(.*?)'에는 \\{ \\} \\$를 사용할 수 없습니다$",
  "Input name '$1' can't contain { } $"
 ],
 [
  "^agent_cli\\.py를 읽을 수 없습니다: (.*?)$",
  "Couldn't read agent_cli.py: $1"
 ],
 [
  "^간단 단계를 \\.ams로 번역하지 못했습니다: (.*?)$",
  "Couldn't translate the simple steps into .ams: $1"
 ],
 [
  "^알 수 없는 매크로 메타데이터 필드입니다: (.*?)$",
  "Unknown workflow metadata field: $1"
 ],
 [
  "^…\\(전체 (\\d+)자 중 앞 (\\d+)자\\)$",
  "…(first $2 of $1 characters)"
 ],
 [
  "^질문에 사용한 (.*?) 값을 찾지 못해 AI에게 질문하지 않았습니다\\. 변수 이름을 확인하세요\\. 변수가 아닌 텍스트이면 (.*?) 형식으로 입력하세요\\.$",
  "Didn't ask AI because the value of $!1 used in the question was not found. Check the variable name. If it's plain text, not a variable, type it as $!2."
 ],
 [
  "^질문에 비밀 입력 (.*?) 항목이 있어 AI에게 질문하지 않았습니다\\. 비밀 입력은 AI에게 전송하지 않습니다\\.$",
  "Didn't ask AI because the question contains the secret input $!1. Secret inputs are not sent to AI."
 ],
 [
  "^AI에게 전송하지 않았습니다\\. (.*?)$",
  "Not sent to AI. $1"
 ],
 [
  "^⚠️ 알림의 내용을 전송하지 않았습니다\\. (.*?)$",
  "⚠️ The notification was sent without its content. $1"
 ],
 [
  "^주간 일지를 전송하지 않았습니다\\. (.*?)$",
  "The weekly log was not sent. $1"
 ],
 [
  "^보안 키 보관함 파일을 읽을 수 없어 보안 키를 가리지 못합니다\\. RUNNIVE를 다시 실행해도 같으면 이 파일을 다른 폴더로 옮기고 보안 키를 다시 저장하세요: (.*?)$",
  "Saved secrets can't be hidden because the secrets file can't be read. If it's the same after restarting RUNNIVE, move this file to another folder and save your secrets again: $!1"
 ],
 [
  "^📱 텔레그램으로 사진이 도착했는지 확인하지 못해 질문을 텍스트로 다시 전송합니다: (.*?)$",
  "📱 Couldn't confirm whether the photo arrived on Telegram, sending the question again as text: $1"
 ],
 [
  "^📱 텔레그램으로 사진을 전송하지 못해 질문만 전송합니다: (.*?)$",
  "📱 Couldn't send the photo to Telegram, sending only the question: $1"
 ],
 [
  "^실패한 매크로: (.*?)$",
  "Macro that failed: $!1"
 ],
 [
  "^수정할 매크로: (.*?)$",
  "Macro to fix: $!1"
 ],
 [
  "^로그인 유지 표시 파일을 수정하지 못했습니다: (.*?)$",
  "Couldn't update the stay-signed-in marker file: $1"
 ],
 [
  "^관리형 브라우저가 지원하지 않는 동작입니다: (.*?)$",
  "The managed browser doesn't support this action: $1"
 ],
 [
  "^📱 텔레그램으로 질문을 전송하지 못했습니다: (.*?)$",
  "📱 Couldn't send the question to Telegram: $1"
 ],
 [
  "^같은 대상이 여러 곳이라 하나를 선택한 클릭 ([\\d.,]+)번$",
  "$1 clicks that picked one of several matching targets"
 ],
 [
  "^⚠️ 실행 로그를 자동 저장하지 못했습니다: (.*?)$",
  "⚠️ Couldn't auto-save the run log: $1"
 ],
 [
  "^🖼 '(.*?)'의 화면 보기를 승인하지 않았습니다\\.$",
  "🖼 Didn't allow '$1' to view the screen."
 ],
 [
  "^AI 에이전트가 매크로를 시작했습니다: (.*?) \\((.*?)\\)$",
  "An AI agent started a macro: $1 ($2)"
 ],
 [
  "^'(.*?)'은\\(는\\) 이미 RUNNIVE 단축키입니다\\.$",
  "'$1' is already a RUNNIVE shortcut."
 ],
 [
  "^✍️ AI가 요청한 '(.*?)' 저장을 거절했습니다\\.$",
  "✍️ Declined the AI's request to save '$1'."
 ],
 [
  "^로그인 뒤 다시 켜기를 켜지 못했습니다 - (.*?)\\.$",
  "Couldn't turn on re-enable after sign-in - $1."
 ],
 [
  "^AI 기록에서 새 매크로 '(.*?)'를 만들었습니다\\.$",
  "Made a new macro '$1' from the AI record."
 ],
 [
  "^⚠️ 로그인할 때 켜기 - 끄지 못했습니다\\((.*?)\\)$",
  "⚠️ Start at sign-in - couldn't turn it off ($1)"
 ],
 [
  "^결과를 저장할 변수 이름이 올바르지 않습니다: (.*?)$",
  "The result variable name isn't valid: $1"
 ],
 [
  "^요일 번호 (.*?)은\\(는\\) 0\\(월\\)~6\\(일\\) 밖입니다$",
  "Day number $1 is outside 0 (Mon) to 6 (Sun)"
 ],
 [
  "^변수 조건 '(.*?)'의 포함 비교값이 비어 있습니다$",
  "The contains value of variable condition '$1' is empty"
 ],
 [
  "^백그라운드 트리거 ([\\d.,]+)개는 리허설에서 건너뜁니다\\.$",
  "$1 background triggers are skipped in rehearsal."
 ],
 [
  "^🔴 녹화를 다시 시작했습니다\\. \\(([\\d.,]+)개 캡처됨\\)$",
  "🔴 Recording resumed. ($1 captured)"
 ],
 [
  "^'(.*?)'의 녹화 (.*?)이\\(가\\) 잘못되어 기본값을 사용합니다$",
  "The recording $2 of '$1' is wrong, so the default is used"
 ],
 [
  "^⚠️ (.*?)그런 변수가 없어 텍스트 그대로 둡니다: (.*?)$",
  "⚠️ $1No such variable, so it's left as literal text: $2"
 ],
 [
  "^'(.*?)'에 맞는 것을 페이지에서 찾지 못했습니다\\.$",
  "Nothing matching '$1' was found on the page."
 ],
 [
  "^'(.*?)': 창의 위치와 크기를 이동하지 못했습니다\\.$",
  "'$1': couldn't move or resize the window."
 ],
 [
  "^'(.*?)'에서 텍스트를 읽지 못했습니다\\(OCR 오류\\)$",
  "Couldn't read text from '$1' (OCR error)"
 ],
 [
  "^📨 '(.*?)' 신호로 진행합니다 \\(([\\d.,]+)초 전에 받음\\)$",
  "📨 Going on with the '$1' signal (received $2s ago)"
 ],
 [
  "^⚠️ '(.*?)' 확인 실패 \\('(.*?)' (.*?)\\) — (.*?)/(.*?) 재시도$",
  "⚠️ '$1' check failed ('$2' $3) - retry $4/$5"
 ],
 [
  "^'(.*?)': 대상을 화면에서 찾지 못했습니다 \\((.*?)\\)\\.$",
  "'$1': the target wasn't found on the screen ($2)."
 ],
 [
  "^'(.*?)'을\\(를\\) ([\\d.,]+)초 대기했지만 (.*?) 않아 넘어갔습니다$",
  "Waited $2s for '$1', but it $3, so it moved on"
 ],
 [
  "^⌨ 한/영을 녹화할 때처럼 '(.*?)'으로 맞췄습니다$",
  "⌨ Set Korean/English input to '$1', as when recorded"
 ],
 [
  "^⏱ 사이클 '(.*?)' 반복이 다 끝난 뒤 ([\\d.,]+)초 대기$",
  "⏱ Wait $2s after all repeats of cycle '$1' finish"
 ],
 [
  "^(.*?) 값은 \"1\\.5s\"처럼 s로 끝나야 합니다: (.*?)$",
  "The $1 value must end with s, like \"1.5s\": $2"
 ],
 [
  "^(.*?) browser는 op=(.*?)를 지원하지 않습니다\\.$",
  "The $1 browser doesn't support op=$2."
 ],
 [
  "^window의 op는 (.*?) 중 하나여야 합니다: (.*?)$",
  "The op of window must be one of $1: $2"
 ],
 [
  "^op=(.*?)에는 find=\"찾을글자\"가 필요합니다\\.$",
  "op=$1 needs find=\"text to find\"."
 ],
 [
  "^\"(.*?)\": threshold=는 숫자여야 합니다\\.$",
  "\"$1\": threshold= must be a number."
 ],
 [
  "^input \"(.*?)\"의 기본값은 숫자여야 합니다: (.*?)$",
  "The default of input \"$1\" must be a number: $2"
 ],
 [
  "^변수 '(.*?)'의 값을 숫자로 읽을 수 없습니다: (.*?)$",
  "Can't read the value of variable '$1' as a number: $2"
 ],
 [
  "^AI 앱 설정 파일을 확인할 수 없습니다: (.*?)$",
  "Couldn't check the AI app's settings file: $1"
 ],
 [
  "^매크로를 저장할 글로 만들지 못했습니다: (.*?)$",
  "Couldn't turn the workflow into text to save: $1"
 ],
 [
  "^RUNNIVE 시작 실패 보고서\n\n오류: ([\\s\\S]*?)\n([\\s\\S]*?)$",
  "RUNNIVE startup failure report\n\nError: $1\n$2"
 ],
 [
  "^PC 안 AI가 ([\\d.,]+)초 안에 답하지 않았습니다\\.$",
  "The local AI didn't answer within $1 seconds."
 ],
 [
  "^모델 이름을 입력해 주세요\\. 받아 둔 모델: (.*?)$",
  "Enter a model name. Downloaded models: $1"
 ],
 [
  "^'(.*?)'은\\(는\\) 입력할 수 있는 칸이 아닙니다\\.$",
  "'$1' isn't a field you can type in."
 ],
 [
  "^(.*?) \\(지금은 맨 앞 창을 기준으로 잡았습니다\\)$",
  "$1 (the front window was used as the reference for now)"
 ],
 [
  "^다른 실행이 끝나 '(.*?)' 감시를 계속합니다\\.$",
  "The other run ended, so the '$1' watch resumes."
 ],
 [
  "^성공 확인 조건 번호가 올바르지 않습니다: (.*?)$",
  "Invalid success check condition number: $1"
 ],
 [
  "^창을 기다릴 시간은 0~([\\d.,]+)초로 입력해 주세요: (.*?)$",
  "Enter a window wait time from 0 to $1 seconds: $2"
 ],
 [
  "^알 수 없는 '찾지 못했을 때' 동작입니다: (.*?)$",
  "Unknown 'when not found' action: $1"
 ],
 [
  "^변수 비교 연산자는 (.*?) 중 하나여야 합니다: (.*?)$",
  "The variable comparison operator must be one of $1: $2"
 ],
 [
  "^🤖 AI 판단 ([\\d.,]+)개의 질문 위치를 변경했습니다\\.$",
  "🤖 Changed who to ask for $1 AI decisions."
 ],
 [
  "^⚠️ '([\\s\\S]*?)' 실행이 실패로 정지했습니다([\\s\\S]*?)\n([\\s\\S]*?)이유: ([\\s\\S]*?)$",
  "⚠️ The '$1' run stopped on failure$2\n$3Reason: $4"
 ],
 [
  "^이 내용으로는 매크로를 만들 수 없습니다: (.*?)$",
  "A macro can't be made from this: $1"
 ],
 [
  "^([\\s\\S]*?)\n\n이제 이 폴더 전체를 삭제하세요\\.([\\s\\S]*?)$",
  "$1\n\nNow just delete this whole folder.$2"
 ],
 [
  "^🖼 '(.*?)'의 이미지 한 장을 읽지 못했습니다$",
  "🖼 Couldn't read one image for '$1'"
 ],
 [
  "^조건 '(.*?)'의 검색 범위가 현재 화면 밖입니다$",
  "The search area of condition '$1' is off the current screen"
 ],
 [
  "^화면이 풀려 계속합니다\\(([\\d.,]+)초 대기했습니다\\)\\.$",
  "The screen is unlocked, so it continues (waited $1s)."
 ],
 [
  "^(.*?)\\. 다른 창에 입력하지 않으려고 정지합니다\\.$",
  "$1. Stopping so nothing is typed into another window."
 ],
 [
  "^업데이트로 변경된 규칙 때문일 수 있습니다: (.*?)$",
  "This may be due to rules changed by an update: $1"
 ],
 [
  "^'(.*?)': 실행할 프로그램 경로가 비어 있습니다$",
  "'$1': the program path to run is empty"
 ],
 [
  "^🪟 '(.*?)': (.*?)이 표시되기를 기다립니다\\(최대 ([\\d.,]+)초\\)$",
  "🪟 '$1': waiting for $2 to open (up to $3s)"
 ],
 [
  "^정해 둔 시간\\(([\\d.,]+)초\\) 안에 끝나지 않았습니다\\.$",
  "Didn't finish within the set time ($1s)."
 ],
 [
  "^'(.*?)': 창을 (.*?) 상태로 만들지 못했습니다 \\((.*?)\\)$",
  "'$1': couldn't make the window $2 ($3)"
 ],
 [
  "^'(.*?)': 창을 맨 앞으로 가져오지 못했습니다\\.$",
  "'$1': couldn't bring the window to the front."
 ],
 [
  "^'(.*?)': 창의 위치와 크기를 이동하지 못했습니다$",
  "'$1': couldn't move or resize the window"
 ],
 [
  "^🪟 닫을 창이 없습니다\\((.*?)\\) — 건너뜁니다\\.$",
  "🪟 No window to close ($1) - skipping."
 ],
 [
  "^🔁 실패한 액션을 다시 시도합니다\\(([\\d.,]+)번째\\)\\.$",
  "🔁 Retrying the failed action (attempt $1)."
 ],
 [
  "^🪟 '(.*?)' 창이 표시되기를 기다립니다\\(최대 ([\\d.,]+)초\\)$",
  "🪟 Waiting for the '$1' window to open (up to $2s)"
 ],
 [
  "^⚠️ 사이클 '(.*?)'에서 실행할 것이 없습니다\\.(.*?)$",
  "⚠️ There's nothing to run in cycle '$1'.$2"
 ],
 [
  "^op=(.*?)에는 dest=\"목적지\"가 필요합니다\\.$",
  "op=$1 needs dest=\"destination\"."
 ],
 [
  "^\"(.*?)\": 찾을 이미지 파일 이름이 필요합니다\\.$",
  "\"$1\": an image file name to find is needed."
 ],
 [
  "^var_expr 수식이 올바르지 않습니다: (.*?)$",
  "The var_expr formula isn't valid: $1"
 ],
 [
  "^repeat 횟수는 1 이상이어야 합니다: (.*?)$",
  "The repeat count must be 1 or more: $1"
 ],
 [
  "^사이클 안에서 알 수 없는 명령입니다: \"(.*?)\"$",
  "Unknown command inside a cycle: \"$1\""
 ],
 [
  "^조건 '(.*?)'을\\(를\\) 아무 데서도 사용하지 않습니다$",
  "Condition '$1' isn't used anywhere"
 ],
 [
  "^변수 '(.*?)'을\\(를\\) 아무 데서도 사용하지 않습니다$",
  "Variable '$1' isn't used anywhere"
 ],
 [
  "^기존 사이클 '(.*?)'의 내용 전체를 변경했습니다$",
  "Replaced the whole content of the existing cycle '$1'"
 ],
 [
  "^입력 '(.*?)'은 필수가 아닌데 기본값이 없습니다$",
  "Input '$1' isn't required but has no default value"
 ],
 [
  "^앱 질문 창에서 사용자의 답을 기다립니다: (.*?)$",
  "Waiting for a person's answer in the app's question window: $1"
 ],
 [
  "^현재 매크로에 정의되지 않은 신호입니다: (.*?)$",
  "This signal isn't defined in the current macro: $1"
 ],
 [
  "^지난번 실행이 제대로 닫히지 않았습니다: (.*?)(.*?)$",
  "The last session didn't close properly: $1$2"
 ],
 [
  "^(.*?) 사용 한도 - (.*?)에 풀리면 다시 질문합니다\\.$",
  "$1 usage limit - will ask again when it resets at $2."
 ],
 [
  "^'(.*?)'이\\(가\\) ([\\d.,]+)초 안에 나타나지 않았습니다\\.$",
  "'$1' didn't appear within $2 seconds."
 ],
 [
  "^📱 텔레그램에서 '(.*?)'\\(으\\)로 답했습니다\\.$",
  "📱 Answered '$1' in Telegram."
 ],
 [
  "^RUNNIVE 실행 로그 - (.*?)에 저장, ([\\d.,]+)건$",
  "RUNNIVE run log - saved at $1, $2 entries"
 ],
 [
  "^💾 실행 로그 ([\\d.,]+)건을 자동 저장했습니다: (.*?)$",
  "💾 Auto-saved $1 run log entries: $2"
 ],
 [
  "^'(.*?)' 반복이 다 끝난 뒤 ([\\d.,]+)초 대기합니다\\.$",
  "Waits $2s after all repeats of '$1' finish."
 ],
 [
  "^트리거의 시간 제한이 올바르지 않습니다: (.*?)$",
  "Invalid trigger time limit: $1"
 ],
 [
  "^알 수 없는 실행 순서 반복 방식입니다: (.*?)$",
  "Unknown run order repeat type: $1"
 ],
 [
  "^알 수 없는 전체 실행 항목 종류입니다: (.*?)$",
  "Unknown run plan item type: $1"
 ],
 [
  "^💼 전체 백업을 만들었습니다\\(파일 ([\\d.,]+)개\\)\\.$",
  "💼 Made a full backup ($1 files)."
 ],
 [
  "^끝까지 실행됐지만 확인할 것이 있습니다: (.*?)\\.(.*?)$",
  "It ran to the end, but there's something to check: $1.$2"
 ],
 [
  "^매크로 단축키는 ([\\d.,]+)개까지 정할 수 있습니다\\.$",
  "You can set up to $1 macro shortcuts."
 ],
 [
  "^말로 만든 작업 '(.*?)'을\\(를\\) 저장했습니다\\.$",
  "Saved '$1', built from words."
 ],
 [
  "^패키지에 받을 수 없는 파일이 있습니다: (.*?)$",
  "The package has a file that can't be accepted: $1"
 ],
 [
  "^등록된 이미지 ([\\d.,]+)장에 무늬가 없습니다\\(단색\\)$",
  "The $1 registered images have no pattern (solid color)"
 ],
 [
  "^🔴 녹화 중 \\(0개 이벤트 캡처됨\\)(.*?)$",
  "🔴 Recording... (0 events captured)$1"
 ],
 [
  "^'(.*?)': 알 수 없는 브라우저 동작입니다: (.*?)$",
  "'$1': unknown browser action: $2"
 ],
 [
  "^🔑 '(.*?)': 로그인 화면으로 보입니다\\((.*?)\\)\\.$",
  "🔑 '$1': it looks like a sign-in screen ($2)."
 ],
 [
  "^⏳ '(.*?)': (.*?)이 표시되기를 기다립니다\\(최대 ([\\d.,]+)초\\)$",
  "⏳ '$1': waiting for $2 to open (up to $3s)"
 ],
 [
  "^'(.*?)': 알 수 없는 프로그램 동작입니다: (.*?)$",
  "'$1': unknown program action: $2"
 ],
 [
  "^'(.*?)': 창에 닫기 요청을 전송하지 못했습니다$",
  "'$1': couldn't send a close request to the window"
 ],
 [
  "^괄호 ([\\d.,]+)번이 정규식에 없습니다\\(괄호는 ([\\d.,]+)개\\)\\.$",
  "Group $1 isn't in the regex (there are $2 groups)."
 ],
 [
  "^창 (.*?): (.*?) \\(리허설에서는 변경하지 않습니다\\)$",
  "Window $1: $2 (not touched in rehearsal)"
 ],
 [
  "^이미지 조건 \\(([\\d.,]+)개 중 (.*?), 유사도 임계값 (.*?)\\)$",
  "Image condition ($2 of $1, similarity threshold $3)"
 ],
 [
  "^한/영을 녹화할 때처럼 '(.*?)'으로 맞췄습니다$",
  "Set Korean/English input to '$1', as when recorded"
 ],
 [
  "^사이클 '(.*?)' 반복이 다 끝난 뒤 ([\\d.,]+)초 대기$",
  "Wait $2s after all repeats of cycle '$1' finish"
 ],
 [
  "^([\\s\\S]*?)\n\n진단 파일이 있는 폴더를 여시겠습니까\\?$",
  "$1\n\nOpen the folder with the diagnostics file?"
 ],
 [
  "^(.*?)는 true 또는 false여야 합니다: (.*?)$",
  "$1 must be true or false: $2"
 ],
 [
  "^intervals 값이 숫자가 아닙니다: (.*?)$",
  "An intervals value isn't a number: $1"
 ],
 [
  "^on_error는 (.*?) 중 하나여야 합니다: (.*?)$",
  "on_error must be one of $1: $2"
 ],
 [
  "^file의 op는 (.*?) 중 하나여야 합니다: (.*?)$",
  "The op of file must be one of $1: $2"
 ],
 [
  "^threshold 값이 숫자가 아닙니다: (.*?)$",
  "The threshold value isn't a number: $1"
 ],
 [
  "^(.*?) 모드에서 캡처한 이미지입니다\\(지금은 (.*?) 모드\\)$",
  "The image was captured in $1 mode (now $2 mode)"
 ],
 [
  "^이 매크로에 선언되지 않은 입력입니다: (.*?)$",
  "This input isn't declared in this workflow: $1"
 ],
 [
  "^복구 방법 저장소를 읽을 수 없습니다: (.*?)$",
  "Couldn't read the recovery store: $1"
 ],
 [
  "^RUNNIVE 매크로 파일이 아닙니다: (.*?)$",
  "Not a RUNNIVE macro file: $1"
 ],
 [
  "^매크로에서 사용하지 않는 입력값입니다: (.*?)$",
  "This input isn't used by the macro: $1"
 ],
 [
  "^변수 '(.*?)'에는 유한한 숫자가 필요합니다\\.$",
  "Variable '$1' needs a finite number."
 ],
 [
  "^지원하지 않는 출력 source입니다: (.*?)$",
  "Unsupported output source: $1"
 ],
 [
  "^요청한 실행 결과를 만들지 못했습니다: (.*?)$",
  "Couldn't produce the requested run result: $1"
 ],
 [
  "^변경된 매크로를 검증할 수 없습니다: (.*?)$",
  "Couldn't validate the changed workflow: $1"
 ],
 [
  "^같은 이름의 매크로가 이미 있습니다: (.*?)$",
  "A workflow with the same name already exists: $1"
 ],
 [
  "^매크로 카탈로그를 읽을 수 없습니다: (.*?)$",
  "Couldn't read the workflow catalog: $1"
 ],
 [
  "^PC 안 AI 주소를 읽지 못했습니다: (.*?)$",
  "Couldn't read the local AI address: $1"
 ],
 [
  "^답이 정해진 JSON 형식이 아닙니다: (.*?)$",
  "The answer isn't in the expected JSON shape: $1"
 ],
 [
  "^(.*?)은\\(는\\) 사용 한도에 도달해 (.*?)까지 사용할 수 없습니다\\.$",
  "$1 hit its usage limit and is paused until $2."
 ],
 [
  "^이어가기를 전송할 수 없는 실행기입니다: (.*?)$",
  "This source can't receive a hand-off: $1"
 ],
 [
  "^⏰ 예약을 확인하다 문제가 생겼습니다: (.*?)$",
  "⏰ A problem came up while checking schedules: $1"
 ],
 [
  "^텔레그램으로 질문을 전송하지 못했습니다: (.*?)$",
  "Couldn't send the question to Telegram: $1"
 ],
 [
  "^이 AI 연결에는 '(.*?)' 권한이 없습니다\\.$",
  "This AI connection doesn't have the '$1' permission."
 ],
 [
  "^실행 로그를 자동 저장하지 못했습니다: (.*?)$",
  "Couldn't auto-save the run log: $1"
 ],
 [
  "^'(.*?)'의 화면 보기를 승인하지 않았습니다\\.$",
  "Didn't allow '$1' to view the screen."
 ],
 [
  "^🧾 실패 분석 패키지를 저장했습니다: (.*?)$",
  "🧾 Saved the failure analysis package: $1"
 ],
 [
  "^— (.*?)은\\(는\\) 이동할 위치가 없어 빠졌습니다$",
  "- $1 had nowhere to move and was dropped"
 ],
 [
  "^재시도 제한 시간이 올바르지 않습니다: (.*?)$",
  "Invalid retry time limit: $1"
 ],
 [
  "^최대 재시도 횟수가 올바르지 않습니다: (.*?)$",
  "Invalid maximum retry count: $1"
 ],
 [
  "^알 수 없는 '찾지 못하면' 설정입니다: (.*?)$",
  "Unknown 'if not found' setting: $1"
 ],
 [
  "^알 수 없는 '실행한 뒤' 동작입니다: (.*?)$",
  "Unknown 'after running' action: $1"
 ],
 [
  "^\\(이 조건을 사용하던 (.*?)도 함께 정리했습니다\\)$",
  "(also cleaned up the $1 that used this condition)"
 ],
 [
  "^📥 패키지를 '(.*?)'\\(으\\)로 저장했습니다\\.$",
  "📥 Saved the package as '$1'."
 ],
 [
  "^↩ '(.*?)'을\\(를\\) (.*?) 시점으로 복원했습니다\\.$",
  "↩ Reverted '$1' to $2."
 ],
 [
  "^🩹 복구 방법 '(.*?)'을\\(를\\) 사용한 실행이 (.*?)$",
  "🩹 The run using recovery '$1' $2"
 ],
 [
  "^✍️ AI가 매크로를 저장·수정할 때: (.*?)$",
  "✍️ When the AI saves or edits a macro: $1"
 ],
 [
  "^✍️ '(.*?)'을\\(를\\) 저장하지 못했습니다: (.*?)$",
  "✍️ Couldn't save '$1': $2"
 ],
 [
  "^AI가 요청한 '(.*?)' 저장을 거절했습니다\\.$",
  "Declined the AI's request to save '$1'."
 ],
 [
  "^실패 분석 이력은 저장하지 못했습니다: (.*?)$",
  "Couldn't save the failure analysis history: $1"
 ],
 [
  "^⏰ 예약 '(.*?)'을\\(를\\) 만들었습니다 \\((.*?)\\)\\.$",
  "⏰ Made schedule '$1' ($2)."
 ],
 [
  "^로그인할 때 켜기 - 끄지 못했습니다\\((.*?)\\)$",
  "Start at sign-in - couldn't turn it off ($1)"
 ],
 [
  "^서버가 종료됐습니다\\(종료 코드 (.*?)\\)\\.$",
  "The server shut itself down (exit code $1)."
 ],
 [
  "^등록된 이미지 ([\\d.,]+)장을 모두 읽지 못했습니다$",
  "Couldn't read any of the $1 registered images"
 ],
 [
  "^다음 회차\\((.*?)\\) (.*?)\\((.*?)\\) (.*?)에 다시 대기합니다\\.$",
  "It waits again for the next one ($1) $2 ($3) $4."
 ],
 [
  "^🔴 녹화 중 \\(([\\d.,]+)개 이벤트 캡처됨\\)$",
  "🔴 Recording... ($1 events captured)"
 ],
 [
  "^녹화한 내용을 버렸습니다\\. \\(이벤트 ([\\d.,]+)개\\)$",
  "Discarded the recording. ($1 events)"
 ],
 [
  "^녹화가 화면 녹화 액션으로 추가되었습니다(.*?)\\.$",
  "The recording was added as a screen recording action$1."
 ],
 [
  "^녹화를 다시 시작했습니다\\. \\(([\\d.,]+)개 캡처됨\\)$",
  "Recording resumed. ($1 captured)"
 ],
 [
  "^(.*?)그런 변수가 없어 텍스트 그대로 둡니다: (.*?)$",
  "$1No such variable, so it's left as literal text: $2"
 ],
 [
  "^주소에 '(.*?)'가 든 탭을 찾지 못했습니다\\.$",
  "No tab with '$1' in its address was found."
 ],
 [
  "^'(.*?)': 창을 (.*?) 상태로 만들지 못했습니다\\.$",
  "'$1': couldn't make the window $2."
 ],
 [
  "^후보 '(.*?)'이\\(가\\) 빈 값으로 펼쳐졌습니다$",
  "Option '$1' expanded to an empty value"
 ],
 [
  "^'(.*?)' 신호로 진행합니다 \\(([\\d.,]+)초 전에 받음\\)$",
  "Going on with the '$1' signal (received $2s ago)"
 ],
 [
  "^'(.*?)' 확인 실패 \\('(.*?)' (.*?)\\) — (.*?)/(.*?) 재시도$",
  "'$1' check failed ('$2' $3) - retry $4/$5"
 ],
 [
  "^⚠️ (.*?) \\(실제 실행이면 여기서 정지합니다\\)$",
  "⚠️ $1 (a real run would stop here)"
 ],
 [
  "^🔁 '(.*?)'의 (.*?)\\. 서로 다른 이름을 사용하세요$",
  "🔁 In '$1', $2. Use different names"
 ],
 [
  "^🔁 목록 ([\\d.,]+)개를 하나씩 실행합니다 \\('(.*?)'\\)\\.$",
  "🔁 Going through the $1 items one by one ('$2')."
 ],
 [
  "^⏯ '(.*?)'을\\(를\\) ([\\d.,]+)번째 (.*?)부터 계속합니다\\.$",
  "⏯ Continuing '$1' from $3 #$2."
 ],
 [
  "^'(.*?)'의 좌표를 읽을 수 없어 비워 둡니다$",
  "Can't read the position of '$1', so it's left empty"
 ],
 [
  "^(.*?)의 이미지를 저장하지 못했습니다 \\((.*?)\\): (.*?)$",
  "Couldn't save the image of $1 ($2): $3"
 ],
 [
  "^기존 액션 '(.*?)'을\\(를\\) 덮어썼습니다 — (.*?)$",
  "Overwrote the existing action '$1' - $2"
 ],
 [
  "^입력 이름 '(.*?)'의 앞뒤에 빈칸이 있습니다$",
  "Input name '$1' has spaces at the start or end"
 ],
 [
  "^입력 '(.*?)'의 기본값은 (.*?) 형식이어야 합니다$",
  "The default of input '$1' must be $2"
 ],
 [
  "^AI 연결 정보를 읽을 수 없습니다: (.*?)$",
  "Couldn't read the AI connection info: $1"
 ],
 [
  "^실행 승인 기록을 읽을 수 없습니다: (.*?)$",
  "Couldn't read the run approval record: $1"
 ],
 [
  "^입력 '(.*?)'은\\(는\\) (.*?) 형식이어야 합니다\\.$",
  "Input '$1' must be $2."
 ],
 [
  "^알 수 없는 앱 브라우저 방식입니다: (.*?)$",
  "Unknown app browser mode: $1"
 ],
 [
  "^브라우저 데이터를 삭제하지 못했습니다: (.*?)$",
  "Couldn't clear the browser data: $1"
 ],
 [
  "^RUNNIVE 백업 파일이 아닙니다: (.*?)$",
  "Not a RUNNIVE backup file: $1"
 ],
 [
  "^PC 안 AI가 요청을 거절했습니다\\((.*?)\\)(.*?)$",
  "The local AI refused the request ($1)$2"
 ],
 [
  "^Discord 전송 실패 \\(HTTP ([^.?!\\n·]{0,40}?)\\)$",
  "Discord send failed (HTTP $1)"
 ],
 [
  "^⏰ '(.*?)'을\\(를\\) 전송하지 못했습니다 — (.*?)$",
  "⏰ Couldn't send '$1' - $2"
 ],
 [
  "^❓ RUNNIVE의 질문 — ([\\s\\S]*?)\n([\\s\\S]*?)\n\n([\\s\\S]*?)$",
  "❓ RUNNIVE is asking - $1\n$2\n\n$3"
 ],
 [
  "^📱 텔레그램 답을 받지 못했습니다: (.*?)(.*?)$",
  "📱 Couldn't receive the Telegram answer: $1$2"
 ],
 [
  "^👁 연결된 AI가 화면을 봤습니다\\((.*?)\\)$",
  "👁 A connected AI viewed the screen ($1)"
 ],
 [
  "^실행에 필요한 입력을 확인해 주세요: (.*?)$",
  "Check the inputs needed to run: $1"
 ],
 [
  "^조건 ([\\d.,]+)개와 변수 ([\\d.,]+)개를 모두 삭제했습니다$",
  "Deleted all $1 conditions and $2 variables"
 ],
 [
  "^([\\d.,]+)개 액션을 창 기준 좌표로 변환했습니다$",
  "Converted $1 actions to window-relative positions"
 ],
 [
  "^알 수 없는 재시도 실패 동작입니다: (.*?)$",
  "Unknown action on retry failure: $1"
 ],
 [
  "^(.*?)은 0 이상의 유한한 숫자여야 합니다\\.$",
  "$1 must be a finite number of 0 or more."
 ],
 [
  "^AI 판단 ([\\d.,]+)개의 질문 위치를 변경했습니다\\.$",
  "Changed who to ask for $1 AI decisions."
 ],
 [
  "^'(.*?)'은\\(는\\) '(.*?)'\\((.*?)\\)와 같은 키입니다\\.$",
  "'$1' is the same key as '$2' ($3)."
 ],
 [
  "^'(.*?)' 실행이 실패로 정지했습니다(.*?) (.*?)이유: (.*?)$",
  "The '$1' run stopped on failure$2 $3Reason: $4"
 ],
 [
  "^AI 활동 기록을 읽을 수 없습니다: (.*?)$",
  "Can't read the AI activity record: $1"
 ],
 [
  "^파일 선택 창을 열지 못했습니다: (.*?)$",
  "Couldn't open the file picker: $1"
 ],
 [
  "^🤖 (.*?): '(.*?)' - 화면에서 확인하세요\\.$",
  "🤖 $1: '$2' - check it on screen."
 ],
 [
  "^저장 실패\\(원본은 그대로 있습니다\\): (.*?)$",
  "Save failed (the original is unchanged): $1"
 ],
 [
  "^패키지의 작업 내용을 읽지 못했습니다: (.*?)$",
  "Couldn't read the package's task text: $1"
 ],
 [
  "^숫자 판단의 (.*?)는 유한한 숫자여야 합니다$",
  "$1 in a number decision must be a finite number"
 ],
 [
  "^선택 판단에는 후보가 2~([\\d.,]+)개 필요합니다$",
  "A choice decision needs 2 to $1 options"
 ],
 [
  "^종료 정리 중 눌린 키 '(.*?)' 해제 실패$",
  "Couldn't release the pressed key '$1' while cleaning up"
 ],
 [
  "^'(.*?)'의 이미지 한 장을 읽지 못했습니다$",
  "Couldn't read one image for '$1'"
 ],
 [
  "^⏯ 중단 지점부터 이어서 시작합니다: (.*?)$",
  "⏯ Continuing from where it stopped: $1"
 ],
 [
  "^'(.*?)': (.*?)이 표시되기를 기다립니다\\(최대 ([\\d.,]+)초\\)$",
  "'$1': waiting for $2 to open (up to $3s)"
 ],
 [
  "^브라우저가 '(.*?)'에 응답하지 않았습니다\\.$",
  "The browser didn't respond to '$1'."
 ],
 [
  "^'(.*?)': 브라우저 작업에 실패했습니다\\((.*?)\\)$",
  "'$1': the browser task failed ($2)"
 ],
 [
  "^'(.*?)': 브라우저 (.*?) 작업에 실패했습니다\\.(.*?)(.*?)$",
  "'$1': the browser $2 task failed.$3$4"
 ],
 [
  "^⚙️ '(.*?)'은\\(는\\) 이미 끝나 있습니다\\.$",
  "⚙️ '$1' has already ended."
 ],
 [
  "^⚙️ '(.*?)'이\\(가\\) 끝나기를 기다립니다\\.$",
  "⚙️ Waiting for '$1' to end…"
 ],
 [
  "^'(.*?)': 알 수 없는 저장 범위입니다: (.*?)$",
  "'$1': unknown save area: $2"
 ],
 [
  "^휴지통으로 이동하지 못했습니다 \\(코드 (.*?)\\)$",
  "Couldn't move to the Recycle Bin (code $1)"
 ],
 [
  "^'(.*?)': 알 수 없는 파일 작업입니다: (.*?)$",
  "'$1': unknown file operation: $2"
 ],
 [
  "^닫을 창이 없습니다\\((.*?)\\) — 건너뜁니다\\.$",
  "No window to close ($1) - skipping."
 ],
 [
  "^'(.*?)': 알 수 없는 텍스트 연산입니다: (.*?)$",
  "'$1': unknown text operation: $2"
 ],
 [
  "^✂️ '(.*?)': 찾는 것이 없습니다 \\((.*?)\\)\\.$",
  "✂️ '$1': nothing found ($2)."
 ],
 [
  "^'몇 글자'는 0 이상이어야 합니다: (.*?)$",
  "'How many characters' must be 0 or more: $1"
 ],
 [
  "^📨 모르는 신호를 무시했습니다: '(.*?)'$",
  "📨 Ignored an unknown signal: '$1'"
 ],
 [
  "^(.*?)은\\(는\\) 사용 한도에 도달해 (.*?)까지 사용할 수 없습니다$",
  "$1 hit its usage limit and is paused until $2"
 ],
 [
  "^실패한 액션을 다시 시도합니다\\(([\\d.,]+)번째\\)\\.$",
  "Retrying the failed action (attempt $1)."
 ],
 [
  "^✓ '(.*?)' 성공 - 모두 ([\\d.,]+)번 실행했습니다$",
  "✓ '$1' succeeded - ran $2 times in all"
 ],
 [
  "^⌨️ 키 '(.*?)'를 눌렀다 떼지 못했습니다$",
  "⌨️ Couldn't press and release key '$1'"
 ],
 [
  "^'(.*?)' 창이 표시되기를 기다립니다\\(최대 ([\\d.,]+)초\\)$",
  "Waiting for the '$1' window to open (up to $2s)"
 ],
 [
  "^([\\d.,]+)곳이 \\*\\*삭제된 액션\\*\\*과 연결되어 있습니다\\.$",
  "$1 places point to **deleted actions**."
 ],
 [
  "^사이클 '(.*?)'에서 실행할 것이 없습니다\\.(.*?)$",
  "There's nothing to run in cycle '$1'.$2"
 ],
 [
  "^검색 범위 값이 숫자가 아닙니다: \\((.*?)\\)$",
  "The search area value isn't a number: ($1)"
 ],
 [
  "^button은 (.*?) 중 하나여야 합니다: (.*?)$",
  "button must be one of $1: $2"
 ],
 [
  "^\"(.*?)\": (.*?)=는 (.*?) 중 하나여야 합니다\\((.*?)\\)\\.$",
  "\"$1\": $2= must be one of $3 ($4)."
 ],
 [
  "^onfail=은 (.*?) 중 하나여야 합니다\\.$",
  "onfail= must be one of $1."
 ],
 [
  "^(.*?)의 이미지 폴더를 만들 수 없습니다: (.*?)$",
  "Can't create the image folder for $1: $2"
 ],
 [
  "^AI 판단에 알 수 없는 설정입니다: (.*?)$",
  "Unknown setting for an AI decision: $1"
 ],
 [
  "^AI 판단의 (.*?) 값이 숫자가 아닙니다: (.*?)$",
  "The $1 value of the AI decision isn't a number: $2"
 ],
 [
  "^\"(.*?)\" 사이클이 정의되어 있지 않습니다\\.(.*?)$",
  "Cycle \"$1\" isn't defined.$2"
 ],
 [
  "^repeat 횟수가 정수가 아닙니다: (.*?)$",
  "The repeat count isn't a whole number: $1"
 ],
 [
  "^사용할 수 있는 형식은 1과 2뿐입니다: (.*?)$",
  "Only formats 1 and 2 can be used: $1"
 ],
 [
  "^입력 '(.*?)'의 note는 텍스트여야 합니다$",
  "The note of input '$1' must be text"
 ],
 [
  "^매크로에 필요한 입력값이 없습니다: (.*?)$",
  "The macro is missing a required input: $1"
 ],
 [
  "^매크로에 정의되지 않은 변수입니다: (.*?)$",
  "This variable isn't defined in the macro: $1"
 ],
 [
  "^매크로 실행을 시작하지 못했습니다: (.*?)$",
  "Couldn't start the macro run: $1"
 ],
 [
  "^현재 체크포인트에 없는 변수입니다: (.*?)$",
  "This variable isn't in the current checkpoint: $1"
 ],
 [
  "^(.*?) 설치 위치를 알아보지 못했습니다\\. (.*?)$",
  "Couldn't find where $1 is installed. $2"
 ],
 [
  "^보안 키 보관함 파일을 읽을 수 없습니다: (.*?)$",
  "Couldn't read the secrets file: $1"
 ],
 [
  "^AI가 만들 수 없다고 답했습니다: (.*?)$",
  "The AI answered that it can't build it: $1"
 ],
 [
  "^전송 내용은 ([\\d.,]+)자까지입니다\\(지금 ([\\d.,]+)자\\)\\.$",
  "The text to send can be up to $1 characters (now $2)."
 ],
 [
  "^예약을 확인하다 문제가 생겼습니다: (.*?)$",
  "A problem came up while checking schedules: $1"
 ],
 [
  "^⏰ '(.*?)'을\\(를\\) 전송하지 못했습니다: (.*?)$",
  "⏰ Couldn't send '$1': $2"
 ],
 [
  "^텔레그램에서 '(.*?)'\\(으\\)로 답했습니다\\.$",
  "Answered '$1' in Telegram."
 ],
 [
  "^📅 RUNNIVE 주간 일지 \\(([^.?!\\n·]{0,40}?)~([^.?!\\n·]{0,40}?)\\)$",
  "📅 RUNNIVE weekly log ($1-$2)"
 ],
 [
  "^실행 로그 ([\\d.,]+)건을 자동 저장했습니다: (.*?)$",
  "Auto-saved $1 run log entries: $2"
 ],
 [
  "^🤖 AI 에이전트 매크로 (.*?): (.*?) \\((.*?)\\)$",
  "🤖 AI agent macro $1: $2 ($3)"
 ],
 [
  "^사이클을 분리했습니다: '(.*?)' / '(.*?)'\\.(.*?)$",
  "Split the cycle: '$1' / '$2'.$3"
 ],
 [
  "^마우스 위치를 읽지 못했습니다: (.*?): (.*?)$",
  "Couldn't read the mouse position: $1: $2"
 ],
 [
  "^알 수 없는 성공 확인 방식입니다: (.*?)$",
  "Unknown success check type: $1"
 ],
 [
  "^알 수 없는 액션 반복 방식입니다: (.*?)$",
  "Unknown action repeat type: $1"
 ],
 [
  "^알 수 없는 시간 초과 동작입니다: (.*?)$",
  "Unknown timeout action: $1"
 ],
 [
  "^현재 화면에서 찾아보지 못했습니다: (.*?)$",
  "Couldn't search the current screen: $1"
 ],
 [
  "^알 수 없는 시퀀스 후 동작입니다: (.*?)$",
  "Unknown after-sequence action: $1"
 ],
 [
  "^알 수 없는 전체 반복 방식입니다: (.*?)$",
  "Unknown repeat-all type: $1"
 ],
 [
  "^전체 백업을 만들었습니다\\(파일 ([\\d.,]+)개\\)\\.$",
  "Made a full backup ($1 files)."
 ],
 [
  "^💼 백업에서 파일 ([\\d.,]+)개를 복원했습니다(.*?)$",
  "💼 Restored $1 files from the backup$2"
 ],
 [
  "^자동 저장본을 불러오지 못했습니다: (.*?)$",
  "Couldn't load the autosave: $1"
 ],
 [
  "^🛑 AI 연결 ([\\d.,]+)개를 모두 해제했습니다(.*?)$",
  "🛑 Disconnected all $1 AI connections$2"
 ],
 [
  "^예약 '(.*?)'을\\(를\\) 만들었습니다 \\((.*?)\\)\\.$",
  "Made schedule '$1' ($2)."
 ],
 [
  "^저장 폴더도 함께 삭제해주세요:\n   ([\\s\\S]*?)$",
  "Please also delete the save folder:\n   $1"
 ],
 [
  "^(.*?) 판단에는 사용할 수 없는 설정입니다: (.*?)$",
  "This setting can't be used for a $1 decision: $2"
 ],
 [
  "^녹화 중 \\(0개 이벤트 캡처됨\\)(.*?)$",
  "Recording... (0 events captured)$1"
 ],
 [
  "^시퀀스 작업의 사이클 '(.*?)' 실행 실패$",
  "Sequence task cycle '$1' failed to run"
 ],
 [
  "^⚠️ 웹에서 파일을 받지 못했습니다 (.*?)$",
  "⚠️ Couldn't download the file from the web $1"
 ],
 [
  "^'(.*?)': 로그인 화면으로 보입니다\\((.*?)\\)\\.$",
  "'$1': it looks like a sign-in screen ($2)."
 ],
 [
  "^'(.*?)': 알 수 없는 창 동작입니다: (.*?)$",
  "'$1': unknown window action: $2"
 ],
 [
  "^'(.*?)': 다룰 창을 찾지 못했습니다\\((.*?)\\)$",
  "'$1': the window to work with wasn't found ($2)"
 ],
 [
  "^'(.*?)': 프로그램 이름이 비어 있습니다$",
  "'$1': the program name is empty"
 ],
 [
  "^⚙️ '(.*?)' (.*?)/([\\d.,]+)개를 강제 종료했습니다\\.$",
  "⚙️ Force-closed $2/$3 of '$1'."
 ],
 [
  "^명령을 시작하지 못했습니다\\. (.*?)$",
  "The command couldn't be started. $1"
 ],
 [
  "^명령에 입력할 값을 사용할 수 없습니다\\. (.*?)$",
  "The value for the command can't be used. $1"
 ],
 [
  "^(.*?)을\\(를\\) 창 안에서 찾지 못했습니다\\.$",
  "$1 wasn't found in the window."
 ],
 [
  "^🧮 AI 질문 상한\\((.*?)\\)에 도달했습니다$",
  "🧮 Reached the AI question limit ($1)"
 ],
 [
  "^❌ '(.*?)' ([\\d.,]+)번 재시도 후에도 실패 — (.*?)$",
  "❌ '$1' still failed after $2 retries - $3"
 ],
 [
  "^실행한 뒤 '(.*?)'이\\(가\\) (.*?) 않았습니다\\.$",
  "After running, '$1' $2."
 ],
 [
  "^🖼 이미지 조건 \\(유사도 임계값 (.*?)\\)$",
  "🖼 Image condition (similarity threshold $1)"
 ],
 [
  "^'(.*?)'을\\(를\\) ([\\d.,]+)번째 (.*?)부터 계속합니다\\.$",
  "Continuing '$1' from $3 #$2."
 ],
 [
  "^트리거가 없는 조건\\(([\\d.,]+)번\\)을 가리킵니다$",
  "Points to a condition with no trigger (#$1)"
 ],
 [
  "^사이클의 (.*?) 항목은 목록이어야 합니다\\.$",
  "The $1 item of a cycle must be a list."
 ],
 [
  "^바코드 감지기 없음\\((.*?)\\) - QR만 됨$",
  "No barcode detector ($1) - QR only"
 ],
 [
  "^사이클 \"(.*?)\"에 ([\\d.,]+)번째 액션이 없습니다\\.$",
  "Cycle \"$1\" has no action $2."
 ],
 [
  "^port 범위가 올바르지 않습니다: (.*?)$",
  "The port range isn't valid: $1"
 ],
 [
  "^at= 값은 정수 넷이어야 합니다: (.*?)$",
  "The at= value must be four whole numbers: $1"
 ],
 [
  "^shell은 (.*?) 중 하나여야 합니다: (.*?)$",
  "shell must be one of $1: $2"
 ],
 [
  "^(.*?)의 이미지를 읽지 못했습니다 \\((.*?)\\): (.*?)$",
  "Couldn't read the image of $1 ($2): $3"
 ],
 [
  "^작업 목록의 \"(.*?)\" 사이클이 없습니다\\.(.*?)$",
  "The task list's cycle \"$1\" doesn't exist.$2"
 ],
 [
  "^입력 '(.*?)'에 모르는 항목이 있습니다: (.*?)$",
  "Input '$1' has an unknown field: $2"
 ],
 [
  "^입력 '(.*?)'은\\(는\\) (.*?) 형식이어야 합니다$",
  "Input '$1' must be $2"
 ],
 [
  "^실행 상태 감시가 중단되었습니다: (.*?)$",
  "Run monitoring stopped: $1"
 ],
 [
  "^\\(부분 시작 엔진 정리도 실패: (.*?)\\)$",
  "(cleaning up the partly started engine also failed: $1)"
 ],
 [
  "^(.*?)을 껐지만 다시 켜지 못했습니다\\. (.*?)$",
  "$1 was closed but couldn't be reopened. $2"
 ],
 [
  "^미리 확인할 수 없는 동작입니다: (.*?)$",
  "This action can't be checked in advance: $1"
 ],
 [
  "^'(.*?)'에 맞는 대상이 여러 개입니다\\(([\\d.,]+)개\\)\\. 웹페이지 조작 창에서 찾는 방법·종류·이름을 더 정확하게 변경하거나 '페이지에서 눌러 선택'으로 하나를 선택하세요\\.$",
  "Several things match '$1' ($2). In the Web page control window, make the find method, type, or name more specific, or pick one with 'Pick by clicking on the page'."
 ],
 [
  "^'(.*?)'에는 이 텍스트를 입력할 수 없습니다\\. (.*?)$",
  "This text can't be entered in '$1'. $2"
 ],
 [
  "^사이트가 알림 창을 표시해 닫았습니다: '(.*?)'$",
  "The site showed an alert and it was closed: '$1'"
 ],
 [
  "^사이트가 확인 창을 표시해 취소했습니다: '(.*?)'$",
  "The site showed a confirmation and it was canceled: '$1'"
 ],
 [
  "^사이트가 입력 창을 표시해 취소했습니다: '(.*?)'$",
  "The site showed a prompt and it was canceled: '$1'"
 ],
 [
  "^앞 액션 뒤에 (.*?)$",
  "After the previous action: $1"
 ],
 [
  "^'(.*?)'이\\(가\\) 현재 탭의 페이지에는 없고 다른 곳에 여러 개 있습니다\\((.*?)\\)\\. 웹페이지 조작 창에서 찾는 방법·종류·이름을 더 정확하게 변경하세요\\.$",
  "'$1' isn't on the current tab's page, but there are several elsewhere ($2). In the Web page control window, make the find method, type, or name more specific."
 ],
 [
  "^'(.*?)'이\\(가\\) 현재 탭의 페이지에는 없고 (.*?) 있습니다\\. '있는지 확인'은 현재 탭의 페이지만 확인합니다\\.$",
  "'$1' isn't on the current tab's page, but it's elsewhere: $2. 'Check it exists' only checks the current tab's page."
 ],
 [
  "^다른 탭에 ([\\d.,]+)개, 페이지에 포함된 다른 페이지\\(iframe\\)에 ([\\d.,]+)개$",
  "$1 in another tab, $2 in an embedded page (iframe)"
 ],
 [
  "^다른 탭에 ([\\d.,]+)개$",
  "$1 in another tab"
 ],
 [
  "^페이지에 포함된 다른 페이지\\(iframe\\)에 ([\\d.,]+)개$",
  "$1 in an embedded page (iframe)"
 ],
 [
  "^다른 탭에서 대상을 찾아 그 탭에서 이어서 실행합니다: (.*?)$",
  "Found the target in another tab, so the run continues in that tab: $1"
 ],
 [
  "^([\\d.,]+)초 동안 파일이 더 받아지지 않아 취소했습니다$",
  "Canceled because no more of the file arrived for $1 seconds"
 ],
 [
  "^서버 목록 파일이 손상되어 읽지 못했습니다\\. 손상된 파일은 (.*?)에 보관했습니다\\.$",
  "Couldn't read the server list because its file is damaged. The damaged file was kept at $1."
 ],
 [
  "^서버 목록 파일이 손상되어 읽지 못했습니다: (.*?)$",
  "Couldn't read the server list because its file is damaged: $1"
 ],
 [
  "^'(.*?)'에 맞는 대상이 여러 개입니다\\.$",
  "Several targets match '$1'."
 ],
 [
  "^AI 답의 (.*?)가 JSON이 아닙니다\\.$",
  "The AI answer's $1 isn't JSON."
 ],
 [
  "^AI 답의 (.*?) 모양이 맞지 않습니다\\.$",
  "The AI answer's $1 has the wrong shape."
 ],
 [
  "^'(.*?)'을\\(를\\) 전송하지 못했습니다 — (.*?)$",
  "Couldn't send '$1' - $2"
 ],
 [
  "^실패 분석 패키지를 저장했습니다: (.*?)$",
  "Saved the failure analysis package: $1"
 ],
 [
  "^(.*?): 지금은 시작하지 않았습니다 - (.*?)$",
  "$1: not started for now - $2"
 ],
 [
  "^화면 녹화가 ([\\d.,]+)개 동작으로 분할됨: (.*?)(.*?)$",
  "Screen recording split into $1 actions: $2$3"
 ],
 [
  "^알 수 없는 붙여넣기 원본입니다: (.*?)$",
  "Unknown paste source: $1"
 ],
 [
  "^알 수 없는 브라우저 동작입니다: (.*?)$",
  "Unknown browser action: $1"
 ],
 [
  "^알 수 없는 브라우저 방식입니다: (.*?)$",
  "Unknown browser mode: $1"
 ],
 [
  "^디버깅 포트가 올바르지 않습니다: (.*?)$",
  "The debugging port isn't valid: $1"
 ],
 [
  "^알 수 없는 실패 시 동작입니다: (.*?)$",
  "Unknown action on failure: $1"
 ],
 [
  "^알 수 없는 프로그램 동작입니다: (.*?)$",
  "Unknown program action: $1"
 ],
 [
  "^트리거에 연결된 조건이 없습니다: (.*?)$",
  "There's no condition for the trigger to point to: $1"
 ],
 [
  "^(.*?)(.*?) 실행하기 전에 열어서 확인하세요\\.$",
  "$1$2 Open and check it before running."
 ],
 [
  "^패키지를 '(.*?)'\\(으\\)로 저장했습니다\\.$",
  "Saved the package as '$1'."
 ],
 [
  "^실행 로그를 저장하지 못했습니다: (.*?)$",
  "Couldn't save the run log: $1"
 ],
 [
  "^자동 저장본을 읽을 수 없습니다: (.*?)$",
  "Can't read the autosave: $1"
 ],
 [
  "^자동 저장본을 삭제하지 못했습니다: (.*?)$",
  "Couldn't delete the autosave: $1"
 ],
 [
  "^복구 방법 '(.*?)'을\\(를\\) 사용한 실행이 (.*?)$",
  "The run using recovery '$1' $2"
 ],
 [
  "^AI가 매크로를 저장·수정할 때: (.*?)$",
  "When the AI saves or edits a macro: $1"
 ],
 [
  "^'(.*?)'을\\(를\\) 저장하지 못했습니다: (.*?)$",
  "Couldn't save '$1': $2"
 ],
 [
  "^기본 브라우저를 열지 못했습니다: (.*?)$",
  "Couldn't open the default browser: $1"
 ],
 [
  "^시작 프로그램에 적지 못했습니다: (.*?)$",
  "Couldn't add it to startup apps: $1"
 ],
 [
  "^매크로 (.*?) \\((.*?)\\): 실행 ([\\d.,]+)번 - (.*?) \\| (.*?)$",
  "Macro $1 ($2): $3 runs - $4 | $5"
 ],
 [
  "^마우스 '(.*?)' 버튼을 놓지 못했습니다$",
  "Couldn't release the '$1' mouse button"
 ],
 [
  "^녹화 중 \\(([\\d.,]+)개 이벤트 캡처됨\\)$",
  "Recording... ($1 events captured)"
 ],
 [
  "^중단 지점부터 이어서 시작합니다: (.*?)$",
  "Continuing from where it stopped: $1"
 ],
 [
  "^지원하지 않는 변수 연산자입니다: (.*?)$",
  "Unsupported variable operator: $1"
 ],
 [
  "^'(.*?)': (.*?)이 ([\\d.,]+)초 안에 표시되지 않았습니다$",
  "'$1': $2 didn't open within $3 seconds"
 ],
 [
  "^'(.*?)': 다룰 창을 찾지 못했습니다\\.$",
  "'$1': the window to work with wasn't found."
 ],
 [
  "^'(.*?)': 저장할 경로가 비어 있습니다$",
  "'$1': the path to save to is empty"
 ],
 [
  "^'(.*?)': 화면을 저장하지 못했습니다\\.$",
  "'$1': couldn't save the screen."
 ],
 [
  "^'(.*?)': 파일 작업에 실패했습니다\\((.*?)\\)$",
  "'$1': the file task failed ($2)"
 ],
 [
  "^'(.*?)': 실행할 명령이 비어 있습니다$",
  "'$1': the command to run is empty"
 ],
 [
  "^'(.*?)': 명령을 시작하지 못했습니다\\.$",
  "'$1': couldn't start the command."
 ],
 [
  "^([\\s\\S]*?)\n\\(결과가 너무 길어 여기까지만 저장했습니다\\)$",
  "$1\n…(the output was too long and was cut)"
 ],
 [
  "^'(.*?)': 값을 가져오지 못했습니다\\((.*?)\\)$",
  "'$1': couldn't get the value ($2)"
 ],
 [
  "^'(.*?)': 값을 가져오지 못했습니다\\. (.*?)$",
  "'$1': couldn't get the value. $2"
 ],
 [
  "^'(.*?)': 텍스트를 다루지 못했습니다\\((.*?)\\)$",
  "'$1': couldn't work on the text ($2)"
 ],
 [
  "^정규식이 올바르지 않습니다: (.*?) \\((.*?)\\)$",
  "The regex isn't valid: $1 ($2)"
 ],
 [
  "^'(.*?)' 성공 - 모두 ([\\d.,]+)번 실행했습니다$",
  "'$1' succeeded - ran $2 times in all"
 ],
 [
  "^🧪 판단 답\\(가정\\): \\$\\{(.*?)\\} ← (.*?)$",
  "🧪 Decision answer (assumed): ${$1} ← $2"
 ],
 [
  "^(.*?) \\(실제 실행이면 여기서 정지합니다\\)$",
  "$1 (a real run would stop here)"
 ],
 [
  "^'(.*?)'의 (.*?)\\. 서로 다른 이름을 사용하세요$",
  "In '$1', $2. Use different names"
 ],
 [
  "^🧪 '(.*?)' 1회 시험 실행 중$",
  "🧪 Test-running '$1' once..."
 ],
 [
  "^🧪 '(.*?)' 시험 실행을 마쳤습니다\\.$",
  "🧪 Finished the test run of '$1'."
 ],
 [
  "^'(.*?)' 액션이 실제 실행에서 채웁니다$",
  "filled in by the '$1' action in a real run"
 ],
 [
  "^목록 ([\\d.,]+)개를 하나씩 실행합니다 \\('(.*?)'\\)\\.$",
  "Going through the $1 items one by one ('$2')."
 ],
 [
  "^실행 순서에 ([\\d.,]+)번째 항목이 없습니다\\.$",
  "There's no item $1 in the run order."
 ],
 [
  "^형식: ([^.?!\\n·]{0,40}?) \"이름\" at \\(x, y\\)$",
  "Format: $1 \"name\" at (x, y)"
 ],
 [
  "^area는 (.*?) 중 하나여야 합니다: (.*?)$",
  "area must be one of $1: $2"
 ],
 [
  "^kind는 (.*?) 중 하나여야 합니다: (.*?)$",
  "kind must be one of $1: $2"
 ],
 [
  "^이미지 파일을 찾을 수 없습니다: (.*?)$",
  "Image file not found: $1"
 ],
 [
  "^var 수식이 올바르지 않습니다: (.*?)$",
  "The var formula isn't valid: $1"
 ],
 [
  "^var_val이 숫자가 아닙니다: (.*?)$",
  "var_val isn't a number: $1"
 ],
 [
  "^사이클 이름이 중복되었습니다: \"(.*?)\"$",
  "Duplicate cycle name: \"$1\""
 ],
 [
  "^기존 조건 '(.*?)'을\\(를\\) 덮어썼습니다$",
  "Overwrote the existing condition '$1'"
 ],
 [
  "^실패 기록을 찾을 수 없습니다: (.*?)$",
  "Failure record not found: $1"
 ],
 [
  "^실행 기록을 찾을 수 없습니다: (.*?)$",
  "Run record not found: $1"
 ],
 [
  "^결과 변수를 찾을 수 없습니다: (.*?)$",
  "Result variable not found: $1"
 ],
 [
  "^매크로를 해석할 수 없습니다: (.*?)$",
  "Couldn't parse the workflow: $1"
 ],
 [
  "^존재하지 않는 성공 조건입니다: (.*?)$",
  "This success condition doesn't exist: $1"
 ],
 [
  "^(.*?)을 완전히 껐다가 다시 켰습니다\\.$",
  "$1 was fully closed and reopened."
 ],
 [
  "^([\\d.,]+)초 안에 답하지 않아 종료했습니다\\.$",
  "Ended because there was no answer within $1 seconds."
 ],
 [
  "^설명은 ([\\d.,]+)자까지 적을 수 있습니다\\.$",
  "The description can be up to $1 characters."
 ],
 [
  "^예약 목록을 읽을 수 없습니다: (.*?)$",
  "Couldn't read the schedule list: $1"
 ],
 [
  "^예약은 ([\\d.,]+)개까지 만들 수 있습니다\\.$",
  "You can make up to $1 schedules."
 ],
 [
  "^전송한 기록을 저장할 수 없습니다: (.*?)$",
  "The send record couldn't be saved: $1"
 ],
 [
  "^'(.*?)'을\\(를\\) 전송하지 못했습니다: (.*?)$",
  "Couldn't send '$1': $2"
 ],
 [
  "^RUNNIVE의 질문 — (.*?) (.*?) (.*?)$",
  "RUNNIVE is asking - $1 $2 $3"
 ],
 [
  "^텔레그램 답을 받지 못했습니다: (.*?)(.*?)$",
  "Couldn't receive the Telegram answer: $1$2"
 ],
 [
  "^· 자주 정지한 위치: (.*?) - (.*?) \\(([\\d.,]+)번\\)$",
  "· Frequent stop: $1 - $2 ($3 times)"
 ],
 [
  "^연결된 AI가 화면을 봤습니다\\((.*?)\\)$",
  "A connected AI viewed the screen ($1)"
 ],
 [
  "^알 수 없는 변수 연산자입니다: (.*?)$",
  "Unknown variable operator: $1"
 ],
 [
  "^알 수 없는 트리거 동작입니다: (.*?)$",
  "Unknown trigger action: $1"
 ],
 [
  "^\\(아직 ([\\d.,]+)곳에서 사용하고 있습니다: (.*?)\\)$",
  "(still used in $1 places: $2)"
 ],
 [
  "^진단 파일을 만들지 못했습니다: (.*?)$",
  "Couldn't make the diagnostics file: $1"
 ],
 [
  "^알 수 없는 리허설 방식입니다: (.*?)$",
  "Unknown rehearsal mode: $1"
 ],
 [
  "^설명서 폴더에 쓰지 못했습니다: (.*?)$",
  "Couldn't write to the guide folder: $1"
 ],
 [
  "^Edge 창을 열지 못했습니다: (.*?)$",
  "Couldn't open the Edge window: $1"
 ],
 [
  "^(.*?): '(.*?)' - 화면에서 확인하세요\\.$",
  "$1: '$2' - check it on screen."
 ],
 [
  "^AI가 시작한 실행: ([\\d.,]+)번 \\(실패 (.*?)\\)$",
  "Runs by an AI: $1 (failed $2)"
 ],
 [
  "^읽지 못한 줄: ([\\d.,]+)줄 \\(세지 않음\\)$",
  "Unreadable lines: $1 (not counted)"
 ],
 [
  "^작업 폴더를 찾을 수 없습니다: (.*?)$",
  "Work folder not found: $1"
 ],
 [
  "^패키지가 너무 큽니다\\(([\\d.,]+)MB까지\\)\\.$",
  "The package is too large (up to $1MB)."
 ],
 [
  "^확인 기록을 읽을 수 없습니다: (.*?)$",
  "Can't read the verification record: $1"
 ],
 [
  "^버전 기록을 읽을 수 없습니다: (.*?)$",
  "Can't read the version history: $1"
 ],
 [
  "^이전 내용을 읽을 수 없습니다: (.*?)$",
  "Can't read the previous content: $1"
 ],
 [
  "^버전 파일을 읽을 수 없습니다: (.*?)$",
  "Can't read the version file: $1"
 ],
 [
  "^답 (.*?)이\\(가\\) 최솟값 (.*?)보다 작습니다$",
  "The answer $1 is less than the minimum $2"
 ],
 [
  "^▶ 지정한 위치부터 시작합니다: (.*?)$",
  "▶ Starting from the chosen spot: $1"
 ],
 [
  "^'(.*?)': 전송할 문구가 비어 있습니다$",
  "'$1': the text to send is empty"
 ],
 [
  "^브라우저 (.*?) 작업에 실패했습니다\\. (.*?)$",
  "The browser $1 task failed. $2"
 ],
 [
  "^'(.*?)': 다룰 창을 찾지 못했습니다$",
  "'$1': the window to work with wasn't found"
 ],
 [
  "^'(.*?)': 창을 다루지 못했습니다\\((.*?)\\)$",
  "'$1': couldn't work with the window ($2)"
 ],
 [
  "^'(.*?)'은\\(는\\) 이미 끝나 있습니다\\.$",
  "'$1' has already ended."
 ],
 [
  "^'(.*?)'이\\(가\\) 끝나기를 기다립니다\\.$",
  "Waiting for '$1' to end…"
 ],
 [
  "^'(.*?)': 화면을 저장하지 못했습니다$",
  "'$1': couldn't save the screen"
 ],
 [
  "^'(.*?)': 대상 경로가 비어 있습니다$",
  "'$1': the target path is empty"
 ],
 [
  "^파일이 너무 큽니다\\(한도 ([\\d.,]+)MB\\)\\.$",
  "The file is too large (limit $1MB)."
 ],
 [
  "^'(.*?)': 명령을 실행하지 않았습니다$",
  "'$1': the command wasn't run"
 ],
 [
  "^'(.*?)': 명령을 시작하지 못했습니다$",
  "'$1': couldn't start the command"
 ],
 [
  "^'(.*?)': 닫을 창을 찾지 못했습니다$",
  "'$1': the window to close wasn't found"
 ],
 [
  "^'(.*?)': 찾는 것이 없습니다 \\((.*?)\\)\\.$",
  "'$1': nothing found ($2)."
 ],
 [
  "^정규식이 너무 깁니다\\(한도 ([\\d.,]+)자\\)\\.$",
  "The regex is too long (limit $1 chars)."
 ],
 [
  "^모르는 신호를 무시했습니다: '(.*?)'$",
  "Ignored an unknown signal: '$1'"
 ],
 [
  "^'(.*?)' ([\\d.,]+)번 재시도 후에도 실패 — (.*?)$",
  "'$1' still failed after $2 retries - $3"
 ],
 [
  "^⌨️ 키 '(.*?)'를 누르지 못했습니다$",
  "⌨️ Couldn't press key '$1'"
 ],
 [
  "^키 '(.*?)'를 눌렀다 떼지 못했습니다$",
  "Couldn't press and release key '$1'"
 ],
 [
  "^결과를 변수 \"(.*?)\"에 저장하는 스크립트$",
  "Script that puts its result in variable \"$1\""
 ],
 [
  "^📝 텍스트 조건: ([\\d.,]+)개 중 (.*?) \\((.*?)\\)$",
  "📝 Text condition: $2 of $1 ($3)"
 ],
 [
  "^액션 ([\\d.,]+)개가 모두 꺼진 상태입니다\\.$",
  "All $1 actions are turned off."
 ],
 [
  "^좌표 값이 숫자가 아닙니다: \\((.*?)\\)$",
  "The position value isn't a number: ($1)"
 ],
 [
  "^조건 이름이 중복되었습니다: \"(.*?)\"$",
  "Duplicate condition name: \"$1\""
 ],
 [
  "^지원하지 않는 수식 요소입니다: (.*?)$",
  "Unsupported formula element: $1"
 ],
 [
  "^수식 문법이 올바르지 않습니다: (.*?)$",
  "The formula syntax isn't valid: $1"
 ],
 [
  "^입력 이름은 ([\\d.,]+)자까지입니다: '(.*?)…'$",
  "Input names can be up to $1 characters: '$2…'"
 ],
 [
  "^지원하지 않는 AI 앱입니다: (.*?)$",
  "This AI app isn't supported: $1"
 ],
 [
  "^\\(매크로 정지 처리도 실패: (.*?)\\)$",
  "(stopping the macro also failed: $1)"
 ],
 [
  "^매크로를 중지하지 못했습니다: (.*?)$",
  "Couldn't stop the macro: $1"
 ],
 [
  "^매크로를 찾을 수 없습니다: (.*?)$",
  "Workflow not found: $1"
 ],
 [
  "^매크로를 읽을 수 없습니다: (.*?)$",
  "Couldn't read the workflow: $1"
 ],
 [
  "^🌐 RUNNIVE 브라우저: ([^.?!\\n·]{0,40}?)$",
  "🌐 RUNNIVE browser: $1"
 ],
 [
  "^알 수 없는 화면 크기입니다: (.*?)$",
  "Unknown screen size: $1"
 ],
 [
  "^보안 키 보관함에 없는 이름입니다: (.*?)$",
  "Secret not found: $1"
 ],
 [
  "^실행 파일을 열 수 없습니다: (.*?)$",
  "Can't open the program: $1"
 ],
 [
  "^(.*?) 실행 파일을 찾지 못했습니다\\.$",
  "Couldn't find the $1 program."
 ],
 [
  "^작업 폴더를 찾지 못했습니다: (.*?)$",
  "Work folder not found: $1"
 ],
 [
  "^알 수 없는 대상 방식입니다: (.*?)$",
  "Unknown target type: $1"
 ],
 [
  "^시간이 지나 건너뛴 대기 ([\\d.,]+)번$",
  "$1 waits that timed out and moved on"
 ],
 [
  "^RUNNIVE 주간 일지 \\(([^.?!\\n·]{0,40}?)~([^.?!\\n·]{0,40}?)\\)$",
  "RUNNIVE weekly log ($1-$2)"
 ],
 [
  "^AI 에이전트 매크로 (.*?): (.*?) \\((.*?)\\)$",
  "AI agent macro $1: $2 ($3)"
 ],
 [
  "^알 수 없는 반복 방식입니다: (.*?)$",
  "Unknown repeat type: $1"
 ],
 [
  "^알 수 없는 변수 연산입니다: (.*?)$",
  "Unknown variable operation: $1"
 ],
 [
  "^알 수 없는 저장 범위입니다: (.*?)$",
  "Unknown save area: $1"
 ],
 [
  "^알 수 없는 파일 작업입니다: (.*?)$",
  "Unknown file operation: $1"
 ],
 [
  "^알 수 없는 목록 종류입니다: (.*?)$",
  "Unknown list type: $1"
 ],
 [
  "^알 수 없는 텍스트 연산입니다: (.*?)$",
  "Unknown text operation: $1"
 ],
 [
  "^백업에서 파일 ([\\d.,]+)개를 복원했습니다(.*?)$",
  "Restored $1 files from the backup$2"
 ],
 [
  "^알 수 없는 F9 범위입니다: (.*?)$",
  "Unknown F9 scope: $1"
 ],
 [
  "^알 수 없는 편집 방식입니다: (.*?)$",
  "Unknown editing mode: $1"
 ],
 [
  "^알 수 없는 화면 모드입니다: (.*?)$",
  "Unknown appearance: $1"
 ],
 [
  "^알 수 없는 화면 언어입니다: (.*?)$",
  "Unknown display language: $1"
 ],
 [
  "^AI 연결 ([\\d.,]+)개를 모두 해제했습니다(.*?)$",
  "Disconnected all $1 AI connections$2"
 ],
 [
  "^알 수 없는 도구 범위입니다: (.*?)$",
  "Unknown tool scope: $1"
 ],
 [
  "^선택 창을 열지 못했습니다: (.*?)$",
  "Couldn't open the picker window: $1"
 ],
 [
  "^저장 폴더도 함께 삭제해주세요:\n([\\s\\S]*?)$",
  "Please also delete the save folder:\n$1"
 ],
 [
  "^알 수 없는 확인 종류입니다: (.*?)$",
  "Unknown verification type: $1"
 ],
 [
  "^답 (.*?)이\\(가\\) 최댓값 (.*?)보다 큽니다$",
  "The answer $1 is greater than the maximum $2"
 ],
 [
  "^알 수 없는 출력 형식입니다: (.*?)$",
  "Unknown output format: $1"
 ],
 [
  "^웹에서 파일을 받지 못했습니다 (.*?)$",
  "Couldn't download the file from the web $1"
 ],
 [
  "^'(.*?)' (.*?)/([\\d.,]+)개를 강제 종료했습니다\\.$",
  "Force-closed $2/$3 of '$1'."
 ],
 [
  "^'(.*?)': 알 수 없는 셸입니다: (.*?)$",
  "'$1': unknown shell: $2"
 ],
 [
  "^'(.*?)': 명령을 종료하지 못했습니다$",
  "'$1': couldn't finish the command"
 ],
 [
  "^AI 질문 상한\\((.*?)\\)에 도달했습니다$",
  "Reached the AI question limit ($1)"
 ],
 [
  "^'(.*?)'의 종류를 알 수 없습니다\\.$",
  "The type of '$1' is unknown."
 ],
 [
  "^이미지 조건 \\(유사도 임계값 (.*?)\\)$",
  "Image condition (similarity threshold $1)"
 ],
 [
  "^알 수 없는 항목 종류입니다\\((.*?)\\)$",
  "Unknown item type ($1)"
 ],
 [
  "^var 값이 숫자가 아닙니다: (.*?)$",
  "The var value isn't a number: $1"
 ],
 [
  "^매크로를 찾을 수 없습니다: (.*?)$",
  "Macro not found: $1"
 ],
 [
  "^매크로를 읽을 수 없습니다: (.*?)$",
  "Couldn't read the macro: $1"
 ],
 [
  "^(.*?)는 문자열 배열이어야 합니다\\.$",
  "$1 must be an array of strings."
 ],
 [
  "^정의되지 않은 입력값입니다: (.*?)$",
  "This input isn't defined: $1"
 ],
 [
  "^(.*?)이 아직 꺼지지 않았습니다\\. (.*?)$",
  "$1 hasn't closed yet. $2"
 ],
 [
  "^실행을 시작하지 못했습니다: (.*?)$",
  "Couldn't start the run: $1"
 ],
 [
  "^Claude Code 오류: ([^.?!\\n·]{0,40}?)$",
  "Claude Code error: $1"
 ],
 [
  "^상태를 확인하지 못했습니다: (.*?)$",
  "Couldn't check the status: $1"
 ],
 [
  "^Telegram 전송 실패: ([^.?!\\n·]{0,40}?)$",
  "Telegram send failed: $1"
 ],
 [
  "^상한은 (.*?)~([\\d.,]+)번으로 입력해 주세요\\.$",
  "Set the limit between $1 and $2."
 ],
 [
  "^(.*?): 시작하지 않았습니다 - (.*?)\\.$",
  "$1: not started - $2."
 ],
 [
  "^(.*?): (.*?)이라 시작하지 않았습니다\\.$",
  "$1: not started because $2."
 ],
 [
  "^매크로를 읽지 못했습니다 - (.*?)$",
  "Couldn't read the macro - $1"
 ],
 [
  "^브라우저를 열지 못했습니다: (.*?)$",
  "Couldn't open the browser: $1"
 ],
 [
  "^\\((.*?)은\\(는\\) 그대로 이동했습니다\\)$",
  "($1 moved as is)"
 ],
 [
  "^키보드 액션을 만들었습니다: (.*?)$",
  "Made a keyboard action: $1"
 ],
 [
  "^지원하지 않는 인코딩입니다: (.*?)$",
  "Unsupported encoding: $1"
 ],
 [
  "^알 수 없는 값 출처입니다: (.*?)$",
  "Unknown value source: $1"
 ],
 [
  "^알 수 없는 창 동작입니다: (.*?)$",
  "Unknown window action: $1"
 ],
 [
  "^예제를 준비하지 못했습니다: (.*?)$",
  "Couldn't prepare the example: $1"
 ],
 [
  "^파일을 저장하지 못했습니다: (.*?)$",
  "Couldn't save the file: $1"
 ],
 [
  "^패키지를 만들지 못했습니다: (.*?)$",
  "Couldn't make the package: $1"
 ],
 [
  "^📦 패키지를 저장했습니다: (.*?)(.*?)$",
  "📦 Saved the package: $1$2"
 ],
 [
  "^📦 패키지를 만들었습니다: (.*?)(.*?)$",
  "📦 Made the package: $1$2"
 ],
 [
  "^파일을 불러오지 못했습니다: (.*?)$",
  "Couldn't load the file: $1"
 ],
 [
  "^\\(이미 있던 ([\\d.,]+)개는 그대로 둠\\)$",
  "($1 that already existed were left as is)"
 ],
 [
  "^창 목록을 읽지 못했습니다: (.*?)$",
  "Couldn't read the window list: $1"
 ],
 [
  "^명령을 실행하지 못했습니다: (.*?)$",
  "Couldn't run the command: $1"
 ],
 [
  "^📝 변수 변경: ([^.?!\\n·]{0,40}?) := \"([^.?!\\n·]{0,40}?)\"$",
  "📝 Variable changed: $1 := \"$2\""
 ],
 [
  "^⚠️ 변수 계산 실패: (.*?) — (.*?)$",
  "⚠️ Variable calculation failed: $1 - $2"
 ],
 [
  "^'(.*?)': 소리를 내지 못했습니다$",
  "'$1': couldn't play the sound"
 ],
 [
  "^알 수 없는 브라우저 방식: (.*?)$",
  "Unknown browser mode: $1"
 ],
 [
  "^⚙️ '(.*?)'이\\(가\\) 끝났습니다\\.$",
  "⚙️ '$1' ended."
 ],
 [
  "^파일 (.*?) 작업에 실패했습니다\\. (.*?)$",
  "The file $1 task failed. $2"
 ],
 [
  "^'(.*?)': (.*?) 작업에 실패했습니다\\.(.*?)$",
  "'$1': the $2 task failed.$3"
 ],
 [
  "^키 '(.*?)'를 전송하지 못했습니다\\.$",
  "Couldn't send key '$1'."
 ],
 [
  "^([\\d.,]+)초 안에 답이 오지 않았습니다$",
  "No answer within $1 seconds"
 ],
 [
  "^\\(이미 ([\\d.,]+)번 다시 시도했습니다\\)$",
  "(already retried $1 times)"
 ],
 [
  "^🔍 찾아 (.*?) \\(이미지 ([\\d.,]+)개, (.*?)\\)$",
  "🔍 Find and $1 ($2 images, $3)"
 ],
 [
  "^페이지를 열지 못했습니다 \\((.*?)\\)$",
  "Couldn't open the page ($1)"
 ],
 [
  "^판단 답\\(가정\\): \\$\\{(.*?)\\} ← (.*?)$",
  "Decision answer (assumed): ${$1} ← $2"
 ],
 [
  "^'(.*?)' 1회 시험 실행 중$",
  "Test-running '$1' once..."
 ],
 [
  "^'(.*?)' 시험 실행을 마쳤습니다\\.$",
  "Finished the test run of '$1'."
 ],
 [
  "^없는 사이클\\(([\\d.,]+)번\\)을 가리킵니다$",
  "Points to a missing cycle (#$1)"
 ],
 [
  "^형식: ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?) \"이름\" \\{\\.\\.\\.\\}$",
  "Format: $1 $2 \"name\" {...}"
 ],
 [
  "^port는 정수여야 합니다: (.*?)$",
  "port must be a whole number: $1"
 ],
 [
  "^알 수 없는 액션입니다: \"(.*?)\"$",
  "Unknown action: \"$1\""
 ],
 [
  "^사이클 '(.*?)'\\(반복 항목·번호\\)$",
  "Cycle '$1' (repeat item and number)"
 ],
 [
  "^수식은 ([\\d.,]+)자 이하로 입력하세요\\.$",
  "Keep the formula to $1 characters or fewer."
 ],
 [
  "^(.*?) 함수는 인자가 (.*?) 필요합니다\\.$",
  "The $1 function needs $2 arguments."
 ],
 [
  "^수식을 계산할 수 없습니다: (.*?)$",
  "Can't calculate the formula: $1"
 ],
 [
  "^지원하지 않는 권한입니다: (.*?)$",
  "This permission isn't supported: $1"
 ],
 [
  "^(.*?)\\[(.*?)\\]은 문자열이어야 합니다\\.$",
  "$1[$2] must be a string."
 ],
 [
  "^알 수 없는 삭제 범위: (.*?)$",
  "Unknown clearing scope: $1"
 ],
 [
  "^(.*?)×(.*?) \\(모니터 ([\\d.,]+)개, 원점 (.*?),(.*?)\\)$",
  "$1×$2 ($3 monitors, origin $4,$5)"
 ],
 [
  "^알 수 없는 실행기입니다: (.*?)$",
  "Unknown decision source: $1"
 ],
 [
  "^Discord 전송 실패: ([^.?!\\n·]{0,40}?)$",
  "Discord send failed: $1"
 ],
 [
  "^⏰ '(.*?)'을\\(를\\) 전송했습니다\\.$",
  "⏰ Sent '$1'."
 ],
 [
  "^📱 밖에서 답하기 오류: (.*?)$",
  "📱 Error answering from outside: $1"
 ],
 [
  "^✅ '(.*?)'\\(으\\)로 답했습니다\\.$",
  "✅ Answered '$1'."
 ],
 [
  "^실패했지만 계속 실행한 액션 ([\\d.,]+)번$",
  "$1 failed actions that continued"
 ],
 [
  "^다중 클릭 추가됨: ([\\d.,]+)개 좌표(.*?)$",
  "Multi-click added: $1 positions$2"
 ],
 [
  "^(.*?): 시작하지 못했습니다 - (.*?)$",
  "$1: couldn't start - $2"
 ],
 [
  "^스토어를 열지 못했습니다: (.*?)$",
  "Couldn't open the Store: $1"
 ],
 [
  "^액션 ([\\d.,]+)개를 모두 삭제했습니다$",
  "Deleted all $1 actions"
 ],
 [
  "^수식이 올바르지 않습니다: (.*?)$",
  "The formula isn't valid: $1"
 ],
 [
  "^알 수 없는 인코딩입니다: (.*?)$",
  "Unknown encoding: $1"
 ],
 [
  "^(.*?) - 사이클 ([\\d.,]+)개 · 액션 ([\\d.,]+)개$",
  "$1 - $2 cycles · $3 actions"
 ],
 [
  "^이 버전을 읽지 못했습니다: (.*?)$",
  "Couldn't read this version: $1"
 ],
 [
  "^백업을 만들지 못했습니다: (.*?)$",
  "Couldn't make the backup: $1"
 ],
 [
  "^(.*?)는 다른 키로 정해 주세요\\.$",
  "Set $1 to a different key."
 ],
 [
  "^서버 작업에 실패했습니다: (.*?)$",
  "The server task failed: $1"
 ],
 [
  "^기록을 찾을 수 없습니다: (.*?)$",
  "Record not found: $1"
 ],
 [
  "^✅ 성공 판정에서 제외합니다: (.*?)$",
  "✅ Removed from the success check: $1"
 ],
 [
  "^파일을 찾을 수 없습니다: (.*?)$",
  "File not found: $1"
 ],
 [
  "^⚠️ 로그인할 때 켜기 - (.*?)$",
  "⚠️ Start at sign-in - $1"
 ],
 [
  "^버전을 찾을 수 없습니다: (.*?)$",
  "Version not found: $1"
 ],
 [
  "^요일을 읽을 수 없습니다: (.*?)$",
  "Can't read the days: $1"
 ],
 [
  "^- (.*?) 입력은 캡처할 수 없음$",
  "- $1 input can't be captured"
 ],
 [
  "^⏳ '(.*?)': (.*?)이 표시됐습니다 \\((.*?)\\)$",
  "⏳ '$1': $2 opened ($3)"
 ],
 [
  "^📸 화면을 저장했습니다: (.*?)$",
  "📸 Saved the screen: $1"
 ],
 [
  "^🖥 '([^.?!\\n·]{0,40}?)' ([^.?!\\n·]{0,40}?) \\(종료 코드 ([^.?!\\n·]{0,40}?)\\)([^.?!\\n·]{0,40}?)$",
  "🖥 '$1' $2 (exit code $3)$4"
 ],
 [
  "^(.*?)을\\(를\\) 누르지 못했습니다\\.$",
  "Couldn't press $1."
 ],
 [
  "^화면에서 (.*?)를 찾지 못했습니다$",
  "$1 wasn't found on the screen"
 ],
 [
  "^📨 신호 받음: '([^.?!\\n·]{0,40}?)' \\(([^.?!\\n·]{0,40}?)\\)([^.?!\\n·]{0,40}?)$",
  "📨 Signal received: '$1' ($2)$3"
 ],
 [
  "^🤖 AI 판단 대기\\(([^.?!\\n·]{0,40}?)\\): ([^.?!\\n·]{0,40}?)$",
  "🤖 Waiting for AI decision ($1): $2"
 ],
 [
  "^키 '(.*?)'를 누르지 못했습니다$",
  "Couldn't press key '$1'"
 ],
 [
  "^— (.*?) 목록 ([\\d.,]+)개 · (.*?)/([\\d.,]+)번째 —$",
  "- $1 list of $2 · item $3/$4 -"
 ],
 [
  "^🔍 찾아 (.*?) \\(텍스트 (.*?), (.*?)\\)$",
  "🔍 Find and $1 (text $2, $3)"
 ],
 [
  "^텍스트 조건: ([\\d.,]+)개 중 (.*?) \\((.*?)\\)$",
  "Text condition: $2 of $1 ($3)"
 ],
 [
  "^🔢 변수 조건: (.*?)이\\(가\\) (.*?)$",
  "🔢 Variable condition: $1 $2"
 ],
 [
  "^📨 프로그램 신호: '(.*?)' (.*?)$",
  "📨 Program signal: '$1' $2"
 ],
 [
  "^📌 고정한 답: \\$\\{([^.?!\\n·]{0,40}?)\\} ← ([^.?!\\n·]{0,40}?)$",
  "📌 Locked-in answer: ${$1} ← $2"
 ],
 [
  "^🎯 조건 감지됨\\(가정\\): (.*?)$",
  "🎯 Condition detected (assumed): $1"
 ],
 [
  "^🎯 조건 미감지\\(가정\\): (.*?)$",
  "🎯 Condition not detected (assumed): $1"
 ],
 [
  "^반복 방식이 잘못됐습니다\\((.*?)\\)$",
  "The repeat type is wrong ($1)"
 ],
 [
  "^\\(이 문장이 읽는 옵션: (.*?)\\)$",
  "(options this statement reads: $1)"
 ],
 [
  "^(.*?) \"(.*?)\"의 @번호가 겹칩니다\\.$",
  "The @number of $1 \"$2\" is duplicated."
 ],
 [
  "^(.*?)= 값은 정수여야 합니다: (.*?)$",
  "The $1= value must be a whole number: $2"
 ],
 [
  "^형식: (.*?) \"조건이름\" \\.\\.\\.$",
  "Format: $1 \"condition name\" ..."
 ],
 [
  "^입력 이름이 겹칩니다: \"(.*?)\"$",
  "Duplicate input name: \"$1\""
 ],
 [
  "^액션 '(.*?)'\\(결과를 저장하는 곳\\)$",
  "Action '$1' (where the result goes)"
 ],
 [
  "^등록되지 않은 변수입니다: (.*?)$",
  "This variable isn't registered: $1"
 ],
 [
  "^입력 이름이 겹칩니다: '(.*?)'$",
  "Duplicate input name: '$1'"
 ],
 [
  "^알 수 없는 상태입니다: (.*?)$",
  "Unknown status: $1"
 ],
 [
  "^필수 입력값이 없습니다: (.*?)$",
  "A required input is missing: $1"
 ],
 [
  "^RUNNIVE 브라우저: ([^.?!\\n·]{0,40}?)$",
  "RUNNIVE browser: $1"
 ],
 [
  "^알 수 없는 이동입니다: (.*?)$",
  "Unknown navigation: $1"
 ],
 [
  "^RUNNIVE ([^.?!\\n·]{0,40}?) 오류 보고$",
  "RUNNIVE $1 error report"
 ],
 [
  "^사용 중 \\(조회 실패: (.*?)\\)$",
  "In use (lookup failed: $1)"
 ],
 [
  "^화면을 캡처하지 못했습니다: (.*?)$",
  "Couldn't capture the screen: $1"
 ],
 [
  "^답을 전달하지 못했습니다: (.*?)$",
  "Couldn't pass on the answer: $1"
 ],
 [
  "^알 수 없는 범위입니다: (.*?)$",
  "Unknown scope: $1"
 ],
 [
  "^알 수 없는 대상입니다: (.*?)$",
  "Unknown target: $1"
 ],
 [
  "^알 수 없는 동작입니다: (.*?)$",
  "Unknown action: $1"
 ],
 [
  "^'(.*?)' 뒤에 ([\\d.,]+)초 대기합니다\\.$",
  "Waits $2s after '$1'."
 ],
 [
  "^알 수 없는 알림입니다: (.*?)$",
  "Unknown notification: $1"
 ],
 [
  "^알 수 없는 방식입니다: (.*?)$",
  "Unknown mode: $1"
 ],
 [
  "^([\\s\\S]*?)\n\n그래도 닫으시겠습니까\\?$",
  "$1\n\nClose anyway?"
 ],
 [
  "^🔢 변수 변경: ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?) → ([^.?!\\n·]{0,40}?)$",
  "🔢 Variable changed: $1 $2 → $3"
 ],
 [
  "^'(.*?)': 명령이 실패했습니다(.*?)$",
  "'$1': the command failed$2"
 ],
 [
  "^(.*?)에 값을 입력하지 못했습니다\\.$",
  "Couldn't set the value of $1."
 ],
 [
  "^이번 실행에서 AI에게 ([\\d.,]+)번$",
  "$1 times to the AI in this run"
 ],
 [
  "^현재 열린 비슷한 창: (.*?)\\.$",
  "Similar windows open now: $1."
 ],
 [
  "^(.*?) 값이 숫자가 아닙니다: (.*?)$",
  "The $1 value isn't a number: $2"
 ],
 [
  "^사이클 '(.*?)'\\(반복할 목록\\)$",
  "Cycle '$1' (list to repeat over)"
 ],
 [
  "^유한한 숫자가 아닙니다: (.*?)$",
  "Not a finite number: $1"
 ],
 [
  "^알 수 없는 이름입니다: (.*?)$",
  "Unknown name: $1"
 ],
 [
  "^사용 중 - PID ([^.?!\\n·]{0,40}?), ([^.?!\\n·]{0,40}?)$",
  "In use - PID $1, $2"
 ],
 [
  "^'(.*?)'을\\(를\\) 전송했습니다\\.$",
  "Sent '$1'."
 ],
 [
  "^'(.*?)'\\(으\\)로 답했습니다\\.$",
  "Answered '$1'."
 ],
 [
  "^시작하지 못했습니다 - (.*?)$",
  "Couldn't start - $1"
 ],
 [
  "^(.*?)로 앱이 닫혀 정지했습니다$",
  "Stopped because the app closed due to $1"
 ],
 [
  "^사이클을 복제했습니다: (.*?)$",
  "Duplicated the cycle: $1"
 ],
 [
  "^알 수 없는 탭입니다: (.*?)$",
  "Unknown tab: $1"
 ],
 [
  "^알 수 없는 셸입니다: (.*?)$",
  "Unknown shell: $1"
 ],
 [
  "^변수 업데이트됨: (.*?) = (.*?)$",
  "Variable updated: $1 = $2"
 ],
 [
  "^패키지를 저장했습니다: (.*?)(.*?)$",
  "Saved the package: $1$2"
 ],
 [
  "^패키지를 만들었습니다: (.*?)(.*?)$",
  "Made the package: $1$2"
 ],
 [
  "^패키지 버전 ([\\d.,]+)\\(으\\)로 변경하기 전$",
  "Before switching to package version $1"
 ],
 [
  "^✏️ 이름 '([^.?!\\n·]{0,40}?)' → '([^.?!\\n·]{0,40}?)'([^.?!\\n·]{0,40}?)$",
  "✏️ Name '$1' → '$2'$3"
 ],
 [
  "^화면 상태 복구 실패: (.*?)$",
  "Screen state restore failed: $1"
 ],
 [
  "^'정지 키 하나 더'\\((.*?)\\)$",
  "'Extra stop key' ($1)"
 ],
 [
  "^다시 켜지 못했습니다: (.*?)$",
  "Couldn't restart: $1"
 ],
 [
  "^성공 판정에서 제외합니다: (.*?)$",
  "Removed from the success check: $1"
 ],
 [
  "^텍스트 답이 ([\\d.,]+)자를 넘습니다$",
  "The text answer is over $1 characters"
 ],
 [
  "^변수 변경: ([^.?!\\n·]{0,40}?) := \"([^.?!\\n·]{0,40}?)\"$",
  "Variable changed: $1 := \"$2\""
 ],
 [
  "^변수 계산 실패: (.*?) — (.*?)$",
  "Variable calculation failed: $1 - $2"
 ],
 [
  "^'(.*?)': (.*?)이 표시됐습니다 \\((.*?)\\)$",
  "'$1': $2 opened ($3)"
 ],
 [
  "^창이 (.*?) 상태 그대로입니다$",
  "The window is still $1"
 ],
 [
  "^'(.*?)'이\\(가\\) 끝났습니다\\.$",
  "'$1' ended."
 ],
 [
  "^결과 파일이 없습니다: (.*?)$",
  "The result file doesn't exist: $1"
 ],
 [
  "^📁 '([^.?!\\n·]{0,40}?)' 완료 \\(([^.?!\\n·]{0,40}?)\\): ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "📁 '$1' done ($2): $3$4"
 ],
 [
  "^🪟 창을 닫았습니다: (.*?)$",
  "🪟 Closed the window: $1"
 ],
 [
  "^🤖 AI 판단 완료: ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "🤖 AI decision done: $1$2$3"
 ],
 [
  "^📸 화면 저장 \\(([^.?!\\n·]{0,40}?)\\): ([^.?!\\n·]{0,40}?)$",
  "📸 Save screen ($1): $2"
 ],
 [
  "^찾아 (.*?) \\(이미지 ([\\d.,]+)개, (.*?)\\)$",
  "Find and $1 ($2 images, $3)"
 ],
 [
  "^📝 텍스트 조건: \"(.*?)\"$",
  "📝 Text condition: \"$1\""
 ],
 [
  "^🔁 목록 '([^.?!\\n·]{0,40}?)' ([\\d.,]+)회차: ([^.?!\\n·]{0,40}?)$",
  "🔁 List '$1' pass $2: $3"
 ],
 [
  "^\"(.*?)\" 사이클이 없습니다\\.(.*?)$",
  "There's no \"$1\" cycle.$2"
 ],
 [
  "^사이클 '(.*?)'의 변수 조작$",
  "Variable change in cycle '$1'"
 ],
 [
  "^(.*?) '(.*?)'이\\(가\\) 삭제됩니다$",
  "$1 '$2' will be deleted"
 ],
 [
  "^필수 입력이 없습니다: (.*?)$",
  "A required input is missing: $1"
 ],
 [
  "^입력 '(.*?)'의 허용값: (.*?)$",
  "Allowed values for input '$1': $2"
 ],
 [
  "^적용하지 못했습니다: (.*?)$",
  "Couldn't apply it: $1"
 ],
 [
  "^'(.*?)'에 맞는 대상이 (.*?)\\.$",
  "Matches for '$1': $2."
 ],
 [
  "^\"(.*?)\" 창에 전송했습니다\\.$",
  "Sent to the \"$1\" window."
 ],
 [
  "^밖에서 답하기 오류: (.*?)$",
  "Error answering from outside: $1"
 ],
 [
  "^액션을 복제했습니다: (.*?)$",
  "Duplicated the action: $1"
 ],
 [
  "^알 수 없는 (.*?)입니다: (.*?)$",
  "Unknown $1: $2"
 ],
 [
  "^화면 인식 클릭 액션 생성됨(.*?)(.*?)$",
  "Find-and-click action created$1$2"
 ],
 [
  "^되돌리지 못했습니다: (.*?)$",
  "Couldn't revert: $1"
 ],
 [
  "^복원하지 못했습니다: (.*?)$",
  "Couldn't restore: $1"
 ],
 [
  "^검사하지 못했습니다: (.*?)$",
  "Couldn't check: $1"
 ],
 [
  "^스크립트 저장 완료: (.*?)$",
  "Script saved: $1"
 ],
 [
  "^로그인할 때 켜기 - (.*?)$",
  "Start at sign-in - $1"
 ],
 [
  "^· '(.*?)' 액션에서 정지$",
  "· stopped at action '$1'"
 ],
 [
  "^'(.*?)'의 입력이 차단됩니다$",
  "Input to '$1' is blocked"
 ],
 [
  "^마우스 이동 → \\((.*?),(.*?)\\)$",
  "Mouse move → ($1,$2)"
 ],
 [
  "^화면을 저장했습니다: (.*?)$",
  "Saved the screen: $1"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)' ([^.?!\\n·]{0,40}?) \\(종료 코드 ([^.?!\\n·]{0,40}?)\\)([^.?!\\n·]{0,40}?)$",
  "'$1' $2 (exit code $3)$4"
 ],
 [
  "^📋 (.*?) 붙여넣었습니다\\.$",
  "📋 Pasted $1."
 ],
 [
  "^신호 받음: '([^.?!\\n·]{0,40}?)' \\(([^.?!\\n·]{0,40}?)\\)([^.?!\\n·]{0,40}?)$",
  "Signal received: '$1' ($2)$3"
 ],
 [
  "^AI 판단 대기\\(([^.?!\\n·]{0,40}?)\\): ([^.?!\\n·]{0,40}?)$",
  "Waiting for AI decision ($1): $2"
 ],
 [
  "^찾아 (.*?) \\(텍스트 (.*?), (.*?)\\)$",
  "Find and $1 (text $2, $3)"
 ],
 [
  "^변수 조건: (.*?)이\\(가\\) (.*?)$",
  "Variable condition: $1 $2"
 ],
 [
  "^🔢 변수 조건: ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?)$",
  "🔢 Variable condition: $1 $2 $3"
 ],
 [
  "^프로그램 신호: '(.*?)' (.*?)$",
  "Program signal: '$1' $2"
 ],
 [
  "^고정한 답: \\$\\{([^.?!\\n·]{0,40}?)\\} ← ([^.?!\\n·]{0,40}?)$",
  "Locked-in answer: ${$1} ← $2"
 ],
 [
  "^조건 감지됨\\(가정\\): (.*?)$",
  "Condition detected (assumed): $1"
 ],
 [
  "^조건 미감지\\(가정\\): (.*?)$",
  "Condition not detected (assumed): $1"
 ],
 [
  "^([\\d.,]+)개 파일의 표시를 삭제함$",
  "Removed the mark from $1 files"
 ],
 [
  "^\"(.*?)\" 액션이 없습니다\\.(.*?)$",
  "There's no \"$1\" action.$2"
 ],
 [
  "^\"(.*?)\" 조건이 없습니다\\.(.*?)$",
  "There's no \"$1\" condition.$2"
 ],
 [
  "^액션 '(.*?)'\\(변수 조작\\)$",
  "Action '$1' (variable change)"
 ],
 [
  "^— (.+?) ([\\d.,]+)번 · ([\\d.,]+)/([\\d.,]+)회차 —$",
  "- $1 ×$2 · pass $3/$4 -"
 ],
 [
  "^알 수 없는 명령: (.*?)$",
  "Unknown command: $1"
 ],
 [
  "^(.*?)하지 않았습니다 - (.*?)$",
  "Didn't $1 - $2"
 ],
 [
  "^🤖 ([^.?!\\n·]{0,40}?) 답 \\(([\\d.,]+)초\\): ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "🤖 $1 answer ($2s): $3$4"
 ],
 [
  "^정지하지 못했습니다: (.*?)$",
  "Couldn't stop it: $1"
 ],
 [
  "^새 사이클 추가됨: (.*?)$",
  "New cycle added: $1"
 ],
 [
  "^➕ 되살아남: ([^.?!\\n·]{0,40}?) '([^.?!\\n·]{0,40}?)'$",
  "➕ Restored: $1 '$2'"
 ],
 [
  "^🗑 없어짐: ([^.?!\\n·]{0,40}?) '([^.?!\\n·]{0,40}?)'$",
  "🗑 Removed: $1 '$2'"
 ],
 [
  "^⚙️ (.*?)이\\(가\\) 달라짐$",
  "⚙️ $1 changed"
 ],
 [
  "^알 수 없는 종류입니다: (.*?)$",
  "Unknown type: $1"
 ],
 [
  "^선택하지 못했습니다: (.*?)$",
  "Couldn't pick: $1"
 ],
 [
  "^찾을 수 없습니다: (.*?)$",
  "Not found: $1"
 ],
 [
  "^끝까지 실행됐습니다 \\((.*?)$",
  "Ran to the end ($1"
 ],
 [
  "^\\(제외한 이벤트 ([\\d.,]+)개\\)$",
  "($1 events excluded)"
 ],
 [
  "^변수 '(.*?)' 계산 실패$",
  "Variable '$1' calculation failed"
 ],
 [
  "^변수 변경: ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?) → ([^.?!\\n·]{0,40}?)$",
  "Variable changed: $1 $2 → $3"
 ],
 [
  "^🚨 트리거 발동: (.*?)$",
  "🚨 Trigger fired: $1"
 ],
 [
  "^알 수 없는 수열 방식: (.*?)$",
  "Unknown sequence type: $1"
 ],
 [
  "^⚠️ (.*?)\\. 정지합니다\\.$",
  "⚠️ $1. Stopping."
 ],
 [
  "^↕️ 스크롤 ([^.?!\\n·]{0,40}?) \\(([\\d.,]+)틱\\)$",
  "↕️ Scroll $1 ($2 ticks)"
 ],
 [
  "^\\(📌 고정한 답: ([^.?!\\n·]{0,40}?)\\)$",
  "(📌 locked-in answer: $1)"
 ],
 [
  "^맞는 대상이 ([\\d.,]+)개입니다$",
  "$1 targets match"
 ],
 [
  "^\\[전체 반복 ([\\d.,]+)회차\\]$",
  "[Repeat all, pass $1]"
 ],
 [
  "^'(.*?)' 시험 실행 실패$",
  "'$1' test run failed"
 ],
 [
  "^알 수 없는 대기 방식: (.*?)$",
  "Unknown wait type: $1"
 ],
 [
  "^QR 읽기 정상 · ([^.?!\\n·]{0,40}?)$",
  "QR reading OK · $1"
 ],
 [
  "^구성 점검 실패: (.*?)$",
  "Setup check failed: $1"
 ],
 [
  "^AI 실행 실패\\(([^.?!\\n·]{0,40}?)\\)$",
  "AI run failed ($1)"
 ],
 [
  "^⚠ 새로 생긴 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "⚠ New $1: $2"
 ],
 [
  "^이름 '([^.?!\\n·]{0,40}?)' → '([^.?!\\n·]{0,40}?)'([^.?!\\n·]{0,40}?)$",
  "Name '$1' → '$2'$3"
 ],
 [
  "^파일 복구 실패: (.*?)$",
  "File restore failed: $1"
 ],
 [
  "^열지 못했습니다: (.*?)$",
  "Couldn't open it: $1"
 ],
 [
  "^📌 '([^.?!\\n·]{0,40}?)' 판단을 ([^.?!\\n·]{0,40}?)$",
  "📌 '$1' decision $2"
 ],
 [
  "^AI 판단 '([^.?!\\n·]{0,40}?)': ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "AI decision '$1': $2$3"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)' 실행 실패: ([^.?!\\n·]{0,40}?)$",
  "'$1' failed to run: $2"
 ],
 [
  "^📥 받은 파일: ([^.?!\\n·]{0,40}?)$",
  "📥 Downloaded file: $1"
 ],
 [
  "^🌐 브라우저 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "🌐 Browser $1: $2"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)' 완료 \\(([^.?!\\n·]{0,40}?)\\): ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "'$1' done ($2): $3$4"
 ],
 [
  "^파일이 없습니다: (.*?)$",
  "File not found: $1"
 ],
 [
  "^원본이 없습니다: (.*?)$",
  "The source doesn't exist: $1"
 ],
 [
  "^폴더가 없습니다: (.*?)$",
  "Folder not found: $1"
 ],
 [
  "^명령이 실패했습니다(.*?)$",
  "The command failed$1"
 ],
 [
  "^창을 닫았습니다: (.*?)$",
  "Closed the window: $1"
 ],
 [
  "^연산=([^.?!\\n·]{0,40}?), 재료=\"([^.?!\\n·]{0,40}?)\"$",
  "operation=$1, input=\"$2\""
 ],
 [
  "^AI 판단 완료: ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "AI decision done: $1$2$3"
 ],
 [
  "^판단 설정 오류: (.*?)$",
  "Decision setting error: $1"
 ],
 [
  "^이번 실행만 ([\\d.,]+)번 더$",
  "$1 more for this run only"
 ],
 [
  "^↕ 스크롤 ([^.?!\\n·]{0,40}?) \\(([\\d.,]+)틱\\)$",
  "↕ Scroll $1 ($2 ticks)"
 ],
 [
  "^⚙️ 프로그램 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "⚙️ Program $1: $2"
 ],
 [
  "^화면 저장 \\(([^.?!\\n·]{0,40}?)\\): ([^.?!\\n·]{0,40}?)$",
  "Save screen ($1): $2"
 ],
 [
  "^텍스트 조건: \"(.*?)\"$",
  "Text condition: \"$1\""
 ],
 [
  "^🤖 AI 판단: ([^.?!\\n·]{0,40}?)$",
  "🤖 AI decision: $1"
 ],
 [
  "^· ⏱ 뒤에 ([^.?!\\n·]{0,40}?) 대기$",
  "· ⏱ then wait $1"
 ],
 [
  "^🔀 '([^.?!\\n·]{0,40}?)' 확인: ([^.?!\\n·]{0,40}?)$",
  "🔀 Check '$1': $2"
 ],
 [
  "^목록 '([^.?!\\n·]{0,40}?)' ([\\d.,]+)회차: ([^.?!\\n·]{0,40}?)$",
  "List '$1' pass $2: $3"
 ],
 [
  "^\\(받지 못함: ([^.?!\\n·]{0,40}?)\\)$",
  "(not received: $1)"
 ],
 [
  "^참고할 경고 ([\\d.,]+)개$",
  "$1 warnings worth knowing"
 ],
 [
  "^· 대기 시간 초과로 정지 (.*?)$",
  "· stopped after a wait timed out $1"
 ],
 [
  "^· 완료되지 않음 (.*?)$",
  "· didn't finish $1"
 ],
 [
  "^· 시작 실패 ([^.?!\\n·]{0,40}?)$",
  "· didn't start $1"
 ],
 [
  "^AI 판단 ([\\d.,]+)번: ([^.?!\\n·]{0,40}?)$",
  "$1 AI decisions: $2"
 ],
 [
  "^사이클 삭제됨: (.*?)$",
  "Cycle deleted: $1"
 ],
 [
  "^사이클 수정됨: (.*?)$",
  "Cycle edited: $1"
 ],
 [
  "^전송 중 오류: (.*?)$",
  "Error while sending: $1"
 ],
 [
  "^조건 추가됨 \\((.*?)\\)$",
  "Condition added ($1)"
 ],
 [
  "^되살아남: ([^.?!\\n·]{0,40}?) '([^.?!\\n·]{0,40}?)'$",
  "Restored: $1 '$2'"
 ],
 [
  "^\\((.*?)도 종료했습니다\\)$",
  "(also ended $1)"
 ],
 [
  "^브라우저 이동 (.*?):(.*?)$",
  "Browser navigation $1:$2"
 ],
 [
  "^브라우저 행동 (.*?):(.*?)$",
  "Browser action $1:$2"
 ],
 [
  "^내보내기 실패: (.*?)$",
  "Export failed: $1"
 ],
 [
  "^텍스트 조건 '(.*?)'$",
  "Text condition '$1'"
 ],
 [
  "^\\(종료 코드 ([^.?!\\n·]{0,40}?)\\)\\.$",
  "(exit code $1)."
 ],
 [
  "^(.*?) 붙여넣었습니다\\.$",
  "Pasted $1."
 ],
 [
  "^오늘 AI에게 ([\\d.,]+)번$",
  "$1 times to the AI today"
 ],
 [
  "^🧮 ([^.?!\\n·]{0,40}?) 확인합니다\\.$",
  "🧮 Asking $1."
 ],
 [
  "^([\\d.,]+)번 \\(모두 실패\\)$",
  "$1 times (all failed)"
 ],
 [
  "^변수 조건: ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?)$",
  "Variable condition: $1 $2 $3"
 ],
 [
  "^\\( 고정한 답: ([^.?!\\n·]{0,40}?)\\)$",
  "( locked-in answer: $1)"
 ],
 [
  "^읽은 텍스트: \"([^.?!\\n·]{0,40}?)\"$",
  "Text read: \"$1\""
 ],
 [
  "^설치됨 \\(버전 (.*?)\\)$",
  "Installed (version $1)"
 ],
 [
  "^\\(남은 기간 ([\\d.,]+)일\\)$",
  "($1 days left)"
 ],
 [
  "^이미지 조건 \"(.*?)\"$",
  "Image condition \"$1\""
 ],
 [
  "^([^.?!\\n·]{0,40}?) 확인할 것: ([^.?!\\n·]{0,40}?)$",
  "$1 to check: $2"
 ],
 [
  "^모델 준비됨: (.*?)$",
  "Model ready: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 호출 실패: ([^.?!\\n·]{0,40}?)$",
  "$1 call failed: $2"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 답 \\(([\\d.,]+)초\\): ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "$1 answer ($2s): $3$4"
 ],
 [
  "^조건 삭제됨: (.*?)(.*?)$",
  "Condition deleted: $1$2"
 ],
 [
  "^변수 삭제됨: (.*?)(.*?)$",
  "Variable deleted: $1$2"
 ],
 [
  "^새로 생긴 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "New $1: $2"
 ],
 [
  "^없어짐: ([^.?!\\n·]{0,40}?) '([^.?!\\n·]{0,40}?)'$",
  "Removed: $1 '$2'"
 ],
 [
  "^(.*?)이\\(가\\) 달라짐$",
  "$1 changed"
 ],
 [
  "^\\(시작 후 ([\\d.,]+)분\\)$",
  "($1 min after start)"
 ],
 [
  "^연결된 AI\\(([^.?!\\n·]{0,40}?)\\)$",
  "Connected AI ($1)"
 ],
 [
  "^■ 문의\n   ([\\s\\S]*?)$",
  "■ Contact\n   $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) · ([^.?!\\n·]{0,40}?)([\\d.,]+)번째 ([^.?!\\n·]{0,40}?)부터$",
  "$1 · from $4 #$2$3"
 ],
 [
  "^화면 인식 클릭 '([^.?!\\n·]{0,40}?)'$",
  "Find and click '$1'"
 ],
 [
  "^스크롤 ([^.?!\\n·]{0,40}?) \\(([^.?!\\n·]{0,40}?),([^.?!\\n·]{0,40}?)\\)$",
  "Scroll $1 ($2,$3)"
 ],
 [
  "^트리거 발동: (.*?)$",
  "Trigger fired: $1"
 ],
 [
  "^(.*?)\\. 정지합니다\\.$",
  "$1. Stopping."
 ],
 [
  "^🖱 더블클릭 ([^.?!\\n·]{0,40}?)$",
  "🖱 Double-click $1"
 ],
 [
  "^\\[([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?) 동안 반복\\]$",
  "[repeat for $1$2]"
 ],
 [
  "^액션 실행 \\(([^.?!\\n·]{0,40}?)\\)$",
  "Run action ($1)"
 ],
 [
  "^· ‘([^.?!\\n·]{0,40}?)’ 창 안$",
  "· in the ‘$1’ window"
 ],
 [
  "^· 뒤에 ([^.?!\\n·]{0,40}?) 대기$",
  "· then wait $1"
 ],
 [
  "^제한 시간\\(([\\d.,]+)초\\)$",
  "time limit ($1s)"
 ],
 [
  "^([^.?!\\n·]{0,40}?)x([^.?!\\n·]{0,40}?) 원점=\\(([^.?!\\n·]{0,40}?),([^.?!\\n·]{0,40}?)\\)$",
  "$1x$2 origin=($3,$4)"
 ],
 [
  "^\\(사용하는 곳: ([^.?!\\n·]{0,40}?)\\)$",
  "(used in: $1)"
 ],
 [
  "^화면 인식 클릭 \"([^.?!\\n·]{0,40}?)\"$",
  "Find and click \"$1\""
 ],
 [
  "^생성 시각: ([^.?!\\n·]{0,40}?)$",
  "Created: $1"
 ],
 [
  "^실행 형태: ([^.?!\\n·]{0,40}?)$",
  "Run type: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?)\\(AI 회사\\)$",
  "$1 (AI company)"
 ],
 [
  "^창 선택됨: ([^.?!\\n·]{0,40}?)$",
  "Window selected: $1"
 ],
 [
  "^이 PC에서 ([^.?!\\n·]{0,40}?)$",
  "On this PC: $1"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)' 판단을 ([^.?!\\n·]{0,40}?)$",
  "'$1' decision $2"
 ],
 [
  "^기간: ([^.?!\\n·]{0,40}?) ~ ([^.?!\\n·]{0,40}?)$",
  "Period: $1 - $2"
 ],
 [
  "^▶️ 실행: ([^.?!\\n·]{0,40}?)$",
  "▶️ Run: $1"
 ],
 [
  "^받은 파일: ([^.?!\\n·]{0,40}?)$",
  "Downloaded file: $1"
 ],
 [
  "^브라우저 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "Browser $1: $2"
 ],
 [
  "^([^.?!\\n·]{0,40}?) \\(원문: ([^.?!\\n·]{0,40}?)\\)$",
  "$1 (original: $2)"
 ],
 [
  "^제한 시간 ([\\d.,]+)초$",
  "Time limit $1s"
 ],
 [
  "^([\\d.,]+)개 찾았습니다$",
  "Found $1"
 ],
 [
  "^실패 처리: ([^.?!\\n·]{0,40}?)$",
  "Failure handling: $1"
 ],
 [
  "^오늘만 ([\\d.,]+)번 더$",
  "$1 more for today only"
 ],
 [
  "^프로그램 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "Program $1: $2"
 ],
 [
  "^AI 판단: ([^.?!\\n·]{0,40}?)$",
  "AI decision: $1"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)' 확인: ([^.?!\\n·]{0,40}?)$",
  "Check '$1': $2"
 ],
 [
  "^전체 실행: ([^.?!\\n·]{0,40}?)$",
  "Run plan: $1"
 ],
 [
  "^빠진 파일: ([^.?!\\n·]{0,40}?)$",
  "Missing files: $1"
 ],
 [
  "^기술 정보: ([^.?!\\n·]{0,40}?)$",
  "Technical info: $1"
 ],
 [
  "^, 오류: ([^.?!\\n·]{0,40}?)$",
  ", error: $1"
 ],
 [
  "^종료 코드 ([^.?!\\n·]{0,40}?)$",
  "Exit code $1"
 ],
 [
  "^서버 오류 ([^.?!\\n·]{0,40}?)$",
  "Server error $1"
 ],
 [
  "^\\(경고 ([\\d.,]+)개\\)$",
  "($1 warnings)"
 ],
 [
  "^([\\d.,]+)번 포트: ([^.?!\\n·]{0,40}?)$",
  "Port $1: $2"
 ],
 [
  "^([^.?!\\n·]{0,40}?): \\[가림\\]$",
  "$1: [hidden]"
 ],
 [
  "^키보드 \\(([^.?!\\n·]{0,40}?)\\)$",
  "Keyboard ($1)"
 ],
 [
  "^첫 번째: ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "First: $1$2"
 ],
 [
  "^첫 번째: ([^.?!\\n·]{0,40}?)$",
  "First: $1"
 ],
 [
  "^\\(빌드: ([^.?!\\n·]{0,40}?)\\)$",
  "(build: $1)"
 ],
 [
  "^만든 날: ([^.?!\\n·]{0,40}?)$",
  "Created: $1"
 ],
 [
  "^\\(텍스트 ([\\d.,]+)자\\)$",
  "($1 chars)"
 ],
 [
  "^키 입력: ([^.?!\\n·]{0,40}?)$",
  "Key input: $1"
 ],
 [
  "^(.*?) 스크롤묶음$",
  "$1 scroll group"
 ],
 [
  "^▶ 실행: ([^.?!\\n·]{0,40}?)$",
  "▶ Run: $1"
 ],
 [
  "^판단 '([^.?!\\n·]{0,40}?)':$",
  "Decision '$1':"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 확인합니다\\.$",
  "Asking $1."
 ],
 [
  "^([^.?!\\n·]{0,40}?)~([\\d.,]+)초 무작위$",
  "$1-$2s random"
 ],
 [
  "^\\(사이클 ([^.?!\\n·]{0,40}?)\\)$",
  "(cycle $1)"
 ],
 [
  "^종류 ([^.?!\\n·]{0,40}?) → ([^.?!\\n·]{0,40}?)$",
  "Type $1 → $2"
 ],
 [
  "^좌표 ([^.?!\\n·]{0,40}?) → ([^.?!\\n·]{0,40}?)$",
  "Position $1 → $2"
 ],
 [
  "^([^.?!\\n·]{0,40}?) ([\\d.,]+)개 → ([\\d.,]+)개$",
  "$1 $2 → $3"
 ],
 [
  "^([^.?!\\n·]{0,40}?) \\(줄 ([^.?!\\n·]{0,40}?)\\)$",
  "$1 (line $2)"
 ],
 [
  "^첫 번째 ([^.?!\\n·]{0,40}?)$",
  "first $1"
 ],
 [
  "^다중 클릭 ([^.?!\\n·]{0,40}?)$",
  "Multi-click $1"
 ],
 [
  "^반복: ([^.?!\\n·]{0,40}?)$",
  "Repeat: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 복사본 ([^.?!\\n·]{0,40}?)$",
  "$1 copy $2"
 ],
 [
  "^([\\d.,]+)장 / ([\\d.,]+)장$",
  "$1 / $2 images"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 키 유지$",
  "$1 key hold"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 다중 클릭$",
  "$1 multi-click"
 ],
 [
  "^([\\s\\S]*?)\n경로: ([\\s\\S]*?)$",
  "$1\nPath: $2"
 ],
 [
  "^목적지: ([^.?!\\n·]{0,40}?)$",
  "Destination: $1"
 ],
 [
  "^더블클릭 ([^.?!\\n·]{0,40}?)$",
  "Double-click $1"
 ],
 [
  "^스레드 ([^.?!\\n·]{0,40}?)$",
  "Thread $1"
 ],
 [
  "^오류: ([^.?!\\n·]{0,40}?)$",
  "Error: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 탭에서$",
  "in the $1 tab"
 ],
 [
  "^([^.?!\\n·]{0,40}?)됨 \\(([^.?!\\n·]{0,40}?)\\)$",
  "$1 ($2)"
 ],
 [
  "^요일: ([^.?!\\n·]{0,40}?)$",
  "Days: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 이어서$",
  "$1 continued"
 ],
 [
  "^액션: ([^.?!\\n·]{0,40}?)$",
  "Action: $1"
 ],
 [
  "^([\\d.,]+)번 '([^.?!\\n·]{0,40}?)'$",
  "#$1 '$2'"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 복사본$",
  "$1 copy"
 ],
 [
  "^키 ([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "Key $1: $2"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 드래그$",
  "$1 drag"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 스크롤$",
  "$1 scroll"
 ],
 [
  "^([\\d.,]+)번 반복$",
  "Repeat $1 times"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)' 창$",
  "'$1' window"
 ],
 [
  "^트리거 ([^.?!\\n·]{0,40}?)$",
  "Trigger $1"
 ],
 [
  "^([\\d.,]+)개 이상$",
  "$1 or more"
 ],
 [
  "^기타 ([^.?!\\n·]{0,40}?)$",
  "Other $1"
 ],
 [
  "^외 ([\\d.,]+)곳$",
  "and $1 more"
 ],
 [
  "^\\(([\\d.,]+)개\\)$",
  "($1)"
 ],
 [
  "^([\\d.,]+)행: (.*?)$",
  "Line $1: $2"
 ],
 [
  "^사이클([^.?!\\n·]{0,40}?)$",
  "Cycle$1"
 ],
 [
  "^([^.?!\\n·]{0,40}?)행:$",
  "Line $1:"
 ],
 [
  "^([\\d.,]+)번째$",
  "#$1"
 ],
 [
  "^조건([^.?!\\n·]{0,40}?)$",
  "Condition$1"
 ],
 [
  "^([^.?!\\n·]{0,40}?)~([\\d.,]+)개$",
  "$1-$2"
 ]
]);
    en.parts = (en.parts || []).concat([
 [
  "⚠️ 키보드 보안 프로그램이 실행되는 PC에서 브라우저에 텍스트를 입력했습니다\\. 비밀번호·인증서 입력란이라면 RUNNIVE 입력이 틀린 값으로 들어가 다시 시도할 때마다 오류가 쌓여 계정이 잠길 수 있습니다 - 직접 입력한 뒤 선택하세요\\.",
  "⚠️ Text was typed into the browser on a PC running a keyboard security program. If it's a password or certificate field, RUNNIVE's input may go in as the wrong value, and each retry adds an error that can lock the account - type it yourself, then choose."
 ],
 [
  "현재 페이지에 맞는 대상이 없습니다 — 페이지 내용이 변경됐거나 종류·이름이 다릅니다\\(오른쪽 브라우저에서 페이지를 보며 다시 선택하세요\\)\\.",
  "There's nothing like it on the page now - the page changed or the type or name differs (look at the page in the browser on the right and pick again)."
 ],
 [
  "· 완료되지 않음: 실행 중에 앱이 꺼짐\\(재부팅·정전 등\\)\\. 시작 실패: 다른 실행이 진행 중이어서 시작하지 않음 - 실행 수에는 추가하지 않음\\.",
  "· Didn't finish: the app closed during the run (reboot, power loss, etc.). Didn't start: another run was going, so it didn't start - not counted in runs."
 ],
 [
  "로그인 화면으로 보입니다\\((.*?)\\) - 로그인이 풀렸을 수 있습니다\\. 그 브라우저에서 한 번 로그인하면 다음부터 유지됩니다\\.",
  "It looks like a sign-in screen ($1) - you may have been signed out. Sign in once in that browser and it stays signed in after that."
 ],
 [
  "단, 판단하는 대상\\(메모·주문·화면 내용\\)이 실행마다 변경되면 우연히 같은 답이 이어진 것일 수 있으니 고정하지 마세요\\.",
  "But if what's being judged (a note, an order, the screen content) changes every run, the same answers may be a coincidence, so don't lock it in."
 ],
 [
  "연결된 AI는 대화 중일 때만 답합니다 - 항상 AI에게 요청하려면 ⚙️ 설정 → AI 연결 → 창 없이 질문을 사용하세요\\.",
  "A connected AI only answers while in a conversation - to always leave it to an AI, use ⚙️ Settings → AI connections → Ask without a window."
 ],
 [
  "— (.*?)\\. 사용자 등 다른 실행기를 함께 지정하거나, 판단에서 '풀릴 때까지 대기한 뒤 다시 질문'을 켜세요",
  "- $1. Add another source such as a person, or turn on 'Wait until it resets and ask again' in the decision"
 ],
 [
  "— 창 없이 질문하는 AI는 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요",
  "- turn on AI asked without a window in ⚙️ Settings → AI connections → Ask without a window and check that it's installed and signed in"
 ],
 [
  "단축키로 시작한 실행은 정지한 위치를 저장하지 않습니다\\. 실행된 내용을 화면에서 확인하세요\\.",
  "Runs started by a shortcut don't save where they stopped - check the screen to see how far they got."
 ],
 [
  "변경된 줄이 ([\\d.,]+)줄 더 있습니다\\(전부 보려면 적용하지 말고 작업을 열어 확인하세요\\)",
  "… $1 more changed lines (to see them all, don't apply - open the macro and check)"
 ],
 [
  "페이지에 ([\\d.,]+)개 있지만 보이지 않습니다 — 숨겨져 있거나 아직 펼쳐지지 않았습니다\\.",
  "There are $1 on the page, but none is visible - they're hidden or not expanded yet."
 ],
 [
  "이 매크로는 프로그램·파일 경로 같은 위치에 입력값이 들어가 값마다 사용자 확인이 필요합니다\\.",
  "This macro puts inputs into places like program or file paths, so each value needs the user's confirmation."
 ],
 [
  "\\(이 봇에 웹훅이 설정돼 있거나 다른 프로그램이 같은 봇으로 받고 있으면 사용할 수 없습니다\\)",
  "(it can't be used if this bot has a webhook or another program is receiving with the same bot)"
 ],
 [
  "\\(매크로 이름, 정지한 이유, 화면 내용은 저장하지 않았습니다\\. 횟수와 날짜만 있습니다\\.\\)",
  "(Macro names, stop reasons and screen content aren't included. Only counts and dates.)"
 ],
 [
  "매크로 (.*?) \\((.*?)\\): 실행 ([\\d.,]+)번 - (.*?) \\| (\\S+)",
  "Macro $1 ($2): $3 runs - $4 | $5"
 ],
 [
  "→ (.*?)이 표시될 때까지 최대 ([\\d.,]+)초 대기\\(리허설은 켜지 않아 건너뜀\\)",
  "→ waits up to $2s for $1 to open (skipped in rehearsal since it isn't started)"
 ],
 [
  "다음 회차\\((.*?)\\) (.*?)\\((.*?)\\) (.*?)에 다시 대기합니다\\.",
  "It waits again for the next one ($1) $2 ($3) $4."
 ],
 [
  "실행 후 대기·변수 조작은 아래 사이클로 이동해 원래처럼 모두 실행한 뒤에 합니다\\.",
  "The after-run wait and variable changes move to the lower cycle, so they still happen after everything runs, as before."
 ],
 [
  "\\(보고 파일 (.*?)을 붙여 주세요 - 메일 쓰는 칸에서 Ctrl\\+V\\)",
  "(Please attach the report file $1 - Ctrl+V in the email body)"
 ],
 [
  "변수 '(.*?)'은\\(는\\) 비웠습니다\\(지난 값으로 잘못 가지 않게\\)\\.",
  "Variable '$1' was cleared (so an old value isn't used by mistake)."
 ],
 [
  "원래 사이클이 실행 순서에 없어 새 사이클도 실행 순서에 추가하지 않았습니다\\.",
  "The original cycle isn't in the run order, so the new cycle wasn't added to the run order either."
 ],
 [
  "· 연습: 이름이 '연습'으로 시작하는 매크로\\. 본인: 기타 매크로\\.",
  "· Practice: macros whose name starts with '연습'. Own: all other macros."
 ],
 [
  "시작 실패 기록: (.*?) 문의를 전송할 때 이 파일을 함께 전송해 주세요\\.",
  "Startup failure record: $1 Please include this file when you contact us."
 ],
 [
  "· 자주 정지한 위치: (.*?) - (.*?) \\(([\\d.,]+)번\\)",
  "· Frequent stop: $1 - $2 ($3 times)"
 ],
 [
  "그 매크로를 열고 ▶를 누르면 정지한 위치부터 계속할 수 있습니다\\.",
  "Open that macro and press ▶ to continue from where it stopped."
 ],
 [
  "\\('(.*?)'은\\(는\\) PC 앞에서만 선택할 수 있습니다\\.\\)",
  "('$1' can only be chosen at the PC.)"
 ],
 [
  "([\\d.,]+)곳이 \\*\\*삭제된 액션\\*\\*과 연결되어 있습니다\\.",
  "$1 places point to **deleted actions**."
 ],
 [
  "\\(아직 ([\\d.,]+)곳에서 사용하고 있습니다: (.*?)\\)",
  "(still used in $1 places: $2)"
 ],
 [
  "RUNNIVE 시작 실패 보고서 오류: (.*?) (\\S+)",
  "RUNNIVE startup failure report Error: $1 $2"
 ],
 [
  "\\(리허설: 목록이 아직 비어 있어 한 회차만 표시합니다\\)",
  "(rehearsal: the list is still empty, so only one pass is shown)"
 ],
 [
  "같은 이름이 여러 개이므로 @번호를 붙여야 합니다: (\\S+)",
  "Several share the same name, so use @number to point to one: $1"
 ],
 [
  "이 매크로는 실행할 때마다 사용자 확인이 필요합니다\\.",
  "This macro needs the user's confirmation every time it runs."
 ],
 [
  "— (.*?)은\\(는\\) 이동할 위치가 없어 빠졌습니다",
  "- $1 had nowhere to move and was dropped"
 ],
 [
  "\\(이 조건을 사용하던 (.*?)도 함께 정리했습니다\\)",
  "(also cleaned up the $1 that used this condition)"
 ],
 [
  "액션 ([\\d.,]+)개가 모두 꺼진 상태입니다\\.",
  "All $1 actions are turned off."
 ],
 [
  "\\(이미 있던 ([\\d.,]+)개는 그대로 둠\\)",
  "($1 that already existed were left as is)"
 ],
 [
  "\\(이미 ([\\d.,]+)번 다시 시도했습니다\\)",
  "(already retried $1 times)"
 ],
 [
  "\\[예\\]를 누르면 파일이 있는 폴더를 엽니다\\.",
  "Press [Yes] to open the folder with the file."
 ],
 [
  "\\(부분 시작 엔진 정리도 실패: (.*?)\\)",
  "(cleaning up the partly started engine also failed: $1)"
 ],
 [
  "\\(오래된 앞부분은 크기 제한으로 삭제했습니다\\)",
  "(older parts were removed to keep the size down)"
 ],
 [
  "\\(AI가 시작한 리허설에서는 읽지 않습니다\\)",
  "(not read in a rehearsal started by an AI)"
 ],
 [
  "\\(리허설에서는 값을 실제로 변경하지 않습니다\\)",
  "(the value isn't actually changed in rehearsal)"
 ],
 [
  "\\((.*?)은\\(는\\) 그대로 이동했습니다\\)",
  "($1 moved as is)"
 ],
 [
  "\\(리허설에서는 값을 실제로 저장하지 않습니다\\)",
  "(the value isn't actually stored in rehearsal)"
 ],
 [
  "\\(매크로 정지 처리도 실패: (.*?)\\)",
  "(stopping the macro also failed: $1)"
 ],
 [
  "한 회차를 모두 확인했으면 ■ 정지를 누르세요\\.",
  "Once you've seen one full pass, end it with ■ Stop."
 ],
 [
  "\\(저장한 보안 키와 같은 텍스트는 가렸습니다\\)",
  "(text matching secrets was hidden)"
 ],
 [
  "저장 폴더도 함께 삭제해주세요: (\\S+)",
  "Please also delete the save folder: $1"
 ],
 [
  "저장 폴더도 함께 삭제해주세요: (\\S+)",
  "Please also delete the save folder: $1"
 ],
 [
  "\\(제외한 이벤트 ([\\d.,]+)개\\)",
  "($1 events excluded)"
 ],
 [
  "\\(리허설: 실행할 때 값을 입력합니다\\)",
  "(rehearsal: the value goes in during a real run)"
 ],
 [
  "\\[전체 반복 ([\\d.,]+)회차\\]",
  "[Repeat all, pass $1]"
 ],
 [
  "\\(이 문장이 읽는 옵션: (.*?)\\)",
  "(options this statement reads: $1)"
 ],
 [
  "(.*?)는 다른 키로 정해 주세요\\.",
  "Set $1 to a different key."
 ],
 [
  "내일 같은 시각에 다시 대기합니다\\.",
  "It waits again at the same time tomorrow."
 ],
 [
  "- (.*?) 입력은 캡처할 수 없음",
  "- $1 input can't be captured"
 ],
 [
  "\\(리허설에서는 종료하지 않습니다\\)",
  "(not ended in rehearsal)"
 ],
 [
  "\\(리허설에서는 대기하지 않습니다\\)",
  "(doesn't wait in rehearsal)"
 ],
 [
  "\\(리허설에서는 저장하지 않습니다\\)",
  "(not saved in rehearsal)"
 ],
 [
  "\\(리허설에서는 실행하지 않습니다\\)",
  "(not run in rehearsal)"
 ],
 [
  "현재 열린 비슷한 창: (.*?)\\.",
  "Similar windows open now: $1."
 ],
 [
  "\\(리허설에서는 전송하지 않습니다\\)",
  "(not sent in rehearsal)"
 ],
 [
  "\\(네이티브 충돌 기록 있음\\)",
  "(native crash record present)"
 ],
 [
  "이 매크로를 처음 실행합니다\\.",
  "This macro is running for the first time."
 ],
 [
  "· '(.*?)' 액션까지 완료",
  "· finished up to action '$1'"
 ],
 [
  "· '(.*?)' 액션에서 정지",
  "· stopped at action '$1'"
 ],
 [
  "\\(등장 대기 트리거 포함\\)",
  "(includes a wait-for-appear trigger)"
 ],
 [
  "\\((.*?)도 종료했습니다\\)",
  "(also ended $1)"
 ],
 [
  "· 리허설은 포함하지 않습니다\\.",
  "· Rehearsals aren't counted."
 ],
 [
  "\\(사이클에 추가하지 않음\\)",
  "(not added to a cycle)"
 ],
 [
  "\\(제한 시간 초과\\)\\.",
  "(time limit exceeded)."
 ],
 [
  "\\(둘 다 있습니다\\)",
  "(both are there)"
 ],
 [
  "\\(둘 다 없습니다\\)",
  "(neither is there)"
 ],
 [
  "· 스크린샷 포함",
  "· includes a screenshot"
 ]
]);
    // 🤖 AI에게 다시 시키기(ai_task, 2026-12-15)
    Object.assign(en.text, {
 "AI에게 작업 요청": "Give AI a task",
 "🤖 AI에게 작업 요청 내용(스크린샷 없음)": "🤖 Task text for AI (no screenshot)",
 "작업을 요청할 AI는 Claude Code 또는 Codex입니다.": "The AI to give the task to is Claude Code or Codex.",
 "AI에게 전송할 프롬프트가 필요합니다.": "The text to send to the AI is required.",
 "저장한 보안 키는 AI에게 전송하지 않습니다. 글에서 ${비밀:…}을 제외하세요.": "Secret values aren't sent to AI. Remove ${비밀:…} from the text.",
 "AI가 일할 폴더가 필요합니다.": "The folder the AI works in is required.",
 "그 폴더 안 파일을 수정할 수 있음": "may edit files in that folder",
 "읽기만": "read only",
 "저장한 보안 키는 AI에게 전송하지 않습니다. 글에서 비밀 입력·저장한 보안 키를 제외하세요.": "Secret values aren't sent to AI. Remove secret inputs and saved passwords from the text.",
 "AI에게 전송할 프롬프트가 비어 있습니다.": "The text to send to the AI is empty.",
 "전송할지 확인을 받지 못해 전송하지 않았습니다.": "Didn't send because no one confirmed sending.",
 "사용자가 전송하지 않기로 선택해 정지합니다.": "Stopping because you chose not to send.",
 "RUNNIVE의 AI 질문 상한에 도달해 전송하지 않았습니다.": "Didn't send because RUNNIVE's AI question limit was reached.",
 "전송할 프롬프트를 만들지 못했습니다.": "Couldn't build the text to send.",
 "형식: ai_task \"이름\" \"요청 내용\" ai=claude|codex dir=\"폴더\"": "Format: ai_task \"name\" \"task text\" ai=claude|codex dir=\"folder\"",
 "AI가 일할 폴더 dir=\"폴더\"가 필요합니다.": "The folder the AI works in, dir=\"folder\", is required."
    });
    en.patterns = (en.patterns || []).concat([
 ["^🤖 AI에게: (.*?)$", "🤖 To AI: $1"],
 ["^작업을 요청할 수 없는 실행기입니다: (.*?)$", "This source can't take a task: $1"],
 ["^AI 요청에 실패하였습니다: (.*?)$", "Couldn't call the AI: $1"],
 ["^🤖 (.*?)에게 이 글을 전송할까요\\? 글은 AI 회사로 갑니다\\. 폴더: (.*?) · 권한: (.*?)\\n\\n([\\s\\S]*)$", "🤖 Send this text to $1? It goes to the AI company. Folder: $2 · Access: $3\n\n$!4"],
 ["^AI에게 전송: (.*?)$", "Send to AI: $1"],
 ["^작업을 요청할 AI가 올바르지 않습니다\\((.*?)\\)\\.$", "The AI to give the task to isn't valid ($1)."],
 ["^(.*?)을\\(를\\) 지금 사용할 수 없습니다\\. ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요\\.$", "$1 can't be used right now. Turn it on in ⚙️ Settings → AI connections → Ask without a window, and check that it's installed and signed in."],
 ["^(.*?)의 사용 한도로 (.*?)까지 전송할 수 없습니다\\.$", "Can't send until $2 because of $1's usage limit."],
 ["^(.*?)에게 전송할 프롬프트를 확인할 사람이 없어 전송하지 않았습니다\\.$", "Didn't send because no one is here to check the text for $1."],
 ["^⏸ '(.*?)': (.*?)에게 전송할 프롬프트를 확인해 주세요$", "⏸ '$!1': check the text to send to $2"],
 ["^🤖 '(.*?)': (.*?)에게 작업을 요청했습니다 - 끝날 때까지 대기합니다$", "🤖 '$!1': gave the task to $2 - waiting until it finishes"],
 ["^(.*?)이\\(가\\) 작업을 완료하지 못했습니다\\.$", "$1 couldn't finish the task."],
 ["^✓ '(.*?)': (.*?)이\\(가\\) 일을 마쳤습니다(.*?)$", "✓ '$!1': $2 finished the task$!3"],
 ["^(.*?)을\\(를\\) 부르지 못했습니다\\.$", "Couldn't call $1."],
 ["^([\\d.,]+)초 안에 끝나지 않아 종료했습니다\\.$", "Ended it because it didn't finish within $1 seconds."],
 ["^🤖 AI에게 작업 요청 \\((.*?)\\): (.*?) \\(리허설에서는 전송하지 않습니다\\)$", "🤖 Give AI a task ($1): $!2 (not sent in a rehearsal)"],
 ["^ai는 claude 또는 codex여야 합니다: (.*?)$", "ai must be claude or codex: $1"]
    ]);
})();
(function () {
    // 녹화 편집기의 '지운 자리'(2026-12-15).
    const en = window.ORNEL_I18N.en;
    Object.assign(en.text, {
 "녹화를 분리하지 못했습니다.": "Couldn't split the recording.",
 "분리할 줄을 찾을 수 없습니다.": "Couldn't find the row to split.",
 "화면 녹화 액션만 분리할 수 있습니다.": "Only screen recording actions can be split.",
 "녹화의 처음이나 끝에서는 분리할 수 없습니다.": "You can't split at the very start or end of a recording.",
 "반복하도록 설정한 녹화는 분리할 수 없습니다. 해당 액션의 반복을 1번으로 변경한 뒤 다시 시도하세요.": "A recording set to repeat can't be split. Set its row to run once and try again.",
 "드래그의 시작과 끝 사이에서는 분리할 수 없습니다.": "You can't split between the start and end of a drag.",
 "키를 누른 채인 위치에서는 분리할 수 없습니다. 그 키를 뗀 뒤의 위치에서 분리하세요.": "You can't split while a key is held down. Split at a spot after the key is released."
    });
    en.patterns = (en.patterns || []).concat([
 ["^(\\d+)번째 입력의 종류를 알 수 없습니다\\. 클릭·키·스크롤·드래그 중에서 선택해 주세요\\.$", "The type of input $1 is unknown. Choose a click, key, scroll or drag."],
 ["^(\\d+)번째 입력의 좌표는 유한한 숫자 \\[x, y\\] 목록이어야 합니다\\.$", "The position of input $1 must be an [x, y] list of finite numbers."],
 ["^(\\d+)번째 입력의 드래그 경로는 유한한 숫자 \\[x, y\\] 목록이어야 합니다\\.$", "The drag path of input $1 must be [x, y] lists of finite numbers."],
 ["^'(.*?)'의 (\\d+)번째 입력 종류를 알 수 없습니다\\. 사용할 수 있는 종류: (.*?)$", "Input $2 of '$!1' has an unknown type. Available types: $3"],
 ["^녹화를 분리함: '(.*?)' \\/ '(.*?)'$", "Split the recording in two: '$!1' / '$!2'"],
 ["^녹화를 분리함: '(.*?)' \\/ '(.*?)' \\(성공 확인은 뒤 녹화에 남겼습니다\\)$", "Split the recording in two: '$!1' / '$!2' (the success check stays on the second recording)"],
 ["^⌨ Caps Lock을 녹화할 때처럼 켰습니다$", "⌨ Turned Caps Lock on, as it was when recorded"],
 ["^⌨ Caps Lock을 녹화할 때처럼 껐습니다$", "⌨ Turned Caps Lock off, as it was when recorded"]
    ]);
    // 2026-12-27 소요 시간·단추 설명·기능 이름
    Object.assign(en.text, {
        "소요 시간을 기록하지 못했습니다": "Couldn't record the duration",
    });
    // 2026-12-30 화면 글 정리
    Object.assign(en.text, {
        "AI가 RUNNIVE에 접속했지만 RUNNIVE 도구를 사용하지 않고 있습니다. AI 앱에서 RUNNIVE 도구가 보이는지 확인하세요 - 도구가 보이지 않으면 작업이 훨씬 느려집니다.": "The AI has connected to RUNNIVE but isn't using the RUNNIVE tools. Check that the RUNNIVE tools appear in the AI app. Without them, work is much slower.",
        "⌨️ 단축키 감시를 다시 시작하지 못했습니다. F10으로는 계속 정지할 수 있습니다 - F9나 Pause가 작동하지 않으면 RUNNIVE를 다시 시작하세요.": "⌨️ Couldn't restart shortcut monitoring. You can still stop with F10. If F9 or Pause doesn't work, restart RUNNIVE.",
        "디버깅 브라우저(이전 방식) 액션에는 🔐 비밀번호·비밀 입력을 사용하지 않습니다 - 그 포트는 이 PC의 다른 프로그램도 접속할 수 있습니다. 이 액션을 🧭 RUNNIVE가 여는 Edge 창이나 🌐 앱 안 브라우저로 변경해 주세요.": "Debugging browser (older method) actions don't use 🔐 passwords or secret input, because other programs on this PC can also connect to that port. Change this action to 🧭 the Edge window RUNNIVE opens or 🌐 the in-app browser.",
        "🖥 원격·가상 PC 창에 붙여넣습니다. 원격 PC가 클립보드 공유를 차단하면 이전 클립보드 내용이 입력됩니다 - 처음 실행할 때 입력된 텍스트를 확인하세요.": "🖥 Pasting into a remote or virtual PC window. If the remote PC blocks clipboard sharing, its earlier clipboard content is entered. Check the entered text on the first run.",
    });
    // 2026-12-31 대기 시간 초과로 정지·이어서 시작 위치
    Object.assign(en.text, {
        "대기 시간 초과": "Wait timed out",
        "대기 시간 초과로 정지": "Stopped: wait timed out",
        "재시도하지 않음": "Not retried",
        "사이클 설정에서 ‘창 안에서’를 켜세요.": "Turn on ‘in window’ in the cycle settings.",
    });
    en.patterns = [
        ["^⏱ '(.*?)': '(.*?)' 조건을 ([\\d.,]+)초 기다리다 시간이 지나 정지했습니다\\.?$", "⏱ '$!1': stopped because the condition '$!2' wasn't met within $3 s"],
        ["^(⏱ )?'(.*?)' 조건을 ([\\d.,]+)초 기다리다 시간이 지나 정지했습니다(\\.?)$", "$1Stopped because the condition '$!2' wasn't met within $3 s$4"],
        ["^정지한 위치: (.*?)$", "Stopped at: $1"],
        ["^사이클 '(.*?)'의 반복 설정이 잘못되어 건너뜁니다$", "Skipping cycle '$!1' because its repeat settings are invalid"],
        ["^(.*?) · 모두 실행한 뒤$", "$1 · after everything ran"],
        ["^(.*?) · ([\\d.]+(?:/[\\d.]+)?)회부터$", "$1 · from repeat $2"],
        ["^(.*?) · ([\\d.]+(?:/[\\d.]+)?)회 · '(.*?)' 액션까지 완료$", "$1 · repeat $2 · finished up to action '$!3'"],
        ["^(.*?) · ([\\d.]+(?:/[\\d.]+)?)회 · '(.*?)' 액션에서 정지$", "$1 · repeat $2 · stopped at action '$!3'"],
        ["^(.*?) · ([\\d.]+(?:/[\\d.]+)?)회 · (.*?)$", "$1 · repeat $2 · $3"],
        ["^(.*?) · ([\\d.]+(?:/[\\d.]+)?)회$", "$1 · repeat $2"],
        ["^(❌ )?'(.*?)' 확인 실패 — (.*?)$", "$1'$!2' couldn't be confirmed — $3"],
        ["^(⚠️ )?'(.*?)'은 배경 입력 모드인데 현재 '창 안에서' 창이 없습니다\\.$", "$1'$!2' uses background input, but there's no 'in window' window now."],
        ["^(⚠️ )?'(.*?)'은 창 기준\\(상대\\) 좌표인데 현재 '창 안에서' 창이 없습니다\\.$", "$1'$!2' uses window-relative positions, but there's no 'in window' window now."],
        ["^⚠️ (.*?) 사이클 설정에서 ‘창 안에서’를 켜세요\\. 정지합니다\\.$", "⚠️ $1 Turn on ‘in window’ in the cycle settings. Stopping."],
        ["^💳 (.*?) 사용 한도 - (.*?)까지 이 AI를 건너뛰고 다음 순서의 AI나 사용자에게 질문합니다\\.$", "💳 $!1 usage limit: until $2, this AI is skipped and the next AI or you will be asked."],
        ["^최근 ([\\d.,]+)번 모두 같은 답이었습니다\\. 항상 같다면 이 판단 대신 고정값을 입력하는 액션으로 변경하면 AI에게 질문하지 않습니다\\.$", "The last $1 answers were all the same. If it is always the same, replace this decision with an action that enters a fixed value, and the AI won't be asked."],
        ["^(.*?)하면 삭제되는 액션을 사이클 ([\\d.,]+)곳에서 사용하고 있습니다\\((.*?) 추가했습니다\\)\\. 계속하면 사이클에 '실행 안 됨'으로 표시되고 실행할 때 건너뜁니다\\. 왼쪽 '세부 편집'의 사이클 관리 탭에서 해당 액션을 제외하세요\\.$", "$1 would delete an action that is used in $2 places in cycles (added $3). If you continue, it is shown as 'Won't run' in the cycle and skipped. Remove it in the Cycles tab under 'Detailed editing' on the left."],
        ["^(.*?)하면 삭제되는 조건을 트리거·성공 확인·감시 ([\\d.,]+)곳에서 사용하고 있습니다\\((.*?) 추가했습니다\\)\\. 먼저 트리거를 제외하거나 다른 조건으로 변경하세요\\.$", "$1 would delete a condition used in $2 triggers, success checks or watches (added $3). Remove those triggers or change them to another condition first."],
        ["^(.*?)하면 삭제되는 사이클을 전체 실행 순서의 ([\\d.,]+)곳에서 사용하고 있습니다\\((.*?) 추가했습니다\\)\\. 먼저 왼쪽 '세부 편집'의 전체 실행 관리 탭에서 사이클을 제외하세요\\.$", "$1 would delete a cycle used in $2 places in the full run order (added $3). First remove the cycle in the Full run tab under 'Detailed editing' on the left."],
        ["^목록 변수와 항목 변수가 둘 다 '(.*?)'입니다\\. 실행하는 동안 항목이 목록을 덮어쓰므로, 항목 변수에 다른 이름을 사용하세요\\.$", "The list variable and the item variable are both '$!1'. The item would overwrite the list while running, so use a different name for the item variable."],
        ["^(⏸ )?🧮 RUNNIVE에서 정한 AI 질문 상한에 도달했습니다 — (.*?) 확인했습니다\\. Claude·Codex의 사용 한도와는 별개로 RUNNIVE에서 설정한 제한입니다\\(⚙️ 설정 → AI 연결에서 변경합니다\\)\\. 계속 확인할까요, 정지할까요\\? 매크로가 같은 질문을 계속 반복하면 정지하고 수정하세요\\.$", "$1🧮 Reached the AI question limit set in RUNNIVE ($2). This limit is separate from the Claude or Codex usage limit (change it in ⚙️ Settings → AI connection). Keep asking or stop? If the macro keeps repeating the same question, stop and fix it."],
        ["^([\\s\\S]*?) ?로그인 화면으로 보입니다\\((.*?)\\) - 로그아웃됐을 수 있습니다\\. 해당 브라우저에서 로그인하면 다음 실행부터 유지됩니다\\.$", "$1 This looks like a sign-in page ($!2). You may have been signed out. Sign in once in that browser and it stays signed in from the next run."],
    ].concat(en.patterns || []);
    // 2026-12-31 입력란 안내
    Object.assign(en.text, {
        "액션의 종류는 변경할 수 없습니다. 새 액션을 만드세요.": "You can't change the action type. Create a new action.",
        "변수 정체 감시를 사용하려면 감시할 변수 이름을 입력하세요.": "To use the stalled variable watch, enter the name of the variable to watch.",
        "변수 정체 감시의 시간은 0보다 큰 숫자(분)로 입력하세요.": "For the stalled variable watch, enter a time in minutes greater than 0.",
    });
    en.patterns = [
        ["^변수 '(.*?)'을\\(를\\) 만들지 않고 계산합니다\\. 처음 실행하면 0에서 시작합니다 — 이름을 잘못 입력했으면 변수 조작에서 수정하고, 아니면 조건 관리의 변수 목록에 추가하세요$", "The macro calculates with variable '$!1', but you never created it. The first run starts at 0. If the name is a typo, fix it in Change variable. If not, add it to the variable list under Conditions."],
    ].concat(en.patterns || []);
})();
