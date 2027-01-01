# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 창에서 '내려받기' 버튼이 실제로 파일을 남기는가 (2026-11-05 실측 결함).

앱 창(pywebview)은 <a download>를 조용히 취소하고(ALLOW_DOWNLOADS 기본값 꺼짐), 새 창(window.open)은 기본
브라우저로 내보내는데 그 브라우저에는 세션 비밀값이 없어 /api/가 403이다. 그래서 📦 내보내기·진단 ZIP은
"내려받았습니다"라고만 하고 파일이 없었고, 📄 문법 가이드는 브라우저에 오류 글만 보였다.
이제 앱 창에서는 서버가 저장 창(_pick_path)으로 직접 쓴다. 새 내려받기 자리가 그 길을 거치지 않으면 실패한다.
"""
import os
import re
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _server():
    import backend.server as srv
    return srv


def _main_js():
    with open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8") as handle:
        return handle.read()


def test_화면의_내려받기는_저장창_길_하나만_거친다():
    js = _main_js()
    start = js.index("async _saveServerFile(")
    end = js.index("\n    async ", start + 10)
    helper = js[start:end]
    downloads = [m.start() for m in re.finditer(r"\.download\s*=", js)]
    assert downloads, "내려받기 위치를 찾지 못했다 - 시험을 수정할 것"
    outside = [pos for pos in downloads if not (start <= pos < end)]
    assert not outside, "_saveServerFile 밖에서 <a download>를 사용한다 - 앱 창은 이것을 알림 없이 취소한다"
    assert "save_dialog=true" in helper
    # 앱 창의 새 창은 기본 브라우저로 나가 세션 비밀값 없이 /api/를 부른다(403).
    assert not re.search(r"window\.open\([^)]*baseUrl", js), "새 창으로 /api/ 주소를 연다 - 브라우저에선 403이다"
    for call in ("'diagnostics/download'", "'bundle/export'", "'script/guide/save'"):
        assert f"_saveServerFile({call}" in js, f"{call}가 저장 창 길을 거치지 않는다"


def test_저장창으로_고른_곳에_파일을_쓰고_확장자를_붙인다(monkeypatch):
    srv = _server()
    folder = tempfile.mkdtemp()
    target = os.path.join(folder, "내 패키지")
    monkeypatch.setattr(srv, "_pick_path", lambda kind, **options: target)
    result = srv._save_bytes_via_dialog(b"abc", "작업.ornel", ("Ornel 패키지 (*.ornel)",))
    assert result["status"] == "saved"
    assert result["path"].endswith(".ornel")
    with open(result["path"], "rb") as handle:
        assert handle.read() == b"abc"


def test_저장창을_취소하거나_못_띄우면_그대로_알린다(monkeypatch):
    srv = _server()
    monkeypatch.setattr(srv, "_pick_path", lambda kind, **options: None)
    assert srv._save_bytes_via_dialog(b"x", "a.zip", ())["status"] == "cancelled"

    def no_window(kind, **options):
        raise RuntimeError("창 없음")
    monkeypatch.setattr(srv, "_pick_path", no_window)
    result = srv._save_bytes_via_dialog(b"x", "a.zip", ())
    # 화면은 이 code를 보고서만 브라우저 내려받기(개발 미리보기)로 넘어간다.
    assert result["status"] == "error" and result["code"] == "dialog_failed"


def test_문법_가이드도_저장창으로_저장한다(monkeypatch):
    srv = _server()
    folder = tempfile.mkdtemp()
    monkeypatch.setattr(srv, "_pick_path", lambda kind, **options: os.path.join(folder, "guide.md"))
    result = srv.save_script_guide(save_dialog=True)
    assert result["status"] == "saved"
    with open(result["path"], "rb") as saved, open(srv.SCRIPT_FORMAT_MD_PATH, "rb") as original:
        assert saved.read() == original.read()
