# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 화면 밖 창의 영어(2026-12-09, 출시_전_할일 §1-1).

파이썬이 직접 그리는 창(시작 화면·트레이·Windows 대화 상자·파일 고르기·녹화 안내·경로 편집 글·오류 보고 글)은
frontend/i18n.js가 닿지 않아, backend/native_text.py가 같은 사전(frontend/i18n/en_native.json)으로 옮긴다.

- 사전 JSON은 en*.js에서 만든다: 영어를 고쳤으면 `node tools/i18n/export_native.js .`
- 두 번역기는 같은 결과를 낸다(아래 견주기).
- 그런 창에 한국어 글을 새로 넣을 때는 tr()/_tr()로 감싼다 - 감싸지 않은 자리가 생기면 아래 자리 시험이 실패한다.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools', 'i18n'))
import pylits  # noqa: E402
from backend import native_text  # noqa: E402

HANGUL = native_text.HANGUL


def _translator():
    with open(os.path.join(ROOT, 'frontend', 'i18n', 'en_native.json'), encoding='utf-8') as handle:
        return native_text.Translator(json.load(handle))


@pytest.fixture
def english(monkeypatch):
    monkeypatch.setattr(native_text, 'lang', lambda: 'en')
    monkeypatch.setattr(native_text, '_translator', None)
    yield


