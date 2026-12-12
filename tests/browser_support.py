"""Helpers for browser tests and the design review (Task_11).

- `Gate` + `gated_llm_factory`: a fake LLM whose structured calls (analysis, script …) wait
  while the gate is closed, so a job stays visibly "running"; `fail_next` makes the next job
  fail in the analysis with a German message.
- `LocalServer`: the real app (`create_app`) under uvicorn in a background thread on
  127.0.0.1, fake mode, own data folder.
- `book_pdf`/`demo_pdf`: test books generated on the fly (the sample books are never used).
"""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import uvicorn

from book2audio.config import Settings
from book2audio.llm import FakeLLMClient, GeminiAuthError, LLMClient
from book2audio.web.app import create_app
from tests.pdf_factory import build_nonfiction_demo_pdf, build_text_pdf
from tests.test_fake_defaults import LONG_PARAGRAPHS

GATE_TIMEOUT_S = 60
BOOK_TITLE = "Kleine Wärmelehre"
FAIL_MESSAGE = "Der API-Schlüssel wurde abgelehnt."


class Gate:
    """Shared switch between a test and the fake LLM of the running server."""

    def __init__(self) -> None:
        self.open = threading.Event()
        self.open.set()
        self.entered = threading.Event()
        self.fail_next = False

    def close(self) -> None:
        self.entered.clear()
        self.open.clear()

    def release(self) -> None:
        self.open.set()


class GatedFake(FakeLLMClient):
    def __init__(self, gate: Gate) -> None:
        super().__init__(default_answers=True)
        self._gate = gate

    def generate_structured(self, prompt, schema, **kwargs):  # type: ignore[override]
        self._gate.entered.set()
        self._gate.open.wait(GATE_TIMEOUT_S)
        return super().generate_structured(prompt, schema, **kwargs)


def gated_llm_factory(gate: Gate):
    def factory(_: Settings) -> LLMClient:
        if gate.fail_next:
            gate.fail_next = False
            return FakeLLMClient(error=GeminiAuthError(FAIL_MESSAGE))
        return GatedFake(gate)

    return factory


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class LocalServer:
    """Run the app with uvicorn in a thread; `url` is the base URL (no trailing slash)."""

    def __init__(self, data_dir: Path, gate: Gate) -> None:
        settings = Settings(fake_llm=True, data_dir=data_dir, google_api_key=None)
        app = create_app(settings, llm_factory=gated_llm_factory(gate))
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        config = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="warning")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def start(self) -> LocalServer:
        self._thread.start()
        deadline = time.monotonic() + 20
        while not self._server.started:
            if time.monotonic() > deadline or not self._thread.is_alive():
                raise RuntimeError("Der Testserver ist nicht gestartet.")
            time.sleep(0.05)
        return self

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)


def book_pdf(folder: Path, title: str = BOOK_TITLE) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return build_text_pdf(folder / "waermelehre.pdf", LONG_PARAGRAPHS, title=title)


def demo_pdf(folder: Path) -> Path:
    """Non-fiction excerpt with a chart, a table and a vignette (figure passages)."""
    folder.mkdir(parents=True, exist_ok=True)
    return build_nonfiction_demo_pdf(folder / "sachbuch-demo.pdf")
