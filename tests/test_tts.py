"""Tests for speech synthesis with checks, retry and fallback (`book2audio.tts`, fake client)."""

from __future__ import annotations

import threading

import pytest

from book2audio import config
from book2audio.audio import generate_tone_wav, pcm_duration_s, silence_pcm, wav_bytes, wav_frames
from book2audio.cancel import CancelledError
from book2audio.llm import FakeLLMClient, GeminiEmptyResponseError
from book2audio.models import Script, ScriptSegment, SegmentKind
from book2audio.tts import (
    SpeechCheckError,
    TTSError,
    check_speech,
    plausible_duration_range,
    split_script,
    synthesize_chunks,
    synthesize_script,
)
from book2audio.voices import UnknownVoiceError

SENTENCE = "Die Wärme fließt vom warmen zum kalten Körper, und das gilt überall in der Natur. "
TEXT_500 = (SENTENCE * 6).strip()  # ≈ 500 characters ≈ 30 s of speech


def script_of(*texts: str) -> Script:
    return Script(
        title="T",
        language="de",
        source_name="x.pdf",
        source_chars=10,
        max_chars=13,
        segments=[
            ScriptSegment(id=f"s{i:03d}", kind=SegmentKind.NARRATION, text=text)
            for i, text in enumerate(texts, start=1)
        ],
    )


def tts_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.method == "synthesize_speech"]


# --- fake client extension ---------------------------------------------------------------


def test_fake_audio_responses_are_played_in_order():
    fake = FakeLLMClient(audio_responses=[b"", 2.0, GeminiEmptyResponseError("leer")])
    assert fake.synthesize_speech("a", voice="Kore") == b""
    assert pcm_duration_s(wav_frames(fake.synthesize_speech("b", voice="Kore"))) == 2.0
    with pytest.raises(GeminiEmptyResponseError):
        fake.synthesize_speech("c", voice="Kore")
    with pytest.raises(GeminiEmptyResponseError):  # the last answer repeats
        fake.synthesize_speech("d", voice="Kore")


def test_fake_default_audio_is_plausible_for_long_texts():
    wav = FakeLLMClient().synthesize_speech(TEXT_500, voice="Kore")
    low, high = plausible_duration_range(TEXT_500)
    assert low <= pcm_duration_s(wav_frames(wav)) <= high


# --- checks --------------------------------------------------------------------------------


def test_plausible_range_grows_with_text_and_ignores_tags():
    low, high = plausible_duration_range(TEXT_500)
    assert 15 < low < 25 and 60 < high < 90
    tagged_low, tagged_high = plausible_duration_range(TEXT_500 + " <long pause> Ende.")
    assert tagged_low == pytest.approx(low + 5 / config.TTS_MAX_CHARS_PER_S, abs=0.1)
    assert tagged_high > high + 1.4


def test_check_speech_accepts_plausible_answer_and_trims_edges():
    wav = wav_bytes(silence_pcm(600) + wav_frames(generate_tone_wav(30.0)) + silence_pcm(900))
    pcm, raw, trimmed = check_speech(wav, TEXT_500)
    assert raw == pytest.approx(31.5)
    assert trimmed == pytest.approx(30.16, abs=0.03)
    assert pcm_duration_s(pcm) == trimmed


@pytest.mark.parametrize(
    ("wav", "reason"),
    [
        (b"", "keine gültige WAV"),
        (b"RIFF0000WAVEjunk", "keine gültige WAV"),
        (generate_tone_wav(2.0), "zu kurz"),
        (generate_tone_wav(200.0), "zu lang"),
        (wav_bytes(silence_pcm(3000)), "kein hörbarer Ton"),
        (
            wav_bytes(
                wav_frames(generate_tone_wav(12.0))
                + silence_pcm(6000)
                + wav_frames(generate_tone_wav(12.0))
            ),
            "Stille",
        ),
    ],
)
def test_check_speech_rejects_unusable_answers(wav: bytes, reason: str):
    with pytest.raises(SpeechCheckError) as info:
        check_speech(wav, TEXT_500)
    assert reason in str(info.value)


# --- synthesis -----------------------------------------------------------------------------


def test_every_chunk_uses_the_same_voice_and_style():
    fake = FakeLLMClient()
    chunks = split_script(script_of("Erster Absatz hier.", "Zweiter Absatz hier."))
    audio = synthesize_chunks(chunks, client=fake, voice="Rasalgethi", style="sachlich und klar")
    assert [a.chunk.id for a in audio] == ["c001", "c002"]
    calls = tts_calls(fake)
    assert len(calls) == 2
    assert {(c.kwargs["voice"], c.kwargs["style"], c.kwargs["model"]) for c in calls} == {
        ("Rasalgethi", "sachlich und klar", None)
    }
    assert sorted(c.prompt for c in calls) == ["Erster Absatz hier.", "Zweiter Absatz hier."]
    assert all(a.attempts == 1 and a.model is None for a in audio)


