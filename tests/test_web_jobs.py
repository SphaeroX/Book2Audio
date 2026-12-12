"""Job management of the web API (`book2audio.web.jobs`, Task_10): states, progress, errors,
cancellation, one job at a time. Fake client, no network."""

from __future__ import annotations

import io
import threading
from pathlib import Path

import pytest
from pydantic import SecretStr

from book2audio.config import Settings
from book2audio.llm import FakeLLMClient, GeminiAuthError
from book2audio.models import ConversionMode
from book2audio.pipeline import STEPS, ConversionError, ConvertOptions, StepId
from book2audio.web.jobs import JobManager, JobStatus
from book2audio.web.uploads import StoredUpload, UploadStore
from tests.pdf_factory import build_text_pdf
from tests.test_fake_defaults import LONG_PARAGRAPHS

TIMEOUT = 30


class BlockingFake(FakeLLMClient):
    """Fake whose first structured call (the analysis) waits until the test releases it."""

    def __init__(self) -> None:
        super().__init__(default_answers=True)
        self.started = threading.Event()
        self.release = threading.Event()

    def generate_structured(self, prompt, schema, **kwargs):  # type: ignore[override]
        self.started.set()
        assert self.release.wait(TIMEOUT)
        return super().generate_structured(prompt, schema, **kwargs)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(fake_llm=True, data_dir=tmp_path / "data", google_api_key=None)


@pytest.fixture
def upload(tmp_path: Path, settings: Settings) -> StoredUpload:
    pdf = build_text_pdf(tmp_path / "w.pdf", LONG_PARAGRAPHS, title="Kleine Wärmelehre")
    store = UploadStore(settings.data_dir / "uploads")
    return store.save(io.BytesIO(pdf.read_bytes()), "w.pdf")


def manager_with(settings: Settings, client: FakeLLMClient | None = None, **kwargs) -> JobManager:
    factory = (
        (lambda s: client)
        if client is not None
        else (lambda s: FakeLLMClient(default_answers=True))
    )
    return JobManager(settings.data_dir / "jobs", settings=settings, llm_factory=factory, **kwargs)


def test_job_runs_to_done_with_progress_and_result(settings, upload):
    manager = manager_with(settings)

    job = manager.submit(upload, ConvertOptions())
    job = manager.wait(job.id, TIMEOUT)

    assert job.status is JobStatus.DONE
    assert job.dir == settings.data_dir / "jobs" / job.id
    assert (job.dir / job.result.audio_file).is_file()
    view = manager.view(job)
    assert view["status"] == "done"
    assert view["status_label"] == "fertig"
    assert view["percent"] == 100
    assert view["error"] is None
    assert [s["id"] for s in view["steps"]] == [s.id.value for s in STEPS]
    assert all(s["status"] == "done" for s in view["steps"])
    assert view["result"]["title"] == "Kleine Wärmelehre"
    assert view["result"]["duration_s"] > 0
    assert view["result"]["processed_chars"] <= 2500
    assert view["book"]["title"] == "Kleine Wärmelehre"
    assert view["voice_choice"]["voice"] == view["result"]["voice"]
    assert view["audio_url"] == f"/api/jobs/{job.id}/audio"
    assert view["options"]["mode"] == "audiobook"
    assert view["options"]["voice"] is None  # auto mode: nothing sent, nothing invented


def test_progress_events_follow_the_step_order(settings, upload):
    manager = manager_with(settings)

    job = manager.wait(manager.submit(upload, ConvertOptions()).id, TIMEOUT)

    steps = [e.step for e in job.events]
    order = [s.id for s in STEPS]
    assert [order.index(s) for s in steps] == sorted(order.index(s) for s in steps)
    assert job.events[-1].step is StepId.EXPORT and job.events[-1].status == "done"
    percents = [e.percent for e in job.events]
    assert percents == sorted(percents) and percents[-1] == 100


def test_podcast_job_runs_to_done(settings, upload):
    manager = manager_with(settings)

    job = manager.submit(upload, ConvertOptions(mode=ConversionMode.PODCAST))
    job = manager.wait(job.id, TIMEOUT)

    assert job.status is JobStatus.DONE
    assert job.result.audio_file.startswith("podcast.")
    assert len(manager.view(job)["result"]["speakers"]) == 2


