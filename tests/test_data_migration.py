# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""제품 이름을 바꿔도 사용자가 만들어 둔 매크로는 따라와야 한다.

저장 폴더가 `%LOCALAPPDATA%\\<제품명>`이라, 이름을 바꾸면 예전 이름 폴더에 매크로가
남는다. 옮겨오지 않으면 사용자는 새 버전을 켜자마자 **목록이 텅 빈 화면**을 본다.
파일은 디스크에 그대로 있지만, 그걸 아는 사용자는 없다.

예전에는 찾아볼 후보에 **지금 제품명**을 적어 두는 바람에, 그 후보가 지금 저장 폴더와
같은 경로가 되어 "같은 경로면 건너뛴다" 검사에 걸렸다. 이름 변경 마이그레이션이 한 번도
실행되지 않은 것이다.

실제 `%LOCALAPPDATA%`와 사용자 저장 폴더는 건드리지 않는다 - 전부 임시 폴더에서 확인한다.
"""
import json
import os
import tempfile


def _server(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    return srv


def test_옛_이름_목록에_지금_이름이_들어가면_안_된다():
    """지금 이름을 넣으면 후보 경로가 저장 폴더와 같아져 마이그레이션이 통째로 사라진다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_mig0_"))
    assert srv.LEGACY_APP_NAMES, "옛 이름 목록이 비어 있다 - 이름 변경 마이그레이션이 없다"
    assert srv.APP_NAME not in srv.LEGACY_APP_NAMES, \
        f"옛 이름 목록에 지금 이름({srv.APP_NAME})이 들어 있다"


def test_옛_이름_폴더가_찾아볼_후보에_들어간다():
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_mig1_"))
    가짜_설치폴더 = os.path.join(tempfile.mkdtemp(prefix="ornel_test_here_"), "app")
    가짜_appdata = tempfile.mkdtemp(prefix="ornel_test_appdata_")

    후보 = srv._legacy_saves_candidates(here=가짜_설치폴더, local_appdata=가짜_appdata)

    for legacy_name in srv.LEGACY_APP_NAMES:
        기대 = os.path.join(가짜_appdata, legacy_name, "saves")
        assert 기대 in 후보, f"옛 이름 폴더가 후보에 없다: {기대}\n후보: {후보}"
    지금폴더 = os.path.join(가짜_appdata, srv.APP_NAME, "saves")
    assert 지금폴더 not in 후보, "지금 저장 폴더가 후보에 들어 있다(그 후보는 건너뛰어진다)"


def test_옛_폴더에서_매크로와_이미지자산을_복사해_온다():
    """복사 자체가 하위 폴더(script_assets)까지 가져오는지, 원본을 지우지 않는지 확인한다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_mig2_"))
    옛폴더 = os.path.join(tempfile.mkdtemp(prefix="ornel_test_old_"), "saves")
    os.makedirs(os.path.join(옛폴더, "script_assets"), exist_ok=True)
    with open(os.path.join(옛폴더, "포켓몬고 배틀봇.json"), "w", encoding="utf-8") as f:
        json.dump({"cycles": [{"name": "사냥"}]}, f, ensure_ascii=False)
    with open(os.path.join(옛폴더, "script_assets", "이미지.png"), "wb") as f:
        f.write(b"\x89PNG fake")

    새폴더 = os.path.join(tempfile.mkdtemp(prefix="ornel_test_new_"), "saves")
    os.makedirs(새폴더, exist_ok=True)

    진짜_SAVES = srv.SAVES_DIR
    진짜_후보 = srv._legacy_saves_candidates
    try:
        srv.SAVES_DIR = 새폴더
        srv._legacy_saves_candidates = lambda **kw: [옛폴더]
        srv._migrate_legacy_saves()
    finally:
        srv.SAVES_DIR = 진짜_SAVES
        srv._legacy_saves_candidates = 진짜_후보

    옮겨온 = sorted(os.listdir(새폴더))
    assert "포켓몬고 배틀봇.json" in 옮겨온, f"매크로가 안 따라왔다: {옮겨온}"
    assert os.path.isfile(os.path.join(새폴더, "script_assets", "이미지.png")), \
        "스크립트 이미지 자산이 안 따라왔다"
    with open(os.path.join(새폴더, "포켓몬고 배틀봇.json"), encoding="utf-8") as f:
        assert json.load(f)["cycles"][0]["name"] == "사냥"
    assert os.path.isfile(os.path.join(옛폴더, "포켓몬고 배틀봇.json")), "원본을 삭제했다"


def test_새_폴더에_이미_쓰던_것이_있으면_옛_파일로_덮지_않는다():
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_mig3_"))
    옛폴더 = os.path.join(tempfile.mkdtemp(prefix="ornel_test_old2_"), "saves")
    os.makedirs(옛폴더, exist_ok=True)
    with open(os.path.join(옛폴더, "내매크로.json"), "w", encoding="utf-8") as f:
        json.dump({"표시": "옛것"}, f, ensure_ascii=False)

    새폴더 = os.path.join(tempfile.mkdtemp(prefix="ornel_test_new2_"), "saves")
    os.makedirs(새폴더, exist_ok=True)
    with open(os.path.join(새폴더, "내매크로.json"), "w", encoding="utf-8") as f:
        json.dump({"표시": "새것"}, f, ensure_ascii=False)

    진짜_SAVES = srv.SAVES_DIR
    진짜_후보 = srv._legacy_saves_candidates
    try:
        srv.SAVES_DIR = 새폴더
        srv._legacy_saves_candidates = lambda **kw: [옛폴더]
        srv._migrate_legacy_saves()
    finally:
        srv.SAVES_DIR = 진짜_SAVES
        srv._legacy_saves_candidates = 진짜_후보

    with open(os.path.join(새폴더, "내매크로.json"), encoding="utf-8") as f:
        assert json.load(f)["표시"] == "새것", "새로 만든 파일을 옛 파일이 덮었다"
