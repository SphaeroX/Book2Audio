"""Tests for load_book: format detection, the always-on cost limit and image export."""

from __future__ import annotations

import inspect
import re
from pathlib import Path

import pymupdf
import pytest

from book2audio import config
from book2audio.extract import (
    CorruptFileError,
    ExtractionError,
    NoTextError,
    SourceNotFoundError,
    UnsupportedFormatError,
    detect_format,
    load_book,
)
from book2audio.extract.pdf import extract_pdf
from book2audio.models import BODY_SEPARATOR, Book, FigureBlock, SourceFormat, TableBlock
from tests.conftest import PROJECT_ROOT
from tests.pdf_factory import (
    bar_chart_png,
    build_image_only_pdf,
    build_sample_pdf,
    build_text_pdf,
)

EBOOK = PROJECT_ROOT / "ebook.pdf"
needs_ebook = pytest.mark.skipif(not EBOOK.exists(), reason="ebook.pdf liegt nicht vor")


def long_paragraphs(n: int = 40) -> list[str]:
    return [
        " ".join(f"Absatz {i} enthält den Satz Nummer {j} über Wärme und Größe." for j in range(6))
        for i in range(n)
    ]


# --- format detection -------------------------------------------------------------------


def test_detect_format_by_signature_and_extension(tmp_path: Path):
    pdf = build_sample_pdf(tmp_path / "a.pdf")
    renamed = tmp_path / "ohne_endung.bin"
    renamed.write_bytes(pdf.read_bytes())
    epub = tmp_path / "b.epub"
    epub.write_bytes(b"PK\x03\x04" + b"\x00" * 26 + b"mimetypeapplication/epub+zip")
    mobi = tmp_path / "c.mobi"
    mobi.write_bytes(b"\x00" * 60 + b"BOOKMOBI" + b"\x00" * 20)

    assert detect_format(pdf) is SourceFormat.PDF
    assert detect_format(renamed) is SourceFormat.PDF  # signature wins
    assert detect_format(epub) is SourceFormat.EPUB
    assert detect_format(mobi) is SourceFormat.MOBI


def test_unknown_file_type_raises_unsupported_format(tmp_path: Path):
    path = tmp_path / "notizen.txt"
    path.write_text("Nur Text.", encoding="utf-8")

    with pytest.raises(UnsupportedFormatError) as info:
        load_book(path, tmp_path / "out")

    assert "notizen.txt" in str(info.value)
    assert "PDF" in str(info.value)


def test_pdf_extension_without_pdf_signature_is_corrupt(tmp_path: Path):
    path = tmp_path / "defekt.pdf"
    path.write_bytes(b"\x00\x01\x02 kein PDF")

    with pytest.raises(CorruptFileError) as info:
        load_book(path, tmp_path / "out")

    assert "defekt.pdf" in str(info.value)


def test_missing_file_raises_source_not_found(tmp_path: Path):
    with pytest.raises(SourceNotFoundError):
        load_book(tmp_path / "gibt-es-nicht.pdf", tmp_path / "out")


def test_error_classes_are_distinct_and_share_a_base():
    classes = [UnsupportedFormatError, CorruptFileError, NoTextError, SourceNotFoundError]
    assert len(set(classes)) == 4
    assert all(issubclass(c, ExtractionError) for c in classes)


def test_no_text_error_through_load_book(tmp_path: Path):
    path = build_image_only_pdf(tmp_path / "gescannt.pdf")

    with pytest.raises(NoTextError):
        load_book(path, tmp_path / "out")


def test_formats_without_extractor_are_reported_as_unsupported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from book2audio.extract import loader

    monkeypatch.setattr(loader, "EXTRACTORS", {})
    pdf = build_sample_pdf(tmp_path / "a.pdf")

    with pytest.raises(UnsupportedFormatError) as info:
        load_book(pdf, tmp_path / "out")

    assert "PDF" in str(info.value)


# --- the cost limit -----------------------------------------------------------------------


def test_load_book_reads_the_whole_book_by_default(tmp_path: Path):
    path = build_text_pdf(tmp_path / "lang.pdf", long_paragraphs())

    book = load_book(path, tmp_path / "out")

    assert book.body_chars > 3 * config.PREVIEW_CHARS
    assert book.truncated is False
    assert book.char_limit is None


def test_load_book_applies_an_optional_limit(tmp_path: Path):
    path = build_text_pdf(tmp_path / "lang.pdf", long_paragraphs())

    book = load_book(path, tmp_path / "out", max_chars=config.PREVIEW_CHARS)

    assert book.total_chars > 3 * config.PREVIEW_CHARS
    assert book.body_chars <= config.PREVIEW_CHARS
    assert len(book.body_text()) <= config.PREVIEW_CHARS
    assert book.truncated is True
    assert book.char_limit == config.PREVIEW_CHARS
    assert book.body_text().endswith(".")


