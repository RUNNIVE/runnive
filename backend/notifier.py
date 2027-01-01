# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""원격 알림 발신 (Discord 웹훅 / Telegram 봇).

발신 전용이다. 이 모듈은 어떤 인바운드 명령 채널도 열지 않는다 - 원격에서 매크로를
정지시키거나 PC를 끄는 기능은 오발동 위험 때문에 의도적으로 범위에서 뺐다.

자격 증명(웹훅 URL / 봇 토큰)은 이 모듈이 보관하지 않고 항상 인자로 받는다. 저장/로드는
backend/server.py의 notify_config.json 헬퍼가 전담하고 MacroEngine은 이 값을 애초에 속성으로
들고 있지 않으므로, 매크로 저장 파일(save_to_file)이나 스크립트 익스포트에 자격 증명이 섞여
들어가는 일이 "빼먹지 않도록 조심해서"가 아니라 구조적으로 불가능하다.
"""
import io
import json
import re
import threading

class _LazyRequests:
    """requests는 실제로 알림을 보낼 때 불러온다(4차 점검 G6 - 시작 때 1.2초). 시험이 `notifier.requests.post`를
    바꿔 끼울 수 있게 모듈처럼 보이는 얇은 껍데기다."""

    def __getattr__(self, name):
        import requests as _requests
        return getattr(_requests, name)


requests = _LazyRequests()
from PIL import ImageGrab

from . import native_text, outbound_log, recording_media

# 알림에는 사용자 화면 전체가 첨부된다. 엉뚱한 호스트로 나가면 그 자체가 사고이므로 Discord
# URL은 저장할 때(backend/server.py)와 보낼 때 양쪽에서 형태를 확인한다. Telegram은 URL을
# 토큰으로부터 우리가 직접 조립하므로 이런 리다이렉트 위험이 없다.
DISCORD_WEBHOOK_RE = re.compile(
    r"^https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+/?$"
)

_HTTP_TIMEOUT = 15  # 스크린샷 업로드까지 감안한 값
_DISCORD_CONTENT_LIMIT = 2000
_TELEGRAM_CAPTION_LIMIT = 1024  # sendPhoto의 caption 상한 (sendMessage의 text는 4096)
_TELEGRAM_TEXT_LIMIT = 4096
# 메신저로 보내는 사진의 크기(가린 **뒤에** 줄인다). 4K 화면 PNG는 10MB를 넘기도 하고 텔레그램은 너무 길쭉한 사진을 안 받아,
# 사진 하나 때문에 알림 글까지 안 갔다. 받는 쪽 한도를 실제 서비스로 재지는 못해 넉넉히 작게 잡았다.
PHOTO_MAX_SIDE = 2560
PHOTO_MAX_BYTES = 8_000_000
PHOTO_MAX_RATIO = 10
_NO_PHOTO_NOTE = "(사진은 전송하지 못했습니다)"
_PHOTO_UNSURE_NOTE = "(사진이 도착했는지 확인하지 못했습니다)"     # 답을 못 받았다 - 이미 도착했을 수 있다
# 주소·권한이 틀렸거나 너무 자주 보낸 거절은 글만 보내도 똑같이 거절된다 - 다시 보내지 않는다.
_TEXT_RETRY_USELESS = (401, 403, 404, 429)


def text_units(text):
    """텔레그램이 세는 글자 수(UTF-16 단위 - 그림 글자는 2)."""
    return len(str(text).encode("utf-16-le", "surrogatepass")) // 2


def fit_text(text, limit=_TELEGRAM_TEXT_LIMIT):
    """한도를 넘는 글은 앞부분만 남기고, 잘렸다는 것과 얼마나 잘렸는지를 적는다."""
    text = str(text or "")
    if text_units(text) <= limit:
        return text
    raw = text.encode("utf-16-le", "surrogatepass")[:2 * max(0, limit - 60)]
    kept = raw.decode("utf-16-le", "ignore")
    return kept + "\n" + native_text.tr(f"…(전체 {len(text)}자 중 앞 {len(kept)}자)")


def messenger_png(image):
    """메신저가 받을 수 있는 크기의 PNG. 이미 가린 사진만 넘긴다 - 너무 길쭉하면 검은 여백을 붙인다(화면을 더 넣지 않는다)."""
    from PIL import Image
    image = image.convert("RGB")
    image.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
    width, height = image.size
    wanted = (max(width, -(-height // PHOTO_MAX_RATIO)), max(height, -(-width // PHOTO_MAX_RATIO)))
    if wanted != image.size:
        canvas = Image.new("RGB", wanted, "black")
        canvas.paste(image, ((wanted[0] - width) // 2, (wanted[1] - height) // 2))
        image = canvas
    while True:
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        if len(buf.getvalue()) <= PHOTO_MAX_BYTES or max(image.size) <= 400:
            return buf.getvalue()
        image = image.resize((max(1, image.width * 3 // 4), max(1, image.height * 3 // 4)))

# 동시에 날아가는 전송 수 상한. "항상" 모드 트리거는 조건이 감지되어 있는 동안 매 폴링마다
# 알림을 요청할 수 있는데(그 트리거 모드의 기존 반복 동작 그대로다), 그때마다 스레드를 새로
# 띄우면 초당 수십 번의 전체화면 PNG 인코딩이 겹쳐 기기가 멈춘다. 정상적인 알림 빈도는 이
# 상한에 닿지 않는다.
_MAX_INFLIGHT = 3
_inflight_lock = threading.Lock()
_inflight = 0


def _secret_forms(*values):
    """비밀 하나가 예외 문자열에 나타날 수 있는 여러 모양을 모은다.

    **전체 URL만 지우면 안 걸린다.** requests의 연결 오류는 host와 path를 **나눠서**
    적는다:

        HTTPSConnectionPool(host='discord.com', port=443): Max retries exceeded
        with url: /api/webhooks/123456789/<웹훅토큰> (Caused by SSLError(...))

    그래서 `str.replace(전체_URL, "***")`는 하나도 못 지운다. 실측(고치기 전):
    Discord 전송이 실패하면 웹훅 토큰이 그대로 오류 문구에 남았고, 그 문구는
    화면과 로그로 갔다. 웹훅 URL은 그 자체가 비밀이라 - 아는 사람은 누구나 그
    채널에 글을 쓸 수 있다 - 노출되면 URL을 새로 발급받아야 한다.

    Telegram은 토큰을 URL 경로에 그대로 담아서 **맨 토큰 문자열**로도 걸렸다.
    운이 좋았던 것이지 규칙이 달라서가 아니라, 두 채널 모두 같은 그물을 쓴다.
    """
    forms = set()
    for value in values:
        value = str(value or "").strip()
        if not value:
            continue
        forms.add(value)
        if "://" in value:
            # URL에서 **끌어낸** 조각에는 길이 하한을 둔다. 짧은 조각은 비밀이 아니면서
            # 멀쩡한 문구에 흔히 나오기 때문이다 - 웹훅이 "https://x.io/api"이면 경로가
            # "/api"인데, 그것을 가리기 시작하면 "에러: /api/v1 호출 실패" 같은 문구가
            # "에러: ***/v1 호출 실패"가 되어 읽을 수 없게 된다.
            # (backend/credentials.py의 scrub도 같은 이유로 6자 미만은 안 가린다.)
            # 진짜 Discord 웹훅 경로는 90자 안팎, 토큰 조각은 68자라 넉넉히 걸린다.
            # 사용자가 설정한 **전체 URL**은 길이와 무관하게 위에서 이미 가린다.
            rest = value.split("://", 1)[1]
            if "/" in rest:
                path = "/" + rest.split("/", 1)[1]
                if len(path.rstrip("/")) >= 16:
                    forms.add(path)
            tail = value.rstrip("/").rsplit("/", 1)[-1]
            if len(tail) >= 8:                                   # 마지막 조각(대개 토큰)
                forms.add(tail)
    # 긴 것부터 지운다. 짧은 조각을 먼저 지우면 그것을 품고 있던 긴 문자열이
    # 더 이상 안 걸려서 나머지가 그대로 남는다.
    return sorted(forms, key=len, reverse=True)


def _scrub(text, *secrets):
    """requests의 연결 오류 문자열에는 요청 URL이 통째로 들어간다. Telegram은 토큰을 URL 경로에
    담고 Discord는 웹훅 URL 자체가 비밀이므로, 예외 메시지를 그대로 UI/로그에 흘리면 자격
    증명이 노출된다. URL이 쪼개져 나오는 경우까지 잡으려면 _secret_forms를 거쳐야 한다."""
    text = str(text)
    for s in _secret_forms(*secrets):
        if s:
            text = text.replace(s, "***")
    return text


# 알림 사진 범위(4차 점검 A7). 'focus' = 실패한 단계가 검색 영역·연결된 창(모르면 마우스가 있는 모니터 한 대),
# 'all' = 모든 모니터(예전 동작). 가릴 프로그램의 창과 가릴 영역은 어느 쪽이든 검게 칠한 뒤 보낸다.
SCREENSHOT_SCOPES = ("focus", "all")
FOCUS_PADDING = 60          # 찾던 곳만 덩그러니 오려 내면 어디인지 알 수 없다 - 둘레를 조금 붙인다
PHOTO_LABELS = {"focus": "실패한 액션 주변 화면", "monitor": "모니터 한 대", "all": "모든 모니터"}


def _hidden_rects(config):
    import window_utils
    config = config or {}
    hide = [tuple(r) for r in (config.get("screenshot_masks") or []) if isinstance(r, (list, tuple)) and len(r) == 4]
    return hide + list(window_utils.window_rects_of_processes(config.get("screenshot_hide_programs") or []))


def window_stack_before_grab(config):
    """찍기 **직전**의 창 겹침. 찍은 뒤와 같을 때만 겹침을 믿는다(paint_hidden_areas). 못 읽으면 None - 통째로 칠한다."""
    try:
        import window_utils
        names = (config or {}).get("screenshot_hide_programs") or []
        return window_utils.window_stack(names) if names else None
    except Exception:
        return None


def _paint_by_stack(img, ox, oy, stack):
    """아래 창부터 차례로: 가릴 창은 칠하고, 그 위를 덮은 보통 창의 안쪽은 도로 살린다."""
    from PIL import Image, ImageDraw
    import window_utils
    mask = Image.new("L", img.size, 0)
    draw = ImageDraw.Draw(mask)
    inset = window_utils.COVER_INSET
    for left, top, right, bottom, hidden in stack:
        if hidden:
            draw.rectangle([left - ox, top - oy, right - ox - 1, bottom - oy - 1], fill=255)
        elif right - left > inset * 2 and bottom - top > inset * 2:
            draw.rectangle([left - ox + inset, top - oy + inset, right - ox - inset - 1, bottom - oy - inset - 1], fill=0)
    img.paste((0, 0, 0), (0, 0), mask)


def paint_hidden_areas(img, ox, oy, config, stack_before=None):
    """사진에서 가릴 프로그램·영역을 검게 칠한다. ox, oy = 이 사진 왼쪽 위의 화면 좌표. 못 칠하면 예외 - 안 가린 사진이 나가면 안 된다.

    stack_before(찍기 직전의 창 겹침)가 지금과 같으면 다른 창에 덮인 칸은 칠하지 않는다 - 뒤에 깔린 가릴 창 때문에
    앞의 창까지 까매져 AI가 아무것도 못 보던 문제. 겹침이 바뀌었거나 모르면 예전처럼 창 사각형을 통째로 칠한다."""
    from PIL import ImageDraw
    config = config or {}
    hide = _hidden_rects(config)
    if not hide:
        return
    manual = [tuple(r) for r in (config.get("screenshot_masks") or []) if isinstance(r, (list, tuple)) and len(r) == 4]
    use_stack = False
    if stack_before and any(entry[4] for entry in stack_before):
        try:
            import window_utils
            names = config.get("screenshot_hide_programs") or []
            # 칠할 창 목록과 겹침의 가릴 창이 다르면 겹침을 믿지 않는다 - 한 창이라도 빠지면 안 가린 채로 나간다.
            same_windows = {tuple(e[:4]) for e in stack_before if e[4]} == set(window_utils.window_rects_of_processes(names))
            use_stack = same_windows and window_utils.window_stack(names) == stack_before
        except Exception:
            use_stack = False
    if use_stack:
        _paint_by_stack(img, ox, oy, stack_before)
        hide = manual
    draw = ImageDraw.Draw(img)
    for left, top, right, bottom in hide:
        draw.rectangle([int(left) - ox, int(top) - oy, int(right) - ox - 1, int(bottom) - oy - 1], fill="black")


def masked_copy_of_full_screen(image, config):
    """이미 찍어 둔 모든 모니터 사진(실패 자료)의 사본을 칠한다."""
    import window_utils
    if not _hidden_rects(config):
        return image        # 가릴 곳이 없으면 큰 사진을 복사하지 않는다
    ox, oy = window_utils.virtual_screen_origin()
    copy = image.copy()
    paint_hidden_areas(copy, ox, oy, config)
    return copy


def masked_grab_screen(config, region=None):
    """screen_capture.grab_screen + 가리기(5차 점검 A2) - 판단 질문·AI가 보는 화면이 쓴다. 범위 설정은 알림에만 적용된다."""
    from .screen_capture import grab_screen
    stack = window_stack_before_grab(config)
    image, origin = grab_screen(tuple(region) if region else None)
    paint_hidden_areas(image, origin[0], origin[1], config, stack_before=stack)
    return image, origin


@recording_media.outside_capture
def _window_only_image(config, hwnd):
    """그 창 자체의 그림 + 직접 지정한 가릴 영역. 가릴 프로그램의 창이면 찍지 않는다(None → 영역 찍기로 칠해진다)."""
    import window_utils
    config = config or {}
    wanted = {str(n).strip().lower() for n in config.get("screenshot_hide_programs") or []}
    if not hwnd or window_utils.process_name_of_window(hwnd).lower() in wanted:
        return None
    if window_utils.program_popups_over(hwnd):
        return None             # 그 프로그램이 위에 띄운 대화 상자까지 보이게 영역을 찍는다(가리기는 그쪽이 한다)
    image = window_utils.grab_window_image(hwnd)
    box = window_utils.window_rect(hwnd)
    if image is None or box is None:
        return None
    from PIL import ImageDraw
    draw = ImageDraw.Draw(image)
    for rect in config.get("screenshot_masks") or []:
        if isinstance(rect, (list, tuple)) and len(rect) == 4:
            left, top, right, bottom = (int(v) for v in rect)
            draw.rectangle([left - box[0], top - box[1], right - box[0] - 1, bottom - box[1] - 1], fill="black")
    return image


def masked_grab_judgment(config, region=None, window=None):
    """판단 사진을 연결된 AI에게 줄 때: (그림, 원점). 창을 찍을 수 있으면 그 창만 - 덮은 창이 함께 나가지 않는다."""
    if window:
        import window_utils
        try:
            image, box = _window_only_image(config, window), window_utils.window_rect(window)
        except Exception:
            image, box = None, None
        if image is not None and box is not None:
            return image.convert("RGB"), (box[0], box[1])
    return masked_grab_screen(config, region)


def capture_judgment_png(config, region=None, max_side=1600, messenger=False):
    """판단 질문에 붙일 사진(Telegram·창 없이 묻기). 못 찍거나 못 가리면 예외.
    region이 judgment.photo_target의 {"window", "region"}이면 그 창만 찍고, 안 되면 그 영역을 가려서 찍는다."""
    from .screen_capture import image_png_bytes
    image = None
    if isinstance(region, dict):
        try:
            image = _window_only_image(config, region.get("window"))
        except Exception:
            image = None
        region = region.get("region")
    if image is None:
        image, _origin = masked_grab_screen(config, region)
    if max(image.size) > max_side:
        image.thumbnail((max_side, max_side))
    return messenger_png(image) if messenger else image_png_bytes(image)


@recording_media.outside_capture
def _alert_image():
    return ImageGrab.grab(all_screens=True)


def capture_alert_png(config=None, focus=None):
    """(PNG 바이트, 사진 종류) - 실패하면 (None, None). focus는 화면 좌표 [left, top, right, bottom]."""
    config = config or {}
    try:
        import window_utils
        stack = window_stack_before_grab(config)
        img = _alert_image()
        ox, oy = window_utils.virtual_screen_origin()
        paint_hidden_areas(img, ox, oy, config, stack_before=stack)
        kind = "all"
        if config.get("screenshot_scope", "focus") != "all":
            box, kind = (focus, "focus") if focus else (window_utils.monitor_rect_at_cursor(), "monitor")
            pad = FOCUS_PADDING if kind == "focus" else 0
            if box:
                crop = (max(0, int(box[0]) - ox - pad), max(0, int(box[1]) - oy - pad),
                        min(img.width, int(box[2]) - ox + pad), min(img.height, int(box[3]) - oy + pad))
                if crop[2] > crop[0] and crop[3] > crop[1]:
                    img = img.crop(crop)
                else:
                    kind = "all"
            else:
                kind = "all"
        return messenger_png(img), kind
    except Exception as e:
        print(f"[notifier] 스크린샷 캡처 실패: {e}")
        return None, None


def send_discord_alert(webhook_url, message, png=None, photo=None, kind="알림"):
    """(성공여부, 사람이 읽을 결과 문구)를 돌려준다. 예외를 밖으로 내보내지 않는다 - 호출자는
    매크로 실행 스레드이거나 테스트 엔드포인트다."""
    webhook_url = (webhook_url or "").strip()
    if not DISCORD_WEBHOOK_RE.match(webhook_url):
        return False, "Discord 웹훅 URL 형식이 아닙니다."
    message = str(message or "")
    label = PHOTO_LABELS.get(photo) if png else None
    size = len(png) if png else 0
    try:
        content = message[:_DISCORD_CONTENT_LIMIT]
        if png:
            # multipart로 보낼 때 Discord는 JSON 본문을 payload_json 폼 필드로 받는다.
            resp = requests.post(
                webhook_url,
                data={"payload_json": json.dumps({"content": content})},
                files={"file": ("automouse.png", png, "image/png")},
                timeout=_HTTP_TIMEOUT,
            )
        else:
            resp = requests.post(webhook_url, json={"content": content}, timeout=_HTTP_TIMEOUT)
        ok = 200 <= resp.status_code < 300
        status = resp.status_code
        detail = "Discord 전송 성공" if ok else f"Discord 전송 실패 (HTTP {status})"
    except Exception as e:
        # 답을 못 받았을 뿐 이미 나갔을 수 있다 - 실패로라도 기록한다.
        ok, status, detail = False, None, f"Discord 전송 실패: {_scrub(str(e), webhook_url)}"
    outbound_log.record("Discord", kind, photo=label, size=size, ok=ok)
    if ok or not png or status in _TEXT_RETRY_USELESS:
        return ok, detail
    note = _PHOTO_UNSURE_NOTE if status is None else _NO_PHOTO_NOTE
    sent, text_detail = send_discord_alert(webhook_url, _without_photo(message, _DISCORD_CONTENT_LIMIT, note), kind=kind)
    return sent, f"{text_detail} {note}" if sent else detail


def _without_photo(message, limit, note):
    """사진 전송에 실패해 글만 보낼 때의 글. 안내가 한도 밖으로 잘리지 않게 자리를 남긴다."""
    note = "\n" + native_text.tr(note)
    return fit_text(message, limit - text_units(note)) + note


def send_telegram_alert(bot_token, chat_id, message, reply_markup=None,
                        png=None, photo=None, kind="알림"):
    """send_discord_alert과 같은 규약: (성공여부, 결과 문구), 예외 없음.
    reply_markup이 오면 메시지에 버튼을 단다(실행 중 알림의 '⏹ 실행 정지' - backend/remote_answer.py)."""
    bot_token = (bot_token or "").strip()
    chat_id = str(chat_id or "").strip()
    if not bot_token or not chat_id:
        return False, "Telegram 봇 토큰과 chat id가 모두 필요합니다."
    message = str(message or "")
    if png and text_units(message) > _TELEGRAM_CAPTION_LIMIT:
        # 사진 설명 칸에는 1,024자만 들어간다 - 사진을 먼저 보내고 글은 따로 전부 보낸다(버튼은 글에 단다).
        photo_ok, photo_detail = send_telegram_alert(bot_token, chat_id, "", png=png, photo=photo, kind=kind)
        note = _PHOTO_UNSURE_NOTE if _PHOTO_UNSURE_NOTE in photo_detail else _NO_PHOTO_NOTE
        text_ok, text_detail = send_telegram_alert(
            bot_token, chat_id, message if photo_ok else _without_photo(message, _TELEGRAM_TEXT_LIMIT, note),
            reply_markup=reply_markup, kind=kind)
        return text_ok, f"{text_detail} {note}" if text_ok and not photo_ok else text_detail
    label = PHOTO_LABELS.get(photo) if png else None
    size = len(png) if png else 0
    try:
        extra = {"reply_markup": reply_markup} if reply_markup else {}
        if png:
            resp = requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendPhoto",
                data={"chat_id": chat_id, "caption": message, **extra},
                files={"photo": ("automouse.png", png, "image/png")},
                timeout=_HTTP_TIMEOUT,
            )
        else:
            resp = requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                data={"chat_id": chat_id, "text": fit_text(message), **extra},
                timeout=_HTTP_TIMEOUT,
            )
        try:
            body = resp.json() or {}
        except Exception:
            body = {}
        status = resp.status_code
        ok = status == 200 and bool(body.get("ok"))
        # 텔레그램은 실패 사유를 description에 담아준다 ("chat not found" 등) - 토큰은 URL에만
        # 있고 응답 본문에는 없으므로 그대로 보여줘도 안전하다.
        detail = "Telegram 전송 성공" if ok else f"Telegram 전송 실패: {body.get('description') or f'HTTP {status}'}"
    except Exception as e:
        ok, status, detail = False, None, f"Telegram 전송 실패: {_scrub(str(e), bot_token)}"
    outbound_log.record("Telegram", kind, photo=label, size=size, ok=ok)
    note = _PHOTO_UNSURE_NOTE if status is None else _NO_PHOTO_NOTE
    if ok or not png or not message or status in _TEXT_RETRY_USELESS:
        return ok, f"{detail} {note}" if png and status is None else detail
    sent, text_detail = send_telegram_alert(bot_token, chat_id, _without_photo(message, _TELEGRAM_TEXT_LIMIT, note),
                                            reply_markup=reply_markup, kind=kind)
    return sent, f"{text_detail} {note}" if sent else detail


def send_all_configured_alerts_sync(config, message):
    """설정에서 켜져 있는 채널로 지금 당장 보내고 채널별 결과 목록을 돌려준다. 호출자를
    블록하므로 엔진 실행 스레드에서 직접 부르면 안 된다 - send_all_configured_alerts를 쓸 것."""
    config = config or {}
    include_screenshot = bool(config.get("include_screenshot", True))
    results = []
    discord = config.get("discord") or {}
    telegram = config.get("telegram") or {}
    to_discord = bool(discord.get("enabled") and discord.get("webhook_url"))
    to_telegram = bool(telegram.get("enabled") and telegram.get("bot_token") and telegram.get("chat_id"))
    # 사진은 한 번만 찍어 두 채널에 같은 것을 보낸다 - 범위를 줄이고 가릴 곳을 칠한 뒤(4차 점검 A7).
    png, photo = (capture_alert_png(config, config.get("screenshot_focus"))
                  if include_screenshot and (to_discord or to_telegram) else (None, None))
    kind = config.get("send_kind") or "알림"

    if to_discord:
        ok, detail = send_discord_alert(discord["webhook_url"], message, png=png, photo=photo, kind=kind)
        results.append({"channel": "discord", "ok": ok, "detail": detail})

    if to_telegram:
        ok, detail = send_telegram_alert(
            telegram["bot_token"], telegram["chat_id"], message,
            reply_markup=telegram.get("reply_markup"), png=png, photo=photo, kind=kind,
        )
        results.append({"channel": "telegram", "ok": ok, "detail": detail})

    return results


def send_all_configured_alerts(config, message, on_results=None):
    """엔진 실행 스레드에서 부르는 진입점. 느리거나 죽은 웹훅이 매크로를 멈춰 세우면 안 되므로
    항상 데몬 스레드에서 보내고 결과를 기다리지 않는다. 상한을 넘겨 실제로 건너뛰었으면
    False를 돌려준다.

    on_results(결과목록)가 있으면 **보낸 뒤 그 스레드에서** 불러 준다. 기다리지 않는다는
    것이 "결과를 모른 척한다"는 뜻은 아니다 - 예전에는 실패가 콘솔에만 찍혀서, 웹훅이
    **즉시** 실패하는 경우(채널 삭제·웹훅 재발급 → 404, 텔레그램 "chat not found")에는
    사용자가 아무것도 몰랐다. 느린 실패는 밀려서 "건너뛰었습니다" 경고라도 떴지만,
    빠른 실패는 밀리지 않으니 그 경고조차 안 떴다(실측: 5번 연속 실패, 안내 0건).
    콜백에서 난 예외는 삼킨다 - 알림 보고 때문에 알림 스레드가 죽으면 안 된다."""
    global _inflight
    with _inflight_lock:
        if _inflight >= _MAX_INFLIGHT:
            print(f"[notifier] 전송 {_inflight}건이 밀려 있어 이번 알림은 건너뜁니다: {message}")
            return False
        _inflight += 1

    def _work():
        global _inflight
        try:
            results = send_all_configured_alerts_sync(config, message)
            for r in results:
                if not r["ok"]:
                    print(f"[notifier] {r['detail']}")
            if on_results is not None:
                try:
                    on_results(results)
                except Exception as e:
                    print(f"[notifier] 알림 결과 보고 실패: {e}")
        except Exception as e:
            print(f"[notifier] 알림 작업 실패: {e}")
        finally:
            with _inflight_lock:
                _inflight -= 1

    try:
        threading.Thread(target=_work, daemon=True).start()
    except Exception as e:
        # The slot is reserved before constructing the worker. If thread creation fails and the
        # reservation is not returned, three such failures permanently disable every later alert.
        with _inflight_lock:
            _inflight -= 1
        print(f"[notifier] 알림 스레드 시작 실패: {e}")
        return False
    return True
