# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📱 밖에서 답하기 - 사람에게 묻는 판단 질문을 텔레그램 봇 버튼으로도 답한다(backend/judgment_desk.py).

앱 질문 창에 뜨는 질문(AI 판단 단계의 '사람', 실패하면 물어보기)을 원격 알림에 설정한 텔레그램 채팅에도
보내고, 그 채팅에서 누른 버튼을 앱 질문 창의 답과 똑같이 넘긴다. 엔진은 받은 답을 한 번 더 검사한다.

지키는 것
---------
- **켜야 한다.** 알림 설정의 Telegram에서 '질문에 버튼으로 답하기'를 켠 경우만 보내고 받는다.
- **들어오는 문을 열지 않는다.** Ornel이 텔레그램 서버에 새로 누른 버튼이 있나 물어본다(getUpdates).
  PC에 포트를 열지 않으므로 공유기·방화벽·스토어판 제한과 상관없다.
- **정해 둔 채팅에서 누른 버튼만** 받는다. 버튼마다 질문별 무작위 표를 붙여, 지난 질문·다른 질문의 버튼이
  지금 질문의 답이 되지 않는다.
- **승인은 보내지 않는다.** 실행 허락·녹화·수정안 같은 승인은 앱에서만 한다. 보내는 것은 판단 질문뿐이고,
  명령 실행·로그인 실패의 '다시 시도'는 버튼에서 뺀다(되돌릴 수 없는 일을 다시 하거나, 로그인은 PC 앞에서 할 일).
- 숫자·글자 답은 버튼으로 받을 수 없어 '앱에서 답하세요'만 알린다.
- 앱에서 먼저 답하거나 실행이 멈추면 텔레그램 메시지의 버튼을 거둔다.
- **밖에서는 멈추기만 한다**(4차 점검 B3). 실행 중에 보내는 알림·질문에 '⏹ 실행 정지' 버튼 하나를 붙이고, 누르면 F10과
  같은 길로 멈춘다. 버튼마다 그 실행에만 맞는 무작위 표 - 실행이 끝나거나 다른 실행이 시작되면 지난 버튼은 아무것도 못 한다.
  시작·재개·승인은 밖에서 할 수 없다.

Discord는 웹훅이 버튼 답을 받을 수 없어(봇 서버가 따로 있어야 한다) 알림만 보낸다.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

# 🌐 텔레그램으로 나가는 RUNNIVE의 글은 화면 언어로(backend/native_text.py). 사용자가 쓴 질문·후보·조건 이름은 그대로.
from .native_text import tr
from .notifier import _NO_PHOTO_NOTE, _PHOTO_UNSURE_NOTE, _TELEGRAM_CAPTION_LIMIT, fit_text, text_units

MAX_BUTTONS = 12
POLL_SECONDS = 10          # 텔레그램 긴 대기. 짧을수록 '앱에서 답함'을 빨리 거두고 새 질문을 빨리 보낸다.
IDLE_SECONDS = 30          # 기다리는 질문이 없을 때 쉬는 시간(질문이 생기면 바로 깬다)
CANNOT = "x"
STOP_PREFIX = "os"         # '⏹ 실행 정지' 버튼(callback_data "os:<표>")
MAX_STOP_TOKENS = 50


class RemoteError(Exception):
    unanswered = False      # True: 답을 못 받았을 뿐 이미 도착했을 수 있다(시간 초과·끊김)


def _telegram_call(token: str, method: str, params: Optional[Dict[str, Any]] = None,
                   files: Optional[Dict[str, Any]] = None, timeout: float = 15.0) -> Any:
    import requests
    from .notifier import _scrub
    try:
        resp = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=params or {},
                             files=files, timeout=timeout)
        body = resp.json() if resp.content else {}
    except Exception as exc:
        error = RemoteError(_scrub(str(exc), token))
        error.unanswered = True
        raise error from exc
    if not isinstance(body, dict) or not body.get("ok"):
        raise RemoteError(str((body or {}).get("description") or f"HTTP {resp.status_code}"))
    return body.get("result")


def answer_options(pending: Dict[str, Any]) -> Tuple[List[Tuple[Any, str]], List[str]]:
    """버튼으로 받을 수 있는 답 [(값, 글자)]과 PC 앞에서만 고를 수 있어 뺀 후보. 버튼으로 못 받으면 빈 목록."""
    output = pending.get("output") or {"type": "boolean"}
    kind = output.get("type", "boolean")
    excluded = [str(x) for x in pending.get("remote_exclude") or []]
    if kind == "boolean":
        choices = list(pending.get("choices") or [tr("예"), tr("아니오")])
        return [(True, str(choices[0])), (False, str(choices[-1]))], []
    if kind == "choice":
        options = [str(o) for o in output.get("options") or []]
        kept = [(o, o) for o in options if o not in excluded]
        if not 0 < len(kept) <= MAX_BUTTONS:
            return [], [o for o in options if o in excluded]
        return kept, [o for o in options if o in excluded]
    return [], []


