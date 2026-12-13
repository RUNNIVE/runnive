# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""제품의 약속이 **모든 길**에서 지켜지는지 소스 전체를 훑는다(재발 방지, 2026-10-31).

허락·사진 가리기 결함은 한 길에만 장치를 달고 다른 길을 잊어서 생겼다. 그래서 파일별 시험이 아니라
"그 일을 하는 곳이 어디어디인가"를 여기서 센다. 새 자리가 생기면 이 시험이 실패하고,
그 자리가 약속을 지키는지 판단해 아래 표에 이유를 적어야 지나간다.
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest
from PIL import Image

from backend import failure_package, notifier
from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
from backend.agent_write_approvals import AgentWriteApprovalStore

# 화면을 찍는 자리와 그 사진이 어디로 가는지. {파일: (자리 수, 이유)}
SCREEN_GRABS = {
    "backend/screen_capture.py": (3, "찍는 함수 자체와 사람이 영역을 고르는 도구 - 밖으로 보내지 않는다"),
    "backend/notifier.py": (3, "알림·판단 사진 - 찍은 뒤 paint_hidden_areas를 거친다. 창만 찍기(_window_only_image)는 "
                               "그 창의 그림뿐이고, 가릴 프로그램의 창이면 찍지 않는다"),
    "backend/agent_authoring.py": (1, "AI가 보는 화면 - self.capture는 server의 _MaskedScreenCapture"),
    "backend/diagnostics.py": (1, "자가 진단 - 크기·OCR 확인만, 사진을 담지 않는다"),
    "backend/server.py": (1, "화면 탐색 도구의 픽셀 색·주변 글자 - 앱 안에만 보인다"),
}
GRAB = re.compile(r"(?<!def )(?<!\bmasked_)\b(?:grab_screen|_grab_screen|grab_window_image)\(|ImageGrab\.grab\(")
# 인터넷으로 보내는 자리가 있는 파일 - 모두 '밖으로 보낸 기록'을 남겨야 한다.
SENDERS = re.compile(r"requests\.(?:post|put)\(|\"sendPhoto\"|/sendPhoto")


def _backend_files():
    folder = os.path.join(ROOT, "backend")
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            rel = f"backend/{name}"
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                yield rel, handle.read()


def _code_only(text):
    """주석·설명문의 글자는 세지 않는다."""
    text = re.sub(r'"""(?:.|\n)*?"""', "", text)
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def test_화면을_찍는_자리가_늘면_가리기를_따져_보게_한다():
    found = {}
    for rel, text in _backend_files():
        count = len(GRAB.findall(_code_only(text)))
        if count:
            found[rel] = count
    expected = {rel: count for rel, (count, _why) in SCREEN_GRABS.items()}
    assert found == expected, (
        "화면을 찍는 자리가 바뀌었습니다. 그 사진이 밖으로 나가면 notifier.masked_grab_screen을 쓰고, "
        "이 표에 이유를 적으세요.")


def test_인터넷으로_보내는_파일은_보낸_기록을_남긴다():
    for rel, text in _backend_files():
        if SENDERS.search(_code_only(text)):
            assert "outbound_log.record(" in text, f"{rel}: 보내면서 기록을 남기지 않습니다"


# 텔레그램을 부르는 자리(2026-11-23 자리 조사, 17차 🔎 chat id 찾기를 넣으며). 글·사진을 **보내는** 자리는 모두
# 📤 밖으로 보낸 기록을 남긴다. 받기만 하는 자리(getUpdates 기다리기)와 버튼 누름에 대한 작은 팝업 답(answerCallbackQuery)은
# 그 채팅의 사람이 방금 한 일에 대한 응답이라 남기지 않는다 - chat id 찾기는 사용자가 누를 때만이라 남긴다.
# 자리가 늘거나 줄면 이 표를 고치면서 기록을 남기는지 따져 본다.
TELEGRAM_SITES = {
    ("backend/remote_answer.py", "sendMessage"): (3, True),     # 원격 정지 확인 · 판단 질문(글만) · 질문 닫힘
    ("backend/remote_answer.py", "sendPhoto"): (1, True),       # 판단 질문(사진)
    ("backend/remote_answer.py", "editMessageReplyMarkup"): (1, False),   # 이미 보낸 질문의 버튼 지우기(새 내용 없음)
    ("backend/remote_answer.py", "getUpdates"): (1, False),     # 버튼 누름 받기(받기만)
    ("backend/remote_answer.py", "answerCallbackQuery"): (1, False),
    ("backend/server.py", "getUpdates"): (1, True),             # 🔎 chat id 찾기(사용자가 누를 때만, 기록함)
}
TELEGRAM_CALL = re.compile(r'(?:self\.call|_telegram_call)\([^,]+,\s*"(\w+)"')


def test_텔레그램을_부르는_자리가_늘면_보낸_기록을_따져_보게_한다():
    found = {}
    for rel, text in _backend_files():
        for method in TELEGRAM_CALL.findall(_code_only(text)):
            found[(rel, method)] = found.get((rel, method), 0) + 1
    assert found == {k: n for k, (n, _rec) in TELEGRAM_SITES.items()}, (
        f"텔레그램을 부르는 자리가 바뀌었습니다: {found}. 보내는 자리면 outbound_log.record를 남기고 이 표를 고치세요.")
    # 보내는 자리는 그 함수 안에서 기록을 남긴다.
    for (rel, method), (_n, must_record) in TELEGRAM_SITES.items():
        if not must_record:
            continue
        text = _code_only(open(os.path.join(ROOT, rel), encoding="utf-8").read())
        for match in re.finditer(r'(?:self\.call|_telegram_call)\([^,]+,\s*"' + method + '"', text):
            start = text.rfind("\n    def ", 0, match.start())
            start = max(start, text.rfind("\ndef ", 0, match.start()))
            end_candidates = [i for i in (text.find("\n    def ", match.end()), text.find("\ndef ", match.end())) if i != -1]
            body = text[start:min(end_candidates) if end_candidates else len(text)]
            assert "outbound_log.record(" in body, f"{rel}의 {method} 자리가 밖으로 보낸 기록을 남기지 않습니다"

# 앱이 브라우저·메일·탐색기·다른 프로그램으로 무언가를 여는 자리(2026-11-26 전수 조사).
# 여는 것은 Ornel이 보내는 것이 아니다 - 다만 **주소에 앱의 자료를 담아 여는 자리**는 그 자료가 밖으로 나가므로
# '밖으로 보낸 기록'을 남기거나, 왜 남기지 않는지 여기 적는다. {파일: (자리 수, 이유)}
EXTERNAL_OPENS = {
    "backend/server.py": (6, "① 실패 보고서·폴더(이 PC의 파일) "
                             "② 📂 데이터 폴더 열기(이 PC) ③ 실행 로그 폴더 열기(이 PC) "
                             "④ 오류 보고 메일 창(mailto: 본문은 사용자가 보고 직접 보낸다) "
                             "⑤ 오류 보고 문의 창(CONTACT 주소, 담는 것 없음 - 보고 글은 클립보드로) "
                             "⑥ 앱 브라우저 페이지를 기본 브라우저로(사용자가 보던 주소)"),
    "backend/ai_app_restart.py": (1, "연결 뒤 AI 앱(Claude·Codex)을 다시 켜기 - shell:AppsFolder, 담는 것 없음"),
    "backend/computer_use/library.py": (1, "탐색기에서 이 PC의 파일 위치 보이기"),
    "macro_core.py": (1, "매크로의 '프로그램 실행' 단계 - 사용자가 적은 경로"),
    "main_app.py": (3, "충돌 보고서 폴더 열기(이 PC)"),
}
OPENS = re.compile(r"os\.startfile\(|webbrowser\.open|ShellExecute(?:W|Ex)?\(|subprocess\.\w+\(\[\s*['\"]explorer")


def test_밖을_여는_자리가_늘면_보낸_기록을_따져_보게_한다():
    found = {}
    paths = [os.path.join(dp, n) for dp, _d, files in os.walk(os.path.join(ROOT, "backend")) for n in files]
    paths += [os.path.join(ROOT, n) for n in os.listdir(ROOT)]
    for path in paths:
        if not path.endswith(".py") or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as handle:
            count = len(OPENS.findall(_code_only(handle.read())))
        if count:
            found[os.path.relpath(path, ROOT).replace(os.sep, "/")] = count
    expected = {rel: count for rel, (count, _why) in EXTERNAL_OPENS.items()}
    assert found == expected, (
        "앱이 밖(브라우저·메일·다른 프로그램)을 여는 자리가 바뀌었습니다. 주소에 앱의 자료가 담기면 "
        "outbound_log.record로 남기고, 이 표에 이유를 적으세요.")


