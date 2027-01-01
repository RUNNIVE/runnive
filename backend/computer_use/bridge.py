# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""다리 — 4.2 IR(메모리, 0.3) 중 고른 단계의 사건을 Phase 3 변환기(`trace_conversion`)가 받는 IR 0.2 모양으로.

**모양만 바꾼다.** 어떤 동작을 어떻게 옮길지(상태·결정·매개변수·셸 허용)는 전부 `trace_conversion`이 정한다.
여기서 하는 일: 칸 이름 바꾸기, 좌표 기준(프레임) 만들기, provider 키 이름을 Ornel 키 이름으로 바꾸기.

- 사건 id = 원본 고유 ID(native_id) → 결정의 키가 곧 4.2 덮개의 기준점이다.
- Claude 전체 화면 캡처 좌표: 지금 화면 크기 ÷ 기록 좌표 기준 크기(`to_desktop: inferred`). 화면을 바꾼 기록이면 `unknown`.
- Codex 창 캡처 좌표: `window_screenshot` + 창(제목·앱). 창 안 좌표 변환은 기록에 없다(`to_client: unknown`).
- 사람 개입 표지 단계는 `human.marker` 사건 하나가 된다.
- Codex 브라우저 탭: Playwright 대상(element)은 그대로 target.element로, 탭 안 좌표는 페이지 좌표(page_viewport_css)로,
  탭 만들기는 page.setup/newPage로. 의미는 바꾸지 않고 칸 이름만 맞춘다(무엇을 옮길지는 trace_conversion이 정한다).
- IR이 promote=False로 표시한 사건(Claude 앱 안 브라우저)은 0.3 때와 같은 맥락 사건(browser_pane)으로 넘긴다 -
  변환할 근거가 없다. 예외: 요소 번호(ref)를 같은 탭·페이지의 관찰로 풀어 의미 대상(element)을 얻은 클릭·칸 입력은
  Codex 대상과 **같은 모양**으로 공통 경로에 넘긴다(변환기가 지원 여부를 정한다). 관찰은 지금처럼 관찰이다.
  좌표·포커스 입력만 있는 사건은 넘기지 않는다 - 페이지 좌표나 데스크톱 입력으로 바뀌지 않게.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

BRIDGE_VERSION = 7          # 2: 풀린 Claude 앱 안 브라우저 대상(클릭·칸 입력)을 공통 경로로
#                             3: Codex 데스크톱 요소(번호로 고른 클릭·값 넣기)를 desktop_element로
#                             6: 앱 안 브라우저의 주소 가기·창 크기·탭 고르기
#                             4: 키 반복·누르고 있기, 스크롤·끌기의 보조키  5: 파일 내용·결과 상태

# Claude computer-use(xdotool 이름) → Ornel 키 이름. 모르는 이름은 소문자 그대로.
_KEY_NAMES = {
    "return": "enter", "kp_enter": "enter", "escape": "esc", "page_down": "page down", "page_up": "page up",
    "next": "page down", "prior": "page up", "super": "windows", "super_l": "windows", "cmd": "windows",
    "control": "ctrl", "control_l": "ctrl", "control_r": "ctrl", "alt_l": "alt", "alt_r": "alt",
    "shift_l": "shift", "shift_r": "shift", "backspace": "backspace", "delete": "delete", "space": "space",
    "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
    "kp_multiply": "*", "multiply": "*", "kp_add": "plus", "kp_subtract": "-", "kp_divide": "/", "divide": "/",
    # 숫자판 키(Codex 0.179: Numpad_Multiply). 같은 글자를 내는 키로 옮긴다.
    "numpad_multiply": "*", "numpad_add": "plus", "numpad_subtract": "-", "numpad_divide": "/",
    "numpad_decimal": ".", "numpad_enter": "enter", **{f"numpad_{n}": str(n) for n in range(10)},
}


