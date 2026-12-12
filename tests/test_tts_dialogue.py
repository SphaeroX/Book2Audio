"""Tests for the two-speaker synthesis of a podcast script (fake client, Task_09)."""

from __future__ import annotations

import threading

import pytest

from book2audio import config
from book2audio.audio import pcm_duration_s
from book2audio.cancel import CancelledError
from book2audio.llm import FakeLLMClient, GeminiRequestError, GeminiUnavailableError
from book2audio.models import PodcastScript, PodcastSpeaker, PodcastTurn, SpeakerRole
from book2audio.tts import (
    PAUSE_BETWEEN_TURNS_MS,
    TTSError,
    plausible_duration_range,
    split_dialogue,
    synthesize_dialogue_chunks,
    synthesize_podcast,
)
from book2audio.voices import VoiceCatalogError

SENTENCE = "Das ist ein ganz gewöhnlicher Satz über Wärme und Kälte im Alltag. "


def podcast_of(*texts: str, styles: tuple[str | None, ...] = ()) -> PodcastScript:
    turns = [
        PodcastTurn(
            id=f"t{index:03d}",
            speaker=SpeakerRole.HOST if index % 2 else SpeakerRole.EXPERT,
            text=text,
            style=styles[index - 1] if index <= len(styles) else None,
        )
        for index, text in enumerate(texts, start=1)
    ]
    return PodcastScript(
        title="Kleine Wärmelehre",
        language="de",
        source_name="waerme.pdf",
        source_chars=1000,
        max_chars=1300,
        speakers=[
            PodcastSpeaker(role=SpeakerRole.HOST, name="Lena"),
            PodcastSpeaker(role=SpeakerRole.EXPERT, name="Jonas"),
        ],
        turns=turns,
    )


TEN_TURNS = podcast_of(*(SENTENCE * (1 + i % 3) for i in range(10)))
VOICES = {SpeakerRole.HOST: "Puck", SpeakerRole.EXPERT: "Kore"}


def dialogue_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.method == "synthesize_dialogue"]


def test_split_cuts_only_at_turn_boundaries_and_keeps_order():
    chunks = split_dialogue(TEN_TURNS, max_chars=300)

    assert len(chunks) > 1
    assert [chunk.id for chunk in chunks][:2] == ["d001", "d002"]
    turn_ids = [turn_id for chunk in chunks for turn_id in chunk.turn_ids]
    assert turn_ids == [turn.id for turn in TEN_TURNS.turns]  # every turn exactly once
    for chunk in chunks:
        assert len(chunk.text) <= 300 or len(chunk.lines) == 1
        for line in chunk.lines:
            turn = next(t for t in TEN_TURNS.turns if t.id == line.turn_id)
            assert line.text == turn.text  # no turn is cut
    assert [c.pause_after_ms for c in chunks[:-1]] == [PAUSE_BETWEEN_TURNS_MS] * (len(chunks) - 1)
    assert chunks[-1].pause_after_ms == 0


def test_split_uses_speaker_names_and_combines_styles():
    script = podcast_of("Hallo Jonas.", "Hallo Lena.", styles=("neugierig", None))
    [chunk] = split_dialogue(script, style="lebendig und engagiert")
    assert [line.speaker for line in chunk.lines] == ["Lena", "Jonas"]
    assert [line.style for line in chunk.lines] == [
        "lebendig und engagiert; neugierig",
        "lebendig und engagiert",
    ]
    [plain] = split_dialogue(script)
    assert [line.style for line in plain.lines] == ["neugierig", None]


def test_a_turn_longer_than_a_chunk_is_split_into_its_own_chunks():
    script = podcast_of("Kurz.", SENTENCE * 10, "Auch kurz.")
    chunks = split_dialogue(script, max_chars=200)
    long_parts = [c for c in chunks if "t002" in c.turn_ids]
    assert len(long_parts) > 1
    assert all(c.turn_ids == ("t002",) for c in long_parts)
    assert " ".join(c.text for c in long_parts).split() == (SENTENCE * 10).split()


def test_every_request_contains_both_speakers_with_the_chosen_voices():
    fake = FakeLLMClient()
    speech = synthesize_podcast(
        TEN_TURNS, client=fake, voices=VOICES, style="lebendig", max_chars=300
    )

    calls = dialogue_calls(fake)
    assert len(calls) == len(speech.audio) > 1
    for call in calls:
        assert call.kwargs["speakers"] == {"Lena": "Puck", "Jonas": "Kore"}
        assert {turn.speaker for turn in call.kwargs["turns"]} <= {"Lena", "Jonas"}
    assert speech.voices == {"Lena": "Puck", "Jonas": "Kore"}
    assert speech.style.preset_id == "lebendig"
    assert all(
        turn.style.startswith("lebendig und engagiert") for c in calls for turn in c.kwargs["turns"]
    )
    assert speech.requests == len(calls)
    assert not speech.fallback_used and not speech.per_turn_used


def test_same_voice_for_both_speakers_is_an_error_before_any_request():
    fake = FakeLLMClient()
    with pytest.raises(VoiceCatalogError, match="verschiedene Stimmen"):
        synthesize_podcast(
            TEN_TURNS,
            client=fake,
            voices={SpeakerRole.HOST: "Kore", SpeakerRole.EXPERT: "kore"},
            style=None,
        )
    assert fake.calls == []


