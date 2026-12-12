"""Tests for the podcast branch of `pipeline.convert` (fake client, no network, Task_09)."""

from __future__ import annotations

import json
from pathlib import Path

import miniaudio
import pytest

from book2audio.extract import load_book
from book2audio.llm import FakeLLMClient
from book2audio.models import (
    Book,
    BookProfile,
    ChoiceSource,
    ConversionMode,
    ConversionResult,
    PodcastScript,
    SpeakerRole,
    SpeechReport,
    VoiceChoice,
)
from book2audio.pipeline import ConvertOptions, ProgressEvent, StepId, convert, default_output_dir
from book2audio.podcast import PodcastDraft
from book2audio.rewrite import ScriptDraft
from book2audio.voice_choice import PodcastVoiceChoiceAnswer
from book2audio.voices import VoiceCatalogError
from tests.pdf_factory import build_text_pdf
from tests.test_cli_script import PROFILE, answers_for

PARAGRAPHS = [
    "Wärme fließt immer vom warmen zum kalten Körper. Das gilt überall in der Natur, vom "
    "Teekessel bis zu den Sternen, und niemand hat je eine Ausnahme beobachtet.",
    "Ein heißer Tee kühlt deshalb in einer kalten Küche nach und nach ab, bis er so warm "
    "ist wie die Luft um ihn herum. Dann fließt keine Wärme mehr.",
]

CHOICE = {
    "voice": "Charon",
    "second_voice": "Aoede",
    "style": "lebendig",
    "reason": "Für die kleine Wärmelehre passt ein lebendiges Gespräch einer ruhigen "
    "Männerstimme mit einer leichten Frauenstimme.",
}

PODCAST_MODE = ConvertOptions(mode=ConversionMode.PODCAST)


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def dialogue_for(book: Book) -> dict:
    def turn(speaker: str, text: str, ids: list[str] | None = None) -> dict:
        return {"speaker": speaker, "text": text, "style": "", "source_block_ids": ids or []}

    byline = f" von {book.author}" if book.author else ""
    turns = [turn("host", f"Heute: {book.title}{byline}."), turn("expert", "Hallo!")]
    for block in (b for b in book.blocks if b.type == "paragraph"):
        turns += [
            turn("host", "Worum geht es?", [block.id]),
            turn("expert", block.text, [block.id]),
        ]
    return {"turns": [*turns, turn("host", "Danke!"), turn("expert", "Gern.")]}


def fake_for(pdf: Path, tmp: Path, choice: object = CHOICE, **kwargs) -> FakeLLMClient:
    book = load_book(pdf, tmp / "probe")
    return FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            ScriptDraft: answers_for(book),
            PodcastDraft: dialogue_for(book),
            PodcastVoiceChoiceAnswer: choice,
        },
        **kwargs,
    )


def dialogue_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.method == "synthesize_dialogue"]


def test_podcast_mode_is_available():
    options = ConvertOptions(mode=ConversionMode.PODCAST, voice="Puck", second_voice="Kore")
    assert options.mode is ConversionMode.PODCAST
    assert options.second_voice == "Kore"


def test_second_voice_only_in_podcast_mode():
    with pytest.raises(ValueError, match="Podcast"):
        ConvertOptions(second_voice="Kore")


