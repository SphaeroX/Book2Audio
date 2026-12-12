"""Tests for `book2audio convert` and `book2audio voices` (fake client, no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli
from book2audio.audio import read_wav_info
from book2audio.extract import load_book
from book2audio.llm import FakeLLMClient
from book2audio.models import BookProfile, ConversionResult
from book2audio.rewrite import ScriptDraft
from book2audio.voices import STYLE_PRESETS, VOICES
from tests.pdf_factory import build_text_pdf
from tests.test_cli_script import PARAGRAPHS, PROFILE, answers_for

runner = CliRunner()


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def install_fake(monkeypatch: pytest.MonkeyPatch, pdf: Path, tmp: Path) -> FakeLLMClient:
    book = load_book(pdf, tmp / "probe")
    fake = FakeLLMClient(
        structured_responses={BookProfile: PROFILE, ScriptDraft: answers_for(book)}
    )
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)
    return fake


def test_convert_creates_mp3_script_and_intermediate_results(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = install_fake(monkeypatch, pdf, clean_env)

    result = runner.invoke(
        cli.app, ["convert", str(pdf), "--voice", "Rasalgethi", "--style", "sachlich-klar"]
    )

    assert result.exit_code == 0, result.output
    out = Path("output") / "waerme"
    for name in ("audiobook.mp3", "book.json", "profile.json", "script.json", "result.json"):
        assert (out / name).is_file(), name
    assert {c.kwargs["voice"] for c in fake.calls if c.method == "synthesize_speech"} == {
        "Rasalgethi"
    }
    for label in ("Einlesen", "Analyse", "Abbildungen", "Hörbuchfassung", "Vertonung", "Export"):
        assert label in result.output
    assert "audiobook.mp3" in result.output
    assert "Rasalgethi" in result.output and "sachlich-klar" in result.output
    assert "Minuten" in result.output


def test_convert_wav_into_custom_folder(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    install_fake(monkeypatch, pdf, clean_env)
    out = clean_env / "ziel"
    result = runner.invoke(cli.app, ["convert", str(pdf), "--format", "wav", "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert read_wav_info((out / "audiobook.wav").read_bytes()).duration_s > 1
    assert ConversionResult.load(out / "result.json").output_format.value == "wav"


def test_convert_unknown_voice_fails_with_suggestion(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = install_fake(monkeypatch, pdf, clean_env)
    result = runner.invoke(cli.app, ["convert", str(pdf), "--voice", "Rasalgeti"])
    assert result.exit_code == 1
    assert "Rasalgethi" in result.output
    assert fake.calls == []


def test_convert_too_long_style_fails(pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    install_fake(monkeypatch, pdf, clean_env)
    result = runner.invoke(cli.app, ["convert", str(pdf), "--style", "y" * 250])
    assert result.exit_code == 1
    assert "200" in result.output


def test_convert_stage_error_names_the_step(clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: FakeLLMClient())
    result = runner.invoke(cli.app, ["convert", str(clean_env / "fehlt.pdf")])
    assert result.exit_code == 1
    assert "Einlesen" in result.output


def test_voices_lists_catalog_with_properties(clean_env: Path):
    result = runner.invoke(cli.app, ["voices"])
    assert result.exit_code == 0, result.output
    for voice in VOICES:
        assert voice.id in result.output
    assert "männlich" in result.output and "weiblich" in result.output
    assert "Educational Tutor" in result.output
    assert "für Hörbücher empfohlen" in result.output
    assert "mittel" in result.output and "tief" in result.output
    for preset in STYLE_PRESETS:
        assert preset.id in result.output
    assert "200 Zeichen" in result.output
    assert "Standard" in result.output


def test_convert_max_chars_limits_the_run(clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    # Task_14: whole books by default, `--max-chars` for a short trial run.
    long_pdf = build_text_pdf(clean_env / "lang.pdf", PARAGRAPHS * 20, title="Kleine Wärmelehre")
    fake = FakeLLMClient(default_answers=True)
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)

    result = runner.invoke(
        cli.app, ["convert", str(long_pdf), "--max-chars", "800", "--out", str(clean_env / "o")]
    )

    assert result.exit_code == 0, result.output
    converted = ConversionResult.load(clean_env / "o" / "result.json")
    assert converted.processed_chars <= 800 < converted.total_chars


def test_script_accepts_max_chars():
    result = runner.invoke(cli.app, ["script", "--help"])

    assert "--max-chars" in result.output
