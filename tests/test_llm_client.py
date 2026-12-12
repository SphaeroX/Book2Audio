"""Tests for the Gemini wrapper (SDK replaced by a scripted stub, no network)."""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from google.genai._interactions import (
    APIConnectionError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    RateLimitError,
)
from pydantic import BaseModel

from book2audio import config
from book2audio.audio import generate_tone_wav, read_wav_info
from book2audio.config import Settings
from book2audio.llm import (
    GeminiAuthError,
    GeminiClient,
    GeminiEmptyResponseError,
    GeminiInvalidResponseError,
    GeminiModelNotFoundError,
    GeminiRequestError,
    GeminiUnavailableError,
    ImageInput,
)

SECRET = "secret-test-key-0815"

_REQUEST = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/interactions")


def status_error(cls: type, code: int) -> Exception:
    return cls(f"Error code: {code}", response=httpx.Response(code, request=_REQUEST), body=None)


def text_response(text: str) -> Any:
    return SimpleNamespace(status="completed", output_text=text, output_audio=None)


def audio_response(wav: bytes | None) -> Any:
    audio = None
    if wav is not None:
        audio = SimpleNamespace(data=base64.b64encode(wav).decode("ascii"), mime_type="audio/wav")
    return SimpleNamespace(status="completed", output_text="", output_audio=audio)


class ScriptedSdk:
    """Stands in for `google.genai.Client`: returns/raises scripted results in order."""

    def __init__(self, *results: Any) -> None:
        self._results = list(results)
        self.calls: list[dict[str, Any]] = []
        self.interactions = SimpleNamespace(create=self._create)

    def _create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        result = self._results.pop(0) if len(self._results) > 1 else self._results[0]
        if isinstance(result, BaseException):
            raise result
        return result


@pytest.fixture
def settings(clean_env: Path) -> Settings:
    return Settings(
        google_api_key=SECRET,
        max_attempts=3,
        retry_base_delay_s=1.0,
        retry_max_delay_s=8.0,
    )


def make_client(settings: Settings, sdk: ScriptedSdk, sleeps: list[float] | None = None):
    recorder = sleeps if sleeps is not None else []
    return GeminiClient(settings, sdk=sdk, sleep=recorder.append, jitter=lambda: 0.0)


class Summary(BaseModel):
    language: str
    word_count: int


# --- request shapes ---------------------------------------------------------------------


def test_generate_text_sends_minimal_request_with_store_false(settings):
    sdk = ScriptedSdk(text_response("Hallo"))
    client = make_client(settings, sdk)

    assert client.generate_text("Sag hallo", system_instruction="Sei knapp.") == "Hallo"

    call = sdk.calls[0]
    assert call["model"] == config.MODEL_TEXT
    assert call["store"] is False
    assert call["input"] == "Sag hallo"
    assert call["system_instruction"] == "Sei knapp."
    assert "response_format" not in call


def test_generate_text_passes_model_and_thinking_level(settings):
    sdk = ScriptedSdk(text_response("ok"))
    client = make_client(settings, sdk)

    client.generate_text("x", model=config.MODEL_FAST, thinking_level="low")

    assert sdk.calls[0]["model"] == config.MODEL_FAST
    assert sdk.calls[0]["generation_config"] == {"thinking_level": "low"}


def test_generate_structured_sends_json_schema_and_returns_validated_object(settings):
    sdk = ScriptedSdk(text_response('{"language": "de", "word_count": 5}'))
    client = make_client(settings, sdk)

    result = client.generate_structured("Analysiere", Summary)

    assert result == Summary(language="de", word_count=5)
    assert sdk.calls[0]["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": Summary.model_json_schema(),
    }


def test_generate_structured_with_invalid_json_raises_speaking_error(settings):
    sdk = ScriptedSdk(text_response('{"language": "de"}'))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiInvalidResponseError) as excinfo:
        client.generate_structured("Analysiere", Summary)

    assert "Summary" in str(excinfo.value)


