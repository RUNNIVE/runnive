# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Same-origin desktop-only commands. Never attach records to the macro or public state."""
import re
import secrets
import threading
from contextlib import nullcontext
from dataclasses import asdict
from typing import Literal
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from . import rehearsal_assets, rehearsal_compare
from .rehearsal_workspace import SceneLayout, _RESPONSES, require_desktop
from .rehearsal_engine import compile_rehearsal
from .rehearsal_model import CellExpectation, InitialState, ScenarioVersion, StepScope, Target
from .rehearsal_runs import simulate
from . import rehearsal_scene_generation as generation

ENGINE = "order-2"


class Setup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    layout: SceneLayout = Field(default_factory=SceneLayout)
    response: Literal["fast", "slow", "none"] = "fast"
    ready_condition: StrictInt | None = Field(default=None, ge=0, le=2000)
    sample: str = Field(default="DEMO-001", max_length=120)
    expected: str = Field(default="DEMO-001", max_length=120)
    protected: str = Field(default="B5", max_length=120)
    clipboard: str | None = Field(default=None, max_length=120)
    timeout: bool = False

    def scenario(self, key):
        layout = self.layout
        targets = (Target("query", "browser", layout.query), Target("order", "browser", layout.order),
                   Target("B4", "sheet", layout.b4), Target("B5", "sheet", layout.b5))
        initial = InitialState(cells=(("B4", ""), ("B5", self.protected)), clipboard=self.clipboard)
        checks = (CellExpectation("B4", "" if self.timeout else self.expected, 0 if self.timeout else 1),
                  CellExpectation("B5", self.protected, 0))
        return ScenarioVersion(key, targets, initial, _RESPONSES[self.response], self.sample,
                               self.ready_condition, checks, self.timeout)


def _scope(scope, macro):
    if set(scope) == {"action"} and scope["action"] in macro.actions:
        from dataclasses import replace
        action = scope["action"]
        return replace(macro, cycles=({"actions": [{"action_id": action, "interval": 0}]},)), StepScope(0)
    if set(scope) != {"cycle"} or type(scope["cycle"]) is not int:
        raise ValueError
    return macro, StepScope(scope["cycle"])


def _public(data):
    return {k: v for k, v in data.items() if k != "checkpoints"}