# 풀린 브라우저 대상으로 공통 변환 경로에 넘기는 동작. 그 밖(키·스크롤·끌기·이동·포커스 입력)은 맥락 사건으로 막는다.
_LIFTABLE = frozenset({"pointer.click", "text.input"})
# 정리하거나 준비만 하는 브라우저 일 - 다시 할 필요가 없다.
_PANE_TIDY = {"browser.close": "탭을 닫은 것이라 재생할 필요가 없습니다.",
              "browser.preview_stop": "미리보기 서버를 끈 것이라 재생할 필요가 없습니다.",
              "browser.new_page": "RUNNIVE 브라우저가 페이지를 스스로 엽니다.",
              "browser.resize": "브라우저 창 크기만 변경한 것이라 재생할 필요가 없습니다.",
              "browser.tab_select": "RUNNIVE 브라우저는 탭 하나로 재생합니다."}
# 주소로 가기. 개발 서버 이름으로 미리보기를 켠 것(주소 없음)은 넘기지 않는다.
_PANE_GOTO = frozenset({"browser.navigate", "browser.preview_start"})


def _lifted(ev: dict) -> bool:
    """promote=False 사건 중 공통 경로에 넘길 것: ref를 확실히 풀어 얻은 대상이 있는 클릭·칸 입력."""
    return ev.get("ref_state") == "resolved" and bool(ev.get("element")) and ev["kind"] in _LIFTABLE


def chord(keys: Any) -> Optional[str]:
    if not isinstance(keys, str) or not keys.strip():
        return None
    parts = [p.strip().lower() for p in keys.replace(" ", "").split("+") if p.strip()]
    return "+".join(_KEY_NAMES.get(p, p) for p in parts)


def _frame(frames: Dict[str, Any], point: Optional[dict], window: Optional[dict], desktop: Optional[Tuple[int, int]],
           multi_display: bool, window_shots: bool = False, page: bool = False) -> Optional[str]:
    if not point or point.get("x") is None or point.get("y") is None:
        return None
    fw, fh = point.get("fw"), point.get("fh")
    if page:
        # 브라우저 탭 안 좌표 - 화면·창 좌표로 바꿀 근거가 없다(변환기가 '페이지 안 좌표'로 다룬다).
        frames.setdefault("P", {"kind": "page_viewport_css", "to_desktop": {"status": "unknown"}})
        return "P"
    if window or window_shots:
        # Codex 캡처는 늘 창 캡처다. 어느 창인지 모르면 창 없이 둔다(변환기가 근거 없음으로 본다).
        fid = f"W{fw}x{fh}"
        frames.setdefault(fid, {"kind": "window_screenshot", "width": fw, "height": fh,
                                "to_desktop": {"status": "unknown"}, "to_client": {"status": "unknown"}})
        return fid
    fid = f"D{fw}x{fh}"
    if fid not in frames:
        if fw and fh and desktop and not multi_display:
            to_desktop = {"status": "inferred", "scale_x": desktop[0] / fw, "scale_y": desktop[1] / fh,
                          "offset_x": 0, "offset_y": 0,
                          "basis": f"기록 좌표 기준 {fw}×{fh} → 지금 주 화면 {desktop[0]}×{desktop[1]}"}
        else:
            to_desktop = {"status": "unknown"}
        frames[fid] = {"kind": "display_screenshot", "width": fw, "height": fh, "to_desktop": to_desktop}
    return fid


def app_key(app: Any) -> str:
    """기록의 앱 표기를 실행 파일 이름으로. Codex는 'process:C:\\…\\python.exe'처럼 전체 경로를 적는다 -
    그대로 쓰면 창 찾기(실행 파일 이름 비교)가 늘 빗나가고, 화면·덮개에 사용자 폴더 경로가 남는다."""
    text = str(app or "").strip()
    if text.lower().startswith("process:"):
        text = text[len("process:"):]
    return text.replace("\\", "/").rsplit("/", 1)[-1]


