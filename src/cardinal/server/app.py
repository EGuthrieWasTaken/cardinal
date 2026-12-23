"""The cardinal service: player, API and health check on one port."""

from __future__ import annotations

import mimetypes
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.types import Scope

from . import catalog, custom_widgets, exporter, progress, version
from .access import PAIR_PAGE, AccessMiddleware, make_verifier, pair_response
from ..mcp_server import build_server
from ..validation.walkthrough import verify_custom_widget
from ..mcp_server.server import MCP_PATH, transport_security
from ..paths import web_dir
from .db import Database
from .settings import Settings
from .shell import Shell

# Module scripts and fonts need the right types, whatever the host's mime.types says.
for _type, _suffix in (
    ("text/javascript", ".js"), ("text/javascript", ".mjs"), ("font/woff2", ".woff2"),
    ("application/manifest+json", ".webmanifest"), ("application/json", ".json"), ("image/svg+xml", ".svg"),
):
    mimetypes.add_type(_type, _suffix)

NO_STORE = {"Cache-Control": "no-store"}


class PlayerFiles(StaticFiles):
    """The player's files. Lessons come from the database, never from the shipped copies."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        if path.split("/", 1)[0] == "lessons":
            return Response("Not Found", status_code=404)
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


class DeviceIn(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    label: str | None = Field(default=None, max_length=64)

    def to_device(self) -> progress.Device:
        return progress.Device(self.id, self.label)


class AttemptIn(BaseModel):
    course: str
    card: str
    mode: Literal["lesson", "quiz"] = "lesson"
    #: `{choice: <written option index>}` or `{value: <number>, raw: <text typed>}`
    answer: dict[str, Any]
    correct: bool
    misconception: str | None = None
    device: DeviceIn = DeviceIn()


class SeenIn(BaseModel):
    card: str


class PositionIn(BaseModel):
    value: str | None = None


class QuizDoneIn(BaseModel):
    done: bool = True


class ResetIn(BaseModel):
    scope: Literal["chapter", "lesson"]
    chapter: str | None = None
    device: DeviceIn = DeviceIn()


class UploadIn(BaseModel):
    """A browser's M0 progress for one lesson, as the M0 store kept it."""

    data: dict[str, Any]
    device: DeviceIn = DeviceIn()


class PairIn(BaseModel):
    token: str


def build_api(db: Database) -> APIRouter:
    api = APIRouter(prefix="/api")

    @api.get("/lessons")
    def list_lessons() -> JSONResponse:
        with db.connect() as con:
            return JSONResponse({"lessons": catalog.list_lessons(con)}, headers=NO_STORE)

    @api.get("/lessons/{course}/{lesson}")
    def get_lesson(course: str, lesson: str) -> JSONResponse:
        with db.connect() as con:
            doc = catalog.export_lesson(con, course, lesson, published=True)
        if doc is None:
            return JSONResponse({"detail": f"no lesson {course}/{lesson}"}, status_code=404, headers=NO_STORE)
        return JSONResponse(doc, headers=NO_STORE)

    @api.get("/widgets/{course}/{name}")
    def get_widget(course: str, name: str) -> JSONResponse:
        with db.connect() as con:
            record = custom_widgets.served(con, course, name)
        if record is None:
            return JSONResponse({"detail": f"no custom widget {course}/{name}"}, status_code=404, headers=NO_STORE)
        return JSONResponse(record, headers=NO_STORE)

    @api.get("/progress")
    def all_progress() -> JSONResponse:
        with db.connect() as con:
            return JSONResponse({"lessons": progress.all_summaries(con)}, headers=NO_STORE)

    @api.get("/progress/{course}/{lesson}")
    def lesson_progress(course: str, lesson: str) -> JSONResponse:
        with db.connect() as con:
            return JSONResponse(progress.lesson_state(con, course, lesson), headers=NO_STORE)

    @api.post("/attempts")
    def post_attempt(body: AttemptIn) -> JSONResponse:
        with db.write() as con:
            out = progress.record_attempt(
                con, body.course, body.card, mode=body.mode, answer=body.answer, correct=body.correct,
                misconception=body.misconception, device=body.device.to_device(),
            )
        return JSONResponse(out, headers=NO_STORE)

    @api.get("/attempts")
    def get_attempts(
        course: str,
        lesson: str | None = None,
        card: str | None = None,
        mode: Literal["lesson", "quiz"] | None = None,
        wrong: bool = False,
        since: str | None = None,
        limit: int = Query(200, ge=1, le=5000),
    ) -> JSONResponse:
        with db.connect() as con:
            rows = progress.attempts(con, course, lesson=lesson, card=card, mode=mode, wrong_only=wrong,
                                     since=since, limit=limit)
        return JSONResponse({"attempts": rows}, headers=NO_STORE)

    @api.post("/progress/{course}/{lesson}/seen")
    def post_seen(course: str, lesson: str, body: SeenIn) -> Response:
        with db.write() as con:
            progress.mark_seen(con, course, lesson, body.card)
        return Response(status_code=204, headers=NO_STORE)

    @api.put("/progress/{course}/{lesson}/position")
    def put_position(course: str, lesson: str, body: PositionIn) -> Response:
        with db.write() as con:
            progress.set_position(con, course, lesson, body.value)
        return Response(status_code=204, headers=NO_STORE)

    @api.put("/progress/{course}/{lesson}/quiz-done")
    def put_quiz_done(course: str, lesson: str, body: QuizDoneIn) -> Response:
        with db.write() as con:
            progress.set_quiz_done(con, course, lesson, body.done)
        return Response(status_code=204, headers=NO_STORE)

    @api.post("/progress/{course}/{lesson}/reset")
    def post_reset(course: str, lesson: str, body: ResetIn) -> JSONResponse:
        with db.write() as con:
            out = progress.reset(con, course, lesson, scope=body.scope, chapter=body.chapter, device=body.device.to_device())
        return JSONResponse(out, headers=NO_STORE)

    @api.post("/progress/{course}/{lesson}/upload")
    def post_upload(course: str, lesson: str, body: UploadIn) -> JSONResponse:
        with db.write() as con:
            out = progress.upload_m0(con, course, lesson, body.data, body.device.to_device())
        return JSONResponse(out, headers=NO_STORE)

    return api


