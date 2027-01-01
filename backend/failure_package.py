# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실패 하나를 폴더 하나로 남긴다 - 사람이 읽을 보고서와 기계가 읽을 데이터.

매크로가 실패하면 화면의 실패 요약(macro_core._record_failure)은 창을 닫으면 사라진다.
그런데 "어젯밤에 왜 멈췄지"를 나중에 들여다보려면 그때의 화면, 찾던 이미지, 직전
실행 단계가 함께 남아 있어야 한다. 그래서 실패마다 폴더 하나를 만든다.

    Failures/
    └─ 2026-08-10_021345_포켓몬고-배틀봇/
       ├─ failure.json                    ← 기계용(나중에 AI가 읽는다)
       ├─ 실패 분석 패키지 (사람용).html   ← 사람용
       ├─ screenshot.png                  ← 실패 당시 화면
       ├─ target_1.png                    ← 찾으려던 이미지
       └─ execution.log                   ← 실패 직전 실행 단계

**새 로깅 시스템이 아니다.** 실행 로그도 실패 요약도 그대로 두고, 이미 있는 것을
한 폴더에 모아 놓을 뿐이다. 진단 번들(backend/diagnostics.py)의 마스킹과 환경 정보
수집을 그대로 재사용한다 - 같은 값을 두 곳에서 다르게 만들지 않기 위해서다.