def test_podcast_writes_dialogue_script_audio_and_result(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    events: list[ProgressEvent] = []
    result = convert(pdf, PODCAST_MODE, events.append, client=fake)

    out = default_output_dir(pdf)
    assert result.mode is ConversionMode.PODCAST
    assert result.audio_file == "podcast.mp3"
    decoded = miniaudio.mp3_read_file_s16(str(out / "podcast.mp3"))
    assert (decoded.sample_rate, decoded.nchannels) == (24000, 1)
    assert decoded.num_frames / decoded.sample_rate == pytest.approx(result.duration_s, abs=0.2)
    assert not (out / "audiobook.mp3").exists()
    assert not (out / "script.json").exists()

    script = PodcastScript.load(out / "podcast_script.json")
    assert len(script.turns) == len(dialogue_for(load_book(pdf, clean_env / "p2"))["turns"])
    md = (out / "podcast_script.md").read_text(encoding="utf-8")
    assert "**" in md and "Podcast" in md
    assert result.segments == len(script.turns)
    assert result.script_chars == script.script_chars

    # voices: speaker A = host = Charon (male), speaker B = expert = Aoede (female)
    assert (result.voice, result.second_voice) == ("Charon", "Aoede")
    assert result.second_voice_name == "Aoede"
    host, expert = result.speakers
    assert (host.role, host.voice, host.role_label) == (SpeakerRole.HOST, "Charon", "Gastgeber")
    assert (expert.role, expert.voice, expert.role_label) == (
        SpeakerRole.EXPERT,
        "Aoede",
        "Fachperson",
    )
    assert host.name == script.speaker(SpeakerRole.HOST).name
    assert result.choice_source is ChoiceSource.GEMINI and result.choice_reason == CHOICE["reason"]
    raw = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert raw["second_voice"] == "Aoede" and raw["speakers"][1]["role"] == "expert"
    assert ConversionResult.load(out / "result.json") == result

    calls = dialogue_calls(fake)
    assert calls and not [c for c in fake.calls if c.method == "synthesize_speech"]
    expected = {host.name: "Charon", expert.name: "Aoede"}
    assert all(c.kwargs["speakers"] == expected for c in calls)
    speech = SpeechReport.load(out / "speech.json")
    assert speech.mode is ConversionMode.PODCAST
    assert speech.speakers == expected
    assert speech.chunks[0].turn_ids[0] == "t001"
    assert (out / speech.chunks[0].file).is_file()
    assert VoiceChoice.load(out / "voice_choice.json").second_voice == "Aoede"
    kinds = {f.kind for f in result.files}
    assert {"audio", "podcast_script", "podcast_script_md", "speech"} <= kinds

    assert [e.step for e in events if e.status == "done"] == list(StepId)
    script_done = next(e for e in events if e.step is StepId.SCRIPT and e.status == "done")
    assert "Runden" in script_done.detail
    analyze_done = next(e for e in events if e.step is StepId.ANALYZE and e.status == "done")
    assert "Charon" in analyze_done.detail and "Aoede" in analyze_done.detail
    percents = [e.percent for e in events]
    assert percents == sorted(percents) and percents[-1] == 100


def test_manual_voices_go_into_every_request(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    options = ConvertOptions(
        mode=ConversionMode.PODCAST, voice="Puck", second_voice="Kore", style="ruhig"
    )
    result = convert(pdf, options, client=fake)

    assert {tuple(sorted(c.kwargs["speakers"].values())) for c in dialogue_calls(fake)} == {
        ("Kore", "Puck")
    }
    host, expert = result.speakers
    assert (host.voice, expert.voice) == ("Puck", "Kore")
    assert result.choice_source is ChoiceSource.MANUAL
    assert result.manual == ["voice", "second_voice", "style"]
    schemas = [c.kwargs.get("schema") for c in fake.calls if c.method == "generate_structured"]
    assert not any(s and issubclass(s, PodcastVoiceChoiceAnswer) for s in schemas)


def test_same_voice_for_both_speakers_fails_before_any_work(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    options = ConvertOptions(mode=ConversionMode.PODCAST, voice="Kore", second_voice="kore")
    with pytest.raises(VoiceCatalogError, match="verschiedene Stimmen"):
        convert(pdf, options, client=fake)
    assert fake.calls == []


def test_manual_mode_fills_missing_podcast_voices_with_a_contrasting_pair(
    pdf: Path, clean_env: Path
):
    fake = fake_for(pdf, clean_env)
    result = convert(pdf, ConvertOptions(mode=ConversionMode.PODCAST, auto=False), client=fake)
    assert result.voice != result.second_voice
    assert result.choice_source is ChoiceSource.MANUAL


def test_podcast_choice_failure_falls_back_to_rules_with_warning(pdf: Path, clean_env: Path):
    book = load_book(pdf, clean_env / "probe")
    fake = FakeLLMClient(
        structured_responses={BookProfile: PROFILE, PodcastDraft: dialogue_for(book)}
    )
    result = convert(pdf, PODCAST_MODE, client=fake)
    assert result.choice_source is ChoiceSource.RULES
    assert result.second_voice and result.second_voice != result.voice
    assert any("Regel" in w for w in result.warnings)


def test_audiobook_after_podcast_removes_the_podcast_results(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    convert(pdf, PODCAST_MODE, client=fake)
    out = default_output_dir(pdf)
    assert (out / "podcast.mp3").is_file()

    convert(pdf, ConvertOptions(voice="Kore", style="ruhig"), client=fake_for(pdf, clean_env))
    assert (out / "audiobook.mp3").is_file()
    assert not (out / "podcast.mp3").exists()
    assert not (out / "podcast_script.json").exists()
    result = ConversionResult.load(out / "result.json")
    assert result.speakers == [] and result.second_voice is None