class Service:
    def __init__(self, library, current, root, guard=nullcontext):
        self.library, self.current, self.root, self.guard = library, current, root, guard
        self.jobs = {}
        self.generation = generation.Generation(self)
        self.proposal = None
        self.edge = None

    def _context(self, macro):
        return dict(document_context=self.library.generation, macro_revision=macro.revision)

    def _verify(self, body):
        macro = self.current()
        if any(body.get(k) != v for k, v in self._context(macro).items()):
            raise ValueError
        return macro

    def edge_command(self, op, body):
        from .managed_browser import SceneTabs
        with self.guard(), self.library.lock:
            document = self._context(self._verify(body))
            epoch = rehearsal_assets.review_epoch()
            if op == "edge_close":
                if self.edge:
                    self.edge.stop.set()
                self.edge = None
                return {"status":"closed"}
            if op == "edge_tabs" and (self.edge is None or self.edge.stop.is_set()):
                self.edge = SceneTabs()
            worker = self.edge
            if not worker:
                raise ValueError
        payload = worker.call(op,body,document)
        with self.guard(), self.library.lock:
            self._verify(body)
            if epoch != rehearsal_assets.review_epoch() or worker is not self.edge:
                raise ValueError
            if op != "edge_approve":
                return payload
            p = self.library.ensure(self.root()).practice
            original = p.get(body["scenario_revision"])
            if original["missing"]:
                raise ValueError
            key = secrets.token_hex(16)
            p.put(key,"structured",dict(setup=original["setup"],elements=payload))
            return dict(id=key)

    def call(self, area, body):
        op = body["op"]
        if area == "scenarios" and op.startswith("gen_"):
            return self.generation.call(body)
        if area == "scenarios" and op in ("edge_tabs","edge_close","edge_capture","edge_approve","edge_check"):
            return self.edge_command(op,body)
        lib = self.library
        if op == "scan" and area == "scenarios":
            # Claude Code: 확인과 사진 읽기만 잠금 안에서 하고, 오래 걸리는 비교는 잠금 밖에서 한다.
            with self.guard(), lib.lock:
                store = lib.ensure(self.root())
                macro = self._verify(body)
                if body["action"] not in macro.actions:
                    raise ValueError
                job = rehearsal_compare.prepare_scan(store, lib.links, body)
            if "status" in job:
                return job
            result = rehearsal_compare.run_scan(job)
            with self.guard(), lib.lock:
                self._verify(body)
            return result
        with self.guard(), lib.lock:
            if op == "cancel" and area == "runs":
                event = self.jobs.get(body["request_id"])
                if event:
                    event.set()
                return dict(status="cancelled" if event else "ended")
            store = lib.ensure(self.root())
            p = store.practice
            if op == "list":
                return dict(items=p.list(), used=p.usage())
            if op == "delete":
                p.delete(body["id"])
                return dict(status="deleted")
            if op == "inspect":
                return _public(p.get(body["id"], management=True))
            if op == "context":
                macro = self.current()
                return dict(context=self._context(macro), engine_revision=ENGINE,
                            actions=list(macro.actions), cycles=len(macro.cycles),
                            conditions=sorted(macro.ready_condition_indices),
                            items=[row for row in p.list() if row["here"]])
            macro = self._verify(body)
            if op == "image":
                return p.image(body["id"])
            if op == "read":
                data = p.get(body["id"])
                return dict(_public(data), compatible=not data["missing"] and (
                    data["kind"] != "run" or (data["macro_revision"] == macro.revision
                                             and data["engine_revision"] == ENGINE)))
            if op == "approve" and area == "scenarios":
                if set(body) - {"op", "document_context", "macro_revision", "approved", "setup", "frame", "kind"}:
                    raise ValueError
                if body.get("approved") is not True:
                    raise ValueError
                key = secrets.token_hex(16)
                setup = Setup(**body["setup"])
                setup.scenario(key)
                info = dict(setup=setup.model_dump())
                frame = body.get("frame")
                kind = body.get("kind", "structured")
                source = png = None
                if frame is not None:
                    if frame["action"] not in macro.actions:
                        raise ValueError
                    png = rehearsal_assets.approve(store, lib.links, frame, body["approved"])
                    kind, source = "frame", frame["key"]
                    info["pts"] = frame["pts"]
                    info["medium"] = store.read(source)["kind"]
                elif kind not in ("manual", "structured"):
                    raise ValueError
                self._verify(body)
                p.put(key, kind, info, source, png)
                return dict(id=key)
            if area != "runs" or op not in ("start", "timeline", "compare", "draft"):
                raise ValueError
            scoped, span = _scope(body["scope"], macro)
            if op == "draft" and "step" in body:
                return rehearsal_compare.propose_input(self, macro, body)
            sid = body.get("scenario_revision")
            if op in ("timeline", "draft") and sid is None:
                setup = Setup()
            else:
                saved = p.get(sid)
                if saved["missing"] or saved["kind"] == "run":
                    raise LookupError
                setup = Setup(**saved["setup"])
            scenario = setup.scenario(sid or "draft")
            program = compile_rehearsal(scoped, scenario, span)
            if op == "compare":
                return rehearsal_compare.compare(program,scenario,body)
            if op == "draft":
                return rehearsal_compare.propose(self,macro,program,body)
            if op == "timeline":
                return dict(rows=[dict(ref=asdict(item.ref), kind=item.kind, point=item.point,
                                       duration_us=item.duration_us, picture=item.picture_check)
                                  for item in program.instructions])
            if set(body) - {"op", "document_context", "macro_revision", "scenario_revision", "scope",
                            "request_id", "previous", "first", "last", "stop_first"}:
                raise ValueError
            key = body.get("request_id", secrets.token_hex(16))
            if not re.fullmatch("[a-f0-9]{32}", key) or key in self.jobs:
                raise ValueError
            contract = dict(macro_revision=macro.revision, scenario_revision=sid,
                            engine_revision=ENGINE, scope=body["scope"])
            first, last, state = 0, len(program.instructions) - 1, None
            if any(k in body for k in ("previous", "first", "last")):
                previous = p.get(body.get("previous"))
                if previous["missing"] or any(previous.get(k) != v for k, v in contract.items()):
                    raise ValueError
                first, last = body.get("first"), body.get("last")
                if type(first) is not int or type(last) is not int or not 0 <= first <= last < len(program.instructions):
                    raise ValueError
                state = previous["checkpoints"].get(str(first))
                if state is None:
                    raise ValueError
            event = self.jobs[key] = threading.Event()
        try:
            result = simulate(program, scenario, first, last, state, body.get("stop_first", True), event.is_set)
            with self.guard(), lib.lock:
                self._verify(body)
                if lib.store is not store or p.get(sid)["missing"]:
                    raise ValueError
                record = dict(**contract, **result)
                if event.is_set() and result["outcome"]["verdict"] != "cancelled":
                    return dict(status="cancelled")
                try:
                    p.put(key, "run", record)
                except OSError:
                    return dict(_public(record), status="full", starts=[])
                return dict(_public(record), id=key)
        finally:
            with lib.lock:
                self.jobs.pop(key, None)


