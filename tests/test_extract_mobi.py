"""Tests for the MOBI extractor (fixtures are built in the test)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pymupdf
import pytest

from book2audio.extract import CorruptFileError, EncryptedFileError, load_book
from book2audio.extract import mobi as mobi_module
from book2audio.extract.mobi import extract_mobi
from book2audio.models import FigureBlock, HeadingBlock, ParagraphBlock, SourceFormat
from tests.conftest import PROJECT_ROOT
from tests.mobi_factory import build_mobi_bytes, build_sample_mobi


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return build_sample_mobi(tmp_path / "sample.mobi")


@pytest.fixture
def private_tempdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect the system temp directory, so leftovers can be detected."""
    temp = tmp_path / "systemp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    return temp


def test_metadata_comes_from_the_mobi_header(sample: Path):
    with extract_mobi(sample) as extraction:
        book = extraction.book

    assert book.title == "Testbuch der Wärmelehre"
    assert book.author == "Erika Mustermann"
    assert book.language == "de"
    assert book.source_format is SourceFormat.MOBI
    assert book.source_name == "sample.mobi"


def test_html_is_turned_into_blocks_with_mobi_style_headings(sample: Path):
    with extract_mobi(sample) as extraction:
        blocks = extraction.book.blocks

    assert [type(b) for b in blocks] == [
        HeadingBlock,
        ParagraphBlock,
        ParagraphBlock,
        FigureBlock,
        HeadingBlock,
        ParagraphBlock,
    ]
    assert blocks[0].text == "Kapitel 1"
    assert blocks[1].text.startswith("Grüße aus Köln: Wärme, Größe und Maß.")
    assert blocks[2].text == "Die Elementarteilchen sind klein."  # page marker removed
    assert blocks[4].text == "Kapitel 2"


def test_images_are_exported(sample: Path):
    with extract_mobi(sample) as extraction:
        figure = next(b for b in extraction.book.blocks if isinstance(b, FigureBlock))
        image = extraction.assets[figure.id]()

    assert figure.caption == "Abbildung 1: Ein graues Feld"
    assert image.extension == "png"
    assert pymupdf.Pixmap(image.data).width == 120


def test_unpacking_leaves_no_files_behind(sample: Path, private_tempdir: Path, tmp_path: Path):
    before = sorted(p.name for p in tmp_path.iterdir())

    with extract_mobi(sample) as extraction:
        extraction.assets[next(iter(extraction.assets))]()  # images stay readable

    assert list(private_tempdir.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_load_book_reads_mobi(sample: Path, tmp_path: Path):
    out = tmp_path / "out"

    book = load_book(sample, out)

    assert book.source_format is SourceFormat.MOBI
    assert "Elementarteilchen" in book.body_text()
    figure = book.visual_blocks()[0]
    assert (out / figure.image_path).is_file()


def test_fallback_to_pymupdf_when_unpacking_fails(
    sample: Path, monkeypatch: pytest.MonkeyPatch, private_tempdir: Path
):
    def broken(*args: object, **kwargs: object) -> None:
        raise ValueError("unpack kaputt")

    monkeypatch.setattr(mobi_module, "_unpack_book", broken)

    with extract_mobi(sample) as extraction:
        book = extraction.book

    assert book.title == "Testbuch der Wärmelehre"
    assert book.author == "Erika Mustermann"
    assert "Grüße aus Köln" in book.body_text()
    assert "Zweiter Absatz." in book.body_text()
    assert list(private_tempdir.iterdir()) == []


# --- errors ---------------------------------------------------------------------------------


@pytest.mark.parametrize("keep", [70, 200, 0.5])
def test_truncated_mobi_is_reported_as_corrupt(sample: Path, tmp_path: Path, keep: float):
    data = sample.read_bytes()
    cut = tmp_path / "abgeschnitten.mobi"
    cut.write_bytes(data[: int(len(data) * keep) if keep < 1 else keep])

    with pytest.raises(CorruptFileError) as info:
        load_book(cut, tmp_path / "out")

    assert "abgeschnitten.mobi" in str(info.value)
    assert "MOBI" in str(info.value)


def test_drm_protected_mobi_is_reported(tmp_path: Path):
    path = tmp_path / "drm.mobi"
    path.write_bytes(build_mobi_bytes("<p>Geheim.</p>", encryption=2))

    with pytest.raises(EncryptedFileError) as info:
        load_book(path, tmp_path / "out")

    assert "drm.mobi" in str(info.value)


def test_sample_mobi_unpacks_without_leftovers(private_tempdir: Path):
    path = PROJECT_ROOT / "book.mobi"
    if not path.exists():
        pytest.skip("book.mobi liegt nicht vor")

    with extract_mobi(path) as extraction:
        assert extraction.book.total_chars > 50_000

    assert list(private_tempdir.iterdir()) == []
