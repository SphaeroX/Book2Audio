"""Tests for splitting a whole book into parts for the script stage (Task_14)."""

from __future__ import annotations

from book2audio.models import (
    Book,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    SourceFormat,
)
from book2audio.parts import part_chars, split_into_parts

_counter = iter(range(1, 100_000))


def _id() -> str:
    return f"b{next(_counter):04d}"


def p(chars: int) -> ParagraphBlock:
    return ParagraphBlock(id=_id(), text="x" * chars)


def h(text: str = "Kapitel") -> HeadingBlock:
    return HeadingBlock(id=_id(), text=text, level=1)


def fig() -> FigureBlock:
    return FigureBlock(id=_id())


def book_of(*blocks) -> Book:
    return Book(
        title="Langes Buch",
        author="Erika Mustermann",
        source_format=SourceFormat.PDF,
        source_name="lang.pdf",
        total_chars=1,
        blocks=list(blocks),
    )


def ids(parts: list[Book]) -> list[list[str]]:
    return [[b.id for b in part.blocks] for part in parts]


def test_short_book_is_one_part_and_unchanged():
    book = book_of(h(), p(500), p(500))

    parts = split_into_parts(book, {}, 8000)

    assert len(parts) == 1
    assert parts[0] == book


def test_parts_keep_every_block_in_order():
    blocks = [p(1000) for _ in range(30)]
    book = book_of(*blocks)

    parts = split_into_parts(book, {}, 4000)

    assert [b for part in ids(parts) for b in part] == [b.id for b in blocks]
    assert all(part_chars(part, {}) <= 4000 for part in parts)
    assert len(parts) >= 8


def test_cut_prefers_the_position_before_a_heading():
    first = [h("Eins"), p(1500), p(1500)]
    second = [h("Zwei"), p(1500), p(1500)]
    book = book_of(*first, *second)

    parts = split_into_parts(book, {}, 4000)

    assert ids(parts) == [[b.id for b in first], [b.id for b in second]]


def test_a_part_never_ends_with_a_heading():
    blocks = [p(1900), p(1900), h("Neu"), p(1900), p(1900)]
    book = book_of(*blocks)

    parts = split_into_parts(book, {}, 4000)

    for part in parts[:-1]:
        assert not isinstance(part.blocks[-1], HeadingBlock)


def test_oversized_block_stays_whole_in_its_own_part():
    big = p(9000)
    book = book_of(p(3000), big, p(3000))

    parts = split_into_parts(book, {}, 4000)

    assert [big.id] in ids(parts)


def test_tiny_last_part_is_merged_into_the_previous():
    book = book_of(p(3900), p(3900), p(300))

    parts = split_into_parts(book, {}, 4000)

    assert len(parts) == 2
    assert len(parts[-1].blocks) == 2


def test_figure_notes_count_towards_the_part_size():
    figure = fig()
    book = book_of(p(2000), figure, p(2000))

    assert len(split_into_parts(book, {}, 4100)) == 1
    assert len(split_into_parts(book, {figure.id: "y" * 2000}, 4100)) == 2


def test_parts_keep_the_book_metadata():
    book = book_of(*[p(1000) for _ in range(10)])

    parts = split_into_parts(book, {}, 3000)

    assert {part.title for part in parts} == {"Langes Buch"}
    assert {part.author for part in parts} == {"Erika Mustermann"}
