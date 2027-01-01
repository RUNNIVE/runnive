# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""가린 원문(●)을 보고 고친 매크로를 저장해도 진짜 키가 ●로 덮이지 않는다 (2026-12-25 재검토). 값은 가짜다.

AI는 비밀 값을 가린 글을 읽고 그 글을 통째로 돌려보낸다. 확실히 짝지을 수 있으면 원래 값을 되돌리고, 아니면 저장을
거절한다. 되돌린 값은 AI에게 가는 답·미리보기·오류 문장·다음에 읽는 원문에 나가지 않는다.
"""
import json
import os
import re

import pytest

import script_format
from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
from backend.credentials import MASK, MaskedValueError, _scrub_value, mask_typed_secrets, restore_masked
from macro_core import MacroEngine

SECRETS = ["fk9zqw7p", "123456"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def recording(keys, name="녹화", kinds=None, **extra):
    n = len(keys)
    return {"id": name, "name": name, "type": "record", "coord_space": "absolute", "coords": [[5, 5]] * n,
            "buttons": list(kinds or ["key_tap" if k else "left" for k in keys]), "keys": list(keys),
            "intervals": [round(0.1 + i / 100, 2) for i in range(n)], "interval_units": ["s"] * n,
            "durations": [50.0 + i for i in range(n)], "paths": [None] * n, **extra}


def macro(*actions):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.actions = {a["id"]: a for a in actions}
    engine.action_order = list(engine.actions)
    engine.cycles = [{"name": "c", "actions": [engine._make_cycle_step(a) for a in engine.actions], "loop_mode": "once"}]
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    return engine


def mask(data):
    return _scrub_value(mask_typed_secrets(data, SECRETS)[0], SECRETS)


class Desk:
    def __init__(self, folder, ext, *actions):
        self.store = AgentWorkflowStore(str(folder / "saves"), str(folder / "assets"), catalog_path=str(folder / "c.json"))
        self.store.source_masker = lambda data: mask_typed_secrets(data, SECRETS)
        self.store.source_scrub = lambda value: mask(value) if isinstance(value, dict) else _scrub_value(value, SECRETS)
        engine, self.name = macro(*actions), "m." + ext
        os.makedirs(self.store.saves_dir, exist_ok=True)
        engine.save_to_file(os.path.join(self.store.saves_dir, "m.json"))
        if ext == "ams":
            with open(os.path.join(self.store.saves_dir, "m.ams"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write(script_format.generate_script(engine.macro_data_dict(), assets_dir=self.store.assets_dir))

    def read(self):
        source = self.store.get_source(self.name)
        assert not leaks(source), "원문에 비밀 값이 있다"
        return source["script"], source["fingerprint"]

    def disk(self):
        return {a["name"]: a.get("keys") if "keys" in a and a["type"] != "key_down" else a.get("key", a.get("text"))
                for a in self.store.get_data(self.name)["data"]["actions"].values()}

    def edited(self, change):
        """가린 글을 읽어 고친 글."""
        text, fingerprint = self.read()
        data = script_format.parse_script(text, assets_dir=self.store.assets_dir)
        change(data["actions"], data)
        return script_format.generate_script(data, assets_dir=self.store.assets_dir), fingerprint

    def send(self, way, text, fingerprint):
        if way == "전체 저장":
            return self.store.create(self.name, text, overwrite=True, expected_fingerprint=fingerprint)
        return self.store.patch(self.name, text, expected_fingerprint=fingerprint)

    def everything_AI_sees(self, text, fingerprint):
        return [self.store.preview_patch(self.name, text, expected_fingerprint=fingerprint), self.store.validate(text)]


def leaks(value):
    """답 어디에든 비밀 값이 통째로, 또는 한 글자 키로 있나."""
    text = json.dumps(value, ensure_ascii=False, default=str)
    return any(secret in text for secret in SECRETS) or bool(re.search(r"['\"](?:[fkzqwp79])\\?['\"]", text))


def action(actions, name):
    return next(a for a in actions.values() if a["name"] == name)


PLAIN = list("fk9zqw7p")
AGAIN = [*"fk9z", "", *"qw7p"]
DIGITS = [*"123", "tab", *"456"]
WAYS = [("json", "조각"), ("ams", "조각"), ("ams", "전체 저장")]


@pytest.mark.parametrize("ext,way", WAYS)
@pytest.mark.parametrize("keys", [PLAIN, AGAIN, DIGITS], ids=["이어 침", "칸을 다시 누름", "평범한 숫자 두 칸"])
def test_다른_곳만_고쳐_돌려보내면_키는_그대로다(tmp_path, ext, way, keys):
    desk = Desk(tmp_path, ext, recording(keys), {"id": "m", "name": "m", "type": "key_down", "key": "m", "modifiers": []})

    def change(actions, data):
        action(actions, "녹화")["intervals"][0] = 3.0         # 가린 녹화의 대기도 고친다
        action(actions, "m")["key"] = "n"
    text, fingerprint = desk.edited(change)
    assert "●" in text
    shown = desk.everything_AI_sees(text, fingerprint)
    review = desk.store.review_write(desk.name, **({"text": text, "overwrite": True} if way == "전체 저장" else {"patch": text}),
                                     expected_fingerprint=fingerprint)
    assert action(review["after"]["actions"], "녹화")["keys"] == keys, "승인 창에서 실행해 보는 것도 진짜 키여야 한다"
    result = desk.send(way, text, fingerprint)
    assert desk.disk() == {"녹화": keys, "m": "n"}
    assert not leaks([shown, result]), (shown, result)
    desk.read()


@pytest.mark.parametrize("ext,way", WAYS)
def test_나눈_녹화도_글자_하나씩_되돌린다(tmp_path, ext, way):
    desk = Desk(tmp_path, ext, *({"id": f"k{i}", "name": f"키 {i}", "type": "key_down", "key": c, "modifiers": []}
                                 for i, c in enumerate(PLAIN)))
    text, fingerprint = desk.edited(lambda actions, data: data["cycles"][0].update(loop_mode="count", loop_count=3))
    desk.send(way, text, fingerprint)
    assert list(desk.disk().values()) == PLAIN
    # 이름을 바꾸면 여덟 개가 모두 똑같은 ●라 어느 글자인지 모른다.
    text, fingerprint = desk.edited(lambda actions, data: action(actions, "키 3").update(name="딴 이름"))
    with pytest.raises(WorkflowStoreError) as refused:
        desk.send(way, text, fingerprint)
    assert refused.value.code == "masked_value_unclear" and not leaks(str(refused.value))
    assert list(desk.disk().values()) == PLAIN


def drop(rows):
    def change(actions, data):
        a = action(actions, "녹화")
        for field in ("coords", "buttons", "keys", "intervals", "interval_units", "durations", "paths"):
            a[field] = [value for i, value in enumerate(a[field]) if i not in rows]
    return change


def reorder(order):
    def change(actions, data):
        a = action(actions, "녹화")
        for field in ("coords", "buttons", "keys", "intervals", "interval_units", "durations", "paths"):
            a[field] = [a[field][i] for i in order]
    return change


def add(actions, data):
    actions["new"] = dict(recording(["●"], "새 녹화"), id="new")
    data["cycles"][0]["actions"].append({"action_id": "new"})


def insert(actions, data):
    a = action(actions, "녹화")
    for field, value in dict(coords=[5, 5], buttons="key_tap", keys="x", intervals=1, interval_units="s", durations=50, paths=None).items():
        a[field].insert(3, value)


@pytest.mark.parametrize("ext,way", WAYS)
@pytest.mark.parametrize("change", [
    drop([2]), reorder([4, 5, 6, 7, 0, 1, 2, 3]), insert,
    add,
], ids=["하나 뺌", "차례 변경함", "사이에 끼움", "모르는 위치"])
def test_짝을_확신할_수_없으면_저장하지_않는다(tmp_path, ext, way, change):
    desk = Desk(tmp_path, ext, recording(PLAIN))
    text, fingerprint = desk.edited(change)
    before = open(os.path.join(desk.store.saves_dir, desk.name), "rb").read()
    for call in (lambda: desk.send(way, text, fingerprint), lambda: desk.store.preview_patch(desk.name, text),
                 lambda: desk.store.review_write(desk.name, patch=text, expected_fingerprint=fingerprint)):
        with pytest.raises(WorkflowStoreError) as refused:
            call()
        assert refused.value.code == "masked_value_unclear" and "저장하지 않았습니다" in str(refused.value)
        assert not leaks(str(refused.value))
    assert open(os.path.join(desk.store.saves_dir, desk.name), "rb").read() == before


@pytest.mark.parametrize("ext,way", WAYS)
def test_이름만_바꾸거나_베낀_녹화도_내용이_같으면_되돌린다(tmp_path, ext, way):
    desk = Desk(tmp_path, ext, recording(PLAIN), recording(["●", "a"], "점"))
    text, fingerprint = desk.edited(lambda actions, data: action(actions, "녹화").update(name="로그인"))
    desk.send(way, text, fingerprint)
    assert desk.disk()["로그인"] == PLAIN and desk.disk()["점"] == ["●", "a"]


def test_비밀_값을_지우고_참조로_바꾸는_것은_막지_않는다(tmp_path):
    desk = Desk(tmp_path, "ams", recording(["x", *PLAIN, "enter"]))
    text, fingerprint = desk.edited(drop(range(1, 9)))
    desk.send("전체 저장", text, fingerprint)
    assert desk.disk()["녹화"] == ["x", "enter"]


def test_일부러_쓴_점_글자는_막지_않는다(tmp_path):
    dots = recording(["●", "a", "●"], "점")
    for number, others in enumerate(([], [recording(PLAIN)])):         # 가린 것이 없는 매크로 / 다른 녹화에만 있는 매크로
        folder = tmp_path / str(number)
        folder.mkdir()
        desk = Desk(folder, "ams", dots, *others)
        text, fingerprint = desk.edited(lambda actions, data: action(actions, "점").update(
            keys=["●", "b", "●"]))
        desk.send("전체 저장", text, fingerprint)
        assert desk.disk()["점"] == ["●", "b", "●"]
    # 한 녹화에 일부러 쓴 점과 비밀 값이 함께 있어도 제자리로 돌아간다.
    folder = tmp_path / "both"
    folder.mkdir()
    desk = Desk(folder, "ams", recording(["●", "tab", *PLAIN]))
    text, fingerprint = desk.edited(lambda actions, data: action(actions, "녹화")["intervals"].__setitem__(0, 9.0))
    desk.send("전체 저장", text, fingerprint)
    assert desk.disk()["녹화"] == ["●", "tab", *PLAIN]
    result = desk.store.patch(desk.name, 'version 2\n\ncycle "새":\n    key "딴 키" z\n', expected_fingerprint=desk.read()[1])
    assert result["status"] == "patched" and desk.disk()["녹화"] == ["●", "tab", *PLAIN]


@pytest.mark.parametrize("ext,way", WAYS)
def test_직접_적은_비밀_값도_되돌린다(tmp_path, ext, way):
    paste = {"id": "p", "name": "붙여넣기", "type": "paste", "source": "text", "text": "아이디 fk9zqw7p 끝"}
    desk = Desk(tmp_path, ext, paste)
    text, fingerprint = desk.edited(lambda actions, data: data["cycles"][0].update(loop_mode="count", loop_count=3))
    assert MASK in text
    result = desk.send(way, text, fingerprint)
    assert desk.disk() == {"붙여넣기": "아이디 fk9zqw7p 끝"} and not leaks(result)
    text, fingerprint = desk.edited(lambda actions, data: action(actions, "붙여넣기").update(text=MASK + " 새 글"))
    with pytest.raises(WorkflowStoreError) as refused:
        desk.send(way, text, fingerprint)
    assert refused.value.code == "masked_value_unclear"


@pytest.mark.parametrize("ext,way", WAYS)
def test_가린_글자를_다른_칸에_옮겨_적으면_저장하지_않는다(tmp_path, ext, way):
    """옮겨 적은 자리에 진짜 값을 넣으면 비밀 값이 사용자가 정하지 않은 곳(주소, 다른 창)으로 간다."""
    paste = {"id": "p", "name": "붙여넣기", "type": "paste", "source": "text", "text": "fk9zqw7p"}
    desk = Desk(tmp_path, ext, paste, dict(paste, id="q", name="딴 것", text="안녕"))

    def move(actions, data):
        action(actions, "딴 것")["text"] = MASK
    def rename(actions, data):
        action(actions, "붙여넣기")["name"] = MASK
    def again(actions, data):
        action(actions, "붙여넣기")["name"] = "새 이름"
    for change in (move, rename):
        text, fingerprint = desk.edited(change)
        with pytest.raises(WorkflowStoreError) as refused:
            desk.send(way, text, fingerprint)
        assert refused.value.code == "masked_value_unclear"
        assert desk.disk() == {"붙여넣기": "fk9zqw7p", "딴 것": "안녕"}
    if ext == "json":              # 파일에 없던 기본값 칸이 글에서 채워져, 이름까지 바꾸면 같은 것인지 확신하지 못한다
        return
    text, fingerprint = desk.edited(again)
    desk.send(way, text, fingerprint)
    assert desk.disk()["새 이름"] == "fk9zqw7p" and desk.disk()["딴 것"] == "안녕"


def test_목록_속_가린_글자는_줄로_찾는다():
    steps = [{"do": "fill", "to": "#id", "value": "me"}, {"do": "fill", "to": "#pw", "value": "fk9zqw7p"}, {"do": "click", "to": "#go"}]
    before = {"actions": {"a": {"id": "a", "name": "웹", "type": "browser", "steps": steps}}, "cycles": []}
    def result(change):
        data = json.loads(json.dumps(mask(before)))
        change(data["actions"]["a"]["steps"])
        return [s.get("value") for s in restore_masked(data, before, mask)["actions"]["a"]["steps"]]
    assert result(lambda s: s[1].update(to="#pass")) == ["me", "fk9zqw7p", None]
    assert result(lambda s: s.insert(0, {"do": "wait"})) == [None, "me", "fk9zqw7p", None]
    assert result(lambda s: s.reverse()) == [None, "fk9zqw7p", "me"]
    assert result(lambda s: s.pop(1)) == ["me", None]
    with pytest.raises(MaskedValueError):
        result(lambda s: s.insert(0, {"do": "fill", "to": "#search", "value": MASK}))


def test_실행_순서로만_이어진_두_사이클도_가린다():
    engine = macro(recording(["", *"qw7p"], "뒤"), recording([*"fk9z", ""], "앞"))
    steps = engine.cycles[0]["actions"]
    engine.cycles = [{"name": name, "actions": [step], "loop_mode": "once"} for name, step in zip("ab", steps)]
    data = engine.macro_data_dict()
    data["global_sequence"] = [{"type": "cycle", "cycle_index": 0}, {"type": "cycle", "cycle_index": 1}]
    assert mask_typed_secrets(data, SECRETS)[1] == 0
    data["global_sequence"].reverse()
    masked, count = mask_typed_secrets(data, SECRETS)
    assert count == 8 and [a["keys"] for a in masked["actions"].values()] == [["", *"●●●●"], [*"●●●●", ""]]
    assert restore_masked(masked, data, lambda state: mask_typed_secrets(state, SECRETS)[0])["actions"] == data["actions"]


def test_주석은_남고_새_파일로_옮기면_알려_준다(tmp_path):
    desk = Desk(tmp_path, "ams", recording(PLAIN))
    text, fingerprint = desk.read()
    head, rest = text.split("\n", 1)
    desk.send("전체 저장", f"{head}\n# 로그인 녹화다\n{rest}", fingerprint)
    assert desk.disk()["녹화"] == PLAIN and "# 로그인 녹화다" in desk.read()[0]
    copied = desk.store.create("copy.ams", text)
    assert any("●가 포함되어 있습니다" in line for line in copied["warnings"])
    assert not any("●가 포함되어 있습니다" in line for line in desk.store.create("plain.ams", script_format.generate_script(
        macro(recording(["a"])).macro_data_dict(), assets_dir=desk.store.assets_dir))["warnings"])


def test_말로_고치기도_키를_지키고_옛_입력을_막지_않는다(tmp_path):
    from tests.test_nl_builder import _setup
    builder, _store, asked = _setup([])
    # '옛 녹화'에는 재생이 모르는 옛 종류가 있다.
    desk = Desk(tmp_path, "ams", recording(PLAIN, "로그인"), {**recording(["", "a"], "옛 녹화"), "buttons": ["triple", "key_tap"]})
    builder.store_getter = lambda: desk.store
    script = desk.edited(lambda actions, data: data["cycles"][0].update(loop_mode="count", loop_count=2))[0]
    replies = [{"script": script, "summary": "두 번 돌게", "notes": "", "cannot_do": False, "reason": ""}]
    builder._ask = lambda provider, prompt, schema: (asked.append({"prompt": prompt}), replies.pop(0))[1]
    draft = builder.draft_edit("claude_cli", "m.ams", "두 번 돌려줘")
    assert "fk9z" not in json.dumps([draft, asked], ensure_ascii=False) and "●" in asked[-1]["prompt"]
    builder.apply_edit(draft["draft_id"])
    assert desk.disk()["로그인"] == PLAIN


def test_json_매크로를_글로_통째_덮어써도_다시_열린다(tmp_path):
    """말로 고치기와 AI의 전체 저장. 예전엔 .json 파일에 .ams 글을 써서 그 매크로가 다시 열리지 않았다."""
    desk = Desk(tmp_path, "json", recording(PLAIN), {"id": "m", "name": "m", "type": "key_down", "key": "m", "modifiers": []})
    text, fingerprint = desk.edited(lambda actions, data: action(actions, "m").update(key="n"))
    desk.send("전체 저장", text, fingerprint)
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    assert engine.load_from_file(os.path.join(desk.store.saves_dir, "m.json"))
    assert {a["name"]: a.get("keys") or a.get("key") for a in engine.actions.values()} == {"녹화": PLAIN, "m": "n"}


def test_검사_도구는_이미_있던_모르는_입력만_알리고_넘어간다(tmp_path):
    old = {**recording(["", "a"], "옛 녹화"), "buttons": ["triple", "key_tap"]}
    desk = Desk(tmp_path, "json", old)
    text, fingerprint = desk.read()
    more = text + '\ncycle "새":\n    key "키 0" z\n'
    with pytest.raises(WorkflowStoreError):
        desk.store.validate(more)
    checked = desk.store.validate(more, maybe_saved=True)
    assert checked["valid"] and any("이미 있던 것" in line for line in checked["warnings"])
    assert desk.store.preview_patch(desk.name, more, expected_fingerprint=fingerprint)["valid"]
    for bad in (more.replace("triple", "quad"), script_format.generate_script(
            macro(dict(old, name="딴 녹화", id="딴 녹화", buttons=["triple", "triple"])).macro_data_dict(), assets_dir=desk.store.assets_dir)):
        with pytest.raises(WorkflowStoreError):
            desk.store.validate(bad, maybe_saved=True)
    # 이름만 바꾼 것은 새로 적은 것이 아니다. 베껴서 하나 더 만든 것은 새로 적은 것이다.
    renamed, fingerprint = desk.store.get_data(desk.name)["data"], desk.read()[1]
    action(renamed["actions"], "옛 녹화")["name"] = "새 이름"
    assert desk.store.review_data(desk.name, renamed, expected_fingerprint=fingerprint)
    renamed["actions"]["둘째"] = dict(action(renamed["actions"], "새 이름"), name="둘째", id="둘째")
    with pytest.raises(WorkflowStoreError):
        desk.store.review_data(desk.name, renamed, expected_fingerprint=fingerprint)


def test_글_편집기에_가린_글을_붙여_적용해도_지킨다(tmp_path, monkeypatch):
    from backend import server
    engine = macro(recording(PLAIN))
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))
    monkeypatch.setattr(server, "SCRIPT_ASSETS_DIR", str(tmp_path / "assets"))
    monkeypatch.setattr(server.credentials, "_loaded_secrets", lambda: list(SECRETS))
    state = mask(server._engine_state_for_script())
    text = script_format.generate_script(state, assets_dir=server.SCRIPT_ASSETS_DIR)
    keys = lambda: next(a["keys"] for a in engine.actions.values() if a["type"] == "record")
    assert server.validate_script(server.ScriptValidateRequest(script=text))["valid"]
    assert server.patch_script(server.ScriptPatchRequest(script=text, preview=True))["오류"] == []
    assert server.patch_script(server.ScriptPatchRequest(script=text))["status"] == "patched" and keys() == PLAIN
    commented = "# 로그인\n" + text
    assert server.import_script(server.ScriptImportRequest(script=commented))["status"] == "imported" and keys() == PLAIN
    shown = server.export_script()
    assert "●" not in json.dumps(shown, ensure_ascii=False) and "# 로그인" in json.dumps(shown, ensure_ascii=False)
    drop([2])(state["actions"], state)      # state는 가린 사본이다
    bad = script_format.generate_script(state, assets_dir=server.SCRIPT_ASSETS_DIR)
    assert not server.validate_script(server.ScriptValidateRequest(script=bad))["valid"]
    assert server.patch_script(server.ScriptPatchRequest(script=bad, preview=True))["오류"]
    assert server.patch_script(server.ScriptPatchRequest(script=bad))["status"] == "error"
    assert server.import_script(server.ScriptImportRequest(script=bad))["status"] == "error" and keys() == PLAIN
    # 다른 매크로의 가린 글을 붙이면 되돌릴 값이 없다 - 막지는 않고 알려 준다.
    engine.actions = macro(recording(["a"], "딴 매크로")).actions
    assert any("●가 포함되어 있습니다" in line for line in server.import_script(server.ScriptImportRequest(script=text))["warnings"])


def test_허락_결과의_바뀐_뒤_모습에도_비밀_값이_없다(monkeypatch):
    from backend import server
    from backend.agent_write_approvals import AgentWriteApprovalStore
    approvals = AgentWriteApprovalStore()
    monkeypatch.setattr(server, "agent_write_approvals", approvals)
    monkeypatch.setattr(server.credentials, "_loaded_secrets", lambda: list(SECRETS))
    entry = approvals.request(kind="patch", workflow="m.ams", connection="local", perform=dict,
                              summary={"kind": "patch", "diff": {}, "after": {"browser_steps": ["입력: 칸 ← fk9zqw7p"]}})
    assert "fk9zqw7p" not in json.dumps(server.agent_get_workflow_write(entry["request_id"]), ensure_ascii=False)
    assert "fk9zqw7p" in json.dumps(approvals.pending(), ensure_ascii=False)


def test_저장하는_길은_모두_되돌리기를_지난다():
    """매크로 본문을 쓰는 새 길이 생기면 걸린다. 저장소의 쓰기는 모두 _checked_edit를 지난 것만 쓴다."""
    import ast
    with open(os.path.join(ROOT, "backend", "agent_workflows.py"), encoding="utf-8-sig") as handle:
        tree = ast.parse(handle.read())
    calls = lambda node, name: any(isinstance(n, ast.Call) and getattr(n.func, "attr", "") == name for n in ast.walk(node))
    functions = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    writers = {name for name, node in functions.items() if calls(node, "_snapshot_before_write")}
    assert writers == {"_replace_data_unlocked", "_create_unlocked", "_patch_unlocked"}
    for name in (*writers, "_saved_shape", "preview_patch", "validate"):
        assert calls(functions[name], "_checked_edit"), name
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8-sig") as handle:
        server = {n.name: n for n in ast.walk(ast.parse(handle.read())) if isinstance(n, ast.FunctionDef)}
    named = lambda node: any(isinstance(n, ast.Name) and n.id == "_restore_masked_script" for n in ast.walk(node))
    assert {name for name, node in server.items() if named(node)} == {"import_script", "patch_script", "validate_script"}


def test_되돌리기는_모르는_모양에서_그대로_두거나_거절한다():
    before = macro(recording(PLAIN)).macro_data_dict()
    assert restore_masked({"actions": {}}, before, mask) == {"actions": {}}
    data = mask(before)
    assert restore_masked(data, None, mask) is data
    changed = json.loads(json.dumps(data, default=str))
    action(changed["actions"], "녹화").update(type="key_down", key="●")
    with pytest.raises(MaskedValueError):
        restore_masked(changed, before, mask)
