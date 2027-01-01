# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실패 하나가 폴더 하나로 남는지 - 사람용 보고서와 기계용 데이터가 같은 원본에서 나오는지."""

import base64
import io
import json
import os
import tempfile
import time

from backend import failure_package


class _FakeImage:
    """실제 화면을 찍지 않는다. 엔진이 이미 들고 있던 이미지를 그대로 쓴다는 사실만 확인한다."""

    def __init__(self):
        self.saved_to = None

    def save(self, path, format=None):
        self.saved_to = path
        with open(path, "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n" + b"0" * 32)


class _FakeEngine:
    def __init__(self, screenshot=None, targets=()):
        self.actions = {"a": {"type": "find_click", "coords": [[1, 2]]}}
        self.conditions = []
        self.cycles = [{"name": "로그인", "actions": []}]
        self.variables = {}
        self.global_sequence = []
        self._failure_screenshot = screenshot
        self._failure_target_images = list(targets)
        self.last_failure = None

    def is_dirty(self):
        return False


def _failure(**overrides):
    base = {
        "at": time.time(), "elapsed_seconds": 8.24, "kind": "target_not_found",
        "macro_name": "포켓몬고 배틀봇", "run_initiator": "사용자", "run_id": "abc123",
        "dry_run": False,
        "action_name": "로그인 버튼 찾기", "action_type": "find_click", "action_index": 6,
        "cycle_name": "로그인", "cycle_index": 0,
        "what": "화면에서 대상을 찾아 클릭",
        "why": "저장된 대상을 현재 화면에서 찾지 못했습니다.",
        "detail": {"요구 유사도": 90.0, "최고 탐지 유사도": 46.2},
        "outcome": "매크로 정지",
    }
    base.update(overrides)
    return base


def _log(now):
    return [
        {"id": 1, "time": now - 9, "message": "실행을 시작했습니다.", "count": 1},
        {"id": 2, "time": now - 5, "message": "사이클 '로그인' 시작", "count": 1},
        {"id": 3, "time": now - 1, "message": "🔍 대상을 화면에서 찾지 못했습니다 (정지).", "count": 1},
    ]


def test_실패하면_폴더_하나에_필요한_것이_모두_남는다():
    now = time.time()
    shot = _FakeImage()
    target = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"1" * 16).decode()
    with tempfile.TemporaryDirectory() as data_dir:
        result = failure_package.build(
            _failure(at=now), engine=_FakeEngine(shot, [target]),
            execution_log=_log(now), data_dir=data_dir)

        assert result is not None
        names = sorted(os.listdir(result["folder"]))
        assert "failure.json" in names
        assert failure_package.REPORT_NAME in names
        assert "screenshot.png" in names
        assert "target_1.png" in names
        assert "execution.log" in names
        # 폴더 이름만 봐도 언제 어느 매크로인지 알 수 있어야 한다.
        assert "포켓몬고-배틀봇" in os.path.basename(result["folder"])


def test_사람용과_기계용은_같은_원본에서_나온다():
    now = time.time()
    with tempfile.TemporaryDirectory() as data_dir:
        result = failure_package.build(
            _failure(at=now), engine=_FakeEngine(), execution_log=_log(now), data_dir=data_dir)

        with open(result["failure_json"], encoding="utf-8") as handle:
            payload = json.load(handle)
        with open(result["report"], encoding="utf-8") as handle:
            report = handle.read()

        assert payload["failure"]["why"] == "저장된 대상을 현재 화면에서 찾지 못했습니다."
        # 보고서가 같은 값을 말한다.
        for text in ("로그인 버튼 찾기", "저장된 대상을 현재 화면에서 찾지 못했습니다.",
                     "46.2", "화면에서 대상을 찾아 클릭", "매크로 정지"):
            assert text in report, f"보고서에 {text}가 없다"
        # 액션 번호는 0부터가 아니라 사람이 세는 방식으로.
        assert "액션 7" in report


def test_보고서는_외부_자원_없이_열리고_이미지는_상대경로다():
    """폴더를 다른 PC로 옮겨도 그대로 열려야 한다."""
    now = time.time()
    shot = _FakeImage()
    with tempfile.TemporaryDirectory() as data_dir:
        result = failure_package.build(
            _failure(at=now), engine=_FakeEngine(shot), execution_log=_log(now), data_dir=data_dir)
        with open(result["report"], encoding="utf-8") as handle:
            report = handle.read()

        assert "http://" not in report and "https://" not in report, "외부 자원을 참조한다"
        assert 'src="screenshot.png"' in report, "절대 경로거나 이미지가 안 걸렸다"
        assert "<script" not in report.lower(), "보고서에 스크립트가 들어갔다"


