# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""PC 안 AI(local_ai) 판단 실행기 - Ollama 방식 주소에 묻고, 화면이 PC 밖으로 나가지 않는다.

지키는 것:
  - 주소는 이 PC(127.0.0.1·::1)만. localhost는 127.0.0.1로 바꾼다. 경로·계정이 붙은 주소도 거절.
  - 윈도우·환경 변수 프록시를 쓰지 않고, 다른 주소로 넘기는 응답(리다이렉트)을 따르지 않는다.
  - 그림을 못 보는 모델은 판단에 묻지 않는다(못 보면서 답을 지어내지 않게).
  - 답은 다른 실행기와 같은 JSON 모양(answer·cannot_decide·reason)으로 받는다.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import judgment
import script_format
from backend import headless_judge as hj


class _FakeOllama:
    def __init__(self, *, models=("gemma3:latest",), capabilities=("completion", "vision"), answer=None,
                 redirect_chat=False):
        self.requests = []
        self.models = list(models)
        self.capabilities = list(capabilities)
        self.answer = answer if answer is not None else {"answer": True, "cannot_decide": False, "reason": "보임"}
        self.redirect_chat = redirect_chat
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, body, headers=None):
                data = json.dumps(body).encode("utf-8")
                self.send_response(code)
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.requests.append(("GET", self.path, None))
                if self.path == "/api/version":
                    self._send(200, {"version": "0.9.0"})
                elif self.path == "/api/tags":
                    self._send(200, {"models": [{"name": m, "model": m} for m in fake.models]})
                else:
                    self._send(404, {"error": "없음"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                fake.requests.append(("POST", self.path, body))
                if self.path == "/api/show":
                    self._send(200, {"capabilities": fake.capabilities})
                elif self.path == "/api/chat" and fake.redirect_chat:
                    self._send(307, {}, {"Location": "http://example.com/api/chat"})
                elif self.path == "/api/chat":
                    self._send(200, {"message": {"role": "assistant", "content": json.dumps(fake.answer)}})
                else:
                    self._send(404, {"error": "없음"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def ollama():
    fakes = []

    def make(**kw):
        fake = _FakeOllama(**kw)
        fakes.append(fake)
        return fake
    yield make
    for fake in fakes:
        fake.close()


def _judge(fake, model="gemma3", enabled=True):
    settings = {"local_ai": {"enabled": enabled, "url": fake.url, "model": model}}
    return hj.HeadlessJudge(lambda: settings, capture=lambda region: b"\x89PNG-fake")


PAYLOAD = {"checkpoint_id": "c", "prompt": "팝업이 표시됐나?", "output": {"type": "boolean"},
           "choices": ["예", "아니오"], "variables": {}}


@pytest.mark.parametrize("raw, expected", [
    ("", "http://127.0.0.1:11434"),
    ("127.0.0.1:11434", "http://127.0.0.1:11434"),
    ("http://localhost:1234", "http://127.0.0.1:1234"),
    ("http://[::1]:11434/", "http://[::1]:11434"),
])
def test_이_PC_주소만_받는다(raw, expected):
    assert hj.local_base_url(raw) == expected


@pytest.mark.parametrize("raw", [
    "http://192.168.0.5:11434", "https://ollama.example.com", "http://127.0.0.1.example.com:11434",
    "http://user:pw@127.0.0.1:11434", "http://127.0.0.1:11434/api", "ftp://127.0.0.1", "http://127.0.0.1:99999",
])
def test_다른_곳을_가리키는_주소는_거절한다(raw):
    with pytest.raises(hj.JudgeError):
        hj.local_base_url(raw)


def test_판단을_PC_안_AI에게_묻고_그림과_답_모양을_보낸다(ollama, monkeypatch):
    # 프록시 설정이 있어도 쓰지 않는다 - 썼다면 없는 주소라 실패한다.
    monkeypatch.setenv("HTTP_PROXY", "http://10.255.255.1:9")
    monkeypatch.setenv("http_proxy", "http://10.255.255.1:9")
    fake = ollama()
    judge = _judge(fake)
    assert judge.available("local_ai")
    status, value, reason = judge.ask("local_ai", dict(PAYLOAD))
    assert (status, value, reason) == ("decided", True, "보임")
    (_m, _p, chat), = [r for r in fake.requests if r[1] == "/api/chat"]
    assert chat["model"] == "gemma3" and chat["stream"] is False and chat["options"]["temperature"] == 0
    assert chat["format"] == hj.answer_schema({"type": "boolean"})
    assert chat["messages"][0]["images"] and "팝업이 표시됐나?" in chat["messages"][0]["content"]


def test_다른_주소로_넘기는_응답은_따르지_않는다(ollama):
    fake = ollama(redirect_chat=True)
    with pytest.raises(hj.JudgeError, match="거절"):
        _judge(fake).ask("local_ai", dict(PAYLOAD))


def test_그림을_못_보는_모델은_판단에_묻지_않는다(ollama):
    fake = ollama(capabilities=("completion",))
    judge = _judge(fake)
    info = judge.check("local_ai")
    assert info["logged_in"] and info["vision"] is False and "이미지를 볼 수 없어" in info["detail"]
    with pytest.raises(hj.JudgeError, match="이미지를 볼 수 없습니다"):
        judge.ask("local_ai", dict(PAYLOAD))
    assert not [r for r in fake.requests if r[1] == "/api/chat"]
    # 글만 묻는 일(말로 만들기)에는 쓸 수 있다
    fake.answer = {"ok": True}
    assert judge.ask_text("local_ai", "안녕", {"type": "object"}) == {"ok": True}


def test_모델이_없거나_꺼져_있으면_쓸_수_없다고_알린다(ollama):
    fake = ollama(models=("llama3.2:latest",))
    info = _judge(fake).check("local_ai")
    assert info["installed"] and not info["logged_in"] and "ollama pull gemma3" in info["detail"]
    assert "llama3.2:latest" in info["models"]
    url = fake.url
    fake.close()
    settings = {"local_ai": {"enabled": True, "url": url, "model": "gemma3"}}
    down = hj.HeadlessJudge(lambda: settings).check("local_ai")
    assert not down["installed"] and "Ollama" in down["detail"]
    assert not hj.HeadlessJudge(lambda: settings).available("local_ai")


def test_판단_못_함과_꺼진_설정(ollama):
    fake = ollama(answer={"answer": False, "cannot_decide": True, "reason": "흐림"})
    assert _judge(fake).ask("local_ai", dict(PAYLOAD))[0] == "cannot_decide"
    assert not _judge(fake, enabled=False).available("local_ai")


def test_판단_단계와_스크립트에_적을_수_있다():
    assert judgment.normalize_executors(["local_ai", "human"]) == ["local_ai", "human"]
    data = script_format.parse_script(
        'version 2\ncondition "팝업" agent "팝업?" ask=local_ai,human\ncycle "c":\n    launch "열기" "notepad.exe"\n',
        assets_dir=None)
    assert data["conditions"][0]["agent_executors"] == ["local_ai", "human"]
    assert "ask=local_ai,human" in script_format.generate_script(data, assets_dir=None)


def test_설정_저장은_이_PC_주소만_받는다(monkeypatch, tmp_path):
    import backend.server as srv
    monkeypatch.setattr(srv, "HEADLESS_JUDGE_PATH", str(tmp_path / "headless_judge.json"))
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "_HEADLESS_JUDGE", hj.HeadlessJudge(srv._load_headless_judge_settings,
                                                                 local_http=lambda *a, **k: {}))
    bad = srv.headless_judge_save(srv.HeadlessJudgeSettingsRequest(provider="local_ai", url="http://10.0.0.2:11434"), None)
    assert bad.status_code == 400
    srv.headless_judge_save(srv.HeadlessJudgeSettingsRequest(provider="local_ai", url="localhost:11434", model="gemma3"), None)
    saved = json.loads((tmp_path / "headless_judge.json").read_text(encoding="utf-8"))
    assert saved["local_ai"] == {"url": "http://127.0.0.1:11434", "model": "gemma3"}
    assert srv.headless_judge_save(srv.HeadlessJudgeSettingsRequest(provider="claude_cli", url="x"), None).status_code == 400
