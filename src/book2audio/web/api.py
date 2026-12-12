"""JSON API under /api: options, uploads, jobs, progress (SSE), audio, script, cancel.

Error responses always have the form `{"detail": "<German message>", "code": "<id>"}`.
The reference with all fields is `docs/api.md`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile

from book2audio.models import (
    FIGURE_CATEGORY_LABELS,
    ROLE_LABELS,
    SEGMENT_LABELS,
    ConversionMode,
    OutputFormat,
)
from book2audio.pipeline import (
    FIGURES_JSON,
    PODCAST_SCRIPT_JSON,
    PODCAST_SCRIPT_MD,
    SCRIPT_JSON,
    SCRIPT_MD,
    STEPS,
    ConvertOptions,
    check_options,
)
from book2audio.voices import VoiceCatalogError, catalog
from book2audio.web.jobs import Job, JobManager, JobStatus
from book2audio.web.uploads import (
    ACCEPTED_EXTENSIONS,
    StoredUpload,
    UploadError,
    UploadStore,
    safe_stem,
)

logger = logging.getLogger(__name__)

MODES = [
    {"id": ConversionMode.AUDIOBOOK.value, "label": "Hörbuch"},
    {"id": ConversionMode.PODCAST.value, "label": "Podcast"},
]
FORMATS = [
    {"id": OutputFormat.MP3.value, "label": "MP3"},
    {"id": OutputFormat.WAV.value, "label": "WAV"},
]
MEDIA_TYPES = {OutputFormat.MP3.value: "audio/mpeg", OutputFormat.WAV.value: "audio/wav"}
AUTO_DESCRIPTION = (
    "Standard: Ohne Angabe von Stimme und Stil wählt Book2Audio beides passend zu Inhalt und "
    "Ton des Buchs und begründet die Wahl. Eine einzelne Angabe legt nur ihren Teil fest."
)
_TRUE = {"true", "1", "on", "yes", "ja"}
_FALSE = {"false", "0", "off", "no", "nein"}
SSE_POLL_S = 0.1
SSE_PING_S = 15.0


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"detail": message, "code": code}, status_code=status_code)


def _not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"{what} wurde nicht gefunden.")


def build_router(store: UploadStore, jobs: JobManager, *, fake_mode: bool) -> APIRouter:
    api = APIRouter(prefix="/api")

    def get_upload(upload_id: str) -> StoredUpload:
        try:
            return store.get(upload_id)
        except KeyError:
            raise _not_found("Die hochgeladene Datei") from None

    def get_job(job_id: str) -> Job:
        try:
            return jobs.get(job_id)
        except KeyError:
            raise _not_found("Der Auftrag") from None

    def finished_job(job_id: str) -> Job:
        job = get_job(job_id)
        if job.status is not JobStatus.DONE or job.result is None:
            raise ApiError(409, "not_ready", "Das Ergebnis ist noch nicht fertig.")
        return job

    async def save_upload(file: Any) -> StoredUpload:
        if not isinstance(file, UploadFile):
            raise ApiError(400, "missing_file", "Es wurde keine Datei hochgeladen (Feld „file“).")
        try:
            return await run_in_threadpool(store.save, file.file, file.filename)
        except UploadError as exc:
            raise ApiError(exc.status_code, exc.code, str(exc)) from None

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/options")
    def options() -> dict[str, Any]:
        voices = catalog()
        return {
            "max_upload_bytes": store.max_bytes,
            "accepted_extensions": list(ACCEPTED_EXTENSIONS),
            "modes": MODES,
            "default_mode": ConversionMode.AUDIOBOOK.value,
            "formats": FORMATS,
            "default_format": OutputFormat.MP3.value,
            "auto": {"default": True, "description": AUTO_DESCRIPTION},
            "voices": voices["voices"],
            "styles": voices["styles"],
            "manual_defaults": {"voice": voices["default_voice"], "style": voices["default_style"]},
            "max_style_chars": voices["max_style_chars"],
            "steps": [{"id": s.id.value, "label": s.label, "weight": s.weight} for s in STEPS],
            "segment_labels": {k.value: v for k, v in SEGMENT_LABELS.items()},
            "figure_category_labels": {k.value: v for k, v in FIGURE_CATEGORY_LABELS.items()},
            "role_labels": {k.value: v for k, v in ROLE_LABELS.items()},
            "fake_mode": fake_mode,
        }

    @api.post("/uploads", status_code=201)
    async def create_upload(request: Request) -> dict[str, Any]:
        form = await request.form()
        return (await save_upload(form.get("file"))).view()

    @api.get("/uploads/{upload_id}")
    def read_upload(upload_id: str) -> dict[str, Any]:
        return get_upload(upload_id).view()

    @api.delete("/uploads/{upload_id}", status_code=204)
    def delete_upload(upload_id: str) -> Response:
        upload = get_upload(upload_id)
        if jobs.uses_upload(upload.id):
            raise ApiError(409, "in_use", "Die Datei wird gerade von einem Auftrag verwendet.")
        store.delete(upload.id)
        return Response(status_code=204)

    @api.post("/jobs", status_code=201)
    async def create_job(request: Request) -> dict[str, Any]:
        form = await request.form()
        options = parse_options(form)
        upload_id = _text(form, "upload_id")
        if upload_id is not None:
            upload = get_upload(upload_id)
        elif form.get("file") is not None:
            upload = await save_upload(form.get("file"))
        else:
            raise ApiError(
                400,
                "missing_file",
                "Es wurde weder eine Datei (Feld „file“) noch eine Upload-ID (Feld „upload_id“) "
                "angegeben.",
            )
        job = jobs.submit(upload, options)
        return jobs.view(job)

    @api.get("/jobs/{job_id}")
    def read_job(job_id: str) -> dict[str, Any]:
        return jobs.view(get_job(job_id))

    @api.delete("/jobs/{job_id}")
    def delete_job(job_id: str) -> Response:
        job = get_job(job_id)
        if job.finished:
            jobs.remove(job.id)
            return Response(status_code=204)
        job = jobs.cancel(job.id)
        status = 200 if job.finished else 202
        return JSONResponse(jobs.view(job), status_code=status)

    @api.get("/jobs/{job_id}/events")
    async def job_events(job_id: str, request: Request) -> StreamingResponse:
        get_job(job_id)
        return StreamingResponse(
            _event_stream(jobs, job_id, request),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @api.get("/jobs/{job_id}/audio")
    def job_audio(job_id: str, download: bool = False) -> FileResponse:
        job = finished_job(job_id)
        result = job.result
        assert result is not None
        path = job.dir / result.audio_file
        if not path.is_file():
            raise _not_found("Die Audiodatei")
        suffix = "-podcast" if result.mode is ConversionMode.PODCAST else ""
        name = f"{safe_stem(job.upload.file_name)}{suffix}.{result.output_format.value}"
        return FileResponse(
            path,
            media_type=MEDIA_TYPES[result.output_format.value],
            filename=name,
            content_disposition_type="attachment" if download else "inline",
        )

    @api.get("/jobs/{job_id}/script")
    def job_script(job_id: str, format: str = "json") -> Response:
        job = finished_job(job_id)
        podcast = job.options.mode is ConversionMode.PODCAST
        if format == "md":
            path = job.dir / (PODCAST_SCRIPT_MD if podcast else SCRIPT_MD)
            if not path.is_file():
                raise _not_found("Das Skript")
            return Response(
                path.read_text(encoding="utf-8"), media_type="text/markdown; charset=utf-8"
            )
        if format != "json":
            raise ApiError(422, "invalid_format", "Erlaubt sind format=json oder format=md.")
        path = job.dir / (PODCAST_SCRIPT_JSON if podcast else SCRIPT_JSON)
        if not path.is_file():
            raise _not_found("Das Skript")
        figures = job.dir / FIGURES_JSON
        return JSONResponse(
            {
                "mode": job.options.mode.value,
                "kind": "podcast_script" if podcast else "script",
                "script": json.loads(path.read_text(encoding="utf-8")),
                "figures": json.loads(figures.read_text(encoding="utf-8"))
                if figures.is_file()
                else None,
            }
        )

    return api


# --- options parsing -----------------------------------------------------------------------


def _text(form: FormData, name: str) -> str | None:
    value = form.get(name)
    if value is None or isinstance(value, UploadFile):
        return None
    return str(value).strip() or None


def _invalid(message: str) -> ApiError:
    return ApiError(422, "invalid_options", message)


def _max_chars(form: FormData) -> int | None:
    """Optional limit of a job (`max_chars`, Task_14); missing = the whole book."""
    text = _text(form, "max_chars")
    if text is None:
        return None
    if not text.isdigit() or int(text) < 1:
        raise _invalid(
            f"Ungültige Zeichengrenze „{text}“: eine ganze Zahl ab 1 oder leer (ganzes Buch)."
        )
    return int(text)


def parse_options(form: FormData) -> ConvertOptions:
    """Build `ConvertOptions` from form fields; missing voice/style stay `None` (auto mode).

    Only the known fields are read – `max_chars` optionally limits the run (Task_14); there
    is no field for the output folder. Raises `ApiError` 422 with a German message for
    invalid values.
    """
    mode = (_text(form, "mode") or ConversionMode.AUDIOBOOK.value).lower()
    if mode not in {m["id"] for m in MODES}:
        raise _invalid(
            f"Unbekannter Modus „{mode}“. Erlaubt sind audiobook (Hörbuch) und podcast (Podcast)."
        )
    fmt = (_text(form, "output_format") or _text(form, "format") or "mp3").lower()
    if fmt not in MEDIA_TYPES:
        raise _invalid(f"Unbekanntes Format „{fmt}“. Erlaubt sind mp3 und wav.")
    auto_text = _text(form, "auto")
    if auto_text is None or auto_text.lower() in _TRUE:
        auto = True
    elif auto_text.lower() in _FALSE:
        auto = False
    else:
        raise _invalid(f"Ungültiger Wert für den Auto-Mode („{auto_text}“): true oder false.")
    try:
        options = ConvertOptions(
            mode=ConversionMode(mode),
            auto=auto,
            voice=_text(form, "voice"),
            second_voice=_text(form, "second_voice"),
            style=_text(form, "style"),
            output_format=OutputFormat(fmt),
            max_chars=_max_chars(form),
        )
    except ValidationError as exc:
        error = exc.errors()[0]
        cause = error.get("ctx", {}).get("error")
        raise _invalid(str(cause) if cause else error["msg"]) from None
    try:
        check_options(options)
    except VoiceCatalogError as exc:
        raise _invalid(str(exc)) from None
    return options


# --- server-sent events ----------------------------------------------------------------------


def _sse(name: str, data: dict[str, Any], event_id: int) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {name}\nid: {event_id}\ndata: {payload}\n\n"


async def _event_stream(jobs: JobManager, job_id: str, request: Request) -> AsyncIterator[str]:
    """`status` (current state) at once, then `progress` per step event, finally `end`."""
    try:
        view, cursor, finished = jobs.snapshot(job_id)
    except KeyError:
        return
    yield _sse("status", view, cursor)
    last_sent = time.monotonic()
    while not finished:
        await asyncio.sleep(SSE_POLL_S)
        if await request.is_disconnected():
            return
        try:
            items, cursor, finished = jobs.messages_since(job_id, cursor)
        except KeyError:  # the job was deleted meanwhile
            return
        for name, data in items:
            yield _sse(name, data, cursor)
            last_sent = time.monotonic()
        if not items and time.monotonic() - last_sent > SSE_PING_S:
            yield ": ping\n\n"
            last_sent = time.monotonic()
    try:
        yield _sse("end", jobs.view(jobs.get(job_id)), cursor)
    except KeyError:
        return
