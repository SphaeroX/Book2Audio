"""Tests for the unified document model (book2audio.models)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from book2audio.models import (
    BODY_SEPARATOR,
    Book,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    SourceFormat,
    SourceLocation,
    TableBlock,
)


def make_book() -> Book:
    return Book(
        title="Testbuch",
        author="Erika Mustermann",
        language="de",
        source_format=SourceFormat.PDF,
        source_name="test.pdf",
        total_chars=1234,
        blocks=[
            HeadingBlock(id="b0001", text="Kapitel 1", level=1, location=SourceLocation(page=1)),
            ParagraphBlock(
                id="b0002",
                text="Erster Absatz über Wärme.",
                location=SourceLocation(page=1, bbox=(72.0, 90.0, 500.0, 120.0)),
            ),
            FigureBlock(
                id="b0003",
                image_path="images/b0003.png",
                caption="Abbildung 1: Diagramm",
                kind="image",
                location=SourceLocation(page=1),
            ),
            TableBlock(
                id="b0004",
                cells=[["Jahr", "Wert"], ["2020", "14,2"]],
                image_path="images/b0004.png",
                caption="Tabelle 1",
            ),
            ParagraphBlock(id="b0005", text="Zweiter Absatz."),
        ],
    )


def test_json_round_trip_preserves_everything():
    book = make_book()

    restored = Book.from_json(book.to_json())

    assert restored == book
    assert isinstance(restored.blocks[2], FigureBlock)
    assert isinstance(restored.blocks[3], TableBlock)
    assert restored.blocks[3].cells == [["Jahr", "Wert"], ["2020", "14,2"]]
    assert restored.blocks[1].location.bbox == (72.0, 90.0, 500.0, 120.0)


def test_json_is_readable_utf8_with_type_tags_and_counts():
    data = make_book().to_json()

    assert "Wärme" in data  # no \u escapes
    assert '"type": "heading"' in data
    assert '"type": "table"' in data
    assert '"body_chars"' in data
    assert '"schema_version": 1' in data


def test_save_and_load_file(tmp_path: Path):
    book = make_book()
    target = tmp_path / "out" / "book.json"

    book.save(target)

    assert Book.load(target) == book
    assert "Wärme" in target.read_text(encoding="utf-8")


def test_body_text_contains_only_headings_and_paragraphs():
    book = make_book()

    text = book.body_text()

    assert text == BODY_SEPARATOR.join(
        ["Kapitel 1", "Erster Absatz über Wärme.", "Zweiter Absatz."]
    )
    assert "Diagramm" not in text and "2020" not in text
    assert book.body_chars == len(text)


def test_helpers_for_text_and_visual_blocks():
    book = make_book()

    assert [b.id for b in book.text_blocks()] == ["b0001", "b0002", "b0005"]
    assert [b.id for b in book.visual_blocks()] == ["b0003", "b0004"]
    assert book.get_block("b0004").type == "table"
    with pytest.raises(KeyError):
        book.get_block("b9999")


def test_block_ids_must_be_unique():
    with pytest.raises(ValidationError):
        Book(
            title="x",
            source_format=SourceFormat.PDF,
            source_name="x.pdf",
            total_chars=2,
            blocks=[ParagraphBlock(id="b1", text="a"), ParagraphBlock(id="b1", text="b")],
        )


def test_heading_level_is_bounded():
    with pytest.raises(ValidationError):
        HeadingBlock(id="b1", text="x", level=0)
    with pytest.raises(ValidationError):
        HeadingBlock(id="b1", text="x", level=7)


def test_defaults_for_unabridged_book():
    book = Book(title="x", source_format="pdf", source_name="x.pdf", total_chars=0)

    assert book.truncated is False
    assert book.char_limit is None
    assert book.omitted_visuals == 0
    assert book.blocks == []
    assert book.source_format is SourceFormat.PDF


def test_front_matter_fields_default_to_nothing_skipped_and_round_trip():
    book = make_book()
    assert book.main_text_start is None
    assert book.front_matter_blocks == 0 and book.front_matter_chars == 0
    assert book.front_matter_skipped is False

    skipped = book.model_copy(
        update={"main_text_start": "Vorwort", "front_matter_blocks": 7, "front_matter_chars": 812}
    )
    data = skipped.to_json()

    assert '"front_matter_skipped": true' in data
    assert Book.from_json(data) == skipped


def test_book_json_without_front_matter_fields_still_loads():
    data = make_book().to_json()
    for key in ("main_text_start", "front_matter_blocks", "front_matter_chars"):
        data = data.replace(f'"{key}"', f'"x_{key}"')

    book = Book.from_json(data)

    assert book.front_matter_skipped is False and book.main_text_start is None