def test_사전_JSON이_화면_사전과_같다():
    out = subprocess.run(['node', os.path.join(ROOT, 'tools', 'i18n', 'export_native.js'), ROOT, '--check'],
                         capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr


def test_파이썬_번역기는_화면_번역기와_같은_결과를_낸다():
    samples = []
    for entry in pylits.screen_literals(ROOT)[::7]:
        key = entry['key']
        if '{' in key:
            import re
            samples += [re.sub(r'\{\d+\}', s, key) for s in ('3', 'Name', '메모장')]
        else:
            samples += [key, '⚠️ ' + key, key + ': 오류 내용', key + ' ·']
    with open(os.path.join(ROOT, 'frontend', 'i18n', 'en_native.json'), encoding='utf-8') as handle:
        samples += list(json.load(handle)['text'])[::20]
    samples += ['1회 실행 · 대기 없음', '시작 실패 기록: C:/x.txt\n문의를 전송할 때 이 파일을 함께 전송해 주세요.']
    samples = list(dict.fromkeys(samples))
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'in.json')
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(samples, handle, ensure_ascii=False)
        out = subprocess.run(['node', os.path.join(ROOT, 'tools', 'i18n', 'translate_many.js'), ROOT, path],
                             capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr
    js = json.loads(out.stdout)
    tr = _translator()
    diff = [(s, a, tr.translate(s)) for s, a in zip(samples, js) if a != tr.translate(s)]
    assert not diff, f'{len(diff)}개가 다르게 이동함(앞 5개): {diff[:5]}'


# 화면 밖 창에 실제로 뜨는 글(자리마다 하나 이상). 영어 화면에서 한국어가 남으면 안 된다.
NATIVE_SAMPLES = [
    # splash.py
    'RUNNIVE를 시작하는 중', '자동화 엔진 준비 중', '화면 준비 중', 'RUNNIVE 시작 화면', '앱을 준비하고 있습니다',
    # main_app.py
    'RUNNIVE를 시작할 수 없습니다', 'RUNNIVE가 이미 실행 중입니다', 'RUNNIVE 안전 모드', 'RUNNIVE - 필요한 구성 요소 없음',
    '\n\n[예]를 누르면 파일이 있는 폴더를 엽니다.', '\n\n진단 파일이 있는 폴더를 여시겠습니까?',
    '\n\n시작 실패 기록: C:\\Users\\a\\AppData\\Local\\Ornel\\logs\\startup.txt\n문의를 전송할 때 이 파일을 함께 전송해 주세요.',
    'RUNNIVE를 시작하는 중 예상하지 못한 오류가 발생했습니다.\n\n시작 실패 기록: C:\\x.txt\n'
    '문의를 전송할 때 이 파일을 함께 전송해 주세요.\n\n[예]를 누르면 파일이 있는 폴더를 엽니다.',
    'RUNNIVE가 이미 켜져 있습니다. 작업 표시줄에서 열려 있는 창을 사용하세요.\n\n'
    '두 개를 동시에 켜면 두 창이 같은 매크로를 변경해 편집한 내용이 서로 덮어씁니다.',
    '8000번을 비롯해 사용할 수 있는 포트를 찾지 못했습니다.\n\nPC를 다시 시작한 뒤 열어 주세요.',
    '내부 서버가 시간 안에 준비되지 않았습니다.\n\n백신이나 방화벽이 RUNNIVE를 차단하고 있지 않은지 확인한 뒤 다시 실행해 주세요.\n'
    '다시 시작해도 실행되지 않으면 Ctrl 키를 누른 채 실행해 안전 모드로 시작하세요.\n\n기술 정보: OSError(10048)',
    # tray_icon.py · server.py 트레이
    'RUNNIVE 열기', 'RUNNIVE 종료', 'RUNNIVE - 백그라운드에서 켜져 있습니다',
    'RUNNIVE - AI가 켜 둔 채 백그라운드에서 대기하는 중(눌러서 열기)', 'RUNNIVE - 매크로 알림(눌러서 열기)',
    # 파일 고르기 창
    '프로그램 (*.exe;*.lnk;*.bat;*.cmd)', '모든 파일 (*.*)', 'HTML 파일 (*.html;*.htm)', 'ZIP 파일 (*.zip)',
    '텍스트 파일 (*.txt)', 'Markdown 문서 (*.md)', 'RUNNIVE 패키지 (*.ornel)',
    'RUNNIVE-실행로그-20261209-101500.txt', 'RUNNIVE-백업-20261209.zip',
    # 녹화 안내(엔진이 주는 글) · 경로 편집
    '🔴 실시간 녹화 중 (종료하려면 F8 키를 누르세요)', '시작', '끝', '전체 이동',
    # 떠 있는 창 제목
    'RUNNIVE 실행 상태', 'RUNNIVE 승인 요청',
    # crash_log.py 오류 보고
    'RUNNIVE 1.0.3 오류 보고', 'RUNNIVE (개발판) 오류 보고', '지난번 실행이 제대로 닫히지 않았습니다:',
    ' (네이티브 충돌 기록 있음)', '최근 오류:', '최근 오류 기록은 없습니다.', '무엇을 하던 중이었는지 한두 줄 입력해 주세요:',
]


def test_화면_밖_창의_글은_영어_화면에서_모두_영어다(english):
    left = [(s, native_text.tr(s)) for s in NATIVE_SAMPLES if HANGUL.search(native_text.tr(s))]
    assert not left, f'영어가 없는 화면 밖 창 글 {len(left)}개 - frontend/i18n/en.js 끝에 추가하고 export_native.js:\n' + \
        '\n'.join(repr(s) for s, _ in left)


def test_녹화_안내와_실행중_안내도_옮겨진다(english):
    import macro_core
    prompts = [macro_core.MacroEngine.RECORDING_PROMPT, macro_core.MacroEngine.RECORDING_PAUSED_PROMPT]
    for text in prompts:
        assert not HANGUL.search(native_text.tr(text)), text


def test_떠_있는_창의_영어_제목으로도_자기_창을_찾는다(english):
    import window_utils
    for title in ('RUNNIVE 실행 상태', 'RUNNIVE 승인 요청'):
        assert title in window_utils.OWN_FLOATING_TITLES
        assert native_text.tr(title) in window_utils.OWN_FLOATING_TITLES, native_text.tr(title)


def test_한국어_화면이면_그대로이고_앞뒤_빈_줄은_살린다(monkeypatch, english):
    assert native_text.tr('\n\n[예]를 누르면 파일이 있는 폴더를 엽니다.').startswith('\n\nPress')
    assert native_text.tr('사전에 없는 사용자 이름') == '사전에 없는 사용자 이름'
    assert native_text.tr(None) is None
    monkeypatch.setattr(native_text, 'lang', lambda: 'ko')
    assert native_text.tr('RUNNIVE 열기') == 'RUNNIVE 열기'


def test_언어는_앱_설정을_따르고_자동은_아직_한국어다(tmp_path, monkeypatch):
    monkeypatch.setenv('ORNEL_DATA_DIR', str(tmp_path))
    saves = tmp_path / 'saves'
    saves.mkdir()
    assert native_text.lang() == 'ko'                          # 설정 파일 없음
    (saves / 'app_settings.json').write_text('{"ui_language": "en"}', encoding='utf-8')
    assert native_text.lang() == 'en'
    (saves / 'app_settings.json').write_text('{"ui_language": "auto", "x": 1}', encoding='utf-8')
    assert native_text.lang() == ('en' if native_text.ui_language.AUTO_ENGLISH_READY else 'ko')
    (saves / 'app_settings.json').write_text('{깨진', encoding='utf-8')
    assert native_text.lang() == 'ko'


# ── 자리 시험: 화면 밖 창에 글을 넣는 함수에 한국어를 그대로 주면 실패한다 ──
# 창을 만드는 함수 이름 → 글이 들어가는 인자(위치 번호·이름). 새 종류의 창을 만들면 여기에 더한다.
SINKS = {
    'MessageBoxW': {1, 2, 'lpText', 'lpCaption'},
    'askyesno': {0, 1, 'title', 'message'}, 'showerror': {0, 1, 'title', 'message'},
    'showinfo': {0, 1, 'title', 'message'}, 'showwarning': {0, 1, 'title', 'message'},
    'askokcancel': {0, 1, 'title', 'message'},
    'create_window': {0, 'title'},
    'AppendMenuW': {3},
    'create_text': {'text'},
    'title': {0},
    'create_file_dialog': {'file_types', 'save_filename'},
    'set_prompt': {0}, 'update_prompt': {0},
}
WRAPPERS = {'tr', '_tr', 'tr_types'}
# 일부러 옮기지 않는 자리(까닭과 함께)
KEEP_KOREAN = {
    # 기존 매크로가 창 제목으로 이 창을 찾는다(CLAUDE.md) - 바꾸면 매크로가 깨진다.
    ('backend/app_browser_window.py', 'Ornel 앱 브라우저'),
}
SKIP_DIRS = {'tests', 'tools', 'experiments', '_archive_dead_code', 'website', 'node_modules', '.git', 'build', 'dist'}


def _has_hangul_literal(node):
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and pylits._call_name(sub.func).split('.')[-1] in WRAPPERS:
            return None
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and HANGUL.search(sub.value):
            return sub.value
    return None


def _wrapped(node):
    return isinstance(node, ast.Call) and pylits._call_name(node.func).split('.')[-1] in WRAPPERS


def _raw_sites():
    found = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith('.')]
        for name in filenames:
            if not name.endswith('.py'):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, ROOT).replace(os.sep, '/')
            with open(path, encoding='utf-8') as handle:
                try:
                    tree = ast.parse(handle.read())
                except SyntaxError:
                    continue
            for call in ast.walk(tree):
                if not isinstance(call, ast.Call):
                    continue
                sink = pylits._call_name(call.func).split('.')[-1]
                if sink not in SINKS:
                    continue
                args = [(i, a) for i, a in enumerate(call.args)] + [(k.arg, k.value) for k in call.keywords]
                for slot, value in args:
                    if slot not in SINKS[sink] or _wrapped(value):
                        continue
                    text = _has_hangul_literal(value)
                    if text and (rel, text) not in KEEP_KOREAN:
                        found.append(f'{rel}:{call.lineno} {sink}({slot}) {text[:50]!r}')
    return found


