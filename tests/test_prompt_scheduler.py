# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 정해둔 시각에 다른 프로그램 창으로 프롬프트를 보내는 예약.

이 기능은 **사람이 안 보는 사이에 남의 창으로 키보드를 쓴다.** 그래서 여기 시험의 대부분은
"잘 보내는가"가 아니라 **"보내지 말아야 할 때 정말 안 보내는가"**다. 잘못 쏘면 엉뚱한 창에
글이 들어가고, 그 창이 터미널이면 그대로 실행된다.

지켜야 하는 선은 다섯이다.
  - 지금 매크로·녹화가 입력을 쓰고 있으면 건너뛴다(겹쳐 치지 않는다)
  - 조건에 맞는 창이 없으면 안 친다
  - 조건에 맞는 창이 **둘 이상**이면 안 친다(어느 쪽인지 모르는 채로 쏘지 않는다)
  - 창을 앞으로 못 가져왔으면 안 친다
  - **한참 지난 예약은 실행하지 않는다** — 앱이 꺼져 있다가 세 시간 뒤에 켜졌는데 그때
    "한도를 미리 켜는" 글이 나가면 도움이 아니라 사고다

실제 키보드는 건드리지 않는다(보내는 부분을 가짜로 갈아끼운다). 실제 저장 폴더도 안 쓴다.
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.prompt_scheduler import (
    GRACE_SECONDS, MAX_SCHEDULES, PromptScheduleError, PromptScheduler,
    PromptScheduleStore, next_run_at, occurrence_for)

기본 = {"name": "이어가기", "kind": "prompt", "time": "00:03", "repeat": "daily",
       "window_title": "Codex — Windows Terminal", "text": "이어서 작업해줘"}


def _store():
    return PromptScheduleStore(os.path.join(tempfile.mkdtemp(prefix="ornel_relay_"), "s.json"))


class _보낸기록:
    """진짜 키보드 대신 쓰는 가짜 송신기."""

    def __init__(self, 결과=None):
        self.호출 = []
        self.결과 = 결과 or {"sent": True, "detail": "전송"}

    def __call__(self, **kwargs):
        self.호출.append(kwargs)
        return self.결과


# ── 만들 때 걸러내기 ──────────────────────────────────────────────────────
def test_창을_안_고르면_만들_수_없다():
    """대상이 없는 예약은 새벽에 아무 데나 쏘는 것과 같다. 만들 때 막는 것이 맞다."""
    store = _store()
    try:
        store.create(dict(기본, window_title=""))
        raise AssertionError("대상 창 없이 만들어졌다")
    except PromptScheduleError as exc:
        assert exc.code == "window_required", exc.code


def test_시각이_시계_모양이_아니면_거절한다():
    """'0003'이나 '25:00'을 그냥 받아두면 그 예약은 영영 안 나가는데 화면에는 예약으로
    보인다 - 조용히 아무 일도 안 하는 것이 가장 나쁜 실패다."""
    store = _store()
    for 나쁜시각 in ("25:00", "0003", "", "12:60", "12:00:30"):
        try:
            store.create(dict(기본, time=나쁜시각))
            raise AssertionError(f"{나쁜시각!r}을 받아들였다")
        except PromptScheduleError as exc:
            assert exc.code == "invalid_time", (나쁜시각, exc.code)


def test_한_번만_보내는_예약은_날짜가_필요하다():
    store = _store()
    try:
        store.create(dict(기본, repeat="once", date=""))
        raise AssertionError("날짜 없이 만들어졌다")
    except PromptScheduleError as exc:
        assert exc.code == "invalid_date", exc.code
    만든것 = store.create(dict(기본, repeat="once", date="2026-09-20"))
    assert 만든것["date"] == "2026-09-20"


def test_한도_미리_켜기는_내용을_안_적어도_된다():
    """시계만 돌리는 것이 목적이라 무슨 말이든 된다. 매번 적게 하면 사람이 거기에
    작업 지시를 적게 되는데, 그러면 안 보는 사이에 그 작업이 돌아간다."""
    store = _store()
    만든것 = store.create({"kind": "prime", "time": "02:00", "repeat": "daily",
                        "window_title": "Codex"})
    assert 만든것["text"].strip()
    assert 만든것["name"] == "한도 미리 시작"


