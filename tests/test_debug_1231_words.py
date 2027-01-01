# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-31 디버깅 - 화면 글을 한꺼번에 바꾼 뒤 망가진 것.

1. AI·사용자가 받는 문법 가이드(SCRIPT_FORMAT.md)에 틀린 값·치환 찌꺼기·끊긴 링크가 남지 않는다.
2. 저장해 둔 복구 방법은 안내 문구를 다듬어도 계속 찾는다(지문이 문구가 아니라 실패 종류와 대상으로 정해진다).
"""
import os
import re

import pytest

import script_format as sf
from backend.agent_recovery import RecoveryRecipeStore
from backend.agent_runtime import AgentRuntime
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE = open(os.path.join(ROOT, "SCRIPT_FORMAT.md"), encoding="utf-8").read()


# ── 1. 문법 가이드 ──

def test_가이드에_치환_찌꺼기가_없다():
    assert "(?=" not in GUIDE and "(?!" not in GUIDE and "\\1" not in GUIDE.replace("`\\1", "")


def test_가이드의_요소_종류는_Windows가_주는_이름이다():
    # ui_elements는 role을 Windows의 이름('단추')과 글자 그대로 비교한다 - '버튼'이라고 알려 주면 못 찾는다.
    line = next(row for row in GUIDE.splitlines() if row.startswith("- `role`은"))
    assert "단추" in line.split("(", 1)[1].split("—")[0]
    assert 'role="버튼"' not in GUIDE


def test_가이드의_미리보기_요약_이름은_실제_응답과_같다():
    line = next(row for row in GUIDE.splitlines() if row.startswith("- `요약`"))
    source = open(os.path.join(ROOT, "script_format.py"), encoding="utf-8").read()
    for key in ("바뀜", "추가됨", "그대로"):
        assert key in line and f'"{key}"' in source


def test_가이드_안의_링크는_실제_제목으로_간다():
    def slug(title):
        return re.sub(r"[^\w\s-]", "", title.strip().lower()).replace(" ", "-")
    headings = {slug(row.lstrip("#")) for row in GUIDE.splitlines() if re.match(r"#{1,6} ", row)}
    links = re.findall(r"\]\(#([^)]+)\)", GUIDE)
    assert links and [link for link in links if link not in headings] == []


# 이 액션들의 예제는 선언 없이 그대로 쓸 수 있다. 조건을 기다리는 예제(retry·wait until)와 그림 파일이 필요한 예제는 뺀다.
_READY = {"text_edit", "launch", "paste", "browser", "element", "window", "process", "screenshot", "notify", "file",
          "command", "ai_task", "capture"}


def test_가이드의_액션_예제가_경고_없이_읽힌다():
    seen = set()
    for _language, block in re.findall(r"^```(\w*)\n(.*?)^```", GUIDE, re.S | re.M):
        word = block.split(" ", 1)[0]
        if word not in _READY:
            continue
        warnings = []
        sf.parse_script('version 2\ncycle "c":\n' + "".join(f"    {row}\n" for row in block.splitlines()),
                        warnings=warnings)
        assert warnings == [], (block, warnings)
        seen.add(word)
    assert seen == _READY


# ── 2. 복구 방법의 지문 ──

def _failure(why, *, name="저장 클릭", kind="target_not_found", **extra):
    engine = MacroEngine()
    return engine._record_failure(kind, why, outcome="매크로 정지", action={"type": "click", "name": name}, **extra)


def _signature(failure):
    return AgentRuntime._failure_details(failure["why"], failure=failure)["signature"]


def test_안내_문구를_다듬어도_지문이_같다():
    old = _failure("저장된 대상을 지금 화면에서 찾지 못했습니다.")
    new = _failure("저장된 대상을 현재 화면에서 찾지 못했습니다.")
    assert _signature(old) == _signature(new)


def test_다른_액션_다른_실패는_지문이_다르다():
    base = _failure("찾지 못했습니다")
    others = [_failure("찾지 못했습니다", name="다른 액션"), _failure("찾지 못했습니다", kind="key_not_sent"),
              _failure("찾지 못했습니다", mark=["보고서 창"]), _failure("찾지 못했습니다", mark=["메일 창"])]
    assert len({_signature(f) for f in [base, *others]}) == 5


def test_예전_방식_지문으로_저장한_복구_방법도_찾는다(tmp_path):
    failure = _failure("저장된 대상을 현재 화면에서 찾지 못했습니다.")
    old_way = AgentRuntime._failure_details(failure["why"])["signature"]
    details = AgentRuntime._failure_details(failure["why"], failure=failure)
    assert details["signature"] != old_way == details["legacy_signature"]
    store = RecoveryRecipeStore(str(tmp_path / "recipes.json"))
    store.save(failure_signature=old_way, workflow_id="a.ams", patch="p", title="대기 늘리기")
    assert store.find(details["signature"], "a.ams")["count"] == 0
    assert store.find(details["signature"], "a.ams", legacy=[details["legacy_signature"]])["count"] == 1
    assert store.find("상관없는지문", "a.ams", legacy=[None])["count"] == 0


@pytest.mark.parametrize("old_way", [False, True])
def test_실패_카드와_AI_실행이_저장한_복구_방법을_보여_준다(monkeypatch, tmp_path, old_way):
    import backend.server as srv
    failure = _failure("창을 찾지 못했습니다", kind="window_not_found", mark=["메모장"])
    details = AgentRuntime._failure_details(failure["why"], failure=failure)
    store = RecoveryRecipeStore(str(tmp_path / "recipes.json"))
    recipe = store.save(failure_signature=details["legacy_signature" if old_way else "signature"],
                        workflow_id="작업.ams", patch="p")
    engine = MacroEngine()
    engine.last_failure = failure
    monkeypatch.setattr(srv, "engine", engine)
    monkeypatch.setattr(srv, "recovery_recipe_store", store)
    monkeypatch.setitem(srv._OPENED_FILE, "name", "작업.ams")
    assert [r["recipe_id"] for r in srv.failure_recovery_options()["recipes"]] == [recipe["recipe_id"]]

    runtime = AgentRuntime(str(tmp_path), str(tmp_path))
    runtime._runs["r"] = {"status": "running", "macro": "작업.ams"}
    runtime._handle_engine_failure("r", dict(failure), engine)
    run = srv._with_recovery_suggestions(dict(runtime._runs["r"]))
    assert [r["recipe_id"] for r in run["recovery"]["recipes"]] == [recipe["recipe_id"]]
    # AI가 실행 결과의 지문만 들고 따로 찾아도 나온다(find_recovery_recipes).
    monkeypatch.setattr(srv, "agent_runtime", runtime)
    assert srv.agent_find_recovery_recipes(run["failure"]["signature"], "작업.ams")["count"] == 1


# ── 5. 도움말이 부르는 이름은 화면에 있다 ──

@pytest.mark.parametrize("name, where", [
    ("변수를 변경하지 않습니다 (권장)", "index.html"), ("백업 파일이 있나요?", "index.html"),
    ("이 조건이 맞다고 가정할까요?", "index.html"), ("백그라운드 감시", "blocks.js"),
    ("앞 페이지에서 이어서 하기", "main.js"), ("시간이 지나 건너뛴 대기", "../backend/run_journal.py"),
])
def test_도움말이_부르는_이름이_화면에_그대로_있다(name, where):
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as handle:
        page = handle.read()
    start = page.index('id="help-tab"')
    end = page.index("</section>", start)
    assert name in re.sub(r"<[^>]+>", "", page[start:end])
    if where == "index.html":
        shown = page[:start] + page[end:]
    else:
        with open(os.path.join(ROOT, "frontend", where), encoding="utf-8") as handle:
            shown = handle.read()
    assert name in re.sub(r"<[^>]+>", "", shown)
