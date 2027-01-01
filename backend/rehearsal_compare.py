# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Bounded comparisons. No clip bytes, mock values or proposal metadata become macro fields."""
import copy
from dataclasses import replace
import io
import math
import secrets
import time
import uuid

from . import rehearsal_assets
from .rehearsal_model import ExampleOutput, Instruction, StepRef
from .rehearsal_runs import simulate


def integer(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError
    return n


def candidates(items, text):
    return [item for item in items if text and text in item["label"]]


def map_point(saved, shown, point):
    if (not saved.get("identity") or not saved.get("scale")
            or any(saved[k] != shown[k] for k in ("bounds", "window", "identity", "scale", "pixels"))):
        raise ValueError
    x, y = point
    l, t, r, b = shown["box"]
    w, h = saved["pixels"]
    if not (w > 0 and h > 0 and l <= x < r and t <= y < b
            and math.isclose((r-l)/(b-t), w/h, rel_tol=1e-6)):
        raise ValueError
    a, c, d, e = saved["bounds"]
    px = a + math.floor((x-l)*(d-a)/(r-l))
    py = c + math.floor((y-t)*(e-c)/(b-t))
    left, top, right, bottom = saved["window"]
    if not left <= px < right or not top <= py < bottom:
        raise ValueError
    return [px, py]


def wait_region_allowed(geom, rect, masks):
    if not geom.get("identity") or not geom.get("scale") or not isinstance(masks, list):
        return False
    l,t,r,b = geom["bounds"]
    w,h = geom["pixels"]
    x,y,u,v = rect
    if not (0 <= x < u <= w and 0 <= y < v <= h and l < r and t < b):
        return False
    left,top = l+math.floor(x*(r-l)/w), t+math.floor(y*(b-t)/h)
    right,bottom = l+math.ceil(u*(r-l)/w), t+math.ceil(v*(b-t)/h)
    a,c,d,e = geom["window"]
    return (a <= left < right <= d and c <= top < bottom <= e and
            not any(left < mr and ml < right and top < mb and mt < bottom
                    for ml,mt,mr,mb in masks))


def scan(store, links, body):
    job = prepare_scan(store, links, body)
    return job if "status" in job else run_scan(job)


# Claude Code: 검사 전체를 앱 잠금 안에서 돌리면 장면 칸의 4초 신호가 막혀 사진이 닫혔다.
# 잠금 안에서는 확인과 원본 바이트 읽기만 하고, 비교는 run_scan에서 잠금 밖에서 한다.
def prepare_scan(store, links, body):
    key, aid = body["key"], body["action"]
    if body.get("approved") is not True or aid not in links or key != links[aid][0]:
        raise ValueError
    info = store.read(key)
    times = info["times"]
    first = integer(body["first"], 0, len(times)-1)
    last = integer(body["last"], first, min(first+59, len(times)-1))
    reference = integer(body["reference"], first, last)
    # local comparison only, no reusable image.
    if body.get("wait_preview"):
        geom = info.get("geometry", {}).get(str(reference), {})
        if (body["old"] != body["new"] or reference not in links[aid][1]
                or not wait_region_allowed(geom, body["new"], body.get("_masks"))):
            return dict(status="masked")
    integer(body["hold"], 0, 600000)
    integer(body["timeout"], 1, 600000)
    mode, failure = body["mode"], body["failure"]
    threshold = body["threshold"]
    if (mode not in ("visible","absent","again") or failure not in ("stop","skip")
            or type(threshold) not in (int,float) or not 0 < threshold <= 1):
        raise ValueError

    frames = {}
    for i in range(first, last+1):
        try:
            if info["kind"] == "photo":
                # approve()와 같은 확인을 하되, 한 장마다 PNG로 다시 압축하지 않는다.
                if info["offsets"][i][1] > rehearsal_assets.MAX_INPUT:
                    raise ValueError
                frames[i] = store.read(key, i)
            else:
                frames[i] = rehearsal_assets.approve(store, links, dict(action=aid, key=key, index=i, pts=times[i]), True)
        except (ValueError, OSError):
            if i == reference:
                raise
            frames[i] = None
    return dict(body=body, times=times, kind=info["kind"], breaks=info["breaks"],
                first=first, last=last, reference=reference, frames=frames)


def _decode(raw):
    import numpy as np
    from PIL import Image, UnidentifiedImageError
    if raw is None or not 0 < len(raw) <= rehearsal_assets.MAX_INPUT:
        raise ValueError
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG")) as original:
            if original.width * original.height > rehearsal_assets.MAX_PIXELS or getattr(original, "is_animated", False):
                raise ValueError
            image = original.convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError from exc
    image.thumbnail((1280, 720), Image.Resampling.LANCZOS)
    return np.array(image)


# 회색조 표준편차가 이보다 작으면 무늬가 아니라 사진 압축의 잔무늬다.
PLAIN_STD = 2.0


def run_scan(job):
    import cv2
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    body, times, frames = job["body"], job["times"], job["frames"]
    first, last, reference = job["first"], job["last"], job["reference"]
    hold, timeout = body["hold"], body["timeout"]
    mode, failure = body["mode"], body["failure"]
    threshold = min(body["threshold"], 0.999)      # float32라 똑같은 그림도 1.0이 안 된다(엔진의 _usable_threshold와 같다)
    ref = _decode(frames[reference])
    gray_ref = cv2.cvtColor(ref, cv2.COLOR_RGB2GRAY)
    height, width = ref.shape[:2]
    templates = {}
    for side in ("old","new"):
        x,y,r,b = body[side]
        integer(x,0,width-1)
        integer(y,0,height-1)
        integer(r,x+1,width)
        integer(b,y+1,height)
        # 이미지 조건이 실행 때 쓰는 비교(회색조, 평균을 뺀 무늬 비교)와 같다. 색 차이의 평균으로 재면 빈 배경이 넓은
        # 네모에서 방금 나타난 글자가 묻혀 '이미 보이던 화면'이 됐다. 무늬가 없는 네모만 색으로 견준다.
        pattern = gray_ref[y:b,x:r]
        plain = float(pattern.std()) < PLAIN_STD
        templates[x,y,r,b] = (plain, ref[y:b,x:r] if plain else pattern)
    deadline = time.monotonic()+8

    def measure(raw):
        """한 장에서 영역마다 (자리, 점수, 보임, 여러 곳). 읽지 못하면 None, 시간이 다 됐으면 "late"."""
        if time.monotonic() > deadline:
            return "late"
        try:
            image = _decode(raw)
            if image.shape != ref.shape:
                return None
            found = {}
            gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
            for rect, (plain, template) in templates.items():
                if plain:
                    scores = 1-np.sqrt(np.maximum(0,cv2.matchTemplate(image, template, cv2.TM_SQDIFF))/template.size)/255
                else:
                    scores = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
                _, score, _, at = cv2.minMaxLoc(scores)
                visible = score >= threshold
                multiple = False
                if visible:
                    x,y = at
                    h,w = template.shape[:2]
                    scores[max(0,y-h+1):y+h, max(0,x-w+1):x+w] = -np.inf
                    multiple = bool(scores.max() >= threshold)
                found[rect] = (list(at) if visible else None, round(score,5), visible, multiple)
            return found
        except (ValueError, OSError, cv2.error):
            return None

    # Claude Code (2026-12-22): 한 장 비교에 0.15초가 들어 60장이 8초 제한에 걸렸다. 화면이 안 바뀐 동안의
    # 사진은 바이트까지 똑같으니 한 번만 비교하고, 서로 다른 사진은 네 장씩 나눠 비교한다. 판정은 같다.
    distinct = list(dict.fromkeys(frames[i] for i in range(first,last+1)))
    with ThreadPoolExecutor(4) as pool:
        measured = dict(zip(distinct, pool.map(measure, distinct)))
    rows, gaps, previous, since, absent = [], [], {}, {}, set()
    difference = None

    def forget():
        previous.clear()
        since.clear()
        absent.clear()

    for i in range(first,last+1):
        stamp = times[i]
        if i > first and (stamp-times[i-1] > (200 if job["kind"] == "video" else 1500)
                          or any(times[i-1] < cut <= stamp for cut in job["breaks"])):
            gaps.append([times[i-1],stamp])
            forget()
        found = measured[frames[i]]
        if found == "late":
            gaps.append([stamp,times[last]])
            break
        if found is None:
            gaps.append([times[max(first,i-1)],times[min(last,i+1)]])
            forget()
            continue
        row = dict(index=i, pts=stamp)
        for side in ("old","new"):
            at, score, visible, multiple = found[tuple(body[side])]
            if not visible:
                absent.add(side)
            reappeared = visible and side in absent
            matches = (not visible if mode == "absent" else reappeared if mode == "again" else visible)
            if not matches:
                since.pop(side,None)
            stable = stamp-since.setdefault(side,stamp) if matches else 0
            row[side] = dict(at=at, score=score, visible=visible, held=matches and stable >= hold, stable=stable,
                             ambiguous=multiple, reappeared=reappeared and not previous.get(side))
            previous[side] = visible
        if difference is None and any(row["old"][k] != row["new"][k] for k in ("visible","held")):
            difference = i
        rows.append(row)
    return dict(rows=rows, tested=len(rows), gaps=gaps, difference=difference,
                draft=dict(timeout=timeout, failure=failure, mode=mode, hold=hold))


def compare(program, scenario, body):
    items = list(program.instructions)
    if not items:
        raise ValueError
    last = len(items)-1
    through = integer(body.get("through", last), 0, last)
    index = integer(body.get("index",0), 0, last)
    delay = integer(body.get("wait_ms",0),0,600000)
    variant = scenario
    if "example" in body:
        example = body["example"]
        ref = items[integer(example["index"],0,last)].ref
        value = example["value"]
        if not ref.action_id or example.get("approved") is not True or not isinstance(value,str) or not 0 < len(value) <= 120:
            raise ValueError
        variant = replace(scenario,examples=(ExampleOutput(ref.action_id,ref.slot,value),))
    if "skip" in body:
        n = integer(body["skip"],0,last)
        if items[n].kind not in ("click","key_tap","wait"):
            raise ValueError
        items[n] = Instruction(items[n].ref,"wait")
    if "point" in body:
        if items[index].kind != "click":
            raise ValueError
        items[index] = replace(items[index],point=tuple(point(body["point"])))
    if delay:
        items.insert(through+1,Instruction(items[through].ref,"wait",duration_us=delay*1000))
        through += 1

    def run(prog, sc, end):
        return simulate(prog, sc, 0, end, None, not bool(sc.examples), lambda:False)["outcome"]

    before = run(program,scenario,last)
    after = run(replace(program,instructions=tuple(items)),variant,through)
    events = after["trace"]
    at = max((e["details"]["index"] for e in events if e["kind"]=="cursor"),default=-1)
    from itertools import zip_longest
    diff = next((i for i,(a,b) in enumerate(zip_longest(before["trace"], events)) if a != b),None)
    points = []
    if body.get("probe") is True:
        if "point" not in body or any(k in body for k in ("example","through","skip","wait_ms")):
            raise ValueError
        x,y = point(body["point"])
        for dx,dy in ((0,0),(-1,0),(1,0),(0,-1),(0,1)):
            tested = items.copy()
            tested[index] = replace(items[index],point=(x+dx,y+dy))
            verification = run(replace(program,instructions=tuple(tested)),scenario,last)
            hit = next((e for e in verification["trace"] if e["step"] and
                        e["step"]["step"] == items[index].ref.step and e["step"]["slot"] == items[index].ref.slot
                        and e["kind"] in ("query","order_selected","cell_focus")),None)
            points.append(dict(point=[x+dx,y+dy],verified=bool(hit and verification["verdict"]=="passed")))
    return dict(before=before, after=after, points=points, difference=diff, remaining=len(items)-at-1,
                same_start=True, comparable=not any(e["kind"]=="unsupported" for e in before["trace"]+events))


def point(coords):
    x,y = coords
    return [integer(n,-1000000,1000000) for n in (x,y)]

def propose_input(service, macro, body):
    """사이클·줄·액션·입력 번호로 바로 가리킨다. 모의 실행은 반복·드래그·꺼 둔 줄에서 멈춰 그 뒤 입력을 못 찾는다."""
    cycle, step, aid, slot = body["scope"]["cycle"], body["step"], body["action"], body["slot"]
    integer(cycle,0,len(macro.cycles)-1)
    integer(step,0,len(macro.cycles[cycle]["actions"])-1)
    action = macro.actions[aid]
    integer(slot,0,len(action["coords"])-1)
    buttons = action.get("buttons") or []
    if (action.get("coord_space") == "relative"
            or (buttons[slot] if slot < len(buttons) else "left") not in ("left","right","middle","double")):
        raise ValueError
    ref = StepRef(macro.revision,aid,cycle,step,slot)
    return _propose(service, macro, ref, action["coords"][slot], body)


def propose(service, macro, program, body):
    item = program.instructions[integer(body["index"],0,len(program.instructions)-1)]
    if item.kind != "click" or item.relative:
        raise ValueError
    return _propose(service, macro, item.ref, item.point, body)


def _propose(service, macro, ref, before, body):
    aid = ref.action_id
    if macro.actions[aid].get("type") not in ("single","record","multi"):
        raise ValueError
    slot = ref.slot or 0
    only = body.get("only")
    uses = [[i,j] for i,c in enumerate(macro.cycles) for j,s in enumerate(c.get("actions",()))
            if isinstance(s,dict) and s.get("action_id")==aid]
    if type(only) is not bool or only and ("cycle" not in body["scope"] or [ref.cycle,ref.step] not in uses):
        raise ValueError
    target = point(body["point"])
    if "shown" in body:
        link = service.library.links[aid]
        info = service.library.store.read(link[0])
        mark = link[1][slot]
        geometry = info["geometry"][str(mark)]
        if (body["shown"].get("index") != mark or body["shown"].get("key") != link[0]
                or target != map_point(geometry,body["shown"],body["pointer"])):
            raise ValueError
    token = secrets.token_hex(16)
    service.proposal = (token, time.monotonic()+120, copy.deepcopy(body), ref)
    return dict(approval=token, uses=uses, before=list(before), after=target, slot=slot,
                pairs_unchanged=True, only=only)


def apply(service, server, body):
    # Recompile under the document guard. Consume exactly once, including failed confirmations.
    with server._RECORD_REVIEW_DOCUMENT_LOCK:
        previous = service.proposal
        service.proposal = None
        args = dict(body)
        token = args.pop("approval",None)
        if not previous or token != previous[0] or time.monotonic() > previous[1] or args != previous[2]:
            raise ValueError
        service.call("runs",args)
        service.proposal = None
        ref = previous[3]
        aid, slot = ref.action_id, ref.slot or 0
        engine = server.engine
        source = engine.actions[aid]
        updated = copy.deepcopy(source)
        updated["coords"] = list(updated["coords"])
        if updated.get("click_snaps") and "click_snap_slots" not in updated:
            slots = []
            for i, (x,y) in enumerate(updated["coords"]):
                buttons = updated.get("buttons") or []
                name = buttons[i] if i < len(buttons) else "left"
                key = engine._click_snap_key(name,x,y)
                slots.append(key if key in updated["click_snaps"] else None)
            updated["click_snap_slots"] = slots
        moved = point(args["point"])
        if list(moved) != list(source["coords"][slot]) and slot < len(updated.get("click_snap_slots") or []):
            # 옮긴 클릭은 옛 확인 그림을 찾지 않고 옮긴 자리를 누른다(main.js _recClickPicture와 같은 규칙).
            updated["click_snap_slots"] = list(updated["click_snap_slots"])
            updated["click_snap_slots"][slot] = None
        updated["coords"][slot] = moved
        if server._action_settings_error(updated):
            raise ValueError
        new = aid
        if args["only"]:
            new = str(uuid.uuid4())
            updated["id"] = new
            updated["name"] = server.make_copy_name(source.get("name") or "액션",
                                                   {a.get("name") for a in engine.actions.values()})
        server.save_snapshot()
        with service.library.lock:
            if new != aid:
                engine.action_order.append(new)
                engine.cycles[ref.cycle]["actions"][ref.step]["action_id"] = new
                engine.invalidate_action_name_cache()
                if aid in service.library.links:
                    service.library.links[new] = copy.deepcopy(service.library.links[aid])
            engine.actions[new] = updated
            service.library.edit(new,updated,list(range(len(updated["coords"]))))
        server.broadcast_state_update()
        return {"status":"updated"}
