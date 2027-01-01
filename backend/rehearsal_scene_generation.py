# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Desktop-only still-image candidates. The provider boundary has no document or scene fields."""
import base64
import hashlib
import http.client
import io
import json
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import outbound_log, rehearsal_assets as assets

PROVIDER = "OpenAI"
SECRET_NAME = "RUNNIVE_SCENE_OPENAI"
MAX_REPLY = 12 * 1024**2


@dataclass(frozen=True)
class SceneGenerationRequest:
    description: str
    value: str = ""

    def __post_init__(self):
        for text, limit in ((self.description, 800), (self.value, 120)):
            if not isinstance(text, str) or len(text) > limit or any(ord(c) < 32 for c in text):
                raise ValueError
        if not self.description.strip():
            raise ValueError

    def prompt(self):
        return self.description + ("\n" + self.value if self.value else "")

    def payload(self):
        return json.dumps(dict(model="gpt-image-2.5-flare", size="1024x1024", output_format="png",
                               prompt=self.prompt()), ensure_ascii=False).encode()


@dataclass(frozen=True)
class CandidateImage:
    mime: str
    raw: bytes


class LocalSceneProvider:
    """Optional bundled SD 1.5 components. No URLs, arbitrary pipelines or pickle weights."""
    def generate(self, request, cancelled):
        folder = Path(__file__).resolve().parent / "models" / "sd15"
        if not folder.is_dir() or cancelled.is_set():
            raise ValueError
        from diffusers import AutoencoderKL, DDIMScheduler, StableDiffusionPipeline, UNet2DConditionModel
        from diffusers.pipelines.stable_diffusion.safety_checker import StableDiffusionSafetyChecker
        from transformers import CLIPImageProcessor, CLIPTextModel, CLIPTokenizer
        parts = {}
        for name, cls in (("safety_checker", StableDiffusionSafetyChecker),
                          ("text_encoder", CLIPTextModel), ("unet", UNet2DConditionModel),
                          ("vae", AutoencoderKL)):
            if cancelled.is_set():
                raise ValueError
            parts[name] = cls.from_pretrained(str(folder / name), local_files_only=True, use_safetensors=True)
        pipe = StableDiffusionPipeline(
            **parts, tokenizer=CLIPTokenizer.from_pretrained(str(folder / "tokenizer"), local_files_only=True),
            scheduler=DDIMScheduler.from_pretrained(str(folder / "scheduler"), local_files_only=True),
            feature_extractor=CLIPImageProcessor.from_pretrained(str(folder / "feature_extractor"),
                                                                 local_files_only=True))
        pipe.set_progress_bar_config(disable=True)

        def check(pipe, index, timestep, kwargs):
            if cancelled.is_set():
                raise ValueError
            return kwargs

        if cancelled.is_set():
            raise ValueError
        result = pipe(request.prompt(), width=512, height=512, callback_on_step_end=check)
        if cancelled.is_set() or result.nsfw_content_detected != [False]:
            raise ValueError
        image = result.images[0]
        buf = io.BytesIO()
        image.save(buf, "PNG")
        return CandidateImage("image/png", buf.getvalue())


class Submission(threading.Event):
    """Cancellation plus a single check at the actual network boundary."""
    def __init__(self, authorize):
        super().__init__()
        self._authorize = authorize
        self._once = threading.Lock()

    def authorize(self):
        if not self._once.acquire(blocking=False):
            raise ValueError
        self._authorize()


