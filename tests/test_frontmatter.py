"""Tests for the local, deterministic detection of the main text start (front matter)."""

from __future__ import annotations

import pytest

from book2audio.extract.base import OutlineEntry
from book2audio.extract.frontmatter import (
    MAX_FRONT_MATTER_CHARS,
    MainTextStart,
    find_main_text_start,
    skip_front_matter,
)
from book2audio.models import (
    Block,
    Book,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    SourceFormat,
)


def prose(topic: str, sentences: int = 8) -> str:
    return " ".join(
        f"Satz {i} über {topic} erklärt den Gedanken ausführlich und in Ruhe."
        for i in range(sentences)
    )


def make_book(*specs: tuple[str, str] | tuple[str, str, int], author: str | None = None) -> Book:
    """specs: ("h", text[, level]) heading, ("p", text) paragraph, ("f", "") figure."""
    blocks: list[Block] = []
    for i, spec in enumerate(specs, start=1):
        kind, text = spec[0], spec[1]
        block_id = f"b{i:04d}"
        if kind == "h":
            level = spec[2] if len(spec) > 2 else 1
            blocks.append(HeadingBlock(id=block_id, text=text, level=level))
        elif kind == "p":
            blocks.append(ParagraphBlock(id=block_id, text=text))
        else:
            blocks.append(FigureBlock(id=block_id))
    book = Book(
        title="Testbuch der Wärmelehre",
        author=author,
        source_format=SourceFormat.EPUB,
        source_name="t.epub",
        total_chars=0,
        blocks=blocks,
    )
    return book.model_copy(update={"total_chars": book.body_chars})


def block_of(book: Book, text: str) -> str:
    """Id of the heading with this text (TOC entries are paragraphs in these fixtures)."""
    return next(b.id for b in book.blocks if isinstance(b, HeadingBlock) and b.text == text)


CHAPTERS = [
    ("h", "Kapitel 1"),
    ("p", prose("Wärme", 30)),
    ("p", prose("Licht", 30)),
    ("h", "Kapitel 2"),
    ("p", prose("Arbeit", 30)),
]


def titled_book() -> Book:
    return make_book(
        ("f", ""),
        ("h", "Testbuch der Wärmelehre"),
        ("p", "Erika Mustermann"),
        ("h", "Über dieses Buch", 2),
        ("p", prose("das Buch", 6)),
        ("h", "Inhaltsverzeichnis", 2),
        ("p", "Kapitel 1"),
        ("p", "Kapitel 2"),
        ("p", "Kapitel 3"),
        ("h", "Impressum", 2),
        ("p", "© 2026 Verlag. Alle Rechte vorbehalten. ISBN 978-3-00-000000-0"),
        *CHAPTERS,
        author="Erika Mustermann",
    )


# --- with headings only ---------------------------------------------------------------------


def test_front_matter_with_title_blurb_toc_and_imprint_starts_at_first_chapter():
    book = titled_book()

    start = find_main_text_start(book)

    assert start == MainTextStart(block_id=block_of(book, "Kapitel 1"), title="Kapitel 1")


def test_book_without_front_matter_is_unchanged():
    book = make_book(*CHAPTERS)

    assert find_main_text_start(book) is None
    assert skip_front_matter(book, None) == book


def test_book_without_headings_is_unchanged():
    book = make_book(("p", "Erika Mustermann"), ("p", prose("Wärme", 20)), ("p", prose("Licht")))

    assert find_main_text_start(book) is None


def test_preface_is_main_text():
    book = make_book(
        ("h", "Testbuch der Wärmelehre"),
        ("h", "Inhalt", 2),
        ("h", "Vorwort", 3),
        ("h", "Kapitel 1", 3),
        ("h", "Vorwort", 2),
        ("p", "Ein kurzes Vorwort."),
        *CHAPTERS,
    )

    start = find_main_text_start(book)

    assert start is not None
    assert start.title == "Vorwort"
    assert start.block_id == "b0005"  # the real preface, not the TOC entry


@pytest.mark.parametrize("title", ["Prolog", "Einleitung", "Preface", "Introduction", "Foreword"])
def test_prologue_and_introduction_belong_to_the_main_text(title: str):
    book = make_book(("h", "Widmung"), ("p", "Für Anna."), ("h", title), ("p", prose("x", 30)))

    start = find_main_text_start(book)

    assert start is not None and start.title == title