def test_개수에_상한이_있다():
    """손으로 몇 개 만드는 자리다. 수십 개가 쌓이면 어느 것이 언제 나가는지 못 따라간다."""
    store = _store()
    for index in range(MAX_SCHEDULES):
        store.create(dict(기본, name=f"예약 {index}"))
    try:
        store.create(기본)
        raise AssertionError("상한을 넘겨 만들어졌다")
    except PromptScheduleError as exc:
        assert exc.code == "too_many_schedules", exc.code


def test_쓰기_전에는_파일을_만들지_않는다():
    """이 기능을 안 쓰는 사용자의 폴더에 빈 파일이 생기지 않게 한다
    (agent_metrics·agent_run_approvals와 같은 약속)."""
    folder = tempfile.mkdtemp(prefix="ornel_relay_empty_")
    path = os.path.join(folder, "sub", "s.json")
    store = PromptScheduleStore(path)
    assert store.list() == []
    assert not os.path.exists(path), "읽기만 했는데 파일이 생겼다"


# ── 언제 나가는가 ─────────────────────────────────────────────────────────
def test_다음_차례를_제대로_센다():
    """화면이 "3시간 12분 뒤"를 보여주는 근거다. 틀리면 사용자는 이미 지난 예약을
    기다리며 앱을 켜둔다."""
    매일 = dict(기본, time="02:00", repeat="daily")
    assert next_run_at(매일, datetime(2026, 9, 13, 1, 0)) == datetime(2026, 9, 13, 2, 0)
    assert next_run_at(매일, datetime(2026, 9, 13, 3, 0)) == datetime(2026, 9, 14, 2, 0)
    한번 = dict(기본, time="02:00", repeat="once", date="2026-09-13")
    assert next_run_at(한번, datetime(2026, 9, 13, 1, 0)) == datetime(2026, 9, 13, 2, 0)
    assert next_run_at(한번, datetime(2026, 9, 13, 3, 0)) is None


def _scheduler(store, sender, now):
    return PromptScheduler(store, sender=sender, now_callback=lambda: now)


def test_제_시각이_되면_보낸다():
    store = _store()
    store.create(dict(기본, time="00:03"))
    보냄 = _보낸기록()
    결과 = _scheduler(store, 보냄, datetime(2026, 9, 13, 0, 3, 10)).tick()
    assert 결과 and 결과[0]["result"] == "sent", 결과
    assert 보냄.호출[0]["text"] == "이어서 작업해줘"
    assert 보냄.호출[0]["window_title"] == "Codex — Windows Terminal"


def _만든시각(store, schedule, when):
    """시험의 가짜 시계에 맞춰 '언제 만들었는지'를 적는다(만들기 전 회차는 놓친 것이 아니다)."""
    store._merge(schedule["id"], {"armed_at": when.timestamp()})


def test_아직_때가_아니면_안_보낸다():
    store = _store()
    _만든시각(store, store.create(dict(기본, time="00:03")), datetime(2026, 9, 13, 0, 0))
    보냄 = _보낸기록()
    assert _scheduler(store, 보냄, datetime(2026, 9, 13, 0, 2, 59)).tick() == []
    assert 보냄.호출 == []


