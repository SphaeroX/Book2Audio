"""Thin wrapper around the `google-genai` Interactions API.

This is the only module that imports the Gemini SDK. Every other module talks to the
`LLMClient` protocol, so tests and the fake mode can swap in `FakeLLMClient`.

Verified call shapes (google-genai 3.9.0, 12.12.2026) are documented in
docs/research/gemini-api.md, section (B).
"""

from __future__ import annotations

import base64
import binascii
import logging
import random
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ValidationError

from book2audio import config
from book2audio.audio import AudioFormatError, read_wav_info
from book2audio.config import Settings
from book2audio.llm.errors import (
    GeminiAuthError,
    GeminiEmptyResponseError,
    GeminiError,
    GeminiInvalidResponseError,
    GeminiModelNotFoundError,
    GeminiRequestError,
    GeminiUnavailableError,
)

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)
R = TypeVar("R")

_RETRYABLE_STATUS = {408, 409, 429}


@dataclass(frozen=True)
class ImageInput:
    """An image sent inline (base64) together with a prompt."""

    data: bytes
    mime_type: str


@dataclass(frozen=True)
class SpeechTurn:
    """One text item for speech synthesis; `speaker` names the speaker in multi-speaker TTS."""

    text: str
    style: str | None = None
    speaker: str | None = None


@runtime_checkable
class LLMClient(Protocol):
    """Interface shared by the real Gemini client and the fake client."""

    def generate_text(
        self,
        prompt: str,
        *,
        images: Sequence[ImageInput] = (),
        system_instruction: str | None = None,
        model: str | None = None,
        thinking_level: str | None = None,
    ) -> str: ...

    def generate_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        images: Sequence[ImageInput] = (),
        system_instruction: str | None = None,
        model: str | None = None,
        thinking_level: str | None = None,
    ) -> T: ...

    def synthesize_speech(
        self,
        text: str,
        *,
        voice: str,
        style: str | None = None,
        model: str | None = None,
    ) -> bytes: ...

    def synthesize_dialogue(
        self,
        turns: Sequence[SpeechTurn],
        *,
        speakers: Mapping[str, str],
        model: str | None = None,
    ) -> bytes: ...


MAX_DIALOGUE_SPEAKERS = 2


def check_dialogue(turns: Sequence[SpeechTurn], speakers: Mapping[str, str]) -> None:
    """Validate a multi-speaker request locally (raises `ValueError`, German message).

    Gemini allows at most two prebuilt voices per request; this project always uses exactly
    two speakers with two different voices, and every turn names one of them.
    """
    if not turns:
        raise ValueError("Die Anfrage enthält keine Sprecherrunden.")
    if len(speakers) != MAX_DIALOGUE_SPEAKERS:
        raise ValueError(f"Ein Dialog braucht genau zwei Sprecher, nicht {len(speakers)}.")
    voices = [voice.strip().lower() for voice in speakers.values()]
    if len(set(voices)) != len(voices):
        raise ValueError("Die beiden Sprecher brauchen zwei verschiedene Stimmen.")
    for turn in turns:
        if not turn.speaker:
            raise ValueError("Jede Sprecherrunde braucht einen Sprecher.")
        if turn.speaker not in speakers:
            raise ValueError(f"Unbekannter Sprecher in der Anfrage: {turn.speaker}")


class _EmptyResultError(Exception):
    """Internal: the response carried no usable payload (retried like a 5xx)."""


def _status_of(exc: BaseException) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _class_names(exc: BaseException) -> set[str]:
    return {cls.__name__ for cls in type(exc).__mro__}


def _is_connection_error(exc: BaseException) -> bool:
    names = _class_names(exc)
    return bool(
        names & {"APIConnectionError", "APITimeoutError", "TransportError", "TimeoutException"}
    )


def _is_sdk_error(exc: BaseException) -> bool:
    return bool(_class_names(exc) & {"APIError", "GenAiError"}) or _is_connection_error(exc)


