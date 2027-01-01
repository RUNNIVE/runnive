# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 돌린 명령·파일 고치기가 매크로가 되어 **같은 결과**를 내는가, 그리고 하면 안 되는 것은 막는가(2026-12-15)."""
import json

import pytest

import command_shells
from backend import trace_conversion as tc
from backend.computer_use import bridge, outside, replay
from backend.computer_use.ir import make_adapter
from backend.computer_use.ir.model import TraceIR
from backend.simple_workflows import SimpleWorkflowCompiler
from tests.test_replay_shell_and_file import _engine

needs_bash = pytest.mark.skipif(not command_shells.find("bash"), reason="Git Bash가 없는 PC")


def _record(calls, cwd):
    """calls: (도구, 입력[, 오류 글]) → IR"""
    ir = TraceIR("r", "claude_code", "s")
    ad = make_adapter("claude_code", ir)
    ad.feed({"type": "user", "sessionId": "s", "uuid": "u", "timestamp": "2026-12-15T00:00:00Z", "message": {"content": "해 줘"}}, "p", 0, 1)
    for i, (name, inp, *error) in enumerate(calls):
        base = {"sessionId": "s", "timestamp": "2026-12-15T00:00:01Z"}
        ad.feed({**base, "type": "assistant", "cwd": str(cwd),
                 "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}, "p", 0, 1)
        ad.feed({**base, "type": "user", "toolUseResult": {}, "message": {"content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "is_error": bool(error), "content": error[0] if error else "ok"}]}}, "p", 0, 1)
    ad.finish()
    return ir


def _convert(ir, accept=True):
    ir02 = bridge.to_conversion_ir([{"id": "x", "role": "external", "events": ir.events}], provider=ir.provider)
    dec = {e["native_id"]: {"use": "shell", "command_sha": outside.digest(e)} for e in outside.events_of({"events": ir.events})}
    return tc.convert(ir02, dec if accept else {})


def _play(conversion, tmp_path):
    """간단 단계 → 매크로 → 엔진의 실제 실행기. 사람 확인 단계는 건너뛴다(물었다는 것만 센다)."""
    data = SimpleWorkflowCompiler(str(tmp_path)).compile("x", conversion["steps"])["data"]
    eng = _engine()
    for aid in data["action_order"]:
        action = data["actions"][aid]
        if action["type"] == "run_command":
            eng._run_command(action)
        elif action["type"] == "file_op":
            eng._file_operation(action)
    return eng


@needs_bash
def test_명령과_파일_고치기가_같은_결과를_낸다(tmp_path):
    ir = _record([
        ("Write", {"file_path": str(tmp_path / "a.js"), "content": "const x = `${HOME} ${이름}`;\nlet n = 1;\n"}),
        ("Edit", {"file_path": str(tmp_path / "a.js"), "old_string": "let n = 1;", "new_string": "let n = `${x}`;"}),
        ("Bash", {"command": "V=가; printf '%s' \"${V}나 ${NONE:-기본}\" > b.txt\ncat a.js | wc -l > c.txt"}),
        ("Bash", {"command": "false", "timeout": 5000}, "Exit code 1"),
        ("Bash", {"command": "echo 끝 > d.txt"}),
    ], tmp_path)
    got = _convert(ir)
    assert got["ready"], got["blockers"]
    assert {r["replay"] for r in got["actions"]} == {replay.EXACT}
    eng = _play(got, tmp_path)
    assert (tmp_path / "a.js").read_bytes() == "const x = `${HOME} ${이름}`;\nlet n = `${x}`;\n".encode()
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "가나 기본"
    assert (tmp_path / "c.txt").read_text().strip() == "2"
    assert (tmp_path / "d.txt").exists()                      # AI 때도 실패한 명령에서 멈추지 않는다
    assert len(eng.failures) == 1 and eng.failures[0][0].startswith("command")      # false 하나뿐


def test_내용을_보기_전에는_저장되지_않는다(tmp_path):
    got = _convert(_record([("Bash", {"command": "make build"})], tmp_path), accept=False)
    row = got["actions"][0]
    assert not got["ready"] and row["blocking"] and row["outcome"] == "excluded" and row["replay"] == replay.EXACT


def test_파일_내용이_달라지면_고른_것이_무효다(tmp_path):
    ir = _record([("Write", {"file_path": str(tmp_path / "a"), "content": "1"})], tmp_path)
    ir02 = bridge.to_conversion_ir([{"id": "x", "role": "external", "events": ir.events}], provider=ir.provider)
    sha = outside.digest(ir.events[0])
    ir02["events"][0]["files"][0]["content"] = "2"
    with pytest.raises(tc.TraceConversionError):
        tc.convert(ir02, {"t0": {"use": "shell", "command_sha": sha}})


@pytest.mark.parametrize("command", [
    "rm -rf build", "cd x && rm a.txt", "Remove-Item C:/a -Recurse", "git push origin main", "git reset --hard", "gh pr merge 3",
    "curl -X POST https://example.com -d @a.json", "npm publish", "taskkill /f /im a.exe", "python -c \"import shutil; shutil.rmtree('a')\"",
    "find . -name '*.tmp' -delete", "Invoke-RestMethod https://a -Method Post", "psql -c 'DROP TABLE a'", "/bin/rm a", "x=$(rm a)"])
def test_되돌릴_수_없어_보이면_앞에서_사람에게_묻는다(command, tmp_path):
    got = _convert(_record([("Bash", {"command": command})], tmp_path))
    ask, run = got["steps"]
    assert ask["do"] == "agent_decision" and ask["ask"] == ["human"] and ask["on_timeout"] == "stop"
    assert run["do"] == "shell"


@pytest.mark.parametrize("command", ["npm test", "python build.py", "git commit -m 'remove old'", "mkdir a", "pip install x"])
def test_흔한_명령마다_묻지는_않는다(command, tmp_path):
    assert [s["do"] for s in _convert(_record([("Bash", {"command": command})], tmp_path))["steps"]] == ["shell"]


@pytest.mark.parametrize("command,reads", [
    ("git status", True), ("ls -la | head -5", True), ("grep -rn 'a;b > c' src 2>/dev/null | wc -l", True), ("cd a && git log --oneline", True),
    ("cat a\ngit diff", True), ("Get-Content a.txt | Select-Object -First 3", True),
    ("cat a > b", False), ("git commit -m x", False), ("ls; make", False), ("echo $(rm a)", False), ("sort a -o a", False),
    ("git branch x", False), ("git -c core.pager=x log", False), ("cat <<E\nx\nE", False), ("sed -i s/a/b/ f", False),
    ("uniq a b", False), ("ls &", False), ("rg --pre x y", False), ("", False), ("grep x && npm i", False), ("echo \"$(rm a)\"", False)])
def test_읽기만_하는_명령은_확실할_때만(command, reads):
    assert outside.reads_only(command) is reads


@pytest.mark.parametrize("text", [
    "export KEY=sk-abcdefghij0123456789", "git clone https://me:ghp_secret12@github.com/a/b", "curl -H 'Authorization: Bearer abcdefghijklmnopqrstuvwxyz'",
    "mysql --password hunter22", "PASSWORD='hunter22'"])
def test_비밀_값은_매크로에_남기지_않는다(text, tmp_path):
    for call in (("Bash", {"command": text}), ("Write", {"file_path": str(tmp_path / "a"), "content": text})):
        got = _convert(_record([call], tmp_path))
        assert got["actions"][0]["status"] == "unresolved" and got["actions"][0]["replay"] == replay.REASK
        assert text not in json.dumps(got["steps"], ensure_ascii=False)


def test_보통_명령을_비밀로_보지_않는다():
    for text in ("npm install --save-dev x", "echo $TOKEN", "curl -H \"Authorization: Bearer $TOKEN\" https://a", "password = input()", "git log --token-count"):
        assert not outside.has_secret(text), text


def test_거절한_명령과_실패한_파일_고치기는_재생하지_않는다(tmp_path):
    got = _convert(_record([
        ("Bash", {"command": "rm a"}, "The user doesn't want to proceed with this tool use."),
        ("Edit", {"file_path": str(tmp_path / "a"), "old_string": "x", "new_string": "y"}, "String to replace not found"),
        ("Bash", {"command": "make"})], tmp_path))
    assert [r["replay"] for r in got["actions"]] == [replay.SKIP, replay.SKIP, replay.EXACT]


def test_셸을_모르거나_경로가_불확실하면_옮기지_않는다():
    assert "셸" in outside.problem({"command": "x", "shell": "?"})
    assert outside.problem({"files": [{"op": "delete", "path": "a.txt"}]})
    assert outside.problem({"files": [{"op": "edit", "path": "C:/a", "edits": [{"old": "", "new": "x"}]}]})
    assert outside._absolute("/c/a/b.txt", None) == "C:\\a\\b.txt"
    assert outside._absolute("b.txt", "C:\\a") == "C:\\a\\b.txt"
    assert outside._absolute("/etc/hosts", "C:\\a") is None


def test_뒤에서_돌린_명령은_기다리지_않는다(tmp_path):
    got = _convert(_record([("Bash", {"command": "npm run dev", "run_in_background": True})], tmp_path))
    assert got["steps"][0]["wait"] is False


def test_사람에게_보이는_글에는_할_일이_모두_있다(tmp_path):
    ir = _record([("Bash", {"command": "make"}), ("Write", {"file_path": str(tmp_path / "a"), "content": "내용1"}),
                  ("Edit", {"file_path": str(tmp_path / "a"), "old_string": "옛것", "new_string": "새것"}), ("Bash", {"command": "rm b"})], tmp_path)
    text = outside.shown(outside.events_of({"events": ir.events}))
    for word in ("make", "내용1", "옛것", "새것", "rm b", "⚠️", "[4/4]", "Git Bash"):
        assert word in text


# ---------------------------------------------------------------- 화면에서 누르는 순서 그대로
def _mixed(env, sid, calls):
    """메모장 작업 끝에 명령·파일 고치기가 이어진 기록."""
    from tests import cu_fixtures as fx
    from tests.test_cu_promote import NOTE
    import os
    built = fx.claude(sid, fx.expand(NOTE))
    last = built.lines[-1]
    for i, (name, inp) in enumerate(calls):
        base = {k: last[k] for k in ("sessionId", "timestamp") if k in last}
        built.lines.append({**base, "type": "assistant", "cwd": env.root, "message": {
            "role": "assistant", "content": [{"type": "tool_use", "id": f"toolu_x{i}", "name": name, "input": inp}]}})
        built.lines.append({**base, "type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"toolu_x{i}", "content": "ok"}]}})
    fx.write(os.path.join(env.env["CLAUDE_CONFIG_DIR"], "projects", "p", sid + ".jsonl"), built.lines)
    return env.open("claude_code", sid)


def test_검토에서_내용을_보고_고르면_묶인_것이_모두_저장된다():
    from tests.test_cu_promote import Env
    from backend.computer_use import review as rv
    env = Env()
    rid, out = _mixed(env, "w1", [("Bash", {"command": "make a"}), ("Read", {"file_path": "C:\\a"}),
                                  ("Write", {"file_path": "C:\\일\\a.txt", "content": "내용${x}"}),
                                  ("mcp__x__send", {"to": "a"}), ("Bash", {"command": "rm b.txt"})])
    select = {"task_id": out["tasks"][-1]["id"]}
    view = env.lib.review(rid, select)
    step = next(s for s in view["steps"] if s.get("shell"))
    assert step["shell"] == {"count": 3, "danger": 1, "rest": 1} and step["blocking"] and step["irreversible"]
    assert "shell" in step["options"] and "accept" not in step["options"]        # 안 보고는 못 넘어간다
    shown = env.lib.review_reveal(rid, step["id"], "command")
    assert all(w in shown["command"] for w in ("make a", "내용${x}", "rm b.txt"))
    with pytest.raises(rv.ReviewError):
        env.lib.review_decide(rid, select, step["id"], {"shell": "다른 내용"})
    # 옮길 수 없는 것이 함께 있으면 '빼기'까지 골라야 끝난다
    view = env.lib.review_decide(rid, select, step["id"], {"shell": shown["seen"]})
    assert next(s for s in view["steps"] if s["id"] == step["id"])["blocking"]
    view = env.lib.review_decide(rid, select, step["id"], {"shell": shown["seen"], "rest": "drop"})
    assert not next(s for s in view["steps"] if s["id"] == step["id"])["blocking"]
    env.decide_all(rid, select)
    built = env.lib.review_build(rid, select, "이름", env.store)
    actions = list(built["data"]["actions"].values())
    assert [a["command"] for a in actions if a["type"] == "run_command"] == ["make a", "rm b.txt"]
    assert next(a for a in actions if a["type"] == "file_op")["content"] == "내용${}{x}"
    stored = json.dumps(env.lib.store.load_record(rid), ensure_ascii=False)
    assert "make a" not in stored and "내용" not in stored                         # 목록 자료에는 지문만


def test_화면_조작이_없는_대화도_작업이_되고_읽기만_한_요청은_빠진다(tmp_path):
    from backend.computer_use import analysis as an
    ir = _record([("Bash", {"command": f"make {i}"}) for i in range(23)], tmp_path)
    result = an.analyze(ir)
    steps = [s for t in result["tasks"] for s in t["steps"]]
    assert sum(len(s["events"]) for s in steps) == 23 and max(len(s["events"]) for s in steps) == an.MAX_WORK_STEP
    assert an.analyze(ir, include_work=False)["hidden_turns"] == 1
    assert an.analyze(_record([("Bash", {"command": "git status"})], tmp_path))["tasks"] == []


# ---------------------------------------------------------------- 줄여서 옮기지 않기
def _action(**event):
    return tc.convert({"events": [{"id": "a", "seq": 1, "class": "action", **event}], "frames": {}})


def test_양을_모르는_스크롤과_꺾인_끌기는_비슷하게_흉내_내지_않는다():
    for extra in ({"unit": "pixel"}, {"amount": 2.5}, {"amount": -1}, {"amount": 0}):
        row = _action(kind="pointer.scroll", direction="down", target={}, **extra)["actions"][0]
        assert row["status"] == "unresolved", extra
    known = _action(kind="pointer.scroll", direction="down", target={}, amount=None)
    assert any("3칸" in w for w in known["warnings"])
    assert _action(kind="pointer.drag", target={}, path_points=3)["actions"][0]["status"] == "unresolved"


def test_이미_찾기를_켠_사람에게_새_AI를_몰래_켜지_않는다(tmp_path):
    from backend.computer_use.store import CUStore
    store = CUStore(str(tmp_path / "new"))
    assert store.load_settings()["providers"]["antigravity"] is True            # 처음 켜는 사람은 안내에서 본다
    old = CUStore(str(tmp_path / "old"))
    old.save_settings({"schema": 1, "enabled": True, "providers": {"claude_code": True, "codex": True}, "range_days": 30})
    assert CUStore(str(tmp_path / "old")).load_settings()["providers"]["antigravity"] is False


def test_섞인_대화에서_명령만_한_요청도_켜면_보인다():
    from tests.test_cu_promote import Env, NOTE
    from tests import cu_fixtures as fx
    env = Env()
    built = fx.claude("w2", fx.expand(NOTE + [{"turn": "이번엔 빌드해 줘"}, {"shell": True}]))
    for line in built.lines:                        # 읽기뿐인 echo를 진짜 일로
        for b in (line["message"]["content"] if isinstance(line.get("message", {}).get("content"), list) else []):
            if b.get("name") == "Bash":
                b["input"]["command"] = "make"
    import os
    fx.write(os.path.join(env.env["CLAUDE_CONFIG_DIR"], "projects", "p", "w2.jsonl"), built.lines)
    rid, out = env.open("claude_code", "w2")
    assert out["summary"]["work_turns"] == 1
    env.lib.update(rid, show_work=True)
    again = env.lib.open_record(rid)
    assert again["summary"]["work_turns"] == 0 and len(again["tasks"]) == len(out["tasks"]) + 1


def test_작업_폴더가_주소로_적혀_있어도_경로로_읽는다():
    from backend.computer_use.ir.codex import _folder
    assert _folder("file:///C:/a%20b/%ED%95%9C%EA%B8%80") == "C:/a b/한글"
    assert _folder("file://server/share/a") == "//server/share/a"
    assert _folder("C:\\a%20b") == "C:\\a%20b" and _folder(None) is None and _folder("") is None


# ---------------------------------------------------------------- 사람이 ▶를 누른 것과 같은 실행
@needs_bash
@pytest.mark.parametrize("yes", [True, False])
def test_되돌릴_수_없는_명령은_예일_때만_실행된다(yes, tmp_path):
    from backend.judgment_desk import HumanJudgmentDesk
    from macro_core import MacroEngine
    from tests.test_typed_judgment import _macro, _wait
    (tmp_path / "b.txt").write_text("x")
    got = _convert(_record([("Bash", {"command": "echo 1 > a.txt"}), ("Bash", {"command": "rm b.txt"}),
                            ("Bash", {"command": "echo 1 > c.txt"})], tmp_path))
    work = tmp_path / "macro"
    work.mkdir()
    _data, path = _macro(got["steps"], str(work))
    eng = MacroEngine()
    eng.update_status = lambda m: None
    desk = HumanJudgmentDesk()
    eng.human_judgment_callback = desk.publisher(eng, source="시험")
    assert eng.load_from_file(path)
    eng.start_macro()
    asked = _wait(desk.pending, 20)
    assert (tmp_path / "a.txt").exists() and (tmp_path / "b.txt").exists()      # 묻는 동안에는 지우지 않는다
    desk.answer(asked["request_id"], value=yes)
    _wait(lambda: not eng.is_running, 20)
    assert (tmp_path / "b.txt").exists() is not yes
    assert (tmp_path / "c.txt").exists() is yes                                 # 아니오면 거기서 멈춘다


# ---------------------------------------------------------------- 5차 디버깅(2026-12-22): 흔한 다른 모양으로도 같은 약속
@pytest.mark.parametrize("command", [
    "git -C C:/repo push", 'git -C "C:/my repo" push origin main', "git -c user.name=x push", "git -C /c/r reset --hard", "gh pr --repo a/b merge 3",
    "gh -R a/b pr merge 3", "curl -sX POST https://a", 'curl -X "POST" https://a', "curl https://a \\\n  -X POST", "curl https://a --json '{}'",
    "Invoke-RestMethod https://a `\n  -Method Post", "npm --prefix app publish", "ri a", "git checkout HEAD -- a.py", "git checkout -f", "git commit --amend",
    "git tag -d v1", "robocopy a b /MIR", "python -c \"import httpx; httpx.post('https://a')\""])
def test_옵션이_끼거나_줄을_나눠_써도_앞에서_묻는다(command):
    assert outside.danger({"command": command})


@pytest.mark.parametrize("command", [
    "git -C r status", 'git -C r commit -m "push later"', "curl -X GET https://a", "curl -sSfL https://a -o a", "curl -D - https://a",
    "git checkout --track origin/x", "git branch --list", "docker run -u 1000:1000 x"])
def test_비슷하게_생긴_안전한_명령은_묻지_않는다(command):
    assert outside.danger({"command": command}) is None


@pytest.mark.parametrize("text", [
    'export OPENAI_API_KEY="abcdef123456"', "OPENAI_API_KEY=abcdef123456 node a.js", "$env:DB_PASSWORD = 'hunter2222'", "DB_PASSWORD=hunter2222\nPORT=1",
    '{"access_token": "abcdef123456"}', '"accessToken": "abcdef1234"', "curl -d '{\\\"password\\\":\\\"hunter2222\\\"}' https://a", "curl -u admin:hunter2222 https://a",
    'curl -H "Authorization: Basic YWRtaW46aHVudGVyMjI="', 'curl -H "X-Api-Key: abcdef1234567890"', "mysql -u root -phunter2222",
    "docker login -u a -p hunter2222", "net user bob hunter2222", 'tool --password "hunter2222"'])
def test_이름이_길거나_따옴표가_없어도_비밀을_알아본다(text):
    assert outside.has_secret(text)


@pytest.mark.parametrize("text", [
    "API_KEY=%KEY% x", "PASSWORD=${PW} x", "TOKEN=$(cat x) y", 'API_KEY = os.environ["API_KEY"]', "MAX_TOKENS=100000 node a", "f(token=self.token)",
    'curl -u "$U:$P" https://a', 'docker login -u a -p "$PW"', "docker login -u a --password-stdin", "password: string"])
def test_다른_곳에서_가져오는_값은_비밀이_아니다(text):
    assert not outside.has_secret(text)


@pytest.mark.parametrize("command,reads", [
    ('echo "$X\'s dir"; rm -rf build; echo "it\'s $y"', False), ("echo don\\'t; rm x; echo don\\'t", False), ("ls # it's\nrm x # it's", False),
    ('echo "it\'s"; ls', True), ('echo "$X"; ls', True), ('grep "a b" x | head', True)])
def test_따옴표에_속아_지우는_명령을_읽기로_보지_않는다(command, reads):
    assert outside.reads_only(command) is reads


def test_아주_긴_글에서도_금방_끝난다():
    """식의 갈래가 겹치면 끝나지 않는다. 넉넉히 10초 - 여기서는 모두 합쳐 1초쯤이다."""
    import time
    began = time.perf_counter()
    for text in ("git " + "--no-pager " * 5000, "git " + "-C a " * 12000, "git -C " + "=" * 50000, "npm " + "-C a " * 12000, "curl x " * 8000,
                 "git checkout " + " " * 50000, "A_" * 50000, "password= " * 6000, "mysql a " * 7000):
        outside.danger({"command": text})
        outside.has_secret(text)
        outside.reads_only(text)
    assert time.perf_counter() - began < 10


@pytest.mark.parametrize("event,seconds", [
    ({}, 120), ({"dur_ms": 5000}, 120), ({"dur_ms": 100_000}, 300), ({"dur_ms": 9_000_000}, 7200),       # 기록에 제한 시간이 없다
    ({"timeout_s": 600, "dur_ms": 5000}, 600), ({"timeout_s": 120, "dur_ms": 110_000}, 330),
    ({"timeout_s": 120, "dur_ms": 120_000, "status": "error"}, 120)])                                     # 그 제한에 걸렸을 수 있다
def test_오래_걸린_명령을_30초에_끊지_않는다(event, seconds):
    step, = outside.steps({"command": "python build.py", "shell": "powershell", "status": "ok", **event})
    assert step["timeout_seconds"] == seconds


def test_기록에서_걸린_시간이_매크로까지_간다():
    ir = TraceIR("r", "codex", "s")
    adapter = make_adapter("codex", ir)
    adapter.line_session = lambda obj: "s"
    adapter.feed({"type": "event_msg", "timestamp": "2026-12-22T00:00:00Z", "payload": {
        "type": "item_completed", "turn_id": "t", "started_at_ms": 1_000_000, "completed_at_ms": 1_100_000,
        "item": {"type": "CommandExecution", "id": "a", "command": "python build.py", "shell": "powershell", "cwd": "C:\\일", "status": "completed",
                 "exit_code": 0}}}, "x", 0, 1)
    adapter.finish()
    assert _convert(ir)["steps"][0]["timeout_seconds"] == 300


def test_돌다가_실패한_명령을_허락되지_않은_것으로_보지_않는다(tmp_path):
    ir = _record([("Bash", {"command": "python patch.py"}, "Exit code 1\npatched a.py\nPermissionError: Permission denied: 'b.py'"),
                  ("Bash", {"command": "python other.py"}, "Permission for this action was denied by the user")], tmp_path)
    assert [e["status"] for e in ir.events] == ["error", "denied"]
    step, = _convert(ir)["steps"]
    assert step["command"] == "python patch.py" and step["on_error"] == "continue"


def test_셸이_받지_못할_만큼_긴_명령은_가져올_때_알린다():
    for shell, size, fits in (("cmd", 7900, True), ("cmd", 8100, False), ("powershell", 31_000, True), ("powershell", 33_000, False), ("bash", 50_000, True)):
        assert (outside.problem({"command": "a" * size, "shell": shell}) is None) is fits, (shell, size)
    assert outside.problem({"command": '"' * 20_000, "shell": "powershell"})          # 따옴표는 넘길 때 두 배가 된다
