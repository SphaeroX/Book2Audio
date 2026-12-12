"""Tests for the fake LLM client used by tests and the web app's fake mode."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from book2audio.audio import read_wav_info, require_expected_format
from book2audio.config import Settings
from book2audio.llm import (
    FakeLLMClient,
    GeminiClient,
    GeminiEmptyResponseError,
    ImageInput,
    LLMClient,
    build_llm_client,
)


class Summary(BaseModel):
    language: str
    word_count: int


def test_fake_and_real_client_satisfy_the_protocol(clean_env: Path):
    assert isinstance(FakeLLMClient(), LLMClient)
    assert isinstance(GeminiClient(Settings()), LLMClient)


def test_fake_text_returns_configured_responses_in_order_and_records_calls():
    fake = FakeLLMClient(text_responses=["eins", "zwei"])

    assert fake.generate_text("a", system_instruction="sys") == "eins"
    assert fake.generate_text("b") == "zwei"
    assert fake.generate_text("c") == "zwei"  # last response repeats

    assert [c.method for c in fake.calls] == ["generate_text"] * 3
    assert fake.calls[0].prompt == "a"
    assert fake.calls[0].kwargs["system_instruction"] == "sys"


def test_fake_text_has_a_default_answer():
    assert FakeLLMClient().generate_text("x")


def test_fake_records_images():
    fake = FakeLLMClient()
    image = ImageInput(data=b"png", mime_type="image/png")

    fake.generate_text("beschreibe", images=[image])

    assert fake.calls[0].kwargs["images"] == [image]


def test_fake_structured_returns_configured_object_validated_against_schema():
    fake = FakeLLMClient(structured_responses={Summary: {"language": "de", "word_count": 3}})

    result = fake.generate_structured("x", Summary)

    assert result == Summary(language="de", word_count=3)
    assert fake.calls[0].kwargs["schema"] is Summary


def test_fake_structured_without_configuration_raises_lookup_error():
    with pytest.raises(LookupError):
        FakeLLMClient().generate_structured("x", Summary)


def test_fake_speech_is_a_valid_short_wav():
    fake = FakeLLMClient()

    wav = fake.synthesize_speech("Willkommen bei Book2Audio.", voice="Kore", style="ruhig")

    info = read_wav_info(wav)
    require_expected_format(info)
    assert 1.0 < info.duration_s <= 10.0
    call = fake.calls[0]
    assert call.method == "synthesize_speech"
    assert call.kwargs["voice"] == "Kore"
    assert call.kwargs["style"] == "ruhig"


def test_fake_speech_duration_is_configurable():
    wav = FakeLLMClient(audio_seconds=0.25).synthesize_speech("x", voice="Kore")

    assert read_wav_info(wav).duration_s == pytest.approx(0.25)


def test_fake_can_simulate_failures():
    fake = FakeLLMClient(error=GeminiEmptyResponseError("Gemini hat keine Audiodaten geliefert."))

    with pytest.raises(GeminiEmptyResponseError):
        fake.synthesize_speech("x", voice="Kore")
    assert len(fake.calls) == 1


def test_build_llm_client_respects_fake_flag(clean_env: Path, monkeypatch):
    assert isinstance(build_llm_client(Settings()), GeminiClient)
    monkeypatch.setenv("BOOK2AUDIO_FAKE_LLM", "1")

    assert isinstance(build_llm_client(Settings()), FakeLLMClient)