def test_unknown_voice_is_an_error_before_any_request():
    fake = FakeLLMClient()
    with pytest.raises(VoiceCatalogError):
        synthesize_podcast(
            TEN_TURNS,
            client=fake,
            voices={SpeakerRole.HOST: "Kore", SpeakerRole.EXPERT: "Gibtsnicht"},
            style=None,
        )
    assert fake.calls == []


def test_dialogue_duration_range_allows_for_turn_changes():
    single_low, single_high = plausible_duration_range(SENTENCE * 3)
    low, high = plausible_duration_range(SENTENCE * 3, turns=4)
    assert low == single_low and high > single_high


def test_rejected_answer_is_retried_then_fallback_model():
    script = podcast_of(SENTENCE, SENTENCE)
    fake = FakeLLMClient(audio_responses=[0.5, 0.5, 9.0])
    [audio] = synthesize_dialogue_chunks(
        split_dialogue(script),
        client=fake,
        speakers={"Lena": "Puck", "Jonas": "Kore"},
        max_workers=1,
    )
    models = [c.kwargs["model"] for c in dialogue_calls(fake)]
    assert models == [None, None, config.MODEL_TTS_FALLBACK]
    assert audio.attempts == 3 and audio.model == config.MODEL_TTS_FALLBACK
    assert len(audio.rejected) == 2 and "zu kurz" in audio.rejected[0]
    assert audio.per_turn is False


def test_persistently_bad_dialogue_answers_fall_back_to_turn_by_turn_synthesis():
    script = podcast_of(SENTENCE, SENTENCE * 2)
    fake = FakeLLMClient(audio_responses=[0.3, 0.3, 0.3, 5.0, 9.0])
    [audio] = synthesize_dialogue_chunks(
        split_dialogue(script),
        client=fake,
        speakers={"Lena": "Puck", "Jonas": "Kore"},
        max_workers=1,
    )
    singles = [c for c in fake.calls if c.method == "synthesize_speech"]
    assert [c.kwargs["voice"] for c in singles] == ["Puck", "Kore"]
    assert [c.prompt for c in singles] == [SENTENCE.strip(), (SENTENCE * 2).strip()]
    assert audio.per_turn is True
    assert audio.attempts == 5
    assert len(audio.rejected) == 3
    assert pcm_duration_s(audio.pcm) == pytest.approx(
        5.0 + 9.0 + PAUSE_BETWEEN_TURNS_MS / 1000, abs=0.1
    )


def test_rejected_multi_speaker_request_falls_back_to_turn_by_turn_synthesis():
    script = podcast_of(SENTENCE, SENTENCE)
    fake = FakeLLMClient(audio_responses=[GeminiRequestError("abgelehnt"), 5.0, 5.0])
    [audio] = synthesize_dialogue_chunks(
        split_dialogue(script),
        client=fake,
        speakers={"Lena": "Puck", "Jonas": "Kore"},
        max_workers=1,
    )
    assert audio.per_turn is True
    assert any("abgelehnt" in reason for reason in audio.rejected)


def test_turn_by_turn_failure_raises_tts_error():
    script = podcast_of(SENTENCE, SENTENCE)
    fake = FakeLLMClient(audio_responses=[0.2])
    with pytest.raises(TTSError, match="d001"):
        synthesize_dialogue_chunks(
            split_dialogue(script),
            client=fake,
            speakers={"Lena": "Puck", "Jonas": "Kore"},
            max_workers=1,
        )


def test_wrapper_unavailable_errors_are_not_retried_again():
    script = podcast_of(SENTENCE, SENTENCE)
    fake = FakeLLMClient(audio_responses=[GeminiUnavailableError("weg")])
    with pytest.raises(GeminiUnavailableError):
        synthesize_dialogue_chunks(
            split_dialogue(script),
            client=fake,
            speakers={"Lena": "Puck", "Jonas": "Kore"},
            max_workers=1,
        )
    assert len(fake.calls) == 1


def test_parallel_dialogue_keeps_order_and_reports_progress():
    fake = FakeLLMClient()
    progress: list[tuple[int, int]] = []
    chunks = split_dialogue(TEN_TURNS, max_chars=200)
    audio = synthesize_dialogue_chunks(
        chunks,
        client=fake,
        speakers={"Lena": "Puck", "Jonas": "Kore"},
        max_workers=3,
        on_chunk_done=lambda done, total: progress.append((done, total)),
    )
    assert [a.chunk.id for a in audio] == [c.id for c in chunks]
    assert progress[-1] == (len(chunks), len(chunks))


def test_cancel_stops_dialogue_before_requests():
    cancel = threading.Event()
    cancel.set()
    fake = FakeLLMClient()
    with pytest.raises(CancelledError):
        synthesize_dialogue_chunks(
            split_dialogue(TEN_TURNS),
            client=fake,
            speakers={"Lena": "Puck", "Jonas": "Kore"},
            cancel=cancel,
        )
    assert fake.calls == []