def test_images_are_sent_inline_with_text_and_use_vision_model(settings):
    sdk = ScriptedSdk(text_response("Ein rotes Quadrat."))
    client = make_client(settings, sdk)
    png = b"\x89PNG fake"

    answer = client.generate_text(
        "Beschreibe", images=[ImageInput(data=png, mime_type="image/png")]
    )

    assert answer == "Ein rotes Quadrat."
    call = sdk.calls[0]
    assert call["model"] == config.MODEL_VISION
    assert call["input"] == [
        {"type": "text", "text": "Beschreibe"},
        {"type": "image", "data": base64.b64encode(png).decode("ascii"), "mime_type": "image/png"},
    ]


def test_structured_output_also_accepts_images(settings):
    sdk = ScriptedSdk(text_response('{"language": "de", "word_count": 1}'))
    client = make_client(settings, sdk)

    client.generate_structured("x", Summary, images=[ImageInput(b"img", "image/jpeg")])

    assert sdk.calls[0]["model"] == config.MODEL_VISION
    assert sdk.calls[0]["input"][1]["mime_type"] == "image/jpeg"


def test_synthesize_speech_request_shape_and_wav_result(settings):
    wav = generate_tone_wav(1.0)
    sdk = ScriptedSdk(audio_response(wav))
    client = make_client(settings, sdk)

    result = client.synthesize_speech("Hallo Welt.", voice="Kore", style="ruhig")

    assert result == wav
    call = sdk.calls[0]
    assert call["model"] == config.MODEL_TTS
    assert call["store"] is False
    assert call["response_format"] == {"type": "audio"}
    assert call["generation_config"] == {"speech_config": [{"voice": "Kore"}]}
    assert call["input"] == [
        {
            "type": "user_input",
            "content": [
                {
                    "type": "text",
                    "text": "Hallo Welt.",
                    "annotations": [{"type": "speech_metadata", "style": "ruhig"}],
                }
            ],
        }
    ]


def test_synthesize_speech_without_style_sends_no_annotations(settings):
    sdk = ScriptedSdk(audio_response(generate_tone_wav(0.5)))
    client = make_client(settings, sdk)

    client.synthesize_speech("Hallo.", voice="Puck")

    content = sdk.calls[0]["input"][0]["content"][0]
    assert "annotations" not in content


# --- retries and error mapping ----------------------------------------------------------


def test_retries_on_429_with_exponential_backoff_then_succeeds(settings):
    sdk = ScriptedSdk(
        status_error(RateLimitError, 429),
        status_error(RateLimitError, 429),
        text_response("endlich"),
    )
    sleeps: list[float] = []
    client = make_client(settings, sdk, sleeps)

    assert client.generate_text("x") == "endlich"
    assert len(sdk.calls) == 3
    assert sleeps == [1.0, 2.0]


def test_retries_on_5xx_and_connection_errors(settings):
    sdk = ScriptedSdk(
        status_error(InternalServerError, 503),
        APIConnectionError(request=_REQUEST),
        text_response("ok"),
    )
    client = make_client(settings, sdk)

    assert client.generate_text("x") == "ok"
    assert len(sdk.calls) == 3


def test_gives_up_after_max_attempts_with_speaking_error(settings):
    sdk = ScriptedSdk(status_error(RateLimitError, 429))
    sleeps: list[float] = []
    client = make_client(settings, sdk, sleeps)

    with pytest.raises(GeminiUnavailableError) as excinfo:
        client.generate_text("x")

    assert len(sdk.calls) == settings.max_attempts == 3
    assert sleeps == [1.0, 2.0]
    message = str(excinfo.value)
    assert "429" in message
    assert "3 Versuchen" in message


def test_backoff_delay_is_capped(clean_env):
    settings = Settings(
        google_api_key=SECRET, max_attempts=6, retry_base_delay_s=2.0, retry_max_delay_s=10.0
    )
    sdk = ScriptedSdk(status_error(RateLimitError, 429))
    sleeps: list[float] = []
    client = make_client(settings, sdk, sleeps)

    with pytest.raises(GeminiUnavailableError):
        client.generate_text("x")

    assert sleeps == [2.0, 4.0, 8.0, 10.0, 10.0]


def test_jitter_extends_delay(settings):
    sdk = ScriptedSdk(status_error(RateLimitError, 429), text_response("ok"))
    sleeps: list[float] = []
    client = GeminiClient(settings, sdk=sdk, sleep=sleeps.append, jitter=lambda: 1.0)

    client.generate_text("x")

    assert sleeps == [1.25]


