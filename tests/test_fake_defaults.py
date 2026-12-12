"""Default answers of the fake client: a whole conversion runs without configuration (Task_10).

`FakeLLMClient(default_answers=True)` – used by `build_llm_client` in the fake mode
(`BOOK2AUDIO_FAKE_LLM=1`) – answers every structured call of the pipeline with plausible
data derived from the prompt, so the web API and the browser tests (Task_11) run end to end
without network and without costs. Configured answers keep priority.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from book2audio.config import Settings
from book2audio.llm import FakeLLMClient, build_llm_client
from book2audio.models import BookProfile, ChoiceSource, ConversionMode, PodcastScript, Script
from book2audio.pipeline import ConvertOptions, convert
from tests.pdf_factory import build_nonfiction_demo_pdf, build_text_pdf
from tests.test_cli_script import PROFILE
from tests.test_pipeline_podcast import PARAGRAPHS

LONG_PARAGRAPHS = [
    *PARAGRAPHS,
    "Auch im Weltall gilt diese Regel. Ein Stern strahlt seine Wärme in den kalten Raum ab, "
    "und ein Planet, der nah an ihm kreist, wird davon erwärmt (siehe Kapitel 2).",
    "So hängt alles mit allem zusammen: Wärme sucht immer den Ausgleich, bis nirgendwo mehr "
    "ein Unterschied besteht, den sie überbrücken könnte. Weitere Infos: www.example.org.",
]


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", LONG_PARAGRAPHS, title="Kleine Wärmelehre")


def test_build_llm_client_in_fake_mode_has_default_answers(clean_env: Path, monkeypatch):
    monkeypatch.setenv("BOOK2AUDIO_FAKE_LLM", "1")

    client = build_llm_client(Settings())

    assert isinstance(client, FakeLLMClient)
    assert client.default_answers is True


def test_plain_fake_client_still_has_no_default_answers():
    with pytest.raises(LookupError):
        FakeLLMClient().generate_structured("x", BookProfile)


def test_audiobook_runs_end_to_end_with_default_answers(pdf: Path, clean_env: Path):
    fake = FakeLLMClient(default_answers=True)

    result = convert(pdf, ConvertOptions(output_dir=clean_env / "out"), client=fake)

    assert result.mode is ConversionMode.AUDIOBOOK
    assert (clean_env / "out" / result.audio_file).is_file()
    assert result.choice_source is ChoiceSource.GEMINI  # fake "Gemini" answer, not the rules
    assert result.choice_reason
    script = Script.load(clean_env / "out" / "script.json")
    assert script.segments[0].kind.value == "announcement"
    assert "Kleine Wärmelehre" in script.segments[0].text
    text = " ".join(segment.text for segment in script.segments)
    # brackets and URLs of the source are removed (pure spoken text)
    assert "(" not in text and "www." not in text
    assert not any("Regel statt per Gemini" in w for w in result.warnings)


def test_podcast_runs_end_to_end_with_default_answers(pdf: Path, clean_env: Path):
    fake = FakeLLMClient(default_answers=True)

    result = convert(
        pdf,
        ConvertOptions(mode=ConversionMode.PODCAST, output_dir=clean_env / "out"),
        client=fake,
    )

    assert result.mode is ConversionMode.PODCAST
    assert result.audio_file.startswith("podcast.")
    assert result.voice != result.second_voice
    assert len(result.speakers) == 2
    script = PodcastScript.load(clean_env / "out" / "podcast_script.json")
    assert len(script.turns) >= 6
    assert script.turns[0].speaker.value == "host"
    assert any(c.method == "synthesize_dialogue" for c in fake.calls)


def test_book_with_figures_runs_with_default_answers(clean_env: Path):
    pdf = build_nonfiction_demo_pdf(clean_env / "demo.pdf")
    fake = FakeLLMClient(default_answers=True)

    result = convert(pdf, ConvertOptions(output_dir=clean_env / "out"), client=fake)

    script = Script.load(clean_env / "out" / "script.json")
    kinds = [segment.kind.value for segment in script.segments]
    assert "figure" in kinds or "table" in kinds
    assert not any("ausgelassen" in w for w in result.warnings)


def test_manual_choices_are_respected_with_default_answers(pdf: Path, clean_env: Path):
    fake = FakeLLMClient(default_answers=True)

    result = convert(
        pdf,
        ConvertOptions(voice="Puck", output_dir=clean_env / "out"),
        client=fake,
    )

    assert result.voice == "Puck"
    assert result.manual == ["voice"]


def test_configured_answers_win_over_default_answers(pdf: Path, clean_env: Path):
    fake = FakeLLMClient(default_answers=True, structured_responses={BookProfile: PROFILE})

    convert(pdf, ConvertOptions(output_dir=clean_env / "out"), client=fake)

    profile = BookProfile.load(clean_env / "out" / "profile.json")
    assert profile.genre == BookProfile.model_validate(PROFILE).genre