def test_화면_밖_창에_넣는_한국어는_모두_번역을_지난다():
    found = _raw_sites()
    assert not found, ('화면 밖 창에 한국어를 그대로 추가하는 위치 - tr()로 감싸세요(backend/native_text.py):\n'
                       + '\n'.join(found))


def test_자리_시험은_감싸지_않은_글을_잡는다():
    src = ('def f(c, root, user32):\n'
           '    c.create_text(1, 2, text="시작")\n'
           '    root.title(tr("RUNNIVE 시작 화면"))\n'
           '    user32.MessageBoxW(0, f"{x} 오류", "제목", 0)\n')
    tree = ast.parse(src)
    hits = []
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and pylits._call_name(call.func).split('.')[-1] in SINKS:
            sink = pylits._call_name(call.func).split('.')[-1]
            for slot, value in [(i, a) for i, a in enumerate(call.args)] + [(k.arg, k.value) for k in call.keywords]:
                if slot in SINKS[sink] and not _wrapped(value) and _has_hangul_literal(value):
                    hits.append((sink, slot))
    assert hits == [('create_text', 'text'), ('MessageBoxW', 1), ('MessageBoxW', 2)]


# ── 밖으로 나가는 글: 원격 알림(디스코드·텔레그램)과 실패 분석 파일(2026-12-10) ──

def test_원격_알림은_RUNNIVE_글만_옮기고_사용자_문구는_그대로_보낸다(monkeypatch, english):
    import backend.server as server
    sent = []
    monkeypatch.setattr(server.notifier, 'send_all_configured_alerts',
                        lambda config, message, on_results=None: sent.append(message) or True)
    monkeypatch.setattr(server, '_load_notify_config', lambda: {})
    server._send_notify_alert("⚠️ '인사' 실행이 실패로 정지했습니다 (시작 후 2분)\n액션: 클릭\n이유: x", kind="실패 알림")
    server._send_notify_alert('작업 완료', include_screenshot=False, user_text=True)
    assert not HANGUL.search(sent[0].replace('인사', '')), sent[0]
    assert sent[1] == '작업 완료'


