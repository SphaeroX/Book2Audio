"""Fake LLM client with the same interface as GeminiClient (tests and fake mode, no network)."""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from book2audio.audio import generate_tone_wav
from book2audio.llm.client import ImageInput, SpeechTurn, check_dialogue
from book2audio.llm.errors import GeminiInvalidResponseError
from book2audio.llm.fake_defaults import default_answer

T = TypeVar("T", bound=BaseModel)

_DEFAULT_TEXT = "Dies ist eine Testantwort des Fake-Clients."


@dataclass
class FakeCall:
    method: str
    prompt: str
    kwargs: dict[str, Any] = field(default_factory=dict)


class FakeLLMClient:
    """Configurable stand-in for GeminiClient that records every call.

    - `text_responses`: answers for `generate_text` in order; the last one repeats.
    - `structured_responses`: per schema class a model instance or a dict to validate, or a
      list of those (consumed in order, the last one repeats); a list item may be an
      exception, which is raised for that call. Answers that do not match the schema raise
      `GeminiInvalidResponseError`, like the real client. An answer registered for a base
      class also serves subclasses of it (and is validated against the subclass).
    - `audio_seconds`: fixed length of the generated WAV; by default it grows with the text
      (≈ 16.7 characters per second, a plausible speaking rate).
    - `audio_responses`: answers for `synthesize_speech` and `synthesize_dialogue` in order
      (one shared queue, the last one repeats): raw bytes (returned as they are, e.g. `b""`
      for an empty answer), a number of seconds (a test tone of that length) or an exception.
    - `synthesize_dialogue` validates the request like the real client (`check_dialogue`) and
      records it with `prompt` = the turn texts joined by newlines.
    - `error`: if set, every call records itself and then raises this exception.
    - `default_answers`: answer unconfigured structured calls of the pipeline with plausible
      data derived from the prompt (`fake_defaults`; the fake mode of `build_llm_client`).
      Without it an unconfigured schema raises `LookupError`.
    """

    def __init__(
        self,
        *,
        text_responses: Sequence[str] = (),
        structured_responses: Mapping[type[BaseModel], BaseModel | Mapping[str, Any] | list[Any]]
        | None = None,
        audio_seconds: float | None = None,
        audio_responses: Sequence[bytes | float | Exception] = (),
        error: Exception | None = None,
        default_answers: bool = False,
    ) -> None:
        self._text_responses = list(text_responses)
        self._structured = {
            schema: list(answer) if isinstance(answer, list) else answer
            for schema, answer in (structured_responses or {}).items()
        }
        self._audio_seconds = audio_seconds
        self._audio_responses = list(audio_responses)
        self._lock = threading.Lock()  # synthesize_speech may run in worker threads
        self._error = error
        self.default_answers = default_answers
        self.calls: list[FakeCall] = []

    def _record(self, method: str, prompt: str, **kwargs: Any) -> None:
        with self._lock:
            self.calls.append(FakeCall(method=method, prompt=prompt, kwargs=kwargs))
        if self._error is not None:
            raise self._error

    def generate_text(
        self,
        prompt: str,
        *,
        images: Sequence[ImageInput] = (),
        system_instruction: str | None = None,
        model: str | None = None,
        thinking_level: str | None = None,
    ) -> str:
        self._record(
            "generate_text",
            prompt,
            images=list(images),
            system_instruction=system_instruction,
            model=model,
            thinking_level=thinking_level,
        )
        if not self._text_responses:
            return _DEFAULT_TEXT
        if len(self._text_responses) > 1:
            return self._text_responses.pop(0)
        return self._text_responses[0]

    def generate_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        images: Sequence[ImageInput] = (),
        system_instruction: str | None = None,
        model: str | None = None,
        thinking_level: str | None = None,
    ) -> T:
        self._record(
            "generate_structured",
            prompt,
            schema=schema,
            images=list(images),
            system_instruction=system_instruction,
            model=model,
            thinking_level=thinking_level,
        )
        # Answers registered for a base class also serve its subclasses (schemas narrowed at
        # runtime, e.g. the catalog enums of the voice choice).
        key = next((cls for cls in schema.__mro__ if cls in self._structured), None)
        response: Any = None
        if key is not None:
            response = self._structured[key]
        elif self.default_answers:
            response = default_answer(schema, prompt)
        if response is None:
            raise LookupError(f"FakeLLMClient: keine Antwort für {schema.__name__} konfiguriert.")
        if isinstance(response, list):
            # A queue of answers: consumed in order, the last one repeats.
            response = response.pop(0) if len(response) > 1 else response[0]
        if isinstance(response, Exception):
            raise response
        if isinstance(response, BaseModel):
            response = response.model_dump()
        try:
            return schema.model_validate(response)
        except ValidationError as exc:
            # Same behaviour as GeminiClient: schema mismatches are not retried.
            raise GeminiInvalidResponseError(
                f"Die Antwort von Gemini passt nicht zum erwarteten Format {schema.__name__}."
            ) from exc

    def synthesize_speech(
        self,
        text: str,
        *,
        voice: str,
        style: str | None = None,
        model: str | None = None,
    ) -> bytes:
        self._record("synthesize_speech", text, voice=voice, style=style, model=model)
        return self._audio_answer(text)

    def synthesize_dialogue(
        self,
        turns: Sequence[SpeechTurn],
        *,
        speakers: Mapping[str, str],
        model: str | None = None,
    ) -> bytes:
        check_dialogue(turns, speakers)
        text = "\n".join(turn.text for turn in turns)
        self._record(
            "synthesize_dialogue", text, turns=list(turns), speakers=dict(speakers), model=model
        )
        return self._audio_answer("".join(turn.text for turn in turns))

    def _audio_answer(self, text: str) -> bytes:
        seconds = self._audio_seconds
        if self._audio_responses:
            with self._lock:
                queue = self._audio_responses
                answer = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(answer, Exception):
                raise answer
            if isinstance(answer, bytes):
                return answer
            seconds = float(answer)
        if seconds is None:
            seconds = max(len(text) * 0.06, 1.2)
        return generate_tone_wav(seconds)
