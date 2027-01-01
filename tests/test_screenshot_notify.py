# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📸 화면 저장 · 🔔 알림 전송.

둘 다 **오래 걸리는 자동화**를 위한 것이다. 밤새 돌려놓고 아침에 확인할 때, 어디서
무엇을 했는지 남아 있어야 하고 끝났는지 알려줘야 한다.

알림은 원래도 있었지만 **보내는 시점을 시스템이 정했다**(트리거 발동·변수 정체·실패
요약). 여기 시험이 지키는 선은 두 가지다:
  - 리허설에서는 **저장하지도 보내지도 않는다** (진짜 메시지가 날아가면 안 된다)
  - `area=window`인데 연결된 창이 없으면 **화면 전체로 슬쩍 바꾸지 않는다**
    (엉뚱한 것을 찍은 그림은 증거로 쓸 수 없다)
"""
import os
import shutil
import tempfile

import script_format
from macro_core import MacroEngine


class _FakeImage:
    """진짜 화면을 찍지 않는다. 저장 요청만 받아 적는다."""

    def __init__(self, width=1920, height=1080):
        self.width = width
        self.height = height
        self.saved_to = None
        self.cropped = None

    def crop(self, box):
        child = _FakeImage(int(box[2] - box[0]), int(box[3] - box[1]))
        child.parent_box = box
        self.cropped = box
        return child

    def save(self, path):
        self.saved_to = path
        with open(path, "wb") as handle:
            handle.write(b"\x89PNG fake")


def _engine(**variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    engine.is_running = True
    return engine


def _with_fake_screen(engine, image=None):
    image = image or _FakeImage()
    engine._grab_screen = lambda: (image, 0, 0)
    return image


# ── 📸 화면 저장 ────────────────────────────────────────────────────────
def test_화면을_파일로_남긴다():
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    _with_fake_screen(engine)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "증거",
                                 "path": "${폴더}/캡처한것.png"})
        assert os.path.exists(os.path.join(folder, "캡처한것.png"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_경로의_시각_형식이_펼쳐진다():
    """증거로 남기는 그림은 매번 이름이 달라야 한다. 그러려고 시각 담기 액션을 따로
    두게 하면 액션 두 개짜리 일이 된다."""
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    _with_fake_screen(engine)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "증거",
                                 "path": "${폴더}/%Y년.png", "var_name": "캡처한경로"})
        saved = engine.variables["캡처한경로"]
        assert "%Y" not in saved, saved
        assert "년.png" in saved and os.path.exists(saved)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_확장자가_없으면_png가_붙는다():
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    _with_fake_screen(engine)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "증거",
                                 "path": "${폴더}/이름없음", "var_name": "경로"})
        assert engine.variables["경로"].endswith(".png")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_없는_폴더는_만들어_준다():
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    _with_fake_screen(engine)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "증거",
                                 "path": "${폴더}/새폴더/안쪽/a.png"})
        assert os.path.exists(os.path.join(folder, "새폴더", "안쪽", "a.png"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_담기는_경로는_시각이_펼쳐진_실제_경로다():
    """방금 만든 파일을 다음 액션에서 다루려면 실제 경로여야 한다."""
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    _with_fake_screen(engine)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "증거",
                                 "path": "${폴더}/a.png", "var_name": "경로"})
        assert engine.variables["경로"] == os.path.abspath(
            os.path.join(folder, "a.png"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_지정한_영역만_잘라_찍는다():
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    image = _with_fake_screen(engine)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "표만",
                                 "path": "${폴더}/표.png", "area": "region",
                                 "search_regions": [[100, 200, 800, 600]]})
        assert image.cropped == (100, 200, 800, 600), image.cropped
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_연결된_창이_없으면_화면_전체로_바꾸지_않는다():
    """엉뚱한 것을 찍은 그림은 증거로 쓸 수 없다. 조용히 다른 것을 찍으면
    나중에 그림을 보고도 왜 이상한지 모른다."""
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    _with_fake_screen(engine)
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    try:
        engine._save_screenshot({"type": "screenshot", "name": "창만",
                                 "path": "${폴더}/창.png", "area": "window"})
        assert not os.path.exists(os.path.join(folder, "창.png")), "다른 것을 캡처했다"
        assert any("연결된 창이 없습니다" in m for m in seen), seen
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_연결된_창이_있으면_그_창만_찍는다():
    folder = tempfile.mkdtemp()
    engine = _engine(폴더=folder)
    image = _with_fake_screen(engine)
    engine._current_bound_window_rect = (10, 20, 210, 320)
    try:
        engine._save_screenshot({"type": "screenshot", "name": "창만",
                                 "path": "${폴더}/창.png", "area": "window"})
        assert image.cropped == (10, 20, 210, 320), image.cropped
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_저장에_실패해도_매크로는_멈추지_않는다():
    engine = _engine()
    _with_fake_screen(engine)
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    engine._save_screenshot({"type": "screenshot", "name": "증거",
                             "path": "Z:\\없는드라이브\\a.png"})
    assert engine.is_running is True
    assert (engine.last_failure or {}).get("kind") == "screenshot_failed"


def test_리허설에서는_저장하지_않는다():
    engine = _engine()
    label = engine._describe_action_for_dry_run(
        {"type": "screenshot", "path": "C:\\a.png", "name": "증거"})
    assert "리허설에서는 저장하지 않습니다" in label, label


# ── 🔔 알림 전송 ──────────────────────────────────────────────────────
def test_원하는_문구로_보낸다():
    engine = _engine(개수=3.0)
    sent = []
    engine.notify_alert_callback = lambda msg, shot=None: sent.append((msg, shot))
    engine._notify_action({"type": "notify", "name": "완료",
                           "message": "보고서 ${개수}건 처리 완료"})
    assert sent == [("보고서 3건 처리 완료", False)], sent


def test_문구는_언제나_실행_로그에_남는다():
    """원격도 소리도 다 꺼도 이 액션이 아무 일도 안 하는 것처럼 보이면 안 된다."""
    engine = _engine()
    seen = []
    engine.update_status = seen.append
    engine._notify_action({"type": "notify", "message": "3단계 통과", "remote": False})
    assert any("3단계 통과" in m for m in seen), seen


def test_원격을_끄면_보내지_않는다():
    engine = _engine()
    sent = []
    engine.notify_alert_callback = lambda msg, shot=None: sent.append(msg)
    engine._notify_action({"type": "notify", "message": "기록만", "remote": False})
    assert sent == []


def test_화면_첨부는_그_액션에만_적용된다():
    """액션 하나 때문에 사용자의 알림 설정 기본값이 바뀌면 안 된다."""
    engine = _engine()
    sent = []
    engine.notify_alert_callback = lambda msg, shot=None: sent.append(shot)
    engine._notify_action({"type": "notify", "message": "a", "screenshot": True})
    engine._notify_action({"type": "notify", "message": "b", "screenshot": False})
    assert sent == [True, False], sent


def test_인자를_하나만_받는_옛_콜백과도_동작한다():
    """시험과 CLI가 그렇다. 여기서 터지면 알림이 통째로 안 나간다."""
    engine = _engine()
    sent = []
    engine.notify_alert_callback = lambda msg: sent.append(msg)
    engine._notify_action({"type": "notify", "message": "안녕", "screenshot": True})
    assert sent == ["안녕"]


def test_빈_문구는_보내지_않는다():
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    engine._notify_action({"type": "notify", "message": "   "})
    assert any("비어 있" in m for m in seen), seen


def test_리허설에서는_보내지_않는다():
    """확인만 해보려던 사용자에게 진짜 Discord 메시지가 날아가면 안 된다."""
    engine = _engine()
    label = engine._describe_action_for_dry_run(
        {"type": "notify", "message": "끝났습니다", "name": "완료알림"})
    assert "리허설에서는 전송하지 않습니다" in label, label


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
SRC = '''
cycle "긴작업":
    screenshot "증거" "C:\\\\기록\\\\%Y-%m-%d.png" into="캡처한경로"
    screenshot "표만" "C:\\\\기록\\\\표.png" area=region regions [(100,200,800,600)]
    notify "완료" "보고서 ${개수}건 완료" screenshot sound
    notify "기록만" "3단계 통과" remote=false

sequence:
    run cycle "긴작업"
'''


def _snapshot(data):
    return sorted(
        (a.get("name"), a.get("type"), a.get("path"), a.get("area"), a.get("var_name"),
         tuple(map(tuple, a.get("search_regions") or [])), a.get("message"),
         a.get("remote"), a.get("screenshot"), a.get("sound"))
        for a in data["actions"].values()
        if a.get("type") in ("screenshot", "notify"))


def test_스크립트로_읽힌다():
    data = script_format.parse_script(SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["증거"]["path"] == "C:\\기록\\%Y-%m-%d.png"
    assert acts["증거"]["var_name"] == "캡처한경로"
    assert acts["표만"]["area"] == "region"
    assert acts["표만"]["search_regions"] == [[100, 200, 800, 600]]
    assert acts["완료"]["message"] == "보고서 ${개수}건 완료"
    assert acts["완료"]["screenshot"] is True and acts["완료"]["sound"] is True
    assert acts["기록만"]["remote"] is False


def test_왕복해도_그대로다():
    first = script_format.parse_script(SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert "raw_action" not in text, "읽을 수 있는 문장 대신 base64로 나갔다"


def test_잘못_쓰면_무엇이_틀렸는지_알려준다():
    bad = [
        ('screenshot "a"', "screenshot"),
        ('screenshot "a" "x.png" area=이상함', "area"),
        ('screenshot "a" "x.png" area=region', "regions"),
        ('notify "a"', "notify"),
    ]
    for line, expected in bad:
        src = f'cycle "c":\n    {line}\n\nsequence:\n    run cycle "c"\n'
        try:
            script_format.parse_script(src, assets_dir=None)
            raise AssertionError(f"오류를 안 냈다: {line}")
        except script_format.ScriptParseError as exc:
            assert expected in str(exc), f"{line} -> {exc}"