def test_사람_없이_도는_터미널_호출은_권한을_넓히지_않는다():
    """AI를 부르는 자리는 headless_judge 한 곳뿐이고, 권한을 넓히는 인자는 어디에도 없다. 새 자리가 생기면 실패한다."""
    from backend import headless_judge as hj
    for rel, text in _backend_files():
        code = _code_only(text)
        for word in ("--dangerously", "bypassPermissions", "--full-auto", "danger-full-access"):
            assert word not in code, f"{rel}: {word}"
        if rel.replace(os.sep, "/") != "backend/headless_judge.py":
            assert "continue_args(" not in code, rel
    claude, codex = hj.continue_args("claude_cli"), hj.continue_args("codex_cli")
    assert claude[claude.index("--permission-mode") + 1] == "dontAsk"
    assert 'sandbox_mode="read-only"' in codex, "기본은 아무것도 못 고친다"
    for args in (codex, hj.continue_args("codex_cli", True)):
        assert 'approval_policy="never"' in args, "사용자 설정의 자동 승인이 샌드박스를 넘게 하면 안 된다"
    edits_claude, edits_codex = hj.continue_args("claude_cli", True), hj.continue_args("codex_cli", True)
    assert edits_claude[edits_claude.index("--permission-mode") + 1] == "acceptEdits"
    # 권한 모드만으로는 사용자가 Claude Code에 미리 허용해 둔 명령·MCP 도구가 그대로 돈다(r27) - 두 모드 모두 묶는다.
    for args in (claude, edits_claude):
        assert "--restricted" in args and "--strict-mcp-config" in args, args
        assert not any(a.startswith(("--allowedTools", "--allowed-tools", "--add-dir", "--settings")) for a in args), args
    assert 'sandbox_mode="workspace-write"' in edits_codex
    assert "sandbox_workspace_write.exclude_tmpdir_env_var=true" in edits_codex


def test_판단_사진의_종류는_한_곳에서_적는다():
    """창만 찍었는데 '모든 모니터'로 적히면 밖으로 보낸 기록이 거짓이 된다 - 자리마다 따로 적지 않는다."""
    for rel in ("backend/headless_judge.py", "backend/remote_answer.py"):
        text = _code_only(open(os.path.join(ROOT, rel), encoding="utf-8").read())
        assert "photo=judgment.photo_label(" in text, rel
        assert '"모든 모니터"' not in text, rel
    server = _code_only(open(os.path.join(ROOT, "backend/server.py"), encoding="utf-8").read())
    assert 'photo=judgment.photo_label({"capture_region": region, "capture_window": window})' in server


def test_판단_찍기의_기본값은_안_가린_사진을_찍지_않는다():
    from backend.headless_judge import HeadlessJudge
    from backend.remote_answer import TelegramAnswerer
    with pytest.raises(RuntimeError):
        HeadlessJudge(lambda: {})._default_capture(None)
    assert TelegramAnswerer(None, lambda: {}).capture(None) is None


def test_실패_자료의_화면도_가린다(tmp_path, monkeypatch):
    import backend.server as server
    import window_utils
    assert failure_package.screenshot_masker is server._mask_failure_screenshot
    monkeypatch.setattr(window_utils, "virtual_screen_origin", lambda: (100, 100))
    monkeypatch.setattr(server, "_load_notify_config", lambda: {"screenshot_masks": [[110, 110, 120, 120]]})

    class Engine:
        _failure_screenshot = Image.new("RGB", (50, 50), "white")
        _failure_target_images = []
    failure_package._write_images(str(tmp_path), Engine())
    assert Image.open(tmp_path / "screenshot.png").convert("RGB").getpixel((15, 15)) == (0, 0, 0)
    assert Engine._failure_screenshot.getpixel((15, 15)) == (255, 255, 255), "원본은 찾기에 계속 쓰인다"


def test_못_가리면_실패_자료에_사진을_남기지_않는다(tmp_path, monkeypatch):
    def boom(_image):
        raise OSError("창 목록 실패")
    monkeypatch.setattr(failure_package, "screenshot_masker", boom)

    class Engine:
        _failure_screenshot = Image.new("RGB", (5, 5), "white")
        _failure_target_images = []
    written = failure_package._write_images(str(tmp_path), Engine())
    assert written["screenshot"] is None and not (tmp_path / "screenshot.png").exists()


# ---------------------------------------------------------------- 허락을 건너뛴 쓰기
SCRIPT = 'version 2\n\ncycle "c":\n    key "k" enter\n\nsequence repeat 1:\n    run cycle "c"\n'


@pytest.fixture()
def guarded(tmp_path, monkeypatch):
    import backend.server as server
    store = AgentWorkflowStore(str(tmp_path / "saves"), str(tmp_path / "assets"), catalog_path=str(tmp_path / "c.json"))
    store.write_guard = server._guard_agent_store_write
    store.create("t.ams", SCRIPT)
    mode = {"value": "approve"}
    monkeypatch.setattr(server, "workflow_store", store)
    monkeypatch.setattr(server, "agent_write_approvals", AgentWriteApprovalStore())
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    monkeypatch.setattr(server, "_agent_write_mode", lambda: mode["value"])
    monkeypatch.setattr(server, "_note_ai_change_unseen", lambda *a, **k: None)
    door = server._agent_write_door.set(True)
    try:
        yield server, store, mode
    finally:
        server._agent_write_door.reset(door)


def _review(store):
    fingerprint = store.get_data("t.ams")["fingerprint"]
    return lambda: store.review_write("t.ams", patch='cycle "d":\n    key "j" tab\n', expected_fingerprint=fingerprint)


def _write(store):
    fingerprint = store.get_data("t.ams")["fingerprint"]
    return lambda: store.patch("t.ams", 'cycle "d":\n    key "j" tab\n', expected_fingerprint=fingerprint)


@pytest.mark.parametrize("attack", ["patch", "replace", "create"])
def test_게이트를_잊은_AI_쓰기는_파일_앞에서_막힌다(guarded, attack):
    _server, store, _mode = guarded
    before = store.get_data("t.ams")["fingerprint"]
    with pytest.raises(WorkflowStoreError) as info:
        if attack == "patch":
            _write(store)()
        elif attack == "replace":
            store.replace_data("t.ams", store.get_data("t.ams")["data"], expected_fingerprint=before)
        else:
            store.create("새.ams", SCRIPT)
    assert info.value.code == "write_not_gated"
    assert store.get_data("t.ams")["fingerprint"] == before
    assert not os.path.exists(os.path.join(store.saves_dir, "새.ams"))


def test_허락받은_쓰기는_지나간다(guarded):
    server, store, _mode = guarded
    response = server._gate_agent_write("patch", _review(store), _write(store))
    assert response.status_code == 202
    door = server._agent_write_door.set(False)      # 허락 답은 앱 창 요청에서 돈다
    try:
        done = server.agent_write_approvals.answer(server.agent_write_approvals.pending()["request_id"], True)
    finally:
        server._agent_write_door.reset(door)
    assert done["status"] == "applied"


def test_오토_모드의_쓰기도_지나간다(guarded):
    server, store, mode = guarded
    mode["value"] = "auto"
    assert server._gate_agent_write("patch", _review(store), _write(store))["status"] != "error"
    assert not server._agent_write_gated.get(), "표시가 다음 요청까지 남으면 안 된다"


def test_앱의_편집은_막지_않는다(guarded):
    server, store, _mode = guarded
    door = server._agent_write_door.set(False)
    try:
        assert _write(store)()["status"]
    finally:
        server._agent_write_door.reset(door)


def test_실제_앱에_차단_장치가_연결돼_있다():
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        assert "workflow_store.write_guard = _guard_agent_store_write" in handle.read()


