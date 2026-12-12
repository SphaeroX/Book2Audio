"""Background jobs of the web API: one conversion at a time, progress, errors, cancellation.

A job converts one stored upload with `pipeline.convert` (the only place that converts) into
its folder `<data>/jobs/<id>/`. Jobs live in memory only (no history across restarts) and
run one after another in a single worker thread; further jobs wait (`queued`).

States: `queued` → `running` → `done` | `failed` | `cancelled`. Cancelling a running job sets
the pipeline's cancel event (checked before every step and TTS request); once the pipeline
stops, the job is `cancelled` and its folder is removed. Error messages are the German
messages of the stages; unexpected errors get a generic message, never a traceback, and the
API key is masked in everything that is stored or logged.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from book2audio.cancel import CancelledError
from book2audio.config import ConfigError, Settings
from book2audio.llm import LLMClient, build_llm_client
from book2audio.models import ConversionResult, VoiceChoice
from book2audio.pipeline import (
    STEPS,
    VOICE_CHOICE_JSON,
    ConversionError,
    ConvertOptions,
    ProgressEvent,
    StepId,
    convert,
)
from book2audio.voices import VoiceCatalogError
from book2audio.web.uploads import ID_PATTERN, StoredUpload, purge_id_folders, remove_tree

logger = logging.getLogger(__name__)


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


STATUS_LABELS = {
    JobStatus.QUEUED: "wartet",
    JobStatus.RUNNING: "läuft",
    JobStatus.DONE: "fertig",
    JobStatus.FAILED: "Fehler",
    JobStatus.CANCELLED: "abgebrochen",
}
FINISHED = frozenset({JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED})
_STEP_LABELS = {step.id: step.label for step in STEPS}

UNEXPECTED_MESSAGE = (
    "Unerwarteter Fehler bei der Umwandlung. Bitte erneut versuchen; bleibt der Fehler, "
    "hilft das Server-Protokoll weiter."
)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    upload: StoredUpload
    options: ConvertOptions
    dir: Path
    status: JobStatus = JobStatus.QUEUED
    created_at: str = field(default_factory=_now)
    started_at: str | None = None
    finished_at: str | None = None
    events: list[ProgressEvent] = field(default_factory=list)
    # SSE messages in order: ("status", None) = state change, ("progress", event JSON)
    messages: list[tuple[str, dict[str, Any] | None]] = field(default_factory=list)
    error: dict[str, Any] | None = None
    result: ConversionResult | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    step_started: dict[StepId, float] = field(default_factory=dict)
    step_seconds: dict[StepId, float] = field(default_factory=dict)
    started_monotonic: float | None = None
    finished_monotonic: float | None = None
    voice_choice: VoiceChoice | None = None

    @property
    def finished(self) -> bool:
        return self.status in FINISHED


Runner = Callable[..., ConversionResult]


class JobManager:
    """In-memory jobs with a single worker thread (at most one conversion at a time)."""

    def __init__(
        self,
        root: Path,
        *,
        settings: Settings,
        llm_factory: Callable[[Settings], LLMClient] = build_llm_client,
        runner: Runner = convert,
    ) -> None:
        self.root = Path(root)
        self._settings = settings
        self._llm_factory = llm_factory
        self._runner = runner
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._worker: threading.Thread | None = None

    # --- public API ----------------------------------------------------------------------

    def submit(self, upload: StoredUpload, options: ConvertOptions) -> Job:
        job_id = uuid.uuid4().hex
        job = Job(id=job_id, upload=upload, options=options, dir=self.root / job_id)
        with self._lock:
            self._jobs[job_id] = job
            job.messages.append(("status", None))
            self._ensure_worker()
        self._queue.put(job_id)
        logger.info("Job %s queued (upload %s, mode %s)", job_id, upload.id, options.mode.value)
        return job

    def get(self, job_id: str) -> Job:
        if not ID_PATTERN.match(job_id or ""):
            raise KeyError(job_id)
        with self._lock:
            return self._jobs[job_id]

    def cancel(self, job_id: str) -> Job:
        """Cancel a queued (at once) or running job (as soon as the pipeline stops)."""
        with self._lock:
            job = self.get(job_id)
            if job.status is JobStatus.QUEUED:
                job.cancel_event.set()
                self._finish(job, JobStatus.CANCELLED)
                remove_tree(job.dir)
            elif job.status is JobStatus.RUNNING and not job.cancel_event.is_set():
                job.cancel_event.set()
                job.messages.append(("status", None))
                self._changed.notify_all()
                logger.info("Job %s: cancellation requested", job_id)
            return job

    def remove(self, job_id: str) -> None:
        """Forget a finished job and delete its folder."""
        with self._lock:
            job = self.get(job_id)
            if not job.finished:
                raise ValueError("Der Auftrag läuft noch.")
            del self._jobs[job_id]
        remove_tree(job.dir)

    def wait(self, job_id: str, timeout: float | None = None) -> Job:
        with self._changed:
            job = self.get(job_id)
            self._changed.wait_for(lambda: job.finished, timeout)
            return job

    def messages_since(
        self, job_id: str, cursor: int
    ) -> tuple[list[tuple[str, dict[str, Any]]], int, bool]:
        """New SSE messages after `cursor` (status messages carry the current view)."""
        with self._lock:
            job = self.get(job_id)
            new = job.messages[cursor:]
            items = [(name, data if data is not None else self.view(job)) for name, data in new]
            return items, len(job.messages), job.finished

    def snapshot(self, job_id: str) -> tuple[dict[str, Any], int, bool]:
        """Current view, message cursor and finished flag in one step (start of an SSE stream)."""
        with self._lock:
            job = self.get(job_id)
            return self.view(job), len(job.messages), job.finished

    def uses_upload(self, upload_id: str) -> bool:
        """True while a queued or running job reads this upload."""
        with self._lock:
            return any(j.upload.id == upload_id and not j.finished for j in self._jobs.values())

    def shutdown(self) -> None:
        with self._lock:
            for job in self._jobs.values():
                if not job.finished:
                    job.cancel_event.set()
        self._queue.put(None)

    def purge_leftovers(self) -> None:
        """Remove job folders of earlier server runs (only ID-shaped folder names)."""
        purge_id_folders(self.root)

    def view(self, job: Job) -> dict[str, Any]:
        """JSON view of a job for `GET /api/jobs/{id}` and the SSE stream."""
        with self._lock:
            current = job.events[-1] if job.events else None
            done = job.status is JobStatus.DONE
            base = f"/api/jobs/{job.id}"
            return {
                "id": job.id,
                "status": job.status.value,
                "status_label": STATUS_LABELS[job.status],
                "upload_id": job.upload.id,
                "file_name": job.upload.file_name,
                "options": job.options.model_dump(mode="json", exclude={"output_dir"}),
                "created_at": job.created_at,
                "started_at": job.started_at,
                "finished_at": job.finished_at,
                "elapsed_s": self._elapsed(job),
                "cancel_requested": job.cancel_event.is_set(),
                "step": current.step.value if current else None,
                "percent": 100 if done else (current.percent if current else 0),
                "progress": current.model_dump(mode="json") if current else None,
                "steps": self._steps(job),
                "book": job.upload.book.model_dump(mode="json"),
                "voice_choice": self._voice_choice(job),
                "error": job.error,
                "result": job.result.model_dump(mode="json") if job.result else None,
                "status_url": base,
                "events_url": f"{base}/events",
                "audio_url": f"{base}/audio" if done else None,
                "download_url": f"{base}/audio?download=1" if done else None,
                "script_url": f"{base}/script" if done else None,
            }

    # --- worker --------------------------------------------------------------------------

    def _ensure_worker(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._work, name="book2audio-jobs", daemon=True)
            self._worker.start()

    def _work(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None or job.status is not JobStatus.QUEUED:
                    continue
                job.status = JobStatus.RUNNING
                job.started_at = _now()
                job.started_monotonic = time.monotonic()
                job.messages.append(("status", None))
                self._changed.notify_all()
            self._run(job)

    def _run(self, job: Job) -> None:
        status, error, result = JobStatus.FAILED, None, None
        try:
            client = self._llm_factory(self._settings)
            result = self._runner(
                job.upload.path,
                job.options.model_copy(update={"output_dir": job.dir}),
                lambda event: self._on_progress(job, event),
                client=client,
                settings=self._settings,
                cancel=job.cancel_event,
            )
            status = JobStatus.DONE
        except CancelledError:
            status = JobStatus.CANCELLED
        except ConversionError as exc:
            error = self._error(exc.step, str(exc))
        except (ConfigError, VoiceCatalogError) as exc:
            error = self._error(self._current_step(job), str(exc))
        except Exception as exc:
            logger.error(
                "Job %s: unexpected %s: %s", job.id, type(exc).__name__, self._redact(str(exc))
            )
            error = self._error(self._current_step(job), UNEXPECTED_MESSAGE)
        if job.cancel_event.is_set():
            status, error, result = JobStatus.CANCELLED, None, None
            remove_tree(job.dir)  # before the state is announced
        with self._lock:
            job.error = error
            job.result = result
            self._finish(job, status)
        logger.info("Job %s finished: %s", job.id, status.value)

    def _on_progress(self, job: Job, event: ProgressEvent) -> None:
        with self._lock:
            now = time.monotonic()
            job.step_started.setdefault(event.step, now)
            if event.status == "done":
                job.step_seconds[event.step] = round(now - job.step_started[event.step], 2)
            job.events.append(event)
            job.messages.append(("progress", event.model_dump(mode="json")))
            if event.step is StepId.ANALYZE and event.status == "done":
                # The voice choice is known now: a status message hands the full view
                # (with `voice_choice`) to readers that are already past the start (Task_12).
                job.messages.append(("status", None))
            self._changed.notify_all()

    def _finish(self, job: Job, status: JobStatus) -> None:
        job.status = status
        job.finished_at = _now()
        job.finished_monotonic = time.monotonic()
        job.messages.append(("status", None))
        self._changed.notify_all()

    # --- helpers -------------------------------------------------------------------------

    def _redact(self, text: str) -> str:
        key = self._settings.google_api_key
        secret = key.get_secret_value().strip() if key else ""
        return text.replace(secret, "***") if secret else text

    def _error(self, step: StepId | None, message: str) -> dict[str, Any]:
        return {
            "step": step.value if step else None,
            "step_label": _STEP_LABELS[step] if step else None,
            "message": self._redact(message),
        }

    @staticmethod
    def _current_step(job: Job) -> StepId:
        return job.events[-1].step if job.events else StepId.EXTRACT

    @staticmethod
    def _elapsed(job: Job) -> float | None:
        if job.started_monotonic is None:
            return None
        end = job.finished_monotonic or time.monotonic()
        return round(end - job.started_monotonic, 2)

    def _steps(self, job: Job) -> list[dict[str, Any]]:
        latest: dict[StepId, ProgressEvent] = {}
        for event in job.events:
            latest[event.step] = event
        failed_step = job.error["step"] if job.error else None
        steps = []
        for index, step in enumerate(STEPS, start=1):
            event = latest.get(step.id)
            if failed_step == step.id.value:
                status = "error"
            elif event is None:
                status = "waiting"
            else:
                status = event.status
            seconds = job.step_seconds.get(step.id)
            if seconds is None and status == "running" and step.id in job.step_started:
                seconds = round(time.monotonic() - job.step_started[step.id], 2)
            steps.append(
                {
                    "id": step.id.value,
                    "label": step.label,
                    "index": index,
                    "status": status,
                    "detail": event.detail if event else None,
                    "seconds": seconds,
                }
            )
        return steps

    def _voice_choice(self, job: Job) -> dict[str, Any] | None:
        if job.voice_choice is None:
            path = job.dir / VOICE_CHOICE_JSON
            if path.is_file() and job.status is not JobStatus.CANCELLED:
                try:
                    job.voice_choice = VoiceChoice.load(path)
                except (OSError, ValueError):
                    return None
        return job.voice_choice.model_dump(mode="json") if job.voice_choice else None
