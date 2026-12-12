"""Tests for the auto mode inside `pipeline.convert` (fake client, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from book2audio import config
from book2audio.extract import load_book
from book2audio.llm import FakeLLMClient, GeminiUnavailableError
from book2audio.models import (
    BookProfile,
    ChoiceSource,
    ConversionMode,
    ConversionResult,
    SpeechReport,
    VoiceChoice,
)
from book2audio.pipeline import ConvertOptions, ProgressEvent, StepId, convert, default_output_dir
from book2audio.rewrite import ScriptDraft
from book2audio.voice_choice import VoiceChoiceAnswer
from book2audio.voices import UnknownVoiceError
from tests.pdf_factory import build_text_pdf
from tests.test_cli_script import PARAGRAPHS, PROFILE, answers_for

CHOICE = {
    "voice": "Sadaltager",
    "style": "didaktisch",
    "reason": "Die kleine Wärmelehre erklärt Physik für Laien; eine ruhige, kundige Stimme "
    "und ein geduldiger, erklärender Stil passen dazu.",
}


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def fake_for(pdf: Path, tmp: Path, choice: object = CHOICE, **kwargs) -> FakeLLMClient:
    book = load_book(pdf, tmp / "probe")
    return FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            ScriptDraft: answers_for(book),
            VoiceChoiceAnswer: choice,
        },
        **kwargs,
    )


def tts_pairs(fake: FakeLLMClient) -> set[tuple[str, str | None]]:
    return {
        (c.kwargs["voice"], c.kwargs["style"])
        for c in fake.calls
        if c.method == "synthesize_speech"
    }


def choice_calls(fake: FakeLLMClient) -> list:
    return [
        c
        for c in fake.calls
        if c.method == "generate_structured" and issubclass(c.kwargs["schema"], VoiceChoiceAnswer)
    ]


def test_options_without_voice_and_style_mean_auto_mode():
    options = ConvertOptions()
    assert options.voice is None and options.style is None and options.auto is True
    assert ConvertOptions(auto=False).auto is False


def test_podcast_mode_is_available_now():
    # Task_09: replaces test_podcast_mode_is_not_available_yet (approved by the project lead).
    assert ConvertOptions(mode=ConversionMode.PODCAST).mode is ConversionMode.PODCAST


def test_auto_mode_uses_the_choice_in_every_request_and_in_result_json(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    events: list[ProgressEvent] = []
    result = convert(pdf, ConvertOptions(), events.append, client=fake)

    didaktisch = "erklärend und geduldig, Schlüsselbegriffe betont, gemäßigtes Tempo"
    assert tts_pairs(fake) == {("Sadaltager", didaktisch)}
    assert len(choice_calls(fake)) == 1
    out = default_output_dir(pdf)
    saved = ConversionResult.load(out / "result.json")
    assert saved == result
    assert (result.voice, result.style) == ("Sadaltager", "didaktisch")
    assert result.auto is True
    assert result.choice_source is ChoiceSource.GEMINI
    assert result.choice_reason == CHOICE["reason"]
    assert result.manual == []
    raw = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert raw["auto"] is True and raw["choice_reason"] == CHOICE["reason"]
    assert raw["choice_source"] == "gemini" and raw["manual"] == []

    choice = VoiceChoice.load(out / "voice_choice.json")
    assert (choice.voice, choice.style, choice.reason) == (
        "Sadaltager",
        "didaktisch",
        CHOICE["reason"],
    )
    assert "voice_choice.json" in {f.name for f in result.files}
    assert SpeechReport.load(out / "speech.json").voice == "Sadaltager"

    analyze_done = next(e for e in events if e.step is StepId.ANALYZE and e.status == "done")
    assert "Sadaltager" in analyze_done.detail and "didaktisch" in analyze_done.detail
    analyze_running = [e for e in events if e.step is StepId.ANALYZE and e.status == "running"]
    assert any(e.detail and "Stimme" in e.detail for e in analyze_running)
    percents = [e.percent for e in events]
    assert percents == sorted(percents)


def test_choice_runs_after_the_analysis_and_before_the_script(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    convert(pdf, ConvertOptions(), client=fake)
    schemas = [c.kwargs["schema"] for c in fake.calls if c.method == "generate_structured"]
    assert schemas[0] is BookProfile
    assert issubclass(schemas[1], VoiceChoiceAnswer)
    assert schemas[2] is ScriptDraft
    assert "Wärmelehre" in choice_calls(fake)[0].prompt


def test_manual_voice_kore_without_style_chooses_only_the_style(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env, choice=dict(CHOICE, voice="Kore"))
    result = convert(pdf, ConvertOptions(voice="Kore"), client=fake)

    assert {voice for voice, _ in tts_pairs(fake)} == {"Kore"}
    assert result.voice == "Kore" and result.style == "didaktisch"
    assert result.manual == ["voice"] and result.auto is True
    assert result.choice_source is ChoiceSource.GEMINI
    schema = choice_calls(fake)[0].kwargs["schema"].model_json_schema()
    assert schema["properties"]["voice"]["enum"] == ["Kore"]


def test_manual_style_without_voice_chooses_only_the_voice(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env, choice=dict(CHOICE, style="sachlich-klar"))
    result = convert(pdf, ConvertOptions(style="sachlich-klar"), client=fake)
    assert result.voice == "Sadaltager" and result.style == "sachlich-klar"
    assert result.manual == ["style"]


def test_manual_voice_and_style_skip_the_choice(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    result = convert(pdf, ConvertOptions(voice="Rasalgethi", style="sachlich-klar"), client=fake)
    assert choice_calls(fake) == []
    assert result.auto is False and result.choice_source is ChoiceSource.MANUAL
    assert result.manual == ["voice", "style"]
    assert result.choice_reason
    assert VoiceChoice.load(default_output_dir(pdf) / "voice_choice.json").auto is False


def test_manual_mode_takes_the_design_defaults_for_missing_parts(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    result = convert(pdf, ConvertOptions(auto=False), client=fake)
    assert choice_calls(fake) == []
    assert (result.voice, result.style) == (config.DEFAULT_VOICE, config.DEFAULT_STYLE)
    assert result.auto is False and result.manual == ["voice", "style"]
    partly = convert(
        pdf, ConvertOptions(auto=False, voice="Charon"), client=fake_for(pdf, clean_env)
    )
    assert (partly.voice, partly.style) == ("Charon", config.DEFAULT_STYLE)


def test_empty_style_means_no_style_and_is_manual(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    result = convert(pdf, ConvertOptions(style=""), client=fake)
    assert result.manual == ["style"] and result.style_instruction is None
    assert {style for _, style in tts_pairs(fake)} == {None}


def test_failing_choice_falls_back_to_the_rules_and_the_run_succeeds(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env, choice=GeminiUnavailableError("überlastet"))
    result = convert(pdf, ConvertOptions(), client=fake)
    assert result.choice_source is ChoiceSource.RULES and result.auto is True
    assert (result.voice, result.style) == ("Rasalgethi", "sachlich-klar")  # rule: Sachbuch
    assert "Sachbuch" in result.choice_reason
    assert any("Regel" in w for w in result.warnings)
    assert (default_output_dir(pdf) / "audiobook.mp3").is_file()


def test_unknown_manual_voice_still_fails_before_any_work(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    with pytest.raises(UnknownVoiceError):
        convert(pdf, ConvertOptions(voice="Rasalgeti"), client=fake)
    assert fake.calls == []