def test_AI가_매크로를_시작하는_길은_모두_실행_허락을_지난다():
    """보안 점검 H1(2026-11-05): 허락을 입력값에 묶는 장치는 `_require_run_approval` 한 곳에만 있다.
    서버에서 실행을 시작하는 자리가 늘면, 그 길이 사람이 시작한 것인지 AI가 시작한 것인지 따져 이 숫자를 고친다."""
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        text = _code_only(handle.read())
    starts = re.findall(r"\.start_run\(", text)
    # 단축키(사람)·_start_run_keeping_approval(AI 두 길이 허락 뒤에 부름)·허락 전 시험(앱 창의 사람)·
    # AI 기록 리허설(앱 창의 사람)·
    # 로그인 뒤 예약 다시 켜기(사람이 앱 창에서 켜 둔 매크로 하나 - _start_schedule_resume, 안전 장치는 server.py 그 위 주석).
    assert len(starts) == 5, f"서버의 실행 시작 자리가 {len(starts)}곳이 됐다 - 새 길이 AI 실행이면 허락을 거치게 할 것"
    assert len(re.findall(r"(?<!def )_require_run_approval\(", text)) == 2
    assert len(re.findall(r"(?<!def )_start_run_keeping_approval\(", text)) == 2


def test_진짜_이름_판단은_한_곳뿐이다():
    for rel in ("backend/agent_workflows.py", "backend/agent_runtime.py"):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
            text = handle.read()
        assert "window_utils.real_file_name(" in text and "os.path.realpath" not in text, rel

# ---------------------------------------------------------------- 실행 결과는 사실대로(3차, 2026-11-05)
# 상태줄 한 줄만 남기는 _log_and_notify를 그대로 써도 되는 함수 - 화면 표시·훅·전송·정리처럼 사용자 단계의 결과가 아닌 일.
# 여기 없는 함수에서 부르면 같은 블록에서 실패나 경고도 남겨야 한다(_step_failed / _warn_step / _record_failure 등).
STATUS_ONLY_FUNCS = {
    "_write_resume_point": "멈춘 자리 파일 - 실행 결과가 아니다",
    "_mouse_up_safely": "끝낼 때 눌린 버튼 놓기",
    "_release_held_inputs": "끝낼 때 눌린 키 놓기",
    "_finalize_started_run": "끝낼 때 화면 표시·콜백 정리",
    "start_recording": "녹화(실행이 아니다)",
    "stop_recording": "녹화(실행이 아니다)",
    "_close_recording_resources": "녹화 훅·안내문 정리 - stop_recording·start_recording에서 옮겨 온 것(실행이 아니다)",
    "_current_cycle_record_origin": "녹화(실행이 아니다)",
    "_start_macro_locked": "실행 표시창·작업 스레드 - 시작 못 하면 시작 실패로 따로 나온다",
    "_stop_macro_locked": "끝낼 때 화면 표시 정리",
    "_show_stopped_early": "끝낼 때 콜백",
    "_record_failure": "실패 기록 자체의 화면 전송",
    "_report_execution_status": "화면 전송",
    "_publish_pause_state": "화면 전송",
    "pause_macro": "화면 표시",
    "resume_macro": "화면 표시",
    "_await_step_gate": "한 단계씩 실행의 화면 표시",
    "toggle_recording_pause": "녹화 잠시 멈춤의 화면 위 안내문 - 기록 멈춤 자체는 이미 끝났다",
    "_kill_process_tree": "명령 제한 시간 뒤 정리 - 시간 초과는 _store_command_result가 실패로 남긴다",
    "_store_command_result": "시간 초과 알림 - 바로 아래에서 실패로 기록한다",
    "_record_judgment": "AI 판단 기록 파일",
    "test_run_action": "편집 창의 한 액션 시험(실행이 아니다)",
    "_execute_cycle_logic_body": "단계 뒤 화면 전송",
    "_coords_from_file": "파일 열기(실행이 아니다)",
    "_load_from_file_unchecked": "파일 열기(실행이 아니다)",
    "_log_and_notify": "",
}
_RESULT_REPORTERS = {"_record_failure", "_note_run_issue", "_key_not_sent", "_on_error_choice", "_after_on_error",
                     "_browser_failed", "_capture_refused", "_step_failed", "_warn_step"}


def test_상태줄만_남기는_실패는_정해진_뒤편_일뿐이다():
    """없는 프로그램 실행·닫을 창 못 찾음·계산 실패가 상태줄 한 줄로만 지나가고 실행은 '끝까지 돎'이었다(3차 실측).
    새 _log_and_notify 자리가 사용자 단계의 실패면 _step_failed, 설정 문제면 _warn_step을 쓴다. 정말 뒤편 일이면 위 표에 적는다."""
    import ast

    with open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node

    def reporters(stmts):
        return {n.func.attr for s in stmts for n in ast.walk(s)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)} & _RESULT_REPORTERS

    loose = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_log_and_notify"):
            continue
        cur, func = node, None
        while cur in parents and func is None:
            if isinstance(parents[cur], (ast.FunctionDef, ast.AsyncFunctionDef)):
                func = parents[cur].name
            cur = parents[cur]
        if func in STATUS_ONLY_FUNCS:
            continue
        stmt = node
        while stmt in parents and not isinstance(stmt, ast.stmt):
            stmt = parents[stmt]
        block = next((getattr(parents[stmt], f) for f in ("body", "orelse", "finalbody")
                      if isinstance(getattr(parents[stmt], f, None), list) and stmt in getattr(parents[stmt], f)), [stmt])
        if not reporters(block):
            loose.append(f"{func} {node.lineno}행")
    assert not loose, "상태줄만 남기는 새 실패 자리: " + ", ".join(loose)


# ---------------------------------------------------------------- 멈춘 뒤에는 입력이 나가지 않는다(라운드 4, 2026-11-05)
# 엔진의 누르기·치기·움직이기는 전부 MacroEngine._send_input을 지난다 - 보내기 바로 전에 멈춤을 본다.
# 놓기는 멈춘 뒤에도 풀어야 하므로 문을 지나지 않는다.
_INPUT_SENDS = {"pyautogui": {"click", "doubleClick", "rightClick", "moveTo", "moveRel", "mouseDown", "scroll",
                              "hscroll", "vscroll", "dragTo", "dragRel", "press", "hotkey", "write", "typewrite",
                              "keyDown"},
                "keyboard": {"press", "press_and_release", "write", "send"}}
_INPUT_RELEASES = {"mouseUp", "release", "keyUp", "send_background_mouse_up"}


def _direct_input_calls(rel):
    import ast

    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        name, base = node.func.attr, ast.unparse(node.func.value)
        if name in _INPUT_RELEASES:
            continue
        if name in _INPUT_SENDS.get(base, ()) or (base == "window_utils" and name.startswith("send_background")):
            found.append(f"{base}.{name} {node.lineno}행")
    return found


def test_엔진의_입력은_전부_멈춤을_보는_문을_지난다():
    """입력 직전의 창 확인 중에 멈추면 '정지했습니다' 뒤에 클릭·키가 하나 더 나갔다(라운드 4 실측).
    새 입력 자리는 self._send_input(pyautogui.click, x, y)처럼 쓴다."""
    loose = _direct_input_calls("macro_core.py")
    assert not loose, "멈춤을 안 보고 바로 내보내는 입력: " + ", ".join(loose)


def test_입력_문은_멈췄으면_보내지_않는다():
    from macro_core import MacroEngine, MacroTriggerException

    engine = MacroEngine()
    engine.is_running = False
    sent = []
    with pytest.raises(MacroTriggerException):
        engine._send_input(sent.append, "click")
    assert sent == []


