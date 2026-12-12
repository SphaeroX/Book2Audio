"""FastAPI application: JSON API under /api, static UI (no build step) under /."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from book2audio import __version__
from book2audio.config import MAX_UPLOAD_BYTES, Settings
from book2audio.llm import LLMClient, build_llm_client
from book2audio.web.api import ApiError, build_router, error_response
from book2audio.web.jobs import JobManager
from book2audio.web.uploads import UploadStore

STATIC_DIR = Path(__file__).parent / "static"
UPLOADS_DIR = "uploads"
JOBS_DIR = "jobs"
# Room for the multipart envelope and the option fields around the file.
FORM_OVERHEAD_BYTES = 1024 * 1024


class _UploadSizeLimit:
    """Reject POST bodies that announce more than the upload limit before they are parsed."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] == "POST":
            length = dict(scope["headers"]).get(b"content-length", b"")
            if length.isdigit() and int(length) > self.max_bytes + FORM_OVERHEAD_BYTES:
                response = error_response(
                    413,
                    "too_large",
                    f"Die Datei ist zu groß: Erlaubt sind höchstens "
                    f"{self.max_bytes / (1024 * 1024):.0f} MB.",
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app(
    settings: Settings | None = None,
    *,
    llm_factory: Callable[[Settings], LLMClient] = build_llm_client,
    max_upload_bytes: int = MAX_UPLOAD_BYTES,
) -> FastAPI:
    """Build the app. API routes are registered before the static mount, which catches `/`.

    Uploads go to `<data_dir>/uploads/<id>/`, jobs to `<data_dir>/jobs/<id>/`; folders of
    earlier server runs are removed at startup (jobs are not kept across restarts).
    """
    settings = settings or Settings()
    store = UploadStore(settings.data_dir / UPLOADS_DIR, max_bytes=max_upload_bytes)
    jobs = JobManager(settings.data_dir / JOBS_DIR, settings=settings, llm_factory=llm_factory)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        store.purge_leftovers()
        jobs.purge_leftovers()
        yield
        jobs.shutdown()

    app = FastAPI(
        title="Book2Audio",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.uploads = store
    app.state.jobs = jobs

    @app.exception_handler(ApiError)
    async def api_error(_, exc: ApiError):  # type: ignore[no-untyped-def]
        return error_response(exc.status_code, exc.code, str(exc))

    app.add_middleware(_UploadSizeLimit, max_bytes=max_upload_bytes)
    app.include_router(build_router(store, jobs, fake_mode=settings.fake_llm))
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app