def program_title(title: str) -> str:
    """'문서 이름 - 프로그램' 제목에서 프로그램 부분만. 문서 이름은 재생 때마다 달라 창을 못 찾게 하고,
    파일 이름이 매크로에 남는다. 더 좁혀야 하면 검토 화면의 제목 고치기로 되돌린다."""
    tail = title.rsplit(" - ", 1)[-1].strip()
    return tail if len(tail) >= 2 else title


def _window(ev: dict, overrides: Dict[str, str]) -> Optional[dict]:
    win = ev.get("window")
    if not isinstance(win, dict) or not win.get("title"):
        return None
    app = app_key(win.get("app"))
    title = overrides.get(app) or program_title(win["title"])
    # 창 바인딩의 process 칸은 실행 파일 이름이다. 기록의 앱 이름이 실행 파일 이름일 때만 넘긴다.
    return {"title": title, "app": app if app.lower().endswith(".exe") else ""}


def to_conversion_ir(steps: Iterable[dict], *, provider: str, desktop: Optional[Tuple[int, int]] = None,
                     multi_display: bool = False, secret_steps: Iterable[str] = (),
                     window_titles: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    frames: Dict[str, Any] = {}
    events: List[Dict[str, Any]] = []
    secret = set(secret_steps)
    titles = dict(window_titles or {})
    window_shots = provider == "codex"
    seq = 0
    for step in steps:
        if step.get("role") == "human":
            seq += 1
            events.append({"id": step["id"], "seq": seq, "class": "control", "kind": "human.marker",
                           "reason": step.get("human_reason")})
            continue
        for ev in step.get("events") or []:
            seq += 1
            out = {"id": ev["native_id"], "seq": seq, "description": ev.get("description"), "call": ev.get("call")}
            window = _window(ev, titles)
            if window:
                out["window_app"] = app_key((ev.get("window") or {}).get("app"))
            out.update({k: True for k in ("window_lost", "maybe") if ev.get(k)})
            kind, cls = ev["kind"], ev["cls"]
            point = ev.get("point")
            target: Dict[str, Any] = {}
            page = bool(ev.get("page"))
            fid = _frame(frames, point, window, desktop, multi_display, window_shots, page)
            if ev.get("other_shot"):
                target["dialog_point"] = {"x": point["x"], "y": point["y"]}
            elif fid:
                target["point"] = {"x": point["x"], "y": point["y"], "frame": fid}
            if window:
                target["window"] = window
            if ev.get("element"):
                target["element"] = dict(ev["element"])
            if ev.get("ax_wanted"):
                # 번호로 고른 데스크톱 요소. 신원(종류·이름·ID)을 풀었으면 desktop_element로, 못 풀었어도
                # ax_wanted는 넘긴다 - 변환기가 '포커스에 입력'·'좌표 없음'으로 잘못 옮기지 않게.
                target["ax_wanted"] = True
                if ev.get("ax"):
                    target["desktop_element"] = dict(ev["ax"])
            if ev.get("promote") is False and kind == "wait":
                out.update({"class": "action", "kind": "wait.explicit", "seconds": ev.get("seconds")})
            elif ev.get("promote") is False and kind in _PANE_GOTO and re.match(r"https?://", str(ev.get("url") or "")):
                out.update({"class": "control", "kind": "page.setup", "api": "goto", "url": ev["url"]})
            elif ev.get("promote") is False and kind in _PANE_TIDY:
                out.update({"class": "control", "kind": "tidy", "reason": _PANE_TIDY[kind]})
            elif ev.get("promote") is False and cls != "observation" and not _lifted(ev):
                out.update({"class": "context", "kind": "browser_pane", "tool": ev.get("tool"),
                            "readonly": ev.get("readonly") is True})
            elif cls == "context":
                out.update({"class": "context", "kind": kind, "tool": ev.get("tool"), "shell": ev.get("shell"),
                            "command": ev.get("command"), "cwd": ev.get("cwd"), "timeout_s": ev.get("timeout_s"), "dur_ms": ev.get("dur_ms"),
                            "files": ev.get("files"), "background": bool(ev.get("background")), "status": ev.get("status"),
                            "shell_guessed": bool(ev.get("shell_guessed")),
                            "readonly": bool(ev.get("readonly"))})
            elif cls == "observation":
                out.update({"class": "observation", "kind": kind})
            elif kind == "pointer.click":
                out.update({"class": "action", "kind": kind, "button": ev.get("button") or "left",
                            "count": ev.get("count") or 1, "target": target})
                if ev.get("modifiers"):
                    out["modifiers"] = ev["modifiers"]
                if ev.get("target_name"):
                    out["target_name"] = ev["target_name"]
            elif kind == "text.input":
                text = ev.get("text")
                value = {"value": text, "length": len(text)} if isinstance(text, str) else {"length": None}
                if step["id"] in secret:
                    value["redacted"] = True
                elif step.get("value_source") in ("user_request", "observed", "generated"):
                    value["plain"] = True           # 검토가 어느 칸인지까지 보고 비밀이 아니라고 했다
                if ev.get("ax_wanted"):
                    # 번호로 고른 앱 입력칸의 값 바꾸기(sky.set_value). 창과 요소 신원을 같이 넘긴다.
                    out.update({"class": "action", "kind": kind, "mode": ev.get("mode") or "replace_value",
                                "target": {k: v for k, v in target.items()
                                           if k in ("ax_wanted", "desktop_element", "window")}, "text": value})
                elif ev.get("element") or ev.get("mode"):
                    # 브라우저 대상 입력: fill은 그 칸 값을 바꾸기(replace_value), 덧붙여 치기(type_into)는 변환기에 없다
                    out.update({"class": "action", "kind": kind, "mode": ev.get("mode") or "replace_value",
                                "target": {k: v for k, v in target.items() if k == "element"}, "text": value})
                else:
                    out.update({"class": "action", "kind": kind, "mode": "insert_at_focus",
                                "target": {"focus": "current", **({"window": window} if window else {})}, "text": value})
            elif kind == "key.press":
                out.update({"class": "action", "kind": kind, "chord": chord(ev.get("keys")),
                            "repeat": ev.get("repeat", 1), "hold": bool(ev.get("hold")),
                            **({"target": {"window": window}} if window else {})})
            elif kind == "pointer.scroll":
                out.update({"class": "action", "kind": kind, "direction": ev.get("direction"),
                            "amount": ev.get("amount"), "unit": ev.get("unit"), "target": target,
                            **({"modifiers": ev["modifiers"]} if ev.get("modifiers") else {})})
            elif kind == "pointer.drag":
                fid2 = _frame(frames, ev.get("point2"), window, desktop, multi_display, window_shots, page)
                if fid2:
                    target["point_to"] = {"x": ev["point2"]["x"], "y": ev["point2"]["y"], "frame": fid2}
                out.update({"class": "action", "kind": kind, "target": target,
                            "path_points": len(ev["path_points"]) if len(ev.get("path_points") or []) > 2 else None,
                            **({"modifiers": ev["modifiers"]} if ev.get("modifiers") else {})})
            elif kind == "sky.activate_window" and window:
                out.update({"class": "action", "kind": kind, "target": {"window": window}})
            elif kind == "app.open":
                out.update({"class": "control", "kind": "app.launch", "app": ev.get("target_app") or ev.get("app")})
            elif kind == "browser.navigate":
                out.update({"class": "control", "kind": "page.setup", "api": "goto", "url": ev.get("url")})
            elif kind == "browser.new_page":
                out.update({"class": "control", "kind": "page.setup", "api": "newPage"})
            elif kind == "access.request":
                out.update({"class": "control", "kind": "access.request"})
            elif kind == "wait":
                out.update({"class": "action", "kind": "wait.explicit", "seconds": ev.get("seconds")})
            else:
                out.update({"class": "control" if cls == "control" else "action", "kind": kind})
            events.append(out)
    return {"ir_version": "0.2-bridge", "bridge_version": BRIDGE_VERSION,
            "source": {"family": f"{provider}_cu", "adapter": "computer_use.bridge"},
            "frames": frames, "events": events, "intervals": []}