def test_한참_지난_예약은_보내지_않고_놓쳤다고_남긴다():
    """**이 기능에서 가장 중요한 선이다.** 앱이 꺼져 있다가 세 시간 뒤에 켜졌는데 그때
    한도를 켜는 글이 나가면 한도만 한 번 버리는 셈이 된다. 그렇다고 조용히 넘어가면
    사용자는 나간 줄 알고 아침에 빈손으로 돌아온다 - 그래서 놓쳤다고 남긴다."""
    store = _store()
    store.create(dict(기본, time="00:03"))
    보냄 = _보낸기록()
    늦은시각 = datetime(2026, 9, 13, 0, 3 + int(GRACE_SECONDS // 60) + 5)
    결과 = _scheduler(store, 보냄, 늦은시각).tick()
    assert 결과 and 결과[0]["result"] == "missed", 결과
    assert 보냄.호출 == [], "한참 지났는데 전송했다"
    assert store.list()[0]["last_result"] == "missed"
    assert "놓" in store.list()[0]["last_detail"] or "지나서" in store.list()[0]["last_detail"]


def test_같은_시각에_두_번_보내지_않는다():
    """예약을 5초마다 확인하므로, 한 번 보낸 차례를 기억하지 않으면 3분 동안 36번 쏜다."""
    store = _store()
    store.create(dict(기본, time="00:03"))
    보냄 = _보낸기록()
    sched = _scheduler(store, 보냄, datetime(2026, 9, 13, 0, 3, 10))
    sched.tick(); sched.tick(); sched.tick()
    assert len(보냄.호출) == 1, len(보냄.호출)


def test_꺼둔_예약은_나가지_않는다():
    store = _store()
    만든것 = store.create(dict(기본, time="00:03"))
    store.update(만든것["id"], dict(기본, time="00:03", enabled=False))
    보냄 = _보낸기록()
    assert _scheduler(store, 보냄, datetime(2026, 9, 13, 0, 3, 10)).tick() == []
    assert 보냄.호출 == []


# ── 보내지 말아야 할 때 ───────────────────────────────────────────────────
def test_입력을_쓰는_중이면_건너뛴다():
    """매크로가 키보드를 쓰는 중에 끼어들면 둘 다 망가진다. 프롬프트가 매크로가 치던
    창에 꽂히거나, 매크로의 키가 Codex로 들어간다."""
    store = _store()
    store.create(dict(기본, time="00:03"))
    보냄 = _보낸기록()
    sched = PromptScheduler(store, sender=보냄,
                            now_callback=lambda: datetime(2026, 9, 13, 0, 3, 10),
                            busy_callback=lambda: "매크로가 실행 중입니다")
    결과 = sched.tick()
    assert 결과[0]["result"] == "skipped_busy", 결과
    assert 보냄.호출 == [], "다른 것이 키보드를 사용하는데 끼어들었다"
    assert store.list()[0]["last_detail"] == "매크로가 실행 중입니다"


def test_보내기가_실패하면_그_이유를_남긴다():
    """조용히 실패하면 사용자는 기능이 도는 줄 알고 계속 기다린다."""
    store = _store()
    store.create(dict(기본, time="00:03"))
    실패 = _보낸기록({"sent": False, "detail": "'Codex' 창을 찾지 못했습니다."})
    결과 = _scheduler(store, 실패, datetime(2026, 9, 13, 0, 3, 10)).tick()
    assert 결과[0]["result"] == "failed", 결과
    assert "찾지 못했" in store.list()[0]["last_detail"]


def test_보내다_터져도_예약_전체가_죽지_않는다():
    """한 예약이 예외를 내면 뒤의 예약까지 못 나가면 안 된다."""
    store = _store()
    store.create(dict(기본, time="00:03", name="터지는 것"))

    def 터짐(**_kwargs):
        raise RuntimeError("클립보드를 잠글 수 없습니다")

    결과 = _scheduler(store, 터짐, datetime(2026, 9, 13, 0, 3, 10)).tick()
    assert 결과[0]["result"] == "failed", 결과
    assert "클립보드" in store.list()[0]["last_detail"]


# ── 보내는 쪽의 안전장치 ──────────────────────────────────────────────────
class _가짜창:
    """window_utils를 대신한다 - 진짜 창을 만들거나 포커스를 뺏지 않는다."""

    def __init__(self, 창들, focus_ok=True, foreground=None):
        self.창들 = 창들
        self.focus_ok = focus_ok
        self._foreground = foreground
        self.focus한것 = []

    def find_windows(self, title, process_name=None, exclude_pid=None):
        needle = (title or "").lower()
        return [w for w in self.창들 if needle in w["title"].lower()]

    def is_minimized(self, hwnd):
        return False

    def restore_window(self, hwnd):
        return True

    def focus_window(self, hwnd):
        self.focus한것.append(hwnd)
        return self.focus_ok

    def foreground_window(self):
        return self._foreground

    def screen_usable(self):
        return getattr(self, "usable", True)


def _send_with(가짜, text="안녕", title="Codex"):
    """send_to_window를 가짜 창·가짜 키보드로 돌린다."""
    import types
    import backend.prompt_scheduler as ps

    친것 = []
    가짜키보드 = types.SimpleNamespace(press_and_release=lambda combo: 친것.append(combo))
    가짜엔진 = types.SimpleNamespace(
        MacroEngine=types.SimpleNamespace(_set_clipboard_text=lambda t, **kw: 친것.append(("복사", t))))

    원래 = dict(sys.modules)
    sys.modules["window_utils"] = 가짜
    sys.modules["keyboard"] = 가짜키보드
    sys.modules["macro_core"] = 가짜엔진
    try:
        결과 = ps.send_to_window(window_title=title, text=text)
    finally:
        sys.modules.clear()
        sys.modules.update(원래)
    return 결과, 친것


def test_창이_없으면_아무것도_치지_않는다():
    결과, 친것 = _send_with(_가짜창([]))
    assert 결과["sent"] is False
    assert 친것 == [], "창도 찾지 못했는데 키를 쳤다"
    assert "찾지 못했" in 결과["detail"]


def test_창이_둘_이상이면_아무것도_치지_않는다():
    """**가장 위험한 경우다.** 어느 쪽인지 모르는 채로 쏘면 엉뚱한 터미널에서 명령이
    돈다. 하나를 골라 보내느니 안 보내는 것이 맞다."""
    창들 = [{"hwnd": 1, "title": "Codex A"}, {"hwnd": 2, "title": "Codex B"}]
    결과, 친것 = _send_with(_가짜창(창들))
    assert 결과["sent"] is False
    assert 친것 == [], "창이 둘인데 키를 쳤다"
    assert "2개" in 결과["detail"] and "자세히" in 결과["detail"]


def test_창을_앞으로_못_가져오면_아무것도_치지_않는다():
    """Windows가 포커스 전환을 막는 것은 정상적인 실패다. 그걸 못 본 채 타이핑하면
    사용자가 그때 쓰던 창에 프롬프트가 꽂힌다."""
    가짜 = _가짜창([{"hwnd": 7, "title": "Codex"}], focus_ok=False)
    결과, 친것 = _send_with(가짜)
    assert 결과["sent"] is False
    assert 친것 == [], "포커스가 차단됐는데 키를 쳤다"
    assert "차단했습니다" in 결과["detail"]


def test_앞으로_왔는지_다시_확인하고_친다():
    """focus_window가 True를 줘도 포커스는 비동기로 옮겨간다. 확인하지 않으면 아직
    옮겨가지 않은 사이에 쳐서 엉뚱한 창에 들어간다."""
    안옮겨감 = _가짜창([{"hwnd": 7, "title": "Codex"}], focus_ok=True, foreground=999)
    결과, 친것 = _send_with(안옮겨감)
    assert 결과["sent"] is False and 친것 == [], (결과, 친것)
    assert "맨 앞이 되지 않았" in 결과["detail"]

    옮겨감 = _가짜창([{"hwnd": 7, "title": "Codex"}], focus_ok=True, foreground=7)
    결과, 친것 = _send_with(옮겨감, text="이어서 작업해줘")
    assert 결과["sent"] is True, 결과
    assert ("복사", "이어서 작업해줘") in 친것
    assert "ctrl+v" in 친것 and "enter" in 친것
    # 붙여넣기가 Enter보다 먼저여야 한다 - 순서가 뒤집히면 빈 줄만 보낸다.
    assert 친것.index("ctrl+v") < 친것.index("enter")


# ── 전송 내용의 길이 한도 ─────────────────────────────────────────────────────
def test_긴_프롬프트도_받는다():
    """AI에게 이어서 시킬 일을 적다 보면 수만 자가 쉽게 된다.

    맥락·파일 내용·규칙을 같이 넣으면 예전 한도(4,000자)는 금방 넘는다. 거기서 잘리면
    AI는 **잘린 줄도 모르고** 반쪽짜리 지시를 받아 엉뚱한 일을 한다.
    """
    from backend import prompt_scheduler as ps
    긴글 = "가" * 90_000
    결과 = ps.PromptScheduleStore._validate({
        "kind": "prompt", "time": "03:00", "repeat": "daily",
        "window_title": "메모장", "text": 긴글,
    })
    assert 결과["text"] == 긴글, "긴 글이 잘렸습니다: %d자" % len(결과["text"])


def test_한도를_넘으면_몇_자인지_알려준다():
    """한도를 없애지는 않는다 - 실수로 파일 하나를 통째로 넣는 것은 막아야 한다."""
    from backend import prompt_scheduler as ps
    try:
        ps.PromptScheduleStore._validate({
            "kind": "prompt", "time": "03:00", "repeat": "daily",
            "window_title": "메모장", "text": "가" * (ps.MAX_PROMPT_TEXT + 1),
        })
        raise AssertionError("한도를 넘었는데 받았습니다")
    except AssertionError:
        raise
    except Exception as exc:
        말 = str(exc)
        assert format(ps.MAX_PROMPT_TEXT, ",") in 말, "한도가 몇인지 안 알려줍니다: %s" % 말
        assert "100,001" in 말, "지금 몇 자인지 안 알려줍니다: %s" % 말


def test_한도가_넉넉한가():
    from backend import prompt_scheduler as ps
    assert ps.MAX_PROMPT_TEXT >= 100_000, ps.MAX_PROMPT_TEXT


def test_바쁘면_유예_시간_안에서_다시_해_본다():
    """예전엔 한 번 건너뛰고 끝이었다 - 밤에 실행이 잠깐 돌고 있으면 그날 예약이 통째로 사라졌다."""
    store = _store()
    store.create(dict(기본, time="00:03"))
    보냄 = _보낸기록()
    바쁨 = ["매크로가 실행 중입니다"]
    now = [datetime(2026, 9, 13, 0, 3, 10)]
    said = []
    s = PromptScheduler(store, sender=보냄, now_callback=lambda: now[0],
                        busy_callback=lambda: 바쁨[0], status_callback=said.append)
    assert s.tick()[0]["result"] == "skipped_busy"
    assert s.tick()[0]["result"] == "skipped_busy"
    assert len([m for m in said if "아직 전송하지 못했습니다" in m]) == 1    # 같은 말을 되풀이하지 않는다
    바쁨[0] = None
    now[0] = datetime(2026, 9, 13, 0, 4, 30)
    assert s.tick()[0]["result"] == "sent" and len(보냄.호출) == 1
    assert s.tick() == []                                                # 한 번만 보낸다


# ── 한 회차는 한 번만 - 앱을 다시 켜도(라운드 6, 2026-11-05) ─────────────────────────
# 어느 회차를 다뤘는지가 메모리에만 있어서, 다시 켜면 잊었다. 업데이트는 "30분 안에 예약이 없을 때" 조용히
# 받는데, 방금 보낸 예약은 다음 차례가 내일이라 보낸 직후가 바로 그때다.

def _다시_켠_예약기(store, 보냄, now):
    return PromptScheduler(store, sender=보냄, now_callback=lambda: now)


@pytest.mark.parametrize("repeat", ["daily", "once"])
def test_보낸_직후_앱을_다시_켜도_두_번_보내지_않는다(repeat):
    store = _store()
    store.create(dict(기본, time="00:03", repeat=repeat, date="2026-09-13"))
    보냄 = _보낸기록()
    _다시_켠_예약기(store, 보냄, datetime(2026, 9, 13, 0, 3, 5)).tick()
    assert _다시_켠_예약기(store, 보냄, datetime(2026, 9, 13, 0, 4, 30)).tick() == []
    assert len(보냄.호출) == 1, "다시 켠 앱이 같은 글을 또 전송했다"


def test_보낸_뒤_한참_지나_다시_켜도_놓쳤다고_덮지_않는다():
    store = _store()
    store.create(dict(기본, time="10:00"))
    보냄 = _보낸기록()
    _다시_켠_예약기(store, 보냄, datetime(2026, 9, 13, 10, 0, 5)).tick()
    assert _다시_켠_예약기(store, 보냄, datetime(2026, 9, 13, 15, 0)).tick() == []
    assert store.list()[0]["last_result"] == "sent"


def test_바빠서_미룬_예약이_자정을_넘겨도_보낸다():
    """23:59 예약이 바빠서 미뤄진 채 자정을 넘으면, 예전엔 '오늘 23:59'만 봐서 말없이 사라졌다."""
    store = _store()
    _만든시각(store, store.create(dict(기본, time="23:59")), datetime(2026, 9, 13, 12, 0))
    보냄 = _보낸기록()
    바쁨 = ["매크로가 실행 중입니다"]
    now = [datetime(2026, 9, 13, 23, 59, 5)]
    s = PromptScheduler(store, sender=보냄, now_callback=lambda: now[0], busy_callback=lambda: 바쁨[0])
    assert s.tick()[0]["result"] == "skipped_busy"
    바쁨[0] = None
    now[0] = datetime(2026, 9, 14, 0, 0, 40)
    assert s.tick()[0]["result"] == "sent" and len(보냄.호출) == 1
    assert s.tick() == []


def test_자정_직전_예약을_놓치면_자정_뒤에도_놓쳤다고_남긴다():
    store = _store()
    _만든시각(store, store.create(dict(기본, time="23:58")), datetime(2026, 9, 13, 12, 0))
    보냄 = _보낸기록()
    결과 = _다시_켠_예약기(store, 보냄, datetime(2026, 9, 14, 0, 5)).tick()
    assert 결과 and 결과[0]["result"] == "missed", 결과
    assert 보냄.호출 == []
    assert _다시_켠_예약기(store, 보냄, datetime(2026, 9, 14, 0, 6)).tick() == []    # 한 번만 말한다


def test_지난_시각으로_만들거나_바꾼_예약은_놓쳤다고_하지_않는다():
    """오후 3시에 '매일 10:00'을 만들면 예전엔 바로 \"놓쳤습니다\"가 떴다. 내일 10:00에는 나간다."""
    store = _store()
    만든것 = store.create(dict(기본, time="10:00"))
    _만든시각(store, 만든것, datetime(2026, 9, 13, 15, 0))
    보냄 = _보낸기록()
    assert _다시_켠_예약기(store, 보냄, datetime(2026, 9, 13, 15, 0, 5)).tick() == []
    assert store.list()[0]["last_result"] is None
    assert _다시_켠_예약기(store, 보냄, datetime(2026, 9, 14, 10, 0, 5)).tick()[0]["result"] == "sent"

    # 시각을 바꾸면 바꾼 때부터 센다
    바뀐것 = store.update(만든것["id"], dict(기본, time="09:00"))
    assert 바뀐것["armed_at"] >= 만든것["armed_at"]


def test_보낸_기록을_못_남기면_보내지_않는다():
    """남기지 못한 채 보내면 다시 켰을 때 또 나간다 - 두 번보다 안 보내는 쪽이 안전하다."""
    store = _store()
    store.create(dict(기본, time="00:03"))

    def 못씀(*_a, **_k):
        raise OSError("디스크가 가득 찼습니다")
    store.mark_handled = 못씀
    보냄 = _보낸기록()
    결과 = _scheduler(store, 보냄, datetime(2026, 9, 13, 0, 3, 10)).tick()
    assert 결과[0]["result"] == "failed" and 보냄.호출 == []


def test_예전_파일의_예약도_다시_켜면_두_번_안_보낸다():
    """handled_occurrence 칸이 생기기 전에 만든 예약: 마지막으로 결과를 남긴 시각으로 판단한다."""
    store = _store()
    store.create(dict(기본, time="00:03"))
    with open(store.path, encoding="utf-8") as handle:
        payload = json.load(handle)
    item = payload["schedules"][0]
    for key in ("handled_occurrence", "armed_at"):
        item.pop(key)
    item.update(last_result="sent", last_fired_at=datetime(2026, 9, 13, 0, 3, 5).timestamp())
    with open(store.path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    보냄 = _보낸기록()
    assert _다시_켠_예약기(PromptScheduleStore(store.path), 보냄, datetime(2026, 9, 13, 0, 4)).tick() == []
    assert 보냄.호출 == []


def test_지금_보내기와_예약이_겹쳐_치지_않는다():
    import threading
    store = _store()
    만든것 = store.create(dict(기본, time="00:03"))
    들어감, 놓아줌 = threading.Event(), threading.Event()
    호출 = []

    def 느린송신(**kwargs):
        호출.append(kwargs)
        들어감.set()
        놓아줌.wait(5)
        return {"sent": True}
    s = _scheduler(store, 느린송신, datetime(2026, 9, 13, 0, 3, 10))
    t = threading.Thread(target=lambda: s.fire(만든것))
    t.start()
    assert 들어감.wait(5)
    assert s.fire(만든것)["result"] == "skipped_busy"
    놓아줌.set()
    t.join(5)
    assert len(호출) == 1


def test_유예_내내_바빴으면_앱이_꺼졌다고_하지_않고_바빴던_까닭을_남긴다():
    """r20(2026-11-27): 앱은 켜져 있었고 제 시각에 알았는데, 3분 내내 매크로가 돌아 못 보내면 기록이
    '3분 지나서 확인했습니다 (앱이 꺼져 있었거나 PC가 절전 모드였을 수 있습니다)'로 남아 진짜 까닭이 사라졌다."""
    store = _store()
    만든것 = store.create(dict(기본, time="00:03"))
    _만든시각(store, 만든것, datetime(2026, 9, 12, 12, 0))
    보냄 = _보낸기록()
    now = [datetime(2026, 9, 13, 0, 3, 5)]
    said = []
    s = PromptScheduler(store, sender=보냄, now_callback=lambda: now[0],
                        busy_callback=lambda: "매크로가 실행 중입니다", status_callback=said.append)
    for sec in (5, 90, 179, 185):
        now[0] = datetime(2026, 9, 13, 0, 3, 0) + timedelta(seconds=sec)
        s.tick()
    기록 = store.list()[0]
    assert 보냄.호출 == []
    assert 기록["last_result"] == "missed"
    assert "꺼져 있었거나" not in 기록["last_detail"], 기록["last_detail"]
    assert "매크로가 실행 중입니다" in 기록["last_detail"]
    assert "매크로가 실행 중입니다" in said[-1]
    now[0] = datetime(2026, 9, 13, 0, 9, 0)
    assert s.tick() == [], "같은 회차를 또 다뤘다"


def test_꺼져_있다가_한참_뒤_켜지면_여전히_놓쳤다고_남긴다():
    store = _store()
    만든것 = store.create(dict(기본, time="00:03"))
    _만든시각(store, 만든것, datetime(2026, 9, 12, 12, 0))
    s = PromptScheduler(store, sender=_보낸기록(), now_callback=lambda: datetime(2026, 9, 13, 3, 0, 0))
    s.tick()
    assert "꺼져 있었거나" in store.list()[0]["last_detail"]



# ── 시계가 뒤로 가거나 시각이 없을 때(r22, 2026-11-28) ─────────────────────────────────────
# 엔진 시간 조건은 서머타임을 다뤘는데(4차 점검 A4, test_dst_time_conditions) 같은 일을 하는 AI 이어가기는 몰랐다.

def _시계_예약기(store, 보냄, now):
    return PromptScheduler(store, sender=보냄, now_callback=lambda: now[0])


@pytest.mark.parametrize("되돌린_시각", [datetime(2026, 11, 1, 1, 0, 0),      # 가을 서머타임: 01:59:59 다음이 01:00:00
                                         datetime(2026, 11, 1, 1, 20, 0)])
def test_시계가_뒤로_가서_같은_시각이_다시_와도_한_번만_보낸다(되돌린_시각):
    store = _store()
    만든것 = store.create(dict(기본, time="01:30"))
    _만든시각(store, 만든것, datetime(2026, 10, 28, 12, 0))
    보냄 = _보낸기록()
    now = [datetime(2026, 11, 1, 1, 30, 2)]
    s = _시계_예약기(store, 보냄, now)
    assert s.tick()[0]["result"] == "sent"
    now[0] = 되돌린_시각
    assert s.tick() == [], "시계가 돌아가자 어제 회차를 놓쳤다고 적었다"
    now[0] = datetime(2026, 11, 1, 1, 30, 2)                 # 두 번째 01:30
    assert s.tick() == [] and len(보냄.호출) == 1, "같은 글이 두 번 나갔다"
    assert store.list()[0]["last_result"] == "sent"
    # 다시 켠 앱도 같다
    assert _시계_예약기(store, 보냄, [datetime(2026, 11, 1, 1, 10, 0)]).tick() == []


def test_봄_서머타임에_없는_시각은_뛰어넘은_뒤_보낸다(monkeypatch):
    import backend.prompt_scheduler as ps
    monkeypatch.setattr(ps, "_dst_gap_seconds", lambda dt: 3600 if dt == datetime(2026, 3, 8, 2, 30) else 0)
    store = _store()
    만든것 = store.create(dict(기본, time="02:30"))
    _만든시각(store, 만든것, datetime(2026, 3, 8, 0, 0))
    보냄 = _보낸기록()
    said = []
    s = PromptScheduler(store, sender=보냄, now_callback=lambda: datetime(2026, 3, 8, 3, 0, 5),
                        status_callback=said.append)
    assert s.tick()[0]["result"] == "sent" and len(보냄.호출) == 1
    assert any("서머타임" in m for m in said), said
    assert "꺼져 있었거나" not in (store.list()[0].get("last_detail") or "")


def test_한때_미래로_잘못_맞춘_시계의_기록은_예약을_막지_않는다():
    store = _store()
    만든것 = store.create(dict(기본, time="09:00"))
    _만든시각(store, 만든것, datetime(2026, 9, 1, 12, 0))
    store._merge(만든것["id"], {"handled_occurrence": "2027-01-05T09:00:00"})   # 시계가 2027년이었을 때 남은 기록
    보냄 = _보낸기록()
    assert _시계_예약기(store, 보냄, [datetime(2026, 9, 13, 9, 0, 3)]).tick()[0]["result"] == "sent"


def test_바빴던_까닭이_서버의_실제_문구여도_글이_어색하지_않다():
    """r17~21 재검토: 실제 바쁨 문구는 '…먼저 끝내세요.'로 끝나 기록에 '끝내세요..'와 명령문이 그대로 붙었다."""
    store = _store()
    만든것 = store.create(dict(기본, time="00:03"))
    _만든시각(store, 만든것, datetime(2026, 9, 12, 12, 0))
    now = [datetime(2026, 9, 13, 0, 3, 5)]
    said = []
    s = PromptScheduler(store, sender=_보낸기록(), now_callback=lambda: now[0], status_callback=said.append,
                        busy_callback=lambda: "매크로 또는 액션 테스트 실행을 먼저 종료하세요.")
    for sec in (5, 185):
        now[0] = datetime(2026, 9, 13, 0, 3, 0) + timedelta(seconds=sec)
        s.tick()
    detail = store.list()[0]["last_detail"]
    assert ".." not in detail and ".." not in said[-1], (detail, said[-1])
    assert "이유: 매크로 또는 액션 테스트 실행을 먼저 종료하세요)" in detail, detail


def test_이미_지난_시각으로_만든_예약은_3분_안이어도_바로_보내지_않는다():
    """도움말: '이미 지난 시각으로 예약을 새로 만들거나 시각을 바꾸면 … 다음 회차부터 보냅니다'. 예전엔 유예 3분 안쪽 길이
    만든 시각을 안 봐서 00:04에 00:03 예약을 만들면 바로 사용자가 앞에 둔 창에 글을 쳤다(r17~21 재검토 실측)."""
    store = _store()
    만든것 = store.create(dict(기본, time="00:03"))
    _만든시각(store, 만든것, datetime(2026, 9, 13, 0, 4, 0))
    보냄 = _보낸기록()
    s = PromptScheduler(store, sender=보냄, now_callback=lambda: datetime(2026, 9, 13, 0, 4, 10))
    assert s.tick() == [] and 보냄.호출 == []
    다음날 = PromptScheduler(store, sender=보냄, now_callback=lambda: datetime(2026, 9, 14, 0, 3, 5))
    assert 다음날.tick()[0]["result"] == "sent", "다음 회차는 전송해야 한다"
