# Ornel을 AI 에이전트의 실행 도구로 연결하기

Ornel은 판단이 필요 없는 반복 동작과 이미지·OCR·변수·시간으로 해결되는 단순 판단을 로컬에서
실행합니다. AI 에이전트는 처음 한 번 워크플로를 구축하고, 이후에는 명시적인 AI 체크포인트에서만
판단합니다. 매크로 안의 클릭마다 모델을 호출하지 않습니다.

## 준비

1. Ornel의 `설정 → AI 연결`을 엽니다.
2. Codex, Claude Desktop, 기타 MCP 에이전트 중 사용할 앱의 `연결`을 누릅니다.
3. AI 앱을 다시 시작하고 Ornel에서 `연결 확인`을 누릅니다. 실제 MCP heartbeat가 도착하면
   상태가 `연결됨`으로 바뀝니다.

자동 설정을 지원하지 않는 앱은 `연결 정보 복사`를 사용합니다. 명령줄에서 직접 설정을
확인해야 할 때만 다음 명령을 사용합니다.

```powershell
Ornel.exe --agent config
```

마이크로소프트 스토어로 설치했다면 `Ornel.exe`는 **어느 폴더에서나** 실행됩니다(실행 별칭,
`%LOCALAPPDATA%\Microsoft\WindowsApps\Ornel.exe`). 연결 설정에도 버전과 무관한 이 경로가 적혀서,
업데이트해도 연결이 유지됩니다. 압축본은 실행 중인 exe 경로가 적히므로 폴더를 옮기면 다시 연결합니다.

소스에서 실행 중이라면 다음 명령을 사용합니다.

```powershell
python main_app.py --agent config
```

MCP 도구가 처음 호출될 때 Ornel이 꺼져 있으면 자동으로 실행합니다. 그때 창은 뜨지 않고
백그라운드로만 켜집니다(`ORNEL_LAUNCHED_BY_AGENT`). 사용자가 승인 알림의 **[검토]**를
눌러 창을 한 번 열기 전까지는, 매크로가 끝나거나 녹화·화면 캡처가 끝나도 창이 나타나지
않습니다 — 그 "창 복원" 경로들은 전부 `backend/server.py`의 `_restore_user_window()`
하나를 지나고, 백그라운드 상태에서는 아무 일도 하지 않습니다.

**AI가 Ornel을 아예 켜지 못하게 하려면** MCP 환경변수에 `ORNEL_AUTO_START=0`을
지정합니다. 그 뒤로는 Ornel이 이미 켜져 있을 때만 도구가 동작하고, 꺼져 있으면
"Ornel을 직접 실행한 뒤 다시 시도하세요"라는 오류가 갑니다.

`ORNEL_MCP_PROFILE`은 `execute`, `author`, `full` 중 하나로 실행 전용과 제작 전용 도구
표면을 분리합니다.

### 언제 부르는가

상시 지시문(`AGENT_INSTRUCTIONS`)은 **사용자가 화면·프로그램 자동화를 요청했을 때만**
Ornel을 쓰라고 못 박습니다. 일이 반복적이라는 것만으로는 이유가 되지 않습니다 — 파일
정리나 코드 수정처럼 에이전트가 직접 할 수 있는 일에 Ornel을 부르면, 사용자는 자기가
열지 않은 프로그램이 켜지는 것을 보게 됩니다. `health_check`를 포함해 **어떤 도구든
부르면 앱이 실행된다**는 사실도 지시문과 도구 설명 양쪽에 적혀 있습니다.

## 제공 도구

- `health_check`: **사용자 PC에서 Ornel 앱을 실행시킵니다.** 확인용으로 가볍게 부르면 안 됩니다.
  엔진·화면 세션 준비 상태를 확인합니다.
- `get_ornel_capabilities` / `get_authoring_guide`: Ornel과 AI의 판단 경계 및 `.ams` 문법을 봅니다.
- `validate_workflow` / `create_workflow` / `get_workflow_source` / `patch_workflow`: 편집 중인 작업을
  건드리지 않고 워크플로를 검사·저장·수정합니다.
  기존 파일의 부분 패치와 `overwrite=true` 전체 교체는 모두 `get_workflow_source`가 반환한 최신
  fingerprint를 요구하며, 같은 지문을 쓴 동시 저장은 하나만 성공합니다.