def test_알림_액션의_문구는_사용자_글로_표시되어_간다():
    import macro_core
    engine = macro_core.MacroEngine()
    calls = []
    engine.notify_alert_callback = lambda msg, shot=None, user_text=False: calls.append((msg, user_text))
    engine._notify_action({"type": "notify", "name": "끝", "message": "다 됐습니다", "remote": True})
    engine._send_remote_alert("🚨 트리거 발동: 조건")
    assert calls == [('다 됐습니다', True), ('🚨 트리거 발동: 조건', False)]


def test_텔레그램_질문의_머리와_버튼은_옮기고_질문은_그대로다(english):
    from backend import remote_answer
    options, _ = remote_answer.answer_options({"output": {"type": "boolean"}})
    assert [label for _v, label in options] == ['Yes', 'No']
    assert not HANGUL.search(native_text.tr('❓ RUNNIVE의 질문 — 판단'))
    for text in ('⏹ 실행 정지', '⏹ 텔레그램에서 실행을 정지했습니다.', '모르겠음 (판단 못 함)', '아래 버튼으로 답하세요.',
                 '이 질문은 끝났습니다(앱에서 답했거나 실행이 정지했습니다).', '답을 전송했습니다.', '정지를 요청했습니다.',
                 "✅ '판단 못 함'(으)로 답했습니다.", '🧪 RUNNIVE 알림 테스트 메시지입니다.'):
        assert not HANGUL.search(native_text.tr(text)), text


def _failure_payload(name='인사 매크로', action='저장 누르기'):
    import time
    now = time.time()
    return {
        "failure": {"macro_name": name, "action_index": 0, "action_name": action, "cycle_name": "Main",
                    "outcome": "매크로 정지", "elapsed_seconds": 3.0, "at": now, "run_initiator": "사용자",
                    "why": "저장된 대상을 현재 화면에서 찾지 못했습니다.", "detail": {"대기한 시간": "3초", "원인": "시간 초과"}},
        "files": {"screenshot": "screenshot.png", "targets": ["target_1.png"]},
        "environment": {"ornel_build": "r12"},
        "recent_steps": [{"time": now, "message": "매크로 정지", "count": 1}],
        "macro_summary": {"action_count": 1, "cycle_count": 1, "condition_count": 0},
        "repairs": [{"state": "applied", "at": now, "mode": "screen", "target": action, "rehearsal": True}],
    }


def test_실패_분석_파일은_영어_화면에서_사용자_이름만_한국어로_남는다(english):
    import re
    from backend import failure_package
    html = failure_package._render_report(_failure_payload())
    text = re.sub(r'<[^>]+>', '\n', re.sub(r'<style>.*?</style>', '', html, flags=re.S))
    left = [line for line in text.splitlines()
            if HANGUL.search(line.replace('인사 매크로', '').replace('저장 누르기', ''))]
    assert not left, left
    assert '<html lang="en">' in html
    assert native_text.tr(failure_package.REPORT_NAME) == 'Failure report.html'


def test_실패_분석_파일은_만든_때의_이름으로_다시_쓴다(tmp_path, english):
    from backend import failure_package
    assert failure_package.report_path(str(tmp_path)).endswith('Failure report.html')
    (tmp_path / failure_package.REPORT_NAME).write_text('x', encoding='utf-8')   # 한국어 화면 때 만든 것
    assert failure_package.report_path(str(tmp_path)).endswith(failure_package.REPORT_NAME)


def test_텔레그램으로_보내는_글은_모두_번역을_지난다():
    """remote_answer.py에서 텔레그램 API(self.call)로 넘기는 한국어 글은 tr()을 지나야 한다(질문 본문은 사용자 글이라 변수로 온다)."""
    path = os.path.join(ROOT, 'backend', 'remote_answer.py')
    with open(path, encoding='utf-8') as handle:
        tree = ast.parse(handle.read())
    found = []
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and pylits._call_name(call.func).endswith('.call'):
            for arg in list(call.args) + [k.value for k in call.keywords]:
                text = _has_hangul_literal(arg)
                if text:
                    found.append(f'{call.lineno}: {text!r}')
    assert not found, found
