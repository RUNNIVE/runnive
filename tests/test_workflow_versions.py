# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""바꾸기 직전 모습이 남고, 한 번에 되돌아가고, 되돌린 것도 되돌릴 수 있는지."""

import json
import os
import tempfile
import threading
import time

from backend.workflow_versions import MAX_VERSIONS, VersionError, VersionStore


def _setup(folder):
    saves = os.path.join(folder, "saves")
    os.makedirs(saves, exist_ok=True)
    return saves, VersionStore(os.path.join(folder, "versions"))


def _write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def test_새로_만드는_중에는_남길_이전_상태가_없다():
    """파일이 아직 없는데 빈 버전을 만들면 목록만 지저분해진다."""
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        assert store.snapshot("없는파일.ams", path=os.path.join(saves, "없는파일.ams")) is None
        assert store.count("없는파일.ams") == 0


def test_사용자_수정_전후가_버전으로_남는다():
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "내매크로.ams")

        _write(path, "1번째 내용\n")
        store.snapshot("내매크로.ams", path=path, author="사용자", note="저장 전")
        _write(path, "2번째 내용\n")
        store.snapshot("내매크로.ams", path=path, author="사용자", note="저장 전")
        _write(path, "3번째 내용\n")

        versions = store.list("내매크로.ams")
        assert len(versions) == 2
        assert versions[0]["seq"] > versions[1]["seq"], "최신이 위로 와야 한다"
        assert store.read("내매크로.ams", versions[1]["id"]) == "1번째 내용\n"
        assert store.read("내매크로.ams", versions[0]["id"]) == "2번째 내용\n"


def test_누가_고쳤는지_구분해서_남는다():
    """되돌릴지 말지의 판단이 대개 여기서 갈린다."""
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "w.ams")

        _write(path, "사람이 만든 것\n")
        store.snapshot("w.ams", path=path, author="사용자", note="저장 전")
        _write(path, "AI가 고친 것\n")
        store.snapshot("w.ams", path=path, author="AI (codex)", note="변경 전")

        authors = [v["author"] for v in store.list("w.ams")]
        assert authors == ["AI (codex)", "사용자"]


def test_내용이_같으면_쌓지_않는다():
    """자동 저장이 반복되면 똑같은 사본만 서른 개가 쌓여서, 정작 되돌리고 싶은
    지점이 밀려나 사라진다."""
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "w.ams")
        _write(path, "그대로\n")
        assert store.snapshot("w.ams", path=path) is not None
        assert store.snapshot("w.ams", path=path) is None
        assert store.snapshot("w.ams", path=path) is None
        assert store.count("w.ams") == 1


def test_동시에_남긴_서로다른_버전은_같은_번호로_덮어쓰지_않는다():
    """AI 수정과 사용자 저장이 겹치면 둘 다 0001을 골라 한쪽 기록이 사라지고,
    Windows에서는 같은 목적지 os.replace가 충돌해 예외까지 날 수 있었다."""
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        first_read = threading.Event()
        release_first = threading.Event()
        original_load = store._load_index

        def delayed_load(workflow_id):
            entries = original_load(workflow_id)
            if threading.current_thread().name == "first-version" and not first_read.is_set():
                first_read.set()
                release_first.wait(2)
            return entries

        store._load_index = delayed_load
        results = []
        errors = []

        def snapshot(text):
            try:
                results.append(store.snapshot("w.ams", text=text))
            except Exception as exc:
                errors.append(exc)

        first = threading.Thread(target=snapshot, args=("첫 내용\n",), name="first-version")
        second = threading.Thread(target=snapshot, args=("둘째 내용\n",), name="second-version")
        first.start()
        assert first_read.wait(1)
        second.start()
        time.sleep(0.05)
        release_first.set()
        first.join(2)
        second.join(2)

        assert not errors, errors
        assert sorted(item["id"] for item in results) == ["0001", "0002"]
        assert store.count("w.ams") == 2
        assert {store.read("w.ams", item["id"]) for item in results} == {"첫 내용\n", "둘째 내용\n"}


def test_앞부분이_같은_긴_워크플로의_버전기록은_서로_섞이지_않는다():
    """예전 폴더 키는 이름 앞 80자만 써서 긴 이름 두 개가 같은 기록을 공유했다.
    한쪽 복원 목록에 다른 워크플로 내용이 나타나면 잘못된 파일을 덮어쓸 수 있다."""
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        prefix = "긴워크플로" * 18
        first = prefix + "-첫째.ams"
        second = prefix + "-둘째.ams"

        store.snapshot(first, text="첫째 내용\n")
        store.snapshot(second, text="둘째 내용\n")

        assert store.count(first) == 1
        assert store.count(second) == 1
        assert store.read(first, store.list(first)[0]["id"]) == "첫째 내용\n"
        assert store.read(second, store.list(second)[0]["id"]) == "둘째 내용\n"


