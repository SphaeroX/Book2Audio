"""Tests for the PDF extractor (fixture PDFs built with PyMuPDF)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pymupdf
import pytest

from book2audio.extract import CorruptFileError, NoTextError
from book2audio.extract.base import Extraction
from book2audio.extract.pdf import extract_pdf
from book2audio.models import FigureBlock, HeadingBlock, ParagraphBlock, TableBlock
from tests.pdf_factory import HEADER_TEXT, TABLE_ROWS, build_image_only_pdf, build_sample_pdf


@pytest.fixture(scope="module")
def sample_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_sample_pdf(tmp_path_factory.mktemp("pdf") / "sample.pdf")


@pytest.fixture(scope="module")
def extraction(sample_pdf: Path) -> Iterator[Extraction]:
    with extract_pdf(sample_pdf) as result:
        yield result


def paragraphs(extraction: Extraction) -> list[str]:
    return [b.text for b in extraction.book.blocks if isinstance(b, ParagraphBlock)]


def test_blocks_in_reading_order(extraction: Extraction):
    kinds = [b.type for b in extraction.book.blocks]

    assert kinds == [
        "heading",
        "paragraph",
        "paragraph",
        "figure",
        "heading",
        "paragraph",
        "table",
        "paragraph",
        "figure",
        "paragraph",
    ]
    texts = [getattr(b, "text", "") for b in extraction.book.blocks]
    assert texts[0] == "Kapitel 1: Wärme und Licht"
    assert texts[4] == "1.1 Messwerte"
    assert texts[-1] == "Zum Schluss ein letzter Absatz mit Größe, Maß und Übermut."


def test_heading_levels_follow_font_size(extraction: Extraction):
    headings = [b for b in extraction.book.blocks if isinstance(b, HeadingBlock)]

    assert [(h.text, h.level) for h in headings] == [
        ("Kapitel 1: Wärme und Licht", 1),
        ("1.1 Messwerte", 2),
    ]


def test_hyphenated_words_are_joined(extraction: Extraction):
    first = paragraphs(extraction)[0]

    assert first.startswith("Die Thermodynamik beschreibt, wie Wärme und Arbeit zusammenhängen.")
    assert "Gell-Mann" in first  # real hyphen before a capital letter stays
    assert "Ther-" not in first
    assert "Ein- und Ausgang" in paragraphs(extraction)[1]


def test_lines_are_joined_into_paragraphs(extraction: Extraction):
    second = paragraphs(extraction)[1]

    assert second == (
        "Ein zweiter Absatz beginnt eingerückt. Er erklärt den Ein- und "
        "Ausgang von Energie in einem geschlossenen System ohne Verluste."
    )


def test_running_header_footer_and_page_numbers_are_removed(extraction: Extraction):
    body = extraction.book.body_text()

    assert HEADER_TEXT not in body
    assert "Seite 1" not in body and "Seite 3" not in body


def test_paragraph_continues_across_pages(extraction: Extraction):
    assert (
        "Nach der Tabelle folgt ein langer Absatz, der am Ende der Seite noch nicht "
        "abgeschlossen ist und deshalb auf der nächsten Seite weitergeht, bis der Satz hier endet."
    ) in paragraphs(extraction)


def test_embedded_image_with_caption(extraction: Extraction):
    figure = extraction.book.blocks[3]

    assert isinstance(figure, FigureBlock)
    assert figure.kind == "image"
    assert figure.caption == "Abbildung 1: Jahresmittel der Temperatur"
    assert figure.location.page == 1
    data = extraction.assets[figure.id]()
    pix = pymupdf.Pixmap(data.data)
    assert (pix.width, pix.height) == (240, 160)
    assert data.extension in {"png", "jpeg"}


def test_caption_is_not_body_text(extraction: Extraction):
    assert "Abbildung 1" not in extraction.book.body_text()
    assert "Tabelle 1" not in extraction.book.body_text()


def test_tiny_and_duplicate_images_are_skipped(extraction: Extraction):
    images = [b for b in extraction.book.blocks if isinstance(b, FigureBlock) and b.kind == "image"]

    assert len(images) == 1


def test_table_cells_caption_and_image(extraction: Extraction):
    table = extraction.book.blocks[6]

    assert isinstance(table, TableBlock)
    assert table.cells == TABLE_ROWS
    assert table.caption == "Tabelle 1: Messwerte"
    data = extraction.assets[table.id]()
    assert pymupdf.Pixmap(data.data).width > 100
    assert "14,2" not in extraction.book.body_text()


def test_vector_drawing_is_rendered_as_figure(extraction: Extraction):
    drawing = extraction.book.blocks[8]

    assert isinstance(drawing, FigureBlock)
    assert drawing.kind == "drawing"
    assert drawing.location.page == 3
    assert pymupdf.Pixmap(extraction.assets[drawing.id]().data).width > 100
    assert "Q1" not in extraction.book.body_text()  # axis labels belong to the drawing


def test_metadata(extraction: Extraction):
    book = extraction.book

    assert book.title == "Testbuch der Wärmelehre"
    assert book.author == "Erika Mustermann"
    assert book.language == "de"
    assert book.source_format == "pdf"
    assert book.source_name == "sample.pdf"
    assert book.total_chars == book.body_chars
    assert book.truncated is False


def test_block_ids_are_unique_and_stable(sample_pdf: Path, extraction: Extraction):
    ids = [b.id for b in extraction.book.blocks]
    assert len(set(ids)) == len(ids)
    assert ids[0] == "b0001"

    with extract_pdf(sample_pdf) as again:
        assert [b.id for b in again.book.blocks] == ids
        assert again.book == extraction.book


def test_locations_have_page_and_bbox(extraction: Extraction):
    for block in extraction.book.blocks:
        assert block.location is not None
        assert block.location.page in {1, 2, 3}
        x0, y0, x1, y1 = block.location.bbox
        assert x0 < x1 and y0 < y1


def test_title_falls_back_to_file_name(tmp_path: Path):
    path = tmp_path / "Mein_Buch.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Nur ein Satz.", fontsize=11)
    doc.save(path)

    with extract_pdf(path) as result:
        assert result.book.title == "Mein_Buch"
        assert result.book.author is None
        assert result.book.language is None


def test_pdf_without_text_raises_no_text_error(tmp_path: Path):
    path = build_image_only_pdf(tmp_path / "scan.pdf")

    with pytest.raises(NoTextError) as info:
        extract_pdf(path)

    assert "scan.pdf" in str(info.value)
    assert "OCR" in str(info.value)


def test_broken_pdf_raises_corrupt_file_error(tmp_path: Path):
    path = tmp_path / "kaputt.pdf"
    path.write_bytes(b"%PDF-1.4\n das ist kein echtes PDF\n%%EOF")

    with pytest.raises(CorruptFileError) as info:
        extract_pdf(path)

    assert "kaputt.pdf" in str(info.value)


def test_detail_budget_skips_table_detection_far_behind_the_cut(tmp_path: Path):
    from tests.pdf_factory import build_text_pdf

    paragraphs = [f"Absatz {i} mit einem ganz normalen Satz. " * 6 for i in range(60)]
    path = build_text_pdf(tmp_path / "lang.pdf", paragraphs)
    doc = pymupdf.open(path)
    page = doc[-1]
    for r, row in enumerate(TABLE_ROWS):
        for c, cell in enumerate(row):
            rect = pymupdf.Rect(72 + c * 90, 650 + r * 20, 162 + c * 90, 670 + r * 20)
            page.draw_rect(rect, color=(0, 0, 0), width=0.8)
            page.insert_text((rect.x0 + 4, rect.y1 - 6), cell, fontsize=10)
    doc.saveIncr()
    doc.close()

    with extract_pdf(path) as full, extract_pdf(path, detail_chars=2500) as limited:
        assert [b.type for b in full.book.visual_blocks()] == ["table"]
        assert limited.book.visual_blocks() == []
        assert limited.book.body_text().startswith(full.book.body_text())
        assert "14,2" in limited.book.body_text()  # table text counts towards total_chars


def test_detail_budget_does_not_change_the_limited_result(sample_pdf: Path):
    from book2audio.extract import limit_book

    with extract_pdf(sample_pdf) as full, extract_pdf(sample_pdf, detail_chars=300) as fast:
        fast_limited, full_limited = limit_book(fast.book, 300), limit_book(full.book, 300)
        # Only the informational total_chars may differ (text of later drawings/tables).
        assert fast_limited.blocks == full_limited.blocks
        assert fast_limited.truncated and full_limited.truncated