def test_pipeline_error_gives_failed_status_with_message(settings, upload):
    failing = FakeLLMClient(error=GeminiAuthError("Der API-Schlüssel wurde abgelehnt."))
    manager = manager_with(settings, failing)

    job = manager.wait(manager.submit(upload, ConvertOptions()).id, TIMEOUT)

    assert job.status is JobStatus.FAILED
    view = manager.view(job)
    assert view["status_label"] == "Fehler"
    assert view["error"]["step"] == "analyze"
    assert view["error"]["step_label"] == "Analyse"
    assert "abgelehnt" in view["error"]["message"]
    analyze = next(s for s in view["steps"] if s["id"] == "analyze")
    assert analyze["status"] == "error"
    assert view["result"] is None
    assert job.dir.exists()  # finished steps stay


def test_unexpected_error_gives_generic_message_without_details(settings, upload, caplog):
    def runner(*args, **kwargs):
        raise RuntimeError("interner Zustand xyz")

    manager = manager_with(settings, runner=runner)

    job = manager.wait(manager.submit(upload, ConvertOptions()).id, TIMEOUT)

    assert job.status is JobStatus.FAILED
    message = manager.view(job)["error"]["message"]
    assert "Unerwarteter Fehler" in message
    assert "Traceback" not in message and "xyz" not in message
    assert "Traceback" not in caplog.text


def test_api_key_never_appears_in_error_or_log(tmp_path, upload, caplog):
    secret = "AIzaGeheimerTestSchluessel123"
    settings = Settings(data_dir=tmp_path / "data", google_api_key=SecretStr(secret))

    def runner(*args, **kwargs):
        raise ConversionError(StepId.ANALYZE, f"Fehler mit key={secret} im Text")

    def unexpected(*args, **kwargs):
        raise RuntimeError(f"boom {secret}")

    for run in (runner, unexpected):
        manager = manager_with(settings, runner=run)
        job = manager.wait(manager.submit(upload, ConvertOptions()).id, TIMEOUT)
        assert secret not in str(manager.view(job))
    assert secret not in caplog.text


def test_cancelling_a_running_job_sets_status_and_removes_folder(settings, upload):
    fake = BlockingFake()
    manager = manager_with(settings, fake)
    job = manager.submit(upload, ConvertOptions())
    assert fake.started.wait(TIMEOUT)
    assert manager.get(job.id).status is JobStatus.RUNNING

    manager.cancel(job.id)
    assert manager.view(manager.get(job.id))["cancel_requested"] is True
    fake.release.set()
    job = manager.wait(job.id, TIMEOUT)

    assert job.status is JobStatus.CANCELLED
    assert manager.view(job)["status_label"] == "abgebrochen"
    assert not job.dir.exists()


def test_only_one_job_runs_at_a_time_and_queued_jobs_can_be_cancelled(settings, upload):
    fake = BlockingFake()
    manager = manager_with(settings, fake)
    first = manager.submit(upload, ConvertOptions())
    assert fake.started.wait(TIMEOUT)

    second = manager.submit(upload, ConvertOptions())
    third = manager.submit(upload, ConvertOptions())
    assert manager.get(second.id).status is JobStatus.QUEUED
    assert manager.view(manager.get(second.id))["status_label"] == "wartet"

    manager.cancel(second.id)
    assert manager.get(second.id).status is JobStatus.CANCELLED
    fake.release.set()

    assert manager.wait(first.id, TIMEOUT).status is JobStatus.DONE
    assert manager.wait(third.id, TIMEOUT).status is JobStatus.DONE
    assert manager.get(second.id).events == []  # never started


def test_finished_job_can_be_removed(settings, upload):
    manager = manager_with(settings)
    job = manager.wait(manager.submit(upload, ConvertOptions()).id, TIMEOUT)

    manager.remove(job.id)

    assert not job.dir.exists()
    with pytest.raises(KeyError):
        manager.get(job.id)


def test_unknown_or_malformed_job_ids_raise_key_error(settings):
    manager = manager_with(settings)
    for job_id in ("f" * 32, "..", "nope"):
        with pytest.raises(KeyError):
            manager.get(job_id)


def test_messages_replay_current_state_for_late_readers(settings, upload):
    manager = manager_with(settings)
    job = manager.wait(manager.submit(upload, ConvertOptions()).id, TIMEOUT)

    items, cursor, finished = manager.messages_since(job.id, 0)

    assert finished is True
    names = [name for name, _ in items]
    assert names[0] == "status" and "progress" in names
    progress = [data for name, data in items if name == "progress"]
    assert progress[-1]["percent"] == 100
    assert manager.messages_since(job.id, cursor)[0] == []
