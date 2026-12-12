"""Tests for `book2audio inspect` (no network, no LLM)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from book2audio import cli
from book2audio.models import Book
from tests.pdf_factory import build_sample_pdf, build_text_pdf

runner = CliRunner()


def test_inspect_prints_summary_and_writes_book_json(clean_env: Path, tmp_path: Path):
    pdf = build_sample_pdf(tmp_path / "sample.pdf")
    out = tmp_path / "ergebnis"

    result = runner.invoke(cli.app, ["inspect", str(pdf), "--out", str(out)])

    assert result.exit_code == 0, result.output
    assert "Testbuch der Wärmelehre" in result.output
    assert "Erika Mustermann" in result.output
    assert "Zeichen" in result.output
    assert "Blöcke" in result.output
    book = Book.load(out / "book.json")
    assert f"{book.body_chars}" in result.output.replace(".", "")
    for block in book.visual_blocks():
        assert (out / block.image_path).is_file()
        assert block.image_path in result.output.replace("\\", "/")


def test_inspect_default_output_dir_uses_file_stem(clean_env: Path):
    pdf = build_sample_pdf(clean_env / "Mein Buch.pdf")

    result = runner.invoke(cli.app, ["inspect", str(pdf)])

    assert result.exit_code == 0, result.output
    assert (clean_env / "output" / "Mein-Buch" / "book.json").is_file()


def test_inspect_reports_truncation(clean_env: Path, tmp_path: Path):
    paragraphs = [f"Absatz {i}. " + "Ein ganz normaler Satz. " * 12 for i in range(40)]
    pdf = build_text_pdf(tmp_path / "lang.pdf", paragraphs)

    result = runner.invoke(
        cli.app, ["inspect", str(pdf), "--out", str(tmp_path / "o"), "--max-chars", "2500"]
    )

    assert result.exit_code == 0, result.output
    assert "gekürzt" in result.output
    assert "2.500" in result.output


def test_inspect_reports_errors_in_german(clean_env: Path, tmp_path: Path):
    path = tmp_path / "notizen.txt"
    path.write_text("Hallo", encoding="utf-8")

    result = runner.invoke(cli.app, ["inspect", str(path)])

    assert result.exit_code == 1
    assert "Fehler:" in result.output
    assert "Traceback" not in result.output


def test_inspect_reads_the_whole_book_without_max_chars(clean_env: Path, tmp_path: Path):
    paragraphs = [f"Absatz {i}. " + "Ein ganz normaler Satz. " * 12 for i in range(40)]
    pdf = build_text_pdf(tmp_path / "lang.pdf", paragraphs)

    result = runner.invoke(cli.app, ["inspect", str(pdf), "--out", str(tmp_path / "o")])

    assert result.exit_code == 0, result.output
    assert "gekürzt" not in result.output