class ApiSceneProvider:
    def __init__(self, credential):
        self.credential = credential

    def generate(self, request, approved_payload, cancelled):
        if cancelled.is_set() or request.payload() != approved_payload:
            raise ValueError
        key = self.credential()
        if not key or key in request.prompt() or not key.isascii() or not key.isprintable():
            raise ValueError
        conn = http.client.HTTPSConnection("api.openai.com", timeout=60)
        try:
            if cancelled.is_set():
                raise ValueError
            # DNS, TLS and credential retrieval can outlive the preview.
            conn.connect()
            cancelled.authorize()
            conn.request("POST", "/v1/images/generations", approved_payload,
                         {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            outbound_log.record(PROVIDER, "예시 장면 생성")
            reply = conn.getresponse()
            if reply.status != 200 or (reply.getheader("Content-Type") or "").split(";")[0] != "application/json":
                raise ValueError
            raw = reply.read(MAX_REPLY + 1)
            if len(raw) > MAX_REPLY or cancelled.is_set():
                raise ValueError
            encoded = json.loads(raw)["data"][0]["b64_json"]
            if not isinstance(encoded, str) or len(encoded) > 4 * ((assets.MAX_INPUT + 2) // 3):
                raise ValueError
            return CandidateImage("image/png", base64.b64decode(encoded, validate=True))
        finally:
            conn.close()


def document_check(server, prompt):
    # Only the digest leaves this function. Never expand references or use document values as examples.
    data = server.engine.macro_data_dict()
    text = json.dumps(data, ensure_ascii=False, sort_keys=True)
    vault = server.credentials
    if (vault.scrub_gap() or vault.locked_names() or vault.referenced_in(text) or vault.referenced_in(prompt)
            or json.dumps(vault.scrub(data), ensure_ascii=False, sort_keys=True) != text or vault.scrub(prompt) != prompt
            or any(i.get("secret") or i.get("type") in ("secret", "password") for i in data.get("inputs", []))):
        raise ValueError
    return hashlib.sha256(text.encode()).digest()


class Generation:
    """One active review per desktop. State is protected by the service's document and library locks."""
    def __init__(self, service):
        self.service = service
        self.local = LocalSceneProvider()
        self.api = None
        self.check = lambda prompt: None
        self.document = lambda: None
        self.job = self.review = self.approval = self.candidate = None

    def clear(self):
        if self.job:
            self.job.set()
        self.job = self.review = self.approval = self.candidate = None

    def _context(self, body, external=False, prompt=""):
        s = self.service
        s._verify(body)
        store = s.library.ensure(s.root()).practice
        original = store.get(body["scenario_revision"])
        if original["missing"] or original["kind"] == "run" or not body["_viewer"]:
            raise ValueError
        ctx = (body["_viewer"], body["document_context"], body["macro_revision"],
               original["id"], assets.review_epoch(), self.document(), self.check(prompt) if external else None)
        return ctx, store, original

    def _candidate(self, op, body):
        if self.candidate is None:
            raise ValueError
        token, ctx, png, expires, external = self.candidate
        current, store, original = self._context(body, external)
        if token != body.get("candidate") or current != ctx or time.monotonic() >= expires:
            raise ValueError
        if op == "gen_image":
            return png
        if body.get("layout_confirmed") is not True:
            raise ValueError
        key = secrets.token_hex(16)
        data = {k: original[k] for k in ("setup", "elements") if k in original}
        store.put(key, "generated", data, None, png)
        self.clear()
        return dict(id=key)

    def call(self, body):
        op = body["op"]
        s = self.service
        external = op != "gen_local"
        with s.guard(), s.library.lock:
            if op == "gen_cancel":
                self.clear()
                return dict(status="cancelled")
            if op in ("gen_image", "gen_accept"):
                return self._candidate(op, body)
            if op == "gen_review":
                self.clear()
                if body.get("sensitivity") == "public" and body.get("provider") == PROVIDER:
                    self.review = self._context(body, True)[0]
                return dict(enabled=self.review is not None)
            approval, self.approval = self.approval, None
            if op not in ("gen_preview", "gen_send", "gen_local"):
                raise ValueError
            allowed = {"op", "_viewer", "document_context", "macro_revision", "scenario_revision", "example"}
            if external:
                allowed.add("provider")
            if op == "gen_send":
                allowed.update(("confirmed", "token"))
            if (set(body) != allowed or not isinstance(body["example"], dict)
                    or set(body["example"]) - {"description", "value"} or "description" not in body["example"]):
                raise ValueError
            request = SceneGenerationRequest(**body["example"])
            ctx = self._context(body, external, request.prompt())[0]
            payload = request.payload()
            if external:
                if self.review != ctx or body["provider"] != PROVIDER or self.api is None:
                    raise ValueError
                if op == "gen_preview":
                    token = secrets.token_hex(24)
                    self.approval = (token, ctx, request, payload, time.monotonic() + 60)
                    return dict(token=token, provider=PROVIDER, payload=payload.decode())
                if (body["confirmed"] is not True or not approval or time.monotonic() >= approval[4]
                        or approval[:4] != (body["token"], ctx, request, payload)):
                    raise ValueError
            self.clear()
            deadline = time.monotonic() + (90 if external else 300)

            def authorize():
                with s.guard(), s.library.lock:
                    if (job.is_set() or job is not self.job or time.monotonic() >= approval[4]
                            or self._context(body, True, request.prompt())[0] != ctx):
                        raise ValueError

            job = self.job = Submission(authorize) if external else threading.Event()


        timer = threading.Timer(deadline - time.monotonic(), job.set)
        timer.daemon = True
        timer.start()
        try:
            if external:
                result = self.api.generate(request, payload, job)
            else:
                result = self.local.generate(request, job)
            if not isinstance(result, CandidateImage) or result.mime not in ("image/png", "image/jpeg"):
                raise ValueError
            png = assets.encode(result.raw, mime=result.mime)
            with s.guard(), s.library.lock:
                if (job.is_set() or job is not self.job or time.monotonic() >= deadline
                        or self._context(body, external, request.prompt())[0] != ctx):
                    raise ValueError
                token = secrets.token_hex(16)
                self.candidate = (token, ctx, png, time.monotonic()+300, external)
                return dict(candidate=token)
        finally:
            timer.cancel()
            with s.library.lock:
                if self.job is job:
                    self.job = None
