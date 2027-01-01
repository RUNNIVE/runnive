# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 판단 기록과 '졸업' 제안 — 같은 자리에서 판단이 늘 같은 답이면, AI 없이 굳힐 수 있다고 알린다.

'AI와 함께 쓰는 매크로'의 한 줄: 처음엔 AI가 판단하고, 쓸수록 매크로가 맡는다. 판단이 실제로 갈리는지
기록을 보면 안다 - 열 번 모두 '예'였다면 그 판단은 매번 AI(또는 사람)를 부를 까닭이 없다.

무엇을 남기나(값 저장은 최소로):
  - 예/아니오: 답 그대로(라벨은 조건에 적힌 글자)
  - 고르기: 후보가 매크로에 글자 그대로 적혀 있을 때만 그 후보. `${후보}`처럼 실행 중 만든 후보면 지문만
  - 숫자·글자: 지문(해시)만 - '늘 같은 답인가'만 알 수 있다
  - 리허설 답은 가정이라 남기지 않는다(엔진이 거른다). 화면 그림은 남기지 않는다.
열쇠: (매크로 파일, 조건 이름, 질문 지문). 질문을 바꾸면 기록이 새로 시작된다.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional

import judgment

PER_KEY = 30            # 판단 자리 하나에 남기는 최근 답 수
MAX_KEYS = 300          # 판단 자리 수(오래 안 쓴 것부터 버린다)
WINDOW = 10             # 제안에 쓰는 최근 답 수
MIN_FOR_SUGGESTION = 5  # 이만큼 쌓여야 제안한다
# 모든 제안 끝에 붙인다(테스터 점검 L3). 판단할 대상이 실행마다 바뀌어도 같은 답이 몇 번 이어질 수 있다
# (연습 메모 7개 중 4개가 '환불 아님'이면 다섯 번 연속은 약 6%). 그때 굳히면 그 뒤로 판단 없이 같은 답 → 조용히 다른 결과.
CHANGING_TARGET_NOTE = (" 단, 판단하는 대상(메모·주문·화면 내용)이 실행마다 변경되면 우연히 같은 답이 이어진 것일 수 있으니 "
                        "고정하지 마세요.")


def value_hash(value: Any) -> str:
    return hashlib.sha256(" ".join(str(value).split()).encode("utf-8")).hexdigest()[:12]


def prompt_hash(prompt: Any) -> str:
    return hashlib.sha256(str(prompt or "").strip().encode("utf-8")).hexdigest()[:10]


def _key(macro: str, condition: str, prompt_sha: str) -> str:
    return "\x1f".join([macro or "", condition or "", prompt_sha or ""])


