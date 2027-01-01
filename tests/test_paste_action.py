# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📋 텍스트 붙여넣기.

**키보드 액션과 따로 있는 이유**: 키보드 액션은 키 하나(또는 조합)를 누르는 것이지
글자를 치는 것이 아니다. 특히 **한글은 키 전송으로 입력되지 않는다** - 입력기(IME)를
거쳐야 해서 'ㅇ','ㅏ','ㄴ'을 순서대로 눌러도 대상 프로그램에 '안'이 만들어지지 않는다.
클립보드에 넣고 Ctrl+V를 보내는 것이 확실한 길이다.

엔진(_paste_text)과 스크립트 문법(paste)에는 원래 있었는데 화면에서 만들 길이 없었다.
그래서 스크립트 모드를 안 쓰는 사용자는 매크로가 글자를 넣게 만들 수 없었다.
"""
import os
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

import macro_core
import script_format
from macro_core import MacroEngine


class _FakeKeyboard:
    def __init__(self):
        self.sent = []

    def press_and_release(self, combo):
        self.sent.append(combo)


def _run(action):
    """실제 클립보드나 키보드를 건드리지 않고 붙여넣기 액션을 돌린다."""
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *a, **k: None
    clipboard = []
    engine._set_clipboard_text = lambda text, **_k: clipboard.append(text)
    fake_kb = _FakeKeyboard()
    saved = macro_core.keyboard
    macro_core.keyboard = fake_kb
    try:
        engine._execute_single_action(dict(action, type="paste", loop_mode="once"))
    finally:
        macro_core.keyboard = saved
    return clipboard, fake_kb.sent, notices


def test_적어둔_글자를_클립보드에_넣고_붙여넣는다():
    clip, keys, notices = _run({"source": "text", "text": "안녕하세요"})
    assert clip == ["안녕하세요"], clip
    assert keys == ["ctrl+v"], keys
    assert any("붙여넣었습니다" in n for n in notices), notices


def test_한글과_여러_줄이_그대로_들어간다():
    """이 액션이 존재하는 이유 그 자체다."""
    text = "안녕하세요\n두 번째 줄\t탭도"
    clip, _keys, _ = _run({"source": "text", "text": text})
    assert clip == [text], clip


def test_알림_조사가_맞다():
    """'텍스트을'이 아니라 '텍스트를'이어야 한다."""
    _clip, _keys, notices = _run({"source": "text", "text": "x"})
    said = " ".join(notices)
    assert "텍스트를 붙여넣었습니다" in said, said
    assert "텍스트을" not in said, said


def test_파일_내용을_읽어_붙여넣는다():
    import io as _io
    folder = tempfile.mkdtemp(prefix="ornel_paste_")
    path = os.path.join(folder, "내용.txt")
    _io.open(path, "w", encoding="cp949").write("옛날 방식으로 저장된 한글")
    clip, keys, notices = _run({"source": "file", "path": path, "encoding": "cp949"})
    assert clip == ["옛날 방식으로 저장된 한글"], clip
    assert keys == ["ctrl+v"], keys
    assert any("파일 내용을 붙여넣었습니다" in n for n in notices), notices


def test_없는_파일이면_붙여넣은_척하지_않는다():
    """읽지 못한 내용을 붙여넣었다고 하면 사용자가 원인을 못 찾는다."""
    engine = MacroEngine(update_status_callback=lambda m: None)
    try:
        engine._paste_text({"source": "file", "path": r"C:\없는폴더\없는파일.txt"}, None)
    except OSError:
        return
    raise AssertionError("없는 파일인데 알림 없이 넘어갔다")


def test_모르는_원본은_거절한다():
    engine = MacroEngine(update_status_callback=lambda m: None)
    try:
        engine._paste_text({"source": "텔레파시"}, None)
    except ValueError as exc:
        assert "텔레파시" in str(exc), exc
        return
    raise AssertionError("알 수 없는 원본을 받았다")


def test_스크립트로_저장했다_열어도_그대로다():
    for action in ({"type": "paste", "source": "text", "text": "안녕하세요"},
                   {"type": "paste", "source": "file", "path": r"C:\a\b.txt",
                    "encoding": "cp949"}):
        line = script_format._format_action_line("붙여넣기", dict(action, coords=[]))

        class _Node:
            text = line
            line_no = 1
            children = []
        name, back = script_format._parse_paste(_Node())
        assert name == "붙여넣기", name
        for key, value in action.items():
            if key == "type":
                continue
            assert back.get(key) == value, (line, key, back.get(key), value)


# ── 화면에서 만들 수 있는가 (이게 없어서 이 기능이 안 보였다) ──────────────

def _read(path):
    import io as _io
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return _io.open(os.path.join(root, path), encoding="utf-8").read()


def test_서버에_만드는_길이_있다():
    server = _read("backend/server.py")
    assert '@app.post("/api/action/create_paste")' in server, "붙여넣기 액션을 만들 API가 없습니다."
    assert '"/api/action/create_paste",' in server, \
        "실행 중 편집 잠금 목록에 없습니다 - 매크로 실행 중에 액션이 끼어들 수 있습니다."


def test_수정한_값이_버려지지_않는다():
    """text/path/encoding이 요청 모델에만 있고 적용부가 없으면 조용히 버려진다.
    실제로 launch의 path와 args가 그 상태였다."""
    server = _read("backend/server.py")
    for field in ("text", "path", "args", "encoding"):
        assert f'req.{field} is not None' in server, f"수정 요청의 {field}가 적용되지 않습니다."


def test_화면에_버튼과_모달이_있다():
    html = _read("frontend/index.html")
    js = _read("frontend/main.js")
    assert 'id="paste-modal"' in html, "붙여넣기 모달이 없습니다."
    assert 'api.openPasteModal()' in html, "홈 탭에 붙여넣기 버튼이 없습니다."
    assert 'async savePaste()' in js and 'openPasteModal(aid = null)' in js
    # 만들기만 되고 수정이 안 되면 이름 하나 고치려고 지웠다 다시 만들어야 한다.
    assert "action.type === 'paste'" in js, "액션 카드의 수정이 붙여넣기 모달을 열지 않습니다."
    assert "_pasteEditingId" in js, "수정 모드가 없습니다."
    # 목록에서 무엇을 붙여넣는 액션인지 보여야 한다.
    assert "typeLabel = '📋 텍스트 붙여넣기'" in js, "액션 카드에 붙여넣기 요약이 없습니다."


def test_도움말이_한글_이야기를_한다():
    """이 기능을 찾는 사람은 '한글이 안 쳐진다'로 막혀 있는 사람이다."""
    html = _read("frontend/index.html")
    start = html.index('id="help-tab"')
    help_html = html[start:]
    # 주제 제목(h4)을 기준으로 본다 - 다른 주제가 이름을 스치듯 언급한 곳을 잡으면 안 된다.
    heading = '<span class="ui-icon ui-icon-paste" aria-hidden="true"></span> 텍스트 붙여넣기</h4>'
    assert heading in help_html, "도움말에 붙여넣기 설명이 없습니다."
    assert "한글" in help_html[help_html.index(heading):][:2000], \
        "왜 키보드 액션으로는 한글이 안 되는지 설명이 없습니다."


def test_클립보드에_넣다가_잠깐_실패해도_다시_해서_매크로를_멈추지_않는다(monkeypatch):
    """PC가 바쁠 때 클립보드를 지켜보는 다른 프로그램과 겹치면 넣는 도중 WinError 1418이 난다.
    예전에는 그 한 번으로 매크로 전체가 '오류로 정지'했다(실측)."""
    calls = []

    def flaky(text, *_flags):
        calls.append(text)
        if len(calls) < 3:
            raise OSError(1418, "스레드에 열려 있는 클립보드가 없습니다.")

    monkeypatch.setattr(MacroEngine, "_set_clipboard_text_once", staticmethod(flaky))
    monkeypatch.setattr(macro_core.time, "sleep", lambda _s: None)
    MacroEngine._set_clipboard_text("안녕")
    assert calls == ["안녕"] * 3, calls


def test_클립보드가_계속_안_되면_숨기지_않고_알린다(monkeypatch):
    """다시 해도 끝내 안 되면 조용히 넘어가지 않는다 - 빈 붙여넣기를 성공처럼 보이게 하면 더 나쁘다."""
    def always(_text, *_flags):
        raise OSError(1418, "스레드에 열려 있는 클립보드가 없습니다.")

    monkeypatch.setattr(MacroEngine, "_set_clipboard_text_once", staticmethod(always))
    monkeypatch.setattr(macro_core.time, "sleep", lambda _s: None)
    try:
        MacroEngine._set_clipboard_text("안녕")
    except OSError:
        return
    raise AssertionError("종료해 실패했는데 오류를 알리지 않았습니다")
