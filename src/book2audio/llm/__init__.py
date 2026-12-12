"""Gemini access: real client, fake client and their shared interface."""

from __future__ import annotations

from book2audio.config import Settings
from book2audio.llm.client import (
    MAX_DIALOGUE_SPEAKERS,
    GeminiClient,
    ImageInput,
    LLMClient,
    SpeechTurn,
    check_dialogue,
)
from book2audio.llm.errors import (
    GeminiAuthError,
    GeminiEmptyResponseError,
    GeminiError,
    GeminiInvalidResponseError,
    GeminiModelNotFoundError,
    GeminiRequestError,
    GeminiUnavailableError,
    InvalidAnswerError,
)
from book2audio.llm.fake import FakeCall, FakeLLMClient
from book2audio.llm.structured import STRUCTURED_ATTEMPTS, generate_validated


def build_llm_client(settings: Settings) -> LLMClient:
    """Return the fake client if BOOK2AUDIO_FAKE_LLM is set, otherwise the Gemini client.

    The fake mode answers every pipeline call with default data (no network, no costs).
    """
    if settings.fake_llm:
        return FakeLLMClient(default_answers=True)
    return GeminiClient(settings)


__all__ = [
    "MAX_DIALOGUE_SPEAKERS",
    "STRUCTURED_ATTEMPTS",
    "FakeCall",
    "FakeLLMClient",
    "GeminiAuthError",
    "GeminiClient",
    "GeminiEmptyResponseError",
    "GeminiError",
    "GeminiInvalidResponseError",
    "GeminiModelNotFoundError",
    "GeminiRequestError",
    "GeminiUnavailableError",
    "ImageInput",
    "InvalidAnswerError",
    "LLMClient",
    "SpeechTurn",
    "build_llm_client",
    "check_dialogue",
    "generate_validated",
]