class JudgmentHistory:
    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "judgment_history.json")
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- 읽기·쓰기
    def _load(self) -> Dict[str, Any]:
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) and isinstance(data.get("keys"), dict) else {"keys": {}}
        except (OSError, ValueError):
            return {"keys": {}}

    def _save(self, data: Dict[str, Any]):
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix="_judgment_", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())    # 전원이 끊겨도 '이름은 새것, 속은 빈 파일'이 남지 않게
            os.replace(temp, self.path)
        except BaseException:
            try:
                os.remove(temp)
            except OSError:
                pass
            raise

    def record(self, rec: Dict[str, Any]):
        """엔진이 판단을 마칠 때 부른다(실제 실행만). 실패해도 실행을 막지 않게 부르는 쪽이 감싼다."""
        entry = {k: rec.get(k) for k in ("at", "executor", "kind", "label", "hash", "value") if rec.get(k) is not None}
        entry.setdefault("at", time.time())
        key = _key(str(rec.get("macro") or ""), str(rec.get("condition") or ""), str(rec.get("prompt_sha") or ""))
        with self._lock:
            data = self._load()
            keys = data["keys"]
            slot = keys.setdefault(key, {"macro": rec.get("macro") or "", "condition": rec.get("condition") or "",
                                         "prompt_sha": rec.get("prompt_sha") or "", "answers": []})
            slot["answers"] = (slot["answers"] + [entry])[-PER_KEY:]
            slot["last_at"] = entry["at"]
            if len(keys) > MAX_KEYS:
                for old in sorted(keys, key=lambda k: keys[k].get("last_at") or 0)[:len(keys) - MAX_KEYS]:
                    keys.pop(old, None)
            self._save(data)

    def clear(self, macro: str, condition: Optional[str] = None) -> int:
        with self._lock:
            data = self._load()
            gone = [k for k, v in data["keys"].items()
                    if v.get("macro") == (macro or "") and (condition is None or v.get("condition") == condition)]
            for k in gone:
                data["keys"].pop(k, None)
            if gone:
                self._save(data)
            return len(gone)

    def slots(self) -> List[Dict[str, Any]]:
        """모든 판단 자리(주간 일지가 센다). 값은 기록에 남긴 것뿐이다."""
        with self._lock:
            return [dict(v) for v in self._load()["keys"].values() if isinstance(v, dict)]

    # ---------------------------------------------------------------- 요약·제안
    def summaries(self, macro: str, conditions: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
        """지금 매크로의 AI 판단 조건마다 요약. 조건 자리(index) → {count, last_at, tally, same, suggestion}."""
        with self._lock:
            keys = self._load()["keys"]
        out: Dict[int, Dict[str, Any]] = {}
        for idx, cond in enumerate(conditions or []):
            if not isinstance(cond, dict) or cond.get("cond_type") != "agent":
                continue
            slot = keys.get(_key(macro or "", str(cond.get("name") or ""), prompt_hash(cond.get("agent_prompt"))))
            if not slot or not slot.get("answers"):
                continue
            out[idx] = summarize(slot["answers"], cond)
        return out


def _fits_now(answer: Dict[str, Any], cond: Dict[str, Any]) -> bool:
    """이 기록이 **지금** 판단의 답으로도 같은 뜻인가. 답 형식을 바꿨거나 답 이름의 순서를 바꾸면(예/아니오 → 아니오/예)
    옛 참/거짓이 반대 이름을 가리킨다 - 그 기록으로 고정하면 기록과 반대로 고정됐다."""
    output = cond.get("agent_output") or {}
    kind, label = output.get("type") or "boolean", answer.get("label")
    if (answer.get("kind") or "boolean") != kind:
        return False
    if kind == "boolean" and isinstance(answer.get("value"), bool):
        return label == judgment.answer_label({"type": "boolean"}, answer["value"], judgment.choices_of(cond))
    if kind == "choice" and label is not None:
        return label in (output.get("options") or [])
    return True


def summarize(answers: List[Dict[str, Any]], cond: Dict[str, Any]) -> Dict[str, Any]:
    recent = answers[-WINDOW:]
    kind = recent[-1].get("kind") or "boolean"
    tally: Dict[str, int] = {}
    for a in recent:
        label = a.get("label")
        if label is not None:
            tally[label] = tally.get(label, 0) + 1
    # '같은 답'은 라벨이 있으면 라벨, 없으면 지문으로 본다
    marks = [a.get("label") if a.get("label") is not None else a.get("hash") for a in recent]
    same = len(recent) >= MIN_FOR_SUGGESTION and len(set(marks)) == 1 and marks[0] is not None
    same = same and all(_fits_now(a, cond) for a in recent)
    executors: Dict[str, int] = {}
    for a in recent:
        if a.get("executor"):
            executors[a["executor"]] = executors.get(a["executor"], 0) + 1
    suggestion = None
    note = None
    fixable = None
    if same and "${" in str(cond.get("agent_prompt") or ""):
        # 묻는 대상이 실행마다 바뀌는 질문이다(`${상품}`이 품절인가?). 지금까지 답이 같았던 것은 우연일 수
        # 있어 '굳혀도 된다'고 하면 위험하다.
        note = "질문에 ${변수}가 포함되어 있어 확인하는 대상이 실행마다 달라질 수 있습니다 - 답이 같아도 고정을 권하지 않습니다."
        same_for_suggestion = False
    else:
        same_for_suggestion = same
    if same_for_suggestion:
        n = len(recent)
        label = recent[-1].get("label")
        if kind == "boolean" and isinstance(recent[-1].get("value"), bool):
            # 📌 굳히기(조건에 그 답을 적어 두기)로 바로 바꿀 수 있는 답. 값을 아는 것만 - 지문만 남긴 답은 못 굳힌다.
            fixable = {"value": recent[-1]["value"], "label": label}
        elif kind == "choice" and label is not None:
            options = (cond.get("agent_output") or {}).get("options") or []
            if label in options and "${" not in label:
                fixable = {"value": label, "label": label}
        if kind == "boolean":
            if recent[-1].get("value") is True:
                suggestion = (f"최근 {n}번 모두 '{label}'였습니다. 항상 같다면 이 판단 없이 진행해도 됩니다 - 실행 순서에서 제외하거나, "
                              "화면에서 확인할 수 있는 것이면 이미지·텍스트 조건으로 변경하면 AI에게 요청하지 않습니다.")
            else:
                suggestion = (f"최근 {n}번 모두 '{label}'였습니다. 이 판단 뒤의 동작이 항상 건너뛰어지고 있습니다 - "
                              "필요 없는 판단인지, 질문이 맞는지 확인해 보세요.")
        elif kind == "choice" and label is not None:
            into = ((cond.get("agent_output") or {}).get("into")) or "답 변수"
            suggestion = (f"최근 {n}번 모두 '{label}'을(를) 선택했습니다. 항상 같다면 이 판단 대신 변수 {into}에 그 값을 "
                          "입력하는 액션으로 변경하면 AI에게 요청하지 않습니다.")
        else:
            suggestion = (f"최근 {n}번 모두 같은 답이었습니다. 항상 같다면 이 판단 대신 고정값을 입력하는 액션으로 변경하면 "
                          "AI에게 질문하지 않습니다.")
    if suggestion:
        suggestion += CHANGING_TARGET_NOTE
    return {"count": len(answers), "recent": len(recent), "last_at": answers[-1].get("at"), "kind": kind,
            "tally": tally, "same": same, "executors": executors, "suggestion": suggestion, "note": note,
            "fixable": fixable}
