"""Structured Gemini calls with local validation and exactly one retry.

The wrapper (`GeminiClient.generate_structured`) does not retry answers that fail the
schema. Pipeline stages use `generate_validated` instead: it asks once more, tells the
model what was wrong, and gives up after the second invalid answer.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence

from pydantic import BaseModel

from book2audio.llm.client import ImageInput, LLMClient
from book2audio.llm.errors import GeminiInvalidResponseError, InvalidAnswerError

logger = logging.getLogger(__name__)

# One initial call plus exactly one retry.
STRUCTURED_ATTEMPTS = 2

_RETRY_NOTE = (
    "\n\n---\nHinweis: Deine vorherige Antwort war ungültig und wurde verworfen.\n"
    "Grund: {reason}\n"
    "Erstelle die Antwort vollständig neu und halte dabei alle Regeln und das JSON-Schema ein."
)


def generate_validated[T: BaseModel](
    client: LLMClient,
    prompt: str,
    schema: type[T],
    *,
    validate: Callable[[T], None] | None = None,
    images: Sequence[ImageInput] = (),
    system_instruction: str | None = None,
    model: str | None = None,
    thinking_level: str | None = None,
) -> T:
    """Call `generate_structured`, check the result and retry exactly once if it is invalid.

    Invalid means: the wrapper raised `GeminiInvalidResponseError` (JSON does not match the
    schema) or `validate` raised `InvalidAnswerError`. The retry prompt carries the reason.
    `images` are sent with every attempt. After the second invalid answer the last error is
    raised. Other Gemini errors (network,
    rate limits) are retried by the wrapper itself and pass through unchanged.
    """
    current_prompt = prompt
    for attempt in range(1, STRUCTURED_ATTEMPTS + 1):
        try:
            result = client.generate_structured(
                current_prompt,
                schema,
                images=images,
                system_instruction=system_instruction,
                model=model,
                thinking_level=thinking_level,
            )
            if validate is not None:
                validate(result)
            return result
        except GeminiInvalidResponseError as exc:
            logger.warning(
                "Invalid %s answer (attempt %d/%d): %s",
                schema.__name__,
                attempt,
                STRUCTURED_ATTEMPTS,
                exc,
            )
            if attempt == STRUCTURED_ATTEMPTS:
                raise
            current_prompt = prompt + _RETRY_NOTE.format(reason=exc)
    raise AssertionError("unreachable")  # pragma: no cover


__all__ = ["STRUCTURED_ATTEMPTS", "InvalidAnswerError", "generate_validated"]
