# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import io
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PIL import Image

from tests.test_rehearsal_api import desk, create
from backend import rehearsal_scene_generation as gen


def png(size=(24, 24)):
    out = io.BytesIO()
    Image.new("RGB", size, "blue").save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def scene(desk):
    service, current = desk
    args = create(service)
    args.pop("scope")
    calls = []
    provider = SimpleNamespace(generate=lambda *a: calls.append(a) or gen.CandidateImage("image/png", png()))
    service.generation.api = provider
    service.generation.local = provider

    def command(op, **extra):
        return service.call("scenarios", dict(args, _viewer="desk", op="gen_"+op, **extra))
    return SimpleNamespace(call=command, provider=provider, calls=calls, current=current, args=args,
                           service=service, store=service.library.ensure(service.root()).practice)


def preview(s):
    s.call("review", sensitivity="public", provider="OpenAI")
    return s.call("preview", **FIELDS)["token"]


FIELDS = dict(example={"description": "a demo", "value": "sample-123"}, provider="OpenAI")


def send(s, token, **changes):
    return s.call("send", token=token, confirmed=True, **dict(FIELDS, **changes))


def test_sensitive_and_unknown_never_call_provider(scene):
    with pytest.raises(ValueError):
        scene.call("preview", **FIELDS)
    for label in ("sensitive", "confidential", "unknown"):
        token = preview(scene)
        scene.call("review", sensitivity=label, provider="OpenAI")
        with pytest.raises(ValueError):
            send(scene, token)
        with pytest.raises(ValueError):
            scene.call("preview", **FIELDS)
    assert not scene.calls


def test_confirmation_is_single_use_and_bound_to_payload(scene):
    for changes in [dict(example={"description":"changed"}), dict(provider="other"), dict(frame="data")]:
        token = preview(scene)
        with pytest.raises(ValueError):
            send(scene, token, **changes)
        with pytest.raises(ValueError):
            send(scene, token)
    token = preview(scene)
    scene.service.generation.document = lambda: ("reopened", "same")
    with pytest.raises(ValueError):
        send(scene, token)
    token = preview(scene)
    scene.current[0] = replace(scene.current[0], revision="changed")
    with pytest.raises(ValueError):
        send(scene, token)
    assert not scene.calls
    scene.args["macro_revision"] = "changed"
    token = preview(scene)
    send(scene, token)
    with pytest.raises(ValueError):
        send(scene, token)
    assert len(scene.calls) == 1


def test_provider_sees_only_approved_synthetic_fields(scene):
    preview(scene)
    with pytest.raises(ValueError):
        scene.call("preview", provider="OpenAI", example=dict(FIELDS["example"], html="private"))
    data = scene.call("preview", **FIELDS)
    send(scene, data["token"])
    (request, body, _), = scene.calls
    assert vars(request) == FIELDS["example"]
    assert body.decode() == data["payload"]
    assert set(json.loads(body)) == {"prompt", "size", "model", "output_format"}
    assert "sample-123" in data["payload"] and "DEMO-001" not in data["payload"]


def test_cancel_timeout_and_bad_output_keep_old_scene(scene):
    old = scene.store.list()
    for mime, content in [("image/png", b"bad"), ("image/jpeg", png()),
                          ("image/png", png((2049,2049))), ("image/png", b"x"*(8388608+1))]:
        scene.provider.generate = lambda *a: gen.CandidateImage(mime, content)
        with pytest.raises(ValueError):
            send(scene, preview(scene))

    def late(*args):
        scene.call("cancel")
        return gen.CandidateImage("image/png", png())
    scene.provider.generate = late
    with pytest.raises(ValueError):
        send(scene, preview(scene))
    scene.provider.generate = lambda *a: (_ for _ in ()).throw(TimeoutError())
    with pytest.raises(TimeoutError):
        send(scene, preview(scene))
    assert old == scene.store.list()


def test_local_failure_never_submits_to_api(scene):
    scene.service.generation.local = SimpleNamespace(generate=lambda *a: 1/0)
    with pytest.raises(ZeroDivisionError):
        scene.call("local", example=FIELDS["example"])
    assert not scene.calls