def test_보고서는_기술정보를_접어두고_본문에_예외를_노출하지_않는다():
    now = time.time()
    with tempfile.TemporaryDirectory() as data_dir:
        result = failure_package.build(
            _failure(at=now, kind="action_error",
                     why="액션을 실행하는 중 오류가 나서 매크로가 정지했습니다.",
                     detail={"내부 오류": "IndexError: list index out of range",
                             "기술 정보": "Traceback (most recent call last): ..."}),
            engine=_FakeEngine(), execution_log=_log(now), data_dir=data_dir)
        with open(result["report"], encoding="utf-8") as handle:
            report = handle.read()

        head = report.split("<h2>진단</h2>")[0]
        assert "Traceback" not in head, "실패 개요에 traceback이 섞였다"
        assert "<details><summary>기술 정보</summary>" in report


def test_민감정보는_기존_마스킹을_거쳐_기록된다():
    """사용자 이름과 홈 경로가 그대로 남으면 보고서를 남에게 보낼 수 없다."""
    now = time.time()
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    with tempfile.TemporaryDirectory() as data_dir:
        result = failure_package.build(
            _failure(at=now, detail={"경로": os.path.join(home, "secret", "macro.ams")}),
            engine=_FakeEngine(), execution_log=_log(now), data_dir=data_dir)

        with open(result["failure_json"], encoding="utf-8") as handle:
            raw = handle.read()
        assert home not in raw, "사용자 홈 경로가 마스킹되지 않았다"
        assert "%USERPROFILE%" in raw


def test_전체_로그를_통째로_넣지_않고_실패_직전만_담는다():
    """토큰과 읽는 사람 모두를 위해서다. 실패 이후에 찍힌 줄도 들어가면 안 된다."""
    now = time.time()
    log = [{"id": i, "time": now - 500 + i, "message": f"단계 {i}", "count": 1}
           for i in range(200)]
    log.append({"id": 999, "time": now + 60, "message": "한참 뒤의 일", "count": 1})
    with tempfile.TemporaryDirectory() as data_dir:
        result = failure_package.build(
            _failure(at=now), engine=_FakeEngine(), execution_log=log, data_dir=data_dir)
        with open(result["failure_json"], encoding="utf-8") as handle:
            payload = json.load(handle)

        steps = payload["recent_steps"]
        assert 0 < len(steps) <= 25, f"실패 직전만 저장해야 하는데 {len(steps)}줄"
        assert all("한참 뒤의 일" != s["message"] for s in steps), "실패 이후의 줄이 들어갔다"


def test_오래된_패키지는_상한을_넘기면_정리된다():
    """스크린샷이 쌓이면 폴더가 조용히 수 GB가 된다."""
    now = time.time()
    with tempfile.TemporaryDirectory() as data_dir:
        for i in range(failure_package.MAX_PACKAGES + 4):
            failure_package.build(
                _failure(at=now + i, macro_name=f"매크로{i}"),
                engine=_FakeEngine(), execution_log=_log(now), data_dir=data_dir)
        kept = os.listdir(os.path.join(data_dir, "Failures"))
        assert len(kept) == failure_package.MAX_PACKAGES
        # 남은 것은 최신 쪽이어야 한다.
        assert any("매크로23" in name for name in kept)
        assert not any(name.endswith("_매크로0") for name in kept)


def test_패키지를_못_만들어도_실행을_무너뜨리지_않는다():
    """보고서보다 '실패했다'는 사실 전달이 먼저다."""
    result = failure_package.build(
        _failure(), engine=_FakeEngine(), execution_log=[],
        data_dir="\x00존재할 수 없는 경로")
    assert result is None


def test_정상_실행과_리허설에는_패키지를_만들지_않는다():
    """성공한 실행마다 폴더가 생기면 Failures가 의미를 잃는다. 리허설은 실제 실패가 아니다."""
    import backend.server as srv

    with tempfile.TemporaryDirectory() as data_dir:
        saved = (srv.DATA_DIR, srv.engine, srv._loop)
        srv.DATA_DIR, srv.engine, srv._loop = data_dir, _FakeEngine(), None
        try:
            srv.broadcast_execution_failure(None)                       # 새 실행 시작
            srv.broadcast_execution_failure(_failure(dry_run=True))     # 리허설 실패
            assert not os.path.isdir(os.path.join(data_dir, "Failures"))

            srv.broadcast_execution_failure(_failure())                 # 진짜 실패
            made = os.listdir(os.path.join(data_dir, "Failures"))
            assert len(made) == 1
            # 화면이 [열기] 버튼을 걸 수 있도록 요약에 경로가 붙는다.
            assert srv.engine.last_failure["package"]["report"].endswith(failure_package.REPORT_NAME)
        finally:
            srv.DATA_DIR, srv.engine, srv._loop = saved


# ── 같은 폴더 안에서 한 파일만 가리기를 안 거치던 것 ─────────────────────────
#
# 지역 변수 steps는 가리기를 거치지 않은 원본이다(_sanitize_value도 scrub도 새
# 구조를 만들어 돌려주므로 원본은 그대로 남는다). execution.log만 그 원본을 썼다.
# 실측(고치기 전): 같은 폴더의 failure.json과 사람용 보고서에는 ●●●●인 값이
# execution.log에만 평문으로 남았다. 실패 패키지는 남에게 보내지기도 하고 AI가
# 읽기도 하는 물건이다.
_SECRET = "S3cretPassw0rd-abc123"


