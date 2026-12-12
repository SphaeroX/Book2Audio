"""Tests for multi-speaker TTS (`synthesize_dialogue`) in the wrapper and the fake (Task_09)."""

from __future__ import annotations

from pathlib import Path

import pytest
from google.genai._interactions import BadRequestError, RateLimitError

from book2audio import config
from book2audio.audio import generate_tone_wav, read_wav_info
from book2audio.config import Settings
from book2audio.llm import (
    FakeLLMClient,
    GeminiClient,
    GeminiRequestError,
    LLMClient,
    SpeechTurn,
)
from tests.test_llm_client import ScriptedSdk, audio_response, make_client, status_error

TURNS = [
    SpeechTurn("Hallo Ben, worum geht es heute?", style="neugierig", speaker="Anna"),
    SpeechTurn("Um die Relativitätstheorie, Anna.", speaker="Ben"),
]
SPEAKERS = {"Anna": "Kore", "Ben": "Charon"}


@pytest.fixture
def settings(clean_env: Path) -> Settings:
    return Settings(
        google_api_key="secret-test-key-0815",
        max_attempts=3,
        retry_base_delay_s=1.0,
        retry_max_delay_s=8.0,
    )


def test_dialogue_request_has_one_item_per_turn_and_both_speakers(settings):
    wav = generate_tone_wav(1.0)
    sdk = ScriptedSdk(audio_response(wav))
    client = make_client(settings, sdk)

    assert client.synthesize_dialogue(TURNS, speakers=SPEAKERS) == wav

    call = sdk.calls[0]
    assert call["model"] == config.MODEL_TTS
    assert call["store"] is False
    assert call["response_format"] == {"type": "audio"}
    assert call["generation_config"] == {
        "speech_config": {
            "speakers": [
                {"speaker": "Anna", "voice": "Kore"},
                {"speaker": "Ben", "voice": "Charon"},
            ]
        }
    }
    assert call["input"] == [
        {
            "type": "user_input",
            "content": [
                {
                    "type": "text",
                    "text": "Hallo Ben, worum geht es heute?",
                    "annotations": [
                        {"type": "speech_metadata", "speaker": "Anna", "style": "neugierig"}
                    ],
                },
                {
                    "type": "text",
                    "text": "Um die Relativitätstheorie, Anna.",
                    "annotations": [{"type": "speech_metadata", "speaker": "Ben"}],
                },
            ],
        }
    ]


@pytest.mark.parametrize(
    ("turns", "speakers", "message"),
    [
        (TURNS, {"Anna": "Kore", "Ben": "Kore"}, "verschiedene Stimmen"),
        (TURNS, {"Anna": "Kore"}, "genau zwei"),
        (TURNS, {"Anna": "Kore", "Ben": "Puck", "Cleo": "Leda"}, "genau zwei"),
        ([SpeechTurn("Hallo.", speaker="Cleo")], SPEAKERS, "Cleo"),
        ([SpeechTurn("Hallo.")], SPEAKERS, "Sprecher"),
        ([], SPEAKERS, "keine"),
    ],
)
def test_invalid_dialogue_is_rejected_without_a_request(settings, turns, speakers, message):
    sdk = ScriptedSdk(audio_response(generate_tone_wav(0.5)))
    client = make_client(settings, sdk)

    with pytest.raises(ValueError, match=message):
        client.synthesize_dialogue(turns, speakers=speakers)

    assert sdk.calls == []


def test_dialogue_falls_back_to_lite_model_when_primary_is_unavailable(settings):
    wav = generate_tone_wav(0.5)
    sdk = ScriptedSdk(
        status_error(RateLimitError, 429),
        status_error(RateLimitError, 429),
        status_error(RateLimitError, 429),
        audio_response(wav),
    )
    client = make_client(settings, sdk)

    assert client.synthesize_dialogue(TURNS, speakers=SPEAKERS) == wav
    assert sdk.calls[-1]["model"] == config.MODEL_TTS_FALLBACK


def test_dialogue_with_explicit_model_and_bad_request(settings):
    sdk = ScriptedSdk(status_error(BadRequestError, 400))
    client = make_client(settings, sdk)

    with pytest.raises(GeminiRequestError):
        client.synthesize_dialogue(TURNS, speakers=SPEAKERS, model=config.MODEL_TTS_FALLBACK)

    assert [c["model"] for c in sdk.calls] == [config.MODEL_TTS_FALLBACK]


def test_both_clients_implement_the_protocol(settings):
    assert isinstance(GeminiClient(settings), LLMClient)
    assert isinstance(FakeLLMClient(), LLMClient)


def test_fake_records_dialogue_and_returns_a_tone_growing_with_the_text():
    fake = FakeLLMClient()
    wav = fake.synthesize_dialogue(TURNS, speakers=SPEAKERS)

    call = fake.calls[0]
    assert call.method == "synthesize_dialogue"
    assert call.kwargs["speakers"] == SPEAKERS
    assert call.kwargs["turns"] == TURNS
    assert call.kwargs["model"] is None
    assert call.prompt == "\n".join(t.text for t in TURNS)
    chars = sum(len(t.text) for t in TURNS)
    assert read_wav_info(wav).duration_s == pytest.approx(max(chars * 0.06, 1.2), abs=0.01)


def test_fake_dialogue_uses_the_audio_response_queue_and_validates_like_the_real_client():
    fake = FakeLLMClient(audio_responses=[b"", 3.0])
    assert fake.synthesize_dialogue(TURNS, speakers=SPEAKERS) == b""
    assert read_wav_info(fake.synthesize_dialogue(TURNS, speakers=SPEAKERS)).duration_s == 3.0
    with pytest.raises(ValueError, match="verschiedene Stimmen"):
        fake.synthesize_dialogue(TURNS, speakers={"Anna": "Kore", "Ben": "Kore"})
