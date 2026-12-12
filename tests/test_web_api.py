"""HTTP API under /api (Task_10): options, uploads, jobs, SSE progress, audio, script, cancel.

Runs the real pipeline in the fake mode (`FakeLLMClient` with default answers): no network,
no costs. Every test uses its own data directory.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from book2audio.config import Settings
from book2audio.llm import FakeLLMClient, GeminiAuthError
from book2audio.pipeline import STEPS
from book2audio.web.app import create_app
from tests.pdf_factory import build_text_pdf
from tests.test_fake_defaults import LONG_PARAGRAPHS
from tests.test_web_jobs import TIMEOUT, BlockingFake


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(fake_llm=True, data_dir=tmp_path / "data", google_api_key=None)


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def pdf_bytes(tmp_path: Path) -> bytes:
    path = build_text_pdf(tmp_path / "w.pdf", LONG_PARAGRAPHS, title="Kleine Wärmelehre")
    return path.read_bytes()


def pdf_file(content: bytes, name: str = "Kleine Wärmelehre.pdf") -> dict:
    return {"file": (name, content, "application/pdf")}


def wait_done(client: TestClient, job_id: str, timeout: float = TIMEOUT) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        view = client.get(f"/api/jobs/{job_id}").json()
        if view["status"] in ("done", "failed", "cancelled"):
            return view
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} wurde nicht fertig")


def start_job(client: TestClient, pdf_bytes: bytes, **fields: str) -> dict:
    response = client.post("/api/jobs", files=pdf_file(pdf_bytes), data=fields)
    assert response.status_code == 201, response.text
    return response.json()


def read_sse(client: TestClient, job_id: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    with client.stream("GET", f"/api/jobs/{job_id}/events") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        name, data = None, []
        for line in response.iter_lines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
            elif line == "" and name:
                events.append((name, json.loads("\n".join(data))))
                name, data = None, []
    return events


# --- options ---------------------------------------------------------------------------------


def test_options_describe_limits_modes_formats_voices_and_auto_default(client: TestClient):
    options = client.get("/api/options").json()

    assert "max_source_chars" not in options
    assert options["max_upload_bytes"] == 50 * 1024 * 1024
    assert options["accepted_extensions"] == [".pdf", ".epub", ".mobi", ".azw"]
    assert options["auto"]["default"] is True
    assert options["auto"]["description"]
    assert [m["id"] for m in options["modes"]] == ["audiobook", "podcast"]
    assert options["default_mode"] == "audiobook"
    assert [f["id"] for f in options["formats"]] == ["mp3", "wav"]
    assert options["default_format"] == "mp3"
    assert len(options["voices"]) >= 30
    assert {"id", "name", "description"} <= set(options["voices"][0])
    assert [s["id"] for s in options["styles"]][:2] == ["sachlich-klar", "warm-erzählend"]
    assert options["manual_defaults"] == {"voice": "Kore", "style": "warm-erzählend"}
    assert options["max_style_chars"] == 200
    assert [s["id"] for s in options["steps"]] == [s.id.value for s in STEPS]
    assert options["segment_labels"]["figure"] == "Abbildung"
    assert options["role_labels"] == {"host": "Gastgeber", "expert": "Fachperson"}
    assert options["fake_mode"] is True


# --- uploads ---------------------------------------------------------------------------------


def test_upload_returns_book_summary_with_character_counts(client: TestClient, pdf_bytes: bytes):
    response = client.post("/api/uploads", files=pdf_file(pdf_bytes, "../../Wärme.pdf"))

    assert response.status_code == 201
    upload = response.json()
    assert len(upload["upload_id"]) == 32
    assert upload["file_name"] == "Wärme.pdf"
    assert upload["format"] == "pdf"
    assert upload["book"]["title"] == "Kleine Wärmelehre"
    assert "max_source_chars" not in upload["book"]
    assert 0 < upload["book"]["body_chars"] <= upload["book"]["total_chars"]
    assert client.get(f"/api/uploads/{upload['upload_id']}").json() == upload


def test_wrong_file_type_is_415_with_german_message(client: TestClient):
    response = client.post("/api/uploads", files={"file": ("notes.docx", b"PK\x03\x04", "x/y")})

    assert response.status_code == 415
    body = response.json()
    assert body["code"] == "unsupported_type"
    assert "PDF, EPUB oder MOBI" in body["detail"]


def test_content_that_does_not_match_the_extension_is_415(client: TestClient):
    response = client.post("/api/uploads", files=pdf_file(b"Nur Text.", "buch.pdf"))

    assert response.status_code == 415
    assert "passt nicht" in response.json()["detail"]


def test_too_large_upload_is_413(settings: Settings, pdf_bytes: bytes):
    with TestClient(create_app(settings, max_upload_bytes=1000)) as small:
        response = small.post("/api/uploads", files=pdf_file(pdf_bytes))
        job = small.post("/api/jobs", files=pdf_file(pdf_bytes))

    assert response.status_code == 413
    assert response.json()["code"] == "too_large"
    assert "MB" in response.json()["detail"]
    assert job.status_code == 413


def test_unreadable_book_is_422(client: TestClient):
    response = client.post("/api/uploads", files=pdf_file(b"%PDF-1.7\nkaputt", "kaputt.pdf"))

    assert response.status_code == 422
    assert response.json()["code"] == "unreadable_book"


def test_missing_file_is_400(client: TestClient):
    response = client.post("/api/uploads", data={"x": "1"})

    assert response.status_code == 400
    assert response.json()["detail"]


def test_upload_can_be_deleted(client: TestClient, pdf_bytes: bytes, settings: Settings):
    upload_id = client.post("/api/uploads", files=pdf_file(pdf_bytes)).json()["upload_id"]

    assert client.delete(f"/api/uploads/{upload_id}").status_code == 204
    assert client.get(f"/api/uploads/{upload_id}").status_code == 404
    assert not (settings.data_dir / "uploads" / upload_id).exists()


# --- jobs: full fake runs ------------------------------------------------------------------


def test_fake_audiobook_job_runs_to_done_and_serves_audio_with_ranges(
    client: TestClient, pdf_bytes: bytes
):
    job = start_job(client, pdf_bytes)

    assert job["status"] in ("queued", "running", "done")
    assert job["options"]["voice"] is None and job["options"]["style"] is None
    view = wait_done(client, job["id"])
    assert view["status"] == "done", view["error"]
    assert view["percent"] == 100
    result = view["result"]
    assert result["mode"] == "audiobook"
    assert result["title"] == "Kleine Wärmelehre"
    assert result["auto"] is True and result["choice_reason"]
    assert 0 < result["processed_chars"] <= result["total_chars"]
    assert result["duration_s"] > 0

    audio = client.get(view["audio_url"])
    assert audio.status_code == 200
    assert audio.headers["content-type"] == "audio/mpeg"
    assert audio.headers["accept-ranges"] == "bytes"
    assert audio.headers["content-disposition"].startswith("inline")
    assert audio.content[:3] == b"ID3"

    partial = client.get(view["audio_url"], headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206
    assert len(partial.content) == 100
    assert partial.headers["content-range"].startswith("bytes 0-99/")

    download = client.get(view["download_url"])
    assert download.status_code == 200
    assert download.headers["content-disposition"].startswith("attachment")
    assert ".mp3" in download.headers["content-disposition"]

    script = client.get(view["script_url"]).json()
    assert script["mode"] == "audiobook"
    assert script["kind"] == "script"
    assert script["script"]["segments"][0]["kind"] == "announcement"
    assert script["figures"]["notes"] == []
    markdown = client.get(view["script_url"], params={"format": "md"})
    assert markdown.status_code == 200
    assert markdown.headers["content-type"].startswith("text/markdown")


def test_fake_podcast_job_via_upload_id_runs_to_done(client: TestClient, pdf_bytes: bytes):
    upload_id = client.post("/api/uploads", files=pdf_file(pdf_bytes)).json()["upload_id"]

    response = client.post(
        "/api/jobs", data={"upload_id": upload_id, "mode": "podcast", "output_format": "wav"}
    )

    assert response.status_code == 201, response.text
    view = wait_done(client, response.json()["id"])
    assert view["status"] == "done", view["error"]
    result = view["result"]
    assert result["mode"] == "podcast"
    assert result["audio_file"] == "podcast.wav"
    assert [s["role"] for s in result["speakers"]] == ["host", "expert"]
    assert result["voice"] != result["second_voice"]
    audio = client.get(view["audio_url"])
    assert audio.headers["content-type"] in ("audio/wav", "audio/x-wav")
    assert audio.content[:4] == b"RIFF"
    script = client.get(view["script_url"]).json()
    assert script["kind"] == "podcast_script"
    assert len(script["script"]["turns"]) >= 6


def test_manual_choices_are_passed_through(client: TestClient, pdf_bytes: bytes):
    job = start_job(client, pdf_bytes, voice="Puck", style="lebendig", auto="false")

    view = wait_done(client, job["id"])

    assert view["options"]["voice"] == "Puck"
    assert view["options"]["auto"] is False
    assert view["result"]["voice"] == "Puck"
    assert view["result"]["style"] == "lebendig"
    assert view["result"]["choice_source"] == "manual"


def test_jobs_convert_the_whole_book_by_default(client: TestClient, tmp_path: Path):
    long_pdf = build_text_pdf(tmp_path / "lang.pdf", LONG_PARAGRAPHS * 12).read_bytes()

    view = wait_done(client, start_job(client, long_pdf)["id"])

    assert view["options"]["max_chars"] is None
    assert view["result"]["processed_chars"] > 2500


def test_max_chars_limits_a_job(client: TestClient, tmp_path: Path):
    long_pdf = build_text_pdf(tmp_path / "lang.pdf", LONG_PARAGRAPHS * 12).read_bytes()

    view = wait_done(client, start_job(client, long_pdf, max_chars="2500")["id"])

    assert view["options"]["max_chars"] == 2500
    assert view["result"]["processed_chars"] <= 2500 < view["result"]["total_chars"]


# --- jobs: validation errors ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "fragment"),
    [
        ({"voice": "Gibtsnicht"}, "Gibtsnicht"),
        ({"mode": "podcast", "voice": "Kore", "second_voice": "Kore"}, "verschiedene"),
        ({"second_voice": "Kore"}, "Podcast"),
        ({"mode": "radio"}, "Modus"),
        ({"output_format": "ogg"}, "Format"),
        ({"auto": "vielleicht"}, "Auto"),
        ({"style": "x" * 201}, "200"),
        ({"max_chars": "0"}, "Zeichen"),
        ({"max_chars": "viele"}, "Zeichen"),
    ],
)
def test_invalid_options_are_422_with_german_message(
    client: TestClient, pdf_bytes: bytes, fields: dict, fragment: str
):
    response = client.post("/api/jobs", files=pdf_file(pdf_bytes), data=fields)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_options"
    assert fragment in body["detail"]


def test_job_without_file_or_upload_is_400(client: TestClient):
    response = client.post("/api/jobs", data={"mode": "audiobook"})

    assert response.status_code == 400


def test_job_with_unknown_upload_is_404(client: TestClient):
    response = client.post("/api/jobs", data={"upload_id": "0" * 32})

    assert response.status_code == 404


def test_job_with_wrong_file_type_is_415(client: TestClient):
    response = client.post("/api/jobs", files={"file": ("a.txt", b"hallo", "text/plain")})

    assert response.status_code == 415


@pytest.mark.parametrize(
    ("method", "suffix"),
    [("get", ""), ("get", "/events"), ("get", "/audio"), ("get", "/script"), ("delete", "")],
)
def test_unknown_job_is_404(client: TestClient, method: str, suffix: str):
    for job_id in ("f" * 32, "nicht-da"):
        response = getattr(client, method)(f"/api/jobs/{job_id}{suffix}")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"


# --- pipeline errors and cancellation ------------------------------------------------------


def test_pipeline_error_gives_failed_status_with_message(settings: Settings, pdf_bytes: bytes):
    failing = FakeLLMClient(error=GeminiAuthError("Der API-Schlüssel wurde abgelehnt."))
    with TestClient(create_app(settings, llm_factory=lambda s: failing)) as client:
        view = wait_done(client, start_job(client, pdf_bytes)["id"])
        audio = client.get(f"/api/jobs/{view['id']}/audio")

    assert view["status"] == "failed"
    assert view["status_label"] == "Fehler"
    assert view["error"]["step"] == "analyze"
    assert "abgelehnt" in view["error"]["message"]
    assert audio.status_code == 409
    assert audio.json()["code"] == "not_ready"


def test_cancelling_a_running_job_sets_status_and_cleans_up(settings: Settings, pdf_bytes: bytes):
    fake = BlockingFake()
    with TestClient(create_app(settings, llm_factory=lambda s: fake)) as client:
        job = start_job(client, pdf_bytes)
        assert fake.started.wait(TIMEOUT)

        response = client.delete(f"/api/jobs/{job['id']}")
        assert response.status_code == 202
        assert response.json()["cancel_requested"] is True
        fake.release.set()
        view = wait_done(client, job["id"])

    assert view["status"] == "cancelled"
    assert view["status_label"] == "abgebrochen"
    assert not (settings.data_dir / "jobs" / job["id"]).exists()


def test_deleting_a_finished_job_removes_it(client: TestClient, pdf_bytes: bytes, settings):
    view = wait_done(client, start_job(client, pdf_bytes)["id"])

    assert client.delete(f"/api/jobs/{view['id']}").status_code == 204
    assert client.get(f"/api/jobs/{view['id']}").status_code == 404
    assert not (settings.data_dir / "jobs" / view["id"]).exists()


# --- server-sent events ----------------------------------------------------------------------


def test_event_stream_delivers_steps_in_order_and_ends(settings: Settings, pdf_bytes: bytes):
    fake = BlockingFake()
    with TestClient(create_app(settings, llm_factory=lambda s: fake)) as client:
        job = start_job(client, pdf_bytes)
        assert fake.started.wait(TIMEOUT)
        threading.Timer(0.3, fake.release.set).start()  # release once the stream is open
        events = read_sse(client, job["id"])

    names = [name for name, _ in events]
    assert names[0] == "status"
    assert names[-1] == "end"
    assert events[-1][1]["status"] == "done"
    progress = [data for name, data in events if name == "progress"]
    order = [s.id.value for s in STEPS]
    seen = list(dict.fromkeys(p["step"] for p in progress))
    assert seen == [s for s in order if s in seen] and seen[-1] == "export"
    assert "speech" in seen
    assert progress[-1]["status"] == "done" and progress[-1]["percent"] == 100
    assert {"step", "label", "index", "total", "status", "percent", "detail"} <= set(progress[0])


def test_late_client_gets_current_state_at_once(client: TestClient, pdf_bytes: bytes):
    view = wait_done(client, start_job(client, pdf_bytes)["id"])

    events = read_sse(client, view["id"])

    assert [name for name, _ in events] == ["status", "end"]
    snapshot = events[0][1]
    assert snapshot["status"] == "done"
    assert all(step["status"] == "done" for step in snapshot["steps"])
    assert events[1][1]["result"]["audio_file"] == "audiobook.mp3"


def test_static_shell_is_still_served(client: TestClient):
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok"}
