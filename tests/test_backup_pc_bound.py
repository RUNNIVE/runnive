# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 11: 백업에는 이 PC에 묶인 것·로그인이 들어가지 않는다.

실측(2026-11-05): 💼 전체 백업 zip에 **관리형 Edge 프로필**(`browser_profile` - 로그인 쿠키, 저장된 비밀번호 'Login Data',
그 열쇠 'Local State')이 통째로 들어갔다. 모듈 설명과 도움말은 "브라우저 로그인은 넣지 않는다"고 했는데, 제외 목록에는
앱 안 브라우저 프로필만 있었다. 이 PC의 옛 중앙 관리 자료(뺀 기능)·라이선스 상태·'끝나지 못한 실행' 표시·'지난번 닫힘' 표시도
들어가, 다른 PC에서 되살리면 거짓 안내가 떴다. 복원도 같은 목록을 보므로 남이 준 zip이 프로필을 심을 수 있었다.
"""
import os
import zipfile

from backend import data_backup

PC_BOUND = ["browser_profile/Default/Network/Cookies", "browser_profile/Default/Login Data",
            "browser_profile/Local State", "central/journal.json", "store_license.json",
            "run_journal.open.json", "run_journal.open_copies.json", "session_end_note.json"]
KEPT = ["saves/업무.json", "versions/업무.json/1.json", "prompt_schedules.json", "resume_point.json"]


def _put(root, rel, text="x"):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def test_백업에_로그인과_이_PC_전용_파일이_없다(tmp_path):
    data = tmp_path / "data"
    for rel in PC_BOUND:
        _put(str(data), rel)
    for rel in KEPT:
        _put(str(data), rel, "{}" if rel.endswith(".json") else "x")
    out = tmp_path / "백업.zip"
    data_backup.build(str(data), str(out))
    names = set(zipfile.ZipFile(out).namelist())
    assert not [n for n in names if n in PC_BOUND], names
    assert set(KEPT) <= names


def test_남이_준_zip이_로그인_프로필을_심지_못한다(tmp_path):
    out = tmp_path / "남의것.zip"
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(data_backup.MANIFEST, '{"format": "ornel-backup", "version": 1}')
        for rel in PC_BOUND:
            archive.writestr(rel, "심기")
        archive.writestr("saves/업무.json", "{}")
    data = tmp_path / "data"
    data.mkdir()
    result = data_backup.restore(str(out), str(data))
    assert result["restored"] == 1
    assert not any((data / rel).exists() for rel in PC_BOUND)
