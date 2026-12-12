"""The auto-mode choice reaches a live SSE reader during the run (Task_12 acceptance finding).

In the real web run the progress card never showed the reason: the choice was only part of
`status` messages, and those were sent only on state changes (queued, running, done). A reader
that had consumed the `running` status before the analysis finished got only `progress`
messages until the end. Now a `status` message follows the end of the analysis step.
"""

from __future__ import annotations

import threading

from book2audio.llm import FakeLLMClient
from book2audio.models import BookProfile
from book2audio.pipeline import ConvertOptions
from book2audio.rewrite import ScriptDraft
from book2audio.web.jobs import JobStatus
from tests.test_web_jobs import TIMEOUT, manager_with, settings, upload  # noqa: F401


class TwoStageFake(FakeLLMClient):
    """Holds the analysis and the script call until the test releases them."""

    def __init__(self) -> None:
        super().__init__(default_answers=True)
        self.analysis_started = threading.Event()
        self.release_analysis = threading.Event()
        self.script_started = threading.Event()
        self.release_script = threading.Event()

    def generate_structured(self, prompt, schema, **kwargs):  # type: ignore[override]
        if issubclass(schema, BookProfile):
            self.analysis_started.set()
            assert self.release_analysis.wait(TIMEOUT)
        elif issubclass(schema, ScriptDraft):
            self.script_started.set()
            assert self.release_script.wait(TIMEOUT)
        return super().generate_structured(prompt, schema, **kwargs)


def test_status_with_the_choice_follows_the_analysis_for_a_live_reader(settings, upload):  # noqa: F811
    fake = TwoStageFake()
    manager = manager_with(settings, fake)
    job = manager.submit(upload, ConvertOptions())
    try:
        assert fake.analysis_started.wait(TIMEOUT)
        items, cursor, _ = manager.messages_since(job.id, 0)
        assert [view["voice_choice"] for name, view in items if name == "status"][-1] is None

        fake.release_analysis.set()
        assert fake.script_started.wait(TIMEOUT)
        items, _, finished = manager.messages_since(job.id, cursor)

        assert finished is False
        statuses = [view for name, view in items if name == "status"]
        assert statuses, "no status message after the analysis"
        choice = statuses[-1]["voice_choice"]
        assert choice is not None and choice["reason"]
        assert statuses[-1]["status"] == "running"
    finally:
        fake.release_analysis.set()
        fake.release_script.set()
    assert manager.wait(job.id, TIMEOUT).status is JobStatus.DONE
