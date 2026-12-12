"""End-to-end acceptance runs with the sample books (Task_12, `uv run pytest -m live tests/e2e`).

Each test converts one sample book completely through the public CLI (`book2audio convert`)
against the real Gemini API and checks the result from the outside:

- the run ends without error (exit code 0, no error in output or log),
- the audio file exists and an independent decoder (miniaudio) reads it completely,
- duration plausible (1.5–5 minutes), 24 kHz mono, not silent, not clipped, no long holes,
- the processed source text is at most `PREVIEW_CHARS` (2,500) characters (Task_14: whole
  books are the default, acceptance runs stay short with `--max-chars`),
- script not empty and in the language of the book (German),
- `result.json` consistent with the files, the audio and the chosen options.

Unlike the other live tests the results deliberately go to `output/abnahme/<name>/` (ignored by
Git): they are the acceptance artifacts. Costs per run: about 10 API calls and 3 minutes of
audio (a few cents). `ebook.pdf` in auto mode is the completion criterion of the project.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.config import MissingApiKeyError, Settings
from book2audio.models import Book, ConversionResult, PodcastScript, Script
from tests.conftest import PROJECT_ROOT
from tests.e2e.audio_check import AudioReport, inspect_audio

pytestmark = pytest.mark.live

ACCEPTANCE_DIR = PROJECT_ROOT / "output" / "abnahme"
MIN_DURATION_S = 90
MAX_DURATION_S = 300
PREVIEW = str(config.PREVIEW_CHARS)
GERMAN_WORDS = {"und", "der", "die", "nicht"}


def run_convert(source_name: str, out_name: str, *args: str, caplog) -> tuple[str, Path]:
    source = PROJECT_ROOT / source_name
    if not source.is_file():
        pytest.skip(f"{source_name} fehlt – End-to-End-Lauf übersprungen.")
    try:
        Settings(_env_file=PROJECT_ROOT / ".env").require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – End-to-End-Lauf übersprungen.")
    out = ACCEPTANCE_DIR / out_name
    with pytest.MonkeyPatch.context() as patch, caplog.at_level(logging.WARNING):
        patch.chdir(PROJECT_ROOT)
        result = CliRunner().invoke(
            cli.app, ["convert", str(source), *args, "--out", str(out), "--max-chars", PREVIEW]
        )
    print(result.output)
    assert result.exit_code == 0, result.output
    assert "Fehler" not in result.output
    errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
    assert errors == [], errors
    return result.output, out


def check_common(out: Path, audio_name: str) -> tuple[ConversionResult, AudioReport]:
    result = ConversionResult.load(out / "result.json")
    audio = inspect_audio(out / audio_name)
    (out / "abnahme.json").write_text(
        json.dumps(
            {"audio": audio.as_dict(), "warnings": result.warnings}, indent=2, ensure_ascii=False
        ),
        encoding="utf-8",
    )
    print(audio.summary())
    print("Warnungen:", result.warnings or "keine")

    # audio: complete, plausible, audible
    assert MIN_DURATION_S <= audio.duration_s <= MAX_DURATION_S
    assert (audio.file_sample_rate, audio.sample_rate, audio.channels) == (24000, 24000, 1)
    assert not audio.silent
    assert audio.peak_dbfs < -0.1 and audio.clipped_samples == 0
    assert audio.longest_silence_s < 4.0

    # short run (`--max-chars`): at most 2,500 characters of body text
    book = Book.load(out / "book.json")
    assert book.body_chars <= config.PREVIEW_CHARS
    assert result.processed_chars == book.body_chars
    assert result.total_chars > config.PREVIEW_CHARS  # the book itself is longer

    # result.json consistent with the files
    assert result.audio_file == audio_name
    assert result.duration_s == pytest.approx(audio.duration_s, abs=0.3)
    assert result.output_format.value == "mp3"
    for item in result.files:
        path = out / item.name
        assert path.is_file(), item.name
        assert path.stat().st_size == item.bytes, item.name
    assert result.tts_requests >= result.chunks >= 1
    return result, audio


def german(text: str) -> bool:
    return set(re.findall(r"\w+", text.lower())) >= GERMAN_WORDS


def test_ebook_pdf_auto_audiobook_end_to_end(caplog):
    """Completion criterion: ebook.pdf, auto mode, audiobook → playable MP3."""
    output, out = run_convert("ebook.pdf", "e2e-ebook-pdf-hoerbuch", caplog=caplog)
    result, _ = check_common(out, "audiobook.mp3")

    assert result.mode.value == "audiobook"
    assert result.auto is True
    assert result.choice_source.value == "gemini", result.warnings
    assert result.choice_reason and len(result.choice_reason) > 20
    script = Script.load(out / "script.json")
    assert script.segments and script.language.startswith("de")
    assert german(script.full_text())
    assert script.source_chars <= config.PREVIEW_CHARS
    assert result.script_chars == script.script_chars
    assert result.segments == len(script.segments)
    assert "audiobook.mp3" in output


def test_ebook_epub_manual_voice_and_style_end_to_end(caplog):
    output, out = run_convert(
        "ebook.epub",
        "ebook-epub-hoerbuch",
        "--voice",
        "Sulafat",
        "--style",
        "ruhig",
        caplog=caplog,
    )
    result, _ = check_common(out, "audiobook.mp3")

    assert (result.voice, result.style) == ("Sulafat", "ruhig")
    assert result.auto is False and result.choice_source.value == "manual"
    script = Script.load(out / "script.json")
    assert script.segments and script.language.startswith("de")
    assert german(script.full_text())
    assert script.source_chars <= config.PREVIEW_CHARS


def test_book_mobi_podcast_end_to_end(caplog):
    output, out = run_convert("book.mobi", "book-mobi-podcast", "--mode", "podcast", caplog=caplog)
    result, _ = check_common(out, "podcast.mp3")

    assert result.mode.value == "podcast"
    assert result.auto is True
    assert result.second_voice and result.second_voice != result.voice
    assert len(result.speakers) == 2
    script = PodcastScript.load(out / "podcast_script.json")
    assert len(script.turns) >= 6
    assert {turn.speaker for turn in script.turns} == {s.role for s in script.speakers}
    assert script.language.startswith("de")
    assert german(" ".join(turn.text for turn in script.turns))
    assert script.source_chars <= config.PREVIEW_CHARS
    assert "podcast.mp3" in output