class TelegramAnswerer:
    def __init__(self, desk, config_getter: Callable[[], Dict[str, Any]], *,
                 call: Optional[Callable[..., Any]] = None,
                 capture: Optional[Callable[[Optional[List[int]]], Optional[bytes]]] = None,
                 scrub: Optional[Callable[[Any], Any]] = None,
                 log: Optional[Callable[[str], None]] = None,
                 run_key: Optional[Callable[[], Optional[str]]] = None,
                 stop_run: Optional[Callable[[], Any]] = None):
        self.desk = desk
        self.config_getter = config_getter
        self.call = call or _telegram_call
        # 사진은 가리기를 거치는 찍기를 넘겨받아야만 간다(server._telegram_capture). 없으면 글만.
        self.capture = capture or (lambda _region: None)
        self.scrub = scrub or (lambda value: value)
        self.log = log
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._sent: Dict[str, Dict[str, Any]] = {}       # request_id -> {token, message_id, options}
        self._offset: Optional[int] = None
        self._thread: Optional[threading.Thread] = None
        self._last_error = ""
        # ⏹ 원격 정지: run_key()는 지금 도는 실행의 이름표(없으면 None), stop_run()은 F10과 같은 정지.
        self.run_key = run_key
        self.stop_run = stop_run
        self._stop_tokens: Dict[str, str] = {}             # 표 -> 그 버튼을 붙인 실행의 이름표
        self._stop_lock = threading.Lock()

    # ---------------------------------------------------------------- 설정
    def config(self) -> Optional[Dict[str, Any]]:
        """켜져 있으면 {token, chat_id, screenshot}, 아니면 None."""
        try:
            cfg = self.config_getter() or {}
        except Exception:
            return None
        tg = cfg.get("telegram") or {}
        token, chat = str(tg.get("bot_token") or "").strip(), str(tg.get("chat_id") or "").strip()
        if not (tg.get("enabled") and tg.get("answer_questions") and token and chat):
            return None
        if chat.startswith("-"):
            # 단체방(chat id가 음수)은 방 안 누구나 버튼을 누를 수 있다 - 밖에서 답하기는 1:1 대화에서만.
            return None
        return {"token": token, "chat_id": chat, "screenshot": cfg.get("include_screenshot", True) is not False}

    # ---------------------------------------------------------------- 뒤에서 돌기
    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True, name="ornel-remote-answer")
            self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def poke(self):
        """질문이 생기거나 끝났다(판단 창구의 on_change) - 바로 한 번 돈다."""
        self._wake.set()

    # ---------------------------------------------------------------- ⏹ 원격 정지
    def _current_run(self) -> Optional[str]:
        if self.run_key is None or self.stop_run is None:
            return None
        try:
            return self.run_key() or None
        except Exception:
            return None

    def _stop_button(self) -> Optional[Dict[str, Any]]:
        """지금 도는 실행에만 맞는 '⏹ 실행 정지' 버튼 한 줄. 켜져 있지 않거나 도는 실행이 없으면 None."""
        key = self._current_run()
        if not key or self.config() is None:
            return None
        token = secrets.token_urlsafe(9)
        with self._stop_lock:
            self._stop_tokens = {t: k for t, k in self._stop_tokens.items() if k == key}   # 지난 실행의 표는 버린다
            while len(self._stop_tokens) >= MAX_STOP_TOKENS:
                self._stop_tokens.pop(next(iter(self._stop_tokens)))
            self._stop_tokens[token] = key
        self.poke()                     # 버튼을 받으려면 텔레그램에 물어야 한다
        return {"text": tr("⏹ 실행 정지"), "callback_data": f"{STOP_PREFIX}:{token}"}

    def stop_button_markup(self) -> Optional[str]:
        """실행 알림에 붙일 reply_markup(JSON 글). 붙일 수 없으면 None."""
        button = self._stop_button()
        if button is None:
            return None
        return json.dumps({"inline_keyboard": [[button]]}, ensure_ascii=False)

    def _stop_buttons_live(self) -> bool:
        key = self._current_run()
        with self._stop_lock:
            if not key:
                self._stop_tokens.clear()
                return False
            return any(k == key for k in self._stop_tokens.values())

    def _handle_stop(self, cfg: Dict[str, Any], query: Dict[str, Any], token: str, reply):
        with self._stop_lock:
            key = next((k for t, k in self._stop_tokens.items()
                        if secrets.compare_digest(t.encode("utf-8"), token.encode("utf-8"))), None)
        current = self._current_run()
        if key is None or key != current:
            reply("이미 끝난 실행입니다. 지금 진행 중인 실행의 알림에 있는 버튼을 누르세요.")
            return
        try:
            self.stop_run()
        except Exception as exc:
            reply(f"정지하지 못했습니다: {exc}")
            return
        with self._stop_lock:
            self._stop_tokens = {t: k for t, k in self._stop_tokens.items() if k != key}
        reply("정지를 요청했습니다.")
        message = query.get("message") or {}
        from . import outbound_log      # 📤 밖으로 보낸 기록 - 짧은 확인 글도 남긴다(2026-11-23 자리 조사에서 빠져 있었다)
        try:
            self.call(cfg["token"], "sendMessage", {"chat_id": cfg["chat_id"], "text": tr("⏹ 텔레그램에서 실행을 정지했습니다."),
                                                    "reply_to_message_id": message.get("message_id")})
            outbound_log.record("Telegram", "원격 정지 확인", ok=True)
        except RemoteError:
            outbound_log.record("Telegram", "원격 정지 확인", ok=False)
        if self.log:
            try:
                self.log("⏹ 텔레그램에서 실행을 정지했습니다(원격 정지).")
            except Exception:
                pass

    def _loop(self):
        while not self._stop.is_set():
            try:
                busy = self.step()
            except Exception as exc:     # 한 번의 실패가 뒤의 질문을 못 보내게 하지 않는다
                self._report(f"📱 밖에서 답하기 오류: {exc}")
                busy = False
                self._stop.wait(5)
            if not busy:
                self._wake.wait(IDLE_SECONDS)
                self._wake.clear()

    def _report(self, message: str):
        if message == self._last_error:
            return                      # 같은 실패를 되풀이해 알리지 않는다
        self._last_error = message
        if self.log:
            try:
                try:
                    message = self.scrub(message)
                except Exception:
                    pass                # 보안 키 보관함을 못 읽었다는 안내 자신 - 화면으로만 간다(log가 한 번 더 가린다)
                self.log(str(message))
            except Exception:
                pass

    # ---------------------------------------------------------------- 한 바퀴
    def step(self) -> bool:
        """새 질문을 보내고, 끝난 질문의 버튼을 거두고, 누른 버튼을 받는다. 보낸 질문이 남아 있으면 True."""
        cfg = self.config()
        if cfg is None:
            self._sent.clear()          # 껐다 - 더 받지 않는다(남은 버튼을 눌러도 표가 없어 답이 되지 않는다)
            return False
        for rid in [r for r in self._sent if not self.desk.is_pending(r)]:
            self._close(cfg, rid, "이 질문은 끝났습니다(앱에서 답했거나 실행이 정지했습니다).")
        pending = self.desk.pending()
        if pending and pending["request_id"] not in self._sent:
            self._send(cfg, pending)
        if (not any(item.get("token") and (item.get("message_id") or item.get("arrived")) for item in self._sent.values())
                and not self._stop_buttons_live()):
            return False                # 받을 버튼이 없다 - 질문이 끝나거나 정지 버튼을 붙이면 깨운다
        self._poll(cfg)
        return True

    def _send(self, cfg: Dict[str, Any], pending: Dict[str, Any]):
        rid = pending["request_id"]
        unsent = {"token": None, "message_id": None, "options": []}             # 같은 질문을 되풀이해 보내지 않는다
        try:
            self._clean("")             # 가릴 수 없으면 아무것도 보내지 않는다
        except RemoteError as exc:
            self._report(f"📱 텔레그램으로 질문을 전송하지 못했습니다: {exc}")
            self._sent[rid] = unsent
            return
        options, excluded = answer_options(pending)
        options = self._shown_options(options)
        token = secrets.token_urlsafe(9)
        keyboard = []
        if options:
            keyboard = [[{"text": label, "callback_data": f"oa:{token}:{i}"}] for i, (_v, label) in enumerate(options)]
            keyboard.append([{"text": tr("모르겠음 (판단 못 함)"), "callback_data": f"oa:{token}:{CANNOT}"}])
            tail = "아래 버튼으로 답하세요."
        stop_button = self._stop_button()
        if stop_button is not None:
            keyboard.append([stop_button])
        if not options:
            tail = "이 질문은 버튼으로 답할 수 없습니다(숫자·텍스트 답이거나 후보가 많음). RUNNIVE 앱에서 답하세요."
        if excluded:
            tail += f" ('{', '.join(excluded)}'은(는) PC 앞에서만 선택할 수 있습니다.)"
        title = pending.get("condition_name") or tr("판단")
        # 머리·끝 안내만 옮긴다 - 가운데 질문은 사용자가 쓴 글이다. 가린 뒤에 줄인다(줄인 글에서는 키의 앞부분만 남아 안 걸린다).
        head, tail = self._clean(tr("❓ RUNNIVE의 질문 — " + title)), self._clean(tr(tail))
        question = self._clean(pending.get("prompt") or "")
        params: Dict[str, Any] = {"chat_id": cfg["chat_id"]}
        if keyboard:
            params["reply_markup"] = json.dumps({"inline_keyboard": keyboard}, ensure_ascii=False)
        import judgment
        png = self.capture(judgment.photo_target(pending)) if cfg["screenshot"] else None
        text = f"{head}\n{question}\n\n{tail}"
        arrived = False                 # 답을 못 받은 메시지가 대화창에 있을 수 있다 - 그 버튼은 번호 없이 표로만 확인한다
        try:
            result = None
            if png:
                # 사진 설명 칸에는 1,024자만 들어간다. 더 길면 사진을 먼저 보내고, 질문과 버튼은 글로 따로 보낸다.
                fits = text_units(text) <= _TELEGRAM_CAPTION_LIMIT
                try:
                    result = self._send_photo(cfg, dict(params, caption=text) if fits else {"chat_id": cfg["chat_id"]},
                                              png, pending)
                except RemoteError as exc:
                    arrived = exc.unanswered
                    self._report((f"📱 텔레그램으로 사진이 도착했는지 확인하지 못해 질문을 텍스트로 다시 전송합니다: {exc}" if arrived else
                                  f"📱 텔레그램으로 사진을 전송하지 못해 질문만 전송합니다: {exc}"))
                    fits, tail = False, f"{tail}\n{tr(_PHOTO_UNSURE_NOTE if arrived else _NO_PHOTO_NOTE)}"
                if not fits:
                    result = None
            if result is None:
                room = text_units(f"{head}\n\n\n{tail}")
                result = self._send_text(cfg, dict(params, text=f"{head}\n{fit_text(question, 4096 - room)}\n\n{tail}"))
        except RemoteError as exc:
            self._report(f"📱 텔레그램으로 질문을 전송하지 못했습니다: {exc}")
            self._sent[rid] = (dict(unsent, token=token, options=options, arrived=True)
                               if options and (arrived or exc.unanswered) else unsent)
            return
        self._last_error = ""
        self._sent[rid] = {"token": token if options else None, "message_id": (result or {}).get("message_id"),
                           "options": options, "arrived": arrived}

    def _clean(self, text: Any) -> str:
        """텔레그램으로 나가는 글의 마지막 관문: 보안 키와 비밀 입력 값을 가린다. 가릴 수 없으면 RemoteError - 보내지 않는다."""
        try:
            return str(self.scrub(str(text)))
        except Exception as exc:
            raise RemoteError(str(exc)) from exc

    def _shown_options(self, options: List[Tuple[Any, str]]) -> List[Tuple[Any, str]]:
        """버튼에 적을 글자. 보안 키를 가리거나 60자로 줄여 서로 같아지면 번호를 붙인다(값은 그대로)."""
        labels = [self._clean(label)[:60] for _value, label in options]
        if len(set(labels)) != len(labels):
            labels = [f"{i}. {label}"[:60] for i, label in enumerate(labels, 1)]
        return [(value, label) for (value, _label), label in zip(options, labels)]

    # 답이 없거나 거절돼도 이미 나갔을 수 있다 - 실패로라도 📤 밖으로 보낸 기록에 남긴다(4차 점검 A7, 내용 없이).
    def _send_photo(self, cfg: Dict[str, Any], params: Dict[str, Any], png: bytes, pending: Dict[str, Any]) -> Any:
        from . import outbound_log
        import judgment

        def note(ok):
            outbound_log.record("Telegram", "판단 질문", photo=judgment.photo_label(pending), size=len(png), ok=ok)
        try:
            result = self.call(cfg["token"], "sendPhoto", params, files={"photo": ("ornel.png", png, "image/png")})
        except RemoteError:
            note(False)
            raise
        note(True)
        return result or {}

    def _send_text(self, cfg: Dict[str, Any], params: Dict[str, Any]) -> Any:
        from . import outbound_log
        try:
            result = self.call(cfg["token"], "sendMessage", params)
        except RemoteError:
            outbound_log.record("Telegram", "판단 질문", ok=False)
            raise
        outbound_log.record("Telegram", "판단 질문", ok=True)
        return result or {}

    def _close(self, cfg: Dict[str, Any], rid: str, note: str):
        item = self._sent.pop(rid, None)
        if not item or not item.get("message_id"):
            return
        try:
            if item.get("token"):
                self.call(cfg["token"], "editMessageReplyMarkup",
                          {"chat_id": cfg["chat_id"], "message_id": item["message_id"],
                           "reply_markup": json.dumps({"inline_keyboard": []})})
        except RemoteError:
            return                      # 버튼이 남아도 표가 사라져 답이 되지 않는다
        try:
            text = self._clean(tr(note))
        except RemoteError:
            return
        from . import outbound_log      # 📤 밖으로 보낸 기록 - 질문이 끝났다는 짧은 글도 남긴다
        try:
            self.call(cfg["token"], "sendMessage", {"chat_id": cfg["chat_id"], "text": text,
                                                    "reply_to_message_id": item["message_id"]})
            outbound_log.record("Telegram", "판단 질문 닫힘", ok=True)
        except RemoteError:
            outbound_log.record("Telegram", "판단 질문 닫힘", ok=False)

    def _poll(self, cfg: Dict[str, Any]):
        params: Dict[str, Any] = {"timeout": POLL_SECONDS, "allowed_updates": json.dumps(["callback_query"])}
        if self._offset is not None:
            params["offset"] = self._offset
        try:
            updates = self.call(cfg["token"], "getUpdates", params, timeout=POLL_SECONDS + 10) or []
        except RemoteError as exc:
            hint = " (이 봇에 웹훅이 설정돼 있거나 다른 프로그램이 같은 봇으로 받고 있으면 사용할 수 없습니다)" \
                if "onflict" in str(exc) else ""
            self._report(f"📱 텔레그램 답을 받지 못했습니다: {exc}{hint}")
            self._stop.wait(5)
            return
        for update in updates:
            if isinstance(update.get("update_id"), int):
                self._offset = update["update_id"] + 1
            query = update.get("callback_query")
            if isinstance(query, dict):
                self._handle(cfg, query)

    def _handle(self, cfg: Dict[str, Any], query: Dict[str, Any]):
        from .judgment_desk import JudgmentDeskError
        message = query.get("message") or {}
        chat = str((message.get("chat") or {}).get("id") or "")

        def reply(text):
            try:
                self.call(cfg["token"], "answerCallbackQuery", {"callback_query_id": query.get("id"),
                                                                 "text": self._clean(tr(text))})
            except RemoteError:
                pass

        presser = str((query.get("from") or {}).get("id") or "")
        if chat != cfg["chat_id"] or presser != cfg["chat_id"]:
            # 1:1 대화에서는 그 사람의 id가 chat id와 같다. 다른 사람(전달받은 메시지 등)의 버튼은 받지 않는다.
            reply("이 채팅에서 누른 버튼은 받지 않습니다.")
            return
        parts = str(query.get("data") or "").split(":")
        if len(parts) == 2 and parts[0] == STOP_PREFIX:
            self._handle_stop(cfg, query, parts[1], reply)
            return
        found = None
        if len(parts) == 3 and parts[0] == "oa":
            found = next((rid for rid, item in self._sent.items()
                          if item.get("token")
                          and secrets.compare_digest(item["token"].encode("utf-8"), parts[1].encode("utf-8"))
                          and (item.get("arrived") or item.get("message_id") == message.get("message_id"))), None)
        if found is None:
            reply("이미 끝난 질문입니다.")
            return
        item = self._sent[found]
        try:
            if parts[2] == CANNOT:
                self.desk.answer(found, cannot_decide=True, message="텔레그램에서 '판단 못 함'을 선택했습니다")
                label = "판단 못 함"
            else:
                value, label = item["options"][int(parts[2])]
                self.desk.answer(found, value=value, message="텔레그램에서 답했습니다")
        except (ValueError, IndexError):
            reply("알 수 없는 버튼입니다.")
            return
        except JudgmentDeskError as exc:
            reply(exc.message)
            self._close(cfg, found, f"답을 전달하지 못했습니다: {exc.message}")
            return
        reply("답을 전송했습니다.")
        self._close(cfg, found, f"✅ '{label}'(으)로 답했습니다.")
        if self.log:
            try:
                self.log(f"📱 텔레그램에서 '{label}'(으)로 답했습니다.")
            except Exception:
                pass
