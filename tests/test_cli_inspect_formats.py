"""`book2audio inspect` for EPUB and MOBI and the reported main text start."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from book2audio import cli
from book2audio.models import Book
from tests.epub_factory import Doc, build_epub, build_epub_with_front_matter, chapter_text
from tests.mobi_factory import build_sample_mobi

runner = CliRunner()


def test_inspect_epub_shows_metadata_and_main_text_start(clean_env: Path, tmp_path: Path):
    path = build_epub_with_front_matter(tmp_path / "front.epub")
    out = tmp_path / "o"

    result = runner.invoke(cli.app, ["inspect", str(path), "--out", str(out)])

    assert result.exit_code == 0, result.output
    assert "Testbuch der Wärmelehre" in result.output
    assert "Erika Mustermann" in result.output
    assert "EPUB" in result.output
    start_line = next(line for line in result.output.splitlines() if line.startswith("Beginn:"))
    assert "Kapitel 1" in start_line
    assert "Titelei übersprungen" in start_line
    book = Book.load(out / "book.json")
    assert book.main_text_start == "Kapitel 1"
    assert f"{book.front_matter_chars:,}".replace(",", ".") in start_line


def test_inspect_reports_document_start_without_front_matter(clean_env: Path, tmp_path: Path):
    path = build_epub(
        tmp_path / "plain.epub",
        [Doc("k.xhtml", f"<h1>Kapitel 1</h1><p>{chapter_text('Wärme', 10)}</p>")],
    )

    result = runner.invoke(cli.app, ["inspect", str(path), "--out", str(tmp_path / "o")])

    assert result.exit_code == 0, result.output
    assert "Beginn:   Dokumentanfang" in result.output


def test_inspect_mobi_lists_figures_with_their_section(clean_env: Path, tmp_path: Path):
    path = build_sample_mobi(tmp_path / "sample.mobi")

    result = runner.invoke(cli.app, ["inspect", str(path), "--out", str(tmp_path / "o")])

    assert result.exit_code == 0, result.output
    assert "MOBI" in result.output
    assert "Abbildung, book.html:" in result.output
    assert "Abbildung 1: Ein graues Feld" in result.output


def test_inspect_help_names_all_formats():
    result = runner.invoke(cli.app, ["inspect", "--help"])

    assert "PDF, EPUB, MOBI" in result.output
