"""Tests for `book2audio convert --mode podcast` (fake client, no network, Task_09)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli
from book2audio.models import ConversionResult
from tests.pdf_factory import build_text_pdf
from tests.test_pipeline_podcast import PARAGRAPHS, dialogue_calls, fake_for

runner = CliRunner()


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def test_voice_a_and_voice_b_lead_to_requests_with_exactly_these_voices(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = fake_for(pdf, clean_env)
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)
    out = clean_env / "podcast"

    result = runner.invoke(
        cli.app,
        ["convert", str(pdf), "--mode", "podcast", "--voice-a", "Puck", "--voice-b", "Kore",
         "--out", str(out)],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    calls = dialogue_calls(fake)
    assert calls
    assert {frozenset(c.kwargs["speakers"].values()) for c in calls} == {
        frozenset({"Puck", "Kore"})
    }
    saved = ConversionResult.load(out / "result.json")
    assert (saved.voice, saved.second_voice) == ("Puck", "Kore")
    host, expert = saved.speakers
    assert f"{host.name} (Gastgeber): Puck" in result.output
    assert f"{expert.name} (Fachperson): Kore" in result.output
    assert "Podcast:" in result.output and "podcast.mp3" in result.output
    assert "Stimme A manuell, Stimme B manuell, Stil automatisch" in result.output


def test_podcast_auto_mode_names_both_voices_and_the_reason(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = fake_for(pdf, clean_env)
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)

    result = runner.invoke(cli.app, ["convert", str(pdf), "--mode", "podcast"])

    assert result.exit_code == 0, result.output
    assert "Charon" in result.output and "Aoede" in result.output
    assert "Auto-Mode (Gemini)" in result.output
    assert "Stimme A automatisch, Stimme B automatisch, Stil automatisch" in result.output
    assert "Begründung:" in result.output


def test_same_voice_for_both_speakers_is_rejected(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = fake_for(pdf, clean_env)
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)

    result = runner.invoke(
        cli.app,
        ["convert", str(pdf), "--mode", "podcast", "--voice-a", "Kore", "--voice-b", "Kore"],
    )

    assert result.exit_code == 1
    assert "verschiedene Stimmen" in result.output
    assert fake.calls == []


def test_voice_b_without_podcast_mode_is_rejected(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = fake_for(pdf, clean_env)
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)

    result = runner.invoke(cli.app, ["convert", str(pdf), "--voice-b", "Kore"])

    assert result.exit_code == 1
    assert "Podcast" in result.output
    assert fake.calls == []