def test_bad_request_is_not_retried(settings):
    sdk = ScriptedSdk(status_error(BadRequestError, 400))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiRequestError) as excinfo:
        client.generate_text("x")

    assert len(sdk.calls) == 1
    assert "400" in str(excinfo.value)


@pytest.mark.parametrize("code", [401, 403])
def test_auth_errors_point_to_api_key(settings, code):
    from google.genai._interactions import AuthenticationError, PermissionDeniedError

    cls = AuthenticationError if code == 401 else PermissionDeniedError
    sdk = ScriptedSdk(status_error(cls, code))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiAuthError) as excinfo:
        client.generate_text("x")

    assert len(sdk.calls) == 1
    assert "GOOGLE_API_KEY" in str(excinfo.value)


def test_unknown_model_raises_model_not_found(settings):
    sdk = ScriptedSdk(status_error(NotFoundError, 404))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiModelNotFoundError) as excinfo:
        client.generate_text("x", model=config.MODEL_FAST)

    assert config.MODEL_FAST in str(excinfo.value)


def test_errors_and_logs_never_contain_the_api_key(settings, caplog):
    caplog.set_level(logging.DEBUG)
    sdk = ScriptedSdk(status_error(RateLimitError, 429))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiUnavailableError) as excinfo:
        client.generate_text("x")

    assert SECRET not in str(excinfo.value)
    assert SECRET not in caplog.text


def test_empty_text_response_is_retried_then_reported(settings):
    sdk = ScriptedSdk(text_response(""))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiEmptyResponseError) as excinfo:
        client.generate_text("x")

    assert len(sdk.calls) == 3
    assert "keinen Text" in str(excinfo.value)


# --- TTS specifics ----------------------------------------------------------------------


def test_empty_audio_response_raises_speaking_error(settings):
    sdk = ScriptedSdk(audio_response(None))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiEmptyResponseError) as excinfo:
        client.synthesize_speech("Hallo.", voice="Kore")

    assert "keine Audiodaten" in str(excinfo.value)
    # primary model plus fallback model, each with all attempts
    models = [c["model"] for c in sdk.calls]
    assert models == [config.MODEL_TTS] * 3 + [config.MODEL_TTS_FALLBACK] * 3


def test_invalid_audio_bytes_count_as_empty_and_are_retried(settings):
    sdk = ScriptedSdk(
        SimpleNamespace(
            status="completed",
            output_text="",
            output_audio=SimpleNamespace(data=base64.b64encode(b"junk").decode(), mime_type="x"),
        ),
        audio_response(generate_tone_wav(0.5)),
    )
    client = make_client(settings, sdk)

    wav = client.synthesize_speech("Hallo.", voice="Kore")

    assert read_wav_info(wav).duration_s == pytest.approx(0.5)
    assert len(sdk.calls) == 2


def test_tts_falls_back_to_lite_model_when_primary_is_unavailable(settings):
    wav = generate_tone_wav(0.5)
    sdk = ScriptedSdk(
        status_error(RateLimitError, 429),
        status_error(RateLimitError, 429),
        status_error(RateLimitError, 429),
        audio_response(wav),
    )
    client = make_client(settings, sdk)

    assert client.synthesize_speech("Hallo.", voice="Kore") == wav
    assert sdk.calls[-1]["model"] == config.MODEL_TTS_FALLBACK


def test_tts_does_not_fall_back_on_bad_request(settings):
    sdk = ScriptedSdk(status_error(BadRequestError, 400))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiRequestError):
        client.synthesize_speech("Hallo.", voice="Kore")

    assert len(sdk.calls) == 1


def test_explicit_tts_model_disables_fallback(settings):
    sdk = ScriptedSdk(audio_response(None))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiEmptyResponseError):
        client.synthesize_speech("Hallo.", voice="Kore", model=config.MODEL_TTS_FALLBACK)

    assert {c["model"] for c in sdk.calls} == {config.MODEL_TTS_FALLBACK}


def test_real_sdk_client_is_built_lazily_and_requires_key(clean_env):
    from book2audio.config import MissingApiKeyError

    client = GeminiClient(Settings())  # constructing must not need a key or the network

    with pytest.raises(MissingApiKeyError):
        client.generate_text("x")
