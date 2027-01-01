# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""↩ 탭별 실행 취소 · 🗑 탭별 전체 삭제 - **실제 HTTP 길**로.

기록은 요청 하나를 편집 하나로 본다(backend/server.py `_track_undo_per_request`). 엔드포인트는
바꾸기 전에 save_snapshot()만 부르고, 바뀐 뒤 모습은 **요청이 끝날 때 미들웨어가** 잡는다. 어느 탭에서
한 일인지는 화면이 X-Ornel-Tab 헤더로 알려준다. 그래서 함수를 직접 부르는 시험으로는 이 길이
안 걸린다 - 헤더가 없고 미들웨어도 안 지난다. 여기서는 ASGI 앱을 직접 불러 그 길 전체를 지난다
(동기 엔드포인트가 도는 스레드풀까지 문맥이 넘어가는지도 여기서 확인된다).

진짜 입력·화면은 건드리지 않는다.
"""
import asyncio
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _server():
    import backend.server as server
    from macro_core import MacroEngine

    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    server.undo_history.clear()
    server._undo_loose_pending = None
    return server


def _call(server, method, path, body=None, tab=None):
    payload = json.dumps(body if body is not None else {}).encode("utf-8")
    headers = [(b"content-type", b"application/json"), (b"host", b"127.0.0.1:8000")]
    if tab:
        headers.append((b"x-ornel-tab", tab.encode("ascii")))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
        "headers": headers, "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8000),
        "scheme": "http", "root_path": "",
    }
    incoming = [{"type": "http.request", "body": payload, "more_body": False}]
    out = []

    async def receive():
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message):
        out.append(message)

    asyncio.run(server.app(scope, receive, send))
    status = next(m["status"] for m in out if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in out if m["type"] == "http.response.body")
    return status, json.loads(data.decode("utf-8")) if data else None


def _post(server, path, body=None, tab=None):
    status, data = _call(server, "POST", path, body, tab)
    assert status == 200, (path, status, data)
    return data


def _add_click(server, tab="home", cycle_index=0):
    before = set(server.engine.actions)
    res = _post(server, "/api/action/create",
                {"action_type": "single", "coords": [[10, 20]], "cycle_index": cycle_index}, tab)
    assert res.get("status") not in ("error",), res
    (aid,) = set(server.engine.actions) - before
    return aid


def _steps(server, index=0):
    return [s.get("action_id") for s in server.engine.cycles[index]["actions"] if isinstance(s, dict)]


# ── 탭마다 따로 ─────────────────────────────────────────────────────────
def test_사이클_탭의_실행_취소는_액션_탭의_삭제를_되살리지_않는다():
    s = _server()
    aid = _add_click(s)                                          # 홈에서 캡처 → 액션 탭 기록
    _post(s, "/api/cycle/add", tab="cycle")                       # 사이클 탭
    _post(s, "/api/action/delete", {"action_id": aid}, tab="action")
    assert len(s.engine.cycles) == 2 and aid not in s.engine.actions

    res = _post(s, "/api/engine/undo", {"scope": "cycle"}, tab="cycle")
    assert res["status"] == "undone", res
    assert len(s.engine.cycles) == 1, "사이클 추가가 안 되돌아갔다"
    assert aid not in s.engine.actions, "사이클 탭의 실행 취소가 액션 탭의 삭제를 되돌렸다"

    res = _post(s, "/api/engine/undo", {"scope": "action"}, tab="action")
    assert res["status"] == "undone", res
    assert aid in s.engine.actions and _steps(s) == [aid], "삭제한 액션이 사이클 속 위치까지 돌아오지 않았다"


def test_화면_상태에_탭별_버튼_상태가_실린다():
    s = _server()
    _post(s, "/api/cycle/add", tab="cycle")
    status, state = _call(s, "GET", "/api/state")
    assert status == 200
    scopes = state["undo_scopes"]
    assert scopes["cycle"]["can_undo"] is True
    assert scopes["action"]["can_undo"] is False and scopes["condition"]["can_undo"] is False
    assert state["can_undo"] is True


def test_실패한_요청은_어느_탭에도_기록되지_않는다():
    s = _server()
    res = _post(s, "/api/action/delete", {"action_id": "없는것"}, tab="action")
    assert res["status"] == "error"
    res = _post(s, "/api/cycle/delete", {"cycle_index": 0}, tab="cycle")   # 마지막 사이클은 못 지운다
    assert res["status"] == "error"
    assert not any(v["can_undo"] for v in s.undo_history.summary().values())


def test_다른_탭이_같은_자리를_바꿨으면_확인을_받고_강제할_수_있다():
    s = _server()
    a1 = _add_click(s)
    a2 = _add_click(s)
    _post(s, "/api/action/delete", {"action_id": a1}, tab="action")     # 사이클 1 스텝: [a2]
    # 사이클 탭이 남은 스텝까지 뺐다 - 되살릴 자리의 이웃이 없다
    res = _post(s, "/api/cycle/action/remove", {"cycle_index": 0, "action_index_in_cycle": 0}, tab="cycle")
    assert _steps(s) == [], res

    res = _post(s, "/api/engine/undo", {"scope": "action"}, tab="action")
    assert res["status"] == "conflict", res
    assert res["later_scopes"] == ["cycle"] and "사이클 관리" in res["message"], res
    assert a1 not in s.engine.actions, "확인도 안 받고 되돌렸다"

    res = _post(s, "/api/engine/undo", {"scope": "action", "force": True}, tab="action")
    assert res["status"] == "undone" and res["forced_fields"] == ["cycles"], res
    assert a1 in s.engine.actions


def test_범위를_안_주는_예전_호출은_가장_최근_편집을_되돌린다():
    s = _server()
    _post(s, "/api/cycle/add", tab="cycle")
    _add_click(s)
    res = _post(s, "/api/engine/undo", {})
    assert res["status"] == "undone" and res["scope"] == "action", res
    res = _post(s, "/api/engine/redo")
    assert res["status"] == "redone" and res["scope"] == "action", res


# ── 탭별 전체 삭제 ──────────────────────────────────────────────────────
def test_액션_전체_삭제는_사이클_속_자리까지_정리하고_한_번에_되돌아온다():
    s = _server()
    a1, a2 = _add_click(s), _add_click(s)
    _post(s, "/api/cycle/add", tab="cycle")
    res = _post(s, "/api/engine/clear_scope", {"scope": "action"}, tab="action")
    assert res["status"] == "cleared", res
    assert s.engine.actions == {} and s.engine.action_order == []
    assert _steps(s) == [], "삭제한 액션을 가리키는 스텝이 사이클에 남았다"
    assert len(s.engine.cycles) == 2, "액션 전체 삭제가 사이클까지 삭제했다"

    res = _post(s, "/api/engine/undo", {"scope": "action"}, tab="action")
    assert res["status"] == "undone", res
    assert set(s.engine.actions) == {a1, a2} and _steps(s) == [a1, a2]
    assert len(s.engine.cycles) == 2


def test_사이클_전체_삭제는_액션_풀을_남기고_빈_사이클_하나를_남긴다():
    s = _server()
    a1 = _add_click(s)
    _post(s, "/api/cycle/add", tab="cycle")
    _post(s, "/api/settings/global_sequence",
          {"sequence": [{"type": "cycle", "cycle_index": 0}, {"type": "cycle", "cycle_index": 1}]}, tab="global")
    res = _post(s, "/api/engine/clear_scope", {"scope": "cycle"}, tab="cycle")
    assert res["status"] == "cleared", res
    assert len(s.engine.cycles) == 1 and s.engine.cycles[0]["actions"] == []
    assert a1 in s.engine.actions, "사이클 전체 삭제가 액션 풀까지 삭제했다"
    assert all(item.get("cycle_index", 0) == 0 for item in s.engine.global_sequence), \
        "없어진 사이클을 가리키는 실행 순서가 남았다"
    assert _post(s, "/api/engine/undo", {"scope": "cycle"}, tab="cycle")["status"] == "undone"
    assert len(s.engine.cycles) == 2 and _steps(s) == [a1]


def test_조건_전체_삭제는_조건과_변수를_지우고_되돌리면_둘_다_돌아온다():
    s = _server()
    _post(s, "/api/variables/add", {"name": "횟수", "value": 3}, tab="condition")
    res = _post(s, "/api/condition/add", {"cond_type": "variable", "name": "세번",
                                          "var_name": "횟수", "var_operator": ">=", "var_value": 3},
                tab="condition")
    assert res.get("status") == "added", res
    res = _post(s, "/api/engine/clear_scope", {"scope": "condition"}, tab="condition")
    assert res["status"] == "cleared" and "조건 1개와 변수 1개" in res["message"], res
    assert s.engine.conditions == [] and s.engine.variables == {}
    assert _post(s, "/api/engine/undo", {"scope": "condition"}, tab="condition")["status"] == "undone"
    assert [c["name"] for c in s.engine.conditions] == ["세번"] and "횟수" in s.engine.variables


def test_전체_실행_전체_삭제는_시퀀스만_비운다():
    s = _server()
    _post(s, "/api/settings/global_sequence", {"sequence": [{"type": "cycle", "cycle_index": 0}]}, tab="global")
    # 옛 저장 형식의 목록. 남겨 두면 불러올 때 시퀀스로 되살아난다.
    s.engine.global_cycles = [{"cycle_index": 0}]
    loop_mode = s.engine.global_loop_mode
    res = _post(s, "/api/engine/clear_scope", {"scope": "global"}, tab="global")
    assert res["status"] == "cleared", res
    assert s.engine.global_sequence == [] and s.engine.global_cycles == []
    assert s.engine.global_loop_mode == loop_mode, "반복 설정까지 삭제했다"
    assert _post(s, "/api/engine/undo", {"scope": "global"}, tab="global")["status"] == "undone"
    assert s.engine.global_sequence == [{"type": "cycle", "cycle_index": 0}]


def test_지울_것이_없으면_기록을_남기지_않는다():
    s = _server()
    for scope in ("action", "condition"):
        assert _post(s, "/api/engine/clear_scope", {"scope": scope}, tab=scope)["status"] == "empty"
    assert _post(s, "/api/engine/clear_scope", {"scope": "우주"})["status"] == "error"
    assert not any(v["can_undo"] for v in s.undo_history.summary().values())


def test_실행_중에는_탭별_전체_삭제도_막힌다():
    s = _server()
    assert "/api/engine/clear_scope" in s.EDIT_LOCKED_PATHS


def test_같은_종류의_편집이라도_그것을_한_탭의_기록으로_간다():
    """"그 탭에서의 행동으로 제한"이 요청이다. 사이클 탭에서 만든 액션은 사이클 탭의 ↩로 되돌린다
    (바뀐 칸만 보고 정하면 액션 탭으로 가 버린다)."""
    s = _server()
    aid = _add_click(s, tab="cycle")
    scopes = s.undo_history.summary()
    assert scopes["cycle"]["can_undo"] and not scopes["action"]["can_undo"], scopes
    assert _post(s, "/api/engine/undo", {"scope": "cycle"}, tab="cycle")["status"] == "undone"
    assert aid not in s.engine.actions


def test_편집_직후_화면으로_가는_상태에_이미_버튼이_켜져_있다():
    """화면 갱신은 요청이 끝나기 **전에** 나간다. 그때 기록이 아직 없으면 방금 편집했는데
    ↩ 버튼이 꺼진 채로 보이고, 다음 갱신 때까지 누를 수 없다."""
    s = _server()
    seen = []
    real_full_state, real_loop = s.get_full_state, s._loop
    s.get_full_state = lambda: (seen.append(s.undo_history.summary()), real_full_state())[1]
    s._loop = object()          # 연결된 화면이 있는 척
    class _Screen:              # 상태를 받는 화면 하나(없으면 상태를 만들지 않는다 - 4차 점검 G3)
        async def send_text(self, _payload):
            return None
    screen = _Screen()
    s.active_websockets.append(screen)
    try:
        _post(s, "/api/cycle/add", tab="cycle")
    finally:
        s.get_full_state, s._loop = real_full_state, real_loop
        if screen in s.active_websockets:
            s.active_websockets.remove(screen)
    assert seen and seen[-1]["cycle"]["can_undo"] is True, seen


def test_화면_갱신을_안_하는_편집도_요청이_끝나면_기록된다():
    """대부분의 편집은 끝에 화면을 갱신해서 그때 기록되지만, 갱신 없이 끝나는 편집도 있다.
    그런 편집이 기록에서 빠지면 ↩를 눌러도 그 일은 영영 안 되돌아간다."""
    s = _server()
    real = s.broadcast_state_update
    s.broadcast_state_update = lambda: None
    try:
        _post(s, "/api/cycle/add", tab="cycle")
    finally:
        s.broadcast_state_update = real
    assert s.undo_history.can_undo("cycle"), "요청이 끝났는데 기록이 없다"