def test_english_front_matter_is_recognised():
    book = make_book(
        ("h", "Title Page"),
        ("p", "A Book About Heat"),
        ("h", "Copyright"),
        ("p", "Copyright © 2026 by Jane Doe. All rights reserved."),
        ("h", "Dedication"),
        ("p", "For my parents."),
        ("h", "Contents"),
        ("p", "Chapter 1"),
        ("p", "Chapter 2"),
        ("p", "Chapter 3"),
        ("h", "About the Author"),
        ("p", prose("the author", 4)),
        ("h", "Chapter 1"),
        ("p", prose("heat", 40)),
    )

    start = find_main_text_start(book)

    assert start is not None and start.title == "Chapter 1"


def test_about_the_named_author_is_front_matter_via_metadata():
    book = make_book(
        ("h", "Über Erika Mustermann"),
        ("p", prose("das Leben der Autorin", 6)),
        *CHAPTERS,
        author="Erika Mustermann",
    )

    start = find_main_text_start(book)

    assert start is not None and start.title == "Kapitel 1"


def test_section_titled_ueber_something_else_is_main_text():
    book = make_book(
        ("h", "Testbuch der Wärmelehre"),
        ("h", "Über die Wärme"),
        ("p", prose("Wärme", 30)),
        *CHAPTERS,
        author="Erika Mustermann",
    )

    start = find_main_text_start(book)

    assert start is not None and start.title == "Über die Wärme"


def test_table_of_contents_without_known_title_is_detected_by_its_content():
    book = make_book(
        ("h", "Was Sie erwartet"),
        ("p", "1 Wärme 7"),
        ("p", "2 Licht 19"),
        ("p", "3 Arbeit 31"),
        ("p", "4 Energie 45"),
        *CHAPTERS,
    )

    start = find_main_text_start(book)

    assert start is not None and start.title == "Kapitel 1"


def test_chapter_heading_followed_by_subheading_starts_at_the_chapter():
    book = make_book(
        ("f", ""),
        ("h", "Testbuch der Wärmelehre"),
        ("h", "Kapitel 1", 1),
        ("h", "1.1 Grundlagen", 2),
        ("p", prose("Grundlagen", 30)),
    )

    start = find_main_text_start(book)

    assert start is not None and start.block_id == block_of(book, "Kapitel 1")


def test_unknown_first_section_with_coherent_text_keeps_the_document_start():
    book = make_book(("h", "Ein Morgen im Mai"), ("p", prose("den Morgen", 30)), *CHAPTERS)

    assert find_main_text_start(book) is None


def test_everything_looking_like_front_matter_keeps_the_document_start():
    book = make_book(("h", "Impressum"), ("p", "ISBN 978-3-00-000000-0"), ("h", "Inhalt"))

    assert find_main_text_start(book) is None


def test_implausibly_long_front_matter_keeps_the_document_start():
    # "Über dieses Buch" with more text than the rest of the book: rather read it.
    book = make_book(("h", "Über dieses Buch"), ("p", prose("das Buch", 60)), *CHAPTERS[:2])

    assert find_main_text_start(book) is None


