"""Tests for the auto mode of `book2audio convert` (fake client, no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.extract import load_book
from book2audio.llm import FakeLLMClient
from book2audio.models import BookProfile, ConversionResult
from book2audio.rewrite import ScriptDraft
from book2audio.voice_choice import VoiceChoiceAnswer
from tests.pdf_factory import build_text_pdf
from tests.test_cli_script import PARAGRAPHS, PROFILE, answers_for

runner = CliRunner()

REASON = (
    "Die kleine Wärmelehre ist ein Physik-Sachbuch; die kundige Stimme und der "
    "sachlich-klare Stil passen dazu."
)
CHOICE = {"voice": "Sadaltager", "style": "sachlich-klar", "reason": REASON}


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def install_fake(
    monkeypatch: pytest.MonkeyPatch, pdf: Path, tmp: Path, choice: object = CHOICE
) -> FakeLLMClient:
    book = load_book(pdf, tmp / "probe")
    fake = FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            ScriptDraft: answers_for(book),
            VoiceChoiceAnswer: choice,
        }
    )
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)
    return fake


def voices_sent(fake: FakeLLMClient) -> set[str]:
    return {c.kwargs["voice"] for c in fake.calls if c.method == "synthesize_speech"}


def test_convert_without_voice_and_style_uses_auto_mode(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = install_fake(monkeypatch, pdf, clean_env)
    result = runner.invoke(cli.app, ["convert", str(pdf)])

    assert result.exit_code == 0, result.output
    assert voices_sent(fake) == {"Sadaltager"}
    assert "Auto-Mode" in result.output
    assert "Sadaltager" in result.output and "sachlich-klar" in result.output
    assert f"Begründung: {REASON}" in result.output
    saved = ConversionResult.load(Path("output") / "waerme" / "result.json")
    assert saved.auto is True and saved.choice_reason == REASON


def test_voice_kore_without_style_chooses_only_the_style(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = install_fake(monkeypatch, pdf, clean_env, choice=dict(CHOICE, voice="Kore"))
    result = runner.invoke(cli.app, ["convert", str(pdf), "--voice", "Kore"])

    assert result.exit_code == 0, result.output
    assert voices_sent(fake) == {"Kore"}
    saved = ConversionResult.load(Path("output") / "waerme" / "result.json")
    assert saved.voice == "Kore" and saved.style == "sachlich-klar"
    assert saved.manual == ["voice"]
    assert "Stimme manuell" in result.output and "Stil automatisch" in result.output


def test_auto_flag_is_accepted(pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    fake = install_fake(monkeypatch, pdf, clean_env)
    result = runner.invoke(cli.app, ["convert", str(pdf), "--auto"])
    assert result.exit_code == 0, result.output
    assert voices_sent(fake) == {"Sadaltager"}


def test_manual_flag_uses_the_design_defaults(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = install_fake(monkeypatch, pdf, clean_env)
    result = runner.invoke(cli.app, ["convert", str(pdf), "--manual"])
    assert result.exit_code == 0, result.output
    assert voices_sent(fake) == {config.DEFAULT_VOICE}
    assert "manuell" in result.output


def test_fallback_is_shown_when_gemini_gives_no_valid_choice(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    install_fake(monkeypatch, pdf, clean_env, choice=dict(CHOICE, voice="Gandalf"))
    result = runner.invoke(cli.app, ["convert", str(pdf)])
    assert result.exit_code == 0, result.output
    assert "Rückfallregel" in result.output
    assert "Rasalgethi" in result.output


def test_voices_lists_the_auto_mode_as_default(clean_env: Path):
    result = runner.invoke(cli.app, ["voices"])
    assert result.exit_code == 0, result.output
    assert "Auto-Mode" in result.output