class GeminiClient:
    """Gemini access with `store=False`, exponential backoff and German error messages."""

    def __init__(
        self,
        settings: Settings,
        *,
        sdk: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._settings = settings
        self._sdk = sdk
        self._sleep = sleep
        self._jitter = jitter

    # --- public API ---------------------------------------------------------------------

    def generate_text(
        self,
        prompt: str,
        *,
        images: Sequence[ImageInput] = (),
        system_instruction: str | None = None,
        model: str | None = None,
        thinking_level: str | None = None,
    ) -> str:
        model_id = model or (config.MODEL_VISION if images else config.MODEL_TEXT)
        request = self._text_request(prompt, images, system_instruction, thinking_level)
        return self._call(model_id, request, self._extract_text, kind="text")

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
        model_id = model or (config.MODEL_VISION if images else config.MODEL_TEXT)
        request = self._text_request(prompt, images, system_instruction, thinking_level)
        request["response_format"] = {
            "type": "text",
            "mime_type": "application/json",
            "schema": schema.model_json_schema(),
        }
        raw = self._call(model_id, request, self._extract_text, kind="text")
        try:
            return schema.model_validate_json(raw)
        except ValidationError as exc:
            logger.warning("Structured output from %s failed validation: %s", model_id, exc)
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
        """Synthesize one speaker; returns a complete WAV file (24 kHz, mono, 16 bit)."""
        turns = [SpeechTurn(text=text, style=style)]
        return self._synthesize_with_fallback(model, turns, [{"voice": voice}])

    def synthesize_dialogue(
        self,
        turns: Sequence[SpeechTurn],
        *,
        speakers: Mapping[str, str],
        model: str | None = None,
    ) -> bytes:
        """Synthesize two speakers in one request; returns a complete WAV file.

        Every turn is its own text item with `speech_metadata.speaker`; `speakers` maps the
        speaker labels to voice IDs (exactly two, different). Same model fallback as
        `synthesize_speech`.
        """
        check_dialogue(turns, speakers)
        speech_config = {
            "speakers": [{"speaker": name, "voice": voice} for name, voice in speakers.items()]
        }
        return self._synthesize_with_fallback(model, list(turns), speech_config)

    def _synthesize_with_fallback(
        self, model: str | None, turns: Sequence[SpeechTurn], speech_config: Any
    ) -> bytes:
        if model is not None:
            return self._synthesize(model, turns, speech_config)
        try:
            return self._synthesize(config.MODEL_TTS, turns, speech_config)
        except (GeminiUnavailableError, GeminiEmptyResponseError, GeminiModelNotFoundError) as exc:
            logger.warning(
                "TTS model %s failed (%s); falling back to %s",
                config.MODEL_TTS,
                type(exc).__name__,
                config.MODEL_TTS_FALLBACK,
            )
            return self._synthesize(config.MODEL_TTS_FALLBACK, turns, speech_config)

    # --- request building ---------------------------------------------------------------

    @staticmethod
    def _text_request(
        prompt: str,
        images: Sequence[ImageInput],
        system_instruction: str | None,
        thinking_level: str | None,
    ) -> dict[str, Any]:
        request: dict[str, Any] = {}
        if images:
            items: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
            items += [
                {
                    "type": "image",
                    "data": base64.b64encode(image.data).decode("ascii"),
                    "mime_type": image.mime_type,
                }
                for image in images
            ]
            request["input"] = items
        else:
            request["input"] = prompt
        if system_instruction:
            request["system_instruction"] = system_instruction
        if thinking_level:
            request["generation_config"] = {"thinking_level": thinking_level}
        return request

    def _synthesize(self, model: str, turns: Sequence[SpeechTurn], speech_config: Any) -> bytes:
        """Shared TTS path; multi-speaker TTS passes `{"speakers": [...]}` as speech_config."""
        content = []
        for turn in turns:
            item: dict[str, Any] = {"type": "text", "text": turn.text}
            annotation: dict[str, Any] = {}
            if turn.speaker:
                annotation["speaker"] = turn.speaker
            if turn.style:
                annotation["style"] = turn.style
            if annotation:
                item["annotations"] = [{"type": "speech_metadata", **annotation}]
            content.append(item)
        request = {
            "input": [{"type": "user_input", "content": content}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": speech_config},
        }
        return self._call(model, request, self._extract_audio, kind="audio")

    # --- response extraction ------------------------------------------------------------

    @staticmethod
    def _extract_text(response: Any) -> str:
        text = getattr(response, "output_text", None) or ""
        if not text.strip():
            raise _EmptyResultError(f"status={getattr(response, 'status', None)}")
        return text

    @staticmethod
    def _extract_audio(response: Any) -> bytes:
        audio = getattr(response, "output_audio", None)
        data = getattr(audio, "data", None)
        if not data:
            raise _EmptyResultError(f"no audio, status={getattr(response, 'status', None)}")
        try:
            wav = data if isinstance(data, bytes) else base64.b64decode(data, validate=True)
            read_wav_info(wav)
        except (binascii.Error, ValueError, AudioFormatError) as exc:
            raise _EmptyResultError(
                f"unusable audio ({getattr(audio, 'mime_type', None)}): {exc}"
            ) from exc
        return wav

    # --- transport with retries ---------------------------------------------------------

    @property
    def sdk(self) -> Any:
        if self._sdk is None:
            self._sdk = self._build_sdk()
        return self._sdk

    def _build_sdk(self) -> Any:
        from google import genai
        from google.genai import types

        return genai.Client(
            api_key=self._settings.require_api_key(),
            http_options=types.HttpOptions(
                api_version=config.GEMINI_API_VERSION,
                timeout=int(self._settings.request_timeout_s * 1000),
                # Retries are handled here, so the SDK must not retry on its own.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def _delay(self, attempt: int) -> float:
        base = self._settings.retry_base_delay_s * 2 ** (attempt - 1)
        return min(self._settings.retry_max_delay_s, base) * (1 + 0.25 * self._jitter())

    def _call(
        self, model: str, request: dict[str, Any], extract: Callable[[Any], R], *, kind: str
    ) -> R:
        sdk = self.sdk
        attempts = max(1, self._settings.max_attempts)
        last_problem = ""
        empty = False
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            try:
                response = sdk.interactions.create(model=model, store=False, **request)
            except Exception as exc:
                if not _is_sdk_error(exc):
                    raise
                status = _status_of(exc)
                retryable = _is_connection_error(exc) or (
                    status is not None and (status in _RETRYABLE_STATUS or status >= 500)
                )
                if not retryable:
                    raise self._map_error(status, model, exc) from exc
                last_problem = f"HTTP {status}" if status else "Verbindungsfehler"
                empty = False
                logger.warning(
                    "Gemini %s call to %s failed (attempt %d/%d): %s",
                    kind,
                    model,
                    attempt,
                    attempts,
                    last_problem,
                )
            else:
                try:
                    result = extract(response)
                except _EmptyResultError as problem:
                    empty = True
                    logger.warning(
                        "Gemini %s call to %s returned no usable %s (attempt %d/%d): %s",
                        kind,
                        model,
                        kind,
                        attempt,
                        attempts,
                        problem,
                    )
                else:
                    logger.info(
                        "Gemini %s call to %s succeeded in %.1f s (attempt %d)",
                        kind,
                        model,
                        time.monotonic() - started,
                        attempt,
                    )
                    return result
            if attempt < attempts:
                self._sleep(self._delay(attempt))

        if empty:
            what = "keine Audiodaten" if kind == "audio" else "keinen Text"
            raise GeminiEmptyResponseError(
                f"Gemini hat {what} geliefert (Modell {model}, {attempts} Versuche)."
            )
        raise GeminiUnavailableError(
            f"Gemini ist nicht erreichbar oder überlastet (letzter Fehler: {last_problem}); "
            f"nach {attempts} Versuchen abgebrochen. Bitte später erneut versuchen."
        )

    @staticmethod
    def _map_error(status: int | None, model: str, exc: BaseException) -> GeminiError:
        logger.error("Gemini request to %s rejected (HTTP %s): %s", model, status, exc)
        if status in (401, 403):
            return GeminiAuthError(
                f"Der Gemini-API-Schlüssel wurde abgelehnt (HTTP {status}). "
                "Bitte GOOGLE_API_KEY in der Datei .env prüfen."
            )
        if status == 404:
            return GeminiModelNotFoundError(
                f"Das Gemini-Modell {model} ist nicht verfügbar (HTTP 404)."
            )
        if status is not None:
            return GeminiRequestError(
                f"Gemini hat die Anfrage abgelehnt (HTTP {status}). Details stehen im Protokoll."
            )
        return GeminiError("Unerwarteter Fehler bei der Gemini-API. Details stehen im Protokoll.")
