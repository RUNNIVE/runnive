# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 안내의 '예제로 돌려 보기' - 앱에 든 안전한 예제를 저장 폴더에 놓고 연다.

지키는 것: 예제는 메모장 창에 묶여 있어 그 창이 없으면 멈춘다(다른 창에 입력하지 않는다) /
이미 같은 이름이 있으면 덮어쓰지 않는다 / 패키지에 함께 들어간다.
"""
import os
import tempfile

import script_format


def _example_path():
    import backend.server as srv
    return os.path.join(srv.EXAMPLES_DIR, srv.FIRST_EXAMPLE)


def test_예제는_메모장_창에_묶인_사이클에서만_입력한다():
    with open(_example_path(), encoding="utf-8") as handle:
        data = script_format.parse_script(handle.read(), assets_dir=None)
    typing = [c for c in data["cycles"] if any(
        data["actions"][s["action_id"]]["type"] == "paste" for s in c["actions"])]
    assert len(typing) == 1
    binding = typing[0]["window_binding"]
    # 한국어·영어 Windows 어느 쪽에서든 맞는 제목(3차 점검 F10)
    assert binding["enabled"] and binding["title_pattern"] == "메모장|Notepad" and binding["process_name"] == "notepad.exe"
    import window_utils
    assert window_utils.title_needles(binding["title_pattern"])[1:] == ["메모장", "notepad"]
    kinds = {a["type"] for a in data["actions"].values()}
    assert kinds <= {"launch", "window_ctl", "paste", "key_down"}   # 지우기·명령·저장 같은 것은 없다
    # 인사말은 새 탭에 쓴다 - Windows 11 메모장이 복원한 사용자의 메모에 끼어들지 않게
    keys = [data["actions"][s["action_id"]] for s in typing[0]["actions"]]
    order = [a["type"] for a in keys]
    assert order.index("key_down") < order.index("paste")
    # "ctrl+n"은 화면이 쓰는 모양(키 n + ctrl)으로 읽힌다(2026-11-11 - 스크립트 키 조합 나눠 읽기)
    key_act = [a for a in keys if a["type"] == "key_down"][0]
    assert (key_act["key"], key_act.get("modifiers")) == ("n", ["ctrl"])


def test_예제_열기는_저장_폴더에_놓고_열며_이미_있으면_덮어쓰지_않는다(monkeypatch):
    import backend.server as srv
    from macro_core import MacroEngine
    folder = tempfile.mkdtemp(prefix="ornel_example_")
    monkeypatch.setattr(srv, "SAVES_DIR", folder)
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "engine", MacroEngine())
    monkeypatch.setattr(srv, "add_recent_file", lambda _name: None)     # 사용자의 진짜 최근 목록을 건드리지 않게
    result = srv.open_first_example(None)
    assert result.get("status") == "loaded", result
    target = os.path.join(folder, srv.FIRST_EXAMPLE)
    assert os.path.isfile(target) and srv.engine.cycles[1]["window_binding"]["enabled"]
    with open(target, "a", encoding="utf-8") as handle:
        handle.write("\n# 사용자가 수정한 줄\n")
    srv.open_first_example(None)
    with open(target, encoding="utf-8") as handle:
        assert "사용자가 수정한 줄" in handle.read()


def test_손대지_않은_예전_예제는_새_문구로_바꾼다(monkeypatch):
    """예전 판 인사말은 'Ornel이 대신 입력했습니다'였다(2026-11-28 RUNNIVE로 바꿈). 저장 폴더에 예전 판이
    그대로 있으면 새 판으로 바꾸고, 한 글자라도 고친 것은 그대로 둔다."""
    import backend.server as srv
    from macro_core import MacroEngine
    with open(_example_path(), encoding="utf-8") as handle:
        new = handle.read()
    assert "RUNNIVE가 대신 입력했습니다" in new and "Ornel" not in new
    old = new.replace("# RUNNIVE 첫 예제", "# Ornel 첫 예제").replace("RUNNIVE가 대신", "Ornel이 대신").replace(
        "복사해 둔 글은 실행이 끝난 뒤 되돌리고, 이미지·파일은 되돌리지 않습니다.", "클립보드에 있던 내용은 이 인사말로 바뀝니다.")
    folder = tempfile.mkdtemp(prefix="ornel_example_")
    monkeypatch.setattr(srv, "SAVES_DIR", folder)
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "engine", MacroEngine())
    monkeypatch.setattr(srv, "add_recent_file", lambda _name: None)
    target = os.path.join(folder, srv.FIRST_EXAMPLE)
    with open(target, "w", encoding="utf-8", newline="\r\n") as handle:     # 줄바꿈이 달라도 같은 판으로 본다
        handle.write(old)
    assert srv._is_old_untouched_example(target)
    assert srv.open_first_example(None).get("status") == "loaded"
    with open(target, encoding="utf-8") as handle:
        assert "RUNNIVE가 대신 입력했습니다" in handle.read()
    with open(target, "w", encoding="utf-8") as handle:     # 사용자가 고친 예전 판은 건드리지 않는다
        handle.write(old.replace("이제 이 메모장은", "이제 메모장은"))
    srv.open_first_example(None)
    with open(target, encoding="utf-8") as handle:
        assert "Ornel이 대신" in handle.read()


def test_예제_폴더가_패키지에_들어간다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "Ornel.spec"), encoding="utf-8") as handle:
        assert "('examples', 'examples')" in handle.read()


def _parse(name):
    import backend.server as srv
    with open(os.path.join(srv.EXAMPLES_DIR, name), encoding="utf-8") as handle:
        return script_format.parse_script(handle.read(), assets_dir=None)


def test_영어_화면에서는_영어_예제를_연다(monkeypatch):
    """영어 화면의 첫 예제는 이름·액션·인사말이 영어인 따로 쓴 파일이다(2026-12-07, 출시_전_할일 §1-1 ④ - 번역기 말투 대신
    처음부터 영어로). 하는 일은 한국어 예제와 똑같아야 한다: 같은 액션 차례, 메모장 창에 묶임, 영어·한국어 Windows 둘 다."""
    import re
    import backend.server as srv
    from macro_core import MacroEngine
    ko, en = _parse(srv.FIRST_EXAMPLE), _parse(srv.FIRST_EXAMPLE_EN)

    def shape(data):
        return [((c.get("window_binding") or {}).get("enabled"), (c.get("window_binding") or {}).get("process_name"),
                 [(data["actions"][s["action_id"]]["type"], s.get("interval")) for s in c["actions"]]) for c in data["cycles"]]
    assert shape(en) == shape(ko)
    binding = en["cycles"][1]["window_binding"]
    assert set(binding["title_pattern"].split("|")) == {"Notepad", "메모장"}
    raw = open(os.path.join(srv.EXAMPLES_DIR, srv.FIRST_EXAMPLE_EN), encoding="utf-8").read()
    assert not re.search(r"[가-힣]", raw.replace("메모장", "")), "영어 예제에 한국어가 남았습니다(창 제목의 '메모장'만 됩니다)"

    folder = tempfile.mkdtemp(prefix="ornel_example_en_")
    monkeypatch.setattr(srv, "SAVES_DIR", folder)
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "engine", MacroEngine())
    monkeypatch.setattr(srv, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(srv, "_load_app_settings", lambda: {"ui_language": "en"})
    assert srv.open_first_example(None).get("status") == "loaded"
    assert os.listdir(folder) == [srv.FIRST_EXAMPLE_EN]
    monkeypatch.setattr(srv, "_load_app_settings", lambda: {"ui_language": "ko"})
    assert srv.first_example_name() == srv.FIRST_EXAMPLE