def test_금지문자만_다른_워크플로의_버전기록이_섞이지_않는다():
    """Windows 파일명에서 ':'와 '?'는 모두 '_'로 치환된다. 원래 이름을 해시에
    넣지 않으면 정상적인 두 워크플로가 같은 버전 폴더를 공유해 잘못 복원된다."""
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)

        store.snapshot("a:b", text="첫째 내용\n")
        store.snapshot("a?b", text="둘째 내용\n")

        assert store._dir("a:b") != store._dir("a?b")
        assert store.count("a:b") == 1
        assert store.count("a?b") == 1
        assert store.read("a:b", store.list("a:b")[0]["id"]) == "첫째 내용\n"
        assert store.read("a?b", store.list("a?b")[0]["id"]) == "둘째 내용\n"


def test_대소문자만_다른_Windows파일명은_같은_버전기록을_본다():
    """Windows 저장 파일은 대소문자를 구분하지 않는다. 호출자가 확장자나 이름의
    대소문자를 바꿨다고 버전 폴더가 갈리면 기존 복구 기록이 사라진 것처럼 보인다."""
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)

        store.snapshot("Work.AMS", text="첫째 내용\n")
        store.snapshot("work.ams", text="둘째 내용\n")

        assert store._dir("Work.AMS") == store._dir("work.ams")
        assert store.count("Work.AMS") == 2
        assert store.count("work.ams") == 2
        assert store.read("WORK.AMS", store.list("work.ams")[0]["id"]) == "둘째 내용\n"


def test_예전_긴이름_버전폴더는_새_충돌방지_폴더로_이어진다():
    """충돌 수정 뒤 기존 사용자의 긴 이름 버전 기록이 빈 목록처럼 보이면 안 된다."""
    from backend.workflow_versions import _legacy_safe_key, _safe_key

    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        name = ("이전이름" * 24) + ".ams"
        legacy = os.path.join(store.root, _legacy_safe_key(name))
        os.makedirs(legacy)
        _write(os.path.join(legacy, "0001.ams"), "예전 내용\n")
        with open(os.path.join(legacy, "index.json"), "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "versions": [{
                "id": "0001", "seq": 1, "ext": ".ams",
                "at": 1, "author": "사용자", "note": "", "bytes": 14, "lines": 2,
            }]}, handle, ensure_ascii=False)

        assert _safe_key(name) != _legacy_safe_key(name)
        assert store.read(name, "0001") == "예전 내용\n"
        assert os.path.isdir(os.path.join(store.root, _safe_key(name)))
        assert not os.path.exists(legacy)


def test_예전_짧은이름_버전폴더도_새_충돌방지_폴더로_이어진다():
    """모든 새 폴더 키에 해시를 붙여도 기존의 보통 이름 기록이 사라져 보이면 안 된다."""
    from backend.workflow_versions import _legacy_safe_key, _safe_key

    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        name = "업무.ams"
        legacy = os.path.join(store.root, _legacy_safe_key(name))
        os.makedirs(legacy)
        _write(os.path.join(legacy, "0001.ams"), "예전 내용\n")
        with open(os.path.join(legacy, "index.json"), "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "versions": [{
                "id": "0001", "seq": 1, "ext": ".ams",
                "at": 1, "author": "사용자", "note": "", "bytes": 14, "lines": 2,
            }]}, handle, ensure_ascii=False)

        assert _safe_key(name) != _legacy_safe_key(name)
        assert store.read(name, "0001") == "예전 내용\n"
        assert os.path.isdir(os.path.join(store.root, _safe_key(name)))
        assert not os.path.exists(legacy)


def test_복원하면_그_시점_내용이_정확히_돌아온다():
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "w.ams")

        original = 'cycle "로그인":\n    click "아이디" at (10, 20)\n'
        _write(path, original)
        store.snapshot("w.ams", path=path, author="사용자")
        _write(path, "AI가 엉뚱하게 바꿔놓은 내용\n")

        target = store.list("w.ams")[0]["id"]
        _write(path, store.read("w.ams", target))
        assert open(path, encoding="utf-8").read() == original


def test_복원_직전_상태도_남아서_다시_돌아갈_수_있다():
    """복원이 마지막 문이면 잘못 눌렀을 때 갈 곳이 없어서 아무도 못 누른다."""
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "w.ams")

        _write(path, "옛날 내용\n")
        store.snapshot("w.ams", path=path, author="사용자")
        _write(path, "지금 내용\n")

        # 복원 흐름: 지금 상태를 먼저 남기고 → 옛날 것으로 되돌린다
        store.snapshot("w.ams", path=path, author="사용자", note="복원 전")
        old_id = [v for v in store.list("w.ams") if v["note"] != "복원 전"][0]["id"]
        _write(path, store.read("w.ams", old_id))
        assert open(path, encoding="utf-8").read() == "옛날 내용\n"

        # 되돌린 것을 다시 되돌릴 수 있다
        back = next(v for v in store.list("w.ams") if v["note"] == "복원 전")
        _write(path, store.read("w.ams", back["id"]))
        assert open(path, encoding="utf-8").read() == "지금 내용\n"