사람용 HTML은 **완전한 로컬 문서**다. 외부 CDN, 원격 폰트, 바깥 스크립트를 쓰지
않고 이미지도 상대 경로로 건다. 그래서 이 폴더를 통째로 다른 PC에 옮겨도 그대로
열린다.
"""

import base64
import html as _html
import io
import json
import os
import re
import shutil
import time
from datetime import datetime

from . import diagnostics
# 🌐 사람용 보고서의 글은 만들 때의 화면 언어로(backend/native_text.py, 2026-12-10). 사용자가 지은 이름(매크로·액션·
# 사이클)은 그대로 두고, 엔진이 만든 글(실패 이유·하려던 동작·실행 기록)은 옮긴다. failure.json은 언제나 한국어 그대로다.
from . import native_text
from .native_text import tr

# 보관 개수. 오래된 것부터 지운다. 실패는 몇 달에 걸쳐 쌓이는데 상한이 없으면
# 스크린샷 때문에 폴더가 조용히 수 GB가 된다.
MAX_PACKAGES = 20

REPORT_NAME = "실패 분석 패키지 (사람용).html"


def report_path(folder):
    """그 폴더의 사람용 보고서 경로. 이미 있으면 그 파일(만들 때 언어의 이름), 없으면 지금 화면 언어의 이름."""
    names = (REPORT_NAME, tr(REPORT_NAME))
    for name in names:
        if os.path.exists(os.path.join(folder, name)):
            return os.path.join(folder, name)
    return os.path.join(folder, names[1])

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_folder_part(text, fallback="매크로"):
    cleaned = _UNSAFE.sub("", str(text or "")).strip().strip(".")
    cleaned = re.sub(r"\s+", "-", cleaned)
    return cleaned[:60] or fallback


def _prune(root, keep=MAX_PACKAGES):
    """오래된 패키지를 지운다. **여기서 나는 오류는 절대 밖으로 내보내지 않는다.**

    예전에는 os.listdir만 감싸고 있었다. 그런데 정리 도중에 폴더 하나가 사라지면
    (탐색기에서 지웠거나 백신이 치웠거나) 정렬에 쓰는 getmtime이 OSError를 냈고,
    그것이 build의 바깥 except까지 올라가 **방금 다 만든 패키지를 실패로 보고**했다.
    실측: 세 파일이 다 만들어져 있는데 build()가 None을 돌려줬다 - 그러면 화면에
    [열기] 버튼이 안 붙어서 사용자는 그 패키지가 있는 줄도 모른다."""
    def _mtime(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0.0
    try:
        entries = [os.path.join(root, name) for name in os.listdir(root)]
        folders = sorted((p for p in entries if os.path.isdir(p)), key=_mtime)
        for path in folders[:max(0, len(folders) - keep)]:
            shutil.rmtree(path, ignore_errors=True)
    except Exception as exc:
        print(f"[Ornel] 오래된 실패 패키지를 정리하지 못했습니다: {type(exc).__name__}: {exc}")


def _free_folder(root, base):
    """아직 패키지가 들어 있지 않은 폴더 이름. 이름이 초 단위라 같은 초에 두 번
    실패하면 겹친다.

    예전에는 exist_ok=True로 그냥 들어가 **앞선 실패의 보고서를 덮어썼다.** 실측:
    같은 초에 두 번 부르니 폴더가 하나만 생기고, 첫 번째 실패의 내용은 사라진 채
    두 번째 것만 남았다 - 사용자는 첫 실패를 열었다고 믿고 다른 내용을 읽는다.
    (재시작 트리거가 걸린 매크로나, 본체와 AI 실행이 함께 실패할 때 실제로 겹친다.)"""
    candidate = os.path.join(root, base)
    if not os.path.exists(os.path.join(candidate, "failure.json")):
        return candidate
    for suffix in range(2, 100):
        candidate = os.path.join(root, f"{base}_{suffix}")
        if not os.path.exists(os.path.join(candidate, "failure.json")):
            return candidate
    return os.path.join(root, f"{base}_{int(time.time() * 1000) % 100000}")


def _relevant_log(execution_log, failed_at, before=25):
    """실패 직전 실행 단계. 전체 로그를 통째로 넣지 않는다 - 사람이 읽을 수도 없고,
    나중에 AI에게 넘길 때도 필요 없는 토큰만 쓴다."""
    items = [e for e in list(execution_log or [])
             if isinstance(e, dict) and e.get("time") is not None]
    upto = [e for e in items if e["time"] <= failed_at + 1.0]
    return (upto or items)[-before:]


def _environment(engine, data_dir):
    """분석에 쓸모 있는 최소 환경 정보. 진단 번들이 이미 모으는 것을 그대로 쓴다."""
    import build_info
    import macro_core

    info = {
        "source_revision": getattr(build_info, "SOURCE_REVISION", ""),
        "schema_version": getattr(macro_core, "SCHEMA_VERSION", None),
        "data_directory": diagnostics._sanitized_path(data_dir),
    }
    try:
        display = diagnostics._display_info()
        info.update(display)
        dpi = diagnostics._dpi_awareness()
        # 사람이 읽는 보고서다. 딕셔너리 원문을 그대로 두면 읽는 사람이 걸린다.
        info["dpi_awareness"] = (dpi.get("name") or dpi.get("level")
                                 if isinstance(dpi, dict) else dpi)
        # 좌표 문제는 해상도·모니터 배치에서 오는 경우가 많아서 한 줄로도 읽히게 둔다.
        screen = display.get("virtual_screen") or {}
        monitors = display.get("monitors") or []
        if screen:
            info["display_summary"] = (
                f"{screen.get('width')}×{screen.get('height')}"
                f" (모니터 {len(monitors)}개, 원점 {screen.get('left')},{screen.get('top')})")
    except Exception as exc:
        info["display_error"] = f"{type(exc).__name__}: {exc}"
    try:
        binding = getattr(engine, "_current_bound_hwnd", None)
        if binding:
            info["bound_window_rect"] = getattr(engine, "_current_bound_window_rect", None)
    except Exception:
        pass
    return info


# 사진에서 가릴 곳을 칠하는 함수(server가 넣는다). 실패 자료는 AI가 읽을 수 있다.
screenshot_masker = None


def _write_images(folder, engine):
    """실패 당시 화면과 찾으려던 이미지. 엔진이 탐색에 실제로 쓴 것을 그대로 쓴다."""
    written = {"screenshot": None, "targets": []}
    from backend.recording_media import preview_open
    shot = None if preview_open() else getattr(engine, "_failure_screenshot", None)
    if shot is not None:
        try:
            if screenshot_masker is not None:
                shot = screenshot_masker(shot)      # 못 가리면 예외 - 안 가린 사진을 남기지 않는다(재발 방지 전수 조사)
            shot.save(os.path.join(folder, "screenshot.png"), format="PNG")
            written["screenshot"] = "screenshot.png"
        except Exception as exc:
            print(f"[Ornel] 실패 화면 저장 실패: {type(exc).__name__}: {exc}")
    for index, encoded in enumerate(getattr(engine, "_failure_target_images", []) or [], 1):
        name = f"target_{index}.png"
        try:
            with open(os.path.join(folder, name), "wb") as handle:
                handle.write(base64.b64decode(encoded))
            written["targets"].append(name)
        except Exception as exc:
            print(f"[Ornel] 대상 이미지 저장 실패({name}): {type(exc).__name__}: {exc}")
    return written


def build(failure, *, engine, execution_log, data_dir, scrub=None):
    """실패 패키지를 만들고 {folder, report, failure_json}을 돌려준다. 실패하면 None.

    패키지를 못 만드는 것이 실행을 무너뜨리면 안 된다 - 실패했다는 사실 자체를
    알리는 게 보고서보다 중요하다. 그래서 여기서 나는 오류는 삼키고 로그만 남긴다.
    """
    try:
        root = os.path.join(data_dir, "Failures")
        os.makedirs(root, exist_ok=True)
        stamp = datetime.fromtimestamp(failure.get("at") or time.time())
        folder = _free_folder(root, "{}_{}".format(
            stamp.strftime("%Y-%m-%d_%H%M%S"),
            _safe_folder_part(failure.get("macro_name"))))
        os.makedirs(folder, exist_ok=True)

        images = _write_images(folder, engine)
        steps = _relevant_log(execution_log, failure.get("at") or time.time())

        # 사람용과 AI용이 **같은 원본**에서 나온다. 따로 만들면 둘이 어긋난다.
        payload = diagnostics._sanitize_value({
            "schema": 1,
            "failure": failure,
            "macro_summary": diagnostics._macro_summary(engine),
            "environment": _environment(engine, data_dir),
            "recent_steps": steps,
            "files": images,
        })
        # 자격증명 값이 실패 자료에 섞여 있으면 여기서 가린다. 실패 패키지는
        # 사람에게 보내지기도 하고 AI가 읽기도 하는 물건이라 특히 조심해야 한다.
        if scrub:
            payload = scrub(payload)
        with open(os.path.join(folder, "failure.json"), "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)

        # **payload에서 꺼내 쓴다.** 지역 변수 steps는 가리기를 거치지 않은 원본이다
        # (_sanitize_value도 scrub도 새 구조를 만들어 돌려주므로 원본은 그대로 남는다).
        # 그래서 예전에는 같은 폴더 안에서 failure.json과 사람용 보고서에는 ●●●●인
        # 값이 execution.log에만 평문으로 남았다 - 실측으로 확인했다. 실패 패키지는
        # 남에게 보내지기도 하고 AI가 읽기도 하는 물건이다.
        with open(os.path.join(folder, "execution.log"), "w", encoding="utf-8") as handle:
            for entry in payload.get("recent_steps") or []:
                when = datetime.fromtimestamp(entry["time"]).strftime("%H:%M:%S")
                repeat = f" (×{entry['count']})" if entry.get("count", 1) > 1 else ""
                handle.write("[{}] {}{}\n".format(when, entry.get("message", ""), repeat))

        report_file = report_path(folder)
        with open(report_file, "w", encoding="utf-8") as handle:
            handle.write(_render_report(payload))

        _prune(root)          # 여기서 나는 오류는 _prune이 안에서 삼킨다
        return {"folder": folder, "report": report_file,
                "failure_json": os.path.join(folder, "failure.json")}
    except Exception as exc:
        print(f"[Ornel] 실패 분석 패키지를 만들지 못했습니다: {type(exc).__name__}: {exc}")
        return None


# ── 사람용 보고서 ────────────────────────────────────────────────────────────
# JSON을 그대로 뿌리지 않는다. "어느 매크로가, 어느 액션에서, 무엇을 하려다,
# 왜" 실패했는지가 먼저 눈에 들어와야 하고, raw 로그와 예외는 뒤로 밀어둔다.

_STYLE = """
:root { color-scheme: light dark;
  --bg:#f6f6f7; --card:#fff; --ink:#1c1c1e; --muted:#6b6b70;
  --line:#e2e2e6; --bad:#d7263d; --accent:#0b6bcb; }
@media (prefers-color-scheme: dark) { :root {
  --bg:#151517; --card:#1e1e21; --ink:#f2f2f4; --muted:#a0a0a8;
  --line:#33333a; --bad:#ff6b7d; --accent:#6fb4ff; } }
* { box-sizing: border-box; }
body { margin:0; padding:32px 20px; background:var(--bg); color:var(--ink);
  font-family:"Segoe UI","Malgun Gothic",system-ui,sans-serif; line-height:1.6; }
main { max-width: 900px; margin: 0 auto; }
h1 { font-size:1.5rem; margin:0 0 4px; }
h2 { font-size:1.05rem; margin:28px 0 10px; }
.sub { color:var(--muted); margin:0 0 24px; font-size:.92rem; }
.card { background:var(--card); border:1px solid var(--line); border-radius:14px;
  padding:18px 20px; margin-bottom:16px; }
.headline { border-left:5px solid var(--bad); }
.headline .where { font-size:1.15rem; font-weight:700; }
.headline .why { margin:10px 0 0; font-size:1.02rem; }
dl { display:grid; grid-template-columns:max-content 1fr; gap:6px 18px; margin:0; }
dt { color:var(--muted); }
dd { margin:0; font-variant-numeric:tabular-nums; word-break:break-word; }
.shots { display:flex; gap:16px; flex-wrap:wrap; }
.shot { flex:1 1 260px; min-width:0; }
.shot img { width:100%; height:auto; border:1px solid var(--line); border-radius:10px;
  background:#fff; }
.shot .cap { color:var(--muted); font-size:.85rem; margin-top:6px; }
.target img { max-width:220px; width:auto; }
ol.steps { margin:0; padding-left:20px; }
ol.steps li { margin-bottom:4px; }
ol.steps .t { color:var(--muted); font-variant-numeric:tabular-nums; margin-right:8px; }
ol.steps li.last { color:var(--bad); font-weight:600; }
details { margin-top:8px; }
summary { cursor:pointer; color:var(--muted); }
pre { white-space:pre-wrap; word-break:break-all; font-size:.82rem; color:var(--muted);
  background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:12px;
  overflow-x:auto; }
footer { color:var(--muted); font-size:.82rem; margin-top:28px; }
.repair-item { border-left:4px solid var(--line); padding:10px 0 10px 14px; margin-bottom:12px; }
.repair-item.done { border-left-color:#2e9e5b; }
.repair-item.pending { border-left-color:var(--muted); }
.repair-head { display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; }
.repair-meaning { color:var(--muted); font-size:.86rem; }
.repair-item .cap { color:var(--muted); font-size:.84rem; margin:2px 0 8px; }
"""


def _e(value):
    return _html.escape(str(value if value is not None else ""))


def _dl(pairs):
    rows = "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>"
                   for k, v in pairs if v not in (None, "", []))
    return f"<dl>{rows}</dl>" if rows else ""


# 상태 그대로를 사람 말로. **적용되지 않은 것을 '해결됨'으로 적으면 안 된다** -
# 며칠 뒤에 이 보고서를 열었을 때 고쳐진 줄 알고 넘어가면 그게 제일 나쁘다.
_REPAIR_STATES = {
    "proposed": ("제안만 함", "아직 적용되지 않았습니다", "pending"),
    "rehearsed": ("리허설함", "확인만 했고 적용되지 않았습니다", "pending"),
    "applied": ("적용됨", "매크로가 실제로 변경됐습니다", "done"),
    "cancelled": ("취소됨", "사용자가 적용하지 않았습니다", "pending"),
    "reverted": ("되돌림", "적용했다가 이전 버전으로 복원했습니다", "pending"),
}


def _repairs_html(repairs):
    if not repairs:
        return ""
    applied = [r for r in repairs if r.get("state") == "applied"]
    headline = tr("이 실패는 AI 수정이 적용되었습니다."
                  if applied else "AI가 살펴봤지만 아직 적용된 수정은 없습니다.")
    rows = []
    for item in reversed(repairs):
        label, meaning, kind = _REPAIR_STATES.get(
            item.get("state", ""), (item.get("state", "?"), "", "pending"))
        label, meaning = tr(label), tr(meaning)
        when = datetime.fromtimestamp(item.get("at") or time.time()).strftime("%m-%d %H:%M")
        mode = tr("화면을 보며 수리" if item.get("mode") == "screen" else "저장된 자료로 분석")
        pairs = [(tr("수정한 곳"), item.get("target")), (tr("이유"), tr(item.get("reason"))),
                 (tr("지금"), item.get("before")), (tr("제안"), item.get("after")),
                 (tr("리허설"), tr("완료") if item.get("rehearsal") else None),
                 (tr("복원할 버전"), item.get("version_id"))]
        rows.append(
            f'<div class="repair-item {kind}">'
            f'<div class="repair-head"><b>{_e(label)}</b>'
            f'<span class="repair-meaning">{_e(meaning)}</span></div>'
            f'<div class="cap">{_e(when)} · {_e(item.get("agent") or "AI")} · {_e(mode)}</div>'
            f'{_dl(pairs)}</div>')
    return (f'<h2>{_e(tr("AI 수리 이력"))}</h2><div class="card">'
            f'<p style="margin-top:0;"><b>{_e(headline)}</b></p>' + "".join(rows) + '</div>')


def _render_report(payload):
    failure = payload.get("failure") or {}
    files = payload.get("files") or {}
    env = payload.get("environment") or {}
    steps = payload.get("recent_steps") or []
    raw_detail = failure.get("detail") or {}
    detail = dict(raw_detail) if isinstance(raw_detail, dict) else {"상세": str(raw_detail)}
    tech = detail.pop("기술 정보", None)
    # 진단 칸의 이름·값은 엔진이 만든 글이다(값에 이름이 끼어 있으면 그 이름은 그대로 남는다)
    detail = {tr(k): (tr(v) if isinstance(v, str) else v) for k, v in detail.items()}
    english = native_text.lang() != "ko"

    when = datetime.fromtimestamp(failure.get("at") or time.time())
    index = failure.get("action_index")
    where = (tr(f"액션 {index + 1}") + " · " if index is not None else "") + (
        failure.get("action_name") or tr("이름 없는 액션"))

    shots = []
    if files.get("screenshot"):
        shots.append(f'<div class="shot"><img src="{_e(files["screenshot"])}" alt="{_e(tr("실패 당시 화면"))}">'
                     f'<div class="cap">{_e(tr("실패 당시 화면"))}</div></div>')
    for name in files.get("targets") or []:
        shots.append(f'<div class="shot target"><img src="{_e(name)}" alt="{_e(tr("찾으려던 대상"))}">'
                     f'<div class="cap">{_e(tr("찾으려던 대상"))}</div></div>')

    step_items = []
    for i, entry in enumerate(steps):
        stamp = datetime.fromtimestamp(entry["time"]).strftime("%H:%M:%S")
        repeat = f" (×{entry['count']})" if entry.get("count", 1) > 1 else ""
        last = ' class="last"' if i == len(steps) - 1 else ""
        step_items.append(
            f'<li{last}><span class="t">{_e(stamp)}</span>{_e(tr(entry.get("message", "")))}{_e(repeat)}</li>')

    name = failure.get('macro_name')
    summary = payload.get('macro_summary') or {}
    elapsed = failure.get('elapsed_seconds')
    stamp_text = when.strftime('%Y-%m-%d %H:%M:%S' if english else '%Y년 %m월 %d일 %H:%M:%S')
    h = lambda text: _e(tr(text))      # noqa: E731 - 고정 글(제목·칸 이름)
    return f"""<!DOCTYPE html>
<html lang="{'en' if english else 'ko'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{h('실패 분석 패키지')} — {_e(name or tr('매크로'))}</title>
<style>{_STYLE}</style></head>
<body><main>
<h1>{_e(tr((name or '이름 없는 매크로') + ' 실행이 실패했습니다'))}</h1>
<p class="sub">{_e(stamp_text)}
 · {h('실행 주체')}: {_e(tr(failure.get('run_initiator') or '알 수 없음'))}
{' · ' + h('리허설') if failure.get('dry_run') else ''}</p>

<div class="card headline">
  <div class="where">{_e(where)}</div>
  {_dl([(tr('사이클'), failure.get('cycle_name')),
        (tr('하려던 동작'), tr(failure.get('what'))),
        (tr('시작 후'), tr(f"{elapsed:.1f}초") if isinstance(elapsed, (int, float)) else None),
        (tr('결과'), tr(failure.get('outcome')))])}
  <p class="why">{_e(tr(failure.get('why')))}</p>
</div>

{('<h2>' + h('진단') + '</h2><div class="card">' + _dl(detail.items()) + '</div>') if detail else ''}

{('<h2>' + h('실패 당시 화면과 대상') + '</h2><div class="card"><div class="shots">'
  + ''.join(shots) + '</div></div>') if shots else ''}

{_repairs_html(payload.get("repairs") or [])}

{('<h2>' + h('실패 직전에 실행한 액션') + '</h2><div class="card"><ol class="steps">'
  + ''.join(step_items) + '</ol></div>') if step_items else ''}

<h2>{h('환경')}</h2>
<div class="card">
  {_dl([(tr('RUNNIVE 빌드'), env.get('ornel_build')),
        (tr('소스 리비전'), env.get('source_revision')),
        (tr('화면'), tr(env.get('display_summary'))),
        (tr('DPI 인식'), tr(env.get('dpi_awareness'))),
        (tr('연결된 창 영역'), env.get('bound_window_rect')),
        (tr('매크로 구성'), tr(f"액션 {summary.get('action_count', 0)}개"
                             f" · 사이클 {summary.get('cycle_count', 0)}개"
                             f" · 조건 {summary.get('condition_count', 0)}개"))])}
  {('<details><summary>' + h('기술 정보') + '</summary><pre>' + _e(tech) + '</pre></details>') if tech else ''}
</div>

<footer>{h('이 보고서는 인터넷 없이 열립니다. 폴더 전체를 이동해도 그대로 볼 수 있습니다.')}
 {h('같은 폴더의 failure.json에 같은 내용이 JSON 형식으로 저장되어 있습니다.').replace('failure.json', '<code>failure.json</code>')}</footer>
</main></body></html>
"""