def _masking_scrub(value):
    return json.loads(json.dumps(value, default=str).replace(_SECRET, "●●●●"))


def test_폴더_안의_모든_파일이_같은_가리기를_거친다():
    now = time.time()
    log = _log(now) + [{"id": 9, "time": now, "message": f'📥 토큰 := "{_SECRET}"', "count": 1}]
    with tempfile.TemporaryDirectory() as folder:
        result = failure_package.build(
            _failure(at=now, why=f"비밀번호 {_SECRET} 로 로그인 실패"),
            engine=_FakeEngine(), execution_log=log, data_dir=folder,
            scrub=_masking_scrub)
        assert result, "패키지를 만들지 못했습니다"
        leaked = []
        for name in sorted(os.listdir(result["folder"])):
            path = os.path.join(result["folder"], name)
            if not name.lower().endswith((".json", ".log", ".html")):
                continue
            with open(path, encoding="utf-8") as handle:
                if _SECRET in handle.read():
                    leaked.append(name)
        assert not leaked, f"가리기를 안 거친 파일: {leaked}"


def test_실행단계_기록의_모양은_그대로다():
    """가리느라 반복 횟수·시각 표기를 망가뜨리지 않았는지."""
    now = time.time()
    log = [{"id": 1, "time": now - 2, "message": "한 번짜리", "count": 1},
           {"id": 2, "time": now - 1, "message": "여러 번", "count": 3}]
    with tempfile.TemporaryDirectory() as folder:
        result = failure_package.build(
            _failure(at=now), engine=_FakeEngine(), execution_log=log, data_dir=folder)
        with open(os.path.join(result["folder"], "execution.log"), encoding="utf-8") as handle:
            lines = handle.read().splitlines()
        assert len(lines) == 2, lines
        assert lines[0].endswith("한 번짜리"), lines[0]
        assert lines[1].endswith("여러 번 (×3)"), lines[1]
        assert lines[0][0] == "[" and lines[0][9] == "]", lines[0]


# ── 같은 초에 두 번 실패하면 앞의 것을 덮어쓰던 것 ───────────────────────────
def test_같은_초에_두_번_실패해도_앞의_보고서가_남는다():
    """폴더 이름이 초 단위라 겹친다. 예전에는 exist_ok=True로 그냥 들어가
    **앞선 실패의 보고서를 덮어썼다** - 사용자는 첫 실패를 열었다고 믿고 다른
    내용을 읽는다. (재시작 트리거가 걸린 매크로나, 본체와 AI 실행이 함께
    실패할 때 실제로 겹친다.)"""
    now = time.time()
    with tempfile.TemporaryDirectory() as folder:
        first = failure_package.build(
            _failure(at=now, why="첫 번째 실패"), engine=_FakeEngine(),
            execution_log=[], data_dir=folder)
        second = failure_package.build(
            _failure(at=now, why="두 번째 실패"), engine=_FakeEngine(),
            execution_log=[], data_dir=folder)
        assert first["folder"] != second["folder"], "같은 폴더에 덮어썼습니다"
        with open(first["failure_json"], encoding="utf-8") as handle:
            assert json.load(handle)["failure"]["why"] == "첫 번째 실패"
        with open(second["failure_json"], encoding="utf-8") as handle:
            assert json.load(handle)["failure"]["why"] == "두 번째 실패"


# ── 정리 실패가 멀쩡한 패키지를 버리던 것 ────────────────────────────────────
def test_오래된_것_정리에_실패해도_방금_만든_패키지를_버리지_않는다():
    """예전에는 _prune이 os.listdir만 감싸고 있었다. 정리 도중 폴더 하나가
    사라지면 정렬에 쓰는 getmtime이 OSError를 냈고, 그것이 build의 바깥
    except까지 올라가 **방금 다 만든 패키지를 실패로 보고**했다.
    실측: 세 파일이 다 만들어져 있는데 build()가 None을 돌려줬다 - 그러면
    화면에 [열기] 버튼이 안 붙어서 사용자는 그 패키지가 있는 줄도 모른다."""
    original = os.path.getmtime

    def exploding_getmtime(path):
        raise OSError("폴더가 방금 사라졌습니다")

    with tempfile.TemporaryDirectory() as folder:
        os.path.getmtime = exploding_getmtime
        try:
            result = failure_package.build(
                _failure(), engine=_FakeEngine(), execution_log=[], data_dir=folder)
        finally:
            os.path.getmtime = original
        assert result, "정리에 실패했다고 멀쩡한 패키지를 버렸습니다"
        assert os.path.isfile(result["failure_json"])
        assert os.path.isfile(result["report"])
