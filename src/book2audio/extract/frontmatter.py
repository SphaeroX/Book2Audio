"""Find where the main text of a book begins, so front matter is not read aloud.

Purely local and deterministic (no LLM, no network). The book is split into sections,
either along the source's own navigation (PDF bookmarks, EPUB nav/NCX, MOBI NCX) or, if
that is missing, along its headings. Sections are classified in reading order:

1. Front matter by title: cover, title page, blurb ("Über dieses Buch"), about the author
   (also "Über <author from the metadata>"), imprint, copyright, contents, dedication,
   motto … (German and English), the book title or author name itself, and navigation
   labels in square brackets ("[Haupttitel]") unless they name a chapter.
2. Front matter by content: a table of contents (several short entries, no sentences)
   or a section without coherent text (images, single lines).
3. Main text: a section titled like a chapter, preface, prologue or introduction that has
   paragraphs, or any other section with coherent text.

The main text starts at the first main section. If that is the very first section, or
none is found, or the skipped part would be implausibly large (more than a third of the
book or more than MAX_FRONT_MATTER_CHARS), the document start is kept: reading some
front matter aloud is better than losing content.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from book2audio.extract.base import OutlineEntry
from book2audio.models import BODY_SEPARATOR, Block, Book, HeadingBlock, ParagraphBlock

MAX_FRONT_MATTER_CHARS = 15_000  # absolute cap; extractors look this far for details
MAX_FRONT_MATTER_SHARE = 1 / 3  # of the whole book's body text
MIN_COHERENT_CHARS = 200  # sentence-like paragraph text that makes a section "content"
MAX_TOC_ENTRY_CHARS = 120
MIN_TOC_ENTRIES = 3

_SENTENCE_END = (".", "!", "?", "…", "«", "»", "“", "”", '"', "'", ")")

_FRONT_TITLES = [
    # cover and title pages
    r"cover",
    r"(buch)?umschlag",
    r"titel(seite|blatt|ei)?",
    r"haupttitel",
    r"schmutztitel",
    r"(half )?title( page)?",
    r"titlepage",
    r"frontispi(z|ece)",
    # blurb and author
    r"über (dieses|das) buch",
    r"zu(m| diesem) buch",
    r"das buch",
    r"klappentext",
    r"about (this|the) book",
    r"über (den|die) (autor(in|en|innen)?|übersetzer(in)?|herausgeber(in)?|illustrator(in)?)",
    r"zu(m|r) (autor(in)?|übersetzer(in)?)",
    r"zu den autor(en|innen)",
    r"(der|die) autor(in)?",
    r"about the (authors?|translators?|editors?)",
    r"(pressestimmen|lob für .*|praise for .*|stimmen zum buch)",
    r"(weitere titel|also by .*|bücher von .*|von .* (sind|ist) .* erschienen)",
    # imprint
    r"impressum",
    r"copyright( page)?",
    r"imprint",
    r"(colophon|kolophon)",
    r"rechtliche hinweise",
    # contents
    r"inhalt",
    r"inhaltsverzeichnis",
    r"inhaltsübersicht",
    r"übersicht",
    r"(table of )?contents",
    r"toc",
    # dedication and motto
    r"widmung",
    r"dedication",
    r"motto",
    r"epigra(ph|f|mm)",
]
_FRONT = re.compile(rf"(?:{'|'.join(_FRONT_TITLES)})")
_MAIN = re.compile(
    r"(?:vorwort|vorbemerkung|geleitwort|prolog|einleitung|einführung|kapitel|teil|lektion|"
    r"foreword|preface|prologue|introduction|chapter|part|lesson|book|buch)\b"
    r"|\w+ (?:kapitel|teil|lektion|chapter|part)\b"
    r"|(?:[ivxlc]+|\d+)\b[.:)]?(?:\s|$)"
)


@dataclass(frozen=True)
class MainTextStart:
    """First block of the main text and the title of its section."""

    block_id: str
    title: str


@dataclass
class _Section:
    title: str | None  # None for blocks before the first outline entry/heading
    level: int
    start: int  # index into book.blocks
    end: int


def normalize_title(text: str) -> str:
    """Case-folded title without brackets, punctuation at the ends and extra spaces."""
    text = re.sub(r"\s+", " ", text).strip()
    text = text.strip("[]()<> ").strip(" .:;,–—-*")
    return text.casefold()


def display_title(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    return text


def _names(book: Book) -> set[str]:
    names = {normalize_title(book.title)}
    if book.author:
        for author in re.split(r"\s*(?:,|;|&| und | and )\s*", book.author):
            if author.strip():
                names.add(normalize_title(author))
                names.add(normalize_title(author.split()[-1]))
    names.discard("")
    return names


def _is_front_title(raw: str, book: Book) -> bool:
    """Titles that always mark front matter (patterns, "Über <author>", [brackets])."""
    title = normalize_title(raw)
    if not title:
        return False
    if _FRONT.fullmatch(title):
        return True
    match = re.fullmatch(r"(?:über|about|zu|zur|zum) (.+)", title)
    if match and match.group(1) in _names(book):
        return True
    bracketed = raw.strip().startswith("[") and raw.strip().endswith("]")
    return bracketed and not _is_main_title(raw)


def _is_name_title(raw: str, book: Book) -> bool:
    """The book title or an author name as a heading: title page, unless prose follows."""
    return normalize_title(raw) in _names(book)


def _is_main_title(raw: str) -> bool:
    return bool(_MAIN.match(normalize_title(raw)))


def _looks_like_toc(blocks: Sequence[Block]) -> bool:
    texts = [b.text for b in blocks if isinstance(b, HeadingBlock | ParagraphBlock)]
    if len(texts) < MIN_TOC_ENTRIES:
        return False
    return all(
        len(text) <= MAX_TOC_ENTRY_CHARS and not text.endswith(_SENTENCE_END) for text in texts
    )


def _has_coherent_text(blocks: Sequence[Block]) -> bool:
    sentences = sum(
        len(b.text)
        for b in blocks
        if isinstance(b, ParagraphBlock) and b.text.rstrip().endswith(_SENTENCE_END)
    )
    return sentences >= MIN_COHERENT_CHARS


def _sections_from_outline(book: Book, outline: Sequence[OutlineEntry]) -> list[_Section]:
    index = {block.id: i for i, block in enumerate(book.blocks)}
    starts: dict[int, OutlineEntry] = {}
    for entry in outline:
        position = index.get(entry.block_id)
        if position is not None:
            starts[position] = entry  # several entries on one block: the last one wins
    if len(starts) < 2:
        return []
    return _split(book, [(pos, e.title, e.level) for pos, e in sorted(starts.items())])


def _sections_from_headings(book: Book) -> list[_Section]:
    heads = [
        (i, block.text, block.level)
        for i, block in enumerate(book.blocks)
        if isinstance(block, HeadingBlock)
    ]
    return _split(book, heads)


def _split(book: Book, heads: list[tuple[int, str, int]]) -> list[_Section]:
    sections: list[_Section] = []
    if not heads or heads[0][0] > 0:
        first = heads[0][0] if heads else len(book.blocks)
        sections.append(_Section(None, 0, 0, first))
    for n, (start, title, level) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(book.blocks)
        sections.append(_Section(title, level, start, end))
    return sections


def _content(book: Book, sections: list[_Section], n: int) -> list[Block]:
    """Blocks of section n plus its deeper subsections (a chapter heading before 1.1)."""
    section = sections[n]
    end = section.end
    if section.title is not None:
        for deeper in sections[n + 1 :]:
            if deeper.level <= section.level:
                break
            end = deeper.end
    return book.blocks[section.start : end]


def _is_main(book: Book, sections: list[_Section], n: int) -> bool:
    section = sections[n]
    if section.title is not None and _is_front_title(section.title, book):
        return False
    blocks = _content(book, sections, n)
    if _looks_like_toc(blocks):
        return False
    if section.title is not None and _is_name_title(section.title, book):
        return _has_coherent_text(book.blocks[section.start : section.end])
    if (
        section.title is not None
        and _is_main_title(section.title)
        and any(isinstance(b, ParagraphBlock) for b in blocks)
    ):
        return True
    return _has_coherent_text(blocks)


def _text_chars(blocks: Sequence[Block]) -> int:
    texts = [b.text for b in blocks if isinstance(b, HeadingBlock | ParagraphBlock)]
    return len(BODY_SEPARATOR.join(texts))


def find_main_text_start(book: Book, outline: Sequence[OutlineEntry] = ()) -> MainTextStart | None:
    """Return where the main text begins, or None to keep the document start."""
    sections = _sections_from_outline(book, outline) or _sections_from_headings(book)
    inside_front: _Section | None = None  # front matter by title covers its subsections
    for n, section in enumerate(sections):
        if inside_front is not None and section.level > inside_front.level:
            continue
        inside_front = None
        if section.title is not None and _is_front_title(section.title, book):
            inside_front = section
            continue
        if not _is_main(book, sections, n):
            continue
        if n == 0 or section.title is None:
            return None
        skipped = _text_chars(book.blocks[: section.start])
        if skipped > MAX_FRONT_MATTER_CHARS or skipped > MAX_FRONT_MATTER_SHARE * max(
            book.body_chars, 1
        ):
            return None
        return MainTextStart(
            block_id=book.blocks[section.start].id, title=display_title(section.title)
        )
    return None


def skip_front_matter(book: Book, start: MainTextStart | None) -> Book:
    """Drop the blocks before `start` and record what was skipped (ids stay unchanged)."""
    if start is None:
        return book
    position = next(i for i, block in enumerate(book.blocks) if block.id == start.block_id)
    front = book.blocks[:position]
    return book.model_copy(
        update={
            "blocks": book.blocks[position:],
            "main_text_start": start.title,
            "front_matter_blocks": len(front),
            "front_matter_chars": _text_chars(front),
        }
    )
