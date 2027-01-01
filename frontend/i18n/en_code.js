// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 영어 화면 - 화면 코드(main.js 등)가 그때그때 만드는 글(2026-12-07, 출시_전_할일 §1-1).
// scratchpad의 jslits.py·todo2.js로 frontend/*.js의 한국어 문자열을 뽑아 옮긴 것. 손으로 고쳐도 된다.
// text: 통째 글 / patterns: 이름·숫자가 끼는 글($1… 자리의 한국어도 사전에 있으면 옮겨진다) /
// parts: + 로 이어 붙이는 조각 / blocks·blockPatterns: 굵은 글씨·아이콘이 섞인 칸 통째(키는 글자만).
(function () {
    const en = window.ORNEL_I18N.en;
    Object.assign(en.text, {
        "취소와 저장은 맨 위 오른쪽에 있습니다. 최소화하면 맨 위 막대에 ‘녹화 편집 중’과 매크로 이름이 표시됩니다. 다시 열기를 누르면 계속 편집할 수 있습니다. 그동안 다른 사이클을 보거나 다른 액션·설정을 변경해도 됩니다. 이 녹화나 조건이 변경됐거나 다른 매크로를 열었으면 다시 열 수 없습니다. 저장하지 않은 편집이 있으면 다른 매크로를 열기 전에 먼저 확인합니다. 매크로 실행이나 녹화 시작 전에는 편집을 저장하거나 닫으세요. 최소화한 상태에서는 실행할 수 없습니다.": "Cancel and Save are at the top right. When you minimize, ‘Editing recording’ and the macro name stay in the top bar; choose Reopen to resume editing. Meanwhile you can view other cycles or change other actions and settings. You can't resume if this recording or a condition changed, or if you opened another macro. With unsaved edits, you are asked before another macro opens. Save or close the editor before running a macro or recording. If you try to run while it is minimized, that bar blinks and tells you why.",
        "시간 옆 »로 줄 이름을 펼치고 «로 접습니다. 줄 아이콘과 속성 아래 리허설 버튼에 마우스를 올리면 이름이 표시됩니다.": "Use » next to the clock to show track names and « to hide them. Hover over a track icon or a rehearsal button under Properties for its name.",
        "저장하지 않은 녹화 편집은 사라집니다. 다른 매크로를 열까요?": "Unsaved recording edits will be lost. Open another macro?",
        "이동한 위치를 어디에 적용할지 먼저 선택하세요.": "First choose where to apply the moved position.",
        "그때 앞에 있던 창 안에서 그리세요.": "Draw inside the window that was in front at that time.",
        "뒤에 입력이 없어 여기서는 분리할 수 없습니다.": "There is no input after this point, so it can't be split here.",
        "위치를 변경해 확인하지 않음": "Moved, not checked",
        "녹화 편집 중": "Editing recording",
        "다시 열기": "Reopen",
        "버리고 열기": "Discard and open",
        "녹화를 확인할 수 없습니다. 잠시 후 다시 열어 주세요.": "Could not verify this recording. Try reopening it in a moment.",
        "매크로가 변경돼 편집을 이어갈 수 없습니다. 막대에서 닫고 녹화를 다시 열어 주세요.": "The macro changed. Close the draft from the bar and reopen the recording.",
        "녹화 편집을 버리고 다른 액션을 열까요?": "Discard your recording edits and open the other action?",
        "줄 이름 접기": "Hide track names",
        "줄 이름 펼치기": "Show track names",
        "녹화 편집을 먼저 저장하거나 닫아 주세요.": "Save or close the recording editor first.",
        "저장하지 않은 녹화 편집은 사라집니다. 종료를 계속할까요?": "Unsaved recording edits will be lost. Continue closing?",
        "종료 계속": "Continue closing",
        "저장하지 않은 녹화 편집은 사라집니다.": "Unsaved recording edits will be lost.",
        "저장하지 않은 변경이 있으면 창 위에 표시가 나타나고, 닫을 때 버릴지 확인합니다.": "Unsaved edits are marked at the top. Closing prompts you to discard them.",
        "— 창 위에서 목록 편집으로 전환합니다. 처음에는 목록 편집이 열리고, 다음부터는 마지막에 사용한 편집 방식이 열립니다. 입력이나 파란 선을 드래그하세요. Space는 실제 입력 없는 재생과 정지, ←·→는 이전·다음 입력입니다. 재생 옆 배속은 이 미리보기에만 적용됩니다. Ctrl로 여러 개를 선택하고 Delete로 삭제합니다. 빈 구간 유지는 뒤 입력의 시간을 유지하고 빈 구간 제거는 앞당깁니다. 노란 위치를 확인하세요. Ctrl+Z와 Ctrl+Y는 편집 중인 녹화에만 적용됩니다. 자르기는 누른 곳 바로 뒤의 입력 앞에서 녹화를 분리합니다. 먼저 저장하며, 실행 순서에서 사용할 위치가 정해진 녹화만 분리할 수 있습니다. 왼쪽 목록의 줄을 눌러도 그 입력 앞에서 분리됩니다. 드래그와 키 누름·뗌은 한 줄로 묶입니다. 위치와 시간은 오른쪽에서 수정하며 시간은 초 단위입니다. 키 누름 시간을 뒤 대기보다 길게 입력하면 뒤 입력이 그만큼 밀립니다. 휠로 좌우 이동하고 Ctrl+휠로 포인터 위치를 확대·축소합니다. 전체 보기로 원래 크기를 표시하거나, 경계선을 드래그해 높이를 변경할 수 있습니다. 왼쪽 목록은 도구 막대에서 접고, 단축키는 ?로 확인하세요.": "— Switch between the list and timeline at the top. The list opens first and your last choice is remembered. Drag inputs or the blue line. Space previews or pauses without sending input. The speed next to Play affects only this preview. Use the arrows to step, Ctrl to select multiple inputs and Delete to remove them. Leave a gap preserves timing and Close gap shifts later inputs earlier. Check yellow gaps. Ctrl+Z and Ctrl+Y apply only to this recording. Cut splits the recording just before the next input after the point you click. It saves first and needs a recording with a known step. You can also click a row in the list to cut before that input. Drags and key pairs share one row. Edit positions and times in seconds on the right. If a key hold is longer than the wait after it, later inputs move back. Scroll sideways with the wheel or zoom with Ctrl+wheel. Fit the full recording or drag the divider to resize. Collapse the list from the toolbar and check shortcuts with ?.",
        "원본 필요": "Requires original",
        "수동 장면": "Manual scene",
        "합성 장면": "Synthetic scene",
        "실행 결과": "Run result",
        "통과": "Passed",
        "실패": "Failed",
        "예상 정지 확인": "Expected stop confirmed",
        "확인하지 못함": "Unverified",
        "한도 도달": "Limit reached",
        "취소됨": "Cancelled",
        "예시 값": "Example value",
        "응답 빠름": "Fast response",
        "응답 늦음": "Slow response",
        "응답 없음": "No response",
        "원본 또는 상황 없음": "Original or scenario missing",
        "자료를 열 수 없습니다. 실행이 끝난 뒤 다시 열어 주세요.": "Data unavailable. Reopen after the run ends.",
        "이 자료를 삭제할까요? 연결된 모든 저장본에 적용됩니다.": "Delete this item from all linked saves?",
        "보기": "View",
        "고정 대기": "Fixed wait",
        "조건 대기 한도": "Condition wait limit",
        "조회 전": "Before query",
        "응답 대기 중": "Waiting for response",
        "목록 준비됨": "List ready",
        "매크로 실행 중에는 열 수 없습니다.": "Unavailable while a macro is running.",
        "용량 부족으로 저장하지 못했습니다.": "Insufficient space to save.",
        "저장된 시작 상태가 필요합니다. 같은 편집본과 상황으로 처음부터 시험하세요.": "A saved starting state is required. Test the same draft and scenario from the beginning.",
        "좌표와 대기를 확인하세요. 누름과 뗌이 묶인 입력은 이동할 수 없습니다.": "Check the coordinates and delay. Paired presses and releases cannot be moved.",
        "먼저 원본을 열고 스크린샷을 선택하거나 영상을 정지하세요.": "Open the original and select a photo or pause the video first.",
        "문서나 자료가 변경됐습니다. 창을 다시 열어 주세요.": "The document or data changed. Reopen the window.",
        "시험 범위": "Test scope",
        "모의": "Simulation",
        "원본과 비교": "Compare with original",
        "저장된 상황": "Saved scenario",
        "승인한 장면": "Approved scene",
        "리허설": "Rehearse",
        "녹화와 다른 곳을 누름": "Position differs from recording",
        "화면이 준비되기 전에 누름": "Input before screen was ready",
        "입력 순서가 다름": "Different input order",
        "키가 다름": "Different key",
        "대기가 짧음": "Short wait",
        "새 입력 · 계속": "New input \u00b7 continuing",
        "삭제한 입력 확인 못 함 · 계속": "Removed input not verified \u00b7 continuing",
        "근거 부족 · 계속": "Insufficient evidence \u00b7 continuing",
        "실행 제외": "Omitted",
        "검사 중단": "Stopped",
        "모의 확인됨": "Simulated pass",
        "모의 실패": "Simulated failure",
        "미검사": "Unchecked",
        "처음부터": "Restart",
        "이 구간 다시": "Retry section",
        "실행 제외": "Omit",
        "첫 차이": "First difference",
        "전후 비교": "Compare",
        "다시 추가": "Restore",
        "편집": "Edit",
        "타임라인": "Timeline",
        "장면을 다시 확인하세요.": "Check the scene again.",
        "대기 영역": "Wait area",
        "기다릴 부분을 드래그하세요.": "Drag over the area to wait for.",
        "장면에서 기다릴 영역 선택": "Select a wait area in the scene",
        "클릭 점을 드래그하세요.": "Drag the click marker.",
        "사이클": "Cycle",
        "먼저 저장하고 다시 여세요.": "Save and reopen first.",
        "사본을 만들어 이 위치를 적용할까요?": "Create a copy and apply this position?",
        "영역을 다시 선택하세요.": "Select the area again.",
        "선택한 부분을 앞선 이미지와 비교합니다. 최대 60장입니다.": "Compare this area with earlier frames, up to 60 frames.",
        "이미지 검사": "Check frames",
        "모두 적용": "Apply to all",
        "이 사용처에만": "This use only",
        "가린 영역은 사용할 수 없습니다.": "Masked areas cannot be used.",
        "찾지 못함": "No match",
        "이미지 검사가 끝나지 않았습니다.": "Frame check incomplete.",
        "검사 중 첫 일치": "First match in scan",
        "일부 구간만 검사했습니다.": "Only part of the recording was checked.",
        "사이클에 추가한 뒤 다시 여세요.": "Add to a cycle and reopen.",
        "대기 초안": "Draft wait",
        "짝 사이에는 추가할 수 없습니다.": "Cannot insert within a pair.",
        "편집을 저장하고 필요하면 녹화를 분리합니다. 조건 이미지는 현재 화면에서 다시 지정하세요.": "Save edits and split the recording if needed. Capture a fresh condition image from the live screen.",
        "클릭 점을 드래그하면 속성에 변경 전후 위치가 표시됩니다. 여러 사이클에서 사용하는 액션이면 모두 적용할지, 복사본을 만들어 현재 위치에만 적용할지 선택하세요. 장면에서 대기 영역을 누르고 확인할 영역을 드래그한 뒤 이미지 검사를 누르세요. 영역이 창 밖까지 지정되면 창 안쪽만 사용합니다. 처음부터 표시된 영역 대신 입력 직전에 나타나는 영역을 선택하세요. 추가할 곳을 선택하고 대기 초안을 열어 현재 화면에서 이미지를 다시 지정하세요. 취소하면 녹화는 그대로입니다. 저장하면 필요할 때 녹화를 분리하고 선택한 입력 앞에 대기 줄을 추가합니다. 반복하는 줄이면 반복을 1번으로 변경한 뒤 추가하세요. 리허설에서는 여기까지로 정지하고 한 단계 더로 다음 입력을 확인합니다.": "Drag the click marker to compare positions in Properties. Apply to all uses or link a copy to just one. With verified window and scale, choose Wait area, draw a rectangle and check frames. Anything drawn outside that window is trimmed. If you were viewing another moment, it returns to the selected input's photo. In Properties, select a possible false positive to see the earlier frame. Choose something that appears just before the input and was absent at the start. Select a destination, open Draft wait and capture a fresh image. Cancel leaves the recording unchanged. Save splits it if needed and inserts a wait before the selected input. If the step repeats, set it to repeat once first. Use Through here and One more step in rehearsal.",
        "클릭 위치": "Click position",
        "이미 보이던 화면입니다. 입력 직전에 나타나는 부분을 선택하세요.": "Already visible. Select something that appears just before the input.",
        "추가할 곳": "Insert at",
        "외 {count}개": "{count} more",
        "현재 화면에서 이미지를 다시 지정하세요. 조건을 저장할 때만 녹화를 분리하고 대기를 추가합니다.": "Capture a fresh image. The recording will be split if needed and the wait inserted only when you save the condition.",
        "녹화가 변경됐습니다. 편집 창을 다시 열어 주세요.": "Recording changed. Reopen the editor.",
        "— 타임라인 편집에서 저장 전 입력을 창을 열 때와 비교합니다. 실제 입력 없이 검사하고 처음 실패한 위치에서 정지합니다. 결과를 눌러 속성을 수정하고 속성 아래 리허설에서 이 구간 다시 또는 처음부터를 누르세요. 실행 제외는 선택한 입력을 이번 검사에서만 제외하며, 다시 누르면 추가합니다. 마우스 이동·스크롤을 삭제하면 넘어가고, 클릭이나 키를 삭제하면 그 다음 입력에 ‘삭제한 입력 확인 못 함’이 붙고 검사는 계속됩니다. 첫 차이와 전후 비교로 변경된 결과를 확인하세요. 장면 시각으로 준비 시간을 추정합니다. 장면이 없으면 순서·시간·위치 차이만 검사하고 확인하지 못한 입력은 건너뜁니다. 실제 앱의 반응은 확인할 수 없습니다.": "— Compare unsaved inputs with the recording as opened. No real input is sent. At the first failure, select a result and edit its properties. Under Rehearsal at the bottom of Properties, retry the section or restart. Omit leaves the selected inputs out of this rehearsal only; press it again to put them back. Deleted moves and scrolls are skipped. Deleted clicks and keys flag the next input as unverified. Review the first difference or compare results. Scene times estimate readiness. Without scenes only order, timing and position are checked. Unverified inputs do not stop playback. Actual app responses cannot be verified.",
        "다음까지 대기 (ms)": "Delay to next input (ms)",
        "액션 안 순서": "Position in action",
        "편집본에 적용": "Apply to draft",
        "같은 액션을 사용하는 모든 위치가 함께 변경됩니다.": "Every use of this action will change.",
        "응답": "Response",
        "준비 조건 번호": "Ready condition number",
        "예시 주문번호": "Sample order number",
        "B4에 한 번 입력": "Enter once in B4",
        "B5 보호": "Protect B5",
        "시작 클립보드 예시": "Sample initial clipboard",
        "시간 초과로 정지 예상": "Expect a stop on timeout",
        "클릭 영역 · 왼쪽, 위, 오른쪽, 아래": "Click areas · left, top, right, bottom",
        "합성 장면 승인": "Approve synthetic scene",
        "이 장면 이미지 승인": "Approve this frame",
        "예시 값만 입력하세요. 상황과 결과는 매크로를 JSON으로 저장할 때 이 PC에 저장됩니다.": "Use sample values only. Scenarios and results stay on this PC when you save the macro as JSON.",
        "첫 실패에서 정지": "Stop at first failure",
        "처음부터 시험": "Test from start",
        "모의 실행 시각": "Simulated time",
        "결과 다시 보기": "Replay results",
        "시작 번호": "Start number",
        "끝 번호": "End number",
        "이 구간 다시 시험": "Retest range",
        "아직 시험하지 않았습니다.": "No test yet.",
        "새 상황": "New scenario",
        "결과 선택": "Select result",
        "연결된 원본이 없습니다.": "No linked original.",
        "이 단계는 기존 편집기에서 수정하세요.": "Edit this step in the standard editor.",
        "편집 후": "After edits",
        "녹화 액션이나 사이클이 필요합니다.": "A recorded action or cycle is required.",
        "위치만 확인": "Position only",
        "새 상황을 승인했습니다.": "New scenario approved.",
        "편집본이 변경됐습니다. 다시 시험하세요.": "Draft changed. Test again.",
        "브라우저": "Browser",
        "주문 선택됨": "Order selected",
        "이미지는 검사하지 않고 위치만 확인": "Only positions checked, pictures unverified",
        "주문 조회": "Query orders",
        "주문 목록 준비": "Order list ready",
        "예시 주문 선택": "Sample order selected",
        "마우스 버튼 누름": "Mouse button held",
        "예시 주문번호 복사": "Sample order number copied",
        "모의 창 전환": "Simulated window switched",
        "셀 선택": "Cell selected",
        "셀에 붙여넣기": "Pasted into cell",
        "목록을 기다리는 중": "Waiting for list",
        "목록 대기 완료": "List wait complete",
        "대기 한도에 도달": "Wait timed out",
        "모의 환경에서 확인하지 못한 동작": "Unverified in simulation",
        "실패한 동작": "Failed action",
        "예시 클립보드 값 제공": "Sample clipboard provided",
        "이미지 확인은 실제 화면에서만 · 모의로는 위치만 확인": "Image matching requires the live screen. Simulation checks position only.",
        "목록이 준비되기 전에 클릭했습니다.": "Clicked before the list was ready.",
        "클릭 영역이 없거나 겹칩니다.": "Missing or overlapping click areas.",
        "먼저 조회를 눌러야 합니다.": "Query the list first.",
        "지원하지 않는 키 입력입니다.": "Unsupported key input.",
        "준비 조건과 제한 시간을 확인하세요.": "Check the ready condition and time limit.",
        "절대 좌표를 확인하세요.": "Check absolute coordinates.",
        "이 입력은 모의로 확인할 수 없습니다.": "This input cannot be simulated.",
        "복사와 셀 선택을 확인하세요.": "Check the copy and selected cell.",
        "사이클 반복은 확인할 수 없습니다.": "Cycle repeats cannot be verified.",
        "반복이나 가변 대기는 확인할 수 없습니다.": "Repeats and variable waits cannot be verified.",
        "이 단계까지 실행하지 않았습니다.": "This step was not reached.",
        "사이클에서 이 위치만 수정": "Edit this use in the cycle",
        "사이클 안 순서": "Position in cycle",
        "액션 뒤 대기 (ms)": "Delay after action (ms)",
        "이 위치에 적용": "Apply to this use",
        "사이클과 동작 순서": "Cycles and step order",
        "에서 상황과 결과의 용량을 보고 따로 삭제할 수 있습니다. 원본을 삭제하면 원본에서 만든 이미지도 사라집니다.": "shows storage use for scenarios and results and lets you delete them individually. Deleting the original also removes photos made from it.",
        "원본 검사와 편집 초안": "Original checks and draft edits",
        "첫 프레임": "First frame",
        "끝 프레임": "Last frame",
        "기존 영역": "Original area",
        "새 영역": "New area",
        "일치 기준": "Match threshold",
        "보임 검사": "Visibility check",
        "보임": "Visible",
        "안 보임": "Absent",
        "재등장": "Reappears",
        "유지 (ms)": "Hold (ms)",
        "최대 대기 (ms)": "Maximum wait (ms)",
        "실패 시": "On failure",
        "현재 이미지를 기준으로 원본 픽셀 영역을 입력하세요. 최대 60장까지 검사합니다. 보였다는 사실만 확인합니다.": "Enter pixel regions on this reference picture. Check up to 60 frames for visibility only.",
        "현재 프레임부터": "Start at this frame",
        "이 범위만 승인하고 검사": "Approve and check only this range",
        "검사한 프레임": "Frames checked",
        "공백 (ms)": "Gaps (ms)",
        "이 화면이 보이면 다음 · 초안": "Continue when visible · Draft",
        "첫 차이 보기": "First difference",
        "오판 후보": "Possible false positive",
        "클릭 위치와 사용처": "Click position and uses",
        "새 X": "New X",
        "새 Y": "New Y",
        "이번 사용처에만 사본 연결": "Link a copy only here",
        "기존 대상과 새 대상이 같은 버튼임을 확인": "I confirm both targets are the same button",
        "키와 드래그 짝 유지": "Key and drag pairs preserved",
        "사용처와 전후 비교": "Compare uses and changes",
        "확인한 위치 적용": "Apply confirmed position",
        "표시된 창과 배율을 확인하고 원본에서 선택": "Verify window and scale and pick on the original",
        "이 장면에서는 앞에 있던 창을 확인할 수 없어 영역을 선택할 수 없습니다. 다른 입력의 장면을 선택하거나 다시 녹화하세요.": "The window in front could not be confirmed in this scene, so an area cannot be selected. Pick another input's scene or record again.",
        "창 기준 좌표로 변경한 녹화라 스크린샷에서 위치를 선택할 수 없습니다. 클릭 위치는 X·Y 입력란에서, 기다릴 이미지는 조건 만들기에서 선택하세요.": "This recording uses window-relative coordinates, so a spot cannot be picked on the photo. Set the click position in the X and Y fields, and pick the image to wait for when creating a condition.",
        "창과 배율을 확인할 수 없어 좌표를 직접 입력해야 합니다.": "Window or scale unavailable. Enter coordinates manually.",
        "같은 시작 상태에서 비교": "Compare from the same start",
        "선택 뒤 가상 대기 (ms)": "Virtual delay after selection (ms)",
        "대신 읽을 예시 값": "Sample value to substitute",
        "검사 초안": "Draft check",
        "목표 토글": "Target toggle",
        "순서 의존성": "Order dependency",
        "시작 준비": "Starting requirements",
        "기대값 또는 먼저 할 번호": "Expected value or predecessor number",
        "같은 시작 상태": "Same starting state",
        "미확인 분기 있음": "Unverified branch",
        "미실행": "Not executed",
        "처음 달라진 동작": "First changed step",
        "좌표 초안 비교": "Compare draft position",
        "이 동작만 실행 제외": "Omit this step once",
        "여기까지": "Through here",
        "한 단계 더": "One more step",
        "예시 값 승인 후 비교": "Approve sample and compare",
        "관리형 Edge에서 요소 선택": "Choose elements from managed Edge",
        "별도 빈 창에서 원하는 탭을 직접 여세요. 보이는 일반 텍스트만 지원합니다. 프레임·캔버스·팝업은 원본 이미지를 사용하세요.": "Open the desired tab yourself in the separate blank window. Only ordinary visible text is supported. Use a recording photo for frames, canvases and pop-ups.",
        "열어 둔 탭 번호": "Open tab number",
        "보이는 영역 (1024 × 700)": "Visible area (1024 × 700)",
        "같은 텍스트 찾기": "Find matching text",
        "전용 창 열기 · 탭 목록 갱신": "Open separate window · Refresh tabs",
        "선택한 탭에서 후보 읽기": "Read candidates from selected tab",
        "텍스트 확인 또는 교체": "Check or replace text",
        "이 텍스트 승인": "Approve this text",
        "승인한 요소로 새 상황 저장": "Save approved elements as a new scenario",
        "전용 창 닫기": "Close separate window",
        "민감하거나 기밀인 작업·정보가 포함된 매크로에는 외부 API 생성을 절대 사용하지 마세요.": "Never use external API generation for macros involving sensitive or confidential tasks or information.",
        "AI 생성 장면 · 가정한 시나리오": "AI-generated scene · Hypothetical scenario",
        "연습 화면 추가 · 예시 이미지 만들기": "Add a practice screen · Generate an example image",
        "저장된 상황을 선택하고 가상의 설명과 값만 직접 입력하세요. 로컬 모델이 없으면 생성되지 않습니다.": "Choose a saved scenario and enter fictional details only. Local generation requires a local model.",
        "생성 방식": "Generation method",
        "로컬 · 외부 API 꺼짐": "Local · External API off",
        "설정의 보안 키 보관함에 RUNNIVE_SCENE_OPENAI 이름으로 키를 저장하세요. 외부 이용 요금이 발생할 수 있습니다.": "Save your key as RUNNIVE_SCENE_OPENAI in Secrets under Settings. The provider may charge for requests.",
        "이 매크로의 작업과 정보": "Tasks and data in this macro",
        "확인 안 됨": "Not reviewed",
        "민감": "Sensitive",
        "기밀": "Confidential",
        "민감하거나 기밀인 내용이 없음을 확인함": "I confirm there are no sensitive or confidential tasks or data",
        "가상 화면 설명": "Fictional screen description",
        "가상 예시 값": "Fictional sample value",
        "이미지 만들기": "Generate image",
        "이미 전송한 요청은 취소할 수 없습니다. 실제 정보가 없는지 본문을 확인하세요.": "A sent request cannot be recalled. Check that the body contains no real data.",
        "이 예시만 한 번 전송": "Send this example once",
        "이미지와 클릭 영역이 맞는지 다시 확인했습니다.": "I checked that the image matches the click areas.",
        "이미지를 새 상황으로 저장": "Save image as a new scenario",
        "생성 취소 · 후보 버리기": "Cancel generation and discard candidate",
        "전송할 본문 확인": "Review request body",
        "처리 중": "Working…",
        "이미지를 만들지 못했습니다. 상황과 문서, 로컬 모델 또는 비밀 키를 확인하세요.": "Could not generate the image. Check the scenario, document, local model or API key.",
        "시작 전": "Before start",
        "장면 창을 닫은 뒤 F9 또는 ▶로 다시 시작하세요.": "Close the scene window, then press F9 or ▶ to start again.",
        "장면 미리보기가 열려 있어 예약 실행을 시작하지 못했습니다. 미리보기를 닫고 다시 시작하세요.": "The scheduled run was blocked by a scene preview. Close the preview and start again.",
        "목록 편집": "List editor",
        "개 선택함": " selected",
        "공통 속성 없음": "No shared properties",
        "높이 조절": "Resize timeline",
        "누름 시간 (초)": "Hold (s)",
        "앞 대기 (초)": "Wait before (s)",
        "Space 재생·정지 / ← → 이전·다음 / Delete 삭제 / Ctrl+Z·Y 되돌리기·다시 실행 / Ctrl+휠 확대·축소": "Space Play/pause · ← → Previous/next · Delete Remove · Ctrl+Z/Y Undo/redo · Ctrl+wheel Zoom",
        "타임라인 편집": "Timeline editor",
        "입력 {count}개": "Inputs: {count}",
        "목록 접기": "Collapse list",
        "목록 펼치기": "Expand list",
        "긴 녹화에서는 색이 진한 구간일수록 입력이 많습니다. 마우스를 올리면 개수가 표시되고, 확대하면 입력을 하나씩 확인할 수 있습니다. 삭제 옆 ▾에서 빈 구간 유지와 빈 구간 제거를 선택합니다.": "Each grouped row has one number. Stronger colors indicate more inputs in long recordings. Hover for counts and zoom in for individual inputs. Use ▾ next to Delete to keep or close gaps.",
        "이전 입력": "Previous input",
        "다음 입력": "Next input",
        "미리보기 배속": "Preview speed",
        "미리보기에서는 실제로 클릭하거나 키를 누르지 않습니다.": "Preview moves the cursor without clicking or pressing keys.",
        "자르기": "Cut",
        "삭제 방식": "Delete mode",
        "빈 구간 유지": "Leave a gap",
        "빈 구간 제거": "Close gap",
        "스냅": "Snap",
        "스크롤·이동": "Scroll & move",
        "분리할 입력을 누르세요.": "Choose the input where the second recording will start.",
        "입력 목록": "Inputs",
        "적용 범위": "Applies to",
        "선택한 입력": "Selected inputs",
        "누름 시간 (ms)": "Hold (ms)",
        "앞 대기 (ms)": "Wait before (ms)",
        "화면 위치 보기": "Position map",
        "저장하지 않은 녹화 편집은 사라집니다. 스크립트를 적용할까요?": "Unsaved recording edits will be lost. Apply the script?",
        "저장하지 않은 녹화 편집은 사라집니다. 복구 방법을 적용할까요?": "Unsaved recording edits will be lost. Apply the recovery?",
        "시간 막대의 노란 위치를 확인하세요. 대신할 이벤트는 ‘목록 편집’의 ⚠ 줄에서 추가하고, 대기·AI 판단을 추가하려면 추가할 위치에서 녹화를 분리하세요. 문제없는 위치라면 그대로 저장하세요.": "Check the yellow spots on the timeline. Add a replacement event from the ⚠ row in List edit, or split the recording there to add a wait or an AI decision. If a spot is fine, save anyway.",
        "버리고 적용": "Discard and apply",
        "전체 실행 트리거": "Full run trigger",
        "추가하면 이 매크로는 간단 모드에서 수정할 수 없게 됩니다.": "Adding one means this macro can no longer be edited in Simple mode.",
        "누른 동안 다른 입력이 있어 그 입력 직전까지만 줄였습니다.": "Another input happens while this key is held, so it was only shortened to that input.",
        "영상 배속": "Video playback speed",
        "일시정지": "Pause",

        "매크로는 저장했지만 장면을 연결하지 못했습니다. 닫기 전에 다시 저장하세요.": "Macro saved, but scenes could not be linked. Save again before closing.",

        "동작만 녹화": "Record actions only",
        "장면 이미지도 저장": "Include snapshots",
        "가볍고 용량이 작습니다.": "Uses fewer resources and less space.",
        "영상도 녹화": "Include video",
        "이 환경에서는 영상을 녹화할 수 없습니다.": "Video recording is unavailable on this PC.",
        "녹화할 화면": "Screen to capture",
        "화면 식별": "Identify screens",
        "이 화면의 알림과 민감한 정보도 저장됩니다. 장면은 이 PC에만 저장합니다. 다른 화면의 동작도 기록됩니다.": "Notifications and sensitive details on this screen will be visible. Scenes stay on this PC. Actions on other screens are recorded too.",
        "로그인 전에는 Pause를 누르고 일시정지 표시를 확인하세요.": "Press Pause and wait for the paused indicator before signing in.",
        "이 화면 녹화": "Record this screen",
        "장면을 저장할 공간이 부족합니다. 저장된 장면을 삭제하거나 동작만 녹화하세요.": "Not enough space for scenes. Delete saved scenes or record actions only.",
        "녹화할 화면을 구분할 수 없습니다.": "Can't identify a screen to record.",
        "장면을 시작하지 못했습니다. 화면을 다시 선택하거나 동작만 녹화하세요.": "Capture failed to start. Pick the screen again or record actions only.",
        "매크로 실행 중에는 장면을 볼 수 없습니다. 실행이 끝난 뒤 다시 여세요.": "Scenes are unavailable while a macro is running. Reopen after it finishes.",
        "장면을 열지 못했습니다. 동작은 계속 편집하세요.": "Can't open scenes. You can still edit actions.",
        "장면": "Scenes",
        "이 순간 보기": "View this moment",
        "녹화 당시 화면": "Screen at recording time",
        "장면 시간": "Scene time",
        "새 동작에는 장면이 없습니다.": "New actions have no scene.",
        "선택한 화면 밖": "Outside the selected screen",
        "입력 화면을 확인할 수 없습니다.": "Can't tell which screen received the input.",
        "이때는 장면이 없습니다. 시간 막대로 찾아보세요.": "No scene at this time. Browse the timeline.",
        "이전 장면": "Previous scene",
        "다음 장면": "Next scene",
        "장면만 버리기": "Discard scenes only",
        "장면 삭제": "Delete scenes",
        "장면을 삭제할까요? 연결된 모든 매크로에서 사라져요.": "Delete these scenes from all linked macros?",
        "녹화 / 화면 / 문서 연결 수": "Recordings / frames / document links",
        "삭제 대기 중": "Deletion pending",
        "삭제하지 못했습니다.": "Couldn't delete scenes.",
        "장면 저장소를 열지 못했습니다.": "Can't open scene storage.",
        "연결된 매크로": "Linked macros",
        "저장 전": "Unsaved",
        "보관 중": "Saved",
        "추천": "Recommended",
        "전체 삭제": "Delete all",
        "녹화 시작": "Start recording",

 "설명 보기": "Show explanation",
 "이 매크로만": "This macro only",
 "기본값 따름": "Follows default",
 "이 매크로에만 다르게 둔 값입니다": "A value kept for this macro only",
 "모든 매크로 기본값을 따릅니다. 기본값을 변경하면 같이 변경됩니다": "Follows the default for all macros. Changes when the default changes",
 "기본값으로": "Use default",
 "이 매크로도 모든 매크로 기본값을 따르게 합니다": "Makes this macro follow the default for all macros again",
 "어디에 적용할까요?": "Apply where?",
 "이미 이 매크로에만 적용했습니다. 이 창을 닫습니다": "Already applied to this macro only. Closes this box",
 "모든 매크로에": "All macros",
 "모든 매크로 기본값을 이 값으로 변경합니다. 이 매크로만 다르게 둔 매크로는 그대로입니다": "Changes the default for all macros to this value. Macros with their own value stay as they are",
 "모든 매크로 기본값을 변경했습니다. 이 매크로만 다르게 둔 매크로는 그대로입니다.": "Changed the default for all macros. Macros with their own value stay as they are.",
 "설정을 변경하지 못했습니다.": "Couldn't change the setting.",
 "실행 중 동작": "While running",
 "설명 접기": "Hide explanation",
 "AI가 진행 방향을 정한 실행이면 이 액션 앞에서 확인합니다.": "If AI chose the path in a run, RUNNIVE asks before this action.",
 "이 액션 앞에서는 확인하지 않습니다.": "RUNNIVE won't ask before this action.",
 "자동: 되돌릴 수 있는 액션으로 처리합니다.": "Auto: treated as reversible.",
 "자동: 명령 창이나 스크립트를 여는 프로그램이면 되돌릴 수 없는 액션으로 처리합니다.": "Auto: treated as irreversible if the program opens a command window or a script.",
 "자동: 실행할 때 변수 값에 전송·삭제·결제 같은 단어가 있으면 되돌릴 수 없는 액션으로 처리합니다.": "Auto: treated as irreversible if a variable's value contains a word like send, delete, or pay when it runs.",
 "실행 중 AI가 진행 방향을 정했다면 이 액션 앞에서 정지하고 확인합니다. 자동은 이름의 전송·삭제·결제 같은 말로 추정합니다.": "If AI chose the path during a run, RUNNIVE stops and asks before this action. Auto guesses from words like send, delete, or pay in the name.",
 "되돌릴 수 없는 액션": "Irreversible actions",
 "먼저 전송한 스크립트만 적용됨 · 새 입력은 아직 적용 안 됨": "Only the script you sent earlier is applied · new input isn't applied yet",
 "스크립트 적용됨": "Script applied",
 "편집을 시작한 뒤 매크로가 다른 곳에서 변경되었습니다. 원본을 새로 불러온 뒤 다시 수정하세요.": "The macro was changed somewhere else after you started editing. Reload the original, then make your changes again.",
 "변경 충돌": "Change conflict",
 "아직 적용하지 않은 스크립트 변경사항이 있습니다. 적용하고 나갈까요?": "You have script changes that aren't applied yet. Apply them and leave?",
 "스크립트 변경사항": "Script changes",
 "적용 후 나가기": "Apply and leave",
 "외부 변경 감지": "Outside change detected",
 "적용 안 됨": "Not applied",
 "검사 중": "Checking...",
 "외부 변경과 충돌했습니다.": "This conflicts with an outside change.",
 "변경": "Changed",
 "전역 설정": "Global settings",
 "실행 순서 변경": "Run order changed",
 "주의:": "Note:",
 "적용 완료": "Applied",
 "편집 중인 스크립트를 버리고 현재 매크로를 다시 불러올까요?": "Discard the script you're editing and reload the current macro?",
 "변경 버리기": "Discard changes",
 "버리고 새로 불러오기": "Discard and reload",
 "↩️ 전체화면 종료": "↩️ Exit full screen",
 "↩ 전체화면 종료": "↩ Exit full screen",
 "전체화면 종료": "Exit full screen",
 "그래도 지금 편집기 내용으로 덮어쓸까요?": "Overwrite with what's in the editor now anyway?",
 "파일이 밖에서 변경됐습니다": "The file was changed outside RUNNIVE",
 "덮어쓰기": "Overwrite",
 "저장하지 않았습니다. 변경된 파일을 다시 열어 확인하세요.": "Not saved. Reopen the changed file and check it.",
 "🤖 AI 작업 정보와 어긋납니다": "🤖 Doesn't match the AI task info",
 "AI 작업 정보와 어긋납니다": "Doesn't match the AI task info",
 "파일 이름을 입력하세요.": "Enter a file name.",
 "입력 필요": "Input needed",
 "스크립트 저장됨:": "Script saved:",
 "적용하지 않은 편집 내용을 버리고 파일을 불러올까요?": "Discard your unapplied edits and load the file?",
 "파일 불러오기": "Load file",
 "버리고 불러오기": "Discard and load",
 "스크립트 파일 적용됨": "Script file applied",
 "문법 가이드를 저장하지 못했습니다.": "Couldn't save the syntax guide.",
 "📄 문법 가이드": "📄 Syntax guide",
 "문법 가이드": "Syntax guide",
 "문법 가이드를 저장했습니다:": "Syntax guide saved:",
 "내장 요청서를 불러오지 못했습니다. 프로그램을 다시 실행해 주세요.": "Couldn't load the built-in request template. Restart the app.",
 "복사 실패": "Copy failed",
 "클립보드 복사가 차단되었습니다. 프로그램을 다시 실행한 뒤 시도해 주세요.": "Copying to the clipboard was blocked. Restart the app and try again.",
 "AI 매크로 요청서가 클립보드에 복사됨": "AI macro request copied to the clipboard",
 "{{중괄호 부분}}을 채운 뒤 AI 코딩 에이전트에게 붙여넣으세요.": "Fill in the {{curly-brace parts}}, then paste it to your AI coding agent.",
 "복사 완료": "Copied",
 "편집 중 다른 곳에서 매크로가 변경되었습니다. 새로 불러온 뒤 다시 수정하세요.": "The macro was changed somewhere else while you were editing. Reload it, then make your changes again.",
 "매크로를 시작하지 못했습니다.": "Couldn't start the macro.",
 "실행 시작 실패": "Couldn't start the run",
 "서버 연결 끊김 · 다시 연결하는 중": "Server disconnected · reconnecting",
 "서버 응답을 읽지 못했습니다. 앱을 다시 시작한 뒤 재시도하세요.": "Couldn't read the server's reply. Restart the app and try again.",
 "서버가 올바르게 응답하지 않았습니다.": "The server didn't send a valid reply.",
 "요청을 처리하지 못했습니다.": "Couldn't process the request.",
 "요청 실패": "Request failed",
 "매크로 실행 중에는 수정할 수 없습니다.": "You can't edit while a macro is running.",
 "서버 응답 오류": "Server reply error",
 "서버에 연결하지 못했습니다. 앱이 실행 중인지 확인한 뒤 재시도하세요.": "Couldn't connect to the server. Check that the app is running, then try again.",
 "연결 실패": "Connection failed",
 "변경할 수 없음": "Can't change this",
 "서버에 연결하지 못했습니다.": "Couldn't connect to the server.",
 "🧯 지난번 RUNNIVE가 제대로 닫히지 않았습니다": "🧯 RUNNIVE didn't close properly last time",
 "지난번 RUNNIVE가 제대로 닫히지 않았습니다": "RUNNIVE didn't close properly last time",
 "프로그램이 전체 정지한(충돌) 기록이 있습니다.": "There's a record of the program crashing outright.",
 "한 번만 발생했다면 계속 사용해도 됩니다. 오류 보고를 전송해 주시면 오류를 수정하는 데 도움이 됩니다(매크로와 화면은 포함하지 않습니다).": "If it only happened once, you can keep going. Sending an error report helps a lot with fixing it (your macros and screen aren't included).",
 "시작 직후 다시 종료되면 안전 모드로 시작하세요. 안전 모드는 예약과 매크로 단축키를 끄고 시작하며, 이번 한 번만 적용됩니다.": "If it shuts down again right after starting or acts strangely, try safe mode. It starts with schedules, macro shortcuts and the like turned off, just this once.",
 "시작 직후 종료가 연속으로 발생하면 다음에 시작할 때 안전 모드로 시작할지 확인합니다.": "If it keeps shutting down right after starting, RUNNIVE will ask you first next time.",
 "RUNNIVE가 업데이트됐습니다.": "RUNNIVE has been updated.",
 "자세한 내용은 ❓ 도움말에서 확인하세요. 예전에 만든 매크로를 처음 실행할 때 변경된 규칙을 상태줄에 한 번 표시합니다.": "Details are in ❓ Help. The first time you run a macro made earlier, the status bar tells you once about any changed rules.",
 "자세한 내용은 도움말에 있습니다. 예전에 만든 매크로를 처음 실행할 때는 변경된 규칙을 상태줄에 한 번 알려 드립니다.": "Details are in Help. The first time you run a macro made earlier, the status bar tells you once about any changed rules.",
 "📰 변경 사항": "📰 What's new",
 "변경 사항": "What's new",
 "오류 보고를 만들지 못했습니다": "Couldn't create the error report",
 "보고 파일을 만들지 못했습니다. 잠시 뒤 다시 눌러 보세요.": "Couldn't create the report file. Wait a moment and try again.",
 "해결되지 않으면 ⚙️ 설정 → 진단의 [진단 ZIP 만들기]를 사용해 보세요.": "If it still fails, use [Create diagnostic ZIP] under ⚙️ Settings → Diagnostics.",
 "해결되지 않으면 설정 → 진단의 [진단 ZIP 만들기]를 사용해 보세요.": "If it still fails, use [Create diagnostic ZIP] under Settings → Diagnostics.",
 "🧯 오류 보고": "🧯 Error report",
 "오류 보고": "Error report",
 "'다운로드' 폴더": "'Downloads' folder",
 "RUNNIVE 저장 폴더": "RUNNIVE data folder",
 "파일은 복사해 두었습니다.": "The file has been copied.",
 "전송 방법": "How to send it",
 "① [💬 문의 창 열기]를 누르면 보고 글을 복사하고 문의 창을 엽니다. 문의 창에 붙여 넣으세요.": "① Click [💬 Open contact form] to copy the report text and open the contact form. Paste it there.",
 "① [ 문의 창 열기]를 누르면 보고 글을 복사하고 문의 창을 엽니다. 문의 창에 붙여 넣으세요.": "① Click [ Open contact form] to copy the report text and open the contact form. Paste it there.",
 "[💬 문의 창 열기]를 누르면 보고 글을 복사하고 문의 창을 엽니다. 문의 창에 붙여 넣으세요.": "Click [💬 Open contact form] to copy the report text and open the contact form. Paste it there.",
 "② 메일 본문 입력란을 누르고 Ctrl+V를 누르면 파일이 첨부됩니다. 첨부되지 않으면 [📂 파일 보기]를 누르고, 열린 폴더의 파일을 메일 창으로 드래그하세요.": "② Click in the email body and press Ctrl+V to attach the file. If it doesn't attach, drag the file from the folder opened by [📂 Show file] into your email window.",
 "② 메일 본문 입력란을 누르고 Ctrl+V를 누르면 파일이 첨부됩니다. 첨부되지 않으면 [ 파일 보기]로 연 폴더에서 파일을 메일 창으로 끌어다 놓으세요.": "② Click in the email body and press Ctrl+V to attach the file. If it doesn't attach, drag the file from the folder opened by [ Show file] into your email window.",
 "메일 본문 입력란을 누르고 Ctrl+V를 누르면 파일이 첨부됩니다. 첨부되지 않으면 [📂 파일 보기]를 누르고, 열린 폴더의 파일을 메일 창으로 드래그하세요.": "Click in the email body and press Ctrl+V to attach the file. If it doesn't attach, drag the file from the folder opened by [📂 Show file] into your email window.",
 "② [📂 파일 보기]를 눌러 열린 폴더의 파일을 드래그하거나, '파일 첨부'에서 선택하세요.": "② Drag the file from the folder opened by [📂 Show file], or pick it with 'Attach file'.",
 "② [ 파일 보기]로 연 폴더에서 그 파일을 끌어다 놓거나, '파일 첨부'에서 선택하세요.": "② Drag the file from the folder opened by [ Show file], or pick it with 'Attach file'.",
 "[📂 파일 보기]를 눌러 열린 폴더의 파일을 드래그하거나, '파일 첨부'에서 선택하세요.": "Drag the file from the folder opened by [📂 Show file], or pick it with 'Attach file'.",
 "③ 무엇을 하던 중이었는지 한두 줄 적고 전송하세요.": "③ Add a line or two about what you were doing, then send it.",
 "보고 파일에는 매크로와 화면이 포함되지 않으며, 비밀번호 같은 값·이름·경로는 가려져 있습니다. RUNNIVE는 아무것도 직접 전송하지 않습니다.": "The report file contains no macros or screenshots, and values like passwords, names, and paths are masked. RUNNIVE never sends anything on its own.",
 "📧 메일 쓰기": "📧 Write email",
 "메일 쓰기": "Write email",
 "💬 문의 창 열기": "💬 Open contact form",
 "문의 창 열기": "Open contact form",
 "📂 파일 보기": "📂 Show file",
 "파일 보기": "Show file",
 "🧯 오류 보고 파일을 만들었습니다": "🧯 Error report file created",
 "오류 보고 파일을 만들었습니다": "Error report file created",
 "열지 못했습니다.": "Couldn't open it.",
 "RUNNIVE를 끄고 안전 모드로 다시 켭니다.": "RUNNIVE will close and restart in safe mode.",
 "안전 모드에서는 AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기가 꺼집니다.": "In safe mode, scheduled hand-offs to AI, Telegram replies, macro shortcuts and browser pre-launch are turned off.",
 "매크로는 그대로 있고 만들기·실행도 됩니다.": "Your macros stay as they are, and you can still create and run them.",
 "매크로는 그대로 남아 있으며 만들기·실행도 됩니다.": "Your macros stay intact, and you can still create and run them.",
 "이번 한 번만이고, 다음에 켜면 원래대로입니다.": "This is just for this once; next time it starts as usual.",
 "이번 한 번만 적용되며 다음에 켜면 원래대로 돌아옵니다.": "Applies to this launch only; the next start returns to normal.",
 "RUNNIVE를 종료하고 일반 모드로 다시 시작합니다. 꺼져 있던 예약과 매크로 단축키가 다시 켜집니다.": "RUNNIVE will close and restart normally. Schedules, macro shortcuts, and other disabled features will turn back on.",
 "다시 켜기": "Restart",
 "다시 켜지 못했습니다.": "Couldn't restart.",
 "다시 켜는 중입니다. 잠시 뒤 새 창이 표시됩니다.": "Restarting. A new window will open in a moment.",
 "지금 안전 모드로 실행 중입니다. 누르면 안전 모드를 종료하고 다시 시작합니다. 예약과 매크로 단축키도 다시 켜집니다.": "Running in safe mode. Click to re-enable schedules, macro shortcuts, and other features and restart normally.",
 "Ctrl 키를 누른 채 켜서": "Started with the Ctrl key held down, so",
 "지난 두 번 연속으로 시작 직후 종료되어": "Shut down right after starting twice in a row, so",
 "이번 한 번만이고, 다시 켜면 원래대로입니다.": "This is just for this once; it goes back to normal when you restart.",
 "이번 한 번만 적용되며 다시 켜면 원래대로 돌아옵니다.": "Applies to this launch only; restarting returns to normal.",
 "예제를 열지 못했습니다.": "Couldn't open the example.",
 "현재 작업 중인 내용이 있습니다. 예제를 열기 전에 지금 작업을 저장하시겠습니까?": "You have unsaved work. Save it before opening the example?",
 "💾 저장 후 예제 열기": "💾 Save and open example",
 "저장 후 예제 열기": "Save and open example",
 "설정을 저장하지 못했습니다. 다음에 켜면 안내가 다시 보일 수 있습니다.": "Couldn't save the setting. This guide may appear again next time.",
 "처음 안내를 숨겼습니다. 설정 → 일반에서 다시 켤 수 있습니다.": "Getting-started guide hidden. You can turn it back on in Settings → General.",
 "상태를 확인할 수 없습니다.": "Couldn't check the status.",
 "반복 저장 실패": "Couldn't save repeat",
 "반복 설정을 저장하지 못했습니다.": "Couldn't save the repeat setting.",
 "조건 수정": "Edit condition",
 "실행 조건 제거": "Remove start condition",
 "조건": "Condition",
 "연결된 조건을 찾을 수 없음": "Linked condition not found",
 "복잡한 실행 구조입니다": "This is a complex run structure",
 "내용은 그대로 보존됩니다. 고급 모드나 실행 지도에서 전체 흐름을 확인하세요.": "Everything is kept as is. Check the full flow in advanced mode or the Run map.",
 "아직 실행할 동작이 없습니다.": "No steps to run yet.",
 "드래그해 순서 변경": "Drag to reorder",
 "이 동작 켜기/끄기": "Turn this step on/off",
 "이 동작 뒤 대기 시간": "Wait after this step",
 "대기 시간 적용": "Apply wait time",
 "동작 편집": "Edit step",
 "동작 복제": "Duplicate step",
 "실행 순서에서 제거": "Remove from run order",
 "뒤에 대기": "Wait after",
 "녹화 종료": "Stop recording",
 "녹화 준비 중": "Getting ready to record",
 "간단 모드 준비 실패": "Couldn't prepare simple mode",
 "간단 모드에서 편집할 수 없습니다.": "This can't be edited in simple mode.",
 "녹화 실패": "Recording failed",
 "녹화를 시작하거나 종료하지 못했습니다.": "Couldn't start or stop recording.",
 "대기는 동작 뒤에 붙습니다. 먼저 동작을 하나 추가하세요.": "A wait goes after a step. Add a step first.",
 "대기는 바로 앞 동작의 '뒤에 대기'에 입력하고 ✓를 누릅니다. 시작 전에 무언가를 기다리려면 '＋ 조건 추가'.": "To wait, enter it in 'Wait after' on the step just before and press ✓. To wait for something before starting, use '＋ Add condition'.",
 "대기는 바로 앞 동작의 '뒤에 대기'에 적고 를 누릅니다. 시작 전에 무언가를 기다리려면 '＋ 조건 추가'.": "To wait, enter it in 'Wait after' on the step just before and press . To wait for something before starting, use '＋ Add condition'.",
 "실행 전 대기 조건": "Conditions to wait for before running",
 "먼저 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 사용할 AI를 켜세요.": "First turn on the AI to use in ⚙️ Settings → AI connections → Ask without a window.",
 "⏰ 지정한 시각까지 대기 (예: 매일 9시)": "⏰ Wait until a set time (e.g. every day at 9:00)",
 "지정한 시각까지 대기 (예: 매일 9시)": "Wait until a set time (e.g. every day at 9:00)",
 "＋ 새 조건 만들기": "＋ New condition",
 "＋ 첫 조건 만들기": "＋ Create first condition",
 "주제": "Topic",
 "\"이(가) 들어간 주제가 없습니다. 다른 말로 찾아보세요 — 예: 좌표, 한글, 알림, 창": "\" — no topics contain it. Try other words — e.g. coordinates, Korean input, alert, window",
 "\" — 주제": "\" — topics",
 "(앞의": "(showing the first",
 "개만 보여 드립니다)": ")",
 "· Enter로 첫 결과 열기, Esc로 닫기": "· Enter opens the first result, Esc closes",
 "예약 다시 켜기": "Turn schedule back on",
 "취소하지 못했습니다.": "Couldn't cancel.",
 "이번엔 다시 켜지 않습니다 — 켜려면 열어서 ▶ 매크로 시작.": "Not turning it back on this time — to turn it on, open it and press ▶ Start macro.",
 "이미 지나갔습니다.": "Already passed.",
 "없음 — 예약 매크로의 ⏰ 예약 실행 창에서 켭니다. 켜 두면 재부팅 뒤 로그인할 때 이 예약을 자동으로 다시 시작합니다.": "None — turn this on in a scheduled macro's ⏰ Run at set times window. When on, the schedule resumes automatically after sign-in, even after a restart.",
 "없음 — 예약 매크로의 예약 실행 창에서 켭니다. 켜 두면 재부팅 뒤 로그인할 때 이 예약을 자동으로 다시 시작합니다.": "None — turn this on in a scheduled macro's Run at set times window. When on, the schedule resumes automatically after sign-in, even after a restart.",
 "끄지 못했습니다.": "Couldn't turn it off.",
 "로그인 뒤 예약 다시 켜기를 껐습니다.": "Turned off schedule resume after sign-in.",
 "로그인하면 RUNNIVE 켜기도 끌까요?": "Also stop RUNNIVE from starting when you sign in?",
 "예약을 다시 켜려고 함께 켜졌을 수 있습니다. ⏰ AI 이어가기 예약처럼 다른 일에 사용하고 있으면 그대로 두세요.": "It may have been turned on to resume your schedule. Leave it on if you use it for ⏰ Hand off to AI schedules.",
 "예약을 다시 켜려고 함께 켜졌을 수 있습니다. AI 이어가기 예약처럼 다른 일에 사용하고 있으면 그대로 두세요.": "It may have been turned on to resume your schedule. Leave it on if you use it for Hand off to AI schedules.",
 "같이 끄기": "Turn both off",
 "그대로 두기": "Leave as is",
 "⏰ ON — 예약 시각까지 대기 중": "⏰ ON — waiting for the scheduled time",
 "ON — 예약 시각까지 대기 중": "ON — waiting for the scheduled time",
 "⏰ OFF — ▶ 매크로 시작을 누르면 ON으로 변경됩니다": "⏰ OFF — click ▶ Start macro to turn it ON",
 "OFF — ▶ 매크로 시작을 누르면 ON으로 변경됩니다": "OFF — click ▶ Start macro to turn it ON",
 "⏰ OFF — 리허설 중": "⏰ OFF — Rehearsing",
 "OFF — 리허설 중": "OFF — Rehearsing",
 "· 🔁 재부팅 후 자동으로 ON": "· 🔁 turns ON automatically after restart",
 "· 재부팅 후 OFF": "· OFF after restart",
 "👆 클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (좌클릭)": "👆 Point where you want to click and press F8 (left click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (좌클릭)": "Point where you want to click and press F8 (left click)",
 "👆 클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (우클릭)": "👆 Point where you want to click and press F8 (right click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (우클릭)": "Point where you want to click and press F8 (right click)",
 "🖱 클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (휠 클릭)": "🖱 Point where you want to click and press F8 (middle click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (휠 클릭)": "Point where you want to click and press F8 (middle click)",
 "👆 클릭할 위치마다 F8을 누르세요. 모두 지정했으면 종료 (Esc)를 누르세요": "👆 Press F8 to mark each spot — choose Finish (Esc) when done",
 "클릭할 위치마다 F8을 누르세요. 모두 지정했으면 종료 (Esc)를 누르세요": "Press F8 to mark each spot — choose Finish (Esc) when done",
 "🖐 드래그를 시작할 위치로 마우스를 이동한 후 F8을 누르세요": "🖐 Press F8 at the drag start point",
 "드래그를 시작할 위치로 마우스를 이동한 후 F8을 누르세요": "Press F8 at the drag start point",
 "🖐 드래그를 끝낼 위치로 마우스를 이동한 후 F8을 누르세요": "🖐 Move to the drag end point and press F8",
 "드래그를 끝낼 위치로 마우스를 이동한 후 F8을 누르세요": "Move to the drag end point and press F8",
 "↕️ 마우스 휠을 스크롤하면 바로 추가됩니다": "↕️ Scroll the mouse wheel to add this action",
 "↕ 마우스 휠을 스크롤하면 바로 추가됩니다": "↕ Scroll the mouse wheel to add this action",
 "마우스 휠을 스크롤하면 바로 추가됩니다": "Scroll the mouse wheel to add this action",
 "⌨️ 추가할 키를 누르세요. 입력을 기다리는 동안 다른 편집은 잠시 차단됩니다.": "⌨️ Press the key to add. Other editing is paused until you press a key or cancel.",
 "추가할 키를 누르세요. 입력을 기다리는 동안 다른 편집은 잠시 차단됩니다.": "Press the key to add. Other editing is paused until you press a key or cancel.",
 "누를 키를 입력하거나 아래 버튼에서 선택하세요.": "Type the key to press, or pick one from the buttons below.",
 "추가 실패": "Couldn't add",
 "키보드 액션을 만들지 못했습니다.": "Couldn't create the keyboard action.",
 "⏸ 녹화 일시정지 — Pause 재개 · F8 종료": "⏸ Recording paused — Pause to resume, F8 to stop",
 "녹화 일시정지 — Pause 재개 · F8 종료": "Recording paused — Pause to resume, F8 to stop",
 "🔴 녹화 중 — F8 종료 · Pause 일시정지": "🔴 Recording — F8 to stop, Pause to pause",
 "녹화 중 — F8 종료 · Pause 일시정지": "Recording — F8 to stop, Pause to pause",
 "⚠ 이 사이클은 실행 순서에 없어 실행되지 않습니다.": "⚠ This cycle isn't in the run order, so it won't run.",
 "이 사이클은 실행 순서에 없어 실행되지 않습니다.": "This cycle isn't in the run order, so it won't run.",
 "— 반복이 끝난 뒤에 추가할 때": "— use this to add actions after the repeat finishes",
 "이 사이클은 반복되므로 여기 추가한 줄도 함께 반복됩니다. 반복이 끝난 뒤에 추가하려면 ‘＋ 이 사이클 뒤에 새 사이클’을 누르세요.": "This cycle repeats, so lines added here repeat too. To add lines after the repeat finishes, click ‘＋ New cycle after this one’.",
 ", 여러 줄은 목록 아래 ‘🔁 여러 줄 묶어 반복’을 누르세요": "; for multiple lines, click ‘🔁 Repeat lines together’ below",
 "를 누르세요": "",
 "줄을 이동하지 못했습니다.": "Couldn't move the line.",
 "사이클을 분리하지 못했습니다.": "Couldn't split the cycle.",
 "사이클을 분리했습니다.": "Split the cycle.",
 "새 사이클의 ‘반복·대기 수정’에서 이 부분만 반복하도록 설정하세요.": "Use ‘Edit repeat & wait’ on the new cycle to repeat just that part.",
 "사이클을 병합하지 못했습니다.": "Couldn't merge the cycles.",
 "위 사이클과 병합했습니다.": "Merged with the cycle above.",
 "↩ 실행 취소": "↩ Undo",
 "사이클 이름": "Cycle name",
 "이름을 변경하지 못했습니다.": "Couldn't rename.",
 "이 줄만 반복": "Repeat just this line",
 "이 줄을": "this line",
 "자세히": "Details",
 "이 액션을 새 사이클로 분리했습니다. 반복 횟수를 정하세요. 창을 취소해도 분리한 상태가 유지되며, 되돌리려면 ↩ 실행 취소를 누르세요.": "Moved this line into its own cycle. Set how many times to repeat it. Canceling keeps the split; use ↩ Undo to revert it.",
 "없는 조건": "Missing condition",
 "🔀 조건 분기:": "🔀 Branch:",
 "조건 분기:": "Branch:",
 "날짜 없음": "No date",
 "⏳ 조건 대기:": "⏳ Wait:",
 "대기:": "Wait:",
 "없는 액션": "Missing action",
 "아직 줄이 없습니다. 대기는 바로 앞 줄 뒤에 붙으니 먼저 동작을 하나 추가하세요.": "No lines yet. A wait runs after the previous line, so add an action first.",
 "아직 줄이 없습니다. 대기는 바로 앞 줄 뒤에 붙으므로 먼저 액션을 하나 추가하세요.": "No lines yet. A wait runs after the previous line, so add an action first.",
 "• 반복이 다 끝난 뒤 한 번: 마지막 회차가 끝나고 다음 사이클로 가기 전에 한 번만": "• Once after all repeats: waits once after the final round, before the next cycle",
 "• 회차마다: 이 사이클의 마지막 줄 뒤에 매번": "• Every round: waits after this cycle's last line on every round",
 "반복이 다 끝난 뒤 한 번": "Once after all repeats",
 "회차마다": "Every round",
 "새로 정할 시간(초)": "New time (seconds)",
 "이 시간으로 설정": "Set this time",
 "대기 시간은 0보다 큰 숫자(초)로 입력해 주세요.": "Enter a wait time greater than 0 seconds.",
 "대기를 추가하지 못했습니다.": "Couldn't add the wait.",
 "마지막 줄": "last line",
 "홈에서 만드는 새 액션은 목록에 추가하지 않습니다. 다 만들었으면 홈의 액션 목록에 있는 '새 액션을 목록에 추가'를 다시 켜세요.": "New actions made on Home aren't added to the list. When you're done, turn 'Add new actions to the list' back on in the Action list on Home.",
 "설정 실패": "Setting failed",
 "새 액션을 추가할지 변경하지 못했습니다.": "Couldn't change whether new actions are added.",
 "만들어서 선택": "Create and pick",
 "새 액션": "New action",
 "새 사이클을 만들지 못했습니다.": "Couldn't create a new cycle.",
 "다음 액션부터 새 사이클로 분리하고, 새 사이클만 창에 연결할까요?": "Split the cycle from the next line on, and run only the split part inside that window?",
 "🪟 창 안에서만 입력하게": "🪟 Type only inside the window",
 "창 안에서만 입력하게": "Type only inside the window",
 "분리해서 묶기": "Split and group",
 "새 프로그램 창에 맞게 변경할까요?": "Change it to match the new program window?",
 "🪟 창 안에서도 변경할까요?": "🪟 Change it in \"in window\" too?",
 "창 안에서도 변경할까요?": "Change it in \"in window\" too?",
 "창 이름 변경": "Change window name",
 "🪟 어느 창 안에서만 실행할까요?": "🪟 Which window should it stay inside?",
 "어느 창 안에서만 실행할까요?": "Which window should it stay inside?",
 "창 제목에 포함된 단어를 입력하세요(예: 메모장 → ‘제목 없음 - 메모장’을 찾습니다). 영어 Windows에서도 사용하려면 ‘메모장|Notepad’처럼 | 기호로 구분해 입력합니다.": "Enter a word from the window title (e.g. Notepad → matches ‘Untitled - Notepad’). To make it work on Korean Windows too, join names like ‘메모장|Notepad’.",
 "창 제목에 포함된 단어": "Word in the window title",
 "정하기": "Set",
 "자세한 설정": "More settings…",
 "창 제목에 포함된 단어를 입력해 주세요.": "Enter a word from the window title.",
 "창을 정하지 못했습니다.": "Couldn't set the window.",
 "'창 안에서'를 켜지 못했습니다.": "Couldn't turn on 'in window'.",
 "🪟 '창 안에서' 칸을 표시했습니다 — 창 제목을 정하고 저장해야 이 사이클에 적용됩니다(⚙️ 설정 → 일반에서 칸을 다시 감출 수 있습니다).": "🪟 The 'in window' field is now visible — set a window title and save to apply it to this cycle (you can hide the field again in ⚙️ Settings → General).",
 "'창 안에서' 칸을 표시했습니다 — 창 제목을 정하고 저장해야 이 사이클에 적용됩니다( 설정 → 일반에서 칸을 다시 감출 수 있습니다).": "The 'in window' field is now visible — set a window title and save to apply it to this cycle (you can hide the field again in Settings → General).",
 "'창 안에서' 칸을 표시했습니다 — 창 제목을 정하고 저장해야 이 사이클에 적용됩니다(⚙️ 설정 → 일반에서 칸을 다시 감출 수 있습니다).": "The 'in window' field is now visible — set a window title and save to apply it to this cycle (you can hide the field again in ⚙️ Settings → General).",
 "더블클릭": "Double-click",
 "좌클릭": "Left click",
 "우클릭": "Right click",
 "화면 녹화": "Screen recording",
 "스크롤 위로": "Scroll up",
 "스크롤 아래로": "Scroll down",
 "키보드 입력": "Keyboard input",
 "키:": "Key:",
 "📋 붙여넣기": "📋 Paste",
 "붙여넣기": "Paste",
 "경로 미지정": "No path set",
 "텍스트 미지정": "No text set",
 "🧩 앱 입력란에 값 입력": "🧩 Fill app field",
 "앱 입력란에 값 입력": "Fill app field",
 "요소": "Element",
 "← 빈 값": "← empty value",
 "📥 변수에 값 저장": "📥 Store value",
 "변수에 값 저장": "Store value",
 "클립보드": "Clipboard",
 "화면 텍스트(OCR)": "Screen text (OCR)",
 "직접 입력": "Typed in",
 "QR 코드": "QR code",
 "바코드": "Barcode",
 "· 화면 전체": "· full screen",
 "· 여러 개 전부": "· all matches",
 "앞뒤 공백 제거": "Trim spaces",
 "대문자로": "To uppercase",
 "소문자로": "To lowercase",
 "찾아 바꾸기": "Find and replace",
 "정규식으로 추출": "Extract with regex",
 "숫자만 추출": "Digits only",
 "잘라내기": "Substring",
 "분리": "Split",
 "글자 수": "Length",
 "개수 세기": "Count",
 "· 인식되지 않으면 정지": "· stop if not found",
 "주소 이동": "Go to URL",
 "클릭": "Click",
 "텍스트 읽기": "Read text",
 "나타날 때까지 대기": "Wait until it appears",
 "있는지 확인": "Check it exists",
 "스크립트 실행": "Run script",
 "페이지의 첫": "First on the page",
 "🪟 앱 브라우저 ·": "🪟 App browser ·",
 "· 실패하면 정지": "· stop on failure",
 "· 실패하면 사용자에게 확인": "· ask on failure",
 "· 표시되지 않으면 정지": "· stop if it doesn't appear",
 "· 표시되지 않으면 사용자에게 확인": "· ask if it doesn't appear",
 "복원": "Restore",
 "맨 앞으로": "Bring to front",
 "맨 앞 창": "Front window",
 "연결된 창": "Linked window",
 "실행 중인지 확인": "Check it's running",
 "끝날 때까지 대기": "Wait until it ends",
 "강제 종료": "Force quit",
 "이름 미지정": "No name set",
 "· 시간 초과면 정지": "· stop on timeout",
 "· 시간 초과면 사용자에게 확인": "· ask on timeout",
 "지정 영역": "Selected area",
 "🔔 알림": "🔔 Alert",
 "알림": "Alert",
 "PC 화면": "PC screen",
 "원격": "Remote",
 "화면 첨부": "Attach screenshot",
 "소리": "Sound",
 "📁 파일 작업": "📁 File task",
 "파일 작업": "File task",
 "이동/이름 변경": "Move/rename",
 "읽기": "Read",
 "사용": "Write",
 "이어 쓰기": "Append",
 "목록": "List",
 "크기": "Size",
 "· 영구 삭제": "· delete permanently",
 "· 휴지통": "· Recycle Bin",
 "· 덮어씀": "· overwrite",
 "새 창": "a new window",
 "명령 미지정": "No command set",
 "· 대기 안 함": "· don't wait",
 "전부": "All",
 "하나": "One",
 "알 수 없는 액션": "Unknown action",
 "좌표 없음 - 다시 지정해 주세요": "No coordinates — set them again",
 "(배경)": "(background)",
 "이름": "Name",
 "세부": "Details",
 "사용 사이클": "Used in cycles",
 "사이클에서 사용함": "Used in cycles",
 "어느 사이클에서도 사용되지 않음": "Not used in any cycle",
 "여러 사이클에서 사용함": "Used in several cycles",
 "최근 실행에서 실패함": "Failed in the last run",
 "등록된 액션이 없습니다. 홈 탭에서 캡처하거나 화면 녹화로 만들어보세요.": "No actions yet. Capture one on the Home tab or make some with screen recording.",
 "조건에 맞는 액션이 없습니다.": "No actions match.",
 "내용": "Contents",
 "사용하는 사이클": "Used in",
 "마지막 실행이 이 액션에서 실패했습니다": "The last run failed at this action",
 "앱을 켠 뒤(이번 세션) 변경된 액션 - 저장되지 않아 다시 열면 사라집니다": "Changed since the app started (this session) — not saved, so it's gone if you reopen",
 "수정 (더블클릭해도 열립니다)": "Edit (double-click also opens it)",
 "이 액션만 1회 시험 실행": "Test-run just this action once",
 "드래그로 순서 변경 (보기 순서일 뿐 실행 순서와 관계없습니다)": "Drag to reorder (display order only; doesn't affect the run order)",
 "✏️ 수정": "✏️ Edit",
 "수정": "Edit",
 "📄 복제 (따로 수정할 사본)": "📄 Duplicate (a copy to edit separately)",
 "복제 (따로 수정할 사본)": "Duplicate (a copy to edit separately)",
 "↪ 사용하는 사이클로 이동": "↪ Go to the cycle that uses it",
 "어느 사이클에서도 사용하지 않는 액션입니다.": "This action isn't used in any cycle.",
 "전체 사용처 보기": "Show all uses",
 "전체 사용처 접기": "Hide uses",
 "항목": "Item",
 "| 반복: 1회": "| repeat: once",
 "전체 실행 순서에 없음 - 실행되지 않습니다": "Not in the run order — won't run",
 "마지막 실행이 이 사이클에서 실패했습니다": "The last run failed in this cycle",
 "실패": "Failed",
 "전체 실행 순서 끝에 추가합니다": "Adds it to the end of the run order",
 "미배치": "Not placed",
 "묶음 없음": "No group",
 "여기 있음": "You're here",
 "조건에 맞는 사이클이 없습니다.": "No cycles match.",
 "접기 ▴": "Collapse ▴",
 "⚠ 전체 실행 순서에 없음": "⚠ Not in the run order",
 "전체 실행 순서에 없음": "Not in the run order",
 "액션": "Action",
 "실패한 액션의 대기·반복 설정을 엽니다": "Opens the wait/repeat settings of the failed action",
 "실패 위치로 이동": "Go to failure",
 "이 액션 설정": "Settings for this action",
 "선택한 액션을 다시 켭니다": "Turns the selected actions back on",
 "삭제하지 않고 실행만 건너뜁니다": "Skips them when running without deleting",
 "이 사이클에서만 제외합니다. 액션은 액션 라이브러리에서 삭제되지 않습니다(실행 취소로 되돌릴 수 있습니다)": "Removes them from this cycle only. The actions stay in the library (you can undo this).",
 "사이클에서 제외": "Remove from cycle",
 "선택 해제": "Clear selection",
 "보이는 액션을 모두 선택합니다(Shift+클릭으로 범위 선택)": "Selects all visible actions (Shift+click to select a range)",
 "보이는 액션 모두 선택": "Select all visible actions",
 "액션 자체는 라이브러리에 남고, 다른 사이클에는 영향이 없습니다.": "The actions themselves stay in the library, and other cycles aren't affected.",
 "실행 취소(Ctrl+Z)로 되돌릴 수 있습니다.": "You can undo this with Undo (Ctrl+Z).",
 "제외": "Remove",
 "일괄 변경 실패": "Bulk change failed",
 "액션을 변경하지 못했습니다.": "Couldn't change the actions.",
 "꺼둔 액션입니다 (실행 시 건너뜁니다)": "Turned-off action (skipped when running)",
 "이 액션을 다시 실행에 추가합니다": "Puts this action back into the run",
 "삭제하지 않고 실행에서만 제외합니다": "Takes it out of the run without deleting it",
 "사이클을 선택해주세요.": "Select a cycle.",
 "⚠ 문제": "⚠ Problem",
 "문제": "Problem",
 "드래그로 순서 변경": "Drag to reorder",
 "이 트리거 수정": "Edit this trigger",
 "트리거 수정": "Edit trigger",
 "트리거": "Trigger",
 "이 사이클에서만 제외합니다. 조건은 조건 관리에 남고, Ctrl+Z로 되돌릴 수 있습니다": "Removes it from this cycle only. The condition stays in condition management, and you can undo with Ctrl+Z.",
 "🗑 사이클에서 제외 (조건은 삭제되지 않습니다)": "🗑 Remove from cycle (the condition stays)",
 "사이클에서 제외 (조건은 삭제되지 않습니다)": "Remove from cycle (the condition stays)",
 "이 변수 조작 수정": "Edit this variable edit",
 "이 사이클에서만 제외합니다. 액션은 액션 관리에 남고, Ctrl+Z로 되돌릴 수 있습니다": "Removes it from this cycle only. The action stays in action management, and you can undo with Ctrl+Z.",
 "🗑 사이클에서 제외": "🗑 Remove from cycle",
 "사이클에서 제외": "Remove from cycle",
 "공유": "Shared",
 "이 액션 수정 (대기·반복)": "Edit this action (wait/repeat)",
 "액션 수정": "Edit action",
 "▶ 여기서부터 시작": "▶ Start from here",
 "🧪 이 액션만 1회 실행": "🧪 Run just this action once",
 "이 액션만 1회 실행": "Run just this action once",
 "🧩 블록/스크립트용으로 분할": "🧩 Split for block/script use",
 "블록/스크립트용으로 분할": "Split for block/script use",
 "🗑️ 사이클에서 제외": "🗑️ Remove from cycle",
 "텍스트": "Text",
 "AND: 전부": "AND: all",
 "OR: 하나라도": "OR: any",
 "대상 감지 전용": "Target detection only",
 "대상:": "Target:",
 "· 포함": "· contains",
 "판단을 기다립니다.": "Waiting for a decision.",
 "찾을 이미지": "Image to find",
 "화면에 정해 둔 이미지가 보이는지": "Whether a chosen picture is on screen",
 "화면에 정해 둔 이미지가 보이는지 감시합니다.": "Watches whether a chosen picture is on screen.",
 "찾을 텍스트": "Text to find",
 "화면에 특정 텍스트가 보이는지": "Whether certain text is on screen",
 "화면에 특정 텍스트가 나타나는지 문자 인식(OCR)으로 감시합니다.": "Watches for certain text on screen using text recognition (OCR).",
 "비교할 변수": "Variable to compare",
 "변수 값이 정해 둔 값과 맞는지": "Whether a variable matches a set value",
 "변수 값이 지정한 값과 일치하는지(같다·크다·작다 등) 확인합니다. 화면은 확인하지 않습니다.": "Checks whether a variable's value matches a set value (equal, greater, less, etc.). It doesn't look at the screen.",
 "질문과 답": "Question and answer",
 "AI에게 질문하고 답에 따라 다르게 실행": "Ask AI and branch on the answer",
 "이미지·문자·숫자로 판단할 수 없는 내용을 AI나 사용자에게 질문하고, 답에 따라 다르게 실행하거나 답을 변수에 저장합니다.": "Asks AI or a person a question that images, text or numbers can't settle, then branches on the answer or stores it in a variable.",
 "날짜와 시각": "Date and time",
 "정해 둔 날짜·시각이 되면": "When a set date and time comes",
 "정해 둔 날짜·시각이 되면 감지합니다(한 번만 / 매일 반복).": "Triggers at a set date and time (once / every day).",
 "기다릴 신호": "Signal to wait for",
 "다른 프로그램이 끝났다고 알려 오면": "When another program says it's done",
 "화면을 보지 않고, 다른 프로그램이 전송하는 신호를 기다립니다.": "Doesn't look at the screen; waits for a signal sent by another program.",
 "찾을 이미지가 없어 감지되지 않습니다": "No image to find, so it never triggers",
 "찾을 텍스트가 없어 감지되지 않습니다": "No text to find, so it never triggers",
 "AI에게 할 질문이 없습니다": "No question to ask the AI",
 "예": "Yes",
 "아니오": "No",
 "AI 판단의 답은 서로 다른 두 가지여야 합니다": "The two answers for an AI decision must be different",
 "백그라운드 감시에 연결돼 있지만 AI 판단은 백그라운드에서 평가되지 않습니다": "It's linked to a background watch, but AI decisions aren't checked in the background",
 "영역": "Area",
 "전부 보이면": "when all are visible",
 "중 하나라도": "when any is visible",
 "모두": "all",
 "중 하나": "any one",
 "텍스트 없음": "No text",
 "· 서버 시각 기준": "· by server time",
 "질문 없음": "No question",
 "동기화:": "Sync:",
 "텍스트": "Text",
 "사용": "Use",
 "다시 AI에게 질문": "Ask AI again",
 "연결된 AI": "Connected AI",
 "사용자": "Person",
 "PC 안 AI": "On-PC AI",
 "기록 삭제": "Clear history",
 "— 모두 같은 답": "— all the same answer",
 "— 답이 갈렸습니다": "— the answers differed",
 "먼저 매크로를 저장해 주세요. 변경하기 전 모습을 🕘 버전에 저장한 뒤 고정합니다.": "Save the macro first. The current state is kept in 🕘 Versions before locking.",
 "먼저 매크로를 저장해 주세요. 변경하기 전 모습을 버전에 저장한 뒤 고정합니다.": "Save the macro first. The current state is kept in Versions before locking.",
 "판단 고정": "Lock decision",
 "변경하기 전 내용은 🕘 버전에 저장됩니다. 화면이 달라져도 고정한 답을 사용하므로, 답이 항상 같은 경우에만 고정하세요.": "the state before the change is kept in 🕘 Versions. It goes with this answer even if the screen is different, so lock it only if it's truly always the same.",
 "판단하는 대상(메모·주문 등)이 실행마다 변경된다면 우연히 같은 답이 이어진 것일 수 있습니다.": "If what it decides on (notes, orders, etc.) changes every run, the same answer may have come up by chance.",
 "📌 판단 고정": "📌 Lock decision",
 "고정": "Lock",
 "되돌리지 못했습니다": "Couldn't undo",
 "고정하지 못했습니다": "Couldn't lock",
 "다시 AI에게 질문합니다.": "It will ask AI again.",
 "고정했습니다. 이제 이 판단은 AI에게 요청하지 않습니다.": "Locked. This decision no longer calls the AI.",
 "기록을 삭제하지 못했습니다": "Couldn't clear the history",
 "📌 고정됨": "📌 Locked",
 "고정됨": "Locked",
 "💡 항상 같은 답": "💡 Always the same answer",
 "항상 같은 답": "Always the same answer",
 "사용 위치 보기": "Show where it's used",
 "📍 사용 위치 보기": "📍 Show where it's used",
 "매크로 실행 중에만 전송할 수 있습니다": "Can only be sent while a macro is running",
 "📨 지금 신호 전송": "📨 Send signal now",
 "지금 신호 전송": "Send signal now",
 "RUNNIVE 창을 잠시 최소화하고 현재 화면에서 한 번 찾습니다": "Briefly minimizes the RUNNIVE window and looks once on the current screen",
 "🔍 현재 화면에서 찾기": "🔍 Look on screen now",
 "현재 화면에서 찾기": "Look on screen now",
 "조건이 없습니다. 트리거나 액션 재시도가 기다릴 대상(화면의 이미지·텍스트, 변수 값 등)을 먼저 만드세요.": "No conditions. First create what a trigger or action retry waits for (a picture or text on screen, a variable value, etc.).",
 "+ 첫 조건 만들기": "+ Create first condition",
 "조건을 찾지 못했습니다.": "Couldn't find the condition.",
 "검색 삭제": "Clear search",
 "필터 초기화": "Reset filters",
 "이 필터에 맞는 조건이 없습니다.": "No conditions match this filter.",
 "화면과 상태": "Screen and state",
 "시간과 외부 신호": "Time and outside signals",
 "설정 열기": "Open settings",
 "· 꺼둔 액션": "· turned-off action",
 "사이클 맨 끝": "End of cycle",
 "대기 트리거": "Wait trigger",
 "재시도 켜짐": "Retry on",
 "재시도 꺼짐": "Retry off",
 "이전 형식 백그라운드 감시": "Old-style background watch",
 "실행되지 않는 항목": "Items that don't run",
 "전체 실행": "Run plan",
 "재시도": "Retry",
 "기타": "Other",
 "이동": "Go",
 "이 조건을 사용하는 트리거나 재시도가 없습니다.": "No trigger or retry uses this condition.",
 "대기": "Wait",
 "백그라운드": "Background",
 "이 조건을 사용하는 곳도 함께 정리됩니다.": "Places that use this condition are cleaned up too.",
 "삭제한 뒤에도 이 탭의 ↩ 실행 취소(Ctrl+Z)로 되돌릴 수 있습니다.": "Even after deleting, you can undo it with ↩ Undo (Ctrl+Z) on this tab.",
 "이 조건은 어디에서도 사용하지 않습니다.": "This condition isn't used anywhere.",
 "조건과 연결 항목 삭제": "Delete condition and linked items",
 "맨 앞 —": "At the start —",
 "맨 끝": "At the end",
 "없는 사이클": "Missing cycle",
 "을": "",
 "를": "",
 "‘처음부터 다시 시작’ 동작이 실행되면 횟수가 초기화됩니다.": "When a ‘Restart from the beginning’ step runs, the count starts over.",
 "다음 동작을 시작하기 전마다 확인합니다(진행 중인 대기는 끝까지 기다리고, 조건을 기다리는 중이면 바로 정지합니다). 일시정지한 시간은 제외하고, ‘처음부터 다시 시작’해도 시간은 계속 합산합니다.": "It checks before starting each next step (a wait in progress finishes first; if it's waiting for a condition, it stops right away). Paused time isn't counted, and the time keeps counting even after ‘Restart from the beginning’.",
 "가리키는 사이클이 없어(삭제됐거나 번호가 잘못됨)": "The cycle it points to doesn't exist (deleted or wrong number)",
 "반복 횟수가 잘못돼": "The repeat count is invalid, so",
 "반복 시간이 잘못돼": "The repeat time is invalid, so",
 "반복 방식을 알 수 없어": "The repeat mode is unknown, so",
 "사이클 속성: 정한 시간 동안 반복": "Cycle property: repeat for a set time",
 "사이클 속성: 목록의 항목마다 반복": "Cycle property: repeat for each item in a list",
 "대기 시간이 잘못돼": "The wait time is invalid, so",
 "대기 없음": "No wait",
 "무작위 대기 범위가 잘못돼": "The random wait range is invalid, so",
 "수열 대기 설정이 잘못돼": "The sequence wait setting is invalid, so",
 "실행 후 fx 수식으로 정한 대기": "After running, a wait set by an fx formula",
 "대기 방식을 알 수 없어": "The wait mode is unknown, so",
 "수식(비어 있음)": "Formula (empty)",
 "사이클은 유지됩니다": "The cycle stays",
 "조건은 유지됩니다": "The condition stays",
 "감시 목록에서": "from the watch list",
 "실행 순서에서": "from the run order",
 "문제:": "Problem:",
 "사이클 실행 설정 수정 (반복·대기)": "Edit cycle run settings (repeat/wait)",
 "사이클 실행 설정 수정:": "Edit cycle run settings:",
 "알 수 없는 항목": "Unknown item",
 "알 수 없는 항목이라 실행할 때 건너뜁니다": "Unknown item, so it's skipped when running",
 "실행 순서가 비어 있습니다": "The run order is empty",
 "사이클을 추가하거나, 조건을 기다리는 트리거를 추가하세요.": "Add a cycle, or a trigger that waits for a condition.",
 "백그라운드 감시가 없습니다": "No background watches",
 "매크로를 실행하는 동안 계속 확인할 조건이 있으면 추가하세요.": "Add one when you need to watch for a condition in the background while running.",
 "순서를 변경하지 못했습니다.": "Couldn't change the order.",
 "전체 실행 저장 실패": "Couldn't save the Run plan",
 "항목을 제외하지 못했습니다.": "Couldn't remove the item.",
 "이 트리거를 변경하지 못했습니다.": "Couldn't change this trigger.",
 "0건": "0",
 "비어 있음 (액션 없음)": "Empty (no actions)",
 "찾는 사이클이 없습니다.": "No cycle found.",
 "아직 사이클이 없습니다. 왼쪽 ‘세부 편집’의 사이클 관리 탭에서 먼저 만드세요.": "No cycles yet. Create one first in the Cycles tab under ‘Detailed editing’ on the left.",
 "사이클을 추가하지 못했습니다.": "Couldn't add the cycle.",
 "입력 캡처 실패": "Input capture failed",
 "입력 캡처를 시작하지 못했습니다.": "Couldn't start input capture.",
 "⏳ 끝나면 시작하려던 대기를 취소했습니다.": "⏳ Canceled the queued start.",
 "끝나면 시작하려던 대기를 취소했습니다.": "Canceled the queued start.",
 "AI가 이 PC의 브라우저로 작업하는 중입니다. 그 작업을 종료하고 매크로를 시작할까요?": "AI is working in this PC's browser. End that task and start the macro?",
 "🌐 AI 브라우저 작업 중": "🌐 AI is using the browser",
 "AI 브라우저 작업 중": "AI is using the browser",
 "종료하고 시작": "End and start",
 "AI 브라우저 작업 종료 실패": "Couldn't end the AI browser task",
 "현재 실행을 정지하고 이 매크로를 시작할까요?": "Stop the current run and start this macro?",
 "다른 작업이 실행 중입니다": "Another run is in progress",
 "정지하고 지금 시작": "Stop and start now",
 "다른 방법": "Other options",
 "이전 실행을 정리하는 중입니다. 잠시 뒤 다시 시작하세요.": "The previous run is still stopping. Try again in a moment.",
 "시작하지 못했습니다": "Couldn't start",
 "현재 실행이 끝나면 이 매크로를 시작할까요?": "Start this macro when the current run finishes?",
 "대기하는 동안 ■ 정지를 누르면 취소합니다.": "Press ■ Stop anytime while waiting to cancel.",
 "끝나면 이어서 시작": "Start after it finishes",
 "끝나면 시작": "Start when done",
 "🤖 AI가 변경한 매크로": "🤖 Macro changed by AI",
 "AI가 변경한 매크로": "Macro changed by AI",
 "확인했고 실행": "Confirm and run",
 "실행 안 함": "Don't run",
 "⏳ 현재 실행이 끝나면 시작합니다. 취소하려면 ■ 정지를 누르세요.": "⏳ Queued to start after the current run (press ■ Stop to cancel).",
 "현재 실행이 끝나면 시작합니다. 취소하려면 ■ 정지를 누르세요.": "Queued to start after the current run (press ■ Stop to cancel).",
 "이어서 시작하지 못했습니다": "Couldn't start it next",
 "▶ 앞 실행이 끝나 예약한 매크로를 시작했습니다.": "▶ Previous run finished. Starting now.",
 "🔍 이 값으로 리허설": "🔍 Rehearse with these values",
 "이 값으로 리허설": "Rehearse with these values",
 "▶ 이 값으로 시작": "▶ Start with these values",
 "필수": "Required",
 "리허설에서는 입력하지 않아도 됩니다": "Can be left blank for a rehearsal",
 "숫자를 입력해 주세요": "Enter a number",
 "실행 설정 저장 실패": "Couldn't save run settings",
 "실행 설정을 저장하지 못했습니다.": "Couldn't save the run settings.",
 "알 수 없음": "Unknown",
 "저장할 때 제외해 둡니다. 저장 전까지는 되돌릴 수 있습니다": "Left out when saving. You can undo this until you save",
 "녹화에서 제외": "Leave out of recording",
 "녹화에 다시 포함": "Include in recording again",
 "다시 포함": "Include again",
 "제외": "Leave out",
 "녹화 저장 실패": "Couldn't save the recording",
 "녹화 결과를 저장하지 못했습니다.": "Couldn't save the recording.",
 "녹화 폐기": "Discard recording",
 "모두 버리기": "Discard all",
 "녹화 삭제 실패": "Couldn't delete the recording",
 "녹화 결과를 버리지 못했습니다.": "Couldn't discard the recording.",
 "저장하지 않은 새 매크로": "Unsaved new macro",
 "작업 중이던 매크로가 저장되지 않은 채 종료된 것 같습니다.": "It looks like the macro you were working on closed without being saved.",
 "검사하지 못했습니다.": "Couldn't check.",
 "찾은 실수가 없습니다. 실제로 클릭하지 않고 미리 확인하려면 🔍 리허설을 실행하세요.": "No issues found. Run 🔍 Rehearsal to preview the macro without clicking.",
 "찾은 실수가 없습니다. 실제로 클릭하지 않고 미리 확인하려면 리허설을 실행하세요.": "No issues found. Run Rehearsal to preview the macro without clicking.",
 "시험 실행에 실패했습니다.": "The test run failed.",
 "실행 로그를 저장하지 못했습니다.": "Couldn't save the run log.",
 "💾 실행 로그 저장": "💾 Save run log",
 "실행 로그 저장": "Save run log",
 "💾 실행 로그가 500건을 넘으면 자동으로 저장합니다.": "💾 Automatically saves the run log after 500 entries.",
 "실행 로그가 500건을 넘으면 자동으로 저장합니다.": "Automatically saves the run log after 500 entries.",
 "실행 로그 자동 저장을 껐습니다.": "Turned off run log auto-save.",
 "설정을 저장하지 못했습니다.": "Couldn't save the settings.",
 "액션·사이클·조건·전체 실행 관리·실행 지도 탭은 왼쪽 ‘세부 편집’ 안으로 이동했습니다. 매크로는 이제 홈의 목록에서 보고 수정합니다.": "The Actions, Cycles, Conditions, Run plan and Run map tabs moved under ‘Detailed editing’ on the left. You now view and edit macros in the list on Home.",
 "폴더를 열지 못했습니다.": "Couldn't open the folder.",
 "AI에게 요청하지 않고 바로 수정합니다. 변경될 내용을 먼저 보고 적용하세요.": "Fixes it right away without calling AI. Check the changes first, then apply.",
 "변경될 내용 보기": "Preview changes",
 "추가됨": "Added",
 "삭제됨": "Removed",
 "변경됨": "Changed",
 "전체 실행 순서가 변경됨": "Run order changed",
 "전역 설정 변경됨:": "Global settings changed:",
 "미리 보지 못했습니다.": "Couldn't preview.",
 "현재 매크로에는 맞지 않습니다:": "Doesn't apply to this macro:",
 "변경 요약이 없습니다.": "No change summary available.",
 "이 복구 방법을 매크로에 적용하고 저장합니다. 이전 상태는 🕘 버전에 저장됩니다. 적용 후 🔍 리허설로 확인한 뒤 ▶ 다시 실행하세요.": "Applies and saves this recovery to your macro. The previous version stays in 🕘 Versions. Preview with 🔍 Rehearsal, then click ▶ Run again.",
 "이 복구 방법을 매크로에 적용하고 저장합니다. 이전 상태는 버전에 저장됩니다. 적용 후 리허설로 확인한 뒤 ▶ 다시 실행하세요.": "Applies and saves this recovery to your macro. The previous version stays in Versions. Preview with Rehearsal, then click ▶ Run again.",
 "다음 실행 결과에 따라 이 복구 방법의 기록(성공/실패)이 갱신됩니다. 되돌리려면 🕘 버전을 여세요.": "Your next real run updates this recovery's history (worked/didn't work). Open 🕘 Versions to revert.",
 "다음 실행 결과에 따라 이 복구 방법의 기록(성공/실패)이 갱신됩니다. 되돌리려면 버전을 여세요.": "Your next real run updates this recovery's history (worked/didn't work). Open Versions to revert.",
 "▶ 다시 실행": "▶ Run again",
 "실패 보고서를 열지 못했습니다.": "Couldn't open the failure report.",
 "⚠️ RUNNIVE가 종료되어 어느 액션까지 실행했는지 알 수 없습니다. 화면에서 확인한 뒤 선택하세요.": "⚠️ RUNNIVE closed, so it's unknown which action it reached. Check on screen, then choose.",
 "⚠️ 트리거가 다른 사이클을 실행하는 도중에 정지했습니다. 어디까지 실행됐는지 화면에서 확인한 뒤 선택하세요.": "⚠️ It stopped while a trigger was running another cycle. Check on screen how far it got, then choose.",
 "정지한 액션": "Stopped action",
 "실행되지 않았을 때 선택하세요.": "Choose this if it didn't run.",
 "이미 실행됐을 때 선택하세요. 다음 행부터 시작합니다.": "Choose this if it already ran. Starts from the next row.",
 "이미 실행됐을 때 선택하세요. 이 사이클을 마치고 다음 순서를 실행합니다.": "Choose this if it already ran. Finishes this cycle and runs what comes next.",
 "이 사이클을 처음부터": "This cycle from the start",
 "이 트리거를 처음부터": "This trigger from the start",
 "이 사이클 건너뛰기": "Skip this cycle",
 "이 트리거 건너뛰기": "Skip this trigger",
 "이 사이클의 남은 액션은 실행하지 않습니다.": "The remaining actions of this cycle won't run.",
 "전체 실행 관리의 다음 순서부터 시작합니다.": "Starts from the next item in the run order.",
 "⚠️ 화면에서 실행 결과를 확인한 뒤, '중단 지점부터 이어서 시작할까요?' 창에서 시작 위치를 선택하세요.": "⚠️ Check the result on screen, then choose where to start in the 'Continue from where it stopped?' window.",
 "정지한 액션을 찾지 못해 사이클 화면만 엽니다.": "Couldn't identify the failed action. Opening the Cycles tab instead.",
 "🔐 저장한 보안 키와 원격 알림 주소·봇 토큰은 포함하지 않았습니다. 새 PC에서 다시 추가하세요.": "🔐 Secrets, remote alert addresses and bot tokens aren't included. Enter them again on the new PC.",
 "💼 전체 백업": "💼 Full backup",
 "전체 백업": "Full backup",
 "백업을 만들지 못했습니다.": "Couldn't create the backup.",
 "백업 zip 파일을 선택해 데이터 폴더에 압축을 풉니다. 이미 있는 파일은 덮어쓰지 않습니다. 계속할까요?": "Choose a backup zip file to unpack into the data folder. Existing files are not overwritten. Continue?",
 "파일 선택": "Pick file",
 "설정과 최근 목록은 이 PC에서 변경하지 않은 항목만 백업 값으로 채웠습니다(이 PC에서 변경한 항목은 유지).": "For settings and recent lists, only items not changed on this PC were filled from the backup (your local changes were kept).",
 "꺼서 가져온 것:": "Brought in turned off:",
 "RUNNIVE를 껐다 켜면 예약·AI 작업 목록까지 모두 반영됩니다.": "Restart RUNNIVE to apply everything, including schedules and the AI task list.",
 "복원하지 못했습니다.": "Couldn't restore.",
 "AI 연결(Claude·Codex 설정의 RUNNIVE 항목 포함)을 모두 해제하고 로그인하면 켜기를 끕니다.": "Disconnects all AI connections (including RUNNIVE entries in Claude and Codex settings) and turns off start at sign-in.",
 "AI용 작업 설명서, 원격 알림 주소·봇 토큰, 앱 브라우저 로그인도 삭제합니다. 매크로와 데이터 폴더는 삭제되지 않습니다. 계속할까요?": "Also deletes AI task guides, remote alert URLs and bot tokens, and in-app browser logins. Macros and the data folder remain untouched. Continue?",
 "🧹 RUNNIVE를 삭제하기 전 정리": "🧹 Clean up before removing RUNNIVE",
 "RUNNIVE를 삭제하기 전 정리": "Clean up before removing RUNNIVE",
 "정리하지 못했습니다.": "Couldn't clean up.",
 "데이터 폴더(매크로·버전·저장한 보안 키)는 남아 있습니다:": "The data folder (macros, versions, secrets) is still there:",
 "필요하면 💼 백업을 만든 뒤, 앱을 삭제하고 이 폴더를 직접 삭제하세요.": "If needed, make a 💼 backup first, then uninstall the app and delete this folder yourself.",
 "검사하고 묶는 중": "Checking and packing...",
 "진단 파일을 만들지 못했습니다.": "Couldn't create the diagnostics file.",
 "진단 파일 생성 실패": "Couldn't create diagnostics file",
 "진단 파일 완료": "Diagnostics file ready",
 "진단 파일을 내려받지 못했습니다. 서버 연결을 확인하세요.": "Couldn't download the diagnostics file. Check the server connection.",
 "🔔 원격 알림 저장 안 됨": "🔔 Remote alerts not saved",
 "원격 알림 저장 안 됨": "Remote alerts not saved",
 "원격 알림에서 변경한 내용을 아직 💾 저장하지 않았습니다. 저장할까요?": "You have unsaved remote alert changes. Save before closing?",
 "원격 알림에서 변경한 내용을 아직 저장하지 않았습니다. 저장할까요?": "You have unsaved remote alert changes. Save before closing?",
 "계속 수정": "Keep editing",
 "버리고 닫기": "Discard and close",
 "일지를 읽지 못했습니다.": "Couldn't load the weekly log.",
 "완료되지 않음": "didn't finish",
 "시작 실패": "couldn't start",
 "💡 권장 조치": "💡 Things to try",
 "권장 조치": "Things to try",
 "자주 정지한 위치": "Frequent stops",
 "매크로별": "By macro",
 "주간 일지를 알림으로 전송했습니다.": "Sent the weekly log as an alert.",
 "전송하지 못했습니다.": "Couldn't send it.",
 "매크로:": "Workflow:",
 "녹화 요청 처리 실패": "Couldn't handle the recording request",
 "AI 녹화 준비 중": "Getting ready for AI recording",
 "AI 녹화 요청 거부됨": "AI recording request refused",
 "· 요청:": "· Request:",
 "관리형 브라우저 대상:": "Managed browser target:",
 "허용하면 별도 Edge에서 표시된 대상을 한 번 클릭하거나 입력합니다. 실제 마우스 커서는 움직이지 않습니다.": "If you allow it, it clicks or types once on the shown target in a separate Edge. Your real mouse cursor doesn't move.",
 "허용하면 이 매크로가 실제로 마우스와 키보드를 움직입니다. 내용이 변경되면 다음에 다시 확인합니다. 승인은 설정의 AI 연결에서 언제든 취소할 수 있습니다.": "If you allow it, this macro really moves your mouse and keyboard. If its contents change, you'll be asked again next time. You can withdraw approval anytime under AI connections in Settings.",
 "⚠ 이 매크로는 프로그램을 실행합니다:": "⚠ This macro launches a program:",
 "이 매크로는 프로그램을 실행합니다:": "This macro launches a program:",
 "⚠ 이 매크로는 아래 명령을 실행합니다:": "⚠ This macro runs the commands below:",
 "⚠ 이 매크로는 아래 프로그램을 실행합니다:": "⚠ This macro launches the programs below:",
 "이 매크로는 아래 명령을 실행합니다:": "This macro runs the commands below:",
 "⚠ 이 매크로는 아래 파일·폴더를 변경합니다:": "⚠ This macro changes the files/folders below:",
 "이 매크로는 아래 파일·폴더를 변경합니다:": "This macro changes the files/folders below:",
 "🔐 이 매크로는 저장한 보안 키를 사용합니다(값은 보이지 않음):": "🔐 This macro uses saved secrets (values aren't shown):",
 "이 매크로는 저장한 보안 키를 사용합니다(값은 보이지 않음):": "This macro uses saved secrets (values aren't shown):",
 "비밀:": "secret:",
 "🌐 웹페이지에서 이렇게 합니다:": "🌐 On web pages it does this:",
 "웹페이지에서 이렇게 합니다:": "On web pages it does this:",
 "⚠ 웹페이지 안에서 아래 스크립트를 실행합니다:": "⚠ It runs the script below inside a web page:",
 "웹페이지 안에서 아래 스크립트를 실행합니다:": "It runs the script below inside a web page:",
 "📤 이 PC 밖(디스코드·텔레그램)으로 알림을 전송합니다:": "📤 It sends alerts outside this PC (Discord/Telegram):",
 "이 PC 밖(디스코드·텔레그램)으로 알림을 전송합니다:": "It sends alerts outside this PC (Discord/Telegram):",
 "⚠ 아래 프로그램을 강제로 끕니다(저장 안 한 내용이 사라질 수 있음):": "⚠ It force-quits the programs below (unsaved work may be lost):",
 "아래 프로그램을 강제로 끕니다(저장 안 한 내용이 사라질 수 있음):": "It force-quits the programs below (unsaved work may be lost):",
 "🔒 입력값이 들어가는 위험한 위치(값이 변경되면 다시 확인합니다):": "🔒 Risky spots where input values go (you'll be asked again if the values change):",
 "입력값이 들어가는 위험한 위치(값이 변경되면 다시 확인합니다):": "Risky spots where input values go (you'll be asked again if the values change):",
 "이번 실행에 입력하는 값:": "Values for this run:",
 "이번 실행에 AI가 입력하는 값:": "Values the AI puts in for this run:",
 "명령줄에서 같은 내용·같은 값으로 다시 실행하면 확인하지 않습니다. 값이 변경되면 다시 확인합니다.": "If it's run again from the command line with the same contents and values, it won't ask. If the values change, it asks again.",
 "같은 값으로 다시 실행하면 확인하지 않습니다. 프로그램·파일 경로 같은 위치에 들어가는 값이라, 값이 변경되면 다시 확인합니다.": "If it's run again with the same values, it won't ask. These values go into places like program or file paths, so it asks again if they change.",
 "이 승인은 위 값 그대로의 실행 한 번에만 유효합니다. 값이 변경되면 다시 확인합니다.": "This approval only covers one run with exactly the values above. If the values change, it asks again.",
 "한 번 승인하면 다음 실행에서 다른 값을 입력해도 다시 확인하지 않습니다.": "Once you approve, it won't ask again on later runs even with different values.",
 "✏️ 변경": "✏️ Changed",
 "실행 순서가 변경됩니다": "The run order changes",
 "⚙️ 매크로 설정": "⚙️ Macro settings",
 "매크로 설정": "Macro settings",
 "⚠ 확인할 것": "⚠ To check",
 "확인할 것": "To check",
 "변경된 뒤": "After the change",
 "그래도 저장": "Save anyway",
 "▶ 승인 전에 한 번 실행해 보기": "▶ Try it once before approving",
 "승인 전 시험 실행에서도 이 액션들은 실제로 일어납니다(되돌릴 수 없는 일이면 실행해 보지 마세요).": "These actions really happen even in a test run before approval (don't try it if they can't be undone).",
 "그래도 실행해 보기": "Try it anyway",
 "승인 전 시험 실행을 시작하지 못했습니다": "Couldn't start the test run before approval",
 "확인 전": "Not checked",
 "아직 실제로 실행해서 확인한 기록이 없습니다": "No record yet of actually running it to check",
 "실제로 실행해 본 기록": "Real run history",
 "현재 버전": "Current version",
 "기록을 읽지 못했습니다": "Couldn't read the history",
 "저장한 뒤 실제로 실행해 결과 조건을 통과하면 '확인됨'이 됩니다.": "Once saved and actually run, it becomes 'Verified' if it passes the result conditions.",
 "변경될 버전": "New version",
 "결과 조건:": "Result conditions:",
 "이 매크로에는 결과 조건이 없어 '끝까지만'까지만 알 수 있습니다.": "This macro has no result conditions, so all it can tell is 'Ran to end'.",
 "다시 실행해 보기": "Try again",
 "승인 전에 한 번 실행해 보기": "Try it once before approving",
 "실행되는 동안 RUNNIVE 창은 내려가고 끝나면 다시 올라오며, F10으로 정지할 수 있습니다. 통과하면 저장했을 때 바로 '확인됨'이 됩니다.": "The RUNNIVE window goes down while it runs and comes back when it ends; F10 stops it. If it passes, it's 'Verified' as soon as you save.",
 "확인됨": "Verified",
 "끝까지만": "Ran to end",
 "실행 중에 정지해 결과를 확인하지 못했습니다": "Stopped while trying it — the result is unknown",
 "방금 끝까지 실행됐지만 결과 조건을 확인하지 못했습니다": "Just ran to the end, but the result conditions couldn't be checked",
 "방금 끝까지 실행됐지만 결과 조건이 없어 성공인지는 모릅니다": "Just ran to the end, but with no result conditions it's unknown whether it succeeded",
 "방금 실제 실행이 실패로 정지했습니다": "The real run just now stopped with a failure",
 "승인하면 이 연결은 앞으로 화면을 볼 수 있습니다.": "If you allow it, this connection can see the screen from now on.",
 "영역을 정하지 않으면 맨 앞 창만 AI에게 전송합니다(⚙️ 설정 → AI 연결에서 변경하거나 권한을 끌 수 있습니다).": "If no area is set, it only shows the front window (you can change this or turn the permission off in ⚙️ Settings → AI connections).",
 "볼 때마다 상태 바에 \"👁 연결된 AI가 화면을 봤습니다\"가 표시됩니다.": "Each time it looks, the status bar shows \"👁 Connected AI looked at the screen\".",
 "🖼 AI가 화면을 보려고 합니다": "🖼 AI wants to see the screen",
 "AI가 화면을 보려고 합니다": "AI wants to see the screen",
 "승인": "Allow",
 "화면 권한 처리 실패": "Couldn't handle the screen permission",
 "AI 화면 범위 변경 실패": "Couldn't change the AI screen area",
 "AI 저장 승인 처리 실패": "Couldn't handle the AI save approval",
 "AI가 요청한 저장을 승인해 저장했습니다": "Approved and saved the save requested by AI",
 "저장하지 못했습니다:": "Couldn't save:",
 "AI가 요청한 저장을 거절했습니다": "Declined the save requested by AI",
 "AI 도구 범위 변경 실패": "Couldn't change the AI tool set",
 "🧰 AI에게 핵심 도구만 표시합니다": "🧰 AI sees only the core tools",
 "AI에게 핵심 도구만 표시합니다": "AI sees only the core tools",
 "🧰 AI에게 모든 도구를 표시합니다": "🧰 AI sees all tools",
 "AI에게 모든 도구를 표시합니다": "AI sees all tools",
 "진행 중이던 답변이나 작업은 정지합니다.": "Any answer or task in progress will stop.",
 "🔄 지금 다시 시작": "🔄 Restart now",
 "지금 다시 시작": "Restart now",
 "AI 저장 방식 변경 실패": "Couldn't change how AI saves",
 "실행 승인 처리 실패": "Couldn't handle the run approval",
 "AI 매크로 실행을 허용했습니다 (AI가 다시 시도합니다)": "Allowed the AI to run the macro (the AI will try again)",
 "AI 매크로 실행 요청을 거부했습니다": "Declined the AI's macro run request",
 "기록 중": "Recording",
 "새 기록": "New",
 "확인함": "Checked",
 "열 수 없음": "Can't open",
 "원본 대화가 삭제됨": "Original conversation deleted",
 "클라우드에만 있음": "Only in the cloud",
 "새 기록 형식": "New record format",
 "읽을 권한 없음": "No permission to read",
 "읽을 수 없음": "Can't read",
 "꺼져 있음": "Off",
 "꺼져 있음 ·": "Off ·",
 "곧 검색을 시작합니다": "Starting the search soon",
 "· 찾다가 문제가 생겼습니다(다음에 다시 시도)": "· a problem came up while searching (will try again next time)",
 "읽는 폴더:": "Folders read:",
 "(없음)": "(none)",
 "기록 검색을 켜지 못했습니다": "Couldn't turn on search",
 "AI 작업 기록 검색을 시작했습니다. 원본 대화는 변경하지 않습니다.": "Started looking for AI task records. Original conversations aren't changed.",
 "설정을 변경하지 못했습니다": "Couldn't change the setting",
 "검색 설정을 변경했습니다.": "Search settings changed.",
 "검색을 끕니다. 지금까지 만든 목록도 삭제할까요?": "Turn off search. Delete the list made so far too?",
 "· 삭제: 목록 파일을 휴지통으로 이동합니다(원본 대화는 그대로).": "· Delete: sends the list file to the Recycle Bin (original conversations stay).",
 "· 취소: 목록은 남겨 두고 찾기만 끕니다.": "· Cancel: keeps the list and only turns off search.",
 "목록도 삭제": "Delete the list too",
 "검색만 끄기": "Only turn off search",
 "기록 검색을 끄지 못했습니다": "Couldn't turn off search",
 "검색을 껐고 목록을 휴지통으로 이동했습니다.": "Turned off search and sent the list to the Recycle Bin.",
 "기록 검색을 껐습니다.": "Turned off search.",
 "새로 고침하지 못했습니다": "Couldn't search again",
 "RUNNIVE 쪽에서 삭제한 기록을 모두 복원합니다. 원본을 처음부터 다시 읽으므로 시간이 걸릴 수 있습니다.": "Brings back every record deleted on the RUNNIVE side. It rereads the originals from the start, so it may take a while.",
 "복원하지 못했습니다": "Couldn't restore",
 "이전": "Earlier",
 "오늘": "Today",
 "어제": "Yesterday",
 "조건에 맞는 기록이 없습니다.": "No records match.",
 "아직 찾은 기록이 없습니다. AI가 화면을 조작한 대화가 생기면 여기에 나타납니다.": "No records found yet. Conversations where AI operated the screen show up here.",
 "· 관찰만": "· observe only",
 "· 숨김": "· hidden",
 "숨긴 기록 표시 안 함": "Hide hidden records",
 "숨긴 기록도 보기": "Show hidden records too",
 "관찰만 한 기록 숨기기": "Hide observe-only records",
 "명령·파일 작업만 있는 기록 숨기기": "Hide command and file records",
 "한계": "Limits",
 "Antigravity는 일부 동작(특히 파일에 쓴 내용)을 기록에 저장하지 않습니다. 내용이 저장되지 않은 동작은 다시 실행할 수 없습니다. 작업 내역 보기에서 개수를 확인하세요.": "Antigravity doesn't record what some actions did (especially what it wrote to files). Those actions can't be redone, and View as tasks shows how many there are.",
 "Antigravity가 내용을 기록에 저장하지 않았습니다(Antigravity의 한계). 이 작업은 매크로에 포함되지 않습니다. 직접 하거나 AI에게 다시 요청하세요.": "Antigravity didn't record what they did (an Antigravity limit). They aren't added to the macro, so do them yourself or ask the AI again.",
 "기록의 형식을 읽지 못했습니다. 이 작업은 매크로에 포함되지 않습니다.": "RUNNIVE couldn't read their record. They aren't added to the macro.",
 "기록을 열지 못했습니다.": "Couldn't open the record.",
 "데스크톱": "Desktop",
 "방금 기록됨": "Just recorded",
 "결과를 기다리는 호출이 있음": "A call is waiting for a result",
 "2분 이상 새 기록 없음": "Quiet for over 2 minutes",
 "사용자가 지정한 이름": "Name I gave it",
 "AI 앱의 대화 제목": "AI app's conversation title",
 "첫 요청 첫 줄": "First line of the first request",
 "자동 요약": "Auto summary",
 "원본": "Original",
 "사본(분기된 대화)": "Copy (forked conversation)",
 "있음": "Yes",
 "작업 내역 보기": "View task history",
 "이름 변경": "Rename",
 "원본 위치 열기": "Open original location",
 "RUNNIVE에서 삭제": "Remove from RUNNIVE",
 "기록 정보": "Record info",
 "상태": "Status",
 "제목 출처": "Title source",
 "(제목은 저장하지 않고 볼 때마다 원본에서 읽습니다)": "(Titles aren't saved; they're read from the original each time)",
 "원본 파일": "Original file",
 "원본을 읽을 수 없습니다": "Can't read the original",
 "다시 표시": "Show again",
 "숨기기": "Hide",
 "끝난 것으로 보임": "Looks finished",
 "다시 이어서 기록 중": "Recording again",
 "하위 작업(다른 대화가 실행한 작업)": "Subtask (started by another conversation)",
 "조작": "Actions",
 "화면을 보기만 했고 변경하는 동작은 없었습니다": "It only looked at the screen; nothing was changed",
 "기록 이름 변경": "Rename record",
 "입력하지 않으면 자동 제목을 사용합니다.": "Leave empty to go back to the automatic title.",
 "이름을 변경하지 못했습니다": "Couldn't rename",
 "변경하지 못했습니다": "Couldn't change it",
 "목록에서 숨겼습니다. \"숨긴 기록도 보기\"로 다시 볼 수 있습니다.": "Hidden from the list. You can see it again with \"Show hidden records too\".",
 "다시 표시했습니다.": "Shown again.",
 "원본 파일이 없습니다(삭제됐거나 이동함).": "The original file is missing (deleted or moved).",
 "원본 위치를 열지 못했습니다": "Couldn't open the original location",
 "이 기록을 RUNNIVE 목록에서 삭제합니다. 원본 대화는 그대로 남고, 다음에 찾을 때도 다시 나타나지 않습니다.": "Removes this record from the RUNNIVE list. The original conversation stays, and it won't come back in later searches.",
 "(⚙ 검색 설정 → 삭제한 기록 복원으로 복원할 수 있습니다)": "(You can undo this with ⚙ Search settings → Restore deleted records)",
 "( 검색 설정 → 삭제한 기록 복원으로 복원할 수 있습니다)": "(You can undo this with Search settings → Restore deleted records)",
 "삭제하지 못했습니다": "Couldn't delete",
 "✓ 완료": "✓ Done",
 "완료": "Done",
 "확인 없음": "Not checked",
 "중단": "Stopped",
 "살펴보기": "Look around",
 "다시 하기 전 시도": "Attempt before retrying",
 "화면 보기": "View screen",
 "대기": "Wait",
 "RUNNIVE 밖": "Outside RUNNIVE",
 "사용자?": "Person?",
 "준비·스크립트": "Setup/script",
 "요청에 있던 값": "Value from the request",
 "앞 화면·결과에서 읽은 값": "Value read from an earlier screen or result",
 "AI가 정한 값": "Value chosen by AI",
 "비밀처럼 보이는 값 - 표시하지 않습니다": "Looks like a secret — not shown",
 "값을 알 수 없음(코드의 식으로 입력)": "Unknown value (typed via an expression in code)",
 "원본 동작이 없음": "No original action at that spot",
 "요청 경계는 병합할 수 없음": "Can't merge across request boundaries",
 "기록을 읽고 작업으로 분리하는 중": "Reading the record and splitting it into tasks…",
 "기록을 열지 못했습니다": "Couldn't open the record",
 "작업을 열지 못했습니다.": "Couldn't open the task.",
 "화면 조작": "Screen actions",
 "접힌 단계": "collapsed steps",
 "RUNNIVE 밖 단계": "steps outside RUNNIVE",
 "되돌릴 수 없을 수 있음": "may not be reversible",
 "● 기록 중 - 이 시점까지만 분리했습니다. 끝나면 ↻ 다시 분석을 누르세요.": "● Recording — split only up to this point. Press ↻ Re-analyze when it ends.",
 "새 내용이 있습니다 ·": "There's new content ·",
 "다시 분석": "Re-analyze",
 "기록이 너무 커서 앞부분만 읽었습니다. 잠시 뒤 새로 고침이 끝나면 다시 분석하세요.": "The record is too large, so only the first part was read. Re-analyze after the search finishes in a moment.",
 "· 사용자가 중단": "· stopped by user",
 "이 작업을 위 작업과 병합합니다": "Merge this task into the one above",
 "⤓ 위 작업과 병합": "⤓ Merge with task above",
 "원본을 다시 읽어 분리합니다": "Rereads the original and splits it",
 "↻ 다시 분석": "↻ Re-analyze",
 "마지막 편집을 되돌립니다": "Undoes the last edit",
 "↶ 실행 취소": "↶ Undo",
 "분리할 화면 조작이 없습니다.": "No screen actions to split.",
 "단계를 선택하면 그 앞뒤 화면이 여기에 보입니다. 이미지는 원본에서 그때 읽고 저장하지 않습니다.": "Pick a step to see the screens before and after it here. Pictures are read from the original at that moment and not saved.",
 "반복 ×": "Repeat ×",
 "이 작업 중 사용자가 무언가 했을 수 있습니다": "A person may have done something during this task",
 "셸·파일 같은 RUNNIVE 밖 단계가 있습니다": "There are steps outside RUNNIVE, like shell or file actions",
 "전송·삭제·결제처럼 되돌릴 수 없을 수 있는 동작이 있습니다": "There are actions that may not be reversible, like sending, deleting or paying",
 "되돌릴 수 없음": "Can't be undone",
 "다른 기록(다른 날·다른 대화)에서도 AI에게 비슷한 작업을 요청했습니다. 실행 단위로 만들면 다음부터 AI 없이 할 수 있습니다": "You asked AI to do something similar in other records (other days, other conversations). Make it into a run unit and next time it works without AI",
 "AI 계획 항목": "AI plan item",
 "AI 동작 설명": "AI action description",
 "동작 형태": "Action shape",
 "단계를 불러오는 중": "Loading steps…",
 "작업 이름 변경": "Rename task",
 "실행 단위로 만들기": "Make into a run unit",
 "이 작업으로 이미 만들었습니다. 다시 만들면 새 사이클이 됩니다": "Already made from this task. Making it again creates a new cycle",
 "이미 만듦": "Already made",
 "분리": "Split",
 "분리": "Split",
 "오류": "Error",
 "화면 그대로": "Screen unchanged",
 "값 알 수 없음": "Value unknown",
 "접힌 단계 숨기기": "Hide collapsed steps",
 "단계를 누르고 Shift+클릭하면 범위만 선택할 수 있습니다.": "Click a step, then Shift+click to select a range.",
 "편집하지 못했습니다": "Couldn't edit",
 "입력하지 않으면 자동 이름을 사용합니다. 이 이름은 저장됩니다.": "Leave empty to go back to the automatic name. This name is saved.",
 "화면이 변경됨": "Screen changed",
 "화면이 그대로": "Screen unchanged",
 "기록에는 없는 일입니다. 고정하기 전에 이 위치에서 사용자가 무엇을 했는지 확인하세요.": "This isn't in the record. Before locking it in, check what the person did at this spot.",
 "자": "chars",
 "값 보기": "Show value",
 "성공": "Success",
 "결과 알 수 없음": "Result unknown",
 "· 이미지": "· picture",
 "앞 화면": "Before",
 "뒤 화면": "After",
 "이 단계 앞뒤에는 화면 이미지가 없습니다.": "No screen pictures before or after this step.",
 "값을 표시하지 못했습니다.": "Couldn't show the value.",
 "✓ 확정": "✓ Confirmed",
 "확정": "Confirmed",
 "⚠ 검토": "⚠ Review",
 "검토": "Review",
 "✕ 변환 불가": "✕ Can't convert",
 "변환 불가": "Can't convert",
 "제외함": "Left out",
 "창 안 좌표": "Window coordinates",
 "화면 좌표": "Screen coordinates",
 "웹 대상": "Web target",
 "커서 칸에 입력": "Type at cursor",
 "키": "Key",
 "현재 위치에서 스크롤": "Scroll in place",
 "끌기": "Drag",
 "프로그램 켜기": "Launch program",
 "페이지 열기": "Open page",
 "명령·파일 그대로": "Commands and files as is",
 "내용 보고 사용…": "Review and use…",
 "AI가 한 일입니다. 아래 내용이 그대로 매크로에 저장됩니다.": "This is what the AI did. Everything below is saved in the macro as is.",
 "삭제하거나 전송하는 일이 있는지 반드시 보세요. 리허설에서는 실행되지 않습니다.": "Check for anything that deletes or sends. It doesn't run in rehearsals.",
 "명령·파일 그대로 사용": "Use commands and files as is",
 "이대로 사용": "Use as is",
 "수정할 파일:": "File to edit:",
 "새 텍스트 (비우면 삭제함):": "New text (empty deletes it):",
 "AI가 실행한 명령을 같은 셸로 다시 실행합니다.": "Runs the AI's command again in the same shell.",
 "AI가 수정한 파일을 똑같이 다시 수정합니다.": "Makes the AI's file edit again.",
 "AI가 실행한 명령과 수정한 파일 내용을 표시합니다. 확인하면 그대로 다시 하는 단계가 됩니다.": "Shows the commands the AI ran and the files it edited. Once you confirm, they become steps that do the same again.",
 "사용자 확인": "Person check",
 "앱 화면 요소": "App screen element",
 "앱 입력란에 값 입력": "Fill app field",
 "변환을 분석하는 중": "Analyzing the conversion…",
 "처리하지 못했습니다": "Couldn't process it",
 "단계": "Step",
 "화면 값": "Screen value",
 "창 보정 ·": "Window calibration ·",
 "맞춤": "Matched",
 "추정": "Guess",
 "다시 측정": "Measure again",
 "이 창으로 보정": "Calibrate to this window",
 "창 제목 저장": "Save window title",
 "창": "Window",
 "(수정함)": "(edited)",
 "변환 안 함 · 페이지 스크립트": "Not carried over · page script",
 "변환 안 함 ·": "Not carried over ·",
 "참고 사항": "Notes",
 "← 작업 목록": "← Task list",
 "남은 결정": "decisions left",
 "다음 ▸": "Next ▸",
 "결정 완료": "All decided",
 "현재 할 수 없습니다:": "Can't do this now:",
 "저장…": "Save…",
 "🔎 화면 값?": "🔎 Screen value?",
 "화면 값?": "Screen value?",
 "💡 참고": "💡 Note",
 "참고": "Note",
 "그대로": "As is",
 "고정 동작": "Fixed action",
 "실행 경로": "Program path",
 "시작 주소": "Start URL",
 "앞 페이지에서 이어서": "Continue from the previous page",
 "결과 확인": "Check result",
 "고정값": "Fixed value",
 "실행 입력": "Run input",
 "그대로 사용": "Use as is",
 "실행 경로…": "Program path…",
 "시작 주소…": "Start URL…",
 "AI 판단…": "AI decision…",
 "사용자 확인…": "Person check…",
 "사용자 확인 추가": "Add person check",
 "대화 상자 제목…": "Dialog title…",
 "결과 파일 확인…": "Check result file…",
 "실행 취소": "Undo",
 "그대로 사용이나 제외": "Use as is, or leave out",
 "제외, 또는 실행 경로·시작 주소 같은 다른 방법": "Leave out, or another way such as a program path or start URL",
 "고정 동작·AI 판단·사용자 확인 가운데 하나": "One of fixed action, AI decision or person check",
 "실행 입력이나 고정값": "A run input or a fixed value",
 "고정값·실행 입력·AI 판단·사용자 확인 가운데 하나": "One of fixed value, run input, AI decision or person check",
 "제외, 또는 사용자 확인 추가": "Leave out, or add a person check",
 "처음에 열 주소를 입력하거나, 열린 매크로에 추가하려면 ‘앞 페이지에서 이어서’를 선택하세요": "A start URL to open first, or continue from the previous page if it goes into the open macro",
 "되돌리기 어려움": "Hard to undo",
 "선택할 것:": "To choose:",
 "결정 필요": "Decision needed",
 "선택함 ·": "Chosen ·",
 "예: 선택한_주문": "e.g. chosen_order",
 "한 줄에 하나": "One per line",
 "질문": "Question",
 "답": "Answer",
 "예/아니오": "Yes/No",
 "후보 선택": "Pick from options",
 "저장할 변수": "Variable to store it in",
 "후보": "Options",
 "예: 로그인을 마쳤나요?": "e.g. Have you finished signing in?",
 "예: 이 주문을 처리할까요?": "e.g. Should I process this order?",
 "질문할 곳": "Ask",
 "Codex(창 없이)": "Codex (no window)",
 "Claude Code(창 없이)": "Claude Code (no window)",
 "Claude Code → Codex(창 없이)": "Claude Code → Codex (no window)",
 "Codex → Claude Code(창 없이)": "Codex → Claude Code (no window)",
 "저장할 값": "Value to save",
 "입력 이름": "Input name",
 "비밀 입력": "Secret input",
 "받는 방식": "How it's received",
 "실행 때 입력": "Entered at run time",
 "값 저장": "Saved value",
 "입력값": "Input value",
 "준비 중": "Getting ready",
 "질문에 답해 주세요": "Please answer the question",
 "✓ 리허설 완료": "✓ Rehearsal finished",
 "리허설 완료": "Rehearsal finished",
 "리허설이 정지했습니다": "The rehearsal stopped",
 "리허설용 답": "Answer for the rehearsal",
 "어디에": "Where",
 "현재 열린 매크로": "Currently open macro",
 "새 매크로 파일": "New macro file",
 "무엇으로": "As what",
 "(저장하지 않은 매크로)": "(unsaved macro)",
 "- 열린 매크로 없음": "- no macro open",
 "앞 단계 페이지에서 이어서를 선택한 작업은 열린 매크로에만 추가합니다": "Tasks set to continue from the previous page only go into the open macro",
 "새 파일은 사이클로 만듭니다.": "A new file is made as cycles.",
 "같은 이름 파일이 있습니다 - 다른 이름을 사용하세요": "A file with the same name exists — use another name",
 "(필수)": "(required)",
 "순서 끝에 추가": "Add to the end of the order",
 "(비밀)": "(secret)",
 "실행 입력:": "Run input:",
 "리허설 안 함": "No rehearsal",
 "이 위치에서 사용자가 직접 할 작업을 완료했나요?": "Has the person finished what they need to do here?",
 "실행 경로 지정": "Set program path",
 "시작 주소 지정": "Set start URL",
 "프로그램 경로": "Program path",
 "주소(http/https)": "URL (http/https)",
 "지정": "Set",
 "기록에는 앱 이름만 있고 실행 경로가 없습니다. 이 경로의 프로그램을 실행하는 단계가 됩니다.": "The record only has the app name, not its path. This becomes a step that runs the program at this path.",
 "RUNNIVE 브라우저는 빈 페이지에서 시작합니다. 이 단계 앞에서 이 주소를 먼저 엽니다.": "The RUNNIVE browser starts on a blank page. It opens this URL first, before this step.",
 "대화 상자 제목 지정": "Set dialog title",
 "결과 파일 확인": "Check result file",
 "대화 상자 창 제목": "Dialog window title",
 "생겨야 하는 파일 경로": "Path of the file that should appear",
 "C:\\폴더\\결과.txt": "C:\\Folder\\result.txt",
 "재생할 때 이 제목의 창을 찾아 창 안을 클릭합니다. 먼저 앱 창을 보정하세요.": "On replay, it finds the window with this title and clicks inside it. Calibrate the app window first.",
 "이 동작 뒤 5초 안에 파일이 없으면 매크로를 실패로 정지합니다.": "If the file isn't there within 5 seconds after this action, the macro stops with a failure.",
 "명령을 읽지 못했습니다": "Couldn't read the command",
 "파일을 삭제하거나 전송하는 명령인지 반드시 확인하세요. 리허설에서는 실행되지 않습니다.": "Make sure it isn't a command that deletes or sends files. It doesn't run during a rehearsal.",
 "창 제목을 읽지 못했습니다": "Couldn't read the window title",
 "저장될 창 제목": "Window title to save",
 "창 제목(일부만 있어도 찾습니다)": "Window title (a part is enough to find it)",
 "실행할 때 이 텍스트가 포함된 창을 찾습니다. 문서 이름처럼 변경되는 부분은 삭제하세요. 입력하지 않으면 기록의 제목을 사용합니다.": "At run time it looks for a window whose title contains this text. Delete parts that change, like a document name. Leave empty to go back to the title in the record.",
 "리허설을 시작하지 못했습니다": "Couldn't start the rehearsal",
 "답하지 못했습니다": "Couldn't answer",
 "저장 내용을 만들지 못했습니다": "Couldn't prepare what to save",
 "만들지 못했습니다": "Couldn't create it",
 "· 사용자에게": "· to a person",
 "· AI에게만": "· to AI only",
 "· Claude Code(창 없이)": "· Claude Code (no window)",
 "· Codex(창 없이)": "· Codex (no window)",
 "· PC 안 AI": "· on-PC AI",
 "숫자를 입력해 주세요.": "Enter a number.",
 "판단 답 전달 실패": "Couldn't send the decision answer",
 "화면 판단 처리 실패": "Couldn't handle the screen decision",
 "방금": "Just now",
 "등록이 사라짐 · 다시 연결하세요": "Registration is gone · connect again",
 "설정 오류": "Settings error",
 "AI가 RUNNIVE 도구를 인식하지 못했습니다 · AI 앱에서 확인하세요": "The AI can't see the RUNNIVE tools · check in the AI app",
 "이전 버전의 RUNNIVE 연결 ·": "Old RUNNIVE connection ·",
 "AI 앱이 꺼져 있습니다 · 마지막 연결": "The AI app is closed · last connected",
 "AI 앱이 꺼져 있습니다": "The AI app is closed",
 "사용 가능 · 마지막 사용": "Ready · last used",
 "사용 가능 · 아직 사용한 적 없음": "Ready · never used yet",
 "연결 확인 안 됨 · AI 앱에서 RUNNIVE 도구가 보이는지 확인하세요": "Connection not confirmed · check that the RUNNIVE tools show up in the AI app",
 "Codex 앱을 켜거나 터미널의 codex를 다시 실행하세요": "Open the Codex app, or run codex again in the terminal",
 "Claude Code를 새로 시작하세요(터미널은 claude를 다시 실행)": "Start Claude Code fresh (in a terminal, run claude again)",
 "AI 앱을 완전히 껐다 다시 켜세요": "Fully close the AI app and open it again",
 "연결하면 체크된 권한으로 시작합니다(🖼 화면 확인은 AI가 처음 화면을 보려 할 때 확인하고 켭니다). 미리 변경해 두면 바로 저장되고 연결할 때 그대로 사용합니다.": "When connected, it starts with the checked permissions (🖼 Screen view is asked and turned on the first time the AI tries to see the screen). Changes made ahead of time are saved right away and used when it connects.",
 "연결하면 체크된 권한으로 시작합니다( 화면 확인은 AI가 처음 화면을 보려 할 때 확인하고 켭니다). 미리 변경해 두면 바로 저장되고 연결할 때 그대로 사용합니다.": "When connected, it starts with the checked permissions ( Screen view is asked and turned on the first time the AI tries to see the screen). Changes made ahead of time are saved right away and used when it connects.",
 "연결된 모든 AI 앱의 연결을 즉시 해제합니다. 실행 중인 매크로, AI가 요청한 녹화(녹화한 내용은 삭제), AI 브라우저 작업도 함께 종료합니다. AI 앱은 다시 연결해야 사용할 수 있습니다.": "Disconnects all connected AI apps immediately. Any running macro, AI-requested recording (what it recorded is discarded), or AI browser task also ends. AI apps must be reconnected before use.",
 "• 이미 승인한 매크로 목록은 유지됩니다. 삭제하려면 아래 '승인한 매크로 실행'에서 철회하세요.": "• Your approved macro list stays. To remove items, revoke them under 'Approved macro runs' below.",
 "• 이 PC에서 명령줄로 RUNNIVE를 직접 실행하는 방법은 차단되지 않습니다 - 그 AI 앱도 꺼 주세요.": "• Calling RUNNIVE directly from the command line on this PC isn't blocked — close those AI apps too.",
 "모든 AI 연결 해제": "Disconnect all AI",
 "연결 차단 실패": "Couldn't block connections",
 "(연결 키는 폐기됐으므로 접속은 이미 차단됐습니다):": "(the connection keys were revoked, so access is already blocked):",
 "실행 중이던 매크로도 정지했습니다.": "The running macro was stopped too.",
 "AI가 요청한 녹화를 버렸습니다.": "Discarded the AI-requested recording.",
 "AI 브라우저 작업을 종료했습니다.": "Ended the AI browser task.",
 "끊을 연결이 없었습니다.": "There were no connections to disconnect.",
 "철회": "Withdraw",
 "⚠ 명령 실행:": "⚠ Runs command:",
 "명령 실행:": "Runs command:",
 "성공 확인 완료": "Success confirmed",
 "성공 조건 미충족": "Success condition not met",
 "검증 불가": "Can't verify",
 "정지됨": "Stopped",
 "AI 활동 기록을 불러오지 못했습니다.": "Couldn't load the AI activity log.",
 "AI 앱에 등록하면 해당 작업을 요청받을 때 화면을 다시 조작하지 않고 RUNNIVE 작업을 실행합니다. 등록할 앱:": "When shared with an AI app, it calls the RUNNIVE task directly instead of operating the screen again when asked. Apps to share with:",
 "이 PC에서 찾지 못했습니다": "Not found on this PC",
 "남은 설명서 삭제": "Delete leftover guides",
 "알려 둘 AI 앱(Claude Code·Codex)을 위에서 선택해 주세요.": "Pick the AI apps to tell (Claude Code, Codex) above.",
 "설명서를 만들지 못했습니다": "Couldn't create the guide",
 "아래 설명서를 선택한 AI 앱의 설명서 폴더에 저장합니다. AI는 이 설명을 읽고 작업을 언제, 어떻게 실행할지 판단합니다(작업의 액션 내용은 포함되지 않습니다).": "Saves the guide below to the selected AI apps' guide folders. The AI reads it to know when and how to call this task (action details are not included).",
 "AI 앱에 등록": "Tell AI apps",
 "등록": "Tell them",
 "등록하지 못했습니다": "Couldn't tell them",
 "등록했습니다. AI 앱을 다시 시작하면 반영됩니다.": "Shared. Restart your AI app to apply.",
 "이 작업의 설명서를 Claude Code·Codex 설명서 폴더에서 삭제합니다(휴지통으로 이동). RUNNIVE 작업은 삭제되지 않습니다.": "Moves this task's guide from the Claude Code and Codex guide folders to the Recycle Bin. The RUNNIVE task itself stays untouched.",
 "알림 삭제": "Remove notice",
 "💬 말로 수정": "💬 Edit with words",
 "말로 수정": "Edit with words",
 "수정할 작업:": "Task to edit:",
 "예: 마지막에 완료 알림을 표시해 줘 / 대기하는 시간을 10초로 늘려 줘": "e.g. Show a done alert at the end / Make the wait 10 seconds",
 "⚙️ 설정 → AI 연결 → 창 없이 질문에서 Claude Code·Codex·PC 안 AI 중 하나를 먼저 켜 주세요.": "Turn on Claude Code, Codex, or an on-device AI first in ⚙️ Settings → AI connections → Ask without a window.",
 "설정 → AI 연결 → 창 없이 질문에서 Claude Code·Codex·PC 안 AI 중 하나를 먼저 켜 주세요.": "Turn on Claude Code, Codex, or an on-device AI first in Settings → AI connections → Ask without a window.",
 "무엇을 하는 작업인지 입력해 주세요.": "Describe what the task does.",
 "작업을 수정하려면 저장한 보안 키를 제외한 작업 내용 전체(입력할 텍스트 포함)와 입력한 내용이 선택한 AI 회사로 전송됩니다. 화면은 전송하지 않습니다.": "To edit this task, its full contents (including typed text, excluding secrets) and your instructions are sent to the selected AI provider. No screenshots are sent.",
 "전송": "Send",
 "만드는 중 1~3분 걸릴 수 있습니다": "Working on it… this can take 1–3 minutes",
 "만들기를 취소했습니다.": "Canceled.",
 "초안을 만들지 못했습니다": "Couldn't create a draft",
 "Edge 창을 여는 중": "Opening Edge window…",
 "창을 열지 못했습니다.": "Couldn't open the window.",
 "열린 Edge 창에서 로그인한 뒤 창을 닫으세요. 로그인은 다음 실행부터 유지됩니다.": "Sign in using the Edge window, then close it. Your sign-in is kept for future runs.",
 "로그인 창을 닫았습니다.": "Closed the sign-in window.",
 "수정한 초안": "Edited draft",
 "초안": "Draft",
 "AI가 추정한 값 — 확인하세요": "What the AI guessed — check it",
 "되돌릴 수 없는 동작이 있어 AI가 실행할 때마다 확인합니다": "Contains actions that cannot be undone, so RUNNIVE asks every time the AI runs it",
 "검사 메모:": "Check notes:",
 "적용하면 수정 직전 상태가 버전으로 남아 🕘에서 되돌릴 수 있습니다.": "Applying saves the previous state as a version that you can restore from 🕘.",
 "적용하면 수정 직전 상태가 버전으로 남아 에서 되돌릴 수 있습니다.": "Applying saves the previous state as a version that you can restore from .",
 "저장하면 아래 목록에 추가됩니다. 실행 전에 🔍 리허설로 확인하세요.": "Once saved, it goes into the list below. Check it with 🔍 Rehearsal before running.",
 "저장하면 아래 목록에 추가됩니다. 실행 전에 리허설로 확인하세요.": "Once saved, it goes into the list below. Check it with Rehearsal before running.",
 "저장하지 못했습니다": "Couldn't save",
 "수정했습니다. 🕘에서 되돌릴 수 있습니다.": "Edited. You can undo it from 🕘.",
 "수정했습니다. 에서 되돌릴 수 있습니다.": "Edited. You can undo it from .",
 "실행할 때마다 확인": "Confirm every run",
 "설명 없음": "No description",
 "다시 등록": "Tell again",
 "AI에 등록": "Tell AI",
 "호출 문구:": "Trigger phrase:",
 "호출 문구 없음": "No trigger phrase",
 "(작업이 변경됨 - 다시 등록)": "(the task changed — tell again)",
 "AI가 저장한 작업이 아직 없습니다.": "No tasks saved by AI yet.",
 "· 아직 사용한 적 없음": "· never used yet",
 "저장된 복구 방법이 아직 없습니다.": "No saved recovery methods yet.",
 "아직 집계된 매크로가 없습니다.": "No macros recorded yet.",
 "절약 중": "Already paying off",
 "아직 판단 불가": "Can't tell yet",
 "이름 없음": "No name",
 "비교 자료 부족": "Not enough data to compare",
 "아직 실행 기록이 없습니다.": "No runs recorded yet.",
 "시각 알 수 없음": "Time unknown",
 "실행 승인 철회": "Withdraw run approval",
 "철회 실패": "Couldn't withdraw",
 "선택한 AI 앱의 RUNNIVE 연결 설정을 추가할까요?": "Add the RUNNIVE connection settings to the selected AI app?",
 "AI 연결 실패": "AI connection failed",
 "연결 설정을 저장했습니다.": "Connection settings saved.",
 "열려 있는 Claude Code 대화는 새 설정을 읽지 않습니다. 새 대화를 시작하세요(터미널은 /exit 뒤 claude를 다시 실행).": "Open Claude Code conversations don't read the new settings. Start a new conversation (in a terminal, /exit and run claude again).",
 "Codex 앱을 켜면 바로 연결됩니다. 터미널에서 codex를 사용하는 중이면 끄고 다시 실행하세요.": "It connects as soon as you open the Codex app. If you're using codex in a terminal, quit and run it again.",
 "AI 앱을 완전히 껐다 다시 켜면 연결됩니다.": "Fully close the AI app and open it again to connect.",
 "AI 앱": "AI app",
 "다시 시작": "Restart",
 "이 AI 앱의 RUNNIVE 연결과 연결 키를 제거할까요?": "Remove this AI app's RUNNIVE connection and connection key?",
 "AI 연결 해제": "Disconnect AI",
 "연결 해제 실패": "Couldn't disconnect",
 "연결을 해제했습니다.": "Disconnected.",
 "연결 키를 삭제해 AI는 이제 RUNNIVE를 사용할 수 없습니다. 다만 AI 앱을 다시 켜기 전까지는 도구 목록에 RUNNIVE가 남아 보입니다.": "The connection key has been removed, so the AI can no longer use RUNNIVE. However, RUNNIVE will still appear in its tool list until the AI app restarts.",
 "연결 확인 실패": "Connection check failed",
 "연결 정상": "Connected",
 "연결 대기 중": "Waiting to connect",
 "🧮 AI 질문 상한": "🧮 AI question limit",
 "AI 질문 상한": "AI question limit",
 "상한을 저장하지 못했습니다.": "Couldn't save the limit.",
 "권한 저장 실패": "Couldn't save permissions",
 "현재 연결은 즉시 끊어집니다. 새 연결 키를 만들까요?": "Current connections will be cut off right away. Create a new connection key?",
 "재발급": "Reissue",
 "연결 키 재발급 실패": "Couldn't reissue the connection key",
 "새 연결 키를 만들었습니다.": "Created a new connection key.",
 "재발급 완료": "Reissued",
 "AI 앱이 다시 켜져야 새 키로 연결합니다.": "The AI app needs to restart to connect with the new key.",
 "연결 정보 생성 실패": "Couldn't create connection info",
 "연결 정보를 복사했습니다.": "Copied the connection info.",
 "클립보드에 복사하지 못했습니다.": "Couldn't copy to the clipboard.",
 "진단 실패": "Diagnosis failed",
 "아직 연결한 AI 앱이 없습니다 — 사용하려는 AI 앱 줄의 [연결]을 누르세요.": "No AI apps connected yet — click [Connect] on the line of the AI app you want to use.",
 "설정은 되어 있지만 지금 연결된 AI 앱이 없습니다. 각 줄의 상태를 확인하세요(처음 연결했다면 AI 앱을 완전히 껐다 켠 뒤 [연결 확인]을 누르세요).": "Connections are configured, but no AI app is currently connected. Check each app's status (if you just connected, fully restart the AI app and click [Check connection]).",
 "연결한 AI 앱이 지금 정상 연결되어 있습니다.": "Your connected AI apps are linked and active.",
 "RUNNIVE가 추가한 AI 연결 설정만 다시 저장할까요?": "Re-save only the AI connection settings RUNNIVE added?",
 "AI 연결 자동 복구": "Auto-repair AI connections",
 "복구": "Repair",
 "자동 복구 실패": "Auto-repair failed",
 "일부 복구됨": "Partly repaired",
 "자동 복구 완료": "Auto-repair done",
 "외": "and more",
 "스토어 열기 실패": "Couldn't open the Store",
 "로그인하면 켜기 설정을 변경하지 못했습니다.": "Couldn't update the start-at-sign-in setting.",
 "🔁 로그인하면 켜기": "🔁 Start at sign-in",
 "로그인하면 켜기": "Start at sign-in",
 "🔁 다음 로그인부터 RUNNIVE가 작업 표시줄에 켜집니다.": "🔁 RUNNIVE will start in the taskbar from your next sign-in.",
 "다음 로그인부터 RUNNIVE가 작업 표시줄에 켜집니다.": "RUNNIVE will start in the taskbar from your next sign-in.",
 "🔁 로그인할 때 켜지 않습니다.": "🔁 Won't start at sign-in.",
 "로그인할 때 켜지 않습니다.": "Won't start at sign-in.",
 "— 기능을 꺼도 이 사이클들은 계속 창 기준으로 실행됩니다.": "— these cycles keep running relative to their window even if you turn this off.",
 "앱 설정을 저장하지 못했습니다.": "Couldn't save the app settings.",
 "설정 저장 실패": "Couldn't save settings",
 "정지 키": "Stop key",
 "시작하는 키": "Start key",
 "시작 키 하나 더": "Extra start key",
 "일시정지 키": "Pause key",
 "화면 언어를 저장하지 못했습니다.": "Couldn't save the display language.",
 "화면 모드를 저장하지 못했습니다.": "Couldn't save the appearance setting.",
 "F9 - RUNNIVE 창이 앞에 있을 때": "F9 — when the RUNNIVE window is in front",
 "매크로 시작 (F9로 시작은 꺼 두었습니다 - ⚙️ 설정 → ▶ 실행)": "Start macro (starting with F9 is turned off — ⚙️ Settings → ▶ Run)",
 "매크로 시작 (F9로 시작은 꺼 두었습니다 - 설정 → ▶ 실행)": "Start macro (starting with F9 is turned off — Settings → ▶ Run)",
 "그래도": "anyway",
 "전체 실행 목록 전체 삭제": "Delete the whole Run plan",
 "이 탭의 ↩ 실행 취소로 되돌릴 수 있습니다.": "You can undo this with ↩ Undo on this tab.",
 "사이클 삭제": "Delete cycle",
 "전송했습니다": "Sent",
 "놓쳤습니다": "Missed",
 "건너뛰었습니다": "Skipped",
 "전송하지 못했습니다": "Couldn't send",
 "실행 중": "Running",
 "한도가 풀리길 대기하는 중": "Waiting for the limit to reset",
 "정지했습니다": "Stopped",
 "앱이 종료되어 연결이 끊겼습니다": "Disconnected because the app closed",
 "⏰ OFF — 켜기를 누르면 ON으로 변경됩니다": "⏰ OFF — click Turn on to turn it ON",
 "OFF — 켜기를 누르면 ON으로 변경됩니다": "OFF — click Turn on to turn it ON",
 "⏰ ON — 다음 실행 없음": "⏰ ON — no next run",
 "ON — 다음 실행 없음": "ON — no next run",
 "⏰ ON — 곧 전송": "⏰ ON — sending soon",
 "ON — 곧 전송": "ON — sending soon",
 "예약 시각에 다시 전송합니다": "Sends again at the scheduled time",
 "삭제하지 않고 예약 시각에 전송하지 않습니다": "Keeps the schedule but doesn't send at the scheduled time",
 "다음 실행 없음": "No next run",
 "곧": "Soon",
 "분 뒤": "min from now",
 "예약을 지켜보는 중입니다 (앱이 켜져 있는 동안).": "Watching schedules (while the app is open).",
 "예약을 지켜보고 있지 않습니다. 앱을 다시 켜보세요.": "Not watching schedules. Try restarting the app.",
 "아직 예약이 없습니다.": "No schedules yet.",
 "창 없이": "no window",
 "· 폴더": "· folder",
 "· 파일 수정 허용": "· file edits allowed",
 "대상 창 \"": "Target window \"",
 ";\">마지막:": ";\">Last:",
 "(자정)": "(midnight)",
 "(정오)": "(noon)",
 "지금 실행 중인 AI 작업을 정지합니다": "Stops the AI job running now",
 "이 프롬프트를 지정한 창에 지금 전송합니다. 전송하지 않고 창만 확인하려면 수정 창의 ‘지금 맞는 창’을 확인하세요": "Actually sends this text to that window right now — to just check which window it finds, use 'Window that matches now' in the edit window",
 "이 예약을 수정합니다 — 창 제목 아래에 지금 맞는 창이 보입니다(전송하지 않음)": "Edits this schedule — the window that matches now shows under the window title (nothing is sent)",
 "이 예약을 삭제합니다": "Deletes this schedule",
 "안녕": "Hello",
 "⏰ 예약 수정": "⏰ Edit schedule",
 "예약 수정": "Edit schedule",
 "⚠ 지금 맞는 창이 없습니다. 전송할 프로그램을 실행하세요. 전송 시각에도 창이 없으면 전송하지 않습니다.": "⚠ No window matches now — keep that program open. If there's still none at that time, nothing is sent.",
 "지금 맞는 창이 없습니다. 전송할 프로그램을 실행하세요. 전송 시각에도 창이 없으면 전송하지 않습니다.": "No window matches now — keep that program open. If there's still none at that time, nothing is sent.",
 "예약을 저장하지 못했습니다.": "Couldn't save the schedule.",
 "이 예약을 삭제할까요?": "Delete this schedule?",
 "예약을 삭제하지 못했습니다.": "Couldn't delete the schedule.",
 "전송했습니다.": "Sent.",
 "지금은 다른 것이 키보드를 사용하고 있어 전송하지 않았습니다.": "Something else is using the keyboard right now, so it wasn't sent.",
 "터미널 AI에게 전송했습니다.": "Sent to the terminal AI.",
 "아직 실행 중이라 전송하지 않았습니다.": "Still running, so it wasn't sent.",
 "결과를 알 수 없습니다.": "Result unknown.",
 "창 선택이 취소되었습니다. (클릭 대신 ESC를 눌렀거나 시간이 초과됨)": "Window selection canceled. (You pressed ESC instead of clicking, or it timed out)",
 "창 선택": "Pick window",
 "먼저 ‘창 안에서’를 \"사용\"으로 변경하고 창 제목을 지정하세요.": "First set ‘In window’ to \"Use\" and choose a window title.",
 "이 사이클의 액션 좌표를 현재 창 위치를 기준으로 창 기준(상대) 좌표로 변환합니다.": "Converts this cycle's action coordinates to window-relative coordinates based on the window's current position.",
 "대상 창이 열려 있어야 하며, 잘못 변환한 경우 실행 취소(↩)로 되돌릴 수 있습니다.": "The target window must be open. If it converts wrongly, you can undo it with Undo (↩).",
 "계속할까요?": "Continue?",
 "창 안에서 저장 실패": "Couldn't save in window",
 "‘창 안에서’를 저장하지 못해 좌표 변환을 중단했습니다.": "Couldn't save ‘In window’, so the coordinate conversion stopped.",
 "⚠️ 주의: 다음 액션은 다른 사이클에서도 사용 중이라 다른 사이클의 동작도 함께 변경됩니다:": "⚠️ Note: the actions below are also used in other cycles, so they change there too:",
 "주의: 다음 액션은 다른 사이클에서도 사용 중이라 다른 사이클의 동작도 함께 변경됩니다:": "Note: the actions below are also used in other cycles, so they change there too:",
 "좌표 변환 완료": "Coordinates converted",
 "변환에 실패했습니다.": "Conversion failed.",
 "좌표 변환 실패": "Coordinate conversion failed",
 "반복할 목록이 저장된 변수 이름을 입력해 주세요.": "Enter the name of the variable that holds the list to loop over.",
 "목록마다 반복": "Repeat for each item in a list",
 "‘창 안에서’를 사용하려면 창 제목을 지정해야 합니다. (🎯 클릭으로 창 선택 또는 목록에서 선택)": "To use ‘In window’, set a window title. (🎯 click to pick a window, or choose from the list)",
 "‘창 안에서’를 사용하려면 창 제목을 지정해야 합니다. ( 클릭으로 창 선택 또는 목록에서 선택)": "To use ‘In window’, set a window title. ( click to pick a window, or choose from the list)",
 "사이클 저장 실패": "Couldn't save the cycle",
 "사이클 설정을 저장하지 못했습니다.": "Couldn't save the cycle settings.",
 "이 액션": "this action",
 "액션 삭제": "Delete action",
 "액션 삭제 실패": "Couldn't delete the action",
 "액션을 삭제하지 못했습니다.": "Couldn't delete the action.",
 "액션 편집 시작 실패": "Couldn't start editing the action",
 "좌표 편집기를 시작하지 못했습니다.": "Couldn't start the coordinate editor.",
 "액션 편집 창을 여는 중 문제가 생겼습니다. 다시 열어 보고, 같으면 ⚙️ 설정 → 진단에서 진단 ZIP을 만들어 전송해 주세요.": "Something went wrong opening the action editor. Try opening it again; if it keeps happening, create a diagnostics ZIP in ⚙️ Settings → Diagnostics and send it to us.",
 "액션 편집 창을 여는 중 문제가 생겼습니다. 다시 열어 보고, 같으면 설정 → 진단에서 진단 ZIP을 만들어 전송해 주세요.": "Something went wrong opening the action editor. Try opening it again; if it keeps happening, create a diagnostics ZIP in Settings → Diagnostics and send it to us.",
 "마커 표시 👁️‍🗨️": "Show markers 👁️‍🗨️",
 "마커 표시": "Show markers",
 "마커 숨기기 👁️": "Hide markers 👁️",
 "마커 숨기기": "Hide markers",
 "좌표": "Coordinates",
 "📍 다시 지정": "📍 Set again",
 "다시 지정": "Set again",
 "드래그 좌표": "Drag coordinates",
 "시작 X:": "Start X:",
 "종료 X:": "End X:",
 "드래그 소요 시간 (초):": "Drag duration (s):",
 "클릭 포인트 리스트": "Click point list",
 "녹화 이벤트 리스트": "Recorded event list",
 "키 이름 (예: a, enter)": "Key name (e.g. a, enter)",
 "X 좌표": "X coordinate",
 "Y 좌표": "Y coordinate",
 "대기시간": "Wait time",
 "더블": "Double",
 "드래그끝": "Drag end",
 "스크롤↑": "Scroll↑",
 "스크롤↓": "Scroll↓",
 "키 입력": "Key input",
 "키 누름": "Key down",
 "키 뗌": "Key up",
 "마우스 이동": "Mouse move",
 "재생 배속:": "Playback speed:",
 "화면에 나타나는 좌표 표시를 잠시 숨깁니다(좌표 자체는 그대로)": "Briefly hides the coordinate markers on screen (the coordinates themselves stay)",
 "액션 타입": "Action type",
 "키 이름": "Key name",
 "관리": "Manage",
 "➕ 포인트 추가": "➕ Add point",
 "포인트 추가": "Add point",
 "포인트가 없습니다": "No points",
 "스크롤 설정": "Scroll settings",
 "고정 위치에서 스크롤": "Scroll at a fixed position",
 "스크롤 강도 (틱):": "Scroll amount (ticks):",
 "여기를 클릭 후 키를 누르세요": "Click here, then press a key",
 "키보드 설정": "Keyboard settings",
 "조합 키:": "Modifier keys:",
 "녹화 이벤트": "Recorded events",
 "재생": "Playback",
 "재생 배속": "Playback speed",
 "배속은 이 녹화 전체에 적용됩니다. 이 창이 열려 있는 동안은 실행할 수 없으니, 저장한 뒤 액션 목록의 🧪로 이 녹화만 한 번 실행해 보세요.": "The speed applies to the whole recording. You can't run while this window is open, so save it and run just this recording once with 🧪 in the action list.",
 "배속은 이 녹화 전체에 적용됩니다. 이 창이 열려 있는 동안은 실행할 수 없으니, 저장한 뒤 액션 목록의 로 이 녹화만 한 번 실행해 보세요.": "The speed applies to the whole recording. You can't run while this window is open, so save it and run just this recording once with in the action list.",
 "이 액션에서 삭제합니다. 저장 전까지 Ctrl+Z로 되돌릴 수 있습니다": "Removes it from this action. You can undo with Ctrl+Z until you save",
 "선택한 이벤트 삭제": "Delete selected events",
 "편집 창을 잠시 최소화하고, 선택한 이벤트만 실제 화면에 표시합니다. 표시를 드래그해 위치를 이동할 수 있고, ESC로 돌아옵니다": "Briefly lowers the editor and shows only the selected items on the real screen. Drag the markers to move them; ESC brings you back",
 "실제 화면에서 확인": "Check on real screen",
 "재생에 약": "About to play",
 "0초": "0s",
 "실제 화면에 표시": "Show on real screen",
 "실제 화면 표시 끄기": "Stop showing on real screen",
 "➕ 이벤트 추가": "➕ Add event",
 "이벤트 추가": "Add event",
 "목록이나 화면 위치에서 이벤트를 선택하면 여기서 값을 수정합니다.": "Pick an event in the list or on the screen to edit its values here.",
 "예: 0.2": "e.g. 0.2",
 "대기시간을 모두": "Set all wait times to",
 "대기시간 적용": "Apply wait time",
 "선택 삭제": "Delete selected",
 "삭제는 이 액션에서 삭제합니다. 저장 전까지 실행 취소(Ctrl+Z)로 복구되고, 취소하면 반영되지 않습니다.": "Deleting removes it from this action. Until you save, Undo (Ctrl+Z) brings it back, and canceling discards the change.",
 "목록에서 ▸를 누르면 원본 이벤트를 하나씩 수정할 수 있습니다.": "Click ▸ in the list to edit the original events one by one.",
 "경로 전체 이동 X": "Move whole path X",
 "경로 이동": "Move path",
 "시작·끝을 변경하면 중간 점들이 경로 모양을 유지하며 함께 이동합니다. 실제 화면에서 확인할 때는 시작·끝·전체 이동 손잡이를 드래그해도 됩니다.": "When you change the start or end, the points in between move along and keep the path's shape. When checking on the real screen, you can also drag the start, end and move-all handles.",
 "시작 X": "Start X",
 "시작 Y": "Start Y",
 "끝 X": "End X",
 "끝 Y": "End Y",
 "끄는 시간(ms)": "Drag time (ms)",
 "누름": "Down",
 "뗌": "Up",
 "예: a, enter, ctrl": "e.g. a, enter, ctrl",
 "누르는 시간(ms)": "Hold time (ms)",
 "다음까지 대기": "Wait before next",
 "· 시작 → 끝 방향으로 끕니다": "· drags from start → end",
 "저장하지 않은 변경 사항이 있습니다. 버리고 닫을까요?": "You have unsaved changes. Discard them and close?",
 "변경 사항 버리기": "Discard changes",
 "좌표를 다시 지정하려면 이 창을 닫고 해당 액션 타입의 캡처 모드를 사용하세요.": "To set the coordinates again, close this window and use the capture mode for that action type.",
 "좌표 다시 지정": "Set coordinates again",
 "(AI 판단 - 성공 확인에 사용할 수 없음)": "(AI decision — can't be used for success checks)",
 "대상 창에 실제로 입력됐는지 확인하세요. (아무 변화가 없으면 이 앱은 배경 입력을 지원하지 않는 종류입니다)": "Check whether it actually showed up in that window. (If nothing changed, this app doesn't support background input)",
 "배경 입력 테스트": "Background input test",
 "테스트 전송에 실패했습니다.": "The test send failed.",
 "액션 저장 실패": "Couldn't save the action",
 "액션을 저장하지 못했습니다.": "Couldn't save the action.",
 "🔢 변수 조작 수정": "🔢 Edit variable edit",
 "변수 조작 수정": "Edit variable edit",
 "값에는 숫자를 입력해 주세요. ${변수}를 사용하려면 연산을 \"수식\"으로 선택하세요.": "Enter a number as the value. To use ${variable}, choose \"Formula\" as the operation.",
 "저장하지 못했습니다.": "Couldn't save.",
 "필요하면 액션 설정에서 다시 지정하세요.": "Set it again in the action settings if needed.",
 "녹화 분할": "Split recording",
 "알 수 없는 오류": "Unknown error",
 "분할 실패": "Split failed",
 "이 부분 반복·대기": "Repeat & wait for this part",
 "사이클 실행 설정": "Cycle run settings",
 "(삭제된 액션)": "(deleted action)",
 "(사용 안 함)": "(not used)",
 "처음 추가했을 때와 같은 설정으로 복원합니다(전체 실행 사이클: 1회 · 대기 없음). 저장해야 적용됩니다.": "Resets to the settings it had when first added (Run plan cycle: once · no wait). Save to apply.",
 "이 사이클을 한 번 실행할 때마다 끝난 뒤 이만큼 대기합니다. 마지막 실행 뒤에도 대기했다가 다음 항목을 실행합니다.": "Waits this long after each run of this cycle finishes. It also waits after the last run before moving to the next item.",
 "기존 실행 계속": "Continue the current run",
 "다음 항목으로 계속": "Continue with the next item",
 "감시할 조건을 찾을 수 없습니다(삭제됐거나 번호가 잘못됨) — 실행할 때 이 트리거는 건너뜁니다": "The condition to watch can't be found (deleted or wrong number) — this trigger is skipped when running",
 "조건에 문제가 있습니다:": "There's a problem with the condition:",
 "AI 판단 조건은 백그라운드 감시에서 평가되지 않아, 실행할 때 이 감시는 시작하지 않습니다 — 수정 창에서 대기로 변경하거나 다른 조건을 선택하세요": "AI decision conditions aren't checked in background watches, so this watch won't start when running — change it to a wait in the edit window or pick another condition",
 "'이 사이클 중단'은 대기 트리거에서 사용할 수 없어 실행할 때 건너뜁니다 — 수정 창에서 다른 동작을 선택하세요": "'Exit the current cycle' can't be used in a wait trigger, so it's skipped when running — pick another action in the edit window",
 "‘변수 조작’ 전에": "before ‘Variable edit’",
 "사이클 맨 끝에서": "at the end of the cycle",
 "선택한 액션 없음": "No action selected",
 "→ 이 사이클 끝": "→ end of this cycle",
 "→ 매크로 정지": "→ stop macro",
 "맞을 때까지 대기": "Waits until it matches",
 "맞아 있는 동안 반복해서": "Repeatedly while it matches",
 "나타날 때마다": "Each time it appears",
 "사라질 때마다": "Each time it disappears",
 "다음으로 계속": "Just move on",
 "사라지면": "When it disappears",
 "알림 전송": "Send alert",
 "백그라운드 감시에서는 사용할 수 없음": "Can't be used in background watches",
 "조건을 선택하세요": "Pick a condition",
 "선택한 조건을 찾을 수 없습니다. 다른 조건을 선택하세요.": "The chosen condition can't be found. Pick another one.",
 "AI 판단 조건은 백그라운드 감시에서 평가되지 않습니다 — 대기로 변경하거나 다른 조건을 선택하세요.": "AI decision conditions aren't checked in background watches — change it to a wait or pick another condition.",
 "⏰ 시간 조건은 지정한 시각까지 대기합니다 — 최대 대기를 0(제한 없음)으로 설정했습니다.": "⏰ A time condition waits until that time — max wait set to 0 (no limit).",
 "시간 조건은 지정한 시각까지 대기합니다 — 최대 대기를 0(제한 없음)으로 설정했습니다.": "A time condition waits until that time — max wait set to 0 (no limit).",
 "사이클 트리거": "Cycle trigger",
 "🔀 조건 분기": "🔀 Branch",
 "조건 분기": "Branch",
 "추가": "Add",
 "수정": "Edit",
 "사이클 맨 끝 (모든 줄 뒤)": "End of cycle (after all lines)",
 "사이클 맨 끝 (모든 액션 뒤)": "End of cycle (after all actions)",
 "— 실행할 액션을 선택하세요 —": "— Pick an action to run —",
 "— 실행할 사이클을 선택하세요 —": "— Pick a cycle to run —",
 "작업 목록에서 실행할 액션을 선택하세요.": "Pick the action to run in the task list.",
 "작업 목록에서 실행할 사이클을 선택하세요.": "Pick the cycle to run in the task list.",
 "텍스트 저장": "Save text",
 "이 조건은 \"사라질 때\" 기준이라, 지금 보이지 않으면 맞은 것으로 처리합니다.": "This condition works on \"when it disappears\", so if it isn't visible now, it counts as a match.",
 "실행이 이 위치에 오면 조건을 지금 한 번 확인해 맞으면 / 아니면으로 나뉩니다.": "When the run reaches this spot, it checks the condition once right then and branches on match / no match.",
 "이 조건은 \"사라질 때\" 기준이라, 조건이 맞지 않게 되면 다음으로 진행합니다.": "This condition works on \"when it disappears\", so it moves on when it goes from matching to not matching.",
 "이 트리거의 순서가 되면 조건을 확인하고, 맞으면 바로 다음으로 진행합니다.": "When the run reaches this trigger, it checks the condition and moves on right away if it matches.",
 "맞으면": "If it matches",
 "맞을 때": "If it matches",
 "아니면": "If not",
 "아닐 때": "If not",
 "할 일": "What to do",
 "확인할 위치": "Where to check",
 "실행이 이 위치에 오면 조건을 지금 한 번만 확인하고, 맞을 때와 아닐 때로 지정한 동작을 실행한 뒤 계속합니다.": "When the run reaches this spot, it checks the condition just once right then, does the match / no-match action, and carries on.",
 "줄": "Line",
 "다음 줄로": "to the next line",
 "다음 액션으로": "to the next action",
 "추가 동작 없이": "Do nothing and go",
 "건너뛰고": "Skip and go",
 "조건 분기를": "branch",
 "대기를": "wait",
 "최대 대기가 0이면 조건이 맞을 때까지 끝없이 대기해서, '시간이 지나면'에 선택한 동작이 한 번도 일어나지 않습니다.": "If the max wait is 0, it waits forever until the condition matches, so the action chosen for 'when time runs out' never happens.",
 "예: 경고가 표시되지 않은 실행에서 계속 대기합니다. 최대 대기 시간을 설정하는 것을 권장합니다.": "For example, in a run where the warning doesn't appear, it stays stuck at that spot. Setting the max wait to a few seconds is recommended.",
 "최대 대기 확인": "Check max wait",
 "0 그대로 저장": "Save with 0",
 "‘맞으면 → 액션 하나 실행’의 실행할 액션을 선택하세요(없으면 옆의 ＋ 새 액션 만들기).": "Pick the action to run for ‘If it matches → Run one action’ (if there's none, use ＋ New action next to it).",
 "‘아니면 → 액션 하나 실행’의 실행할 액션을 선택하세요(없으면 옆의 ＋ 새 액션 만들기).": "Pick the action to run for ‘If not → Run one action’ (if there's none, use ＋ New action next to it).",
 "감시할 조건을 먼저 선택하세요.": "Pick the condition to watch first.",
 "트리거 저장 실패": "Couldn't save the trigger",
 "트리거 설정을 저장하지 못했습니다.": "Couldn't save the trigger settings.",
 "· 실패": "· failed",
 "아직 외부로 전송한 내용이 없습니다.": "Nothing has been sent from this PC yet.",
 "알림 설정을 저장했습니다.": "Alert settings saved.",
 "알림 설정을 저장하지 못했습니다.": "Couldn't save the alert settings.",
 "경로를 읽지 못했습니다.": "Couldn't read the path.",
 "📋 복사했습니다:": "📋 Copied:",
 "복사했습니다:": "Copied:",
 "클립보드에 복사하지 못했습니다. 아래 경로를 직접 복사하세요.": "Couldn't copy to the clipboard. Copy the path below manually.",
 "chat id를 찾지 못했습니다.": "Couldn't find the chat id.",
 "아직 봇에게 온 메시지가 없습니다.": "No messages to the bot yet.",
 "— 단체방이라 📱 질문에 버튼으로 답하기는 사용할 수 없습니다. 봇과 1:1로 말을 건 뒤 다시 찾으세요.": "— this is a group chat, so 📱 answering questions with buttons won't work. Message the bot in a 1:1 chat and try again.",
 "테스트 요청이 실패했습니다.": "Test request failed.",
 "테스트 알림을 전송했습니다. 채널에 도착했는지 확인하세요.": "Test alert sent. Check your channel to confirm it arrived.",
 "알림 전송에 실패했습니다.": "Couldn't send the alert.",
 "이 사이클 중단 (대기 트리거에서는 사용할 수 없음)": "Exit this cycle (not available in wait triggers)",
 "조건이 맞아 있는 동안 처리할 때마다 다시 실행합니다.": "Runs again on every check while the condition matches.",
 "안 맞다가 맞게 될 때마다 한 번씩 실행합니다.": "Runs once each time it goes from not matching to matching.",
 "맞다가 안 맞게 될 때마다 한 번씩 실행합니다.": "Runs once each time it goes from matching to not matching.",
 "조건이 맞으면 바로 다음으로 진행합니다.": "Moves on right away when the condition matches.",
 "처음 확인할 때 이미 맞으면 바로 다음으로 진행합니다(대기에서는 \"조건이 맞는 동안\"과 같습니다).": "If it already matches at the first check, it moves on right away (for a wait, same as \"while the condition matches\").",
 "조건이 맞지 않게 되면 다음으로 진행합니다.": "Moves on when the condition goes from matching to not matching.",
 "⏰ 시간 조건은 지정한 시각이 되면 감지됩니다 — 지정한 시각까지 대기한 뒤 다음 항목을 실행합니다.": "⏰ A time condition matches when the set time comes — it waits until then and moves on (leave it as is).",
 "시간 조건은 지정한 시각이 되면 맞습니다 — 지정한 시각까지 대기한 뒤 다음 항목을 실행합니다.": "A time condition matches when the set time comes — it waits until then and moves on (leave it as is).",
 "횟수": "Count",
 "전체 실행 트리거를 저장하지 못했습니다.": "Couldn't save the Run plan trigger.",
 "백그라운드 감시 목록으로 이동했습니다.": "Moved to the background watch list.",
 "실행 순서로 이동했습니다. 드래그해 위치를 변경할 수 있습니다.": "Moved to the run order. Drag it to change its place.",
 "저장 실패": "Save failed",
 "계산 실패 시": "If calculation fails",
 "배율": "Multiplier",
 "배씩": "x each time",
 "반복 시간": "Repeat time",
 "은": "",
 "는": "",
 "다음 항목": "next item",
 "다음 액션": "next action",
 "\"계산 실패 시\" 대기에 0 이상의 숫자를 입력하세요.": "Enter a number of 0 or more for the \"If calculation fails\" wait.",
 "대기 시간에 0 이상의 숫자를 입력하세요.": "Enter a number of 0 or more for the wait time.",
 "실행이 끝나면 대기하지 않고 바로 진행합니다.": "When the run ends, it moves on right away without waiting.",
 "이 사이클을": "this cycle",
 "액션을": "the action",
 "최소에 0 이상의 숫자를 입력하세요.": "Enter a number of 0 or more for the minimum.",
 "최대에 0 이상의 숫자를 입력하세요.": "Enter a number of 0 or more for the maximum.",
 "최소가 최대보다 큽니다.": "The minimum is greater than the maximum.",
 "값 목록에 숫자를 하나 이상 입력하세요.": "Enter at least one number in the value list.",
 "첫 대기에 0 이상의 숫자를 입력하세요.": "Enter a number of 0 or more for the first wait.",
 "배율에 0 이상의 숫자를 입력하세요.": "Enter a number of 0 or more for the multiplier.",
 "증가값에 숫자를 입력하세요.": "Enter a number for the increment.",
 "순서로 사용하고, 목록이 끝나면 마지막 값을 계속 사용합니다.": "are used in order, and the last value keeps being used after the list ends.",
 "순서로 사용하고, 목록이 끝나면 처음 값부터 다시 사용합니다.": "are used in order, and it starts over from the first value after the list ends.",
 "… 순서로 변경됩니다.": "… in that order.",
 "fx 수식을 입력하세요.": "Enter an fx formula.",
 "수식을 확인하는 중": "Checking the formula…",
 "수식을 확인하지 못했습니다.": "Couldn't check the formula.",
 "앞 5회": "First 5 rounds",
 "이 항목에 들어올 때 수식을 한 번 계산해, 이 항목을 반복하는 동안 같은 값으로 대기합니다(반복횟수 = 전체 실행 회차 수, 0부터).": "When it enters this item, it calculates the formula once and waits that same amount while this item repeats (반복횟수 = Run plan round count, from 0).",
 "이 부분을": "this part",
 "이 액션을": "this action",
 "반복 횟수는 1 이상의 정수로 입력하세요.": "Enter the repeat count as a whole number of 1 or more.",
 "반복 시간에 0보다 큰 숫자를 입력하세요.": "Enter a number greater than 0 for the repeat time.",
 "이 항목이": "this item",
 "이 액션이": "this action",
 "실행 시간과 대기 시간을 모두 포함한 경과 시간입니다.": "It's the elapsed time, including both run time and wait time.",
 "일시정지한 동안은 세지 않습니다.": "Paused time isn't counted.",
 "새 회차를 시작하기 직전에 남은 시간을 확인합니다.": "It checks the remaining time just before starting a new round.",
 "그래서 설정한 시간보다 조금 길어질 수 있습니다.": "So it may run a little longer than the set time.",
 "대기(수식 계산)": "Wait (formula)",
 "(계산 실패 시 값)": "(value if calculation fails)",
 "이 부분 실행": "Run this part",
 "사이클 실행": "Run cycle",
 "진행 중인 회차를 마치면 →": "When the round in progress finishes →",
 "수열·반복횟수는 전체 실행이 한 회차를 실행할 때마다 다음 값으로 변경됩니다. 재시작하면 횟수가 초기화됩니다.": "Sequences and 반복횟수 move to the next value with each round of the Run plan. Restarting starts the count over.",
 "수열·반복횟수는 이 액션이 시작될 때마다 초기화됩니다(사이클이 다시 실행될 때, 전체 실행이 반복될 때, 재시작할 때). 재개하면 일시정지한 위치부터 계속합니다.": "Sequences and 반복횟수 count from the start each time this action starts (when the cycle runs again, when the Run plan repeats, when it restarts). Pausing and resuming carries on.",
 "이 액션은 '실패하면 다시 시도'가 켜져 있습니다. 확인에 실패하면 이 반복 전체(대기 포함)를 처음부터 다시 하고, 시간 지정도 그때 새로 잽니다.": "This action has 'Retry on failure' turned on. If the check fails, it redoes this whole repeat (including waits) from the start, and the set time is measured again then too.",
 "'사람처럼' 설정이 켜져 있어 대기마다 0~0.2초가 무작위로 더해집니다.": "The 'Human-like' setting is on, so 0–0.2 seconds are randomly added to each wait.",
 "일시정지한 동안은 대기 시간에서 빠지고, 재개하면 남은 시간만큼 대기합니다.": "Paused time isn't counted in the wait; when resumed, it waits for the rest.",
 "위에서 입력을 수정하면 실행 순서가 여기에 표시됩니다.": "Fix the input above and the run order shows here.",
 "위의 빨간 안내를 먼저 수정하세요.": "Fix the red notes above first.",
 "변경한 내용이 없습니다.": "Nothing changed.",
 "라이브러리에 액션이 없습니다.": "No actions in the library.",
 "이 사이클 끝에 연결합니다": "Links it to the end of this cycle",
 "변경할 AI 판단이 없습니다. 사용자에게만 질문하는 판단은 변경하지 않습니다.": "No AI decisions to change. Decisions that only ask a person aren't changed.",
 "AI 판단 변경 실패": "Couldn't change AI decisions",
 "변경하지 못했습니다.": "Couldn't change it.",
 "답을 저장할 변수 이름을 입력해 주세요.": "Enter the name of the variable to store the answer in.",
 "후보를 두 개 이상 입력해 주세요.": "Enter two or more options.",
 "같은 후보가 두 번 있습니다.": "The same option appears twice.",
 "AI에게 표시할 영역": "Area to show the AI",
 "표시할 영역": "Area to show",
 "신호이름": "signal_name",
 "📋 명령을 복사했습니다.": "📋 Copied the command.",
 "명령을 복사했습니다.": "Copied the command.",
 "📋 복사가 차단돼 있습니다 — 선택해 두었으니 Ctrl+C를 누르세요.": "📋 Copying is blocked — it's selected, so press Ctrl+C.",
 "복사가 차단돼 있습니다 — 선택해 두었으니 Ctrl+C를 누르세요.": "Copying is blocked — it's selected, so press Ctrl+C.",
 "매크로가 실행되는 동안에는 찾아볼 수 없습니다. 정지한 뒤 눌러 주세요.": "Can't look while a macro is running. Stop it first, then click.",
 "RUNNIVE 창을 잠시 최소화하고 현재 화면에서 찾습니다.": "Lowering the RUNNIVE window briefly to look on the current screen…",
 "그래도 찾지 못하면 유사도를 낮추거나 이미지를 다시 캡처하세요.": "If it still isn't found, lower the similarity or capture the picture again.",
 "그래도 찾지 못하면 찾을 텍스트·검색 영역을 확인하세요.": "If it still isn't found, check the text to find and the search area.",
 "찾아보지 못했습니다.": "Couldn't look.",
 "매크로 실행 중에만 전송할 수 있습니다. 시작할 때 지난 신호는 삭제되기 때문입니다.": "Can only be sent while a macro is running, because earlier signals are cleared when it starts.",
 "📨 신호 전송": "📨 Send signal",
 "신호 전송": "Send signal",
 "신호를 전송하지 못했습니다.": "Couldn't send the signal.",
 "복사했습니다. AI에게 그대로 붙여넣으세요.": "Copied. Paste it to the AI as is.",
 "자동 복사가 안 됐습니다. 위 내용을 직접 복사해 주세요.": "Auto-copy didn't work. Copy the text above yourself.",
 "요일을 선택하세요": "Pick days of the week",
 "캡처가 취소되었습니다.": "Capture canceled.",
 "이미지 조건은 반드시 이미지를 하나 이상 캡처하거나 지정해야 합니다.": "An image condition needs at least one captured or chosen image.",
 "신호 이름을 입력하세요. 프로그램이 이 이름으로 알려오게 됩니다.": "Enter a signal name. The program will notify using this name.",
 "AI에게 할 질문을 입력해 주세요.": "Enter the question to ask the AI.",
 "답 두 가지를 서로 다르게 입력해 주세요.": "Enter two different answers.",
 "한 번만 실행하려면 날짜를 지정해야 합니다.": "To run just once, set a date.",
 "요일을 하나 이상 선택하세요 — 매일 하려면 '매일'을 누르세요.": "Pick at least one day — to do it every day, press 'Every day'.",
 "조건 저장 실패": "Couldn't save the condition",
 "조건을 저장하지 못했습니다.": "Couldn't save the condition.",
 "실행 조건 연결 실패": "Couldn't link the start condition",
 "조건은 저장했지만 간단 실행 순서에 연결하지 못했습니다.": "The condition was saved, but it couldn't be linked to the simple run order.",
 "조건 삭제 실패": "Couldn't delete the condition",
 "조건을 삭제하지 못했습니다.": "Couldn't delete the condition.",
 "👆 좌클릭 추가": "👆 Add left click",
 "좌클릭 추가": "Add left click",
 "👆 우클릭 추가": "👆 Add right click",
 "우클릭 추가": "Add right click",
 "🖱 휠 클릭 추가": "🖱 Add middle click",
 "휠 클릭 추가": "Add middle click",
 "👆 다중 클릭 추가": "👆 Add multi-click",
 "다중 클릭 추가": "Add multi-click",
 "🖐 드래그 추가": "🖐 Add drag",
 "드래그 추가": "Add drag",
 "↕️ 스크롤 추가": "↕️ Add scroll",
 "↕ 스크롤 추가": "↕ Add scroll",
 "스크롤 추가": "Add scroll",
 "🪟 창 크기·위치 조절 (최소화·최대화·맨 앞으로·이동)": "🪟 Window size & position (minimize, maximize, bring to front, move)",
 "창 크기·위치 조절 (최소화·최대화·맨 앞으로·이동)": "Window size & position (minimize, maximize, bring to front, move)",
 "⏳ 대기 시간 설정 (마지막 줄 뒤 대기하는 시간 정하기)": "⏳ Wait N seconds (set the wait after the last line)",
 "대기 시간 설정 (마지막 줄 뒤 대기하는 시간 정하기)": "Wait N seconds (set the wait after the last line)",
 "⚙️ 프로그램 확인·종료 (실행 중인지·끝날 때까지 대기·강제 종료)": "⚙️ Check/quit program (is it running, wait until it ends, force quit)",
 "프로그램 확인·종료 (실행 중인지·끝날 때까지 대기·강제 종료)": "Check/quit program (is it running, wait until it ends, force quit)",
 "🌐 웹페이지 조작 (클릭·입력·읽기)": "🌐 Web page actions (click, type, read)",
 "웹페이지 조작 (클릭·입력·읽기)": "Web page actions (click, type, read)",
 "🧩 앱 요소 조작 (종류·이름으로 버튼 누르기·값 입력)": "🧩 Press app element (press buttons or fill values by type and name)",
 "앱 요소 조작 (종류·이름으로 버튼 누르기·값 입력)": "Press app element (press buttons or fill values by type and name)",
 "🔍 리허설 (실제로 클릭하지 않고 확인)": "🔍 Rehearsal (check without actually clicking)",
 "리허설 (실제로 클릭하지 않고 확인)": "Rehearsal (check without actually clicking)",
 "⚙️ 설정 열기": "⚙️ Open settings",
 "🏠 홈 탭": "🏠 Home tab",
 "홈 탭": "Home tab",
 "🔁 사이클 탭": "🔁 Cycles tab",
 "사이클 탭": "Cycles tab",
 "🎯 조건 탭": "🎯 Conditions tab",
 "조건 탭": "Conditions tab",
 "🔢 변수 (조건 관리)": "🔢 Variables (condition management)",
 "변수 (조건 관리)": "Variables (condition management)",
 "📂 매크로 불러오기": "📂 Load macro",
 "매크로 불러오기": "Load macro",
 "↩ 실행 취소 (현재 탭에서 한 일)": "↩ Undo (what you did in the current tab)",
 "↪ 다시 실행 (현재 탭에서 한 일)": "↪ Redo (what you did in the current tab)",
 "🗑 현재 탭 전체 삭제": "🗑 Delete everything in the current tab",
 "현재 탭 전체 삭제": "Delete everything in the current tab",
 "전체 삭제는 왼쪽 ‘세부 편집’의 액션·사이클·조건·전체 실행 관리 탭에 있습니다.": "Deleting everything is done in the Actions, Cycles, Conditions and Run plan tabs under ‘Detailed editing’ on the left.",
 "찾는 기능이 없습니다.": "No matching command.",
 "실행하지 못했습니다:": "Couldn't run it:",
 "❄ 고정됨 (F7로 해제)": "❄ Frozen (F7 to release)",
 "고정됨 (F7로 해제)": "Frozen (F7 to release)",
 "⏹ 탐색 중지": "⏹ Stop inspecting",
 "탐색 중지": "Stop inspecting",
 "탐색 중 (F7로 고정)": "Inspecting… (F7 to freeze)",
 "위치": "Position",
 "마우스 위치의 컨트롤": "Control at that spot",
 "화면": "Screen",
 "창 기준 좌표": "Window-relative coordinates",
 "프로그램": "Program",
 "클래스": "Class",
 "픽셀 색": "Pixel color",
 "주변 텍스트(OCR)": "Nearby text (OCR)",
 "아직 탐색한 정보가 없습니다.": "Nothing inspected yet.",
 "창 기준 좌표:": "Window-relative coordinates:",
 "프로그램:": "Program:",
 "창 클래스:": "Window class:",
 "컨트롤 클래스:": "Control class:",
 "컨트롤 텍스트:": "Control text:",
 "픽셀 색:": "Pixel color:",
 "주변 텍스트:": "Nearby text:",
 "📋 대상 정보를 복사했습니다.": "📋 Copied the target info.",
 "대상 정보를 복사했습니다.": "Copied the target info.",
 "대상 정보": "Target info",
 "닫을 창의 제목이나 프로그램 이름 중 하나는 입력해 주세요.": "Enter either the title or the program name of the window to close.",
 "수정 실패": "Couldn't edit",
 "액션을 수정하지 못했습니다.": "Couldn't edit the action.",
 "🪟 창 닫기 액션을 수정했습니다.": "🪟 Updated the close window action.",
 "창 닫기 액션을 수정했습니다.": "Updated the close window action.",
 "액션을 추가하지 못했습니다.": "Couldn't add the action.",
 "🪟 창 닫기 액션을 추가했습니다.": "🪟 Added a close window action.",
 "창 닫기 액션을 추가했습니다.": "Added a close window action.",
 "요소 종류와 이름을 입력해 주세요. 이름이 없는 요소만 ID로 찾을 수 있습니다.": "Enter the element type and name. Only elements without a name can be found by ID.",
 "앱 요소": "App element",
 "🧩 앱 요소 액션을 수정했습니다.": "🧩 Updated the app element action.",
 "앱 요소 액션을 수정했습니다.": "Updated the app element action.",
 "🧩 앱 요소 액션을 추가했습니다.": "🧩 Added an app element action.",
 "앱 요소 액션을 추가했습니다.": "Added an app element action.",
 "붙여넣을 텍스트를 입력해 주세요.": "Enter the text to paste.",
 "붙여넣을 파일 경로를 입력해 주세요.": "Enter the path of the file to paste.",
 "📋 붙여넣기 액션을 수정했습니다.": "📋 Updated the paste action.",
 "붙여넣기 액션을 수정했습니다.": "Updated the paste action.",
 "📋 붙여넣기 액션을 추가했습니다.": "📋 Added a paste action.",
 "붙여넣기 액션을 추가했습니다.": "Added a paste action.",
 "값을 저장할 변수 이름을 입력해 주세요.": "Enter the name of the variable to store the value in.",
 "📥 변수에 값 저장 액션을 수정했습니다.": "📥 Updated the store value action.",
 "변수에 값 저장 액션을 수정했습니다.": "Updated the store value action.",
 "RUNNIVE 창 안 브라우저를 여는 중": "Opening the browser inside the RUNNIVE window…",
 "선택을 시작하지 못했습니다.": "Couldn't start picking.",
 "🎯 오른쪽 브라우저에서 선택할 곳을 누르세요(취소: Esc)": "🎯 Click the spot to pick in the browser on the right (Esc to cancel)",
 "오른쪽 브라우저에서 선택할 곳을 누르세요(취소: Esc)": "Click the spot to pick in the browser on the right (Esc to cancel)",
 "열린 브라우저에서 선택할 곳을 누르세요(실제로 누르지는 않습니다). 취소는 Esc.": "Click the spot to pick in the open browser (it isn't actually clicked). Esc to cancel.",
 "열린 브라우저의 주소 입력란에 사이트 주소를 입력해 이동한 뒤, 선택할 곳을 누르세요. 취소는 Esc.": "Enter the site address in the open browser's address bar, go there, then click the spot to pick. Esc to cancel.",
 "선택을 그만두었습니다.": "Stopped picking.",
 "⚠ 이 페이지에 같은 대상이 여러 개라 실행할 때 실패할 수 있습니다:": "⚠ Picked, but there are several of the same on this page, so it may fail when running:",
 "이 페이지에 같은 대상이 여러 개라 실행할 때 실패할 수 있습니다:": "Picked, but there are several of the same on this page, so it may fail when running:",
 "열린 Edge 창에서 로그인한 뒤 Edge 창을 닫으세요(열려 있는 동안은 매크로를 시작할 수 없습니다).": "Sign in in the Edge window that opened, then close that window (you can't start a macro while it's open).",
 "보이는 텍스트:": "Visible text:",
 "이름표 텍스트:": "Label text:",
 "안내 글:": "Hint text:",
 "CSS 선택자:": "CSS selector:",
 "비우면 이 종류의 첫 번째 것 (예: 페이지의 첫 제목)": "Leave empty for the first one of this kind (e.g. the page's first heading)",
 "예: 로그인": "e.g. Sign in",
 "예: 이메일": "e.g. Email",
 "예: 검색어를 입력하세요": "e.g. Enter a search term",
 "예: submit-button": "e.g. submit-button",
 "예: #login-button 또는 h1": "e.g. #login-button or h1",
 "📋 명령을 복사했습니다. 명령 프롬프트에 붙여넣어 실행하세요.": "📋 Copied the command. Paste it into Command Prompt and run it.",
 "명령을 복사했습니다. 명령 프롬프트에 붙여넣어 실행하세요.": "Copied the command. Paste it into Command Prompt and run it.",
 "찾을 대상(버튼 이름·텍스트 등)을 입력해 주세요. 🎯 페이지에서 눌러 선택으로 채울 수도 있습니다.": "Enter the target to find (button name, text, etc.). You can also fill it by clicking on the page with 🎯.",
 "찾을 대상(버튼 이름·텍스트 등)을 입력해 주세요. 페이지에서 눌러 선택으로 채울 수도 있습니다.": "Enter the target to find (button name, text, etc.). You can also fill it by clicking on the page with .",
 "무엇인지(버튼·링크·입력란 등)를 선택해주세요.": "Pick what it is (button, link, input field, etc.).",
 "제한 시간은 0보다 큰 숫자여야 합니다.": "The time limit must be a number greater than 0.",
 "다룰 대상의 CSS 선택자를 입력해 주세요.": "Enter the CSS selector of the target.",
 "이동할 주소를 입력해 주세요.": "Enter the address to go to.",
 "실행할 자바스크립트를 입력해 주세요.": "Enter the JavaScript to run.",
 "결과를 저장할 변수 이름을 입력해 주세요.": "Enter the name of the variable to store the result in.",
 "🌐 브라우저 액션을 수정했습니다.": "🌐 Updated the browser action.",
 "브라우저 액션을 수정했습니다.": "Updated the browser action.",
 "🌐 브라우저 액션을 추가했습니다.": "🌐 Added a browser action.",
 "브라우저 액션을 추가했습니다.": "Added a browser action.",
 "기다릴 창의 제목이나 프로그램 이름을 입력해 주세요.": "Enter the title or program name of the window to wait for.",
 "다룰 창의 제목이나 프로그램 이름을 입력해 주세요.": "Enter the title or program name of the window to handle.",
 "최대 대기 시간은 0보다 크고 600초 이하로 입력해 주세요.": "Enter a max wait greater than 0 and no more than 600 seconds.",
 "프로그램 이름을 입력해 주세요 (예: notepad.exe).": "Enter the program name (e.g. notepad.exe).",
 "강제 종료는 프로그램에게 질문하지 않고 종료합니다. 저장하지 않은 내용은 사라집니다.": "Force quit ends the program without asking it. Unsaved work is lost.",
 "강제 종료로 만들기": "Make it a force quit",
 "⚙️ 프로그램 확인·종료 액션을 수정했습니다.": "⚙️ Updated the check/quit program action.",
 "프로그램 확인·종료 액션을 수정했습니다.": "Updated the check/quit program action.",
 "⚙️ 프로그램 확인·종료 액션을 추가했습니다.": "⚙️ Added a check/quit program action.",
 "프로그램 확인·종료 액션을 추가했습니다.": "Added a check/quit program action.",
 "지정한 영역: 1개": "Selected areas: 1",
 "저장할 파일 경로를 입력해 주세요.": "Enter the path of the file to save.",
 "저장할 영역을 지정해 주세요.": "Select the area to save.",
 "📸 화면 저장 액션을 수정했습니다.": "📸 Updated the save screen action.",
 "화면 저장 액션을 수정했습니다.": "Updated the save screen action.",
 "📸 화면 저장 액션을 추가했습니다.": "📸 Added a save screen action.",
 "화면 저장 액션을 추가했습니다.": "Added a save screen action.",
 "지금:": "Now:",
 "매크로를 저장하지 않아 ‘재부팅돼도 이어서’는 켜지 않았습니다. 저장한 뒤 이 창에서 다시 켜세요.": "The macro isn't saved, so 'continue after restart' wasn't turned on. Save it, then turn it on again in this window.",
 "로그인 뒤 다시 켜기를 켜지 못했습니다.": "Couldn't turn on \"turn back on after sign-in\".",
 "요일을 하나 이상 선택하세요.": "Pick at least one day.",
 "시각을 정하세요 (예: 09:00).": "Set a time (e.g. 09:00).",
 "예약 실패": "Schedule failed",
 "예약 실행을 맞추지 못했습니다.": "Couldn't set it to run at set times.",
 "(맨 앞 시각 대기의 시각을 변경했습니다)": "(changed the time of the first wait-until-time)",
 "🔁 저장했고, 재부팅돼도 로그인하면 1분 알린 뒤 이 예약을 자동으로 다시 켜 둡니다.": "🔁 Saved. Even after a restart, when you sign in it shows a notice for 1 minute, then turns this schedule back on by itself.",
 "저장했고, 재부팅돼도 로그인하면 1분 알린 뒤 이 예약을 자동으로 다시 켜 둡니다.": "Saved. Even after a restart, when you sign in it shows a notice for 1 minute, then turns this schedule back on by itself.",
 "• 지금 진행 중인 실행에는 다음에 ▶ 시작할 때부터 반영됩니다. 정지할 때는 F10.": "• For a run in progress, it applies from the next ▶ Start. Press F10 to stop.",
 "예약이 아직 OFF 상태입니다. 저장만으로는 실행되지 않습니다. 지금 ON으로 변경할까요?": "The schedule is still OFF. Saving alone doesn't make it run. Turn it ON now?",
 "• 켜 두면 지정한 시각에 실행하고, 다음 예약 시각까지 다시 대기합니다. 그동안 RUNNIVE를 켜 두세요. 정지할 때는 F10.": "• Once on, it waits until that time, runs, then waits for the next time. Keep RUNNIVE open meanwhile. Press F10 to stop.",
 "• 나중에 켜려면 ▶ 매크로 시작. 시각·요일을 변경하려면 이 버튼을 다시 누르세요.": "• To turn it on later, use ▶ Start macro. To change the time or days, press this button again.",
 "▶ 지금 켜 두기": "▶ Turn on now",
 "전송할 문구를 입력해 주세요.": "Enter the message to send.",
 "🔔 알림 액션을 수정했습니다.": "🔔 Updated the alert action.",
 "알림 액션을 수정했습니다.": "Updated the alert action.",
 "🔔 알림 액션을 추가했습니다.": "🔔 Added an alert action.",
 "알림 액션을 추가했습니다.": "Added an alert action.",
 "폴더 경로:": "Folder path:",
 "만들 폴더 경로:": "Folder path to create:",
 "읽을 파일:": "File to read:",
 "저장할 파일:": "File to write:",
 "이어 저장할 파일:": "File to append to:",
 "표 파일(CSV):": "Table file (CSV):",
 "원본 경로:": "Source path:",
 "이동할 원본:": "Source to move:",
 "삭제할 경로:": "Path to delete:",
 "확인할 경로:": "Path to check:",
 "열 (한 줄에 한 열):": "Columns (one per line):",
 "예: 바탕화면\\보고서 (폴더)": "e.g. Desktop\\Reports (folder)",
 "예: 파일크기": "e.g. file_size",
 "예: 명단": "e.g. names",
 "예: 결과": "e.g. result",
 "한 줄에 하나씩 저장됩니다 — 사이클 속성의 🔁 목록의 항목마다 반복에서 이 변수를 선택하면 항목마다 반복합니다.": "Stored one per line — choose this variable in 🔁 Repeat for each item in a list under cycle properties to repeat for each item.",
 "한 줄에 하나씩 저장됩니다 — 사이클 속성의 목록의 항목마다 반복에서 이 변수를 선택하면 항목마다 반복합니다.": "Stored one per line — choose this variable in Repeat for each item in a list under cycle properties to repeat for each item.",
 "여러 줄이면 사이클 속성의 🔁 목록의 항목마다 반복에서 이 변수를 선택해 줄마다 반복할 수 있습니다(리허설에서도 실제로 읽어 몇 줄인지 표시합니다).": "If it has several lines, choose this variable in 🔁 Repeat for each item in a list under cycle properties to repeat for each line (a rehearsal also really reads it and shows how many lines).",
 "여러 줄이면 사이클 속성의 목록의 항목마다 반복에서 이 변수를 선택해 줄마다 반복할 수 있습니다(리허설에서도 실제로 읽어 몇 줄인지 표시합니다).": "If it has several lines, choose this variable in Repeat for each item in a list under cycle properties to repeat for each line (a rehearsal also really reads it and shows how many lines).",
 "대상 경로를 입력해 주세요.": "Enter the target path.",
 "목적지 경로를 입력해 주세요.": "Enter the destination path.",
 "휴지통을 거치지 않고 영구 삭제합니다. 잘못 삭제해도 되돌릴 수 없습니다.": "Deletes permanently without going through the Recycle Bin. It can't be undone if deleted by mistake.",
 "영구 삭제로 만들기": "Make it a permanent delete",
 "📁 파일 작업 액션을 수정했습니다.": "📁 Updated the file task action.",
 "파일 작업 액션을 수정했습니다.": "Updated the file task action.",
 "📁 파일 작업 액션을 추가했습니다.": "📁 Added a file task action.",
 "파일 작업 액션을 추가했습니다.": "Added a file task action.",
 "파일을 선택하지 못했습니다.": "Couldn't pick the file.",
 "열 프로그램이나 파일의 경로를 입력해 주세요.": "Enter the path of the program or file to open.",
 "창을 기다릴 시간은 1~600초로 입력해 주세요.": "Enter a window wait time of 1–600 seconds.",
 "▶️ 프로그램 실행 액션을 수정했습니다.": "▶️ Updated the launch program action.",
 "▶ 프로그램 실행 액션을 수정했습니다.": "▶ Updated the launch program action.",
 "프로그램 실행 액션을 수정했습니다.": "Updated the launch program action.",
 "▶️ 프로그램 실행 액션을 추가했습니다.": "▶️ Added a launch program action.",
 "▶ 프로그램 실행 액션을 추가했습니다.": "▶ Added a launch program action.",
 "프로그램 실행 액션을 추가했습니다.": "Added a launch program action.",
 "실행할 명령을 입력해 주세요.": "Enter the command to run.",
 "🖥 명령 실행 액션을 수정했습니다.": "🖥 Updated the run command action.",
 "명령 실행 액션을 수정했습니다.": "Updated the run command action.",
 "🖥 명령 실행 액션을 추가했습니다.": "🖥 Added a run command action.",
 "명령 실행 액션을 추가했습니다.": "Added a run command action.",
 "없음(범위 밖 — ‘찾지 못하면’에서 선택한 동작을 실행합니다)": "None (out of range — goes to the not-found handling)",
 "찾을 텍스트를 입력해 주세요.": "Enter the text to find.",
 "추출할 정규식을 입력해 주세요.": "Enter the regex to extract with.",
 "몇 번째 조각인지는 숫자이거나 all이어야 합니다.": "Which piece must be a number or all.",
 "✂️ 텍스트 가공 액션을 수정했습니다.": "✂️ Updated the text tidy action.",
 "텍스트 가공 액션을 수정했습니다.": "Updated the text tidy action.",
 "전체 화면을 표시합니다.": "Shows the full screen.",
 "전체 화면을 검색합니다.": "Searches the full screen.",
 "이 영역 제외": "Remove this area",
 "🔍 화면 인식 클릭 수정": "🔍 Edit find & click",
 "화면 인식 클릭 수정": "Edit find & click",
 "찾을 이미지를 하나 이상 캡처하거나 지정하세요.": "Capture or choose at least one image to find.",
 "찾을 텍스트를 하나 이상 추가하세요.": "Add at least one text to find.",
 "수정에 실패했습니다.": "Edit failed.",
 "화면 인식 클릭 액션이 추가되었습니다.": "Find & click action added.",
 "추가에 실패했습니다:": "Couldn't add:",
 "접기": "Collapse",
 "· 재부팅 뒤 다시 켜는 예약도 수정한 내용으로 이어집니다": "· the schedule that turns back on after a restart continues with the edited version too",
 "저장에 실패했습니다.": "Save failed.",
 "파일 이름": "File name",
 "예: 아침 출근 체크 (한글·띄어쓰기 그대로 사용해도 됩니다)": "e.g. Morning check-in (spaces are fine)",
 "⚠️ 같은 이름의 매크로가 이미 있습니다. 저장하면 덮어씁니다.": "⚠️ A macro with the same name already exists. Saving will overwrite it.",
 "같은 이름의 매크로가 이미 있습니다. 저장하면 덮어씁니다.": "A macro with the same name already exists. Saving will overwrite it.",
 "예제는 그대로 두고 새 이름으로 저장합니다.": "The example stays as is; this saves it under a new name.",
 "저장 완료:": "Saved:",
 "매크로가 실행 중입니다. 닫으면 실행을 정지하고, 누르고 있던 키·마우스 버튼을 놓은 뒤 닫습니다.": "A macro is running. Closing stops the run, releases any held keys and mouse buttons, then closes.",
 "녹화 중입니다. 닫으면 지금까지 녹화한 동작은 매크로에 추가하지 않고 버립니다.": "Recording is in progress. Closing discards what you've recorded so far instead of adding it to the macro.",
 "매크로가 실행 중입니다": "A macro is running",
 "녹화 중입니다": "Recording in progress",
 "녹화한 동작을 아직 추가하지 않았습니다": "Recorded actions not added yet",
 "AI 작업이 실행 중입니다": "An AI job is running",
 "AI 이어가기 일정이 있습니다": "There are hand-off-to-AI schedules",
 "현재 작업 중인 내용이 있습니다. 새 매크로를 열기 전에 지금 작업을 저장하시겠습니까?": "You have unsaved work. Save it before opening a new macro?",
 "💾 저장 후 새로 만들기": "💾 Save and create new",
 "저장 후 새로 만들기": "Save and create new",
 "새 매크로를 열지 못했습니다.": "Couldn't open a new macro.",
 "불러오기 실패": "Load failed",
 "저장에 실패해서 불러오기를 취소합니다.": "Saving failed, so loading was canceled.",
 "패키지를 만들지 못했습니다.": "Couldn't create the package.",
 "글에 적혀 있던 저장한 보안 키와 같은 텍스트는 가렸습니다 - 받는 PC에서 🔐 보안 키 보관함에 보안 키를 저장하고, 가린 위치에 ${비밀:이름}을 입력하세요.": "Text matching your secrets was masked — the recipient should replace it with 🔐 secrets.",
 "패키지가 너무 큽니다(40MB까지).": "The package is too large (40 MB max).",
 "패키지를 열지 못했습니다.": "Couldn't open the package.",
 "다른 이름으로 따로 저장": "Save separately under another name",
 "지금 것은 🕘 버전에 남고, 📍 PC마다 다른 값으로 표시한 변수는 이 PC의 값을 그대로 유지합니다.": "The current one stays in 🕘 Versions, and variables marked 📍 per-PC keep this PC's values.",
 "지금 것은 버전에 남고, PC마다 다른 값으로 표시한 변수는 이 PC의 값을 그대로 유지합니다.": "The current one stays in Versions, and variables marked per-PC keep this PC's values.",
 "📦 같은 작업의 이전 버전": "📦 An older edition of the same task",
 "같은 작업의 이전 버전": "An older edition of the same task",
 "이전 버전으로 복원": "Go back to older edition",
 "📦 이미 받은 버전": "📦 Edition already received",
 "이미 받은 버전": "Edition already received",
 "다시 받아 변경": "Receive again and replace",
 "📦 같은 작업의 새 버전": "📦 A new edition of the same task",
 "같은 작업의 새 버전": "A new edition of the same task",
 "새 버전": "new edition",
 "새 버전으로 변경할까요?": "Switch to the new edition?",
 "새 버전으로 변경": "Switch to new edition",
 "· ⌨️ 키보드 입력 있음": "· has ⌨️ keyboard input",
 "되돌리기 어려운 동작(명령·파일 삭제·강제 종료)은 없습니다. 그래도 저장한 뒤 🔍 리허설부터 실행해 보세요.": "There are no hard-to-undo actions (commands, file deletion, force quit). Still, run 🔍 Rehearsal first after saving.",
 "되돌리기 어려운 동작(명령·파일 삭제·강제 종료)은 없습니다. 그래도 저장한 뒤 리허설부터 실행해 보세요.": "There are no hard-to-undo actions (commands, file deletion, force quit). Still, run Rehearsal first after saving.",
 "🖥 실행하는 명령": "🖥 Commands it runs",
 "실행하는 명령": "Commands it runs",
 "📁 파일 삭제·이동·덮어쓰기": "📁 Deletes, moves or overwrites files",
 "파일 삭제·이동·덮어쓰기": "Deletes, moves or overwrites files",
 "🌐 웹 스크립트 실행": "🌐 Runs web scripts",
 "웹 스크립트 실행": "Runs web scripts",
 "⛔ 강제 종료하는 프로그램": "⛔ Programs it force-quits",
 "강제 종료하는 프로그램": "Programs it force-quits",
 "🤖 화면을 AI 회사로 전송하는 AI 판단": "🤖 AI decisions that send the screen to an AI company",
 "화면을 AI 회사로 전송하는 AI 판단": "AI decisions that send the screen to an AI company",
 "🌐 웹에서 하는 일": "🌐 What it does on the web",
 "웹에서 하는 일": "What it does on the web",
 "▶️ 실행하는 프로그램": "▶️ Programs it launches",
 "▶ 실행하는 프로그램": "▶ Programs it launches",
 "실행하는 프로그램": "Programs it launches",
 "🔔 외부로 전송하는 알림": "🔔 Alerts it sends out",
 "외부로 전송하는 알림": "Alerts it sends out",
 "🔐 등록이 필요한 보안 키(이 PC에 없음)": "🔐 Secrets needed (not on this PC)",
 "등록이 필요한 보안 키(이 PC에 없음)": "Secrets needed (not on this PC)",
 "📷 녹화 클릭 위치 이미지": "📷 Pictures of recorded click spots",
 "녹화 클릭 위치 이미지": "Pictures of recorded click spots",
 "🤖 기타 AI 판단": "🤖 Other AI decisions",
 "기타 AI 판단": "Other AI decisions",
 "📌 고정한 답": "📌 Locked answers",
 "고정한 답": "Locked answers",
 "저장할 이름을 입력해 주세요.": "Enter a name to save it as.",
 "📍 이 PC 값을 유지한 변수:": "📍 Variables that kept this PC's values:",
 "이 PC 값을 유지한 변수:": "Variables that kept this PC's values:",
 "패키지의 버전": "Package edition",
 "지금 열어 볼까요?": "Open it now?",
 "📦 변경함": "📦 Switched",
 "변경함": "Switched",
 "📥 가져오기 완료": "📥 Import done",
 "가져오기 완료": "Import done",
 "이름이 일치하는 작업이 없습니다.": "No tasks match that name.",
 "저장된 작업이 없습니다. 매크로를 💾 저장하면 여기서 열고, 🕘 버전으로 복원하고, 🎹 단축키를 정할 수 있습니다.": "No saved tasks. Once you 💾 save a macro, you can open it here, go back with 🕘 Versions, and set a 🎹 shortcut.",
 "저장된 작업이 없습니다. 매크로를 저장하면 여기서 열고, 버전으로 복원하고, 단축키를 정할 수 있습니다.": "No saved tasks. Once you save a macro, you can open it here, go back with Versions, and set a shortcut.",
 "F10 또는": "F10 or",
 "🎹 매크로 단축키": "🎹 Macro shortcut",
 "매크로 단축키": "Macro shortcut",
 "ctrl·alt·shift를 섞은 조합(예: ctrl+alt+1)이나 F11·F12 같은 기능 키로 정하세요. 키는 다른 프로그램에도 그대로 전달됩니다.": "Use a combination with ctrl, alt or shift (e.g. ctrl+alt+1) or a function key like F11 or F12. The key is still passed on to other programs.",
 "• 단축키는 RUNNIVE가 켜져 있을 때만 작동합니다. 창을 최소화해도 작동하지만, 창을 닫으면 작동하지 않습니다.": "• RUNNIVE must be open for it to work — minimizing the window is fine, but closing it with X quits RUNNIVE and the shortcut stops too.",
 "예: ctrl+alt+1": "e.g. ctrl+alt+1",
 "🗑 단축키 삭제": "🗑 Remove shortcut",
 "단축키 삭제": "Remove shortcut",
 "단축키를 정하지 못했습니다": "Couldn't set the shortcut",
 "Windows 작업 스케줄러의 \"프로그램 시작\"이나 배치 파일에 추가하면 이 매크로를 실행합니다.": "Put it in \"Start a program\" in Windows Task Scheduler or in a batch file to run this macro.",
 "RUNNIVE 폴더를 이동하면 명령을 다시 복사하세요. RUNNIVE가 켜져 있지 않으면 먼저 켭니다. 처음 한 번은 RUNNIVE 화면에서 승인해야 시작하니, 등록하기 전에 명령 프롬프트에서 한 번 실행해 승인해 두세요(내용이 그대로면 다시 확인하지 않습니다).": "If you move the RUNNIVE folder, copy the command again. If RUNNIVE isn't open, it starts it first. The very first time it needs your approval in the RUNNIVE window, so run it once in Command Prompt and approve it before scheduling (it won't ask again if nothing changed).",
 "실행하는 동안에는 마우스·키보드가 움직이니 PC를 사용하지 않는 시간에 예약하세요.": "The mouse and keyboard move while it runs, so schedule it for when you're not using the PC.",
 "📋 명령줄로 실행": "📋 Run from command line",
 "명령줄로 실행": "Run from command line",
 "자동 복사가 안 됐습니다. 아래 명령을 직접 복사해 주세요.": "Auto-copy didn't work. Copy the command below yourself.",
 "저장한 보안 키가 없습니다.": "No saved secrets.",
 "암호화 안 됨": "Not encrypted",
 "다른 PC나 다른 Windows 계정에서 저장한 값이라 이 PC에서는 사용할 수 없습니다. 같은 이름으로 다시 저장하세요.": "Saved on another PC or Windows account, so it can't be used on this PC. Save it again under the same name.",
 "이 PC에서 풀 수 없음": "Can't unlock on this PC",
 "이름과 값을 모두 입력하세요.": "Enter both a name and a value.",
 "보안 키 삭제": "Delete secret",
 "상태를 읽지 못했습니다.": "Couldn't read the status.",
 "설치 안 됨": "Not installed",
 "모델 필요": "Model needed",
 "로그인 필요": "Sign-in needed",
 "PC 안 AI 주소": "On-PC AI address",
 "모델 (예: gemma3)": "Model (e.g. gemma3)",
 "PC 안 AI 모델": "On-PC AI model",
 "RUNNIVE가 그린 시험 이미지(4 + 3 = ?)로 한 번 확인합니다. 실제 화면은 전송하지 않습니다.": "Asks once using a test picture RUNNIVE draws (4 + 3 = ?). Your real screen isn't sent.",
 "시험 질문": "Test question",
 "설치·로그인이 끝나야 켤 수 있습니다": "Can be turned on once installation and sign-in are done",
 "PC 안 AI에게 질문하는 기능을 켭니다. 이 실행기를 선택한 AI 판단 조건에서는 판단 순간의 화면을 이 PC의 AI 프로그램(127.0.0.1)으로만 전송하며 PC 외부로 전송되지 않습니다. 판단 정확도는 모델에 따라 다르므로 리허설과 첫 실행을 지켜보세요.": "Turns on asking the on-device AI. For AI decision conditions using this runner, the screen at decision time is sent only to the AI program on this PC (127.0.0.1) and never leaves the PC. Accuracy varies by model, so monitor rehearsal and the first run.",
 "창 없이 질문 켜기": "Turn on ask without a window",
 "PC 안 AI 설정을 저장했습니다.": "On-PC AI settings saved.",
 "제한 시간은 15~600초로 입력하세요.": "Enter a time limit of 15–600 seconds.",
 "제한 시간을 저장했습니다.": "Time limit saved.",
 "시험 이미지로 질문하는 중 (처음에는 10초 넘게 걸릴 수 있습니다)": "Asking with the test picture... (it can take over 10 seconds the first time)",
 "답을 받지 못했습니다.": "Didn't get an answer.",
 "연결됨": "Connected",
 "연결하는 중": "Connecting",
 "다시 연결하는 중": "Reconnecting",
 "아직 없음": "None yet",
 "받음": "Received",
 "검사 중": "Checking",
 "시작 중": "Starting",
 "적용됨": "Applied",
 "확인 필요": "Needs checking",
 "배포": "Deploy",
 "재개": "Resume",
 "등록하지 못했습니다.": "Couldn't register.",
 "화면을 보며 판단": "Decided by looking at the screen",
 "저장된 실패 자료로 판단": "Decided from saved failure data",
 "(적지 않음)": "(not given)",
 "⚠ 이 수정안은 적용할 수 없습니다:": "⚠ This fix can't be applied:",
 "이 수정안은 적용할 수 없습니다:": "This fix can't be applied:",
 "추가됨:": "Added:",
 "변경됨:": "Changed:",
 "삭제됨:": "Removed:",
 "실행 순서가 변경됩니다.": "The run order changes.",
 "전체 설정:": "Overall settings:",
 "변경되는 항목이 없습니다.": "Nothing changes.",
 "AI가 제안한 대로 매크로를 수정합니다. 지금 상태는 버전으로 남으니 되돌릴 수 있습니다.": "Edits the macro as the AI suggested. The current state is kept as a version, so you can go back.",
 "AI 수정안 적용": "Apply AI fix",
 "리허설하지 못했습니다.": "Couldn't rehearse.",
 "적용했습니다. 되돌리려면 저장 목록의 🕘를 누르세요.": "Applied. To undo, click 🕘 in the saved list.",
 "적용했습니다. 되돌리려면 저장 목록의 를 누르세요.": "Applied. To undo, click in the saved list.",
 "취소했습니다. 매크로는 그대로입니다.": "Canceled. The macro is unchanged.",
 "처리하지 못했습니다.": "Couldn't process it.",
 "불러오는 중": "Loading…",
 "이 매크로를 저장하거나 AI가 수정하면 그 직전 모습이 여기 쌓입니다.": "Each time this macro is saved or edited by AI, the state just before is kept here.",
 "저장하기 직전 모습": "Just before saving",
 "복원 직전 모습": "Just before going back",
 "사용자(앱에서)": "Me (in the app)",
 "이 버전으로 복원하면 현재 매크로와 다른 점을 확인합니다": "See what would change from now if you go back to this edition",
 "🔍 다른 점": "🔍 Differences",
 "다른 점": "Differences",
 "이 시점으로": "Go back to this point",
 "이 버전:": "This version:",
 "보안 키를 삭제하지 못했습니다.": "Couldn't delete the secret.",
 "(줄 없음)": "(no lines)",
 "지금과 같습니다.": "Same as now.",
 "읽는 중": "Reading…",
 "이 버전을 읽지 못했습니다.": "Couldn't read this edition.",
 "복원하면 변경되는 항목:": "What changes if you go back:",
 "이 시점의 내용으로 복원합니다. 지금 상태는 버전으로 남으니 다시 돌아올 수 있습니다.": "Goes back to the content at this point. The current state is kept as a version, so you can come back.",
 "(저장하지 않은 변경은 ↩ 실행 취소로 복원할 수 있습니다).": "(unsaved changes can be brought back with ↩ Undo).",
 "되돌리지 못했습니다.": "Couldn't go back.",
 "되돌렸습니다 — 파일에도 바로 저장됐습니다(따로 저장하지 않아도 됩니다). 마음이 바뀌면 🕘에서 다시 돌아올 수 있습니다.": "Went back — it's saved to the file right away too (no need to save separately). If you change your mind, you can come back from 🕘.",
 "되돌렸습니다 — 파일에도 바로 저장됐습니다(따로 저장하지 않아도 됩니다). 마음이 바뀌면 에서 다시 돌아올 수 있습니다.": "Went back — it's saved to the file right away too (no need to save separately). If you change your mind, you can come back from .",
 "값 수정": "Edit value",
 "📍 PC마다 다른 값(켜짐) - 패키지 새 버전으로 변경해도 이 PC의 값을 유지합니다. 눌러서 끄기": "📍 Per-PC value (on) — keeps this PC's value even when switching to a new package edition. Click to turn off",
 "PC마다 다른 값(켜짐) - 패키지 새 버전으로 변경해도 이 PC의 값을 유지합니다. 눌러서 끄기": "Per-PC value (on) — keeps this PC's value even when switching to a new package edition. Click to turn off",
 "PC마다 다른 값으로 표시(회사 코드·경로처럼 PC마다 다른 값)": "Mark as a per-PC value (values that differ by PC, like company codes or paths)",
 "현재값": "Current value",
 "표시를 변경하지 못했습니다": "Couldn't change the mark",
 "변수 값 수정": "Edit variable value",
 "텍스트를 입력하세요": "Enter text",
 "숫자만 입력": "Numbers only",
 "올바른 숫자를 입력해주세요.": "Enter a valid number.",
 "입력 오류": "Input error",
 "변수명을 입력하세요.": "Enter a variable name.",
 "유효한 숫자를 입력하세요.": "Enter a valid number.",
 "삭제하면 이 변수를 사용하던 조건은 항상 거짓이 되고, 텍스트에 입력해둔": "If you delete it, conditions that used this variable are always false, and text that has",
 "변수 삭제": "Delete variable",
 "(액션 없음)": "(no actions)",
 "처음부터 재시작": "Restart from the beginning",
 "사이클 순서 변경": "Change cycle order",
 "타겟 액션 완료 후 종료": "Stop after the target action",
 "현재 사이클 완료 후 종료": "Stop after the current cycle",
 "이 사이클 중단": "Break the current cycle",
 "지정된 액션 실행": "Run a chosen action",
 "건너뛰기": "Skip",
 "지정한 좌표를 좌클릭 또는 우클릭합니다.": "Left- or right-clicks the given coordinates.",
 "다중": "Multi",
 "여러 좌표에 같은 종류의 동작(좌/우클릭 또는 스크롤)을 순서대로 적용합니다. \"x,y x,y ...\" 형식으로 입력하세요.": "Applies the same kind of action (left/right click or scroll) to several coordinates in order. Enter them as \"x,y x,y ...\".",
 "드래그 시작 X:": "Drag start X:",
 "→ 끝 X:": "→ end X:",
 "소요시간(초):": "Duration (s):",
 "시작 좌표에서 끝 좌표까지 드래그합니다.": "Drags from the start coordinates to the end coordinates.",
 "강도:": "Amount:",
 "고정 위치에서 스크롤 (해제 시 현재 마우스 위치에서)": "Scroll at a fixed position (when off, at the current mouse position)",
 "지정한 좌표에서 스크롤합니다. 체크를 해제하면 X/Y는 무시하고 실행 시점의 마우스 위치에서 스크롤합니다(#22 D).": "Scrolls at the given coordinates. When unchecked, X/Y are ignored and it scrolls at the mouse position at run time (#22 D).",
 "키보드 키를 누릅니다. 조합키는 체크박스로 선택하세요.": "Presses a keyboard key. Choose modifier keys with the checkboxes.",
 "랜덤": "Random",
 "바로 위 액션 다음에 지정한 시간만큼 대기합니다. 랜덤을 선택하면 매번 최소~최대 사이 임의의 시간만큼, 수열을 선택하면 반복할 때마다 등차/등비/커스텀 배열을 따라 점점 변하는 시간만큼 대기합니다.": "Waits the given time after the action right above. With Random it waits a random time between min and max each time; with Sequence it waits a time that changes on each repeat following an arithmetic, geometric or custom list.",
 "최소:": "Min:",
 "등차수열": "Arithmetic sequence",
 "등비수열": "Geometric sequence",
 "커스텀 배열": "Custom list",
 "값(초, 쉼표 구분):": "Values (s, comma-separated):",
 "시작(초):": "Start (s):",
 "변화량(초):": "Change (s):",
 "↻ 바로 위 액션 반복": "↻ Repeat the action above",
 "바로 위 액션을 지정한 횟수(또는 시간) 동안 반복합니다. 반복 사이의 간격은 바로 아래 대기 블록으로 설정하세요.": "Repeats the action right above for the given count (or time). Set the gap between repeats with the wait block right below.",
 "동안": "for",
 "사이클 시작 바로 아래에 하나만 놓으면, 안에 있는 동작들을 지정한 횟수(또는 시간) 동안 반복합니다.": "Place just one right below the cycle start to repeat the actions inside for the given count (or time).",
 "🧩 분할된 녹화:": "🧩 Split recording:",
 "분할된 녹화:": "Split recording:",
 "화면 녹화 분할": "Split screen recording",
 "화면 녹화를 분할해서 만들어진 여러 동작을 하나로 묶어 표시합니다 (실행에는 영향이 없는 순수 표시용 묶음입니다).": "Groups the actions made by splitting a screen recording into one for display (display-only; it doesn't affect running).",
 "🔄 사이클 시작:": "🔄 Cycle start:",
 "사이클 시작:": "Cycle start:",
 "하나의 사이클을 나타냅니다. 안에 액션 블록을 순서대로 추가하세요.": "Represents one cycle. Put action blocks inside in order.",
 "⚙️ 사이클 설정 열기 (반복/간격)": "⚙️ Open cycle settings (repeat/interval)",
 "사이클 설정 열기 (반복/간격)": "Open cycle settings (repeat/interval)",
 "📝 텍스트(OCR)": "📝 Text (OCR)",
 "텍스트(OCR)": "Text (OCR)",
 "🔢 변수 비교": "🔢 Compare variable",
 "변수 비교": "Compare variable",
 "감지 방식:": "Detection:",
 "상시": "Always",
 "나타날 때": "When it appears",
 "사라질 때": "When it disappears",
 "감지할 조건입니다. \"조건이 감지되면\" 블록의 소켓에 연결하세요. 감지 방식: 상시=계속 참인 동안 계속 발동, 나타날 때/사라질 때=그 순간에 1번만 발동(시간 조건에는 적용되지 않음).": "The condition to detect. Plug it into the socket of a \"When the condition is detected\" block. Detection: Always = keeps firing while true; When it appears/disappears = fires once at that moment (not for time conditions).",
 "하나라도(OR)": "Any (OR)",
 "전부(AND)": "All (AND)",
 "캡처하려면 클릭": "Click to capture",
 "변수1": "var1",
 "시각(HH:MM:SS):": "Time (HH:MM:SS):",
 "날짜(YYYY-MM-DD):": "Date (YYYY-MM-DD):",
 "서버 시간 동기화 URL(선택):": "Server time sync URL (optional):",
 "🔔 조건이 감지되면": "🔔 When the condition is detected",
 "조건이 감지되면": "When the condition is detected",
 "감지 후:": "After detection:",
 "최대 대기(0=무한):": "Max wait (0 = forever):",
 "시간 초과 시:": "On timeout:",
 "그러면": "Then",
 "조건이 감지될 때까지 대기했다가, 감지되면 안의 동작을 실행하고 계속 진행합니다. 최대 대기 시간을 넘기면 \"시간 초과 시\" 동작이 대신 적용됩니다(0이면 무한정 대기). \"사이클 순서 변경\"·\"지정된 액션 실행\"·\"변수 조작\"을 선택하면 추가 설정 줄이 나타납니다.": "Waits until the condition is detected, then runs the actions inside and keeps going. If the max wait passes, the \"On timeout\" action applies instead (0 waits forever). Choosing \"Change cycle order\", \"Run a chosen action\" or \"Variable edit\" shows an extra settings row.",
 "↳ 변수": "↳ Variable",
 "↳ 순서(예: 2-3-1)": "↳ Order (e.g. 2-3-1)",
 "시간(초)": "Time (s)",
 "↳ 실행할 액션": "↳ Action to run",
 "을(를)": "",
 "로 설정": "set to",
 "변수 값을 지정한 값으로 설정합니다.": "Sets the variable to the given value.",
 "더하기": "Add",
 "곱하기": "Multiply",
 "나머지": "Remainder",
 "변수의 현재 값에 더하기·빼기·곱하기·나누기·나머지를 적용합니다.": "Applies add, subtract, multiply, divide or remainder to the variable's current value.",
 "결과": "Result",
 "등록 변수를 ${변수명}으로 참조해 안전한 계산식의 결과를 저장합니다.": "Refers to registered variables as ${variable_name} and stores the result of a safe formula.",
 "▶ 실행 순서 — 전체": "▶ Run order — all",
 "매크로가 실제로 실행하는 순서입니다. \"사이클 실행\" 블록을 위에서부터 순서대로 추가하세요. 여기 추가하지 않은 사이클은 실행되지 않습니다.": "The order the macro actually runs. Put \"Run cycle\" blocks in from the top. Cycles not placed here don't run.",
 "사이클 실행:": "Run cycle:",
 "(사이클 없음)": "(no cycles)",
 "번, 다음까지 대기:": "times, wait before next:",
 "실행 순서에서 이 사이클을 지정한 횟수만큼 실행하고, 다음 항목으로 넘어가기 전 지정한 시간만큼 대기합니다(반복 1번·대기 0이면 기존과 동일).": "Runs this cycle the given number of times in the run order and waits the given time before moving to the next item (repeat 1 and wait 0 behaves as before).",
 "👁️ 감시:": "👁️ Watch:",
 "감시:": "Watch:",
 "백그라운드 감시 (다른 항목과 동시 진행, 위치 무관)": "Background watch (runs alongside other items, position doesn't matter)",
 "감지 시 실행:": "Run on detection:",
 "특정 사이클": "A specific cycle",
 "특정 액션": "A specific action",
 "실행 순서 중 이 위치에서 조건을 기다립니다(백그라운드 감시면 위치와 무관하게 매크로 실행 내내 병렬로 감시). 감지되면 \"감지 시 실행\" 대상을 실행한 뒤 \"감지 후\" 동작을 적용합니다.": "Waits for the condition at this spot in the run order (a background watch runs in parallel for the whole macro, wherever it is). Once detected, it runs the \"Run on detection\" target and then applies the \"After detection\" action.",
 "↳ 사이클": "↳ Cycle",
 "↳ 액션": "↳ Action",
 "↳ 최대 대기(0=무한):": "↳ Max wait (0 = forever):",
 "고급 설정 사용 중 — 클릭하여 고급 모드에서 수정": "Uses advanced settings — click to edit in advanced mode",
 "사용자 지정 순서(order=) 사용 중 — 클릭하여 고급 모드에서 수정": "Uses a custom order (order=) — click to edit in advanced mode",
 "이 사이클은 사용자 지정 순서(order=)로 실행되므로 블록 모드에서 수정할 수 없습니다. 액션 설정은 고급 모드에서, 순서는 스크립트 모드에서 수정하세요.": "This cycle runs in a custom order (order=), so it can't be edited in block mode. Edit action settings in advanced mode and the order in script mode.",
 "이 항목은 블록 모드가 지원하지 않는 고급 설정(랜덤/수열 대기, 고급 트리거 옵션 등)을 사용하고 있어 여기서 수정할 수 없습니다. 데이터는 그대로 안전하게 보존되며, 고급 모드에서 계속 수정할 수 있습니다.": "This item uses advanced settings block mode doesn't support (random/sequence waits, advanced trigger options, etc.), so it's locked here. The data is kept safely as is, and you can keep editing it in advanced mode.",
 "⏹️ 좌표 수정 종료": "⏹️ Stop editing coordinates",
 "좌표 수정 종료": "Stop editing coordinates",
 "이 액션은 어떤 사이클에서도 사용되지 않습니다.": "This action isn't used in any cycle.",
 "사용 중인 사이클": "Cycles using it",
 "사용 현황": "Usage",
 "좌표 편집 시작 실패": "Couldn't start coordinate editing",
 "실행 순서 (전체 실행 관리)": "Run order (Run plan)",
 "이 항목은 고급 설정을 사용하고 있어 블록 모드에서는 수정할 수 없습니다.": "This item uses advanced settings, so it can't be edited in block mode.",
 "고급 모드로 이동할까요? (데이터는 그대로 보존됩니다)": "Go to advanced mode? (The data is kept as is)",
 "고급 모드로 이동": "Go to advanced mode",
 "한/영": "Han/Eng",
 "음량 올림": "Volume up",
 "음량 내림": "Volume down",
 "음소거": "Mute",
 "재생/일시정지": "Play/Pause",
 "다음 곡": "Next track",
 "이전 곡": "Previous track",
 "재생 정지": "Stop media",
 "위로 스크롤": "Scroll up",
 "아래로 스크롤": "Scroll down",
 "드래그 시작": "Drag start",
 "드래그 끝": "Drag end",
 "한글": "Korean",
 "한글이면": "If Korean",
 "마우스 이동 경로": "Mouse move path",
 "녹화한 동작의 화면 위치": "Screen positions of recorded actions",
 "끝": "End",
 "목록 보기 방식": "List view",
 "종류별 선택 (숫자는 원본 이벤트 수)": "Select by kind (numbers are original event counts)",
 "숫자는 원본 이벤트 수입니다": "Numbers are original event counts",
 "정리된 보기": "Tidy view",
 "원본 이벤트": "Original events",
 "종류별 선택": "Select by kind",
 "선택만 해제합니다(녹화는 변경하지 않습니다)": "Only clears the selection (the recording stays)",
 "선택만 해제": "Clear selection only",
 "선택 없음": "Nothing selected",
 "원본 이벤트 접기": "Collapse original events",
 "원본 이벤트 펼치기": "Expand original events",
 "제외됨": "Left out",
 "번호": "No.",
 "동작": "Action",
 "이벤트가 없습니다.": "No events.",
 "표시할 것": "Show",
 "위치 보기에 보일 범위": "Range shown on the position map",
 "녹화한 동작이 있는 부분만 확대합니다": "Zooms in on just the part with recorded actions",
 "모니터 화면 전체에서의 위치를 표시합니다": "Shows where it is on the whole monitor",
 "화면 위치": "Screen position",
 "선택한 것만": "Selected only",
 "중요 행동": "Key actions",
 "표시 범위": "Range",
 "동작 부분": "Action area",
 "이동 경로": "Move path",
 "목록이나 화면 위치에서 행동을 선택하면 여기에 자세히 보입니다.": "Pick an action in the list or on the screen map to see its details here.",
 "경로": "Path",
 "포함": "Included",
 "실패하면 다시 시도가 켜져 있지만 확인할 조건이 없어, 실행할 때 재시도 없이 한 번만 실행합니다": "Retry on failure is on but there's no condition to check, so it runs once without retrying",
 "재시도 설정(횟수·시간)이 잘못돼 실행할 때 재시도 없이 한 번만 실행합니다": "The retry settings (count/time) are invalid, so it runs once without retrying",
 "이 사이클 중단": "Exit the current cycle",
 "그대로 계속": "Just continue",
 "사라지는지": "disappears",
 "나타나는지": "appears",
 "사용자 지정 실행 순서에 없어 실행되지 않습니다": "Not in the custom run order, so it doesn't run",
 "이전 형식 액션": "Old-style action",
 "이전 형식(텍스트만 있는) 액션이라 실행할 때 건너뜁니다": "Old-style (text-only) action, so it's skipped when running",
 "알 수 없는 액션이라 실행할 때 건너뜁니다": "Unknown action, so it's skipped when running",
 "안 되면": "If not",
 "변수 조작(변수명 없음 - 아무것도 안 함)": "Variable edit (no variable name — does nothing)",
 "녹화 묶음 시작": "Recording group start",
 "녹화 묶음 끝": "Recording group end",
 "가리키는 액션이 없어(삭제됨) 실행할 때 건너뜁니다": "The action it points to is gone (deleted), so it's skipped when running",
 "종류 없음": "No type",
 "다시 시도": "Retries",
 "정지 가능": "Can stop",
 "처음으로": "To start",
 "중단함": "Exits",
 "먼저 실행(저장된 대상이 없어 기본값)": "Runs first (default, no saved target)",
 "감지되면 먼저(저장된 대상이 없어 기본값)": "First on detection (default, no saved target)",
 "감지되면 먼저": "First on detection",
 "↺ 다시 시도": "↺ Retry",
 "⏹ 정지 가능": "⏹ Can stop",
 "↻ 처음으로": "↻ To start",
 "⤴ 사이클 중단함": "⤴ Exits cycle",
 "⏸ 대기": "⏸ Waits",
 "대기 트리거": "Wait trigger",
 "사이클 관리의 액션 번호": "Action number in cycle management",
 "사용자 지정 순서로 실행:": "Runs in custom order:",
 "실행되지 않는 액션": "Actions that don't run",
 "액션이 없습니다": "No actions",
 "사이클 설정:": "Cycle settings:",
 "펼치기": "Expand",
 "실행 설정": "Run settings",
 "사이클 열기": "Open cycle",
 "⏸ 대기 트리거": "⏸ Wait trigger",
 "전체 실행 관리에서 이 감시 보기": "View this watch in the Run plan",
 "트리거가 실행함": "Run by a trigger",
 "어디서도 실행되지 않음": "Not run from anywhere",
 "대기하는 위치": "Where it waits",
 "정지하거나 중단하는 위치": "Where it stops or exits",
 "전체 실행 관리에서 사이클이나 대기 트리거를 추가하면 여기에 순서대로 표시됩니다.": "Cycles and wait triggers you add in the Run plan show up here in order.",
 "전체 실행 관리로": "To the Run plan",
 "백그라운드 감시가 없습니다.": "No background watches.",
 "(창 제목 없음)": "(no window title)",
 "지정한 시각마다 한 번씩 (중지할 때까지)": "Once at each set time (until stopped)",
 "설정을 읽을 수 없음": "Can't read the settings",
 "이 항목이 확인하는 조건(시각·값 등)을 수정합니다": "Edits the condition this line looks at (time, value, etc.)",
 "조건 수정": "Edit condition",
 "조건 분기·감시가 실행": "Run by a branch or watch",
 "실행할 때 건너뜀": "Skipped when running",
 "이 매크로의 클릭·입력을 정한 창 안에서만 하게 합니다 — 다른 창이 앞에 와도 잘못된 위치에 입력되지 않습니다": "Makes this macro click and type only inside a set window — even if another window comes to the front, nothing gets typed in the wrong place",
 "눌러서 반복할 줄로 선택": "Click to pick lines to repeat",
 "(다른 사이클의 줄이라 새로 선택했습니다)": "(picked again because it was a line from another cycle)",
 "실행되는 동작 줄을 하나 이상 선택해 주세요.": "Pick at least one action line that runs.",
 "이미 반복이 설정된 사이클은 선택할 수 없습니다 — 그 사이클은 ‘반복·대기 수정’으로 수정하세요.": "A cycle that already repeats can't be picked — change it with ‘Edit repeat & wait’.",
 "2 이상": "2 or more",
 "이름(선택)": "Name (optional)",
 "묶은 사이클 이름(선택)": "Name of the grouped cycle (optional)",
 "번 반복": "times",
 "묶기": "Group",
 "취소": "Cancel",
 "시각 수정": "Edit time",
 "전체 실행 관리 탭으로 이동해 수정": "Go to this line in the Run plan tab to edit it",
 "이 대기를": "this wait",
 "이 매크로는 액션 목록에 표시할 수 없습니다. 내용은 변경되지 않았고 매크로는 정상적으로 실행됩니다.": "This macro can't be drawn as one list, so it isn't shown here. Its contents stay as they are and it runs as before.",
 "고급 보기에서 편집하세요:": "Edit it in the advanced view:",
 "🗺 실행 지도에서 전체 보기": "🗺 See it all in the Run map",
 "실행 지도에서 전체 보기": "See it all in the Run map",
 "전체 실행 탭": "Run plan tab",
 "🔁 전체 반복:": "🔁 Repeat all:",
 "전체 반복:": "Repeat all:",
 "실행 순서가 비어 있어 ▶ 시작해도 아무것도 실행되지 않습니다.": "The run order is empty, so nothing runs even if you press ▶ Start.",
 "전체 실행 탭에서 추가": "Add in the Run plan tab",
 "↺ 끝까지 실행하면 처음으로 돌아가": "↺ At the end, goes back to the top and",
 "다음 시각을 기다립니다": "waits for the next time",
 "다시 실행합니다": "does it again",
 "조건 분기·감시가 따로 실행하는 부분": "Parts run separately by branches or watches",
 "👁 실행하는 동안 백그라운드에서 감시": "👁 Watches in the background the whole run",
 "실행하는 동안 백그라운드에서 감시": "Watches in the background the whole run",
 "👁 감시:": "👁 Watch:",
 "실행 순서에 없어 실행되지 않는 사이클": "Cycles not in the run order, so they don't run",
 "켜짐": "On",
 "📌 붙이기": "📌 Attach",
 "붙이기": "Attach",
 "따로 열려 있는 브라우저 창을 이 패널 안에 다시 표시합니다": "Puts the separate floating browser window back into this panel",
 "요청에 실패했습니다.": "The request failed.",
 "켜고 열기": "Start and open",
 "켜는 과정 기록": "Startup log",
 "여는 중입니다.": "Opening…",
 "브라우저를 켜고 여는 중입니다.": "Starting and opening the browser…",
 "RUNNIVE 끌 때까지 ›": "Until RUNNIVE closes ›",
 "계속 ›": "Continue ›",
 "RUNNIVE 브라우저를 꺼 두었습니다. ⚙️ 설정 → 실행 → RUNNIVE 브라우저에서 켤 수 있습니다.": "The RUNNIVE browser is turned off. You can turn it on in ⚙️ Settings → Run → RUNNIVE browser.",
 "RUNNIVE 브라우저를 꺼 두었습니다. 설정 → 실행 → RUNNIVE 브라우저에서 켤 수 있습니다.": "The RUNNIVE browser is turned off. You can turn it on in Settings → Run → RUNNIVE browser.",
 "이 PC에 다른 Windows 사용자가 로그인해 있습니다. 공용 PC라면 ⚙️ 설정 → 실행에서 RUNNIVE 브라우저를 끄는 것이 안전합니다.": "Another Windows user is signed in on this PC. On a shared PC, it's safer to turn off the RUNNIVE browser in ⚙️ Settings → Run.",
 "이 PC에 다른 Windows 사용자가 로그인해 있습니다. 공용 PC라면 설정 → 실행에서 RUNNIVE 브라우저를 끄는 것이 안전합니다.": "Another Windows user is signed in on this PC. On a shared PC, it's safer to turn off the RUNNIVE browser in Settings → Run.",
 "열 페이지가 없습니다.": "No page to open.",
 "기본 브라우저에서 열었습니다.": "Opened in the default browser.",
 "스크린샷을 저장했습니다:": "Screenshot saved:",
 "화면 크기를 변경했습니다. 칸보다 크면 축소해서 보입니다.": "Changed the screen size. If it's larger than the panel, it's shown scaled down.",
 "다음부터 RUNNIVE를 켤 때 브라우저를 뒤에서 미리 켜 둡니다(메모리를 조금 더 사용합니다).": "From next time, the browser starts in the background when RUNNIVE starts (uses a bit more memory).",
 "로그인을 계속 유지합니다.": "Stays signed in.",
 "RUNNIVE를 닫으면 이 브라우저의 로그인과 사이트 세션 정보를 삭제합니다.": "When RUNNIVE closes, this browser's sign-ins and site session data are cleared.",
 "RUNNIVE 브라우저의 로그인 상태와 사이트 데이터(캐시·기록·사이트 권한 포함)가 초기화됩니다.": "The RUNNIVE browser's sign-in state and site data (including cache, history and site permissions) will be reset.",
 "Chrome이나 평소 Edge의 데이터에는 영향을 주지 않습니다.": "Chrome and your regular Edge data aren't affected.",
 "브라우저 데이터를 삭제할까요?": "Clear browser data?",
 "브라우저 데이터 삭제": "Clear browser data",
 "브라우저 데이터를 삭제하는 중입니다.": "Clearing browser data…",
 "브라우저 데이터를 삭제했습니다. 로그인했던 사이트는 다시 로그인해야 합니다.": "Cleared the browser data. You'll need to sign in again to sites you were signed in to.",
 "브라우저 데이터를 삭제하지 못했습니다.": "Couldn't clear the browser data.",
 "브라우저를 켜는 중입니다.": "Starting the browser…",
 "브라우저를 껐습니다. 로그인 정보는 남아 있어서 다시 켜면 이어집니다.": "Closed the browser. Sign-in info is kept, so it continues when you start it again.",
 "이동할 주소를 입력해 주세요.": "Enter the address to go to.",
 "먼저 주소를 입력하거나 서버를 켜 주세요.": "Enter an address or start a server first.",
 "RUNNIVE 창을 찾지 못해 붙이지 못했습니다. 별도 창으로 계속 사용합니다.": "Couldn't find the RUNNIVE window, so it couldn't be attached. It stays a separate window.",
 "서버 수정": "Edit server",
 "켜져 있으면 끕니다.": "If it's running, it's stopped.",
 "서버 삭제": "Delete server",
 "1분 안": "Under 1 min",
 "🤖 AI 조작 중": "🤖 AI in control",
 "AI 조작 중": "AI in control",
 "⏸ 대기 중 →": "⏸ Waiting →",
 "👁 백그라운드 감시:": "👁 Background watch:",
 "백그라운드 감시:": "Background watch:",
 "⏹ 정지 (F10)": "⏹ Stop (F10)",
 "정지 (F10)": "Stop (F10)",
 "작업 목록으로 돌아갑니다. 지금까지 선택한 내용은 유지됩니다.": "Goes back to the task list. What you've chosen so far stays.",
 "AI가 한 작업을 검토해서 사이클이나 액션으로 만드는 화면입니다.": "This screen reviews what the AI did and turns it into cycles or actions.",
 "이번에 변환할 단계 수입니다. 접힌 단계와 실패한 동작은 세지 않습니다.": "Number of steps carried over this time. Collapsed steps and failed actions aren't counted.",
 "변환하지 않는 단계": "What isn't carried over",
 "기록에 근거가 있어서 그대로 변환하는 단계입니다. 변경하지 않아도 됩니다.": "Steps carried over as is because the record backs them up. No need to touch them.",
 "상태 표시": "Status labels",
 "그대로 변환하면 빗나갈 수 있는 단계입니다. 그대로 사용할지, 제외할지 선택해 주세요.": "Steps that may miss if carried over as is. Choose whether to use them as is or leave them out.",
 "RUNNIVE 동작으로 변환할 방법이 없는 단계입니다. 제외하거나 다른 방법을 선택합니다.": "Steps that can't be turned into a RUNNIVE action. Leave them out or choose another way.",
 "제외한 단계입니다. 실행 취소를 누르면 다시 추가됩니다.": "A step left out. Press Undo to put it back.",
 "실행할 때마다 값이 달라질 수 있는 입력입니다. 실행 입력과 고정값 가운데 하나를 선택합니다.": "Input whose value may differ each run. Choose a run input or a fixed value.",
 "바로 앞 화면에 보였던 텍스트를 입력한 단계입니다. 매번 화면에서 읽어야 하면 AI 판단이나 사용자 확인을 추가하세요.": "A step that typed text shown on the screen just before. If it needs to be read from the screen each time, add an AI decision or a person check.",
 "AI가 화면을 여러 번 살핀 뒤에 한 동작입니다. 대개 확인이라 저장을 차단하지 않습니다.": "An action the AI did after looking at the screen several times. Usually a check, so it doesn't block saving.",
 "아직 정하지 않은 단계 수입니다. 0이 돼야 리허설과 저장을 합니다.": "Number of undecided steps. It has to reach 0 before you can rehearse and save.",
 "모든 단계를 정했습니다. 리허설로 흐름을 보거나 바로 저장하세요.": "All steps are decided. Check the flow with a rehearsal or save right away.",
 "리허설과 저장": "Rehearsal and saving",
 "아직 정하지 않은 다음 단계로 갑니다.": "Goes to the next undecided step.",
 "결정 버튼": "Decision buttons",
 "아직 아무것도 선택하지 않은 변환 불가 단계를 일괄 제외합니다. 실행 취소로 하나씩 복원합니다.": "Leaves out, all at once, the can't-convert steps where nothing has been chosen yet. Bring them back one by one with Undo.",
 "이 단계는 선택해야 저장할 수 있습니다.": "A choice is needed on this step before saving.",
 "전송·삭제처럼 실행한 뒤 되돌리기 어려운 동작일 수 있습니다. 리허설에서는 실제로 실행하지 않습니다.": "It may be an action that's hard to undo once done, like sending or deleting. A rehearsal doesn't actually do it.",
 "창 크기를 측정해 좌표를 맞췄습니다.": "Measured that window for real and matched the coordinates.",
 "창 보정·창 제목": "Window calibration & title",
 "창 배율과 제목 표시줄 높이를 추정한 상태입니다. 창이 열려 있으면 보정을 누르세요.": "The window scale and title bar height are guessed. If that window is open, press Calibrate to measure it.",
 "현재 열린 창의 크기를 측정해 좌표를 맞춥니다. 창을 이동하거나 누르지는 않습니다.": "Measures the size of that window open now and matches the coordinates. It doesn't move or click the window.",
 "‘창 안에서’가 찾을 창 제목이 매크로에 저장됩니다. 제목에 문서 이름이 들어 있을 수 있으니 한 번 보세요.": "The window title ‘In window’ looks for is saved in the macro. The title may include a document name, so take a look.",
 "저장될 창 제목을 보고 수정합니다. 처음에는 프로그램 이름만 입력해 둡니다.": "See and edit the window title to save. At first it holds just the program name.",
 "AI가 페이지 안 코드로 한 일은 다시 실행할 수 없어서 변환하지 않습니다. 그 일이 페이지를 변경했다면 뒤 단계에서 정지할 수 있으니 리허설로 보세요.": "What the AI did with code inside the page can't be replayed, so it isn't carried over. If it changed the page, a later step may stop, so check with a rehearsal.",
 "실패한 동작, 그리고 AI가 둘러보거나 다시 하기 전에 해 본 단계는 변환하지 않습니다. 삭제되지 않았으며, 목록을 펼치면 볼 수 있습니다.": "Failed actions, and steps the AI tried while looking around or before retrying, aren't carried over. They aren't deleted — you can expand them in the list.",
 "변환할 때 참고할 사항입니다. 저장을 차단하지는 않습니다.": "Things to know about the conversion. They don't block saving.",
 "창 안의 같은 위치를 누릅니다. 창을 이동해도 올바른 위치를 클릭합니다.": "Clicks the same spot inside the window. Follows the window if it moves.",
 "웹페이지에서 버튼이나 입력란을 찾아 클릭합니다. 위치가 변경돼도 찾습니다.": "Finds that button or field on the web page and clicks it. Finds it even if it moves.",
 "지금 커서가 있는 칸에 텍스트를 입력합니다.": "Types text into the field where the cursor is now.",
 "키를 누릅니다.": "Presses a key.",
 "화면을 스크롤합니다.": "Scrolls the screen.",
 "마우스가 있는 위치에서 화면을 스크롤합니다.": "Scrolls the screen where the mouse is.",
 "누른 채 드래그해 이동합니다.": "Drags while holding the button down.",
 "프로그램을 켭니다.": "Launches a program.",
 "웹 페이지를 엽니다.": "Opens a web page.",
 "잠시 대기합니다.": "Waits a moment.",
 "앱 창 안의 버튼이나 입력란을 종류와 이름으로 찾아서 누릅니다. 창을 이동해도 찾습니다.": "Finds a button or field in the app window by type and name and clicks it. Finds it even if the window moves.",
 "앱 창 안의 입력란을 종류와 이름으로 찾아서 값을 입력합니다.": "Finds an input field in the app window by type and name and fills in the value.",
 "사용자에게 확인한 뒤 진행합니다.": "Gets a person's confirmation before moving on.",
 "이 단계를 현재 내용 그대로 추가합니다.": "Puts this step in exactly as it is now.",
 "이 단계를 추가하지 않습니다. 실행 취소로 다시 추가할 수 있습니다.": "Leaves this step out. You can put it back with Undo.",
 "이 동작 앞에 AI에게 질문하는 단계를 추가합니다. 누르면 질문 입력란이 열립니다.": "Adds a step that asks AI before this action. Clicking it opens a field for the question.",
 "AI 판단·사용자 확인": "AI decision & person check",
 "이 동작 앞에서 정지하고 사용자에게 질문합니다. 누르면 질문 입력란이 열립니다.": "Stops before this action and asks a person. Clicking it opens a field for the question.",
 "확인하지 않고 기록대로 항상 같은 동작을 합니다.": "Does the same action as recorded every time, without asking.",
 "AI가 사용자에게 넘겼던 위치입니다. 이 단계에서 정지하고 사용자에게 확인을 요청합니다.": "A spot where the AI handed over to a person. The run stops here for a person's confirmation.",
 "이 단계의 선택을 해제하고 처음 상태로 복원합니다.": "Clears what was chosen for this step and resets it.",
 "켤 프로그램의 위치를 입력합니다. 입력하면 그 프로그램을 켜는 단계가 됩니다.": "Enter where the program to launch is. Once entered, it becomes a step that launches that program.",
 "처음 열 웹 주소를 입력합니다.": "Enter the web address to open first.",
 "새 주소를 열지 않고 앞 단계가 연 페이지에서 계속합니다. 현재 열린 매크로에 추가할 때만 됩니다.": "Continues on the page the previous step opened instead of opening a new address. Only works when adding to the currently open macro.",
 "실행할 때마다 값을 입력받습니다.": "Asks for the value each run and types it in.",
 "기록 때 입력한 텍스트를 매크로에 저장해 두고 항상 그대로 입력합니다.": "Saves the text typed during recording in the macro and always types it as is.",
 "저장 창처럼 따로 표시된 창 안을 누른 단계입니다. 창 제목을 입력하면 입력한 창을 기준으로 클릭합니다.": "A step that clicked inside a separate window, like a save dialog. Enter that window's title to click relative to it.",
 "이 동작 뒤에 생겨야 할 파일 경로를 입력합니다. 5초 안에 그 파일이 없으면 매크로가 정지합니다.": "Enter the path of the file that should appear after this action. If the file isn't there within 5 seconds, the macro stops.",
 "AI가 이 동작 뒤에 확인했던 텍스트입니다. 선택하면 매크로도 그 텍스트가 표시될 때까지 대기하고, 표시되지 않으면 정지합니다. 안 선택해도 됩니다.": "Text the AI checked after this action. If chosen, the macro also waits until that text appears and stops if it doesn't. You don't have to choose it.",
 "실행하다 이 위치에서 질문할 내용입니다.": "The question asked at this spot during the run.",
 "예/아니오는 아니오면 정지합니다. 후보 선택과 텍스트는 답을 변수에 저장합니다.": "For yes/no, it stops on no. Pick-from-options and text store the answer in a variable.",
 "처음에는 연결된 AI에게 질문하고, 답할 AI가 없으면 사용자에게 질문합니다. 바로 앞에서 다룬 창만 스크린샷으로 전송합니다. 창 없이 질문하는 AI는 ⚙️ 설정에서 먼저 켜 두세요.": "It first asks the connected AI, and if no AI can answer, asks a person. Only the window handled just before is sent as a picture. Turn on ask-without-a-window AI in ⚙️ Settings first.",
 "처음에는 연결된 AI에게 질문하고, 답할 AI가 없으면 사용자에게 질문합니다. 바로 앞에서 다룬 창만 스크린샷으로 전송합니다. 창 없이 질문하는 AI는 설정에서 먼저 켜 두세요.": "It first asks the connected AI, and if no AI can answer, asks a person. Only the window handled just before is sent as a picture. Turn on ask-without-a-window AI in Settings first.",
 "실행하다 이 위치에서 앱이 사용자에게 질문합니다.": "At this spot during the run, the app asks a person.",
 "답을 저장할 변수 이름입니다. 이 값은 웹 페이지 대상이나 입력할 텍스트에만 사용합니다. 화면 좌표 클릭에는 예/아니오만 됩니다.": "Name of the variable to store the answer. This value is only used for web page targets or text to type. Screen-coordinate clicks only support yes/no.",
 "선택할 수 있는 답을 한 줄에 하나씩 입력합니다.": "Enter the possible answers, one per line.",
 "이 질문을 이 단계 앞에 추가합니다.": "Adds this question before this step.",
 "AI가 입력한 텍스트를 어떻게 받을지 정합니다. ‘값 저장’을 선택한 입력란의 텍스트만 매크로에 저장됩니다.": "Sets how to receive the text the AI typed. The original text stays in the macro only for fields set to ‘Saved value’.",
 "비밀번호처럼 보이는 값이라 실행할 때마다 받고, 저장하지 않습니다.": "It looks like a password, so it's asked for each run and not saved.",
 "실행 때 입력은 실행할 때마다 값을 입력받고, 값 저장은 기록 때 텍스트를 매크로에 저장해 둡니다.": "Entered at run time asks for the value each run; Saved value keeps the recorded text in the macro.",
 "마우스와 키보드를 움직이지 않고 실행 순서를 확인합니다. 전송·삭제 같은 동작도 실제로 하지 않습니다.": "Runs through only the flow without moving the mouse or keyboard. Actions like sending or deleting aren't actually done.",
 "저장하기 전에 실행 순서를 확인합니다. 마우스와 키보드는 움직이지 않습니다.": "Runs through only the flow before saving. The mouse and keyboard don't move.",
 "어디에, 무엇으로 추가할지 선택란을 엽니다.": "Opens the fields for choosing where and as what to add it.",
 "새 사이클로 만듭니다.": "Makes it a new cycle.",
 "액션 목록에만 추가합니다. 창 기준 클릭이나 판단 조건이 있으면 사이클로만 추가합니다.": "Adds it only to the action list. If there are window-relative clicks or decision conditions, it's added only as a cycle.",
 "전체 실행 순서 맨 끝에 추가합니다. 사이클이 여러 개거나 판단 조건이 있으면 반드시 추가합니다.": "Adds it to the end of the run order. It's always added if there are several cycles or decision conditions.",
 "리허설을 안 해도 저장은 됩니다.": "You can save without a rehearsal.",
 "선택한 곳에 만듭니다. 현재 열린 매크로에 추가했다면 💾 매크로 저장을 눌러야 파일에 저장됩니다.": "Creates it where you chose. If you added it to the currently open macro, 💾 save to keep it in the file.",
 "선택한 곳에 만듭니다. 현재 열린 매크로에 추가했다면 저장해야 파일에 반영됩니다.": "Creates it where you chose. If you added it to the currently open macro, save to keep it in the file.",
 "도움말 ›": "Help ›",
 "도움말을 열어도 입력 중이던 내용은 유지됩니다.": "Going to Help won't lose what you were doing — it's saved temporarily. Read at ease and come back.",
 "관리형 브라우저 클릭·입력 요청": "Managed browser click/type request",
 "매크로 실행 · 처음 실행하는 매크로입니다": "Macro run · running this macro for the first time",
 "🔐 저장한 보안 키 사용": "🔐 Uses secrets",
 "저장한 보안 키 사용": "Uses secrets",
 "웹 스크립트": "Web script",
 "밖으로 알림": "Alerts sent out",
 "프로그램 강제 종료": "Force-quits a program",
 "요청:": "Requested by:",
 "마우스·키보드 녹화 요청": "Mouse & keyboard recording request",
 "허용하면 준비 시간 뒤 실제 입력이 기록됩니다.": "If you allow it, real input is recorded after the prep time.",
 "⚠ 녹화 중 입력한 텍스트는 AI가 볼 수 있습니다 - 비밀번호는 입력하지 마세요.": "⚠ The AI can see what you type during recording — don't type passwords.",
 "녹화 중 입력한 텍스트는 AI가 볼 수 있습니다 - 비밀번호는 입력하지 마세요.": "The AI can see what you type during recording — don't type passwords.",
 "브라우저 화면 판단 요청": "Browser screen decision request",
 "RUNNIVE에서 답을 선택해 주세요.": "Choose an answer in RUNNIVE.",
 "판단이 필요합니다 · 매크로가 답을 기다리는 중": "A decision is needed · the macro is waiting for an answer",
 "답하러 가기": "Go answer",
 "RUNNIVE 질문": "RUNNIVE question",
 "RUNNIVE 승인 요청": "RUNNIVE approval request",
 "지금 바로 전송": "Send right now",
 "RUNNIVE 실행 상태": "RUNNIVE run status",
 "🐾 단계별": "🐾 Step through",
 "단계별": "Step through",
 "⏭ 다음 단계": "⏭ Next step",
 "다음 단계": "Next step",
 "▶ 연속 실행": "▶ Run continuously",
 "연속 실행": "Run continuously",
 "진행": "Progress",
 "다음": "Next",
 "확인하는 중": "Checking…",
 "파일 변경": "Changes files",
 "매크로 .json 파일 안": "inside the macro .json file"
});
    en.patterns = (en.patterns || []).concat([
 [
  "^다른 매크로로 돌아가면 최소화한 녹화 편집은 이 매크로로 돌아와야 다시 열 수 있습니다\\. 그래도 (.*?)할까요\\?$",
  "If you go to another macro, you can reopen the minimized recording edit only after returning to this one. $1 anyway?"
 ],
 [
  "^저장하지 못한 블록이 있습니다\\. ([\\s\\S]*)$",
  "Some blocks could not be saved. $1"
 ],
 [
  "^모든 매크로에 \\(저장한 매크로 ([\\d.,]+)개가 따라 변경됨\\)$",
  "All macros ($1 saved macros follow)"
 ],
 [
  "^자동: 되돌릴 수 없는 액션으로 처리합니다\\((.*?)\\)\\.$",
  "Auto: treated as irreversible ($1)."
 ],
 [
  "^홈 목록\\(실행 순서\\)에서 이 사이클을 (.*?) 반복합니다 — 그건 홈의 ‘반복·대기 수정’에서 수정합니다\\. 여기 ‘사이클 반복’은 그 한 번 안에서 다시 반복하는 횟수입니다\\.$",
  "The Home list (run order) repeats this cycle $1 — change that in ‘Edit repeat & wait’ on Home. ‘Cycle repeat’ here is how many times it repeats again within each of those runs."
 ],
 [
  "^(.*?)에게 창 없이 질문하는 기능을 켭니다\\. 이 실행기를 선택한 AI 판단 조건에서는 판단 순간의 화면이 해당 AI 회사로 전송되며 구독 사용량이 조금씩 쓰입니다\\.$",
  "Turns on asking $1 without a window. For AI decision conditions using this runner, the screen at decision time is sent to that AI provider and uses a small amount of your subscription."
 ],
 [
  "^(.*?)을 다시 켰지만 45초 동안 RUNNIVE 연결 신호가 오지 않았습니다\\. (.*?) 창이 다 표시됐는지 보고, 잠시 뒤 \\[연결 확인\\]을 눌러 보세요\\.$",
  "Restarted $1, but no RUNNIVE connection signal came for 45 seconds. Check that the $2 window has fully opened, then click [Check connection] in a moment."
 ],
 [
  "^🛟 (.*?)안전 모드로 켜져 있습니다 — AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기가 꺼져 있습니다\\.$",
  "🛟 $1running in safe mode — scheduled hand-offs to AI, Telegram replies, macro shortcuts and browser pre-launch are off."
 ],
 [
  "^예제를 열었습니다\\. 저장 폴더에 ‘(.*?)’ 이름으로 저장되어 최근 작업에도 보입니다\\. 🔍 리허설로 먼저 확인한 뒤 ▶ 매크로 시작을 누르세요\\.$",
  "Opened the example and saved it as ‘$1’ so it appears in Recent. Preview it with 🔍 Rehearsal, then click ▶ Start macro."
 ],
 [
  "^예제를 열었습니다\\. 저장 폴더에 ‘(.*?)’ 이름으로 저장되어 최근 작업에도 보입니다\\. 리허설로 먼저 확인한 뒤 ▶ 매크로 시작을 누르세요\\.$",
  "Opened the example and saved it as ‘$1’ so it appears in Recent. Preview it with Rehearsal, then click ▶ Start macro."
 ],
 [
  "^‘(.*?)’ — Windows에 로그인해 RUNNIVE가 켜지면 1분 동안 알린 뒤 자동으로 다시 시작합니다\\(지정한 시각까지 대기부터\\)\\.$",
  "‘$1’ — when RUNNIVE opens after Windows sign-in, it notifies you for 1 minute and then resumes this schedule (starting by waiting for the set time)."
 ],
 [
  "^⚠ 그 뒤에 '(.*?)'이\\(가\\) 다시 저장됐거나 AI가 변경했습니다 - 복구하면 이전 내용이 열립니다\\(파일은 변경하지 않습니다\\)\\.$",
  "⚠ '$1' was saved again or changed by AI after that — restoring opens older content than that (the file is left as is)."
 ],
 [
  "^🪟 ‘(.*?)’ 창 안에서만 누르고 입력합니다\\. 프로그램 이름·창 위치 맞추기 같은 세부 설정은 사이클의 🔧 속성에서 변경하세요\\.$",
  "🪟 Clicks and types only inside the ‘$1’ window. For details like the program name and window position, use 🔧 Properties on that cycle."
 ],
 [
  "^선택한 (.*?) 바로 앞에서 조건을 한 번 확인합니다\\. 결과와 관계없이 대기하지 않습니다\\. 지정한 동작을 실행한 뒤 다음 (.*?)부터 이어서 실행합니다\\.$",
  "Checks the condition once right before the chosen $1. Either way it doesn't wait — it does the action, then continues from that $2."
 ],
 [
  "^작업 중이던 매크로가 저장되지 않은 채 종료된 것 같습니다\\. 자동 저장본\\((.*?) · 사이클 ([\\d,]+)개 · 액션 ([\\d,]+)개(.*?)\\)을 복구할까요\\?(.*)$",
  "It looks like the macro you were working on closed without being saved. Restore the autosave ($1 · $2 cycles · $3 actions$4)?$5"
 ],
 [
  "^매번 실행이 끝난 뒤 수식을 계산해 대기 시간을 정합니다\\. 계산할 수 없는 회차는 (.*?)\\(계산 실패 시\\)로 대신합니다\\.$",
  "After every run, it calculates the formula to decide the wait. Rounds that can't be calculated use $1 (if calculation fails) instead."
 ],
 [
  "^‘(.*?)’ 창 안에서만 누르고 입력합니다\\. 프로그램 이름·창 위치 맞추기 같은 세부 설정은 사이클의 🔧 속성에서 변경하세요\\.$",
  "Clicks and types only inside the ‘$1’ window. For details like the program name and window position, use 🔧 Properties on that cycle."
 ],
 [
  "^RUNNIVE에서 없어진 작업 ([\\d.,]+)개의 설명서를 Claude Code·Codex 설명서 폴더에서 삭제합니다\\(휴지통으로 이동\\)\\.$",
  "Moves guides for $1 removed RUNNIVE tasks out of the Claude Code and Codex guide folders to the Recycle Bin."
 ],
 [
  "^(.*?)을 다시 켰습니다\\. Codex에서 새 대화를 열면 RUNNIVE가 연결되고, 상태가 '사용 가능'으로 변경됩니다\\.$",
  "Restarted $1. Open a new conversation in Codex and RUNNIVE attaches, and this line changes to 'Ready'."
 ],
 [
  "^‘(.*?)’ 창 안에서만 누르고 입력합니다\\. 프로그램 이름·창 위치 맞추기 같은 자세한 것은 그 사이클의 속성에서\\.$",
  "Clicks and types only inside the ‘$1’ window. For details like the program name and window position, use Properties on that cycle."
 ],
 [
  "^(.*?)는 왼쪽 ‘세부 편집’의 액션·사이클·조건·전체 실행 관리 탭에서 합니다 — 현재 탭에서 변경한 내용만 되돌립니다\\.$",
  "$1 is done in the Actions, Cycles, Conditions and Run plan tabs under ‘Detailed editing’ on the left — it only undoes what you did in that tab."
 ],
 [
  "^지난번에 켠 RUNNIVE\\((.*?)\\)가 제대로 닫히지 않았습니다 - 강제 종료·충돌·정전·업데이트가 원인일 수 있습니다\\.$",
  "RUNNIVE ($1) didn't close properly last time — this happens after a forced shutdown, crash, power cut or update."
 ],
 [
  "^'(.*?)' 매크로의 실행 승인을 철회할까요\\? 다음에 AI가 이 매크로를 실행하려 하면 다시 확인 창이 표시됩니다\\.$",
  "Revoke run approval for '$1'? The confirmation prompt will appear again next time the AI tries to run it."
 ],
 [
  "^(.*?)을 완전히 끄고 다시 켭니다\\. 창을 닫는 것만으로는 꺼지지 않아\\(트레이에 남음\\) 새 연결을 읽지 못합니다\\.$",
  "Fully closes and reopens $1. Just closing the window doesn't quit it (it stays in the tray), so it can't read the new connection."
 ],
 [
  "^AI 이어가기 일정이 ([\\d.,]+)개 있습니다\\. 일정은 그대로 남지만, RUNNIVE가 꺼져 있으면 작동하지 않습니다\\.$",
  "There are $1 hand-off-to-AI schedules. They stay, but they won't work while RUNNIVE is closed."
 ],
 [
  "^‘(.*?)’의 마지막 줄(.*?)이 끝난 뒤 몇 초 대기할까요\\?(.*?) 입력한 시간으로 적용되며, 줄을 이동하면 대기 시간도 함께 이동합니다\\.$",
  "How many seconds should it wait after the last line$2 of ‘$1’?$3 This updates the wait time and moves with the line if you reorder it."
 ],
 [
  "^‘(.*?)’을\\(를\\) 만들어 선택했습니다 — 액션 목록에는 추가하지 않고 여기서만 사용합니다\\. 이 창을 저장해야 반영됩니다\\.$",
  "Created and picked ‘$1’ — it's used only here, not added as a line in the list. Save this window to apply it."
 ],
 [
  "^선택한 (.*?) 바로 앞에서 조건을 기다립니다\\. 감지되면\\(또는 시간이 지나 건너뛰면\\) 그 (.*?)부터 이어서 실행합니다\\.$",
  "Waits for the condition right before the chosen $1. Once detected (or skipped when time runs out), it continues from that $2."
 ],
 [
  "^🎨 (.*?) - 모양이 달라 찾지 못할 수 있습니다\\. 그 설정을 맞추거나 현재 화면에서 이미지를 다시 캡처하세요\\.$",
  "🎨 $1 — it may not be found because it looks different. Match that setting or capture the picture again from the current screen."
 ],
 [
  "^앞으로 이 판단은 AI·사용자에게 질문하지 않고 항상 '(.*?)'\\(으\\)로 진행합니다\\. 매크로 파일이 바로 저장되고,$",
  "From now on this decision won't ask AI or a person and will always go with '$1'. The macro file is saved right away, and"
 ],
 [
  "^0\\} - 모양이 달라 찾지 못할 수 있습니다\\. 그 설정을 맞추거나 현재 화면에서 이미지를 다시 캡처하세요\\.$",
  "0} — it may not be found because it looks different. Match that setting or capture the picture again from the current screen."
 ],
 [
  "^0\\}를 열린 매크로에 추가했습니다\\. 💾 매크로 저장을 눌러야 파일에 저장됩니다\\. 실행 취소로 되돌릴 수 있습니다\\.$",
  "Added {0} to the open macro. 💾 Save it to keep it in the file. You can undo this."
 ],
 [
  "^‘(.*?)’의 클릭·입력을 이 창 안에서만 합니다 — 다른 창이 앞에 와도 잘못된 위치에 입력되지 않습니다\\.$",
  "Clicks and typing in ‘$1’ happen only inside this window — even if another window comes to the front, nothing gets typed in the wrong place."
 ],
 [
  "^이 항목에 들어올 때 (.*?)~(.*?) 사이에서 한 번 선택해, 이 항목을 반복하는 동안 같은 값으로 대기합니다\\.$",
  "When it enters this item, it picks one value between $1~$2 and waits that same amount while this item repeats."
 ],
 [
  "^(.*?) - 모양이 달라 찾지 못할 수 있습니다\\. 그 설정을 맞추거나 현재 화면에서 이미지를 다시 캡처하세요\\.$",
  "$1 — it may not be found because it looks different. Match that setting or capture the picture again from the current screen."
 ],
 [
  "^(.*?)를 열린 매크로에 추가했습니다\\. 💾 매크로 저장을 눌러야 파일에 저장됩니다\\. 실행 취소로 되돌릴 수 있습니다\\.$",
  "Added $1 to the open macro. 💾 Save it to keep it in the file. You can undo this."
 ],
 [
  "^0\\}은\\(는\\) 꺼 둔 기능이라 숨어 있습니다 — ⚙️ 일반 → 추가 기능 켜기에서 켜면 보입니다\\.$",
  "0} is hidden because the feature is turned off — turn it on in ⚙️ General → Turn on extra features to see it."
 ],
 [
  "^⚙️ 설정 → 일반에서 「(.*?)」를 켜야 만들 수 있습니다\\. 이미 만든 (.*?) 조건은 그대로 동작합니다\\.$",
  "Turn on 「$1」 in ⚙️ Settings → General to create this. $2 conditions you already made keep working."
 ],
 [
  "^녹화한 동작 ([\\d.,]+)개를 아직 매크로에 추가하지 않았습니다\\(녹화 검토 중\\)\\. 닫으면 이 녹화는 버립니다\\.$",
  "$1 recorded actions haven't been added to the macro yet (recording review in progress). Closing discards this recording."
 ],
 [
  "^맨 앞 ‘(.*?)’은\\(는\\) 창을 여는 줄이라, 함께 연결하면 시작할 때 창이 없어 정지합니다\\.$",
  "The first line, ‘$1’, opens the window, so if it's grouped in, the run stops at the start because that window doesn't exist yet."
 ],
 [
  "^⚠ 없어진 작업의 설명서 ([\\d.,]+)개가 AI 앱에 남아 있습니다\\(AI가 없는 작업을 부를 수 있습니다\\)\\.$",
  "⚠ $1 guides for removed tasks remain in your AI apps (the AI may try to call a missing task)."
 ],
 [
  "^지금 RUNNIVE가 완전히 끄고 다시 켤까요\\? (.*?)에서 진행 중이던 답변이나 작업은 정지합니다\\.$",
  "Should RUNNIVE fully close and restart it now? Any answer or task in progress in $1 will stop."
 ],
 [
  "^(.*?)은\\(는\\) 꺼 둔 기능이라 숨어 있습니다 — ⚙️ 일반 → 추가 기능 켜기에서 켜면 보입니다\\.$",
  "$1 is hidden because the feature is turned off — turn it on in ⚙️ General → Turn on extra features to see it."
 ],
 [
  "^이 사이클은 이미 ‘(.*?)’ 목록의 항목마다 한 번씩 실행합니다\\(사이클 🔧 속성\\)\\. 여기 반복과 곱해집니다\\.$",
  "This cycle already runs for each item in the ‘$1’ list (cycle 🔧 Properties). That multiplies with the repeat here."
 ],
 [
  "^\"(.*)\" — 주제 ([\\d,]+)개 \\(앞의 ([\\d,]+)개만 보여 드립니다\\) · Enter로 첫 결과 열기, Esc로 닫기$",
  "\"$1\" — $2 topics (showing the first $3) · Enter opens the first result, Esc closes"
 ],
 [
  "^\"(.*)\"이\\(가\\) 들어간 주제가 없습니다\\. 다른 말로 찾아보세요 — 예: 좌표, 한글, 알림, 창$",
  "No topics contain \"$1\". Try other words — e.g. coordinates, Korean input, alert, window"
 ],
 [
  "^(.*?)를 열린 매크로에 추가했습니다\\. 저장해야 파일에 반영됩니다\\. 실행 취소로 되돌릴 수 있습니다\\.$",
  "Added $1 to the open macro. Save it to keep it in the file. You can undo this."
 ],
 [
  "^현재 화면에서는 '(.*?)'을\\(를\\) 찾지 못했습니다\\. 찾을 화면을 열어 둔 뒤 다시 눌러 보세요\\.$",
  "Couldn't find '$1' on the current screen. Bring up the screen to search, then try again."
 ],
 [
  "^현재 작업 중인 내용이 있습니다\\. '(.*?)'을\\(를\\) 불러오기 전에 지금 작업을 저장하시겠습니까\\?$",
  "You have unsaved work. Save it before loading '$1'?"
 ],
 [
  "^‘(.*?)’ 창 안에서만 누르고 입력합니다 — 그대로 두면 새 프로그램 창을 찾지 못해 정지합니다\\.$",
  "clicks and types only inside the ‘$1’ window — left as is, it won't find the new program's window and will stop."
 ],
 [
  "^설정 → 일반에서 「(.*?)」를 켜야 만들 수 있습니다\\. 이미 만든 (.*?) 조건은 그대로 동작합니다\\.$",
  "Turn on 「$1」 in Settings → General to create this. $2 conditions you already made keep working."
 ],
 [
  "^없어진 작업의 설명서 ([\\d.,]+)개가 AI 앱에 남아 있습니다\\(AI가 없는 작업을 부를 수 있습니다\\)\\.$",
  "$1 guides for removed tasks remain in your AI apps (the AI may try to call a missing task)."
 ],
 [
  "^① \\[📧 메일 쓰기\\]를 누르면 (.*?)에 받는 사람·제목·내용이 채워진 새 메일이 열립니다\\.$",
  "① Click [📧 Write email] to open a new email in $1 with the recipient, subject and body filled in."
 ],
 [
  "^① 사용하시는 메일\\(네이버·Gmail 등\\)에서 새 메일을 작성하고, 받는 사람에 (.*?)을 입력하세요\\.$",
  "① Write a new email in the mail service you use (Gmail, Outlook, etc.) and put $1 as the recipient."
 ],
 [
  "^⚠ 저장된 반복 횟수\\((.*?)\\)를 사용할 수 없어 실행하면 바로 정지합니다\\. 횟수를 다시 입력하세요\\.$",
  "⚠ The saved repeat count ($1) can't be used, so the run stops right away. Enter the count again."
 ],
 [
  "^⚠ 저장된 반복 시간\\((.*?)\\)을 사용할 수 없어 실행하면 바로 정지합니다\\. 시간을 다시 입력하세요\\.$",
  "⚠ The saved repeat time ($1) can't be used, so the run stops right away. Enter the time again."
 ],
 [
  "^되돌릴 수 없는 것으로 보이는 동작이 (.*?)개 있습니다\\. 실행할 때 그 앞에서 먼저 확인합니다\\.$",
  "$1 of these look irreversible. The macro asks you first each time it reaches one."
 ],
 [
  "^함께 있던 변환 불가 동작 (.*?)개는 빠집니다\\.$",
  "$1 other action(s) in this step can't be converted and are left out."
 ],
 [
  "^(.*?)은\\(는\\) 꺼 둔 기능이라 숨어 있습니다 — 일반 → 추가 기능 켜기에서 켜면 보입니다\\.$",
  "$1 is hidden because the feature is turned off — turn it on in General → Turn on extra features to see it."
 ],
 [
  "^이 사이클은 이미 ‘(.*?)’ 목록의 항목마다 한 번씩 실행합니다\\(사이클 속성\\)\\. 여기 반복과 곱해집니다\\.$",
  "This cycle already runs for each item in the ‘$1’ list (cycle Properties). That multiplies with the repeat here."
 ],
 [
  "^전체 실행이 한 회차를 실행할 때마다 (.*?)(.*?) 이 항목을 여러 번 반복하는 동안에는 같은 값입니다\\.$",
  "Each round of the Run plan $1$2 It stays the same while this item repeats several times."
 ],
 [
  "^⚠ 전체 반복 방식\\((.*?)\\)을 알 수 없어 실행하면 바로 정지합니다\\. 방식을 다시 선택하세요\\.$",
  "⚠ The overall repeat mode ($1) isn't recognized, so the run stops right away. Pick the mode again."
 ],
 [
  "^매번 실행이 끝난 뒤 (.*?)~(.*?) 사이에서 무작위로 선택해 대기합니다\\(회차마다 새로 추출합니다\\)\\.$",
  "After every run, it picks a random wait between $1~$2 (a new one each round)."
 ],
 [
  "^📍 '(.*?)'은\\(는\\) PC마다 다른 값입니다 - 새 버전을 받아도 이 PC 값을 유지합니다\\.$",
  "📍 '$1' is a per-PC value — this PC's value is kept even when a new edition arrives."
 ],
 [
  "^저장된 반복 횟수\\((.*?)\\)를 사용할 수 없어 실행하면 바로 정지합니다\\. 횟수를 다시 입력하세요\\.$",
  "The saved repeat count ($1) can't be used, so the run stops right away. Enter the count again."
 ],
 [
  "^저장된 반복 시간\\((.*?)\\)을 사용할 수 없어 실행하면 바로 정지합니다\\. 시간을 다시 입력하세요\\.$",
  "The saved repeat time ($1) can't be used, so the run stops right away. Enter the time again."
 ],
 [
  "^실행 순서와 백그라운드 감시 ([\\d.,]+)개 항목을 모두 삭제합니다\\. 반복 설정은 변경하지 않습니다\\.$",
  "Deletes all $1 items in the run order and background watches. Repeat settings stay."
 ],
 [
  "^전체 반복 방식\\((.*?)\\)을 알 수 없어 실행하면 바로 정지합니다\\. 방식을 다시 선택하세요\\.$",
  "The overall repeat mode ($1) isn't recognized, so the run stops right away. Pick the mode again."
 ],
 [
  "^✅ (.*?)이 RUNNIVE와 연결됐습니다\\. (.*?)에서 RUNNIVE 도구를 사용할 수 있습니다\\.$",
  "✅ $1 is connected to RUNNIVE. You can use the RUNNIVE tools in $2."
 ],
 [
  "^0\\}이 RUNNIVE와 연결됐습니다\\. (.*?)에서 RUNNIVE 도구를 사용할 수 있습니다\\.$",
  "0} is connected to RUNNIVE. You can use the RUNNIVE tools in $1."
 ],
 [
  "^사이클 ([\\d.,]+)개를 모두 삭제하고 빈 '사이클 1'을 만듭니다\\. 액션 라이브러리는 변경하지 않습니다\\.$",
  "Deletes all $1 cycles, leaving only an empty 'Cycle 1'. The action pool stays."
 ],
 [
  "^‘(.*?)’ · 실행 순서 ([\\d.,]+)번째 항목\\. 여기서 변경한 반복·대기는 이 위치에만 적용됩니다\\.$",
  "‘$1’ · item #$2 in the run order. Repeat and wait changed here apply only to this spot."
 ],
 [
  "^화면 인식 클릭 액션을 추가했습니다\\. 조건 ([\\d.,]+)번과 등장 대기 트리거도 함께 만들었습니다\\.$",
  "Added a find & click action. Condition #$1 and a wait-for-it trigger were created too."
 ],
 [
  "^([\\d.,]+)번 항목과 같은 사이클입니다 — 이 위치의 반복·대기는 위 줄대로 따로 적용됩니다$",
  "Same cycle as item #$1 — repeat and wait at this spot apply separately, as in the line above"
 ],
 [
  "^다른 메일\\(네이버·Gmail 등\\)을 사용하시면 새 메일의 받는 사람에 (.*?)을 입력하세요\\.$",
  "If you use another mail service (Gmail, Outlook, etc.), put $1 as the recipient of a new email."
 ],
 [
  "^(.*?)마지막: (.*?) \\(실제 실행만 포함합니다\\. 리허설은 제외하고, 화면 이미지는 저장하지 않습니다\\)$",
  "$1Last: $2 (only real runs count — rehearsals are left out, and no screenshots are kept)"
 ],
 [
  "^⚠ 맞는 창이 ([\\d.,]+)개라 이대로면 전송하지 않습니다: (.*?) — 제목을 더 자세히 입력하세요\\.$",
  "⚠ $1 windows match, so as is nothing will be sent: $2 — make the title more specific."
 ],
 [
  "^단축키 (.*?) - 어느 프로그램에서든 눌러 바로 실행합니다\\(변경: 전체 보기의 🎹\\)$",
  "Shortcut $1 — press it in any program to run right away (change it: 🎹 in View all)"
 ],
 [
  "^([\\d.,]+)장 - 클릭한 위치 주변의 화면 이미지이며, 이름이나 번호가 포함될 수 있습니다$",
  "$1 — small pieces of the screen around each clicked spot, so they may show names or numbers"
 ],
 [
  "^'(.*?)'은\\(는\\) PC마다 다른 값입니다 - 새 버전을 받아도 이 PC 값을 유지합니다\\.$",
  "'$1' is a per-PC value — this PC's value is kept even when a new edition arrives."
 ],
 [
  "^실행 뒤 ‘(.*?)’이\\(가\\) (.*?) (.*?) 확인 · 아니면 최대 ([\\d.,]+)번 다시 실행 → 마지막까지 실패하면 (.*?)$",
  "After running, checks whether ‘$1’ $2 $3 · if not, reruns up to $4 times → if it still fails, $5"
 ],
 [
  "^⏰ 잠시 뒤 ‘(.*?)’ 예약을 다시 켜 둡니다 — 지정한 시각까지 대기하기만 합니다\\.$",
  "⏰ The ‘$1’ schedule will be turned back on shortly — it only waits until the set time."
 ],
 [
  "^(.*?)이 RUNNIVE와 연결됐습니다\\. (.*?)에서 RUNNIVE 도구를 사용할 수 있습니다\\.$",
  "$1 is connected to RUNNIVE. You can use the RUNNIVE tools in $2."
 ],
 [
  "^⚠ 이 페이지에 같은 대상이 여러 개라 실행할 때 실패할 수 있습니다: (.*?)$",
  "⚠ Picked, but there are several of the same on this page, so it may fail when running: $1"
 ],
 [
  "^프로그램을 ‘(.*?)’에서 ‘(.*?)’\\(으\\)로 변경했습니다\\. 그런데 사이클 ‘(.*?)’은\\(는\\) 아직$",
  "You changed the program from ‘$1’ to ‘$2’. But the cycle ‘$3’ still"
 ],
 [
  "^⚠ 전체 실행 순서에 없는 사이클 ([\\d.,]+)개 — 배치하지 않으면 실행되지 않습니다\\.$",
  "⚠ $1 cycles aren't in the run order — they won't run unless you place them."
 ],
 [
  "^맞는 창이 ([\\d.,]+)개라 이대로면 전송하지 않습니다: (.*?) — 제목을 더 자세히 입력하세요\\.$",
  "$1 windows match, so as is nothing will be sent: $2 — make the title more specific."
 ],
 [
  "^이미 시작한 회차는 실행과 대기를 모두 마친 뒤 (.*?)을 실행합니다\\.$",
  "A round that has already started finishes its run and the wait after it, then moves to the $1."
 ],
 [
  "^📨 '(.*?)' 신호를 전송했습니다\\. 대기하던 트리거가 있으면 다음으로 진행합니다\\.$",
  "📨 Sent the '$1' signal. A trigger waiting for it moves on."
 ],
 [
  "^단축키 (.*?) - 어느 프로그램에서든 눌러 바로 실행합니다\\(변경: 전체 보기의 \\)$",
  "Shortcut $1 — press it in any program to run right away (change it: in View all)"
 ],
 [
  "^잠시 뒤 ‘(.*?)’ 예약을 다시 켜 둡니다 — 지정한 시각까지 대기하기만 합니다\\.$",
  "The ‘$1’ schedule will be turned back on shortly — it only waits until the set time."
 ],
 [
  "^복제했습니다: (.*?) \\(원본 바로 아래 · 아직 어느 사이클에도 연결되지 않음\\)$",
  "Duplicated: $1 (right below the original · not linked to any cycle yet)"
 ],
 [
  "^이 페이지에 같은 대상이 여러 개라 실행할 때 실패할 수 있습니다: (.*?)$",
  "Picked, but there are several of the same on this page, so it may fail when running: $1"
 ],
 [
  "^새 사이클 ‘(.*?)’을\\(를\\) 만들었습니다\\. 이제 새 액션은 이 사이클에 추가됩니다\\.$",
  "Created the new cycle ‘$1’. New actions now go here."
 ],
 [
  "^전체 실행 순서에 없는 사이클 ([\\d.,]+)개 — 배치하지 않으면 실행되지 않습니다\\.$",
  "$1 cycles aren't in the run order — they won't run unless you place them."
 ],
 [
  "^사이클 ([\\d.,]+)개가 함께 사용하는 액션입니다 — 액션을 수정하면 모두에 반영됩니다: (.*?)$",
  "This action is shared by $1 cycles — editing it changes all of them: $2"
 ],
 [
  "^화면 확인·준비·스크립트 실행만 하고 화면을 조작하지 않은 요청 ([\\d.,]+)개는 접었습니다\\.$",
  "Collapsed $1 requests that only looked at the screen, set things up or ran scripts, with no screen actions."
 ],
 [
  "^✓ 지금 맞는 창: (.*?) — 전송 시각에도 맞는 창이 하나면 이 창에 전송합니다\\.$",
  "✓ Window that matches now: $1 — if it's still the only one at that time, it sends here."
 ],
 [
  "^✅ 선택했습니다: (.*?) — 이 페이지에서 하나뿐이라 실행 때 그대로 찾습니다\\.$",
  "✅ Picked: $1 — it's the only one on this page, so it's found as is when running."
 ],
 [
  "^이 패키지는 저장된 '(.*?)'의 이전 버전입니다\\(패키지: 버전 ([\\d.,]+), 저장된 매크로: 버전 ([\\d.,]+)\\)\\.$",
  "This package is an older edition of '$1' (edition $2). The current one (edition $3) is newer."
 ],
 [
  "^사이클 ‘(.*?)’을\\(를\\) 실행 순서에서도 실행하고, 트리거에서도 따로 실행합니다$",
  "Cycle ‘$1’ runs in the run order and is also run separately by a trigger"
 ],
 [
  "^이전 형식 백그라운드 감시 ([\\d.,]+)개 — 실행되지 않던 항목이며 함께 삭제됩니다$",
  "$1 old-style background watches — they weren't running and are deleted too"
 ],
 [
  "^'(.*?)' 신호를 전송했습니다\\. 대기하던 트리거가 있으면 다음으로 진행합니다\\.$",
  "Sent the '$1' signal. A trigger waiting for it moves on."
 ],
 [
  "^저장 완료: (.*?) — 덮어쓰기 전 내용은 최근 작업의 🕘 버전에 저장됩니다$",
  "Saved: $1 — the state before overwriting stays in 🕘 Versions under recent tasks"
 ],
 [
  "^터미널로 전송한 AI 작업이 ([\\d.,]+)개 실행 중입니다\\. 닫으면 그 일도 정지합니다\\.$",
  "$1 AI jobs sent to a terminal are running. Closing stops them too."
 ],
 [
  "^'(.*?)'을\\(를\\) 이 키로 바로 실행합니다\\(어느 프로그램에서 눌러도 됩니다\\)\\.$",
  "Runs '$1' right away with this key (works from any program)."
 ],
 [
  "^이 사이클 뒤에 새 사이클을 만들고, 새 액션을 새 사이클에 추가합니다(.*?)$",
  "Creates an empty cycle right after this one for new actions$1"
 ],
 [
  "^녹화한 이벤트 ([\\d.,]+)개를 모두 버립니다\\. 버린 녹화는 복원할 수 없습니다\\.$",
  "Discard all $1 recorded events. A discarded recording can't be restored."
 ],
 [
  "^변환 불가 단계 ([\\d.,]+)개를 제외했습니다\\. 실행 취소로 하나씩 복원할 수 있습니다\\.$",
  "Left out $1 steps that can't convert. Bring them back one at a time with Undo."
 ],
 [
  "^지금 맞는 창: (.*?) — 전송 시각에도 맞는 창이 하나면 이 창에 전송합니다\\.$",
  "Window that matches now: $1 — if it's still the only one at that time, it sends here."
 ],
 [
  "^대기가 (.*?)이니 대략 ([\\d.,]+)회 실행됩니다\\(실행에 걸리는 시간만큼 줄어듭니다\\)\\.$",
  "With a wait of $1, it runs about $2 times (fewer, by however long each run takes)."
 ],
 [
  "^선택했습니다: (.*?) — 이 페이지에서 하나뿐이라 실행 때 그대로 찾습니다\\.$",
  "Picked: $1 — it's the only one on this page, so it's found as is when running."
 ],
 [
  "^시작하고 (.*?) 뒤에 정지합니다 — 한 회차를 다 실행하지 않았어도 정지합니다\\.$",
  "Stops $1 after starting — even if a full round isn't finished."
 ],
 [
  "^(.*?)을 다시 시작하지 못했습니다\\. 직접 완전히 끈 뒤 다시 켜 주세요\\.$",
  "Couldn't restart $1. Fully close it yourself, then open it again."
 ],
 [
  "^✓ 저장됨 — AI에게 실행 한 번에 ([\\d.,]+)번, 하루에 ([\\d.,]+)번까지 질문합니다\\.$",
  "✓ Saved — it asks the AI up to $1 times per run and $2 times per day."
 ],
 [
  "^액션 ([\\d.,]+)개를 모두 삭제합니다\\. 사이클에 추가해 둔 위치도 함께 빠집니다\\.$",
  "Deletes all $1 actions. Their places in cycles are removed too."
 ],
 [
  "^🔎 chat id를 입력했습니다: (.*?)(.*?)(.*?) 💾 저장을 눌러야 적용됩니다\\.$",
  "🔎 Filled in chat ID: $1$2$3 Click 💾 Save to apply."
 ],
 [
  "^지금은 ‘(.*?)’을\\(를\\) 다시 켜 둡니다 — 켜면 이 매크로로 변경됩니다\\.$",
  "Right now ‘$1’ is set to turn back on — turning this on switches it to this macro."
 ],
 [
  "^'(.*?)'\\(으\\)로 저장했습니다\\(실행하지 않았습니다\\)\\. 지금 열어 볼까요\\?$",
  "Saved as '$1' (not run). Open it now?"
 ],
 [
  "^'(.*?)'을\\(를\\) 삭제합니다\\. 이 값을 사용하던 매크로는 실행할 때 정지합니다\\.$",
  "Deletes '$1'. Macros using this secret will stop when run."
 ],
 [
  "^사이클 트리거 ([\\d.,]+)개 — 트리거와 그 구간 끝 표시가 함께 삭제됩니다$",
  "$1 cycle triggers — the trigger and its section-end marker are deleted together"
 ],
 [
  "^'(.*?)'을\\(를\\) 삭제합니다\\. 이 사이클에 조립해둔 순서가 사라집니다\\.$",
  "Deletes '$1'. The order assembled in this cycle is lost."
 ],
 [
  "^알 수 없는 감지 후 동작\\((.*?)\\)이라 실행할 때 무시하고 계속 진행합니다$",
  "Unknown action after detection ($1), so it just keeps going when running"
 ],
 [
  "^'(.*?)' 서버를 목록에서 제외합니다\\.(.*?) 프로젝트 파일은 변경하지 않습니다\\.$",
  "Removes the '$1' server from the list.$2 Project files aren't touched."
 ],
 [
  "^복제했습니다: (.*?) — 지금 검색·필터 조건에서는 보이지 않습니다\\.$",
  "Duplicated: $1 — not visible with the current search/filter."
 ],
 [
  "^새 매크로 '(.*?)'를 만들었습니다\\. 파일 목록에서 열 수 있습니다\\.$",
  "Created the new macro '$1'. You can open it from the file list."
 ],
 [
  "^저장됨 — AI에게 실행 한 번에 ([\\d.,]+)번, 하루에 ([\\d.,]+)번까지 질문합니다\\.$",
  "Saved — it asks the AI up to $1 times per run and $2 times per day."
 ],
 [
  "^\"(.*)\" — 주제 ([\\d,]+)개 · Enter로 첫 결과 열기, Esc로 닫기$",
  "\"$1\" — $2 topics · Enter opens the first result, Esc closes"
 ],
 [
  "^키 (.*?) — 짝인 (.*?)과 함께 움직입니다\\. 삭제하면 둘 다 삭제됩니다\\.$",
  "Key $1 — moves together with its pair $2. Deleting it deletes both."
 ],
 [
  "^최근 ([\\d.,]+)건\\(새것부터\\)\\. 알림 문구·스크린샷 내용은 저장하지 않습니다\\.$",
  "Latest $1 (newest first). Alert text and screenshot contents aren't kept."
 ],
 [
  "^chat id를 입력했습니다: (.*?)(.*?)(.*?) 💾 저장을 눌러야 적용됩니다\\.$",
  "Filled in chat ID: $1$2$3 Click 💾 Save to apply."
 ],
 [
  "^⚠ 대기가 0이라 (.*?) 동안 쉬지 않고 최대한 빠르게 반복합니다\\.$",
  "⚠ The wait is 0, so it repeats as fast as possible without a break for $1."
 ],
 [
  "^복제했습니다: (.*?) \\(전체 실행의 실행 순서에는 아직 없습니다\\)$",
  "Duplicated: $1 (not in the Run plan's run order yet)"
 ],
 [
  "^지난 리허설 결과 \\((.*?):(.*?) 재시작 · ([\\d.,]+)줄\\)$",
  "Previous rehearsal (restarted at $1:$2 · $3 lines)"
 ],
 [
  "^\\(다른 대화방 ([\\d.,]+)개도 있었습니다 - 1:1 대화를 선택했습니다\\)$",
  "($1 other chats found — picked the 1:1 chat)"
 ],
 [
  "^⚠ (.*?) — 실행하면 그 회차는 (.*?)\\(계산 실패 시\\)로 대신합니다\\.$",
  "⚠ $1 — when run, that round uses $2 (if calculation fails) instead."
 ],
 [
  "^0\\} — 실행하면 그 회차는 (.*?)\\(계산 실패 시\\)로 대신합니다\\.$",
  "0} — when run, that round uses $1 (if calculation fails) instead."
 ],
 [
  "^되돌린 '(.*?)'이\\(가\\) 열리고, 현재 열린 '(.*?)'은\\(는\\) 닫힙니다$",
  "The restored '$1' opens, and the currently open '$2' closes"
 ],
 [
  "^방금 끝까지 실행됐지만 결과 조건이 없어 성공인지는 모릅니다(.*?)$",
  "Just ran to the end, but with no result conditions it's unknown whether it succeeded$1"
 ],
 [
  "^같은 이름의 다른 설명서가 있어 ([\\d.,]+)곳은 변경하지 않았습니다\\.$",
  "Left $1 places alone because another guide with the same name exists."
 ],
 [
  "^대기가 0이라 (.*?) 동안 쉬지 않고 최대한 빠르게 반복합니다\\.$",
  "The wait is 0, so it repeats as fast as possible without a break for $1."
 ],
 [
  "^AI 판단 ([\\d.,]+)개를 변경했습니다\\. 실행 취소로 되돌릴 수 있습니다\\.$",
  "Changed $1 AI decisions. You can undo this."
 ],
 [
  "^줄 ([\\d.,]+)개 · 전체 실행 탭에서 실행 순서에 추가해야 실행됩니다$",
  "$1 lines · they only run once added to the run order in the Run plan tab"
 ],
 [
  "^AI 연결 '(.*?)'이\\(가\\) 이 PC의 화면을 보려고 합니다\\.$",
  "The AI connection '$1' wants to see this PC's screen."
 ],
 [
  "^(.*?)\\. 켜져 있는 AI 앱은 다시 켜야 변경된 도구가 반영됩니다\\.$",
  "$1. Open AI apps must be restarted for the updated tools to appear."
 ],
 [
  "^chat id를 입력했습니다: (.*?)(.*?)(.*?) 저장을 눌러야 적용됩니다\\.$",
  "Filled in chat ID: $1$2$3 Click Save to apply."
 ],
 [
  "^(.*?) — 실행하면 그 회차는 (.*?)\\(계산 실패 시\\)로 대신합니다\\.$",
  "$1 — when run, that round uses $2 (if calculation fails) instead."
 ],
 [
  "^(.*?) 끝까지 실행됐지만 결과 조건이 없어 성공인지는 모릅니다$",
  "$1 Ran to the end, but with no result conditions it's unknown whether it succeeded"
 ],
 [
  "^방금 실제 실행에서 결과 조건 (.*?)이\\(가\\) 맞지 않았습니다(.*?)$",
  "Result condition $1 didn't match in the real run just now$2"
 ],
 [
  "^… (.*?) 동안 반복 \\(새 회차는 시간이 남았을 때만 시작\\)$",
  "… repeat for $1 (a new round starts only if time is left)"
 ],
 [
  "^이 패키지는 이미 저장된 '(.*?)'와 같은 버전입니다\\(버전 ([\\d.,]+)\\)\\.$",
  "This package is the same edition as the '$1' you already have (edition $2)."
 ],
 [
  "^'(.*?)'을\\(를\\) (.*?)으로 변경했습니다\\(이전 것은 🕘 버전에\\)\\.(.*?)$",
  "Switched '$1' to $2 (the previous one is in 🕘 Versions).$3"
 ],
 [
  "^(.*?)을\\(를\\) 켜는 중입니다\\. 주소가 응답하면 바로 엽니다\\.$",
  "Starting $1… it opens as soon as the address responds."
 ],
 [
  "^알 수 없는 종류\\((.*?)\\)라 계속 '찾지 못함'으로 표시됩니다$",
  "Unknown type ($1), so it stays 'not found'"
 ],
 [
  "^전체 실행 트리거 ([\\d.,]+)개 \\((.*?)\\) — 실행 순서에서 빠집니다$",
  "$1 Run plan triggers ($2) — removed from the run order"
 ],
 [
  "^방금 실제 실행에서 결과 조건 ([\\d.,]+)개를 모두 통과했습니다(.*?)$",
  "Just passed all $1 result conditions in a real run$2"
 ],
 [
  "^방금 끝까지 실행됐지만 결과 조건을 확인하지 못했습니다(.*?)$",
  "Just ran to the end, but the result conditions couldn't be checked$1"
 ],
 [
  "^실행 정지 \\((.*?) - 어느 프로그램에서 눌러도 됩니다\\)$",
  "Stop the run ($1 — works from any program)"
 ],
 [
  "^'(.*?)' 저장했습니다\\. 매크로에서 \\$\\{비밀:(.*?)\\}로 사용하세요\\.$",
  "Saved '$1'. Use it in macros as ${비밀:$2}."
 ],
 [
  "^사이클 ‘(.*?)’이\\(가\\) 사용자 지정 순서\\((.*?)\\)로 실행됩니다$",
  "Cycle ‘$1’ runs in a custom order ($2)"
 ],
 [
  "^(.*?)\\. 문제를 문의할 때 이 ZIP 파일을 함께 전송해 주세요\\.$",
  "$1. Please attach this ZIP file when contacting support."
 ],
 [
  "^(.*?) 실제 실행에서 결과 조건 (.*?)이\\(가\\) 맞지 않았습니다$",
  "$1 Result condition $2 didn't match in a real run"
 ],
 [
  "^지금 RUNNIVE가 (.*?)을 완전히 끄고 다시 켤까요\\?$",
  "Should RUNNIVE fully close and restart $1 now?"
 ],
 [
  "^다만 ([\\d.,]+)곳은 AI 앱 설정 파일을 정리하지 못했습니다$",
  "However, the AI app settings file couldn't be cleaned up in $1 places"
 ],
 [
  "^이 액션을 사용하는 사이클 ([\\d.,]+)개에서 ([\\d.,]+)곳이 함께 빠집니다:$",
  "$2 places in $1 cycles that use this action are removed too:"
 ],
 [
  "^홈 목록의 ‘(.*?)’ 사이클\\. 이 사이클에만 적용됩니다\\.$",
  "The ‘$1’ cycle in the Home list. Applies to this cycle only."
 ],
 [
  "^‘(.*?)’는 반복하는 사이클입니다\\. 언제 대기할까요\\?$",
  "‘$1’ is a repeating cycle. When should it wait?"
 ],
 [
  "^액션 재시도 ([\\d.,]+)개 — 액션은 남고 재시도만 꺼집니다$",
  "$1 action retries — the actions stay; only the retry is turned off"
 ],
 [
  "^이미 있던 파일 ([\\d.,]+)개는 그대로 두었습니다\\(예: (.*?)\\)\\.$",
  "Left $1 existing files as they were (e.g. $2)."
 ],
 [
  "^(.*?) 실제 실행에서 결과 조건 ([\\d.,]+)개를 모두 통과했습니다$",
  "$1 Passed all $2 result conditions in a real run"
 ],
 [
  "^(.*?) 끝까지 실행됐지만 결과 조건을 확인하지 못했습니다$",
  "$1 Ran to the end, but the result conditions couldn't be checked"
 ],
 [
  "^✅ 현재 화면에서 '(.*?)'을\\(를\\) 찾았습니다 \\(([\\d.,]+)초\\)\\.$",
  "✅ Found '$1' on the current screen ($2s)."
 ],
 [
  "^'(.*?)'을\\(를\\) (.*?)으로 변경했습니다\\(이전 것은 버전에\\)\\.(.*?)$",
  "Switched '$1' to $2 (the previous one is in Versions).$3"
 ],
 [
  "^그 사이 처리하지 못한 오류 ([\\d.,]+)건이 기록됐습니다\\.$",
  "$1 unhandled errors were logged in the meantime."
 ],
 [
  "^AI·사용자에게 질문하지 않고 '(.*?)'\\(으\\)로 진행합니다$",
  "Goes with '$1' without asking AI or a person"
 ],
 [
  "^실행 순서를 처음부터 끝까지 ([\\d.,]+)회 실행하고 정지합니다\\.(.*?)$",
  "Runs the run order from start to end $1 times, then stops.$2"
 ],
 [
  "^분석 방식이 새로워졌습니다 - 내 편집 ([\\d.,]+)개 적용(.*?)$",
  "The analysis method is new — $1 of your edits applied$2"
 ],
 [
  "^AI 앱 설정에 등록 ([\\d.,]+)개 · 지금 이어짐 ([\\d.,]+)개\\. (.*?)$",
  "$1 registered in AI app settings · $2 linked now. $3"
 ],
 [
  "^저장됨 \\((.*?)\\) — 변경하려면 새 주소를 붙여넣으세요$",
  "Saved ($1) — paste a new URL to replace it"
 ],
 [
  "^실행할 (.*?)이 없습니다\\((.*?)\\) — 그 부분은 건너뜁니다$",
  "No $1 to run ($2) — that part is skipped"
 ],
 [
  "^‘(.*?)’ 반복이 다 끝난 뒤 몇 초 대기할까요\\?(.*?)$",
  "How many seconds to wait after ‘$1’ finishes all its repeats?$2"
 ],
 [
  "^(.*?) 한 번 실행할 때마다 끝난 뒤 (.*?) 대기합니다\\.$",
  "After each run of $1, it waits $2 once it finishes."
 ],
 [
  "^현재 화면에서 '(.*?)'을\\(를\\) 찾았습니다 \\(([\\d.,]+)초\\)\\.$",
  "Found '$1' on the current screen ($2s)."
 ],
 [
  "^알 수 없는 액션\\((.*?)\\)이라 실행할 때 건너뜁니다$",
  "Unknown action ($1), so it's skipped when running"
 ],
 [
  "^사이클 ‘(.*?)’을\\(를\\) 실행 순서의 ([\\d.,]+)곳에서 사용합니다$",
  "Cycle ‘$1’ is used in $2 places in the run order"
 ],
 [
  "^이 버전에는 새로 생기는 (.*?) 액션이 있습니다\\.$",
  "This version has new $1 actions."
 ],
 [
  "^'(.*?)' 창에 테스트 입력을 한 번 전송했습니다\\.$",
  "Sent one test input to the '$1' window."
 ],
 [
  "^저장됨 \\((.*?)\\) — 변경하려면 새 토큰을 입력하세요$",
  "Saved ($1) — enter a new token to replace it"
 ],
 [
  "^✂️ \"(.*?)\"에 저장하는 텍스트 가공을 추가했습니다\\.$",
  "✂️ Added a text tidy that stores into \"$1\"."
 ],
 [
  "^아래 각 줄의 횟수에 (.*?)(.*?) 곱한 만큼 실행합니다\\.$",
  "Each line below runs its own count multiplied by $1$2."
 ],
 [
  "^사이클: (.*?) · 액션 (.*?) · 판단·대기 조건 (.*?)$",
  "Cycle: $1 · actions $2 · decision/wait conditions $3"
 ],
 [
  "^AI 앱이 꺼져 있습니다 · 마지막 연결 (.*?)$",
  "The AI app is closed · last connected $1"
 ],
 [
  "^(.*?) – (.*?) · 시작 → 끝 방향으로 움직입니다$",
  "$1 – $2 · moves from start → end"
 ],
 [
  "^값 목록에 0보다 작은 수\\((.*?)\\)가 있습니다\\.$",
  "The value list has a number below 0 ($1)."
 ],
 [
  "^(.*?) 시작된 때부터 (.*?) 동안 실행을 반복합니다\\.$",
  "Repeats $1 for $2 from when it starts."
 ],
 [
  "^이제 ‘창 안에서: (.*?)’ 밖에서 실행됩니다$",
  "Now runs outside ‘in window: $1’"
 ],
 [
  "^‘(.*?)’ 반복이 다 끝난 뒤 (.*?) 대기합니다\\.$",
  "Waits $2 after ‘$1’ finishes all its repeats."
 ],
 [
  "^사이클 속성: ‘(.*?)’ 목록의 항목마다 반복$",
  "Cycle property: repeat for each item in the ‘$1’ list"
 ],
 [
  "^자동 저장본\\((.*?) · 사이클 ([\\d.,]+)개 · 액션 ([\\d.,]+)개$",
  "Restore the autosave ($1 · $2 cycles · $3 actions"
 ],
 [
  "^⚠ 이 매크로는 프로그램을 실행합니다: (.*?)$",
  "⚠ This macro launches a program: $1"
 ],
 [
  "^AI가 요청한 저장을 승인해 저장했습니다(.*?)$",
  "Approved and saved the save requested by AI$1"
 ],
 [
  "^([\\d.,]+)개 액션을 창 기준 좌표로 변환했습니다\\.$",
  "Converted $1 actions to window-relative coordinates."
 ],
 [
  "^🔀 한 번 확인: 맞으면 (.*?) / 아니면 (.*?)$",
  "🔀 Check once: if it matches $1 / if not $2"
 ],
 [
  "^대상: (.*?) \\(같은 이름이 여러 개면 전부\\)$",
  "Target: $1 (all of them if several have the same name)"
 ],
 [
  "^이 패키지는 이미 저장된 '(.*?)'의 (.*?)입니다$",
  "This package is the $2 of '$1' you already have"
 ],
 [
  "^🩹 같은 실패에 저장된 복구 방법 ([\\d.,]+)개$",
  "🩹 $1 saved recovery methods for the same failure"
 ],
 [
  "^백업을 만들었습니다: 파일 ([\\d.,]+)개\\(([\\d.,]+)MB\\)\\.$",
  "Backup created: $1 files ($2 MB)."
 ],
 [
  "^(.*?): 사이클 ([\\d.,]+)개 · 액션 ([\\d.,]+)개 · 조건 ([\\d.,]+)개$",
  "$1: $2 cycles · $3 actions · $4 conditions"
 ],
 [
  "^(.*?) - AI 앱을 다시 켜면 적용됩니다\\.$",
  "$1 — takes effect when you restart the AI app."
 ],
 [
  "^화면 조작이 없는 요청 ([\\d.,]+)개는 제외했습니다\\.$",
  "Left out $1 requests with no screen actions."
 ],
 [
  "^· 볼 곳: 화면 \\(([^.?!\\n·]{0,40}?), ([^.?!\\n·]{0,40}?)\\) ~ \\(([^.?!\\n·]{0,40}?), ([^.?!\\n·]{0,40}?)\\)$",
  "· where to look: screen ($1, $2) ~ ($3, $4)"
 ],
 [
  "^'(.*?)'을\\(를\\) 라이브러리에서 삭제합니다\\.$",
  "Deletes '$1' from the library."
 ],
 [
  "^✓ 올바른 수식 · 지금 변수 값으로 (.*?)(.*?)$",
  "✓ Valid formula · with current variable values $1$2"
 ],
 [
  "^비워 두면 목록에 ‘조건 (.*?)’로 보입니다$",
  "If left empty, it shows in the list as ‘Condition $1’"
 ],
 [
  "^이 매크로의 AI 판단 ([\\d.,]+)개를 변경합니다\\.$",
  "Changes $1 AI decisions in this macro."
 ],
 [
  "^이 조건을 사용하던 (.*?)도 함께 정리했습니다\\.$",
  "Also cleaned up the $1 that used this condition."
 ],
 [
  "^📥 \"(.*?)\"에 저장하는 액션을 추가했습니다\\.$",
  "📥 Added an action that stores into \"$1\"."
 ],
 [
  "^\"(.*?)\"에 저장하는 텍스트 가공을 추가했습니다\\.$",
  "Added a text tidy that stores into \"$1\"."
 ],
 [
  "^줄을 ‘(.*?)’ 사이클로 이동했습니다 — (.*?)\\.$",
  "Moved the line to the ‘$1’ cycle — $2."
 ],
 [
  "^답을 저장할 변수 '(.*?)'이\\(가\\) 없습니다$",
  "The variable '$1' to store the answer doesn't exist"
 ],
 [
  "^💾 실행 로그 ([\\d.,]+)건을 저장했습니다: (.*?)$",
  "💾 Saved $1 run log entries: $2"
 ],
 [
  "^이 매크로는 프로그램을 실행합니다: (.*?)$",
  "This macro launches a program: $1"
 ],
 [
  "^조건 ([\\d.,]+)개와 변수 ([\\d.,]+)개를 모두 삭제합니다\\.$",
  "Deletes all $1 conditions and $2 variables."
 ],
 [
  "^'(.*?)'을\\(를\\) '(.*?)' 끝에 연결했습니다\\.$",
  "Linked '$1' to the end of '$2'."
 ],
 [
  "^사용자에게만 질문하는 ([\\d.,]+)개는 그대로 둡니다\\.$",
  "$1 that only ask a person are left as they are."
 ],
 [
  "^찾을 창 ‘(.*?)’ 안 전체를 검색합니다\\.$",
  "Searches the whole inside of the ‘$1’ window."
 ],
 [
  "^대기·조건 분기가 아닌 액션 ([\\d.,]+)개는 숨김$",
  "$1 actions that aren't waits or branches are hidden"
 ],
 [
  "^이제 ‘창 안에서: (.*?)’로 실행됩니다$",
  "Now runs ‘in window: $1’"
 ],
 [
  "^지금은 (.*?)입니다\\(줄마다 기본 1초\\)\\.$",
  "It's $1 now (1 second per line by default)."
 ],
 [
  "^(.*?)을\\(를\\) 전체 실행 순서 끝에 추가$",
  "Add $1 to the end of the run order"
 ],
 [
  "^액션 ([\\d.,]+)개를 이 사이클에서 제외했습니다\\.$",
  "Removed $1 actions from this cycle."
 ],
 [
  "^실행 후 (.*?)부터 회차마다 변경되는 대기$",
  "After running, a wait that starts at $1 and changes every round"
 ],
 [
  "^(.*?) — ‘창 안에서’ 창을 찾지 못함$",
  "$1 — couldn't find the window for ‘in window’"
 ],
 [
  "^방금 실제 실행이 실패로 정지했습니다(.*?)$",
  "The real run just now stopped with a failure$1"
 ],
 [
  "^이전 버전의 RUNNIVE 연결 · (.*?)$",
  "Old RUNNIVE connection · $1"
 ],
 [
  "^✓ 저장됨 — (.*?)를 삭제했습니다\\. (.*?): (.*?)$",
  "✓ Saved — cleared $1. $2: $3"
 ],
 [
  "^한 번 확인: 맞으면 (.*?) / 아니면 (.*?)$",
  "Check once: if it matches $1 / if not $2"
 ],
 [
  "^올바른 수식 · 지금 변수 값으로 (.*?)(.*?)$",
  "Valid formula · with current variable values $1$2"
 ],
 [
  "^🔁 \"([^.?!\\n·]{0,40}?)\" 목록마다 \\(→ \\$\\{([^.?!\\n·]{0,40}?)\\}\\)$",
  "🔁 For each item in \"$1\" (→ ${$2})"
 ],
 [
  "^선택한 액션 ([\\d.,]+)개를 '(.*?)'에서 제외합니다\\.$",
  "Remove the $1 selected actions from '$2'."
 ],
 [
  "^액션 ([\\d.,]+)개를 껐습니다\\(삭제 아님\\)\\.$",
  "Turned off $1 actions (not deleted)."
 ],
 [
  "^(.*?) 실행할 때 이 항목을 건너뜁니다$",
  "$1 This item is skipped when running"
 ],
 [
  "^사이클 속성 ([\\d.,]+)회 반복 → 모두 ([\\d.,]+)번$",
  "Cycle property: repeat $1 times → $2 runs in total"
 ],
 [
  "^같은 실패에 저장된 복구 방법 ([\\d.,]+)개$",
  "$1 saved recovery methods for the same failure"
 ],
 [
  "^현재 매크로에는 맞지 않습니다: (.*?)$",
  "Doesn't apply to this macro: $1"
 ],
 [
  "^최근 ([\\d.,]+)개만 보입니다 \\(전체 ([\\d.,]+)개\\)\\.$",
  "Showing only the latest $1 ($2 in total)."
 ],
 [
  "^마우스 이동 경로 · 원본 ([\\d.,]+)개 점$",
  "Mouse move path · $1 original points"
 ],
 [
  "^\"(.*?)\"에 저장하는 액션을 추가했습니다\\.$",
  "Added an action that stores into \"$1\"."
 ],
 [
  "^📍 이 PC 값을 유지한 변수: (.*?)$",
  "📍 Variables that kept this PC's values: $1"
 ],
 [
  "^🎹 '(.*?)'의 단축키를 삭제했습니다\\.$",
  "🎹 Removed the shortcut for '$1'."
 ],
 [
  "^🛠️ 고급 모드로 편집 \\((.*?) ([\\d.,]+)개\\)$",
  "🛠️ Edit in advanced mode ($1 $2)"
 ],
 [
  "^(.*?) 원본 이벤트 ([\\d.,]+)개를 모두 선택합니다$",
  "Select all $2 $1 original events"
 ],
 [
  "^([\\d.,]+)개 행동 · 원본 이벤트 ([\\d.,]+)개 선택$",
  "$1 actions · $2 original events selected"
 ],
 [
  "^전체 실행 관리에서 ([\\d.,]+)번 항목 보기$",
  "View item #$1 in the Run plan"
 ],
 [
  "^⏳ 그다음 (.*?)~(.*?) 중 무작위로 대기$",
  "⏳ Then waits a random $1~$2"
 ],
 [
  "^↺ 끝까지 실행하면 처음으로 돌아가 (.*?)$",
  "↺ At the end, goes back to the top and $1"
 ],
 [
  "^(.*?)에 보고 파일 (.*?)을 만들었습니다\\.(.*?)$",
  "Created report file $2 in $1.$3"
 ],
 [
  "^동작 ([\\d.,]+)개 · 위에서 아래로 실행$",
  "$1 steps · run from top to bottom"
 ],
 [
  "^‘(.*?)’ 창이 표시될 때까지 \\(최대 (.*?)\\)$",
  "Until the ‘$1’ window appears (up to $2)"
 ],
 [
  "^실행 로그 ([\\d.,]+)건을 저장했습니다: (.*?)$",
  "Saved $1 run log entries: $2"
 ],
 [
  "^🩹 '(.*?)'을\\(를\\) 적용했습니다\\.$",
  "🩹 Applied '$1'."
 ],
 [
  "^기록 위치: (.*?) · 준비 시간 ([\\d.,]+)초$",
  "Recording location: $1 · prep time $2s"
 ],
 [
  "^(.*?) 실제 실행이 실패로 정지했습니다$",
  "$1 The real run stopped with a failure"
 ],
 [
  "^(.*?) - (.*?)을 다시 켜면 적용됩니다\\.$",
  "$1 — takes effect when you restart $2."
 ],
 [
  "^삭제한 기록 ([\\d.,]+)개를 다시 찾습니다\\.$",
  "Searching again for $1 deleted records."
 ],
 [
  "^✓ 저장됨 — 이제 (.*?): (.*?) 또는 (.*?)$",
  "✓ Saved — $1: $2 or $3"
 ],
 [
  "^저장됨 — (.*?)를 삭제했습니다\\. (.*?): (.*?)$",
  "Saved — cleared $1. $2: $3"
 ],
 [
  "^\\((.*?)은\\(는\\) 그대로 이동했습니다\\.\\)$",
  "($1 was moved over as is.)"
 ],
 [
  "^\\(대기 합계 (.*?)~(.*?) \\+ 실행 시간\\)$",
  "(total wait $1~$2 + run time)"
 ],
 [
  "^\\$\\{(.*?)\\}는 텍스트 그대로 표시됩니다\\.$",
  "written ${$1} keeps it as literal text."
 ],
 [
  "^문법 가이드를 저장했습니다: (.*?)$",
  "Syntax guide saved: $1"
 ],
 [
  "^AI가 시작한 실행 ([\\d.,]+)번\\(실패 (.*?)\\)$",
  "$1 runs started by AI ($2 failed)"
 ],
 [
  "^같은 단계 묶음을 ([\\d.,]+)번 했습니다(.*?)$",
  "Did the same group of steps $1 times$2"
 ],
 [
  "^반복 요청한 작업 · 다른 기록 ([\\d.,]+)곳$",
  "Asked again · $1 other records"
 ],
 [
  "^변환 안 함 · 페이지 스크립트 (.*?)$",
  "Not carried over · page script $1"
 ],
 [
  "^(.*?)의 요청 · (.*?) 승인 · 지문 (.*?)$",
  "Requested by $1 · approved $2 · fingerprint $3"
 ],
 [
  "^이 탭에서 (.*?)할 것이 없습니다\\.$",
  "Nothing to $1 in this tab."
 ],
 [
  "^진행 중인 회차를 마치면 → (.*?)$",
  "When the round in progress finishes → $1"
 ],
 [
  "^\\(대기 합계 (.*?) \\+ 실행 시간\\)$",
  "(total wait $1 + run time)"
 ],
 [
  "^✓ 답을 받았습니다: (.*?) \\(([\\d.,]+)초\\)$",
  "✓ Got an answer: $1 ($2s)"
 ],
 [
  "^'(.*?)'의 📍 표시를 껐습니다\\.$",
  "Turned off the 📍 mark on '$1'."
 ],
 [
  "^변수 '(.*?)'을\\(를\\) 삭제합니다\\.$",
  "Deletes the variable '$1'."
 ],
 [
  "^🛠️ \"(.*?)\" 고급 모드로 편집$",
  "🛠️ Edit \"$1\" in advanced mode"
 ],
 [
  "^📍 \"(.*?)\" 좌표 화면에서 수정$",
  "📍 Edit \"$1\" coordinates on screen"
 ],
 [
  "^🗑️ \"(.*?)\" 액션 풀에서 삭제$",
  "🗑️ Delete \"$1\" from the action pool"
 ],
 [
  "^사이클 관리에서 ([\\d.,]+)번 액션 열기$",
  "Open action #$1 in cycle management"
 ],
 [
  "^· 같은 사이클이 ([\\d.,]+)번에도 있음$",
  "· the same cycle is also at #$1"
 ],
 [
  "^그다음 (.*?)~(.*?) 중 무작위로 대기$",
  "Then waits a random $1~$2"
 ],
 [
  "^\"([^.?!\\n·]{0,40}?)\" 목록마다 \\(→ \\$\\{([^.?!\\n·]{0,40}?)\\}\\)$",
  "For each item in \"$1\" (→ ${$2})"
 ],
 [
  "^반복이 다 끝난 뒤 (.*?) 대기$",
  "Wait $1 after all repeats finish"
 ],
 [
  "^변수 ‘(.*?)’에 텍스트 ‘(.*?)’ 저장$",
  "Store the text ‘$2’ in variable ‘$1’"
 ],
 [
  "^기록을 찾는 중 \\((.*?)/(.*?) 파일\\)$",
  "Looking for records ($1/$2 files)"
 ],
 [
  "^사용 가능 · 마지막 사용 (.*?)$",
  "Ready · last used $1"
 ],
 [
  "^AI 연결 ([\\d.,]+)개를 해제했습니다\\.$",
  "Disconnected $1 AI connections."
 ],
 [
  "^저장됨 — 이제 (.*?): (.*?) 또는 (.*?)$",
  "Saved — $1: $2 or $3"
 ],
 [
  "^⏰ (.*?)마다 돌도록 맞췄습니다(.*?)\\.$",
  "⏰ Set to run $1$2."
 ],
 [
  "^0\\}마다 돌도록 맞췄습니다(.*?)\\.$",
  "Set to run {0}$1."
 ],
 [
  "^이 PC 값을 유지한 변수: (.*?)$",
  "Variables that kept this PC's values: $1"
 ],
 [
  "^'(.*?)'의 단축키를 삭제했습니다\\.$",
  "Removed the shortcut for '$1'."
 ],
 [
  "^아직 ([\\d.,]+)곳에서 사용하고 있습니다:$",
  "It's still used in $1 places:"
 ],
 [
  "^([\\d.,]+)개 원본 이벤트 → ([\\d.,]+)개 행동$",
  "$1 original events → $2 actions"
 ],
 [
  "^사용자 지정 순서로 실행: (.*?)$",
  "Runs in custom order: $1"
 ],
 [
  "^· (.*?)이 표시될 때까지 최대 ([\\d.,]+)초$",
  "· up to $2s for $1 to appear"
 ],
 [
  "^현재 사이클\\((.*?)\\) 끝에 추가$",
  "Add to the end of the current cycle ($1)"
 ],
 [
  "^사이클 실행 설정 수정: (.*?)$",
  "Edit cycle run settings: $1"
 ],
 [
  "^'(.*?)'을\\(를\\) 적용했습니다\\.$",
  "Applied '$1'."
 ],
 [
  "^· (.*?) · 화면 조작 ([\\d.,]+)번\\((.*?)\\)(.*?)$",
  "· $1 · $2 screen actions ($3)$4"
 ],
 [
  "^되돌릴 수 없을 수 있음 (.*?)$",
  "$1 may not be reversible"
 ],
 [
  "^'(.*?)'을\\(를\\) 저장했습니다\\.$",
  "Saved '$1'."
 ],
 [
  "^(.*?)을 켜면 바로 연결됩니다\\.$",
  "It connects as soon as you open $1."
 ],
 [
  "^✓ 저장됨 — (.*?): 권한 ([\\d.,]+)개$",
  "✓ Saved — $1: $2 permissions"
 ],
 [
  "^조건에 문제가 있습니다: (.*?)$",
  "There's a problem with the condition: $1"
 ],
 [
  "^최대 (.*?)(.*?) · 시간이 지나면 (.*?)$",
  "Up to $1$2 · when time runs out, $3"
 ],
 [
  "^‘(.*?)’ 조건을 삭제했습니다\\.(.*?)$",
  "Deleted the ‘$1’ condition.$2"
 ],
 [
  "^조각: (.*?) → 선택한 조각: (.*?)$",
  "Pieces: $1 → chosen piece: $2"
 ],
 [
  "^답을 받았습니다: (.*?) \\(([\\d.,]+)초\\)$",
  "Got an answer: $1 ($2s)"
 ],
 [
  "^고급 모드로 편집 \\((.*?) ([\\d.,]+)개\\)$",
  "Edit in advanced mode ($1 $2)"
 ],
 [
  "^🔍 \"(.*?)\" 사용 현황 보기$",
  "🔍 See where \"$1\" is used"
 ],
 [
  "^사이클 관리에서 ‘(.*?)’ 열기$",
  "Open ‘$1’ in cycle management"
 ],
 [
  "^([\\d.,]+)번 (.*?) 반복할 줄로 선택$",
  "Pick line $1 $2 to repeat"
 ],
 [
  "^스크린샷을 저장했습니다: (.*?)$",
  "Screenshot saved: $1"
 ],
 [
  "^(.*?)을\\(를\\) 내려받았습니다\\.$",
  "Downloaded $1."
 ],
 [
  "^⌨️ (.*?) 를 추가했습니다\\.$",
  "⌨️ Added $1."
 ],
 [
  "^‘(.*?)’ 뒤에 (.*?) 대기합니다\\.$",
  "Waits $2 after ‘$1’."
 ],
 [
  "^(.*?)이\\(가\\) 비어 있지 않음$",
  "$1 is not empty"
 ],
 [
  "^📌 '(.*?)'\\(으\\)로 고정$",
  "📌 Lock to '$1'"
 ],
 [
  "^이전 형식 백그라운드 감시(.*?)$",
  "Old-style background watch$1"
 ],
 [
  "^실행 후 (.*?)~(.*?) 무작위 대기$",
  "Random wait of $1~$2 after running"
 ],
 [
  "^마지막으로 정지한 위치: (.*?)(.*?)$",
  "Last stopped at: $1$2"
 ],
 [
  "^'(.*?)'의 저장하지 않은 내용$",
  "Unsaved changes in '$1'"
 ],
 [
  "^성공 ([\\d.,]+)회 · 실패 ([\\d.,]+)회$",
  "Worked $1 times · didn't work $2 times"
 ],
 [
  "^파일 ([\\d.,]+)개를 복원했습니다\\.(.*?)(.*?)(.*?)$",
  "Restored $1 files.$2$3$4"
 ],
 [
  "^관리형 브라우저 대상: (.*?)$",
  "Managed browser target: $1"
 ],
 [
  "^⚠️ 다시 할 수 없는 동작 ([\\d.,]+)개 - (.*)$",
  "⚠️ $1 actions can't be redone - $2"
 ],
 [
  "^명령·파일 작업만 있는 기록 ([\\d.,]+)개 보기$",
  "Show $1 command and file records"
 ],
 [
  "^명령·파일 작업만 있는 요청 ([\\d.,]+)개도 보기$",
  "Also show $1 requests that only used commands and files"
 ],
 [
  "^명령·파일 ([\\d.,]+)번$",
  "$1 commands and files"
 ],
 [
  "^관찰만 한 기록 ([\\d.,]+)개 보기$",
  "Show $1 observe-only records"
 ],
 [
  "^RUNNIVE 밖 단계 ([^.?!\\n·]{0,40}?)$",
  "$1 steps outside RUNNIVE"
 ],
 [
  "^적용 안 된 편집 ([\\d.,]+)개: (.*?)$",
  "$1 edits not applied: $2"
 ],
 [
  "^(.*?)성공 ([\\d.,]+)회 · 실패 ([\\d.,]+)회$",
  "$1Worked $2 times · didn't work $3 times"
 ],
 [
  "^(.*?)을 끄고 다시 켜는 중$",
  "Closing and reopening $1…"
 ],
 [
  "^최대 (.*?)(.*?) · 시간이 지나면$",
  "Up to $1$2 · when time runs out,"
 ],
 [
  "^‘(.*?)’ 전에 \\(([\\d.,]+)번째 액션\\)$",
  "Before ‘$1’ (action #$2)"
 ],
 [
  "^(.*?)마다 돌도록 맞췄습니다(.*?)\\.$",
  "Set to run $1$2."
 ],
 [
  "^'(.*?)'의 표시를 껐습니다\\.$",
  "Turned off the mark on '$1'."
 ],
 [
  "^\"(.*?)\" 좌표 화면에서 수정$",
  "Edit \"$1\" coordinates on screen"
 ],
 [
  "^몇 번 반복할지\\(2~(.*?)\\)$",
  "How many times to repeat (2~$1)"
 ],
 [
  "^👁 백그라운드 감시: (.*?)$",
  "👁 Background watch: $1"
 ],
 [
  "^⏹ 정지 \\(F10 · ([^.?!\\n·]{0,40}?)\\)$",
  "⏹ Stop (F10 · $1)"
 ],
 [
  "^0\\} 를 추가했습니다\\.$",
  "Added {0}."
 ],
 [
  "^사이클을 분리했습니다\\. (.*?)$",
  "Split the cycle. $1"
 ],
 [
  "^액션 ([\\d.,]+)개 · 트리거 ([\\d.,]+)개$",
  "$1 actions · $2 triggers"
 ],
 [
  "^(.*?) 파일을 내려받았습니다$",
  "Downloaded $1"
 ],
 [
  "^저장하지 못했습니다: (.*?)$",
  "Couldn't save: $1"
 ],
 [
  "^· 읽지 못한 파일 ([\\d.,]+)개$",
  "· $1 files couldn't be read"
 ],
 [
  "^선택한 단계 ([\\d.,]+)개로 만들기$",
  "Make from the $1 selected steps"
 ],
 [
  "^사이클 ([\\d.,]+)개 · 액션 ([\\d.,]+)개(.*?)$",
  "$1 cycles · $2 actions$3"
 ],
 [
  "^(.*?) 연결을 확인하는 중$",
  "Checking the $1 connection…"
 ],
 [
  "^\\(오늘만 ([\\d.,]+)번까지 늘림\\)$",
  "(raised to $1 for today only)"
 ],
 [
  "^저장됨 — (.*?): 권한 ([\\d.,]+)개$",
  "Saved — $1: $2 permissions"
 ],
 [
  "^복구하지 못한 연결 ([\\d.,]+)개$",
  "$1 connections couldn't be repaired"
 ],
 [
  "^'(.*?)'(.*?) 숫자가 아닙니다\\.$",
  "'$1'$2 isn't a number."
 ],
 [
  "^대략 (.*?)~([\\d.,]+)회 실행됩니다\\.$",
  "Runs about $1~$2 times."
 ],
 [
  "^(.*?) 액션을 수정했습니다\\.$",
  "Updated the $1 action."
 ],
 [
  "^(.*?) 액션을 추가했습니다\\.$",
  "Added a $1 action."
 ],
 [
  "^(.*?)을\\(를\\) 내려받았습니다$",
  "Downloaded $1"
 ],
 [
  "^새 버전으로 변경할까요\\? (.*?)$",
  "Switch to the new edition? $1"
 ],
 [
  "^\"(.*?)\" 고급 모드로 편집$",
  "Edit \"$1\" in advanced mode"
 ],
 [
  "^\"(.*?)\" 액션 풀에서 삭제$",
  "Delete \"$1\" from the action pool"
 ],
 [
  "^대기 트리거 (.*?) (.*?)$",
  "Trigger wait $1 $2"
 ],
 [
  "^(.*?)를 하지 못했습니다\\.$",
  "Couldn't $1."
 ],
 [
  "^이미지 ([\\d.,]+)개 → (.*?) 클릭$",
  "$1 images → click $2"
 ],
 [
  "^액션 ([\\d.,]+)개를 켰습니다\\.$",
  "Turned on $1 actions."
 ],
 [
  "^텍스트 ([\\d.,]+)개 \\(([^.?!\\n·]{0,40}?)\\) - ([^.?!\\n·]{0,40}?)$",
  "$1 texts ($2) - $3"
 ],
 [
  "^(.*?) 사용 위치 ([\\d.,]+)곳 보기$",
  "Show the $2 places $1 is used"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 사용 위치 · ([^.?!\\n·]{0,40}?)$",
  "Where ‘$1’ is used · $2"
 ],
 [
  "^사이클 속성 ([\\d.,]+)회 반복$",
  "Cycle property: repeat $1 times"
 ],
 [
  "^실행 순서에 ([\\d.,]+)번 있음$",
  "In the run order $1 times"
 ],
 [
  "^⚠️ '(.*?)' 액션을 실행하는 도중에 정지했습니다\\. 이미 실행됐는지 화면에서 확인한 뒤 선택하세요\\.$",
  "⚠️ It stopped while running the action '$1'. Check on screen whether it already ran, then choose."
 ],
 [
  "^'(.*?)' 다시 실행$",
  "Run '$1' again"
 ],
 [
  "^'(.*?)' 액션부터$",
  "From the action '$1'"
 ],
 [
  "^완료한 '(.*?)' 액션은 다시 실행하지 않습니다\\.$",
  "The finished action '$1' won't be repeated."
 ],
 [
  "^'(.*?)' 건너뛰기$",
  "Skip '$1'"
 ],
 [
  "^이미 실행됐을 때 선택하세요\\. 이 액션의 ([\\d.,]+)번째 반복부터 시작합니다\\.$",
  "Choose this if it already ran. Starts from repeat $1 of this action."
 ],
 [
  "^이미 실행됐을 때 선택하세요\\. '(.*?)' 액션부터 시작합니다\\.$",
  "Choose this if it already ran. Starts from the action '$1'."
 ],
 [
  "^더 보기 \\(([\\d.,]+)개 남음\\)$",
  "Show more ($1 left)"
 ],
 [
  "^탐색·재시도 ([\\d.,]+)개 보기$",
  "Show $1 explore/retry steps"
 ],
 [
  "^정하지 않은 단계 ([\\d.,]+)개$",
  "$1 undecided steps"
 ],
 [
  "^현재 할 수 없습니다: (.*?)$",
  "Can't do this now: $1"
 ],
 [
  "^알 수 없는 동작\\((.*?)\\)$",
  "Unknown action ($1)"
 ],
 [
  "^(⏰ )?ON — ([\\d.,]+)시간 ([\\d.,]+)분 뒤 전송$",
  "$1ON — sends in $2 h $3 min"
 ],
 [
  "^(⏰ )?ON — ([\\d.,]+)분 뒤 전송$",
  "$1ON — sends in $2 min"
 ],
 [
  "^‘변수 조작’ 전에 (.*?)$",
  "$1 before ‘Variable edit’"
 ],
 [
  "^📋 복사했습니다: (.*?)$",
  "📋 Copied: $1"
 ],
 [
  "^(.*?) 총 ([\\d.,]+)회 실행합니다\\.$",
  "Runs $1 $2 times in total."
 ],
 [
  "^이 사이클에 이미 ([\\d.,]+)번$",
  "Already in this cycle $1 times"
 ],
 [
  "^\"(.*?)\" 사용 현황 보기$",
  "See where \"$1\" is used"
 ],
 [
  "^원본 이벤트 ([\\d.,]+)개 선택$",
  "$1 original events selected"
 ],
 [
  "^사이클 ‘(.*?)’ ([\\d.,]+)번 액션$",
  "Action #$2 in cycle ‘$1’"
 ],
 [
  "^‘(.*?)’ 목록의 항목마다$",
  "For each item in the ‘$1’ list"
 ],
 [
  "^정지 \\(F10 · ([^.?!\\n·]{0,40}?)\\)$",
  "Stop (F10 · $1)"
 ],
 [
  "^스크립트 저장됨: (.*?)$",
  "Script saved: $1"
 ],
 [
  "^(.*?) 를 추가했습니다\\.$",
  "Added $1."
 ],
 [
  "^(.*?) ([\\d.,]+)번 반복합니다\\.(.*?)$",
  "Repeats $1 $2 times.$3"
 ],
 [
  "^텍스트 (.*?) → (.*?) 클릭$",
  "Text $1 → click $2"
 ],
 [
  "^🪟 ([^.?!\\n·]{0,40}?) \\(창 기준\\)$",
  "🪟 $1 (window-relative)"
 ],
 [
  "^전체 실행에서 ([\\d.,]+)번째$",
  "#$1 in the Run plan"
 ],
 [
  "^(.*?)이\\(가\\) 비어 있음$",
  "$1 is empty"
 ],
 [
  "^'(.*?)'\\(으\\)로 고정$",
  "Lock to '$1'"
 ],
 [
  "^없는 사이클 \\(([\\d.,]+)번\\)$",
  "Missing cycle (#$1)"
 ],
 [
  "^확인해 볼 것 ([\\d.,]+)개:$",
  "$1 things to check:"
 ],
 [
  "^전역 설정 변경됨: (.*?)$",
  "Global settings changed: $1"
 ],
 [
  "^사이클 ([\\d.,]+)개 \\(([^.?!\\n·]{0,40}?)\\) ·$",
  "$1 cycles ($2) ·"
 ],
 [
  "^⚠ 새로 생기는 (.*?):$",
  "⚠ New $1:"
 ],
 [
  "^사용자 개입 추정 ([\\d.,]+)곳$",
  "$1 places where a person may have stepped in"
 ],
 [
  "^, ([\\d.,]+)개 적용 안 됨$",
  ", $1 not applied"
 ],
 [
  "^RUNNIVE 밖 ([^.?!\\n·]{0,40}?)$",
  "Outside RUNNIVE $1"
 ],
 [
  "^변환 불가 ([\\d.,]+)개 제외$",
  "Leave out $1 that can't convert"
 ],
 [
  "^(.*?)을 켜면 연결됩니다$",
  "It connects when you open $1"
 ],
 [
  "^([\\d.,]+)번 더 실행하면 본전$",
  "Pays off after $1 more runs"
 ],
 [
  "^\\(사용 중: ‘([^.?!\\n·]{0,40}?)’\\)$",
  "(in use: ‘$1’)"
 ],
 [
  "^사이클 맨 끝에서 (.*?)$",
  "$1 at the end of the cycle"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 앞 \\(([\\d.,]+)번 줄\\)$",
  "Before ‘$1’ (line $2)"
 ],
 [
  "^추가 동작 없이 (.*?)$",
  "Do nothing and go $1"
 ],
 [
  "^(.*?) 1회 실행합니다\\.$",
  "Runs $1 once."
 ],
 [
  "^(.*?)~(.*?) 중 무작위 대기$",
  "Random wait of $1~$2"
 ],
 [
  "^이번 항목: \\$\\{([^.?!\\n·]{0,40}?)\\}$",
  "This item: ${$1}"
 ],
 [
  "^🧩 \"([^.?!\\n·]{0,40}?)\" 분할하기$",
  "🧩 Split \"$1\""
 ],
 [
  "^· 그중 ([\\d.,]+)개 제외됨$",
  "· $1 of them left out"
 ],
 [
  "^백그라운드 감시 (.*?) (.*?)$",
  "Background watch $1 $2"
 ],
 [
  "^나머지 ([\\d.,]+)건 더 보기$",
  "Show the other $1"
 ],
 [
  "^⏳ 그다음 (.*?) 대기$",
  "⏳ Then waits $1"
 ],
 [
  "^🔁 전체 반복: ([^.?!\\n·]{0,40}?)$",
  "🔁 Repeat all: $1"
 ],
 [
  "^백그라운드 감시: (.*?)$",
  "Background watch: $1"
 ],
 [
  "^→ (.*?) 를 누릅니다$",
  "→ presses $1"
 ],
 [
  "^⏳ (.*?)까지 대기$",
  "⏳ Wait until $1"
 ],
 [
  "^0\\}까지 대기$",
  "Wait until {0}"
 ],
 [
  "^0\\} \\(창 기준\\)$",
  "0} (window-relative)"
 ],
 [
  "^⏸ 일시정지 \\(([^.?!\\n·]{0,40}?)\\)$",
  "⏸ Pause ($1)"
 ],
 [
  "^반복 ([^.?!\\n·]{0,40}?)\\(최대 ×([^.?!\\n·]{0,40}?)\\)$",
  "Repeat $1 (up to ×$2)"
 ],
 [
  "^· 변경되는 값 ([\\d.,]+)개$",
  "· $1 changing values"
 ],
 [
  "^현재 열린 매크로(.*?)$",
  "Currently open macro$1"
 ],
 [
  "^후보 ([\\d.,]+)개 중 하나(.*?)(.*?)$",
  "One of $1 options$2$3"
 ],
 [
  "^⚠ 명령 실행: ([^.?!\\n·]{0,40}?)$",
  "⚠ Runs command: $1"
 ],
 [
  "^매크로 시작 \\((.*?)\\)$",
  "Start macro ($1)"
 ],
 [
  "^사이클 ‘(.*?)’ 실행$",
  "Run cycle ‘$1’"
 ],
 [
  "^이 (.*?) 마치고 정지$",
  "Finish this $1 and stop"
 ],
 [
  "^화면 좌표: ([^.?!\\n·]{0,40}?), ([^.?!\\n·]{0,40}?)$",
  "Screen coordinates: $1, $2"
 ],
 [
  "^창 기준 좌표: (.*?)$",
  "Window-relative coordinates: $1"
 ],
 [
  "^컨트롤 클래스: (.*?)$",
  "Control class: $1"
 ],
 [
  "^컨트롤 텍스트: (.*?)$",
  "Control text: $1"
 ],
 [
  "^지정한 영역: ([\\d.,]+)개$",
  "Selected areas: $1"
 ],
 [
  "^지금 저장하면: (.*?)\\.$",
  "If stored now: $1."
 ],
 [
  "^\\(저장된 매크로: 버전 ([\\d.,]+)\\)$",
  "(current is edition $1)"
 ],
 [
  "^(.*?) 동안 입력 없음$",
  "No input for $1"
 ],
 [
  "^([\\d.,]+)개 지점 · 끝 ([^.?!\\n·]{0,40}?)$",
  "$1 points · end $2"
 ],
 [
  "^없는 사이클 \\((.*?)\\)$",
  "Missing cycle ($1)"
 ],
 [
  "^반복은 ([^.?!\\n·]{0,40}?) → ([^.?!\\n·]{0,40}?)$",
  "Repeat: $1 → $2"
 ],
 [
  "^🔀 조건 분기: ([^.?!\\n·]{0,40}?)$",
  "🔀 Branch: $1"
 ],
 [
  "^⏳ 조건 대기: ([^.?!\\n·]{0,40}?)$",
  "⏳ Wait: $1"
 ],
 [
  "^지금은 (.*?)입니다\\.$",
  "It's $1 now."
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 창 안에서$",
  "Inside the ‘$1’ window"
 ],
 [
  "^전체 실행 ([\\d.,]+)번째$",
  "#$1 in the Run plan"
 ],
 [
  "^이미지 ([\\d.,]+)개 \\(([^.?!\\n·]{0,40}?)\\)$",
  "$1 images ($2)"
 ],
 [
  "^질문 대상: ([^.?!\\n·]{0,40}?) ·$",
  "Asked: $1 ·"
 ],
 [
  "^([\\d.,]+)번째 항목 · ([^.?!\\n·]{0,40}?)$",
  "Item $1 · $2"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 성공 확인$",
  "‘$1’ success check"
 ],
 [
  "^실행 후 (.*?) 대기$",
  "Wait $1 after running"
 ],
 [
  "^1\\} 제외 \\(([^.?!\\n·]{0,40}?)\\)$",
  "Remove {1} ($1)"
 ],
 [
  "^(.*?)에 저장했습니다$",
  "Saved to $1"
 ],
 [
  "^\\(문제 있던 ([^.?!\\n·]{0,40}?)\\)$",
  "($1 had problems)"
 ],
 [
  "^새로 생기는 (.*?):$",
  "New $1:"
 ],
 [
  "^창 제목 저장 (.*?)$",
  "Save window title $1"
 ],
 [
  "^AI 판단 “([^.?!\\n·]{0,40}?)”$",
  "AI decision “$1”"
 ],
 [
  "^사용자 확인 “([^.?!\\n·]{0,40}?)”$",
  "Person check “$1”"
 ],
 [
  "^대화 상자 “([^.?!\\n·]{0,40}?)”$",
  "Dialog “$1”"
 ],
 [
  "^결과 파일 “([^.?!\\n·]{0,40}?)”$",
  "Result file “$1”"
 ],
 [
  "^순서 끝에 추가(.*?)$",
  "Add to the end of the order$1"
 ],
 [
  "^액션 ‘([^.?!\\n·]{0,40}?)’ 실행$",
  "Run action ‘$1’"
 ],
 [
  "^복사했습니다: (.*?)$",
  "Copied: $1"
 ],
 [
  "^실행할 때마다 (.*?)(.*?)$",
  "Each run $1$2"
 ],
 [
  "^다른 사이클 ([\\d.,]+)곳$",
  "$1 other cycles"
 ],
 [
  "^액션 재시도 ([\\d.,]+)개$",
  "$1 action retries"
 ],
 [
  "^(.*?) (.*?)마다 실행됩니다\\.$",
  "Runs $2 $1."
 ],
 [
  "^\\(받은 답: ([^.?!\\n·]{0,40}?)\\)$",
  "(answer received: $1)"
 ],
 [
  "^· 그 외에 ([\\d.,]+)곳$",
  "· $1 more"
 ],
 [
  "^🖼 이미지 ([\\d.,]+)개$",
  "🖼 $1 images"
 ],
 [
  "^📝 텍스트 ([\\d.,]+)개$",
  "📝 $1 texts"
 ],
 [
  "^([\\d.,]+)개 이벤트 선택$",
  "$1 events selected"
 ],
 [
  "^사이클 설정: (.*?)$",
  "Cycle settings: $1"
 ],
 [
  "^그다음 (.*?) 대기$",
  "Then waits $1"
 ],
 [
  "^(.*?) 아래로$",
  "Move all of $1 down"
 ],
 [
  "^문법 오류([^.?!\\n·]{0,40}?): ([^.?!\\n·]{0,40}?)$",
  "Syntax error$1: $2"
 ],
 [
  "^(.*?)까지 대기$",
  "Wait until $1"
 ],
 [
  "^페이지의 첫 (.*?)$",
  "First $1 on the page"
 ],
 [
  "^· 결과→\"([^.?!\\n·]{0,40}?)\"$",
  "· result→\"$1\""
 ],
 [
  "^· 경로→\"([^.?!\\n·]{0,40}?)\"$",
  "· path→\"$1\""
 ],
 [
  "^· 코드→\"([^.?!\\n·]{0,40}?)\"$",
  "· code→\"$1\""
 ],
 [
  "^([^.?!\\n·]{0,40}?) \\(창 기준\\)$",
  "$1 (window-relative)"
 ],
 [
  "^([^.?!\\n·]{0,40}?)\\(으\\)로 이동$",
  "Go to $1"
 ],
 [
  "^\\| 반복: ([\\d.,]+)회$",
  "| repeat: $1 times"
 ],
 [
  "^변수 조작 ([\\d.,]+)개$",
  "$1 variable edits"
 ],
 [
  "^액션 (.*?) 선택$",
  "Select action $1"
 ],
 [
  "^최근 판단 ([\\d.,]+)번$",
  "Last $1 decisions"
 ],
 [
  "^([^.?!\\n·]{0,40}?) / ([\\d.,]+)개 조건$",
  "$1 / $2 conditions"
 ],
 [
  "^사이클 맨 끝(.*?)$",
  "End of cycle$1"
 ],
 [
  "^영향 ([\\d.,]+)개 보기$",
  "Show $1 affected"
 ],
 [
  "^영향 ([\\d.,]+)개 접기$",
  "Hide $1 affected"
 ],
 [
  "^일시정지 \\(([^.?!\\n·]{0,40}?)\\)$",
  "Pause ($1)"
 ],
 [
  "^▶ 재개 \\(([^.?!\\n·]{0,40}?)\\)$",
  "▶ Resume ($1)"
 ],
 [
  "^대기 시간 초과로 정지 (.*?)$",
  "$1 stopped after a wait timed out"
 ],
 [
  "^완료되지 않음 (.*?)$",
  "$1 didn't finish"
 ],
 [
  "^시작 실패 ([^.?!\\n·]{0,40}?)$",
  "$1 couldn't start"
 ],
 [
  "^결과 조건: ([^.?!\\n·]{0,40}?)$",
  "Result conditions: $1"
 ],
 [
  "^화면 조작 ([\\d.,]+)번$",
  "$1 screen actions"
 ],
 [
  "^원본 동작 ([\\d.,]+)개$",
  "$1 original actions"
 ],
 [
  "^창 보정 · ([^.?!\\n·]{0,40}?)$",
  "Window calibration · $1"
 ],
 [
  "^변환 안 함 · ([^.?!\\n·]{0,40}?)$",
  "Not carried over · $1"
 ],
 [
  "^참고 사항 ([^.?!\\n·]{0,40}?)$",
  "Good to know $1"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 대기$",
  "Wait for ‘$1’"
 ],
 [
  "^실행 입력: ([^.?!\\n·]{0,40}?)$",
  "Run input: $1"
 ],
 [
  "^작업 폴더: ([^.?!\\n·]{0,40}?)$",
  "Working folder: $1"
 ],
 [
  "^현재 연결 ([\\d.,]+)개$",
  "$1 connected now"
 ],
 [
  "^명령 실행: ([^.?!\\n·]{0,40}?)$",
  "Runs command: $1"
 ],
 [
  "^수정할 작업: ([^.?!\\n·]{0,40}?)$",
  "Task to edit: $1"
 ],
 [
  "^검사 메모: ([^.?!\\n·]{0,40}?)$",
  "Check notes: $1"
 ],
 [
  "^호출 문구: ([^.?!\\n·]{0,40}?)$",
  "Trigger phrase: $1"
 ],
 [
  "^AI 판단 ([\\d.,]+)회$",
  "$1 AI decisions"
 ],
 [
  "^실패 원인: ([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)$",
  "Cause of failure: $1$2"
 ],
 [
  "^창 클래스: ([^.?!\\n·]{0,40}?)$",
  "Window class: $1"
 ],
 [
  "^주변 텍스트: ([^.?!\\n·]{0,40}?)$",
  "Nearby text: $1"
 ],
 [
  "^저장 완료: ([^.?!\\n·]{0,40}?)$",
  "Saved: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) / ([\\d.,]+)개 작업$",
  "$1 / $2 tasks"
 ],
 [
  "^F10 또는 ([^.?!\\n·]{0,40}?)$",
  "F10 or $1"
 ],
 [
  "^'([^.?!\\n·]{0,40}?)'의 새 값$",
  "New value for '$1'"
 ],
 [
  "^\"([^.?!\\n·]{0,40}?)\" 분할하기$",
  "Split \"$1\""
 ],
 [
  "^실행 안 됨 ([^.?!\\n·]{0,40}?)$",
  "Won't run $1"
 ],
 [
  "^실행 순서 ([\\d.,]+)번$",
  "Run order #$1"
 ],
 [
  "^(.*?) 위로$",
  "Move all of $1 up"
 ],
 [
  "^전체 반복: ([^.?!\\n·]{0,40}?)$",
  "Repeat all: $1"
 ],
 [
  "^👁 감시: ([^.?!\\n·]{0,40}?)$",
  "👁 Watch: $1"
 ],
 [
  "^(.*) 액션 펼치기$",
  "Expand $1 actions"
 ],
 [
  "^전역 설정 ([^.?!\\n·]{0,40}?)$",
  "Global settings $1"
 ],
 [
  "^대기: ([^.?!\\n·]{0,40}?)$",
  "Wait: $1"
 ],
 [
  "^· 영역 ([\\d.,]+)개$",
  "· $1 areas"
 ],
 [
  "^· 탭 \"([^.?!\\n·]{0,40}?)\"$",
  "· tab \"$1\""
 ],
 [
  "^· 최대 ([\\d.,]+)초$",
  "· up to $1s"
 ],
 [
  "^변수 조작 ([^.?!\\n·]{0,40}?)$",
  "Variable edit $1"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 창 안$",
  "Inside the ‘$1’ window"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 트리거$",
  "‘$1’ trigger"
 ],
 [
  "^백그라운드 (.*?)$",
  "Background $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 동안 반복$",
  "Repeat for $1"
 ],
 [
  "^사이클 ‘([^.?!\\n·]{0,40}?)’$",
  "Cycle ‘$1’"
 ],
 [
  "^매크로: ([^.?!\\n·]{0,40}?)$",
  "Workflow: $1"
 ],
 [
  "^· 요청: ([^.?!\\n·]{0,40}?)$",
  "· Request: $1"
 ],
 [
  "^액션 ([\\d.,]+)개([^.?!\\n·]{0,40}?) ·$",
  "$1 actions$2 ·"
 ],
 [
  "^접힌 단계 ([^.?!\\n·]{0,40}?)$",
  "$1 collapsed steps"
 ],
 [
  "^([^.?!\\n·]{0,40}?)실행 ([^.?!\\n·]{0,40}?)단계([^.?!\\n·]{0,40}?) ([^.?!\\n·]{0,40}?)$",
  "$1Run $2 steps$3 $4"
 ],
 [
  "^남은 결정 ([^.?!\\n·]{0,40}?)$",
  "$1 decisions left"
 ],
 [
  "^선택할 것: ([^.?!\\n·]{0,40}?)$",
  "To choose: $1"
 ],
 [
  "^등록됨 · ([^.?!\\n·]{0,40}?)$",
  "Registered · $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?)에 알려 둠$",
  "Told $1"
 ],
 [
  "^작업: ([^.?!\\n·]{0,40}?) ·$",
  "Task: $1 ·"
 ],
 [
  "^· 성공 ([\\d.,]+)%$",
  "· $1% success"
 ],
 [
  "^· 평균 ([\\d.,]+)초$",
  "· avg $1s"
 ],
 [
  "^재생에 약 ([^.?!\\n·]{0,40}?)$",
  "About $1 to play"
 ],
 [
  "^녹화 ([^.?!\\n·]{0,40}?) 시점([^.?!\\n·]{0,40}?)$",
  "At $1 in the recording$2"
 ],
 [
  "^영역 ([^.?!\\n·]{0,40}?) 제외$",
  "Remove area $1"
 ],
 [
  "^창 제목: ([^.?!\\n·]{0,40}?)$",
  "Window title: $1"
 ],
 [
  "^프로그램: ([^.?!\\n·]{0,40}?)$",
  "Program: $1"
 ],
 [
  "^픽셀 색: ([^.?!\\n·]{0,40}?)$",
  "Pixel color: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) \\(가져옴\\)$",
  "$1 (imported)"
 ],
 [
  "^다시 시도 ([^.?!\\n·]{0,40}?)$",
  "Retries $1"
 ],
 [
  "^정지 가능 ([^.?!\\n·]{0,40}?)$",
  "Can stop $1"
 ],
 [
  "^약 ([\\d.,]+)시간 ([\\d.,]+)분$",
  "About $1 h $2 min"
 ],
 [
  "^(.*) 액션 접기$",
  "Collapse $1 actions"
 ],
 [
  "^선택한 ([\\d.,]+)줄을$",
  "the $1 selected lines"
 ],
 [
  "^조건 분기: ([^.?!\\n·]{0,40}?)$",
  "Branch: $1"
 ],
 [
  "^제목 \"([^.?!\\n·]{0,40}?)\"$",
  "Title \"$1\""
 ],
 [
  "^· 외 ([\\d.,]+)개$",
  "· $1 more"
 ],
 [
  "^트리거 ([\\d.,]+)개$",
  "$1 triggers"
 ],
 [
  "^([\\d.,]+)개 선택됨$",
  "$1 selected"
 ],
 [
  "^이미지 ([\\d.,]+)개([^.?!\\n·]{0,40}?)$",
  "$1 images$2"
 ],
 [
  "^동기화: ([^.?!\\n·]{0,40}?)$",
  "Sync: $1"
 ],
 [
  "^액션 ([^.?!\\n·]{0,40}?) ·$",
  "Action $1 ·"
 ],
 [
  "^… 외 ([\\d.,]+)개$",
  "… and $1 more"
 ],
 [
  "^이미 만듦([^.?!\\n·]{0,40}?)$",
  "Already made$1"
 ],
 [
  "^선택함 · ([^.?!\\n·]{0,40}?)$",
  "Chosen · $1"
 ],
 [
  "^재시도 ([\\d.,]+)회$",
  "$1 retries"
 ],
 [
  "^없는 조건([^.?!\\n·]{0,40}?)$",
  "Missing condition$1"
 ],
 [
  "^([\\d.,]+)번\\(없음\\)$",
  "#$1 (missing)"
 ],
 [
  "^건너뛰고 ([^.?!\\n·]{0,40}?)$",
  "Skip and go $1"
 ],
 [
  "^([\\d.,]+)번 사이클$",
  "Cycle #$1"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 제외$",
  "Remove ‘$1’"
 ],
 [
  "^· ([^.?!\\n·]{0,40}?) 등록$",
  "· registered $1"
 ],
 [
  "^이 버전: ([^.?!\\n·]{0,40}?)$",
  "This edition: $1"
 ],
 [
  "^이미지 ([\\d.,]+)개$",
  "$1 images"
 ],
 [
  "^텍스트 ([\\d.,]+)개$",
  "$1 texts"
 ],
 [
  "^([\\d.,]+)개 이벤트$",
  "$1 events"
 ],
 [
  "^“([^.?!\\n·]{0,40}?)” 입력$",
  "Typed “$1”"
 ],
 [
  "^액션 ‘([^.?!\\n·]{0,40}?)’$",
  "Action ‘$1’"
 ],
 [
  "^처음으로 ([^.?!\\n·]{0,40}?)$",
  "To start $1"
 ],
 [
  "^중단함 ([^.?!\\n·]{0,40}?)$",
  "Exits $1"
 ],
 [
  "^▶ ([^.?!\\n·]{0,40}?) 실행$",
  "▶ Run $1"
 ],
 [
  "^\\(줄 ([^.?!\\n·]{0,40}?)\\)$",
  "(line $1)"
 ],
 [
  "^주의: ([^.?!\\n·]{0,40}?)$",
  "Note: $1"
 ],
 [
  "^([\\d.,]+)개 기록$",
  "$1 recorded"
 ],
 [
  "^사이클 ([^.?!\\n·]{0,40}?)$",
  "Cycle $1"
 ],
 [
  "^([\\d.,]+)개 좌표$",
  "$1 coordinates"
 ],
 [
  "^· ([\\d.,]+)배속$",
  "· $1x speed"
 ],
 [
  "^‘([^.?!\\n·]{0,40}?)’ 창$",
  "the ‘$1’ window"
 ],
 [
  "^([^.?!\\n·]{0,40}?) / ([\\d.,]+)개$",
  "$1 / $2"
 ],
 [
  "^([\\d.,]+)회 반복$",
  "Repeat $1 times"
 ],
 [
  "^수열\\(([^.?!\\n·]{0,40}?)\\)$",
  "Sequence ($1)"
 ],
 [
  "^액션 ([\\d.,]+)개$",
  "$1 actions"
 ],
 [
  "^대상: ([^.?!\\n·]{0,40}?)$",
  "Target: $1"
 ],
 [
  "^영역 ([\\d.,]+)곳$",
  "$1 areas"
 ],
 [
  "^유사도 ([^.?!\\n·]{0,40}?)$",
  "Similarity $1"
 ],
 [
  "^종류: ([^.?!\\n·]{0,40}?)$",
  "Type: $1"
 ],
 [
  "^([\\d.,]+)개 조건$",
  "$1 conditions"
 ],
 [
  "^([\\d.,]+)회 실행$",
  "Run $1 times"
 ],
 [
  "^문제: ([^.?!\\n·]{0,40}?)$",
  "Problem: $1"
 ],
 [
  "^([\\d.,]+)개 원본$",
  "$1 original"
 ],
 [
  "^([\\d.,]+)개 포함$",
  "$1 included"
 ],
 [
  "^([\\d.,]+)개 제외$",
  "$1 left out"
 ],
 [
  "^([\\d.,]+)시간 전$",
  "$1 h ago"
 ],
 [
  "^([\\d.,]+)번 — ([^.?!\\n·]{0,40}?)$",
  "$1 times — $2"
 ],
 [
  "^조건 ([\\d.,]+)개$",
  "$1 conditions"
 ],
 [
  "^반복 ×([^.?!\\n·]{0,40}?)$",
  "Repeat ×$1"
 ],
 [
  "^실행 ([\\d.,]+)회([^.?!\\n·]{0,40}?)$",
  "$1 runs$2"
 ],
 [
  "^([\\d.,]+)% 절약$",
  "$1% saved"
 ],
 [
  "^그래도 ([^.?!\\n·]{0,40}?)$",
  "$1 anyway"
 ],
 [
  "^([^.?!\\n·]{0,40}?) \\(([\\d.,]+)개\\)$",
  "$1 ($2)"
 ],
 [
  "^([^.?!\\n·]{0,40}?) · ([\\d.,]+)개$",
  "$1 · $2"
 ],
 [
  "^([\\d.,]+)개 선택$",
  "$1 selected"
 ],
 [
  "^지금: ([^.?!\\n·]{0,40}?)$",
  "Now: $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) \\(([\\d.,]+)번\\)$",
  "$1 (#$2)"
 ],
 [
  "^대기 ([^.?!\\n·]{0,40}?)$",
  "Waits $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 아래로$",
  "Move $1 down"
 ],
 [
  "^([^.?!\\n·]{0,40}?)~([\\d.,]+)번 ([\\d.,]+)줄$",
  "lines $1~$2 ($3 lines)"
 ],
 [
  "^감시: ([^.?!\\n·]{0,40}?)$",
  "Watch: $1"
 ],
 [
  "^약 ([\\d.,]+)시간$",
  "About $1 h"
 ],
 [
  "^요청: ([^.?!\\n·]{0,40}?)$",
  "Requested by: $1"
 ],
 [
  "^추가 ([^.?!\\n·]{0,40}?)$",
  "Added $1"
 ],
 [
  "^변경 ([^.?!\\n·]{0,40}?)$",
  "Changed $1"
 ],
 [
  "^삭제 ([^.?!\\n·]{0,40}?)$",
  "Removed $1"
 ],
 [
  "^조건 ([^.?!\\n·]{0,40}?)$",
  "Condition $1"
 ],
 [
  "^키: ([^.?!\\n·]{0,40}?)$",
  "Key: $1"
 ],
 [
  "^파일 ([^.?!\\n·]{0,40}?)$",
  "File $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 수정$",
  "Edit $1"
 ],
 [
  "^\\(([\\d.,]+)번\\)$",
  "(#$1)"
 ],
 [
  "^액션 ([^.?!\\n·]{0,40}?)$",
  "Action $1"
 ],
 [
  "^공유 ([^.?!\\n·]{0,40}?)$",
  "Shared $1"
 ],
 [
  "^영역 ([^.?!\\n·]{0,40}?)$",
  "Area $1"
 ],
 [
  "^외 ([\\d.,]+)개$",
  "and $1 more"
 ],
 [
  "^매일 ([^.?!\\n·]{0,40}?)$",
  "Every day $1"
 ],
 [
  "^대기 ([^.?!\\n·]{0,40}?)$",
  "Wait $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 동안$",
  "For $1"
 ],
 [
  "^([\\d.,]+)초 전$",
  "$1s ago"
 ],
 [
  "^([\\d.,]+)분 전$",
  "$1 min ago"
 ],
 [
  "^([\\d.,]+)일 전$",
  "$1 days ago"
 ],
 [
  "^비밀:([^.?!\\n·]{0,40}?)$",
  "secret:$1"
 ],
 [
  "^· ([\\d.,]+)초$",
  "· $1s"
 ],
 [
  "^작업 ([^.?!\\n·]{0,40}?)$",
  "Task $1"
 ],
 [
  "^실패 ([^.?!\\n·]{0,40}?)$",
  "$1 failed"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 확인$",
  "Confirm $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 실패$",
  "$1 failed"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 계속$",
  "Continue $1"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 누름$",
  "$1 down"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 위로$",
  "Move $1 up"
 ],
 [
  "^([\\d.,]+)번 줄$",
  "line $1"
 ],
 [
  "^약 ([\\d.,]+)분$",
  "About $1 min"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 경과$",
  "$1 elapsed"
 ],
 [
  "^([\\d.,]+)밀리초$",
  "$1 ms"
 ],
 [
  "^([^.?!\\n·]{0,40}?) ([\\d.,]+)개$",
  "$1 $2"
 ],
 [
  "^([\\d.,]+)회차([^.?!\\n·]{0,40}?)$",
  "Round $1$2"
 ],
 [
  "^([\\d.,]+)시간$",
  "$1 h"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 키$",
  "$1 key"
 ],
 [
  "^([^.?!\\n·]{0,40}?) 뗌$",
  "$1 up"
 ],
 [
  "^([\\d.,]+)텍스트([^.?!\\n·]{0,40}?)$",
  "$1 chars$2"
 ],
 [
  "^([\\d.,]+)시간$",
  "$1 h"
 ],
 [
  "^, (.+)$",
  ", $1"
 ],
 [
  "^([\\d.,]+)개$",
  "$1"
 ],
 [
  "^([\\d.,]+)개([^.?!\\n·]{0,40}?)$",
  "$1$2"
 ],
 [
  "^([\\d.,]+)곳$",
  "$1 places"
 ],
 [
  "^([\\d.,]+)번$",
  "$1 times"
 ],
 [
  "^([^.?!\\n·]{0,40}?)씩$",
  "by $1"
 ],
 [
  "^([\\d.,]+)분$",
  "$1 min"
 ],
 [
  "^([\\d.,]+)판$",
  "edition $1"
 ],
 [
  "^([\\d.,]+)칸$",
  "$1 cells"
 ],
 [
  "^([\\d.,]+)건$",
  "$1"
 ],
 [
  "^([\\d.,]+)초$",
  "$1s"
 ],
 [
  "^([\\d.,]+)분$",
  "$1 min"
 ]
]);
    en.parts = (en.parts || []).concat([
 [
  "RUNNIVE 폴더를 이동하면 명령을 다시 복사하세요\\. RUNNIVE가 켜져 있지 않으면 먼저 켭니다\\. 처음 한 번은 RUNNIVE 화면에서 승인해야 시작하니, 등록하기 전에 명령 프롬프트에서 한 번 실행해 승인해 두세요\\(내용이 그대로면 다시 확인하지 않습니다\\)\\.",
  "If you move the RUNNIVE folder, copy the command again. If RUNNIVE isn't open, it starts it first. The very first time it needs your approval in the RUNNIVE window, so run it once in Command Prompt and approve it before scheduling (it won't ask again if nothing changed)."
 ],
 [
  "창 제목에 포함된 단어를 입력하세요\\(예: 메모장 → ‘제목 없음 - 메모장’을 찾습니다\\)\\. 영어 Windows에서도 사용하려면 ‘메모장\\|Notepad’처럼 \\| 기호로 구분해 입력합니다\\.",
  "Enter a word from the window title (e.g. Notepad → matches ‘Untitled - Notepad’). To make it work on Korean Windows too, join names like ‘메모장|Notepad’."
 ],
 [
  "ctrl·alt·shift를 섞은 조합\\(예: ctrl\\+alt\\+1\\)이나 F11·F12 같은 기능 키로 정하세요\\. 키는 다른 프로그램에도 그대로 전달됩니다\\.",
  "Use a combination with ctrl, alt or shift (e.g. ctrl+alt+1) or a function key like F11 or F12. The key is still passed on to other programs."
 ],
 [
  "(.*?)에서 진행 중이던 답변이나 작업\\(그 안의 Claude Code·Codex 작업 포함\\)은 정지합니다\\. 터미널에서 따로 사용하는 것은 변경하지 않습니다\\.",
  "Any answer or task in progress in $1 (including Claude Code and Codex tasks inside it) will stop. Anything you use separately in a terminal isn't touched."
 ],
 [
  "🛟 (.*?)안전 모드로 켜져 있습니다 — AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기가 꺼져 있습니다\\.",
  "🛟 $1running in safe mode — scheduled hand-offs to AI, Telegram replies, macro shortcuts and browser pre-launch are off."
 ],
 [
  "한 번만 발생했다면 계속 사용해도 됩니다\\. 오류 보고를 전송해 주시면 오류를 수정하는 데 도움이 됩니다\\(매크로와 화면은 포함하지 않습니다\\)\\.",
  "If it only happened once, you can keep going. Sending an error report helps a lot with fixing it (your macros and screen aren't included)."
 ],
 [
  "⚠ 그 뒤에 '(.*?)'이\\(가\\) 다시 저장됐거나 AI가 변경했습니다 - 복구하면 이전 내용이 열립니다\\(파일은 변경하지 않습니다\\)\\.",
  "⚠ '$1' was saved again or changed by AI after that — restoring opens older content than that (the file is left as is)."
 ],
 [
  "(.*?)안전 모드로 켜져 있습니다 — AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기가 꺼져 있습니다\\.",
  "$1running in safe mode — scheduled hand-offs to AI, Telegram replies, macro shortcuts and browser pre-launch are off."
 ],
 [
  "• 단축키는 RUNNIVE가 켜져 있을 때만 작동합니다\\. 창을 최소화해도 작동하지만, 창을 닫으면 작동하지 않습니다\\.",
  "• RUNNIVE must be open for it to work — minimizing the window is fine, but closing it with X quits RUNNIVE and the shortcut stops too."
 ],
 [
  "그 뒤에 '(.*?)'이\\(가\\) 다시 저장됐거나 AI가 변경했습니다 - 복구하면 이전 내용이 열립니다\\(파일은 변경하지 않습니다\\)\\.",
  "'$1' was saved again or changed by AI after that — restoring opens older content than that (the file is left as is)."
 ],
 [
  "AI 연결\\(Claude·Codex 설정의 RUNNIVE 항목 포함\\)을 모두 해제하고 로그인하면 켜기를 끕니다\\.",
  "Disconnects all AI connections (including RUNNIVE entries in Claude and Codex settings) and turns off start at sign-in."
 ],
 [
  "• 켜 두면 지정한 시각에 실행하고, 다음 예약 시각까지 다시 대기합니다\\. 그동안 RUNNIVE를 켜 두세요\\. 정지할 때는 F10\\.",
  "• Once on, it waits until that time, runs, then waits for the next time. Keep RUNNIVE open meanwhile. Press F10 to stop."
 ],
 [
  "시작 직후 다시 종료되면 안전 모드로 시작하세요\\. 안전 모드는 예약과 매크로 단축키를 끄고 시작하며, 이번 한 번만 적용됩니다\\.",
  "If it shuts down again right after starting or acts strangely, try safe mode. It starts with schedules, macro shortcuts and the like turned off, just this once."
 ],
 [
  "지난번에 켠 RUNNIVE\\((.*?)\\)가 제대로 닫히지 않았습니다 - 강제 종료·충돌·정전·업데이트가 원인일 수 있습니다\\.",
  "RUNNIVE ($1) didn't close properly last time — this happens after a forced shutdown, crash, power cut or update."
 ],
 [
  "앞으로 이 판단은 AI·사용자에게 질문하지 않고 항상 '(.*?)'\\(으\\)로 진행합니다\\. 매크로 파일이 바로 저장되고,",
  "From now on this decision won't ask AI or a person and will always go with '$1'. The macro file is saved right away, and"
 ],
 [
  "AI용 작업 설명서, 원격 알림 주소·봇 토큰, 앱 브라우저 로그인도 삭제합니다\\. 매크로와 데이터 폴더는 삭제되지 않습니다\\. 계속할까요\\?",
  "Also deletes AI task guides, remote alert URLs and bot tokens, and in-app browser logins. Macros and the data folder remain untouched. Continue?"
 ],
 [
  "영역을 정하지 않으면 맨 앞 창만 AI에게 전송합니다\\(⚙️ 설정 → AI 연결에서 변경하거나 권한을 끌 수 있습니다\\)\\.",
  "If no area is set, it only shows the front window (you can change this or turn the permission off in ⚙️ Settings → AI connections)."
 ],
 [
  "프로그램을 ‘(.*?)’에서 ‘(.*?)’\\(으\\)로 변경했습니다\\. 그런데 사이클 ‘(.*?)’은\\(는\\) 아직",
  "You changed the program from ‘$1’ to ‘$2’. But the cycle ‘$3’ still"
 ],
 [
  "변경하기 전 내용은 🕘 버전에 저장됩니다\\. 화면이 달라져도 고정한 답을 사용하므로, 답이 항상 같은 경우에만 고정하세요\\.",
  "the state before the change is kept in 🕘 Versions. It goes with this answer even if the screen is different, so lock it only if it's truly always the same."
 ],
 [
  "안전 모드에서는 AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기가 꺼집니다\\.",
  "In safe mode, scheduled hand-offs to AI, Telegram replies, macro shortcuts and browser pre-launch are turned off."
 ],
 [
  "— 단체방이라 📱 질문에 버튼으로 답하기는 사용할 수 없습니다\\. 봇과 1:1로 말을 건 뒤 다시 찾으세요\\.",
  "— this is a group chat, so 📱 answering questions with buttons won't work. Message the bot in a 1:1 chat and try again."
 ],
 [
  "• 이 PC에서 명령줄로 RUNNIVE를 직접 실행하는 방법은 차단되지 않습니다 - 그 AI 앱도 꺼 주세요\\.",
  "• Calling RUNNIVE directly from the command line on this PC isn't blocked — close those AI apps too."
 ],
 [
  "예: 경고가 표시되지 않은 실행에서 계속 대기합니다\\. 최대 대기 시간을 설정하는 것을 권장합니다\\.",
  "For example, in a run where the warning doesn't appear, it stays stuck at that spot. Setting the max wait to a few seconds is recommended."
 ],
 [
  "현재 화면에서는 '(.*?)'을\\(를\\) 찾지 못했습니다\\. 찾을 화면을 열어 둔 뒤 다시 눌러 보세요\\.",
  "Couldn't find '$1' on the current screen. Bring up the screen to search, then try again."
 ],
 [
  "승인 전 시험 실행에서도 이 액션들은 실제로 일어납니다\\(되돌릴 수 없는 일이면 실행해 보지 마세요\\)\\.",
  "These actions really happen even in a test run before approval (don't try it if they can't be undone)."
 ],
 [
  "지금 RUNNIVE가 완전히 끄고 다시 켤까요\\? (.*?)에서 진행 중이던 답변이나 작업은 정지합니다\\.",
  "Should RUNNIVE fully close and restart it now? Any answer or task in progress in $1 will stop."
 ],
 [
  "RUNNIVE 브라우저의 로그인 상태와 사이트 데이터\\(캐시·기록·사이트 권한 포함\\)가 초기화됩니다\\.",
  "The RUNNIVE browser's sign-in state and site data (including cache, history and site permissions) will be reset."
 ],
 [
  "① \\[📧 메일 쓰기\\]를 누르면 (.*?)에 받는 사람·제목·내용이 채워진 새 메일이 열립니다\\.",
  "① Click [📧 Write email] to open a new email in $1 with the recipient, subject and body filled in."
 ],
 [
  "‘(.*?)’ 창 안에서만 누르고 입력합니다 — 그대로 두면 새 프로그램 창을 찾지 못해 정지합니다\\.",
  "clicks and types only inside the ‘$1’ window — left as is, it won't find the new program's window and will stop."
 ],
 [
  "판단하는 대상\\(메모·주문 등\\)이 실행마다 변경된다면 우연히 같은 답이 이어진 것일 수 있습니다\\.",
  "If what it decides on (notes, orders, etc.) changes every run, the same answer may have come up by chance."
 ],
 [
  "• 이미 승인한 매크로 목록은 유지됩니다\\. 삭제하려면 아래 '승인한 매크로 실행'에서 철회하세요\\.",
  "• Your approved macro list stays. To remove items, revoke them under 'Approved macro runs' below."
 ],
 [
  "글에 적혀 있던 저장한 보안 키와 같은 텍스트는 가렸습니다 - 받는 PC에서 🔐 보안 키 보관함에 보안 키를 저장하고, 가린 위치에 \\$\\{비밀:이름\\}을 입력하세요\\.",
  "Text matching your secrets was masked — the recipient should replace it with 🔐 secrets."
 ],
 [
  "Windows 작업 스케줄러의 \"프로그램 시작\"이나 배치 파일에 추가하면 이 매크로를 실행합니다\\.",
  "Put it in \"Start a program\" in Windows Task Scheduler or in a batch file to run this macro."
 ],
 [
  "🔐 저장한 보안 키와 원격 알림 주소·봇 토큰은 포함하지 않았습니다\\. 새 PC에서 다시 추가하세요\\.",
  "🔐 Secrets, remote alert addresses and bot tokens aren't included. Enter them again on the new PC."
 ],
 [
  "다른 메일\\(네이버·Gmail 등\\)을 사용하시면 새 메일의 받는 사람에 (.*?)을 입력하세요\\.",
  "If you use another mail service (Gmail, Outlook, etc.), put $1 as the recipient of a new email."
 ],
 [
  "대상 창이 열려 있어야 하며, 잘못 변환한 경우 실행 취소\\(↩\\)로 되돌릴 수 있습니다\\.",
  "The target window must be open. If it converts wrongly, you can undo it with Undo (↩)."
 ],
 [
  "저장한 보안 키와 원격 알림 주소·봇 토큰은 포함하지 않았습니다\\. 새 PC에서 다시 추가하세요\\.",
  "Secrets, remote alert addresses and bot tokens aren't included. Enter them again on the new PC."
 ],
 [
  "터미널로 전송한 AI 작업이 ([\\d.,]+)개 실행 중입니다\\. 닫으면 그 일도 정지합니다\\.",
  "$1 AI jobs sent to a terminal are running. Closing stops them too."
 ],
 [
  "이 시점의 내용으로 복원합니다\\. 지금 상태는 버전으로 남으니 다시 돌아올 수 있습니다\\.",
  "Goes back to the content at this point. The current state is kept as a version, so you can come back."
 ],
 [
  "메일 쓰기\\]를 누르면 (.*?)에 받는 사람·제목·내용이 채워진 새 메일이 열립니다\\.",
  "Write email] to open a new email in $1 with the recipient, subject and body filled in."
 ],
 [
  "버전에 저장됩니다\\. 화면이 달라져도 고정한 답을 사용하므로, 답이 항상 같은 경우에만 고정하세요\\.",
  "Versions. It goes with this answer even if the screen is different, so lock it only if it's truly always the same."
 ],
 [
  "질문에 버튼으로 답하기는 사용할 수 없습니다\\. 봇과 1:1로 말을 건 뒤 다시 찾으세요\\.",
  "answering questions with buttons won't work. Start a 1:1 chat with the bot, then look again."
 ],
 [
  "• 나중에 켜려면 ▶ 매크로 시작\\. 시각·요일을 변경하려면 이 버튼을 다시 누르세요\\.",
  "• To turn it on later, use ▶ Start macro. To change the time or days, press this button again."
 ],
 [
  "되돌린 '(.*?)'이\\(가\\) 열리고, 현재 열린 '(.*?)'은\\(는\\) 닫힙니다",
  "The restored '$1' opens, and the currently open '$2' closes"
 ],
 [
  "자동 저장본\\((.*?) · 사이클 ([\\d.,]+)개 · 액션 ([\\d.,]+)개",
  "Restore the autosave ($1 · $2 cycles · $3 actions"
 ],
 [
  "• 지금 진행 중인 실행에는 다음에 ▶ 시작할 때부터 반영됩니다\\. 정지할 때는 F10\\.",
  "• For a run in progress, it applies from the next ▶ Start. Press F10 to stop."
 ],
 [
  "· 볼 곳: 화면 \\((.*?), (.*?)\\) ~ \\((.*?), (.*?)\\)",
  "· where to look: screen ($1, $2) ~ ($3, $4)"
 ],
 [
  "\\(다른 대화방 ([\\d.,]+)개도 있었습니다 - 1:1 대화를 선택했습니다\\)",
  "($1 other chats found — picked the 1:1 chat)"
 ],
 [
  "저장 완료: (.*?) — 덮어쓰기 전 내용은 최근 작업의 🕘 버전에 저장됩니다",
  "Saved: $1 — the state before overwriting stays in 🕘 Versions under recent tasks"
 ],
 [
  "실행하는 동안에는 마우스·키보드가 움직이니 PC를 사용하지 않는 시간에 예약하세요\\.",
  "The mouse and keyboard move while it runs, so schedule it for when you're not using the PC."
 ],
 [
  "다음 액션부터 새 사이클로 분리하고, 새 사이클만 창에 연결할까요\\?",
  "Split the cycle from the next line on, and run only the split part inside that window?"
 ],
 [
  "시작 직후 종료가 연속으로 발생하면 다음에 시작할 때 안전 모드로 시작할지 확인합니다\\.",
  "If it keeps shutting down right after starting, RUNNIVE will ask you first next time."
 ],
 [
  "필요하면 💼 백업을 만든 뒤, 앱을 삭제하고 이 폴더를 직접 삭제하세요\\.",
  "If needed, make a 💼 backup first, then uninstall the app and delete this folder yourself."
 ],
 [
  "볼 때마다 상태 바에 \"👁 연결된 AI가 화면을 봤습니다\"가 표시됩니다\\.",
  "Each time it looks, the status bar shows \"👁 Connected AI looked at the screen\"."
 ],
 [
  "예약이 아직 OFF 상태입니다\\. 저장만으로는 실행되지 않습니다\\. 지금 ON으로 변경할까요\\?",
  "The schedule is still OFF. Saving alone doesn't make it run. Turn it ON now?"
 ],
 [
  "저장한 뒤 실제로 실행해 결과 조건을 통과하면 '확인됨'이 됩니다\\.",
  "Once saved and actually run, it becomes 'Verified' if it passes the result conditions."
 ],
 [
  "다만 ([\\d.,]+)곳은 AI 앱 설정 파일을 정리하지 못했습니다",
  "However, the AI app settings file couldn't be cleaned up in $1 places"
 ],
 [
  "(.*?)은\\(는\\) 분할한 동작에 적용할 수 없어 제외했습니다\\.",
  "$1 was left out because it can't be applied to the split actions."
 ],
 [
  "받은 뒤 이 PC에서 수정한 내용을 삭제하고 다시 받을까요\\? (\\S+)",
  "Discard changes made on this PC since then and receive it again? $1"
 ],
 [
  "\\(저장하지 않은 변경은 ↩ 실행 취소로 복원할 수 있습니다\\)\\.",
  "(unsaved changes can be brought back with ↩ Undo)."
 ],
 [
  "Chrome이나 평소 Edge의 데이터에는 영향을 주지 않습니다\\.",
  "Chrome and your regular Edge data aren't affected."
 ],
 [
  ", 여러 줄은 목록 아래 ‘🔁 여러 줄 묶어 반복’을 누르세요",
  "; for multiple lines, click ‘🔁 Repeat lines together’ below"
 ],
 [
  "글에 적혀 있던 저장한 보안 키와 같은 텍스트는 가렸습니다 - 받는 쪽에서",
  "Text matching your secrets was masked — the recipient should replace it with"
 ],
 [
  "(.*?)\\. 저장한 보안 키·알림 설정·기록은 포함되지 않습니다\\.",
  "$1. Secrets, alert settings and history aren't included."
 ],
 [
  "아래 각 줄의 횟수에 (.*?)(.*?) 곱한 만큼 실행합니다\\.",
  "Each line below runs its own count multiplied by $1$2."
 ],
 [
  "작업 중이던 매크로가 저장되지 않은 채 종료된 것 같습니다\\.",
  "It looks like the macro you were working on closed without being saved."
 ],
 [
  "설정 → AI 연결에서 변경하거나 권한을 끌 수 있습니다\\)\\.",
  "Settings → AI connections)."
 ],
 [
  "지금 RUNNIVE가 (.*?)을 완전히 끄고 다시 켤까요\\?",
  "Should RUNNIVE fully close and restart $1 now?"
 ],
 [
  "— 기능을 꺼도 이 사이클들은 계속 창 기준으로 실행됩니다\\.",
  "— even if you turn the feature off, these cycles keep running relative to their window."
 ],
 [
  "백업을 만든 뒤, 앱을 삭제하고 이 폴더를 직접 삭제하세요\\.",
  "backup first, then uninstall the app and delete this folder yourself."
 ],
 [
  "(.*?)은 창을 닫아도 트레이에 남아 꺼지지 않습니다\\.",
  "$1 stays in the tray and doesn't quit when you close its window."
 ],
 [
  "저장 완료: (.*?) — 덮어쓰기 전 모습은 최근 작업의",
  "Saved: $1 — the state before overwriting stays in"
 ],
 [
  "이 패키지는 이미 저장된 '(.*?)'의 (.*?)입니다",
  "This package is the $2 of '$1' you already have"
 ],
 [
  "순서로 사용하고, 목록이 끝나면 마지막 값을 계속 사용합니다\\.",
  "are used in order, and the last value keeps being used after the list ends."
 ],
 [
  "순서로 사용하고, 목록이 끝나면 처음 값부터 다시 사용합니다\\.",
  "are used in order, and it starts over from the first value after the list ends."
 ],
 [
  "이 매크로의 AI 판단 ([\\d.,]+)개를 변경합니다\\.",
  "Changes $1 AI decisions in this macro."
 ],
 [
  "· 재부팅 뒤 다시 켜는 예약도 수정한 내용으로 이어집니다",
  "· the schedule that turns back on after a restart continues with the edited version too"
 ],
 [
  "• 잘못 눌러 돌기 시작하면 바로 정지 키: (\\S+)",
  "• Key that stops it right away if you start it by mistake: $1"
 ],
 [
  "\\(연결 키는 폐기됐으므로 접속은 이미 차단됐습니다\\):",
  "(the connection keys were revoked, so access is already blocked):"
 ],
 [
  "\\(대기 합계 (.*?)~(.*?) \\+ 실행 시간\\)",
  "(total wait $1~$2 + run time)"
 ],
 [
  "사용자에게만 질문하는 ([\\d.,]+)개는 그대로 둡니다\\.",
  "$1 that only ask a person are left as they are."
 ],
 [
  "승인하면 이 연결은 앞으로 화면을 볼 수 있습니다\\.",
  "If you allow it, this connection can see the screen from now on."
 ],
 [
  "대상: (.*?) \\(같은 이름이 여러 개면 전부\\)",
  "Target: $1 (all of them if several have the same name)"
 ],
 [
  "· (.*?)이 표시될 때까지 최대 ([\\d.,]+)초",
  "· up to $2s for $1 to appear"
 ],
 [
  "\\| 대기: (.*?)(.*?)~(.*?)(\\S+)",
  "| wait: $1$2~$3$4"
 ],
 [
  "· 찾다가 문제가 생겼습니다\\(다음에 다시 시도\\)",
  "· a problem came up while searching (will try again next time)"
 ],
 [
  "지금은 (.*?)입니다\\(줄마다 기본 1초\\)\\.",
  "It's $1 now (1 second per line by default)."
 ],
 [
  "(.*?) 아직 실제로 실행해 본 적이 없습니다\\.",
  "$1 Hasn't actually been run yet."
 ],
 [
  "영역을 정하지 않으면 맨 앞 창만 AI에게 전송합니다\\(",
  "If no area is set, it only shows the front window (you can change this or turn the permission off in"
 ],
 [
  "\\((.*?)은\\(는\\) 그대로 이동했습니다\\.\\)",
  "($1 was moved over as is.)"
 ],
 [
  "이 조건을 사용하던 (.*?)도 함께 정리했습니다\\.",
  "Also cleaned up the $1 that used this condition."
 ],
 [
  "이번 한 번만이고, 다시 켜면 원래대로입니다\\.",
  "This is just for this once; it goes back to normal when you restart."
 ],
 [
  "이번 한 번만 적용되며 다시 켜면 원래대로 돌아옵니다\\.",
  "Applies to this launch only; restarting returns to normal."
 ],
 [
  "— 반복이 끝난 뒤에 추가할 때",
  "— use this to add actions after the repeat finishes"
 ],
 [
  "사이클 ([\\d.,]+)개 \\((.*?)\\) ·",
  "$1 cycles ($2) ·"
 ],
 [
  "\\(맨 앞 시각 대기의 시각을 변경했습니다\\)",
  "(changed the time of the first wait-until-time)"
 ],
 [
  "매크로는 그대로 있고 만들기·실행도 됩니다\\.",
  "Your macros stay as they are, and you can still create and run them."
 ],
 [
  "매크로는 그대로 남아 있으며 만들기·실행도 됩니다\\.",
  "Your macros stay intact, and you can still create and run them."
 ],
 [
  "AI 연결 ([\\d.,]+)개를 해제했습니다\\.",
  "Disconnected $1 AI connections."
 ],
 [
  "· 같은 사이클이 ([\\d.,]+)번에도 있음",
  "· the same cycle is also at #$1"
 ],
 [
  "실행되는 동작 줄을 하나 이상 선택해 주세요\\.",
  "Pick at least one action line that runs."
 ],
 [
  "연결된 AI가 화면을 봤습니다\"가 표시됩니다\\.",
  "Connected AI looked at the screen\"."
 ],
 [
  "\\(대기 합계 (.*?) \\+ 실행 시간\\)",
  "(total wait $1 + run time)"
 ],
 [
  "\\(다른 사이클의 줄이라 새로 선택했습니다\\)",
  "(picked again because it was a line from another cycle)"
 ],
 [
  "\\(오늘만 ([\\d.,]+)번까지 늘림\\)",
  "(raised to $1 for today only)"
 ],
 [
  "필요하면 액션 설정에서 다시 지정하세요\\.",
  "Set it again in the action settings if needed."
 ],
 [
  "최대 (.*?)(.*?) · 시간이 지나면",
  "Up to $1$2 · when time runs out,"
 ],
 [
  "진행 중이던 답변이나 작업은 정지합니다\\.",
  "Any answer or task in progress will stop."
 ],
 [
  "\\(AI 판단 - 성공 확인에 사용할 수 없음\\)",
  "(AI decision — can't be used for success checks)"
 ],
 [
  "· 🔁 재부팅 후 자동으로 ON",
  "· 🔁 turns ON automatically after restart"
 ],
 [
  "(.*?)\\)을 복구할까요\\?(\\S+)",
  "$1)?$2"
 ],
 [
  "· 읽지 못한 파일 ([\\d.,]+)개",
  "· $1 files couldn't be read"
 ],
 [
  "· Claude Code\\(창 없이\\)",
  "· Claude Code (no window)"
 ],
 [
  "실행 중이던 매크로도 정지했습니다\\.",
  "The running macro was stopped too."
 ],
 [
  "이전 버전으로 복원할까요\\? (\\S+)",
  "Go back to the older edition? $1"
 ],
 [
  "\\(저장된 매크로: 버전 ([\\d.,]+)\\)",
  "(current is edition $1)"
 ],
 [
  "지난 두 번 연속으로 시작 직후 종료되어",
  "Shut down right after starting twice in a row, so"
 ],
 [
  ", ([\\d.,]+)개 적용 안 됨",
  ", $1 not applied"
 ],
 [
  "AI가 요청한 녹화를 버렸습니다\\.",
  "Discarded the AI-requested recording."
 ],
 [
  "AI 브라우저 작업을 종료했습니다\\.",
  "Ended the AI browser task."
 ],
 [
  "· 그중 ([\\d.,]+)개 제외됨",
  "· $1 of them left out"
 ],
 [
  "여러 줄 묶어 반복’을 누르세요",
  "Repeat several lines together’ below the list"
 ],
 [
  "· 변경되는 값 ([\\d.,]+)개",
  "· $1 changing values"
 ],
 [
  "· 스크린샷\\((.*?)(.*?)\\)",
  "· screenshot ($1$2)"
 ],
 [
  "\\| 대기: (.*?)(\\S+)",
  "| wait: $1$2"
 ],
 [
  "\\| 반복: ([\\d.,]+)회",
  "| repeat: $1 times"
 ],
 [
  "\\| 반복: (.*?)(\\S+)",
  "| repeat: $1$2"
 ],
 [
  "· 시작 → 끝 방향으로 끕니다",
  "· drags from start → end"
 ],
 [
  "· 그 외에 ([\\d.,]+)곳",
  "· $1 more"
 ],
 [
  "재부팅 후 자동으로 ON",
  "turns ON automatically after restart"
 ],
 [
  "↳ 최대 대기\\(0=무한\\):",
  "↳ Max wait (0 = forever):"
 ],
 [
  "파일은 복사해 두었습니다\\.",
  "The file has been copied."
 ],
 [
  "Ctrl 키를 누른 채 켜서",
  "Started with the Ctrl key held down, so"
 ],
 [
  "· 재부팅 후 OFF",
  "· OFF after restart"
 ],
 [
  ", 여러 줄은 목록 아래 ‘",
  "; for several lines, press ‘"
 ],
 [
  "· 영역 ([\\d.,]+)개",
  "· $1 areas"
 ],
 [
  "· 최대 ([\\d.,]+)초",
  "· up to $1s"
 ],
 [
  "· 최대 (?=\\S)",
  "· up to "
 ],
 [
  "· (.*?)(.*?) 반복",
  "· repeat $1$2"
 ],
 [
  "· Codex\\(창 없이\\)",
  "· Codex (no window)"
 ],
 [
  "· 마지막으로 사용함 (\\S+)",
  "· last used $1"
 ],
 [
  "· 성공 ([\\d.,]+)%",
  "· $1% success"
 ],
 [
  "· 평균 ([\\d.,]+)초",
  "· avg $1s"
 ],
 [
  "저장한 보안 키로 변경하세요\\.",
  "secrets."
 ],
 [
  "지금은 (.*?)입니다\\.",
  "It's $1 now."
 ],
 [
  "· 외 ([\\d.,]+)개",
  "· $1 more"
 ],
 [
  "\\(저장하지 않은 매크로\\)",
  "(unsaved macro)"
 ],
 [
  "· 호출 문구: (\\S+)",
  "· trigger phrase: $1"
 ],
 [
  "· ⌨️ 키보드 입력 있음",
  "· has ⌨️ keyboard input"
 ],
 [
  "· ([\\d.,]+)배속",
  "· $1x speed"
 ],
 [
  "· 시간 초과면 사용자에게 확인",
  "· ask on timeout"
 ],
 [
  "· 대기 시간 (\\S+)",
  "· rest $1"
 ],
 [
  "볼 때마다 상태 바에 \"",
  "Each time it looks, the status bar shows \""
 ],
 [
  "· 이 버전: (\\S+)",
  "· this version: $1"
 ],
 [
  "\\(계산 실패 시 값\\)",
  "(value if calculation fails)"
 ],
 [
  "· 수정할 곳: (\\S+)",
  "· where to fix: $1"
 ],
 [
  "· 사이 이동 (\\S+)",
  "· moves between $1"
 ],
 [
  "· 남은 시간 (\\S+)",
  "· $1 left"
 ],
 [
  "개만 보여 드립니다\\)",
  ")"
 ],
 [
  "· 결과→\"(.*?)\"",
  "· result→\"$1\""
 ],
 [
  "· 경로→\"(.*?)\"",
  "· path→\"$1\""
 ],
 [
  "· 코드→\"(.*?)\"",
  "· code→\"$1\""
 ],
 [
  "· 동기화: (\\S+)",
  "· sync: $1"
 ],
 [
  "· ([\\d.,]+)초",
  "· $1s"
 ],
 [
  "· 입력값: (\\S+)",
  "· input values: $1"
 ],
 [
  "… 순서로 변경됩니다\\.",
  "… in that order."
 ],
 [
  "켜져 있으면 끕니다\\.",
  "If it's running, it's stopped."
 ],
 [
  "🪟 앱 브라우저 ·",
  "🪟 App browser ·"
 ],
 [
  "· 탭 \"(.*?)\"",
  "· tab \"$1\""
 ],
 [
  "· 실패하면 사용자에게 확인",
  "· ask on failure"
 ],
 [
  "· 표시되지 않으면 사용자에게 확인",
  "· ask if it doesn't appear"
 ],
 [
  "· 시간 초과면 정지",
  "· stop on timeout"
 ],
 [
  "· 트리거 (\\S+)",
  "· trigger $1"
 ],
 [
  "- 열린 매크로 없음",
  "- no macro open"
 ],
 [
  "· 아직 사용한 적 없음",
  "· never used yet"
 ],
 [
  "· 파일 수정 허용",
  "· file edits allowed"
 ],
 [
  "실행하지 못했습니다:",
  "Couldn't run it:"
 ],
 [
  "추가에 실패했습니다:",
  "Couldn't add:"
 ],
 [
  "\\(창 제목 없음\\)",
  "(no window title)"
 ],
 [
  "· 재료 (\\S+)",
  "· from $1"
 ],
 [
  "· 인식되지 않으면 정지",
  "· stop if not found"
 ],
 [
  "· 포트 (\\S+)",
  "· port $1"
 ],
 [
  "· 꺼짐 (\\S+)",
  "· $1 off"
 ],
 [
  "· 서버 시각 기준",
  "· by server time"
 ],
 [
  "— 답이 갈렸습니다",
  "— the answers differed"
 ],
 [
  "· 실패 (\\S+)",
  "· $1 failed"
 ],
 [
  "· 접힌 (\\S+)",
  "· $1 collapsed"
 ],
 [
  "\\(삭제된 액션\\)",
  "(deleted action)"
 ],
 [
  "\\(사용 안 함\\)",
  "(not used)"
 ],
 [
  "· (.*?) 등록",
  "· registered $1"
 ],
 [
  "\\(사이클 없음\\)",
  "(no cycles)"
 ],
 [
  "· 여러 개 전부",
  "· all matches"
 ],
 [
  "· 실패하면 정지",
  "· stop on failure"
 ],
 [
  "· 표시되지 않으면 정지",
  "· stop if it doesn't appear"
 ],
 [
  "\\| 반복: 1회",
  "| repeat: once"
 ],
 [
  "— 모두 같은 답",
  "— all the same answer"
 ],
 [
  "변경하기 전 모습은",
  "the state before the change is kept in"
 ],
 [
  "· 사용자가 중단",
  "· stopped by user"
 ],
 [
  "· PC 안 AI",
  "· on-PC AI"
 ],
 [
  "→ 이 사이클 끝",
  "→ end of this cycle"
 ],
 [
  "키보드 입력 있음",
  "keyboard input"
 ],
 [
  "\\(적지 않음\\)",
  "(not given)"
 ],
 [
  "\\(액션 없음\\)",
  "(no actions)"
 ],
 [
  "앱 브라우저 ·",
  "App browser ·"
 ],
 [
  "→ 매크로 정지",
  "→ stop macro"
 ],
 [
  "버전에 저장됩니다",
  "Versions under recent tasks"
 ],
 [
  "↳ 실행할 액션",
  "↳ Action to run"
 ],
 [
  "· 화면 전체",
  "· full screen"
 ],
 [
  "· 영구 삭제",
  "· delete permanently"
 ],
 [
  "· 대기 안 함",
  "· don't wait"
 ],
 [
  "· 꺼둔 액션",
  "· turned-off action"
 ],
 [
  "· AI에게만",
  "· to AI only"
 ],
 [
  "— 단체방이라",
  "— it's a group chat, so"
 ],
 [
  "전부 보이면",
  "when all are visible"
 ],
 [
  "중 하나라도",
  "when any is visible"
 ],
 [
  "읽는 폴더:",
  "Folders read:"
 ],
 [
  "· 사용자에게",
  "· to a person"
 ],
 [
  "← 빈 값",
  "← empty value"
 ],
 [
  "· 휴지통",
  "· Recycle Bin"
 ],
 [
  "· 덮어씀",
  "· overwrite"
 ],
 [
  "· 관찰만",
  "· observe only"
 ],
 [
  "화면 조작",
  "Screen actions"
 ],
 [
  "· 포함",
  "· contains"
 ],
 [
  "필요하면",
  "If needed, make a"
 ],
 [
  "· 숨김",
  "· hidden"
 ],
 [
  "· 이미지",
  "· picture"
 ],
 [
  "· 폴더",
  "· folder"
 ],
 [
  "· 실패",
  "· failed"
 ],
 [
  "(\\d)초(?=$|[\\s|·),])",
  "$1s"
 ],
 [
  "(\\d)분(?=$|[\\s|·),])",
  "$1 min"
 ],
 [
  "(\\d)시간(?=$|[\\s|·),])",
  "$1 h"
 ],
 [
  "(\\d)회(?=$|[\\s|·),])",
  "$1 times"
 ]
]);
    en.blocks = Object.assign(en.blocks || {}, {
        "장면 이 순간 보기": "Scenes <span>View this moment</span>",
 "↩ 전체화면 종료": "↩️ Exit full screen",
 "AI 작업 정보와 어긋납니다": "🤖 Doesn't match the AI task info",
 "문법 가이드": "📄 Syntax guide",
 "지난번 RUNNIVE가 제대로 닫히지 않았습니다": "🧯 RUNNIVE didn't close properly last time",
 "자세한 내용은 도움말에 있습니다. 예전에 만든 매크로를 처음 실행할 때는 변경된 규칙을 상태줄에 한 번 알려 드립니다.": "Details are in ❓ Help. The first time you run a macro made earlier, the status bar tells you once about any changed rules.",
 "변경 사항": "📰 What's new",
 "해결되지 않으면 설정 → 진단의 [진단 ZIP 만들기]를 사용해 보세요.": "If it still fails, use [Create diagnostic ZIP] under ⚙️ Settings → Diagnostics.",
 "오류 보고": "🧯 Error report",
 "① [ 문의 창 열기]를 누르면 보고 글을 복사하고 문의 창을 엽니다. 문의 창에 붙여 넣으세요.": "① Click [💬 Open contact form] to copy the report text and open the contact form. Paste it there.",
 "② 메일 본문 입력란을 누르고 Ctrl+V를 누르면 파일이 첨부됩니다. 첨부되지 않으면 [ 파일 보기]로 연 폴더에서 파일을 메일 창으로 끌어다 놓으세요.": "② Click in the email body and press Ctrl+V to attach the file. If it doesn't attach, drag the file from the folder opened by [📂 Show file] into your email window.",
 "② [ 파일 보기]로 연 폴더에서 그 파일을 끌어다 놓거나, '파일 첨부'에서 선택하세요.": "② Drag the file from the folder opened by [📂 Show file], or pick it with 'Attach file'.",
 "메일 쓰기": "📧 Write email",
 "문의 창 열기": "💬 Open contact form",
 "파일 보기": "📂 Show file",
 "오류 보고 파일을 만들었습니다": "🧯 Error report file created",
 "저장 후 예제 열기": "💾 Save and open example",
 "대기는 바로 앞 동작의 '뒤에 대기'에 적고 를 누릅니다. 시작 전에 무언가를 기다리려면 '＋ 조건 추가'.": "To wait, enter it in 'Wait after' on the step just before and press ✓. To wait for something before starting, use '＋ Add condition'.",
 "지정한 시각까지 대기 (예: 매일 9시)": "⏰ Wait until a set time (e.g. every day at 9:00)",
 "없음 — 예약 매크로의 예약 실행 창에서 켭니다. 켜 두면 재부팅 뒤 로그인할 때 이 예약을 자동으로 다시 시작합니다.": "None — turn this on in a scheduled macro's ⏰ Run at set times window. When on, the schedule resumes automatically after sign-in, even after a restart.",
 "예약을 다시 켜려고 함께 켜졌을 수 있습니다. AI 이어가기 예약처럼 다른 일에 사용하고 있으면 그대로 두세요.": "It may have been turned on to resume your schedule. Leave it on if you use it for ⏰ Hand off to AI schedules.",
 "ON — 예약 시각까지 대기 중": "⏰ ON — waiting for the scheduled time",
 "OFF — ▶ 매크로 시작을 누르면 ON으로 변경됩니다": "⏰ OFF — click ▶ Start macro to turn it ON",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (좌클릭)": "👆 Point where you want to click and press F8 (left click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (우클릭)": "👆 Point where you want to click and press F8 (right click)",
 "클릭할 위치로 마우스를 이동한 후 F8을 누르세요 (휠 클릭)": "🖱 Point where you want to click and press F8 (middle click)",
 "클릭할 위치마다 F8을 누르세요. 모두 지정했으면 종료 (Esc)를 누르세요": "👆 Press F8 to mark each spot — choose Finish (Esc) when done",
 "드래그를 시작할 위치로 마우스를 이동한 후 F8을 누르세요": "🖐 Press F8 at the drag start point",
 "드래그를 끝낼 위치로 마우스를 이동한 후 F8을 누르세요": "🖐 Move to the drag end point and press F8",
 "↕ 마우스 휠을 스크롤하면 바로 추가됩니다": "↕️ Scroll the mouse wheel to add this action",
 "추가할 키를 누르세요. 입력을 기다리는 동안 다른 편집은 잠시 차단됩니다.": "⌨️ Press the key to add. Other editing is paused until you press a key or cancel.",
 "녹화 일시정지 — Pause 재개 · F8 종료": "⏸ Recording paused — Pause to resume, F8 to stop",
 "녹화 중 — F8 종료 · Pause 일시정지": "🔴 Recording — F8 to stop, Pause to pause",
 "이 사이클은 실행 순서에 없어 실행되지 않습니다.": "⚠ This cycle isn't in the run order, so it won't run.",
 "창 안에서만 입력하게": "🪟 Type only inside the window",
 "창 안에서도 변경할까요?": "🪟 Change it in \"in window\" too?",
 "어느 창 안에서만 실행할까요?": "🪟 Which window should it stay inside?",
 "'창 안에서' 칸을 표시했습니다 — 창 제목을 정하고 저장해야 이 사이클에 적용됩니다( 설정 → 일반에서 칸을 다시 감출 수 있습니다).": "🪟 The 'in window' field is now visible — set a window title and save to apply it to this cycle (you can hide the field again in ⚙️ Settings → General).",
 "붙여넣기": "📋 Paste",
 "앱 입력란에 값 입력": "🧩 Fill app field",
 "변수에 값 저장": "📥 Store value",
 "알림": "🔔 Alert",
 "파일 작업": "📁 File task",
 "수정": "✏️ Edit",
 "복제 (따로 수정할 사본)": "📄 Duplicate (a copy to edit separately)",
 "전체 실행 순서에 없음": "⚠ Not in the run order",
 "이 사이클에 조립된 액션이 없습니다. ➕ 라이브러리에서 추가로 액션을 연결하세요.": "No actions are assembled in this cycle. Link actions with <b>➕ Add from library</b>.",
 "이 사이클에 조립된 액션이 없습니다. 라이브러리에서 추가로 액션을 연결하세요.": "No actions are assembled in this cycle. Link actions with <b>➕ Add from library</b>.",
 "문제": "⚠ Problem",
 "사이클에서 제외 (조건은 삭제되지 않습니다)": "🗑 Remove from cycle (the condition stays)",
 "사이클에서 제외": "🗑 Remove from cycle",
 "이 액션만 1회 실행": "🧪 Run just this action once",
 "블록/스크립트용으로 분할": "🧩 Split for block/script use",
 "먼저 매크로를 저장해 주세요. 변경하기 전 모습을 버전에 저장한 뒤 고정합니다.": "Save the macro first. The current state is kept in 🕘 Versions before locking.",
 "판단 고정": "📌 Lock decision",
 "고정됨": "📌 Locked",
 "항상 같은 답": "💡 Always the same answer",
 "사용 위치 보기": "📍 Show where it's used",
 "지금 신호 전송": "📨 Send signal now",
 "현재 화면에서 찾기": "🔍 Look on screen now",
 "끝나면 시작하려던 대기를 취소했습니다.": "⏳ Canceled the queued start.",
 "AI 브라우저 작업 중": "🌐 AI is using the browser",
 "AI가 변경한 매크로": "🤖 Macro changed by AI",
 "현재 실행이 끝나면 시작합니다. 취소하려면 ■ 정지를 누르세요.": "⏳ Queued to start after the current run (press ■ Stop to cancel).",
 "이 값으로 리허설": "🔍 Rehearse with these values",
 "찾은 실수가 없습니다. 실제로 클릭하지 않고 미리 확인하려면 리허설을 실행하세요.": "No issues found. Run 🔍 Rehearsal to preview the macro without clicking.",
 "실행 로그 저장": "💾 Save run log",
 "실행 로그가 500건을 넘으면 자동으로 저장합니다.": "💾 Automatically saves the run log after 500 entries.",
 "이 복구 방법을 매크로에 적용하고 저장합니다. 이전 상태는 버전에 저장됩니다. 적용 후 리허설로 확인한 뒤 ▶ 다시 실행하세요.": "Applies and saves this recovery to your macro. The previous version stays in 🕘 Versions. Preview with 🔍 Rehearsal, then click ▶ Run again.",
 "다음 실행 결과에 따라 이 복구 방법의 기록(성공/실패)이 갱신됩니다. 되돌리려면 버전을 여세요.": "Your next real run updates this recovery's history (worked/didn't work). Open 🕘 Versions to revert.",
 "전체 백업": "💼 Full backup",
 "RUNNIVE를 삭제하기 전 정리": "🧹 Clean up before removing RUNNIVE",
 "원격 알림 저장 안 됨": "🔔 Remote alerts not saved",
 "원격 알림에서 변경한 내용을 아직 저장하지 않았습니다. 저장할까요?": "You have unsaved remote alert changes. Save before closing?",
 "권장 조치": "💡 Things to try",
 "이 매크로는 아래 명령을 실행합니다:": "⚠ This macro runs the commands below:",
 "이 매크로는 아래 파일·폴더를 변경합니다:": "⚠ This macro changes the files/folders below:",
 "이 매크로는 저장한 보안 키를 사용합니다(값은 보이지 않음):": "🔐 This macro uses saved secrets (values aren't shown):",
 "웹페이지에서 이렇게 합니다:": "🌐 On web pages it does this:",
 "웹페이지 안에서 아래 스크립트를 실행합니다:": "⚠ It runs the script below inside a web page:",
 "이 PC 밖(디스코드·텔레그램)으로 알림을 전송합니다:": "📤 It sends alerts outside this PC (Discord/Telegram):",
 "아래 프로그램을 강제로 끕니다(저장 안 한 내용이 사라질 수 있음):": "⚠ It force-quits the programs below (unsaved work may be lost):",
 "입력값이 들어가는 위험한 위치(값이 변경되면 다시 확인합니다):": "🔒 Risky spots where input values go (you'll be asked again if the values change):",
 "변경": "✏️ Changed",
 "매크로 설정": "⚙️ Macro settings",
 "확인할 것": "⚠ To check",
 "저장하기 전 이 내용 그대로 실제로 한 번 실행합니다(마우스·키보드가 움직입니다).": "Runs it <b>for real</b> once, exactly as is, before saving (the mouse and keyboard will move).",
 "AI가 화면을 보려고 합니다": "🖼 AI wants to see the screen",
 "AI에게 핵심 도구만 표시합니다": "🧰 AI sees only the core tools",
 "AI에게 모든 도구를 표시합니다": "🧰 AI sees all tools",
 "지금 다시 시작": "🔄 Restart now",
 "( 검색 설정 → 삭제한 기록 복원으로 복원할 수 있습니다)": "(You can undo this with ⚙ Search settings → Restore deleted records)",
 "완료": "✓ Done",
 "확정": "✓ Confirmed",
 "검토": "⚠ Review",
 "변환 불가": "✕ Can't convert",
 "화면 값?": "🔎 Screen value?",
 "참고": "💡 Note",
 "리허설 완료": "✓ Rehearsal finished",
 "연결하면 체크된 권한으로 시작합니다( 화면 확인은 AI가 처음 화면을 보려 할 때 확인하고 켭니다). 미리 변경해 두면 바로 저장되고 연결할 때 그대로 사용합니다.": "When connected, it starts with the checked permissions (🖼 Screen view is asked and turned on the first time the AI tries to see the screen). Changes made ahead of time are saved right away and used when it connects.",
 "말로 수정": "💬 Edit with words",
 "설정 → AI 연결 → 창 없이 질문에서 Claude Code·Codex·PC 안 AI 중 하나를 먼저 켜 주세요.": "Turn on Claude Code, Codex, or an on-device AI first in ⚙️ Settings → AI connections → Ask without a window.",
 "적용하면 수정 직전 상태가 버전으로 남아 에서 되돌릴 수 있습니다.": "Applying saves the previous state as a version that you can restore from 🕘.",
 "저장하면 아래 목록에 추가됩니다. 실행 전에 리허설로 확인하세요.": "Once saved, it goes into the list below. Check it with 🔍 Rehearsal before running.",
 "수정했습니다. 에서 되돌릴 수 있습니다.": "Edited. You can undo it from 🕘.",
 "AI 질문 상한": "🧮 AI question limit",
 "로그인하면 켜기": "🔁 Start at sign-in",
 "다음 로그인부터 RUNNIVE가 작업 표시줄에 켜집니다.": "🔁 RUNNIVE will start in the taskbar from your next sign-in.",
 "로그인할 때 켜지 않습니다.": "🔁 Won't start at sign-in.",
 "매크로 시작 (F9로 시작은 꺼 두었습니다 - 설정 → ▶ 실행)": "Start macro (starting with F9 is turned off — ⚙️ Settings → ▶ Run)",
 "F9시작 (꺼 둠)": "<kbd>F9</kbd> start (off)",
 "➕ 예약 추가로 만들어 보세요.": "Create one with <b>➕ Add schedule</b>.",
 "예약 추가로 만들어 보세요.": "Create one with <b>➕ Add schedule</b>.",
 "예약 수정": "⏰ Edit schedule",
 "지금 맞는 창이 없습니다. 전송할 프로그램을 실행하세요. 전송 시각에도 창이 없으면 전송하지 않습니다.": "⚠ No window matches now — keep that program open. If there's still none at that time, nothing is sent.",
 "주의: 다음 액션은 다른 사이클에서도 사용 중이라 다른 사이클의 동작도 함께 변경됩니다:": "⚠️ Note: the actions below are also used in other cycles, so they change there too:",
 "‘창 안에서’를 사용하려면 창 제목을 지정해야 합니다. ( 클릭으로 창 선택 또는 목록에서 선택)": "To use ‘In window’, set a window title. (🎯 click to pick a window, or choose from the list)",
 "액션 편집 창을 여는 중 문제가 생겼습니다. 다시 열어 보고, 같으면 설정 → 진단에서 진단 ZIP을 만들어 전송해 주세요.": "Something went wrong opening the action editor. Try opening it again; if it keeps happening, create a diagnostics ZIP in ⚙️ Settings → Diagnostics and send it to us.",
 "마커 표시": "Show markers 👁️‍🗨️",
 "마커 숨기기": "Hide markers 👁️",
 "다시 지정": "📍 Set again",
 "포인트 추가": "➕ Add point",
 "배속은 이 녹화 전체에 적용됩니다. 이 창이 열려 있는 동안은 실행할 수 없으니, 저장한 뒤 액션 목록의 로 이 녹화만 한 번 실행해 보세요.": "The speed applies to the whole recording. You can't run while this window is open, so save it and run just this recording once with 🧪 in the action list.",
 "액션 설정 이름 · 메모 · 입력 방식 · 실패하면 다시 시도": "Action settings <span>Name · memo · input method · retry on failure</span>",
 "이벤트 추가": "➕ Add event",
 "변수 조작 수정": "🔢 Edit variable edit",
 "조건이 없습니다. + 새 조건으로 먼저 만드세요.": "No conditions. Create one first with <b>+ New condition</b>.",
 "시간 조건은 지정한 시각까지 대기합니다 — 최대 대기를 0(제한 없음)으로 설정했습니다.": "⏰ A time condition waits until that time — max wait set to 0 (no limit).",
 "조건 분기": "🔀 Branch",
 "시간 조건은 지정한 시각이 되면 맞습니다 — 지정한 시각까지 대기한 뒤 다음 항목을 실행합니다.": "⏰ A time condition matches when the set time comes — it waits until then and moves on (leave it as is).",
 "지정한 시각에 자동으로 실행하려면 RUNNIVE를 켜고 간단 모드의 ▶ 실행(F9)을 미리 눌러 두어야 합니다 — 지정한 시각까지 대기한 뒤 실행합니다. 매일 하려면 실행 순서의 반복을 정지할 때까지로, PC를 켤 때 RUNNIVE도 켜지게 하려면 ⚙️ 설정의 🔁 로그인하면 RUNNIVE 켜기를 켜세요.": "<b>To do it by itself at that time</b>, RUNNIVE must be open then and you must have pressed <b>▶ Run</b> (F9) in simple mode beforehand — it waits until that time and then starts. To do it every day, set the run order's <b>Repeat</b> to <b>Until stopped</b>, and to have RUNNIVE start when the PC starts, turn on <b>🔁 Start RUNNIVE at sign-in</b> in ⚙️ Settings.",
 "지정한 시각에 자동으로 실행하려면 RUNNIVE를 켜고 간단 모드의 ▶ 실행(F9)을 미리 눌러 두어야 합니다 — 지정한 시각까지 대기한 뒤 실행합니다. 매일 하려면 실행 순서의 반복을 정지할 때까지로, PC를 켤 때 RUNNIVE도 켜지게 하려면 설정의 로그인하면 RUNNIVE 켜기를 켜세요.": "<b>To do it by itself at that time</b>, RUNNIVE must be open then and you must have pressed <b>▶ Run</b> (F9) in simple mode beforehand — it waits until that time and then starts. To do it every day, set the run order's <b>Repeat</b> to <b>Until stopped</b>, and to have RUNNIVE start when the PC starts, turn on <b>🔁 Start RUNNIVE at sign-in</b> in ⚙️ Settings.",
 "명령을 복사했습니다.": "📋 Copied the command.",
 "복사가 차단돼 있습니다 — 선택해 두었으니 Ctrl+C를 누르세요.": "📋 Copying is blocked — it's selected, so press Ctrl+C.",
 "신호 전송": "📨 Send signal",
 "좌클릭 추가": "👆 Add left click",
 "우클릭 추가": "👆 Add right click",
 "휠 클릭 추가": "🖱 Add middle click",
 "다중 클릭 추가": "👆 Add multi-click",
 "드래그 추가": "🖐 Add drag",
 "↕ 스크롤 추가": "↕️ Add scroll",
 "창 크기·위치 조절 (최소화·최대화·맨 앞으로·이동)": "🪟 Window size &amp; position (minimize, maximize, bring to front, move)",
 "대기 시간 설정 (마지막 줄 뒤 대기하는 시간 정하기)": "⏳ Wait N seconds (set the wait after the last line)",
 "프로그램 확인·종료 (실행 중인지·끝날 때까지 대기·강제 종료)": "⚙️ Check/quit program (is it running, wait until it ends, force quit)",
 "웹페이지 조작 (클릭·입력·읽기)": "🌐 Web page actions (click, type, read)",
 "앱 요소 조작 (종류·이름으로 버튼 누르기·값 입력)": "🧩 Press app element (press buttons or fill values by type and name)",
 "리허설 (실제로 클릭하지 않고 확인)": "🔍 Rehearsal (check without actually clicking)",
 "설정 열기": "⚙️ Open settings",
 "홈 탭": "🏠 Home tab",
 "사이클 탭": "🔁 Cycles tab",
 "조건 탭": "🎯 Conditions tab",
 "변수 (조건 관리)": "🔢 Variables (condition management)",
 "매크로 불러오기": "📂 Load macro",
 "현재 탭 전체 삭제": "🗑 Delete everything in the current tab",
 "고정됨 (F7로 해제)": "❄ Frozen (F7 to release)",
 "탐색 중지": "⏹ Stop inspecting",
 "대상 정보를 복사했습니다.": "📋 Copied the target info.",
 "창 닫기 액션을 수정했습니다.": "🪟 Updated the close window action.",
 "창 닫기 액션을 추가했습니다.": "🪟 Added a close window action.",
 "앱 요소 액션을 수정했습니다.": "🧩 Updated the app element action.",
 "앱 요소 액션을 추가했습니다.": "🧩 Added an app element action.",
 "붙여넣기 액션을 수정했습니다.": "📋 Updated the paste action.",
 "붙여넣기 액션을 추가했습니다.": "📋 Added a paste action.",
 "변수에 값 저장 액션을 수정했습니다.": "📥 Updated the store value action.",
 "오른쪽 브라우저에서 선택할 곳을 누르세요(취소: Esc)": "🎯 Click the spot to pick in the browser on the right (Esc to cancel)",
 "🔍 리허설에서는 ⚙️ 설정 → 실행에서 선택한 만큼 실제로 합니다 — 기본은 조회·이동만 실제로(클릭·입력은 누를 위치만 표시)입니다.": "🔍 In a rehearsal, it really does as much as you chose in <b>⚙️ Settings → Run</b> — by default <b>only lookups and navigation are real</b> (clicks and typing just mark the spot).",
 "리허설에서는 설정 → 실행에서 선택한 만큼 실제로 합니다 — 기본은 조회·이동만 실제로(클릭·입력은 누를 위치만 표시)입니다.": "🔍 In a rehearsal, it really does as much as you chose in <b>⚙️ Settings → Run</b> — by default <b>only lookups and navigation are real</b> (clicks and typing just mark the spot).",
 "🔍 리허설에서는 이 브라우저 대신 🌐 RUNNIVE 브라우저에서 실행합니다 — 기본은 조회·이동만 실제로(클릭·입력은 누를 위치만 표시)입니다. 로그인 상태나 열린 페이지는 실제 실행 때와 다를 수 있습니다. ⚙️ 설정 → 실행에서 끌 수 있습니다.": "🔍 In a rehearsal, it tries this in the <b>🌐 RUNNIVE browser</b> instead of this browser — by default <b>only lookups and navigation are real</b> (clicks and typing just mark the spot). Sign-in state and open pages may differ from a real run. You can turn this off in <b>⚙️ Settings → Run</b>.",
 "리허설에서는 이 브라우저 대신 RUNNIVE 브라우저에서 실행합니다 — 기본은 조회·이동만 실제로(클릭·입력은 누를 위치만 표시)입니다. 로그인 상태나 열린 페이지는 실제 실행 때와 다를 수 있습니다. 설정 → 실행에서 끌 수 있습니다.": "🔍 In a rehearsal, it tries this in the <b>🌐 RUNNIVE browser</b> instead of this browser — by default <b>only lookups and navigation are real</b> (clicks and typing just mark the spot). Sign-in state and open pages may differ from a real run. You can turn this off in <b>⚙️ Settings → Run</b>.",
 "🔍 리허설에서는 실행하지 않습니다. 브라우저는 글을 올리거나 결제를 누를 수도 있기 때문입니다.": "🔍 It <b>doesn't run in a rehearsal</b>, because the browser could post something or click pay.",
 "리허설에서는 실행하지 않습니다. 브라우저는 글을 올리거나 결제를 누를 수도 있기 때문입니다.": "🔍 It <b>doesn't run in a rehearsal</b>, because the browser could post something or click pay.",
 "명령을 복사했습니다. 명령 프롬프트에 붙여넣어 실행하세요.": "📋 Copied the command. Paste it into Command Prompt and run it.",
 "찾을 대상(버튼 이름·텍스트 등)을 입력해 주세요. 페이지에서 눌러 선택으로 채울 수도 있습니다.": "Enter the target to find (button name, text, etc.). You can also fill it by clicking on the page with 🎯.",
 "브라우저 액션을 수정했습니다.": "🌐 Updated the browser action.",
 "브라우저 액션을 추가했습니다.": "🌐 Added a browser action.",
 "프로그램 확인·종료 액션을 수정했습니다.": "⚙️ Updated the check/quit program action.",
 "프로그램 확인·종료 액션을 추가했습니다.": "⚙️ Added a check/quit program action.",
 "화면 저장 액션을 수정했습니다.": "📸 Updated the save screen action.",
 "화면 저장 액션을 추가했습니다.": "📸 Added a save screen action.",
 "저장했고, 재부팅돼도 로그인하면 1분 알린 뒤 이 예약을 자동으로 다시 켜 둡니다.": "🔁 Saved. Even after a restart, when you sign in it shows a notice for 1 minute, then turns this schedule back on by itself.",
 "알림 액션을 수정했습니다.": "🔔 Updated the alert action.",
 "알림 액션을 추가했습니다.": "🔔 Added an alert action.",
 "한 줄에 하나씩 저장됩니다 — 사이클 속성의 목록의 항목마다 반복에서 이 변수를 선택하면 항목마다 반복합니다.": "Stored one per line — choose this variable in 🔁 Repeat for each item in a list under cycle properties to repeat for each item.",
 "여러 줄이면 사이클 속성의 목록의 항목마다 반복에서 이 변수를 선택해 줄마다 반복할 수 있습니다(리허설에서도 실제로 읽어 몇 줄인지 표시합니다).": "If it has several lines, choose this variable in 🔁 Repeat for each item in a list under cycle properties to repeat for each line (a rehearsal also really reads it and shows how many lines).",
 "파일 작업 액션을 수정했습니다.": "📁 Updated the file task action.",
 "파일 작업 액션을 추가했습니다.": "📁 Added a file task action.",
 "▶ 프로그램 실행 액션을 수정했습니다.": "▶️ Updated the launch program action.",
 "▶ 프로그램 실행 액션을 추가했습니다.": "▶️ Added a launch program action.",
 "명령 실행 액션을 수정했습니다.": "🖥 Updated the run command action.",
 "명령 실행 액션을 추가했습니다.": "🖥 Added a run command action.",
 "텍스트 가공 액션을 수정했습니다.": "✂️ Updated the text tidy action.",
 "화면 인식 클릭 수정": "🔍 Edit find &amp; click",
 "같은 이름의 매크로가 이미 있습니다. 저장하면 덮어씁니다.": "⚠️ A macro with the same name already exists. Saving will overwrite it.",
 "저장 후 새로 만들기": "💾 Save and create new",
 "지금 것은 버전에 남고, PC마다 다른 값으로 표시한 변수는 이 PC의 값을 그대로 유지합니다.": "The current one stays in 🕘 Versions, and variables marked 📍 per-PC keep this PC's values.",
 "같은 작업의 이전 버전": "📦 An older edition of the same task",
 "이미 받은 버전": "📦 Edition already received",
 "같은 작업의 새 버전": "📦 A new edition of the same task",
 "되돌리기 어려운 동작(명령·파일 삭제·강제 종료)은 없습니다. 그래도 저장한 뒤 리허설부터 실행해 보세요.": "There are no hard-to-undo actions (commands, file deletion, force quit). Still, run 🔍 Rehearsal first after saving.",
 "실행하는 명령": "🖥 Commands it runs",
 "파일 삭제·이동·덮어쓰기": "📁 Deletes, moves or overwrites files",
 "웹 스크립트 실행": "🌐 Runs web scripts",
 "강제 종료하는 프로그램": "⛔ Programs it force-quits",
 "화면을 AI 회사로 전송하는 AI 판단": "🤖 AI decisions that send the screen to an AI company",
 "웹에서 하는 일": "🌐 What it does on the web",
 "▶ 실행하는 프로그램": "▶️ Programs it launches",
 "외부로 전송하는 알림": "🔔 Alerts it sends out",
 "등록이 필요한 보안 키(이 PC에 없음)": "🔐 Secrets needed (not on this PC)",
 "녹화 클릭 위치 이미지": "📷 Pictures of recorded click spots",
 "기타 AI 판단": "🤖 Other AI decisions",
 "고정한 답": "📌 Locked answers",
 "변경함": "📦 Switched",
 "가져오기 완료": "📥 Import done",
 "저장된 작업이 없습니다. 매크로를 저장하면 여기서 열고, 버전으로 복원하고, 단축키를 정할 수 있습니다.": "No saved tasks. Once you 💾 save a macro, you can open it here, go back with 🕘 Versions, and set a 🎹 shortcut.",
 "매크로 단축키": "🎹 Macro shortcut",
 "단축키 삭제": "🗑 Remove shortcut",
 "명령줄로 실행": "📋 Run from command line",
 "이 PC의 Windows 계정으로만 풀 수 있게 암호화해서 저장합니다. 파일을 복사해도 다른 계정에서는 읽을 수 없습니다.": "Stored <b>encrypted</b> for this Windows account on this PC only. Other accounts can't read the file even if copied.",
 "⚠ 이 환경에서는 암호화할 수 없어 그대로 저장됩니다. 중요한 값은 입력하지 마세요.": "⚠ Encryption isn't available in this environment, so values are <b>stored unencrypted.</b> Don't enter sensitive values.",
 "이 환경에서는 암호화할 수 없어 그대로 저장됩니다. 중요한 값은 입력하지 마세요.": "⚠ Encryption isn't available in this environment, so values are <b>stored unencrypted.</b> Don't enter sensitive values.",
 "이 수정안은 적용할 수 없습니다:": "⚠ This fix can't be applied:",
 "🔍 미리 확인한 결과 (실제로 마우스를 움직이지 않고 변경될 내용만 계산했습니다)": "<b>🔍 Preview result</b> (only the changes were calculated; the mouse didn't actually move)",
 "미리 확인한 결과 (실제로 마우스를 움직이지 않고 변경될 내용만 계산했습니다)": "<b>🔍 Preview result</b> (only the changes were calculated; the mouse didn't actually move)",
 "적용했습니다. 되돌리려면 저장 목록의 를 누르세요.": "Applied. To undo, click 🕘 in the saved list.",
 "다른 점": "🔍 Differences",
 "되돌렸습니다 — 파일에도 바로 저장됐습니다(따로 저장하지 않아도 됩니다). 마음이 바뀌면 에서 다시 돌아올 수 있습니다.": "Went back — it's saved to the file right away too (no need to save separately). If you change your mind, you can come back from 🕘.",
 "PC마다 다른 값(켜짐) - 패키지 새 버전으로 변경해도 이 PC의 값을 유지합니다. 눌러서 끄기": "📍 Per-PC value (on) — keeps this PC's value even when switching to a new package edition. Click to turn off",
 "분할된 녹화:": "🧩 Split recording:",
 "사이클 시작:": "🔄 Cycle start:",
 "사이클 설정 열기 (반복/간격)": "⚙️ Open cycle settings (repeat/interval)",
 "텍스트(OCR)": "📝 Text (OCR)",
 "변수 비교": "🔢 Compare variable",
 "조건이 감지되면": "🔔 When the condition is detected",
 "감시:": "👁️ Watch:",
 "좌표 수정 종료": "⏹️ Stop editing coordinates",
 "정지 가능": "⏹ Can stop",
 "대기": "⏸ Waits",
 "대기 트리거": "⏸ Wait trigger",
 "몇 번 반복할지 입력하고 묶기를 누르세요.": "Enter how many times to repeat and press <b>Group</b>.",
 "반복할 처음 줄과 끝 줄을 누르세요 — 사이의 줄은 함께 묶입니다. 한 사이클 안의 줄만 묶을 수 있습니다.": "Click the <b>first and last lines</b> to repeat — the lines in between are grouped too. Only lines within one cycle can be grouped.",
 "실행 지도에서 전체 보기": "🗺 See it all in the Run map",
 "실행하는 동안 백그라운드에서 감시": "👁 Watches in the background the whole run",
 "붙이기": "📌 Attach",
 "켜짐": "<span class=\"status-dot\"></span>On",
 "켜는 중": "<span class=\"status-dot\"></span>Starting",
 "실패": "<span class=\"status-dot\"></span>Failed",
 "RUNNIVE 브라우저를 꺼 두었습니다. 설정 → 실행 → RUNNIVE 브라우저에서 켤 수 있습니다.": "The RUNNIVE browser is turned off. You can turn it on in ⚙️ Settings → Run → RUNNIVE browser.",
 "이 PC에 다른 Windows 사용자가 로그인해 있습니다. 공용 PC라면 설정 → 실행에서 RUNNIVE 브라우저를 끄는 것이 안전합니다.": "Another Windows user is signed in on this PC. On a shared PC, it's safer to turn off the RUNNIVE browser in ⚙️ Settings → Run.",
 "AI 조작 중": "🤖 AI in control",
 "정지 (F10)": "⏹ Stop (F10)",
 "처음에는 연결된 AI에게 질문하고, 답할 AI가 없으면 사용자에게 질문합니다. 바로 앞에서 다룬 창만 스크린샷으로 전송합니다. 창 없이 질문하는 AI는 설정에서 먼저 켜 두세요.": "It first asks the connected AI, and if no AI can answer, asks a person. Only the window handled just before is sent as a picture. Turn on ask-without-a-window AI in ⚙️ Settings first.",
 "선택한 곳에 만듭니다. 현재 열린 매크로에 추가했다면 저장해야 파일에 반영됩니다.": "Creates it where you chose. If you added it to the currently open macro, 💾 save to keep it in the file.",
 "저장한 보안 키 사용": "🔐 Uses secrets",
 "녹화 중 입력한 텍스트는 AI가 볼 수 있습니다 - 비밀번호는 입력하지 마세요.": "⚠ The AI can see what you type during recording — don't type passwords.",
 "창을 앞으로 가져와 붙여넣고 Enter를 한 번 누릅니다. 화면이 잠겨 있으면 전송하지 못합니다.": "Brings the window to the front, pastes, and presses <b>Enter</b> once. <b>It can't send while the screen is locked.</b>",
 "화면이 잠겨 있어도 됩니다. 도구를 모두 끈 채 글만 전송합니다. ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜 두어야 합니다.": "Works even while the screen is locked. It sends only the text, with all tools turned off. It must be turned on in ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
 "화면이 잠겨 있어도 됩니다. 도구를 모두 끈 채 글만 전송합니다. 설정 → AI 연결 → 창 없이 질문에서 켜 두어야 합니다.": "Works even while the screen is locked. It sends only the text, with all tools turned off. It must be turned on in ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
 "화면이 잠겨 있어도 됩니다. 작업 폴더의 가장 최근 대화를 계속합니다. 아래를 켜지 않으면 아무것도 수정하지 못합니다(Claude Code 설정에서 미리 허용한 도구는 사용합니다). ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜 두어야 합니다.": "Works even while the screen is locked. It continues the most recent conversation in the working folder. Unless you turn on the option below, <b>it can't change anything</b> (it does use tools allowed in advance in Claude Code settings). It must be turned on in ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
 "화면이 잠겨 있어도 됩니다. 작업 폴더의 가장 최근 대화를 계속합니다. 아래를 켜지 않으면 아무것도 수정하지 못합니다(Claude Code 설정에서 미리 허용한 도구는 사용합니다). 설정 → AI 연결 → 창 없이 질문에서 켜 두어야 합니다.": "Works even while the screen is locked. It continues the most recent conversation in the working folder. Unless you turn on the option below, <b>it can't change anything</b> (it does use tools allowed in advance in Claude Code settings). It must be turned on in ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
 "화면이 잠겨 있어도 됩니다. 작업 폴더의 가장 최근 대화를 계속합니다. 아래를 켜지 않으면 아무것도 수정하지 못합니다. ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜 두어야 합니다.": "Works even while the screen is locked. It continues the most recent conversation in the working folder. Unless you turn on the option below, <b>it can't change anything</b>. It must be turned on in ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
 "화면이 잠겨 있어도 됩니다. 작업 폴더의 가장 최근 대화를 계속합니다. 아래를 켜지 않으면 아무것도 수정하지 못합니다. 설정 → AI 연결 → 창 없이 질문에서 켜 두어야 합니다.": "Works even while the screen is locked. It continues the most recent conversation in the working folder. Unless you turn on the option below, <b>it can't change anything</b>. It must be turned on in ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
 "5시간 한도는 처음 사용한 순간부터 세어집니다. 작업을 시작하기 몇 시간 전에 짧은 인사를 한 번 전송해 한도 시간을 미리 시작하면, 작업 중에 두 번째 5시간을 받게 됩니다.": "The 5-hour limit counts <b>from the moment you first use it</b>. If you send a short greeting a few hours before you start working to <b>get the clock running early</b>, you'll get a second 5 hours while you work.",
 "작업을 요청하지 않는 짧은 인사여야 합니다. 여기 입력한 글은 자동으로 전송되므로, 작업 지시를 입력하면 AI가 그 작업을 실행합니다.": "<b>It must be a short greeting that doesn't ask for any work.</b> What you write here goes out as is while nobody is watching, so if you write a task instruction, that task will run.",
 "한도가 풀리는 시각에 맞춰 미리 입력해 둔 작업 지시를 전송합니다. 자리를 비운 동안에도 작업이 진행됩니다.": "Sends <b>a task instruction written in advance</b> right when the limit resets. When you wake up, the work has moved forward.",
 "붙여넣은 뒤 Enter를 한 번 누릅니다. 여러 줄을 입력하면 프로그램에 따라 첫 줄에서 전송될 수 있으니, 지금 바로 전송으로 한 번 확인해 보세요.": "Pastes and presses <b>Enter</b> once. With several lines, some programs may send after the first line, so check once with <b>Send now</b>.",
 "아직 예약이 없습니다. ➕ 예약 추가로 만들어 보세요.": "No schedules yet. Create one with <b>➕ Add schedule</b>.",
 "아직 예약이 없습니다. 예약 추가로 만들어 보세요.": "No schedules yet. Create one with <b>➕ Add schedule</b>."
});
    en.blockPatterns = (en.blockPatterns || []).concat([
 [
  "^줄을 누르면 바로 수정하고, ↑↓로 순서를 변경합니다\\(붙여넣기·알림 등은 이 위치에서 편집 창이 열립니다\\)\\. 액션 하나만 반복하려면 액션 오른쪽의 🔁(.*?)\\.$",
  "Click a line to edit it, or use ↑↓ to reorder (paste, alerts, and similar actions open a dialog right here). To <b>repeat one line</b>, click its 🔁$1."
 ],
 [
  "^줄을 누르면 바로 수정하고, ↑↓로 순서를 변경합니다\\(붙여넣기·알림 등은 이 위치에서 편집 창이 열립니다\\)\\. 액션 하나만 반복하려면 액션 오른쪽의 (.*?)\\.$",
  "Click a line to edit it, or use ↑↓ to reorder (paste, alerts, and similar actions open a dialog right here). To <b>repeat one line</b>, click its 🔁$1."
 ],
 [
  "^📌 고정한 답: (.*?) — 실행할 때 AI·사용자에게 질문하지 않고 이 답으로 진행합니다\\.$",
  "<b>📌 Locked answer: $1</b> — when running, it goes ahead with this answer without asking AI or a person."
 ],
 [
  "^고정한 답: (.*?) — 실행할 때 AI·사용자에게 질문하지 않고 이 답으로 진행합니다\\.$",
  "<b>📌 Locked answer: $1</b> — when running, it goes ahead with this answer without asking AI or a person."
 ],
 [
  "^만들 때 (.*?) · AI가 직접 하면 1회 (.*?) · 매크로로 실행하면 1회 (.*?) → (.*?)$",
  "To build $1 · AI doing it: $2 per run · as a macro: $3 per run <span style=\"margin-left:6px;\">→ $4</span>"
 ],
 [
  "^([\\d.,]+)개 사이클에서 사용 중 — 여기서 수정하면 모두에 반영됩니다\\.$",
  "<b>Used in $1 cycles</b> — editing it here changes all of them."
 ],
 [
  "^실행 ([\\d.,]+)번 — 끝까지 (.*?)(.*?) · 실패 (.*?) · 직접 정지 (.*?)(.*?)(.*?)(.*?) · 약 ([\\d.,]+)분$",
  "<b>$1</b> runs — $2$3 finished · <span>$4 failed</span> · $5 stopped by you$6$7$8 · about $9 min"
 ],
 [
  "^마지막 실행이 이 사이클의 (.*?)(.*?)에서 실패했습니다\\.$",
  "The last run failed at <b>$1$2</b> in this cycle."
 ],
 [
  "^마지막 실행이 사이클 (.*?)의 (.*?)(.*?)에서 실패했습니다\\.$",
  "The last run failed at $2$3 in cycle <b>$1</b>."
 ],
 [
  "^(.*?) — 사이클 ([\\d.,]+)개 · 액션 ([\\d.,]+)개 · 조건 ([\\d.,]+)개(.*?)$",
  "<b>$1</b> — $2 cycles · $3 actions · $4 conditions$5"
 ],
 [
  "^‘(.*?)’ 조건을 삭제합니다\\.$",
  "Deletes the condition <b>‘$1’</b>."
 ],
 [
  "^(.*?)에서 사용하는 액션입니다\\.(.*?)$",
  "Used in <b>$1</b>.$2"
 ],
 [
  "^([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?)🔢 변수 조작$",
  "<span class=\"step-no\">$1</span>$2🔢 Variable edit"
 ],
 [
  "^(.*?)을 선택했습니다(.*?)\\.$",
  "Picked <b>$1</b>$2."
 ],
 [
  "^([^.?!\\n·]{0,40}?)([^.?!\\n·]{0,40}?) 변수 조작$",
  "<span class=\"step-no\">$1</span>$2🔢 Variable edit"
 ],
 [
  "^또는 ([^.?!\\n·]{0,40}?)$",
  "or <kbd>$1</kbd>"
 ]
]);
    // 🤖 AI에게 다시 시키기(ai_task, 2026-12-15)
    Object.assign(en.text, {
 "🤖 AI에게 작업 요청": "🤖 Give AI a task",
 "내용 없음": "No text",
 "AI에게 다시": "Re-ask AI",
 "다시 요청": "Re-ask…",
 "초안을 읽지 못했습니다": "Couldn't read the draft",
 "요청 내용과 작업 폴더를 입력해 주세요.": "Enter the task text and the work folder.",
 "AI에게 작업 요청": "Give AI a task",
 "🤖 AI에게 작업 요청 액션을 수정했습니다.": "🤖 Updated the Give AI a task action.",
 "입력해 둔 글을 AI에게 전송해 같은 일을 다시 요청합니다. 전송하기 전에 매번 확인합니다.": "Sends the saved text to an AI to do the same job again. Asks you every time before sending.",
 "AI에게 다시 요청": "Re-ask AI",
 "AI에게 요청 내용의 초안을 엽니다. 수정해서 사용하면 이 단계가 AI에게 작업을 요청하는 단계가 됩니다.": "Opens a draft of the text for the AI. Edit and use it, and this step becomes one that hands the job to an AI."
    });
    en.parts = (en.parts || []).concat([
 ["· 답→\"(.*?)\"", "· answer→\"$1\""]
    ]);
    en.patterns = (en.patterns || []).concat([
 ["^(\\d+)번 입력 앞에서 녹화를 분리합니다\\. 지금까지 수정한 내용을 먼저 저장합니다\\.$", "Splits the recording in two before input $1. Your changes so far are saved first."],
 ["^AI에게 다시 “(.*?)”$", "Re-ask AI “$!1”"]
    ]);
})();
(function () {
    // 녹화 편집기의 '지운 자리'(2026-12-15).
    const en = window.ORNEL_I18N.en;
    Object.assign(en.text, {
 "분리한 뒤 두 녹화 사이에 추가할 것(이미지·텍스트 대기, AI 판단)을 선택합니다.": "After splitting, you pick what goes between the two recordings (wait for an image or text, or an AI decision).",
 "두 녹화 사이에 무엇을 추가할까요? 선택하면 분리한 위치에 추가하는 창이 열립니다.": "What should go between the two recordings? Pick one and a window opens to put it there.",
 "이미지·텍스트 대기": "Wait for image or text",
 "나중에 추가하려면 홈 목록의 ⏳ 조건 대기 추가에서 추가할 위치를 두 녹화 사이로 선택하세요.": "To add it later, use ⏳ Add a wait in the home list and pick the spot between the two recordings.",
 "삭제한 동작을 보완하려면 돌아가서 제외한 줄을 다시 추가하고 저장한 뒤, 녹화 편집기에서 삭제하세요. 편집기는 삭제한 위치에 이벤트를 추가하거나 녹화를 분리해 사이에 대기·AI 판단을 추가할 수 있습니다.": "To fill a spot, go back, include the row again and save, then delete it in the recording editor. The editor lets you add an event there, or split the recording and put a wait or an AI decision in between.",
 "목록의 ⚠ 줄에서 대신할 이벤트를 추가하거나, 녹화를 분리해 사이에 대기·AI 판단을 추가할 수 있습니다. 문제없는 위치라면 그대로 저장하세요.": "In the ⚠ row of the list, add an event to replace it, or split the recording and put a wait or an AI decision in between. If the spot is fine, save anyway.",
 "제외한 위치 확인": "Check removed spots",
 "삭제한 위치 확인": "Check removed spots",
 "그대로 저장": "Save anyway",
 "돌아가기": "Go back",
 "이벤트 추가": "Add event",
 "괜찮음": "It's fine",
 "녹화 분리": "Split recording",
 "저장하고 분리": "Save and split",
 "녹화 분리 실패": "Couldn't split the recording",
 "녹화를 분리하지 못했습니다.": "Couldn't split the recording.",
 "⚠ 삭제한 위치": "⚠ Removed here",
 "삭제한 위치": "Removed here",
 "녹화 맨 앞 위치라 분리할 필요가 없습니다. 실행 순서에서 이 녹화 앞에 액션을 추가하세요": "This spot is at the very start, so there's nothing to split. Put an action before this recording in the run order",
 "뒤 동작이 어긋날 수 있음": "later steps may miss",
 "이 위치에 클릭을 하나 추가합니다. 추가한 뒤 오른쪽에서 종류와 위치를 수정하세요": "Adds a click here. Then change its type and position on the right",
 "녹화를 이 위치에서 앞뒤로 분리합니다. 두 녹화 사이에 대기·AI 판단 같은 액션을 추가할 수 있습니다": "Splits the recording in two here, so you can put an action such as a wait or an AI decision between them",
 "이 녹화가 실행 순서에 한 번만 있을 때 분리할 수 있습니다": "You can split it only when this recording is in the run order once",
 "이 위치는 괜찮다고 보고 경고를 삭제합니다": "Treats this spot as fine and clears the warning",
 "녹화 때 삭제한 동작이 화면을 변경했다면, 재생할 때 뒤 동작이 잘못된 위치를 누를 수 있습니다. 대신할 이벤트를 추가하거나, 녹화를 분리해 사이에 대기·AI 판단을 추가하세요.": "If the removed input changed the screen while recording, later steps may click the wrong place on playback. Add an event to replace it, or split the recording and put a wait or an AI decision in between.",
    });
    en.patterns = (en.patterns || []).concat([
 ["^제외한 클릭·키 뒤에도 녹화가 이어지는 위치가 ([\\d.,]+)곳 있습니다\\. 제외한 동작이 화면을 변경하는 동작이면, 재생할 때 다음 동작이 잘못된 위치를 클릭할 수 있습니다\\.$", "The recording goes on after a left-out click or key in $1 spot(s). If the left-out input changed the screen, later steps may click the wrong place on playback."],
 ["^삭제한 위치가 ([\\d.,]+)곳 남아 있습니다\\. 삭제한 클릭·키가 화면을 변경하는 동작이면, 재생할 때 다음 동작이 잘못된 위치를 클릭할 수 있습니다\\.$", "$1 removed spot(s) remain. If a removed click or key changed the screen, later steps may click the wrong place on playback."],
 ["^'(.*?)' 다음에 '(.*?)'가 오도록 분리했습니다\\.$", "Split it so '$!1' is followed by '$!2'."],
 ["^클릭 ([\\d.,]+)개$", "$1 click(s)"],
 ["^키 입력 ([\\d.,]+)개$", "$1 key press(es)"],
 ["^스크롤 ([\\d.,]+)개$", "$1 scroll(s)"],
 ["^드래그 ([\\d.,]+)개$", "$1 drag(s)"]
    ]);
    // 🤖 매크로로 만들기 화면을 새로 쓴 글(2026-12-27). 이 화면의 문장을 다른 규칙이 먼저 잡지 않게 앞에 둔다.
    Object.assign(en.text, {
 "매크로로 만들기": "Make a macro",
 "이 매크로 열기": "Open this macro",
 "홈에서 보기": "Show on Home",
 "매크로로 만들 것을 선택하세요. ‘요청’은 사용자가 AI에게 보낸 메시지 하나이고, ‘작업’은 AI가 요청을 받아 실행한 내용입니다.": "Choose what to turn into a macro. Each thing you asked the AI is one ‘request’, and what it did for that is split into ‘tasks’.",
 "다른 기록(다른 날·다른 대화)에서도 AI에게 비슷한 작업을 요청했습니다. 매크로로 만들면 다음부터 AI 없이 할 수 있습니다": "You asked the AI for something similar in other records (another day or chat). Make it a macro and you can do it without AI next time",
 "화면 조작 없음": "No screen actions",
 "위 작업과 병합": "Merge with task above",
 "변환됨": "Converted",
 "변환 불가": "Can't convert",
 "AI가 실행한 명령입니다. 어떤 명령인지 본 뒤에 추가할 수 있습니다.": "The AI ran a command here. Read the command first, then you can include it.",
 "AI가 PowerShell 7이나 bash로 실행한 명령입니다. RUNNIVE는 Windows PowerShell 5.1과 CMD 명령만 실행할 수 있어서 이 단계는 매크로에 추가할 수 없습니다.": "The AI ran this command in PowerShell 7 or bash. RUNNIVE can only run Windows PowerShell 5.1 and CMD commands, so this step can't go into the macro.",
 "AI가 화면이 아니라 자기 도구로 한 일입니다. RUNNIVE에는 같은 일을 하는 액션이 없습니다.": "The AI did this with its own tool, not on the screen. RUNNIVE has no action that does the same.",
 "AI가 프로그램을 켠 단계인데, 그 프로그램 파일이 어디 있는지 기록에 없습니다.": "The AI opened a program here, but the record doesn't say where the program file is.",
 "AI가 웹 페이지를 연 단계인데, 웹 주소가 기록에 없습니다.": "The AI opened a web page here, but the record doesn't have the web address.",
 "AI가 어디를 눌렀는지 기록에 남아 있지 않아서 클릭을 만들 수 없습니다.": "The record doesn't say where the AI clicked, so a click can't be made.",
 "AI가 누른 버튼이나 입력란의 이름이 기록에 없어서 다시 찾을 수 없습니다.": "The record doesn't have the name of the button or box the AI clicked, so it can't be found again.",
 "AI가 누른 위치가 현재 화면의 어디인지 계산할 정보가 기록에 없어서 클릭을 만들 수 없습니다.": "The record doesn't have enough information to work out where the AI's click is on this screen, so a click can't be made.",
 "프로그램 위에 따로 표시된 창(예: ‘다른 이름으로 저장’) 안을 누른 단계입니다. [누를 창 제목 입력]을 누르고 대상 창의 제목을 입력하세요.": "The AI clicked inside a separate window over the program (e.g. ‘Save as’). Click [Enter window title] and enter that window's title.",
 "프로그램 위에 따로 표시된 창 안을 누른 단계입니다. 프로그램 창을 열어 둔 채, 단계 목록 맨 아래의 [변환하지 않은 동작과 상세 설정]을 누르고 [창에 다시 맞추기]를 누르세요.": "The AI clicked inside a separate window over the program. Keep the program window open, click [Not included & more settings] at the bottom of the step list, then click [Match to window again].",
 "RUNNIVE의 클릭 액션으로 할 수 없는 클릭입니다. 세 번 이상 연속 클릭, Ctrl이나 Shift를 누른 클릭, 웹페이지 안의 더블클릭이 해당합니다.": "RUNNIVE's click action can't do this kind of click, such as more than three clicks in a row, clicking while holding Ctrl or Shift, or double-clicking inside a web page.",
 "RUNNIVE의 키 액션으로 할 수 없는 키 입력입니다. 키를 길게 누르기, Win 키와 함께 누르기, 몇 번 눌렀는지 기록에 없는 키가 그렇습니다.": "RUNNIVE's key action can't do this key input, such as holding a key down, keys with Win, or keys with no record of how many times they were pressed.",
 "AI가 사용한 이 동작과 같은 액션이 RUNNIVE에 없습니다.": "RUNNIVE has no action that matches what the AI did here.",
 "클릭할 위치를 아직 실제 창 크기에 맞추지 않았습니다. 그대로 사용하면 조금 옆을 누를 수 있습니다.": "The click position hasn't been matched to the real window size yet. Used as is, it may click slightly off.",
 "기록할 때와 똑같은 화면 위치를 누릅니다. 창이 다른 곳에 있으면 잘못된 위치를 누릅니다.": "Clicks the exact screen position from the record. If the window is somewhere else, it clicks the wrong spot.",
 "반복할 때마다 AI가 다른 텍스트를 입력한 단계입니다. 매크로가 텍스트를 어떻게 입력할지 선택하세요.": "The AI typed different text each time it repeated this step. Choose how the macro should fill in the text.",
 "AI가 바로 앞 화면에서 읽은 텍스트를 입력한 단계로 보입니다. 매크로가 텍스트를 어떻게 입력할지 선택하세요.": "It looks like the AI typed text it read on the previous screen. Choose how the macro should fill in the text.",
 "로그인처럼 사용자가 직접 한 일이 있었던 위치로 보입니다. 사용자가 한 일은 기록에 없습니다.": "It looks like a person did something here, such as signing in. What a person did isn't in the record.",
 "이 단계에서 사용할 웹 페이지의 주소가 기록에 없습니다. 매크로가 어느 페이지에서 시작할지 정하세요.": "The record doesn't have the address of the web page for this step. Decide which page the macro starts on.",
 "이 단계 제외": "Remove this step",
 "프로그램 위치 입력": "Enter program location",
 "웹 주소 입력": "Enter web address",
 "실행할 때마다 입력받기": "Ask on every run",
 "기록한 텍스트 그대로 입력": "Type the recorded text",
 "앞 페이지에서 이어서 하기": "Continue on the previous page",
 "명령 보고 추가": "Read and include command",
 "항상 똑같이 하기": "Always do the same",
 "AI에게 질문한 뒤 실행": "Ask AI first",
 "사용자에게 질문한 뒤 실행": "Ask me first",
 "여기서 정지하고 사용자에게 확인": "Stop here and ask me",
 "누를 창 제목 입력": "Enter window title",
 "파일이 생겼는지 확인하기": "Check that a file appears",
 "매크로로 저장": "Save as macro",
 "이 작업은 매크로로 만들 수 없습니다": "This task can't be made into a macro",
 "아래 단계가 모두 RUNNIVE가 다시 할 수 없는 동작입니다. [← 작업 목록]에서 다른 작업을 선택하세요.": "None of the steps below can be repeated by RUNNIVE. Click [← Task list] and choose another task.",
 "작업 목록으로": "Back to task list",
 "이 작업에 사용한": "recorded app's",
 "창에 맞추기": "Match to window",
 "아직 저장할 수 없습니다": "Can't save yet",
 "단계를 모두 제외해서 매크로에 추가할 것이 없습니다. 필요한 단계에서 [다시 추가]를 누르세요.": "You removed every step, so there's nothing to put in the macro. Click [Put back] on the steps you need.",
 "프로그램 위치 입력함": "Program location entered",
 "웹 주소를 입력함": "Web address entered",
 "명령을 추가함": "Command included",
 "이 단계 뒤에 아래 텍스트가 표시될 때까지 대기하게 할 수 있습니다. 선택하지 않아도 됩니다.": "After this step, the macro can wait until the text below appears. This is optional.",
 "선택 항목 삭제": "Clear choices",
 "이 단계의 선택을 모두 해제하고 처음 상태로 복원합니다.": "Clears everything you chose for this step and returns it to how it started.",
 "선택 필요": "Needs a choice",
 "다시 추가": "Put back",
 "다른 단계에 이미 포함되어 있습니다.": "Already part of another step.",
 "변환하지 않은 단계": "Not included",
 "창 제목 수정": "Edit window title",
 "매크로가 찾을 창": "Window the macro looks for",
 "매크로는 저장된 창 제목으로 창을 찾습니다. 제목에 문서 이름이 포함되어 있으면 [창 제목 수정]에서 그 부분을 삭제하세요.": "The macro finds the window by its saved title. If the title contains a document name, click [Edit window title] and delete that part.",
 "창에 다시 맞추기": "Match to window again",
 "답의 종류": "Answer type",
 "여러 개 중 하나 선택": "Pick one of several",
 "답을 저장할 변수 이름": "Variable name for the answer",
 "선택할 수 있는 답": "Possible answers",
 "질문 추가": "Add question",
 "사용자에게 할 질문": "Question for me",
 "AI에게 질문 내용": "Question for AI",
 "질문 대상": "Who to ask",
 "매크로에 저장하는 텍스트": "Text saved in the macro",
 "AI가 입력한 텍스트": "Text the AI typed",
 "[실행할 때마다 입력받기]로 두면 매크로를 시작할 때 텍스트 입력란이 표시됩니다. 입력란의 이름은 여기서 변경합니다.": "With [Ask on every run], a box for the text appears when the macro starts. Change the box's name here.",
 "저장할 곳": "Where to save",
 "새 매크로 파일로 저장": "Save as a new macro file",
 "같은 이름의 매크로가 이미 있습니다. 이름을 변경하세요.": "A macro with this name already exists. Change the name.",
 "지금 편집 중인 매크로에 추가": "Add to the macro you're editing",
 "‘앞 페이지에서 이어서 하기’를 선택한 단계가 있어서 열린 매크로에만 추가할 수 있습니다.": "A step uses ‘Continue on the previous page’, so it can only be added to the open macro.",
 "액션 목록에만 추가": "Add to the action list only",
 "추가 방법": "How to add",
 "새 사이클로 추가": "Add as a new cycle",
 "직접 할 작업을 완료했나요?": "Did you finish your part?",
 "프로그램 파일 위치": "Program file location",
 "여기에 입력한 프로그램을 켜는 단계가 됩니다. 예: C:\\Windows\\notepad.exe": "This step will open the program you enter here. Example: C:\\Windows\\notepad.exe",
 "이 단계를 하기 전에 RUNNIVE 브라우저가 이 주소를 엽니다.": "RUNNIVE's browser opens this address before this step.",
 "창 제목": "Window title",
 "생겨야 하는 파일의 위치": "Location of the file that should appear",
 "매크로가 이 제목의 창을 찾아 창 안을 클릭합니다.": "The macro finds the window with this title and clicks inside it.",
 "이 단계 뒤 5초 안에 이 파일이 생기지 않으면 매크로가 정지합니다.": "If this file doesn't appear within 5 seconds after this step, the macro stops.",
 "이 명령 추가": "Include this command",
 "되돌릴 것이 없습니다.": "Nothing to undo.",
 "다시 실행할 것이 없습니다.": "Nothing to redo.",
 "조건·변수": "Conditions & variables",
 "↩ 마지막 선택을 취소했습니다.": "↩ Undid your last choice.",
 "↪ 되돌린 것을 다시 했습니다.": "↪ Redid it.",
 "사용자가 선택해야 하는 단계입니다. 아래 버튼 가운데 하나를 누르세요.": "You need to choose for this step. Click one of the buttons below.",
 "기록대로 매크로에 들어가는 단계입니다.": "This step goes into the macro as recorded.",
 "클릭 위치가 빗나갈 수 있는 단계입니다. 아래의 [그대로 사용]이나 [이 단계 제외]를 누르세요.": "This step's click may miss. Click [Use as is] or [Remove this step] below.",
 "RUNNIVE가 다시 할 수 없는 단계입니다. 필요 없으면 아래의 [이 단계 제외]를 누르세요.": "RUNNIVE can't repeat this step. If you don't need it, click [Remove this step] below.",
 "매크로에 추가하지 않는 단계입니다. 추가하려면 이 줄의 [다시 추가]를 누르세요.": "This step isn't in the macro. To include it, click [Put back] on this row.",
 "전송이나 삭제처럼 실행한 뒤 되돌리기 어려운 동작일 수 있습니다. 리허설에서는 실제로 실행하지 않습니다.": "This may be hard to undo once done, like sending or deleting. Rehearsal doesn't really do it.",
 "기록할 때와 같은 화면 위치를 누릅니다. 창을 이동하면 잘못된 위치를 누릅니다.": "Clicks the same screen position as in the record. If the window moves, it clicks the wrong spot.",
 "화면을 스크롤합니다.": "Scrolls the screen.",
 "마우스가 있는 위치에서 화면을 스크롤합니다.": "Scrolls where the mouse is.",
 "마우스를 누른 채 드래그해 이동합니다.": "Holds the mouse button and drags.",
 "Windows PowerShell이나 CMD 명령을 실행합니다.": "Runs a Windows PowerShell or CMD command.",
 "프로그램 창 안의 버튼이나 입력란을 이름으로 찾아서 누릅니다. 창을 이동해도 찾습니다.": "Finds the button or box in the program window by name and clicks it, even if the window moved.",
 "프로그램 창 안의 입력란을 이름으로 찾아서 텍스트를 입력합니다.": "Finds the text box in the program window by name and fills in the text.",
 "매크로가 정지하고 사용자에게 확인을 받습니다.": "The macro stops and asks you to confirm.",
 "이 단계를 기록대로 매크로에 추가합니다.": "Puts this step in the macro as recorded.",
 "매크로가 이 단계를 실행하지 않고 다음 단계를 실행합니다.": "The macro skips this step and goes on to the next one.",
 "이 단계를 하기 전에 AI에게 질문하고, 답에 따라 진행합니다. 실행할 때마다 AI에게 요청합니다.": "Asks AI a question before this step and continues based on the answer. Uses AI on every run.",
 "이 단계를 하기 전에 매크로가 정지하고 화면에 질문을 표시합니다.": "The macro stops before this step and shows a question on screen.",
 "확인하지 않고 기록대로 합니다.": "Does it as recorded without asking.",
 "매크로가 여기서 정지하고 화면에 질문을 표시합니다. 직접 할 작업을 완료한 뒤 질문에 답하면 계속 실행합니다.": "The macro stops here and shows a question. Do your part, answer, and it continues.",
 "실행할 프로그램 파일의 위치를 입력합니다. 매크로가 입력한 프로그램을 실행합니다.": "Enter where the program file is. The macro opens that program.",
 "매크로가 먼저 열 웹 페이지의 주소를 입력합니다.": "Enter the address of the web page the macro should open first.",
 "주소를 새로 열지 않고, 앞 단계에서 연 웹 페이지에서 합니다. 열려 있는 매크로에 추가할 때만 사용할 수 있습니다.": "Uses the web page opened by the previous step instead of a new address. Only works when adding to the open macro.",
 "매크로를 시작할 때마다 텍스트를 직접 입력합니다.": "You enter the text each time the macro starts.",
 "AI가 입력한 텍스트를 매크로에 저장하고 항상 같은 텍스트를 입력합니다.": "Saves the text the AI typed in the macro and always types that.",
 "AI가 실행한 명령을 읽어 보고 매크로에 추가할지 정합니다.": "Read the command the AI ran and decide whether to include it.",
 "프로그램 위에 따로 표시된 창 안을 누른 단계입니다. 창의 제목을 입력하면 지정한 창 안의 같은 위치를 누릅니다.": "The AI clicked inside a separate window that opened over the program. Enter that window's title to click the same spot in it.",
 "이 단계 뒤에 생겨야 하는 파일의 위치를 입력합니다. 5초 안에 생기지 않으면 매크로가 정지합니다.": "Enter where a file should appear after this step. If it doesn't appear within 5 seconds, the macro stops.",
 "매크로가 이 단계 앞에서 AI에게 전송하는 질문입니다.": "The question the macro sends to AI before this step.",
 "예/아니오는 ‘아니오’면 매크로가 정지합니다. 나머지 둘은 답을 변수에 저장합니다.": "With Yes/No, the macro stops on ‘No’. The other two save the answer in a variable.",
 "선택하지 않으면 RUNNIVE에 연결된 AI에게 질문하고, 연결된 AI가 없으면 사용자에게 질문합니다. 바로 앞 단계에서 사용한 창만 스크린샷으로 전송합니다.": "If you don't choose, it asks the AI connected to RUNNIVE, or you if none is connected. Only a picture of the window used in the previous step is sent.",
 "매크로가 이 단계 앞에서 정지하고 화면에 표시하는 질문입니다.": "The question shown on screen when the macro stops before this step.",
 "답을 저장할 변수의 이름입니다. 이 값은 웹 페이지에서 누를 대상이나 입력할 텍스트에 사용합니다.": "The name of the variable that holds the answer. It's used for what to click or type on a web page.",
 "비밀번호처럼 보이는 텍스트라서 매크로에 저장하지 않고 실행할 때마다 입력받습니다.": "This looks like a password, so it isn't saved in the macro and is asked on every run.",
 "[실행할 때마다 입력받기]는 매크로를 시작할 때 텍스트를 입력하고, [기록한 텍스트 그대로 입력]은 AI가 입력한 텍스트를 매크로에 저장합니다.": "[Ask on every run] lets you enter the text when the macro starts. [Type the recorded text] saves the AI's text in the macro.",
 "마우스와 키보드를 움직이지 않고 단계의 순서만 확인합니다. 전송·삭제도 실제로 실행하지 않습니다.": "Runs through the steps in order without moving the mouse or keyboard. Sending and deleting aren't really done.",
 "정할 단계:": "Steps to decide:"
});
    en.patterns = [
 [
  "^✓ 새 매크로를 저장했습니다: (.*?)$",
  "✓ Saved a new macro: $1"
 ],
 [
  "^✓ 현재 열린 매크로에 추가했습니다: (.*?)\\. 왼쪽 메뉴의 \\[매크로 저장\\]을 눌러야 파일에 저장됩니다\\.$",
  "✓ Added to the open macro: $1. Click [Save macro] in the left menu to save it to the file."
 ],
 [
  "^요청 ([\\d.,]+) 전체를 매크로로 만들기$",
  "Make a macro from all of request $1"
 ],
 [
  "^AI가 웹 페이지 안에서 코드로 한 일 ([\\d.,]+)개는 변환하지 못했습니다\\. 매크로가 중간에 정지하면 그 일을 먼저 직접 하고 실행하세요\\.$",
  "$1 thing(s) the AI did with code inside a web page couldn't be converted. If the macro stops partway, do them yourself first, then run it."
 ],
 [
  "^저장하려면 단계 ([\\d.,]+)개를 더 정해야 합니다$",
  "Decide $1 more step(s) to save"
 ],
 [
  "^정할 단계: (.*?)$",
  "Steps to decide: $1"
 ],
 [
  "^위치 ([\\d.,]+)개 모두 그대로 사용$",
  "Use all $1 positions as is"
 ],
 [
  "^(.*?) 창을 화면에 열어 둔 채 \\[창에 맞추기\\]를 누르세요\\. 클릭 ([\\d.,]+)개의 위치가 한 번에 맞춰집니다\\. 창을 열 수 없으면 각 단계에서 \\[그대로 사용\\]을 누르세요\\.(.*?)$",
  "Keep the $1 window open on screen and click [Match to window]. It fixes the position of $2 click(s) at once. If you can't open the window, click [Use as is] on each step.$3"
 ],
 [
  "^변환 불가 단계입니다\\. 제외하면 매크로가 해당 단계를 건너뛰고 다음 단계를 실행합니다\\. 반드시 필요한 단계인지 먼저 확인하세요\\.(.*?)$",
  "These steps can't be converted. If you remove them, the macro skips them and goes on. First check whether you really need them.$1"
 ],
 [
  "^변환 불가 단계 ([\\d.,]+)개 제외$",
  "Remove $1 step(s) that can't be converted"
 ],
 [
  "^단계마다 표시된 버튼 가운데 하나를 누르세요\\. 모두 정하면 \\[매크로로 저장\\]을 누를 수 있습니다\\.(.*?)$",
  "Click one of the buttons shown on each step. When all are decided, you can click [Save as macro].$1"
 ],
 [
  "^([\\d.,]+)번 단계 정하기$",
  "Decide step $1"
 ],
 [
  "^단계 ([\\d.,]+)개를 매크로로 저장할 수 있습니다$",
  "$1 step(s) ready to save as a macro"
 ],
 [
  "^(.*?)\\[리허설\\]을 누르면 마우스와 키보드를 움직이지 않고 실행 순서를 미리 확인합니다\\. 건너뛰어도 됩니다\\.$",
  "$1Click [Rehearsal] to run through the order without moving the mouse or keyboard. You can skip it."
 ],
 [
  "^열려 있는 창에 맞춰 클릭 위치를 정했습니다\\.(.*?)$",
  "Click positions were matched to the open window. $1"
 ],
 [
  "^AI에게 질문 “(.*?)”$",
  "Ask AI “$1”"
 ],
 [
  "^사용자에게 질문 “(.*?)”$",
  "Ask me “$1”"
 ],
 [
  "^‘(.*?)’ 텍스트가 표시될 때까지 대기$",
  "Wait until ‘$1’ appears"
 ],
 [
  "^창 제목 “(.*?)”$",
  "Window title “$1”"
 ],
 [
  "^파일 확인 “(.*?)”$",
  "Check file “$1”"
 ],
 [
  "^선택한 것: (.*?)$",
  "Your choice: $1"
 ],
 [
  "^AI가 하다가 실패한 동작 ([\\d.,]+)개$",
  "$1 action(s) the AI tried and failed"
 ],
 [
  "^AI가 화면을 보거나 다시 해 본 단계 ([\\d.,]+)개$",
  "$1 step(s) where the AI looked at the screen or retried"
 ],
 [
  "^기록을 읽는 방법이 변경돼, 이전에 선택한 내용 ([\\d.,]+)개를 적용하지 않았습니다\\. 단계를 다시 확인하세요\\.$",
  "The way records are read has changed, so $1 earlier choice(s) weren't applied. Check the steps again."
 ],
 [
  "^AI가 다시 하거나 실행 취소한 동작 ([\\d.,]+)개는 매크로에 추가하지 않습니다\\. 확인하려면 \\[← 작업 목록\\]을 누르고 작업을 펼친 뒤 탐색·재시도 버튼을 누르세요\\.$",
  "$1 action(s) the AI redid or undid aren't added to the macro. To check them, click [← Tasks], expand the task, then click the button that shows exploration and retries."
 ],
 [
  "^(.*?) 변환하지 않은 동작과 상세 설정(.*?)$",
  "$1 Not included & more settings$2"
 ],
 [
  "^열려 있는 ‘(.*?)’ 창의 크기를 측정해 클릭 위치를 맞춥니다\\. 창을 움직이거나 누르지 않습니다\\.$",
  "Measures the open ‘$1’ window to fix click positions. It doesn't move or click the window."
 ],
 [
  "^생성되는 항목: (.*?)$",
  "Will be created: $1"
 ],
 [
  "^현재 열린 매크로 ‘(.*?)’에 추가$",
  "Add to the open macro ‘$1’"
 ],
 [
  "^전체 실행 순서의 맨 끝에도 추가(.*?)$",
  "Also add to the end of the full run order$1"
 ],
 [
  "^매크로를 시작할 때 입력받는 값: (.*?)$",
  "Asked when the macro starts: $1"
 ],
 [
  "^실행하기 전에 열어 둘 창: ‘(.*?)’$",
  "Window to open before running: ‘$1’"
 ],
 [
  "^단계 ([\\d.,]+)개를 제외했습니다\\. 복원하려면 그 단계의 \\[다시 추가\\]나 화면 맨 위의 \\[↩ 실행 취소\\]를 누르세요\\.$",
  "Removed $1 step(s). To bring them back, click [Put back] on the step or [↩ Undo] at the top of the screen."
 ],
 [
  "^AI가 실행한 (.*?) 명령입니다\\. \\[이 명령 추가\\]를 누르면 매크로에 그대로 저장됩니다\\.$",
  "This is a $1 command the AI ran. Click [Include this command] to save it in the macro exactly as is."
 ],
 [
  "^↩ (.*?)에서 마지막으로 변경한 것을 되돌렸습니다\\.$",
  "↩ Undid the last change in $1."
 ],
 [
  "^↪ (.*?)에서 되돌린 것을 다시 했습니다\\.$",
  "↪ Redid the change in $1."
 ],
 [
  "^정하지 않은 단계가 ([\\d.,]+)개 있습니다\\.$",
  "$1 step(s) still need a choice."
 ],
 [
  "^단계 ([\\d.,]+)개$",
  "$1 step(s)"
 ]
].concat(en.patterns);
    en.parts = [
 [
  "\\(이 작업은 반드시 추가해야 합니다\\)",
  "(required for this task)"
 ],
 [
  "· 조건 ([\\d.,]+)개",
  "· $1 condition(s)"
 ],
 [
  "열려 있는 창에 맞춰 클릭 위치를 정했습니다\\. ",
  "Click positions were matched to the open window. "
 ]
].concat(en.parts);
    // 2026-12-27 용어 통일과 함께 넣은 글
    en.text = Object.assign(en.text || {}, {
        "드래그해서 순서 변경": "Drag to reorder",
        "곧 기록 검색을 시작합니다": "Searching for records starts soon",
        "AI가 실행한 명령이나 수정한 파일입니다. [내용 보고 추가]를 눌러 내용을 확인한 뒤 추가할 수 있습니다.": "This is a command the AI ran or a file it edited. Click [Review and add] to check the content, then add it.",
        "RUNNIVE의 스크롤 액션으로 할 수 없는 스크롤입니다. 옆으로 스크롤하기, Ctrl이나 Shift를 누른 채 스크롤하기, 양이 기록에 없는 스크롤이 그렇습니다.": "RUNNIVE's scroll action can't do this scroll. That covers sideways scrolling, scrolling while holding Ctrl or Shift, and scrolls whose amount isn't in the record.",
        "RUNNIVE의 드래그 액션으로 할 수 없는 드래그입니다. 여러 곳을 거쳐 가는 드래그, Ctrl이나 Shift를 누른 채 하는 드래그, 시작·끝 위치가 기록에 없는 드래그가 그렇습니다.": "RUNNIVE's drag action can't do this drag. That covers drags through several points, drags while holding Ctrl or Shift, and drags whose start or end isn't in the record.",
        "내용 보고 추가": "Review and add",
        "명령·파일 내용을 추가함": "Command or file content added",
        "AI가 실행한 명령이나 수정한 파일입니다. [이 내용 추가]를 누르면 아래 내용이 매크로에 그대로 저장됩니다.": "This is a command the AI ran or a file it edited. Click [Add this content] to save the content below in the macro as is.",
        "파일을 삭제하거나 외부로 전송하는 내용이 있는지 반드시 확인하세요. 리허설에서는 실행되지 않습니다.": "Make sure nothing here deletes files or sends data outside. It doesn't run in a rehearsal.",
        "이 내용 추가": "Add this content",
        "허용 취소": "Revoke",
        "예약 시각을 확인하는 중입니다. RUNNIVE를 켜 두세요.": "Watching for scheduled times. Keep RUNNIVE running.",
        "예약 시각을 확인하지 못하고 있습니다. RUNNIVE를 다시 시작하세요.": "Scheduled times aren't being checked. Restart RUNNIVE.",
        "이 예약의 내용을 지금 바로 전송합니다": "Sends this schedule's text right now",
        "이 예약의 시각·대상·내용을 수정합니다": "Edit this schedule's time, target and text",
        "파일 폴더 복사 이동 이름 바꾸기 삭제 지우기 휴지통 존재 확인 읽기 쓰기 목록 크기 file folder copy move delete": "file folder copy move rename delete trash recycle exists read write list size",
        "초 기다리기 대기 쉬기 멈추기 딜레이 delay sleep wait 잠깐": "seconds delay sleep wait pause",
        "⚠ 되돌리기 어렵거나 외부로 전송하는 동작이 있습니다. 아래를 읽고, 모르는 사람이 준 패키지라면 저장하지 마세요.": "⚠ This contains actions that are hard to undo or send data outside. Read the details below, and don't save it if it came from someone you don't know.",
        "PC 안 AI에게 질문하는 기능을 켭니다. 이 실행기를 선택한 AI 판단 조건에서는 판단 순간의 화면을 이 PC의 AI 프로그램(127.0.0.1)으로만 전송하며 외부로 전송하지 않습니다. 판단 정확도는 모델에 따라 다르므로 리허설과 첫 실행을 지켜보세요.": "This turns on asking AI on this PC. For AI decision conditions using this runner, the screen at that moment goes only to the AI program on this PC (127.0.0.1) and isn't sent outside. Accuracy depends on the model, so watch the rehearsal and the first run.",
        "확인하지 않은 기록이 없습니다. 위의 ‘확인한 것 숨기기’를 끄면 확인한 기록이 표시됩니다.": "No unchecked records. Turn off ‘Hide checked’ above to see the ones you checked.",
 "기록된 화면 위치를 그대로 클릭합니다. 창을 이동하면 빗나갑니다.": "Clicks exactly that spot on the screen as recorded. Misses if the window moves.",
        "‘매크로로 만들기’를 누르면 AI가 한 작업을 매크로의 액션으로 변환합니다. 저장하기 전에 단계를 하나씩 확인할 수 있습니다.": "Click ‘Make a macro’ to turn what the AI did into macro actions. You can check each step before saving.",
        "이전 버전이 없습니다.": "No previous versions.",
        "매크로를 저장하거나 AI가 매크로를 수정하면, 변경 직전의 내용이 이전 버전으로 저장됩니다.": "When you save the macro or an AI edits it, the content right before the change is saved as a previous version.",
        "빼기": "subtract",
        "AI가 실행한 명령을 똑같이 다시 실행합니다.": "Runs the same command the AI ran.",
        "AI가 실행한 명령과 수정한 파일의 내용을 표시합니다. 확인한 뒤 매크로에 추가할지 정합니다.": "Shows the command the AI ran or the file content it edited. Check it, then decide whether to add it.",
        "설명 펼치기": "Show explanation",
        "보관된 알림이 없습니다.": "No saved notifications.",
        "(중간 회차 생략)": "(middle rounds omitted)",
        "AI에게 다시 요청": "Ask the AI to do it again",
    });
    en.blocks = Object.assign(en.blocks || {}, {
        "대상 창에 붙여넣고 Enter를 누릅니다. 화면이 잠겨 있으면 전송할 수 없습니다.": "Pastes into the target window and presses <b>Enter</b>. <b>It can't send while the screen is locked.</b>",
        "화면이 잠겨 있어도 전송합니다. AI의 도구를 모두 끄고 글만 전송합니다. 먼저 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 사용할 AI를 켜세요.": "Sends even when the screen is locked. All AI tools are off and only the text is sent. First turn on the AI under ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
        "5시간 한도는 처음 사용한 시점부터 계산됩니다. 작업을 시작하기 몇 시간 전에 짧은 인사말을 전송해 두면, 작업 중에 새 5시간 한도를 사용할 수 있습니다.": "The 5-hour limit counts <b>from your first use</b>. Send a short greeting a few hours before work, and a new 5-hour limit becomes available while you work.",
        "작업 지시가 아닌 짧은 인사말만 입력하세요. 작업 지시를 입력하면 확인하는 사람 없이 AI가 작업할 수 있습니다.": "<b>Enter only a short greeting, not an instruction.</b> With an instruction, the AI may work with nobody watching.",
        "지정한 시각에 작업 지시를 전송합니다.": "Sends your <b>instruction</b> at the time you set.",
        "붙여넣은 뒤 Enter를 누릅니다. 프로그램에 따라 여러 줄 중 첫 줄만 전송될 수 있으니, 저장한 뒤 목록의 지금 바로 전송으로 테스트해 보세요!": "Pastes and presses <b>Enter</b>. Some programs send only the first of several lines, so save and test with <b>Send right now</b> in the list!",
        "화면이 잠겨 있어도 전송합니다. 작업 폴더의 가장 최근 대화에 이어서 전송합니다. 아래의 파일 수정 허용을 켜지 않으면 AI가 파일을 수정하지 못합니다. 먼저 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 사용할 AI를 켜세요.": "Sends even when the screen is locked. Continues the latest conversation in the work folder. Unless you allow file edits below, <b>the AI can't edit files</b>. First turn on the AI under ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
        "화면이 잠겨 있어도 전송합니다. 작업 폴더의 가장 최근 대화에 이어서 전송합니다. 아래의 파일 수정 허용을 켜지 않으면 AI가 파일을 수정하지 못합니다(Claude Code 설정에서 미리 허용한 도구는 사용합니다). 먼저 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 사용할 AI를 켜세요.": "Sends even when the screen is locked. Continues the latest conversation in the work folder. Unless you allow file edits below, <b>the AI can't edit files</b> (tools you already allowed in Claude Code settings are used). First turn on the AI under ⚙️ Settings → AI connections → <b>Ask without a window</b>.",
    });
    en.parts = [
        ["· 검색하지 못한 기록이 있어 다음에 다시 시도합니다", " · Some records couldn't be searched and will be tried again"],
        ["순서로 변경됩니다\\.", " and so on."],
        ["\\(Claude Code 설정에서 미리 허용한 도구는 사용합니다\\)\\.", " (tools you already allowed in Claude Code settings are used)."],
        ["화면이 잠겨 있어도 전송합니다\\. 작업 폴더의 가장 최근 대화에 이어서 전송합니다\\.", "Sends even when the screen is locked. Continues the latest conversation in the work folder. "],
        ["짧은 인사말을 전송해 두면, 작업 중에 새 5시간 한도를 사용할 수 있습니다\\.", "send a short greeting a few hours before work, and a new 5-hour limit becomes available while you work."],
        ["확인하는 사람 없이 AI가 작업할 수 있습니다\\.", "the AI may work with nobody watching."],
    ].concat(en.parts || []);
    en.patterns = [
        ["^([\\s\\S]*) \\(이하 ([\\d.,]+)자\\)$", "$1 ($2 more characters)"],
        ["^기록을 검색하는 중 \\(([\\d.,]+)/([\\d.,]+) 파일\\)$", "Searching records ($1/$2 files)"],
        ["^([\\d.,]+)시간 ([\\d.,]+)분 전에 새로 고침함$", "Refreshed $1 h $2 min ago"],
        ["^([\\d.,]+)분 ([\\d.,]+)초 전에 새로 고침함$", "Refreshed $1 min $2 s ago"],
        ["^([\\d.,]+)초 전에 새로 고침함$", "Refreshed $1 s ago"],
        ["^AI에게 다시 요청 “(.*?)”$", "Ask the AI to do it again “$1”"],
        ["^이 단계에 함께 있던 변환 불가 동작 ([\\d.,]+)개는 매크로에 추가하지 않습니다\\.$", "$1 other actions in this step can't be converted and aren't added to the macro."],
        ["^(.*?) 동안 반복 \\(새 회차는 시간이 남았을 때만 시작\\)$", "Repeat for $1 (a new round starts only if time is left)"],
        ["^([\\d.,]+)개가 뭉쳐져 있습니다$", "$1 grouped together"],
    ].concat(en.patterns || []);
    // 2026-12-27 소요 시간·단추 설명·기능 이름
    Object.assign(en.text, {
        "＋ 다음 사이클 추가": "＋ Add next cycle",
        "이 사이클은 반복됩니다. 새 액션도 함께 반복됩니다.": "This cycle repeats, so new actions repeat too.",
        "⚠ 새 액션을 액션 관리 탭에만 저장합니다. 이 목록에는 추가되지 않아 실행되지 않습니다.": "⚠ New actions are saved only in the Actions tab. They aren't added to this list, so they won't run.",
        "추가할 사이클:": "Add to cycle:",
        "예약 시각 매일 평일 요일 시간 schedule 자동 실행": "schedule time daily weekdays automatic run",
        "사이클은 함께 실행하는 액션의 묶음입니다. 새 액션은 선택한 사이클의 마지막에 추가됩니다.": "A cycle is a group of actions that run together. New actions go at the end of the cycle you choose.",
        "액션을 한 번 실행하는 시간. 액션 뒤의 대기 시간은 사이클마다 달라 포함하지 않습니다.": "Time to run the action once. The wait after it differs by cycle, so it isn't included.",
        "소요 시간": "Duration",
        "되돌린 것을 다시 실행합니다 (Ctrl+Y)": "Redoes what you undid (Ctrl+Y)",
        "수식으로 정한 대기 시간": "wait time set by a formula",
        "조건을 기다리는 시간": "time waiting for a condition",
        "조건에 따라 추가로 실행하는 액션": "actions that run depending on a condition",
        "계속 달라지는 대기 시간": "a wait time that keeps changing",
        "목록의 항목 수에 따른 반복": "repeats for each item in a list",
        "소요 시간 ": "Duration ",
        "액션별 소요 시간": "Duration by action",
        "삭제한 뒤에도 화면 맨 위의 ↩ 실행 취소(Ctrl+Z)로 되돌릴 수 있습니다.": "You can still bring it back with ↩ Undo (Ctrl+Z) at the top of the screen.",
        "화면 맨 위의 ↩ 실행 취소(Ctrl+Z)로 되돌릴 수 있습니다.": "You can undo this with ↩ Undo (Ctrl+Z) at the top of the screen.",
        "간단 모드에서": "In simple mode,",
        "액션이 없습니다.": "No actions.",
        "새 액션 추가 위치": "New actions go here",
        "이 조건 대기를": "this wait",
        "마우스 왼쪽 버튼으로 클릭합니다. 클릭할 위치에 마우스를 두고 F8을 누르면 추가됩니다.": "Clicks the left mouse button. Point at the spot and press F8 to add it.",
        "마우스 오른쪽 버튼으로 클릭합니다. 클릭할 위치에 마우스를 두고 F8을 누르면 추가됩니다.": "Clicks the right mouse button. Point at the spot and press F8 to add it.",
        "마우스 휠을 눌러 클릭합니다. 링크를 새 탭으로 열 때 사용합니다.": "Clicks the mouse wheel. Use it to open links in a new tab.",
        "여러 위치를 순서대로 클릭합니다. 위치마다 F8을 누르고, 모두 선택했으면 Esc를 누르세요.": "Clicks several spots in order. Press F8 at each spot, then Esc when done.",
        "마우스를 누른 채 이동합니다. 시작 위치와 끝 위치에서 F8을 한 번씩 누르세요.": "Moves with the mouse button held down. Press F8 once at the start and once at the end.",
        "화면을 위아래로 스크롤합니다. 마우스 휠을 스크롤한 만큼 추가됩니다.": "Scrolls up or down. Turn the mouse wheel to add that amount.",
        "Enter나 Ctrl+C 같은 키를 누릅니다. 문장을 입력하려면 텍스트 붙여넣기를 사용하세요.": "Presses keys such as Enter or Ctrl+C. To enter sentences, use Paste text.",
        "미리 작성한 문장을 커서 위치에 붙여넣습니다.": "Pastes text you wrote in advance at the cursor.",
        "화면에서 지정한 이미지나 텍스트를 찾아 클릭합니다. 위치가 변경되는 버튼에 사용합니다.": "Finds an image or text on screen and clicks it. Use it for buttons that move.",
        "앱 창의 버튼이나 입력란을 이름으로 찾아 클릭하거나 값을 입력합니다.": "Finds a button or field in an app window by name, then clicks it or enters a value.",
        "화면에서 선택한 창과 버튼의 이름, 종류, 위치를 확인합니다. 액션은 추가되지 않습니다.": "Shows the name, type, and position of the window or button you pick. No action is added.",
        "지정한 창을 닫습니다.": "Closes the window you choose.",
        "지정한 창의 크기와 위치를 변경하거나 최대화·최소화합니다.": "Moves, resizes, maximizes, or minimizes the window you choose.",
        "지정한 창이 화면에 나타날 때까지 다음 액션을 실행하지 않고 대기합니다.": "Waits for the window you choose to appear before running the next action.",
        "현재 화면을 이미지 파일로 저장합니다.": "Saves the current screen as an image file.",
        "프로그램이나 파일을 엽니다. 프로그램이 종료되기 전에 다음 액션을 실행합니다.": "Opens a program or file. The next action runs without waiting for it to close.",
        "프로그램이 실행 중인지 확인하거나 실행 중인 프로그램을 종료합니다.": "Checks whether a program is running, or ends it.",
        "웹페이지를 열고 버튼을 클릭하거나 텍스트를 입력하고 내용을 읽습니다.": "Opens a web page, clicks buttons, enters text, and reads content.",
        "PowerShell 같은 명령을 실행하고, 명령이 종료될 때까지 대기합니다.": "Runs a command, such as PowerShell, and waits for it to finish.",
        "화면이나 클립보드의 텍스트를 변수에 저장합니다. 저장한 값은 다음 액션에서 사용합니다.": "Stores text from the screen or clipboard in a variable for later actions.",
        "변수에 저장한 텍스트를 변환합니다. 예: \"12,340원\"에서 숫자만 추출": "Transforms text stored in a variable. Example: keep only the digits of \"$12,340\"",
        "파일과 폴더를 복사·이동·삭제하거나 이름을 변경합니다.": "Copies, moves, deletes, or renames files and folders.",
        "매크로 실행 중에 지정한 내용으로 알림을 전송합니다.": "Sends an alert with your message while the macro runs.",
        "마지막 액션을 실행한 뒤 대기할 시간을 초 단위로 설정합니다.": "Sets how many seconds to wait after the last action.",
        "이미지·텍스트·시각 같은 조건을 만듭니다. 만든 조건은 조건 대기와 조건 분기에서 사용합니다.": "Creates a condition such as an image, text, or time. Use it in waits and branches.",
        "평일 9시처럼 지정한 시각마다 이 매크로를 자동으로 실행합니다.": "Runs this macro automatically at set times, such as 9:00 on weekdays.",
        "선택을 해제하면 새 액션을 액션 관리 탭에만 저장하고 실행하지 않습니다.": "If cleared, new actions are saved only in the Actions tab and don't run.",
        "조건이 맞을 때까지 다음 액션을 실행하지 않고 대기합니다. 추가할 위치는 다음 창에서 선택합니다.": "Waits until the condition is met before running the next action. You choose where to add it in the next window.",
        "조건을 한 번 확인해 결과에 따라 다른 동작을 실행합니다. 추가할 위치는 다음 창에서 선택합니다.": "Checks the condition once and does different things depending on the result. You choose where to add it in the next window.",
    });
    en.blocks = Object.assign(en.blocks || {}, {
        "이 사이클에 액션이 없습니다. ➕ 라이브러리에서 추가를 눌러 액션을 연결하세요.": "This cycle has no actions. Click <b>➕ Add from library</b> to link one.",
    });
    en.patterns = [
        ["^소요 시간 (.+)$", "Duration $1"],
        ["^· 소요 시간 (.+?) · ([\\d.,]+)회 반복하면 (.+)$", "· Duration $1 · $3 for $2 repeats"],
        ["^· 소요 시간 ([^·]+)$", "· Duration $1"],
        ["^(.+?) 마지막으로 변경한 것을 되돌립니다 \\(Ctrl\\+Z\\)$", "$1 undo the last change (Ctrl+Z)"],
        ["^(.+?) 되돌린 것을 다시 실행합니다 \\(Ctrl\\+Y\\)$", "$1 redo the undone change (Ctrl+Y)"],
        ["^(.+)의 ‘실패하면 다시 시도’ 확인$", "the ‘Retry on failure’ check of $1"],
    ].concat(en.patterns || []);
    // 2026-12-30 화면 글 정리
    Object.assign(en.text, { "쓰기": "Write", "여러 사이클": "Several cycles", "에서 사용함": " use this", "나누기": "Divide", "바뀜": "Changed", "텍스트 글자": "Text", "패키지의 버전": "the package's version", "변경 전 매크로는 🕘 버전에서 복원할 수 있습니다.": "You can restore the previous macro from 🕘 Versions.", "변경 전 매크로는 버전에서 복원할 수 있습니다.": "You can restore the previous macro from Versions." });
    en.patterns = [
        ["^이 액션을 사용하는 위치 ([\\d.,]+)곳$", "Used in $1 places"],
        ["^버전 ([\\d.,]+)$", "version $1"],
        ["^'(.*?)'을\\(를\\) (.*?)\\(으\\)로 변경했습니다\\. 변경 전 매크로는 🕘 버전에서 복원할 수 있습니다\\.(.*?)$", "Replaced '$1' with $2. You can restore the previous macro from 🕘 Versions.$3"],
        ["^패키지의 버전 ([\\d.,]+)$", "the package's version $1"],
        ["^([\\d.,]+)글자(.*?)$", "$1 characters$2"],
        ["^'(.*?)'을\\(를\\) (패키지의 버전.*?)\\(으\\)로 변경했습니다\\.$", "Replaced '$1' with $2."],
        ["^📥 '(.*?)'을\\(를\\) (패키지의 버전.*?)\\(으\\)로 변경했습니다\\.$", "📥 Replaced '$1' with $2."],
    ].concat(en.patterns || []);
    Object.assign(en.text, { "변수란?": "What is a variable?", "조건이란?": "What is a condition?", "대상 탐색기 — 마우스 위치의 정보 확인": "Inspector: check what is under the mouse" });
    // 2026-12-31 입력란 안내
    Object.assign(en.text, {
        "정수": "whole number", "숫자": "number",
        "변수 이름을 입력하세요.": "Enter a variable name.",
        "배치 파일에 붙여넣을 때는 경로의 %를 %%로 변경하세요.": "In a batch file, change each % in the path to %%.",
        "PowerShell에 붙여넣을 때는 명령의 맨 앞에 &와 빈칸을 추가하세요.": "In PowerShell, add & and a space before the command.",
        "명령을 만들지 못했습니다. 잠시 뒤 다시 눌러 주세요.": "Couldn't create the command. Try again in a moment.",
        "지금 열린 RUNNIVE로 변경하려면 이 설정을 껐다가 다시 켜세요.": "To use this RUNNIVE instead, turn this setting off and on again.",
        "변수 이름이 없어 감지되지 않습니다": "No variable name, so it never triggers",
        "사이클 이름을 입력하세요.": "Enter a cycle name.",
        "단축키를 입력하세요.": "Enter a shortcut.",
        "크기를 비교할 값에 숫자를 입력하세요.": "Enter a number to compare with.",
        "글자나 기능 키가 없어 ctrl·alt만 눌러도 작동합니다. 다시 정하세요(예: ctrl+alt+q).": "This shortcut has no letter or function key, so pressing just ctrl or alt keys triggers it. Set it again (for example, ctrl+alt+q).",
    });
    en.patterns = [
        ["^‘(.*?)’에 (.*?) 이하의 (.*?)를 입력하세요\\.$", "Enter a $3 of $2 or less for ‘$1’."],
        ["^‘(.*?)’에 (.*?) 이상의 (.*?)를 입력하세요\\.$", "Enter a $3 of $2 or more for ‘$1’."],
        ["^‘(.*?)’에 (.*?)를 입력하세요\\.$", "Enter a $2 for ‘$1’."],
        ["^⚠️ 로그인하면 지금 열린 RUNNIVE가 아니라 다른 위치의 RUNNIVE가 켜집니다: (.*?)$", "⚠️ At sign-in, a RUNNIVE in another location opens instead of this one: $!1"],
        ["^열려 있는 매크로에 변수 '(.*?)'이\\(가\\) 없습니다\\. 이 이름의 변수가 있는 매크로에서만 알림을 전송합니다\\.$", "The open macro has no variable '$!1'. Alerts are sent only for macros that have a variable with this name."],
    ].concat(en.patterns || []);
})();
