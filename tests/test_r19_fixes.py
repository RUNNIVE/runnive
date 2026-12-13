# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 19차(2026-11-23) 서버 쪽 - 동료 매크로를 메모장 → 워드패드로 고치기(b).

- 🧪 검사가 프로그램을 이 PC에서 못 찾는 것(최신 Windows 11엔 워드패드가 없다)과, 기다릴 창과 뒤 사이클의 '창 안에서'가
  어긋난 것을 알린다(바꿨는데 '창 안에서: 메모장'이 남아 실행이 멈출 뻔했다).
- 🕘 버전 미리보기가 이름만 바꾼 액션을 '없어짐 + 되살아남'이 아니라 "이름 'A' → 'B' · 프로그램 …"으로 보인다.
PC에 무엇이 깔렸는지에 기대지 않게 shutil.which·winreg·os.path.exists를 바꿔 끼운다.
"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR", tempfile.mkdtemp(prefix="ornel_r19_"))
    import backend.server as srv
    return srv


def test_프로그램을_못_찾는지는_확실할_때만(monkeypatch):
    srv = _srv()
    import shutil
    known = {"notepad.exe"}
    monkeypatch.setattr(shutil, "which", lambda n: ("C:/W/" + n) if n.lower() in known else None)
    fake_reg = types.SimpleNamespace(HKEY_CURRENT_USER=1, HKEY_LOCAL_MACHINE=2)

    class _Key:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def open_key(hive, path):
        if path.lower().endswith("excel.exe"):
            return _Key()
        raise OSError("없음")
    fake_reg.OpenKey = open_key
    monkeypatch.setitem(sys.modules, "winreg", fake_reg)
    monkeypatch.setattr(srv.os.path, "exists", lambda p: "있는" in p)
    assert srv._launch_target_missing("notepad.exe") is False
    assert srv._launch_target_missing("notepad") is False          # .exe를 안 적어도 같다
    assert srv._launch_target_missing("excel.exe") is False        # PATH에 없어도 App Paths에 있으면 켜진다
    assert srv._launch_target_missing("write.exe") is True
    assert srv._launch_target_missing("C:/없는폴더/x.exe") is True
    assert srv._launch_target_missing("C:/있는폴더/x.exe") is False
    for unsure in ("https://example.com", "ms-settings:display", "report.xlsx", "${경로}", ""):
        assert srv._launch_target_missing(unsure) is False, unsure


def test_기다릴_창과_창_안에서가_어긋나면_검사가_알린다(monkeypatch):
    srv = _srv()
    monkeypatch.setattr(srv, "_launch_target_missing", lambda p: p == "write.exe")
    data = {
        "actions": {"l": {"id": "l", "type": "launch", "name": "워드패드 열기", "path": "write.exe", "wait_title": "워드패드"},
                    "p": {"id": "p", "type": "paste", "name": "출근 적기"}},
        "cycles": [{"name": "열기", "actions": [{"action_id": "l"}]},
                   {"name": "적기", "actions": [{"action_id": "p"}],
                    "window_binding": {"enabled": True, "title_pattern": "메모장"}}],
    }
    notes = srv._check_launch_notices(data)
    assert any("'write.exe'을(를) 이 PC에서 찾지 못했습니다" in n for n in notes), notes
    assert any("'워드패드' 창을 기다리는데" in n and "'메모장' 창 안에서" in n for n in notes), notes
    data["cycles"][1]["window_binding"]["title_pattern"] = "워드패드|WordPad"
    assert not any("창을 기다리는데" in n for n in srv._check_launch_notices(data))


def test_버전_미리보기는_이름만_바꾼_액션을_한_줄로(monkeypatch, tmp_path):
    srv = _srv()
    import json
    old = {"actions": {"a1": {"id": "a1", "type": "launch", "name": "메모장 열기", "path": "notepad.exe"}},
           "cycles": [{"name": "사이클 1", "actions": [{"action_id": "a1"}]}]}
    now = {"actions": {"a1": {"id": "a1", "type": "launch", "name": "워드패드 열기", "path": "write.exe"}},
           "cycles": [{"name": "사이클 1", "actions": [{"action_id": "a1"}]}]}
    monkeypatch.setattr(srv, "SAVES_DIR", str(tmp_path))
    (tmp_path / "출근기록.json").write_text(json.dumps(now, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(srv, "_saved_macro_filename", lambda n: n)
    monkeypatch.setattr(srv.workflow_versions, "read", lambda name, vid: json.dumps(old, ensure_ascii=False))
    res = srv.preview_macro_version("출근기록.json", "v1")
    text = "\n".join(res["lines"])
    assert "이름 '워드패드 열기' → '메모장 열기'" in text and "write.exe" in text and "notepad.exe" in text, text
    assert "없어짐" not in text and "되살아남" not in text, text
