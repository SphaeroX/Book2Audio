"""Cooperative cancellation: a `threading.Event` checked between steps and TTS chunks."""

from __future__ import annotations

import threading


class CancelledError(Exception):
    """The conversion was cancelled by the user."""

    def __init__(self) -> None:
        super().__init__("Die Umwandlung wurde abgebrochen.")


def raise_if_cancelled(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise CancelledError()
