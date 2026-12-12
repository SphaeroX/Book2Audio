"""Tests for the EPUB extractor (fixtures are built in the test)."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf
import pytest

from book2audio.extract import (
    CorruptFileError,
    EncryptedFileError,
    NoTextError,
    load_book,
)
from book2audio.extract.epub import extract_epub
from book2audio.models import (
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    SourceFormat,
    TableBlock,
)
from tests.epub_factory import (
    Doc,
    build_epub,
    build_epub_with_front_matter,
    build_sample_epub,
    chapter_text,
)
from tests.pdf_factory import TABLE_ROWS


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return build_sample_epub(tmp_path / "sample.epub")


def test_metadata_from_the_opf(sample: Path):
    with extract_epub(sample) as extraction:
        book = extraction.book

    assert book.title == "Testbuch der Wärmelehre"
    assert book.author == "Erika Mustermann"
    assert book.language == "de"
    assert book.source_format is SourceFormat.EPUB
    assert book.source_name == "sample.epub"


def test_blocks_follow_the_spine_and_skip_cover_and_navigation(sample: Path):
    with extract_epub(sample) as extraction:
        blocks = extraction.book.blocks

    summary = [(type(b).__name__, getattr(b, "text", "")[:20]) for b in blocks]
    assert summary == [
        ("HeadingBlock", "Kapitel 1: Wärme und"),
        ("ParagraphBlock", "Satz 0 über Wärme er"),
        ("ParagraphBlock", "Ein zweiter Absatz m"),
        ("FigureBlock", ""),
        ("HeadingBlock", "1.1 Messwerte"),
        ("ParagraphBlock", "Satz 0 über Messwert"),
        ("HeadingBlock", "Kapitel 2: Arbeit"),
        ("TableBlock", ""),
        ("ParagraphBlock", "Zum Schluss ein letz"),
    ]
    assert [b.id for b in blocks] == [f"b{i:04d}" for i in range(1, len(blocks) + 1)]
    assert blocks[0].level == 1 and blocks[4].level == 2
    assert blocks[2].text == "Ein zweiter Absatz mit „Anführungszeichen“ und &."
    assert blocks[0].location.section == "Text/kapitel1.xhtml"
    assert blocks[6].location.section == "Text/kapitel2.xhtml"


def test_figure_image_is_exported_with_caption_and_alt_text(sample: Path):
    with extract_epub(sample) as extraction:
        figure = next(b for b in extraction.book.blocks if isinstance(b, FigureBlock))
        image = extraction.assets[figure.id]()

    assert figure.caption == "Abbildung 1: Jahresmittel der Temperatur"
    assert figure.alt_text == "Balkendiagramm"
    assert image.extension == "png"
    assert pymupdf.Pixmap(image.data).width == 240
    assert "Jahresmittel" not in extraction.book.body_text()


def test_table_has_cells_and_caption(sample: Path):
    with extract_epub(sample) as extraction:
        table = next(b for b in extraction.book.blocks if isinstance(b, TableBlock))

    assert table.cells == TABLE_ROWS
    assert table.caption == "Tabelle 1: Messwerte"
    assert "2021" not in extraction.book.body_text()


def test_total_chars_is_the_body_text_of_the_whole_book(sample: Path):
    with extract_epub(sample) as extraction:
        book = extraction.book

    assert book.total_chars == book.body_chars > 0


@pytest.mark.parametrize("toc_kind", ["nav", "ncx"])
def test_outline_from_nav_or_ncx_points_to_blocks(tmp_path: Path, toc_kind: str):
    path = build_sample_epub(tmp_path / "s.epub", toc_kind=toc_kind)

    with extract_epub(path) as extraction:
        outline = extraction.outline
        blocks = {b.id: b for b in extraction.book.blocks}

    assert [(e.title, e.level) for e in outline] == [
        ("Kapitel 1: Wärme und Licht", 1),
        ("1.1 Messwerte", 2),
        ("Kapitel 2: Arbeit", 1),
    ]
    assert [blocks[e.block_id].text for e in outline] == [e.title for e in outline]


def test_author_in_sort_form_is_turned_around(tmp_path: Path):
    path = build_epub(
        tmp_path / "a.epub",
        [Doc("a.xhtml", f"<p>{chapter_text('x')}</p>")],
        author="Rovelli, Carlo",
        language="deu",
    )

    with extract_epub(path) as extraction:
        assert extraction.book.author == "Carlo Rovelli"
        assert extraction.book.language == "de"


def test_linear_no_documents_are_skipped(tmp_path: Path):
    path = build_epub(
        tmp_path / "l.epub",
        [
            Doc("a.xhtml", "<p>Haupttext.</p>"),
            Doc("fn.xhtml", "<p>Fußnote.</p>", linear=False),
        ],
    )

    with extract_epub(path) as extraction:
        assert extraction.book.body_text() == "Haupttext."


def test_documents_in_legacy_encodings_are_decoded(tmp_path: Path):
    path = tmp_path / "enc.epub"
    build_epub(path, [Doc("a.xhtml", "<p>Platzhalter</p>")])
    markup = (
        '<?xml version="1.0" encoding="windows-1252"?><html><body><p>Größe und Maß.</p>'
        "</body></html>"
    ).encode("cp1252")
    with zipfile.ZipFile(path) as source:
        entries = {name: source.read(name) for name in source.namelist()}
    entries["OEBPS/a.xhtml"] = markup
    with zipfile.ZipFile(path, "w") as target:
        for name, data in entries.items():
            target.writestr(name, data)

    with extract_epub(path) as extraction:
        assert extraction.book.body_text() == "Größe und Maß."


def test_load_book_reads_epub_and_writes_images(tmp_path: Path):
    path = build_sample_epub(tmp_path / "sample.epub")
    out = tmp_path / "out"

    book = load_book(path, out)

    assert book.source_format is SourceFormat.EPUB
    figure = next(b for b in book.visual_blocks() if isinstance(b, FigureBlock))
    assert figure.image_path == f"images/{figure.id}.png"
    assert (out / figure.image_path).is_file()
    assert isinstance(book.blocks[0], HeadingBlock)


def test_load_book_skips_epub_front_matter(tmp_path: Path):
    path = build_epub_with_front_matter(tmp_path / "front.epub")

    book = load_book(path, tmp_path / "out")

    assert book.main_text_start == "Kapitel 1"
    assert book.front_matter_skipped is True
    assert book.body_text().startswith("Kapitel 1\n\nSatz 0 über Wärme")
    assert "Über dieses Buch" not in book.body_text()
    assert "ISBN" not in book.body_text()
    assert isinstance(book.blocks[1], ParagraphBlock)


# --- errors ---------------------------------------------------------------------------------


def test_broken_zip_is_reported_as_corrupt(tmp_path: Path):
    path = tmp_path / "kaputt.epub"
    path.write_bytes(b"PK\x03\x04" + b"\x00" * 26 + b"mimetypeapplication/epub+zip" + b"\xff" * 50)

    with pytest.raises(CorruptFileError) as info:
        load_book(path, tmp_path / "out")

    assert "kaputt.epub" in str(info.value)
    assert "EPUB" in str(info.value)


def test_epub_without_spine_is_reported_as_corrupt(tmp_path: Path):
    path = build_epub(tmp_path / "ohne.epub", [Doc("a.xhtml", "<p>Text.</p>")], with_spine=False)

    with pytest.raises(CorruptFileError):
        load_book(path, tmp_path / "out")


def test_epub_without_container_is_reported_as_corrupt(tmp_path: Path):
    path = tmp_path / "leer.epub"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr("OEBPS/a.xhtml", "<p>Text.</p>")

    with pytest.raises(CorruptFileError):
        load_book(path, tmp_path / "out")


def test_drm_protected_epub_is_reported(tmp_path: Path):
    path = build_epub(tmp_path / "drm.epub", [Doc("a.xhtml", "<p>Text.</p>")], encrypted=True)

    with pytest.raises(EncryptedFileError) as info:
        load_book(path, tmp_path / "out")

    assert "drm.epub" in str(info.value)


def test_epub_without_text_raises_no_text(tmp_path: Path):
    path = build_epub(tmp_path / "bild.epub", [Doc("a.xhtml", "<div></div>")])

    with pytest.raises(NoTextError):
        load_book(path, tmp_path / "out")