def test_new_image_does_not_change_scenario(scene):
    key = scene.args["scenario_revision"]
    original = scene.store.get(key)
    candidate = scene.call("local", example=FIELDS["example"])
    assert scene.call("image", **candidate).startswith(b"\x89PNG")
    assert len(scene.store.list()) == 1
    with pytest.raises(ValueError):
        scene.call("accept", **candidate)
    saved = scene.call("accept", **candidate, layout_confirmed=True)["id"]
    assert scene.store.get(key) == original
    assert scene.store.get(saved)["setup"] == original["setup"]
    assert scene.store.get(saved)["kind"] == "generated"
    scene.store.delete(saved)
    with pytest.raises(LookupError):
        scene.store.image(saved)


def test_full_document_and_secret_checks_precede_preview_and_send(scene):
    data = {"actions": {}, "variables": {"order": "example"}}
    vault = SimpleNamespace(locked_names=lambda: [], referenced_in=lambda v: "${비밀:" in v,
                            scrub_gap=lambda: "", scrub=lambda v: "***" if "test-credential" in v else v)
    server = SimpleNamespace(engine=SimpleNamespace(macro_data_dict=lambda: data), credentials=vault)
    scene.service.generation.check = lambda prompt: gen.document_check(server, prompt)
    token = preview(scene)
    data["variables"]["order"] = "changed"
    with pytest.raises(ValueError):
        send(scene, token)
    for secret in ["test-credential", "${비밀:token}"]:
        preview(scene)
        with pytest.raises(ValueError):
            scene.call("preview", provider="OpenAI", example={"description": secret})
    data["inputs"] = [{"name":"test", "type":"secret"}]
    with pytest.raises(ValueError):
        preview(scene)
    assert not scene.calls


def test_late_document_change_and_full_store_never_replace_scene(scene, monkeypatch):
    original = scene.store.list()
    candidate = send(scene, preview(scene))
    monkeypatch.setattr(scene.store.store, "room_for", lambda _: False)
    with pytest.raises(OSError):
        scene.call("accept", **candidate, layout_confirmed=True)
    scene.current[0] = replace(scene.current[0], revision="changed")
    with pytest.raises(ValueError):
        scene.call("accept", **candidate, layout_confirmed=True)
    assert scene.store.list() == original


def test_generated_image_needs_an_explicit_mime(scene):
    scene.provider.generate = lambda *a: gen.CandidateImage(None, png())
    with pytest.raises(ValueError):
        send(scene, preview(scene))


def test_slow_credentials_cannot_extend_confirmation(scene, monkeypatch):
    now = [100.]
    monkeypatch.setattr(gen, "time", SimpleNamespace(monotonic=lambda: now[0]))
    token = preview(scene)
    def delayed(request, payload, cancel):
        now[0] += 61
        cancel.authorize()
        pytest.fail("expired authorization")
    scene.provider.generate = delayed
    with pytest.raises(ValueError):
        send(scene, token)


def test_transport_only_posts_once_without_leaking_key(monkeypatch):
    import base64
    log, posts = [], []
    reply = SimpleNamespace(status=200, getheader=lambda k: "application/json",
                            read=lambda n: json.dumps({"data":[{"b64_json":base64.b64encode(png()).decode()}]}).encode())
    fake = SimpleNamespace(connect=lambda: None, request=lambda *a: posts.append(a), getresponse=lambda: reply, close=lambda: None)
    monkeypatch.setattr(gen.http.client, "HTTPSConnection", lambda *a, **kw: fake)
    monkeypatch.setattr(gen.outbound_log, "record", lambda *a: log.append(a))
    provider = gen.ApiSceneProvider(lambda: "fake-key")
    request = gen.SceneGenerationRequest(**FIELDS["example"])
    ticket = gen.Submission(lambda: None)
    result = provider.generate(request, request.payload(), ticket)
    assert result.raw == png() and len(posts) == 1
    assert posts[0][2] == request.payload() and b"fake-key" not in posts[0][2]
    assert log == [("OpenAI", "예시 장면 생성")]
    with pytest.raises(ValueError):
        provider.generate(request, request.payload(), ticket)
    assert len(posts) == 1
    reply.status = 307
    with pytest.raises(ValueError):
        provider.generate(request, request.payload(), gen.Submission(lambda: None))
    assert len(posts) == 2