- `find_workflows`: 이름·설명·호출 예문으로 이전에 만든 작업을 찾습니다.
- `set_workflow_metadata`: 타입 입력·출력, 별칭, 전제조건, AI 구간, 성공 조건을 저장합니다.
- `test_workflow`: 실제 입력 없이 리허설합니다.
- `run_workflow`: 자연어 이름이나 별칭으로 워크플로를 찾아 타입 입력을 검증한 뒤 실행합니다.
- `list_macros` / `run_macro`: 카탈로그가 없는 기존 매크로를 직접 조회·실행합니다.
- `get_run`: 실행 상태, 현재 사이클/액션, 최근 로그, 완료 뒤의 변수 값을 조회합니다.
- `start_action_recording` / `stop_action_recording` / `commit_action_recording`: 사용자가 Ornel
  화면에서 허용한 마우스·키보드 녹화를 격리된 워크플로 사본에 추가합니다.
- `observe_screen` / `capture_trigger_asset` / `create_visual_condition` / `test_local_condition`:
  제작 중 화면을 한 번 캡처하고 이미지 자산이나 OCR 조건으로 저장·시험합니다. perceptual hash가
  같은 화면은 이미지 본문을 다시 반환하지 않습니다.
- `observe_checkpoint`: `attention_required`에서 조건에 지정된 화면 영역을 한 번만 반환합니다.
- `get_active_run`: 지금 에이전트가 실행 중인 매크로를 조회합니다.
- `stop_run`: 실행 중인 매크로를 정지합니다.
- `send_signal`: 매크로의 `프로그램 신호` 조건에 `ok` 또는 `error` 신호를 보냅니다.
- `submit_decision`: `attention_required` 상태의 AI 판단 또는 리허설 질문에 답하고 재개합니다.
- `report_ai_usage` / `get_token_metrics`: 생성·재실행·직접 수행·복구 토큰과 이미지·turn 수를
  workflow fingerprint에 연결하고 절감률과 손익분기 실행 횟수를 계산합니다.
- `find_recovery_recipes` / `save_recovery_recipe` / `apply_recovery_recipe`: 반복 실패 서명에
  검증된 부분 패치를 연결해 다음 실행에서 AI 재추론 없이 재사용합니다.

## 제공 프롬프트

- `build_recurring_workflow`: 반복 업무 설명(`task`)을 받아 **구축 절차 전체를 지시문으로 펼칩니다.**
  도구가 아니라 MCP 프롬프트이므로 클라이언트의 프롬프트 목록에서 고릅니다.

이것이 사실상의 시작점입니다. "앞으로 여러 번 할 작업인데 판단이 필요한 부분과 아닌 부분이
섞여 있다"는 요청을 받았을 때, 에이전트가 판단 경계를 나누고 → 구축하고 → 검증하고 →
저장하고 → 다음부터는 재사용하는 순서를 이 프롬프트가 한 번에 지시합니다. 사용하지 않아도
같은 일을 할 수 있지만, 매번 절차를 설명해야 합니다.

`run_macro`의 `macro` 값에는 `list_macros`가 반환한 `id`를 그대로 사용합니다. `current`는
현재 편집 중인 내용의 스냅샷이며, 저장 파일을 실행해도 편집 화면의 작업은 바뀌지 않습니다.

## CLI로 확인하기

MCP 연결 전 다음 명령으로 같은 기능을 직접 확인할 수 있습니다.

```powershell
Ornel.exe --agent list
Ornel.exe --agent health
Ornel.exe --agent run "보고서 다운로드.json" --wait
Ornel.exe --agent run current --var 거래처번호=42 --wait
Ornel.exe --agent workflow-run "거래처 월간 보고서" --inputs '{"거래처":"오픈AI"}'
Ornel.exe --agent active
Ornel.exe --agent status RUN_ID
Ornel.exe --agent stop RUN_ID
Ornel.exe --agent signal 작업완료 --status ok --message "파일 저장 완료"
```

## 실행 규칙과 안전