def create_app(
    settings: Settings, *, check_settings: bool = True, widget_verifier: custom_widgets.Verifier | None = verify_custom_widget
) -> FastAPI:
    """Build the service. Raises `SettingsError` if the settings would expose it unprotected.

    `widget_verifier` is the browser check a custom widget passes before cards that use it can be published:
    by default the real one (headless Chromium through Playwright), which says `unavailable` where there is none.
    """
    if check_settings:
        settings.validate()
    db = Database(settings.data_dir)
    verifier = make_verifier(settings)

    mcp = build_server(db, transport="http", export_dir=settings.export_dir, widget_verifier=widget_verifier)
    nightly = exporter.nightly(db, settings.export_dir, settings.export_time) if settings.export_dir else None
    # Mounted at /mcp itself (not under a prefix), so a client that posts to `/mcp` is never redirected.
    mcp_app = mcp.streamable_http_app(
        streamable_http_path=MCP_PATH, transport_security=transport_security(loopback_only=settings.access_mode == "loopback"),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.prepare()
        if nightly:
            nightly.start()
        try:
            async with mcp.session_manager.run():
                yield
        finally:
            if nightly:
                nightly.stop()

    app = FastAPI(title="Cardinal", version=version(), lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.db = db
    app.state.mcp = mcp
    app.state.nightly = nightly
    app.router.routes.extend(mcp_app.routes)

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        ok = db.ping()
        return JSONResponse(
            {"status": "ok" if ok else "unavailable", "version": version()},
            status_code=200 if ok else 503,
            headers=NO_STORE,
        )

    @app.exception_handler(progress.NotFound)
    async def _not_found(_: Request, exc: progress.NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404, headers=NO_STORE)

    @app.exception_handler(progress.ProgressError)
    async def _bad_request(_: Request, exc: progress.ProgressError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422, headers=NO_STORE)

    if settings.access_mode == "token":

        @app.get("/pair", include_in_schema=False)
        def pair_page() -> HTMLResponse:
            return HTMLResponse(PAIR_PAGE, headers={**NO_STORE, "Referrer-Policy": "no-referrer"})

        @app.post("/api/pair", include_in_schema=False)
        def pair(body: PairIn, request: Request) -> Response:
            return pair_response(settings, body.token, _is_https(request, settings))

    web = web_dir()
    shell = Shell(web)

    @app.get("/sw.js", include_in_schema=False)
    def service_worker() -> Response:
        # Rendered per request (cheap: unchanged files are not re-hashed) so a redeploy is seen at once.
        return Response(shell.service_worker(), media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    app.include_router(build_api(db))
    app.mount("/", PlayerFiles(directory=web, html=True), name="player")
    app.add_middleware(AccessMiddleware, settings=settings, verifier=verifier)
    return app


def _is_https(request: Request, settings: Settings) -> bool:
    if settings.secure_cookies is not None:
        return settings.secure_cookies
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"