@pytest.mark.parametrize("kind", ["sample", "long", "one_huge_paragraph", "ebook"])
def test_no_input_yields_more_than_the_limit(kind: str, tmp_path: Path):
    if kind == "sample":
        path = build_sample_pdf(tmp_path / "s.pdf")
    elif kind == "long":
        path = build_text_pdf(tmp_path / "l.pdf", long_paragraphs(80))
    elif kind == "one_huge_paragraph":
        path = build_text_pdf(tmp_path / "h.pdf", ["Ein Wort ohne Ende " * 600])
    else:
        if not EBOOK.exists():
            pytest.skip("ebook.pdf liegt nicht vor")
        path = EBOOK

    book = load_book(path, tmp_path / "out", max_chars=config.PREVIEW_CHARS)

    assert len(book.body_text()) <= config.PREVIEW_CHARS
    assert len(book.visual_blocks()) <= config.MAX_VISUALS


def test_load_book_limit_is_keyword_only_and_optional():
    params = inspect.signature(load_book).parameters

    assert set(params) == {"path", "output_dir", "max_chars"}
    assert params["max_chars"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["max_chars"].default is None


# --- image export -------------------------------------------------------------------------


def test_images_are_written_relative_to_output_dir(tmp_path: Path):
    path = build_sample_pdf(tmp_path / "sample.pdf")
    out = tmp_path / "out"

    book = load_book(path, out)

    visuals = book.visual_blocks()
    assert [type(v) for v in visuals] == [FigureBlock, TableBlock, FigureBlock]
    for block in visuals:
        assert block.image_path == f"images/{block.id}.{block.image_path.rsplit('.', 1)[1]}"
        image = out / block.image_path
        assert image.is_file()
        assert pymupdf.Pixmap(str(image)).width > 50
    assert sorted(p.name for p in (out / "images").iterdir()) == sorted(
        Path(v.image_path).name for v in visuals
    )


def test_stale_images_from_earlier_runs_are_removed(tmp_path: Path):
    out = tmp_path / "out"
    (out / "images").mkdir(parents=True)
    (out / "images" / "b9999.png").write_bytes(b"alt")

    load_book(build_sample_pdf(tmp_path / "sample.pdf"), out)

    assert not (out / "images" / "b9999.png").exists()


def test_only_images_of_the_kept_range_are_written(tmp_path: Path):
    # Long text first, figure at the very end: the figure lies behind the cut.
    path = build_text_pdf(tmp_path / "lang.pdf", long_paragraphs())
    doc = pymupdf.open(path)
    doc[-1].insert_image(pymupdf.Rect(72, 600, 312, 760), stream=bar_chart_png())
    doc.saveIncr()
    doc.close()

    book = load_book(path, tmp_path / "out", max_chars=config.PREVIEW_CHARS)

    assert book.visual_blocks() == []
    assert not (tmp_path / "out" / "images").exists() or not any(
        (tmp_path / "out" / "images").iterdir()
    )


# --- the real sample book (skipped if missing) --------------------------------------------


@pytest.fixture(scope="module")
def ebook(tmp_path_factory: pytest.TempPathFactory) -> tuple[Book, Path]:
    if not EBOOK.exists():
        pytest.skip("ebook.pdf liegt nicht vor")
    out = tmp_path_factory.mktemp("ebook")
    return load_book(EBOOK, out, max_chars=config.PREVIEW_CHARS), out


@needs_ebook
def test_ebook_metadata(ebook: tuple[Book, Path]):
    book, _ = ebook

    assert book.title == "Sieben kurze Lektionen über Physik"
    assert book.author == "Carlo Rovelli"
    assert book.source_format is SourceFormat.PDF


@needs_ebook
def test_ebook_text_is_limited_and_ends_at_a_boundary(ebook: tuple[Book, Path]):
    book, _ = ebook
    with extract_pdf(EBOOK) as full:
        full_text = full.book.body_text()

    text = book.body_text()
    assert len(text) <= config.PREVIEW_CHARS
    assert book.truncated is True
    assert book.total_chars == len(full_text) > 50_000
    # Task_04: the window starts at the main text (front matter skipped), not at page 1.
    start = full_text.index(text)
    assert start == book.front_matter_chars + len(BODY_SEPARATOR)
    rest = full_text[start + len(text) :]
    assert rest.startswith(BODY_SEPARATOR) or re.search(r"[.!?…][«»“”\"']?$", text)


@needs_ebook
def test_ebook_text_quality(ebook: tuple[Book, Path]):
    book, _ = ebook
    text = book.body_text()

    # Task_04: blurb and author's vita are front matter and no longer part of the window.
    assert text.startswith("Vorwort")
    assert "Hundert schmale Seiten reichen" not in text
    assert "Über dieses Buch" not in text
    assert "Universität Marseille" not in text
    assert "Albert Einstein" in text
    assert "\xad" not in text and "�" not in text
    assert not re.search(r"\w-\s+(?!und\b|oder\b)[a-zäöüß]", text)  # no hyphenation remnants
    assert "  " not in text


@needs_ebook
def test_ebook_images_of_the_opening_pages_are_written(ebook: tuple[Book, Path]):
    book, out = ebook
    figures = [b for b in book.visual_blocks() if isinstance(b, FigureBlock)]
    first_page = book.blocks[0].location.page

    # Task_04: cover, logo and author photo lie in the skipped front matter (pages 1-4).
    assert len(figures) <= config.MAX_VISUALS
    assert first_page >= 5
    for figure in figures:
        assert figure.location.page >= first_page
        assert (out / figure.image_path).is_file()
    images = out / "images"
    written = sorted(p.name for p in images.iterdir()) if images.exists() else []
    assert written == sorted(Path(f.image_path).name for f in figures)