def test_앱을_다시_켜도_기록이_남아_있다():
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "w.ams")
        _write(path, "내용\n")
        store.snapshot("w.ams", path=path, author="사용자")

        again = VersionStore(os.path.join(folder, "versions"))   # 새 프로세스 흉내
        assert again.count("w.ams") == 1
        assert again.read("w.ams", again.list("w.ams")[0]["id"]) == "내용\n"


def test_상한을_넘기면_오래된_것부터_지운다():
    with tempfile.TemporaryDirectory() as folder:
        saves, store = _setup(folder)
        path = os.path.join(saves, "w.ams")
        for i in range(MAX_VERSIONS + 5):
            _write(path, f"내용 {i}\n")
            store.snapshot("w.ams", path=path, author="사용자")

        versions = store.list("w.ams")
        assert len(versions) == MAX_VERSIONS
        assert store.read("w.ams", versions[0]["id"]) == f"내용 {MAX_VERSIONS + 4}\n"
        # 지워진 버전의 파일도 함께 사라져야 한다(디스크만 계속 불어나면 안 된다)
        leftover = [n for n in os.listdir(store._dir("w.ams"))
                    if n.endswith((".ams", ".ams.gz"))]     # 새 버전은 압축해 둔다(4차 점검 G5)
        assert len(leftover) == MAX_VERSIONS


