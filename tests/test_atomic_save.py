# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""저장이 실패해도 이미 저장돼 있던 파일은 살아 있어야 한다.

목적지 파일을 'w'로 바로 열면 여는 순간 내용이 비워진다. 그래서 쓰는 도중 디스크가 가득
차거나 앱이 종료되면 **원본까지 같이 사라진다** - 반쪽짜리 파일만 남아 다시 열리지 않는다.
이미지가 들어간 매크로는 수십 MB라 쓰는 데 시간이 걸려 그 사이에 끼일 여지도 크다.

옆에 임시 파일로 다 쓴 뒤 한 번에 갈아끼우면(os.replace) 실패해도 원본은 그대로다.
자동 저장은 원래부터 이 방식을 쓰고 있었고, 여기 시험은 일반 저장과 .ams 내보내기가
같은 보장을 지키는지 본다.
"""
import json
import os
import tempfile


def _engine(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.update_status = lambda m: None
    eng.actions = {"a0": {"id": "a0", "name": "액션", "type": "single", "coords": [[1, 2]]}}
    eng.action_order = ["a0"]
    eng.cycles = [{"name": "사냥", "actions": [{"action_id": "a0", "interval": 0,
                                              "interval_mode": "fixed"}]}]
    return eng


def test_저장이_도중에_실패해도_원래_매크로_파일이_남는다():
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_save_")
    path = os.path.join(tmpdir, "내매크로.json")
    eng = _engine(tmpdir)
    eng.save_to_file(path)
    원본 = open(path, encoding="utf-8").read()

    # 디스크가 가득 차서 쓰다가 실패하는 상황
    import json as real_json
    진짜_dump = real_json.dump

    def 앞부분만_쓰고_실패(obj, fp, **kw):
        fp.write('{"actions": {"a0": {"id": "a0"')
        raise OSError(28, "No space left on device")

    real_json.dump = 앞부분만_쓰고_실패
    try:
        실패했다 = False
        try:
            eng.save_to_file(path)
        except OSError:
            실패했다 = True
    finally:
        real_json.dump = 진짜_dump

    assert 실패했다, "시험 전제가 깨졌다 - 저장이 실패했어야 한다"
    assert open(path, encoding="utf-8").read() == 원본, "저장 실패로 원본이 손상됐다"
    assert json.load(open(path, encoding="utf-8")), "원본을 다시 읽을 수 없다"
    남은_임시파일 = [f for f in os.listdir(tmpdir) if f.endswith(".tmp")]
    assert not 남은_임시파일, f"쓰다 만 임시 파일이 남았다: {남은_임시파일}"


def test_스크립트_내보내기가_실패해도_원래_ams_파일이_남는다():
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_export_")
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv

    path = os.path.join(srv.SAVES_DIR, "내스크립트.ams")
    os.makedirs(srv.SAVES_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write('cycle "원래 내용":\n    wait 1s\n')
    원본 = open(path, encoding="utf-8").read()

    진짜_cached = srv._cached_script_source
    srv._cached_script_source = lambda: "새 내용"
    진짜_open = __builtins__["open"] if isinstance(__builtins__, dict) else __builtins__.open

    def 쓰다가_실패(file, *a, **k):
        f = 진짜_open(file, *a, **k)
        if str(file).endswith(".tmp"):
            class 반쪽:
                def __enter__(self_inner):
                    return self_inner
                def __exit__(self_inner, *exc):
                    f.close()
                    return False
                def write(self_inner, text):
                    f.write(text[:2])
                    raise OSError(28, "No space left on device")
            return 반쪽()
        return f

    import builtins
    builtins.open = 쓰다가_실패
    try:
        결과 = srv.export_script_to_file(srv.ScriptExportToFileRequest(filename="내스크립트"))
    finally:
        builtins.open = 진짜_open
        srv._cached_script_source = 진짜_cached

    assert 결과.get("status") == "error", f"실패를 알리지 않았다: {결과}"
    assert open(path, encoding="utf-8").read() == 원본, "내보내기 실패로 원본 .ams가 손상됐다"
    # 이 내보내기가 만든 임시 파일만 본다. 같은 시험 폴더(ornel_tests)를 다른 시험의 자동 저장 일꾼도 쓰는데,
    # 시험 프로그램이 끝날 때 쓰던 중에 끊긴 '._autosave.json.*.tmp'가 남아 이 시험이 엉뚱하게 실패했다(2026-11-07).
    남은_임시파일 = [f for f in os.listdir(srv.SAVES_DIR) if f.endswith(".tmp") and f.startswith("내스크립트")]
    assert not 남은_임시파일, f"쓰다 만 임시 파일이 남았다: {남은_임시파일}"


def test_버전복원_교체가_실패해도_현재_매크로파일이_남는다():
    """복원도 저장과 같은 쓰기 작업이다. 목적지를 먼저 비운 뒤 실패하면 복원하려던
    버전뿐 아니라 방금까지 정상인 현재 파일도 잃는다."""
    import backend.server as srv
    from backend.workflow_versions import VersionStore

    with tempfile.TemporaryDirectory() as folder:
        saves = os.path.join(folder, "saves")
        os.makedirs(saves)
        path = os.path.join(saves, "복원대상.ams")
        현재내용 = 'cycle "현재":\n    wait 1s\n'
        이전내용 = 'cycle "이전":\n    wait 2s\n'
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(현재내용)
        versions = VersionStore(os.path.join(folder, "versions"))
        entry = versions.snapshot("복원대상.ams", text=이전내용)

        원래_저장폴더 = srv.SAVES_DIR
        원래_버전저장소 = srv.workflow_versions
        원래_스냅샷 = srv.snapshot_version
        원래_임포트 = srv.import_script
        원래_상태캡처 = srv._capture_snapshot
        원래_replace = srv.os.replace
        srv.SAVES_DIR = saves
        srv.workflow_versions = versions
        srv.snapshot_version = lambda *args, **kwargs: None
        srv.import_script = lambda _req: {"status": "imported"}
        srv._capture_snapshot = lambda: {"marker": "현재 엔진"}

        def 교체실패(_source, _destination):
            raise OSError(28, "No space left on device")

        srv.os.replace = 교체실패
        try:
            결과 = srv.restore_macro_version(srv.VersionRestoreRequest(
                filename="복원대상.ams", version_id=entry["id"]))
        finally:
            srv.os.replace = 원래_replace
            srv._capture_snapshot = 원래_상태캡처
            srv.import_script = 원래_임포트
            srv.snapshot_version = 원래_스냅샷
            srv.workflow_versions = 원래_버전저장소
            srv.SAVES_DIR = 원래_저장폴더

        assert 결과.get("status") == "error", 결과
        assert open(path, encoding="utf-8").read() == 현재내용
        assert not [name for name in os.listdir(saves) if name.endswith(".tmp")]


def test_버전내용을_불러오지_못하면_복원성공으로_속이지_않고_현재파일을_되돌린다():
    """버전 파일도 디스크 손상이나 형식 변경으로 읽기 거부될 수 있다. 그 내용을
    목적지에 남기고 restored라 하면 다음 앱 시작 때까지 현재 매크로가 망가진다."""
    import backend.server as srv
    from backend.workflow_versions import VersionStore

    with tempfile.TemporaryDirectory() as folder:
        saves = os.path.join(folder, "saves")
        os.makedirs(saves)
        path = os.path.join(saves, "복원대상.ams")
        현재내용 = 'cycle "현재":\n    wait 1s\n'
        손상된_버전 = 'cycle "닫히지 않은 이름:\n    wait 2s\n'
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(현재내용)
        versions = VersionStore(os.path.join(folder, "versions"))
        entry = versions.snapshot("복원대상.ams", text=손상된_버전)

        원래_저장폴더 = srv.SAVES_DIR
        원래_버전저장소 = srv.workflow_versions
        원래_스냅샷 = srv.snapshot_version
        원래_임포트 = srv.import_script
        원래_상태캡처 = srv._capture_snapshot
        원래_상태복원 = srv._restore_snapshot
        srv.SAVES_DIR = saves
        srv.workflow_versions = versions
        srv.snapshot_version = lambda *args, **kwargs: None
        srv.import_script = lambda _req: {
            "status": "error", "message": "스크립트 문법 오류", "line": 1}
        srv._capture_snapshot = lambda: {"marker": "현재 엔진"}
        복원된_엔진상태 = []
        srv._restore_snapshot = 복원된_엔진상태.append
        try:
            결과 = srv.restore_macro_version(srv.VersionRestoreRequest(
                filename="복원대상.ams", version_id=entry["id"]))
        finally:
            srv._restore_snapshot = 원래_상태복원
            srv._capture_snapshot = 원래_상태캡처
            srv.import_script = 원래_임포트
            srv.snapshot_version = 원래_스냅샷
            srv.workflow_versions = 원래_버전저장소
            srv.SAVES_DIR = 원래_저장폴더

        assert 결과.get("status") == "error", 결과
        assert 결과.get("code") == "restore_reload_failed", 결과
        assert open(path, encoding="utf-8").read() == 현재내용
        assert 복원된_엔진상태 == [{"marker": "현재 엔진"}]