def test_empty_answer_is_retried_then_fallback_model_is_used():
    fake = FakeLLMClient(audio_responses=[b"", b"", 30.0])
    chunks = split_script(script_of(TEXT_500))
    [audio] = synthesize_chunks(chunks, client=fake, voice="Kore", style=None, max_workers=1)
    models = [c.kwargs["model"] for c in tts_calls(fake)]
    assert models == [None, None, config.MODEL_TTS_FALLBACK]
    assert audio.model == config.MODEL_TTS_FALLBACK
    assert audio.attempts == 3
    assert len(audio.rejected) == 2


def test_implausibly_short_answer_is_discarded():
    fake = FakeLLMClient(audio_responses=[1.0, 30.0])
    [audio] = synthesize_chunks(
        split_script(script_of(TEXT_500)), client=fake, voice="Kore", style=None, max_workers=1
    )
    assert len(tts_calls(fake)) == 2
    assert audio.duration_s == pytest.approx(30.0, abs=0.2)
    assert "zu kurz" in audio.rejected[0]


def test_persistently_bad_answers_raise_tts_error():
    fake = FakeLLMClient(audio_responses=[1.0])
    with pytest.raises(TTSError) as info:
        synthesize_chunks(split_script(script_of(TEXT_500)), client=fake, voice="Kore", style=None)
    assert len(tts_calls(fake)) == 3
    assert "c001" in str(info.value)
    assert "zu kurz" in str(info.value)


def test_wrapper_errors_are_not_retried_again():
    fake = FakeLLMClient(error=GeminiEmptyResponseError("Gemini hat keine Audiodaten geliefert."))
    with pytest.raises(GeminiEmptyResponseError):
        synthesize_chunks(
            split_script(script_of("Ein Satz.")), client=fake, voice="Kore", style=None
        )
    assert len(tts_calls(fake)) == 1  # wrapper already retried and fell back


def test_parallel_synthesis_keeps_order_and_reports_progress():
    fake = FakeLLMClient()
    texts = [f"Absatz Nummer {i} mit etwas Text." for i in range(1, 7)]
    chunks = split_script(script_of(*texts))
    seen: list[tuple[int, int]] = []
    audio = synthesize_chunks(
        chunks,
        client=fake,
        voice="Kore",
        style=None,
        max_workers=3,
        on_chunk_done=lambda done, total: seen.append((done, total)),
    )
    assert [a.chunk.text for a in audio] == texts
    assert seen == [(i, 6) for i in range(1, 7)]


def test_cancel_stops_before_further_requests():
    cancel = threading.Event()
    cancel.set()
    fake = FakeLLMClient()
    with pytest.raises(CancelledError):
        synthesize_chunks(
            split_script(script_of("Eins.", "Zwei.")),
            client=fake,
            voice="Kore",
            style=None,
            cancel=cancel,
        )
    assert tts_calls(fake) == []


def test_synthesize_script_resolves_voice_and_style_preset():
    fake = FakeLLMClient()
    synthesize_script(
        script_of("Ein Satz."), client=fake, voice="rasalgethi", style="sachlich-klar"
    )
    [call] = tts_calls(fake)
    assert call.kwargs["voice"] == "Rasalgethi"
    assert call.kwargs["style"].startswith("sachlich und klar")


def test_unknown_voice_fails_before_any_request():
    fake = FakeLLMClient()
    with pytest.raises(UnknownVoiceError) as info:
        synthesize_script(script_of("Ein Satz."), client=fake, voice="Rasalgeti", style=None)
    assert "Rasalgethi" in info.value.suggestions
    assert fake.calls == []


def test_on_audio_hands_over_every_chunk_in_the_calling_thread():
    # Task_14: the pipeline stores each part at once and frees its memory.
    fake = FakeLLMClient()
    caller = threading.get_ident()
    seen: list[tuple[str, int, bool]] = []
    order: list[str] = []

    def keep(audio) -> None:  # noqa: ANN001
        seen.append((audio.chunk.id, threading.get_ident(), bool(audio.pcm)))
        order.append("audio")
        audio.wav = audio.pcm = b""

    result = synthesize_script(
        script_of(TEXT_500, TEXT_500, TEXT_500),
        client=fake,
        voice="Kore",
        style=None,
        on_audio=keep,
        on_chunk_done=lambda done, total: order.append("done"),
    )

    assert sorted(chunk_id for chunk_id, _, _ in seen) == ["c001", "c002", "c003"]
    assert {thread for _, thread, _ in seen} == {caller}
    assert all(had_pcm for _, _, had_pcm in seen)
    assert order == ["audio", "done"] * 3
    assert [a.chunk.id for a in result.audio] == ["c001", "c002", "c003"]
    assert all(a.duration_s > 0 for a in result.audio)
