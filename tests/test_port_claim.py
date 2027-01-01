# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""**포트를 확인만 하고 놓지 않는가.**

Ornel 두 개가 거의 동시에 켜지면(AI 앱 두 개가 각각 깨우는 경우가 실제로 있었다) 둘 다
"8000이 비었다"를 보고 진행할 수 있었다. 확인용 소켓을 닫은 뒤 uvicorn이 나중에 다시
잡는 구조였기 때문이다. 진 쪽은 데몬 스레드 안에서 서버가 조용히 죽고, **이긴 쪽 서버에
붙은 창**을 띄웠다. 창 두 개가 같은 엔진을 조작하는 상태다.

여기서는 main_app.py를 통째로 불러오지 않는다(DPI 설정·전역 훅 같은 시작 부작용이 있다).
필요한 함수 세 개의 원본만 떼어내 실제 소켓으로 확인한다.
"""
import ast
import contextlib
import io
import os
import shutil
import socket
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WANTED = ("_claim_port", "_claim_free_port",
           "_instance_key", "_data_dir", "_runtime_port_path",
           "_write_runtime_port", "_read_runtime_port", "_claim_single_instance")


def _load():
    """main_app.py에서 포트 관련 함수만 떼어내 실행 가능한 형태로 돌려준다."""
    src = io.open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    picked = [n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name in _WANTED]
    assert len(picked) == len(_WANTED), [n.name for n in picked]

    ns = {"APP_HOST": "127.0.0.1", "APP_PORT": 0, "DEFAULT_PORT": 8000,
          "os": os, "base_dir": ROOT}
    exec(compile(ast.Module(body=picked, type_ignores=[]), "main_app.py", "exec"), ns)
    return ns


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_자리를_잡으면_소켓을_쥔_채로_돌려준다():
    ns = _load()
    port = _free_port()
    sock = ns["_claim_port"](port)
    try:
        assert sock is not None
        assert sock.getsockname()[1] == port
    finally:
        sock.close()


def test_쥐고_있는_동안_두_번째_인스턴스는_들어오지_못한다():
    ns = _load()
    port = _free_port()
    first = ns["_claim_port"](port)
    try:
        assert first is not None, "첫 번째가 위치를 못 잡았다"
        second = ns["_claim_port"](port)
        assert second is None, "확인과 위치 잡기 사이에 틈이 남아 있다"
    finally:
        first.close()


def test_못_잡은_소켓은_새지_않는다():
    ns = _load()
    port = _free_port()
    holder = ns["_claim_port"](port)
    try:
        before = len(_open_sockets())
        for _ in range(20):
            assert ns["_claim_port"](port) is None
        assert len(_open_sockets()) <= before, "실패한 소켓을 닫지 않고 있다"
    finally:
        holder.close()


def _open_sockets():
    import gc
    return [o for o in gc.get_objects()
            if isinstance(o, socket.socket) and o.fileno() != -1]


def test_물러날_포트도_쥔_채로_돌려준다():
    ns = _load()
    port, sock = ns["_claim_free_port"]()
    try:
        assert sock is not None and 8010 <= port < 8060
        assert ns["_claim_port"](port) is None, "물러난 포트를 남에게 내주고 있다"
    finally:
        if sock:
            sock.close()


def test_자물쇠는_같은_저장_폴더에_두_번_잡히지_않는다():
    """단일 실행 판단은 포트가 아니라 자물쇠가 한다.

    포트로 판단하던 시절에는 exe 두 개를 동시에 띄우면 8000과 8010에 하나씩,
    **엔진이 둘인 Ornel 두 개**가 떴다(실측). 먼저 켜진 쪽이 자리는 잡았지만 아직
    대답할 준비가 안 된 찰나를 "남의 프로그램"으로 오인했기 때문이다.
    자물쇠는 만드는 순간이 곧 잡는 순간이라 그 찰나가 없다.
    """
    with _temp_data_dir() as _:
        first = _load()
        assert first["_claim_single_instance"] is not None
        assert first["_claim_single_instance"]() is True

        second = _load()      # 같은 저장 폴더를 보는 다른 프로세스인 셈
        assert second["_claim_single_instance"]() is False, "두 번째 인스턴스가 통과했다"

        _release(first)
        # 놓고 나면 다시 잡을 수 있어야 한다 - 남은 자물쇠 때문에 앱이 안 켜지면 안 된다
        third = _load()
        assert third["_claim_single_instance"]() is True
        _release(third)


def test_저장_폴더가_다르면_서로를_막지_않는다():
    """막아야 하는 것은 "Ornel 두 개"가 아니라 "같은 저장 폴더를 건드리는 엔진 두 개"다."""
    with _temp_data_dir("a"):
        a = _load()
        assert a["_claim_single_instance"]() is True
    with _temp_data_dir("b"):
        b = _load()
        assert b["_claim_single_instance"]() is True, "폴더가 달라도 서로를 차단하고 있다"
    _release(a)
    _release(b)


def test_실제로_연_포트를_남겨야_나중_프로세스가_찾아온다():
    """8000이 막혀 8010으로 물러난 PC에서, 나중에 켜진 쪽이 어디를 두드릴지 알아야 한다."""
    with _temp_data_dir():
        ns = _load()
        assert ns["_read_runtime_port"]() == 8000, "파일이 없으면 선호 포트여야 한다"
        ns["_write_runtime_port"](8017)
        assert _load()["_read_runtime_port"]() == 8017


def test_포트_파일이_깨져_있어도_시작을_막지_않는다():
    with _temp_data_dir():
        ns = _load()
        path = ns["_runtime_port_path"]()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        for junk in ("", "   ", "abc", "-1", "99999"):
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(junk)
            assert ns["_read_runtime_port"]() == 8000, f"{junk!r}에서 이상한 포트를 돌려줬다"


@contextlib.contextmanager
def _temp_data_dir(suffix=""):
    saved = os.environ.get("ORNEL_DATA_DIR")
    tmp = tempfile.mkdtemp(prefix="ornel_lock_" + suffix)
    os.environ["ORNEL_DATA_DIR"] = tmp
    try:
        yield tmp
    finally:
        if saved is None:
            os.environ.pop("ORNEL_DATA_DIR", None)
        else:
            os.environ["ORNEL_DATA_DIR"] = saved
        shutil.rmtree(tmp, ignore_errors=True)


def _release(ns):
    """그 '프로세스'가 끝난 것처럼 자물쇠를 놓는다."""
    import ctypes
    handle = ns.get("_INSTANCE_LOCK")
    if handle:
        ctypes.windll.kernel32.CloseHandle(handle)
        ns["_INSTANCE_LOCK"] = None