- 앱에서 시작한 매크로와 에이전트 매크로는 동시에 실행되지 않습니다.
- 에이전트 실행은 화면을 실제로 조작합니다. Windows 세션이 잠겨 있거나 대상 창이 닫혀
  있으면 정상 동작하지 않을 수 있습니다.
- 메인 창의 `■ 정지` 또는 전역 단축키 `F10`으로 에이전트 실행도 즉시 정지할 수 있습니다.
- 에이전트 API는 연결별 비밀 키와 권한으로 인증됩니다. `설정 → AI 연결`에서 읽기·제작·실행·
  화면·녹화·사용량·복구 권한을 따로 관리하고, 연결 키를 재발급해 즉시 폐기할 수 있습니다.
- AI가 입력 녹화를 요청해도 사용자가 Ornel 승인 창에서 허용하기 전에는 전역 입력 훅을 열지 않습니다.
- 매크로 저장·덮어쓰기·고치기·복구 적용·브라우저 기록 저장은 기본(`설정 → AI 연결`의 **직접 승인**)이면 바로 쓰지 않고
  `202 approval_required`(`write_request_id`)를 돌려줍니다. 사용자가 Ornel 창에서 바뀔 내용을 보고 허락하면 **그 요청 그대로**
  저장되므로 같은 요청을 다시 보내지 말고 `get_workflow_write`(`GET /api/agent/workflow-writes/{id}`)로 결과를 확인하세요
  (pending / applied / denied / failed / expired). **오토**를 고르면 예전처럼 바로 저장됩니다. 이 선택은 앱 창에서만 바꿀 수 있습니다.
- 한 번에 하나의 에이전트 매크로만 실행합니다. 실행 중인 매크로는 시작 시점의 스냅샷이라,
  편집 화면에서 나중에 바꾼 내용은 다음 실행부터 적용됩니다.

## 반복 업무를 처음 구축할 때

1. `get_ornel_capabilities`로 판단 없는 구간과 로컬 조건으로 해결할 구간을 분리합니다.
2. 의미 판단만 `condition "이름" agent "질문" choices ["예" "아니오"] regions [(x1,y1,x2,y2)]`로
   남기고, AI가 볼 화면을 필요한 영역으로 좁힙니다.
3. 사용자가 직접 보여줘야 정확한 동작은 승인형 액션 녹화로 만들고, 화면 상태는 한 번 관찰한 뒤
   이미지 자산 또는 OCR 조건으로 저장합니다.
4. 바뀌는 문자열·날짜·경로는 `.ams`의 따옴표 문자열 안에 `${입력명}`으로 적고,
   `input_schema` 메타데이터에 타입과 필수 여부를 등록합니다.
5. `validate_workflow`와 `test_workflow`를 통과한 뒤 `create_workflow`로 스크립트와 메타데이터를
   한 번에 저장합니다.
6. 실전 종료 뒤 확인할 이미지·텍스트·변수·시간 조건 이름을 `success_conditions`에 넣고,
   반환할 변수는 `output_schema`에 출력 이름과 `source: "variable"`, `variable: "변수명"`을 적습니다.

실행은 `completed`와 업무 성공을 구분합니다. 성공 조건을 모두 통과하면 `succeeded`, 실행은
끝났지만 조건이 거짓이면 `verification_failed`, 검사를 수행할 수 없으면
`completed_unverified`입니다.

## 권장 에이전트 지시문

```text
반복 업무 요청이면 health_check 후 find_workflows로 기존 작업을 찾는다. 없으면 Ornel이 처리할
구간과 AI가 판단할 구간을 나누고 .ams 워크플로를 구축한다. validate_workflow와 test_workflow를
거쳐 설명·별칭·타입 입력·성공 조건과 함께 저장한다. 이후에는 run_workflow를 사용하고
attention_required에서만 추론해 submit_decision으로 재개한다. succeeded 여부와 verification을
확인한다. 체크포인트는 observe_checkpoint로 지정 영역을 한 번만 보고, 실패는 recoverable=true이며
저장된 recovery recipe가 없을 때만 새로 추론한다. 모든 패치는 최신 fingerprint로 미리 검증한다.
되돌리기 어려운 첫 실전 실행은 사용자 승인을 받는다.
```