def test_새_인덱스_저장실패가_기존_복구버전을_먼저_지우지_않는다():
    """상한에서 새 index 저장이 실패하면 기존 index는 0001을 가리키는데 파일은
    이미 삭제되어 있었다. 새 기록 실패가 이전의 정상 복구 지점까지 망가뜨리면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        for index in range(MAX_VERSIONS):
            store.snapshot("w.ams", text=f"내용 {index}\n", author="사용자")
        oldest = store.list("w.ams")[-1]
        assert store.read("w.ams", oldest["id"]) == "내용 0\n"

        original_save = store._save_index

        def fail_save(_workflow_id, _entries):
            raise RuntimeError("disk full")

        store._save_index = fail_save
        try:
            try:
                store.snapshot("w.ams", text="저장 실패 내용\n", author="사용자")
                raise AssertionError("인덱스 저장 실패가 성공함")
            except RuntimeError as exc:
                assert str(exc) == "disk full"
        finally:
            store._save_index = original_save

        assert store.count("w.ams") == MAX_VERSIONS
        assert store.read("w.ams", oldest["id"]) == "내용 0\n"


def test_없는_버전을_되돌리려_하면_분명히_알려준다():
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        try:
            store.read("w.ams", "9999")
        except VersionError as exc:
            assert exc.code == "version_not_found"
        else:
            raise AssertionError("없는 버전인데 오류가 나지 않았다")


def test_경로_성분이_섞인_이름은_폴더를_벗어나지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        store.snapshot(r"..\..\밖으로.ams", text="내용\n", author="사용자")
        root = os.path.abspath(os.path.join(folder, "versions"))
        made = os.listdir(root)
        assert len(made) == 1
        # 경로 구분자가 없어야 폴더를 벗어날 수 없다.
        assert "\\" not in made[0] and "/" not in made[0]
        inside = os.path.abspath(os.path.join(root, made[0]))
        assert os.path.commonpath([root, inside]) == root, f"버전 폴더가 밖으로 나갔다: {inside}"


def test_매크로를_지우면_버전도_정리할_수_있다():
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        store.snapshot("w.ams", text="내용\n", author="사용자")
        assert store.count("w.ams") == 1
        assert store.forget("w.ams") is True
        assert store.count("w.ams") == 0
        assert store.forget("w.ams") is False


def test_버전폴더_삭제가_실제로_안됐으면_성공이라고_답하지_않는다():
    """Windows에서 파일 잠금·백신 검사로 rmtree가 폴더를 남길 수 있다. 예외를
    전부 무시하고 True를 반환하면 UI는 기록이 지워졌다고 거짓말하게 된다."""
    import backend.workflow_versions as versions_module

    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        store.snapshot("w.ams", text="내용\n", author="사용자")
        version_folder = store._dir("w.ams")
        original = versions_module.shutil.rmtree
        versions_module.shutil.rmtree = lambda _path: None
        try:
            assert store.forget("w.ams") is False
            assert os.path.isdir(version_folder), "시험이 삭제 실패를 만들지 못했다"
        finally:
            versions_module.shutil.rmtree = original


def test_기록_파일이_깨져도_분명히_알린다():
    """조용히 빈 목록을 돌려주면 사용자는 버전이 없는 줄 알고 포기한다."""
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        store.snapshot("w.ams", text="내용\n", author="사용자")
        index = os.path.join(store._dir("w.ams"), "index.json")
        with open(index, "w", encoding="utf-8") as handle:
            handle.write("{망가진 json")
        try:
            store.list("w.ams")
        except VersionError as exc:
            assert exc.code == "version_index_unreadable"
        else:
            raise AssertionError("깨진 기록을 조용히 넘겼다")


def test_문법은_JSON이지만_구조가_깨진_버전기록도_빈목록으로_속이지_않는다():
    """JSON 파싱만 성공한 {versions:{}}나 seq 없는 항목도 실제로는 손상이다.
    이를 []로 바꾸면 사용자는 복구 버전이 하나도 없다고 오해한다."""
    malformed = [
        {"versions": {}},
        {"versions": [{"id": "0001"}]},
        {"versions": [{"id": "", "seq": 1}]},
        {"versions": [{"id": "../../secret", "seq": 1, "ext": ".ams"}]},
        {"versions": [{"id": "0001", "seq": 1, "ext": "../../secret"}]},
        {"versions": [
            {"id": "0002", "seq": 2, "ext": ".ams"},
            {"id": "0001", "seq": 1, "ext": ".ams"},
        ]},
    ]
    with tempfile.TemporaryDirectory() as folder:
        _, store = _setup(folder)
        store.snapshot("w.ams", text="내용\n", author="사용자")
        index = os.path.join(store._dir("w.ams"), "index.json")
        for payload in malformed:
            with open(index, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            try:
                store.list("w.ams")
                raise AssertionError(f"구조가 깨진 기록을 빈 목록으로 처리함: {payload}")
            except VersionError as exc:
                assert exc.code == "version_index_unreadable"


# ── 서버·워크플로 저장소와의 연결 ────────────────────────────────────────────

def test_누가_고쳤는지는_연결_문맥에서_나온다():
    """버전 목록에서 '내가 고친 것'과 'AI가 고친 것'을 가르는 값이다."""
    import backend.server as srv

    assert srv.edit_author() == "사용자"
    token = srv._agent_connection_context.set("codex")
    try:
        assert srv.edit_author() == "AI (codex)"
    finally:
        srv._agent_connection_context.reset(token)
    token = srv._agent_connection_context.set("local")
    try:
        assert srv.edit_author() == "사용자", "사용자 본인의 실행을 AI로 적으면 안 된다"
    finally:
        srv._agent_connection_context.reset(token)


def test_AI가_워크플로를_고치기_직전에_버전이_남는다():
    """다음 작업(AI 수리)이 여기에 붙는다. 이 훅이 없으면 AI 수정안을 되돌릴 수 없다."""
    from backend.agent_workflows import AgentWorkflowStore

    with tempfile.TemporaryDirectory() as folder:
        saves = os.path.join(folder, "saves")
        assets = os.path.join(folder, "assets")
        os.makedirs(saves), os.makedirs(assets)
        store = AgentWorkflowStore(saves, assets,
                                   catalog_path=os.path.join(folder, "catalog.json"))
        called = []
        store.before_write = called.append

        script = 'cycle "1단계":\n    click "A" at (10, 20)\n'
        store.create("w", script, overwrite=False)
        assert called == ["w.ams"], "새로 만들 때도 훅이 불려야 한다(이전 파일이 있을 수 있다)"

        called.clear()
        store.replace_data(
            "w.ams", store.get_data("w.ams")["data"],
            expected_fingerprint=store.get_source("w.ams")["fingerprint"])
        assert called == ["w.ams"], "덮어쓰기 직전에 훅이 안 불렸다"


def test_버전_기록이_실패해도_워크플로_저장은_계속된다():
    """기록을 못 남기는 것보다 사용자가 방금 한 편집을 잃는 것이 훨씬 나쁘다."""
    from backend.agent_workflows import AgentWorkflowStore

    with tempfile.TemporaryDirectory() as folder:
        saves = os.path.join(folder, "saves")
        assets = os.path.join(folder, "assets")
        os.makedirs(saves), os.makedirs(assets)
        store = AgentWorkflowStore(saves, assets,
                                   catalog_path=os.path.join(folder, "catalog.json"))

        def _broken(_name):
            raise RuntimeError("디스크 없음")

        store.before_write = _broken
        result = store.create("w", 'cycle "1단계":\n    click "A" at (10, 20)\n', overwrite=False)
        assert result.get("fingerprint"), "버전 기록 실패가 저장을 막았다"
        assert os.path.isfile(os.path.join(saves, "w.ams"))