def test_관리형_브라우저는_누르고_넣기_바로_전에_멈춤을_본다():
    """글자 넣기(fill)가 칸이 풀릴 때까지 제한 시간 내내 기다리다, 정지한 뒤에도 넣었다(라운드 4)."""
    import ast

    with open(os.path.join(ROOT, "backend", "managed_browser.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    loose = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("click", "fill", "press", "type", "check", "select_option")):
            continue
        if any(k.arg == "trial" for k in node.keywords) or isinstance(parents.get(node), ast.Lambda):
            continue          # 누르지 않는 확인(trial) - 나눠 기다리기(_in_slices) 안에서 부른다
        stmt = node
        while not isinstance(stmt, ast.stmt):
            stmt = parents[stmt]
        block = next(getattr(parents[stmt], f) for f in ("body", "orelse", "finalbody")
                     if stmt in (getattr(parents[stmt], f, None) or []))
        before = block[block.index(stmt) - 1] if block.index(stmt) else None
        if not (before is not None and "check_running()" in ast.unparse(before)):
            loose.append(f"{ast.unparse(node.func)} {node.lineno}행")
    assert not loose, "멈춤을 바로 앞에서 보지 않는 브라우저 입력: " + ", ".join(loose)


# ---------------------------------------------------------------- 비밀값은 AI·화면으로 가는 출구에서 가린다(라운드 5, 2026-11-05)
# 엔진은 알림 문구·실패 자세히에 펼친 ${비밀:이름} 값을 그대로 쓴다. 그래서 엔진의 글이 나가는 출구마다 가린다.
_WS_SENDERS_WITHOUT_ENGINE_TEXT = {
    "broadcast_state_update": "편집 상태 - 사용자가 적은 매크로(참조 ${비밀:이름}만, 펼친 값 없음)",
    "broadcast_dry_run_event": "리허설 설명 - 자격증명을 펼치지 않는다(라운드 5 실측: 알림·실행·붙여넣기·명령·파일)",
    "broadcast_execution_status": "진행 표시 - 사이클·액션 이름과 시간뿐",
    "broadcast_ui_command": "정해진 화면 명령 이름",
    "websocket_endpoint": "연결 인사·인증",
    "broadcast_event": "좌표 편집기의 점 이동",
    "_send": "broadcast_event 안의 보내기",
}


def test_화면으로_보내는_곳은_가리거나_엔진_글을_싣지_않는다():
    """실패 카드(execution_failure)가 가리지 않아 '없는 경로'의 펼친 비밀번호가 화면에 떴다(라운드 5)."""
    import ast

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    loose = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        calls = {n.func.attr for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        names = {n.func.id for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        if not calls & {"send_text", "send_json", "send_bytes"}:
            continue
        if "scrub_secrets" in names or node.name in _WS_SENDERS_WITHOUT_ENGINE_TEXT:
            continue
        loose.append(f"{node.name} {node.lineno}행")
    assert not loose, "가리지 않고 화면으로 보내는 곳: " + ", ".join(loose)


def test_AI_실행_기록은_가리는_문으로만_나간다():
    """AI가 시작한 실행의 기록에 펼친 비밀번호가 남아, 실패하면 기본 읽기로도 AI에게 갔다(라운드 5)."""
    import ast

    with open(os.path.join(ROOT, "backend", "agent_runtime.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    loose = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name == "_public":
            continue
        for call in ast.walk(node):
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "_public_record"):
                loose.append(f"{node.name} {call.lineno}행")
    assert not loose, "가리지 않고 실행 기록을 내보내는 곳: " + ", ".join(loose)

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        server_src = handle.read()
    scrub_at = server_src.find("agent_runtime.scrub = scrub_secrets")
    resolver_at = server_src.find("agent_runtime.secret_resolver = credentials.resolve")
    assert 0 <= scrub_at < resolver_at, "AI 실행에 가리기를 먼저 연결해야 자격증명을 풀 수 있다"


# ---------------------------------------------------------------- 예약은 한 회차에 한 번(라운드 6, 2026-11-05)
# 어느 회차를 보냈는지가 메모리에만 있어, 보낸 직후 앱이 다시 켜지면(업데이트·충돌) 같은 글이 또 나갔다.
_PROMPT_FIRE_CALLERS = {
    ("backend/prompt_scheduler.py", "tick"): "정한 회차 - occurrence를 넘겨 보내기 전에 파일에 남긴다",
    ("backend/server.py", "local_send_prompt_schedule_now"): "사람이 누른 '지금 보내기' - 회차가 아니다",
}


def test_예약_글은_회차를_남긴_뒤에만_나간다():
    import ast

    def sources():
        yield from _backend_files()
        for name in sorted(os.listdir(ROOT)):          # macro_core·main_app·agent_cli 같은 맨 위 파일
            if name.endswith(".py"):
                with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
                    yield name, handle.read()

    callers, senders = {}, []
    for rel, src in sources():
        if "fire(" not in src and "send_to_window" not in src and "self.sender(" not in src:
            continue
        tree = ast.parse(src)
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for call in ast.walk(fn):
                if not isinstance(call, ast.Call):
                    continue
                name = ast.unparse(call.func)
                if name.endswith("prompt_scheduler.fire") or name == "self.fire":
                    callers[(rel, fn.name)] = call
                if name in ("self.sender", "send_to_window"):
                    senders.append((rel, fn.name, call.lineno))
    assert set(callers) == set(_PROMPT_FIRE_CALLERS), f"예약 보내기를 부르는 곳이 바뀌었다: {sorted(callers)}"
    assert any(kw.arg == "occurrence" for kw in callers[("backend/prompt_scheduler.py", "tick")].keywords)
    assert [(rel, fn) for rel, fn, _ in senders] == [("backend/prompt_scheduler.py", "_send_claimed")], senders

    with open(os.path.join(ROOT, "backend", "prompt_scheduler.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    body = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_send_claimed")
    lines = {ast.unparse(c.func): c.lineno for c in ast.walk(body) if isinstance(c, ast.Call)}
    assert lines["self.store.mark_handled"] < lines["self.sender"], "보내기 전에 회차를 남겨야 한다"


# ---------------------------------------------------------------- 일시정지는 그 자리에서, 재개하면 남은 일 그대로(라운드 7, 2026-11-05)
# 일시정지에 걸리는 기다림이 일시정지를 빼지 않는 시계(time.*)로 끝을 재면, 재개하자마자 시간 초과로 끝난다.
# 아래는 그런 시계를 쓰지만 '제한 시간'이 아닌 곳 - 새 자리가 생기면 _now()로 재거나 여기에 이유를 적는다.
_PAUSABLE_LOOPS_ON_RAW_CLOCK = {
    "_wait_for_readable_screen": "0.05초 쉬기 조각의 끝 - 일시정지는 바깥 반복이 본다",
    "_condition_monitor_loop": "감시 주기(다음 확인 시각) - 제한 시간이 아니다",
    "_sleep_with_check": "멈춘 시간만큼 시작 시각을 민다",
    "_macro_loop": "빈 바퀴 막기(0.01초)",
}


def test_일시정지에_걸리는_기다림은_일시정지를_뺀_시계로_잰다():
    import ast

    with open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}

    def called(node):
        return {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", "")
                for c in ast.walk(node) if isinstance(c, ast.Call)}
    pausing = {"_wait_while_paused"}
    for _ in range(8):                                     # 일시정지에 (간접적으로라도) 걸리는 함수
        pausing |= {name for name, fn in funcs.items() if called(fn) & pausing}
    raw = re.compile(r"time\.(monotonic|time|perf_counter)\(\)")
    loose = []
    for name, fn in funcs.items():
        for loop in ast.walk(fn):
            if isinstance(loop, ast.While) and called(loop) & pausing and raw.search(ast.unparse(loop)):
                if name not in _PAUSABLE_LOOPS_ON_RAW_CLOCK:
                    loose.append(f"{name} {loop.lineno}행")
    assert not loose, "일시정지한 시간까지 세는 기다림: " + ", ".join(sorted(set(loose)))


def test_웹_단계는_일시정지에_붙잡히고_붙잡힌_시간을_제한_시간에서_뺀다():
    import ast
    import inspect

    from macro_core import MacroEngine
    assert "_wait_while_paused" in inspect.getsource(MacroEngine._this_run_check), \
        "브라우저에 넘기는 '계속해도 되나'가 일시정지를 보지 않는다"
    with open(os.path.join(ROOT, "backend", "managed_browser.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    loose = []
    for loop in ast.walk(tree):
        if not isinstance(loop, ast.While) or "deadline" not in ast.unparse(loop):
            continue
        for stmt in ast.walk(loop):
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) \
                    and ast.unparse(stmt.value.func) in ("self._check_running", "check_running"):
                loose.append(f"{stmt.lineno}행")          # 붙잡힌 시간을 버린다 - 'deadline += ...'여야 한다
    assert not loose, "제한 시간이 있는 기다림에서 붙잡힌 시간을 버리는 곳: " + ", ".join(loose)


# ---------------------------------------------------------------- 실행 기록은 누가 시작했는지 사실대로(라운드 8, 2026-11-05)
# 엔진 사본 실행(AgentRuntime.start_run)의 시작 주체마다 기록 갈래가 있어야 한다. 갈래가 없으면 AI 실행으로 떨어진다 -
# ⌨ 단축키(사람)가 그렇게 'AI 에이전트'로 보이고 AI 통계에 세였다.
_RUN_INITIATORS = {
    "hotkey": "사람(단축키) - 실행 일지·실패 알림, AI 통계 아님",
    "write_trial": "사람이 허락 창에서 누른 시험 - 확인 기록과 허락 창",
    "schedule_resume": "사람이 켜 둔 로그인 뒤 예약 다시 켜기 - 실행 일지·실패 알림, AI 통계 아님",
}


def test_엔진_사본_실행의_시작_주체마다_기록_갈래가_있다():
    import ast

    found = set()
    for rel, src in _backend_files():
        if "start_run(" not in src:
            continue
        for call in ast.walk(ast.parse(src)):
            if isinstance(call, ast.Call) and ast.unparse(call.func).endswith("start_run"):
                for kw in call.keywords:
                    if kw.arg == "initiator" and isinstance(kw.value, ast.Constant):
                        found.add(kw.value.value)
    assert found == set(_RUN_INITIATORS), f"시작 주체가 바뀌었다: {sorted(found)} - 기록 갈래와 이 표를 맞추세요"

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    lifecycle = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_on_agent_lifecycle")
    text = ast.unparse(lifecycle)
    missing = [name for name in _RUN_INITIATORS if f"run.get('initiator') == '{name}'" not in text]
    assert not missing, "기록 갈래가 없어 AI 실행으로 떨어지는 시작 주체: " + ", ".join(missing)


# ---------------------------------------------------------------- 한 번에 하나만 입력을 쓴다(라운드 9, 2026-11-05)
# 실제 입력을 쓰는 실행을 시작하는 서버 함수는 '다른 입력 세션'(편집기·영역 선택·로그인 Edge·AI 이어가기 보내기)을 봐야 한다.
_STARTS_WITHOUT_INPUT_CHECK = {
    "_begin_record_after_countdown": "녹화 - 카운트다운 전 toggle_record가 보고, 세는 동안은 '녹화 시작 중'이라 다른 시작이 비킨다",
    "_start_run_keeping_approval": "허락을 돌려주는 감싸개 - 부르는 agent_run_workflow·agent_start_run이 본다",
    "cu_review_rehearse": "AI 기록 리허설 - 실제 입력을 내지 않는다",
}


def test_실행을_시작하는_곳은_다른_입력_세션을_본다():
    import ast

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    loose, starters = [], set()
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        names = {ast.unparse(c.func) for c in ast.walk(fn) if isinstance(c, ast.Call)}
        if not any(n.endswith(("start_run", "start_macro", "start_recording")) for n in names):
            continue
        starters.add(fn.name)
        if names & {"_auxiliary_input_conflict", "_input_owner_conflict"}:
            continue
        if fn.name not in _STARTS_WITHOUT_INPUT_CHECK:
            loose.append(f"{fn.name} {fn.lineno}행")
    assert not loose, "다른 입력 세션을 보지 않고 실행을 시작하는 곳: " + ", ".join(loose)
    assert set(_STARTS_WITHOUT_INPUT_CHECK) <= starters, "표에 없어진 자리가 있다 - 표를 정리하세요"


# ---------------------------------------------------------------- AI 브라우저 작업과 겹치지 않는다(r18, 2026-11-27)
# AI 브라우저 작업(hybrid)은 매크로의 웹 단계와 같은 Edge 저장소·화면을 쓴다. ▶·단축키·로그인 뒤 예약만 보고 AI·
# 허락 전 시험 실행은 안 봐서 겹쳐 돌았다. 엔진 사본 실행은 AgentRuntime.start_run 한 곳(마지막 관문)에서, 앱 엔진 실행은
# 시작 함수마다 본다. 새 앱 엔진 시작 자리가 hybrid를 안 보면 실패한다.
_HYBRID_SEEN_BY = {"_browser_session_refusal", "_any_macro_running", "_input_owner_conflict"}


def test_AI_브라우저_작업_중에는_실제_실행을_시작하지_않는다():
    import ast

    with open(os.path.join(ROOT, "backend", "agent_runtime.py"), encoding="utf-8") as handle:
        runtime_src = handle.read()
    start_run = runtime_src[runtime_src.index("    def start_run("):]
    start_run = start_run[:start_run.index("\n    def ", 10)]
    gate = start_run.find("self.browser_session_gate()")
    assert gate != -1, "엔진 사본 실행의 마지막 관문이 AI 브라우저 작업을 보지 않는다"
    assert gate < start_run.index("self.yield_gate()"), "거절할 실행 때문에 앱 감시를 먼저 일시정지시킨다"

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        src = handle.read()
    assert "agent_runtime.browser_session_gate = _browser_session_refusal" in src
    loose = []
    for fn in ast.walk(ast.parse(src)):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        names = {ast.unparse(c.func) for c in ast.walk(fn) if isinstance(c, ast.Call)}
        if "engine.start_macro" in names and not names & _HYBRID_SEEN_BY:
            loose.append(f"{fn.name} {fn.lineno}행")
    assert not loose, "AI 브라우저 작업을 보지 않고 앱 엔진 실행을 시작하는 곳: " + ", ".join(loose)


def test_AI_이어가기는_시작_잠금_안에서_키보드를_잡고_놓는다():
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        src = handle.read()
    assert "busy_callback=lambda: _scheduler_claim_input()" in src
    assert "release_callback=lambda: _PROMPT_SEND_ACTIVE.clear()" in src
    claim = src[src.index("def _scheduler_claim_input"):src.index("def _scheduler_busy")]
    assert "with _RUN_START_LOCK" in claim and "_PROMPT_SEND_ACTIVE.set()" in claim
    for helper in ("def _auxiliary_input_conflict", "def _input_owner_conflict"):
        body = src[src.index(helper):]
        body = body[:body.index("\ndef ", 10)]
        assert "_PROMPT_SEND_ACTIVE.is_set()" in body, helper


# ---------------------------------------------------------------- 꺼 둔 것은 꺼진 채로(라운드 10, 2026-11-05)
# 🛟 안전 모드가 끄는 것(AI 이어가기 예약·텔레그램 답하기·매크로 단축키·브라우저 미리 켜기·업데이트)을 켜는 호출은
# 모두 'SAFE_MODE가 아닐 때' 갈래 안에 있어야 한다. 새로 켜는 자리가 생기면 실패한다.
_SAFE_MODE_STARTERS = ("remote_answerer.start", "prompt_scheduler.start",
                       "_register_macro_hotkeys", "store_updates.StoreUpdater", "_schedule_resume_after_launch")


def test_안전_모드가_끄는_기능은_안전_모드가_아닐_때만_켠다():
    import ast

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}

    def guarded(node):
        while node in parents:
            parent = parents[node]
            if isinstance(parent, ast.If) and node in parent.body:
                parts = parent.test.values if isinstance(parent.test, ast.BoolOp) and                     isinstance(parent.test.op, ast.And) else [parent.test]
                if any(ast.unparse(part) == "not SAFE_MODE" for part in parts):
                    return True
            if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)) and parent.name == "_register_macro_hotkeys":
                return True                              # 함수 자신의 정의
            node = parent
        return False
    loose = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        name = ast.unparse(call.func)
        prewarm = name.endswith("Thread") and "_prewarm_app_browser" in ast.unparse(call)
        if (name in _SAFE_MODE_STARTERS or prewarm) and not guarded(call):
            loose.append(f"{name} {call.lineno}행")
    assert not loose, "안전 모드에서도 켜질 수 있는 곳: " + ", ".join(loose)


# 실행 중에 매크로 구조를 바꾸는 요청(실행 취소 스냅숏을 남기는 엔드포인트)은 잠금 목록에 있어야 한다.
_EDITS_ALLOWED_WHILE_RUNNING = {
    "/api/variables/add": "변수 값 고치기를 겸한다 - 실행 중 값 손보기는 정당한 쓰임(EDIT_LOCKED_PATHS 주석)",
    "/api/engine/stop": "■ 정지 - 좌표 잡기 중이면 ESC처럼 끝내며 모은 다중 클릭 좌표를 넣는다(r26). 잡기와 실행은 함께 일어나지 "
                        "않아 실행 중 편집이 아니고, 정지 자체는 실행 중에 막을 수 없다",
}


def test_매크로를_바꾸는_요청은_실행_중_편집_잠금_목록에_있다():
    import ast

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        src = handle.read()
    tree = ast.parse(src)
    from backend.server import EDIT_LOCKED_PATHS
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def calls(fn):
        return {ast.unparse(c.func).split(".")[-1] for c in ast.walk(fn) if isinstance(c, ast.Call)}
    edits = {"save_snapshot"}
    for _ in range(6):
        edits |= {name for name, fn in funcs.items() if calls(fn) & edits}
    loose = []
    for name, fn in funcs.items():
        for deco in fn.decorator_list:
            if isinstance(deco, ast.Call) and ast.unparse(deco.func) in ("app.post", "app.put", "app.delete"):
                path = deco.args[0].value
                if name in edits and path not in EDIT_LOCKED_PATHS and path not in _EDITS_ALLOWED_WHILE_RUNNING:
                    loose.append(path)
    assert not loose, "실행 중에도 매크로를 바꿀 수 있는 요청: " + ", ".join(loose)


# ---------------------------------------------------------------- 백업에는 이 PC에 묶인 것·로그인이 없다(라운드 11, 2026-11-05)
# 데이터 폴더 맨 위에 생기는 이름마다 백업에 넣는지 빼는지 정해 둔다. 새 이름이 생기면 이 시험이 실패하고, 넣을지
# (아래 표에 이유와 함께) 뺄지(data_backup.EXCLUDE_TOP) 정해야 지나간다 - 관리형 Edge 프로필이 그렇게 빠져 있었다.
_BACKED_UP_ON_PURPOSE = {
    "saves": "매크로와 앱·알림 설정(알림 비밀은 비움, 앱 창 전용 설정은 기본값으로)",
    "versions": "🕘 버전 기록", "backups": "업데이트 전 매크로 사본",
    "agent_workflows.json": "AI 작업 목록", "agent_recovery_recipes.json": "복구 방법",
    "prompt_schedules.json": "AI 이어가기 예약 - 꺼진 채로 넣는다", "headless_judge.json": "창 없이 묻기 - 꺼서 넣는다",
    "web_servers.json": "웹 서버 설정 - 꺼서 넣는다", "behavior_notices.json": "본 안내", "bundle_registry.json": "꾸러미 판",
    "judgment_history.json": "판단 기록", "run_journal.jsonl": "실행 일지", "workflow_verifications.json": "확인 기록",
    "ai_changes_unseen.json": "확인 안 한 AI 변경", "resume_point.json": "멈춘 자리(이어 하기)",
    "hybrid_traces": "AI 브라우저 작업 기록(값 원문 없음)", "trace_imports": "가져온 AI 기록", "computer_use": "AI 재생 기록",
    "ornel-mcp.json": "MCP 설정 안내(연결 이름만, 토큰 없음)",
}


def test_데이터_폴더의_이름마다_백업에_넣을지_정해_두었다():
    import ast

    from backend.data_backup import EXCLUDE_TOP

    roots = {"DATA_DIR", "data_dir", "self.data_dir", "os.path.abspath(data_dir)"}
    found = set()
    sources = list(_backend_files())
    for name in ("main_app.py", "macro_core.py"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as handle:
            sources.append((name, handle.read()))
    for rel, src in sources:
        for call in ast.walk(ast.parse(src)):
            if (isinstance(call, ast.Call) and ast.unparse(call.func) == "os.path.join" and len(call.args) >= 2
                    and ast.unparse(call.args[0]) in roots and isinstance(call.args[1], ast.Constant)
                    and isinstance(call.args[1].value, str)):
                found.add(call.args[1].value)
    undecided = sorted(n for n in found if n.lower() not in EXCLUDE_TOP and n not in _BACKED_UP_ON_PURPOSE)
    assert not undecided, "백업에 넣을지 정하지 않은 데이터 폴더 이름: " + ", ".join(undecided)
    assert "browser_profile" in EXCLUDE_TOP and "browser_profile" in found


def test_주소에는_그_기능의_함수가_붙어_있다():
    """2026-11-06 실물 확인: 도움 함수를 @app.post와 원래 함수 사이에 끼워 넣어, 🧹 정리 단추가 도움 함수만 불렀다.
    시험은 원래 함수를 직접 불러 통과했다. 주소에 붙은 함수 이름이 밑줄로 시작하면(도움 함수) 그 실수다."""
    import ast

    wrong = []
    for rel, src in _backend_files():
        for node in ast.walk(ast.parse(src)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith("_"):
                continue
            for dec in node.decorator_list:
                if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr in ("get", "post", "put", "delete", "patch", "websocket")):
                    wrong.append(f"{rel}:{node.lineno} {node.name}")
    assert not wrong, "주소에 도움 함수가 붙음: " + ", ".join(wrong)


# ---------------------------------------------------------------- 비밀번호는 변수를 거쳐 디스크에 남지 않는다(라운드 13, 2026-11-06)
# 변수는 💾 매크로 파일·자동 저장·멈춘 자리·화면의 변수 칸으로 나간다. 변수를 바꾸는 모든 길이 지나는 문
# (_mark_variable_changed - test_variable_change_marked가 빠진 길을 잡는다)이 가리고, 비밀번호를 펼치는 자리는 값을 적어 둔다.
def test_변수를_바꾸는_문은_이번_실행의_비밀번호를_가린다():
    import inspect

    from macro_core import MacroEngine
    assert "_mask_known_secrets" in inspect.getsource(MacroEngine._mark_variable_changed)
    assert "_resolved_secrets" in inspect.getsource(MacroEngine._expand_placeholders)
    mask = inspect.getsource(MacroEngine._mask_known_secrets)
    assert "run_secret_values" in mask and "_resolved_secrets" in mask


# 🔐 비밀값은 변수에 담을 수 없다(도움말 ⚙️ 설정 → 🔐 비밀번호·API 키 다루기, r26 2026-11-28). 통째 같은 값은 위 문이 가리지만,
# 펼친 비밀을 **손질해** 담는 길(잘라내기·대문자…)은 모양이 바뀌어 가려지지 않는다 - ✂️ 글자 손질이 그랬다. 그래서 변수에 넣는
# 엔진 함수가 비밀을 펼치면(allow_secrets=False 없이 _expand_placeholders) 거절 검사를 거치거나, 아래 표에 까닭이 있어야 한다.
_SECRET_EXPANDING_VARIABLE_SETTERS = {
    "_browser_control": "펼친 값은 웹 입력·주소에만 쓴다. 변수엔 페이지에서 읽은 값 - 되돌아온 비밀은 위 문이 가린다",
    "_process_control": "변수엔 있다/없다 숫자(1·0)만 넣는다",
    "_save_screenshot": "변수엔 저장한 파일 경로 - 펼친 값을 손질하지 않아 통째 같은 값은 위 문이 가린다",
    "_file_operation": "펼친 값은 경로에만 쓴다. 변수엔 파일 목록·내용 - 되돌아온 비밀은 위 문이 가린다",
}


def test_비밀을_펼쳐_변수에_넣는_엔진_함수는_거절하거나_까닭이_있다():
    import ast

    with open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    engine = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MacroEngine")
    loose, seen = [], set()
    for fn in engine.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        nodes = list(ast.walk(fn))
        sets_variable = any(isinstance(n, ast.Assign) and any(
            isinstance(t, ast.Subscript) and ast.unparse(t.value) == "self.variables" for t in n.targets) for n in nodes)
        expands_secret = any(isinstance(n, ast.Call) and ast.unparse(n.func) == "self._expand_placeholders"
                             and not any(k.arg == "allow_secrets" and ast.unparse(k.value) == "False" for k in n.keywords)
                             for n in nodes)
        if not (sets_variable and expands_secret):
            continue
        seen.add(fn.name)
        refuses = any(isinstance(n, ast.Call) and ast.unparse(n.func) == "self._refuses_secret_into_variable" for n in nodes)
        if not refuses and fn.name not in _SECRET_EXPANDING_VARIABLE_SETTERS:
            loose.append(f"{fn.name} {fn.lineno}행")
    assert not loose, "비밀을 펼쳐 변수에 넣는데 거절 검사도 까닭도 없는 곳: " + ", ".join(loose)
    assert set(_SECRET_EXPANDING_VARIABLE_SETTERS) <= seen, "표에 없어진 자리가 있다 - 표를 정리하세요"


# 🧮 AI 질문 상한(2026-11-24, tests/test_ai_call_cap.py): 실행 중 AI에게 판단을 내보내는 자리는 하나이고 그 앞에 관문이 있다.
def test_AI에게_판단을_내보내는_자리는_하나다():
    code = _code_only(open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read())
    sends = [m.start() for m in re.finditer(r"self\._publish_agent_checkpoint\((?!None)", code)]
    assert len(sends) == 1, "판단을 AI에게 내보내는 자리가 늘었다 - 🧮 상한 관문을 거치는지 보고 이 시험을 고치세요"
    gate = code.rfind("def _ask_judgment_executor", 0, sends[0])
    body = code[gate:sends[0]]
    assert "self._ai_call_allowed()" in body, "내보내기 전에 상한 관문을 거치지 않는다"
    for name in ("agent_checkpoint_callback(", "cli_judgment_callbacks["):
        assert name not in code, f"{name} 를 직접 부르는 길이 생겼다 - 상한 관문을 우회한다"


# ⏹ F10은 마우스·키보드를 쥔 것을 전부 멈춘다(2026-11-26, tests/test_ai_recording_user_stop.py). 예전엔 AI가 요청한
# 동작 녹화를 빠뜨려, 허락한 뒤로는 F8·F10·🛑 전부 끊기 어느 것으로도 끝낼 수 없었다.
# '실행 중'·'녹화 중' 판정이 보는 주인 이름을 모아, F10의 '멈출 것이 있나'도 그 이름을 보는지 맞댄다.
_F10_SEES_THROUGH = {
    "_ACTION_TEST_ACTIVE": "액션 시험은 사람 엔진의 is_running을 켜고 돈다(engine.test_run_action) - 그것으로 보인다",
}


def test_F10은_입력을_쥔_주인을_전부_본다():
    import ast

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    funcs = {fn.name: fn for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)}

    def owners(name):
        found = set()
        for node in ast.walk(funcs[name]):
            if isinstance(node, ast.Name) and node.id not in {"engine", "bool", "getattr", "str"}:
                found.add(node.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith(("is_", "_record")):
                found.add(node.value)
        return found - {"include_agent_authoring", "main_recording"}

    held = owners("_any_macro_running") | owners("_recording_active_or_starting")
    assert {"agent_runtime", "hybrid_sessions", "_agent_authoring_input_active", "is_recording"} <= held  # 모으기가 잡는지
    seen = owners("_something_to_stop")
    missing = sorted(held - seen - set(_F10_SEES_THROUGH))
    assert not missing, f"F10이 보지 않는 입력 주인: {missing} - _something_to_stop과 on_f10에 넣거나 표에 까닭을 적으세요"
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    f10 = src[src.index("    def on_f10():"):src.index("    def on_f9(by_extra=False):")]
    for stop in ("agent_runtime.stop_active()", "hybrid_sessions.stop_active()", '_end_agent_recording("F10")',
                 "engine.stop_macro()"):
        assert stop in f10, f"F10이 {stop} 를 부르지 않는다"


# ⏸ Pause도 입력을 쥔 주인을 본다(2026-11-26, tests/test_ai_recording_pause.py). 예전엔 Pause 키와 ⏸ 단추 주소가 같은
# 판단을 따로 적었고, 둘 다 AI가 요청한 녹화를 몰라 멈춘 줄 알고 친 것이 그대로 녹화됐다. 둘 다 한 길을 부르는지,
# 그 길이 F10과 같은 주인을 보는지(일시정지가 없는 것은 까닭을 적어) 맞댄다.
_PAUSE_SEES_THROUGH = {
    "_ACTION_TEST_ACTIVE": "액션 시험은 사람 엔진의 is_running으로 돈다 - engine.toggle_pause()가 본다",
    "is_running": "engine.toggle_pause()가 안에서 본다",
    "_record_starting": "녹화 준비(카운트다운) 중엔 멈출 기록이 아직 없다",
    "hybrid_sessions": "AI 브라우저 작업은 일시정지가 없다 - F10·■ 정지로 멈춘다",
}


def test_Pause는_한_길에서_입력을_쥔_주인을_본다():
    import ast

    path = os.path.join(ROOT, "backend", "server.py")
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    funcs = {fn.name: fn for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)}

    def owners(name):
        found = set()
        for node in ast.walk(funcs[name]):
            if isinstance(node, ast.Name):
                found.add(node.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith(("is_", "_record")):
                found.add(node.value)
        return found

    assert "_toggle_pause_for_owner" in funcs, "Pause의 한 길(_toggle_pause_for_owner)이 없다"
    held = (owners("_any_macro_running") | owners("_recording_active_or_starting")) - {
        "engine", "bool", "getattr", "str", "include_agent_authoring", "main_recording"}
    missing = sorted(held - owners("_toggle_pause_for_owner") - set(_PAUSE_SEES_THROUGH))
    assert not missing, f"Pause가 보지 않는 입력 주인: {missing} - _toggle_pause_for_owner에 넣거나 표에 까닭을 적으세요"

    # 누구를 멈출지 정하는 곳은 한 곳뿐: 다른 함수가 토글을 직접 부르면 그 길만 주인을 빠뜨린다.
    direct = sorted({fn.name for fn in funcs.values() for c in ast.walk(fn) if isinstance(c, ast.Call)
                     and ast.unparse(c.func).endswith(("engine.toggle_pause", "toggle_pause_active"))}
                    - {"_toggle_pause_for_owner"})
    assert not direct, f"Pause 토글을 직접 부르는 곳: {direct} - _toggle_pause_for_owner를 부르세요"
    for caller in ("on_pause_key", "toggle_pause_engine"):
        calls = {ast.unparse(c.func) for c in ast.walk(funcs[caller]) if isinstance(c, ast.Call)}
        assert "_toggle_pause_for_owner" in calls, f"{caller}가 한 길을 부르지 않는다"


# 💥 앱이 꺼져 끝나지 못한 실행은 다음에 켜면 알리고 일지에 '끝나지 못함'으로 남는다(2026-11-26, tests/test_copy_run_interrupted.py).
# 예전엔 ▶만 '시작했다'를 디스크에 적어, 🎹 단축키·⏰ 실행은 정전 때 흔적이 없고 Windows 종료 땐 '직접 정지'로 남았다.
# server.py가 엔진 사본 실행에 붙이는 시작 주체(initiator)마다 어느 기록에 남는지 적는다 - 새 주체가 생기면 실패한다.
_RUN_INITIATORS = {
    "hotkey": "사람 실행 일지 - 시작할 때 begin_copy",
    "schedule_resume": "사람 실행 일지 - 시작할 때 begin_copy",
    "write_trial": "허락 창의 시험 실행 - 결과는 확인 기록과 허락 창에만(사람 일지 아님)",
}


def test_엔진_사본_실행의_시작_주체마다_꺼짐_기록이_정해져_있다(monkeypatch, tmp_path):
    import ast
    import time

    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = {k.value.value for n in ast.walk(tree) if isinstance(n, ast.Call)
             for k in n.keywords if k.arg == "initiator" and isinstance(k.value, ast.Constant)}
    assert found == set(_RUN_INITIATORS), (f"시작 주체가 바뀌었다: 새로 {sorted(found - set(_RUN_INITIATORS))}, "
                                           f"사라짐 {sorted(set(_RUN_INITIATORS) - found)} - 꺼질 때 일지에 남는지 보고 표를 고치세요")
    import backend.server as server
    from backend.run_journal import RunJournal

    for name in ("broadcast_status", "broadcast_state_update", "_resume_yielded_watch", "_show_desktop_notification",
                 "_record_run_verification", "_settle_write_trial"):
        monkeypatch.setattr(server, name, lambda *a, **k: None)
    for initiator, why in _RUN_INITIATORS.items():
        journal = RunJournal(str(tmp_path / initiator))
        monkeypatch.setattr(server, "run_journal", journal)
        server._on_agent_lifecycle("started", {"initiator": initiator, "macro": "업무", "run_id": "r" + initiator,
                                               "status": "running", "mode": "live", "started_at": time.time()})
        marked = bool(journal.open_copies())
        assert marked == ("begin_copy" in why), f"{initiator}: 표는 '{why}'인데 시작 표시={marked}"


# 🚪 앱을 닫기 전에 묻는 것은 두 길(화면 안 대화상자 / 화면이 없을 때 기본 확인창)이 같다(2026-11-26, tests/test_close_while_busy.py).
# 예전엔 '실행 중'을 기본 확인창에만 넣어 평소(화면 연결)에는 실행 중에 ✕를 누르면 묻지 않고 닫혔다.
# closing_state가 돌려주는 칸마다 두 길이 모두 그 칸을 보는지 맞댄다 - 칸이 늘면 두 길에 함께 넣어야 지나간다.
def test_닫기_전에_묻는_두_길이_같은_칸을_본다():
    import ast

    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    funcs = {fn.name: fn for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)}
    returns = [n.value for n in ast.walk(funcs["closing_state"]) if isinstance(n, ast.Return)]
    assert len(returns) == 1 and isinstance(returns[0], ast.Dict)
    keys = {k.value for k in returns[0].keys}
    assert {"dirty", "relays", "running", "recording", "pending_record"} <= keys
    notice = ast.get_source_segment(src, funcs["closing_notice"])
    assert "closing_state(now)" in notice, "기본 확인창이 closing_state를 읽지 않는다 - 판단이 둘로 갈린다"
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    start = js.index("async confirmAppClose()")
    body = js[start:js.index("\n    }\n", start) if "\n    }\n" in js[start:] else js.index("\r\n    }\r\n", start)]
    for key in sorted(keys):
        assert f'state["{key}"]' in notice, f"기본 확인창이 {key} 를 묻지 않는다"
        assert f"st.{key}" in body, f"화면 안 대화상자가 {key} 를 묻지 않는다 - 그 경우 묻지 않고 닫힌다"


# 🔐 비밀값은 키보드로 맨 앞 창에 넣기 직전에 그 창을 본다(2026-11-30, tests/test_bound_input_guard.py). 묶지 않은 사이클은 맨 앞 창을
# 보지 않아, 메신저 대화창이 앞에 나와 있으면 비밀번호가 그 창에 붙여넣어졌다. 비밀을 펼쳐(secret_inputs=True) 맨 앞 창에 키보드로
# 보내는 엔진 함수는 _guard_secret_paste를 거쳐야 한다. 웹 입력값(_browser_control)·앱 요소 값 넣기(_ui_element_action)는 키보드가 아니라
# 그 페이지·그 칸에 직접 넣고, 프로그램 실행·명령은 창에 치지 않는다 - 키보드를 쓰지 않아 여기 걸리지 않는다.
_FOREGROUND_KEYBOARD = ("keyboard.press_and_release", "keyboard.write", "keyboard.press", "keyboard.send",
                        "pyautogui.write", "pyautogui.typewrite", "pyautogui.hotkey", "pyautogui.press")
_SECRET_KEYBOARD_SITES = {"_paste_text"}


def test_비밀을_맨_앞_창에_키보드로_넣는_엔진_함수는_창을_본다():
    import ast

    with open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    engine = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MacroEngine")
    found, loose = set(), []
    for fn in engine.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        nodes = list(ast.walk(fn))
        expands = any(isinstance(n, ast.Call) and ast.unparse(n.func) == "self._expand_placeholders"
                      and any(k.arg == "secret_inputs" and ast.unparse(k.value) == "True" for k in n.keywords)
                      for n in nodes)
        types = any(isinstance(n, ast.Attribute) and ast.unparse(n) in _FOREGROUND_KEYBOARD for n in nodes)
        if not (expands and types):
            continue
        found.add(fn.name)
        if not any(isinstance(n, ast.Call) and ast.unparse(n.func) == "self._guard_secret_paste" for n in nodes):
            loose.append(f"{fn.name} {fn.lineno}행")
    assert not loose, "비밀을 펼쳐 맨 앞 창에 키보드로 넣는데 창을 보지 않는 곳: " + ", ".join(loose)
    assert found == _SECRET_KEYBOARD_SITES, f"자리가 달라졌다 - 새 자리면 _guard_secret_paste를 거치게 하고 표를 고치세요: {found}"


# 엔진 밖에서 맨 앞 창에 Ctrl+V를 보내는 곳. {파일: (자리 수, 이유)}
_PASTE_OUTSIDE_ENGINE = {
    "backend/prompt_scheduler.py": (1, "예약 프롬프트 - 비밀을 펼치지 않고, 치기 직전·붙여넣은 뒤 맨 앞 창이 그 창인지 본다"),
}


def test_엔진_밖에서_붙여넣는_자리는_표에_있다():
    counts = {}
    for base, dirs, files in os.walk(ROOT):
        rel_base = os.path.relpath(base, ROOT).replace("\\", "/")
        if rel_base.split("/")[0] in ("tests", "_archive_dead_code", "experiments", ".claude", ".git", "battle_sandbox"):
            dirs[:] = []
            continue
        for name in files:
            if not name.endswith(".py"):
                continue
            rel = os.path.normpath(os.path.join(rel_base, name)).replace("\\", "/")
            if rel == "macro_core.py":
                continue
            code = _code_only(open(os.path.join(base, name), encoding="utf-8", errors="replace").read())
            n = len(re.findall(r"""["']ctrl\+v["']""", code))
            if n:
                counts[rel] = n
    expected = {path: n for path, (n, _why) in _PASTE_OUTSIDE_ENGINE.items()}
    assert counts == expected, f"엔진 밖 붙여넣기 자리가 달라졌다 - 비밀이 갈 수 있는지 보고 표를 고치세요: {counts}"
# AI가 길을 정한 뒤 되돌릴 수 없는 액션 앞에서 멈춘다(2026-12-12, tests/test_irreversible_guard.py).
# 두 쪽 모두 한 자리여야 빠지는 길이 없다: ① AI가 답을 정하는 곳(_request_judgment)이 표시를 남기고
# ② 액션의 실제 동작 함수는 관문(_guard_irreversible)을 지난 _execute_single_action 안에서만 불린다.
# 리허설(dry_run)은 실제로 하지 않으니 그 함수들은 표에 이유와 함께 둔다.
_ACTION_WORKERS = ("_run_command", "_file_operation", "_browser_control", "_window_control", "_process_control",
                   "_ui_element_action", "_launch_program", "_notify_action")
_ACTION_WORKER_CALLERS = {
    "_execute_single_action": "관문을 지난 뒤 액션 종류별로 부른다",
    "_dry_run_browser_step": "리허설 - dry_run이라 관문 대상이 아니다(읽기 단계만, '모두'로 둔 웹 리허설은 사용자가 고른 것)",
}


def test_AI가_답을_정하는_자리는_길을_정했다고_적는다():
    import ast
    tree = ast.parse(open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read())
    decided = {}
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for node in ast.walk(fn):
                if (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "result"
                        and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "decided"):
                    decided[fn.name] = decided.get(fn.name, 0) + 1
    assert decided == {"_request_judgment": 1, "_use_fixed_judgment": 1}, (
        f"판단을 '정함'으로 끝내는 자리가 달라졌다 - AI가 정한 것이면 self._ai_steered를 남기게 하고 표를 고치세요: {decided}")
    src = ast.get_source_segment(open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read(),
                                 next(f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "_request_judgment"))
    assert src.index("self._ai_steered =") < src.index('judgment.result("decided"')


def test_액션의_실제_동작은_되돌릴_수_없는_액션_관문을_지난다():
    import ast
    text = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
    tree = ast.parse(text)
    callers = {}
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in _ACTION_WORKERS and fn.name not in _ACTION_WORKERS:
                callers.setdefault(fn.name, set()).add(node.func.attr)
            # self._run_retrying(self._run_command, action)처럼 넘겨서 부르는 것도 센다
            if isinstance(node, ast.Call):
                for arg in node.args:
                    if isinstance(arg, ast.Attribute) and arg.attr in _ACTION_WORKERS and fn.name not in _ACTION_WORKERS:
                        callers.setdefault(fn.name, set()).add(arg.attr)
    unknown = sorted(set(callers) - set(_ACTION_WORKER_CALLERS))
    assert not unknown, f"액션 동작을 _execute_single_action 밖에서 부르는 곳: {unknown} - 관문을 거치게 하거나 표에 이유를 적으세요"
    run = next(f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name == "_execute_single_action")
    body = ast.get_source_segment(text, run)
    assert "self._guard_irreversible(action)" in body
    assert body.index("self._guard_irreversible(action)") < body.index("atype = action[\"type\"]"), "관문은 동작보다 먼저"
