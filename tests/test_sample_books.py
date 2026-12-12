"""Acceptance tests with the three sample books (skipped if a file is missing).

All three contain the same book (Carlo Rovelli, „Sieben kurze Lektionen über Physik“).
The window must start with the preface („Vorwort“), not with the front matter.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.extract import load_book
from book2audio.extract.frontmatter import find_main_text_start
from book2audio.models import Book
from tests.conftest import PROJECT_ROOT

SAMPLES = {"pdf": "ebook.pdf", "epub": "ebook.epub", "mobi": "book.mobi"}

# Text that only occurs in the front matter (blurb, author's vita, contents, imprint).
FRONT_MATTER_MARKERS = [
    "Über dieses Buch",
    "Hundert schmale Seiten reichen",
    "Über Carlo Rovelli",
    "Universität Marseille",
    "Inhaltsübersicht",
    "Aus dem Italienischen von",
    "ISBN",
]


def _path(kind: str) -> Path:
    path = PROJECT_ROOT / SAMPLES[kind]
    if not path.exists():
        pytest.skip(f"{SAMPLES[kind]} liegt nicht vor")
    return path


@pytest.fixture(scope="module")
def books(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Book]:
    loaded = {}
    for kind, name in SAMPLES.items():
        path = PROJECT_ROOT / name
        if path.exists():
            loaded[kind] = load_book(
                path, tmp_path_factory.mktemp(kind), max_chars=config.PREVIEW_CHARS
            )
    return loaded


def _book(books: dict[str, Book], kind: str) -> Book:
    _path(kind)
    return books[kind]


def normalize(text: str) -> str:
    text = re.sub(r"[«»„“”‚‘’\"']", '"', text)
    return re.sub(r"\s+", " ", text).strip()


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_metadata(books: dict[str, Book], kind: str):
    book = _book(books, kind)

    assert book.title == "Sieben kurze Lektionen über Physik"
    assert "Rovelli" in (book.author or "")


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_text_is_limited_starts_with_the_preface_and_ends_at_a_sentence(
    books: dict[str, Book], kind: str
):
    book = _book(books, kind)
    text = book.body_text()

    assert len(text) <= config.PREVIEW_CHARS
    assert book.truncated is True
    assert book.total_chars > 90_000
    assert text.startswith("Vorwort\n\nDiese Lektionen wurden für Leser geschrieben")
    assert re.search(r"[.!?…][«»“”\"']?$", text)
    assert book.main_text_start == "Vorwort"
    assert book.front_matter_skipped is True
    assert 1_500 < book.front_matter_chars < 4_000


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_front_matter_is_not_in_the_text(books: dict[str, Book], kind: str):
    text = _book(books, kind).body_text()

    for marker in FRONT_MATTER_MARKERS:
        assert marker not in text, marker
    assert "Zweite Lektion" not in text  # contents entries


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_umlauts_and_clean_text(books: dict[str, Book], kind: str):
    text = _book(books, kind).body_text()

    for word in ("Überblick", "Rätsel", "großen", "Zürich", "Schließlich", "Löcher"):
        assert word.lower() in text.lower(), word
    for bad in ("Ã", "�", "\xad", "<", "&nbsp;", "&amp;", "  "):
        assert bad not in text, repr(bad)
    assert "Elementarteilchen" in text  # MOBI page marker inside the word is gone


def test_first_300_characters_agree_across_formats(books: dict[str, Book]):
    for kind in SAMPLES:
        _path(kind)
    openings = {kind: normalize(books[kind].body_text())[:300] for kind in SAMPLES}

    assert openings["pdf"] == openings["epub"] == openings["mobi"]


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_inspect_names_the_preface_and_book_json_has_no_front_matter(
    kind: str, clean_env: Path, tmp_path: Path
):
    path = _path(kind)
    out = tmp_path / "out"

    result = CliRunner().invoke(
        cli.app, ["inspect", str(path), "--out", str(out), "--max-chars", "2500"]
    )

    assert result.exit_code == 0, result.output
    assert "Sieben kurze Lektionen über Physik" in result.output
    assert "Rovelli" in result.output
    start = next(line for line in result.output.splitlines() if line.startswith("Beginn:"))
    assert "Vorwort" in start
    data = (out / "book.json").read_text(encoding="utf-8")
    for marker in FRONT_MATTER_MARKERS:
        assert marker not in data, marker
    book = Book.load(out / "book.json")
    assert book.visual_blocks() == []  # cover, logo and author photo belong to the front matter


@pytest.mark.parametrize("kind", list(SAMPLES))
def test_headings_alone_also_find_the_preface(kind: str):
    from book2audio.extract.loader import EXTRACTORS, detect_format

    path = _path(kind)
    with EXTRACTORS[detect_format(path)](path) as extraction:
        with_outline = find_main_text_start(extraction.book, extraction.outline)
        headings_only = find_main_text_start(extraction.book, [])

    assert len(extraction.outline) >= 10
    assert with_outline is not None and with_outline.title == "Vorwort"
    assert headings_only == with_outline