def desktop_router(server):
    router = APIRouter()
    from contextlib import contextmanager

    @contextmanager
    def guard():
        with server._RECORD_REVIEW_DOCUMENT_LOCK, server.engine.lock:
            yield

    service = Service(server._scenes, lambda: server._scene_rehearsal_snapshot(stable=True, locked=True),
                      lambda: server.DATA_DIR, guard)
    service.generation.document = lambda: server._generation_document()
    service.generation.api = generation.ApiSceneProvider(lambda: server.credentials.get(generation.SECRET_NAME))
    service.generation.check = lambda prompt: generation.document_check(server, prompt)
    headers = {"Cache-Control": "no-store, private", "Cross-Origin-Resource-Policy": "same-origin",
               "X-Content-Type-Options": "nosniff"}

    @router.post("/api/rehearsal/apply")
    @router.post("/api/rehearsal/scenarios")
    @router.post("/api/rehearsal/runs")
    def command(request: Request, body: dict):
        if not server._scene_session(request):
            return Response(status_code=403, headers=headers)
        require_desktop(request, server.LOCAL_ORIGINS)
        try:
            op = body.get("op")
            applying = request.url.path.endswith("/apply")
            if applying and op != "draft":
                raise ValueError
            if op not in {"list", "delete", "cancel"}:
                ticket, page = body.pop("ticket", ""), body.pop("page", "")
                with server._RUN_START_LOCK:
                    hwnd = server._main_window_hwnd()
                    if (server._any_macro_running() or server._recording_active_or_starting()
                            or not hwnd or not page or not re.fullmatch("[a-f0-9]{32}", ticket)
                            or not server.recording_media.viewer(ticket, True, page=page, hwnd=hwnd,
                                                               renew=op != "view")):
                        return JSONResponse({"status": "blocked"}, headers=headers)
                if op.startswith("gen_"):
                    body["_viewer"] = ticket
                if op in ("view", "renew"):
                    return JSONResponse({"status": "ok"}, headers=headers)
            # never trust a client mask list.
            if op == "scan" and body.get("wait_preview"):
                with server._NOTIFY_CONFIG_LOCK:
                    config = server._read_json_retrying(server.NOTIFY_CONFIG_PATH)
                    if config is None and not server.os.path.exists(server.NOTIFY_CONFIG_PATH):
                        config = {}
                    masks = config.get("screenshot_masks", [])
                    if not isinstance(masks, list) or server._clean_masks(masks) != masks:
                        raise ValueError
                    body["_masks"] = masks
            if applying:
                result = rehearsal_compare.apply(service,server,body)
            else:
                result = service.call(request.url.path.rsplit("/", 1)[-1], body)
            if isinstance(result, bytes):
                return Response(result, media_type="image/png", headers=headers)
            return JSONResponse(result, headers=headers)
        except OSError:
            return JSONResponse({"status": "full"}, headers=headers)
        except Exception:
            return JSONResponse({"status": "unavailable"}, headers=headers)

    return router