def test_front_matter_above_the_absolute_cap_keeps_the_document_start():
    blurb = [("p", prose(f"Teil {i}", 40)) for i in range(MAX_FRONT_MATTER_CHARS // 2000 + 1)]
    chapters = [("p", prose(f"Kapitel {i}", 40)) for i in range(60)]
    book = make_book(("h", "Über dieses Buch"), *blurb, ("h", "Kapitel 1"), *chapters)

    assert find_main_text_start(book) is None


# --- with an outline (PDF bookmarks, EPUB navigation, MOBI NCX) -------------------------------


def outline_book() -> tuple[Book, list[OutlineEntry]]:
    book = make_book(
        ("f", ""),  # cover before the first outline entry
        ("p", "Carlo Rovelli"),
        ("p", "Sieben kurze Lektionen über Physik"),
        ("p", "Über dieses Buch"),
        ("p", prose("das Buch", 6)),
        ("p", "Über Carlo Rovelli"),
        ("p", prose("den Autor", 5)),
        ("p", "Inhaltsübersicht"),
        ("p", "Vorwort"),
        ("p", "Erste Lektion"),
        ("p", "Vorwort"),
        ("p", prose("die Lektionen", 6)),
        ("p", "Erste Lektion"),
        ("p", prose("Einstein", 40)),
        author="Carlo Rovelli",
    )
    outline = [
        OutlineEntry("[Cover]", "b0002"),
        OutlineEntry("[Haupttitel]", "b0002"),
        OutlineEntry("[Über dieses Buch]", "b0004"),
        OutlineEntry("[Über Carlo Rovelli]", "b0006"),
        OutlineEntry("[Inhaltsübersicht]", "b0008"),
        OutlineEntry("Vorwort", "b0011"),
        OutlineEntry("Erste Lektion", "b0013"),
    ]
    return book, outline


def test_outline_sections_are_classified_by_title_and_content():
    book, outline = outline_book()

    start = find_main_text_start(book, outline)

    assert start == MainTextStart(block_id="b0011", title="Vorwort")


def test_bracketed_outline_titles_are_front_matter_unless_they_name_a_chapter():
    book = make_book(
        ("p", prose("Verlagswerbung", 6)),
        ("p", "Vorwort"),
        ("p", prose("das Vorwort", 30)),
    )
    outline = [OutlineEntry("[Verlagsseite]", "b0001"), OutlineEntry("[Vorwort]", "b0002")]

    start = find_main_text_start(book, outline)

    assert start == MainTextStart(block_id="b0002", title="Vorwort")


def test_outline_starting_with_main_text_keeps_the_document_start():
    book = make_book(*CHAPTERS)
    outline = [OutlineEntry("Kapitel 1", "b0001"), OutlineEntry("Kapitel 2", "b0004")]

    assert find_main_text_start(book, outline) is None


def test_unknown_outline_ids_are_ignored():
    book = titled_book()

    assert find_main_text_start(book, [OutlineEntry("Kapitel 9", "b9999")]) == (
        find_main_text_start(book)
    )


# --- skipping -----------------------------------------------------------------------------------


def test_skip_front_matter_drops_leading_blocks_and_records_what_was_skipped():
    book = titled_book()
    start = find_main_text_start(book)
    assert start is not None

    skipped = skip_front_matter(book, start)

    first = book.blocks.index(book.get_block(start.block_id))
    front = book.model_copy(update={"blocks": book.blocks[:first]})
    assert skipped.blocks == book.blocks[first:]
    assert skipped.blocks[0].id == start.block_id  # ids are unchanged
    assert skipped.main_text_start == "Kapitel 1"
    assert skipped.front_matter_skipped is True
    assert skipped.front_matter_blocks == first
    assert skipped.front_matter_chars == front.body_chars > 0
    assert skipped.total_chars == book.total_chars
    assert skipped.title == book.title and skipped.author == book.author


def test_skip_front_matter_without_start_marks_nothing_skipped():
    book = make_book(*CHAPTERS)

    result = skip_front_matter(book, None)

    assert result.front_matter_skipped is False
    assert result.front_matter_chars == 0
    assert result.main_text_start is None


def test_heading_equal_to_the_book_title_with_prose_is_main_text():
    # e.g. a title story: the heading repeats the book title, but prose follows.
    book = make_book(
        ("h", "Testbuch der Wärmelehre"),
        ("p", prose("die Titelgeschichte", 30)),
        *CHAPTERS,
        author="Erika Mustermann",
    )

    assert find_main_text_start(book) is None


def test_subheadings_inside_front_matter_belong_to_it():
    # Blurb with a bold subtitle (as in the sample books): the subtitle is no chapter.
    book = make_book(
        ("h", "Über dieses Buch", 2),
        ("h", "Hundert schmale Seiten reichen, um alles zu erklären", 3),
        ("p", prose("das Buch", 8)),
        ("h", "Über Erika Mustermann", 2),
        ("p", prose("die Autorin", 4)),
        ("h", "Vorwort", 2),
        ("p", prose("das Vorwort", 30)),
        author="Erika Mustermann",
    )

    start = find_main_text_start(book)

    assert start is not None and start.title == "Vorwort"
