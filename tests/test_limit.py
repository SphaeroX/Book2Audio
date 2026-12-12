"""Tests for limit_book: the hard cost brake on body text (MAX_SOURCE_CHARS)."""

from __future__ import annotations

import re

import pytest

from book2audio import config
from book2audio.extract import limit_book
from book2audio.models import (
    BODY_SEPARATOR,
    Book,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    TableBlock,
)


def book_of(*blocks) -> Book:
    numbered = []
    for i, block in enumerate(blocks, start=1):
        numbered.append(block.model_copy(update={"id": f"b{i:04d}"}))
    book = Book(title="T", source_format="pdf", source_name="t.pdf", total_chars=0, blocks=numbered)
    return book.model_copy(update={"total_chars": book.body_chars})


def p(text: str) -> ParagraphBlock:
    return ParagraphBlock(id="x", text=text)


def h(text: str) -> HeadingBlock:
    return HeadingBlock(id="x", text=text, level=1)


def fig(caption: str | None = None) -> FigureBlock:
    return FigureBlock(id="x", caption=caption)


def table() -> TableBlock:
    return TableBlock(id="x", cells=[["a", "b"]])


def sentences(n: int, word: str = "Wort") -> str:
    return " ".join(f"Satz {i} hat ein {word} mehr." for i in range(n))


def test_text_shorter_than_limit_stays_unchanged():
    book = book_of(h("Titel"), p("Ein kurzer Absatz."), fig("Abb. 1"), p("Noch einer."))

    limited = limit_book(book, 100)

    assert limited.blocks == book.blocks
    assert limited.truncated is False
    assert limited.char_limit == 100
    assert limited.total_chars == book.total_chars


def test_single_paragraph_over_limit_is_cut_at_sentence_boundary():
    text = sentences(40)
    book = book_of(p(text))

    limited = limit_book(book, 200)

    kept = limited.blocks[0].text
    assert len(kept) <= 200
    assert kept.endswith(".")
    assert text.startswith(kept)
    assert text[len(kept)] == " "  # the next sentence follows
    assert limited.truncated is True
    assert limited.total_chars == len(text)
    assert limited.blocks[0].id == "b0001"


def test_never_cuts_inside_a_word():
    words = " ".join(["Donaudampfschifffahrt"] * 200)  # no sentence end at all
    book = book_of(p(words))

    limited = limit_book(book, 150)

    kept = limited.blocks[0].text
    assert 0 < len(kept) <= 150
    assert all(w == "Donaudampfschifffahrt" for w in kept.split(" "))


def test_cut_prefers_paragraph_boundary_when_next_block_does_not_fit():
    first = "Der erste Absatz endet hier."
    book = book_of(p(first), p("Kein Satzende in diesem sehr langen zweiten Absatz " * 10))

    limited = limit_book(book, 60)

    assert [b.text for b in limited.blocks] == [first]
    assert limited.truncated is True


def test_sentence_end_with_closing_quote_is_a_boundary():
    text = "Er sagte: »Es ist kalt.« Danach ging er nach Hause und schwieg sehr lange Zeit."
    book = book_of(p(text))

    limited = limit_book(book, 40)

    assert limited.blocks[0].text == "Er sagte: »Es ist kalt.«"


def test_abbreviations_are_not_sentence_ends():
    text = "Das gilt z. B. für Wasser. Danach folgt ein weiterer, viel längerer Satz ohne Ende"
    book = book_of(p(text))

    limited = limit_book(book, 30)

    assert limited.blocks[0].text == "Das gilt z. B. für Wasser."


def test_headings_are_never_cut():
    book = book_of(p("Kurz."), h("Eine ziemlich lange Überschrift ohne Punkt"))

    limited = limit_book(book, 20)

    assert [b.text for b in limited.blocks] == ["Kurz."]


def test_figures_behind_the_cut_are_dropped():
    book = book_of(
        p("Erster Satz. Zweiter Satz."),
        fig("vorher"),
        table(),
        p(sentences(30)),
        fig("dahinter"),
        p("Letzter Absatz."),
    )

    limited = limit_book(book, 120)

    types = [b.type for b in limited.blocks]
    assert types == ["paragraph", "figure", "table", "paragraph"]
    assert limited.blocks[1].caption == "vorher"
    assert all(getattr(b, "caption", None) != "dahinter" for b in limited.blocks)


def test_visual_blocks_are_capped_and_counted():
    book = book_of(p("A."), fig("1"), fig("2"), table(), fig("3"), fig("4"), table(), p("B."))

    limited = limit_book(book, 100, max_visuals=4)

    assert [b.type for b in limited.blocks].count("figure") + [
        b.type for b in limited.blocks
    ].count("table") == 4
    assert limited.omitted_visuals == 2
    assert limited.blocks[-1].text == "B."


def test_default_visual_cap_comes_from_config():
    assert config.MAX_VISUALS == 4
    book = book_of(p("A."), *[fig(str(i)) for i in range(6)])

    limited = limit_book(book, 100)

    assert len(limited.visual_blocks()) == 4


def test_captions_and_table_cells_do_not_count():
    long_caption = "x" * 5000
    book = book_of(
        p("Kurz."),
        FigureBlock(id="x", caption=long_caption),
        TableBlock(id="x", cells=[["y" * 5000]]),
    )

    limited = limit_book(book, 50)

    assert limited.blocks == book.blocks
    assert limited.truncated is False


def test_separators_count_towards_the_limit():
    book = book_of(p("a" * 10), p("b" * 10))

    assert limit_book(book, 22).body_chars == 22
    assert [b.text for b in limit_book(book, 21).blocks] == ["a" * 10]


def test_limit_cannot_exceed_max_source_chars():
    book = book_of(p("Kurz."))

    with pytest.raises(ValueError):
        limit_book(book, config.MAX_SOURCE_CHARS + 1)
    with pytest.raises(ValueError):
        limit_book(book, 0)


def test_default_limit_is_max_source_chars():
    paragraphs = [p(sentences(8, word=f"W{i}")) for i in range(60)]
    book = book_of(*paragraphs)
    assert book.body_chars > 3 * config.MAX_SOURCE_CHARS

    limited = limit_book(book)

    assert limited.body_chars <= config.MAX_SOURCE_CHARS
    assert limited.char_limit == config.MAX_SOURCE_CHARS
    assert limited.truncated is True
    body = limited.body_text()
    assert book.body_text().startswith(body)
    assert re.search(r"[.!?]$", body)


def test_result_is_a_new_object_and_input_is_untouched():
    book = book_of(p(sentences(40)))
    before = book.model_copy(deep=True)

    limit_book(book, 100)

    assert book == before


def test_separator_constant():
    assert BODY_SEPARATOR == "\n\n"
