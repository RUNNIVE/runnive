# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""더 새로운 Ornel이 저장한 파일을 열면 알린다 (3차 점검 A11).

형식 번호(schema_version)는 칸을 더할 때 올리지 않아 왔다. 그래서 새 앱이 저장한 파일을 옛 앱이 열면 경고 없이
열리고, 다시 저장하면 새 설정이 말없이 사라졌다. 지키는 것:
  - 저장 파일에 칸 개정 번호(format_revision)가 들어간다 - 그래도 저장 직후 '바뀜'이 되지 않는다
  - 번호가 이 앱보다 크면 열 때 알리고, 모르는 칸 이름을 보탠다
  - 번호가 없거나 같으면 칸 이름만으로 경고하지 않는다(거짓 경보 없음)
  - 아는 칸 목록이 바뀌면 번호를 올리라고 이 시험이 알려 준다
"""
import hashlib
import json
import os
import tempfile

import macro_core
from macro_core import FORMAT_REVISION, MacroEngine

# 개정 번호마다 그때의 아는 칸 목록 지문. 목록을 바꿨다면 FORMAT_REVISION을 1 올리고 새 지문을 여기 더하세요.
FIELD_FINGERPRINTS = {1: "402a8a409ec5191f", 2: "02d25a6b72443ab5"}  # 2: 녹화의 caps_lock(2026-12-26, 시험판을 공개한 뒤라 올림)
#  # 출시 전이라 1에 더한다(AI에게 일 시키기 ai_task·allow_edits 2026-12-15, 파일 속 글자 바꾸기 replace_all 2026-12-15, 되돌릴 수 없는 액션 irreversible 2026-12-12, 녹화 클릭 그림 click_snap_slots·녹화 키 recorded_key_input 2026-12-05, 실행 순서 after_loop_wait 2026-11-22, 알림 desktop·조건 search_window 2026-11-22, 시간 조건 요일 weekdays 2026-11-22, 프로그램 실행 wait_window·wait_title 2026-11-14, 조건 분기 check_once 2026-11-08, text_match 2026-10-24, 4차 C·D 칸들·B6 takeover_pause·A9 wait_download·자판 ID·D1 yield_to_others·E4 quota_wait 2026-10-25, 🧩 ui_element 2026-11-16)


def test_아는_칸_목록이_바뀌면_개정_번호를_올린다():
    from script_known_fields import KNOWN_FIELDS
    now = hashlib.sha256(" ".join(sorted(KNOWN_FIELDS)).encode()).hexdigest()[:16]
    assert FIELD_FINGERPRINTS.get(FORMAT_REVISION) == now, (
        f"script_known_fields.py가 변경됐습니다(지문 {now}). macro_core.FORMAT_REVISION을 올리고 "
        f"이 파일의 FIELD_FINGERPRINTS에 {{{FORMAT_REVISION + 1}: \"{now}\"}}를 더하세요 - 그래야 옛 앱이 "
        f"새 파일을 열 때 알립니다.")


def _engine(messages):
    engine = MacroEngine()
    engine.update_status = messages.append
    return engine


def test_저장_파일에_개정_번호가_들어가고_저장_직후는_깨끗하다():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "m.json")
        engine = _engine([])
        engine.save_to_file(path)
        assert json.load(open(path, encoding="utf-8"))["format_revision"] == FORMAT_REVISION
        assert engine.is_dirty() is False
        assert "format_revision" not in engine.macro_data_dict()


def _saved(folder, **extra):
    path = os.path.join(folder, "m.json")
    MacroEngine().save_to_file(path)
    data = json.load(open(path, encoding="utf-8"))
    data.update(extra)
    json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return path


def test_더_새로운_앱이_저장한_파일이면_알린다():
    with tempfile.TemporaryDirectory() as folder:
        path = _saved(folder, format_revision=FORMAT_REVISION + 1, future_knob=True)
        messages = []
        _engine(messages).load_from_file(path)
        note = [m for m in messages if "더 새로운 RUNNIVE" in str(m)]
        assert note and "future_knob" in note[0], messages


def test_번호가_없거나_같으면_칸_이름만으로_경고하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        for extra in ({"future_knob": True}, {"format_revision": FORMAT_REVISION, "future_knob": True},
                      {"format_revision": "깨진값"}):
            path = _saved(folder, **extra)
            messages = []
            _engine(messages).load_from_file(path)
            assert not [m for m in messages if "더 새로운" in str(m)], (extra, messages)


def test_모르는_칸은_사용자가_지은_이름을_보지_않는다():
    engine = MacroEngine()
    data = {"cycles": [{"name": "c", "actions": [{"action_id": "a", "future_step": 1}]}],
            "actions": {"a": {"type": "click", "future_action": 1}},
            "variables": {"내가_지은_변수": 1}, "conditions": [], "global_sequence": []}
    unknown = engine._unknown_saved_fields(data)
    assert unknown == ["future_action", "future_step"] or set(unknown) == {"future_action", "future_step"}
    assert macro_core._int_or_zero("3") == 3 and macro_core._int_or_zero(None) == 0
